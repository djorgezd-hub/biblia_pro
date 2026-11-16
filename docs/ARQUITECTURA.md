# Arquitectura de BibliaPro

Este documento describe cómo se organiza BibliaPro, qué responsabilidad tiene
cada capa y cómo se conectan Python, Rust y JavaScript. La regla principal es
que la lógica de negocio no depende de Tkinter: las pruebas pueden ejecutar la
mayor parte del sistema sin abrir una ventana.

## 1. Vista general

```mermaid
flowchart TB
    subgraph Presentacion["Presentación"]
        UI["ui/ · CustomTkinter"]
        WEB["escenas3d/web/ · HTML + CSS + JavaScript"]
        MASCOTA["mascota/ · Canvas de Tkinter"]
        MAPA["ui/vista_mapa.py · Canvas de Tkinter"]
    end

    subgraph Aplicacion["Aplicación y servicios"]
        MAIN["main.py · arranque y ciclo de vida"]
        BUSQUEDA["core/busqueda.py · FTS5 + expansión"]
        ESTUDIO["core/estudio.py · notas, marcas, referencias"]
        NAV["core/navegacion.py · libros y capítulos"]
        DIARIO["core/versiculo_diario.py · lectura diaria"]
        ASISTENTE["ai/asistente.py · API de Gemini"]
        EMBEDDINGS["ai/embeddings.py · búsqueda semántica"]
        MOTOR["ai/motor_busqueda.py · selector de motor"]
        LANZADOR["escenas3d/lanzador.py · pywebview o navegador"]
        GEOGRAFIA["mapas/geografia.py · proyección y rutas"]
    end

    subgraph Datos["Datos y configuración"]
        CONFIG["config.py · rutas, constantes y tema"]
        DB[("SQLite · data/biblia.db")]
        JSON["data/*.json · sinónimos, concordancia, referencias, versículos"]
        MAPAS["mapas/*.json · lugares y viajes"]
        IMPORTADOR["data/importador.py · Libro|Capitulo|Versiculo|Texto"]
    end

    subgraph Nativo["Extensión nativa opcional"]
        RUST["rust_biblia/ · PyO3 + maturin"]
    end

    UI --> MAIN
    MAIN --> CONFIG
    MAIN --> DB
    MAIN --> NAV
    MAIN --> DIARIO
    MAIN --> UI
    MAIN --> LANZADOR
    UI --> BUSQUEDA
    UI --> ESTUDIO
    UI --> ASISTENTE
    UI --> MAPA
    UI --> MASCOTA
    BUSQUEDA --> DB
    BUSQUEDA --> JSON
    ESTUDIO --> DB
    ESTUDIO --> JSON
    DIARIO --> DB
    DIARIO --> JSON
    ASISTENTE --> DB
    ASISTENTE --> CONFIG
    EMBEDDINGS --> DB
    EMBEDDINGS --> MOTOR
    MOTOR --> RUST
    MOTOR --> EMBEDDINGS
    GEOGRAFIA --> MAPAS
    MAPA --> GEOGRAFIA
    LANZADOR --> WEB
    IMPORTADOR --> DB
```

La misma arquitectura se puede leer como capas concéntricas:

```text
┌──────────────────────────────────────────────────────────────┐
│ Presentación                                                 │
│ ui/ · mascota/ · escenas3d/web/ (HTML, CSS, JS)              │
├──────────────────────────────────────────────────────────────┤
│ Aplicación y servicios                                       │
│ main.py · core/ · ai/ · mapas/ · escenas3d/lanzador.py       │
├──────────────────────────────────────────────────────────────┤
│ Datos                                                        │
│ SQLite · data/*.json · mapas/*.json · data/importador.py     │
├──────────────────────────────────────────────────────────────┤
│ Integración nativa opcional                                  │
│ rust_biblia/ (PyO3) · NumPy como respaldo                     │
└──────────────────────────────────────────────────────────────┘
```

Reglas de dependencia:

- `ui/` puede importar `core/`, `ai/`, `mapas/`, `mascota/` y `config`; nunca
  al contrario.
- `core/`, `ai/`, `mapas/` y `data/` no importan Tkinter ni CustomTkinter.
- `config.py` no contiene lógica de negocio: solo rutas, identidad, paleta y
  constantes.
- Las dependencias opcionales (Rust, `sentence-transformers`, `pywebview`) se
  importan de forma diferida y tienen un respaldo funcional.

## 2. Capas y responsabilidades

