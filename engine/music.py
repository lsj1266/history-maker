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
    """음이름 → 주파수 (A4=440).

    v2.3.63 — 고침: 예전엔 `2 ** (semis - 9) / 12.0` 로 괄호가 빠져 있어 모든 음의 주파수가
    사실상 0 Hz(예: C2 = 4.3e-9 Hz)가 됐다. 그러면 셀료·드론 오실레이터가 신호 대신 **DC(직류)**
    덩어리를 만들고, 그게 mix_audio 의 -14 LUFS loudnorm 을 타고 조용한 틈에서 +0.05(-26 dB)까지
    부풀어 초저역 펄스·단차(지지직·퉁 하는 소리)를 만들었다.
    """
    semis = NOTES[n] + (octave - 4) * 12
    return 440.0 * (2.0 ** ((semis - 9) / 12.0))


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
    """어둡고 깊은 첼로/드론 트랙을 seconds 길이로 반복 저장.

    v2.3.23 — style 이 sleep/rain/fireplace/night 면 수면용 앰비언트(빗소리·모닥불·밤 공기)로 만든다.
    수면용은 30~60분 길이에서도 메모리를 적게 쓰도록 30초씩 나눠 쓴다.
    v2.3.77 — style 이 shorts/calm/stickman/96bpm 이면 96BPM 잔잔한 쇼츠 기본 BGM(0원 자체 합성).
    """
    st = str(style or "doc").strip().lower()
    if st in CALM_SHORTS_STYLES:
        mix, loop_s = _make_calm_shorts(seconds, seed)
        reps = int(math.ceil(max(1.0, seconds) / loop_s)) + 1
        full = np.tile(mix, (reps, 1))[:int(seconds * SR)]
        full = full - np.mean(full, axis=0, keepdims=True)
        peak = float(np.max(np.abs(full))) or 1.0
        full = full / peak * 0.5
        data = (np.clip(full, -1, 1) * 32767).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(data.tobytes())
        return path
    if st in ("sleep", "rain", "fireplace", "night", "ambient", "lofi"):
        variant = st if st in ("rain", "fireplace", "night") else "rain"
        loop = _make_sleep_loop(variant, seed)
        _write_loop_long(path, loop, seconds)
        return path
    mix, loop_s = _make_doc(seconds, seed)

    reps = int(math.ceil(max(1.0, seconds) / loop_s)) + 1
    full = np.tile(mix, reps)[:int(seconds * SR)]
    full = full - float(np.mean(full))        # v2.3.63 — DC(직류) 제거
    peak = float(np.max(np.abs(full))) or 1.0
    full = full / peak * 0.55

    stereo = np.stack([full, np.roll(full, 337) * 0.97], axis=1)
    stereo = stereo - np.mean(stereo, axis=0, keepdims=True)   # v2.3.63 — DC 제거
    data = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())
    return path


# ------------------------------------------------------------------ v2.3.77 — 쇼츠 기본 BGM (96BPM 잔잔)
SHORTS_BPM = 96.0
CALM_SHORTS_STYLES = ("shorts", "calm", "stickman", "96bpm")


