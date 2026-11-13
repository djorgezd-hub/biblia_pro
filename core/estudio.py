"""Herramientas de estudio de BibliaPro.

Este módulo concentra la lógica de las herramientas que acompañan a la
lectura: notas, marcadores, referencias cruzadas, concordancia y exportación.
La interfaz de usuario se limita a presentar estos datos y a llamar al
servicio; así las pruebas pueden ejecutarse sin abrir una ventana de Tk.

Las notas y los marcadores viven en SQLite. Las referencias cruzadas y la
concordancia son archivos JSON versionados con el proyecto.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Sequence

from config import RUTA_CONCORDANCIA, RUTA_REFERENCIAS_CRUZADAS
from core.database import Database, ErrorBaseDatos

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Colores y constantes
# ---------------------------------------------------------------------------

COLORES_MARCADOR: Final[dict[str, str]] = {
    "dorado": "#D4AF37",
    "azul": "#4A90D9",
    "verde": "#4CAF7D",
    "rojo": "#E05C5C",
}
COLOR_PREDETERMINADO: Final[str] = COLORES_MARCADOR["dorado"]
ETIQUETAS_COLOR: Final[dict[str, str]] = {
    "dorado": "Dorado",
    "azul": "Azul",
    "verde": "Verde",
    "rojo": "Rojo",
}
MINIMO_REFERENCIAS: Final[int] = 100

_PATRON_REFERENCIA = re.compile(r"^(?P<libro>.+?)\s+(?P<capitulo>\d+):(?P<numero>\d+)$")


class ErrorEstudio(Exception):
    """Error controlado de las herramientas de estudio."""


# ---------------------------------------------------------------------------
# Modelos
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Nota:
    """Nota guardada sobre un versículo."""

    id: int
    versiculo_id: int
    contenido: str
    fecha_creacion: str
    fecha_modificacion: str
    libro_id: int = 0
    libro: str = ""
    abreviatura: str = ""
    capitulo: int = 0
    numero: int = 0
    texto_versiculo: str = ""

    @property
    def referencia(self) -> str:
        """Referencia legible, por ejemplo ``Juan 3:16``."""
        if not self.libro:
            return f"Versículo {self.versiculo_id}"
        return f"{self.libro} {self.capitulo}:{self.numero}"


@dataclass(frozen=True, slots=True)
class Marcador:
    """Marcador de color asociado a un versículo."""

    id: int
    versiculo_id: int
    color: str
    fecha: str
    libro_id: int = 0
    libro: str = ""
    abreviatura: str = ""
    capitulo: int = 0
    numero: int = 0
    texto_versiculo: str = ""

    @property
    def referencia(self) -> str:
        """Referencia legible del versículo marcado."""
        if not self.libro:
            return f"Versículo {self.versiculo_id}"
        return f"{self.libro} {self.capitulo}:{self.numero}"

    @property
    def nombre_color(self) -> str:
        """Nombre del color cuando coincide con la paleta de la aplicación."""
        return nombre_color(self.color)


@dataclass(frozen=True, slots=True)
class ReferenciaCruzada:
    """Relación entre dos referencias bíblicas."""

    origen: str
    destino: str
    tema: str = ""

    def otra(self, referencia: str) -> str:
        """Devuelve el extremo contrario al indicado."""
        if normalizar_referencia(referencia) == normalizar_referencia(self.origen):
            return self.destino
        return self.origen


@dataclass(frozen=True, slots=True)
class EntradaConcordancia:
    """Entrada de la concordancia de Strong."""

    codigo: str
    idioma: str
    lema: str
    transliteracion: str
    definicion: str
    palabras_clave: tuple[str, ...] = field(default_factory=tuple)


# ---------------------------------------------------------------------------
# Utilidades de texto y referencias
# ---------------------------------------------------------------------------


def normalizar_texto(texto: str) -> str:
    """Pasa un texto a minúsculas y elimina tildes para comparar."""
    descompuesto = unicodedata.normalize("NFKD", texto)
    sin_tildes = "".join(
        caracter for caracter in descompuesto if not unicodedata.combining(caracter)
    )
    return " ".join(sin_tildes.casefold().split())


def normalizar_referencia(referencia: str) -> str:
    """Normaliza una referencia para compararla sin distinguir mayúsculas."""
    return normalizar_texto(referencia)


def parsear_referencia(referencia: str) -> tuple[str, int, int] | None:
    """Convierte ``Juan 3:16`` en ``("Juan", 3, 16)``.

    Returns:
        La tupla ``(libro, capitulo, numero)`` o ``None`` si el texto no tiene
        el formato esperado.
    """
    coincidencia = _PATRON_REFERENCIA.match(" ".join(referencia.split()))
    if coincidencia is None:
        return None
    return (
        coincidencia.group("libro").strip(),
        int(coincidencia.group("capitulo")),
        int(coincidencia.group("numero")),
    )


def nombre_color(color: str) -> str:
    """Devuelve el nombre legible de un color de marcador."""
    color_normalizado = color.strip().lower()
    for nombre, valor in COLORES_MARCADOR.items():
        if color_normalizado in {nombre, valor.lower()}:
            return ETIQUETAS_COLOR[nombre]
    return color


def _normalizar_color(color: str) -> str:
    """Valida un color y devuelve su valor hexadecimal canónico."""
    if not isinstance(color, str) or not color.strip():
        raise ErrorEstudio("El color del marcador no es válido")
    valor = color.strip()
    minusculas = valor.lower()
    if minusculas in COLORES_MARCADOR:
        return COLORES_MARCADOR[minusculas]
    for nombre, hexadecimal in COLORES_MARCADOR.items():
        if minusculas == hexadecimal.lower():
            return hexadecimal
        if minusculas == ETIQUETAS_COLOR[nombre].lower():
            return hexadecimal
    opciones = ", ".join(COLORES_MARCADOR)
    raise ErrorEstudio(
        f"Color de marcador no válido: {color}. Usa uno de: {opciones}"
    )


# ---------------------------------------------------------------------------
# Servicio principal
# ---------------------------------------------------------------------------


class ServicioEstudio:
    """Coordina notas, marcadores, referencias y concordancia."""

    def __init__(
        self,
        base_datos: Database,
        *,
        ruta_referencias: str | Path = RUTA_REFERENCIAS_CRUZADAS,
        ruta_concordancia: str | Path = RUTA_CONCORDANCIA,
    ) -> None:
        self._base_datos = base_datos
        self._ruta_referencias = Path(ruta_referencias)
        self._ruta_concordancia = Path(ruta_concordancia)
        self._referencias: list[ReferenciaCruzada] | None = None
        self._indice_referencias: dict[str, list[ReferenciaCruzada]] | None = None
        self._concordancia: list[EntradaConcordancia] | None = None

    # ------------------------------------------------------------------
    # Notas
    # ------------------------------------------------------------------

    def crear_nota(self, versiculo_id: int, contenido: str) -> int:
        """Crea una nota para un versículo y devuelve su identificador."""
        texto = contenido.strip()
        if not texto:
            raise ErrorEstudio("La nota no puede estar vacía")
        self._asegurar_versiculo(versiculo_id)
        try:
            cursor = self._base_datos.ejecutar(
                "INSERT INTO notas (versiculo_id, contenido) VALUES (?, ?)",
                (int(versiculo_id), texto),
            )
        except ErrorBaseDatos as exc:
            raise ErrorEstudio("No se pudo crear la nota") from exc
        return int(cursor.lastrowid)

    def actualizar_nota(self, nota_id: int, contenido: str) -> None:
        """Actualiza el contenido de una nota existente."""
        texto = contenido.strip()
        if not texto:
            raise ErrorEstudio("La nota no puede estar vacía")
        try:
            cursor = self._base_datos.ejecutar(
                "UPDATE notas SET contenido = ?, "
                "fecha_modificacion = datetime('now', 'localtime') "
                "WHERE id = ?",
                (texto, int(nota_id)),
            )
        except ErrorBaseDatos as exc:
            raise ErrorEstudio("No se pudo actualizar la nota") from exc
        if cursor.rowcount == 0:
            raise ErrorEstudio(f"La nota {nota_id} no existe")

    def guardar_nota(
        self,
        versiculo_id: int,
        contenido: str,
        nota_id: int | None = None,
    ) -> int:
        """Crea una nota nueva o actualiza una existente.

        Args:
            versiculo_id: Versículo al que pertenece la nota.
            contenido: Texto de la nota.
            nota_id: Si se indica, la nota se actualiza; si se omite, se crea.

        Returns:
            El identificador de la nota guardada.
        """
        if nota_id is None:
            return self.crear_nota(versiculo_id, contenido)
        self.actualizar_nota(nota_id, contenido)
        return int(nota_id)

    def obtener_nota(self, nota_id: int) -> Nota | None:
        """Devuelve una nota por su identificador."""
        fila = self._base_datos.consultar_uno(
            self._sql_notas() + " WHERE n.id = ?", (int(nota_id),)
        )
        return _fila_a_nota(fila) if fila is not None else None

    def notas_de_versiculo(self, versiculo_id: int) -> list[Nota]:
        """Devuelve las notas de un versículo, de la más reciente a la más antigua."""
        filas = self._base_datos.consultar(
            self._sql_notas()
            + " WHERE n.versiculo_id = ?"
            " ORDER BY n.fecha_modificacion DESC, n.id DESC",
            (int(versiculo_id),),
        )
        return [_fila_a_nota(fila) for fila in filas]

    def listar_notas(self, consulta: str = "") -> list[Nota]:
        """Lista todas las notas y filtra por texto o referencia.

        El filtro se aplica en Python para que las tildes y las mayúsculas no
        afecten al resultado.
        """
        filas = self._base_datos.consultar(
            self._sql_notas()
            + " ORDER BY n.fecha_modificacion DESC, n.id DESC"
        )
        notas = [_fila_a_nota(fila) for fila in filas]
        termino = normalizar_texto(consulta)
        if not termino:
            return notas
        return [
            nota
            for nota in notas
            if termino in normalizar_texto(nota.contenido)
            or termino in normalizar_texto(nota.referencia)
            or termino in normalizar_texto(nota.texto_versiculo)
        ]

    def eliminar_nota(self, nota_id: int) -> bool:
        """Elimina una nota y devuelve ``True`` si existía."""
        cursor = self._base_datos.ejecutar(
            "DELETE FROM notas WHERE id = ?", (int(nota_id),)
        )
        return cursor.rowcount > 0

    @staticmethod
    def _sql_notas() -> str:
        """SQL base para recuperar notas con los datos del versículo."""
        return """
            SELECT n.id, n.versiculo_id, n.contenido,
                   n.fecha_creacion, n.fecha_modificacion,
                   v.libro_id, v.capitulo, v.numero, v.texto,
                   l.nombre AS libro, l.abreviatura
            FROM notas AS n
            JOIN versiculos AS v ON v.id = n.versiculo_id
            JOIN libros AS l ON l.id = v.libro_id
        """

    # ------------------------------------------------------------------
    # Marcadores
    # ------------------------------------------------------------------

    def marcar(
        self, versiculo_id: int, color: str = COLOR_PREDETERMINADO
    ) -> int:
        """Marca un versículo con uno de los cuatro colores disponibles.

        Si el versículo ya tiene marcador, se actualiza su color en lugar de
        crear un duplicado.
        """
        hexadecimal = _normalizar_color(color)
        self._asegurar_versiculo(versiculo_id)
        existente = self.marcador_de(versiculo_id)
        try:
            if existente is not None:
                self._base_datos.ejecutar(
                    "UPDATE marcadores SET color = ?, "
                    "fecha = datetime('now', 'localtime') WHERE id = ?",
                    (hexadecimal, existente.id),
                )
                return existente.id
            cursor = self._base_datos.ejecutar(
                "INSERT INTO marcadores (versiculo_id, color) VALUES (?, ?)",
                (int(versiculo_id), hexadecimal),
            )
        except ErrorBaseDatos as exc:
            raise ErrorEstudio("No se pudo guardar el marcador") from exc
        return int(cursor.lastrowid)

    def desmarcar(self, versiculo_id: int) -> bool:
        """Elimina el marcador de un versículo y devuelve si existía."""
        cursor = self._base_datos.ejecutar(
            "DELETE FROM marcadores WHERE versiculo_id = ?",
            (int(versiculo_id),),
        )
        return cursor.rowcount > 0

    def marcador_de(self, versiculo_id: int) -> Marcador | None:
        """Devuelve el marcador de un versículo, o ``None``."""
        fila = self._base_datos.consultar_uno(
            self._sql_marcadores() + " WHERE m.versiculo_id = ?",
            (int(versiculo_id),),
        )
        return _fila_a_marcador(fila) if fila is not None else None

    def listar_marcadores(self) -> list[Marcador]:
        """Devuelve todos los marcadores, del más reciente al más antiguo."""
        filas = self._base_datos.consultar(
            self._sql_marcadores()
            + " ORDER BY m.fecha DESC, m.id DESC"
        )
        return [_fila_a_marcador(fila) for fila in filas]

    @staticmethod
    def _sql_marcadores() -> str:
        """SQL base para recuperar marcadores con los datos del versículo."""
        return """
            SELECT m.id, m.versiculo_id, m.color, m.fecha,
                   v.libro_id, v.capitulo, v.numero, v.texto,
                   l.nombre AS libro, l.abreviatura
            FROM marcadores AS m
            JOIN versiculos AS v ON v.id = m.versiculo_id
            JOIN libros AS l ON l.id = v.libro_id
        """

    # ------------------------------------------------------------------
    # Referencias cruzadas
    # ------------------------------------------------------------------

    def cargar_referencias(self) -> list[ReferenciaCruzada]:
        """Carga y valida ``data/referencias_cruzadas.json``."""
        if self._referencias is not None:
            return list(self._referencias)

        if not self._ruta_referencias.is_file():
            raise ErrorEstudio(
                f"No se encontró el archivo de referencias: "
                f"{self._ruta_referencias}"
            )
        try:
            datos = json.loads(
                self._ruta_referencias.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError) as exc:
            raise ErrorEstudio(
                "No se pudo leer el archivo de referencias cruzadas"
            ) from exc

        relaciones = datos.get("relaciones", []) if isinstance(datos, dict) else []
        if not isinstance(relaciones, list):
            raise ErrorEstudio("El archivo de referencias no tiene una lista válida")

        resultado: list[ReferenciaCruzada] = []
        for posicion, elemento in enumerate(relaciones):
            if not isinstance(elemento, dict):
                raise ErrorEstudio(
                    f"La relación {posicion} no es un objeto JSON"
                )
            origen = str(elemento.get("origen", "")).strip()
            destino = str(elemento.get("destino", "")).strip()
            if not origen or not destino:
                raise ErrorEstudio(
                    f"La relación {posicion} necesita origen y destino"
                )
            resultado.append(
                ReferenciaCruzada(
                    origen=origen,
                    destino=destino,
                    tema=str(elemento.get("tema", "")).strip(),
                )
            )

        self._referencias = resultado
        self._indice_referencias = self._crear_indice(resultado)
        logger.info(
            "Referencias cruzadas cargadas: %d relaciones", len(resultado)
        )
        return list(resultado)

    @staticmethod
    def _crear_indice(
        relaciones: Sequence[ReferenciaCruzada],
    ) -> dict[str, list[ReferenciaCruzada]]:
        """Indexa cada relación por sus dos extremos."""
        indice: dict[str, list[ReferenciaCruzada]] = {}
        for relacion in relaciones:
            for referencia in (relacion.origen, relacion.destino):
                clave = normalizar_referencia(referencia)
                indice.setdefault(clave, []).append(relacion)
        return indice

    def referencias_de(self, referencia: str) -> list[ReferenciaCruzada]:
        """Devuelve las relaciones que tocan una referencia, en ambos sentidos."""
        self.cargar_referencias()
        assert self._indice_referencias is not None
        return list(self._indice_referencias.get(normalizar_referencia(referencia), []))

    def referencias_de_versiculo(
        self, libro: str, capitulo: int, numero: int
    ) -> list[ReferenciaCruzada]:
        """Devuelve las relaciones de un versículo concreto."""
        return self.referencias_de(f"{libro} {capitulo}:{numero}")

    def total_referencias(self) -> int:
        """Cantidad de relaciones cargadas."""
        return len(self.cargar_referencias())

    def resolver_referencia(self, referencia: str) -> dict[str, int] | None:
        """Busca una referencia en la base y devuelve libro, capítulo y versículo."""
        partes = parsear_referencia(referencia)
        if partes is None:
            return None
        libro, capitulo, numero = partes
        fila = self._base_datos.obtener_versiculo(libro, capitulo, numero)
        if fila is None:
            return None
        return {
            "libro_id": int(fila["libro_id"]),
            "capitulo": int(fila["capitulo"]),
            "numero": int(fila["numero"]),
        }

    # ------------------------------------------------------------------
    # Concordancia
    # ------------------------------------------------------------------

    def cargar_concordancia(self) -> list[EntradaConcordancia]:
        """Carga las entradas de la concordancia desde el JSON."""
        if self._concordancia is not None:
            return list(self._concordancia)

        if not self._ruta_concordancia.is_file():
            raise ErrorEstudio(
                f"No se encontró la concordancia: {self._ruta_concordancia}"
            )
        try:
            datos = json.loads(
                self._ruta_concordancia.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError) as exc:
            raise ErrorEstudio("No se pudo leer la concordancia") from exc

        entradas = datos.get("entradas", []) if isinstance(datos, dict) else []
        if not isinstance(entradas, list):
            raise ErrorEstudio("La concordancia no tiene una lista válida")

        resultado: list[EntradaConcordancia] = []
        for elemento in entradas:
            if not isinstance(elemento, dict):
                continue
            resultado.append(
                EntradaConcordancia(
                    codigo=str(elemento.get("codigo", "")).strip(),
                    idioma=str(elemento.get("idioma", "")).strip(),
                    lema=str(elemento.get("lema", "")).strip(),
                    transliteracion=str(
                        elemento.get("transliteracion", "")
                    ).strip(),
                    definicion=str(elemento.get("definicion", "")).strip(),
                    palabras_clave=tuple(
                        str(palabra)
                        for palabra in elemento.get("palabras_clave", [])
                        if str(palabra).strip()
                    ),
                )
            )
        self._concordancia = resultado
        logger.info("Concordancia cargada: %d entradas", len(resultado))
        return list(resultado)

    def palabras_clave(self, limite: int | None = None) -> list[str]:
        """Devuelve las palabras clave únicas de la concordancia, ordenadas."""
        palabras: dict[str, str] = {}
        for entrada in self.cargar_concordancia():
            for palabra in entrada.palabras_clave:
                clave = normalizar_texto(palabra)
                if clave and clave not in palabras:
                    palabras[clave] = palabra
        resultado = sorted(palabras.values(), key=normalizar_texto)
        if limite is not None:
            return resultado[: max(0, int(limite))]
        return resultado

    def buscar_concordancia(
        self, termino: str, limite: int = 20
    ) -> list[EntradaConcordancia]:
        """Busca entradas por palabra clave, lema, transliteración o definición.

        Las coincidencias exactas con una palabra clave se ordenan primero.
        """
        buscado = normalizar_texto(termino)
        if not buscado:
            return []

        puntuadas: list[tuple[int, int, EntradaConcordancia]] = []
        for posicion, entrada in enumerate(self.cargar_concordancia()):
            claves = [normalizar_texto(palabra) for palabra in entrada.palabras_clave]
            if buscado in claves:
                prioridad = 0
            elif any(clave.startswith(buscado) for clave in claves):
                prioridad = 1
            elif any(buscado in clave for clave in claves):
                prioridad = 2
            elif buscado in normalizar_texto(entrada.lema):
                prioridad = 3
            elif buscado in normalizar_texto(entrada.transliteracion):
                prioridad = 4
            elif buscado in normalizar_texto(entrada.definicion):
                prioridad = 5
            elif buscado == normalizar_texto(entrada.codigo):
                prioridad = 0
            else:
                continue
            puntuadas.append((prioridad, posicion, entrada))

        puntuadas.sort(key=lambda elemento: (elemento[0], elemento[1]))
        limite_seguro = max(1, int(limite))
        return [entrada for _, _, entrada in puntuadas[:limite_seguro]]

    def entrada_concordancia(self, codigo: str) -> EntradaConcordancia | None:
        """Devuelve una entrada por su código, por ejemplo ``H1``."""
        buscado = normalizar_texto(codigo)
        for entrada in self.cargar_concordancia():
            if normalizar_texto(entrada.codigo) == buscado:
                return entrada
        return None

    def sugerir_palabras(self, texto: str, limite: int = 12) -> list[str]:
        """Sugiere palabras clave de la concordancia presentes en un texto."""
        normalizado = normalizar_texto(texto)
        if not normalizado:
            return []
        sugeridas: list[str] = []
        vistas: set[str] = set()
        for entrada in self.cargar_concordancia():
            for palabra in entrada.palabras_clave:
                clave = normalizar_texto(palabra)
                if clave and clave not in vistas and clave in normalizado:
                    vistas.add(clave)
                    sugeridas.append(palabra)
        sugeridas.sort(key=lambda palabra: (-len(palabra), normalizar_texto(palabra)))
        return sugeridas[: max(0, int(limite))]

    # ------------------------------------------------------------------
    # Exportación
    # ------------------------------------------------------------------

    def exportar_notas(
        self,
        notas: Sequence[Nota],
        ruta: str | Path,
        formato: str = "txt",
    ) -> Path:
        """Exporta una lista de notas a texto plano o Markdown."""
        return exportar_notas(notas, ruta, formato)

    # ------------------------------------------------------------------
    # Auxiliares
    # ------------------------------------------------------------------

    def _asegurar_versiculo(self, versiculo_id: int) -> None:
        """Comprueba que el versículo exista antes de guardar datos."""
        fila = self._base_datos.consultar_uno(
            "SELECT id FROM versiculos WHERE id = ?", (int(versiculo_id),)
        )
        if fila is None:
            raise ErrorEstudio(
                f"El versículo {versiculo_id} no existe en la base de datos"
            )


# ---------------------------------------------------------------------------
# Conversión de filas y exportación
# ---------------------------------------------------------------------------


def _fila_a_nota(fila: object) -> Nota:
    """Convierte una fila SQLite en :class:`Nota`."""
    return Nota(
        id=int(fila["id"]),  # type: ignore[index]
        versiculo_id=int(fila["versiculo_id"]),  # type: ignore[index]
        contenido=str(fila["contenido"]),  # type: ignore[index]
        fecha_creacion=str(fila["fecha_creacion"]),  # type: ignore[index]
        fecha_modificacion=str(fila["fecha_modificacion"]),  # type: ignore[index]
        libro_id=int(fila["libro_id"]),  # type: ignore[index]
        libro=str(fila["libro"]),  # type: ignore[index]
        abreviatura=str(fila["abreviatura"]),  # type: ignore[index]
        capitulo=int(fila["capitulo"]),  # type: ignore[index]
        numero=int(fila["numero"]),  # type: ignore[index]
        texto_versiculo=str(fila["texto"]),  # type: ignore[index]
    )


def _fila_a_marcador(fila: object) -> Marcador:
    """Convierte una fila SQLite en :class:`Marcador`."""
    return Marcador(
        id=int(fila["id"]),  # type: ignore[index]
        versiculo_id=int(fila["versiculo_id"]),  # type: ignore[index]
        color=str(fila["color"]),  # type: ignore[index]
        fecha=str(fila["fecha"]),  # type: ignore[index]
        libro_id=int(fila["libro_id"]),  # type: ignore[index]
        libro=str(fila["libro"]),  # type: ignore[index]
        abreviatura=str(fila["abreviatura"]),  # type: ignore[index]
        capitulo=int(fila["capitulo"]),  # type: ignore[index]
        numero=int(fila["numero"]),  # type: ignore[index]
        texto_versiculo=str(fila["texto"]),  # type: ignore[index]
    )


def exportar_notas(
    notas: Sequence[Nota],
    ruta: str | Path,
    formato: str = "txt",
) -> Path:
    """Escribe las notas en un archivo ``.txt`` o ``.md``.

    Args:
        notas: Notas que se exportarán.
        ruta: Archivo de destino. Se crean los directorios que falten.
        formato: ``txt`` o ``md``. También se acepta ``.txt`` y ``.md``.

    Returns:
        La ruta final del archivo escrito.

    Raises:
        ErrorEstudio: Si el formato no es compatible.
    """
    extension = formato.lower().lstrip(".")
    if extension not in {"txt", "md"}:
        raise ErrorEstudio(
            f"Formato de exportación no válido: {formato}. Usa txt o md"
        )

    destino = Path(ruta)
    if not destino.suffix:
        destino = destino.with_suffix(f".{extension}")

    if extension == "md":
        lineas: list[str] = ["# Notas de BibliaPro", ""]
        if not notas:
            lineas.append("_No hay notas para exportar._")
        for nota in notas:
            lineas.extend(
                [
                    f"## {nota.referencia}",
                    "",
                    f"*Creada:* {nota.fecha_creacion}  ",
                    f"*Modificada:* {nota.fecha_modificacion}",
                    "",
                    nota.contenido,
                    "",
                    "---",
                    "",
                ]
            )
    else:
        lineas = ["Notas de BibliaPro", "=" * 72, ""]
        if not notas:
            lineas.append("No hay notas para exportar.")
        for nota in notas:
            lineas.extend(
                [
                    f"Referencia: {nota.referencia}",
                    f"Creada: {nota.fecha_creacion}",
                    f"Modificada: {nota.fecha_modificacion}",
                    "",
                    nota.contenido,
                    "",
                    "-" * 72,
                    "",
                ]
            )

    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text("\n".join(lineas).rstrip() + "\n", encoding="utf-8")
    except OSError as exc:
        raise ErrorEstudio(f"No se pudo escribir el archivo: {destino}") from exc
    logger.info("Notas exportadas a %s (%d)", destino, len(notas))
    return destino
