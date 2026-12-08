package com.tilth.mobile

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.Base64
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject
import java.time.Instant
import java.util.UUID

internal class VisitBook(initial: List<JSONObject> = emptyList(), private val persist: (List<JSONObject>) -> Unit = {}) {
    var items by mutableStateOf(initial)
        private set
    var error by mutableStateOf("")
        private set
    var version by mutableIntStateOf(0)
        private set

    fun keep(alert: JSONObject, parcel: JSONObject): String? {
        val alertId = alert.optInt("id")
        val existing = items.firstOrNull { it.optInt("alert_id") == alertId }
        if (existing != null) return existing.string("id")
        if (items.size >= 20) {
            error = "Quita una visita guardada para añadir otra."
            return null
        }
        val key = UUID.randomUUID().toString()
        val sensor = parcel.objects("sensors").firstOrNull { it.string("id") == alert.string("sensor_id") }
        val row = JSONObject().put("id", key).put("alert_id", alertId).put("title", alert.string("title"))
            .put("message", alert.string("message")).put("parcel", parcel.string("name")).put("parcel_id", parcel.optInt("id"))
            .put("sensor_id", alert.string("sensor_id")).put("polygon", parcel.optJSONArray("polygon"))
            .put("lat", parcel.number("lat")).put("lon", parcel.number("lon"))
            .put("sensor_lat", sensor?.number("lat")).put("sensor_lon", sensor?.number("lon"))
        return key.takeIf { update(items + row) }
    }

    fun amend(key: String, edit: (JSONObject) -> Unit): Boolean {
        val row = items.firstOrNull { it.string("id") == key } ?: return false
        val copy = JSONObject(row.toString()).also(edit)
        return update(items.map { if (it === row) copy else it })
    }

    fun saveDraft(key: String, note: String): Boolean =
        amend(key) { it.put("note", note).put("draft_saved_at", Instant.now().toString()) }

    fun finish(key: String, note: String, photo: String?, demo: Boolean) {
        if (amend(key) { it.put("note", note).put("photo", photo).put("reviewed_at", Instant.now().toString()).put("synced", demo) })
            version++
    }

    fun remove(key: String) {
        update(items.filterNot { it.string("id") == key })
    }

    private fun update(next: List<JSONObject>): Boolean = try {
        persist(next)
        items = next
        error = ""
        true
    } catch (_: Exception) {
        error = "No se pudo guardar la revisión en el móvil."
        false
    }

    suspend fun sync(api: TilthApi, visible: Set<Int>) {
        for (row in items.filter {
            it.optInt("parcel_id") in visible && it.string("reviewed_at").isNotBlank() && !it.optBoolean("synced")
        }) {
            try {
                val key = row.string("id")
                val alert = row.optInt("alert_id")
                api.request("/alerts/$alert/reviews/$key", "PUT",
                    JSONObject().put("note", row.string("note")).put("reviewed_at", row.string("reviewed_at"))
                        .put("photo", row.string("photo").ifBlank { null }))
                amend(key) { it.put("synced", true).remove("sync_error") }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (problem: ApiError) {
                val key = row.string("id")
                if (problem.status in listOf(403, 404, 409, 422)) {
                    if (!row.optBoolean("sync_error")) amend(key) { it.put("sync_error", true) }
                } else return
            } catch (_: Exception) {
                return
            }
        }
    }
}

@Composable
internal fun VisitList(book: VisitBook, offline: Boolean, visible: Set<Int>, open: (String) -> Unit) {
    PanelHeading("Revisiones de campo")
    if (offline) Text("Puedes consultar y completar las visitas guardadas sin cobertura.", color = InkMuted)
    if (book.error.isNotBlank()) ErrorText(book.error)
    val items = book.items.filter { it.optInt("parcel_id") in visible }
    if (items.isEmpty()) Text("Abre un aviso y pulsa «Revisar en campo» para preparar una visita.", color = InkMuted)
    for (row in items.asReversed()) {
        Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(15.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                Text(row.string("parcel"), style = MaterialTheme.typography.titleLarge)
                Text(row.string("title"))
                Text(visitStatus(row), color = InkMuted)
                FieldAction(onClick = { open(row.string("id")) }) { Text("Abrir revisión") }
            }
        }
    }
}

