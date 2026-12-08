package com.tilth.mobile

import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject

@Composable
internal fun SampleParcels(api: TilthApi, enabled: Boolean, submit: Submit) {
    var status by remember(api) { mutableStateOf<JSONObject?>(null) }
    var failure by remember(api) { mutableStateOf(false) }
    var revision by remember(api) { mutableIntStateOf(0) }
    var confirm by remember { mutableStateOf(false) }
    LaunchedEffect(api, revision) {
        try {
            failure = false
            status = api.request("/datos-reales") as JSONObject
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            failure = true
        }
    }
    Text("Datos de ejemplo de Open-Meteo")
    Text("Estas parcelas se crean en el servidor y aparecen en el tablero.", color = InkMuted)
    val sample = status
    when {
        failure -> {
            ErrorText("No se pudieron cargar las parcelas de ejemplo.")
            FieldAction(onClick = { revision++ }, enabled = enabled) { Text("Reintentar") }
        }
        sample == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
        !sample.optBoolean("identidad_verificada") ->
            Text("El servidor necesita una actualización para gestionar estas parcelas desde Android.", color = InkMuted)
        else -> {
            val installed = sample.objects("parcelas").filter { it.optBoolean("existe") }
            if (installed.isEmpty()) Text("Aún no hay parcelas de ejemplo.")
            else Text("${installed.size} parcelas · ${sample.optInt("lecturas")} lecturas")
            FieldAction(onClick = { submit("/datos-reales", "POST", null) { revision++ } },
                enabled = enabled && !sample.optBoolean("creadas")) { Text("Cargar parcelas de ejemplo") }
            if (installed.isNotEmpty()) FieldAction(onClick = { confirm = true }, enabled = enabled) {
                Text("Quitar parcelas de ejemplo")
            }
        }
    }
    if (confirm) ConfirmParcelAction("¿Quitar las parcelas de ejemplo?",
        "Se eliminan sus lecturas y los cambios hechos en esas parcelas.", enabled, { confirm = false }) {
        submit("/datos-reales", "DELETE", null) { confirm = false; revision++ }
    }
}

@Composable
internal fun ManageParcelSensors(
    api: TilthApi, parcel: JSONObject, enabled: Boolean, mayDeleteParcel: Boolean,
    error: String, submit: Submit, removed: () -> Unit,
) {
    val parcelId = parcel.optInt("id")
    var editingId by rememberSaveable(parcelId) { mutableStateOf<String?>(null) }
    var draftId by rememberSaveable(parcelId) { mutableStateOf<String?>(null) }
    var sensorToPlace by rememberSaveable(parcelId) { mutableStateOf<String?>(null) }
    var initialLatitude by rememberSaveable(parcelId) { mutableStateOf<Double?>(null) }
    var initialLongitude by rememberSaveable(parcelId) { mutableStateOf<Double?>(null) }
    var deleteParcel by remember(parcelId) { mutableStateOf(false) }
    var notice by rememberSaveable(parcelId) { mutableStateOf("") }

    fun place(id: String, latitude: Double? = null, longitude: Double? = null) {
        initialLatitude = latitude
        initialLongitude = longitude
        sensorToPlace = id
    }

    PanelHeading("Administrar sensores")
    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
    if (notice.isNotBlank()) Text(notice, color = Forest)
    FieldAction(onClick = {
        notice = ""
        draftId = java.util.UUID.randomUUID().toString().replace("-", "").take(15)
    }, enabled = enabled) { Text("Añadir sensor") }
    for (sensor in parcel.objects("sensors")) {
        FieldAction(onClick = { editingId = sensor.string("id") }, enabled = enabled) {
            Text("${sensorLabel(sensor.string("type"))} · ${sensor.string("id")}")
        }
    }
    if (mayDeleteParcel) {
        val hasSensors = parcel.objects("sensors").isNotEmpty()
        TextButton(onClick = { deleteParcel = true }, enabled = enabled && !hasSensors) { Text("Borrar parcela") }
        if (hasSensors) Text("Borra primero los sensores para poder eliminar la parcela.", color = InkMuted)
    }
    draftId?.let { draft ->
        AddSensor(parcelId, draft, enabled, error, submit, { draftId = null }) { id ->
            draftId = null
            place(id)
        }
    }
    sensorToPlace?.let { id ->
        val lat = initialLatitude ?: parcel.optDouble("lat").takeIf(Double::isFinite)
        val lon = initialLongitude ?: parcel.optDouble("lon").takeIf(Double::isFinite)
        ParcelMap(
            lat, lon, dismiss = {
                sensorToPlace = null
                notice = "Puedes colocar el sensor $id más tarde desde esta pantalla."
            },
            existingOutline = parcel.optJSONArray("polygon"),
            sensorName = id, allowSelection = enabled, selectionError = error,
        ) { latitude, longitude ->
            val position = JSONObject().put("lat", latitude).put("lon", longitude)
            submit("/sensors/${Uri.encode(id)}", "PATCH", position) {
                sensorToPlace = null
                notice = "Posición de $id guardada."
            }
        }
    }
    editingId?.let { sensorId ->
        val loadedSensor by produceState<Result<JSONObject>?>(null, api, parcelId, sensorId) {
            value = try {
                val sensors = (api.request("/parcels/$parcelId/sensors") as JSONArray).objects()
                Result.success(sensors.first { it.string("id") == sensorId })
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (problem: Exception) {
                Result.failure(problem)
            }
        }
        val loaded = loadedSensor
        val sensor = loaded?.getOrNull()
        if (sensor != null) EditSensor(sensor, enabled, error, submit, { editingId = null }) {
            editingId = null
            place(sensorId, sensor.optDouble("lat").takeIf(Double::isFinite),
                sensor.optDouble("lon").takeIf(Double::isFinite))
        }
        else AlertDialog(
            onDismissRequest = { editingId = null },
            title = { Text("Editar sensor") },
            text = {
                if (loaded == null) LinearProgressIndicator(Modifier.fillMaxWidth())
                else ErrorText("No se pudieron cargar los datos del sensor.")
            },
            confirmButton = { TextButton(onClick = { editingId = null }) { Text("Cerrar") } },
        )
    }
    if (deleteParcel) ConfirmParcelAction("¿Borrar ${parcel.string("name")}?",
        "Se elimina el historial de esta parcela. Primero tienes que retirar sus sensores.", enabled, { deleteParcel = false }) {
        submit("/parcels/$parcelId", "DELETE", null) { deleteParcel = false; removed() }
    }
}

private enum class SensorKind(
    val key: String, val prefix: String, val unit: String,
    val thresholdLow: Double?, val thresholdHigh: Double?, val rangeLow: Double?, val rangeHigh: Double?,
) {
    Temperature("temperatura", "t", "ºC", 5.0, 35.0, 16.0, 28.0),
    SoilHumidity("humedad_suelo", "hs", "%", 20.0, 70.0, 30.0, 60.0),
    AirHumidity("humedad_ambiente", "ha", "%", 30.0, 90.0, 40.0, 75.0),
    Light("luminosidad", "l", "lux", null, 100000.0, null, null),
}

@Composable
private fun AddSensor(parcel: Int, draft: String, enabled: Boolean, error: String,
    submit: Submit, close: () -> Unit, created: (String) -> Unit) {
    var kind by rememberSaveable(draft) { mutableStateOf(SensorKind.Temperature) }
    AlertDialog(
        onDismissRequest = { if (enabled) close() },
        title = { Text("Añadir sensor") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("¿Qué mide el sensor?")
                HistoryChoice(sensorLabel(kind.key), SensorKind.entries.map { it to sensorLabel(it.key) }) { kind = it }
                Text("Tilth asigna el código, la unidad y los límites iniciales.", color = InkMuted)
                ErrorText(error)
            }
        },
        confirmButton = {
            TextButton(enabled = enabled, onClick = {
                val id = "${kind.prefix}-$draft"
                val body = JSONObject().put("id", id).put("parcel_id", parcel).put("type", kind.key)
                    .put("unit", kind.unit).put("threshold_low", kind.thresholdLow ?: JSONObject.NULL)
                    .put("threshold_high", kind.thresholdHigh ?: JSONObject.NULL)
                    .put("range_low", kind.rangeLow ?: JSONObject.NULL).put("range_high", kind.rangeHigh ?: JSONObject.NULL)
                submit("/sensors", "POST", body) { created(id) }
            }) { Text("Añadir") }
        },
        dismissButton = { TextButton(onClick = close, enabled = enabled) { Text("Cancelar") } },
    )
}

