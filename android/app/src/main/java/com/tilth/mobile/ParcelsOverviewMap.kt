
package com.tilth.mobile

import android.animation.ValueAnimator
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.doOnLayout
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.camera.CameraUpdateFactory
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.geometry.LatLngBounds
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapLibreMapOptions
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.Style
import org.maplibre.android.style.expressions.Expression
import org.maplibre.android.style.layers.SymbolLayer
import org.maplibre.android.style.layers.FillLayer
import org.maplibre.android.style.layers.CircleLayer
import org.maplibre.android.style.layers.FillExtrusionLayer
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.PropertyFactory.*
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.Point
import org.maplibre.geojson.Polygon

private const val SHAPES = "tilth-parcels"
private const val POINTS = "tilth-centers"

private const val SENSORS = "tilth-sensors"
private const val VOLUMES = "tilth-volumes"
private const val MOISTURE = "tilth-moisture"
private data class Plot(
    val id: Int, val center: LatLng, val outline: List<LatLng>, val sensorCount: Int, val level: Int,
    val moisture: Double?, val sensors: List<JSONObject>,
)

private fun moistureColor(value: Double): String = when {
    value < 20 -> "#a1673a"
    value < 35 -> "#d9c26a"
    value < 60 -> "#5fb0d6"
    else -> "#1f5fae"
}
private fun markerId(count: Int) = "tilth-marker-${countLabel(count)}"

private fun markerImage(count: Int): Bitmap {
    val bitmap = Bitmap.createBitmap(38, 38, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    paint.color = 0xFFFFFDF4.toInt()
    canvas.drawCircle(19f, 19f, 18f, paint)
    paint.color = 0xFF315335.toInt()
    canvas.drawCircle(19f, 19f, 15.5f, paint)
    paint.color = 0xFFFFFFFF.toInt()
    paint.typeface = Typeface.create("sans-serif", Typeface.BOLD)
    paint.textAlign = Paint.Align.CENTER
    paint.textSize = if (count < 10) 16f else 12f
    canvas.drawText(countLabel(count), 19f, 19f - (paint.ascent() + paint.descent()) / 2, paint)
    return bitmap
}

private fun coordinates(lat: Double, lon: Double): LatLng? =
    if (lat.isFinite() && lon.isFinite() && lat in -90.0..90.0 && lon in -180.0..180.0) LatLng(lat, lon) else null

private fun plot(parcel: JSONObject, sensorCount: Int, level: Int): Plot? {
    val poly = parcel.optJSONArray("polygon")
    val outline = (0 until (poly?.length() ?: 0)).mapNotNull { index ->
        poly?.optJSONArray(index)?.let { coordinates(it.optDouble(0), it.optDouble(1)) }
    }.takeIf { it.size >= 3 }.orEmpty()
    val center = coordinates(parcel.optDouble("lat"), parcel.optDouble("lon"))
        ?: outline.takeIf { it.isNotEmpty() }?.let { LatLng(it.map { point -> point.latitude }.average(), it.map { point -> point.longitude }.average()) }
        ?: return null
    val sensors = parcel.objects("sensors")
    val moisture = parcel.optDouble("soil_moisture").takeIf(Double::isFinite)
        ?: sensors.firstOrNull { it.string("type") == "humedad_suelo" && !it.optBoolean("stale") }
            ?.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite)
    return Plot(parcel.optInt("id"), center, outline, sensorCount, level, moisture, sensors)
}

