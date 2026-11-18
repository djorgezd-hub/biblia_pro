"""Ventana principal de BibliaPro."""

from __future__ import annotations

import logging
import queue
import sqlite3
import tkinter as tk
import tkinter.font as tkfont
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

import customtkinter as ctk

from config import (
    COLORES_MARCADOR,
    NOMBRE_APP,
    TAMANO_MINIMO_VENTANA,
    TAMANO_VENTANA,
    VERSION_APP,
)
from core import navegacion
from core.database import Database, ErrorBaseDatos
from core.preferencias import ErrorPreferencias, Preferencias
from core.versiculo_diario import (
    ErrorVersiculoDiario,
    ServicioVersiculoDiario,
    VersiculoDiario,
)
from escenas3d.lanzador import lanzar_en_proceso
from mapas.geografia import ErrorMapas
from mascota.personaje import Mascota
from ui.componentes import BotonSecundario
from ui.errores import envolver_callback, instalar_manejador_global
from ui.configuracion import VentanaConfiguracion
from ui.panel_asistente import PanelAsistente
from ui.panel_busqueda import PanelBusqueda
from ui.panel_estudio import PanelEstudio
from ui.tarjeta_diaria import TarjetaDiaria
from ui.tema import TEMA, aplicar_tema
from ui.vista_mapa import VistaMapa

logger = logging.getLogger(__name__)

INTERVALO_COLA_MS: Final[int] = 40
PASO_LETRA: Final[int] = 2
UNIDADES_RUEDA: Final[int] = 3


@dataclass(frozen=True, slots=True)
class _ResultadoCarga:
    """Resultado de una consulta de capítulo ejecutada en segundo plano."""

    generacion: int
    filas: tuple[sqlite3.Row, ...] | None
    marcadores: dict[int, str]
    error: str | None


