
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
import org.maplibre.android.style.layers.LineLayer
import org.maplibre.android.style.layers.PropertyFactory.*
import org.maplibre.android.style.sources.GeoJsonSource
import org.maplibre.geojson.Feature
import org.maplibre.geojson.FeatureCollection
import org.maplibre.geojson.Point
import org.maplibre.geojson.Polygon

private const val SHAPES = "tilth-parcels"
private const val POINTS = "tilth-centers"

private data class Plot(val id: Int, val center: LatLng, val outline: List<LatLng>, val sensorCount: Int)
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

private fun plot(parcel: JSONObject, sensorCount: Int): Plot? {
    val poly = parcel.optJSONArray("polygon")
    val outline = (0 until (poly?.length() ?: 0)).mapNotNull { index ->
        poly?.optJSONArray(index)?.let { coordinates(it.optDouble(0), it.optDouble(1)) }
    }.takeIf { it.size >= 3 }.orEmpty()
    val center = coordinates(parcel.optDouble("lat"), parcel.optDouble("lon"))
        ?: outline.takeIf { it.isNotEmpty() }?.let { LatLng(it.map { point -> point.latitude }.average(), it.map { point -> point.longitude }.average()) }
        ?: return null
    return Plot(parcel.optInt("id"), center, outline, sensorCount)
}

@Composable
internal fun ParcelsMapSection(
    api: TilthApi?, parcels: List<JSONObject>, offline: Boolean, basemap: Basemap,
    chooseBasemap: (Basemap) -> Unit, selectedId: Int?, select: (Int?) -> Unit, open: (Int) -> Unit,
) {
    var legacyBoundaries by remember { mutableStateOf(emptyMap<Int, JSONObject>()) }
    val missing = parcels.filterNot { it.has("polygon") }.map { it.optInt("id") }.toSet()
    LaunchedEffect(missing, offline) {
        if (api == null || offline || missing.isEmpty()) return@LaunchedEffect
        try {
            legacyBoundaries = (api.request("/parcels") as JSONArray).objects()
                .filter { it.optInt("id") in missing }.associateBy { it.optInt("id") }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            // The dashboard still has the parcel locations on older servers.
        }
    }
    val plots = remember(parcels, legacyBoundaries) {
        parcels.mapNotNull { item ->
            plot(legacyBoundaries[item.optInt("id")] ?: item, item.objects("sensors").size)
        }
    }
    val located = plots.mapTo(mutableSetOf()) { it.id }
    PanelHeading("Mapa de parcelas")
    if (plots.isEmpty()) {
        Text("Las parcelas con ubicación aparecerán en el mapa.", color = InkMuted)
    } else {
        BasemapPicker(basemap, chooseBasemap)
        var expanded by remember { mutableStateOf(false) }
        var recenter by remember { mutableIntStateOf(0) }
        val selected = parcels.firstOrNull { it.optInt("id") == selectedId && selectedId in located }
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
                for (parcel in parcels.filter { it.optInt("id") in located }) {
                    DropdownMenuItem(text = { Text(parcel.string("name")) }, onClick = { focusParcel(parcel.optInt("id")) })
                }
            }
        }
        ParcelOverview(plots, basemap, selected?.optInt("id"), recenter, open)
    }
    if (parcels.isNotEmpty()) {
        Text("Parcelas y sensores", style = MaterialTheme.typography.titleLarge)
        for (parcel in parcels) {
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
                    }
                    Icon(androidx.compose.ui.res.painterResource(R.drawable.nav_chevron), null, tint = Forest)
                }
            }
        }
    }
}

@Composable
private fun ParcelOverview(
    plots: List<Plot>, basemap: Basemap, selectedId: Int?, recenter: Int, open: (Int) -> Unit,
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
                    val parcel = ready.queryRenderedFeatures(point, POINTS, SHAPES)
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
            Feature.fromGeometry(Polygon.fromLngLats(listOf(vertices))).apply { addNumberProperty("parcel", parcel.id) }
        }
        val markers = plots.map { parcel ->
            val image = markerId(parcel.sensorCount)
            if (ready.getImage(image) == null) ready.addImage(image, markerImage(parcel.sensorCount))
            Feature.fromGeometry(Point.fromLngLat(parcel.center.longitude, parcel.center.latitude)).apply {
                addNumberProperty("parcel", parcel.id)
                addStringProperty("image", image)
            }
        }
        val shapeSource = ready.getSourceAs<GeoJsonSource>(SHAPES)
        val pointSource = ready.getSourceAs<GeoJsonSource>(POINTS)
        if (shapeSource == null || pointSource == null) {
            ready.addSource(GeoJsonSource(SHAPES, FeatureCollection.fromFeatures(shapes)))
            ready.addSource(GeoJsonSource(POINTS, FeatureCollection.fromFeatures(markers)))
            ready.addLayer(FillLayer(SHAPES, SHAPES).withProperties(fillColor("#7ea168"), fillOpacity(.48f)))
            ready.addLayer(LineLayer("tilth-parcel-borders", SHAPES).withProperties(lineColor("#456841"), lineWidth(2.5f)))
            ready.addLayer(SymbolLayer(POINTS, POINTS).withProperties(iconImage(Expression.get("image")),
                iconAllowOverlap(true), iconIgnorePlacement(true)))
        } else {
            shapeSource.setGeoJson(FeatureCollection.fromFeatures(shapes))
            pointSource.setGeoJson(FeatureCollection.fromFeatures(markers))
        }
    }
    val selected = plots.firstOrNull { it.id == selectedId }
    val points = if (selected == null) plots.flatMap { it.outline.ifEmpty { listOf(it.center) } }.distinct()
        else selected.outline.ifEmpty { listOf(selected.center) }.distinct()
    LaunchedEffect(map, points, selectedId, recenter) {
        val controller = map ?: return@LaunchedEffect
        view.doOnLayout {
            if (!view.isAttachedToWindow || points.isEmpty()) return@doOnLayout
            val zoom = CameraUpdateFactory.newLatLngZoom(selected?.center ?: points.first(), 16.0)
            val camera = if (points.size == 1) zoom else runCatching {
                CameraUpdateFactory.newLatLngBounds(LatLngBounds.Builder().includes(points).build(), 44)
            }.getOrDefault(zoom)
            if (recenter > 0 && ValueAnimator.areAnimatorsEnabled()) controller.animateCamera(camera, 420)
            else controller.moveCamera(camera)
        }
    }

    AndroidView(factory = { view }, modifier = Modifier.fillMaxWidth().height(325.dp).clip(FieldShape))
    Text(
        if (!online || failed) "Contornos guardados. Con Internet se carga el fondo del mapa."
        else "Cada número indica cuántos sensores hay en la parcela.",
        style = MaterialTheme.typography.labelMedium, color = InkMuted,
    )
    if (online && !failed) BasemapAttribution(basemap)
}
