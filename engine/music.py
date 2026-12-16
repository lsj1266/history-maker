# -*- coding: utf-8 -*-
"""4단계 — 0원 다큐 BGM (numpy 자체 합성).

어둡고 깊은 첼로 · 저음 앰비언트 드론 (C단조, 60BPM, 로우패스).
톡톡 튀는 신스 대신 영화 예고편 같은 무게감을 준다.
외부 음원을 쓰지 않으므로 저작권 클레임이 없다.
"""
import math
import os
import wave

import numpy as np

SR = 44100
NOTES = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5,
         "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}


def _note(n, octave=3):
    """음이름 → 주파수 (A4=440)."""
    semis = NOTES[n] + (octave - 4) * 12
    return 440.0 * (2 ** (semis - 9) / 12.0)


def _lowpass(x, fc, order=4):
    """FFT 기반 로우패스 (4차). 다큐 특유의 먹먹한 저음을 만든다."""
    n = len(x)
    if n < 8:
        return x
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    H = 1.0 / (1.0 + (f / max(1e-6, fc)) ** order)
    return np.fft.irfft(X * H, n)


def _reverb(x, delays=(0.037, 0.061, 0.093, 0.137), gains=(0.26, 0.19, 0.13, 0.08)):
    y = x.copy()
    for d, g in zip(delays, gains):
        k = int(d * SR)
        if k < len(x):
            y[k:] += x[:-k] * g
    return y


def _env(n, attack, release, curve=1.4):
    e = np.ones(n)
    a = min(n, int(attack * SR))
    r = min(n, int(release * SR))
    if a > 1:
        e[:a] = np.linspace(0, 1, a) ** curve
    if r > 1:
        e[-r:] *= np.linspace(1, 0, r) ** curve
    return e


