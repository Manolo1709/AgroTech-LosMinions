
package com.tilth.mobile

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import org.json.JSONObject
import kotlin.math.max
import kotlin.math.min

internal data class StateColors(val background: Color, val ink: Color, val icon: Int)
internal fun stateColors(level: Int): StateColors = when (level) {
    3 -> StateColors(Color(0xFFF8DDD2), Color(0xFF8F3627), R.drawable.state_alerta)
    2 -> StateColors(Color(0xFFF8E9BF), Color(0xFF634A16), R.drawable.state_vigilar)
    1 -> StateColors(Color(0xFFDEECD9), Color(0xFF355B31), R.drawable.state_ok)
    else -> StateColors(Color(0xFFE8EDF0), Color(0xFF344F5E), R.drawable.nav_info)
}

@Composable
internal fun StateTag(level: Int, label: String, onPhoto: Boolean = false) {
    val colors = stateColors(level)
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = colors.background.copy(alpha = if (onPhoto) .97f else 1f),
        contentColor = colors.ink,
    ) {
        Row(Modifier.padding(horizontal = 9.dp, vertical = 4.dp), verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Icon(painterResource(colors.icon), null, Modifier.size(17.dp))
            Text(label, style = MaterialTheme.typography.labelMedium)
        }
    }
}

@Composable
internal fun FieldSensorCard(sensor: JSONObject, canEdit: Boolean, simple: Boolean, history: () -> Unit, edit: () -> Unit) {
    val last = sensor.optJSONObject("last")
    val current = last?.optDouble("value")
    val unit = sensor.string("unit")
    val state = when {
        sensor.optBoolean("stale") -> 3 to "Sensor sin conexión"
        sensor.string("state") == "alerta" -> 3 to "Fuera de los límites"
        sensor.string("state") == "vigilar" -> 2 to "Conviene vigilar"
        sensor.string("state") == "ok" -> 1 to "En su punto"
        else -> 0 to "Esperando lecturas"
    }
    Surface(
        color = FieldPaper, shape = FieldShape, border = BorderStroke(1.dp, FieldLine),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(17.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
            Text(sensorLabel(sensor.string("type")), style = MaterialTheme.typography.titleLarge)
            if (current != null && current.isFinite()) Text("${displayNumber(current)} $unit",
                style = if (simple) MaterialTheme.typography.displaySmall.copy(fontSize = 51.sp) else MaterialTheme.typography.displaySmall, color = Forest)
            StateTag(state.first, state.second)
            val low = sensor.optDouble("range_low")
            val high = sensor.optDouble("range_high")
            if (!simple && current != null && current.isFinite() && low.isFinite() && high.isFinite() && high > low &&
                !sensor.optBoolean("stale")) {
                IdealRange(low, high, current, stateColors(state.first).ink)
                Text("Rango ideal: ${displayNumber(low)}–${displayNumber(high)} $unit",
                    style = MaterialTheme.typography.labelMedium, color = InkMuted)
            }
            if (last != null) Text(localTime(last.string("timestamp")), color = InkMuted,
                style = MaterialTheme.typography.labelMedium)
            if (!simple) {
                val battery = sensor.optDouble("battery_pct").takeIf { it.isFinite() }
                val signal = sensor.optDouble("signal_dbm").takeIf { it.isFinite() }
                if (battery != null) Text("Batería: ${displayNumber(battery)} %")
                if (signal != null) Text("Señal: ${displayNumber(signal)} dBm")
                TextButton(onClick = history) { Text("Ver gráfica") }
            }
            if (canEdit && !simple) TextButton(onClick = edit) { Text("Ajustar límites de ${sensor.string("id")}") }
        }
    }
}

@Composable
private fun IdealRange(low: Double, high: Double, value: Double, marker: Color) {
    val margin = (high - low) * .24
    val left = min(low - margin, value)
    val right = max(high + margin, value)
    Canvas(Modifier.fillMaxWidth().height(13.dp)) {
        val pad = 6.dp.toPx()
        val middle = size.height / 2
        fun x(item: Double) = pad + (size.width - pad * 2) * ((item - left) / (right - left)).toFloat()
        drawLine(FieldLine, Offset(pad, middle), Offset(size.width - pad, middle), 3.dp.toPx())
        drawRect(Color(0xFFA3BA92), Offset(x(low), middle - 3.dp.toPx()), Size(x(high) - x(low), 6.dp.toPx()))
        drawCircle(marker, 5.dp.toPx(), Offset(x(value), middle))
    }
}
