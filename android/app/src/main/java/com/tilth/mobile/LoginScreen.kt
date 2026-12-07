
package com.tilth.mobile

import android.app.Activity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.isSystemInDarkTheme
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
import androidx.compose.ui.platform.LocalContext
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
import kotlinx.coroutines.delay

@Composable
internal fun LoginScreen(
    server: String, busy: Boolean, message: String, cooldown: LoginCooldown?,
    login: (String, String, String) -> Unit,
    googleLogin: (String, String, Boolean) -> Unit, openDemo: (() -> Unit)?,
) {
    var address by rememberSaveable(server) { mutableStateOf(server) }
    var username by rememberSaveable { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var showPassword by remember { mutableStateOf(false) }
    var configure by rememberSaveable { mutableStateOf(false) }
    var accessHelp by rememberSaveable { mutableStateOf(false) }
    var note by rememberSaveable { mutableStateOf("") }
    var preferredDark by rememberSaveable { mutableStateOf<Boolean?>(null) }
    val dark = preferredDark ?: isSystemInDarkTheme()
    val focus = LocalFocusManager.current
    val activity = LocalContext.current as? Activity
    val googleConfig by produceState<GoogleAccess?>(null, address) {
        value = null
        delay(300)
        value = googleAccess(address)
    }
    val serverCooldown = cooldown?.takeIf { it.server == address.trim().trimEnd('/') }
    val waitSeconds by produceState(serverCooldown?.remainingSeconds() ?: 0L, serverCooldown) {
        value = serverCooldown?.remainingSeconds() ?: 0L
        while (value > 0) {
            delay(250)
            value = serverCooldown?.remainingSeconds() ?: 0L
        }
    }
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
                    OutlinedIconButton(
                        onClick = { preferredDark = !dark }, shape = TilthShape,
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                        modifier = Modifier.size(48.dp),
                    ) {
                        Icon(
                            painterResource(if (dark) R.drawable.login_sun else R.drawable.login_moon),
                            if (dark) "Cambiar a modo claro" else "Cambiar a modo oscuro",
                        )
                    }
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
                    Tab(selected = !accessHelp, onClick = { accessHelp = false },
                        text = { Text("Iniciar sesión", style = MaterialTheme.typography.labelLarge) })
                    Tab(selected = accessHelp, onClick = { accessHelp = true },
                        text = { Text("Crear cuenta", style = MaterialTheme.typography.labelLarge) })
                }

                AnimatedContent(targetState = accessHelp, modifier = Modifier.fillMaxWidth(),
                    transitionSpec = { screenMotion(if (targetState) 1 else -1) }, label = "Acceso a Tilth"
                ) { showHelp ->
                    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(14.dp)) {
                        Text(if (showHelp) "Crea tu cuenta" else "Hola de nuevo",
                            style = MaterialTheme.typography.headlineLarge, modifier = Modifier.semantics { heading() })
                        val google = googleConfig
                        if (activity != null && google != null && (!showHelp || google.registration)) {
                            GoogleAccessButton(activity, google.client, showHelp, !busy && waitSeconds == 0L,
                                onError = { note = it }, onToken = { credential ->
                                    focus.clearFocus()
                                    note = ""
                                    googleLogin(address, credential, showHelp)
                                })
                        }
                        if (showHelp) {
                            ErrorText(message)
                            ErrorText(note)

                            Text("Pide una cuenta a quien administra tu finca. Cuando la tengas, podrás ver las parcelas que te asigne.",
                                color = MaterialTheme.colorScheme.onSurfaceVariant)
                            BigButton("Ir a iniciar sesión") { accessHelp = false }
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
                focusedContainerColor = if (dark) Panel else Color.White,
                unfocusedContainerColor = if (dark) Panel else Color.White,
            ),
        )
    }
}

private fun retryTime(seconds: Long): String {
    val minutes = seconds / 60
    val remainder = seconds % 60
    return if (minutes > 0) "$minutes min $remainder s" else "$remainder s"
}
