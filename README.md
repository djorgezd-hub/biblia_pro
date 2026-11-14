# BibliaPro

Aplicación de escritorio de estudio bíblico basada en la Reina-Valera 1909
(dominio público).

## Estado

Fases 0 a 9 completadas: estructura, base de datos con FTS5, importación de
textos, ventana principal de lectura, versículo diario, búsqueda en tres
niveles (palabras, sinónimos y significado), herramientas de estudio, asistente
bíblico, mapas interactivos, mascota animada y escenas 3D. El módulo nativo
opcional `biblia_rust` para la búsqueda vectorial también está implementado y
probado. El avance detallado está en [PROYECTO.md](PROYECTO.md).

## Requisitos

- Python 3.11 o superior
- Rust y maturin (solo para el módulo opcional `biblia_rust`)
- `sentence-transformers` y `numpy` para la búsqueda por significado. La
  primera ejecución descarga el modelo multilingüe (unos 470 MB).
- `pywebview` para las escenas 3D. Es opcional: si no está instalado, el
  lanzador abre la misma página en el navegador predeterminado y lo registra
  en `data/logs/bibliapro.log`.

## Instalación

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Ejecución

```bash
python main.py
```

Si la base de datos está vacía, la primera ejecución importa automáticamente
`data/biblia_ejemplo.txt` para que la ventana tenga contenido de prueba.

## Versículo del día

Al iniciar, BibliaPro muestra una tarjeta con el versículo diario, su
referencia y la fecha en español. Desde la tarjeta se puede leer el pasaje en
contexto, guardar el versículo como marcador o copiarlo al portapapeles.

La selección es determinista: la misma fecha devuelve siempre el mismo
versículo y, al agotarse las 365 lecturas de
`data/versiculos_diarios.json`, la lista vuelve a comenzar. Cada día se guarda
el registro correspondiente en la tabla `versiculo_diario`.

La tarjeta se puede desactivar al iniciar desde **Configuración** en la barra
lateral. La preferencia se conserva en `data/preferencias.json`. El botón
**Versículo del día** permite abrirla en cualquier momento.

## Herramientas de estudio

Haz clic en cualquier versículo del lector para abrir el panel lateral de
estudio, o usa el botón **📝 Notas y estudio** de la barra lateral. El panel se
oculta al cambiar de capítulo y tiene cinco pestañas:

- **Notas**: crea, edita, guarda y elimina notas del versículo. El botón
  **Todas** abre la ventana de notas con búsqueda por texto o referencia y
  exportación a `.txt` o `.md`.
- **Marcas**: cuatro colores (dorado, azul, verde y rojo). Volver a marcar un
  versículo actualiza su color; **Quitar marcador** lo elimina. La lista
  muestra todos los versículos marcados y permite abrirlos.
- **Refs**: referencias cruzadas del versículo, consultadas en ambos sentidos
  desde `data/referencias_cruzadas.json` (188 relaciones). Por ejemplo,
  **Génesis 3:15** enlaza con **Apocalipsis 12:9**.
- **Original**: elige una palabra clave y consulta su entrada de
  `data/concordancia.json` (lema, transliteración y definición).
- **Trad.**: comparación de traducciones lado a lado. La estructura admite
  varias versiones; por ahora solo la Reina-Valera 1909 tiene texto y la
  segunda columna muestra un marcador de posición.

Las notas y los marcadores se guardan en SQLite. La lógica está en
`core/estudio.py` y `core/traducciones.py`, separada de la interfaz para poder
probarla sin Tk.

## Asistente bíblico (Claude)

El botón **🤖 Asistente bíblico** de la barra lateral abre un chat sobre el
versículo seleccionado. Ofrece tres acciones:

- **Explicar pasaje**: contexto histórico, significado y aplicación, con un
  máximo de 300 palabras.
- **Temas relacionados**: temas y palabras clave en formato JSON validado.
- **Preguntas**: respuestas breves usando el pasaje como contexto.

Cada respuesta incluye un aviso que recuerda que es una ayuda de estudio y que
debe contrastarse con la Biblia y con comentarios confiables. Las llamadas se
ejecutan en un hilo secundario, con indicador de carga, y la ventana nunca
cierra la aplicación ante un error.

La clave se lee de `ANTHROPIC_API_KEY`. Si falta, el panel muestra un mensaje
claro y desactiva sus controles, pero la aplicación sigue funcionando. También
se informan sin bloquear la app los casos de falta de conexión, clave inválida,
límite de uso y tiempo de espera.

Las explicaciones se guardan en la tabla `cache_asistente` de SQLite. Al volver
a pedir el mismo pasaje se reutiliza la respuesta y no se repite la llamada a la
API. La lógica está en `ai/asistente.py` y la interfaz en
`ui/panel_asistente.py`.

