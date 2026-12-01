package com.tilth.mobile

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.util.LruCache
import android.util.Base64
import androidx.compose.foundation.Image
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.URI
import javax.net.ssl.HttpsURLConnection

private const val MaxDownloadBytes = 6 * 1024 * 1024
private const val MaxImageDimension = 1600

private val photos = object : LruCache<String, Bitmap>(12 * 1024 * 1024) {
    override fun sizeOf(key: String, value: Bitmap): Int = value.allocationByteCount
}

@Composable
internal fun ParcelPhoto(api: TilthApi?, parcel: JSONObject, modifier: Modifier, version: String = "") {
    val url = parcel.string("photo_url")
    val drawable = if (parcel.string("demo_photo") == "mountains") R.drawable.tilth_mountains else R.drawable.tilth_field
    val revision = parcel.string("photo_revision")
    val id = parcel.optInt("id")
    val photo by produceState<Bitmap?>(null, url, revision, id, api == null, version) {
        if (api != null && id > 0) {
            value = null
            try {
                val bytes = if (revision.isNotEmpty()) {
                    val payload = api.request("/parcels/$id/photo") as JSONObject
                    Base64.decode(payload.string("jpeg"), Base64.DEFAULT)
                } else {
                    val response = api.image(id)
                    if (response.firstOrNull() == '{'.code.toByte()) {
                        Base64.decode(JSONObject(response.toString(Charsets.UTF_8)).string("jpeg"), Base64.DEFAULT)
                    } else response
                }
                value = withContext(Dispatchers.IO) { decodePhoto(bytes) }
                if (value != null) return@produceState
            } catch (cancelled: kotlinx.coroutines.CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                // La imagen de referencia sigue disponible.
            }
        }
        value = photos.get(url)
        if (value == null && url.isNotBlank()) {
            value = withContext(Dispatchers.IO) { runCatching { loadPhoto(url) }.getOrNull() }
            value?.let { photos.put(url, it) }
        }
    }
    val bitmap = photo
    if (bitmap != null) {
        Image(bitmap.asImageBitmap(), null, modifier = modifier, contentScale = ContentScale.Crop)
    } else {
        Image(painterResource(drawable), null, modifier = modifier, contentScale = ContentScale.Crop)
    }
}

private fun loadPhoto(url: String): Bitmap? {
    val uri = URI(url)
    if (uri.scheme != "https" || uri.host == null || uri.rawUserInfo != null) return null
    val connection = uri.toURL().openConnection() as HttpsURLConnection
    val bytes = try {
        connection.instanceFollowRedirects = false
        connection.connectTimeout = 3500
        connection.readTimeout = 5000
        connection.setRequestProperty("Accept", "image/*")
        if (connection.responseCode != 200 || connection.contentLengthLong > MaxDownloadBytes) return null
        connection.inputStream.use { input ->
            val data = ByteArrayOutputStream()
            val buffer = ByteArray(8192)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                if (data.size() + count > MaxDownloadBytes) return null
                data.write(buffer, 0, count)
            }
            data.toByteArray()
        }
    } finally {
        connection.disconnect()
    }
    return decodePhoto(bytes)
}

private fun decodePhoto(bytes: ByteArray): Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
    val dimension = maxOf(bounds.outWidth, bounds.outHeight)
    if (dimension <= 0) return null
    var sample = 1
    while (dimension / sample > MaxImageDimension) sample *= 2
    return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, BitmapFactory.Options().apply { inSampleSize = sample })
}
