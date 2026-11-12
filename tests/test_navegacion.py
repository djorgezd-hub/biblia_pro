"""Pruebas de la lógica pura de navegación entre capítulos."""

from __future__ import annotations

import pytest

from core import navegacion


def test_primera_referencia_no_tiene_anterior() -> None:
    """Génesis 1 es el límite inferior de la Biblia."""
    assert navegacion.primera_referencia() == navegacion.Referencia(1, 1)
    assert navegacion.capitulo_anterior(1, 1) is None
    assert navegacion.es_primera(1, 1)
    assert not navegacion.es_ultima(1, 1)


def test_ultima_referencia_no_tiene_siguiente() -> None:
    """Apocalipsis 22 es el límite superior de la Biblia."""
    ultima = navegacion.ultima_referencia()
    assert ultima == navegacion.Referencia(66, 22)
    assert navegacion.capitulo_siguiente(66, 22) is None
    assert navegacion.es_ultima(66, 22)
    assert not navegacion.es_primera(66, 22)


def test_cambio_de_capitulo_dentro_del_libro() -> None:
    """La navegación normal avanza y retrocede dentro del mismo libro."""
    assert navegacion.capitulo_siguiente(1, 1) == navegacion.Referencia(1, 2)
    assert navegacion.capitulo_anterior(1, 2) == navegacion.Referencia(1, 1)
    assert navegacion.capitulo_siguiente(19, 22) == navegacion.Referencia(19, 23)
    assert navegacion.capitulo_anterior(19, 23) == navegacion.Referencia(19, 22)


def test_paso_al_libro_siguiente() -> None:
    """El último capítulo de un libro enlaza con el primero del siguiente."""
    assert navegacion.capitulo_siguiente(1, 50) == navegacion.Referencia(2, 1)
    assert navegacion.capitulo_siguiente(39, 4) == navegacion.Referencia(40, 1)
    assert navegacion.capitulo_siguiente(65, 1) == navegacion.Referencia(66, 1)


def test_paso_al_libro_anterior() -> None:
    """El primer capítulo de un libro enlaza con el último del anterior."""
    assert navegacion.capitulo_anterior(2, 1) == navegacion.Referencia(1, 50)
    assert navegacion.capitulo_anterior(40, 1) == navegacion.Referencia(39, 4)
    assert navegacion.capitulo_anterior(66, 1) == navegacion.Referencia(65, 1)


def test_limites_entre_testamentos() -> None:
    """Malaquías 4 debe conectar con Mateo 1."""
    assert navegacion.capitulo_siguiente(39, 4) == navegacion.Referencia(40, 1)
    assert navegacion.capitulo_anterior(40, 1) == navegacion.Referencia(39, 4)


def test_limitar_referencia() -> None:
    """Las referencias fuera de rango se ajustan a los límites del libro."""
    assert navegacion.limitar_referencia(1, 0) == navegacion.Referencia(1, 1)
    assert navegacion.limitar_referencia(1, 999) == navegacion.Referencia(1, 50)
    assert navegacion.limitar_referencia(66, 99) == navegacion.Referencia(66, 22)


def test_referencias_invalidas() -> None:
    """Los identificadores y capítulos fuera de rango deben rechazarse."""
    with pytest.raises(ValueError):
        navegacion.total_capitulos(0)
    with pytest.raises(ValueError):
        navegacion.total_capitulos(67)
    with pytest.raises(ValueError):
        navegacion.capitulo_siguiente(1, 51)
    with pytest.raises(ValueError):
        navegacion.capitulo_anterior(19, 0)


def test_canon_completo() -> None:
    """El canon protestante debe sumar 1189 capítulos."""
    assert navegacion.TOTAL_LIBROS == 66
    assert navegacion.TOTAL_CAPITULOS == 1189
    assert navegacion.total_capitulos(19) == 150
