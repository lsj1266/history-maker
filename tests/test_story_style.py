# -*- coding: utf-8 -*-
"""v2.2.5 — 달빛 역사관 스타일 대본 · 주요 사건 중심 주제.

성재님이 「달빛 역사관」(`🌙 고려역사 왕 34명 완벽정리`) 스타일로 확정했으므로
· 대본은 백과사전 요약이 아니라 오디오북·이야기꾼 톤으로,
· 주제는 추상 개념·사소한 일화가 아니라 역사의 전환점이 된 굵직한 사건으로 잡는지 확인한다.

    python -m unittest tests.test_story_style -v
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod          # noqa: E402
from engine import script as script_mod      # noqa: E402
from engine import topics as topics_mod      # noqa: E402
from engine import util                      # noqa: E402


class FakeGemini:
    """프롬프트만 모으는 대역 — 요청한 장면 수만큼 대본 형식(마커)으로 답한다.

    v2.3.3 — write_scenes 가 '요청한 장면 수보다 적게 오면 다시 쓴다'로 바뀌어,
    대역도 요청 수에 맞춰 답해야 호출 횟수를 셀 수 있다.
    """

    def __init__(self, keys=None, log=print):
        self.prompts = []

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        n = 2
        if "[이번에 쓸 장면]" in prompt:
            body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
            n = len(re.findall(r"^\s*\d+\.\s", body, re.M)) or 2
        out = []
        for i in range(min(6, max(1, n))):
            out.append("[장면: 장면 %d | scene %d]\n그날 밤 성문은 조용했습니다. 안쪽에서 등불 하나가 "
                       "꺼졌죠. 바람이 차가웠습니다." % (i + 1, i + 1))
        return "\n\n".join(out)


class StoryStyleTest(unittest.TestCase):
    """대본 프롬프트 — 달빛 역사관 톤."""

    def test_style_declares_narrator_tone(self):
        s = script_mod.STYLE
        self.assertIn("달빛 역사관", s)
        self.assertIn("오디오북", s)

    def test_style_bans_year_and_definition_opening(self):
        s = script_mod.STYLE
        self.assertIn("첫 문장", s)
        self.assertIn("연도", s)
        self.assertIn("역설", s)
        # 예시는 '형태만 참고'로 못 박는다
        self.assertIn("형태만 참고", s)
        self.assertIn("침실", s)

    def test_style_keeps_colloquial_rhythm_and_scene_transition(self):
        s = script_mod.STYLE
        self.assertIn("~였죠", s)
        self.assertIn("장면 전환", s)
        self.assertIn("표제를 읽지 않는다", s)
        self.assertIn("1장", s)

    def test_style_forbids_inventing_facts(self):
        s = script_mod.STYLE
        self.assertIn("지어내지 않는다", s)

    def test_spoken_rhythm_words_still_there(self):
        # 기존 품질 약속은 그대로 (낭독체·25자·감각·따라서·여러분)
        for word in ("낭독체", "25자", "감각", "따라서", "여러분"):
            self.assertIn(word, script_mod.STYLE, word)


class HookPlanTest(unittest.TestCase):
    def test_plan_prompt_asks_paradox_hook(self):
        g = FakeGemini()
        g_reply = json.dumps({"title": "제목", "hook": "역설 한 문장",
                              "scenes": [{"heading": "장면", "keyword_ko": "왕건",
                                          "keyword_en": "Wang Geon", "shot": "wide",
                                          "imagePromptEn": "a hall"} for _ in range(3)]},
                             ensure_ascii=False)
        g.generate = lambda prompt, **kw: (g.prompts.append(prompt) or g_reply)
        script_mod.plan_scenes(g, "자료", "왕건과 궁예", 5, 3, log=lambda *_: None)
        p = g.prompts[0]
        self.assertIn("역설", p)
        self.assertIn("연도·정의 나열 금지", p)


class FirstScenePrologueTest(unittest.TestCase):
    """첫 묶음에만 프롤로그 지시가 붙는다."""

    def make_plan(self, n):
        return {"title": "왕건과 궁예", "hook": "한 장수의 선택",
                "category": "korea_history",
                "scenes": [{"no": i + 1, "heading": "장면 %d" % (i + 1),
                            "keyword_ko": "왕건", "keyword_en": "Wang Geon",
                            "imagePromptEn": "a hall", "shot": "wide"} for i in range(n)]}

    def test_prologue_only_on_first_chunk(self):
        g = FakeGemini()
        script_mod.write_scenes(g, self.make_plan(8), "자료", 15, 90, log=lambda *_: None)
        # v2.3.22 — 대사가 없는 장면은 '대사 보강' 요청이 따로 나간다. 묶음 집필 요청만 센다.
        calls = [p for p in g.prompts if script_mod.DIALOGUE_MARK not in p]
        self.assertEqual(len(calls), 2)
        self.assertIn("프롤로그", calls[0])
        self.assertIn("침실", calls[0])
        # v2.3.4 — 다큐 해설 규칙은 모든 묶음에 붙지만, '이번 장면이 프롤로그' 지시는 첫 묶음에만
        self.assertIn("[이번 장면은 영상의 첫 장면", calls[0])
        self.assertNotIn("[이번 장면은 영상의 첫 장면", calls[1])
        self.assertIn("[다큐 해설", calls[1])

    def test_scene_prompt_bans_reading_headings(self):
        g = FakeGemini()
        script_mod.write_scenes(g, self.make_plan(3), "자료", 5, 60, log=lambda *_: None)
        p = g.prompts[0]
        self.assertIn("장면 제목·번호", p)
        self.assertIn("1장", p)
        self.assertIn("~였죠", p)

    def test_openings_example_is_shape_only(self):
        g = FakeGemini()
        script_mod.write_scenes(g, self.make_plan(3), "자료", 5, 60, log=lambda *_: None)
        self.assertIn("밖의 적은 다 막았는데", g.prompts[0])


class MajorEventTopicTest(unittest.TestCase):
    """주제는 주요 사건 중심 — 성재님 \"주요사건중심으로 주제를잡고\"."""

    def test_major_pool_has_turning_points(self):
        titles = [t["title"] for t in topics_mod.major_pool()]
        for known in ("왕건과 궁예", "서희의 담판", "귀주대첩", "위화도 회군",
                      "5·18 광주민주화운동", "IMF 외환위기", "베를린 장벽이 열린 밤"):
            self.assertIn(known, titles)
        self.assertGreaterEqual(len(titles), 20)

    def test_major_topics_are_curated_with_categories(self):
        curated = {t["title"]: t for t in topics_mod.CURATED_TOPICS}
        for t in topics_mod.major_pool():
            self.assertIn(t["title"], curated)
            self.assertIn(t["category"], topics_mod.CATEGORY_KEYS)
            self.assertTrue(t["hook"].strip())
            self.assertEqual(topics_mod.audit(t["hook"]), [])

    def test_major_events_come_first(self):
        pool = topics_mod.ordered_pool([])
        first = [t["title"] for t in pool[:len(topics_mod.MAJOR_EVENTS)]]
        self.assertEqual(first, [t["title"] for t in topics_mod.MAJOR_EVENTS][:len(first)])

    def test_detect_category_for_new_major_topics(self):
        self.assertEqual(topics_mod.detect_category("5·18 광주민주화운동"),
                         topics_mod.CASE_KEY)
        self.assertEqual(topics_mod.detect_category("서희의 담판"), "korea_history")

    def test_is_major(self):
        self.assertTrue(topics_mod.is_major("귀주대첩"))
        self.assertFalse(topics_mod.is_major("네덜란드 튤립 광풍"))

    def test_pick_topics_without_keys_prefers_major_events(self):
        got = auto_mod.pick_topics(2, exclude=[], keys=[], log=lambda *_: None)
        self.assertEqual(len(got), 2)
        titles = [g["title"] for g in got]
        self.assertTrue(any(topics_mod.is_major(t) for t in titles), titles)
        self.assertEqual(titles[0], topics_mod.MAJOR_EVENTS[0]["title"])


class TopicPromptEventFocusTest(unittest.TestCase):
    """AI 주제 추천 프롬프트가 '사건 중심'을 요구하는지."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old_base = util.BASE
        util.BASE = self.td
        self.old_gemini = script_mod.Gemini
        self.prompts = []

        outer = self

        class Fake:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                outer.prompts.append(prompt)
                return json.dumps({"topics": [{"title": "새 주제", "hook": "한 줄",
                                               "keys": ["새 주제"]}]}, ensure_ascii=False)

        script_mod.Gemini = Fake

    def tearDown(self):
        script_mod.Gemini = self.old_gemini
        util.BASE = self.old_base
        shutil.rmtree(self.td, ignore_errors=True)

    def test_prompt_demands_major_events(self):
        script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        p = self.prompts[0]
        self.assertIn("사건 중심", p)
        self.assertIn("전환점", p)
        self.assertIn("추상 개념", p)
        self.assertIn("30분을 채울 서사", p)

    def test_prompt_still_has_no_worked_examples(self):
        script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        p = self.prompts[0]
        for fixed in ("박경리", "토지", "태백산맥", "하동", "통영", "이순신", "경주", "부산", "전주"):
            self.assertNotIn(fixed, p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
