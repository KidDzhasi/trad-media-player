package io.trad.mediaplayer.ui

import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.trad.mediaplayer.core.*

@Composable
fun PreferencesScreen(
    state: TradUiState,
    vm: TradPlayerViewModel,
    onBack: () -> Unit,
    onRescan: () -> Unit
) {
    val p = state.palette

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(p.bg)
            .systemBarsPadding()
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            IconButton(onClick = onBack) {
                Icon(Icons.AutoMirrored.Rounded.ArrowBack, null, tint = p.textPrimary)
            }
            Text("Preferences & 8 Themes", color = p.textPrimary, fontWeight = FontWeight.ExtraBold, fontSize = 18.sp)
        }

        LazyColumn(
            contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            item {
                Text("Chameleon & Appearance", color = p.accent, fontWeight = FontWeight.ExtraBold, fontSize = 13.5.sp)
            }
            item {
                Column(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(p.surface)
                ) {
                    PrefSwitchRow(
                        title = "Chameleon Cover Coloring",
                        subtitle = "Tint accent, waveform & glow from active album art",
                        checked = state.chameleonEnabled,
                        palette = p,
                        onChange = vm::setChameleon
                    )
                    HorizontalDivider(color = p.textMuted.copy(alpha = 0.14f))
                    PrefSwitchRow(
                        title = "Auto Theme by Time of Day",
                        subtitle = "Switches Day (07:00–19:00) vs Night theme automatically",
                        checked = state.autoDayNight,
                        palette = p,
                        onChange = vm::setAutoDayNight
                    )
                }
            }

            item {
                Text("8 Premium Themes", color = p.accent, fontWeight = FontWeight.ExtraBold, fontSize = 13.5.sp)
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    for (pair in TradThemes.all.chunked(2)) {
                        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                            for (spec in pair) {
                                val sel = state.themeId == spec.id
                                Column(
                                    modifier = Modifier
                                        .weight(1f)
                                        .height(102.dp)
                                        .clip(RoundedCornerShape(14.dp))
                                        .background(spec.baseBg)
                                        .border(
                                            width = if (sel) 2.2.dp else 1.dp,
                                            color = if (sel) spec.defaultAccent else spec.textMuted.copy(alpha = 0.25f),
                                            shape = RoundedCornerShape(14.dp)
                                        )
                                        .clickable { vm.setTheme(spec.id) }
                                        .padding(10.dp)
                                ) {
                                    Row(verticalAlignment = Alignment.CenterVertically) {
                                        Box(
                                            modifier = Modifier
                                                .size(16.dp)
                                                .clip(if (spec.coverStyle == "vinyl") CircleShape else RoundedCornerShape(4.dp))
                                                .background(Brush.linearGradient(listOf(spec.defaultAccent, spec.defaultSecondary)))
                                        )
                                        Spacer(Modifier.weight(1f))
                                        if (sel) Icon(Icons.Rounded.CheckCircle, null, tint = spec.defaultAccent, modifier = Modifier.size(18.dp))
                                    }
                                    Spacer(Modifier.weight(1f))
                                    Text(spec.name, color = spec.textPrimary, fontWeight = FontWeight.ExtraBold, fontSize = 13.sp, maxLines = 1)
                                    Text(spec.tagline, color = spec.textMuted, fontSize = 10.5.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
                                }
                            }
                        }
                    }
                }
            }

            item {
                Text("Library & Playback", color = p.accent, fontWeight = FontWeight.ExtraBold, fontSize = 13.5.sp)
            }
            item {
                Column(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(p.surface)
                ) {
                    PrefSwitchRow(
                        title = "Auto-Scan Device Media on Launch",
                        subtitle = "Silently indexes Music & Videos when opening the app",
                        checked = state.autoScanOnLaunch,
                        palette = p,
                        onChange = vm::setAutoScan
                    )
                    HorizontalDivider(color = p.textMuted.copy(alpha = 0.14f))
                    PrefSwitchRow(
                        title = "Live 48-Band FFT Spectrum Visualizer",
                        subtitle = "Real-time audio spectrum in Now Playing",
                        checked = state.showVisualizer,
                        palette = p,
                        onChange = vm::setShowVisualizer
                    )
                    HorizontalDivider(color = p.textMuted.copy(alpha = 0.14f))
                    PrefSwitchRow(
                        title = "Show Hi-Res Audio & Video Badges",
                        subtitle = "Displays FLAC / 4K / HD telemetry pills",
                        checked = state.showHiresBadge,
                        palette = p,
                        onChange = vm::setShowHiresBadge
                    )
                    HorizontalDivider(color = p.textMuted.copy(alpha = 0.14f))
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable { onRescan(); onBack() }
                            .padding(14.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Icon(Icons.Rounded.Refresh, null, tint = p.accent)
                        Spacer(Modifier.width(12.dp))
                        Column {
                            Text("Rescan Device Music & Videos Now", color = p.textPrimary, fontWeight = FontWeight.Bold)
                            Text("${state.audioItems.size} songs • ${state.videoItems.size} videos indexed", color = p.textMuted, fontSize = 12.sp)
                        }
                    }
                }
            }
            item { Spacer(Modifier.height(24.dp)) }
        }
    }
}

