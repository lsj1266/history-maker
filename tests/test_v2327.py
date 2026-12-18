# -*- coding: utf-8 -*-
"""v2.3.27 — 🎙️ Gemini 성우(유료) 정상 동작 · 🖼️ 비슷한 그림(같은 화면 반복) 차단.

2026-12-18 인경궁 유료 그림에 대해 성재님:
  \"유료라 화질이다르네. 근데 같은화면반복되는게있어. 음성붙여서 유튜브올려봐.\"
  ① 검수보고·제작로그: Gemini 성우가 `400 Voice name ko-kr-advisor-1 is not supported` 로
     거부돼 성우 전체가 edge-tts 로 폴백됐다(확장 보이스 라이브러리에서 찾은 이름을 그대로 씀).
  ② 그림 25장은 해시 중복 0 이었지만, 붉은 왕·궁궐 전각처럼 비슷한 장면이 이어져
     유료 그림이 구도까지 비슷하게 나와 '같은 화면 반복'처럼 보였다.
  → 받는 성우 이름만 쓰고 400 성우 거부면 기본 성우로 재시도 · 유료 그림은 앵글을 돌리고
    지각해시가 가까우면 다른 구도로 다시 그린다.

    python -m unittest tests.test_v2327 -v
"""
import base64
import json
import os
import random
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import gemini_tts as gtts_mod      # noqa: E402
from engine import images as img_mod           # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import version as version_mod      # noqa: E402


class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2327(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 27))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_version(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])


class GeminiVoiceFixTest(unittest.TestCase):
    def test_prebuilt_voice_validation(self):
        self.assertTrue(gtts_mod.is_prebuilt_voice("Charon"))
        self.assertTrue(gtts_mod.is_prebuilt_voice("Alnilam"))
        self.assertTrue(gtts_mod.is_prebuilt_voice("achernar"))
        self.assertFalse(gtts_mod.is_prebuilt_voice("ko-kr-advisor-1"))
        self.assertFalse(gtts_mod.is_prebuilt_voice(""))

    def test_korean_voice_rejects_expanded_library_id(self):
        # 설정에 남은 잘못된 이름(ko-kr-advisor-1)은 무시 → 기본 성우를 쓴다
        self.assertEqual(gtts_mod.korean_voice_or_default({"geminiKoVoice": "ko-kr-advisor-1"}, "k"), "")
        self.assertEqual(gtts_mod.korean_voice_or_default({"geminiKoVoice": "Charon"}, "k"), "Charon")
        with mock.patch.object(gtts_mod, "discover_korean_voice", return_value="ko-kr-advisor-1"):
            self.assertEqual(gtts_mod.korean_voice_or_default({}, "k"), "")
        with mock.patch.object(gtts_mod, "discover_korean_voice", return_value="alnilam"):
            self.assertEqual(gtts_mod.korean_voice_or_default({}, "k"), "Alnilam")

    def test_voice_for_profile_ignores_bad_setting(self):
        self.assertEqual(gtts_mod.voice_for_profile("doc_male_calm", {"geminiVoice": "ko-kr-advisor-1"}), "Charon")
        self.assertEqual(gtts_mod.voice_for_profile("doc_male_calm", {"geminiVoice": "Alnilam"}), "Alnilam")

    def test_synthesize_retries_with_default_voice_on_voice_400(self):
        tmp = tempfile.mkdtemp(prefix="hm2327_")
        out = os.path.join(tmp, "a.wav")
        calls = []
        wav = b"RIFF" + b"\x00" * 1400

        def fake_post(path, payload, key, timeout=gtts_mod.TIMEOUT):
            body = json.dumps(payload, ensure_ascii=False)
            calls.append(body)
            if "Charon" in body:
                raise gtts_mod.GeminiTTSError(
                    "Gemini TTS 실패 (400): Voice name Charon is not supported. "
                    "Allowed voice names are: achernar, achird, algenib", status=400)
            return {"output": [{"type": "audio", "data": base64.b64encode(wav).decode()}]}

        logs = []
        try:
            with mock.patch.object(gtts_mod, "_post", fake_post):
                p = gtts_mod.synthesize(
                    "잠드는 밤, 조용한 궁궐 이야기를 시작합니다.", out,
                    settings={"geminiKeys": ["k1"], "paidGeminiKey": "pk",
                              "voiceProfile": "doc_male_deep"},
                    ffmpeg=None, log=logs.append, voice="Charon")
            self.assertTrue(os.path.isfile(p))
            # 이 모델이 받지 않은 성우(Charon) → 프로파일 기본 성우(Alnilam)로 다시 부른다
            self.assertTrue(any("Charon" in c for c in calls))
            self.assertTrue(any("Alnilam" in c for c in calls))
            self.assertTrue(os.path.getsize(p) > 1000)
            self.assertTrue(any("Alnilam" in m for m in logs))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_invalid_voice_name_is_replaced_before_calling(self):
        tmp = tempfile.mkdtemp(prefix="hm2327_")
        out = os.path.join(tmp, "b.wav")
        calls = []
        wav = b"RIFF" + b"\x00" * 1400

        def fake_post(path, payload, key, timeout=gtts_mod.TIMEOUT):
            calls.append(json.dumps(payload, ensure_ascii=False))
            return {"output": [{"type": "audio", "data": base64.b64encode(wav).decode()}]}

        logs = []
        try:
            with mock.patch.object(gtts_mod, "_post", fake_post):
                p = gtts_mod.synthesize(
                    "잠드는 밤 이야기입니다.", out,
                    settings={"geminiKeys": ["k1"], "voiceProfile": "doc_male_calm"},
                    ffmpeg=None, log=logs.append, voice="ko-kr-advisor-1")
            self.assertTrue(os.path.isfile(p))
            self.assertFalse(any("ko-kr-advisor-1" in c for c in calls))
            self.assertTrue(all("Charon" in c for c in calls))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


