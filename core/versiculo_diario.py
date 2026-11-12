"""Selección y registro del versículo diario de BibliaPro.

La selección es determinista: para una misma fecha y la misma lista de
versículos siempre se devuelve el mismo texto. Cuando la fecha avanza más allá
de la cantidad de versículos disponibles, la selección vuelve a comenzar.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final, Sequence

from config import RUTA_VERSICULOS_DIARIOS
from core.database import Database, ErrorBaseDatos

logger = logging.getLogger(__name__)

MINIMO_VERSICULOS: Final[int] = 365

DIAS_SEMANA: Final[tuple[str, ...]] = (
    "lunes",
    "martes",
    "miércoles",
    "jueves",
    "viernes",
    "sábado",
    "domingo",
)

MESES: Final[tuple[str, ...]] = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


class ErrorVersiculoDiario(Exception):
    """Error controlado al cargar, seleccionar o registrar el versículo diario."""


@dataclass(frozen=True, slots=True)
class VersiculoDiario:
    """Versículo que se muestra en la tarjeta diaria."""

    libro_id: int
    libro: str
    capitulo: int
    versiculo: int
    texto: str

    @property
    def referencia(self) -> str:
        """Referencia legible, por ejemplo ``Juan 3:16``."""
        return f"{self.libro} {self.capitulo}:{self.versiculo}"

    @property
    def texto_completo(self) -> str:
        """Texto con la referencia al final, listo para copiar."""
        return f"{self.texto} — {self.referencia}"


def formatear_fecha_es(fecha: date) -> str:
    """Devuelve una fecha larga en español sin depender del idioma del sistema.

    Args:
        fecha: Fecha que se desea presentar.

    Returns:
        Texto como ``miércoles, 11 de noviembre de 2026``.
    """
    dia_semana = DIAS_SEMANA[fecha.weekday()]
    mes = MESES[fecha.month - 1]
    return f"{dia_semana}, {fecha.day} de {mes} de {fecha.year}"


def cargar_versiculos(
    ruta: str | Path = RUTA_VERSICULOS_DIARIOS,
) -> tuple[VersiculoDiario, ...]:
    """Lee y valida el archivo JSON con los versículos diarios.

    Args:
        ruta: Ruta del archivo ``versiculos_diarios.json``.

    Returns:
        La lista de versículos en el orden en que aparecen en el archivo.

    Raises:
        ErrorVersiculoDiario: Si el archivo falta, está mal formado o no
            contiene la cantidad mínima de versículos.
    """
    archivo = Path(ruta).expanduser()
    if not archivo.is_file():
        raise ErrorVersiculoDiario(f"No existe el archivo: {archivo}")

    try:
        contenido = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        logger.exception("No se pudo leer %s", archivo)
        raise ErrorVersiculoDiario(
            f"No se pudo leer el archivo de versículos diarios: {archivo.name}"
        ) from exc

    if not isinstance(contenido, dict):
        raise ErrorVersiculoDiario("El archivo de versículos diarios no es un objeto")

    crudos = contenido.get("versiculos")
    if not isinstance(crudos, list):
        raise ErrorVersiculoDiario("El archivo no contiene la lista 'versiculos'")

    versiculos: list[VersiculoDiario] = []
    for indice, crudo in enumerate(crudos, start=1):
        versiculos.append(_convertir_entrada(crudo, indice))

    if len(versiculos) < MINIMO_VERSICULOS:
        raise ErrorVersiculoDiario(
            "Se necesitan al menos "
            f"{MINIMO_VERSICULOS} versículos diarios y hay {len(versiculos)}"
        )

    return tuple(versiculos)


def _convertir_entrada(crudo: Any, indice: int) -> VersiculoDiario:
    """Convierte una entrada JSON en :class:`VersiculoDiario`."""
    if not isinstance(crudo, dict):
        raise ErrorVersiculoDiario(f"La entrada {indice} no es un objeto")

    try:
        libro_id = int(crudo["libro_id"])
        libro = str(crudo["libro"]).strip()
        capitulo = int(crudo["capitulo"])
        versiculo = int(crudo["versiculo"])
        texto = str(crudo["texto"]).strip()
    except (KeyError, TypeError, ValueError) as exc:
        raise ErrorVersiculoDiario(f"La entrada {indice} está incompleta") from exc

    if not 1 <= libro_id <= 66:
        raise ErrorVersiculoDiario(
            f"La entrada {indice} tiene un libro fuera de rango: {libro_id}"
        )
    if not libro or capitulo <= 0 or versiculo <= 0 or not texto:
        raise ErrorVersiculoDiario(f"La entrada {indice} tiene valores inválidos")

    return VersiculoDiario(
        libro_id=libro_id,
        libro=libro,
        capitulo=capitulo,
        versiculo=versiculo,
        texto=texto,
    )


def versiculo_para_fecha(
    fecha: date, versiculos: Sequence[VersiculoDiario]
) -> VersiculoDiario:
    """Selecciona el versículo correspondiente a una fecha.

    La posición se calcula con el número ordinal de la fecha, de modo que la
    misma fecha siempre produce el mismo versículo. Al superar la cantidad de
    entradas, la selección continúa desde el principio (ciclo).

    Args:
        fecha: Fecha de la consulta.
        versiculos: Lista ordenada de versículos disponibles.

    Raises:
        ErrorVersiculoDiario: Si la lista está vacía.
    """
    if not versiculos:
        raise ErrorVersiculoDiario("La lista de versículos diarios está vacía")
    return versiculos[fecha.toordinal() % len(versiculos)]


class ServicioVersiculoDiario:
    """Carga el dataset diario y lo sincroniza con la base de datos."""

    def __init__(
        self,
        base_datos: Database,
        ruta: str | Path = RUTA_VERSICULOS_DIARIOS,
    ) -> None:
        """Carga los versículos y conserva la conexión a la base de datos.

        Args:
            base_datos: Base de datos donde se sembrarán los textos y se
                guardará el registro diario.
            ruta: Ruta del archivo JSON con los versículos.
        """
        self._base_datos = base_datos
        self._ruta = Path(ruta).expanduser()
        self._versiculos = cargar_versiculos(self._ruta)

    @property
    def ruta(self) -> Path:
        """Ruta del archivo de versículos en uso."""
        return self._ruta

    @property
    def versiculos(self) -> tuple[VersiculoDiario, ...]:
        """Lista completa de versículos diarios cargados."""
        return self._versiculos

    def obtener(self, fecha: date | None = None) -> VersiculoDiario:
        """Devuelve el versículo que corresponde a la fecha indicada.

        Args:
            fecha: Fecha de consulta. Si se omite, se usa el día actual.
        """
        return versiculo_para_fecha(fecha or date.today(), self._versiculos)

    def sembrar(self) -> int:
        """Inserta en ``versiculos`` los textos diarios que todavía falten.

        La operación no sobrescribe textos ya importados: usa ``INSERT OR
        IGNORE`` para que una Biblia completa conserve siempre prioridad.

        Returns:
            Cantidad de versículos diarios disponibles en la base de datos.

        Raises:
            ErrorVersiculoDiario: Si la base no tiene los libros canónicos o
                los identificadores del JSON no coinciden con ella.
        """
        ids_libros = self._mapa_libros()
        filas: list[tuple[int, int, int, str]] = []

        for versiculo in self._versiculos:
            libro_id = ids_libros.get(versiculo.libro)
            if libro_id is None:
                raise ErrorVersiculoDiario(
                    f"La base de datos no contiene el libro '{versiculo.libro}'"
                )
            if libro_id != versiculo.libro_id:
                raise ErrorVersiculoDiario(
                    "El identificador de "
                    f"'{versiculo.libro}' no coincide con la base de datos "
                    f"({versiculo.libro_id} != {libro_id})"
                )
            filas.append(
                (
                    libro_id,
                    versiculo.capitulo,
                    versiculo.versiculo,
                    versiculo.texto,
                )
            )

        try:
            self._base_datos.ejecutar_muchos(
                """
                INSERT OR IGNORE INTO versiculos
                    (libro_id, capitulo, numero, texto)
                VALUES (?, ?, ?, ?)
                """,
                filas,
            )
        except ErrorBaseDatos as exc:
            logger.exception("No se pudieron sembrar los versículos diarios")
            raise ErrorVersiculoDiario(
                "No se pudieron sembrar los versículos diarios"
            ) from exc

        return len(filas)

    def registrar_dia(self, fecha: date | None = None) -> VersiculoDiario:
        """Guarda en ``versiculo_diario`` la selección de una fecha.

        Si el texto aún no existe en la base de datos, se siembra el dataset
        completo antes de registrar.

        Args:
            fecha: Fecha que se desea registrar. Por defecto, hoy.

        Returns:
            El versículo seleccionado y registrado.

        Raises:
            ErrorVersiculoDiario: Si no se puede sembrar o registrar el texto.
        """
        dia = fecha or date.today()
        versiculo = self.obtener(dia)

        fila = self._base_datos.obtener_versiculo(
            versiculo.libro_id, versiculo.capitulo, versiculo.versiculo
        )
        if fila is None:
            self.sembrar()
            fila = self._base_datos.obtener_versiculo(
                versiculo.libro_id, versiculo.capitulo, versiculo.versiculo
            )

        if fila is None:
            raise ErrorVersiculoDiario(
                f"No se encontró {versiculo.referencia} en la base de datos"
            )

        try:
            self._base_datos.registrar_versiculo_diario(
                dia.isoformat(), int(fila["id"])
            )
        except ErrorBaseDatos as exc:
            logger.exception("No se pudo registrar el versículo del día %s", dia)
            raise ErrorVersiculoDiario(
                "No se pudo guardar el registro del versículo diario"
            ) from exc

        return versiculo

    def _mapa_libros(self) -> dict[str, int]:
        """Devuelve un índice de nombre canónico a identificador."""
        libros = self._base_datos.obtener_libros()
        if not libros:
            raise ErrorVersiculoDiario("La base de datos no contiene libros")
        return {str(fila["nombre"]): int(fila["id"]) for fila in libros}
