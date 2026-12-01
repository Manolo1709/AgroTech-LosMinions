
package com.tilth.mobile

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import org.json.JSONObject
import java.text.NumberFormat
import java.util.Locale

internal val FieldBackground = Color(0xFFF7F5ED)
internal val FieldPaper = Color(0xFFFFFDF8)
internal val Forest = Color(0xFF263B2C)
internal val FieldLine = Color(0xFFDFE2D4)
internal val FieldShape = RoundedCornerShape(18.dp)

private enum class Section(val title: String, val icon: Int) {
    Home("Inicio", R.drawable.nav_home),
    Alerts("Alertas", R.drawable.state_alerta),
    Map("Mapa", R.drawable.nav_map),
}

@Composable
internal fun DashboardScreen(
    api: TilthApi?, username: String, isAdmin: Boolean, canWrite: Boolean, dashboard: JSONObject?, offline: Boolean, message: String,
    busy: Boolean, pushEnabled: Boolean, enablePush: () -> Unit, refresh: () -> Unit,
    logout: () -> Unit, submit: Submit, notificationParcel: Int?, consumeNotification: () -> Unit,
    testNotification: ((Int) -> Unit)? = null,
    easyReading: Boolean, toggleEasy: () -> Unit,
) {
    var tab by rememberSaveable { mutableStateOf(Section.Home) }
    var page by rememberSaveable { mutableStateOf("main") }
    var selected by rememberSaveable { mutableStateOf<Int?>(null) }
    var selectedSensor by rememberSaveable { mutableStateOf<String?>(null) }
    var accountMenu by remember { mutableStateOf(false) }
    var alertFilter by rememberSaveable { mutableStateOf("active") }
    var basemap by rememberSaveable { mutableStateOf(Basemap.Satellite) }
    var mapParcel by rememberSaveable { mutableStateOf<Int?>(null) }
    var mapLevel by rememberSaveable { mutableStateOf<Int?>(null) }
    var mapCrop by rememberSaveable { mutableStateOf<String?>(null) }
    var homeLevel by rememberSaveable { mutableStateOf<Int?>(null) }
    val demo = api == null
    val parcels = dashboard?.objects("parcels").orEmpty()
    val active = dashboard?.objects("open_alerts").orEmpty()
    val parcel = parcels.firstOrNull { it.optInt("id") == selected }
    val sensor = parcel?.objects("sensors")?.firstOrNull { it.string("id") == selectedSensor }
    val permissions = parcel?.optJSONObject("permissions")
    val canEditParcel = permissions?.optBoolean("edit_parcel") ?: isAdmin
    val canEditLimits = permissions?.optBoolean("edit_limits") == true
    val canLinkSensors = permissions?.optBoolean("link_sensors") == true
    val sharedServer = parcels.firstOrNull()?.has("permissions") != true
    val id = parcel?.optInt("id")
    var technical by rememberSaveable(id) { mutableStateOf(false) }
    val back = {
        page = when (page) {
            "manage-edit", "manage-create" -> "management"
            "edit", "limits", "link", "access", "history", "weather", "journal", "chart" -> "detail"
            else -> "main"
        }
    }
    val openParcel: (Int) -> Unit = { selected = it; page = "detail" }
    val seeAlert: (Int) -> Unit = { submit("/alerts/$it/ack", "POST", null) {} }

    LaunchedEffect(notificationParcel, dashboard, offline) {
        val destination = notificationParcel ?: return@LaunchedEffect
        if (dashboard == null || offline) return@LaunchedEffect
        tab = Section.Alerts
        if (parcels.any { it.optInt("id") == destination }) openParcel(destination)
        else page = "main"
        consumeNotification()
    }

    BackHandler(page != "main" || tab != Section.Home || demo) {
        when {
            page != "main" -> back()
            tab != Section.Home -> tab = Section.Home
            else -> logout()
        }
    }

    TilthFieldTheme {
        Scaffold(
            containerColor = FieldBackground,
            bottomBar = {
                NavigationBar(containerColor = FieldPaper, tonalElevation = 0.dp) {
                    for (section in Section.entries) {
                        NavigationBarItem(
                            selected = tab == section,
                            onClick = { tab = section; page = "main" },
                            icon = {
                                if (section == Section.Alerts && active.isNotEmpty()) BadgedBox(
                                    badge = { Badge(containerColor = Color(0xFFAA4629), contentColor = Color.White) { Text(countLabel(active.size)) } },
                                ) { Icon(painterResource(section.icon), null) }
                                else Icon(painterResource(section.icon), null)
                            },
                            label = { Text(section.title) },
                            colors = NavigationBarItemDefaults.colors(indicatorColor = Color(0xFFDDE9D8),
                                selectedIconColor = Forest, selectedTextColor = Forest),
                        )
                    }
                }
            },
        ) { padding ->
            AnimatedContent(
                targetState = tab to page,
                modifier = Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding),
                transitionSpec = {
                    if (initialState.first != targetState.first) {
                        screenMotion(if (targetState.first.ordinal > initialState.first.ordinal) 1 else -1)
                    } else {
                        val from = initialState.second
                        val to = targetState.second
                        val returning = to == "main" || (to == "detail" && from != "main")
                        screenMotion(if (returning) -1 else 1, vertical = true)
                    }
                },
                label = "Navegación de Tilth",
            ) { (shownTab, shownPage) ->
                FieldPage {
                    if (shownPage == "main") {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween) {
                            Image(painterResource(R.drawable.tilth_wordmark_light), "Tilth", Modifier.size(99.dp, 34.dp))
                            if (demo) TextButton(onClick = logout) { Text("Salir de la demo") }
                            else Box {
                                TextButton(onClick = { accountMenu = true }) { Text(if (isAdmin) "Gestión y cuenta" else "Cuenta") }
                                DropdownMenu(expanded = accountMenu, onDismissRequest = { accountMenu = false }) {
                                    DropdownMenuItem(text = { Text(username) }, enabled = false, onClick = {})
                                    if (isAdmin) DropdownMenuItem(text = { Text("Gestión") },
                                        onClick = { accountMenu = false; page = "management" })
                                    if (pushEnabled) DropdownMenuItem(text = { Text("Activar notificaciones") },
                                        onClick = { accountMenu = false; enablePush() })
                                    DropdownMenuItem(text = { Text(if (easyReading) "Desactivar lectura fácil" else "Lectura fácil") },
                                        onClick = { accountMenu = false; toggleEasy() })
                                    DropdownMenuItem(text = { Text("Cerrar sesión") },
                                        onClick = { accountMenu = false; logout() })
                                }
                            }
                        }
                        if (demo) {
                            Text("Datos de demostración", style = MaterialTheme.typography.labelMedium, color = InkMuted)
                            TextButton(onClick = toggleEasy) { Text(if (easyReading) "Desactivar lectura fácil" else "Lectura fácil") }
                        }
                    } else TextButton(onClick = back) { Text("‹  Atrás") }
                    if (offline) {
                        Surface(shape = FieldShape, color = Color(0xFFF3E3C5)) {
                            Column(Modifier.fillMaxWidth().padding(14.dp)) {
                                Text(if (dashboard == null) "Servidor no disponible"
                                    else "Sin conexión · ${localTime(dashboard.string("generated_at"))}")
                                TextButton(onClick = refresh) { Text("Reintentar") }
                            }
                        }
                    }
                    ErrorText(message)
                    when {
                        shownPage == "main" && shownTab == Section.Home -> HomeSection(
                            api, parcels, active, dashboard == null && !offline, homeLevel, { homeLevel = it },
                            if (!demo && !offline && !busy && dashboard != null && (isAdmin || !sharedServer)) ({ page = "create" }) else null,
                            openParcel,
                            { alertFilter = "active"; tab = Section.Alerts },
                        )
                        shownPage == "main" && shownTab == Section.Alerts -> AlertsSection(
                            api, dashboard, offline, busy, alertFilter, { alertFilter = it }, openParcel, seeAlert, testNotification,
                            canWrite, sharedServer, { parcelId, done ->
                                val suffix = parcelId.takeIf { it > 0 }?.let { "?parcel_id=$it" }.orEmpty()
                                submit("/alerts/ack-all$suffix", "POST", null, done)
                            },
                        )
                        shownPage == "main" && shownTab == Section.Map -> ParcelsMapSection(
                            api, parcels, active, offline, basemap, { basemap = it }, mapParcel, { mapParcel = it },
                            mapLevel, { mapLevel = it; mapParcel = null }, mapCrop, { mapCrop = it; mapParcel = null }, openParcel,
                            isAdmin && !busy, submit,
                        )
                        api != null && (shownPage in setOf("create", "manage-create") ||
                            (shownPage in setOf("edit", "manage-edit") && parcel != null && canEditParcel)) ->
                            ParcelForm(api, parcel.takeIf { shownPage.endsWith("edit") }, !offline && !busy, submit, back, sharedServer, refresh)
                        api != null && shownPage == "management" && isAdmin ->
                            Management(api, username, parcels, !offline && !busy, submit, { page = "manage-create" }) {
                                selected = it
                                page = "manage-edit"
                            }
                        parcel == null || id == null -> Text("Esta parcela ya no está disponible.")
                        shownPage == "access" && api != null && isAdmin -> AccessForm(api, id, !offline && !busy, submit)
                        shownPage == "link" && canLinkSensors -> LinkForm(id, !offline && !busy, submit, back)
                        shownPage == "limits" && api != null && sensor != null && canEditLimits ->
                            LimitsForm(api, id, sensor, !offline && !busy, submit, back)
                        shownPage == "history" && sensor != null -> SensorHistory(api, sensor, offline)
                        shownPage == "chart" -> ParcelChart(api, parcel, offline, dashboard?.string("generated_at").orEmpty())
                        shownPage == "weather" -> ForecastCard(api, parcel, offline)
                        shownPage == "journal" -> ParcelJournal(api, parcel, canWrite, isAdmin, !offline && !busy, submit)
                        shownPage == "detail" -> {
                            PanelHeading(parcel.string("name"))
                            ParcelPhoto(api, parcel, Modifier.fillMaxWidth().height(170.dp).clip(FieldShape), dashboard?.string("generated_at").orEmpty())
                            ParcelMetadata(parcel)
                            val status = parcelStatus(parcel, active)
                            StateTag(status.first, status.second)
                            Text(parcelUpdated(parcel), color = InkMuted, style = MaterialTheme.typography.labelMedium)
                            IrrigationCard(api, parcel, offline)
                            OutlinedButton(onClick = { page = "weather" }) { Text("Tiempo · 7 días") }
                            OutlinedButton(onClick = { page = "chart" }) { Text("Gráfica de la parcela") }
                            OutlinedButton(onClick = { page = "journal" }) { Text("Diario y riegos") }
                            val sensors = parcel.objects("sensors")
                            if (sensors.isEmpty()) Text("Sin sensores")
                            if (easyReading && sensors.isNotEmpty()) OutlinedButton(onClick = { technical = !technical }) {
                                Text(if (technical) "Ocultar datos técnicos" else "Ver datos técnicos")
                            }
                            for (item in sensors) {
                                FieldSensorCard(item, !offline && !busy && canEditLimits,
                                    simple = easyReading && !technical,
                                    history = { selectedSensor = item.string("id"); page = "history" },
                                    edit = { selectedSensor = item.string("id"); page = "limits" },
                                )
                            }
                            if (api != null && canEditParcel) BigButton("Editar parcela", !offline && !busy) { page = "edit" }
                            if (canLinkSensors) OutlinedButton(onClick = { page = "link" },
                                enabled = !offline && !busy) { Text("Vincular sensor") }
                            if (isAdmin && !sharedServer) OutlinedButton(onClick = { page = "access" }, enabled = !offline && !busy) {
                                Text("Gestionar permisos")
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun FieldPage(content: @Composable ColumnScope.() -> Unit) {
    Box(Modifier.fillMaxSize().imePadding(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 600.dp).fillMaxSize().verticalScroll(rememberScrollState())
            .padding(horizontal = 21.dp, vertical = 17.dp),
            verticalArrangement = Arrangement.spacedBy(15.dp), content = content)
    }
}

@Composable
private fun HomeSection(
    api: TilthApi?, parcels: List<JSONObject>, alerts: List<JSONObject>, loading: Boolean, level: Int?, selectLevel: (Int?) -> Unit, add: (() -> Unit)?,
    openParcel: (Int) -> Unit, openAlerts: () -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    var site by rememberSaveable { mutableStateOf<String?>(null) }
    PanelHeading("Tus parcelas")
    if (loading) { CircularProgressIndicator(); return }
    if (parcels.isEmpty()) {
        Text("Todavía no hay parcelas para mostrar.", color = InkMuted)
    } else {
        OutlinedTextField(query, { query = it }, modifier = Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Buscar finca por nombre o cultivo") })
        val zones = parcels.map(::parcelSite).filter(String::isNotBlank).distinct().sorted()
        if (zones.isNotEmpty()) Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            FilterChip(site == null, { site = null }, label = { Text("Todos los sitios") })
            for (zone in zones) FilterChip(site == zone, { site = zone }, label = { Text(zone) })
        }
        val term = normalized(query.trim())
        val searched = parcels.filter { parcel ->
            (site == null || site == parcelSite(parcel)) &&
                listOf(parcel.string("name"), cropName(parcel.string("crop"))).any { normalized(it).contains(term) }
        }
        val counts = searched.groupingBy { parcelStatus(it, alerts).first }.eachCount()
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            if (level != null) FilterChip(false, { selectLevel(null) }, label = { Text("Ver todas") })
            for (state in listOf(3, 2, 1, 0)) {
                val count = counts[state] ?: 0
                if (count > 0 || level == state) {
                    FilterChip(level == state, { selectLevel(if (level == state) null else state) },
                        label = { Text("$count · ${statusFilterLabel(state)}") })
                }
            }
        }
        val byParcel = alerts.groupBy { it.optInt("parcel_id") }
        val sorted = searched.filter { level == null || parcelStatus(it, alerts).first == level }
            .sortedByDescending { parcelStatus(it, alerts).first }
        if (sorted.isEmpty()) Text("No hay parcelas con estos filtros.", color = InkMuted)
        val attention = sorted.filter { parcelStatus(it, alerts).first == 3 }
        val highlights = attention.ifEmpty { sorted.take(1) }
        if (attention.isNotEmpty()) Text("Necesitan atención", style = MaterialTheme.typography.titleLarge)
        for (parcel in highlights) key(parcel.optInt("id")) {
            val notices = byParcel[parcel.optInt("id")].orEmpty()
            HighlightedParcel(api, parcel, notices, parcelStatus(parcel, alerts)) { openParcel(parcel.optInt("id")) }
        }
        if (alerts.isNotEmpty()) TextButton(onClick = openAlerts) {
            Text(if (alerts.size == 1) "Ver 1 aviso activo" else "Ver ${alerts.size} avisos activos")
        }
        val remaining = sorted - highlights.toSet()
        if (remaining.isNotEmpty()) {
            Text("Otras parcelas", style = MaterialTheme.typography.titleLarge)
            Column {
                remaining.forEach { item ->
                    ParcelRow(item, parcelStatus(item, alerts)) { openParcel(item.optInt("id")) }
                }
            }
        }
    }
    if (add != null) OutlinedButton(onClick = add, shape = RoundedCornerShape(11.dp)) { Text("Añadir parcela") }
}

@Composable
private fun HighlightedParcel(api: TilthApi?, parcel: JSONObject, notices: List<JSONObject>, state: Pair<Int, String>, open: () -> Unit) {
    val label = notices.firstOrNull()?.string("title")?.ifBlank { null } ?: state.second
    val sensors = parcel.objects("sensors")
    val reading = sensors.firstOrNull { it.string("id") == notices.firstOrNull()?.string("sensor_id") }
        ?: sensors.firstOrNull { it.optBoolean("stale") || it.string("state") == "alerta" }
        ?: sensors.firstOrNull { it.string("type") == "humedad_suelo" && it.optJSONObject("last") != null }
        ?: sensors.firstOrNull { it.optJSONObject("last") != null }
    val value = reading?.optJSONObject("last")?.optDouble("value")
    val metric = if (reading != null && value != null && value.isFinite() && !reading.optBoolean("stale"))
        "${displayNumber(value)} ${reading.string("unit")} · ${sensorLabel(reading.string("type")).lowercase()}"
        else null
    val details = listOfNotNull(metric, parcelArea(parcel)).joinToString(" · ")
    Surface(onClick = open, modifier = Modifier.fillMaxWidth(), shape = FieldShape,
        color = Forest, contentColor = Color.White) {
        Box {
            ParcelPhoto(api, parcel, Modifier.matchParentSize())
            Column(
                Modifier.fillMaxWidth().heightIn(min = 200.dp)
                    .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xF3152318))))
                    .padding(17.dp), verticalArrangement = Arrangement.Bottom,
            ) {
                StateTag(state.first, if (notices.size > 1) "$label · ${notices.size} avisos" else label, onPhoto = true)
                Spacer(Modifier.height(7.dp))
                Text(parcel.string("name"), style = MaterialTheme.typography.headlineMedium, color = Color.White)
                if (details.isNotEmpty()) Text(details, color = Color.White)
            }
        }
    }
}

