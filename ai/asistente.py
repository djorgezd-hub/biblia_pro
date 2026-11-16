"""Asistente bíblico basado en la API de Google Gemini.

El servicio encapsula las llamadas HTTP, la validación de respuestas y la caché
en SQLite. La clave se lee del archivo ``.env`` (cargado por ``config.py``) o de
la variable de entorno ``GEMINI_API_KEY``; si falta, el asistente queda
desactivado con un mensaje claro y la aplicación sigue funcionando con
normalidad. La clave nunca se registra en los logs ni en los mensajes de error.

Todas las respuestas incluyen un aviso de ayuda de estudio para recordar que
deben contrastarse con la Biblia y con comentarios confiables.
"""

from __future__ import annotations

import hashlib
import json
import logging
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Iterator

import requests

from config import (
    ASISTENTE_MAX_PALABRAS,
    GEMINI_MAX_TOKENS,
    GEMINI_MODELO,
    GEMINI_TIMEOUT,
    GEMINI_URL_API,
    clave_gemini,
)
from core.database import Database, ErrorBaseDatos

logger = logging.getLogger(__name__)

AVISO_ESTUDIO: Final[str] = (
    "Esta respuesta es una ayuda de estudio. Contrástala siempre con el texto "
    "bíblico y con comentarios confiables."
)

SISTEMA_EXPLICAR: Final[str] = (
    "Eres un asistente de estudio bíblico. Explica el pasaje en español con "
    "tres secciones breves: contexto histórico, significado y aplicación. "
    "Sé claro, respetuoso y evita afirmaciones dogmáticas. No inventes citas "
    "ni datos históricos. Responde en un máximo de 300 palabras."
)

SISTEMA_TEMAS: Final[str] = (
    "Eres un asistente de estudio bíblico. A partir del texto recibido, "
    "propón entre 3 y 8 temas y entre 3 y 12 palabras relacionadas. "
    "Devuelve únicamente un objeto JSON válido con las claves \"temas\" y "
    "\"palabras\", sin texto adicional ni bloques de código."
)

SISTEMA_PREGUNTA: Final[str] = (
    "Eres un asistente de estudio bíblico. Responde en español la pregunta "
    "del usuario usando el pasaje como contexto principal. Si la pregunta "
    "excede el pasaje, indícalo con humildad. No inventes citas ni datos. "
    "Mantén una respuesta breve y práctica."
)

_MENSAJE_SIN_CLAVE: Final[str] = (
    "El asistente está desactivado porque no se encontró GEMINI_API_KEY. "
    "Crea un archivo .env con la clave o define la variable de entorno y "
    "vuelve a abrir el asistente."
)


class ErrorAsistente(Exception):
    """Error controlado del asistente; nunca debe cerrar la aplicación."""


class ErrorRespuestaInvalida(ErrorAsistente):
    """La respuesta de la API no tiene el formato esperado."""


@dataclass(frozen=True, slots=True)
class RespuestaAsistente:
    """Texto devuelto por el asistente y su origen."""

    texto: str
    desde_cache: bool = False


def limitar_palabras(texto: str, maximo: int = ASISTENTE_MAX_PALABRAS) -> str:
    """Recorta un texto al número máximo de palabras indicado."""
    palabras = texto.split()
    if len(palabras) <= maximo:
        return texto.strip()
    return " ".join(palabras[:maximo]).rstrip(" ,;:.") + "…"


def extraer_json(texto: str) -> Any:
    """Extrae el primer objeto JSON de una respuesta, con o sin cercas.

    Raises:
        ErrorRespuestaInvalida: Si no hay un objeto JSON válido.
    """
    limpio = texto.strip()
    if limpio.startswith("```"):
        lineas = limpio.splitlines()
        if lineas:
            lineas = lineas[1:]
        if lineas and lineas[-1].strip().startswith("```"):
            lineas = lineas[:-1]
        limpio = "\n".join(lineas).strip()

    inicio = limpio.find("{")
    fin = limpio.rfind("}")
    if inicio == -1 or fin == -1 or fin < inicio:
        raise ErrorRespuestaInvalida(
            "La respuesta del asistente no contiene un objeto JSON válido."
        )
    try:
        return json.loads(limpio[inicio : fin + 1])
    except json.JSONDecodeError as exc:
        raise ErrorRespuestaInvalida(
            "La respuesta del asistente no es un JSON válido."
        ) from exc


