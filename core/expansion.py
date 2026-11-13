"""Expansión de consultas con sinónimos y concordancia.

El nivel 2 de la búsqueda combina dos fuentes de datos locales:

* ``data/sinonimos.json``: temas bíblicos con palabras relacionadas.
* ``data/concordancia.json``: selección del diccionario de Strong con glosas
  en español.

La expansión no altera las frases entre comillas ni los operadores ``AND``,
``OR`` y ``NOT``. Cada palabra reconocida se sustituye por un grupo entre
paréntesis que conserva el término original y añade sinónimos con prefijo
``*`` para cubrir las inflexiones que FTS5 no resuelve por sí solo.
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from config import RUTA_CONCORDANCIA, RUTA_SINONIMOS

logger = logging.getLogger(__name__)

OPERADORES: Final[frozenset[str]] = frozenset({"AND", "OR", "NOT"})

# Palabras funcionales que se descartan al expandir una consulta en lenguaje
# natural. No se eliminan negaciones para no cambiar el sentido de la frase.
PALABRAS_VACIAS: Final[frozenset[str]] = frozenset(
    {
        "a",
        "al",
        "algo",
        "algun",
        "alguna",
        "algunas",
        "alguno",
        "algunos",
        "como",
        "con",
        "cuando",
        "de",
        "del",
        "desde",
        "donde",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "ese",
        "eso",
        "esta",
        "estan",
        "este",
        "esto",
        "estoy",
        "fue",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "mucho",
        "muy",
        "nos",
        "o",
        "para",
        "pero",
        "por",
        "que",
        "se",
        "ser",
        "si",
        "sin",
        "sobre",
        "son",
        "su",
        "sus",
        "tengo",
        "tiene",
        "tienen",
        "tu",
        "tus",
        "un",
        "una",
        "unas",
        "uno",
        "unos",
        "y",
        "ya",
    }
)

PATRON_TOKEN: Final[re.Pattern[str]] = re.compile(r'"([^"]*)"|([()])|([^\s()]+)')


def normalizar(texto: str) -> str:
    """Devuelve el texto en minúsculas y sin signos diacríticos."""
    descompuesto = unicodedata.normalize("NFKD", texto.casefold())
    return "".join(caracter for caracter in descompuesto if not unicodedata.combining(caracter))


def tokenizar(consulta: str) -> list[tuple[str, str]]:
    """Divide una consulta en frases, paréntesis y palabras.

    Returns:
        Una lista de pares ``(tipo, valor)`` donde ``tipo`` es ``"frase"``,
        ``"parentesis"`` o ``"palabra"``.
    """
    tokens: list[tuple[str, str]] = []
    for coincidencia in PATRON_TOKEN.finditer(consulta):
        frase, parentesis, palabra = coincidencia.groups()
        if frase is not None:
            tokens.append(("frase", frase))
        elif parentesis is not None:
            tokens.append(("parentesis", parentesis))
        elif palabra is not None:
            tokens.append(("palabra", palabra))
    return tokens


def _limpiar_palabra(palabra: str) -> str:
    """Reduce una palabra a letras y dígitos Unicode."""
    return re.sub(r"[^\w]", "", palabra, flags=re.UNICODE)


def _palabras_de_clave(clave: str) -> tuple[str, ...]:
    """Divide una glosa en palabras individuales útiles para el índice."""
    partes = re.findall(r"[^\W\d_]+", clave, flags=re.UNICODE)
    return tuple(
        parte
        for parte in partes
        if len(parte) > 2 and normalizar(parte) not in PALABRAS_VACIAS
    )


def _prefijo(palabra: str) -> str:
    """Convierte una palabra en un término FTS con prefijo cuando es seguro."""
    limpia = normalizar(_limpiar_palabra(palabra))
    if not limpia:
        return ""
    if len(limpia) >= 4:
        return f"{limpia}*"
    return f'"{limpia}"'


@dataclass(frozen=True, slots=True)
class Tema:
    """Tema bíblico con su vocabulario relacionado."""

    clave: str
    etiqueta: str
    palabras: tuple[str, ...]
    referencias: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EntradaConcordancia:
    """Entrada de la concordancia de Strong."""

    codigo: str
    idioma: str
    lema: str
    transliteracion: str
    definicion: str
    palabras_clave: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Expansion:
    """Resultado de expandir una consulta."""

    consulta_original: str
    consulta_expandida: str
    temas: tuple[str, ...] = ()
    palabras_anadidas: tuple[str, ...] = ()
    concordancias: tuple[EntradaConcordancia, ...] = ()

    @property
    def fue_expandida(self) -> bool:
        """Indica si la consulta cambió respecto del texto original."""
        return self.consulta_expandida != self.consulta_original


class Concordancia:
    """Índice de búsqueda sobre la selección del diccionario de Strong."""

    def __init__(self, ruta: str | Path = RUTA_CONCORDANCIA) -> None:
        self.ruta = Path(ruta)
        self.entradas: tuple[EntradaConcordancia, ...] = ()
        self._indice: dict[str, list[EntradaConcordancia]] = {}
        self._cargar()

    def _cargar(self) -> None:
        """Lee el JSON y construye el índice de palabras clave."""
        if not self.ruta.exists():
            logger.warning("No se encontró la concordancia en %s", self.ruta)
            return
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.exception("No se pudo leer la concordancia %s", self.ruta)
            return

        entradas: list[EntradaConcordancia] = []
        for bruto in datos.get("entradas", []):
            try:
                entrada = EntradaConcordancia(
                    codigo=str(bruto["codigo"]),
                    idioma=str(bruto.get("idioma", "")),
                    lema=str(bruto.get("lema", "")),
                    transliteracion=str(bruto.get("transliteracion", "")),
                    definicion=str(bruto.get("definicion", "")),
                    palabras_clave=tuple(
                        str(palabra) for palabra in bruto.get("palabras_clave", [])
                    ),
                )
            except (KeyError, TypeError):
                logger.warning("Entrada de concordancia inválida: %r", bruto)
                continue
            entradas.append(entrada)
            for palabra in entrada.palabras_clave:
                for parte in _palabras_de_clave(palabra):
                    clave = normalizar(parte)
                    if clave:
                        self._indice.setdefault(clave, []).append(entrada)

        self.entradas = tuple(entradas)
        logger.debug("Concordancia cargada con %s entradas", len(self.entradas))

    def buscar(self, palabra: str) -> tuple[EntradaConcordancia, ...]:
        """Devuelve las entradas cuyas glosas contienen la palabra."""
        clave = normalizar(_limpiar_palabra(palabra))
        return tuple(self._indice.get(clave, ()))

    def relacionados(self, palabra: str, limite: int = 3) -> tuple[str, ...]:
        """Devuelve palabras clave relacionadas según la concordancia."""
        clave = normalizar(_limpiar_palabra(palabra))
        relacionadas: list[str] = []
        vistas: set[str] = set()
        for entrada in self._indice.get(clave, ()):
            for candidata in entrada.palabras_clave:
                for parte in _palabras_de_clave(candidata):
                    normalizada = normalizar(parte)
                    if not normalizada or normalizada == clave or normalizada in vistas:
                        continue
                    vistas.add(normalizada)
                    relacionadas.append(parte)
                    if len(relacionadas) >= limite:
                        return tuple(relacionadas)
        return tuple(relacionadas)


class ExpansorSinonimos:
    """Expande consultas con los temas y la concordancia locales."""

    def __init__(
        self,
        ruta: str | Path = RUTA_SINONIMOS,
        *,
        ruta_concordancia: str | Path | None = RUTA_CONCORDANCIA,
        max_sinonimos: int = 6,
        quitar_vacias: bool = True,
    ) -> None:
        self.ruta = Path(ruta)
        self.max_sinonimos = max(1, int(max_sinonimos))
        self.quitar_vacias = quitar_vacias
        self.temas: dict[str, Tema] = {}
        self._indice: dict[str, list[str]] = {}
        self.concordancia: Concordancia | None = None
        self._cargar()
        if ruta_concordancia is not None:
            self.concordancia = Concordancia(ruta_concordancia)

    def _cargar(self) -> None:
        """Lee los temas y construye el índice de palabras."""
        if not self.ruta.exists():
            logger.warning("No se encontró el archivo de sinónimos %s", self.ruta)
            return
        try:
            datos = json.loads(self.ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            logger.exception("No se pudo leer el archivo de sinónimos %s", self.ruta)
            return

        for clave, bruto in datos.get("temas", {}).items():
            try:
                tema = Tema(
                    clave=str(clave),
                    etiqueta=str(bruto.get("etiqueta", clave)),
                    palabras=tuple(str(p) for p in bruto.get("palabras", [])),
                    referencias=tuple(str(r) for r in bruto.get("referencias", [])),
                )
            except (AttributeError, TypeError):
                logger.warning("Tema de sinónimos inválido: %r", clave)
                continue
            self.temas[tema.clave] = tema
            for palabra in tema.palabras:
                indice = normalizar(_limpiar_palabra(palabra))
                if indice:
                    self._indice.setdefault(indice, []).append(tema.clave)

    def temas_de(self, consulta: str) -> tuple[str, ...]:
        """Devuelve las claves de los temas detectados en la consulta."""
        detectados: list[str] = []
        for tipo, valor in tokenizar(consulta):
            if tipo != "palabra" or valor.upper() in OPERADORES:
                continue
            for clave in self._indice.get(normalizar(_limpiar_palabra(valor)), ()):
                if clave not in detectados:
                    detectados.append(clave)
        return tuple(detectados)

    def _sinonimos_de(self, palabra: str) -> tuple[tuple[str, ...], tuple[EntradaConcordancia, ...]]:
        """Reúne sinónimos de temas y de concordancia para una palabra."""
        clave = normalizar(_limpiar_palabra(palabra))
        temas = self._indice.get(clave, [])
        sinonimos: list[str] = []
        for tema_clave in temas:
            for candidata in self.temas[tema_clave].palabras:
                limpia = _limpiar_palabra(candidata)
                if not limpia or normalizar(limpia) == clave:
                    continue
                if limpia not in sinonimos:
                    sinonimos.append(limpia)
                if len(sinonimos) >= self.max_sinonimos:
                    break
            if len(sinonimos) >= self.max_sinonimos:
                break

        entradas: tuple[EntradaConcordancia, ...] = ()
        if self.concordancia is not None:
            entradas = self.concordancia.buscar(palabra)
            for candidata in self.concordancia.relacionados(palabra):
                if len(sinonimos) >= self.max_sinonimos:
                    break
                if candidata not in sinonimos and normalizar(candidata) != clave:
                    sinonimos.append(candidata)
        return tuple(sinonimos), entradas

    def expandir(self, consulta: str) -> Expansion:
        """Expande una consulta conservando su estructura lógica."""
        original = " ".join(consulta.split())
        if not original:
            return Expansion(original, original)

        tokens = tokenizar(original)
        tiene_operadores = any(
            tipo == "palabra" and valor.upper() in OPERADORES for tipo, valor in tokens
        )
        tiene_frases = any(tipo == "frase" for tipo, _ in tokens)

        partes: list[str] = []
        temas: list[str] = []
        anadidas: list[str] = []
        concordancias: list[EntradaConcordancia] = []
        hubo_cambio = False

        for tipo, valor in tokens:
            if tipo == "frase":
                escapada = valor.replace('"', '""')
                partes.append(f'"{escapada}"')
                continue
            if tipo == "parentesis":
                partes.append(valor)
                continue

            if valor.upper() in OPERADORES:
                partes.append(valor.upper())
                continue

            limpia = _limpiar_palabra(valor)
            if not limpia:
                continue
            clave = normalizar(limpia)

            if self.quitar_vacias and not tiene_operadores and not tiene_frases:
                if clave in PALABRAS_VACIAS:
                    continue

            sinonimos, entradas = self._sinonimos_de(limpia)
            if not sinonimos:
                partes.append(f'"{limpia}"')
                continue

            hubo_cambio = True
            for tema_clave in self._indice.get(clave, ()):
                if tema_clave not in temas:
                    temas.append(tema_clave)
            for entrada in entradas:
                if entrada not in concordancias:
                    concordancias.append(entrada)
            anadidas.extend(s for s in sinonimos if s not in anadidas)

            grupo = [f'"{limpia}"']
            for sinonimo in sinonimos:
                termino = _prefijo(sinonimo)
                if termino and termino not in grupo:
                    grupo.append(termino)
            partes.append("(" + " OR ".join(grupo) + ")")

        expandida = " ".join(partes)
        if not hubo_cambio:
            expandida = original
        return Expansion(
            consulta_original=original,
            consulta_expandida=expandida,
            temas=tuple(temas),
            palabras_anadidas=tuple(anadidas),
            concordancias=tuple(concordancias),
        )


def expandir_consulta(
    consulta: str,
    *,
    expansor: ExpansorSinonimos | None = None,
) -> Expansion:
    """Atajo para expandir una consulta con un expansor reutilizable."""
    servicio = expansor or ExpansorSinonimos()
    return servicio.expandir(consulta)


def terminos_de_consulta(consulta: str) -> tuple[str, ...]:
    """Extrae los términos buscables de una consulta, sin operadores."""
    terminos: list[str] = []
    for tipo, valor in tokenizar(consulta):
        if tipo == "frase":
            terminos.extend(_limpiar_palabra(parte) for parte in valor.split())
        elif tipo == "palabra" and valor.upper() not in OPERADORES:
            limpia = _limpiar_palabra(valor)
            if limpia:
                terminos.append(limpia)
    return tuple(termino for termino in terminos if termino)
