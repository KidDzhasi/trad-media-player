package io.trad.mediaplayer.core

import android.graphics.BitmapFactory
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import java.io.File
import java.util.Calendar
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.pow

data class TradThemeSpec(
    val id: String,
    val name: String,
    val tagline: String,
    val isDark: Boolean,
    val baseBg: Color,
    val surfaceBg: Color,
    val defaultAccent: Color,
    val defaultSecondary: Color,
    val textPrimary: Color,
    val textMuted: Color,
    val coverStyle: String = "rounded",   // rounded | soft_elevated | vinyl | sharp_oled | squircle | capsule | glass_float | deck
    val seekbarStyle: String = "waveform",// waveform | needle | laser | wavy | hairline | glow_pill | led_segments
    val spectrumStyle: String = "bars",   // bars | analog | spikes | pills | ticks | ribbon | led_vu
    val playerLayout: String = "classic", // classic | light_float | turntable | oled_redline | material_pill | capsule | glass_float | retro_deck
    val ambientGradient: Boolean = true,
    val cardRadiusDp: Int = 16
)

data class ResolvedTradPalette(
    val spec: TradThemeSpec,
    val bg: Color,
    val surface: Color,
    val accent: Color,
    val secondary: Color,
    val textPrimary: Color,
    val textMuted: Color
) {
    fun toColorScheme(): ColorScheme {
        return if (spec.isDark) {
            darkColorScheme(
                primary = accent,
                onPrimary = Color(0xFF0A0D12),
                secondary = secondary,
                onSecondary = Color.White,
                background = bg,
                onBackground = textPrimary,
                surface = surface,
                onSurface = textPrimary,
                surfaceVariant = surface,
                onSurfaceVariant = textMuted
            )
        } else {
            lightColorScheme(
                primary = accent,
                onPrimary = Color.White,
                secondary = secondary,
                onSecondary = Color.White,
                background = bg,
                onBackground = textPrimary,
                surface = surface,
                onSurface = textPrimary,
                surfaceVariant = surface,
                onSurfaceVariant = textMuted
            )
        }
    }
}

