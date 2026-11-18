"""Pruebas del resaltado de marcadores y de la selección en el capítulo."""

from __future__ import annotations

import tkinter as tk

import pytest

from config import COLORES_MARCADOR
from ui.ventana_principal import VentanaPrincipal


def _indice(valor: str) -> tuple[int, int]:
    """Convierte un índice de Tk (``línea.columna``) en una tupla."""
    linea, columna = valor.split(".", 1)
    return int(linea), int(columna)


class TextoFalso:
    """Texto mínimo que registra etiquetas por rango y su prioridad."""

    def __init__(self) -> None:
        self.versiculos: dict[str, tuple[str, str]] = {
            "versiculo_7": ("1.0", "2.0"),
            "versiculo_8": ("2.0", "3.0"),
        }
        self.etiquetas: dict[str, tuple[str, str]] = {}
        self.levantadas: list[str] = []

    def tag_ranges(self, etiqueta: str) -> tuple[str, ...]:
        if etiqueta in self.etiquetas:
            return self.etiquetas[etiqueta]
        return self.versiculos.get(etiqueta, ())

    def tag_remove(self, etiqueta: str, inicio: str, fin: str) -> None:
        self.etiquetas.pop(etiqueta, None)

    def tag_add(self, etiqueta: str, inicio: str, fin: str) -> None:
        self.etiquetas[etiqueta] = (str(inicio), str(fin))

    def tag_names(self, indice: str) -> tuple[str, ...]:
        posicion = _indice(indice)
        nombres = []
        for etiqueta, (inicio, fin) in {
            **self.versiculos,
            **self.etiquetas,
        }.items():
            if _indice(inicio) <= posicion < _indice(fin):
                nombres.append(etiqueta)
        return tuple(nombres)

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
    assert texto.etiquetas == {"marca_azul": ("1.0", "2.0")}

    # Elegir otro color reemplaza el anterior en la misma etiqueta.
    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["rojo"])
    assert texto.etiquetas == {"marca_rojo": ("1.0", "2.0")}

    # Quitar la marca devuelve el versículo a su aspecto normal.
    vista._actualizar_marca_lectura(7, None)
    assert texto.etiquetas == {}

    # Un versículo que no está en el capítulo no provoca errores.
    vista._actualizar_marca_lectura(999, COLORES_MARCADOR["verde"])
    assert texto.etiquetas == {}


def test_seleccion_no_borra_la_marca_y_usa_otra_capa() -> None:
    """La selección se dibuja aparte y la marca sigue presente."""
    texto = TextoFalso()
    vista = _vista(texto)
    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["dorado"])

    vista._aplicar_seleccion(texto.tag_ranges("versiculo_7"))
    assert "marca_dorado" in texto.etiquetas
    assert "resaltado_marca" in texto.etiquetas
    assert "resaltado" not in texto.etiquetas

    # Seleccionar otro versículo no elimina la marca del anterior.
    vista._aplicar_seleccion(texto.tag_ranges("versiculo_8"))
    assert "marca_dorado" in texto.etiquetas
    assert "resaltado" in texto.etiquetas
    assert "resaltado_marca" not in texto.etiquetas
    assert texto.etiquetas["resaltado"] == ("2.0", "3.0")

    # Regresar al primero recupera su capa de selección sin tocar la marca.
    vista._aplicar_seleccion(texto.tag_ranges("versiculo_7"))
    assert "marca_dorado" in texto.etiquetas
    assert "resaltado_marca" in texto.etiquetas


def test_marcar_el_versiculo_seleccionado_cambia_solo_la_capa_de_seleccion() -> None:
    """Marcar o desmarcar el versículo activo se ve de inmediato."""
    texto = TextoFalso()
    vista = _vista(texto)

    vista._aplicar_seleccion(texto.tag_ranges("versiculo_7"))
    assert "resaltado" in texto.etiquetas

    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["dorado"])
    assert "marca_dorado" in texto.etiquetas
    assert "resaltado_marca" in texto.etiquetas
    assert "resaltado" not in texto.etiquetas

    vista._actualizar_marca_lectura(7, None)
    assert "marca_dorado" not in texto.etiquetas
    assert "resaltado" in texto.etiquetas
    assert "resaltado_marca" not in texto.etiquetas


@pytest.fixture()
def texto_real() -> tuple[tk.Tk, tk.Text]:
    """Crea un ``tk.Text`` real o salta la prueba si Tk no está disponible."""
    try:
        raiz = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - depende del entorno
        pytest.skip(f"Tk no disponible: {exc}")
    raiz.withdraw()
    texto = tk.Text(raiz)
    texto.pack()
    texto.insert("1.0", "1  uno\n\n2  dos\n\n")
    texto.tag_add("versiculo_7", "1.0", "2.0")
    texto.tag_add("versiculo_8", "2.0", "3.0")
    try:
        yield raiz, texto
    finally:
        raiz.destroy()


def test_tags_reales_priorizan_la_marca_sobre_la_seleccion(
    texto_real: tuple[tk.Tk, tk.Text],
) -> None:
    """Con Tk real, la selección marcada no tapa el color guardado."""
    _, texto = texto_real
    vista = object.__new__(VentanaPrincipal)
    vista._texto = texto
    vista._fuente_lectura = ("Georgia", 14)
    vista._fuente_numero = ("Georgia", 10, "bold")
    vista._configurar_tags_texto()

    assert (
        texto.tag_cget("marca_dorado", "background").lower()
        == COLORES_MARCADOR["dorado"].lower()
    )
    assert texto.tag_cget("resaltado_marca", "background") == ""
    assert texto.tag_cget("resaltado_marca", "underline") in {True, "1", "true"}

    vista._actualizar_marca_lectura(7, COLORES_MARCADOR["dorado"])
    vista._aplicar_seleccion(texto.tag_ranges("versiculo_7"))
    assert "marca_dorado" in texto.tag_names("1.0")
    assert "resaltado_marca" in texto.tag_names("1.0")
    assert "resaltado" not in texto.tag_names("1.0")

    vista._aplicar_seleccion(texto.tag_ranges("versiculo_8"))
    assert "marca_dorado" in texto.tag_names("1.0")
    assert "resaltado" in texto.tag_names("2.0")
