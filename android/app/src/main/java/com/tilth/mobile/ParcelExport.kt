package com.tilth.mobile

import android.content.ClipData
import android.content.Intent
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import android.text.Layout
import android.text.StaticLayout
import android.text.TextPaint
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.core.content.FileProvider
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
    var preview by remember(id) { mutableStateOf<List<ReportLine>?>(null) }
    fun perform(success: String, work: suspend () -> Unit) {
        scope.launch {
            busy = true
            message = ""
            try {
                work()
                message = success
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (problem: Exception) {
                message = if (problem is ApiError && problem.status == 404) "El servidor todavía no ofrece esta descarga."
                    else problem.message ?: "No se pudo preparar el archivo."
            } finally { busy = false }
        }
    }
    val csv = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/csv")) { uri ->
        if (uri != null) perform("CSV guardado.") {
            val period = requestedDays
            withContext(Dispatchers.IO) {
                val temp = java.io.File.createTempFile("tilth-", ".csv", context.cacheDir)
                try {
                    temp.outputStream().use { output ->
                        if (api == null) writeDemoCsv(parcel, generated, period, output)
                        else api.downloadParcelCsv(id, period, output)
                    }
                    context.contentResolver.openOutputStream(uri, "wt")?.use { output ->
                        temp.inputStream().use { it.copyTo(output) }
                    } ?: error("No se pudo abrir el archivo de destino.")
                } finally { temp.delete() }
            }
        }
    }
    val pdf = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/pdf")) { uri ->
        val lines = preview
        if (uri != null && lines != null) perform("Informe guardado.") {
            withContext(Dispatchers.IO) {
                context.contentResolver.openOutputStream(uri, "wt")?.use { writeReport(lines, it) }
                    ?: error("No se pudo abrir el archivo de destino.")
            }
        }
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
    FieldAction(onClick = {
        val period = days
        perform("") { preview = reportLines(api, parcel, generated, period) }
    }, enabled = !offline && !busy) { Text("Abrir informe PDF") }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (message.isNotBlank() && preview == null) Text(message)
    preview?.let { lines ->
        AlertDialog(
            onDismissRequest = { if (!busy) { preview = null; message = "" } },
            title = { Text("Informe de Tilth", color = Forest) },
            text = {
                Column(Modifier.heightIn(max = 420.dp).verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(7.dp)) {
                    for (line in lines) {
                        if (line.cells.isEmpty()) Text(line.text,
                            style = if (line.heading) MaterialTheme.typography.titleMedium else MaterialTheme.typography.bodyMedium,
                            color = if (line.heading) Forest else MaterialTheme.colorScheme.onSurface)
                        else {
                            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                for ((index, cell) in line.cells.withIndex()) Text(cell,
                                    modifier = Modifier.weight(if (index == 0) 2f else 1f),
                                    style = MaterialTheme.typography.labelSmall,
                                    color = if (line.heading) Forest else MaterialTheme.colorScheme.onSurface)
                            }
                            HorizontalDivider(color = FieldLine)
                        }
                    }
                    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
                    if (message.isNotBlank()) Text(message)
                }
            },
            confirmButton = {
                TextButton(enabled = !busy, onClick = { pdf.launch("tilth-informe-$id.pdf") }) { Text("Guardar") }
            },
            dismissButton = {
                Row {
                    TextButton(enabled = !busy, onClick = { preview = null; message = "" }) { Text("Cerrar") }
                    TextButton(enabled = !busy, onClick = {
                        perform("") {
                            val file = withContext(Dispatchers.IO) {
                                val directory = java.io.File(context.cacheDir, "shared-reports")
                                check(directory.isDirectory || directory.mkdirs())
                                val expiry = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
                                directory.listFiles()?.filter { it.lastModified() < expiry }?.forEach { it.delete() }
                                java.io.File.createTempFile("tilth-informe-$id-", ".pdf", directory).apply {
                                    try { outputStream().use { writeReport(lines, it) } }
                                    catch (problem: Exception) { delete(); throw problem }
                                }
                            }
                            val uri = FileProvider.getUriForFile(context, "${context.packageName}.reports", file)
                            val send = Intent(Intent.ACTION_SEND).apply {
                                type = "application/pdf"
                                putExtra(Intent.EXTRA_STREAM, uri)
                                clipData = ClipData.newRawUri("Informe de Tilth", uri)
                                addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                            }
                            context.startActivity(Intent.createChooser(send, "Compartir informe"))
                        }
                    }) { Text("Compartir") }
                }
            },
        )
    }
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

private data class ReportLine(
    val text: String = "", val heading: Boolean = false, val cells: List<String> = emptyList(),
)

private suspend fun reportLines(api: TilthApi?, parcel: JSONObject, generated: String, days: Int): List<ReportLine> {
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
    return buildList {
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
            add(ReportLine(heading = true, cells = listOf("Sensor", "Media", "Mín.", "Máx.", "Lecturas")))
            for (sensor in data.objects("series")) {
                val samples = sensor.objects("points").filter { it.optInt("n") > 0 && it.optDouble("avg").isFinite() }
                val count = samples.sumOf { it.optInt("n").toLong() }
                val unit = sensor.string("unit")
                val label = "${sensor.string("label")} · $unit"
                val cells = if (count == 0L) listOf(label, "–", "–", "–", "0") else {
                    val mean = samples.sumOf { it.optDouble("avg") * it.optInt("n") } / count
                    val min = samples.minOf { it.optDouble("min") }
                    val max = samples.maxOf { it.optDouble("max") }
                    listOf(label, displayNumber(mean), displayNumber(min), displayNumber(max), count.toString())
                }
                add(ReportLine(cells = cells))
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
}

private fun writeReport(lines: List<ReportLine>, output: OutputStream) {
    val document = PdfDocument()
    try {
        var index = 1
        fun startPage() = document.startPage(PdfDocument.PageInfo.Builder(595, 842, index).create()).also {
            val ink = android.graphics.Paint().apply { color = Color.rgb(45, 80, 60) }
            it.canvas.drawRect(44f, 35f, 551f, 40f, ink)
        }
        var page = startPage()
        var y = 54f
        for (line in lines) {
            val paint = TextPaint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply {
                color = Color.rgb(29, 56, 47)
                textSize = if (line.cells.isNotEmpty()) 11f else if (line.heading) 21f else 13f
                typeface = if (line.heading) Typeface.DEFAULT_BOLD else Typeface.DEFAULT
            }
            val widths = if (line.cells.isEmpty()) listOf(507) else listOf(187, 80, 80, 80, 80)
            val layout = line.cells.ifEmpty { listOf(line.text) }.mapIndexed { position, value ->
                StaticLayout.Builder.obtain(value, 0, value.length, paint, widths[position] - 5)
                    .setAlignment(Layout.Alignment.ALIGN_NORMAL).build()
            }
            val height = layout.maxOf { it.height }
            if (y + height > 798) {
                document.finishPage(page)
                index++
                page = startPage()
                y = 54f
            }
            val canvas = page.canvas
            var x = 44f
            for ((position, cell) in layout.withIndex()) {
                canvas.save()
                canvas.translate(x, y)
                cell.draw(canvas)
                canvas.restore()
                x += widths[position]
            }
            y += height + if (line.heading) 9 else 7
        }
        document.finishPage(page)
        document.writeTo(output)
    } finally {
        document.close()
    }
}
