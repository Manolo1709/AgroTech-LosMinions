import * as T from "./three/three-lib.min.js";
const { OrbitControls } = T;

/* ───────── utilidades ───────── */
const $ = (s) => document.querySelector(s);
const q = new URLSearchParams(location.search);
const ID = q.get("parcel");
const API = "/api";
if (q.get("demo") === "1") $(".atribucion").textContent = "Maqueta de demostración · datos simulados";
const LIGERO = (navigator.hardwareConcurrency > 0 && navigator.hardwareConcurrency <= 4) ||
  (navigator.deviceMemory > 0 && navigator.deviceMemory <= 4);
const REDUCIDO = LIGERO || q.get("reduced") === "1" ||
  (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches);
if (q.get("dark") === "1") document.documentElement.setAttribute("data-dark", "");
if (REDUCIDO) document.documentElement.setAttribute("data-reduced", "");
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v, d = 1) => (+v).toLocaleString("es-ES", { maximumFractionDigits: d });
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
async function pedir(ruta) { const r = await fetch(API + ruta); if (!r.ok) { const e = new Error(r.status); e.status = r.status; try { e.detalle = (await r.json()).detail; } catch (x) { /* sin cuerpo */ } throw e; } return r; }
const api = async (ruta) => (await pedir(ruta)).json();
function progreso(p, t) { $("#carga-b").style.width = Math.round(p * 100) + "%"; if (t) $("#carga-t").textContent = t; }
function aviso(t) { const a = $("#aviso"); a.textContent = t; a.style.display = t ? "block" : "none"; }
function sinGemelo(t, p, reintentar) { $("#vacio").style.display = "grid"; $("#vacio-t").textContent = t; $("#vacio-p").textContent = p || ""; $("#vacio-b").hidden = !reintentar; $("#carga").classList.add("fuera"); }
$("#vacio-b").onclick = () => location.reload();
function semilla(n) { let s = n >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }
const hash3 = (x, y, z, s) => { const v = Math.sin(x * 127.1 + y * 311.7 + z * 74.7 + s * 13.1) * 43758.5453; return v - Math.floor(v); };

const COLOR = { ok: "#3d7a33", vigilar: "#c98a1b", alerta: "#c0432f", sin_datos: "#7d8a8f" };
const TEXTO_ESTADO = { ok: "Todo bien", vigilar: "Vigilar", alerta: "Alerta", sin_datos: "Sin señal" };
const TIPO = {
  temperatura: "Temperatura", humedad_suelo: "Humedad del suelo", humedad_ambiente: "Humedad del aire", humedad_aire: "Humedad del aire",
  luminosidad: "Luz", luz: "Luz", ph: "pH", nivel_deposito: "Depósito", deposito: "Depósito", lluvia: "Lluvia", viento: "Viento",
};
const nombreTipo = (t) => TIPO[t] || (t || "Sensor").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

/* ───────── estado ───────── */
const S = {
  parcela: null, sensores: [], riego: null, dia: null, esc: null, poly: [],
  H: 500, N: 320, R: 60, h: null, hRef: 0, base: 0, exag: 1.5,   // relieve exagerado ×1,5: se aprecian mejor las pendientes
  capas: { sensores: true, arboles: true, riego: true, tiempo: true }, sel: null,
};
let renderer, scene, cam, controles, isla, malla, pared, textura, lienzoTex, sombraSuelo, fotoBase = null;
let luzSol, luzCielo, luzAmb, luzRelleno;

/* ───────── arranque ───────── */
(async function main() {
  if (!ID) return sinGemelo("Falta la parcela", "Abre el gemelo desde la ficha de una parcela.");
  progreso(0.04, "Leyendo la parcela…");
  const lento = setTimeout(() => { $("#carga-s").textContent = "La primera vez tarda un poco: se descargan la foto aérea y el relieve del IGN. Después queda guardado."; }, 3500);
  try {
    if (!document.createElement("canvas").getContext("webgl2")) {
      clearTimeout(lento);
      return sinGemelo("El visor 3D no está disponible", "Pulsa Mapa 2D para consultar la parcela.");
    }
    const id = encodeURIComponent(ID);
    const [dash, sens, esc, foto, rg, tm] = await Promise.all([
      api("/dashboard"), api("/parcels/" + id + "/sensors"), api("/parcels/" + id + "/gemelo" + (q.get("sens") ? "?sens=" + encodeURIComponent(q.get("sens")) : "")),
      pedir("/parcels/" + id + "/gemelo/ortofoto?ancho=" + (LIGERO ? 1024 : 2048)).then((r) => r.blob()),
      api("/parcels/" + id + "/irrigation").catch(() => null), api("/parcels/" + id + "/weather?days=1").catch(() => null),
    ]);
    clearTimeout(lento);
    const p = dash.parcels.find((x) => String(x.id) === String(ID));
    if (!p) return sinGemelo("Parcela no encontrada");
    S.parcela = p; S.esc = esc; S.riego = rg; S.dia = tm && tm[0] ? tm[0] : null;
    const resumen = Object.fromEntries((p.sensors || []).map((s) => [s.id, s]));
    S.sensores = sens.map((s, i) => {
      const r = resumen[s.id] || {}, pos = esc.sensores[s.id];
      const a = (i / Math.max(1, sens.length)) * Math.PI * 2;
      return { sinPos: !pos, id: s.id, tipo: s.type, unidad: s.unit, nombre: s.description || nombreTipo(s.type), x: pos ? pos[0] : Math.cos(a) * 20, z: pos ? pos[1] : Math.sin(a) * 20,
               estado: !r.stale && Object.prototype.hasOwnProperty.call(TEXTO_ESTADO, r.state) ? r.state : "sin_datos",
               valor: r.last ? r.last.value : null,
               rango: [s.range_low, s.range_high], tendencia: r.trend_text || "", hace: Number.isFinite(r.minutes_since) ? r.minutes_since : null };
    });
    progreso(0.7, "Levantando la finca…");
    const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error("foto")); i.src = URL.createObjectURL(foto); });
    await montar(img);
  } catch (e) {
    clearTimeout(lento);
    if (e.status === 401 || e.status === 403) return sinGemelo("Inicia sesión para ver la parcela");
    if (e.status === 409) return sinGemelo("Esta parcela no tiene posición en el mapa", "Colócala desde Gestión para ver su gemelo.");
    if (e.status === 404) return sinGemelo("Gemelo no disponible", "El servidor todavía puede estar pendiente de actualizarse.", true);
    if (e.status === 502) return sinGemelo("El IGN no responde ahora", (e.detalle || "") + " Prueba de nuevo en un momento.", true);
    console.error(e);
    sinGemelo("No se pudo montar el gemelo", String(e.message || e), true);
  }
})();

