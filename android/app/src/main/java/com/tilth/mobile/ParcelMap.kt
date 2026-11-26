
package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import org.maplibre.android.MapLibre
import org.maplibre.android.camera.CameraPosition
import org.maplibre.android.geometry.LatLng
import org.maplibre.android.maps.MapLibreMap
import org.maplibre.android.maps.MapView
import org.maplibre.android.maps.MapLibreMapOptions

@Composable
fun ParcelMap(lat: Double?, lon: Double?, dismiss: () -> Unit, select: (Double, Double) -> Unit) {
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    val online = rememberMapInternet()
    var basemap by remember { mutableStateOf(Basemap.Satellite) }
    var readyToSelect by remember { mutableStateOf(false) }
    var map by remember { mutableStateOf<MapLibreMap?>(null) }
    var failed by remember { mutableStateOf(false) }
    val view = remember {
        MapLibre.getInstance(context)
        MapView(context, MapLibreMapOptions.createFromAttributes(context).textureMode(true)).apply {
            onCreate(null)
            addOnDidFailLoadingMapListener { failed = true }
            getMapAsync { ready ->
                ready.setPrefetchZoomDelta(0)
                ready.cameraPosition = CameraPosition.Builder()
                    .target(LatLng(lat ?: 36.74, lon ?: -3.65)).zoom(if (lat == null) 10.0 else 14.0).build()
                map = ready
            }
        }
    }
    DisposableEffect(view, lifecycle) {
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START -> view.onStart()
                Lifecycle.Event.ON_RESUME -> view.onResume()
                Lifecycle.Event.ON_PAUSE -> view.onPause()
                Lifecycle.Event.ON_STOP -> view.onStop()
                else -> Unit
            }
        }
        lifecycle.addObserver(observer)
        onDispose {
            if (lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)) view.onPause()
            if (lifecycle.currentState.isAtLeast(Lifecycle.State.STARTED)) view.onStop()
            lifecycle.removeObserver(observer)
            view.onDestroy()
        }
    }
    LaunchedEffect(basemap, online) { failed = false }
    LaunchedEffect(map, basemap, online, failed) {
        readyToSelect = false
        map?.setStyle(basemapStyle(basemap.takeIf { online && !failed })) { readyToSelect = online && !failed }
    }
    AlertDialog(
        onDismissRequest = dismiss,
        title = { Text("Punto de la parcela") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Centra la parcela en el mapa y pulsa Seleccionar.")
                BasemapPicker(basemap) { basemap = it }
                if (failed || !online) ErrorText("Necesitas conexión para ver el mapa y marcar el punto.")
                Box(Modifier.fillMaxWidth().height(280.dp), contentAlignment = androidx.compose.ui.Alignment.Center) {
                    AndroidView(factory = { view }, modifier = Modifier.fillMaxSize())
                    Text("+", style = MaterialTheme.typography.headlineLarge, color = MaterialTheme.colorScheme.error)
                }
                if (online && !failed) BasemapAttribution(basemap)
            }
        },
        confirmButton = {
            TextButton(enabled = readyToSelect, onClick = {
                map?.cameraPosition?.target?.let { select(it.latitude, it.longitude) }
            }) { Text("Seleccionar") }
        },
        dismissButton = { TextButton(onClick = dismiss) { Text("Cancelar") } },
    )
}
