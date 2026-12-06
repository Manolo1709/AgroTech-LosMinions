package com.tilth.mobile

import android.graphics.Color
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.OutputStream
import java.time.temporal.ChronoUnit

@Composable
internal fun ParcelExport(api: TilthApi?, parcel: JSONObject, generated: String, offline: Boolean) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val id = parcel.optInt("id")
    var days by rememberSaveable { mutableIntStateOf(7) }
    var requestedDays by rememberSaveable { mutableIntStateOf(7) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    fun save(uri: android.net.Uri, pdf: Boolean) {
        scope.launch {
            busy = true
            message = ""
            val period = requestedDays
            try {
                withContext(Dispatchers.IO) {
                    val temp = java.io.File.createTempFile("tilth-", if (pdf) ".pdf" else ".csv", context.cacheDir)
                    try {
                        temp.outputStream().use { output ->
                            if (pdf) writeReport(api, parcel, generated, period, output)
                            else if (api != null) api.downloadParcelCsv(id, period, output)
                            else writeDemoCsv(parcel, generated, period, output)
                        }
                        context.contentResolver.openOutputStream(uri, "wt")?.use { output ->
                            temp.inputStream().use { it.copyTo(output) }
                        } ?: error("No se pudo abrir el archivo de destino.")
                    } finally {
                        temp.delete()
                    }
                }
                message = if (pdf) "Informe guardado." else "CSV guardado."
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (problem: Exception) {
                message = if (problem is ApiError && problem.status == 404) "El servidor todavía no ofrece esta descarga."
                    else problem.message ?: "No se pudo guardar el archivo."
            } finally { busy = false }
        }
    }
    val csv = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        if (uri != null) save(uri, false)
    }
    val pdf = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        if (uri != null) save(uri, true)
    }
    PanelHeading("Descargar datos e informe")
    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
    HistoryChoice(if (days == 1) "Últimas 24 h" else "Últimos $days días",
        listOf(1 to "Últimas 24 h", 7 to "Últimos 7 días", 31 to "Últimos 31 días")) { days = it }
    Text("Guarda las lecturas en CSV o un informe en PDF.", color = InkMuted)
    if (api == null) Text("La demo exporta las lecturas de ejemplo disponibles.", color = InkMuted)
    FieldAction(onClick = { requestedDays = days; csv.launch("tilth-parcela-$id.csv") }, enabled = !offline && !busy) {
        Text("Descargar CSV")
    }
    FieldAction(onClick = { requestedDays = days; pdf.launch("tilth-informe-$id.pdf") }, enabled = !offline && !busy) {
        Text("Guardar informe PDF")
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (message.isNotBlank()) Text(message)
}

private fun writeDemoCsv(parcel: JSONObject, generated: String, days: Int, output: OutputStream) {
    val cutoff = fieldClock(null, generated).minus(days.toLong(), ChronoUnit.DAYS)
    val writer = output.bufferedWriter(Charsets.UTF_8)
    writer.write("\uFEFFfecha_utc;sensor;tipo;unidad;valor\r\n")
    fun cell(value: String) = "\"" + value.replace("\"", "\"\"") + "\""
    for (sensor in parcel.objects("sensors")) {
        val last = sensor.optJSONObject("last") ?: continue
        val time = fieldInstant(last.string("timestamp")) ?: continue
        if (time < cutoff) continue
        val value = last.optDouble("value").takeIf(Double::isFinite) ?: continue
        writer.write(listOf(time.toString(), sensor.string("id"), sensor.string("type"), sensor.string("unit"),
            value.toString().replace('.', ',')).joinToString(";", transform = ::cell) + "\r\n")
    }
    writer.flush()
}

private data class ReportLine(val text: String, val heading: Boolean = false)

