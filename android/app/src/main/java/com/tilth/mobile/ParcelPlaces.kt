package com.tilth.mobile

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.unit.dp
import java.text.Collator
import java.text.Normalizer
import java.util.Locale

private val whitespace = Regex("\\s+")
private val accents = Regex("\\p{M}")

private fun cleanPlace(value: String) = value.trim().replace(whitespace, " ")

internal fun placeKey(value: String): String =
    Normalizer.normalize(cleanPlace(value).lowercase(Locale.ROOT), Normalizer.Form.NFC)

internal fun parcelSearchKey(value: String): String =
    Normalizer.normalize(placeKey(value), Normalizer.Form.NFD).replace(accents, "")

internal fun placeOptions(values: Iterable<String>): List<String> = values
    .map(::cleanPlace).filter(String::isNotBlank).distinctBy(::placeKey)
    .sortedWith(Collator.getInstance(Locale.forLanguageTag("es-ES"))::compare)

internal class ParcelPlaces(
    locations: List<String> = emptyList(),
    zones: List<String> = emptyList(),
    private val persist: (List<String>, List<String>) -> Unit = { _, _ -> },
) {
    var locations by mutableStateOf(locations)
        private set
    var zones by mutableStateOf(zones)
        private set

    fun rememberSaved(location: String, zone: String) {
        fun recent(value: String, old: List<String>): List<String> {
            val name = cleanPlace(value)
            if (name.isBlank()) return old
            return (listOf(name) + old.filterNot { placeKey(it) == placeKey(name) }).take(100)
        }
        val nextLocations = recent(location, locations)
        val nextZones = recent(zone, zones)
        if (nextLocations == locations && nextZones == zones) return
        locations = nextLocations
        zones = nextZones
        runCatching { persist(locations, zones) }
    }
}

internal data class CustomChoice(val option: String, val field: String, val limit: Int)

@Composable
internal fun ParcelChoice(
    label: String,
    selected: String,
    choices: List<Pair<String, String>>,
    emptyLabel: String,
    onSelect: (String) -> Unit,
    enabled: Boolean = true,
    custom: CustomChoice? = null,
    allowEmpty: Boolean = true,
) {
    var dialog by rememberSaveable { mutableStateOf("") }
    var query by rememberSaveable { mutableStateOf("") }
    var draft by rememberSaveable { mutableStateOf("") }
    val selectedLabel = choices.firstOrNull { it.first == selected }?.second ?: selected.ifBlank { emptyLabel }
    val close = { dialog = "" }
    val search = parcelSearchKey(query)
    val visible = remember(choices, search) { choices.filter { parcelSearchKey(it.second).contains(search) } }
    FieldAction(onClick = { query = ""; dialog = "list" }, enabled = enabled,
        modifier = Modifier.fillMaxWidth().heightIn(min = 60.dp)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(3.dp)) {
            Text(label, style = MaterialTheme.typography.labelLarge)
            Text(selectedLabel, style = MaterialTheme.typography.bodyLarge)
        }
        Spacer(Modifier.width(10.dp))
        Icon(painterResource(R.drawable.nav_chevron), null, Modifier.size(19.dp).rotate(90f))
    }
    if (dialog == "list") AlertDialog(
        onDismissRequest = close,
        title = { Text(label) },
        text = {
            LazyColumn(Modifier.fillMaxWidth().heightIn(max = 350.dp).selectableGroup(),
                verticalArrangement = Arrangement.spacedBy(2.dp)) {
                if (choices.size > 5) item {
                    Input("Buscar en la lista", query) { query = it.take(100) }
                }
                if (custom != null) item {
                    TextButton(onClick = { draft = ""; dialog = "custom" },
                        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp)) {
                        Text(custom.option, Modifier.fillMaxWidth())
                    }
                }
                if (allowEmpty) item { ChoiceRow(emptyLabel, selected.isBlank()) { onSelect(""); close() } }
                if (visible.isEmpty()) item {
                    Text(if (query.isBlank()) "Todavía no hay opciones guardadas." else "No hay coincidencias.",
                        color = InkMuted, modifier = Modifier.padding(vertical = 8.dp).semantics { liveRegion = LiveRegionMode.Polite })
                }
                items(visible, key = { it.first }) { (value, title) ->
                    ChoiceRow(title, value == selected) { onSelect(value); close() }
                }
            }
        },
        confirmButton = { TextButton(onClick = close) { Text("Cerrar") } },
    )
    if (dialog == "custom" && custom != null) {
        val name = cleanPlace(draft)
        val useName = {
            if (name.isNotBlank()) {
                val old = choices.firstOrNull { placeKey(it.first) == placeKey(name) }?.first
                onSelect(old ?: name)
                close()
            }
        }
        AlertDialog(onDismissRequest = { dialog = "list" },
            title = { Text(custom.option) },
            text = {
                OutlinedTextField(draft, { draft = it.take(custom.limit) }, modifier = Modifier.fillMaxWidth(),
                    label = { Text(custom.field) }, singleLine = true,
                    keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Words, imeAction = ImeAction.Done),
                    keyboardActions = KeyboardActions(onDone = { useName() }))
            },
            confirmButton = { TextButton(onClick = useName, enabled = name.isNotBlank()) { Text("Usar este nombre") } },
            dismissButton = { TextButton(onClick = { dialog = "list" }) { Text("Volver a la lista") } },
        )
    }
}

@Composable
private fun ChoiceRow(label: String, selected: Boolean, click: () -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 52.dp)
        .selectable(selected, role = Role.RadioButton, onClick = click)
        .padding(horizontal = 4.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        RadioButton(selected, onClick = null)
        Text(label, modifier = Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
    }
}
