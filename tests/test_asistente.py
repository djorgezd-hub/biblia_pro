"""Pruebas del asistente bíblico con la API de Gemini simulada.

Ninguna prueba realiza llamadas reales: todas inyectan una sesión falsa que
registra las peticiones y devuelve respuestas controladas.
"""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Any, Iterator

import pytest
import requests

from ai.asistente import (
    AVISO_ESTUDIO,
    AsistenteBiblico,
    ErrorAsistente,
    ErrorRespuestaInvalida,
    extraer_json,
    limitar_palabras,
    validar_sugerencia,
)
from config import GEMINI_MODELO, GEMINI_URL_API
from core.database import Database


class RespuestaFalsa:
    """Respuesta HTTP mínima compatible con el asistente."""

    def __init__(
        self,
        datos: Any = None,
        *,
        status_code: int = 200,
        error_json: bool = False,
    ) -> None:
        self._datos = datos
        self.status_code = status_code
        self._error_json = error_json

    def json(self) -> Any:
        if self._error_json:
            raise ValueError("JSON inválido")
        return self._datos


class SesionFalsa:
    """Sesión HTTP falsa que registra cada llamada."""

    def __init__(
        self,
        respuesta: RespuestaFalsa | None = None,
        *,
        excepcion: Exception | None = None,
    ) -> None:
        self.respuesta = respuesta or respuesta_texto("Respuesta simulada.")
        self.excepcion = excepcion
        self.llamadas: list[dict[str, Any]] = []

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> RespuestaFalsa:
        self.llamadas.append(
            {
                "url": url,
                "headers": headers or {},
                "json": json or {},
                "timeout": timeout,
            }
        )
        if self.excepcion is not None:
            raise self.excepcion
        return self.respuesta


def respuesta_texto(texto: str, *, status_code: int = 200) -> RespuestaFalsa:
    """Construye una respuesta válida de Gemini con un bloque de texto."""
    return RespuestaFalsa(
        {
            "candidates": [
                {
                    "content": {
                        "role": "model",
                        "parts": [{"text": texto}],
                    },
                    "finishReason": "STOP",
                }
            ]
        },
        status_code=status_code,
    )


@pytest.fixture()
def base_datos(tmp_path: Path) -> Iterator[Database]:
    """Base temporal con el esquema de la aplicación."""
    base = Database(tmp_path / "asistente.db")
    try:
        yield base
    finally:
        base.cerrar()


def crear_asistente(
    base_datos: Database,
    sesion: SesionFalsa,
    **kwargs: Any,
) -> AsistenteBiblico:
    """Crea un asistente con clave ficticia y la sesión simulada."""
    return AsistenteBiblico(
        base_datos,
        api_key="clave-de-prueba",
        sesion=sesion,
        **kwargs,
    )


