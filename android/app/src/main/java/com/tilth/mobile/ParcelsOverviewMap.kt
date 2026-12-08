
package com.tilth.mobile

import android.content.Context
import android.graphics.Path
import android.graphics.Color as AndroidColor
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Typeface
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.clickable
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.view.doOnLayout
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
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
import org.maplibre.geojson.LineString
import org.maplibre.geojson.Point
import org.maplibre.geojson.Polygon

private const val SHAPES = "tilth-parcels"
private const val POINTS = "tilth-centers"

private const val SENSORS = "tilth-sensors"
private const val VOLUMES = "tilth-volumes"
private const val MOISTURE = "tilth-moisture"
private const val FOCUS_OUTLINE = "tilth-focus-outline"
private data class Plot(
    val id: Int, val center: LatLng, val outline: List<LatLng>, val sensorCount: Int, val level: Int,
    val moisture: Double?, val sensors: List<JSONObject>, val zone: String,
)

private fun moistureColor(value: Double): String = when {
    value < 20 -> "#a1673a"
    value < 35 -> "#d9c26a"
    value < 60 -> "#5fb0d6"
    else -> "#1f5fae"
}
private val ZoneColors = listOf(
    "Azul" to "#235a92", "Violeta" to "#734a9c", "Verde" to "#326650",
    "Naranja" to "#9a482b", "Turquesa" to "#186872", "Rosa" to "#a64169",
    "Gris" to "#4d5e75",
)

private fun markerId(count: Int, fill: String, state: Int) = "tilth-pin-$fill-$state-" + countLabel(count)

private fun markerImage(count: Int, fill: String, state: Int): Bitmap {
    val bitmap = Bitmap.createBitmap(44, 54, Bitmap.Config.ARGB_8888)
    val canvas = Canvas(bitmap)
    val paint = Paint(Paint.ANTI_ALIAS_FLAG)
    val pin = Path().apply {
        moveTo(22f, 51f)
        cubicTo(18f, 44f, 3f, 34f, 3f, 22f)
        cubicTo(3f, -3f, 41f, -3f, 41f, 22f)
        cubicTo(41f, 34f, 26f, 44f, 22f, 51f)
        close()
    }
    paint.color = AndroidColor.parseColor(fill)
    canvas.drawPath(pin, paint)
    paint.color = 0xFFFFFDF4.toInt()
    paint.style = Paint.Style.STROKE
    paint.strokeWidth = 2.5f
    canvas.drawPath(pin, paint)
    paint.style = Paint.Style.FILL
    paint.color = 0xFFFFFFFF.toInt()
    paint.typeface = Typeface.create("sans-serif", Typeface.BOLD)
    paint.textAlign = Paint.Align.CENTER
    paint.textSize = if (count < 10) 16f else 12f
    canvas.drawText(countLabel(count), 22f, 18f - (paint.ascent() + paint.descent()) / 2, paint)
    canvas.drawCircle(22f, 31f, 4.5f, paint)
    paint.color = AndroidColor.parseColor(boundaryColor(state))
    canvas.drawCircle(22f, 31f, 3f, paint)
    return bitmap
}

private fun pinStateColor(level: Int): String = when (level) {
    3 -> "#923b2c"
    2 -> "#795318"
    1 -> "#376242"
    else -> "#455c70"
}

private fun coordinates(lat: Double, lon: Double): LatLng? =
    if (lat.isFinite() && lon.isFinite() && lat in -90.0..90.0 && lon in -180.0..180.0) LatLng(lat, lon) else null

