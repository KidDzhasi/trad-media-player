package io.trad.mediaplayer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.CloudDownload
import androidx.compose.material.icons.rounded.ContentPaste
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.SwapHoriz
import androidx.compose.material.icons.rounded.Videocam
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CheckboxDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.trad.mediaplayer.core.ImportDownloadResult
import io.trad.mediaplayer.core.ImportPlan
import io.trad.mediaplayer.core.ImportTrackSpec
import io.trad.mediaplayer.core.TradMediaImporter
import io.trad.mediaplayer.core.TradPlayerViewModel
import io.trad.mediaplayer.core.TradUiState
import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicBoolean

@Composable
fun ImportMediaScreen(
    state: TradUiState,
    vm: TradPlayerViewModel,
    initialUrl: String = "",
    onClose: () -> Unit,
    onOpenVideoTheater: () -> Unit
) {
    val p = state.palette
    val context = LocalContext.current
    val clipboard = LocalClipboardManager.current
    val scope = rememberCoroutineScope()

    var inputText by remember { mutableStateOf(initialUrl) }
    var playlistName by remember { mutableStateOf("") }
    var downloadMode by remember { mutableStateOf("audio") } // "audio" | "video"
    var videoQuality by remember { mutableStateOf("720") }   // "1080" | "720" | "480"

    var isPreviewing by remember { mutableStateOf(false) }
    var isDownloading by remember { mutableStateOf(false) }
    var progress by remember { mutableFloatStateOf(0f) }
    var statusMsg by remember { mutableStateOf("Paste a YouTube, Spotify, Deezer, Apple Music link or search a song name.") }
    var errorMsg by remember { mutableStateOf<String?>(null) }

    var activePlan by remember { mutableStateOf<ImportPlan?>(null) }
    var tracks by remember { mutableStateOf<List<ImportTrackSpec>>(emptyList()) }
    var lastResult by remember { mutableStateOf<ImportDownloadResult?>(null) }
    val cancelFlag = remember { AtomicBoolean(false) }

    val serviceName = remember(inputText) { TradMediaImporter.detectService(inputText) }
    val selectedCount = tracks.count { it.selected && (it.activeCandidate != null || it.directUrl.isNotBlank()) }

    fun startPreview(query: String) {
        if (query.isBlank() || isPreviewing || isDownloading) return
        cancelFlag.set(false)
        isPreviewing = true
        errorMsg = null
        lastResult = null
        progress = 0.05f
        statusMsg = "Fetching track list…"
        scope.launch {
            try {
                val plan = TradMediaImporter.previewImport(query, cancelFlag) { frac, msg ->
                    progress = frac
                    statusMsg = msg
                }
                activePlan = plan
                tracks = plan.tracks
                if (plan.collectionTitle.isNotBlank()) {
                    playlistName = plan.collectionTitle
                }
            } catch (e: Exception) {
                errorMsg = e.message ?: "Failed to load tracks from link."
                statusMsg = "Could not inspect link — check URL and internet connection."
            } finally {
                isPreviewing = false
            }
        }
    }

    // Auto-preview when launched via Android Share from YouTube / Spotify
    LaunchedEffect(initialUrl) {
        if (initialUrl.isNotBlank() && activePlan == null && !isPreviewing) {
            inputText = initialUrl
            startPreview(initialUrl)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(p.bg)
            .statusBarsPadding()
            .padding(horizontal = 14.dp, vertical = 10.dp)
    ) {
        // Header Bar
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            IconButton(onClick = {
                cancelFlag.set(true)
                onClose()
            }) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, tint = p.textPrimary)
            }
            Column(Modifier.weight(1f)) {
                Text(
                    "Import & Download Media",
                    color = p.textPrimary,
                    fontSize = 18.sp,
                    fontWeight = FontWeight.ExtraBold
                )
                Text(
                    "YouTube • Spotify • Deezer • Apple Music • Search",
                    color = p.textMuted,
                    fontSize = 11.5.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(99.dp))
                    .background(p.accent.copy(alpha = 0.16f))
                    .padding(horizontal = 10.dp, vertical = 4.dp)
            ) {
                Text(serviceName, color = p.accent, fontSize = 11.sp, fontWeight = FontWeight.Bold)
            }
        }

        Spacer(Modifier.height(10.dp))

        // URL / Search Input + Paste
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = inputText,
                onValueChange = { inputText = it },
                placeholder = { Text("Paste playlist/album/song URL or type song…", fontSize = 13.sp) },
                singleLine = true,
                enabled = !isDownloading,
                shape = RoundedCornerShape(14.dp),
                trailingIcon = {
                    if (inputText.isNotEmpty() && !isDownloading) {
                        IconButton(onClick = { inputText = "" }) {
                            Icon(Icons.Rounded.Close, null, tint = p.textMuted, modifier = Modifier.size(18.dp))
                        }
                    }
                },
                modifier = Modifier.weight(1f)
            )
            IconButton(
                enabled = !isDownloading,
                onClick = {
                    val clip = clipboard.getText()?.text?.trim().orEmpty()
                    if (clip.isNotEmpty()) {
                        inputText = clip
                    }
                },
                modifier = Modifier
                    .size(48.dp)
                    .clip(RoundedCornerShape(12.dp))
                    .background(p.surface)
                    .border(1.dp, p.accent.copy(alpha = 0.35f), RoundedCornerShape(12.dp))
            ) {
                Icon(Icons.Rounded.ContentPaste, "Paste", tint = p.accent)
            }
        }

        Spacer(Modifier.height(8.dp))

        // Mode selector (Audio .m4a vs Video .mp4) + Quality + Playlist folder name
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            FilterChip(
                selected = downloadMode == "audio",
                onClick = { if (!isDownloading) downloadMode = "audio" },
                label = { Text("Audio (.m4a)", fontSize = 12.sp) },
                leadingIcon = { Icon(Icons.Rounded.MusicNote, null, modifier = Modifier.size(16.dp)) }
            )
            FilterChip(
                selected = downloadMode == "video",
                onClick = { if (!isDownloading) downloadMode = "video" },
                label = { Text("Video (.mp4)", fontSize = 12.sp) },
                leadingIcon = { Icon(Icons.Rounded.Videocam, null, modifier = Modifier.size(16.dp)) }
            )
            if (downloadMode == "video") {
                Spacer(Modifier.weight(1f))
                listOf("1080", "720", "480").forEach { q ->
                    val sel = videoQuality == q
                    Box(
                        modifier = Modifier
                            .clip(RoundedCornerShape(8.dp))
                            .background(if (sel) p.accent else p.surface)
                            .clickable(enabled = !isDownloading) { videoQuality = q }
                            .padding(horizontal = 8.dp, vertical = 5.dp)
                    ) {
                        Text(
                            "${q}p",
                            color = if (sel) Color(0xFF0A0D12) else p.textPrimary,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(6.dp))

        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = playlistName,
                onValueChange = { playlistName = it },
                label = { Text("Playlist / Album Folder (optional)", fontSize = 12.sp) },
                singleLine = true,
                enabled = !isDownloading,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.weight(1f)
            )
            Button(
                enabled = inputText.isNotBlank() && !isPreviewing && !isDownloading,
                onClick = { startPreview(inputText) },
                colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = Color(0xFF0A0D12)),
                shape = RoundedCornerShape(12.dp),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 14.dp)
            ) {
                if (isPreviewing) {
                    CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp, color = Color(0xFF0A0D12))
                } else {
                    Icon(Icons.Rounded.Search, null, modifier = Modifier.size(18.dp))
                }
                Spacer(Modifier.width(6.dp))
                Text("Preview", fontWeight = FontWeight.Bold, fontSize = 13.sp)
            }
        }

        Spacer(Modifier.height(10.dp))

        // Live Progress / Status Card
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(p.surface)
                .border(1.dp, (if (errorMsg != null) Color(0xFFEF4444) else p.accent).copy(alpha = 0.28f), RoundedCornerShape(14.dp))
                .padding(horizontal = 12.dp, vertical = 10.dp)
        ) {
            Text(
                text = errorMsg ?: statusMsg,
                color = if (errorMsg != null) Color(0xFFEF4444) else p.textPrimary,
                fontSize = 12.5.sp,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis
            )
            if (isPreviewing || isDownloading) {
                Spacer(Modifier.height(8.dp))
                LinearProgressIndicator(
                    progress = { progress.coerceIn(0f, 1f) },
                    modifier = Modifier.fillMaxWidth().height(5.dp).clip(RoundedCornerShape(99.dp)),
                    color = p.accent,
                    trackColor = p.textMuted.copy(alpha = 0.2f)
                )
            }
        }

        // Completed Result Banner with Instant Play Button
        lastResult?.let { res ->
            if (res.savedDisplayNames.isNotEmpty()) {
                Spacer(Modifier.height(8.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .background(p.accent.copy(alpha = 0.16f))
                        .border(1.dp, p.accent.copy(alpha = 0.55f), RoundedCornerShape(14.dp))
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Icon(Icons.Rounded.CheckCircle, null, tint = p.accent, modifier = Modifier.size(22.dp))
                    Spacer(Modifier.width(10.dp))
                    Column(Modifier.weight(1f)) {
                        Text(
                            "Downloaded ${res.savedDisplayNames.size} track(s)!",
                            color = p.textPrimary,
                            fontWeight = FontWeight.Bold,
                            fontSize = 13.5.sp
                        )
                        Text(
                            if (res.playlistName.isNotBlank()) "Saved to Trad Downloads/${res.playlistName}" else "Saved to Trad Downloads",
                            color = p.textMuted,
                            fontSize = 11.5.sp
                        )
                    }
                    Button(
                        onClick = {
                            vm.playRecentImported(res.savedDisplayNames, res.isVideo)
                            onClose()
                            if (res.isVideo) onOpenVideoTheater()
                        },
                        colors = ButtonDefaults.buttonColors(containerColor = p.accent, contentColor = Color(0xFF0A0D12)),
                        shape = RoundedCornerShape(99.dp),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 6.dp)
                    ) {
                        Icon(Icons.Rounded.PlayArrow, null, modifier = Modifier.size(18.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("Play", fontWeight = FontWeight.Bold, fontSize = 12.5.sp)
                    }
                }
            }
            if (res.errors.isNotEmpty()) {
                Spacer(Modifier.height(4.dp))
                Text(
                    "Note: ${res.errors.first()}" + if (res.errors.size > 1) " (+${res.errors.size - 1} more)" else "",
                    color = Color(0xFFEF4444),
                    fontSize = 11.5.sp,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }

        Spacer(Modifier.height(8.dp))

        // Track Confirmation List Header
        if (tracks.isNotEmpty()) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    "Confirm Tracks ($selectedCount/${tracks.size} selected)",
                    color = p.textPrimary,
                    fontWeight = FontWeight.Bold,
                    fontSize = 13.5.sp,
                    modifier = Modifier.weight(1f)
                )
                TextButton(
                    enabled = !isDownloading,
                    onClick = {
                        tracks = tracks.map { it.copy(selected = it.activeCandidate != null || it.directUrl.isNotBlank()) }
                    }
                ) { Text("All", color = p.accent, fontSize = 12.sp) }
                TextButton(
                    enabled = !isDownloading,
                    onClick = {
                        tracks = tracks.map { it.copy(selected = false) }
                    }
                ) { Text("None", color = p.textMuted, fontSize = 12.sp) }
            }
        }

        // Scrollable Track Confirmation Cards
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            verticalArrangement = Arrangement.spacedBy(8.dp),
            contentPadding = PaddingValues(bottom = 12.dp)
        ) {
            if (tracks.isEmpty() && !isPreviewing) {
                item {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(vertical = 28.dp, horizontal = 14.dp),
                        horizontalAlignment = Alignment.CenterHorizontally
                    ) {
                        Icon(
                            Icons.Rounded.CloudDownload,
                            null,
                            tint = p.accent.copy(alpha = 0.7f),
                            modifier = Modifier.size(48.dp)
                        )
                        Spacer(Modifier.height(10.dp))
                        Text(
                            "2-Step Safe Import & Download",
                            color = p.textPrimary,
                            fontWeight = FontWeight.Bold,
                            fontSize = 15.sp
                        )
                        Spacer(Modifier.height(6.dp))
                        Text(
                            "1. Paste a Spotify, YouTube, YouTube Music, Deezer, or Apple Music playlist/album/song link (or search a song name) and tap Preview.\n" +
                                "2. Review & confirm every matched track (switch matches if needed), then tap Confirm & Download to save offline directly into Music/Trad Downloads.",
                            color = p.textMuted,
                            fontSize = 12.5.sp,
                            lineHeight = 18.sp
                        )
                    }
                }
            }

            itemsIndexed(tracks, key = { idx, tr -> "${tr.id}_$idx" }) { idx, tr ->
                val cand = tr.activeCandidate
                val hasMatch = cand != null || tr.directUrl.isNotBlank()
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .background(p.surface)
                        .border(
                            1.dp,
                            if (tr.selected && hasMatch) p.accent.copy(alpha = 0.42f) else p.textMuted.copy(alpha = 0.14f),
                            RoundedCornerShape(12.dp)
                        )
                        .clickable(enabled = !isDownloading && hasMatch) {
                            tracks = tracks.toMutableList().also { list ->
                                list[idx] = tr.copy(selected = !tr.selected)
                            }
                        }
                        .padding(horizontal = 8.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Checkbox(
                        checked = tr.selected && hasMatch,
                        enabled = !isDownloading && hasMatch,
                        onCheckedChange = { checked ->
                            tracks = tracks.toMutableList().also { list ->
                                list[idx] = tr.copy(selected = checked)
                            }
                        },
                        colors = CheckboxDefaults.colors(checkedColor = p.accent)
                    )
                    Column(Modifier.weight(1f)) {
                        Text(
                            text = "${idx + 1}. ${tr.title}",
                            color = p.textPrimary,
                            fontWeight = FontWeight.SemiBold,
                            fontSize = 13.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                        if (tr.artist.isNotBlank()) {
                            Text(
                                text = tr.artist,
                                color = p.textMuted,
                                fontSize = 11.5.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                        if (cand != null) {
                            val dur = if (cand.durationSec > 0) " • ${formatSec(cand.durationSec)}" else ""
                            Text(
                                text = "Match: ${cand.title}$dur",
                                color = p.accent,
                                fontSize = 11.sp,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        } else if (tr.directUrl.isBlank()) {
                            Text(
                                text = "No stream match found",
                                color = Color(0xFFEF4444),
                                fontSize = 11.sp
                            )
                        }
                    }

                    // Candidate switcher if multiple matches exist (e.g. Spotify / Search)
                    if (tr.candidates.size > 1) {
                        OutlinedButton(
                            enabled = !isDownloading,
                            onClick = {
                                val nextIdx = (tr.selectedCandidateIdx + 1) % tr.candidates.size
                                val nextCand = tr.candidates[nextIdx]
                                tracks = tracks.toMutableList().also { list ->
                                    list[idx] = tr.copy(
                                        selectedCandidateIdx = nextIdx,
                                        title = if (activePlan?.sourceName == "Search") nextCand.title else tr.title,
                                        artist = if (activePlan?.sourceName == "Search") nextCand.uploader else tr.artist
                                    )
                                }
                            },
                            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp),
                            shape = RoundedCornerShape(10.dp),
                            modifier = Modifier.height(32.dp)
                        ) {
                            Icon(Icons.Rounded.SwapHoriz, null, tint = p.accent, modifier = Modifier.size(14.dp))
                            Spacer(Modifier.width(3.dp))
                            Text(
                                "${tr.selectedCandidateIdx + 1}/${tr.candidates.size}",
                                color = p.textPrimary,
                                fontSize = 11.sp,
                                fontWeight = FontWeight.Bold
                            )
                        }
                    }
                }
            }
        }

        // Bottom Action Bar: Confirm & Download / Cancel
        Row(
            modifier = Modifier.fillMaxWidth().padding(top = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            if (isDownloading || isPreviewing) {
                OutlinedButton(
                    onClick = {
                        cancelFlag.set(true)
                        statusMsg = "Cancelling…"
                    },
                    modifier = Modifier.weight(1f).height(48.dp),
                    shape = RoundedCornerShape(14.dp)
                ) {
                    Text("Cancel", color = Color(0xFFEF4444), fontWeight = FontWeight.Bold)
                }
            } else {
                Button(
                    enabled = selectedCount > 0,
                    onClick = {
                        cancelFlag.set(false)
                        isDownloading = true
                        errorMsg = null
                        lastResult = null
                        progress = 0.02f
                        statusMsg = "Starting download of $selectedCount track(s)…"
                        scope.launch {
                            val res = TradMediaImporter.downloadConfirmed(
                                context = context,
                                tracks = tracks,
                                playlistName = playlistName.trim(),
                                mode = downloadMode,
                                videoQuality = videoQuality,
                                cancelFlag = cancelFlag
                            ) { frac, msg ->
                                progress = frac
                                statusMsg = msg
                            }
                            isDownloading = false
                            lastResult = res
                            if (res.savedDisplayNames.isNotEmpty()) {
                                vm.onImportDownloadFinished(
                                    savedDisplayNames = res.savedDisplayNames,
                                    playlistName = res.playlistName,
                                    isVideo = res.isVideo
                                )
                            } else if (res.errors.isNotEmpty()) {
                                errorMsg = res.errors.first()
                            }
                        }
                    },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = p.accent,
                        contentColor = Color(0xFF0A0D12)
                    ),
                    shape = RoundedCornerShape(14.dp),
                    modifier = Modifier.weight(1f).height(48.dp)
                ) {
                    Icon(Icons.Rounded.CloudDownload, null, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        if (selectedCount > 0) "Confirm & Download ($selectedCount)" else "Preview Tracks First",
                        fontWeight = FontWeight.ExtraBold,
                        fontSize = 14.sp
                    )
                }
            }
        }
    }
}

private fun formatSec(sec: Int): String {
    val s = sec.coerceAtLeast(0)
    val m = s / 60
    val r = s % 60
    return "$m:%02d".format(r)
}
