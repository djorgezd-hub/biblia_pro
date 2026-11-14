"""Pruebas de los estados, tiempos y frases de la mascota."""

from __future__ import annotations

import random
from pathlib import Path

import pytest

from core.preferencias import Preferencias
from mascota.dialogos import (
    FRASES_BIBLICAS,
    FRASES_REACCION,
    FraseBiblica,
    saludo_para_hora,
    seleccionar_frase,
    seleccionar_reaccion,
)
from mascota.personaje import (
    DURACION_HABLA_MAXIMA,
    DURACION_HABLA_MINIMA,
    DURACION_PARPADEO,
    ESTADOS,
    FPS_MAXIMO,
    INTERVALO_FOTOGRAMA_MS,
    INTERVALO_PARPADEO_MAX,
    INTERVALO_PARPADEO_MIN,
    CicloParpadeo,
    duracion_habla,
    normalizar_estado,
    programar_parpadeo,
)


def test_frases_biblicas_completas() -> None:
    """Cada frase tiene texto, referencia y una forma legible."""
    assert len(FRASES_BIBLICAS) >= 10
    for frase in FRASES_BIBLICAS:
        assert frase.texto.strip()
        assert ":" in frase.referencia
        assert frase.referencia in frase.completa
    referencias = {frase.referencia for frase in FRASES_BIBLICAS}
    assert "Salmos 119:105" in referencias


def test_frase_completa_incluye_texto_y_referencia() -> None:
    """La propiedad ``completa`` une el texto con su cita."""
    frase = FraseBiblica("Todo lo puedo en Cristo.", "Filipenses 4:13")
    assert frase.completa == "Todo lo puedo en Cristo. — Filipenses 4:13"


@pytest.mark.parametrize(
    ("hora", "esperado"),
    (
        (0, "Buenas noches"),
        (4, "Buenas noches"),
        (5, "Buenos días"),
        (11, "Buenos días"),
        (12, "Buenas tardes"),
        (19, "Buenas tardes"),
        (20, "Buenas noches"),
        (23, "Buenas noches"),
    ),
)
def test_saludo_segun_la_hora(hora: int, esperado: str) -> None:
    """El saludo cambia en los límites de mañana, tarde y noche."""
    assert saludo_para_hora(hora) == esperado


@pytest.mark.parametrize("hora", (-1, 24, 99))
def test_saludo_rechaza_horas_invalidas(hora: int) -> None:
    """Una hora fuera de rango se informa con ``ValueError``."""
    with pytest.raises(ValueError):
        saludo_para_hora(hora)


def test_seleccion_de_frases_es_determinista_con_semilla() -> None:
    """El mismo generador sembrado produce la misma elección."""
    primera = seleccionar_frase(random.Random(7))
    segunda = seleccionar_frase(random.Random(7))
    assert primera == segunda
    assert primera in FRASES_BIBLICAS


def test_seleccion_evita_repetir_la_frase_anterior() -> None:
    """Si se excluye la frase actual, se elige otra distinta."""
    generador = random.Random(3)
    anterior = seleccionar_frase(generador)
    siguiente = seleccionar_frase(generador, excluir=anterior.texto)
    assert siguiente.texto != anterior.texto


def test_seleccion_con_lista_vacia_falla() -> None:
    """Sin frases disponibles no se puede elegir."""
    with pytest.raises(ValueError):
        seleccionar_frase(frases=())


def test_reacciones_no_estan_vacias() -> None:
    """Las frases de reacción al clic tienen contenido."""
    assert len(FRASES_REACCION) >= 3
    assert all(frase.strip() for frase in FRASES_REACCION)
    assert seleccionar_reaccion(random.Random(1)) in FRASES_REACCION


