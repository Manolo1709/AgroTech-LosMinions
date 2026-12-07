
package com.tilth.mobile

import android.animation.ValueAnimator
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Surface
import androidx.compose.material3.IconButton
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.maps.MapLibreMap
import androidx.compose.foundation.layout.heightIn

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import org.maplibre.android.maps.Style

internal enum class Basemap(val label: String, val tiles: String, val credit: String, val creditUrl: String) {
    Satellite("Satélite",
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "Imágenes © Esri, Maxar, Earthstar Geographics y comunidad GIS",
        "https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9"),
    Streets("Calles",
        "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
        "© OpenStreetMap contributors", "https://www.openstreetmap.org/copyright"),
}

internal fun basemapStyle(provider: Basemap?): Style.Builder {
    val ground = """{"id":"ground","type":"background","paint":{"background-color":"#e2e7d6"}}"""
    val sources = provider?.let {
        """{"tiles":{"type":"raster","tiles":["${it.tiles}"],"tileSize":256,"maxzoom":19}}"""
    } ?: "{}"
    val base = if (provider == null) "" else """,{"id":"base","source":"tiles","type":"raster"}"""
    return Style.Builder().fromJson("""{"version":8,"sources":$sources,"layers":[$ground$base]}""")
}

@Composable
internal fun BasemapPicker(current: Basemap, choose: (Basemap) -> Unit) {
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        for (provider in Basemap.entries) {
            FieldFilter(selected = provider == current, onClick = { choose(provider) },
                label = { Text(provider.label) }, modifier = Modifier.heightIn(min = 46.dp))
        }
    }
}

@Composable
internal fun BasemapAttribution(provider: Basemap) {
    val uri = LocalUriHandler.current
    TextButton(onClick = { uri.openUri(provider.creditUrl) }) {
        Text(provider.credit, style = MaterialTheme.typography.labelMedium)
    }
}

@Composable
internal fun rememberMapInternet(): Boolean {
    val context = LocalContext.current
    val network = remember(context) { context.getSystemService(Context.CONNECTIVITY_SERVICE) as ConnectivityManager }
    fun connected() = network.getNetworkCapabilities(network.activeNetwork)
        ?.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED) == true
    var online by remember(network) { mutableStateOf(connected()) }
    DisposableEffect(network) {
        val handler = Handler(Looper.getMainLooper())
        val update = Runnable { online = connected() }
        val callback = object : ConnectivityManager.NetworkCallback() {
            override fun onAvailable(network: Network) { handler.post(update) }
            override fun onLost(network: Network) { handler.post(update) }
            override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) { handler.post(update) }
        }
        network.registerDefaultNetworkCallback(callback)
        onDispose {
            network.unregisterNetworkCallback(callback)
            handler.removeCallbacks(update)
        }
    }
    return online
}

@Composable
internal fun MapZoomControls(map: MapLibreMap?, modifier: Modifier = Modifier) {
    Surface(modifier, color = FieldPaper, contentColor = Forest, shape = FieldRounded, shadowElevation = 4.dp) {
        Column {
            for ((glyph, label, amount) in listOf(Triple("+", "Acercar mapa", .5), Triple("−", "Alejar mapa", -.5))) {
                IconButton(
                    onClick = {
                        map?.let { controller ->
                            val zoom = CameraUpdateFactory.zoomBy(amount)
                            if (ValueAnimator.areAnimatorsEnabled()) controller.animateCamera(zoom, 230)
                            else controller.moveCamera(zoom)
                        }
                    },
                    enabled = map != null, modifier = Modifier.size(51.dp).semantics { contentDescription = label },
                ) { Text(glyph, style = MaterialTheme.typography.headlineSmall) }
            }
        }
    }
}
