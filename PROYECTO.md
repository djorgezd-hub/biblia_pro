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

## Asistente bíblico con Gemini

`ai/asistente.py` implementa `AsistenteBiblico`, un cliente de
`https://generativelanguage.googleapis.com/v1beta/models/` basado en `requests`.
El modelo Flash estable vigente, `gemini-3.8-flash`, se define en `config.py`
como `GEMINI_MODELO` y se puede sobrescribir con `GEMINI_MODEL` en el archivo
`.env` o en el entorno. Cada petición usa `:generateContent`, envía la clave en
el encabezado `x-goog-api-key` (nunca en la URL) y lee el texto de
`candidates[0].content.parts[*].text`:

- **`explicar_pasaje(referencia, texto)`**: pide contexto histórico,
  significado y aplicación, limita la explicación a 300 palabras y añade el
  aviso de estudio.
- **`sugerir_temas(texto)`**: pide un objeto JSON con `temas` y `palabras`.
  `extraer_json` admite cercas de código y `validar_sugerencia` comprueba que
  ambas listas existan y no estén vacías; si el JSON no es válido se lanza
  `ErrorRespuestaInvalida`, que la interfaz muestra sin cerrar la app.
- **`responder_pregunta(pregunta, contexto)`**: responde usando el pasaje como
  contexto principal.

La clave se lee con `config.clave_gemini()` en el momento de crear el
asistente: primero del archivo `.env` de la raíz (cargado al importar
`config.py` con `python-dotenv`) y, si no existe, de la variable de entorno
`GEMINI_API_KEY`. Si falta, `disponible` es `False` y
`mensaje_disponibilidad` explica cómo configurarla. Los errores HTTP 401, 403,
429, 5xx, los tiempos de espera y la falta de conexión se traducen a mensajes
claros mediante `ErrorAsistente`. La clave nunca se registra en los logs ni en
los mensajes de error: `AsistenteBiblico._sin_clave` la sustituye por
`[clave oculta]` antes de mostrar cualquier detalle inesperado.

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

## Mapas bíblicos interactivos

La fase de mapas se separa en dos capas para poder probar la geografía sin
Tkinter:

| Archivo | Responsabilidad |
| --- | --- |
| `mapas/datos_lugares.json` | 48 lugares con `id`, `nombre`, `region`, `latitud`, `longitud`, `pasaje` y `descripcion`, más los límites del mapa. |
| `mapas/datos_viajes.json` | Seis etapas ordenadas con `id`, `nombre`, `orden`, `color`, `pasaje`, `descripcion`, `lugares` y `ruta`. |
| `mapas/geografia.py` | Carga y validación (`ErrorMapas`), modelos `Lugar`, `Etapa` y `DatosMapa`, proyección, zoom y selección por etapa. |
| `ui/vista_mapa.py` | `CTkToplevel` con el lienzo, el panel de detalle, la línea de tiempo, la animación y el fondo. |

### Proyección y coordenadas

El mapa es plano y usa una proyección equirectangular: la latitud se convierte
en la coordenada vertical y la longitud en la horizontal. Los límites por
defecto (`LIMITES_ISRAEL`) son:

- latitud: `30.8` a `33.7`
- longitud: `34.0` a `36.6`

`proyectar_coordenadas(latitud, longitud, ancho, alto, limites)` devuelve la
esquina noroeste en `(0, 0)` y la sureste en `(ancho, alto)`. Los límites se
leen del campo `limites` de `datos_lugares.json`; si falta, se usan los valores
anteriores. Todos los lugares deben caer dentro de ese rectángulo.

`TransformacionMapa` añade la escala (`1` a `10`), el desplazamiento y las
conversiones entre píxeles de pantalla y coordenadas base. El zoom conserva el
punto geográfico bajo el cursor y `limitar_desplazamiento` impide que el mapa
deje huecos vacíos al arrastrarlo.

### Interfaz

