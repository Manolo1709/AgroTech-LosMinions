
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

private fun localDebugHost(host: String): Boolean {
    if (host in setOf("localhost", "[::1]", "::1")) return true
    val parts = host.split('.').map { it.toIntOrNull()?.takeIf { value -> value in 0..255 } }
    if (parts.size != 4 || parts.any { it == null }) return false
    return parts[0] in setOf(10, 127) || (parts[0] == 192 && parts[1] == 168) ||
        (parts[0] == 172 && (parts[1] ?: 0) in 16..31)
}

fun serverAddress(text: String): String {
    val normalized = text.trim().trimEnd('/')
    val uri = try { URI(normalized) } catch (_: Exception) { throw IllegalArgumentException("Escribe una dirección válida.") }
    require(uri.host != null && uri.rawUserInfo == null && uri.rawQuery == null && uri.rawFragment == null &&
        uri.rawPath.isNullOrEmpty() &&
        (uri.scheme == "https" || (BuildConfig.DEBUG && uri.scheme == "http" && localDebugHost(uri.host)))) {
        "Usa HTTPS para acceder al servidor, por ejemplo https://tilth.es."
    }
    return normalized
}

class TilthApi(server: String, private val token: String = "") {
    private val address = serverAddress(server)
    suspend fun request(path: String, method: String = "GET", body: JSONObject? = null): Any =
        withContext(Dispatchers.IO) { execute(path, method, body) }

    suspend fun uploadPhoto(id: Int, jpeg: ByteArray, shared: Boolean) = withContext(Dispatchers.IO) {
        val path = "/parcels/$id/photo"
        if (shared) {
            transfer(path, "POST", jpeg, "image/jpeg") { it.readBytes() }
        } else {
            execute(path, "PUT", JSONObject().put("jpeg", Base64.encodeToString(jpeg, Base64.NO_WRAP)))
        }
    }

    suspend fun image(id: Int): ByteArray = withContext(Dispatchers.IO) {
        transfer("/parcels/$id/photo", "GET") { input ->
            val bytes = ByteArray(6 * 1024 * 1024 + 1)
            var size = 0
            while (size < bytes.size) {
                val count = input.read(bytes, size, bytes.size - size)
                if (count < 0) break
                size += count
            }
            if (size == bytes.size) throw IOException("La foto es demasiado grande.")
            bytes.copyOf(size)
        }
    }

    suspend fun hasOwnPhoto(id: Int): Boolean? = withContext(Dispatchers.IO) {
        var own: Boolean? = null
        transfer("/parcels/$id/photo?format=image", "GET", headers = { connection ->
            own = when (connection.getHeaderField("X-Foto-Propia")) {
                "1" -> true
                "0" -> false
                else -> null
            }
        }) { }
        own
    }

    suspend fun downloadBackup(name: String, dest: java.io.OutputStream) = withContext(Dispatchers.IO) {
        require(name.matches(Regex("[a-zA-Z0-9._-]+")) && name.endsWith(".db.gz"))
        transfer("/backups/$name", "GET") { it.copyTo(dest) }
    }

    suspend fun downloadParcelCsv(id: Int, days: Int, destination: java.io.OutputStream) = withContext(Dispatchers.IO) {
        require(id > 0 && days in 1..31)
        transfer("/parcels/$id/export.csv?days=$days", "GET") { it.copyTo(destination) }
    }

    suspend fun reviewPhoto(alertId: Int, reviewId: String): ByteArray = withContext(Dispatchers.IO) {
        require(alertId > 0)
        val key = java.util.UUID.fromString(reviewId)
        transfer("/alerts/$alertId/reviews/$key/photo", "GET") { it.readLimited(120_000) }
    }

    internal fun accountPreferenceKey(username: String): String = "$address/$username"

    internal fun twinResource(path: String, method: String = "GET", data: JSONObject? = null): ByteArray =
        transfer(path, method, data?.toString()?.toByteArray(Charsets.UTF_8), "application/json",
            readTimeoutMillis = 60_000) { it.readLimited(8 * 1024 * 1024) }

    fun execute(path: String, method: String, body: JSONObject?): Any {
        val timeout = if (path == "/datos-reales" && method == "POST") 60_000 else 8000
        val text = transfer(path, method, body?.toString()?.toByteArray(Charsets.UTF_8), "application/json",
            readTimeoutMillis = timeout) {
            it.readLimited(8 * 1024 * 1024).toString(Charsets.UTF_8)
        }
        return when {
            text.startsWith("[") -> JSONArray(text)
            text.isNotBlank() -> JSONObject(text)
            else -> JSONObject()
        }
    }

