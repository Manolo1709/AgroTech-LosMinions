package com.tilth.mobile

import android.app.DatePickerDialog
import android.app.TimePickerDialog
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

private data class AgendaRecord(val parcelId: Int, val item: JSONObject, val treatment: Boolean)
private data class AgendaData(
    val records: List<AgendaRecord> = emptyList(),
    val failed: Boolean = false,
    val treatmentsUnavailable: Boolean = false,
    val forecastChanges: List<JSONObject> = emptyList(),
)

private val AgendaLocale = Locale.forLanguageTag("es-ES")
private fun LocalDate.agendaLabel() = format(DateTimeFormatter.ofPattern("EEE d MMM", AgendaLocale))
private fun dateOnly(text: String) = runCatching { LocalDate.parse(text) }.getOrNull()
private fun AgendaRecord.date(zone: ZoneId, actual: Boolean = false): LocalDate? =
    if (treatment) dateOnly(item.string(if (actual) "applied_on" else "next_on"))
    else fieldInstant(item.string(if (actual && item.string("status") == "hecho") "done_at" else "start"))
        ?.atZone(zone)?.toLocalDate()

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun FieldAgenda(
    api: TilthApi?, parcels: List<JSONObject>, offline: Boolean, busy: Boolean, canWrite: Boolean,
    generated: String, submit: Submit, openParcel: (Int) -> Unit, message: String, initialParcel: Int? = null,
) {
    val zone = ZoneId.systemDefault()
    val now = fieldClock(api, generated)
    val today = now.atZone(zone).toLocalDate()
    var selectedDay by rememberSaveable { mutableStateOf(today.toString()) }
    val day = dateOnly(selectedDay) ?: today
    val week = day.minusDays((day.dayOfWeek.value - 1).toLong())
    var filter by rememberSaveable { mutableStateOf(initialParcel ?: 0) }
    var view by rememberSaveable { mutableStateOf("Calendario") }
    var kept by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    var version by remember { mutableIntStateOf(0) }
    var remote by remember(api) { mutableStateOf<AgendaData?>(null) }
    var editing by remember { mutableStateOf<AgendaRecord?>(null) }
    var confirm by remember { mutableStateOf<AgendaRecord?>(null) }
    var cancelling by remember { mutableStateOf(false) }
    val names = parcels.associate { it.optInt("id") to it.string("name") }
    val ids = names.keys
    val writable = parcels.filter { it.allowsParcelAction("write", canWrite) }.map { it.optInt("id") }.toSet()
    val writableNames = names.filterKeys { it in writable }
    fun editable(parcelId: Int) = parcelId in writable && !offline && !busy
    val createIn = filter.takeIf { it in writable } ?: writable.firstOrNull().takeIf { filter == 0 }
    LaunchedEffect(api, offline) {
        if (api == null || offline) return@LaunchedEffect
        while (true) {
            delay(300_000)
            version++
        }
    }
    fun markApplied(record: AgendaRecord) {
        editing = record.copy(item = JSONObject(record.item.toString()).put("applied_on", today.toString())
            .put("next_on", JSONObject.NULL))
    }
    LaunchedEffect(api, ids, offline, version) {
        if (api == null || offline) return@LaunchedEffect
        val query = ids.singleOrNull()?.let { "?parcel_id=$it" }.orEmpty()
        try {
            val result = api.request("/agenda$query") as JSONObject
            remote = AgendaData(result.objects("irrigations").map { AgendaRecord(it.optInt("parcel_id"), it, false) } +
                result.objects("treatments").map { AgendaRecord(it.optInt("parcel_id"), it, true) },
                forecastChanges = result.objects("forecast_changes"))
            return@LaunchedEffect
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (problem: Exception) {
            if (problem !is ApiError || problem.status != 404) {
                remote = AgendaData(records = remote?.records.orEmpty(), failed = true)
                return@LaunchedEffect
            }
        }
        val slots = Semaphore(4)
        remote = coroutineScope {
            ids.map { id ->
                async {
                    slots.withPermit {
                        suspend fun read(path: String, treatment: Boolean): AgendaData = try {
                            val rows = (api.request("/parcels/$id/$path") as JSONArray).objects()
                            AgendaData(rows.map { AgendaRecord(id, it, treatment) })
                        } catch (cancelled: CancellationException) {
                            throw cancelled
                        } catch (error: ApiError) {
                            if (treatment && error.status == 404) AgendaData(treatmentsUnavailable = true)
                            else AgendaData(failed = true)
                        } catch (_: Exception) {
                            AgendaData(failed = true)
                        }
                        val plans = read("irrigations", false)
                        val crops = read("treatments", true)
                        AgendaData(plans.records + crops.records, plans.failed || crops.failed, crops.treatmentsUnavailable)
                    }
                }
            }.awaitAll().let { results ->
                AgendaData(results.flatMap { it.records }, results.any { it.failed }, results.any { it.treatmentsUnavailable })
            }
        }
    }
    val data = if (api == null) {
        val demoRecords = parcels.flatMap { parcel ->
        val id = parcel.optInt("id")
        parcel.objects("demo_plans").map { AgendaRecord(id, it, false) } +
            parcel.objects("demo_treatments").map { AgendaRecord(id, it, true) }
        }
        val warning = demoRecords.firstOrNull { !it.treatment && it.item.string("status") == "pendiente" &&
            it.item.string("note") == "Previsión de ejemplo" }?.let {
            val until = it.item.string("start")
            JSONObject().put("irrigation_id", it.item.optInt("id")).put("previous_mm", 2)
                .put("current_mm", 12).put("from_time", now.toString()).put("to_time", until)
                .put("previous_at", now.minusSeconds(21600).toString()).put("current_at", now.toString())
        }
        AgendaData(demoRecords, forecastChanges = listOfNotNull(warning))
    } else remote
    val records = data?.records.orEmpty().filter { it.parcelId in ids && (filter == 0 || it.parcelId == filter) }
    val pending = records.filter { item ->
        val date = item.date(zone)
        date != null && date < today && (item.treatment || item.item.string("status") == "pendiente")
    }.sortedBy { it.date(zone) }
    val context = LocalContext.current
    PanelHeading("Agenda de campo")
    HistoryChoice(names[filter] ?: "Todas las parcelas", listOf(0 to "Todas las parcelas") + names.toList()) { filter = it }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
        for (option in listOf("Calendario", "Tratamientos")) {
            FieldFilter(view == option, { view = option }, label = { Text(option) })
        }
    }
    if (createIn != null && editable(createIn)) {
        if (view == "Calendario") FieldAction(onClick = {
            editing = AgendaRecord(createIn, JSONObject(), false)
        }) { Text("Programar riego") }
        if (data?.treatmentsUnavailable != true) FieldAction(onClick = {
            editing = AgendaRecord(createIn, JSONObject(), true)
        }) { Text("Añadir tratamiento") }
    }
    when {
        offline -> Text("Conéctate para actualizar la agenda.", color = InkMuted)
        data == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
    }
    if (data?.treatmentsUnavailable == true) Text("Los tratamientos necesitan una actualización del servidor.", color = InkMuted)
    if (data?.failed == true) {
        ErrorText("No se pudieron cargar todas las parcelas.")
        TextButton(onClick = { version++ }) { Text("Reintentar") }
    }
    if (view == "Calendario") {
        if (!offline) for (change in data?.forecastChanges.orEmpty()) {
            val planId = change.optInt("irrigation_id")
            val record = records.firstOrNull { !it.treatment && it.item.optInt("id") == planId } ?: continue
            val key = "$planId:${record.item.string("start")}:${change.string("current_at")}"
            if (key in kept) continue
            val current = change.optDouble("current_mm").takeIf(Double::isFinite) ?: continue
            val previous = change.optDouble("previous_mm").takeIf(Double::isFinite) ?: continue
            val soil = parcels.firstOrNull { it.optInt("id") == record.parcelId }?.objects("sensors")
                .orEmpty().filter { it.string("type") == "humedad_suelo" }
            val recent = soil.filter { !it.optBoolean("stale") && it.optJSONObject("last") != null }
            Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    Text("Ha aumentado la previsión de lluvia", style = MaterialTheme.typography.titleLarge, color = Forest)
                    Text("${names.getValue(record.parcelId)} · ${localTime(record.item.string("start"))}")
                    Text("Antes ${displayNumber(previous)} mm · Ahora ${displayNumber(current)} mm")
                    Text("Mismo tramo de previsión · ${localTime(change.string("from_time"))} a ${localTime(change.string("to_time"))}",
                        style = MaterialTheme.typography.bodySmall, color = InkMuted)
                    if (recent.isEmpty()) Text("Sin lectura reciente de humedad para orientar la decisión.", color = InkMuted)
                    else for (sensor in recent) {
                        val value = sensor.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite) ?: continue
                        val state = if (sensor.string("status") == "LOW") " · por debajo del límite" else ""
                        Text("${sensor.string("id")} · ${displayNumber(value)} ${sensor.string("unit")}$state", color = Forest)
                    }
                    if (editable(record.parcelId)) {
                        FieldAction(onClick = { editing = record }) { Text("Reprogramar") }
                        TextButton(onClick = { kept = ArrayList((kept + key).takeLast(50)) }) { Text("Mantener riego") }
                    }
                }
            }
        }
        Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween) {
                    TextButton(onClick = { selectedDay = day.minusWeeks(1).toString() }) { Text("‹") }
                    TextButton(onClick = {
                        DatePickerDialog(context, { _, y, m, d -> selectedDay = LocalDate.of(y, m + 1, d).toString() },
                            day.year, day.monthValue - 1, day.dayOfMonth).show()
                    }) { Text(day.agendaLabel()) }
                    TextButton(onClick = { selectedDay = day.plusWeeks(1).toString() }) { Text("›") }
                }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    for (offset in 0L..6L) {
                        val date = week.plusDays(offset)
                        val count = records.count { it.date(zone, actual = !it.treatment) == date ||
                            (it.treatment && it.date(zone, true) == date) }
                        TextButton(onClick = { selectedDay = date.toString() }, modifier = Modifier.weight(1f)
                            .heightIn(min = 60.dp), contentPadding = PaddingValues(0.dp),
                            colors = ButtonDefaults.textButtonColors(containerColor = if (date == day) FieldPaper else LeafTint)) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                                Text(date.dayOfWeek.getDisplayName(java.time.format.TextStyle.NARROW, AgendaLocale))
                                Text(date.dayOfMonth.toString(), style = MaterialTheme.typography.titleMedium)
                                if (count > 0) Text("•", color = Forest)
                            }
                        }
                    }
                }
                if (day != today) TextButton(onClick = { selectedDay = today.toString() }) { Text("Ir a hoy") }
            }
        }
        val daily = records.filter { it.date(zone, actual = !it.treatment) == day || (it.treatment && it.date(zone, true) == day) }
            .sortedBy { it.item.string("start") }
        if (pending.isNotEmpty() && day == today) {
            Text("Pendientes de días anteriores", style = MaterialTheme.typography.titleLarge)
            for (record in pending) AgendaCard(record, names.getValue(record.parcelId), now, editable(record.parcelId),
                { openParcel(record.parcelId) }, { editing = record },
                { if (record.treatment) markApplied(record) else { cancelling = false; confirm = record } },
                cancel = { cancelling = true; confirm = record })
        }
        Text(if (day == today) "Hoy" else day.agendaLabel(), style = MaterialTheme.typography.titleLarge)
        if (daily.isEmpty() && data != null && !data.failed && !offline) Text("No hay tareas para este día.", color = InkMuted)
        for (record in daily) AgendaCard(record, names.getValue(record.parcelId), now, editable(record.parcelId),
            { openParcel(record.parcelId) }, { editing = record },
            { if (record.treatment) markApplied(record) else { cancelling = false; confirm = record } },
            applied = record.treatment && record.date(zone, true) == day,
            cancel = { cancelling = true; confirm = record })
    } else {
        val treatments = records.filter(AgendaRecord::treatment).sortedWith(compareBy({ it.date(zone) == null }, { it.date(zone) }))
        if (treatments.isEmpty() && data != null && !offline && !data.failed && !data.treatmentsUnavailable)
            Text("Todavía no hay tratamientos registrados.", color = InkMuted)
        for (record in treatments) AgendaCard(record, names.getValue(record.parcelId), now, editable(record.parcelId),
            { openParcel(record.parcelId) }, { editing = record }, { markApplied(record) })
    }
    editing?.let { record ->
        AgendaEditor(record, writableNames, today, now, zone, editable(record.parcelId), message, submit,
            { editing = null }, { editing = null; version++ })
    }
    confirm?.let { record ->
        AlertDialog(onDismissRequest = { confirm = null },
            title = { Text(if (cancelling) "¿Cancelar el riego programado?" else "¿Marcar el riego como hecho?") },
            text = { ErrorText(message) },
            confirmButton = { TextButton(enabled = editable(record.parcelId), onClick = {
                val path = "/irrigations/" + record.item.optInt("id")
                val saved: () -> Unit = { confirm = null; version++ }
                if (cancelling) submit(path, "DELETE", null, saved)
                else submit("$path/done", "POST", JSONObject(), saved)
            }) { Text("Confirmar") } },
            dismissButton = { TextButton(onClick = { confirm = null }) { Text("Volver") } })
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun AgendaCard(
    record: AgendaRecord, name: String, now: Instant, editable: Boolean, open: () -> Unit,
    edit: () -> Unit, done: () -> Unit, applied: Boolean = false, cancel: (() -> Unit)? = null,
) {
    val item = record.item
    val pending = item.string("status") == "pendiente"
    val due = pending && (fieldInstant(item.string("start"))?.let { it <= now } == true)
    val status = when {
        record.treatment && applied -> "Aplicado"
        record.treatment -> "Tratamiento"
        due -> "Riego pendiente"
        pending -> "Riego programado"
        item.string("status") == "hecho" -> "Riego hecho"
        else -> "Riego cancelado"
    }
    Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(status, style = MaterialTheme.typography.labelLarge, color = Forest)
            Text(name, style = MaterialTheme.typography.titleLarge)
            if (record.treatment) {
                Text(item.string("product"), style = MaterialTheme.typography.titleMedium)
                Text("Última aplicación · ${dateOnly(item.string("applied_on"))?.agendaLabel() ?: "Sin registrar"}")
                Text("Próxima aplicación · ${dateOnly(item.string("next_on"))?.agendaLabel() ?: "Sin planificar"}")
            } else {
                val date = item.string("done_at").ifBlank { item.string("start") }
                val mm = item.optDouble("done_mm").takeIf(Double::isFinite) ?: item.optDouble("mm")
                Text("${localTime(date)} · ${displayNumber(mm)} mm")
            }
            if (item.string("note").isNotBlank()) Text(item.string("note"), color = InkMuted)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                TextButton(onClick = open) { Text("Ver parcela") }
                if (editable && (record.treatment || pending)) TextButton(onClick = edit) {
                    Text(if (record.treatment) "Actualizar" else "Reprogramar")
                }
            }
            if (editable && !record.treatment && pending && cancel != null)
                TextButton(onClick = cancel) { Text("Cancelar riego") }
            if (editable && (due || record.treatment && !applied && item.string("next_on").isNotBlank()))
                FieldAction(onClick = done) { Text(if (record.treatment) "Marcar aplicado" else "Marcar hecho") }
        }
    }
}