`ui/vista_mapa.py` dibuja todos los lugares con etiquetas y resalta los de la
etapa activa. El ratón resalta un marcador al pasar por encima y el clic abre su
ficha en el panel lateral. La línea de tiempo usa un `CTkSlider` con una parada
por etapa; **Anterior**, **Siguiente**, **Reproducir** y **Pausar** controlan la
secuencia. La ruta se dibuja como guía punteada y se anima segmento a segmento
con `after`; cada cambio de etapa reinicia la animación. La rueda del ratón hace
zoom y el arrastre mueve el mapa. **Restablecer vista** vuelve al encuadre
completo. Los cambios de etapa, la selección y el deslizador actualizan solo los
elementos afectados; el fondo, la ruta y los marcadores se crean una vez y se
reutilizan.

La ventana se abre desde el botón **🗺 Mapas bíblicos** de la barra lateral. Si
los datos no son válidos, `ErrorMapas` se captura en `ui/ventana_principal.py` y
se muestra un aviso sin cerrar la aplicación.

### Fondo del mapa

La vista usa `assets/mapa_base.png` como fondo cuando el archivo existe. Si no
existe, genera un mapa esquemático con la costa mediterránea, el mar de Galilea,
el mar Muerto, el cauce del Jordán, una grilla de referencia y los rótulos de
las regiones. En ese caso la esquina inferior izquierda lo indica.

Para usar un mapa propio:

1. Consigue una imagen de **dominio público** o con licencia compatible. Por
   ejemplo, los mapas históricos de Wikimedia Commons marcados como *public
   domain* o los del *Perry-Castañeda Library Map Collection* de la Universidad
   de Texas, que indica la licencia de cada mapa.
2. Guarda la imagen como `assets/mapa_base.png`. La vista la redimensiona, así
   que conviene usar una resolución de al menos 1200 × 1400 píxeles.
3. Ajusta el encuadre a los límites de `datos_lugares.json`: la imagen debe
   cubrir Israel y la región entre las latitudes `30.8`–`33.7` y las longitudes
   `34.0`–`36.6`, con el norte arriba. Si tu mapa cubre otro rectángulo,
   actualiza el campo `limites` del JSON para que los marcadores coincidan.
4. Anota la fuente y la licencia en el pie del mapa o en la documentación del
   proyecto. La aplicación no incluye una imagen con derechos: el fondo
   generado evita depender de un archivo externo.

## Mascota animada

La mascota es un libro antiguo dibujado únicamente con formas de Tkinter. Se
divide en dos módulos sin dependencia de la ventana principal:

| Archivo | Responsabilidad |
| --- | --- |
| `mascota/dialogos.py` | Frases bíblicas de la RV1909, reacciones, saludos por hora y selección aleatoria. |
| `mascota/personaje.py` | `Mascota` (Canvas), estados, parpadeo, habla, flotación, globo y menú contextual. |

### Estados y animación

`ESTADOS` define cuatro ánimos: `feliz`, `sorprendido`, `pensativo` y `orando`.
`normalizar_estado` valida el nombre y `Mascota.establecer_estado` cambia ojos,
cejas y boca. El clic izquierdo avanza al siguiente estado, da un pequeño salto
y muestra una frase de reacción.

La animación se ejecuta en un solo bucle con `after`. `INTERVALO_FOTOGRAMA_MS`
es de 34 ms y `FPS_MAXIMO` de 30, de modo que el límite se respeta incluso si
Tk tarda en dibujar. El bucle actualiza:

- **flotación**: una onda sinusoidal de 4 px de amplitud y 3,2 s de periodo;
- **parpadeo**: `CicloParpadeo` cierra los ojos 0,16 s cada 2,5–6,5 s;
- **habla**: `duracion_habla` calcula el tiempo de boca entre 1,2 y 8 s según
  la cantidad de letras;
- **escritura**: el globo avanza una letra cada 38 ms y se cierra solo.

`CicloParpadeo`, `programar_parpadeo` y `duracion_habla` son puros y se prueban
sin abrir una ventana. El estado `orando` mantiene los ojos cerrados y no
consume parpadeos.

### Frases y globo

`dialogos.py` contiene 16 frases con su referencia, entre ellas
**Salmos 119:105**, **Juan 3:16** y **Filipenses 4:13**. Los textos son de la
Reina-Valera 1909, de dominio público. `saludo_para_hora` devuelve «Buenos
días» de 5 a 11, «Buenas tardes» de 12 a 19 y «Buenas noches» en el resto.

