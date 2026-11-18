"""Pruebas de las herramientas de estudio: notas, marcadores y referencias."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from core.database import Database
from core.estudio import (
    COLORES_MARCADOR,
    ErrorEstudio,
    ServicioEstudio,
    exportar_notas,
)
from core.traducciones import (
    comparar_versiculos,
    listar_traducciones,
    obtener_traduccion,
)
from data.importador import ImportadorBiblia

RUTA_EJEMPLO = Path(__file__).resolve().parents[1] / "data" / "biblia_ejemplo.txt"


@pytest.fixture()
def base_datos(tmp_path: Path) -> Iterator[Database]:
    """Base de datos temporal con los libros del archivo de ejemplo."""
    base = Database(tmp_path / "estudio.db")
    ImportadorBiblia(base).importar_archivo(RUTA_EJEMPLO)
    try:
        yield base
    finally:
        base.cerrar()


@pytest.fixture()
def servicio(base_datos: Database) -> ServicioEstudio:
    """Servicio de estudio conectado a la base temporal."""
    return ServicioEstudio(base_datos)


@pytest.fixture()
def juan_3_16(base_datos: Database):
    """Fila del versículo Juan 3:16 del texto de ejemplo."""
    fila = base_datos.obtener_versiculo("Juan", 3, 16)
    assert fila is not None
    return fila


def test_crear_y_editar_nota(
    servicio: ServicioEstudio, juan_3_16
) -> None:
    """Una nota se crea, se consulta y se actualiza conservando su id."""
    nota_id = servicio.crear_nota(int(juan_3_16["id"]), "  Amor de Dios  ")

    nota = servicio.obtener_nota(nota_id)
    assert nota is not None
    assert nota.contenido == "Amor de Dios"
    assert nota.referencia == "Juan 3:16"
    assert nota.texto_versiculo.startswith("Porque de tal manera")

    servicio.actualizar_nota(nota_id, "El amor que da vida eterna")

    actualizada = servicio.obtener_nota(nota_id)
    assert actualizada is not None
    assert actualizada.contenido == "El amor que da vida eterna"
    assert actualizada.referencia == "Juan 3:16"


def test_guardar_nota_crea_y_luego_actualiza(
    servicio: ServicioEstudio, juan_3_16
) -> None:
    """``guardar_nota`` sirve tanto para crear como para editar."""
    identificador = servicio.guardar_nota(
        int(juan_3_16["id"]), "Primera versión"
    )
    assert servicio.obtener_nota(identificador).contenido == "Primera versión"

    mismo = servicio.guardar_nota(
        int(juan_3_16["id"]), "Segunda versión", identificador
    )
    assert mismo == identificador
    assert servicio.obtener_nota(identificador).contenido == "Segunda versión"
    assert len(servicio.notas_de_versiculo(int(juan_3_16["id"]))) == 1


def test_nota_vacia_no_se_guarda(
    servicio: ServicioEstudio, juan_3_16
) -> None:
    """El contenido vacío se rechaza con un error controlado."""
    with pytest.raises(ErrorEstudio):
        servicio.crear_nota(int(juan_3_16["id"]), "   ")
    with pytest.raises(ErrorEstudio):
        servicio.actualizar_nota(999, "texto")


def test_listar_y_buscar_notas(
    servicio: ServicioEstudio, base_datos: Database, juan_3_16
) -> None:
    """La búsqueda ignora tildes y mayúsculas y cubre texto y referencia."""
    otro = base_datos.obtener_versiculo("Génesis", 1, 1)
    assert otro is not None
    servicio.crear_nota(int(juan_3_16["id"]), "Dios es amor")
    servicio.crear_nota(int(otro["id"]), "En el principio creó Dios")

    assert len(servicio.listar_notas()) == 2
    assert len(servicio.listar_notas("AMOR")) == 1
    assert len(servicio.listar_notas("genesis")) == 1
    assert servicio.listar_notas("inexistente") == []


def test_marcar_y_desmarcar(
    servicio: ServicioEstudio, juan_3_16
) -> None:
    """Marcar crea un único marcador y desmarcar lo elimina."""
    identificador = servicio.marcar(int(juan_3_16["id"]), "azul")

    marcador = servicio.marcador_de(int(juan_3_16["id"]))
    assert marcador is not None
    assert marcador.id == identificador
    assert marcador.color == COLORES_MARCADOR["azul"]
    assert marcador.nombre_color == "Azul"
    assert marcador.referencia == "Juan 3:16"

    # Volver a marcar actualiza el color en lugar de duplicar el marcador.
    mismo = servicio.marcar(int(juan_3_16["id"]), "verde")
    assert mismo == identificador
    assert servicio.marcador_de(int(juan_3_16["id"])).color == COLORES_MARCADOR["verde"]
    assert len(servicio.listar_marcadores()) == 1

    assert servicio.desmarcar(int(juan_3_16["id"])) is True
    assert servicio.marcador_de(int(juan_3_16["id"])) is None
    assert servicio.desmarcar(int(juan_3_16["id"])) is False
    assert servicio.listar_marcadores() == []


def test_color_de_marcador_invalido(
    servicio: ServicioEstudio, juan_3_16
) -> None:
    """Solo se aceptan los cuatro colores de la paleta."""
    with pytest.raises(ErrorEstudio):
        servicio.marcar(int(juan_3_16["id"]), "morado")


def test_marcadores_de_capitulo_conservan_los_cuatro_colores(
    servicio: ServicioEstudio, base_datos: Database
) -> None:
    """Los colores se guardan por versículo y sobreviven al cambio de capítulo."""
    filas = base_datos.obtener_capitulo("Juan", 3)[:4]
    assert len(filas) == 4
    esperado: dict[int, str] = {}
    for fila, (nombre, color) in zip(filas, COLORES_MARCADOR.items()):
        servicio.marcar(int(fila["id"]), nombre)
        marcador = servicio.marcador_de(int(fila["id"]))
        assert marcador is not None
        assert marcador.color == color
        esperado[int(fila["id"])] = color

    mapa = base_datos.obtener_marcadores_capitulo("Juan", 3)
    assert mapa == esperado

    # Cambiar de capítulo y volver: la base conserva los marcadores.
    assert base_datos.obtener_capitulo("Génesis", 1)
    assert base_datos.obtener_marcadores_capitulo("Juan", 3) == esperado

    # Elegir otro color reemplaza el anterior en el mismo marcador.
    primero = filas[0]
    servicio.marcar(int(primero["id"]), "rojo")
    assert servicio.marcador_de(int(primero["id"])).color == COLORES_MARCADOR["rojo"]
    assert (
        base_datos.obtener_marcadores_capitulo("Juan", 3)[int(primero["id"])]
        == COLORES_MARCADOR["rojo"]
    )

    # Quitar la marca la elimina del mapa del capítulo.
    assert servicio.desmarcar(int(primero["id"])) is True
    restantes = base_datos.obtener_marcadores_capitulo("Juan", 3)
    assert int(primero["id"]) not in restantes
    assert len(restantes) == 3


def test_referencias_cruzadas_minimas_y_bidireccionales(
    servicio: ServicioEstudio,
) -> None:
    """El archivo tiene al menos 100 relaciones y se consulta en ambos sentidos."""
    assert servicio.total_referencias() >= 100

    desde_genesis = servicio.referencias_de("Génesis 3:15")
    destinos = {relacion.destino for relacion in desde_genesis}
    assert "Apocalipsis 12:9" in destinos

    desde_apocalipsis = servicio.referencias_de_versiculo(
        "Apocalipsis", 12, 9
    )
    origenes = {relacion.origen for relacion in desde_apocalipsis}
    assert "Génesis 3:15" in origenes

    # La consulta no distingue mayúsculas ni tildes.
    assert servicio.referencias_de("genesis 3:15") == desde_genesis


def test_resolver_referencia_cruzada(
    servicio: ServicioEstudio, base_datos: Database
) -> None:
    """Una referencia textual se resuelve a libro, capítulo y versículo."""
    datos = servicio.resolver_referencia("Juan 3:16")
    assert datos is not None
    assert datos["capitulo"] == 3
    assert datos["numero"] == 16
    assert base_datos.obtener_versiculo(
        datos["libro_id"], 3, 16
    ) is not None
    assert servicio.resolver_referencia("Libro inexistente 1:1") is None


def test_concordancia_por_palabra_clave(servicio: ServicioEstudio) -> None:
    """La concordancia devuelve entradas por palabra clave y por código."""
    entradas = servicio.buscar_concordancia("padre")
    assert entradas
    assert entradas[0].codigo == "H1"
    assert "padre" in entradas[0].palabras_clave

    directa = servicio.entrada_concordancia("H1")
    assert directa is not None
    assert directa.transliteracion == "ʼâb"
    assert servicio.entrada_concordancia("ZZZ") is None

    sugeridas = servicio.sugerir_palabras("Dios es amor", limite=5)
    assert sugeridas
    assert all(isinstance(palabra, str) for palabra in sugeridas)


def test_exportar_notas_txt_y_md(
    servicio: ServicioEstudio,
    juan_3_16,
    tmp_path: Path,
) -> None:
    """La exportación escribe texto y Markdown con referencia y contenido."""
    servicio.crear_nota(int(juan_3_16["id"]), "Nota de prueba")
    notas = servicio.listar_notas()
    assert len(notas) == 1

    ruta_txt = servicio.exportar_notas(notas, tmp_path / "salida.txt", "txt")
    assert ruta_txt.is_file()
    texto = ruta_txt.read_text(encoding="utf-8")
    assert "Juan 3:16" in texto
    assert "Nota de prueba" in texto

    ruta_md = servicio.exportar_notas(
        notas, tmp_path / "sub" / "salida", "md"
    )
    assert ruta_md.suffix == ".md"
    assert ruta_md.is_file()
    markdown = ruta_md.read_text(encoding="utf-8")
    assert markdown.startswith("# Notas de BibliaPro")
    assert "## Juan 3:16" in markdown
    assert "Nota de prueba" in markdown

    with pytest.raises(ErrorEstudio):
        exportar_notas(notas, tmp_path / "salida.pdf", "pdf")


def test_exportar_sin_notas(tmp_path: Path) -> None:
    """Exportar una lista vacía produce un archivo válido."""
    ruta = exportar_notas([], tmp_path / "vacio.txt", "txt")
    assert "No hay notas para exportar" in ruta.read_text(encoding="utf-8")


def test_traducciones_disponibles_y_comparacion(
    base_datos: Database, juan_3_16
) -> None:
    """La estructura de traducciones compara la versión base lado a lado."""
    traducciones = listar_traducciones()
    assert len(traducciones) >= 1
    assert traducciones[0].id == "rv1909"
    assert obtener_traduccion("RV1909") is not None
    assert obtener_traduccion("inexistente") is None

    textos = comparar_versiculos(
        base_datos,
        int(juan_3_16["libro_id"]),
        3,
        16,
    )
    assert textos["rv1909"] is not None
    assert textos["rv1909"].startswith("Porque de tal manera")

    # Una traducción desconocida no rompe la comparación.
    desconocida = comparar_versiculos(
        base_datos,
        int(juan_3_16["libro_id"]),
        3,
        16,
        ["rv1909", "otra"],
    )
    assert desconocida["otra"] is None
