
package com.tilth.mobile

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.compose.animation.AnimatedContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONArray
import org.json.JSONObject

private fun decimal(value: String): Double? = value.trim().replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() }
private fun decimalValid(value: String) = value.isBlank() || decimal(value) != null

@Composable
private fun Choices(label: String, selected: String, values: JSONObject, enabled: Boolean, onSelect: (String) -> Unit) {
    val catalog = remember(values) { values.keys().asSequence().map { it to values.string(it) }.toList() }
    ParcelChoice(label, selected, catalog, "Elegir ${label.lowercase()}", onSelect,
        enabled = enabled, allowEmpty = false)
}

@Composable
internal fun ParcelForm(api: TilthApi?, parcel: JSONObject?, enabled: Boolean, submit: Submit, done: () -> Unit,
    shared: Boolean, refresh: () -> Unit, create: CreateParcel, created: (Int?) -> Unit, places: ParcelPlaces,
    visibleParcels: List<JSONObject>, holdingId: Int? = null, nearby: JSONObject? = null) {
    var catalog by remember { mutableStateOf<JSONObject?>(if (api == null) sharedCatalog() else null) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    var advanced by remember { mutableStateOf(false) }
    var map by remember { mutableStateOf(false) }
    var drawing by rememberSaveable { mutableStateOf(false) }
    val creating = parcel == null
    var step by rememberSaveable { mutableIntStateOf(1) }
    fun previous() {
        error = ""
        if (step > 1) step-- else done()
    }
    BackHandler(creating && step > 1 && !drawing && !map) { previous() }
    var outlineText by rememberSaveable { mutableStateOf(parcel?.optJSONArray("polygon")?.toString()) }
    val outline = remember(outlineText) { outlineText?.let { org.json.JSONArray(it) } }
    var outlineLoaded by rememberSaveable { mutableStateOf(parcel == null || parcel.has("polygon")) }
    var outlineChanged by rememberSaveable { mutableStateOf(false) }
    var name by rememberSaveable { mutableStateOf(parcel?.string("name").orEmpty()) }
    var location by rememberSaveable { mutableStateOf(parcel?.string("location").orEmpty()) }
    var zone by rememberSaveable { mutableStateOf(parcel?.string("zone").orEmpty()) }
    var photoUrl by rememberSaveable { mutableStateOf(parcel?.string("photo_url").orEmpty()) }
    var crop by rememberSaveable { mutableStateOf(parcel?.string("crop").orEmpty().ifBlank { "aguacate" }) }
    var soil by rememberSaveable { mutableStateOf(parcel?.string("soil_type").orEmpty().ifBlank { "franco_arenoso" }) }
    var area by rememberSaveable { mutableStateOf(parcel?.string("area_ha").orEmpty()) }
    var coefficient by rememberSaveable { mutableStateOf(parcel?.string("kc").orEmpty()) }
    var indoor by rememberSaveable { mutableStateOf(parcel?.optBoolean("indoor_cover") == true) }
    var lat by rememberSaveable { mutableStateOf(parcel?.string("lat").orEmpty()) }
    var lon by rememberSaveable { mutableStateOf(parcel?.string("lon").orEmpty()) }
    LaunchedEffect(retry) {
        if (api == null) return@LaunchedEffect
        try {
            catalog = api.request("/catalog") as JSONObject
        } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
        catch (problem: ApiError) {
            if (problem.status == 404 && shared) catalog = sharedCatalog()
            else error = "No se pudieron cargar los cultivos y los suelos."
        } catch (_: Exception) { error = "No se pudieron cargar los cultivos y los suelos." }
        if (!outlineLoaded && parcel != null) {
            try {
                val details = (api.request("/parcels") as org.json.JSONArray).objects()
                    .firstOrNull { it.optInt("id") == parcel.optInt("id") }
                if (details != null) {
                    outlineText = details.optJSONArray("polygon")?.toString()
                    outlineLoaded = true
                }
            } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
            catch (_: Exception) { error = "No se pudo cargar el contorno de la parcela." }
        }
    }
    PanelHeading(if (creating) "Añadir parcela" else "Editar parcela")
    val nameFields: @Composable () -> Unit = {
        Input("Nombre de la parcela", name, enabled = enabled) { name = it.take(80) }
        val locations = placeOptions(listOf(location) + visibleParcels.map { it.string("location") } + places.locations)
        val zones = placeOptions(listOf(zone) + visibleParcels.map { it.string("zone") } + places.zones)
        ParcelChoice("Localidad o paraje", locations.firstOrNull { placeKey(it) == placeKey(location) }.orEmpty(),
            locations.map { it to it }, "Sin localidad", { location = it }, enabled,
            CustomChoice("Otra localidad", "Localidad o paraje", 120))
        ParcelChoice("Zona", zones.firstOrNull { placeKey(it) == placeKey(zone) }.orEmpty(),
            zones.map { it to it }, "Sin zona", { zone = it }, enabled,
            CustomChoice("Otra zona", "Nombre de la zona", 60))
        Text("La zona sirve para agrupar las fincas en Inicio.", style = MaterialTheme.typography.bodyMedium, color = InkMuted)
    }
    val mapFields: @Composable () -> Unit = {
        Surface(color = LeafTint, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(7.dp)) {
                Text("Superficie de la parcela", style = MaterialTheme.typography.titleLarge)
                if (outline != null && area.isNotBlank()) {
                    val hectares = decimal(area)
                    Text(if (hectares != null) areaLabel(hectares) else "$area ha",
                        style = MaterialTheme.typography.headlineMedium, color = Forest)
                } else {
                    val instruction = "Marca las esquinas de la parcela para calcular las hectáreas."
                    Text(if (creating) "$instruction Puedes saltar este paso." else instruction, color = InkMuted)
                }
                FieldAction(onClick = { drawing = true }, enabled = outlineLoaded && enabled,
                    modifier = Modifier.fillMaxWidth()) {
                    Icon(painterResource(R.drawable.nav_map), null, Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(if (outline == null) "Dibujar en el mapa" else "Editar contorno")
                }
            }
        }
        if (outline == null) Input("Hectáreas", area) { area = it }
        if (outline != null) TextButton(onClick = {
            outlineText = null
            outlineChanged = true
            area = ""
        }) { Text("Quitar perímetro") }
    }
    val cropFields: @Composable () -> Unit = {
        (catalog ?: sharedCatalog()).optJSONObject("crops")?.let { choices ->
            Choices("Cultivo", crop, choices, enabled) { if (it != crop) { crop = it; coefficient = "" } }
        }
    }
    if (creating) {
        val steps = listOf("Nombre", "En el mapa", "Cultivo")
        Text("Paso $step de 3 · ${steps[step - 1]}", style = MaterialTheme.typography.titleMedium, color = Forest)
        LinearProgressIndicator(progress = { step / 3f }, modifier = Modifier.fillMaxWidth(), color = Forest, trackColor = LeafTint)
        AnimatedContent(targetState = step,
            transitionSpec = { screenMotion(if (targetState > initialState) 1 else -1) },
            label = "Pasos de nueva parcela", modifier = Modifier.fillMaxWidth()) { shownStep ->
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                when (shownStep) {
                    1 -> nameFields()
                    2 -> mapFields()
                    3 -> cropFields()
                }
            }
        }
        FieldAction(onClick = { previous() }) { Text(if (step > 1) "‹  Volver" else "Cancelar") }
        if (step < 3) BigButton("Siguiente", enabled && name.trim().isNotEmpty()) {
            if (step == 2 && area.isNotBlank() && decimal(area)?.let { it > 0 && it <= 100000 } != true) {
                error = "Escribe una superficie válida en hectáreas."
            } else {
                error = ""
                step++
            }
        }
    } else {
        nameFields()
        mapFields()
        cropFields()
        if ((catalog == null || !outlineLoaded) && error.isNotEmpty())
            TextButton(onClick = { error = ""; retry++ }) { Text("Reintentar carga") }
        FieldAction(onClick = { advanced = !advanced }, modifier = Modifier.fillMaxWidth()) {
            Text(if (advanced) "Ocultar más datos" else "Añadir más datos")
        }
        if (advanced) {
            (catalog ?: sharedCatalog()).optJSONObject("soils")?.let {
                Choices("Tipo de suelo", soil, it, enabled) { value -> soil = value }
            }
            if (!shared) Input("Foto (enlace HTTPS)", photoUrl) { photoUrl = it }
            if (api != null) {
                var photoVersion by remember { mutableIntStateOf(0) }
                ParcelPhoto(api, parcel, Modifier.fillMaxWidth().height(150.dp), photoVersion.toString())
                PhotoControls(api, parcel.optInt("id"), enabled, shared) { photoVersion++; refresh() }
            }
            Input("Coeficiente de cultivo", coefficient) { coefficient = it }
            Check("Cultivo bajo cubierta", indoor) { indoor = it }
            if (lat.isNotBlank() || lon.isNotBlank()) {
                Text("Punto guardado · $lat, $lon")
                TextButton(onClick = { lat = ""; lon = "" }) { Text("Quitar punto") }
            }
            FieldAction(onClick = { map = true }) { Text("Elegir punto en el mapa") }
            if (map) ParcelMap(decimal(lat), decimal(lon), { map = false }, select = { latitude, longitude ->
                lat = latitude.toString()
                lon = longitude.toString()
                map = false
            })
        }
    }
    if (drawing) ParcelMap(
        decimal(lat) ?: nearby?.optDouble("lat")?.takeIf(Double::isFinite),
        decimal(lon) ?: nearby?.optDouble("lon")?.takeIf(Double::isFinite),
        { drawing = false },
        existingOutline = outline, saveOutline = { polygon, hectares ->
            outlineText = polygon.toString()
            outlineChanged = true
            if (parcel == null || lat.isBlank() || lon.isBlank()) {
                val vertices = (0 until polygon.length()).map { polygon.getJSONArray(it) }
                lat = vertices.map { it.getDouble(0) }.average().toString()
                val base = vertices.first().getDouble(1)
                val mean = vertices.map { Math.IEEEremainder(it.getDouble(1) - base, 360.0) }.average() + base
                lon = Math.IEEEremainder(mean, 360.0).toString()
            }
            area = java.math.BigDecimal.valueOf(hectares).stripTrailingZeros().toPlainString()
            drawing = false
        }, select = { _, _ -> },
    )
    ErrorText(error)
    if (!creating || step == 3) BigButton(if (creating) "Crear parcela" else "Guardar parcela",
        enabled && name.trim().isNotEmpty() && crop.isNotBlank()) {
        if (!decimalValid(area) || !decimalValid(coefficient)) {
            error = "Revisa la superficie y el coeficiente."
        } else {
            error = ""
            val body = JSONObject().put("name", name.trim()).put("location", location.trim()).put("crop", crop)
                .put("zone", zone.trim())
                .put("indoor_cover", indoor)
                .put("area_ha", decimal(area) ?: JSONObject.NULL)
                .put("lat", decimal(lat) ?: JSONObject.NULL)
                .put("lon", decimal(lon) ?: JSONObject.NULL)
            if (creating && holdingId != null) body.put("holding_id", holdingId)
            if (outlineChanged) body.put("polygon", outline ?: JSONObject.NULL)
            if (!shared && (photoUrl.isNotBlank() || parcel?.string("photo_url").orEmpty().isNotBlank()))
                body.put("photo_url", photoUrl.trim().ifBlank { null } ?: JSONObject.NULL)
            if (soil.isNotEmpty()) body.put("soil_type", soil)
            decimal(coefficient)?.let { body.put("kc", it) }
            val id = parcel?.optInt("id")
            val rememberPlaces = { places.rememberSaved(body.string("location"), body.string("zone")) }
            if (id == null) create(body) { newId ->
                rememberPlaces()
                created(newId.takeIf { outline != null })
            } else submit("/parcels/$id", "PATCH", body) {
                rememberPlaces()
                done()
            }
        }
    }
}

