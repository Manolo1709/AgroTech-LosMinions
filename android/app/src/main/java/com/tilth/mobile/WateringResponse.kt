package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject

@Composable
internal fun WateringResponse(api: TilthApi?, parcel: JSONObject, eventId: Int, offline: Boolean,
    locate: (String) -> Unit) {
    var result by remember(api, eventId) { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    LaunchedEffect(api, eventId, offline, retry) {
        if (offline) return@LaunchedEffect
        error = ""
        try {
            result = if (api == null) demoResponse(parcel, eventId)
                else api.request("/parcels/${parcel.optInt("id")}/watering-response/$eventId") as JSONObject
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (problem: Exception) {
            error = if (problem is ApiError && problem.status == 404) "La comprobación no está disponible en este servidor."
                else problem.message ?: "No se pudo consultar la comprobación."
        }
    }
    PanelHeading("Respuesta al riego")
    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
    if (api == null) Text("Lecturas de ejemplo", color = InkMuted)
    if (offline) {
        Text("Conéctate para comprobar las lecturas del riego.", color = InkMuted)
        return
    }
    if (error.isNotBlank()) {
        ErrorText(error)
        TextButton(onClick = { retry++ }) { Text("Reintentar") }
        return
    }
    val data = result
    if (data == null) {
        LinearProgressIndicator(Modifier.fillMaxWidth())
        return
    }
    Text("Riego registrado · ${localTime(data.string("t"))}", color = InkMuted)
    when (data.string("status")) {
        "waiting" -> {
            Text("Deja que lleguen las lecturas posteriores. Podrás revisar el riego a partir de ${localTime(data.string("available_at"))}.")
            TextButton(onClick = { retry++ }) { Text("Actualizar") }
        }
        "overlap" -> Text("Hay otro riego registrado cerca de esta hora. La gráfica de la parcela te permite revisar ambos juntos.")
        "no_sensors" -> Text("La parcela necesita un sensor de humedad del suelo para hacer la comparación.")
        "ready" -> {
            Text("Compara la última hora antes del riego con las lecturas entre 30 minutos y 3 horas después. La lluvia y otras condiciones también pueden afectar al resultado.",
                color = InkMuted)
            for (sensor in data.objects("sensors")) {
                val before = sensor.optDouble("before").takeIf(Double::isFinite)
                val after = sensor.optDouble("after").takeIf(Double::isFinite)
                val unit = sensor.string("unit")
                val state = when (sensor.string("status")) {
                    "up" -> 1 to "Subió la humedad"
                    "down" -> 3 to "Bajó la humedad"
                    "stable" -> 2 to "Cambió poco"
                    "measured" -> 0 to "Lecturas comparadas"
                    else -> 0 to "Faltan lecturas"
                }
                Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text(sensor.string("label"), style = MaterialTheme.typography.titleMedium)
                        Text(sensor.string("id"), style = MaterialTheme.typography.labelMedium, color = InkMuted)
                        StateTag(state.first, state.second)
                        if (before != null) Text("Antes · ${displayNumber(before)} $unit")
                        if (after != null) Text("Después · ${displayNumber(after)} $unit")
                        if (sensor.string("id").isNotBlank()) TextButton(onClick = { locate(sensor.string("id")) }) {
                            Text("Localizar sensor")
                        }
                    }
                }
            }
        }
    }
}

private fun demoResponse(parcel: JSONObject, eventId: Int): JSONObject {
    val event = parcel.objects("demo_journal").firstOrNull { it.optInt("id") == eventId }
    val sensors = parcel.objects("sensors").filter { it.string("type") == "humedad_suelo" }
    val sample = sensors.mapIndexed { index, sensor ->
        val before = sensor.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite) ?: 18.0
        JSONObject().put("id", sensor.string("id")).put("label", if (index == 0) "Sector norte" else "Sector sur")
            .put("unit", sensor.string("unit")).put("before", before).put("after", before + if (index == 0) 4.0 else .5)
            .put("status", if (index == 0) "up" else "stable")
    }
    return JSONObject().put("t", event?.string("t").orEmpty()).put("status", if (sample.isEmpty()) "no_sensors" else "ready")
        .put("sensors", JSONArray(sample))
}
