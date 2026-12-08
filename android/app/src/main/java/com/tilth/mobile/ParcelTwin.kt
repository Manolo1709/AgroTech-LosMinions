package com.tilth.mobile

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.util.Base64
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.layout.*
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.abs

private const val TwinHost = "appassets.androidplatform.net"
private const val TwinPage = "https://$TwinHost/gemelo/index.html"
private val TwinHeaders = mapOf("Cache-Control" to "no-store", "X-Content-Type-Options" to "nosniff")

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun ParcelTwin(api: TilthApi?, parcel: JSONObject, isAdmin: Boolean, offline: Boolean, dark: Boolean,
    back: () -> Unit, openMap: () -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val id = parcel.optInt("id")
    val snapshot = rememberUpdatedState(parcel)
    var failed by remember(id) { mutableStateOf(false) }
    val canPlace = api != null && isAdmin && !offline
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 7.dp),
            horizontalArrangement = Arrangement.SpaceBetween) {
            FieldAction(onClick = back) { Text("‹  Atrás") }
            FieldAction(onClick = openMap) { Text("Mapa 2D") }
        }
        if (api == null) Text("Gemelo 3D · Maqueta de demostración", Modifier.padding(horizontal = 15.dp, vertical = 4.dp),
            style = MaterialTheme.typography.labelLarge, color = Forest)
        if (offline || failed) {
            Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                PanelHeading("Gemelo de la parcela")
                Text(if (offline) "Conéctate para cargar el relieve y la foto aérea."
                    else "Se cerró el visor 3D. Puedes volver a intentarlo.")
                FieldAction(onClick = openMap) { Text("Ver en el mapa 2D") }
                if (!offline) FieldAction(onClick = { failed = false }) { Text("Reintentar") }
            }
        } else {
            val url = "$TwinPage?parcel=$id&manage=${if (canPlace) 1 else 0}&demo=${if (api == null) 1 else 0}"
            val darkQuery = if (dark) "&dark=1" else ""
            val reducedQuery = if (motionEnabled()) "" else "&reduced=1"
            val page = url + darkQuery + reducedQuery
            val view = remember(api, id, canPlace, context, page) {
                WebView(context).apply {
                    settings.javaScriptEnabled = true
                    settings.allowFileAccess = false
                    settings.allowContentAccess = false
                    settings.domStorageEnabled = false
                    settings.javaScriptCanOpenWindowsAutomatically = false
                    settings.mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
                    webViewClient = TwinClient(context, api, id, canPlace, page, { snapshot.value }) {
                        post { failed = true }
                    }
                    loadUrl(page)
                }
            }
            DisposableEffect(view, lifecycle) {
                val observer = LifecycleEventObserver { _, event ->
                    when (event) {
                        Lifecycle.Event.ON_RESUME -> view.onResume()
                        Lifecycle.Event.ON_PAUSE -> view.onPause()
                        else -> Unit
                    }
                }
                lifecycle.addObserver(observer)
                onDispose {
                    lifecycle.removeObserver(observer)
                    view.destroy()
                }
            }
            key(view) {
                AndroidView(factory = { view }, modifier = Modifier.fillMaxWidth().weight(1f))
            }
        }
    }
}