    private fun <T> transfer(
        path: String, method: String, body: ByteArray? = null, contentType: String = "",
        readTimeoutMillis: Int = 8000,
        headers: ((HttpURLConnection) -> Unit)? = null,
        read: (java.io.InputStream) -> T,
    ): T {
        val connection = URI(address + "/api" + path).toURL().openConnection() as HttpURLConnection
        try {
            connection.instanceFollowRedirects = false
            connection.requestMethod = method
            connection.connectTimeout = 6000
            connection.readTimeout = readTimeoutMillis
            connection.setRequestProperty("Accept", "*/*")
            if (token.isNotEmpty()) connection.setRequestProperty("Authorization", "Bearer $token")
            if (body != null) {
                connection.doOutput = true
                connection.setRequestProperty("Content-Type", contentType)
                connection.setFixedLengthStreamingMode(body.size)
                connection.outputStream.use { it.write(body) }
            }
            val status = connection.responseCode
            if (status !in 200..299) {
                val text = runCatching { connection.errorStream?.use { it.readLimited(16 * 1024).toString(Charsets.UTF_8) } }
                    .getOrNull().orEmpty()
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
            headers?.invoke(connection)
            return connection.inputStream.use(read)
        } finally {
            connection.disconnect()
        }
    }
}

private fun java.io.InputStream.readLimited(limit: Int): ByteArray {
    val buffer = ByteArray(8192)
    val output = java.io.ByteArrayOutputStream()
    while (true) {
        val size = read(buffer)
        if (size == -1) return output.toByteArray()
        if (output.size() + size > limit) throw IOException("La respuesta del servidor es demasiado grande.")
        output.write(buffer, 0, size)
    }
}

class LocalData(context: Context) {
    private val prefs = context.getSharedPreferences("tilth", Context.MODE_PRIVATE)
    var darkTheme: Boolean?
        get() = if (prefs.contains("dark_theme")) prefs.getBoolean("dark_theme", false) else null
        set(value) {
            val edit = prefs.edit()
            if (value == null) edit.remove("dark_theme") else edit.putBoolean("dark_theme", value)
            edit.apply()
        }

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
        get() = prefs.getString("server", "https://tilth.es").orEmpty().ifBlank { "https://tilth.es" }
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

    fun login(): Login? = runCatching {
        val json = read("login") ?: return null
        Login(serverAddress(json.getString("server")), json.getString("username"), json.getString("token"), json.getString("role"))
    }.getOrNull()

    fun saveLogin(value: Login) {
        server = value.server
        save("login", JSONObject().put("server", value.server).put("username", value.username)
            .put("token", value.token).put("role", value.role))
    }

    fun snapshot(): JSONObject? = read("snapshot")
    fun saveSnapshot(value: JSONObject) = save("snapshot", value)
    private fun accountStorageKey(prefix: String, login: Login): String {
        val name = runCatching {
            val claims = Base64.decode(login.token.split('.')[1], Base64.URL_SAFE or Base64.NO_WRAP)
            JSONObject(claims.toString(Charsets.UTF_8)).getString("sub")
        }.getOrDefault(login.username)
        val digest = java.security.MessageDigest.getInstance("SHA-256")
            .digest("${login.server}\n$name".toByteArray(Charsets.UTF_8))
        return "$prefix-" + Base64.encodeToString(digest, Base64.NO_WRAP or Base64.URL_SAFE)
    }

    internal fun visitBook(login: Login): VisitBook {
        val name = accountStorageKey("visits", login)
        return VisitBook(read(name)?.objects("visits").orEmpty()) { rows ->
            save(name, JSONObject().put("visits", JSONArray(rows)))
        }
    }

    internal fun parcelPlaces(login: Login): ParcelPlaces {
        val name = accountStorageKey("places", login)
        val saved = read(name)
        fun entries(key: String) = saved?.optJSONArray(key)?.let { values ->
            List(values.length()) { values.optString(it) }.filter(String::isNotBlank)
        }.orEmpty()
        return ParcelPlaces(entries("locations"), entries("zones")) { locations, zones ->
            save(name, JSONObject().put("locations", JSONArray(locations)).put("zones", JSONArray(zones)))
        }
    }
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
