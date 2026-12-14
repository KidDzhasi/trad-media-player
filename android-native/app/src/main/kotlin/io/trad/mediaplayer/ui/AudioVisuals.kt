package io.trad.mediaplayer.ui

import android.graphics.BitmapFactory
import android.util.LruCache
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode as AnimRepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.MusicNote
import androidx.compose.material3.Icon
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import io.trad.mediaplayer.core.ResolvedTradPalette
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File
import kotlin.math.max
import kotlin.math.roundToInt
import kotlin.math.sin

private val bitmapCache = object : LruCache<String, ImageBitmap>(64) {}

@Composable
fun rememberDiskImage(path: String?): ImageBitmap? {
    var bmp by remember(path) { mutableStateOf(path?.let { bitmapCache.get(it) }) }
    LaunchedEffect(path) {
        if (path.isNullOrBlank()) {
            bmp = null
            return@LaunchedEffect
        }
        val cached = bitmapCache.get(path)
        if (cached != null) {
            bmp = cached
            return@LaunchedEffect
        }
        val loaded = withContext(Dispatchers.IO) {
            try {
                val f = File(path)
                if (f.exists()) BitmapFactory.decodeFile(path)?.asImageBitmap() else null
            } catch (_: Exception) {
                null
            }
        }
        if (loaded != null) {
            bitmapCache.put(path, loaded)
            bmp = loaded
        }
    }
    return bmp
}

