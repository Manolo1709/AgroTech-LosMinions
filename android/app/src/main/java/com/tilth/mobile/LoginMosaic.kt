
package com.tilth.mobile

import android.provider.Settings
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.RoundRect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.delay
import kotlin.random.Random

private data class MosaicTile(val initial: Int, val angle: Float)

private fun webTiles(): List<MosaicTile> {
    var seed = 7L
    fun draw(): Double {
        seed = seed * 16807 % 2147483647
        return seed / 2147483647.0
    }
    return List(21) {
        val random = draw()
        val state = when {
            random < .10 -> 2
            random < .45 -> 1
            random < .70 -> 3
            else -> 0
        }
        MosaicTile(state, (draw() * 4).toInt() * 90f)
    }
}

@Composable
internal fun LoginMosaic(dark: Boolean) {
    val tiles = remember { webTiles() }
    val states = remember { mutableStateListOf<Int>().apply { addAll(tiles.map { it.initial }) } }
    val context = LocalContext.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            while (Settings.Global.getFloat(context.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f) > 0f) {
                delay(1900)
                val index = Random.nextInt(tiles.size)
                states[index] = (states[index] + 1) % 4
            }
        }
    }

    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(7.dp)) {
        repeat(3) { row ->
            Row(horizontalArrangement = Arrangement.spacedBy(7.dp)) {
                repeat(7) { col ->
                    val index = row * 7 + col
                    val panel = if (dark) Raised else Color(0xFFE6E5D8)
                    val border = if (dark) Color(0xFF4D4E43) else Color(0xFFB4B3A5)
                    val hatch = if (dark) Chalk else Night
                    val color by animateColorAsState(
                        when (states[index]) {
                            2 -> Color(0xD96CC24A)
                            3 -> panel
                            else -> Color.Transparent
                        }, tween(1000), label = "Color de parcela")
                    val stripes by animateFloatAsState(if (states[index] == 1) .17f else 0f,
                        tween(1000), label = "Surcos de parcela")
                    Canvas(Modifier.weight(1f).aspectRatio(1f)) {
                        val width = size.width
                        val height = size.height
                        rotate(tiles[index].angle) {
                            val outline = Path().apply {
                                addRoundRect(RoundRect(
                                    left = 0f, top = 0f, right = width, bottom = height,
                                    topLeftCornerRadius = CornerRadius(width * .24f),
                                    bottomRightCornerRadius = CornerRadius(width * .40f),
                                ))
                            }
                            drawPath(outline, color)
                            if (stripes > 0f) clipPath(outline) {
                                var x = -height
                                val step = 8.dp.toPx()
                                while (x < width) {
                                    drawLine(hatch.copy(alpha = stripes), Offset(x, 0f),
                                        Offset(x + height, height), strokeWidth = 1.4.dp.toPx())
                                    x += step
                                }
                            }
                            drawPath(outline, border, style = Stroke(1.dp.toPx()))
                        }
                    }
                }
            }
        }
    }
}
