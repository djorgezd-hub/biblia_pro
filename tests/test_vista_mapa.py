"""Pruebas del redibujado incremental de la vista de mapas.

Estas pruebas no abren una ventana de Tk: usan un lienzo falso que registra
las operaciones del Canvas. Así se comprueba que el fondo se genera una sola
vez por tamaño y que cambiar de etapa reutiliza los marcadores existentes.
"""

from __future__ import annotations

from typing import Any

import pytest

from mapas.geografia import DatosMapa, TransformacionMapa, cargar_datos
from ui import vista_mapa
from ui.vista_mapa import VistaMapa


class LienzoFalso:
    """Lienzo mínimo que imita las operaciones usadas por ``VistaMapa``."""

    def __init__(self) -> None:
        self._siguiente = 1
        self._items: dict[int, list[float]] = {}
        self._tags: dict[int, set[str]] = {}
        self._config: dict[int, dict[str, Any]] = {}
        self.llamadas: list[tuple[str, tuple[float, ...], dict[str, Any]]] = []

    def _crear(
        self, tipo: str, coords: tuple[float, ...], opciones: dict[str, Any]
    ) -> int:
        item = self._siguiente
        self._siguiente += 1
        tags = opciones.get("tags", ())
        if isinstance(tags, str):
            tags = (tags,)
        self._items[item] = [float(valor) for valor in coords]
        self._tags[item] = set(tags)
        self._config[item] = dict(opciones)
        self.llamadas.append((tipo, coords, dict(opciones)))
        return item

    def create_rectangle(self, *coords: float, **opciones: Any) -> int:
        return self._crear("rectangle", coords, opciones)

    def create_polygon(self, *coords: float, **opciones: Any) -> int:
        return self._crear("polygon", coords, opciones)

    def create_oval(self, *coords: float, **opciones: Any) -> int:
        return self._crear("oval", coords, opciones)

    def create_line(self, *coords: float, **opciones: Any) -> int:
        return self._crear("line", coords, opciones)

    def create_text(self, *coords: float, **opciones: Any) -> int:
        return self._crear("text", coords, opciones)

    def create_image(self, *coords: float, **opciones: Any) -> int:
        return self._crear("image", coords, opciones)

    def delete(self, *objetivos: int | str) -> None:
        for objetivo in objetivos:
            if isinstance(objetivo, int):
                items = {objetivo} if objetivo in self._items else set()
            else:
                items = {
                    item
                    for item, tags in self._tags.items()
                    if objetivo in tags
                }
            for item in items:
                self._items.pop(item, None)
                self._tags.pop(item, None)
                self._config.pop(item, None)

    def addtag_withtag(self, nuevo: str, objetivo: int | str) -> None:
        for item in self.find_withtag(objetivo):
            self._tags[item].add(nuevo)

    def dtag(self, objetivo: int | str, etiqueta: str) -> None:
        for item in self.find_withtag(objetivo):
            self._tags[item].discard(etiqueta)

    def find_withtag(self, objetivo: int | str) -> tuple[int, ...]:
        if isinstance(objetivo, int):
            return (objetivo,) if objetivo in self._items else ()
        return tuple(
            item
            for item, tags in self._tags.items()
            if objetivo in tags
        )

    def tag_bind(self, _objetivo: int | str, _evento: str, _funcion: Any) -> None:
        return None

    def tag_lower(self, _objetivo: int | str, _debajo: int | str | None = None) -> None:
        return None

    def tag_raise(self, _objetivo: int | str) -> None:
        return None

    def itemconfigure(self, item: int, **opciones: Any) -> None:
        self._config.setdefault(item, {}).update(opciones)

    def coords(self, item: int, *coords: float) -> list[float]:
        if coords:
            self._items[item] = [float(valor) for valor in coords]
        return list(self._items.get(item, []))

    def move(self, objetivo: int | str, dx: float, dy: float) -> None:
        for item in self.find_withtag(objetivo):
            valores = self._items[item]
            for indice in range(0, len(valores), 2):
                valores[indice] += dx
                valores[indice + 1] += dy

    def scale(
        self,
        objetivo: int | str,
        origen_x: float,
        origen_y: float,
        factor_x: float,
        factor_y: float,
    ) -> None:
        for item in self.find_withtag(objetivo):
            valores = self._items[item]
            for indice in range(0, len(valores), 2):
                valores[indice] = (
                    (valores[indice] - origen_x) * factor_x + origen_x
                )
                valores[indice + 1] = (
                    (valores[indice + 1] - origen_y) * factor_y + origen_y
                )

    def configure(self, **_opciones: Any) -> None:
        return None

    def total_creados(self) -> int:
        return self._siguiente - 1


