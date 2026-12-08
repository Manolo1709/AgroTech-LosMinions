
package com.tilth.mobile

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.BoundsTransform
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ScrollState
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import org.json.JSONObject
import java.text.NumberFormat
import java.util.Locale

internal val FieldShape = RoundedCornerShape(24.dp)

private enum class Section(val title: String, val icon: Int) {
    Home("Inicio", R.drawable.nav_home),
    Alerts("Alertas", R.drawable.state_alerta),
    Map("Mapa", R.drawable.nav_map),
    Agenda("Agenda", R.drawable.nav_calendar),
}

private data class FieldScreen(val tab: Section, val page: String, val parcel: Int?, val sensor: String?)

@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
internal fun DashboardScreen(
    api: TilthApi?, username: String, isAdmin: Boolean, canWrite: Boolean, dashboard: JSONObject?, offline: Boolean, message: String,
    busy: Boolean, pushEnabled: Boolean, enablePush: () -> Unit, refresh: () -> Unit,
    logout: () -> Unit, submit: Submit, createParcel: CreateParcel, notificationParcel: Int?, consumeNotification: () -> Unit,
    visits: VisitBook,
    places: ParcelPlaces,
    dark: Boolean, changeTheme: () -> Unit,
    changePassword: ((String, String) -> Unit)? = null,
    testNotification: ((Int) -> Unit)? = null,
) {
    var tab by rememberSaveable { mutableStateOf(Section.Home) }
    var page by rememberSaveable { mutableStateOf("main") }
    var selected by rememberSaveable { mutableStateOf<Int?>(null) }
    var parcelReturn by rememberSaveable { mutableStateOf("main") }
    var editPhoto by remember { mutableStateOf(false) }
    var photoUpdate by remember { mutableIntStateOf(0) }
    var selectedSensor by rememberSaveable { mutableStateOf<String?>(null) }
    var historyAlert by rememberSaveable { mutableStateOf<String?>(null) }
    var wateringEvent by rememberSaveable { mutableIntStateOf(0) }
    var wateringReturn by rememberSaveable { mutableStateOf("journal") }
    var visitKey by rememberSaveable { mutableStateOf("") }
    var createdParcel by rememberSaveable { mutableStateOf<Int?>(null) }
    var newHolding by rememberSaveable { mutableStateOf<Int?>(null) }
    var mailRetryAt by rememberSaveable { mutableLongStateOf(0L) }
    var accountMenu by remember { mutableStateOf(false) }
    var displayName by rememberSaveable { mutableStateOf("") }
    var alertFilter by rememberSaveable { mutableStateOf("active") }
    var basemap by rememberSaveable { mutableStateOf(Basemap.Satellite) }
    var mapParcel by rememberSaveable { mutableStateOf<Int?>(null) }
    var mapSensor by rememberSaveable { mutableStateOf<String?>(null) }
    var mapLevel by rememberSaveable { mutableStateOf<Int?>(null) }
    var mapCrop by rememberSaveable { mutableStateOf<String?>(null) }
    var homeLevel by rememberSaveable { mutableStateOf<Int?>(null) }
    val demo = api == null
    val parcels = dashboard?.objects("parcels").orEmpty()
    val visibleVisits = parcels.map { it.optInt("id") }.toSet()
    var mapRevision by remember { mutableIntStateOf(0) }
    val parcelIndex = rememberParcelMapIndex(api, visibleVisits, offline,
        page == "main" && tab == Section.Home, page == "main" && tab == Section.Map, mapRevision)
    val active = dashboard?.objects("open_alerts").orEmpty()
    val sharedServer = parcels.firstOrNull()?.has("permissions") != true
    val canCreate = !offline && !busy && dashboard != null && (demo || isAdmin || !sharedServer)
    val mainScreenState = rememberSaveableStateHolder()
    val destination = FieldScreen(
        tab, page, selected.takeUnless { page in setOf("account", "main", "create", "map-create", "manage-create", "organization-create", "organization", "management") },
        selectedSensor.takeIf { page in setOf("history", "alert-history", "limits") },
    )
    val back = {
        page = when (page) {
            "manage-edit", "manage-create" -> "management"
            "organization-create" -> "organization"
            "detail" -> parcelReturn
            "edit", "limits", "link", "access", "history", "weather", "journal", "water", "treatments", "export", "twin", "admin-parcel" -> "detail"
            "watering-response" -> wateringReturn
            "visit" -> "visits"
            else -> "main"
        }
    }
    val openParcel: (Int) -> Unit = { editPhoto = false; parcelReturn = "main"; selected = it; page = "detail" }
    val seeAlert: (Int, () -> Unit) -> Unit = { id, done -> submit("/alerts/$id/ack", "POST", null, done) }
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(api, offline, visits.version, lifecycle, visibleVisits) {
        if (api == null || offline) return@LaunchedEffect
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (true) {
                visits.sync(api, visibleVisits)
                delay(45_000)
            }
        }
    }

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

    val photoCache = remember(api) { ParcelPhotoCache() }
    TilthFieldTheme(dark) {
        CompositionLocalProvider(LocalParcelPhotos provides photoCache) {
            Scaffold(
                containerColor = FieldBackground,
                bottomBar = {
                    Surface(color = FieldBackground) {
                        Surface(
                            color = FieldPaper, shape = RoundedCornerShape(28.dp),
                            border = BorderStroke(1.dp, FieldLine),
                            modifier = Modifier.fillMaxWidth().navigationBarsPadding().padding(horizontal = 14.dp, vertical = 7.dp),
                            shadowElevation = 2.dp,
                        ) {
                            BoxWithConstraints(Modifier.fillMaxWidth().padding(5.dp)) {
                                val gap = 3.dp
                                val tabWidth = (maxWidth - gap * (Section.entries.size - 1)) / Section.entries.size
                                val offset by animateDpAsState((tabWidth + gap) * tab.ordinal,
                                    tween(ScreenDuration), label = "Indicador de pestaña")
                                Box(Modifier.matchParentSize()) {
                                    Box(Modifier.offset(x = offset).width(tabWidth).fillMaxHeight()
                                        .clip(FieldRounded).background(LeafTint))
                                }
                                Row(Modifier.fillMaxWidth().selectableGroup(), horizontalArrangement = Arrangement.spacedBy(gap)) {
                                    for (section in Section.entries) {
                                        val selectedTab = tab == section
                                        val iconScale by animateFloatAsState(if (selectedTab) 1.10f else 1f,
                                            tween(ShortMotion), label = "Icono de pestaña")
                                        Column(
                                            Modifier.weight(1f).clip(FieldRounded)
                                                .selectable(selectedTab, role = Role.Tab, onClick = { tab = section; page = "main" })
                                                .heightIn(min = 60.dp).padding(horizontal = 2.dp, vertical = 6.dp),
                                            horizontalAlignment = Alignment.CenterHorizontally,
                                            verticalArrangement = Arrangement.spacedBy(3.dp, Alignment.CenterVertically),
                                        ) {
                                            val icon = Modifier.size(21.dp).graphicsLayer {
                                                scaleX = iconScale
                                                scaleY = iconScale
                                            }
                                            if (section == Section.Alerts && active.isNotEmpty()) BadgedBox(
                                                badge = { Badge(containerColor = FieldClay, contentColor = Color.White) { Text(countLabel(active.size)) } },
                                            ) { Icon(painterResource(section.icon), null, icon, tint = Forest) }
                                            else Icon(painterResource(section.icon), null, icon, tint = Forest)
                                            Text(section.title, style = MaterialTheme.typography.labelMedium,
                                                textAlign = androidx.compose.ui.text.style.TextAlign.Center, color = Forest)
                                        }
                                    }
                                }
                            }
                        }
                    }
                },
            ) { padding ->
                Box(Modifier.fillMaxSize().padding(padding).consumeWindowInsets(padding).clipToBounds()) {
                    SharedTransitionLayout(Modifier.fillMaxSize()) {
                        val shared = this
                        AnimatedContent(
                            targetState = destination,
                            modifier = Modifier.fillMaxSize(),
                            transitionSpec = {
                                if (initialState.tab != targetState.tab) {
                                    screenMotion(if (targetState.tab.ordinal > initialState.tab.ordinal) 1 else -1)
                                } else {
                                    val from = initialState.page
                                    val to = targetState.page
                                    val returning = to == "main" ||
                                        (to == "detail" && from != "main") || (to == "management" && from.startsWith("manage-"))
                                    screenMotion(if (returning) -1 else 1, vertical = true)
                                }
                            },
                            label = "Navegación de Tilth",
                        ) { (shownTab, shownPage, parcelId, sensorId) ->
                            val stage = this
                            val photoMotion: @Composable (Modifier, Int) -> Modifier = { base, id ->
                                with(shared) {
                                    base.sharedElement(
                                        sharedContentState = rememberSharedContentState("foto-$id"),
                                        animatedVisibilityScope = stage,
                                        boundsTransform = BoundsTransform { _, _ ->
                                            tween(690, easing = TilthEase)
                                        },
                                        clipInOverlayDuringTransition = OverlayClip(FieldShape),
                                    )
                                }
                            }
                            val parcel = parcels.firstOrNull { it.optInt("id") == parcelId }
                            val sensor = parcel?.objects("sensors")?.firstOrNull { it.string("id") == sensorId }
                            val permissions = parcel?.optJSONObject("permissions")
                            val canEditParcel = permissions?.optBoolean("edit_parcel") ?: isAdmin
                            val canEditLimits = permissions?.optBoolean("edit_limits") == true
                            val canLinkSensors = parcel?.allowsParcelAction("link_sensors", isAdmin) == true
                            val canWriteHere = parcel?.allowsParcelAction("write", canWrite || demo) ?: false
                            val id = parcel?.optInt("id")
                            val body: @Composable () -> Unit = {
                                if (shownPage == "twin" && parcel != null) {
                                    ParcelTwin(api, parcel, isAdmin, offline, dark, back) {
                                        mapParcel = id
                                        mapSensor = null
                                        mapLevel = null
                                        mapCrop = null
                                        tab = Section.Map
                                        page = "main"
                                    }
                                } else if (shownPage == "main" && shownTab == Section.Map && dashboard == null && !offline) {
                                    Column(Modifier.fillMaxSize().padding(16.dp)) { FieldLoading("Cargando mapa…", cards = 1) }
                                } else if (shownPage == "main" && shownTab == Section.Map) {
                                    ParcelsMapSection(
                                        api, parcels, parcelIndex, { mapRevision++ }, active, offline, basemap,
                                        { basemap = it }, mapParcel,
                                        { mapParcel = it; mapSensor = null },
                                        mapLevel, { mapLevel = it; mapParcel = null }, mapCrop, { mapCrop = it; mapParcel = null }, openParcel,
                                        isAdmin && !busy, submit, if (canCreate) ({ page = "map-create" }) else null,
                                        createdParcel, { createdParcel = null }, photoMotion, mapSensor, { mapSensor = null },
                                        { page = "sensors" }, dark, changeTheme,
                                        api?.accountPreferenceKey(username) ?: "demo",
                                    )
                                } else FieldPage { scroll ->
                                    if (shownPage == "main") {
                                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.SpaceBetween) {
                                            Image(painterResource(if (dark) R.drawable.tilth_wordmark else R.drawable.tilth_wordmark_light), "Tilth", Modifier.size(99.dp, 34.dp))
                                            Row(verticalAlignment = Alignment.CenterVertically) {
                                                ThemeButton(dark, changeTheme)
                                                if (demo) TextButton(onClick = logout) { Text("Salir de la demo") }
                                                else Box {
                                                    FieldAction(onClick = { accountMenu = true }) { Text("Cuenta") }
                                                    DropdownMenu(expanded = accountMenu, onDismissRequest = { accountMenu = false }) {
                                                        DropdownMenuItem(text = { Text(displayName.ifBlank { username }) }, enabled = false, onClick = {})
                                                        DropdownMenuItem(text = { Text("Mi cuenta") },
                                                            onClick = { accountMenu = false; page = "account" })
                                                        if (isAdmin) DropdownMenuItem(text = { Text("Gestión") },
                                                            leadingIcon = { Icon(painterResource(R.drawable.nav_settings), null) },
                                                            onClick = { accountMenu = false; page = "management" })
                                                        DropdownMenuItem(text = { Text("Organización") },
                                                            leadingIcon = { Icon(painterResource(R.drawable.nav_organization), null) },
                                                            onClick = { accountMenu = false; page = "organization" })
                                                        if (pushEnabled) DropdownMenuItem(text = { Text("Activar notificaciones") },
                                                            onClick = { accountMenu = false; enablePush() })
                                                        DropdownMenuItem(text = { Text("Cerrar sesión") },
                                                            onClick = { accountMenu = false; logout() })
                                                    }
                                                }
                                            }
                                        }
                                        if (demo) {
                                            Text("Datos de demostración", style = MaterialTheme.typography.labelMedium, color = InkMuted)
                                        }
                                    } else FieldAction(onClick = back) { Text("‹  Atrás") }
                                    AnimatedVisibility(offline, enter = panelEnter(), exit = panelExit()) {
                                        Surface(shape = FieldShape, color = MaterialTheme.colorScheme.errorContainer, contentColor = MaterialTheme.colorScheme.onErrorContainer) {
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
                                            api, parcels, parcelIndex, active, dashboard == null && !offline, homeLevel, { homeLevel = it },
                                            if (canCreate) ({ page = "create" }) else null,
                                            openParcel, scroll, photoMotion,
                                            { alertFilter = "active"; tab = Section.Alerts },
                                            { page = "sensors" }, { page = "organization" },
                                        )
                                        shownPage == "main" && shownTab == Section.Agenda -> FieldAgenda(
                                            api, parcels, offline, busy, canWrite || demo, dashboard?.string("generated_at").orEmpty(),
                                            submit, openParcel, message,
                                        )
                                        shownPage == "sensors" -> FieldSensors(
                                            parcels, api, dashboard?.string("generated_at").orEmpty(),
                                        ) { parcel, sensor ->
                                            mapLevel = null
                                            mapCrop = null
                                            mapParcel = parcel
                                            mapSensor = sensor
                                            tab = Section.Map
                                            page = "main"
                                        }
                                        shownPage == "main" && shownTab == Section.Alerts -> {
                                            FieldAction(onClick = { page = "alert-email" }) { Text("Avisos por correo") }
                                            FieldAction(onClick = { page = "visits" }) { Text("Revisiones de campo") }
                                            AlertsSection(
                                            api, dashboard, offline, busy, alertFilter, { alertFilter = it }, openParcel, seeAlert, testNotification,
                                            canWrite || demo, sharedServer, { alert ->
                                                selected = alert.optInt("parcel_id")
                                                selectedSensor = alert.string("sensor_id")
                                                historyAlert = alert.toString()
                                                page = "alert-history"
                                            }, { alert, item ->
                                                val key = visits.keep(alert, item)
                                                if (key == null) page = "visits"
                                                else { visitKey = key; page = "visit" }
                                            }, { parcelId, done ->
                                                val suffix = parcelId.takeIf { it > 0 }?.let { "?parcel_id=$it" }.orEmpty()
                                                submit("/alerts/ack-all$suffix", "POST", null, done)
                                            },
                                            )
                                        }
                                        shownPage == "account" && api != null && changePassword != null ->
                                            PersonalAccount(api, username, offline, busy, submit, changePassword) { displayName = it }
                                        shownPage == "alert-email" -> AlertEmail(api, offline, mailRetryAt) { mailRetryAt = it }
                                        shownPage == "organization" && api != null ->
                                            FarmOrganization(api, !offline, !offline && !busy, isAdmin, submit, message,
                                                { id -> openParcel(id); parcelReturn = "organization" }) { holding ->
                                                newHolding = holding
                                                page = "organization-create"
                                            }
                                        shownPage == "visits" -> VisitList(visits, offline, visibleVisits) { visitKey = it; page = "visit" }
                                        shownPage == "visit" -> VisitDetail(api, offline, visits, visitKey, visibleVisits) { page = "visits" }
                                        shownPage in setOf("create", "manage-create", "map-create", "organization-create") ||
                                            (api != null && shownPage in setOf("edit", "manage-edit") && parcel != null && canEditParcel) ->
                                            ParcelForm(api, parcel.takeIf { shownPage.endsWith("edit") },
                                                !offline && !busy, submit, {
                                                    if (shownPage == "map-create") {
                                                        mapLevel = null
                                                        mapCrop = null
                                                        mapParcel = null
                                                    }
                                                    if (shownPage == "create") homeLevel = null
                                                    back()
                                                }, sharedServer, refresh, createParcel, { newId ->
                                                    if (newId == null) back()
                                                    else {
                                                        mapLevel = null
                                                        mapCrop = null
                                                        mapParcel = newId
                                                        mapSensor = null
                                                        createdParcel = newId
                                                        tab = Section.Map
                                                        page = "main"
                                                    }
                                                },
                                                places = places, visibleParcels = parcels,
                                                nearby = parcels.firstOrNull { it.optInt("id") == mapParcel },
                                                holdingId = newHolding.takeIf { shownPage == "organization-create" })
                                        api != null && shownPage == "management" && isAdmin ->
                                            Management(api, username, parcels, !offline && !busy, submit, { page = "manage-create" }) {
                                                selected = it
                                                page = "manage-edit"
                                            }
                                        parcel == null || id == null -> {
                                            if (dashboard == null && !offline) FieldLoading("Cargando la parcela…")
                                            else Text("Esta parcela ya no está disponible.")
                                        }
                                        shownPage == "access" && api != null && canEditParcel ->
                                            FarmAccess(api, AccessTarget("parcel", id, parcel.string("name")),
                                                !offline, !offline && !busy, isAdmin, submit, message)
                                        shownPage == "link" && canLinkSensors -> LinkForm(id, !offline && !busy, submit, back)
                                        shownPage == "limits" && api != null && sensor != null && canEditLimits ->
                                            LimitsForm(api, id, sensor, !offline && !busy, submit, back)
                                        shownPage == "history" && sensor != null -> SensorHistory(api, sensor, offline)
                                        shownPage == "alert-history" -> {
                                            if (sensor == null) Text("Este sensor ya no está disponible en la parcela.")
                                            else SensorHistory(api, sensor, offline, historyAlert?.let(::JSONObject))
                                        }
                                        shownPage == "weather" -> ForecastCard(api, parcel, offline)
                                        shownPage == "export" -> ParcelExport(api, parcel, dashboard?.string("generated_at").orEmpty(), offline)
                                        shownPage == "journal" -> ParcelJournal(api, parcel, canWriteHere, isAdmin, !offline && !busy,
                                            submit, dashboard?.string("generated_at").orEmpty(), { page = "treatments" }) {
                                            wateringEvent = it
                                            wateringReturn = "journal"
                                            page = "watering-response"
                                        }
                                        shownPage == "watering-response" -> WateringResponse(api, parcel, wateringEvent, offline) { sensor ->
                                            mapLevel = null
                                            mapCrop = null
                                            mapParcel = id
                                            mapSensor = sensor
                                            tab = Section.Map
                                            page = "main"
                                        }
                                        shownPage == "water" -> ParcelWaterSummary(api, parcel, offline, dashboard?.string("generated_at").orEmpty())
                                        shownPage == "treatments" -> FieldAgenda(api, listOf(parcel), offline, busy, canWriteHere,
                                            dashboard?.string("generated_at").orEmpty(), submit, openParcel, message, id)
                                        shownPage == "admin-parcel" && api != null && canLinkSensors ->
                                            ManageParcelSensors(api, parcel, !offline && !busy, isAdmin, message, submit) {
                                                selected = null
                                                page = "management"
                                            }
                                        shownPage == "detail" -> {
                                            FieldReveal(70) {
                                                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                                    ParcelPhoto(api, parcel, photoMotion(Modifier.size(78.dp), id).clip(FieldShape),
                                                        version = photoUpdate.takeIf { it > 0 }?.toString().orEmpty())
                                                    Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                                        PanelHeading(parcel.string("name"))
                                                        ParcelMetadata(parcel)
                                                    }
                                                    if (api != null && canEditParcel) FilledTonalIconButton(
                                                        enabled = !offline && !busy, onClick = { editPhoto = true },
                                                        modifier = Modifier.size(48.dp),
                                                    ) { Icon(painterResource(R.drawable.nav_edit), "Editar foto de la parcela") }
                                                }
                                            }
                                            FieldReveal(150) {
                                                Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
                                                    val status = parcelStatus(parcel, active)
                                                    StateTag(status.first, status.second)
                                                    Text(parcelUpdated(parcel), color = InkMuted, style = MaterialTheme.typography.labelMedium)
                                                }
                                            }
                                            if (editPhoto && api != null && canEditParcel) ParcelPhotoDialog(
                                                api, parcel, !offline && !busy, sharedServer, message, submit,
                                                { editPhoto = false }) {
                                                    photoUpdate++
                                                    refresh()
                                                }
                                            FieldAction(onClick = { page = "twin" }) { Text("Ver finca en 3D") }
                                            FieldReveal(225, Modifier.fillMaxWidth()) { IrrigationCard(api, parcel, offline) }
                                            FieldAction(onClick = { page = "weather" }) { Text("Tiempo · 7 días") }
                                            FieldAction(onClick = { page = "export" }) { Text("Descargar datos e informe") }
                                            FieldAction(onClick = { page = "journal" }) { Text("Diario de la parcela") }
                                            FieldAction(onClick = { page = "water" }) { Text("Agua aplicada") }
                                            FieldAction(onClick = { page = "treatments" }) { Text("Agenda de la parcela") }
                                            val sensors = parcel.objects("sensors")
                                            if (sensors.isEmpty()) Text("Sin sensores")
                                            for (item in sensors) {
                                                FieldSensorCard(item, !offline && !busy && canEditLimits,
                                                    fieldClock(api, dashboard?.string("generated_at").orEmpty()), demo,
                                                    history = { selectedSensor = item.string("id"); page = "history" },
                                                    edit = { selectedSensor = item.string("id"); page = "limits" },
                                                )
                                            }
                                            if (api != null && canEditParcel) BigButton("Editar parcela", !offline && !busy) { page = "edit" }
                                            if (api != null && canLinkSensors) FieldAction(onClick = { page = "admin-parcel" },
                                                enabled = !offline && !busy) { Text("Administrar sensores") }
                                            if (canLinkSensors) FieldAction(onClick = { page = "link" },
                                                enabled = !offline && !busy) { Text("Vincular sensor") }
                                            if (api != null && canEditParcel) FieldAction(onClick = { page = "access" }, enabled = !offline && !busy) {
                                                Text("Gestionar permisos")
                                            }
                                        }
                                    }
                                }
                            }
                            when (shownPage) {
                                "main" -> mainScreenState.SaveableStateProvider(shownTab.name, body)
                                "organization" -> mainScreenState.SaveableStateProvider("organization", body)
                                else -> body()
                            }
                        }
                    }
                    ChapterSweep(tab.ordinal, Modifier.matchParentSize())
                }
            }
        }
    }
}

