
package com.tilth.mobile

import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

internal val Night = Color(0xFF0E131C)
internal val Panel = Color(0xFF151E2B)
internal val Raised = Color(0xFF1D2939)
internal val Line = Color(0xFF35455D)
internal val Chalk = Color(0xFFF4F3E8)
internal val Mist = Color(0xFFB0C0D4)
private val PaperInkMuted = Color(0xFF5E5D55)
internal val InkMuted: Color @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant
internal val FieldBackground: Color @Composable get() = MaterialTheme.colorScheme.background
internal val FieldPaper: Color @Composable get() = MaterialTheme.colorScheme.surface
internal val Forest: Color @Composable get() = MaterialTheme.colorScheme.primary
internal val FieldLine: Color @Composable get() = MaterialTheme.colorScheme.outlineVariant
internal val LeafTint: Color @Composable get() = MaterialTheme.colorScheme.primaryContainer
internal val TilthShape = RoundedCornerShape(4.dp)

private val DarkColors = darkColorScheme(
    primary = Chalk,
    onPrimary = Night,
    primaryContainer = Raised,
    onPrimaryContainer = Chalk,
    secondary = Mist,
    onSecondary = Night,
    background = Night,
    onBackground = Chalk,
    surface = Panel,
    surfaceVariant = Raised,
    surfaceContainer = Panel,
    surfaceContainerHigh = Raised,
    onSurface = Chalk,
    onSurfaceVariant = Mist,
    outline = Color(0xFF77776C),
    outlineVariant = Line,
    error = Color(0xFFFFA586),
    onError = Night,
    errorContainer = Color(0xFF342119),
    onErrorContainer = Color(0xFFFFB398),
)

private val PaperColors = lightColorScheme(
    primary = Night,
    onPrimary = Chalk,
    background = Chalk,
    onBackground = Night,
    surface = Chalk,
    onSurface = Night,
    onSurfaceVariant = PaperInkMuted,
    outline = Color(0xFF827F71),
    outlineVariant = Color(0xFFD0CDBF),
    error = Color(0xFFA63F18),
    onError = Chalk,
)

private val Inter = FontFamily(Font(R.font.inter))
private val Bricolage = FontFamily(Font(R.font.bricolage_grotesque))

private fun inter(size: Int, height: Int, spacing: Double = 0.0) = TextStyle(
    fontFamily = Inter, fontSize = size.sp, lineHeight = height.sp, letterSpacing = spacing.sp,
    fontWeight = FontWeight.Normal,
)

private fun label(size: Int, height: Int) = TextStyle(
    fontFamily = Bricolage, fontSize = size.sp, lineHeight = height.sp, fontWeight = FontWeight.Medium,
)

private val TilthTypography = Typography(
    displaySmall = inter(44, 48, -1.3),
    headlineLarge = inter(36, 41, -1.1),
    headlineMedium = inter(30, 35, -0.7),
    headlineSmall = inter(25, 30, -0.4),
    titleLarge = inter(22, 28, -0.4),
    titleMedium = inter(18, 24),
    titleSmall = inter(16, 21),
    bodyLarge = inter(17, 24),
    bodyMedium = inter(16, 23),
    bodySmall = inter(14, 20),
    labelLarge = label(16, 22),
    labelMedium = label(14, 20),
    labelSmall = label(13, 18),
)

@Composable
internal fun TilthTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = DarkColors,
        typography = TilthTypography,
        shapes = Shapes(TilthShape, TilthShape, TilthShape, TilthShape, TilthShape),
        content = content,
    )
}

@Composable
internal fun TilthLoginTheme(dark: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = if (dark) DarkColors else PaperColors, content = content)
}

private val FieldColors = lightColorScheme(
    primary = Color(0xFF1D382F), onPrimary = Color.White,
    primaryContainer = Color(0xFFE6EDD6), onPrimaryContainer = Color(0xFF1D382F),
    secondary = Color(0xFF5C7358), secondaryContainer = Color(0xFFE6EDD6),
    onSecondaryContainer = Color(0xFF1D382F),
    background = Color(0xFFF4F3E9), onBackground = Color(0xFF222A1F),
    surface = Color(0xFFFFFEF7), onSurface = Color(0xFF222A1F),
    surfaceContainer = Color(0xFFFFFEF7), surfaceContainerHigh = Color(0xFFEBECE0),
    surfaceVariant = Color(0xFFE9EDE2), onSurfaceVariant = PaperInkMuted,
    outline = Color(0xFF7B8475), outlineVariant = Color(0xFFDCE0D2),
    error = Color(0xFF8F3627), onError = Color.White,
)

internal fun appBackground(dark: Boolean): Color = if (dark) Night else FieldColors.background

@Composable
internal fun TilthFieldTheme(dark: Boolean, content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = if (dark) DarkColors.copy(
            primary = Color(0xFFABCFFF),
            primaryContainer = Color(0xFF253B55),
            secondaryContainer = Color(0xFF253B55),
            onSecondaryContainer = Color(0xFFD5E7FF),
            outline = Color(0xFF8293AA),
        ) else FieldColors,
        typography = TilthTypography.copy(
            headlineLarge = label(37, 43), headlineMedium = label(31, 37), titleLarge = label(22, 28),
        ),
        shapes = Shapes(RoundedCornerShape(12.dp), RoundedCornerShape(16.dp),
            RoundedCornerShape(21.dp), FieldShape, RoundedCornerShape(32.dp)),
        content = content,
    )
}
