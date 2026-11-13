"""Búsqueda de versículos por palabras (nivel 1) y sinónimos (nivel 2).

La consulta se traduce a la sintaxis de FTS5. Se admiten:

* palabras sueltas, que se combinan con ``AND`` implícito;
* frases entre comillas dobles, por ejemplo ``"en el principio"``;
* los operadores ``AND``, ``OR`` y ``NOT``;
* prefijos con asterisco, por ejemplo ``temer*``;
* paréntesis para agrupar expresiones.

La expansión con sinónimos y concordancia se aplica antes de construir la
consulta FTS y puede desactivarse con ``expandir=False``.
"""

from __future__ import annotations

import logging
import re
import sqlite3
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Iterable

from config import LIMITE_RESULTADOS_BUSQUEDA, RUTA_BASE_DATOS
from core.database import Database, ErrorBaseDatos
from core.expansion import (
    OPERADORES,
    ExpansorSinonimos,
    _limpiar_palabra,
    terminos_de_consulta,
    tokenizar,
)

logger = logging.getLogger(__name__)

LIMITE_MAXIMO: Final[int] = 1000

VARIANTES_ACENTO: Final[dict[str, str]] = {
    "a": "aáàäâ",
    "e": "eéèëê",
    "i": "iíìïî",
    "o": "oóòöô",
    "u": "uúùüû",
    "n": "nñ",
    "c": "cç",
    "y": "yýÿ",
}


class ErrorBusqueda(Exception):
    """Error controlado del servicio de búsqueda."""


@dataclass(frozen=True, slots=True)
class Resultado:
    """Un versículo encontrado por cualquiera de los niveles de búsqueda."""

    versiculo_id: int
    libro_id: int
    libro: str
    abreviatura: str
    capitulo: int
    numero: int
    texto: str
    puntuacion: float = 0.0
    origen: str = "palabras"
    resaltados: tuple[tuple[int, int], ...] = field(default_factory=tuple)

    @property
    def referencia(self) -> str:
        """Referencia legible, por ejemplo ``Salmos 23:4``."""
        return f"{self.libro} {self.capitulo}:{self.numero}"


def _preparar_termino(palabra: str) -> str | None:
    """Convierte una palabra suelta en un término FTS5 seguro."""
    prefijo = palabra.endswith("*")
    base = palabra[:-1] if prefijo else palabra
    limpia = _limpiar_palabra(base)
    if not limpia:
        return None
    termino = f'"{limpia}"'
    if prefijo:
        termino += "*"
    return termino


def construir_consulta_fts(consulta: str) -> str | None:
    """Traduce una consulta legible a una expresión FTS5 válida.

    Args:
        consulta: Texto con palabras, frases y operadores.

    Returns:
        La expresión FTS5 o ``None`` si no contiene términos buscables.

    Examples:
        >>> construir_consulta_fts('fe AND "vida eterna"')
        '"fe" AND "vida eterna"'
    """
    tokens = tokenizar(consulta)
    salida: list[str] = []
    esperando_operando = True

    for tipo, valor in tokens:
        if tipo == "parentesis":
            if valor == "(":
                if not esperando_operando:
                    salida.append("AND")
                salida.append("(")
                esperando_operando = True
            elif salida and not esperando_operando:
                salida.append(")")
            continue

        if tipo == "frase":
            frase = " ".join(valor.split())
            if not frase:
                continue
            termino = '"' + frase.replace('"', '""') + '"'
        else:
            if valor.upper() in OPERADORES:
                operador = valor.upper()
                if esperando_operando:
                    # FTS5 no admite NOT unario: "a AND NOT b" pasa a "a NOT b".
                    if operador == "NOT" and salida and salida[-1] == "AND":
                        salida[-1] = "NOT"
                    continue
                salida.append(operador)
                esperando_operando = True
                continue
            termino = _preparar_termino(valor)
            if termino is None:
                continue

        if not esperando_operando:
            salida.append("AND")
        salida.append(termino)
        esperando_operando = False

    while salida and (salida[-1] in OPERADORES or salida[-1] == "("):
        salida.pop()

    abiertos = sum(1 for parte in salida if parte == "(")
    cerrados = sum(1 for parte in salida if parte == ")")
    salida.extend(")" for _ in range(max(0, abiertos - cerrados)))

    if not salida:
        return None
    return " ".join(salida)


def _clase_acento(letra: str) -> str:
    """Devuelve una clase regex que acepta la letra con o sin tilde."""
    variantes = VARIANTES_ACENTO.get(letra.lower(), letra)
    return "[" + variantes + variantes.upper() + "]"


def patron_resaltado(termino: str) -> re.Pattern[str] | None:
    """Construye un patrón insensible a tildes y mayúsculas para un término."""
    limpio = _limpiar_palabra(termino)
    if len(limpio) < 2:
        return None
    cuerpo = "".join(_clase_acento(caracter) for caracter in limpio)
    sufijo = r"\w*" if len(limpio) >= 4 else ""
    return re.compile(rf"(?<!\w){cuerpo}{sufijo}(?!\w)", re.IGNORECASE)


