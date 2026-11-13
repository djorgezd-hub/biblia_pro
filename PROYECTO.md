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

## Búsqueda en tres niveles

La búsqueda se abre con el botón **Buscar** de la barra superior o pulsando
`Enter` en la caja de búsqueda. El panel permite elegir entre tres modos.

### Nivel 1: palabras (FTS5)

`core/busqueda.py` traduce la consulta a la sintaxis de FTS5:

| Ejemplo | Significado |
| --- | --- |
| `principio` | Versículos que contienen la palabra |
| `"en el principio"` | Frase exacta, en ese orden |
| `Dios AND luz` | Ambas palabras presentes |
| `Dios OR pastor` | Cualquiera de las dos |
| `Dios NOT pastor` | `Dios` sin `pastor` |
| `temer*` | Prefijo: `temer`, `temeré`, `temeroso`… |
| `(fe OR paz) AND consuelo` | Agrupación con paréntesis |

La tabla `versiculos_fts` usa `unicode61 remove_diacritics 2`, por lo que las
tildes no afectan a la búsqueda. `Database.buscar` se mantiene compatible con
las pruebas anteriores; el parser nuevo vive en `ServicioBusqueda`.

### Nivel 2: sinónimos y concordancia

- `data/sinonimos.json` contiene ocho temas: **miedo, consuelo, fe, perdón,
  esperanza, paz, gozo y sabiduría**, cada uno con palabras relacionadas y
  referencias de ejemplo.
- `data/concordancia.json` contiene **200 entradas** de la concordancia de
  Strong (100 hebreas y 100 griegas), con lema, transliteración, glosa en
  español y palabras clave.
- `core/expansion.py` detecta los temas presentes en la consulta y sustituye
  cada palabra por un grupo `(palabra OR sinónimo1* OR sinónimo2*)`. Los
  sinónimos se emiten como prefijos porque FTS5 no aplica *stemming*.
- La expansión **no toca** las frases entre comillas ni los operadores. Una
  consulta como `"santo temor" AND paz` conserva la frase literal.
- La concordancia también aporta palabras relacionadas cuando una glosa
  coincide con la consulta.

Ejemplo real: `consuelo cuando tengo miedo` se expande a grupos de sinónimos
(`consuelo`, `aliento`, `temor`, `temer`, …) y ya en el nivel 2 encuentra
**Salmos 23:4** aunque el versículo no comparta las palabras originales.

### Nivel 3: significado con IA

`ai/embeddings.py` usa `sentence-transformers` con el modelo
`paraphrase-multilingual-MiniLM-L12-v2`:

1. La primera búsqueda semántica calcula los embeddings de todos los
   versículos y los guarda en `data/embeddings.npy`.
2. Los metadatos (`modelo`, dimensión, cantidad, huella del texto e ids) se
   guardan en `data/embeddings.meta.json`.
3. Las siguientes ejecuciones cargan la matriz si el modelo y el texto
   bíblico no cambiaron.
4. La consulta se codifica con el mismo modelo y se compara por similitud
   coseno. Se devuelven los **20 resultados** más parecidos con su puntuación.
5. El cálculo se ejecuta en un hilo aparte y el panel muestra una barra de
   progreso.

La primera ejecución necesita descargar el modelo (unos 470 MB) y puede
tardar varios minutos. El modelo queda en `.cache/modelos/`, que está
ignorado por Git.

#### Motor Rust y respaldo NumPy

La implementación NumPy sigue siendo la referencia y el respaldo. El módulo
opcional `biblia_rust` (Rust + PyO3 + maturin) replica el mismo algoritmo y se
usa automáticamente cuando está instalado; en caso contrario, la aplicación
carga NumPy sin fallar. `ai/motor_busqueda.py` centraliza la elección y
registra en el log `Motor de búsqueda vectorial: Rust (biblia_rust)` o
`Motor de búsqueda vectorial: NumPy (referencia)`.

Para compilar el módulo:

```bash
pip install maturin
cd rust_biblia
maturin develop --release
```