/* ───────── terreno real ───────── */
function decodificarAlturas(b64, n) {
  const bin = atob(b64), bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const f = new Float32Array(bytes.buffer);
  if (f.length !== (n + 1) * (n + 1)) throw new Error("El relieve no tiene el tamaño esperado");
  return f;
}
function alturaEn(x, z) {
  const N = S.N, w = N + 1, fx = clamp(((x / S.H + 1) / 2) * N, 0, N - 1e-6), fy = clamp(((z / S.H + 1) / 2) * N, 0, N - 1e-6);
  const ix = Math.floor(fx), iy = Math.floor(fy), ax = fx - ix, ay = fy - iy, h = S.h;
  return ((h[iy * w + ix] * (1 - ax) + h[iy * w + ix + 1] * ax) * (1 - ay) + (h[(iy + 1) * w + ix] * (1 - ax) + h[(iy + 1) * w + ix + 1] * ax) * ay - S.hRef) * S.exag;
}
const aPx = (x, z, TS) => [((x + S.H) / (2 * S.H)) * TS, ((z + S.H) / (2 * S.H)) * TS];

function textoCapas(ortofoto) {
  const TS = lienzoTex.width, g = lienzoTex.getContext("2d"), k = TS / (2 * S.H);
  g.drawImage(ortofoto, 0, 0, TS, TS);
  const trazo = () => { g.beginPath(); S.poly.forEach(([x, z], i) => { const [px, py] = aPx(x, z, TS); i ? g.lineTo(px, py) : g.moveTo(px, py); }); g.closePath(); };
  // Lo que queda fuera de la finca se apaga un poco, para que la parcela destaque en su paisaje
  g.save(); g.beginPath(); g.rect(0, 0, TS, TS);
  S.poly.forEach(([x, z], i) => { const [px, py] = aPx(x, z, TS); i ? g.lineTo(px, py) : g.moveTo(px, py); }); g.closePath();
  g.fillStyle = "rgba(14,16,9,.34)"; g.fill("evenodd"); g.restore();
  if (S.capas.riego) {
    g.save(); trazo(); g.clip();
    const fondo = (S.riego && ({ regar: "rgba(224,150,40,.16)", no_regar: "rgba(95,176,214,.10)", esperar_lluvia: "rgba(95,176,214,.14)" }[S.riego.decision])) || "rgba(120,160,120,.08)";
    g.fillStyle = fondo; g.fillRect(0, 0, TS, TS);
    const tono = { ok: "61,122,51", vigilar: "201,138,27", alerta: "192,67,47", sin_datos: "125,138,143" };
    S.sensores.filter((s) => s.tipo === "humedad_suelo").forEach((s) => {
      const [px, py] = aPx(s.x, s.z, TS), rad = Math.max(25, S.R * 0.8) * k, gr = g.createRadialGradient(px, py, 0, px, py, rad);
      gr.addColorStop(0, `rgba(${tono[s.estado]},.5)`); gr.addColorStop(1, `rgba(${tono[s.estado]},0)`);
      g.fillStyle = gr; g.fillRect(px - rad, py - rad, rad * 2, rad * 2);
    });
    g.restore();
  }
  // ?debug=1: un círculo rojo por cada copa que ha encontrado el detector, para compararlas con la foto
  if (q.get("debug") && S.esc) { g.save(); g.strokeStyle = "#ff2d2d"; g.lineWidth = Math.max(3, 0.8 * k); S.esc.arboles.forEach(([x, z, rad]) => { const [px, py] = aPx(x, z, TS); g.beginPath(); g.arc(px, py, Math.max(5, rad * k), 0, 6.283); g.stroke(); }); g.restore(); }
  trazo(); g.lineJoin = "round"; g.strokeStyle = "rgba(255,253,248,.95)"; g.lineWidth = Math.max(2, 1.6 * k); g.stroke();
  g.strokeStyle = "#263b2c"; g.lineWidth = Math.max(1, 0.7 * k); g.stroke();
  textura.needsUpdate = true;
}

function texturaCapas() {
  const c = document.createElement("canvas"); c.width = 64; c.height = 256; const g = c.getContext("2d"), r = semilla(5);
  [["#7a5a3e", 0], ["#6a4b32", .18], ["#5a3f2a", .38], ["#4d3524", .58], ["#3f2b1e", .8], ["#33231a", 1]].forEach((b, i, a) => { if (i < a.length - 1) { g.fillStyle = b[0]; g.fillRect(0, b[1] * 256, 64, (a[i + 1][1] - b[1]) * 256 + 1); } });
  for (let k = 0; k < 160; k++) { g.fillStyle = `rgba(0,0,0,${0.08 + r() * 0.12})`; g.fillRect(r() * 64, r() * 256, 1 + r() * 3, 1 + r() * 2); }
  g.fillStyle = "#5c7a3a"; g.fillRect(0, 0, 64, 6);
  const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; t.wrapS = T.RepeatWrapping; t.wrapT = T.ClampToEdgeWrapping; t.repeat.set(10, 1); return t;
}

