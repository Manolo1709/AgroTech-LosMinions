package com.tilth.mobile

import android.app.Activity
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.credentials.CredentialManager
import androidx.credentials.CustomCredential
import androidx.credentials.GetCredentialRequest
import androidx.credentials.exceptions.GetCredentialCancellationException
import com.google.android.libraries.identity.googleid.GetSignInWithGoogleOption
import com.google.android.libraries.identity.googleid.GoogleIdTokenCredential
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import org.json.JSONObject

internal data class GoogleAccess(val client: String, val registration: Boolean)

internal suspend fun googleAccess(address: String): GoogleAccess? {
    return try {
        val server = serverAddress(address)
        if (!server.startsWith("https://")) return null
        val config = TilthApi(server).request("/auth/google/config") as JSONObject
        val client = config.string("client_id")
        if (client.isBlank()) null else GoogleAccess(client, config.optBoolean("registro"))
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (_: Exception) {
        null
    }
}

@Composable
internal fun GoogleAccessButton(
    activity: Activity, client: String, register: Boolean, enabled: Boolean,
    onError: (String) -> Unit, onToken: (String) -> Unit,
) {
    val scope = rememberCoroutineScope()
    var choosing by remember { mutableStateOf(false) }
    OutlinedButton(
        onClick = {
            choosing = true
            scope.launch {
                try {
                    val request = GetCredentialRequest.Builder()
                        .addCredentialOption(GetSignInWithGoogleOption.Builder(client).build())
                        .build()
                    val credential = CredentialManager.create(activity).getCredential(activity, request).credential
                    require(credential is CustomCredential &&
                        credential.type == GoogleIdTokenCredential.TYPE_GOOGLE_ID_TOKEN_CREDENTIAL)
                    onToken(GoogleIdTokenCredential.createFrom(credential.data).idToken)
                } catch (_: GetCredentialCancellationException) {
                    // The user closed the account picker.
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    onError(if (register) "No se pudo abrir el selector de Google. Vuelve a intentarlo."
                        else "No se pudo abrir el selector de Google. Puedes entrar con tu usuario de Tilth.")
                } finally {
                    choosing = false
                }
            }
        },
        enabled = enabled && !choosing, shape = TilthShape,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        colors = ButtonDefaults.outlinedButtonColors(containerColor = Color.White, contentColor = Color(0xFF1F1F1F)),
        modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
    ) {
        GoogleMark()
        Spacer(Modifier.width(10.dp))
        Text(if (register) "Registrarse con Google" else "Continuar con Google")
    }
}

@Composable
internal fun GoogleRegistrationPending() {
    OutlinedButton(
        onClick = {}, enabled = false, shape = TilthShape,
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
        colors = ButtonDefaults.outlinedButtonColors(disabledContentColor = MaterialTheme.colorScheme.onSurfaceVariant),
        modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
    ) {
        GoogleMark()
        Spacer(Modifier.width(10.dp))
        Column {
            Text("Registrarse con Google")
            Text("Pronto", style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
private fun GoogleMark() {
    Icon(painterResource(R.drawable.google_mark), null, Modifier.size(20.dp), tint = Color.Unspecified)
}
