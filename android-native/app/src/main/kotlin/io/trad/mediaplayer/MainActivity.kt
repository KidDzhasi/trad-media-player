package io.trad.mediaplayer

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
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
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import io.trad.mediaplayer.core.TradPlayerViewModel
import io.trad.mediaplayer.ui.*

class MainActivity : ComponentActivity() {

    private val vm: TradPlayerViewModel by viewModels()
    private val sharedImportUrlState = mutableStateOf<String?>(null)

    private val permLauncher = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        val granted = results.values.any { it }
        vm.onPermissionsResult(granted)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()

        if (vm.state.value.autoScanOnLaunch) {
            requestMediaPermissionsAndScan()
        }
        handleIncomingIntent(intent)

        setContent {
            val state by vm.state.collectAsStateWithLifecycle()
            val p = state.palette

            var tabIndex by remember { mutableIntStateOf(0) } // 0=Music, 1=Videos, 2=EQ & 14 FX
            var searching by remember { mutableStateOf(false) }
            var searchQuery by remember { mutableStateOf("") }
            var menuExpanded by remember { mutableStateOf(false) }
            var showNowPlaying by remember { mutableStateOf(false) }
            var showVideoTheater by remember { mutableStateOf(false) }
            var showPreferences by remember { mutableStateOf(false) }
            var showImportScreen by remember { mutableStateOf(false) }
            var importInitialUrl by remember { mutableStateOf("") }
            var showSleepDialog by remember { mutableStateOf(false) }
            var showStreamDialog by remember { mutableStateOf(false) }

            val incomingShare by sharedImportUrlState
            LaunchedEffect(incomingShare) {
                val url = incomingShare
                if (!url.isNullOrBlank()) {
                    importInitialUrl = url
                    showImportScreen = true
                    sharedImportUrlState.value = null
                }
            }

            MaterialTheme(colorScheme = p.toColorScheme()) {
                when {
                    showVideoTheater -> {
                        VideoTheaterScreen(
                            state = state,
                            vm = vm,
                            onBack = { showVideoTheater = false },
                            onOpenEq = { showVideoTheater = false; tabIndex = 2 }
                        )
                    }
                    showImportScreen -> {
                        ImportMediaScreen(
                            state = state,
                            vm = vm,
                            initialUrl = importInitialUrl,
                            onClose = {
                                showImportScreen = false
                                importInitialUrl = ""
                            },
                            onOpenVideoTheater = { showVideoTheater = true }
                        )
                    }
                    showNowPlaying -> {
                        NowPlayingScreen(
                            state = state,
                            vm = vm,
                            onDismiss = { showNowPlaying = false },
                            onOpenEq = { showNowPlaying = false; tabIndex = 2 },
                            onOpenSleepTimer = { showSleepDialog = true }
                        )
                    }
                    showPreferences -> {
                        PreferencesScreen(
                            state = state,
                            vm = vm,
                            onBack = { showPreferences = false },
                            onRescan = ::requestMediaPermissionsAndScan
                        )
                    }
                    else -> {
                        Scaffold(
                            containerColor = p.bg,
                            bottomBar = {
                                NavigationBar(containerColor = p.surface) {
                                    NavigationBarItem(
                                        selected = tabIndex == 0,
                                        onClick = { tabIndex = 0 },
                                        icon = { Icon(Icons.Rounded.MusicNote, null) },
                                        label = { Text("Music") },
                                        colors = NavigationBarItemDefaults.colors(
                                            selectedIconColor = p.accent,
                                            selectedTextColor = p.accent,
                                            indicatorColor = p.accent.copy(alpha = 0.2f),
                                            unselectedIconColor = p.textMuted,
                                            unselectedTextColor = p.textMuted
                                        )
                                    )
                                    NavigationBarItem(
                                        selected = tabIndex == 1,
                                        onClick = { tabIndex = 1 },
                                        icon = { Icon(Icons.Rounded.VideoLibrary, null) },
                                        label = { Text("Videos") },
                                        colors = NavigationBarItemDefaults.colors(
                                            selectedIconColor = p.accent,
                                            selectedTextColor = p.accent,
                                            indicatorColor = p.accent.copy(alpha = 0.2f),
                                            unselectedIconColor = p.textMuted,
                                            unselectedTextColor = p.textMuted
                                        )
                                    )
                                    NavigationBarItem(
                                        selected = tabIndex == 2,
                                        onClick = { tabIndex = 2 },
                                        icon = { Icon(Icons.Rounded.Equalizer, null) },
                                        label = { Text("EQ & 14 FX") },
                                        colors = NavigationBarItemDefaults.colors(
                                            selectedIconColor = p.accent,
                                            selectedTextColor = p.accent,
                                            indicatorColor = p.accent.copy(alpha = 0.2f),
                                            unselectedIconColor = p.textMuted,
                                            unselectedTextColor = p.textMuted
                                        )
                                    )
                                }
                            }
                        ) { innerPadding ->
                            Box(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(innerPadding)
                                    .then(
                                        if (p.spec.ambientGradient) {
                                            Modifier.background(
                                                Brush.linearGradient(
                                                    listOf(p.accent.copy(alpha = if (p.spec.isDark) 0.14f else 0.08f), p.bg)
                                                )
                                            )
                                        } else Modifier.background(p.bg)
                                    )
                            ) {
                                Column(Modifier.fillMaxSize()) {
                                    // Top Header Bar with Single Clickable App Icon Menu on Top-Left
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .padding(start = 12.dp, end = 8.dp, top = 8.dp, bottom = 4.dp),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Box {
                                            Image(
                                                painter = painterResource(id = R.drawable.trad_logo),
                                                contentDescription = "Trad Media Player Menu",
                                                modifier = Modifier
                                                    .size(36.dp)
                                                    .clip(RoundedCornerShape(10.dp))
                                                    .clickable { menuExpanded = true }
                                            )
                                            DropdownMenu(
                                                expanded = menuExpanded,
                                                onDismissRequest = { menuExpanded = false }
                                            ) {
                                                DropdownMenuItem(
                                                    text = { Text("Import & Download Playlist / Song…") },
                                                    leadingIcon = { Icon(Icons.Rounded.CloudDownload, null) },
                                                    onClick = { menuExpanded = false; importInitialUrl = ""; showImportScreen = true }
                                                )
                                                DropdownMenuItem(
                                                    text = { Text("Rescan Device Media") },
                                                    leadingIcon = { Icon(Icons.Rounded.Refresh, null) },
                                                    onClick = { menuExpanded = false; requestMediaPermissionsAndScan() }
                                                )
                                                DropdownMenuItem(
                                                    text = { Text("Play Direct Stream URL…") },
                                                    leadingIcon = { Icon(Icons.Rounded.Link, null) },
                                                    onClick = { menuExpanded = false; showStreamDialog = true }
                                                )
                                                HorizontalDivider()
                                                DropdownMenuItem(
                                                    text = { Text("Equalizer & 14 Sound FX") },
                                                    leadingIcon = { Icon(Icons.Rounded.Equalizer, null) },
                                                    onClick = { menuExpanded = false; tabIndex = 2 }
                                                )
                                                DropdownMenuItem(
                                                    text = { Text("Sleep Timer…") },
                                                    leadingIcon = { Icon(Icons.Rounded.Bedtime, null) },
                                                    onClick = { menuExpanded = false; showSleepDialog = true }
                                                )
                                                HorizontalDivider()
                                                DropdownMenuItem(
                                                    text = { Text("Preferences & 8 Themes") },
                                                    leadingIcon = { Icon(Icons.Rounded.Tune, null) },
                                                    onClick = { menuExpanded = false; showPreferences = true }
                                                )
                                            }
                                        }

                                        Spacer(Modifier.width(10.dp))

                                        if (searching && tabIndex != 2) {
                                            OutlinedTextField(
                                                value = searchQuery,
                                                onValueChange = { searchQuery = it },
                                                placeholder = { Text(if (tabIndex == 1) "Search videos…" else "Search music…", fontSize = 13.sp) },
                                                singleLine = true,
                                                shape = RoundedCornerShape(99.dp),
                                                modifier = Modifier.weight(1f).height(48.dp)
                                            )
                                        } else {
                                            Text(
                                                text = when (tabIndex) {
                                                    0 -> "Music (${state.audioItems.size})"
                                                    1 -> "Videos (${state.videoItems.size})"
                                                    else -> "EQ & 14 Sound FX"
                                                },
                                                color = p.textPrimary,
                                                fontSize = 18.sp,
                                                fontWeight = FontWeight.ExtraBold,
                                                modifier = Modifier.weight(1f)
                                            )
                                        }

                                        if (tabIndex != 2) {
                                            IconButton(onClick = {
                                                if (searching) searchQuery = ""
                                                searching = !searching
                                            }) {
                                                Icon(
                                                    if (searching) Icons.Rounded.Close else Icons.Rounded.Search,
                                                    null,
                                                    tint = p.textPrimary
                                                )
                                            }
                                        }
                                        IconButton(onClick = { importInitialUrl = ""; showImportScreen = true }) {
                                            Icon(Icons.Rounded.CloudDownload, "Import & Download", tint = p.textPrimary)
                                        }
                                        IconButton(onClick = { showPreferences = true }) {
                                            Icon(Icons.Rounded.Palette, null, tint = p.accent)
                                        }
                                    }

                                    // Transient Status Banner
                                    state.statusBanner?.let { msg ->
                                        Row(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .padding(horizontal = 14.dp, vertical = 2.dp)
                                                .clip(RoundedCornerShape(10.dp))
                                                .background(p.accent.copy(alpha = 0.16f))
                                                .padding(horizontal = 12.dp, vertical = 6.dp),
                                            verticalAlignment = Alignment.CenterVertically
                                        ) {
                                            Icon(Icons.Rounded.Info, null, tint = p.accent, modifier = Modifier.size(15.dp))
                                            Spacer(Modifier.width(8.dp))
                                            Text(msg, color = p.textPrimary, fontSize = 12.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        }
                                    }

                                    // Tab Content
                                    Box(Modifier.weight(1f).fillMaxWidth()) {
                                        when (tabIndex) {
                                            0 -> MusicTab(
                                                state = state,
                                                searchQuery = searchQuery,
                                                vm = vm,
                                                onRequestScan = ::requestMediaPermissionsAndScan,
                                                onOpenNowPlaying = { showNowPlaying = true }
                                            )
                                            1 -> VideosTab(
                                                state = state,
                                                searchQuery = searchQuery,
                                                vm = vm,
                                                onRequestScan = ::requestMediaPermissionsAndScan,
                                                onOpenTheater = { showVideoTheater = true }
                                            )
                                            else -> EqStudioTab(state = state, vm = vm)
                                        }
                                    }
                                }

                                // Floating Per-Theme Mini-Player Bar
                                state.currentItem?.let { cur ->
                                    val miniShape = when (p.spec.playerLayout) {
                                        "oled_redline" -> RoundedCornerShape(4.dp)
                                        "retro_deck" -> RoundedCornerShape(8.dp)
                                        "capsule" -> RoundedCornerShape(99.dp)
                                        "material_pill" -> RoundedCornerShape(26.dp)
                                        "glass_float" -> RoundedCornerShape(22.dp)
                                        else -> RoundedCornerShape(16.dp)
                                    }
                                    val miniBg = when (p.spec.playerLayout) {
                                        "capsule" -> Color(0xFF0A0C12).copy(alpha = 0.96f)
                                        "oled_redline" -> Color(0xFF0A0A0D)
                                        "retro_deck" -> Color(0xFF282C34)
                                        "glass_float" -> p.surface.copy(alpha = 0.72f)
                                        "material_pill" -> p.surface.copy(alpha = 0.98f)
                                        else -> p.surface.copy(alpha = 0.96f)
                                    }
                                    val miniBorder = when (p.spec.playerLayout) {
                                        "oled_redline" -> p.accent.copy(alpha = 0.72f)
                                        "retro_deck" -> Color(0x66B0BAC8)
                                        "glass_float" -> Color.White.copy(alpha = 0.24f)
                                        else -> p.accent.copy(alpha = 0.38f)
                                    }
                                    val miniTextPrimary = if (p.spec.playerLayout == "capsule") Color(0xFFF3F6FC) else p.textPrimary
                                    val miniTextMuted = if (p.spec.playerLayout == "capsule") Color(0xFFA0A8B8) else p.textMuted
                                    Column(
                                        modifier = Modifier
                                            .align(Alignment.BottomCenter)
                                            .fillMaxWidth()
                                            .padding(horizontal = 10.dp, vertical = 8.dp)
                                            .clip(miniShape)
                                            .background(miniBg)
                                            .border(
                                                if (p.spec.playerLayout == "oled_redline") 1.5.dp else 1.dp,
                                                miniBorder,
                                                miniShape
                                            )
                                            .clickable {
                                                if (cur.isVideo) showVideoTheater = true else showNowPlaying = true
                                            }
                                    ) {
                                        Row(
                                            modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                            verticalAlignment = Alignment.CenterVertically
                                        ) {
                                            TradCoverArt(
                                                coverPath = cur.coverPath,
                                                palette = p,
                                                size = 42.dp,
                                                isPlaying = state.isPlaying,
                                                progress = state.progressFraction,
                                                allowVinyl = true
                                            )
                                            Spacer(Modifier.width(10.dp))
                                            Column(Modifier.weight(1f)) {
                                                Text(cur.title, color = miniTextPrimary, fontWeight = FontWeight.Bold, fontSize = 13.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                                Text(cur.artist, color = miniTextMuted, fontSize = 11.5.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                            }
                                            IconButton(onClick = vm::togglePlayPause) {
                                                Icon(
                                                    if (state.isPlaying) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
                                                    null,
                                                    tint = p.accent,
                                                    modifier = Modifier.size(28.dp)
                                                )
                                            }
                                            IconButton(onClick = vm::playNext) {
                                                Icon(Icons.Rounded.SkipNext, null, tint = miniTextPrimary, modifier = Modifier.size(26.dp))
                                            }
                                        }
                                        LinearProgressIndicator(
                                            progress = { state.progressFraction },
                                            modifier = Modifier.fillMaxWidth().height(if (p.spec.playerLayout == "oled_redline") 3.dp else 2.5.dp),
                                            color = p.accent,
                                            trackColor = miniTextMuted.copy(alpha = 0.16f)
                                        )
                                    }
                                }
                            }
                        }
                    }
                }

                if (showSleepDialog) {
                    SleepTimerDialog(vm = vm, onDismiss = { showSleepDialog = false })
                }
                if (showStreamDialog) {
                    StreamUrlDialog(
                        vm = vm,
                        onDismiss = { showStreamDialog = false },
                        onOpenedVideo = { showVideoTheater = true }
                    )
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleIncomingIntent(intent)
    }

    private fun handleIncomingIntent(intent: Intent?) {
        when (intent?.action) {
            Intent.ACTION_VIEW -> {
                val data = intent.data ?: return
                val mime = intent.type ?: ""
                vm.playExternalUri(data, isVideo = mime.startsWith("video/"))
            }
            Intent.ACTION_SEND -> {
                val sharedText = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
                if (!sharedText.isNullOrEmpty()) {
                    sharedImportUrlState.value = sharedText
                }
            }
        }
    }

    private fun requestMediaPermissionsAndScan() {
        val perms = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            arrayOf(
                Manifest.permission.READ_MEDIA_AUDIO,
                Manifest.permission.READ_MEDIA_VIDEO,
                Manifest.permission.POST_NOTIFICATIONS
            )
        } else {
            arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
        }
        val mediaGranted = perms
            .filter { it != Manifest.permission.POST_NOTIFICATIONS }
            .all { ContextCompat.checkSelfPermission(this, it) == PackageManager.PERMISSION_GRANTED }
        if (mediaGranted) {
            vm.scanDeviceMedia()
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
            ) {
                permLauncher.launch(arrayOf(Manifest.permission.POST_NOTIFICATIONS))
            }
        } else {
            permLauncher.launch(perms)
        }
    }
}
