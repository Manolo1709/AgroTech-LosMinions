package com.tilth.mobile

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
internal fun Management(
    api: TilthApi, username: String, parcels: List<JSONObject>, enabled: Boolean, submit: Submit,
    create: () -> Unit, edit: (Int) -> Unit,
) {
    var section by rememberSaveable { mutableStateOf("") }
    BackHandler(section.isNotEmpty()) { section = "" }
    PanelHeading("Gestión")
    if (section.isEmpty()) {
        SettingsDestination("Parcelas", "Crea parcelas y edita sus datos.", R.drawable.nav_map) { section = "Parcelas" }
        SettingsDestination("Usuarios", "Gestiona cuentas y sus roles.", R.drawable.nav_users) { section = "Usuarios" }
        SettingsDestination("Sistema", "Descarga y crea copias de seguridad.", R.drawable.nav_settings) { section = "Sistema" }
        SettingsDestination("Datos de ejemplo", "Carga parcelas y lecturas para probar Tilth.", R.drawable.nav_info) { section = "Datos de ejemplo" }
        return
    }

    FieldAction(onClick = { section = "" }) { Text("‹  Volver a Gestión") }
    PanelHeading(section)
    when (section) {
        "Parcelas" -> {
            BigButton("Añadir parcela", enabled, create)
            var search by rememberSaveable { mutableStateOf("") }
            SettingsSearch(search, "Buscar parcela", { search = it })
            val matching = parcels.filter { row ->
                listOf("name", "zone", "location").any { parcelSearchKey(search) in parcelSearchKey(row.string(it)) }
            }
            if (matching.isEmpty()) Text("No hay parcelas para esta búsqueda.", color = InkMuted)
            for (parcel in matching) ParcelRow(parcel) { edit(parcel.optInt("id")) }
        }
        "Usuarios" -> ManageUsers(api, username, enabled, submit)
        "Sistema" -> ManageBackups(api, enabled, submit)
        else -> SampleParcels(api, enabled, submit)
    }
}

@Composable
private fun SettingsSearch(value: String, label: String, change: (String) -> Unit) {
    OutlinedTextField(value, { change(it.take(100)) }, label = { Text(label) }, singleLine = true,
        modifier = Modifier.fillMaxWidth())
}

private val Roles = listOf("agricultor" to "Agricultor", "tecnico" to "Técnico", "admin" to "Administrador")
private fun roleName(role: String) = Roles.firstOrNull { it.first == role }?.second ?: role

@Composable
private fun ManageUsers(api: TilthApi, username: String, enabled: Boolean, submit: Submit) {
    var creating by remember { mutableStateOf(false) }
    var selected by remember { mutableStateOf<JSONObject?>(null) }
    var version by remember { mutableIntStateOf(0) }
    val users = rememberParcelList(api, "/users", true, version)
    var search by rememberSaveable { mutableStateOf("") }
    val term = parcelSearchKey(search)
    val matching = users.orEmpty().filter { user ->
        listOf(user.string("username"), user.string("email_google"), roleName(user.string("role")))
            .any { term in parcelSearchKey(it) }
    }
    BigButton("Crear usuario", enabled) { creating = true }
    SettingsSearch(search, "Buscar por nombre, correo o rol", { search = it })
    if (users == null) Text("Cargando usuarios…", color = InkMuted)
    else if (matching.isEmpty()) Text("No hay usuarios para esta búsqueda.", color = InkMuted)
    for (user in matching) {
        val detail = listOf(roleName(user.string("role")), user.string("email_google"))
            .filter(String::isNotBlank).joinToString(" · ")
        SettingsDestination(user.string("username"), detail, R.drawable.nav_users, enabled = enabled) {
            selected = user
        }
    }

    val account = selected
    if (account != null || creating) {
        val own = account?.string("username")?.equals(username, ignoreCase = true) == true
        val lastAdmin = account?.string("role") == "admin" && users.orEmpty().count { it.string("role") == "admin" } <= 1
        EditAccount(account, own || lastAdmin, enabled, submit,
            close = { selected = null; creating = false },
            saved = { selected = null; creating = false; version++ })
    }
}