private fun visitStatus(row: JSONObject): String = when {
    row.optBoolean("synced") -> "Revisión guardada"
    row.optBoolean("sync_error") -> "El servidor todavía no ha aceptado la revisión"
    row.string("reviewed_at").isNotBlank() -> "Pendiente de enviar"
    row.string("draft_saved_at").isNotBlank() || row.string("note").isNotBlank() -> "Borrador guardado"
    else -> "Guardada para la visita"
}

@Composable
internal fun VisitDetail(api: TilthApi?, offline: Boolean, book: VisitBook, key: String, visible: Set<Int>, close: () -> Unit) {
    val row = book.items.firstOrNull { it.string("id") == key } ?: return
    if (row.optInt("parcel_id") !in visible) {
        Text("Esta parcela ya no está disponible.", color = InkMuted)
        return
    }
    val alert = row.optInt("alert_id")
    val reviewed = row.string("reviewed_at").isNotBlank()
    var note by rememberSaveable(key) { mutableStateOf(row.string("note")) }
    val photo = row.string("photo").ifBlank { null }
    val context = LocalContext.current
    val focus = LocalFocusManager.current
    var permissionDenied by rememberSaveable(key) { mutableStateOf(false) }
    var photoBusy by remember(key) { mutableStateOf(false) }
    var actionMessage by rememberSaveable(key) { mutableStateOf("") }
    var actionError by rememberSaveable(key) { mutableStateOf("") }
    var confirmRemove by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var history by remember(key) { mutableStateOf(emptyList<JSONObject>()) }
    var remotePhoto by remember(key) { mutableStateOf<Bitmap?>(null) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(api, offline, key, row.optBoolean("synced")) {
        if (api == null || offline) return@LaunchedEffect
        try {
            history = (api.request("/alerts/$alert/reviews") as JSONArray).objects()
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            message = "El historial compartido no está disponible en este momento."
        }
        if (row.optDouble("sensor_lat").isFinite() || row.string("sensor_id").isBlank() || reviewed) return@LaunchedEffect
        try {
            val map = api.request("/map") as JSONObject
            val parcel = map.objects("parcels").firstOrNull { it.optInt("id") == row.optInt("parcel_id") }
            val sensor = parcel?.objects("sensors")?.firstOrNull { it.string("id") == row.string("sensor_id") }
            if (parcel != null) book.amend(key) {
                it.put("polygon", parcel.optJSONArray("polygon") ?: it.optJSONArray("polygon"))
                    .put("sensor_lat", sensor?.number("lat")).put("sensor_lon", sensor?.number("lon"))
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) { }
    }
    fun attachPhoto(read: () -> Bitmap?) {
        photoBusy = true
        actionMessage = ""
        actionError = ""
        scope.launch {
            try {
                val encoded = withContext(Dispatchers.IO) { read()?.let(::encodeReviewPhoto) }
                if (encoded == null) actionError = "No se pudo preparar la foto. Prueba con otra."
                else if (book.amend(key) { it.put("photo", encoded) }) actionMessage = "Foto añadida a la revisión."
                else actionError = book.error
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                actionError = "No se pudo leer la foto."
            } finally {
                photoBusy = false
            }
        }
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) { image ->
        if (image != null) attachPhoto { image }
    }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri ->
        if (uri != null) attachPhoto {
            val resolver = context.contentResolver
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
            var sample = 1
            while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 1280) sample *= 2
            resolver.openInputStream(uri)?.use {
                BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
            }
        }
    }
    fun openCamera() {
        permissionDenied = false
        try {
            camera.launch(null)
        } catch (_: SecurityException) {
            permissionDenied = true
            actionError = "Permite el acceso a la cámara en los ajustes de Tilth."
        } catch (_: android.content.ActivityNotFoundException) {
            actionError = "El móvil no tiene una cámara disponible. Puedes elegir una foto."
        }
    }
    val cameraPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        if (allowed) openCamera()
        else {
            permissionDenied = true
            actionError = "Para hacer una foto, permite que Tilth use la cámara."
        }
    }
    PanelHeading("Revisión en campo")
    Text(row.string("parcel"), style = MaterialTheme.typography.titleLarge)
    Text(row.string("title"))
    if (row.string("message").isNotBlank()) Text(row.string("message"), color = InkMuted)
    Text(visitStatus(row), color = InkMuted)
    VisitSketch(row)
    val preview = remember(photo) { photo?.let { runCatching { bitmap(Base64.decode(it, Base64.NO_WRAP)) }.getOrNull() } }
    if (!reviewed) {
        OutlinedTextField(note, {
            note = it.take(500)
            if (actionMessage.startsWith("Borrador")) actionMessage = ""
        }, modifier = Modifier.fillMaxWidth(), label = { Text("Qué has encontrado") }, minLines = 2)
        if (preview != null) Image(preview.asImageBitmap(), "Foto de la revisión",
            Modifier.fillMaxWidth().height(170.dp).clip(FieldShape), contentScale = ContentScale.Fit)
        FieldAction(onClick = {
            focus.clearFocus()
            actionMessage = ""
            actionError = ""
            if (context.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) openCamera()
            else cameraPermission.launch(Manifest.permission.CAMERA)
        }, enabled = !photoBusy) { Text(if (photo == null) "Hacer foto" else "Cambiar foto") }
        TextButton(onClick = {
            actionMessage = ""
            actionError = ""
            gallery.launch(androidx.activity.result.PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly))
        }, enabled = !photoBusy) { Text("Elegir foto de la galería") }
        if (permissionDenied) TextButton(onClick = {
            context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.fromParts("package", context.packageName, null)))
        }) { Text("Abrir ajustes de Tilth") }
        if (photo != null) TextButton(onClick = {
            if (book.amend(key) { it.remove("photo") }) {
                actionMessage = "Foto quitada."
                actionError = ""
            } else actionError = book.error
        }, enabled = !photoBusy) { Text("Quitar foto") }
        if (photoBusy) LinearProgressIndicator(Modifier.fillMaxWidth())
        FieldAction(onClick = {
            focus.clearFocus()
            actionError = ""
            actionMessage = ""
            if (book.saveDraft(key, note.trim())) actionMessage = "Borrador guardado en este móvil. Puedes retomarlo desde Revisiones de campo."
            else actionError = book.error
        }, enabled = !photoBusy) { Text("Guardar borrador") }
        if (actionMessage.isNotBlank()) Text(actionMessage, color = Forest,
            modifier = Modifier.fillMaxWidth().semantics { liveRegion = LiveRegionMode.Polite }
                .background(LeafTint, FieldShape).padding(12.dp))
        ErrorText(actionError)
        BigButton("Marcar como revisado", !photoBusy) { book.finish(key, note.trim(), photo, demo = api == null) }
    } else {
        if (row.string("note").isNotBlank()) Text(row.string("note"))
        if (preview != null) Image(preview.asImageBitmap(), "Foto de la revisión",
            Modifier.fillMaxWidth().height(170.dp).clip(FieldShape), contentScale = ContentScale.Fit)
    }
    if (history.isNotEmpty()) {
        Text("Revisiones compartidas", style = MaterialTheme.typography.titleLarge)
        for (remote in history) {
            if (remote.string("id") == key) continue
            HorizontalDivider()
            Text("${remote.string("author")} · ${localTime(remote.string("reviewed_at"))}", color = InkMuted)
            Text(remote.string("note").ifBlank { "Revisión registrada" })
            if (api != null && !offline && remote.optBoolean("has_photo")) TextButton(onClick = {
                scope.launch {
                    try {
                        remotePhoto = bitmap(api.reviewPhoto(alert, remote.string("id")))
                        if (remotePhoto == null) message = "No se pudo abrir la foto."
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (_: Exception) { message = "No se pudo abrir la foto." }
                }
            }) { Text("Ver foto") }
        }
    }
    remotePhoto?.let { image ->
        AlertDialog(onDismissRequest = { remotePhoto = null }, title = { Text("Foto de la revisión") },
            text = { Image(image.asImageBitmap(), "Foto compartida", Modifier.fillMaxWidth().heightIn(max = 280.dp)) },
            confirmButton = { TextButton(onClick = { remotePhoto = null }) { Text("Cerrar") } })
    }
    TextButton(onClick = { confirmRemove = true }) { Text("Quitar de mis visitas") }
    if (confirmRemove) AlertDialog(onDismissRequest = { confirmRemove = false },
        title = { Text("¿Quitar esta visita del móvil?") },
        text = { if (reviewed && !row.optBoolean("synced")) Text("La revisión pendiente se perderá.") },
        confirmButton = { TextButton(onClick = { book.remove(key); close() }) { Text("Quitar") } },
        dismissButton = { TextButton(onClick = { confirmRemove = false }) { Text("Volver") } })
    if (book.error.isNotBlank() && book.error != actionError) ErrorText(book.error)
    if (message.isNotBlank()) Text(message, color = InkMuted)
}

