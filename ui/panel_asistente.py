"""Panel de chat del asistente bíblico.

La ventana reúne las tres acciones del asistente: explicar el pasaje, sugerir
temas relacionados y responder preguntas. Las llamadas a la API se ejecutan en
un hilo secundario y los resultados vuelven al hilo de Tk mediante una cola,
igual que el resto de paneles de la aplicación.

Si falta la clave en ``.env`` o en ``GEMINI_API_KEY``, el panel muestra un aviso
claro y desactiva los controles sin cerrar la aplicación.
"""

from __future__ import annotations

import logging
import queue
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import customtkinter as ctk

from ai.asistente import AVISO_ESTUDIO, AsistenteBiblico, ErrorAsistente
from config import NOMBRE_APP, RUTA_BASE_DATOS
from ui.componentes import BotonDorado, BotonSecundario, mostrar_centrada
from ui.errores import envolver_callback
from ui.tema import TEMA

logger = logging.getLogger(__name__)

INTERVALO_COLA_MS: Final[int] = 40
ANCHO_PANEL: Final[int] = 760
ALTO_PANEL: Final[int] = 760
ANCHO_MENSAJE: Final[int] = 560


@dataclass(slots=True)
class _Mensaje:
    """Mensaje enviado desde el hilo del asistente al hilo de Tk."""

    generacion: int
    tipo: str
    texto: str = ""
    error: str | None = None
    desde_cache: bool = False


