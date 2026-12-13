package io.trad.mediaplayer.ui

import android.app.Activity
import android.content.pm.ActivityInfo
import android.view.ViewGroup
import androidx.annotation.OptIn
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.util.UnstableApi
import androidx.media3.ui.AspectRatioFrameLayout
import androidx.media3.ui.PlayerView
import io.trad.mediaplayer.core.*
import kotlinx.coroutines.delay

@Composable
fun VideosTab(
    state: TradUiState,
    searchQuery: String,
    vm: TradPlayerViewModel,
    onRequestScan: () -> Unit,
    onOpenTheater: () -> Unit
) {
    val p = state.palette
    var subview by remember { mutableStateOf("all") }
    var filterFolder by remember { mutableStateOf<String?>(null) }

    val videos = remember(state.videoItems, state.favoriteIds, subview, filterFolder, searchQuery) {
        var list = when {
            subview == "liked" -> state.videoItems.filter { it.id in state.favoriteIds }
            filterFolder != null -> state.videoItems.filter { it.folder == filterFolder }
            else -> state.videoItems
        }
        val q = searchQuery.trim().lowercase()
        if (q.isNotEmpty()) {
            list = list.filter { q in it.title.lowercase() || q in it.folderName.lowercase() }
        }
        list
    }

    Column(Modifier.fillMaxSize()) {
        LazyRow(
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            items(listOf("all" to "All Videos", "folders" to "Folders", "liked" to "Liked")) { (id, label) ->
                val sel = subview == id && filterFolder == null
                FilterChip(
                    selected = sel,
                    onClick = { subview = id; filterFolder = null },
                    label = { Text(label, fontWeight = FontWeight.SemiBold, fontSize = 13.sp) },
                    colors = FilterChipDefaults.filterChipColors(
                        selectedContainerColor = p.accent,
                        selectedLabelColor = if (p.spec.isDark) Color(0xFF0A0D12) else Color.White,
                        containerColor = p.surface,
                        labelColor = p.textPrimary
                    )
                )
            }
        }

        if (filterFolder != null) {
            Row(Modifier.padding(horizontal = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                TextButton(onClick = { filterFolder = null }) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, tint = p.accent)
                    Spacer(Modifier.width(4.dp))
                    Text("All Folders", color = p.accent)
                }
                Text(filterFolder!!.substringAfterLast('/'), color = p.textPrimary, fontWeight = FontWeight.Bold)
            }
        }

        when {
            state.videoItems.isEmpty() -> {
                Box(Modifier.fillMaxSize().padding(28.dp), contentAlignment = Alignment.Center) {
                    Column(horizontalAlignment = Alignment.CenterHorizontally) {
                        Icon(Icons.Rounded.MovieFilter, null, tint = p.accent, modifier = Modifier.size(64.dp))
                        Spacer(Modifier.height(14.dp))
                        Text("Videos Tab Ready", color = p.textPrimary, fontSize = 19.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(8.dp))
                        Text(
                            "Scan your device to watch videos in YouTube-style Fullscreen Theater with live Stellio 14-FX audio.",
                            color = p.textMuted,
                            textAlign = TextAlign.Center,
                            fontSize = 13.sp
                        )
                        Spacer(Modifier.height(18.dp))
                        Button(onClick = onRequestScan, colors = ButtonDefaults.buttonColors(containerColor = p.accent)) {
                            Icon(Icons.Rounded.Refresh, null)
                            Spacer(Modifier.width(8.dp))
                            Text("Scan Device Videos")
                        }
                    }
                }
            }
            subview == "folders" && filterFolder == null -> {
                val folders = remember(state.videoItems) {
                    state.videoItems.groupBy { it.folder }.entries.toList()
                }
                LazyColumn(
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 8.dp, bottom = 115.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(folders) { entry ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(14.dp))
                                .background(p.surface)
                                .clickable { filterFolder = entry.key }
                                .padding(14.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(Icons.Rounded.Folder, null, tint = p.accent, modifier = Modifier.size(32.dp))
                            Spacer(Modifier.width(12.dp))
                            Column {
                                Text(entry.key.substringAfterLast('/'), color = p.textPrimary, fontWeight = FontWeight.Bold)
                                Text("${entry.value.size} videos", color = p.textMuted, fontSize = 12.sp)
                            }
                        }
                    }
                }
            }
            else -> {
                LazyVerticalGrid(
                    columns = GridCells.Fixed(2),
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 6.dp, bottom = 115.dp),
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    verticalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    itemsIndexed(videos, key = { _, v -> v.id }) { idx, v ->
                        val thumb = rememberDiskImage(v.coverPath)
                        Column(
                            modifier = Modifier
                                .clip(RoundedCornerShape(14.dp))
                                .background(p.surface)
                                .clickable {
                                    vm.playQueue(videos, idx)
                                    onOpenTheater()
                                }
                        ) {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .aspectRatio(16f / 10f)
                                    .background(Color.Black),
                                contentAlignment = Alignment.Center
                            ) {
                                if (thumb != null) {
                                    Image(thumb, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                                } else {
                                    Icon(Icons.Rounded.PlayCircleOutline, null, tint = p.accent, modifier = Modifier.size(40.dp))
                                }
                                if (v.height >= 720) {
                                    Text(
                                        text = if (v.height >= 2160) "4K" else "${v.height}p",
                                        color = Color.Black,
                                        fontSize = 10.sp,
                                        fontWeight = FontWeight.ExtraBold,
                                        modifier = Modifier
                                            .align(Alignment.TopStart)
                                            .padding(6.dp)
                                            .clip(RoundedCornerShape(5.dp))
                                            .background(p.accent)
                                            .padding(horizontal = 5.dp, vertical = 1.dp)
                                    )
                                }
                                Text(
                                    text = TradConstants.formatDurationMs(v.durationMs),
                                    color = Color.White,
                                    fontSize = 11.sp,
                                    fontWeight = FontWeight.Bold,
                                    modifier = Modifier
                                        .align(Alignment.BottomEnd)
                                        .padding(6.dp)
                                        .clip(RoundedCornerShape(5.dp))
                                        .background(Color.Black.copy(alpha = 0.78f))
                                        .padding(horizontal = 5.dp, vertical = 1.dp)
                                )
                            }
                            Text(
                                text = v.title,
                                color = p.textPrimary,
                                fontWeight = FontWeight.SemiBold,
                                fontSize = 12.5.sp,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis,
                                modifier = Modifier.padding(8.dp)
                            )
                        }
                    }
                }
            }
        }
    }
}

