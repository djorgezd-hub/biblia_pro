# BibliaPro

Aplicación de escritorio de estudio bíblico basada en la Reina-Valera 1909
(dominio público).

## Estado

Fases 0 a 2 completadas: estructura, base de datos con FTS5, importación de
textos y ventana principal de lectura. El avance detallado está en
[PROYECTO.md](PROYECTO.md).

## Requisitos

- Python 3.11 o superior
- Rust y maturin (solo para el módulo opcional `biblia_rust`)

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