class WidgetFalso:
    """Sustituto de las etiquetas y controles de la interfaz."""

    def __init__(self) -> None:
        self.opciones: dict[str, Any] = {}

    def configure(self, **opciones: Any) -> None:
        self.opciones.update(opciones)

    def set(self, valor: Any) -> None:
        self.opciones["valor"] = valor

    def winfo_children(self) -> list[Any]:
        return []

    def destroy(self) -> None:
        return None

    def grid(self, **_opciones: Any) -> None:
        return None

    def grid_remove(self) -> None:
        return None


class ProgramadorFalso:
    """Sustituto de ``after``/``after_cancel`` que conserva lo pendiente."""

    def __init__(self) -> None:
        self._siguiente = 1
        self.pendientes: dict[str, tuple[int, Any, tuple[Any, ...]]] = {}

    def after(self, ms: int, funcion: Any = None, *args: Any) -> str:
        ident = f"after-{self._siguiente}"
        self._siguiente += 1
        self.pendientes[ident] = (ms, funcion, args)
        return ident

    def after_cancel(self, ident: str) -> None:
        self.pendientes.pop(ident, None)

    def ejecutar(self, ident: str) -> None:
        _, funcion, args = self.pendientes.pop(ident)
        if funcion is not None:
            funcion(*args)

    def nombres(self, nombre: str) -> list[str]:
        """Devuelve los identificadores cuyo callback tiene ese nombre."""
        return [
            ident
            for ident, (_, funcion, _) in self.pendientes.items()
            if getattr(funcion, "__name__", "") == nombre
        ]


def _vista_falsa(datos: DatosMapa) -> VistaMapa:
    """Crea una vista sin ventana, con lienzo y controles falsos."""
    vista = object.__new__(VistaMapa)
    vista._lienzo = LienzoFalso()
    vista._transformacion = TransformacionMapa(ancho=1000, alto=1200)
    vista._datos = datos
    vista._indice_etapa = 0
    vista._lugar_seleccionado = None
    vista._items_lugar = {}
    vista._coords_lugar = {}
    vista._estilos_lugar = {}
    vista._items_ruta = None
    vista._item_seleccion = None
    vista._hover_id = None
    vista._detalle_cache = None
    vista._botones_lugar = []
    vista._ids_botones_lugar = []
    vista._textos_botones_lugar = []
    vista._fondo_original = None
    vista._fondo_photo = None
    vista._cache_fondo = None
    vista._fondo_clave = None
    vista._escala_dibujada = None
    vista._desplazamiento_dibujado = (0.0, 0.0)
    vista._grilla_desplazada = False
    vista._etiquetas_grilla_lon = []
    vista._etiquetas_grilla_lat = []
    vista._cerrada = False
    vista._id_redibujo = None
    vista._id_animacion = None
    vista._id_reanudacion = None
    vista._id_reproduccion = None
    vista._id_fin_etapa = None
    vista._id_carga = None
    vista._generacion_carga = 0
    vista._cargando = False
    vista._animacion = None
    vista._reproduciendo = False
    vista._actualizando_slider = False
    vista._arrastrando = False
    vista._movido = False
    vista._ultimo_punto = (0, 0)
    vista._aviso_accion = "ocultar"
    vista._boton_reproducir = WidgetFalso()
    for nombre in (
        "_slider",
        "_contador",
        "_etiqueta_etapa",
        "_nombre_etapa",
        "_pasaje_etapa",
        "_descripcion_etapa",
        "_nombre_lugar",
        "_pasaje_lugar",
        "_region_lugar",
        "_descripcion_lugar",
        "_coordenadas",
        "_estado",
    ):
        setattr(vista, nombre, WidgetFalso())
    vista._reconstruir_lugares_etapa = lambda: None
    return vista


