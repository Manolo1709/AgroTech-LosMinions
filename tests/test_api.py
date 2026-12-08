# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from datetime import datetime, timedelta, timezone

from backend import texto
from simulator.model import SENSOR_BIAS, SENSOR_PROFILES, simulated_value


def hace(horas: float) -> str:
    t = datetime.now(timezone.utc) - timedelta(hours=horas)
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_ok_y_mal(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["role"] == "admin"
    r = client.post("/api/auth/login", json={"username": "admin", "password": "mal"})
    assert r.status_code == 401


def test_parcelas_y_sensores(client):
    parcels = client.get("/api/parcels").json()
    # Las mismas 6 parcelas que la maqueta de la landing.
    assert [p["name"] for p in parcels] == [
        "Olivar", "Almendros", "Aguacates", "Maíz", "Tierra labrada", "Finca del sur",
    ]
    assert parcels[0]["sensor_count"] == 3 and parcels[0]["area_ha"] == 3.1
    sensors = client.get("/api/parcels/1/sensors").json()
    assert {s["id"] for s in sensors} == {"t001", "hs001", "l001"}
    t = next(s for s in sensors if s["id"] == "t001")
    assert t["unit"] == "ºC" and t["threshold_low"] == 5.0 and t["threshold_high"] == 35.0
    assert t["range_low"] == 16.0 and t["range_high"] == 28.0
    assert client.get("/api/parcels/99/sensors").status_code == 404


def test_post_dato_exige_token(client):
    r = client.post("/api/sensors/t001/data", json={"value": 20})
    assert r.status_code == 401


def test_post_y_get_dato_formato_bases(client, auth):
    r = client.post(
        "/api/sensors/t001/data",
        json={"value": 23.7, "timestamp": "2025-10-10T12:34:56Z", "raw": {"bat": 90}},
        headers=auth,
    )
    assert r.status_code == 201
    assert r.json()["alert"] is None
    data = client.get("/api/sensors/t001/data").json()
    # Mismo formato que el ejemplo de las bases técnicas.
    assert data == [
        {"sensor_id": "t001", "timestamp": "2025-10-10T12:34:56Z", "type": "temperatura", "value": 23.7, "unit": "ºC"}
    ]
    assert client.post("/api/sensors/nope/data", json={"value": 1}, headers=auth).status_code == 404


def test_filtros_from_to_limit(client, auth):
    for i, h in enumerate(range(8, 14)):
        client.post(
            "/api/sensors/hs001/data",
            json={"value": 30 + i, "timestamp": f"2026-11-19T{h:02d}:00:00Z"},
            headers=auth,
        )
    all_rows = client.get("/api/sensors/hs001/data").json()
    assert len(all_rows) == 6
    assert all_rows[0]["timestamp"] == "2026-11-19T13:00:00Z"  # más reciente primero
    rows = client.get(
        "/api/sensors/hs001/data", params={"from": "2026-11-19T09:00:00Z", "to": "2026-11-19T11:00:00Z"}
    ).json()
    assert [r["value"] for r in rows] == [33, 32, 31]
    assert len(client.get("/api/sensors/hs001/data", params={"limit": 2}).json()) == 2


def test_alertas_low_high_y_reconocer(client, auth):
    r = client.post("/api/sensors/t001/data", json={"value": 40}, headers=auth).json()
    assert r["alert"]["type"] == "HIGH" and r["alert"]["parcel_id"] == 1
    assert r["alert"]["title"] == "Temperatura alta"
    # Una segunda lectura alta no duplica la alerta abierta.
    assert client.post("/api/sensors/t001/data", json={"value": 41}, headers=auth).json()["alert"] is None
    r = client.post("/api/sensors/hs001/data", json={"value": 10}, headers=auth).json()
    assert r["alert"]["type"] == "LOW" and r["alert"]["title"] == "Riego recomendado"

    open_alerts = client.get("/api/alerts", params={"acknowledged": False}).json()
    assert len(open_alerts) == 2
    aid = open_alerts[0]["id"]
    assert client.post(f"/api/alerts/{aid}/ack").status_code == 401
    assert client.post(f"/api/alerts/{aid}/ack", headers=auth).json()["acknowledged"] is True
    assert len(client.get("/api/alerts", params={"acknowledged": False}, headers=auth).json()) == 1
    assert len(client.get("/api/alerts", params={"acknowledged": False}).json()) == 2


def test_buscar_avisos_por_titulo_antes_del_limite(client, auth):
    client.post("/api/sensors/hs001/data", json={"value": 10}, headers=auth)
    client.post("/api/sensors/t001/data", json={"value": 40}, headers=auth)
    found = client.get("/api/alerts", params={"q": "RIEGO RECOMENDADO", "limit": 1}, headers=auth)
    assert found.status_code == 200
    assert [row["sensor_id"] for row in found.json()] == ["hs001"]
    percent = client.get("/api/alerts", params={"q": "%"}, headers=auth).json()
    assert [row["sensor_id"] for row in percent] == ["hs001"]

def test_estado_ok_vigilar_alerta(client, auth):
    # Rango bueno de temperatura 16-28 ºC, umbrales de alerta 5-35 ºC.
    casos = {22: "ok", 31: "vigilar", 12: "vigilar", 40: "alerta", 2: "alerta"}
    for valor, esperado in casos.items():
        client.post("/api/sensors/t002/data", json={"value": valor, "timestamp": hace(0.01)}, headers=auth)
        d = client.get("/api/dashboard").json()
        t002 = next(s for p in d["parcels"] for s in p["sensors"] if s["id"] == "t002")
        assert t002["state"] == esperado, valor
    # "vigilar" no crea alerta; "alerta" sí (una por tipo mientras esté abierta).
    tipos = sorted(a["type"] for a in client.get("/api/alerts").json())
    assert tipos == ["HIGH", "LOW"]


def test_dashboard(client, auth):
    client.post("/api/sensors/t001/data", json={"value": 22}, headers=auth)
    client.post("/api/sensors/hs001/data", json={"value": 5}, headers=auth)
    d = client.get("/api/dashboard").json()
    p1 = d["parcels"][0]
    by_id = {s["id"]: s for s in p1["sensors"]}
    assert by_id["t001"]["status"] == "OK" and by_id["t001"]["state"] == "ok"
    assert by_id["t001"]["last"]["value"] == 22
    assert by_id["hs001"]["status"] == "LOW" and by_id["hs001"]["state"] == "alerta"
    assert by_id["hs001"]["range_low"] == 30.0
    assert by_id["l001"]["status"] == "SIN_DATOS" and by_id["l001"]["state"] == "sin_datos"
    assert len(d["open_alerts"]) == 1 and d["open_alerts"][0]["title"] == "Riego recomendado"


def test_tendencia_sube_y_baja(client, auth):
    # Humedad del suelo subiendo 6 puntos en 6 horas.
    for h, v in [(5.5, 40), (4.5, 42), (3.5, 43), (2.5, 44), (1.5, 45), (0.5, 46)]:
        client.post("/api/sensors/hs002/data", json={"value": v, "timestamp": hace(h)}, headers=auth)
    t = client.get("/api/sensors/hs002/trend").json()
    assert t["direction"] == "sube" and t["delta"] == 6
    assert t["text"] == "Sube 6 puntos en las últimas 6 horas"
    assert t["state"] == "ok" and t["range_low"] == 30.0 and t["range_high"] == 60.0
    assert 2 <= len(t["points"]) <= 12
    assert t["points"][0]["value"] < t["points"][-1]["value"]

    # Temperatura bajando 4 ºC.
    for h, v in [(5.5, 26), (0.5, 22)]:
        client.post("/api/sensors/t002/data", json={"value": v, "timestamp": hace(h)}, headers=auth)
    t = client.get("/api/sensors/t002/trend").json()
    assert t["direction"] == "baja" and t["text"] == "Baja 4 ºC en las últimas 6 horas"


def test_tendencia_estable_y_sin_datos(client, auth):
    assert client.get("/api/sensors/l003/trend").json()["direction"] == "sin_datos"
    for h in (5, 3, 1):
        client.post("/api/sensors/hs003/data", json={"value": 45, "timestamp": hace(h)}, headers=auth)
    t = client.get("/api/sensors/hs003/trend").json()
    assert t["direction"] == "estable" and t["text"] == "Estable en las últimas 6 horas"
    assert client.get("/api/sensors/nope/trend").status_code == 404
    assert client.get("/api/sensors/hs003/trend", params={"hours": 0}).status_code == 422


def test_estadisticas_por_hora_y_por_dia(client, auth):
    # Dos lecturas en la misma hora y una en otra hora, sin cruzar el día UTC.
    base = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)
    def f(dt):
        return dt.isoformat().replace("+00:00", "Z")
    for dt, v in [(base + timedelta(minutes=10), 20), (base + timedelta(minutes=40), 24), (base + timedelta(hours=2), 30)]:
        client.post("/api/sensors/t004/data", json={"value": v, "timestamp": f(dt)}, headers=auth)
    ventana = {"from": f(base), "to": f(base + timedelta(hours=5))}

    h = client.get("/api/sensors/t004/stats", params={"interval": "hour", **ventana}).json()
    assert h["count"] == 3 and h["min"] == 20 and h["max"] == 30 and h["avg"] == 24.67
    assert [b["count"] for b in h["buckets"]] == [2, 1]
    assert h["buckets"][0] == {"start": f(base), "count": 2, "avg": 22.0, "min": 20.0, "max": 24.0}

    d = client.get("/api/sensors/t004/stats", params={"interval": "day", **ventana}).json()
    assert len(d["buckets"]) == 1 and d["buckets"][0]["count"] == 3
    assert d["buckets"][0]["start"].endswith("T00:00:00Z")


