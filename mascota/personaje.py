"""Mascota animada de BibliaPro: un libro antiguo con ojos y boca.

El personaje se dibuja únicamente con formas de Tkinter sobre un ``Canvas``.
Toda la animación se programa con ``after`` y un solo bucle a un máximo de 30
cuadros por segundo, de modo que la ventana principal nunca se bloquea.

La lógica de tiempos y estados que no necesita Tkinter se expone como funciones
y clases puras (``CicloParpadeo``, ``duracion_habla``, ``normalizar_estado``)
para poder probarla sin abrir una ventana.
"""

from __future__ import annotations

import math
import random
import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Final

from mascota.dialogos import (
    FraseBiblica,
    saludo_para_hora,
    seleccionar_frase,
    seleccionar_reaccion,
)
from ui.errores import envolver_callback
from ui.tema import TEMA

# ---------------------------------------------------------------------------
# Tiempos y estados
# ---------------------------------------------------------------------------

FPS_MAXIMO: Final[int] = 30
INTERVALO_FOTOGRAMA_MS: Final[int] = 34
INTERVALO_LETRA_MS: Final[int] = 38

DURACION_PARPADEO: Final[float] = 0.16
INTERVALO_PARPADEO_MIN: Final[float] = 2.5
INTERVALO_PARPADEO_MAX: Final[float] = 6.5

DURACION_HABLA_MINIMA: Final[float] = 1.2
DURACION_HABLA_MAXIMA: Final[float] = 8.0
SEGUNDOS_POR_LETRA: Final[float] = 0.045

AMPLITUD_FLOTACION: Final[float] = 4.0
PERIODO_FLOTACION: Final[float] = 3.2
IMPULSO_CLIC: Final[float] = -10.0

ANCHO_MASCOTA: Final[int] = 270
ALTO_MASCOTA: Final[int] = 300
ANCHO_GLOBO: Final[int] = 232

ESTADOS: Final[tuple[str, ...]] = (
    "feliz",
    "sorprendido",
    "pensativo",
    "orando",
)

COLOR_SOMBRA: Final[str] = "#07121F"
COLOR_CUBIERTA: Final[str] = "#C9A23C"
COLOR_CUBIERTA_BORDE: Final[str] = "#F0D77B"
COLOR_LOMO: Final[str] = "#8F6B1E"
COLOR_LOMO_BORDE: Final[str] = "#B8912F"
COLOR_PAGINAS: Final[str] = "#F3E7C8"
COLOR_PAGINAS_BORDE: Final[str] = "#D6C292"
COLOR_TINTA: Final[str] = "#2A2118"
COLOR_BOCA: Final[str] = "#5A2A2A"


def normalizar_estado(estado: str) -> str:
    """Valida y normaliza el nombre de un estado de ánimo.

    Raises:
        ValueError: Si el estado no es uno de ``ESTADOS``.
    """
    limpio = str(estado).strip().lower()
    if limpio not in ESTADOS:
        raise ValueError(
            f"Estado desconocido: {estado!r}. Usa uno de {ESTADOS}."
        )
    return limpio


def programar_parpadeo(
    generador: random.Random | None = None,
    *,
    minimo: float = INTERVALO_PARPADEO_MIN,
    maximo: float = INTERVALO_PARPADEO_MAX,
) -> float:
    """Devuelve el tiempo hasta el siguiente parpadeo.

    Raises:
        ValueError: Si el rango de intervalos no es válido.
    """
    if minimo <= 0 or maximo < minimo:
        raise ValueError("El rango de parpadeo no es válido.")
    return (generador or random.Random()).uniform(minimo, maximo)


def duracion_habla(
    texto: str,
    *,
    segundos_por_letra: float = SEGUNDOS_POR_LETRA,
    minimo: float = DURACION_HABLA_MINIMA,
    maximo: float = DURACION_HABLA_MAXIMA,
) -> float:
    """Calcula cuánto debe moverse la boca según la longitud del texto.

    El resultado se mantiene entre ``minimo`` y ``maximo`` para que una frase
    muy corta no parpadee la boca de inmediato y un versículo largo no deje la
    animación activa demasiado tiempo.
    """
    if segundos_por_letra <= 0 or minimo <= 0 or maximo < minimo:
        raise ValueError("Los tiempos de habla no son válidos.")
    return min(maximo, max(minimo, len(texto) * segundos_por_letra))


