package io.trad.mediaplayer.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.RestartAlt
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import io.trad.mediaplayer.core.TradConstants
import io.trad.mediaplayer.core.TradPlayerViewModel
import io.trad.mediaplayer.core.TradUiState

@Composable
fun EqStudioTab(
    state: TradUiState,
    vm: TradPlayerViewModel
) {
    val p = state.palette
    val dsp = state.dsp
    val is20 = dsp["eq_mode"] == "20"
    val eqEnabled = dsp["eq_enabled"] as? Boolean ?: true
    val rawBands = (if (is20) dsp["eq_bands_20"] else dsp["eq_bands_12"]) as? List<*> ?: emptyList<Double>()
    val gains = rawBands.map { (it as? Number)?.toDouble() ?: 0.0 }
    val labels = if (is20) TradConstants.eq20Labels else TradConstants.eq12Labels
    val activePreset = dsp["eq_preset"]?.toString() ?: "Flat"

    var presetMenuOpen by remember { mutableStateOf(false) }

    LazyColumn(
        contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 8.dp, bottom = 115.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // ---- 1. Stellio 12 / 20-Band Parametric Equalizer Card ----
        item {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(p.spec.cardRadiusDp.dp))
                    .background(p.surface)
                    .border(1.dp, p.accent.copy(alpha = 0.28f), RoundedCornerShape(p.spec.cardRadiusDp.dp))
                    .padding(14.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Stellio Equalizer", color = p.textPrimary, fontWeight = FontWeight.ExtraBold, fontSize = 16.sp)
                        Text(
                            if (is20) "20-Band Pro Parametric Engine" else "12-Band (31 Hz – 20 kHz) Hi-Fi Engine",
                            color = p.textMuted,
                            fontSize = 12.sp
                        )
                    }
                    FilterChip(
                        selected = !is20,
                        onClick = { vm.updateDsp("eq_mode", "12") },
                        label = { Text("12B", fontSize = 11.sp, fontWeight = FontWeight.Bold) }
                    )
                    Spacer(Modifier.width(4.dp))
                    FilterChip(
                        selected = is20,
                        onClick = { vm.updateDsp("eq_mode", "20") },
                        label = { Text("20B", fontSize = 11.sp, fontWeight = FontWeight.Bold) }
                    )
                    Spacer(Modifier.width(6.dp))
                    Switch(checked = eqEnabled, onCheckedChange = { vm.updateDsp("eq_enabled", it) })
                }

                Spacer(Modifier.height(8.dp))

                // Preset Picker + Reset
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.weight(1f)) {
                        OutlinedButton(
                            onClick = { presetMenuOpen = true },
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text("Preset: $activePreset", color = p.textPrimary, fontWeight = FontWeight.Bold)
                        }
                        DropdownMenu(
                            expanded = presetMenuOpen,
                            onDismissRequest = { presetMenuOpen = false }
                        ) {
                            for (name in TradConstants.eqPresets12.keys) {
                                DropdownMenuItem(
                                    text = { Text(name) },
                                    onClick = {
                                        vm.applyEqPreset(name)
                                        presetMenuOpen = false
                                    }
                                )
                            }
                        }
                    }
                    Spacer(Modifier.width(8.dp))
                    FilledTonalIconButton(onClick = vm::resetAllDsp) {
                        Icon(Icons.Rounded.RestartAlt, contentDescription = "Reset DSP")
                    }
                }

                Spacer(Modifier.height(10.dp))

                // Touch-draggable parametric curve
                InteractiveEqCurve(
                    gains = gains,
                    palette = p,
                    onBandChanged = { idx, db ->
                        if (eqEnabled) vm.setEqBand(idx, db)
                    }
                )

                Spacer(Modifier.height(10.dp))

                // Horizontal band readout chips + quick fine sliders
                LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    items(gains.indices.toList()) { i ->
                        val g = gains[i]
                        Column(
                            modifier = Modifier
                                .width(54.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .background(p.bg.copy(alpha = 0.55f))
                                .padding(vertical = 6.dp, horizontal = 4.dp),
                            horizontalAlignment = Alignment.CenterHorizontally
                        ) {
                            Text(
                                if (g >= 0) "+${"%.1f".format(g)}" else "%.1f".format(g),
                                color = p.accent,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold
                            )
                            TextButton(
                                onClick = { if (eqEnabled) vm.setEqBand(i, g + 1.5) },
                                contentPadding = PaddingValues(0.dp),
                                modifier = Modifier.height(26.dp)
                            ) { Text("+", color = p.textPrimary, fontWeight = FontWeight.Bold) }
                            TextButton(
                                onClick = { if (eqEnabled) vm.setEqBand(i, g - 1.5) },
                                contentPadding = PaddingValues(0.dp),
                                modifier = Modifier.height(26.dp)
                            ) { Text("−", color = p.textPrimary, fontWeight = FontWeight.Bold) }
                            Text(labels.getOrElse(i) { "" }, color = p.textMuted, fontSize = 10.sp, fontWeight = FontWeight.SemiBold)
                        }
                    }
                }
            }
        }

        item {
            Text(
                "14 Live Sound Effects (Stellio DSP)",
                color = p.textPrimary,
                fontWeight = FontWeight.ExtraBold,
                fontSize = 16.sp,
                modifier = Modifier.padding(top = 6.dp, start = 4.dp)
            )
        }

        item { DspSingleCard(state, vm, "1. VolumeAmp", "Pre-amp gain booster", "volume_amp_enabled", "volume_amp", -12f, 12f, "dB") }
        item { DspSingleCard(state, vm, "2. Z-Bass", "Deep 85 Hz sub-bass low-shelf punch", "z_bass_enabled", "z_bass", 0f, 100f, "%") }
        item { DspSingleCard(state, vm, "3. Z-Mids", "Vocal presence & acoustic clarity (1.4 kHz)", "z_mids_enabled", "z_mids", -100f, 100f, "%") }
        item { DspSingleCard(state, vm, "4. Z-Treble", "High-shelf air & sparkle (10 kHz)", "z_treble_enabled", "z_treble", 0f, 100f, "%") }

        // 5. Reverb (7 Acoustic Spaces)
        item {
            val en = dsp["reverb_enabled"] as? Boolean ?: false
            val curPreset = dsp["reverb_preset"]?.toString() ?: "Medium Hall"
            val level = ((dsp["reverb_level"] as? Number)?.toFloat() ?: 0.3f).coerceIn(0f, 0.85f)
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(p.surface)
                    .border(1.dp, (if (en) p.accent else p.textMuted).copy(alpha = if (en) 0.45f else 0.14f), RoundedCornerShape(14.dp))
                    .padding(14.dp)
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("5. Reverb (7 Acoustic Spaces)", color = p.textPrimary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                        Text("Normalized stereo Freeverb room simulation", color = p.textMuted, fontSize = 11.5.sp)
                    }
                    Switch(checked = en, onCheckedChange = { vm.updateDsp("reverb_enabled", it) })
                }
                Spacer(Modifier.height(8.dp))
                LazyRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    items(TradConstants.reverbPresets) { rp ->
                        val sel = en && curPreset == rp.name
                        FilterChip(
                            selected = sel,
                            onClick = { vm.applyReverbPreset(rp) },
                            label = { Text(rp.name, fontSize = 11.5.sp) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = p.accent,
                                selectedLabelColor = Color.Black
                            )
                        )
                    }
                }
                Slider(
                    value = level,
                    valueRange = 0f..0.85f,
                    onValueChange = {
                        if (!en) vm.updateDsp("reverb_enabled", true)
                        vm.updateDsp("reverb_level", it.toDouble())
                    }
                )
            }
        }

        item {
            DspMultiCard(
                state, vm, "6. Echo", "Stereo ping-pong delay with feedback", "echo_enabled",
                listOf(
                    Triple("Delay", "echo_delay", 0.05f..0.95f),
                    Triple("Feedback", "echo_feedback", 0.0f..0.85f),
                    Triple("Wet Mix", "echo_mix", 0.0f..0.80f)
                )
            )
        }
        item {
            DspMultiCard(
                state, vm, "7. Balance & Stereo Width", "L/R balance & Mid/Side stereo stage widener", "balance_enabled",
                listOf(
                    Triple("Balance", "balance", -1.0f..1.0f),
                    Triple("Width", "stereo_width", 0.0f..2.0f)
                )
            )
        }
        item { DspSingleCard(state, vm, "8. Speed", "Pitch-preserved playback tempo (0.5x – 2.0x)", "speed_enabled", "speed", 0.5f, 2.0f, "x") }
        item { DspSingleCard(state, vm, "9. Tone / Pitch", "Speed-independent semitone pitch shifter", "tone_enabled", "tone_semitones", -12f, 12f, "st") }
        item {
            DspMultiCard(
                state, vm, "10. Compression", "Dynamic range compressor for punchy consistency", "compression_enabled",
                listOf(
                    Triple("Threshold", "comp_threshold", -40f..0f),
                    Triple("Ratio", "comp_ratio", 1f..12f)
                )
            )
        }
        item { DspSingleCard(state, vm, "11. AGC (Auto Gain Control)", "Smooth automatic loudness leveling", "agc_enabled", "agc_target", 0.1f, 0.8f, "") }
        item { DspSingleCard(state, vm, "12. AutoWah", "Envelope-following resonant sweep filter", "autowah_enabled", "autowah_depth", 0.0f, 1.0f, "") }
        item {
            DspMultiCard(
                state, vm, "13. Flanger", "LFO-modulated stereo comb sweep", "flanger_enabled",
                listOf(
                    Triple("Rate Hz", "flanger_rate", 0.05f..5.0f),
                    Triple("Depth", "flanger_depth", 0.0f..1.0f)
                )
            )
        }

        // 14. Soft-Knee Limiter
        item {
            val en = dsp["limiter_enabled"] as? Boolean ?: true
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(14.dp))
                    .background(p.surface)
                    .border(1.dp, (if (en) p.accent else p.textMuted).copy(alpha = 0.3f), RoundedCornerShape(14.dp))
                    .padding(horizontal = 14.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(Modifier.weight(1f)) {
                    Text("14. Transparent Soft-Knee Limiter", color = p.textPrimary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    Text("Bit-exact below -0.9 dBFS, smooth clipping guard above", color = p.textMuted, fontSize = 11.5.sp)
                }
                Switch(checked = en, onCheckedChange = { vm.updateDsp("limiter_enabled", it) })
            }
        }
    }
}

