package com.tilth.mobile

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp

@Composable
internal fun FieldLoading(label: String, cards: Int = 2) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(label, style = MaterialTheme.typography.titleMedium, color = Forest)
        repeat(cards) { index ->
            Surface(color = FieldPaper, shape = FieldShape, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(9.dp)) {
                    if (index == 0) Box(Modifier.fillMaxWidth().height(82.dp).clip(FieldRounded).background(LeafTint))
                    Box(Modifier.fillMaxWidth(.56f).height(13.dp).clip(RoundedCornerShape(8.dp)).background(FieldLine))
                    Box(Modifier.fillMaxWidth(.76f).height(9.dp).clip(RoundedCornerShape(8.dp)).background(LeafTint))
                }
            }
        }
    }
}
