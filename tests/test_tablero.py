# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pruebas de lo que pinta la interfaz (agrotech/datos.py), sin arrancar Reflex."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session

from agrotech import datos
from backend import services, texto
from backend.models import Sensor


def lectura(session, sensor_id, valor, horas_atras=0.0):
    sensor = session.get(Sensor, sensor_id)
    t = datetime.now(timezone.utc) - timedelta(hours=horas_atras)
    services.add_reading(session, sensor, valor, timestamp=t)


@pytest.fixture()
def session(engine):
    with Session(engine) as s:
        yield s


def test_sin_lecturas_todo_sin_datos(session):
    t = datos.tablero(session)
    assert [p["nombre"] for p in t["parcelas"]] == [
        "Olivar", "Almendros", "Aguacates", "Maíz", "Tierra labrada", "Finca del sur",
    ]
    assert t["n_sin_datos"] == 18 and t["n_ok"] == 0 and t["avisos"] == []
    tarjeta = t["parcelas"][0]["sensores"][0]
    assert tarjeta["estado_texto"] == "Sin datos" and tarjeta["svg"] == ""


def test_orden_y_textos_de_la_tarjeta(session):
    for h, v in [(5.5, 40), (3, 37), (0.2, 34)]:
        lectura(session, "hs001", v, h)
    lectura(session, "t001", 24.14, 0.1)
    p = datos.tablero(session)["parcelas"][0]
    # Humedad, temperatura y luz, en ese orden.
    assert [s["id"] for s in p["sensores"]] == ["hs001", "t001", "l001"]
    hs, t1, luz = p["sensores"]
    assert (hs["valor"], hs["unidad"], hs["estado"]) == ("34", "%", "ok")
    assert hs["estado_texto"] == "En su punto" and hs["eje_rango"] == "Tempero, 30–60 %"
    assert hs["tendencia"] == "Baja 6 puntos en las últimas 6 horas"
    assert hs["etiqueta"] == "SENSOR HS001 · OLIVAR" and "<svg" in hs["svg"]
    assert (t1["valor"], t1["unidad"]) == ("24,1", "ºC")
    assert luz["estado"] == "sin_datos"


def test_estados_y_palabra_de_alerta(session):
    lectura(session, "hs006", 16)   # Finca del sur, seca
    lectura(session, "hs005", 74)   # Tierra labrada, encharcada
    lectura(session, "t003", 32)    # Aguacates, vigilar
    lectura(session, "t001", 24)
    t = datos.tablero(session)
    por_id = {s["id"]: s for p in t["parcelas"] for s in p["sensores"]}
    assert (por_id["hs006"]["estado"], por_id["hs006"]["estado_texto"]) == ("alerta", "Seco")
    assert (por_id["hs005"]["estado"], por_id["hs005"]["estado_texto"]) == ("alerta", "Encharcado")
    assert (por_id["t003"]["estado"], por_id["t003"]["estado_texto"]) == ("vigilar", "Vigilar")
    assert (t["n_alerta"], t["n_vigilar"], t["n_ok"]) == (2, 1, 1)
    # El estado de la parcela es el peor de sus sensores.
    estados = {p["nombre"]: p["estado"] for p in t["parcelas"]}
    assert estados["Finca del sur"] == "alerta" and estados["Aguacates"] == "vigilar"
    assert estados["Olivar"] == "ok" and estados["Maíz"] == "sin_datos"


def test_luz_en_klux_y_sin_franja(session):
    for h, v in [(5, 1000), (0.1, 56100)]:
        lectura(session, "l001", v, h)
    luz = datos.tablero(session)["parcelas"][0]["sensores"][2]
    assert (luz["valor"], luz["unidad"]) == ("56,1", "klux")
    assert luz["tendencia"] == "Sube 55,1 klux en las últimas 6 horas"
    assert luz["eje_rango"] == "" and "tempero" not in luz["svg"]


def test_avisos_abiertos(session):
    lectura(session, "hs006", 16)
    avisos = datos.tablero(session)["avisos"]
    assert len(avisos) == 1
    assert avisos[0]["titulo"] == "Riego recomendado" and avisos[0]["parcela"] == "Finca del sur"
    assert avisos[0]["hace"] == "ahora" and avisos[0]["tipo"] == "LOW"
    assert "Finca del sur · Humedad del suelo al 16 %" in avisos[0]["mensaje"]


