# BibliaPro

## Objetivo

BibliaPro es una aplicación de escritorio de estudio bíblico, pensada para la lectura,
la búsqueda, el análisis y la enseñanza de las Escrituras. La aplicación combina una
interfaz nativa de escritorio con herramientas de búsqueda avanzada, asistencia por IA,
mapas, una mascota animada y escenas tridimensionales.

## Stack

| Capa | Tecnología |
| --- | --- |
| Interfaz y lógica | Python 3.11+ con CustomTkinter |
| Datos | SQLite con FTS5 |
| Búsqueda vectorial (opcional) | Rust con PyO3 y maturin (módulo `biblia_rust`) |
| Escenas 3D | JavaScript con Three.js dentro de pywebview |
| Pruebas | pytest |

## Texto bíblico

La versión base es la **Reina-Valera 1909**, de dominio público.

## Reglas de código

- Docstrings y anotaciones de tipo (*type hints*) en español.
- Arquitectura en capas: **datos**, **lógica** e **interfaz**.
- Ninguna clave de API en el código: solo se leen desde variables de entorno.
- Registro de eventos con el módulo `logging`; nunca `print` para errores.
- Las dependencias opcionales (Rust, modelos de embeddings, pywebview) deben degradar
  con elegancia cuando no estén disponibles.

## Estructura del proyecto

```text
biblia_pro/
├── main.py
├── config.py
├── requirements.txt
├── PROYECTO.md
├── README.md
├── core/          # lógica: base de datos, navegación, versículo diario
├── data/          # SQLite, textos fuente, JSON de sinónimos, concordancia y versículos diarios
├── ui/            # ventanas, paneles y componentes
├── ai/            # embeddings y asistente con API
├── mapas/         # datos y vista de mapas
├── mascota/       # personaje animado 2D
├── escenas3d/     # launcher pywebview y archivos web
│   └── web/       # index.html, JS, CSS, vendor/three
├── rust_biblia/   # crate de Rust (PyO3 + maturin)
├── assets/
├── tests/
└── docs/
```

## Fases

| # | Fase | Estado |
| --- | --- | --- |
| 0 | Estructura del proyecto, configuración y repositorio Git | [x] |
| 1 | Capa de datos: esquema SQLite, FTS5 e importación de la RV1909 | [x] |
| 2 | Interfaz base: ventana principal, tema y navegación entre paneles | [x] |
| 3 | Lectura bíblica: libros, capítulos, versículos, marcadores y versículo diario | [x] |
| 4 | Búsqueda: FTS5, sinónimos y concordancia | [ ] |
| 5 | Plan de lectura | [ ] |
| 6 | Asistente con IA (Anthropic) y embeddings locales | [ ] |
| 7 | Mapas bíblicos interactivos | [ ] |
| 8 | Mascota animada 2D | [ ] |
| 9 | Escenas 3D con Three.js y pywebview | [ ] |
| 10 | Módulo Rust `biblia_rust` para búsqueda vectorial (opcional) | [ ] |
| 11 | Pruebas, empaquetado y documentación final | [ ] |