function construirIsla() {
  const N = S.N, w = N + 1;
  isla = new T.Group(); scene.add(isla);
  // superficie: malla del relieve con la foto aérea
  const geo = new T.BufferGeometry(), pos = new Float32Array(w * w * 3), uv = new Float32Array(w * w * 2), idx = [];
  for (let j = 0; j <= N; j++) for (let i = 0; i <= N; i++) {
    const k = j * w + i; pos[k * 3] = (i / N - 0.5) * 2 * S.H; pos[k * 3 + 2] = (j / N - 0.5) * 2 * S.H; uv[k * 2] = i / N; uv[k * 2 + 1] = 1 - j / N;
    if (i < N && j < N) idx.push(k, k + w, k + 1, k + 1, k + w, k + w + 1);
  }
  geo.setAttribute("position", new T.BufferAttribute(pos, 3)); geo.setAttribute("uv", new T.BufferAttribute(uv, 2)); geo.setIndex(idx);
  textura = new T.CanvasTexture(lienzoTex); textura.colorSpace = T.SRGBColorSpace; textura.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy());
  malla = new T.Mesh(geo, new T.MeshLambertMaterial({ map: textura })); malla.receiveShadow = true; isla.add(malla);
  // corte de tierra por los cuatro lados y fondo: es lo que hace que parezca una maqueta
  const pg = new T.BufferGeometry(), np = 4 * (N + 1) * 2;
  pg.setAttribute("position", new T.BufferAttribute(new Float32Array(np * 3), 3)); pg.setAttribute("uv", new T.BufferAttribute(new Float32Array(np * 2), 2));
  const pi = [];
  for (let l = 0; l < 4; l++) for (let i = 0; i < N; i++) { const a = (l * (N + 1) + i) * 2; pi.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
  pg.setIndex(pi);
  pared = new T.Mesh(pg, new T.MeshStandardMaterial({ map: texturaCapas(), roughness: 1, side: T.DoubleSide })); pared.receiveShadow = true; pared.castShadow = false; isla.add(pared);
  pared.userData.fondo = new T.Mesh(new T.PlaneGeometry(2 * S.H, 2 * S.H), new T.MeshStandardMaterial({ color: "#2a1d14", roughness: 1 }));
  pared.userData.fondo.rotation.x = Math.PI / 2; isla.add(pared.userData.fondo);
  actualizarRelieve();
}
function actualizarRelieve() {
  const N = S.N, w = N + 1, p = malla.geometry.attributes.position; let min = Infinity;
  for (let k = 0; k < w * w; k++) { const y = (S.h[k] - S.hRef) * S.exag; p.array[k * 3 + 1] = y; }
  const borde = (l, i) => [[i * w, i, N * w + i, i * w + N][l]];
  for (let i = 0; i <= N; i++) for (let l = 0; l < 4; l++) min = Math.min(min, p.array[borde(l, i)[0] * 3 + 1]);
  S.base = min - Math.max(30, S.H * 0.09);
  p.needsUpdate = true; malla.geometry.computeVertexNormals(); malla.geometry.computeBoundingSphere();
  const q2 = pared.geometry.attributes.position, uvs = pared.geometry.attributes.uv;
  for (let l = 0; l < 4; l++) for (let i = 0; i <= N; i++) {
    const k = [i * w, i, N * w + i, i * w + N][l], o = (l * (N + 1) + i) * 2, x = p.array[k * 3], y = p.array[k * 3 + 1], z = p.array[k * 3 + 2];
    q2.setXYZ(o, x, y, z); q2.setXYZ(o + 1, x, S.base, z);
    const u = (l * 2 + i / N) * 1.0; uvs.setXY(o, u, 1); uvs.setXY(o + 1, u, 0);
  }
  q2.needsUpdate = true; uvs.needsUpdate = true; pared.geometry.computeVertexNormals(); pared.geometry.computeBoundingSphere();
  pared.userData.fondo.position.y = S.base;
}

/* ───────── árboles: modelos con tronco, ramas y copa ───────── */
const ESPECIES = {
  aguacate:  { tronco: [1.5, 0.19], cy: 3.4, rx: 2.7, ry: 1.9, n: 22, tam: [0.8, 1.3], pal: ["#2f6b37", "#3b7d3f", "#285f33", "#478a45"], ramas: 4 },
  mango:     { tronco: [1.9, 0.24], cy: 4.1, rx: 3.4, ry: 2.4, n: 26, tam: [1.0, 1.6], pal: ["#2a6035", "#347040", "#235530", "#3c7c45"], ramas: 5 },
  chirimoyo: { tronco: [1.2, 0.15], cy: 2.8, rx: 2.1, ry: 1.6, n: 18, tam: [0.7, 1.1], pal: ["#4b8c46", "#5a9a50", "#3f7c3d", "#68a85a"], ramas: 3 },
  olivo:     { tronco: [1.1, 0.2], cy: 2.5, rx: 2.4, ry: 1.2, n: 18, tam: [0.6, 1.0], pal: ["#7f9b6b", "#8aa675", "#6f8a5e", "#97ae80"], ramas: 3, torcido: true },
  almendro:  { tronco: [1.3, 0.14], cy: 3.0, rx: 2.0, ry: 1.7, n: 18, tam: [0.7, 1.1], pal: ["#7cab55", "#8bb860", "#6e9b4c", "#95c06a"], ramas: 4 },
};
const _m = new T.Matrix4(), _q = new T.Quaternion(), _e = new T.Euler(), _v = new T.Vector3(), _s = new T.Vector3(), _up = new T.Vector3(0, 1, 0);
function fusionar(partes) {
  const gs = partes.map((p) => { const g = p.g.index ? p.g.toNonIndexed() : p.g.clone(); g.applyMatrix4(p.m); return g; });
  const total = gs.reduce((a, g) => a + g.attributes.position.count, 0), pos = new Float32Array(total * 3), col = new Float32Array(total * 3); let o = 0;
  gs.forEach((g, i) => {
    const a = g.attributes.position.array, n = g.attributes.position.count; pos.set(a, o * 3);
    for (let k = 0; k < n; k++) { const c = partes[i].c(a[k * 3], a[k * 3 + 1], a[k * 3 + 2]); col[(o + k) * 3] = c.r; col[(o + k) * 3 + 1] = c.g; col[(o + k) * 3 + 2] = c.b; }
    o += n; g.dispose();
  });
  const geo = new T.BufferGeometry(); geo.setAttribute("position", new T.BufferAttribute(pos, 3)); geo.setAttribute("color", new T.BufferAttribute(col, 3)); geo.computeVertexNormals(); return geo;
}
function modeloArbol(esp, semi) {
  const E = ESPECIES[esp] || ESPECIES.aguacate, r = semilla(semi * 7919 + 13), partes = [], marron = new T.Color("#5a4632"), tmp = new T.Color();
  const [th, tr] = E.tronco, ymin = E.cy - E.ry, ymax = E.cy + E.ry + E.tam[1];
  // copa: racimos de hojas repartidos en un elipsoide hueco
  const centros = [];
  for (let i = 0; i < E.n; i++) {
    const a = r() * Math.PI * 2, rad = E.rx * (0.45 + 0.55 * Math.sqrt(r())), t = (r() * 2 - 1), y = E.cy + E.ry * t * Math.sqrt(Math.max(0, 1 - (rad / E.rx) ** 2 * 0.6));
    centros.push([Math.cos(a) * rad, y, Math.sin(a) * rad, E.tam[0] + r() * (E.tam[1] - E.tam[0])]);
  }
  centros.forEach(([x, y, z, s], i) => {
    const g = new T.IcosahedronGeometry(1, 1).toNonIndexed(), p = g.attributes.position;
    for (let k = 0; k < p.count; k++) { const f = 1 + 0.32 * (hash3(p.getX(k), p.getY(k), p.getZ(k), i + semi) - 0.5) * 2; p.setXYZ(k, p.getX(k) * f, p.getY(k) * f, p.getZ(k) * f); }
    const base = new T.Color(E.pal[Math.floor(r() * E.pal.length)]);
    _e.set(0, r() * 6.28, 0); _q.setFromEuler(_e); _m.compose(_v.set(x, y, z), _q, _s.set(s * 1.15, s * 0.82, s * 1.15));
    partes.push({ g, m: _m.clone(), c: (vx, vy) => { const alto = clamp((vy - ymin) / (ymax - ymin), 0, 1); return tmp.copy(base).multiplyScalar(0.55 + 0.6 * alto).clone(); } });
  });
  // tronco y ramas hasta los racimos más altos
  const cil = (a, b, r0, r1) => {
    const d = new T.Vector3().subVectors(b, a), len = d.length(), g = new T.CylinderGeometry(r1, r0, len, 5, 1);
    _q.setFromUnitVectors(_up, d.normalize()); _m.compose(new T.Vector3().addVectors(a, b).multiplyScalar(0.5), _q, new T.Vector3(1, 1, 1));
    partes.push({ g, m: _m.clone(), c: (vx, vy) => tmp.copy(marron).multiplyScalar(0.7 + 0.3 * clamp(vy / Math.max(0.1, th), 0, 1)).clone() });
  };
  const lean = (r() - 0.5) * 0.35 * (E.torcido ? 3 : 1), cima = new T.Vector3(lean, th, (r() - 0.5) * 0.3);
  cil(new T.Vector3(0, -0.2, 0), cima, tr, tr * 0.7);
  const altos = centros.slice().sort((a, b) => b[1] - a[1]).slice(0, E.ramas);
  altos.forEach((c, i) => { const a = new T.Vector3(c[0] * 0.15, th * (0.8 + 0.2 * (i / E.ramas)), c[2] * 0.15), b = new T.Vector3(c[0] * 0.7, c[1] * 0.85, c[2] * 0.7); cil(cima.clone().lerp(a, 0.5), b, tr * 0.5, tr * 0.18); });
  return fusionar(partes);
}

