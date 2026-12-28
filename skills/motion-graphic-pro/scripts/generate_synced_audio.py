#!/usr/bin/env python3
"""
Universal Studio-Grade Beat-Synced Audio & Transition SFX Synthesizer.
Supports ANY number of clips (N >= 2), synced cleanly to exact transition timestamps.

Usage:
  python3 generate_synced_audio.py --num-clips 6 --clip-sec 1.50 --finale-sec 2.00 --output soundtrack.wav
"""

import argparse
import os
import wave
import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000


def make_pink_noise(n, rng):
    white = rng.standard_normal(n)
    freqs = np.fft.rfftfreq(n, d=1.0 / SR)
    scale = np.ones_like(freqs)
    nonzero = freqs > 20.0
    scale[nonzero] = 1.0 / np.sqrt(freqs[nonzero] / 20.0)
    scale[0] = 0.0
    pink = np.fft.irfft(np.fft.rfft(white) * scale, n=n)
    pink /= (np.max(np.abs(pink)) + 1e-9)
    return pink


def add_stereo(buf, start_sec, sig_l, sig_r=None):
    n_total = buf.shape[0]
    if sig_r is None:
        sig_r = sig_l
    idx = int(round(start_sec * SR))
    if idx >= n_total:
        return
    src_start = 0
    if idx < 0:
        src_start = -idx
        idx = 0
    length = min(len(sig_l) - src_start, n_total - idx)
    if length <= 0:
        return
    buf[idx:idx + length, 0] += sig_l[src_start:src_start + length]
    buf[idx:idx + length, 1] += sig_r[src_start:src_start + length]


def synth_kick(dur=0.30, punch=1.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    freq = 46.0 + 99.0 * np.exp(-t * 36.0)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    body = np.tanh(np.sin(phase) * np.exp(-t * 9.5) * 1.45) / 1.15
    click = np.sin(2.0 * np.pi * 1200.0 * t) * np.exp(-t * 220.0) * 0.22
    fade_in = np.minimum(1.0, t / 0.002)
    return (body + click) * fade_in * punch


def synth_snap(dur=0.18, rng=None, gain=0.42):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sos = butter(3, [1400, 6200], btype="bandpass", fs=SR, output="sos")
    env = (
        0.55 * np.exp(-np.maximum(0, t) * 58.0)
        + 0.70 * np.exp(-np.maximum(0, t - 0.009) * 42.0) * (t >= 0.009)
        + 0.35 * np.exp(-np.maximum(0, t - 0.018) * 28.0) * (t >= 0.018)
    )
    wood = np.sin(2.0 * np.pi * 290.0 * t) * np.exp(-t * 65.0) * 0.25
    sig_l = (sosfilt(sos, rng.standard_normal(n)) * env + wood) * gain
    sig_r = (sosfilt(sos, rng.standard_normal(n)) * env + wood) * gain
    return sig_l, sig_r


def synth_hihat(dur=0.065, rng=None, gain=0.14, open_hat=False):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sos = butter(3, [6500, 14500], btype="bandpass", fs=SR, output="sos")
    hp = sosfilt(sos, rng.standard_normal(n))
    decay = 28.0 if open_hat else 78.0
    env = np.minimum(1.0, t / 0.0015) * np.exp(-t * decay)
    return hp * env * gain


def synth_whoosh(dur=0.44, peak_ratio=0.52, pan_start=-0.5, pan_end=0.5, rng=None, gain=0.46):
    n = int(dur * SR)
    t = np.arange(n) / SR
    u = t / dur
    pink_l = make_pink_noise(n, rng)
    pink_r = make_pink_noise(n, rng)
    env = np.clip(
        np.where(u <= peak_ratio, (u / peak_ratio) ** 2.6, ((1.0 - u) / (1.0 - peak_ratio)) ** 2.0),
        0.0, 1.0,
    )
    bands = [220, 520, 1100, 2200, 4200]
    sweep_pos = env * (len(bands) - 1)
    out_l = np.zeros(n)
    out_r = np.zeros(n)
    for i, fc in enumerate(bands):
        sos = butter(2, [max(60.0, fc * 0.62), min(SR * 0.45, fc * 1.55)], btype="bandpass", fs=SR, output="sos")
        w = np.maximum(0.0, 1.0 - np.abs(sweep_pos - i))
        out_l += sosfilt(sos, pink_l) * w
        out_r += sosfilt(sos, pink_r) * w

    sos_air = butter(2, [90, 320], btype="bandpass", fs=SR, output="sos")
    air = sosfilt(sos_air, pink_l) * (env ** 1.8) * 0.65
    out_l = (out_l + air) * env * gain
    out_r = (out_r + air) * env * gain

    pan = pan_start + (pan_end - pan_start) * u
    angle = (pan + 1.0) * 0.25 * np.pi
    return out_l * np.cos(angle) * 1.3, out_r * np.sin(angle) * 1.3


def synth_sub_drop(dur=0.60, f0=92.0, f1=38.0, gain=0.44):
    n = int(dur * SR)
    t = np.arange(n) / SR
    freq = f1 + (f0 - f1) * np.exp(-t * 8.5)
    phase = 2.0 * np.pi * np.cumsum(freq) / SR
    env = np.minimum(1.0, t / 0.008) * np.exp(-t * 4.2)
    return np.tanh(np.sin(phase) * 1.35) * env * gain


def synth_warm_chord(freqs, dur, beat_sec, attack=0.05, release=0.45, gain=0.22):
    n = int(dur * SR)
    t = np.arange(n) / SR
    l_sig = np.zeros(n)
    r_sig = np.zeros(n)
    for idx, f in enumerate(freqs):
        dl = f * (1.0 - 0.0022 - 0.0005 * (idx % 2))
        dr = f * (1.0 + 0.0022 + 0.0005 * (idx % 2))
        l_sig += np.sin(2 * np.pi * dl * t) + 0.30 * np.sin(4 * np.pi * dl * t + 0.3) + 0.10 * np.sin(6 * np.pi * dl * t + 1.1)
        r_sig += np.sin(2 * np.pi * dr * t + 0.4) + 0.30 * np.sin(4 * np.pi * dr * t + 0.9) + 0.10 * np.sin(6 * np.pi * dr * t + 1.7)
    l_sig /= max(1, len(freqs))
    r_sig /= max(1, len(freqs))
    sos = butter(2, 1650.0, btype="lowpass", fs=SR, output="sos")
    l_sig = sosfilt(sos, l_sig)
    r_sig = sosfilt(sos, r_sig)
    env = np.ones(n)
    att_n = max(1, int(attack * SR))
    rel_n = max(1, int(release * SR))
    env[:att_n] = np.linspace(0.0, 1.0, att_n) ** 1.4
    if rel_n < n:
        env[-rel_n:] = np.linspace(1.0, 0.0, rel_n) ** 1.8
    pulse = 1.0 - 0.28 * np.exp(-((t % (beat_sec * 2.0)) * 11.0))
    return l_sig * env * pulse * gain, r_sig * env * pulse * gain


def synth_bass_note(freq, dur, gain=0.26):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)
    sos = butter(2, 260.0, btype="lowpass", fs=SR, output="sos")
    sig = sosfilt(sos, sig)
    env = np.minimum(1.0, t / 0.015) * np.minimum(1.0, np.maximum(0.0, (dur - t) / 0.08))
    return np.tanh(sig * 1.2) * env * gain