@OptIn(UnstableApi::class)
@Composable
fun VideoTheaterScreen(
    state: TradUiState,
    vm: TradPlayerViewModel,
    onBack: () -> Unit,
    onOpenEq: () -> Unit
) {
    val p = state.palette
    val context = LocalContext.current
    val activity = context as? Activity

    var showOsd by remember { mutableStateOf(true) }
    var fillScreen by remember { mutableStateOf(false) }
    var landscape by remember { mutableStateOf(false) }

    LaunchedEffect(showOsd, state.isPlaying) {
        if (showOsd && state.isPlaying) {
            delay(3200L)
            showOsd = false
        }
    }

    DisposableEffect(Unit) {
        onDispose {
            activity?.requestedOrientation = ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
        }
    }

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(Color.Black)
    ) {
        // Hardware-Accelerated Media3 PlayerView
        AndroidView(
            factory = { ctx ->
                PlayerView(ctx).apply {
                    useController = false
                    player = vm.exoPlayer
                    layoutParams = ViewGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.MATCH_PARENT
                    )
                }
            },
            update = { view ->
                view.resizeMode = if (fillScreen) {
                    AspectRatioFrameLayout.RESIZE_MODE_ZOOM
                } else {
                    AspectRatioFrameLayout.RESIZE_MODE_FIT
                }
            },
            modifier = Modifier.fillMaxSize()
        )

        // Tap / Double-Tap Gesture Layer (-10s / Play-Pause / +10s)
        Box(
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(Unit) {
                    detectTapGestures(
                        onTap = { showOsd = !showOsd },
                        onDoubleTap = { pos ->
                            val w = size.width
                            when {
                                pos.x < w * 0.42f -> { vm.seekRelativeMs(-10_000L); vm.showStatus("-10s") }
                                pos.x > w * 0.58f -> { vm.seekRelativeMs(10_000L); vm.showStatus("+10s") }
                                else -> vm.togglePlayPause()
                            }
                        }
                    )
                }
        )

        // YouTube-Style Translucent Floating Top & Bottom OSD Controls
        AnimatedVisibility(
            visible = showOsd,
            enter = fadeIn(),
            exit = fadeOut(),
            modifier = Modifier.fillMaxSize()
        ) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(
                        Brush.verticalGradient(
                            0.0f to Color.Black.copy(alpha = 0.82f),
                            0.25f to Color.Transparent,
                            0.65f to Color.Transparent,
                            1.0f to Color.Black.copy(alpha = 0.88f)
                        )
                    )
                    .systemBarsPadding()
            ) {
                // Top Bar
                Row(
                    modifier = Modifier.fillMaxWidth().align(Alignment.TopCenter).padding(horizontal = 8.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    IconButton(onClick = onBack) {
                        Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, tint = Color.White)
                    }
                    Text(
                        text = state.currentItem?.title ?: "Video Theater",
                        color = Color.White,
                        fontWeight = FontWeight.Bold,
                        fontSize = 15.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.weight(1f)
                    )
                    IconButton(onClick = { fillScreen = !fillScreen }) {
                        Icon(if (fillScreen) Icons.Rounded.FitScreen else Icons.Rounded.AspectRatio, null, tint = Color.White)
                    }
                    IconButton(onClick = { onBack(); onOpenEq() }) {
                        Icon(Icons.Rounded.Equalizer, null, tint = p.accent)
                    }
                    IconButton(onClick = {
                        landscape = !landscape
                        activity?.requestedOrientation = if (landscape) {
                            ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
                        } else {
                            ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED
                        }
                    }) {
                        Icon(Icons.Rounded.ScreenRotation, null, tint = Color.White)
                    }
                }

                // Center Play / -10s / +10s
                Row(
                    modifier = Modifier.align(Alignment.Center),
                    horizontalArrangement = Arrangement.spacedBy(24.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    IconButton(onClick = { vm.seekRelativeMs(-10_000L) }) {
                        Icon(Icons.Rounded.Replay10, null, tint = Color.White, modifier = Modifier.size(34.dp))
                    }
                    IconButton(
                        onClick = { vm.togglePlayPause() },
                        modifier = Modifier.size(62.dp).clip(CircleShape).background(p.accent)
                    ) {
                        Icon(
                            if (state.isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                            null,
                            tint = Color.Black,
                            modifier = Modifier.size(36.dp)
                        )
                    }
                    IconButton(onClick = { vm.seekRelativeMs(10_000L) }) {
                        Icon(Icons.Rounded.Forward10, null, tint = Color.White, modifier = Modifier.size(34.dp))
                    }
                }

                // Bottom Timeline & Skip Controls
                Column(
                    modifier = Modifier.fillMaxWidth().align(Alignment.BottomCenter).padding(horizontal = 16.dp, vertical = 10.dp)
                ) {
                    WaveformSeekBar(
                        peaks = state.waveformPeaks,
                        fraction = state.progressFraction,
                        palette = p,
                        height = 30.dp,
                        onSeek = vm::seekFraction
                    )
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            "${TradConstants.formatDurationMs(state.positionMs)} / ${TradConstants.formatDurationMs(state.durationMs)}",
                            color = Color.White.copy(alpha = 0.85f),
                            fontSize = 12.sp
                        )
                        Spacer(Modifier.weight(1f))
                        IconButton(onClick = vm::playPrevious) {
                            Icon(Icons.Rounded.SkipPrevious, null, tint = Color.White)
                        }
                        IconButton(onClick = vm::playNext) {
                            Icon(Icons.Rounded.SkipNext, null, tint = Color.White)
                        }
                    }
                }
            }
        }
    }
}
