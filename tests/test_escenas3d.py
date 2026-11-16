"""Pruebas del lanzador y de los archivos web de las escenas 3D."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from config import DIRECTORIO_RAIZ, DIRECTORIO_WEB
from escenas3d import lanzador
from escenas3d.lanzador import ErrorEscenas3D

RUTA_INDEX = DIRECTORIO_WEB / "index.html"
RUTA_REGISTRO = DIRECTORIO_WEB / "js" / "escenas" / "registro.js"


def _referencias_html() -> list[str]:
    """Devuelve los archivos locales referenciados por index.html."""
    contenido = RUTA_INDEX.read_text(encoding="utf-8")
    patrones = (
        r'<script[^>]+src="([^"]+)"',
        r'<link[^>]+href="([^"]+)"',
    )
    referencias: list[str] = []
    for patron in patrones:
        referencias.extend(re.findall(patron, contenido))
    return [ruta for ruta in referencias if "://" not in ruta]


def _escenas_registradas() -> dict[str, str]:
    """Extrae el identificador y el archivo de cada escena registrada."""
    contenido = RUTA_REGISTRO.read_text(encoding="utf-8")
    bloques = re.findall(
        r"(\w+)\s*:\s*\{(.*?)\n\s*\}", contenido, flags=re.DOTALL
    )
    escenas: dict[str, str] = {}
    for identificador, bloque in bloques:
        coincidencia = re.search(r'archivo\s*:\s*"([^"]+)"', bloque)
        if coincidencia:
            escenas[identificador] = coincidencia.group(1)
    return escenas


def test_ruta_index_existe() -> None:
    """El lanzador encuentra la página web de las escenas."""
    ruta = lanzador.ruta_index()
    assert ruta == lanzador.RUTA_INDEX
    assert ruta.is_file()
    assert ruta == RUTA_INDEX


def test_ruta_index_informa_si_falta(monkeypatch, tmp_path) -> None:
    """Una instalación incompleta se informa con un error controlado."""
    monkeypatch.setattr(lanzador, "RUTA_INDEX", tmp_path / "index.html")
    with pytest.raises(ErrorEscenas3D):
        lanzador.ruta_index()


def test_construir_url_apunta_a_la_pagina_local() -> None:
    """La URL usa file:// y añade la escena como parámetro."""
    url = lanzador.construir_url(RUTA_INDEX, "eden")
    assert url.startswith("file:///")
    assert url.endswith("index.html?escena=eden")
    assert lanzador.construir_url(RUTA_INDEX).endswith("index.html")


def test_lanzar_usa_el_navegador_si_falta_pywebview(
    monkeypatch, caplog
) -> None:
    """Sin pywebview se abre el navegador y se registra el respaldo."""
    abiertas: list[tuple[Path, str | None]] = []

    def abrir_falso(ruta: Path, escena: str | None = None) -> str:
        abiertas.append((Path(ruta), escena))
        logger = logging.getLogger("escenas3d.lanzador")
        logger.info("Abriendo las escenas 3D en el navegador: prueba")
        return "file:///prueba"

    monkeypatch.setattr(lanzador, "_importar_webview", lambda: None)
    monkeypatch.setattr(lanzador, "abrir_en_navegador", abrir_falso)
    caplog.set_level(logging.INFO)

    modo = lanzador.lanzar(RUTA_INDEX, "arca")

    assert modo == "navegador"
    assert abiertas == [(RUTA_INDEX, "arca")]
    assert "navegador" in caplog.text


def test_lanzar_usa_pywebview_cuando_esta_disponible(monkeypatch) -> None:
    """La ventana nativa recibe el título, el tamaño y la URL con escena."""
    llamadas: dict[str, Any] = {}

    class WebviewFalso:
        @staticmethod
        def create_window(titulo: str, url: str, **opciones: Any) -> None:
            llamadas["titulo"] = titulo
            llamadas["url"] = url
            llamadas["opciones"] = opciones

        @staticmethod
        def start() -> None:
            llamadas["iniciado"] = True

    monkeypatch.setattr(
        lanzador, "abrir_en_navegador", lambda *_args, **_kwargs: "no debería"
    )
    modo = lanzador.lanzar(
        RUTA_INDEX, "eden", modulo_webview=WebviewFalso
    )

    assert modo == "pywebview"
    assert llamadas["iniciado"] is True
    assert llamadas["titulo"] == lanzador.TITULO
    assert llamadas["url"].endswith("index.html?escena=eden")
    assert llamadas["opciones"]["width"] == lanzador.ANCHO_VENTANA
    assert llamadas["opciones"]["height"] == lanzador.ALTO_VENTANA


