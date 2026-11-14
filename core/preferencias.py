"""Preferencias de usuario de BibliaPro.

Las preferencias se guardan en un archivo JSON pequeño. Si el archivo no
existe, está dañado o no se puede escribir, la aplicación continúa con los
valores predeterminados y registra el problema en el log.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Final

from config import RUTA_PREFERENCIAS

logger = logging.getLogger(__name__)

PREFERENCIAS_PREDETERMINADAS: Final[dict[str, Any]] = {
    "mostrar_tarjeta_diaria": True,
    "mostrar_mascota": True,
}


class ErrorPreferencias(Exception):
    """Error controlado al leer o guardar las preferencias."""


class Preferencias:
    """Almacén sencillo de preferencias persistidas en JSON."""

    def __init__(self, ruta: str | Path = RUTA_PREFERENCIAS) -> None:
        """Carga las preferencias desde disco.

        Args:
            ruta: Archivo JSON de preferencias. Si no existe, se usan los
                valores predeterminados.
        """
        self._ruta = Path(ruta).expanduser()
        self._datos: dict[str, Any] = self._cargar()

    @property
    def ruta(self) -> Path:
        """Ruta del archivo de preferencias."""
        return self._ruta

    def _cargar(self) -> dict[str, Any]:
        """Lee el archivo y combina su contenido con los valores por defecto."""
        datos: dict[str, Any] = dict(PREFERENCIAS_PREDETERMINADAS)
        if not self._ruta.is_file():
            return datos

        try:
            contenido = json.loads(self._ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.exception(
                "No se pudieron leer las preferencias; se usan los valores "
                "predeterminados: %s",
                self._ruta,
            )
            return datos

        if not isinstance(contenido, dict):
            logger.warning(
                "El archivo de preferencias no contiene un objeto: %s",
                self._ruta,
            )
            return datos

        datos.update(contenido)
        return datos

    def obtener(self, clave: str, defecto: Any = None) -> Any:
        """Devuelve el valor de una preferencia o ``defecto`` si no existe."""
        return self._datos.get(clave, defecto)

    def establecer(self, clave: str, valor: Any) -> None:
        """Actualiza una preferencia y la guarda en disco.

        Raises:
            ErrorPreferencias: Si no se puede escribir el archivo.
        """
        self._datos[clave] = valor
        self._guardar()

    def _guardar(self) -> None:
        """Escribe las preferencias de forma atómica."""
        try:
            self._ruta.parent.mkdir(parents=True, exist_ok=True)
            temporal = self._ruta.with_name(self._ruta.name + ".tmp")
            temporal.write_text(
                json.dumps(self._datos, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporal.replace(self._ruta)
        except OSError as exc:
            logger.exception("No se pudieron guardar las preferencias")
            raise ErrorPreferencias(
                f"No se pudieron guardar las preferencias en {self._ruta}"
            ) from exc

    @property
    def mostrar_tarjeta_diaria(self) -> bool:
        """Indica si la tarjeta del versículo debe abrirse al iniciar."""
        return bool(self.obtener("mostrar_tarjeta_diaria", True))

    def establecer_mostrar_tarjeta_diaria(self, valor: bool) -> None:
        """Activa o desactiva la tarjeta del versículo al iniciar."""
        self.establecer("mostrar_tarjeta_diaria", bool(valor))

    @property
    def mostrar_mascota(self) -> bool:
        """Indica si la mascota debe mostrarse en la ventana principal."""
        return bool(self.obtener("mostrar_mascota", True))

    def establecer_mostrar_mascota(self, valor: bool) -> None:
        """Activa o desactiva la mascota en la ventana principal."""
        self.establecer("mostrar_mascota", bool(valor))
