/**
 * Escena del Edén (Génesis 2:10-14).
 *
 * El terreno se genera con una malla de plano deformada, los árboles usan
 * InstancedMesh y el río nace en el centro y se divide en cuatro ramales.
 * No se carga ningún modelo ni textura externa.
 */

(function (global) {
  "use strict";

  var THREE = global.THREE;
  var utilidades = global.UtilidadesEscena;

  var RAMALES = [
    {
      nombre: "Pisón",
      puntos: [
        [0, 0],
        [-8, 4],
        [-20, 10],
        [-34, 6],
        [-48, 14],
        [-58, 8],
      ],
    },
    {
      nombre: "Gihón",
      puntos: [
        [0, 0],
        [-6, -6],
        [-16, -18],
        [-30, -20],
        [-42, -30],
        [-54, -34],
      ],
    },
    {
      nombre: "Hidekel",
      puntos: [
        [0, 0],
        [7, -5],
        [18, -14],
        [28, -12],
        [40, -22],
        [56, -18],
      ],
    },
    {
      nombre: "Éufrates",
      puntos: [
        [0, 0],
        [6, 7],
        [18, 12],
        [30, 8],
        [44, 16],
        [58, 10],
      ],
    },
  ];

  var curvas2D = RAMALES.map(function (ramal) {
    return new THREE.CatmullRomCurve3(
      ramal.puntos.map(function (punto) {
        return new THREE.Vector3(punto[0], 0, punto[1]);
      })
    );
  });

  var muestrasRios = curvas2D.map(function (curva) {
    return curva.getPoints(36);
  });

  function distanciaARios(x, z) {
    var minima = Infinity;
    for (var r = 0; r < muestrasRios.length; r += 1) {
      var muestras = muestrasRios[r];
      for (var i = 0; i < muestras.length; i += 1) {
        var dx = x - muestras[i].x;
        var dz = z - muestras[i].z;
        var distancia = dx * dx + dz * dz;
        if (distancia < minima) {
          minima = distancia;
        }
      }
    }
    return Math.sqrt(minima);
  }

  function suavizar(borde0, borde1, valor) {
    var t = Math.min(1, Math.max(0, (valor - borde0) / (borde1 - borde0)));
    return t * t * (3 - 2 * t);
  }

  function alturaTerreno(x, z) {
    var radio = Math.sqrt(x * x + z * z);
    var ondulacion =
      2.6 * Math.sin(x * 0.075) * Math.cos(z * 0.065) +
      0.9 * Math.sin((x + z) * 0.14) +
      0.5 * Math.cos((x - z) * 0.18);
    var centro = suavizar(6, 22, radio);
    var valle = suavizar(2.6, 8, distanciaARios(x, z));
    return ondulacion * centro * valle;
  }

  function crearTerreno() {
    var geometria = new THREE.PlaneGeometry(132, 132, 64, 64);
    geometria.rotateX(-Math.PI / 2);
    var posiciones = geometria.attributes.position;
    var colores = [];
    var color = new THREE.Color();
    var aleatorio = utilidades.aleatorioConSemilla(7);

    for (var i = 0; i < posiciones.count; i += 1) {
      var x = posiciones.getX(i);
      var z = posiciones.getZ(i);
      var y = alturaTerreno(x, z);
      posiciones.setY(i, y);

      var alturaNormalizada = Math.min(1, Math.max(0, (y + 1.5) / 5));
      color.setHSL(
        0.26 + 0.025 * Math.sin(x * 0.08),
        0.32,
        0.22 + alturaNormalizada * 0.12 + aleatorio() * 0.025
      );
      colores.push(color.r, color.g, color.b);
    }

    geometria.setAttribute(
      "color",
      new THREE.Float32BufferAttribute(colores, 3)
    );
    geometria.computeVertexNormals();

    var material = new THREE.MeshStandardMaterial({
      vertexColors: true,
      roughness: 0.98,
      metalness: 0,
    });
    var malla = new THREE.Mesh(geometria, material);
    malla.receiveShadow = true;
    return malla;
  }

  function crearArboles() {
    var aleatorio = utilidades.aleatorioConSemilla(42);
    var posiciones = [];
    var intentos = 0;

    while (posiciones.length < 48 && intentos < 900) {
      intentos += 1;
      var x = (aleatorio() * 2 - 1) * 54;
      var z = (aleatorio() * 2 - 1) * 54;
      var radio = Math.sqrt(x * x + z * z);
      if (radio < 12 || radio > 56) {
        continue;
      }
      if (distanciaARios(x, z) < 5.5) {
        continue;
      }
      posiciones.push({
        x: x,
        z: z,
        escala: 0.75 + aleatorio() * 0.8,
        giro: aleatorio() * Math.PI * 2,
      });
    }

    var troncos = new THREE.InstancedMesh(
      new THREE.CylinderGeometry(0.32, 0.52, 3.2, 6),
      new THREE.MeshStandardMaterial({
        color: 0x5a3e25,
        roughness: 1,
        metalness: 0,
      }),
      posiciones.length
    );
    var copas = new THREE.InstancedMesh(
      new THREE.IcosahedronGeometry(2.15, 1),
      new THREE.MeshStandardMaterial({
        color: 0xffffff,
        roughness: 0.9,
        metalness: 0,
      }),
      posiciones.length
    );

    var matriz = new THREE.Matrix4();
    var cuaternion = new THREE.Quaternion();
    var vector = new THREE.Vector3();
    var escala = new THREE.Vector3();
    var color = new THREE.Color();

    posiciones.forEach(function (posicion, indice) {
      var suelo = alturaTerreno(posicion.x, posicion.z);
      cuaternion.setFromAxisAngle(
        new THREE.Vector3(0, 1, 0),
        posicion.giro
      );

      vector.set(posicion.x, suelo + 1.6 * posicion.escala, posicion.z);
      escala.set(posicion.escala, posicion.escala, posicion.escala);
      matriz.compose(vector, cuaternion, escala);
      troncos.setMatrixAt(indice, matriz);

      vector.set(posicion.x, suelo + 3.9 * posicion.escala, posicion.z);
      escala.set(
        posicion.escala,
        posicion.escala * 1.15,
        posicion.escala
      );
      matriz.compose(vector, cuaternion, escala);
      copas.setMatrixAt(indice, matriz);

      color.setHSL(
        0.27 + aleatorio() * 0.045,
        0.38,
        0.26 + aleatorio() * 0.12
      );
      copas.setColorAt(indice, color);
    });

    troncos.instanceMatrix.needsUpdate = true;
    copas.instanceMatrix.needsUpdate = true;
    if (copas.instanceColor) {
      copas.instanceColor.needsUpdate = true;
    }
    troncos.castShadow = true;
    copas.castShadow = true;
    copas.receiveShadow = true;

    var grupo = new THREE.Group();
    grupo.add(troncos);
    grupo.add(copas);
    return grupo;
  }

  function crearRocas() {
    var aleatorio = utilidades.aleatorioConSemilla(91);
    var cantidad = 18;
    var rocas = new THREE.InstancedMesh(
      new THREE.DodecahedronGeometry(0.7, 0),
      new THREE.MeshStandardMaterial({
        color: 0x7c7a6d,
        roughness: 1,
        metalness: 0,
      }),
      cantidad
    );
    var matriz = new THREE.Matrix4();
    var cuaternion = new THREE.Quaternion();
    var vector = new THREE.Vector3();
    var escala = new THREE.Vector3();

    for (var i = 0; i < cantidad; i += 1) {
      var angulo = aleatorio() * Math.PI * 2;
      var radio = 7 + aleatorio() * 28;
      var x = Math.cos(angulo) * radio;
      var z = Math.sin(angulo) * radio;
      var tamano = 0.35 + aleatorio() * 0.75;
      var suelo = alturaTerreno(x, z);
      cuaternion.setFromAxisAngle(
        new THREE.Vector3(0, 1, 0),
        aleatorio() * Math.PI * 2
      );
      vector.set(x, suelo + tamano * 0.35, z);
      escala.set(tamano, tamano * 0.7, tamano);
      matriz.compose(vector, cuaternion, escala);
      rocas.setMatrixAt(i, matriz);
    }
    rocas.instanceMatrix.needsUpdate = true;
    rocas.castShadow = true;
    rocas.receiveShadow = true;
    return rocas;
  }

  function crearRios() {
    var textura = utilidades.crearTexturaAgua();
    textura.repeat.set(1, 9);
    var material = new THREE.MeshStandardMaterial({
      map: textura,
      color: 0x7fd0f0,
      emissive: 0x0b2a44,
      emissiveIntensity: 0.35,
      roughness: 0.25,
      metalness: 0.15,
      transparent: true,
      opacity: 0.93,
    });

    var grupo = new THREE.Group();
    RAMALES.forEach(function (ramal, indice) {
      var puntos = ramal.puntos.map(function (punto) {
        return new THREE.Vector3(
          punto[0],
          alturaTerreno(punto[0], punto[1]) + 0.35,
          punto[1]
        );
      });
      var curva = new THREE.CatmullRomCurve3(puntos);
      var geometria = new THREE.TubeGeometry(curva, 110, 1.45, 8, false);
      var malla = new THREE.Mesh(geometria, material);
      malla.receiveShadow = true;
      grupo.add(malla);

      var posicionEtiqueta = curva.getPoint(0.62);
      var etiqueta = utilidades.crearEtiqueta(
        ramal.nombre,
        new THREE.Vector3(
          posicionEtiqueta.x,
          posicionEtiqueta.y + 2.6,
          posicionEtiqueta.z
        ),
        9
      );
      etiqueta.userData.fase = indice * 0.7;
      etiqueta.userData.baseY = etiqueta.position.y;
      grupo.add(etiqueta);
    });

    var fuente = new THREE.Mesh(
      new THREE.CircleGeometry(4.1, 32),
      material
    );
    fuente.rotation.x = -Math.PI / 2;
    fuente.position.y = 0.42;
    fuente.receiveShadow = true;
    grupo.add(fuente);

    var brocal = new THREE.Mesh(
      new THREE.TorusGeometry(4.25, 0.38, 8, 36),
      new THREE.MeshStandardMaterial({
        color: 0x8b8878,
        roughness: 0.95,
        metalness: 0.05,
      })
    );
    brocal.rotation.x = Math.PI / 2;
    brocal.position.y = 0.46;
    brocal.castShadow = true;
    brocal.receiveShadow = true;
    grupo.add(brocal);

    return { grupo: grupo, material: material, textura: textura };
  }

  function crear(contexto) {
    var escena = new THREE.Scene();
    escena.background = utilidades.crearFondoDegradado(
      "#071426",
      "#4a3520"
    );
    escena.fog = new THREE.Fog(0x16293c, 58, 150);

    var camara = new THREE.PerspectiveCamera(
      48,
      contexto.ancho / Math.max(1, contexto.alto),
      0.1,
      420
    );
    camara.position.set(40, 29, 47);

    var controles = new global.ControlesOrbita(
      camara,
      contexto.domElement,
      {
        objetivo: new THREE.Vector3(0, 1.5, 0),
        minDistancia: 14,
        maxDistancia: 118,
        minPolar: 0.22,
        maxPolar: 1.43,
      }
    );

    var hemisferica = new THREE.HemisphereLight(0xa8c8ff, 0x2b2114, 0.9);
    escena.add(hemisferica);

    var sol = new THREE.DirectionalLight(0xffe1a8, 1.75);
    sol.position.set(38, 52, 24);
    sol.castShadow = true;
    sol.shadow.mapSize.set(1024, 1024);
    sol.shadow.camera.left = -72;
    sol.shadow.camera.right = 72;
    sol.shadow.camera.top = 72;
    sol.shadow.camera.bottom = -72;
    sol.shadow.camera.near = 1;
    sol.shadow.camera.far = 150;
    sol.shadow.bias = -0.0006;
    escena.add(sol);
    escena.add(sol.target);

    escena.add(crearTerreno());
    escena.add(crearArboles());
    escena.add(crearRocas());

    var rios = crearRios();
    escena.add(rios.grupo);

    function actualizar(delta, tiempo) {
      rios.textura.offset.y -= delta * 0.22;
      rios.material.emissiveIntensity =
        0.33 + Math.sin(tiempo * 1.35) * 0.07;

      rios.grupo.children.forEach(function (hijo) {
        if (hijo.isSprite) {
          hijo.position.y =
            hijo.userData.baseY +
            Math.sin(tiempo * 1.1 + hijo.userData.fase) * 0.16;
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
  if (registro.eden) {
    registro.eden.crear = crear;
  }
  global.crearEscenaEden = crear;
})(window);