def _limpiar_lista(valor: Any) -> list[str]:
    """Convierte una lista JSON en una lista de cadenas únicas y no vacías."""
    if not isinstance(valor, list):
        return []
    resultado: list[str] = []
    vistas: set[str] = set()
    for elemento in valor:
        if not isinstance(elemento, str):
            continue
        limpio = " ".join(elemento.split())
        clave = limpio.casefold()
        if limpio and clave not in vistas:
            vistas.add(clave)
            resultado.append(limpio)
    return resultado


def validar_sugerencia(datos: Any) -> tuple[list[str], list[str]]:
    """Valida el JSON de temas y devuelve ``(temas, palabras)``.

    Raises:
        ErrorRespuestaInvalida: Si faltan las listas o están vacías.
    """
    if not isinstance(datos, dict):
        raise ErrorRespuestaInvalida(
            "La sugerencia de temas debe ser un objeto JSON."
        )

    temas = _limpiar_lista(datos.get("temas"))
    palabras = _limpiar_lista(
        datos.get("palabras", datos.get("palabras_relacionadas"))
    )
    if not temas:
        raise ErrorRespuestaInvalida(
            "La sugerencia de temas no incluye una lista válida de temas."
        )
    if not palabras:
        raise ErrorRespuestaInvalida(
            "La sugerencia de temas no incluye palabras relacionadas."
        )
    return temas, palabras


def _con_aviso(texto: str) -> str:
    """Añade el aviso de estudio si todavía no está presente."""
    limpio = texto.strip()
    if AVISO_ESTUDIO.casefold() in limpio.casefold():
        return limpio
    return f"{limpio}\n\n{AVISO_ESTUDIO}" if limpio else AVISO_ESTUDIO


