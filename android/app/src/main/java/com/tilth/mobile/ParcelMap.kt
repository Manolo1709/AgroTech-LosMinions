
package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import org.json.JSONArray
import org.maplibre.android.maps.Style
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.CircleLayer
import org.maplibre.android.style.layers.PropertyFactory.*
import org.maplibre.geojson.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.MapLibreMapOptions

@Composable
fun ParcelMap(lat: Double?, lon: Double?, dismiss: () -> Unit, existingOutline: JSONArray? = null,
    saveOutline: ((JSONArray, Double) -> Unit)? = null, select: (Double, Double) -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val online = rememberMapInternet()
    var style by remember { mutableStateOf<Style?>(null) }
    val vertices = remember { mutableStateListOf<LatLng>().apply {
        for (i in 0 until (existingOutline?.length() ?: 0)) existingOutline?.optJSONArray(i)?.let { add(LatLng(it.getDouble(0), it.getDouble(1))) }
    } }
    var moving by remember { mutableStateOf(-1) }
    var chooseVertex by remember { mutableStateOf(false) }
    val hectares = polygonHectares(vertices)
    var basemap by remember { mutableStateOf(Basemap.Satellite) }
    var readyToSelect by remember { mutableStateOf(false) }
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var failed by remember { mutableStateOf(false) }
    val view = remember {
        MapLibre.getInstance(context)
        MapView(context, MapLibreMapOptions.createFromAttributes(context).textureMode(true)).apply {
            onCreate(null)
            addOnDidFailLoadingMapListener { failed = true }
            getMapAsync { ready ->
                ready.setPrefetchZoomDelta(0)
                ready.cameraPosition = CameraPosition.Builder()
                    .target(LatLng(lat ?: 36.74, lon ?: -3.65)).zoom(if (lat == null) 10.0 else 14.0).build()
                map = ready
            }
        }
    }
    DisposableEffect(view, lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> view.onStart()
                Lifecycle.Event.ON_RESUME -> view.onResume()
                Lifecycle.Event.ON_PAUSE -> view.onPause()
                Lifecycle.Event.ON_STOP -> view.onStop()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        onDispose {
            if (lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) view.onPause()
            if (lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) view.onStop()
            lifecycle.removeObserver(observer)
            view.onDestroy()
        }
    }
    LaunchedEffect(basemap, online) { failed = false }
    LaunchedEffect(map, basemap, online, failed) {
        readyToSelect = false
        map?.setStyle(basemapStyle(basemap.takeIf { online && !failed })) { style = it; readyToSelect = online && !failed }
    }
    val boundary = vertices.toList()
    LaunchedEffect(style, boundary) {
        val ready = style ?: return@LaunchedEffect
        val points = boundary.map { Point.fromLngLat(it.longitude, it.latitude) }
        val features = points.map { Feature.fromGeometry(it) }.toMutableList()
        if (points.size >= 2) features.add(Feature.fromGeometry(LineString.fromLngLats(
            if (points.size >= 3) points + points.first() else points)))
        val data = FeatureCollection.fromFeatures(features)
        val source = ready.getSourceAs<GeoJsonSource>("editor-outline")
        if (source != null) source.setGeoJson(data) else {
            ready.addSource(GeoJsonSource("editor-outline", data))
            ready.addLayer(LineLayer("editor-line", "editor-outline").withProperties(lineColor("#79dd53"), lineWidth(4f)))
            ready.addLayer(CircleLayer("editor-points", "editor-outline").withProperties(circleColor("#79dd53"), circleRadius(6f)))
        }
    }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text(if (saveOutline != null) "Perímetro de la parcela" else "Punto de la parcela") },
        text = {
            Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(if (saveOutline != null) "Centra la cruz donde quieras colocar cada vértice." else "Centra la parcela en el mapa y pulsa Seleccionar.")
                BasemapPicker(basemap) { basemap = it }
                if (failed || !online) ErrorText("Necesitas conexión para ver el mapa y marcar el punto.")
                Box(Modifier.fillMaxWidth().height(280.dp), contentAlignment = androidx.compose.ui.Alignment.Center) {
                    AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
                    Text("+", style = MaterialTheme.typography.headlineLarge, color = MaterialTheme.colorScheme.error)
                }
                if (saveOutline != null) {
                    Text("${vertices.size} vértices · ${displayNumber(hectares, 3)} ha aproximadas")
                    OutlinedButton(enabled = readyToSelect && (moving >= 0 || vertices.size < 500), onClick = {
                        map?.cameraPosition?.target?.let {
                            if (moving >= 0) { vertices[moving] = it; moving = -1 } else vertices.add(it)
                        }
                    }) { Text(if (moving >= 0) "Mover vértice ${moving + 1} aquí" else "Añadir vértice") }
                    if (vertices.isNotEmpty()) {
                        Box {
                            TextButton(onClick = { chooseVertex = true }) { Text("Elegir vértice para mover") }
                            DropdownMenu(expanded = chooseVertex, onDismissRequest = { chooseVertex = false }) {
                                vertices.indices.forEach { index -> DropdownMenuItem(text = { Text("Vértice ${index + 1}") },
                                    onClick = { moving = index; chooseVertex = false }) }
                            }
                        }
                        TextButton(onClick = { vertices.removeAt(vertices.lastIndex); moving = -1 }) { Text("Quitar último vértice") }
                    }
                }
                if (online && !failed) BasemapAttribution(basemap)
            }
        },
        confirmButton = {
            TextButton(enabled = if (saveOutline == null) readyToSelect else vertices.size >= 3 && hectares > 0, onClick = {
                if (saveOutline != null) saveOutline(JSONArray().apply { vertices.forEach { put(JSONArray().put(it.latitude).put(it.longitude)) } }, hectares)
                else
                map?.cameraPosition?.target?.let { select(it.latitude, it.longitude) }
            }) { Text(if (saveOutline == null) "Seleccionar" else "Guardar perímetro") }
        },
        dismissButton = { TextButton(onClick = dismiss) { Text("Cancelar") } },
    )
}

private fun polygonHectares(points: List<LatLng>): Double {
    if (points.size < 3) return 0.0
    val total = points.indices.sumOf { i ->
        val a = points[i]
        val b = points[(i + 1) % points.size]
        Math.toRadians(Math.IEEEremainder(b.longitude - a.longitude, 360.0)) *
            (kotlin.math.sin(Math.toRadians(a.latitude)) + kotlin.math.sin(Math.toRadians(b.latitude)))
    }
    return kotlin.math.abs(total) * 6371008.8 * 6371008.8 / 20_000
}
