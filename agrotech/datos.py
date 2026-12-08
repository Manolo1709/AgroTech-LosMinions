# AgroTech - Monitorización de parcelas
# Copyright (C) 2026 Los Minions
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convierte lo que hay en la base de datos en lo que pintan las pantallas.

No usa Reflex, así que se puede probar con pytest. Cada función devuelve
diccionarios sencillos (TypedDict) con los textos ya formateados.
"""

from datetime import datetime, timedelta, timezone
import unicodedata
from urllib.parse import quote
from zoneinfo import ZoneInfo
from typing import Optional, TypedDict

from sqlmodel import Session, col, select

from agrotech.graficas import historico_svg, surco_sin_rango_svg
from agrotech.rutas import ruta
from backend.access import visible_parcels
from backend import fotos, riego, services, texto, tiempo
from backend.agrupaciones import Nodo, agrupaciones
from backend.cultivos import CULTIVOS, SUELOS
from backend.models import User, Alert, Parcel, Sensor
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
    corto: str  # nombre corto para las tarjetas pequeñas ("Suelo", "Luz"...)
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
    ilustracion: str  # dibujo del cultivo (data: URI) por si la foto no se puede cargar
    meta: str
    zona: str  # "" si no tiene
    carpeta: str  # carpeta (con su ruta) o grupo en el que está, "" si ninguno
    en: list[str]  # claves de las carpetas ("c12") y grupos ("g3") que la contienen
    busqueda: str  # texto en minúsculas y sin tildes para el buscador
    estado: str
    estado_texto: str
    color: str  # color del estado sobre fondo oscuro
    sensores: list[TarjetaSensor]
    # Recomendación de riego (vacía si no se ha pedido o no hay datos).
    riego_titulo: str
    riego_detalle: str
    riego_color: str
    riego_clase: str  # "r-regar", "r-no" o "r-neutro" (colores de la interfaz clara)


class Aviso(TypedDict):
    id: int
    puede_revisar: bool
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
    agrupaciones: list[Nodo]


class TarjetaPrediccionML(TypedDict):
    parcel_id: str
    parcel_name: str
    estimate_text: str
    target_text: str
    weather_text: str
    current_soil_text: str
    parcel_profile_text: str


PREDICCION_ML_VACIA: TarjetaPrediccionML = {
    "parcel_id": "", "parcel_name": "", "estimate_text": "Predicción no disponible",
    "target_text": "", "weather_text": "", "current_soil_text": "", "parcel_profile_text": "",
}


def _fecha_corta(iso: str) -> str:
    """2026-12-09 -> 9 de diciembre (si no es una fecha, se deja como viene)."""
    try:
        d = datetime.strptime(str(iso)[:10], "%Y-%m-%d")
    except ValueError:
        return str(iso)
    return f"{d.day} de {_MESES[d.month - 1]}"


def tarjetas_prediccion_ml(payload: dict) -> list[TarjetaPrediccionML]:
    """Adapta la respuesta del servicio ML al texto breve que muestra el tablero."""
    result = []
    for prediction in payload.get("predictions", []):
        value = prediction.get("predicted_soil_moisture_pct")
        weather = prediction.get("weather_features") or {}
        if prediction.get("status") in ("ready", "ready_fallback"):
            estimate = f"{texto.fmt(round(value))} %" if value is not None else "Sin predicción"
            target_text = f"Para el {_fecha_corta(prediction['prediction_date'])}"
            if prediction["weather_source"] == "training_median_fallback":
                weather_text = "Clima de referencia: medianas aprendidas durante el entrenamiento"
            else:
                source = "Previsión" if prediction["weather_source"] == "open_meteo_forecast" else "Reanálisis"
                weather_text = (
                    f"{source} Open-Meteo ({prediction['weather_date']}): "
                    f"{weather['openmeteo_temperature_mean_c']:.1f} °C, "
                    f"{weather['openmeteo_precipitation_sum_mm']:.1f} mm lluvia, "
                    f"ET₀ {weather['openmeteo_et0_sum_mm']:.1f} mm"
                )
        else:
            estimate = "Sin datos"
            target_text = "Predicción no disponible"
            weather_text = ""
        crop = CULTIVOS.get(prediction["crop"], (prediction["crop"].capitalize(), 0))[0]
        soil = SUELOS.get(prediction["soil_type"], prediction["soil_type"])
        result.append({
            "parcel_id": str(prediction["parcel_id"]),
            "parcel_name": prediction["parcel_name"],
            "estimate_text": estimate,
            "target_text": target_text,
            "weather_text": weather_text,
            "current_soil_text": (
                f"Humedad actual de entrada: {prediction['synthetic_current_soil_moisture_pct']:.0f} % (simulada)"
            ),
            "parcel_profile_text": f"{crop} · {soil}",
        })
    return result


def normalizar(texto_libre: str) -> str:
    """Minúsculas y sin tildes, para comparar lo que se escribe en el buscador."""
    sin = unicodedata.normalize("NFD", texto_libre or "")
    return "".join(c for c in sin if unicodedata.category(c) != "Mn").lower().strip()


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


def tarjeta_sensor(
    session: Session, sensor: Sensor, parcela: str, ahora: Optional[datetime] = None
) -> TarjetaSensor:
    ultima = services.last_reading(session, sensor)
    etiqueta = f"SENSOR {sensor.id.upper()} · {parcela.upper()}"
    base: TarjetaSensor = {
        "id": sensor.id,
        "nombre": texto.label(sensor.type),
        "corto": NOMBRE_CORTO.get(sensor.type, texto.label(sensor.type)),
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

    sin_senal = services.is_stale(ultima, ahora)
    if sin_senal:
        # El último valor ya no es fiable: se atenúa y se dice cuánto lleva callado.
        estado_texto = "Sin señal"
        tendencia = f"Sin señal {texto.hace((services.minutes_since(ultima, ahora) or 0) * 60)}"
    else:
        estado_texto = texto.estado_texto(estado, sensor.type, lado)

    base.update(
        valor=valor,
        unidad=unidad,
        estado=estado,
        estado_texto=estado_texto,
        color=COLOR["tinta_muted"] if sin_senal else ESTADO[estado]["color"],
        color_valor=COLOR["tinta"] if estado == "ok" else ESTADO[estado]["color"],
        icono=ESTADO[estado]["icono"],
        tendencia=tendencia,
        svg=svg,
        eje_rango=eje,
    )
    return base


PARCELA_VACIA: TarjetaParcela = {
    "id": "", "nombre": "", "ilustracion": "", "meta": "", "zona": "", "carpeta": "", "en": [], "busqueda": "", "estado": "sin_datos", "estado_texto": "",
    "color": "", "sensores": [], "riego_titulo": "", "riego_detalle": "", "riego_color": "", "riego_clase": "r-neutro",
}

_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_larga(ahora: Optional[datetime] = None) -> str:
    d = (ahora or datetime.now(timezone.utc)).astimezone(ZoneInfo("Europe/Madrid"))
    return f"{_DIAS[d.weekday()]}, {d.day} de {_MESES[d.month - 1]}"


NOMBRE_CORTO = {"humedad_suelo": "Suelo", "temperatura": "Temperatura", "luminosidad": "Luz", "humedad_ambiente": "Aire"}


def ilustracion(cultivo: str, nombre: str) -> str:
    """Fondo de respaldo de una parcela (no necesita sesión, a diferencia de la foto): la foto de archivo de su
    cultivo y, si no está, el dibujo de backend/fotos.py como data: URI."""
    stock = fotos.foto_cultivo(cultivo)
    if stock:
        return ruta(stock)
    return "data:image/svg+xml;charset=utf-8," + quote(fotos.ilustracion(cultivo, nombre))


def clase_riego(decision: str) -> str:
    return "r-regar" if decision == "regar" else "r-no" if decision in ("no_regar", "esperar_lluvia") else "r-neutro"


def tablero(session: Session, ahora: Optional[datetime] = None, con_riego: bool = False, *,
            visible: set[int] | None = None, user: User | None = None) -> Tablero:
    ahora = ahora or datetime.now(timezone.utc)
    parcelas_db = session.exec(select(Parcel).order_by(Parcel.id)).all()
    sensores = session.exec(select(Sensor)).all()
    if visible is not None:
        parcelas_db = [p for p in parcelas_db if p.id in visible]
        sensores = [s for s in sensores if s.parcel_id in visible]
    nombre_parcela = {p.id: p.name for p in parcelas_db}
    sensor_por_id = {s.id: s for s in sensores}

    agr = agrupaciones(session, user, {p.id for p in parcelas_db})
    rutas = {n["clave"]: n["ruta"] for n in agr["nodos"]}
    parcelas: list[TarjetaParcela] = []
    cuentas = {"ok": 0, "vigilar": 0, "alerta": 0, "sin_datos": 0}
    for p in parcelas_db:
        suyos = sorted(
            (s for s in sensores if s.parcel_id == p.id),
            key=lambda s: (ORDEN_TIPOS.get(s.type, 9), s.id),
        )
        tarjetas = [tarjeta_sensor(session, s, p.name, ahora) for s in suyos]
        for t in tarjetas:
            cuentas[t["estado"]] += 1
        peor = max((t["estado"] for t in tarjetas), key=lambda e: GRAVEDAD[e], default="sin_datos")
        area = f"{texto.fmt(p.area_ha)} ha · " if p.area_ha else ""
        cultivo = CULTIVOS.get(p.crop, (p.crop.capitalize(), 0))[0]
        r_titulo = r_detalle = ""
        r_color = COLOR["bruma_muted"]
        r_clase = "r-neutro"
        if con_riego:
            try:
                rec = riego.recomendar(session, p)
                r_titulo, r_detalle = rec.titulo, rec.detalle
                if rec.mm:
                    r_titulo += f" · {texto.fmt(rec.mm)} mm"
                r_color = COLOR["warn"] if rec.decision == "regar" else COLOR["ok"] if rec.decision in ("no_regar", "esperar_lluvia") else COLOR["bruma_muted"]
                r_clase = clase_riego(rec.decision)
            except Exception:
                pass  # el riego es un extra: si falla no se tumba el tablero
        parcelas.append(
            {
                "id": str(p.id),
                "nombre": p.name,
                "ilustracion": ilustracion(p.crop, p.name),
                # Qué hay plantado, delante de la superficie y el sitio ("Olivo · 3,1 ha · Costa Tropical")
                "meta": (f"{cultivo.split(' (')[0]} · " if p.crop != "otro" else "") + f"{area}{p.location}",
                "zona": p.zone,
                "carpeta": agr["etiqueta"].get(p.id, ""),
                "en": agr["en"].get(p.id, []),
                "busqueda": normalizar(" ".join([p.name, p.location, p.zone, cultivo, *(rutas.get(k, "") for k in agr["en"].get(p.id, []))])),
                "estado": peor,
                "estado_texto": texto.estado_texto(peor, "", None) if peor != "alerta" else "En alerta",
                "color": COLOR_OSCURO[peor],
                "sensores": tarjetas,
                "riego_titulo": r_titulo,
                "riego_detalle": r_detalle,
                "riego_color": r_color,
                "riego_clase": r_clase,
            }
        )

    abiertas = session.exec(
        select(Alert).where(Alert.sensor_id.in_(sensor_por_id), ~services.seen_condition(user),
                            col(Alert.resolved).is_(False)).order_by(col(Alert.timestamp).desc())
    ).all()
    avisos: list[Aviso] = []
    revisables = visible_parcels(session, user, minimum="revisor") if user else set()
    for a in abiertas:
        s = sensor_por_id.get(a.sensor_id)
        if s is None:
            continue
        segundos = (ahora - services.to_utc(a.timestamp)).total_seconds()
        avisos.append(
            {
                "id": a.id,
                "puede_revisar": s.parcel_id in revisables,
                "titulo": services.alert_out(a, s).title,
                "mensaje": _sin_parcela(a.message, nombre_parcela.get(s.parcel_id, "")),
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
        "agrupaciones": agr["nodos"],
    }


# --- Pantalla de gestión (admin) -------------------------------------------


class FilaSensor(TypedDict):
    id: str
    tipo: str
    nombre: str  # "Humedad del suelo"
    unidad: str
    umbral_bajo: str
    umbral_alto: str
    rango_bajo: str
    rango_alto: str


class FilaParcela(TypedDict):
    id: int
    nombre: str
    ilustracion: str
    ubicacion: str
    zona: str
    area: str
    lat: str
    lon: str
    polygon: str  # JSON, "" si no hay contorno
    mapa_query: str  # lo que lleva el mapa para abrirse en esta parcela
    tiene_posicion: bool
    cultivo: str
    suelo: str
    kc: str
    invernadero: bool
    resumen_cultivo: str
    n_sensores: int
    sensores: list[FilaSensor]


def _num(v: Optional[float]) -> str:
    return "" if v is None else f"{v:g}"


def _resumen_cultivo(p: Parcel) -> str:
    cultivo = CULTIVOS.get(p.crop, (p.crop.capitalize(), 0))[0]
    suelo = SUELOS.get(p.soil_type, p.soil_type)
    return f"{cultivo} · {suelo} · kc {str(p.kc).replace('.', ',')}" + (" · invernadero" if p.indoor_cover else "")


def _mapa_query(p: Parcel) -> str:
    partes = []
    if p.lat is not None and p.lon is not None:
        partes.append(f"lat={p.lat}&lon={p.lon}")
    if p.polygon:
        partes.append("poly=" + quote(p.polygon, safe=""))
    return "&".join(partes)


def gestion(session: Session, visibles: set[int] | None = None) -> list[FilaParcela]:
    """Parcelas con sus sensores y umbrales, como texto listo para los formularios."""
    sensores: dict[int, list[Sensor]] = {}
    consulta_sensores = select(Sensor).order_by(Sensor.id)
    consulta_parcelas = select(Parcel).order_by(Parcel.id)
    if visibles is not None:
        consulta_sensores = consulta_sensores.where(Sensor.parcel_id.in_(visibles))
        consulta_parcelas = consulta_parcelas.where(Parcel.id.in_(visibles))
    for s in session.exec(consulta_sensores):
        sensores.setdefault(s.parcel_id, []).append(s)
    filas: list[FilaParcela] = []
    for p in session.exec(consulta_parcelas):
        propios = sensores.get(p.id, [])
        filas.append(
            FilaParcela(
                id=p.id,
                nombre=p.name,
                ilustracion=ilustracion(p.crop, p.name),
                ubicacion=p.location,
                zona=p.zone,
                area=_num(p.area_ha),
                lat=_num(p.lat),
                lon=_num(p.lon),
                polygon=p.polygon or "",
                mapa_query=_mapa_query(p),
                tiene_posicion=p.lat is not None and p.lon is not None,
                cultivo=p.crop,
                suelo=p.soil_type,
                kc=_num(p.kc),
                invernadero=p.indoor_cover,
                resumen_cultivo=_resumen_cultivo(p),
                n_sensores=len(propios),
                sensores=[
                    FilaSensor(
                        id=s.id,
                        tipo=s.type,
                        nombre=texto.label(s.type),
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


# --- Página de historial de un sensor ---------------------------------------


class Historial(TypedDict):
    existe: bool
    nombre: str
    etiqueta: str
    svg: str
    desde: str
    hasta: str
    minimo: str
    media: str
    maximo: str
    lecturas: str
    rango_texto: str
    hay_datos: bool


INTERVALOS = {"hour": "Últimas 48 horas · por horas", "day": "Últimos 30 días · por días"}


def _fecha(iso_texto: str) -> datetime:
    return datetime.fromisoformat(iso_texto.replace("Z", "+00:00"))


def _etiqueta_fecha(dt: datetime, intervalo: str) -> str:
    local = dt.astimezone(ZoneInfo("Europe/Madrid"))
    return local.strftime("%d/%m %H:%M") if intervalo == "hour" else local.strftime("%d/%m")


def historial(session: Session, sensor_id: str, intervalo: str = "hour") -> Historial:
    """Media, mínimo y máximo de un sensor por hora o por día, con la gráfica ya dibujada."""
    vacio: Historial = {
        "existe": False, "nombre": "", "etiqueta": "", "svg": "", "desde": "", "hasta": "",
        "minimo": "-", "media": "-", "maximo": "-", "lecturas": "0", "rango_texto": "", "hay_datos": False,
    }
    sensor = session.get(Sensor, sensor_id)
    if sensor is None:
        return vacio
    intervalo = intervalo if intervalo in INTERVALOS else "hour"
    parcela = session.get(Parcel, sensor.parcel_id)
    st = services.stats(session, sensor, intervalo)
    inicio, fin = _fecha(st.date_from), _fecha(st.date_to)
    ancho_cubo = timedelta(hours=1) if intervalo == "hour" else timedelta(days=1)
    total = (fin - inicio).total_seconds()

    puntos = []
    for b in st.buckets:
        centro = _fecha(b.start) + ancho_cubo / 2
        x = min(1.0, max(0.0, (centro - inicio).total_seconds() / total))
        puntos.append((x, b.avg, b.min, b.max))

    def cifra(v: float) -> str:
        valor, unidad = valor_y_unidad(sensor, v)
        return f"{valor} {unidad}".strip()

    resultado: Historial = {
        **vacio,
        "existe": True,
        "nombre": texto.label(sensor.type),
        "etiqueta": f"SENSOR {sensor.id.upper()} · {(parcela.name if parcela else '').upper()}",
        "desde": _etiqueta_fecha(inicio, intervalo),
        "hasta": _etiqueta_fecha(fin, intervalo),
        "lecturas": texto.fmt(st.count),
    }
    if sensor.range_low is not None and sensor.range_high is not None:
        resultado["rango_texto"] = f"Tempero, {cifra(sensor.range_low)} a {cifra(sensor.range_high)}"
    if not puntos:
        return resultado

    todos = [p[2] for p in puntos] + [p[3] for p in puntos]
    rango = (sensor.range_low, sensor.range_high) if sensor.range_low is not None and sensor.range_high is not None else None
    escala = _escala(todos, sensor)
    ultimo_estado = services.state_of(sensor, puntos[-1][1])
    resultado.update(
        hay_datos=True,
        minimo=cifra(st.min),
        media=cifra(st.avg),
        maximo=cifra(st.max),
        svg=historico_svg(
            puntos, escala, rango, lambda v: valor_y_unidad(sensor, v)[0],
            color_final=ESTADO[ultimo_estado]["color"],
        ),
    )
    return resultado


# --- Ficha de una parcela (/parcela/<id>) --------------------------------------------

DIAS_SEMANA = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


class DiaFicha(TypedDict):
    dia: str  # "lun 1"
    icono: str  # "sol", "sol_nube", "nube", "niebla", "lluvia", "nieve" o "tormenta"
    descripcion: str
    maxima: str
    minima: str
    lluvia: str
    prob: str


class SensorFicha(TypedDict):
    id: str
    nombre: str
    valor: str
    unidad: str
    estado_texto: str
    color: str


class Ficha(TypedDict):
    existe: bool
    id: str
    nombre: str
    zona: str
    meta: str
    cultivo: str
    tiene_posicion: bool
    riego_titulo: str
    riego_detalle: str
    riego_color: str
    riego_clase: str
    hay_tiempo: bool
    dias: list[DiaFicha]
    sensores: list[SensorFicha]
    tarjetas: list[TarjetaSensor]  # las tarjetas completas (con gráfica y tendencia)
    estado: str  # el peor estado de sus sensores
    estado_texto: str
    grafica: str  # dirección del iframe con la gráfica
    foto: str  # dirección del iframe con la foto de la finca
    diario: str  # dirección del iframe con el diario de la parcela
    gemelo: str  # dirección del iframe con el gemelo digital 3D
    exportar: str  # dirección del iframe con la descarga de datos y el informe


FICHA_VACIA: Ficha = {
    "existe": False, "id": "", "nombre": "", "zona": "", "meta": "", "cultivo": "", "tiene_posicion": False,
    "riego_titulo": "", "riego_detalle": "", "riego_color": COLOR["bruma_muted"], "riego_clase": "r-neutro", "hay_tiempo": False,
    "dias": [], "sensores": [], "tarjetas": [], "estado": "sin_datos", "estado_texto": "", "grafica": "", "foto": "", "diario": "", "gemelo": "", "exportar": "",
}


def icono_tiempo(codigo: Optional[int]) -> str:
    """Icono para un código del tiempo de la OMM (el que da Open-Meteo)."""
    if codigo is None or codigo == 0:
        return "sol"
    if codigo in (1, 2):
        return "sol_nube"
    if codigo == 3:
        return "nube"
    if codigo in (45, 48):
        return "niebla"
    if 71 <= codigo <= 77 or codigo in (85, 86):
        return "nieve"
    if codigo >= 95:
        return "tormenta"
    return "lluvia"  # llovizna (51-57), lluvia (61-67) y chubascos (80-82)


def _dia_ficha(d: tiempo.DiaTiempo) -> DiaFicha:
    f = datetime.strptime(d.fecha, "%Y-%m-%d")
    grados = lambda v: "-" if v is None else f"{texto.fmt(round(v))}°"
    return {
        "dia": f"{DIAS_SEMANA[f.weekday()]} {f.day}",
        "icono": icono_tiempo(d.codigo),
        "descripcion": d.descripcion,
        "maxima": grados(d.temp_max),
        "minima": grados(d.temp_min),
        "lluvia": f"{texto.fmt(d.lluvia_mm)} mm" if d.lluvia_mm >= 0.1 else "Sin lluvia",
        "prob": f"{d.prob_lluvia} %" if d.prob_lluvia is not None else "",
    }


def ficha(session: Session, parcel_id: int, con_tiempo: bool = True) -> Ficha:
    """Todo lo de la página de una parcela. Si el id no existe, `existe` es False."""
    p = session.get(Parcel, parcel_id) if parcel_id else None
    if p is None:
        return dict(FICHA_VACIA)  # type: ignore[return-value]
    sensores = sorted(
        session.exec(select(Sensor).where(Sensor.parcel_id == p.id)).all(),
        key=lambda s: (ORDEN_TIPOS.get(s.type, 9), s.id),
    )
    ahora = datetime.now(timezone.utc)
    tarjetas = [tarjeta_sensor(session, s, p.name, ahora) for s in sensores]

    out: Ficha = dict(FICHA_VACIA)  # type: ignore[assignment]
    area = f"{texto.fmt(p.area_ha)} ha · " if p.area_ha else ""
    out.update(
        existe=True,
        id=str(p.id),
        nombre=p.name,
        zona=p.zone,
        # Qué hay plantado, cuánto mide y dónde: lo que distingue esta finca de las demás
        meta=(f"{CULTIVOS.get(p.crop, (p.crop.capitalize(), 0))[0].split(' (')[0]} · " if p.crop != "otro" else "")
        + f"{area}{p.location}",
        cultivo=_resumen_cultivo(p),
        tiene_posicion=p.lat is not None and p.lon is not None,
        sensores=[
            {"id": t["id"], "nombre": t["nombre"], "valor": t["valor"], "unidad": t["unidad"],
             "estado_texto": t["estado_texto"], "color": t["color"]}
            for t in tarjetas
        ],
        tarjetas=tarjetas,
        estado=(peor := max((t["estado"] for t in tarjetas), key=lambda e: GRAVEDAD[e], default="sin_datos")),
        estado_texto=texto.estado_texto(peor, "", None) if peor != "alerta" else "En alerta",
        grafica=ruta(f"/grafica.html?parcel={p.id}"),
        foto=ruta(f"/foto-parcela.html?parcel={p.id}"),
        diario=ruta(f"/diario-parcela.html?parcel={p.id}"),
        gemelo=ruta(f"/gemelo-parcela.html?parcel={p.id}"),
        exportar=ruta(f"/exportar-parcela.html?parcel={p.id}"),
    )
    if con_tiempo:
        try:
            rec = riego.recomendar(session, p)
            out["riego_titulo"] = rec.titulo + (f" · {texto.fmt(rec.mm)} mm" if rec.mm else "")
            out["riego_detalle"] = rec.detalle
            out["riego_clase"] = clase_riego(rec.decision)
            out["riego_color"] = (
                COLOR["warn"] if rec.decision == "regar"
                else COLOR["ok"] if rec.decision in ("no_regar", "esperar_lluvia") else COLOR["bruma_muted"]
            )
            if out["tiene_posicion"]:
                dias = tiempo.semana(p.lat, p.lon, 7)  # type: ignore[arg-type]
                if dias:
                    out["dias"] = [_dia_ficha(d) for d in dias]
                    out["hay_tiempo"] = True
        except Exception:
            pass  # el tiempo es un extra: si falla, la ficha sale igual
    return out


def _sin_parcela(mensaje: str, parcela: str) -> str:
    """Quita el "Parcela · " del principio: el nombre ya sale en la tarjeta."""
    if parcela and mensaje.startswith(parcela + " · "):
        mensaje = mensaje[len(parcela) + 3:]
    return mensaje[:1].upper() + mensaje[1:]