@Composable
private fun EditSensor(sensor: JSONObject, enabled: Boolean, error: String, submit: Submit,
    close: () -> Unit, place: () -> Unit) {
    val id = sensor.string("id")
    var type by remember(id) { mutableStateOf(sensor.string("type")) }
    var unit by remember(id) { mutableStateOf(sensor.string("unit")) }
    var description by remember(id) { mutableStateOf(sensor.string("description")) }
    var confirm by remember(id) { mutableStateOf(false) }
    val path = "/sensors/${Uri.encode(id)}"
    if (confirm) {
        ConfirmParcelAction("¿Borrar el sensor $id?", "Se elimina su historial de lecturas.", enabled, { confirm = false }) {
            submit(path, "DELETE", null, close)
        }
        return
    }
    AlertDialog(
        onDismissRequest = { if (enabled) close() },
        title = { Text("Editar sensor $id") },
        text = {
            Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                HistoryChoice(sensorLabel(type), (SensorKind.entries.map { it.key } + type).distinct().map { it to sensorLabel(it) }) { choice ->
                    type = choice
                    SensorKind.entries.firstOrNull { it.key == choice }?.let { unit = it.unit }
                }
                OutlinedTextField(unit, { unit = it.take(12) }, label = { Text("Unidad") }, singleLine = true)
                OutlinedTextField(description, { description = it.take(200) }, label = { Text("Descripción") })
                ErrorText(error)
                TextButton(onClick = place, enabled = enabled) { Text("Colocar en el mapa") }
                TextButton(onClick = { confirm = true }, enabled = enabled) { Text("Borrar sensor") }
            }
        },
        confirmButton = {
            TextButton(enabled = enabled && unit.isNotBlank(), onClick = {
                val body = JSONObject().put("type", type).put("unit", unit.trim()).put("description", description.trim())
                submit(path, "PATCH", body, close)
            }) { Text("Guardar") }
        },
        dismissButton = { TextButton(onClick = close, enabled = enabled) { Text("Cancelar") } },
    )
}

@Composable
private fun ConfirmParcelAction(title: String, message: String, enabled: Boolean, close: () -> Unit, confirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = { if (enabled) close() },
        title = { Text(title) }, text = { Text(message) },
        confirmButton = { TextButton(onClick = confirm, enabled = enabled) { Text("Eliminar") } },
        dismissButton = { TextButton(onClick = close, enabled = enabled) { Text("Cancelar") } },
    )
}
