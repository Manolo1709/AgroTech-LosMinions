package com.tilth.mobile

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject
import java.time.ZonedDateTime
import java.time.Instant
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.Locale

@Composable
internal fun rememberParcelList(api: TilthApi?, path: String, enabled: Boolean, version: Any): List<JSONObject>? {
    var items by remember(api, path) { mutableStateOf<List<JSONObject>?>(null) }
    LaunchedEffect(api, path, enabled, version) {
        if (api == null || !enabled) return@LaunchedEffect
        items = try {
            (api.request(path) as JSONArray).objects()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            emptyList()
        }
    }
    return items
}

@Composable
internal fun ForecastCard(api: TilthApi?, parcel: JSONObject, offline: Boolean) {
    val id = parcel.optInt("id")
    val remoteDays = rememberParcelList(api, "/parcels/$id/weather?days=7", !offline, Unit)
    val days = if (api == null) parcel.objects("demo_weather") else remoteDays
    PanelHeading("Tiempo de los próximos 7 días")
    if (api != null) Text("Previsión de Open-Meteo", color = InkMuted, style = MaterialTheme.typography.labelLarge)
    when {
        offline -> Text("Conéctate para ver la previsión.", color = InkMuted)
        days == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
        days.isEmpty() -> Text("No hay previsión disponible para esta parcela.", color = InkMuted)
        else -> Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for (day in days) {
                val date = day.string("fecha")
                val label = runCatching {
                    LocalDate.parse(date).format(DateTimeFormatter.ofPattern("EEE d/M", Locale.forLanguageTag("es-ES")))
                }.getOrDefault(date)
                val rain = day.optDouble("lluvia_mm", 0.0)
                val minimum = day.optDouble("temp_min").takeIf(Double::isFinite)
                val maximum = day.optDouble("temp_max").takeIf(Double::isFinite)
                val probability = day.optInt("prob_lluvia", -1)
                val description = day.string("descripcion")
                val icon = when (day.optInt("codigo", -1)) {
                    0 -> "☀️"
                    1, 2 -> "⛅"
                    3 -> "☁️"
                    45, 48 -> "🌫️"
                    in 71..77, 85, 86 -> "❄️"
                    in 95..99 -> "⛈️"
                    in 51..82 -> "🌧️"
                    else -> if (rain > 0) "🌧️" else "⛅"
                }
                Surface(color = FieldPaper, shape = FieldShape) {
                    Column(Modifier.widthIn(min = 116.dp).padding(10.dp), horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        Text(label, color = Forest, style = MaterialTheme.typography.labelLarge)
                        Text(icon, style = MaterialTheme.typography.headlineSmall)
                        Text(listOfNotNull(maximum, minimum).joinToString(" / ") { "${displayNumber(it, 0)}°" }.ifBlank { "—" },
                            style = MaterialTheme.typography.titleMedium, color = Forest)
                        if (description.isNotBlank()) Text(description, style = MaterialTheme.typography.labelMedium, color = InkMuted)
                        Text(if (probability in 0..100) "$probability % de lluvia" else "${displayNumber(rain)} mm",
                            style = MaterialTheme.typography.labelMedium, color = InkMuted)
                    }
                }
            }
        }
    }
}