@pytest.fixture(scope="module")
def datos() -> DatosMapa:
    """Datos reales del proyecto, cargados una sola vez."""
    return cargar_datos()


def test_intervalo_de_redibujo_es_de_50_ms() -> None:
    """El zoom y el arrastre no pueden redibujar más de una vez cada 50 ms."""
    assert vista_mapa.INTERVALO_REDIBUJO_MS == 50


def test_fondo_esquematico_se_genera_una_sola_vez(
    monkeypatch: pytest.MonkeyPatch, datos: DatosMapa
) -> None:
    """El fondo se crea al primer dibujo y se reutiliza en los siguientes."""
    vista = _vista_falsa(datos)
    llamadas: list[int] = []
    original = VistaMapa._dibujar_fondo_generado

    def contar(self: VistaMapa) -> None:
        llamadas.append(1)
        original(self)

    monkeypatch.setattr(VistaMapa, "_dibujar_fondo_generado", contar)

    vista._redibujar()
    vista._redibujar()
    vista._actualizar_etapa(1, animar=False)

    assert len(llamadas) == 1

    vista._transformacion.redimensionar(800, 900)
    vista._redibujar()

    assert len(llamadas) == 2


def test_cambiar_etapa_reutiliza_los_marcadores(datos: DatosMapa) -> None:
    """Cambiar de etapa no vuelve a crear los marcadores del lienzo."""
    vista = _vista_falsa(datos)
    vista._actualizar_etapa(0, animar=False)
    creados = vista._lienzo.total_creados()
    items = dict(vista._items_lugar)

    vista._actualizar_etapa(1, animar=False)

    assert vista._lienzo.total_creados() == creados
    assert vista._items_lugar == items
    assert len(vista._lienzo.find_withtag("marcador")) == 2 * len(
        datos.lugares
    )


def test_seleccionar_lugar_no_recrea_el_lienzo(datos: DatosMapa) -> None:
    """Elegir un lugar solo actualiza el marcador y el anillo de selección."""
    vista = _vista_falsa(datos)
    vista._actualizar_etapa(0, animar=False)
    creados = vista._lienzo.total_creados()
    vista._lienzo.llamadas.clear()

    vista._seleccionar_lugar("jerusalen")

    assert vista._lienzo.total_creados() == creados
    tipos = {tipo for tipo, _, _ in vista._lienzo.llamadas}
    assert "rectangle" not in tipos
    assert "polygon" not in tipos
    assert "line" not in tipos


