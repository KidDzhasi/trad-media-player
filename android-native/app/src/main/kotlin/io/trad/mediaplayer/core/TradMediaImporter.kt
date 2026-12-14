package io.trad.mediaplayer.core

import android.content.ContentValues
import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.BufferedInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.nio.ByteBuffer
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicInteger
import kotlin.math.abs

data class ImportTrackCandidate(
    val title: String,
    val uploader: String = "",
    val durationSec: Int = 0,
    val videoId: String = "",
    val directUrl: String = "",
    val thumbnailUrl: String = ""
)

data class ImportTrackSpec(
    val id: String,
    val title: String,
    val artist: String = "",
    val album: String = "",
    val expectedDurationSec: Int = 0,
    val directUrl: String = "",
    val candidates: List<ImportTrackCandidate> = emptyList(),
    val selectedCandidateIdx: Int = 0,
    val selected: Boolean = true
) {
    val activeCandidate: ImportTrackCandidate?
        get() = candidates.getOrNull(selectedCandidateIdx)
}

data class ImportPlan(
    val sourceName: String,
    val collectionTitle: String = "",
    val tracks: List<ImportTrackSpec> = emptyList()
)

data class ImportDownloadResult(
    val savedDisplayNames: List<String>,
    val savedPaths: List<String>,
    val playlistName: String,
    val isVideo: Boolean,
    val errors: List<String>,
    val cancelled: Boolean = false
)

/**
 * Native Android Multi-Service Importer & Downloader:
 * Supports YouTube / YouTube Music (songs, playlists, albums, shorts),
 * Spotify (tracks, albums, playlists), Deezer, Apple Music, song search,
 * and direct audio/video URLs — with 2-step preview & confirmation.
 */
object TradMediaImporter {

    private const val WEB_UA =
        "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Mobile Safari/537.36"
    private const val YT_ANDROID_UA =
        "com.google.android.youtube/20.10.38 (Linux; U; Android 14) gzip"
    private const val YT_IOS_UA =
        "com.google.ios.youtube/20.10.4 (iPhone16,2; U; CPU iOS 18_3_2 like Mac OS X;)"

    private val SPOTIFY_RE = Regex(
        """https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist)/([A-Za-z0-9]+)"""
    )
    private val DEEZER_RE = Regex(
        """https?://(?:www\.)?deezer\.com/(?:[a-z]{2}/)?(track|album|playlist)/(\d+)"""
    )
    private val YT_VIDEO_RE = Regex(
        """(?:youtube\.com/(?:watch\?[^#\s]*v=|shorts/|embed/|live/)|music\.youtube\.com/watch\?[^#\s]*v=|youtu\.be/)([A-Za-z0-9_-]{11})"""
    )
    private val YT_LIST_RE = Regex("""[?&]list=([A-Za-z0-9_-]+)""")

    fun detectService(rawInput: String): String {
        val u = rawInput.trim().lowercase()
        return when {
            u.isEmpty() -> "Search"
            "open.spotify.com" in u || "spotify.link" in u || "spoti.fi" in u -> "Spotify"
            "music.youtube.com" in u -> "YouTube Music"
            "youtube.com" in u || "youtu.be" in u -> "YouTube"
            "deezer.com" in u || "deezer.page.link" in u -> "Deezer"
            "music.apple.com" in u -> "Apple Music"
            "soundcloud.com" in u -> "SoundCloud"
            u.startsWith("http://") || u.startsWith("https://") -> "Direct URL"
            else -> "Search"
        }
    }

    fun sanitizeFilename(name: String): String {
        val cleaned = name.replace(Regex("""[\\/:*?"<>|\r\n]+"""), "_").trim().trim('.', ' ')
        return cleaned.take(88).ifBlank { "Trad Track" }
    }

    // -------------------------------------------------------------------------
    // Step 1: Preview & Match (does NOT download anything yet!)
    // -------------------------------------------------------------------------
    suspend fun previewImport(
        rawQueryOrUrl: String,
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): ImportPlan = withContext(Dispatchers.IO) {
        val trimmed = rawQueryOrUrl.trim()
        if (trimmed.isEmpty()) {
            throw IllegalArgumentException("Paste a YouTube, Spotify, Deezer, Apple Music link or enter a song name.")
        }

        // Extract URL if the user shared text like "Check out this playlist https://..."
        val extractedUrl = Regex("""https?://\S+""").find(trimmed)?.value
        val input = if (extractedUrl != null) resolveShortRedirects(extractedUrl) else trimmed
        val service = detectService(input)
        onProgress(0.08f, "Reading $service metadata…")

        // 1. Spotify
        val spMatch = SPOTIFY_RE.find(input)
        if (spMatch != null) {
            val plan = resolveSpotify(spMatch.groupValues[1], spMatch.groupValues[2], input)
            return@withContext matchTracksToYoutube(plan, cancelFlag, onProgress)
        }

        // 2. Deezer
        val dzMatch = DEEZER_RE.find(input)
        if (dzMatch != null) {
            val plan = resolveDeezer(dzMatch.groupValues[1], dzMatch.groupValues[2])
            return@withContext matchTracksToYoutube(plan, cancelFlag, onProgress)
        }

        // 3. Apple Music
        if (input.contains("music.apple.com", ignoreCase = true)) {
            val plan = resolveAppleMusic(input)
            return@withContext matchTracksToYoutube(plan, cancelFlag, onProgress)
        }

        // 4. YouTube / YouTube Music Playlist or Album (when list= is present)
        val listMatch = YT_LIST_RE.find(input)
        if ((service == "YouTube" || service == "YouTube Music") && listMatch != null) {
            val listId = listMatch.groupValues[1]
            // Avoid treating temporary radio mixes (RD...) as playlists if a single videoId is also present
            val vidMatch = YT_VIDEO_RE.find(input)
            if (!listId.startsWith("RD") || vidMatch == null) {
                onProgress(0.30f, "Loading $service playlist tracks…")
                val plPlan = resolveYoutubePlaylist(listId, service, cancelFlag, onProgress)
                if (plPlan.tracks.isNotEmpty()) {
                    onProgress(1f, "Loaded ${plPlan.tracks.size} track(s) — confirm below to download.")
                    return@withContext plPlan
                }
            }
        }

        // 5. Single YouTube / YouTube Music video
        val vidMatch = YT_VIDEO_RE.find(input)
        if (vidMatch != null) {
            val vid = vidMatch.groupValues[1]
            onProgress(0.45f, "Fetching video details…")
            val tr = resolveSingleYoutubeVideo(vid)
            onProgress(1f, "Found 1 track — confirm below to download.")
            return@withContext ImportPlan(sourceName = service, collectionTitle = "", tracks = listOf(tr))
        }

        // 6. Direct downloadable URL (mp3, m4a, flac, mp4, etc.)
        if (input.startsWith("http://") || input.startsWith("https://")) {
            val rawName = Uri.parse(input).lastPathSegment?.substringBefore("?")?.ifBlank { "Media File" } ?: "Media File"
            val cleanName = rawName.substringBeforeLast(".").ifBlank { rawName }
            val cand = ImportTrackCandidate(title = cleanName, uploader = "Direct Download", directUrl = input)
            val spec = ImportTrackSpec(
                id = "direct_${input.hashCode()}",
                title = cleanName,
                artist = "Direct URL",
                directUrl = input,
                candidates = listOf(cand),
                selected = true
            )
            onProgress(1f, "Ready to download direct media URL.")
            return@withContext ImportPlan(sourceName = "Direct URL", collectionTitle = "", tracks = listOf(spec))
        }

        // 7. Plain-text Song Search (returns top 5 YouTube matches to pick from!)
        onProgress(0.35f, "Searching YouTube for \"$input\"…")
        val cands = searchYoutubeCandidates(input, expectedDurationSec = 0, limit = 5)
        if (cands.isEmpty()) {
            throw RuntimeException("No matching songs found for \"$input\".")
        }
        val first = cands.first()
        val spec = ImportTrackSpec(
            id = "search_${first.videoId}",
            title = first.title,
            artist = first.uploader,
            expectedDurationSec = first.durationSec,
            candidates = cands,
            selectedCandidateIdx = 0,
            selected = true
        )
        onProgress(1f, "Found ${cands.size} candidate match(es) — confirm below.")
        return@withContext ImportPlan(sourceName = "Search", collectionTitle = "", tracks = listOf(spec))
    }

