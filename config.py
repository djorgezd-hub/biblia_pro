"""Configuración central de BibliaPro.

Este módulo concentra rutas, identidad de la aplicación, paleta visual y
constantes de los servicios externos. No debe contener lógica de negocio.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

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

DIRECTORIO_CORE: Final[Path] = DIRECTORIO_RAIZ / "core"
DIRECTORIO_DATOS: Final[Path] = DIRECTORIO_RAIZ / "data"
DIRECTORIO_UI: Final[Path] = DIRECTORIO_RAIZ / "ui"
DIRECTORIO_IA: Final[Path] = DIRECTORIO_RAIZ / "ai"
DIRECTORIO_MAPAS: Final[Path] = DIRECTORIO_RAIZ / "mapas"
DIRECTORIO_MASCOTA: Final[Path] = DIRECTORIO_RAIZ / "mascota"
DIRECTORIO_ESCENAS_3D: Final[Path] = DIRECTORIO_RAIZ / "escenas3d"
DIRECTORIO_WEB: Final[Path] = DIRECTORIO_ESCENAS_3D / "web"
DIRECTORIO_THREE: Final[Path] = DIRECTORIO_WEB / "vendor" / "three"
DIRECTORIO_ASSETS: Final[Path] = DIRECTORIO_RAIZ / "assets"
DIRECTORIO_PRUEBAS: Final[Path] = DIRECTORIO_RAIZ / "tests"
DIRECTORIO_DOCS: Final[Path] = DIRECTORIO_RAIZ / "docs"
DIRECTORIO_RUST: Final[Path] = DIRECTORIO_RAIZ / "rust_biblia"
DIRECTORIO_LOGS: Final[Path] = DIRECTORIO_DATOS / "logs"
DIRECTORIO_CACHE_MODELOS: Final[Path] = DIRECTORIO_RAIZ / ".cache" / "modelos"

# Archivos de datos
RUTA_BASE_DATOS: Final[Path] = DIRECTORIO_DATOS / "biblia.db"
DIRECTORIO_TEXTOS: Final[Path] = DIRECTORIO_DATOS / "textos"
RUTA_TEXTO_RV1909: Final[Path] = DIRECTORIO_TEXTOS / "rv1909.txt"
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

# ---------------------------------------------------------------------------
# Modelo de embeddings
# ---------------------------------------------------------------------------

MODELO_EMBEDDINGS: Final[str] = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIMENSION_EMBEDDINGS: Final[int] = 384
TAMANO_LOTE_EMBEDDINGS: Final[int] = 64
DISPOSITIVO_EMBEDDINGS: Final[str] = os.environ.get("BIBLIAPRO_DEVICE", "cpu")

# ---------------------------------------------------------------------------
# Asistente con IA (Anthropic)
# ---------------------------------------------------------------------------

# La clave nunca se escribe en el código: se lee exclusivamente del entorno.
ANTHROPIC_API_KEY: Final[str | None] = os.environ.get("ANTHROPIC_API_KEY")
ANTHROPIC_MODELO: Final[str] = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-5")
ANTHROPIC_MAX_TOKENS: Final[int] = 2048
ANTHROPIC_URL_API: Final[str] = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION_API: Final[str] = "2023-06-01"
ANTHROPIC_TIMEOUT: Final[float] = float(
    os.environ.get("ANTHROPIC_TIMEOUT", "30")
)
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
UMBRAL_SIMILITUD: Final[float] = 0.35

# ---------------------------------------------------------------------------
# Escenas 3D
# ---------------------------------------------------------------------------

TITULO_VENTANA_WEB: Final[str] = f"{NOMBRE_APP} · Escenas bíblicas"
TAMANO_VENTANA_WEB: Final[tuple[int, int]] = (1100, 720)
