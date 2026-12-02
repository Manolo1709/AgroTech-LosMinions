
package com.tilth.mobile

import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import com.journeyapps.barcodescanner.ScanContract
import com.journeyapps.barcodescanner.ScanOptions
import org.json.JSONArray
import org.json.JSONObject
import java.text.Normalizer

private fun decimal(value: String): Double? = value.trim().replace(',', '.').toDoubleOrNull()?.takeIf { it.isFinite() }
private fun decimalValid(value: String) = value.isBlank() || decimal(value) != null

private fun searchable(value: String) =
    Normalizer.normalize(value.lowercase(), Normalizer.Form.NFD).replace(Regex("\\p{M}"), "")

@Composable
private fun Choices(label: String, selected: String, values: JSONObject, onSelect: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    var search by remember { mutableStateOf("") }
    val name = values.string(selected)
    OutlinedButton(onClick = { search = ""; open = true }, modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
        Text(if (name.isNotBlank()) "$label · $name" else "Elegir ${label.lowercase()}")
    }
    if (open) AlertDialog(
        onDismissRequest = { open = false },
        title = { Text(label) },
        text = {
            Column {
                Input("Buscar", search) { search = it }
                val matches = values.keys().asSequence().filter {
                    searchable(values.getString(it)).contains(searchable(search))
                }.toList()
                if (matches.isEmpty()) Text("No hay coincidencias")
                androidx.compose.foundation.lazy.LazyColumn(Modifier.heightIn(max = 250.dp)) {
                    items(matches.size) { index ->
                        val id = matches[index]
                        TextButton(modifier = Modifier.fillMaxWidth(), onClick = { onSelect(id); open = false }) {
                            Text(values.getString(id))
                        }
                    }
                }
            }
        },
        confirmButton = { TextButton(onClick = { open = false }) { Text("Cerrar") } }
    )
}

