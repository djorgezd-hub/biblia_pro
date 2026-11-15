"""Lanzador de las escenas 3D de BibliaPro.

El lanzador intenta abrir la página con pywebview. Si la dependencia no está
instalada o la ventana no se puede crear, abre la misma página en el navegador
predeterminado y deja constancia en el log. La aplicación principal lo ejecuta
en un proceso separado para no bloquear Tkinter.
"""

from __future__ import annotations

import argparse
import logging
import subprocess
import sys
import webbrowser
from pathlib import Path
from typing import Any, Final
from urllib.parse import quote

from config import (
    DIRECTORIO_LOGS,
    DIRECTORIO_RAIZ,
    DIRECTORIO_WEB,
    FORMATO_LOG,
    NIVEL_LOG,
    RUTA_LOG,
    TAMANO_VENTANA_WEB,
    TITULO_VENTANA_WEB,
)

logger = logging.getLogger(__name__)

RUTA_INDEX: Final[Path] = DIRECTORIO_WEB / "index.html"
TITULO: Final[str] = TITULO_VENTANA_WEB
ANCHO_VENTANA, ALTO_VENTANA = TAMANO_VENTANA_WEB


class ErrorEscenas3D(Exception):
    """Error controlado al preparar o abrir las escenas 3D."""


def configurar_logging() -> None:
    """Configura el registro en consola y en el archivo de la aplicación."""
    DIRECTORIO_LOGS.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter(FORMATO_LOG)

    consola = logging.StreamHandler()
    consola.setFormatter(formato)

    archivo = logging.FileHandler(RUTA_LOG, encoding="utf-8")
    archivo.setFormatter(formato)

    nivel = getattr(logging, NIVEL_LOG.upper(), logging.INFO)
    manejadores = [archivo]
    if sys.stderr is not None:
        manejadores.insert(0, consola)
    logging.basicConfig(level=nivel, handlers=manejadores, force=True)


def ruta_index() -> Path:
    """Devuelve la ruta de ``index.html`` y comprueba que exista.

    Raises:
        ErrorEscenas3D: Si la página web de las escenas no está disponible.
    """
    if not RUTA_INDEX.is_file():
        raise ErrorEscenas3D(
            f"No se encontró la página de escenas 3D: {RUTA_INDEX}"
        )
    return RUTA_INDEX


def construir_url(ruta: Path, escena: str | None = None) -> str:
    """Construye la URL local de la página, con la escena opcional."""
    url = Path(ruta).resolve().as_uri()
    if escena:
        url = f"{url}?escena={quote(str(escena), safe='')}"
    return url


def abrir_en_navegador(ruta: Path, escena: str | None = None) -> str:
    """Abre la página en el navegador predeterminado.

    Returns:
        La URL que se intentó abrir.
    """
    url = construir_url(ruta, escena)
    logger.info("Abriendo las escenas 3D en el navegador: %s", url)
    try:
        abierto = webbrowser.open(url)
    except Exception:  # noqa: BLE001 - el lanzador no debe romper la app
        logger.exception("No se pudo abrir el navegador predeterminado")
        return url
    if not abierto:
        logger.warning("El navegador no confirmó la apertura de %s", url)
    return url


def _importar_webview() -> Any | None:
    """Importa pywebview; devuelve ``None`` si no está disponible."""
    try:
        import webview  # type: ignore[import-not-found]
    except Exception:  # noqa: BLE001 - también cubre errores de DLL
        logger.warning(
            "pywebview no está disponible; se usará el navegador "
            "predeterminado",
            exc_info=True,
        )
        return None
    return webview


def lanzar(
    ruta: Path | None = None,
    escena: str | None = None,
    *,
    modulo_webview: Any | None = None,
) -> str:
    """Abre las escenas 3D y devuelve el modo usado.

    Args:
        ruta: Página que se abrirá. Por defecto, ``escenas3d/web/index.html``.
        escena: Identificador de la escena que se seleccionará al inicio.
        modulo_webview: Módulo compatible con pywebview. Se usa en las pruebas
            para simular la ventana nativa.

    Returns:
        ``"pywebview"`` si se abrió la ventana nativa o ``"navegador"`` si se
        usó el navegador predeterminado.

    Raises:
        ErrorEscenas3D: Si la página indicada no existe.
    """
    pagina = Path(ruta) if ruta is not None else ruta_index()
    if not pagina.is_file():
        raise ErrorEscenas3D(f"No se encontró la página de escenas 3D: {pagina}")

    modulo = (
        modulo_webview
        if modulo_webview is not None
        else _importar_webview()
    )
    if modulo is None:
        abrir_en_navegador(pagina, escena)
        return "navegador"

    url = construir_url(pagina, escena)
    try:
        modulo.create_window(
            TITULO,
            url,
            width=ANCHO_VENTANA,
            height=ALTO_VENTANA,
            min_size=(900, 600),
            background_color="#0a192f",
        )
        modulo.start()
    except Exception:  # noqa: BLE001 - se intenta el navegador como respaldo
        logger.exception(
            "pywebview no pudo abrir la ventana; se usará el navegador"
        )
        abrir_en_navegador(pagina, escena)
        return "navegador"

    logger.info("Escenas 3D abiertas con pywebview")
    return "pywebview"


def comando_lanzador(escena: str | None = None) -> list[str]:
    """Devuelve el comando que inicia el lanzador en otro proceso.

    En un ejecutable empaquetado con PyInstaller no existe ``python -m``: se
    vuelve a invocar el mismo ejecutable con ``--escenas3d`` para que
    ``main.py`` delegue en este módulo.
    """
    if getattr(sys, "frozen", False):
        comando = [sys.executable, "--escenas3d"]
    else:
        comando = [sys.executable, "-m", "escenas3d.lanzador"]
    if escena:
        comando.extend(["--escena", escena])
    return comando


def lanzar_en_proceso(escena: str | None = None) -> subprocess.Popen[bytes]:
    """Inicia las escenas 3D en un proceso independiente.

    La ventana de Tkinter no espera al lanzador: pywebview necesita su propio
    bucle de eventos y el navegador de respaldo también debe abrirse aparte.

    Args:
        escena: Identificador opcional de la escena inicial.

    Returns:
        El proceso recién creado.

    Raises:
        OSError: Si no se puede iniciar el intérprete de Python.
    """
    opciones: dict[str, Any] = {
        "cwd": str(DIRECTORIO_RAIZ),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        opciones["creationflags"] = getattr(
            subprocess, "CREATE_NO_WINDOW", 0
        )
    logger.info("Iniciando las escenas 3D en un proceso aparte")
    return subprocess.Popen(comando_lanzador(escena), **opciones)


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del proceso lanzador."""
    analizador = argparse.ArgumentParser(
        description="Abre las escenas 3D de BibliaPro."
    )
    analizador.add_argument(
        "--escena",
        default=None,
        help="Identificador de la escena que se mostrará al iniciar.",
    )
    argumentos = analizador.parse_args(argv)

    configurar_logging()
    try:
        modo = lanzar(escena=argumentos.escena)
    except ErrorEscenas3D:
        logger.exception("No se pudieron iniciar las escenas 3D")
        return 1

    logger.info("Escenas 3D finalizadas (modo %s)", modo)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "ANCHO_VENTANA",
    "ALTO_VENTANA",
    "ErrorEscenas3D",
    "RUTA_INDEX",
    "TITULO",
    "abrir_en_navegador",
    "comando_lanzador",
    "configurar_logging",
    "construir_url",
    "lanzar",
    "lanzar_en_proceso",
    "main",
    "ruta_index",
]
