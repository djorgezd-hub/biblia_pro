"""Pruebas del selector de motor y del respaldo NumPy."""

from __future__ import annotations

import numpy as np
import pytest

import ai.motor_busqueda as motor
from ai.embeddings import indices_mas_similares, similitud_coseno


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


def test_respaldo_numpy_coincide_con_la_referencia(monkeypatch) -> None:
    """Sin módulo Rust, el motor usa NumPy y devuelve el mismo orden."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    generador = np.random.default_rng(123)
    matriz = generador.normal(size=(32, 8)).astype(np.float32)
    consulta = generador.normal(size=8).astype(np.float32)

    esperado = _referencia_numpy(matriz, consulta, 10)
    obtenido = motor.top_k_similares(matriz, consulta, 10)

    assert [indice for indice, _ in obtenido] == [
        indice for indice, _ in esperado
    ]
    assert [similitud for _, similitud in obtenido] == pytest.approx(
        [similitud for _, similitud in esperado], abs=1e-6
    )


def test_nombre_del_motor_sin_rust(monkeypatch) -> None:
    """El nombre legible refleja el respaldo NumPy."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    assert motor.motor_rust_disponible() is False
    assert "NumPy" in motor.nombre_motor()


def test_dimension_incompatible_en_el_respaldo(monkeypatch) -> None:
    """El respaldo NumPy también valida las dimensiones."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    with pytest.raises(motor.ErrorDimension, match="dimensiones"):
        motor.top_k_similares([[1.0, 2.0]], [1.0, 2.0, 3.0], 1)


def test_matriz_no_bidimensional(monkeypatch) -> None:
    """Una matriz unidimensional se rechaza con un mensaje claro."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    with pytest.raises(motor.ErrorDimension, match="bidimensional"):
        motor.top_k_similares([1.0, 2.0], [1.0, 2.0], 1)


def test_consulta_no_unidimensional(monkeypatch) -> None:
    """Una consulta con forma de matriz se rechaza."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    with pytest.raises(motor.ErrorDimension, match="unidimensional"):
        motor.top_k_similares([[1.0, 2.0]], [[1.0, 2.0]], 1)


def test_k_cero_y_matriz_vacia(monkeypatch) -> None:
    """Los casos límite devuelven una lista vacía."""
    monkeypatch.setattr(motor, "_MODULO_RUST", None)
    assert motor.top_k_similares([[1.0, 2.0]], [1.0, 2.0], 0) == []
    assert motor.top_k_similares([], [1.0, 2.0], 5) == []
