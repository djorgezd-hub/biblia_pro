"""Importación de textos bíblicos a la base de datos de BibliaPro.

El formato de entrada es texto plano UTF-8 con una línea por versículo::

    Libro|Capitulo|Versiculo|Texto

Se ignoran las líneas vacías y las que comienzan con ``#``. La importación se
realiza por lotes dentro de una única transacción por archivo.
"""

from __future__ import annotations

import logging
import sqlite3
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Final, Iterator

from core.database import Database, ErrorBaseDatos

logger = logging.getLogger(__name__)

TAMANO_LOTE_PREDETERMINADO: Final[int] = 1000


@dataclass(frozen=True, slots=True)
class Libro:
    """Datos canónicos de un libro de la Biblia."""

    id: int
    nombre: str
    abreviatura: str
    testamento: str
    orden: int


@dataclass(frozen=True, slots=True)
class ResultadoImportacion:
    """Resumen de una importación de texto bíblico."""

    archivo: Path
    versiculos_leidos: int
    versiculos_insertados: int
    libros_registrados: int
    lineas_omitidas: int


class ErrorImportacion(Exception):
    """Error controlado durante la lectura o inserción de un archivo bíblico."""


LIBROS: Final[tuple[Libro, ...]] = (
    Libro(1, "Génesis", "Gn", "Antiguo", 1),
    Libro(2, "Éxodo", "Éx", "Antiguo", 2),
    Libro(3, "Levítico", "Lv", "Antiguo", 3),
    Libro(4, "Números", "Nm", "Antiguo", 4),
    Libro(5, "Deuteronomio", "Dt", "Antiguo", 5),
    Libro(6, "Josué", "Jos", "Antiguo", 6),
    Libro(7, "Jueces", "Jue", "Antiguo", 7),
    Libro(8, "Rut", "Rt", "Antiguo", 8),
    Libro(9, "1 Samuel", "1 S", "Antiguo", 9),
    Libro(10, "2 Samuel", "2 S", "Antiguo", 10),
    Libro(11, "1 Reyes", "1 R", "Antiguo", 11),
    Libro(12, "2 Reyes", "2 R", "Antiguo", 12),
    Libro(13, "1 Crónicas", "1 Cr", "Antiguo", 13),
    Libro(14, "2 Crónicas", "2 Cr", "Antiguo", 14),
    Libro(15, "Esdras", "Esd", "Antiguo", 15),
    Libro(16, "Nehemías", "Neh", "Antiguo", 16),
    Libro(17, "Ester", "Est", "Antiguo", 17),
    Libro(18, "Job", "Job", "Antiguo", 18),
    Libro(19, "Salmos", "Sal", "Antiguo", 19),
    Libro(20, "Proverbios", "Pr", "Antiguo", 20),
    Libro(21, "Eclesiastés", "Ec", "Antiguo", 21),
    Libro(22, "Cantares", "Cnt", "Antiguo", 22),
    Libro(23, "Isaías", "Is", "Antiguo", 23),
    Libro(24, "Jeremías", "Jer", "Antiguo", 24),
    Libro(25, "Lamentaciones", "Lm", "Antiguo", 25),
    Libro(26, "Ezequiel", "Ez", "Antiguo", 26),
    Libro(27, "Daniel", "Dn", "Antiguo", 27),
    Libro(28, "Oseas", "Os", "Antiguo", 28),
    Libro(29, "Joel", "Jl", "Antiguo", 29),
    Libro(30, "Amós", "Am", "Antiguo", 30),
    Libro(31, "Obadías", "Abd", "Antiguo", 31),
    Libro(32, "Jonás", "Jon", "Antiguo", 32),
    Libro(33, "Miqueas", "Miq", "Antiguo", 33),
    Libro(34, "Nahúm", "Nah", "Antiguo", 34),
    Libro(35, "Habacuc", "Hab", "Antiguo", 35),
    Libro(36, "Sofonías", "Sof", "Antiguo", 36),
    Libro(37, "Hageo", "Hag", "Antiguo", 37),
    Libro(38, "Zacarías", "Zac", "Antiguo", 38),
    Libro(39, "Malaquías", "Mal", "Antiguo", 39),
    Libro(40, "Mateo", "Mt", "Nuevo", 40),
    Libro(41, "Marcos", "Mr", "Nuevo", 41),
    Libro(42, "Lucas", "Lc", "Nuevo", 42),
    Libro(43, "Juan", "Jn", "Nuevo", 43),
    Libro(44, "Hechos", "Hch", "Nuevo", 44),
    Libro(45, "Romanos", "Ro", "Nuevo", 45),
    Libro(46, "1 Corintios", "1 Co", "Nuevo", 46),
    Libro(47, "2 Corintios", "2 Co", "Nuevo", 47),
    Libro(48, "Gálatas", "Gá", "Nuevo", 48),
    Libro(49, "Efesios", "Ef", "Nuevo", 49),
    Libro(50, "Filipenses", "Fil", "Nuevo", 50),
    Libro(51, "Colosenses", "Col", "Nuevo", 51),
    Libro(52, "1 Tesalonicenses", "1 Ts", "Nuevo", 52),
    Libro(53, "2 Tesalonicenses", "2 Ts", "Nuevo", 53),
    Libro(54, "1 Timoteo", "1 Ti", "Nuevo", 54),
    Libro(55, "2 Timoteo", "2 Ti", "Nuevo", 55),
    Libro(56, "Tito", "Tit", "Nuevo", 56),
    Libro(57, "Filemón", "Flm", "Nuevo", 57),
    Libro(58, "Hebreos", "He", "Nuevo", 58),
    Libro(59, "Santiago", "Stg", "Nuevo", 59),
    Libro(60, "1 Pedro", "1 P", "Nuevo", 60),
    Libro(61, "2 Pedro", "2 P", "Nuevo", 61),
    Libro(62, "1 Juan", "1 Jn", "Nuevo", 62),
    Libro(63, "2 Juan", "2 Jn", "Nuevo", 63),
    Libro(64, "3 Juan", "3 Jn", "Nuevo", 64),
    Libro(65, "Judas", "Jud", "Nuevo", 65),
    Libro(66, "Apocalipsis", "Ap", "Nuevo", 66),
)