def test_hace_y_palabras_de_estado():
    assert texto.hace(10) == "ahora" and texto.hace(300) == "hace 5 min"
    assert texto.hace(7200) == "hace 2 h" and texto.hace(86400) == "hace 1 día"
    assert texto.hace(3 * 86400) == "hace 3 días"
    assert texto.estado_texto("ok", "temperatura") == "En su punto"
    assert texto.estado_texto("alerta", "temperatura", "LOW") == "Helada"
    assert texto.estado_texto("alerta", "raro", "HIGH") == "Alerta"


def test_gestion_filas_para_formularios(session):
    filas = datos.gestion(session)
    assert [f["nombre"] for f in filas][:2] == ["Olivar", "Almendros"]
    olivar = filas[0]
    assert olivar["n_sensores"] == 3 and olivar["area"] == "3.1"
    t001 = next(s for s in olivar["sensores"] if s["id"] == "t001")
    # Números sin ceros de más; los límites que no existen salen vacíos.
    assert (t001["umbral_bajo"], t001["umbral_alto"], t001["rango_bajo"], t001["rango_alto"]) == ("5", "35", "16", "28")
    l001 = next(s for s in olivar["sensores"] if s["id"] == "l001")
    assert l001["umbral_bajo"] == "" and l001["umbral_alto"] == "100000"


def test_historial_de_un_sensor(session):
    assert datos.historial(session, "no-existe")["existe"] is False
    vacio = datos.historial(session, "hs001")
    assert vacio["existe"] and not vacio["hay_datos"] and vacio["svg"] == ""

    for horas, valor in [(30, 40), (29.5, 44), (5, 50), (4.5, 54), (0.5, 46)]:
        lectura(session, "hs001", valor, horas_atras=horas)
    h = datos.historial(session, "hs001", "hour")
    assert h["hay_datos"] and h["svg"].startswith("<svg") and "tempero-h" in h["svg"]
    assert (h["minimo"], h["maximo"], h["lecturas"]) == ("40 %", "54 %", "5")
    assert h["media"] == "47 %"  # (40+44+50+54+46) / 5 = 46,8
    assert h["rango_texto"] == "Tempero, 30 % a 60 %"

    por_dia = datos.historial(session, "hs001", "day")
    assert por_dia["lecturas"] == "5"
    # Un periodo desconocido se trata como "hour".
    assert datos.historial(session, "hs001", "mes")["lecturas"] == "5"


def test_historial_de_luz_en_klux(session):
    lectura(session, "l001", 82000, horas_atras=1)
    h = datos.historial(session, "l001")
    assert h["maximo"] == "82 klux" and h["rango_texto"] == ""


def test_gestion_lleva_la_posicion_al_mapa(session):
    fila = datos.gestion(session)[0]
    assert fila["tiene_posicion"] and fila["lat"] == "36.742"
    assert fila["mapa_query"].startswith("lat=36.742&lon=-3.685&poly=")


def test_gestion_resumen_de_cultivo(session):
    fila = datos.gestion(session)[0]
    assert fila["cultivo"] == "olivo" and fila["suelo"] == "franco_arcilloso" and fila["kc"] == "0.65"
    assert fila["resumen_cultivo"] == "Olivo · Franco arcilloso · kc 0,65"


def test_tarjeta_sin_senal(session):
    lectura(session, "hs001", 34, 2)
    hs = datos.tablero(session)["parcelas"][0]["sensores"][0]
    assert hs["estado_texto"] == "Sin señal"
    assert hs["tendencia"] == "Sin señal hace 2 h"


def test_tablero_con_riego(session, monkeypatch):
    from backend import riego

    riego._cache.clear()
    riego._fallos.clear()
    monkeypatch.setattr(
        riego, "_descargar",
        lambda lat, lon: [riego.DiaPrevision(fecha=f"2026-11-{25 + i}", et0_mm=3, lluvia_mm=0) for i in range(3)],
    )
    lectura(session, "hs001", 10, 0.1)
    t = datos.tablero(session, con_riego=True)
    olivar = t["parcelas"][0]
    assert olivar["riego_titulo"].startswith("Regar hoy · ")
    # Sin pedirlo, el tablero no consulta el tiempo.
    assert datos.tablero(session)["parcelas"][0]["riego_titulo"] == ""