@Composable
private fun AgendaEditor(
    record: AgendaRecord, names: Map<Int, String>, today: LocalDate, now: Instant, zone: ZoneId, enabled: Boolean, message: String,
    submit: Submit, close: () -> Unit, saved: () -> Unit,
) {
    val item = record.item
    val existing = item.optInt("id") > 0
    var id by remember { mutableIntStateOf(record.parcelId) }
    var product by remember { mutableStateOf(item.string("product")) }
    var note by remember { mutableStateOf(item.string("note")) }
    var amount by remember { mutableStateOf(item.string("mm")) }
    var appliedOn by remember { mutableStateOf(dateOnly(item.string("applied_on"))) }
    var nextOn by remember { mutableStateOf(dateOnly(item.string("next_on"))) }
    var start by remember { mutableStateOf(fieldInstant(item.string("start"))) }
    var saving by remember { mutableStateOf(false) }
    val mm = amount.replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() && it > 0.0 && it <= 100 }
    val applied = appliedOn
    val next = nextOn
    val time = start
    val valid = id in names && if (record.treatment) {
        product.isNotBlank() && (applied != null || next != null) &&
            (applied == null || (applied <= today && (next == null || next > applied)))
    } else mm != null && time != null && time > now
    val context = LocalContext.current
    fun pickDate(current: LocalDate, onPick: (LocalDate) -> Unit) {
        DatePickerDialog(context, { _, y, m, d -> onPick(LocalDate.of(y, m + 1, d)) },
            current.year, current.monthValue - 1, current.dayOfMonth).show()
    }
    AlertDialog(
        onDismissRequest = close,
        title = { Text(if (record.treatment) "Tratamiento" else "Programar riego") },
        text = {
            Column(Modifier.heightIn(max = 480.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (existing) Text(names[id].orEmpty()) else HistoryChoice(names[id].orEmpty(), names.toList()) { id = it }
                if (record.treatment) {
                    OutlinedTextField(product, { product = it.take(100) }, label = { Text("Producto") },
                        enabled = enabled && !existing, singleLine = true)
                    FieldAction(onClick = { pickDate(applied ?: today) { appliedOn = it } }, enabled = enabled) {
                        Text(applied?.let { "Aplicado · ${it.agendaLabel()}" } ?: "Última aplicación")
                    }
                    FieldAction(onClick = { pickDate(next ?: today.plusDays(1)) { nextOn = it } }, enabled = enabled) {
                        Text(next?.let { "Próximo · ${it.agendaLabel()}" } ?: "Próxima aplicación")
                    }
                    if (next != null) TextButton(onClick = { nextOn = null }, enabled = enabled) { Text("Quitar próxima fecha") }
                    if (applied != null && next != null && next <= applied)
                        Text("La próxima aplicación debe ser posterior a la última.", color = FieldClay)
                    if (applied != null && applied > today) Text("La aplicación realizada debe ser de hoy o anterior.", color = FieldClay)
                } else {
                    FieldAction(onClick = {
                        val current = (time ?: now.plusSeconds(3600)).atZone(zone)
                        pickDate(current.toLocalDate()) { date ->
                            TimePickerDialog(context, { _, hour, minute ->
                                start = date.atTime(hour, minute).atZone(zone).toInstant()
                            }, current.hour, current.minute, true).show()
                        }
                    }, enabled = enabled) { Text(time?.let { localTime(it.toString()) } ?: "Elegir fecha y hora") }
                    OutlinedTextField(amount, { amount = it }, label = { Text("Agua en mm") },
                        singleLine = true, enabled = enabled,
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = androidx.compose.ui.text.input.KeyboardType.Decimal))
                }
                OutlinedTextField(note, { note = it.take(200) }, label = { Text("Nota (opcional)") }, enabled = enabled)
                if (saving) ErrorText(message)
            }
        },
        confirmButton = { TextButton(enabled = enabled && valid, onClick = {
            saving = true
            if (record.treatment) {
                val body = JSONObject().put("product", product.trim()).put("note", note.trim())
                    .put("applied_on", applied?.toString() ?: JSONObject.NULL).put("next_on", next?.toString() ?: JSONObject.NULL)
                submit("/parcels/$id/treatments", "PUT", body, saved)
            } else {
                val path = if (existing) "/irrigations/${item.optInt("id")}" else "/parcels/$id/irrigations"
                submit(path, if (existing) "PATCH" else "POST",
                    JSONObject().put("start", time.toString()).put("mm", mm).put("note", note.trim()), saved)
            }
        }) { Text("Guardar") } },
        dismissButton = { TextButton(onClick = close) { Text("Volver") } },
    )
}
