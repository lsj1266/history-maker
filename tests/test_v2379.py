# -*- coding: utf-8 -*-
"""v2.3.79 — 대본 상한 30분 · 썸네일 뱃지 off 수리 · 설명란 참고자료 필터 · 구도 교대 (0원).

    python -m unittest tests.test_v2379 -v

v2.3.78 10분/15분 시니어 사연 시험에서 드러난 결함 4가지:
  ① 대본 단계 전체 시간 상한 15분 → 30분 (15분·20분 완성편 완주)
  ② 원격 명령의 `thumbnailBadge: "off"` 가 normalize·build_request 에서 버려져
     서버까지 전달되지 않아 썸네일 왼쪽 위 '인생사연 라디오' 뱃지가 그대로 남았다
  ③ 설명란 '참고 자료'에 주제와 무관한 위키 문서(BrandNew Music · 선덕여왕)가 붙었다
  ④ 72장면 대부분이 창가·실루엣·뒷모습 반복 → 연속 구도 교대 규칙 추가
"""
import importlib.util
import io
import json
import os
import re
import sys
import time as time_mod
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import images as img_mod                   # noqa: E402
from engine import remote_cmd as rc                    # noqa: E402
from engine import script as script_mod                # noqa: E402
from engine import story as story_mod                  # noqa: E402
from engine import version as version_mod              # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server(name="srv_v2379"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


class FakeChunkGemini(object):
    """write_scenes 대역 — 요청한 장면 수만큼 대본 형식(마커)으로 답한다."""

    def __init__(self):
        self.prompts = []
        self.budgets = []

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        self.budgets.append(getattr(self, "_call_budget", None))
        n = 2
        if "[이번에 쓸 장면]" in prompt:
            body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
            n = len(re.findall(r"^\s*\d+\.\s", body, re.M)) or 2
        out = []
        for i in range(min(6, max(1, n))):
            out.append("[장면: 장면 %d | scene %d]\n그날 밤 성문은 조용했습니다. "
                       "안쪽에서 등불 하나가 꺼졌죠. 바람이 차가웠습니다." % (i + 1, i + 1))
        return "\n\n".join(out)


def _plan(n=8, mode="", preset=""):
    p = {"title": "왕건과 궁예", "hook": "한 장수의 선택", "category": "korea_history",
         "scenes": [{"no": i + 1, "heading": "장면 %d" % (i + 1),
                     "keyword_ko": "왕건", "keyword_en": "Wang Geon",
                     "imagePromptEn": "a hall", "shot": "wide"} for i in range(n)]}
    if mode:
        p["mode"] = mode
    if preset:
        p["preset"] = preset
    return p


# ================================================================ ① 버전 · 문서 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2379_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 79))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("30분", "thumbnailBadge", "참고 자료", "구도 교대", "0원"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("## v2.3.79 자세히", readme)
        self.assertIn("v2.3.79 (2026-12-31)", readme)


# ================================================================ ② 대본 단계 상한 15분 → 30분
class ScriptStageBudgetTest(unittest.TestCase):
    def test_constants_30min(self):
        self.assertEqual(script_mod.SCRIPT_STAGE_BUDGET, 1800)
        self.assertEqual(script_mod.SCRIPT_STAGE_BUDGET, 30 * 60)
        self.assertGreater(script_mod.SCRIPT_STAGE_BUDGET, 15 * 60)
        self.assertEqual(script_mod.PLAN_STAGE_BUDGET, 420)
        src = _read(os.path.join("engine", "script.py"))
        self.assertIn("SCRIPT_STAGE_BUDGET = 1800", src)
        # 15분·20분 완성편이 상한 안에 들어온다
        self.assertLess(15 * 60, script_mod.SCRIPT_STAGE_BUDGET)
        self.assertLess(20 * 60, script_mod.SCRIPT_STAGE_BUDGET)

    def test_continues_past_15min_under_30min_budget(self):
        """대본 시작 뒤 1,000초가 지나도(옛 15분 상한 900초 초과) 이어서 묶음을 쓴다."""
        real = time_mod.time
        state = {"n": 0}

        def fake_time():
            state["n"] += 1
            return real() + (1000 if state["n"] > 1 else 0)

        g = FakeChunkGemini()
        with mock.patch.object(script_mod.time, "time", side_effect=fake_time):
            out = script_mod.write_scenes(g, _plan(8), "자료", 15, 90, log=lambda *_: None)
        self.assertEqual(len(out), 8)
        self.assertEqual(len(g.prompts), 2)          # 6장면 + 2장면, 두 묶음 모두 완료
        # 호출 예산은 남은 시간(1800-1000)이 아니라 CALL_BUDGET(600) 로 물린다
        for b in g.budgets:
            self.assertIsNotNone(b)
            self.assertLessEqual(float(b), float(script_mod.CALL_BUDGET))

    def test_budget_exhausted_message_says_30min(self):
        real = time_mod.time
        state = {"n": 0}

        def fake_time():
            state["n"] += 1
            return real() + (1900 if state["n"] > 1 else 0)

        g = FakeChunkGemini()
        with mock.patch.object(script_mod.time, "time", side_effect=fake_time):
            with self.assertRaises(script_mod.GeminiTimeout) as cm:
                script_mod.write_scenes(g, _plan(8), "자료", 15, 90, log=lambda *_: None)
        self.assertIn("대본 단계 전체 시간 상한(30분)", str(cm.exception))
        self.assertEqual(len(g.prompts), 0)           # 상한에 걸리면 새 호출을 하지 않는다