private fun encodeReviewPhoto(bitmap: Bitmap): String? {
    val scale = (640f / maxOf(bitmap.width, bitmap.height)).coerceAtMost(1f)
    val preview = if (scale < 1f) Bitmap.createScaledBitmap(bitmap,
        (bitmap.width * scale).toInt().coerceAtLeast(1), (bitmap.height * scale).toInt().coerceAtLeast(1), true)
        else bitmap
    return java.io.ByteArrayOutputStream().use { bytes ->
        for (quality in listOf(68, 52, 36)) {
            bytes.reset()
            if (preview.compress(Bitmap.CompressFormat.JPEG, quality, bytes) && bytes.size() in 1..120_000)
                return@use Base64.encodeToString(bytes.toByteArray(), Base64.NO_WRAP)
        }
        null
    }
}

private fun bitmap(bytes: ByteArray): Bitmap? {
    val size = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, size)
    if (size.outWidth !in 1..2048 || size.outHeight !in 1..2048) return null
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
}

@Composable
private fun VisitSketch(row: JSONObject) {
    fun coordinate(lat: Double, lon: Double): Pair<Double, Double>? =
        if (lat in -90.0..90.0 && lon in -180.0..180.0) lat to lon else null
    val polygon = row.optJSONArray("polygon")
    val border = (0 until (polygon?.length() ?: 0)).mapNotNull { index ->
        polygon?.optJSONArray(index)?.let { coordinate(it.optDouble(0), it.optDouble(1)) }
    }
    val sensor = coordinate(row.optDouble("sensor_lat"), row.optDouble("sensor_lon"))
    val center = coordinate(row.optDouble("lat"), row.optDouble("lon"))
    val point = sensor ?: center
    val points = border + listOfNotNull(point)
    if (point != null) Text("${if (sensor != null) "Ubicación del sensor" else "Centro de la parcela"} · ${point.first}, ${point.second}",
        color = InkMuted, style = MaterialTheme.typography.bodyMedium)
    if (points.isEmpty()) return
    Surface(color = LeafTint, shape = FieldShape) {
        val forestColor = Forest
        Canvas(Modifier.fillMaxWidth().height(145.dp).padding(14.dp)) {
            val lowLat = points.minOf { it.first }
            val lowLon = points.minOf { it.second }
            val width = (points.maxOf { it.second } - lowLon).coerceAtLeast(.00001)
            val height = (points.maxOf { it.first } - lowLat).coerceAtLeast(.00001)
            val scale = minOf(size.width / width, size.height / height)
            fun project(item: Pair<Double, Double>) = Offset(
                (size.width / 2 + (item.second - lowLon - width / 2) * scale).toFloat(),
                (size.height / 2 - (item.first - lowLat - height / 2) * scale).toFloat(),
            )
            if (border.size >= 3) {
                val path = Path()
                for ((index, item) in border.withIndex()) {
                    val at = project(item)
                    if (index == 0) path.moveTo(at.x, at.y) else path.lineTo(at.x, at.y)
                }
                path.close()
                drawPath(path, forestColor.copy(alpha = .14f))
                drawPath(path, forestColor, style = Stroke(width = 2.dp.toPx()))
            }
            if (point != null) drawCircle(FieldClay, 6.dp.toPx(), if (points.size == 1) this.center else project(point))
        }
    }
}
