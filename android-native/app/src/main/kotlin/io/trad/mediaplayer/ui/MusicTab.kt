package io.trad.mediaplayer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.trad.mediaplayer.core.*

@Composable
fun MusicTab(
    state: TradUiState,
    searchQuery: String,
    vm: TradPlayerViewModel,
    onRequestScan: () -> Unit,
    onOpenNowPlaying: () -> Unit
) {
    val p = state.palette
    var subview by remember { mutableStateOf("tracks") }
    var filterField by remember { mutableStateOf<String?>(null) }
    var filterValue by remember { mutableStateOf<String?>(null) }
    var openPlaylist by remember { mutableStateOf<TradPlaylist?>(null) }
    var showCreatePl by remember { mutableStateOf(false) }
    var addTrackTarget by remember { mutableStateOf<TradMediaItem?>(null) }

    val filteredTracks = remember(state.audioItems, state.favoriteIds, subview, filterField, filterValue, openPlaylist, searchQuery) {
        var list = when {
            openPlaylist != null -> vm.itemsForPlaylist(openPlaylist!!)
            subview == "liked" -> state.audioItems.filter { it.id in state.favoriteIds }
            filterField != null && filterValue != null -> state.audioItems.filter {
                when (filterField) {
                    "album" -> it.album == filterValue
                    "artist" -> it.artist == filterValue
                    "folder" -> it.folder == filterValue
                    else -> true
                }
            }
            else -> state.audioItems
        }
        val q = searchQuery.trim().lowercase()
        if (q.isNotEmpty()) {
            list = list.filter {
                q in it.title.lowercase() || q in it.artist.lowercase() || q in it.album.lowercase()
            }
        }
        list
    }

    Column(modifier = Modifier.fillMaxSize()) {
        // Horizontal Filter Pills + Shuffle Button
        LazyRow(
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            val pills = listOf(
                "tracks" to "All",
                "albums" to "Albums",
                "artists" to "Artists",
                "folders" to "Folders",
                "liked" to "Liked",
                "playlists" to "Playlists"
            )
            items(pills) { (id, label) ->
                val sel = subview == id && filterField == null && openPlaylist == null
                FilterChip(
                    selected = sel,
                    onClick = {
                        subview = id; filterField = null; filterValue = null; openPlaylist = null
                    },
                    label = { Text(label, fontWeight = FontWeight.SemiBold, fontSize = 13.sp) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = p.accent,
                        selectedLabelColor = if (p.spec.isDark) Color(0xFF0A0D12) else Color.White,
                        containerColor = p.surface,
                        labelColor = p.textPrimary
                    )
                )
            }
            item {
                Button(
                    onClick = {
                        if (state.audioItems.isNotEmpty()) {
                            vm.playQueue(state.audioItems.shuffled(), 0)
                            onOpenNowPlaying()
                        }
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = p.accent,
                        contentColor = if (p.spec.isDark) Color(0xFF0A0D12) else Color.White
                    ),
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                ) {
                    Icon(Icons.Rounded.Shuffle, null, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("Shuffle", fontWeight = FontWeight.Bold, fontSize = 13.sp)
                }
            }
        }

        if (filterField != null || openPlaylist != null) {
            Row(
                modifier = Modifier.fillMaxWidth().padding(horizontal = 10.dp, vertical = 2.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                TextButton(onClick = { filterField = null; filterValue = null; openPlaylist = null }) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, tint = p.accent)
                    Spacer(Modifier.width(4.dp))
                    Text("Back", color = p.accent)
                }
                Text(
                    text = openPlaylist?.let { "Playlist: ${it.name}" }
                        ?: if (filterField == "folder") filterValue!!.substringAfterLast('/') else (filterValue ?: ""),
                    color = p.textPrimary,
                    fontWeight = FontWeight.Bold,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }

        when {
            state.isScanning && state.audioItems.isEmpty() -> {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        CircularProgressIndicator(color = p.accent)
                        Spacer(Modifier.height(12.dp))
                        Text("Scanning your device music…", color = p.textMuted)
                    }
                }
            }
            state.audioItems.isEmpty() && subview != "playlists" -> {
                Box(Modifier.fillMaxSize().padding(28.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(Icons.Rounded.LibraryMusic, null, tint = p.accent, modifier = Modifier.size(62.dp))
                        Spacer(Modifier.height(14.dp))
                        Text("Your Music Library is Ready", color = p.textPrimary, fontSize = 19.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Text(
                            "Tap Scan Device Music to auto-index all songs and covers on your phone.",
                            color = p.textMuted,
                            textAlign = TextAlign.Center,
                            fontSize = 13.sp
                        )
                        Spacer(Modifier.height(18.dp))
                        Button(
                            onClick = onRequestScan,
                            colors = ButtonDefaults.buttonColors(containerColor = p.accent)
                        ) {
                            Icon(Icons.Rounded.Refresh, null)
                            Spacer(Modifier.width(8.dp))
                            Text("Scan Device Music")
                        }
                    }
                }
            }
            openPlaylist == null && filterField == null && subview == "playlists" -> {
                LazyColumn(
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 8.dp, bottom = 115.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    item {
                        Button(
                            onClick = { showCreatePl = true },
                            modifier = Modifier.fillMaxWidth(),
                            colors = ButtonDefaults.buttonColors(containerColor = p.accent)
                        ) {
                            Icon(Icons.Rounded.PlaylistAdd, null)
                            Spacer(Modifier.width(8.dp))
                            Text("Create New Playlist", fontWeight = FontWeight.Bold)
                        }
                    }
                    items(state.playlists) { pl ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(p.surface)
                                .clickable { openPlaylist = pl }
                                .padding(12.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(Icons.Rounded.QueueMusic, null, tint = p.accent, modifier = Modifier.size(32.dp))
                            Spacer(Modifier.width(12.dp))
                            Column(Modifier.weight(1f)) {
                                Text(pl.name, color = p.textPrimary, fontWeight = FontWeight.Bold)
                                Text("${pl.itemIds.size} songs", color = p.textMuted, fontSize = 12.sp)
                            }
                            IconButton(onClick = { vm.deletePlaylist(pl.id) }) {
                                Icon(Icons.Rounded.DeleteOutline, null, tint = p.textMuted)
                            }
                        }
                    }
                }
            }
            openPlaylist == null && filterField == null && subview in listOf("albums", "artists", "folders") -> {
                val field = when (subview) {
                    "albums" -> "album"
                    "artists" -> "artist"
                    else -> "folder"
                }
                val groups = remember(state.audioItems, field, searchQuery) {
                    val q = searchQuery.trim().lowercase()
                    state.audioItems
                        .groupBy {
                            when (field) {
                                "album" -> it.album
                                "artist" -> it.artist
                                else -> it.folder
                            }
                        }
                        .entries
                        .filter { q.isEmpty() || q in it.key.lowercase() }
                        .sortedBy { it.key.lowercase() }
                }
                LazyVerticalGrid(
                    columns = GridCells.Fixed(2),
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 8.dp, bottom = 115.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    items(groups) { entry ->
                        val title = if (field == "folder") entry.key.substringAfterLast('/') else entry.key
                        Column(
                            modifier = Modifier
                                .clip(RoundedCornerShape(16.dp))
                                .background(p.surface)
                                .clickable { filterField = field; filterValue = entry.key }
                                .padding(10.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            TradCoverArt(entry.value.first().coverPath, p, size = 128.dp, allowVinyl = false)
                            Spacer(Modifier.height(8.dp))
                            Text(
                                title,
                                color = p.textPrimary,
                                fontWeight = FontWeight.Bold,
                                fontSize = 13.5.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.fillMaxWidth()
                            )
                            Text(
                                "${entry.value.size} tracks",
                                color = p.textMuted,
                                fontSize = 11.5.sp,
                                modifier = Modifier.fillMaxWidth()
                            )
                        }
                    }
                }
            }
            else -> {
                // Quick-Pick album cards + Track list
                val quickAlbums = remember(state.audioItems, subview, filterField, openPlaylist, searchQuery) {
                    if (subview == "tracks" && filterField == null && openPlaylist == null && searchQuery.isEmpty()) {
                        state.audioItems.groupBy { it.album }.entries.take(6).toList()
                    } else emptyList()
                }
                LazyColumn(
                    contentPadding = PaddingValues(start = 12.dp, end = 12.dp, top = 4.dp, bottom = 115.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    if (quickAlbums.size >= 2) {
                        item {
                            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                for (row in quickAlbums.chunked(2)) {
                                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        for (g in row) {
                                            Row(
                                                modifier = Modifier
                                                    .weight(1f)
                                                    .height(56.dp)
                                                    .clip(RoundedCornerShape(12.dp))
                                                    .background(p.surface)
                                                    .clickable { filterField = "album"; filterValue = g.key },
                                                verticalAlignment = Alignment.CenterVertically
                                            ) {
                                                TradCoverArt(g.value.first().coverPath, p, size = 56.dp, allowVinyl = false)
                                                Spacer(Modifier.width(8.dp))
                                                Column(Modifier.weight(1f).padding(end = 6.dp)) {
                                                    Text(g.key, color = p.textPrimary, fontWeight = FontWeight.Bold, fontSize = 12.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                                    Text("${g.value.size} tracks", color = p.textMuted, fontSize = 11.sp)
                                                }
                                            }
                                        }
                                        if (row.size == 1) Spacer(Modifier.weight(1f))
                                    }
                                }
                                Spacer(Modifier.height(4.dp))
                            }
                        }
                    }

                    itemsIndexed(filteredTracks, key = { _, it -> it.id }) { idx, item ->
                        val isCur = state.currentItem?.id == item.id
                        val isFav = item.id in state.favoriteIds
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .background(if (isCur) p.accent.copy(alpha = 0.16f) else p.surface.copy(alpha = 0.72f))
                                .then(if (isCur) Modifier.border(1.dp, p.accent.copy(alpha = 0.45f), RoundedCornerShape(12.dp)) else Modifier)
                                .clickable {
                                    vm.playQueue(filteredTracks, idx)
                                    onOpenNowPlaying()
                                }
                                .padding(horizontal = 10.dp, vertical = 7.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            TradCoverArt(item.coverPath, p, size = 46.dp, allowVinyl = false)
                            Spacer(Modifier.width(10.dp))
                            Column(Modifier.weight(1f)) {
                                Text(
                                    item.title,
                                    color = if (isCur) p.accent else p.textPrimary,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = 14.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                                Text(
                                    "${item.artist} • ${TradConstants.formatDurationMs(item.durationMs)}",
                                    color = p.textMuted,
                                    fontSize = 12.sp,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            IconButton(onClick = { vm.toggleFavorite(item.id) }) {
                                Icon(
                                    if (isFav) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder,
                                    null,
                                    tint = if (isFav) p.accent else p.textMuted,
                                    modifier = Modifier.size(20.dp)
                                )
                            }
                            IconButton(onClick = { addTrackTarget = item }) {
                                Icon(Icons.Rounded.PlaylistAdd, null, tint = p.textMuted, modifier = Modifier.size(20.dp))
                            }
                        }
                    }
                }
            }
        }
    }

    if (showCreatePl) {
        var name by remember { mutableStateOf("") }
        AlertDialog(
            onDismissRequest = { showCreatePl = false },
            title = { Text("New Playlist") },
            text = {
                OutlinedTextField(
                    value = name,
                    onValueChange = { name = it },
                    placeholder = { Text("Playlist name…") },
                    singleLine = true
                )
            },
            confirmButton = {
                Button(onClick = { vm.createPlaylist(name); showCreatePl = false }) { Text("Create") }
            },
            dismissButton = {
                TextButton(onClick = { showCreatePl = false }) { Text("Cancel") }
            }
        )
    }

    addTrackTarget?.let { target ->
        AlertDialog(
            onDismissRequest = { addTrackTarget = null },
            title = { Text("Add to Playlist") },
            text = {
                if (state.playlists.isEmpty()) {
                    Text("Create a playlist in the Playlists tab first.")
                } else {
                    Column {
                        for (pl in state.playlists) {
                            TextButton(
                                onClick = {
                                    vm.addItemToPlaylist(pl.id, target.id)
                                    vm.showStatus("Added to ${pl.name}")
                                    addTrackTarget = null
                                },
                                modifier = Modifier.fillMaxWidth()
                            ) {
                                Text(pl.name, modifier = Modifier.fillMaxWidth())
                            }
                        }
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = { addTrackTarget = null }) { Text("Close") }
            }
        )
    }
}
