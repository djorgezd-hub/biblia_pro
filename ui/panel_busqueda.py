"""Panel de búsqueda en tres niveles de BibliaPro.

El panel ofrece tres modos:

* ``Palabras``: FTS5 con frases y operadores.
* ``Significado (IA)``: similitud coseno con embeddings locales.
* ``Ambos``: combina y deduplica los dos anteriores.

Las consultas se ejecutan en un hilo de trabajo y los resultados se recogen en
el hilo de Tk mediante una cola, igual que el resto de la aplicación.
"""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable, Final

import customtkinter as ctk

from ai.embeddings import ErrorEmbeddings, ServicioEmbeddings
from config import LIMITE_RESULTADOS_BUSQUEDA, NOMBRE_APP, RUTA_BASE_DATOS
from core.busqueda import ErrorBusqueda, Resultado, ServicioBusqueda
from ui.componentes import BotonDorado, BotonSecundario, mostrar_centrada
from ui.errores import envolver_callback
from ui.tema import TEMA

logger = logging.getLogger(__name__)

INTERVALO_COLA_MS: Final[int] = 40
ANCHO_PANEL: Final[int] = 960
ALTO_PANEL: Final[int] = 720
LIMITE_AMBOS: Final[int] = 30
PESO_PALABRAS_EN_AMBOS: Final[float] = 0.7

MODOS: Final[tuple[str, ...]] = ("Palabras", "Significado (IA)", "Ambos")


@dataclass(slots=True)
class _Mensaje:
    """Mensaje enviado desde el hilo de búsqueda al hilo de Tk."""

    generacion: int
    tipo: str
    resultados: list[Resultado] = field(default_factory=list)
    detalle: str = ""
    error: str | None = None
    hechos: int = 0
    total: int = 0


