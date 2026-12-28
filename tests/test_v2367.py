# -*- coding: utf-8 -*-
"""v2.3.67 — 🎬 0원 9:16 단면도 애니메이션 엔진 (cutaway_shorts · elevator_safety_drop · Gemini 무료 Charon).

    python -m unittest tests.test_v2367 -v

검증 핵심
· 장면 등록부(SCENES) — elevator_safety_drop 기본 등록 · 새 장면 register_scene · 모르는 장면 None.
· 네이티브 1080×1920 — 프레임이 세로 원본(가로 자르기 0) · 자막이 화면 좌우 밖으로 넘치지 않음.
· 비트 타임스탬프 스케일 — 성우 음성 길이에 맞춰 비트 경계가 늘고 줄고, warp/unwarp 왕복 일치.
· SFX 0원 합성 — DC ≈ 0 · 85Hz 하이패스(80Hz 아래 에너지 < 1%) · 피크 0.62 · 클리핑 0.
· 성우+SFX 믹스 — 성우가 SFX 위(더킹) · 클리핑 0 · 피크 0.62.
· 원격 명령 kind cutaway_shorts — 파싱 · command_label · upload:true 안전 가드 · 서버 배선.
· 버전 2.3.67 — version.py / version.json / zip sha256 / README.
· 유료 API 0회 — gemini_tts free_only=True 만 사용 · Typecast 호출 없음.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np                        # noqa: E402

from engine import cutaway_anim as ca     # noqa: E402
from engine import remote_cmd as rc       # noqa: E402
from engine import util                   # noqa: E402
from engine import version as version_mod  # noqa: E402

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _write_tone_wav(path, seconds, sr=48000, freq=220.0, amp=0.12):
    n = max(1, int(round(sr * float(seconds))))
    t = np.arange(n) / float(sr)
    x = amp * np.sin(2 * np.pi * freq * t) * np.hanning(n) if n > 2 else np.zeros(n)
    pcm = (np.clip(x, -0.999, 0.999) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def _probe(path):
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                        "stream=codec_type,width,height,r_frame_rate,nb_frames:format=duration,size",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


# ================================================================ ① 장면 등록부
class SceneRegistryTest(unittest.TestCase):
    def test_default_elevator_scene_registered(self):
        sc = ca.get_scene(None)
        self.assertIsNotNone(sc)
        self.assertEqual(sc["id"], "elevator_safety_drop")
        self.assertIs(ca.get_scene("elevator_safety_drop"), sc)
        self.assertIs(ca.get_scene("ELEVATOR_SAFETY_DROP"), sc)
        self.assertIn("elevator_safety_drop", ca.list_scenes())
        self.assertEqual(len(sc["beats"]), 5)
        self.assertEqual(float(sc["nominal"]), 12.0)
        for key in ("make_bg", "frame", "sfx", "default_title", "default_description", "tags"):
            self.assertTrue(sc.get(key), key)

    def test_beats_nominal_edges_monotonic_and_subtitles_present(self):
        sc = ca.get_scene("elevator_safety_drop")
        e = ca.nominal_edges(sc)
        self.assertEqual(e[0], 0.0)
        self.assertEqual(e[-1], 12.0)
        for i in range(1, len(e)):
            self.assertGreater(e[i], e[i - 1])
        for i, b in enumerate(sc["beats"]):
            self.assertEqual(float(b["start"]), e[i])
            self.assertEqual(float(b["end"]), e[i + 1])
            self.assertGreaterEqual(len(b["sub"]), 1)
            self.assertTrue(str(b.get("say") or "").strip())
            self.assertTrue(str(b.get("id") or "").strip())

    def test_register_custom_scene_and_unknown(self):
        spec = {"id": "unit_test_scene", "label": "시험 장면", "nominal": 1.0,
                "beats": [{"id": "only", "start": 0.0, "end": 1.0, "sub": ["가"], "say": "가"}],
                "make_bg": lambda sc: None, "frame": lambda bg, t, tl, sc: None}
        try:
            ca.register_scene(spec)
            self.assertIsNotNone(ca.get_scene("unit_test_scene"))
            self.assertIn("unit_test_scene", ca.list_scenes())
        finally:
            ca.SCENES.pop("unit_test_scene", None)
        self.assertIsNone(ca.get_scene("unit_test_scene"))
        self.assertIsNone(ca.get_scene("no_such_scene_xyz"))

    def test_register_requires_id_and_callables(self):
        with self.assertRaises(ValueError):
            ca.register_scene({"make_bg": lambda sc: None, "frame": lambda *a: None})
        with self.assertRaises(ValueError):
            ca.register_scene({"id": "x_only_id"})


# ================================================================ ② 타임라인 (비트 스케일)
class TimelineTest(unittest.TestCase):
    def setUp(self):
        self.sc = ca.get_scene("elevator_safety_drop")
        self.durs = [3.0, 2.0, 3.0, 2.5, 4.0]

    def test_identity_when_no_voice(self):
        tl = ca.build_timeline(self.sc)
        self.assertEqual(tl.actual_edges, tl.nominal_edges)
        self.assertAlmostEqual(tl.total, 12.0, places=6)
        for t in (0.0, 1.0, 3.5, 6.2, 11.9, 12.0):
            self.assertAlmostEqual(tl.warp(t), t, places=6)
            self.assertAlmostEqual(tl.unwarp(t), t, places=6)
        # 빈/0 음성도 기준 타임라인 그대로
        self.assertEqual(ca.build_timeline(self.sc, [0, 0, 0, 0, 0]).actual_edges, tl.nominal_edges)
        self.assertEqual(ca.build_timeline(self.sc, [1.0, 2.0]).actual_edges, tl.nominal_edges)

    def test_beat_edges_scale_to_voice_length(self):
        tl = ca.build_timeline(self.sc, self.durs)
        edges = tl.actual_edges
        self.assertEqual(edges[0], 0.0)
        self.assertEqual(len(edges), 6)
        # 각 비트: 앞 lead 0.22 + 음성 길이 + 뒤 tail 0.28 (마지막은 0.75)
        for i, d in enumerate(self.durs):
            tail = ca.NARR_LAST_TAIL if i == 4 else ca.NARR_TAIL
            lead = ca.NARR_FIRST_LEAD if i == 0 else ca.NARR_LEAD
            self.assertAlmostEqual(edges[i + 1] - edges[i], lead + d + tail, places=3)
        lead_all = 5 * ca.NARR_LEAD
        tail_all = 4 * ca.NARR_TAIL + ca.NARR_LAST_TAIL
        self.assertAlmostEqual(tl.total, lead_all + tail_all + sum(self.durs), delta=0.02)
        self.assertGreater(tl.total, 12.0)             # 음성이 길면 타임라인도 길어진다
        # 비트 경계는 기준 시각과 1:1로 맞물린다
        for i in range(6):
            self.assertAlmostEqual(tl.warp(edges[i]), self.sc["beats"][0]["start"] if i == 0
                                   else self.sc["beats"][i - 1]["end"], places=5)
        # 비트 안쪽도 비율대로 (중간 지점 = 기준 중간 지점)
        a0, a1 = edges[2], edges[3]
        n0, n1 = tl.nominal_edges[2], tl.nominal_edges[3]
        self.assertAlmostEqual(tl.warp((a0 + a1) / 2.0), (n0 + n1) / 2.0, places=5)
        self.assertAlmostEqual(tl.warp(0.0), 0.0, places=9)
        self.assertAlmostEqual(tl.warp(tl.total), tl.nominal_total, places=9)

    def test_warp_monotonic_unwarp_roundtrip_and_beat_at(self):
        tl = ca.build_timeline(self.sc, self.durs)
        prev = -1.0
        for k in range(0, 401):
            t = tl.total * k / 400.0
            w = tl.warp(t)
            self.assertGreaterEqual(w + 1e-9, prev)
            prev = w
            self.assertAlmostEqual(tl.unwarp(w), t, places=4)
        for i in range(5):
            mid = (tl.actual_edges[i] + tl.actual_edges[i + 1]) / 2.0
            self.assertEqual(tl.beat_at(mid), i)
        self.assertEqual(tl.beat_at(-1.0), -1)
        self.assertEqual(tl.beat_at(tl.total + 1.0), -1)

    def test_min_beat_clamp_and_invalid_edges(self):
        tl = ca.build_timeline(self.sc, [0.01, 0.01, 0.01, 0.01, 0.01])
        for i in range(4):
            self.assertAlmostEqual(tl.actual_edges[i + 1] - tl.actual_edges[i], ca.MIN_BEAT, places=4)
        # 마지막 비트는 꼬리(0.75)가 더 길어 lead+0.01+0.75 = 0.98
        self.assertAlmostEqual(tl.actual_edges[5] - tl.actual_edges[4],
                               ca.NARR_LAST_TAIL + 0.01 + ca.NARR_LEAD, places=4)
        with self.assertRaises(ValueError):
            ca.Timeline([0.0, 0.0, 2.0], [0.0, 1.0, 2.0])
        with self.assertRaises(ValueError):
            ca.Timeline([0.0, 2.0], [0.0, 1.0, 3.0])
        with self.assertRaises(ValueError):
            ca.Timeline([0.5, 2.0], [0.0, 2.0])

    def test_scaled_timeline_and_voice_offsets(self):
        tl = ca.build_timeline(self.sc, self.durs)
        sc2 = tl.scaled(0.25)
        self.assertAlmostEqual(sc2.total, tl.total * 0.25, places=4)
        self.assertAlmostEqual(sc2.warp(sc2.total / 2.0), tl.warp(tl.total / 2.0), places=3)
        offs = ca.voice_offsets(tl)
        self.assertEqual(len(offs), 5)
        self.assertAlmostEqual(offs[0], ca.NARR_FIRST_LEAD, places=5)
        self.assertAlmostEqual(offs[2], tl.actual_edges[2] + ca.NARR_LEAD, places=5)

    def test_audio_length_follows_timeline(self):
        tl = ca.build_timeline(self.sc, self.durs)
        sfx = np.zeros((int(12.0 * ca.DEFAULT_SR), 2))
        sfx[:, 0] = sfx[:, 1] = 0.1
        w = ca.warp_audio(sfx, tl)
        self.assertEqual(w.shape[0], int(round(tl.total * ca.DEFAULT_SR)))
        sc2 = tl.scaled(0.2)
        w2 = ca.warp_audio(sfx, sc2)
        self.assertEqual(w2.shape[0], int(round(sc2.total * ca.DEFAULT_SR)))


# ================================================================ ③ 자막 경계 · 네이티브 1080×1920
class SubtitleAndFrameTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_subtitle_metrics_fit_inside_1080(self):
        for b in self.sc["beats"]:
            m = ca.subtitle_metrics(b["sub"])
            self.assertTrue(m["fits"], (b["id"], m))
            self.assertGreaterEqual(m["left"], 0.0)
            self.assertLessEqual(m["right"], float(ca.W))
            self.assertEqual(m["size"], ca.SUB_SIZE)
        # 비트 자막 창은 그 비트의 실제 구간 안에 있다
        for i in range(5):
            s, e = ca.beat_sub_window(self.tl, self.sc, i)
            self.assertGreaterEqual(s, self.tl.actual_edges[i] - 1e-9)
            self.assertLessEqual(e, self.tl.actual_edges[i + 1] + 1e-9)
            self.assertGreater(e, s)

    def test_long_subtitle_shrinks_instead_of_overflow(self):
        long_line = ["가" * 90]
        sz = ca.subtitle_fit_size(long_line)
        self.assertLess(sz, ca.SUB_SIZE)
        self.assertGreaterEqual(sz, ca.SUB_MIN_SIZE)
        m = ca.subtitle_metrics(long_line)
        self.assertTrue(m["fits"])
        self.assertLessEqual(m["right"], float(ca.W))
        self.assertLessEqual(m["left"], m["right"])
        # 최소 크기에서도 넘치면 '…' 로 잘려 화면 안에 들어온다
        lines, sz2 = ca.fit_subtitle_lines(long_line)
        self.assertEqual(sz2, ca.SUB_MIN_SIZE)
        self.assertTrue(lines[0].endswith("…"))
        self.assertLess(len(lines[0]), 90)
        self.assertTrue(ca.subtitle_metrics(lines) ["fits"])

    def test_frame_is_native_1080x1920(self):
        # v2.3.68 — 출력은 2K 1440×2560 (좌표계 1080×1920 유지 · 테스트 이름만 이전 것)
        im = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        self.assertEqual(im.size, (ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H))
        self.assertEqual(im.size, (1440, 2560))
        self.assertEqual(im.mode, "RGB")
        im2 = ca.render_frame(self.sc, self.bg, 6.4, self.tl)
        self.assertEqual(im2.size, (1440, 2560))
        self.assertNotEqual(im.tobytes()[:4000], im2.tobytes()[:4000])

    def test_subtitle_pixels_stay_inside_frame(self):
        from PIL import ImageChops
        sc_nosub = dict(self.sc)
        sc_nosub["beats"] = [dict(b, sub=[]) for b in self.sc["beats"]]
        for t in (1.0, 2.8, 4.8, 7.2, 10.0):
            a = ca.render_frame(self.sc, self.bg, t, self.tl)
            b = ca.render_frame(sc_nosub, self.bg, t, self.tl)
            diff = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 8 else 0)
            bb = diff.getbbox()
            self.assertIsNotNone(bb, "t=%.1f 자막이 그려지지 않았다" % t)
            self.assertGreaterEqual(bb[0], 20, "왼쪽 넘침 t=%.1f %s" % (t, bb))
            self.assertLessEqual(bb[2], int(round(1060 * ca.CUTAWAY_OUT_W / float(ca.W))),
                                 "오른쪽 넘침 t=%.1f %s" % (t, bb))
            self.assertLessEqual(bb[3], ca.CUTAWAY_OUT_H)
            self.assertGreaterEqual(bb[1], 0)

    def test_hud_and_badge_inside_frame(self):
        x0, y0, x1, y1 = ca.HUD_BOX
        self.assertGreaterEqual(x0, 0)
        self.assertLessEqual(x1, ca.W)
        self.assertLessEqual(y1, ca.H)
        d = ca.Dr(self.bg.copy())
        w1 = ca.badge_width(d, "15층 · 8가닥 와이어", "SUSPENSION ROPES", 26)
        self.assertLessEqual(w1, 1042)
        w2 = ca.badge_width(d, "쐐기 브레이크 작동", "GOVERNOR TRIP · 레일 고정", 26)
        self.assertLessEqual(636 + w2, ca.W)


# ================================================================ ④ SFX 0원 합성 (DC 0 · 85Hz 하이패스)
class SfxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.sfx = ca._elev_sfx(ca.DEFAULT_SR)

    def test_sfx_dc_zero_highpass_and_peak(self):
        st = ca.audio_stats(self.sfx, ca.DEFAULT_SR)
        self.assertEqual(self.sfx.shape, (int(12.0 * ca.DEFAULT_SR), 2))
        self.assertLess(abs(st["dc"]), 1e-4)                 # DC 0
        self.assertLess(st["lf80Ratio"], 0.01)               # 80Hz 아래 에너지 < 1% (85Hz 하이패스)
        self.assertAlmostEqual(st["peak"], ca.PEAK_TARGET, delta=0.01)   # 피크 0.62 (-4.1 dBFS)
        self.assertLess(st["peakDbfs"], -3.0)
        self.assertEqual(st["clipped"], 0)                   # 클리핑 0
        self.assertAlmostEqual(st["seconds"], 12.0, places=3)

    def test_sfx_deterministic_stereo_micro_width(self):
        again = ca._elev_sfx(ca.DEFAULT_SR)
        self.assertTrue(np.array_equal(self.sfx, again))
        L, R = self.sfx[:, 0], self.sfx[:, 1]
        self.assertFalse(np.array_equal(L[100:2000], R[100:2000]))   # 미세한 스테레오 폭
        corr = float(np.corrcoef(L, R)[0, 1])
        self.assertGreater(corr, 0.95)

    def test_fft_highpass_attenuates_below_85hz(self):
        sr = ca.DEFAULT_SR
        t = np.arange(sr) / float(sr)
        lo = np.sin(2 * np.pi * 40.0 * t)
        hi = np.sin(2 * np.pi * 300.0 * t)
        lo_f = ca._fft_filter(lo, sr, "high", 85.0, None, 4, zero_phase=True)
        hi_f = ca._fft_filter(hi, sr, "high", 85.0, None, 4, zero_phase=True)
        r_lo = np.sqrt(np.mean(lo_f ** 2)) / np.sqrt(np.mean(lo ** 2))
        r_hi = np.sqrt(np.mean(hi_f ** 2)) / np.sqrt(np.mean(hi ** 2))
        self.assertLess(r_lo, 0.05)       # 40Hz 는 −26 dB 이상 감쇠
        self.assertGreater(r_hi, 0.95)    # 300Hz 는 그대로 통과

    def test_mix_voice_under_sfx_soft_and_no_clipping(self):
        tl = ca.build_timeline(self.sc, [2.2, 1.5, 2.4, 1.9, 2.8])
        sfx_act = ca.warp_audio(self.sfx, tl)
        sr = ca.DEFAULT_SR
        # 성우 자리(비트 시작 + lead)에 0.8초 톤을 얹은 가짜 음성 트랙
        voices = [np.hanning(int(sr * 0.8)) * 0.2 * np.sin(2 * np.pi * 180 * np.arange(int(sr * 0.8)) / sr)
                  for _ in range(5)]
        vt = ca.place_voice(tl, voices, sr)
        self.assertEqual(len(vt), sfx_act.shape[0])
        mix, st = ca.mix_voice_sfx(sfx_act, vt, sr)
        self.assertEqual(mix.shape, sfx_act.shape)
        self.assertAlmostEqual(st["peak"], ca.PEAK_TARGET, delta=0.01)   # 피크 0.62 유지
        self.assertEqual(st["clipped"], 0)
        self.assertLess(abs(st["dc"]), 1e-4)
        self.assertEqual(st["highpassHz"], 85.0)
        self.assertGreater(st["voiceRmsDbfs"], st["sfxBedRmsDbfs"])       # 성우가 위
        self.assertLess(st["sfxBedRmsDbfs"], st["voiceRmsDbfs"] - 6.0)    # SFX 는 아래 조용히
        # 16bit WAV 로 써도 클리핑 0
        tmp = tempfile.mkdtemp(prefix="ca_wav_")
        try:
            p = ca.write_wav(os.path.join(tmp, "m.wav"), mix, sr)
            with wave.open(p, "rb") as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate()), (2, 2, sr))
            back = ca.load_voice_wav(p, sr)
            self.assertAlmostEqual(len(back) / float(sr), len(mix) / float(sr), delta=0.001)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


# ================================================================ ⑤ 원격 명령 · 서버 배선
class RemoteCmdTest(unittest.TestCase):
    def test_kind_and_aliases(self):
        self.assertIn("cutaway_shorts", rc.KINDS)
        for alias in ("cutaway_shorts", "cutaway", "cutaway-shorts", "cutawayshorts",
                      "단면도쇼츠", "단면도 쇼츠", "애니쇼츠"):
            self.assertEqual(rc.KIND_ALIASES.get(alias), "cutaway_shorts", alias)

    def test_parse_payload_keeps_cutaway_fields(self):
        payload = {"approved": True, "commands": [{
            "id": "2026-12-28-cutaway-elevator-shorts-v2367", "kind": "cutaway_shorts",
            "approved": True, "scene": "elevator_safety_drop", "channelId": "algobomyeon",
            "voiceEngine": "gemini", "geminiVoice": "Charon", "publishMode": "youtube_unlisted",
            "upload": True, "title": "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts",
            "description": "설명", "tags": ["엘리베이터", "Shorts"], "minVersion": "2.3.67"}]}
        cmds = rc.parse_payload(payload)
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["kind"], "cutaway_shorts")
        self.assertTrue(c["supported"])
        self.assertTrue(c["approved"])
        self.assertEqual(c["scene"], "elevator_safety_drop")
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertEqual(c["voiceEngine"], "gemini")
        self.assertEqual(c["geminiVoice"], "Charon")
        self.assertEqual(c["action"], "unlisted")
        self.assertTrue(c["upload"])
        self.assertEqual(c["title"], "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts")
        self.assertEqual(c["tags"], ["엘리베이터", "Shorts"])
        self.assertEqual(c["minVersion"], "2.3.67")
        # 모르는 장면·옛 버전은 그대로 드러난다
        self.assertIsNone(rc.clamp_duration_scale("abc"))
        self.assertEqual(rc.clamp_duration_scale(5.0), 2.0)
        label = rc.command_label(c)
        self.assertIn("단면도", label)
        self.assertIn("elevator_safety_drop", label)

    def test_validate_upload_guard_and_modes(self):
        base = {"id": "c1", "kind": "cutaway_shorts", "scene": "elevator_safety_drop"}
        v = ca.validate(dict(base, publishMode="youtube_unlisted"))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "upload_not_allowed")          # upload:true 없으면 절대 안 올림
        v = ca.validate(dict(base, publishMode="youtube_unlisted", upload=True))
        self.assertTrue(v["ok"])
        self.assertEqual(v["action"], "unlisted")
        v = ca.validate(dict(base, publishMode="local"))
        self.assertTrue(v["ok"])
        self.assertEqual(v["action"], "local")
        v = ca.validate(dict(base, publishMode="public", upload=True))
        self.assertEqual(v["action"], "public")
        v = ca.validate(dict(base, publishMode="youtube_schedule", upload=True))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "publish_at_missing")
        v = ca.validate(dict(base, publishMode="youtube_schedule", upload=True,
                             publishAt="2026-12-29T18:30:00+09:00"))
        self.assertTrue(v["ok"])
        self.assertEqual(v["action"], "scheduled")
        v = ca.validate(dict(base, publishMode="teleport", upload=True))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "unsupported_publish_mode")
        v = ca.validate(dict(base, scene="no_such_scene", upload=True))
        self.assertFalse(v["ok"])
        self.assertEqual(v["code"], "unknown_scene")
        v = ca.validate(dict(base, kind="audio_fix"))
        self.assertEqual(v["code"], "wrong_kind")
        v = ca.validate(dict(id="c2", kind="cutaway_shorts", upload=True))   # scene 생략 → 기본 장면
        self.assertTrue(v["ok"])
        self.assertEqual(v["scene"], "elevator_safety_drop")
        self.assertEqual(v["action"], "unlisted")

    def test_server_wiring_and_zero_cost(self):
        src = _read("서버.py")
        self.assertIn("def _remote_cutaway_shorts_task(cmd):", src)
        self.assertIn('if kind == "cutaway_shorts":', src)
        self.assertIn("from engine import cutaway_anim as ca_mod", src)
        self.assertIn("yt_mod.upload_shorts(", src)
        mod = _read("engine/cutaway_anim.py")
        self.assertIn("free_only=True", mod)               # 무료 Gemini TTS 풀만
        self.assertIn("0원", mod)
        self.assertIn("Pillow", mod)
        self.assertIn("ffmpeg", mod)
        self.assertNotIn("paidGeminiKey", mod)
        self.assertNotIn("typecast_tts", mod)
        self.assertNotIn("import typecast", mod)
        self.assertNotIn("elevenlabs", mod.lower())
        # 서버는 Typecast·유료 키를 부르지 않는다
        block = src[src.index("def _remote_cutaway_shorts_task(cmd):"):]
        block = block[:block.index("def _remote_execute(cmd):")]
        self.assertNotIn("typecast", block.lower())
        # 무거운 새 의존성 없음 (numpy·PIL·표준 라이브러리만)
        imports = re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)", mod, re.M)
        heavy = {"cv2", "moviepy", "requests", "imageio", "matplotlib", "torch", "playwright"}
        for name in imports:
            self.assertNotIn(name.split(".")[0], heavy, name)


# ================================================================ ⑥ run() — 성우 타임라인 · 렌더 · 업로드
class RunTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ca_run_")
        self.sc = ca.get_scene("elevator_safety_drop")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _status_ok(self, mode, ch_arg):
        return {"connected": True, "state": "ok"}

    def _token_reader(self, mode, ch_arg):
        return {"channel": {"id": "UCDzu0AlMNMF4VlOR70bCafA", "title": "알고보면 TV"}}

    def _cmd(self, **kw):
        c = {"id": "test-cutaway-001", "kind": "cutaway_shorts", "approved": True,
             "scene": "elevator_safety_drop", "channelId": "algobomyeon",
             "voiceEngine": "gemini", "geminiVoice": "Charon", "upload": True,
             "publishMode": "youtube_unlisted"}
        c.update(kw)
        return c

    def test_tts_timeline_scales_to_voice_lengths(self):
        durs = [0.50, 0.40, 0.60, 0.50, 0.70]
        seen = []

        def fake_synth(text, out, voice):
            i = len(seen)
            seen.append((text, voice, os.path.basename(out)))
            return _write_tone_wav(out, durs[i])

        res = ca.run(self._cmd(publishMode="local"), settings={}, base=self.tmp,
                     synth_fn=fake_synth, publish_preview=False, render=False)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "rendered")
        self.assertEqual(len(seen), 5)
        self.assertTrue(all(v == "Charon" for _t, v, _f in seen))
        self.assertEqual([f for _t, _v, f in seen], ["컷_01.wav", "컷_02.wav", "컷_03.wav", "컷_04.wav", "컷_05.wav"])
        rep = res["report"]
        exp = ca.build_timeline(self.sc, durs)
        self.assertEqual(rep["timeline"]["actualEdges"], [round(x, 4) for x in exp.actual_edges])
        self.assertAlmostEqual(rep["duration"], exp.total, places=2)
        self.assertEqual(rep["voiceEngine"], "gemini")
        self.assertEqual(rep["voice"], "Charon")
        self.assertEqual(rep["paidApiCalls"], 0)
        self.assertEqual(rep["paidWon"], 0)
        self.assertEqual([b["voiceSeconds"] for b in rep["beats"]], [round(x, 4) for x in durs])
        # 이후 비트의 자막 창은 스케일된 타임라인 안
        for i in range(5):
            s, e = ca.beat_sub_window(exp, self.sc, i)
            self.assertGreaterEqual(s, exp.actual_edges[i] - 1e-9)
            self.assertLessEqual(e, exp.actual_edges[i + 1] + 1e-9)
        # 오디오: 피크 0.62 · 클리핑 0 · DC 0 · 성우가 SFX 위
        au = rep["audio"]
        self.assertAlmostEqual(au["peak"], ca.PEAK_TARGET, delta=0.01)
        self.assertEqual(au["clipped"], 0)
        self.assertLess(abs(au["dc"]), 1e-4)
        self.assertGreater(au["voiceRmsDbfs"], au["sfxBedRmsDbfs"])
        # 파일: wav 는 타임라인 길이, mp4 는 아직 없음(render=False)
        d = os.path.join(self.tmp, ca.OUT_SUBDIR, "test-cutaway-001")
        self.assertTrue(os.path.isfile(os.path.join(d, ca.WAV_NAME)))
        self.assertFalse(os.path.isfile(os.path.join(d, ca.MP4_NAME)))
        wav = ca.load_voice_wav(os.path.join(d, ca.WAV_NAME), ca.DEFAULT_SR)
        self.assertAlmostEqual(len(wav) / float(ca.DEFAULT_SR), exp.total, delta=0.02)
        self.assertEqual(rep["upload"]["status"], "local")
        self.assertTrue(os.path.isfile(os.path.join(d, ca.REPORT_JSON)))
        self.assertTrue(os.path.isfile(os.path.join(d, ca.REPORT_MD)))

    def test_tts_failure_stops_cleanly(self):
        def bad_synth(text, out, voice):
            raise RuntimeError("Gemini 키가 없습니다")

        res = ca.run(self._cmd(publishMode="local"), settings={}, base=self.tmp,
                     synth_fn=bad_synth, publish_preview=False, render=False)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "tts_failed")
        self.assertIn("Gemini 키가 없습니다", res["error"])

    def test_full_render_upload_and_ledger(self):
        tl = ca.build_timeline(self.sc).scaled(0.14)      # 1.68초 = 51프레임 (빠른 시험)
        calls = []

        def upload_fn(path, title, desc, tags, privacy, publish_at, token, log):
            calls.append({"path": path, "title": title, "desc": desc, "tags": list(tags or []),
                          "privacy": privacy, "publish_at": publish_at, "token": token})
            return {"videoId": "TESTVID001", "url": "https://youtu.be/TESTVID001", "privacy": privacy}

        cmd = self._cmd(title="8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts")
        res = ca.run(cmd, settings={}, base=self.tmp, status_fn=self._status_ok,
                     token_reader=self._token_reader, token_fn=lambda m, c: "TOK",
                     upload_fn=upload_fn, publish_preview=False, timeline=tl,
                     render_opts={"crf": "32", "preset": "ultrafast"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["code"], "published")
        self.assertEqual(res["videoId"], "TESTVID001")
        self.assertEqual(res["url"], "https://youtu.be/TESTVID001")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["privacy"], "unlisted")             # youtube_unlisted
        self.assertEqual(calls[0]["title"], "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts")
        self.assertEqual(calls[0]["token"], "TOK")
        self.assertIsNone(calls[0]["publish_at"])
        self.assertIn("#Shorts", calls[0]["desc"])
        self.assertIn("엘리베이터", calls[0]["tags"])
        rep = res["report"]
        self.assertEqual(rep["video"]["width"], ca.CUTAWAY_OUT_W)
        self.assertEqual(rep["video"]["height"], ca.CUTAWAY_OUT_H)
        self.assertEqual(rep["video"]["frames"], int(round(tl.total * ca.FPS)))
        d = os.path.join(self.tmp, ca.OUT_SUBDIR, "test-cutaway-001")
        mp4 = os.path.join(d, ca.MP4_NAME)
        self.assertTrue(os.path.isfile(mp4))
        self.assertTrue(os.path.isfile(os.path.join(d, ca.SHEET_NAME)))
        info = _probe(mp4)
        streams = info.get("streams") or []
        v = [s for s in streams if s.get("codec_type") == "video"][0]
        a = [s for s in streams if s.get("codec_type") == "audio"][0]
        self.assertEqual((int(v["width"]), int(v["height"])),
                         (ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H))                 # 2K 9:16 (v2.3.68)
        self.assertEqual(v["r_frame_rate"], "30/1")
        self.assertTrue(a)                                                     # 성우+SFX 소리 포함
        self.assertAlmostEqual(float(info["format"]["duration"]), tl.total, delta=0.15)
        # 원장 기록 → 같은 명령 id 다시 실행하면 업로드 없이 건너뜀
        led = ca.load_ledger(ca.ledger_path(self.tmp))
        self.assertIn("test-cutaway-001", led)
        self.assertEqual(led["test-cutaway-001"]["url"], "https://youtu.be/TESTVID001")
        res2 = ca.run(cmd, settings={}, base=self.tmp, status_fn=self._status_ok,
                      token_reader=self._token_reader, token_fn=lambda m, c: "TOK",
                      upload_fn=upload_fn, publish_preview=False, timeline=tl,
                      render_opts={"crf": "32", "preset": "ultrafast"})
        self.assertTrue(res2["ok"])
        self.assertTrue(res2.get("skipped"))
        self.assertEqual(res2["code"], "already_done")
        self.assertEqual(len(calls), 1)

    def test_upload_oauth_guards(self):
        tl = ca.build_timeline(self.sc).scaled(0.14)
        base_kw = dict(settings={}, base=self.tmp, publish_preview=False, timeline=tl,
                       render=False)
        # 1) upload:true 없음
        res = ca.run(self._cmd(upload=False), **base_kw)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_not_allowed")
        # 2) OAuth 만료
        res = ca.run(self._cmd(id="t-oauth-1"), status_fn=lambda m, c: {"connected": False, "state": "expired", "reason": "만료"},
                     token_reader=self._token_reader, token_fn=lambda m, c: "TOK",
                     upload_fn=lambda *a: {"videoId": "X"}, **base_kw)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_expired")
        # 3) 다른 채널 토큰
        res = ca.run(self._cmd(id="t-oauth-2"), status_fn=self._status_ok,
                     token_reader=lambda m, c: {"channel": {"id": "OTHER_CHANNEL"}},
                     token_fn=lambda m, c: "TOK", upload_fn=lambda *a: {"videoId": "X"}, **base_kw)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "oauth_channel_mismatch")
        # 4) 업로더 응답에 videoId 없음 (render=False 라 올릴 파일을 미리 놓아 둔다)
        d3 = os.path.join(self.tmp, ca.OUT_SUBDIR, "t-oauth-3")
        os.makedirs(d3, exist_ok=True)
        with open(os.path.join(d3, ca.MP4_NAME), "wb") as f:
            f.write(b"dummy")
        res = ca.run(self._cmd(id="t-oauth-3"), status_fn=self._status_ok,
                     token_reader=self._token_reader, token_fn=lambda m, c: "TOK",
                     upload_fn=lambda *a: {"error": "quota"}, **base_kw)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "upload_failed")


# ================================================================ ⑦ 버전 2.3.67 · zip · 회귀 가드
class VersionTest(unittest.TestCase):
    def test_version_is_2367_everywhere(self):
        # v2.3.68 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 67))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.67 자세히", readme)
        # 이전 버전 시험(test_v2362)이 version.json 에서 찾는 audio_fix 문구 유지
        self.assertIn("audio_fix", json.dumps(v, ensure_ascii=False))

    def test_release_zip_exists_matches_sha256_and_has_module(self):
        v = json.loads(_read("version.json"))
        zp = os.path.join(ROOT, "history-maker-%s.zip" % version_mod.VERSION)
        self.assertTrue(os.path.isfile(zp), os.path.basename(zp) + " 이 저장소 루트에 없습니다")
        h = hashlib.sha256()
        with open(zp, "rb") as f:
            for chunk in iter(lambda: f.read(262144), b""):
                h.update(chunk)
        self.assertEqual(h.hexdigest(), v["sha256"])
        self.assertEqual(os.path.getsize(zp), int(v["size"]))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
            self.assertIn("히스토리메이커/engine/cutaway_anim.py", names)
            self.assertIn("히스토리메이커/engine/version.py", names)
            self.assertIn("히스토리메이커/engine/remote_cmd.py", names)
            self.assertIn("히스토리메이커/서버.py", names)
            ver_src = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % version_mod.VERSION, ver_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))

    def test_previous_features_intact(self):
        # v2.3.66 모션그래픽 · comment_reply 자기 답글 가드 · quality_guard · 이전 원격 명령 유지
        self.assertIn("def build_moneycheck_motion", _read("engine/motion_gfx.py"))
        self.assertIn("def callout_motion", _read("engine/motion_gfx.py"))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "engine", "comment_reply.py")))
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "engine", "quality_guard.py")))
        for k in ("audio_fix", "voice_sample", "reassemble", "repack", "reshorts_task",
                  "upload_task", "cutaway_shorts"):
            self.assertIn(k, rc.KINDS)


if __name__ == "__main__":
    unittest.main()
