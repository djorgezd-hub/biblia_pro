"""Revisa que los botones de BibliaPro tengan comandos válidos.

El script analiza el código con ``ast`` (sin ejecutar la interfaz) y comprueba:

* que cada botón, interruptor o selector tenga un ``command``;
* que el ``command`` no sea una llamada con paréntesis (se ejecutaría al crear
  el botón y guardaría su resultado);
* que los métodos referenciados con ``self._metodo`` existan realmente;
* que los ``command`` envueltos con ``envolver_callback`` apunten a algo válido.

Uso::

    python verificar_botones.py

Devuelve código 1 si encuentra algún comando inválido.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

RAIZ = Path(__file__).resolve().parent

ARCHIVOS: tuple[Path, ...] = (
    *sorted((RAIZ / "ui").glob("*.py")),
    *sorted((RAIZ / "mascota").glob("*.py")),
)

WIDGETS_CON_COMANDO = {
    "CTkButton",
    "BotonDorado",
    "BotonSecundario",
    "CTkSwitch",
    "CTkSegmentedButton",
    "CTkOptionMenu",
}


@dataclass(frozen=True, slots=True)
class Hallazgo:
    """Resultado de revisar un botón."""

    archivo: str
    linea: int
    texto: str
    comando: str
    estado: str
    detalle: str = ""


def _nombre_widget(nodo: ast.expr) -> str:
    """Devuelve el nombre simple del widget usado en una llamada."""
    if isinstance(nodo, ast.Name):
        return nodo.id
    if isinstance(nodo, ast.Attribute):
        return nodo.attr
    return ""


def _texto_kwargs(llamada: ast.Call) -> str:
    """Extrae el texto visible del botón a partir de ``text`` o ``label``."""
    for palabra in ("text", "label"):
        for kw in llamada.keywords:
            if kw.arg != palabra:
                continue
            try:
                valor = ast.literal_eval(kw.value)
            except (ValueError, TypeError):
                return "<dinámico>"
            return str(valor)
    return "<sin texto>"


def _comando_kwargs(llamada: ast.Call) -> ast.expr | None:
    """Devuelve la expresión del ``command`` de un botón."""
    for kw in llamada.keywords:
        if kw.arg == "command":
            return kw.value
    return None


def _metodos_de_clase(clase: ast.ClassDef) -> set[str]:
    """Nombres de los métodos definidos en una clase."""
    return {
        nodo.name
        for nodo in clase.body
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _atributos_de_clase(clase: ast.ClassDef) -> set[str]:
    """Atributos de instancia asignados con ``self.algo = ...``."""
    atributos: set[str] = set()
    for nodo in ast.walk(clase):
        objetivos: list[ast.expr] = []
        if isinstance(nodo, ast.Assign):
            objetivos = list(nodo.targets)
        elif isinstance(nodo, (ast.AnnAssign, ast.AugAssign)):
            objetivos = [nodo.target]
        for objetivo in objetivos:
            if (
                isinstance(objetivo, ast.Attribute)
                and isinstance(objetivo.value, ast.Name)
                and objetivo.value.id == "self"
            ):
                atributos.add(objetivo.attr)
    return atributos


def _referencias_self(nodo: ast.AST) -> set[str]:
    """Atributos ``self.algo`` usados dentro de una expresión."""
    referencias: set[str] = set()
    for hijo in ast.walk(nodo):
        if (
            isinstance(hijo, ast.Attribute)
            and isinstance(hijo.value, ast.Name)
            and hijo.value.id == "self"
        ):
            referencias.add(hijo.attr)
    return referencias


def _validar_objetivo(
    objetivo: ast.expr,
    *,
    metodos: set[str],
    atributos: set[str],
    funciones: set[str],
) -> tuple[bool, str]:
    """Comprueba que el destino de un comando exista."""
    disponibles = metodos | atributos
    if isinstance(objetivo, ast.Name):
        if objetivo.id in funciones:
            return True, objetivo.id
        return False, f"no existe la función «{objetivo.id}»"

    if isinstance(objetivo, ast.Attribute):
        referencias = _referencias_self(objetivo)
        if referencias:
            faltan = sorted(referencias - disponibles)
            if faltan:
                return False, f"no existe el método «{', '.join(faltan)}»"
            return True, objetivo.attr
        return True, objetivo.attr

    if isinstance(objetivo, ast.Lambda):
        referencias = _referencias_self(objetivo)
        faltan = sorted(referencias - disponibles)
        if faltan:
            return False, f"el lambda usa un método inexistente «{', '.join(faltan)}»"
        return True, "lambda"

    return False, "expresión no verificable"


def _analizar_llamada(
    llamada: ast.Call,
    *,
    archivo: Path,
    metodos: set[str],
    atributos: set[str],
    funciones: set[str],
) -> Hallazgo | None:
    """Convierte una llamada que crea un botón en un hallazgo."""
    nombre = _nombre_widget(llamada.func)
    es_menu = (
        isinstance(llamada.func, ast.Attribute)
        and llamada.func.attr == "add_command"
    )
    if nombre not in WIDGETS_CON_COMANDO and not es_menu:
        return None

    texto = _texto_kwargs(llamada)
    comando = _comando_kwargs(llamada)
    if comando is None:
        return Hallazgo(
            archivo=str(archivo.relative_to(RAIZ)),
            linea=llamada.lineno,
            texto=texto,
            comando="—",
            estado="AVISO",
            detalle="sin command",
        )

    try:
        fuente = ast.unparse(comando)
    except Exception:  # noqa: BLE001 - solo es una ayuda de diagnóstico
        fuente = "<expresión>"

    if isinstance(comando, ast.Call):
        destino = _nombre_widget(comando.func)
        if destino == "envolver_callback" and comando.args:
            valido, detalle = _validar_objetivo(
                comando.args[0],
                metodos=metodos,
                atributos=atributos,
                funciones=funciones,
            )
            return Hallazgo(
                archivo=str(archivo.relative_to(RAIZ)),
                linea=llamada.lineno,
                texto=texto,
                comando=fuente,
                estado="OK" if valido else "ERROR",
                detalle=f"envuelto: {detalle}" if valido else detalle,
            )
        return Hallazgo(
            archivo=str(archivo.relative_to(RAIZ)),
            linea=llamada.lineno,
            texto=texto,
            comando=fuente,
            estado="ERROR",
            detalle="el command tiene paréntesis: se ejecuta al crear el botón",
        )

    valido, detalle = _validar_objetivo(
        comando, metodos=metodos, atributos=atributos, funciones=funciones
    )
    return Hallazgo(
        archivo=str(archivo.relative_to(RAIZ)),
        linea=llamada.lineno,
        texto=texto,
        comando=fuente,
        estado="OK" if valido else "ERROR",
        detalle=detalle,
    )


def _recorrer_arbol(archivo: Path) -> Iterable[Hallazgo]:
    """Analiza un archivo y devuelve los hallazgos de sus botones."""
    try:
        arbol = ast.parse(archivo.read_text(encoding="utf-8"), filename=str(archivo))
    except (OSError, SyntaxError) as exc:
        yield Hallazgo(
            archivo=str(archivo.relative_to(RAIZ)),
            linea=0,
            texto="—",
            comando="—",
            estado="ERROR",
            detalle=f"no se pudo analizar: {exc}",
        )
        return

    funciones = {
        nodo.name
        for nodo in arbol.body
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    clases = {
        nodo.name: nodo for nodo in arbol.body if isinstance(nodo, ast.ClassDef)
    }
    todos_los_metodos: set[str] = set()
    todos_los_atributos: set[str] = set()
    for clase in clases.values():
        todos_los_metodos.update(_metodos_de_clase(clase))
        todos_los_atributos.update(_atributos_de_clase(clase))

    for nodo in ast.walk(arbol):
        if not isinstance(nodo, ast.Call):
            continue
        hallazgo = _analizar_llamada(
            nodo,
            archivo=archivo,
            metodos=todos_los_metodos,
            atributos=todos_los_atributos,
            funciones=funciones,
        )
        if hallazgo is not None:
            yield hallazgo


def main() -> int:
    """Analiza los archivos y muestra la tabla de botones revisados."""
    if sys.stdout is not None:
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    hallazgos = [h for archivo in ARCHIVOS for h in _recorrer_arbol(archivo)]
    hallazgos.sort(key=lambda h: (h.archivo, h.linea))

    print("Verificación de botones de BibliaPro")
    print("=" * 78)
    print(f"{'Archivo':<24} {'Línea':>5}  {'Texto':<24} {'Estado':<6} Comando")
    print("-" * 78)
    for hallazgo in hallazgos:
        texto = hallazgo.texto[:24]
        print(
            f"{hallazgo.archivo:<24} {hallazgo.linea:>5}  {texto:<24} "
            f"{hallazgo.estado:<6} {hallazgo.comando}"
        )
        if hallazgo.detalle:
            print(f"{'':<31} ↳ {hallazgo.detalle}")

    errores = [h for h in hallazgos if h.estado == "ERROR"]
    avisos = [h for h in hallazgos if h.estado == "AVISO"]
    print("-" * 78)
    print(
        f"Total: {len(hallazgos)} · OK: "
        f"{len(hallazgos) - len(errores) - len(avisos)} · "
        f"avisos: {len(avisos)} · errores: {len(errores)}"
    )
    if errores:
        print("\nHay comandos inválidos que deben corregirse.")
        return 1
    print("\nTodos los comandos revisados son válidos.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