@Composable
fun TradCoverArt(
    coverPath: String?,
    palette: ResolvedTradPalette,
    size: Dp,
    isPlaying: Boolean = false,
    progress: Float = 0f,
    allowVinyl: Boolean = true,
    modifier: Modifier = Modifier
) {
    val img = rememberDiskImage(coverPath)
    val style = if (allowVinyl) palette.spec.coverStyle else "rounded"

    if (style == "vinyl") {
        val angle = if (isPlaying) {
            val inf = rememberInfiniteTransition(label = "vinyl")
            inf.animateFloat(
                initialValue = 0f,
                targetValue = 360f,
                animationSpec = infiniteRepeatable(
                    animation = tween(durationMillis = 15000, easing = LinearEasing),
                    repeatMode = AnimRepeatMode.Restart
                ),
                label = "vinylAngle"
            ).value
        } else 0f

        Box(modifier = modifier.size(size), contentAlignment = Alignment.Center) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                val stroke = 4.dp.toPx()
                val inset = stroke / 2f
                val arcSize = Size(this.size.width - stroke, this.size.height - stroke)
                drawArc(
                    color = palette.textMuted.copy(alpha = 0.22f),
                    startAngle = 0f,
                    sweepAngle = 360f,
                    useCenter = false,
                    topLeft = Offset(inset, inset),
                    size = arcSize,
                    style = Stroke(width = stroke)
                )
                drawArc(
                    color = palette.accent,
                    startAngle = -90f,
                    sweepAngle = 360f * progress.coerceIn(0f, 1f),
                    useCenter = false,
                    topLeft = Offset(inset, inset),
                    size = arcSize,
                    style = Stroke(width = stroke, cap = StrokeCap.Round)
                )
            }
            Box(
                modifier = Modifier
                    .size(size * 0.87f)
                    .rotate(angle)
                    .clip(CircleShape)
                    .background(Color(0xFF141414)),
                contentAlignment = Alignment.Center
            ) {
                Box(
                    modifier = Modifier
                        .size(size * 0.72f)
                        .clip(CircleShape)
                        .background(Brush.linearGradient(listOf(palette.accent, palette.secondary))),
                    contentAlignment = Alignment.Center
                ) {
                    if (img != null) {
                        Image(img, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
                    } else {
                        Icon(Icons.Rounded.MusicNote, null, tint = Color.White, modifier = Modifier.size(size * 0.3f))
                    }
                }
                Box(
                    modifier = Modifier
                        .size(size * 0.16f)
                        .clip(CircleShape)
                        .background(palette.bg)
                        .border(2.dp, palette.accent, CircleShape)
                )
            }
            // Stylized Turntable Tonearm on full-size Vinyl Classic cover
            if (size >= 140.dp) {
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val pivot = Offset(this.size.width * 0.90f, this.size.height * 0.12f)
                    val tip = Offset(
                        this.size.width * (if (isPlaying) 0.72f else 0.84f),
                        this.size.height * (if (isPlaying) 0.56f else 0.48f)
                    )
                    drawLine(palette.accent.copy(alpha = 0.88f), pivot, tip, strokeWidth = 3.5.dp.toPx(), cap = StrokeCap.Round)
                    drawCircle(palette.accent, radius = 6.dp.toPx(), center = pivot)
                    drawCircle(palette.bg, radius = 2.5.dp.toPx(), center = pivot)
                }
            }
        }
        return
    }

    val radius = when (style) {
        "sharp_oled" -> 4.dp
        "deck" -> 6.dp
        "capsule" -> 10.dp
        "squircle" -> if (size > 80.dp) (size * 0.24f) else 12.dp
        "glass_float" -> if (size > 80.dp) 24.dp else 12.dp
        else -> if (size > 80.dp) 20.dp else 10.dp
    }
    val shape = RoundedCornerShape(radius)

    Box(modifier = modifier.size(size), contentAlignment = Alignment.Center) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .clip(shape)
                .background(Brush.linearGradient(listOf(palette.accent, palette.secondary)))
                .then(
                    when (style) {
                        "deck" -> Modifier.border(3.dp, Color(0xFF6B7280), shape)
                        "sharp_oled" -> Modifier.border(1.5.dp, palette.accent.copy(alpha = 0.7f), shape)
                        "glass_float" -> Modifier.border(2.dp, Color.White.copy(alpha = 0.45f), shape)
                        "squircle" -> Modifier.border(2.5.dp, palette.accent.copy(alpha = 0.45f), shape)
                        else -> Modifier
                    }
                ),
            contentAlignment = Alignment.Center
        ) {
            if (img != null) {
                Image(img, null, contentScale = ContentScale.Crop, modifier = Modifier.fillMaxSize())
            } else {
                Icon(Icons.Rounded.MusicNote, null, tint = Color.White, modifier = Modifier.size(size * 0.44f))
            }
        }

        // Signature corner L-brackets (Redline OLED) or 4 metal screw rivets (Retro Deck)
        if (size >= 120.dp && (style == "sharp_oled" || style == "deck")) {
            Canvas(modifier = Modifier.fillMaxSize()) {
                if (style == "sharp_oled") {
                    val b = 18.dp.toPx()
                    val sw = 3.dp.toPx()
                    val c = palette.accent
                    drawLine(c, Offset(0f, 0f), Offset(b, 0f), sw)
                    drawLine(c, Offset(0f, 0f), Offset(0f, b), sw)
                    drawLine(c, Offset(this.size.width, 0f), Offset(this.size.width - b, 0f), sw)
                    drawLine(c, Offset(this.size.width, 0f), Offset(this.size.width, b), sw)
                    drawLine(c, Offset(0f, this.size.height), Offset(b, this.size.height), sw)
                    drawLine(c, Offset(0f, this.size.height), Offset(0f, this.size.height - b), sw)
                    drawLine(c, Offset(this.size.width, this.size.height), Offset(this.size.width - b, this.size.height), sw)
                    drawLine(c, Offset(this.size.width, this.size.height), Offset(this.size.width, this.size.height - b), sw)
                } else {
                    val inset = 10.dp.toPx()
                    val r = 3.2.dp.toPx()
                    val rivet = Color(0xFFD1D5DB)
                    for (pt in listOf(
                        Offset(inset, inset),
                        Offset(this.size.width - inset, inset),
                        Offset(inset, this.size.height - inset),
                        Offset(this.size.width - inset, this.size.height - inset)
                    )) {
                        drawCircle(Color(0xFF374151), radius = r + 1f, center = pt)
                        drawCircle(rivet, radius = r, center = pt)
                    }
                }
            }
        }
    }
}