@Composable
private fun EditAccount(account: JSONObject?, protected: Boolean, enabled: Boolean, submit: Submit, close: () -> Unit, saved: () -> Unit) {
    val currentRole = account?.string("role") ?: "agricultor"
    var role by remember(account) { mutableStateOf(currentRole) }
    var name by remember(account) { mutableStateOf(account?.string("username").orEmpty()) }
    val currentGoogle = account?.string("email_google").orEmpty()
    var google by remember(account) { mutableStateOf(currentGoogle) }
    val googleChanged = google.trim() != currentGoogle
    val googleValid = google.isBlank() || (google.trim().length <= 120 &&
        android.util.Patterns.EMAIL_ADDRESS.matcher(google.trim()).matches())
    var password by remember(account) { mutableStateOf("") }
    var confirmDelete by remember(account) { mutableStateOf(false) }
    val editing = account != null
    val path = if (editing) "/users/${account?.optInt("id")}" else "/users"
    val passwordOk = password.length in 10..72
    AlertDialog(
        onDismissRequest = close,
        title = { Text(if (confirmDelete) "¿Borrar la cuenta de $name?" else if (editing) name else "Crear usuario") },
        text = {
            if (confirmDelete) Text("La cuenta perderá el acceso a Tilth.")
            else Column(Modifier.heightIn(max = 410.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!editing) OutlinedTextField(name, { name = it }, label = { Text("Usuario") }, singleLine = true)
                if (protected) Text(roleName(currentRole)) else HistoryChoice(roleName(role), Roles) { role = it }
                OutlinedTextField(password, { password = it }, label = {
                    Text(if (editing) "Nueva clave (opcional)" else "Contraseña")
                }, singleLine = true, visualTransformation = PasswordVisualTransformation(),
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password))
                OutlinedTextField(google, { google = it }, label = { Text("Cuenta de Google (opcional)") },
                    singleLine = true, isError = !googleValid,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
                if (editing && !protected) TextButton(onClick = { confirmDelete = true }, enabled = enabled) { Text("Borrar cuenta") }
            }
        },
        confirmButton = {
            val changed = if (editing) (password.isEmpty() || passwordOk) &&
                (role != currentRole || passwordOk || googleChanged)
                else name.trim().matches(Regex("[a-z0-9._-]{3,30}")) && passwordOk
            TextButton(enabled = enabled && (confirmDelete || (changed && googleValid)), onClick = {
                if (confirmDelete) submit(path, "DELETE", null, saved)
                else {
                    val body = JSONObject()
                    if (!editing) body.put("username", name.trim())
                    if (!editing || role != currentRole) body.put("role", role)
                    if (password.isNotEmpty()) body.put("password", password)
                    if (googleChanged) body.put("email_google", google.trim())
                    submit(path, if (editing) "PATCH" else "POST", body, saved)
                }
            }) { Text(if (confirmDelete) "Borrar cuenta" else "Guardar") }
        },
        dismissButton = { TextButton(onClick = { if (confirmDelete) confirmDelete = false else close() }) { Text("Cancelar") } },
    )
}

@Composable
private fun ManageBackups(api: TilthApi, enabled: Boolean, submit: Submit) {
    var version by remember { mutableIntStateOf(0) }
    var fileName by remember { mutableStateOf("") }
    var downloadMessage by remember { mutableStateOf("") }
    var downloading by remember { mutableStateOf(false) }
    val backups = rememberParcelList(api, "/backups", true, version)
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val destination = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/gzip")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        val name = fileName
        scope.launch {
            downloading = true
            downloadMessage = ""
            try {
                context.contentResolver.openOutputStream(uri)?.use { api.downloadBackup(name, it) }
                    ?: error("No se pudo abrir el archivo.")
                downloadMessage = "Copia guardada."
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (exception: Exception) {
                downloadMessage = exception.message ?: "No se pudo descargar la copia."
            } finally { downloading = false }
        }
    }
    BigButton("Hacer copia ahora", enabled) { submit("/backups", "POST", null) { version++ } }
    if (downloadMessage.isNotEmpty()) Text(downloadMessage)
    if (backups.isNullOrEmpty()) Text("No hay copias disponibles.", color = InkMuted)
    for (copy in backups.orEmpty()) {
        HorizontalDivider(color = FieldLine)
        val name = copy.string("name")
        Text(name, style = MaterialTheme.typography.titleMedium)
        Text(localTime(copy.string("created")), color = InkMuted)
        FieldAction(enabled = enabled && !downloading, onClick = {
            fileName = name
            destination.launch(name)
        }) { Text("Descargar") }
    }
}
