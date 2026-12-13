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
    val coverStyle: String = "rounded", // "rounded" | "vinyl"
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
            tagline = "Signature adaptive dark prism with cover-tinted glow",
            isDark = true,
            baseBg = Color(0xFF0E1118),
            surfaceBg = Color(0xFF171C27),
            defaultAccent = Color(0xFF00E0C6),
            defaultSecondary = Color(0xFF6366F1),
            textPrimary = Color(0xFFF3F6FC),
            textMuted = Color(0xFF94A3B8)
        ),
        TradThemeSpec(
            id = "chameleon_light",
            name = "Chameleon Light",
            tagline = "Daytime clean frosted glass tinted by album art",
            isDark = false,
            baseBg = Color(0xFFF4F6FA),
            surfaceBg = Color(0xFFFFFFFF),
            defaultAccent = Color(0xFF0284C7),
            defaultSecondary = Color(0xFF6366F1),
            textPrimary = Color(0xFF111827),
            textMuted = Color(0xFF64748B)
        ),
        TradThemeSpec(
            id = "vinyl_classic",
            name = "Vinyl Classic",
            tagline = "Spinning analog vinyl disc with orbital progress ring",
            isDark = true,
            baseBg = Color(0xFF12100E),
            surfaceBg = Color(0xFF1E1A17),
            defaultAccent = Color(0xFFF59E0B),
            defaultSecondary = Color(0xFFD97706),
            textPrimary = Color(0xFFFAF5EE),
            textMuted = Color(0xFFA8A29E),
            coverStyle = "vinyl"
        ),
        TradThemeSpec(
            id = "redline",
            name = "Redline",
            tagline = "Pure OLED midnight black with crimson performance trim",
            isDark = true,
            baseBg = Color(0xFF050507),
            surfaceBg = Color(0xFF121216),
            defaultAccent = Color(0xFFFF2E55),
            defaultSecondary = Color(0xFFFF6B35),
            textPrimary = Color(0xFFF8FAFC),
            textMuted = Color(0xFF9CA3AF)
        ),
        TradThemeSpec(
            id = "material_you",
            name = "Material You",
            tagline = "Dynamic pastel tonal surfaces inspired by Android 15",
            isDark = true,
            baseBg = Color(0xFF141218),
            surfaceBg = Color(0xFF211F26),
            defaultAccent = Color(0xFFD0BCFF),
            defaultSecondary = Color(0xFFCCC2DC),
            textPrimary = Color(0xFFE6E0E9),
            textMuted = Color(0xFFCAC4D0),
            cardRadiusDp = 22
        ),
        TradThemeSpec(
            id = "flat_minimal",
            name = "Flat Minimal",
            tagline = "Zero-distraction obsidian capsule layout",
            isDark = true,
            baseBg = Color(0xFF09090B),
            surfaceBg = Color(0xFF141417),
            defaultAccent = Color(0xFF22C55E),
            defaultSecondary = Color(0xFF10B981),
            textPrimary = Color(0xFFFAFAFA),
            textMuted = Color(0xFFA1A1AA),
            ambientGradient = false,
            cardRadiusDp = 12
        ),
        TradThemeSpec(
            id = "glass_ambient",
            name = "Glass Ambient",
            tagline = "Translucent deep sapphire glassmorphism",
            isDark = true,
            baseBg = Color(0xFF0A1120),
            surfaceBg = Color(0xFF142138),
            defaultAccent = Color(0xFF38BDF8),
            defaultSecondary = Color(0xFFA855F7),
            textPrimary = Color(0xFFF0F9FF),
            textMuted = Color(0xFF93C5FD),
            cardRadiusDp = 20
        ),
        TradThemeSpec(
            id = "retro_deck",
            name = "Retro Deck",
            tagline = "Warm vintage hi-fi receiver with phosphor mint glow",
            isDark = true,
            baseBg = Color(0xFF111615),
            surfaceBg = Color(0xFF1A2321),
            defaultAccent = Color(0xFF34D399),
            defaultSecondary = Color(0xFFFBBF24),
            textPrimary = Color(0xFFECFDF5),
            textMuted = Color(0xFF6EE7B7),
            cardRadiusDp = 10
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

        if (chameleonEnabled && coverColors != null) {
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
            val tint = if (spec.isDark) 0.14f else 0.08f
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