def _blocks(path, seed, bright=1.0, size=(320, 180)):
    """시험용 그림 — 씨앗마다 전혀 다른 블록 배치(지각해시가 서로 멀다)."""
    from PIL import Image, ImageDraw, ImageEnhance
    im = Image.new("RGB", size, (12, 18, 26))
    d = ImageDraw.Draw(im)
    rnd = random.Random(seed)
    for _ in range(45):
        x = rnd.randint(0, size[0] - 8)
        y = rnd.randint(0, size[1] - 8)
        w = rnd.randint(6, 70)
        h = rnd.randint(6, 70)
        d.rectangle([x, y, min(size[0] - 1, x + w), min(size[1] - 1, y + h)],
                    fill=tuple(rnd.randint(0, 255) for _ in range(3)))
    if bright != 1.0:
        im = ImageEnhance.Brightness(im).enhance(bright)
    im.save(path, "JPEG", quality=92)
    return path


class ImageSimilarityGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2327img_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_similar_stats_finds_near_duplicate_pairs(self):
        a = _blocks(os.path.join(self.tmp, "a.jpg"), 11)
        b = _blocks(os.path.join(self.tmp, "b.jpg"), 11, bright=1.04)   # 같은 구도, 밝기만 다름
        c = _blocks(os.path.join(self.tmp, "c.jpg"), 777)
        recs = [{"path": a}, {"path": b}, {"path": c}]
        st = img_mod.similar_stats_records(recs, max_dist=10)
        self.assertGreaterEqual(st["count"], 1)
        self.assertIn(1, st["scenes"])
        self.assertTrue(all(not (i == 0 and j == 2) for i, j, _d in st["pairs"]))

    def test_paid_prompts_rotate_angle_and_staging(self):
        prompts = []
        lock = __import__("threading").Lock()

        def fake_gen(prompt, path, key, model=None, aspect=None, log=None, **kw):
            with lock:
                prompts.append(prompt)
                n = len(prompts)
            _blocks(path, 1000 + n * 37)
            return path

        scenes = [{"heading": "장면 %d" % (i + 1),
                   "imagePromptEn": "the year 1617 in Joseon Korea, a palace hall, a king in red robe",
                   "keyword_ko": "궁궐", "keyword_en": "palace", "shot": ""} for i in range(6)]
        with mock.patch.object(img_mod.media, "generate_image", fake_gen):
            out = img_mod._generate_paid(
                scenes, self.tmp, "m", "k", list(range(6)), log=lambda *_: None, progress=None,
                stats={}, should_stop=None, mode="history", preset="")
        self.assertEqual(len(out), 6)
        self.assertEqual(len(prompts), 6)
        joined = " ".join(prompts)
        for i in range(6):
            self.assertEqual(sum(1 for p in prompts if "unique framing for scene %d only" % (i + 1) in p), 1)
        self.assertIn("wide establishing shot", joined)
        self.assertIn("low angle shot", joined)
        # 같은 프롬프트가 두 번 나오지 않는다
        self.assertEqual(len(set(prompts)), 6)

    def test_similar_scene_is_regenerated_with_variant(self):
        base = _blocks(os.path.join(self.tmp, "scene_001.jpg"), 5)
        twin = _blocks(os.path.join(self.tmp, "scene_002.jpg"), 5, bright=1.05)
        other = _blocks(os.path.join(self.tmp, "scene_003.jpg"), 900)
        out = {0: {"path": base}, 1: {"path": twin}, 2: {"path": other}}
        stats = {}
        calls = []

        def fake_gen(prompt, path, key, model=None, aspect=None, log=None, **kw):
            calls.append(prompt)
            _blocks(path, 424242)
            return path

        scenes = [{"heading": "a", "imagePromptEn": "the year 1617 in Joseon Korea, scene %d" % i,
                   "shot": ""} for i in range(3)]
        with mock.patch.object(img_mod.media, "generate_image", fake_gen):
            fixed = img_mod._regenerate_paid_similar(
                scenes, self.tmp, "m", "k", out, log=lambda *_: None, max_dist=10, max_tries=1,
                mode="history", preset="", stats=stats)
        self.assertEqual(fixed, 1)
        self.assertEqual(stats.get("paid_similar_fixed"), 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("alternate composition", calls[0])
        after = img_mod.similar_stats_records([out[0], out[1], out[2]], max_dist=10)
        self.assertEqual(after["count"], 0)


class PlanPromptGuardTest(unittest.TestCase):
    def test_history_plan_prompt_forbids_repeated_composition(self):
        p = script_mod._plan_prompt("자료", "인경궁", 5, 25, "", "", "history", "")
        self.assertIn("반복 금지 — v2.3.27", p)
        self.assertIn("구도·시점·배경을 매번 다르게", p)
        self.assertIn("royal palace", p)


if __name__ == "__main__":
    unittest.main()
