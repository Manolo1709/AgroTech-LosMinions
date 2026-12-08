package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import org.json.JSONObject

private val AccessRoles = listOf("lector" to "Lector", "revisor" to "Revisor", "editor" to "Editor", "admin" to "Administrador")
private fun roleLabel(value: String) = AccessRoles.firstOrNull { it.first == value }?.second ?: value

@Composable
internal fun FarmAccess(
    api: TilthApi, target: AccessTarget, online: Boolean, enabled: Boolean, isAdmin: Boolean,
    submit: Submit, message: String,
) {
    val scope = when (target.scope) {
        "holding" -> "Explotación"
        "group" -> "Grupo"
        "parcel" -> "Parcela"
        else -> null
    }
    if (scope == null || target.id <= 0 || target.name.isBlank()) {
        ErrorText("Elige primero dónde quieres gestionar los accesos.")
        return
    }
    val scopeLabel = "$scope · ${target.name}"
    val endpoint = "/access/${target.scope}/${target.id}"
    var revision by remember(endpoint) { mutableIntStateOf(0) }
    var mode by remember(endpoint) { mutableStateOf("") }
    var selected by remember(endpoint) { mutableStateOf<JSONObject?>(null) }
    var remove by remember(endpoint) { mutableStateOf(false) }
    val result = organizationData(api, online, endpoint, revision)
    PanelHeading("Accesos")
    Text(scopeLabel, style = MaterialTheme.typography.titleLarge)
    if (!online) {
        Text("Conéctate para gestionar los accesos.", color = InkMuted)
        return
    }
    val rows = result?.getOrNull()?.objects("items")
    if (rows == null) {
        val problem = result?.exceptionOrNull()
        if (problem is ApiError && problem.status == 404 && isAdmin && target.scope == "parcel") {
            AccessForm(api, target.id, enabled, submit, scopeLabel)
        } else if (result == null) LinearProgressIndicator(Modifier.fillMaxWidth())
        else {
            ErrorText(problem?.message ?: "No se pudieron cargar los accesos.")
            TextButton(onClick = { revision++ }, enabled = enabled) { Text("Reintentar") }
        }
        return
    }
    FieldAction(onClick = { mode = "invite" }, enabled = enabled) { Text("Invitar por correo") }
    if (isAdmin) FieldAction(onClick = { mode = "account" }, enabled = enabled) { Text("Dar acceso a un usuario") }
    if (rows.isEmpty()) Text("No hay accesos directos. También pueden aplicarse permisos heredados.", color = InkMuted)
    fun reload() { selected = null; mode = ""; remove = false; revision++ }
    for (row in rows) {
        HorizontalDivider(color = FieldLine)
        val name = row.string("username").ifBlank { row.string("email") }
        Text(name, style = MaterialTheme.typography.titleMedium)
        Text(roleLabel(row.string("role")) + if (row.nullableId("user_id") == null) " · Invitación pendiente" else "",
            color = InkMuted)
        TextButton(onClick = { selected = row; mode = "edit" }, enabled = enabled) { Text("Cambiar acceso de $name") }
    }
    val original = selected
    if (remove && original != null) {
        val name = original.string("username").ifBlank { original.string("email") }
        OrganizationConfirm("¿Retirar el acceso de $name?",
            "Se retirará de $scopeLabel. Los permisos heredados se mantienen.",
            enabled, { remove = false }, message) {
            submit("$endpoint/${original.optInt("id")}", "DELETE", null) { reload() }
        }
    } else if (mode.isNotBlank()) {
        val accounts = if (mode == "account") organizationData(api, online, "/users", revision) else null
        AccessDialog(mode, scopeLabel, original, accounts, enabled, message, { selected = null; mode = "" }, { remove = true }) { role, address, account ->
            val body = JSONObject().put("role", role)
            when (mode) {
                "invite" -> submit("$endpoint/invite", "POST", body.put("email", address)) { reload() }
                "account" -> submit("$endpoint/users/$account", "PUT", body) { reload() }
                else -> submit("$endpoint/${original?.optInt("id")}", "PATCH", body) { reload() }
            }
        }
    }
}

@Composable
private fun AccessDialog(
    mode: String, scopeLabel: String, original: JSONObject?, accounts: Result<JSONObject>?, enabled: Boolean, message: String,
    close: () -> Unit, remove: () -> Unit, save: (String, String, Int) -> Unit,
) {
    var role by remember(mode, original) { mutableStateOf(original?.string("role") ?: "lector") }
    var address by remember(mode, original) { mutableStateOf("") }
    var account by remember(mode, original) { mutableIntStateOf(0) }
    val users = accounts?.getOrNull()?.objects("items").orEmpty()
    val addressValid = android.util.Patterns.EMAIL_ADDRESS.matcher(address.trim()).matches()
    AlertDialog(
        onDismissRequest = close,
        title = { Text(when (mode) { "invite" -> "Invitar por correo"; "account" -> "Dar acceso"; else -> "Cambiar acceso" }) },
        text = {
            Column(Modifier.heightIn(max = 400.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(scopeLabel, style = MaterialTheme.typography.titleMedium)
                ErrorText(message)
                if (mode == "invite") OutlinedTextField(address, { address = it.take(120) },
                    label = { Text("Correo electrónico") }, singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
                if (mode == "account") when {
                    accounts == null -> LinearProgressIndicator(Modifier.fillMaxWidth())
                    accounts.isFailure -> ErrorText("No se pudieron cargar los usuarios.")
                    users.isEmpty() -> Text("No hay usuarios disponibles.")
                    else -> HistoryChoice(users.firstOrNull { it.optInt("id") == account }?.string("username") ?: "Elegir usuario",
                        users.map { it.optInt("id") to it.string("username") }) { account = it }
                }
                HistoryChoice(roleLabel(role), AccessRoles) { role = it }
                Text(when (role) {
                    "revisor" -> "Puede consultar y marcar avisos como vistos."
                    "editor" -> "Puede revisar avisos y registrar datos y riegos."
                    "admin" -> "Puede gestionar ajustes y accesos de este ámbito."
                    else -> "Puede consultar las parcelas y sus avisos."
                }, color = InkMuted)
                if (original != null) TextButton(onClick = remove, enabled = enabled) { Text("Retirar acceso") }
            }
        },
        confirmButton = {
            val changed = when (mode) {
                "invite" -> addressValid
                "account" -> account > 0
                else -> role != original?.string("role")
            }
            TextButton(enabled = enabled && changed, onClick = { save(role, address.trim(), account) }) {
                Text(if (mode == "invite") "Invitar" else "Guardar")
            }
        },
        dismissButton = { TextButton(onClick = close) { Text("Cancelar") } },
    )
}