@Composable
private fun PrefSwitchRow(
    title: String,
    subtitle: String,
    checked: Boolean,
    palette: ResolvedTradPalette,
    onChange: (Boolean) -> Unit
) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Column(Modifier.weight(1f)) {
            Text(title, color = palette.textPrimary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
            Text(subtitle, color = palette.textMuted, fontSize = 12.sp)
        }
        Spacer(Modifier.width(8.dp))
        Switch(checked = checked, onCheckedChange = onChange)
    }
}

@Composable
fun SleepTimerDialog(
    vm: TradPlayerViewModel,
    onDismiss: () -> Unit
) {
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Sleep Timer (10s Fade-Out)") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                for (row in listOf(5, 10, 15, 30, 45, 60).chunked(3)) {
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.fillMaxWidth()) {
                        for (m in row) {
                            FilledTonalButton(
                                onClick = { vm.startSleepMinutes(m); onDismiss() },
                                modifier = Modifier.weight(1f),
                                contentPadding = PaddingValues(horizontal = 6.dp)
                            ) { Text("${m}m") }
                        }
                    }
                }
                OutlinedButton(
                    onClick = { vm.startSleepEndOfTrack(); onDismiss() },
                    modifier = Modifier.fillMaxWidth()
                ) { Text("Pause at End of Current Track") }
            }
        },
        confirmButton = {
            TextButton(onClick = { vm.cancelSleepTimer(); onDismiss() }) { Text("Cancel Timer") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Close") }
        }
    )
}

@Composable
fun StreamUrlDialog(
    vm: TradPlayerViewModel,
    onDismiss: () -> Unit,
    onOpenedVideo: () -> Unit
) {
    var url by remember { mutableStateOf("") }
    var title by remember { mutableStateOf("") }
    var isVideo by remember { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Play Stream URL") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                OutlinedTextField(
                    value = url,
                    onValueChange = { url = it },
                    label = { Text("Direct Audio / Video URL") },
                    placeholder = { Text("https://… (.mp3, .flac, .m3u8, .mp4)") },
                    singleLine = true
                )
                OutlinedTextField(
                    value = title,
                    onValueChange = { title = it },
                    label = { Text("Optional Title") },
                    singleLine = true
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Checkbox(checked = isVideo, onCheckedChange = { isVideo = it })
                    Text("Open in Video Theater")
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val clean = url.trim()
                    if (clean.isNotEmpty()) {
                        vm.playExternalUri(Uri.parse(clean), title.ifBlank { null }, isVideo)
                        onDismiss()
                        if (isVideo) onOpenedVideo()
                    }
                }
            ) { Text("Play") }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel") }
        }
    )
}
