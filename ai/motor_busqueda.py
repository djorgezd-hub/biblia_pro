"""Selección del motor de búsqueda vectorial: Rust o NumPy.

El módulo nativo ``biblia_rust`` es opcional. Si está instalado, se usa para
calcular las similitudes coseno; si no, se recurre a la implementación NumPy
de la Fase 4, que es la referencia. El motor elegido se registra en el log la
primera vez que se consulta.

La interfaz pública es deliberadamente pequeña:

* :func:`motor_rust_disponible` indica si el módulo nativo está usable.
* :func:`nombre_motor` devuelve un nombre legible para el log y la interfaz.
* :func:`top_k_similares` devuelve ``[(indice, similitud), ...]`` ordenado.
"""

from __future__ import annotations

import importlib
import logging
from typing import Sequence

import numpy as np

from config import NOMBRE_MODULO_RUST

logger = logging.getLogger(__name__)

_MOTOR_REGISTRADO: bool = False
_MODULO_RUST: object | None = None


class ErrorDimension(ValueError):
    """Error de dimensiones incompatible entre la matriz y la consulta."""


def _cargar_modulo_rust() -> object | None:
    """Intenta importar el módulo nativo y comprueba su interfaz."""
    try:
        modulo = importlib.import_module(NOMBRE_MODULO_RUST)
    except ImportError:
        logger.debug(
            "No se encontró el módulo nativo %s; se usará NumPy",
            NOMBRE_MODULO_RUST,
        )
        return None
    except Exception:  # noqa: BLE001 - una DLL rota no debe tumbar la app
        logger.exception(
            "El módulo nativo %s existe pero no se pudo cargar; se usará NumPy",
            NOMBRE_MODULO_RUST,
        )
        return None

    if not hasattr(modulo, "top_k_similares"):
        logger.warning(
            "El módulo %s no expone top_k_similares; se usará NumPy",
            NOMBRE_MODULO_RUST,
        )
        return None
    return modulo


_MODULO_RUST = _cargar_modulo_rust()


def motor_rust_disponible() -> bool:
    """Indica si el módulo nativo está instalado y usable."""
    return _MODULO_RUST is not None


def nombre_motor() -> str:
    """Devuelve el nombre legible del motor activo."""
    if motor_rust_disponible():
        return f"Rust ({NOMBRE_MODULO_RUST})"
    return "NumPy (referencia)"


def _registrar_motor() -> None:
    """Registra una sola vez qué motor se está usando."""
    global _MOTOR_REGISTRADO
    if _MOTOR_REGISTRADO:
        return
    logger.info("Motor de búsqueda vectorial: %s", nombre_motor())
    _MOTOR_REGISTRADO = True


def _como_matriz(
    matriz: Sequence[Sequence[float]] | np.ndarray,
) -> np.ndarray:
    """Convierte la entrada en una matriz ``float32`` bidimensional."""
    try:
        datos = np.asarray(matriz, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ErrorDimension(
            "La matriz debe ser rectangular y contener solo números"
        ) from exc
    if datos.ndim != 2:
        raise ErrorDimension(
            "La matriz debe ser bidimensional (filas x dimensiones)"
        )
    return datos


def _matriz_vacia(matriz: Sequence[Sequence[float]] | np.ndarray) -> bool:
    """Indica si la entrada no contiene ninguna fila.

    ``np.asarray([])`` produce una forma ``(0,)`` que no es bidimensional,
    pero una matriz sin filas es un caso válido: no hay nada que ordenar.
    """
    if isinstance(matriz, np.ndarray):
        return matriz.size == 0
    try:
        return len(matriz) == 0
    except TypeError:
        return False


def _como_consulta(
    consulta: Sequence[float] | np.ndarray,
) -> np.ndarray:
    """Convierte la consulta en un vector ``float32`` unidimensional."""
    try:
        vector = np.asarray(consulta, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        raise ErrorDimension("La consulta debe contener solo números") from exc
    if vector.ndim != 1:
        raise ErrorDimension("La consulta debe ser un vector unidimensional")
    return vector


def _top_k_numpy(
    matriz: np.ndarray, consulta: np.ndarray, limite: int
) -> list[tuple[int, float]]:
    """Implementación de referencia con NumPy."""
    # Importación local para evitar un ciclo con ai.embeddings.
    from ai.embeddings import indices_mas_similares, similitud_coseno

    similitudes = similitud_coseno(matriz, consulta)
    posiciones = indices_mas_similares(
        similitudes, range(int(similitudes.shape[0])), limite
    )
    return [
        (int(posicion), float(similitudes[posicion]))
        for posicion in posiciones
    ]


def top_k_similares(
    matriz: Sequence[Sequence[float]] | np.ndarray,
    consulta: Sequence[float] | np.ndarray,
    k: int,
) -> list[tuple[int, float]]:
    """Devuelve los índices y similitudes de los ``k`` vectores más parecidos.

    Args:
        matriz: Matriz de forma ``(n, d)`` con los vectores candidatos.
        consulta: Vector de forma ``(d,)``.
        k: Cantidad máxima de resultados. Si supera ``n``, se devuelven todos.

    Returns:
        Lista de pares ``(indice, similitud)`` ordenada de mayor a menor
        similitud. Los empates se resuelven por índice ascendente, igual que
        la referencia NumPy.

    Raises:
        ErrorDimension: Si la matriz no es bidimensional, la consulta no es
            un vector o sus dimensiones no coinciden.
    """
    _registrar_motor()
    if _matriz_vacia(matriz):
        return []
    datos = _como_matriz(matriz)
    vector = _como_consulta(consulta)

    if datos.shape[1] != vector.shape[0]:
        raise ErrorDimension(
            "La matriz tiene "
            f"{datos.shape[1]} dimensiones por fila, pero la consulta tiene "
            f"{vector.shape[0]}"
        )

    limite = max(0, min(int(k), int(datos.shape[0])))
    if limite == 0:
        return []

    if _MODULO_RUST is not None:
        try:
            pares = _MODULO_RUST.top_k_similares(  # type: ignore[attr-defined]
                datos.tolist(), vector.tolist(), limite
            )
        except ValueError as exc:
            # El módulo Rust lanza ValueError con un mensaje de dimensión.
            raise ErrorDimension(str(exc)) from exc
        return [
            (int(indice), float(similitud)) for indice, similitud in pares
        ]

    return _top_k_numpy(datos, vector, limite)
