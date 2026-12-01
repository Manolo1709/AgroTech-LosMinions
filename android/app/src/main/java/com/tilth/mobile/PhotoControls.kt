
package com.tilth.mobile

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream

@Composable
internal fun PhotoControls(api: TilthApi, parcelId: Int, enabled: Boolean, shared: Boolean, onSaved: () -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var loading by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var saved by remember { mutableStateOf(false) }
    fun upload(read: () -> Bitmap?) {
        loading = true
        error = ""
        saved = false
        scope.launch {
            val image = withContext(Dispatchers.IO) {
                runCatching {
                    val bitmap = read() ?: return@runCatching null
                    val factor = (1200f / maxOf(bitmap.width, bitmap.height)).coerceAtMost(1f)
                    val resized = if (factor < 1) Bitmap.createScaledBitmap(bitmap,
                        (bitmap.width * factor).toInt().coerceAtLeast(1),
                        (bitmap.height * factor).toInt().coerceAtLeast(1), true) else bitmap
                    ByteArrayOutputStream().use { data ->
                        resized.compress(Bitmap.CompressFormat.JPEG, 78, data)
                        data.toByteArray().takeIf { it.size <= 1_100_000 }
                    }
                }.getOrNull()
            }
            try {
                if (image == null) error = "No se pudo preparar la foto."
                else {
                    api.uploadPhoto(parcelId, image, shared)
                    saved = true
                    onSaved()
                }
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (exception: Exception) {
                error = exception.message ?: "No se pudo guardar la foto."
            } finally {
                loading = false
            }
        }
    }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) upload {
            val resolver = context.contentResolver
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            resolver.openInputStream(uri)?.use { BitmapFactory.decodeStream(it, null, bounds) }
            var sample = 1
            while (maxOf(bounds.outWidth, bounds.outHeight) / sample > 1600) sample *= 2
            resolver.openInputStream(uri)?.use {
                BitmapFactory.decodeStream(it, null, BitmapFactory.Options().apply { inSampleSize = sample })
            }
        }
    }
    val camera = rememberLauncherForActivityResult(ActivityResultContracts.TakePicturePreview()) {
        if (it != null) upload { it }
    }
    fun takePhoto() { if (runCatching { camera.launch(null) }.isFailure) error = "La cámara no está disponible." }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) takePhoto() else error = "Permite el acceso a la cámara o elige una foto de la galería."
    }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        OutlinedButton(onClick = { gallery.launch("image/*") }, enabled = enabled && !loading) { Text("Elegir foto") }
        OutlinedButton(onClick = {
            if (context.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) takePhoto()
            else permission.launch(Manifest.permission.CAMERA)
        }, enabled = enabled && !loading) { Text("Hacer foto") }
        if (loading) Text("Preparando foto…")
        if (saved) Text("Foto guardada")
        ErrorText(error)
    }
}