let arboles = [];
function sembrar() {
  arboles.forEach((o) => { isla.remove(o); o.geometry.dispose(); o.material.dispose(); }); arboles = [];
  const lista = S.esc.arboles, esp = S.esc.cultivo in ESPECIES ? S.esc.cultivo : "aguacate";
  if (!lista.length) return;
  const V = 3, grupos = Array.from({ length: V }, () => []);
  lista.slice(0, 3500).forEach((a, i) => grupos[i % V].push(a));
  const E = ESPECIES[esp], mat = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.92, metalness: 0 }), c = new T.Color(), r = semilla(31);
  grupos.forEach((g, vi) => {
    if (!g.length) return;
    const m = new T.InstancedMesh(modeloArbol(esp, vi + 1), mat, g.length);
    g.forEach(([x, z, rad, conf], i) => {
      const s = clamp(rad / (E.rx + E.tam[1]), 0.3, 1.4) * (0.94 + r() * 0.12); // la copa 3D mide lo que la copa de la foto
      _e.set(0, r() * 6.28, 0); _q.setFromEuler(_e);
      m.setMatrixAt(i, _m.compose(_v.set(x, alturaEn(x, z) - 0.25, z), _q, _s.set(s, s * (0.9 + r() * 0.2), s)));
      m.setColorAt(i, c.setScalar(0.86 + 0.28 * r()));
    });
    m.castShadow = true; m.receiveShadow = true; m.userData.pos = g; m.visible = S.capas.arboles; isla.add(m); arboles.push(m);
  });
}

/* ───────── sensores ───────── */
let pines = [];
function colocarSensores() {
  pines.forEach((p) => { isla.remove(p.g); p.g.traverse((o) => { if (o.geometry) o.geometry.dispose(); if (o.material) o.material.dispose(); }); p.et.remove(); }); pines = [];
  const k = Math.max(1, S.R / 70);
  S.sensores.forEach((s) => {
    const col = new T.Color(COLOR[s.estado]), g = new T.Group(), y = alturaEn(s.x, s.z);
    const palo = new T.Mesh(new T.CylinderGeometry(0.14 * k, 0.14 * k, 10 * k, 8), new T.MeshStandardMaterial({ color: "#263b2c" })); palo.position.y = 5 * k; palo.castShadow = true;
    const bola = new T.Mesh(new T.SphereGeometry(1.3 * k, 20, 14), new T.MeshStandardMaterial({ color: col, emissive: col, emissiveIntensity: 0.55 })); bola.position.y = 10.8 * k; bola.userData.id = s.id;
    const aro = new T.Mesh(new T.RingGeometry(2 * k, 2.8 * k, 40), new T.MeshBasicMaterial({ color: col, transparent: true, opacity: 0.75, side: T.DoubleSide, depthWrite: false })); aro.rotation.x = -Math.PI / 2; aro.position.y = 0.25;
    g.add(palo, bola, aro); g.position.set(s.x, y, s.z); isla.add(g);
    const et = document.createElement("div"); et.className = "etq"; et.style.setProperty("--c", COLOR[s.estado]);
    et.innerHTML = `<i></i><span>${esc(s.nombre)}</span><small>${s.valor != null ? esc(num(s.valor)) + " " + esc(s.unidad) : "Sin señal"}</small>`;
    et.onclick = () => elegir(s.id); $("#etiquetas").appendChild(et);
    pines.push({ s, g, bola, aro, et, y, k });
  });
  pines.forEach((p) => (p.g.visible = S.capas.sensores)); $("#etiquetas").style.display = S.capas.sensores ? "" : "none";
}
function elegir(id) {
  S.sel = S.sel === id ? null : id; pines.forEach((p) => p.et.classList.toggle("sel", p.s.id === S.sel));
  const f = $("#ficha"), s = S.sensores.find((x) => x.id === S.sel);
  if (!s) { f.classList.remove("si"); return; }
  const rango = s.rango[0] != null && s.rango[1] != null ? `Lo ideal: de ${num(s.rango[0])} a ${num(s.rango[1])} ${esc(s.unidad)}` : "";
  const hace = s.hace != null ? (s.hace < 2 ? "Ahora mismo" : s.hace < 90 ? `Hace ${s.hace} min` : `Hace ${Math.round(s.hace / 60)} h`) : "";
  f.innerHTML = `<h3><span>${esc(s.nombre)}</span><button class="cerrar" type="button" aria-label="Cerrar">×</button></h3>
    <div class="valor">${s.valor != null ? esc(num(s.valor)) : "—"}<small>${esc(s.unidad)}</small></div>
    <div style="margin-top:6px"><span class="chip e-${s.estado}">${TEXTO_ESTADO[s.estado]}</span></div>
    ${s.sinPos ? `<p>Aún no tiene sitio en la finca.${S.admin ? " Pulsa «Colocar sensores»." : ""}</p>` : ""}${s.tendencia ? `<p>${esc(s.tendencia)}</p>` : ""}${rango ? `<p>${rango}</p>` : ""}${hace ? `<p>${hace}</p>` : ""}`;
  f.querySelector(".cerrar").onclick = () => elegir(S.sel); f.classList.add("si");
}

