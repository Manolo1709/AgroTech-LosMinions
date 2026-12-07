package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.time.YearMonth
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

internal data class WateringLog(
    val rows: List<JSONObject> = emptyList(),
    val loading: Boolean = false,
    val error: Boolean = false,
    val partial: Boolean = false,
    val supportsArea: Boolean = false,
)

internal fun fieldInstant(value: String): Instant? = runCatching { Instant.parse(value) }.getOrNull()
internal fun fieldClock(api: TilthApi?, generated: String): Instant =
    if (api == null) fieldInstant(generated) ?: Instant.now() else Instant.now()

@Composable
internal fun rememberWateringLog(api: TilthApi?, parcel: JSONObject, offline: Boolean,
    from: Instant, to: Instant, retry: Int = 0): WateringLog {
    val id = parcel.optInt("id")
    fun records(items: List<JSONObject>) = items.filter {
        it.string("kind") == "riego" && fieldInstant(it.string("t"))?.let { t -> t >= from && t < to } == true
    }.sortedBy { it.string("t") }
    if (api == null) return WateringLog(records(parcel.objects("demo_journal")), supportsArea = true)
    var status by remember(api, id, from, to, retry) { mutableStateOf(WateringLog(loading = !offline)) }
    LaunchedEffect(api, id, offline, from, to, retry) {
        if (offline) return@LaunchedEffect
        status = WateringLog(loading = true)
        try {
            val rows = try {
                (api.request("/parcels/$id/watering-log?from=$from&to=$to") as JSONArray).objects()
            } catch (missing: ApiError) {
                if (missing.status != 404) throw missing
                val recent = (api.request("/parcels/$id/log?limit=500") as JSONArray).objects()
                status = WateringLog(records(recent), partial = recent.size >= 500 &&
                    (recent.lastOrNull()?.let { fieldInstant(it.string("t")) }?.let { it >= from } ?: true))
                return@LaunchedEffect
            }
            status = WateringLog(records(rows), supportsArea = true)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            status = WateringLog(error = true)
        }
    }
    return status
}

@Composable
internal fun ParcelWaterSummary(api: TilthApi?, parcel: JSONObject, offline: Boolean, generated: String) {
    val zone = ZoneId.systemDefault()
    val current = YearMonth.from(fieldClock(api, generated).atZone(zone))
    var monthOffset by rememberSaveable { mutableIntStateOf(0) }
    var retry by remember { mutableIntStateOf(0) }
    val month = current.plusMonths(monthOffset.toLong())
    val from = month.atDay(1).atStartOfDay(zone).toInstant()
    val to = month.plusMonths(1).atDay(1).atStartOfDay(zone).toInstant()
    val log = rememberWateringLog(api, parcel, offline, from, to, retry)
    PanelHeading("Agua aplicada")
    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween) {
        FieldAction(onClick = { monthOffset-- }) { Text("‹  Anterior") }
        FieldAction(onClick = { monthOffset++ }, enabled = monthOffset < 0) { Text("Siguiente  ›") }
    }
    Text(month.format(DateTimeFormatter.ofPattern("LLLL yyyy", Locale.forLanguageTag("es-ES"))),
        style = MaterialTheme.typography.titleMedium, color = Forest)
    when {
        offline -> Text("Conéctate para consultar el agua aplicada.", color = InkMuted)
        log.loading -> LinearProgressIndicator(Modifier.fillMaxWidth())
        log.error -> {
            ErrorText("No se pudieron cargar los riegos.")
            TextButton(onClick = { retry++ }) { Text("Reintentar") }
        }
        else -> {
            val parcelArea = parcel.optDouble("area_ha").takeIf { it.isFinite() && it > 0 }
            val volumes = log.rows.map { row ->
                val mm = row.optDouble("mm").takeIf(Double::isFinite)
                val recorded = row.optDouble("watered_area_ha").takeIf { it.isFinite() && it > 0 }
                val area = recorded ?: parcelArea
                val volume = when {
                    mm == 0.0 -> 0.0
                    mm != null && area != null -> (mm * area * 10).takeIf(Double::isFinite)
                    else -> null
                }
                Triple(row, volume, recorded == null && volume != null && mm != 0.0)
            }
            val total = volumes.mapNotNull { it.second }.sum()
            val missing = volumes.count { it.second == null }
            Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(17.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    val volume = if (volumes.isNotEmpty() && missing == volumes.size) "Sin volumen estimado"
                        else "${displayNumber(total, 2)} m³"
                    Text(volume, style = MaterialTheme.typography.headlineMedium, color = Forest)
                    Text("Volumen estimado · ${volumes.size} riegos registrados", color = Forest)
                    if (missing > 0) Text("$missing sin cantidad o superficie", color = Forest)
                }
            }
            if (log.partial) Text("El servidor solo devolvió parte del historial para este mes.", color = InkMuted)
            if (volumes.any { it.third }) Text("Para los riegos sin superficie registrada se usa la superficie actual de la parcela.", color = InkMuted)
            for ((row, volume) in volumes.asReversed()) {
                HorizontalDivider(color = FieldLine)
                Text(localTime(row.string("t")), style = MaterialTheme.typography.titleMedium)
                Text(listOfNotNull(row.optDouble("mm").takeIf(Double::isFinite)?.let { "${displayNumber(it, 2)} mm" },
                    volume?.let { "${displayNumber(it, 2)} m³" }).joinToString(" · ").ifBlank { "Sin medición" })
            }
        }
    }
}