def test_sin_clave_el_asistente_se_desactiva(
    base_datos: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sin GEMINI_API_KEY no hay llamadas y el mensaje es claro."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    sesion = SesionFalsa()
    asistente = AsistenteBiblico(
        base_datos, api_key="", sesion=sesion
    )

    assert asistente.disponible is False
    assert "GEMINI_API_KEY" in asistente.mensaje_disponibilidad

    with pytest.raises(ErrorAsistente, match="GEMINI_API_KEY"):
        asistente.explicar_pasaje("Juan 3:16", "Texto del pasaje")
    assert sesion.llamadas == []


def test_clave_desde_el_entorno(
    base_datos: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La clave se lee de GEMINI_API_KEY cuando no se inyecta."""
    monkeypatch.setenv("GEMINI_API_KEY", "clave-del-entorno")
    asistente = AsistenteBiblico(base_datos, sesion=SesionFalsa())

    assert asistente.disponible is True
    assert "GEMINI_API_KEY" not in asistente.mensaje_disponibilidad


def test_explicar_pasaje_llama_api_y_añade_aviso(
    base_datos: Database,
) -> None:
    """La explicación se pide a la API, se limita y lleva el aviso."""
    texto_largo = " ".join(["palabra"] * 350)
    sesion = SesionFalsa(respuesta_texto(texto_largo))
    asistente = crear_asistente(base_datos, sesion)

    respuesta = asistente.explicar_pasaje(
        "Juan 3:16", "Porque de tal manera amó Dios al mundo."
    )

    assert respuesta.desde_cache is False
    assert AVISO_ESTUDIO in respuesta.texto
    cuerpo = respuesta.texto.split(AVISO_ESTUDIO)[0].strip()
    assert len(cuerpo.split()) <= 300
    assert cuerpo.endswith("…")

    llamada = sesion.llamadas[0]
    assert llamada["url"] == (
        f"{GEMINI_URL_API}{GEMINI_MODELO}:generateContent"
    )
    assert llamada["headers"]["x-goog-api-key"] == "clave-de-prueba"
    assert "x-api-key" not in llamada["headers"]
    assert "clave-de-prueba" not in llamada["url"]
    assert "Juan 3:16" in llamada["json"]["contents"][0]["parts"][0]["text"]
    assert llamada["json"]["system_instruction"]["parts"][0]["text"]
    assert llamada["json"]["generationConfig"]["maxOutputTokens"] > 0


def test_sugerir_temas_usa_limite_de_tokens(
    base_datos: Database,
) -> None:
    """La sugerencia de temas envía su propio límite de salida."""
    sesion = SesionFalsa(
        respuesta_texto('{"temas": ["Fe"], "palabras": ["Dios"]}')
    )
    asistente = crear_asistente(base_datos, sesion)

    asistente.sugerir_temas("Texto bíblico")

    assert sesion.llamadas[0]["json"]["generationConfig"][
        "maxOutputTokens"
    ] == 600


def test_cache_evita_repetir_la_llamada(
    base_datos: Database,
) -> None:
    """La segunda explicación del mismo pasaje sale de la caché."""
    sesion = SesionFalsa(respuesta_texto("Explicación simulada."))
    asistente = crear_asistente(base_datos, sesion)

    primera = asistente.explicar_pasaje("Juan 3:16", "Texto del pasaje")
    segunda = asistente.explicar_pasaje("Juan 3:16", "Texto del pasaje")

    assert primera.desde_cache is False
    assert segunda.desde_cache is True
    assert segunda.texto == primera.texto
    assert len(sesion.llamadas) == 1

    fila = base_datos.consultar_uno(
        "SELECT COUNT(*) AS total FROM cache_asistente"
    )
    assert int(fila["total"]) == 1

    # Un texto distinto invalida la caché y genera otra llamada.
    asistente.explicar_pasaje("Juan 3:16", "Otro texto del pasaje")
    assert len(sesion.llamadas) == 2


def test_cache_persiste_entre_instancias(tmp_path: Path) -> None:
    """La caché vive en SQLite y sobrevive a una nueva instancia."""
    ruta = tmp_path / "persistente.db"
    with Database(ruta):
        pass

    primera_sesion = SesionFalsa(respuesta_texto("Explicación persistente."))
    primera = AsistenteBiblico(
        ruta_base_datos=ruta,
        api_key="clave",
        sesion=primera_sesion,
    )
    primera.explicar_pasaje("Salmos 23:1", "Jehová es mi pastor.")

    segunda_sesion = SesionFalsa()
    segunda = AsistenteBiblico(
        ruta_base_datos=ruta,
        api_key="clave",
        sesion=segunda_sesion,
    )
    respuesta = segunda.explicar_pasaje(
        "Salmos 23:1", "Jehová es mi pastor."
    )

    assert respuesta.desde_cache is True
    assert segunda_sesion.llamadas == []
    assert segunda.limpiar_cache() == 1
    assert segunda.limpiar_cache() == 0


def test_sugerir_temas_json_valido(base_datos: Database) -> None:
    """El JSON con cercas de código se valida y se convierte en listas."""
    contenido = (
        "```json\n"
        '{"temas": ["Amor", "Gracia"], '
        '"palabras": ["mundo", "Hijo", "vida"]}\n'
        "```"
    )
    sesion = SesionFalsa(respuesta_texto(contenido))
    asistente = crear_asistente(base_datos, sesion)

    datos = asistente.sugerir_temas("Porque de tal manera amó Dios al mundo.")

    assert datos["temas"] == ["Amor", "Gracia"]
    assert datos["palabras"] == ["mundo", "Hijo", "vida"]
    assert datos["aviso"] == AVISO_ESTUDIO


def test_sugerir_temas_json_invalido(base_datos: Database) -> None:
    """Una respuesta sin JSON válido se informa sin romper la aplicación."""
    sesion = SesionFalsa(respuesta_texto("No puedo responder eso."))
    asistente = crear_asistente(base_datos, sesion)

    with pytest.raises(ErrorRespuestaInvalida):
        asistente.sugerir_temas("Texto bíblico")

    sesion.respuesta = respuesta_texto(
        '{"temas": [], "palabras": ["fe"]}'
    )
    with pytest.raises(ErrorRespuestaInvalida):
        asistente.sugerir_temas("Texto bíblico")


def test_responder_pregunta_usa_contexto_y_aviso(
    base_datos: Database,
) -> None:
    """La pregunta viaja con el pasaje y la respuesta lleva el aviso."""
    sesion = SesionFalsa(respuesta_texto("Cristo es el centro del pasaje."))
    asistente = crear_asistente(base_datos, sesion)

    respuesta = asistente.responder_pregunta(
        "¿Qué significa esto?", "Juan 3:16\nPorque de tal manera amó Dios."
    )

    assert AVISO_ESTUDIO in respuesta.texto
    prompt = sesion.llamadas[0]["json"]["contents"][0]["parts"][0]["text"]
    assert "¿Qué significa esto?" in prompt
    assert "Juan 3:16" in prompt


@pytest.mark.parametrize(
    ("estado", "fragmento"),
    [
        (401, "clave"),
        (403, "permisos"),
        (429, "límite"),
        (500, "no está disponible"),
        (503, "saturado"),
    ],
)
def test_errores_http_controlados(
    base_datos: Database, estado: int, fragmento: str
) -> None:
    """Los códigos de error se traducen a mensajes claros."""
    sesion = SesionFalsa(
        RespuestaFalsa({"error": "fallo"}, status_code=estado)
    )
    asistente = crear_asistente(base_datos, sesion)

    with pytest.raises(ErrorAsistente, match=fragmento):
        asistente.explicar_pasaje("Juan 3:16", "Texto")


@pytest.mark.parametrize(
    ("excepcion", "fragmento"),
    [
        (requests.exceptions.Timeout(), "tardó demasiado"),
        (requests.exceptions.ConnectionError(), "conexión"),
        (requests.exceptions.RequestException(), "No se pudo contactar"),
        (RuntimeError("fallo raro"), "Error inesperado"),
    ],
)
def test_fallos_de_red_controlados(
    base_datos: Database, excepcion: Exception, fragmento: str
) -> None:
    """Los fallos de red y los inesperados no escapan como excepciones crudas."""
    sesion = SesionFalsa(excepcion=excepcion)
    asistente = crear_asistente(base_datos, sesion)

    with pytest.raises(ErrorAsistente, match=fragmento):
        asistente.responder_pregunta("¿Qué significa?", "Contexto")


def test_la_clave_no_se_filtra_en_errores_ni_logs(
    base_datos: Database, caplog: pytest.LogCaptureFixture
) -> None:
    """La clave nunca aparece en el mensaje de error ni en el registro."""
    clave = "clave-muy-secreta-123"
    sesion = SesionFalsa(
        excepcion=RuntimeError(f"fallo con la clave {clave}")
    )
    asistente = AsistenteBiblico(base_datos, api_key=clave, sesion=sesion)

    with caplog.at_level("ERROR"):
        with pytest.raises(ErrorAsistente) as info:
            asistente.responder_pregunta("¿Qué significa?", "Contexto")

    assert clave not in str(info.value)
    assert clave not in caplog.text
    assert clave not in "".join(traceback.format_exception(info.value))
    assert "[clave oculta]" in str(info.value)


def test_respuestas_de_api_invalidas(base_datos: Database) -> None:
    """Las respuestas mal formadas producen un error controlado."""
    sesion = SesionFalsa(RespuestaFalsa({"sin": "contenido"}))
    asistente = crear_asistente(base_datos, sesion)
    with pytest.raises(ErrorRespuestaInvalida):
        asistente.explicar_pasaje("Juan 3:16", "Texto")

    sesion.respuesta = RespuestaFalsa({}, error_json=True)
    with pytest.raises(ErrorRespuestaInvalida):
        asistente.explicar_pasaje("Juan 3:16", "Texto")

    sesion.respuesta = RespuestaFalsa({"candidates": []})
    with pytest.raises(ErrorRespuestaInvalida):
        asistente.explicar_pasaje("Juan 3:16", "Texto")

    sesion.respuesta = RespuestaFalsa(
        {"candidates": [{"content": {"parts": []}}]}
    )
    with pytest.raises(ErrorRespuestaInvalida):
        asistente.explicar_pasaje("Juan 3:16", "Texto")


def test_utilidades_de_texto_y_json() -> None:
    """El recorte de palabras y la extracción de JSON son robustos."""
    assert limitar_palabras("una dos tres", 5) == "una dos tres"
    assert limitar_palabras("una dos tres cuatro", 2) == "una dos…"

    assert extraer_json('{"temas": ["fe"], "palabras": ["Dios"]}') == {
        "temas": ["fe"],
        "palabras": ["Dios"],
    }
    assert extraer_json('```\n{"a": 1}\n```') == {"a": 1}
    with pytest.raises(ErrorRespuestaInvalida):
        extraer_json("sin json")

    with pytest.raises(ErrorRespuestaInvalida):
        validar_sugerencia({"temas": "fe", "palabras": ["Dios"]})