class AsistenteBiblico:
    """Cliente de la API de Gemini con caché local de explicaciones."""

    def __init__(
        self,
        base_datos: Database | None = None,
        *,
        ruta_base_datos: str | Path | None = None,
        api_key: str | None = None,
        modelo: str | None = None,
        url_api: str | None = None,
        timeout: float | None = None,
        max_tokens: int | None = None,
        max_palabras: int | None = None,
        sesion: Any | None = None,
    ) -> None:
        """Crea el asistente.

        Args:
            base_datos: Conexión existente para la caché. Útil en pruebas y en
                código de un solo hilo.
            ruta_base_datos: Ruta de la base. Si se indica, la caché abre una
                conexión nueva por operación, segura desde hilos secundarios.
            api_key: Clave de Gemini. Si se omite, se lee del entorno.
            modelo: Modelo de Gemini. Por defecto, el de ``config.py``.
            url_api: URL base de los modelos de Gemini.
            timeout: Segundos de espera para la petición HTTP.
            max_tokens: Límite de tokens de la respuesta.
            max_palabras: Límite de palabras de las explicaciones.
            sesion: Objeto con ``post`` compatible con ``requests``. Se usa en
                las pruebas para simular la API sin hacer llamadas reales.
        """
        self._base_datos = base_datos
        self._ruta_base_datos = (
            Path(ruta_base_datos) if ruta_base_datos is not None else None
        )
        clave = api_key if api_key is not None else clave_gemini()
        self._api_key = (clave or "").strip()
        self._modelo = modelo or GEMINI_MODELO
        self._url_api = url_api or GEMINI_URL_API
        self._timeout = GEMINI_TIMEOUT if timeout is None else float(timeout)
        self._max_tokens = (
            GEMINI_MAX_TOKENS if max_tokens is None else int(max_tokens)
        )
        self._max_palabras = (
            ASISTENTE_MAX_PALABRAS
            if max_palabras is None
            else max(1, int(max_palabras))
        )
        self._sesion = sesion

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------

    @property
    def disponible(self) -> bool:
        """Indica si hay una clave configurada para llamar a la API."""
        return bool(self._api_key)

    @property
    def mensaje_disponibilidad(self) -> str:
        """Mensaje claro sobre el estado del asistente."""
        if self.disponible:
            return "Asistente listo. Las respuestas son una ayuda de estudio."
        return _MENSAJE_SIN_CLAVE

    # ------------------------------------------------------------------
    # Operaciones públicas
    # ------------------------------------------------------------------

    def explicar_pasaje(
        self, referencia: str, texto: str
    ) -> RespuestaAsistente:
        """Explica un pasaje y reutiliza la caché cuando ya fue explicado.

        Args:
            referencia: Referencia legible, por ejemplo ``Juan 3:16``.
            texto: Texto del pasaje.

        Returns:
            La explicación con el aviso de estudio y si vino de la caché.

        Raises:
            ErrorAsistente: Si faltan datos o la API no está disponible.
        """
        referencia_limpia = " ".join(referencia.split())
        texto_limpio = texto.strip()
        if not referencia_limpia:
            raise ErrorAsistente("No se indicó la referencia del pasaje.")
        if not texto_limpio:
            raise ErrorAsistente("No hay texto del pasaje para explicar.")

        clave = self._clave_explicacion(referencia_limpia, texto_limpio)
        cacheado = self._leer_cache(clave)
        if cacheado is not None:
            return RespuestaAsistente(_con_aviso(cacheado), desde_cache=True)

        prompt = (
            f"Pasaje: {referencia_limpia}\n"
            f"Texto: {texto_limpio}\n\n"
            "Explica el contexto histórico, el significado y una aplicación "
            "práctica. No repitas el texto completo."
        )
        respuesta = self._llamar_api(prompt, sistema=SISTEMA_EXPLICAR)
        cuerpo = limitar_palabras(respuesta, self._max_palabras)
        self._guardar_cache(
            clave, "explicacion", referencia_limpia, cuerpo
        )
        return RespuestaAsistente(_con_aviso(cuerpo), desde_cache=False)

    def sugerir_temas(self, texto: str) -> dict[str, Any]:
        """Sugiere temas y palabras relacionadas a partir de un texto.

        Returns:
            Un diccionario con ``temas``, ``palabras`` y ``aviso``.

        Raises:
            ErrorAsistente: Si falta el texto o la API no está disponible.
            ErrorRespuestaInvalida: Si la API devuelve un JSON no válido.
        """
        texto_limpio = texto.strip()
        if not texto_limpio:
            raise ErrorAsistente("No hay texto para sugerir temas.")

        prompt = (
            f"Texto bíblico:\n{texto_limpio}\n\n"
            "Devuelve solo el objeto JSON con las claves \"temas\" y "
            "\"palabras\"."
        )
        respuesta = self._llamar_api(
            prompt, sistema=SISTEMA_TEMAS, max_tokens=600
        )
        datos = extraer_json(respuesta)
        temas, palabras = validar_sugerencia(datos)
        return {"temas": temas, "palabras": palabras, "aviso": AVISO_ESTUDIO}

    def responder_pregunta(
        self, pregunta: str, contexto: str
    ) -> RespuestaAsistente:
        """Responde una pregunta usando el pasaje como contexto.

        Raises:
            ErrorAsistente: Si falta la pregunta o la API no está disponible.
        """
        pregunta_limpia = " ".join(pregunta.split())
        if not pregunta_limpia:
            raise ErrorAsistente("Escribe una pregunta para el asistente.")
        contexto_limpio = contexto.strip() or "Sin contexto adicional."

        prompt = (
            f"Contexto del pasaje:\n{contexto_limpio}\n\n"
            f"Pregunta: {pregunta_limpia}"
        )
        respuesta = self._llamar_api(prompt, sistema=SISTEMA_PREGUNTA)
        return RespuestaAsistente(_con_aviso(respuesta), desde_cache=False)

    # ------------------------------------------------------------------
    # Llamada HTTP
    # ------------------------------------------------------------------

    def _sin_clave(self, texto: str) -> str:
        """Oculta la clave de un texto antes de registrarlo o mostrarlo."""
        if self._api_key:
            return texto.replace(self._api_key, "[clave oculta]")
        return texto

    def _llamar_api(
        self,
        prompt: str,
        *,
        sistema: str,
        max_tokens: int | None = None,
    ) -> str:
        """Ejecuta una petición a la API y devuelve el texto de la respuesta."""
        if not self.disponible:
            raise ErrorAsistente(self.mensaje_disponibilidad)

        carga = {
            "system_instruction": {"parts": [{"text": sistema}]},
            "contents": [
                {"role": "user", "parts": [{"text": prompt}]},
            ],
            "generationConfig": {
                "maxOutputTokens": max_tokens or self._max_tokens,
            },
        }
        cabeceras = {
            "x-goog-api-key": self._api_key,
            "content-type": "application/json",
        }

        cliente = self._sesion or requests
        try:
            respuesta = cliente.post(
                self._url_generacion,
                headers=cabeceras,
                json=carga,
                timeout=self._timeout,
            )
        except requests.exceptions.Timeout as exc:
            raise ErrorAsistente(
                "El asistente tardó demasiado en responder. Inténtalo de nuevo."
            ) from exc
        except requests.exceptions.ConnectionError as exc:
            raise ErrorAsistente(
                "No hay conexión a internet o no se pudo contactar con el "
                "servicio del asistente."
            ) from exc
        except requests.exceptions.RequestException as exc:
            raise ErrorAsistente(
                "No se pudo contactar con el servicio del asistente."
            ) from exc
        except Exception as exc:  # noqa: BLE001 - nunca cerrar la aplicación
            detalle = self._sin_clave(str(exc))
            logger.error(
                "Error inesperado al llamar al asistente (%s): %s",
                type(exc).__name__,
                detalle,
            )
            raise ErrorAsistente(
                f"Error inesperado del asistente: {detalle}"
            ) from None

        estado = int(getattr(respuesta, "status_code", 200))
        if estado == 401:
            raise ErrorAsistente(
                "La clave de Gemini no es válida. Revisa el archivo .env o "
                "GEMINI_API_KEY."
            )
        if estado == 403:
            raise ErrorAsistente(
                "La clave de Gemini no tiene permisos para usar el modelo."
            )
        if estado == 429:
            raise ErrorAsistente(
                "Se alcanzó el límite de uso del asistente. Espera un momento "
                "e inténtalo de nuevo."
            )
        if estado == 503:
            raise ErrorAsistente(
                "El servicio del asistente está saturado. Inténtalo más tarde."
            )
        if estado >= 500:
            raise ErrorAsistente(
                "El servicio del asistente no está disponible en este momento."
            )
        if estado >= 400:
            raise ErrorAsistente(
                f"La API del asistente devolvió un error ({estado})."
            )

        try:
            datos = respuesta.json()
        except ValueError as exc:
            raise ErrorRespuestaInvalida(
                "La API del asistente devolvió una respuesta que no es JSON."
            ) from exc

        return self._extraer_texto(datos)

    @property
    def _url_generacion(self) -> str:
        """URL completa de ``generateContent`` para el modelo configurado."""
        return f"{self._url_api.rstrip('/')}/{self._modelo}:generateContent"

    @staticmethod
    def _extraer_texto(datos: Any) -> str:
        """Lee ``candidates[0].content.parts[*].text`` de la respuesta."""
        candidatos = datos.get("candidates") if isinstance(datos, dict) else None
        if not isinstance(candidatos, list) or not candidatos:
            raise ErrorRespuestaInvalida(
                "La API del asistente no devolvió contenido válido."
            )
        candidato = candidatos[0]
        contenido = (
            candidato.get("content") if isinstance(candidato, dict) else None
        )
        partes = contenido.get("parts") if isinstance(contenido, dict) else None
        if not isinstance(partes, list):
            raise ErrorRespuestaInvalida(
                "La API del asistente no devolvió contenido válido."
            )
        textos = [
            str(parte.get("text", "")).strip()
            for parte in partes
            if isinstance(parte, dict) and str(parte.get("text", "")).strip()
        ]
        if not textos:
            raise ErrorRespuestaInvalida(
                "La API del asistente devolvió una respuesta vacía."
            )
        return "\n".join(textos)

    # ------------------------------------------------------------------
    # Caché en SQLite
    # ------------------------------------------------------------------

    @staticmethod
    def _clave_explicacion(referencia: str, texto: str) -> str:
        """Genera una clave estable para la explicación de un pasaje."""
        normalizada = " ".join(referencia.casefold().split())
        huella = hashlib.sha256(
            f"{normalizada}\x1f{texto}".encode("utf-8")
        ).hexdigest()
        return f"explicacion:{huella}"

    @contextmanager
    def _conexion_cache(self) -> Iterator[Database | None]:
        """Abre una conexión de caché segura para el hilo actual."""
        if self._base_datos is not None:
            yield self._base_datos
            return
        if self._ruta_base_datos is None:
            yield None
            return
        base = Database(self._ruta_base_datos, inicializar=False)
        try:
            yield base
        finally:
            base.cerrar()

    def _leer_cache(self, clave: str) -> str | None:
        """Devuelve el contenido cacheado o ``None`` si no existe."""
        try:
            with self._conexion_cache() as base:
                if base is None:
                    return None
                fila = base.consultar_uno(
                    "SELECT contenido FROM cache_asistente WHERE clave = ?",
                    (clave,),
                )
                if fila is None:
                    return None
                return str(fila["contenido"])
        except ErrorBaseDatos:
            logger.exception("No se pudo leer la caché del asistente")
            return None

    def _guardar_cache(
        self,
        clave: str,
        tipo: str,
        referencia: str,
        contenido: str,
    ) -> None:
        """Guarda una explicación en la caché; un fallo no impide responder."""
        try:
            with self._conexion_cache() as base:
                if base is None:
                    return
                base.ejecutar(
                    """
                    INSERT INTO cache_asistente
                        (clave, tipo, referencia, contenido)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT (clave) DO UPDATE SET
                        contenido = excluded.contenido,
                        fecha = datetime('now', 'localtime')
                    """,
                    (clave, tipo, referencia, contenido),
                )
        except ErrorBaseDatos:
            logger.exception("No se pudo guardar la caché del asistente")

    def limpiar_cache(self) -> int:
        """Elimina las entradas de caché y devuelve cuántas había."""
        try:
            with self._conexion_cache() as base:
                if base is None:
                    return 0
                fila = base.consultar_uno(
                    "SELECT COUNT(*) AS total FROM cache_asistente"
                )
                total = int(fila["total"]) if fila is not None else 0
                base.ejecutar("DELETE FROM cache_asistente")
                return total
        except ErrorBaseDatos:
            logger.exception("No se pudo limpiar la caché del asistente")
            return 0


def mensaje_sin_clave() -> str:
    """Mensaje público para la interfaz cuando falta la clave."""
    return _MENSAJE_SIN_CLAVE


__all__ = [
    "AVISO_ESTUDIO",
    "AsistenteBiblico",
    "ErrorAsistente",
    "ErrorRespuestaInvalida",
    "RespuestaAsistente",
    "extraer_json",
    "limitar_palabras",
    "mensaje_sin_clave",
    "validar_sugerencia",
]
