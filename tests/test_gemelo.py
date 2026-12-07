# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Gemelo digital: coordenadas, detección de copas y escena, sin salir a internet (IGN simulado)."""

import base64

import numpy as np
import pytest

from backend import config, gemelo

LAT, LON = 36.7500, -3.6000


def _contorno(d=60.0):
    dlat, dlon = d / 111132.0, d / (111320.0 * np.cos(np.radians(LAT)))
    return [[LAT + dlat, LON - dlon], [LAT + dlat, LON + dlon], [LAT - dlat, LON + dlon], [LAT - dlat, LON - dlon]]


def _foto(x0, y0, x1, y1, ancho):
    """Suelo claro con copas oscuras y verdes cada 6 m."""
    alto = round(ancho * (y1 - y0) / (x1 - x0))
    px = (x1 - x0) / ancho
    img = np.zeros((alto, ancho, 3), np.float32)
    img[:] = (0.62, 0.56, 0.45)
    e = x0 + (np.arange(ancho) + 0.5) * px
    n = y1 - (np.arange(alto) + 0.5) * px
    ee, nn = np.meshgrid(e, n)
    # copa en cada nudo de una malla de 6 m (distancia al nudo más cercano, sin bucles)
    m = np.hypot(((ee + 3) % 6) - 3, ((nn + 3) % 6) - 3) < 2.2
    img[m] = (0.10, 0.30, 0.10)
    return img


def _mdt(x0, y0, x1, y1):
    """Relieve de prueba: la finca llana a 100 m y una montaña de 600 m al norte."""
    cs = 5.0
    xll, yll = np.floor(x0 / 5) * 5 - 20, np.floor(y0 / 5) * 5 - 20
    nc, nr = int((x1 + 20 - xll) / cs) + 1, int((y1 + 20 - yll) / cs) + 1
    e = xll + (np.arange(nc) + 0.5) * cs
    n = yll + nr * cs - (np.arange(nr) + 0.5) * cs
    ee, nn = np.meshgrid(e, n)
    e0, n0 = gemelo.ll_to_utm(LAT, LON)
    z = 100 + 500 * np.exp(-((ee - float(e0)) ** 2 + (nn - (float(n0) + 280)) ** 2) / (2 * 90**2))
    return z.astype(np.float32), xll, yll, cs


@pytest.fixture()
def ign(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "GEMELO_DIR", str(tmp_path / "cache"))
    peticiones = []

    def ortofoto(x0, y0, x1, y1, ancho):
        peticiones.append(ancho)
        return _foto(x0, y0, x1, y1, ancho)

    monkeypatch.setattr(gemelo, "ortofoto", ortofoto)
    monkeypatch.setattr(gemelo, "mdt", _mdt)
    return peticiones


def test_utm_ida_y_vuelta():
    e, n = gemelo.ll_to_utm(LAT, LON)
    lat, lon = gemelo.utm_to_ll(e, n)
    assert abs(float(lat) - LAT) < 1e-7 and abs(float(lon) - LON) < 1e-7
    # Granada, huso 30: E cerca de 450 000 m, N cerca de 4 1xx 000 m
    e, n = gemelo.ll_to_utm(37.1773, -3.5986)
    assert 440_000 < float(e) < 460_000 and 4_100_000 < float(n) < 4_120_000


def test_detecta_las_copas_donde_estan(ign):
    zona = gemelo.Zona(_contorno())
    copas = gemelo._copas(zona, 3.0)
    assert copas, "no ha encontrado ningún árbol"
    xs = np.array([c[0] for c in copas])
    zs = np.array([c[1] for c in copas])
    # solo los de la finca: los de las fincas vecinas no se modelan, aunque se vean en la foto (±60 m)
    assert np.all(np.abs(xs) < 62) and np.all(np.abs(zs) < 62)
    # y no en un rectángulo relleno: separados al menos 3 m
    d = np.hypot(xs[:, None] - xs[None], zs[:, None] - zs[None]) + np.eye(len(xs)) * 99
    assert d.min() >= 2.9
    # cada copa detectada está en el centro de una de las simuladas (malla de 6 m en UTM)
    e = xs + zona.ec
    n = -zs + zona.nc
    assert np.all(np.hypot(((e + 3) % 6) - 3, ((n + 3) % 6) - 3) < 0.8)
    # y el radio estimado ronda los 2,2 m de las copas simuladas
    assert 1.2 <= np.median([c[2] for c in copas]) <= 3.5


def test_un_olivo_apagado_tambien_cuenta(ign, monkeypatch):
    """Copas gris verdosas (olivos en invierno) sobre un suelo pardo: antes se perdían por poco verdes."""
    def foto(x0, y0, x1, y1, ancho):
        img = _foto(x0, y0, x1, y1, ancho)
        copa = np.all(np.isclose(img, (0.10, 0.30, 0.10)), axis=-1)
        img[copa] = (0.30, 0.31, 0.29)
        return img

    monkeypatch.setattr(gemelo, "ortofoto", foto)
    copas = gemelo._copas(gemelo.Zona(_contorno()), 3.0)
    assert len(copas) > 20, "no ha visto los olivos apagados"