private class TwinClient(
    private val context: Context, private val api: TilthApi?, private val id: Int,
    private val canPlace: Boolean, private val page: String, private val parcel: () -> JSONObject,
    private val rendererFailed: () -> Unit,
) : WebViewClient() {
    private val prefix = "/api/parcels/$id"

    override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean =
        request.url.toString() != page

    override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
        rendererFailed()
        return true
    }

    override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse {
        val url = request.url
        if (url.scheme != "https" || url.host != TwinHost || url.port != -1 || url.userInfo != null)
            return failure(403, "Recurso fuera del visor")
        val path = url.encodedPath
        return try {
            if (request.method == "POST" && path == "$prefix/gemelo/colocar") return place(url)
            if (request.method != "GET") return failure(403, "Acción no disponible")
            when (path) {
                "/gemelo/index.html" -> asset("index.html", "text/html")
                "/gemelo/visor.js" -> asset("visor.js", "text/javascript")
                "/gemelo/three/three-lib.min.js" -> asset("three/three-lib.min.js", "text/javascript")
                "/api/dashboard" -> json(JSONObject().put("parcels", JSONArray(listOf(parcel()))))
                "$prefix/sensors" -> api?.let { backend(it, "/parcels/$id/sensors") }
                    ?: json(JSONArray(parcel().objects("sensors")))
                "$prefix/gemelo" -> api?.let { backend(it, "/parcels/$id/gemelo") } ?: json(demoScene(parcel()))
                "$prefix/gemelo/ortofoto" -> api?.let {
                    val width = if (url.getQueryParameter("ancho") == "1024") 1024 else 2048
                    backend(it, "/parcels/$id/gemelo/ortofoto?ancho=$width", "image/jpeg")
                }
                    ?: response(demoTexture(), "image/png")
                "$prefix/irrigation" -> api?.let { backend(it, "/parcels/$id/irrigation") } ?: json("null")
                "$prefix/weather" -> api?.let { backend(it, "/parcels/$id/weather?days=1") }
                    ?: json(JSONArray(parcel().objects("demo_weather").take(1)))
                else -> failure(404, "Recurso no disponible")
            }
        } catch (problem: ApiError) {
            failure(problem.status.takeIf { it in 400..599 } ?: 502, problem.message.orEmpty())
        } catch (_: Exception) {
            failure(503, "No se pudo cargar el recurso. Comprueba la conexión e inténtalo de nuevo.")
        }
    }

    private fun place(url: Uri): WebResourceResponse {
        val client = api
        if (client == null || !canPlace) return failure(403, "Solo un administrador puede colocar sensores")
        val sensor = url.getQueryParameter("sensor").orEmpty()
        val x = url.getQueryParameter("x")?.toDoubleOrNull()
        val z = url.getQueryParameter("z")?.toDoubleOrNull()
        if (sensor.isBlank() || parcel().objects("sensors").none { it.string("id") == sensor } ||
            x == null || z == null || !x.isFinite() || !z.isFinite() || abs(x) > 10_000 || abs(z) > 10_000) {
            return failure(422, "Escoge un sensor y un punto válido")
        }
        val route = "/parcels/$id/gemelo/sensores/${Uri.encode(sensor)}"
        return response(client.twinResource(route, "PUT", JSONObject().put("x", x).put("z", z)), "application/json")
    }

    private fun backend(api: TilthApi, path: String, mime: String = "application/json") =
        response(api.twinResource(path), mime)

    private fun asset(name: String, mime: String) =
        WebResourceResponse(mime, "UTF-8", 200, "OK", TwinHeaders, context.assets.open("gemelo/$name"))

    private fun json(body: Any) = response(body.toString().toByteArray(Charsets.UTF_8), "application/json")

    private fun response(bytes: ByteArray, mime: String, status: Int = 200) =
        WebResourceResponse(mime, if (mime.startsWith("image/")) null else "UTF-8",
            status, if (status == 200) "OK" else "Request failed", TwinHeaders, ByteArrayInputStream(bytes))

    private fun failure(status: Int, detail: String) =
        response(JSONObject().put("detail", detail).toString().toByteArray(Charsets.UTF_8), "application/json", status)
}

private fun demoScene(parcel: JSONObject): JSONObject {
    val grid = 40
    val relief = ByteBuffer.allocate((grid + 1) * (grid + 1) * 4).order(ByteOrder.LITTLE_ENDIAN)
    for (z in 0..grid) for (x in 0..grid) {
        relief.putFloat((30 + 7 * kotlin.math.sin(x / 8.0) + 8 * kotlin.math.cos(z / 9.0) + z * .5).toFloat())
    }
    val outline = JSONArray(listOf(listOf(-58, -37), listOf(50, -42), listOf(65, 33), listOf(-45, 50)))
    val trees = JSONArray()
    for (z in -24..24 step 12) for (x in -40..40 step 13) trees.put(JSONArray(listOf(x, z, 2.4)))
    val positions = JSONObject()
    parcel.objects("sensors").take(12).forEachIndexed { index, sensor ->
        positions.put(sensor.string("id"), JSONArray(listOf(-34 + (index % 4) * 21, -22 + (index / 4) * 21)))
    }
    return JSONObject().put("mitad_m", 140).put("malla", grid)
        .put("alturas", Base64.encodeToString(relief.array(), Base64.NO_WRAP)).put("poligono", outline)
        .put("arboles", trees).put("marco_m", 7).put("cultivo", parcel.string("crop").ifBlank { "olivo" })
        .put("sensores", positions)
}

private fun demoTexture(): ByteArray {
    val image = Bitmap.createBitmap(256, 256, Bitmap.Config.ARGB_8888)
    val canvas = android.graphics.Canvas(image)
    val paint = android.graphics.Paint()
    canvas.drawColor(android.graphics.Color.rgb(127, 147, 84))
    for (y in 0..256 step 12) {
        paint.color = android.graphics.Color.rgb(112 + y % 37, 135 + y % 21, 76)
        canvas.drawRect(0f, y.toFloat(), 256f, y + 8f, paint)
    }
    return ByteArrayOutputStream().use {
        image.compress(Bitmap.CompressFormat.PNG, 100, it)
        image.recycle()
        it.toByteArray()
    }
}