@Composable
fun ParcelForm(api: TilthApi, parcel: JSONObject?, enabled: Boolean, submit: Submit, done: () -> Unit,
    shared: Boolean, refresh: () -> Unit) {
    var catalog by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    var advanced by remember { mutableStateOf(false) }
    var map by remember { mutableStateOf(false) }
    var drawing by remember { mutableStateOf(false) }
    var outline by remember { mutableStateOf(parcel?.optJSONArray("polygon")) }
    var outlineLoaded by remember { mutableStateOf(parcel == null || parcel.has("polygon")) }
    var outlineChanged by remember { mutableStateOf(false) }
    var name by remember { mutableStateOf(parcel?.string("name").orEmpty()) }
    var location by remember { mutableStateOf(parcel?.string("location").orEmpty()) }
    var zone by remember { mutableStateOf(parcel?.string("zone").orEmpty()) }
    var photoUrl by remember { mutableStateOf(parcel?.string("photo_url").orEmpty()) }
    var crop by remember { mutableStateOf(parcel?.string("crop").orEmpty().ifBlank { "aguacate" }) }
    var soil by remember { mutableStateOf(parcel?.string("soil_type").orEmpty().ifBlank { "franco_arenoso" }) }
    var area by remember { mutableStateOf(parcel?.string("area_ha").orEmpty()) }
    var coefficient by remember { mutableStateOf(parcel?.string("kc").orEmpty()) }
    var indoor by remember { mutableStateOf(parcel?.optBoolean("indoor_cover") == true) }
    var lat by remember { mutableStateOf(parcel?.string("lat").orEmpty()) }
    var lon by remember { mutableStateOf(parcel?.string("lon").orEmpty()) }
    LaunchedEffect(retry) {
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
                    outline = details.optJSONArray("polygon")
                    outlineLoaded = true
                }
            } catch (cancelled: kotlinx.coroutines.CancellationException) { throw cancelled }
            catch (_: Exception) { error = "No se pudo cargar el contorno de la parcela." }
        }
    }
    Text(if (parcel == null) "Nueva parcela" else "Editar parcela", style = MaterialTheme.typography.headlineMedium)
    Input("Nombre de la parcela", name) { name = it }
    Input("Ubicación", location) { location = it }
    Input("Zona para agrupar fincas", zone) { zone = it.take(60) }
    catalog?.optJSONObject("crops")?.let { choices ->
        Choices("Cultivo", crop, choices) { if (it != crop) { crop = it; coefficient = "" } }
    }
    if ((catalog == null || !outlineLoaded) && error.isNotEmpty()) TextButton(onClick = { error = ""; retry++ }) { Text("Reintentar catálogo") }
    OutlinedButton(onClick = { advanced = !advanced }, modifier = Modifier.fillMaxWidth()) {
        Text(if (advanced) "Ocultar más datos" else "Añadir más datos")
    }
    if (advanced) {
        catalog?.optJSONObject("soils")?.let { Choices("Tipo de suelo", soil, it) { value -> soil = value } }
        Input("Superficie (ha)", area) { area = it }
        if (!shared) Input("Foto (enlace HTTPS)", photoUrl) { photoUrl = it }
        if (parcel != null) {
            var photoVersion by remember { mutableIntStateOf(0) }
            ParcelPhoto(api, parcel, Modifier.fillMaxWidth().height(150.dp), photoVersion.toString())
            PhotoControls(api, parcel.optInt("id"), enabled, shared) { photoVersion++; refresh() }
        }
        else Text("Después de guardar podrás hacer o subir una foto.", color = InkMuted)
        Input("Coeficiente de cultivo", coefficient) { coefficient = it }
        Check("Cultivo bajo cubierta", indoor) { indoor = it }
        if (lat.isNotBlank() || lon.isNotBlank()) {
            Text("Punto guardado · $lat, $lon")
            TextButton(onClick = { lat = ""; lon = "" }) { Text("Quitar punto") }
        }
        OutlinedButton(onClick = { map = true }) { Text("Elegir punto en el mapa") }
        OutlinedButton(onClick = { drawing = true }, enabled = outlineLoaded) { Text("Dibujar perímetro") }
        if (outline != null) TextButton(onClick = { outline = null; outlineChanged = true }) { Text("Quitar perímetro") }
        if (drawing) ParcelMap(decimal(lat), decimal(lon), { drawing = false },
            existingOutline = outline, saveOutline = { polygon, hectares ->
                outline = polygon
                outlineChanged = true
                if (lat.isBlank() || lon.isBlank()) {
                    val vertices = (0 until polygon.length()).map { polygon.getJSONArray(it) }
                    lat = vertices.map { it.getDouble(0) }.average().toString()
                    lon = vertices.map { it.getDouble(1) }.average().toString()
                }
                area = java.math.BigDecimal.valueOf(hectares).setScale(3, java.math.RoundingMode.HALF_UP)
                    .max(java.math.BigDecimal("0.001")).stripTrailingZeros().toPlainString()
                drawing = false
            }, select = { _, _ -> })
        if (map) ParcelMap(decimal(lat), decimal(lon), { map = false }, select = { latitude, longitude ->
            lat = latitude.toString()
            lon = longitude.toString()
            map = false
        })
    }
    ErrorText(error)
    BigButton("Guardar parcela", enabled && name.trim().length >= 2 && crop.isNotBlank()) {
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
            if (outlineChanged) body.put("polygon", outline ?: JSONObject.NULL)
            if (!shared && (photoUrl.isNotBlank() || parcel?.string("photo_url").orEmpty().isNotBlank()))
                body.put("photo_url", photoUrl.trim().ifBlank { null } ?: JSONObject.NULL)
            if (soil.isNotEmpty()) body.put("soil_type", soil)
            decimal(coefficient)?.let { body.put("kc", it) }
            val id = parcel?.optInt("id")
            submit(if (id == null) "/parcels" else "/parcels/$id", if (id == null) "POST" else "PATCH", body, done)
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
    Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Checkbox(checked, onChange)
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
    OutlinedButton(onClick = {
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
    if (sensor.optBoolean("limit_override")) OutlinedButton(enabled = enabled, onClick = {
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
fun AccessForm(api: TilthApi, parcelId: Int, enabled: Boolean, submit: Submit) {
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
    else Choices("Usuario", selected, users) { selected = it }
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
        if (grant != null) OutlinedButton(onClick = { confirm = true }, enabled = enabled) { Text("Retirar acceso") }
        if (confirm) AlertDialog(onDismissRequest = { confirm = false }, title = { Text("¿Retirar acceso?") },
            text = { Text("Esta cuenta dejará de ver la parcela.") },
            confirmButton = { TextButton(onClick = { confirm = false; submit(path, "DELETE", null) { reload++ } }) { Text("Retirar acceso") } },
            dismissButton = { TextButton(onClick = { confirm = false }) { Text("Cancelar") } })
    }
}