@Composable
internal fun ParcelRow(parcel: JSONObject, state: Pair<Int, String>? = null, open: () -> Unit) {
    HorizontalDivider(color = FieldLine)
    Surface(onClick = open, color = Color.Transparent, modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 69.dp).padding(vertical = 11.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(parcel.string("name"), style = MaterialTheme.typography.titleMedium)
                ParcelMetadata(parcel)
                if (state != null) StateTag(state.first, state.second)
            }
            Icon(painterResource(R.drawable.nav_chevron), null, Modifier.size(20.dp), tint = Forest)
        }
    }
}

@Composable
internal fun ParcelMetadata(parcel: JSONObject) {
    val info = listOfNotNull(parcel.string("location").ifBlank { null }, parcelArea(parcel)).joinToString(" · ")
    if (info.isNotBlank()) Text(info, color = InkMuted, style = MaterialTheme.typography.bodySmall)
}

private fun parcelSite(parcel: JSONObject): String = parcel.string("zone").ifBlank { parcel.string("location") }

private fun normalized(value: String): String =
    java.text.Normalizer.normalize(value.lowercase(Locale.ROOT), java.text.Normalizer.Form.NFD)
        .filterNot { Character.getType(it) == Character.NON_SPACING_MARK.toInt() }

internal fun parcelArea(parcel: JSONObject): String? =
    parcel.optDouble("area_ha").takeIf { it.isFinite() && it > 0 }?.let { "${displayNumber(it, 2)} ha" }