def calcular_resaltados(
    texto: str, terminos: Iterable[str]
) -> tuple[tuple[int, int], ...]:
    """Devuelve los rangos del texto que coinciden con los términos."""
    rangos: list[tuple[int, int]] = []
    vistos: set[tuple[int, int]] = set()
    for termino in terminos:
        patron = patron_resaltado(termino)
        if patron is None:
            continue
        for coincidencia in patron.finditer(texto):
            rango = (coincidencia.start(), coincidencia.end())
            if rango not in vistos:
                vistos.add(rango)
                rangos.append(rango)
    rangos.sort()
    fusionados: list[tuple[int, int]] = []
    for inicio, fin in rangos:
        if fusionados and inicio <= fusionados[-1][1]:
            anterior_inicio, anterior_fin = fusionados[-1]
            fusionados[-1] = (anterior_inicio, max(anterior_fin, fin))
        else:
            fusionados.append((inicio, fin))
    return tuple(fusionados)


class ServicioBusqueda:
    """Ejecuta búsquedas FTS5 con expansión opcional de sinónimos."""

    def __init__(
        self,
        ruta_base_datos: str | Path = RUTA_BASE_DATOS,
        *,
        expansor: ExpansorSinonimos | None = None,
        usar_expansion: bool = True,
    ) -> None:
        self.ruta_base_datos = Path(ruta_base_datos)
        self.expansor = expansor
        self.usar_expansion = usar_expansion

    def _obtener_expansor(self) -> ExpansorSinonimos:
        """Crea el expansor de forma perezosa y reutilizable."""
        if self.expansor is None:
            self.expansor = ExpansorSinonimos()
        return self.expansor

    def buscar(
        self,
        consulta: str,
        limite: int = LIMITE_RESULTADOS_BUSQUEDA,
        *,
        expandir: bool | None = None,
    ) -> list[Resultado]:
        """Busca versículos por palabras y, opcionalmente, por sinónimos.

        Args:
            consulta: Texto introducido por el usuario.
            limite: Cantidad máxima de resultados.
            expandir: Fuerza o desactiva la expansión. Si se omite, usa la
                configuración del servicio.

        Returns:
            Resultados ordenados por relevancia y orden canónico.
        """
        texto = " ".join(consulta.split())
        if not texto:
            return []

        debe_expandir = self.usar_expansion if expandir is None else expandir
        terminos = terminos_de_consulta(texto)
        if debe_expandir:
            expansion = self._obtener_expansor().expandir(texto)
            expresion = construir_consulta_fts(expansion.consulta_expandida)
        else:
            expresion = construir_consulta_fts(texto)

        if expresion is None:
            return []

        limite_seguro = max(1, min(int(limite), LIMITE_MAXIMO))
        try:
            with Database(self.ruta_base_datos, inicializar=False) as base:
                filas = base.consultar(
                    """
                    SELECT v.id, v.libro_id, v.capitulo, v.numero, v.texto,
                           l.nombre AS libro, l.abreviatura,
                           bm25(versiculos_fts) AS relevancia
                    FROM versiculos_fts
                    JOIN versiculos AS v ON v.id = versiculos_fts.rowid
                    JOIN libros AS l ON l.id = v.libro_id
                    WHERE versiculos_fts MATCH ?
                    ORDER BY bm25(versiculos_fts), l.orden, v.capitulo, v.numero
                    LIMIT ?
                    """,
                    (expresion, limite_seguro),
                )
        except ErrorBaseDatos as exc:
            logger.exception("Error al buscar %r", texto)
            raise ErrorBusqueda(f"No se pudo completar la búsqueda: {texto}") from exc
        except sqlite3.Error as exc:
            logger.exception("Expresión FTS inválida: %s", expresion)
            raise ErrorBusqueda("La consulta de búsqueda no es válida") from exc
        except OSError as exc:
            logger.exception("No se pudo abrir la base de datos para buscar")
            raise ErrorBusqueda("No se pudo acceder a la base de datos") from exc

        resultados: list[Resultado] = []
        for fila in filas:
            contenido = str(fila["texto"])
            resultados.append(
                Resultado(
                    versiculo_id=int(fila["id"]),
                    libro_id=int(fila["libro_id"]),
                    libro=str(fila["libro"]),
                    abreviatura=str(fila["abreviatura"]),
                    capitulo=int(fila["capitulo"]),
                    numero=int(fila["numero"]),
                    texto=contenido,
                    puntuacion=-float(fila["relevancia"]),
                    origen="palabras",
                    resaltados=calcular_resaltados(contenido, terminos),
                )
            )
        return resultados

    def explicar(self, consulta: str) -> dict[str, object]:
        """Devuelve la expansión aplicada, útil para diagnóstico y pruebas."""
        texto = " ".join(consulta.split())
        expansion = self._obtener_expansor().expandir(texto)
        return {
            "original": expansion.consulta_original,
            "expandida": expansion.consulta_expandida,
            "expresion_fts": construir_consulta_fts(expansion.consulta_expandida),
            "temas": expansion.temas,
            "palabras_anadidas": expansion.palabras_anadidas,
            "concordancias": [entrada.codigo for entrada in expansion.concordancias],
        }