@Composable
fun WaveformSeekBar(
    peaks: List<Float>,
    fraction: Float,
    palette: ResolvedTradPalette,
    onSeek: (Float) -> Unit,
    loopA: Float? = null,
    loopB: Float? = null,
    height: Dp = 42.dp,
    modifier: Modifier = Modifier
) {
    val style = palette.spec.seekbarStyle
    Canvas(
        modifier = modifier
            .fillMaxWidth()
            .height(height)
            .pointerInput(onSeek) {
                detectTapGestures { offset ->
                    if (size.width > 0) onSeek((offset.x / size.width).coerceIn(0f, 1f))
                }
            }
            .pointerInput(onSeek) {
                detectDragGestures { change, _ ->
                    change.consume()
                    if (size.width > 0) onSeek((change.position.x / size.width).coerceIn(0f, 1f))
                }
            }
    ) {
        if (size.width <= 0f) return@Canvas
        val midY = size.height * 0.5f
        val playX = fraction.coerceIn(0f, 1f) * size.width

        if (loopA != null && loopB != null) {
            val aX = loopA * size.width
            val bX = loopB * size.width
            drawRoundRect(
                color = palette.accent.copy(alpha = 0.2f),
                topLeft = Offset(aX, 2f),
                size = Size((bX - aX).coerceAtLeast(2f), size.height - 4f),
                cornerRadius = CornerRadius(6f, 6f)
            )
        }

        when (style) {
            "laser" -> {
                // Redline OLED: sharp laser line + diamond playhead
                drawRect(palette.textMuted.copy(alpha = 0.20f), Offset(0f, midY - 2f), Size(size.width, 4f))
                drawRect(Brush.horizontalGradient(listOf(palette.accent, palette.secondary)), Offset(0f, midY - 2.5f), Size(playX, 5f))
                val d = 7.dp.toPx()
                val diamond = Path().apply {
                    moveTo(playX, midY - d); lineTo(playX + d * 0.75f, midY)
                    lineTo(playX, midY + d); lineTo(playX - d * 0.75f, midY); close()
                }
                drawPath(diamond, palette.accent)
            }
            "wavy" -> {
                // Material You: expressive wavy played track + rounded pill thumb
                drawLine(palette.textMuted.copy(alpha = 0.24f), Offset(playX, midY), Offset(size.width - 4f, midY), strokeWidth = 3.5.dp.toPx(), cap = StrokeCap.Round)
                val wave = Path()
                var x = 4f
                wave.moveTo(x, midY + sin(x * 0.14f) * 4.5.dp.toPx())
                while (x <= playX) {
                    wave.lineTo(x, midY + sin(x * 0.14f) * 4.5.dp.toPx())
                    x += 4f
                }
                drawPath(wave, palette.accent, style = Stroke(width = 3.5.dp.toPx(), cap = StrokeCap.Round))
                drawRoundRect(
                    color = palette.accent,
                    topLeft = Offset((playX - 3.dp.toPx()).coerceIn(0f, size.width - 6.dp.toPx()), midY - 9.dp.toPx()),
                    size = Size(6.dp.toPx(), 18.dp.toPx()),
                    cornerRadius = CornerRadius(4.dp.toPx(), 4.dp.toPx())
                )
            }
            "hairline" -> {
                // Flat Minimal: crisp 2dp monochrome hairline + circular dot
                drawRect(palette.textMuted.copy(alpha = 0.22f), Offset(0f, midY - 1.dp.toPx()), Size(size.width, 2.dp.toPx()))
                drawRect(palette.accent, Offset(0f, midY - 1.5.dp.toPx()), Size(playX, 3.dp.toPx()))
                drawCircle(palette.textPrimary, radius = 5.5.dp.toPx(), center = Offset(playX.coerceIn(6f, size.width - 6f), midY))
            }
            "glow_pill" -> {
                // Glass Ambient: thick frosted glass pill with glowing fluid fill
                val bh = 11.dp.toPx()
                val cr = CornerRadius(bh / 2f, bh / 2f)
                drawRoundRect(Color.White.copy(alpha = 0.15f), Offset(0f, midY - bh / 2f), Size(size.width, bh), cr)
                drawRoundRect(Brush.horizontalGradient(listOf(palette.accent, palette.secondary)), Offset(0f, midY - bh / 2f), Size(max(bh, playX), bh), cr)
                drawCircle(Color.White, radius = bh * 0.56f, center = Offset(playX.coerceIn(bh / 2f, size.width - bh / 2f), midY))
            }
            "led_segments" -> {
                // Retro Deck: discrete illuminated rectangular LED segment blocks
                val segs = 28
                val step = size.width / segs
                val segW = max(3f, step - 3.dp.toPx())
                val segH = 12.dp.toPx()
                for (i in 0 until segs) {
                    val f = i.toFloat() / (segs - 1)
                    val col = if (f <= fraction) palette.accent else Color(0xFF475569).copy(alpha = 0.28f)
                    drawRect(col, Offset(i * step + 1.5f, midY - segH / 2f), Size(segW, segH))
                }
            }
            "needle" -> {
                // Vinyl Classic: warm analog groove line with glowing gold needle
                drawLine(palette.textMuted.copy(alpha = 0.24f), Offset(0f, midY), Offset(size.width, midY), strokeWidth = 2.dp.toPx())
                drawLine(palette.accent, Offset(0f, midY), Offset(playX, midY), strokeWidth = 3.5.dp.toPx(), cap = StrokeCap.Round)
                val cx = playX.coerceIn(8f, size.width - 8f)
                drawCircle(palette.accent.copy(alpha = 0.28f), radius = 9.dp.toPx(), center = Offset(cx, midY))
                drawCircle(palette.accent, radius = 5.dp.toPx(), center = Offset(cx, midY))
            }
            else -> {
                // Chameleon Dark / Light: mirrored gradient waveform bars
                if (peaks.isEmpty()) return@Canvas
                val n = peaks.size
                val step = size.width / n
                val barW = max(2f, step * 0.56f)
                for (i in 0 until n) {
                    val x = i * step + (step - barW) * 0.5f
                    val bh = max(4f, peaks[i] * (size.height - 6f))
                    val color = if (x + barW * 0.5f <= playX) {
                        lerp(palette.accent, palette.secondary, i.toFloat() / max(1, n - 1))
                    } else {
                        palette.textMuted.copy(alpha = 0.28f)
                    }
                    drawRoundRect(color, Offset(x, midY - bh * 0.5f), Size(barW, bh), CornerRadius(barW * 0.5f, barW * 0.5f))
                }
                val needleX = playX.coerceIn(2f, size.width - 2f)
                drawRoundRect(palette.accent, Offset(needleX - 1.5f, 1f), Size(3f, size.height - 2f), CornerRadius(2f, 2f))
            }
        }
    }
}