# ================================================================ ③ 썸네일 뱃지 off
class ThumbnailBadgeOffTest(unittest.TestCase):
    def test_remote_cmd_passes_thumbnail_badge(self):
        c = rc.normalize({"id": "c1", "thumbnailBadge": "off"})
        self.assertEqual(c["thumbnailBadge"], "off")
        req = rc.build_request(c)
        self.assertEqual(req.get("thumbnailBadge"), "off")
        # 불리언 false 도 off 로 전달
        c2 = rc.normalize({"id": "c2", "thumbnailBadge": False})
        self.assertEqual(c2["thumbnailBadge"], "off")
        self.assertEqual(rc.build_request(c2).get("thumbnailBadge"), "off")
        # True → on
        c3 = rc.normalize({"id": "c3", "thumbnailBadge": True})
        self.assertEqual(rc.build_request(c3).get("thumbnailBadge"), "on")
        # 없으면 요청에 싣지 않는다(PC 설정·기본 동작 유지)
        c4 = rc.normalize({"id": "c4"})
        self.assertNotIn("thumbnailBadge", rc.build_request(c4))

    def test_badge_value_normalization(self):
        srv = _load_server("srv_v2379_b")
        for v in ("off", "OFF", " off ", "none", "no", "false", "0", "빼기", "숨김", "없음", False):
            self.assertEqual(srv._thumbnail_badge_value(v), "off", repr(v))
        for v in ("on", "ON", "show", "true", True, "예"):
            self.assertEqual(srv._thumbnail_badge_value(v), "on", repr(v))
        self.assertEqual(srv._thumbnail_badge_value(None), "")
        self.assertEqual(srv._thumbnail_badge_value(""), "")

    def test_resolve_thumb_badge_off_even_with_channel(self):
        srv = _load_server("srv_v2379_c")
        ch = {"id": "senior_radio", "name": "인생사연 라디오"}
        # 명령에 off → 채널 지정이 있어도 뱃지 0
        self.assertEqual(srv._resolve_thumb_badge({"thumbnailBadge": "off"}, {}, ch, True), "")
        self.assertEqual(srv._resolve_thumb_badge({"thumbnailBadge": False}, {}, ch, True), "")
        # 저장 설정에 off 도 0
        self.assertEqual(srv._resolve_thumb_badge({}, {"thumbnailBadge": "off"}, ch, True), "")
        # on·미지정 → 기존 동작(채널명, 없으면 인생사연 라디오)
        self.assertEqual(srv._resolve_thumb_badge({"thumbnailBadge": "on"}, {}, ch, True),
                         "인생사연 라디오")
        self.assertEqual(srv._resolve_thumb_badge({}, {}, ch, True), "인생사연 라디오")
        self.assertEqual(srv._resolve_thumb_badge({}, {}, {}, True), story_mod.SENIOR_CHANNEL_NAME)
        # 명령(on)이 저장 설정(off)보다 우선
        self.assertEqual(srv._resolve_thumb_badge({"thumbnailBadge": "on"},
                                                  {"thumbnailBadge": "off"}, ch, True),
                         "인생사연 라디오")
        # senior 가 아니면 썸네일 뱃지 없음(기존 그대로)
        self.assertEqual(srv._resolve_thumb_badge({"thumbnailBadge": "on"}, {}, ch, False), "")

    def test_server_wiring(self):
        src = _read("서버.py")
        self.assertIn("_thumb_badge = _resolve_thumb_badge(job.base, s, _ch, _senior_story)", src)
        self.assertIn('"thumbnailBadge": _tb_choice', src)
        self.assertIn("_tb_choice = _thumbnail_badge_value(b.get(\"thumbnailBadge\"))", src)