def test_sin_verde_no_hay_arboles(ign, monkeypatch):
    monkeypatch.setattr(gemelo, "ortofoto", lambda x0, y0, x1, y1, ancho: np.full((ancho, ancho, 3), 0.5, np.float32))
    assert gemelo._copas(gemelo.Zona(_contorno()), 3.0) == []


def test_escena_con_la_montana_mas_alta_que_la_finca(ign):
    out = gemelo.escena(_contorno(), "aguacate", {"s1": (LAT, LON)})
    n = out["malla"]
    alt = np.frombuffer(base64.b64decode(out["alturas"]), "<f4").reshape(n + 1, n + 1)
    assert alt.shape == (n + 1, n + 1)
    centro = float(alt[n // 2, n // 2])
    assert abs(centro - 100) < 15
    assert out["altura_max"] > centro + 300  # la montaña se representa
    # la montaña está al norte: en la rejilla, filas de arriba (z negativo)
    assert np.unravel_index(np.argmax(alt), alt.shape)[0] < n // 2
    assert out["arboles"] and len(out["poligono"]) == 4
    assert out["sensores"]["s1"] == [pytest.approx(0, abs=0.5), pytest.approx(0, abs=0.5)]
    assert out["mitad_m"] >= gemelo.MARGEN_MIN_M


def test_cultivo_en_surcos_no_lleva_copas(ign):
    assert gemelo.escena(_contorno(), "maiz")["arboles"] == []


def test_contorno_de_un_punto():
    c = gemelo.contorno_de(None, LAT, LON, 80)
    assert len(c) == 4 and gemelo.contorno_de(None, None, None) is None


def test_la_cache_evita_volver_al_ign(ign):
    z = gemelo.Zona(_contorno())
    a = gemelo.ortofoto_jpeg(z, 512)
    b = gemelo.ortofoto_jpeg(z, 512)
    assert a == b and a[:2] == b"\xff\xd8" and len(ign) == 1


def test_rutas_del_gemelo(client, ign, monkeypatch):
    p = client.get("/api/parcels").json()[0]
    # sin posición -> 409; con posición -> escena y foto
    client.app  # noqa: B018
    monkeypatch.setattr(gemelo, "contorno_de", lambda *a, **k: _contorno())
    r = client.get(f"/api/parcels/{p['id']}/gemelo")
    assert r.status_code == 200, r.text
    assert {"alturas", "poligono", "arboles", "mitad_m", "sensores"} <= set(r.json())
    f = client.get(f"/api/parcels/{p['id']}/gemelo/ortofoto?ancho=512")
    assert f.status_code == 200 and f.headers["content-type"] == "image/jpeg"
    assert client.get("/api/parcels/9999/gemelo").status_code == 404


def test_zona_ida_y_vuelta_y_dentro():
    z = gemelo.Zona(_contorno())
    la, lo = z.latlon(*z.posicion(LAT + 0.0001, LON - 0.0001))
    assert abs(la - (LAT + 0.0001)) < 1e-6 and abs(lo - (LON - 0.0001)) < 1e-6
    assert z.dentro(0, 0) and z.dentro(25, -25) and not z.dentro(80, 0) and not z.dentro(0, -90)


def test_colocar_sensor(client, monkeypatch):
    p = client.get("/api/parcels").json()[0]
    monkeypatch.setattr(gemelo, "contorno_de", lambda *a, **k: _contorno())
    sid = client.get(f"/api/parcels/{p['id']}/sensors").json()[0]["id"]
    url = f"/api/parcels/{p['id']}/gemelo/sensores/{sid}"
    adm = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]}
    tec = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "tecnico", "password": "tecnico123"}).json()["access_token"]}
    assert client.put(url, json={"x": 10, "z": -12}, headers=tec).status_code == 403
    assert client.put(url, json={"x": 400, "z": 0}, headers=adm).status_code == 422
    r = client.put(url, json={"x": 10, "z": -12}, headers=adm)
    assert r.status_code == 200, r.text
    assert r.json()["posicion"] == pytest.approx([10, -12], abs=0.05)
    assert client.put(f"/api/parcels/{p['id']}/gemelo/sensores/nope", json={"x": 0, "z": 0}, headers=adm).status_code == 404


def test_ign_caido_da_502(client, monkeypatch):
    p = client.get("/api/parcels").json()[0]
    monkeypatch.setattr(gemelo, "contorno_de", lambda *a, **k: _contorno())

    def cae(*a, **k):
        raise gemelo.ServicioIGN("sin red")

    monkeypatch.setattr(gemelo, "escena", cae)
    assert client.get(f"/api/parcels/{p['id']}/gemelo").status_code == 502
