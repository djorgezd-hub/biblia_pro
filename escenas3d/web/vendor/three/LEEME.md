# Three.js

Distribución local de **Three.js r149** en formato UMD
(`three.min.js`, 608 KB), usada por las escenas 3D de BibliaPro para funcionar
sin conexión y desde `file://`.

- Versión: **r149** (`0.149.0`).
- Fuente: <https://unpkg.com/three@0.149.0/build/three.min.js>.
- Licencia: **MIT**; el texto completo está en `LICENSE`.

El build UMD evita el bloqueo CORS que sufren los módulos ES al abrir la página
directamente desde el disco, tanto en pywebview como en el navegador de
respaldo. Los controles orbitales son propios (`js/controles.js`) para no
depender de los *addons* de `examples/`.

Para actualizar la versión:

1. Descarga `build/three.min.js` y `LICENSE` de la versión elegida.
2. Sustituye ambos archivos y actualiza este documento.
3. Ejecuta `node --check` sobre los scripts de `js/` y la suite de pruebas.
