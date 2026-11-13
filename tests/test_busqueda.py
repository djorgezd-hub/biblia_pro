"""Pruebas de la búsqueda FTS5, frases, operadores y expansión."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

import pytest

from core.busqueda import (
    ErrorBusqueda,
    ServicioBusqueda,
    calcular_resaltados,
    construir_consulta_fts,
)
from core.database import Database
from core.expansion import ExpansorSinonimos
from data.importador import ImportadorBiblia

RUTA_EJEMPLO = Path(__file__).resolve().parents[1] / "data" / "biblia_ejemplo.txt"


@pytest.fixture()
def ruta_base(tmp_path: Path) -> Iterator[Path]:
    """Crea una base temporal con el texto bíblico de ejemplo."""
    ruta = tmp_path / "busqueda.db"
    base = Database(ruta)
    try:
        ImportadorBiblia(base).importar_archivo(RUTA_EJEMPLO)
    finally:
        base.cerrar()
    yield ruta


@pytest.fixture()
def servicio(ruta_base: Path) -> ServicioBusqueda:
    """Servicio de búsqueda sin expansión para probar FTS puro."""
    return ServicioBusqueda(ruta_base, usar_expansion=False)


def _referencias(resultados: list) -> list[str]:
    return [resultado.referencia for resultado in resultados]


def test_construir_consulta_fts_con_palabras_y_frases() -> None:
    """Las palabras se citan y las frases se conservan completas."""
    assert construir_consulta_fts("principio") == '"principio"'
    assert (
        construir_consulta_fts('"en el principio"')
        == '"en el principio"'
    )
    assert (
        construir_consulta_fts('fe AND "vida eterna"')
        == '"fe" AND "vida eterna"'
    )


def test_construir_consulta_fts_con_operadores_y_prefijos() -> None:
    """Los operadores se normalizan y los prefijos se respetan."""
    assert (
        construir_consulta_fts("Dios or pastor")
        == '"Dios" OR "pastor"'
    )
    assert (
        construir_consulta_fts("Dios NOT pastor")
        == '"Dios" NOT "pastor"'
    )
    assert (
        construir_consulta_fts("temer*")
        == '"temer"*'
    )
    assert (
        construir_consulta_fts("(fe OR paz) AND consuelo")
        == '( "fe" OR "paz" ) AND "consuelo"'
    )
    assert construir_consulta_fts("   ") is None


def test_busqueda_por_palabra(servicio: ServicioBusqueda) -> None:
    """Una palabra devuelve los versículos que la contienen."""
    resultados = servicio.buscar("principio")
    assert resultados
    assert resultados[0].referencia == "Génesis 1:1"
    assert "principio" in resultados[0].texto.lower()


def test_busqueda_por_frase_exacta(servicio: ServicioBusqueda) -> None:
    """La frase entre comillas exige las palabras juntas y en orden."""
    resultados = servicio.buscar('"en el principio"')
    assert _referencias(resultados) == ["Génesis 1:1"]

    sin_resultados = servicio.buscar('"principio en"')
    assert sin_resultados == []


def test_operador_and(servicio: ServicioBusqueda) -> None:
    """AND exige que todas las palabras estén presentes."""
    resultados = servicio.buscar("Dios AND luz", limite=50)
    assert resultados
    for resultado in resultados:
        texto = resultado.texto.lower()
        assert "dios" in texto and "luz" in texto


def test_operador_or(servicio: ServicioBusqueda) -> None:
    """OR admite versículos que contengan cualquiera de las palabras."""
    referencias = _referencias(servicio.buscar("Dios OR pastor", limite=50))
    assert "Salmos 23:1" in referencias
    assert "Génesis 1:1" in referencias


def test_operador_not(servicio: ServicioBusqueda) -> None:
    """NOT excluye los versículos que contienen el segundo término."""
    referencias = _referencias(servicio.buscar("Dios NOT pastor", limite=50))
    assert "Génesis 1:1" in referencias
    assert "Salmos 23:1" not in referencias


def test_consulta_invalida_no_rompe_el_servicio(
    servicio: ServicioBusqueda,
) -> None:
    """Una consulta sin términos devuelve una lista vacía."""
    assert servicio.buscar("") == []
    assert servicio.buscar("()") == []


def test_resaltados_insensibles_a_tildes() -> None:
    """Los rangos resaltados encuentran la palabra con o sin tilde."""
    rangos = calcular_resaltados("Dios crió la luz", ["dios", "crio"])
    textos = ["Dios crió la luz"[inicio:fin] for inicio, fin in rangos]
    assert "Dios" in textos
    assert "crió" in textos


def test_expansion_de_temas() -> None:
    """Los ocho temas cargan y expanden con prefijos."""
    expansor = ExpansorSinonimos()
    assert set(expansor.temas) >= {
        "miedo",
        "consuelo",
        "fe",
        "perdón",
        "esperanza",
        "paz",
        "gozo",
        "sabiduría",
    }

    expansion = expansor.expandir("miedo")
    assert "miedo" in expansion.temas
    assert "temer*" in expansion.consulta_expandida
    assert "temor*" in expansion.consulta_expandida

    perdida = expansor.expandir("perdón")
    assert "perdón" in perdida.temas
    assert "perdonar*" in perdida.consulta_expandida


def test_expansion_respeta_frases_y_operadores() -> None:
    """Las frases y los operadores no se expanden."""
    expansor = ExpansorSinonimos()
    expansion = expansor.expandir('"santo temor" AND paz')
    assert '"santo temor"' in expansion.consulta_expandida
    assert " AND " in expansion.consulta_expandida
    assert "temer*" not in expansion.consulta_expandida


def test_consuelo_miedo_encuentra_salmos_23_4_por_sinonimos(
    ruta_base: Path,
) -> None:
    """La expansión acerca el Salmo 23:4 aunque no comparta las palabras."""
    servicio = ServicioBusqueda(ruta_base)
    resultados = servicio.buscar("consuelo cuando tengo miedo", limite=20)
    assert resultados
    assert resultados[0].referencia == "Salmos 23:4"


def test_error_busqueda_controlado(ruta_base: Path) -> None:
    """El servicio envuelve los errores de la capa de datos."""
    servicio = ServicioBusqueda(ruta_base.parent / "no-existe.db")
    with pytest.raises(ErrorBusqueda):
        servicio.buscar("Dios")