@Composable
internal fun ParcelsMapSection(
    api: TilthApi?, parcels: List<JSONObject>, alerts: List<JSONObject>, offline: Boolean, basemap: Basemap,
    chooseBasemap: (Basemap) -> Unit, selectedId: Int?, select: (Int?) -> Unit,
    level: Int?, selectLevel: (Int?) -> Unit, crop: String?, selectCrop: (String?) -> Unit, open: (Int) -> Unit,
    canPlaceSensors: Boolean, submit: Submit,
) {
    var mapVersion by remember { mutableIntStateOf(0) }
    var mode by remember { mutableStateOf("Parcelas") }
    var previewId by remember { mutableStateOf<Int?>(null) }
    var placing by remember { mutableStateOf<JSONObject?>(null) }
    var sensorToMove by remember { mutableStateOf<JSONObject?>(null) }
    var mapData by remember { mutableStateOf(emptyMap<Int, JSONObject>()) }
    val ids = parcels.map { it.optInt("id") }.toSet()
    LaunchedEffect(api, parcels, offline, mapVersion) {
        if (api == null || offline || ids.isEmpty()) return@LaunchedEffect
        val rows = try {
            (api.request("/map") as JSONObject).objects("parcels")
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            try { (api.request("/parcels") as JSONArray).objects() }
            catch (cancelled: CancellationException) { throw cancelled }
            catch (_: Exception) { emptyList() }
        }
        mapData = rows.filter { it.optInt("id") in ids }.associateBy { it.optInt("id") }
    }
    val status = parcels.associate { it.optInt("id") to parcelStatus(it, alerts) }
    val filtered = parcels.filter {
        (level == null || status[it.optInt("id")]?.first == level) && (crop == null || it.string("crop") == crop)
    }
    val plots = remember(filtered, mapData, status) {
        filtered.mapNotNull { item ->
            val id = item.optInt("id")
            plot(mapData[id] ?: item, item.objects("sensors").size, status.getValue(id).first)
        }
    }
    val located = plots.mapTo(mutableSetOf()) { it.id }
    PanelHeading("Mapa de parcelas")
    if (parcels.isNotEmpty()) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        val crops = parcels.map { it.string("crop") }.filter { it.isNotEmpty() }.distinct().sortedBy(::cropName)
        MapFilter(level?.let(::statusFilterLabel) ?: "Todos los estados",
            listOf("Todos los estados" to null) + listOf(3, 2, 1, 0).map { statusFilterLabel(it) to it },
            selectLevel, Modifier.weight(1f))
        MapFilter(crop?.let(::cropName) ?: "Todos los cultivos",
            listOf("Todos los cultivos" to null) + crops.map { cropName(it) to it },
            selectCrop, Modifier.weight(1f))
    }
    if (plots.isEmpty()) {
        Text(if (filtered.isEmpty() && parcels.isNotEmpty()) "No hay parcelas con estos filtros."
            else "Las parcelas con ubicación aparecerán en el mapa.", color = InkMuted)
    } else {
        HistoryChoice(mode, listOf("Parcelas", "Humedad", "Mapa 3D").map { it to it }) {
            mode = it
            if (it == "Mapa 3D") chooseBasemap(Basemap.Satellite)
        }
        BasemapPicker(basemap, chooseBasemap)
        var expanded by remember { mutableStateOf(false) }
        var recenter by remember { mutableIntStateOf(0) }
        val selected = filtered.firstOrNull { it.optInt("id") == selectedId && selectedId in located }
        fun focusParcel(id: Int?) {
            select(id)
            recenter++
            expanded = false
        }
        Box {
            OutlinedButton(
                onClick = { expanded = true }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
            ) { Text(selected?.string("name") ?: "Todas las parcelas") }
            DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
                DropdownMenuItem(text = { Text("Todas las parcelas") }, onClick = { focusParcel(null) })
                for (parcel in filtered.filter { it.optInt("id") in located }) {
                    DropdownMenuItem(text = { Text(parcel.string("name")) }, onClick = { focusParcel(parcel.optInt("id")) })
                }
            }
        }
        ParcelOverview(plots, basemap, selected?.optInt("id"), recenter, mode) { id ->
            if (mode == "Mapa 3D") open(id) else { select(id); previewId = id }
        }
    }
    val preview = filtered.firstOrNull { it.optInt("id") == previewId }
    if (preview != null) {
        val id = preview.optInt("id")
        AlertDialog(onDismissRequest = { previewId = null }, title = { Text(preview.string("name")) },
            text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ParcelPhoto(api, preview, Modifier.fillMaxWidth().height(135.dp).clip(FieldShape))
                ParcelMetadata(preview)
                val state = status.getValue(id)
                StateTag(state.first, state.second)
                if (canPlaceSensors && !offline && preview.objects("sensors").isNotEmpty())
                    OutlinedButton(onClick = { placing = preview; previewId = null }) { Text("Colocar sensores") }
            } },
            confirmButton = { TextButton(onClick = { previewId = null; open(id) }) { Text("Ver ficha") } },
            dismissButton = { TextButton(onClick = { previewId = null }) { Text("Cerrar") } })
    }
    val placeParcel = placing
    if (placeParcel != null && sensorToMove == null) AlertDialog(
        onDismissRequest = { placing = null }, title = { Text("Colocar sensores") },
        text = { Column {
            for (sensor in placeParcel.objects("sensors")) TextButton(onClick = {
                sensorToMove = sensor
            }) { Text(sensor.string("id")) }
        } },
        confirmButton = { TextButton(onClick = { placing = null }) { Text("Cerrar") } },
    )
    val moving = sensorToMove
    if (moving != null && placeParcel != null) {
        val geometry = plots.find { it.id == placeParcel.optInt("id") }
        val sensor = geometry?.sensors?.find { it.string("id") == moving.string("id") }
        val latitude = sensor?.optDouble("lat")?.takeIf(Double::isFinite) ?: geometry?.center?.latitude
        val longitude = sensor?.optDouble("lon")?.takeIf(Double::isFinite) ?: geometry?.center?.longitude
        ParcelMap(latitude, longitude, { sensorToMove = null }) { lat, lon ->
            val sensorId = android.net.Uri.encode(moving.string("id"))
            submit("/sensors/$sensorId", "PATCH", JSONObject().put("lat", lat).put("lon", lon)) {
                mapVersion++
                sensorToMove = null
                placing = null
            }
        }
    }
    if (filtered.isNotEmpty()) {
        Text("Parcelas y sensores", style = MaterialTheme.typography.titleLarge)
        for (parcel in filtered) {
            val id = parcel.optInt("id")
            val sensors = parcel.objects("sensors")
            HorizontalDivider(color = FieldLine)
            Surface(onClick = { open(id) }, color = FieldBackground, modifier = Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth().heightIn(min = 72.dp).padding(vertical = 10.dp),
                    verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                        Text(parcel.string("name"), style = MaterialTheme.typography.titleMedium)
                        ParcelMetadata(parcel)
                        val sensorsText = if (sensors.size == 1) "1 sensor" else "${sensors.size} sensores"
                        val missing = if (id in located) "" else " · Sin ubicación"
                        Text(sensorsText + missing, color = InkMuted, style = MaterialTheme.typography.labelMedium)
                        val state = status.getValue(id)
                        StateTag(state.first, state.second)
                    }
                    Icon(androidx.compose.ui.res.painterResource(R.drawable.nav_chevron), null, tint = Forest)
                }
            }
        }
    }
}

