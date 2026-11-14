/**
 * Registro de escenas 3D de BibliaPro.
 *
 * Para añadir una escena basta con crear su archivo en js/escenas/ y agregar
 * una entrada aquí. El archivo debe asignar su función a
 * `window.ESCENAS_3D.<id>.crear`.
 */

(function (global) {
  "use strict";

  global.ESCENAS_3D = {
    eden: {
      nombre: "El Edén",
      pasaje: "Génesis 2:10-14",
      descripcion:
        "El jardín primigenio, el río que nace en el centro y se divide en cuatro ramales: Pisón, Gihón, Hidekel y Éufrates.",
      archivo: "js/escenas/eden.js",
    },
    arca: {
      nombre: "El arca de Noé",
      pasaje: "Génesis 6–9",
      descripcion:
        "El arca de madera sobre un mar en calma, bajo un cielo cálido y una luz suave.",
      archivo: "js/escenas/arca.js",
    },
  };
})(window);
