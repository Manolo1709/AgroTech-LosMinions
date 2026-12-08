package com.tilth.mobile

import androidx.compose.runtime.*
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import org.json.JSONArray
import org.json.JSONObject

internal data class ParcelCollection(val key: String, val path: String, val kind: String) {
    val typeLabel: String get() = if (kind == "carpeta") "Carpeta" else "Grupo"
}

internal class ParcelMapIndex(data: JSONObject? = null, val mapParcels: Map<Int, JSONObject> = emptyMap()) {
    private val byKey = data?.objects("groups").orEmpty().mapNotNull { item ->
        val key = item.string("key")
        val path = item.string("path").ifBlank { item.string("name") }
        val kind = item.string("kind")
        if (key.isEmpty() || path.isEmpty() || kind !in setOf("carpeta", "grupo")) null
        else ParcelCollection(key, path, kind)
    }.associateBy(ParcelCollection::key)

    private val byParcel = mapParcels.mapValues { (_, parcel) ->
        val keys = parcel.optJSONArray("groups")
        (0 until (keys?.length() ?: 0)).mapNotNull { keys?.optString(it)?.let(byKey::get) }
    }

    fun collectionsFor(id: Int): List<ParcelCollection> = byParcel[id].orEmpty()

    fun visibleCollections(parcelIds: Set<Int>): List<ParcelCollection> =
        parcelIds.flatMap(::collectionsFor).distinctBy(ParcelCollection::key).sortedBy { parcelSearchKey(it.path) }

    fun label(id: Int): String? {
        val categories = collectionsFor(id)
        return (categories.filter { it.kind == "carpeta" }.maxByOrNull { it.path.count { char -> char == '›' } }
            ?: categories.firstOrNull())?.path
    }
}

@Composable
internal fun rememberParcelMapIndex(
    api: TilthApi?, parcelIds: Set<Int>, offline: Boolean, homeVisible: Boolean, mapVisible: Boolean, revision: Int,
): ParcelMapIndex {
    var index by remember(api) { mutableStateOf(ParcelMapIndex()) }
    LaunchedEffect(api, parcelIds, offline, homeVisible, mapVisible, revision) {
        if (api == null || offline || parcelIds.isEmpty() || (!homeVisible && !mapVisible)) return@LaunchedEffect
        do {
            try {
                val data = api.request("/map") as JSONObject
                val rows = data.objects("parcels").associateBy { it.optInt("id") }.filterKeys { it in parcelIds }
                index = ParcelMapIndex(data, rows)
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (_: Exception) {
                if (mapVisible && index.mapParcels.isEmpty()) {
                    try {
                        val rows = (api.request("/parcels") as JSONArray).objects().associateBy { it.optInt("id") }
                        index = ParcelMapIndex(mapParcels = rows.filterKeys { it in parcelIds })
                    } catch (cancelled: CancellationException) {
                        throw cancelled
                    } catch (_: Exception) {
                        // The dashboard still contains the parcels to display.
                    }
                }
            }
            if (mapVisible) delay(15_000)
        } while (mapVisible)
    }
    return index
}
