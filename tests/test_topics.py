# -*- coding: utf-8 -*-
"""v2.2.2 — 1960년대 이후 한국 사건·미스터리 분야와 노란딱지·명예훼손 회피 가드.

    python -m unittest tests.test_topics -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod          # noqa: E402
from engine import images as img_mod         # noqa: E402
from engine import script as script_mod      # noqa: E402
from engine import topics as topics_mod      # noqa: E402
from engine import util                      # noqa: E402

import importlib.util                        # noqa: E402
spec = importlib.util.spec_from_file_location("srv_topics", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


class CategoryTest(unittest.TestCase):
    def test_category_registered(self):
        self.assertIn(topics_mod.CASE_KEY, topics_mod.CATEGORY_KEYS)
        c = [x for x in topics_mod.CATEGORIES if x["key"] == topics_mod.CASE_KEY][0]
        self.assertIn("근대", c["label"])
        self.assertIn("현대", c["label"])
        self.assertIn("사건", c["label"])
        self.assertIn("미스터리", c["label"])
        self.assertIn("1960", c["desc"])
        self.assertGreaterEqual(len(topics_mod.CASE_TOPICS), 30)

    def test_case_pool_is_real_events(self):
        titles = [t["title"] for t in topics_mod.CASE_TOPICS]
        for known in ("삼풍백화점 붕괴", "성수대교 붕괴", "와우아파트 붕괴", "실미도 684부대"):
            self.assertIn(known, titles)
        for t in topics_mod.pool(topics_mod.CASE_KEY):
            self.assertEqual(t["category"], topics_mod.CASE_KEY)
            self.assertTrue(t["title"].strip())
            self.assertTrue(t["hook"].strip())

    def test_curated_topics_shared_with_script(self):
        self.assertIs(script_mod.CURATED_TOPICS, topics_mod.CURATED_TOPICS)
        self.assertTrue(any(t["category"] == topics_mod.CASE_KEY
                            for t in script_mod.CURATED_TOPICS))
        # 기존 주제는 그대로 남아 있다 (설정·화면 호환)
        self.assertIn("경주 신라 로마 유리잔",
                      [t["title"] for t in script_mod.CURATED_TOPICS])

    def test_detect_category(self):
        self.assertEqual(topics_mod.detect_category("삼풍백화점 붕괴"), topics_mod.CASE_KEY)
        self.assertEqual(topics_mod.detect_category("성수대교 붕괴 사건"), topics_mod.CASE_KEY)
        self.assertEqual(topics_mod.detect_category("경주 신라 로마 유리잔"), "korea_history")
        self.assertEqual(topics_mod.detect_category("정복자 티무르"), "world")
        self.assertEqual(topics_mod.detect_category("처음 보는 주제"), "")
        self.assertEqual(topics_mod.detect_category("아무거나", topics_mod.CASE_KEY),
                         topics_mod.CASE_KEY)

    def test_rotation_reaches_new_category(self):
        base = [t["title"] for t in topics_mod.CURATED_TOPICS
                if t["category"] != topics_mod.CASE_KEY]
        self.assertEqual(topics_mod.next_category(base), topics_mod.CASE_KEY)
        # 사건 주제를 많이 다뤘으면 다음에는 다른 분야로 돌아간다
        rot = topics_mod.category_rotation([t["title"] for t in topics_mod.CASE_TOPICS])
        self.assertNotEqual(rot[0], topics_mod.CASE_KEY)

    def test_pick_topics_only_case(self):
        got = auto_mod.pick_topics(3, exclude=[], keys=[], category=topics_mod.CASE_KEY,
                                   log=lambda *_: None)
        self.assertEqual(len(got), 3)
        # v2.2.5 — 주요 사건(5·18·10·26 등)도 사건·미스터리 분야에 들어 있다
        pool = {t["title"] for t in topics_mod.CASE_TOPICS} | {
            t["title"] for t in topics_mod.major_pool() if t["category"] == topics_mod.CASE_KEY}
        for g in got:
            self.assertIn(g["title"], pool)

    def test_suggest_falls_back_to_case_pool(self):
        got = script_mod.suggest_topics([], 3, exclude=[], category=topics_mod.CASE_KEY,
                                        log=lambda *_: None)
        self.assertEqual(len(got), 3)
        pool = {t["title"] for t in topics_mod.CASE_TOPICS} | {
            t["title"] for t in topics_mod.major_pool() if t["category"] == topics_mod.CASE_KEY}
        for g in got:
            self.assertIn(g["title"], pool)


class TopicDiversityTest(unittest.TestCase):
    """v2.2.3 — AI 주제 추천이 박경리 토지 같은 한 소재에 머물지 않게 한다."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old_base = util.BASE
        util.BASE = self.td
        self.old_gemini = script_mod.Gemini
        self.prompts = []
        self.replies = []
        outer = self

        class Fake:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                outer.prompts.append(prompt)
                return outer.replies.pop(0) if outer.replies else "{}"

        script_mod.Gemini = Fake

    def tearDown(self):
        script_mod.Gemini = self.old_gemini
        util.BASE = self.old_base
        shutil.rmtree(self.td, ignore_errors=True)

    @staticmethod
    def _topics(*titles):
        return json.dumps({"topics": [{"title": t, "hook": "한 줄", "keys": [t]}
                                       for t in titles]}, ensure_ascii=False)

    def test_prompt_has_no_worked_examples(self):
        self.replies = [self._topics("새 주제 하나")]
        script_mod.suggest_topics(["K"], 3, exclude=[], log=lambda *_: None)
        prompt = self.prompts[0]
        for fixed in ("박경리", "토지", "태백산맥", "삼대", "하동", "통영", "이순신",
                      "경주", "부산", "전주"):
            self.assertNotIn(fixed, prompt, "고정 예시 '%s'는 프롬프트에서 빠져야 한다" % fixed)

    def test_prompt_has_rotation_hints(self):
        self.replies = [self._topics("새 주제 하나")]
        script_mod.suggest_topics(["K"], 2, exclude=[], log=lambda *_: None)
        prompt = self.prompts[0]
        self.assertIn("회차 난수", prompt)
        self.assertTrue(any(e in prompt for e in topics_mod.ERA_HINTS))
        self.assertTrue(any(f in prompt for f in topics_mod.FIELD_HINTS))
        self.assertIn("서로 다른 시대·분야", prompt)

    def test_prompt_changes_every_call(self):
        self.replies = [self._topics("주제 가"), self._topics("주제 나")]
        script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        self.assertNotEqual(self.prompts[0], self.prompts[1])

    def test_remembered_topics_are_excluded_next_time(self):
        self.replies = [self._topics("기억할 주제")]
        got = script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        self.assertEqual(got[0]["title"], "기억할 주제")
        self.assertIn("기억할 주제", topics_mod.topic_memory_titles())
        self.assertTrue(os.path.isfile(os.path.join(self.td, topics_mod.TOPIC_MEMORY_FILE)))
        self.replies = [self._topics("다른 주제")]
        script_mod.suggest_topics(["K"], 1, exclude=[], log=lambda *_: None)
        self.assertIn("기억할 주제", self.prompts[-1])
        self.assertIn("이미 쓴 주제", self.prompts[-1])

    def test_duplicate_titles_in_one_reply_removed(self):
        self.replies = [self._topics("같은 주제", "같은 주제", "다른 주제")]
        got = script_mod.suggest_topics(["K"], 5, exclude=[], log=lambda *_: None)
        self.assertEqual([g["title"] for g in got], ["같은 주제", "다른 주제"])

    def test_memory_keeps_one_entry_per_title(self):
        topics_mod.remember_topics(["토지", "토지", " 태백산맥 "], "suggested")
        titles = [r["title"] for r in topics_mod.load_topic_memory()]
        self.assertEqual(titles, ["토지", "태백산맥"])

    def test_pick_topics_skips_remembered(self):
        target = topics_mod.pool("korea_history")[0]["title"]
        topics_mod.remember_topics([target], "failed")
        got = auto_mod.pick_topics(3, exclude=[], keys=[], category="korea_history",
                                   log=lambda *_: None)
        self.assertNotIn(target, [g["title"] for g in got])
        self.assertEqual(len(got), 3)