private fun plot(parcel: JSONObject, sensorCount: Int, level: Int, zone: String = ""): Plot? {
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
    return Plot(parcel.optInt("id"), center, outline, sensorCount, level, moisture, sensors, zone)
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
internal fun ParcelsMapSection(
    api: TilthApi?, parcels: List<JSONObject>, alerts: List<JSONObject>, offline: Boolean, basemap: Basemap,
    chooseBasemap: (Basemap) -> Unit, selectedId: Int?, select: (Int?) -> Unit,
    level: Int?, selectLevel: (Int?) -> Unit, crop: String?, selectCrop: (String?) -> Unit, open: (Int) -> Unit,
    canPlaceSensors: Boolean, submit: Submit, create: (() -> Unit)?,
    createdId: Int?, consumeCreated: () -> Unit, photoMotion: @Composable (Modifier, Int) -> Modifier,
    requestedSensor: String?, clearSensor: () -> Unit, openSensors: () -> Unit,
    dark: Boolean, changeTheme: () -> Unit, pinPreferenceKey: String,
) {
    var mapVersion by remember { mutableIntStateOf(0) }
    var mode by rememberSaveable { mutableStateOf("Parcelas") }
    var turn by rememberSaveable { mutableIntStateOf(0) }
    var tilted by rememberSaveable { mutableStateOf(true) }
    var sigpac by rememberSaveable { mutableStateOf(false) }
    var sheet by remember { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    var searchActive by remember { mutableStateOf(false) }
    var siteFilter by rememberSaveable { mutableStateOf<String?>(null) }
    val context = LocalContext.current
    val pins = remember(context, pinPreferenceKey) {
        context.getSharedPreferences("tilth_map_pins", Context.MODE_PRIVATE)
    }
    var colorByZone by remember { mutableStateOf(pins.getBoolean("$pinPreferenceKey-mode", false)) }
    var colorOverrides by remember {
        val raw = pins.getString("$pinPreferenceKey-zones", "{}") ?: "{}"
        mutableStateOf(runCatching { JSONObject(raw) }.getOrElse { JSONObject() })
    }
    var zoneFilter by rememberSaveable { mutableStateOf<String?>(null) }
    val zones = parcels.groupBy { placeKey(it.string("zone")) }
        .mapValues { (_, rows) -> rows.first().string("zone").ifBlank { "Sin zona" } }
        .toList().sortedBy { placeKey(it.second) }
    val chosenZone = zoneFilter?.takeIf { key -> zones.any { it.first == key } }
    var editZone by rememberSaveable { mutableStateOf<String?>(null) }
    val editing = editZone?.takeIf { key -> zones.any { it.first == key } } ?: zones.firstOrNull()?.first
    val palette = remember(zones, colorOverrides) {
        zones.mapIndexed { index, (key, _) ->
            val custom = colorOverrides.optString(key)
            key to (ZoneColors.firstOrNull { it.second == custom } ?: ZoneColors[index % ZoneColors.size])
        }.toMap()
    }
    val markerColors = if (colorByZone) palette.mapValues { it.value.second } else emptyMap()
    val focusManager = LocalFocusManager.current
    var recenter by remember { mutableIntStateOf(0) }
    var previewId by rememberSaveable { mutableStateOf<Int?>(null) }
    var inspectedSensor by rememberSaveable { mutableStateOf<String?>(null) }
    var confirmationId by rememberSaveable { mutableStateOf<Int?>(null) }
    var incidentsOnly by rememberSaveable { mutableStateOf(false) }
    var placing by remember { mutableStateOf<JSONObject?>(null) }
    var pendingExpanded by rememberSaveable { mutableStateOf(false) }
    var sensorToMove by remember { mutableStateOf<JSONObject?>(null) }
    var mapData by remember { mutableStateOf(emptyMap<Int, JSONObject>()) }
    val ids = parcels.map { it.optInt("id") }.toSet()
    LaunchedEffect(api, ids, offline, mapVersion) {
        if (api == null || offline || ids.isEmpty()) return@LaunchedEffect
        while (isActive) {
            val rows = try {
                (api.request("/map") as JSONObject).objects("parcels")
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                try { (api.request("/parcels") as JSONArray).objects() }
                catch (cancelled: CancellationException) { throw cancelled }
                catch (_: Exception) { null }
            }
            if (rows != null) mapData = rows.filter { it.optInt("id") in ids }.associateBy { it.optInt("id") }
            delay(15_000)
        }
    }
    val status = parcels.associate { it.optInt("id") to parcelStatus(it, alerts) }
    val incidentParcels = alerts.map { it.optInt("parcel_id") }.toSet()
    val incidentSensors = alerts.map { it.string("sensor_id") }.filter(String::isNotBlank).toSet()
    val filtered = parcels.filter {
        val id = it.optInt("id")
        id == createdId || (requestedSensor != null && id == selectedId) ||
            (!incidentsOnly || id in incidentParcels) &&
            (level == null || status[id]?.first == level) && (crop == null || it.string("crop") == crop) &&
            (siteFilter == null || parcelMapSites(it).any { value -> placeKey(value) == siteFilter }) &&
            (chosenZone == null || placeKey(it.string("zone")) == chosenZone)
    }
    val plots = remember(filtered, mapData, status) {
        filtered.mapNotNull { item ->
            val id = item.optInt("id")
            plot(mapData[id] ?: item, item.objects("sensors").size, status.getValue(id).first, placeKey(item.string("zone")))
        }
    }
    val located = plots.mapTo(mutableSetOf()) { it.id }
    val selected = filtered.firstOrNull { it.optInt("id") == selectedId && selectedId in located }
    val preview = filtered.firstOrNull { it.optInt("id") == previewId }
    val mappedSensor = plots.firstOrNull { it.id == selectedId }?.sensors
        ?.firstOrNull { it.string("id") == requestedSensor }
    val sensorPoint = mappedSensor?.let { coordinates(it.optDouble("lat"), it.optDouble("lon")) }
    BackHandler(preview != null || searchActive) {
        if (searchActive) focusManager.clearFocus()
        else { previewId = null; confirmationId = null; clearSensor() }
    }
    fun focus(id: Int, sensor: String? = null) {
        if (confirmationId != id) confirmationId = null
        select(id)
        previewId = id
        inspectedSensor = sensor
        recenter++
    }
    LaunchedEffect(createdId, createdId in located) {
        val id = createdId?.takeIf { it in located } ?: return@LaunchedEffect
        incidentsOnly = false
        zoneFilter = null
        mode = "Parcelas"
        confirmationId = id
        focus(id)
        consumeCreated()
    }
    LaunchedEffect(requestedSensor, selectedId) {
        if (requestedSensor == null || selectedId == null) return@LaunchedEffect
        incidentsOnly = false
        zoneFilter = null
        mode = "Parcelas"
        previewId = selectedId
        inspectedSensor = null
        confirmationId = null
        recenter++
    }
    BoxWithConstraints(Modifier.fillMaxSize().imePadding()) {
        val density = LocalDensity.current
        val suggestionHeight = maxHeight * .45f
        var toolbarHeight by remember { mutableIntStateOf(0) }
        var actionRowHeight by remember { mutableIntStateOf(0) }
        var attributionHeight by remember { mutableIntStateOf(0) }
        var footerHeight by remember { mutableIntStateOf(0) }
        val previewHeight = with(density) {
            minOf(maxHeight * .42f, (maxHeight - (toolbarHeight + attributionHeight).toDp() - 12.dp).coerceAtLeast(0.dp))
        }
        ParcelOverview(plots, basemap, selected?.optInt("id"), recenter, mode, preview != null,
            incidentSensors, requestedSensor ?: inspectedSensor, sensorPoint, sigpac && mode != "Mapa 3D",
            markerColors, turn, tilted, toolbarHeight, footerHeight, { attributionHeight = it },
            Modifier.matchParentSize()) { id, sensor ->
            if (searchActive) focusManager.clearFocus()
            else if (mode == "Mapa 3D") open(id) else focus(id, sensor)
        }

        Column(Modifier.align(Alignment.TopStart).widthIn(max = 480.dp).fillMaxWidth()
            .onSizeChanged { toolbarHeight = it.height }.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = query, onValueChange = { query = it.take(100) },
                    singleLine = true, shape = FieldRounded,
                    placeholder = { Text("Buscar parcela", maxLines = 1, overflow = TextOverflow.Ellipsis) },
                    colors = OutlinedTextFieldDefaults.colors(focusedContainerColor = FieldPaper, unfocusedContainerColor = FieldPaper),
                    leadingIcon = { Icon(androidx.compose.ui.res.painterResource(R.drawable.nav_search), null) },
                    trailingIcon = if (query.isBlank()) null else ({
                        IconButton(onClick = {
                            query = ""; siteFilter = null; zoneFilter = null; selectCrop(null); select(null)
                            previewId = null; confirmationId = null; recenter++
                        }, modifier = Modifier.semantics { contentDescription = "Limpiar búsqueda" }) {
                            Text("×", style = MaterialTheme.typography.titleLarge)
                        }
                    }),
                    modifier = Modifier.weight(1f).onFocusChanged { searchActive = it.isFocused }
                        .semantics { contentDescription = "Buscar parcela" },
                )
                Surface(shape = FieldRounded, color = FieldPaper, shadowElevation = 2.dp) {
                    ThemeButton(dark, changeTheme)
                }
            }

            Box(Modifier.fillMaxWidth()) {
                MapToolbarActions(
                    incidentParcels.size, incidentsOnly,
                    Modifier.onSizeChanged { actionRowHeight = it.height },
                    layers = { focusManager.clearFocus(); sheet = "layers" },
                    incidents = {
                        focusManager.clearFocus()
                        incidentsOnly = !incidentsOnly
                        if (incidentsOnly) {
                            mode = "Parcelas"
                            selectLevel(null)
                            selectCrop(null)
                        }
                        select(null)
                        previewId = null
                        confirmationId = null
                        recenter++
                    },
                    sensors = { focusManager.clearFocus(); openSensors() },
                )

                if (searchActive) {
                    val rowHeight = with(density) { actionRowHeight.toDp() }
                    MapSuggestions(
                        parcels, query, Modifier.heightIn(min = rowHeight, max = maxOf(rowHeight, suggestionHeight)),
                    ) { option ->
                        focusManager.clearFocus()
                        query = option.label
                        zoneFilter = null
                        incidentsOnly = false
                        selectLevel(null)
                        selectCrop(option.crop)
                        siteFilter = option.site
                        select(null)
                        previewId = null
                        confirmationId = null
                        val id = option.parcelId
                        if (id == null) recenter++
                        else {
                            val parcel = parcels.firstOrNull { it.optInt("id") == id }
                            if (parcel != null && plot(mapData[id] ?: parcel, parcel.objects("sensors").size, 0) != null) focus(id)
                            else open(id)
                        }
                    }
                }
            }
            if (!searchActive && plots.isEmpty()) Surface(shape = FieldRounded, color = FieldPaper) {
                Text(
                    if (incidentsOnly) "No hay incidencias activas con ubicación."
                    else if (parcels.isEmpty()) "Añade una parcela para verla en el mapa."
                    else "No hay parcelas con ubicación para estos filtros.",
                    Modifier.padding(horizontal = 12.dp, vertical = 7.dp), color = InkMuted,
                )
            }
        }

        Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth()
            .padding(bottom = with(density) { attributionHeight.toDp() })
            .onSizeChanged { footerHeight = it.height }
            .padding(horizontal = 12.dp, vertical = 5.dp),
            verticalArrangement = Arrangement.spacedBy(5.dp)) {
            if (!searchActive && preview == null) {
                if (mode == "Humedad") Surface(shape = FieldRounded, color = FieldPaper) {
                    Text("Marrón · seco    Azul · húmedo", Modifier.padding(8.dp),
                        style = MaterialTheme.typography.labelMedium, color = Forest)
                }
                if (create != null) FieldAction(onClick = create) { Text("+  Nueva parcela") }
            }
            AnimatedVisibility(
                visible = preview != null && !searchActive,
                modifier = Modifier.fillMaxWidth().heightIn(max = previewHeight).clipToBounds(),
                enter = slideInVertically(tween(540, delayMillis = 180, easing = TilthEase)) { it } + fadeIn(tween(350, 180)),
                exit = slideOutVertically(tween(350, easing = TilthEase)) { it } + fadeOut(tween(210)),
            ) {
                AnimatedContent(preview, contentKey = { it?.optInt("id") }, transitionSpec = { screenMotion(1, vertical = true) },
                    label = "Ficha de parcela en el mapa") { item ->
                    if (item != null) {
                        val id = item.optInt("id")
                        val notice = alerts.filter { it.optInt("parcel_id") == id }.maxByOrNull { it.string("timestamp") }
                        val sensorId = requestedSensor ?: inspectedSensor ?: notice?.string("sensor_id")
                        val sensor = item.objects("sensors").firstOrNull { it.string("id") == sensorId }
                        MapParcelPreview(
                            api, item, status[id], notice?.string("title")?.takeIf(String::isNotBlank),
                            sensor, requestedSensor != null && sensorPoint == null, id == confirmationId, photoMotion,
                            dismiss = { previewId = null; confirmationId = null; clearSensor() },
                            open = { open(id) },
                            placeSensors = if (canPlaceSensors && !offline && item.objects("sensors").isNotEmpty())
                                ({ placing = item; previewId = null; confirmationId = null }) else null,
                        )
                    }
                }
            }
        }
    }
    val pending = plots.flatMap { plot ->
        val item = parcels.firstOrNull { it.optInt("id") == plot.id }
        plot.sensors.filter { coordinates(it.optDouble("lat"), it.optDouble("lon")) == null }
            .mapNotNull { sensor -> item?.let { it to sensor } }
    }
    if (sheet.isNotEmpty()) ModalBottomSheet(onDismissRequest = { sheet = "" }, containerColor = FieldPaper) {
        if (sheet == "layers") {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 22.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                PanelHeading("Capas del mapa")
                FieldAction(onClick = {
                    query = ""; siteFilter = null; zoneFilter = null; selectCrop(null); selectLevel(null); incidentsOnly = false
                    select(null); previewId = null; confirmationId = null; recenter++; sheet = ""
                }, enabled = parcels.isNotEmpty()) { Text("Encuadrar todas") }
                FieldAction(onClick = { sheet = "zones" }, enabled = zones.isNotEmpty()) { Text("Zonas y colores") }
                BasemapPicker(basemap, chooseBasemap)
                FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp),
                    verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    for ((value, label) in listOf("Parcelas" to "Mapa", "Humedad" to "Humedad", "Mapa 3D" to "3D")) {
                        FieldFilter(mode == value, {
                            mode = value
                            if (value == "Mapa 3D") chooseBasemap(Basemap.Satellite)
                        }, label = { Text(label) })
                    }
                }
                if (mode == "Mapa 3D") {
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(7.dp),
                        verticalArrangement = Arrangement.spacedBy(5.dp)) {
                        FieldAction(onClick = { turn = (turn + 1) % 8; sheet = "" }) { Text("Girar") }
                        FieldFilter(tilted, { tilted = !tilted; sheet = "" }, label = { Text("Inclinado") })
                    }
                } else {
                    FieldFilter(selected = sigpac, onClick = { sigpac = !sigpac },
                        label = { Text("Lindes SIGPAC") }, modifier = Modifier.heightIn(min = 48.dp))
                    if (sigpac) Text("Acerca el mapa para ver los recintos. Fuente: SIGPAC © FEGA.",
                        color = InkMuted, style = MaterialTheme.typography.bodySmall)
                }
                if (canPlaceSensors) {
                    FieldAction(onClick = { pendingExpanded = !pendingExpanded }, enabled = pending.isNotEmpty()) {
                        Text(if (pendingExpanded) "Ocultar sensores pendientes" else "Sensores sin colocar · ${pending.size}")
                    }
                    if (pendingExpanded) LazyColumn(Modifier.heightIn(max = 200.dp)) {
                        items(pending) { (item, sensor) ->
                            TextButton(onClick = {
                                focus(item.optInt("id"))
                                placing = item
                                sensorToMove = sensor
                                sheet = ""
                            }, enabled = !offline) {
                                Text("${item.string("name")} · ${sensorLabel(sensor.string("type"))}")
                            }
                        }
                    }
                }
                val crops = parcels.map { it.string("crop") }.filter(String::isNotEmpty).distinct().sortedBy(::cropName)
                MapFilter(level?.let(::statusFilterLabel) ?: "Todos los estados",
                    listOf("Todos los estados" to null) + listOf(3, 2, 1, 0).map { statusFilterLabel(it) to it },
                    { selectLevel(it); previewId = null; confirmationId = null; recenter++ }, Modifier.fillMaxWidth())
                MapFilter(crop?.let(::cropName) ?: "Todos los cultivos",
                    listOf("Todos los cultivos" to null) + crops.map { cropName(it) to it },
                    { selectCrop(it); previewId = null; confirmationId = null; recenter++ }, Modifier.fillMaxWidth())
            }
        } else if (sheet == "zones") {
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 20.dp).padding(bottom = 22.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)) {
                PanelHeading("Zonas y colores")
                MapFilter(if (colorByZone) "Color por zona" else "Color por estado",
                    listOf("Color por estado" to false, "Color por zona" to true), { selected ->
                        colorByZone = selected
                        pins.edit().putBoolean("$pinPreferenceKey-mode", selected).apply()
                    }, Modifier.fillMaxWidth())
                MapFilter(zones.toMap()[chosenZone] ?: "Todas las zonas",
                    listOf("Todas las zonas" to null) + zones.map { (key, label) -> label to key }, { key ->
                        zoneFilter = key; siteFilter = null; query = ""; incidentsOnly = false
                        selectLevel(null); selectCrop(null); select(null)
                        previewId = null; confirmationId = null; recenter++; sheet = ""
                    }, Modifier.fillMaxWidth())
                if (editing != null) {
                    MapFilter("Editar color de " + zones.toMap()[editing], zones.map { (key, label) -> label to key },
                        { editZone = it }, Modifier.fillMaxWidth())
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        val (label, hex) = palette.getValue(editing)
                        Surface(Modifier.size(28.dp), shape = FieldRounded, color = Color(AndroidColor.parseColor(hex))) {}
                        MapFilter(label, listOf("Automático" to "") + ZoneColors, { color ->
                            val updated = JSONObject(colorOverrides.toString())
                            if (color.isEmpty()) updated.remove(editing) else updated.put(editing, color)
                            colorOverrides = updated
                            colorByZone = true
                            pins.edit().putString("$pinPreferenceKey-zones", updated.toString())
                                .putBoolean("$pinPreferenceKey-mode", true).apply()
                        }, Modifier.weight(1f))
                    }
                }
                Text("El punto de cada chincheta indica el estado de la parcela.", color = InkMuted)
                FieldAction(onClick = { sheet = "layers" }) { Text("Volver a capas") }
            }
        }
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

}

