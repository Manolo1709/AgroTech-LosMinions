
package com.tilth.mobile

import android.net.Uri
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.time.Instant
import java.time.temporal.ChronoUnit
import kotlin.math.abs
import kotlin.math.sin

private enum class Period(val title: String, val hours: Long, val interval: String) {
    Day("24 h", 24, "hour"),
    TwoDays("48 h", 48, "hour"),
    Week("7 días", 168, "day"),
    Month("30 días", 720, "day"),
}
private data class Bucket(val time: Long, val mean: Double)

@Composable
internal fun SensorHistory(api: TilthApi?, sensor: JSONObject, offline: Boolean, alert: JSONObject? = null) {
    val eventTime = alert?.string("timestamp")?.let(::parseTime)
    val sensorId = sensor.string("id")
    var period by rememberSaveable(sensorId, eventTime) { mutableStateOf(Period.Day) }
    var retry by remember { mutableIntStateOf(0) }
    var result by remember(sensorId, period, eventTime) { mutableStateOf<JSONObject?>(null) }
    var error by remember(sensorId, period, eventTime) { mutableStateOf(false) }
    PanelHeading(sensorLabel(sensor.string("type")))
    Text("Histórico · $sensorId", color = InkMuted)
    if (alert != null) {
        Text(alert.string("title"), style = MaterialTheme.typography.titleMedium)
        Text(localTime(alert.string("timestamp")), color = InkMuted)
    }
    Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        for (option in Period.entries) FieldFilter(selected = period == option, onClick = { period = option },
            label = { Text(option.title) }, modifier = Modifier.heightIn(min = 48.dp))
    }

    LaunchedEffect(api, sensorId, eventTime, period, offline, retry) {
        if (api == null || offline) return@LaunchedEffect
        error = false
        val now = Instant.now().truncatedTo(ChronoUnit.SECONDS)
        val end = eventTime?.let {
            minOf(now, Instant.ofEpochSecond(it).plus(period.hours / 2, ChronoUnit.HOURS))
        } ?: now
        val from = end.minus(period.hours, ChronoUnit.HOURS)
        try {
            val id = Uri.encode(sensorId)
            result = api.request("/sensors/$id/stats?interval=${period.interval}&from=$from&to=$end") as JSONObject
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            error = true
        }
    }
    val demoEnd = parseTime(sensor.optJSONObject("last")?.string("timestamp").orEmpty())
    val demoValue = sensor.optJSONObject("last")?.optDouble("value")?.takeIf { it.isFinite() }
    val sample = remember(period, demoEnd, demoValue) {
        if (api == null && demoEnd != null && demoValue != null) {
            val count = if (period.interval == "hour") period.hours.toInt() else (period.hours / 24).toInt()
            List(count) { i ->
                val step = if (period.interval == "hour") 3600 else 86400
                val variation = if (i == count - 1) 0.0 else sin(i * .65) * (abs(demoValue) * .10 + 1)
                Bucket(demoEnd - (count - 1L - i) * step, (demoValue + variation).coerceAtLeast(0.0))
            }
        } else emptyList()
    }
    val points = if (api == null) sample else result?.objects("buckets")?.mapNotNull {
        val time = parseTime(it.string("start"))
        val mean = it.optDouble("avg")
        if (time != null && mean.isFinite()) Bucket(time, mean) else null
    }.orEmpty()
    when {
        offline -> Text("Conéctate para cargar el histórico.", color = InkMuted)
        error -> {
            ErrorText("No se pudo cargar el histórico.")
            TextButton(onClick = { retry++ }) { Text("Reintentar") }
        }
        api != null && result == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
        points.isEmpty() -> Text("No hay lecturas en ese periodo.", color = InkMuted)
    }
    if (points.isNotEmpty()) {
        val low = sensor.optDouble("range_low").takeIf { it.isFinite() }
        val high = sensor.optDouble("range_high").takeIf { it.isFinite() }
        val unit = sensor.string("unit")
        val min = result?.optDouble("min")?.takeIf { it.isFinite() } ?: points.minOf { it.mean }
        val max = result?.optDouble("max")?.takeIf { it.isFinite() } ?: points.maxOf { it.mean }
        val average = result?.optDouble("avg")?.takeIf { it.isFinite() } ?: points.map { it.mean }.average()
        val count = result?.optInt("count") ?: points.size
        for (pair in listOf(
            listOf("Mínimo" to "${displayNumber(min)} $unit", "Media" to "${displayNumber(average)} $unit"),
            listOf("Máximo" to "${displayNumber(max)} $unit", "Lecturas" to count.toString()),
        )) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            for ((label, value) in pair) Surface(Modifier.weight(1f), color = FieldPaper, shape = FieldShape) {
                Column(Modifier.padding(12.dp)) {
                    Text(label, color = InkMuted, style = MaterialTheme.typography.labelLarge)
                    Text(value, color = Forest, style = MaterialTheme.typography.titleLarge)
                }
            }
        }
        val from = result?.string("date_from")?.let(::parseTime) ?: points.first().time
        val to = result?.string("date_to")?.let(::parseTime) ?: points.last().time
        Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                TrendChart(points, from, to, period, low, high, eventTime)
                Text("${localTime(Instant.ofEpochSecond(from).toString())} – ${localTime(Instant.ofEpochSecond(to).toString())}",
                    style = MaterialTheme.typography.bodySmall, color = InkMuted)
                if (low != null && high != null) Text("Franja sombreada · Rango ideal ${displayNumber(low)}–${displayNumber(high)} $unit",
                    style = MaterialTheme.typography.bodySmall, color = InkMuted)
                if (eventTime != null && eventTime in from..to) Text("Línea roja · Momento del aviso", color = InkMuted)
                Text(if (period.interval == "hour") "Media por hora" else "Media diaria", color = InkMuted)
            }
        }
    }
}

