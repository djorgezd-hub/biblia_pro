"""Punto de entrada de BibliaPro."""

from __future__ import annotations

import logging
import sys
import tkinter as tk
from tkinter import messagebox

from config import (
    DIRECTORIOS_REQUERIDOS,
    DIRECTORIO_DATOS,
    FORMATO_LOG,
    NIVEL_LOG,
    NOMBRE_APP,
    RUTA_LOG,
    VERSION_APP,
)
from core import navegacion
from core.database import Database
from core.preferencias import Preferencias
from core.versiculo_diario import ErrorVersiculoDiario, ServicioVersiculoDiario
from core.verificacion import formatear_informe, verificar_biblia
from data.importador import ImportadorBiblia
from ui.tema import aplicar_tema
from ui.ventana_principal import VentanaPrincipal

logger = logging.getLogger(__name__)


def configurar_logging() -> None:
    """Configura el registro en consola y en el archivo de la aplicación."""
    for directorio in DIRECTORIOS_REQUERIDOS:
        directorio.mkdir(parents=True, exist_ok=True)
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


def _preparar_datos(base_datos: Database) -> None:
    """Registra los libros e importa el texto de ejemplo si falta."""
    ImportadorBiblia(base_datos).registrar_libros()
    if base_datos.contar_versiculos() > 0:
        return

    ruta_ejemplo = DIRECTORIO_DATOS / "biblia_ejemplo.txt"
    if not ruta_ejemplo.is_file():
        logger.warning(
            "La base de datos está vacía y no se encontró %s", ruta_ejemplo
        )
        return

    resultado = ImportadorBiblia(base_datos).importar_archivo(ruta_ejemplo)
    logger.warning(
        "Base de datos vacía: se importaron %d versículos de ejemplo desde %s",
        resultado.versiculos_insertados,
        ruta_ejemplo.name,
    )


def _mostrar_error_fatal(mensaje: str) -> None:
    """Muestra un cuadro de error si Tkinter está disponible."""
    try:
        ventana = tk.Tk()
        ventana.withdraw()
        messagebox.showerror(NOMBRE_APP, mensaje, parent=ventana)
        ventana.destroy()
    except tk.TclError:
        logger.exception("No se pudo mostrar el cuadro de error")


def _verificar_biblia_cli() -> int:
    """Cuenta los versículos por libro y muestra el informe de cobertura."""
    configurar_logging()
    if sys.stdout is not None:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    with Database() as base_datos:
        _preparar_datos(base_datos)
        informe = verificar_biblia(base_datos)
    print(formatear_informe(informe))
    return 0 if informe.coincide else 1


def main() -> None:
    """Inicia la aplicación, recupera la última lectura y abre la ventana."""
    configurar_logging()
    aplicar_tema()
    logger.info("Iniciando %s %s", NOMBRE_APP, VERSION_APP)

    base_datos: Database | None = None
    try:
        base_datos = Database()
        _preparar_datos(base_datos)

        preferencias = Preferencias()
        servicio_diario: ServicioVersiculoDiario | None = None
        try:
            servicio_diario = ServicioVersiculoDiario(base_datos)
            servicio_diario.sembrar()
            versiculo_hoy = servicio_diario.registrar_dia()
            logger.info("Versículo del día: %s", versiculo_hoy.referencia)
        except ErrorVersiculoDiario:
            logger.exception("No se pudo preparar el versículo diario")
            servicio_diario = None

        ultima = base_datos.obtener_ultima_lectura()
        if ultima is not None:
            referencia = navegacion.limitar_referencia(
                int(ultima["libro_id"]), int(ultima["capitulo"])
            )
            logger.info(
                "Última lectura recuperada: %s %s",
                ultima["libro"],
                ultima["capitulo"],
            )
        else:
            referencia = navegacion.primera_referencia()

        ventana = VentanaPrincipal(
            base_datos,
            libro_inicial=referencia.libro_id,
            capitulo_inicial=referencia.capitulo,
            servicio_diario=servicio_diario,
            preferencias=preferencias,
        )
        logger.info(
            "Ventana principal abierta en %s %s",
            referencia.libro_id,
            referencia.capitulo,
        )
        ventana.mainloop()
    except Exception as exc:  # noqa: BLE001 - se registra y se informa al usuario
        logger.exception("Error fatal al iniciar la aplicación")
        _mostrar_error_fatal(f"No se pudo iniciar BibliaPro:\n{exc}")
        raise
    finally:
        if base_datos is not None:
            base_datos.cerrar()
        logger.info("BibliaPro finalizado")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--escenas3d":
        from escenas3d.lanzador import main as lanzador_escenas

        raise SystemExit(lanzador_escenas(sys.argv[2:]))
    if len(sys.argv) > 1 and sys.argv[1] == "--verificar-biblia":
        raise SystemExit(_verificar_biblia_cli())
    main()