## Mapas bíblicos

El botón **🗺 Mapas bíblicos** de la barra lateral abre una ventana con un mapa
plano de Israel y la región. Los datos están en `mapas/datos_lugares.json`
(48 lugares con nombre, región, latitud, longitud, pasaje y descripción) y en
`mapas/datos_viajes.json` (las seis etapas de la vida de Jesús y sus rutas).

- **Marcadores**: cada lugar aparece con su etiqueta. Al pasar el ratón se
  resalta y al hacer clic el panel lateral muestra su descripción, su pasaje y
  sus coordenadas.
- **Línea de tiempo**: el control deslizante recorre las etapas en orden
  (nacimiento, bautismo, ministerio en Galilea, camino a Jerusalén, pasión y
  resurrección). El panel indica la etapa, su pasaje y sus lugares, y los
  botones **Anterior** y **Siguiente** permiten avanzar paso a paso.
- **Rutas animadas**: el recorrido de cada etapa se dibuja como guía punteada y
  luego se anima segmento a segmento. **Reproducir** recorre todas las etapas
  automáticamente y **Pausar** detiene la secuencia.
- **Zoom y arrastre**: la rueda del ratón acerca y aleja alrededor del cursor;
  arrastrar mueve el mapa sin dejar bordes vacíos. **Restablecer vista** vuelve
  al encuadre completo.

El fondo se toma de `assets/mapa_base.png` cuando existe. Si falta, la vista
dibuja un mapa esquemático (costa, mar de Galilea, mar Muerto, Jordán, grilla y
rótulos) para seguir siendo utilizable. La lógica geográfica y la selección de
lugares viven en `mapas/geografia.py`, sin Tkinter, y la interfaz en
`ui/vista_mapa.py`. Consulta [PROYECTO.md](PROYECTO.md) para colocar un mapa de
dominio público y ajustar sus límites.

## Mascota animada

En la esquina inferior derecha de la ventana principal vive un libro antiguo
con cubierta dorada, lomo, páginas, ojos y boca. La mascota:

- **Flota** suavemente y **parpadea** en intervalos aleatorios.
- **Habla** con la boca animada mientras escribe las frases letra por letra en
  un globo de texto. La duración del movimiento depende de la longitud de la
  frase.
- Cambia de **estado de ánimo**: feliz, sorprendido, pensativo y orando. Cada
  estado modifica los ojos, las cejas y la boca.
- **Reacciona al clic** con un pequeño salto, otra expresión y una frase breve.
- Muestra el **versículo del día** al elegirlo en su menú contextual (clic
  derecho), junto con la opción de ocultarla.

Los saludos cambian según la hora: «Buenos días», «Buenas tardes» o «Buenas
noches». Las frases bíblicas son de la Reina-Valera 1909, de dominio público, y
están en `mascota/dialogos.py`. La animación usa `after` con un máximo de 30
cuadros por segundo, así que nunca bloquea la ventana.

La mascota se puede ocultar desde **Configuración → Mascota**; la preferencia
se guarda en `data/preferencias.json` y se aplica al instante. La lógica de
estados y tiempos vive en `mascota/personaje.py`.

## Escenas 3D

El botón **🎬 Ver escena 3D** de la barra lateral abre una ventana independiente
con escenas tridimensionales de pasajes bíblicos. La aplicación principal lanza
el proceso en segundo plano, así que Tkinter sigue respondiendo aunque la
ventana 3D tarde en abrirse.

- **El Edén** (Génesis 2:10-14): terreno ondulado, árboles, rocas y el río que
  nace en el centro y se divide en cuatro ramales etiquetados: Pisón, Gihón,
  Hidekel y Éufrates.
- **El arca de Noé** (Génesis 6–9): el arca de madera sobre un mar animado, con
  cielo cálido, nubes y colinas lejanas.

La cámara se controla con el ratón: arrastra con el botón izquierdo para girar,
usa la rueda para acercar o alejar y el botón derecho para desplazar el punto de
mira. Una ficha superior muestra el pasaje y la descripción, y un contador
discreto indica los fotogramas por segundo, las llamadas de dibujo y los
triángulos.

La ventana usa `pywebview` cuando está instalado. Si falta o falla, el lanzador
abre la misma página en el navegador predeterminado y deja constancia en
`data/logs/bibliapro.log`. Three.js está guardado localmente en
`escenas3d/web/vendor/three/` (versión fija r149, licencia MIT), de modo que las
escenas funcionan sin conexión. Todas las geometrías son básicas y las texturas
se generan en un canvas: no se descargan modelos ni imágenes externas.

Para añadir una escena:

