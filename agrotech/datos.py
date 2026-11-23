# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convierte lo que hay en la base de datos en lo que pintan las pantallas.

No usa Reflex, así que se puede probar con pytest. Cada función devuelve
diccionarios sencillos (TypedDict) con los textos ya formateados.
"""

from datetime import datetime, timezone
from typing import Optional, TypedDict

from sqlmodel import Session, col, select

from agrotech.graficas import surco_sin_rango_svg
from backend import services, texto
from backend.models import Alert, Parcel, Sensor
from marca.tokens import COLOR, ESTADO, surco_svg

# Orden de las tarjetas dentro de cada parcela.
ORDEN_TIPOS = {"humedad_suelo": 0, "temperatura": 1, "luminosidad": 2, "humedad_ambiente": 3}

# Colores de los estados sobre fondo oscuro (los de la tarjeta, sobre cal, son más oscuros).
COLOR_OSCURO = {
    "ok": COLOR["ok"],
    "vigilar": COLOR["warn"],
    "alerta": COLOR["alert"],
    "sin_datos": COLOR["bruma_muted"],
}
GRAVEDAD = {"sin_datos": 0, "ok": 1, "vigilar": 2, "alerta": 3}


class TarjetaSensor(TypedDict):
    id: str
    nombre: str
    etiqueta: str
    valor: str
    unidad: str
    estado: str
    estado_texto: str
    color: str  # color del estado sobre la tarjeta (cal)
    color_valor: str
    icono: str
    tendencia: str
    svg: str
    eje_rango: str


class TarjetaParcela(TypedDict):
    id: str
    nombre: str
    meta: str
    estado: str
    estado_texto: str
    color: str  # color del estado sobre fondo oscuro
    sensores: list[TarjetaSensor]


class Aviso(TypedDict):
    id: int
    titulo: str
    mensaje: str
    parcela: str
    hace: str
    tipo: str


class Tablero(TypedDict):
    parcelas: list[TarjetaParcela]
    avisos: list[Aviso]
    n_ok: int
    n_vigilar: int
    n_alerta: int
    n_sin_datos: int


def valor_y_unidad(sensor: Sensor, valor: float) -> tuple[str, str]:
    """Cifra como la muestra la tarjeta: '41' %, '23,4' ºC, '55,7' klux."""
    if sensor.unit == "%":
        return texto.fmt(round(valor)), "%"
    if sensor.unit == "lux":
        return texto.fmt(round(valor / 1000, 1)), "klux"
    return texto.fmt(valor), sensor.unit


def _escala(valores: list[float], sensor: Sensor) -> tuple[float, float]:
    extremos = valores + [x for x in (sensor.range_low, sensor.range_high) if x is not None]
    lo, hi = min(extremos), max(extremos)
    pad = (hi - lo) * 0.12 or 1.0
    return lo - pad, hi + pad


def tarjeta_sensor(session: Session, sensor: Sensor, parcela: str) -> TarjetaSensor:
    ultima = services.last_reading(session, sensor)
    etiqueta = f"SENSOR {sensor.id.upper()} · {parcela.upper()}"
    base: TarjetaSensor = {
        "id": sensor.id,
        "nombre": texto.label(sensor.type),
        "etiqueta": etiqueta,
        "valor": "-",
        "unidad": "",
        "estado": "sin_datos",
        "estado_texto": "Sin datos",
        "color": COLOR["tinta_muted"],
        "color_valor": COLOR["tinta"],
        "icono": "",
        "tendencia": "Todavía no hay lecturas",
        "svg": "",
        "eje_rango": "",
    }
    if ultima is None:
        return base

    estado = services.state_of(sensor, ultima.value)
    lado = services.check_thresholds(sensor, ultima.value)
    tr = services.trend(session, sensor)
    valor, unidad = valor_y_unidad(sensor, ultima.value)
    tendencia = tr.text
    if sensor.unit == "lux" and tr.delta is not None:
        # La luz se muestra en klux, así que la frase también.
        tendencia = texto.trend_sentence(tr.direction, tr.delta / 1000, "klux", tr.hours)
    datos = [p.value for p in tr.points]

    svg = ""
    if len(datos) >= 2:
        escala = _escala(datos, sensor)
        if sensor.range_low is not None and sensor.range_high is not None:
            svg = surco_svg(datos, (sensor.range_low, sensor.range_high), escala, estado)
        else:
            svg = surco_sin_rango_svg(datos, escala, estado)

    eje = ""
    if sensor.range_low is not None and sensor.range_high is not None:
        eje = f"Tempero, {texto.fmt(sensor.range_low)}–{texto.fmt(sensor.range_high)} {sensor.unit}"

    base.update(
        valor=valor,
        unidad=unidad,
        estado=estado,
        estado_texto=texto.estado_texto(estado, sensor.type, lado),
        color=ESTADO[estado]["color"],
        color_valor=COLOR["tinta"] if estado == "ok" else ESTADO[estado]["color"],
        icono=ESTADO[estado]["icono"],
        tendencia=tendencia,
        svg=svg,
        eje_rango=eje,
    )
    return base


def tablero(session: Session, ahora: Optional[datetime] = None) -> Tablero:
    ahora = ahora or datetime.now(timezone.utc)
    parcelas_db = session.exec(select(Parcel).order_by(Parcel.id)).all()
    sensores = session.exec(select(Sensor)).all()
    nombre_parcela = {p.id: p.name for p in parcelas_db}
    sensor_por_id = {s.id: s for s in sensores}

    parcelas: list[TarjetaParcela] = []
    cuentas = {"ok": 0, "vigilar": 0, "alerta": 0, "sin_datos": 0}
    for p in parcelas_db:
        suyos = sorted(
            (s for s in sensores if s.parcel_id == p.id),
            key=lambda s: (ORDEN_TIPOS.get(s.type, 9), s.id),
        )
        tarjetas = [tarjeta_sensor(session, s, p.name) for s in suyos]
        for t in tarjetas:
            cuentas[t["estado"]] += 1
        peor = max((t["estado"] for t in tarjetas), key=lambda e: GRAVEDAD[e], default="sin_datos")
        area = f"{texto.fmt(p.area_ha)} ha · " if p.area_ha else ""
        parcelas.append(
            {
                "id": str(p.id),
                "nombre": p.name,
                "meta": f"{area}{p.location}",
                "estado": peor,
                "estado_texto": texto.estado_texto(peor, "", None) if peor != "alerta" else "En alerta",
                "color": COLOR_OSCURO[peor],
                "sensores": tarjetas,
            }
        )

    abiertas = session.exec(
        select(Alert).where(Alert.acknowledged == False).order_by(col(Alert.timestamp).desc())  # noqa: E712
    ).all()
    avisos: list[Aviso] = []
    for a in abiertas:
        s = sensor_por_id.get(a.sensor_id)
        if s is None:
            continue
        segundos = (ahora - services.to_utc(a.timestamp)).total_seconds()
        avisos.append(
            {
                "id": a.id,
                "titulo": texto.alert_title(a.type, s.type),
                "mensaje": a.message,
                "parcela": nombre_parcela.get(s.parcel_id, ""),
                "hace": texto.hace(segundos),
                "tipo": a.type,
            }
        )

    return {
        "parcelas": parcelas,
        "avisos": avisos,
        "n_ok": cuentas["ok"],
        "n_vigilar": cuentas["vigilar"],
        "n_alerta": cuentas["alerta"],
        "n_sin_datos": cuentas["sin_datos"],
    }


# --- Pantalla de gestión (admin) -------------------------------------------


class FilaSensor(TypedDict):
    id: str
    tipo: str
    unidad: str
    umbral_bajo: str
    umbral_alto: str
    rango_bajo: str
    rango_alto: str


class FilaParcela(TypedDict):
    id: int
    nombre: str
    ubicacion: str
    area: str
    n_sensores: int
    sensores: list[FilaSensor]


def _num(v: Optional[float]) -> str:
    return "" if v is None else f"{v:g}"


def gestion(session: Session) -> list[FilaParcela]:
    """Parcelas con sus sensores y umbrales, como texto listo para los formularios."""
    sensores: dict[int, list[Sensor]] = {}
    for s in session.exec(select(Sensor).order_by(Sensor.id)):
        sensores.setdefault(s.parcel_id, []).append(s)
    filas: list[FilaParcela] = []
    for p in session.exec(select(Parcel).order_by(Parcel.id)):
        propios = sensores.get(p.id, [])
        filas.append(
            FilaParcela(
                id=p.id,
                nombre=p.name,
                ubicacion=p.location,
                area=_num(p.area_ha),
                n_sensores=len(propios),
                sensores=[
                    FilaSensor(
                        id=s.id,
                        tipo=s.type,
                        unidad=s.unit,
                        umbral_bajo=_num(s.threshold_low),
                        umbral_alto=_num(s.threshold_high),
                        rango_bajo=_num(s.range_low),
                        rango_alto=_num(s.range_high),
                    )
                    for s in propios
                ],
            )
        )
    return filas
