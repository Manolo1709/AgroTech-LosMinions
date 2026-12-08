package com.tilth.mobile

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONArray
import org.json.JSONObject

internal data class AccessTarget(val scope: String, val id: Int, val name: String)
private data class OrganizationEdit(val title: String, val path: String, val method: String,
    val name: String = "", val folder: Boolean = false, val id: Int = 0, val parent: Int? = null)
private data class OrganizationDelete(val path: String, val name: String, val message: String)

@Composable
internal fun FarmOrganization(
    api: TilthApi, online: Boolean, enabled: Boolean, isAdmin: Boolean,
    submit: Submit, message: String, openParcel: (Int) -> Unit, createParcel: (Int) -> Unit,
) {
    var foldersTab by rememberSaveable { mutableStateOf(false) }
    var selectedHolding by rememberSaveable { mutableIntStateOf(0) }
    var selectedGroup by rememberSaveable { mutableIntStateOf(0) }
    var selectedFolder by rememberSaveable { mutableIntStateOf(0) }
    var refresh by remember { mutableIntStateOf(0) }
    var access by remember { mutableStateOf<AccessTarget?>(null) }
    var edit by remember { mutableStateOf<OrganizationEdit?>(null) }
    var remove by remember { mutableStateOf<OrganizationDelete?>(null) }
    var filing by remember { mutableStateOf(false) }
    val apply: Submit = { path, method, data, done -> submit(path, method, data) { refresh++; done() } }
    val activeAccess = access
    BackHandler(activeAccess != null) { access = null }
    if (activeAccess != null) {
        FieldAction(onClick = { access = null }) { Text("Volver a la organización") }
        FarmAccess(api, activeAccess, online, enabled, isAdmin, apply, message)
        return
    }

    PanelHeading("Organización")
    SettingsDestination("Explotaciones", "Consulta las parcelas y grupos de tu equipo.",
        R.drawable.nav_organization, selected = !foldersTab) { foldersTab = false }
    SettingsDestination("Mis carpetas", "Ordena tus parcelas sin cambiar cómo las ve el equipo.",
        R.drawable.nav_folder, selected = foldersTab) { foldersTab = true }
    HorizontalDivider(color = FieldLine)
    PanelHeading(if (foldersTab) "Mis carpetas" else "Explotaciones")
    val result = organizationData(api, online, if (foldersTab) "/folders" else "/organization", refresh)
    if (!online) {
        Text("Conéctate para consultar la organización.", color = InkMuted)
        return
    }
    val data = result?.getOrNull()
    if (data == null) {
        if (result == null) FieldLoading("Cargando organización…", cards = 1)
        else {
            ErrorText("No se pudo cargar la organización.")
            FieldAction(onClick = { refresh++ }, enabled = enabled) { Text("Reintentar") }
        }
        return
    }

    if (foldersTab) {
        val folders = data.objects("folders")
        val folder = folders.firstOrNull { it.optInt("id") == selectedFolder }
        val parent = folder?.nullableId("parent_id")
        if (folder != null) {
            FieldAction(onClick = { selectedFolder = parent ?: 0 }) { Text("‹ Subir una carpeta") }
            Text(folder.string("name"), style = MaterialTheme.typography.titleLarge)
            FieldAction(onClick = {
                edit = OrganizationEdit("Editar carpeta", "/folders/$selectedFolder", "PUT",
                    folder.string("name"), true, selectedFolder, parent)
            }, enabled = enabled) { Text("Editar carpeta") }
            TextButton(onClick = { remove = OrganizationDelete("/folders/$selectedFolder", folder.string("name"),
                "Las subcarpetas subirán un nivel y las parcelas se conservarán.") }, enabled = enabled) {
                Text("Eliminar carpeta")
            }
        }
        FieldAction(onClick = {
            edit = OrganizationEdit("Nueva carpeta", "/folders", "POST", folder = true, parent = folder?.optInt("id"))
        }, enabled = enabled) { Text("Nueva carpeta") }
        for (child in folders.filter { it.nullableId("parent_id") == folder?.optInt("id") }) {
            FieldAction(onClick = { selectedFolder = child.optInt("id") }) { Text(child.string("name")) }
        }
        val orgResult = organizationData(api, true, "/organization", refresh)
        val parcels = orgResult?.getOrNull()?.objects("parcels").orEmpty()
        val placement = data.objects("parcels").associate { it.optInt("parcel_id") to it.optInt("folder_id") }
        val here = parcels.filter { placement[it.optInt("id")] == folder?.optInt("id") }
        if (folder != null) FieldAction(onClick = { filing = true }, enabled = enabled && orgResult?.isSuccess == true && parcels.isNotEmpty()) {
            Text("Organizar parcelas de esta carpeta")
        }
        if (orgResult?.isFailure == true) {
            ErrorText("No se pudieron cargar las parcelas.")
            TextButton(onClick = { refresh++ }, enabled = enabled) { Text("Reintentar") }
        } else if (orgResult == null) LinearProgressIndicator(Modifier.fillMaxWidth())
        else if (here.isEmpty()) Text("Esta carpeta no tiene parcelas.", color = InkMuted)
        for (parcel in here) {
            FieldAction(onClick = { openParcel(parcel.optInt("id")) }) { Text(parcel.string("name")) }
        }
        if (filing && folder != null) AlertDialog(
            onDismissRequest = { filing = false },
            title = { Text("Parcelas de ${folder.string("name")}") },
            text = {
                Column(Modifier.heightIn(max = 400.dp).verticalScroll(rememberScrollState())) {
                    ErrorText(message)
                    for (parcel in parcels) {
                        val id = parcel.optInt("id")
                        val hereNow = placement[id] == selectedFolder
                        OrganizationCheck(parcel.string("name"), hereNow, enabled) { checked ->
                            apply("/folder-parcels/$id", "PUT",
                                JSONObject().put("folder_id", if (checked) selectedFolder else JSONObject.NULL)) {}
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { filing = false }) { Text("Cerrar") } },
        )
    } else {
        val holdings = data.objects("holdings")
        val holding = holdings.firstOrNull { it.optInt("id") == selectedHolding }
        if (holding == null) {
            FieldAction(onClick = { edit = OrganizationEdit("Nueva explotación", "/holdings", "POST") },
                enabled = enabled) { Text("Nueva explotación") }
            if (holdings.isEmpty()) Text("Todavía no tienes explotaciones.", color = InkMuted)
            for (item in holdings) FieldAction(onClick = { selectedHolding = item.optInt("id"); selectedGroup = 0 }) {
                Text(item.string("name"))
            }
        } else {
            val groups = data.objects("groups").filter { it.optInt("holding_id") == selectedHolding }
            val group = groups.firstOrNull { it.optInt("id") == selectedGroup }
            val holdingParcels = data.objects("parcels").filter { it.optInt("holding_id") == selectedHolding }
            if (group == null) {
                FieldAction(onClick = { selectedHolding = 0 }) { Text("‹ Todas las explotaciones") }
                Text(holding.string("name"), style = MaterialTheme.typography.titleLarge)
                if (holding.string("role") == "admin") {
                    FieldAction(onClick = { edit = OrganizationEdit("Renombrar explotación", "/holdings/$selectedHolding",
                        "PATCH", holding.string("name")) }, enabled = enabled) { Text("Renombrar") }
                    FieldAction(onClick = { access = AccessTarget("holding", selectedHolding, holding.string("name")) },
                        enabled = enabled) { Text("Accesos de la explotación") }
                    FieldAction(onClick = { createParcel(selectedHolding) }, enabled = enabled) { Text("Añadir parcela") }
                    FieldAction(onClick = { edit = OrganizationEdit("Nuevo grupo", "/holdings/$selectedHolding/groups", "POST") },
                        enabled = enabled) { Text("Nuevo grupo") }
                }
                if (groups.isNotEmpty()) Text("Grupos", style = MaterialTheme.typography.titleMedium)
                for (item in groups) FieldAction(onClick = { selectedGroup = item.optInt("id") }) { Text(item.string("name")) }
                Text("Parcelas", style = MaterialTheme.typography.titleMedium)
                if (holdingParcels.isEmpty()) Text("No hay parcelas visibles en esta explotación.", color = InkMuted)
                ParcelAccessRows(holdingParcels, enabled, openParcel) { access = it }
            } else {
                FieldAction(onClick = { selectedGroup = 0 }) { Text("‹ ${holding.string("name")}") }
                Text(group.string("name"), style = MaterialTheme.typography.titleLarge)
                val path = "/groups/$selectedGroup"
                if (group.string("role") == "admin") {
                    FieldAction(onClick = { access = AccessTarget("group", selectedGroup, group.string("name")) },
                        enabled = enabled) { Text("Accesos del grupo") }
                    FieldAction(onClick = { edit = OrganizationEdit("Renombrar grupo", path, "PATCH", group.string("name")) },
                        enabled = enabled) { Text("Renombrar grupo") }
                    TextButton(onClick = { remove = OrganizationDelete(path, group.string("name"),
                        "Se retirará el acceso concedido a través del grupo. Las parcelas se conservarán.") },
                        enabled = enabled) { Text("Eliminar grupo") }
                }
                val members = data.objects("group_parcels").filter { it.optInt("group_id") == selectedGroup }
                    .map { it.optInt("parcel_id") }.toSet()
                if (group.optBoolean("can_manage_members")) {
                    Text("Parcelas del grupo", style = MaterialTheme.typography.titleMedium)
                    for (parcel in holdingParcels) {
                        val id = parcel.optInt("id")
                        val included = id in members
                        OrganizationCheck(parcel.string("name"), included, enabled) { value ->
                            apply("$path/parcels/$id", if (value) "PUT" else "DELETE", null) {}
                        }
                    }
                } else ParcelAccessRows(holdingParcels.filter { it.optInt("id") in members }, enabled, openParcel) { access = it }
            }
        }
    }

    edit?.let { form ->
        val candidates = if (form.folder) data.objects("folders") else emptyList()
        val byId = candidates.associateBy { it.optInt("id") }
        val availableParents = candidates.filter { folder ->
            var node: JSONObject? = folder
            val visited = mutableSetOf<Int>()
            while (node != null && visited.add(node.optInt("id"))) {
                val parent = node.nullableId("parent_id")
                node = byId[parent]
            }
            form.id !in visited
        }
        OrganizationNameDialog(form, availableParents, enabled, message, { edit = null }) { name, parent ->
            val body = JSONObject().put("name", name)
            if (form.folder) body.put("parent_id", parent ?: JSONObject.NULL)
            apply(form.path, form.method, body) { edit = null }
        }
    }
    remove?.let { deletion ->
        OrganizationConfirm("¿Eliminar ${deletion.name}?", deletion.message, enabled, { remove = null }, message) {
            apply(deletion.path, "DELETE", null) {
                if (foldersTab) selectedFolder = data.objects("folders").firstOrNull { it.optInt("id") == selectedFolder }
                    ?.nullableId("parent_id") ?: 0 else selectedGroup = 0
                remove = null
            }
        }
    }
}

@Composable
private fun ParcelAccessRows(
    rows: List<JSONObject>, enabled: Boolean, open: (Int) -> Unit, access: (AccessTarget) -> Unit,
) {
    for (parcel in rows) {
        val id = parcel.optInt("id")
        FieldAction(onClick = { open(id) }) { Text(parcel.string("name")) }
        if (parcel.string("role") == "admin")
            TextButton(enabled = enabled, onClick = { access(AccessTarget("parcel", id, parcel.string("name"))) }) {
                Text("Gestionar acceso a ${parcel.string("name")}")
            }
    }
}

@Composable
private fun OrganizationNameDialog(form: OrganizationEdit, folders: List<JSONObject>, enabled: Boolean, error: String,
    close: () -> Unit, save: (String, Int?) -> Unit) {
    var name by remember(form) { mutableStateOf(form.name) }
    var parent by remember(form) { mutableStateOf(form.parent) }
    AlertDialog(
        onDismissRequest = close, title = { Text(form.title) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                ErrorText(error)
                OutlinedTextField(name, { name = it.take(80) }, label = { Text("Nombre") }, singleLine = true)
                if (form.folder) {
                    val options = listOf(null to "Mis carpetas") + folders.map { it.optInt("id") to it.string("name") }
                    HistoryChoice(options.firstOrNull { it.first == parent }?.second ?: "Mis carpetas",
                        options) { parent = it }
                }
            }
        },
        confirmButton = { TextButton(onClick = { save(name.trim(), parent) }, enabled = enabled && name.isNotBlank()) { Text("Guardar") } },
        dismissButton = { TextButton(onClick = close) { Text("Cancelar") } },
    )
}

@Composable
private fun OrganizationCheck(text: String, checked: Boolean, enabled: Boolean, change: (Boolean) -> Unit) {
    Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        Checkbox(checked, change, enabled = enabled)
        Text(text)
    }
}

@Composable
internal fun OrganizationConfirm(title: String, message: String, enabled: Boolean, close: () -> Unit,
    error: String, confirm: () -> Unit) {
    AlertDialog(
        onDismissRequest = close, title = { Text(title) }, text = { Column { Text(message); ErrorText(error) } },
        confirmButton = { TextButton(onClick = confirm, enabled = enabled) { Text("Eliminar") } },
        dismissButton = { TextButton(onClick = close) { Text("Cancelar") } },
    )
}

internal fun JSONObject.nullableId(key: String): Int? = optInt(key).takeIf { it > 0 }

@Composable
internal fun organizationData(api: TilthApi, online: Boolean, path: String, version: Int): Result<JSONObject>? {
    var value by remember(api, path) { mutableStateOf<Result<JSONObject>?>(null) }
    LaunchedEffect(api, online, path, version) {
        if (!online) return@LaunchedEffect
        value = try {
            val data = api.request(path)
            Result.success(if (data is JSONArray) JSONObject().put("items", data) else data as JSONObject)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (problem: Exception) {
            Result.failure(problem)
        }
    }
    return value
}