| Capa | Archivos principales | Responsabilidad |
| --- | --- | --- |
| Presentación | `ui/ventana_principal.py`, `ui/panel_busqueda.py`, `ui/panel_estudio.py`, `ui/panel_asistente.py`, `ui/vista_mapa.py`, `ui/notas_vista.py`, `ui/configuracion.py`, `ui/tarjeta_diaria.py` | Ventanas, paneles, eventos y presentación. |
| Presentación web | `escenas3d/web/index.html`, `js/main.js`, `js/controles.js`, `js/escenas/*.js` | Renderizado 3D con Three.js y controles orbitales. |
| Arranque | `main.py` | Configura logging, prepara datos, recupera la última lectura y abre la ventana. |
| Navegación | `core/navegacion.py` | Canon de 66 libros, capítulos y referencias anterior/siguiente. |
| Datos | `core/database.py`, `data/importador.py` | Esquema SQLite, FTS5, transacciones e importación de texto. |
| Búsqueda | `core/busqueda.py`, `core/expansion.py` | FTS5, operadores, frases, sinónimos y concordancia. |
| Estudio | `core/estudio.py`, `core/traducciones.py` | Notas, marcadores, referencias cruzadas, concordancia y comparación. |
| Versículo diario | `core/versiculo_diario.py` | Selección determinista por fecha y registro en SQLite. |
| Asistente | `ai/asistente.py` | Cliente de Gemini, validación de respuestas y caché. |
| Búsqueda semántica | `ai/embeddings.py` | Embeddings multilingües, caché y similitud coseno. |
| Motor vectorial | `ai/motor_busqueda.py` | Elige Rust o NumPy sin que la interfaz lo note. |
| Mapas | `mapas/geografia.py`, `mapas/*.json` | Lugares, etapas, proyección, zoom y rutas. |
| Mascota | `mascota/personaje.py`, `mascota/dialogos.py` | Animación en Canvas, estados y frases bíblicas. |
| Escenas 3D | `escenas3d/lanzador.py`, `escenas3d/web/` | Lanzamiento en proceso aparte y aplicación web local. |
| Empaquetado | `build.py` | PyInstaller con `assets`, `data`, `mapas` y `escenas3d/web`. |

## 3. Flujo de arranque

```text
python main.py
  │
  ├─ configurar_logging()          crea data/, data/textos/, data/logs/ y .cache/modelos/
  ├─ aplicar_tema()                configura CustomTkinter
  ├─ Database()                    abre data/biblia.db y crea el esquema si falta
  ├─ _preparar_datos()             registra los 66 libros e importa biblia_ejemplo.txt si está vacía
  ├─ Preferencias()                lee data/preferencias.json
  ├─ ServicioVersiculoDiario()     siembra y registra el versículo del día
  ├─ obtener_ultima_lectura()      recupera la última referencia o empieza en Génesis 1
  └─ VentanaPrincipal(...)         abre la interfaz y entra en mainloop()
```

Si la base está vacía, la aplicación sigue siendo utilizable con
`data/biblia_ejemplo.txt`. Para cargar la Biblia completa se usa
`data/importador.py` con el formato `Libro|Capitulo|Versiculo|Texto`; la
operación es idempotente y se confirma en una sola transacción por archivo.

## 4. Modelo de datos

SQLite contiene las siguientes tablas:

| Tabla | Contenido |
| --- | --- |
| `libros` | Los 66 libros canónicos con nombre, abreviatura, testamento y orden. |
| `versiculos` | Texto bíblico, con unicidad por `(libro_id, capitulo, numero)`. |
| `versiculos_fts` | Tabla virtual FTS5 con contenido externo y tokenizador `unicode61 remove_diacritics 2`. |
| `notas` | Notas por versículo con fechas de creación y modificación. |
| `marcadores` | Color del marcador por versículo. |
| `historial_lectura` | Última lectura y navegación reciente. |
| `versiculo_diario` | Versículo asignado a cada fecha. |
| `cache_asistente` | Respuestas de Gemini reutilizables por clave SHA-256. |

Los disparadores `versiculos_ai`, `versiculos_ad` y `versiculos_au` mantienen
`versiculos_fts` sincronizada con `versiculos` en inserciones, borrados y
actualizaciones.

Los datos que no cambian con el usuario viven en JSON versionado:

- `data/sinonimos.json`: temas bíblicos y palabras relacionadas.
- `data/concordancia.json`: selección de Strong con glosas en español.
- `data/referencias_cruzadas.json`: relaciones entre pasajes.
- `data/versiculos_diarios.json`: 365 lecturas diarias.
- `mapas/datos_lugares.json` y `mapas/datos_viajes.json`: geografía y rutas.