# ------------------------------------------------------------------ 다큐: 첼로
def _cello(freq, dur, amp=0.2):
    """느린 활공격 · 비브라토 · 낮은 배음 위주의 첼로 소리."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    vib = 0.0032 * np.sin(2 * np.pi * 4.6 * t + 0.7)
    sig = np.zeros(n)
    for h in range(1, 9):
        w = 1.0 / (h ** 1.55)
        det = 1.0 + 0.0011 * h
        sig += w * (np.sin(2 * np.pi * freq * h * det * t + vib * 9 * h + h * 1.3))
    sig /= 2.2
    env = _env(n, 0.9, 2.8, 1.2)
    return sig * env * amp


def _drone(freq, dur, amp=0.12):
    n = int(dur * SR)
    t = np.arange(n) / SR
    lfo = 0.55 + 0.45 * np.sin(2 * np.pi * 0.035 * t + 1.1)
    sig = (np.sin(2 * np.pi * freq * t) * 0.8 +
           np.sin(2 * np.pi * freq * 2.0 * t) * 0.18 +
           np.sin(2 * np.pi * freq * 3.01 * t) * 0.06)
    return sig * lfo * amp


def _make_doc(seconds, seed=7):
    rng = np.random.default_rng(seed)
    beat = 60.0 / 60.0                     # 60BPM → 1초
    chord_beats = 8                        # 한 화음 8초
    prog = [
        (["C", "G"], "C"),
        (["Ab", "Eb"], "Ab"),
        (["Eb", "Bb"], "Eb"),
        (["Bb", "F"], "Bb"),
    ]
    chord_dur = beat * chord_beats
    loop_s = chord_dur * len(prog)
    n = int(loop_s * SR)
    mix = np.zeros(n)

    for i, (fifths, root) in enumerate(prog):
        start = int(i * chord_dur * SR)
        low = _cello(_note(root, 2 if root != "Ab" else 2), chord_dur + 2.5, amp=0.30)
        fifth = _cello(_note(fifths[1], 2), chord_dur + 2.0, amp=0.16)
        high = _cello(_note(root, 3), chord_dur + 2.0, amp=0.09)
        for sig in (low, fifth, high):
            end = min(n, start + len(sig))
            mix[start:end] += sig[:end - start]
            over = start + len(sig) - n
            if over > 0:
                mix[:over] += sig[-over:]

    # 저음 드론 (C1) — 영상 전체를 받치는 무게
    t = np.arange(n) / SR
    mix += _drone(_note("C", 1), loop_s, amp=0.22)
    mix += 0.02 * np.sin(2 * np.pi * 27.5 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.02 * t))

    # 드문드문 낮은 첼로 선율 (4초 간격)
    melody = [("Eb", 3), ("D", 3), ("C", 3), ("G", 2), ("Bb", 2), ("C", 3)]
    for k, tt in enumerate(np.arange(3.0, loop_s - 2.0, 4.4)):
        name, oc = melody[k % len(melody)]
        sig = _cello(_note(name, oc), 4.2, amp=0.10 if k % 2 else 0.13)
        s = int(tt * SR)
        e = min(n, s + len(sig))
        mix[s:e] += sig[:e - s]

    # 공기감 (아주 낮게 깔리는 룸톤)
    noise = rng.normal(0, 1, n)
    mix += _lowpass(noise, 320, 3) * 0.035

    mix = _lowpass(mix, 1500, 4)
    mix = _reverb(mix)
    return mix, loop_s


def make_bgm(path, seconds, volume=0.11, style="doc", seed=7):
    """어둡고 깊은 첼로/드론 트랙을 seconds 길이로 반복 저장."""
    mix, loop_s = _make_doc(seconds, seed)

    reps = int(math.ceil(max(1.0, seconds) / loop_s)) + 1
    full = np.tile(mix, reps)[:int(seconds * SR)]
    peak = float(np.max(np.abs(full))) or 1.0
    full = full / peak * 0.55

    stereo = np.stack([full, np.roll(full, 337) * 0.97], axis=1)
    data = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


def mix_filter(volume=0.11, ducking=True, threshold=0.03, ratio=8.0,
               attack=15.0, release=350.0):
    """v2.3.15 — 내레이션+BGM 필터 문자열.

    ducking=True 면 ffmpeg 내장 `sidechaincompress` 로 성우 목소리가 나올 때만
    BGM 을 부드럽게 누른다(오디오 더킹). 0원·추가 설치 없음.
    """
    v = max(0.02, min(0.5, float(volume)))
    if not ducking:
        return ("[1:a]volume=%.3f,afade=t=in:st=0:d=3[a1];"
                "[0:a][a1]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                "loudnorm=I=-14:TP=-1.5:LRA=11[a]" % v)
    return (
        "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asplit=2[voice][key];"
        "[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
        "volume=%.3f,afade=t=in:st=0:d=3[bgm];"
        "[bgm][key]sidechaincompress=threshold=%.4f:ratio=%.1f:attack=%.0f:release=%.0f:makeup=1[duck];"
        "[voice][duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
        "loudnorm=I=-14:TP=-1.5:LRA=11[a]" % (v, threshold, ratio, attack, release))


def mix_audio(narration_wav, bgm_wav, out_wav, ffmpeg, volume=0.11, total=None,
              ducking=True):
    """내레이션 + BGM 믹싱 — 성우 구간에서 BGM 이 자동으로 낮아지는 더킹(0원)."""
    from .util import run
    base = [ffmpeg, "-v", "error", "-y", "-i", narration_wav, "-i", bgm_wav,
            "-filter_complex"]
    tail = ["-map", "[a]", "-ar", "48000", "-ac", "2"]
    if total:
        tail += ["-t", "%.3f" % total]
    tail += [out_wav]
    try:
        run(base + [mix_filter(volume, ducking=ducking)] + tail, check=True)
        return out_wav
    except Exception:
        if not ducking:
            raise
        # sidechaincompress 를 지원하지 않는 구형 ffmpeg 등 — 기존 단순 믹스로 안전 폴백
        run(base + [mix_filter(volume, ducking=False)] + tail, check=True)
        return out_wav
