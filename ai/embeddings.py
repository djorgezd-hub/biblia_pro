"""Búsqueda semántica local con sentence-transformers y NumPy.

El servicio calcula una vez los embeddings de todos los versículos y los
guarda en ``data/embeddings.npy``. En ejecuciones posteriores reutiliza la
caché si el modelo y el contenido de la base no cambiaron.

La implementación NumPy es la referencia. El módulo opcional ``biblia_rust``
replica el mismo algoritmo y se usa automáticamente si está instalado; en caso
contrario, se recurre a NumPy. El algoritmo es deliberadamente explícito:

1. Codificar cada texto con el modelo y convertirlo a ``float32``.
2. Normalizar cada fila con la norma L2 (los vectores quedan unitarios).
3. Codificar la consulta del mismo modo.
4. Calcular el producto punto matriz-vector; al estar normalizado, equivale
   a la similitud coseno.
5. Ordenar de mayor a menor similitud y desempatar por ``versiculo_id``
   ascendente.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Final, Sequence

import numpy as np

from ai.motor_busqueda import (
    ErrorDimension,
    nombre_motor,
    top_k_similares as top_k_similares_motor,
)
from config import (
    DIMENSION_EMBEDDINGS,
    DIRECTORIO_CACHE_MODELOS,
    DISPOSITIVO_EMBEDDINGS,
    LIMITE_RESULTADOS_SEMANTICOS,
    MODELO_EMBEDDINGS,
    RUTA_BASE_DATOS,
    RUTA_EMBEDDINGS,
    RUTA_METADATOS_EMBEDDINGS,
    TAMANO_LOTE_EMBEDDINGS,
)
from core.busqueda import Resultado, calcular_resaltados
from core.database import Database, ErrorBaseDatos
from core.expansion import terminos_de_consulta

logger = logging.getLogger(__name__)

VERSION_ALGORITMO: Final[int] = 1
ProgresoCallback = Callable[[int, int], None]


class ErrorEmbeddings(Exception):
    """Error controlado del servicio de embeddings."""


@dataclass(frozen=True, slots=True)
class EstadoCache:
    """Describe el estado de la caché de embeddings."""

    existe: bool
    valida: bool
    motivo: str
    cantidad: int = 0


def normalizar_filas(matriz: np.ndarray) -> np.ndarray:
    """Normaliza cada fila de una matriz con la norma L2.

    Las filas nulas se dejan intactas para evitar divisiones por cero.
    """
    datos = np.asarray(matriz, dtype=np.float32)
    if datos.ndim == 1:
        datos = datos.reshape(1, -1)
    normas = np.linalg.norm(datos, axis=1, keepdims=True).astype(np.float32)
    seguras = np.where(normas > 0, normas, np.float32(1.0))
    return (datos / seguras).astype(np.float32, copy=False)


def similitud_coseno(matriz: np.ndarray, vector: np.ndarray) -> np.ndarray:
    """Calcula la similitud coseno entre cada fila y un vector.

    Args:
        matriz: Matriz de forma ``(n, d)``.
        vector: Vector de forma ``(d,)``.

    Returns:
        Vector de forma ``(n,)`` con valores ``float32``.
    """
    filas = normalizar_filas(matriz)
    consulta = normalizar_filas(np.asarray(vector, dtype=np.float32))[0]
    return (filas @ consulta).astype(np.float32, copy=False)


def indices_mas_similares(
    similitudes: np.ndarray, ids: Sequence[int], limite: int
) -> list[int]:
    """Devuelve posiciones ordenadas por similitud y, en empate, por id."""
    valores = np.asarray(similitudes, dtype=np.float32)
    identificadores = np.asarray(list(ids), dtype=np.int64)
    if valores.shape[0] != identificadores.shape[0]:
        raise ValueError("La cantidad de similitudes y de ids no coincide")
    limite_seguro = max(0, min(int(limite), valores.shape[0]))
    # lexsort usa la última clave como primaria: primero -similitud, luego id.
    orden = np.lexsort((identificadores, -valores))
    return [int(posicion) for posicion in orden[:limite_seguro]]


def _huella_versiculos(filas: Sequence[sqlite3.Row]) -> str:
    """Calcula una huella estable del contenido que se va a vectorizar."""
    resumen = hashlib.sha256()
    for fila in filas:
        resumen.update(f"{int(fila['id'])}\x1f{fila['texto']}\n".encode("utf-8"))
    return resumen.hexdigest()


class ServicioEmbeddings:
    """Calcula, cachea y consulta embeddings de versículos."""

    def __init__(
        self,
        ruta_base_datos: str | Path = RUTA_BASE_DATOS,
        *,
        ruta_embeddings: str | Path = RUTA_EMBEDDINGS,
        ruta_metadatos: str | Path = RUTA_METADATOS_EMBEDDINGS,
        modelo: str = MODELO_EMBEDDINGS,
        dispositivo: str = DISPOSITIVO_EMBEDDINGS,
        tamano_lote: int = TAMANO_LOTE_EMBEDDINGS,
        dimension: int = DIMENSION_EMBEDDINGS,
    ) -> None:
        self.ruta_base_datos = Path(ruta_base_datos)
        self.ruta_embeddings = Path(ruta_embeddings)
        self.ruta_metadatos = Path(ruta_metadatos)
        self.modelo = modelo
        self.dispositivo = dispositivo
        self.tamano_lote = max(1, int(tamano_lote))
        self.dimension = int(dimension)
        self._modelo: object | None = None
        self._matriz: np.ndarray | None = None
        self._filas: list[sqlite3.Row] = []
        logger.debug(
            "Servicio de embeddings creado; motor vectorial: %s",
            nombre_motor(),
        )

    # ------------------------------------------------------------------
    # Modelo y datos
    # ------------------------------------------------------------------

    def cargar_modelo(self) -> object:
        """Carga el modelo de sentence-transformers de forma perezosa."""
        if self._modelo is not None:
            return self._modelo

        os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depende del entorno
            raise ErrorEmbeddings(
                "Falta la dependencia sentence-transformers. "
                "Instálala con: python -m pip install sentence-transformers"
            ) from exc

        try:
            DIRECTORIO_CACHE_MODELOS.mkdir(parents=True, exist_ok=True)
            self._modelo = SentenceTransformer(
                self.modelo,
                device=self.dispositivo,
                cache_folder=str(DIRECTORIO_CACHE_MODELOS),
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la interfaz
            logger.exception("No se pudo cargar el modelo %s", self.modelo)
            raise ErrorEmbeddings(
                f"No se pudo cargar el modelo de embeddings: {self.modelo}"
            ) from exc
        return self._modelo

    def _cargar_versiculos(self) -> list[sqlite3.Row]:
        """Lee los versículos en orden canónico con su propia conexión."""
        try:
            with Database(self.ruta_base_datos, inicializar=False) as base:
                return base.consultar(
                    """
                    SELECT v.id, v.libro_id, v.capitulo, v.numero, v.texto,
                           l.nombre AS libro, l.abreviatura, l.orden
                    FROM versiculos AS v
                    JOIN libros AS l ON l.id = v.libro_id
                    ORDER BY l.orden, v.capitulo, v.numero
                    """
                )
        except ErrorBaseDatos as exc:
            raise ErrorEmbeddings(
                "No se pudieron leer los versículos para calcular embeddings"
            ) from exc

    def estado_cache(self) -> EstadoCache:
        """Comprueba si la caché existente puede reutilizarse."""
        if not self.ruta_embeddings.exists():
            return EstadoCache(False, False, "No existe el archivo de embeddings")
        if not self.ruta_metadatos.exists():
            return EstadoCache(True, False, "Faltan los metadatos de la caché")
        try:
            metadatos = json.loads(self.ruta_metadatos.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return EstadoCache(True, False, "Metadatos ilegibles")

        filas = self._cargar_versiculos()
        if not filas:
            return EstadoCache(True, False, "La base no contiene versículos")

        if metadatos.get("modelo") != self.modelo:
            return EstadoCache(True, False, "El modelo cambió")
        if int(metadatos.get("dimension", 0)) != self.dimension:
            return EstadoCache(True, False, "La dimensión cambió")
        if int(metadatos.get("cantidad", -1)) != len(filas):
            return EstadoCache(True, False, "La cantidad de versículos cambió")
        if metadatos.get("huella") != _huella_versiculos(filas):
            return EstadoCache(True, False, "El texto bíblico cambió")
        if int(metadatos.get("version_algoritmo", 0)) != VERSION_ALGORITMO:
            return EstadoCache(True, False, "La versión del algoritmo cambió")

        try:
            matriz = np.load(self.ruta_embeddings)
        except (OSError, ValueError):
            return EstadoCache(True, False, "El archivo .npy no se pudo leer")
        if matriz.ndim != 2 or matriz.shape != (len(filas), self.dimension):
            return EstadoCache(True, False, "La forma de la matriz no coincide")

        return EstadoCache(True, True, "Caché válida", len(filas))

    def _guardar_cache(
        self, matriz: np.ndarray, filas: Sequence[sqlite3.Row]
    ) -> None:
        """Guarda la matriz y sus metadatos de forma atómica."""
        self.ruta_embeddings.parent.mkdir(parents=True, exist_ok=True)
        self.ruta_metadatos.parent.mkdir(parents=True, exist_ok=True)

        temporal = self.ruta_embeddings.with_suffix(".tmp.npy")
        np.save(temporal, matriz.astype(np.float32, copy=False))
        os.replace(temporal, self.ruta_embeddings)

        metadatos = {
            "version_algoritmo": VERSION_ALGORITMO,
            "modelo": self.modelo,
            "dimension": int(matriz.shape[1]),
            "cantidad": int(matriz.shape[0]),
            "dtype": "float32",
            "normalizado": True,
            "huella": _huella_versiculos(filas),
            "ids": [int(fila["id"]) for fila in filas],
            "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        temporal_meta = self.ruta_metadatos.with_suffix(".tmp.json")
        temporal_meta.write_text(
            json.dumps(metadatos, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(temporal_meta, self.ruta_metadatos)
        logger.info(
            "Embeddings guardados: %s versículos en %s",
            matriz.shape[0],
            self.ruta_embeddings,
        )

    # ------------------------------------------------------------------
    # Cálculo y búsqueda
    # ------------------------------------------------------------------

    def calcular_embeddings(
        self, progreso: ProgresoCallback | None = None
    ) -> tuple[np.ndarray, list[sqlite3.Row]]:
        """Calcula los embeddings de todos los versículos y actualiza la caché."""
        filas = self._cargar_versiculos()
        if not filas:
            raise ErrorEmbeddings("La base de datos no contiene versículos")

        modelo = self.cargar_modelo()
        textos = [str(fila["texto"]) for fila in filas]
        total = len(textos)
        if progreso is not None:
            progreso(0, total)

        lotes: list[np.ndarray] = []
        for inicio in range(0, total, self.tamano_lote):
            fin = min(inicio + self.tamano_lote, total)
            lote = textos[inicio:fin]
            try:
                vectores = modelo.encode(  # type: ignore[attr-defined]
                    lote,
                    batch_size=len(lote),
                    convert_to_numpy=True,
                    normalize_embeddings=True,
                    show_progress_bar=False,
                )
            except Exception as exc:  # noqa: BLE001 - se informa en la interfaz
                logger.exception("Error al calcular embeddings del lote %s", inicio)
                raise ErrorEmbeddings(
                    "No se pudieron calcular los embeddings de los versículos"
                ) from exc
            lotes.append(normalizar_filas(np.asarray(vectores, dtype=np.float32)))
            if progreso is not None:
                progreso(fin, total)

        matriz = np.vstack(lotes).astype(np.float32, copy=False)
        if matriz.shape[1] != self.dimension:
            raise ErrorEmbeddings(
                f"El modelo devolvió dimensión {matriz.shape[1]}, "
                f"se esperaba {self.dimension}"
            )
        self._guardar_cache(matriz, filas)
        self._matriz = matriz
        self._filas = list(filas)
        return matriz, self._filas

    def obtener_embeddings(
        self, progreso: ProgresoCallback | None = None
    ) -> tuple[np.ndarray, list[sqlite3.Row]]:
        """Devuelve la matriz de embeddings, cargándola o calculándola."""
        if self._matriz is not None and self._filas:
            return self._matriz, self._filas

        filas = self._cargar_versiculos()
        estado = self.estado_cache()
        if estado.valida:
            matriz = np.load(self.ruta_embeddings).astype(np.float32, copy=False)
            self._matriz = matriz
            self._filas = list(filas)
            return matriz, self._filas

        logger.info("Caché de embeddings no válida: %s", estado.motivo)
        return self.calcular_embeddings(progreso)

    def buscar(
        self,
        consulta: str,
        limite: int = LIMITE_RESULTADOS_SEMANTICOS,
        *,
        progreso: ProgresoCallback | None = None,
    ) -> list[Resultado]:
        """Devuelve los versículos más parecidos por significado.

        Args:
            consulta: Texto libre del usuario.
            limite: Cantidad de resultados. Por defecto, 20.
            progreso: Función opcional ``(procesados, total)`` que se invoca
                durante el cálculo de embeddings.

        Returns:
            Resultados ordenados por similitud coseno descendente.
        """
        texto = " ".join(consulta.split())
        if not texto:
            return []

        matriz, filas = self.obtener_embeddings(progreso)
        modelo = self.cargar_modelo()
        try:
            vector = modelo.encode(  # type: ignore[attr-defined]
                [texto],
                convert_to_numpy=True,
                normalize_embeddings=True,
                show_progress_bar=False,
            )[0]
        except Exception as exc:  # noqa: BLE001 - se informa en la interfaz
            logger.exception("Error al codificar la consulta semántica")
            raise ErrorEmbeddings(
                "No se pudo interpretar la consulta de significado"
            ) from exc

        try:
            pares = top_k_similares_motor(
                matriz, np.asarray(vector, dtype=np.float32), limite
            )
        except ErrorDimension as exc:
            raise ErrorEmbeddings(
                f"Dimensiones incompatibles en la búsqueda semántica: {exc}"
            ) from exc

        # Conserva el desempate documentado por versiculo_id ascendente.
        pares.sort(key=lambda par: (-par[1], int(filas[par[0]]["id"])))
        terminos = terminos_de_consulta(texto)

        resultados: list[Resultado] = []
        for posicion, puntuacion in pares:
            fila = filas[posicion]
            contenido = str(fila["texto"])
            resultados.append(
                Resultado(
                    versiculo_id=int(fila["id"]),
                    libro_id=int(fila["libro_id"]),
                    libro=str(fila["libro"]),
                    abreviatura=str(fila["abreviatura"]),
                    capitulo=int(fila["capitulo"]),
                    numero=int(fila["numero"]),
                    texto=contenido,
                    puntuacion=float(puntuacion),
                    origen="significado",
                    resaltados=calcular_resaltados(contenido, terminos),
                )
            )
        return resultados