El globo se dibuja con un rectángulo y una cola sobre el lienzo. El texto se
escribe letra por letra y la referencia aparece en cursiva dorada. El menú
contextual (clic derecho) permite pedir el **versículo del día**, cambiar de
frase u ocultar la mascota. El versículo se obtiene del
`ServicioVersiculoDiario` de la ventana principal; si no está disponible, se
usa una frase del repertorio.

### Integración y preferencia

`ui/ventana_principal.py` crea la mascota en la esquina inferior derecha con
`place`, la saluda a los 900 ms y detiene su animación al cerrar la aplicación.
La preferencia `mostrar_mascota` (por defecto `True`) se guarda en
`data/preferencias.json`. La ventana de configuración incluye un interruptor
que aplica el cambio de inmediato; el menú contextual también puede ocultarla y
sincroniza el interruptor si la configuración está abierta.

## Escenas 3D

Las escenas 3D se abren desde el botón **🎬 Ver escena 3D** de la barra lateral.
La aplicación principal no carga Three.js ni abre la ventana: inicia
`escenas3d/lanzador.py` con `subprocess.Popen`, de modo que Tkinter nunca se
bloquea. El lanzador intenta pywebview y, si la dependencia falta o la ventana
falla, abre la misma página en el navegador predeterminado y lo registra en
`data/logs/bibliapro.log`.

| Archivo | Responsabilidad |
| --- | --- |
| `escenas3d/lanzador.py` | Localiza `index.html`, abre pywebview, aplica el respaldo al navegador y lanza el proceso independiente. |
| `escenas3d/web/index.html` | Cabecera, selector de escenas, canvas, ficha del pasaje y estados de carga y error. |
| `escenas3d/web/js/main.js` | Renderizador, carga dinámica de la escena, bucle de animación, resize y liberación de recursos. |
| `escenas3d/web/js/controles.js` | Controles orbitales propios: arrastre, rueda y desplazamiento con el botón derecho. |
| `escenas3d/web/js/utilidades.js` | Texturas de cielo y agua, etiquetas y generador aleatorio con semilla. |
| `escenas3d/web/js/escenas/registro.js` | Registro de escenas con nombre, pasaje, descripción y archivo. |
| `escenas3d/web/js/escenas/eden.js` | Edén: terreno deformado, árboles instanciados, rocas y cuatro ramales de río. |
| `escenas3d/web/js/escenas/arca.js` | Arca: casco extruido, cubierta, ventanas, agua animada, nubes y colinas. |
| `escenas3d/web/css/estilo.css` | Estilo sobrio en azul marino y dorado. |
| `escenas3d/web/vendor/three/` | Three.js r149 UMD y licencia MIT, para uso sin conexión. |

### Lanzador y respaldo

`ruta_index()` comprueba que la página exista y `construir_url()` genera una URL
`file://` con la escena opcional en `?escena=`. `lanzar()` usa
`modulo.create_window(...)` y `modulo.start()` de pywebview. Cualquier excepción
—falta de dependencia, backend nativo o error al crear la ventana— se registra y
se resuelve con `webbrowser.open`. El proceso se inicia con el directorio raíz
como `cwd`, sin consola en Windows (`CREATE_NO_WINDOW`) y con la salida estándar
redirigida; los mensajes quedan en el archivo de log.

### Three.js local

La versión está fijada en **r149** y se carga como build UMD
(`vendor/three/three.min.js`) para que funcione desde `file://` sin el bloqueo
CORS de los módulos ES. La licencia MIT está en `vendor/three/LICENSE` y la
procedencia en `vendor/three/LEEME.md`. Los controles orbitales son propios y no
dependen de los *addons* de `examples/`.

### Escenas y geometrías

Todas las escenas usan geometrías básicas de Three.js y texturas generadas en
un canvas; no hay modelos, imágenes ni peticiones de red.

- **El Edén** (`Génesis 2:10-14`): un `PlaneGeometry` de 64 × 64 segmentos se
  deforma con una función de altura que mantiene un valle junto a los ríos. Los
  48 árboles y las rocas se dibujan con `InstancedMesh`. Los ramales —Pisón,
  Gihón, Hidekel y Éufrates— son `TubeGeometry` construidos sobre curvas
  `CatmullRomCurve3`, con etiquetas `Sprite` y una fuente circular en el centro.
