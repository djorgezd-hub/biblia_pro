"""Verificación de que la Biblia cargada está completa.

La Reina-Valera 1909 completa tiene **31 102 versículos**: 23 145 en el Antiguo
Testamento y 7 957 en el Nuevo. Este módulo compara esa referencia canónica con
lo que hay realmente en la base de datos y prepara un informe legible con los
libros que faltan o están incompletos.

La lógica no depende de Tkinter y puede probarse con conteos en memoria.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence

from core.database import Database

TOTAL_VERSICULOS_RV1909: int = 31_102
TOTAL_ANTIGUO_TESTAMENTO: int = 23_145
TOTAL_NUEVO_TESTAMENTO: int = 7_957

# Nombre canónico y cantidad de versículos de cada libro (RV1909).
CONTEOS_CANONICOS: tuple[tuple[str, int], ...] = (
    ("Génesis", 1533),
    ("Éxodo", 1213),
    ("Levítico", 859),
    ("Números", 1288),
    ("Deuteronomio", 959),
    ("Josué", 658),
    ("Jueces", 618),
    ("Rut", 85),
    ("1 Samuel", 810),
    ("2 Samuel", 695),
    ("1 Reyes", 816),
    ("2 Reyes", 719),
    ("1 Crónicas", 942),
    ("2 Crónicas", 822),
    ("Esdras", 280),
    ("Nehemías", 406),
    ("Ester", 167),
    ("Job", 1070),
    ("Salmos", 2461),
    ("Proverbios", 915),
    ("Eclesiastés", 222),
    ("Cantares", 117),
    ("Isaías", 1292),
    ("Jeremías", 1364),
    ("Lamentaciones", 154),
    ("Ezequiel", 1273),
    ("Daniel", 357),
    ("Oseas", 197),
    ("Joel", 73),
    ("Amós", 146),
    ("Obadías", 21),
    ("Jonás", 48),
    ("Miqueas", 105),
    ("Nahúm", 47),
    ("Habacuc", 56),
    ("Sofonías", 53),
    ("Hageo", 38),
    ("Zacarías", 211),
    ("Malaquías", 55),
    ("Mateo", 1071),
    ("Marcos", 678),
    ("Lucas", 1151),
    ("Juan", 879),
    ("Hechos", 1007),
    ("Romanos", 433),
    ("1 Corintios", 437),
    ("2 Corintios", 257),
    ("Gálatas", 149),
    ("Efesios", 155),
    ("Filipenses", 104),
    ("Colosenses", 95),
    ("1 Tesalonicenses", 89),
    ("2 Tesalonicenses", 47),
    ("1 Timoteo", 113),
    ("2 Timoteo", 83),
    ("Tito", 46),
    ("Filemón", 25),
    ("Hebreos", 303),
    ("Santiago", 108),
    ("1 Pedro", 105),
    ("2 Pedro", 61),
    ("1 Juan", 105),
    ("2 Juan", 13),
    ("3 Juan", 14),
    ("Judas", 25),
    ("Apocalipsis", 404),
)


@dataclass(frozen=True, slots=True)
class ConteoLibro:
    """Comparación entre los versículos esperados y los cargados de un libro."""

    orden: int
    nombre: str
    esperado: int
    cargado: int

    @property
    def diferencia(self) -> int:
        """Versículos que faltan (negativo) o sobran (positivo)."""
        return self.cargado - self.esperado

    @property
    def completo(self) -> bool:
        """Indica si el libro tiene exactamente los versículos esperados."""
        return self.cargado == self.esperado

    @property
    def falta(self) -> bool:
        """Indica si el libro no tiene ningún versículo cargado."""
        return self.cargado == 0

    @property
    def estado(self) -> str:
        """Descripción breve del estado del libro."""
        if self.completo:
            return "completo"
        if self.cargado == 0:
            return "falta"
        if self.cargado < self.esperado:
            return "incompleto"
        return "excedido"


@dataclass(frozen=True, slots=True)
class InformeVerificacion:
    """Resultado completo de comparar la base con la referencia RV1909."""

    libros: tuple[ConteoLibro, ...]
    total_esperado: int = TOTAL_VERSICULOS_RV1909
    total_cargado: int = 0

    @property
    def coincide(self) -> bool:
        """Indica si la base tiene exactamente los 31 102 versículos."""
        return (
            self.total_cargado == self.total_esperado
            and all(libro.completo for libro in self.libros)
        )

    @property
    def libros_faltantes(self) -> tuple[ConteoLibro, ...]:
        """Libros sin ningún versículo cargado."""
        return tuple(libro for libro in self.libros if libro.falta)

    @property
    def libros_incompletos(self) -> tuple[ConteoLibro, ...]:
        """Libros con algunos versículos, pero menos de los esperados."""
        return tuple(
            libro
            for libro in self.libros
            if 0 < libro.cargado < libro.esperado
        )

    @property
    def libros_excedidos(self) -> tuple[ConteoLibro, ...]:
        """Libros con más versículos de los que tiene la referencia."""
        return tuple(libro for libro in self.libros if libro.cargado > libro.esperado)

    @property
    def versiculos_faltantes(self) -> int:
        """Cantidad total de versículos que faltan para completar la Biblia."""
        return max(0, self.total_esperado - self.total_cargado)


def _normalizar_conteos(
    conteos: Mapping[str, int] | Iterable[tuple[str, int]],
) -> dict[str, int]:
    """Convierte los conteos recibidos en un diccionario por nombre de libro."""
    if isinstance(conteos, Mapping):
        elementos = conteos.items()
    else:
        elementos = conteos
    return {str(nombre): int(total) for nombre, total in elementos}


def verificar_desde_conteos(
    conteos: Mapping[str, int] | Iterable[tuple[str, int]],
) -> InformeVerificacion:
    """Compara un conjunto de conteos con la referencia canónica.

    Args:
        conteos: Pares ``(nombre del libro, versículos cargados)``. Los libros
            que no aparezcan se consideran vacíos.

    Returns:
        Un informe con el detalle por libro y el total cargado.
    """
    cargados = _normalizar_conteos(conteos)
    libros = tuple(
        ConteoLibro(
            orden=indice,
            nombre=nombre,
            esperado=esperado,
            cargado=cargados.get(nombre, 0),
        )
        for indice, (nombre, esperado) in enumerate(CONTEOS_CANONICOS, start=1)
    )
    return InformeVerificacion(
        libros=libros,
        total_esperado=TOTAL_VERSICULOS_RV1909,
        total_cargado=sum(libro.cargado for libro in libros),
    )


def verificar_biblia(base_datos: Database) -> InformeVerificacion:
    """Cuenta los versículos de la base y los compara con la RV1909.

    Args:
        base_datos: Conexión abierta a la base de datos de BibliaPro.

    Returns:
        El informe con el conteo real por libro y el total.
    """
    filas: Sequence[object] = base_datos.consultar(
        """
        SELECT l.nombre AS nombre, COUNT(v.id) AS total
        FROM libros AS l
        LEFT JOIN versiculos AS v ON v.libro_id = l.id
        GROUP BY l.id
        ORDER BY l.orden
        """
    )
    conteos: dict[str, int] = {}
    for fila in filas:
        nombre = str(fila["nombre"])  # type: ignore[index]
        conteos[nombre] = int(fila["total"])  # type: ignore[index]
    return verificar_desde_conteos(conteos)


def formatear_informe(informe: InformeVerificacion) -> str:
    """Devuelve un informe de texto con totales y libros pendientes."""
    lineas = [
        "Verificación de la Biblia (Reina-Valera 1909)",
        "=" * 52,
        f"Versículos esperados: {informe.total_esperado:,}".replace(",", " "),
        f"Versículos cargados:  {informe.total_cargado:,}".replace(",", " "),
        f"Faltan:               {informe.versiculos_faltantes:,}".replace(",", " "),
        "",
        f"{'#':>2}  {'Libro':<22} {'Cargados':>9} {'Esperados':>10}  Estado",
        "-" * 52,
    ]
    for libro in informe.libros:
        lineas.append(
            f"{libro.orden:>2}  {libro.nombre:<22} {libro.cargado:>9} "
            f"{libro.esperado:>10}  {libro.estado}"
        )

    lineas.append("")
    if informe.coincide:
        lineas.append("✔ La Biblia está completa: coinciden los 31 102 versículos.")
        return "\n".join(lineas)

    faltantes = informe.libros_faltantes
    incompletos = informe.libros_incompletos
    excedidos = informe.libros_excedidos

    if faltantes:
        nombres = ", ".join(libro.nombre for libro in faltantes)
        lineas.append(f"✘ Libros sin versículos ({len(faltantes)}): {nombres}")
    if incompletos:
        detalle = ", ".join(
            f"{libro.nombre} ({libro.cargado}/{libro.esperado})"
            for libro in incompletos
        )
        lineas.append(f"✘ Libros incompletos ({len(incompletos)}): {detalle}")
    if excedidos:
        detalle = ", ".join(
            f"{libro.nombre} ({libro.cargado}/{libro.esperado})"
            for libro in excedidos
        )
        lineas.append(f"✘ Libros con versículos de más ({len(excedidos)}): {detalle}")
    lineas.append(
        "Importa la Biblia completa con data/importador.py para alcanzar "
        f"los {TOTAL_VERSICULOS_RV1909} versículos."
    )
    return "\n".join(lineas)


__all__ = [
    "CONTEOS_CANONICOS",
    "ConteoLibro",
    "InformeVerificacion",
    "TOTAL_ANTIGUO_TESTAMENTO",
    "TOTAL_NUEVO_TESTAMENTO",
    "TOTAL_VERSICULOS_RV1909",
    "formatear_informe",
    "verificar_biblia",
    "verificar_desde_conteos",
]
