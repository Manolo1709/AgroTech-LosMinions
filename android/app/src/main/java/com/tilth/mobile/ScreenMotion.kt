package com.tilth.mobile

import android.animation.ValueAnimator
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.ContentTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.ui.res.painterResource
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.unit.dp

internal const val ShortMotion = 220
internal const val ScreenDuration = 520
internal val TilthEase = CubicBezierEasing(.23f, 1f, .32f, 1f)
private val SweepEase = CubicBezierEasing(.77f, 0f, .175f, 1f)

internal fun screenMotion(direction: Int, vertical: Boolean = false): ContentTransform {
    if (!motionEnabled()) return EnterTransition.None togetherWith ExitTransition.None
    val entering = if (vertical) {
        slideInVertically(tween(ScreenDuration, easing = TilthEase)) { direction * it / 6 }
    } else {
        slideInHorizontally(tween(ScreenDuration, easing = TilthEase)) { direction * it / 5 }
    }
    val leaving = if (vertical) {
        slideOutVertically(tween(370, easing = TilthEase)) { -direction * it / 10 }
    } else {
        slideOutHorizontally(tween(370, easing = TilthEase)) { -direction * it / 9 }
    }
    return (entering + scaleIn(tween(ScreenDuration, easing = TilthEase), initialScale = .965f) +
        fadeIn(tween(340, delayMillis = 35)))
        .togetherWith(leaving + scaleOut(tween(370, easing = TilthEase), targetScale = .975f) + fadeOut(tween(290)))
}

internal fun panelEnter() =
    expandVertically(tween(410, easing = TilthEase)) + fadeIn(tween(310, delayMillis = 35))

internal fun panelExit() = shrinkVertically(tween(300, easing = TilthEase)) + fadeOut(tween(230))

internal fun motionEnabled(): Boolean = ValueAnimator.areAnimatorsEnabled()

@Composable
internal fun ThemeButton(dark: Boolean, changeTheme: () -> Unit, modifier: Modifier = Modifier) {
    IconButton(onClick = changeTheme, modifier = modifier.size(48.dp)) {
        AnimatedContent(dark, transitionSpec = {
            if (motionEnabled()) {
                (scaleIn(tween(420, easing = TilthEase), initialScale = .68f) + fadeIn(tween(350))) togetherWith
                    (scaleOut(tween(230), targetScale = .75f) + fadeOut(tween(220)))
            } else EnterTransition.None togetherWith ExitTransition.None
        }, label = "Cambio de tema") { isDark ->
            Icon(painterResource(if (isDark) R.drawable.login_sun else R.drawable.login_moon),
                if (isDark) "Cambiar a modo claro" else "Cambiar a modo oscuro")
        }
    }
}

@Composable
internal fun rememberReveal(delayMillis: Int = 0, visible: Boolean = true): State<Float> {
    val progress = remember { Animatable(if (motionEnabled()) 0f else 1f) }
    LaunchedEffect(progress, visible) {
        if (!motionEnabled()) progress.snapTo(1f)
        else if (visible) progress.animateTo(1f, tween(660, delayMillis, TilthEase))
    }
    return progress.asState()
}

@Composable
internal fun FieldReveal(
    delayMillis: Int = 0,
    modifier: Modifier = Modifier,
    onScroll: Boolean = false,
    content: @Composable () -> Unit,
) {
    var visible by remember(onScroll) { mutableStateOf(!onScroll) }
    val progress = rememberReveal(delayMillis, visible)
    val revealInViewport = if (visible) Modifier else Modifier.onGloballyPositioned { coordinates ->
        val threshold = (coordinates.size.height * .25f).coerceIn(1f, 48f)
        if (coordinates.boundsInWindow().height >= threshold) visible = true
    }
    Box(modifier.then(revealInViewport).clipToBounds()) {
        Box(Modifier.graphicsLayer {
            val value = progress.value
            translationY = 32.dp.toPx() * (1f - value)
            alpha = value
        }) { content() }
    }
}

private val SweepColors = listOf(
    Color(0xFF21382E), Color(0xFF315444), Color(0xFF61855A),
    Color(0xFFA8BD7F), Color(0xFF809967), Color(0xFF315444),
)

@Composable
internal fun ChapterSweep(chapter: Int, modifier: Modifier = Modifier) {
    val progress = remember { Animatable(1f) }
    var previous by remember { mutableIntStateOf(chapter) }
    var direction by remember { mutableIntStateOf(1) }
    LaunchedEffect(chapter) {
        if (previous != chapter) {
            direction = if (chapter > previous) 1 else -1
            previous = chapter
            if (!motionEnabled()) return@LaunchedEffect
            progress.snapTo(0f)
            progress.animateTo(1f, tween(690, easing = LinearEasing))
        }
    }
    Canvas(modifier.clipToBounds()) {
        val time = progress.value
        if (time <= 0f || time >= 1f) return@Canvas
        val rowHeight = size.height / SweepColors.size
        val skew = size.width * .075f
        val travel = size.width + 2 * skew
        for ((index, color) in SweepColors.withIndex()) {
            val lag = index * .037f
            val front = SweepEase.transform(((time - lag) / .42f).coerceIn(0f, 1f))
            val tail = SweepEase.transform(((time - lag - .28f) / .51f).coerceIn(0f, 1f))
            if (front <= tail) continue
            val top = index * rowHeight
            val bottom = top + rowHeight + 1f
            fun x(fraction: Float): Float {
                val edge = fraction * travel - skew
                return if (direction > 0) edge else size.width - edge
            }
            val trailing = x(tail)
            val leading = x(front)
            val diagonal = skew * direction
            drawPath(Path().apply {
                moveTo(trailing + diagonal, top)
                lineTo(leading + diagonal, top)
                lineTo(leading - diagonal, bottom)
                lineTo(trailing - diagonal, bottom)
                close()
            }, color.copy(alpha = .94f))
        }
    }
}
