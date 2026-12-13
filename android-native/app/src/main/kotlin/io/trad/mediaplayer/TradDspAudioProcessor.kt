package io.trad.mediaplayer

import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import java.nio.ByteBuffer
import kotlin.math.*

/**
 * Real-time Stellio-grade DSP AudioProcessor for Android Media3 (ExoPlayer):
 * - 12-Band (31Hz..20kHz) & 20-Band Pro RBJ Biquad Parametric Equalizer
 * - All 14 Live Sound Effects: VolumeAmp, Z-Bass, Z-Mids, Z-Treble, Reverb (7 rooms),
 *   Echo, Balance & Stereo Width, Compression, AGC, AutoWah, Flanger, Limiter
 *   (+ Speed & Tone/Pitch handled cleanly via ExoPlayer PlaybackParameters)
 * - Live 48-Band FFT Spectrum tap streamed to Flutter Visualizer
 */
@OptIn(UnstableApi::class)
class TradDspAudioProcessor(
    private val onSpectrum: (DoubleArray) -> Unit
) : BaseAudioProcessor() {

    private class Biquad {
        @Volatile var b0 = 1f
        @Volatile var b1 = 0f
        @Volatile var b2 = 0f
        @Volatile var a1 = 0f
        @Volatile var a2 = 0f
        private var lx1 = 0f; private var lx2 = 0f; private var ly1 = 0f; private var ly2 = 0f
        private var rx1 = 0f; private var rx2 = 0f; private var ry1 = 0f; private var ry2 = 0f

        fun resetState() {
            lx1 = 0f; lx2 = 0f; ly1 = 0f; ly2 = 0f
            rx1 = 0f; rx2 = 0f; ry1 = 0f; ry2 = 0f
        }

        fun setPeaking(sampleRate: Double, freq: Double, gainDb: Double, q: Double) {
            if (abs(gainDb) < 0.05 || freq >= sampleRate * 0.48) {
                b0 = 1f; b1 = 0f; b2 = 0f; a1 = 0f; a2 = 0f
                return
            }
            val a = 10.0.pow(gainDb / 40.0)
            val w0 = 2.0 * PI * freq / sampleRate
            val cosW0 = cos(w0)
            val alpha = sin(w0) / (2.0 * q)
            val nb0 = 1.0 + alpha * a
            val nb1 = -2.0 * cosW0
            val nb2 = 1.0 - alpha * a
            val na0 = 1.0 + alpha / a
            val na1 = -2.0 * cosW0
            val na2 = 1.0 - alpha / a
            b0 = (nb0 / na0).toFloat()
            b1 = (nb1 / na0).toFloat()
            b2 = (nb2 / na0).toFloat()
            a1 = (na1 / na0).toFloat()
            a2 = (na2 / na0).toFloat()
        }

        fun setLowShelf(sampleRate: Double, freq: Double, gainDb: Double) {
            if (abs(gainDb) < 0.05) {
                b0 = 1f; b1 = 0f; b2 = 0f; a1 = 0f; a2 = 0f
                return
            }
            val a = 10.0.pow(gainDb / 40.0)
            val w0 = 2.0 * PI * freq / sampleRate
            val cosW0 = cos(w0)
            val alpha = sin(w0) / 2.0 * sqrt(2.0)
            val twoSqrtAAlpha = 2.0 * sqrt(a) * alpha
            val nb0 = a * ((a + 1.0) - (a - 1.0) * cosW0 + twoSqrtAAlpha)
            val nb1 = 2.0 * a * ((a - 1.0) - (a + 1.0) * cosW0)
            val nb2 = a * ((a + 1.0) - (a - 1.0) * cosW0 - twoSqrtAAlpha)
            val na0 = (a + 1.0) + (a - 1.0) * cosW0 + twoSqrtAAlpha
            val na1 = -2.0 * ((a - 1.0) + (a + 1.0) * cosW0)
            val na2 = (a + 1.0) + (a - 1.0) * cosW0 - twoSqrtAAlpha
            b0 = (nb0 / na0).toFloat()
            b1 = (nb1 / na0).toFloat()
            b2 = (nb2 / na0).toFloat()
            a1 = (na1 / na0).toFloat()
            a2 = (na2 / na0).toFloat()
        }

        fun setHighShelf(sampleRate: Double, freq: Double, gainDb: Double) {
            if (abs(gainDb) < 0.05 || freq >= sampleRate * 0.48) {
                b0 = 1f; b1 = 0f; b2 = 0f; a1 = 0f; a2 = 0f
                return
            }
            val a = 10.0.pow(gainDb / 40.0)
            val w0 = 2.0 * PI * freq / sampleRate
            val cosW0 = cos(w0)
            val alpha = sin(w0) / 2.0 * sqrt(2.0)
            val twoSqrtAAlpha = 2.0 * sqrt(a) * alpha
            val nb0 = a * ((a + 1.0) + (a - 1.0) * cosW0 + twoSqrtAAlpha)
            val nb1 = -2.0 * a * ((a - 1.0) + (a + 1.0) * cosW0)
            val nb2 = a * ((a + 1.0) + (a - 1.0) * cosW0 - twoSqrtAAlpha)
            val na0 = (a + 1.0) - (a - 1.0) * cosW0 + twoSqrtAAlpha
            val na1 = 2.0 * ((a - 1.0) - (a + 1.0) * cosW0)
            val na2 = (a + 1.0) - (a - 1.0) * cosW0 - twoSqrtAAlpha
            b0 = (nb0 / na0).toFloat()
            b1 = (nb1 / na0).toFloat()
            b2 = (nb2 / na0).toFloat()
            a1 = (na1 / na0).toFloat()
            a2 = (na2 / na0).toFloat()
        }

        fun processLeft(x: Float): Float {
            var y = b0 * x + b1 * lx1 + b2 * lx2 - a1 * ly1 - a2 * ly2
            if (abs(y) < 1e-18f) y = 0f
            lx2 = lx1; lx1 = x; ly2 = ly1; ly1 = y
            return y
        }

        fun processRight(x: Float): Float {
            var y = b0 * x + b1 * rx1 + b2 * rx2 - a1 * ry1 - a2 * ry2
            if (abs(y) < 1e-18f) y = 0f
            rx2 = rx1; rx1 = x; ry2 = ry1; ry1 = y
            return y
        }
    }

    private class CombFilter(size: Int) {
        private val buf = FloatArray(max(64, size))
        private var idx = 0
        private var store = 0f

        fun reset() {
            buf.fill(0f)
            idx = 0
            store = 0f
        }

        fun process(input: Float, feedback: Float, damp: Float): Float {
            val out = buf[idx]
            store = out * (1f - damp) + store * damp
            buf[idx] = input + store * feedback
            idx = (idx + 1) % buf.size
            return out
        }
    }

    private class AllpassFilter(size: Int) {
        private val buf = FloatArray(max(32, size))
        private var idx = 0

        fun reset() {
            buf.fill(0f)
            idx = 0
        }

        fun process(input: Float): Float {
            val bufOut = buf[idx]
            val out = -input + bufOut
            buf[idx] = input + bufOut * 0.5f
            idx = (idx + 1) % buf.size
            return out
        }
    }

    companion object {
        val EQ_12_FREQS = doubleArrayOf(
            31.0, 62.0, 125.0, 250.0, 500.0, 1000.0,
            2000.0, 4000.0, 6000.0, 8000.0, 14000.0, 20000.0
        )
        val EQ_20_FREQS = doubleArrayOf(
            31.0, 45.0, 63.0, 90.0, 125.0, 180.0, 250.0, 350.0, 500.0, 700.0,
            1000.0, 1400.0, 2000.0, 2800.0, 4000.0, 5600.0, 8000.0, 11000.0, 16000.0, 20000.0
        )
        private const val FFT_SIZE = 512
        private const val SPECTRUM_BANDS = 48
    }

    private var sampleRate = 44100.0
    private var channelCount = 2

    // Live DSP parameters
    @Volatile var eqEnabled = true
    @Volatile var eqMode = "12"
    private val eqBands12 = DoubleArray(12) { 0.0 }
    private val eqBands20 = DoubleArray(20) { 0.0 }

    @Volatile var volumeAmpEnabled = false
    @Volatile var volumeAmpDb = 0.0

    @Volatile var zBassEnabled = false
    @Volatile var zBassAmount = 0.0

    @Volatile var zMidsEnabled = false
    @Volatile var zMidsAmount = 0.0

    @Volatile var zTrebleEnabled = false
    @Volatile var zTrebleAmount = 0.0

    @Volatile var reverbEnabled = false
    @Volatile var reverbRoomSize = 0.5f
    @Volatile var reverbDamping = 0.45f
    @Volatile var reverbLevel = 0.25f

    @Volatile var echoEnabled = false
    @Volatile var echoDelaySec = 0.28f
    @Volatile var echoFeedback = 0.35f
    @Volatile var echoMix = 0.25f

    @Volatile var balanceEnabled = false
    @Volatile var balance = 0.0f
    @Volatile var stereoWidth = 1.0f

    @Volatile var compressionEnabled = false
    @Volatile var compThresholdDb = -16.0f
    @Volatile var compRatio = 3.0f

    @Volatile var agcEnabled = false
    @Volatile var agcTarget = 0.32f

    @Volatile var autoWahEnabled = false
    @Volatile var autoWahDepth = 0.6f

    @Volatile var flangerEnabled = false
    @Volatile var flangerRateHz = 0.45f
    @Volatile var flangerDepth = 0.5f

    @Volatile var limiterEnabled = true
    @Volatile var sleepFadeMultiplier = 1.0f
    @Volatile var autoHeadroomGain = 1.0f

    // Filter banks
    private val eqFilters = Array(20) { Biquad() }
    private val bassShelf = Biquad()
    private val midsPeak = Biquad()
    private val trebleShelf = Biquad()

    // Reverb (Freeverb-style stereo)
    private val combL = arrayOf(CombFilter(1116), CombFilter(1188), CombFilter(1277), CombFilter(1356))
    private val combR = arrayOf(CombFilter(1139), CombFilter(1211), CombFilter(1300), CombFilter(1379))
    private val allpassL = arrayOf(AllpassFilter(556), AllpassFilter(441))
    private val allpassR = arrayOf(AllpassFilter(579), AllpassFilter(464))

    // Echo stereo delay buffer (up to 1.0s @ 48kHz)
    private var echoBufL = FloatArray(48000)
    private var echoBufR = FloatArray(48000)
    private var echoIdx = 0

    // Flanger delay buffer (up to 20ms)
    private var flangerBufL = FloatArray(1024)
    private var flangerBufR = FloatArray(1024)
    private var flangerIdx = 0
    private var flangerPhase = 0.0

    // Compressor / AGC / AutoWah state
    private var compEnv = 0f
    private var agcGain = 1f
    private var wahEnv = 0f
    private var wahLpL = 0f; private var wahBpL = 0f
    private var wahLpR = 0f; private var wahBpR = 0f

    // FFT Spectrum collector
    private val fftWindow = FloatArray(FFT_SIZE)
    private val hann = FloatArray(FFT_SIZE) { i ->
        (0.5 * (1.0 - cos(2.0 * PI * i / (FFT_SIZE - 1)))).toFloat()
    }
    private val fftRe = FloatArray(FFT_SIZE)
    private val fftIm = FloatArray(FFT_SIZE)
    private var fftWritePos = 0
    private var lastSpectrumEmitMs = 0L

    fun updateDspState(state: Map<String, Any?>) {
        (state["eq_enabled"] as? Boolean)?.let { eqEnabled = it }
        (state["eq_mode"] as? String)?.let { eqMode = it }
        (state["eq_bands_12"] as? List<*>)?.let { list ->
            for (i in 0 until min(12, list.size)) {
                eqBands12[i] = (list[i] as? Number)?.toDouble() ?: 0.0
            }
        }
        (state["eq_bands_20"] as? List<*>)?.let { list ->
            for (i in 0 until min(20, list.size)) {
                eqBands20[i] = (list[i] as? Number)?.toDouble() ?: 0.0
            }
        }
        (state["volume_amp_enabled"] as? Boolean)?.let { volumeAmpEnabled = it }
        (state["volume_amp"] as? Number)?.let { volumeAmpDb = it.toDouble().coerceIn(-12.0, 12.0) }

        (state["z_bass_enabled"] as? Boolean)?.let { zBassEnabled = it }
        (state["z_bass"] as? Number)?.let { zBassAmount = it.toDouble().coerceIn(0.0, 100.0) }

        (state["z_mids_enabled"] as? Boolean)?.let { zMidsEnabled = it }
        (state["z_mids"] as? Number)?.let { zMidsAmount = it.toDouble().coerceIn(-100.0, 100.0) }

        (state["z_treble_enabled"] as? Boolean)?.let { zTrebleEnabled = it }
        (state["z_treble"] as? Number)?.let { zTrebleAmount = it.toDouble().coerceIn(0.0, 100.0) }

        (state["reverb_enabled"] as? Boolean)?.let { reverbEnabled = it }
        (state["reverb_room"] as? Number)?.let { reverbRoomSize = it.toFloat().coerceIn(0.1f, 0.95f) }
        (state["reverb_damping"] as? Number)?.let { reverbDamping = it.toFloat().coerceIn(0.05f, 0.95f) }
        (state["reverb_level"] as? Number)?.let { reverbLevel = it.toFloat().coerceIn(0.0f, 0.85f) }

        (state["echo_enabled"] as? Boolean)?.let { echoEnabled = it }
        (state["echo_delay"] as? Number)?.let { echoDelaySec = it.toFloat().coerceIn(0.05f, 0.95f) }
        (state["echo_feedback"] as? Number)?.let { echoFeedback = it.toFloat().coerceIn(0.0f, 0.85f) }
        (state["echo_mix"] as? Number)?.let { echoMix = it.toFloat().coerceIn(0.0f, 0.8f) }

        (state["balance_enabled"] as? Boolean)?.let { balanceEnabled = it }
        (state["balance"] as? Number)?.let { balance = it.toFloat().coerceIn(-1.0f, 1.0f) }
        (state["stereo_width"] as? Number)?.let { stereoWidth = it.toFloat().coerceIn(0.0f, 2.0f) }

        (state["compression_enabled"] as? Boolean)?.let { compressionEnabled = it }
        (state["comp_threshold"] as? Number)?.let { compThresholdDb = it.toFloat().coerceIn(-40.0f, 0.0f) }
        (state["comp_ratio"] as? Number)?.let { compRatio = it.toFloat().coerceIn(1.0f, 12.0f) }

        (state["agc_enabled"] as? Boolean)?.let { agcEnabled = it }
        (state["agc_target"] as? Number)?.let { agcTarget = it.toFloat().coerceIn(0.1f, 0.8f) }

        (state["autowah_enabled"] as? Boolean)?.let { autoWahEnabled = it }
        (state["autowah_depth"] as? Number)?.let { autoWahDepth = it.toFloat().coerceIn(0.0f, 1.0f) }

        (state["flanger_enabled"] as? Boolean)?.let { flangerEnabled = it }
        (state["flanger_rate"] as? Number)?.let { flangerRateHz = it.toFloat().coerceIn(0.05f, 5.0f) }
        (state["flanger_depth"] as? Number)?.let { flangerDepth = it.toFloat().coerceIn(0.0f, 1.0f) }

        (state["limiter_enabled"] as? Boolean)?.let { limiterEnabled = it }

        recomputeFilters()
    }

    private fun recomputeFilters() {
        val sr = sampleRate.coerceAtLeast(8000.0)
        val is20 = (eqMode == "20")
        val freqs = if (is20) EQ_20_FREQS else EQ_12_FREQS
        val gains = if (is20) eqBands20 else eqBands12
        val q = if (is20) 2.6 else 1.41
        var maxEqBoost = 0.0
        for (i in 0 until 20) {
            if (eqEnabled && i < freqs.size) {
                eqFilters[i].setPeaking(sr, freqs[i], gains[i], q)
                if (gains[i] > maxEqBoost) maxEqBoost = gains[i]
            } else {
                eqFilters[i].setPeaking(sr, 1000.0, 0.0, 1.0)
            }
        }
        val bassDb = if (zBassEnabled) (zBassAmount / 100.0) * 10.5 else 0.0
        val midsDb = if (zMidsEnabled) (zMidsAmount / 100.0) * 9.0 else 0.0
        val trebleDb = if (zTrebleEnabled) (zTrebleAmount / 100.0) * 9.5 else 0.0
        bassShelf.setLowShelf(sr, 85.0, bassDb)
        midsPeak.setPeaking(sr, 1400.0, midsDb, 1.15)
        trebleShelf.setHighShelf(sr, 10000.0, trebleDb)

        // Automatic audiophile preamp headroom so positive EQ / Z-Tone / Stereo boosts never clip!
        var totalBoostDb = maxEqBoost + max(0.0, max(bassDb, max(midsDb, trebleDb))) * 0.8
        if (balanceEnabled && stereoWidth > 1.02f) {
            totalBoostDb += (stereoWidth - 1.0f) * 3.0
        }
        autoHeadroomGain = if (totalBoostDb > 0.25) {
            10.0.pow(-min(14.0, totalBoostDb + 0.5) / 20.0).toFloat()
        } else {
            1.0f
        }
    }

    private fun softLimit(x: Float): Float {
        val ax = abs(x)
        if (ax <= 0.90f) return x
        val excess = (ax - 0.90f) / 0.10f
        val limited = 0.90f + 0.085f * tanh(excess)
        return if (x >= 0f) limited else -limited
    }

    override fun onConfigure(inputAudioFormat: AudioProcessor.AudioFormat): AudioProcessor.AudioFormat {
        if (inputAudioFormat.encoding != C.ENCODING_PCM_16BIT) {
            throw AudioProcessor.UnhandledAudioFormatException(inputAudioFormat)
        }
        sampleRate = inputAudioFormat.sampleRate.toDouble().coerceAtLeast(8000.0)
        channelCount = inputAudioFormat.channelCount.coerceIn(1, 2)
        val maxEchoSamples = (sampleRate * 1.05).toInt().coerceAtLeast(48000)
        if (echoBufL.size != maxEchoSamples) {
            echoBufL = FloatArray(maxEchoSamples)
            echoBufR = FloatArray(maxEchoSamples)
        }
        recomputeFilters()
        return inputAudioFormat
    }

    override fun onFlush() {
        for (f in eqFilters) f.resetState()
        bassShelf.resetState(); midsPeak.resetState(); trebleShelf.resetState()
        for (c in combL) c.reset(); for (c in combR) c.reset()
        for (a in allpassL) a.reset(); for (a in allpassR) a.reset()
        echoBufL.fill(0f); echoBufR.fill(0f); echoIdx = 0
        flangerBufL.fill(0f); flangerBufR.fill(0f); flangerIdx = 0
        compEnv = 0f; agcGain = 1f; wahEnv = 0f
        wahLpL = 0f; wahBpL = 0f; wahLpR = 0f; wahBpR = 0f
        fftWritePos = 0
    }

    override fun queueInput(inputBuffer: ByteBuffer) {
        val remaining = inputBuffer.remaining()
        if (remaining == 0) return

        val out = replaceOutputBuffer(remaining)
        val activeBands = if (eqMode == "20") 20 else 12
        val ampGain = if (volumeAmpEnabled) 10.0.pow(volumeAmpDb / 20.0).toFloat() else 1f
        val echoDelaySamples = (echoDelaySec * sampleRate).toInt().coerceIn(64, echoBufL.size - 1)
        val reverbFb = (0.5f + reverbRoomSize * 0.42f).coerceIn(0.3f, 0.92f)
        val reverbDamp = (reverbDamping * 0.7f).coerceIn(0.05f, 0.8f)
        val compThreshLin = 10.0.pow(compThresholdDb / 20.0).toFloat()
        val fadeMult = sleepFadeMultiplier
        val headroom = autoHeadroomGain

        val frameSize = channelCount * 2
        val frames = remaining / frameSize

        for (i in 0 until frames) {
            var l = (inputBuffer.short.toFloat() / 32768f) * headroom
            var r = (if (channelCount >= 2) inputBuffer.short.toFloat() / 32768f else l) * headroom

            // 1. VolumeAmp
            if (volumeAmpEnabled) {
                l *= ampGain
                r *= ampGain
            }

            // 2. 12/20-Band Parametric Equalizer
            if (eqEnabled) {
                for (b in 0 until activeBands) {
                    val filt = eqFilters[b]
                    if (filt.b0 != 1f || filt.b1 != 0f || filt.b2 != 0f) {
                        l = filt.processLeft(l)
                        r = filt.processRight(r)
                    }
                }
            }

            // 3. Z-Bass / Z-Mids / Z-Treble
            if (zBassEnabled && zBassAmount > 0.5) {
                l = bassShelf.processLeft(l)
                r = bassShelf.processRight(r)
            }
            if (zMidsEnabled && abs(zMidsAmount) > 0.5) {
                l = midsPeak.processLeft(l)
                r = midsPeak.processRight(r)
            }
            if (zTrebleEnabled && zTrebleAmount > 0.5) {
                l = trebleShelf.processLeft(l)
                r = trebleShelf.processRight(r)
            }

            // 4. AutoWah (State-Variable Bandpass driven by envelope follower)
            if (autoWahEnabled && autoWahDepth > 0.01f) {
                val envIn = max(abs(l), abs(r))
                wahEnv = if (envIn > wahEnv) wahEnv * 0.96f + envIn * 0.04f else wahEnv * 0.996f + envIn * 0.004f
                val cutoff = (320.0 + min(1.0, wahEnv * 3.5) * 2800.0 * autoWahDepth).coerceIn(220.0, 4200.0)
                val f = (2.0 * sin(PI * cutoff / sampleRate)).toFloat().coerceIn(0.02f, 0.7f)
                val q = 0.45f
                val hpL = l - wahLpL - q * wahBpL
                wahBpL += f * hpL
                wahLpL += f * wahBpL
                val hpR = r - wahLpR - q * wahBpR
                wahBpR += f * hpR
                wahLpR += f * wahBpR
                val mix = 0.65f * autoWahDepth
                l = l * (1f - mix) + wahBpL * mix * 1.4f
                r = r * (1f - mix) + wahBpR * mix * 1.4f
            }

            // 5. Flanger (LFO modulated short stereo delay)
            if (flangerEnabled && flangerDepth > 0.01f) {
                flangerPhase += 2.0 * PI * flangerRateHz / sampleRate
                if (flangerPhase > 2.0 * PI) flangerPhase -= 2.0 * PI
                val lfo = (0.5 + 0.5 * sin(flangerPhase)).toFloat()
                val delaySmp = (sampleRate * (0.001 + 0.0055 * lfo * flangerDepth)).toInt().coerceIn(4, flangerBufL.size - 2)
                val readIdx = (flangerIdx - delaySmp + flangerBufL.size) % flangerBufL.size
                val flL = flangerBufL[readIdx]
                val flR = flangerBufR[readIdx]
                flangerBufL[flangerIdx] = l + flL * 0.45f
                flangerBufR[flangerIdx] = r + flR * 0.45f
                flangerIdx = (flangerIdx + 1) % flangerBufL.size
                val wet = 0.45f * flangerDepth
                l = l * (1f - wet * 0.5f) + flL * wet
                r = r * (1f - wet * 0.5f) + flR * wet
            }

            // 6. Echo (Stereo feedback delay)
            if (echoEnabled && echoMix > 0.01f) {
                val readIdx = (echoIdx - echoDelaySamples + echoBufL.size) % echoBufL.size
                val delL = echoBufL[readIdx]
                val delR = echoBufR[readIdx]
                echoBufL[echoIdx] = (l + delR * echoFeedback).coerceIn(-2f, 2f)
                echoBufR[echoIdx] = (r + delL * echoFeedback).coerceIn(-2f, 2f)
                echoIdx = (echoIdx + 1) % echoBufL.size
                l += delL * echoMix
                r += delR * echoMix
            }

            // 7. Reverb (Freeverb 4-comb + 2-allpass, normalized lush wet/dry mix)
            if (reverbEnabled && reverbLevel > 0.01f) {
                val mono = (l + r) * 0.15f
                var revL = 0f
                var revR = 0f
                for (c in 0 until 4) {
                    revL += combL[c].process(mono, reverbFb, reverbDamp)
                    revR += combR[c].process(mono, reverbFb, reverbDamp)
                }
                revL *= 0.25f
                revR *= 0.25f
                for (a in 0 until 2) {
                    revL = allpassL[a].process(revL)
                    revR = allpassR[a].process(revR)
                }
                l = l * (1f - reverbLevel * 0.30f) + revL * reverbLevel * 0.75f
                r = r * (1f - reverbLevel * 0.30f) + revR * reverbLevel * 0.75f
            }

            // 8. Balance & Stereo Width (Mid/Side matrix)
            if (balanceEnabled) {
                val mid = (l + r) * 0.5f
                val side = (l - r) * 0.5f * stereoWidth
                l = mid + side
                r = mid - side
                if (balance < 0f) {
                    r *= (1f + balance)
                } else if (balance > 0f) {
                    l *= (1f - balance)
                }
            }

            // 9. Dynamic Range Compression
            if (compressionEnabled) {
                val peak = max(abs(l), abs(r))
                compEnv = if (peak > compEnv) compEnv * 0.92f + peak * 0.08f else compEnv * 0.9985f + peak * 0.0015f
                if (compEnv > compThreshLin && compEnv > 1e-5f) {
                    val overDb = 20f * log10(compEnv / compThreshLin)
                    val gainRedDb = overDb * (1f - 1f / compRatio)
                    val gain = 10f.pow(-gainRedDb / 20f)
                    l *= gain
                    r *= gain
                }
            }

            // 10. Auto Gain Control (AGC)
            if (agcEnabled) {
                val level = max(abs(l), abs(r))
                val desired = if (level > 0.015f) (agcTarget / level).coerceIn(0.4f, 2.4f) else 1f
                agcGain = agcGain * 0.9994f + desired * 0.0006f
                l *= agcGain
                r *= agcGain
            }

            // 11. Sleep Timer smooth fade-out multiplier
            l *= fadeMult
            r *= fadeMult

            // 12. C1-Continuous Transparent Soft-Knee Limiter (bit-exact below 0.90, smooth ceiling above)
            if (limiterEnabled) {
                l = softLimit(l)
                r = softLimit(r)
            }

            // Collect mono sample for 48-band live FFT spectrum
            fftWindow[fftWritePos++] = (l + r) * 0.5f
            if (fftWritePos >= FFT_SIZE) {
                fftWritePos = 0
                val now = System.currentTimeMillis()
                if (now - lastSpectrumEmitMs >= 45L) {
                    lastSpectrumEmitMs = now
                    emitSpectrum()
                }
            }

            val sL = (l.coerceIn(-1f, 1f) * 32767f).toInt().toShort()
            out.putShort(sL)
            if (channelCount >= 2) {
                val sR = (r.coerceIn(-1f, 1f) * 32767f).toInt().toShort()
                out.putShort(sR)
            }
        }

        out.flip()
    }

    private fun emitSpectrum() {
        for (i in 0 until FFT_SIZE) {
            fftRe[i] = fftWindow[i] * hann[i]
            fftIm[i] = 0f
        }
        // In-place iterative Cooley-Tukey Radix-2 FFT
        var j = 0
        for (i in 1 until FFT_SIZE) {
            var bit = FFT_SIZE shr 1
            while (j and bit != 0) {
                j = j xor bit
                bit = bit shr 1
            }
            j = j xor bit
            if (i < j) {
                val tr = fftRe[i]; fftRe[i] = fftRe[j]; fftRe[j] = tr
                val ti = fftIm[i]; fftIm[i] = fftIm[j]; fftIm[j] = ti
            }
        }
        var len = 2
        while (len <= FFT_SIZE) {
            val ang = -2.0 * PI / len
            val wLenR = cos(ang).toFloat()
            val wLenI = sin(ang).toFloat()
            var i = 0
            while (i < FFT_SIZE) {
                var wR = 1f
                var wI = 0f
                val half = len shr 1
                for (k in 0 until half) {
                    val uR = fftRe[i + k]
                    val uI = fftIm[i + k]
                    val vR = fftRe[i + k + half] * wR - fftIm[i + k + half] * wI
                    val vI = fftRe[i + k + half] * wI + fftIm[i + k + half] * wR
                    fftRe[i + k] = uR + vR
                    fftIm[i + k] = uI + vI
                    fftRe[i + k + half] = uR - vR
                    fftIm[i + k + half] = uI - vI
                    val nextWR = wR * wLenR - wI * wLenI
                    wI = wR * wLenI + wI * wLenR
                    wR = nextWR
                }
                i += len
            }
            len = len shl 1
        }

        // Map 256 FFT bins onto 48 log-spaced bars (-80dB..0dB)
        val halfN = FFT_SIZE / 2
        val bands = DoubleArray(SPECTRUM_BANDS)
        for (b in 0 until SPECTRUM_BANDS) {
            val t0 = b.toDouble() / SPECTRUM_BANDS
            val t1 = (b + 1).toDouble() / SPECTRUM_BANDS
            val bin0 = (1.0 * (halfN - 1.0).pow(t0)).toInt().coerceIn(1, halfN - 1)
            val bin1 = (1.0 * (halfN - 1.0).pow(t1)).toInt().coerceIn(bin0, halfN - 1)
            var peak = 0f
            for (k in bin0..bin1) {
                val mag = sqrt(fftRe[k] * fftRe[k] + fftIm[k] * fftIm[k]) / (FFT_SIZE * 0.25f)
                if (mag > peak) peak = mag
            }
            val db = if (peak > 1e-5f) (20.0 * log10(peak.toDouble())).coerceIn(-80.0, 0.0) else -80.0
            bands[b] = db
        }
        onSpectrum(bands)
    }
}
