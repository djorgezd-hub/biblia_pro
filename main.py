"""Punto de entrada de BibliaPro.

La interfaz gráfica se incorporará en la fase 2. Por ahora este archivo solo
expone el arranque mínimo del programa.
"""

from __future__ import annotations

import logging

from config import FORMATO_LOG, NIVEL_LOG, NOMBRE_APP, VERSION_APP

logger = logging.getLogger(__name__)


def main() -> None:
    """Inicia la aplicación.

    Pendiente de implementación: creación de la ventana principal con
    CustomTkinter y arranque de los servicios de datos.
    """
    logging.basicConfig(level=NIVEL_LOG, format=FORMATO_LOG)
    logger.info("%s %s: estructura inicial lista.", NOMBRE_APP, VERSION_APP)


if __name__ == "__main__":
    main()