def test_lanzar_cae_al_navegador_si_pywebview_falla(
    monkeypatch, caplog
) -> None:
    """Un fallo de la ventana nativa no impide ver las escenas."""
    abiertas: list[Path] = []

    class WebviewRoto:
        @staticmethod
        def create_window(*_args: Any, **_kwargs: Any) -> None:
            raise RuntimeError("sin backend")

        @staticmethod
        def start() -> None:
            raise AssertionError("no debería iniciarse")

    def abrir_falso(ruta: Path, _escena: str | None = None) -> str:
        abiertas.append(Path(ruta))
        return "file:///prueba"

    monkeypatch.setattr(lanzador, "abrir_en_navegador", abrir_falso)
    caplog.set_level(logging.INFO)

    modo = lanzador.lanzar(RUTA_INDEX, modulo_webview=WebviewRoto)

    assert modo == "navegador"
    assert abiertas == [RUTA_INDEX]
    assert "pywebview no pudo abrir la ventana" in caplog.text


def test_lanzar_rechaza_una_pagina_inexistente(tmp_path) -> None:
    """No se intenta abrir una ruta que no existe."""
    with pytest.raises(ErrorEscenas3D):
        lanzador.lanzar(tmp_path / "no-existe.html")


def test_lanzar_en_proceso_usa_un_proceso_separado(monkeypatch) -> None:
    """El botón de la app no bloquea Tkinter: se usa subprocess.Popen."""
    capturado: dict[str, Any] = {}

    class ProcesoFalso:
        pass

    def popen_falso(comando, **opciones):
        capturado["comando"] = comando
        capturado["opciones"] = opciones
        return ProcesoFalso()

    monkeypatch.setattr(lanzador.subprocess, "Popen", popen_falso)
    proceso = lanzador.lanzar_en_proceso("arca")

    assert isinstance(proceso, ProcesoFalso)
    assert capturado["comando"] == [
        sys.executable,
        "-m",
        "escenas3d.lanzador",
        "--escena",
        "arca",
    ]
    assert capturado["opciones"]["cwd"] == str(DIRECTORIO_RAIZ)
    assert capturado["opciones"]["stdout"] is subprocess.DEVNULL
    if sys.platform == "win32":
        assert "creationflags" in capturado["opciones"]


def test_index_referencia_archivos_locales_existentes() -> None:
    """La página carga solo archivos locales que están en el proyecto."""
    referencias = _referencias_html()
    assert "css/estilo.css" in referencias
    assert "js/main.js" in referencias
    assert "vendor/three/three.min.js" in referencias

    for referencia in referencias:
        assert (DIRECTORIO_WEB / referencia).is_file(), referencia


def test_index_tiene_selector_y_lienzo() -> None:
    """La interfaz contiene el selector de escenas y el canvas."""
    contenido = RUTA_INDEX.read_text(encoding="utf-8")
    assert 'id="selector-escena"' in contenido
    assert 'id="visor"' in contenido
    assert 'id="lienzo"' in contenido
    assert 'id="error"' in contenido
    assert 'id="cargando"' in contenido


def test_registro_de_escenas_y_archivos_existentes() -> None:
    """Cada escena registrada apunta a un archivo que existe."""
    escenas = _escenas_registradas()
    assert {"eden", "arca"} <= set(escenas)
    for identificador, archivo in escenas.items():
        ruta = DIRECTORIO_WEB / archivo
        assert ruta.is_file(), f"Falta la escena {identificador}: {archivo}"
        contenido = ruta.read_text(encoding="utf-8")
        assert "ESCENAS_3D" in contenido
        assert "function crear(" in contenido


def test_eden_incluye_los_cuatro_ramales() -> None:
    """El Edén nombra los cuatro ríos de Génesis 2:10-14."""
    contenido = (DIRECTORIO_WEB / "js" / "escenas" / "eden.js").read_text(
        encoding="utf-8"
    )
    for rio in ("Pisón", "Gihón", "Hidekel", "Éufrates"):
        assert rio in contenido
    assert "Génesis 2:10-14" in contenido