    private suspend fun matchTracksToYoutube(
        plan: ImportPlan,
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): ImportPlan = coroutineScope {
        val total = plan.tracks.size
        if (total == 0) return@coroutineScope plan
        val done = AtomicInteger(0)
        val sem = Semaphore(4)

        val matched = plan.tracks.mapIndexed { idx, tr ->
            async(Dispatchers.IO) {
                sem.withPermit {
                    if (cancelFlag.get()) return@withPermit tr.copy(selected = false)
                    val q = if (tr.artist.isNotBlank()) "${tr.artist} - ${tr.title}" else tr.title
                    var cands = searchYoutubeCandidates("$q official audio", tr.expectedDurationSec, limit = 3)
                    if (cands.isEmpty()) {
                        cands = searchYoutubeCandidates(q, tr.expectedDurationSec, limit = 3)
                    }
                    val n = done.incrementAndGet()
                    onProgress(
                        0.15f + 0.85f * (n.toFloat() / total.coerceAtLeast(1)),
                        "Matching songs ($n/$total)…"
                    )
                    tr.copy(
                        id = "tr_${idx}_${tr.title.hashCode()}",
                        candidates = cands,
                        selectedCandidateIdx = 0,
                        selected = cands.isNotEmpty()
                    )
                }
            }
        }.awaitAll()

        onProgress(1f, "Matched ${matched.count { it.selected }}/$total track(s) — verify below before downloading.")
        plan.copy(tracks = matched)
    }

    // -------------------------------------------------------------------------
    // Service Resolvers (Spotify, Deezer, Apple Music, YouTube Playlists)
    // -------------------------------------------------------------------------
    private fun resolveShortRedirects(url: String): String {
        val lower = url.lowercase()
        val shouldFollow = "spotify.link" in lower || "spoti.fi" in lower ||
            "deezer.page.link" in lower || "tinyurl.com" in lower || "bit.ly" in lower
        if (!shouldFollow) return url
        return try {
            val conn = (URL(url).openConnection() as HttpURLConnection).apply {
                instanceFollowRedirects = true
                connectTimeout = 8000
                readTimeout = 8000
                setRequestProperty("User-Agent", WEB_UA)
            }
            conn.connect()
            val finalUrl = conn.url.toString()
            conn.disconnect()
            finalUrl
        } catch (_: Exception) {
            url
        }
    }

    private fun resolveSpotify(kind: String, spId: String, originalUrl: String): ImportPlan {
        val embedUrl = "https://open.spotify.com/embed/$kind/$spId"
        val page = httpGetText(embedUrl, WEB_UA)
        val tracks = mutableListOf<ImportTrackSpec>()
        var collectionTitle = ""

        val ndMatch = Regex("""<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>""", RegexOption.DOT_MATCHES_ALL)
            .find(page)
        if (ndMatch != null) {
            try {
                val root = JSONObject(ndMatch.groupValues[1])
                val entity = root.optJSONObject("props")
                    ?.optJSONObject("pageProps")
                    ?.optJSONObject("state")
                    ?.optJSONObject("data")
                    ?.optJSONObject("entity")

                if (entity != null) {
                    collectionTitle = entity.optString("name").ifBlank { entity.optString("title") }.trim()
                    if (kind == "track") {
                        val artistsArr = entity.optJSONArray("artists")
                        val artistNames = buildList {
                            if (artistsArr != null) {
                                for (i in 0 until artistsArr.length()) {
                                    val n = artistsArr.optJSONObject(i)?.optString("name")?.trim().orEmpty()
                                    if (n.isNotEmpty()) add(n)
                                }
                            }
                        }.joinToString(", ").ifBlank {
                            entity.optString("subtitle").replace('\u00A0', ' ').trim()
                        }
                        val durSec = (entity.optLong("duration", 0L) / 1000L).toInt()
                        if (collectionTitle.isNotEmpty()) {
                            tracks.add(
                                ImportTrackSpec(
                                    id = "sp_$spId",
                                    title = collectionTitle,
                                    artist = artistNames,
                                    expectedDurationSec = durSec
                                )
                            )
                        }
                        collectionTitle = ""
                    } else {
                        val list = entity.optJSONArray("trackList")
                        if (list != null) {
                            for (i in 0 until list.length()) {
                                val obj = list.optJSONObject(i) ?: continue
                                val tTitle = obj.optString("title").ifBlank { obj.optString("name") }.trim()
                                val tArtist = obj.optString("subtitle").replace('\u00A0', ' ').trim()
                                val durSec = (obj.optLong("duration", 0L) / 1000L).toInt()
                                if (tTitle.isNotEmpty()) {
                                    tracks.add(
                                        ImportTrackSpec(
                                            id = "sp_${spId}_$i",
                                            title = tTitle,
                                            artist = tArtist,
                                            album = collectionTitle,
                                            expectedDurationSec = durSec
                                        )
                                    )
                                }
                            }
                        }
                    }
                }
            } catch (_: Exception) {
            }
        }

        if (tracks.isEmpty()) {
            try {
                val oe = JSONObject(
                    httpGetText("https://open.spotify.com/oembed?url=" + URLEncoder.encode(originalUrl, "UTF-8"), WEB_UA)
                )
                val title = oe.optString("title").trim()
                if (title.isNotEmpty()) {
                    tracks.add(ImportTrackSpec(id = "sp_oe_$spId", title = title))
                }
            } catch (_: Exception) {
            }
        }

        if (tracks.isEmpty()) {
            throw RuntimeException("Could not read tracks from that Spotify link. Make sure the playlist/album is public.")
        }

        return ImportPlan(
            sourceName = "Spotify",
            collectionTitle = if (kind == "playlist" || kind == "album") collectionTitle else "",
            tracks = tracks
        )
    }