Si no hay un entorno virtual activo, usa `maturin build --release` y luego
`pip install target/wheels/biblia_rust-*.whl`. El crate calcula la similitud
coseno de forma manual (sin `ndarray` ni `rayon`) para evitar dependencias;
el corpus actual no justifica la paralelización. Los errores de dimensión se
convierten en `ValueError` de Python.

`tests/test_rust.py` compara índices y puntuaciones contra NumPy con vectores
aleatorios de semilla fija (diferencia menor que `1e-5`), comprueba los
empates, el recorte de `k` y los errores de dimensión. Si el módulo no está
compilado, el archivo se omite con instrucciones claras.

### Interfaz

`ui/panel_busqueda.py` es una ventana `CTkToplevel` con:

- caja de texto y selector **Palabras / Significado (IA) / Ambos**;
- resultados clicables con referencia, texto resaltado y puntuación;
- barra de progreso durante el cálculo de embeddings;
- hilo de trabajo independiente y cola hacia el hilo de Tk.

Al hacer clic en un resultado se abre el capítulo en la ventana principal y se
resalta el versículo.

## Herramientas de estudio

Al seleccionar un versículo se abre un panel lateral (`ui/panel_estudio.py`)
con cinco pestañas:

| Pestaña | Contenido |
| --- | --- |
| **Notas** | Notas del versículo: crear, editar, guardar y eliminar. |
| **Marcas** | Marcadores de cuatro colores y lista de todos los marcados. |
| **Refs** | Referencias cruzadas del pasaje, en ambos sentidos. |
| **Original** | Entrada de la concordancia para una palabra clave. |
| **Trad.** | Comparación de traducciones lado a lado. |

La lógica está separada de Tk en `core/estudio.py`:

- `ServicioEstudio` administra notas y marcadores en SQLite, carga
  `data/referencias_cruzadas.json` y consulta `data/concordancia.json`.
- `exportar_notas` escribe `.txt` o `.md`, crea los directorios que falten y
  devuelve la ruta final.
- Las referencias cruzadas se indexan por sus dos extremos, de modo que
  `Génesis 3:15` encuentra `Apocalipsis 12:9` y viceversa. El archivo incluye
  188 relaciones.
- La búsqueda en la concordancia prioriza coincidencias exactas de palabra
  clave y luego revisa lema, transliteración, definición y código.

`ui/notas_vista.py` es una ventana con todas las notas, búsqueda por contenido
o referencia y exportación a `.txt` o `.md`.

`core/traducciones.py` define el modelo `Traduccion` y la función
`comparar_versiculos`. `ui/comparador_traducciones.py` muestra dos columnas;
mientras solo exista la RV1909, la segunda columna indica que falta añadir otra
traducción.

## Asistente bíblico con Claude

`ai/asistente.py` implementa `AsistenteBiblico`, un cliente de
`https://api.anthropic.com/v1/messages` basado en `requests`:

- **`explicar_pasaje(referencia, texto)`**: pide contexto histórico,
  significado y aplicación, limita la explicación a 300 palabras y añade el
  aviso de estudio.
- **`sugerir_temas(texto)`**: pide un objeto JSON con `temas` y `palabras`.
  `extraer_json` admite cercas de código y `validar_sugerencia` comprueba que
  ambas listas existan y no estén vacías; si el JSON no es válido se lanza
  `ErrorRespuestaInvalida`, que la interfaz muestra sin cerrar la app.
- **`responder_pregunta(pregunta, contexto)`**: responde usando el pasaje como
  contexto principal.

La clave se lee de `ANTHROPIC_API_KEY` en el momento de crear el asistente. Si
falta, `disponible` es `False` y `mensaje_disponibilidad` explica cómo
configurarla. Los errores HTTP 401, 403, 429, 5xx, los tiempos de espera y la
falta de conexión se traducen a mensajes claros mediante `ErrorAsistente`.