@Composable
internal fun ParcelJournal(api: TilthApi?, parcel: JSONObject, canWrite: Boolean, admin: Boolean, enabled: Boolean,
    submit: Submit, generated: String, openResponse: (Int) -> Unit) {
    val id = parcel.optInt("id")
    var version by remember(id) { mutableIntStateOf(0) }
    var mode by remember(id) { mutableStateOf("nota") }
    var note by remember(id) { mutableStateOf("") }
    var amount by remember(id) { mutableStateOf("") }
    var wateredArea by remember(id) { mutableStateOf("") }
    var start by remember(id) { mutableStateOf<ZonedDateTime?>(null) }
    var confirm by remember(id) { mutableStateOf<(() -> Unit)?>(null) }
    val remoteEntries = rememberParcelList(api, "/parcels/$id/log", enabled, version)
    val remotePlans = rememberParcelList(api, "/parcels/$id/irrigations", enabled, version)
    val entries = if (api == null) parcel.objects("demo_journal") else remoteEntries
    val plans = if (api == null) parcel.objects("demo_plans") else remotePlans
    var clock by remember { mutableStateOf(fieldClock(api, generated)) }
    val accessCheck = remember(id, mode) { fieldClock(api, generated) }
    val areaEnabled = if (mode == "riego" && canWrite) {
        rememberWateringLog(api, parcel, !enabled, accessCheck.minusSeconds(60), accessCheck.plusMillis(1), version).supportsArea
    } else false
    LaunchedEffect(api, plans) {
        if (api == null || plans.orEmpty().none { it.string("status") == "pendiente" }) return@LaunchedEffect
        while (true) {
            clock = Instant.now()
            delay(15_000)
        }
    }
    val mm = amount.replace(',', '.').toDoubleOrNull()?.takeIf(Double::isFinite)
    val area = wateredArea.replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() && it > 0 }
    val totalArea = parcel.optDouble("area_ha").takeIf { it.isFinite() && it > 0 }
    val context = LocalContext.current
    if (confirm != null) AlertDialog(
        onDismissRequest = { confirm = null }, title = { Text("Confirmar acción") },
        confirmButton = { TextButton(onClick = { confirm?.invoke(); confirm = null }) { Text("Confirmar") } },
        dismissButton = { TextButton(onClick = { confirm = null }) { Text("Volver") } },
    )
    PanelHeading("Diario y riegos")
    if (canWrite) {
        val modes = mapOf("nota" to "Nota", "riego" to "Riego", "programar" to "Programar")
        HistoryChoice(modes.getValue(mode), modes.toList()) { mode = it }
        OutlinedTextField(note, { note = it.take(200) }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Nota") }, enabled = enabled)
        if (mode != "nota") OutlinedTextField(amount, { amount = it }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Agua en mm") }, singleLine = true, enabled = enabled,
            keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal))
        if (mode == "riego") OutlinedTextField(wateredArea, { wateredArea = it }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Superficie regada en ha (opcional)") }, singleLine = true, enabled = enabled && areaEnabled,
            supportingText = { Text(when {
                !areaEnabled -> "La superficie parcial requiere que el servidor esté actualizado y disponible."
                totalArea != null -> "Parcela completa · ${areaLabel(totalArea)}"
                else -> "Indícala para estimar el volumen"
            }) },
            keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal))
        if (mode == "programar") FieldAction(enabled = enabled, onClick = {
            val current = start ?: clock.atZone(java.time.ZoneId.systemDefault()).plusHours(1)
            DatePickerDialog(context, { _, year, month, day ->
                TimePickerDialog(context, { _, hour, minute ->
                    start = LocalDate.of(year, month + 1, day).atTime(hour, minute).atZone(current.zone)
                }, current.hour, current.minute, true).show()
            }, current.year, current.monthValue - 1, current.dayOfMonth).show()
        }) { Text(start?.let { localTime(it.toInstant().toString()) } ?: "Elegir fecha y hora") }
        val valid = when (mode) {
            "nota" -> note.isNotBlank()
            "riego" -> mm != null && mm > 0 && mm <= 500 &&
                (wateredArea.isBlank() || areaEnabled && area != null && (totalArea == null || area <= totalArea))
            else -> start?.toInstant()?.isAfter(clock) == true && mm != null && mm > 0 && mm <= 100
        }
        BigButton(if (mode == "programar") "Programar riego" else "Guardar en el diario", enabled && valid) {
            val path = if (mode == "programar") "irrigations" else "log"
            val body = if (mode == "programar") JSONObject().put("start", start?.toInstant().toString()).put("note", note.trim())
                else JSONObject().put("kind", mode).put("text", note.trim())
            if (mode != "nota") body.put("mm", mm)
            if (mode == "riego" && area != null) body.put("watered_area_ha", area)
            submit("/parcels/$id/$path", "POST", body) {
                note = ""; amount = ""; wateredArea = ""; start = null; version++
            }
        }
    }
    Text("Riegos programados", style = MaterialTheme.typography.titleLarge)
    if (plans.isNullOrEmpty()) Text("No hay riegos programados disponibles.", color = InkMuted)
    for (plan in plans.orEmpty()) {
        val irrigationId = plan.optInt("id")
        val pending = plan.string("status") == "pendiente"
        val due = pending && (plan.optBoolean("due") ||
            runCatching { Instant.parse(plan.string("start")) <= clock }.getOrDefault(false))
        val status = when {
            due -> "Ya toca"
            pending -> "Pendiente"
            plan.string("status") == "hecho" -> "Hecho"
            else -> "Cancelado"
        }
        HorizontalDivider(color = FieldLine)
        Text("$status · ${displayNumber(plan.optDouble("mm"))} mm · ${localTime(plan.string("start"))}")
        if (plan.string("note").isNotBlank()) Text(plan.string("note"), color = InkMuted)
        if (enabled && canWrite && pending) Row {
            if (due) TextButton(onClick = { confirm = {
                submit("/irrigations/$irrigationId/done", "POST", JSONObject()) { version++ }
            } }) { Text("Marcar hecho") }
            TextButton(onClick = { confirm = {
                submit("/irrigations/$irrigationId", "DELETE", null) { version++ }
            } }) { Text("Cancelar riego") }
        }
    }
    Text("Últimas entradas", style = MaterialTheme.typography.titleLarge)
    if (entries.isNullOrEmpty()) Text("No hay entradas disponibles.", color = InkMuted)
    for (entry in entries.orEmpty().sortedWith(compareByDescending<JSONObject> { it.string("t") }.thenByDescending { it.optInt("id") })) {
        HorizontalDivider(color = FieldLine)
        Text(entry.string("title"), style = MaterialTheme.typography.titleMedium)
        if (entry.string("text").isNotBlank()) Text(entry.string("text"))
        Text(listOf(localTime(entry.string("t")), entry.string("author")).filter(String::isNotBlank).joinToString(" · "), color = InkMuted)
        val eventId = entry.optInt("id")
        if (eventId > 0 && entry.string("kind") == "riego")
            FieldAction(onClick = { openResponse(eventId) }) { Text("Comprobar el riego") }
        if (admin && enabled && eventId > 0 && entry.string("kind") != "alerta") TextButton(onClick = { confirm = {
            submit("/parcels/$id/log/$eventId", "DELETE", null) { version++ }
        } }) { Text("Borrar entrada") }
    }
}
