"""Pruebas del versículo diario y de las preferencias de la aplicación."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path

import pytest

from config import RUTA_VERSICULOS_DIARIOS
from core.database import Database
from core.preferencias import Preferencias
from core.versiculo_diario import (
    MINIMO_VERSICULOS,
    ErrorVersiculoDiario,
    ServicioVersiculoDiario,
    cargar_versiculos,
    formatear_fecha_es,
    versiculo_para_fecha,
)
from data.importador import ImportadorBiblia


@pytest.fixture()
def base_datos(tmp_path: Path) -> Iterator[Database]:
    """Base de datos temporal con los 66 libros canónicos registrados."""
    base = Database(tmp_path / "diario.db")
    ImportadorBiblia(base).registrar_libros()
    try:
        yield base
    finally:
        base.cerrar()


@pytest.fixture()
def servicio(base_datos: Database) -> ServicioVersiculoDiario:
    """Servicio cargado y con sus versículos sembrados en la base."""
    instancia = ServicioVersiculoDiario(base_datos, RUTA_VERSICULOS_DIARIOS)
    instancia.sembrar()
    return instancia


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------


def test_dataset_tiene_al_menos_365_versiculos() -> None:
    """El archivo debe contener el año completo de lecturas."""
    versiculos = cargar_versiculos(RUTA_VERSICULOS_DIARIOS)

    assert len(versiculos) >= MINIMO_VERSICULOS
    assert len({v.referencia for v in versiculos}) == len(versiculos)
    assert all(v.texto.strip() for v in versiculos)
    assert all(1 <= v.libro_id <= 66 for v in versiculos)
    assert versiculos[0].referencia == "Génesis 1:1"


def test_dataset_incompleto_es_rechazado(tmp_path: Path) -> None:
    """Un archivo con menos de 365 entradas no debe aceptarse."""
    ruta = tmp_path / "corto.json"
    ruta.write_text(
        json.dumps(
            {
                "versiculos": [
                    {
                        "libro_id": 1,
                        "libro": "Génesis",
                        "capitulo": 1,
                        "versiculo": 1,
                        "texto": "EN el principio crió Dios los cielos y la tierra.",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    with pytest.raises(ErrorVersiculoDiario):
        cargar_versiculos(ruta)


# ---------------------------------------------------------------------------
# Selección determinista y ciclo
# ---------------------------------------------------------------------------


def test_misma_fecha_devuelve_el_mismo_versiculo(
    servicio: ServicioVersiculoDiario,
) -> None:
    """Consultar dos veces la misma fecha debe dar el mismo texto."""
    fecha = date(2026, 3, 15)

    primero = servicio.obtener(fecha)
    segundo = servicio.obtener(fecha)

    assert primero == segundo
    assert versiculo_para_fecha(fecha, servicio.versiculos) == primero


def test_misma_fecha_en_instancias_distintas(base_datos: Database) -> None:
    """Dos servicios independientes deben coincidir para la misma fecha."""
    fecha = date(2026, 8, 9)
    primero = ServicioVersiculoDiario(base_datos).obtener(fecha)
    segundo = ServicioVersiculoDiario(base_datos).obtener(fecha)

    assert primero == segundo


def test_ciclo_tras_agotar_la_lista(servicio: ServicioVersiculoDiario) -> None:
    """Al superar la cantidad de versículos, la selección vuelve a empezar."""
    total = len(servicio.versiculos)
    inicio = date(2026, 1, 1)

    assert servicio.obtener(inicio + timedelta(days=total)) == servicio.obtener(
        inicio
    )
    assert servicio.obtener(
        inicio + timedelta(days=total + 7)
    ) == servicio.obtener(inicio + timedelta(days=7))


def test_ciclo_recorre_todos_los_versiculos(
    servicio: ServicioVersiculoDiario,
) -> None:
    """Un año completo de fechas debe usar todas las entradas una vez."""
    total = len(servicio.versiculos)
    inicio = date(2026, 1, 1)
    referencias = {
        servicio.obtener(inicio + timedelta(days=dia)).referencia
        for dia in range(total)
    }

    assert len(referencias) == total


def test_dias_consecutivos_cambian(servicio: ServicioVersiculoDiario) -> None:
    """La lectura diaria debe avanzar al día siguiente."""
    assert servicio.obtener(date(2026, 1, 1)) != servicio.obtener(
        date(2026, 1, 2)
    )


# ---------------------------------------------------------------------------
# Registro en la base de datos
# ---------------------------------------------------------------------------


def test_registro_guardado_en_versiculo_diario(
    servicio: ServicioVersiculoDiario, base_datos: Database
) -> None:
    """El versículo mostrado debe quedar asociado a la fecha en SQLite."""
    fecha = date(2026, 5, 20)

    versiculo = servicio.registrar_dia(fecha)
    fila = base_datos.obtener_versiculo_diario(fecha.isoformat())

    assert fila is not None
    assert fila["libro"] == versiculo.libro
    assert int(fila["capitulo"]) == versiculo.capitulo
    assert int(fila["numero"]) == versiculo.versiculo
    assert fila["texto"] == versiculo.texto
    assert int(fila["versiculo_id"]) > 0

    crudo = base_datos.consultar_uno(
        "SELECT versiculo_id FROM versiculo_diario WHERE fecha = ?",
        (fecha.isoformat(),),
    )
    assert crudo is not None
    assert int(crudo["versiculo_id"]) == int(fila["versiculo_id"])


def test_registro_es_unico_por_fecha(
    servicio: ServicioVersiculoDiario, base_datos: Database
) -> None:
    """Registrar dos veces la misma fecha no debe duplicar la fila."""
    fecha = date(2026, 5, 21)

    servicio.registrar_dia(fecha)
    servicio.registrar_dia(fecha)

    fila = base_datos.consultar_uno(
        "SELECT COUNT(*) AS total FROM versiculo_diario WHERE fecha = ?",
        (fecha.isoformat(),),
    )
    assert fila is not None
    assert int(fila["total"]) == 1


def test_registrar_dia_siembra_si_falta(base_datos: Database) -> None:
    """El registro debe funcionar aunque la base solo tenga los libros."""
    servicio = ServicioVersiculoDiario(base_datos, RUTA_VERSICULOS_DIARIOS)
    fecha = date(2026, 7, 4)

    versiculo = servicio.registrar_dia(fecha)

    fila = base_datos.obtener_versiculo_diario(fecha.isoformat())
    assert fila is not None
    assert fila["texto"] == versiculo.texto


def test_sembrar_no_sobrescribe_textos_importados(
    servicio: ServicioVersiculoDiario, base_datos: Database
) -> None:
    """Una importación completa de la Biblia debe conservar prioridad."""
    base_datos.ejecutar(
        "UPDATE versiculos SET texto = 'Texto importado' "
        "WHERE libro_id = 1 AND capitulo = 1 AND numero = 1"
    )

    servicio.sembrar()

    fila = base_datos.obtener_versiculo(1, 1, 1)
    assert fila is not None
    assert fila["texto"] == "Texto importado"


# ---------------------------------------------------------------------------
# Formato y preferencias
# ---------------------------------------------------------------------------


def test_fecha_larga_en_espanol() -> None:
    """La fecha no debe depender del idioma configurado en el sistema."""
    assert (
        formatear_fecha_es(date(2026, 11, 11))
        == "miércoles, 11 de noviembre de 2026"
    )


def test_preferencias_por_defecto_y_persistencia(tmp_path: Path) -> None:
    """La tarjeta se muestra por defecto y el cambio se conserva en disco."""
    ruta = tmp_path / "preferencias.json"
    preferencias = Preferencias(ruta)
    assert preferencias.mostrar_tarjeta_diaria is True

    preferencias.establecer_mostrar_tarjeta_diaria(False)

    recargadas = Preferencias(ruta)
    assert recargadas.mostrar_tarjeta_diaria is False


def test_preferencias_con_archivo_corrupto(tmp_path: Path) -> None:
    """Un JSON dañado no debe impedir el arranque de la aplicación."""
    ruta = tmp_path / "preferencias.json"
    ruta.write_text("{ esto no es json", encoding="utf-8")

    preferencias = Preferencias(ruta)

    assert preferencias.mostrar_tarjeta_diaria is True
