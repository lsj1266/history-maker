# -*- coding: utf-8 -*-
"""v2.3.17 시험 — 「잡학다식한 만물상 · 임꺽정」 기준 반영.

성재님 2026-12-17: "히스토리 영상은 딱 여기에 맞춰. 영상 수준. 목소리톤."
  ① 썸네일 = 왼쪽 42~45% 검은 여백 + 오른쪽 선명한 역사 그림, 왼쪽 위 서브 태그 /
     굵은 노란 제목 2~3줄 / 왼쪽 아래 노란 테두리 박스
  ② 대본 = 첫 30초 모순·의문 훅, 기록(실록·사료)과 비하인드(해설)의 분리, 짧은 구어체
  ③ 목소리 = 0원 edge-tts 차분한 다큐 남성을 -8% / -6Hz / 0.36초 쉼으로 미세 조정
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import cost as cost_mod        # noqa: E402
from engine import script as script_mod    # noqa: E402
from engine import speech as speech_mod    # noqa: E402
from engine import thumbnail as thumb_mod  # noqa: E402
from engine import topics as topics_mod    # noqa: E402
from engine import util                    # noqa: E402

spec = importlib.util.spec_from_file_location("srv_v2317", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


def _split_source(path, w=1600, h=900):
    """밝은 그림 + 한가운데 빨간 표식 — 구도(가운데가 오른쪽으로 가는지)까지 보려고."""
    im = Image.new("RGB", (w, h), (228, 224, 214))
    d = ImageDraw.Draw(im)
    d.rectangle([w // 2 - 100, h // 2 - 100, w // 2 + 100, h // 2 + 100], fill=(200, 30, 30))
    im.save(path, "JPEG", quality=94)
    return path


def _count(img, box, pred):
    px = img.convert("RGB").load()
    n = 0
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            if pred(px[x, y]):
                n += 1
    return n


def _is_yellow(c):
    r, g, b = c
    return r > 200 and g > 160 and b < 110


def _is_white(c):
    return min(c) > 205


def _is_red(c):
    r, g, b = c
    return r > 140 and g < 110 and b < 110


def _mean(img, box):
    g = img.convert("L").crop(box)
    hist = g.histogram()
    total = sum(hist) or 1
    return sum(i * n for i, n in enumerate(hist)) / total


# ------------------------------------------------------------------ 1. 좌/우 분할 썸네일
class SplitThumbnailTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.src = _split_source(os.path.join(self.td, "src.jpg"))

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _make(self, name="t.png", **kw):
        out = os.path.join(self.td, name)
        kw.setdefault("tag", "임꺽정 10권을 30분에")
        kw.setdefault("subject", "홍명희 「임꺽정」")
        thumb_mod.make_thumbnail(self.src, out, kw.pop("lines", ["못 끝낸", "소설"]), **kw)
        return out

    def test_left_is_dark_right_keeps_image(self):
        out = self._make()
        with Image.open(out) as im:
            self.assertEqual(im.size, (1280, 720))
            left = _mean(im, (0, 0, int(1280 * 0.36), 720))
            right = _mean(im, (int(1280 * 0.55), 0, 1280, 720))
            self.assertLess(left, 45, left)          # 왼쪽은 검은 여백
            self.assertGreater(right, 170, right)    # 오른쪽 그림은 그대로 선명

    def test_subject_lands_in_the_visible_right(self):
        """그림 가운데(빨간 표식)가 검은 여백에 가리지 않고 오른쪽에 보인다."""
        out = self._make()
        with Image.open(out) as im:
            right = _count(im, (int(1280 * 0.55), 0, 1280, 720), _is_red)
            left = _count(im, (0, 0, int(1280 * 0.40), 720), _is_red)
            self.assertGreater(right, 5000, right)
            self.assertEqual(left, 0, left)

    def test_title_colours_yellow_and_white(self):
        out = self._make()
        with Image.open(out) as im:
            band = (0, int(720 * 0.16), int(1280 * 0.405), int(720 * 0.68))
            self.assertGreater(_count(im, band, _is_yellow), 400, "노란 제목이 없다")
            self.assertGreater(_count(im, band, _is_white), 400, "흰 제목이 없다")

    def test_title_stays_inside_left_column(self):
        out = self._make()
        with Image.open(out) as im:
            right = (int(1280 * 0.50), 0, 1280, 720)
            self.assertEqual(_count(im, right, _is_yellow), 0, "제목이 그림 쪽으로 넘쳤다")

    def test_sub_tag_bar_and_box_border(self):
        out = self._make()
        with Image.open(out) as im:
            # ① 노란 세로 막대(왼쪽 위)
            bar = (0, int(720 * 0.13), int(1280 * 0.06), int(720 * 0.24))
            self.assertGreater(_count(im, bar, _is_yellow), 60, "서브 태그 막대가 없다")
            # ② 왼쪽 아래 테두리 박스 — 아래 테두리 선(어느 줄이든)에 노란 픽셀이 이어진다
            rows = 0
            for row_y in range(int(720 * 0.88), int(720 * 0.99), 2):
                rows = max(rows, _count(im, (0, row_y, int(1280 * 0.42), row_y + 4), _is_yellow))
            self.assertGreater(rows, 80, "하단 박스 테두리가 없다")

    def test_three_line_title_supported(self):
        out = self._make(lines=["3만 대군의", "습격", "무너진 400년 수도"])
        with Image.open(out) as im:
            band = (0, int(720 * 0.16), int(1280 * 0.405), int(720 * 0.75))
            self.assertGreater(_count(im, band, _is_yellow) + _count(im, band, _is_white), 800)

    def test_variants_swap_colours_and_both_split(self):
        got = thumb_mod.make_variants(self.src, self.td, ["못 끝낸", "소설"], ["끝나지 않은", "이야기"],
                                      fallback_text="홍명희 임꺽정", tag="임꺽정 10권을 30분에",
                                      subject="홍명희 「임꺽정」", minutes=30)
        self.assertTrue(os.path.isfile(got["a"]) and os.path.isfile(got["b"]))
        with open(got["a"], "rb") as f:
            a = f.read()
        with open(got["b"], "rb") as f:
            b = f.read()
        self.assertNotEqual(a, b)
        with Image.open(got["a"]) as ia, Image.open(got["b"]) as ib:
            band = (0, int(720 * 0.16), int(1280 * 0.405), int(720 * 0.42))
            self.assertGreater(_count(ia, band, _is_yellow), _count(ib, band, _is_yellow))
            self.assertGreater(_count(ib, band, _is_white), _count(ia, band, _is_white))

    def test_vertical_keeps_legacy_centre_layout(self):
        out = os.path.join(self.td, "v.png")
        im = Image.new("RGB", (1400, 2000), (150, 140, 120))
        src = os.path.join(self.td, "v.jpg")
        im.save(src)
        thumb_mod.make_thumbnail(src, out, ["그날의 마음"], w=1080, h=1920)
        with Image.open(out) as got:
            self.assertEqual(got.size, (1080, 1920))
            self.assertGreater(_mean(got, (0, 900, 60, 1000)), 40, "세로는 예전 구도여야 한다")


class DocCopyTest(unittest.TestCase):
    def test_copy_from_meta(self):
        tag, lines, subject = thumb_mod.doc_copy(
            ["못 끝낸", "소설"], title="임꺽정", tag="임꺽정 10권을 30분에", subject="홍명희 「임꺽정」",
            minutes=30)
        self.assertEqual(tag, "임꺽정 10권을 30분에")
        self.assertEqual(lines, ["못 끝낸", "소설"])
        self.assertEqual(subject, "홍명희 「임꺽정」")

    def test_missing_copy_falls_back_to_title(self):
        tag, lines, subject = thumb_mod.doc_copy([], title="3만 대군의 습격", minutes=7)
        self.assertIn("7분", tag)
        self.assertEqual(subject, "3만 대군의 습격")
        self.assertTrue(lines)

    def test_three_lines_max_and_clipped(self):
        tag, lines, subject = thumb_mod.doc_copy(
            ["하나", "둘", "셋", "넷"], title="제목", tag="아주 긴 태그 " * 6, subject="가" * 80)
        self.assertEqual(len(lines), 3)
        self.assertLessEqual(len(tag), 28)
        self.assertLessEqual(len(subject), 30)

    def test_no_fixed_phrase_leaks(self):
        tag, lines, subject = thumb_mod.doc_copy([], title="", minutes=0)
        self.assertNotEqual(tag, "기록으로 남은 사건")
        self.assertNotEqual(subject, "기록으로 남은 사건")
        self.assertEqual(topics_mod.guard_text("", 26), "")


# ------------------------------------------------------------------ 2. 대본·구성 기준
class ManmulsangScriptTest(unittest.TestCase):
    def test_rules_cover_hook_record_and_rhythm(self):
        d = script_mod.MANMUL_RULES
        self.assertIn("모순·의문 훅", d)
        self.assertIn("결말은 이미 정해져 있었는데", d)
        self.assertIn("기록과 비하인드를 섞지 않는다", d)
        self.assertIn("실록", d)
        self.assertIn("해석", d)
        self.assertIn("짧은 호흡의 구어체", d)
        self.assertIn("여러분이라면", d)

    def test_doc_block_has_manmulsang_only_for_history(self):
        self.assertIn(script_mod.MANMUL_RULES, script_mod.doc_block("history"))
        self.assertEqual(script_mod.doc_block("story"), "")
        self.assertEqual(script_mod.doc_block("stickman"), "")

    def test_plan_prompt_asks_contradiction_hook(self):
        p = script_mod._plan_prompt("자료", "임꺽정", 30, 150, "", "", "history", "")
        self.assertIn("모순·의문 훅", p)
        self.assertIn("결말은 이미 정해져 있었는데", p)
        self.assertIn("실록", p)

    def test_prologue_keeps_three_step_and_adds_contradiction(self):
        p = script_mod.PROLOGUE_RULES
        self.assertIn("3단 훅", p)                 # v2.3.15 유지
        self.assertIn("모순·의문 훅", p)            # v2.3.17 추가

    def test_attribution_report(self):
        text = ("실록에는 그날의 일이 짧게 적혀 있습니다. 그가 왜 갔는지는 기록에 없습니다. "
                "여기서부터는 제 해석입니다.")
        rep = script_mod.attribution_report(text)
        self.assertGreaterEqual(rep["record"], 2)
        self.assertGreaterEqual(rep["behind"], 1)
        self.assertTrue(rep["separated"])

    def test_narration_report_and_text_show_separation(self):
        rep = script_mod.narration_report([{"text": "실록에는 짧게 적혀 있습니다. 제 해석입니다."}])
        self.assertIn("recordMarkers", rep)
        self.assertIn("기록", script_mod.report_text(rep))


# ------------------------------------------------------------------ 3. 목소리 톤
class VoiceToneTest(unittest.TestCase):
    def test_default_profile_is_manmulsang_tone(self):
        v = speech_mod.normalize_voice({})
        self.assertEqual(v["profile"], "doc_male_calm")
        self.assertEqual(v["voice"], "ko-KR-InJoonNeural")
        # v2.3.28 — 일반 다큐는 정속(+0% · +0Hz) · 문장 사이 0.18초로 강제
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertAlmostEqual(v["sentencePause"], 0.18, places=2)
        self.assertGreaterEqual(v["gap"], 0.9)

    def test_old_settings_get_new_tone(self):
        v = speech_mod.normalize_voice({"voiceProfile": "doc_male_calm", "rate": "-6%",
                                        "pitch": "-2Hz", "sentencePause": 0.34})
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertAlmostEqual(v["sentencePause"], 0.18, places=2)

    def test_profiles_are_available_edge_voices(self):
        """ko-KR-GookMinNeural 은 edge-tts 목록에서 사라졌다(연결 1007) — 쓰면 안 된다."""
        for key, p in speech_mod.VOICE_PROFILES.items():
            self.assertNotEqual(p["voice"], "ko-KR-GookMinNeural", key)
            self.assertTrue(p["voice"].startswith("ko-KR"), key)
            self.assertGreaterEqual(float(p["rate"].strip("%")), -10.0, key)

    def test_voice_gone_classification(self):
        self.assertTrue(speech_mod._voice_gone(
            "Connection closed before sending any audio (close code 1007"))
        self.assertTrue(speech_mod._voice_gone("Invalid voice: ko-KR-GookMinNeural"))
        self.assertFalse(speech_mod._voice_gone("timed out"))

    def test_tts_falls_back_when_voice_is_gone(self):
        old = speech_mod._tts_async
        calls = []

        async def fake(text, path, voice, rate, pitch):
            calls.append(voice)
            if voice != speech_mod.FALLBACK_VOICE:
                raise RuntimeError("Invalid voice: %s" % voice)
            with open(path, "wb") as f:
                f.write(b"0" * 4000)

        speech_mod._tts_async = fake
        td = tempfile.mkdtemp()
        try:
            ok = speech_mod.tts("안녕하세요. 다큐 목소리 시험입니다.",
                                os.path.join(td, "a.mp3"), "ko-KR-GookMinNeural", "-8%", "-6Hz")
            self.assertTrue(ok)
            self.assertEqual(calls[0], "ko-KR-GookMinNeural")
            self.assertIn(speech_mod.FALLBACK_VOICE, calls)
        finally:
            speech_mod._tts_async = old
            shutil.rmtree(td, ignore_errors=True)

    def test_settings_and_cost_follow_new_tone(self):
        s = util.DEFAULT_SETTINGS
        self.assertEqual(s["rate"], "+0%")
        self.assertEqual(s["pitch"], "+0Hz")
        self.assertAlmostEqual(s["sentencePause"], 0.18, places=2)
        self.assertAlmostEqual(cost_mod.SCENE_GAP_SEC, 0.95, places=2)
        self.assertAlmostEqual(cost_mod.CHARS_PER_SEC, 5.2, places=1)


# ------------------------------------------------------------------ 4. 메타 연결 (썸네일 문구)
class MetaThumbnailCopyTest(unittest.TestCase):
    def setUp(self):
        self._gemini = srv.script_mod.Gemini
        outer = self

        class Fake:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                outer.prompt = prompt
                return json.dumps({
                    "titles": ["못 끝낸 소설, 임꺽정", "임꺽정 10권", "홍명희의 마지막 원고", "백성의 말"],
                    "thumbnail_lines": ["못 끝낸", "소설"],
                    "thumbnail_alt_lines": ["끝나지 않은", "이야기"],
                    "thumbnail_tag": "임꺽정 10권을 30분에",
                    "thumbnail_subject": "홍명희 「임꺽정」",
                    "description": "설명", "hashtags": ["#역사"], "tags": ["임꺽정"],
                    "playlist": "조선 인물", "pinned_comment": "어떻게 보셨나요?",
                }, ensure_ascii=False)

        srv.script_mod.Gemini = Fake

    def tearDown(self):
        srv.script_mod.Gemini = self._gemini

    def test_meta_carries_tag_and_subject(self):
        meta = srv._make_meta({"geminiKeys": ["K"]}, {"title": "임꺽정", "scenes": []},
                              [{"text": "본문"}], {}, 30, mode="history")
        self.assertEqual(meta["thumbnail_tag"], "임꺽정 10권을 30분에")
        self.assertEqual(meta["thumbnail_subject"], "홍명희 「임꺽정」")
        self.assertTrue(meta["thumbnail_lines"])
        self.assertIn("thumbnail_tag", self.prompt)
        self.assertIn("thumbnail_subject", self.prompt)

    def test_missing_meta_copy_is_derived_from_title(self):
        class Bare:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                return json.dumps({"titles": ["임꺽정"], "thumbnail_lines": ["못 끝낸"],
                                   "description": "설명"}, ensure_ascii=False)

        old = srv.script_mod.Gemini
        srv.script_mod.Gemini = Bare
        try:
            meta = srv._make_meta({"geminiKeys": ["K"]}, {"title": "임꺽정", "scenes": []},
                                  [{"text": "본문"}], {}, 30, mode="history")
        finally:
            srv.script_mod.Gemini = old
        self.assertIn("30분", meta["thumbnail_tag"])
        self.assertEqual(meta["thumbnail_subject"], "임꺽정")
        self.assertNotEqual(meta["thumbnail_tag"], "기록으로 남은 사건")


if __name__ == "__main__":
    unittest.main(verbosity=2)