/* ───────── colocar sensores (solo admin: lo comprueba el servidor) ───────── */
function esAdmin() { return q.get("manage") === "1"; }
let avisoT = 0;
function avisar(t) { aviso(t); clearTimeout(avisoT); avisoT = setTimeout(() => aviso(""), 3500); }
async function ponerSensor(s, x, z) {
  const params = new URLSearchParams({ sensor: s.id, x: String(x), z: String(z) });
  const r = await fetch(API + "/parcels/" + encodeURIComponent(ID) + "/gemelo/colocar?" + params, { method: "POST", cache: "no-store" });
  if (!r.ok) { let d = ""; try { d = (await r.json()).detail; } catch (e) { /* sin cuerpo */ } return avisar(r.status === 403 ? "Solo un administrador puede colocar sensores" : typeof d === "string" && d ? d : "No se pudo guardar la posición"); }
  const [nx, nz] = (await r.json()).posicion, p = pines.find((o) => o.s === s);
  s.x = nx; s.z = nz; s.sinPos = false; p.y = alturaEn(nx, nz); p.g.position.set(nx, p.y, nz);
  refrescarTextura(); elegir(s.id); elegir(s.id); avisar("Sensor colocado");
}

/* ───────── el tiempo del día ───────── */
let clima = { tipo: "sol", nubes: [], lluvia: null, nieve: null, flash: 0 };
function tipoTiempo(c) {
  if (c == null) return "sol"; if (c <= 1) return "sol"; if (c === 2) return "sol_nube"; if (c === 3) return "nube"; if (c === 45 || c === 48) return "niebla";
  if ((c >= 51 && c <= 67) || (c >= 80 && c <= 82)) return "lluvia"; if ((c >= 71 && c <= 77) || c === 85 || c === 86) return "nieve"; if (c >= 95) return "tormenta"; return "nube";
}
function nubeTextura() {
  const c = document.createElement("canvas"); c.width = c.height = 128; const g = c.getContext("2d");
  const gr = g.createRadialGradient(64, 64, 4, 64, 64, 62); gr.addColorStop(0, "rgba(255,255,255,.95)"); gr.addColorStop(0.55, "rgba(255,255,255,.5)"); gr.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = gr; g.fillRect(0, 0, 128, 128); const t = new T.CanvasTexture(c); t.colorSpace = T.SRGBColorSpace; return t;
}
function aplicarTiempo() {
  clima.nubes.forEach((n) => { scene.remove(n); n.material.dispose(); }); clima.nubes = [];
  [clima.lluvia, clima.nieve].forEach((o) => { if (o) { scene.remove(o); o.geometry.dispose(); o.material.dispose(); } }); clima.lluvia = clima.nieve = null;
  const activo = S.capas.tiempo, tipo = activo ? tipoTiempo(S.dia && S.dia.codigo) : "sol"; clima.tipo = tipo;
  const ahora = new Date(), hh = q.get("hora") != null ? +q.get("hora") : ahora.getHours() + ahora.getMinutes() / 60;
  const a = Math.PI * (hh - 6.5) / 13.5, dia = a > 0 && a < Math.PI, e = Math.sin(a);
  clima.noche = !dia;
  const tapado = { sol: 0, sol_nube: 0.25, nube: 0.6, niebla: 0.55, lluvia: 0.7, tormenta: 0.85, nieve: 0.55 }[tipo];
  // luz de tarde, cálida y rasante, con sombras largas como en la maqueta de la landing
  const D = S.H * 2;
  if (dia) { luzSol.position.set(Math.cos(a) * D, (0.25 + 0.75 * e) * D, -0.3 * D); luzSol.intensity = (2.6 + 2.0 * e) * (1 - tapado * 0.75); luzSol.color.set(e < 0.35 ? "#ffb877" : "#ffe9c4"); luzCielo.intensity = 0.8 + 0.5 * e; luzCielo.color.set("#cfe3f0"); }
  else { luzSol.position.set(0.4 * D, 0.9 * D, 0.2 * D); luzSol.intensity = 1.9; luzSol.color.set("#b4c3ff"); luzCielo.intensity = 1.5; luzCielo.color.set("#a9b9e0"); }
  luzCielo.groundColor.set(dia ? "#4a3a2a" : "#5a5560"); luzAmb.intensity = dia ? 0.15 : 0.55;
  renderer.toneMappingExposure = dia ? 0.9 + 0.25 * e : 1.15;
  const d = S.dist || S.H;
  scene.fog = tipo === "niebla" ? new T.Fog(new T.Color("#f7f5ed"), d * 0.5, d * 2.4) : null;
  const nNubes = { sol: 0, sol_nube: 5, nube: 12, niebla: 0, lluvia: 12, tormenta: 14, nieve: 10 }[tipo], tx = nubeTextura(), rnd = semilla(11), y0 = alturaEn(0, 0);
  for (let i = 0; i < nNubes; i++) {
    const m = new T.Sprite(new T.SpriteMaterial({ map: tx, transparent: true, depthWrite: false, fog: false, opacity: 0.38, color: { tormenta: "#5d6672", lluvia: "#8a949e", nube: "#aab4b8", nieve: "#b4c0c6" }[tipo] || "#c4ccce" }));
    m.position.set((rnd() - 0.5) * S.H * 2.4, y0 + 260 + rnd() * 120, (rnd() - 0.5) * S.H * 2.4); m.scale.setScalar(200 + rnd() * 180); m.userData.v = 1.2 + rnd() * 2; scene.add(m); clima.nubes.push(m);
  }
  const caja = Math.max(110, S.R * 1.6), alto = 100;
  const crear = (n, largo, color, op, linea) => {
    const pos = new Float32Array(n * (linea ? 6 : 3)), r = semilla(5);
    for (let i = 0; i < n; i++) { const x = (r() - 0.5) * caja * 2, y = r() * alto, z = (r() - 0.5) * caja * 2; if (linea) pos.set([x, y, z, x, y + largo, z], i * 6); else pos.set([x, y, z], i * 3); }
    const geo = new T.BufferGeometry(); geo.setAttribute("position", new T.BufferAttribute(pos, 3));
    const o = linea ? new T.LineSegments(geo, new T.LineBasicMaterial({ color, transparent: true, opacity: op, fog: false })) : new T.Points(geo, new T.PointsMaterial({ color, size: 1.1, transparent: true, opacity: op, fog: false }));
    o.userData.alto = alto; return o;
  };
  if (tipo === "lluvia" || tipo === "tormenta") { clima.lluvia = crear(tipo === "tormenta" ? 3600 : 2400, 2.4, "#4f8fbf", 0.6, true); scene.add(clima.lluvia); }
  if (tipo === "nieve") { clima.nieve = crear(2200, 0, "#8fb0c7", 0.95, false); scene.add(clima.nieve); }
  cartelTiempo();
}
const ICONO_T = {
  sol: '<circle cx="14" cy="14" r="5" fill="#e0a526"/><g stroke="#e0a526" stroke-width="2" stroke-linecap="round"><path d="M14 3v3M14 22v3M3 14h3M22 14h3M6.2 6.2l2.1 2.1M19.7 19.7l2.1 2.1M6.2 21.8l2.1-2.1M19.7 8.3l2.1-2.1"/></g>',
  sol_nube: '<circle cx="10" cy="10" r="4.5" fill="#e0a526"/><path d="M9 21a4.5 4.5 0 0 1 .6-9 6 6 0 0 1 11.4 1.6A3.7 3.7 0 0 1 20.5 21z" fill="#cfd8dc"/>',
  nube: '<path d="M8 21a5 5 0 0 1 .5-10 7 7 0 0 1 13.4 2A4 4 0 0 1 21.5 21z" fill="#aab5bb"/>',
  niebla: '<g stroke="#9aa6ab" stroke-width="2.4" stroke-linecap="round"><path d="M5 10h18M3 15h22M7 20h16"/></g>',
  lluvia: '<path d="M8 15a5 5 0 0 1 .5-10 7 7 0 0 1 13.4 2A4 4 0 0 1 21.5 15z" fill="#8f9ba3"/><g stroke="#4f95c4" stroke-width="2" stroke-linecap="round"><path d="M9 18l-1.5 4M14 18l-1.5 4M19 18l-1.5 4"/></g>',
  tormenta: '<path d="M8 14a5 5 0 0 1 .5-10 7 7 0 0 1 13.4 2A4 4 0 0 1 21.5 14z" fill="#6f7a84"/><path d="M15 15l-4 6h3l-1 5 5-7h-3z" fill="#e0a526"/>',
  nieve: '<path d="M8 15a5 5 0 0 1 .5-10 7 7 0 0 1 13.4 2A4 4 0 0 1 21.5 15z" fill="#b6c2c9"/><g fill="#7aa6c4"><circle cx="9" cy="20" r="1.6"/><circle cx="14" cy="22" r="1.6"/><circle cx="19" cy="20" r="1.6"/></g>',
};
function cartelTiempo() {
  const el = $("#tiempo"), d = S.dia; el.hidden = !(S.capas.tiempo && d); if (!d) return;
  el.innerHTML = `<svg viewBox="0 0 28 28" aria-hidden="true">${ICONO_T[tipoTiempo(d.codigo)]}</svg><div><b>${d.temp_max != null ? Math.round(d.temp_max) + "°" : "—"}${d.temp_min != null ? ` <span>/ ${Math.round(d.temp_min)}°</span>` : ""}</b><span>${esc(d.descripcion)}${d.prob_lluvia != null ? " · lluvia " + d.prob_lluvia + " %" : ""}</span></div>`;
}
function cartelRiego() {
  const el = $("#riego"), r = S.riego; el.hidden = !(S.capas.riego && r); if (!r) return;
  const tono = { regar: "e-vigilar", no_regar: "e-ok", esperar_lluvia: "e-sin_datos", sin_ubicacion: "e-sin_datos" }[r.decision] || "e-sin_datos";
  el.innerHTML = `<h2>${esc(r.titulo)} <span class="chip ${tono}">${{ regar: "Regar", no_regar: "No regar", esperar_lluvia: "Esperar lluvia" }[r.decision] || "Riego"}</span></h2><p>${esc(r.detalle)}</p>
    ${r.mm ? `<span class="dato">${num(r.mm)} mm</span>` : ""}${r.litros_total ? `<span class="dato">${num(r.litros_total, 0)} l en total</span>` : ""}${r.humedad_suelo != null ? `<span class="dato">Suelo ${num(r.humedad_suelo, 0)} %</span>` : ""}`;
}