@Composable
private fun MapToolbarActions(
    count: Int, incidentsOnly: Boolean, modifier: Modifier, layers: () -> Unit, incidents: () -> Unit, sensors: () -> Unit,
) {
    BoxWithConstraints(modifier.fillMaxWidth()) {
        val density = LocalDensity.current
        val measurer = rememberTextMeasurer()
        val style = MaterialTheme.typography.labelMedium
        val fullLabel = "Incidencias · $count"
        val compactLabel = "Incidencias"
        val spacing = 6.dp
        fun rowWidth(incidentLabel: String, padding: Dp): Int =
            listOf("Capas", incidentLabel, "Sensores").sumOf { label ->
                val width = measurer.measure(label, style = style, maxLines = 1).size.width
                maxOf(width + with(density) { (padding * 2).roundToPx() }, with(density) { 48.dp.roundToPx() })
            } + with(density) { (spacing * 2).roundToPx() }
        val available = constraints.maxWidth
        val padding = if (rowWidth(fullLabel, 13.dp) <= available) 13.dp else 5.dp
        val label = if (rowWidth(fullLabel, padding) <= available) fullLabel else compactLabel
        Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(spacing)) {
            for ((text, action) in listOf("Capas" to layers, label to incidents, "Sensores" to sensors)) {
                val isIncident = text == label
                Surface(
                    selected = isIncident && incidentsOnly, onClick = action, shape = FieldRounded,
                    color = if (isIncident && incidentsOnly) LeafTint else FieldPaper,
                    contentColor = Forest,
                    modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                        .then(if (isIncident && label == compactLabel) Modifier.semantics {
                            contentDescription = "$count incidencias"
                        } else Modifier),
                ) {
                    Box(Modifier.padding(horizontal = padding, vertical = 8.dp), contentAlignment = Alignment.Center) {
                        Text(text, style = style, maxLines = 1)
                    }
                }
            }
        }
    }
}

