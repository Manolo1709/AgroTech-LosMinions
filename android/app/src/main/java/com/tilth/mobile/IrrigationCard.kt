
package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import org.json.JSONObject

@Composable
internal fun IrrigationCard(api: TilthApi?, parcel: JSONObject, offline: Boolean) {
    val parcelId = parcel.optInt("id")
    var data by remember(parcelId) { mutableStateOf(parcel.optJSONObject("demo_irrigation")) }
    var error by remember(parcelId) { mutableStateOf(false) }
    var retry by remember(parcelId) { mutableIntStateOf(0) }
    val uri = LocalUriHandler.current
    LaunchedEffect(parcelId, offline, retry) {
        if (api == null || offline) return@LaunchedEffect
        error = false
        try {
            data = api.request("/parcels/$parcelId/irrigation") as JSONObject
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (_: Exception) {
            error = true
        }
    }
    Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Orientación de riego", style = MaterialTheme.typography.titleMedium)
            val current = data
            when {
                offline -> Text("Conéctate para consultar una recomendación actual.", color = InkMuted)
                error -> {
                    Text("No se pudo consultar el riego en este servidor.", color = InkMuted)
                    TextButton(onClick = { retry++ }) { Text("Reintentar") }
                }
                current == null && api != null -> LinearProgressIndicator(Modifier.fillMaxWidth())
                current != null -> {
                    val tone = when (current.string("decision")) {
                        "regar" -> 3
                        "esperar_lluvia" -> 2
                        "no_regar" -> 1
                        else -> 0
                    }
                    StateTag(tone, current.string("titulo"))
                    Text(current.string("detalle"))
                    val mm = current.optDouble("mm").takeIf { it.isFinite() && it > 0 }
                    val liters = current.optDouble("litros_total").takeIf { it.isFinite() && it > 0 }
                    if (mm != null) Text(
                        "${displayNumber(mm)} mm" + if (liters != null) " · ${displayNumber(liters, 0)} L" else "",
                        style = MaterialTheme.typography.titleMedium,
                    )
                    when (current.string("fuente")) {
                        "open-meteo" -> TextButton(onClick = { uri.openUri("https://open-meteo.com/") }) {
                            Text("Previsión de Open-Meteo")
                        }
                        "demo" -> Text("Ejemplo con datos ficticios", style = MaterialTheme.typography.bodySmall, color = InkMuted)
                        else -> Text("Basado en el sensor de suelo", style = MaterialTheme.typography.bodySmall, color = InkMuted)
                    }
                }
            }
        }
    }
}
