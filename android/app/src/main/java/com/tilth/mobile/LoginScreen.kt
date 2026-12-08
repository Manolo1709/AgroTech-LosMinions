
package com.tilth.mobile

import android.util.Patterns
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.material3.TabRowDefaults.tabIndicatorOffset
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.draw.clip
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay

@Composable
internal fun LoginScreen(
    server: String, busy: Boolean, message: String, cooldown: LoginCooldown?, registrationCooldown: LoginCooldown?,
    login: (String, String, String) -> Unit, googleLogin: (String, String, Boolean) -> Unit,
    register: (String, String, String, String) -> Unit, openDemo: (() -> Unit)?,
    dark: Boolean, changeTheme: () -> Unit,
) {
    var address by rememberSaveable(server) { mutableStateOf(server) }
    var username by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var configure by rememberSaveable { mutableStateOf(false) }
    var accessHelp by rememberSaveable { mutableStateOf(false) }
    var note by rememberSaveable { mutableStateOf("") }
    val focus = LocalFocusManager.current
    val activity = LocalActivity.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val googleConfig by produceState<GoogleAccess?>(null, address, accessHelp, lifecycle) {
        value = null
        delay(250)
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            do {
                value = googleAccess(address)
                if (accessHelp) delay(30_000)
            } while (accessHelp)
        }
    }
    val waitSeconds = remainingLoginWait(cooldown, address)
    val registrationWait = remainingLoginWait(registrationCooldown, address)
    val canEnter = !busy && waitSeconds == 0L && username.isNotBlank() && password.isNotEmpty()
    val enter = {
        if (canEnter) {
            focus.clearFocus()
            if (address.isBlank()) {
                configure = true
                note = "Indica la dirección del servidor para entrar."
            } else {
                note = ""
                login(address, username, password)
            }
        }
    }

    SideEffect {
        activity?.window?.let { window ->
            WindowCompat.getInsetsController(window, window.decorView).apply {
                isAppearanceLightStatusBars = !dark
                isAppearanceLightNavigationBars = !dark
            }
        }
    }

    TilthLoginTheme(dark) {
        Surface(color = MaterialTheme.colorScheme.background) {
            Page {
                LoginMosaic(dark)
                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                Spacer(Modifier.height(1.dp))
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween) {
                    Image(painterResource(if (dark) R.drawable.tilth_wordmark else R.drawable.tilth_wordmark_light),
                        "Tilth", Modifier.size(140.dp, 48.dp))
                    ThemeButton(dark, changeTheme)
                }
                TabRow(
                    selectedTabIndex = if (accessHelp) 1 else 0,
                    containerColor = Color.Transparent,
                    modifier = Modifier.clip(TilthShape).background(MaterialTheme.colorScheme.surfaceVariant),
                    indicator = { positions ->
                        TabRowDefaults.SecondaryIndicator(
                            Modifier.tabIndicatorOffset(positions[if (accessHelp) 1 else 0]),
                            height = 2.dp, color = Color(0xFF6CC24A),
                        )
                    },
                ) {
                    Tab(selected = !accessHelp, onClick = { accessHelp = false; note = "" },
                        text = { Text("Iniciar sesión", style = MaterialTheme.typography.labelLarge) })
                    Tab(selected = accessHelp, onClick = { accessHelp = true; note = "" },
                        text = { Text("Crear cuenta", style = MaterialTheme.typography.labelLarge) })
                }

                AnimatedContent(targetState = accessHelp, modifier = Modifier.fillMaxWidth(),
                    transitionSpec = { screenMotion(if (targetState) 1 else -1) }, label = "Acceso a Tilth"
                ) { showHelp ->
                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Text(if (showHelp) "Crea tu cuenta" else "Hola de nuevo",
                            style = MaterialTheme.typography.headlineLarge, modifier = Modifier.semantics { heading() })
                        if (showHelp) Text("Gratis. Verás las parcelas que te asigne quien las administra.",
                            color = MaterialTheme.colorScheme.onSurfaceVariant)
                        val google = googleConfig
                        if (activity != null && google != null && (!showHelp || google.registration)) {
                            key(address, google.client, showHelp) {
                                GoogleAccessButton(activity, google.client, showHelp, !busy && waitSeconds == 0L,
                                    onError = { note = it }, onToken = { credential ->
                                        focus.clearFocus()
                                        note = ""
                                        googleLogin(address, credential, showHelp)
                                    })
                            }
                        } else if (showHelp) {
                            GoogleRegistrationPending()
                        }
                        if (showHelp) {
                            ErrorText(message)
                            ErrorText(note)
                            if (waitSeconds > 0) Text("Puedes volver a probar con Google en ${retryTime(waitSeconds)}.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                HorizontalDivider(Modifier.weight(1f))
                                Text("o con tu correo", color = MaterialTheme.colorScheme.onSurfaceVariant)
                                HorizontalDivider(Modifier.weight(1f))
                            }
                            RegistrationForm(dark, busy, registrationWait) { name, email, password ->
                                register(address, name, email, password)
                            }
                        } else {
                            LoginField("Usuario", username, { username = it }, dark, !busy,
                                KeyboardOptions(imeAction = ImeAction.Next))
                            LoginField("Contraseña", password, { password = it }, dark, !busy,
                                KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { enter() }),
                                visual = if (showPassword) VisualTransformation.None else PasswordVisualTransformation(),
                                trailing = {
                                    TextButton(onClick = { showPassword = !showPassword }, enabled = !busy) {
                                        Text(if (showPassword) "Ocultar" else "Mostrar")
                                    }
                                })
                            ErrorText(message)
                            if (waitSeconds > 0) {
                                Surface(
                                    color = MaterialTheme.colorScheme.errorContainer,
                                    contentColor = MaterialTheme.colorScheme.onErrorContainer, shape = TilthShape,
                                ) {
                                    Column(Modifier.fillMaxWidth().padding(13.dp)) {
                                        Text("Demasiados intentos de acceso", style = MaterialTheme.typography.titleSmall)
                                        Text("Puedes volver a probar en ${retryTime(waitSeconds)}.")
                                    }
                                }
                            }
                            if (note.isNotBlank()) Text(note, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            BigButton(if (busy) "Entrando…" else "Entrar", canEnter, enter)
                            if (openDemo != null) OutlinedButton(
                                onClick = openDemo, enabled = !busy, shape = TilthShape,
                                modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp),
                            ) { Text("Ver demo sin conexión", style = MaterialTheme.typography.labelLarge) }
                            TextButton(
                                enabled = !busy,
                                onClick = { note = "Pide una contraseña nueva a quien administra tu finca." },
                            ) { Text("¿Has olvidado la contraseña?") }
                            TextButton(enabled = !busy, onClick = { configure = !configure }) {
                                Text(if (configure) "Ocultar ajustes del servidor" else "Configurar servidor")
                            }
                            AnimatedVisibility(visible = configure, enter = fadeIn() + expandVertically(),
                                exit = fadeOut() + shrinkVertically()) {
                                LoginField("Dirección del servidor", address, { address = it }, dark, !busy,
                                    KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Done),
                                    keyboardActions = KeyboardActions(onDone = { enter() }))
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun remainingLoginWait(cooldown: LoginCooldown?, address: String): Long {
    val serverCooldown = cooldown?.takeIf { it.server == address.trim().trimEnd('/') }
    val waitSeconds by produceState(serverCooldown?.remainingSeconds() ?: 0L, serverCooldown) {
        value = serverCooldown?.remainingSeconds() ?: 0L
        while (value > 0) {
            delay(250)
            value = serverCooldown?.remainingSeconds() ?: 0L
        }
    }
    return waitSeconds
}

@Composable
private fun RegistrationForm(dark: Boolean, busy: Boolean, wait: Long, register: (String, String, String) -> Unit) {
    var name by rememberSaveable { mutableStateOf("") }
    var email by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var reveal by remember { mutableStateOf(false) }
    var feedback by rememberSaveable { mutableStateOf("") }
    val focus = LocalFocusManager.current
    val length = password.codePointCount(0, password.length)
    val bytes = password.toByteArray(Charsets.UTF_8).size
    val enabled = !busy && wait == 0L
    val check = {
        val issue = when {
            name.isBlank() -> "Escribe tu nombre."
            !Patterns.EMAIL_ADDRESS.matcher(email.trim()).matches() -> "Revisa el correo electrónico."
            length < 10 -> "La contraseña necesita al menos 10 caracteres."
            bytes > 72 -> "La contraseña es demasiado larga. Admite hasta 72 bytes."
            else -> null
        }
        feedback = issue.orEmpty()
        if (issue == null) {
            focus.clearFocus()
            register(name.trim(), email.trim(), password)
        }
    }
    LoginField("Nombre", name, { name = it.take(80); feedback = "" }, dark, !busy,
        KeyboardOptions(imeAction = ImeAction.Next))
    LoginField("Correo electrónico", email, { email = it.take(120); feedback = "" }, dark, !busy,
        KeyboardOptions(keyboardType = KeyboardType.Email, imeAction = ImeAction.Next))
    LoginField("Contraseña", password, { password = it.take(128); feedback = "" }, dark, !busy,
        KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions(onDone = { if (enabled) check() }),
        visual = if (reveal) VisualTransformation.None else PasswordVisualTransformation(),
        trailing = {
            TextButton(onClick = { reveal = !reveal }, enabled = !busy) {
                Text(if (reveal) "Ocultar" else "Mostrar")
            }
        },
    )
    val strength = when {
        password.isEmpty() -> 0
        length < 10 -> 1
        password.any(Char::isLetter) && password.any(Char::isDigit) -> 3
        else -> 2
    }
    LinearProgressIndicator(
        progress = { strength / 3f }, modifier = Modifier.fillMaxWidth(),
        color = if (strength == 1) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.primary,
    )
    Text(
        when (strength) {
            1 -> "Muy corta. Mínimo 10 caracteres."
            2 -> "Mejor si mezclas letras y números."
            3 -> "Buena contraseña."
            else -> "Mínimo 10 caracteres."
        }, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant,
    )
    ErrorText(feedback)
    if (wait > 0) Text("Puedes volver a intentar crear la cuenta en ${retryTime(wait)}.",
        color = MaterialTheme.colorScheme.onSurfaceVariant)
    BigButton(if (busy) "Creando cuenta…" else "Crear cuenta", enabled = enabled, onClick = check)
}

@Composable
private fun LoginField(
    label: String, value: String, change: (String) -> Unit, dark: Boolean, enabled: Boolean,
    keyboardOptions: KeyboardOptions, keyboardActions: KeyboardActions = KeyboardActions.Default,
    visual: VisualTransformation = VisualTransformation.None, trailing: (@Composable () -> Unit)? = null,
) {
    Column(verticalArrangement = Arrangement.spacedBy(7.dp)) {
        Text(label, style = MaterialTheme.typography.titleSmall)
        OutlinedTextField(
            value = value, onValueChange = change, singleLine = true, enabled = enabled,
            keyboardOptions = keyboardOptions, keyboardActions = keyboardActions,
            visualTransformation = visual, trailingIcon = trailing, shape = TilthShape,
            modifier = Modifier.fillMaxWidth().heightIn(min = 57.dp).semantics { contentDescription = label },
            colors = OutlinedTextFieldDefaults.colors(
                focusedContainerColor = if (dark) MaterialTheme.colorScheme.surface else Color.White,
                unfocusedContainerColor = if (dark) MaterialTheme.colorScheme.surface else Color.White,
            ),
        )
    }
}

private fun retryTime(seconds: Long): String {
    val minutes = seconds / 60
    val remainder = seconds % 60
    return if (minutes > 0) "$minutes min $remainder s" else "$remainder s"
}
