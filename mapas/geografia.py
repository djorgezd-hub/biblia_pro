"""Geografía y datos de los mapas bíblicos.

Este módulo no depende de Tkinter: carga los lugares y las etapas de la vida
de Jesús, valida los datos y ofrece las conversiones entre coordenadas
geográficas y píxeles. La vista ``ui/vista_mapa.py`` consume estas funciones.

La proyección es equirectangular y deliberadamente sencilla: el mapa es plano y
cubre Israel y la región circundante. Las coordenadas se normalizan con los
límites de ``datos_lugares.json`` y se convierten al tamaño del lienzo.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Mapping

from config import RUTA_DATOS_LUGARES, RUTA_DATOS_VIAJES

logger = logging.getLogger(__name__)

ANCHO_MUNDO_POR_DEFECTO: Final[float] = 1000.0
ALTO_MUNDO_POR_DEFECTO: Final[float] = 1200.0


class ErrorMapas(Exception):
    """Error controlado al cargar o interpretar los datos de los mapas."""


@dataclass(frozen=True, slots=True)
class Limites:
    """Rectángulo geográfico que cubre el mapa."""

    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float

    def __post_init__(self) -> None:
        """Comprueba que los límites formen un rectángulo válido."""
        if self.lat_max <= self.lat_min:
            raise ValueError("lat_max debe ser mayor que lat_min")
        if self.lon_max <= self.lon_min:
            raise ValueError("lon_max debe ser mayor que lon_min")

    @property
    def ancho(self) -> float:
        """Diferencia de longitud cubierta por el mapa."""
        return self.lon_max - self.lon_min

    @property
    def alto(self) -> float:
        """Diferencia de latitud cubierta por el mapa."""
        return self.lat_max - self.lat_min


LIMITES_ISRAEL: Final[Limites] = Limites(
    lat_min=30.8,
    lat_max=33.7,
    lon_min=34.0,
    lon_max=36.6,
)


@dataclass(frozen=True, slots=True)
class Lugar:
    """Lugar bíblico con su posición y su referencia."""

    id: str
    nombre: str
    latitud: float
    longitud: float
    pasaje: str
    descripcion: str
    region: str = ""


@dataclass(frozen=True, slots=True)
class Etapa:
    """Etapa cronológica de la vida de Jesús y su recorrido."""

    id: str
    nombre: str
    orden: int
    descripcion: str
    lugares: tuple[str, ...]
    ruta: tuple[str, ...]
    color: str = "#D4AF37"
    pasaje: str = ""


@dataclass(frozen=True, slots=True)
class DatosMapa:
    """Lugares, etapas y límites cargados desde los archivos JSON."""

    lugares: Mapping[str, Lugar]
    etapas: tuple[Etapa, ...]
    limites: Limites = LIMITES_ISRAEL


def _leer_json(ruta: str | Path) -> Any:
    """Lee un archivo JSON y traduce los errores a ``ErrorMapas``."""
    camino = Path(ruta)
    try:
        texto = camino.read_text(encoding="utf-8")
    except OSError as exc:
        raise ErrorMapas(f"No se pudo leer {camino.name}: {exc}") from exc
    try:
        return json.loads(texto)
    except json.JSONDecodeError as exc:
        raise ErrorMapas(
            f"El archivo {camino.name} no contiene JSON válido: {exc}"
        ) from exc


def _texto(valor: Any, campo: str, *, obligatorio: bool = True) -> str:
    """Convierte un valor JSON en texto limpio y valida que no esté vacío."""
    if valor is None:
        if obligatorio:
            raise ErrorMapas(f"Falta el campo «{campo}».")
        return ""
    limpio = " ".join(str(valor).split())
    if obligatorio and not limpio:
        raise ErrorMapas(f"El campo «{campo}» no puede estar vacío.")
    return limpio


def _numero(valor: Any, campo: str) -> float:
    """Convierte un valor JSON en número y valida el resultado."""
    try:
        return float(valor)
    except (TypeError, ValueError) as exc:
        raise ErrorMapas(f"El campo «{campo}» debe ser numérico.") from exc


def _lista_ids(
    valor: Any,
    campo: str,
    *,
    permitir_repetidos: bool = False,
) -> tuple[str, ...]:
    """Convierte una lista JSON en una tupla de identificadores."""
    if not isinstance(valor, list) or not valor:
        raise ErrorMapas(f"El campo «{campo}» debe ser una lista no vacía.")
    ids: list[str] = []
    for elemento in valor:
        limpio = _texto(elemento, campo)
        if not permitir_repetidos and limpio in ids:
            raise ErrorMapas(
                f"El campo «{campo}» repite el identificador «{limpio}»."
            )
        ids.append(limpio)
    return tuple(ids)


def _limites_desde_json(
    datos: Mapping[str, Any],
    por_defecto: Limites,
) -> Limites:
    """Lee los límites opcionales del archivo de lugares."""
    bruto = datos.get("limites")
    if not isinstance(bruto, Mapping):
        return por_defecto
    try:
        return Limites(
            lat_min=_numero(bruto["lat_min"], "limites.lat_min"),
            lat_max=_numero(bruto["lat_max"], "limites.lat_max"),
            lon_min=_numero(bruto["lon_min"], "limites.lon_min"),
            lon_max=_numero(bruto["lon_max"], "limites.lon_max"),
        )
    except KeyError as exc:
        raise ErrorMapas(
            "Los límites del mapa deben incluir lat_min, lat_max, lon_min y "
            "lon_max."
        ) from exc


def cargar_lugares(
    ruta: str | Path = RUTA_DATOS_LUGARES,
) -> tuple[dict[str, Lugar], Limites]:
    """Carga los lugares bíblicos y los límites geográficos.

    Args:
        ruta: Archivo JSON con la lista de lugares.

    Returns:
        Un diccionario de lugares por identificador y los límites del mapa.

    Raises:
        ErrorMapas: Si el archivo falta, no es válido o tiene campos erróneos.
    """
    datos = _leer_json(ruta)
    if isinstance(datos, Mapping):
        lista = datos.get("lugares")
    else:
        lista = datos
    if not isinstance(lista, list) or not lista:
        raise ErrorMapas("El archivo de lugares no contiene una lista válida.")

    lugares: dict[str, Lugar] = {}
    for indice, bruto in enumerate(lista, start=1):
        if not isinstance(bruto, Mapping):
            raise ErrorMapas(f"El lugar #{indice} no es un objeto JSON.")
        lugar_id = _texto(bruto.get("id"), "id")
        if lugar_id in lugares:
            raise ErrorMapas(f"El identificador «{lugar_id}» está repetido.")
        lugares[lugar_id] = Lugar(
            id=lugar_id,
            nombre=_texto(bruto.get("nombre"), "nombre"),
            latitud=_numero(bruto.get("latitud"), "latitud"),
            longitud=_numero(bruto.get("longitud"), "longitud"),
            pasaje=_texto(bruto.get("pasaje"), "pasaje"),
            descripcion=_texto(bruto.get("descripcion"), "descripcion"),
            region=_texto(bruto.get("region"), "region", obligatorio=False),
        )

    limites = (
        _limites_desde_json(datos, LIMITES_ISRAEL)
        if isinstance(datos, Mapping)
        else LIMITES_ISRAEL
    )
    return lugares, limites


def cargar_etapas(
    ruta: str | Path = RUTA_DATOS_VIAJES,
) -> tuple[Etapa, ...]:
    """Carga y ordena las etapas de la vida de Jesús.

    Raises:
        ErrorMapas: Si el archivo falta o alguna etapa está mal formada.
    """
    datos = _leer_json(ruta)
    if isinstance(datos, Mapping):
        lista = datos.get("etapas")
    else:
        lista = datos
    if not isinstance(lista, list) or not lista:
        raise ErrorMapas("El archivo de viajes no contiene una lista válida.")

    etapas: list[Etapa] = []
    ids: set[str] = set()
    ordenes: set[int] = set()
    for indice, bruto in enumerate(lista, start=1):
        if not isinstance(bruto, Mapping):
            raise ErrorMapas(f"La etapa #{indice} no es un objeto JSON.")
        etapa_id = _texto(bruto.get("id"), "id")
        if etapa_id in ids:
            raise ErrorMapas(f"El identificador «{etapa_id}» está repetido.")
        try:
            orden = int(bruto.get("orden"))
        except (TypeError, ValueError) as exc:
            raise ErrorMapas(
                f"La etapa «{etapa_id}» no tiene un orden numérico."
            ) from exc
        if orden in ordenes:
            raise ErrorMapas(f"El orden {orden} está repetido entre etapas.")
        ids.add(etapa_id)
        ordenes.add(orden)

        lugares = _lista_ids(bruto.get("lugares"), "lugares")
        ruta_bruta = bruto.get("ruta")
        ruta = (
            _lista_ids(ruta_bruta, "ruta", permitir_repetidos=True)
            if ruta_bruta is not None
            else lugares
        )
        etapas.append(
            Etapa(
                id=etapa_id,
                nombre=_texto(bruto.get("nombre"), "nombre"),
                orden=orden,
                descripcion=_texto(
                    bruto.get("descripcion"), "descripcion"
                ),
                lugares=lugares,
                ruta=ruta,
                color=_texto(
                    bruto.get("color"), "color", obligatorio=False
                )
                or "#D4AF37",
                pasaje=_texto(
                    bruto.get("pasaje"), "pasaje", obligatorio=False
                ),
            )
        )

    etapas.sort(key=lambda etapa: etapa.orden)
    return tuple(etapas)


def cargar_datos(
    ruta_lugares: str | Path = RUTA_DATOS_LUGARES,
    ruta_viajes: str | Path = RUTA_DATOS_VIAJES,
) -> DatosMapa:
    """Carga lugares y etapas y comprueba que todas las referencias existan.

    Raises:
        ErrorMapas: Si los archivos no son válidos o una etapa apunta a un
            lugar desconocido.
    """
    lugares, limites = cargar_lugares(ruta_lugares)
    etapas = cargar_etapas(ruta_viajes)

    for etapa in etapas:
        for lugar_id in (*etapa.lugares, *etapa.ruta):
            if lugar_id not in lugares:
                raise ErrorMapas(
                    f"La etapa «{etapa.nombre}» hace referencia al lugar "
                    f"desconocido «{lugar_id}»."
                )

    return DatosMapa(lugares=lugares, etapas=etapas, limites=limites)


def seleccionar_lugares_por_etapa(
    etapa: Etapa,
    lugares: Mapping[str, Lugar],
) -> tuple[Lugar, ...]:
    """Devuelve los lugares de una etapa en el orden en que fueron definidos.

    Los identificadores desconocidos se omiten para que un dato incompleto no
    impida mostrar el resto de la etapa.
    """
    return tuple(
        lugares[lugar_id]
        for lugar_id in etapa.lugares
        if lugar_id in lugares
    )


def seleccionar_ruta_por_etapa(
    etapa: Etapa,
    lugares: Mapping[str, Lugar],
) -> tuple[Lugar, ...]:
    """Devuelve los lugares del recorrido de una etapa, en orden."""
    return tuple(
        lugares[lugar_id]
        for lugar_id in etapa.ruta
        if lugar_id in lugares
    )


def proyectar_coordenadas(
    latitud: float,
    longitud: float,
    ancho: float,
    alto: float,
    limites: Limites = LIMITES_ISRAEL,
) -> tuple[float, float]:
    """Convierte latitud y longitud en píxeles de un mapa plano.

    La esquina noroeste (``lat_max``, ``lon_min``) se proyecta en ``(0, 0)`` y
    la sureste (``lat_min``, ``lon_max``) en ``(ancho, alto)``.

    Args:
        latitud: Latitud del punto.
        longitud: Longitud del punto.
        ancho: Ancho del lienzo en píxeles.
        alto: Alto del lienzo en píxeles.
        limites: Rectángulo geográfico representado.

    Returns:
        La posición ``(x, y)`` en píxeles.

    Raises:
        ValueError: Si el tamaño del lienzo no es positivo.
    """
    if ancho <= 0 or alto <= 0:
        raise ValueError("El ancho y el alto del mapa deben ser positivos.")
    x = (longitud - limites.lon_min) / limites.ancho * ancho
    y = (limites.lat_max - latitud) / limites.alto * alto
    return x, y


@dataclass(slots=True)
class TransformacionMapa:
    """Escala y desplazamiento del mapa para el zoom y el arrastre.

    Las coordenadas base se calculan con ``proyectar_coordenadas`` sobre el
    tamaño del lienzo. Después se aplica el zoom y el desplazamiento.
    """

    ancho: float = ANCHO_MUNDO_POR_DEFECTO
    alto: float = ALTO_MUNDO_POR_DEFECTO
    limites: Limites = LIMITES_ISRAEL
    escala: float = 1.0
    desplazamiento_x: float = 0.0
    desplazamiento_y: float = 0.0
    escala_min: float = 1.0
    escala_max: float = 10.0

    def __post_init__(self) -> None:
        """Valida la configuración inicial y limita el desplazamiento."""
        if self.ancho <= 0 or self.alto <= 0:
            raise ValueError("El ancho y el alto del mapa deben ser positivos.")
        if self.escala_min <= 0 or self.escala_max < self.escala_min:
            raise ValueError("El rango de escala del mapa no es válido.")
        self.escala = self._limitar_escala(self.escala)
        self.limitar_desplazamiento()

    @property
    def ancho_escalado(self) -> float:
        """Ancho del mapa después de aplicar el zoom."""
        return self.ancho * self.escala

    @property
    def alto_escalado(self) -> float:
        """Alto del mapa después de aplicar el zoom."""
        return self.alto * self.escala

    def _limitar_escala(self, escala: float) -> float:
        """Mantiene la escala dentro del rango permitido."""
        return min(max(float(escala), self.escala_min), self.escala_max)

    def proyectar_base(self, latitud: float, longitud: float) -> tuple[float, float]:
        """Proyecta una coordenada geográfica sin aplicar zoom ni arrastre."""
        return proyectar_coordenadas(
            latitud, longitud, self.ancho, self.alto, self.limites
        )

    def a_pantalla(self, x: float, y: float) -> tuple[float, float]:
        """Convierte una coordenada base del mapa en píxeles de pantalla."""
        return (
            x * self.escala + self.desplazamiento_x,
            y * self.escala + self.desplazamiento_y,
        )

    def a_mundo(self, x: float, y: float) -> tuple[float, float]:
        """Convierte píxeles de pantalla en coordenadas base del mapa."""
        return (
            (x - self.desplazamiento_x) / self.escala,
            (y - self.desplazamiento_y) / self.escala,
        )

    def proyectar(self, latitud: float, longitud: float) -> tuple[float, float]:
        """Proyecta una coordenada geográfica a píxeles con zoom y arrastre."""
        return self.a_pantalla(*self.proyectar_base(latitud, longitud))

    def zoom(self, x: float, y: float, factor: float) -> None:
        """Acerca o aleja el mapa manteniendo fijo el punto bajo el cursor.

        Args:
            x: Coordenada horizontal del cursor.
            y: Coordenada vertical del cursor.
            factor: Multiplicador de escala; mayor que 1 acerca.

        Raises:
            ValueError: Si el factor no es positivo.
        """
        if factor <= 0:
            raise ValueError("El factor de zoom debe ser positivo.")
        mundo_x, mundo_y = self.a_mundo(x, y)
        nueva = self._limitar_escala(self.escala * factor)
        if nueva == self.escala:
            self.limitar_desplazamiento()
            return
        self.escala = nueva
        self.desplazamiento_x = x - mundo_x * nueva
        self.desplazamiento_y = y - mundo_y * nueva
        self.limitar_desplazamiento()

    def arrastrar(self, dx: float, dy: float) -> None:
        """Desplaza el mapa y evita que se aleje del lienzo."""
        self.desplazamiento_x += dx
        self.desplazamiento_y += dy
        self.limitar_desplazamiento()

    def redimensionar(self, ancho: float, alto: float) -> None:
        """Actualiza el tamaño del lienzo conservando el zoom."""
        if ancho <= 0 or alto <= 0:
            raise ValueError("El ancho y el alto del mapa deben ser positivos.")
        self.ancho = float(ancho)
        self.alto = float(alto)
        self.limitar_desplazamiento()

    def restablecer(self) -> None:
        """Vuelve al tamaño completo sin zoom ni desplazamiento."""
        self.escala = 1.0
        self.desplazamiento_x = 0.0
        self.desplazamiento_y = 0.0

    def limitar_desplazamiento(self) -> None:
        """Mantiene el mapa cubriendo el lienzo cuando hay zoom."""
        if self.ancho_escalado <= self.ancho:
            self.desplazamiento_x = (self.ancho - self.ancho_escalado) / 2
        else:
            self.desplazamiento_x = min(
                0.0,
                max(self.ancho - self.ancho_escalado, self.desplazamiento_x),
            )

        if self.alto_escalado <= self.alto:
            self.desplazamiento_y = (self.alto - self.alto_escalado) / 2
        else:
            self.desplazamiento_y = min(
                0.0,
                max(self.alto - self.alto_escalado, self.desplazamiento_y),
            )


__all__ = [
    "ANCHO_MUNDO_POR_DEFECTO",
    "ALTO_MUNDO_POR_DEFECTO",
    "DatosMapa",
    "ErrorMapas",
    "Etapa",
    "LIMITES_ISRAEL",
    "Limites",
    "Lugar",
    "TransformacionMapa",
    "cargar_datos",
    "cargar_etapas",
    "cargar_lugares",
    "proyectar_coordenadas",
    "seleccionar_lugares_por_etapa",
    "seleccionar_ruta_por_etapa",
]