internal fun cropName(crop: String): String = when (crop) {
    "maiz" -> "Maíz"
    else -> crop.replace('_', ' ').replaceFirstChar { it.uppercaseChar() }
}

@Composable
private fun <T> MapFilter(label: String, options: List<Pair<String, T>>, choose: (T) -> Unit, modifier: Modifier) {
    var expanded by remember { mutableStateOf(false) }
    Box(modifier) {
        OutlinedButton(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(label) }
        DropdownMenu(expanded = expanded, onDismissRequest = { expanded = false }) {
            for ((title, value) in options) DropdownMenuItem(text = { Text(title) }, onClick = {
                expanded = false
                choose(value)
            })
        }
    }
}

private fun boundaryColor(level: Int): String = when (level) {
    3 -> "#e56c4c"
    2 -> "#e0ab41"
    1 -> "#64a94a"
    else -> "#879eae"
}

@Composable
private fun ParcelOverview(
    plots: List<Plot>, basemap: Basemap, selectedId: Int?, recenter: Int, mode: String, open: (Int) -> Unit,
) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val online = rememberMapInternet()
    val currentOpen by rememberUpdatedState(open)
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var style by remember { mutableStateOf<Style?>(null) }
    var failed by remember { mutableStateOf(false) }
    val view = remember {
        MapLibre.getInstance(context)
        MapView(context, MapLibreMapOptions.createFromAttributes(context).textureMode(true)).apply {
            onCreate(null)
            addOnDidFailLoadingMapListener { failed = true }
            getMapAsync { ready ->
                ready.setPrefetchZoomDelta(0)
                ready.addOnMapClickListener { coordinate ->
                    val point = ready.projection.toScreenLocation(coordinate)
                    val parcel = ready.queryRenderedFeatures(point, VOLUMES, SENSORS, POINTS, MOISTURE, SHAPES, "tilth-parcel-borders")
                        .firstOrNull()?.getNumberProperty("parcel")?.toInt()
                    if (parcel != null) currentOpen(parcel)
                    parcel != null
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
    LaunchedEffect(online, basemap) { failed = false }
    LaunchedEffect(map, online, basemap, failed) {
        style = null
        map?.setStyle(basemapStyle(basemap.takeIf { online && !failed })) { style = it }
    }
    LaunchedEffect(map, style, plots) {
        val ready = style ?: return@LaunchedEffect
        val shapes = plots.filter { it.outline.isNotEmpty() }.map { parcel ->
            val vertices = parcel.outline.map { Point.fromLngLat(it.longitude, it.latitude) }.toMutableList()
            if (vertices.first() != vertices.last()) vertices.add(vertices.first())
            Feature.fromGeometry(Polygon.fromLngLats(listOf(vertices))).apply {
                addNumberProperty("parcel", parcel.id)
                addStringProperty("color", boundaryColor(parcel.level))
                addNumberProperty("height", parcel.moisture?.let { (it * 2.5).coerceIn(4.0, 250.0) } ?: 15.0)
            }
        }
        val markers = plots.map { parcel ->
            val image = markerId(parcel.sensorCount)
            if (ready.getImage(image) == null) ready.addImage(image, markerImage(parcel.sensorCount))
            Feature.fromGeometry(Point.fromLngLat(parcel.center.longitude, parcel.center.latitude)).apply {
                addNumberProperty("parcel", parcel.id)
                addStringProperty("image", image)
            }
        }
        val sensors = plots.flatMap { parcel ->
            parcel.sensors.mapNotNull { sensor ->
                val location = coordinates(sensor.optDouble("lat"), sensor.optDouble("lon")) ?: return@mapNotNull null
                Feature.fromGeometry(Point.fromLngLat(location.longitude, location.latitude)).apply {
                    addNumberProperty("parcel", parcel.id)
                }
            }
        }
        val heat = moistureFeatures(plots)
        val shapeSource = ready.getSourceAs<GeoJsonSource>(SHAPES)
        val pointSource = ready.getSourceAs<GeoJsonSource>(POINTS)
        if (shapeSource == null || pointSource == null) {
            ready.addSource(GeoJsonSource(SHAPES, FeatureCollection.fromFeatures(shapes)))
            ready.addSource(GeoJsonSource(POINTS, FeatureCollection.fromFeatures(markers)))
            ready.addLayer(FillLayer(SHAPES, SHAPES).withProperties(fillColor(Expression.toColor(Expression.get("color"))), fillOpacity(.40f)))
            ready.addSource(GeoJsonSource(SENSORS, FeatureCollection.fromFeatures(sensors)))
            ready.addSource(GeoJsonSource(MOISTURE, FeatureCollection.fromFeatures(heat)))
            ready.addLayer(FillLayer(MOISTURE, MOISTURE).withProperties(
                fillColor(Expression.toColor(Expression.get("color"))), fillOpacity(.64f)))
            ready.addLayer(FillExtrusionLayer(VOLUMES, SHAPES).withProperties(
                fillExtrusionColor(Expression.toColor(Expression.get("color"))),
                fillExtrusionBase(0f), fillExtrusionHeight(Expression.get("height")), fillExtrusionOpacity(.82f)))
            ready.addLayer(LineLayer("tilth-parcel-borders", SHAPES).withProperties(lineColor(Expression.toColor(Expression.get("color"))), lineWidth(3.0f)))
            ready.addLayer(SymbolLayer(POINTS, POINTS).withProperties(iconImage(Expression.get("image")),
                iconAllowOverlap(true), iconIgnorePlacement(true)))
            ready.addLayer(CircleLayer(SENSORS, SENSORS).withProperties(circleColor("#fffdf8"),
                circleStrokeColor("#263b2c"), circleStrokeWidth(2f), circleRadius(5f)).apply { minZoom = 15f })
        } else {
            shapeSource.setGeoJson(FeatureCollection.fromFeatures(shapes))
            pointSource.setGeoJson(FeatureCollection.fromFeatures(markers))
            ready.getSourceAs<GeoJsonSource>(SENSORS)?.setGeoJson(FeatureCollection.fromFeatures(sensors))
            ready.getSourceAs<GeoJsonSource>(MOISTURE)?.setGeoJson(FeatureCollection.fromFeatures(heat))
        }
    }
    var turn by remember { mutableIntStateOf(0) }
    var tilted by remember { mutableStateOf(true) }
    val volumeMode = mode == "Mapa 3D"
    LaunchedEffect(style, mode, plots) {
        val ready = style ?: return@LaunchedEffect
        ready.getLayer(VOLUMES)?.setProperties(visibility(if (volumeMode) "visible" else "none"))
        ready.getLayer(MOISTURE)?.setProperties(visibility(if (mode == "Humedad") "visible" else "none"))
        ready.getLayer(SHAPES)?.setProperties(visibility(if (mode == "Parcelas") "visible" else "none"))
        ready.getLayer(POINTS)?.setProperties(visibility(if (volumeMode) "none" else "visible"))
    }
    val tilt = if (volumeMode && tilted) 57.0 else 0.0
    val bearing = if (volumeMode) (340.0 + turn * 45.0) % 360 else 0.0
    LaunchedEffect(map, tilt, bearing) {
        val controller = map ?: return@LaunchedEffect
        val camera = controller.cameraPosition
        val target = CameraPosition.Builder(camera).tilt(tilt).bearing(bearing).build()
        if (ValueAnimator.areAnimatorsEnabled()) controller.animateCamera(CameraUpdateFactory.newCameraPosition(target), 350)
        else controller.moveCamera(CameraUpdateFactory.newCameraPosition(target))
    }
    if (volumeMode) Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton(onClick = { turn++ }) { Text("Girar") }
        FilterChip(selected = tilted, onClick = { tilted = !tilted }, label = { Text("Inclinado") })
    }
    if (mode == "Humedad") Text("Marrón: seco · Azul: húmedo · Valores estimados entre sensores", color = InkMuted)
    if (volumeMode) Text("Altura: humedad del suelo · Color: estado", color = InkMuted)
    val selected = plots.firstOrNull { it.id == selectedId }
    val points = if (selected == null) plots.flatMap { it.outline.ifEmpty { listOf(it.center) } }.distinct()
        else selected.outline.ifEmpty { listOf(selected.center) }.distinct()
    LaunchedEffect(map, points, selectedId, recenter) {
        val controller = map ?: return@LaunchedEffect
        view.doOnLayout {
            if (!view.isAttachedToWindow || points.isEmpty()) return@doOnLayout
            val fallback = CameraPosition.Builder()
                .target(selected?.center ?: points.first()).zoom(16.0).tilt(tilt).bearing(bearing).build()
            val fit = if (points.size == 1) null else runCatching {
                val bounds = LatLngBounds.Builder().includes(points).build()
                controller.getCameraForLatLngBounds(bounds, intArrayOf(44, 44, 44, 44), bearing, tilt)
            }.getOrNull()
            val camera = CameraUpdateFactory.newCameraPosition(fit ?: fallback)
            if (recenter > 0 && ValueAnimator.areAnimatorsEnabled()) controller.animateCamera(camera, 420)
            else controller.moveCamera(camera)
        }
    }

    AndroidView(factory = { view }, modifier = Modifier.fillMaxWidth().height(325.dp).clip(FieldShape))
    Text(
        if (!online || failed) "Contornos guardados. Con Internet se carga el fondo del mapa."
        else if (volumeMode) "Toca un volumen para abrir la ficha."
        else "Acerca el mapa para ver la posición de cada sensor.",
        style = MaterialTheme.typography.labelMedium, color = InkMuted,
    )
    if (online && !failed) BasemapAttribution(basemap)
}


private data class MoisturePoint(val point: LatLng, val moisture: Double)

private fun moistureFeatures(plots: List<Plot>): List<Feature> = plots.flatMap { plot ->
    if (plot.outline.size < 3) return@flatMap emptyList()
    val samples = plot.sensors.mapNotNull { sensor ->
        if (sensor.string("type") != "humedad_suelo" || sensor.optBoolean("stale")) return@mapNotNull null
        val point = coordinates(sensor.optDouble("lat"), sensor.optDouble("lon")) ?: return@mapNotNull null
        val value = sensor.optDouble("value").takeIf(Double::isFinite) ?: return@mapNotNull null
        MoisturePoint(point, value)
    }
    if (samples.size < 2) {
        val moisture = samples.firstOrNull()?.moisture ?: plot.moisture ?: return@flatMap emptyList()
        return@flatMap listOf(Polygon.fromLngLats(listOf((plot.outline + plot.outline.first()).map {
            Point.fromLngLat(it.longitude, it.latitude)
        })).let { Feature.fromGeometry(it).apply { addNumberProperty("parcel", plot.id); addStringProperty("color", moistureColor(moisture)) } })
    }
    val n = 12
    val minX = plot.outline.minOf { it.longitude }
    val minY = plot.outline.minOf { it.latitude }
    val dx = (plot.outline.maxOf { it.longitude } - minX) / n
    val dy = (plot.outline.maxOf { it.latitude } - minY) / n
    val correction = kotlin.math.cos(Math.toRadians(plot.center.latitude))
    buildList {
        for (row in 0 until n) for (col in 0 until n) {
            val x = minX + dx * col
            val y = minY + dy * row
            val center = LatLng(y + dy / 2, x + dx / 2)
            if (!inside(center, plot.outline)) continue
            var weight = 0.0
            var estimate = 0.0
            for ((point, moisture) in samples) {
                val a = (point.longitude - center.longitude) * correction
                val b = point.latitude - center.latitude
                val w = 1 / (a * a + b * b).coerceAtLeast(1e-14)
                weight += w
                estimate += moisture * w
            }
            val ring = listOf(Point.fromLngLat(x, y), Point.fromLngLat(x + dx, y),
                Point.fromLngLat(x + dx, y + dy), Point.fromLngLat(x, y + dy), Point.fromLngLat(x, y))
            add(Feature.fromGeometry(Polygon.fromLngLats(listOf(ring))).apply {
                addNumberProperty("parcel", plot.id)
                addStringProperty("color", moistureColor(estimate / weight))
            })
        }
    }
}

private fun inside(point: LatLng, outline: List<LatLng>): Boolean {
    var inside = false
    for (i in outline.indices) {
        val a = outline[i]
        val b = outline[(i + 1) % outline.size]
        if ((a.latitude > point.latitude) != (b.latitude > point.latitude) &&
            point.longitude < a.longitude + (b.longitude - a.longitude) *
            (point.latitude - a.latitude) / (b.latitude - a.latitude)) inside = !inside
    }
    return inside
}
