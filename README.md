# BibliaPro

Aplicación de escritorio de estudio bíblico basada en la Reina-Valera 1909
(dominio público). Combina lectura, búsqueda en tres niveles, notas y
marcadores, asistente con IA, mapas interactivos, una mascota animada y escenas
3D.

## Estado

Fases 0 a 11 completadas: estructura, base de datos con FTS5, importación de
textos, ventana principal de lectura, versículo diario, búsqueda en tres niveles
(palabras, sinónimos y significado), herramientas de estudio, asistente bíblico,
mapas interactivos, mascota animada, escenas 3D, módulo nativo opcional
`biblia_rust`, pruebas, documentación y empaquetado. El avance detallado está en
[PROYECTO.md](PROYECTO.md) y la arquitectura en
[docs/ARQUITECTURA.md](docs/ARQUITECTURA.md).

## Índice

- [Requisitos](#requisitos)
- [Instalación en Windows paso a paso](#instalación-en-windows-paso-a-paso)
- [Ejecución](#ejecución)
- [Importar la Biblia completa](#importar-la-biblia-completa)
- [Configurar el asistente con IA](#configurar-el-asistente-con-ia)
- [Activar el módulo Rust](#activar-el-módulo-rust)
- [Funciones principales](#funciones-principales)
- [Pruebas](#pruebas)
- [Empaquetado con PyInstaller](#empaquetado-con-pyinstaller)
- [Capturas de pantalla](#capturas-de-pantalla)
- [Solución de problemas](#solución-de-problemas)
- [Estructura](#estructura)
- [Licencia](#licencia)

## Requisitos

- Windows 10 u 11 (probado en Windows con Python 3.13).
- Python 3.11 o superior. Marca **Add Python to PATH** al instalar.
- Conexión a Internet solo para instalar dependencias y para el asistente con
  IA. La lectura, las búsquedas locales, los mapas, la mascota y las escenas 3D
  funcionan sin conexión.
- Opcional: Rust y maturin para compilar `biblia_rust`.
- Opcional: `pywebview` para abrir las escenas 3D en una ventana nativa. Si no
  está, se usa el navegador predeterminado.
- Opcional: `sentence-transformers` y `numpy` para la búsqueda por significado.
  La primera ejecución descarga el modelo multilingüe (unos 470 MB).

## Instalación en Windows paso a paso

Abre **PowerShell** en la carpeta del proyecto.

1. Comprueba Python:

   ```powershell
   python --version
   py --version
   ```

   Si `python` no se reconoce, instala Python desde
   [python.org](https://www.python.org/downloads/windows/) y activa la opción
   **Add python.exe to PATH**.

2. Crea y activa un entorno virtual:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   Si PowerShell bloquea el script de activación, ejecuta una vez:

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

   En **Símbolo del sistema** (cmd) la activación es:

   ```bat
   .venv\Scripts\activate.bat
   ```

3. Actualiza `pip` e instala las dependencias:

   ```powershell
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```

4. Comprueba que la aplicación arranca:

   ```powershell
   python main.py
   ```

   La primera ejecución crea `data/biblia.db`, registra los 66 libros e importa
   `data/biblia_ejemplo.txt` si la base está vacía. El log se escribe en
   `data/logs/bibliapro.log`.

### Dependencias opcionales

```powershell
# Escenas 3D en ventana nativa (si falta, se abre el navegador)
pip install pywebview

# Búsqueda por significado
pip install sentence-transformers

# Módulo Rust
pip install maturin
```

## Ejecución

```powershell
python main.py
```

Si usas el entorno virtual, actívalo antes:

```powershell
.\.venv\Scripts\Activate.ps1
python main.py
```

## Importar la Biblia completa

El importador acepta texto plano UTF-8 con **una línea por versículo** y cuatro
campos separados por el carácter `|`:

```text
Libro|Capitulo|Versiculo|Texto
```

Ejemplo (`data/mi_biblia.txt`):

```text
Génesis|1|1|En el principio creó Dios los cielos y la tierra.
Génesis|1|2|Y la tierra estaba desordenada y vacía, y las tinieblas estaban sobre la faz del abismo, y el Espíritu de Dios se movía sobre la faz de las aguas.
Génesis|1|3|Y dijo Dios: Sea la luz; y fue la luz.
Salmos|23|1|Jehová es mi pastor; nada me faltará.
Juan|3|16|Porque de tal manera amó Dios al mundo, que ha dado á su Hijo unigénito, para que todo aquel que en él cree, no se pierda, mas tenga vida eterna.
```

Reglas del formato:

- Codificación UTF-8, con o sin BOM.
- Una línea por versículo. Las líneas vacías y las que empiezan por `#` se
  ignoran.
- El nombre del libro debe coincidir con el canon de `data/importador.py`
  (nombre completo o abreviatura, sin distinguir mayúsculas ni tildes). Por
  ejemplo: `Génesis`, `Gn`, `1 Samuel`, `1 S`, `Apocalipsis`, `Ap`.
- `Capitulo` y `Versiculo` deben ser enteros positivos.
- El texto no puede estar vacío ni contener el separador `|`.
- La importación es **idempotente**: si un versículo ya existe, su texto se
  actualiza. Todo el archivo se confirma en una sola transacción.

Importa el archivo desde PowerShell:

```powershell
python -c "from data.importador import importar_archivo; r = importar_archivo(r'C:\ruta\mi_biblia.txt'); print(r)"
```

También puedes hacerlo desde Python:

```python
from data.importador import importar_archivo

resultado = importar_archivo(r"C:\ruta\mi_biblia.txt")
print(resultado.versiculos_leidos, resultado.versiculos_insertados)
```

Después de importar, reinicia la aplicación. La Biblia completa sustituye al
texto de ejemplo y la búsqueda FTS5 se actualiza automáticamente mediante los
disparadores de SQLite.

### Verificar los 31 102 versículos

La Reina-Valera 1909 completa tiene **31 102 versículos** (23 145 del Antiguo
Testamento y 7 957 del Nuevo). Para comprobar la base cargada:

```powershell
python main.py --verificar-biblia
```

El comando muestra el total esperado, el cargado y una tabla por libro con los
estados `completo`, `incompleto`, `falta` o `excedido`. Si algo no coincide,
enumera los libros pendientes y sale con código 1 para que pueda usarse en
automatizaciones. La misma comprobación está en `core/verificacion.py` y se
prueba en `tests/test_verificacion.py`.

En la base de este equipo hay **31 084 versículos**: faltan 18 en Números,
1 Samuel, 2 Samuel, 2 Crónicas, Job, Oseas, Jonás, Hechos y 2 Corintios. El
informe indica el detalle exacto por libro; no se inventan versículos faltantes.

## Configurar el asistente con IA

El asistente usa la API de Google Gemini con el modelo Flash estable
`gemini-3.8-flash`. La clave **nunca** se escribe en el código ni se sube al
repositorio: se guarda en un archivo `.env` local. Puedes obtener una clave en
[Google AI Studio](https://aistudio.google.com/apikey).

### Crear el archivo .env

En la raíz del proyecto hay una plantilla llamada `.env.example`. Cópiala a
`.env`:

```powershell
Copy-Item .env.example .env
```

Abre `.env` y escribe la clave después del signo igual:

```dotenv
GEMINI_API_KEY=tu-clave-de-gemini
GEMINI_MODEL=gemini-3.8-flash
GEMINI_TIMEOUT=30
```

`GEMINI_MODEL` y `GEMINI_TIMEOUT` son opcionales: si los dejas vacíos se usan
`gemini-3.8-flash` y `30` segundos. `config.py` carga el `.env` de la raíz al
iniciar, antes de leer la configuración del asistente. El archivo `.env` está en
`.gitignore`, así que nunca se sube al repositorio.

Si `.env` no existe, la aplicación sigue funcionando y lee `GEMINI_API_KEY`,
`GEMINI_MODEL` y `GEMINI_TIMEOUT` de las variables del entorno como respaldo.

Si la clave falta, el panel **🤖 Asistente bíblico** muestra un aviso claro y
desactiva sus controles. La aplicación sigue funcionando con normalidad. Los
errores de red, clave inválida, permisos, límite de uso y tiempo de espera se
muestran sin cerrar la aplicación. La clave se envía en el encabezado
`x-goog-api-key`, nunca en la URL y nunca aparece en los logs ni en los mensajes
de error.

## Activar el módulo Rust

`biblia_rust` acelera la similitud coseno de la búsqueda por significado. Es
opcional: si no está instalado, se usa NumPy y se registra en el log.

Con el entorno virtual activo:

```powershell
pip install maturin
cd rust_biblia
maturin develop --release
cd ..
```

Si usas el Python del sistema o `maturin develop` no encuentra el entorno,
compila el wheel e instálalo:

```powershell
cd rust_biblia
maturin build --release
pip install target\wheels\biblia_rust-*.whl
cd ..
```

Comprueba que se carga:

```powershell
python -c "import biblia_rust; print(biblia_rust.__version__); print(biblia_rust.top_k_similares([[1.0, 0.0]], [1.0, 0.0], 1))"
```

En el log aparece `Motor de búsqueda vectorial: Rust (biblia_rust)`. Si no está
compilado, aparece `Motor de búsqueda vectorial: NumPy (referencia)` y
`tests/test_rust.py` se omite con un mensaje claro.

## Funciones principales

### Lectura y versículo del día

Al iniciar, BibliaPro recupera la última lectura o abre Génesis 1. La tarjeta
del versículo diario muestra una lectura determinista para la fecha, su
referencia y la fecha en español. Desde la tarjeta se puede leer el pasaje en
contexto, guardarlo como marcador o copiarlo al portapapeles. La tarjeta se
puede desactivar en **Configuración**; la preferencia se guarda en
`data/preferencias.json`.

### Herramientas de estudio

Haz clic en cualquier versículo para abrir el panel lateral, o usa **📝 Notas y
estudio**. Tiene cinco pestañas:

- **Notas**: crear, editar, guardar y eliminar notas del versículo. El botón
  **Todas** abre la ventana de notas con búsqueda por texto o referencia y
  exportación a `.txt` o `.md`.
- **Marcas**: cuatro colores (dorado, azul, verde y rojo). Volver a marcar
  actualiza el color; **Quitar marcador** lo elimina.
- **Refs**: referencias cruzadas del versículo en ambos sentidos, desde
  `data/referencias_cruzadas.json` (188 relaciones).
- **Original**: consulta una palabra clave en `data/concordancia.json` (lema,
  transliteración y definición).
- **Trad.**: comparación de traducciones lado a lado. La estructura admite
  varias versiones; por ahora solo la Reina-Valera 1909 tiene texto.

Las notas y los marcadores se guardan en SQLite. La lógica está en
`core/estudio.py` y `core/traducciones.py`, separada de la interfaz.

### Búsqueda

Pulsa **Buscar** o escribe en la caja de búsqueda y pulsa `Enter`. El panel
ofrece tres modos:

- **Palabras**: FTS5 con frases entre comillas y operadores `AND`, `OR` y
  `NOT`. Ejemplos: `"en el principio"`, `Dios AND luz`, `Dios OR pastor`,
  `Dios NOT pastor`, `temer*`, `(fe OR paz) AND consuelo`.
- **Significado (IA)**: similitud coseno con embeddings multilingües. Devuelve
  los 20 versículos más parecidos con su puntuación. Por ejemplo, `consuelo
  cuando tengo miedo` encuentra **Salmos 23:4**.
- **Ambos**: combina y deduplica los resultados de los dos niveles.

La primera búsqueda por significado descarga el modelo
`paraphrase-multilingual-MiniLM-L12-v2` y calcula los embeddings de todos los
versículos. La matriz se guarda en `data/embeddings.npy` y los metadatos en
`data/embeddings.meta.json`; las siguientes ejecuciones solo cargan la caché.

### Asistente bíblico (Gemini)

El botón **🤖 Asistente bíblico** abre un chat sobre el versículo seleccionado:

- **Explicar pasaje**: contexto histórico, significado y aplicación, con un
  máximo de 300 palabras.
- **Temas relacionados**: temas y palabras clave en formato JSON validado.
- **Preguntas**: respuestas breves usando el pasaje como contexto.

Cada respuesta incluye un aviso que recuerda que es una ayuda de estudio y que
debe contrastarse con la Biblia y con comentarios confiables. Las llamadas se
ejecutan en un hilo secundario y la ventana nunca cierra la aplicación ante un
error. Las explicaciones se guardan en la tabla `cache_asistente` y se reutilizan
sin repetir la llamada a la API.

### Mapas bíblicos

El botón **🗺 Mapas bíblicos** abre un mapa plano de Israel y la región. Los
datos están en `mapas/datos_lugares.json` (48 lugares) y
`mapas/datos_viajes.json` (seis etapas de la vida de Jesús).

- **Marcadores**: al pasar el ratón se resalta un lugar; al hacer clic se abre su
  descripción, pasaje y coordenadas.
- **Línea de tiempo**: recorre las etapas en orden con **Anterior** y
  **Siguiente**.
- **Rutas animadas**: **Reproducir** recorre todas las etapas y **Pausar**
  detiene la secuencia.
- **Zoom y arrastre**: la rueda acerca y aleja alrededor del cursor; arrastrar
  mueve el mapa. **Restablecer vista** vuelve al encuadre completo.

El fondo se toma de `assets/mapa_base.png` cuando existe. Si falta, la vista
dibuja un mapa esquemático (costa, mar de Galilea, mar Muerto, Jordán, grilla y
rótulos) y muestra un aviso con **Ocultar** y **Reintentar**; la ventana sigue
abierta y usable.

Los datos y el fondo se cargan en un hilo secundario. Mientras tanto la interfaz
no se congela: el resultado vuelve por una cola y se aplica con `after()`.

El lienzo se actualiza de forma incremental, sin borrar ni recrear todo el mapa:

- El fondo esquemático se genera **una sola vez por tamaño de lienzo** y luego se
  reutiliza. El zoom y el arrastre lo escalan o lo mueven con `Canvas.scale` y
  `Canvas.move`, y solo se recolocan las etiquetas de la grilla que no siguen la
  transformación. La imagen de `assets/mapa_base.png` también se reutiliza
  mientras no cambien el tamaño ni el encuadre.
- Cambiar de etapa, hacer clic en un lugar o mover el deslizador actualiza únicamente
  la ruta, los marcadores afectados y el anillo de selección con `coords` e
  `itemconfigure`. Los 96 elementos de los 48 lugares se crean una vez y se
  reutilizan, igual que los botones de los lugares de cada etapa.
- El arrastre mueve el lienzo por evento y solo redibuja al soltar; el zoom y el
  cambio de tamaño agrupan las peticiones y esperan 50 ms como máximo antes de
  redibujar, para no saturar Tkinter.

Con una ventana de Tk real, el cambio de etapa pasó de 759 ms máximos (mediana
39,8 ms) a 28 ms máximos (mediana 7,9 ms). Un clic en un lugar tarda entre 3 y
5 ms. Las diez funciones críticas se miden con `time.perf_counter()`; si alguna
supera los 100 ms deja un `WARNING` en `data/logs/bibliapro.log`.

### Mascota animada

En la esquina inferior derecha vive un libro antiguo con cubierta dorada, lomo,
páginas, ojos y boca. Flota, parpadea, cambia de ánimo (feliz, sorprendido,
pensativo y orando), reacciona al clic y escribe frases bíblicas letra por letra
en un globo de texto. El menú contextual (clic derecho) permite pedir el
versículo del día, cambiar de frase u ocultarla. La visibilidad se controla en
**Configuración → Mascota** y se guarda en `data/preferencias.json`.

### Escenas 3D

El botón **🎬 Ver escena 3D** abre una ventana independiente con escenas
tridimensionales de pasajes bíblicos. La aplicación principal lanza el proceso
en segundo plano, así que Tkinter sigue respondiendo.

- **El Edén** (Génesis 2:10-14): terreno ondulado, árboles, rocas y el río que
  nace en el centro y se divide en cuatro ramales etiquetados: Pisón, Gihón,
  Hidekel y Éufrates.
- **El arca de Noé** (Génesis 6–9): el arca de madera sobre un mar animado, con
  cielo cálido, nubes y colinas lejanas.

La cámara se controla con el ratón: arrastra con el botón izquierdo para girar,
usa la rueda para acercar o alejar y el botón derecho para desplazar el punto de
mira. Una ficha superior muestra el pasaje y la descripción, y un contador
indica los fotogramas por segundo, las llamadas de dibujo y los triángulos.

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
3. Ejecuta `node --check` sobre el archivo y `python -m pytest -q`.

## Pruebas

```powershell
python -m pytest -q -ra
```

La suite cubre FTS con palabras y frases, operadores, expansión de sinónimos,
orden por similitud, reutilización de la caché, el caso semántico `consuelo
cuando tengo miedo` → `Salmos 23:4`, la paridad entre el motor Rust y la
referencia NumPy, las herramientas de estudio, el asistente con una sesión HTTP
simulada de Gemini, los mapas, la mascota, las escenas 3D, el versículo diario,
la verificación de los 31 102 versículos y los callbacks seguros.

Estado actual en este equipo: **163 pruebas aprobadas y 1 módulo omitido**
(`tests/test_rust.py`, 9 pruebas, porque `biblia_rust` no está compilado). Con
Rust disponible la suite completa suma **172 pruebas aprobadas**. Las pruebas de
`tests/test_vista_mapa.py` usan un lienzo falso para comprobar, sin abrir una
ventana, que el fondo se genera una sola vez y que cambiar de etapa no recrea los
marcadores.

### Revisar los botones

```powershell
python verificar_botones.py
```

El verificador recorre el código con `ast`, localiza cada `CTkButton`, comprueba
que su `command` apunte a un método o función existente y que no se haya pasado
una llamada ya ejecutada (por ejemplo `self._guardar()`). En la revisión actual:
**47 botones, 47 correctos, 0 avisos y 0 errores**.

### Errores controlados

Los callbacks de la interfaz se envuelven con `ui/errores.py`. Si uno falla, se
registra la traza completa en `data/logs/bibliapro.log` y se muestra un
`messagebox` claro; la ventana principal y el resto de paneles siguen abiertos.
`instalar_manejador_global` cubre además las excepciones no controladas de
Tkinter. Las pruebas de `tests/test_errores.py` comprueban que un callback que
falla no propaga la excepción.

## Empaquetado con PyInstaller

`build.py` genera un ejecutable con el código, `assets`, los datos semilla,
`mapas` y `escenas3d/web`:

```powershell
python build.py
```

El resultado queda en `dist\BibliaPro\`. Para un único archivo:

```powershell
python build.py --onefile
```

Opciones útiles:

```powershell
python build.py --incluir-base-datos   # incluye data/biblia.db actual
python build.py --con-ia               # incluye sentence-transformers, transformers y torch
python build.py --simular              # muestra el comando sin compilar
```

Por defecto se excluyen `data/biblia.db`, las preferencias, los embeddings y los
logs para no distribuir datos del usuario. También se excluyen
`sentence-transformers`, `transformers`, `torch`, `scipy`, `pandas`,
`scikit-learn`, `matplotlib` y `OpenCV`: el paquete queda mucho más ligero y la
búsqueda por significado muestra un error controlado. Usa `--con-ia` si quieres
incluir esas dependencias. El modo `--onedir` es el recomendado:
copia `dist\BibliaPro\` a una ubicación con permisos de escritura, como
`%LOCALAPPDATA%\BibliaPro`. `--onefile` genera un único `.exe`, pero cada inicio
se extrae en una carpeta temporal.

Si `pywebview` está instalado al compilar, se incluye; si no, las escenas 3D
usan el navegador. Si `biblia_rust` está instalado, se incluye como módulo
oculto. `--con-ia` aumenta mucho el tamaño del paquete porque arrastra PyTorch.

## Capturas de pantalla

El repositorio incluye dos capturas reales de las escenas 3D en
`docs/capturas/`:

| El Edén (Génesis 2:10-14) | El arca de Noé (Génesis 6–9) |
| --- | --- |
| ![El Edén](docs/capturas/eden.png) | ![El arca de Noé](docs/capturas/arca.png) |

Para añadir capturas de la ventana principal, del panel de estudio o de los
mapas:

1. Abre la aplicación con `python main.py` y usa las herramientas de captura de
   Windows (`Win + Shift + S`).
2. Guarda las imágenes en `docs/capturas/` con nombres descriptivos, por
   ejemplo `ventana-principal.png`, `estudio.png` y `mapa.png`.

Las capturas no son necesarias para ejecutar la aplicación: son material de
documentación.

## Solución de problemas

| Problema | Causa y solución |
| --- | --- |
| `python` no se reconoce | Instala Python con **Add python.exe to PATH** o usa `py`. |
| PowerShell no deja activar el entorno | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| El asistente está desactivado | Crea `.env` con `GEMINI_API_KEY` (o define la variable de entorno) y vuelve a abrir el panel. |
| Error de conexión o límite de uso | Revisa la red y la cuota de Gemini; la app sigue funcionando. |
| La Biblia no llega a 31 102 versículos | Ejecuta `python main.py --verificar-biblia` y revisa los libros incompletos. |
| El mapa usa el fondo esquemático | Añade `assets/mapa_base.png`; el aviso permite reintentar sin cerrar la app. |
| La búsqueda por significado tarda | La primera vez descarga el modelo (~470 MB) y calcula todos los embeddings. |
| No hay búsqueda semántica | Instala `sentence-transformers`; el resto de la app funciona sin él. |
| Las escenas 3D abren en el navegador | `pywebview` no está instalado o falló; el respaldo es intencional. |
| El módulo Rust no se usa | Compila `biblia_rust` con maturin; sin él se usa NumPy. |
| La app no arranca en un equipo sin FTS5 | Usa el Python oficial de python.org, que incluye SQLite con FTS5. |
| Quiero ver qué ocurrió | Revisa `data/logs/bibliapro.log`. |

## Estructura

```text
biblia_pro/
├── main.py                 # punto de entrada
├── config.py               # rutas, identidad, tema y constantes
├── build.py                # empaquetado con PyInstaller
├── requirements.txt
├── .env.example            # plantilla de configuración local (copiar a .env)
├── README.md
├── PROYECTO.md
├── docs/
│   ├── ARQUITECTURA.md
│   └── capturas/           # capturas opcionales
├── core/                   # datos, navegación, búsqueda y estudio
├── data/                   # SQLite, textos fuente y JSON
├── ui/                     # ventanas, paneles y componentes
├── ai/                     # asistente, embeddings y selector de motor
├── mapas/                  # geografía y datos de mapas
├── mascota/                # personaje animado 2D
├── escenas3d/              # lanzador y aplicación web Three.js
├── rust_biblia/            # crate de Rust (PyO3 + maturin)
├── assets/                 # recursos; mapa_base.png opcional
└── tests/
```

Consulta [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md) para el diagrama de capas
y la conexión entre Python, Rust y JavaScript.

## Licencia

El texto bíblico Reina-Valera 1909 es de dominio público. El código de la
aplicación se distribuirá con su licencia correspondiente en una fase posterior.
Three.js r149 se distribuye con licencia MIT; consulta
`escenas3d/web/vendor/three/LICENSE`.
