package com.tilth.mobile

import android.content.Context
import android.location.Address
import android.location.Geocoder
import android.os.Build
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.maplibre.android.geometry.LatLng
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException

@Composable
internal fun MapPlaceSearch(enabled: Boolean, locate: (LatLng) -> Unit) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val focus = LocalFocusManager.current
    var query by rememberSaveable { mutableStateOf("") }
    var message by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    val search = {
        if (enabled && !busy && query.trim().length >= 3) {
            val term = query.trim()
            focus.clearFocus()
            busy = true
            message = ""
            scope.launch {
                try {
                    val results = withTimeoutOrNull(9000) { locateAddress(context, term) }
                    val result = results?.firstOrNull { it.hasLatitude() && it.hasLongitude() }
                    if (result != null) {
                        locate(LatLng(result.latitude, result.longitude))
                        message = result.getAddressLine(0).orEmpty()
                    } else message = if (results == null) "El buscador no responde. Puedes mover el mapa a mano."
                        else "No encontramos ese lugar. Prueba con el municipio y la provincia."
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    message = "No se pudo buscar. Puedes seguir moviendo el mapa a mano."
                } finally {
                    busy = false
                }
            }
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
        OutlinedTextField(query, { query = it.take(160) }, label = { Text("Pueblo o dirección") },
            singleLine = true, modifier = Modifier.weight(1f), shape = FieldRounded,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { search() }))
        FieldAction(onClick = search, enabled = enabled && !busy && query.trim().length >= 3) {
            Text("Buscar")
        }
    }
    if (busy) LinearProgressIndicator(Modifier.fillMaxWidth())
    if (message.isNotBlank()) Text(message, style = MaterialTheme.typography.bodySmall, color = InkMuted)
}

private suspend fun locateAddress(context: Context, term: String): List<Address> {
    if (!Geocoder.isPresent()) error("Geocoder unavailable")
    val geocoder = Geocoder(context, java.util.Locale.forLanguageTag("es-ES"))
    return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) suspendCancellableCoroutine { continuation ->
        geocoder.getFromLocationName(term, 3, object : Geocoder.GeocodeListener {
            override fun onGeocode(addresses: MutableList<Address>) { continuation.resume(addresses) }
            override fun onError(errorMessage: String?) {
                continuation.resumeWithException(java.io.IOException(errorMessage))
            }
        })
    } else withContext(Dispatchers.IO) {
        @Suppress("DEPRECATION")
        geocoder.getFromLocationName(term, 3).orEmpty()
    }
}