private suspend fun writeReport(api: TilthApi?, parcel: JSONObject, generated: String, days: Int, output: OutputStream) {
    val end = fieldClock(api, generated)
    val start = end.minus(days.toLong(), ChronoUnit.DAYS)
    val id = parcel.optInt("id")
    val (data, irrigation, diary) = coroutineScope {
        suspend fun optional(path: String): Any? = try {
            api?.request(path)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            null
        }
        val history = async { optional("/parcels/$id/log?limit=100") as? JSONArray }
        val advice = async { optional("/parcels/$id/irrigation") as? JSONObject }
        val series = api?.request("/parcels/$id/series?from=$start&to=$end&points=260&weather=false") as? JSONObject
        Triple(series, advice.await(), history.await())
    }
    val lines = buildList {
        add(ReportLine("Tilth · Informe de parcela", true))
        add(ReportLine(parcel.string("name"), true))
        add(ReportLine(listOfNotNull(parcel.string("location").takeIf(String::isNotBlank),
            cropName(parcel.string("crop")).takeIf(String::isNotBlank), parcelArea(parcel)).joinToString(" · ")))
        add(ReportLine("${localTime(start.toString())} a ${localTime(end.toString())}"))
        if (api == null) add(ReportLine("Datos de demostración"))
        if (irrigation != null && irrigation.string("titulo").isNotBlank()) {
            add(ReportLine("Riego recomendado al generar el informe", true))
            add(ReportLine(irrigation.string("titulo")))
            add(ReportLine(irrigation.string("detalle")))
        }
        add(ReportLine("Sensores", true))
        if (data != null) {
            for (sensor in data.objects("series")) {
                val samples = sensor.objects("points").filter { it.optInt("n") > 0 && it.optDouble("avg").isFinite() }
                val count = samples.sumOf { it.optInt("n").toLong() }
                val unit = sensor.string("unit")
                val detail = if (count == 0L) "Sin lecturas"
                else {
                    val mean = samples.sumOf { it.optDouble("avg") * it.optInt("n") } / count
                    val min = samples.minOf { it.optDouble("min") }
                    val max = samples.maxOf { it.optDouble("max") }
                    "${displayNumber(mean)} $unit de media · ${displayNumber(min)} a ${displayNumber(max)} $unit · $count lecturas"
                }
                add(ReportLine("${sensor.string("label")} (${sensor.string("sensor_id")}) · $detail"))
            }
        } else for (sensor in parcel.objects("sensors")) {
            val last = sensor.optJSONObject("last")
            add(ReportLine("${sensorLabel(sensor.string("type"))} · ${last?.string("value")?.takeIf(String::isNotBlank) ?: "Sin lecturas"} ${sensor.string("unit")}"))
        }
        if (data != null) {
            add(ReportLine("Avisos del periodo", true))
            val notices = data.objects("alerts")
            if (notices.isEmpty()) add(ReportLine("Sin avisos en el periodo."))
            for (alert in notices) add(ReportLine("${localTime(alert.string("t"))} · ${alert.string("title")} · ${alert.string("message")}"))
        }
        val entries = if (api == null) parcel.objects("demo_journal") else diary?.objects()
        if (entries != null) {
            add(ReportLine("Diario de la parcela", true))
            val recent = entries.filter { row -> row.string("kind") != "alerta" &&
                fieldInstant(row.string("t"))?.let { it in start..end } == true }.take(10)
            if (recent.isEmpty()) add(ReportLine("Sin apuntes en el periodo."))
            for (entry in recent) add(ReportLine(listOf(localTime(entry.string("t")), entry.string("title"),
                entry.string("text")).filter(String::isNotBlank).joinToString(" · ")))
        }
    }
    val document = PdfDocument()
    try {
        var index = 1
        var page = document.startPage(PdfDocument.PageInfo.Builder(595, 842, index).create())
        var y = 44f
        for (line in lines) {
            val paint = TextPaint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
                color = Color.rgb(29, 56, 47)
                textSize = if (line.heading) 21f else 13f
                typeface = if (line.heading) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
            }
            val layout = StaticLayout.Builder.obtain(line.text, 0, line.text.length, paint, 507)
                .setAlignment(Layout.Alignment.ALIGN_NORMAL).build()
            if (y + layout.height > 798) {
                document.finishPage(page)
                page = document.startPage(PdfDocument.PageInfo.Builder(595, 842, ++index).create())
                y = 44f
            }
            val canvas = page.canvas
            canvas.save()
            canvas.translate(44f, y)
            layout.draw(canvas)
            canvas.restore()
            y += layout.height + if (line.heading) 9 else 7
        }
        document.finishPage(page)
        document.writeTo(output)
    } finally {
        document.close()
    }
}
