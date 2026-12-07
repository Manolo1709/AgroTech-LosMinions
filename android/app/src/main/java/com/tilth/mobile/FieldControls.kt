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
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp

internal val LeafTint = Color(0xFFE6EDD6)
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
internal fun FieldSummary(size: Int, alerts: Int, scrollOffset: () -> Int, openAlerts: () -> Unit) {
    val arrival = rememberReveal()
    val motionEnabled = ValueAnimator.areAnimatorsEnabled()
    Surface(shape = FieldShape, color = Forest, contentColor = Color.White, modifier = Modifier.fillMaxWidth()) {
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
                    Text(if (size == 1) "1 parcela" else "$size parcelas",
                        style = MaterialTheme.typography.bodyLarge, color = Color.White)
                }
                if (alerts > 0) FieldReveal(245) {
                    Button(
                        onClick = openAlerts, shape = FieldRounded,
                        modifier = Modifier.heightIn(min = 48.dp),
                        colors = ButtonDefaults.buttonColors(containerColor = LeafTint, contentColor = Forest),
                    ) {
                        Icon(painterResource(R.drawable.state_alerta), null, Modifier.size(19.dp))
                        Spacer(Modifier.width(8.dp))
                        Text(if (alerts == 1) "1 aviso activo" else "$alerts avisos activos")
                    }
                }
            }
        }
    }
}
