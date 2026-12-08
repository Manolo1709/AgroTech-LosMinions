package com.tilth.mobile

import android.animation.ValueAnimator
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp

internal val FieldRounded = RoundedCornerShape(percent = 50)
internal val FieldClay = Color(0xFFA7462C)

@Composable
internal fun FieldAction(
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    content: @Composable RowScope.() -> Unit,
) {
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val radius by animateDpAsState(if (pressed) 18.dp else 28.dp, tween(130), label = "Forma del botón")
    val scale by animateFloatAsState(if (pressed) .98f else 1f, tween(130), label = "Pulsación")
    OutlinedButton(
        onClick = onClick, enabled = enabled,
        modifier = modifier.heightIn(min = 50.dp).graphicsLayer { scaleX = scale; scaleY = scale },
        shape = RoundedCornerShape(radius), interactionSource = interaction,
        border = BorderStroke(1.dp, if (enabled) FieldLine else FieldLine.copy(alpha = .55f)),
        colors = ButtonDefaults.outlinedButtonColors(containerColor = FieldPaper, contentColor = Forest),
        contentPadding = PaddingValues(horizontal = 17.dp, vertical = 10.dp), content = content,
    )
}

@Composable
internal fun FieldFilter(
    selected: Boolean,
    onClick: () -> Unit,
    label: @Composable () -> Unit,
    modifier: Modifier = Modifier,
) {
    val background by animateColorAsState(if (selected) LeafTint else FieldPaper, label = "Fondo del filtro")
    Surface(
        selected = selected, onClick = onClick, shape = FieldRounded,
        color = background, contentColor = Forest,
        modifier = modifier.heightIn(min = 48.dp),
        border = BorderStroke(1.dp, if (selected) Forest.copy(alpha = .18f) else FieldLine),
    ) {
        Row(Modifier.padding(horizontal = 14.dp, vertical = 7.dp),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (selected) Icon(painterResource(R.drawable.state_ok), null, Modifier.size(16.dp))
            ProvideTextStyle(MaterialTheme.typography.labelMedium, label)
        }
    }
}

@Composable
internal fun FieldSummary(
    parcels: List<org.json.JSONObject>, alerts: Int, scrollOffset: () -> Int,
    openAlerts: () -> Unit, openSensors: () -> Unit,
) {
    val counts = remember(parcels) {
        parcels.flatMap { it.objects("sensors") }.groupingBy { sensor ->
            when {
                sensor.optJSONObject("last") == null -> 0
                sensor.optBoolean("stale") || sensor.string("state") == "alerta" -> 3
                sensor.string("state") == "vigilar" -> 2
                else -> 1
            }
        }.eachCount()
    }
    val attention = counts[3] ?: 0
    val summary = when {
        counts.isEmpty() -> "Aún no hay sensores"
        attention == 1 -> "1 sensor necesita atención"
        attention > 1 -> "$attention sensores necesitan atención"
        (counts[2] ?: 0) > 0 -> "Hay sensores que conviene vigilar"
        (counts[0] ?: 0) > 0 -> "Hay sensores sin lecturas"
        else -> "Sensores en buen estado"
    }
    val labels = listOf(Triple(3, "Atención", Color(0xFFFFB29C)), Triple(2, "Vigilar", Color(0xFFF9D478)),
        Triple(1, "Bien", Color(0xFFC1E3A3)), Triple(0, "Sin lecturas", Color(0xFFCED8DB)))
    val arrival = rememberReveal()
    val motionEnabled = ValueAnimator.areAnimatorsEnabled()
    Surface(shape = FieldShape, color = Forest, contentColor = MaterialTheme.colorScheme.onPrimary, modifier = Modifier.fillMaxWidth()) {
        Box {
            Image(painterResource(R.drawable.tilth_olive_terraces), null,
                modifier = Modifier.matchParentSize().graphicsLayer {
                    if (motionEnabled) {
                        val scroll = (scrollOffset() / this.size.height.coerceAtLeast(1f)).coerceIn(0f, 1f)
                        val scale = 1.14f + .13f * (1f - arrival.value) + .05f * scroll
                        scaleX = scale
                        scaleY = scale
                        translationY = this.size.height * .065f * scroll
                    }
                }, contentScale = ContentScale.Crop)
            Column(
                Modifier.fillMaxWidth().heightIn(min = 228.dp)
                    .background(Brush.horizontalGradient(listOf(Color(0xF0172C25), Color(0x68162A22))))
                    .padding(20.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp, Alignment.Bottom),
            ) {
                FieldReveal(70) {
                    Text("Tus parcelas", style = MaterialTheme.typography.headlineLarge, color = Color.White)
                }
                FieldReveal(150) {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(summary, style = MaterialTheme.typography.titleLarge, color = Color.White)
                        if (counts.isNotEmpty()) {
                            Row(Modifier.fillMaxWidth().height(7.dp).clip(FieldRounded)) {
                                for ((key, name, color) in labels) {
                                    val count = counts[key] ?: continue
                                    Box(Modifier.weight(count.toFloat()).fillMaxHeight().background(color)
                                        .semantics { contentDescription = "$name: $count" })
                                }
                            }
                            Text(labels.mapNotNull { (key, name, _) -> counts[key]?.let { "$it $name" } }.joinToString(" · "),
                                style = MaterialTheme.typography.bodyMedium, color = Color.White)
                            TextButton(onClick = openSensors, colors = ButtonDefaults.textButtonColors(contentColor = Color.White)) {
                                Text("Ver sensores")
                            }
                        }
                    }
                }
                if (alerts > 0) FieldReveal(245) {
                    Button(
                        onClick = openAlerts, shape = FieldRounded,
                        modifier = Modifier.heightIn(min = 48.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = LeafTint, contentColor = Forest),
                    ) {
                        Icon(painterResource(R.drawable.state_alerta), null, Modifier.size(19.dp))
                        Spacer(Modifier.width(8.dp))
                        Text(if (alerts == 1) "1 aviso sin ver" else "$alerts avisos sin ver")
                    }
                }
            }
        }
    }
}

@Composable
internal fun SettingsDestination(
    title: String, detail: String, icon: Int, selected: Boolean = false, enabled: Boolean = true,
    open: () -> Unit,
) {
    Surface(onClick = open, enabled = enabled, shape = FieldShape,
        border = BorderStroke(1.dp, if (selected) Forest else FieldLine),
        color = if (selected) LeafTint else FieldPaper,
        contentColor = if (selected) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface,
        modifier = Modifier.fillMaxWidth()) {
        Row(Modifier.padding(14.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Surface(shape = FieldRounded, color = if (selected) FieldPaper else LeafTint, contentColor = Forest) {
                Box(Modifier.size(42.dp), contentAlignment = Alignment.Center) {
                    Icon(painterResource(icon), null, Modifier.size(22.dp))
                }
            }
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Text(detail, style = MaterialTheme.typography.bodyMedium, color = InkMuted)
            }
            Icon(painterResource(R.drawable.nav_chevron), null, Modifier.size(18.dp), tint = Forest)
        }
    }
}
