# -*- coding: utf-8 -*-
"""v2.3.63 — 🔊 BGM 직류(DC) 버그 수리 — `music._note()` 괄호 빠짐 → 셀료·드론이 사실상 0 Hz(직류)였던 것.

성재님 2026-12-28 — 머니체크 TV 쇼츠 `eNTiJ63Bnu4` "지지직거리는소리" 의 진짜 원인:
  · `_note(n, octave)` 가 `440.0 * (2 ** (semis - 9) / 12.0)` — 괄호가 빠져 모든 음이 사실상 0 Hz
    (C2 = 4.3e-9 Hz) → 0원 합성 BGM 이 음악이 아니라 +0.45 짜리 DC 덩어리였다
  · 그 DC 가 mix_audio volume 0.11 → +0.05, -14 LUFS loudnorm 의 동적 게인이 조용한 틈에서
    +0.05(-26 dB)까지 부풀려 초저역 펄스·단차(지지직·퉁)를 만들고, 피크 머리도 잡아먹었다(TP +0.01)
  · 고침: 괄호 · make_bgm DC 제거 · _write_loop_long DC 제거 · mix_filter highpass=f=30
  · final_af / choose_filter: loudnorm 뒤 aresample=48000 + alimiter level=0:latency=1 (자동 레벨로 피크가 도로 올라가던 것)

    python -m unittest tests.test_v2363 -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import audio_fix as af                   # noqa: E402
from engine import audio_norm as an                  # noqa: E402
from engine import music as mu                       # noqa: E402
from engine import util                              # noqa: E402
from engine import version as version_mod            # noqa: E402

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def _load_wav(path):
    import numpy as np
    w = wave.open(path)
    n, ch, sr = w.getnframes(), w.getnchannels(), w.getframerate()
    x = np.frombuffer(w.readframes(n), dtype="<i2").reshape(-1, ch).astype("float64") / 32768.0
    return x, sr


class NoteTest(unittest.TestCase):
    def test_note_frequencies(self):
        self.assertAlmostEqual(mu._note("A", 4), 440.0, places=3)
        self.assertAlmostEqual(mu._note("C", 2), 65.406, places=2)
        self.assertAlmostEqual(mu._note("C", 3), 130.813, places=2)
        self.assertAlmostEqual(mu._note("A", 3), 220.0, places=3)
        self.assertGreater(mu._note("C", 1), 30.0)
        # 예전 버그면 1e-9 Hz 이었다
        for name in ("C", "G", "Ab", "Eb", "Bb"):
            for oc in (1, 2, 3):
                self.assertGreater(mu._note(name, oc), 25.0, (name, oc))

    def test_make_doc_is_real_music_not_dc(self):
        import numpy as np
        mix, loop_s = mu._make_doc(32.0)
        self.assertEqual(int(loop_s), 32)
        self.assertLess(abs(float(mix.mean())), 0.05, "DC 덩어리면 안 된다: %s" % mix.mean())
        X = np.abs(np.fft.rfft(mix))
        f = np.fft.rfftfreq(len(mix), 1.0 / mu.SR)
        low_dc = float(X[f < 5].sum())
        music_band = float(X[(f >= 50) & (f < 1200)].sum())
        self.assertGreater(music_band, low_dc * 5.0, "음악 대역(50~1200Hz)이 DC 보다 커야 한다")

    def test_make_bgm_has_no_dc_offset(self):
        td = tempfile.mkdtemp(prefix="hm2363_bgm_")
        self.addCleanup(shutil.rmtree, td, True)
        for style in ("doc", "sleep"):
            p = os.path.join(td, "bgm_%s.wav" % style)
            mu.make_bgm(p, 6.0, volume=0.11, style=style)
            x, sr = _load_wav(p)
            m = x.mean(axis=1)
            self.assertLess(abs(float(m.mean())), 0.01, (style, m.mean()))
            self.assertLessEqual(float(abs(x).max()), 0.6)
            self.assertGreater(float(abs(m).max()), 0.1)      # 완전 무음은 아니다

    def test_mix_filter_has_dc_block(self):
        f = mu.mix_filter(0.11, ducking=True)
        self.assertIn("highpass=f=30", f)
        self.assertIn("sidechaincompress", f)
        f2 = mu.mix_filter(0.11, ducking=False)
        self.assertIn("highpass=f=30", f2)


@unittest.skipUnless(FFMPEG, "ffmpeg 없음")
class MixDcTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2363_mix_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_pause_has_no_dc_plateau(self):
        """말 사이 무음 구간의 평균(직류)이 0에 가깝고 소리가 거의 없어야 한다 (예전엔 +0.045 였다)."""
        import numpy as np
        sr = 48000
        t = np.arange(int(8 * sr)) / sr
        x = np.zeros_like(t)
        for a, b in ((0, 3), (5, 8)):
            s = (t >= a) & (t < b)
            tt = t[s] - a
            x[s] = (0.1 * np.sin(2 * np.pi * 140 * tt) + 0.05 * np.sin(2 * np.pi * 420 * tt)
                    + 0.02 * np.sin(2 * np.pi * 1400 * tt))
        nar = os.path.join(self.td, "nar.wav")
        with wave.open(nar, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
        norm = os.path.join(self.td, "narration.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", nar, "-af",
                        "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "1", norm],
                       check=True)
        bgm = os.path.join(self.td, "bgm.wav")
        mu.make_bgm(bgm, 14, volume=0.11, style="doc")
        mixed = os.path.join(self.td, "mixed.wav")
        mu.mix_audio(norm, bgm, mixed, FFMPEG, volume=0.11, total=8.0)
        mx, msr = _load_wav(mixed)
        m = mx.mean(axis=1)
        pause = m[int(3.5 * msr):int(4.8 * msr)]
        talk = m[int(0.5 * msr):int(2.5 * msr)]
        self.assertLess(abs(float(pause.mean())), 0.01, "무음 구간 직류: %s" % pause.mean())
        self.assertLess(20 * float(np.log10(float(np.sqrt(np.mean(pause ** 2))) + 1e-12)), -25.0)
        self.assertGreater(float(np.sqrt(np.mean(talk ** 2))), 0.05)


@unittest.skipUnless(FFMPEG, "ffmpeg 없음")
class LimiterTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2363_lim_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_final_af_limiter_flags(self):
        f = an.final_af("")
        self.assertIn("alimiter=limit=0.891:level=0:latency=1", f)
        self.assertIn("aresample=48000,alimiter=", f)
        c = af.choose_filter({"clippedSamples": 0, "peakDb": -3.0, "truePeak": -2.5,
                              "clickEvents": 0, "clicksPerMin": 0})
        self.assertIn("aresample=48000,alimiter=limit=0.891:level=0:latency=1", c)

    def test_final_af_keeps_peak_and_lufs(self):
        """loudnorm 뒤 리미터(level=0) — 피크가 -1 dB 아래로, 음량은 -14 LUFS 근처."""
        import numpy as np
        src = os.path.join(self.td, "loud.wav")
        n = 48000 * 4
        t = np.arange(n) / 48000.0
        x = 0.25 * np.sin(2 * np.pi * 300 * t) + 0.1 * np.sin(2 * np.pi * 900 * t)
        x[48000:72000] *= 3.0                       # 찢어질 듯 큰 대목
        x = np.clip(x, -1, 1)
        with wave.open(src, "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(48000)
            d = (x * 32767).astype("<i2")
            w.writeframes(np.stack([d, d], axis=1).tobytes())
        out = os.path.join(self.td, "fixed.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", src, "-af", an.final_af(""),
                        "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", out], check=True)
        y, sr = _load_wav(out)
        self.assertLessEqual(float(abs(y).max()), 0.9)
        meas = an.measure_loudness(FFMPEG, out)
        self.assertTrue(meas.get("ok"))
        self.assertAlmostEqual(float(meas["input_i"]), -14.0, delta=1.5)
        self.assertLessEqual(float(meas["input_tp"]), -0.9)


class VersionTest(unittest.TestCase):
    def test_version_and_docs(self):
        self.assertGreaterEqual(tuple(int(x) for x in version_mod.VERSION.split(".")), (2, 3, 63))
        vj = util.read_json(os.path.join(ROOT, "version.json"), {})
        self.assertEqual(vj.get("version"), version_mod.VERSION)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.63 자세히", readme)
        self.assertIn("_note", _read("engine/music.py"))
        self.assertIn("2.0 ** ((semis - 9) / 12.0)", _read("engine/music.py"))


if __name__ == "__main__":
    unittest.main()
