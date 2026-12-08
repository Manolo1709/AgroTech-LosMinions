
package com.tilth.mobile

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.text.Collator
import java.util.Locale

private enum class AlertOrder(val label: String) {
    Date("Más recientes"), Priority("Por prioridad"), Parcel("Por parcela"),
}

private data class AlertQuery(
    val filter: String, val parcel: Int, val kind: String, val days: Int, val limit: Int, val retry: Int, val query: String,
)

@Composable
internal fun AlertsSection(
    api: TilthApi?, dashboard: JSONObject?, offline: Boolean, busy: Boolean,
    filter: String, changeFilter: (String) -> Unit, openParcel: (Int) -> Unit, seen: (Int, () -> Unit) -> Unit,
    testNotification: ((Int) -> Unit)?, canWrite: Boolean, sharedServer: Boolean,
    openChart: (JSONObject) -> Unit,
    openVisit: (JSONObject, JSONObject) -> Unit,
    markAll: (Int, () -> Unit) -> Unit,
) {
    val active = dashboard?.objects("open_alerts").orEmpty()
    val parcels = dashboard?.objects("parcels").orEmpty().associateBy { it.optInt("id") }
    var parcelFilter by rememberSaveable { mutableStateOf(0) }
    var order by rememberSaveable { mutableStateOf(AlertOrder.Date) }
    var search by rememberSaveable { mutableStateOf("") }
    val query by produceState("", search) {
        delay(300)
        value = search.trim()
    }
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
    var successfulQuery by remember { mutableStateOf<AlertQuery?>(null) }
    val requestLimit = if (order == AlertOrder.Date) limit else 1000
    val currentQuery = AlertQuery(filter, parcelFilter, kind, days, requestLimit, retry, query)
    val refreshingInBackground = successfulQuery == currentQuery
    var confirmation by remember { mutableStateOf(false) }
    val acknowledged = remember { mutableStateMapOf<Int, JSONObject>() }
    val leaving = remember { mutableStateMapOf<Int, Boolean>() }
    val activeIds = active.map { it.optInt("id") }
    val latestTimestamp = active.firstOrNull()?.string("timestamp")
    val refreshWindow = dashboard?.string("generated_at")?.let(::fieldInstant)?.epochSecond?.div(40)
    LaunchedEffect(currentQuery, api, offline, sharedServer, refreshWindow, activeIds, latestTimestamp) {
        if (api == null || offline) return@LaunchedEffect
        loading = true
        loadError = false
        try {
            val url = buildString {
                append("/alerts?limit=$requestLimit")
                if (filter != "history") append("&acknowledged=${filter == "seen"}")
                if (query.isNotBlank()) append("&q=${android.net.Uri.encode(query)}")
                if (!sharedServer) {
                    if (parcelFilter > 0) append("&parcel_id=$parcelFilter")
                    if (filter == "history" && kind.isNotEmpty()) append("&kind=$kind")
                    if (filter == "history" && cutoff != null) append("&from=$cutoff")
                }
            }
            val result = api.request(url) as JSONArray
            history = result.objects()
            successfulQuery = currentQuery
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            loadError = true
        } finally {
            loading = false
        }
    }

    FieldReveal(90) { PanelHeading("Alertas") }
    OutlinedTextField(search, { search = it.take(100); limit = 40 }, label = { Text("Buscar en los avisos") },
        singleLine = true, shape = FieldRounded, modifier = Modifier.fillMaxWidth())
    val sampleParcel = active.firstOrNull()?.optInt("parcel_id")?.takeIf { it > 0 }
    if (testNotification != null && sampleParcel != null) {
        FieldAction(onClick = { testNotification(sampleParcel) }) { Text("Probar notificación") }
    }
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        FieldFilter(selected = filter == "active", onClick = { changeFilter("active"); limit = 40 },
            label = { Text("Sin ver") })
        FieldFilter(selected = filter == "history", onClick = { changeFilter("history"); limit = 40 },
            label = { Text("Todos") })
        FieldFilter(selected = filter == "seen", onClick = { changeFilter("seen"); limit = 40 },
            label = { Text("Vistos") })
    }
    if (parcels.isNotEmpty()) ParcelChoice("Parcela del aviso",
        parcelFilter.takeIf { it in parcels }?.toString().orEmpty(),
        parcels.map { (id, parcel) -> id.toString() to parcel.string("name") }, "Todas las parcelas",
        { parcelFilter = it.toIntOrNull() ?: 0; limit = 40 })
    HistoryChoice("Orden: ${order.label}", AlertOrder.entries.map { it to it.label }) {
        order = it
        limit = 40
    }
    AnimatedVisibility(filter == "history", enter = panelEnter(), exit = panelExit()) {
        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            HistoryChoice(kinds.getValue(kind), kinds.toList()) { kind = it; limit = 40 }
            HistoryChoice(periods.getValue(days), periods.toList()) { days = it; limit = 40 }
        }
    }
    val canReview = if (parcelFilter == 0) parcels.values.any { it.allowsParcelAction("review", canWrite) }
        else parcels[parcelFilter]?.allowsParcelAction("review", canWrite) == true
    if (api != null && !offline && canReview && filter == "active") {
        FieldAction(onClick = { confirmation = true }, enabled = !busy) { Text("Marcar todos como vistos") }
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
        transitionSpec = {
            val filters = listOf("active", "history", "seen")
            screenMotion(if (filters.indexOf(targetState) > filters.indexOf(initialState)) 1 else -1)
        },
        label = "Filtros de avisos",
    ) { shownFilter ->
        Column {
            val source = when {
                api == null && shownFilter == "active" -> active
                api == null -> dashboard?.objects("alert_history").orEmpty()
                offline && shownFilter == "active" -> active
                else -> history
            }
            val candidates = (source.map {
                if (it.optBoolean("acknowledged")) it else acknowledged[it.optInt("id")] ?: it
            } + acknowledged.values).distinctBy { it.optInt("id") }
            val term = parcelSearchKey(query)
            val matching = candidates.filter { a ->
                val matchesSearch = term.isBlank() || listOf(a.string("title"), a.string("message"),
                    a.string("sensor_id"), parcels[a.optInt("parcel_id")]?.string("name").orEmpty())
                    .any { parcelSearchKey(it).contains(term) }
                val leavingActive = shownFilter == "active" && a.optInt("id") in leaving
                matchesSearch && (parcelFilter == 0 || a.optInt("parcel_id") == parcelFilter) &&
                    (leavingActive || shownFilter == "history" || a.optBoolean("acknowledged") == (shownFilter == "seen")) &&
                    (shownFilter != "history" || kind.isEmpty() || alertKind(a) == kind) &&
                    (shownFilter != "history" || cutoff == null ||
                        runCatching { Instant.parse(a.string("timestamp")) >= cutoff }.getOrDefault(false))
            }
            val sorted = remember(matching, order, parcels) { orderAlerts(matching, order, parcels) }
            val entries = if (order == AlertOrder.Date) sorted else sorted.take(limit)
            AnimatedVisibility(loading && !refreshingInBackground, enter = panelEnter(), exit = panelExit()) {
                LinearProgressIndicator(Modifier.fillMaxWidth())
            }
            if (offline && api != null) Text("Conéctate para actualizar los avisos.", color = InkMuted)
            if (loadError) {
                ErrorText("No se pudieron cargar los avisos.")
                TextButton(onClick = { retry++ }) { Text("Reintentar") }
            }
            if (entries.isEmpty() && (!loading || refreshingInBackground) && !loadError && dashboard != null) {
                Text("No hay avisos con estos filtros.", color = InkMuted)
            }
            val zone = ZoneId.systemDefault()
            val today = end.atZone(zone).toLocalDate()
            var previousDay: LocalDate? = null
            var hasDayHeading = false
            for (alert in entries) {
                val parcel = parcels[alert.optInt("parcel_id")] ?: continue
                val id = alert.optInt("id")
                if (order == AlertOrder.Date) {
                    val day = fieldInstant(alert.string("timestamp"))?.atZone(zone)?.toLocalDate()
                    if (!hasDayHeading || day != previousDay) {
                        key(day) {
                            Text(alertDayLabel(day, today), style = MaterialTheme.typography.titleMedium,
                                modifier = Modifier.padding(vertical = 8.dp))
                        }
                        previousDay = day
                        hasDayHeading = true
                    }
                }
                val canChart = alertKind(alert) in setOf("LOW", "HIGH") &&
                    alert.optDouble("value").isFinite() && parcel.objects("sensors").any {
                        it.string("id") == alert.string("sensor_id")
                    } &&
                    runCatching { Instant.parse(alert.string("timestamp")) }.isSuccess
                key(id) {
                    if (leaving[id] != null) LaunchedEffect(id) {
                        delay(420)
                        leaving[id] = false
                        delay(320)
                        leaving.remove(id)
                    }
                    AnimatedVisibility(shownFilter != "active" || leaving[id] != false,
                        enter = panelEnter(), exit = panelExit()) {
                        Box(Modifier.padding(bottom = 15.dp)) {
                            NoticeCard(
                                alert, parcel, id in activeIds,
                                canMarkSeen = !offline && parcel.allowsParcelAction("review", canWrite) && !alert.optBoolean("acknowledged"),
                                enabled = !busy,
                                open = { openParcel(parcel.optInt("id")) },
                                openChart = if (canChart) ({ openChart(alert) }) else null,
                                openVisit = { openVisit(alert, parcel) },
                                mark = {
                                    seen(id) {
                                        if (shownFilter == "active") leaving[id] = true
                                        acknowledged[id] = JSONObject(alert.toString()).put("acknowledged", true)
                                    }
                                },
                            )
                        }
                    }
                }
            }
            val more = if (order == AlertOrder.Date) api != null && !offline && history.size >= limit
                else sorted.size > entries.size
            if (more && limit < 1000) {
                FieldAction(onClick = { limit = (limit + 40).coerceAtMost(1000) }, enabled = !loading) { Text("Cargar más alertas") }
            }
        }
    }
}

