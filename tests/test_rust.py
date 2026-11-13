"""Pruebas de paridad entre el módulo Rust y la referencia NumPy.

Si ``biblia_rust`` no está compilado, todo el módulo se omite con un mensaje
que explica cómo construirlo.
"""

from __future__ import annotations

import numpy as np
import pytest

from ai.embeddings import indices_mas_similares, similitud_coseno
from ai.motor_busqueda import (
    ErrorDimension,
    motor_rust_disponible,
    nombre_motor,
    top_k_similares as top_k_motor,
)

try:
    import biblia_rust
except ImportError:
    pytest.skip(
        "El módulo nativo biblia_rust no está compilado. "
        "Ejecuta: pip install maturin && cd rust_biblia && "
        "maturin develop --release",
        allow_module_level=True,
    )


def _referencia_numpy(
    matriz: np.ndarray, consulta: np.ndarray, k: int
) -> list[tuple[int, float]]:
    """Calcula el top-k con la implementación NumPy de referencia."""
    similitudes = similitud_coseno(matriz, consulta)
    posiciones = indices_mas_similares(
        similitudes, range(int(similitudes.shape[0])), k
    )
    return [
        (int(posicion), float(similitudes[posicion]))
        for posicion in posiciones
    ]


def test_motor_rust_disponible() -> None:
    """El módulo importado se detecta como motor activo."""
    assert motor_rust_disponible()
    assert "Rust" in nombre_motor()


def test_coincide_con_numpy_en_vectores_aleatorios() -> None:
    """Con la misma semilla, índices y puntuaciones coinciden con NumPy."""
    generador = np.random.default_rng(20261112)
    matriz = generador.normal(size=(128, 64)).astype(np.float32)
    consulta = generador.normal(size=64).astype(np.float32)
    k = 20

    esperado = _referencia_numpy(matriz, consulta, k)
    obtenido = biblia_rust.top_k_similares(
        matriz.tolist(), consulta.tolist(), k
    )

    assert [indice for indice, _ in obtenido] == [
        indice for indice, _ in esperado
    ]
    diferencias = [
        abs(similitud_rust - similitud_numpy)
        for (_, similitud_rust), (_, similitud_numpy) in zip(
            obtenido, esperado, strict=True
        )
    ]
    assert max(diferencias) < 1e-5


def test_motor_python_usa_rust_y_coincide_con_numpy() -> None:
    """La capa ai.motor_busqueda devuelve el mismo resultado que NumPy."""
    generador = np.random.default_rng(7)
    matriz = generador.normal(size=(40, 16)).astype(np.float32)
    consulta = generador.normal(size=16).astype(np.float32)

    esperado = _referencia_numpy(matriz, consulta, 10)
    obtenido = top_k_motor(matriz, consulta, 10)

    assert [indice for indice, _ in obtenido] == [
        indice for indice, _ in esperado
    ]
    assert [similitud for _, similitud in obtenido] == pytest.approx(
        [similitud for _, similitud in esperado], abs=1e-5
    )


def test_empates_se_resuelven_por_indice_ascendente() -> None:
    """Dos filas idénticas conservan el orden de sus índices."""
    matriz = [[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]]
    consulta = [1.0, 0.0]

    resultado = biblia_rust.top_k_similares(matriz, consulta, 3)

    assert [indice for indice, _ in resultado] == [0, 1, 2]
    assert resultado[0][1] == pytest.approx(1.0)
    assert resultado[1][1] == pytest.approx(1.0)
    assert resultado[2][1] == pytest.approx(0.0)


def test_k_mayor_que_filas_devuelve_todas() -> None:
    """Un k demasiado grande se recorta al número de filas."""
    matriz = [[1.0, 0.0], [0.0, 1.0]]
    consulta = [1.0, 0.0]

    resultado = biblia_rust.top_k_similares(matriz, consulta, 50)

    assert len(resultado) == 2
    assert resultado[0][0] == 0


def test_matriz_vacia_devuelve_lista_vacia() -> None:
    """Sin filas no hay resultados, aunque la consulta tenga dimensión."""
    assert biblia_rust.top_k_similares([], [1.0, 2.0], 5) == []


def test_dimension_incompatible_lanza_value_error() -> None:
    """Una fila con dimensión distinta produce un ValueError claro."""
    with pytest.raises(ValueError, match="dimensión"):
        biblia_rust.top_k_similares([[1.0, 2.0]], [1.0], 1)


def test_filas_de_distinta_longitud_lanzan_value_error() -> None:
    """Una matriz irregular se rechaza con el índice de la fila culpable."""
    with pytest.raises(ValueError, match="fila 1"):
        biblia_rust.top_k_similares(
            [[1.0, 2.0], [1.0]], [1.0, 2.0], 2
        )


def test_motor_valida_dimensiones_antes_de_llamar_a_rust() -> None:
    """La capa Python también informa del desajuste de dimensiones."""
    with pytest.raises(ErrorDimension, match="dimensiones"):
        top_k_motor([[1.0, 2.0]], [1.0, 2.0, 3.0], 1)