@Composable
private fun MapParcelPreview(
    api: TilthApi?, parcel: JSONObject, status: Pair<Int, String>?, notice: String?,
    sensor: JSONObject?, unplaced: Boolean, created: Boolean,
    photoMotion: @Composable (Modifier, Int) -> Modifier,
    dismiss: () -> Unit, open: () -> Unit, placeSensors: (() -> Unit)?,
) {
    val moisture = parcel.objects("sensors").firstOrNull {
        it.string("type") == "humedad_suelo" && !it.optBoolean("stale")
    }?.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite)
    Surface(color = FieldPaper, shape = FieldShape, shadowElevation = 9.dp) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                ParcelPhoto(api, parcel, photoMotion(Modifier.size(76.dp), parcel.optInt("id")).clip(FieldShape))
                Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                    if (created) Text("Parcela creada", color = Forest, style = MaterialTheme.typography.labelLarge)
                    Text(parcel.string("name"), style = MaterialTheme.typography.titleLarge)
                    ParcelMetadata(parcel)
                    if (moisture != null) Text("${displayNumber(moisture)} % de humedad", color = Forest,
                        style = MaterialTheme.typography.labelMedium)
                    if (status != null) StateTag(status.first, notice ?: status.second)
                }
            }
            if (sensor?.optBoolean("stale") == true) {
                val latest = sensor.optJSONObject("last")
                val value = latest?.optDouble("value")?.takeIf(Double::isFinite)
                if (value != null)
                    Text("Última lectura · ${localTime(latest?.string("timestamp").orEmpty())}", color = InkMuted)
            }
            if (unplaced) Text("No hay una posición registrada para este sensor.", color = InkMuted)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween) {
                TextButton(onClick = dismiss) { Text("Cerrar") }
                FieldAction(onClick = open) { Text("Ver ficha") }
            }
            if (placeSensors != null) TextButton(onClick = placeSensors) { Text("Colocar sensores") }
            val readings = parcel.objects("sensors")
            if (readings.isNotEmpty()) Column(
                Modifier.fillMaxWidth(),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                for (reading in readings) {
                    val highlighted = reading.string("id") == sensor?.string("id")
                    val value = reading.optJSONObject("last")?.optDouble("value")?.takeIf(Double::isFinite)
                    val low = reading.optDouble("range_low").takeIf(Double::isFinite)
                    val high = reading.optDouble("range_high").takeIf(Double::isFinite)
                    val unit = reading.string("unit")
                    Surface(color = if (highlighted) LeafTint else FieldBackground, shape = FieldRounded) {
                        Column(Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 6.dp)) {
                            val label = sensorLabel(reading.string("type"))
                            Text(if (value == null) "$label · Sin lectura" else "$label · ${displayNumber(value)} $unit",
                                color = Forest, style = MaterialTheme.typography.labelLarge)
                            if (low != null && high != null) Text("Ideal: ${displayNumber(low)}–${displayNumber(high)} $unit",
                                color = InkMuted, style = MaterialTheme.typography.labelSmall)
                        }
                    }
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
        FieldAction(onClick = { expanded = true }, modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) { Text(label) }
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
    plots: List<Plot>, basemap: Basemap, selectedId: Int?, recenter: Int, mode: String, preview: Boolean,
    incidentSensors: Set<String>, focusedSensor: String?, sensorPoint: LatLng?, sigpac: Boolean,
    markerColors: Map<String, String>, turn: Int, tilted: Boolean, toolbarHeight: Int, footerHeight: Int,
    attributionHeight: (Int) -> Unit, modifier: Modifier, open: (Int, String?) -> Unit,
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
                ready.cameraPosition = CameraPosition.Builder().target(LatLng(36.74, -3.65)).zoom(10.0).build()
                ready.addOnMapClickListener { coordinate ->
                    val point = ready.projection.toScreenLocation(coordinate)
                    val hit = ready.queryRenderedFeatures(point, VOLUMES, SENSORS, POINTS, MOISTURE, SHAPES, "tilth-parcel-borders")
                        .firstOrNull()
                    val parcel = hit?.getNumberProperty("parcel")?.toInt()
                    if (parcel != null) currentOpen(parcel, hit.takeIf { it.hasProperty("sensor") }?.getStringProperty("sensor"))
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
    LaunchedEffect(map, online, basemap, failed, sigpac) {
        style = null
        map?.setStyle(basemapStyle(basemap.takeIf { online && !failed }, sigpac)) { style = it }
    }
    LaunchedEffect(map, style, plots, incidentSensors, focusedSensor, markerColors) {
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
            val fill = markerColors[parcel.zone] ?: pinStateColor(parcel.level)
            val image = markerId(parcel.sensorCount, fill, parcel.level)
            if (ready.getImage(image) == null) ready.addImage(image, markerImage(parcel.sensorCount, fill, parcel.level))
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
                    val id = sensor.string("id")
                    addStringProperty("sensor", id)
                    addStringProperty("markerColor", when {
                        id == focusedSensor -> "#e5f4ab"
                        id in incidentSensors -> "#ef876f"
                        else -> "#fffdf8"
                    })
                    addNumberProperty("markerSize", if (id == focusedSensor || id in incidentSensors) 8 else 5)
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
                iconAllowOverlap(true), iconIgnorePlacement(true), iconAnchor("bottom")))
            ready.addLayer(CircleLayer(SENSORS, SENSORS).withProperties(
                circleColor(Expression.toColor(Expression.get("markerColor"))),
                circleStrokeColor("#263b2c"), circleStrokeWidth(2f),
                circleRadius(Expression.get("markerSize"))).apply { minZoom = 15f })
        } else {
            shapeSource.setGeoJson(FeatureCollection.fromFeatures(shapes))
            pointSource.setGeoJson(FeatureCollection.fromFeatures(markers))
            ready.getSourceAs<GeoJsonSource>(SENSORS)?.setGeoJson(FeatureCollection.fromFeatures(sensors))
            ready.getSourceAs<GeoJsonSource>(MOISTURE)?.setGeoJson(FeatureCollection.fromFeatures(heat))
        }
    }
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
        controller.uiSettings.isRotateGesturesEnabled = volumeMode
        controller.uiSettings.isTiltGesturesEnabled = volumeMode
        val camera = controller.cameraPosition
        val target = CameraPosition.Builder(camera).tilt(tilt).bearing(bearing).build()
        if (motionEnabled()) controller.animateCamera(CameraUpdateFactory.newCameraPosition(target), 350)
        else controller.moveCamera(CameraUpdateFactory.newCameraPosition(target))
    }
    val selected = plots.firstOrNull { it.id == selectedId }
    val outline = selected?.outline.orEmpty()
    LaunchedEffect(style, outline, recenter) {
        val ready = style ?: return@LaunchedEffect
        val empty = FeatureCollection.fromFeatures(emptyList<Feature>())
        val source = ready.getSourceAs<GeoJsonSource>(FOCUS_OUTLINE) ?: GeoJsonSource(FOCUS_OUTLINE, empty).also {
            ready.addSource(it)
            ready.addLayer(LineLayer("$FOCUS_OUTLINE-shadow", FOCUS_OUTLINE).withProperties(
                lineColor("#263b2c"), lineWidth(8f), lineCap("round"), lineJoin("round")))
            ready.addLayer(LineLayer(FOCUS_OUTLINE, FOCUS_OUTLINE).withProperties(
                lineColor("#e5f4ab"), lineWidth(5f), lineCap("round"), lineJoin("round")))
        }
        source.setGeoJson(empty)
        if (outline.size < 3) return@LaunchedEffect
        val vertices = if (outline.first() == outline.last()) outline else outline + outline.first()
        val points = vertices.map { Point.fromLngLat(it.longitude, it.latitude) }
        fun draw(progress: Float) {
            val position = progress * (points.size - 1)
            val end = position.toInt().coerceAtMost(points.lastIndex - 1)
            val fraction = position - end
            val from = points[end]
            val to = points[end + 1]
            val lon = Math.IEEEremainder(to.longitude() - from.longitude(), 360.0)
            val next = Point.fromLngLat(Math.IEEEremainder(from.longitude() + lon * fraction, 360.0),
                from.latitude() + (to.latitude() - from.latitude()) * fraction)
            source.setGeoJson(Feature.fromGeometry(LineString.fromLngLats(points.take(end + 1) + next)))
        }
        if (recenter > 0 && motionEnabled()) {
            delay(170)
            Animatable(0f).animateTo(1f, tween(740, easing = TilthEase)) { draw(value) }
        } else draw(1f)
    }
    val points = if (sensorPoint != null) listOf(sensorPoint)
        else if (selected == null) plots.flatMap { it.outline.ifEmpty { listOf(it.center) } }.distinct()
        else selected.outline.ifEmpty { listOf(selected.center) }.distinct()
    LaunchedEffect(map, points.isNotEmpty(), selectedId, recenter, sensorPoint) {
        val controller = map ?: return@LaunchedEffect
        view.doOnLayout {
            if (!view.isAttachedToWindow || view.width == 0 || view.height == 0 || points.isEmpty()) return@doOnLayout
            val fallback = CameraPosition.Builder()
                .target(sensorPoint ?: selected?.center ?: points.first()).zoom(16.0).tilt(tilt).bearing(bearing).build()
            val fit = if (points.size == 1 && !preview) null else runCatching {
                val fitPoints = if (points.size == 1) {
                    val point = points.first()
                    listOf(LatLng((point.latitude - .0006).coerceAtLeast(-85.0), point.longitude - .0006),
                        LatLng((point.latitude + .0006).coerceAtMost(85.0), point.longitude + .0006))
                } else points
                val bounds = LatLngBounds.Builder().includes(fitPoints).build()
                val dp = view.resources.displayMetrics.density
                val side = (34 * dp).toInt()
                val top = minOf(toolbarHeight + (12 * dp).toInt(), view.height / 3)
                val bottom = minOf(footerHeight + (14 * dp).toInt(), view.height / 2)
                controller.getCameraForLatLngBounds(bounds, intArrayOf(side, top, side, bottom), bearing, tilt)
            }.getOrNull()
            val camera = CameraUpdateFactory.newCameraPosition(fit ?: fallback)
            if (recenter > 0 && motionEnabled()) controller.animateCamera(camera, 680)
            else controller.moveCamera(camera)
        }
    }

    Column(modifier) {
        Box(Modifier.fillMaxWidth().weight(1f)) {
            AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
            val top = with(LocalDensity.current) { toolbarHeight.toDp() }
            val bottom = with(LocalDensity.current) { footerHeight.toDp() }
            BoxWithConstraints(Modifier.fillMaxSize()) {
                if (maxHeight >= top + bottom + 110.dp) {
                    MapZoomControls(map, Modifier.align(Alignment.CenterEnd)
                        .padding(top = top, bottom = bottom, end = 14.dp))
                }
            }
        }
        Surface(color = FieldPaper, modifier = Modifier.fillMaxWidth().onSizeChanged { attributionHeight(it.height) }) {
            if (online && !failed) Column(horizontalAlignment = Alignment.End) {
                if (sigpac) Text("SIGPAC © FEGA", Modifier.padding(horizontal = 10.dp),
                    style = MaterialTheme.typography.labelSmall)
                BasemapAttribution(basemap)
            }
            else Text("Mapa base sin conexión", Modifier.padding(8.dp), style = MaterialTheme.typography.labelMedium)
        }
    }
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

