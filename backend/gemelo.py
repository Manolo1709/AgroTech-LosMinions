# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Datos reales para el gemelo digital de una parcela: relieve, foto aérea y copas de los árboles.

Todo sale del Instituto Geográfico Nacional (licencia CC-BY 4.0, hay que citarlo):

  * ortofoto PNOA (WMS, con WMTS de reserva),
  * modelo digital del terreno de 5 m (WCS), que se pide con un margen amplio para que las
    montañas de alrededor, más altas que la finca, también se vean,
  * las copas: en la foto aérea cada árbol es una mancha redondeada, más verde y más oscura que
    lo que la rodea. Se buscan sin entrenar, como hace el detector del gemelo de Demeter
    (https://github.com/MarioHernandezDev/demeter, GPL-3.0, usado con permiso de sus autores).

Las coordenadas que salen de aquí son metros locales: x hacia el este, z hacia el sur, con el origen
en el centro del contorno. La ortofoto, el MDT y las copas se calculan en UTM 30N (EPSG:25830) como
el IGN, así que encajan al píxel; el contorno y los sensores pasan por la misma conversión.
"""

from __future__ import annotations

import base64
import hashlib
import io
import logging
import math
import threading
from pathlib import Path
from typing import Callable, Optional

import httpx
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from backend import config

log = logging.getLogger(__name__)

WMS = "https://www.ign.es/wms-inspire/pnoa-ma"
WMTS = (
    "https://www.ign.es/wmts/pnoa-ma?service=WMTS&request=GetTile&version=1.0.0&Format=image/jpeg"
    "&layer=OI.OrthoimageCoverage&style=default&tilematrixset=GoogleMapsCompatible&TileMatrix={z}&TileRow={y}&TileCol={x}"
)
WCS = "https://servicios.idee.es/wcs-inspire/mdt"

PX_COPAS = 0.25  # m/píxel de la foto con la que se buscan los árboles
LADO_COPAS_MAX = 2400  # píxeles de lado como máximo en esa foto
RADIO_MIN_M, RADIO_MAX_M = 0.8, 3.5
UMBRAL_RELATIVO = 0.15  # fracción del percentil 99 de la puntuación dentro de la finca
PESO_BASE = 0.2  # peso de una mancha oscura sin nada de verde frente a una bien verde
VERDOR_SUELO = -0.03  # por debajo (suelo pardo, sombras azuladas) no hay copa
VERDOR_MIN, VERDOR_TOPE = 0.01, 0.05  # el verdor cuenta de 0 a 1 entre estos dos valores: un olivo apagado pesa casi como un aguacate vivo
MAX_COPAS = 6000
TEXTURA_PX = 4096
MALLA = 320  # celdas por lado de la malla del relieve
MARGEN_MIN_M, MARGEN_MAX_M = 320.0, 1000.0

# Marco de plantación (m) de los cultivos con árbol; el resto (maíz, tomate…) no lleva detección de copas.
MARCO_ARBOL = {"aguacate": 7.0, "chirimoyo": 5.0, "mango": 8.0, "olivo": 7.0, "almendro": 6.0}


class ServicioIGN(RuntimeError):
    """El IGN no ha respondido."""


# ----------------------------------------------------------------------------- coordenadas
def ll_to_utm(lat, lon, zone: int = 30):
    """lat, lon (grados) -> E, N en ETRS89 / UTM (GRS80). Vectorizado."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    lat = np.radians(np.asarray(lat, np.float64))
    lon = np.radians(np.asarray(lon, np.float64))
    lon0 = np.radians(zone * 6 - 183)
    n = a / np.sqrt(1 - e2 * np.sin(lat) ** 2)
    t = np.tan(lat) ** 2
    c = ep2 * np.cos(lat) ** 2
    aa = np.cos(lat) * (lon - lon0)
    m = a * (
        (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256) * lat
        - (3 * e2 / 8 + 3 * e2**2 / 32 + 45 * e2**3 / 1024) * np.sin(2 * lat)
        + (15 * e2**2 / 256 + 45 * e2**3 / 1024) * np.sin(4 * lat)
        - (35 * e2**3 / 3072) * np.sin(6 * lat)
    )
    e = k0 * n * (aa + (1 - t + c) * aa**3 / 6 + (5 - 18 * t + t**2 + 72 * c - 58 * ep2) * aa**5 / 120) + 500000
    nn = k0 * (
        m + n * np.tan(lat) * (aa**2 / 2 + (5 - t + 9 * c + 4 * c**2) * aa**4 / 24 + (61 - 58 * t + t**2 + 600 * c - 330 * ep2) * aa**6 / 720)
    )
    return e, nn


def utm_to_ll(e, n, zone: int = 30):
    """UTM (ETRS89/GRS80) -> lat, lon en grados. Vectorizado."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    x = np.asarray(e, np.float64) - 500000.0
    m = np.asarray(n, np.float64) / k0
    mu = m / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    e1 = (1 - np.sqrt(1 - e2)) / (1 + np.sqrt(1 - e2))
    p1 = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * np.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * np.sin(4 * mu)
        + (151 * e1**3 / 96) * np.sin(6 * mu)
        + (1097 * e1**4 / 512) * np.sin(8 * mu)
    )
    s, c, t = np.sin(p1), np.cos(p1), np.tan(p1)
    c1, t1 = ep2 * c**2, t**2
    n1 = a / np.sqrt(1 - e2 * s**2)
    r1 = a * (1 - e2) / (1 - e2 * s**2) ** 1.5
    d = x / (n1 * k0)
    lat = p1 - (n1 * t / r1) * (
        d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * ep2) * d**4 / 24 + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * ep2 - 3 * c1**2) * d**6 / 720
    )
    lon = (d - (1 + 2 * t1 + c1) * d**3 / 6 + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * ep2 + 24 * t1**2) * d**5 / 120) / c
    return np.degrees(lat), (zone * 6 - 183) + np.degrees(lon)


# ----------------------------------------------------------------------------- descargas
_turnos = threading.BoundedSemaphore(2)  # cada cálculo gasta memoria y varios núcleos


def _get(url: str, timeout: float = 90, tries: int = 3) -> bytes:
    ultimo: Exception = RuntimeError("sin intentos")
    for i in range(tries):
        try:
            r = httpx.get(url, timeout=timeout, headers={"User-Agent": "tilth-gemelo"}, follow_redirects=True)
            r.raise_for_status()
            return r.content
        except Exception as e:  # el IGN da 502 sueltos
            ultimo = e
            if i < tries - 1:
                threading.Event().wait(1.2 * (i + 1))
    raise ServicioIGN(f"El IGN no responde: {ultimo}") from ultimo


def _carpeta() -> Path:
    p = Path(config.GEMELO_DIR)
    p.mkdir(parents=True, exist_ok=True)
    return p


def _clave(*partes) -> str:
    return hashlib.sha1("|".join(f"{x:.2f}" if isinstance(x, float) else str(x) for x in partes).encode()).hexdigest()[:20]


def _en_cache(nombre: str, ext: str, calcular: Callable[[], bytes]) -> bytes:
    """Guarda en disco lo descargado: el IGN es lento y la foto de una finca no cambia."""
    ruta = _carpeta() / f"{nombre}.{ext}"
    try:
        if ruta.exists():
            return ruta.read_bytes()
    except OSError:
        pass
    datos = calcular()
    try:
        tmp = ruta.with_suffix(f".{ext}.tmp")
        tmp.write_bytes(datos)
        tmp.replace(ruta)
    except OSError:
        log.warning("No se pudo guardar %s en la caché del gemelo", ruta, exc_info=True)
    return datos


def _wms(x0, y0, x1, y1, w, h) -> np.ndarray:
    url = (
        f"{WMS}?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetMap&LAYERS=OI.OrthoimageCoverage&STYLES="
        f"&CRS=EPSG:25830&BBOX={x0},{y0},{x1},{y1}&WIDTH={w}&HEIGHT={h}&FORMAT=image/jpeg"
    )
    return np.asarray(Image.open(io.BytesIO(_get(url, timeout=40, tries=2))).convert("RGB"), dtype=np.float32) / 255.0


def _wmts(x0, y0, x1, y1, w, h, z: int = 19) -> np.ndarray:
    """Reserva: mosaico de teselas WMTS reproyectado a UTM."""
    from concurrent.futures import ThreadPoolExecutor

    e = x0 + (np.arange(w) + 0.5) * (x1 - x0) / w
    n = y1 - (np.arange(h) + 0.5) * (y1 - y0) / h
    ee, nn = np.meshgrid(e, n)
    lat, lon = utm_to_ll(ee, nn)
    k = 2**z
    gx = (lon + 180) / 360 * k * 256
    gy = (1 - np.log(np.tan(np.radians(lat)) + 1 / np.cos(np.radians(lat))) / np.pi) / 2 * k * 256
    tx0, tx1, ty0, ty1 = int(gx.min() // 256), int(gx.max() // 256), int(gy.min() // 256), int(gy.max() // 256)
    mosaico = np.zeros(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), np.float32)

    def tesela(t):
        tx, ty = t
        im = np.asarray(Image.open(io.BytesIO(_get(WMTS.format(z=z, x=tx, y=ty)))).convert("RGB"), np.float32) / 255
        return tx, ty, im

    with ThreadPoolExecutor(8) as ex:
        for tx, ty, im in ex.map(tesela, [(tx, ty) for ty in range(ty0, ty1 + 1) for tx in range(tx0, tx1 + 1)]):
            mosaico[(ty - ty0) * 256 : (ty - ty0 + 1) * 256, (tx - tx0) * 256 : (tx - tx0 + 1) * 256] = im
    rr, cc = gy - ty0 * 256 - 0.5, gx - tx0 * 256 - 0.5
    return np.stack([ndi.map_coordinates(mosaico[..., c], [rr, cc], order=1, mode="nearest") for c in range(3)], -1)


def ortofoto(x0, y0, x1, y1, ancho: int) -> np.ndarray:
    """Ortofoto PNOA de la caja UTM (norte arriba), ``ancho`` píxeles de lado, float32 0..1.
    Se pide en trozos de 2048 px; si el WMS falla se monta con las teselas WMTS."""
    alto = max(1, round(ancho * (y1 - y0) / (x1 - x0)))
    try:
        trozo = 2048
        out = np.zeros((alto, ancho, 3), np.float32)
        for r0 in range(0, alto, trozo):
            for c0 in range(0, ancho, trozo):
                r1, c1 = min(alto, r0 + trozo), min(ancho, c0 + trozo)
                bx0, bx1 = x0 + (x1 - x0) * c0 / ancho, x0 + (x1 - x0) * c1 / ancho
                by1, by0 = y1 - (y1 - y0) * r0 / alto, y1 - (y1 - y0) * r1 / alto
                out[r0:r1, c0:c1] = _wms(bx0, by0, bx1, by1, c1 - c0, r1 - r0)
        return out
    except Exception:
        log.warning("WMS del IGN sin respuesta, uso las teselas WMTS", exc_info=True)
        return _wmts(x0, y0, x1, y1, ancho, alto)


def _isnum(s: str) -> bool:
    try:
        float(s)
        return True
    except ValueError:
        return False


def mdt(x0, y0, x1, y1):
    """MDT de 5 m del IGN (WCS) que cubre la caja: ``(z, xll, yll, celda)``. Las celdas sin dato se rellenan."""
    x0m, y0m = math.floor(x0 / 5) * 5 - 20, math.floor(y0 / 5) * 5 - 20
    x1m, y1m = math.ceil(x1 / 5) * 5 + 20, math.ceil(y1 / 5) * 5 + 20
    url = (
        f"{WCS}?SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage&CoverageId=Elevacion25830_5"
        f"&SUBSET=x({x0m},{x1m})&SUBSET=y({y0m},{y1m})&FORMAT=application/asc"
    )
    txt = _get(url).decode("latin-1")
    tok = txt[txt.index("ncols") :].split()
    hdr, i = {}, 0
    while not _isnum(tok[i]) and _isnum(tok[i + 1]):
        hdr[tok[i].lower()] = float(tok[i + 1])
        i += 2
    nc, nr = int(hdr["ncols"]), int(hdr["nrows"])
    z = np.array(tok[i : i + nc * nr], dtype=np.float32).reshape(nr, nc)
    z[z < -100] = np.nan
    return _rellenar(z), hdr["xllcorner"], hdr["yllcorner"], hdr["cellsize"]


def _rellenar(z: np.ndarray) -> np.ndarray:
    """Las celdas sin dato (mar, huecos) toman el valor de la más cercana con dato."""
    malo = ~np.isfinite(z)
    if not malo.any():
        return z
    if malo.all():
        return np.zeros_like(z)
    idx = ndi.distance_transform_edt(malo, return_distances=False, return_indices=True)
    return z[tuple(idx)]


# ----------------------------------------------------------------------------- copas de árboles
def puntuacion(img: np.ndarray, px: float = PX_COPAS):
    """Puntuación de "copa" por píxel (>= 0) y radio (m) de la mancha que más responde."""
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    verdor = ndi.gaussian_filter((2 * g - r - b) / (r + g + b + 1e-3), 0.5 / px)
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    radios = np.geomspace(RADIO_MIN_M, RADIO_MAX_M, 5)
    resp = np.stack([(s * s) * ndi.gaussian_laplace(lum, s) for s in ((rad / px) / np.sqrt(2) for rad in radios)])
    mejor = np.argmax(resp, axis=0)
    manchas = np.maximum(0, np.take_along_axis(resp, mejor[None], 0)[0])
    # el verdor pesa, pero una mancha oscura poco verde (olivo apagado, árbol joven) no se descarta del todo
    peso = PESO_BASE + (1 - PESO_BASE) * np.clip((verdor - VERDOR_MIN) / (VERDOR_TOPE - VERDOR_MIN), 0, 1)
    punt = ndi.gaussian_filter(manchas * peso * (verdor > VERDOR_SUELO), 0.6 / px)
    return punt, radios[mejor]


def detectar_copas(img: np.ndarray, mascara: np.ndarray, px: float = PX_COPAS, separacion_m: float = 3.0, sensibilidad: float = 1.0):
    """``[(fila, columna, confianza 0-1, radio m), ...]`` de las copas dentro de ``mascara``, de más a menos seguras."""
    punt, radio = puntuacion(img, px)
    punt = np.where(mascara, punt, 0)
    dentro = punt[mascara]
    if dentro.size == 0:
        return []
    ref = float(np.percentile(dentro, 99))
    if ref <= 0:
        return []
    tam = max(3, int(round(separacion_m / px)) | 1)
    picos = (punt == ndi.maximum_filter(punt, size=tam, mode="constant")) & (punt > UMBRAL_RELATIVO / sensibilidad * ref)
    filas, cols = np.nonzero(picos)
    conf = np.clip(punt[filas, cols] / ref, 0, 1)
    orden = np.argsort(-conf)[:MAX_COPAS]
    return [(int(filas[i]), int(cols[i]), float(conf[i]), float(radio[filas[i], cols[i]])) for i in orden]


# ----------------------------------------------------------------------------- la escena
class Zona:
    """Geometría de una parcela en UTM: contorno, centro y la caja cuadrada de la escena."""

    def __init__(self, contorno_latlon: list[list[float]]):
        p = np.asarray(contorno_latlon, np.float64).reshape(-1, 2)
        e, n = ll_to_utm(p[:, 0], p[:, 1])
        self.e, self.n = np.asarray(e), np.asarray(n)
        self.ec, self.nc = float(self.e.mean()), float(self.n.mean())
        self.radio = float(np.max(np.hypot(self.e - self.ec, self.n - self.nc)))
        self.mitad = float(min(MARGEN_MAX_M, max(MARGEN_MIN_M, self.radio * 1.8 + 200)))

    @property
    def caja(self) -> tuple[float, float, float, float]:
        return (self.ec - self.mitad, self.nc - self.mitad, self.ec + self.mitad, self.nc + self.mitad)

    def local(self, e, n):
        """UTM -> metros locales (x este, z sur)."""
        return np.asarray(e) - self.ec, -(np.asarray(n) - self.nc)

    def poligono(self) -> list[list[float]]:
        x, z = self.local(self.e, self.n)
        return [[round(float(a), 2), round(float(b), 2)] for a, b in zip(x, z)]

    def posicion(self, lat: float, lon: float) -> list[float]:
        e, n = ll_to_utm(lat, lon)
        x, z = self.local(e, n)
        return [round(float(x), 2), round(float(z), 2)]

    def latlon(self, x: float, z: float) -> tuple[float, float]:
        """Metros locales (x este, z sur) -> latitud y longitud: la inversa de ``posicion``."""
        la, lo = utm_to_ll(self.ec + x, self.nc - z)
        return round(float(la), 7), round(float(lo), 7)

    def dentro(self, x: float, z: float) -> bool:
        """Si el punto cae dentro del contorno (en metros locales)."""
        px, pz = self.local(self.e, self.n)
        dentro = False
        j = len(px) - 1
        for i in range(len(px)):
            if (pz[i] > z) != (pz[j] > z) and x < (px[j] - px[i]) * (z - pz[i]) / (pz[j] - pz[i]) + px[i]:
                dentro = not dentro
            j = i
        return dentro


def contorno_de(contorno: Optional[list], lat: Optional[float], lon: Optional[float], lado_m: float = 80.0) -> Optional[list[list[float]]]:
    """El contorno de la parcela o, si solo tiene punto, un cuadrado de ``lado_m`` metros alrededor."""
    if contorno and len(contorno) >= 3:
        return [[float(a), float(b)] for a, b in contorno]
    if lat is None or lon is None:
        return None
    d = lado_m / 2
    dlat, dlon = d / 111132.0, d / (111320.0 * math.cos(math.radians(lat)))
    return [[lat + dlat, lon - dlon], [lat + dlat, lon + dlon], [lat - dlat, lon + dlon], [lat - dlat, lon - dlon]]


def ortofoto_jpeg(zona: Zona, ancho: int = TEXTURA_PX, calidad: int = 86) -> bytes:
    """La foto aérea de toda la caja de la escena: la textura del terreno."""
    ancho = int(max(256, min(ancho, TEXTURA_PX)))

    def hacer() -> bytes:
        with _turnos:
            img = ortofoto(*zona.caja, ancho)
        buf = io.BytesIO()
        Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(buf, "JPEG", quality=calidad)
        return buf.getvalue()

    return _en_cache("orto-" + _clave(*zona.caja, ancho), "jpg", hacer)


def _copas(zona: Zona, separacion_m: float, sensibilidad: float = 1.0):
    """Copas dentro del contorno, en metros locales: ``[[x, z, radio, confianza], ...]``."""
    margen = 5.0
    x0, y0, x1, y1 = zona.e.min() - margen, zona.n.min() - margen, zona.e.max() + margen, zona.n.max() + margen
    px = max(PX_COPAS, max(x1 - x0, y1 - y0) / LADO_COPAS_MAX)
    ancho_foto = max(32, round((x1 - x0) / px))

    def hacer() -> bytes:
        with _turnos:
            img = ortofoto(x0, y0, x1, y1, ancho_foto)
        buf = io.BytesIO()
        Image.fromarray((np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)).save(buf, "JPEG", quality=95)
        return buf.getvalue()

    datos = _en_cache("copas-" + _clave(x0, y0, x1, y1, ancho_foto), "jpg", hacer)
    img = np.asarray(Image.open(io.BytesIO(datos)).convert("RGB"), np.float32) / 255.0
    alto, ancho = img.shape[:2]
    px_x, px_y = (x1 - x0) / ancho, (y1 - y0) / alto
    mask = Image.new("1", (ancho, alto), 0)
    ImageDraw.Draw(mask).polygon([((e - x0) / px_x, (y1 - n) / px_y) for e, n in zip(zona.e, zona.n)], fill=1)
    # metro y medio hacia dentro: una copa partida por la linde no debe dar un árbol dentro
    dentro = ndi.binary_erosion(np.asarray(mask, dtype=bool), iterations=max(2, round(1.5 / px_x)))
    copas = detectar_copas(img, dentro, px_x, separacion_m, sensibilidad)
    out = []
    for f, c, conf, rad in copas:
        x, z = zona.local(x0 + (c + 0.5) * px_x, y1 - (f + 0.5) * px_y)
        out.append([round(float(x), 2), round(float(z), 2), round(rad, 2), round(conf, 3)])
    return out


def _alturas(zona: Zona) -> tuple[np.ndarray, str]:
    """Rejilla de alturas ``(MALLA+1)^2`` de toda la caja, norte arriba, en metros sobre el nivel del mar."""
    x0, y0, x1, y1 = zona.caja

    def hacer() -> bytes:
        with _turnos:
            z, xll, yll, cs = mdt(x0, y0, x1, y1)
        buf = io.BytesIO()
        np.savez_compressed(buf, z=z, xll=xll, yll=yll, cs=cs)
        return buf.getvalue()

    with np.load(io.BytesIO(_en_cache("mdt-" + _clave(x0, y0, x1, y1), "npz", hacer))) as d:
        z, xll, yll, cs = d["z"], float(d["xll"]), float(d["yll"]), float(d["cs"])
    n = MALLA
    e = x0 + (np.arange(n + 1) / n) * (x1 - x0)
    nor = y1 - (np.arange(n + 1) / n) * (y1 - y0)
    cols = (e - xll) / cs - 0.5
    filas = (yll + z.shape[0] * cs - nor) / cs - 0.5
    cc, rr = np.meshgrid(cols, filas)
    return ndi.map_coordinates(z, [rr, cc], order=1, mode="nearest").astype(np.float32), "MDT05 (IGN)"


def escena(contorno_latlon: list[list[float]], cultivo: str = "", sensores: Optional[dict[str, tuple[float, float]]] = None, sensibilidad: float = 1.0) -> dict:
    """Todo lo que el visor 3D necesita de una parcela (ver el docstring del módulo para los ejes)."""
    zona = Zona(contorno_latlon)
    alturas, fuente = _alturas(zona)
    marco = MARCO_ARBOL.get(cultivo)
    copas = _copas(zona, min(4.5, max(2.0, 0.5 * marco)), sensibilidad) if marco else []
    return {
        "mitad_m": round(zona.mitad, 1),
        "malla": MALLA,
        "fuente_relieve": fuente,
        "alturas": base64.b64encode(np.ascontiguousarray(alturas, "<f4").tobytes()).decode("ascii"),
        "altura_min": float(alturas.min()),
        "altura_max": float(alturas.max()),
        "poligono": zona.poligono(),
        "arboles": copas,
        "cultivo": cultivo,
        "marco_m": marco,
        "sensores": {k: zona.posicion(la, lo) for k, (la, lo) in (sensores or {}).items()},
    }

