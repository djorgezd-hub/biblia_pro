"""Componentes reutilizables de la interfaz de BibliaPro."""

from __future__ import annotations

from typing import Any

import customtkinter as ctk

from ui.tema import TEMA


class BotonDorado(ctk.CTkButton):
    """Botón principal con acento dorado."""

    def __init__(self, maestro: Any, **kwargs: Any) -> None:
        """Crea un botón con el estilo principal de la aplicación."""
        opciones: dict[str, Any] = {
            "fg_color": TEMA.dorado,
            "hover_color": TEMA.dorado_claro,
            "text_color": TEMA.texto_sobre_dorado,
            "text_color_disabled": TEMA.texto_secundario,
            "font": (TEMA.fuente_cuerpo, 13, "bold"),
            "corner_radius": 8,
            "height": 36,
        }
        opciones.update(kwargs)
        super().__init__(maestro, **opciones)


class BotonSecundario(ctk.CTkButton):
    """Botón discreto para acciones secundarias."""

    def __init__(self, maestro: Any, **kwargs: Any) -> None:
        """Crea un botón con borde y fondo transparente."""
        opciones: dict[str, Any] = {
            "fg_color": "transparent",
            "hover_color": TEMA.fondo_terciario,
            "text_color": TEMA.texto,
            "text_color_disabled": TEMA.texto_secundario,
            "border_width": 1,
            "border_color": TEMA.borde,
            "font": (TEMA.fuente_cuerpo, 13),
            "corner_radius": 8,
            "height": 36,
        }
        opciones.update(kwargs)
        super().__init__(maestro, **opciones)


class Tarjeta(ctk.CTkFrame):
    """Contenedor con borde, esquinas redondeadas y título opcional."""

    def __init__(
        self,
        maestro: Any,
        titulo: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Crea una tarjeta y expone su área interna en ``cuerpo``."""
        opciones: dict[str, Any] = {
            "fg_color": TEMA.superficie,
            "border_width": 1,
            "border_color": TEMA.borde,
            "corner_radius": 12,
        }
        opciones.update(kwargs)
        super().__init__(maestro, **opciones)

        if titulo:
            ctk.CTkLabel(
                self,
                text=titulo,
                font=(TEMA.fuente_cuerpo, TEMA.tamano_subtitulo, "bold"),
                text_color=TEMA.dorado,
                anchor="w",
            ).pack(fill="x", padx=16, pady=(12, 4))

        self.cuerpo: ctk.CTkFrame = ctk.CTkFrame(self, fg_color="transparent")
        self.cuerpo.pack(fill="both", expand=True, padx=16, pady=12)
