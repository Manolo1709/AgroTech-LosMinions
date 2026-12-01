package com.tilth.mobile

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import java.time.temporal.ChronoUnit
import kotlin.math.abs

private data class ChartPoint(val time: Instant, val value: Double)
private data class ChartSeries(val id: String, val label: String, val unit: String, val points: List<ChartPoint>)
private val SeriesColors = listOf(
    Color(0xFF246E52), Color(0xFFAD432C), Color(0xFF345D9D), Color(0xFF855382), Color(0xFF815E17),
)

private fun demoSeries(
    parcel: JSONObject, from: Instant, sensorEnd: Instant, forecastEnd: Instant, forecast: Boolean,
): List<ChartSeries> {
    fun sample(label: String, unit: String, id: String, base: Double, last: Instant): ChartSeries {
        val span = Duration.between(from, last).seconds.coerceAtLeast(0)
        val points = (0..35).map {
            val value = base + kotlin.math.sin(it * .45) * (base * .05 + 1)
            ChartPoint(from.plusSeconds(span * it / 35), value.coerceAtLeast(0.0))
        }
        return ChartSeries(id, label, unit, points)
    }
    val sensors = if (sensorEnd < from) emptyList() else parcel.objects("sensors").mapNotNull { sensor ->
        val value = sensor.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite) ?: return@mapNotNull null
        sample(sensorLabel(sensor.string("type")), sensor.string("unit"), sensor.string("id"), value, sensorEnd)
    }
    return if (!forecast) sensors else sensors + listOf(
        sample("Temperatura exterior", "°C", "forecast-temperature", 18.0, forecastEnd),
        sample("Lluvia", "mm", "forecast-rain", 1.2, forecastEnd),
    )
}

private fun instant(value: String): Instant? = runCatching { Instant.parse(value) }.getOrNull()

private fun chartSeries(data: JSONObject): List<ChartSeries> {
    fun points(rows: List<JSONObject>, key: String) = rows.mapNotNull { row ->
        val time = instant(row.string("t")) ?: return@mapNotNull null
        val value = row.optDouble(key).takeIf(Double::isFinite) ?: return@mapNotNull null
        ChartPoint(time, value)
    }
    val sensors = data.objects("series").map {
        ChartSeries(it.string("sensor_id"), it.string("label"), it.string("unit"), points(it.objects("points"), "avg"))
    }
    val weather = data.objects("weather")
    return (sensors + listOf(
        ChartSeries("forecast-temperature", "Temperatura exterior", "°C", points(weather, "temp")),
        ChartSeries("forecast-rain", "Lluvia", "mm", points(weather, "lluvia_mm")),
    )).filter { it.points.isNotEmpty() }
}

