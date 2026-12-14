package io.trad.mediaplayer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.trad.mediaplayer.core.*

@Composable
fun NowPlayingScreen(
    state: TradUiState,
    vm: TradPlayerViewModel,
    onDismiss: () -> Unit,
    onOpenEq: () -> Unit,
    onOpenSleepTimer: () -> Unit
) {
    val p = state.palette
    val item = state.currentItem
    val isFav = item != null && item.id in state.favoriteIds
    var mode by remember { mutableStateOf("cover") } // cover | lyrics | queue
    val lyricsListState = rememberLazyListState()
    val activeIdx = state.activeLyricIndex

    LaunchedEffect(activeIdx, mode) {
        if (mode == "lyrics" && activeIdx >= 0) {
            lyricsListState.animateScrollToItem((activeIdx - 2).coerceAtLeast(0))
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(p.bg)
            .then(
                if (p.spec.ambientGradient) {
                    Modifier.background(
                        Brush.verticalGradient(
                            listOf(
                                p.accent.copy(alpha = if (p.spec.isDark) 0.25f else 0.14f),
                                p.bg,
                                p.bg
                            )
                        )
                    )
                } else Modifier
            )
            .systemBarsPadding()
    ) {
        Column(
            modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            // Top Bar: Dismiss + Hi-Res Badge + A-B Loop + Sleep Timer
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onDismiss) {
                    Icon(Icons.Rounded.KeyboardArrowDown, null, tint = p.textPrimary, modifier = Modifier.size(30.dp))
                }
                if (state.showHiresBadge && item != null) {
                    Text(
                        text = item.formatBadge,
                        color = p.accent,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.ExtraBold,
                        modifier = Modifier
                            .clip(RoundedCornerShape(99.dp))
                            .background(p.accent.copy(alpha = 0.18f))
                            .border(1.dp, p.accent.copy(alpha = 0.42f), RoundedCornerShape(99.dp))
                            .padding(horizontal = 10.dp, vertical = 4.dp)
                    )
                }
                Spacer(Modifier.weight(1f))
                TextButton(onClick = vm::cycleAbLoop) {
                    Text(
                        text = when {
                            state.abLoopA == null -> "A-B"
                            state.abLoopB == null -> "A…"
                            else -> "A↔B"
                        },
                        color = if (state.abLoopA != null) p.accent else p.textPrimary,
                        fontWeight = FontWeight.ExtraBold
                    )
                }
                IconButton(onClick = onOpenSleepTimer) {
                    Icon(
                        Icons.Rounded.Bedtime,
                        null,
                        tint = if (state.sleepRemainingSec != null || state.sleepEndOfTrack) p.accent else p.textMuted
                    )
                }
            }

            // Mode Switcher (Player / Lyrics / Queue)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                for ((id, label) in listOf("cover" to "Player", "lyrics" to "Lyrics", "queue" to "Queue")) {
                    FilterChip(
                        selected = mode == id,
                        onClick = { mode = id },
                        label = { Text(label, fontWeight = FontWeight.Bold, fontSize = 12.5.sp) },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = p.accent,
                            selectedLabelColor = if (p.spec.isDark) Color(0xFF0A0D12) else Color.White,
                            containerColor = p.surface,
                            labelColor = p.textPrimary
                        )
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            // Center Stage
            Box(modifier = Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                when (mode) {
                    "cover" -> {
                        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
                            TradCoverArt(
                                coverPath = item?.coverPath,
                                palette = p,
                                size = 252.dp,
                                isPlaying = state.isPlaying,
                                progress = state.progressFraction,
                                allowVinyl = true
                            )
                            if (state.showVisualizer) {
                                Spacer(Modifier.height(16.dp))
                                SpectrumVisualizer(bandsDb = state.spectrumDb, palette = p, height = 44.dp)
                            }
                        }
                    }
                    "lyrics" -> {
                        Column(
                            modifier = Modifier
                                .fillMaxSize()
                                .clip(RoundedCornerShape(18.dp))
                                .background(p.surface.copy(alpha = 0.8f))
                                .border(1.dp, p.textMuted.copy(alpha = 0.16f), RoundedCornerShape(18.dp))
                                .padding(12.dp)
                        ) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    state.lyrics?.source ?: "Auto-Synced Lyrics",
                                    color = p.textMuted,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold,
                                    modifier = Modifier.weight(1f)
                                )
                                TextButton(
                                    enabled = !state.lyricsLoading,
                                    onClick = { vm.loadLyricsForCurrent(allowOnline = true, forceOnline = true) }
                                ) {
                                    Icon(Icons.Rounded.Search, null, tint = p.accent, modifier = Modifier.size(16.dp))
                                    Spacer(Modifier.width(4.dp))
                                    Text("Find", color = p.accent, fontWeight = FontWeight.Bold)
                                }
                            }
                            if (state.lyrics?.isSynced == true) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    modifier = Modifier.padding(bottom = 8.dp)
                                ) {
                                    Text("Sync:", color = p.textMuted, fontSize = 12.sp)
                                    OutlinedButton(
                                        onClick = { vm.adjustLyricsOffset(-0.5) },
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 0.dp),
                                        modifier = Modifier.height(30.dp)
                                    ) { Text("-0.5s", fontSize = 11.5.sp) }
                                    Text(
                                        "${if (state.lyricsOffsetSec >= 0) "+" else ""}${"%.1f".format(state.lyricsOffsetSec)}s",
                                        color = p.accent,
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 12.5.sp,
                                        textAlign = TextAlign.Center,
                                        modifier = Modifier.weight(1f)
                                    )
                                    OutlinedButton(
                                        onClick = { vm.adjustLyricsOffset(0.5) },
                                        contentPadding = PaddingValues(horizontal = 10.dp, vertical = 0.dp),
                                        modifier = Modifier.height(30.dp)
                                    ) { Text("+0.5s", fontSize = 11.5.sp) }
                                    IconButton(onClick = vm::resetLyricsOffset, modifier = Modifier.size(30.dp)) {
                                        Icon(Icons.Rounded.Refresh, null, tint = p.textMuted, modifier = Modifier.size(17.dp))
                                    }
                                }
                            }
                            Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                                when {
                                    state.lyricsLoading -> CircularProgressIndicator(color = p.accent)
                                    state.lyrics == null || state.lyrics.lines.isEmpty() -> {
                                        Text(
                                            "No lyrics loaded yet.\nTap Find above to auto-fetch synced lyrics from LRCLIB.",
                                            color = p.textMuted,
                                            textAlign = TextAlign.Center,
                                            fontSize = 13.5.sp
                                        )
                                    }
                                    else -> {
                                        LazyColumn(state = lyricsListState, modifier = Modifier.fillMaxSize()) {
                                            itemsIndexed(state.lyrics.lines) { idx, line ->
                                                val active = idx == activeIdx
                                                Text(
                                                    text = line.text,
                                                    color = if (active) p.accent else p.textPrimary.copy(alpha = 0.62f),
                                                    fontSize = if (active) 18.sp else 14.5.sp,
                                                    fontWeight = if (active) FontWeight.ExtraBold else FontWeight.Medium,
                                                    textAlign = TextAlign.Center,
                                                    modifier = Modifier
                                                        .fillMaxWidth()
                                                        .clickable(enabled = line.timeSec != null) {
                                                            val t = ((line.timeSec ?: 0.0) - state.lyricsOffsetSec).coerceAtLeast(0.0)
                                                            vm.seekToMs((t * 1000.0).toLong())
                                                        }
                                                        .padding(vertical = 7.dp, horizontal = 8.dp)
                                                )
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                    else -> {
                        LazyColumn(
                            modifier = Modifier
                                .fillMaxSize()
                                .clip(RoundedCornerShape(18.dp))
                                .background(p.surface.copy(alpha = 0.8f))
                                .padding(8.dp)
                        ) {
                            itemsIndexed(state.queue) { i, qItem ->
                                val cur = i == state.queueIndex
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable { vm.playQueue(state.queue, i) }
                                        .padding(horizontal = 8.dp, vertical = 8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Text(
                                        if (cur) "▶" else "${i + 1}",
                                        color = if (cur) p.accent else p.textMuted,
                                        fontWeight = FontWeight.Bold,
                                        modifier = Modifier.width(28.dp)
                                    )
                                    Column(Modifier.weight(1f)) {
                                        Text(
                                            qItem.title,
                                            color = if (cur) p.accent else p.textPrimary,
                                            fontWeight = FontWeight.Bold,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis
                                        )
                                        Text(qItem.artist, color = p.textMuted, fontSize = 12.sp, maxLines = 1)
                                    }
                                    Text(TradConstants.formatDurationMs(qItem.durationMs), color = p.textMuted, fontSize = 12.sp)
                                }
                            }
                        }
                    }
                }
            }

            Spacer(Modifier.height(12.dp))

            // Title + Artist + Favorite
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(
                        item?.title ?: "Ready to Play",
                        color = p.textPrimary,
                        fontSize = 20.sp,
                        fontWeight = FontWeight.ExtraBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        if (item != null) "${item.artist} • ${item.album}" else "Select any song from your library",
                        color = p.textMuted,
                        fontSize = 13.5.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                IconButton(onClick = { item?.let { vm.toggleFavorite(it.id) } }) {
                    Icon(
                        if (isFav) Icons.Rounded.Favorite else Icons.Rounded.FavoriteBorder,
                        null,
                        tint = if (isFav) p.accent else p.textMuted,
                        modifier = Modifier.size(26.dp)
                    )
                }
            }

            Spacer(Modifier.height(10.dp))

            // Waveform Seekbar + Timestamps
            WaveformSeekBar(
                peaks = state.waveformPeaks,
                fraction = state.progressFraction,
                palette = p,
                loopA = state.abLoopA,
                loopB = state.abLoopB,
                height = 42.dp,
                onSeek = vm::seekFraction
            )
            // Timestamps (monospace LCD readout on Retro Deck!)
            val mono = p.spec.playerLayout == "retro_deck"
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(
                    TradConstants.formatDurationMs(state.positionMs),
                    color = if (mono) p.accent else p.textMuted,
                    fontSize = 12.sp,
                    fontWeight = if (mono) FontWeight.Bold else FontWeight.Normal,
                    fontFamily = if (mono) androidx.compose.ui.text.font.FontFamily.Monospace else androidx.compose.ui.text.font.FontFamily.Default
                )
                Text(
                    TradConstants.formatDurationMs(if (state.durationMs > 0L) state.durationMs else (item?.durationMs ?: 0L)),
                    color = if (mono) p.accent else p.textMuted,
                    fontSize = 12.sp,
                    fontWeight = if (mono) FontWeight.Bold else FontWeight.Normal,
                    fontFamily = if (mono) androidx.compose.ui.text.font.FontFamily.Monospace else androidx.compose.ui.text.font.FontFamily.Default
                )
            }

            Spacer(Modifier.height(10.dp))

            // Distinct Per-Theme Transport Console Design!
            val layout = p.spec.playerLayout
            val transportContainerMod = when (layout) {
                "capsule" -> Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(99.dp))
                    .background(Color(0xFF101218))
                    .padding(horizontal = 8.dp, vertical = 6.dp)
                "glass_float" -> Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(24.dp))
                    .background(p.surface.copy(alpha = 0.56f))
                    .border(1.dp, Color.White.copy(alpha = 0.25f), RoundedCornerShape(24.dp))
                    .padding(horizontal = 6.dp, vertical = 6.dp)
                "retro_deck" -> Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(Color(0xFFBFC6D1))
                    .border(1.5.dp, Color(0xFF7B8494), RoundedCornerShape(8.dp))
                    .padding(horizontal = 6.dp, vertical = 6.dp)
                "oled_redline" -> Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(6.dp))
                    .background(Color(0xFF07070B))
                    .border(1.2.dp, p.accent.copy(alpha = 0.5f), RoundedCornerShape(6.dp))
                    .padding(horizontal = 6.dp, vertical = 6.dp)
                "material_pill" -> Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(28.dp))
                    .background(p.surface)
                    .padding(horizontal = 6.dp, vertical = 6.dp)
                else -> Modifier.fillMaxWidth()
            }
            val transportIconTint = if (layout == "capsule") Color.White else p.textPrimary
            val transportMutedTint = if (layout == "capsule") Color.White.copy(alpha = 0.65f) else p.textMuted
            val playShape = when (layout) {
                "oled_redline" -> RoundedCornerShape(6.dp)
                "retro_deck" -> RoundedCornerShape(8.dp)
                "material_pill" -> RoundedCornerShape(if (state.isPlaying) 18.dp else 99.dp)
                else -> CircleShape
            }
            val keyMod = if (layout == "retro_deck") {
                Modifier
                    .clip(RoundedCornerShape(6.dp))
                    .background(Color(0xFFE7EBF0))
                    .border(1.dp, Color(0xFF7F8896), RoundedCornerShape(6.dp))
            } else if (layout == "material_pill") {
                Modifier
                    .clip(RoundedCornerShape(16.dp))
                    .background(p.bg.copy(alpha = 0.55f))
            } else Modifier

            Row(
                modifier = transportContainerMod,
                horizontalArrangement = Arrangement.SpaceEvenly,
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = vm::toggleShuffle, modifier = keyMod) {
                    Icon(Icons.Rounded.Shuffle, null, tint = if (state.shuffleEnabled) p.accent else transportMutedTint)
                }
                IconButton(onClick = vm::playPrevious, modifier = keyMod) {
                    Icon(Icons.Rounded.SkipPrevious, null, tint = transportIconTint, modifier = Modifier.size(32.dp))
                }
                IconButton(
                    onClick = vm::togglePlayPause,
                    modifier = Modifier
                        .size(if (layout == "capsule") 56.dp else 64.dp)
                        .clip(playShape)
                        .then(
                            if (layout == "capsule") Modifier.background(Color.White)
                            else Modifier.background(Brush.linearGradient(listOf(p.accent, p.secondary)))
                        )
                ) {
                    Icon(
                        if (state.isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                        null,
                        tint = if (layout == "capsule") Color(0xFF101218) else if (p.spec.isDark) Color(0xFF0A0D12) else Color.White,
                        modifier = Modifier.size(34.dp)
                    )
                }
                IconButton(onClick = vm::playNext, modifier = keyMod) {
                    Icon(Icons.Rounded.SkipNext, null, tint = transportIconTint, modifier = Modifier.size(32.dp))
                }
                IconButton(onClick = vm::cycleRepeatMode, modifier = keyMod) {
                    Icon(
                        if (state.repeatMode == RepeatMode.ONE) Icons.Rounded.RepeatOne else Icons.Rounded.Repeat,
                        null,
                        tint = if (state.repeatMode != RepeatMode.OFF) p.accent else transportMutedTint
                    )
                }
            }

            Spacer(Modifier.height(6.dp))

            // Bottom EQ Studio shortcut + Sleep badge
            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { onDismiss(); onOpenEq() }) {
                    Icon(Icons.Rounded.Equalizer, null, tint = p.accent, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(6.dp))
                    Text("EQ & 14 FX", color = p.accent, fontWeight = FontWeight.Bold)
                }
                Spacer(Modifier.weight(1f))
                if (state.sleepRemainingSec != null || state.sleepEndOfTrack) {
                    Text(
                        text = if (state.sleepEndOfTrack) "Sleep: End of track"
                        else "Sleep: ${TradConstants.formatDurationMs((state.sleepRemainingSec ?: 0) * 1000L)}",
                        color = p.accent,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold
                    )
                }
            }
        }
    }
}