- **El arca de Noé** (`Génesis 6–9`): el casco se extruye a partir de una forma
  trapezoidal y el techo usa un cilindro de tres lados. El agua es una malla de
  48 × 48 segmentos cuyos vértices se animan a 30 Hz; las nubes son esferas
  escaladas y las colinas, conos lejanos.

La escena del Edén ronda las **15 llamadas de dibujo y 21 000 triángulos**; la
del arca, **49 llamadas y 6 000 triángulos**. Ambas mantienen 60 fps en un equipo
de escritorio, pero la actualización del agua en la CPU y el recálculo de
normales son el principal coste del arca. En equipos modestos o con pantallas
HiDPI conviene reducir la resolución del agua o el `pixelRatio` máximo.

### Añadir una escena

1. Crea `escenas3d/web/js/escenas/mi_escena.js`. El archivo debe registrar su
   función como `window.ESCENAS_3D.mi_escena.crear = crear`.
2. Añade una entrada en `registro.js` con `nombre`, `pasaje`, `descripcion` y
   `archivo: "js/escenas/mi_escena.js"`.
3. La escena recibe `{ancho, alto, domElement}` y devuelve `{escena, camara,
   actualizar, destruir}`. `main.js` se encarga del renderizador, el bucle, el
   tamaño y la liberación de geometrías, materiales y texturas al cambiar.
4. Comprueba la sintaxis con `node --check` y ejecuta `python -m pytest -q`.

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

## Fase 11: calidad final

La fase de cierre consolida las pruebas, la documentación y el empaquetado.

### Pruebas

```powershell
python -m pytest -q -ra
```

Resultado en este equipo: **163 pruebas aprobadas y 1 módulo omitido**
(`tests/test_rust.py`, 9 pruebas, porque `biblia_rust` no está compilado). Con
Rust disponible la suite completa suma **172 pruebas aprobadas**.

### Revisión estática

- `pyflakes` no reporta imports sin usar ni nombres indefinidos.
- `vulture` (confianza 80 %) no reporta código muerto.
- No quedan `TODO`, `FIXME`, `XXX` ni `HACK` en el código.
- Los bloques `try/except` de limpieza de Tkinter están comentados para dejar
  claro que la ventana o el widget pudo destruirse antes de la operación.
- Se eliminaron `Tarjeta`, `Mascota.hablar`, `expandir_consulta`,
  `Expansion.fue_expandida`, `ExpansorSinonimos.temas_de` y constantes sin uso.
- Se corrigieron el import de `ErrorMapas` en `ui/vista_mapa.py`, el import sin
  usar de `BotonDorado` y los argumentos no usados de `Database.__exit__`.

### Documentación y empaquetado

- `README.md` explica la instalación en Windows, la activación de Rust, la clave
  de Gemini, la importación de la Biblia completa y el empaquetado.
- `docs/ARQUITECTURA.md` contiene el diagrama de capas y la conexión entre
  Python, Rust y JavaScript.
- `build.py` empaqueta con PyInstaller e incluye `assets`, `data`, `mapas` y
  `escenas3d/web`. Por defecto excluye la base de datos del usuario, las
  preferencias, los embeddings y los logs.

### Líneas por lenguaje

| Lenguaje | Líneas | Archivos |
| --- | ---: | ---: |
| Python (aplicación) | 12 469 | 39 |
| Python (pruebas) | 2 406 | 13 |
| Rust | 113 | 1 |
| JavaScript (sin Three.js) | 1 503 | 6 |
| JSON de datos | 7 173 | 6 |

Three.js r149 minificado se guarda aparte en
`escenas3d/web/vendor/three/three.min.js` y no se cuenta como código propio.

### Pendientes

- **Plan de lectura** (fase 5 del roadmap): sigue pendiente.
- **Segunda traducción**: la comparación lado a lado está preparada, pero solo
  la RV1909 tiene texto.
- **Biblia completa**: la base actual tiene 31 084 versículos de la RV1909;
  faltan 18 en Números, 1 Samuel, 2 Samuel, 2 Crónicas, Job, Oseas, Jonás,
  Hechos y 2 Corintios. `python main.py --verificar-biblia` muestra el detalle
  por libro y sale con código 1 mientras no coincida con 31 102.
- **Capturas**: `docs/capturas/` incluye capturas reales de El Edén y del arca;
  las de la ventana principal, el estudio y los mapas se pueden añadir con las
  instrucciones del README.