@Composable
fun SpectrumVisualizer(
    bandsDb: List<Double>,
    palette: ResolvedTradPalette,
    height: Dp = 44.dp,
    modifier: Modifier = Modifier
) {
    val style = palette.spec.spectrumStyle
    Canvas(modifier = modifier.fillMaxWidth().height(height)) {
        val n = bandsDb.size
        if (n == 0 || size.width <= 0f) return@Canvas
        val step = size.width / n

        when (style) {
            "ribbon" -> {
                val path = Path().apply {
                    moveTo(0f, size.height)
                    for (i in 0 until n) {
                        val norm = ((bandsDb[i].toFloat() + 76f) / 76f).coerceIn(0.06f, 1f)
                        lineTo((i + 0.5f) * step, size.height - norm * (size.height - 4f))
                    }
                    lineTo(size.width, size.height)
                    close()
                }
                drawPath(path, Brush.verticalGradient(listOf(palette.accent.copy(alpha = 0.55f), palette.secondary.copy(alpha = 0.08f))))
            }
            "led_vu" -> {
                val bars = 24
                val bstep = size.width / bars
                val bw = max(3f, bstep * 0.72f)
                val rows = 6
                val rowH = (size.height - 4f) / rows
                for (i in 0 until bars) {
                    val db = bandsDb[(i * n) / bars].toFloat()
                    val lit = (((db + 76f) / 76f).coerceIn(0.05f, 1f) * rows).roundToInt()
                    val x = i * bstep + (bstep - bw) * 0.5f
                    for (r in 0 until rows) {
                        val y = size.height - (r + 1) * rowH
                        val col = if (r < lit) {
                            if (r >= rows - 1) Color(0xFFEF4444) else palette.accent
                        } else Color(0xFF475569).copy(alpha = 0.22f)
                        drawRect(col, Offset(x, y), Size(bw, max(2f, rowH - 2f)))
                    }
                }
            }
            "spikes" -> {
                for (i in 0 until n) {
                    val norm = ((bandsDb[i].toFloat() + 76f) / 76f).coerceIn(0.05f, 1f)
                    val x = (i + 0.5f) * step
                    drawLine(palette.accent, Offset(x, size.height), Offset(x, size.height - norm * (size.height - 4f)), strokeWidth = 1.8.dp.toPx())
                }
            }
            "analog" -> {
                val mid = size.height * 0.5f
                val barW = max(2f, step * 0.56f)
                for (i in 0 until n) {
                    val norm = ((bandsDb[i].toFloat() + 76f) / 76f).coerceIn(0.06f, 1f)
                    val bh = norm * (size.height - 4f)
                    val x = i * step + (step - barW) * 0.5f
                    drawRoundRect(palette.accent.copy(alpha = 0.85f), Offset(x, mid - bh * 0.5f), Size(barW, bh), CornerRadius(barW / 2f, barW / 2f))
                }
            }
            else -> {
                val barW = max(1.6f, step * (if (style == "ticks") 0.34f else if (style == "pills") 0.78f else 0.62f))
                for (i in 0 until n) {
                    val norm = ((bandsDb[i].toFloat() + 76f) / 76f).coerceIn(0.05f, 1f)
                    val bh = norm * (size.height - 4f)
                    val x = i * step + (step - barW) * 0.5f
                    val t = i.toFloat() / max(1, n - 1)
                    val col = lerp(palette.accent, palette.secondary, t).copy(alpha = 0.88f)
                    drawRoundRect(col, Offset(x, size.height - bh), Size(barW, bh), CornerRadius(barW * 0.5f, barW * 0.5f))
                }
            }
        }
    }
}

