/* Tilth · gestos de trackpad para los mapas (Leaflet y MapLibre).
 *
 * Lo que hacen por defecto las librerías (deslizar dos dedos = zoom) choca con lo que se espera de un
 * trackpad. Aquí:
 *   - Deslizar con dos dedos      → mover el mapa (también de lado)
 *   - Pellizcar                    → zoom alrededor de los dedos, sin saltos
 *   - Rueda del ratón              → zoom, como siempre
 *   - Mayúsculas + deslizar (3D)   → girar (de lado) e inclinar (arriba/abajo)
 *   - Pellizcar y girar en Safari  → zoom y giro (3D)
 *
 * Chrome, Firefox y Edge mandan el pellizco como "wheel" con ctrlKey; Safari, como gesturestart/
 * gesturechange. Uso: TilthGestos.leaflet(mapa) o TilthGestos.maplibre(mapa), justo después de crearlo.
 */
(function (w) {
  "use strict";

  // ¿Rueda de ratón o trackpad? El ratón salta por líneas o en pasos grandes y solo en vertical;
  // el trackpad manda muchos pasos pequeños y a menudo también en horizontal. Dentro de un mismo
  // gesto se mantiene la primera decisión, para que no cambie a mitad.
  var modo = null, finModo = 0;
  function esRaton(e) {
    var ahora = Date.now();
    if (ahora > finModo) {
      modo = (e.deltaMode !== 0 || (e.deltaX === 0 && Math.abs(e.deltaY) >= 50 && !e.ctrlKey)) ? "raton" : "trackpad";
    }
    finModo = ahora + 250;
    return modo === "raton";
  }

  // Junta los eventos de un mismo fotograma y los aplica de una vez (los trackpads mandan 120+ por segundo)
  function porFotograma(aplicar) {
    var pendiente = null, raf = 0;
    return function (cambio) {
      if (!pendiente) pendiente = { dx: 0, dy: 0, zoom: 0, giro: 0, inclina: 0, x: 0, y: 0, suave: false };
      pendiente.dx += cambio.dx || 0; pendiente.dy += cambio.dy || 0; pendiente.zoom += cambio.zoom || 0;
      pendiente.giro += cambio.giro || 0; pendiente.inclina += cambio.inclina || 0;
      pendiente.x = cambio.x; pendiente.y = cambio.y;
      if (cambio.suave) pendiente.suave = true;
      if (!raf) raf = requestAnimationFrame(function () { var p = pendiente; pendiente = null; raf = 0; aplicar(p); });
    };
  }

  function punto(contenedor, e) {
    var r = contenedor.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  // Cuánto zoom por cada unidad de desplazamiento
  var ZOOM_PELLIZCO = 0.012, ZOOM_RATON = 0.006;

  function leaflet(mapa) {
    var L = w.L, cont = mapa.getContainer();
    cont.tilthMapa = mapa;   // para depurar y para las pruebas
    mapa.scrollWheelZoom.disable();
    mapa.options.zoomSnap = 0;      // zoom continuo: el pellizco no va a saltos
    mapa.options.zoomDelta = 0.5;   // botones + y −, medio nivel

    var aplicar = porFotograma(function (p) {
      if (p.dx || p.dy) mapa.panBy([p.dx, p.dy], { animate: false });
      if (p.zoom) {
        var z = Math.max(mapa.getMinZoom(), Math.min(mapa.getMaxZoom(), mapa.getZoom() + p.zoom));
        mapa.setZoomAround(L.point(p.x, p.y), z, { animate: false });
      }
    });

    cont.addEventListener("wheel", function (e) {
      e.preventDefault();
      var q = punto(cont, e);
      if (e.ctrlKey) aplicar({ zoom: -e.deltaY * ZOOM_PELLIZCO, x: q.x, y: q.y });
      else if (esRaton(e)) aplicar({ zoom: -e.deltaY * ZOOM_RATON * (e.deltaMode === 1 ? 33 : 1), x: q.x, y: q.y });
      else aplicar({ dx: e.deltaX, dy: e.deltaY, x: q.x, y: q.y });
    }, { passive: false });

    // Safari
    var z0 = 0;
    cont.addEventListener("gesturestart", function (e) { e.preventDefault(); z0 = mapa.getZoom(); });
    cont.addEventListener("gesturechange", function (e) {
      e.preventDefault();
      var q = punto(cont, e);
      aplicar({ zoom: z0 + Math.log2(e.scale) - mapa.getZoom(), x: q.x, y: q.y });
    });
    cont.addEventListener("gestureend", function (e) { e.preventDefault(); });
  }

  // Con la rueda del ratón, cada paso de zoom se anima (unos 180 ms) en lugar de saltar de golpe, y varios
  // pasos seguidos se suman sobre el destino anterior, no sobre donde va el mapa a medio camino.
  var DURACION_RUEDA = 180;
  function salida(t) { return 1 - Math.pow(1 - t, 3); }

  // opciones.sinGiro: el mapa se queda siempre con el norte arriba (Mayúsculas o girar con los dedos no lo giran)
  function maplibre(mapa, opciones) {
    var sinGiro = !!(opciones && opciones.sinGiro);
    var cont = mapa.getCanvasContainer(), destino = null, hastaDestino = 0;
    mapa.getContainer().tilthMapa = mapa;   // para depurar y para las pruebas
    mapa.scrollZoom.disable();

    var aplicar = porFotograma(function (p) {
      if (sinGiro) p.giro = 0;
      if (p.suave && p.zoom && !p.giro && !p.inclina) {
        var base = (destino !== null && Date.now() < hastaDestino) ? destino : mapa.getZoom();
        destino = Math.max(mapa.getMinZoom(), Math.min(mapa.getMaxZoom(), base + p.zoom));
        hastaDestino = Date.now() + DURACION_RUEDA;
        mapa.easeTo({ zoom: destino, around: mapa.unproject([p.x, p.y]), duration: DURACION_RUEDA, easing: salida, essential: true });
        return;
      }
      destino = null;
      if (p.dx || p.dy) mapa.panBy([p.dx, p.dy], { duration: 0 });
      if (p.zoom || p.giro || p.inclina) {
        var o = { duration: 0, around: mapa.unproject([p.x, p.y]) };
        if (p.zoom) o.zoom = mapa.getZoom() + p.zoom;
        if (p.giro) o.bearing = mapa.getBearing() + p.giro;
        if (p.inclina) o.pitch = Math.max(0, Math.min(mapa.getMaxPitch(), mapa.getPitch() + p.inclina));
        mapa.easeTo(o);
      }
    });

    cont.addEventListener("wheel", function (e) {
      e.preventDefault();
      var q = punto(cont, e);
      if (e.ctrlKey) aplicar({ zoom: -e.deltaY * ZOOM_PELLIZCO, x: q.x, y: q.y });
      else if (e.shiftKey) {
        // De lado gira, arriba/abajo inclina (macOS convierte el vertical en horizontal con Mayúsculas: entonces gira)
        aplicar({ giro: e.deltaX * 0.25, inclina: -e.deltaY * 0.25, x: q.x, y: q.y });
      } else if (esRaton(e)) aplicar({ zoom: -e.deltaY * ZOOM_RATON * (e.deltaMode === 1 ? 33 : 1), x: q.x, y: q.y, suave: true });
      else aplicar({ dx: e.deltaX, dy: e.deltaY, x: q.x, y: q.y });
    }, { passive: false });

    // Safari: pellizcar para el zoom y girar los dedos para girar el mapa
    var z0 = 0, b0 = 0;
    cont.addEventListener("gesturestart", function (e) { e.preventDefault(); z0 = mapa.getZoom(); b0 = mapa.getBearing(); });
    cont.addEventListener("gesturechange", function (e) {
      e.preventDefault();
      var q = punto(cont, e);
      aplicar({ zoom: z0 + Math.log2(e.scale) - mapa.getZoom(), giro: sinGiro ? 0 : b0 - e.rotation - mapa.getBearing(), x: q.x, y: q.y });
    });
    cont.addEventListener("gestureend", function (e) { e.preventDefault(); });
  }

  w.TilthGestos = { leaflet: leaflet, maplibre: maplibre };
})(window);
