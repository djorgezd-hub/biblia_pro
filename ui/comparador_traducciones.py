"""Comparador de traducciones lado a lado.

La estructura admite varias traducciones, aunque por ahora solo se distribuye
la Reina-Valera 1909. La columna derecha queda preparada para una segunda
versión sin cambiar el resto de la interfaz.
"""

from __future__ import annotations

import logging

import customtkinter as ctk

from core.database import Database
from core.traducciones import comparar_versiculos, listar_traducciones
from ui.tema import TEMA

logger = logging.getLogger(__name__)


class ComparadorTraducciones(ctk.CTkFrame):
    """Dos columnas con el mismo versículo en traducciones distintas."""

    def __init__(self, maestro: ctk.CTkFrame, base_datos: Database) -> None:
        super().__init__(maestro, fg_color="transparent")
        self._base_datos = base_datos
        self._traducciones = listar_traducciones()
        self._textos: list[ctk.CTkTextbox] = []

        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        for columna, traduccion in enumerate(self._traducciones[:2]):
            self._construir_columna(columna, traduccion.etiqueta)

        if len(self._traducciones) < 2:
            self._construir_columna(
                1,
                "Segunda traducción",
                "Añade otra traducción para comparar el mismo pasaje.",
                placeholder=True,
            )

    def _construir_columna(
        self,
        columna: int,
        titulo: str,
        mensaje: str = "",
        *,
        placeholder: bool = False,
    ) -> None:
        """Crea una columna con título y área de texto."""
        marco = ctk.CTkFrame(
            self,
            fg_color=TEMA.superficie,
            corner_radius=10,
            border_width=1,
            border_color=TEMA.borde,
        )
        marco.grid(
            row=0,
            column=columna,
            sticky="nsew",
            padx=(0, 6) if columna == 0 else (6, 0),
        )
        marco.grid_rowconfigure(1, weight=1)
        marco.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            marco,
            text=titulo,
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado if not placeholder else TEMA.texto_secundario,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(10, 6))

        area = ctk.CTkTextbox(
            marco,
            wrap="word",
            height=180,
            fg_color=TEMA.fondo,
            border_width=0,
            text_color=TEMA.texto if not placeholder else TEMA.texto_secundario,
            font=(TEMA.fuente_lectura, 14),
            activate_scrollbars=True,
        )
        area.grid(row=1, column=0, sticky="nsew", padx=8, pady=(0, 10))
        area.insert("1.0", mensaje)
        area.configure(state="disabled")
        self._textos.append(area)

    def mostrar(
        self,
        libro_id: int,
        capitulo: int,
        numero: int,
        referencia: str = "",
    ) -> None:
        """Carga el versículo en cada columna disponible."""
        textos = comparar_versiculos(
            self._base_datos,
            libro_id,
            capitulo,
            numero,
            [traduccion.id for traduccion in self._traducciones[:2]],
        )

        for posicion, traduccion in enumerate(self._traducciones[:2]):
            area = self._textos[posicion]
            contenido = textos.get(traduccion.id)
            area.configure(state="normal")
            area.delete("1.0", "end")
            if contenido:
                area.insert("1.0", contenido.strip())
            else:
                area.insert(
                    "1.0",
                    f"No hay texto de {traduccion.etiqueta} para "
                    f"{referencia or 'este versículo'}.",
                )
            area.configure(state="disabled")

        if len(self._traducciones) < 2 and len(self._textos) >= 2:
            area = self._textos[1]
            area.configure(state="normal")
            area.delete("1.0", "end")
            area.insert(
                "1.0",
                "Añade otra traducción para comparar el mismo pasaje.",
            )
            area.configure(state="disabled")