def test_arca_y_eden_usan_geometrias_basicas() -> None:
    """Las escenas no cargan modelos ni recursos externos."""
    for nombre in ("eden.js", "arca.js"):
        contenido = (
            DIRECTORIO_WEB / "js" / "escenas" / nombre
        ).read_text(encoding="utf-8")
        assert "GLTFLoader" not in contenido
        assert "TextureLoader" not in contenido
        assert "http://" not in contenido
        assert "https://" not in contenido


def test_estilo_sobrio_en_azul_y_dorado() -> None:
    """La hoja de estilo usa la paleta azul marino y dorado."""
    contenido = (DIRECTORIO_WEB / "css" / "estilo.css").read_text(
        encoding="utf-8"
    )
    assert "#0a192f" in contenido
    assert "#d4af37" in contenido
    assert ".visor__lienzo" in contenido


def test_three_local_tiene_licencia_y_version_fija() -> None:
    """Three.js se guarda localmente con su licencia MIT."""
    vendor = DIRECTORIO_WEB / "vendor" / "three"
    assert (vendor / "three.min.js").is_file()
    licencia = (vendor / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in licencia
    leeme = (vendor / "LEEME.md").read_text(encoding="utf-8")
    assert "r149" in leeme
    assert "MIT" in leeme


def test_escenas_javascript_sin_errores_de_sintaxis() -> None:
    """Comprueba con Node, cuando está instalado, todos los scripts."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js no está instalado")

    scripts = sorted((DIRECTORIO_WEB / "js").rglob("*.js"))
    assert scripts
    for script in scripts:
        resultado = subprocess.run(
            [node, "--check", str(script)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert resultado.returncode == 0, (
            f"{script.name}: {resultado.stderr or resultado.stdout}"
        )


def test_ventana_principal_abre_el_lanzador_en_otro_proceso(
    monkeypatch,
) -> None:
    """El botón de la app inicia el lanzador sin esperar a que termine."""
    from ui import ventana_principal

    llamadas: list[str | None] = []

    def lanzar_falso(escena: str | None = None):
        llamadas.append(escena)
        return object()

    class VentanaFalsa:
        def __init__(self) -> None:
            self.avisos: list[tuple[str, bool]] = []

        def _mostrar_aviso(
            self, mensaje: str, *, error: bool = False
        ) -> None:
            self.avisos.append((mensaje, error))

    monkeypatch.setattr(
        ventana_principal, "lanzar_en_proceso", lanzar_falso
    )
    ventana = VentanaFalsa()
    ventana_principal.VentanaPrincipal._abrir_escena_3d(ventana)

    assert llamadas == [None]
    assert ventana.avisos == [("Abriendo las escenas 3D…", False)]


def test_ventana_principal_informa_si_el_lanzador_no_arranca(
    monkeypatch,
) -> None:
    """Un fallo al crear el proceso se muestra sin cerrar la aplicación."""
    from ui import ventana_principal

    def lanzar_roto(escena: str | None = None):
        raise OSError("no se pudo iniciar")

    class VentanaFalsa:
        def __init__(self) -> None:
            self.avisos: list[tuple[str, bool]] = []

        def _mostrar_aviso(
            self, mensaje: str, *, error: bool = False
        ) -> None:
            self.avisos.append((mensaje, error))

    monkeypatch.setattr(
        ventana_principal, "lanzar_en_proceso", lanzar_roto
    )
    ventana = VentanaFalsa()
    ventana_principal.VentanaPrincipal._abrir_escena_3d(ventana)

    assert ventana.avisos
    assert ventana.avisos[0][1] is True
    assert "No se pudieron abrir las escenas 3D" in ventana.avisos[0][0]


def test_boton_ver_escena_3d_en_la_barra_lateral() -> None:
    """La barra lateral ofrece el botón que abre las escenas."""
    fuente = (
        DIRECTORIO_RAIZ / "ui" / "ventana_principal.py"
    ).read_text(encoding="utf-8")
    assert "Ver escena 3D" in fuente
    assert "command=self._abrir_escena_3d" in fuente
