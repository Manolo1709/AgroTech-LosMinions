
package com.tilth.mobile

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.MutableTransitionState
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import org.json.JSONArray
import org.maplibre.android.maps.Style
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.CircleLayer
import org.maplibre.android.style.layers.FillLayer
import org.maplibre.android.style.layers.PropertyFactory.*
import org.maplibre.geojson.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.snapshots.SnapshotStateList
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.doOnLayout
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.MapLibreMapOptions

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ParcelMap(lat: Double?, lon: Double?, dismiss: () -> Unit, existingOutline: JSONArray? = null,
    saveOutline: ((JSONArray, Double) -> Unit)? = null, sensorName: String? = null,
    allowSelection: Boolean = true, selectionError: String = "", select: (Double, Double) -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val online = rememberMapInternet()
    val editing = saveOutline != null
    val placing = sensorName != null
    var afterClose by remember { mutableStateOf<(() -> Unit)?>(null) }
    var style by remember { mutableStateOf<Style?>(null) }
    val vertices = rememberSaveable(saver = listSaver<SnapshotStateList<LatLng>, Double>(
        save = { points -> points.flatMap { listOf(it.latitude, it.longitude) } },
        restore = { coordinates ->
            mutableStateListOf<LatLng>().apply {
                coordinates.chunked(2).forEach { add(LatLng(it[0], it[1])) }
            }
        },
    )) { mutableStateListOf<LatLng>().apply {
        for (i in 0 until (existingOutline?.length() ?: 0)) {
            val point = existingOutline?.optJSONArray(i) ?: continue
            val latitude = point.optDouble(0)
            val longitude = point.optDouble(1)
            if (latitude.isFinite() && longitude.isFinite()) add(LatLng(latitude, longitude))
        }
        if (size > 1 && first() == last()) removeAt(lastIndex)
    } }
    var pinLat by rememberSaveable(sensorName) { mutableStateOf<Double?>(null) }
    var pinLon by rememberSaveable(sensorName) { mutableStateOf<Double?>(null) }
    val pin = pinLat?.let { latitude -> pinLon?.let { longitude -> LatLng(latitude, longitude) } }
    var moving by rememberSaveable { mutableStateOf(-1) }
    var chooseVertex by remember { mutableStateOf(false) }
    val hectares = polygonHectares(vertices)
    val crossed = editing && crossesItself(vertices)
    var basemap by remember { mutableStateOf(Basemap.Satellite) }
    var readyToSelect by remember { mutableStateOf(false) }
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var failed by remember { mutableStateOf(false) }
    val tapping = rememberUpdatedState<(LatLng) -> Boolean> { coordinate ->
        if (!readyToSelect || afterClose != null) false
        else if (placing && allowSelection) {
            pinLat = coordinate.latitude
            pinLon = coordinate.longitude
            true
        } else if (editing) {
            if (coordinate !in vertices) {
                if (moving >= 0) { vertices[moving] = coordinate; moving = -1 }
                else if (vertices.size < 500) vertices.add(coordinate)
            }
            true
        } else false
    }
    val view = remember {
        MapLibre.getInstance(context)
        MapView(context, MapLibreMapOptions.createFromAttributes(context).textureMode(true)).apply {
            onCreate(null)
            addOnDidFailLoadingMapListener { failed = true }
            getMapAsync { ready ->
                ready.setPrefetchZoomDelta(0)
                ready.uiSettings.isRotateGesturesEnabled = false
                ready.uiSettings.isTiltGesturesEnabled = false
                if (editing || placing) ready.addOnMapClickListener { tapping.value(it) }
                val origin = when {
                    placing && vertices.isNotEmpty() -> LatLng(vertices.map { it.latitude }.average(), vertices.map { it.longitude }.average())
                    placing && pin != null -> pin
                    else -> vertices.firstOrNull() ?: LatLng(lat ?: 36.74, lon ?: -3.65)
                }
                ready.cameraPosition = CameraPosition.Builder().target(origin)
                    .zoom(if (vertices.isNotEmpty() || placing && lat != null) 16.0 else if (lat != null) 14.0 else 10.0).build()
                if (placing && vertices.distinct().size >= 2 && pin == null) doOnLayout {
                    val bounds = LatLngBounds.Builder().includes(vertices).build()
                    ready.moveCamera(CameraUpdateFactory.newLatLngBounds(bounds, (76 * context.resources.displayMetrics.density).toInt()))
                }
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
        style = null
        map?.setStyle(basemapStyle(basemap.takeIf { online && !failed })) { style = it; readyToSelect = online && !failed }
    }
    val boundary = vertices.toList()
    val validOutline = boundary.size >= 3 && !crossed && hectares > 0
    LaunchedEffect(style, boundary, crossed) {
        val ready = style ?: return@LaunchedEffect
        val points = boundary.map { Point.fromLngLat(it.longitude, it.latitude) }
        val features = if (placing) mutableListOf() else points.map { Feature.fromGeometry(it) }.toMutableList()
        if (points.size >= 3 && !crossed) features.add(Feature.fromGeometry(
            Polygon.fromLngLats(listOf(points + points.first()))))
        if (points.size >= 2) features.add(Feature.fromGeometry(LineString.fromLngLats(
            if (points.size >= 3) points + points.first() else points)))
        val data = FeatureCollection.fromFeatures(features)
        val source = ready.getSourceAs<GeoJsonSource>("editor-outline")
        if (source != null) source.setGeoJson(data) else {
            ready.addSource(GeoJsonSource("editor-outline", data))
            ready.addLayer(FillLayer("editor-fill", "editor-outline").withProperties(
                fillColor("#b2cc67"), fillOpacity(0f)))
            ready.addLayer(LineLayer("editor-line", "editor-outline").withProperties(lineColor("#daef92"), lineWidth(4f)))
            ready.addLayer(CircleLayer("editor-points", "editor-outline").withProperties(circleColor("#daef92"), circleStrokeColor("#203830"), circleStrokeWidth(2f), circleRadius(7f)))
        }
    }
    LaunchedEffect(style, validOutline) {
        val fill = style?.getLayer("editor-fill") ?: return@LaunchedEffect
        if (validOutline) {
            Animatable(0f).animateTo(.42f, tween(820, easing = TilthEase)) {
                fill.setProperties(fillOpacity(value))
            }
        } else fill.setProperties(fillOpacity(0f))
    }
    LaunchedEffect(style, pin) {
        val ready = style ?: return@LaunchedEffect
        if (!placing) return@LaunchedEffect
        val data = FeatureCollection.fromFeatures(pin?.let {
            listOf(Feature.fromGeometry(Point.fromLngLat(it.longitude, it.latitude)))
        }.orEmpty())
        val source = ready.getSourceAs<GeoJsonSource>("sensor-placement")
        if (source != null) source.setGeoJson(data) else {
            ready.addSource(GeoJsonSource("sensor-placement", data))
            ready.addLayer(CircleLayer("sensor-placement-pin", "sensor-placement").withProperties(
                circleColor("#f5d276"), circleStrokeColor("#22372c"), circleStrokeWidth(3f), circleRadius(10f)))
        }
    }

    if (editing) {
        val visibility = remember { MutableTransitionState(false).apply { targetState = true } }
        fun close(after: () -> Unit) {
            if (afterClose != null) return
            afterClose = after
            visibility.targetState = false
        }
        LaunchedEffect(visibility.isIdle, visibility.currentState, afterClose) {
            if (visibility.isIdle && !visibility.currentState) afterClose?.invoke()
        }
        Dialog(onDismissRequest = { close(dismiss) }, properties = DialogProperties(usePlatformDefaultWidth = false)) {
            AnimatedVisibility(
                visibleState = visibility, modifier = Modifier.fillMaxSize(),
                enter = fadeIn(tween(340)) + slideInVertically(tween(560, easing = TilthEase)) { it / 5 } +
                    scaleIn(tween(560, easing = TilthEase), initialScale = .94f),
                exit = fadeOut(tween(290)) + slideOutVertically(tween(430, easing = TilthEase)) { it / 7 } +
                    scaleOut(tween(430, easing = TilthEase), targetScale = .95f),
            ) {
                Surface(color = FieldBackground, modifier = Modifier.fillMaxSize()) {
                    Column(Modifier.fillMaxSize()) {
                        Column(Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 10.dp)) {
                            TextButton(onClick = { close(dismiss) }) { Text("‹  Volver") }
                            Text("Dibuja tu parcela", style = MaterialTheme.typography.headlineMedium)
                            Text(if (moving >= 0) "Toca el nuevo lugar de la esquina ${moving + 1}."
                                else "Toca las esquinas de la parcela en orden. Puedes acercar el mapa.",
                                style = MaterialTheme.typography.bodyMedium, color = InkMuted)
                            BasemapPicker(basemap) { basemap = it }
                            MapPlaceSearch(online && map != null) { point ->
                                val camera = org.maplibre.android.camera.CameraUpdateFactory.newLatLngZoom(point, 16.0)
                                map?.let {
                                    if (android.animation.ValueAnimator.areAnimatorsEnabled()) it.animateCamera(camera, 600)
                                    else it.moveCamera(camera)
                                }
                            }
                        }
                        Box(Modifier.fillMaxWidth().weight(1f).background(FieldLine)) {
                            AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
                            MapZoomControls(map, Modifier.align(Alignment.CenterEnd).padding(end = 14.dp))
                            if (online && !failed) Surface(color = FieldPaper, modifier = Modifier.align(Alignment.BottomEnd)) {
                                BasemapAttribution(basemap)
                            }
                        }
                        Column(Modifier.fillMaxWidth().heightIn(max = 270.dp).verticalScroll(rememberScrollState())
                            .padding(horizontal = 18.dp, vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                            AnimatedContent(
                                targetState = if (hectares > 0 && !crossed) areaLabel(hectares) else "Superficie por calcular",
                                transitionSpec = {
                                    (fadeIn(tween(360)) + slideInVertically(tween(460, easing = TilthEase)) { it / 2 })
                                        .togetherWith(fadeOut(tween(160)) + slideOutVertically(tween(250)) { -it / 3 })
                                },
                                label = "Superficie del contorno",
                            ) { area -> Text(area, style = MaterialTheme.typography.titleLarge) }
                            Text(
                                when {
                                    failed || !online -> "Conéctate para cargar el mapa y marcar esquinas."
                                    crossed -> "El contorno cruza sus lados. Mueve o deshaz una esquina."
                                    vertices.size < 3 -> "${vertices.size} de 3 esquinas mínimas"
                                    else -> "${vertices.size} esquinas · Superficie aproximada"
                                }, color = if (crossed) MaterialTheme.colorScheme.error else InkMuted,
                            )
                            FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                                TextButton(enabled = vertices.isNotEmpty(), onClick = {
                                    vertices.removeAt(vertices.lastIndex)
                                    moving = -1
                                }) { Text("Quitar última") }
                                Box {
                                    TextButton(enabled = readyToSelect && vertices.isNotEmpty(),
                                        onClick = { chooseVertex = true }) { Text("Mover esquina") }
                                    DropdownMenu(expanded = chooseVertex, onDismissRequest = { chooseVertex = false }) {
                                        vertices.indices.forEach { index ->
                                            DropdownMenuItem(text = { Text("Esquina ${index + 1}") }, onClick = {
                                                moving = index
                                                chooseVertex = false
                                            })
                                        }
                                    }
                                }
                            }
                            BigButton("Usar este contorno",
                                afterClose == null && vertices.distinct().size >= 3 && hectares > 0 && !crossed && moving < 0) {
                                val polygon = JSONArray().apply {
                                    vertices.forEach { put(JSONArray().put(it.latitude).put(it.longitude)) }
                                }
                                close { saveOutline?.invoke(polygon, hectares) }
                            }
                        }
                    }
                }
            }
        }
    } else if (placing) {
        Dialog(onDismissRequest = dismiss, properties = DialogProperties(usePlatformDefaultWidth = false)) {
            Surface(color = FieldBackground, modifier = Modifier.fillMaxSize()) {
                Column(Modifier.fillMaxSize()) {
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        Text("Colocar sensor", style = MaterialTheme.typography.headlineMedium)
                        Text("Toca el punto donde está instalado. $sensorName", color = InkMuted)
                        if (boundary.isEmpty() && (lat == null || lon == null))
                            MapPlaceSearch(allowSelection && readyToSelect) { point ->
                                map?.moveCamera(CameraUpdateFactory.newLatLngZoom(point, 16.0))
                            }
                        BasemapPicker(basemap) { basemap = it }
                    }
                    Box(Modifier.fillMaxWidth().weight(1f).background(FieldLine)) {
                        AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
                        MapZoomControls(map, Modifier.align(Alignment.CenterEnd).padding(end = 14.dp))
                        if (online && !failed) Surface(color = FieldPaper, modifier = Modifier.align(Alignment.BottomEnd)) {
                            BasemapAttribution(basemap)
                        }
                    }
                    Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        if (failed || !online) ErrorText("Necesitas conexión para cargar el mapa.")
                        ErrorText(selectionError)
                        BigButton("Guardar ubicación", readyToSelect && allowSelection && pin != null) {
                            pin?.let { select(it.latitude, it.longitude) }
                        }
                        FieldAction(onClick = dismiss, modifier = Modifier.fillMaxWidth()) { Text("Colocar más tarde") }
                    }
                }
            }
        }
    } else {
        AlertDialog(
            onDismissRequest = dismiss,
            title = { Text("Punto en el mapa") },
            text = {
                Column(Modifier.heightIn(max = 460.dp).verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Centra la cruz sobre el punto y pulsa Seleccionar.")
                    BasemapPicker(basemap) { basemap = it }
                    if (failed || !online) ErrorText("Necesitas conexión para cargar el mapa.")
                    Box(Modifier.fillMaxWidth().height(280.dp), contentAlignment = Alignment.Center) {
                        AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
                        MapZoomControls(map, Modifier.align(Alignment.CenterEnd).padding(end = 8.dp))
                        Text("+", style = MaterialTheme.typography.headlineLarge, color = Color.White)
                    }
                    if (online && !failed) BasemapAttribution(basemap)
                }
            },
            confirmButton = { TextButton(enabled = readyToSelect, onClick = {
                map?.cameraPosition?.target?.let { select(it.latitude, it.longitude) }
            }) { Text("Seleccionar") } },
            dismissButton = { TextButton(onClick = dismiss) { Text("Cancelar") } },
        )
    }
}

private fun crossesItself(points: List<LatLng>): Boolean {
    if (points.size < 4) return false
    val origin = points.first().longitude
    val vertices = points.map { Math.IEEEremainder(it.longitude - origin, 360.0) to it.latitude }
    fun side(a: Pair<Double, Double>, b: Pair<Double, Double>, c: Pair<Double, Double>) =
        (b.first - a.first) * (c.second - a.second) - (b.second - a.second) * (c.first - a.first)
    for (i in vertices.indices) {
        val a = vertices[i]
        val b = vertices[(i + 1) % vertices.size]
        for (j in i + 2 until vertices.size) {
            if (i == 0 && j == vertices.lastIndex) continue
            val c = vertices[j]
            val d = vertices[(j + 1) % vertices.size]
            if (side(a, b, c) * side(a, b, d) < 0 && side(c, d, a) * side(c, d, b) < 0) return true
        }
    }
    return false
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
