"""Pruebas de los datos geográficos y de la conversión a píxeles del mapa."""

from __future__ import annotations

import pytest

from mapas.geografia import (
    LIMITES_ISRAEL,
    ErrorMapas,
    Etapa,
    Limites,
    TransformacionMapa,
    cargar_datos,
    proyectar_coordenadas,
    seleccionar_lugares_por_etapa,
    seleccionar_ruta_por_etapa,
)

NOMBRES_REQUERIDOS = {
    "Belén",
    "Nazaret",
    "Capernaum",
    "Caná",
    "Betania",
    "Jerusalén",
    "Getsemaní",
    "Río Jordán",
    "Mar de Galilea",
    "Cesarea de Filipo",
    "Jericó",
    "Emaús",
}

ETAPAS_ESPERADAS = [
    "nacimiento",
    "bautismo",
    "ministerio_galilea",
    "camino_jerusalen",
    "pasion",
    "resurreccion",
]


@pytest.fixture(scope="module")
def datos():
    """Datos reales del proyecto, cargados una sola vez."""
    return cargar_datos()


def test_hay_al_menos_cuarenta_lugares(datos) -> None:
    """El archivo debe cubrir una muestra amplia de la geografía bíblica."""
    assert len(datos.lugares) >= 40
    assert len(set(datos.lugares)) == len(datos.lugares)


def test_lugares_requeridos(datos) -> None:
    """Los doce lugares solicitados deben estar presentes."""
    nombres = {lugar.nombre for lugar in datos.lugares.values()}
    assert NOMBRES_REQUERIDOS <= nombres


def test_lugares_con_datos_completos_y_dentro_del_mapa(datos) -> None:
    """Cada lugar tiene referencia, descripción y coordenadas utilizables."""
    for lugar in datos.lugares.values():
        assert lugar.nombre
        assert lugar.pasaje
        assert lugar.descripcion
        assert datos.limites.lat_min <= lugar.latitud <= datos.limites.lat_max
        assert datos.limites.lon_min <= lugar.longitud <= datos.limites.lon_max


def test_etapas_en_orden_cronologico(datos) -> None:
    """Las seis etapas de la vida de Jesús aparecen en orden."""
    assert [etapa.id for etapa in datos.etapas] == ETAPAS_ESPERADAS
    assert [etapa.orden for etapa in datos.etapas] == list(
        range(1, len(ETAPAS_ESPERADAS) + 1)
    )
    for etapa in datos.etapas:
        assert etapa.nombre
        assert etapa.descripcion
        assert etapa.lugares
        assert etapa.ruta
        assert set(etapa.lugares) <= set(datos.lugares)
        assert set(etapa.ruta) <= set(datos.lugares)


def test_proyeccion_de_esquinas_y_centro() -> None:
    """La proyección equirectangular respeta los bordes y el centro."""
    limites = Limites(lat_min=30.0, lat_max=34.0, lon_min=34.0, lon_max=36.0)
    assert proyectar_coordenadas(34.0, 34.0, 200, 400, limites) == pytest.approx(
        (0.0, 0.0)
    )
    assert proyectar_coordenadas(30.0, 36.0, 200, 400, limites) == pytest.approx(
        (200.0, 400.0)
    )
    assert proyectar_coordenadas(32.0, 35.0, 200, 400, limites) == pytest.approx(
        (100.0, 200.0)
    )


def test_proyeccion_de_lugares_conocidos(datos) -> None:
    """Belén queda al sur y al oeste de Jerusalén en el lienzo."""
    belen = datos.lugares["belen"]
    jerusalen = datos.lugares["jerusalen"]
    x_belen, y_belen = proyectar_coordenadas(
        belen.latitud, belen.longitud, 1000, 1200, datos.limites
    )
    x_jerusalen, y_jerusalen = proyectar_coordenadas(
        jerusalen.latitud, jerusalen.longitud, 1000, 1200, datos.limites
    )
    assert x_belen < x_jerusalen
    assert y_belen > y_jerusalen


def test_proyeccion_rechaza_tamanos_invalidos() -> None:
    """Un lienzo sin superficie no se puede proyectar."""
    with pytest.raises(ValueError):
        proyectar_coordenadas(31.0, 35.0, 0, 100)
    with pytest.raises(ValueError):
        proyectar_coordenadas(31.0, 35.0, 100, -1)


