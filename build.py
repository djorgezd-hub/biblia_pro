"""Empaqueta BibliaPro con PyInstaller.

El ejecutable incluye el código Python, los recursos de ``assets``, los datos
semilla de ``data``, los JSON de ``mapas`` y la aplicación web de
``escenas3d/web``. La base de datos generada, las preferencias, los embeddings
y los registros se excluyen por defecto para no distribuir datos del usuario.

Ejemplos::

    python build.py
    python build.py --onefile
    python build.py --incluir-base-datos
    python build.py --con-ia

El modo ``--onedir`` (predeterminado) es el recomendado: la carpeta resultante
se puede copiar a una ubicación con permisos de escritura. ``--onefile`` genera
un único ejecutable, pero cada inicio se extrae en una carpeta temporal.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import sys
from pathlib import Path
from typing import Final

from config import (
    AUTOR_APP,
    DESCRIPCION_APP,
    DIRECTORIO_ASSETS,
    DIRECTORIO_DATOS,
    DIRECTORIO_MAPAS,
    DIRECTORIO_RAIZ,
    DIRECTORIO_WEB,
    NOMBRE_APP,
    VERSION_APP,
)

DIRECTORIO_BUILD: Final[Path] = DIRECTORIO_RAIZ / "build" / "empaquetado"
DIRECTORIO_DIST: Final[Path] = DIRECTORIO_RAIZ / "dist"
DIRECTORIO_TRABAJO: Final[Path] = DIRECTORIO_RAIZ / "build" / "pyinstaller"
RUTA_ENTRADA: Final[Path] = DIRECTORIO_RAIZ / "main.py"
RUTA_INDEX: Final[Path] = DIRECTORIO_WEB / "index.html"

# Archivos que se generan al usar la aplicación y no deben viajar en el paquete.
ARCHIVOS_GENERADOS: Final[frozenset[str]] = frozenset(
    {
        "biblia.db",
        "biblia.db-shm",
        "biblia.db-wal",
        "embeddings.npy",
        "embeddings.meta.json",
        "preferencias.json",
    }
)

PAQUETES_IA: Final[tuple[str, ...]] = (
    "sentence_transformers",
    "transformers",
    "torch",
    "tokenizers",
    "huggingface_hub",
    "safetensors",
)

# Dependencias transitivas de sentence-transformers que no se usan en el resto
# de la aplicación. Sin --con-ia se excluyen para que el paquete no arrastre
# PyTorch, SciPy, pandas, OpenCV ni Matplotlib.
MODULOS_PESADOS: Final[tuple[str, ...]] = (
    "pandas",
    "sklearn",
    "scipy",
    "matplotlib",
    "cv2",
)


def _verificar_requisitos() -> None:
    """Comprueba PyInstaller y los archivos que se van a empaquetar.

    Raises:
        SystemExit: Si falta una dependencia o un recurso obligatorio.
    """
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit(
            "PyInstaller no está instalado. Ejecuta: pip install pyinstaller"
        )

    faltantes = [
        ruta
        for ruta in (RUTA_ENTRADA, DIRECTORIO_ASSETS, DIRECTORIO_DATOS,
                     DIRECTORIO_MAPAS, RUTA_INDEX)
        if not ruta.exists()
    ]
    if faltantes:
        listado = "\n".join(f"  - {ruta}" for ruta in faltantes)
        raise SystemExit(f"Faltan recursos obligatorios:\n{listado}")


def _preparar_datos(incluir_base_datos: bool) -> Path:
    """Copia a ``build`` los datos que deben viajar con la aplicación.

    Args:
        incluir_base_datos: Si es ``True``, también copia la base SQLite actual
            y sus archivos auxiliares de WAL.

    Returns:
        La carpeta temporal que se añadirá como ``data`` al ejecutable.
    """
    destino = DIRECTORIO_BUILD / "data"
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True, exist_ok=True)

    for origen in DIRECTORIO_DATOS.iterdir():
        if origen.name == "logs":
            continue
        if origen.name in ARCHIVOS_GENERADOS:
            if not (incluir_base_datos and origen.name.startswith("biblia.db")):
                continue
        if origen.is_dir():
            shutil.copytree(origen, destino / origen.name)
        else:
            shutil.copy2(origen, destino / origen.name)

    return destino


def _paquete_disponible(nombre: str) -> bool:
    """Indica si un módulo se puede importar en el entorno actual."""
    try:
        return importlib.util.find_spec(nombre) is not None
    except (ImportError, ValueError):
        return False


def _argumentos(
    *,
    onefile: bool,
    limpiar: bool,
    datos_empaquetados: Path,
    destino: Path,
    con_ia: bool,
) -> list[str]:
    """Construye la línea de argumentos de PyInstaller."""
    separador = os.pathsep
    argumentos: list[str] = [
        str(RUTA_ENTRADA),
        "--name",
        NOMBRE_APP,
        "--windowed",
        "--noconfirm",
        "--distpath",
        str(destino),
        "--workpath",
        str(DIRECTORIO_TRABAJO),
        "--specpath",
        str(DIRECTORIO_TRABAJO),
        "--log-level",
        "INFO",
        "--add-data",
        f"{DIRECTORIO_ASSETS}{separador}assets",
        "--add-data",
        f"{datos_empaquetados}{separador}data",
        "--add-data",
        f"{DIRECTORIO_MAPAS}{separador}mapas",
        "--add-data",
        f"{DIRECTORIO_WEB}{separador}escenas3d/web",
        "--collect-data",
        "customtkinter",
    ]

    argumentos.append("--onefile" if onefile else "--onedir")
    if limpiar:
        argumentos.append("--clean")

    icono = DIRECTORIO_ASSETS / "icono.ico"
    if icono.is_file():
        argumentos.extend(["--icon", str(icono)])

    # Los módulos opcionales se importan de forma diferida, así que PyInstaller
    # no los detecta por sí solo.
    if _paquete_disponible("webview"):
        argumentos.extend(["--collect-all", "webview"])
    if _paquete_disponible("biblia_rust"):
        argumentos.extend(["--hidden-import", "biblia_rust"])

    if con_ia:
        for paquete in PAQUETES_IA:
            if _paquete_disponible(paquete):
                argumentos.extend(["--collect-all", paquete])
    else:
        for modulo in PAQUETES_IA + MODULOS_PESADOS:
            argumentos.extend(["--exclude-module", modulo])

    return argumentos


def construir(
    *,
    onefile: bool = False,
    limpiar: bool = True,
    incluir_base_datos: bool = False,
    con_ia: bool = False,
    destino: Path = DIRECTORIO_DIST,
    simular: bool = False,
) -> Path:
    """Ejecuta PyInstaller y devuelve la ruta del ejecutable generado.

    Args:
        onefile: Genera un único archivo en lugar de una carpeta.
        limpiar: Borra la caché de PyInstaller antes de compilar.
        incluir_base_datos: Incluye la base SQLite actual en el paquete.
        con_ia: Incluye sentence-transformers, transformers y torch.
        destino: Carpeta donde se escribirá el resultado.
        simular: Solo muestra el comando, sin compilar.

    Returns:
        La ruta del ejecutable o de la carpeta generada.
    """
    _verificar_requisitos()
    datos = _preparar_datos(incluir_base_datos)
    destino.mkdir(parents=True, exist_ok=True)
    argumentos = _argumentos(
        onefile=onefile,
        limpiar=limpiar,
        datos_empaquetados=datos,
        destino=destino,
        con_ia=con_ia,
    )

    print(f"Empaquetando {NOMBRE_APP} {VERSION_APP}: {DESCRIPCION_APP}")
    print(f"Autor: {AUTOR_APP}")
    print("Comando:", " ".join(argumentos))

    if simular:
        return destino

    from PyInstaller.__main__ import run

    run(argumentos)

    if onefile:
        sufijo = ".exe" if sys.platform == "win32" else ""
        return destino / f"{NOMBRE_APP}{sufijo}"
    return destino / NOMBRE_APP


def _analizar_argumentos(argv: list[str] | None = None) -> argparse.Namespace:
    """Lee las opciones de la línea de comandos."""
    analizador = argparse.ArgumentParser(
        description="Empaqueta BibliaPro con PyInstaller."
    )
    analizador.add_argument(
        "--onefile",
        action="store_true",
        help="Genera un único ejecutable (más lento de iniciar).",
    )
    analizador.add_argument(
        "--sin-limpiar",
        action="store_true",
        help="Reutiliza la caché de PyInstaller.",
    )
    analizador.add_argument(
        "--incluir-base-datos",
        action="store_true",
        help="Incluye data/biblia.db en el paquete.",
    )
    analizador.add_argument(
        "--con-ia",
        action="store_true",
        help="Incluye sentence-transformers, transformers y torch.",
    )
    analizador.add_argument(
        "--destino",
        type=Path,
        default=DIRECTORIO_DIST,
        help="Carpeta de salida (por defecto, dist/).",
    )
    analizador.add_argument(
        "--simular",
        action="store_true",
        help="Muestra el comando sin ejecutar PyInstaller.",
    )
    return analizador.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada del empaquetador."""
    opciones = _analizar_argumentos(argv)
    resultado = construir(
        onefile=opciones.onefile,
        limpiar=not opciones.sin_limpiar,
        incluir_base_datos=opciones.incluir_base_datos,
        con_ia=opciones.con_ia,
        destino=opciones.destino,
        simular=opciones.simular,
    )
    if not opciones.simular:
        print(f"Listo: {resultado}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