def test_cerrar_cancela_todos_los_after_pendientes(
    datos: DatosMapa, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Al cerrar la vista no queda ningún after de animación, carga o dibujo."""
    vista = _vista_falsa(datos)
    cancelados: list[str] = []
    monkeypatch.setattr(vista, "after_cancel", cancelados.append)
    monkeypatch.setattr(vista, "destroy", lambda: None)
    vista._id_redibujo = "redibujo"
    vista._id_animacion = "animacion"
    vista._id_reproduccion = "reproduccion"
    vista._id_carga = "carga"

    vista.cerrar()

    assert set(cancelados) == {
        "redibujo",
        "animacion",
        "reproduccion",
        "carga",
    }
    assert vista._id_redibujo is None
    assert vista._id_animacion is None
    assert vista._id_reproduccion is None
    assert vista._id_carga is None
    assert vista._cerrada is True


def test_seleccionar_durante_animacion_no_duplica_afters(
    datos: DatosMapa, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Seleccionar un lugar pausa y reanuda la animación sin duplicarla."""
    vista = _vista_falsa(datos)
    programador = ProgramadorFalso()
    monkeypatch.setattr(vista, "after", programador.after)
    monkeypatch.setattr(vista, "after_cancel", programador.after_cancel)
    redibujos: list[int] = []
    monkeypatch.setattr(vista, "_redibujar", lambda: redibujos.append(1))
    vista._reproduciendo = True

    vista._actualizar_etapa(0, animar=True)
    pasos = programador.nombres("_paso_animacion")
    assert len(pasos) == 1
    id_paso = pasos[0]

    vista._seleccionar_lugar("nazaret")

    assert id_paso not in programador.pendientes
    assert vista._id_animacion is None
    reanudaciones = programador.nombres("_reanudar_animacion")
    assert len(reanudaciones) == 1
    assert vista._id_reanudacion == reanudaciones[0]

    programador.ejecutar(reanudaciones[0])

    pasos = programador.nombres("_paso_animacion")
    assert len(pasos) == 1
    assert vista._id_animacion == pasos[0]
    assert vista._id_reanudacion is None
    assert redibujos == []


def test_paso_de_reproduccion_no_redibuja_ni_regenera_fondo(
    datos: DatosMapa, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Avanzar la reproducción solo mueve la ruta y los marcadores."""
    vista = _vista_falsa(datos)
    programador = ProgramadorFalso()
    monkeypatch.setattr(vista, "after", programador.after)
    monkeypatch.setattr(vista, "after_cancel", programador.after_cancel)
    vista._reproduciendo = True
    vista._actualizar_etapa(0, animar=False)

    redibujos: list[int] = []
    fondos: list[int] = []
    detalles: list[int] = []
    monkeypatch.setattr(vista, "_redibujar", lambda: redibujos.append(1))
    monkeypatch.setattr(
        VistaMapa,
        "_dibujar_fondo_generado",
        lambda self: fondos.append(1),
    )
    monkeypatch.setattr(
        vista, "_actualizar_detalle", lambda: detalles.append(1)
    )
    creados = vista._lienzo.total_creados()
    vista._lienzo.llamadas.clear()

    vista._avanzar_reproduccion()

    assert redibujos == []
    assert fondos == []
    assert detalles == []
    assert vista._lienzo.total_creados() == creados
    tipos = {tipo for tipo, _, _ in vista._lienzo.llamadas}
    assert "polygon" not in tipos
    assert vista._indice_etapa == 1
    assert len(programador.nombres("_paso_animacion")) == 1
    assert vista._id_reproduccion is not None

    # El panel se actualiza una sola vez, al final de la etapa.
    assert programador.nombres("_finalizar_etapa_reproduccion") == []
    vista._programar_fin_etapa()
    fin = programador.nombres("_finalizar_etapa_reproduccion")
    assert len(fin) == 1
    programador.ejecutar(fin[0])
    assert len(detalles) == 1


def test_hover_solo_cambia_el_marcador_sin_redibujar(
    datos: DatosMapa, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pasar el ratón no redibuja ni reconstruye: solo usa itemconfigure."""
    vista = _vista_falsa(datos)
    vista._actualizar_etapa(0, animar=False)

    redibujos: list[int] = []
    fondos: list[int] = []
    reconstrucciones: list[int] = []
    monkeypatch.setattr(vista, "_redibujar", lambda: redibujos.append(1))
    monkeypatch.setattr(
        VistaMapa, "_dibujar_fondo_generado", lambda self: fondos.append(1)
    )
    monkeypatch.setattr(
        vista,
        "_actualizar_marcadores",
        lambda ids=None: reconstrucciones.append(1),
    )

    configuraciones: list[tuple[int, dict[str, Any]]] = []
    itemconfigure_original = vista._lienzo.itemconfigure

    def itemconfigure_contado(item: int, **opciones: Any) -> None:
        configuraciones.append((item, opciones))
        itemconfigure_original(item, **opciones)

    monkeypatch.setattr(
        vista._lienzo, "itemconfigure", itemconfigure_contado
    )

    creados = vista._lienzo.total_creados()
    oval, _texto = vista._items_lugar["nazaret"]
    relleno_original = vista._lienzo._config[oval]["fill"]

    # Varios eventos repetidos sobre el mismo marcador.
    for _ in range(6):
        vista._al_entrar("nazaret")

    assert vista._hover_id == "nazaret"
    assert vista._lienzo._config[oval]["fill"] == vista_mapa.TEMA.dorado_claro

    # Al entrar en otro lugar se restaura el anterior con itemconfigure.
    vista._al_entrar("belen")
    assert vista._hover_id == "belen"
    assert vista._lienzo._config[oval]["fill"] == relleno_original

    vista._al_salir("belen")
    assert vista._hover_id is None

    assert redibujos == []
    assert fondos == []
    assert reconstrucciones == []
    assert vista._lienzo.total_creados() == creados
    # 2 itemconfigure por resaltado/restauración efectivos, no por evento.
    assert len(configuraciones) == 8

