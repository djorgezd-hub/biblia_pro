"""Pruebas de la base de datos y del importador de textos bíblicos."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from core.database import Database
from data.importador import LIBROS, ImportadorBiblia

RUTA_EJEMPLO = Path(__file__).resolve().parents[1] / "data" / "biblia_ejemplo.txt"


@pytest.fixture()
def base_datos(tmp_path: Path) -> Iterator[Database]:
    """Crea una base de datos temporal vacía para cada prueba."""
    base = Database(tmp_path / "prueba.db")
    try:
        yield base
    finally:
        base.cerrar()


@pytest.fixture()
def base_importada(base_datos: Database) -> Database:
    """Importa el archivo de ejemplo en una base temporal."""
    ImportadorBiblia(base_datos).importar_archivo(RUTA_EJEMPLO)
    return base_datos


def test_creacion_de_tablas_y_disparadores(base_datos: Database) -> None:
    """El esquema debe incluir todas las tablas y los disparadores de FTS."""
    tablas = {
        fila["name"]
        for fila in base_datos.consultar(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }
    esperadas = {
        "libros",
        "versiculos",
        "versiculos_fts",
        "notas",
        "marcadores",
        "historial_lectura",
        "versiculo_diario",
        "cache_asistente",
    }
    assert esperadas <= tablas

    disparadores = {
        fila["name"]
        for fila in base_datos.consultar(
            "SELECT name FROM sqlite_master WHERE type = 'trigger'"
        )
    }
    assert {"versiculos_ai", "versiculos_ad", "versiculos_au"} <= disparadores


def test_libros_canonicos() -> None:
    """Deben existir los 66 libros, con identificadores y órdenes únicos."""
    assert len(LIBROS) == 66
    assert len({libro.id for libro in LIBROS}) == 66
    assert len({libro.orden for libro in LIBROS}) == 66
    assert len({libro.nombre for libro in LIBROS}) == 66
    assert LIBROS[0].nombre == "Génesis"
    assert LIBROS[-1].nombre == "Apocalipsis"


def test_importacion_de_archivo(base_datos: Database) -> None:
    """La importación del ejemplo debe insertar 122 versículos y 66 libros."""
    resultado = ImportadorBiblia(base_datos).importar_archivo(RUTA_EJEMPLO)

    assert resultado.versiculos_leidos == 122
    assert resultado.versiculos_insertados == 122
    assert resultado.libros_registrados == 66
    assert resultado.lineas_omitidas == 0
    assert base_datos.contar_versiculos() == 122
    assert len(base_datos.obtener_libros()) == 66


def test_importacion_idempotente(base_datos: Database) -> None:
    """Reimportar el mismo archivo no debe duplicar versículos."""
    importador = ImportadorBiblia(base_datos)
    importador.importar_archivo(RUTA_EJEMPLO)
    segundo = importador.importar_archivo(RUTA_EJEMPLO)

    assert segundo.versiculos_leidos == 122
    assert segundo.versiculos_insertados == 0
    assert base_datos.contar_versiculos() == 122


def test_consulta_por_libro_capitulo_numero(base_importada: Database) -> None:
    """Se debe consultar por nombre o abreviatura del libro."""
    genesis = base_importada.obtener_versiculo("Génesis", 1, 1)
    assert genesis is not None
    assert genesis["libro"] == "Génesis"
    assert genesis["texto"].startswith("EN el principio")

    juan = base_importada.obtener_versiculo("Jn", 3, 16)
    assert juan is not None
    assert "amó Dios al mundo" in juan["texto"]

    assert base_importada.obtener_versiculo("Génesis", 1, 999) is None


def test_busqueda_fts_palabra(base_importada: Database) -> None:
    """FTS5 debe encontrar palabras, incluso sin tildes."""
    resultados = base_importada.buscar("pastor")
    assert any(
        fila["libro"] == "Salmos"
        and fila["capitulo"] == 23
        and fila["numero"] == 1
        for fila in resultados
    )

    sin_tilde = base_importada.buscar("Jehova")
    assert any(fila["libro"] == "Salmos" for fila in sin_tilde)


def test_busqueda_fts_frase(base_importada: Database) -> None:
    """La búsqueda por frase debe respetar el orden de las palabras."""
    resultados = base_importada.buscar("Jehová es mi pastor", frase=True)
    assert len(resultados) == 1
    assert resultados[0]["libro"] == "Salmos"
    assert resultados[0]["numero"] == 1

    invertida = base_importada.buscar("pastor mi es Jehová", frase=True)
    assert invertida == []

    por_palabras = base_importada.buscar("pastor mi es Jehová")
    assert len(por_palabras) == 1


def test_existencia_de_indices(base_datos: Database) -> None:
    """El esquema debe crear el índice compuesto y los índices auxiliares."""
    indices = {
        fila["name"]
        for fila in base_datos.consultar(
            "SELECT name FROM sqlite_master WHERE type = 'index'"
        )
    }
    esperados = {
        "idx_versiculos_libro_capitulo_numero",
        "idx_notas_versiculo",
        "idx_marcadores_versiculo",
        "idx_historial_libro_capitulo",
        "idx_versiculo_diario_versiculo",
    }
    assert esperados <= indices

    columnas = [
        fila["name"]
        for fila in base_datos.consultar(
            "PRAGMA index_info('idx_versiculos_libro_capitulo_numero')"
        )
    ]
    assert columnas == ["libro_id", "capitulo", "numero"]


def test_fts_sincronizado_con_versiculos(base_importada: Database) -> None:
    """Los disparadores deben mantener FTS al insertar, actualizar y borrar."""
    base_importada.ejecutar(
        "INSERT INTO versiculos (libro_id, capitulo, numero, texto) "
        "VALUES (1, 50, 1, 'Prueba de sincronización extraordinaria')"
    )
    assert len(base_importada.buscar("extraordinaria")) == 1

    base_importada.ejecutar(
        "UPDATE versiculos SET texto = 'Texto corregido singular' "
        "WHERE libro_id = 1 AND capitulo = 50 AND numero = 1"
    )
    assert base_importada.buscar("extraordinaria") == []
    assert len(base_importada.buscar("corregido")) == 1

    base_importada.ejecutar(
        "DELETE FROM versiculos "
        "WHERE libro_id = 1 AND capitulo = 50 AND numero = 1"
    )
    assert base_importada.buscar("corregido") == []


def test_historial_de_lectura(base_importada: Database) -> None:
    """La última lectura registrada debe recuperarse con datos del libro."""
    assert base_importada.obtener_ultima_lectura() is None

    base_importada.registrar_lectura(1, 1)
    base_importada.registrar_lectura(43, 3)
    ultima = base_importada.obtener_ultima_lectura()

    assert ultima is not None
    assert int(ultima["libro_id"]) == 43
    assert int(ultima["capitulo"]) == 3
    assert ultima["libro"] == "Juan"

