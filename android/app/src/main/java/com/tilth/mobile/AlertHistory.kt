
package com.tilth.mobile

import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.temporal.ChronoUnit

@Composable
internal fun AlertsSection(
    api: TilthApi?, dashboard: JSONObject?, offline: Boolean, busy: Boolean,
    filter: String, changeFilter: (String) -> Unit, openParcel: (Int) -> Unit, seen: (Int) -> Unit,
    testNotification: ((Int) -> Unit)?, canWrite: Boolean, sharedServer: Boolean,
    markAll: (Int, () -> Unit) -> Unit,
) {
    val active = dashboard?.objects("open_alerts").orEmpty()
    val parcels = dashboard?.objects("parcels").orEmpty().associateBy { it.optInt("id") }
    var parcelFilter by remember { mutableStateOf(0) }
    var kind by remember { mutableStateOf("") }
    var days by remember { mutableStateOf(0) }
    val kinds = mapOf("" to "Todos los avisos", "LOW" to "Lectura baja", "HIGH" to "Lectura alta", "OFFLINE" to "Sensor sin lecturas")
    val periods = mapOf(0 to "Todas las fechas", 1 to "Últimas 24 h", 7 to "Últimos 7 días", 30 to "Últimos 30 días")
    val end = if (api != null) Instant.now() else runCatching { Instant.parse(dashboard?.string("generated_at")) }.getOrDefault(Instant.now())
    val cutoff = if (days > 0) end.minus(days.toLong(), ChronoUnit.DAYS) else null
    var history by remember { mutableStateOf(emptyList<JSONObject>()) }
    var limit by remember { mutableIntStateOf(40) }
    var retry by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(false) }
    var loadError by remember { mutableStateOf(false) }
    var confirmation by remember { mutableStateOf(false) }
    val activeIds = active.map { it.optInt("id") }
    val latestTimestamp = active.firstOrNull()?.string("timestamp")
    LaunchedEffect(filter, api, offline, limit, retry, dashboard?.string("generated_at"), activeIds, latestTimestamp, parcelFilter, kind, days) {
        if (api == null || offline) return@LaunchedEffect
        loading = true
        loadError = false
        try {
            val url = buildString {
                append("/alerts?limit=$limit")
                if (filter != "history") append("&acknowledged=${filter == "seen"}")
                if (!sharedServer) {
                    if (parcelFilter > 0) append("&parcel_id=$parcelFilter")
                    if (filter == "history" && kind.isNotEmpty()) append("&kind=$kind")
                    if (filter == "history" && cutoff != null) append("&from=$cutoff")
                }
            }
            val result = api.request(url) as JSONArray
            history = result.objects()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            loadError = true
        } finally {
            loading = false
        }
    }

    PanelHeading("Alertas")
    val sampleParcel = active.firstOrNull()?.optInt("parcel_id")?.takeIf { it > 0 }
    if (testNotification != null && sampleParcel != null) {
        OutlinedButton(onClick = { testNotification(sampleParcel) }) { Text("Probar notificación") }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        FilterChip(selected = filter == "active", onClick = { changeFilter("active"); limit = 40 },
            label = { Text("Sin ver") })
        FilterChip(selected = filter == "history", onClick = { changeFilter("history"); limit = 40 },
            label = { Text("Todos") })
        FilterChip(selected = filter == "seen", onClick = { changeFilter("seen"); limit = 40 },
            label = { Text("Vistos") })
    }
    HistoryChoice(parcels[parcelFilter]?.string("name") ?: "Todas las parcelas",
        listOf(0 to "Todas las parcelas") + parcels.map { (id, parcel) -> id to parcel.string("name") }) { parcelFilter = it; limit = 40 }
    if (filter == "history") {
        HistoryChoice(kinds.getValue(kind), kinds.toList()) { kind = it; limit = 40 }
        HistoryChoice(periods.getValue(days), periods.toList()) { days = it; limit = 40 }
    }
    if (api != null && !offline && canWrite && filter == "active") {
        OutlinedButton(onClick = { confirmation = true }, enabled = !busy) { Text("Marcar todos como vistos") }
    }
    if (confirmation) AlertDialog(
        onDismissRequest = { confirmation = false },
        title = { Text("¿Marcar los avisos como vistos?") },
        text = { Text(parcels[parcelFilter]?.string("name") ?: "Todas las parcelas") },
        confirmButton = { TextButton(onClick = {
            confirmation = false
            markAll(parcelFilter) { retry++ }
        }) { Text("Marcar todos") } },
        dismissButton = { TextButton(onClick = { confirmation = false }) { Text("Cancelar") } },
    )
    AnimatedContent(
        targetState = filter, modifier = Modifier.fillMaxWidth(),
        transitionSpec = { screenMotion(if (targetState == "active") -1 else 1) },
        label = "Filtros de avisos",
    ) { shownFilter ->
        Column(verticalArrangement = Arrangement.spacedBy(15.dp)) {
            val source = when {
                api == null && shownFilter == "active" -> active
                api == null -> dashboard?.objects("alert_history").orEmpty()
                offline && shownFilter == "active" -> active
                else -> history
            }
            val entries = source.filter { a ->
                (parcelFilter == 0 || a.optInt("parcel_id") == parcelFilter) &&
                    (shownFilter == "history" || a.optBoolean("acknowledged") == (shownFilter == "seen")) &&
                    (shownFilter != "history" || kind.isEmpty() || alertKind(a) == kind) &&
                    (shownFilter != "history" || cutoff == null ||
                        runCatching { Instant.parse(a.string("timestamp")) >= cutoff }.getOrDefault(false))
            }
            if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
            if (offline && api != null) Text("Conéctate para actualizar los avisos.", color = InkMuted)
            if (loadError) {
                ErrorText("No se pudieron cargar los avisos.")
                TextButton(onClick = { retry++ }) { Text("Reintentar") }
            }
            if (entries.isEmpty() && !loading && !loadError && dashboard != null) {
                Text("No hay avisos con estos filtros.", color = InkMuted)
            }
            for (alert in entries) {
                val parcel = parcels[alert.optInt("parcel_id")] ?: continue
                val stillActive = alert.optInt("id") in activeIds
                NoticeCard(
                    alert, parcel, stillActive,
                    canMarkSeen = api != null && !offline && !busy && canWrite && !alert.optBoolean("acknowledged"),
                    open = { openParcel(parcel.optInt("id")) },
                    mark = { seen(alert.optInt("id")) },
                )
            }
            if (api != null && history.size >= limit && limit < 1000 && !offline) {
                OutlinedButton(onClick = { limit = (limit + 40).coerceAtMost(1000) }, enabled = !loading) { Text("Cargar más alertas") }
            }
        }
    }
}

