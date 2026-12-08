package com.tilth.mobile

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONObject
import java.time.Duration
import java.time.Instant
import java.time.temporal.ChronoUnit
import kotlin.math.abs

private data class ChartPoint(val time: Instant, val value: Double)
private data class ChartSeries(
    val id: String, val label: String, val unit: String, val points: List<ChartPoint>,
    val low: Double? = null, val high: Double? = null,
)
private data class ChartNotice(val time: Instant, val title: String, val sensor: String)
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
        ChartSeries(it.string("sensor_id"), it.string("label"), it.string("unit"), points(it.objects("points"), "avg"),
            it.optDouble("range_low").takeIf(Double::isFinite), it.optDouble("range_high").takeIf(Double::isFinite))
    }
    val weather = data.objects("weather")
    return (sensors + listOf(
        ChartSeries("forecast-temperature", "Temperatura exterior", "°C", points(weather, "temp")),
        ChartSeries("forecast-rain", "Lluvia", "mm", points(weather, "lluvia_mm")),
    )).filter { it.points.isNotEmpty() }
}

@Composable
internal fun ParcelChart(api: TilthApi?, parcel: JSONObject, offline: Boolean, generated: String, alert: JSONObject? = null,
    openResponse: (Int) -> Unit) {
    val id = parcel.optInt("id")
    val alertTime = alert?.string("timestamp")?.let(::instant)
    val alertValue = alert?.optDouble("value")?.takeIf(Double::isFinite)
    val sensorId = alert?.string("sensor_id").orEmpty()
    val sensor = parcel.objects("sensors").firstOrNull { it.string("id") == sensorId }
    val thresholdName = if (alert?.string("type") == "HIGH") "threshold_high" else "threshold_low"
    val threshold = sensor?.optDouble(thresholdName)?.takeIf(Double::isFinite)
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
    val periodEnd = when {
        forecast -> now.plus(2, ChronoUnit.DAYS)
        alertTime != null -> minOf(now, alertTime.plus(hours / 2, ChronoUnit.HOURS))
        else -> now
    }
    val periodStart = (if (forecast) now else periodEnd).minus(hours, ChronoUnit.HOURS)
    var bands by rememberSaveable(id) { mutableStateOf(true) }
    var scaleOptions by rememberSaveable(id) { mutableStateOf(false) }
    var leftAxis by remember(id) { mutableStateOf<String?>(null) }
    var rightAxis by remember(id) { mutableStateOf<String?>(null) }
    val from = zoom?.first ?: periodStart
    val to = zoom?.second ?: periodEnd
    val watering = rememberWateringLog(api, parcel, offline, from, to.plusMillis(1), retry)
    var showWatering by remember(id) { mutableStateOf(true) }
    val events = remember(watering.rows) {
        watering.rows.mapNotNull { row -> fieldInstant(row.string("t"))?.let { it to row } }
    }
    var selectedWatering by remember(from, to) { mutableStateOf<Pair<Instant, JSONObject>?>(null) }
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
    if (alertTime != null && alertValue != null) FieldReveal(100) {
        Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(alert.string("title"), style = MaterialTheme.typography.titleMedium, color = Forest)
                Text("${displayNumber(alertValue)} ${sensor?.string("unit").orEmpty()} · ${localTime(alertTime.toString())}",
                    color = Forest)
                if (threshold != null) Text("Límite actual · ${displayNumber(threshold)} ${sensor?.string("unit").orEmpty()}",
                    style = MaterialTheme.typography.labelMedium, color = InkMuted)
            }
        }
    }
    HistoryChoice(period, listOf("6 h", "24 h", "7 d", "30 d", "Con previsión").map { it to it }) {
        period = it
        zoom = null
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        FieldFilter(bands, { bands = true }, label = { Text("Por sensor") })
        FieldFilter(!bands, { bands = false }, label = { Text("Comparar curvas") })
    }
    fun scale(factor: Double) {
        val duration = Duration.between(from, to).seconds
        val window = (duration * factor).toLong().coerceIn(120, 45L * 86400)
        val center = from.plusSeconds(duration / 2)
        zoom = center.minusSeconds(window / 2) to center.plusSeconds(window / 2)
    }
    fun shift(direction: Long) {
        val step = (Duration.between(from, to).seconds / 2).coerceAtLeast(60) * direction
        zoom = from.plusSeconds(step) to to.plusSeconds(step)
    }
    TextButton(onClick = { scaleOptions = !scaleOptions }, enabled = !offline) {
        Text(if (scaleOptions) "Ocultar controles de escala" else "Ajustar escala")
    }
    if (scaleOptions) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FieldAction(onClick = { scale(.5) }, modifier = Modifier.weight(1f), enabled = !offline) { Text("Acercar") }
            FieldAction(onClick = { scale(2.0) }, modifier = Modifier.weight(1f), enabled = !offline) { Text("Alejar") }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FieldAction(onClick = { shift(-1) }, modifier = Modifier.weight(1f), enabled = !offline) { Text("‹ Anterior") }
            FieldAction(onClick = { shift(1) }, modifier = Modifier.weight(1f), enabled = !offline) { Text("Siguiente ›") }
        }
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
        if (api == null) demoSeries(parcel, periodStart, minOf(now, periodEnd), periodEnd, forecast)
        else data?.let(::chartSeries).orEmpty()
    }
    val focusedPoint = if (alertTime != null && alertValue != null && alertTime >= from && alertTime <= to)
        ChartPoint(alertTime, alertValue) else null
    val withFocus = if (focusedPoint != null && sensor != null && baseSeries.none { it.id == sensorId }) {
        baseSeries + ChartSeries(sensorId, sensorLabel(sensor.string("type")), sensor.string("unit"), emptyList())
    } else baseSeries
    val series = withFocus.mapNotNull { item ->
        val points = item.points.filter { it.time >= from && it.time <= to && (item.id != sensorId || it.time != focusedPoint?.time) }
            .let { if (item.id == sensorId && focusedPoint != null) (it + focusedPoint).sortedBy(ChartPoint::time) else it }
        if (points.isEmpty()) null else item.copy(points = points)
    }
    if (series.isEmpty()) {
        Text("No hay lecturas en este periodo.")
        return
    }
    val colors = series.mapIndexed { index, item -> item.id to SeriesColors[index % SeriesColors.size] }.toMap()
    val shown = series.filterNot { it.id in hidden }
    val moistureIds = parcel.objects("sensors").filter { it.string("type") == "humedad_suelo" }
        .map { it.string("id") }.toSet()
    val moisture = series.filter { it.id in moistureIds }
    val markedEvents = if (showWatering && shown.any { it.id in moistureIds }) events else emptyList()
    val notices = remember(data, focusedPoint, alert) {
        data?.objects("alerts").orEmpty().mapNotNull { item ->
            val time = instant(item.string("t")) ?: return@mapNotNull null
            ChartNotice(time, item.string("title"), item.string("sensor_id"))
        } + listOfNotNull(focusedPoint?.let { ChartNotice(it.time, alert?.string("title").orEmpty(), sensorId) })
    }
    var selectedTime by remember(from, to) { mutableStateOf<Instant?>(null) }
    val focusedSeries = shown.firstOrNull { it.id == sensorId && focusedPoint != null }
    val highlight = remember(focusedPoint, focusedSeries?.id) { Animatable(0f) }
    LaunchedEffect(highlight) {
        if (focusedSeries != null) highlight.animateTo(1f, tween(820, easing = TilthEase))
    }
    val ranges = shown.groupBy { it.unit }.mapValues { (_, rows) ->
        val values = rows.flatMap { it.points }.map { it.value } +
            listOfNotNull(threshold.takeIf { rows.any { it.id == focusedSeries?.id } })
        val low = values.min()
        val high = values.max()
        if (high == low) (low - 1) to (high + 1) else low to high
    }
    if (!bands) for (item in series) {
        FieldFilter(selected = item.id !in hidden, onClick = {
            hidden = if (item.id in hidden) hidden - item.id else hidden + item.id
        }, label = { Text("${item.label} · ${displayNumber(item.points.last().value)} ${item.unit}", color = colors.getValue(item.id)) })
    }
    if (moisture.isNotEmpty()) {
        FieldFilter(showWatering, { showWatering = !showWatering; selectedWatering = null },
            label = { Text("Riegos registrados") })
        if (showWatering && watering.loading) Text("Cargando riegos…", color = InkMuted)
        if (showWatering && watering.error) TextButton(onClick = { retry++ }) { Text("Reintentar carga de riegos") }
        if (showWatering && watering.partial) Text("El historial de riegos mostrado puede estar incompleto.", color = InkMuted)
    }
    if (bands) {
        Text("Toca una franja para consultar un momento en todos los sensores. Arrastra para ampliar un tramo.",
            style = MaterialTheme.typography.bodySmall, color = InkMuted)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(localTime(from.toString()), style = MaterialTheme.typography.labelSmall)
            Text(localTime(to.toString()), style = MaterialTheme.typography.labelSmall)
        }
        selectedTime?.let { Text("Lecturas cerca de ${localTime(it.toString())}", color = Forest) }
        for (item in series) key(item.id) {
            val linked = parcel.objects("sensors").firstOrNull { it.string("id") == item.id }
            val min = item.low ?: linked?.optDouble("range_low")?.takeIf(Double::isFinite)
            val max = item.high ?: linked?.optDouble("range_high")?.takeIf(Double::isFinite)
            SensorChartBand(item.copy(low = min, high = max), from, to, colors.getValue(item.id),
                notices.filter { it.sensor == item.id && it.time in from..to }.distinct(),
                if (showWatering && item.id in moistureIds) events else emptyList(),
                selectedTime, { time -> selectedTime = time }, { zoom = it },
                { selectedWatering = it })
        }
    } else {
        val units = ranges.keys.toList()
        val left = leftAxis?.takeIf { it in units } ?: units.firstOrNull()
        val right = rightAxis?.takeIf { it != left && it in units } ?: units.firstOrNull { it != left }
        if (left != null && units.size > 1) {
            HistoryChoice("Eje izquierdo · $left", units.map { it to it }) {
                leftAxis = it
                if (rightAxis == it) rightAxis = left
            }
            HistoryChoice("Eje derecho · $right", units.filter { it != left }.map { it to it }) { rightAxis = it }
        }
        Text("Arrastra sobre un tramo para ampliarlo. Cada unidad tiene su propia escala.",
            style = MaterialTheme.typography.bodySmall)
        for ((unit, range) in ranges.filterKeys { it != left && it != right }) Text(
            "${displayNumber(range.first)} a ${displayNumber(range.second)} $unit",
            style = MaterialTheme.typography.labelMedium, color = InkMuted,
        )
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(left?.let { "${displayNumber(ranges.getValue(it).second)} $it" }.orEmpty(), color = InkMuted)
            Text(right?.let { "${displayNumber(ranges.getValue(it).second)} $it" }.orEmpty(), color = InkMuted)
        }
        var dragStart by remember(from, to) { mutableFloatStateOf(0f) }
        var dragEnd by remember(from, to) { mutableFloatStateOf(0f) }
        var dragging by remember(from, to) { mutableStateOf(false) }
        val millis = Duration.between(from, to).toMillis()
        Canvas(Modifier.fillMaxWidth().height(220.dp).pointerInput(from, to, markedEvents) {
            detectTapGestures { point ->
                val width = size.width.toFloat().coerceAtLeast(1f)
                selectedWatering = markedEvents.minByOrNull {
                    abs(Duration.between(from, it.first).toMillis().toFloat() / millis * width - point.x)
                }?.takeIf {
                    abs(Duration.between(from, it.first).toMillis().toFloat() / millis * width - point.x) <= 23.dp.toPx()
                }
            }
        }.pointerInput(from, to) {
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
            fun y(value: Double, range: Pair<Double, Double>) =
                top + (1 - (value - range.first) / (range.second - range.first)).toFloat() * (size.height - 2 * top)
            fun x(time: Instant) = Duration.between(from, time).toMillis().toFloat() / millis * size.width
            for (item in shown) {
                val range = ranges.getValue(item.unit)
                val color = colors.getValue(item.id)
                val points = item.points.map { Offset(x(it.time), y(it.value, range)) }
                if (points.size == 1) drawCircle(color, 3.dp.toPx(), points.first())
                for ((a, b) in points.zipWithNext()) drawLine(color, a, b, 2.dp.toPx())
            }
            for ((time, entry) in markedEvents) {
                val column = x(time).coerceIn(5.dp.toPx(), size.width - 5.dp.toPx())
                val picked = selectedWatering?.second == entry
                val marker = Color(0xFF345D9D)
                drawLine(marker.copy(alpha = if (picked) .95f else .55f), Offset(column, 0f),
                    Offset(column, size.height), (if (picked) 3.dp else 1.5.dp).toPx(),
                    pathEffect = PathEffect.dashPathEffect(floatArrayOf(5.dp.toPx(), 4.dp.toPx())))
                drawCircle(marker, (if (picked) 5.dp else 4.dp).toPx(), Offset(column, size.height - 6.dp.toPx()))
            }
            if (focusedSeries != null && focusedPoint != null) {
                val range = ranges.getValue(focusedSeries.unit)
                val point = Offset(x(focusedPoint.time), y(focusedPoint.value, range))
                val progress = highlight.value
                val color = Color(0xFF963D29)
                if (threshold != null) {
                    val ordinate = y(threshold, range)
                    drawLine(color.copy(alpha = progress * .75f), Offset(0f, ordinate),
                        Offset(size.width * progress, ordinate), 2.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(7.dp.toPx(), 5.dp.toPx())))
                }
                drawLine(color.copy(alpha = progress * .35f), Offset(point.x, 0f), Offset(point.x, size.height), 1.dp.toPx())
                drawCircle(color.copy(alpha = progress * .24f), (5 + 6 * progress).dp.toPx(), point)
                drawCircle(FieldPaper.copy(alpha = progress), 6.dp.toPx(), point)
                drawCircle(color.copy(alpha = progress), 4.dp.toPx(), point)
            }
            if (dragging) {
                val left = minOf(dragStart, dragEnd).coerceIn(0f, size.width)
                val right = maxOf(dragStart, dragEnd).coerceIn(0f, size.width)
                drawRect(Forest.copy(alpha = .16f), Offset(left, 0f), Size(right - left, size.height))
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(left?.let { "${displayNumber(ranges.getValue(it).first)} $it" }.orEmpty(), color = InkMuted)
            Text(right?.let { "${displayNumber(ranges.getValue(it).first)} $it" }.orEmpty(), color = InkMuted)
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text(localTime(from.toString()), style = MaterialTheme.typography.labelSmall)
            Text(localTime(to.toString()), style = MaterialTheme.typography.labelSmall)
        }
    }
    val selectableWatering = if (bands && showWatering && moisture.isNotEmpty()) events else markedEvents
    if (selectableWatering.isNotEmpty()) HistoryChoice(
        selectedWatering?.let { "Riego · ${localTime(it.first.toString())}" } ?: "Elegir un riego",
        selectableWatering.map { event ->
            val amount = event.second.optDouble("mm").takeIf(Double::isFinite)?.let { "${displayNumber(it)} mm · " }.orEmpty()
            event to (amount + localTime(event.first.toString()))
        },
    ) { selectedWatering = it }
    selectedWatering?.takeIf { it in selectableWatering }?.let { (time, entry) ->
        Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(13.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text(entry.string("title").ifBlank { "Riego registrado" }, style = MaterialTheme.typography.titleMedium)
                Text(localTime(time.toString()), color = InkMuted)
                val eventId = entry.optInt("id")
                if (eventId > 0) FieldAction(onClick = { openResponse(eventId) }) { Text("Comprobar el riego") }
                for (line in moisture) {
                    if (line.id in hidden) continue
                    val before = line.points.lastOrNull { it.time < time }
                    val after = line.points.firstOrNull { it.time > time }
                    if (before == null && after == null) continue
                    Text("${line.label} · ${line.id}", style = MaterialTheme.typography.labelLarge)
                    val readings = listOfNotNull(
                        before?.let { "Antes ${displayNumber(it.value)} ${line.unit}" },
                        after?.let { "Después ${displayNumber(it.value)} ${line.unit}" },
                    )
                    Text(readings.joinToString(" · "), color = InkMuted)
                }
            }
        }
    }
}