def test_estados_disponibles_y_normalizacion() -> None:
    """Los cuatro estados existen y se normalizan sin distinguir mayúsculas."""
    assert set(ESTADOS) == {"feliz", "pensativo", "sorprendido", "orando"}
    assert normalizar_estado(" FELIZ ") == "feliz"
    assert normalizar_estado("Orando") == "orando"
    with pytest.raises(ValueError):
        normalizar_estado("dormido")


def test_programar_parpadeo_respeta_el_rango() -> None:
    """Los intervalos aleatorios quedan dentro de los límites configurados."""
    generador = random.Random(11)
    for _ in range(100):
        intervalo = programar_parpadeo(generador)
        assert INTERVALO_PARPADEO_MIN <= intervalo <= INTERVALO_PARPADEO_MAX
    with pytest.raises(ValueError):
        programar_parpadeo(minimo=5, maximo=1)


def test_ciclo_de_parpadeo_abre_y_cierra_los_ojos() -> None:
    """El ciclo cierra los ojos durante la duración y luego los abre."""
    ciclo = CicloParpadeo(generador=random.Random(5))
    assert ciclo.siguiente >= INTERVALO_PARPADEO_MIN
    assert ciclo.actualizar(ciclo.siguiente - 0.01) is False

    inicio = ciclo.siguiente
    assert ciclo.actualizar(inicio) is True
    assert ciclo.fin == pytest.approx(inicio + DURACION_PARPADEO)
    assert ciclo.actualizar(inicio + DURACION_PARPADEO / 2) is True
    assert ciclo.actualizar(ciclo.fin) is False

    nuevo_siguiente = ciclo.siguiente
    assert nuevo_siguiente >= ciclo.fin + INTERVALO_PARPADEO_MIN
    assert nuevo_siguiente <= ciclo.fin + INTERVALO_PARPADEO_MAX


def test_reiniciar_parpadeo_cierra_los_ojos() -> None:
    """``reiniciar`` deja el ciclo abierto y programa el próximo parpadeo."""
    ciclo = CicloParpadeo(generador=random.Random(2))
    ciclo.actualizar(ciclo.siguiente)
    assert ciclo.parpadeando is True
    ciclo.reiniciar(10.0)
    assert ciclo.parpadeando is False
    assert ciclo.siguiente >= 10.0 + INTERVALO_PARPADEO_MIN


def test_duracion_de_habla_crece_con_el_texto() -> None:
    """La boca se mueve más tiempo con un texto más largo, con límites."""
    assert duracion_habla("") == pytest.approx(DURACION_HABLA_MINIMA)
    assert duracion_habla("a" * 5) == pytest.approx(DURACION_HABLA_MINIMA)
    media = duracion_habla("a" * 50)
    assert DURACION_HABLA_MINIMA < media < DURACION_HABLA_MAXIMA
    assert duracion_habla("a" * 1000) == pytest.approx(DURACION_HABLA_MAXIMA)


def test_duracion_de_habla_rechaza_configuracion_invalida() -> None:
    """Los tiempos deben ser positivos y el máximo no puede ser menor."""
    with pytest.raises(ValueError):
        duracion_habla("hola", segundos_por_letra=0)
    with pytest.raises(ValueError):
        duracion_habla("hola", minimo=2, maximo=1)


def test_limite_de_cuadros_por_segundo() -> None:
    """El intervalo de ``after`` no supera los 30 cuadros por segundo."""
    assert FPS_MAXIMO == 30
    assert INTERVALO_FOTOGRAMA_MS >= 1000 / FPS_MAXIMO


def test_preferencia_de_la_mascota_se_persiste(tmp_path: Path) -> None:
    """La mascota se muestra por defecto y la elección se conserva."""
    ruta = tmp_path / "preferencias.json"
    preferencias = Preferencias(ruta)
    assert preferencias.mostrar_mascota is True

    preferencias.establecer_mostrar_mascota(False)
    recargadas = Preferencias(ruta)
    assert recargadas.mostrar_mascota is False

    recargadas.establecer_mostrar_mascota(True)
    assert Preferencias(ruta).mostrar_mascota is True