    private fun resolveDeezer(kind: String, dzId: String): ImportPlan {
        val data = JSONObject(httpGetText("https://api.deezer.com/$kind/$dzId", WEB_UA))
        if (data.has("error")) {
            val msg = data.optJSONObject("error")?.optString("message") ?: "Unknown Deezer error"
            throw RuntimeException("Deezer error: $msg")
        }
        val tracks = mutableListOf<ImportTrackSpec>()
        var collection = ""
        if (kind == "track") {
            tracks.add(
                ImportTrackSpec(
                    id = "dz_$dzId",
                    title = data.optString("title"),
                    artist = data.optJSONObject("artist")?.optString("name").orEmpty(),
                    album = data.optJSONObject("album")?.optString("title").orEmpty(),
                    expectedDurationSec = data.optInt("duration", 0)
                )
            )
        } else {
            collection = data.optString("title").trim()
            val arr = data.optJSONObject("tracks")?.optJSONArray("data")
            if (arr != null) {
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    val t = obj.optString("title").trim()
                    if (t.isNotEmpty()) {
                        tracks.add(
                            ImportTrackSpec(
                                id = "dz_${dzId}_$i",
                                title = t,
                                artist = obj.optJSONObject("artist")?.optString("name").orEmpty(),
                                album = collection,
                                expectedDurationSec = obj.optInt("duration", 0)
                            )
                        )
                    }
                }
            }
        }
        if (tracks.isEmpty()) throw RuntimeException("No tracks found in that Deezer link.")
        return ImportPlan(sourceName = "Deezer", collectionTitle = collection, tracks = tracks)
    }

    private fun resolveAppleMusic(url: String): ImportPlan {
        val page = httpGetText(url, WEB_UA)
        val tracks = mutableListOf<ImportTrackSpec>()
        var collection = ""

        val ldRe = Regex("""<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>""", RegexOption.DOT_MATCHES_ALL)
        for (m in ldRe.findAll(page)) {
            try {
                val obj = JSONObject(m.groupValues[1])
                when (obj.optString("@type")) {
                    "MusicAlbum", "MusicPlaylist" -> {
                        collection = htmlUnescape(obj.optString("name").trim())
                        val defaultArtist = extractLdArtist(obj.opt("byArtist"))
                        val arr = obj.optJSONArray("track")
                        if (arr != null) {
                            for (i in 0 until arr.length()) {
                                val tr = arr.optJSONObject(i) ?: continue
                                val name = htmlUnescape(tr.optString("name").trim())
                                if (name.isNotEmpty()) {
                                    val art = extractLdArtist(tr.opt("byArtist")).ifBlank { defaultArtist }
                                    tracks.add(
                                        ImportTrackSpec(
                                            id = "am_$i",
                                            title = name,
                                            artist = art,
                                            album = collection
                                        )
                                    )
                                }
                            }
                        }
                    }
                    "MusicRecording" -> {
                        val name = htmlUnescape(obj.optString("name").trim())
                        if (name.isNotEmpty()) {
                            tracks.add(
                                ImportTrackSpec(
                                    id = "am_single",
                                    title = name,
                                    artist = extractLdArtist(obj.opt("byArtist"))
                                )
                            )
                        }
                    }
                }
            } catch (_: Exception) {
            }
        }

        if (tracks.isEmpty()) {
            val og = Regex("""<meta[^>]+property="og:title"[^>]+content="([^"]+)"""").find(page)
            if (og != null) {
                val raw = htmlUnescape(og.groupValues[1]).replace(Regex("""\s+on Apple Music$""", RegexOption.IGNORE_CASE), "")
                if (raw.isNotBlank()) tracks.add(ImportTrackSpec(id = "am_og", title = raw))
            }
        }
        if (tracks.isEmpty()) throw RuntimeException("Could not extract songs from that Apple Music link.")
        return ImportPlan(sourceName = "Apple Music", collectionTitle = collection, tracks = tracks)
    }

    private fun extractLdArtist(raw: Any?): String {
        return when (raw) {
            is JSONObject -> htmlUnescape(raw.optString("name").trim())
            is JSONArray -> (0 until raw.length())
                .mapNotNull { raw.optJSONObject(it)?.optString("name")?.trim()?.takeIf { s -> s.isNotEmpty() } }
                .joinToString(", ")
                .let(::htmlUnescape)
            else -> ""
        }
    }

    // -------------------------------------------------------------------------
    // YouTube InnerTube (ANDROID client): Browse Playlist, Search, Single Info
    // -------------------------------------------------------------------------
    private fun androidClientContext(): JSONObject = JSONObject().apply {
        put("client", JSONObject().apply {
            put("clientName", "ANDROID")
            put("clientVersion", "20.10.38")
            put("androidSdkVersion", 34)
            put("hl", "en")
            put("gl", "US")
        })
    }

    private fun iosClientContext(): JSONObject = JSONObject().apply {
        put("client", JSONObject().apply {
            put("clientName", "IOS")
            put("clientVersion", "20.10.4")
            put("deviceMake", "Apple")
            put("deviceModel", "iPhone16,2")
            put("hl", "en")
            put("gl", "US")
        })
    }

    private fun webClientContext(): JSONObject = JSONObject().apply {
        put("client", JSONObject().apply {
            put("clientName", "WEB")
            put("clientVersion", "2.20250101.00.00")
            put("hl", "en")
            put("gl", "US")
        })
    }

    private fun resolveYoutubePlaylist(
        listId: String,
        serviceName: String,
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): ImportPlan {
        val browseId = if (listId.startsWith("VL")) listId else "VL$listId"
        val body = JSONObject().apply {
            put("context", androidClientContext())
            put("browseId", browseId)
        }
        val root = postJson("https://www.youtube.com/youtubei/v1/browse?prettyPrint=false", body, YT_ANDROID_UA)

        var playlistTitle = findPlaylistTitle(root)
        val collected = mutableListOf<ImportTrackSpec>()
        val seenIds = HashSet<String>()

        fun harvest(node: Any?) {
            val renderers = mutableListOf<JSONObject>()
            collectObjectsByKey(node, "playlistVideoRenderer", renderers)
            for (r in renderers) {
                val vid = r.optString("videoId").trim()
                if (vid.length != 11 || !seenIds.add(vid)) continue
                val title = extractYtText(r.opt("title")).ifBlank { "Untitled" }
                val uploader = extractYtText(r.opt("shortBylineText"))
                    .ifBlank { extractYtText(r.opt("longBylineText")) }
                val durSec = r.optString("lengthSeconds").toIntOrNull()
                    ?: parseDurationText(extractYtText(r.opt("lengthText")))
                val thumb = extractBestThumbnail(r.optJSONObject("thumbnail"))
                val cand = ImportTrackCandidate(
                    title = title,
                    uploader = uploader,
                    durationSec = durSec,
                    videoId = vid,
                    thumbnailUrl = thumb
                )
                collected.add(
                    ImportTrackSpec(
                        id = "yt_$vid",
                        title = title,
                        artist = uploader,
                        album = playlistTitle,
                        expectedDurationSec = durSec,
                        candidates = listOf(cand),
                        selectedCandidateIdx = 0,
                        selected = true
                    )
                )
            }
        }

        harvest(root)

        // Follow continuation pages (up to 100 tracks)
        var currentObj: Any? = root
        var pages = 0
        while (collected.size < 100 && pages < 3 && !cancelFlag.get()) {
            val contToken = findContinuationToken(currentObj) ?: break
            pages++
            onProgress(0.35f + pages * 0.18f, "Loaded ${collected.size} tracks (loading more)…")
            val nextBody = JSONObject().apply {
                put("context", androidClientContext())
                put("continuation", contToken)
            }
            val nextRoot = try {
                postJson("https://www.youtube.com/youtubei/v1/browse?prettyPrint=false", nextBody, YT_ANDROID_UA)
            } catch (_: Exception) {
                break
            }
            val before = collected.size
            harvest(nextRoot)
            if (collected.size == before) break
            currentObj = nextRoot
        }

        if (playlistTitle.isBlank() && collected.isNotEmpty()) {
            playlistTitle = "$serviceName Playlist"
        }
        return ImportPlan(sourceName = serviceName, collectionTitle = playlistTitle, tracks = collected)
    }

    private fun resolveSingleYoutubeVideo(videoId: String): ImportTrackSpec {
        val pr = fetchPlayerJson(videoId)
        val details = pr.optJSONObject("videoDetails")
        val title = details?.optString("title")?.trim().orEmpty().ifBlank { "YouTube Track ($videoId)" }
        val author = details?.optString("author")?.trim().orEmpty()
        val durSec = details?.optString("lengthSeconds")?.toIntOrNull() ?: 0
        val thumb = extractBestThumbnail(details?.optJSONObject("thumbnail"))
            .ifBlank { "https://i.ytimg.com/vi/$videoId/hqdefault.jpg" }
        val cand = ImportTrackCandidate(
            title = title,
            uploader = author,
            durationSec = durSec,
            videoId = videoId,
            thumbnailUrl = thumb
        )
        return ImportTrackSpec(
            id = "yt_$videoId",
            title = title,
            artist = author,
            expectedDurationSec = durSec,
            candidates = listOf(cand),
            selectedCandidateIdx = 0,
            selected = true
        )
    }

    private fun searchYoutubeCandidates(
        query: String,
        expectedDurationSec: Int,
        limit: Int
    ): List<ImportTrackCandidate> {
        if (query.isBlank()) return emptyList()
        val root = try {
            val body = JSONObject().apply {
                put("context", webClientContext())
                put("query", query.trim())
            }
            postJson("https://www.youtube.com/youtubei/v1/search?prettyPrint=false", body, WEB_UA)
        } catch (_: Exception) {
            try {
                val body = JSONObject().apply {
                    put("context", androidClientContext())
                    put("query", query.trim())
                }
                postJson("https://www.youtube.com/youtubei/v1/search?prettyPrint=false", body, YT_ANDROID_UA)
            } catch (_: Exception) {
                return emptyList()
            }
        }

        val renderers = mutableListOf<JSONObject>()
        collectObjectsByKey(root, "videoRenderer", renderers)
        if (renderers.isEmpty()) {
            collectObjectsByKey(root, "compactVideoRenderer", renderers)
        }

        val seen = HashSet<String>()
        val scored = mutableListOf<Pair<Double, ImportTrackCandidate>>()
        for ((idx, r) in renderers.withIndex()) {
            val vid = r.optString("videoId").trim()
            if (vid.length != 11 || !seen.add(vid)) continue
            val title = extractYtText(r.opt("title")).trim()
            if (title.isEmpty()) continue
            val uploader = extractYtText(r.opt("ownerText"))
                .ifBlank { extractYtText(r.opt("longBylineText")) }
                .ifBlank { extractYtText(r.opt("shortBylineText")) }
            val durSec = parseDurationText(extractYtText(r.opt("lengthText")))
            val thumb = extractBestThumbnail(r.optJSONObject("thumbnail"))
                .ifBlank { "https://i.ytimg.com/vi/$vid/hqdefault.jpg" }

            var score = idx * 4.0
            if (expectedDurationSec > 10 && durSec > 10) {
                score += abs(durSec - expectedDurationSec).toDouble()
            }
            scored.add(
                score to ImportTrackCandidate(
                    title = title,
                    uploader = uploader,
                    durationSec = durSec,
                    videoId = vid,
                    thumbnailUrl = thumb
                )
            )
            if (scored.size >= limit * 2) break
        }
        return scored.sortedBy { it.first }.take(limit).map { it.second }
    }

    // -------------------------------------------------------------------------
    // Step 2: Download Confirmed Tracks (Audio .m4a or Lossless-Muxed Video .mp4)
    // -------------------------------------------------------------------------
    suspend fun downloadConfirmed(
        context: Context,
        tracks: List<ImportTrackSpec>,
        playlistName: String,
        mode: String, // "audio" or "video"
        videoQuality: String, // "1080", "720", "480"
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): ImportDownloadResult = withContext(Dispatchers.IO) {
        val confirmed = tracks.filter { it.selected && (it.activeCandidate != null || it.directUrl.isNotBlank()) }
        if (confirmed.isEmpty()) {
            return@withContext ImportDownloadResult(
                savedDisplayNames = emptyList(),
                savedPaths = emptyList(),
                playlistName = playlistName,
                isVideo = mode == "video",
                errors = listOf("No confirmed tracks selected.")
            )
        }

        val isVideo = mode == "video"
        val savedNames = mutableListOf<String>()
        val savedPaths = mutableListOf<String>()
        val errors = mutableListOf<String>()
        val total = confirmed.size
        val subFolder = if (playlistName.isNotBlank()) {
            "Trad Downloads/${sanitizeFilename(playlistName)}"
        } else {
            "Trad Downloads"
        }

        for ((idx, tr) in confirmed.withIndex()) {
            if (cancelFlag.get()) {
                return@withContext ImportDownloadResult(
                    savedDisplayNames = savedNames,
                    savedPaths = savedPaths,
                    playlistName = playlistName,
                    isVideo = isVideo,
                    errors = errors,
                    cancelled = true
                )
            }

            val cand = tr.activeCandidate
            val displayBase = sanitizeFilename(
                if (tr.artist.isNotBlank() && !tr.title.contains(tr.artist, ignoreCase = true)) {
                    "${tr.artist} - ${tr.title}"
                } else {
                    tr.title
                }
            )
            val baseFrac = idx.toFloat() / total.coerceAtLeast(1)
            val span = 1f / total.coerceAtLeast(1)
            onProgress(baseFrac, "(${idx + 1}/$total) Resolving stream: ${tr.title}…")

            try {
                if (cand != null && cand.videoId.isNotBlank()) {
                    val savedPath = if (isVideo) {
                        downloadYoutubeVideo(
                            context = context,
                            videoId = cand.videoId,
                            displayNameBase = displayBase,
                            artist = tr.artist.ifBlank { cand.uploader },
                            album = tr.album.ifBlank { playlistName },
                            subFolder = subFolder,
                            maxHeight = videoQuality.toIntOrNull() ?: 720,
                            cancelFlag = cancelFlag
                        ) { frac, msg ->
                            onProgress(baseFrac + frac * span, "(${idx + 1}/$total) $msg")
                        }
                    } else {
                        downloadYoutubeAudio(
                            context = context,
                            videoId = cand.videoId,
                            displayNameBase = displayBase,
                            title = tr.title,
                            artist = tr.artist.ifBlank { cand.uploader },
                            album = tr.album.ifBlank { playlistName },
                            subFolder = subFolder,
                            cancelFlag = cancelFlag
                        ) { frac, msg ->
                            onProgress(baseFrac + frac * span, "(${idx + 1}/$total) $msg")
                        }
                    }
                    savedNames.add(displayBase)
                    if (savedPath.isNotBlank()) savedPaths.add(savedPath)
                } else {
                    val direct = cand?.directUrl?.ifBlank { tr.directUrl } ?: tr.directUrl
                    val savedPath = downloadDirectFile(
                        context = context,
                        url = direct,
                        displayNameBase = displayBase,
                        title = tr.title,
                        artist = tr.artist,
                        album = tr.album.ifBlank { playlistName },
                        subFolder = subFolder,
                        isVideo = isVideo,
                        cancelFlag = cancelFlag
                    ) { frac ->
                        onProgress(baseFrac + frac * span, "(${idx + 1}/$total) Downloading ${tr.title} (${(frac * 100).toInt()}%)…")
                    }
                    savedNames.add(displayBase)
                    if (savedPath.isNotBlank()) savedPaths.add(savedPath)
                }
            } catch (e: CancellationException) {
                return@withContext ImportDownloadResult(
                    savedDisplayNames = savedNames,
                    savedPaths = savedPaths,
                    playlistName = playlistName,
                    isVideo = isVideo,
                    errors = errors,
                    cancelled = true
                )
            } catch (e: Exception) {
                errors.add("${tr.title}: ${e.message ?: "Download failed"}")
            }
        }

        onProgress(1f, "Finished! Saved ${savedNames.size}/$total file(s).")
        ImportDownloadResult(
            savedDisplayNames = savedNames,
            savedPaths = savedPaths,
            playlistName = playlistName,
            isVideo = isVideo,
            errors = errors,
            cancelled = false
        )
    }

    private data class ResolvedStream(
        val url: String,
        val mimeType: String,
        val extension: String,
        val contentLength: Long,
        val userAgent: String,
        val bitrate: Int,
        val height: Int
    )

    private fun fetchPlayerJson(videoId: String): JSONObject {
        val attempts = listOf(
            Triple("ANDROID", androidClientContext(), YT_ANDROID_UA),
            Triple("IOS", iosClientContext(), YT_IOS_UA)
        )
        var lastReason = "Unavailable"
        for ((_, ctx, ua) in attempts) {
            try {
                val body = JSONObject().apply {
                    put("context", ctx)
                    put("videoId", videoId)
                    put("contentCheckOk", true)
                    put("racyCheckOk", true)
                }
                val json = postJson("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", body, ua)
                val status = json.optJSONObject("playabilityStatus")?.optString("status")
                val sd = json.optJSONObject("streamingData")
                if (status == "OK" && sd != null) {
                    json.put("_resolvedUa", ua)
                    return json
                }
                lastReason = json.optJSONObject("playabilityStatus")?.optString("reason") ?: (status ?: "Blocked")
            } catch (e: Exception) {
                lastReason = e.message ?: "Network error"
            }
        }
        throw RuntimeException("Stream unavailable: $lastReason")
    }

    private fun pickStreams(playerJson: JSONObject, wantVideo: Boolean, maxHeight: Int): Pair<ResolvedStream?, ResolvedStream?> {
        val ua = playerJson.optString("_resolvedUa").ifBlank { YT_ANDROID_UA }
        val sd = playerJson.optJSONObject("streamingData") ?: return null to null
        val adaptive = sd.optJSONArray("adaptiveFormats") ?: JSONArray()
        val progressive = sd.optJSONArray("formats") ?: JSONArray()

        val audioStreams = mutableListOf<ResolvedStream>()
        val videoStreams = mutableListOf<ResolvedStream>()

        fun parseArr(arr: JSONArray) {
            for (i in 0 until arr.length()) {
                val f = arr.optJSONObject(i) ?: continue
                val url = f.optString("url").trim()
                if (url.isEmpty()) continue
                val mime = f.optString("mimeType").lowercase()
                val bitrate = f.optInt("bitrate", 0)
                val height = f.optInt("height", 0)
                val len = f.optString("contentLength").toLongOrNull() ?: -1L
                when {
                    mime.startsWith("audio/mp4") -> audioStreams.add(
                        ResolvedStream(url, "audio/mp4", "m4a", len, ua, bitrate, 0)
                    )
                    mime.startsWith("audio/webm") -> audioStreams.add(
                        ResolvedStream(url, "audio/webm", "webm", len, ua, bitrate, 0)
                    )
                    mime.startsWith("video/mp4") && "avc1" in mime -> videoStreams.add(
                        ResolvedStream(url, "video/mp4", "mp4", len, ua, bitrate, height)
                    )
                }
            }
        }

        parseArr(adaptive)
        parseArr(progressive)

        // Prefer highest-bitrate AAC (.m4a) for universal Android/MediaStore compatibility, else Opus (.webm)
        val bestAudio = audioStreams
            .filter { it.extension == "m4a" }
            .maxByOrNull { it.bitrate }
            ?: audioStreams.maxByOrNull { it.bitrate }

        val bestVideo = if (wantVideo) {
            videoStreams
                .filter { it.height in 1..maxHeight }
                .maxWithOrNull(compareBy<ResolvedStream> { it.height }.thenBy { it.bitrate })
                ?: videoStreams.minByOrNull { it.height }
        } else null

        return bestAudio to bestVideo
    }

    private fun downloadYoutubeAudio(
        context: Context,
        videoId: String,
        displayNameBase: String,
        title: String,
        artist: String,
        album: String,
        subFolder: String,
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): String {
        val player = fetchPlayerJson(videoId)
        val (audio, _) = pickStreams(player, wantVideo = false, maxHeight = 0)
        if (audio == null) throw RuntimeException("No downloadable audio stream found.")

        val tmpFile = File(context.cacheDir, "trad_dl_${videoId}.${audio.extension}")
        try {
            downloadStreamChunked(audio.url, audio.userAgent, audio.contentLength, tmpFile, cancelFlag) { frac ->
                onProgress(frac * 0.92f, "Downloading $title (${(frac * 100).toInt()}%)…")
            }
            onProgress(0.95f, "Saving $title to Music…")
            return saveFileToMediaStore(
                context = context,
                sourceFile = tmpFile,
                fileName = "$displayNameBase.${audio.extension}",
                mimeType = audio.mimeType,
                title = title,
                artist = artist,
                album = album,
                subFolder = subFolder,
                isVideo = false
            )
        } finally {
            tmpFile.delete()
        }
    }

    private fun downloadYoutubeVideo(
        context: Context,
        videoId: String,
        displayNameBase: String,
        artist: String,
        album: String,
        subFolder: String,
        maxHeight: Int,
        cancelFlag: AtomicBoolean,
        onProgress: (Float, String) -> Unit
    ): String {
        val player = fetchPlayerJson(videoId)
        val (audio, video) = pickStreams(player, wantVideo = true, maxHeight = maxHeight)
        if (video == null) throw RuntimeException("No downloadable MP4 video stream found.")

        val tmpVideo = File(context.cacheDir, "trad_vid_${videoId}.mp4")
        val tmpAudio = File(context.cacheDir, "trad_aud_${videoId}.m4a")
        val tmpMuxed = File(context.cacheDir, "trad_mux_${videoId}.mp4")

        try {
            downloadStreamChunked(video.url, video.userAgent, video.contentLength, tmpVideo, cancelFlag) { frac ->
                onProgress(frac * 0.65f, "Downloading video ${video.height}p (${(frac * 100).toInt()}%)…")
            }

            val finalSource = if (audio != null && audio.extension == "m4a") {
                downloadStreamChunked(audio.url, audio.userAgent, audio.contentLength, tmpAudio, cancelFlag) { frac ->
                    onProgress(0.65f + frac * 0.20f, "Downloading audio track (${(frac * 100).toInt()}%)…")
                }
                onProgress(0.88f, "Muxing HD MP4…")
                muxVideoAndAudio(tmpVideo, tmpAudio, tmpMuxed)
                tmpMuxed
            } else {
                tmpVideo
            }

            onProgress(0.96f, "Saving video to Movies…")
            return saveFileToMediaStore(
                context = context,
                sourceFile = finalSource,
                fileName = "$displayNameBase.mp4",
                mimeType = "video/mp4",
                title = displayNameBase,
                artist = artist,
                album = album,
                subFolder = subFolder,
                isVideo = true
            )
        } finally {
            tmpVideo.delete()
            tmpAudio.delete()
            tmpMuxed.delete()
        }
    }

    /**
     * Losslessly muxes an MP4 video track + M4A audio track into a single .mp4 using Android MediaMuxer.
     */
    private fun muxVideoAndAudio(videoFile: File, audioFile: File, outFile: File) {
        val vExtractor = MediaExtractor()
        val aExtractor = MediaExtractor()
        var muxer: MediaMuxer? = null
        try {
            vExtractor.setDataSource(videoFile.absolutePath)
            aExtractor.setDataSource(audioFile.absolutePath)

            var vTrackIn = -1
            for (i in 0 until vExtractor.trackCount) {
                val mime = vExtractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME).orEmpty()
                if (mime.startsWith("video/")) {
                    vTrackIn = i
                    break
                }
            }
            var aTrackIn = -1
            for (i in 0 until aExtractor.trackCount) {
                val mime = aExtractor.getTrackFormat(i).getString(MediaFormat.KEY_MIME).orEmpty()
                if (mime.startsWith("audio/")) {
                    aTrackIn = i
                    break
                }
            }
            if (vTrackIn < 0 || aTrackIn < 0) {
                videoFile.copyTo(outFile, overwrite = true)
                return
            }

            vExtractor.selectTrack(vTrackIn)
            aExtractor.selectTrack(aTrackIn)

            muxer = MediaMuxer(outFile.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            val vTrackOut = muxer.addTrack(vExtractor.getTrackFormat(vTrackIn))
            val aTrackOut = muxer.addTrack(aExtractor.getTrackFormat(aTrackIn))
            muxer.start()

            val buffer = ByteBuffer.allocate(512 * 1024)
            val info = MediaCodec.BufferInfo()

            fun copyTrack(ext: MediaExtractor, outTrack: Int) {
                while (true) {
                    val sampleSize = ext.readSampleData(buffer, 0)
                    if (sampleSize < 0) break
                    info.offset = 0
                    info.size = sampleSize
                    info.presentationTimeUs = ext.sampleTime.coerceAtLeast(0L)
                    info.flags = ext.sampleFlags
                    muxer.writeSampleData(outTrack, buffer, info)
                    ext.advance()
                }
            }

            copyTrack(vExtractor, vTrackOut)
            copyTrack(aExtractor, aTrackOut)
        } finally {
            try { muxer?.stop() } catch (_: Exception) {}
            try { muxer?.release() } catch (_: Exception) {}
            vExtractor.release()
            aExtractor.release()
        }
    }

    private fun downloadDirectFile(
        context: Context,
        url: String,
        displayNameBase: String,
        title: String,
        artist: String,
        album: String,
        subFolder: String,
        isVideo: Boolean,
        cancelFlag: AtomicBoolean,
        onProgress: (Float) -> Unit
    ): String {
        val ext = Uri.parse(url).lastPathSegment
            ?.substringBefore("?")
            ?.substringAfterLast(".", "")
            ?.lowercase()
            ?.takeIf { it in setOf("mp3", "m4a", "flac", "ogg", "opus", "wav", "aac", "mp4", "mkv", "webm") }
            ?: if (isVideo) "mp4" else "mp3"
        val mime = when (ext) {
            "mp3" -> "audio/mpeg"
            "m4a", "aac" -> "audio/mp4"
            "flac" -> "audio/flac"
            "ogg", "opus" -> "audio/ogg"
            "wav" -> "audio/wav"
            "mp4" -> "video/mp4"
            "mkv" -> "video/x-matroska"
            "webm" -> if (isVideo) "video/webm" else "audio/webm"
            else -> if (isVideo) "video/mp4" else "audio/mpeg"
        }

        val tmpFile = File(context.cacheDir, "trad_direct_${url.hashCode()}.$ext")
        try {
            downloadStreamChunked(url, WEB_UA, -1L, tmpFile, cancelFlag, onProgress)
            return saveFileToMediaStore(
                context = context,
                sourceFile = tmpFile,
                fileName = "$displayNameBase.$ext",
                mimeType = mime,
                title = title,
                artist = artist,
                album = album,
                subFolder = subFolder,
                isVideo = isVideo
            )
        } finally {
            tmpFile.delete()
        }
    }

    /**
     * Downloads a media stream reliably using 2MB Range chunks when contentLength is known
     * (prevents YouTube bandwidth throttling & handles flaky mobile networks cleanly).
     */
    private fun downloadStreamChunked(
        urlStr: String,
        userAgent: String,
        knownLength: Long,
        destFile: File,
        cancelFlag: AtomicBoolean,
        onProgress: (Float) -> Unit
    ) {
        destFile.parentFile?.mkdirs()
        FileOutputStream(destFile).use { fos ->
            if (knownLength > 0L) {
                val chunkSize = 2L * 1024L * 1024L
                var offset = 0L
                val buf = ByteArray(32 * 1024)
                while (offset < knownLength) {
                    if (cancelFlag.get()) throw CancellationException("Cancelled by user")
                    val end = (offset + chunkSize - 1).coerceAtMost(knownLength - 1)
                    val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                        connectTimeout = 15000
                        readTimeout = 25000
                        setRequestProperty("User-Agent", userAgent)
                        setRequestProperty("Range", "bytes=$offset-$end")
                    }
                    try {
                        val code = conn.responseCode
                        if (code !in 200..299) {
                            throw RuntimeException("HTTP $code while downloading media")
                        }
                        BufferedInputStream(conn.inputStream).use { ins ->
                            while (true) {
                                if (cancelFlag.get()) throw CancellationException("Cancelled by user")
                                val read = ins.read(buf)
                                if (read <= 0) break
                                fos.write(buf, 0, read)
                                offset += read
                                onProgress((offset.toFloat() / knownLength.toFloat()).coerceIn(0f, 1f))
                            }
                        }
                    } finally {
                        conn.disconnect()
                    }
                }
            } else {
                val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 15000
                    readTimeout = 30000
                    setRequestProperty("User-Agent", userAgent)
                }
                try {
                    val code = conn.responseCode
                    if (code !in 200..299) {
                        throw RuntimeException("HTTP $code while downloading media")
                    }
                    val total = conn.contentLengthLong
                    var done = 0L
                    val buf = ByteArray(32 * 1024)
                    BufferedInputStream(conn.inputStream).use { ins ->
                        while (true) {
                            if (cancelFlag.get()) throw CancellationException("Cancelled by user")
                            val read = ins.read(buf)
                            if (read <= 0) break
                            fos.write(buf, 0, read)
                            done += read
                            if (total > 0L) {
                                onProgress((done.toFloat() / total.toFloat()).coerceIn(0f, 1f))
                            }
                        }
                    }
                    onProgress(1f)
                } finally {
                    conn.disconnect()
                }
            }
        }
        if (!destFile.exists() || destFile.length() < 1024L) {
            throw RuntimeException("Downloaded file was empty or truncated.")
        }
    }

    /**
     * Saves downloaded audio/video into Android's public Music/ or Movies/ via MediaStore
     * (works seamlessly on Android 10+ Scoped Storage without extra permissions!).
     */
    private fun saveFileToMediaStore(
        context: Context,
        sourceFile: File,
        fileName: String,
        mimeType: String,
        title: String,
        artist: String,
        album: String,
        subFolder: String,
        isVideo: Boolean
    ): String {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val resolver = context.contentResolver
            val collection = if (isVideo) {
                MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            } else {
                MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)
            }
            val relPath = if (isVideo) {
                "${Environment.DIRECTORY_MOVIES}/$subFolder"
            } else {
                "${Environment.DIRECTORY_MUSIC}/$subFolder"
            }

            val values = ContentValues().apply {
                put(MediaStore.MediaColumns.DISPLAY_NAME, fileName)
                put(MediaStore.MediaColumns.MIME_TYPE, mimeType)
                put(MediaStore.MediaColumns.RELATIVE_PATH, relPath)
                put(MediaStore.MediaColumns.IS_PENDING, 1)
                if (!isVideo) {
                    put(MediaStore.Audio.Media.TITLE, title.ifBlank { fileName.substringBeforeLast(".") })
                    if (artist.isNotBlank()) put(MediaStore.Audio.Media.ARTIST, artist)
                    if (album.isNotBlank()) put(MediaStore.Audio.Media.ALBUM, album)
                    put(MediaStore.Audio.Media.IS_MUSIC, 1)
                } else {
                    put(MediaStore.Video.Media.TITLE, title.ifBlank { fileName.substringBeforeLast(".") })
                }
            }

            val itemUri = resolver.insert(collection, values)
                ?: throw RuntimeException("Could not create MediaStore entry for $fileName")
            try {
                resolver.openOutputStream(itemUri)?.use { out: OutputStream ->
                    FileInputStream(sourceFile).use { ins ->
                        ins.copyTo(out, bufferSize = 64 * 1024)
                    }
                } ?: throw RuntimeException("Could not write to MediaStore output stream")

                val doneValues = ContentValues().apply {
                    put(MediaStore.MediaColumns.IS_PENDING, 0)
                }
                resolver.update(itemUri, doneValues, null, null)
                return itemUri.toString()
            } catch (e: Exception) {
                try { resolver.delete(itemUri, null, null) } catch (_: Exception) {}
                throw e
            }
        } else {
            val baseDir = context.getExternalFilesDir(
                if (isVideo) Environment.DIRECTORY_MOVIES else Environment.DIRECTORY_MUSIC
            ) ?: context.filesDir
            val dir = File(baseDir, subFolder).apply { mkdirs() }
            val outFile = File(dir, fileName)
            sourceFile.copyTo(outFile, overwrite = true)
            MediaScannerConnection.scanFile(context, arrayOf(outFile.absolutePath), arrayOf(mimeType), null)
            return outFile.absolutePath
        }
    }

    // -------------------------------------------------------------------------
    // HTTP & JSON Helpers
    // -------------------------------------------------------------------------
    private fun httpGetText(urlStr: String, userAgent: String): String {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            connectTimeout = 12000
            readTimeout = 15000
            instanceFollowRedirects = true
            setRequestProperty("User-Agent", userAgent)
            setRequestProperty("Accept-Language", "en-US,en;q=0.9")
        }
        return try {
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val body = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) throw RuntimeException("HTTP $code")
            body
        } finally {
            conn.disconnect()
        }
    }

    private fun postJson(urlStr: String, body: JSONObject, userAgent: String): JSONObject {
        val conn = (URL(urlStr).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            doOutput = true
            connectTimeout = 12000
            readTimeout = 18000
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            setRequestProperty("User-Agent", userAgent)
            setRequestProperty("Accept-Language", "en-US,en;q=0.9")
        }
        return try {
            conn.outputStream.use { it.write(body.toString().toByteArray(Charsets.UTF_8)) }
            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val txt = stream?.bufferedReader()?.use { it.readText() }.orEmpty()
            if (code !in 200..299) throw RuntimeException("HTTP $code")
            JSONObject(txt)
        } finally {
            conn.disconnect()
        }
    }

    private fun collectObjectsByKey(node: Any?, targetKey: String, out: MutableList<JSONObject>) {
        when (node) {
            is JSONObject -> {
                if (node.has(targetKey)) {
                    node.optJSONObject(targetKey)?.let { out.add(it) }
                }
                val it = node.keys()
                while (it.hasNext()) {
                    val k = it.next()
                    if (k != targetKey) collectObjectsByKey(node.opt(k), targetKey, out)
                }
            }
            is JSONArray -> {
                for (i in 0 until node.length()) {
                    collectObjectsByKey(node.opt(i), targetKey, out)
                }
            }
        }
    }

    private fun findPlaylistTitle(root: JSONObject): String {
        val pageHeaders = mutableListOf<JSONObject>()
        collectObjectsByKey(root, "pageHeaderViewModel", pageHeaders)
        for (h in pageHeaders) {
            val t = h.optJSONObject("title")?.optJSONObject("dynamicTextViewModel")
                ?.optJSONObject("text")?.optString("content")?.trim().orEmpty()
            if (t.isNotEmpty()) return t
        }
        val plHeaders = mutableListOf<JSONObject>()
        collectObjectsByKey(root, "playlistHeaderRenderer", plHeaders)
        for (h in plHeaders) {
            val t = extractYtText(h.opt("title")).trim()
            if (t.isNotEmpty()) return t
        }
        val metas = mutableListOf<JSONObject>()
        collectObjectsByKey(root, "playlistMetadataRenderer", metas)
        for (m in metas) {
            val t = m.optString("title").trim()
            if (t.isNotEmpty()) return t
        }
        return ""
    }

    private fun findContinuationToken(node: Any?): String? {
        val cmds = mutableListOf<JSONObject>()
        collectObjectsByKey(node, "continuationCommand", cmds)
        for (c in cmds) {
            val tok = c.optString("token").trim()
            if (tok.isNotEmpty()) return tok
        }
        return null
    }

    private fun extractYtText(raw: Any?): String {
        if (raw == null) return ""
        if (raw is String) return raw
        if (raw is JSONObject) {
            val simple = raw.optString("simpleText")
            if (simple.isNotEmpty()) return simple
            val runs = raw.optJSONArray("runs")
            if (runs != null) {
                val sb = StringBuilder()
                for (i in 0 until runs.length()) {
                    sb.append(runs.optJSONObject(i)?.optString("text").orEmpty())
                }
                return sb.toString()
            }
        }
        return ""
    }

    private fun extractBestThumbnail(thumbObj: JSONObject?): String {
        val arr = thumbObj?.optJSONArray("thumbnails") ?: return ""
        if (arr.length() == 0) return ""
        return arr.optJSONObject(arr.length() - 1)?.optString("url").orEmpty()
    }

    private fun parseDurationText(txt: String): Int {
        val parts = txt.trim().split(":").mapNotNull { it.toIntOrNull() }
        return when (parts.size) {
            2 -> parts[0] * 60 + parts[1]
            3 -> parts[0] * 3600 + parts[1] * 60 + parts[2]
            else -> 0
        }
    }

    private fun htmlUnescape(s: String): String = s
        .replace("&amp;", "&")
        .replace("&quot;", "\"")
        .replace("&#39;", "'")
        .replace("&apos;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
}
