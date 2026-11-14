/**
 * Utilidades compartidas por las escenas 3D de BibliaPro.
 *
 * Todas las texturas se generan en un canvas local; no se descarga ningún
 * recurso externo. Three.js se carga desde vendor/.
 */

(function (global) {
  "use strict";

  var THREE = global.THREE;

  function trazarRectanguloRedondeado(ctx, x, y, ancho, alto, radio) {
    var r = Math.min(radio, ancho / 2, alto / 2);
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + ancho - r, y);
    ctx.quadraticCurveTo(x + ancho, y, x + ancho, y + r);
    ctx.lineTo(x + ancho, y + alto - r);
    ctx.quadraticCurveTo(x + ancho, y + alto, x + ancho - r, y + alto);
    ctx.lineTo(x + r, y + alto);
    ctx.quadraticCurveTo(x, y + alto, x, y + alto - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }

  function crearFondoDegradado(colorArriba, colorAbajo) {
    var lienzo = document.createElement("canvas");
    lienzo.width = 2;
    lienzo.height = 512;
    var ctx = lienzo.getContext("2d");
    var gradiente = ctx.createLinearGradient(0, 0, 0, 512);
    gradiente.addColorStop(0, colorArriba);
    gradiente.addColorStop(1, colorAbajo);
    ctx.fillStyle = gradiente;
    ctx.fillRect(0, 0, 2, 512);

    var textura = new THREE.CanvasTexture(lienzo);
    textura.magFilter = THREE.LinearFilter;
    textura.minFilter = THREE.LinearFilter;
    textura.needsUpdate = true;
    return textura;
  }

  function crearTexturaAgua() {
    var lienzo = document.createElement("canvas");
    lienzo.width = 256;
    lienzo.height = 256;
    var ctx = lienzo.getContext("2d");

    var gradiente = ctx.createLinearGradient(0, 0, 256, 256);
    gradiente.addColorStop(0, "#1d5c7d");
    gradiente.addColorStop(0.5, "#2d7fa3");
    gradiente.addColorStop(1, "#164b6b");
    ctx.fillStyle = gradiente;
    ctx.fillRect(0, 0, 256, 256);

    ctx.lineWidth = 2;
    for (var y = 0; y < 256; y += 18) {
      ctx.beginPath();
      for (var x = 0; x <= 256; x += 8) {
        var onda = y + Math.sin((x / 256) * Math.PI * 4 + y * 0.08) * 4;
        if (x === 0) {
          ctx.moveTo(x, onda);
        } else {
          ctx.lineTo(x, onda);
        }
      }
      ctx.strokeStyle = "rgba(190, 235, 255, 0.18)";
      ctx.stroke();
    }

    var textura = new THREE.CanvasTexture(lienzo);
    textura.wrapS = THREE.RepeatWrapping;
    textura.wrapT = THREE.RepeatWrapping;
    textura.needsUpdate = true;
    return textura;
  }

  function crearEtiqueta(texto, posicion, escala) {
    var lienzo = document.createElement("canvas");
    lienzo.width = 512;
    lienzo.height = 128;
    var ctx = lienzo.getContext("2d");

    ctx.clearRect(0, 0, 512, 128);
    trazarRectanguloRedondeado(ctx, 8, 16, 496, 96, 18);
    ctx.fillStyle = "rgba(7, 18, 31, 0.78)";
    ctx.fill();
    ctx.strokeStyle = "#d4af37";
    ctx.lineWidth = 3;
    ctx.stroke();

    ctx.font = "bold 48px 'Segoe UI', Arial, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#f0d77b";
    ctx.fillText(texto, 256, 66);

    var textura = new THREE.CanvasTexture(lienzo);
    textura.needsUpdate = true;
    var material = new THREE.SpriteMaterial({
      map: textura,
      transparent: true,
      depthWrite: false,
      depthTest: true,
    });
    var sprite = new THREE.Sprite(material);
    sprite.position.copy(posicion);
    var ancho = escala || 10;
    sprite.scale.set(ancho, ancho * 0.25, 1);
    return sprite;
  }

  function aleatorioConSemilla(semilla) {
    var estado = (semilla || 1) >>> 0;
    return function () {
      estado = (estado * 1664525 + 1013904223) >>> 0;
      return estado / 4294967296;
    };
  }

  global.UtilidadesEscena = {
    aleatorioConSemilla: aleatorioConSemilla,
    crearEtiqueta: crearEtiqueta,
    crearFondoDegradado: crearFondoDegradado,
    crearTexturaAgua: crearTexturaAgua,
    trazarRectanguloRedondeado: trazarRectanguloRedondeado,
  };
})(window);
