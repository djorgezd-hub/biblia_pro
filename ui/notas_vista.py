"""Vista de todas las notas con búsqueda y exportación."""

from __future__ import annotations

import logging
from pathlib import Path
from tkinter import filedialog
from typing import Callable

import customtkinter as ctk

from config import NOMBRE_APP
from core.database import Database
from core.estudio import ErrorEstudio, Nota, ServicioEstudio
from ui.componentes import BotonSecundario, mostrar_centrada
from ui.errores import envolver_callback
from ui.tema import TEMA

logger = logging.getLogger(__name__)

ANCHO_VENTANA: int = 820
ALTO_VENTANA: int = 640
ANCHO_TEXTO_NOTA: int = 650


class VentanaNotas(ctk.CTkToplevel):
    """Lista buscable de notas con exportación a texto y Markdown."""

    def __init__(
        self,
        maestro: ctk.CTk | ctk.CTkToplevel,
        base_datos: Database,
        *,
        al_abrir_referencia: Callable[[int, int, int], None] | None = None,
    ) -> None:
        super().__init__(maestro)
        self._base_datos = base_datos
        self._servicio = ServicioEstudio(base_datos)
        self._al_abrir_referencia = al_abrir_referencia
        self._notas: list[Nota] = []
        self._id_aviso: str | None = None

        self.withdraw()
        self.title(f"Notas · {NOMBRE_APP}")
        self.geometry(f"{ANCHO_VENTANA}x{ALTO_VENTANA}")
        self.minsize(640, 480)
        self.configure(fg_color=TEMA.fondo)
        self.transient(maestro)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind("<Escape>", lambda _evento: self._cerrar())

        self._construir()
        self._cargar_notas()
        self.update_idletasks()
        mostrar_centrada(self, maestro, ANCHO_VENTANA, ALTO_VENTANA)

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _construir(self) -> None:
        """Crea la cabecera, el buscador y la lista desplazable."""
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(self, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        cabecera.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecera,
            text="Notas de estudio",
            font=(TEMA.fuente_titulo, 24, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            cabecera,
            text="Busca por texto o referencia y exporta tus apuntes.",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        controles = ctk.CTkFrame(self, fg_color="transparent")
        controles.grid(row=1, column=0, sticky="ew", padx=24, pady=(4, 8))
        controles.grid_columnconfigure(0, weight=1)

        self._entrada_busqueda = ctk.CTkEntry(
            controles,
            placeholder_text="Buscar en las notas…",
            height=36,
            corner_radius=18,
            border_color=TEMA.borde,
            fg_color=TEMA.fondo_secundario,
            text_color=TEMA.texto,
            placeholder_text_color=TEMA.texto_secundario,
            font=(TEMA.fuente_cuerpo, 13),
        )
        self._entrada_busqueda.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._entrada_busqueda.bind("<KeyRelease>", lambda _evento: self._cargar_notas())

        BotonSecundario(
            controles,
            text="Exportar .txt",
            width=122,
            command=lambda: self._exportar("txt"),
        ).grid(row=0, column=1, padx=(0, 6))
        BotonSecundario(
            controles,
            text="Exportar .md",
            width=122,
            command=lambda: self._exportar("md"),
        ).grid(row=0, column=2)

        self._lista = ctk.CTkScrollableFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=12,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._lista.grid(
            row=2, column=0, sticky="nsew", padx=24, pady=(0, 8)
        )
        self._lista.grid_columnconfigure(0, weight=1)

        self._aviso = ctk.CTkLabel(
            self,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.exito,
            anchor="w",
        )
        self._aviso.grid(row=3, column=0, sticky="ew", padx=26, pady=(0, 14))

    # ------------------------------------------------------------------
    # Datos y renderizado
    # ------------------------------------------------------------------

    def _cargar_notas(self) -> None:
        """Recarga las notas aplicando el filtro actual."""
        try:
            self._notas = self._servicio.listar_notas(
                self._entrada_busqueda.get()
            )
        except ErrorEstudio:
            logger.exception("No se pudieron cargar las notas")
            self._notas = []
            self._mostrar_aviso("No se pudieron cargar las notas", error=True)
        self._renderizar()

    def _renderizar(self) -> None:
        """Dibuja una tarjeta por nota."""
        for hijo in self._lista.winfo_children():
            hijo.destroy()

        if not self._notas:
            ctk.CTkLabel(
                self._lista,
                text="No hay notas que coincidan con la búsqueda.",
                font=(TEMA.fuente_cuerpo, 12),
                text_color=TEMA.texto_secundario,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=12, pady=16)
            return

        for fila, nota in enumerate(self._notas):
            self._crear_tarjeta(fila, nota)

    def _crear_tarjeta(self, fila: int, nota: Nota) -> None:
        """Crea la tarjeta de una nota con su referencia y contenido."""
        tarjeta = ctk.CTkFrame(
            self._lista,
            fg_color=TEMA.superficie,
            corner_radius=10,
            border_width=1,
            border_color=TEMA.borde,
        )
        tarjeta.grid(row=fila, column=0, sticky="ew", padx=8, pady=5)
        tarjeta.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(tarjeta, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=14, pady=(10, 2))
        cabecera.grid_columnconfigure(1, weight=1)

        referencia = ctk.CTkButton(
            cabecera,
            text=nota.referencia,
            width=150,
            height=26,
            anchor="w",
            fg_color="transparent",
            hover_color=TEMA.fondo_terciario,
            text_color=TEMA.dorado,
            font=(TEMA.fuente_cuerpo, 12, "bold"),
            command=envolver_callback(
                lambda: self._abrir_nota(nota),
                descripcion=f"la nota «{nota.referencia}»",
            ),
        )
        referencia.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            cabecera,
            text=f"Modificada: {nota.fecha_modificacion}",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="e",
        ).grid(row=0, column=1, sticky="e")

        ctk.CTkLabel(
            tarjeta,
            text=nota.contenido,
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.texto,
            justify="left",
            anchor="w",
            wraplength=ANCHO_TEXTO_NOTA,
        ).grid(row=1, column=0, sticky="ew", padx=14, pady=(4, 10))

    def _abrir_nota(self, nota: Nota) -> None:
        """Abre el versículo de la nota en la ventana principal."""
        if self._al_abrir_referencia is None:
            return
        try:
            self._al_abrir_referencia(
                nota.libro_id, nota.capitulo, nota.numero
            )
        except Exception:  # noqa: BLE001 - la vista no debe cerrarse por esto
            logger.exception("No se pudo abrir la referencia de la nota")
            self._mostrar_aviso("No se pudo abrir el versículo", error=True)

    # ------------------------------------------------------------------
    # Exportación
    # ------------------------------------------------------------------

    def _exportar(self, formato: str) -> None:
        """Pide un destino y exporta las notas visibles."""
        if not self._notas:
            self._mostrar_aviso("No hay notas para exportar", error=True)
            return

        extension = f".{formato}"
        ruta = filedialog.asksaveasfilename(
            parent=self,
            title="Exportar notas",
            defaultextension=extension,
            initialfile=f"notas_bibliapro{extension}",
            filetypes=[
                ("Markdown", "*.md") if formato == "md" else ("Texto", "*.txt"),
                ("Todos los archivos", "*.*"),
            ],
        )
        if not ruta:
            return

        try:
            destino = self._servicio.exportar_notas(self._notas, ruta, formato)
        except ErrorEstudio as exc:
            logger.exception("No se pudieron exportar las notas")
            self._mostrar_aviso(str(exc), error=True)
            return

        self._mostrar_aviso(
            f"Exportadas {len(self._notas)} notas a {Path(destino).name}"
        )

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------

    def _mostrar_aviso(self, mensaje: str, *, error: bool = False) -> None:
        """Muestra un mensaje temporal en la parte inferior."""
        if self._id_aviso is not None:
            try:
                self.after_cancel(self._id_aviso)
            except Exception:  # noqa: BLE001 - la ventana pudo cerrarse
                # La ventana pudo cerrarse durante la operación.
                pass
        self._aviso.configure(
            text=mensaje,
            text_color=TEMA.error if error else TEMA.exito,
        )
        self._id_aviso = self.after(5000, self._limpiar_aviso)

    def _limpiar_aviso(self) -> None:
        """Borra el aviso temporal."""
        self._id_aviso = None
        try:
            self._aviso.configure(text="")
        except Exception:  # noqa: BLE001 - la ventana pudo cerrarse
            # La ventana pudo cerrarse durante la operación.
            pass

    def _cerrar(self) -> None:
        """Cierra la ventana."""
        if self._id_aviso is not None:
            try:
                self.after_cancel(self._id_aviso)
            except Exception:  # noqa: BLE001 - la ventana pudo cerrarse
                # La ventana pudo cerrarse durante la operación.
                pass
            self._id_aviso = None
        self.destroy()