private val AlertDayFormat = DateTimeFormatter.ofPattern("d 'de' MMMM 'de' uuuu", Locale.forLanguageTag("es-ES"))

private fun alertDayLabel(day: LocalDate?, today: LocalDate): String = when (day) {
    null -> "Sin fecha"
    today -> "Hoy"
    today.minusDays(1) -> "Ayer"
    else -> day.format(AlertDayFormat)
}

private fun alertKind(alert: JSONObject): String = when (val type = alert.string("type")) {
    "CAIDO" -> "OFFLINE"
    else -> type
}

private fun alertPriority(alert: JSONObject): Int = when (alertKind(alert)) {
    "HIGH", "LOW" -> 2
    "OFFLINE" -> 1
    else -> 0
}

private fun orderAlerts(rows: List<JSONObject>, order: AlertOrder, parcels: Map<Int, JSONObject>): List<JSONObject> {
    val recent = compareByDescending<JSONObject> { fieldInstant(it.string("timestamp")) ?: Instant.MIN }.thenByDescending { it.optInt("id") }
    return when (order) {
        AlertOrder.Date -> rows.sortedWith(recent)
        AlertOrder.Priority -> rows.sortedWith(compareByDescending<JSONObject>(::alertPriority).then(recent))
        AlertOrder.Parcel -> {
            val spanish = Collator.getInstance(Locale.forLanguageTag("es-ES"))
            rows.sortedWith(compareBy<JSONObject, String>(spanish) {
                parcels[it.optInt("parcel_id")]?.string("name").orEmpty()
            }.then(recent))
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun NoticeCard(
    alert: JSONObject, parcel: JSONObject, active: Boolean, canMarkSeen: Boolean, enabled: Boolean,
    open: () -> Unit, openChart: (() -> Unit)?, openVisit: () -> Unit, mark: () -> Unit,
) {
    val priority = alertPriority(alert)
    val dark = MaterialTheme.colorScheme.background.luminance() < .5f
    val color = when (priority) {
        2 -> if (dark) Color(0xFFFFAB92) else Color(0xFF963D29)
        1 -> if (dark) Color(0xFFCEC1FF) else Color(0xFF625390)
        else -> Forest
    }
    val tint = when (priority) {
        2 -> if (dark) Color(0xFF402C2D) else Color(0xFFF9E5DC)
        1 -> if (dark) Color(0xFF332D48) else Color(0xFFEDE7F7)
        else -> LeafTint
    }
    val acknowledged = alert.optBoolean("acknowledged")
    val header by animateColorAsState(if (acknowledged) LeafTint else tint,
        tween(440, easing = TilthEase), label = "Color del aviso visto")
    val badge by animateColorAsState(if (acknowledged) Forest else color,
        tween(440, easing = TilthEase), label = "Color del icono")
    val state = when {
        alert.optBoolean("resolved") -> "Resuelta"
        alert.optBoolean("acknowledged") -> "Vista"
        active -> "Activa"
        else -> "Registrada"
    }
    Surface(
        color = FieldPaper, contentColor = MaterialTheme.colorScheme.onSurface,
        border = BorderStroke(1.dp, if (active && !acknowledged) color.copy(alpha = .37f) else FieldLine),
        shape = FieldShape, modifier = Modifier.fillMaxWidth(),
    ) {
        Column {
            Row(
                Modifier.fillMaxWidth().background(header).padding(horizontal = 16.dp, vertical = 13.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Surface(color = badge, contentColor = if (dark) Night else Color.White, shape = FieldRounded) {
                    AnimatedContent(acknowledged, modifier = Modifier.size(36.dp),
                        transitionSpec = { screenMotion(1, vertical = true) }, label = "Confirmación de aviso") { seen ->
                        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                            Icon(painterResource(if (seen) R.drawable.state_ok
                                else if (priority == 2) R.drawable.state_alerta else R.drawable.nav_info),
                            null, Modifier.size(19.dp))
                        }
                    }
                }
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                    Text(when (priority) { 2 -> "Prioridad alta"; 1 -> "Prioridad media"; else -> "Información" },
                        color = color, style = MaterialTheme.typography.labelLarge)
                    Text(alert.string("title"), style = MaterialTheme.typography.titleLarge)
                }
            }
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(parcel.string("name"), style = MaterialTheme.typography.titleMedium)
                val message = alert.string("message")
                val name = parcel.string("name")
                val prefix = listOf("$name · ", "$name: ", "$name — ").firstOrNull {
                    name.isNotBlank() && message.startsWith(it, ignoreCase = true)
                }
                val detail = if (prefix == null) message else message.substring(prefix.length).trim()
                if (detail.isNotBlank()) Text(detail, style = MaterialTheme.typography.bodyMedium)
                val timestamp = alert.string("timestamp")
                Text(listOfNotNull(state, timestamp.ifBlank { null }?.let(::localTime)).joinToString(" · "),
                    style = MaterialTheme.typography.labelMedium, color = InkMuted)
                FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                    itemVerticalAlignment = Alignment.CenterVertically) {
                    TextButton(onClick = open) { Text("Ver parcela") }
                    if (canMarkSeen) FieldAction(onClick = mark, enabled = enabled) { Text("Marcar vista") }
                }
                if (openChart != null) FieldAction(onClick = openChart) { Text("Ver gráfica del sensor") }
                FieldAction(onClick = openVisit) { Text("Revisar en campo") }
            }
        }
    }
}

@Composable
internal fun <T> HistoryChoice(label: String, options: List<Pair<T, String>>, change: (T) -> Unit) {
    var expanded by remember { mutableStateOf(false) }
    Box {
        FieldAction(onClick = { expanded = true }) { Text(label) }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            for ((value, title) in options) DropdownMenuItem(text = { Text(title) }, onClick = { expanded = false; change(value) })
        }
    }
}