- **Rust y pywebview**: son opcionales. La aplicación degrada a NumPy y al
  navegador, respectivamente.

## Revisión funcional y migración a Gemini

Después de la Fase 11 se revisó la aplicación completa y se corrigieron los
puntos siguientes.

### Mapas fluidos

`ui/vista_mapa.py` ya no bloquea la ventana al abrirse. Si no recibe datos
inyectados, carga los lugares, las etapas y el fondo en un hilo secundario y
entrega el resultado por `queue.Queue`; la interfaz solo se actualiza con
`after()`.

El redibujado es incremental y no recrea el lienzo:

- El fondo esquemático se genera una sola vez por tamaño de lienzo. El zoom y el
  arrastre lo reutilizan con `Canvas.scale` y `Canvas.move`; solo se recolocan las
  12 etiquetas de la grilla que no siguen la transformación. La imagen de
  `assets/mapa_base.png`, cuando existe, también se reutiliza mientras no cambien
  el tamaño ni el encuadre.
- La ruta se guarda en dos líneas persistentes y se actualiza con `coords` e
  `itemconfigure`; los 96 elementos de los 48 marcadores se crean una vez.
- Cambiar de etapa, seleccionar un lugar o mover el deslizador solo actualiza los
  elementos afectados, sin llamar a un redibujo completo.
- Los botones de los lugares de la etapa se crean una vez y se reutilizan; el
  panel de detalle solo vuelve a configurar las etiquetas cuyo texto cambia.
- El primer cambio de texto con emoji y ajuste de línea se hace durante la
  construcción, antes de mostrar la ventana, para que no bloquee una acción.
- El arrastre usa `Canvas.move("movible", ...)` por evento y redibuja al soltar;
  el zoom y el cambio de tamaño agrupan las peticiones con un retardo máximo de
  50 ms.

Con una ventana de Tk real, el cambio de etapa pasó de 759 ms máximos (mediana
39,8 ms) a 28 ms máximos (mediana 7,9 ms); `_reconstruir_lugares_etapa` bajó de
73,6 ms a 17,5 ms, y el primer `_actualizar_detalle`, que llegaba a 698 ms por la
medición de fuentes del emoji, ahora tarda 2,2 ms como máximo. Un clic en un
lugar tarda entre 3 y 5 ms. `tests/test_vista_mapa.py` comprueba con un lienzo
falso que el fondo se genera una sola vez, que cambiar de etapa no recrea los
marcadores y que cerrar la vista cancela todos los `after()` pendientes.

Las diez funciones críticas se miden con `time.perf_counter()`; el registro
normal va a `DEBUG` y cualquier llamada de más de 100 ms se escribe como
`WARNING` en `data/logs/bibliapro.log`.

Si falta `assets/mapa_base.png`, se dibuja el mapa esquemático y se muestra un
aviso con **Ocultar** y **Reintentar** sin cerrar la ventana.

### Botones y errores

`verificar_botones.py` analiza el árbol sintáctico y comprueba que cada
`CTkButton` tenga un `command` existente y sin paréntesis. Resultado: **47
botones, 47 correctos, 0 avisos y 0 errores**. Los callbacks se envuelven con
`ui/errores.py` (`envolver_callback`, `mostrar_error_callback`), que registra la
traza con `logging` y muestra un `messagebox` claro; `instalar_manejador_global`
cubre las excepciones no controladas de Tkinter. Un fallo de botón nunca cierra
la aplicación.

### Verificación de la Biblia

`core/verificacion.py` define los conteos canónicos de la RV1909 (31 102 en
total) y compara la base por libro. `python main.py --verificar-biblia` imprime
el informe y sale con código 1 si no coincide. En este equipo la base tiene
**31 084 versículos**; faltan 18 en Números, 1 Samuel, 2 Samuel, 2 Crónicas,
Job, Oseas, Jonás, Hechos y 2 Corintios. No se añadieron versículos inventados:
el informe enumera los libros pendientes.

### Asistente con Gemini