class PanelBusqueda(ctk.CTkToplevel):
    """Ventana emergente de búsqueda con resultados clicables."""

    def __init__(
        self,
        maestro: ctk.CTk,
        ruta_base_datos: str | Path = RUTA_BASE_DATOS,
        consulta_inicial: str = "",
        *,
        al_abrir: Callable[[int, int, int | None], None],
        servicio_busqueda: ServicioBusqueda | None = None,
        servicio_embeddings: ServicioEmbeddings | None = None,
    ) -> None:
        super().__init__(maestro)
        self._maestro = maestro
        self._ruta_base_datos = Path(ruta_base_datos)
        self._al_abrir = al_abrir
        self._servicio_busqueda = servicio_busqueda
        self._servicio_embeddings = servicio_embeddings
        self._modo = MODOS[0]
        self._generacion = 0
        self._id_sondeo: str | None = None
        self._posicionada = False
        self._cerrada = False
        self._progreso_determinado = False
        self._cola: queue.Queue[_Mensaje] = queue.Queue()
        self._ejecutor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="biblia-busqueda"
        )

        self._configurar_ventana()
        self._construir_interfaz()
        if consulta_inicial:
            self._entrada.insert(0, consulta_inicial)

        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind("<Escape>", lambda _evento: self._cerrar())
        self._id_sondeo = self.after(INTERVALO_COLA_MS, self._procesar_cola)
        self.withdraw()

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _configurar_ventana(self) -> None:
        """Aplica título, tamaño, colores y comportamiento modal suave."""
        self.title(f"Búsqueda · {NOMBRE_APP}")
        self.geometry(f"{ANCHO_PANEL}x{ALTO_PANEL}")
        self.minsize(760, 560)
        self.configure(fg_color=TEMA.fondo)
        try:
            self.transient(self._maestro)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _construir_interfaz(self) -> None:
        """Crea cabecera, controles, progreso y lista de resultados."""
        self.grid_rowconfigure(4, weight=1)
        self.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(self, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 8))
        cabecera.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            cabecera,
            text="Buscar en la Biblia",
            font=(TEMA.fuente_titulo, 24, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            cabecera,
            text=(
                "Palabras usa frases y operadores AND / OR / NOT. "
                "Significado busca por similitud semántica."
            ),
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        controles = ctk.CTkFrame(self, fg_color="transparent")
        controles.grid(row=1, column=0, sticky="ew", padx=24, pady=(4, 8))
        controles.grid_columnconfigure(0, weight=1)

        self._entrada = ctk.CTkEntry(
            controles,
            placeholder_text='Ej.: "en el principio" AND luz',
            height=40,
            corner_radius=20,
            border_width=1,
            border_color=TEMA.borde,
            fg_color=TEMA.fondo_secundario,
            text_color=TEMA.texto,
            placeholder_text_color=TEMA.texto_secundario,
            font=(TEMA.fuente_cuerpo, 14),
        )
        self._entrada.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self._entrada.bind(
            "<Return>",
            envolver_callback(
                lambda _evento: self._buscar(),
                descripcion="la búsqueda desde el campo de texto",
            ),
        )

        self._boton_buscar = BotonDorado(
            controles,
            text="Buscar",
            width=110,
            command=self._buscar,
        )
        self._boton_buscar.grid(row=0, column=1, padx=(0, 10))

        self._selector_modo = ctk.CTkSegmentedButton(
            controles,
            values=list(MODOS),
            command=envolver_callback(
                self._cambiar_modo,
                descripcion="el selector de modo de búsqueda",
            ),
            height=38,
            corner_radius=8,
            fg_color=TEMA.fondo_terciario,
            selected_color=TEMA.dorado,
            selected_hover_color=TEMA.dorado_claro,
            unselected_color=TEMA.fondo_terciario,
            unselected_hover_color=TEMA.borde,
            text_color=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 12, "bold"),
        )
        self._selector_modo.grid(row=0, column=2, sticky="e")
        self._selector_modo.set(self._modo)

        self._barra_progreso = ctk.CTkProgressBar(
            self,
            height=8,
            corner_radius=4,
            progress_color=TEMA.dorado,
            fg_color=TEMA.fondo_terciario,
        )
        self._barra_progreso.set(0)
        self._barra_progreso.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 4))
        self._barra_progreso.grid_remove()

        self._estado = ctk.CTkLabel(
            self,
            text="Escribe una consulta y pulsa Buscar.",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._estado.grid(row=3, column=0, sticky="ew", padx=24, pady=(0, 6))

        self._resultados = ctk.CTkScrollableFrame(
            self,
            fg_color=TEMA.fondo,
            corner_radius=0,
            scrollbar_fg_color=TEMA.fondo,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._resultados.grid(row=4, column=0, sticky="nsew", padx=16, pady=(0, 16))
        self._resultados.grid_columnconfigure(0, weight=1)

        self._pie = ctk.CTkFrame(self, fg_color="transparent")
        self._pie.grid(row=5, column=0, sticky="ew", padx=24, pady=(0, 16))
        self._pie.grid_columnconfigure(0, weight=1)
        self._etiqueta_pie = ctk.CTkLabel(
            self._pie,
            text="Haz clic en un resultado para abrir el capítulo.",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._etiqueta_pie.grid(row=0, column=0, sticky="w")
        BotonSecundario(
            self._pie,
            text="Cerrar",
            width=90,
            height=30,
            command=self._cerrar,
        ).grid(row=0, column=1, sticky="e")

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def mostrar(self, consulta: str | None = None) -> None:
        """Muestra el panel, opcionalmente con una consulta precargada."""
        if consulta:
            self._entrada.delete(0, "end")
            self._entrada.insert(0, consulta)
        if not self._posicionada:
            self._posicionada = True
            mostrar_centrada(self, self._maestro, ANCHO_PANEL, ALTO_PANEL)
        else:
            self.deiconify()
        self.lift()
        self.focus_force()
        self._entrada.focus_set()
        self._entrada.icursor("end")

    def cerrar(self) -> None:
        """Cierra el panel y libera el hilo de trabajo."""
        self._cerrada = True
        if self._id_sondeo is not None:
            try:
                self.after_cancel(self._id_sondeo)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_sondeo = None
        self._ejecutor.shutdown(wait=False, cancel_futures=True)
        try:
            self.destroy()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def _cambiar_modo(self, valor: str) -> None:
        """Actualiza el modo de búsqueda seleccionado."""
        self._modo = valor

    def _buscar(self) -> None:
        """Lanza la búsqueda en el hilo de trabajo."""
        consulta = " ".join(self._entrada.get().split())
        if not consulta:
            self._estado.configure(text="Escribe una consulta para buscar.")
            self._entrada.focus_set()
            return

        self._generacion += 1
        generacion = self._generacion
        self._limpiar_resultados()
        self._estado.configure(text="Buscando…")
        self._boton_buscar.configure(state="disabled")
        if self._modo != MODOS[0]:
            self._iniciar_progreso()
        self._ejecutor.submit(self._trabajar, generacion, consulta, self._modo)

    def _trabajar(self, generacion: int, consulta: str, modo: str) -> None:
        """Ejecuta la búsqueda fuera del hilo de Tk."""
        try:
            if modo == MODOS[0]:
                servicio = self._obtener_busqueda()
                resultados = servicio.buscar(
                    consulta, limite=LIMITE_RESULTADOS_BUSQUEDA
                )
                detalle = self._detalle_palabras(servicio, consulta, len(resultados))
            elif modo == MODOS[1]:
                servicio_ia = self._obtener_embeddings()
                resultados = servicio_ia.buscar(
                    consulta,
                    limite=20,
                    progreso=lambda hechos, total: self._cola.put(
                        _Mensaje(
                            generacion,
                            "progreso",
                            hechos=hechos,
                            total=total,
                        )
                    ),
                )
                detalle = f"{len(resultados)} versículos por similitud coseno"
            else:
                resultados, detalle = self._buscar_ambos(generacion, consulta)

            self._cola.put(
                _Mensaje(
                    generacion,
                    "resultados",
                    resultados=resultados,
                    detalle=detalle,
                )
            )
        except (ErrorBusqueda, ErrorEmbeddings) as exc:
            logger.exception("Error controlado durante la búsqueda")
            self._cola.put(
                _Mensaje(generacion, "error", error=str(exc))
            )
        except Exception as exc:  # noqa: BLE001 - se informa en la interfaz
            logger.exception("Error inesperado durante la búsqueda")
            self._cola.put(
                _Mensaje(
                    generacion,
                    "error",
                    error=f"Error inesperado: {exc}",
                )
            )

    def _buscar_ambos(
        self, generacion: int, consulta: str
    ) -> tuple[list[Resultado], str]:
        """Combina palabras y significado, deduplicando por versículo."""
        servicio = self._obtener_busqueda()
        palabras = servicio.buscar(consulta, limite=LIMITE_RESULTADOS_BUSQUEDA)
        maximo = max((resultado.puntuacion for resultado in palabras), default=0.0)
        if maximo > 0:
            palabras = [
                replace(
                    resultado,
                    puntuacion=(resultado.puntuacion / maximo)
                    * PESO_PALABRAS_EN_AMBOS,
                )
                for resultado in palabras
            ]

        servicio_ia = self._obtener_embeddings()
        significado = servicio_ia.buscar(
            consulta,
            limite=20,
            progreso=lambda hechos, total: self._cola.put(
                _Mensaje(
                    generacion,
                    "progreso",
                    hechos=hechos,
                    total=total,
                )
            ),
        )

        combinados: dict[int, Resultado] = {}
        for resultado in significado:
            combinados[resultado.versiculo_id] = resultado
        for resultado in palabras:
            anterior = combinados.get(resultado.versiculo_id)
            if anterior is None:
                combinados[resultado.versiculo_id] = resultado
                continue
            combinados[resultado.versiculo_id] = replace(
                anterior,
                puntuacion=max(anterior.puntuacion, resultado.puntuacion),
                origen="ambos",
                resaltados=anterior.resaltados or resultado.resaltados,
            )

        ordenados = sorted(
            combinados.values(),
            key=lambda resultado: (-resultado.puntuacion, resultado.versiculo_id),
        )[:LIMITE_AMBOS]
        detalle = (
            f"{len(ordenados)} resultados combinados "
            f"({len(significado)} semánticos, {len(palabras)} por palabras)"
        )
        return ordenados, detalle

    def _detalle_palabras(
        self, servicio: ServicioBusqueda, consulta: str, cantidad: int
    ) -> str:
        """Resume la expansión aplicada por el nivel de palabras."""
        try:
            info = servicio.explicar(consulta)
        except Exception:  # noqa: BLE001 - el detalle es opcional
            return f"{cantidad} resultados"
        temas = info.get("temas") or ()
        detalle = f"{cantidad} resultados"
        if temas:
            detalle += " · temas: " + ", ".join(str(tema) for tema in temas)
        return detalle

    def _obtener_busqueda(self) -> ServicioBusqueda:
        """Devuelve el servicio FTS, creándolo si hace falta."""
        if self._servicio_busqueda is None:
            self._servicio_busqueda = ServicioBusqueda(self._ruta_base_datos)
        return self._servicio_busqueda

    def _obtener_embeddings(self) -> ServicioEmbeddings:
        """Devuelve el servicio de embeddings, creándolo si hace falta."""
        if self._servicio_embeddings is None:
            self._servicio_embeddings = ServicioEmbeddings(self._ruta_base_datos)
        return self._servicio_embeddings

    # ------------------------------------------------------------------
    # Cola y resultados
    # ------------------------------------------------------------------

    def _procesar_cola(self) -> None:
        """Recoge mensajes del hilo de trabajo desde el hilo de Tk."""
        if self._cerrada:
            return
        try:
            while True:
                mensaje = self._cola.get_nowait()
                if mensaje.generacion != self._generacion:
                    continue
                if mensaje.tipo == "progreso":
                    self._actualizar_progreso(mensaje.hechos, mensaje.total)
                elif mensaje.tipo == "resultados":
                    self._mostrar_resultados(mensaje.resultados, mensaje.detalle)
                    self._finalizar()
                elif mensaje.tipo == "error":
                    self._mostrar_error(mensaje.error or "Error desconocido")
                    self._finalizar()
        except queue.Empty:
            # No hay mensajes nuevos en este ciclo.
            pass
        finally:
            if not self._cerrada:
                self._id_sondeo = self.after(
                    INTERVALO_COLA_MS, self._procesar_cola
                )

    def _iniciar_progreso(self) -> None:
        """Muestra una barra indeterminada mientras arranca el cálculo."""
        self._progreso_determinado = False
        self._barra_progreso.grid()
        self._barra_progreso.configure(mode="indeterminate")
        self._barra_progreso.start()
        self._estado.configure(
            text="Preparando el modelo de significado…"
        )

    def _actualizar_progreso(self, hechos: int, total: int) -> None:
        """Convierte la barra en determinada y refleja el avance."""
        if total <= 0:
            return
        if not self._progreso_determinado:
            self._barra_progreso.stop()
            self._barra_progreso.configure(mode="determinate")
            self._progreso_determinado = True
        self._barra_progreso.set(min(1.0, max(0.0, hechos / total)))
        self._estado.configure(
            text=f"Calculando embeddings de los versículos… {hechos}/{total}"
        )

    def _detener_progreso(self) -> None:
        """Oculta la barra de progreso."""
        try:
            self._barra_progreso.stop()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        self._progreso_determinado = False
        self._barra_progreso.grid_remove()

    def _finalizar(self) -> None:
        """Restaura los controles al terminar una búsqueda."""
        self._detener_progreso()
        self._boton_buscar.configure(state="normal")

    def _limpiar_resultados(self) -> None:
        """Elimina las tarjetas de resultados anteriores."""
        for hijo in self._resultados.winfo_children():
            hijo.destroy()

    def _mostrar_resultados(
        self, resultados: list[Resultado], detalle: str
    ) -> None:
        """Pinta las tarjetas de resultados."""
        self._limpiar_resultados()
        if not resultados:
            self._estado.configure(
                text=detalle or "No se encontraron resultados."
            )
            ctk.CTkLabel(
                self._resultados,
                text=(
                    "No se encontraron resultados.\n"
                    "Prueba con otras palabras o con el modo Significado (IA)."
                ),
                font=(TEMA.fuente_cuerpo, 13),
                text_color=TEMA.texto_secundario,
                justify="left",
            ).grid(row=0, column=0, sticky="w", padx=12, pady=24)
            return

        self._estado.configure(text=detalle)
        for indice, resultado in enumerate(resultados):
            self._crear_tarjeta(indice, resultado)

    def _crear_tarjeta(self, indice: int, resultado: Resultado) -> None:
        """Crea una tarjeta clicable con referencia, texto y puntuación."""
        tarjeta = ctk.CTkFrame(
            self._resultados,
            fg_color=TEMA.superficie,
            border_width=1,
            border_color=TEMA.borde,
            corner_radius=10,
        )
        tarjeta.grid(row=indice, column=0, sticky="ew", padx=6, pady=5)
        tarjeta.grid_columnconfigure(0, weight=1)

        referencia = ctk.CTkLabel(
            tarjeta,
            text=resultado.referencia,
            font=(TEMA.fuente_cuerpo, 13, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
            cursor="hand2",
        )
        referencia.grid(row=0, column=0, sticky="w", padx=14, pady=(10, 2))

        puntuacion = ctk.CTkLabel(
            tarjeta,
            text=self._texto_puntuacion(resultado),
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="e",
            cursor="hand2",
        )
        puntuacion.grid(row=0, column=1, sticky="e", padx=14, pady=(10, 2))

        alto = max(2, min(6, len(resultado.texto) // 70 + 1))
        texto = tk.Text(
            tarjeta,
            height=alto,
            wrap="word",
            bg=TEMA.superficie,
            fg=TEMA.texto,
            insertbackground=TEMA.texto,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            font=(TEMA.fuente_lectura, 12),
            padx=0,
            pady=0,
            cursor="hand2",
        )
        texto.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14, pady=(0, 12))
        texto.insert("1.0", resultado.texto)
        texto.tag_configure(
            "resaltado",
            background=TEMA.dorado_oscuro,
            foreground=TEMA.texto,
        )
        for inicio, fin in resultado.resaltados:
            texto.tag_add(
                "resaltado",
                f"1.0+{inicio}c",
                f"1.0+{fin}c",
            )
        texto.configure(state="disabled")

        for widget in (tarjeta, referencia, puntuacion, texto):
            widget.bind(
                "<Button-1>",
                lambda _evento, elegido=resultado: self._abrir(elegido),
            )
        tarjeta.bind(
            "<Enter>",
            lambda _evento, marco=tarjeta: marco.configure(
                border_color=TEMA.dorado_oscuro
            ),
        )
        tarjeta.bind(
            "<Leave>",
            lambda _evento, marco=tarjeta: marco.configure(
                border_color=TEMA.borde
            ),
        )

    @staticmethod
    def _texto_puntuacion(resultado: Resultado) -> str:
        """Formatea la puntuación según el origen del resultado."""
        if resultado.origen == "significado":
            return f"Similitud {resultado.puntuacion:.3f}"
        if resultado.origen == "ambos":
            return f"Mixta {resultado.puntuacion:.3f}"
        return f"Relevancia {resultado.puntuacion:.2f}"

    def _mostrar_error(self, mensaje: str) -> None:
        """Muestra un error de búsqueda en el panel."""
        self._estado.configure(text="No se pudo completar la búsqueda.")
        self._limpiar_resultados()
        ctk.CTkLabel(
            self._resultados,
            text=mensaje,
            font=(TEMA.fuente_cuerpo, 12),
            text_color=TEMA.error,
            justify="left",
            wraplength=760,
        ).grid(row=0, column=0, sticky="w", padx=12, pady=24)

    def _abrir(self, resultado: Resultado) -> None:
        """Abre el capítulo del resultado en la ventana principal."""
        try:
            self._al_abrir(
                resultado.libro_id,
                resultado.capitulo,
                resultado.numero,
            )
        except Exception:  # noqa: BLE001 - se registra y se informa
            logger.exception("No se pudo abrir %s", resultado.referencia)
            self._estado.configure(
                text=f"No se pudo abrir {resultado.referencia}."
            )
            return
        self._cerrar()

    def _cerrar(self) -> None:
        """Oculta el panel sin destruirlo para poder reutilizarlo."""
        if self._cerrada:
            return
        self.withdraw()