@Composable
private fun FieldPage(content: @Composable ColumnScope.(ScrollState) -> Unit) {
    val scroll = rememberScrollState()
    Box(Modifier.fillMaxSize().imePadding(), contentAlignment = Alignment.TopCenter) {
        Column(Modifier.widthIn(max = 600.dp).fillMaxSize().verticalScroll(scroll)
            .padding(horizontal = 21.dp, vertical = 17.dp),
            verticalArrangement = Arrangement.spacedBy(15.dp)) { content(scroll) }
    }
}

@Composable
private fun HomeSection(
    api: TilthApi?, parcels: List<JSONObject>, index: ParcelMapIndex, alerts: List<JSONObject>, loading: Boolean, level: Int?, selectLevel: (Int?) -> Unit, add: (() -> Unit)?,
    openParcel: (Int) -> Unit, scroll: ScrollState, photoMotion: @Composable (Modifier, Int) -> Modifier,
    openAlerts: () -> Unit, openSensors: () -> Unit, openOrganization: () -> Unit,
) {
    var query by rememberSaveable { mutableStateOf("") }
    var site by rememberSaveable { mutableStateOf<String?>(null) }
    var collection by rememberSaveable { mutableStateOf<String?>(null) }
    val collections = index.visibleCollections(parcels.map { it.optInt("id") }.toSet())
    val picked = collection?.takeIf { key -> collections.any { it.key == key } }
    if (loading) { FieldLoading("Cargando tu campo…"); return }
    FieldSummary(parcels, alerts.count { !it.optBoolean("acknowledged") }, { scroll.value }, openAlerts, openSensors)
    if (add != null) BigButton("Nueva parcela", onClick = add)
    if (parcels.isEmpty()) {
        Text("Todavía no hay parcelas para mostrar.", color = InkMuted)
        if (api != null) FieldAction(onClick = openOrganization) { Text("Abrir Organización") }
    } else {
        OutlinedTextField(query, { query = it.take(100) }, modifier = Modifier.fillMaxWidth(), singleLine = true,
            label = { Text("Buscar parcela, cultivo o carpeta") },
            leadingIcon = { Icon(painterResource(R.drawable.nav_search), null, Modifier.size(22.dp)) },
            shape = FieldRounded)
        val zones = placeOptions(parcels.map(::parcelSite))
        val siteFilter = site?.let(::placeKey)?.takeIf { key -> zones.any { placeKey(it) == key } }
        if (zones.isNotEmpty()) ParcelChoice("Filtrar por zona o localidad", siteFilter.orEmpty(),
            zones.map { placeKey(it) to it }, "Todos los sitios", { site = it.ifBlank { null } })
        val term = parcelSearchKey(query)
        if (collections.isNotEmpty()) {
            ParcelChoice("Carpeta o grupo", picked.orEmpty(), collections.map { it.key to it.path },
                "Todas las carpetas y grupos", { collection = it.ifBlank { null } })
        }
        if (term.isNotBlank()) {
            val suggestions = collections.filter { it.key != picked && parcelSearchKey(it.path).contains(term) }.take(3)
            for (suggestion in suggestions) FieldAction(onClick = { collection = suggestion.key; query = "" }) {
                Text(suggestion.path)
            }
        }
        val searched = parcels.filter { parcel ->
            val folders = index.collectionsFor(parcel.optInt("id"))
            (siteFilter == null || siteFilter == placeKey(parcelSite(parcel))) &&
                (picked == null || folders.any { it.key == picked }) &&
                (listOf(parcel.string("name"), cropName(parcel.string("crop")), parcel.string("location"),
                    parcel.string("zone")) + folders.map(ParcelCollection::path)).any { parcelSearchKey(it).contains(term) }
        }
        val counts = searched.groupingBy { parcelStatus(it, alerts).first }.eachCount()
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
            if (level != null) FieldFilter(false, { selectLevel(null) }, label = { Text("Ver todas") })
            for (state in listOf(3, 2, 1, 0)) {
                val count = counts[state] ?: 0
                if (count > 0 || level == state) {
                    FieldFilter(level == state, { selectLevel(if (level == state) null else state) },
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
            HighlightedParcel(api, parcel, notices, parcelStatus(parcel, alerts), photoMotion, index.label(parcel.optInt("id"))) { openParcel(parcel.optInt("id")) }
        }
        val remaining = sorted - highlights.toSet()
        if (remaining.isNotEmpty()) {
            Text("Otras parcelas", style = MaterialTheme.typography.titleLarge)
            Column(verticalArrangement = Arrangement.spacedBy(9.dp)) {
                remaining.forEachIndexed { position, item ->
                    val id = item.optInt("id")
                    key(id) {
                        FieldReveal(delayMillis = position % 3 * 65, modifier = Modifier.fillMaxWidth(), onScroll = true) {
                            ParcelRow(item, parcelStatus(item, alerts), collectionPath = index.label(id), photo = {
                                ParcelPhoto(api, item, photoMotion(Modifier.size(64.dp), id).clip(FieldShape))
                            }) { openParcel(id) }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun HighlightedParcel(
    api: TilthApi?, parcel: JSONObject, notices: List<JSONObject>, state: Pair<Int, String>,
    photoMotion: @Composable (Modifier, Int) -> Modifier, collectionPath: String?, open: () -> Unit,
) {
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
    val details = listOfNotNull(parcel.string("crop").takeIf(String::isNotBlank)?.let(::cropName),
        metric, parcelArea(parcel), collectionPath).joinToString(" · ")
    Surface(onClick = open, modifier = Modifier.fillMaxWidth(), shape = FieldShape,
        color = Forest, contentColor = MaterialTheme.colorScheme.onPrimary) {
        Box {
            ParcelPhoto(api, parcel, photoMotion(Modifier.matchParentSize(), parcel.optInt("id")).clip(FieldShape))
            Column(
                Modifier.fillMaxWidth().heightIn(min = 200.dp)
                    .background(Brush.verticalGradient(listOf(Color.Transparent, Color(0xF3152318))))
                    .padding(17.dp), verticalArrangement = Arrangement.Bottom,
            ) {
                StateTag(state.first, if (notices.size > 1) "$label · ${notices.size} avisos" else label, onPhoto = true)
                Spacer(Modifier.height(7.dp))
                FieldReveal(130, onScroll = true) {
                    Text(parcel.string("name"), style = MaterialTheme.typography.headlineMedium, color = Color.White)
                }
                if (details.isNotEmpty()) FieldReveal(210, onScroll = true) { Text(details, color = Color.White) }
            }
        }
    }
}

@Composable
internal fun ParcelRow(
    parcel: JSONObject, state: Pair<Int, String>? = null, photo: (@Composable () -> Unit)? = null,
    collectionPath: String? = null, open: () -> Unit,
) {
    Surface(onClick = open, color = FieldPaper, shape = FieldShape,
        border = BorderStroke(1.dp, FieldLine), modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 69.dp).padding(horizontal = 16.dp, vertical = 11.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            photo?.invoke()
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(parcel.string("name"), style = MaterialTheme.typography.titleMedium)
                ParcelMetadata(parcel)
                if (collectionPath != null) Text(collectionPath, color = Forest, style = MaterialTheme.typography.labelMedium)
                if (state != null) StateTag(state.first, state.second)
            }
            Icon(painterResource(R.drawable.nav_chevron), null, Modifier.size(20.dp), tint = Forest)
        }
    }
}

@Composable
internal fun ParcelMetadata(parcel: JSONObject) {
    val info = listOfNotNull(parcel.string("location").ifBlank { null },
        parcel.string("crop").takeIf(String::isNotBlank)?.let(::cropName), parcelArea(parcel)).joinToString(" · ")
    if (info.isNotBlank()) Text(info, color = InkMuted, style = MaterialTheme.typography.bodySmall)
}

private fun parcelSite(parcel: JSONObject): String = parcel.string("zone").ifBlank { parcel.string("location") }

internal fun parcelArea(parcel: JSONObject): String? =
    parcel.optDouble("area_ha").takeIf { it.isFinite() && it > 0 }?.let(::areaLabel)

internal fun areaLabel(hectares: Double): String =
    if (hectares < .01) "${displayNumber(hectares * 10_000, 1)} m²"
    else "${displayNumber(hectares, 3)} ha"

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

internal fun JSONObject.allowsParcelAction(action: String, legacy: Boolean): Boolean =
    optJSONObject("permissions")?.takeIf { it.has(action) }?.optBoolean(action) ?: legacy
