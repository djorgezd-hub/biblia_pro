"""Panel lateral de herramientas de estudio.

Aparece al seleccionar un versículo y reúne notas, marcadores de color,
referencias cruzadas, concordancia y comparación de traducciones. La lógica
vive en :mod:`core.estudio`; este módulo solo presenta los datos.
"""

from __future__ import annotations

import logging
import sqlite3
import tkinter as tk
from typing import Callable

import customtkinter as ctk

from config import MOSTRAR_REFERENCIAS, MOSTRAR_TRADUCCIONES
from core.database import Database
from core.estudio import (
    COLORES_MARCADOR,
    ETIQUETAS_COLOR,
    ErrorEstudio,
    Marcador,
    Nota,
    ServicioEstudio,
)
from ui.comparador_traducciones import ComparadorTraducciones
from ui.componentes import BotonDorado, BotonSecundario
from ui.errores import envolver_callback
from ui.notas_vista import VentanaNotas
from ui.tema import TEMA

logger = logging.getLogger(__name__)

ANCHO_PANEL: int = 390
ANCHO_VISTA_PREVIA: int = 340


class PanelEstudio(ctk.CTkFrame):
    """Panel con las herramientas de estudio del versículo seleccionado."""

    def __init__(
        self,
        maestro: ctk.CTk,
        base_datos: Database,
        *,
        al_abrir_referencia: Callable[[int, int, int], None],
        al_cambiar_marcador: Callable[[int, str | None], None] | None = None,
    ) -> None:
        super().__init__(
            maestro,
            width=ANCHO_PANEL,
            fg_color=TEMA.fondo_secundario,
            corner_radius=0,
        )
        self._base_datos = base_datos
        self._servicio = ServicioEstudio(base_datos)
        self._al_abrir_referencia = al_abrir_referencia
        self._al_cambiar_marcador = al_cambiar_marcador
        self._fila: sqlite3.Row | None = None
        self._nota_actual: int | None = None
        self._notas_versiculo: list[Nota] = []
        self._ventana_notas: VentanaNotas | None = None
        self._id_aviso: str | None = None

        self._construir()

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _construir(self) -> None:
        """Crea cabecera, vista previa y pestañas."""
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        cabecera = ctk.CTkFrame(self, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 4))
        cabecera.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecera,
            text="HERRAMIENTAS DE ESTUDIO",
            font=(TEMA.fuente_cuerpo, 10, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            cabecera,
            text="✕",
            width=28,
            height=28,
            corner_radius=14,
            fg_color="transparent",
            hover_color=TEMA.fondo_terciario,
            text_color=TEMA.texto_secundario,
            command=envolver_callback(
                self.cerrar,
                descripcion="el botón de cerrar el panel de estudio",
            ),
        ).grid(row=0, column=1, sticky="e")

        self._etiqueta_referencia = ctk.CTkLabel(
            self,
            text="Selecciona un versículo",
            font=(TEMA.fuente_titulo, 19, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        )
        self._etiqueta_referencia.grid(
            row=1, column=0, sticky="ew", padx=16, pady=(0, 2)
        )

        self._vista_previa = ctk.CTkLabel(
            self,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            justify="left",
            anchor="w",
            wraplength=ANCHO_VISTA_PREVIA,
        )
        self._vista_previa.grid(
            row=2, column=0, sticky="new", padx=16, pady=(0, 6)
        )

        self._tabs = ctk.CTkTabview(
            self,
            fg_color=TEMA.fondo_secundario,
            segmented_button_selected_color=TEMA.dorado,
            segmented_button_selected_hover_color=TEMA.dorado_claro,
            segmented_button_unselected_color=TEMA.fondo_terciario,
            segmented_button_unselected_hover_color=TEMA.borde,
            text_color=TEMA.texto,
            command=envolver_callback(
                self._al_cambiar_pestana,
                descripcion="las pestañas del panel de estudio",
            ),
        )
        self._tabs.grid(
            row=3, column=0, sticky="nsew", padx=10, pady=(0, 10)
        )
        self.grid_rowconfigure(3, weight=1)

        self._tab_notas = self._tabs.add("Notas")
        self._tab_marcas = self._tabs.add("Marcas")
        if MOSTRAR_REFERENCIAS:
            self._tab_refs = self._tabs.add("Refs")
        self._tab_original = self._tabs.add("Original")
        if MOSTRAR_TRADUCCIONES:
            self._tab_traducciones = self._tabs.add("Trad.")

        self._construir_notas()
        self._construir_marcadores()
        if MOSTRAR_REFERENCIAS:
            self._construir_referencias()
        self._construir_originales()
        if MOSTRAR_TRADUCCIONES:
            self._construir_traducciones()
        self._asegurar_pestana_visible()

        self._aviso = ctk.CTkLabel(
            self,
            text="",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.exito,
            anchor="w",
        )
        self._aviso.grid(row=4, column=0, sticky="ew", padx=16, pady=(0, 8))

    def _asegurar_pestana_visible(self) -> None:
        """Abre Notas si la pestaña activa quedó oculta por configuración."""
        ocultas: set[str] = set()
        if not MOSTRAR_REFERENCIAS:
            ocultas.add("Refs")
        if not MOSTRAR_TRADUCCIONES:
            ocultas.add("Trad.")
        try:
            actual = self._tabs.get()
        except (ValueError, IndexError):
            actual = ""
        visibles = {"Notas", "Marcas", "Original"}
        if actual in ocultas or actual not in visibles:
            self._tabs.set("Notas")

    def _construir_notas(self) -> None:
        """Crea la lista y el editor de notas."""
        tab = self._tab_notas
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        ctk.CTkLabel(
            tab,
            text="Notas de este versículo",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(4, 4))

        self._lista_notas = ctk.CTkScrollableFrame(
            tab,
            height=110,
            fg_color=TEMA.fondo,
            corner_radius=8,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._lista_notas.grid(row=1, column=0, sticky="nsew", pady=(0, 6))
        self._lista_notas.grid_columnconfigure(0, weight=1)

        self._editor_notas = ctk.CTkTextbox(
            tab,
            height=120,
            wrap="word",
            fg_color=TEMA.fondo,
            border_width=1,
            border_color=TEMA.borde,
            text_color=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 12),
        )
        self._editor_notas.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        botones = ctk.CTkFrame(tab, fg_color="transparent")
        botones.grid(row=3, column=0, sticky="ew")
        botones.grid_columnconfigure(0, weight=1)

        BotonDorado(
            botones,
            text="Guardar",
            height=30,
            command=self._guardar_nota,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 4))
        BotonSecundario(
            botones,
            text="Nueva",
            height=30,
            command=self._nueva_nota,
        ).grid(row=0, column=1, padx=(0, 4))
        BotonSecundario(
            botones,
            text="Eliminar",
            height=30,
            command=self._eliminar_nota,
        ).grid(row=0, column=2, padx=(0, 4))
        BotonSecundario(
            botones,
            text="Todas",
            height=30,
            command=self._abrir_todas_notas,
        ).grid(row=0, column=3)

        self._estado_notas = ctk.CTkLabel(
            tab,
            text="",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._estado_notas.grid(row=4, column=0, sticky="ew", pady=(4, 0))

    def _construir_marcadores(self) -> None:
        """Crea los cuatro colores y la lista de marcadores."""
        tab = self._tab_marcas
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(3, weight=1)

        ctk.CTkLabel(
            tab,
            text="Color del marcador",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(4, 4))

        colores = ctk.CTkFrame(tab, fg_color="transparent")
        colores.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        self._botones_color: dict[str, ctk.CTkButton] = {}
        for columna, (nombre, hexadecimal) in enumerate(
            COLORES_MARCADOR.items()
        ):
            colores.grid_columnconfigure(columna, weight=1)
            boton = ctk.CTkButton(
                colores,
                text=ETIQUETAS_COLOR[nombre],
                height=32,
                corner_radius=6,
                fg_color=hexadecimal,
                hover_color=hexadecimal,
                text_color="#0A192F",
                border_width=0,
                font=(TEMA.fuente_cuerpo, 10, "bold"),
                command=envolver_callback(
                    lambda color=nombre: self._marcar(color),
                    descripcion=f"el botón de marcador «{ETIQUETAS_COLOR[nombre]}»",
                ),
            )
            boton.grid(
                row=0,
                column=columna,
                sticky="ew",
                padx=(0 if columna == 0 else 3, 0),
            )
            self._botones_color[nombre] = boton

        BotonSecundario(
            tab,
            text="Quitar marcador",
            height=30,
            command=self._quitar_marcador,
        ).grid(row=2, column=0, sticky="ew", pady=(0, 6))

        self._lista_marcadores = ctk.CTkScrollableFrame(
            tab,
            fg_color=TEMA.fondo,
            corner_radius=8,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._lista_marcadores.grid(row=3, column=0, sticky="nsew")
        self._lista_marcadores.grid_columnconfigure(0, weight=1)

    def _construir_referencias(self) -> None:
        """Crea la lista de referencias cruzadas."""
        tab = self._tab_refs
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(1, weight=1)

        self._etiqueta_refs = ctk.CTkLabel(
            tab,
            text="Referencias cruzadas",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._etiqueta_refs.grid(row=0, column=0, sticky="ew", pady=(4, 4))

        self._lista_refs = ctk.CTkScrollableFrame(
            tab,
            fg_color=TEMA.fondo,
            corner_radius=8,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._lista_refs.grid(row=1, column=0, sticky="nsew")
        self._lista_refs.grid_columnconfigure(0, weight=1)

    def _construir_originales(self) -> None:
        """Crea el selector y el detalle de la concordancia."""
        tab = self._tab_original
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(2, weight=1)

        ctk.CTkLabel(
            tab,
            text="Palabra clave",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", pady=(4, 4))

        selector = ctk.CTkFrame(tab, fg_color="transparent")
        selector.grid(row=1, column=0, sticky="ew", pady=(0, 6))
        selector.grid_columnconfigure(0, weight=1)

        self._combo_palabras = ctk.CTkComboBox(
            selector,
            values=[""],
            height=32,
            fg_color=TEMA.fondo,
            border_color=TEMA.borde,
            button_color=TEMA.dorado_oscuro,
            button_hover_color=TEMA.dorado,
            text_color=TEMA.texto,
            dropdown_fg_color=TEMA.fondo_secundario,
            dropdown_hover_color=TEMA.fondo_terciario,
            dropdown_text_color=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 11),
            command=self._mostrar_concordancia,
        )
        self._combo_palabras.grid(row=0, column=0, sticky="ew", padx=(0, 4))

        BotonSecundario(
            selector,
            text="Buscar",
            width=66,
            height=32,
            command=lambda: self._mostrar_concordancia(
                self._combo_palabras.get()
            ),
        ).grid(row=0, column=1)

        self._detalle_concordancia = ctk.CTkTextbox(
            tab,
            wrap="word",
            fg_color=TEMA.fondo,
            border_width=1,
            border_color=TEMA.borde,
            text_color=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 11),
        )
        self._detalle_concordancia.grid(row=2, column=0, sticky="nsew")
        self._detalle_concordancia.configure(state="disabled")

    def _construir_traducciones(self) -> None:
        """Crea la comparación de traducciones lado a lado."""
        tab = self._tab_traducciones
        tab.grid_columnconfigure(0, weight=1)
        tab.grid_rowconfigure(0, weight=1)
        self._comparador = ComparadorTraducciones(tab, self._base_datos)
        self._comparador.grid(row=0, column=0, sticky="nsew", pady=4)

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def mostrar_versiculo(self, fila: sqlite3.Row) -> None:
        """Carga un versículo y actualiza todas las pestañas."""
        self._fila = fila
        self._nota_actual = None
        referencia = (
            f"{fila['libro']} {int(fila['capitulo'])}:"
            f"{int(fila['numero'])}"
        )
        self._etiqueta_referencia.configure(text=referencia)
        self._vista_previa.configure(text=str(fila["texto"]).strip())
        self._editor_notas.delete("1.0", "end")

        self._refrescar_notas()
        self._refrescar_marcadores()
        if MOSTRAR_REFERENCIAS:
            self._refrescar_referencias()
        self._refrescar_originales()
        if MOSTRAR_TRADUCCIONES:
            self._refrescar_traducciones()

    def ocultar(self) -> None:
        """Oculta el panel sin destruirlo."""
        try:
            self.grid_remove()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def cerrar(self) -> None:
        """Oculta el panel desde el botón de cierre."""
        self.ocultar()

    # ------------------------------------------------------------------
    # Notas
    # ------------------------------------------------------------------

    def _refrescar_notas(self) -> None:
        """Recarga las notas del versículo actual."""
        for hijo in self._lista_notas.winfo_children():
            hijo.destroy()

        if self._fila is None:
            return
        try:
            self._notas_versiculo = self._servicio.notas_de_versiculo(
                int(self._fila["id"])
            )
        except ErrorEstudio:
            logger.exception("No se pudieron cargar las notas del versículo")
            self._notas_versiculo = []
            self._mostrar_aviso("No se pudieron cargar las notas", error=True)

        if not self._notas_versiculo:
            ctk.CTkLabel(
                self._lista_notas,
                text="Sin notas. Escribe una y pulsa Guardar.",
                font=(TEMA.fuente_cuerpo, 10),
                text_color=TEMA.texto_secundario,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=8, pady=8)
            self._nota_actual = None
            self._estado_notas.configure(text="0 notas")
            return

        ids = {nota.id for nota in self._notas_versiculo}
        if self._nota_actual not in ids:
            self._nota_actual = None

        for posicion, nota in enumerate(self._notas_versiculo):
            resumen = " ".join(nota.contenido.split())
            if len(resumen) > 52:
                resumen = resumen[:49] + "…"
            ctk.CTkButton(
                self._lista_notas,
                text=f"{nota.fecha_modificacion[:10]} · {resumen}",
                anchor="w",
                height=28,
                corner_radius=5,
                fg_color="transparent",
                hover_color=TEMA.fondo_terciario,
                text_color=TEMA.texto,
                font=(TEMA.fuente_cuerpo, 10),
                command=envolver_callback(
                    lambda identificador=nota.id: self._seleccionar_nota(
                        identificador
                    ),
                    descripcion=f"la nota «{nota.fecha_modificacion[:10]}»",
                ),
            ).grid(row=posicion, column=0, sticky="ew", padx=4, pady=1)

        self._estado_notas.configure(
            text=f"{len(self._notas_versiculo)} nota(s)"
        )

    def _seleccionar_nota(self, nota_id: int) -> None:
        """Carga una nota en el editor para modificarla."""
        nota = next(
            (item for item in self._notas_versiculo if item.id == nota_id),
            None,
        )
        if nota is None:
            return
        self._nota_actual = nota.id
        self._editor_notas.delete("1.0", "end")
        self._editor_notas.insert("1.0", nota.contenido)
        self._editor_notas.focus_set()
        self._estado_notas.configure(text="Editando nota seleccionada")

    def _nueva_nota(self) -> None:
        """Prepara el editor para una nota nueva."""
        self._nota_actual = None
        self._editor_notas.delete("1.0", "end")
        self._editor_notas.focus_set()
        self._estado_notas.configure(text="Nueva nota")

    def _guardar_nota(self) -> None:
        """Crea o actualiza la nota actual."""
        if self._fila is None:
            return
        contenido = self._editor_notas.get("1.0", "end").strip()
        if not contenido:
            self._mostrar_aviso("La nota no puede estar vacía", error=True)
            return
        try:
            identificador = self._servicio.guardar_nota(
                int(self._fila["id"]), contenido, self._nota_actual
            )
        except ErrorEstudio as exc:
            logger.exception("No se pudo guardar la nota")
            self._mostrar_aviso(str(exc), error=True)
            return
        self._nota_actual = identificador
        self._refrescar_notas()
        self._mostrar_aviso("Nota guardada")

    def _eliminar_nota(self) -> None:
        """Elimina la nota seleccionada."""
        if self._nota_actual is None:
            self._mostrar_aviso("Selecciona una nota para eliminarla", error=True)
            return
        try:
            eliminada = self._servicio.eliminar_nota(self._nota_actual)
        except ErrorEstudio as exc:
            logger.exception("No se pudo eliminar la nota")
            self._mostrar_aviso(str(exc), error=True)
            return
        self._nota_actual = None
        self._editor_notas.delete("1.0", "end")
        self._refrescar_notas()
        if eliminada:
            self._mostrar_aviso("Nota eliminada")

    def _abrir_todas_notas(self) -> None:
        """Abre la ventana con todas las notas."""
        if (
            self._ventana_notas is not None
            and self._ventana_notas.winfo_exists()
        ):
            self._ventana_notas.lift()
            return
        self._ventana_notas = VentanaNotas(
            self,
            self._base_datos,
            al_abrir_referencia=self._al_abrir_referencia,
        )

    # ------------------------------------------------------------------
    # Marcadores
    # ------------------------------------------------------------------

    def _refrescar_marcadores(self) -> None:
        """Actualiza el color activo y la lista completa de marcadores."""
        actual: Marcador | None = None
        if self._fila is not None:
            try:
                actual = self._servicio.marcador_de(int(self._fila["id"]))
            except ErrorEstudio:
                logger.exception("No se pudo consultar el marcador")

        for nombre, boton in self._botones_color.items():
            boton.configure(
                border_width=3
                if actual is not None
                and actual.color.lower() == COLORES_MARCADOR[nombre].lower()
                else 0,
                border_color=TEMA.texto,
            )

        for hijo in self._lista_marcadores.winfo_children():
            hijo.destroy()

        try:
            marcadores = self._servicio.listar_marcadores()
        except ErrorEstudio:
            logger.exception("No se pudieron cargar los marcadores")
            marcadores = []

        if not marcadores:
            ctk.CTkLabel(
                self._lista_marcadores,
                text="Todavía no hay versículos marcados.",
                font=(TEMA.fuente_cuerpo, 10),
                text_color=TEMA.texto_secundario,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=8, pady=8)
            return

        for posicion, marcador in enumerate(marcadores):
            ctk.CTkButton(
                self._lista_marcadores,
                text=f"●  {marcador.referencia}  ·  {marcador.nombre_color}",
                anchor="w",
                height=28,
                corner_radius=5,
                fg_color="transparent",
                hover_color=TEMA.fondo_terciario,
                text_color=marcador.color,
                font=(TEMA.fuente_cuerpo, 10),
                command=envolver_callback(
                    lambda item=marcador: self._abrir_marcador(item),
                    descripcion=f"el marcador «{marcador.referencia}»",
                ),
            ).grid(row=posicion, column=0, sticky="ew", padx=4, pady=1)

    def _marcar(self, color: str) -> None:
        """Marca el versículo con el color elegido."""
        if self._fila is None:
            return
        try:
            self._servicio.marcar(int(self._fila["id"]), color)
        except ErrorEstudio as exc:
            logger.exception("No se pudo marcar el versículo")
            self._mostrar_aviso(str(exc), error=True)
            return
        self._refrescar_marcadores()
        self._notificar_marca(
            int(self._fila["id"]), COLORES_MARCADOR[color]
        )
        self._mostrar_aviso(f"Marcador {ETIQUETAS_COLOR[color].lower()} guardado")

    def _notificar_marca(self, versiculo_id: int, color: str | None) -> None:
        """Avisa a la lectura para que aplique el color sin recargar."""
        if self._al_cambiar_marcador is None:
            return
        try:
            self._al_cambiar_marcador(versiculo_id, color)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _quitar_marcador(self) -> None:
        """Elimina el marcador del versículo actual."""
        if self._fila is None:
            return
        try:
            eliminado = self._servicio.desmarcar(int(self._fila["id"]))
        except ErrorEstudio as exc:
            logger.exception("No se pudo quitar el marcador")
            self._mostrar_aviso(str(exc), error=True)
            return
        self._refrescar_marcadores()
        if eliminado:
            self._notificar_marca(int(self._fila["id"]), None)
        self._mostrar_aviso(
            "Marcador eliminado" if eliminado else "El versículo no tenía marcador"
        )

    def _abrir_marcador(self, marcador: Marcador) -> None:
        """Abre el versículo de un marcador de la lista."""
        self._al_abrir_referencia(
            marcador.libro_id, marcador.capitulo, marcador.numero
        )

    # ------------------------------------------------------------------
    # Referencias cruzadas
    # ------------------------------------------------------------------

    def _refrescar_referencias(self) -> None:
        """Carga las relaciones del versículo actual."""
        if not MOSTRAR_REFERENCIAS:
            return
        for hijo in self._lista_refs.winfo_children():
            hijo.destroy()

        if self._fila is None:
            return
        referencia = (
            f"{self._fila['libro']} {int(self._fila['capitulo'])}:"
            f"{int(self._fila['numero'])}"
        )
        try:
            relaciones = self._servicio.referencias_de(referencia)
        except ErrorEstudio:
            logger.exception("No se pudieron cargar las referencias cruzadas")
            relaciones = []
            self._mostrar_aviso(
                "No se pudieron cargar las referencias", error=True
            )

        self._etiqueta_refs.configure(
            text=f"Referencias cruzadas ({len(relaciones)})"
        )
        if not relaciones:
            ctk.CTkLabel(
                self._lista_refs,
                text="No hay referencias registradas para este versículo.",
                font=(TEMA.fuente_cuerpo, 10),
                text_color=TEMA.texto_secundario,
                anchor="w",
            ).grid(row=0, column=0, sticky="ew", padx=8, pady=8)
            return

        for posicion, relacion in enumerate(relaciones):
            otra = relacion.otra(referencia)
            tema = f"  ·  {relacion.tema}" if relacion.tema else ""
            ctk.CTkButton(
                self._lista_refs,
                text=f"→  {otra}{tema}",
                anchor="w",
                height=34,
                corner_radius=5,
                fg_color="transparent",
                hover_color=TEMA.fondo_terciario,
                text_color=TEMA.texto,
                font=(TEMA.fuente_cuerpo, 10),
                command=envolver_callback(
                    lambda valor=otra: self._abrir_referencia_cruzada(valor),
                    descripcion=f"la referencia cruzada «{otra}»",
                ),
            ).grid(row=posicion, column=0, sticky="ew", padx=4, pady=1)

    def _abrir_referencia_cruzada(self, referencia: str) -> None:
        """Resuelve una referencia y la abre en la ventana principal."""
        try:
            datos = self._servicio.resolver_referencia(referencia)
        except ErrorEstudio:
            logger.exception("No se pudo resolver la referencia %s", referencia)
            self._mostrar_aviso("No se pudo abrir la referencia", error=True)
            return
        if datos is None:
            self._mostrar_aviso(
                f"{referencia} no está en la base de datos actual", error=True
            )
            return
        self._al_abrir_referencia(
            datos["libro_id"], datos["capitulo"], datos["numero"]
        )

    # ------------------------------------------------------------------
    # Concordancia
    # ------------------------------------------------------------------

    def _refrescar_originales(self) -> None:
        """Sugiere palabras del versículo y prepara el selector."""
        try:
            palabras = self._servicio.palabras_clave(limite=200)
        except ErrorEstudio:
            logger.exception("No se pudo cargar la concordancia")
            palabras = []
            self._mostrar_aviso("No se pudo cargar la concordancia", error=True)

        self._combo_palabras.configure(values=palabras or [""])
        sugeridas: list[str] = []
        if self._fila is not None:
            sugeridas = self._servicio.sugerir_palabras(
                str(self._fila["texto"]), limite=1
            )
        if sugeridas:
            self._combo_palabras.set(sugeridas[0])
            self._mostrar_concordancia(sugeridas[0])
        else:
            self._combo_palabras.set("")
            self._escribir_detalle(
                "Elige una palabra clave para ver su entrada de la concordancia."
            )

    def _mostrar_concordancia(self, termino: str) -> None:
        """Muestra la primera entrada que coincide con la palabra elegida."""
        if not termino.strip():
            self._escribir_detalle(
                "Elige una palabra clave para ver su entrada de la concordancia."
            )
            return
        try:
            entradas = self._servicio.buscar_concordancia(termino, limite=1)
        except ErrorEstudio:
            logger.exception("No se pudo consultar la concordancia")
            self._escribir_detalle("No se pudo consultar la concordancia.")
            return
        if not entradas:
            self._escribir_detalle(
                f"No hay una entrada de concordancia para «{termino}»."
            )
            return
        entrada = entradas[0]
        lineas = [
            f"{entrada.codigo} · {entrada.idioma}",
            "",
            f"Lema: {entrada.lema}",
            f"Transliteración: {entrada.transliteracion}",
            "",
            f"Definición: {entrada.definicion}",
        ]
        if entrada.palabras_clave:
            lineas.extend(
                ["", "Palabras clave: " + ", ".join(entrada.palabras_clave)]
            )
        self._escribir_detalle("\n".join(lineas))

    def _escribir_detalle(self, texto: str) -> None:
        """Reemplaza el contenido del área de concordancia."""
        self._detalle_concordancia.configure(state="normal")
        self._detalle_concordancia.delete("1.0", "end")
        self._detalle_concordancia.insert("1.0", texto)
        self._detalle_concordancia.configure(state="disabled")

    # ------------------------------------------------------------------
    # Traducciones y utilidades
    # ------------------------------------------------------------------

    def _refrescar_traducciones(self) -> None:
        """Actualiza la comparación de traducciones."""
        if not MOSTRAR_TRADUCCIONES:
            return
        if self._fila is None:
            return
        referencia = (
            f"{self._fila['libro']} {int(self._fila['capitulo'])}:"
            f"{int(self._fila['numero'])}"
        )
        self._comparador.mostrar(
            int(self._fila["libro_id"]),
            int(self._fila["capitulo"]),
            int(self._fila["numero"]),
            referencia,
        )

    def _al_cambiar_pestana(self) -> None:
        """Refresca los datos de la pestaña que se acaba de abrir."""
        pestana = self._tabs.get()
        if pestana == "Notas":
            self._refrescar_notas()
        elif pestana == "Marcas":
            self._refrescar_marcadores()
        elif pestana == "Refs":
            self._refrescar_referencias()
        elif pestana == "Original":
            self._refrescar_originales()
        elif pestana == "Trad.":
            self._refrescar_traducciones()

    def _mostrar_aviso(self, mensaje: str, *, error: bool = False) -> None:
        """Muestra un mensaje temporal en la parte inferior."""
        if self._id_aviso is not None:
            try:
                self.after_cancel(self._id_aviso)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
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
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
