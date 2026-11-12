"""Tema visual centralizado de BibliaPro."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import customtkinter as ctk

from config import (
    COLORES,
    FUENTE_CUERPO,
    FUENTE_LECTURA,
    FUENTE_TITULO,
    MODO_APARIENCIA,
)


@dataclass(frozen=True, slots=True)
class Tema:
    """Paleta y tipografías de la aplicación."""

    fondo: str = COLORES["fondo"]
    fondo_secundario: str = COLORES["fondo_secundario"]
    fondo_terciario: str = COLORES["fondo_terciario"]
    superficie: str = COLORES["superficie"]
    borde: str = COLORES["borde"]
    dorado: str = COLORES["dorado"]
    dorado_claro: str = COLORES["dorado_claro"]
    dorado_oscuro: str = COLORES["dorado_oscuro"]
    texto: str = COLORES["texto"]
    texto_secundario: str = COLORES["texto_secundario"]
    texto_sobre_dorado: str = COLORES["texto_sobre_dorado"]
    exito: str = COLORES["exito"]
    advertencia: str = COLORES["advertencia"]
    error: str = COLORES["error"]

    fuente_titulo: str = FUENTE_TITULO
    fuente_cuerpo: str = FUENTE_CUERPO
    fuente_lectura: str = FUENTE_LECTURA

    tamano_titulo: int = 26
    tamano_subtitulo: int = 15
    tamano_cuerpo: int = 13
    tamano_lectura_inicial: int = 17
    tamano_lectura_minimo: int = 12
    tamano_lectura_maximo: int = 30


TEMA: Final[Tema] = Tema()


def aplicar_tema() -> None:
    """Aplica el modo oscuro y el tema base de CustomTkinter."""
    ctk.set_appearance_mode(MODO_APARIENCIA)
    ctk.set_default_color_theme("dark-blue")