@Composable
private fun SensorChartBand(
    series: ChartSeries, from: Instant, to: Instant, color: Color, notices: List<ChartNotice>,
    watering: List<Pair<Instant, JSONObject>>, selected: Instant?, onTime: (Instant) -> Unit,
    onZoom: (Pair<Instant, Instant>) -> Unit, onWatering: (Pair<Instant, JSONObject>?) -> Unit,
) {
    val reading = selected?.let { time ->
        series.points.minByOrNull { abs(Duration.between(it.time, time).toMillis()) }
    } ?: series.points.last()
    val values = series.points.map { it.value } + listOfNotNull(series.low, series.high)
    val min = values.min()
    val max = values.max()
    val spread = (max - min).takeIf { it > 0 } ?: 2.0
    val scaleLow = min - spread * .12
    val scaleHigh = max + spread * .12
    val span = Duration.between(from, to).toMillis().coerceAtLeast(1)
    val reveal = remember(from, to, series.id) { Animatable(0f) }
    LaunchedEffect(reveal) { reveal.animateTo(1f, tween(640, easing = TilthEase)) }
    val tap by rememberUpdatedState(onTime)
    val chooseWatering by rememberUpdatedState(onWatering)
    val zoom by rememberUpdatedState(onZoom)
    var first by remember(from, to) { mutableFloatStateOf(0f) }
    var last by remember(from, to) { mutableFloatStateOf(0f) }
    var dragging by remember(from, to) { mutableStateOf(false) }
    fun timeAt(x: Float, width: Float) = from.plusMillis((x.coerceIn(0f, width) / width * span).toLong())
    fun fraction(time: Instant) = Duration.between(from, time).toMillis().toFloat() / span
    val closestNotice = if (selected == null) null else notices.minByOrNull { abs(Duration.between(it.time, selected).toMillis()) }
        ?.takeIf { abs(Duration.between(it.time, selected).toMillis()) <= span / 30 }
    Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(series.label, style = MaterialTheme.typography.titleMedium, color = Forest)
            Text("${displayNumber(reading.value)} ${series.unit}", style = MaterialTheme.typography.headlineSmall, color = color)
            if (selected != null) Text(localTime(reading.time.toString()), color = InkMuted, style = MaterialTheme.typography.bodySmall)
            val idealLow = series.low
            val idealHigh = series.high
            if (idealLow != null && idealHigh != null)
                Text("Rango ideal · ${displayNumber(idealLow)}–${displayNumber(idealHigh)} ${series.unit}",
                    color = Forest, style = MaterialTheme.typography.labelSmall)
            Text(displayNumber(scaleHigh), style = MaterialTheme.typography.labelSmall, color = InkMuted)
            Canvas(Modifier.fillMaxWidth().height(100.dp).pointerInput(from, to, watering) {
                detectTapGestures { point ->
                    val width = size.width.toFloat().coerceAtLeast(1f)
                    tap(timeAt(point.x, width))
                    chooseWatering(watering.minByOrNull { abs(fraction(it.first) * width - point.x) }
                        ?.takeIf { abs(fraction(it.first) * width - point.x) <= 23.dp.toPx() })
                }
            }.pointerInput(from, to) {
                detectHorizontalDragGestures(
                    onDragStart = { first = it.x; last = it.x; dragging = true },
                    onHorizontalDrag = { change, amount -> change.consume(); last += amount },
                    onDragCancel = { dragging = false },
                    onDragEnd = {
                        dragging = false
                        val width = size.width.toFloat().coerceAtLeast(1f)
                        val a = timeAt(minOf(first, last), width)
                        val b = timeAt(maxOf(first, last), width)
                        if (abs(first - last) >= 24.dp.toPx() && Duration.between(a, b).seconds >= 60) zoom(a to b)
                    },
                )
            }) {
                fun x(time: Instant) = fraction(time) * size.width
                fun y(value: Double) = ((scaleHigh - value) / (scaleHigh - scaleLow)).toFloat() * size.height
                for (i in 0..3) {
                    val y = size.height * i / 3
                    drawLine(FieldLine, Offset(0f, y), Offset(size.width, y), 1.dp.toPx())
                }
                if (idealLow != null && idealHigh != null && idealHigh > idealLow) {
                    val top = y(idealHigh)
                    val bottom = y(idealLow)
                    drawRect(LeafTint, Offset(0f, top), Size(size.width, bottom - top))
                    clipRect(top = top, bottom = bottom) {
                        val step = 9.dp.toPx()
                        for (n in 0..((size.width + bottom - top) / step).toInt()) {
                            val x = n * step
                            drawLine(Forest.copy(alpha = .14f), Offset(x, top), Offset(x - (bottom - top), bottom), 1.dp.toPx())
                        }
                    }
                }
                for (notice in notices) {
                    val x = x(notice.time)
                    drawLine(Color(0xFF9B462D).copy(alpha = .68f), Offset(x, 0f), Offset(x, size.height), 1.dp.toPx())
                    drawCircle(Color(0xFF9B462D), 3.dp.toPx(), Offset(x, 6.dp.toPx()))
                }
                for ((time, _) in watering) {
                    val x = x(time)
                    drawLine(Color(0xFF345D9D), Offset(x, 0f), Offset(x, size.height),
                        1.dp.toPx(), pathEffect = PathEffect.dashPathEffect(floatArrayOf(5.dp.toPx(), 4.dp.toPx())))
                    drawCircle(Color(0xFF345D9D), 3.dp.toPx(), Offset(x, size.height - 4.dp.toPx()))
                }
                clipRect(right = size.width * reveal.value) {
                    for ((a, b) in series.points.zipWithNext()) drawLine(color,
                        Offset(x(a.time), y(a.value)), Offset(x(b.time), y(b.value)), 2.dp.toPx())
                    if (series.points.size == 1) drawCircle(color, 3.dp.toPx(), Offset(x(reading.time), y(reading.value)))
                }
                if (selected != null) {
                    val cursor = x(selected)
                    drawLine(Forest.copy(alpha = .5f), Offset(cursor, 0f), Offset(cursor, size.height), 1.dp.toPx())
                    drawCircle(color, 4.dp.toPx(), Offset(x(reading.time), y(reading.value)))
                }
                if (dragging) {
                    val a = minOf(first, last).coerceIn(0f, size.width)
                    val b = maxOf(first, last).coerceIn(0f, size.width)
                    drawRect(Forest.copy(alpha = .15f), Offset(a, 0f), Size(b - a, size.height))
                }
            }
            Text(displayNumber(scaleLow), style = MaterialTheme.typography.labelSmall, color = InkMuted)
            if (closestNotice != null) Text("Aviso · ${closestNotice.title}", color = Color(0xFF9B462D),
                style = MaterialTheme.typography.labelMedium)
        }
    }
}