`ai/asistente.py` migró de Anthropic a Google Gemini. La clave se lee del
archivo `.env` de la raíz (cargado con `python-dotenv` desde `config.py`) o de
la variable de entorno `GEMINI_API_KEY` como respaldo, usa el modelo estable
`gemini-3.8-flash` definido en `config.py` como `GEMINI_MODELO`, llama a
`https://generativelanguage.googleapis.com/v1beta/models/<modelo>:generateContent`,
envía la clave en el encabezado `x-goog-api-key` y lee el texto de
`candidates[0].content.parts[*].text`. Se conservan `explicar_pasaje`,
`sugerir_temas`, `responder_pregunta`, el aviso de estudio, la caché SQLite y el
manejo de errores. Las pruebas usan una sesión HTTP falsa, sin llamadas reales.

### Estado de las comprobaciones

- `pytest`: **163 pruebas aprobadas y 1 módulo omitido** (`test_rust.py`);
  **172 aprobadas** con `biblia_rust` compilado.
- `verificar_botones.py`: 47 de 47 botones correctos.
- `pyflakes`, `vulture --min-confidence 80` y `node --check`: sin hallazgos.
- `--verificar-biblia`: 31 084 de 31 102; 9 libros incompletos.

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
├── build.py       # empaquetado con PyInstaller
├── requirements.txt
├── .env.example   # plantilla de configuración local (copiar a .env)
├── PROYECTO.md
├── README.md
├── core/          # lógica: base de datos, navegación, versículo diario y estudio
├── data/          # SQLite, textos fuente, JSON de sinónimos, concordancia, referencias y versículos diarios
├── ui/            # ventanas, paneles y componentes
├── ai/            # embeddings y asistente con la API de Gemini
├── mapas/         # datos JSON, geografía y vista de mapas interactivos
├── mascota/       # personaje animado 2D
├── escenas3d/     # launcher pywebview y archivos web
│   └── web/       # index.html, JS, CSS, vendor/three
├── rust_biblia/   # crate de Rust (PyO3 + maturin)
├── assets/        # recursos; mapa_base.png opcional para el fondo del mapa
├── tests/
└── docs/
    ├── ARQUITECTURA.md
    └── capturas/  # capturas opcionales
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
| 6 | Asistente con IA (Gemini) y embeddings locales | [x] |
| 7 | Mapas bíblicos interactivos | [x] |
| 8 | Mascota animada 2D | [x] |
| 9 | Escenas 3D con Three.js y pywebview | [x] |
| 10 | Módulo Rust `biblia_rust` para búsqueda vectorial (opcional) | [x] |
| 11 | Pruebas, empaquetado y documentación final | [x] |

> Nota: el módulo Rust se desarrolló como «Fase 5» del plan de trabajo
> solicitado; en este roadmap corresponde a la fase 10. La búsqueda semántica
> local de la fase 6 ya está operativa y usa el motor Rust cuando está
> compilado, con NumPy como respaldo.
>
> Las herramientas de estudio se desarrollaron como «Fase 6» del plan
> solicitado y complementan este roadmap: notas, marcadores, referencias
> cruzadas, concordancia y comparación de traducciones ya están operativas.
>
> El asistente con la API de Gemini se desarrolló como «Fase 7» del plan
> solicitado; en este roadmap corresponde a la fase 6. Incluye caché en SQLite,
> manejo de errores sin cerrar la aplicación y pruebas con la API simulada.
>
> Los mapas interactivos se desarrollaron como «Fase 8» del plan solicitado; en
> este roadmap corresponden a la fase 7. Incluyen 48 lugares, seis etapas de la
> vida de Jesús, rutas animadas, línea de tiempo, zoom y arrastre, con un fondo
> generado cuando falta `assets/mapa_base.png`.
>
> La mascota animada se desarrolló como «Fase 9» del plan solicitado; en este
> roadmap corresponde a la fase 8. Es un libro con ojos y boca que flota,
> parpadea, cambia de ánimo y escribe frases bíblicas letra por letra con un
> bucle `after` limitado a 30 cuadros por segundo. Su visibilidad se controla
> desde la configuración y se guarda en `data/preferencias.json`.
>
> Las escenas 3D se desarrollaron como «Fase 10» del plan solicitado; en este
> roadmap corresponden a la fase 9. Usan Three.js r149 local, pywebview con
> respaldo al navegador y geometrías básicas para el Edén y el arca de Noé. El
> lanzador se ejecuta en un proceso separado para no bloquear Tkinter.
