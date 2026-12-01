
package com.tilth.mobile

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.lifecycleScope
import androidx.lifecycle.repeatOnLifecycle
import com.google.firebase.messaging.FirebaseMessaging
import org.json.JSONObject
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private lateinit var store: LocalData
    private var login by mutableStateOf<Login?>(null)
    private var dashboard by mutableStateOf<JSONObject?>(null)
    private var demo by mutableStateOf<JSONObject?>(null)
    private var offline by mutableStateOf(false)
    private var message by mutableStateOf("")
    private var easyReading by mutableStateOf(false)
    private var busy by mutableStateOf(false)
    private var loginCooldown by mutableStateOf<LoginCooldown?>(null)
    private var refreshInProgress = false
    private var pushToken: String? = null
    private var pushRegistered = false

    private var notificationParcel by mutableStateOf<Int?>(null)
    private var demoNoticeToPost: Int? = null

    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val parcel = demoNoticeToPost
        demoNoticeToPost = null
        if (parcel != null) {
            if (granted) showDemoNotice(this, parcel)
            else message = "Android no ha concedido el permiso de notificaciones."
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        savedInstanceState?.getString("login_retry_server")?.let { server ->
            loginCooldown = LoginCooldown(server, savedInstanceState.getLong("login_retry_until"))
                .takeIf { it.remainingSeconds() > 0 }
        }
        store = LocalData(this)
        easyReading = store.easyReading
        login = store.login()
        if (login != null) dashboard = store.snapshot()
        offline = dashboard != null
        notificationParcel = savedInstanceState?.getInt(PARCEL_EXTRA)?.takeIf { it > 0 }
        receiveNotice(intent)
        setContent {
            TilthTheme {
                val session = login
                val sample = demo
                val fieldOpen = session != null || sample != null
                if (fieldOpen) SideEffect {
                    WindowCompat.getInsetsController(window, window.decorView).apply {
                        isAppearanceLightStatusBars = true
                        isAppearanceLightNavigationBars = true
                    }
                }
                Surface(Modifier.fillMaxSize(), color = if (fieldOpen) FieldBackground else Night) {
                    when {
                        session != null -> key(session.token) {
                            DashboardScreen(
                                api = remember(session) { TilthApi(session.server, session.token) },
                                username = session.username,
                                isAdmin = session.role == "admin",
                                canWrite = session.role in setOf("admin", "tecnico"),
                                dashboard = dashboard,
                                offline = offline,
                                message = message,
                                busy = busy,
                                pushEnabled = firebaseReady(this),
                                enablePush = { registerPush(session, ask = true) },
                                refresh = { lifecycleScope.launch { refresh(session) } },
                                logout = ::signOut,
                                submit = ::submit,
                                notificationParcel = notificationParcel,
                                consumeNotification = { notificationParcel = null },
                                easyReading = easyReading, toggleEasy = { easyReading = !easyReading; store.easyReading = easyReading },
                            )
                        }
                        sample != null -> key("demo") {
                            DashboardScreen(
                                api = null,
                                username = "",
                                isAdmin = false,
                                canWrite = false,
                                dashboard = sample,
                                offline = false,
                                message = message,
                                busy = false,
                                pushEnabled = false,
                                enablePush = {},
                                refresh = {},
                                logout = { demo = null },
                                submit = { _, _, _, _ -> },
                                notificationParcel = notificationParcel,
                                consumeNotification = { notificationParcel = null },
                                easyReading = easyReading, toggleEasy = { easyReading = !easyReading; store.easyReading = easyReading },
                                testNotification = ::postDemoNotice,
                            )
                        }
                        else -> LoginScreen(
                            store.server, busy, message, loginCooldown, ::signIn,
                            if (BuildConfig.DEBUG) ::openDemo else null,
                        )
                    }
                }
            }
        }
        lifecycleScope.launch {
            repeatOnLifecycle(Lifecycle.State.STARTED) {
                while (true) {
                    login?.let { refresh(it) }
                    delay(5000)
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        receiveNotice(intent)
        login?.let { session -> lifecycleScope.launch { refresh(session) } }
    }

    private fun receiveNotice(intent: Intent) {
        val id = runCatching { intent.getStringExtra(PARCEL_EXTRA)?.toIntOrNull() }.getOrNull()
            ?.takeIf { it > 0 } ?: return
        val demoPush = intent.getBooleanExtra(DEMO_NOTICE_EXTRA, false)
        intent.removeExtra(PARCEL_EXTRA)
        intent.removeExtra(DEMO_NOTICE_EXTRA)
        if (demoPush && (!BuildConfig.DEBUG || login != null)) return
        if (demoPush && demo == null) openDemo()
        if (!demoPush) demo = null
        notificationParcel = id
    }

    private fun postDemoNotice(parcel: Int) {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            demoNoticeToPost = parcel
            notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            showDemoNotice(this, parcel)
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        loginCooldown?.takeIf { it.remainingSeconds() > 0 }?.let {
            outState.putString("login_retry_server", it.server)
            outState.putLong("login_retry_until", it.untilElapsedMs)
        }
        notificationParcel?.let { outState.putInt(PARCEL_EXTRA, it) }
        super.onSaveInstanceState(outState)
    }

    private fun openDemo() {
        if (!BuildConfig.DEBUG || busy) return
        runCatching {
            assets.open("demo_dashboard.json").bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
        }.onSuccess {
            message = ""
            demo = it
        }.onFailure {
            message = "No se pudo abrir la demo."
        }
    }

    private fun signIn(address: String, username: String, password: String) = launchAction {
        val server = serverAddress(address)
        if (loginCooldown?.let { it.server == server && it.remainingSeconds() > 0 } == true) return@launchAction
        val response = try {
            TilthApi(server).request("/auth/login", "POST",
                JSONObject().put("username", username.trim()).put("password", password)) as JSONObject
        } catch (error: ApiError) {
            if (error.status != 429) throw error
            val wait = error.retryAfterSeconds ?: 30L
            loginCooldown = LoginCooldown(server, SystemClock.elapsedRealtime() + wait * 1000)
            return@launchAction
        }
        if (loginCooldown?.server == server) loginCooldown = null
        val session = Login(server, username.trim(), response.getString("access_token"), response.getString("role"))
        if (session.role in listOf("simulator", "device")) throw IllegalArgumentException("Usa una cuenta personal de Tilth.")
        store.clear()
        store.saveLogin(session)
        login = session
        refresh(session)
    }

    private fun signOut() {
        val session = login
        val token = pushToken
        notificationParcel = null
        clearSession()
        if (session != null && token != null) lifecycleScope.launch {
            runCatching { TilthApi(session.server, session.token).request("/push-devices", "DELETE", JSONObject().put("token", token)) }
            if (firebaseReady(this@MainActivity)) FirebaseMessaging.getInstance().deleteToken()
        }
    }

    private fun clearSession() {
        login = null
        dashboard = null
        offline = false
        pushToken = null
        pushRegistered = false
        message = ""
        store.clear()
    }

    private suspend fun refresh(session: Login) {
        if (refreshInProgress) return
        refreshInProgress = true
        try {
            val response = TilthApi(session.server, session.token).request("/dashboard") as JSONObject
            if (login != session) return
            dashboard = response
            offline = false
            runCatching { store.saveSnapshot(response) }
            if (!pushRegistered) registerPush(session)
        } catch (error: ApiError) {
            if (login != session) return
            if (error.status == 401 || error.status == 403) {
                clearSession()
                message = "Vuelve a iniciar sesión."
            } else offline = true
        } catch (_: IOException) {
            if (login == session) offline = true
        } catch (_: org.json.JSONException) {
            if (login == session) {
                offline = true
                message = "El servidor no devolvió los datos esperados."
            }
        } finally {
            refreshInProgress = false
        }
    }

    private fun registerPush(session: Login, ask: Boolean = false) {
        if (!firebaseReady(this)) return
        if (ask && Build.VERSION.SDK_INT >= 33) notifications.launch(Manifest.permission.POST_NOTIFICATIONS)
        FirebaseMessaging.getInstance().token.addOnSuccessListener { token ->
            if (login != session) return@addOnSuccessListener
            pushToken = token
            lifecycleScope.launch {
                runCatching {
                    TilthApi(session.server, session.token).request("/push-devices", "PUT", JSONObject().put("token", token))
                    if (login == session) pushRegistered = true
                }
            }
        }
    }

    private fun submit(path: String, method: String, body: JSONObject?, then: () -> Unit) = launchAction {
        val session = login ?: return@launchAction
        TilthApi(session.server, session.token).request(path, method, body)
        if (login == session) {
            then()
            refresh(session)
        }
    }

    private fun launchAction(action: suspend () -> Unit) {
        if (busy) return
        busy = true
        message = ""
        lifecycleScope.launch {
            try {
                action()
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (error: ApiError) {
                if (error.status == 401 && login != null) clearSession()
                message = error.message.orEmpty()
            } catch (error: IllegalArgumentException) {
                message = error.message ?: "Revisa los datos introducidos."
            } catch (_: IOException) {
                message = "No se ha podido conectar. Comprueba la conexión e inténtalo de nuevo."
            } catch (_: Exception) {
                message = "No se ha podido completar la operación."
            } finally {
                busy = false
            }
        }
    }
}

typealias Submit = (String, String, JSONObject?, () -> Unit) -> Unit

@Composable
fun Page(content: @Composable ColumnScope.() -> Unit) {
    Box(Modifier.fillMaxSize().safeDrawingPadding().imePadding(), contentAlignment = Alignment.TopCenter) {
        Column(
            Modifier.widthIn(max = 540.dp).fillMaxSize().verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 22.dp),
            horizontalAlignment = Alignment.Start,
            verticalArrangement = Arrangement.spacedBy(15.dp),
            content = content,
        )
    }
}

@Composable
fun Input(
    label: String, value: String,
    keyboardOptions: KeyboardOptions = KeyboardOptions.Default, enabled: Boolean = true,
    change: (String) -> Unit,
) = OutlinedTextField(
    value, change, label = { Text(label) }, singleLine = true, modifier = Modifier.fillMaxWidth(),
    keyboardOptions = keyboardOptions, enabled = enabled, shape = TilthShape,
)

@Composable
fun BigButton(label: String, enabled: Boolean = true, onClick: () -> Unit) {
    Button(onClick, enabled = enabled, shape = TilthShape, modifier = Modifier.fillMaxWidth().heightIn(min = 54.dp)) {
        Text(label, style = MaterialTheme.typography.labelLarge)
    }
}

@Composable
fun ErrorText(text: String) {
    if (text.isNotBlank()) Text(
        text, color = MaterialTheme.colorScheme.error,
        modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
    )
}

fun sensorLabel(type: String): String = when (type) {
    "temperatura" -> "Temperatura"
    "humedad_suelo" -> "Humedad del suelo"
    "humedad_ambiente" -> "Humedad ambiente"
    "luminosidad" -> "Luz"
    "ph" -> "pH"
    else -> type
}
