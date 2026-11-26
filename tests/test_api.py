# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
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
    r = client.post("/api/sensors/t900/data", json={"value": 30}, headers=auth)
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