private fun sharedCatalog(): JSONObject = JSONObject()
    .put("crops", JSONObject(mapOf(
        "aguacate" to "Aguacate", "chirimoyo" to "Chirimoyo", "mango" to "Mango", "olivo" to "Olivo",
        "almendro" to "Almendro", "maiz" to "Maíz", "tomate" to "Tomate", "cereal" to "Cereal", "otro" to "Otro",
    )))
    .put("soils", JSONObject(mapOf(
        "arenoso" to "Arenoso", "franco_arenoso" to "Franco arenoso", "franco" to "Franco",
        "franco_arcilloso" to "Franco arcilloso", "arcilloso" to "Arcilloso",
    )))

@Composable
fun Check(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 50.dp).toggleable(checked, role = Role.Checkbox, onValueChange = onChange),
        verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Checkbox(checked, onCheckedChange = null)
        Text(label)
    }
}

@Composable
fun LinkForm(parcelId: Int, enabled: Boolean, submit: Submit, done: () -> Unit) {
    var code by remember { mutableStateOf("") }
    var cameraError by remember { mutableStateOf("") }
    val context = LocalContext.current
    val scanner = rememberLauncherForActivityResult(ScanContract()) { if (!it.contents.isNullOrBlank()) code = it.contents }
    val scan = { scanner.launch(ScanOptions().setDesiredBarcodeFormats(ScanOptions.QR_CODE)
        .setPrompt("Escanea el código del sensor").setBeepEnabled(false)) }
    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) {
        if (it) scan() else cameraError = "Puedes escribir el código del sensor."
    }
    Text("Vincular sensor", style = MaterialTheme.typography.headlineMedium)
    Input("Código del sensor", code) { code = it }
    FieldAction(onClick = {
        if (context.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) scan()
        else permission.launch(Manifest.permission.CAMERA)
    }) { Text("Escanear código QR") }
    ErrorText(cameraError)
    BigButton("Vincular", enabled && code.trim().length >= 12) {
        submit("/parcels/$parcelId/sensors/claim", "POST", JSONObject().put("code", code.trim()), done)
    }
}

