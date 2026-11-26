
package com.tilth.mobile

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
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
    api: TilthApi?, username: String, isAdmin: Boolean, dashboard: JSONObject?, offline: Boolean, message: String,
    busy: Boolean, pushEnabled: Boolean, enablePush: () -> Unit, refresh: () -> Unit,
    logout: () -> Unit, submit: Submit,
) {
    var tab by rememberSaveable { mutableStateOf(Section.Home) }
    var page by rememberSaveable { mutableStateOf("main") }
    var selected by rememberSaveable { mutableStateOf<Int?>(null) }
    var selectedSensor by rememberSaveable { mutableStateOf<String?>(null) }
    var accountMenu by remember { mutableStateOf(false) }
    var alertFilter by rememberSaveable { mutableStateOf("active") }
    var basemap by rememberSaveable { mutableStateOf(Basemap.Satellite) }
    var mapParcel by rememberSaveable { mutableStateOf<Int?>(null) }
    val demo = api == null
    val parcels = dashboard?.objects("parcels").orEmpty()
    val active = dashboard?.objects("open_alerts").orEmpty()
    val parcel = parcels.firstOrNull { it.optInt("id") == selected }
    val sensor = parcel?.objects("sensors")?.firstOrNull { it.string("id") == selectedSensor }
    val permissions = parcel?.optJSONObject("permissions") ?: JSONObject()
    val id = parcel?.optInt("id")
    val back = {
        page = if (page in listOf("edit", "limits", "link", "access")) "detail" else "main"
    }
    val openParcel: (Int) -> Unit = { selected = it; page = "detail" }
    val seeAlert: (Int) -> Unit = { submit("/alerts/$it/ack", "POST", null) {} }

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
                                TextButton(onClick = { accountMenu = true }) { Text("Cuenta") }
                                DropdownMenu(expanded = accountMenu, onDismissRequest = { accountMenu = false }) {
                                    DropdownMenuItem(text = { Text(username) }, enabled = false, onClick = {})
                                    if (isAdmin) DropdownMenuItem(text = { Text("Crear cuenta") },
                                        onClick = { accountMenu = false; page = "accounts" })
                                    if (pushEnabled) DropdownMenuItem(text = { Text("Activar notificaciones") },
                                        onClick = { accountMenu = false; enablePush() })
                                    DropdownMenuItem(text = { Text("Cerrar sesión") },
                                        onClick = { accountMenu = false; logout() })
                                }
                            }
                        }
                        if (demo) Text("Datos de demostración", style = MaterialTheme.typography.labelMedium, color = InkMuted)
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
                            parcels, active, dashboard == null && !offline,
                            if (!demo && !offline && !busy && dashboard != null) ({ page = "create" }) else null,
                            openParcel,
                            { alertFilter = "active"; tab = Section.Alerts },
                        )
                        shownPage == "main" && shownTab == Section.Alerts -> AlertsSection(
                            api, dashboard, offline, busy, alertFilter, { alertFilter = it }, openParcel, seeAlert,
                        )
                        shownPage == "main" && shownTab == Section.Map -> ParcelsMapSection(
                            api, parcels, offline, basemap, { basemap = it }, mapParcel, { mapParcel = it }, openParcel,
                        )
                        api != null && (shownPage == "create" || (shownPage == "edit" && parcel != null)) ->
                            ParcelForm(api, if (shownPage == "edit") parcel else null, !offline && !busy, submit, back)
                        shownPage == "accounts" && isAdmin -> AccountForm(!offline && !busy, submit, back)
                        parcel == null || id == null -> Text("Esta parcela ya no está disponible.")
                        shownPage == "access" && api != null && isAdmin -> AccessForm(api, id, !offline && !busy, submit)
                        shownPage == "link" && permissions.optBoolean("link_sensors") -> LinkForm(id, !offline && !busy, submit, back)
                        shownPage == "limits" && api != null && sensor != null && permissions.optBoolean("edit_limits") ->
                            LimitsForm(api, id, sensor, !offline && !busy, submit, back)
                        shownPage == "detail" -> {
                            PanelHeading(parcel.string("name"))
                            ParcelMetadata(parcel)
                            val status = parcelStatus(parcel, active)
                            StateTag(status.first, status.second)
                            Text(parcelUpdated(parcel), color = InkMuted, style = MaterialTheme.typography.labelMedium)
                            val sensors = parcel.objects("sensors")
                            if (sensors.isEmpty()) Text("Sin sensores")
                            for (item in sensors) {
                                FieldSensorCard(item, !offline && !busy && permissions.optBoolean("edit_limits")) {
                                    selectedSensor = item.string("id")
                                    page = "limits"
                                }
                            }
                            if (permissions.optBoolean("edit_parcel")) BigButton("Editar parcela", !offline && !busy) { page = "edit" }
                            if (permissions.optBoolean("link_sensors")) OutlinedButton(onClick = { page = "link" },
                                enabled = !offline && !busy) { Text("Vincular sensor") }
                            if (isAdmin) OutlinedButton(onClick = { page = "access" }, enabled = !offline && !busy) {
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
    parcels: List<JSONObject>, alerts: List<JSONObject>, loading: Boolean, add: (() -> Unit)?,
    openParcel: (Int) -> Unit, openAlerts: () -> Unit,
) {
    PanelHeading("Tus parcelas")
    if (loading) { CircularProgressIndicator(); return }
    if (parcels.isEmpty()) {
        Text("Todavía no hay parcelas para mostrar.", color = InkMuted)
    } else {
        val byParcel = alerts.groupBy { it.optInt("parcel_id") }
        val sorted = parcels.sortedByDescending { parcelStatus(it, alerts).first }
        val attention = sorted.filter { parcelStatus(it, alerts).first == 3 }
        val highlights = attention.ifEmpty { sorted.take(1) }
        if (attention.isNotEmpty()) Text("Necesitan atención", style = MaterialTheme.typography.titleLarge)
        for (parcel in highlights) key(parcel.optInt("id")) {
            val notices = byParcel[parcel.optInt("id")].orEmpty()
            HighlightedParcel(parcel, notices, parcelStatus(parcel, alerts)) { openParcel(parcel.optInt("id")) }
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
private fun HighlightedParcel(parcel: JSONObject, notices: List<JSONObject>, state: Pair<Int, String>, open: () -> Unit) {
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
            ParcelPhoto(parcel, Modifier.matchParentSize())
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

internal fun parcelArea(parcel: JSONObject): String? =
    parcel.optDouble("area_ha").takeIf { it.isFinite() && it > 0 }?.let { "${displayNumber(it, 2)} ha" }

internal fun displayNumber(value: Double, digits: Int = 1): String =
    NumberFormat.getNumberInstance(Locale.forLanguageTag("es-ES")).apply { maximumFractionDigits = digits }.format(value)

internal fun countLabel(size: Int) = if (size > 99) "99+" else size.toString()

private fun parcelStatus(parcel: JSONObject, alerts: List<JSONObject>): Pair<Int, String> {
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
