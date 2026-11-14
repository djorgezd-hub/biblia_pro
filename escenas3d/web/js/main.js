/**
 * Motor de las escenas 3D de BibliaPro.
 *
 * Carga la escena seleccionada desde js/escenas/, administra el renderizador,
 * el bucle de animación y la liberación de geometrías y texturas al cambiar de
 * escena. Three.js se carga localmente desde vendor/three/three.min.js.
 */

(function (global) {
  "use strict";

  var THREE = global.THREE;
  var ESCENAS = global.ESCENAS_3D || {};

  var visor = document.getElementById("visor");
  var lienzo = document.getElementById("lienzo");
  var selector = document.getElementById("selector-escena");
  var cargando = document.getElementById("cargando");
  var error = document.getElementById("error");
  var tituloEscena = document.getElementById("titulo-escena");
  var pasajeEscena = document.getElementById("pasaje-escena");
  var descripcionEscena = document.getElementById("descripcion-escena");
  var rendimiento = document.getElementById("rendimiento");

  var renderizador = null;
  var reloj = null;
  var actual = null;
  var idActual = null;
  var promesasCarga = {};
  var fotogramas = 0;
  var tiempoAcumulado = 0;

  var PROPIEDADES_TEXTURA = [
    "map",
    "normalMap",
    "bumpMap",
    "emissiveMap",
    "roughnessMap",
    "metalnessMap",
    "alphaMap",
    "aoMap",
    "displacementMap",
    "envMap",
    "lightMap",
    "specularMap",
  ];

  function mostrarCargando(visible) {
    if (cargando) {
      cargando.hidden = !visible;
    }
    if (visor) {
      visor.setAttribute("aria-busy", visible ? "true" : "false");
    }
  }

  function mostrarError(mensaje) {
    if (!error) {
      return;
    }
    error.textContent = mensaje;
    error.hidden = false;
  }

  function limpiarError() {
    if (error) {
      error.hidden = true;
      error.textContent = "";
    }
  }

  function actualizarFicha(definicion) {
    if (tituloEscena) {
      tituloEscena.textContent = definicion.nombre || "";
    }
    if (pasajeEscena) {
      pasajeEscena.textContent = definicion.pasaje || "";
    }
    if (descripcionEscena) {
      descripcionEscena.textContent = definicion.descripcion || "";
    }
  }

  function cargarScript(url) {
    if (promesasCarga[url]) {
      return promesasCarga[url];
    }

    var promesa = new Promise(function (resolver, rechazar) {
      var script = document.createElement("script");
      script.src = url;
      script.async = false;
      script.onload = function () {
        resolver();
      };
      script.onerror = function () {
        delete promesasCarga[url];
        rechazar(new Error("No se pudo cargar la escena: " + url));
      };
      document.head.appendChild(script);
    });

    promesasCarga[url] = promesa;
    return promesa;
  }

  function registrarMaterial(material, materiales, texturas) {
    if (!material) {
      return;
    }
    materiales.add(material);
    PROPIEDADES_TEXTURA.forEach(function (propiedad) {
      var textura = material[propiedad];
      if (textura && textura.isTexture) {
        texturas.add(textura);
      }
    });
  }

  function disponerEscena(escena) {
    if (!escena) {
      return;
    }

    var geometrias = new Set();
    var materiales = new Set();
    var texturas = new Set();

    escena.traverse(function (objeto) {
      if (objeto.geometry) {
        geometrias.add(objeto.geometry);
      }
      if (Array.isArray(objeto.material)) {
        objeto.material.forEach(function (material) {
          registrarMaterial(material, materiales, texturas);
        });
      } else if (objeto.material) {
        registrarMaterial(objeto.material, materiales, texturas);
      }
    });

    if (escena.background && escena.background.isTexture) {
      texturas.add(escena.background);
    }
    if (escena.environment && escena.environment.isTexture) {
      texturas.add(escena.environment);
    }

    geometrias.forEach(function (geometria) {
      geometria.dispose();
    });
    materiales.forEach(function (material) {
      material.dispose();
    });
    texturas.forEach(function (textura) {
      textura.dispose();
    });

    escena.clear();
  }

  function liberarActual() {
    if (!actual) {
      return;
    }
    try {
      if (actual.destruir) {
        actual.destruir();
      }
    } catch (excepcion) {
      console.warn("No se pudo cerrar la escena anterior", excepcion);
    }
    disponerEscena(actual.escena);
    actual = null;
    idActual = null;
  }

  function ajustarTamano() {
    if (!renderizador || !visor) {
      return;
    }
    var ancho = Math.max(1, visor.clientWidth);
    var alto = Math.max(1, visor.clientHeight);
    renderizador.setPixelRatio(Math.min(global.devicePixelRatio || 1, 2));
    renderizador.setSize(ancho, alto, false);
    if (actual && actual.camara) {
      actual.camara.aspect = ancho / alto;
      actual.camara.updateProjectionMatrix();
    }
  }

  function activar(id) {
    var definicion = ESCENAS[id];
    if (!definicion) {
      mostrarError("La escena «" + id + "» no está registrada.");
      return Promise.resolve();
    }
    if (id === idActual && actual) {
      return Promise.resolve();
    }

    limpiarError();
    mostrarCargando(true);
    if (selector) {
      selector.disabled = true;
    }

    return cargarScript(definicion.archivo)
      .then(function () {
        if (typeof definicion.crear !== "function") {
          throw new Error(
            "La escena «" + id + "» no expone una función crear()."
          );
        }

        var nuevo = definicion.crear({
          ancho: Math.max(1, visor.clientWidth),
          alto: Math.max(1, visor.clientHeight),
          domElement: renderizador.domElement,
        });

        if (!nuevo || !nuevo.escena || !nuevo.camara) {
          throw new Error("La escena «" + id + "» devolvió un resultado vacío.");
        }

        liberarActual();
        actual = nuevo;
        idActual = id;
        actual.camara.aspect =
          Math.max(1, visor.clientWidth) / Math.max(1, visor.clientHeight);
        actual.camara.updateProjectionMatrix();
        actualizarFicha(definicion);
        mostrarCargando(false);
      })
      .catch(function (excepcion) {
        console.error(excepcion);
        mostrarCargando(false);
        mostrarError(
          "No se pudo preparar la escena. Revisa la consola del navegador."
        );
      })
      .then(function () {
        if (selector) {
          selector.disabled = false;
        }
      });
  }

  function animar() {
    var delta = Math.min(reloj.getDelta(), 0.1);
    var tiempo = reloj.elapsedTime;

    if (actual) {
      if (actual.actualizar) {
        actual.actualizar(delta, tiempo);
      }
      renderizador.render(actual.escena, actual.camara);
    }

    fotogramas += 1;
    tiempoAcumulado += delta;
    if (tiempoAcumulado >= 0.5 && rendimiento) {
      var fps = fotogramas / tiempoAcumulado;
      var informacion = renderizador.info.render;
      rendimiento.textContent =
        fps.toFixed(0) +
        " fps · " +
        informacion.calls +
        " llamadas · " +
        Math.round(informacion.triangles / 1000) +
        "k triángulos";
      fotogramas = 0;
      tiempoAcumulado = 0;
    }
  }

  function poblarSelector() {
    if (!selector) {
      return;
    }
    selector.textContent = "";
    Object.keys(ESCENAS).forEach(function (id) {
      var definicion = ESCENAS[id];
      var opcion = document.createElement("option");
      opcion.value = id;
      opcion.textContent = definicion.nombre || id;
      selector.appendChild(opcion);
    });
  }

  function iniciar() {
    if (!THREE) {
      mostrarError(
        "No se pudo cargar Three.js desde vendor/three/three.min.js."
      );
      return;
    }
    if (!global.ControlesOrbita || !global.UtilidadesEscena) {
      mostrarError("Faltan los módulos locales de la escena.");
      return;
    }
    if (!Object.keys(ESCENAS).length) {
      mostrarError("No hay escenas registradas.");
      return;
    }

    renderizador = new THREE.WebGLRenderer({
      canvas: lienzo,
      antialias: true,
      alpha: false,
      powerPreference: "high-performance",
    });
    renderizador.outputEncoding = THREE.sRGBEncoding;
    renderizador.toneMapping = THREE.ACESFilmicToneMapping;
    renderizador.toneMappingExposure = 1.02;
    renderizador.shadowMap.enabled = true;
    renderizador.shadowMap.type = THREE.PCFSoftShadowMap;
    renderizador.setClearColor(0x0a192f, 1);

    reloj = new THREE.Clock();
    poblarSelector();
    ajustarTamano();

    var parametros = new URLSearchParams(global.location.search);
    var idInicial =
      parametros.get("escena") ||
      global.location.hash.replace(/^#/, "") ||
      Object.keys(ESCENAS)[0];
    if (!ESCENAS[idInicial]) {
      idInicial = Object.keys(ESCENAS)[0];
    }
    if (selector) {
      selector.value = idInicial;
    }

    if (selector) {
      selector.addEventListener("change", function (evento) {
        activar(evento.target.value);
      });
    }

    if (global.ResizeObserver) {
      var observador = new global.ResizeObserver(ajustarTamano);
      observador.observe(visor);
    } else {
      global.addEventListener("resize", ajustarTamano);
    }

    global.addEventListener("beforeunload", function () {
      liberarActual();
    });

    renderizador.setAnimationLoop(animar);
    activar(idInicial);
  }

  iniciar();
})(window);
