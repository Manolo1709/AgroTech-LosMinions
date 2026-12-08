package com.tilth.mobile

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import kotlinx.coroutines.CancellationException
import org.json.JSONObject

@Composable
internal fun PersonalAccount(
    api: TilthApi, username: String, offline: Boolean, busy: Boolean, submit: Submit,
    changePassword: (String, String) -> Unit, showName: (String) -> Unit,
) {
    var profile by remember { mutableStateOf<JSONObject?>(null) }
    var loadError by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    var name by rememberSaveable { mutableStateOf<String?>(null) }
    var saved by remember { mutableStateOf(false) }
    var current by remember { mutableStateOf("") }
    var replacement by remember { mutableStateOf("") }
    var repeat by remember { mutableStateOf("") }

    LaunchedEffect(api, offline, retry) {
        if (offline) return@LaunchedEffect
        loadError = ""
        try {
            val result = api.request("/me") as JSONObject
            profile = result
            showName(result.string("display_name"))
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: ApiError) {
            loadError = if (error.status == 404) "El servidor todavía no permite editar la cuenta desde la app."
                else error.message.orEmpty()
        } catch (_: Exception) {
            loadError = "No se pudo cargar tu cuenta."
        }
    }

    PanelHeading("Mi cuenta")
    Text("Usuario · $username", color = InkMuted)
    val account = profile
    if (offline) Text("Conéctate para editar tu cuenta.")
    if (!offline && account == null) {
        if (loadError.isEmpty()) FieldLoading("Cargando tu cuenta…", cards = 1)
        else {
            ErrorText(loadError)
            FieldAction(onClick = { retry++ }) { Text("Reintentar") }
        }
        return
    }

    val original = account?.string("display_name").orEmpty()
    val displayName = name ?: original.ifBlank { username }
    val enabled = !offline && !busy && account != null
    OutlinedTextField(
        displayName, { name = it.take(80); saved = false },
        label = { Text("Nombre visible") }, singleLine = true,
        enabled = enabled, modifier = Modifier.fillMaxWidth(),
    )
    FieldAction(
        enabled = enabled && name != null && displayName.isNotBlank() && displayName.trim() != original,
        onClick = {
            val value = displayName.trim()
            submit("/me/profile", "PATCH", JSONObject().put("display_name", value)) {
                profile = JSONObject().put("display_name", value)
                name = value
                showName(value)
                saved = true
            }
        },
    ) { Text("Guardar nombre") }
    if (saved) Text("Nombre guardado", color = Forest)

    HorizontalDivider(color = FieldLine)
    PanelHeading("Cambiar contraseña")
    AccountPasswordField("Contraseña actual", current, enabled) { current = it }
    AccountPasswordField("Nueva contraseña", replacement, enabled) { replacement = it }
    AccountPasswordField("Repite la nueva contraseña", repeat, enabled) { repeat = it }
    val validLength = replacement.codePointCount(0, replacement.length) >= 10 &&
        replacement.toByteArray(Charsets.UTF_8).size <= 72
    Text(
        when {
            repeat.isNotEmpty() && replacement != repeat -> "Las contraseñas nuevas deben coincidir."
            current.isNotEmpty() && replacement == current -> "Elige una contraseña distinta a la actual."
            else -> "Usa al menos 10 caracteres. Tendrás que volver a iniciar sesión al guardar."
        },
        style = MaterialTheme.typography.bodyMedium, color = InkMuted,
    )
    BigButton("Guardar contraseña", enabled && current.isNotEmpty() && validLength &&
        replacement == repeat && current != replacement) {
        changePassword(current, replacement)
    }
}

@Composable
private fun AccountPasswordField(label: String, value: String, enabled: Boolean, change: (String) -> Unit) {
    OutlinedTextField(
        value, { change(it.take(72)) }, label = { Text(label) }, modifier = Modifier.fillMaxWidth(),
        enabled = enabled, singleLine = true, visualTransformation = PasswordVisualTransformation(),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password),
    )
}