class PanelAsistente(ctk.CTkToplevel):
    """Ventana de chat con el asistente de estudio."""

    def __init__(
        self,
        maestro: ctk.CTk,
        ruta_base_datos: str | Path = RUTA_BASE_DATOS,
        referencia: str = "",
        texto: str = "",
        *,
        asistente: AsistenteBiblico | None = None,
    ) -> None:
        """Crea el panel del asistente.

        Args:
            maestro: Ventana principal.
            ruta_base_datos: Base de datos usada para la caché de explicaciones.
            referencia: Referencia del pasaje actual.
            texto: Texto del pasaje actual.
            asistente: Asistente ya construido. Se usa en pruebas y permite
                inyectar una API simulada.
        """
        super().__init__(maestro)
        self._maestro = maestro
        self._referencia = referencia.strip()
        self._texto = texto.strip()
        self._asistente = asistente or AsistenteBiblico(
            ruta_base_datos=ruta_base_datos
        )
        self._generacion = 0
        self._id_sondeo: str | None = None
        self._posicionada = False
        self._cerrada = False
        self._ocupado = False
        self._cola: queue.Queue[_Mensaje] = queue.Queue()
        self._ejecutor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="biblia-asistente"
        )

        self._configurar_ventana()
        self._construir_interfaz()
        self._actualizar_contexto()
        self._comprobar_disponibilidad()

        self.protocol("WM_DELETE_WINDOW", self._cerrar)
        self.bind("<Escape>", lambda _evento: self._cerrar())
        self._id_sondeo = self.after(INTERVALO_COLA_MS, self._procesar_cola)
        self.withdraw()

    # ------------------------------------------------------------------
    # Construcción
    # ------------------------------------------------------------------

    def _configurar_ventana(self) -> None:
        """Aplica título, tamaño y colores."""
        self.title(f"Asistente bíblico · {NOMBRE_APP}")
        self.geometry(f"{ANCHO_PANEL}x{ALTO_PANEL}")
        self.minsize(620, 560)
        self.configure(fg_color=TEMA.fondo)
        try:
            self.transient(self._maestro)
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _construir_interfaz(self) -> None:
        """Crea cabecera, chat, acciones y caja de preguntas."""
        self.grid_rowconfigure(3, weight=1)
        self.grid_columnconfigure(0, weight=1)

        cabecera = ctk.CTkFrame(self, fg_color="transparent")
        cabecera.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 6))
        cabecera.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            cabecera,
            text="Asistente bíblico",
            font=(TEMA.fuente_titulo, 24, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            cabecera,
            text="Explicaciones, temas y preguntas sobre el pasaje.",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.texto_secundario,
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self._banner = ctk.CTkLabel(
            self,
            text="",
            font=(TEMA.fuente_cuerpo, 11),
            text_color=TEMA.advertencia,
            justify="left",
            anchor="w",
            wraplength=ANCHO_PANEL - 56,
        )
        self._banner.grid(row=1, column=0, sticky="ew", padx=24, pady=(2, 4))
        self._banner.grid_remove()

        contexto = ctk.CTkFrame(
            self,
            fg_color=TEMA.fondo_secundario,
            corner_radius=10,
            border_width=1,
            border_color=TEMA.borde,
        )
        contexto.grid(row=2, column=0, sticky="ew", padx=24, pady=(2, 8))
        contexto.grid_columnconfigure(0, weight=1)

        self._etiqueta_referencia = ctk.CTkLabel(
            contexto,
            text="",
            font=(TEMA.fuente_cuerpo, 12, "bold"),
            text_color=TEMA.dorado,
            anchor="w",
        )
        self._etiqueta_referencia.grid(
            row=0, column=0, sticky="ew", padx=14, pady=(10, 2)
        )

        self._vista_texto = ctk.CTkLabel(
            contexto,
            text="",
            font=(TEMA.fuente_lectura, 13),
            text_color=TEMA.texto,
            justify="left",
            anchor="w",
            wraplength=ANCHO_PANEL - 76,
        )
        self._vista_texto.grid(
            row=1, column=0, sticky="ew", padx=14, pady=(0, 10)
        )

        self._chat = ctk.CTkScrollableFrame(
            self,
            fg_color=TEMA.fondo,
            corner_radius=0,
            scrollbar_fg_color=TEMA.fondo,
            scrollbar_button_color=TEMA.borde,
            scrollbar_button_hover_color=TEMA.dorado_oscuro,
        )
        self._chat.grid(row=3, column=0, sticky="nsew", padx=16, pady=(0, 6))
        self._chat.grid_columnconfigure(0, weight=1)

        acciones = ctk.CTkFrame(self, fg_color="transparent")
        acciones.grid(row=4, column=0, sticky="ew", padx=24, pady=(0, 6))
        acciones.grid_columnconfigure(0, weight=1)
        acciones.grid_columnconfigure(1, weight=1)

        self._boton_explicar = BotonDorado(
            acciones,
            text="Explicar pasaje",
            height=34,
            command=lambda: self._ejecutar("explicar"),
        )
        self._boton_explicar.grid(
            row=0, column=0, sticky="ew", padx=(0, 4)
        )
        self._boton_temas = BotonSecundario(
            acciones,
            text="Temas relacionados",
            height=34,
            command=lambda: self._ejecutar("temas"),
        )
        self._boton_temas.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        pregunta = ctk.CTkFrame(self, fg_color="transparent")
        pregunta.grid(row=5, column=0, sticky="ew", padx=24, pady=(0, 6))
        pregunta.grid_columnconfigure(0, weight=1)

        self._entrada = ctk.CTkEntry(
            pregunta,
            placeholder_text="Escribe una pregunta sobre el pasaje…",
            height=38,
            corner_radius=19,
            border_color=TEMA.borde,
            fg_color=TEMA.fondo_secundario,
            text_color=TEMA.texto,
            placeholder_text_color=TEMA.texto_secundario,
            font=(TEMA.fuente_cuerpo, 13),
        )
        self._entrada.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._entrada.bind(
            "<Return>",
            envolver_callback(
                lambda _evento: self._ejecutar("pregunta"),
                descripcion="la pregunta al asistente",
            ),
        )

        self._boton_enviar = BotonDorado(
            pregunta,
            text="Enviar",
            width=90,
            command=lambda: self._ejecutar("pregunta"),
        )
        self._boton_enviar.grid(row=0, column=1)

        estado = ctk.CTkFrame(self, fg_color="transparent")
        estado.grid(row=6, column=0, sticky="ew", padx=24, pady=(0, 2))
        estado.grid_columnconfigure(0, weight=1)

        self._barra = ctk.CTkProgressBar(
            estado,
            height=6,
            corner_radius=3,
            progress_color=TEMA.dorado,
            fg_color=TEMA.fondo_terciario,
        )
        self._barra.set(0)
        self._barra.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        self._barra.grid_remove()

        self._estado = ctk.CTkLabel(
            estado,
            text="",
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            anchor="w",
        )
        self._estado.grid(row=1, column=0, sticky="ew")

        ctk.CTkLabel(
            self,
            text=AVISO_ESTUDIO,
            font=(TEMA.fuente_cuerpo, 10),
            text_color=TEMA.texto_secundario,
            justify="left",
            anchor="w",
            wraplength=ANCHO_PANEL - 48,
        ).grid(row=7, column=0, sticky="ew", padx=24, pady=(0, 14))

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    def mostrar(
        self,
        referencia: str | None = None,
        texto: str | None = None,
    ) -> None:
        """Muestra el panel, actualizando el pasaje si se indica."""
        if referencia is not None or texto is not None:
            nueva_referencia = (
                referencia if referencia is not None else self._referencia
            ).strip()
            nuevo_texto = (
                texto if texto is not None else self._texto
            ).strip()
            cambio = (
                nueva_referencia != self._referencia
                or nuevo_texto != self._texto
            )
            self._referencia = nueva_referencia
            self._texto = nuevo_texto
            self._actualizar_contexto()
            if cambio:
                self._generacion += 1
                if self._ocupado:
                    self._finalizar_carga()
                self._limpiar_chat()
                self._mensaje_inicial()
            elif not self._chat.winfo_children():
                self._mensaje_inicial()

        if not self._posicionada:
            self._posicionada = True
            mostrar_centrada(self, self._maestro, ANCHO_PANEL, ALTO_PANEL)
        else:
            self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass
        if self._asistente.disponible:
            self._entrada.focus_set()
        self._comprobar_disponibilidad()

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
    # Contexto y disponibilidad
    # ------------------------------------------------------------------

    def _actualizar_contexto(self) -> None:
        """Actualiza la referencia y el texto mostrados en la cabecera."""
        referencia = self._referencia or "Pasaje sin referencia"
        self._etiqueta_referencia.configure(text=referencia)
        resumen = self._texto
        if len(resumen) > 420:
            resumen = resumen[:417].rstrip() + "…"
        self._vista_texto.configure(
            text=resumen or "No hay texto disponible para este pasaje."
        )

    def _comprobar_disponibilidad(self) -> None:
        """Activa o desactiva los controles según la clave configurada."""
        if self._asistente.disponible:
            self._banner.grid_remove()
            self._boton_explicar.configure(state="normal")
            self._boton_temas.configure(state="normal")
            self._entrada.configure(state="normal")
            self._boton_enviar.configure(state="normal")
            self._estado.configure(
                text="Listo. Elige una acción o escribe una pregunta."
            )
            return

        self._banner.configure(text=self._asistente.mensaje_disponibilidad)
        self._banner.grid()
        self._boton_explicar.configure(state="disabled")
        self._boton_temas.configure(state="disabled")
        self._entrada.configure(state="disabled")
        self._boton_enviar.configure(state="disabled")
        self._estado.configure(text="Asistente desactivado.")

    # ------------------------------------------------------------------
    # Acciones y trabajo en segundo plano
    # ------------------------------------------------------------------

    def _ejecutar(self, tipo: str) -> None:
        """Lanza una acción del asistente en el hilo de trabajo."""
        if self._ocupado:
            return
        if not self._asistente.disponible:
            self._agregar_mensaje(
                "sistema", self._asistente.mensaje_disponibilidad, error=True
            )
            return

        pregunta = ""
        if tipo == "pregunta":
            pregunta = " ".join(self._entrada.get().split())
            if not pregunta:
                self._estado.configure(text="Escribe una pregunta primero.")
                self._entrada.focus_set()
                return
            self._agregar_mensaje("usuario", pregunta)
            self._entrada.delete(0, "end")

        self._generacion += 1
        generacion = self._generacion
        etiquetas = {
            "explicar": "Preparando la explicación…",
            "temas": "Buscando temas relacionados…",
            "pregunta": "Pensando la respuesta…",
        }
        self._iniciar_carga(etiquetas.get(tipo, "Consultando…"))
        self._ejecutor.submit(
            self._trabajar, generacion, tipo, pregunta
        )

    def _trabajar(self, generacion: int, tipo: str, pregunta: str) -> None:
        """Ejecuta la llamada a la API fuera del hilo de Tk."""
        try:
            if tipo == "explicar":
                respuesta = self._asistente.explicar_pasaje(
                    self._referencia, self._texto
                )
                mensaje = _Mensaje(
                    generacion,
                    "asistente",
                    texto=respuesta.texto,
                    desde_cache=respuesta.desde_cache,
                )
            elif tipo == "temas":
                datos = self._asistente.sugerir_temas(self._texto)
                temas = ", ".join(str(tema) for tema in datos.get("temas", []))
                palabras = ", ".join(
                    str(palabra) for palabra in datos.get("palabras", [])
                )
                texto = (
                    f"Temas: {temas}\n\n"
                    f"Palabras relacionadas: {palabras}\n\n"
                    f"{datos.get('aviso', AVISO_ESTUDIO)}"
                )
                mensaje = _Mensaje(generacion, "asistente", texto=texto)
            else:
                contexto = f"{self._referencia}\n{self._texto}"
                respuesta = self._asistente.responder_pregunta(
                    pregunta, contexto
                )
                mensaje = _Mensaje(
                    generacion, "asistente", texto=respuesta.texto
                )
            self._cola.put(mensaje)
        except ErrorAsistente as exc:
            logger.exception("Error controlado del asistente")
            self._cola.put(
                _Mensaje(generacion, "error", error=str(exc))
            )
        except Exception as exc:  # noqa: BLE001 - nunca cerrar la aplicación
            logger.exception("Error inesperado del asistente")
            self._cola.put(
                _Mensaje(
                    generacion,
                    "error",
                    error=f"Error inesperado del asistente: {exc}",
                )
            )

    def _procesar_cola(self) -> None:
        """Recoge los mensajes del hilo de trabajo en el hilo de Tk."""
        if self._cerrada:
            return
        try:
            while True:
                mensaje = self._cola.get_nowait()
                if mensaje.generacion != self._generacion:
                    continue
                if mensaje.tipo == "error":
                    self._agregar_mensaje(
                        "sistema",
                        mensaje.error or "Error desconocido.",
                        error=True,
                    )
                else:
                    self._agregar_mensaje(
                        "asistente",
                        mensaje.texto,
                        desde_cache=mensaje.desde_cache,
                    )
                self._finalizar_carga()
        except queue.Empty:
            # No hay mensajes nuevos en este ciclo.
            pass
        finally:
            if not self._cerrada:
                self._id_sondeo = self.after(
                    INTERVALO_COLA_MS, self._procesar_cola
                )

    # ------------------------------------------------------------------
    # Carga y chat
    # ------------------------------------------------------------------

    def _iniciar_carga(self, texto: str) -> None:
        """Muestra el indicador de carga y bloquea las acciones."""
        self._ocupado = True
        self._barra.grid()
        self._barra.start()
        self._estado.configure(text=texto)
        self._boton_explicar.configure(state="disabled")
        self._boton_temas.configure(state="disabled")
        self._boton_enviar.configure(state="disabled")
        self._entrada.configure(state="disabled")

    def _finalizar_carga(self) -> None:
        """Oculta el indicador y restaura los controles."""
        self._ocupado = False
        try:
            self._barra.stop()
        except Exception:  # noqa: BLE001 - la ventana pudo cerrarse
            # La ventana pudo cerrarse durante la operación.
            pass
        self._barra.grid_remove()
        self._estado.configure(text="")
        if self._asistente.disponible:
            self._boton_explicar.configure(state="normal")
            self._boton_temas.configure(state="normal")
            self._boton_enviar.configure(state="normal")
            self._entrada.configure(state="normal")

    def _limpiar_chat(self) -> None:
        """Elimina los mensajes anteriores del chat."""
        for hijo in self._chat.winfo_children():
            hijo.destroy()

    def _mensaje_inicial(self) -> None:
        """Añade una presentación breve al abrir un pasaje."""
        referencia = self._referencia or "este pasaje"
        self._agregar_mensaje(
            "asistente",
            f"Puedo explicarte {referencia}, proponerte temas relacionados o "
            "responder tus preguntas. Elige una acción para comenzar.",
        )
        if not self._asistente.disponible:
            self._agregar_mensaje(
                "sistema", self._asistente.mensaje_disponibilidad, error=True
            )

    def _agregar_mensaje(
        self,
        rol: str,
        texto: str,
        *,
        error: bool = False,
        desde_cache: bool = False,
    ) -> None:
        """Añade un mensaje al chat con el estilo correspondiente."""
        colores = {
            "usuario": (TEMA.fondo_terciario, TEMA.texto, "Tú"),
            "asistente": (TEMA.superficie, TEMA.texto, "Asistente"),
            "sistema": (TEMA.fondo_secundario, TEMA.error, "Aviso"),
        }
        fondo, color, etiqueta = colores.get(
            rol, (TEMA.superficie, TEMA.texto, rol.title())
        )
        if error:
            color = TEMA.error
        if desde_cache:
            etiqueta += " · desde caché"

        marco = ctk.CTkFrame(
            self._chat,
            fg_color=fondo,
            corner_radius=10,
            border_width=1,
            border_color=TEMA.error if error else TEMA.borde,
        )
        marco.grid(sticky="ew", padx=8, pady=4)
        marco.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            marco,
            text=etiqueta,
            font=(TEMA.fuente_cuerpo, 10, "bold"),
            text_color=TEMA.dorado if rol == "asistente" else color,
            anchor="w",
        ).grid(row=0, column=0, sticky="ew", padx=12, pady=(8, 2))

        ctk.CTkLabel(
            marco,
            text=texto,
            font=(TEMA.fuente_cuerpo, 12),
            text_color=color,
            justify="left",
            anchor="w",
            wraplength=ANCHO_MENSAJE,
        ).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))

        try:
            self._chat.update_idletasks()
            self._chat._parent_canvas.yview_moveto(1.0)
        except Exception:  # noqa: BLE001 - el desplazamiento es opcional
            # La ventana pudo cerrarse durante la operación.
            pass

    # ------------------------------------------------------------------
    # Cierre
    # ------------------------------------------------------------------

    def _cerrar(self) -> None:
        """Cierra la ventana desde el botón o la tecla Escape."""
        self.cerrar()


__all__ = ["PanelAsistente"]
