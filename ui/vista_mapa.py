"""Vista interactiva de los mapas bíblicos.

La ventana combina un lienzo con los lugares y las rutas de la vida de Jesús,
una línea de tiempo por etapas y un panel de detalle. El fondo se toma de
``assets/mapa_base.png`` cuando existe; si no, se dibuja un mapa esquemático de
Israel y la región para que la vista siga siendo utilizable.

La lógica geográfica y la selección de lugares viven en ``mapas/geografia.py``
para poder probarlas sin Tkinter.
"""

from __future__ import annotations

import functools
import logging
import math
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from typing import Any, Final

import customtkinter as ctk
from PIL import Image, ImageTk

from config import (
    NOMBRE_APP,
    RUTA_DATOS_LUGARES,
    RUTA_DATOS_VIAJES,
    RUTA_MAPA_BASE,
)
from mapas.geografia import (
    DatosMapa,
    ErrorMapas,
    Etapa,
    Lugar,
    TransformacionMapa,
    cargar_datos,
    seleccionar_lugares_por_etapa,
    seleccionar_ruta_por_etapa,
)
from ui.componentes import BotonDorado, BotonSecundario, mostrar_centrada
from ui.errores import envolver_callback
from ui.tema import TEMA

logger = logging.getLogger(__name__)

ANCHO_VENTANA: Final[int] = 1200
ALTO_VENTANA: Final[int] = 840
ANCHO_MINIMO: Final[int] = 900
ALTO_MINIMO: Final[int] = 620
ANCHO_PANEL: Final[int] = 310

INTERVALO_REDIBUJO_MS: Final[int] = 50
INTERVALO_CARGA_MS: Final[int] = 60
INTERVALO_ANIMACION_MS: Final[int] = 55
INTERVALO_REPRODUCCION_MS: Final[int] = 3400

UMBRAL_LENTO_MS: Final[float] = 100.0
UMBRAL_RATON_MS: Final[float] = 20.0
MAX_BOTONES_LUGARES: Final[int] = 12

RADIO_ETAPA: Final[int] = 7
RADIO_OTRO: Final[int] = 5
FACTOR_RUEDA: Final[float] = 1.15

COLOR_FONDO_MAPA: Final[str] = "#0B1F33"
COLOR_TIERRA: Final[str] = "#1C3326"
COLOR_TIERRA_SECA: Final[str] = "#243A2C"
COLOR_AGUA: Final[str] = "#123B5A"
COLOR_AGUA_CLARA: Final[str] = "#2E6F92"
COLOR_COSTA: Final[str] = "#5B7A63"
COLOR_GRILLA: Final[str] = "#2A4A63"
COLOR_MARCADOR: Final[str] = "#5A7088"
COLOR_ETIQUETA: Final[str] = "#8AA0B4"

# Costa mediterránea aproximada, de norte a sur.
COSTA_MEDITERRANEA: Final[tuple[tuple[float, float], ...]] = (
    (33.10, 35.10),
    (32.95, 35.06),
    (32.83, 34.97),
    (32.60, 34.90),
    (32.45, 34.88),
    (32.10, 34.74),
    (31.90, 34.66),
    (31.67, 34.56),
    (31.50, 34.45),
    (31.30, 34.35),
)

# Contorno esquemático del mar Muerto.
CONTORNO_MAR_MUERTO: Final[tuple[tuple[float, float], ...]] = (
    (31.79, 35.55),
    (31.65, 35.55),
    (31.50, 35.52),
    (31.35, 35.47),
    (31.20, 35.42),
    (31.18, 35.38),
    (31.32, 35.40),
    (31.48, 35.43),
    (31.65, 35.47),
    (31.78, 35.50),
)

# Cauce aproximado del Jordán.
CAUCE_JORDAN: Final[tuple[tuple[float, float], ...]] = (
    (33.25, 35.62),
    (33.00, 35.60),
    (32.85, 35.60),
    (32.75, 35.59),
    (32.55, 35.57),
    (32.30, 35.56),
    (32.00, 35.55),
    (31.80, 35.55),
    (31.60, 35.52),
    (31.45, 35.48),
    (31.25, 35.43),
)


def _medir(nombre: str, *, umbral_ms: float = UMBRAL_LENTO_MS) -> Any:
    """Registra el tiempo de una función y avisa si supera el umbral.

    El registro normal se hace en ``DEBUG`` para no llenar el log durante el
    zoom o la reproducción. Si una llamada tarda más de ``umbral_ms`` se
    registra en ``WARNING``, que es visible con la configuración habitual.
    """

    def decorador(funcion: Any) -> Any:
        @functools.wraps(funcion)
        def envuelto(*args: Any, **kwargs: Any) -> Any:
            inicio = time.perf_counter()
            try:
                return funcion(*args, **kwargs)
            finally:
                transcurrido = (time.perf_counter() - inicio) * 1000.0
                if transcurrido > umbral_ms:
                    logger.warning(
                        "Mapa: %s tardó %.1f ms (umbral %.0f ms)",
                        nombre,
                        transcurrido,
                        umbral_ms,
                    )
                else:
                    logger.debug("Mapa: %s tardó %.1f ms", nombre, transcurrido)

        return envuelto

    return decorador