@dataclass(slots=True)
class CicloParpadeo:
    """Temporizador de parpadeos con intervalos aleatorios.

    ``actualizar(ahora)`` devuelve si los ojos deben estar cerrados en ese
    instante. La clase no depende de Tkinter y se puede probar con tiempos
    simulados.
    """

    duracion: float = DURACION_PARPADEO
    intervalo_min: float = INTERVALO_PARPADEO_MIN
    intervalo_max: float = INTERVALO_PARPADEO_MAX
    generador: random.Random = field(default_factory=random.Random)
    siguiente: float = field(init=False, default=0.0)
    fin: float = field(init=False, default=0.0)
    parpadeando: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        """Valida la configuración y programa el primer parpadeo."""
        if self.duracion <= 0:
            raise ValueError("La duración del parpadeo debe ser positiva.")
        self.siguiente = programar_parpadeo(
            self.generador,
            minimo=self.intervalo_min,
            maximo=self.intervalo_max,
        )

    def actualizar(self, ahora: float) -> bool:
        """Avanza el temporizador y devuelve si hay parpadeo activo."""
        if self.parpadeando:
            if ahora >= self.fin:
                self.parpadeando = False
                self.siguiente = ahora + programar_parpadeo(
                    self.generador,
                    minimo=self.intervalo_min,
                    maximo=self.intervalo_max,
                )
        elif ahora >= self.siguiente:
            self.parpadeando = True
            self.fin = ahora + self.duracion
        return self.parpadeando

    def reiniciar(self, ahora: float) -> None:
        """Cierra los ojos y vuelve a programar el siguiente parpadeo."""
        self.parpadeando = False
        self.siguiente = ahora + programar_parpadeo(
            self.generador,
            minimo=self.intervalo_min,
            maximo=self.intervalo_max,
        )


