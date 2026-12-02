
package com.tilth.mobile

import androidx.compose.animation.ContentTransform
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith

internal fun screenMotion(direction: Int, vertical: Boolean = false): ContentTransform {
    val entering = if (vertical) {
        slideInVertically(tween(330, easing = FastOutSlowInEasing)) { direction * it / 7 }
    } else {
        slideInHorizontally(tween(330, easing = FastOutSlowInEasing)) { direction * it / 6 }
    }
    val leaving = if (vertical) {
        slideOutVertically(tween(270, easing = FastOutSlowInEasing)) { -direction * it / 12 }
    } else {
        slideOutHorizontally(tween(270, easing = FastOutSlowInEasing)) { -direction * it / 10 }
    }
    return (entering + fadeIn(tween(270))).togetherWith(leaving + fadeOut(tween(220)))
}