Las explicaciones se guardan en la tabla `cache_asistente` (clave, tipo,
referencia, contenido y fecha). La clave combina la referencia normalizada y una
huella SHA-256 del texto, de modo que el mismo pasaje no vuelve a llamar a la
API. La caché se puede abrir con una conexión propia por operación
(`ruta_base_datos`) para usarla desde el hilo secundario de la interfaz.

`ui/panel_asistente.py` es un `CTkToplevel` con:

- botones **Explicar pasaje** y **Temas relacionados**;
- caja de preguntas y botón **Enviar**;
- indicador de carga y estado;
- chat desplazable con etiquetas de usuario, asistente y avisos;
- aviso permanente de ayuda de estudio y desactivación clara si falta la clave.

Todo el trabajo de red se ejecuta en un `ThreadPoolExecutor` y los resultados
llegan al hilo de Tk por una cola. Las pruebas inyectan una sesión HTTP simulada
y no realizan llamadas reales.

## Cómo ampliar la concordancia

`data/concordancia.json` es un JSON con esta forma:

```json
{
  "version": "Strong's Exhaustive Concordance (1890), selección",
  "total": 200,
  "entradas": [
    {
      "codigo": "H430",
      "idioma": "hebreo",
      "lema": "אֱלֹהִים",
      "transliteracion": "ʼĕlôhîym",
      "definicion": "Dios; elohim; plenitud de poder",
      "definicion_original": "gods in the ordinary sense; ...",
      "palabras_clave": ["Dios", "elohim", "plenitud", "poder"]
    }
  ]
}
```

Para ampliarla:

1. Añade objetos al arreglo `entradas`. El campo `codigo` debe ser único
   (`H` para hebreo, `G` para griego).
2. Escribe en `palabras_clave` términos **en español** que aparezcan en el
   texto bíblico; son los que `core/expansion.py` indexa. Evita frases largas:
   el índice separa las palabras automáticamente.
3. Actualiza `total` al número de entradas.
4. Ejecuta las pruebas: `python -m pytest -q`.

La selección actual de 200 entradas se generó a partir de la concordancia de
Strong (1890, dominio público). Para disponer de la obra completa puede
usarse el JSON de Open Scriptures (`openscriptures/strongs`, CC-BY-SA) y
convertir sus campos `lemma`, `xlit`, `strongs_def` y `kjv_def` al formato
anterior. Las glosas en español de esta selección son una adaptación propia.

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
├── core/          # lógica: base de datos, navegación, versículo diario y estudio
├── data/          # SQLite, textos fuente, JSON de sinónimos, concordancia, referencias y versículos diarios
├── ui/            # ventanas, paneles y componentes
├── ai/            # embeddings y asistente con la API de Claude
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
| 4 | Búsqueda: FTS5, sinónimos y concordancia | [x] |
| 5 | Plan de lectura | [ ] |
| 6 | Asistente con IA (Anthropic) y embeddings locales | [ ] |
| 7 | Mapas bíblicos interactivos | [ ] |
| 8 | Mascota animada 2D | [ ] |
| 9 | Escenas 3D con Three.js y pywebview | [ ] |
| 10 | Módulo Rust `biblia_rust` para búsqueda vectorial (opcional) | [x] |
| 11 | Pruebas, empaquetado y documentación final | [ ] |

> Nota: el módulo Rust se desarrolló como «Fase 5» del plan de trabajo
> solicitado; en este roadmap corresponde a la fase 10. La búsqueda semántica
> local de la fase 6 ya está operativa y usa el motor Rust cuando está
> compilado, con NumPy como respaldo.
>
> Las herramientas de estudio se desarrollaron como «Fase 6» del plan
> solicitado y complementan este roadmap: notas, marcadores, referencias
> cruzadas, concordancia y comparación de traducciones ya están operativas.
>
> El asistente con la API de Claude se desarrolló como «Fase 7» del plan
> solicitado; en este roadmap corresponde a la fase 6. Incluye caché en SQLite,
> manejo de errores sin cerrar la aplicación y pruebas con la API simulada.