def simple_stereo_reverb(buf, wet=0.14):
    out = np.zeros_like(buf)
    taps_l = [(0.029, 0.42), (0.047, 0.30), (0.071, 0.22), (0.109, 0.14)]
    taps_r = [(0.033, 0.42), (0.053, 0.30), (0.079, 0.22), (0.117, 0.14)]
    for dt, g in taps_l:
        d = int(dt * SR)
        if d < len(buf):
            out[d:, 0] += buf[:-d, 0] * g + buf[:-d, 1] * (g * 0.25)
    for dt, g in taps_r:
        d = int(dt * SR)
        if d < len(buf):
            out[d:, 1] += buf[:-d, 1] * g + buf[:-d, 0] * (g * 0.25)
    sos = butter(2, [220.0, 5200.0], btype="bandpass", fs=SR, output="sos")
    out[:, 0] = sosfilt(sos, out[:, 0])
    out[:, 1] = sosfilt(sos, out[:, 1])
    return buf * (1.0 - wet * 0.3) + out * wet


def generate_soundtrack(out_wav_path, num_clips=6, clip_sec=1.50, finale_sec=2.00):
    rng = np.random.default_rng(42)
    beat_sec = clip_sec / 4.0
    total_dur = (num_clips - 1) * clip_sec + finale_sec
    n_samples = int(round(total_dur * SR))
    mix = np.zeros((n_samples, 2), dtype=np.float64)

    # Cycling modern Em9 / Cmaj9 / Gmaj9 / Dadd9 / Cmaj7 -> Em7 hero resolve
    chord_cycle = [
        ([164.81, 246.94, 293.66, 369.99, 493.88], 82.41),  # Em9
        ([130.81, 196.00, 246.94, 293.66, 392.00], 65.41),  # Cmaj9
        ([196.00, 246.94, 293.66, 369.99, 440.00], 98.00),  # Gmaj9
        ([146.83, 220.00, 293.66, 369.99, 440.00], 73.42),  # Dadd9
        ([130.81, 196.00, 246.94, 329.63, 392.00], 65.41),  # Cmaj7
    ]
    hero_chord = ([164.81, 246.94, 329.63, 392.00, 493.88], 82.41)  # Em7

    pan_profiles = [
        (0.0, 0.0, 0.48, 0.44),
        (-0.75, 0.75, 0.50, 0.32),
        (0.55, -0.55, 0.46, 0.42),
        (-0.25, 0.25, 0.48, 0.32),
    ]

    # Intro whoosh
    wl, wr = synth_whoosh(dur=0.42, peak_ratio=0.35, pan_start=-0.3, pan_end=0.3, rng=rng, gain=0.34)
    add_stereo(mix, 0.0, wl, wr)

    for i in range(num_clips):
        t0 = i * clip_sec
        is_finale = (i == num_clips - 1)
        dur = finale_sec if is_finale else clip_sec + 0.02
        freqs, bass_f = hero_chord if is_finale else chord_cycle[i % len(chord_cycle)]

        cl, cr = synth_warm_chord(freqs, dur, beat_sec, release=0.85 if is_finale else 0.45)
        add_stereo(mix, t0, cl, cr)
        add_stereo(mix, t0, synth_bass_note(bass_f, finale_sec * 0.82 if is_finale else clip_sec * 0.96))

        kicks = [0.0] if is_finale else [0.0, 2.5 * beat_sec]
        if not is_finale and i % 2 == 1:
            kicks.append(3.5 * beat_sec)
        for off in kicks:
            add_stereo(mix, t0 + off, synth_kick(0.30, punch=0.62 if off == 0.0 else 0.44))

        if not is_finale:
            sl, sr_sig = synth_snap(0.18, rng=rng, gain=0.42)
            add_stereo(mix, t0 + 2.0 * beat_sec, sl, sr_sig)
            for step in range(8):
                ht = t0 + step * (beat_sec * 0.5)
                if ht >= total_dur - 0.85:
                    break
                acc = 0.16 if step == 7 else (0.14 if step % 2 == 0 else 0.085)
                hh = synth_hihat(0.065, rng=rng, gain=acc, open_hat=(step == 7))
                pl, pr = (0.85, 1.15) if step % 2 == 0 else (1.15, 0.85)
                add_stereo(mix, ht, hh * pl, hh * pr)

        # Frame-exact transition whoosh + sub-drop at start of every clip i >= 1
        if i >= 1:
            if is_finale:
                p0, p1, wg, sg, wdur = -0.65, 0.65, 0.54, 0.52, 0.52
            else:
                p0, p1, wg, sg = pan_profiles[(i - 1) % len(pan_profiles)]
                wdur = 0.44
            wl, wr = synth_whoosh(dur=wdur, peak_ratio=0.52, pan_start=p0, pan_end=p1, rng=rng, gain=wg)
            add_stereo(mix, t0 - wdur * 0.52, wl, wr)
            add_stereo(mix, t0 - 0.005, synth_sub_drop(dur=0.60, gain=sg))

    mix = simple_stereo_reverb(mix, wet=0.14)
    fade_start = max(0, int((total_dur - 0.65) * SR))
    fade_curve = np.linspace(1.0, 0.0, n_samples - fade_start) ** 1.8
    mix[fade_start:, 0] *= fade_curve
    mix[fade_start:, 1] *= fade_curve

    sos_dc = butter(2, 28.0, btype="highpass", fs=SR, output="sos")
    mix[:, 0] = sosfilt(sos_dc, mix[:, 0])
    mix[:, 1] = sosfilt(sos_dc, mix[:, 1])

    peak = np.max(np.abs(mix)) + 1e-9
    mix = np.tanh(mix / peak * 1.15) * 0.88

    pcm = np.clip(mix * 32767.0, -32768, 32767).astype(np.int16)
    os.makedirs(os.path.dirname(os.path.abspath(out_wav_path)), exist_ok=True)
    with wave.open(out_wav_path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    rms_db = 20.0 * np.log10(np.sqrt(np.mean(mix ** 2)) + 1e-9)
    peak_db = 20.0 * np.log10(np.max(np.abs(mix)) + 1e-9)
    print(f"Saved audio: {out_wav_path} ({total_dur:.2f}s, RMS={rms_db:.1f} dBFS, Peak={peak_db:.1f} dBFS)", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Synthesize beat-synced soundtrack for N-clip motion video.")
    p.add_argument("--num-clips", type=int, required=True)
    p.add_argument("--clip-sec", type=float, default=1.50)
    p.add_argument("--finale-sec", type=float, default=2.00)
    p.add_argument("--output", required=True)
    args = p.parse_args()
    generate_soundtrack(args.output, args.num_clips, args.clip_sec, args.finale_sec)