def _make_calm_shorts(seconds, seed=7):
    """96BPM 잔잔한 쇼츠 BGM — 부드러운 패드 + 낮은 아르페지오(C–Am–F–G 순환 · 0원 자체 합성 · DC 0).

    반환: (스테레오 float32 배열 [n,2], 루프 길이 초).
    """
    beat = 60.0 / SHORTS_BPM                    # 0.625초
    n = int(max(1.0, seconds) * SR)
    x = np.zeros(n, dtype=np.float64)
    chords = ((72, 76, 79), (69, 72, 76), (65, 69, 72), (67, 71, 74))

    def _hz(m):
        return 440.0 * (2.0 ** ((m - 69) / 12.0))

    bar = beat * 8                              # 한 코드 = 8박 = 5초
    k = 0
    while k * bar < seconds + 1.0:
        ch = chords[k % len(chords)]
        t0 = k * bar
        pad = np.zeros(int(bar * SR), dtype=np.float64)
        tt = np.arange(len(pad)) / float(SR)
        for m in ch:
            pad += np.sin(2 * np.pi * _hz(m - 12) * tt)
        pad = pad / float(len(ch)) * _env(len(pad), 0.4, 0.7)
        a = int(t0 * SR)
        b = min(n, a + len(pad))
        if a < n:
            x[a:b] += pad[:b - a] * 0.5
        for j in range(16):                     # 96BPM · 반박마다 잔잔한 아르페지오
            t1 = t0 + j * beat / 2.0
            if t1 >= seconds:
                break
            m = ch[j % len(ch)]
            d = beat * 1.6
            ar = np.arange(int(d * SR)) / float(SR)
            tone = (np.sin(2 * np.pi * _hz(m) * ar) * np.exp(-ar * 3.2)
                    + 0.30 * np.sin(2 * np.pi * _hz(m) * 2 * ar) * np.exp(-ar * 5.5))
            a = int(t1 * SR)
            b = min(n, a + len(tone))
            if a < n:
                x[a:b] += tone[:b - a] * 0.22
        k += 1
    x = _lowpass(x, 4200, 2)
    x = _reverb(x, delays=(0.083, 0.131, 0.197), gains=(0.18, 0.12, 0.07))
    x = x - float(np.mean(x))
    stereo = np.stack([x, np.roll(x, 241) * 0.97], axis=1).astype(np.float32)
    stereo = stereo - np.mean(stereo, axis=0, keepdims=True)
    return stereo, bar * len(chords)


# ------------------------------------------------------------------ 수면 앰비언트 (v2.3.23)
SLEEP_LOOP_SEC = 32.0


def _band_noise(n, lo, hi, rng, order=4):
    x = rng.normal(0.0, 1.0, n)
    return _lowpass(x, hi, order) - _lowpass(x, lo, order)


def _norm(x, peak=1.0):
    m = float(np.max(np.abs(x))) if len(x) else 0.0
    return x * (peak / m) if m > 1e-9 else x


def _warm_pad(n, prog, seed=0):
    """따뜻한 저음 패드 — 8초 화음 4개를 한 바퀴로 돌린다(수면용)."""
    mix = np.zeros(n)
    chord_dur = n / float(max(1, len(prog)))
    for i, (root, third, fifth) in enumerate(prog):
        st = int(i * chord_dur)
        d = int(min(n - st, chord_dur + 0.35 * SR))
        if d <= 10:
            continue
        t = np.arange(d) / SR
        sig = np.zeros(d)
        for name, oc, amp in ((root, 2, 0.32), (third, 3, 0.16), (fifth, 3, 0.14)):
            f = _note(name, oc)
            sig += amp * (np.sin(2 * np.pi * f * t) + 0.18 * np.sin(2 * np.pi * f * 2 * t + 0.5))
        env = np.sin(np.pi * np.clip(t / max(0.01, d / SR), 0, 1)) ** 0.8
        mix[st:st + d] += sig * env
    return mix