@Composable
fun LimitsForm(api: TilthApi, id: Int, sensor: JSONObject, enabled: Boolean, submit: Submit, done: () -> Unit) {
    var group by remember { mutableStateOf(JSONObject()) }
    var loaded by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    val type = sensor.string("type")
    val sensorId = sensor.string("id")
    LaunchedEffect(id, type, retry) {
        try {
            group = (api.request("/parcels/$id/limits") as JSONArray).objects()
                .firstOrNull { it.string("sensor_type") == type } ?: JSONObject()
            loaded = true
        } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
        catch (_: Exception) { error = "No se pudieron cargar los límites compartidos." }
    }
    Text("Límites de ${sensorLabel(type).lowercase()}", style = MaterialTheme.typography.headlineMedium)
    if (!loaded) {
        ErrorText(error)
        if (error.isNotEmpty()) TextButton(onClick = { error = ""; retry++ }) { Text("Reintentar") }
        return
    }
    var deviceOnly by remember { mutableStateOf(sensor.optBoolean("limit_override")) }
    Check("Ajustar solo el sensor $sensorId", deviceOnly) { deviceOnly = it }
    Text(if (deviceOnly) "Los demás sensores seguirán usando los límites de la parcela."
         else "Se aplica a los sensores de esta medida que usan los límites de la parcela.")
    key(deviceOnly) {
        val start = if (deviceOnly) sensor else group
        var low by remember { mutableStateOf(start.string("threshold_low")) }
        var high by remember { mutableStateOf(start.string("threshold_high")) }
        var rangeLow by remember { mutableStateOf(start.string("range_low")) }
        var rangeHigh by remember { mutableStateOf(start.string("range_high")) }
        val unit = sensor.string("unit")
        Input("Aviso por debajo ($unit)", low) { low = it }
        Input("Aviso por encima ($unit)", high) { high = it }
        Input("Rango ideal, mínimo ($unit)", rangeLow) { rangeLow = it }
        Input("Rango ideal, máximo ($unit)", rangeHigh) { rangeHigh = it }
        ErrorText(error)
        BigButton("Guardar límites", enabled) {
            if (!listOf(low, high, rangeLow, rangeHigh).all(::decimalValid)) {
                error = "Introduce números válidos o deja el campo vacío."
            } else {
                val body = JSONObject().put("threshold_low", decimal(low) ?: JSONObject.NULL)
                    .put("threshold_high", decimal(high) ?: JSONObject.NULL)
                    .put("range_low", decimal(rangeLow) ?: JSONObject.NULL)
                    .put("range_high", decimal(rangeHigh) ?: JSONObject.NULL)
                if (deviceOnly) submit("/sensors/$sensorId/limit", "PUT", body.put("enabled", true), done)
                else submit("/parcels/$id/limits/$type", "PUT", body, done)
            }
        }
    }
    if (sensor.optBoolean("limit_override")) FieldAction(enabled = enabled, onClick = {
        submit("/sensors/$sensorId/limit", "PUT", JSONObject().put("enabled", false), done)
    }) { Text("Quitar excepción de este sensor") }
}

