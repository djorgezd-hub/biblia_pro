"""Pruebas de la carga del archivo .env y de la configuración del asistente."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

import config


def test_ruta_env_apunta_a_la_raiz() -> None:
    """El .env se busca en la raíz del proyecto, no en el directorio actual."""
    assert config.RUTA_ENV == config.DIRECTORIO_RAIZ / ".env"


def test_cargar_entorno_lee_el_archivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Las variables del .env se cargan en el entorno."""
    ruta = tmp_path / ".env"
    ruta.write_text(
        "GEMINI_MODEL=modelo-desde-env\nGEMINI_TIMEOUT=12\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_TIMEOUT", raising=False)

    assert config.cargar_entorno(ruta) is True
    assert os.environ["GEMINI_MODEL"] == "modelo-desde-env"
    assert os.environ["GEMINI_TIMEOUT"] == "12"


def test_cargar_entorno_sin_archivo_conserva_el_entorno(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si no existe el .env, se usan las variables del sistema como respaldo."""
    monkeypatch.setenv("GEMINI_MODEL", "modelo-del-sistema")
    monkeypatch.delenv("GEMINI_TIMEOUT", raising=False)

    assert config.cargar_entorno(tmp_path / "no-existe.env") is False
    assert os.environ["GEMINI_MODEL"] == "modelo-del-sistema"


def test_cargar_entorno_lee_la_clave(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La clave de Gemini se lee del .env a través de config."""
    ruta = tmp_path / ".env"
    ruta.write_text("GEMINI_API_KEY=clave-desde-env\n", encoding="utf-8")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    assert config.cargar_entorno(ruta) is True
    assert config.clave_gemini() == "clave-desde-env"


def test_clave_gemini_limpia_espacios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """La clave se recorta y una variable ausente devuelve cadena vacía."""
    monkeypatch.setenv("GEMINI_API_KEY", "  clave-entorno  ")
    assert config.clave_gemini() == "clave-entorno"

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert config.clave_gemini() == ""


def test_variable_entorno_ignora_valores_vacios(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Una variable vacía o ausente usa el valor por defecto."""
    monkeypatch.setenv("PRUEBA_VACIA", "   ")
    assert config.variable_entorno("PRUEBA_VACIA", "defecto") == "defecto"

    monkeypatch.delenv("PRUEBA_VACIA", raising=False)
    assert config.variable_entorno("PRUEBA_VACIA", "defecto") == "defecto"

    monkeypatch.setenv("PRUEBA_VACIA", " valor ")
    assert config.variable_entorno("PRUEBA_VACIA", "defecto") == "valor"