class VistaMapa(ctk.CTkToplevel):
    """Ventana con el mapa interactivo de Israel y la región."""

    def __init__(
        self,
        maestro: ctk.CTk,
        *,
        ruta_lugares: str | Path = RUTA_DATOS_LUGARES,
        ruta_viajes: str | Path = RUTA_DATOS_VIAJES,
        ruta_fondo: str | Path = RUTA_MAPA_BASE,
        datos: DatosMapa | None = None,
    ) -> None:
        """Crea la vista y carga los datos geográficos.

        Args:
            maestro: Ventana principal.
            ruta_lugares: JSON con los lugares bíblicos.
            ruta_viajes: JSON con las etapas de la vida de Jesús.
            ruta_fondo: Imagen opcional usada como fondo del mapa.
            datos: Datos ya cargados. Se usa en pruebas para evitar leer
                archivos o para inyectar un conjunto controlado.

        Raises:
            ErrorMapas: Si se inyectan datos sin etapas para mostrar.
        """
        super().__init__(maestro)
        self._maestro = maestro
        self._ruta_lugares = Path(ruta_lugares)
        self._ruta_viajes = Path(ruta_viajes)
        self._ruta_fondo = Path(ruta_fondo)
        self._datos = datos
        if datos is not None and not datos.etapas:
            raise ErrorMapas("No hay etapas para mostrar en el mapa.")

        self._transformacion = TransformacionMapa()
        self._fondo_original = (
            self._cargar_fondo(ruta_fondo) if datos is not None else None
        )
        self._fondo_photo: ImageTk.PhotoImage | None = None
        self._cache_fondo: (
            tuple[tuple[int, int, int, int, int, int], ImageTk.PhotoImage]
            | None
        ) = None
        # El fondo esquemático se crea una vez por tamaño de lienzo y después
        # solo se reutiliza (se mueve o se escala con el zoom y el arrastre).
        self._fondo_clave: tuple[int, int] | None = None
        self._escala_dibujada: float | None = None
        self._desplazamiento_dibujado = (0.0, 0.0)
        self._grilla_desplazada = False
        self._etiquetas_grilla_lon: list[tuple[int, float]] = []
        self._etiquetas_grilla_lat: list[tuple[int, float]] = []

        self._indice_etapa = 0
        self._lugar_seleccionado: str | None = None
        self._items_lugar: dict[str, tuple[int, int]] = {}
        self._coords_lugar: dict[
            str, tuple[tuple[float, float, float, float], tuple[float, float, str]]
        ] = {}
        self._estilos_lugar: dict[str, tuple[Any, ...] | None] = {}
        self._items_ruta: tuple[int, int] | None = None
        self._item_seleccion: int | None = None
        self._hover_id: str | None = None
        self._detalle_cache: tuple[str, ...] | None = None
        self._botones_lugar: list[BotonSecundario] = []
        self._ids_botones_lugar: list[str | None] = []
        self._textos_botones_lugar: list[str | None] = []

        self._arrastrando = False
        self._ultimo_punto = (0, 0)
        self._movido = False

        self._id_redibujo: str | None = None
        self._id_animacion: str | None = None
        self._id_reanudacion: str | None = None
        self._id_reproduccion: str | None = None
        self._id_fin_etapa: str | None = None
        self._id_carga: str | None = None
        self._animacion: dict[str, Any] | None = None
        self._reproduciendo = False
        self._actualizando_slider = False
        self._posicionada = False
        self._cerrada = False
        self._cargando = False
        self._generacion_carga = 0
        self._cola_carga: queue.Queue[
            tuple[int, str, DatosMapa | BaseException | None, Image.Image | None]
        ] = queue.Queue()
        self._aviso_accion = "ocultar"

        self._configurar_ventana()
        self._construir_interfaz()
        self._conectar_eventos()
        if datos is not None:
            self._actualizar_etapa(0, animar=False)
        else:
            self._iniciar_carga()
        self.withdraw()

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _configurar_ventana(self) -> None:
        """Aplica título, tamaño y colores de la ventana."""
        self.title(f"Mapas bíblicos · {NOMBRE_APP}")
        self.geometry(f"{ANCHO_VENTANA}x{ALTO_VENTANA}")
        self.minsize(ANCHO_MINIMO, ALTO_MINIMO)
        self.configure(fg_color=TEMA.fondo)
        try:
            self.transient(self._maestro)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _construir_interfaz(self) -> None:
        """Crea la cabecera, el aviso, el lienzo, el panel y la línea de tiempo."""
        self.grid_rowconfigure(2, weight=1)
        self.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(self, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=22, pady=(16, 8))
        cabecera.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecera,
            text="Mapas bíblicos",
            font=(TEMA.fuente_titulo, 25, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            cabecera,
            text="Lugares y recorridos de la vida de Jesús",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        BotonSecundario(
            cabecera,
            text="⟲  Restablecer vista",
            height=32,
            command=self._restablecer_vista,
        ).grid(row=0, column=1, rowspan=2, sticky="e")

        self._aviso = ctk.CTkFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=10,
            border_width=1,
            border_color=TEMA.dorado_oscuro,
        )
        self._aviso.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        self._aviso.grid_columnconfigure(0, weight=1)
        self._texto_aviso = ctk.CTkLabel(
            self._aviso,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto,
            anchor="w",
            justify="left",
            wraplength=ANCHO_VENTANA - 240,
        )
        self._texto_aviso.grid(row=0, column=0, sticky="ew", padx=14, pady=8)
        self._boton_aviso = BotonSecundario(
            self._aviso,
            text="Ocultar",
            width=100,
            height=28,
            command=self._accion_aviso,
        )
        self._boton_aviso.grid(row=0, column=1, padx=(0, 10), pady=6)
        self._aviso.grid_remove()

        cuerpo = ctk.CTkFrame(self, fg_color="transparent")
        cuerpo.grid(row=2, column=0, sticky="nsew", padx=22)
        cuerpo.grid_rowconfigure(0, weight=1)
        cuerpo.grid_columnconfigure(0, weight=1)

        marco_lienzo = ctk.CTkFrame(
            cuerpo,
            fg_color=TEMA.fondo_secundario,
            corner_radius=12,
            border_width=1,
            border_color=TEMA.borde,
        )
        marco_lienzo.grid(row=0, column=0, sticky="nsew")
        marco_lienzo.grid_rowconfigure(0, weight=1)
        marco_lienzo.grid_columnconfigure(0, weight=1)

        self._lienzo = ctk.CTkCanvas(
            marco_lienzo,
            background=COLOR_FONDO_MAPA,
            highlightthickness=0,
            bd=0,
        )
        self._lienzo.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

        self._panel = ctk.CTkScrollableFrame(
            cuerpo,
            width=ANCHO_PANEL,
            fg_color=TEMA.fondo_secundario,
            corner_radius=12,
            border_width=1,
            border_color=TEMA.borde,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._panel.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self._panel.grid_columnconfigure(0, weight=1)

        self._construir_panel_detalle()
        self._construir_linea_tiempo()

        pie = ctk.CTkFrame(self, fg_color="transparent")
        pie.grid(row=4, column=0, sticky="ew", padx=22, pady=(6, 12))
        pie.grid_columnconfigure(0, weight=1)

        self._estado = ctk.CTkLabel(
            pie,
            text="Rueda del ratón: zoom · Arrastrar: mover · Clic: detalle",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._estado.grid(row=0, column=0, sticky="ew")

    def _construir_panel_detalle(self) -> None:
        """Crea el panel lateral con el lugar y la etapa actual."""
        ctk.CTkLabel(
            self._panel,
            text="Lugar seleccionado",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=14, pady=(14, 4))

        self._nombre_lugar = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 18, "bold"),
            text_color=TEMA.texto,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._nombre_lugar.grid(row=1, column=0, sticky="ew", padx=14)

        self._pasaje_lugar = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_lectura, 12, "italic"),
            text_color=TEMA.dorado_claro,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._pasaje_lugar.grid(row=2, column=0, sticky="ew", padx=14, pady=(2, 0))

        self._region_lugar = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._region_lugar.grid(row=3, column=0, sticky="ew", padx=14, pady=(2, 0))

        self._descripcion_lugar = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.texto,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._descripcion_lugar.grid(
            row=4, column=0, sticky="ew", padx=14, pady=(8, 0)
        )

        self._coordenadas = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 9),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._coordenadas.grid(row=5, column=0, sticky="ew", padx=14, pady=(4, 0))

        ctk.CTkFrame(
            self._panel, height=1, fg_color=TEMA.borde
        ).grid(row=6, column=0, sticky="ew", padx=14, pady=12)

        ctk.CTkLabel(
            self._panel,
            text="Etapa actual",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=7, column=0, sticky="ew", padx=14)

        self._nombre_etapa = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 16, "bold"),
            text_color=TEMA.texto,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._nombre_etapa.grid(row=8, column=0, sticky="ew", padx=14, pady=(2, 0))

        self._pasaje_etapa = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_lectura, 11, "italic"),
            text_color=TEMA.dorado_claro,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._pasaje_etapa.grid(row=9, column=0, sticky="ew", padx=14)

        self._descripcion_etapa = ctk.CTkLabel(
            self._panel,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
            justify="left",
            wraplength=ANCHO_PANEL - 40,
        )
        self._descripcion_etapa.grid(
            row=10, column=0, sticky="ew", padx=14, pady=(6, 0)
        )

        ctk.CTkLabel(
            self._panel,
            text="Lugares de la etapa",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=11, column=0, sticky="ew", padx=14, pady=(12, 4))

        self._marco_lugares = ctk.CTkFrame(
            self._panel, fg_color="transparent"
        )
        self._marco_lugares.grid(row=12, column=0, sticky="ew", padx=10, pady=(0, 14))
        self._marco_lugares.grid_columnconfigure(0, weight=1)
        self._crear_botones_lugar()
        self._precalentar_panel()

    def _crear_botones_lugar(self) -> None:
        """Crea una reserva de botones que se reutiliza en todas las etapas."""
        cantidad = MAX_BOTONES_LUGARES
        if self._datos is not None:
            cantidad = max(
                cantidad,
                max(
                    (len(etapa.lugares) for etapa in self._datos.etapas),
                    default=0,
                ),
            )
        for indice in range(cantidad):
            self._crear_boton_lugar(indice)

    def _crear_boton_lugar(self, indice: int) -> BotonSecundario:
        """Añade un botón oculto a la reserva de lugares de la etapa."""
        boton = BotonSecundario(
            self._marco_lugares,
            text="",
            height=27,
            font=(TEMA.fuente_cuerpo, 11),
            anchor="w",
            command=lambda i=indice: self._seleccionar_lugar_boton(i),
        )
        boton.grid(row=indice, column=0, sticky="ew", pady=1)
        boton.grid_remove()
        self._botones_lugar.append(boton)
        self._ids_botones_lugar.append(None)
        self._textos_botones_lugar.append(None)
        return boton

    def _precalentar_panel(self) -> None:
        """Calcula fuentes y ajustes de línea antes de mostrar la ventana.

        El primer cambio de texto de una etiqueta con emoji o con ajuste de
        línea puede tardar cientos de milisegundos porque Tk mide las fuentes.
        Al hacerlo durante la construcción, antes de ``mostrar()``, ese coste
        no bloquea al usuario. Después se deja el panel en su estado inicial.
        """
        ejemplos = (
            (self._nombre_lugar, "Nombre de ejemplo"),
            (self._pasaje_lugar, "📖 Referencia 1:1"),
            (self._region_lugar, "Región de ejemplo"),
            (
                self._descripcion_lugar,
                "Texto de ejemplo para calcular el ajuste de línea del panel.",
            ),
            (self._coordenadas, "0.0000° N · 0.0000° E"),
            (self._nombre_etapa, "Etapa de ejemplo"),
            (self._pasaje_etapa, "📖 Referencia 1:1"),
            (
                self._descripcion_etapa,
                "Texto de ejemplo para calcular el ajuste de línea del panel.",
            ),
        )
        for etiqueta, texto in ejemplos:
            etiqueta.configure(text=texto)
        for etiqueta, _ in ejemplos:
            etiqueta.configure(text="")
        self._detalle_cache = None

    def _seleccionar_lugar_boton(self, indice: int) -> None:
        """Selecciona el lugar asociado a un botón de la reserva."""
        if 0 <= indice < len(self._ids_botones_lugar):
            lugar_id = self._ids_botones_lugar[indice]
            if lugar_id is not None:
                self._seleccionar_lugar(lugar_id)

    def _construir_linea_tiempo(self) -> None:
        """Crea el control deslizante y los botones de reproducción."""
        linea = ctk.CTkFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=12,
            border_width=1,
            border_color=TEMA.borde,
        )
        linea.grid(row=3, column=0, sticky="ew", padx=22, pady=(10, 0))
        linea.grid_columnconfigure(0, weight=1)

        self._etiqueta_etapa = ctk.CTkLabel(
            linea,
            text="",
            font=(TEMA.fuente_cuerpo, 12, "bold"),
            text_color=TEMA.texto,
            anchor="w",
        )
        self._etiqueta_etapa.grid(
            row=0, column=0, sticky="ew", padx=14, pady=(10, 0)
        )

        controles = ctk.CTkFrame(linea, fg_color="transparent")
        controles.grid(row=1, column=0, sticky="ew", padx=14, pady=(6, 10))
        controles.grid_columnconfigure(3, weight=1)

        BotonSecundario(
            controles,
            text="◀  Anterior",
            width=92,
            height=30,
            command=envolver_callback(
                lambda: self._ir_a_etapa(self._indice_etapa - 1),
                descripcion="el botón de etapa anterior del mapa",
            ),
        ).grid(row=0, column=0, padx=(0, 6))

        self._boton_reproducir = BotonDorado(
            controles,
            text="▶  Reproducir",
            width=126,
            height=30,
            command=self._alternar_reproduccion,
        )
        self._boton_reproducir.grid(row=0, column=1, padx=(0, 6))

        BotonSecundario(
            controles,
            text="Siguiente  ▶",
            width=92,
            height=30,
            command=envolver_callback(
                lambda: self._ir_a_etapa(self._indice_etapa + 1),
                descripcion="el botón de etapa siguiente del mapa",
            ),
        ).grid(row=0, column=2, padx=(0, 10))

        maximo = max(1, len(self._datos.etapas) - 1) if self._datos else 1
        self._slider = ctk.CTkSlider(
            controles,
            from_=0,
            to=maximo,
            number_of_steps=maximo,
            command=self._al_mover_slider,
            progress_color=TEMA.dorado,
            button_color=TEMA.dorado,
            button_hover_color=TEMA.dorado_claro,
            fg_color=TEMA.fondo_terciario,
            height=18,
            state="normal" if self._datos and len(self._datos.etapas) > 1 else "disabled",
        )
        self._slider.grid(row=0, column=3, sticky="ew", padx=(0, 10))
        self._slider.set(0)

        self._contador = ctk.CTkLabel(
            controles,
            text="Cargando…" if self._datos is None else "",
            font=(TEMA.fuente_cuerpo, 11, "bold"),
            text_color=TEMA.dorado,
            width=48,
        )
        self._contador.grid(row=0, column=4)

    def _conectar_eventos(self) -> None:
        """Asocia el zoom, el arrastre y el cierre con el lienzo."""
        self._lienzo.bind("<Configure>", self._al_redimensionar)
        self._lienzo.bind("<MouseWheel>", self._al_rueda)
        self._lienzo.bind("<Button-4>", self._al_rueda_linux)
        self._lienzo.bind("<Button-5>", self._al_rueda_linux)
        self._lienzo.bind("<ButtonPress-1>", self._iniciar_arrastre)
        self._lienzo.bind("<B1-Motion>", self._mover_arrastre)
        self._lienzo.bind("<ButtonRelease-1>", self._terminar_arrastre)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind(
            "<Escape>",
            envolver_callback(
                lambda _evento: self._cerrar(),
                descripcion="el cierre del mapa con Escape",
            ),
        )

    # ------------------------------------------------------------------
    # Avisos y carga diferida
    # ------------------------------------------------------------------

    def _mostrar_aviso(self, mensaje: str, *, accion: str = "ocultar") -> None:
        """Muestra un aviso bajo la cabecera sin cerrar la ventana."""
        self._aviso_accion = accion
        try:
            self._texto_aviso.configure(text=mensaje)
            self._boton_aviso.configure(
                text="Reintentar" if accion == "reintentar" else "Ocultar"
            )
            self._aviso.grid()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _ocultar_aviso(self) -> None:
        """Oculta el aviso y deja libre el espacio del lienzo."""
        try:
            self._aviso.grid_remove()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _accion_aviso(self) -> None:
        """Ejecuta la acción del aviso: reintentar la carga u ocultarlo."""
        if self._aviso_accion == "reintentar":
            self._reintentar_carga()
        else:
            self._ocultar_aviso()

    def _configurar_slider(self) -> None:
        """Ajusta el rango del control deslizante a las etapas disponibles."""
        total = len(self._datos.etapas) if self._datos is not None else 0
        maximo = max(1, total - 1)
        try:
            self._slider.configure(
                to=maximo,
                number_of_steps=maximo,
                state="normal" if total > 1 else "disabled",
            )
            self._slider.set(0)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _iniciar_carga(self) -> None:
        """Lanza la lectura de datos y del fondo en un hilo aparte."""
        if self._datos is not None or self._cargando:
            return
        self._cargando = True
        self._generacion_carga += 1
        generacion = self._generacion_carga
        self._mostrar_aviso("Cargando datos del mapa…")
        try:
            self._boton_aviso.configure(state="disabled")
            self._contador.configure(text="Cargando…")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        hilo = threading.Thread(
            target=self._trabajo_carga,
            args=(
                generacion,
                self._ruta_lugares,
                self._ruta_viajes,
                self._ruta_fondo,
            ),
            name="carga-mapa",
            daemon=True,
        )
        hilo.start()
        self._id_carga = self.after(INTERVALO_CARGA_MS, self._revisar_carga)

    def _trabajo_carga(
        self,
        generacion: int,
        ruta_lugares: Path,
        ruta_viajes: Path,
        ruta_fondo: Path,
    ) -> None:
        """Carga datos y fondo fuera del hilo de Tk y los entrega por la cola."""
        try:
            datos = cargar_datos(ruta_lugares, ruta_viajes)
            if not datos.etapas:
                raise ErrorMapas("No hay etapas para mostrar en el mapa.")
            fondo = self._cargar_fondo(ruta_fondo)
        except BaseException as error:  # noqa: BLE001 - se informa en la interfaz
            logger.exception("No se pudieron cargar los datos del mapa")
            self._cola_carga.put((generacion, "error", error, None))
            return
        self._cola_carga.put((generacion, "ok", datos, fondo))

    @_medir("_revisar_carga")
    def _revisar_carga(self) -> None:
        """Sondea la cola de carga desde el hilo de Tk."""
        self._id_carga = None
        if self._cerrada:
            return
        try:
            generacion, estado, carga, fondo = self._cola_carga.get_nowait()
        except queue.Empty:
            self._id_carga = self.after(INTERVALO_CARGA_MS, self._revisar_carga)
            return
        if generacion != self._generacion_carga:
            self._id_carga = self.after(INTERVALO_CARGA_MS, self._revisar_carga)
            return
        if estado == "error":
            error = (
                carga
                if isinstance(carga, BaseException)
                else ErrorMapas("Error desconocido al cargar el mapa.")
            )
            self._mostrar_error_carga(error)
            return
        datos = carga if isinstance(carga, DatosMapa) else None
        if datos is None:
            self._mostrar_error_carga(
                ErrorMapas("No se recibieron datos válidos del mapa.")
            )
            return
        self._aplicar_datos(
            datos, fondo if isinstance(fondo, Image.Image) else None
        )

    def _aplicar_datos(
        self, datos: DatosMapa, fondo: Image.Image | None
    ) -> None:
        """Integra en la interfaz los datos cargados en segundo plano."""
        self._datos = datos
        self._fondo_original = fondo
        self._cache_fondo = None
        self._fondo_clave = None
        self._escala_dibujada = None
        self._grilla_desplazada = False
        self._cargando = False
        try:
            self._boton_aviso.configure(state="normal")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        self._configurar_slider()
        self._actualizar_etapa(0, animar=False)
        if fondo is None:
            self._mostrar_aviso(
                "No se encontró assets/mapa_base.png: se muestra un mapa "
                "esquemático. Añade tu propia imagen para reemplazarlo."
            )
        else:
            self._ocultar_aviso()
        try:
            self._estado.configure(
                text="Mapa listo · Rueda: zoom · Arrastrar: mover · Clic: detalle"
            )
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _mostrar_error_carga(self, error: BaseException) -> None:
        """Informa de un fallo de carga sin cerrar la ventana."""
        self._cargando = False
        logger.error("Error al cargar el mapa: %s", error)
        try:
            self._boton_aviso.configure(state="normal")
            self._contador.configure(text="Sin datos")
            self._etiqueta_etapa.configure(
                text="No se pudieron cargar las etapas del mapa"
            )
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        self._mostrar_aviso(
            f"No se pudieron cargar los datos del mapa: {error}. "
            "La ventana sigue abierta; revisa los archivos o pulsa Reintentar.",
            accion="reintentar",
        )
        self._redibujar()

    def _reintentar_carga(self) -> None:
        """Vuelve a intentar la carga tras un error."""
        if self._cargando:
            return
        self._ocultar_aviso()
        self._iniciar_carga()

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def mostrar(self) -> None:
        """Muestra la ventana y le da el foco."""
        if not self._posicionada:
            self._posicionada = True
            mostrar_centrada(self, self._maestro, ANCHO_VENTANA, ALTO_VENTANA)
        else:
            self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def cerrar(self) -> None:
        """Detiene las animaciones y cierra la ventana."""
        self._cerrada = True
        self._detener_reproduccion()
        self._detener_animacion()
        if self._id_redibujo is not None:
            try:
                self.after_cancel(self._id_redibujo)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_redibujo = None
        self._generacion_carga += 1
        if self._id_carga is not None:
            try:
                self.after_cancel(self._id_carga)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_carga = None
        try:
            self.destroy()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    # ------------------------------------------------------------------
    # Fondo
    # ------------------------------------------------------------------

    def _cargar_fondo(self, ruta: str | Path) -> Image.Image | None:
        """Carga la imagen de fondo si existe; si falla, usa el generado."""
        camino = Path(ruta)
        if not camino.is_file():
            logger.info(
                "No se encontró %s; se usará el fondo esquemático.",
                camino,
            )
            return None
        try:
            return Image.open(camino).convert("RGB")
        except (OSError, ValueError):
            logger.exception("No se pudo abrir la imagen de fondo %s", camino)
            return None

    @_medir("_dibujar_fondo")
    def _dibujar_fondo(self) -> None:
        """Dibuja la imagen o el fondo esquemático y los rótulos fijos.

        El fondo esquemático se genera una sola vez por tamaño de lienzo. En
        los redibujos posteriores se reutilizan sus elementos y solo se
        actualizan sus coordenadas cuando cambia el zoom o el desplazamiento.
        """
        clave = (
            int(round(self._transformacion.ancho)),
            int(round(self._transformacion.alto)),
        )
        if self._fondo_original is not None:
            # La imagen real se recorta según el encuadre. Mientras el tamaño
            # del lienzo y la transformación no cambien se reutiliza el
            # recorte y el elemento ya dibujado.
            desplazamiento = (
                self._transformacion.desplazamiento_x,
                self._transformacion.desplazamiento_y,
            )
            if (
                self._fondo_clave == clave
                and self._escala_dibujada == self._transformacion.escala
                and self._desplazamiento_dibujado == desplazamiento
                and self._lienzo.find_withtag("fondo")
            ):
                return
            self._etiquetas_grilla_lon.clear()
            self._etiquetas_grilla_lat.clear()
            self._lienzo.delete("fondo")
            self._dibujar_fondo_imagen()
            self._lienzo.addtag_withtag("movible", "fondo")
            self._dibujar_rotulos_fijos()
            self._lienzo.tag_lower("fondo")
            self._fondo_clave = clave
            self._marcar_transformacion_dibujada()
            return

        if self._fondo_clave == clave and self._lienzo.find_withtag("fondo_movil"):
            self._reubicar_fondo()
            return

        self._lienzo.delete("fondo")
        self._dibujar_fondo_generado()
        self._lienzo.addtag_withtag("fondo_movil", "fondo")
        self._lienzo.addtag_withtag("movible", "fondo")
        # El rectángulo base siempre cubre el lienzo; no debe desplazarse.
        self._lienzo.dtag("fondo_rect", "fondo_movil")
        self._lienzo.dtag("fondo_rect", "movible")
        self._dibujar_rotulos_fijos()
        self._lienzo.tag_lower("fondo")
        self._fondo_clave = clave
        self._marcar_transformacion_dibujada()

    def _marcar_transformacion_dibujada(self) -> None:
        """Guarda la transformación con la que se dibujó el fondo actual."""
        self._escala_dibujada = self._transformacion.escala
        self._desplazamiento_dibujado = (
            self._transformacion.desplazamiento_x,
            self._transformacion.desplazamiento_y,
        )
        self._grilla_desplazada = False

    def _reubicar_fondo(self) -> None:
        """Mueve y escala el fondo existente sin volver a generarlo."""
        if self._fondo_original is not None or self._escala_dibujada is None:
            return
        escala = self._transformacion.escala
        desplazamiento = (
            self._transformacion.desplazamiento_x,
            self._transformacion.desplazamiento_y,
        )
        cambio = (
            escala != self._escala_dibujada
            or desplazamiento != self._desplazamiento_dibujado
        )
        if not cambio and not self._grilla_desplazada:
            return
        if cambio:
            factor = escala / self._escala_dibujada
            if factor != 1.0:
                self._lienzo.scale(
                    "fondo_movil",
                    self._desplazamiento_dibujado[0],
                    self._desplazamiento_dibujado[1],
                    factor,
                    factor,
                )
            dx = desplazamiento[0] - self._desplazamiento_dibujado[0]
            dy = desplazamiento[1] - self._desplazamiento_dibujado[1]
            if dx or dy:
                self._lienzo.move("fondo_movil", dx, dy)
        self._actualizar_etiquetas_grilla()
        self._escala_dibujada = escala
        self._desplazamiento_dibujado = desplazamiento
        self._grilla_desplazada = False

    def _actualizar_etiquetas_grilla(self) -> None:
        """Recoloca las etiquetas de la grilla que no siguen el zoom."""
        transformacion = self._transformacion
        limites = transformacion.limites
        for item, longitud in self._etiquetas_grilla_lon:
            x, _ = transformacion.proyectar(limites.lat_max, longitud)
            _, y1 = transformacion.proyectar(limites.lat_min, longitud)
            self._lienzo.coords(
                item, x, min(transformacion.alto - 4, y1 + 10)
            )
        for item, latitud in self._etiquetas_grilla_lat:
            _, y = transformacion.proyectar(latitud, limites.lon_min)
            self._lienzo.coords(item, 6, y)

    @_medir("_dibujar_fondo_imagen")
    def _dibujar_fondo_imagen(self) -> None:
        """Dibuja solo la porción visible de la imagen de fondo."""
        transformacion = self._transformacion
        x0, y0 = transformacion.a_mundo(0, 0)
        x1, y1 = transformacion.a_mundo(
            transformacion.ancho, transformacion.alto
        )
        x0 = max(0.0, min(transformacion.ancho, x0))
        y0 = max(0.0, min(transformacion.alto, y0))
        x1 = max(0.0, min(transformacion.ancho, x1))
        y1 = max(0.0, min(transformacion.alto, y1))
        if x1 <= x0 or y1 <= y0:
            return

        imagen = self._fondo_original
        assert imagen is not None
        escala_x = imagen.width / transformacion.ancho
        escala_y = imagen.height / transformacion.alto
        caja = (
            int(math.floor(x0 * escala_x)),
            int(math.floor(y0 * escala_y)),
            int(math.ceil(x1 * escala_x)),
            int(math.ceil(y1 * escala_y)),
        )
        caja = (
            max(0, caja[0]),
            max(0, caja[1]),
            min(imagen.width, caja[2]),
            min(imagen.height, caja[3]),
        )
        if caja[2] <= caja[0] or caja[3] <= caja[1]:
            return

        destino_x, destino_y = transformacion.a_pantalla(x0, y0)
        destino_x2, destino_y2 = transformacion.a_pantalla(x1, y1)
        ancho = max(1, int(round(destino_x2 - destino_x)))
        alto = max(1, int(round(destino_y2 - destino_y)))

        clave = (caja[0], caja[1], caja[2], caja[3], ancho, alto)
        if self._cache_fondo is not None and self._cache_fondo[0] == clave:
            foto = self._cache_fondo[1]
        else:
            recorte = imagen.crop(caja)
            recorte = recorte.resize((ancho, alto), Image.Resampling.BILINEAR)
            foto = ImageTk.PhotoImage(recorte)
            self._cache_fondo = (clave, foto)
        self._fondo_photo = foto
        self._lienzo.create_image(
            destino_x,
            destino_y,
            image=foto,
            anchor="nw",
            tags=("mapa", "fondo"),
        )

    @_medir("_dibujar_fondo_generado")
    def _dibujar_fondo_generado(self) -> None:
        """Dibuja un mapa esquemático cuando no hay imagen de fondo."""
        transformacion = self._transformacion
        self._etiquetas_grilla_lon.clear()
        self._etiquetas_grilla_lat.clear()

        def punto(latitud: float, longitud: float) -> tuple[float, float]:
            return transformacion.proyectar(latitud, longitud)

        self._lienzo.create_rectangle(
            0,
            0,
            transformacion.ancho,
            transformacion.alto,
            fill=COLOR_FONDO_MAPA,
            outline="",
            tags=("mapa", "fondo", "fondo_rect"),
        )

        costa = [punto(lat, lon) for lat, lon in COSTA_MEDITERRANEA]
        tierra = costa + [
            transformacion.a_pantalla(
                transformacion.ancho + 600, transformacion.alto + 600
            ),
            transformacion.a_pantalla(transformacion.ancho + 600, -600),
        ]
        self._lienzo.create_polygon(
            *self._aplanar(tierra),
            fill=COLOR_TIERRA,
            outline=COLOR_COSTA,
            width=1,
            tags=("mapa", "fondo"),
        )

        # Franja más seca al este del Jordán y en el Néguev.
        desierto = [
            punto(33.20, 35.65),
            punto(32.90, 35.75),
            punto(32.45, 35.70),
            punto(32.00, 35.65),
            punto(31.60, 35.60),
            punto(31.20, 35.50),
            punto(30.85, 35.10),
            punto(30.85, 36.55),
            punto(33.20, 36.55),
        ]
        self._lienzo.create_polygon(
            *self._aplanar(desierto),
            fill=COLOR_TIERRA_SECA,
            outline="",
            tags=("mapa", "fondo"),
        )

        self._dibujar_grilla(punto)

        galilea_x1, galilea_y1 = punto(32.86, 35.53)
        galilea_x2, galilea_y2 = punto(32.74, 35.65)
        self._lienzo.create_oval(
            min(galilea_x1, galilea_x2),
            min(galilea_y1, galilea_y2),
            max(galilea_x1, galilea_x2),
            max(galilea_y1, galilea_y2),
            fill=COLOR_AGUA,
            outline=COLOR_AGUA_CLARA,
            width=1,
            tags=("mapa", "fondo"),
        )
        self._lienzo.create_polygon(
            *self._aplanar(
                [punto(lat, lon) for lat, lon in CONTORNO_MAR_MUERTO]
            ),
            fill=COLOR_AGUA,
            outline=COLOR_AGUA_CLARA,
            width=1,
            tags=("mapa", "fondo"),
        )

        jordan = [punto(lat, lon) for lat, lon in CAUCE_JORDAN]
        self._lienzo.create_line(
            *self._aplanar(jordan),
            fill=COLOR_AGUA_CLARA,
            width=3,
            smooth=True,
            tags=("mapa", "fondo"),
        )
        self._lienzo.create_line(
            *self._aplanar(costa),
            fill=COLOR_COSTA,
            width=2,
            smooth=True,
            tags=("mapa", "fondo"),
        )

        etiquetas = (
            ("Mar Mediterráneo", 32.35, 34.25, 12, "#5F87A8"),
            ("Galilea", 32.93, 35.30, 14, "#6F8F7A"),
            ("Samaria", 32.20, 35.10, 13, "#6F8F7A"),
            ("Judea", 31.58, 35.00, 13, "#6F8F7A"),
            ("Néguev", 30.98, 34.92, 12, "#7C8C75"),
            ("Fenicia", 33.33, 35.10, 11, "#7C8C75"),
            ("Siria", 33.42, 36.10, 12, "#7C8C75"),
            ("Desierto de Judea", 31.62, 35.36, 10, "#7C8C75"),
            ("Río Jordán", 32.15, 35.66, 10, "#5F87A8"),
            ("Mar de Galilea", 32.66, 35.68, 10, "#5F87A8"),
            ("Mar Muerto", 31.28, 35.62, 10, "#5F87A8"),
        )
        for texto, lat, lon, tamano, color in etiquetas:
            x, y = punto(lat, lon)
            self._lienzo.create_text(
                x,
                y,
                text=texto,
                fill=color,
                font=("Georgia", tamano, "italic"),
                tags=("mapa", "fondo"),
            )

    def _dibujar_grilla(self, punto: Any) -> None:
        """Dibuja una grilla de referencia con latitudes y longitudes."""
        transformacion = self._transformacion
        limites = transformacion.limites
        for longitud in (
            34.0,
            34.5,
            35.0,
            35.5,
            36.0,
            36.5,
        ):
            x, y0 = punto(limites.lat_max, longitud)
            _, y1 = punto(limites.lat_min, longitud)
            self._lienzo.create_line(
                x,
                y0,
                x,
                y1,
                fill=COLOR_GRILLA,
                dash=(2, 6),
                tags=("mapa", "fondo"),
            )
            etiqueta_lon = self._lienzo.create_text(
                x,
                min(transformacion.alto - 4, y1 + 10),
                text=f"{longitud:.1f}°E",
                fill="#6B8299",
                font=("Segoe UI", 8),
                tags=("mapa", "fondo"),
            )
            self._etiquetas_grilla_lon.append((etiqueta_lon, longitud))
        for latitud in (
            31.0,
            31.5,
            32.0,
            32.5,
            33.0,
            33.5,
        ):
            x0, y = punto(latitud, limites.lon_min)
            x1, _ = punto(latitud, limites.lon_max)
            self._lienzo.create_line(
                x0,
                y,
                x1,
                y,
                fill=COLOR_GRILLA,
                dash=(2, 6),
                tags=("mapa", "fondo"),
            )
            etiqueta_lat = self._lienzo.create_text(
                6,
                y,
                text=f"{latitud:.1f}°N",
                anchor="w",
                fill="#6B8299",
                font=("Segoe UI", 8),
                tags=("mapa", "fondo"),
            )
            self._etiquetas_grilla_lat.append((etiqueta_lat, latitud))

    def _dibujar_rotulos_fijos(self) -> None:
        """Añade el título, la rosa de los vientos y la nota del fondo."""
        transformacion = self._transformacion
        self._lienzo.create_text(
            18,
            16,
            text="Israel y la región",
            anchor="nw",
            fill=TEMA.dorado,
            font=("Georgia", 16, "bold"),
            tags=("mapa", "fondo"),
        )

        centro_x = transformacion.ancho - 42
        centro_y = 46
        self._lienzo.create_oval(
            centro_x - 18,
            centro_y - 18,
            centro_x + 18,
            centro_y + 18,
            outline=TEMA.borde,
            width=1,
            tags=("mapa", "fondo"),
        )
        self._lienzo.create_line(
            centro_x,
            centro_y + 12,
            centro_x,
            centro_y - 12,
            fill=TEMA.dorado,
            width=2,
            arrow="last",
            tags=("mapa", "fondo"),
        )
        self._lienzo.create_text(
            centro_x,
            centro_y - 27,
            text="N",
            fill=TEMA.dorado_claro,
            font=("Segoe UI", 9, "bold"),
            tags=("mapa", "fondo"),
        )

        nota = (
            "Fondo: assets/mapa_base.png"
            if self._fondo_original is not None
            else "Fondo generado · coloca assets/mapa_base.png para usar un mapa propio"
        )
        self._lienzo.create_text(
            18,
            transformacion.alto - 14,
            text=nota,
            anchor="sw",
            fill="#7C93A8",
            font=("Segoe UI", 9),
            tags=("mapa", "fondo"),
        )

    # ------------------------------------------------------------------
    # Rutas y marcadores
    # ------------------------------------------------------------------

    @property
    def _etapa_actual(self) -> Etapa:
        """Etapa seleccionada en la línea de tiempo."""
        return self._datos.etapas[self._indice_etapa]

    @_medir("_dibujar_rutas")
    def _dibujar_rutas(self) -> None:
        """Dibuja el recorrido de la etapa reutilizando los elementos."""
        self._actualizar_ruta()

    def _actualizar_ruta(self) -> None:
        """Actualiza solo la ruta de la etapa actual."""
        if self._datos is None:
            return
        etapa = self._etapa_actual
        ruta = seleccionar_ruta_por_etapa(etapa, self._datos.lugares)
        if len(ruta) < 2:
            if self._items_ruta is not None:
                for item in self._items_ruta:
                    self._lienzo.delete(item)
                self._items_ruta = None
            return
        plano = self._aplanar(
            [
                self._transformacion.proyectar(lugar.latitud, lugar.longitud)
                for lugar in ruta
            ]
        )
        if self._items_ruta is None:
            sombra = self._lienzo.create_line(
                *plano,
                fill="#07121F",
                width=5,
                smooth=True,
                tags=("mapa", "ruta_fondo", "movible"),
            )
            linea = self._lienzo.create_line(
                *plano,
                fill=etapa.color,
                width=2,
                dash=(7, 5),
                smooth=True,
                tags=("mapa", "ruta_fondo", "movible"),
            )
            self._items_ruta = (sombra, linea)
            if self._lienzo.find_withtag("marcador"):
                self._lienzo.tag_lower("ruta_fondo", "marcador")
            return
        sombra, linea = self._items_ruta
        self._lienzo.coords(sombra, *plano)
        self._lienzo.coords(linea, *plano)
        self._lienzo.itemconfigure(linea, fill=etapa.color)

    @_medir("_dibujar_marcadores")
    def _dibujar_marcadores(self) -> None:
        """Dibuja o actualiza los marcadores de todos los lugares."""
        self._actualizar_marcadores()

    def _estilo_lugar(
        self, lugar: Lugar
    ) -> tuple[int, str, str, int, str, tuple[Any, ...]]:
        """Calcula el aspecto que debe tener un marcador en la etapa actual."""
        etapa = self._etapa_actual
        es_etapa = lugar.id in etapa.lugares
        es_seleccionado = lugar.id == self._lugar_seleccionado
        radio = RADIO_ETAPA if es_etapa else RADIO_OTRO
        relleno = etapa.color if es_etapa else COLOR_MARCADOR
        borde = (
            TEMA.dorado_claro
            if es_seleccionado
            else (TEMA.texto if es_etapa else TEMA.borde)
        )
        grosor = 2 if es_seleccionado else 1
        color_texto = (
            TEMA.texto if es_etapa or es_seleccionado else COLOR_ETIQUETA
        )
        fuente = (
            TEMA.fuente_cuerpo,
            9,
            "bold" if es_etapa or es_seleccionado else "normal",
        )
        return radio, relleno, borde, grosor, color_texto, fuente

    def _coordenadas_lugar(
        self, lugar: Lugar, indice: int, radio: int
    ) -> tuple[tuple[float, float, float, float], tuple[float, float, str]]:
        """Calcula el óvalo y la etiqueta de un marcador."""
        x, y = self._transformacion.proyectar(lugar.latitud, lugar.longitud)
        if x > self._transformacion.ancho - 150:
            texto_x, ancla = x - 10, "e"
        else:
            texto_x, ancla = x + 10, "w"
        texto_y = y - 9 if indice % 2 == 0 else y + 9
        return (
            (x - radio, y - radio, x + radio, y + radio),
            (texto_x, texto_y, ancla),
        )

    def _asegurar_marcadores(self) -> None:
        """Crea los marcadores que falten y elimina los que sobran."""
        if self._datos is None:
            return
        actuales = set(self._datos.lugares)
        for lugar_id in set(self._items_lugar) - actuales:
            oval, texto = self._items_lugar.pop(lugar_id)
            self._lienzo.delete(oval)
            self._lienzo.delete(texto)
            self._coords_lugar.pop(lugar_id, None)
            self._estilos_lugar.pop(lugar_id, None)
        for indice, lugar in enumerate(self._datos.lugares.values()):
            if lugar.id in self._items_lugar:
                continue
            radio, relleno, borde, grosor, color_texto, fuente = (
                self._estilo_lugar(lugar)
            )
            bbox, texto_coords = self._coordenadas_lugar(lugar, indice, radio)
            oval = self._lienzo.create_oval(
                *bbox,
                fill=relleno,
                outline=borde,
                width=grosor,
                tags=("mapa", "marcador", f"lugar:{lugar.id}", "movible"),
            )
            texto = self._lienzo.create_text(
                texto_coords[0],
                texto_coords[1],
                text=lugar.nombre,
                anchor=texto_coords[2],
                fill=color_texto,
                font=fuente,
                tags=("mapa", "marcador", f"lugar:{lugar.id}", "movible"),
            )
            self._items_lugar[lugar.id] = (oval, texto)
            self._coords_lugar[lugar.id] = (bbox, texto_coords)
            self._estilos_lugar[lugar.id] = (
                relleno,
                borde,
                grosor,
                color_texto,
                fuente,
                lugar.nombre,
            )

            etiqueta = f"lugar:{lugar.id}"
            self._lienzo.tag_bind(
                etiqueta,
                "<Enter>",
                lambda _evento, lid=lugar.id: self._al_entrar(lid),
            )
            self._lienzo.tag_bind(
                etiqueta,
                "<Leave>",
                lambda _evento, lid=lugar.id: self._al_salir(lid),
            )
            self._lienzo.tag_bind(
                etiqueta,
                "<Button-1>",
                lambda _evento, lid=lugar.id: self._seleccionar_lugar(lid),
            )

    def _actualizar_marcadores(self, ids: set[str] | None = None) -> None:
        """Actualiza solo los marcadores indicados, o todos si no se indica."""
        if self._datos is None:
            return
        self._asegurar_marcadores()
        seleccionados = set(self._datos.lugares) if ids is None else ids
        for indice, lugar in enumerate(self._datos.lugares.values()):
            if lugar.id not in seleccionados:
                continue
            items = self._items_lugar.get(lugar.id)
            if items is None:
                continue
            radio, relleno, borde, grosor, color_texto, fuente = (
                self._estilo_lugar(lugar)
            )
            bbox, texto_coords = self._coordenadas_lugar(lugar, indice, radio)
            oval, texto = items
            coords_previas = self._coords_lugar.get(lugar.id)
            if coords_previas != (bbox, texto_coords):
                self._lienzo.coords(oval, *bbox)
                self._lienzo.coords(texto, texto_coords[0], texto_coords[1])
                if (
                    coords_previas is None
                    or coords_previas[1][2] != texto_coords[2]
                ):
                    self._lienzo.itemconfigure(texto, anchor=texto_coords[2])
                self._coords_lugar[lugar.id] = (bbox, texto_coords)
            estilo = (
                relleno,
                borde,
                grosor,
                color_texto,
                fuente,
                lugar.nombre,
            )
            if self._estilos_lugar.get(lugar.id) != estilo:
                self._lienzo.itemconfigure(
                    oval, fill=relleno, outline=borde, width=grosor
                )
                self._lienzo.itemconfigure(
                    texto, text=lugar.nombre, fill=color_texto, font=fuente
                )
                self._estilos_lugar[lugar.id] = estilo
        self._actualizar_seleccion()

    def _actualizar_seleccion(self) -> None:
        """Mueve o muestra el anillo del lugar seleccionado."""
        if self._datos is None:
            return
        if self._item_seleccion is None:
            self._item_seleccion = self._lienzo.create_oval(
                0,
                0,
                0,
                0,
                outline=TEMA.dorado,
                width=2,
                tags=("mapa", "seleccion", "movible"),
                state="hidden",
            )
        lugar_id = self._lugar_seleccionado
        items = self._items_lugar.get(lugar_id or "")
        coords = self._coords_lugar.get(lugar_id or "")
        if items is None or coords is None:
            self._lienzo.itemconfigure(self._item_seleccion, state="hidden")
            return
        x1, y1, x2, y2 = coords[0]
        centro_x = (x1 + x2) / 2
        centro_y = (y1 + y2) / 2
        self._lienzo.coords(
            self._item_seleccion,
            centro_x - 13,
            centro_y - 13,
            centro_x + 13,
            centro_y + 13,
        )
        self._lienzo.itemconfigure(self._item_seleccion, state="normal")
        self._lienzo.tag_raise("seleccion")

    def _resaltar_marcador(self, lugar_id: str) -> None:
        """Resalta un marcador cambiando solo su aspecto, sin recrearlo."""
        items = self._items_lugar.get(lugar_id)
        if items is None:
            return
        oval, texto = items
        self._lienzo.itemconfigure(
            oval,
            fill=TEMA.dorado_claro,
            outline=TEMA.dorado_claro,
            width=2,
        )
        self._lienzo.itemconfigure(
            texto,
            fill=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 9, "bold"),
        )
        # Fuerza a recalcular el estilo si luego cambia la etapa o la selección.
        self._estilos_lugar[lugar_id] = None

    def _restaurar_marcador(self, lugar_id: str) -> None:
        """Devuelve un marcador a su estilo normal con ``itemconfigure``."""
        if self._datos is None:
            return
        lugar = self._datos.lugares.get(lugar_id)
        items = self._items_lugar.get(lugar_id)
        if lugar is None or items is None:
            return
        radio, relleno, borde, grosor, color_texto, fuente = (
            self._estilo_lugar(lugar)
        )
        oval, texto = items
        self._lienzo.itemconfigure(
            oval, fill=relleno, outline=borde, width=grosor
        )
        self._lienzo.itemconfigure(texto, fill=color_texto, font=fuente)
        self._estilos_lugar[lugar_id] = (
            relleno,
            borde,
            grosor,
            color_texto,
            fuente,
            lugar.nombre,
        )

    def _limpiar_hover(self) -> str | None:
        """Quita el resaltado del cursor y devuelve el lugar afectado."""
        anterior = self._hover_id
        self._hover_id = None
        if anterior is not None:
            self._restaurar_marcador(anterior)
        return anterior

    @_medir("_al_entrar", umbral_ms=UMBRAL_RATON_MS)
    def _al_entrar(self, lugar_id: str) -> None:
        """Resalta un marcador cuando el cursor pasa por encima."""
        # Ignora los eventos repetidos mientras el cursor siga en el mismo
        # marcador (el óvalo y la etiqueta comparten el mismo ``tag``).
        if self._datos is None or lugar_id == self._hover_id:
            return
        if self._hover_id is not None:
            self._restaurar_marcador(self._hover_id)
        self._hover_id = lugar_id
        lugar = self._datos.lugares.get(lugar_id)
        if lugar is None or self._items_lugar.get(lugar_id) is None:
            return
        try:
            self._resaltar_marcador(lugar_id)
            self._lienzo.configure(cursor="hand2")
            self._estado.configure(
                text=f"{lugar.nombre} · {lugar.pasaje}"
            )
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    @_medir("_al_salir", umbral_ms=UMBRAL_RATON_MS)
    def _al_salir(self, lugar_id: str) -> None:
        """Restaura el marcador al quitar el cursor."""
        if self._datos is None or not lugar_id:
            return
        if lugar_id != self._hover_id:
            return
        self._hover_id = None
        try:
            self._restaurar_marcador(lugar_id)
            self._lienzo.configure(cursor="fleur" if self._arrastrando else "")
            self._estado.configure(
                text="Rueda del ratón: zoom · Arrastrar: mover · Clic: detalle"
            )
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    @_medir("_seleccionar_lugar", umbral_ms=UMBRAL_RATON_MS)
    def _seleccionar_lugar(self, lugar_id: str) -> None:
        """Muestra la descripción y el pasaje del lugar elegido."""
        if self._datos is None or lugar_id not in self._datos.lugares:
            return
        # Cancelar primero la animación evita que un paso de animación se
        # ejecute mientras Tk recalcula el panel de detalle.
        reanudar = self._pausar_animacion()
        anterior = self._lugar_seleccionado
        self._lugar_seleccionado = lugar_id
        # El detalle y los marcadores se actualizan en la misma pasada, sin
        # llamar a un redibujo completo del lienzo.
        self._actualizar_detalle()
        hover = self._limpiar_hover()
        afectados = {
            afectado
            for afectado in (anterior, lugar_id, hover)
            if afectado is not None
        }
        self._actualizar_marcadores(afectados)
        lugar = self._datos.lugares[lugar_id]
        self._estado.configure(text=f"Seleccionado: {lugar.nombre}")
        if reanudar:
            # La animación se reanuda en el siguiente ciclo de eventos, ya
            # terminada la actualización del panel.
            self._id_reanudacion = self.after(0, self._reanudar_animacion)

    # ------------------------------------------------------------------
    # Etapas, animación y reproducción
    # ------------------------------------------------------------------

    @_medir("_actualizar_etapa")
    def _actualizar_etapa(self, indice: int, *, animar: bool = True) -> None:
        """Cambia la etapa visible y actualiza el panel y la línea de tiempo."""
        if self._datos is None:
            return
        self._cancelar_fin_etapa()
        etapa, afectados = self._preparar_etapa(indice)

        self._actualizar_detalle()
        self._reconstruir_lugares_etapa()
        self._detener_animacion()
        hover = self._limpiar_hover()
        if hover is not None:
            afectados.add(hover)
        self._dibujar_fondo()
        self._actualizar_ruta()
        self._actualizar_marcadores(afectados)
        if animar:
            self._animar_ruta(etapa)

    def _preparar_etapa(self, indice: int) -> tuple[Etapa, set[str]]:
        """Fija la etapa y actualiza solo la línea de tiempo y la selección.

        Returns:
            La etapa activa y el conjunto de marcadores cuyo estilo cambia.
        """
        assert self._datos is not None
        total = len(self._datos.etapas)
        indice = max(0, min(total - 1, int(indice)))
        etapa_anterior = self._etapa_actual
        seleccion_anterior = self._lugar_seleccionado
        self._indice_etapa = indice
        etapa = self._etapa_actual

        self._actualizando_slider = True
        try:
            self._slider.set(indice)
        finally:
            self._actualizando_slider = False

        self._contador.configure(text=f"{indice + 1} / {total}")
        self._etiqueta_etapa.configure(
            text=f"Etapa {indice + 1} de {total} · {etapa.nombre}"
        )
        self._nombre_etapa.configure(text=etapa.nombre)
        self._pasaje_etapa.configure(text=etapa.pasaje)
        self._descripcion_etapa.configure(text=etapa.descripcion)

        if etapa.lugares:
            self._lugar_seleccionado = etapa.lugares[0]
        elif self._lugar_seleccionado not in self._datos.lugares:
            self._lugar_seleccionado = None

        # Solo cambian los marcadores de la etapa anterior y de la nueva.
        afectados = set(etapa_anterior.lugares) | set(etapa.lugares)
        for lugar_id in (seleccion_anterior, self._lugar_seleccionado):
            if lugar_id is not None:
                afectados.add(lugar_id)
        return etapa, afectados

    @_medir("_cambiar_etapa_reproduccion")
    def _cambiar_etapa_reproduccion(self, indice: int) -> None:
        """Cambia de etapa durante la reproducción sin redibujar el fondo.

        Solo actualiza la línea de tiempo, la ruta y los marcadores afectados
        mediante ``coords``/``itemconfigure``. El panel de detalle y la lista
        de lugares se actualizan al terminar la animación de la etapa.
        """
        if self._datos is None:
            return
        self._cancelar_fin_etapa()
        etapa, afectados = self._preparar_etapa(indice)

        self._detener_animacion()
        hover = self._limpiar_hover()
        if hover is not None:
            afectados.add(hover)
        # El fondo no depende de la etapa: se reutiliza el ya generado.
        self._actualizar_ruta()
        self._actualizar_marcadores(afectados)
        self._animar_ruta(etapa)
        if self._animacion is None:
            # Etapas sin recorrido: no habrá fin de animación que esperar.
            self._programar_fin_etapa()

    @_medir("_reconstruir_lugares_etapa")
    def _reconstruir_lugares_etapa(self) -> None:
        """Actualiza los botones de la etapa reutilizando la reserva."""
        if self._datos is None:
            return
        etapa = self._etapa_actual
        lugares = seleccionar_lugares_por_etapa(etapa, self._datos.lugares)
        self._asegurar_botones_lugar(len(lugares))
        for indice, boton in enumerate(self._botones_lugar):
            if indice >= len(lugares):
                self._ids_botones_lugar[indice] = None
                boton.grid_remove()
                continue
            lugar = lugares[indice]
            self._ids_botones_lugar[indice] = lugar.id
            texto = f"●  {lugar.nombre}"
            if self._textos_botones_lugar[indice] != texto:
                boton.configure(text=texto)
                self._textos_botones_lugar[indice] = texto
            boton.grid(row=indice, column=0, sticky="ew", pady=1)

    def _asegurar_botones_lugar(self, cantidad: int) -> None:
        """Amplía la reserva de botones si una etapa tiene más lugares."""
        while len(self._botones_lugar) < cantidad:
            self._crear_boton_lugar(len(self._botones_lugar))

    @_medir("_actualizar_detalle")
    def _actualizar_detalle(self) -> None:
        """Actualiza la ficha del lugar seleccionado."""
        lugar = (
            self._datos.lugares.get(self._lugar_seleccionado or "")
            if self._datos is not None
            else None
        )
        if lugar is None:
            valores = (
                "Sin selección",
                "",
                "",
                "Haz clic en un marcador del mapa para ver su descripción.",
                "",
            )
        else:
            valores = (
                lugar.nombre,
                f"📖 {lugar.pasaje}",
                lugar.region or "Región no indicada",
                lugar.descripcion,
                f"{lugar.latitud:.4f}° N · {lugar.longitud:.4f}° E",
            )
        if self._detalle_cache == valores:
            return
        self._detalle_cache = valores
        self._nombre_lugar.configure(text=valores[0])
        self._pasaje_lugar.configure(text=valores[1])
        self._region_lugar.configure(text=valores[2])
        self._descripcion_lugar.configure(text=valores[3])
        self._coordenadas.configure(text=valores[4])

    def _animar_ruta(self, etapa: Etapa) -> None:
        """Anima el recorrido de la etapa segmento a segmento."""
        if self._datos is None:
            return
        self._detener_animacion()
        self._lienzo.delete("ruta_animada")
        ruta = seleccionar_ruta_por_etapa(etapa, self._datos.lugares)
        if len(ruta) < 2:
            return
        puntos = [
            self._transformacion.proyectar(lugar.latitud, lugar.longitud)
            for lugar in ruta
        ]
        self._animacion = {
            "puntos": puntos,
            "indice": 1,
            "color": etapa.color,
        }
        self._id_animacion = self.after(
            INTERVALO_ANIMACION_MS, self._paso_animacion
        )

    @_medir("_paso_animacion")
    def _paso_animacion(self) -> None:
        """Dibuja el siguiente segmento de la ruta animada."""
        self._id_animacion = None
        if self._cerrada or self._animacion is None:
            return
        datos = self._animacion
        puntos = datos["puntos"]
        indice = int(datos["indice"])
        if indice >= len(puntos):
            self._animacion = None
            self._lienzo.delete("ruta_cabeza")
            if self._reproduciendo:
                # El panel de detalle se actualiza al final de la etapa.
                self._programar_fin_etapa()
            return

        inicio = puntos[indice - 1]
        fin = puntos[indice]
        self._lienzo.create_line(
            *inicio,
            *fin,
            fill=datos["color"],
            width=4,
            capstyle="round",
            tags=("mapa", "ruta_animada", "movible"),
        )
        self._lienzo.delete("ruta_cabeza")
        self._lienzo.create_oval(
            fin[0] - 5,
            fin[1] - 5,
            fin[0] + 5,
            fin[1] + 5,
            fill=TEMA.dorado_claro,
            outline=TEMA.fondo,
            width=1,
            tags=("mapa", "ruta_cabeza", "movible"),
        )
        datos["indice"] = indice + 1
        self._id_animacion = self.after(
            INTERVALO_ANIMACION_MS, self._paso_animacion
        )

    def _pausar_animacion(self) -> bool:
        """Cancela el ``after`` pendiente sin perder el progreso animado.

        Returns:
            ``True`` si había una animación activa que puede reanudarse.
        """
        if self._id_reanudacion is not None:
            try:
                self.after_cancel(self._id_reanudacion)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_reanudacion = None
        if self._id_animacion is None:
            return False
        try:
            self.after_cancel(self._id_animacion)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        self._id_animacion = None
        return self._animacion is not None

    def _reanudar_animacion(self) -> None:
        """Reactiva la animación pausada en el siguiente ciclo de eventos."""
        self._id_reanudacion = None
        if (
            self._cerrada
            or self._animacion is None
            or self._id_animacion is not None
        ):
            return
        self._id_animacion = self.after(
            INTERVALO_ANIMACION_MS, self._paso_animacion
        )

    def _detener_animacion(self) -> None:
        """Cancela la animación pendiente y borra la cabeza móvil."""
        if self._id_reanudacion is not None:
            try:
                self.after_cancel(self._id_reanudacion)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_reanudacion = None
        if self._id_animacion is not None:
            try:
                self.after_cancel(self._id_animacion)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_animacion = None
        self._animacion = None
        try:
            self._lienzo.delete("ruta_cabeza")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _cancelar_fin_etapa(self) -> None:
        """Cancela la actualización diferida del panel de una etapa."""
        if self._id_fin_etapa is None:
            return
        try:
            self.after_cancel(self._id_fin_etapa)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        self._id_fin_etapa = None

    def _programar_fin_etapa(self) -> None:
        """Actualiza el panel al terminar la animación, fuera del paso."""
        self._cancelar_fin_etapa()
        self._id_fin_etapa = self.after(
            0, self._finalizar_etapa_reproduccion
        )

    def _finalizar_etapa_reproduccion(self) -> None:
        """Actualiza detalle y botones al cerrar la etapa reproducida."""
        self._id_fin_etapa = None
        if self._cerrada or self._datos is None:
            return
        try:
            self._actualizar_detalle()
            self._reconstruir_lugares_etapa()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _ir_a_etapa(self, indice: int) -> None:
        """Salta a otra etapa y detiene la reproducción automática."""
        self._detener_reproduccion()
        self._actualizar_etapa(indice)

    def _al_mover_slider(self, valor: float) -> None:
        """Responde al movimiento manual de la línea de tiempo."""
        if self._actualizando_slider:
            return
        indice = int(round(float(valor)))
        if indice == self._indice_etapa:
            return
        self._detener_reproduccion()
        self._actualizar_etapa(indice)

    @_medir("_alternar_reproduccion")
    def _alternar_reproduccion(self) -> None:
        """Inicia o pausa el recorrido cronológico de todas las etapas."""
        if self._datos is None:
            return
        if self._reproduciendo:
            self._detener_reproduccion()
        else:
            self._iniciar_reproduccion()

    @_medir("_iniciar_reproduccion")
    def _iniciar_reproduccion(self) -> None:
        """Comienza la reproducción desde la etapa actual."""
        if self._datos is None:
            return
        self._reproduciendo = True
        self._boton_reproducir.configure(text="⏸  Pausar")
        if self._indice_etapa >= len(self._datos.etapas) - 1:
            self._actualizar_etapa(0)
        else:
            self._animar_ruta(self._etapa_actual)
        self._id_reproduccion = self.after(
            INTERVALO_REPRODUCCION_MS, self._avanzar_reproduccion
        )

    @_medir("_avanzar_reproduccion")
    def _avanzar_reproduccion(self) -> None:
        """Avanza a la siguiente etapa mientras la reproducción está activa."""
        self._id_reproduccion = None
        if self._cerrada or not self._reproduciendo or self._datos is None:
            return
        if self._indice_etapa >= len(self._datos.etapas) - 1:
            self._detener_reproduccion()
            return
        # Paso ligero: sin fondo ni reconstrucción completa por etapa.
        self._cambiar_etapa_reproduccion(self._indice_etapa + 1)
        self._id_reproduccion = self.after(
            INTERVALO_REPRODUCCION_MS, self._avanzar_reproduccion
        )

    def _detener_reproduccion(self) -> None:
        """Detiene la reproducción automática y restaura el botón."""
        self._reproduciendo = False
        if self._id_reproduccion is not None:
            try:
                self.after_cancel(self._id_reproduccion)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_reproduccion = None
        if self._id_fin_etapa is not None and not self._cerrada:
            # Al pausar se muestra el detalle de la etapa que estaba sonando.
            self._cancelar_fin_etapa()
            self._finalizar_etapa_reproduccion()
        else:
            self._cancelar_fin_etapa()
        try:
            self._boton_reproducir.configure(text="▶  Reproducir")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    # ------------------------------------------------------------------
    # Zoom, arrastre y redibujo
    # ------------------------------------------------------------------

    def _al_redimensionar(self, evento: tk.Event[Any]) -> None:
        """Adapta la proyección al tamaño actual del lienzo."""
        ancho = int(evento.width)
        alto = int(evento.height)
        if ancho < 10 or alto < 10:
            return
        if (
            abs(ancho - self._transformacion.ancho) < 2
            and abs(alto - self._transformacion.alto) < 2
        ):
            return
        self._transformacion.redimensionar(ancho, alto)
        self._solicitar_redibujo()

    @_medir("_al_rueda", umbral_ms=UMBRAL_RATON_MS)
    def _al_rueda(self, evento: tk.Event[Any]) -> str:
        """Acerca o aleja el mapa con la rueda del ratón."""
        delta = int(getattr(evento, "delta", 0))
        if delta == 0:
            return "break"
        factor = FACTOR_RUEDA if delta > 0 else 1 / FACTOR_RUEDA
        self._zoom_en(evento.x, evento.y, factor)
        return "break"

    @_medir("_al_rueda_linux", umbral_ms=UMBRAL_RATON_MS)
    def _al_rueda_linux(self, evento: tk.Event[Any]) -> str:
        """Gestiona los botones 4 y 5 de la rueda en Linux."""
        factor = FACTOR_RUEDA if evento.num == 4 else 1 / FACTOR_RUEDA
        self._zoom_en(evento.x, evento.y, factor)
        return "break"

    def _zoom_en(self, x: int, y: int, factor: float) -> None:
        """Aplica el zoom manteniendo el punto del cursor."""
        self._transformacion.zoom(x, y, factor)
        self._solicitar_redibujo()
        self._estado.configure(
            text=f"Zoom {self._transformacion.escala * 100:.0f} %"
        )

    @_medir("_iniciar_arrastre", umbral_ms=UMBRAL_RATON_MS)
    def _iniciar_arrastre(self, evento: tk.Event[Any]) -> None:
        """Registra el inicio de un arrastre del mapa."""
        # Si hay un redibujo pendiente, se vuelca antes de mover los elementos.
        if self._id_redibujo is not None:
            try:
                self.after_cancel(self._id_redibujo)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_redibujo = None
            self._redibujar()
        self._arrastrando = True
        self._ultimo_punto = (evento.x, evento.y)
        self._movido = False
        self._lienzo.configure(cursor="fleur")

    @_medir("_mover_arrastre", umbral_ms=UMBRAL_RATON_MS)
    def _mover_arrastre(self, evento: tk.Event[Any]) -> None:
        """Desplaza los elementos del mapa sin recalcularlos en cada evento."""
        if not self._arrastrando:
            return
        dx = evento.x - self._ultimo_punto[0]
        dy = evento.y - self._ultimo_punto[1]
        if dx == 0 and dy == 0:
            return
        self._ultimo_punto = (evento.x, evento.y)
        anterior_x = self._transformacion.desplazamiento_x
        anterior_y = self._transformacion.desplazamiento_y
        self._transformacion.arrastrar(dx, dy)
        real_x = self._transformacion.desplazamiento_x - anterior_x
        real_y = self._transformacion.desplazamiento_y - anterior_y
        if real_x == 0 and real_y == 0:
            return
        if abs(dx) + abs(dy) > 1:
            self._movido = True
        try:
            self._lienzo.move("movible", real_x, real_y)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        else:
            self._desplazamiento_dibujado = (
                self._transformacion.desplazamiento_x,
                self._transformacion.desplazamiento_y,
            )
            self._grilla_desplazada = True

    @_medir("_terminar_arrastre", umbral_ms=UMBRAL_RATON_MS)
    def _terminar_arrastre(self, _evento: tk.Event[Any]) -> None:
        """Finaliza el arrastre, redibuja una vez y restaura el cursor."""
        self._arrastrando = False
        try:
            self._lienzo.configure(cursor="")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        if self._movido:
            self._movido = False
            self._redibujar()
            try:
                self._estado.configure(
                    text="Rueda del ratón: zoom · Arrastrar: mover · Clic: detalle"
                )
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass

    def _restablecer_vista(self) -> None:
        """Vuelve al encuadre completo del mapa."""
        self._transformacion.restablecer()
        self._solicitar_redibujo()
        self._estado.configure(text="Vista restablecida")

    def _solicitar_redibujo(self) -> None:
        """Agrupa varias peticiones de redibujo en un solo ciclo de Tk."""
        if self._id_redibujo is not None or self._cerrada:
            return
        self._id_redibujo = self.after(
            INTERVALO_REDIBUJO_MS, self._redibujar
        )

    @_medir("_redibujar")
    def _redibujar(self) -> None:
        """Actualiza el fondo, la ruta y los marcadores sin recrearlos."""
        self._id_redibujo = None
        if self._cerrada:
            return
        self._detener_animacion()
        self._limpiar_hover()
        self._dibujar_fondo()
        self._dibujar_rutas()
        self._dibujar_marcadores()

    def _aplanar(
        self, puntos: list[tuple[float, float]] | tuple[tuple[float, float], ...]
    ) -> list[float]:
        """Convierte una lista de puntos en la secuencia que espera Tk."""
        plano: list[float] = []
        for x, y in puntos:
            plano.extend((x, y))
        return plano

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------

    def _cerrar(self) -> None:
        """Cierra la vista desde el botón de la ventana o Escape."""
        self.cerrar()


__all__ = ["VistaMapa"]
