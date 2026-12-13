package io.trad.mediaplayer.core

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import kotlin.math.abs

object TradLyricsService {
    private val lrcTimeRegex = Regex("""\[(\d{1,2}):(\d{2})(?:\.(\d{1,3}))?]""")

    fun parseLrc(raw: String): List<LyricLine> {
        val synced = mutableListOf<LyricLine>()
        val plain = mutableListOf<LyricLine>()
        for (rawLine in raw.lines()) {
            val line = rawLine.trim()
            if (line.isEmpty()) continue
            val matches = lrcTimeRegex.findAll(line).toList()
            if (matches.isNotEmpty()) {
                val text = line.replace(lrcTimeRegex, "").trim().ifEmpty { "♪" }
                for (m in matches) {
                    val mins = m.groupValues[1].toIntOrNull() ?: 0
                    val secs = m.groupValues[2].toIntOrNull() ?: 0
                    val fracStr = m.groupValues[3]
                    val frac = when (fracStr.length) {
                        3 -> (fracStr.toIntOrNull() ?: 0) / 1000.0
                        2 -> (fracStr.toIntOrNull() ?: 0) / 100.0
                        1 -> (fracStr.toIntOrNull() ?: 0) / 10.0
                        else -> 0.0
                    }
                    synced.add(LyricLine(mins * 60.0 + secs + frac, text))
                }
            } else if (!line.startsWith("[")) {
                plain.add(LyricLine(null, line))
            }
        }
        return if (synced.isNotEmpty()) synced.sortedBy { it.timeSec ?: 0.0 } else plain
    }

    fun activeIndex(lines: List<LyricLine>, posSec: Double, offsetSec: Double = 0.0): Int {
        if (lines.isEmpty() || lines.first().timeSec == null) return -1
        val eff = posSec + offsetSec
        var idx = -1
        for (i in lines.indices) {
            val t = lines[i].timeSec ?: continue
            if (t <= eff) idx = i else break
        }
        return idx
    }

    private fun cleanQuery(s: String): String {
        return s
            .replace(Regex("""\s*-\s*Topic$""", RegexOption.IGNORE_CASE), "")
            .replace(Regex("""\((?:official|lyric|audio|video|hd|4k|visualizer|remastered).*?\)""", RegexOption.IGNORE_CASE), "")
            .replace(Regex("""\[(?:official|lyric|audio|video|hd|4k).*?]""", RegexOption.IGNORE_CASE), "")
            .replace(Regex("""\s+"""), " ")
            .trim()
    }

    fun loadLocal(mediaPath: String): LyricsResult? {
        if (mediaPath.isBlank()) return null
        return try {
            val dot = mediaPath.lastIndexOf('.')
            if (dot <= 0) return null
            val f = File("${mediaPath.substring(0, dot)}.lrc")
            if (!f.exists()) return null
            val raw = f.readText()
            val lines = parseLrc(raw)
            if (lines.isEmpty()) null
            else LyricsResult(lines, raw, "Local .lrc", lines.first().timeSec != null)
        } catch (_: Exception) {
            null
        }
    }

    fun findOnline(title: String, artist: String, durationMs: Long): LyricsResult? {
        val cleanTitle = cleanQuery(title)
        val cleanArtist = cleanQuery(artist)
        if (cleanTitle.isBlank()) return null

        // 1. LRCLIB (Synced LRC)
        try {
            val encTitle = URLEncoder.encode(cleanTitle, "UTF-8")
            val query = if (cleanArtist.isNotBlank() && !cleanArtist.equals("unknown artist", true)) {
                "track_name=$encTitle&artist_name=${URLEncoder.encode(cleanArtist, "UTF-8")}"
            } else {
                "track_name=$encTitle"
            }
            val conn = (URL("https://lrclib.net/api/search?$query").openConnection() as HttpURLConnection).apply {
                connectTimeout = 7000
                readTimeout = 7000
                setRequestProperty("User-Agent", "TradMediaPlayerAndroid/1.0")
            }
            if (conn.responseCode == 200) {
                val arr = JSONArray(conn.inputStream.bufferedReader().readText())
                var bestObj: JSONObject? = null
                var bestScore = -1e9
                val durSec = durationMs / 1000.0
                for (i in 0 until arr.length()) {
                    val obj = arr.optJSONObject(i) ?: continue
                    val synced = obj.optString("syncedLyrics", "").trim()
                    val plain = obj.optString("plainLyrics", "").trim()
                    if (synced.isEmpty() && plain.isEmpty()) continue
                    var score = if (synced.isNotEmpty()) 100.0 else 20.0
                    val itemDur = obj.optDouble("duration", 0.0)
                    if (durSec > 10.0 && itemDur > 10.0) {
                        score -= abs(durSec - itemDur) * 0.8
                    }
                    if (score > bestScore) {
                        bestScore = score
                        bestObj = obj
                    }
                }
                bestObj?.let { best ->
                    val synced = best.optString("syncedLyrics", "").trim()
                    val plain = best.optString("plainLyrics", "").trim()
                    val raw = synced.ifEmpty { plain }
                    val lines = parseLrc(raw)
                    if (lines.isNotEmpty()) {
                        return LyricsResult(lines, raw, if (synced.isNotEmpty()) "LRCLIB (Synced)" else "LRCLIB", synced.isNotEmpty())
                    }
                }
            }
        } catch (_: Exception) {
        }

        // 2. Fallback: Lyrics.ovh
        if (cleanArtist.isNotBlank() && !cleanArtist.equals("unknown artist", true)) {
            try {
                val encA = URLEncoder.encode(cleanArtist, "UTF-8").replace("+", "%20")
                val encT = URLEncoder.encode(cleanTitle, "UTF-8").replace("+", "%20")
                val conn = (URL("https://api.lyrics.ovh/v1/$encA/$encT").openConnection() as HttpURLConnection).apply {
                    connectTimeout = 6000
                    readTimeout = 6000
                }
                if (conn.responseCode == 200) {
                    val obj = JSONObject(conn.inputStream.bufferedReader().readText())
                    val raw = obj.optString("lyrics", "").trim()
                    if (raw.isNotEmpty()) {
                        val lines = parseLrc(raw)
                        return LyricsResult(lines, raw, "Lyrics.ovh", false)
                    }
                }
            } catch (_: Exception) {
            }
        }

        return null
    }
}