def test_estadisticas_sin_datos_y_errores(client):
    r = client.get("/api/sensors/t005/stats?interval=day").json()
    assert r["count"] == 0 and r["buckets"] == [] and r["avg"] is None
    assert client.get("/api/sensors/t005/stats?interval=semana").status_code == 422
    assert client.get("/api/sensors/nada/stats").status_code == 404
    largo = {"interval": "hour", "from": "2026-01-01T00:00:00Z", "to": "2026-06-01T00:00:00Z"}
    assert client.get("/api/sensors/t005/stats", params=largo).status_code == 422
    al_reves = {"from": "2026-06-01T00:00:00Z", "to": "2026-01-01T00:00:00Z"}
    assert client.get("/api/sensors/t005/stats", params=al_reves).status_code == 422


def test_aviso_con_parcela_valor_y_tendencia(client, auth):
    # Finca del sur (parcela 6): humedad del suelo cayendo de 31 a 19 %.
    for h, v in [(5.5, 31), (3, 26), (1, 22)]:
        client.post("/api/sensors/hs006/data", json={"value": v, "timestamp": hace(h)}, headers=auth)
    r = client.post("/api/sensors/hs006/data", json={"value": 19, "timestamp": hace(0)}, headers=auth).json()
    assert r["alert"]["title"] == "Riego recomendado"
    assert r["alert"]["message"] == "Finca del sur · Humedad del suelo al 19 % y bajando 12 puntos en 6 h."


def test_websocket_recibe_lecturas(client, auth):
    with client.websocket_connect("/ws/parcels/1") as ws:
        assert ws.receive_json() == {"event": "hello", "parcel_id": 1}
        client.post("/api/sensors/t001/data", json={"value": 50}, headers=auth)
        msg = ws.receive_json()
        assert msg["event"] == "data"
        assert msg["data"]["sensor_id"] == "t001"
        assert msg["alert"]["type"] == "HIGH" and msg["alert"]["title"] == "Temperatura alta"


def test_textos_en_espanol():
    assert texto.fmt(23.4) == "23,4" and texto.fmt(41.0) == "41" and texto.fmt(82000.4) == "82 000"
    assert texto.with_unit(17.9, "%") == "18 %" and texto.with_unit(31.6, "ºC") == "31,6 ºC"
    assert texto.trend_sentence("sube", 1, "%", 6) == "Sube 1 punto en las últimas 6 horas"
    assert texto.alert_title("HIGH", "humedad_suelo") == "Suelo encharcado"
    assert texto.alert_title("LOW", "algo_raro") == "Algo raro baja"


def test_simulador_valores_en_rango():
    t = datetime(2026, 7, 1, 15, 0)
    for kind, p in SENSOR_PROFILES.items():
        v = simulated_value(kind, t)
        assert p["min"] <= v <= p["max"]
    assert simulated_value("luminosidad", datetime(2026, 7, 1, 2, 0)) == 0


def test_simulador_parcelas_con_estados_distintos():
    # La finca del sur está seca y la tierra labrada encharcada, a cualquier hora.
    for hora in (3, 9, 15, 21):
        t = datetime(2026, 7, 1, hora, 0)
        seca = simulated_value("humedad_suelo", t, bias=SENSOR_BIAS["hs006"])
        encharcada = simulated_value("humedad_suelo", t, bias=SENSOR_BIAS["hs005"])
        assert seca < 30 and encharcada > 60


# --- Gestión de parcelas y sensores (solo admin) ---------------------------


