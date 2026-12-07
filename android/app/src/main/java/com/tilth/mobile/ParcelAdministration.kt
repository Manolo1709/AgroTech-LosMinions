package com.tilth.mobile

import android.net.Uri
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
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
internal fun ManageParcelSensors(api: TilthApi, parcel: JSONObject, enabled: Boolean, submit: Submit, removed: () -> Unit) {
    val parcelId = parcel.optInt("id")
    var editingId by remember(parcelId) { mutableStateOf<String?>(null) }
    var creating by remember(parcelId) { mutableStateOf(false) }
    var deleteParcel by remember(parcelId) { mutableStateOf(false) }
    PanelHeading("Administrar parcela")
    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
    FieldAction(onClick = { creating = true }, enabled = enabled) { Text("Crear sensor") }
    for (sensor in parcel.objects("sensors")) {
        FieldAction(onClick = { editingId = sensor.string("id") }, enabled = enabled) {
            Text("${sensorLabel(sensor.string("type"))} · ${sensor.string("id")}")
        }
    }
    val hasSensors = parcel.objects("sensors").isNotEmpty()
    TextButton(onClick = { deleteParcel = true }, enabled = enabled && !hasSensors) { Text("Borrar parcela") }
    if (hasSensors) Text("Borra primero los sensores para poder eliminar la parcela.", color = InkMuted)
    if (creating) EditSensor(parcelId, null, enabled, submit) { creating = false }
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
        if (sensor != null) EditSensor(parcelId, sensor, enabled, submit) { editingId = null }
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

@Composable
private fun EditSensor(parcel: Int, sensor: JSONObject?, enabled: Boolean, submit: Submit, close: () -> Unit) {
    val kinds = listOf("temperatura" to "°C", "humedad_suelo" to "%", "humedad_ambiente" to "%", "luminosidad" to "lx")
    val existing = sensor != null
    var id by remember { mutableStateOf(sensor?.string("id").orEmpty()) }
    var type by remember { mutableStateOf(sensor?.string("type") ?: kinds.first().first) }
    var unit by remember { mutableStateOf(sensor?.string("unit") ?: kinds.first().second) }
    var description by remember { mutableStateOf(sensor?.string("description").orEmpty()) }
    var confirm by remember { mutableStateOf(false) }
    val path = if (existing) "/sensors/${Uri.encode(id)}" else "/sensors"
    if (confirm) {
        ConfirmParcelAction("¿Borrar el sensor $id?", "Se elimina su historial de lecturas.", enabled, { confirm = false }) {
            submit(path, "DELETE", null, close)
        }
        return
    }
    AlertDialog(
        onDismissRequest = { if (enabled) close() },
        title = { Text(if (existing) "Editar sensor $id" else "Crear sensor") },
        text = {
            Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(6.dp)) {
                if (!existing) OutlinedTextField(id, { id = it }, label = { Text("Identificador") }, singleLine = true)
                HistoryChoice(sensorLabel(type), (kinds.map { it.first } + type).distinct().map { it to sensorLabel(it) }) { choice ->
                    type = choice
                    kinds.firstOrNull { it.first == choice }?.let { unit = it.second }
                }
                OutlinedTextField(unit, { unit = it.take(12) }, label = { Text("Unidad") }, singleLine = true)
                OutlinedTextField(description, { description = it.take(200) }, label = { Text("Descripción") })
                if (existing) TextButton(onClick = { confirm = true }, enabled = enabled) { Text("Borrar sensor") }
            }
        },
        confirmButton = {
            TextButton(enabled = enabled && unit.isNotBlank() && (existing || id.trim().matches(Regex("[a-z0-9][a-z0-9_-]{1,19}"))),
                onClick = {
                    val body = JSONObject().put("type", type).put("unit", unit.trim()).put("description", description.trim())
                    if (!existing) body.put("id", id.trim()).put("parcel_id", parcel)
                    submit(path, if (existing) "PATCH" else "POST", body, close)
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
