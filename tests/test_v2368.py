# -*- coding: utf-8 -*-
"""v2.3.68 — 🔍 2K 칼선명 업그레이드 (1440×2560 · CRF 15 · 그레인 0 · 설명란 AI 표시).

    python -m unittest tests.test_v2368 -v

성재님 지적: `yMzn0jXyyiA`(v2.3.67)를 보고 "화질이 별로야" · "선명해야지"
→ ① 2K(1440×2560) + 노이즈 제거 + CRF 15 로 다시 굽기 (추천 · 0원 · 유료 API 0회)

검증 핵심
· 2K 출력 — CUTAWAY_OUT_W/H = 1440×2560 · 좌표계 W/H = 1080×1920 유지 · SS=3 슈퍼샘플 → LANCZOS.
· 그레인 제거 — GRAIN False · make_grain() 0 · 배경 평탄 영역 노이즈 없음.
· 고화질 인코딩 — CRF 15 · preset slow · tune animation · High@5.1 · yuv420p · bt709 · unsharp 3:3:0.35.
· 실제 ffmpeg 렌더 결과를 ffprobe 로: 1440×2560 · High · level 51 · yuv420p · bt709 · 30fps · AAC 48k.
· 설명란 AI 합성 표시 — 기본 설명란 끝에 포함 · with_ai_disclosure · 유튜브 가이드 경고 사라짐.
· 버전 2.3.68 — version.py / version.json / zip sha256 / README · 이전 기능 그대로.
· 추가 비용 0원 — 유료 API 0회.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np                        # noqa: E402
from PIL import Image                     # noqa: E402

from engine import cutaway_anim as ca     # noqa: E402
from engine import remote_cmd as rc       # noqa: E402
from engine import util                   # noqa: E402
from engine import version as version_mod  # noqa: E402
from engine import youtube_upload as yt   # noqa: E402

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _probe(path):
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,profile,level,width,height,pix_fmt,"
                        "color_space,r_frame_rate,sample_rate,channels,bit_rate:"
                        "format=duration,size,bit_rate",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


def _write_tone_wav(path, seconds, sr=48000, freq=220.0, amp=0.12):
    import wave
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


def _flat_patch_noise(im, box):
    """평탄한 배경 영역의 이웃 픽셀 차이(노이즈) → 0에 가까울수록 깨끗."""
    a = np.asarray(im.crop(box).convert("L"), dtype=np.float32)
    d = np.abs(np.diff(a, axis=1))
    return {"median": float(np.median(d)), "mean": float(np.mean(d)),
            "frac_gt2": float((d > 2).mean())}


# ================================================================ ① 2K 출력 · 슈퍼샘플 · 그레인 제거
class ResolutionAndQualityTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_out_is_2k_and_coords_stay_1080(self):
        # 좌표계는 그대로 1080×1920 — 기존 장면·자막·배지 좌표 호환
        self.assertEqual((ca.W, ca.H), (1080, 1920))
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))
        self.assertEqual((ca.OUT_W, ca.OUT_H), (1440, 2560))
        self.assertEqual(ca.CUTAWAY_OUT_W * 16, ca.CUTAWAY_OUT_H * 9)   # 9:16
        self.assertGreaterEqual(ca.SS, 3)                               # 3배 슈퍼샘플
        self.assertEqual((ca.CW, ca.CH), (ca.W * ca.SS + 2 * ca.PAD, ca.H * ca.SS + 2 * ca.PAD))

    def test_frame_is_2k_rgb(self):
        im = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        self.assertEqual(im.size, (1440, 2560))
        self.assertEqual(im.mode, "RGB")
        im2 = ca.render_frame(self.sc, self.bg, 6.4, self.tl)
        self.assertEqual(im2.size, (1440, 2560))
        self.assertNotEqual(im.tobytes()[:4000], im2.tobytes()[:4000])

    def test_grain_removed(self):
        self.assertIs(ca.GRAIN, False)
        g = ca.make_grain()
        self.assertEqual(g.shape, (ca.CH, ca.CW))
        self.assertEqual(int(np.abs(g).max()), 0)                     # 노이즈 0
        # 배경 평탄 영역(종이 바탕) — 노이즈 0(중앙값 0) · 점선 무늬 가장자리만 소수
        nt = _flat_patch_noise(self.bg, (200, 200, 500, 500))
        self.assertLessEqual(nt["median"], 0.5)
        self.assertLess(nt["frac_gt2"], 0.05)          # 예전 그레인은 77% 가 ±2 이상
        self.assertLess(nt["mean"], 2.5)                # 예전 그레인은 평균 8.3
        # 글자 영역은 여전히 진하게(선명) 찍힌다
        arr = np.asarray(self.bg.convert("L"))
        self.assertLess(int(arr.min()), 80)

    def test_encode_settings_are_crf15_slow_tune_animation(self):
        # v2.3.69 — 더 분명하게: CRF 14 · unsharp 0.55 (이 시험은 현재 인코딩 설정을 확인한다)
        self.assertEqual(ca.CRF, "14")
        self.assertEqual(ca.PRESET, "slow")
        self.assertEqual(ca.TUNE, "animation")
        self.assertEqual(ca.X264_LEVEL, "5.1")
        src = _read("engine/cutaway_anim.py")
        self.assertIn('"unsharp=3:3:0.55:3:3:0.0"', src)
        self.assertIn('"-tune"', src)
        self.assertIn('"-profile:v", "high"', src)
        for tag in ("-colorspace", "bt709", "-color_primaries", "-color_trc", "-color_range"):
            self.assertIn(tag, ca.COLOR_TAGS)
        self.assertEqual(ca.COLOR_TAGS.count("bt709"), 3)
        self.assertIn("yuv420p", src)

    def test_subtitle_region_sharp_edges(self):
        # 자막이 그려진 프레임에서 자막 글자 영역의 어두운 캡슐-흰 글씨 명암 차이가 크다(뭉개짐 없음)
        im = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        a = np.asarray(im.convert("L"), dtype=np.float32)
        # v2.3.77 — 안전 영역 캡슐 자막이 유튜브 쇼츠 UI 위(SUB_BOTTOM=1190 · 1080×1920)로 올라갔다
        _s = ca.CUTAWAY_OUT_H / float(ca.H)
        _y1 = int((ca.SUB_BOTTOM + 2) * _s)
        patch = a[_y1 - 190:_y1, int(340):int(1100)]
        self.assertLess(float(patch.min()), 80.0)        # 진한 글자
        self.assertGreater(float(patch.max()), 220.0)    # 밝은 바탕
        # 글자 가장자리 기울기(선명도) — 10~90 백분위 차이가 충분히 큼
        self.assertGreater(float(np.percentile(patch, 98) - np.percentile(patch, 2)), 150.0)


# ================================================================ ② 실제 렌더 (ffmpeg · ffprobe)
class Render2KTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca2368_render_")
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.build_timeline(cls.sc).scaled(0.10)      # 1.2초 = 36프레임 (빠른 시험)
        cls.bg = ca.build_bg(cls.sc)
        cls.wav = os.path.join(cls.tmp, "a.wav")
        ca.write_wav(cls.wav, ca._elev_sfx(ca.DEFAULT_SR)[:int(cls.tl.total * ca.DEFAULT_SR)],
                     ca.DEFAULT_SR)
        cls.mp4 = os.path.join(cls.tmp, "v.mp4")
        cls.info = ca.render_video(cls.sc, cls.bg, cls.tl, cls.mp4, cls.wav, FFMPEG,
                                   total_seconds=cls.tl.total)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_video_file_is_2k_h264_high51_bt709(self):
        self.assertTrue(os.path.isfile(self.mp4))
        info = _probe(self.mp4)
        streams = info.get("streams") or []
        v = [s for s in streams if s.get("codec_type") == "video"][0]
        a = [s for s in streams if s.get("codec_type") == "audio"][0]
        self.assertEqual(v["codec_name"], "h264")
        self.assertEqual(v["profile"], "High")
        self.assertEqual(int(v["level"]), 51)                # High@5.1
        self.assertEqual((int(v["width"]), int(v["height"])), (1440, 2560))
        self.assertEqual(v["pix_fmt"], "yuv420p")
        self.assertEqual(v["color_space"], "bt709")
        self.assertEqual(v["r_frame_rate"], "30/1")
        self.assertEqual(a["codec_name"], "aac")
        self.assertEqual(int(a["sample_rate"]), 48000)
        self.assertEqual(int(a["channels"]), 2)
        self.assertAlmostEqual(float(info["format"]["duration"]), self.tl.total, delta=0.15)

    def test_render_info_reports_bitrate_and_settings(self):
        self.assertEqual(self.info["width"], 1440)
        self.assertEqual(self.info["height"], 2560)
        self.assertEqual(self.info["frames"], int(round(self.tl.total * ca.FPS)))
        self.assertEqual(self.info["crf"], "14")
        self.assertEqual(self.info["preset"], "slow")
        self.assertEqual(self.info["tune"], "animation")
        self.assertEqual(self.info["level"], "5.1")
        self.assertEqual(self.info["pixFmt"], "yuv420p")
        self.assertEqual(self.info["supersample"], 3)
        self.assertIs(self.info["grain"], False)
        self.assertEqual(self.info["colorspace"], "bt709")
        self.assertEqual(self.info["bytes"], os.path.getsize(self.mp4))
        self.assertGreater(self.info["bitrateKbps"], 1000.0)      # CRF 15 고화질
        self.assertLess(self.info["bitrateKbps"], 40000.0)

    def test_contact_sheet_from_2k_frames(self):
        out = os.path.join(self.tmp, "sheet.jpg")
        sheet = ca.make_contact_sheet(self.sc, self.bg, self.tl, out)
        self.assertTrue(os.path.isfile(out))
        self.assertEqual((sheet["width"], sheet["height"]), (360 * 3, 640 * 2))


# ================================================================ ③ 설명란 AI 합성 표시
class AiDisclosureTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ca2368_disc_")
        self.sc = ca.get_scene("elevator_safety_drop")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _status_ok(self, mode, ch_arg):
        return {"connected": True, "state": "ok"}

    def _token_reader(self, mode, ch_arg):
        return {"channel": {"id": "UCDzu0AlMNMF4VlOR70bCafA", "title": "알고보면 TV"}}

    def test_default_description_has_ai_disclosure_at_end(self):
        d = self.sc["default_description"]
        self.assertIn(ca.AI_DISCLOSURE, d)
        self.assertTrue(d.rstrip().endswith(ca.AI_DISCLOSURE))
        self.assertEqual(ca.AI_DISCLOSURE,
                         "※ 본 영상은 자체 제작 2D 단면도 애니메이션과 AI 합성 음성으로 제작되었습니다.")
        self.assertIn("AI 합성 음성", ca.AI_DISCLOSURE)

    def test_with_ai_disclosure_appends_once(self):
        self.assertEqual(ca.with_ai_disclosure("설명"), "설명\n\n" + ca.AI_DISCLOSURE)
        once = ca.with_ai_disclosure("설명")
        self.assertEqual(ca.with_ai_disclosure(once), once)          # 두 번 붙이지 않음
        self.assertEqual(ca.with_ai_disclosure(""), ca.AI_DISCLOSURE)
        self.assertEqual(ca.with_ai_disclosure(None), ca.AI_DISCLOSURE)

    def test_youtube_metadata_check_no_ai_warning(self):
        res = yt.validate_metadata(self.sc["default_title"], self.sc["default_description"],
                                   self.sc["tags"])
        self.assertFalse(any("AI" in w or "합성" in w for w in res["warnings"]), res["warnings"])

    def test_run_report_description_contains_disclosure(self):
        def fake_synth(text, out, voice):
            return _write_tone_wav(out, 0.3)

        cmd = {"id": "test-cutaway-2368-disc", "kind": "cutaway_shorts", "approved": True,
               "scene": "elevator_safety_drop", "channelId": "algobomyeon",
               "voiceEngine": "gemini", "geminiVoice": "Charon", "upload": True,
               "publishMode": "local", "description": "커스텀 설명"}
        res = ca.run(cmd, settings={}, base=self.tmp, synth_fn=fake_synth,
                     publish_preview=False, render=False)
        self.assertTrue(res["ok"], res)
        rep = res["report"]
        self.assertTrue(rep["description"].endswith(ca.AI_DISCLOSURE))
        self.assertTrue(rep["description"].startswith("커스텀 설명"))
        self.assertEqual(rep["aiDisclosure"], ca.AI_DISCLOSURE)
        self.assertEqual((rep["width"], rep["height"]), (1440, 2560))
        self.assertEqual(rep["paidWon"], 0)
        md = ca.report_markdown(rep)
        self.assertIn("1440×2560", md)
        self.assertIn("CRF 14", md)

    def test_run_default_description_has_disclosure(self):
        def fake_synth(text, out, voice):
            return _write_tone_wav(out, 0.3)

        cmd = {"id": "test-cutaway-2368-def", "kind": "cutaway_shorts", "approved": True,
               "scene": "elevator_safety_drop", "channelId": "algobomyeon",
               "voiceEngine": "gemini", "geminiVoice": "Charon", "upload": True,
               "publishMode": "local"}
        res = ca.run(cmd, settings={}, base=self.tmp, synth_fn=fake_synth,
                     publish_preview=False, render=False)
        self.assertTrue(res["ok"], res)
        self.assertIn(ca.AI_DISCLOSURE, res["report"]["description"])


# ================================================================ ④ 버전 2.3.68 · zip · 회귀 가드
class VersionTest(unittest.TestCase):
    def test_version_is_2368_everywhere(self):
        # v2.3.69 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 68))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        self.assertIn("1440×2560", notes)
        self.assertIn("CRF 14", notes)
        self.assertIn("audio_fix", notes)             # 이전 시험이 찾는 문구 유지
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.68 자세히", readme)
        self.assertIn("## v2.3.67 자세히", readme)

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
            self.assertIn("히스토리메이커/tests/test_v2368.py", names)
            ver_src = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % version_mod.VERSION, ver_src)
            ca_src = z.read("히스토리메이커/engine/cutaway_anim.py").decode("utf-8")
            self.assertIn("CUTAWAY_OUT_W, CUTAWAY_OUT_H = 1440, 2560", ca_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))

    def test_previous_features_intact(self):
        self.assertIn("cutaway_shorts", rc.KINDS)
        self.assertIn("def _remote_cutaway_shorts_task(cmd):", _read("서버.py"))
        self.assertIn('if kind == "cutaway_shorts":', _read("서버.py"))
        mod = _read("engine/cutaway_anim.py")
        for fn in ("def register_scene(", "def build_timeline(", "def mix_voice_sfx(",
                   "def render_video(", "def make_contact_sheet(", "def run(",
                   "def with_ai_disclosure("):
            self.assertIn(fn, mod)
        self.assertNotIn("paidGeminiKey", mod)
        self.assertNotIn("typecast_tts", mod)
        self.assertNotIn("import typecast", mod)
        self.assertNotIn("elevenlabs", mod.lower())
        self.assertIn("free_only=True", mod)         # 0원 무료 Gemini TTS 풀만


if __name__ == "__main__":
    unittest.main()
