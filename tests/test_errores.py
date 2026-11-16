"""Pruebas de los callbacks seguros de la interfaz."""

from __future__ import annotations

import logging

import pytest

from ui import errores


def test_envolver_callback_devuelve_el_resultado() -> None:
    envuelto = errores.envolver_callback(lambda a, b=0: a + b)
    assert envuelto is not None
    assert envuelto(2, b=3) == 5


def test_envolver_callback_captura_y_avisa(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    avisos: list[tuple[str, str]] = []
    monkeypatch.setattr(
        errores.messagebox,
        "showerror",
        lambda titulo, mensaje: avisos.append((titulo, mensaje)),
    )

    def falla() -> None:
        raise ValueError("fallo controlado")

    envuelto = errores.envolver_callback(falla, descripcion="el botón de prueba")
    assert envuelto is not None
    with caplog.at_level(logging.ERROR):
        assert envuelto() is None

    assert len(avisos) == 1
    assert "el botón de prueba" in avisos[0][1]
    assert "ValueError" in avisos[0][1]
    assert "La aplicación sigue abierta" in avisos[0][1]
    assert "Error no controlado" in caplog.text


def test_envolver_callback_no_envuelve_dos_veces() -> None:
    envuelto = errores.envolver_callback(lambda: 1)
    assert envuelto is not None
    doble = errores.envolver_callback(envuelto)
    assert doble is envuelto


def test_envolver_callback_ignora_none() -> None:
    assert errores.envolver_callback(None) is None


def test_manejar_excepcion_tk_avisa(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    avisos: list[str] = []
    monkeypatch.setattr(
        errores.messagebox,
        "showerror",
        lambda _titulo, mensaje: avisos.append(mensaje),
    )

    try:
        raise RuntimeError("evento roto")
    except RuntimeError:
        import sys

        tipo, valor, traza = sys.exc_info()
        assert tipo is not None and valor is not None
        with caplog.at_level(logging.ERROR):
            errores.manejar_excepcion_tk(tipo, valor, traza)

    assert avisos and "RuntimeError" in avisos[0]
    assert "Excepción no controlada" in caplog.text
