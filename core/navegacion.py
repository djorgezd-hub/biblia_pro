"""Lógica pura de navegación entre capítulos de la Biblia.

No depende de la base de datos ni de la interfaz: recibe el identificador
canónico del libro (1 = Génesis, 66 = Apocalipsis) y el capítulo actual.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

# Cantidad de capítulos de cada libro, en orden canónico (1 a 66).
CAPITULOS_POR_LIBRO: Final[tuple[int, ...]] = (
    50,  # Génesis
    40,  # Éxodo
    27,  # Levítico
    36,  # Números
    34,  # Deuteronomio
    24,  # Josué
    21,  # Jueces
    4,   # Rut
    31,  # 1 Samuel
    24,  # 2 Samuel
    22,  # 1 Reyes
    25,  # 2 Reyes
    29,  # 1 Crónicas
    36,  # 2 Crónicas
    10,  # Esdras
    13,  # Nehemías
    10,  # Ester
    42,  # Job
    150, # Salmos
    31,  # Proverbios
    12,  # Eclesiastés
    8,   # Cantares
    66,  # Isaías
    52,  # Jeremías
    5,   # Lamentaciones
    48,  # Ezequiel
    12,  # Daniel
    14,  # Oseas
    3,   # Joel
    9,   # Amós
    1,   # Obadías
    4,   # Jonás
    7,   # Miqueas
    3,   # Nahúm
    3,   # Habacuc
    3,   # Sofonías
    2,   # Hageo
    14,  # Zacarías
    4,   # Malaquías
    28,  # Mateo
    16,  # Marcos
    24,  # Lucas
    21,  # Juan
    28,  # Hechos
    16,  # Romanos
    16,  # 1 Corintios
    13,  # 2 Corintios
    6,   # Gálatas
    6,   # Efesios
    4,   # Filipenses
    4,   # Colosenses
    5,   # 1 Tesalonicenses
    3,   # 2 Tesalonicenses
    6,   # 1 Timoteo
    4,   # 2 Timoteo
    3,   # Tito
    1,   # Filemón
    13,  # Hebreos
    5,   # Santiago
    5,   # 1 Pedro
    3,   # 2 Pedro
    5,   # 1 Juan
    1,   # 2 Juan
    1,   # 3 Juan
    1,   # Judas
    22,  # Apocalipsis
)

TOTAL_LIBROS: Final[int] = len(CAPITULOS_POR_LIBRO)
TOTAL_CAPITULOS: Final[int] = sum(CAPITULOS_POR_LIBRO)


@dataclass(frozen=True, slots=True)
class Referencia:
    """Ubicación de un capítulo bíblico."""

    libro_id: int
    capitulo: int


def total_capitulos(libro_id: int) -> int:
    """Devuelve la cantidad de capítulos de un libro.

    Args:
        libro_id: Identificador canónico del libro (1 a 66).

    Raises:
        ValueError: Si el identificador está fuera del canon.
    """
    if not 1 <= libro_id <= TOTAL_LIBROS:
        raise ValueError(f"Libro fuera de rango: {libro_id}")
    return CAPITULOS_POR_LIBRO[libro_id - 1]


def validar_referencia(libro_id: int, capitulo: int) -> Referencia:
    """Valida que un capítulo exista dentro del libro indicado.

    Raises:
        ValueError: Si el libro o el capítulo están fuera de rango.
    """
    total = total_capitulos(libro_id)
    if not 1 <= capitulo <= total:
        raise ValueError(
            f"Capítulo fuera de rango para el libro {libro_id}: {capitulo}"
        )
    return Referencia(libro_id=libro_id, capitulo=capitulo)


def limitar_referencia(libro_id: int, capitulo: int) -> Referencia:
    """Ajusta una referencia a los límites válidos del libro."""
    total = total_capitulos(libro_id)
    return Referencia(libro_id=libro_id, capitulo=max(1, min(capitulo, total)))


def primera_referencia() -> Referencia:
    """Devuelve el primer capítulo de la Biblia: Génesis 1."""
    return Referencia(libro_id=1, capitulo=1)


def ultima_referencia() -> Referencia:
    """Devuelve el último capítulo de la Biblia: Apocalipsis 22."""
    return Referencia(libro_id=TOTAL_LIBROS, capitulo=CAPITULOS_POR_LIBRO[-1])


def capitulo_anterior(libro_id: int, capitulo: int) -> Referencia | None:
    """Calcula el capítulo anterior, con paso entre libros.

    Args:
        libro_id: Identificador canónico del libro actual.
        capitulo: Capítulo actual, dentro del rango del libro.

    Returns:
        La referencia anterior, o ``None`` si se está en Génesis 1.

    Raises:
        ValueError: Si la referencia actual no es válida.
    """
    actual = validar_referencia(libro_id, capitulo)
    if actual.capitulo > 1:
        return Referencia(actual.libro_id, actual.capitulo - 1)

    if actual.libro_id == 1:
        return None

    libro_anterior = actual.libro_id - 1
    return Referencia(libro_anterior, total_capitulos(libro_anterior))


def capitulo_siguiente(libro_id: int, capitulo: int) -> Referencia | None:
    """Calcula el capítulo siguiente, con paso entre libros.

    Args:
        libro_id: Identificador canónico del libro actual.
        capitulo: Capítulo actual, dentro del rango del libro.

    Returns:
        La referencia siguiente, o ``None`` si se está en Apocalipsis 22.

    Raises:
        ValueError: Si la referencia actual no es válida.
    """
    actual = validar_referencia(libro_id, capitulo)
    total = total_capitulos(actual.libro_id)
    if actual.capitulo < total:
        return Referencia(actual.libro_id, actual.capitulo + 1)

    if actual.libro_id == TOTAL_LIBROS:
        return None

    return Referencia(actual.libro_id + 1, 1)


def es_primera(libro_id: int, capitulo: int) -> bool:
    """Indica si la referencia corresponde a Génesis 1."""
    return libro_id == 1 and capitulo == 1


def es_ultima(libro_id: int, capitulo: int) -> bool:
    """Indica si la referencia corresponde a Apocalipsis 22."""
    return libro_id == TOTAL_LIBROS and capitulo == CAPITULOS_POR_LIBRO[-1]