def _admin(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_alta_propia_y_gestion_reservada(client, auth):
    assert client.post("/api/parcels", json={"name": "Nueva"}).status_code == 401
    # El técnico está autenticado pero no es admin.
    assert client.post("/api/parcels", json={"name": "Nueva"}, headers=auth).status_code == 201
    assert client.patch("/api/parcels/1", json={"name": "Sin permiso"}, headers=auth).status_code == 403
    assert client.patch("/api/sensors/t001", json={"description": "x"}, headers=auth).status_code == 403
    assert client.delete("/api/parcels/1", headers=auth).status_code == 403


def test_crud_parcelas(client):
    adm = _admin(client)
    r = client.post("/api/parcels", json={"name": "Pitaya", "location": "Almuñécar", "area_ha": 1.5}, headers=adm)
    assert r.status_code == 201 and r.json()["sensor_count"] == 0
    pid = r.json()["id"]
    assert client.post("/api/parcels", json={"name": "pitaya"}, headers=adm).status_code == 409
    assert client.post("/api/parcels", json={"name": ""}, headers=adm).status_code == 422
    r = client.patch(f"/api/parcels/{pid}", json={"area_ha": 2.0}, headers=adm)
    assert r.json()["area_ha"] == 2.0 and r.json()["name"] == "Pitaya"
    assert client.patch("/api/parcels/999", json={"area_ha": 2}, headers=adm).status_code == 404
    assert client.delete(f"/api/parcels/{pid}", headers=adm).status_code == 204
    assert client.get("/api/parcels/%d/sensors" % pid).status_code == 404
    # Una parcela con sensores no se borra.
    assert client.delete("/api/parcels/1", headers=adm).status_code == 409


def test_crud_sensores_y_umbrales(client, auth):
    adm = _admin(client)
    pid = client.post("/api/parcels", json={"name": "Kiwis"}, headers=adm).json()["id"]
    nuevo = {"id": "t900", "parcel_id": pid, "type": "temperatura", "unit": "ºC",
             "threshold_low": 5, "threshold_high": 35, "range_low": 16, "range_high": 28}
    r = client.post("/api/sensors", json=nuevo, headers=adm)
    assert r.status_code == 201 and r.json()["id"] == "t900"
    assert client.post("/api/sensors", json=nuevo, headers=adm).status_code == 409
    assert client.post("/api/sensors", json={**nuevo, "id": "X!"}, headers=adm).status_code == 422
    assert client.post("/api/sensors", json={**nuevo, "id": "t901", "parcel_id": 999}, headers=adm).status_code == 404
    assert client.post("/api/sensors", json={**nuevo, "id": "t902", "threshold_low": 40}, headers=adm).status_code == 422

    # Subir el umbral alto a 25: una lectura de 30 ya es alerta.
    assert client.patch("/api/sensors/t900", json={"threshold_high": 25}, headers=adm).json()["threshold_high"] == 25
    assert client.patch("/api/sensors/t900", json={"threshold_low": 30}, headers=adm).status_code == 422
    request = {"value": 30}
    assert client.post("/api/sensors/t900/data", json=request, headers=auth).status_code == 403
    r = client.post("/api/sensors/t900/data", json=request, headers=adm)
    assert r.json()["alert"]["type"] == "HIGH"
    # Quitar un umbral con null.
    assert client.patch("/api/sensors/t900", json={"threshold_high": None}, headers=adm).json()["threshold_high"] is None

    # Borrar el sensor se lleva lecturas y avisos.
    assert client.delete("/api/sensors/t900", headers=adm).status_code == 204
    assert client.get("/api/sensors/t900/data").status_code == 404
    assert all(a["sensor_id"] != "t900" for a in client.get("/api/alerts").json())
    assert client.delete("/api/sensors/t900", headers=adm).status_code == 404


# --- Posición y contorno de la parcela --------------------------------------

CUADRO = [[36.7340, -3.6900], [36.7340, -3.6880], [36.7330, -3.6880], [36.7330, -3.6900]]


def test_parcela_con_posicion_y_contorno(client):
    adm = _admin(client)
    r = client.post(
        "/api/parcels",
        json={"name": "Con mapa", "lat": 36.7335, "lon": -3.689, "polygon": CUADRO, "area_ha": 1.8},
        headers=adm,
    )
    assert r.status_code == 201
    pid = r.json()["id"]
    assert r.json()["polygon"] == CUADRO and r.json()["lat"] == 36.7335
    listada = next(p for p in client.get("/api/parcels").json() if p["id"] == pid)
    assert listada["polygon"] == CUADRO and listada["lon"] == -3.689
    # El resumen del panel lleva la posición para el tiempo y el riego.
    resumen = next(p for p in client.get("/api/dashboard").json()["parcels"] if p["id"] == pid)
    assert resumen["lat"] == 36.7335 and resumen["lon"] == -3.689

    # Cambiar solo el contorno y luego quitar la posición.
    r = client.patch(f"/api/parcels/{pid}", json={"polygon": CUADRO[:3]}, headers=adm)
    assert len(r.json()["polygon"]) == 3
    r = client.patch(f"/api/parcels/{pid}", json={"lat": None, "lon": None, "polygon": None}, headers=adm)
    assert r.json()["lat"] is None and r.json()["polygon"] is None


def test_posicion_y_contorno_invalidos(client):
    adm = _admin(client)
    base = {"name": "Mala"}
    assert client.post("/api/parcels", json={**base, "lat": 36.7}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={**base, "lat": 95, "lon": 0}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={**base, "polygon": CUADRO[:2]}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={**base, "polygon": [[1, 2], [3, 4, 5], [6, 7]]}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={**base, "polygon": [[99, 0], [1, 1], [2, 2]]}, headers=adm).status_code == 422


def test_base_de_datos_antigua_recibe_las_columnas_nuevas():
    from sqlalchemy import inspect, text
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from backend import db

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with eng.begin() as conn:  # tabla de una versión anterior, sin lat, lon ni polygon
        conn.execute(text("CREATE TABLE parcels (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR NOT NULL, location VARCHAR NOT NULL, area_ha FLOAT)"))
        conn.execute(text("INSERT INTO parcels (id, name, location, area_ha) VALUES (1, 'Vieja', 'x', 2.5)"))
    db.init_db(eng)
    columnas = {c["name"] for c in inspect(eng).get_columns("parcels")}
    assert {"lat", "lon", "polygon"} <= columnas
    with eng.connect() as conn:
        assert conn.execute(text("SELECT name, area_ha, lat FROM parcels")).one() == ("Vieja", 2.5, None)
    db.init_db(eng)  # una segunda vez no hace nada ni falla


# --- Cultivo, suelo y kc (datos para el modelo de riego) --------------------


def test_parcela_datos_agronomicos(client):
    adm = _admin(client)
    sembradas = {p["name"]: p for p in client.get("/api/parcels").json()}
    assert sembradas["Olivar"]["crop"] == "olivo" and sembradas["Olivar"]["kc"] == 0.65
    assert sembradas["Maíz"]["soil_type"] == "franco" and sembradas["Maíz"]["indoor_cover"] is False

    # Sin kc se usa el típico del cultivo; con invernadero se guarda.
    r = client.post("/api/parcels", json={"name": "Tomates", "crop": "tomate", "soil_type": "arcilloso", "indoor_cover": True}, headers=adm)
    assert r.status_code == 201
    assert (r.json()["crop"], r.json()["kc"], r.json()["indoor_cover"]) == ("tomate", 1.15, True)
    pid = r.json()["id"]
    # Por defecto, los mismos valores que pide el modelo: aguacate, franco arenoso, 0,85, sin invernadero.
    d = client.post("/api/parcels", json={"name": "Por defecto"}, headers=adm).json()
    assert (d["crop"], d["soil_type"], d["kc"], d["indoor_cover"]) == ("aguacate", "franco_arenoso", 0.85, False)

    # Cambiar de cultivo sin kc cambia al típico; con kc, se respeta.
    r = client.patch(f"/api/parcels/{pid}", json={"crop": "mango"}, headers=adm).json()
    assert (r["crop"], r["kc"]) == ("mango", 0.85)
    r = client.patch(f"/api/parcels/{pid}", json={"crop": "chirimoyo", "kc": 0.9}, headers=adm).json()
    assert (r["crop"], r["kc"]) == ("chirimoyo", 0.9)
    assert client.patch(f"/api/parcels/{pid}", json={"indoor_cover": False}, headers=adm).json()["indoor_cover"] is False

    # También sale en el resumen del panel.
    resumen = next(p for p in client.get("/api/dashboard").json()["parcels"] if p["id"] == pid)
    assert resumen["crop"] == "chirimoyo" and resumen["kc"] == 0.9


def test_datos_agronomicos_invalidos(client):
    adm = _admin(client)
    assert client.post("/api/parcels", json={"name": "A", "soil_type": "roca"}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={"name": "B", "crop": "Aguacate!"}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={"name": "C", "kc": 5}, headers=adm).status_code == 422
    assert client.post("/api/parcels", json={"name": "D", "kc": 0}, headers=adm).status_code == 422


def test_migracion_con_columnas_obligatorias_con_defecto():
    from sqlalchemy import text
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from backend import db

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE parcels (id INTEGER NOT NULL PRIMARY KEY, name VARCHAR NOT NULL, location VARCHAR NOT NULL, area_ha FLOAT)"))
        conn.execute(text("INSERT INTO parcels (id, name, location) VALUES (1, 'Vieja', 'x')"))
    db.init_db(eng)
    with eng.connect() as conn:
        fila = conn.execute(text("SELECT crop, soil_type, kc, indoor_cover FROM parcels")).one()
    assert fila == ("aguacate", "franco_arenoso", 0.85, 0)


# --- Sensor caído -------------------------------------------------------------


def _lectura_antigua(engine, sensor_id, minutos, valor=40.0):
    from datetime import datetime, timedelta, timezone

    from sqlmodel import Session

    from backend import services
    from backend.models import Sensor

    with Session(engine) as s:
        services.add_reading(
            s, s.get(Sensor, sensor_id), valor,
            timestamp=datetime.now(timezone.utc) - timedelta(minutes=minutos),
        )


def test_sensor_caido_crea_un_solo_aviso(client, engine, auth):
    _lectura_antigua(engine, "hs001", 120)
    _lectura_antigua(engine, "t001", 2, 22.0)  # este sigue activo
    avisos = client.get("/api/alerts?acknowledged=false").json()
    caidos = [a for a in avisos if a["type"] == "CAIDO"]
    assert len(caidos) == 1
    assert caidos[0]["sensor_id"] == "hs001"
    assert caidos[0]["title"] == "Sensor sin señal"
    assert "sin enviar datos hace 2 h" in caidos[0]["message"]
    # Consultar otra vez no duplica el aviso.
    assert len([a for a in client.get("/api/alerts").json() if a["type"] == "CAIDO"]) == 1

    dash = client.get("/api/dashboard").json()
    sensores = {s["id"]: s for p in dash["parcels"] for s in p["sensors"]}
    assert sensores["hs001"]["stale"] is True and sensores["hs001"]["minutes_since"] >= 119
    assert sensores["t001"]["stale"] is False
    assert sensores["l001"]["stale"] is False  # nunca ha enviado: no cuenta


def test_sensor_caido_se_cierra_al_volver_la_senal(client, engine, auth):
    _lectura_antigua(engine, "hs001", 120)
    client.get("/api/alerts")
    r = client.post("/api/sensors/hs001/data", json={"value": 41.0}, headers=auth)
    assert r.status_code == 201
    abiertos = client.get("/api/alerts?acknowledged=false").json()
    assert not [a for a in abiertos if a["type"] == "CAIDO"]


def test_sensor_caido_reconocido_no_se_repite(client, engine, auth):
    _lectura_antigua(engine, "hs001", 120)
    aviso = next(a for a in client.get("/api/alerts").json() if a["type"] == "CAIDO")
    client.post(f"/api/alerts/{aviso['id']}/ack", headers=auth)
    assert not [a for a in client.get("/api/alerts?acknowledged=false", headers=auth).json() if a["type"] == "CAIDO"]


# --- Recomendación de riego -----------------------------------------------------


def _dias(*pares):
    from backend.riego import DiaPrevision

    return [DiaPrevision(fecha=f"2026-11-{25 + i}", et0_mm=et0, lluvia_mm=ll) for i, (et0, ll) in enumerate(pares)]


@pytest.fixture()
def previsiones(monkeypatch):
    """Sustituye la llamada a Open-Meteo y vacía la caché."""
    from backend import riego

    riego._cache.clear()
    riego._fallos.clear()
    caso = {"dias": _dias((3, 0), (3, 0), (3, 0))}

    def falsa(lat, lon):
        if caso["dias"] is None:
            raise OSError("sin red")
        return caso["dias"]

    monkeypatch.setattr(riego, "_descargar", falsa)
    return caso


def _humedad(client, auth, valor):
    assert client.post("/api/sensors/hs001/data", json={"value": valor}, headers=auth).status_code == 201


def test_riego_suelo_seco_manda_regar(client, auth, previsiones):
    _humedad(client, auth, 12)  # por debajo del umbral de alerta
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["decision"] == "regar" and r["titulo"] == "Regar hoy"
    assert r["fuente"] == "open-meteo" and len(r["dias"]) == 3
    # Olivo (kc 0,65), ET0 3 mm/día -> ETc 1,95 mm/día; 3 días = 5,85 mm
    assert r["etc_mm_dia"] == 1.95 and r["mm"] == pytest.approx(5.9, abs=0.1)
    assert r["litros_total"] == pytest.approx(r["mm"] * 3.1 * 10_000, rel=0.01)
    assert r["dosis_maxima_mm"] == 25.0


def test_riego_la_lluvia_lo_cubre(client, auth, previsiones):
    previsiones["dias"] = _dias((3, 12), (3, 4), (3, 0))
    _humedad(client, auth, 45)
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["decision"] == "esperar_lluvia" and r["lluvia_mm"] == pytest.approx(12.8)


def test_riego_invernadero_ignora_la_lluvia(client, engine, auth, previsiones):
    from sqlmodel import Session

    from backend.models import Parcel

    with Session(engine) as s:
        p = s.get(Parcel, 1)
        p.indoor_cover = True
        s.add(p)
        s.commit()
    previsiones["dias"] = _dias((3, 12), (3, 4), (3, 0))
    _humedad(client, auth, 45)
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["lluvia_mm"] == 0 and r["decision"] != "esperar_lluvia"


def test_riego_suelo_bien_no_riega(client, auth, previsiones):
    _humedad(client, auth, 55)
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["decision"] == "no_regar" and r["mm"] == 0


def test_riego_sin_internet_usa_solo_los_sensores(client, auth, previsiones):
    previsiones["dias"] = None
    _humedad(client, auth, 12)
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["decision"] == "regar" and r["fuente"] == "sensores"
    assert r["mm"] == 0  # Sin previsión, Tilth orienta sin calcular una dosis.


def test_riego_sin_ubicacion_ni_datos(client, engine, previsiones):
    from sqlmodel import Session

    from backend.models import Parcel

    with Session(engine) as s:
        p = s.get(Parcel, 1)
        p.lat = p.lon = None
        s.add(p)
        s.commit()
    r = client.get("/api/parcels/1/irrigation").json()
    assert r["decision"] == "sin_ubicacion"
    assert client.get("/api/parcels/99/irrigation").status_code == 404


def test_riego_la_previsión_se_guarda(client, auth, previsiones, monkeypatch):
    from backend import riego

    llamadas = []
    original = riego._descargar
    monkeypatch.setattr(riego, "_descargar", lambda lat, lon: llamadas.append(1) or original(lat, lon))
    _humedad(client, auth, 55)
    client.get("/api/parcels/1/irrigation")
    client.get("/api/parcels/1/irrigation")
    assert len(llamadas) == 1


# --- Zonas -------------------------------------------------------------------


def test_zona_de_la_parcela(client, auth):
    admin = {"Authorization": "Bearer " + client.post("/api/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]}
    parcelas = {p["name"]: p for p in client.get("/api/parcels").json()}
    assert parcelas["Olivar"]["zone"] == "Jaén"
    r = client.post("/api/parcels", json={"name": "Nueva", "zone": "  Almería "}, headers=admin)
    assert r.status_code == 201 and r.json()["zone"] == "Almería"
    r = client.patch(f"/api/parcels/{r.json()['id']}", json={"zone": "Jaén"}, headers=admin)
    assert r.json()["zone"] == "Jaén"
    assert client.patch("/api/parcels/1", json={"zone": None}, headers=admin).json()["zone"] == "Jaén"  # null no borra
    assert client.patch("/api/parcels/1", json={"zone": ""}, headers=admin).json()["zone"] == ""
    zonas = {p["name"]: p["zone"] for p in client.get("/api/dashboard").json()["parcels"]}
    assert zonas["Almendros"] == "Granada"


# --- Series para la gráfica y tiempo -----------------------------------------------


@pytest.fixture()
def clima(monkeypatch):
    """Open-Meteo simulado: devuelve datos con el mismo formato que el real."""
    from backend import tiempo

    tiempo._cache.clear()
    tiempo._fallos.clear()
    llamadas = []

    def falso(params):
        llamadas.append(params)
        if "daily" in params:
            n = params["forecast_days"]
            return {"daily": {
                "time": [f"2026-12-{1 + i:02d}" for i in range(n)],
                "weather_code": [0, 61, 95, None][: n] + [3] * max(0, n - 4),
                "temperature_2m_max": [22.0 + i for i in range(n)],
                "temperature_2m_min": [9.0 + i for i in range(n)],
                "precipitation_sum": [0.0, 4.2, 12.0, None][: n] + [0.0] * max(0, n - 4),
                "precipitation_probability_max": [5, 80, 95, None][: n] + [10] * max(0, n - 4),
                "et0_fao_evapotranspiration": [3.1] * n,
            }}
        from datetime import datetime, timedelta, timezone

        base = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=params["past_days"])
        horas = [base + timedelta(hours=i) for i in range((params["past_days"] + params["forecast_days"]) * 24)]
        return {"hourly": {
            "time": [h.strftime("%Y-%m-%dT%H:%M") for h in horas],
            "temperature_2m": [15.0] * len(horas),
            "precipitation": [0.5] * len(horas),
            "et0_fao_evapotranspiration": [0.2] * len(horas),
        }}

    monkeypatch.setattr(tiempo, "_pedir", falso)
    return llamadas


def _lecturas(engine, sensor_id, n, cada_min=10, valor=lambda i: 40.0 + i % 5):
    from datetime import datetime, timedelta, timezone

    from sqlmodel import Session

    from backend import services
    from backend.models import Sensor

    ahora = datetime.now(timezone.utc)
    with Session(engine) as s:
        sensor = s.get(Sensor, sensor_id)
        for i in range(n):
            services.add_reading(s, sensor, valor(i), timestamp=ahora - timedelta(minutes=cada_min * (n - i)))


def test_series_de_la_parcela(client, engine, clima):
    _lecturas(engine, "hs001", 60)
    _lecturas(engine, "t001", 30, valor=lambda i: 20.0 + i / 10)
    r = client.get("/api/parcels/1/series")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["name"] == "Olivar" and d["bucket_seconds"] >= 10
    por_id = {s["sensor_id"]: s for s in d["series"]}
    assert set(por_id) == {"hs001", "t001", "l001"}
    assert por_id["l001"]["points"] == []  # sin lecturas: serie vacía, no error
    hs = por_id["hs001"]
    assert hs["label"] == "Humedad del suelo" and hs["unit"] == "%" and hs["range_low"] == 30
    assert 20 <= len(hs["points"]) <= 330
    assert sum(p["n"] for p in hs["points"]) == 60
    assert all(p["min"] <= p["avg"] <= p["max"] for p in hs["points"])
    assert [p["t"] for p in hs["points"]] == sorted(p["t"] for p in hs["points"])
    assert d["weather"] and {"t", "temp", "lluvia_mm", "et0_mm"} <= set(d["weather"][0])


def test_series_zoom_afina_los_tramos(client, engine, clima):
    _lecturas(engine, "hs001", 120, cada_min=1)
    from datetime import datetime, timedelta, timezone

    ahora = datetime.now(timezone.utc)
    def pedir(horas):
        desde = (ahora - timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return client.get("/api/parcels/1/series", params={"from": desde, "sensors": "hs001", "points": 100, "weather": "false"}).json()
    ancho, estrecho = pedir(48), pedir(2)
    assert ancho["bucket_seconds"] > estrecho["bucket_seconds"] >= 10
    assert [s["sensor_id"] for s in ancho["series"]] == ["hs001"] and ancho["weather"] is None
    assert len(estrecho["series"][0]["points"]) > len(ancho["series"][0]["points"])


def test_series_con_futuro_y_avisos(client, engine, auth, clima):
    from datetime import datetime, timedelta, timezone

    client.post("/api/sensors/hs006/data", json={"value": 8.0}, headers=auth)  # salta una alerta
    ahora = datetime.now(timezone.utc)
    r = client.get("/api/parcels/6/series", params={
        "from": (ahora - timedelta(hours=6)).isoformat(), "to": (ahora + timedelta(days=2)).isoformat(),
    })
    d = r.json()
    assert r.status_code == 200 and d["now"] < d["date_to"]
    assert [a["sensor_id"] for a in d["alerts"]] == ["hs006"] and d["alerts"][0]["title"] == "Riego recomendado"
    horas = [h["t"] for h in d["weather"]]
    assert horas and max(horas) > d["now"]  # incluye previsión


def test_series_errores(client, clima):
    assert client.get("/api/parcels/99/series").status_code == 404
    assert client.get("/api/parcels/1/series", params={"from": "2026-01-02T00:00:00Z", "to": "2026-01-01T00:00:00Z"}).status_code == 422
    assert client.get("/api/parcels/1/series", params={"from": "2020-01-01T00:00:00Z", "to": "2026-01-01T00:00:00Z"}).status_code == 422


def test_series_sin_tiempo_si_no_hay_posicion_o_falla(client, engine, monkeypatch, clima):
    from backend import tiempo

    monkeypatch.setattr(tiempo, "_pedir", lambda p: (_ for _ in ()).throw(OSError("sin red")))
    tiempo._cache.clear()
    assert client.get("/api/parcels/1/series").json()["weather"] is None  # Open-Meteo caído: sigue sin tiempo


def test_tiempo_de_la_semana(client, engine, clima):
    r = client.get("/api/parcels/1/weather", params={"days": 5})
    assert r.status_code == 200
    dias = r.json()
    assert len(dias) == 5 and dias[0]["descripcion"] == "Despejado" and dias[1]["descripcion"] == "Lluvia débil"
    assert dias[2]["descripcion"] == "Tormenta" and dias[3]["codigo"] is None and dias[3]["lluvia_mm"] == 0
    # No se vuelve a llamar a Open-Meteo para la misma posición y días.
    n = len(clima)
    client.get("/api/parcels/1/weather", params={"days": 5})
    assert len(clima) == n
    assert client.get("/api/parcels/99/weather").status_code == 404


def test_tiempo_sin_posicion_y_sin_servicio(client, engine, monkeypatch, clima):
    from sqlmodel import Session

    from backend import tiempo
    from backend.models import Parcel

    with Session(engine) as s:
        p = s.get(Parcel, 2)
        p.lat = p.lon = None
        s.add(p)
        s.commit()
    assert client.get("/api/parcels/2/weather").status_code == 409
    monkeypatch.setattr(tiempo, "_pedir", lambda p: (_ for _ in ()).throw(OSError("sin red")))
    tiempo._cache.clear()
    assert client.get("/api/parcels/1/weather").status_code == 503


def test_mapa_general_y_sensores_colocados(client, auth):
    r = client.get("/api/map", headers=auth)
    assert r.status_code == 200
    parcelas = r.json()["parcels"]
    assert parcelas and all(p["polygon"] and len(p["polygon"]) >= 3 for p in parcelas)
    p = parcelas[0]
    assert p["state"] in ("alerta", "sin_senal", "vigilar", "ok", "sin_datos")
    # Los sensores de ejemplo quedan dentro del contorno de su parcela.
    lats = [v[0] for v in p["polygon"]]
    lons = [v[1] for v in p["polygon"]]
    for s in p["sensors"]:
        assert min(lats) < s["lat"] < max(lats) and min(lons) < s["lon"] < max(lons)


def test_colocar_sensor_en_el_mapa(client):
    auth = _admin(client)
    r = client.patch("/api/sensors/hs001", json={"lat": 36.74, "lon": -3.68}, headers=auth)
    assert r.status_code == 200 and r.json()["lat"] == 36.74
    # Una sola coordenada no vale; ni una fuera de rango.
    assert client.patch("/api/sensors/hs001", json={"lat": 36.7}, headers=auth).status_code == 422
    assert client.patch("/api/sensors/hs001", json={"lat": 95, "lon": 0}, headers=auth).status_code == 422
    # Quitar la posición.
    r = client.patch("/api/sensors/hs001", json={"lat": None, "lon": None}, headers=auth)
    assert r.status_code == 200 and r.json()["lat"] is None


def test_estado_de_la_parcela_en_el_mapa():
    from backend.mapa import estado_parcela
    from backend.schemas import MapSensor

    def s(state, stale=False):
        return MapSensor(id="x", type="t", unit="u", state=state, stale=stale)

    assert estado_parcela([]) == "sin_datos"
    assert estado_parcela([s("ok"), s("vigilar")]) == "vigilar"
    assert estado_parcela([s("ok"), s("ok", stale=True)]) == "sin_senal"
    assert estado_parcela([s("alerta"), s("ok", stale=True)]) == "alerta"


def test_fotos_de_las_fincas(client, tmp_path, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "FOTOS_DIR", str(tmp_path))
    admin = _admin(client)
    # Sin foto: la foto de archivo de su cultivo, sin pedir token.
    r = client.get("/api/parcels/1/photo")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content.startswith(b"\xff\xd8\xff")
    assert r.headers["X-Foto-Propia"] == "0"
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    assert client.post("/api/parcels/1/photo", content=png).status_code == 401
    r = client.post("/api/parcels/1/photo", content=png, headers=admin)
    assert r.status_code == 201 and r.json()["tipo"] == "png"
    r = client.get("/api/parcels/1/photo")
    assert r.headers["content-type"] == "image/png" and r.content == png
    assert r.headers["X-Foto-Propia"] == "1"
    # Un fichero que no es una imagen, o demasiado grande, se rechaza.
    assert client.post("/api/parcels/1/photo", content=b"<script>alert(1)</script>", headers=admin).status_code == 415
    assert client.post("/api/parcels/1/photo", content=b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024), headers=admin).status_code == 413
    assert client.post("/api/parcels/99/photo", content=png, headers=admin).status_code == 404
    # Quitarla vuelve a la foto de archivo.
    assert client.delete("/api/parcels/1/photo", headers=admin).status_code == 204
    fallback = client.get("/api/parcels/1/photo?format=image")
    assert fallback.headers["content-type"] == "image/jpeg" and fallback.headers["X-Foto-Propia"] == "0"


def test_diario_de_la_parcela(client, auth):
    assert client.get("/api/parcels/1/log").json() is not None
    assert client.post("/api/parcels/1/log", json={"kind": "nota", "text": "Poda"}).status_code == 401
    r = client.post("/api/parcels/1/log", json={"kind": "nota", "text": "  Poda de formación  "}, headers=auth)
    assert r.status_code == 201 and r.json()["text"] == "Poda de formación" and r.json()["author"] == "tecnico"
    r = client.post("/api/parcels/1/log", json={"kind": "riego", "mm": 12.5}, headers=auth)
    assert r.json()["title"] == "Riego de 12,5 mm"
    # Validaciones
    assert client.post("/api/parcels/1/log", json={"kind": "nota", "text": " "}, headers=auth).status_code == 422
    assert client.post("/api/parcels/1/log", json={"kind": "otra", "text": "x"}, headers=auth).status_code == 422
    assert client.post("/api/parcels/1/log", json={"kind": "riego"}, headers=auth).status_code == 422
    assert client.post("/api/parcels/99/log", json={"kind": "nota", "text": "x"}, headers=auth).status_code == 404
    # Lo más reciente primero, y solo de esa parcela.
    log = client.get("/api/parcels/1/log").json()
    assert [e["kind"] for e in log if e["kind"] != "alerta"][:2] == ["riego", "nota"]
    assert client.get("/api/parcels/2/log").json() == [e for e in client.get("/api/parcels/2/log").json() if e["kind"] == "alerta"]
    # Solo el admin borra.
    assert client.delete(f"/api/parcels/1/log/{log[0]['id']}", headers=auth).status_code == 403
    assert client.delete(f"/api/parcels/1/log/{log[0]['id']}", headers=_admin(client)).status_code == 204


def test_el_diario_incluye_los_avisos(client, auth):
    client.post("/api/sensors/hs001/data", json={"value": 3}, headers=auth)
    log = client.get("/api/parcels/1/log").json()
    assert any(e["kind"] == "alerta" for e in log)


def test_gestion_de_usuarios(client, auth):
    admin = _admin(client)
    assert client.get("/api/users").status_code == 401
    assert client.get("/api/users", headers=auth).status_code == 403  # un técnico no gestiona usuarios
    r = client.post("/api/users", json={"username": " Campo.Norte ", "password": "clave-segura", "role": "agricultor"}, headers=admin)
    assert r.status_code == 201 and r.json()["username"] == "campo.norte"
    uid = r.json()["id"]
    assert client.post("/api/users", json={"username": "campo.norte", "password": "clave-segura"}, headers=admin).status_code == 409
    assert client.post("/api/users", json={"username": "x", "password": "clave-segura"}, headers=admin).status_code == 422
    assert client.post("/api/users", json={"username": "otro", "password": "corta"}, headers=admin).status_code == 422
    assert client.post("/api/users", json={"username": "otro", "password": "clave-segura", "role": "root"}, headers=admin).status_code == 422
    # El agricultor entra, consulta, pero no escribe.
    t = client.post("/api/auth/login", json={"username": "campo.norte", "password": "clave-segura"}).json()["access_token"]
    agri = {"Authorization": f"Bearer {t}"}
    assert client.get("/api/dashboard", headers=agri).status_code == 200
    assert client.post("/api/sensors/hs001/data", json={"value": 30}, headers=agri).status_code == 403
    assert client.post("/api/parcels/1/log", json={"kind": "nota", "text": "x"}, headers=agri).status_code == 403
    alert_id = client.post("/api/sensors/t001/data", json={"value": 40}, headers=admin).json()["alert"]["id"]
    assert client.post(f"/api/alerts/{alert_id}/ack", headers=agri).status_code == 403
    # Cambio de rol y de contraseña.
    assert client.patch(f"/api/users/{uid}", json={"role": "tecnico", "password": "otra-clave-1"}, headers=admin).json()["role"] == "tecnico"
    assert client.post("/api/auth/login", json={"username": "campo.norte", "password": "clave-segura"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "campo.norte", "password": "otra-clave-1"}).status_code == 200
    assert client.delete(f"/api/users/{uid}", headers=admin).status_code == 204
    assert client.delete(f"/api/users/{uid}", headers=admin).status_code == 404


def test_siempre_queda_un_administrador(client):
    admin = _admin(client)
    users = client.get("/api/users", headers=admin).json()
    yo = next(u for u in users if u["username"] == "admin")
    assert client.delete(f"/api/users/{yo['id']}", headers=admin).status_code == 409
    assert client.patch(f"/api/users/{yo['id']}", json={"role": "tecnico"}, headers=admin).status_code == 409


def _base_en_disco(tmp_path, monkeypatch):
    import sqlite3

    from backend import config

    ruta = tmp_path / "real.db"
    con = sqlite3.connect(ruta)
    con.execute("create table t (v integer)")
    con.execute("insert into t values (42)")
    con.commit()
    con.close()
    monkeypatch.setattr(config, "DATABASE_URL", f"sqlite:///{ruta}")
    return ruta


def test_copias_de_seguridad(client, auth, tmp_path, monkeypatch):
    import gzip
    import sqlite3

    _base_en_disco(tmp_path, monkeypatch)
    assert client.get("/api/backups").status_code == 401
    assert client.get("/api/backups", headers=auth).status_code == 403
    admin = _admin(client)
    assert client.get("/api/backups", headers=admin).json() == []
    r = client.post("/api/backups", headers=admin)
    assert r.status_code == 201 and r.json()["name"].endswith(".db.gz")
    nombre = r.json()["name"]
    # La copia se puede descargar y contiene los datos.
    d = client.get(f"/api/backups/{nombre}", headers=admin)
    assert d.status_code == 200
    restaurada = tmp_path / "restaurada.db"
    restaurada.write_bytes(gzip.decompress(d.content))
    assert sqlite3.connect(restaurada).execute("select v from t").fetchone() == (42,)
    # Nada de rutas ni de nombres ajenos.
    assert client.get("/api/backups/..%2Freal.db", headers=admin).status_code == 404
    assert client.get("/api/backups/otro.txt", headers=admin).status_code == 404


def test_las_copias_antiguas_se_borran(tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from backend import config, copias

    _base_en_disco(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "BACKUP_KEEP", 3)
    t0 = datetime(2026, 11, 1, tzinfo=timezone.utc)
    for i in range(5):
        copias.crear(t0 + timedelta(days=i))
    nombres = [c["name"] for c in copias.listar()]
    assert nombres == ["tilth-20261105-000000.db.gz", "tilth-20261104-000000.db.gz", "tilth-20261103-000000.db.gz"]


def test_cuando_toca_la_copia_automatica(tmp_path, monkeypatch):
    import os
    import time

    from backend import config, copias

    _base_en_disco(tmp_path, monkeypatch)
    monkeypatch.setattr(config, "BACKUP_HOURS", 24)
    assert copias.toca_copia()  # no hay ninguna
    p = copias.crear()
    assert not copias.toca_copia()
    os.utime(p, (time.time() - 25 * 3600,) * 2)
    assert copias.toca_copia()


def test_copias_con_otra_base_de_datos(client, monkeypatch):
    from backend import config

    monkeypatch.setattr(config, "DATABASE_URL", "postgresql+psycopg://u:p@h/d")
    assert client.post("/api/backups", headers=_admin(client)).status_code == 501


def test_avisos_por_telegram(client, auth, monkeypatch):
    from backend import config, notificar

    enviados = []
    monkeypatch.setattr(notificar.httpx, "post", lambda url, json, timeout: enviados.append((url, json)))
    # Sin configurar no se manda nada.
    monkeypatch.setattr(config, "TELEGRAM_TOKEN", "")
    client.post("/api/sensors/hs001/data", json={"value": 3}, headers=auth)
    assert enviados == []
    # Configurado: un aviso nuevo sale una sola vez.
    monkeypatch.setattr(config, "TELEGRAM_TOKEN", "123:abc")
    monkeypatch.setattr(config, "TELEGRAM_CHAT", "42")
    monkeypatch.setattr(notificar.threading.Thread, "start", lambda self: self.run())
    client.post("/api/sensors/hs002/data", json={"value": 3}, headers=auth)
    client.post("/api/sensors/hs002/data", json={"value": 2}, headers=auth)  # mismo aviso, ya abierto
    assert len(enviados) == 1
    assert enviados[0][0].startswith("https://api.telegram.org/bot123:abc/") and enviados[0][1]["chat_id"] == "42"
    assert "Almendros" in enviados[0][1]["text"]


def test_un_fallo_de_telegram_no_rompe_la_lectura(client, auth, monkeypatch):
    from backend import config, notificar

    def cae(*a, **k):
        raise RuntimeError("sin red")

    monkeypatch.setattr(notificar.httpx, "post", cae)
    monkeypatch.setattr(config, "TELEGRAM_TOKEN", "123:abc")
    monkeypatch.setattr(config, "TELEGRAM_CHAT", "42")
    monkeypatch.setattr(notificar.threading.Thread, "start", lambda self: self.run())
    assert client.post("/api/sensors/hs001/data", json={"value": 3}, headers=auth).status_code == 201


def test_marcar_todos_los_avisos(client, auth):
    client.post("/api/sensors/hs001/data", json={"value": 3}, headers=auth)
    client.post("/api/sensors/hs002/data", json={"value": 3}, headers=auth)
    assert len(client.get("/api/alerts?acknowledged=false", headers=auth).json()) == 2
    # Solo los de una parcela
    assert client.post("/api/alerts/ack-all?parcel_id=1", headers=auth).json() == {"acknowledged": 1}
    assert len(client.get("/api/alerts?acknowledged=false", headers=auth).json()) == 1
    assert client.post("/api/alerts/ack-all", headers=auth).json() == {"acknowledged": 1}
    assert client.get("/api/alerts?acknowledged=false", headers=auth).json() == []
    assert len(client.get("/api/alerts?acknowledged=false").json()) == 2
    assert client.post("/api/alerts/ack-all").status_code == 401


def _en(horas):
    from datetime import datetime, timedelta, timezone

    return (datetime.now(timezone.utc) + timedelta(hours=horas)).strftime("%Y-%m-%dT%H:%M:%SZ")


def test_riegos_programados(client, auth):
    assert client.post("/api/parcels/1/irrigations", json={"start": _en(2), "mm": 10}).status_code == 401
    r = client.post("/api/parcels/1/irrigations", json={"start": _en(2), "mm": 10, "note": " Por la noche "}, headers=auth)
    assert r.status_code == 201
    riego = r.json()
    assert riego["status"] == "pendiente" and not riego["due"] and riego["note"] == "Por la noche"
    assert riego["liters"] == 310000.0  # 10 mm sobre 3,1 ha
    # Validaciones: pasado, muy lejano, cantidad.
    assert client.post("/api/parcels/1/irrigations", json={"start": _en(-3), "mm": 10}, headers=auth).status_code == 422
    assert client.post("/api/parcels/1/irrigations", json={"start": _en(24 * 90), "mm": 10}, headers=auth).status_code == 422
    assert client.post("/api/parcels/1/irrigations", json={"start": _en(2), "mm": 0}, headers=auth).status_code == 422
    assert client.post("/api/parcels/99/irrigations", json={"start": _en(2), "mm": 5}, headers=auth).status_code == 404
    # Todavía no toca: la válvula no ve nada.
    assert client.get("/api/parcels/1/irrigations/due", headers=auth).json() == []
    assert [x["id"] for x in client.get("/api/parcels/1/irrigations").json()] == [riego["id"]]


def test_la_valvula_riega_y_avisa(client, auth, engine):
    from datetime import datetime, timedelta, timezone

    from sqlmodel import Session

    from backend.models import ScheduledIrrigation

    r = client.post("/api/parcels/1/irrigations", json={"start": _en(1), "mm": 8}, headers=auth).json()
    # Adelantamos su hora para que ya toque.
    with Session(engine) as s:
        x = s.get(ScheduledIrrigation, r["id"])
        x.start = datetime.now(timezone.utc) - timedelta(minutes=1)
        s.add(x)
        s.commit()
    due = client.get("/api/parcels/1/irrigations/due", headers=auth).json()
    assert [d["id"] for d in due] == [r["id"]] and due[0]["due"]
    done = client.post(f"/api/irrigations/{r['id']}/done", json={"mm": 7.5}, headers=auth).json()
    assert done["status"] == "hecho" and done["done_mm"] == 7.5
    assert client.get("/api/parcels/1/irrigations/due", headers=auth).json() == []
    # Queda apuntado en el diario y no se puede cerrar dos veces ni cancelar.
    log = client.get("/api/parcels/1/log").json()
    assert any(e["kind"] == "riego" and e["mm"] == 7.5 for e in log)
    assert client.post(f"/api/irrigations/{r['id']}/done", headers=auth).status_code == 409
    assert client.delete(f"/api/irrigations/{r['id']}", headers=auth).status_code == 409
    assert client.post("/api/irrigations/999/done", headers=auth).status_code == 404


def test_cancelar_un_riego_y_el_agricultor_no_programa(client, auth):
    r = client.post("/api/parcels/2/irrigations", json={"start": _en(3), "mm": 6}, headers=auth).json()
    assert client.delete(f"/api/irrigations/{r['id']}", headers=auth).status_code == 204
    assert client.get("/api/parcels/2/irrigations").json()[0]["status"] == "cancelado"
    admin = _admin(client)
    client.post("/api/users", json={"username": "agri1", "password": "clave-segura", "role": "agricultor"}, headers=admin)
    t = client.post("/api/auth/login", json={"username": "agri1", "password": "clave-segura"}).json()["access_token"]
    assert client.post("/api/parcels/2/irrigations", json={"start": _en(3), "mm": 6}, headers={"Authorization": f"Bearer {t}"}).status_code == 403


def test_reprogramar_y_consultar_agua_aplicada(client, auth):
    log = "/api/parcels/1/log"
    watering = "/api/parcels/1/watering-log"
    window = {"from": _en(-1), "to": _en(1)}
    plan = client.post("/api/parcels/1/irrigations", headers=auth, json={"start": _en(2), "mm": 8}).json()
    path = f"/api/irrigations/{plan['id']}"
    changed = client.patch(path, headers=auth, json={"start": _en(3), "mm": 9})
    assert changed.status_code == 200 and changed.json()["id"] == plan["id"] and changed.json()["mm"] == 9
    assert client.get(watering, headers=auth, params=window).json() == []
    assert client.post(log, headers=auth, json={"kind": "riego", "mm": 10, "watered_area_ha": 4}).status_code == 422
    assert client.post(log, headers=auth, json={"kind": "riego", "mm": 10, "watered_area_ha": 1.2}).status_code == 201
    assert client.post(path + "/done", headers=auth, json={"mm": 7}).status_code == 200
    assert client.patch(path, headers=auth, json={"start": _en(4), "mm": 8}).status_code == 409
    entries = client.get(watering, headers=auth, params=window).json()
    assert [(row["mm"], row["watered_area_ha"]) for row in entries] == [(10, 1.2), (7, 3.1)]
    assert sum(row["mm"] * row["watered_area_ha"] * 10 for row in entries) == 337
    assert client.get(watering, headers=auth, params={"from": _en(1), "to": _en(2)}).json() == []


def test_una_base_antigua_recibe_el_indice_de_lecturas():
    from sqlalchemy import inspect, text
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from backend import db

    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    db.init_db(eng)
    with eng.begin() as c:
        c.execute(text("drop index ix_sensor_data_sensor_ts"))
    assert "ix_sensor_data_sensor_ts" not in {i["name"] for i in inspect(eng).get_indexes("sensor_data")}
    db.init_db(eng)
    assert "ix_sensor_data_sensor_ts" in {i["name"] for i in inspect(eng).get_indexes("sensor_data")}


def test_lecturas_imposibles_se_rechazan(client, auth):
    # Un sensor de temperatura no puede dar 900 ºC ni un suelo -5 %: es un fallo del aparato.
    for sid, valor in (("t001", 900), ("t001", -80), ("hs001", -5), ("hs001", 130)):
        r = client.post(f"/api/sensors/{sid}/data", json={"value": valor}, headers=auth)
        assert r.status_code == 422, (sid, valor)
        assert "no es posible" in r.json()["detail"]
    assert client.get("/api/sensors/t001/data").json() == []
    assert client.get("/api/alerts").json() == []  # y no dejan alertas falsas


def test_lectura_con_fecha_en_el_futuro_se_rechaza(client, auth):
    r = client.post("/api/sensors/t001/data", json={"value": 20, "timestamp": "2099-01-01T00:00:00Z"}, headers=auth)
    assert r.status_code == 422
    assert client.post("/api/sensors/t001/data", json={"value": 20}, headers=auth).status_code == 201
    assert client.post("/api/sensors/t001/data", json={"value": 69.9}, headers=auth).status_code == 201


def test_correo_cada_usuario_decide_y_valida(client, auth):
    assert client.get("/api/me/correo").status_code == 401
    r = client.get("/api/me/correo", headers=auth).json()
    assert r == {"email": "", "avisos_email": False, "servidor_configurado": False, "parcel_scoped": True}
    assert client.put("/api/me/correo", json={"email": "esto no", "avisos_email": True}, headers=auth).status_code == 422
    assert client.put("/api/me/correo", json={"email": "", "avisos_email": True}, headers=auth).status_code == 422
    ok = client.put("/api/me/correo", json={"email": " ana@ejemplo.es ", "avisos_email": True}, headers=auth).json()
    assert ok["email"] == "ana@ejemplo.es" and ok["avisos_email"] is True
    # sin servidor configurado, la prueba lo dice claro
    assert client.post("/api/me/correo/prueba", headers=auth).status_code == 409


def test_alerta_nueva_va_por_correo_solo_a_quien_lo_pidio(client, auth, engine, monkeypatch):
    from backend import alert_email, config
    from backend.models import Alert, User, utcnow
    from sqlmodel import Session

    enviados = []
    monkeypatch.setattr(config, "SMTP_HOST", "smtp.prueba")
    monkeypatch.setattr(config, "SMTP_FROM", "tilth@prueba")
    monkeypatch.setattr(alert_email, "send", lambda *mensaje: enviados.append(mensaje))
    client.put("/api/me/correo", json={"email": "tec@ejemplo.es", "avisos_email": True}, headers=auth)
    with Session(engine) as session:
        session.add(User(username="otro", password_hash="x", role="agricultor",
                         email="sin-acceso@ejemplo.es", avisos_email=True, email_enabled_at=utcnow()))
        session.add(Alert(sensor_id="t001", type="HIGH", message="Temperatura alta", value=41))
        session.commit()
        alert_email.deliver(session)
        alert_email.deliver(session)
    assert [mensaje[0] for mensaje in enviados] == ["tec@ejemplo.es"]
    assert "Temperatura alta" not in enviados[0][2]


def test_correo_caido_no_rompe_la_lectura(client, auth, monkeypatch):
    from backend import config, notificar

    monkeypatch.setattr(config, "SMTP_HOST", "no-existe.invalid")
    monkeypatch.setattr(config, "SMTP_FROM", "tilth@prueba")
    client.put("/api/me/correo", json={"email": "tec@ejemplo.es", "avisos_email": True}, headers=auth)
    assert client.post("/api/sensors/t001/data", json={"value": 60}, headers=auth).status_code == 201
    assert client.post("/api/me/correo/prueba", headers=auth).status_code == 502


def _admin_h(client):
    r = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def test_google_solo_entra_quien_el_admin_dio_de_alta(client, monkeypatch):
    from backend import config
    from backend.api import google

    h = _admin_h(client)
    assert client.get("/api/auth/google/config").json()["client_id"] == ""
    assert client.post("/api/auth/google", json={"credential": "x"}).status_code == 404  # sin configurar
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "cliente.apps.googleusercontent.com")
    monkeypatch.setattr(google, "verificar", lambda c: {"email": "Ana@Ejemplo.es", "email_verified": "true"})
    # nadie tiene esa cuenta todavía
    assert client.post("/api/auth/google", json={"credential": "x"}).status_code == 403
    # el admin da de alta la cuenta (en minúsculas) y una segunda persona no puede repetirla
    u = client.post("/api/users", json={"username": "ana", "password": "claveclave1", "role": "tecnico", "email_google": " ANA@ejemplo.es "}, headers=h)
    assert u.status_code == 201 and u.json()["email_google"] == "ana@ejemplo.es"
    r = client.post("/api/users", json={"username": "otra", "password": "claveclave1", "email_google": "ana@ejemplo.es"}, headers=h)
    assert r.status_code == 409
    ok = client.post("/api/auth/google", json={"credential": "x"})
    assert ok.status_code == 200 and ok.json()["role"] == "tecnico"
    # con el token entra y su correo de avisos queda puesto (un técnico no lo recibe hasta que lo pida)
    me = client.get("/api/me/correo", headers={"Authorization": "Bearer " + ok.json()["access_token"]}).json()
    assert me["email"] == "ana@ejemplo.es" and me["avisos_email"] is False


def test_google_credencial_falsa_y_admin_recibe_avisos(client, monkeypatch):
    from backend import config
    from backend.api import google

    h = _admin_h(client)
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "cliente.apps.googleusercontent.com")
    uid = next(u["id"] for u in client.get("/api/users", headers=h).json() if u["username"] == "admin")
    assert client.patch(f"/api/users/{uid}", json={"email_google": "jefe@ejemplo.es"}, headers=h).status_code == 200

    def falso(c):
        raise ValueError("no vale")

    monkeypatch.setattr(google, "verificar", falso)
    assert client.post("/api/auth/google", json={"credential": "mala"}).status_code == 401
    monkeypatch.setattr(google, "verificar", lambda c: {"email": "jefe@ejemplo.es", "email_verified": "true"})
    tok = client.post("/api/auth/google", json={"credential": "buena"}).json()["access_token"]
    me = client.get("/api/me/correo", headers={"Authorization": "Bearer " + tok}).json()
    assert me["email"] == "jefe@ejemplo.es" and me["avisos_email"] is True  # al administrador le llegan los fallos
    assert client.patch(f"/api/users/{uid}", json={"email_google": "esto no"}, headers=h).status_code == 422


def test_exportar_csv_de_una_parcela(client, auth):
    import io

    client.post("/api/sensors/t001/data", json={"value": 21.5}, headers=auth)
    client.post("/api/sensors/hs001/data", json={"value": 33}, headers=auth)
    client.post("/api/sensors/t002/data", json={"value": 99.9 - 80}, headers=auth)  # otra parcela: no debe salir
    r = client.get("/api/parcels/1/export.csv?days=2", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "tilth-parcela-1-" in r.headers["content-disposition"]
    filas = [f for f in r.content.decode("utf-8-sig").splitlines()]
    assert filas[0] == "fecha_utc;sensor;tipo;unidad;valor"
    cuerpo = [f.split(";") for f in filas[1:]]
    assert {f[1] for f in cuerpo} == {"t001", "hs001"}
    assert ["t001", "temperatura"] == next(f[1:3] for f in cuerpo if f[1] == "t001")
    assert next(f[4] for f in cuerpo if f[1] == "t001") == "21,5"  # coma decimal, para Excel en español
    assert client.get("/api/parcels/999/export.csv", headers=auth).status_code == 404
    assert client.get("/api/parcels/1/export.csv?days=90", headers=auth).status_code == 422


def test_registrarse_con_google_crea_usuario_de_solo_consulta(client, monkeypatch):
    from backend import config
    from backend.api import google

    assert client.get("/api/auth/google/config").json() == {"client_id": "", "registro": False}
    assert client.post("/api/auth/google/registro", json={"credential": "x"}).status_code == 404
    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "cliente.apps.googleusercontent.com")
    monkeypatch.setattr(config, "GOOGLE_REGISTRO", True)
    assert client.get("/api/auth/google/config").json()["registro"] is True
    monkeypatch.setattr(google, "verificar", lambda c: {"email": "Nuevo.Agri@Ejemplo.es", "email_verified": "true"})
    r = client.post("/api/auth/google/registro", json={"credential": "x"})
    assert r.status_code == 200 and r.json()["nuevo"] is True and r.json()["role"] == "agricultor"
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    # solo consulta y sin parcelas: no ve nada y no puede escribir
    assert client.get("/api/parcels", headers=h).json() == []
    assert client.post("/api/sensors/t001/data", json={"value": 20}, headers=h).status_code == 403
    # la segunda vez es el mismo usuario, no uno nuevo
    again = client.post("/api/auth/google/registro", json={"credential": "x"})
    assert again.status_code == 200 and again.json()["nuevo"] is False
    usuarios = client.get("/api/users", headers=_admin_h(client)).json()
    assert [u["username"] for u in usuarios].count("nuevo.agri") == 1


def test_registro_con_google_se_puede_apagar_y_tiene_tope(client, monkeypatch):
    from backend import config
    from backend.api import google

    monkeypatch.setattr(config, "GOOGLE_CLIENT_ID", "cliente.apps.googleusercontent.com")
    monkeypatch.setattr(google, "verificar", lambda c: {"email": "otra@ejemplo.es", "email_verified": "true"})
    monkeypatch.setattr(config, "GOOGLE_REGISTRO", False)
    assert client.post("/api/auth/google/registro", json={"credential": "x"}).status_code == 404
    monkeypatch.setattr(config, "GOOGLE_REGISTRO", True)
    monkeypatch.setattr(config, "GOOGLE_REGISTRO_MAX", 1)
    assert client.post("/api/auth/google/registro", json={"credential": "x"}).status_code == 403
    # el inicio de sesion normal con Google sigue sin crear cuentas
    assert client.post("/api/auth/google", json={"credential": "x"}).status_code == 403




def test_foto_de_archivo_por_cultivo():
    from backend import fotos
    from backend.cultivos import CULTIVOS
    for cultivo in CULTIVOS:
        ruta = fotos.foto_cultivo(cultivo)
        assert ruta is not None and (fotos.ASSETS / ruta.lstrip("/")).is_file()
        if cultivo != "otro" and (fotos.ASSETS / "cultivos" / f"{cultivo}.jpg").is_file():
            assert ruta == f"/cultivos/{cultivo}.jpg"
    # Un cultivo que no está en la lista (o un intento de salir de la carpeta) usa la foto general
    assert fotos.foto_cultivo("../../etc/passwd") == "/campo.jpg"