def _make_sleep_loop(variant="rain", seed=7):
    """수면용 앰비언트 한 바퀴(32초) — 빗소리 / 벽난로 / 밤 공기 + 따뜻한 패드."""
    rng = np.random.default_rng(int(seed or 7) + (11 if variant == "fireplace" else 0))
    n = int(SLEEP_LOOP_SEC * SR)
    t = np.arange(n) / SR
    prog = [("C", "E", "G"), ("A", "C", "E"), ("F", "A", "C"), ("G", "B", "D")]
    pad = _warm_pad(n, prog) * 0.18
    pad = _lowpass(pad, 1100, 3)
    # 아주 느린 숨쉬기 같은 볼륨 물결
    pad *= 0.78 + 0.22 * np.sin(2 * np.pi * 0.045 * t)
    if variant == "rain":
        # 잔잔한 빗소리 — 중고역 잡음 + 느린 강도 변화 + 드문 빗방울
        rain = _band_noise(n, 350, 4200, rng) * 0.11
        rain *= 0.72 + 0.28 * np.sin(2 * np.pi * 0.06 * t + 0.8) * np.sin(2 * np.pi * 0.017 * t)
        drops = np.zeros(n)
        for _ in range(95):
            st = int(rng.integers(0, max(1, n - int(0.08 * SR))))
            ln = int(rng.uniform(0.01, 0.05) * SR)
            env = np.exp(-np.linspace(0, 5, ln))
            drops[st:st + ln] += np.sin(2 * np.pi * rng.uniform(1400, 3600) * np.arange(ln) / SR) * env * rng.uniform(0.005, 0.02)
        mix = pad + rain + drops
        mix += _lowpass(rng.normal(0, 1, n), 220, 2) * 0.05      # 방 안 공기
    elif variant == "fireplace":
        # 벽난로 — 낮은 불꽃 소리 + 드문드문 톡톡 튀는 장작 소리
        rumble = _lowpass(rng.normal(0, 1, n), 180, 3) * 0.12
        rumble *= 0.7 + 0.3 * np.sin(2 * np.pi * 0.11 * t) * np.sin(2 * np.pi * 0.027 * t + 1.3)
        hiss = _band_noise(n, 900, 4500, rng) * 0.022
        crackle = np.zeros(n)
        for _ in range(70):
            st = int(rng.integers(0, max(1, n - int(0.06 * SR))))
            ln = int(rng.uniform(0.004, 0.03) * SR)
            env = np.exp(-np.linspace(0, 8, ln))
            crackle[st:st + ln] += rng.normal(0, 1, ln) * env * rng.uniform(0.02, 0.08)
        mix = pad + rumble + hiss + _lowpass(crackle, 2800, 2)
    else:
        # 밤 공기 — 깊은 드론 + 은은한 고음 반짝임
        drone = (np.sin(2 * np.pi * _note("C", 1) * t) * 0.12
                 + np.sin(2 * np.pi * _note("G", 1) * t + 0.7) * 0.08)
        drone *= 0.75 + 0.25 * np.sin(2 * np.pi * 0.03 * t)
        air = _band_noise(n, 200, 1600, rng) * 0.035
        air *= 0.6 + 0.4 * np.sin(2 * np.pi * 0.021 * t + 2.0)
        mix = pad + drone + air
    mix = _reverb(mix)
    mix = _norm(mix, 0.55)
    # 처음/끝을 크로스피드해 이어 붙일 때 딱딱하게 끊기지 않게 한다
    fade = int(1.5 * SR)
    if n > fade * 2:
        ramp = np.linspace(0, 1, fade)
        mix[:fade] = mix[:fade] * ramp + mix[-fade:] * (1 - ramp)
        mix = mix[:-fade]
    return mix


def _write_loop_long(path, loop, seconds):
    """반복 루프를 seconds 길이로 30초씩 나눠 스테레오 WAV로 쓴다(긴 수면 영상에서도 메모리 안전)."""
    sr = SR
    loop = np.asarray(loop, dtype=np.float64)
    loop = loop - float(np.mean(loop))          # v2.3.63 — DC(직류) 제거
    L = len(loop)
    n_total = int(max(1.0, float(seconds)) * sr)
    chunk = 30 * sr
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        written = 0
        while written < n_total:
            m = min(chunk, n_total - written)
            idx = (written + np.arange(m)) % L
            right = loop[(idx - 337) % L] * 0.97
            stereo = np.stack([loop[idx], right], axis=1)
            data = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
            w.writeframes(data.tobytes())
            written += m
    return path


def mix_filter(volume=0.11, ducking=True, threshold=0.03, ratio=8.0,
               attack=15.0, release=350.0):
    """v2.3.15 — 내레이션+BGM 필터 문자열.

    ducking=True 면 ffmpeg 내장 `sidechaincompress` 로 성우 목소리가 나올 때만
    BGM 을 부드럽게 누른다(오디오 더킹). 0원·추가 설치 없음.
    """
    v = max(0.02, min(0.5, float(volume)))
    if not ducking:
        return ("[0:a]highpass=f=30,aresample=48000[a0];"
                "[1:a]highpass=f=30,aresample=48000,volume=%.3f,afade=t=in:st=0:d=3[a1];"
                "[a0][a1]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                "loudnorm=I=-14:TP=-1.5:LRA=11[a]" % v)
    return (
        "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,highpass=f=30,asplit=2[voice][key];"
        "[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,highpass=f=30,"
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