@Composable
fun InteractiveEqCurve(
    gains: List<Double>,
    palette: ResolvedTradPalette,
    onBandChanged: (Int, Double) -> Unit,
    modifier: Modifier = Modifier
) {
    Box(
        modifier = modifier
            .fillMaxWidth()
            .height(155.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(palette.bg.copy(alpha = 0.65f))
            .border(1.dp, palette.accent.copy(alpha = 0.28f), RoundedCornerShape(14.dp))
    ) {
        Canvas(
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(gains.size) {
                    detectTapGestures { pos ->
                        if (gains.isEmpty() || size.width <= 0 || size.height <= 0) return@detectTapGestures
                        val idx = ((pos.x / size.width) * gains.size).toInt().coerceIn(0, gains.lastIndex)
                        val normY = 1f - ((pos.y - 14f) / (size.height - 28f)).coerceIn(0f, 1f)
                        val db = ((normY * 24.0) - 12.0)
                        onBandChanged(idx, (db * 10.0).roundToInt() / 10.0)
                    }
                }
                .pointerInput(gains.size) {
                    detectDragGestures { change, _ ->
                        change.consume()
                        if (gains.isEmpty() || size.width <= 0 || size.height <= 0) return@detectDragGestures
                        val idx = ((change.position.x / size.width) * gains.size).toInt().coerceIn(0, gains.lastIndex)
                        val normY = 1f - ((change.position.y - 14f) / (size.height - 28f)).coerceIn(0f, 1f)
                        val db = ((normY * 24.0) - 12.0)
                        onBandChanged(idx, (db * 10.0).roundToInt() / 10.0)
                    }
                }
        ) {
            if (gains.isEmpty()) return@Canvas
            val n = gains.size
            val midY = size.height * 0.5f
            val gridColor = palette.textMuted.copy(alpha = 0.16f)
            for (frac in listOf(0.25f, 0.5f, 0.75f)) {
                val y = size.height * frac
                drawLine(gridColor, Offset(12f, y), Offset(size.width - 12f, y), strokeWidth = 1.5f)
            }

            val pts = List(n) { i ->
                val x = 16f + (i.toFloat() / max(1, n - 1)) * (size.width - 32f)
                val norm = (gains[i].toFloat().coerceIn(-12f, 12f) + 12f) / 24f
                val y = (size.height - 16f) - norm * (size.height - 32f)
                Offset(x, y)
            }

            val path = Path().apply {
                moveTo(pts.first().x, pts.first().y)
                for (i in 0 until pts.lastIndex) {
                    val p0 = pts[i]
                    val p1 = pts[i + 1]
                    val cx = (p0.x + p1.x) * 0.5f
                    cubicTo(cx, p0.y, cx, p1.y, p1.x, p1.y)
                }
            }

            val fill = Path().apply {
                addPath(path)
                lineTo(pts.last().x, midY)
                lineTo(pts.first().x, midY)
                close()
            }
            drawPath(
                path = fill,
                brush = Brush.verticalGradient(
                    listOf(palette.accent.copy(alpha = 0.34f), palette.secondary.copy(alpha = 0.06f))
                )
            )
            drawPath(
                path = path,
                brush = Brush.horizontalGradient(listOf(palette.accent, palette.secondary)),
                style = Stroke(width = 3.dp.toPx(), cap = StrokeCap.Round)
            )
            for (pt in pts) {
                drawCircle(palette.accent, radius = 4.5.dp.toPx(), center = pt)
                drawCircle(palette.bg, radius = 2.dp.toPx(), center = pt)
            }
        }
    }
}