@Composable
fun AccountForm(enabled: Boolean, submit: Submit, done: () -> Unit) {
    var username by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    Text("Crear cuenta", style = MaterialTheme.typography.headlineMedium)
    Input("Nombre de usuario", username) { username = it }
    OutlinedTextField(password, { password = it }, label = { Text("Contraseña (10 caracteres como mínimo)") },
        modifier = Modifier.fillMaxWidth(), singleLine = true, visualTransformation = PasswordVisualTransformation())
    BigButton("Crear cuenta", enabled && username.trim().length >= 3 && password.length >= 10) {
        submit("/users", "POST", JSONObject().put("username", username.trim()).put("password", password), done)
    }
}

@Composable
fun AccessForm(api: TilthApi, parcelId: Int, enabled: Boolean, submit: Submit, scopeLabel: String) {
    var users by remember { mutableStateOf(JSONObject()) }
    var grants by remember { mutableStateOf(emptyList<JSONObject>()) }
    var selected by remember { mutableStateOf("") }
    var reload by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(parcelId, reload) {
        try {
            val accounts = (api.request("/users") as JSONArray).objects()
            grants = (api.request("/parcels/$parcelId/access") as JSONArray).objects()
            users = JSONObject().apply { accounts.filter { it.string("role") != "admin" }.forEach { put(it.string("id"), it.string("username")) } }
            error = ""
        } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
        catch (_: Exception) { error = "No se pudieron cargar las cuentas y sus permisos." }
    }
    Text("Permisos de la parcela", style = MaterialTheme.typography.headlineMedium)
    ErrorText(error)
    if (error.isNotEmpty()) TextButton(onClick = { reload++ }) { Text("Reintentar") }
    if (users.length() == 0) Text("Las cuentas disponibles aparecerán aquí.")
    else Choices("Usuario", selected, users, enabled) { selected = it }
    if (selected.isBlank()) return
    val grant = grants.firstOrNull { it.string("user_id") == selected }
    key(selected, reload, grant?.toString()) {
        var edit by remember { mutableStateOf(grant?.optBoolean("edit_parcel") == true) }
        var limits by remember { mutableStateOf(grant?.optBoolean("edit_limits") == true) }
        var link by remember { mutableStateOf(grant?.optBoolean("link_sensors") == true) }
        var confirm by remember { mutableStateOf(false) }
        Text(if (grant == null) "Esta cuenta todavía no tiene acceso." else "Esta cuenta puede consultar la parcela.")
        Check("Editar datos de la parcela", edit) { edit = it }
        Check("Ajustar límites", limits) { limits = it }
        Check("Vincular sensores", link) { link = it }
        val path = "/parcels/$parcelId/access/$selected"
        BigButton("Guardar acceso", enabled) {
            submit(path, "PUT", JSONObject().put("edit_parcel", edit).put("edit_limits", limits).put("link_sensors", link)) { reload++ }
        }
        if (grant != null) FieldAction(onClick = { confirm = true }, enabled = enabled) { Text("Retirar acceso") }
        if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("¿Retirar acceso?") },
            text = { Text("Se retirará el acceso de $scopeLabel.") },
            confirmButton = { TextButton(onClick = { confirm = false; submit(path, "DELETE", null) { reload++ } }) { Text("Retirar acceso") } },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancelar") } })
    }
}