## 5. Búsqueda en tres niveles

```text
Consulta del usuario
        │
        ├─ Nivel 1: core/busqueda.py ──► FTS5 (palabras, frases, AND/OR/NOT, prefijos)
        │
        ├─ Nivel 2: core/expansion.py ─► sinónimos + concordancia ─► FTS5
        │
        └─ Nivel 3: ai/embeddings.py ──► sentence-transformers ──► similitud coseno
                                                │
                                                └─ ai/motor_busqueda.py
                                                       ├─ biblia_rust (si existe)
                                                       └─ NumPy (respaldo)
```

El panel `ui/panel_busqueda.py` ofrece los modos **Palabras**, **Significado
(IA)** y **Ambos**. Los cálculos pesados se ejecutan en un hilo secundario y los
resultados vuelven al hilo de Tk mediante una cola.

## 6. Conexión Python ↔ Rust

Rust es una extensión **opcional** para acelerar la similitud coseno. No
contiene lógica de interfaz ni acceso a SQLite.

```text
ai/embeddings.py
      │  top_k_similares(matriz, consulta, k)
      ▼
ai/motor_busqueda.py
      │  importlib.import_module("biblia_rust")
      ├── si el módulo existe y expone top_k_similares ──► biblia_rust.top_k_similares(...)
      └── si no existe, falla o devuelve un error ───────► implementación NumPy
```

- El crate está en `rust_biblia/` y se compila con PyO3 + maturin.
- La función exportada es `top_k_similares(matriz, consulta, k)` y devuelve
  `[(indice, similitud), ...]` ordenado de mayor a menor, con empates por índice
  ascendente.
- Los errores de dimensión se convierten en `ValueError` de Python.
- El motor elegido se registra una sola vez:
  `Motor de búsqueda vectorial: Rust (biblia_rust)` o
  `Motor de búsqueda vectorial: NumPy (referencia)`.
- Si el módulo no está compilado, `tests/test_rust.py` se omite con un mensaje
  claro y la aplicación sigue funcionando con NumPy.

Compilación:

```powershell
pip install maturin
cd rust_biblia
maturin build --release
pip install target\wheels\biblia_rust-*.whl
```

## 7. Conexión Python ↔ JavaScript

La interfaz principal y las escenas 3D son procesos separados. Python no
ejecuta JavaScript directamente: abre una página local en un contenedor web.

```text
ui/ventana_principal.py
      │  _abrir_escena_3d()
      ▼
escenas3d/lanzador.py
      │  subprocess.Popen([...])
      ├── pywebview disponible ──► create_window(...) + start()
      └── pywebview ausente/falla ─► webbrowser.open(file:///.../index.html)
                                          │
                                          ▼
                              escenas3d/web/index.html
                                          │
                              vendor/three/three.min.js (UMD r149)
                                          │
                              js/main.js ─► js/escenas/registro.js
                                          │
                              js/escenas/eden.js · arca.js
```

Detalles de la conexión:

- `escenas3d/lanzador.py` construye una URL `file://` y añade
  `?escena=<id>` cuando se pide una escena concreta.
- `js/main.js` lee ese parámetro, carga el archivo indicado en
  `js/escenas/registro.js` y monta la escena.
- Cada escena recibe `{ancho, alto, domElement}` y devuelve
  `{escena, camara, actualizar, destruir}`.
- Three.js se carga como build UMD local para evitar el bloqueo CORS de los
  módulos ES desde `file://`. No hay peticiones de red ni modelos externos.
- El lanzador se ejecuta con `subprocess.Popen` para no bloquear Tkinter. En un
  ejecutable de PyInstaller se vuelve a invocar el mismo `.exe` con
  `--escenas3d`; en modo fuente se usa `python -m escenas3d.lanzador`.

## 8. Asistente con IA

```text
ui/panel_asistente.py
      │  hilo secundario + cola
      ▼
ai/asistente.py
      ├─ lee la clave con config.clave_gemini(): .env o GEMINI_API_KEY
      ├─ consulta https://generativelanguage.googleapis.com/v1beta/models/
      │  con :generateContent, encabezado x-goog-api-key y requests
      ├─ lee candidates[0].content.parts[*].text
      ├─ valida la respuesta y limita la explicación a 300 palabras
      ├─ guarda/lee la caché en SQLite (cache_asistente)
      └─ traduce 401, 403, 429, 5xx, timeout y errores de red a ErrorAsistente
```