private fun parseTime(text: String): Long? = runCatching { Instant.parse(text).epochSecond }.getOrNull()

@Composable
private fun TrendChart(points: List<Bucket>, from: Long, to: Long, period: Period, low: Double?, high: Double?, eventTime: Long?) {
    val bottom = minOf(points.minOf { it.mean }, low ?: Double.POSITIVE_INFINITY)
    val top = maxOf(points.maxOf { it.mean }, high ?: Double.NEGATIVE_INFINITY)
    val padding = ((top - bottom) * .1).coerceAtLeast(.1)
    val min = bottom - padding
    val span = top + padding - min
    val gap = if (period.interval == "hour") 3600L else 86400L
    val fieldLineColor = FieldLine
    val forestColor = Forest
    val idealColor = LeafTint
    val eventColor = MaterialTheme.colorScheme.error
    Canvas(Modifier.fillMaxWidth().height(170.dp)) {
        fun y(value: Double) = size.height * (1 - (value - min) / span).toFloat()
        fun x(time: Long) = size.width * ((time - from).toDouble() / (to - from).coerceAtLeast(1)).toFloat().coerceIn(0f, 1f)
        if (low != null && high != null && high > low) {
            drawRect(idealColor, topLeft = Offset(0f, y(high)), size = Size(size.width, y(low) - y(high)))
        }
        repeat(4) { i ->
            val line = (i + 1) * size.height / 5
            drawLine(fieldLineColor, Offset(0f, line), Offset(size.width, line), 1.dp.toPx())
        }
        if (eventTime != null && eventTime in from..to) {
            val position = x(eventTime)
            drawLine(eventColor, Offset(position, 0f), Offset(position, size.height), 2.dp.toPx())
        }
        points.zipWithNext().forEach { (a, b) ->
            if (b.time - a.time <= gap) drawLine(forestColor, Offset(x(a.time), y(a.mean)), Offset(x(b.time), y(b.mean)), 2.dp.toPx())
        }
        for (point in points) drawCircle(forestColor, 2.dp.toPx(), Offset(x(point.time), y(point.mean)))
    }
}
