// Recintos del SIGPAC (FEGA) sobre un mapa MapLibre: se dibujan los lindes oficiales y, al pinchar, se pide la
// geometría exacta del recinto. Varios recintos que se tocan se unen en un solo contorno.
// Datos: Sistema de Información Geográfica de Parcelas Agrícolas, © FEGA (CC BY 4.0).
(function () {
  var BASE = "https://sigpac-hubcloud.es";
  var ZOOM_MIN = 15;   // las teselas de recintos solo existen a este zoom (más cerca se reaprovechan)
  var CLAVES = ["provincia", "municipio", "agregado", "zona", "poligono", "parcela", "recinto"];

  // Usos SIGPAC más comunes (el resto se muestra con su código)
  var USOS = {
    TA: "tierra arable", TH: "huerta", OV: "olivar", OF: "olivar y frutal", OC: "olivar y cítricos", VI: "viñedo",
    VO: "viñedo y olivar", VF: "viñedo y frutal", FY: "frutales", FS: "frutos secos", FL: "frutos secos y olivar",
    FV: "frutos secos y viñedo", FF: "frutos secos y frutales", CI: "cítricos", CF: "cítricos y frutales",
    CS: "cítricos y frutos secos", CV: "cítricos y viñedo", IV: "invernadero", PS: "pastizal", PR: "pasto arbustivo",
    PA: "pasto con arbolado", FO: "forestal", IM: "improductivo", ZU: "zona urbana", ZC: "zona concentrada",
    CA: "camino", AG: "agua", ED: "edificación", EP: "elemento del paisaje", MT: "matorral", ZV: "zona censurada"
  };

  function clave(p) { return CLAVES.map(function (k) { return p[k] == null ? 0 : p[k]; }).join(":"); }
  function referencia(p) {   // como la escribe el visor: provincia:municipio:polígono:parcela:recinto
    return [p.provincia, p.municipio, p.poligono, p.parcela, p.recinto].join(":");
  }
  function uso(p) { var c = p.uso_sigpac || ""; return USOS[c] ? c + " · " + USOS[c] : c; }

  function capas(mapa, antesDe) {
    mapa.addSource("sigpac", {
      type: "vector", tiles: [BASE + "/mvt/recinto@3857@pbf/{z}/{x}/{y}.pbf"],
      minzoom: ZOOM_MIN, maxzoom: ZOOM_MIN, attribution: "Recintos: SIGPAC © FEGA"
    });
    // Relleno invisible: solo sirve para saber qué recinto hay bajo el puntero
    mapa.addLayer({ id: "sigpac-relleno", type: "fill", source: "sigpac", "source-layer": "recinto", minzoom: ZOOM_MIN,
      paint: { "fill-color": "#ffffff", "fill-opacity": 0 } }, antesDe);
    // Linde claro sobre un filo oscuro: se lee igual sobre campos claros (rastrojo) que oscuros (arbolado)
    mapa.addLayer({ id: "sigpac-filo", type: "line", source: "sigpac", "source-layer": "recinto", minzoom: ZOOM_MIN,
      paint: { "line-color": "#0b1208", "line-opacity": 0.45, "line-width": ["interpolate", ["linear"], ["zoom"], 15, 2.4, 19, 3.6] } }, antesDe);
    mapa.addLayer({ id: "sigpac-borde", type: "line", source: "sigpac", "source-layer": "recinto", minzoom: ZOOM_MIN,
      paint: { "line-color": "#fffdf8", "line-opacity": 0.92, "line-width": ["interpolate", ["linear"], ["zoom"], 15, 1, 19, 1.8] } }, antesDe);
    mapa.addLayer({ id: "sigpac-encima", type: "fill", source: "sigpac", "source-layer": "recinto", minzoom: ZOOM_MIN,
      filter: ["==", ["get", "parcela"], -1], paint: { "fill-color": "#f4d56b", "fill-opacity": 0.22 } }, antesDe);
    mapa.addLayer({ id: "sigpac-encima-borde", type: "line", source: "sigpac", "source-layer": "recinto", minzoom: ZOOM_MIN,
      filter: ["==", ["get", "parcela"], -1], paint: { "line-color": "#f4d56b", "line-width": 2.5 } }, antesDe);
  }

  function filtroDe(p) {
    return ["all"].concat(CLAVES.map(function (k) { return ["==", ["get", k], p[k] == null ? 0 : p[k]]; }));
  }
  function resaltar(mapa, p) {
    var f = p ? filtroDe(p) : ["==", ["get", "parcela"], -1];
    mapa.setFilter("sigpac-encima", f);
    mapa.setFilter("sigpac-encima-borde", f);
  }
  function bajoPuntero(mapa, punto) {
    if (mapa.getZoom() < ZOOM_MIN) return null;
    var fs = mapa.queryRenderedFeatures(punto, { layers: ["sigpac-relleno"] });
    return fs.length ? fs[0].properties : null;
  }

  // Geometría completa del recinto en un punto (la de las teselas va recortada por tesela)
  function recintoEn(lon, lat) {
    return fetch(BASE + "/servicioconsultassigpac/query/recinfobypoint/4258/" + lon.toFixed(7) + "/" + lat.toFixed(7) + ".geojson")
      .then(function (r) { if (!r.ok) throw new Error("SIGPAC no responde"); return r.json(); })
      .then(function (j) {
        var f = j && j.features && j.features[0];
        if (!f || !f.geometry) return null;
        var g = f.geometry, anillo = g.type === "Polygon" ? g.coordinates[0] : g.type === "MultiPolygon" ? mayor(g.coordinates.map(function (pol) { return pol[0]; })) : null;
        if (!anillo) return null;
        return { clave: clave(f.properties), props: f.properties, anillo: abrir(anillo) };
      });
  }

  // ---- Geometría (en metros locales; basta para fincas de unas hectáreas) ----------------------------
  function abrir(a) {   // quita el punto de cierre repetido
    var n = a.length;
    return n > 1 && a[0][0] === a[n - 1][0] && a[0][1] === a[n - 1][1] ? a.slice(0, n - 1) : a.slice();
  }
  function areaFirmada(a) {
    var s = 0, k = Math.cos(a[0][1] * Math.PI / 180) * 111320;
    for (var i = 0; i < a.length; i++) { var p = a[i], q = a[(i + 1) % a.length]; s += (p[0] * k) * (q[1] * 110540) - (q[0] * k) * (p[1] * 110540); }
    return s / 2;
  }
  function mayor(anillos) {
    return anillos.reduce(function (m, a) { return !m || Math.abs(areaFirmada(a)) > Math.abs(areaFirmada(m)) ? a : m; }, null);
  }
  function antihorario(a) { a = abrir(a); return areaFirmada(a) < 0 ? a.slice().reverse() : a; }
  var EPS = 1e-7;   // ~1 cm
  function igual(p, q) { return Math.abs(p[0] - q[0]) < EPS && Math.abs(p[1] - q[1]) < EPS; }
  function id(p) { return Math.round(p[0] / EPS) + "," + Math.round(p[1] / EPS); }
  // ¿q está sobre el segmento a-b (sin ser un extremo)? Devuelve la posición 0..1 o -1
  function sobre(a, b, q) {
    var dx = b[0] - a[0], dy = b[1] - a[1], l2 = dx * dx + dy * dy;
    if (!l2) return -1;
    var t = ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / l2;
    if (t <= 1e-9 || t >= 1 - 1e-9) return -1;
    var x = a[0] + t * dx - q[0], y = a[1] + t * dy - q[1];
    return x * x + y * y < EPS * EPS ? t : -1;
  }

  // Une recintos vecinos: los lindes compartidos aparecen una vez en cada sentido y se anulan; lo que queda es el
  // contorno exterior. Antes se parten las aristas en los vértices del vecino que caen encima (uniones en T).
  // Devuelve { anillo, sueltos } (sueltos = recintos que no tocan al resto y se han dejado fuera).
  function unir(anillos) {
    if (!anillos.length) return { anillo: [], sueltos: 0 };
    if (anillos.length === 1) return { anillo: anillos[0].slice(), sueltos: 0 };
    var rs = anillos.map(antihorario), todos = [];
    rs.forEach(function (a) { a.forEach(function (p) { todos.push(p); }); });
    var aristas = [];
    rs.forEach(function (a) {
      for (var i = 0; i < a.length; i++) {
        var p = a[i], q = a[(i + 1) % a.length], cortes = [];
        todos.forEach(function (v) { var t = sobre(p, q, v); if (t > 0) cortes.push([t, v]); });
        cortes.sort(function (x, y) { return x[0] - y[0]; });
        var prev = p;
        cortes.forEach(function (c) { if (!igual(prev, c[1])) { aristas.push([prev, c[1]]); prev = c[1]; } });
        if (!igual(prev, q)) aristas.push([prev, q]);
      }
    });
    var cuenta = {};
    aristas.forEach(function (e) { var k = id(e[0]) + ">" + id(e[1]); cuenta[k] = (cuenta[k] || 0) + 1; });
    var libres = aristas.filter(function (e) { return !cuenta[id(e[1]) + ">" + id(e[0])]; });
    // Encadena las aristas libres en anillos
    var desde = {};
    libres.forEach(function (e) { (desde[id(e[0])] = desde[id(e[0])] || []).push(e); });
    var usadas = new Set(), anillosFuera = [];
    libres.forEach(function (e) {
      if (usadas.has(e)) return;
      var anillo = [], actual = e, vueltas = 0;
      while (actual && !usadas.has(actual) && vueltas++ < 100000) {
        usadas.add(actual);
        anillo.push(actual[0]);
        var sig = (desde[id(actual[1])] || []).filter(function (x) { return !usadas.has(x); });
        actual = sig[0];
      }
      if (anillo.length >= 3) anillosFuera.push(anillo);
    });
    var exteriores = anillosFuera.filter(function (a) { return areaFirmada(a) > 0; });
    var mejor = mayor(exteriores.length ? exteriores : anillosFuera) || [];
    return { anillo: quitarColineales(mejor), sueltos: Math.max(0, exteriores.length - 1) };
  }
  function quitarColineales(a) {
    if (a.length < 4) return a;
    return a.filter(function (p, i) {
      var o = a[(i - 1 + a.length) % a.length], q = a[(i + 1) % a.length];
      var cruz = (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0]);
      return Math.abs(cruz) > 1e-13;
    });
  }

  // Simplificación (Douglas-Peucker) hasta quedar por debajo de "max" vértices; el backend admite 500
  function simplificar(a, max) {
    if (a.length <= max) return a;
    var k = Math.cos(a[0][1] * Math.PI / 180) * 111320;
    function dp(pts, tol) {
      if (pts.length < 3) return pts;
      var a0 = pts[0], b0 = pts[pts.length - 1], im = 0, dm = 0;
      for (var i = 1; i < pts.length - 1; i++) {
        var d = dist(pts[i], a0, b0);
        if (d > dm) { dm = d; im = i; }
      }
      if (dm <= tol) return [a0, b0];
      var izq = dp(pts.slice(0, im + 1), tol), der = dp(pts.slice(im), tol);
      return izq.slice(0, -1).concat(der);
    }
    function dist(p, a1, b1) {
      var px = p[0] * k, py = p[1] * 110540, ax = a1[0] * k, ay = a1[1] * 110540, bx = b1[0] * k, by = b1[1] * 110540;
      var dx = bx - ax, dy = by - ay, l2 = dx * dx + dy * dy, t = l2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / l2)) : 0;
      return Math.hypot(px - ax - t * dx, py - ay - t * dy);
    }
    var cerrado = a.concat([a[0]]), tol = 0.3, r = a;
    while (r.length > max && tol < 50) { r = dp(cerrado, tol).slice(0, -1); tol *= 1.6; }
    return r;
  }

  // Enseña u oculta los lindes (las capas de selección siguen sin pintar nada si no hay recinto resaltado)
  function visible(mapa, on) {
    ["sigpac-relleno", "sigpac-filo", "sigpac-borde", "sigpac-encima", "sigpac-encima-borde"].forEach(function (id) {
      if (mapa.getLayer(id)) mapa.setLayoutProperty(id, "visibility", on ? "visible" : "none");
    });
  }

  window.TilthSigpac = {
    ZOOM_MIN: ZOOM_MIN, capas: capas, visible: visible, resaltar: resaltar, bajoPuntero: bajoPuntero, recintoEn: recintoEn,
    unir: unir, simplificar: simplificar, referencia: referencia, uso: uso, clave: clave
  };
})();