# ================================================================ ④ 설명란 '참고 자료' 무관 위키 제거
class ReferenceFilterTest(unittest.TestCase):
    META = {"description": "삼십 년 피땀 흘려 모은 퇴직금 이억 원을 자식들에게 모두 내어주었습니다.",
            "topic": "퇴직금 다 준 뒤 아내가 쓰러진 날, 오지 않은 자식들",
            "hashtags": ["#인생사연", "#퇴직금", "#가족이야기", "#노후준비", "#시니어"],
            "tags": ["퇴직금", "자식농사", "인생사연", "시니어"],
            "preset": "senior", "channelName": "인생사연 라디오"}
    DATA = {"pages": [
        {"title": "정년퇴직", "site": "나무위키", "url": "https://namu.wiki/w/A"},
        {"title": "정년퇴직", "site": "위키백과(한국어)", "url": "https://ko.wikipedia.org/wiki/A"},
        {"title": "BrandNew Music", "site": "Wikipedia (English)", "url": "https://en.wikipedia.org/wiki/B"},
        {"title": "선덕여왕", "site": "위키백과(한국어)", "url": "https://ko.wikipedia.org/wiki/C"},
    ]}

    def test_story_description_drops_irrelevant_wiki_links(self):
        srv = _load_server("srv_v2379_d")
        out = srv._description_text(dict(self.META), [], self.DATA, None, mode="story")
        self.assertIn("참고 자료:", out)
        self.assertIn("정년퇴직", out)
        self.assertNotIn("BrandNew Music", out)
        self.assertNotIn("선덕여왕", out)
        self.assertNotIn("en.wikipedia.org/wiki/B", out)
        self.assertNotIn("ko.wikipedia.org/wiki/C", out)

    def test_story_description_omits_section_when_no_relevant_links(self):
        srv = _load_server("srv_v2379_e")
        data = {"pages": [self.DATA["pages"][2], self.DATA["pages"][3]]}
        out = srv._description_text(dict(self.META), [], data, None, mode="story")
        self.assertNotIn("참고 자료:", out)
        self.assertNotIn("BrandNew Music", out)
        self.assertNotIn("선덕여왕", out)

    def test_non_story_mode_keeps_existing_links(self):
        srv = _load_server("srv_v2379_f")
        out = srv._description_text(dict(self.META), [], self.DATA, None, mode="history")
        self.assertIn("BrandNew Music", out)
        self.assertIn("선덕여왕", out)

    def test_source_match_bigrams_and_english(self):
        srv = _load_server("srv_v2379_g")
        self.assertTrue(srv._story_source_matches({"title": "정년퇴직"}, self.META))
        self.assertFalse(srv._story_source_matches({"title": "선덕여왕"}, self.META))
        self.assertFalse(srv._story_source_matches({"title": "BrandNew Music"}, self.META))
        self.assertFalse(srv._story_source_matches({"title": ""}, self.META))


# ================================================================ ⑤ 비슷한 구도 반복 줄이기
class CompositionRotationTest(unittest.TestCase):
    WINDOW = "back view, distant silhouette at the window, warm window light"

    def test_no_consecutive_same_composition_after_rotation(self):
        scenes = [{"heading": "장면 %d" % i, "imagePromptEn": self.WINDOW} for i in range(20)]
        out = story_mod.rotate_senior_compositions(scenes)
        self.assertEqual(len(out), 20)
        flags = [story_mod.senior_composition_repeats(x) for x in out]
        self.assertTrue(flags[0])
        for a, b in zip(flags, flags[1:]):
            self.assertFalse(a and b, "연속 같은 구도가 남으면 안 된다")
        # 원본은 바뀌지 않는다(사본)
        self.assertTrue(all(s["imagePromptEn"] == self.WINDOW for s in scenes))
        # 교대 소재가 실제로 들어갔다
        joined = " ".join(str(x.get("imagePromptEn") or "") for x in out)
        for word in ("ceramic mug", "empty dining table", "front door", "stairwell",
                     "hands", "alley", "hospital corridor", "apartment block", "bankbook"):
            self.assertIn(word, joined, word)

    def test_rotated_prompts_still_pass_sanitizer(self):
        scenes = [{"imagePromptEn": self.WINDOW} for _ in range(9)]
        out = story_mod.rotate_senior_compositions(scenes)
        for i, sc in enumerate(out):
            p = story_mod.senior_prompt(sc, i)
            self.assertIsNone(story_mod.MODERN_IMAGE_BAN_RE.search(p))
            for a in story_mod.SENIOR_ANCHORS:
                self.assertIn(a, p, a)
            self.assertEqual(story_mod.history_leak_hits(p), [])

    def test_non_consecutive_scenes_are_left_alone(self):
        scenes = [{"imagePromptEn": self.WINDOW},
                  {"imagePromptEn": "an empty dining table with a single bowl, no people"},
                  {"imagePromptEn": "distant silhouette in a hospital corridor"}]
        out = story_mod.rotate_senior_compositions(scenes)
        self.assertEqual([x["imagePromptEn"] for x in out],
                         [x["imagePromptEn"] for x in scenes])

    def test_prompt_rules_and_plan_prompt_add_rotation_rule(self):
        ir = story_mod.image_prompt_rules("story", "senior")
        self.assertIn("구도 교대", ir)
        for w in ("찻잔", "빈 식탁", "현관문", "계단", "골목", "병원 복도", "노을", "통장"):
            self.assertIn(w, ir, w)
        self.assertEqual(story_mod.history_leak_hits(ir), [])
        p = script_mod._plan_prompt("자료: 퇴직금 2억, 아내 수술",
                                    "퇴직금 다 준 뒤 아내가 쓰러진 날, 오지 않은 자식들",
                                    15, 75, "", "", "story", "senior")
        self.assertIn("구도 교대", p)
        self.assertEqual(story_mod.history_leak_hits(p), [])

    def test_build_image_plan_uses_rotation(self):
        src = _read(os.path.join("engine", "images.py"))
        self.assertIn("rotate_senior_compositions", src)


if __name__ == "__main__":
    unittest.main()
