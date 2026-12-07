package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.time.Duration
import java.time.Instant

private data class FieldSensor(val parcel: JSONObject, val data: JSONObject) {
    val battery = data.optDouble("battery_pct").takeIf { it.isFinite() && it in 0.0..100.0 }
    val last = data.optJSONObject("last")
    val level = when {
        data.optBoolean("stale") || last == null -> 3
        battery != null && battery <= 20 -> 2
        else -> 1
    }
}

internal fun sensorSource(sensor: JSONObject, demo: Boolean): String = when {
    demo -> "Datos de demostración"
    sensor.string("source") == "arduino" || sensor.string("id").startsWith("arduino-") -> "Sensor Arduino · Medición"
    sensor.string("source") == "open_meteo" || sensor.string("id").matches(Regex("r10[1-4][ths]")) ->
        "Open-Meteo · Dato estimado"
    sensor.string("source") == "device" -> "Sensor de la parcela · Medición"
    else -> "Origen sin especificar"
}

internal fun readingAge(timestamp: String, now: Instant): String? {
    val time = fieldInstant(timestamp) ?: return null
    val age = Duration.between(time, now).toMinutes().coerceAtLeast(0)
    return when {
        age < 1 -> "Última lectura hace menos de un minuto"
        age < 60 -> "Última lectura hace $age min"
        age < 1440 -> "Última lectura hace ${age / 60} h"
        else -> "Última lectura hace ${age / 1440} d"
    }
}

@Composable
internal fun FieldSensors(
    parcels: List<JSONObject>, api: TilthApi?, generated: String, openMap: (Int, String) -> Unit,
) {
    val list = remember(parcels) {
        parcels.flatMap { parcel -> parcel.objects("sensors").map { FieldSensor(parcel, it) } }
            .sortedWith(compareByDescending<FieldSensor> { it.level }
                .thenBy { it.parcel.string("name") }.thenBy { it.data.string("id") })
    }
    var filter by rememberSaveable { mutableIntStateOf(0) }
    var parcelId by rememberSaveable { mutableIntStateOf(0) }
    val now = fieldClock(api, generated)
    PanelHeading("Estado de los sensores")
    val scope = list.filter { parcelId == 0 || it.parcel.optInt("id") == parcelId }
    HistoryChoice(parcels.firstOrNull { it.optInt("id") == parcelId }?.string("name") ?: "Todas las parcelas",
        listOf(0 to "Todas las parcelas") + parcels.map { it.optInt("id") to it.string("name") }) { parcelId = it }
    HistoryChoice(when (filter) { 3 -> "Sin datos o señal"; 2 -> "Batería baja"; 1 -> "Con lecturas"; else -> "Todos los sensores" },
        listOf(0 to "Todos los sensores", 3 to "Sin datos o señal", 2 to "Batería baja", 1 to "Con lecturas")) { filter = it }
    val visible = scope.filter { filter == 0 || (filter == 2 && it.battery?.let { v -> v <= 20 } == true) || it.level == filter }
    if (visible.isEmpty()) Text("No hay sensores con estos filtros.", color = InkMuted)
    for (sensor in visible) {
        val data = sensor.data
        val id = data.string("id")
        val reading = sensor.last?.optDouble("value")?.takeIf(Double::isFinite)
        Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                StateTag(sensor.level, when {
                    data.optBoolean("stale") -> "Sin señal reciente"
                    sensor.last == null -> "Sin datos"
                    sensor.level == 2 -> "Batería baja"
                    else -> "Con lecturas"
                })
                Text(sensorLabel(data.string("type")), style = MaterialTheme.typography.titleLarge)
                Text("${sensor.parcel.string("name")} · $id", color = InkMuted)
                if (reading != null) Text("${displayNumber(reading)} ${data.string("unit")}")
                if (sensor.last != null) {
                    Text(sensorSource(data, api == null), color = InkMuted)
                    readingAge(sensor.last.string("timestamp"), now)?.let { Text(it) }
                }
                if (sensor.battery != null) Text("Batería · ${displayNumber(sensor.battery, 0)} %", color = InkMuted)
                if (id.isNotBlank()) FieldAction(onClick = { openMap(sensor.parcel.optInt("id"), id) }) { Text("Localizar en el mapa") }
            }
        }
    }
}