def test_limites_invalidos() -> None:
    """Los límites deben describir un rectángulo positivo."""
    with pytest.raises(ValueError):
        Limites(lat_min=33.0, lat_max=31.0, lon_min=34.0, lon_max=36.0)
    with pytest.raises(ValueError):
        Limites(lat_min=30.0, lat_max=33.0, lon_min=36.0, lon_max=34.0)


def test_zoom_mantiene_el_punto_bajo_el_cursor() -> None:
    """Al acercar, el punto geográfico bajo el cursor no se mueve."""
    transformacion = TransformacionMapa(ancho=1000, alto=800)
    antes = transformacion.a_mundo(500, 400)
    transformacion.zoom(500, 400, 2.0)
    despues = transformacion.a_mundo(500, 400)
    assert transformacion.escala == pytest.approx(2.0)
    assert despues == pytest.approx(antes)


def test_zoom_y_arrastre_se_limitan_al_mapa() -> None:
    """El desplazamiento no deja huecos vacíos alrededor del mapa."""
    transformacion = TransformacionMapa(ancho=1000, alto=800)
    transformacion.zoom(500, 400, 2.0)
    transformacion.arrastrar(10_000, 10_000)
    assert transformacion.desplazamiento_x == pytest.approx(0.0)
    assert transformacion.desplazamiento_y == pytest.approx(0.0)

    transformacion.arrastrar(-10_000, -10_000)
    assert transformacion.desplazamiento_x == pytest.approx(-1000.0)
    assert transformacion.desplazamiento_y == pytest.approx(-800.0)

    transformacion.restablecer()
    assert transformacion.escala == pytest.approx(1.0)
    assert transformacion.desplazamiento_x == pytest.approx(0.0)
    assert transformacion.desplazamiento_y == pytest.approx(0.0)


def test_seleccionar_lugares_por_etapa(datos) -> None:
    """La etapa devuelve sus lugares en el orden definido en el JSON."""
    etapa = next(
        etapa
        for etapa in datos.etapas
        if etapa.id == "ministerio_galilea"
    )
    seleccionados = seleccionar_lugares_por_etapa(etapa, datos.lugares)

    assert [lugar.id for lugar in seleccionados] == list(etapa.lugares)
    nombres = {lugar.nombre for lugar in seleccionados}
    assert {"Capernaum", "Nazaret", "Mar de Galilea", "Caná"} <= nombres


def test_seleccionar_ruta_por_etapa(datos) -> None:
    """El recorrido conserva el orden de sus paradas."""
    etapa = next(
        etapa for etapa in datos.etapas if etapa.id == "resurreccion"
    )
    ruta = seleccionar_ruta_por_etapa(etapa, datos.lugares)
    assert [lugar.id for lugar in ruta] == list(etapa.ruta)


def test_seleccion_omite_lugares_desconocidos(datos) -> None:
    """Un identificador ausente no impide mostrar el resto de la etapa."""
    etapa = Etapa(
        id="prueba",
        nombre="Prueba",
        orden=99,
        descripcion="Etapa de prueba",
        lugares=("belen", "no_existe", "jerusalen"),
        ruta=("belen", "no_existe"),
    )
    seleccionados = seleccionar_lugares_por_etapa(etapa, datos.lugares)
    assert [lugar.id for lugar in seleccionados] == ["belen", "jerusalen"]

    ruta = seleccionar_ruta_por_etapa(etapa, datos.lugares)
    assert [lugar.id for lugar in ruta] == ["belen"]


def test_limites_por_defecto_cubren_los_datos(datos) -> None:
    """Los límites del archivo coinciden con la constante pública."""
    assert datos.limites == LIMITES_ISRAEL


def test_datos_invalidos_lanzan_error(tmp_path) -> None:
    """Un archivo sin la estructura esperada se informa con ErrorMapas."""
    ruta = tmp_path / "lugares.json"
    ruta.write_text('{"lugares": []}', encoding="utf-8")
    with pytest.raises(ErrorMapas):
        cargar_datos(ruta, ruta)
