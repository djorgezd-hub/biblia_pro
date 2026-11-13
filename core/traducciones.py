"""Estructura para comparar traducciones bíblicas lado a lado.

Por ahora la aplicación solo distribuye la Reina-Valera 1909, pero el modelo
ya contempla varias traducciones para que la interfaz pueda crecer sin
cambiar su contrato.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Final, Iterable

from core.database import Database, ErrorBaseDatos

logger = logging.getLogger(__name__)

ID_TRADUCCION_BASE: Final[str] = "rv1909"


@dataclass(frozen=True, slots=True)
class Traduccion:
    """Metadatos de una traducción disponible."""

    id: str
    nombre: str
    abreviatura: str
    idioma: str = "español"
    disponible: bool = True

    @property
    def etiqueta(self) -> str:
        """Nombre corto para menús y columnas."""
        return f"{self.nombre} ({self.abreviatura})"


TRADUCCIONES: Final[tuple[Traduccion, ...]] = (
    Traduccion(
        id=ID_TRADUCCION_BASE,
        nombre="Reina-Valera 1909",
        abreviatura="RV1909",
        idioma="español",
    ),
)


def listar_traducciones() -> tuple[Traduccion, ...]:
    """Devuelve las traducciones registradas."""
    return TRADUCCIONES


def obtener_traduccion(identificador: str) -> Traduccion | None:
    """Busca una traducción por identificador o abreviatura."""
    buscado = identificador.strip().casefold()
    for traduccion in TRADUCCIONES:
        if buscado in {
            traduccion.id.casefold(),
            traduccion.abreviatura.casefold(),
        }:
            return traduccion
    return None


def comparar_versiculos(
    base_datos: Database,
    libro_id: int,
    capitulo: int,
    numero: int,
    traducciones: Iterable[str] | None = None,
) -> dict[str, str | None]:
    """Devuelve el texto del versículo para cada traducción solicitada.

    Args:
        base_datos: Conexión a la base de datos.
        libro_id: Identificador del libro.
        capitulo: Número de capítulo.
        numero: Número de versículo.
        traducciones: Identificadores que se compararán. Por defecto, todas
            las registradas.

    Returns:
        Un diccionario ``{id_traduccion: texto_o_None}``. La traducción base
        usa el texto almacenado; las traducciones futuras devolverán ``None``
        hasta que exista su propio texto.
    """
    solicitadas = (
        [traduccion.id for traduccion in TRADUCCIONES]
        if traducciones is None
        else [str(identificador) for identificador in traducciones]
    )

    try:
        fila = base_datos.obtener_versiculo(libro_id, capitulo, numero)
    except ErrorBaseDatos:
        logger.exception(
            "No se pudo consultar %s:%s:%s para comparar traducciones",
            libro_id,
            capitulo,
            numero,
        )
        return {identificador: None for identificador in solicitadas}

    texto_base = str(fila["texto"]) if fila is not None else None
    resultado: dict[str, str | None] = {}
    for identificador in solicitadas:
        traduccion = obtener_traduccion(identificador)
        if traduccion is None:
            resultado[identificador] = None
        elif traduccion.id == ID_TRADUCCION_BASE:
            resultado[traduccion.id] = texto_base
        else:
            resultado[traduccion.id] = None
    return resultado
