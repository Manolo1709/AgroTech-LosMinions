package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

@Composable
internal fun AlertEmail(api: TilthApi?, offline: Boolean, retryAt: Long, setRetryAt: (Long) -> Unit) {
    val scope = rememberCoroutineScope()
    var config by remember(api) { mutableStateOf<JSONObject?>(null) }
    var address by remember(api) { mutableStateOf("") }
    var enabled by remember(api) { mutableStateOf(false) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    val wait by produceState(0L, retryAt) {
        do {
            val remaining = retryAt - android.os.SystemClock.elapsedRealtime()
            value = ((remaining + 999) / 1000).coerceAtLeast(0)
            if (value > 0) delay(250)
        } while (value > 0)
    }
    fun applySettings(settings: JSONObject) {
        config = settings
        address = settings.string("email")
        enabled = settings.optBoolean("avisos_email")
    }
    LaunchedEffect(api, offline, retry) {
        if (api == null || offline) return@LaunchedEffect
        busy = true
        message = ""
        try {
            applySettings(api.request("/me/correo") as JSONObject)
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (problem: Exception) {
            message = if (problem is ApiError && problem.status == 404) "El servidor todavía no ofrece avisos por correo."
                else problem.message ?: "No se pudo consultar la configuración."
        } finally { busy = false }
    }
    PanelHeading("Avisos por correo")
    if (api == null) {
        Text("En la demo puedes probar el interruptor de avisos.", color = InkMuted)
        Row { Checkbox(enabled, { enabled = it }); Text("Recibir avisos") }
        return
    }
    if (offline) {
        Text("Conéctate para consultar o cambiar tus avisos por correo.", color = InkMuted)
        return
    }
    val current = config
    if (current != null) {
        val scoped = current.optBoolean("parcel_scoped")
        val configured = current.optBoolean("servidor_configurado")
        val allowEnable = scoped && configured
        if (!scoped) Text("Para activar el correo, el servidor debe aplicar los permisos también a los avisos.", color = InkMuted)
        else if (!configured) Text("El servidor de correo todavía no está configurado.", color = InkMuted)
        OutlinedTextField(address, { address = it.take(120) }, modifier = Modifier.fillMaxWidth(),
            label = { Text("Dirección de correo") }, singleLine = true, enabled = !busy && scoped,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Email))
        FilterChip(enabled, { enabled = !enabled }, enabled = !busy && (allowEnable || enabled),
            label = { Text(if (enabled) "Avisos activados" else "Avisos desactivados") })
        val changed = address.trim() != current.string("email") || enabled != current.optBoolean("avisos_email")
        fun run(path: String, method: String, body: JSONObject?, done: (JSONObject) -> Unit) {
            scope.launch {
                busy = true
                message = ""
                try {
                    done(api.request(path, method, body) as JSONObject)
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (problem: Exception) {
                    if (path == "/me/correo/prueba" && problem is ApiError && problem.status == 429) {
                        val seconds = problem.retryAfterSeconds ?: 30L
                        setRetryAt(android.os.SystemClock.elapsedRealtime() + seconds * 1000)
                    } else message = problem.message ?: "No se pudo completar la operación."
                } finally { busy = false }
            }
        }
        FieldAction(onClick = {
            run("/me/correo", "PUT", JSONObject().put("email", address.trim()).put("avisos_email", enabled)) {
                applySettings(it)
                message = "Preferencias guardadas."
            }
        }, enabled = !busy && changed && (!enabled || allowEnable && address.isNotBlank())) { Text("Guardar preferencias") }
        if (allowEnable) FieldAction(onClick = {
            run("/me/correo/prueba", "POST", null) { message = "Correo de prueba enviado." }
        }, enabled = !busy && wait == 0L && !changed && current.string("email").isNotBlank()) {
            Text("Enviar correo de prueba")
        }
        if (wait > 0) {
            val minutes = (wait + 59) / 60
            val remaining = if (wait >= 60) "$minutes min" else "$wait s"
            Text("Puedes enviar otro correo de prueba en $remaining.", color = InkMuted)
        }
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (message.isNotBlank()) {
        Text(message)
        if (current == null && !busy) TextButton(onClick = { retry++ }) { Text("Volver a consultar") }
    }
}