private data class MapSuggestion(val label: String, val category: String,
    val parcelId: Int? = null, val site: String? = null, val crop: String? = null)

private fun parcelMapSites(parcel: JSONObject): List<String> =
    listOf(parcel.string("location"), parcel.string("zone")).filter(String::isNotBlank)

@Composable
private fun MapSuggestions(parcels: List<JSONObject>, query: String, modifier: Modifier, choose: (MapSuggestion) -> Unit) {
    val term = parcelSearchKey(query)
    val options = remember(parcels, term) {
        val places = placeOptions(parcels.flatMap(::parcelMapSites))
        val crops = parcels.map { it.string("crop") }.filter(String::isNotBlank).distinct()
        val byParcel = parcels.map { MapSuggestion(it.string("name"), "Parcela", parcelId = it.optInt("id")) }
        val candidates = byParcel + places.map { MapSuggestion(it, "Sitio", site = placeKey(it)) } +
            crops.map { MapSuggestion(cropName(it), "Cultivo", crop = it) }
        candidates.filter { parcelSearchKey(it.label).contains(term) }
            .sortedByDescending { parcelSearchKey(it.label).startsWith(term) }.take(8)
    }
    Surface(color = FieldPaper, shape = FieldShape, shadowElevation = 5.dp,
        modifier = modifier.fillMaxWidth().pointerInput(Unit) {
            // The results cover the action row even when there are no matches.
            awaitPointerEventScope { while (true) awaitPointerEvent() }
        }) {
        Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())) {
            if (options.isEmpty()) Text("No hay resultados", Modifier.padding(12.dp), color = InkMuted)
            for (option in options) {
                Row(Modifier.fillMaxWidth().clickable { choose(option) }.heightIn(min = 48.dp)
                    .padding(horizontal = 14.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Text(option.label, Modifier.weight(1f), color = Forest)
                    Text(option.category, color = InkMuted, style = MaterialTheme.typography.labelSmall)
                }
            }
        }
    }
}