/* ───────── escena ───────── */
async function montar(ortofoto) {
  const lienzo = $("#lienzo"), esc = S.esc;
  lienzo.addEventListener("webglcontextlost", (event) => {
    event.preventDefault();
    sinGemelo("El visor 3D perdió la conexión gráfica", "Puedes volver a abrir la escena.", true);
  }, { once: true });
  S.H = esc.mitad_m; S.N = esc.malla; S.poly = esc.poligono; S.h = decodificarAlturas(esc.alturas, S.N);
  S.R = Math.max(30, ...S.poly.map(([x, z]) => Math.hypot(x, z)));
  S.hRef = S.h[(S.N / 2) * (S.N + 1) + S.N / 2]; S.dist = Math.max(220, S.R * 2.6 + S.H * 0.5);
  renderer = new T.WebGLRenderer({ canvas: lienzo, antialias: !LIGERO, alpha: true, powerPreference: LIGERO ? "low-power" : "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, LIGERO ? 1 : 1.5)); renderer.setClearColor(0x000000, 0);
  renderer.shadowMap.enabled = !LIGERO; renderer.shadowMap.type = T.PCFSoftShadowMap; renderer.toneMapping = T.ACESFilmicToneMapping;
  scene = new T.Scene(); cam = new T.PerspectiveCamera(38, 1, 3, S.H * 12);
  luzSol = new T.DirectionalLight("#ffffff", 3); luzSol.castShadow = true; luzSol.shadow.mapSize.set(1024, 1024);
  const sh = luzSol.shadow.camera, ext = S.R * 1.5 + 40; sh.left = -ext; sh.right = ext; sh.top = ext; sh.bottom = -ext; sh.near = 10; sh.far = S.H * 6; luzSol.shadow.bias = -0.0005; luzSol.shadow.normalBias = 0.6;
  luzCielo = new T.HemisphereLight("#cfe3f0", "#4a3a2a", 1); luzAmb = new T.AmbientLight("#ffffff", 0.15);
  scene.add(luzSol, luzSol.target, luzCielo, luzAmb);

  const TS = Math.min(LIGERO ? 1024 : 2048, renderer.capabilities.maxTextureSize);
  lienzoTex = Object.assign(document.createElement("canvas"), { width: TS, height: TS });
  fotoBase = ortofoto; construirIsla(); textoCapas(ortofoto); URL.revokeObjectURL(ortofoto.src);
  luzSol.target.position.set(0, alturaEn(0, 0), 0);
  // sombra suave bajo la maqueta, para que se note que flota
  const sc = document.createElement("canvas"); sc.width = sc.height = 128; const sg = sc.getContext("2d"), gr = sg.createRadialGradient(64, 64, 0, 64, 64, 64);
  gr.addColorStop(0, "rgba(38,59,44,.34)"); gr.addColorStop(0.55, "rgba(38,59,44,.12)"); gr.addColorStop(1, "rgba(0,0,0,0)"); sg.fillStyle = gr; sg.fillRect(0, 0, 128, 128);
  sombraSuelo = new T.Mesh(new T.PlaneGeometry(S.H * 3.4, S.H * 3.4), new T.MeshBasicMaterial({ map: new T.CanvasTexture(sc), transparent: true, depthWrite: false, fog: false }));
  sombraSuelo.rotation.x = -Math.PI / 2; sombraSuelo.position.y = S.base - S.H * 0.55; scene.add(sombraSuelo);

  sembrar(); colocarSensores(); aplicarTiempo(); cartelRiego();
  if (!S.esc.arboles.length && S.esc.marco_m) aviso("No se han encontrado árboles en la foto dentro del contorno");

  controles = new OrbitControls(cam, lienzo);
  controles.enableDamping = !REDUCIDO; controles.dampingFactor = 0.08; controles.minDistance = 12; controles.maxDistance = S.H * 3.4; controles.maxPolarAngle = Math.PI * 0.47;
  controles.target.set(0, alturaEn(0, 0) + 2, 0); controles.autoRotateSpeed = 0.5; controles.zoomSpeed = 0.9;
  controles.autoRotate = false; $("#b-girar").setAttribute("aria-pressed", controles.autoRotate);
  controles.addEventListener("start", () => {
    cancelarAcercamiento();
    controles.autoRotate = false;
    $("#b-girar").setAttribute("aria-pressed", "false");
  });
  $("#mandos").addEventListener("pointerdown", cancelarAcercamiento);
  vistaInicial(false, false, true);
  addEventListener("resize", ajustar);
  if (typeof ResizeObserver === "function") new ResizeObserver(ajustar).observe($("#app"));
  ajustar();
  // Se ve la maqueta entera un momento (para situarse) y se acerca sola a la finca
  if (REDUCIDO) vistaInicial(false);
  else acercamientoInicial = setTimeout(() => vistaInicial(true), 450);
  let t0 = performance.now(), movio = false, abajo = null;
  lienzo.addEventListener("pointerdown", (e) => { abajo = [e.clientX, e.clientY]; movio = false; });
  lienzo.addEventListener("pointermove", (e) => { if (abajo && Math.hypot(e.clientX - abajo[0], e.clientY - abajo[1]) > 5) movio = true; });
  lienzo.addEventListener("pointerup", (e) => { if (!movio && abajo) tocar(e); abajo = null; });
  const rr = new T.Raycaster(), pt = new T.Vector2();
  function tocar(e) {
    const r = lienzo.getBoundingClientRect(); pt.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); rr.setFromCamera(pt, cam);
    const hit = rr.intersectObjects(pines.filter((p) => p.g.visible).map((p) => p.bola), false)[0];
    if (hit) return elegir(hit.object.userData.id);
    const sel = S.colocando && S.sensores.find((x) => x.id === S.sel);
    if (sel) { const suelo = rr.intersectObject(malla, false)[0]; if (suelo) return ponerSensor(sel, suelo.point.x, suelo.point.z); }
    else if (S.colocando) return avisar("Toca primero un sensor");
    if (S.sel) elegir(S.sel);
  }
  S.admin = esAdmin(); $("#b-colocar").hidden = !S.admin;
  progreso(1); setTimeout(() => $("#carga").classList.add("fuera"), 150);
  window.__gemelo = { S, pines, cam, controles, scene, renderer, arboles: () => arboles };
  const v = new T.Vector3();
  (function bucle(t) {
    requestAnimationFrame(bucle); const dt = Math.min(0.05, (t - t0) / 1000); t0 = t;
    // la maqueta flota: sube y baja despacio
    const b = REDUCIDO ? 0 : Math.sin(t / 1900) * S.H * 0.004; isla.position.y = b; sombraSuelo.material.opacity = 0.9 - b / (S.H * 0.02) * 0.1;
    controles.update(); limitarObjetivo();
    pines.forEach((p, i) => {
      if (p.s.estado === "alerta" && !REDUCIDO) { const k = 1 + 0.25 * Math.sin(t / 260 + i); p.aro.scale.setScalar(k); p.aro.material.opacity = 0.75 - 0.35 * Math.abs(Math.sin(t / 260 + i)); }
      if (p.g.visible) { v.set(p.s.x, p.y + b + 12.8 * p.k, p.s.z).project(cam); const ok = v.z < 1 && v.z > -1; p.et.style.opacity = ok ? 1 : 0; p.et.style.pointerEvents = ok ? "auto" : "none";
        p.et.style.transform = `translate(-50%,-100%) translate(${((v.x + 1) / 2) * lienzo.clientWidth}px,${((1 - v.y) / 2) * lienzo.clientHeight}px)`; }
    });
    if (!REDUCIDO) {
      clima.nubes.forEach((n) => { n.position.x += n.userData.v * dt * 4; if (n.position.x > S.H * 1.3) n.position.x = -S.H * 1.3; });
      [[clima.lluvia, 75], [clima.nieve, 8]].forEach(([o, vel]) => { if (!o) return; const a = o.geometry.attributes.position, al = o.userData.alto, rain = o === clima.lluvia;
        for (let i = 0; i < a.count; i += rain ? 2 : 1) { for (let k = 0; k < (rain ? 2 : 1); k++) { const j = (i + k) * 3; a.array[j + 1] -= vel * dt; if (a.array[j + 1] < 0) a.array[j + 1] += al; } if (!rain) a.array[i * 3] += Math.sin(t / 900 + i) * dt * 2; }
        a.needsUpdate = true; o.position.set(controles.target.x, controles.target.y - 5, controles.target.z); });
      if (clima.tipo === "tormenta") { clima.flash -= dt; if (clima.flash < -6 - Math.random() * 6) clima.flash = 0.18; luzAmb.intensity = (clima.noche ? 0.55 : 0.15) + Math.max(0, clima.flash) * 9; }
    }
    renderer.render(scene, cam);
  })(t0);
}
function limitarObjetivo() {
  const t = controles.target, m = S.H * 0.8; t.x = clamp(t.x, -m, m); t.z = clamp(t.z, -m, m);
  // que la cámara nunca se meta bajo una montaña
  const c = cam.position; if (Math.abs(c.x) < S.H && Math.abs(c.z) < S.H) { const suelo = alturaEn(c.x, c.z) + 6; if (c.y < suelo) c.y = suelo; }
}
// Desde qué lado mirar la finca: el de siempre, salvo que una montaña se interponga entre la cámara y la parcela
function mejorAzimut(d, polar) {
  const y0 = controles.target.y; let mejor = Math.PI * 0.9, peor = Infinity;
  for (let k = 0; k < 16; k++) {
    const az = Math.PI * 0.9 + (k * Math.PI) / 8; let tapa = -Infinity;
    for (let f = 0.15; f <= 1.001; f += 0.07) tapa = Math.max(tapa, alturaEn(Math.sin(polar) * Math.sin(az) * d * f, Math.sin(polar) * Math.cos(az) * d * f) - (y0 + Math.cos(polar) * d * f));
    const coste = Math.max(tapa, -15) + Math.min(k, 16 - k) * 2;
    if (coste < peor) { peor = coste; mejor = az; }
  }
  return mejor;
}
// Distancia a la que la finca llena casi toda la pantalla (con el ancho y alto reales del visor)
function distCerca() {
  const v = (cam.fov * Math.PI) / 360, h = Math.atan(Math.tan(v) * cam.aspect);
  return Math.min(S.dist, Math.max(60, (S.R * 1.15) / Math.tan(Math.min(v, h))));
}
let acercamientoInicial, camaraAnimada;
function cancelarAcercamiento() {
  clearTimeout(acercamientoInicial);
  cancelAnimationFrame(camaraAnimada);
}
function vistaInicial(animar, aerea, general) {
  cancelarAcercamiento();
  const d = general ? S.H * 3.3 : distCerca(), polar = aerea ? 0.05 : general ? 0.95 : 0.9, az = aerea ? Math.PI * 0.9 : mejorAzimut(d, polar);
  const dest = new T.Vector3(Math.sin(polar) * Math.sin(az) * d, Math.cos(polar) * d, Math.sin(polar) * Math.cos(az) * d).add(controles.target);
  if (!animar || REDUCIDO) { cam.position.copy(dest); controles.update(); return; }
  const ini = cam.position.clone(), t0 = performance.now();
  (function paso(t) { const k = Math.min(1, (t - t0) / 800), e = 1 - Math.pow(1 - k, 3); cam.position.lerpVectors(ini, dest, e); controles.update(); if (k < 1) camaraAnimada = requestAnimationFrame(paso); })(t0);
}
function ajustar() { const a = $("#app"), w = a.clientWidth, h = a.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); }

