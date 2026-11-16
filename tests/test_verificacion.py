"""Pruebas de la verificación de cobertura de la Biblia."""

from __future__ import annotations

from core.verificacion import (
    CONTEOS_CANONICOS,
    TOTAL_ANTIGUO_TESTAMENTO,
    TOTAL_NUEVO_TESTAMENTO,
    TOTAL_VERSICULOS_RV1909,
    formatear_informe,
    verificar_desde_conteos,
)


def test_conteos_canonicos_suman_el_total() -> None:
    assert len(CONTEOS_CANONICOS) == 66
    assert sum(total for _, total in CONTEOS_CANONICOS) == TOTAL_VERSICULOS_RV1909
    assert (
        sum(total for _, total in CONTEOS_CANONICOS[:39])
        == TOTAL_ANTIGUO_TESTAMENTO
    )
    assert (
        sum(total for _, total in CONTEOS_CANONICOS[39:])
        == TOTAL_NUEVO_TESTAMENTO
    )


def test_nombres_canonicos_son_unicos() -> None:
    nombres = [nombre for nombre, _ in CONTEOS_CANONICOS]
    assert len(nombres) == len(set(nombres))


def test_biblia_completa_coincide() -> None:
    informe = verificar_desde_conteos(CONTEOS_CANONICOS)
    assert informe.coincide
    assert informe.total_cargado == TOTAL_VERSICULOS_RV1909
    assert informe.versiculos_faltantes == 0
    assert informe.libros_faltantes == ()
    assert informe.libros_incompletos == ()
    assert "✔" in formatear_informe(informe)


def test_detecta_libros_faltantes_e_incompletos() -> None:
    conteos = dict(CONTEOS_CANONICOS)
    conteos["Génesis"] = 0
    conteos["Éxodo"] = 100
    conteos.pop("Apocalipsis")

    informe = verificar_desde_conteos(conteos)
    assert not informe.coincide
    assert {libro.nombre for libro in informe.libros_faltantes} == {
        "Génesis",
        "Apocalipsis",
    }
    assert [libro.nombre for libro in informe.libros_incompletos] == ["Éxodo"]
    assert informe.total_cargado == TOTAL_VERSICULOS_RV1909 - 1533 - 1113 - 404

    texto = formatear_informe(informe)
    assert "Génesis" in texto
    assert "Apocalipsis" in texto
    assert "Éxodo (100/1213)" in texto


def test_detecta_libros_excedidos() -> None:
    conteos = dict(CONTEOS_CANONICOS)
    conteos["Rut"] = 86
    informe = verificar_desde_conteos(conteos)
    assert [libro.nombre for libro in informe.libros_excedidos] == ["Rut"]
    assert not informe.coincide
