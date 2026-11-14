/**
 * Escena del arca de Noé (Génesis 6–9).
 *
 * El arca se construye con cajas, un casco extruido y un techo triangular.
 * El agua se anima en la CPU con una malla de baja resolución y las nubes
 * usan esferas escaladas. No hay modelos ni texturas externas.
 */

(function (global) {
  "use strict";

  var THREE = global.THREE;
  var utilidades = global.UtilidadesEscena;

  function crearMaterialMadera(color) {
    return new THREE.MeshStandardMaterial({
      color: color,
      roughness: 0.88,
      metalness: 0.02,
    });
  }

  function crearCasco() {
    var forma = new THREE.Shape();
    forma.moveTo(-6.8, 0);
    forma.lineTo(6.8, 0);
    forma.lineTo(6.0, 2.8);
    forma.lineTo(-6.0, 2.8);
    forma.closePath();

    var geometria = new THREE.ExtrudeGeometry(forma, {
      depth: 4.4,
      bevelEnabled: true,
      bevelSegments: 2,
      steps: 1,
      bevelSize: 0.22,
      bevelThickness: 0.22,
    });
    geometria.translate(0, 0, -2.2);
    return new THREE.Mesh(geometria, crearMaterialMadera(0x6b4828));
  }

  function crearArca() {
    var grupo = new THREE.Group();
    var madera = crearMaterialMadera(0x6b4828);
    var maderaOscura = crearMaterialMadera(0x4a301b);
    var maderaClara = crearMaterialMadera(0x8d6538);
    var ventana = new THREE.MeshStandardMaterial({
      color: 0xffdf9a,
      emissive: 0xffb347,
      emissiveIntensity: 0.85,
      roughness: 0.35,
      metalness: 0,
    });

    var casco = crearCasco();
    casco.position.y = 0.25;
    casco.castShadow = true;
    casco.receiveShadow = true;
    grupo.add(casco);

    var lineaAgua = new THREE.Mesh(
      new THREE.BoxGeometry(13.1, 0.32, 4.45),
      maderaOscura
    );
    lineaAgua.position.y = 0.72;
    lineaAgua.castShadow = true;
    grupo.add(lineaAgua);

    var cubierta = new THREE.Mesh(
      new THREE.BoxGeometry(12.1, 0.34, 4.15),
      maderaClara
    );
    cubierta.position.y = 3.02;
    cubierta.castShadow = true;
    cubierta.receiveShadow = true;
    grupo.add(cubierta);

    var cabina = new THREE.Mesh(
      new THREE.BoxGeometry(8.4, 3.1, 3.5),
      madera
    );
    cabina.position.y = 4.72;
    cabina.castShadow = true;
    cabina.receiveShadow = true;
    grupo.add(cabina);

    var techo = new THREE.Mesh(
      new THREE.CylinderGeometry(2.35, 2.35, 8.8, 3, 1),
      maderaOscura
    );
    techo.rotation.z = Math.PI / 2;
    techo.position.y = 7.42;
    techo.castShadow = true;
    techo.receiveShadow = true;
    grupo.add(techo);

    var viga = new THREE.Mesh(
      new THREE.BoxGeometry(9.1, 0.22, 0.22),
      maderaClara
    );
    viga.position.y = 9.68;
    viga.castShadow = true;
    grupo.add(viga);

    [-2.6, 0, 2.6].forEach(function (x) {
      [-1.76, 1.76].forEach(function (z) {
        var luz = new THREE.Mesh(
          new THREE.BoxGeometry(0.92, 0.82, 0.12),
          ventana
        );
        luz.position.set(x, 5.15, z);
        grupo.add(luz);
      });
    });

    var puerta = new THREE.Mesh(
      new THREE.BoxGeometry(1.35, 2.15, 0.16),
      maderaOscura
    );
    puerta.position.set(0, 4.3, 1.76);
    grupo.add(puerta);

    [-1, 1].forEach(function (lado) {
      [0.95, 1.55, 2.15].forEach(function (y) {
        var tablon = new THREE.Mesh(
          new THREE.BoxGeometry(12.7, 0.09, 0.09),
          maderaOscura
        );
        tablon.position.set(0, y, lado * 2.18);
        tablon.castShadow = true;
        grupo.add(tablon);
      });
    });

    [-1, 1].forEach(function (lado) {
      [-4.2, -2.1, 0, 2.1, 4.2].forEach(function (x) {
        var poste = new THREE.Mesh(
          new THREE.BoxGeometry(0.14, 0.8, 0.14),
          maderaClara
        );
        poste.position.set(x, 3.6, lado * 1.95);
        poste.castShadow = true;
        grupo.add(poste);
      });
      var baranda = new THREE.Mesh(
        new THREE.BoxGeometry(8.8, 0.1, 0.1),
        maderaClara
      );
      baranda.position.set(0, 3.95, lado * 1.95);
      baranda.castShadow = true;
      grupo.add(baranda);
    });

    grupo.position.y = 0.1;
    return grupo;
  }

  function crearAgua() {
    var textura = utilidades.crearTexturaAgua();
    textura.repeat.set(22, 22);
    var geometria = new THREE.PlaneGeometry(240, 240, 48, 48);
    geometria.rotateX(-Math.PI / 2);
    var material = new THREE.MeshStandardMaterial({
      map: textura,
      color: 0x9fd8ef,
      roughness: 0.32,
      metalness: 0.28,
      transparent: true,
      opacity: 0.96,
    });
    var malla = new THREE.Mesh(geometria, material);
    malla.receiveShadow = true;

    return {
      malla: malla,
      textura: textura,
      material: material,
      posiciones: geometria.attributes.position,
    };
  }

  function crearNubes() {
    var aleatorio = utilidades.aleatorioConSemilla(23);
    var material = new THREE.MeshStandardMaterial({
      color: 0xdce9ff,
      roughness: 1,
      metalness: 0,
      transparent: true,
      opacity: 0.32,
      depthWrite: false,
    });
    var esfera = new THREE.SphereGeometry(1, 8, 6);
    var grupo = new THREE.Group();

    for (var i = 0; i < 7; i += 1) {
      var nube = new THREE.Group();
      for (var j = 0; j < 4; j += 1) {
        var copo = new THREE.Mesh(esfera, material);
        copo.position.set(j * 2.2 - 3.2, aleatorio() * 0.6, aleatorio() * 1.4);
        var tamano = 1.4 + aleatorio() * 1.4;
        copo.scale.set(tamano * 1.5, tamano * 0.55, tamano);
        nube.add(copo);
      }
      nube.position.set(
        (aleatorio() * 2 - 1) * 95,
        19 + aleatorio() * 12,
        (aleatorio() * 2 - 1) * 85
      );
      nube.userData.velocidad = 0.6 + aleatorio() * 0.9;
      grupo.add(nube);
    }
    return grupo;
  }

  function crearColinas() {
    var aleatorio = utilidades.aleatorioConSemilla(61);
    var grupo = new THREE.Group();
    var material = new THREE.MeshStandardMaterial({
      color: 0x182b3d,
      roughness: 1,
      metalness: 0,
      flatShading: true,
    });

    for (var i = 0; i < 14; i += 1) {
      var angulo = (i / 14) * Math.PI * 2 + aleatorio() * 0.25;
      var radio = 82 + aleatorio() * 26;
      var alto = 5 + aleatorio() * 11;
      var colina = new THREE.Mesh(
        new THREE.ConeGeometry(7 + aleatorio() * 8, alto, 6),
        material
      );
      colina.position.set(
        Math.cos(angulo) * radio,
        alto / 2 - 3.2,
        Math.sin(angulo) * radio
      );
      colina.rotation.y = aleatorio() * Math.PI;
      grupo.add(colina);
    }
    return grupo;
  }

  function crear(contexto) {
    var escena = new THREE.Scene();
    escena.background = utilidades.crearFondoDegradado(
      "#071426",
      "#8a6135"
    );
    escena.fog = new THREE.Fog(0x1b3044, 55, 185);

    var camara = new THREE.PerspectiveCamera(
      46,
      contexto.ancho / Math.max(1, contexto.alto),
      0.1,
      420
    );
    camara.position.set(27, 18, 33);

    var controles = new global.ControlesOrbita(
      camara,
      contexto.domElement,
      {
        objetivo: new THREE.Vector3(0, 4.2, 0),
        minDistancia: 15,
        maxDistancia: 105,
        minPolar: 0.2,
        maxPolar: 1.46,
      }
    );

    var hemisferica = new THREE.HemisphereLight(0xbfd8ff, 0x172431, 0.78);
    escena.add(hemisferica);

    var ambiente = new THREE.AmbientLight(0x203a55, 0.35);
    escena.add(ambiente);

    var sol = new THREE.DirectionalLight(0xffe2b8, 1.55);
    sol.position.set(-34, 46, 26);
    sol.castShadow = true;
    sol.shadow.mapSize.set(1024, 1024);
    sol.shadow.camera.left = -30;
    sol.shadow.camera.right = 30;
    sol.shadow.camera.top = 30;
    sol.shadow.camera.bottom = -30;
    sol.shadow.camera.near = 1;
    sol.shadow.camera.far = 130;
    sol.shadow.bias = -0.0005;
    escena.add(sol);
    escena.add(sol.target);

    var agua = crearAgua();
    escena.add(agua.malla);
    escena.add(crearColinas());

    var arca = crearArca();
    escena.add(arca);

    var nubes = crearNubes();
    escena.add(nubes);

    var acumuladorOlas = 0;
    var intervaloOlas = 1 / 30;

    function alturaOla(x, z, tiempo) {
      return (
        0.36 * Math.sin(x * 0.17 + tiempo * 0.85) +
        0.22 * Math.sin(z * 0.23 - tiempo * 0.62) +
        0.13 * Math.sin((x + z) * 0.34 + tiempo * 1.25)
      );
    }

    function actualizarOlas(tiempo) {
      var posiciones = agua.posiciones;
      for (var i = 0; i < posiciones.count; i += 1) {
        var x = posiciones.getX(i);
        var z = posiciones.getZ(i);
        posiciones.setY(i, alturaOla(x, z, tiempo));
      }
      posiciones.needsUpdate = true;
      agua.malla.geometry.computeVertexNormals();
    }

    function actualizar(delta, tiempo) {
      acumuladorOlas += delta;
      if (acumuladorOlas >= intervaloOlas) {
        actualizarOlas(tiempo);
        acumuladorOlas = 0;
      }

      agua.textura.offset.x += delta * 0.012;
      agua.textura.offset.y += delta * 0.016;

      arca.position.y = 0.1 + Math.sin(tiempo * 0.8) * 0.16;
      arca.rotation.z = Math.sin(tiempo * 0.55) * 0.022;
      arca.rotation.x = Math.cos(tiempo * 0.45) * 0.014;

      nubes.children.forEach(function (nube) {
        nube.position.x += nube.userData.velocidad * delta;
        if (nube.position.x > 125) {
          nube.position.x = -125;
        }
      });

      controles.update();
    }

    function destruir() {
      controles.dispose();
    }

    return {
      escena: escena,
      camara: camara,
      actualizar: actualizar,
      destruir: destruir,
    };
  }

  var registro = global.ESCENAS_3D || (global.ESCENAS_3D = {});
  if (registro.arca) {
    registro.arca.crear = crear;
  }
  global.crearEscenaArca = crear;
})(window);