La clave se lee del archivo `.env` de la raíz, que `config.py` carga con
`python-dotenv` al importarse, o de la variable de entorno `GEMINI_API_KEY` como
respaldo. Si falta, `disponible` es `False`, el panel muestra un aviso claro y
desactiva sus controles. La aplicación nunca se cierra por un error del
asistente y la clave no aparece en logs ni mensajes de error.

## 9. Degradación de dependencias opcionales

| Dependencia | Si está disponible | Si falta |
| --- | --- | --- |
| `biblia_rust` | Similitud coseno en Rust. | Se usa NumPy; se registra en el log. |
| `sentence-transformers` | Búsqueda por significado y caché de embeddings. | El modo semántico muestra un error controlado; el resto sigue funcionando. |
| `pywebview` | Ventana nativa para las escenas 3D. | Se abre el navegador predeterminado y se registra el modo. |
| `GEMINI_API_KEY` | Asistente activo. | Aviso claro y controles desactivados. |
| `assets/mapa_base.png` | Fondo real del mapa. | Se dibuja un mapa esquemático. |

## 10. Empaquetado

`build.py` usa PyInstaller y añade explícitamente:

- `assets/` → `assets`
- `data/` (sin base de datos, preferencias, embeddings ni logs) → `data`
- `mapas/` → `mapas`
- `escenas3d/web/` → `escenas3d/web`

También recoge los recursos de `customtkinter` y, si están instalados,
`webview` y `biblia_rust`. El modo predeterminado es `--onedir`; `--onefile`
genera un único ejecutable. La opción `--con-ia` añade
`sentence-transformers`, `transformers` y `torch` (el paquete crece mucho).

En un ejecutable empaquetado, `config.DIRECTORIO_RAIZ` apunta a la carpeta
interna de PyInstaller. La aplicación escribe la base de datos y los logs en esa
misma carpeta, por lo que conviene instalar el resultado en una ubicación con
permisos de escritura (por ejemplo, `%LOCALAPPDATA%\BibliaPro` o una carpeta del
usuario).

## 11. Pruebas y puntos de extensión

- `tests/` cubre base de datos, navegación, importación, búsqueda, expansión,
  embeddings, motor Rust/NumPy, estudio, asistente, mapas, mascota, escenas 3D y
  versículo diario.
- `tests/test_vista_mapa.py` usa un lienzo falso para verificar que el fondo se
  genera una sola vez por tamaño y que cambiar de etapa reutiliza los marcadores.
- La lógica sin Tk se prueba directamente; las ventanas se prueban con objetos
  simulados y sin abrir una pantalla real.
- Para añadir una escena 3D basta con crear `js/escenas/mi_escena.js`, registrar
  su entrada en `registro.js` y ejecutar `node --check`.
- Para ampliar la concordancia se añaden entradas a `data/concordancia.json` y
  se actualiza su campo `total`.
- Para añadir otra traducción se implementa el modelo de `core/traducciones.py`
  y se conecta en `ui/comparador_traducciones.py`.

## 12. Redibujado incremental de los mapas

`ui/vista_mapa.py` evita recrear el lienzo en cada interacción:

```text
_dibujar_fondo()
   ├─ fondo real: recorta y cachea la PhotoImage; se reutiliza si no cambia
   │              el tamaño ni el encuadre
   └─ fondo esquemático: se genera una vez por (ancho, alto)
          └─ _reubicar_fondo(): Canvas.scale + Canvas.move sobre "fondo_movil"
                 └─ _actualizar_etiquetas_grilla(): recoloca las 12 etiquetas

_actualizar_ruta()      → coords/itemconfigure sobre dos líneas persistentes
_actualizar_marcadores()→ crea una vez los 96 elementos y luego solo cambia
                          coords y estilos de los lugares afectados
_actualizar_seleccion() → mueve o muestra un único anillo persistente
_reconstruir_lugares_etapa() → reutiliza una reserva de botones y solo cambia
                               el texto de los que difieren
_actualizar_detalle()   → omite los configure cuyo texto no cambió
```

El rectángulo base del fondo conserva la etiqueta `fondo_rect` y queda fijo al
lienzo (`dtag` de `fondo_movil` y `movible`), de modo que el resultado visual es
idéntico al del redibujado completo anterior. El primer texto con emoji y ajuste
de línea se configura durante la construcción para no bloquear una acción. La
animación sigue usando `after()` y el zoom y el arrastre agrupan las peticiones
en un único redibujo cada 50 ms.

Las funciones críticas llevan el decorador `_medir`: registran su tiempo con
`time.perf_counter()`, escriben en `DEBUG` y generan un `WARNING` si superan los
100 ms.