def _normalizar(texto: str) -> str:
    """Normaliza un nombre para compararlo sin tildes ni mayúsculas."""
    limpio = " ".join(texto.split())
    descompuesto = unicodedata.normalize("NFKD", limpio)
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c))
    return sin_tildes.casefold()


class ImportadorBiblia:
    """Lee archivos con formato ``Libro|Capitulo|Versiculo|Texto``."""

    def __init__(
        self,
        base_datos: Database,
        tamano_lote: int = TAMANO_LOTE_PREDETERMINADO,
    ) -> None:
        """Configura el importador.

        Args:
            base_datos: Instancia de :class:`Database` ya inicializada.
            tamano_lote: Cantidad de versículos que se insertan por lote.
        """
        if tamano_lote <= 0:
            raise ValueError("El tamaño de lote debe ser mayor que cero")
        self._base_datos = base_datos
        self._tamano_lote = tamano_lote

    def importar_archivo(self, ruta: str | Path) -> ResultadoImportacion:
        """Importa un archivo completo de versículos.

        La operación es idempotente: si un versículo ya existe, su texto se
        actualiza. Todos los cambios del archivo se confirman en una sola
        transacción.

        Args:
            ruta: Ruta del archivo de texto a importar.

        Returns:
            Un :class:`ResultadoImportacion` con las cifras de la operación.

        Raises:
            ErrorImportacion: Si el archivo no existe, tiene líneas inválidas o
                falla la inserción en la base de datos.
        """
        archivo = Path(ruta).expanduser()
        if not archivo.is_file():
            raise ErrorImportacion(f"No existe el archivo: {archivo}")

        libros_registrados = self.registrar_libros()
        mapa_libros = self._mapa_libros()
        antes = self._base_datos.contar_versiculos()

        leidos = 0
        omitidos = 0
        lote: list[tuple[int, int, int, str]] = []

        try:
            with self._base_datos.conexion:
                for libro_id, capitulo, numero, texto in self._iterar_versiculos(
                    archivo, mapa_libros
                ):
                    lote.append((libro_id, capitulo, numero, texto))
                    leidos += 1
                    if len(lote) >= self._tamano_lote:
                        self._insertar_lote(lote)
                        lote.clear()

                if lote:
                    self._insertar_lote(lote)
        except sqlite3.Error as exc:
            logger.exception("Error al importar el archivo %s", archivo)
            raise ErrorImportacion(
                f"Error de base de datos al importar {archivo.name}"
            ) from exc

        omitidos = self._contar_lineas_omitidas(archivo)
        despues = self._base_datos.contar_versiculos()
        resultado = ResultadoImportacion(
            archivo=archivo,
            versiculos_leidos=leidos,
            versiculos_insertados=despues - antes,
            libros_registrados=libros_registrados,
            lineas_omitidas=omitidos,
        )
        logger.info(
            "Importación terminada: %s (%d versículos, %d nuevos)",
            archivo.name,
            resultado.versiculos_leidos,
            resultado.versiculos_insertados,
        )
        return resultado

    def registrar_libros(self) -> int:
        """Inserta los 66 libros canónicos que aún no existan.

        Returns:
            Cantidad de libros presentes en la base de datos.
        """
        try:
            with self._base_datos.conexion:
                self._base_datos.conexion.executemany(
                    """
                    INSERT OR IGNORE INTO libros
                        (id, nombre, abreviatura, testamento, orden)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            libro.id,
                            libro.nombre,
                            libro.abreviatura,
                            libro.testamento,
                            libro.orden,
                        )
                        for libro in LIBROS
                    ],
                )
        except sqlite3.Error as exc:
            logger.exception("No se pudieron registrar los libros canónicos")
            raise ErrorImportacion("No se pudieron registrar los libros") from exc

        fila = self._base_datos.consultar_uno("SELECT COUNT(*) AS total FROM libros")
        return int(fila["total"]) if fila is not None else 0

    def _mapa_libros(self) -> dict[str, int]:
        """Construye un índice de nombres y abreviaturas hacia el id del libro."""
        mapa: dict[str, int] = {}
        for fila in self._base_datos.consultar(
            "SELECT id, nombre, abreviatura FROM libros"
        ):
            mapa[_normalizar(fila["nombre"])] = int(fila["id"])
            mapa[_normalizar(fila["abreviatura"])] = int(fila["id"])
        return mapa

    def _iterar_versiculos(
        self, archivo: Path, mapa_libros: dict[str, int]
    ) -> Iterator[tuple[int, int, int, str]]:
        """Genera tuplas ``(libro_id, capítulo, versículo, texto)``."""
        with archivo.open(encoding="utf-8-sig") as entrada:
            for numero_linea, linea in enumerate(entrada, start=1):
                limpia = linea.strip()
                if not limpia or limpia.startswith("#"):
                    continue

                partes = limpia.split("|")
                if len(partes) != 4:
                    raise ErrorImportacion(
                        f"Línea {numero_linea}: se esperaban 4 campos separados por '|'"
                    )

                nombre_libro, capitulo_texto, numero_texto, texto = (
                    parte.strip() for parte in partes
                )
                libro_id = mapa_libros.get(_normalizar(nombre_libro))
                if libro_id is None:
                    raise ErrorImportacion(
                        f"Línea {numero_linea}: libro desconocido '{nombre_libro}'"
                    )

                try:
                    capitulo = int(capitulo_texto)
                    numero = int(numero_texto)
                except ValueError as exc:
                    raise ErrorImportacion(
                        f"Línea {numero_linea}: capítulo o versículo no numérico"
                    ) from exc

                if capitulo <= 0 or numero <= 0:
                    raise ErrorImportacion(
                        f"Línea {numero_linea}: capítulo y versículo deben ser positivos"
                    )
                if not texto:
                    raise ErrorImportacion(
                        f"Línea {numero_linea}: el texto del versículo está vacío"
                    )

                yield libro_id, capitulo, numero, texto

    def _insertar_lote(self, lote: list[tuple[int, int, int, str]]) -> None:
        """Inserta o actualiza un lote de versículos dentro de la transacción activa."""
        self._base_datos.conexion.executemany(
            """
            INSERT INTO versiculos (libro_id, capitulo, numero, texto)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (libro_id, capitulo, numero)
            DO UPDATE SET texto = excluded.texto
            """,
            lote,
        )

    @staticmethod
    def _contar_lineas_omitidas(archivo: Path) -> int:
        """Cuenta líneas vacías o comentarios del archivo."""
        omitidas = 0
        with archivo.open(encoding="utf-8-sig") as entrada:
            for linea in entrada:
                limpia = linea.strip()
                if not limpia or limpia.startswith("#"):
                    omitidas += 1
        return omitidas


def importar_archivo(
    ruta: str | Path, base_datos: Database | None = None
) -> ResultadoImportacion:
    """Función de conveniencia para importar un archivo bíblico.

    Args:
        ruta: Ruta del archivo con formato de versículos.
        base_datos: Base de datos de destino. Si se omite, se crea una nueva
            usando la ruta configurada y se cierra al terminar.

    Returns:
        El resumen de la importación.
    """
    if base_datos is not None:
        return ImportadorBiblia(base_datos).importar_archivo(ruta)

    try:
        with Database() as propia:
            return ImportadorBiblia(propia).importar_archivo(ruta)
    except ErrorBaseDatos as exc:
        raise ErrorImportacion("No se pudo abrir la base de datos") from exc