class GuardTest(unittest.TestCase):
    def test_audit_finds_trigger_words(self):
        found = topics_mod.audit("피바다와 시신, 충격적인 살인마")
        for w in ("피바다", "시신", "충격", "살인마"):
            self.assertIn(w, found)
        self.assertEqual(topics_mod.audit("삼풍백화점 붕괴의 기록"), [])

    def test_guard_title_keeps_fact_removes_bait(self):
        out = topics_mod.guard_title("충격! 삼풍백화점 붕괴의 진실, 경악")
        self.assertIn("삼풍백화점", out)
        self.assertIn("붕괴", out)
        for w in ("충격", "경악"):
            self.assertNotIn(w, out)
        self.assertEqual(topics_mod.audit(out), [])

    def test_guard_title_limit_and_fallback(self):
        self.assertLessEqual(len(topics_mod.guard_title("가" * 100, 30)), 30)
        self.assertEqual(topics_mod.guard_title("충격! 소름!", 20, fallback="기록"),
                         "기록")

    def test_guard_thumbnail_lines(self):
        out = topics_mod.guard_lines(["소름! 삼풍", "삼풍 붕괴", "세 번째"], count=2)
        self.assertEqual(len(out), 2)
        self.assertEqual(topics_mod.audit(" ".join(out)), [])
        self.assertLessEqual(max(len(x) for x in out), 12)

    def test_case_tone_has_required_rules(self):
        tone = topics_mod.case_tone()
        for phrase in ("공식 조사보고서", "법원 판결", "유죄가 확정되지 않은", "잔혹·선정 묘사 금지",
                       "충격", "제목과 썸네일"):
            self.assertIn(phrase, tone)

    def test_upload_payload_guards_title(self):
        p = auto_mod.upload_payload({"titles": ["충격! 경악할 삼풍백화점 붕괴"],
                                     "description": "설명"})
        self.assertIn("삼풍백화점", p["title"])
        self.assertEqual(topics_mod.audit(p["title"]), [])