@Composable
private fun DspSingleCard(
    state: TradUiState,
    vm: TradPlayerViewModel,
    title: String,
    subtitle: String,
    enabledKey: String,
    valueKey: String,
    minVal: Float,
    maxVal: Float,
    unit: String
) {
    val p = state.palette
    val en = state.dsp[enabledKey] as? Boolean ?: false
    val v = ((state.dsp[valueKey] as? Number)?.toFloat() ?: minVal).coerceIn(minVal, maxVal)

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(p.surface)
            .border(1.dp, (if (en) p.accent else p.textMuted).copy(alpha = if (en) 0.45f else 0.14f), RoundedCornerShape(14.dp))
            .padding(horizontal = 14.dp, vertical = 10.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(title, color = p.textPrimary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                Text(subtitle, color = p.textMuted, fontSize = 11.5.sp)
            }
            Text(
                text = (if (maxVal <= 5f) "%.2f" else "%.1f").format(v) + unit,
                color = if (en) p.accent else p.textMuted,
                fontWeight = FontWeight.Bold,
                fontSize = 12.sp
            )
            Spacer(Modifier.width(8.dp))
            Switch(checked = en, onCheckedChange = { vm.updateDsp(enabledKey, it) })
        }
        Slider(
            value = v,
            valueRange = minVal..maxVal,
            onValueChange = {
                if (!en) vm.updateDsp(enabledKey, true)
                vm.updateDsp(valueKey, it.toDouble())
            }
        )
    }
}