class Mascota(tk.Canvas):
    """Libro animado que acompaña la lectura bíblica."""

    def __init__(
        self,
        maestro: tk.Misc,
        *,
        ancho: int = ANCHO_MASCOTA,
        alto: int = ALTO_MASCOTA,
        generador: random.Random | None = None,
        al_pedir_versiculo: (
            Callable[[], tuple[str, str] | FraseBiblica | None] | None
        ) = None,
        al_ocultar: Callable[[], None] | None = None,
    ) -> None:
        """Crea el lienzo de la mascota.

        Args:
            maestro: Ventana o marco que contiene la mascota.
            ancho: Ancho del lienzo en píxeles.
            alto: Alto del lienzo en píxeles.
            generador: Generador aleatorio para frases y parpadeos.
            al_pedir_versiculo: Acción que devuelve el versículo del día.
            al_ocultar: Acción que se ejecuta al ocultar la mascota desde el
                menú contextual.
        """
        super().__init__(
            maestro,
            width=ancho,
            height=alto,
            bg=TEMA.fondo,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._ancho = ancho
        self._alto = alto
        self._generador = generador or random.Random()
        self._al_pedir_versiculo = al_pedir_versiculo
        self._al_ocultar = al_ocultar

        self._estado = "feliz"
        self._ciclo_parpadeo = CicloParpadeo(generador=self._generador)
        self._inicio = time.monotonic()
        self._ultimo = self._inicio
        self._id_animacion: str | None = None
        self._activa = False

        self._offset_flotacion = 0.0
        self._impulso = 0.0
        self._fase_boca = 0.0
        self._hablando = False
        self._tiempo_habla_restante = 0.0

        self._texto_objetivo = ""
        self._texto_visible = ""
        self._referencia = ""
        self._indice_letra = 0
        self._acumulador_letra = 0.0
        self._tiempo_globo_restante = 0.0

        self._menu = tk.Menu(self, tearoff=0)
        self._configurar_menu()

        self.bind("<Button-1>", self._al_hacer_clic)
        self.bind("<Button-3>", self._al_clic_derecho)
        self.bind("<Button-2>", self._al_clic_derecho)
        self.bind("<Enter>", lambda _evento: self.configure(cursor="hand2"))

        self._dibujar()

    # ------------------------------------------------------------------
    # API pública
    # ------------------------------------------------------------------

    @property
    def estado(self) -> str:
        """Estado de ánimo actual."""
        return self._estado

    @property
    def parpadeando(self) -> bool:
        """Indica si los ojos están cerrados por un parpadeo."""
        return self._ciclo_parpadeo.parpadeando

    @property
    def hablando(self) -> bool:
        """Indica si la boca se está animando."""
        return self._hablando

    @property
    def texto_visible(self) -> str:
        """Parte del texto que ya se escribió en el globo."""
        return self._texto_visible

    def iniciar(self) -> None:
        """Arranca el bucle de animación a un máximo de 30 fps."""
        if self._activa:
            return
        self._activa = True
        self._ultimo = time.monotonic()
        self._id_animacion = self.after(
            INTERVALO_FOTOGRAMA_MS, self._animar
        )

    def detener(self) -> None:
        """Detiene el bucle de animación y cancela el ``after`` pendiente."""
        self._activa = False
        if self._id_animacion is not None:
            try:
                self.after_cancel(self._id_animacion)
            except tk.TclError:
                # La ventana o el widget ya no está disponible.
                pass
            self._id_animacion = None

    def mostrar(self) -> None:
        """Coloca la mascota en la esquina inferior derecha y la anima."""
        self.place(
            relx=1.0,
            rely=1.0,
            anchor="se",
            x=-26,
            y=-48,
        )
        tk.Misc.lift(self)
        self.iniciar()

    def ocultar(self) -> None:
        """Oculta la mascota y detiene su animación."""
        self.detener()
        try:
            self.place_forget()
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def establecer_estado(self, estado: str) -> None:
        """Cambia el estado de ánimo y redibuja el personaje."""
        self._estado = normalizar_estado(estado)
        self._dibujar()

    def mostrar_frase(self, texto: str, referencia: str = "") -> None:
        """Muestra una frase con escritura letra por letra y mueve la boca."""
        limpio = " ".join(str(texto).split())
        if not limpio:
            return
        self._texto_objetivo = limpio
        self._texto_visible = ""
        self._referencia = " ".join(str(referencia).split())
        self._indice_letra = 0
        self._acumulador_letra = 0.0
        self._tiempo_globo_restante = max(
            4.0, len(limpio) * 0.075 + 2.5
        )
        self._hablando = True
        self._tiempo_habla_restante = duracion_habla(limpio)
        self._fase_boca = 0.0
        self._dibujar()

    def mostrar_versiculo(self, versiculo: Any) -> None:
        """Muestra un objeto con atributos ``texto`` y ``referencia``."""
        self.mostrar_frase(
            str(getattr(versiculo, "texto", "")),
            str(getattr(versiculo, "referencia", "")),
        )
        self.establecer_estado("feliz")

    def saludar(self) -> None:
        """Muestra un saludo según la hora y una frase bíblica."""
        frase = seleccionar_frase(self._generador)
        saludo = saludo_para_hora(datetime.now().hour)
        self.establecer_estado("feliz")
        self.mostrar_frase(f"{saludo}. {frase.texto}", frase.referencia)

    def reaccionar(self) -> None:
        """Responde a un clic con un pequeño salto, otra cara y una frase."""
        indice = ESTADOS.index(self._estado)
        self.establecer_estado(ESTADOS[(indice + 1) % len(ESTADOS)])
        self._impulso = IMPULSO_CLIC
        self.mostrar_frase(seleccionar_reaccion(self._generador))

    def ocultar_globo(self) -> None:
        """Cierra el globo de texto sin detener la animación."""
        self._texto_objetivo = ""
        self._texto_visible = ""
        self._referencia = ""
        self._hablando = False
        self._dibujar()

    # ------------------------------------------------------------------
    # Menú contextual
    # ------------------------------------------------------------------

    def _configurar_menu(self) -> None:
        """Crea el menú con el versículo del día y la opción de ocultar."""
        self._menu.configure(
            bg=TEMA.fondo_secundario,
            fg=TEMA.texto,
            activebackground=TEMA.dorado,
            activeforeground=TEMA.texto_sobre_dorado,
            borderwidth=0,
            font=(TEMA.fuente_cuerpo, 11),
        )
        self._menu.add_command(
            label="📖  Versículo del día",
            command=envolver_callback(
                self._pedir_versiculo,
                descripcion="el versículo del día de la mascota",
            ),
        )
        self._menu.add_command(
            label="💬  Otra frase",
            command=envolver_callback(
                self.reaccionar,
                descripcion="la frase de la mascota",
            ),
        )
        self._menu.add_separator()
        self._menu.add_command(
            label="🙈  Ocultar mascota",
            command=envolver_callback(
                self._ocultar_desde_menu,
                descripcion="ocultar la mascota",
            ),
        )

    def _al_clic_derecho(self, evento: tk.Event[Any]) -> str:
        """Abre el menú contextual junto al cursor."""
        try:
            self._menu.tk_popup(evento.x_root, evento.y_root)
        finally:
            self._menu.grab_release()
        return "break"

    def _al_hacer_clic(self, _evento: tk.Event[Any]) -> None:
        """Reacciona a un clic izquierdo sobre el personaje."""
        self.reaccionar()

    def _pedir_versiculo(self) -> None:
        """Pide el versículo del día y lo muestra en el globo."""
        if self._al_pedir_versiculo is None:
            frase = seleccionar_frase(self._generador)
            self.mostrar_frase(frase.texto, frase.referencia)
            return
        try:
            resultado = self._al_pedir_versiculo()
        except Exception:  # noqa: BLE001 - la mascota no debe romper la app
            resultado = None
        if isinstance(resultado, FraseBiblica):
            self.mostrar_frase(resultado.texto, resultado.referencia)
        elif isinstance(resultado, tuple) and len(resultado) == 2:
            self.mostrar_frase(str(resultado[0]), str(resultado[1]))
        else:
            frase = seleccionar_frase(self._generador)
            self.mostrar_frase(frase.texto, frase.referencia)
        self.establecer_estado("feliz")

    def _ocultar_desde_menu(self) -> None:
        """Oculta la mascota y avisa a la ventana principal."""
        self.ocultar()
        if self._al_ocultar is not None:
            self._al_ocultar()

    # ------------------------------------------------------------------
    # Animación
    # ------------------------------------------------------------------

    def _animar(self) -> None:
        """Actualiza flotación, parpadeo, boca y escritura; se reprograma."""
        self._id_animacion = None
        if not self._activa:
            return
        ahora = time.monotonic()
        delta = min(0.1, max(0.0, ahora - self._ultimo))
        self._ultimo = ahora

        self._offset_flotacion = math.sin(
            (ahora - self._inicio) * 2.0 * math.pi / PERIODO_FLOTACION
        ) * AMPLITUD_FLOTACION

        if self._impulso < 0.0:
            self._impulso = min(0.0, self._impulso + 70.0 * delta)

        if self._estado != "orando":
            self._ciclo_parpadeo.actualizar(ahora)

        if self._hablando:
            self._tiempo_habla_restante -= delta
            self._fase_boca += delta * 9.0
            if self._tiempo_habla_restante <= 0.0:
                self._hablando = False

        self._actualizar_texto(delta)
        self._dibujar()

        if self._activa:
            self._id_animacion = self.after(
                INTERVALO_FOTOGRAMA_MS, self._animar
            )

    def _actualizar_texto(self, delta: float) -> None:
        """Escribe la frase letra por letra y cierra el globo al terminar."""
        if self._indice_letra < len(self._texto_objetivo):
            self._acumulador_letra += delta
            intervalo = INTERVALO_LETRA_MS / 1000.0
            while (
                self._acumulador_letra >= intervalo
                and self._indice_letra < len(self._texto_objetivo)
            ):
                self._acumulador_letra -= intervalo
                self._indice_letra += 1
            self._texto_visible = self._texto_objetivo[: self._indice_letra]
            return

        if self._texto_visible:
            self._tiempo_globo_restante -= delta
            if self._tiempo_globo_restante <= 0.0:
                self.ocultar_globo()

    # ------------------------------------------------------------------
    # Dibujo
    # ------------------------------------------------------------------

    def _dibujar(self) -> None:
        """Borra y redibuja el globo y el libro con sus gestos."""
        try:
            self.delete("mascota")
        except tk.TclError:
            return

        if self._texto_visible:
            self._dibujar_globo()

        dy = self._offset_flotacion + self._impulso
        self._dibujar_libro(dy)

    def _dibujar_globo(self) -> None:
        """Dibuja el globo de texto y lo coloca sobre el libro."""
        centro_x = self._ancho / 2
        texto = self.create_text(
            centro_x,
            16,
            text=self._texto_visible,
            anchor="n",
            width=ANCHO_GLOBO - 26,
            fill=TEMA.texto,
            font=(TEMA.fuente_cuerpo, 11),
            justify="left",
            tags=("mascota", "globo_texto"),
        )
        x0, y0, x1, y1 = self.bbox(texto) or (16, 16, self._ancho - 16, 40)
        if self._referencia:
            referencia = self.create_text(
                centro_x,
                y1 + 3,
                text=self._referencia,
                anchor="n",
                width=ANCHO_GLOBO - 26,
                fill=TEMA.dorado_claro,
                font=(TEMA.fuente_lectura, 9, "italic"),
                justify="center",
                tags=("mascota", "globo_ref"),
            )
            caja = self.bbox(referencia)
            if caja is not None:
                y1 = caja[3]

        margen = 11
        izquierda = max(6, x0 - margen)
        derecha = min(self._ancho - 6, x1 + margen)
        arriba = max(4, y0 - margen)
        abajo = y1 + margen
        centro_globo = (izquierda + derecha) / 2

        self.create_polygon(
            centro_globo - 9,
            abajo - 1,
            centro_globo + 9,
            abajo - 1,
            centro_globo + 2,
            abajo + 13,
            fill=TEMA.fondo_secundario,
            outline=TEMA.borde,
            width=1,
            tags=("mascota", "globo_fondo"),
        )
        self.create_rectangle(
            izquierda,
            arriba,
            derecha,
            abajo,
            fill=TEMA.fondo_secundario,
            outline=TEMA.borde,
            width=1,
            tags=("mascota", "globo_fondo"),
        )
        try:
            self.tag_lower("globo_fondo", "globo_texto")
        except tk.TclError:
            # La ventana o el widget ya no está disponible.
            pass

    def _dibujar_libro(self, dy: float) -> None:
        """Dibuja el libro, la sombra, los ojos, las cejas y la boca."""
        centro_x = self._ancho / 2
        base = self._alto - 18
        sombra = max(34.0, 58.0 - abs(dy) * 1.5)
        self.create_oval(
            centro_x - sombra,
            base - 8,
            centro_x + sombra,
            base + 8,
            fill=COLOR_SOMBRA,
            outline="",
            tags=("mascota", "sombra"),
        )

        x0 = centro_x - 68
        x1 = centro_x + 68
        y0 = base - 94 + dy
        y1 = base + dy

        # Cubierta trasera y páginas del borde derecho.
        self.create_rectangle(
            x0,
            y0,
            x1,
            y1,
            fill="#7C5B18",
            outline="#5B4210",
            width=1,
            tags=("mascota", "libro"),
        )
        self.create_rectangle(
            x0 + 108,
            y0 + 5,
            x1 - 3,
            y1 - 5,
            fill=COLOR_PAGINAS,
            outline=COLOR_PAGINAS_BORDE,
            width=1,
            tags=("mascota", "libro"),
        )
        for indice in range(9):
            y = y0 + 10 + indice * 8
            self.create_line(
                x0 + 110,
                y,
                x1 - 5,
                y,
                fill=COLOR_PAGINAS_BORDE,
                width=1,
                tags=("mascota", "libro"),
            )
        self.create_rectangle(
            x0 + 4,
            y1 - 13,
            x1 - 3,
            y1 - 4,
            fill="#EADCB8",
            outline=COLOR_PAGINAS_BORDE,
            width=1,
            tags=("mascota", "libro"),
        )

        # Cubierta delantera y lomo.
        self.create_rectangle(
            x0,
            y0,
            x0 + 110,
            y1 - 4,
            fill=COLOR_CUBIERTA,
            outline=COLOR_CUBIERTA_BORDE,
            width=2,
            tags=("mascota", "libro"),
        )
        self.create_rectangle(
            x0,
            y0,
            x0 + 14,
            y1 - 4,
            fill=COLOR_LOMO,
            outline=COLOR_LOMO_BORDE,
            width=1,
            tags=("mascota", "libro"),
        )
        for y in (y0 + 12, y0 + 30, y1 - 18):
            self.create_line(
                x0 + 2,
                y,
                x0 + 12,
                y,
                fill=COLOR_CUBIERTA_BORDE,
                width=2,
                tags=("mascota", "libro"),
            )
        self.create_rectangle(
            x0 + 22,
            y0 + 10,
            x0 + 102,
            y1 - 14,
            outline="#E8CB73",
            width=1,
            tags=("mascota", "libro"),
        )
        self.create_polygon(
            centro_x - 6,
            y0 + 15,
            centro_x - 1,
            y0 + 20,
            centro_x - 6,
            y0 + 25,
            centro_x - 11,
            y0 + 20,
            fill=COLOR_CUBIERTA_BORDE,
            outline="",
            tags=("mascota", "libro"),
        )

        ojo_y = y0 + 43
        boca_y = y0 + 69
        self._dibujar_ojos(centro_x - 6, ojo_y)
        self._dibujar_boca(centro_x - 6, boca_y)

    def _dibujar_ojos(self, centro_x: float, centro_y: float) -> None:
        """Dibuja los ojos y las cejas según el estado y el parpadeo."""
        separacion = 22
        ojos = (centro_x - separacion, centro_x + separacion)
        cerrado = self._estado == "orando" or self._ciclo_parpadeo.parpadeando
        sorprendido = self._estado == "sorprendido"
        pensativo = self._estado == "pensativo"

        for indice, ojo_x in enumerate(ojos):
            if cerrado:
                if self._estado == "orando":
                    self.create_arc(
                        ojo_x - 9,
                        centro_y - 5,
                        ojo_x + 9,
                        centro_y + 5,
                        start=200,
                        extent=140,
                        style="arc",
                        outline=COLOR_TINTA,
                        width=2,
                        tags=("mascota", "ojos"),
                    )
                else:
                    self.create_line(
                        ojo_x - 8,
                        centro_y,
                        ojo_x + 8,
                        centro_y,
                        fill=COLOR_TINTA,
                        width=2,
                        capstyle="round",
                        tags=("mascota", "ojos"),
                    )
            else:
                ancho = 12 if sorprendido else 9
                alto = 14 if sorprendido else 11
                self.create_oval(
                    ojo_x - ancho,
                    centro_y - alto,
                    ojo_x + ancho,
                    centro_y + alto,
                    fill="#FFFDF4",
                    outline=COLOR_TINTA,
                    width=1,
                    tags=("mascota", "ojos"),
                )
                desplazamiento_x = 3 if pensativo else 0
                desplazamiento_y = -3 if pensativo else 1
                radio = 3 if sorprendido else 4
                pupila_x = ojo_x + desplazamiento_x
                pupila_y = centro_y + desplazamiento_y
                self.create_oval(
                    pupila_x - radio,
                    pupila_y - radio,
                    pupila_x + radio,
                    pupila_y + radio,
                    fill=COLOR_TINTA,
                    outline="",
                    tags=("mascota", "ojos"),
                )
                self.create_oval(
                    pupila_x - radio / 2,
                    pupila_y - radio / 2 - 1,
                    pupila_x,
                    pupila_y,
                    fill="#FFFFFF",
                    outline="",
                    tags=("mascota", "ojos"),
                )

            self._dibujar_ceja(ojo_x, centro_y - 20, indice, sorprendido, pensativo)

    def _dibujar_ceja(
        self,
        ojo_x: float,
        y: float,
        indice: int,
        sorprendido: bool,
        pensativo: bool,
    ) -> None:
        """Dibuja una ceja con la inclinación adecuada al estado."""
        if self._estado == "orando":
            if indice == 0:
                inicio = (ojo_x - 9, y + 4)
                fin = (ojo_x + 7, y - 3)
            else:
                inicio = (ojo_x - 9, y - 3)
                fin = (ojo_x + 7, y + 4)
        elif sorprendido:
            self.create_arc(
                ojo_x - 10,
                y - 5,
                ojo_x + 10,
                y + 8,
                start=20,
                extent=140,
                style="arc",
                outline=COLOR_TINTA,
                width=2,
                tags=("mascota", "cejas"),
            )
            return
        elif pensativo and indice == 0:
            inicio = (ojo_x - 9, y - 4)
            fin = (ojo_x + 8, y + 1)
        elif pensativo:
            inicio = (ojo_x - 9, y + 2)
            fin = (ojo_x + 8, y - 4)
        else:
            inicio = (ojo_x - 8, y + 1)
            fin = (ojo_x + 8, y + 1)
        self.create_line(
            *inicio,
            *fin,
            fill=COLOR_TINTA,
            width=2,
            capstyle="round",
            tags=("mascota", "cejas"),
        )

    def _dibujar_boca(self, centro_x: float, centro_y: float) -> None:
        """Dibuja la boca; mientras habla, abre y cierra con un ritmo."""
        if self._hablando:
            alto = 3.0 + 5.0 * abs(math.sin(self._fase_boca))
            self.create_oval(
                centro_x - 10,
                centro_y - alto,
                centro_x + 10,
                centro_y + alto,
                fill=COLOR_BOCA,
                outline=COLOR_TINTA,
                width=1,
                tags=("mascota", "boca"),
            )
            return

        if self._estado == "sorprendido":
            self.create_oval(
                centro_x - 6,
                centro_y - 8,
                centro_x + 6,
                centro_y + 8,
                fill=COLOR_BOCA,
                outline=COLOR_TINTA,
                width=1,
                tags=("mascota", "boca"),
            )
        elif self._estado == "pensativo":
            self.create_line(
                centro_x - 8,
                centro_y,
                centro_x + 6,
                centro_y + 2,
                fill=COLOR_TINTA,
                width=2,
                capstyle="round",
                tags=("mascota", "boca"),
            )
        elif self._estado == "orando":
            self.create_oval(
                centro_x - 4,
                centro_y - 3,
                centro_x + 4,
                centro_y + 3,
                fill=COLOR_BOCA,
                outline=COLOR_TINTA,
                width=1,
                tags=("mascota", "boca"),
            )
        else:
            self.create_arc(
                centro_x - 15,
                centro_y - 8,
                centro_x + 15,
                centro_y + 9,
                start=200,
                extent=140,
                style="arc",
                outline=COLOR_TINTA,
                width=2,
                tags=("mascota", "boca"),
            )


__all__ = [
    "ALTO_MASCOTA",
    "ANCHO_MASCOTA",
    "CicloParpadeo",
    "DURACION_PARPADEO",
    "ESTADOS",
    "FPS_MAXIMO",
    "INTERVALO_FOTOGRAMA_MS",
    "INTERVALO_PARPADEO_MAX",
    "INTERVALO_PARPADEO_MIN",
    "Mascota",
    "duracion_habla",
    "normalizar_estado",
    "programar_parpadeo",
]