class PromptGuardTest(unittest.TestCase):
    class G:
        def __init__(self, reply=None):
            self.prompt = ""
            self.reply = reply

        def generate(self, prompt, **kw):
            self.prompt = prompt
            if self.reply is not None:
                return self.reply
            return json.dumps({"title": "충격! 삼풍백화점 붕괴", "hook": "왜 무너졌나",
                               "scenes": [{"heading": "붕괴", "keyword_ko": "삼풍백화점",
                                           "keyword_en": "Sampoong", "shot": "wide establishing",
                                           "imagePromptEn": "a department store at dusk"}] * 3},
                              ensure_ascii=False)

    def test_plan_scenes_injects_case_tone(self):
        g = self.G()
        plan = script_mod.plan_scenes(g, "자료", "삼풍백화점 붕괴", 5, 3, log=lambda *_: None)
        self.assertEqual(plan["category"], topics_mod.CASE_KEY)
        self.assertIn("노란딱지", g.prompt)
        self.assertIn("법원 판결", g.prompt)
        self.assertTrue(all(s["category"] == topics_mod.CASE_KEY for s in plan["scenes"]))
        # 제목도 가드됨
        self.assertEqual(topics_mod.audit(plan["title"]), [])
        self.assertIn("삼풍백화점", plan["title"])

    def test_plan_scenes_no_tone_for_normal_topic(self):
        g = self.G()
        plan = script_mod.plan_scenes(g, "자료", "경주 신라 로마 유리잔", 5, 3,
                                      log=lambda *_: None)
        self.assertNotEqual(plan["category"], topics_mod.CASE_KEY)
        self.assertNotIn("노란딱지", g.prompt)
        self.assertNotIn("잔혹·선정 묘사 금지", g.prompt)

    def test_write_scenes_injects_case_tone(self):
        text = "[장면: 삼풍백화점 | Sampoong]\n그날 오후 건물은 조용했다. 사람들은 몰랐다. 끝없이 이어질 것이라고."
        g = self.G(reply=text)
        plan = {"title": "삼풍백화점 붕괴", "hook": "왜", "category": topics_mod.CASE_KEY,
                "scenes": [{"no": 1, "heading": "붕괴", "keyword_ko": "삼풍백화점",
                            "keyword_en": "Sampoong", "imagePromptEn": "a store", "shot": "wide",
                            "category": topics_mod.CASE_KEY}]}
        scenes = script_mod.write_scenes(g, plan, "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(len(scenes), 1)
        self.assertIn("잔혹·선정 묘사 금지", g.prompt)
        self.assertIn("공식 조사보고서", g.prompt)

    def test_scene_prompt_case_negative(self):
        p = img_mod.scene_prompt({"imagePromptEn": "a city street", "category": topics_mod.CASE_KEY})
        self.assertIn("no blood", p)
        self.assertIn("restrained documentary reconstruction", p)
        # v2.2.6 — 노란 딱지 회피는 모든 그림에 적용(유혈·시신 금지), 절제 재현 문구는 사건·재난 편만
        normal = img_mod.scene_prompt({"imagePromptEn": "a city street"})
        self.assertIn("no blood", normal)
        self.assertIn("no gore", normal)
        self.assertNotIn("restrained documentary reconstruction", normal)


class MetaGuardTest(unittest.TestCase):
    """서버 _make_meta — AI가 자극적 제목·썸네일 문구를 줘도 저장 전에 걸러진다."""

    def setUp(self):
        self._gemini = srv.script_mod.Gemini

        class Fake:
            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                return json.dumps({
                    "titles": ["충격! 삼풍백화점 붕괴", "경악, 그날의 진실", "정상 제목"],
                    "thumbnail_lines": ["소름! 삼풍", "붕괴의 날"],
                    "description": "설명", "hashtags": ["#사건"], "tags": ["삼풍"],
                    "playlist": "사건 기록", "pinned_comment": "기억합니다"}, ensure_ascii=False)

        srv.script_mod.Gemini = Fake

    def tearDown(self):
        srv.script_mod.Gemini = self._gemini

    def test_meta_titles_and_thumbnail_are_guarded(self):
        plan = {"title": "삼풍백화점 붕괴", "category": topics_mod.CASE_KEY}
        scenes = [{"text": "그날의 기록."}]
        meta = srv._make_meta({"geminiKeys": ["K"]}, plan, scenes, {}, 5)
        self.assertTrue(meta["titles"])
        for t in meta["titles"]:
            self.assertEqual(topics_mod.audit(t), [])
        self.assertTrue(any("삼풍" in t for t in meta["titles"]))
        for ln in meta["thumbnail_lines"]:
            self.assertEqual(topics_mod.audit(ln), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