@Composable
private fun DspMultiCard(
    state: TradUiState,
    vm: TradPlayerViewModel,
    title: String,
    subtitle: String,
    enabledKey: String,
    sliders: List<Triple<String, String, ClosedFloatingPointRange<Float>>>
) {
    val p = state.palette
    val en = state.dsp[enabledKey] as? Boolean ?: false

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(p.surface)
            .border(1.dp, (if (en) p.accent else p.textMuted).copy(alpha = if (en) 0.45f else 0.14f), RoundedCornerShape(14.dp))
            .padding(horizontal = 14.dp, vertical = 10.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(title, color = p.textPrimary, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                Text(subtitle, color = p.textMuted, fontSize = 11.5.sp)
            }
            Switch(checked = en, onCheckedChange = { vm.updateDsp(enabledKey, it) })
        }
        for ((lbl, key, range) in sliders) {
            val v = ((state.dsp[key] as? Number)?.toFloat() ?: range.start).coerceIn(range.start, range.endInclusive)
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(lbl, color = p.textMuted, fontSize = 11.5.sp, modifier = Modifier.width(68.dp))
                Slider(
                    value = v,
                    valueRange = range,
                    modifier = Modifier.weight(1f),
                    onValueChange = {
                        if (!en) vm.updateDsp(enabledKey, true)
                        vm.updateDsp(key, it.toDouble())
                    }
                )
                Text(
                    (if (range.endInclusive <= 5f) "%.2f" else "%.1f").format(v),
                    color = if (en) p.accent else p.textMuted,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Bold,
                    textAlign = TextAlign.End,
                    modifier = Modifier.width(40.dp)
                )
            }
        }
    }
}