def test_buscador_y_zonas(session):
    from agrotech.estado import Panel

    assert datos.normalizar("  Jaén  Olivar ") == "jaen  olivar"
    t = datos.tablero(session)
    por_nombre = {p["nombre"]: p for p in t["parcelas"]}
    assert por_nombre["Olivar"]["zona"] == "Jaén"
    assert "jaen" in por_nombre["Olivar"]["busqueda"] and "olivo" in por_nombre["Olivar"]["busqueda"]
    assert "aguacate" in por_nombre["Aguacates"]["busqueda"]
    # Lo que hace el buscador: todas las palabras deben estar.
    def buscar(q, zona="todas"):
        palabras = datos.normalizar(q).split()
        return [
            p["nombre"] for p in t["parcelas"]
            if (zona == "todas" or p["zona"] == zona) and all(w in p["busqueda"] for w in palabras)
        ]
    assert buscar("jaén") == ["Olivar", "Tierra labrada"]
    assert buscar("granada maiz") == ["Maíz"]
    assert buscar("") == [p["nombre"] for p in t["parcelas"]]
    assert buscar("olivo", zona="Granada") == []


def test_ficha_de_la_parcela(session, monkeypatch):
    from backend import riego, tiempo

    riego._cache.clear(); riego._fallos.clear(); tiempo._cache.clear(); tiempo._fallos.clear()
    monkeypatch.setattr(riego, "_descargar", lambda lat, lon: [riego.DiaPrevision(fecha="2026-12-01", et0_mm=3, lluvia_mm=0)] * 3)
    monkeypatch.setattr(tiempo, "_pedir", lambda p: {"daily": {
        "time": ["2026-12-01", "2026-12-02"], "weather_code": [0, 63],
        "temperature_2m_max": [21.4, 18.0], "temperature_2m_min": [8.0, 9.6],
        "precipitation_sum": [0.0, 6.5], "precipitation_probability_max": [3, 90],
        "et0_fao_evapotranspiration": [3.0, 1.5]}})
    lectura(session, "hs001", 20, 0.1)
    f = datos.ficha(session, 1)
    assert f["existe"] and f["nombre"] == "Olivar" and f["zona"] == "Jaén"
    assert f["cultivo"].startswith("Olivo") and f["tiene_posicion"]
    assert f["riego_titulo"].startswith("Regar hoy") and f["grafica"].endswith("/grafica.html?parcel=1")
    assert [s["id"] for s in f["sensores"]] == ["hs001", "t001", "l001"]
    assert f["hay_tiempo"] and len(f["dias"]) == 2
    assert f["dias"][0] == {"dia": "mar 1", "icono": "sol", "descripcion": "Despejado", "maxima": "21°", "minima": "8°", "lluvia": "Sin lluvia", "prob": "3 %"}
    assert f["dias"][1]["lluvia"] == "6,5 mm" and f["dias"][1]["descripcion"] == "Lluvia"


def test_ficha_sin_tiempo_o_inexistente(session, monkeypatch):
    from backend import riego, tiempo

    riego._cache.clear(); riego._fallos.clear(); tiempo._cache.clear(); tiempo._fallos.clear()
    def caido(*a, **k):
        raise OSError("sin red")
    monkeypatch.setattr(riego, "_descargar", caido)
    monkeypatch.setattr(tiempo, "_pedir", caido)
    f = datos.ficha(session, 2)
    assert f["existe"] and not f["hay_tiempo"] and f["dias"] == []  # la ficha sale igual
    assert datos.ficha(session, 99)["existe"] is False and datos.ficha(session, 0)["existe"] is False


def test_los_recursos_estaticos_no_se_llaman_como_una_ruta():
    """Reflex exporta cada ruta como <ruta>.html y pisaría un recurso con el mismo nombre (da 404 en el iframe)."""
    import re
    from pathlib import Path

    raiz = Path(__file__).resolve().parent.parent
    rutas = set()
    for f in (raiz / "agrotech" / "agrotech.py").read_text().splitlines():
        m = re.search(r'route="/([^"/\[]*)', f)
        if m and m.group(1):
            rutas.add(m.group(1))
    assert {"gestion", "mapa", "avisos"} <= rutas
    # Las copias locales que genera la app (fuera de git, p. ej. assets/entrar.html) no se exportan
    ignorados = {l.strip() for l in (raiz / ".gitignore").read_text().splitlines()}
    choques = [
        p.name
        for p in (raiz / "assets").glob("*.html")
        if p.stem in rutas and f"assets/{p.name}" not in ignorados
    ]
    assert choques == []
