"""Utilidades para que los errores de la interfaz nunca cierren la aplicación.

Los callbacks de Tkinter se ejecutan dentro del bucle de eventos. Si uno lanza
una excepción, Tkinter la reporta por la consola pero la ventana sigue abierta;
sin embargo, en una aplicación empaquetada sin consola el usuario no recibe
ningún aviso. Este módulo envuelve los callbacks para registrar el error con
``logging`` y mostrar un cuadro de diálogo comprensible.
"""

from __future__ import annotations

import functools
import logging
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable, TypeVar

logger = logging.getLogger(__name__)

MARCA_CALLBACK_SEGURO = "_bibliapro_callback_seguro"

T = TypeVar("T")


def mostrar_error_callback(error: BaseException, descripcion: str) -> None:
    """Muestra un cuadro de error claro y evita que el fallo se propague.

    Args:
        error: Excepción capturada.
        descripcion: Acción que se estaba ejecutando, por ejemplo
            ``el botón «Buscar»``.
    """
    mensaje = (
        f"No se pudo completar {descripcion}.\n\n"
        f"{type(error).__name__}: {error}\n\n"
        "La aplicación sigue abierta. Revisa el registro para más detalles."
    )
    try:
        messagebox.showerror("Error en BibliaPro", mensaje)
    except Exception:  # noqa: BLE001 - nunca debe fallar el propio aviso
        logger.exception("No se pudo mostrar el cuadro de error")


def envolver_callback(
    funcion: Callable[..., T] | None,
    *,
    descripcion: str | None = None,
) -> Callable[..., T] | None:
    """Envuelve un callback para capturar, registrar y avisar de sus errores.

    La función devuelta conserva el nombre y la documentación originales y se
    marca para no envolverla dos veces.

    Args:
        funcion: Callback original. Si es ``None`` o no es invocable, se
            devuelve sin cambios.
        descripcion: Texto que se muestra al usuario. Por defecto se usa el
            nombre de la función.

    Returns:
        El callback protegido, o el valor original si no se puede envolver.
    """
    if funcion is None or not callable(funcion):
        return funcion
    if getattr(funcion, MARCA_CALLBACK_SEGURO, False):
        return funcion

    etiqueta = descripcion or getattr(funcion, "__name__", "la acción")

    @functools.wraps(funcion)
    def _callback_seguro(*args: Any, **kwargs: Any) -> T | None:
        try:
            return funcion(*args, **kwargs)
        except Exception as error:  # noqa: BLE001 - se informa al usuario
            logger.exception("Error no controlado al ejecutar %s", etiqueta)
            mostrar_error_callback(error, etiqueta)
            return None

    setattr(_callback_seguro, MARCA_CALLBACK_SEGURO, True)
    return _callback_seguro


def manejar_excepcion_tk(
    tipo: type[BaseException],
    valor: BaseException,
    traza: Any,
) -> None:
    """Manejador para ``report_callback_exception`` de las ventanas Tk.

    Se usa como red de seguridad para los eventos que no pasan por un botón
    (por ejemplo, un clic sobre el lienzo o una tecla).
    """
    logger.error(
        "Excepción no controlada en la interfaz",
        exc_info=(tipo, valor, traza),
    )
    mostrar_error_callback(valor, "una acción de la interfaz")


def instalar_manejador_global(ventana: tk.Misc) -> None:
    """Instala el manejador de excepciones de Tkinter en una ventana.

    Tkinter llama a ``report_callback_exception`` cuando un callback lanza una
    excepción. Sobrescribirlo permite registrar y avisar de forma uniforme.

    Args:
        ventana: Ventana o widget Tk donde se instala el manejador.
    """
    def _reportar(
        tipo: type[BaseException],
        valor: BaseException,
        traza: Any,
    ) -> None:
        manejar_excepcion_tk(tipo, valor, traza)

    try:
        ventana.report_callback_exception = _reportar  # type: ignore[method-assign]
    except (AttributeError, tk.TclError):
        logger.debug("No se pudo instalar el manejador global de Tkinter")


__all__ = [
    "MARCA_CALLBACK_SEGURO",
    "envolver_callback",
    "instalar_manejador_global",
    "manejar_excepcion_tk",
    "mostrar_error_callback",
]