private fun alertKind(alert: JSONObject): String = when (val type = alert.string("type")) {
    "CAIDO" -> "OFFLINE"
    else -> type
}

@Composable
private fun NoticeCard(alert: JSONObject, parcel: JSONObject, active: Boolean, canMarkSeen: Boolean,
                       open: () -> Unit, mark: () -> Unit) {
    val offlineSensor = alertKind(alert) == "OFFLINE"
    val tone = if (offlineSensor) stateColors(0) else if (alert.string("type") == "HIGH") stateColors(2) else stateColors(3)
    Surface(
        color = if (active) tone.background else FieldPaper, contentColor = Forest,
        border = BorderStroke(1.dp, if (active) Color.Transparent else FieldLine),
        shape = FieldShape, modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(alert.string("title"), style = MaterialTheme.typography.titleLarge, color = tone.ink)
            Text(parcel.string("name"), style = MaterialTheme.typography.labelLarge)
            Text(alert.string("message"))
            val timestamp = alert.string("timestamp")
            val state = when {
                alert.optBoolean("resolved") -> "Resuelta"
                alert.optBoolean("acknowledged") -> "Vista"
                active -> "Activa"
                else -> "Registrada"
            }
            Text(listOfNotNull(state, timestamp.ifBlank { null }?.let(::localTime)).joinToString(" · "),
                style = MaterialTheme.typography.labelMedium, color = InkMuted)
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                TextButton(onClick = open) { Text("Ver parcela") }
                if (canMarkSeen) TextButton(onClick = mark) { Text("Marcar como vista") }
            }
        }
    }
}

@Composable
internal fun <T> HistoryChoice(label: String, options: List<Pair<T, String>>, change: (T) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        OutlinedButton(onClick = { expanded = true }) { Text(label) }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            for ((value, title) in options) DropdownMenuItem(text = { Text(title) }, onClick = { expanded = false; change(value) })
        }
    }
}