/* ───────── mandos ───────── */
document.querySelectorAll("[data-capa]").forEach((b) => b.addEventListener("click", () => {
  const c = b.dataset.capa; S.capas[c] = !S.capas[c]; b.setAttribute("aria-pressed", S.capas[c]);
  if (c === "sensores") { pines.forEach((p) => (p.g.visible = S.capas.sensores)); $("#etiquetas").style.display = S.capas.sensores ? "" : "none"; if (!S.capas.sensores && S.sel) elegir(S.sel); }
  if (c === "arboles") arboles.forEach((o) => (o.visible = S.capas.arboles));
  if (c === "riego") { cartelRiego(); refrescarTextura(); }
  if (c === "tiempo") aplicarTiempo();
}));
function refrescarTextura() { if (fotoBase) textoCapas(fotoBase); }
const botonCapas = $("#b-capas");
const panelCapas = $("#panel-capas");
function mostrarCapas(visible) {
  panelCapas.hidden = !visible;
  botonCapas.setAttribute("aria-expanded", String(visible));
}
botonCapas.addEventListener("click", () => mostrarCapas(panelCapas.hidden));
$("#lienzo").addEventListener("pointerdown", () => mostrarCapas(false));
$("#vista").addEventListener("change", (event) => {
  const view = event.target.value;
  mostrarCapas(false);
  vistaInicial(true, view === "aerea", view === "general");
  event.target.value = "";
});
$("#b-colocar").addEventListener("click", (e) => {
  S.colocando = !S.colocando; e.target.setAttribute("aria-pressed", S.colocando); $("#lienzo").style.cursor = S.colocando ? "crosshair" : "";
  avisar(S.colocando ? "Toca un sensor y luego el sitio del terreno donde está" : "");
});
$("#b-girar").addEventListener("click", (e) => { controles.autoRotate = !controles.autoRotate; e.target.setAttribute("aria-pressed", controles.autoRotate); });
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!panelCapas.hidden) {
    mostrarCapas(false);
    botonCapas.focus();
  } else if (S.sel) elegir(S.sel);
});
