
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

@Composable
internal fun AlertsSection(
    api: TilthApi?, dashboard: JSONObject?, offline: Boolean, busy: Boolean,
    filter: String, changeFilter: (String) -> Unit, openParcel: (Int) -> Unit, seen: (Int) -> Unit,
) {
    val active = dashboard?.objects("open_alerts").orEmpty()
    val parcels = dashboard?.objects("parcels").orEmpty().associateBy { it.optInt("id") }
    var history by remember { mutableStateOf(emptyList<JSONObject>()) }
    var limit by remember { mutableIntStateOf(40) }
    var retry by remember { mutableIntStateOf(0) }
    var loading by remember { mutableStateOf(false) }
    var loadError by remember { mutableStateOf(false) }
    val activeIds = active.map { it.optInt("id") }
    val latestTimestamp = active.firstOrNull()?.string("timestamp")
    LaunchedEffect(filter, api == null, offline, limit, retry, activeIds, latestTimestamp) {
        if (filter != "history" || api == null || offline) return@LaunchedEffect
        loading = true
        loadError = false
        try {
            val result = api.request("/alerts?limit=$limit") as JSONArray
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
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FilterChip(selected = filter == "active", onClick = { changeFilter("active") },
            label = { Text("Activas (${active.size})") }, modifier = Modifier.heightIn(min = 46.dp))
        FilterChip(selected = filter == "history", onClick = { changeFilter("history") },
            label = { Text("Historial") }, modifier = Modifier.heightIn(min = 46.dp))
    }
    AnimatedContent(
        targetState = filter, modifier = Modifier.fillMaxWidth(),
        transitionSpec = { screenMotion(if (targetState == "history") 1 else -1) },
        label = "Activas e historial",
    ) { shownFilter ->
        Column(verticalArrangement = Arrangement.spacedBy(15.dp)) {
            val entries = if (shownFilter == "active") active else if (api == null) dashboard?.objects("alert_history").orEmpty() else history
            if (shownFilter == "history") {
                if (loading) LinearProgressIndicator(Modifier.fillMaxWidth())
                if (offline && api != null) Text("Conéctate para actualizar el historial.", color = InkMuted)
                if (loadError) {
                    ErrorText("No se pudo cargar el historial.")
                    TextButton(onClick = { retry++ }) { Text("Reintentar") }
                }
            }
            if (entries.isEmpty() && !loading && !loadError && dashboard != null) {
                Text(if (shownFilter == "active") "No tienes avisos activos." else "Aún no hay alertas en el historial.", color = InkMuted)
            }
            for (alert in entries) {
                val parcel = parcels[alert.optInt("parcel_id")] ?: continue
                val stillActive = alert.optInt("id") in activeIds
                NoticeCard(
                    alert, parcel, stillActive,
                    canMarkSeen = api != null && !offline && !busy && stillActive,
                    open = { openParcel(parcel.optInt("id")) },
                    mark = { seen(alert.optInt("id")) },
                )
            }
            if (shownFilter == "history" && api != null && history.size >= limit && limit < 1000 && !offline) {
                OutlinedButton(onClick = { limit = (limit + 40).coerceAtMost(1000) }, enabled = !loading) { Text("Cargar más alertas") }
            }
        }
    }
}

@Composable
private fun NoticeCard(alert: JSONObject, parcel: JSONObject, active: Boolean, canMarkSeen: Boolean,
                       open: () -> Unit, mark: () -> Unit) {
    val offlineSensor = alert.string("type") == "OFFLINE"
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
