"""Tarjeta del versículo diario de BibliaPro."""

from __future__ import annotations

import logging
import tkinter as tk
from datetime import date
from typing import Callable

import customtkinter as ctk

from core.versiculo_diario import VersiculoDiario, formatear_fecha_es
from ui.componentes import BotonDorado, BotonSecundario, mostrar_centrada
from ui.tema import TEMA

logger = logging.getLogger(__name__)

ANCHO_TARJETA: int = 620
ALTO_TARJETA: int = 450
ANCHO_TEXTO: int = 540

AlLeerEnContexto = Callable[[VersiculoDiario], None]
AlGuardarMarcador = Callable[[VersiculoDiario], bool]


class TarjetaDiaria(ctk.CTkToplevel):
    """Ventana emergente con el versículo del día y sus acciones."""

    def __init__(
        self,
        maestro: ctk.CTk | ctk.CTkToplevel,
        versiculo: VersiculoDiario,
        fecha: date,
        al_leer_en_contexto: AlLeerEnContexto,
        al_guardar_marcador: AlGuardarMarcador,
        al_cerrar: Callable[[], None] | None = None,
    ) -> None:
        """Crea la tarjeta.

        Args:
            maestro: Ventana principal sobre la que se centra la tarjeta.
            versiculo: Texto y referencia que se mostrarán.
            fecha: Fecha que se presenta en español.
            al_leer_en_contexto: Acción al pulsar «Leer en contexto».
            al_guardar_marcador: Acción al pulsar «Guardar como marcador».
                Debe devolver ``True`` si el marcador se guardó.
            al_cerrar: Aviso opcional cuando la tarjeta se cierra.
        """
        super().__init__(maestro)

        self._versiculo = versiculo
        self._fecha = fecha
        self._al_leer_en_contexto = al_leer_en_contexto
        self._al_guardar_marcador = al_guardar_marcador
        self._al_cerrar = al_cerrar
        self._guardado = False
        self._cerrada = False

        self.withdraw()
        self.title("Versículo del día")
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
            ANCHO_TARJETA,
            max(ALTO_TARJETA, self.winfo_reqheight()),
        )
        self.after(80, self._traer_al_frente)

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _construir(self) -> None:
        """Crea el contenido de la tarjeta."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        marco = ctk.CTkFrame(
            self,
            fg_color=TEMA.superficie,
            corner_radius=18,
            border_width=1,
            border_color=TEMA.borde,
        )
        marco.grid(row=0, column=0, sticky="nsew", padx=16, pady=16)
        marco.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(marco, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=26, pady=(22, 0))
        cabecera.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecera,
            text="VERSÍCULO DEL DÍA",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            cabecera,
            text=formatear_fecha_es(self._fecha).capitalize(),
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(4, 0))

        ctk.CTkFrame(marco, fg_color=TEMA.borde, height=1).grid(
            row=1, column=0, sticky="ew", padx=26, pady=(16, 0)
        )

        ctk.CTkLabel(
            marco,
            text=self._versiculo.texto,
            font=(TEMA.fuente_lectura, 19, "italic"),
            text_color=TEMA.texto,
            wraplength=ANCHO_TEXTO,
            justify="left",
            anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=26, pady=(22, 0))

        ctk.CTkLabel(
            marco,
            text=self._versiculo.referencia,
            font=(TEMA.fuente_cuerpo, 14, "bold"),
            text_color=TEMA.dorado_claro,
            anchor="e",
        ).grid(row=3, column=0, sticky="e", padx=26, pady=(12, 0))

        self._etiqueta_aviso = ctk.CTkLabel(
            marco,
            text="",
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.exito,
            anchor="w",
        )
        self._etiqueta_aviso.grid(row=4, column=0, sticky="w", padx=26, pady=(10, 0))

        acciones = ctk.CTkFrame(marco, fg_color="transparent")
        acciones.grid(row=5, column=0, sticky="ew", padx=22, pady=(10, 22))
        for columna in range(3):
            acciones.grid_columnconfigure(columna, weight=1)

        BotonDorado(
            acciones,
            text="Leer en contexto",
            height=38,
            command=self._leer_en_contexto,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self._boton_guardar = BotonSecundario(
            acciones,
            text="Guardar como marcador",
            height=38,
            command=self._guardar_marcador,
        )
        self._boton_guardar.grid(row=0, column=1, sticky="ew", padx=6)

        BotonSecundario(
            acciones,
            text="Copiar",
            height=38,
            command=self._copiar,
        ).grid(row=0, column=2, sticky="ew", padx=(6, 0))

    def _traer_al_frente(self) -> None:
        """Trae la tarjeta al frente al terminar de dibujarse."""
        if self._cerrada:
            return
        try:
            self.lift()
            self.focus_force()
        except tk.TclError:
            logger.debug("La tarjeta se cerró antes de tomar el foco")

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _leer_en_contexto(self) -> None:
        """Navega al pasaje y cierra la tarjeta."""
        try:
            self._al_leer_en_contexto(self._versiculo)
        except Exception:  # noqa: BLE001 - la interfaz informa del fallo
            logger.exception(
                "No se pudo abrir %s en contexto", self._versiculo.referencia
            )
            self._mostrar_aviso("No se pudo abrir el pasaje", error=True)
            return
        self._cerrar()

    def _guardar_marcador(self) -> None:
        """Guarda el versículo como marcador y actualiza el botón."""
        if self._guardado:
            return

        try:
            guardado = self._al_guardar_marcador(self._versiculo)
        except Exception:  # noqa: BLE001 - la interfaz informa del fallo
            logger.exception(
                "No se pudo guardar el marcador de %s",
                self._versiculo.referencia,
            )
            guardado = False

        if not guardado:
            self._mostrar_aviso("No se pudo guardar el marcador", error=True)
            return

        self._guardado = True
        self._boton_guardar.configure(text="Guardado ✓", state="disabled")
        self._mostrar_aviso(
            f"Marcador guardado: {self._versiculo.referencia}"
        )

    def _copiar(self) -> None:
        """Copia el texto y la referencia al portapapeles."""
        try:
            self.clipboard_clear()
            self.clipboard_append(self._versiculo.texto_completo)
            self.update_idletasks()
        except tk.TclError:
            logger.exception("No se pudo copiar el versículo al portapapeles")
            self._mostrar_aviso("No se pudo copiar", error=True)
            return
        self._mostrar_aviso("Copiado al portapapeles")

    def _mostrar_aviso(self, mensaje: str, *, error: bool = False) -> None:
        """Muestra un mensaje breve dentro de la tarjeta."""
        self._etiqueta_aviso.configure(
            text=mensaje,
            text_color=TEMA.error if error else TEMA.exito,
        )

    def _cerrar_con_tecla(self, _evento: tk.Event[object]) -> str:
        """Cierra la tarjeta con la tecla Escape."""
        self._cerrar()
        return "break"

    def _cerrar(self) -> None:
        """Cierra la tarjeta y notifica al contenedor."""
        if self._cerrada:
            return
        self._cerrada = True
        if self._al_cerrar is not None:
            try:
                self._al_cerrar()
            except Exception:  # noqa: BLE001 - el cierre no debe fallar
                logger.exception("Error al notificar el cierre de la tarjeta")
        try:
            self.destroy()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
