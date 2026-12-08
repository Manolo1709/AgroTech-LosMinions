
package com.tilth.mobile

import android.animation.ValueAnimator
import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.os.Handler
import android.os.Looper
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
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

internal fun basemapStyle(provider: Basemap?, showSigpac: Boolean = false): Style.Builder {
    val ground = """{"id":"ground","type":"background","paint":{"background-color":"#e2e7d6"}}"""
    val satellite = provider == Basemap.Satellite
    val placeSource = if (satellite) ""","places":{"type":"vector","url":"https://tiles.openfreemap.org/planet"}""" else ""
    val sigpac = provider != null && showSigpac
    val sigpacSource = if (sigpac) ""","sigpac":{"type":"vector",
      "tiles":["https://sigpac-hubcloud.es/mvt/recinto@3857@pbf/{z}/{x}/{y}.pbf"],
      "minzoom":15,"maxzoom":15,"attribution":"SIGPAC © FEGA"}""".trimIndent() else ""
    val sources = provider?.let {
        """{"tiles":{"type":"raster","tiles":["${it.tiles}"],"tileSize":256,"maxzoom":19}$placeSource$sigpacSource}"""
    } ?: "{}"
    val base = if (provider == null) "" else """,{"id":"base","source":"tiles","type":"raster"}"""
    val names = if (satellite) """,{
      "id":"satellite-names","type":"symbol","source":"places","source-layer":"place","minzoom":5,"maxzoom":17,
      "filter":["match",["get","class"],["city","town","village","hamlet","suburb"],true,false],
      "layout":{"text-field":["coalesce",["get","name:es"],["get","name"]],"text-font":["Noto Sans Regular"],
      "text-size":["interpolate",["linear"],["zoom"],5,11,14,16],"text-max-width":8,
      "symbol-sort-key":["coalesce",["get","rank"],99]},
      "paint":{"text-color":"#ffffff","text-halo-color":"#23251c","text-halo-width":1.5}
    }""".trimIndent() else ""
    val boundaries = if (sigpac) """,{"id":"sigpac-shadow","type":"line",
      "source":"sigpac","source-layer":"recinto","minzoom":15,
      "paint":{"line-color":"#2c271b","line-opacity":0.85,"line-width":3}},
      {"id":"sigpac-boundaries","type":"line","source":"sigpac","source-layer":"recinto","minzoom":15,
      "paint":{"line-color":"#fff1bd","line-opacity":0.93,
      "line-width":["interpolate",["linear"],["zoom"],15,1,19,1.8]}}""".trimIndent() else ""
    val glyphs = if (satellite) """"glyphs":"https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf",""" else ""
    return Style.Builder().fromJson("""{"version":8,$glyphs"sources":$sources,"layers":[$ground$base$boundaries$names]}""")
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun BasemapPicker(current: Basemap, choose: (Basemap) -> Unit) {
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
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
        Text(if (provider == Basemap.Satellite) "${provider.credit} · OpenFreeMap / OSM" else provider.credit,
            style = MaterialTheme.typography.labelSmall)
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