1. Crea `escenas3d/web/js/escenas/mi_escena.js` y asigna su función a
   `window.ESCENAS_3D.mi_escena.crear`.
2. Añade una entrada con `nombre`, `pasaje`, `descripcion` y `archivo` en
   `escenas3d/web/js/escenas/registro.js`.
3. Ejecuta las pruebas y comprueba la escena con `node --check`.

## Búsqueda

Pulsa **Buscar** en la barra superior o escribe en la caja de búsqueda y pulsa
`Enter`. El panel ofrece tres modos:

- **Palabras**: FTS5 con frases entre comillas y operadores `AND`, `OR` y
  `NOT`. Ejemplos: `"en el principio"`, `Dios AND luz`, `Dios OR pastor`,
  `Dios NOT pastor`, `temer*`, `(fe OR paz) AND consuelo`.
- **Significado (IA)**: similitud coseno con embeddings multilingües. Devuelve
  los 20 versículos más parecidos con su puntuación, aunque no compartan
  palabras con la consulta. Por ejemplo, `consuelo cuando tengo miedo`
  encuentra **Salmos 23:4**.
- **Ambos**: combina y deduplica los resultados de los dos niveles.

El nivel de palabras también expande la consulta con los temas de
`data/sinonimos.json` y las glosas de `data/concordancia.json`. Las frases y
los operadores se respetan.

La primera búsqueda por significado descarga el modelo
`paraphrase-multilingual-MiniLM-L12-v2` y calcula los embeddings de todos los
versículos. La matriz se guarda en `data/embeddings.npy` y los metadatos en
`data/embeddings.meta.json`; las siguientes ejecuciones solo cargan la caché.
Si cambia el modelo o el texto bíblico, la caché se recalcula automáticamente.

Haz clic en cualquier resultado para abrir el capítulo en la ventana principal
y resaltar el versículo.

## Módulo nativo de búsqueda vectorial (Rust)

La búsqueda por significado usa por defecto el módulo opcional `biblia_rust`,
escrito en Rust con PyO3 y maturin. Si el módulo no está instalado, la
aplicación usa automáticamente la implementación NumPy de referencia y lo
registra en el log (`Motor de búsqueda vectorial: NumPy (referencia)`).

Para compilar e instalar el módulo dentro de un entorno virtual activo:

```bash
pip install maturin
cd rust_biblia
maturin develop --release
```

`maturin develop` requiere que haya un entorno virtual activo. Si usas el
Python del sistema (por ejemplo, en Windows), compila el wheel e instálalo:

```bash
cd rust_biblia
maturin build --release
pip install target/wheels/biblia_rust-*.whl
```

El wheel se genera para la versión de Python activa. Tras instalarlo, el log
muestra `Motor de búsqueda vectorial: Rust (biblia_rust)`. Ambos motores
devuelven los mismos índices y puntuaciones (diferencia menor que `1e-5`), y
los empates se resuelven por índice ascendente. Los tests de paridad de
`tests/test_rust.py` se omiten con un mensaje claro si el módulo no está
compilado.

## Pruebas

```bash
python -m pytest -q
```

Las pruebas cubren FTS con palabras y frases, operadores, expansión de
sinónimos, orden por similitud, reutilización de la caché, el caso semántico
`consuelo cuando tengo miedo` → `Salmos 23:4`, la paridad entre el motor Rust y
la referencia NumPy, y las herramientas de estudio: guardar y editar notas,
marcar y desmarcar, exportar a texto y Markdown, referencias cruzadas en ambos
sentidos, concordancia y comparación de traducciones. El asistente se prueba
con una sesión HTTP simulada: sin llamadas reales, cubre la caché, el JSON
inválido y los errores de red, clave y límite de uso. Los mapas se prueban con
la conversión de coordenadas a píxeles, los límites del lienzo, el zoom, el
arrastre y la selección de lugares y rutas por etapa. La mascota se prueba con
los cuatro estados, los intervalos de parpadeo, la duración del habla, los
saludos por hora, la selección de frases y la preferencia de visibilidad. Las
escenas 3D se prueban con casos reales y simulados del lanzador: ruta de
`index.html`, respaldo al navegador, ventana pywebview simulada, proceso
separado, archivos del registro y sintaxis de todos los scripts con
`node --check` cuando Node está instalado.

## Configuración

La clave del asistente se lee de la variable de entorno `ANTHROPIC_API_KEY`:

```powershell
$env:ANTHROPIC_API_KEY = "tu-clave"
```

## Estructura

Consulta la sección correspondiente en [PROYECTO.md](PROYECTO.md).

## Licencia

El texto bíblico Reina-Valera 1909 es de dominio público. El código de la
aplicación se distribuirá con su licencia correspondiente en una fase posterior.