class VentanaPrincipal(ctk.CTk):
    """Ventana principal con barra lateral, lector y controles de navegación."""

    def __init__(
        self,
        base_datos: Database,
        libro_inicial: int | None = None,
        capitulo_inicial: int | None = None,
        *,
        servicio_diario: ServicioVersiculoDiario | None = None,
        preferencias: Preferencias | None = None,
    ) -> None:
        """Construye la ventana y carga el capítulo inicial.

        Args:
            base_datos: Conexión principal usada para libros e historial.
            libro_inicial: Libro que se mostrará al abrir. Por defecto, el
                primer libro disponible.
            capitulo_inicial: Capítulo inicial. Por defecto, el primero.
            servicio_diario: Servicio del versículo diario. Si se omite, la
                tarjeta y el botón correspondiente quedan desactivados.
            preferencias: Preferencias de usuario. Si se omite, no se abre la
                tarjeta automáticamente al iniciar.
        """
        aplicar_tema()
        super().__init__()

        self._base_datos = base_datos
        self._ruta_bd = base_datos.ruta
        self._libros = base_datos.obtener_libros()
        if not self._libros:
            raise ErrorBaseDatos("La base de datos no contiene libros")

        self._libros_por_id = {
            int(fila["id"]): fila for fila in self._libros
        }
        referencia = self._referencia_inicial(libro_inicial, capitulo_inicial)
        self._libro_actual: int = referencia.libro_id
        self._capitulo_actual: int = referencia.capitulo

        self._servicio_diario = servicio_diario
        self._preferencias = preferencias
        self._tarjeta_diaria: TarjetaDiaria | None = None
        self._ventana_configuracion: VentanaConfiguracion | None = None
        self._panel_busqueda: PanelBusqueda | None = None
        self._panel_estudio: PanelEstudio | None = None
        self._panel_asistente: PanelAsistente | None = None
        self._vista_mapa: VistaMapa | None = None
        self._mascota: Mascota | None = None
        self._versiculo_seleccionado: sqlite3.Row | None = None
        self._versiculo_pendiente: int | None = None
        self._id_aviso: str | None = None

        self._versiculos_actuales: list[sqlite3.Row] = []
        self._tamano_letra: int = TEMA.tamano_lectura_inicial
        self._generacion: int = 0
        self._cola_resultados: queue.Queue[_ResultadoCarga] = queue.Queue()
        self._ejecutor: ThreadPoolExecutor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="biblia-capitulo"
        )
        self._futuro_actual: Future[None] | None = None
        self._id_sondeo: str | None = None
        self._botones_libros: dict[int, ctk.CTkButton] = {}
        self._libro_resaltado: int | None = None
        self._libro_selector: int | None = None

        self._configurar_ventana()
        self._construir_interfaz()
        instalar_manejador_global(self)
        self._actualizar_controles()
        self._cargar_capitulo_actual()
        self._id_sondeo = self.after(INTERVALO_COLA_MS, self._procesar_resultados)

        if self._preferencias is None or self._preferencias.mostrar_mascota:
            self._crear_mascota().mostrar()
            self.after(900, self._saludar_mascota)

        if (
            self._servicio_diario is not None
            and self._preferencias is not None
            and self._preferencias.mostrar_tarjeta_diaria
        ):
            self.after(400, self._mostrar_tarjeta_diaria)

    # ------------------------------------------------------------------
    # Construcción de la interfaz
    # ------------------------------------------------------------------

    def _referencia_inicial(
        self, libro_inicial: int | None, capitulo_inicial: int | None
    ) -> navegacion.Referencia:
        """Valida la referencia inicial y aplica valores por defecto."""
        if libro_inicial is None or libro_inicial not in self._libros_por_id:
            libro_inicial = int(self._libros[0]["id"])
        capitulo = capitulo_inicial if capitulo_inicial is not None else 1
        return navegacion.limitar_referencia(libro_inicial, capitulo)

    def _configurar_ventana(self) -> None:
        """Aplica tamaño, título, colores y atajos de teclado."""
        ancho, alto = TAMANO_VENTANA
        self.title(f"{NOMBRE_APP} {VERSION_APP} · Estudio bíblico")
        self.geometry(f"{ancho}x{alto}")
        self.minsize(*TAMANO_MINIMO_VENTANA)
        self.configure(fg_color=TEMA.fondo)
        self.protocol("WM_DELETE_WINDOW", self._cerrar)

        self.bind("<Left>", self._tecla_anterior)
        self.bind("<Right>", self._tecla_siguiente)
        for secuencia in ("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"):
            self.bind(secuencia, self._aumentar_letra)
        for secuencia in ("<Control-minus>", "<Control-KP_Subtract>"):
            self.bind(secuencia, self._disminuir_letra)

    def _construir_interfaz(self) -> None:
        """Crea la barra lateral, la barra superior, el lector y el estado."""
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(0, minsize=260, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(2, weight=0)

        self._construir_barra_lateral()
        self._construir_barra_superior()
        self._construir_area_lectura()
        self._construir_barra_estado()

    def _construir_barra_lateral(self) -> None:
        """Crea la lista desplazable de libros por testamento."""
        lateral = ctk.CTkFrame(
            self,
            width=260,
            fg_color=TEMA.fondo_secundario,
            corner_radius=0,
        )
        lateral.grid(row=0, column=0, rowspan=3, sticky="nsew")
        lateral.grid_rowconfigure(1, weight=1)
        lateral.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(lateral, fg_color="transparent", height=76)
        cabecera.grid(row=0, column=0, sticky="ew", padx=18, pady=(16, 8))
        ctk.CTkLabel(
            cabecera,
            text=NOMBRE_APP.upper(),
            font=(TEMA.fuente_titulo, 22, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).pack(fill="x")
        ctk.CTkLabel(
            cabecera,
            text="Estudio bíblico",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).pack(fill="x")

        self._barra_lateral = ctk.CTkScrollableFrame(
            lateral,
            width=240,
            fg_color=TEMA.fondo_secundario,
            corner_radius=0,
            scrollbar_fg_color=TEMA.fondo_secundario,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._barra_lateral.grid(row=1, column=0, sticky="nsew")
        self._barra_lateral.grid_columnconfigure(0, weight=1)

        for testamento in ("Antiguo", "Nuevo"):
            ctk.CTkLabel(
                self._barra_lateral,
                text=f"{testamento.upper()} TESTAMENTO",
                font=(TEMA.fuente_cuerpo, 10, "bold"),
                text_color=TEMA.dorado_oscuro,
                anchor="w",
            ).pack(fill="x", padx=14, pady=(16 if testamento == "Antiguo" else 20, 6))

            for fila in self._libros:
                if fila["testamento"] != testamento:
                    continue
                libro_id = int(fila["id"])
                boton = ctk.CTkButton(
                    self._barra_lateral,
                    text=fila["nombre"],
                    command=envolver_callback(
                        lambda identificador=libro_id: self._seleccionar_libro(
                            identificador
                        ),
                        descripcion=f"el botón del libro «{fila['nombre']}»",
                    ),
                    anchor="w",
                    height=30,
                    corner_radius=6,
                    fg_color="transparent",
                    hover_color=TEMA.fondo_terciario,
                    text_color=TEMA.texto,
                    font=(TEMA.fuente_cuerpo, 13),
                )
                boton.pack(fill="x", padx=8, pady=1)
                self._botones_libros[libro_id] = boton

        pie = ctk.CTkFrame(lateral, fg_color="transparent")
        pie.grid(row=2, column=0, sticky="ew", padx=12, pady=(8, 14))
        pie.grid_columnconfigure(0, weight=1)

        BotonSecundario(
            pie,
            text="✦  Versículo del día",
            height=34,
            command=lambda: self._mostrar_tarjeta_diaria(forzar=True),
        ).grid(row=0, column=0, sticky="ew", pady=(0, 6))

        BotonSecundario(
            pie,
            text="⚙  Configuración",
            height=34,
            command=self._abrir_configuracion,
        ).grid(row=1, column=0, sticky="ew")

        BotonSecundario(
            pie,
            text="📝  Notas y estudio",
            height=34,
            command=self._abrir_estudio_capitulo,
        ).grid(row=2, column=0, sticky="ew", pady=(6, 0))

        BotonSecundario(
            pie,
            text="🤖  Asistente bíblico",
            height=34,
            command=self._abrir_asistente,
        ).grid(row=3, column=0, sticky="ew", pady=(6, 0))

        BotonSecundario(
            pie,
            text="🗺  Mapas bíblicos",
            height=34,
            command=self._abrir_mapa,
        ).grid(row=4, column=0, sticky="ew", pady=(6, 0))

        BotonSecundario(
            pie,
            text="🎬  Ver escena 3D",
            height=34,
            command=self._abrir_escena_3d,
        ).grid(row=5, column=0, sticky="ew", pady=(6, 0))

    def _construir_barra_superior(self) -> None:
        """Crea el selector de capítulo, la navegación y la búsqueda."""
        barra = ctk.CTkFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=0,
            height=70,
        )
        barra.grid(row=0, column=1, sticky="ew")
        barra.grid_columnconfigure(5, weight=1)

        self._etiqueta_libro_barra = ctk.CTkLabel(
            barra,
            text="",
            font=(TEMA.fuente_titulo, 18, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
            width=180,
        )
        self._etiqueta_libro_barra.grid(
            row=0, column=0, sticky="w", padx=(22, 12), pady=16
        )

        self._boton_anterior = BotonSecundario(
            barra,
            text="◀ Anterior",
            width=110,
            command=self._ir_anterior,
        )
        self._boton_anterior.grid(row=0, column=1, padx=4, pady=16)

        ctk.CTkLabel(
            barra,
            text="Capítulo",
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.texto_secundario,
        ).grid(row=0, column=2, padx=(12, 6), pady=16)

        self._variable_capitulo = tk.StringVar(value=str(self._capitulo_actual))
        self._selector_capitulo = ctk.CTkOptionMenu(
            barra,
            values=[str(self._capitulo_actual)],
            variable=self._variable_capitulo,
            command=self._seleccionar_capitulo,
            width=82,
            height=36,
            corner_radius=8,
            fg_color=TEMA.fondo_terciario,
            button_color=TEMA.dorado_oscuro,
            button_hover_color=TEMA.dorado,
            text_color=TEMA.texto,
            dropdown_fg_color=TEMA.fondo_secundario,
            dropdown_hover_color=TEMA.fondo_terciario,
            dropdown_text_color=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 13, "bold"),
            dropdown_font=(TEMA.fuente_cuerpo, 13),
        )
        self._selector_capitulo.grid(row=0, column=3, padx=4, pady=16)

        self._boton_siguiente = BotonSecundario(
            barra,
            text="Siguiente ▶",
            width=110,
            command=self._ir_siguiente,
        )
        self._boton_siguiente.grid(row=0, column=4, padx=4, pady=16)

        self._entrada_busqueda = ctk.CTkEntry(
            barra,
            placeholder_text="Buscar en la Biblia…",
            width=300,
            height=36,
            corner_radius=18,
            border_width=1,
            border_color=TEMA.borde,
            fg_color=TEMA.fondo,
            text_color=TEMA.texto,
            placeholder_text_color=TEMA.texto_secundario,
            font=(TEMA.fuente_cuerpo, 13),
        )
        self._entrada_busqueda.bind(
            "<Return>",
            envolver_callback(
                lambda _evento: self._abrir_busqueda(),
                descripcion="la búsqueda desde el campo de texto",
            ),
        )
        self._entrada_busqueda.grid(
            row=0, column=7, sticky="e", padx=(4, 22), pady=16
        )

        BotonSecundario(
            barra,
            text="🔍  Buscar",
            width=104,
            command=self._abrir_busqueda,
        ).grid(row=0, column=6, sticky="e", padx=(12, 0), pady=16)

    def _construir_area_lectura(self) -> None:
        """Crea el título del capítulo y el área de texto con desplazamiento."""
        contenedor = ctk.CTkFrame(self, fg_color=TEMA.fondo, corner_radius=0)
        contenedor.grid(row=1, column=1, sticky="nsew")
        contenedor.grid_rowconfigure(1, weight=1)
        contenedor.grid_columnconfigure(0, weight=1)

        self._titulo_capitulo = ctk.CTkLabel(
            contenedor,
            text="",
            font=(TEMA.fuente_titulo, TEMA.tamano_titulo, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        )
        self._titulo_capitulo.grid(
            row=0, column=0, sticky="ew", padx=34, pady=(22, 6)
        )

        marco_texto = ctk.CTkFrame(
            contenedor, fg_color=TEMA.fondo, corner_radius=0
        )
        marco_texto.grid(
            row=1, column=0, sticky="nsew", padx=(24, 18), pady=(0, 16)
        )
        marco_texto.grid_rowconfigure(0, weight=1)
        marco_texto.grid_columnconfigure(0, weight=1)

        self._fuente_lectura = tkfont.Font(
            family=TEMA.fuente_lectura, size=self._tamano_letra
        )
        self._fuente_numero = tkfont.Font(
            family=TEMA.fuente_lectura,
            size=self._tamano_letra,
            weight="bold",
        )

        self._texto = tk.Text(
            marco_texto,
            wrap="word",
            bg=TEMA.fondo,
            fg=TEMA.texto,
            insertbackground=TEMA.dorado,
            selectbackground=TEMA.fondo_terciario,
            selectforeground=TEMA.texto,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            padx=14,
            pady=10,
            spacing1=3,
            spacing3=9,
            cursor="arrow",
            font=self._fuente_lectura,
        )
        self._texto.grid(row=0, column=0, sticky="nsew")

        self._desplazamiento = ctk.CTkScrollbar(
            marco_texto,
            command=self._texto.yview,
            fg_color="transparent",
            button_color=TEMA.borde,
            button_hover_color=TEMA.dorado_oscuro,
            width=14,
        )
        self._desplazamiento.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        self._texto.configure(yscrollcommand=self._desplazamiento.set)

        self._configurar_tags_texto()

        self._texto.bind("<Button-1>", self._al_clic_versiculo)
        self._texto.bind("<MouseWheel>", self._rueda_raton)
        self._texto.bind("<Button-4>", self._rueda_raton)
        self._texto.bind("<Button-5>", self._rueda_raton)
        self._texto.bind("<Left>", self._tecla_anterior)
        self._texto.bind("<Right>", self._tecla_siguiente)

    def _configurar_tags_texto(self) -> None:
        """Define las capas de color: marcas guardadas y selección activa.

        Las marcas pintan el fondo del versículo. La selección es una capa
        independiente: usa fondo solo cuando el versículo no tiene marca y,
        cuando la tiene, se dibuja con borde y subrayado para no tapar el
        color guardado.
        """
        self._texto.tag_configure(
            "texto",
            font=self._fuente_lectura,
            foreground=TEMA.texto,
        )
        self._texto.tag_configure(
            "numero",
            font=self._fuente_numero,
            foreground=TEMA.dorado,
        )
        self._tags_marca: dict[str, str] = {}
        for nombre, color in COLORES_MARCADOR.items():
            etiqueta = f"marca_{nombre}"
            self._texto.tag_configure(
                etiqueta,
                background=color,
                foreground=TEMA.texto_sobre_dorado,
            )
            self._tags_marca[color.lower()] = etiqueta
        self._texto.tag_configure(
            "resaltado",
            background=TEMA.fondo_terciario,
            foreground=TEMA.texto,
        )
        self._texto.tag_configure(
            "resaltado_marca",
            relief="solid",
            borderwidth=1,
            underline=True,
        )
        self._texto.tag_configure(
            "aviso",
            font=(TEMA.fuente_cuerpo, 14, "italic"),
            foreground=TEMA.texto_secundario,
            spacing1=12,
        )
        # Las dos capas de selección quedan por encima de las marcas.
        self._texto.tag_raise("resaltado")
        self._texto.tag_raise("resaltado_marca")

    def _construir_barra_estado(self) -> None:
        """Crea la barra inferior con libro, capítulo y cantidad de versículos."""
        barra = ctk.CTkFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=0,
            height=34,
        )
        barra.grid(row=2, column=1, sticky="ew")
        barra.grid_columnconfigure(1, weight=1)
        barra.grid_columnconfigure(2, weight=1)

        self._etiqueta_libro_estado = ctk.CTkLabel(
            barra,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._etiqueta_libro_estado.grid(
            row=0, column=0, sticky="w", padx=(22, 16), pady=8
        )

        self._etiqueta_capitulo_estado = ctk.CTkLabel(
            barra,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
        )
        self._etiqueta_capitulo_estado.grid(row=0, column=1, pady=8)

        self._etiqueta_aviso = ctk.CTkLabel(
            barra,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.exito,
        )
        self._etiqueta_aviso.grid(row=0, column=2, pady=8)

        self._etiqueta_versiculos = ctk.CTkLabel(
            barra,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="e",
        )
        self._etiqueta_versiculos.grid(
            row=0, column=3, sticky="e", padx=(16, 22), pady=8
        )

    # ------------------------------------------------------------------
    # Carga asíncrona y renderizado
    # ------------------------------------------------------------------

    def _cargar_capitulo_actual(self) -> None:
        """Solicita en segundo plano el capítulo que se está mostrando."""
        self._generacion += 1
        generacion = self._generacion
        self._etiqueta_versiculos.configure(text="Cargando…")

        if self._futuro_actual is not None:
            self._futuro_actual.cancel()

        self._futuro_actual = self._ejecutor.submit(
            self._consultar_capitulo,
            generacion,
            self._libro_actual,
            self._capitulo_actual,
        )

    def _consultar_capitulo(
        self, generacion: int, libro_id: int, capitulo: int
    ) -> None:
        """Consulta un capítulo en un hilo de trabajo con su propia conexión."""
        try:
            with Database(self._ruta_bd, inicializar=False) as base:
                filas = base.obtener_capitulo(libro_id, capitulo)
                marcadores = base.obtener_marcadores_capitulo(libro_id, capitulo)
            self._cola_resultados.put(
                _ResultadoCarga(generacion, tuple(filas), marcadores, None)
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la interfaz
            logger.exception(
                "Error al cargar %s:%s en segundo plano", libro_id, capitulo
            )
            self._cola_resultados.put(
                _ResultadoCarga(generacion, None, {}, str(exc))
            )

    def _procesar_resultados(self) -> None:
        """Recoge los resultados del hilo de trabajo desde el hilo de Tk."""
        try:
            while True:
                resultado = self._cola_resultados.get_nowait()
                if resultado.generacion != self._generacion:
                    continue
                if resultado.error is not None:
                    self._mostrar_error_carga(resultado.error)
                elif resultado.filas is not None:
                    self._mostrar_capitulo(
                        resultado.filas, resultado.marcadores
                    )
        except queue.Empty:
            # No hay mensajes nuevos en este ciclo.
            pass
        finally:
            self._id_sondeo = self.after(
                INTERVALO_COLA_MS, self._procesar_resultados
            )

    def _mostrar_capitulo(
        self,
        filas: tuple[sqlite3.Row, ...],
        marcadores: dict[int, str] | None = None,
    ) -> None:
        """Pinta los versículos y actualiza la barra de estado."""
        self._versiculos_actuales = list(filas)
        mapa_marcadores = marcadores or {}
        self._texto.configure(state="normal")
        self._texto.delete("1.0", "end")
        self._texto.tag_remove("resaltado", "1.0", "end")
        self._texto.tag_remove("resaltado_marca", "1.0", "end")

        if not filas:
            self._texto.insert(
                "end",
                "No hay texto importado para este capítulo.\n"
                "Importa la Reina-Valera 1909 para completar la Biblia.",
                "aviso",
            )
            self._etiqueta_versiculos.configure(text="Sin versículos")
        else:
            for fila in filas:
                numero = int(fila["numero"])
                etiqueta = f"versiculo_{int(fila['id'])}"
                inicio = self._texto.index("end-1c")
                self._texto.insert(
                    "end",
                    f"{numero}  {fila['texto'].strip()}\n\n",
                    etiqueta,
                )
                self._texto.tag_add(
                    "numero", inicio, f"{inicio}+{len(str(numero))}c"
                )
                color = mapa_marcadores.get(int(fila["id"]))
                if color is not None:
                    etiqueta_marca = self._etiqueta_marca(color)
                    if etiqueta_marca is not None:
                        rangos = self._texto.tag_ranges(etiqueta)
                        if len(rangos) == 2:
                            self._texto.tag_add(
                                etiqueta_marca, rangos[0], rangos[1]
                            )
            self._etiqueta_versiculos.configure(
                text=f"{len(filas)} versículos"
            )

        self._texto.configure(state="disabled")

        pendiente = self._versiculo_pendiente
        self._versiculo_pendiente = None
        if pendiente is None:
            self._texto.yview_moveto(0)
        else:
            self._resaltar_versiculo(pendiente)

        try:
            self._base_datos.registrar_lectura(
                self._libro_actual, self._capitulo_actual
            )
        except ErrorBaseDatos:
            logger.exception("No se pudo registrar la lectura en el historial")

    def _resaltar_versiculo(self, numero: int) -> None:
        """Resalta y hace visible un versículo del capítulo cargado."""
        for fila in self._versiculos_actuales:
            if int(fila["numero"]) != numero:
                continue
            etiqueta = f"versiculo_{int(fila['id'])}"
            rangos = self._texto.tag_ranges(etiqueta)
            if len(rangos) == 2:
                self._aplicar_seleccion(rangos)
                self._texto.see(rangos[0])
            return
        logger.info(
            "El versículo %s no está disponible en el capítulo %s:%s",
            numero,
            self._libro_actual,
            self._capitulo_actual,
        )

    def _etiqueta_marca(self, color: str) -> str | None:
        """Devuelve la etiqueta de color asociada a un valor hexadecimal."""
        return self._tags_marca.get(color.strip().lower())

    def _tiene_marca(self, indice: str) -> bool:
        """Indica si el índice indicado pertenece a un versículo marcado."""
        etiquetas = set(self._texto.tag_names(indice))
        return any(tag in etiquetas for tag in self._tags_marca.values())

    def _quitar_seleccion(self) -> None:
        """Elimina las dos capas de selección sin tocar las marcas."""
        for etiqueta in ("resaltado", "resaltado_marca"):
            self._texto.tag_remove(etiqueta, "1.0", "end")

    def _aplicar_seleccion(self, rangos: tuple[Any, ...]) -> None:
        """Marca el versículo activo sin ocultar el color de su marca."""
        if len(rangos) != 2:
            return
        inicio, fin = str(rangos[0]), str(rangos[1])
        self._quitar_seleccion()
        etiqueta = (
            "resaltado_marca" if self._tiene_marca(inicio) else "resaltado"
        )
        self._texto.tag_add(etiqueta, inicio, fin)
        self._texto.tag_raise("resaltado")
        self._texto.tag_raise("resaltado_marca")

    def _actualizar_marca_lectura(
        self, versiculo_id: int, color: str | None
    ) -> None:
        """Aplica o quita el color de un marcador sin recargar el capítulo."""
        etiqueta = f"versiculo_{int(versiculo_id)}"
        rangos = self._texto.tag_ranges(etiqueta)
        if len(rangos) != 2:
            return
        for tag in self._tags_marca.values():
            self._texto.tag_remove(tag, rangos[0], rangos[1])
        if color:
            etiqueta_marca = self._etiqueta_marca(color)
            if etiqueta_marca is not None:
                self._texto.tag_add(etiqueta_marca, rangos[0], rangos[1])
        # Si el versículo está seleccionado, cambia la capa de selección para
        # que el color recién aplicado (o retirado) se vea de inmediato.
        for etiqueta_seleccion in ("resaltado", "resaltado_marca"):
            seleccion = self._texto.tag_ranges(etiqueta_seleccion)
            if len(seleccion) == 2:
                self._aplicar_seleccion(seleccion)
                break

    def _mostrar_error_carga(self, mensaje: str) -> None:
        """Muestra un aviso cuando falla la consulta del capítulo."""
        self._texto.configure(state="normal")
        self._texto.delete("1.0", "end")
        self._texto.insert(
            "end",
            "No se pudo cargar el capítulo.\n" + mensaje,
            "aviso",
        )
        self._texto.configure(state="disabled")
        self._etiqueta_versiculos.configure(text="Error de carga")
        self._versiculo_pendiente = None

    # ------------------------------------------------------------------
    # Navegación y controles
    # ------------------------------------------------------------------

    def _seleccionar_libro(self, libro_id: int) -> None:
        """Abre el primer capítulo del libro elegido en la barra lateral."""
        if libro_id == self._libro_actual:
            return
        self._cambiar_capitulo(libro_id, 1)

    def _seleccionar_capitulo(self, valor: str) -> None:
        """Responde a la selección de un capítulo en el menú."""
        try:
            capitulo = int(valor)
        except ValueError:
            logger.warning("Valor de capítulo no válido: %s", valor)
            return
        if capitulo != self._capitulo_actual:
            self._cambiar_capitulo(self._libro_actual, capitulo)

    def _ir_anterior(self) -> None:
        """Avanza al capítulo anterior, incluso si cambia de libro."""
        referencia = navegacion.capitulo_anterior(
            self._libro_actual, self._capitulo_actual
        )
        if referencia is not None:
            self._cambiar_capitulo(referencia.libro_id, referencia.capitulo)

    def _ir_siguiente(self) -> None:
        """Avanza al capítulo siguiente, incluso si cambia de libro."""
        referencia = navegacion.capitulo_siguiente(
            self._libro_actual, self._capitulo_actual
        )
        if referencia is not None:
            self._cambiar_capitulo(referencia.libro_id, referencia.capitulo)

    def _cambiar_capitulo(self, libro_id: int, capitulo: int) -> None:
        """Actualiza la referencia actual y solicita el nuevo capítulo."""
        referencia = navegacion.limitar_referencia(libro_id, capitulo)
        self._libro_actual = referencia.libro_id
        self._capitulo_actual = referencia.capitulo
        self._versiculo_seleccionado = None
        if self._panel_estudio is not None:
            self._panel_estudio.ocultar()
        self._actualizar_controles()
        self._cargar_capitulo_actual()

    def _actualizar_controles(self) -> None:
        """Sincroniza selector, botones, título, barra de estado y resaltado."""
        libro = self._libros_por_id[self._libro_actual]
        nombre = str(libro["nombre"])
        total = navegacion.total_capitulos(self._libro_actual)

        self._etiqueta_libro_barra.configure(text=nombre)
        self._titulo_capitulo.configure(
            text=f"{nombre} {self._capitulo_actual}"
        )
        if self._libro_selector != self._libro_actual:
            self._selector_capitulo.configure(
                values=[str(numero) for numero in range(1, total + 1)]
            )
            self._libro_selector = self._libro_actual
        self._variable_capitulo.set(str(self._capitulo_actual))

        anterior = navegacion.capitulo_anterior(
            self._libro_actual, self._capitulo_actual
        )
        siguiente = navegacion.capitulo_siguiente(
            self._libro_actual, self._capitulo_actual
        )
        self._boton_anterior.configure(
            state="normal" if anterior is not None else "disabled"
        )
        self._boton_siguiente.configure(
            state="normal" if siguiente is not None else "disabled"
        )

        self._etiqueta_libro_estado.configure(text=f"Libro: {nombre}")
        self._etiqueta_capitulo_estado.configure(
            text=f"Capítulo {self._capitulo_actual} de {total}"
        )

        if self._libro_resaltado is not None:
            boton_anterior = self._botones_libros.get(self._libro_resaltado)
            if boton_anterior is not None and self._libro_resaltado != self._libro_actual:
                boton_anterior.configure(
                    fg_color="transparent",
                    text_color=TEMA.texto,
                    hover_color=TEMA.fondo_terciario,
                )

        boton_actual = self._botones_libros.get(self._libro_actual)
        if boton_actual is not None:
            boton_actual.configure(
                fg_color=TEMA.dorado,
                text_color=TEMA.texto_sobre_dorado,
                hover_color=TEMA.dorado_claro,
            )
        self._libro_resaltado = self._libro_actual

    # ------------------------------------------------------------------
    # Interacción con el texto
    # ------------------------------------------------------------------

    def _al_clic_versiculo(self, evento: tk.Event[Any]) -> str:
        """Resalta el versículo pulsado y abre el panel de estudio."""
        indice = self._texto.index(f"@{evento.x},{evento.y}")
        for etiqueta in self._texto.tag_names(indice):
            if not etiqueta.startswith("versiculo_"):
                continue
            rangos = self._texto.tag_ranges(etiqueta)
            if len(rangos) == 2:
                self._aplicar_seleccion(rangos)
            try:
                versiculo_id = int(etiqueta.split("_", 1)[1])
            except (IndexError, ValueError):
                break
            fila = next(
                (
                    actual
                    for actual in self._versiculos_actuales
                    if int(actual["id"]) == versiculo_id
                ),
                None,
            )
            if fila is not None:
                self._mostrar_panel_estudio(fila)
            return "break"
        # Un clic fuera de cualquier versículo quita la selección.
        self._quitar_seleccion()
        return "break"

    def _mostrar_panel_estudio(self, fila: sqlite3.Row) -> None:
        """Muestra el panel lateral con el versículo seleccionado."""
        self._versiculo_seleccionado = fila
        if (
            self._panel_estudio is None
            or not self._panel_estudio.winfo_exists()
        ):
            self._panel_estudio = PanelEstudio(
                self,
                self._base_datos,
                al_abrir_referencia=self.abrir_referencia,
                al_cambiar_marcador=self._actualizar_marca_lectura,
            )
        self._panel_estudio.grid(
            row=0, column=2, rowspan=3, sticky="nsew"
        )
        self._panel_estudio.mostrar_versiculo(fila)

    def _abrir_estudio_capitulo(self) -> None:
        """Abre el panel de estudio con el primer versículo del capítulo."""
        if not self._versiculos_actuales:
            self._mostrar_aviso(
                "El capítulo todavía no tiene versículos", error=True
            )
            return
        self._mostrar_panel_estudio(self._versiculos_actuales[0])

    def _abrir_asistente(self) -> None:
        """Abre el asistente con el versículo seleccionado o el primero."""
        if not self._versiculos_actuales:
            self._mostrar_aviso(
                "El capítulo todavía no tiene versículos", error=True
            )
            return

        fila = self._versiculo_seleccionado
        if fila is None or all(
            int(actual["id"]) != int(fila["id"])
            for actual in self._versiculos_actuales
        ):
            fila = self._versiculos_actuales[0]

        referencia = (
            f"{fila['libro']} {int(fila['capitulo'])}:"
            f"{int(fila['numero'])}"
        )
        if (
            self._panel_asistente is None
            or not self._panel_asistente.winfo_exists()
        ):
            self._panel_asistente = PanelAsistente(
                self,
                self._ruta_bd,
                referencia,
                str(fila["texto"]),
            )
        self._panel_asistente.mostrar(referencia, str(fila["texto"]))

    def _abrir_mapa(self) -> None:
        """Abre la vista interactiva de los mapas bíblicos."""
        if (
            self._vista_mapa is None
            or not self._vista_mapa.winfo_exists()
        ):
            try:
                self._vista_mapa = VistaMapa(self)
            except ErrorMapas as exc:
                logger.exception("No se pudieron cargar los mapas bíblicos")
                self._mostrar_aviso(
                    f"No se pudieron cargar los mapas: {exc}", error=True
                )
                return
        self._vista_mapa.mostrar()

    def _abrir_escena_3d(self) -> None:
        """Abre las escenas 3D en un proceso separado.

        pywebview necesita su propio bucle de eventos y el navegador de
        respaldo debe abrirse sin congelar la ventana de Tkinter.
        """
        try:
            lanzar_en_proceso()
        except OSError as exc:
            logger.exception("No se pudieron abrir las escenas 3D")
            self._mostrar_aviso(
                f"No se pudieron abrir las escenas 3D: {exc}", error=True
            )
            return
        self._mostrar_aviso("Abriendo las escenas 3D…")

    def _rueda_raton(self, evento: tk.Event[Any]) -> str:
        """Desplaza el texto con incrementos suaves."""
        if getattr(evento, "num", None) == 4:
            unidades = -UNIDADES_RUEDA
        elif getattr(evento, "num", None) == 5:
            unidades = UNIDADES_RUEDA
        else:
            delta = int(getattr(evento, "delta", 0))
            unidades = int(-delta / 120 * UNIDADES_RUEDA) or (
                -1 if delta > 0 else 1
            )
        self._texto.yview_scroll(unidades, "units")
        return "break"

    def _tecla_anterior(self, _evento: tk.Event[Any] | None = None) -> str | None:
        """Atajo de flecha izquierda para el capítulo anterior."""
        if self._foco_en_entrada():
            return None
        self._ir_anterior()
        return "break"

    def _tecla_siguiente(self, _evento: tk.Event[Any] | None = None) -> str | None:
        """Atajo de flecha derecha para el capítulo siguiente."""
        if self._foco_en_entrada():
            return None
        self._ir_siguiente()
        return "break"

    def _foco_en_entrada(self) -> bool:
        """Indica si el foco está en un campo de texto editable."""
        enfocado = self.focus_get()
        return isinstance(enfocado, (tk.Entry, ctk.CTkEntry))

    def _aumentar_letra(self, _evento: tk.Event[Any] | None = None) -> str:
        """Aumenta el tamaño de lectura con Ctrl+."""
        self._cambiar_tamano_letra(PASO_LETRA)
        return "break"

    def _disminuir_letra(self, _evento: tk.Event[Any] | None = None) -> str:
        """Reduce el tamaño de lectura con Ctrl-."""
        self._cambiar_tamano_letra(-PASO_LETRA)
        return "break"

    def _cambiar_tamano_letra(self, delta: int) -> None:
        """Ajusta la tipografía del texto y de los números de versículo."""
        nuevo = max(
            TEMA.tamano_lectura_minimo,
            min(TEMA.tamano_lectura_maximo, self._tamano_letra + delta),
        )
        if nuevo == self._tamano_letra:
            return
        self._tamano_letra = nuevo
        self._fuente_lectura.configure(size=nuevo)
        self._fuente_numero.configure(size=nuevo)

    # ------------------------------------------------------------------
    # Mascota y versículo diario
    # ------------------------------------------------------------------

    def _crear_mascota(self) -> Mascota:
        """Crea la mascota si todavía no existe y la devuelve."""
        if self._mascota is None or not self._mascota.winfo_exists():
            self._mascota = Mascota(
                self,
                al_pedir_versiculo=self._versiculo_para_mascota,
                al_ocultar=self._ocultar_mascota,
            )
        return self._mascota

    def _saludar_mascota(self) -> None:
        """Muestra el saludo inicial según la hora del día."""
        if self._mascota is None:
            return
        try:
            if not self._mascota.winfo_exists() or not self._mascota.place_info():
                return
            if self._mascota.hablando or self._mascota.texto_visible:
                return
            self._mascota.saludar()
        except tk.TclError:
            logger.debug("La mascota se cerró antes de saludar")

    def _versiculo_para_mascota(self) -> tuple[str, str] | None:
        """Devuelve el versículo del día para el globo de la mascota."""
        if self._servicio_diario is None:
            return None
        try:
            versiculo = self._servicio_diario.obtener()
        except ErrorVersiculoDiario:
            logger.exception("No se pudo obtener el versículo para la mascota")
            return None
        return versiculo.texto, versiculo.referencia

    def _establecer_mascota_visible(self, visible: bool) -> None:
        """Muestra u oculta la mascota desde la configuración."""
        if visible:
            self._crear_mascota().mostrar()
            self._saludar_mascota()
        elif self._mascota is not None:
            self._mascota.ocultar()

    def _ocultar_mascota(self) -> None:
        """Oculta la mascota desde su menú y guarda la preferencia."""
        if self._preferencias is not None:
            try:
                self._preferencias.establecer_mostrar_mascota(False)
            except ErrorPreferencias:
                logger.exception("No se pudo guardar la mascota oculta")
        if (
            self._ventana_configuracion is not None
            and self._ventana_configuracion.winfo_exists()
        ):
            self._ventana_configuracion.sincronizar_mascota(False)

    def _mostrar_tarjeta_diaria(self, forzar: bool = False) -> None:
        """Abre la tarjeta del versículo del día.

        Args:
            forzar: Si es ``True``, se ignora la preferencia de inicio y la
                tarjeta se abre igualmente.
        """
        if self._servicio_diario is None:
            logger.warning("No hay servicio de versículo diario configurado")
            return

        if (
            not forzar
            and self._preferencias is not None
            and not self._preferencias.mostrar_tarjeta_diaria
        ):
            return

        if (
            self._tarjeta_diaria is not None
            and self._tarjeta_diaria.winfo_exists()
        ):
            self._tarjeta_diaria.lift()
            return

        hoy = date.today()
        try:
            versiculo = self._servicio_diario.registrar_dia(hoy)
        except ErrorVersiculoDiario:
            logger.exception("No se pudo preparar el versículo del día")
            self._mostrar_aviso(
                "No se pudo cargar el versículo del día", error=True
            )
            return

        self._tarjeta_diaria = TarjetaDiaria(
            self,
            versiculo,
            hoy,
            al_leer_en_contexto=self._leer_en_contexto,
            al_guardar_marcador=self._guardar_marcador,
            al_cerrar=self._al_cerrar_tarjeta,
        )

    def _al_cerrar_tarjeta(self) -> None:
        """Olvida la referencia a la tarjeta cuando se cierra."""
        self._tarjeta_diaria = None

    def _abrir_busqueda(self, consulta: str | None = None) -> None:
        """Abre el panel de búsqueda con la consulta actual o indicada."""
        texto = (
            consulta
            if consulta is not None
            else self._entrada_busqueda.get().strip()
        )
        if (
            self._panel_busqueda is None
            or not self._panel_busqueda.winfo_exists()
        ):
            self._panel_busqueda = PanelBusqueda(
                self,
                self._ruta_bd,
                texto,
                al_abrir=self.abrir_referencia,
            )
        self._panel_busqueda.mostrar(texto or None)

    def abrir_referencia(
        self, libro_id: int, capitulo: int, numero: int | None = None
    ) -> None:
        """Abre un capítulo y, si se indica, resalta un versículo.

        Args:
            libro_id: Identificador del libro.
            capitulo: Número de capítulo.
            numero: Número de versículo que se desea resaltar.
        """
        if numero is not None:
            self._versiculo_pendiente = numero
        self._cambiar_capitulo(libro_id, capitulo)
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            logger.debug("La ventana principal se cerró al abrir la referencia")

    def _abrir_configuracion(self) -> None:
        """Abre la ventana de configuración de la aplicación."""
        if (
            self._ventana_configuracion is not None
            and self._ventana_configuracion.winfo_exists()
        ):
            self._ventana_configuracion.lift()
            return

        if self._preferencias is None:
            self._preferencias = Preferencias()

        self._ventana_configuracion = VentanaConfiguracion(
            self,
            self._preferencias,
            al_ver_versiculo=lambda: self._mostrar_tarjeta_diaria(forzar=True),
            al_cambiar_mascota=self._establecer_mascota_visible,
        )

    def _leer_en_contexto(self, versiculo: VersiculoDiario) -> None:
        """Abre el capítulo del versículo y lo resalta al cargar."""
        self._versiculo_pendiente = versiculo.versiculo
        self._cambiar_capitulo(versiculo.libro_id, versiculo.capitulo)
        try:
            self.deiconify()
            self.lift()
            self.focus_force()
        except tk.TclError:
            logger.debug("La ventana principal se cerró al abrir el contexto")

    def _guardar_marcador(self, versiculo: VersiculoDiario) -> bool:
        """Guarda el versículo diario como marcador.

        Returns:
            ``True`` si el marcador se creó correctamente.
        """
        fila = self._base_datos.obtener_versiculo(
            versiculo.libro_id, versiculo.capitulo, versiculo.versiculo
        )
        if fila is None and self._servicio_diario is not None:
            try:
                self._servicio_diario.sembrar()
            except ErrorVersiculoDiario:
                logger.exception(
                    "No se pudo sembrar el versículo %s", versiculo.referencia
                )
            fila = self._base_datos.obtener_versiculo(
                versiculo.libro_id, versiculo.capitulo, versiculo.versiculo
            )

        if fila is None:
            self._mostrar_aviso("No se encontró el versículo", error=True)
            return False

        try:
            self._base_datos.crear_marcador(int(fila["id"]))
        except ErrorBaseDatos:
            logger.exception(
                "No se pudo guardar el marcador de %s", versiculo.referencia
            )
            self._mostrar_aviso("No se pudo guardar el marcador", error=True)
            return False

        self._mostrar_aviso(f"Marcador guardado: {versiculo.referencia}")
        return True

    def _mostrar_aviso(self, mensaje: str, *, error: bool = False) -> None:
        """Muestra un mensaje temporal en la barra inferior."""
        if self._id_aviso is not None:
            try:
                self.after_cancel(self._id_aviso)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
        self._etiqueta_aviso.configure(
            text=mensaje,
            text_color=TEMA.error if error else TEMA.exito,
        )
        self._id_aviso = self.after(5000, self._limpiar_aviso)

    def _limpiar_aviso(self) -> None:
        """Borra el mensaje temporal de la barra inferior."""
        self._id_aviso = None
        try:
            self._etiqueta_aviso.configure(text="")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------

    def _cerrar(self) -> None:
        """Detiene el hilo de carga y cierra la ventana."""
        if self._id_sondeo is not None:
            try:
                self.after_cancel(self._id_sondeo)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_sondeo = None

        if self._id_aviso is not None:
            try:
                self.after_cancel(self._id_aviso)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_aviso = None

        if self._panel_busqueda is not None:
            self._panel_busqueda.cerrar()
            self._panel_busqueda = None

        if self._panel_estudio is not None:
            self._panel_estudio.destroy()
            self._panel_estudio = None

        if self._panel_asistente is not None:
            self._panel_asistente.cerrar()
            self._panel_asistente = None

        if self._vista_mapa is not None:
            self._vista_mapa.cerrar()
            self._vista_mapa = None

        if self._mascota is not None:
            self._mascota.detener()
            self._mascota = None

        self._ejecutor.shutdown(wait=False, cancel_futures=True)
        self.destroy()
