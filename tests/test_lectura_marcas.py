"""Pruebas del resaltado de marcadores en el texto del capítulo."""

from __future__ import annotations

from config import COLORES_MARCADOR
from ui.ventana_principal import VentanaPrincipal


class TextoFalso:
    """Texto mínimo que registra las etiquetas aplicadas y quitadas."""

    def __init__(self) -> None:
        self.rangos: dict[str, tuple[str, str]] = {
            "versiculo_7": ("1.0", "2.0")
        }
        self.aplicadas: dict[str, tuple[str, str]] = {}
        self.levantadas: list[str] = []

    def tag_ranges(self, etiqueta: str) -> tuple[str, ...]:
        return self.rangos.get(etiqueta, ())

    def tag_remove(self, etiqueta: str, inicio: str, fin: str) -> None:
        self.aplicadas.pop(etiqueta, None)

    def tag_add(self, etiqueta: str, inicio: str, fin: str) -> None:
        self.aplicadas[etiqueta] = (inicio, fin)

    def tag_raise(self, etiqueta: str) -> None:
        self.levantadas.append(etiqueta)


def _vista(texto: TextoFalso) -> VentanaPrincipal:
    """Crea una vista sin ventana con el texto y las etiquetas de color."""
    vista = object.__new__(VentanaPrincipal)
    vista._texto = texto  # type: ignore[assignment]
    vista._tags_marca = {
        color.lower(): f"marca_{nombre}"
        for nombre, color in COLORES_MARCADOR.items()
    }
    return vista


def test_aplicar_cambiar_y_quitar_marca_sin_recargar() -> None:
    """El color se cambia con etiquetas, sin reconstruir el capítulo."""
    texto = TextoFalso()
    vista = _vista(texto)

    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["azul"])
    assert texto.aplicadas == {"marca_azul": ("1.0", "2.0")}
    assert texto.levantadas[-1] == "resaltado"

    # Elegir otro color reemplaza el anterior en la misma etiqueta.
    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["rojo"])
    assert texto.aplicadas == {"marca_rojo": ("1.0", "2.0")}

    # Quitar la marca devuelve el versículo a su aspecto normal.
    vista._actualizar_marca_lectura(7, None)
    assert texto.aplicadas == {}

    # Un versículo que no está en el capítulo no provoca errores.
    vista._actualizar_marca_lectura(999, COLORES_MARCADOR["verde"])
    assert texto.aplicadas == {}
