/* Tilth · mapa base común (foto aérea + nombres de ciudades y pueblos), con MapLibre GL.
 *
 * MapLibre dibuja con la tarjeta gráfica y, mientras llegan las teselas nuevas, sigue enseñando las de menos
 * zoom ampliadas: el mapa no se queda en blanco al acercarse ni al alejarse. Lo usan el mapa general y el
 * editor de contorno de las parcelas. Uso: var mapa = TilthBase.crear({ container: "mapa", center: [lon, lat], zoom: 12 });
 * Carga antes maplibre-gl.js y mapa-gestos.js.
 */
(function (w) {
  "use strict";
  var NOMBRE = ["coalesce", ["get", "name:es"], ["get", "name"]];
  function lugar(id, filtro, fuente, tam, extra) {
    var l = { id: id, type: "symbol", source: "lugares", "source-layer": "place", filter: filtro,
      layout: { "text-field": NOMBRE, "text-font": [fuente], "text-size": tam, "text-max-width": 8, "text-padding": 4,
        "symbol-sort-key": ["coalesce", ["get", "rank"], 99] },
      paint: { "text-color": "#ffffff", "text-halo-color": "rgba(10,12,6,0.85)", "text-halo-width": 1.6, "text-halo-blur": 0.4 } };
    if (extra.minzoom >= 6) l.paint["text-opacity"] = interp(15, 1, 17, 0);   // a escala de parcela se desvanecen
    for (var k in extra) { if (k === "minzoom" || k === "maxzoom") l[k] = extra[k]; else if (k.indexOf("text-color") === 0) l.paint[k] = extra[k]; else l.layout[k] = extra[k]; }
    return l;
  }
  function claseEn() { return ["in", ["get", "class"], ["literal", Array.prototype.slice.call(arguments)]]; }
  function interp() { return ["interpolate", ["linear"], ["zoom"]].concat(Array.prototype.slice.call(arguments)); }
  var CAPAS_LUGARES = [
    lugar("lugar-pais", ["==", ["get", "class"], "country"], "Noto Sans Bold", interp(2, 11, 6, 16), { minzoom: 2, maxzoom: 6 }),
    lugar("lugar-provincia", claseEn("state", "province"), "Noto Sans Italic", interp(5, 10, 8, 13), { minzoom: 5, maxzoom: 9, "text-transform": "uppercase", "text-letter-spacing": 0.15, "text-color": "#e4ebcf" }),
    lugar("lugar-ciudad", ["==", ["get", "class"], "city"], "Noto Sans Bold", interp(4, 12, 8, 15, 12, 20, 16, 24), { minzoom: 3 }),
    lugar("lugar-pueblo", ["==", ["get", "class"], "town"], "Noto Sans Regular", interp(7, 12, 11, 15, 15, 18), { minzoom: 6 }),
    lugar("lugar-aldea", ["==", ["get", "class"], "village"], "Noto Sans Regular", interp(9, 11, 13, 13, 16, 15), { minzoom: 9 }),
    lugar("lugar-otro", claseEn("hamlet", "suburb", "quarter", "neighbourhood", "isolated_dwelling", "island"), "Noto Sans Italic", interp(12, 10, 16, 13), { minzoom: 12, "text-color": "#eef1dd" })
  ];
  var IDS_LUGARES = CAPAS_LUGARES.map(function (c) { return c.id; });
  function estilo() { return {
    version: 8,
    glyphs: "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",
    sources: {
      sat: { type: "raster", tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"], tileSize: 256, maxzoom: 19, attribution: "Imágenes © Esri, Maxar, Earthstar Geographics" },
      // La misma foto, solo hasta el zoom 8: pocas teselas, siempre cargadas, que se ven ampliadas por debajo de la foto
      // nítida. Así, al alejarte rápido hacia una zona aún sin cargar, ves algo (borroso) en vez de un hueco.
      "sat-bajo": { type: "raster", tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"], tileSize: 256, maxzoom: 8 },
      calles: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 19, attribution: "© colaboradores de OpenStreetMap" },
      lugares: { type: "vector", url: "https://tiles.openfreemap.org/planet", attribution: "Nombres: © OpenFreeMap, OpenMapTiles y OpenStreetMap" }
    },
    layers: [
      { id: "fondo", type: "background", paint: { "background-color": "#13140e" } },
      { id: "fondo-calles", type: "raster", source: "calles", layout: { visibility: "none" } },
      { id: "fondo-sat-bajo", type: "raster", source: "sat-bajo", paint: { "raster-fade-duration": 0 } },
      { id: "fondo-sat", type: "raster", source: "sat", paint: { "raster-fade-duration": 150 } }
    ].concat(CAPAS_LUGARES)
  }; }

  // opciones: container (obligatorio), center [lon, lat], zoom, doubleClickZoom
  function crear(o) {
    var mapa = new maplibregl.Map({
      container: o.container, style: estilo(), center: o.center || [-3.65, 36.74], zoom: o.zoom == null ? 12 : o.zoom,
      minZoom: 2, maxZoom: 20, maxPitch: 0, dragRotate: false, attributionControl: false, fadeDuration: 150,
      doubleClickZoom: o.doubleClickZoom !== false
    });
    mapa.addControl(new maplibregl.AttributionControl({ compact: true }));
    mapa.addControl(new maplibregl.NavigationControl({ showCompass: false, visualizePitch: false }), "top-right");
    mapa.touchZoomRotate.disableRotation();
    w.TilthGestos.maplibre(mapa, { sinGiro: true });
    return mapa;
  }

  // Foto aérea (con nombres) o mapa de calles (que ya trae los suyos)
  function calles(mapa, on) {
    mapa.setLayoutProperty("fondo-calles", "visibility", on ? "visible" : "none");
    mapa.setLayoutProperty("fondo-sat", "visibility", on ? "none" : "visible");
    mapa.setLayoutProperty("fondo-sat-bajo", "visibility", on ? "none" : "visible");
    IDS_LUGARES.forEach(function (id) { mapa.setLayoutProperty(id, "visibility", on ? "none" : "visible"); });
  }

  // Las capas que se añaden después (parcelas, contornos…) van debajo de los nombres, que se leen por encima de todo
  w.TilthBase = { crear: crear, calles: calles, antesDeNombres: "lugar-pais" };
})(window);
