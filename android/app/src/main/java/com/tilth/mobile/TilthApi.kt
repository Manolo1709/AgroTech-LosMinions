
package com.tilth.mobile

import android.content.Context
import android.os.SystemClock
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URI
import java.security.KeyStore
import java.time.Instant
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

data class Login(val server: String, val username: String, val token: String, val role: String)
class ApiError(val status: Int, message: String, val retryAfterSeconds: Long? = null) : IOException(message)

internal data class LoginCooldown(val server: String, val untilElapsedMs: Long) {
    fun remainingSeconds(): Long =
        ((untilElapsedMs - SystemClock.elapsedRealtime() + 999) / 1000).coerceAtLeast(0)
}

private fun retryAfterSeconds(header: String?): Long? {
    val value = header?.trim()?.takeIf { it.isNotEmpty() } ?: return null
    val seconds = value.toLongOrNull() ?: runCatching {
        ZonedDateTime.parse(value, DateTimeFormatter.RFC_1123_DATE_TIME).toEpochSecond() -
            Instant.now().epochSecond
    }.getOrNull()
    return seconds?.coerceIn(1L, 24L * 60 * 60)
}

fun serverAddress(text: String): String {
    val normalized = text.trim().trimEnd('/')
    val uri = try { URI(normalized) } catch (_: Exception) { throw IllegalArgumentException("Escribe una dirección válida.") }
    require(uri.host != null && uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
        uri.rawPath.isNullOrEmpty() &&
        (uri.scheme == "https" || (BuildConfig.DEBUG && uri.scheme == "http"))) {
        "Escribe la dirección del servidor, por ejemplo https://tilth.example."
    }
    return normalized
}

class TilthApi(private val server: String, private val token: String = "") {
    suspend fun request(path: String, method: String = "GET", body: JSONObject? = null): Any =
        withContext(Dispatchers.IO) { execute(path, method, body) }

    fun execute(path: String, method: String, body: JSONObject?): Any {
        val connection = URI(server + "/api" + path).toURL().openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.requestMethod = method
            connection.connectTimeout = 6000
            connection.readTimeout = 8000
            connection.setRequestProperty("Accept", "application/json")
            if (token.isNotEmpty()) connection.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", "application/json")
                connection.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            }
            val status = connection.responseCode
            val text = (if (status in 200..299) connection.inputStream else connection.errorStream)
                ?.bufferedReader(Charsets.UTF_8)?.use { it.readText() }.orEmpty()
            if (status !in 200..299) {
                val detail = runCatching { JSONObject(text).opt("detail") }.getOrNull()
                throw ApiError(status, detail as? String ?: when (status) {
                    401 -> if (path == "/auth/login") "Usuario o contraseña incorrectos."
                           else "La sesión ha caducado. Vuelve a entrar."
                    403 -> "Tu cuenta no tiene permiso para esta acción."
                    422 -> "Revisa los valores del formulario."
                    429 -> "Demasiados intentos. Espera un momento antes de volver a probar."
                    else -> "El servidor no pudo completar la operación."
                }, if (status == 429) retryAfterSeconds(connection.getHeaderField("Retry-After")) else null)
            }
            return when {
                text.startsWith("[") -> JSONArray(text)
                text.isNotBlank() -> JSONObject(text)
                else -> JSONObject()
            }
        } finally {
            connection.disconnect()
        }
    }
}

class LocalData(context: Context) {
    private val prefs = context.getSharedPreferences("tilth", Context.MODE_PRIVATE)
    private val alias = "tilth-cache-v1"
    private val key: SecretKey
        get() {
            val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
            return store.getKey(alias, null) as? SecretKey
                ?: KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore").apply {
                    init(KeyGenParameterSpec.Builder(alias, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build())
                }.generateKey()
        }

    var server: String
        get() = prefs.getString("server", "").orEmpty()
        set(value) { prefs.edit().putString("server", value).apply() }

    private fun read(name: String): JSONObject? = runCatching {
        val payload = Base64.decode(prefs.getString(name, null) ?: return null, Base64.NO_WRAP)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, payload.copyOfRange(0, 12)))
        JSONObject(cipher.doFinal(payload.copyOfRange(12, payload.size)).toString(Charsets.UTF_8))
    }.getOrNull()

    private fun save(name: String, value: JSONObject) {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key)
        val payload = cipher.iv + cipher.doFinal(value.toString().toByteArray(Charsets.UTF_8))
        prefs.edit().putString(name, Base64.encodeToString(payload, Base64.NO_WRAP)).apply()
    }

    fun login(): Login? {
        val json = read("login") ?: return null
        return Login(json.getString("server"), json.getString("username"), json.getString("token"), json.getString("role"))
    }

    fun saveLogin(value: Login) {
        server = value.server
        save("login", JSONObject().put("server", value.server).put("username", value.username)
            .put("token", value.token).put("role", value.role))
    }

    fun snapshot(): JSONObject? = read("snapshot")
    fun saveSnapshot(value: JSONObject) = save("snapshot", value)
    fun clear() { prefs.edit().remove("login").remove("snapshot").apply() }
}

fun JSONArray.objects(): List<JSONObject> = List(length()) { getJSONObject(it) }
fun JSONObject.objects(key: String): List<JSONObject> = optJSONArray(key)?.objects().orEmpty()
fun JSONObject.string(key: String): String = if (isNull(key)) "" else optString(key)
fun JSONObject.number(key: String): Any = opt(key) ?: JSONObject.NULL

fun localTime(value: String): String = runCatching {
    val date = Instant.parse(value).atZone(java.time.ZoneId.systemDefault())
    java.time.format.DateTimeFormatter.ofPattern("d/M/yyyy, HH:mm").format(date)
}.getOrDefault(value)
