"""Ventana de configuración de BibliaPro."""

from __future__ import annotations

import logging
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from core.preferencias import ErrorPreferencias, Preferencias
from ui.componentes import BotonDorado, BotonSecundario, mostrar_centrada
from ui.tema import TEMA

logger = logging.getLogger(__name__)

ANCHO_CONFIGURACION: int = 500
ALTO_CONFIGURACION: int = 330


class VentanaConfiguracion(ctk.CTkToplevel):
    """Preferencias sencillas de la aplicación."""

    def __init__(
        self,
        maestro: ctk.CTk | ctk.CTkToplevel,
        preferencias: Preferencias,
        al_ver_versiculo: Callable[[], None] | None = None,
    ) -> None:
        """Crea la ventana de configuración.

        Args:
            maestro: Ventana principal sobre la que se centra.
            preferencias: Almacén de preferencias que se editará.
            al_ver_versiculo: Acción opcional para abrir el versículo de hoy.
        """
        super().__init__(maestro)

        self._preferencias = preferencias
        self._al_ver_versiculo = al_ver_versiculo
        self._cerrada = False

        self.withdraw()
        self.title("Configuración")
        self.configure(fg_color=TEMA.fondo)
        self.resizable(False, False)
        self.transient(maestro)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind("<Escape>", self._cerrar_con_tecla)

        self._construir()
        self.update_idletasks()
        mostrar_centrada(
            self,
            maestro,
            ANCHO_CONFIGURACION,
            max(ALTO_CONFIGURACION, self.winfo_reqheight()),
        )
        self.after(80, self._traer_al_frente)

    def _construir(self) -> None:
        """Crea el contenido de la ventana."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        marco = ctk.CTkFrame(
            self,
            fg_color=TEMA.superficie,
            corner_radius=16,
            border_width=1,
            border_color=TEMA.borde,
        )
        marco.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        marco.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            marco,
            text="CONFIGURACIÓN",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w", padx=26, pady=(22, 0))

        ctk.CTkLabel(
            marco,
            text="Versículo del día",
            font=(TEMA.fuente_titulo, 20, "bold"),
            text_color=TEMA.texto,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", padx=26, pady=(8, 0))

        ctk.CTkLabel(
            marco,
            text=(
                "Elige si la tarjeta con el versículo diario debe abrirse "
                "automáticamente al iniciar BibliaPro."
            ),
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.texto_secundario,
            wraplength=420,
            justify="left",
            anchor="w",
        ).grid(row=2, column=0, sticky="w", padx=26, pady=(8, 0))

        self._variable = tk.BooleanVar(
            value=self._preferencias.mostrar_tarjeta_diaria
        )
        ctk.CTkSwitch(
            marco,
            text="Mostrar la tarjeta al iniciar",
            variable=self._variable,
            command=self._guardar,
            onvalue=True,
            offvalue=False,
            font=(TEMA.fuente_cuerpo, 13),
            text_color=TEMA.texto,
            fg_color=TEMA.fondo_terciario,
            progress_color=TEMA.dorado,
            button_color=TEMA.dorado_claro,
            button_hover_color=TEMA.dorado,
        ).grid(row=3, column=0, sticky="w", padx=26, pady=(20, 0))

        self._etiqueta_estado = ctk.CTkLabel(
            marco,
            text="",
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.exito,
            anchor="w",
        )
        self._etiqueta_estado.grid(row=4, column=0, sticky="w", padx=26, pady=(10, 0))

        acciones = ctk.CTkFrame(marco, fg_color="transparent")
        acciones.grid(row=5, column=0, sticky="ew", padx=22, pady=(14, 22))
        acciones.grid_columnconfigure(0, weight=1)
        acciones.grid_columnconfigure(1, weight=1)

        self._boton_ver = BotonDorado(
            acciones,
            text="Ver versículo de hoy",
            height=38,
            command=self._ver_versiculo,
            state="normal" if self._al_ver_versiculo is not None else "disabled",
        )
        self._boton_ver.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        BotonSecundario(
            acciones,
            text="Cerrar",
            height=38,
            command=self._cerrar,
        ).grid(row=0, column=1, sticky="ew", padx=(6, 0))

    def _traer_al_frente(self) -> None:
        """Trae la ventana al frente al terminar de dibujarse."""
        if self._cerrada:
            return
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            logger.debug("La configuración se cerró antes de tomar el foco")

    def _guardar(self) -> None:
        """Guarda la preferencia del interruptor."""
        try:
            self._preferencias.establecer_mostrar_tarjeta_diaria(
                bool(self._variable.get())
            )
        except ErrorPreferencias:
            logger.exception("No se pudo guardar la preferencia de la tarjeta")
            self._etiqueta_estado.configure(
                text="No se pudo guardar la preferencia",
                text_color=TEMA.error,
            )
            return

        estado = "activada" if self._variable.get() else "desactivada"
        self._etiqueta_estado.configure(
            text=f"Tarjeta {estado} al iniciar",
            text_color=TEMA.exito,
        )

    def _ver_versiculo(self) -> None:
        """Abre el versículo de hoy mediante la acción recibida."""
        if self._al_ver_versiculo is None:
            return
        try:
            self._al_ver_versiculo()
        except Exception:  # noqa: BLE001 - la interfaz informa del fallo
            logger.exception("No se pudo abrir el versículo del día")
            self._etiqueta_estado.configure(
                text="No se pudo abrir el versículo",
                text_color=TEMA.error,
            )

    def _cerrar_con_tecla(self, _evento: tk.Event[object]) -> str:
        """Cierra la ventana con la tecla Escape."""
        self._cerrar()
        return "break"

    def _cerrar(self) -> None:
        """Cierra la ventana de configuración."""
        if self._cerrada:
            return
        self._cerrada = True
        try:
            self.destroy()
        except tk.TclError:
            pass