internal fun displayNumber(value: Double, digits: Int = 1): String =
    NumberFormat.getNumberInstance(Locale.forLanguageTag("es-ES")).apply { maximumFractionDigits = digits }.format(value)

internal fun countLabel(size: Int) = if (size > 99) "99+" else size.toString()

internal fun parcelStatus(parcel: JSONObject, alerts: List<JSONObject>): Pair<Int, String> {
    val list = parcel.objects("sensors")
    return when {
        alerts.any { it.optInt("parcel_id") == parcel.optInt("id") } ||
            list.any { it.optBoolean("stale") || it.string("state") == "alerta" } -> 3 to "Necesita atención"
        list.any { it.string("state") == "vigilar" } -> 2 to "Conviene vigilar"
        list.any { it.optJSONObject("last") != null } -> 1 to "En su punto"
        list.isEmpty() -> 0 to "Sin sensores"
        else -> 0 to "Sin lecturas"
    }
}
private fun parcelUpdated(parcel: JSONObject): String {
    val time = parcel.objects("sensors").mapNotNull { it.optJSONObject("last")?.string("timestamp") }.maxOrNull()
    return time?.let { "Última lectura: ${localTime(it)}" } ?: "Todavía no hay lecturas"
}

internal fun statusFilterLabel(level: Int): String = when (level) {
    3 -> "Con avisos"
    2 -> "Vigilar"
    1 -> "En su punto"
    else -> "Sin datos"
}