object TradThemes {
    val all: List<TradThemeSpec> = listOf(
        TradThemeSpec(
            id = "chameleon_dark",
            name = "Chameleon Dark",
            tagline = "Adaptive obsidian aurora with waveform & glowing play orb",
            isDark = true,
            baseBg = Color(0xFF0E1118),
            surfaceBg = Color(0xFF171C27),
            defaultAccent = Color(0xFF00E0C6),
            defaultSecondary = Color(0xFF6366F1),
            textPrimary = Color(0xFFF3F6FC),
            textMuted = Color(0xFF94A3B8),
            coverStyle = "rounded",
            seekbarStyle = "waveform",
            spectrumStyle = "bars",
            playerLayout = "classic"
        ),
        TradThemeSpec(
            id = "chameleon_light",
            name = "Chameleon Light",
            tagline = "Daytime porcelain glass cards & elevated player console",
            isDark = false,
            baseBg = Color(0xFFF2F5FA),
            surfaceBg = Color(0xFFFFFFFF),
            defaultAccent = Color(0xFF0284C7),
            defaultSecondary = Color(0xFF6366F1),
            textPrimary = Color(0xFF111827),
            textMuted = Color(0xFF64748B),
            coverStyle = "soft_elevated",
            seekbarStyle = "waveform",
            spectrumStyle = "bars",
            playerLayout = "light_float",
            cardRadiusDp = 18
        ),
        TradThemeSpec(
            id = "vinyl_classic",
            name = "Vinyl Classic",
            tagline = "Spinning vinyl platter, tonearm, orbital ring & gold deck",
            isDark = true,
            baseBg = Color(0xFF12100E),
            surfaceBg = Color(0xFF1E1A17),
            defaultAccent = Color(0xFFF59E0B),
            defaultSecondary = Color(0xFFD97706),
            textPrimary = Color(0xFFFAF5EE),
            textMuted = Color(0xFFA8A29E),
            coverStyle = "vinyl",
            seekbarStyle = "needle",
            spectrumStyle = "analog",
            playerLayout = "turntable",
            cardRadiusDp = 14
        ),
        TradThemeSpec(
            id = "redline",
            name = "Redline",
            tagline = "Pitch-black OLED cockpit, angular brackets & laser seekbar",
            isDark = true,
            baseBg = Color(0xFF020204),
            surfaceBg = Color(0xFF0E0E13),
            defaultAccent = Color(0xFFFF2E55),
            defaultSecondary = Color(0xFFFF6B35),
            textPrimary = Color(0xFFF8FAFC),
            textMuted = Color(0xFF9CA3AF),
            coverStyle = "sharp_oled",
            seekbarStyle = "laser",
            spectrumStyle = "spikes",
            playerLayout = "oled_redline",
            ambientGradient = false,
            cardRadiusDp = 6
        ),
        TradThemeSpec(
            id = "material_you",
            name = "Material You",
            tagline = "Expressive squircle play, wavy seekbar & plush tonal pills",
            isDark = true,
            baseBg = Color(0xFF141218),
            surfaceBg = Color(0xFF211F26),
            defaultAccent = Color(0xFFD0BCFF),
            defaultSecondary = Color(0xFFCCC2DC),
            textPrimary = Color(0xFFE6E0E9),
            textMuted = Color(0xFFCAC4D0),
            coverStyle = "squircle",
            seekbarStyle = "wavy",
            spectrumStyle = "pills",
            playerLayout = "material_pill",
            cardRadiusDp = 26
        ),
        TradThemeSpec(
            id = "flat_minimal",
            name = "Flat Minimal",
            tagline = "Monochrome stark canvas with floating obsidian capsule deck",
            isDark = false,
            baseBg = Color(0xFFFAFAFC),
            surfaceBg = Color(0xFFFFFFFF),
            defaultAccent = Color(0xFF10B981),
            defaultSecondary = Color(0xFF0EA5E9),
            textPrimary = Color(0xFF0F1218),
            textMuted = Color(0xFF606876),
            coverStyle = "capsule",
            seekbarStyle = "hairline",
            spectrumStyle = "ticks",
            playerLayout = "capsule",
            ambientGradient = false,
            cardRadiusDp = 10
        ),
        TradThemeSpec(
            id = "glass_ambient",
            name = "Glass Ambient",
            tagline = "Frosted translucent glass panes, ribbon wave & glow pill",
            isDark = true,
            baseBg = Color(0xFF0A1120),
            surfaceBg = Color(0xFF142138),
            defaultAccent = Color(0xFF38BDF8),
            defaultSecondary = Color(0xFFA855F7),
            textPrimary = Color(0xFFF0F9FF),
            textMuted = Color(0xFF93C5FD),
            coverStyle = "glass_float",
            seekbarStyle = "glow_pill",
            spectrumStyle = "ribbon",
            playerLayout = "glass_float",
            cardRadiusDp = 22
        ),
        TradThemeSpec(
            id = "retro_deck",
            name = "Retro Deck",
            tagline = "Brushed steel hi-fi deck, hardware keys & LED brick meters",
            isDark = false,
            baseBg = Color(0xFFCFD5DE),
            surfaceBg = Color(0xFFE4E8EE),
            defaultAccent = Color(0xFFD97706),
            defaultSecondary = Color(0xFF0D9488),
            textPrimary = Color(0xFF14181E),
            textMuted = Color(0xFF4A5362),
            coverStyle = "deck",
            seekbarStyle = "led_segments",
            spectrumStyle = "led_vu",
            playerLayout = "retro_deck",
            ambientGradient = false,
            cardRadiusDp = 6
        )
    )

    private val coverColorCache = HashMap<String, Pair<Color, Color>?>()

    fun byId(id: String): TradThemeSpec = all.firstOrNull { it.id == id } ?: all.first()

    fun resolveActiveId(
        themeId: String,
        autoDayNight: Boolean,
        dayThemeId: String = "chameleon_light",
        nightThemeId: String = "chameleon_dark",
        hourOverride: Int? = null
    ): String {
        if (autoDayNight) {
            val hour = hourOverride ?: Calendar.getInstance().get(Calendar.HOUR_OF_DAY)
            return if (hour in 7..18) byId(dayThemeId).id else byId(nightThemeId).id
        }
        return byId(themeId).id
    }

