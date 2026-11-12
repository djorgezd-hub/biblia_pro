"""Componentes reutilizables de la interfaz de BibliaPro."""

from __future__ import annotations

import tkinter as tk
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


def centrar_sobre_maestro(
    ventana: ctk.CTkToplevel,
    maestro: ctk.CTk | ctk.CTkToplevel,
    ancho: int,
    alto: int,
) -> None:
    """Centra una ventana emergente y la mantiene dentro de la pantalla.

    CustomTkinter escala el ancho y el alto indicados en ``geometry``, pero no
    la posición. Por eso la posición se calcula con el tamaño físico real y se
    limita a los bordes de la pantalla, descontando el marco de la ventana.

    Args:
        ventana: Ventana emergente que se desea colocar.
        maestro: Ventana de referencia sobre la que se centra.
        ancho: Ancho lógico solicitado para la ventana.
        alto: Alto lógico solicitado para la ventana.
    """
    escala = ctk.ScalingTracker.get_window_scaling(ventana)
    ancho_fisico = round(ancho * escala)
    alto_fisico = round(alto * escala)

    borde_x = 0
    borde_y = 0
    try:
        if ventana.winfo_ismapped():
            borde_x = max(0, ventana.winfo_rootx() - ventana.winfo_x())
            borde_y = max(0, ventana.winfo_rooty() - ventana.winfo_y())
    except tk.TclError:
        pass

    x = maestro.winfo_rootx() + max(
        0, (maestro.winfo_width() - ancho_fisico) // 2
    )
    y = maestro.winfo_rooty() + max(
        0, (maestro.winfo_height() - alto_fisico) // 3
    )

    ancho_pantalla = round(ventana.winfo_screenwidth() * escala)
    alto_pantalla = round(ventana.winfo_screenheight() * escala)
    x = max(0, min(x, ancho_pantalla - ancho_fisico - 2 * borde_x))
    y = max(0, min(y, alto_pantalla - alto_fisico - borde_y))

    ventana.geometry(f"{ancho}x{alto}+{x}+{y}")


def mostrar_centrada(
    ventana: ctk.CTkToplevel,
    maestro: ctk.CTk | ctk.CTkToplevel,
    ancho: int,
    alto: int,
) -> None:
    """Muestra una ventana emergente centrada y sin parpadeo inicial."""
    try:
        ventana.attributes("-alpha", 0.0)
    except tk.TclError:
        pass

    ventana.deiconify()
    ventana.update_idletasks()
    centrar_sobre_maestro(ventana, maestro, ancho, alto)
    ventana.update_idletasks()

    try:
        ventana.attributes("-alpha", 1.0)
    except tk.TclError:
        pass
