"""Frases y saludos de la mascota de BibliaPro.

Los textos bíblicos pertenecen a la Reina-Valera 1909, de dominio público. El
módulo no depende de Tkinter: la selección de frases y los saludos por hora se
pueden probar de forma aislada.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Final, Sequence


@dataclass(frozen=True, slots=True)
class FraseBiblica:
    """Frase bíblica con su referencia."""

    texto: str
    referencia: str

    @property
    def completa(self) -> str:
        """Texto y referencia listos para mostrar en el globo."""
        return f"{self.texto} — {self.referencia}"


FRASES_BIBLICAS: Final[tuple[FraseBiblica, ...]] = (
    FraseBiblica(
        "Lámpara es a mis pies tu palabra, y lumbrera a mi camino.",
        "Salmos 119:105",
    ),
    FraseBiblica(
        "Jehová es mi pastor; nada me faltará.",
        "Salmos 23:1",
    ),
    FraseBiblica(
        "Todo lo puedo en Cristo que me fortalece.",
        "Filipenses 4:13",
    ),
    FraseBiblica(
        "Fíate de Jehová de todo tu corazón, y no te apoyes en tu propia prudencia.",
        "Proverbios 3:5",
    ),
    FraseBiblica(
        "Mas los que esperan a Jehová tendrán nuevas fuerzas.",
        "Isaías 40:31",
    ),
    FraseBiblica(
        "Venid a mí todos los que estáis trabajados y cargados, que yo os haré descansar.",
        "Mateo 11:28",
    ),
    FraseBiblica(
        "Esfuérzate y sé valiente; no temas ni desmayes.",
        "Josué 1:9",
    ),
    FraseBiblica(
        "Dios es nuestro amparo y fortaleza, nuestro pronto auxilio en las tribulaciones.",
        "Salmos 46:1",
    ),
    FraseBiblica(
        "Y sabemos que a los que a Dios aman, todas las cosas les ayudan a bien.",
        "Romanos 8:28",
    ),
    FraseBiblica(
        "Gustad y ved que es bueno Jehová.",
        "Salmos 34:8",
    ),
    FraseBiblica(
        "Jehová es mi luz y mi salvación; ¿de quién temeré?",
        "Salmos 27:1",
    ),
    FraseBiblica(
        "Deléitate asimismo en Jehová, y él te concederá las peticiones de tu corazón.",
        "Salmos 37:4",
    ),
    FraseBiblica(
        "Yo soy el camino, y la verdad, y la vida.",
        "Juan 14:6",
    ),
    FraseBiblica(
        "Así alumbre vuestra luz delante de los hombres.",
        "Mateo 5:16",
    ),
    FraseBiblica(
        "Y ahora permanecen la fe, la esperanza, y la caridad, estas tres.",
        "1 Corintios 13:13",
    ),
    FraseBiblica(
        "Porque de tal manera amó Dios al mundo, que ha dado a su Hijo unigénito.",
        "Juan 3:16",
    ),
)

FRASES_REACCION: Final[tuple[str, ...]] = (
    "¡Hola! ¿Seguimos leyendo?",
    "¡Qué gusto verte por aquí!",
    "¿Quieres que te comparta un versículo?",
    "Estoy aquí para acompañarte.",
    "Toca de nuevo y cambiaré de ánimo.",
    "Un buen momento para meditar en su palabra.",
)


def saludo_para_hora(hora: int) -> str:
    """Devuelve el saludo adecuado para una hora del día.

    Args:
        hora: Hora en formato de 24 horas, entre 0 y 23.

    Returns:
        ``Buenos días``, ``Buenas tardes`` o ``Buenas noches``.

    Raises:
        ValueError: Si la hora está fuera del rango permitido.
    """
    if not 0 <= hora <= 23:
        raise ValueError("La hora debe estar entre 0 y 23.")
    if 5 <= hora < 12:
        return "Buenos días"
    if 12 <= hora < 20:
        return "Buenas tardes"
    return "Buenas noches"


def seleccionar_frase(
    generador: random.Random | None = None,
    *,
    frases: Sequence[FraseBiblica] = FRASES_BIBLICAS,
    excluir: str | None = None,
) -> FraseBiblica:
    """Elige una frase bíblica al azar.

    Args:
        generador: Generador aleatorio. Se puede sembrar en las pruebas para
            obtener resultados deterministas.
        frases: Lista de frases disponibles.
        excluir: Texto que no debe repetirse. Si todas las frases coinciden con
            él, se devuelve la lista completa.

    Returns:
        La frase seleccionada.

    Raises:
        ValueError: Si la lista de frases está vacía.
    """
    if not frases:
        raise ValueError("La lista de frases está vacía.")
    aleatorio = generador or random.Random()
    candidatas = [frase for frase in frases if frase.texto != excluir]
    if not candidatas:
        candidatas = list(frases)
    return aleatorio.choice(candidatas)


def seleccionar_reaccion(
    generador: random.Random | None = None,
    *,
    frases: Sequence[str] = FRASES_REACCION,
) -> str:
    """Elige una frase breve para reaccionar a un clic.

    Raises:
        ValueError: Si la lista de reacciones está vacía.
    """
    if not frases:
        raise ValueError("La lista de reacciones está vacía.")
    return (generador or random.Random()).choice(list(frases))


__all__ = [
    "FRASES_BIBLICAS",
    "FRASES_REACCION",
    "FraseBiblica",
    "saludo_para_hora",
    "seleccionar_frase",
    "seleccionar_reaccion",
]