@Composable
internal fun ParcelChart(api: TilthApi?, parcel: JSONObject, offline: Boolean, generated: String) {
    val id = parcel.optInt("id")
    var period by remember(id) { mutableStateOf("24 h") }
    var zoom by remember(id) { mutableStateOf<Pair<Instant, Instant>?>(null) }
    var hidden by remember(id) { mutableStateOf(emptySet<String>()) }
    var data by remember(id) { mutableStateOf<JSONObject?>(null) }
    var error by remember(id) { mutableStateOf("") }
    var retry by remember(id) { mutableIntStateOf(0) }
    var loading by remember(id) { mutableStateOf(true) }
    val forecast = period == "Con previsión"
    val now = remember(id, period, retry, api) {
        val today = Instant.now().truncatedTo(ChronoUnit.SECONDS)
        if (api == null) instant(generated) ?: today else today
    }
    val hours = when (period) { "6 h" -> 6L; "7 d" -> 168L; "30 d" -> 720L; else -> 24L }
    val periodStart = now.minus(hours, ChronoUnit.HOURS)
    val periodEnd = if (forecast) now.plus(2, ChronoUnit.DAYS) else now
    val from = zoom?.first ?: periodStart
    val to = zoom?.second ?: periodEnd
    LaunchedEffect(api, id, offline, from, to, forecast, retry) {
        if (api == null || offline) return@LaunchedEffect
        loading = true
        error = ""
        try {
            data = api.request("/parcels/$id/series?from=$from&to=$to&points=260&weather=$forecast") as JSONObject
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (exception: Exception) {
            error = exception.message ?: "No se pudo cargar la gráfica."
        } finally {
            loading = false
        }
    }
    PanelHeading("Gráfica de la parcela")
    HistoryChoice(period, listOf("6 h", "24 h", "7 d", "30 d", "Con previsión").map { it to it }) {
        period = it
        zoom = null
    }
    if (zoom != null) TextButton(onClick = { zoom = null }) { Text("Restablecer escala") }
    if (offline) {
        Text("Conéctate para cargar la gráfica.", color = InkMuted)
        return
    }
    if (api != null && loading) {
        LinearProgressIndicator(Modifier.fillMaxWidth())
        return
    }
    if (error.isNotEmpty()) {
        ErrorText(error)
        TextButton(onClick = { retry++ }) { Text("Reintentar") }
        return
    }
    val baseSeries = remember(data, parcel, periodStart, periodEnd, api, forecast) {
        if (api == null) demoSeries(parcel, periodStart, now, periodEnd, forecast)
        else data?.let(::chartSeries).orEmpty()
    }
    val series = baseSeries.mapNotNull { item ->
        val points = item.points.filter { it.time >= from && it.time <= to }
        if (points.isEmpty()) null else item.copy(points = points)
    }
    if (series.isEmpty()) {
        Text("No hay lecturas en este periodo.")
        return
    }
    val colors = series.mapIndexed { index, item -> item.id to SeriesColors[index % SeriesColors.size] }.toMap()
    val shown = series.filterNot { it.id in hidden }
    val ranges = shown.groupBy { it.unit }.mapValues { (_, rows) ->
        val values = rows.flatMap { it.points }.map { it.value }
        val low = values.min()
        val high = values.max()
        if (high == low) (low - 1) to (high + 1) else low to high
    }
    for (item in series) {
        FilterChip(selected = item.id !in hidden, onClick = {
            hidden = if (item.id in hidden) hidden - item.id else hidden + item.id
        }, label = { Text("${item.label} · ${displayNumber(item.points.last().value)} ${item.unit}", color = colors.getValue(item.id)) })
    }
    Text("Arrastra sobre un tramo para ampliarlo. Cada unidad tiene su propia escala.", style = MaterialTheme.typography.bodySmall)
    for ((unit, range) in ranges) Text(
        "${displayNumber(range.first)} a ${displayNumber(range.second)} $unit",
        style = MaterialTheme.typography.labelMedium, color = InkMuted,
    )
    var dragStart by remember(from, to) { mutableFloatStateOf(0f) }
    var dragEnd by remember(from, to) { mutableFloatStateOf(0f) }
    var dragging by remember(from, to) { mutableStateOf(false) }
    val millis = Duration.between(from, to).toMillis()
    Canvas(Modifier.fillMaxWidth().height(220.dp).pointerInput(from, to) {
        detectHorizontalDragGestures(
            onDragStart = { dragStart = it.x; dragEnd = it.x; dragging = true },
            onHorizontalDrag = { change, amount -> change.consume(); dragEnd += amount },
            onDragEnd = {
                dragging = false
                val width = size.width.toFloat().coerceAtLeast(1f)
                val first = minOf(dragStart, dragEnd).coerceIn(0f, width)
                val last = maxOf(dragStart, dragEnd).coerceIn(0f, width)
                if (abs(last - first) >= 24f) {
                    val left = from.plusMillis((first / width * millis).toLong())
                    val right = from.plusMillis((last / width * millis).toLong())
                    if (Duration.between(left, right).seconds >= 60) zoom = left to right
                }
            },
            onDragCancel = { dragging = false },
        )
    }) {
        drawRect(FieldPaper)
        for (i in 0..4) {
            val y = size.height * i / 4
            drawLine(FieldLine, Offset(0f, y), Offset(size.width, y), 1.dp.toPx())
        }
        val top = 7.dp.toPx()
        for (item in shown) {
            val (low, high) = ranges.getValue(item.unit)
            val color = colors.getValue(item.id)
            val points = item.points.filter { it.time >= from && it.time <= to }.map {
                val x = Duration.between(from, it.time).toMillis().toFloat() / millis * size.width
                val y = top + (1 - (it.value - low) / (high - low)).toFloat() * (size.height - 2 * top)
                Offset(x, y)
            }
            if (points.size == 1) drawCircle(color, 3.dp.toPx(), points.first())
            for ((a, b) in points.zipWithNext()) drawLine(color, a, b, 2.dp.toPx())
        }
        if (dragging) {
            val left = minOf(dragStart, dragEnd).coerceIn(0f, size.width)
            val right = maxOf(dragStart, dragEnd).coerceIn(0f, size.width)
            drawRect(Forest.copy(alpha = .16f), Offset(left, 0f), Size(right - left, size.height))
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(localTime(from.toString()), style = MaterialTheme.typography.labelSmall)
        Text(localTime(to.toString()), style = MaterialTheme.typography.labelSmall)
    }
}