    private fun ensureReadable(argb: Int, isDark: Boolean): Color {
        val hsv = FloatArray(3)
        android.graphics.Color.colorToHSV(argb, hsv)
        hsv[1] = hsv[1].coerceIn(0.45f, 0.90f)
        hsv[2] = if (isDark) hsv[2].coerceIn(0.74f, 0.98f) else hsv[2].coerceIn(0.42f, 0.74f)
        return Color(android.graphics.Color.HSVToColor(hsv))
    }

    fun buildPalette(
        themeId: String,
        coverColors: Pair<Color, Color>?,
        chameleonEnabled: Boolean
    ): ResolvedTradPalette {
        val spec = byId(themeId)
        var accent = spec.defaultAccent
        var secondary = spec.defaultSecondary
        var bg = spec.baseBg
        var surface = spec.surfaceBg

        if (chameleonEnabled && coverColors != null && spec.playerLayout !in listOf("oled_redline", "retro_deck")) {
            val aInt = android.graphics.Color.rgb(
                (coverColors.first.red * 255).toInt(),
                (coverColors.first.green * 255).toInt(),
                (coverColors.first.blue * 255).toInt()
            )
            val sInt = android.graphics.Color.rgb(
                (coverColors.second.red * 255).toInt(),
                (coverColors.second.green * 255).toInt(),
                (coverColors.second.blue * 255).toInt()
            )
            accent = ensureReadable(aInt, spec.isDark)
            secondary = ensureReadable(sInt, spec.isDark)
            val tint = if (spec.isDark) 0.14f else 0.07f
            bg = lerp(spec.baseBg, accent, tint)
            surface = lerp(spec.surfaceBg, accent, tint * 0.85f)
        }

        return ResolvedTradPalette(
            spec = spec,
            bg = bg,
            surface = surface,
            accent = accent,
            secondary = secondary,
            textPrimary = spec.textPrimary,
            textMuted = spec.textMuted
        )
    }

    fun extractCoverColors(path: String?): Pair<Color, Color>? {
        if (path.isNullOrBlank()) return null
        if (coverColorCache.containsKey(path)) return coverColorCache[path]
        return try {
            val f = File(path)
            if (!f.exists()) return null
            val opts = BitmapFactory.Options().apply { inSampleSize = 8 }
            val bmp = BitmapFactory.decodeFile(path, opts) ?: return null
            val buckets = HashMap<Int, IntArray>()
            val w = bmp.width
            val h = bmp.height
            val stepX = max(1, w / 24)
            val stepY = max(1, h / 24)
            var samples = 0
            for (y in 0 until h step stepY) {
                for (x in 0 until w step stepX) {
                    val px = bmp.getPixel(x, y)
                    val r = android.graphics.Color.red(px)
                    val g = android.graphics.Color.green(px)
                    val b = android.graphics.Color.blue(px)
                    val key = ((r shr 5) shl 6) or ((g shr 5) shl 3) or (b shr 5)
                    val arr = buckets.getOrPut(key) { IntArray(4) }
                    arr[0] += 1; arr[1] += r; arr[2] += g; arr[3] += b
                    samples++
                }
            }
            bmp.recycle()
            if (buckets.isEmpty()) return null
            val hsv = FloatArray(3)
            val scored = buckets.values.map { v ->
                val c = v[0].coerceAtLeast(1)
                val argb = android.graphics.Color.rgb(v[1] / c, v[2] / c, v[3] / c)
                android.graphics.Color.colorToHSV(argb, hsv)
                val vib = hsv[1].toDouble().pow(1.35) * (1.0 - abs(hsv[2] - 0.62))
                val score = vib * 0.72 + (c.toDouble() / max(1, samples)) * 0.28
                score to Color(argb)
            }.sortedByDescending { it.first }

            val primary = scored.first().second
            val secondary = if (scored.size > 1) scored[1].second else primary
            val pair = primary to secondary
            coverColorCache[path] = pair
            pair
        } catch (_: Exception) {
            null
        }
    }
}
