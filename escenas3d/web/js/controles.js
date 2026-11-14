/**
 * Controles orbitales sencillos para las escenas de BibliaPro.
 *
 * No dependen de módulos ni de archivos externos: funcionan con el build UMD
 * de Three.js cargado desde vendor/. El botón izquierdo gira la cámara, la
 * rueda acerca o aleja y el botón derecho desplaza el punto de mira.
 */

(function (global) {
  "use strict";

  var THREE = global.THREE;

  function limitar(valor, minimo, maximo) {
    return Math.min(maximo, Math.max(minimo, valor));
  }

  function ControlesOrbita(camara, elemento, opciones) {
    opciones = opciones || {};

    this.camara = camara;
    this.elemento = elemento;
    this.objetivo = (opciones.objetivo || new THREE.Vector3()).clone();
    this.minDistancia = opciones.minDistancia || 8;
    this.maxDistancia = opciones.maxDistancia || 120;
    this.minPolar = opciones.minPolar !== undefined ? opciones.minPolar : 0.2;
    this.maxPolar = opciones.maxPolar !== undefined ? opciones.maxPolar : 1.48;
    this.velocidadRotacion =
      opciones.velocidadRotacion !== undefined
        ? opciones.velocidadRotacion
        : 0.006;
    this.velocidadZoom =
      opciones.velocidadZoom !== undefined ? opciones.velocidadZoom : 0.0015;
    this.velocidadDesplazamiento =
      opciones.velocidadDesplazamiento !== undefined
        ? opciones.velocidadDesplazamiento
        : 0.0025;

    this._esferico = new THREE.Spherical();
    this._desplazamiento = new THREE.Vector3();
    this._derecha = new THREE.Vector3();
    this._arriba = new THREE.Vector3();
    this._arrastrando = false;
    this._desplazando = false;
    this._ultimoX = 0;
    this._ultimoY = 0;

    this._configurarDesdeCamara();
    this._conectarEventos();
    this.update();
  }

  ControlesOrbita.prototype._configurarDesdeCamara = function () {
    this._desplazamiento.copy(this.camara.position).sub(this.objetivo);
    this._esferico.setFromVector3(this._desplazamiento);
    this._esferico.radius = limitar(
      this._esferico.radius,
      this.minDistancia,
      this.maxDistancia
    );
    this._esferico.phi = limitar(
      this._esferico.phi,
      this.minPolar,
      this.maxPolar
    );
  };

  ControlesOrbita.prototype._conectarEventos = function () {
    var self = this;

    this._alPresionar = function (evento) {
      if (evento.button === 0) {
        self._arrastrando = true;
      } else if (evento.button === 2) {
        self._desplazando = true;
      } else {
        return;
      }
      self._ultimoX = evento.clientX;
      self._ultimoY = evento.clientY;
      self.elemento.style.cursor = "grabbing";
      if (self.elemento.setPointerCapture) {
        self.elemento.setPointerCapture(evento.pointerId);
      }
      evento.preventDefault();
    };

    this._alMover = function (evento) {
      if (!self._arrastrando && !self._desplazando) {
        return;
      }
      var dx = evento.clientX - self._ultimoX;
      var dy = evento.clientY - self._ultimoY;
      self._ultimoX = evento.clientX;
      self._ultimoY = evento.clientY;

      if (self._arrastrando) {
        self._esferico.theta -= dx * self.velocidadRotacion;
        self._esferico.phi = limitar(
          self._esferico.phi - dy * self.velocidadRotacion,
          self.minPolar,
          self.maxPolar
        );
      } else {
        self._desplazar(dx, dy);
      }
      evento.preventDefault();
    };

    this._alSoltar = function (evento) {
      self._arrastrando = false;
      self._desplazando = false;
      self.elemento.style.cursor = "grab";
      if (
        self.elemento.releasePointerCapture &&
        self.elemento.hasPointerCapture &&
        self.elemento.hasPointerCapture(evento.pointerId)
      ) {
        self.elemento.releasePointerCapture(evento.pointerId);
      }
    };

    this._alRodar = function (evento) {
      self._esferico.radius = limitar(
        self._esferico.radius * (1 + evento.deltaY * self.velocidadZoom),
        self.minDistancia,
        self.maxDistancia
      );
      evento.preventDefault();
    };

    this._alMenu = function (evento) {
      evento.preventDefault();
    };

    this.elemento.addEventListener("pointerdown", this._alPresionar);
    this.elemento.addEventListener("pointermove", this._alMover);
    this.elemento.addEventListener("pointerup", this._alSoltar);
    this.elemento.addEventListener("pointercancel", this._alSoltar);
    this.elemento.addEventListener("wheel", this._alRodar, {
      passive: false,
    });
    this.elemento.addEventListener("contextmenu", this._alMenu);
    this.elemento.style.cursor = "grab";
  };

  ControlesOrbita.prototype._desplazar = function (dx, dy) {
    var distancia = this._esferico.radius;
    this._derecha.set(1, 0, 0).applyQuaternion(this.camara.quaternion);
    this._arriba.set(0, 1, 0).applyQuaternion(this.camara.quaternion);

    this.objetivo.addScaledVector(
      this._derecha,
      -dx * this.velocidadDesplazamiento * distancia
    );
    this.objetivo.addScaledVector(
      this._arriba,
      dy * this.velocidadDesplazamiento * distancia
    );
  };

  ControlesOrbita.prototype.update = function () {
    this._esferico.radius = limitar(
      this._esferico.radius,
      this.minDistancia,
      this.maxDistancia
    );
    this._esferico.phi = limitar(
      this._esferico.phi,
      this.minPolar,
      this.maxPolar
    );
    this._desplazamiento.setFromSpherical(this._esferico);
    this.camara.position.copy(this.objetivo).add(this._desplazamiento);
    this.camara.lookAt(this.objetivo);
  };

  ControlesOrbita.prototype.dispose = function () {
    this.elemento.removeEventListener("pointerdown", this._alPresionar);
    this.elemento.removeEventListener("pointermove", this._alMover);
    this.elemento.removeEventListener("pointerup", this._alSoltar);
    this.elemento.removeEventListener("pointercancel", this._alSoltar);
    this.elemento.removeEventListener("wheel", this._alRodar);
    this.elemento.removeEventListener("contextmenu", this._alMenu);
  };

  global.ControlesOrbita = ControlesOrbita;
})(window);
