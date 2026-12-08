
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
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.interaction.collectIsPressedAsState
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
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

class MainActivity : ComponentActivity() {
    private lateinit var store: LocalData
    private var login by mutableStateOf<Login?>(null)
    private var themePreference by mutableStateOf<Boolean?>(null)
    private var dashboard by mutableStateOf<JSONObject?>(null)
    private var demo by mutableStateOf<JSONObject?>(null)
    private var offline by mutableStateOf(false)
    private var message by mutableStateOf("")
    private var busy by mutableStateOf(false)
    private var loginCooldown by mutableStateOf<LoginCooldown?>(null)
    private var registrationCooldown by mutableStateOf<LoginCooldown?>(null)
    private var welcomeUsername by mutableStateOf<String?>(null)
    private var refreshInProgress = false
    private var pushToken: String? = null
    private var pushRegistered = false

    private var notificationParcel by mutableStateOf<Int?>(null)
    private var demoNoticeToPost: Int? = null

    private val notifications = registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val parcel = demoNoticeToPost
        demoNoticeToPost = null
        if (parcel != null) {
            if (granted) publishDemoNotice(parcel)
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
        themePreference = store.darkTheme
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
                val dark = themePreference ?: isSystemInDarkTheme()
                val changeTheme = {
                    themePreference = !dark
                    store.darkTheme = !dark
                }
                if (fieldOpen) SideEffect {
                    WindowCompat.getInsetsController(window, window.decorView).apply {
                        isAppearanceLightStatusBars = !dark
                        isAppearanceLightNavigationBars = !dark
                    }
                }
                Surface(Modifier.fillMaxSize(), color = if (fieldOpen) appBackground(dark) else Night) {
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
                                createParcel = ::createParcel,
                                notificationParcel = notificationParcel,
                                consumeNotification = { notificationParcel = null },
                                visits = remember(session) { store.visitBook(session) },
                                places = remember(session) { store.parcelPlaces(session) },
                                dark = dark, changeTheme = changeTheme, changePassword = ::updatePassword,
                            )
                            welcomeUsername?.let { created ->
                                TilthFieldTheme(dark) {
                                    AlertDialog(
                                        onDismissRequest = { welcomeUsername = null },
                                        title = { Text("Cuenta creada") },
                                        text = { Text("Tu usuario es «$created». Úsalo con tu contraseña para volver a entrar.") },
                                        confirmButton = {
                                            TextButton(onClick = { welcomeUsername = null }) { Text("Continuar") }
                                        },
                                    )
                                }
                            }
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
                                submit = ::submitDemo,
                                createParcel = ::createDemoParcel,
                                notificationParcel = notificationParcel,
                                consumeNotification = { notificationParcel = null },
                                visits = remember { VisitBook() },
                                places = remember { ParcelPlaces() },
                                dark = dark, changeTheme = changeTheme,
                                testNotification = ::postDemoNotice,
                            )
                        }
                        else -> LoginScreen(
                            store.server, busy, message, loginCooldown, registrationCooldown, ::signIn, ::signInGoogle,
                            ::registerAccount, if (BuildConfig.DEBUG) ::openDemo else null, dark, changeTheme,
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
            publishDemoNotice(parcel)
        }
    }

    private fun publishDemoNotice(parcel: Int) {
        message = if (showDemoNotice(this, parcel)) "" else "Activa las notificaciones de Tilth en los ajustes de Android para probar el aviso."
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
        finishSignIn(server, username.trim(), response)
    }

    private fun registerAccount(address: String, name: String, email: String, password: String) = launchAction {
        val server = serverAddress(address)
        if (registrationCooldown?.let { it.server == server && it.remainingSeconds() > 0 } == true) return@launchAction
        val response = try {
            TilthApi(server).request("/auth/register", "POST",
                JSONObject().put("name", name).put("email", email).put("password", password)) as JSONObject
        } catch (error: ApiError) {
            when (error.status) {
                404 -> throw IllegalArgumentException("El registro con correo no está abierto en este servidor.")
                429 -> {
                    registrationCooldown = LoginCooldown(server,
                        SystemClock.elapsedRealtime() + (error.retryAfterSeconds ?: 30L) * 1000)
                    return@launchAction
                }
                else -> throw error
            }
        }
        val username = response.getString("username")
        registrationCooldown = null
        finishSignIn(server, username, response)
        if (login?.username == username && login?.server == server) welcomeUsername = username
    }

    private fun signInGoogle(address: String, credential: String, register: Boolean) = launchAction {
        val server = serverAddress(address)
        require(server.startsWith("https://"))
        if (loginCooldown?.let { it.server == server && it.remainingSeconds() > 0 } == true) return@launchAction
        val response = try {
            val path = if (register) "/auth/google/registro" else "/auth/google"
            TilthApi(server).request(path, "POST", JSONObject().put("credential", credential)) as JSONObject
        } catch (error: ApiError) {
            if (error.status != 429) throw error
            loginCooldown = LoginCooldown(server, SystemClock.elapsedRealtime() + (error.retryAfterSeconds ?: 30L) * 1000)
            return@launchAction
        }
        val payload = response.getString("access_token").split('.')[1]
        val username = JSONObject(android.util.Base64.decode(payload, android.util.Base64.URL_SAFE).toString(Charsets.UTF_8))
            .getString("sub")
        loginCooldown = null
        finishSignIn(server, username, response)
    }

    private suspend fun finishSignIn(server: String, username: String, response: JSONObject) {
        val session = Login(server, username, response.getString("access_token"), response.getString("role"))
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
        if (session != null) lifecycleScope.launch {
            val api = TilthApi(session.server, session.token)
            if (token != null) runCatching { api.request("/push-devices", "DELETE", JSONObject().put("token", token)) }
            runCatching { api.request("/auth/logout", "POST") }
            try {
                androidx.credentials.CredentialManager.create(this@MainActivity)
                    .clearCredentialState(androidx.credentials.ClearCredentialStateRequest())
            } catch (cancelled: kotlinx.coroutines.CancellationException) {
                throw cancelled
            } catch (_: androidx.credentials.exceptions.ClearCredentialException) {
                // A credential provider may not be installed.
            }
            if (firebaseReady(this@MainActivity)) FirebaseMessaging.getInstance().deleteToken()
        }
    }

    private fun clearSession() {
        welcomeUsername = null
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
                message = "Tu sesión ya no está activa. Vuelve a entrar."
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

    private fun submitDemo(path: String, method: String, body: JSONObject?, done: () -> Unit) {
        val sample = demo ?: return
        val parts = path.trim('/').split('/')
        val target = parts.getOrNull(1)?.toIntOrNull() ?: return
        val updated = JSONObject(sample.toString())
        if (parts.first() == "alerts" && parts.getOrNull(2) == "ack" && method == "POST") {
            val history = updated.objects("alert_history")
            history.firstOrNull { it.optInt("id") == target }?.put("acknowledged", true)
            updated.put("open_alerts", JSONArray(updated.objects("open_alerts").filter { it.optInt("id") != target }))
        } else {
            val parcels = updated.objects("parcels")
            val now = fieldClock(null, sample.string("generated_at")).toString()
            fun addJournal(parcel: JSONObject, record: JSONObject) {
                val entries = parcel.objects("demo_journal")
                val id = (entries.maxOfOrNull { it.optInt("id") } ?: 0) + 1
                parcel.put("demo_journal", JSONArray(entries + record.put("id", id).put("t", now).put("author", "Demo")))
            }
            if (parts.first() == "parcels" && body != null) {
                val parcel = parcels.firstOrNull { it.optInt("id") == target } ?: return
                val record = JSONObject(body.toString())
                when (parts.getOrNull(2)) {
                    "log" -> if (method == "POST") {
                        val mm = record.optDouble("mm").takeIf(Double::isFinite)
                        val title = if (mm == null) "Nota" else "Riego de ${displayNumber(mm)} mm"
                        addJournal(parcel, record.put("title", title))
                    } else return
                    "irrigations" -> if (method == "POST") {
                        val id = (parcels.flatMap { it.objects("demo_plans") }.maxOfOrNull { it.optInt("id") } ?: 0) + 1
                        parcel.put("demo_plans", JSONArray(parcel.objects("demo_plans") +
                            record.put("id", id).put("status", "pendiente")))
                    } else return
                    "treatments" -> if (method == "PUT") {
                        val product = record.string("product")
                        val treatments = parcel.objects("demo_treatments")
                        val previous = treatments.firstOrNull { it.string("product").equals(product, ignoreCase = true) }
                        val id = previous?.optInt("id") ?: ((treatments.maxOfOrNull { it.optInt("id") } ?: 0) + 1)
                        parcel.put("demo_treatments", JSONArray(treatments.filter { it.optInt("id") != id } + record.put("id", id)))
                    } else return
                    else -> return
                }
            } else if (parts.first() == "irrigations") {
                val parcel = parcels.firstOrNull { candidate -> candidate.objects("demo_plans").any { it.optInt("id") == target } } ?: return
                val plan = parcel.objects("demo_plans").first { it.optInt("id") == target }
                if (plan.string("status") != "pendiente") return
                when {
                    method == "PATCH" && body != null -> {
                        for (key in listOf("start", "mm", "note")) plan.put(key, body.get(key))
                        plan.remove("due")
                    }
                    method == "DELETE" -> plan.put("status", "cancelado")
                    method == "POST" && parts.getOrNull(2) == "done" -> {
                        val mm = plan.optDouble("mm")
                        plan.put("status", "hecho").put("done_at", now).put("done_mm", mm)
                        addJournal(parcel, JSONObject().put("kind", "riego").put("mm", mm)
                            .put("title", "Riego de ${displayNumber(mm)} mm").put("text", plan.string("note")))
                    }
                    else -> return
                }
            } else return
        }
        demo = updated
        message = ""
        done()
    }

    private fun createDemoParcel(body: JSONObject, done: (Int) -> Unit) {
        val sample = demo ?: return
        val parcels = sample.objects("parcels")
        val name = body.string("name")
        if (parcels.any { it.string("name").equals(name, ignoreCase = true) }) {
            message = "Ya hay una parcela con ese nombre."
            return
        }
        val id = (parcels.maxOfOrNull { it.optInt("id") } ?: 0) + 1
        val parcel = JSONObject(body.toString()).put("id", id).put("sensors", org.json.JSONArray())
        demo = JSONObject(sample.toString()).put("parcels", org.json.JSONArray(parcels + parcel))
        message = ""
        done(id)
    }

    private fun createParcel(body: JSONObject, done: (Int) -> Unit) = launchAction {
        val session = login ?: return@launchAction
        val response = TilthApi(session.server, session.token).request("/parcels", "POST", body) as JSONObject
        refresh(session)
        if (login == session) done(response.getInt("id"))
    }

    private fun updatePassword(current: String, replacement: String) = launchAction {
        val session = login ?: return@launchAction
        val body = JSONObject().put("current_password", current).put("new_password", replacement)
        TilthApi(session.server, session.token).request("/me/password", "POST", body)
        if (login == session) clearSession()
        if (login == null) message = "Contraseña guardada. Vuelve a iniciar sesión."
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
typealias CreateParcel = (JSONObject, (Int) -> Unit) -> Unit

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
    val interaction = remember { androidx.compose.foundation.interaction.MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val radius by animateDpAsState(if (pressed) 18.dp else 30.dp, tween(130), label = "Forma del botón")
    val scale by animateFloatAsState(if (pressed) .98f else 1f, tween(130), label = "Pulsación")
    Button(onClick, enabled = enabled, shape = androidx.compose.foundation.shape.RoundedCornerShape(radius),
        interactionSource = interaction,
        modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp).graphicsLayer { scaleX = scale; scaleY = scale }) {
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
