"""Configuración central de BibliaPro.

Este módulo concentra rutas, identidad de la aplicación, paleta visual y
constantes de los servicios externos. No debe contener lógica de negocio.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Identidad de la aplicación
# ---------------------------------------------------------------------------

NOMBRE_APP: Final[str] = "BibliaPro"
VERSION_APP: Final[str] = "0.1.0"
DESCRIPCION_APP: Final[str] = "Aplicación de estudio bíblico de escritorio"
AUTOR_APP: Final[str] = "BibliaPro"

# ---------------------------------------------------------------------------
# Rutas del proyecto
# ---------------------------------------------------------------------------

DIRECTORIO_RAIZ: Final[Path] = Path(__file__).resolve().parent
RUTA_ENV: Final[Path] = DIRECTORIO_RAIZ / ".env"


def cargar_entorno(ruta: Path | None = None) -> bool:
    """Carga un archivo ``.env`` y devuelve si se encontró.

    Si ``ruta`` se omite, usa el ``.env`` de la raíz del proyecto. Los valores
    del archivo tienen prioridad sobre las variables del entorno. Si el archivo
    no existe, el entorno del sistema queda intacto y se usa como respaldo.
    """
    return load_dotenv(dotenv_path=ruta or RUTA_ENV, override=True)


def variable_entorno(nombre: str, por_defecto: str) -> str:
    """Devuelve una variable no vacía del entorno o el valor por defecto."""
    return os.environ.get(nombre, "").strip() or por_defecto


def clave_gemini() -> str:
    """Devuelve la clave de Gemini del .env o del entorno, sin espacios."""
    return variable_entorno("GEMINI_API_KEY", "")


# Se ejecuta al importar el módulo, antes de leer la configuración del asistente.
cargar_entorno()


DIRECTORIO_DATOS: Final[Path] = DIRECTORIO_RAIZ / "data"
DIRECTORIO_MAPAS: Final[Path] = DIRECTORIO_RAIZ / "mapas"
DIRECTORIO_ESCENAS_3D: Final[Path] = DIRECTORIO_RAIZ / "escenas3d"
DIRECTORIO_WEB: Final[Path] = DIRECTORIO_ESCENAS_3D / "web"
DIRECTORIO_ASSETS: Final[Path] = DIRECTORIO_RAIZ / "assets"
DIRECTORIO_LOGS: Final[Path] = DIRECTORIO_DATOS / "logs"
DIRECTORIO_CACHE_MODELOS: Final[Path] = DIRECTORIO_RAIZ / ".cache" / "modelos"

# Archivos de datos
RUTA_BASE_DATOS: Final[Path] = DIRECTORIO_DATOS / "biblia.db"
DIRECTORIO_TEXTOS: Final[Path] = DIRECTORIO_DATOS / "textos"
RUTA_SINONIMOS: Final[Path] = DIRECTORIO_DATOS / "sinonimos.json"
RUTA_CONCORDANCIA: Final[Path] = DIRECTORIO_DATOS / "concordancia.json"
RUTA_REFERENCIAS_CRUZADAS: Final[Path] = (
    DIRECTORIO_DATOS / "referencias_cruzadas.json"
)
RUTA_VERSICULOS_DIARIOS: Final[Path] = DIRECTORIO_DATOS / "versiculos_diarios.json"
RUTA_PREFERENCIAS: Final[Path] = DIRECTORIO_DATOS / "preferencias.json"
RUTA_EMBEDDINGS: Final[Path] = DIRECTORIO_DATOS / "embeddings.npy"
RUTA_METADATOS_EMBEDDINGS: Final[Path] = DIRECTORIO_DATOS / "embeddings.meta.json"

# Mapas bíblicos
RUTA_DATOS_LUGARES: Final[Path] = DIRECTORIO_MAPAS / "datos_lugares.json"
RUTA_DATOS_VIAJES: Final[Path] = DIRECTORIO_MAPAS / "datos_viajes.json"
RUTA_MAPA_BASE: Final[Path] = DIRECTORIO_ASSETS / "mapa_base.png"

# Directorios que la aplicación puede crear en tiempo de ejecución
DIRECTORIOS_REQUERIDOS: Final[tuple[Path, ...]] = (
    DIRECTORIO_DATOS,
    DIRECTORIO_TEXTOS,
    DIRECTORIO_LOGS,
    DIRECTORIO_CACHE_MODELOS,
)

# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------

TAMANO_VENTANA: Final[tuple[int, int]] = (1280, 800)
TAMANO_MINIMO_VENTANA: Final[tuple[int, int]] = (1024, 640)
MODO_APARIENCIA: Final[str] = "dark"

FUENTE_TITULO: Final[str] = "Georgia"
FUENTE_CUERPO: Final[str] = "Segoe UI"
FUENTE_LECTURA: Final[str] = "Georgia"

# Paleta: fondo azul marino oscuro con acentos dorados
COLORES: Final[dict[str, str]] = {
    "fondo": "#0A192F",
    "fondo_secundario": "#112240",
    "fondo_terciario": "#1B2A41",
    "superficie": "#13263D",
    "borde": "#233A57",
    "dorado": "#D4AF37",
    "dorado_claro": "#F0D77B",
    "dorado_oscuro": "#A8862A",
    "texto": "#E6EDF3",
    "texto_secundario": "#9FB3C8",
    "texto_sobre_dorado": "#0A192F",
    "exito": "#4CAF7D",
    "advertencia": "#E0A75C",
    "error": "#E05C5C",
}

# Colores disponibles en la pestaña «Marcas» del panel de estudio. Se usan
# tanto en los botones como en el resaltado del texto del capítulo.
COLORES_MARCADOR: Final[dict[str, str]] = {
    "dorado": COLORES["dorado"],
    "azul": "#4A90D9",
    "verde": COLORES["exito"],
    "rojo": COLORES["error"],
}

# ---------------------------------------------------------------------------
# Panel de estudio
# ---------------------------------------------------------------------------

# Pestañas opcionales del panel. El código de referencias cruzadas y de
# comparación de traducciones sigue en ui/panel_estudio.py; basta poner la
# bandera en True para volver a mostrarlas.
MOSTRAR_REFERENCIAS: Final[bool] = False
MOSTRAR_TRADUCCIONES: Final[bool] = False

# ---------------------------------------------------------------------------
# Modelo de embeddings
# ---------------------------------------------------------------------------

MODELO_EMBEDDINGS: Final[str] = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIMENSION_EMBEDDINGS: Final[int] = 384
TAMANO_LOTE_EMBEDDINGS: Final[int] = 64
DISPOSITIVO_EMBEDDINGS: Final[str] = os.environ.get("BIBLIAPRO_DEVICE", "cpu")

# ---------------------------------------------------------------------------
# Asistente con IA (Google Gemini)
# ---------------------------------------------------------------------------

# La clave nunca se escribe en el código: se guarda en el archivo .env de la
# raíz o en una variable de entorno. ``ai/asistente.py`` es el único
# responsable de consultarla.
# Modelo Flash estable vigente según la documentación oficial de Gemini
# (https://ai.google.dev/gemini-api/docs/models): ``gemini-3.8-flash``.
# Los valores vacíos del .env se ignoran y se aplica el valor por defecto.
GEMINI_MODELO: Final[str] = variable_entorno("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_MAX_TOKENS: Final[int] = 2048
GEMINI_URL_API: Final[str] = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
)
GEMINI_TIMEOUT: Final[float] = float(variable_entorno("GEMINI_TIMEOUT", "30"))
ASISTENTE_MAX_PALABRAS: Final[int] = 300

# ---------------------------------------------------------------------------
# Registro de eventos
# ---------------------------------------------------------------------------

NIVEL_LOG: Final[str] = os.environ.get("BIBLIAPRO_LOG_LEVEL", "INFO")
FORMATO_LOG: Final[str] = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
RUTA_LOG: Final[Path] = DIRECTORIO_LOGS / "bibliapro.log"

# ---------------------------------------------------------------------------
# Búsqueda y módulo Rust
# ---------------------------------------------------------------------------

NOMBRE_MODULO_RUST: Final[str] = "biblia_rust"
LIMITE_RESULTADOS_BUSQUEDA: Final[int] = 100
LIMITE_RESULTADOS_SEMANTICOS: Final[int] = 20

# ---------------------------------------------------------------------------
# Escenas 3D
# ---------------------------------------------------------------------------

TITULO_VENTANA_WEB: Final[str] = f"{NOMBRE_APP} · Escenas bíblicas"
TAMANO_VENTANA_WEB: Final[tuple[int, int]] = (1100, 720)
