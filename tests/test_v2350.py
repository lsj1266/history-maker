# -*- coding: utf-8 -*-
"""v2.3.50 — 🏙️ 「일상·도시 원리」 전용 프리셋 (벤치마크: 신비한 건축사전 결) · 1호 파일럿(알고보면 TV).

성재님 2026-12-26 — 신비한 건축사전(@신비한_건축사전_1 · 86.5만)을 보고
  "이런비슷한 채널만들자. 영상+성우" · "이런스타일로 똑같이 벤치마킹해보자"
  → 알고보면 TV 리브랜딩(채널명·OAuth 유지) · 추가 비용 0원 · 유튜브 일부공개 고정.

  · 제목  : 구체적 숫자 + 일상 대상 + 어디로/어떻게/왜? 질문 한 문장
  · 도입  : 첫 15초 — 일상 장면 + 숫자 + 반전 질문 훅
  · 전개  : A가 벌어지면 → B가 막히고 → 실제로는 C 구조 덕분에 버틴다 (단계별 원리·숫자 해부)
  · 톤    : 교과서·건강/설교 톤 금지
  · 화면  : 전 장면 실사 — 동영상 클립(목표 42%) + 켄번즈 사진 · 전용 검색어 풀 + 금지어 필터
  · 보호  : 머니체크 TV(금융·절세 · preset squat)의 기존 동작 불변

    python -m unittest tests.test_v2350 -v
"""
import hashlib
import importlib.util
import json
import os
import py_compile
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import channels as channels_mod   # noqa: E402
from engine import curiosity as cu            # noqa: E402
from engine import health as health_mod       # noqa: E402
from engine import remote_cmd as rc           # noqa: E402
from engine import script as script_mod       # noqa: E402
from engine import story as story_mod         # noqa: E402
from engine import updater as updater_mod     # noqa: E402
from engine import util as util_mod           # noqa: E402
from engine import version as version_mod     # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
TOPIC = TITLE
PILOT_ID = "2026-12-26-pilot1-algobomyeon-curiosity-v2350"

GOOD_TEXT = (
    "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까요? 케이블 8가닥 중 하나가 끊어지면 "
    "조속기가 회전을 감지해 비상정지장치가 가이드 레일을 조입니다. 그래서 1~2m 안에 멈춥니다. "
    "다들 그대로 떨어진다고 생각하기 쉽지만 사실은 구조 덕분에 버팁니다. 다만 정비를 건너뛰면 예외가 생깁니다."
)
BAD_TEXT = "꾸준히 운동하세요. 영양제를 드세요. 혈압을 꼭 확인하세요."


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, luma=190, w=640, h=360):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=80)
    return path


# ---------------------------------------------------------------- ① 버전 · 배포
class VersionTest(unittest.TestCase):
    def test_version_is_2350_and_version_json(self):
        # v2.3.51 — 이후 버전에서도 통과하도록 '이상'으로 확인한다(v2.3.50 이 test_v2349 에 한 것과 같은 방식)
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 50))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertIn("sha256", v)
        self.assertIn("size", v)

    def test_readme_mentions_v2350_curiosity(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("일상·도시 원리", readme)
        self.assertIn("## v2.3.50 자세히", readme)
        self.assertIn("curiosity", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/curiosity.py", "engine/health.py", "engine/script.py", "engine/story.py",
                     "engine/channels.py", "engine/auto.py", "서버.py", "build_release.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        srv = _read("서버.py")
        self.assertIn("from engine import curiosity as curiosity_mod", srv)
        self.assertIn("curiosity_mod.is_curiosity_preset(preset)", srv)
        self.assertIn("curiosity_mod.depth_report(scenes)", srv)
        self.assertIn("script_mod.deepen_curiosity_scenes(", srv)
        scr = _read("engine/script.py")
        self.assertIn("from . import curiosity as curiosity_mod", scr)
        self.assertIn("curiosity_mod.plan_prompt(", scr)
        self.assertIn("curiosity_mod.script_rules(", scr)
        hth = _read("engine/health.py")
        self.assertIn("from . import curiosity as curiosity_mod", hth)
        self.assertIn("curiosity_mod.is_curiosity_preset", hth)


# ---------------------------------------------------------------- ② 프리셋 등록 · 보호
class PresetTest(unittest.TestCase):
    def test_preset_registered_and_aliases(self):
        self.assertIn("curiosity", health_mod.PRESETS)
        self.assertIn("일상·도시 원리", health_mod.PRESETS["curiosity"]["label"])
        self.assertEqual(len(health_mod.PRESETS["curiosity"]["topicHints"]), len(cu.TOPIC_HINTS))
        for raw in ("curiosity", "CURIOSITY", "urban", "city", "일상", "도시", "원리",
                    "일상·도시 원리", "일상도시원리", "건축사전", "신비한 건축사전"):
            self.assertEqual(health_mod.normalize_preset(raw), "curiosity", raw)
            self.assertTrue(cu.is_curiosity_preset(raw), raw)
            self.assertEqual(story_mod.normalize_preset(raw, "health"), "curiosity", raw)
        self.assertIn("curiosity", [p["key"] for p in story_mod.preset_list("health")])
        self.assertEqual(story_mod.preset_label("curiosity", "health"), health_mod.PRESETS["curiosity"]["label"])

    def test_existing_defaults_untouched(self):
        self.assertEqual(health_mod.normalize_preset(""), "squat")
        for k in ("squat", "core", "walk", "posture"):
            self.assertIn(k, health_mod.PRESETS)
            self.assertEqual(health_mod.normalize_preset(k), k)
        self.assertEqual(health_mod.normalize_preset("스쿼트"), "squat")
        # 일상·도시 원리 프리셋은 운동 주제가 아니다(자세 도표·세트 루틴 금지)
        self.assertFalse(health_mod.is_exercise_topic("아파트 15층 엘리베이터", preset="curiosity"))
        # 스쿼트 주제는 그대로 운동 주제
        self.assertTrue(health_mod.is_exercise_topic("스쿼트 10주 루틴", preset="squat"))

    def test_channel_default_preset_protects_moneycheck(self):
        """v2.3.50 — 저장 storyPreset 이 curiosity 여도 머니체크 TV(2호)에는 절대 넘어오지 않는다."""
        s = {"channels": channels_mod.normalize({})}
        chans = {c["id"]: c for c in s["channels"]}
        self.assertEqual(chans["algobomyeon"].get("defaultPreset"), "curiosity")
        self.assertEqual(chans["moneycheck"].get("defaultPreset"), "squat")
        # 저장된 설정에 defaultPreset 이 없던 기존 사용자도 병합 후 기본값을 받는다
        raw = {"channels": [{"id": "moneycheck", "name": "머니체크 TV", "axes": ["지원금"]},
                            {"id": "algobomyeon", "name": "알고보면 TV"}]}
        merged = {c["id"]: c for c in channels_mod.normalize(raw)}
        self.assertEqual(merged["moneycheck"].get("defaultPreset"), "squat")
        self.assertEqual(merged["algobomyeon"].get("defaultPreset"), "curiosity")
        self.assertIn("defaultPreset", channels_mod._EDITABLE)

    def test_curiosity_topic_detector_skips_money(self):
        self.assertTrue(cu.is_curiosity_topic(TITLE))
        self.assertTrue(cu.is_curiosity_topic("변기에 버린 물티슈 한 장, 하수처리장까지 12km"))
        self.assertFalse(cu.is_curiosity_topic("연금 조기수령 실수 5가지"))
        self.assertFalse(cu.is_curiosity_topic("전기요금 절약 방법"))
        self.assertFalse(cu.is_curiosity_topic(""))
        # v2.3.92 — 머니체크 TV 는 건강 모드 면제 문구('의학적 진단·치료') 대신 생활경제 고지
        n = story_mod.notices("health", channel="머니체크 TV", topic="연금 조기수령 실수 5가지")
        self.assertTrue(any("생활 경제" in x for x in n), n)
        self.assertFalse(any("의학적" in x for x in n), n)
        n2 = story_mod.notices("health", channel="알고보면 TV", topic=TITLE, preset="curiosity")
        self.assertTrue(any("일상·도시 원리" in x for x in n2), n2)
        self.assertFalse(any("의학적" in x for x in n2), n2)


# ---------------------------------------------------------------- ③ 제목 · 훅 공식
class TitleFormulaTest(unittest.TestCase):
    def test_title_formula_helpers(self):
        self.assertTrue(cu.title_has_number(TITLE))
        self.assertEqual(cu.first_number(TITLE), "15층")
        self.assertEqual(cu.first_number("변기에 버린 물티슈, 12km 하수관"), "12km")
        self.assertEqual(cu.first_number("24시간 뒤 무슨 일이?"), "24시간")
        self.assertEqual(cu.first_number("열 가지 구조"), "열 가지")
        self.assertTrue(cu.title_is_question(TITLE))
        self.assertFalse(cu.title_is_question("아파트 15층 엘리베이터"))
        self.assertTrue(cu.title_ok(TITLE))
        self.assertTrue(cu.title_ok("변기에 버린 물티슈 한 장, 하수처리장까지 12km 동안 무슨 일이 벌어질까?"))
        self.assertFalse(cu.title_ok("아파트 엘리베이터의 비밀"))          # 숫자·질문 없음
        self.assertFalse(cu.title_ok("15층 엘리베이터의 비밀"))            # 질문 없음
        rep = cu.title_report(TITLE, TOPIC)
        self.assertTrue(rep["ok"])
        self.assertEqual(rep["numberText"], "15층")

    def test_guard_title_repairs_missing_formula(self):
        self.assertEqual(cu.guard_title(TITLE, TOPIC), TITLE)
        # 질문 표시가 없으면 질문 꼬리를 붙인다
        fixed = cu.guard_title("아파트 15층 엘리베이터의 비밀", "")
        self.assertIn("15층", fixed)
        self.assertTrue(fixed.endswith("?"), fixed)
        # 제목에 숫자가 없고 주제에 있으면 주제(공식)를 쓴다
        self.assertEqual(cu.guard_title("아파트 엘리베이터의 비밀", TITLE), TITLE)
        self.assertEqual(cu.guard_title("", TITLE), TITLE)
        self.assertEqual(cu.guard_title("", ""), "")
        # 예시처럼 숫자가 질문 쪽에 있어도 통과
        self.assertTrue(cu.title_ok("도로 한가운데 맨홀 뚜껑 12개는 왜 하나같이 둥글까?"))
        self.assertFalse(cu.title_ok("도로 한가운데 맨홀 뚜껑은 왜 하나같이 둥글까?"))   # 숫자 없음

    def test_hook_report(self):
        self.assertTrue(cu.hook_ok("15층에서 케이블이 끊어지면 어떨까요? 다들 그대로 떨어진다고 하죠."))
        self.assertFalse(cu.hook_ok("안녕하세요. 오늘은 엘리베이터에 대해 알아보겠습니다."))
        rep = cu.hook_report([{"text": GOOD_TEXT}, {"text": "본문"}])
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["number"])
        self.assertTrue(rep["question"])
        self.assertIn("15초 훅", cu.hook_report_text(rep))
        self.assertFalse(cu.hook_report([])["ok"])


# ---------------------------------------------------------------- ④ 대본 규칙 · 설계도
class ScriptAndPlanTest(unittest.TestCase):
    def test_script_rules_benchmark_formula(self):
        rules = cu.script_rules(9, topic=TITLE)
        for must in ("구체적 숫자", "어디로 / 어떻게 / 왜?", "첫 15초", "A가 벌어지면", "C 구조",
                     "40~60%", "교과서 설명체", "건강 정보·설교 톤 금지", "~하세요", "지어낸 정확한 숫자",
                     "8분 30초", "주의할 점·흔한 오해", "실천 체크리스트", "자주 묻는 질문"):
            self.assertIn(must, rules, must)
        self.assertNotIn("10초×6세트", rules)
        self.assertNotIn("스쿼트", rules)
        # 5분 본편엔 미드롤 블록이 없다
        self.assertNotIn("8분 30초(4,400~5,000자)", cu.script_rules(5, topic=TITLE))
        nh = cu.narration_hint(9, topic=TITLE)
        self.assertIn("실사", nh)
        self.assertIn("A가 벌어지면", nh)
        # health 라우팅
        self.assertIn("일상·도시 원리", health_mod.script_rules("curiosity", 9, topic=TITLE, title=TITLE))
        self.assertIn("실사", health_mod.narration_hint("curiosity", 9, topic=TITLE))
        # 기존 프리셋 규칙은 그대로
        squat_rules = health_mod.script_rules("squat", 5, topic="스쿼트 10주 루틴", title="스쿼트 10주 루틴")
        self.assertNotIn("일상·도시 원리", squat_rules)

    def test_plan_prompt_photo_only_and_formula(self):
        facts = "[자료 1] 엘리베이터는 여러 가닥의 강철 로프와 조속기·비상정지장치로 지탱된다."
        p = cu.plan_prompt(facts, TITLE, 9, 12)
        for must in ("구체적 숫자", "slides 는 정확히 12개", '"type": "hook"', '"type": "big_number"',
                     '"type": "photo"', "모든 slide 는 실사 컷", "bar·line·checklist·timeline·summary·stick_compare",
                     "음식·영양제·캡슐·약·병원·의사·운동·헬스장·피트니스 사진은 절대 검색어에 넣지 않는다",
                     "query 는 반드시 영어 2~5단어", TITLE, "주의할 점 · 흔한 오해",
                     "실천 체크리스트 · 핵심 숫자", "자주 묻는 질문 Q&A"):
            self.assertIn(must, p, must)
        # 5분 본편엔 미드롤 필수 장면 3장이 없다
        p5 = cu.plan_prompt(facts, TITLE, 5, 6)
        self.assertNotIn("필수 얼짜 장면 3장", p5)
        self.assertIn("slides 는 정확히 6개", p5)
        # health 라우팅 + 추가 규칙
        p2 = health_mod.plan_prompt(facts, TITLE, 9, 10, preset="curiosity", extra_rules="\n[추가] 함께 챙길 것")
        self.assertIn("일상·도시 원리", p2)
        self.assertIn("함께 챙길 것", p2)

    def test_templates_and_photo_slide_conversion(self):
        tp = cu.templates(TITLE)
        self.assertGreaterEqual(len(tp), 8)
        for s in tp:
            self.assertIn(s["type"], ("hook", "big_number", "photo"))
            self.assertTrue(s.get("query"), s)
            self.assertFalse(cu.is_blocked_query(s["query"]), s["query"])
        self.assertEqual(tp[0]["type"], "hook")
        # 도표 슬라이드는 실사 컷(photo)으로 바뀐다
        raw = [
            {"type": "hook", "big": "15층", "title": "엘리베이터가 떨어질까?", "sub": "숫자로 푸는 구조",
             "query": "elevator shaft cables"},
            {"type": "stick_compare", "title": "끊어짐 vs 정지", "left": {"label": "a"}, "right": {"label": "b"}},
            {"type": "bar", "title": "케이블 가닥", "unit": "가닥", "items": [{"name": "로프", "value": 8},
                                                                    {"name": "여분", "value": 2}]},
            {"type": "checklist", "title": "점검", "items": ["케이블", "조속기", "완충기"]},
            {"type": "timeline", "title": "흐름", "steps": [{"label": "0초", "text": "감지"},
                                                           {"label": "1초", "text": "정지"}]},
            {"type": "line", "title": "속도", "unit": "m/s", "labels": ["전", "후"], "values": [12, 0]},
            {"type": "summary", "title": "정리", "items": ["구조", "점검"]},
        ]
        out = [cu.as_photo_slide(s, i, TITLE) for i, s in enumerate(raw)]
        for i, s in enumerate(out):
            self.assertIn(s["type"], ("hook", "big_number", "photo"), i)
            self.assertTrue(str(s.get("big") or "").strip(), s)
            self.assertLessEqual(len(s["big"]), 12)
        self.assertEqual(out[0]["query"], "elevator shaft cables")
        self.assertEqual(out[2]["big"], "8가닥")
        self.assertIn("케이블", out[3]["sub"])
        # 금지어가 든 쿼리는 버린다
        bad = cu.as_photo_slide({"type": "photo", "big": "x", "title": "비타민", "query": "vitamin capsules pills"})
        self.assertNotEqual(bad.get("query"), "vitamin capsules pills")

    def test_normalize_board_and_fill_slides_use_curiosity_templates(self):
        raw = {"title": TITLE, "theme": "ivory",
               "slides": [{"type": "hook", "big": "15층", "title": "아파트 15층 엘리베이터, 정말 떨어질까?",
                           "sub": "숫자로 푸는 구조", "query": "elevator shaft cables"},
                          {"type": "bar", "title": "케이블 8가닥", "unit": "가닥",
                           "items": [{"name": "로프", "value": 8}]}]}
        b = health_mod.normalize_board(raw, TOPIC, 6, "curiosity")
        self.assertIsNotNone(b)
        self.assertEqual(b.get("preset"), "curiosity")
        self.assertEqual(len(b["slides"]), 6)
        self.assertEqual(b["slides"][0]["type"], "hook")
        self.assertTrue(all(s["type"] in ("hook", "big_number", "photo") for s in b["slides"]),
                        [s["type"] for s in b["slides"]])
        for s in b["slides"]:
            self.assertIn(s["type"], ("hook", "big_number", "photo"))
            self.assertTrue(str(s.get("query") or ""), s)
            self.assertFalse(cu.is_blocked_query(s.get("query")), s.get("query"))
        # 프리셋을 알 수 없는 응답은 여전히 None (도표 설계도와 같은 규칙)
        self.assertIsNone(health_mod.normalize_board({"slides": []}, "x", 5, "curiosity"))

    def test_chapters_for_midroll(self):
        slides = [cu.chapter_slide(k, TITLE, i) for i, k in enumerate(("caution", "daily_checklist", "faq"))]
        for s, want in zip(slides, ("주의", "체크리스트", "Q&A")):
            self.assertEqual(s["type"], "photo")
            self.assertIn(want, s["title"])
            self.assertTrue(s.get("query"))
        self.assertEqual(health_mod.missing_chapters(slides), [], "얼짜 챕터 3종이 모두 채워져야 한다")
        self.assertEqual(len(health_mod.missing_chapters([])), 3)
        for k in ("caution", "daily_checklist", "faq"):
            nt = cu.chapter_narration(k, TITLE)
            self.assertGreaterEqual(len(nt), 80, k)
            self.assertEqual(cu.tone_hits(nt), [], k)
            self.assertTrue(nt.rstrip().endswith((".", "?", "다.", "요.", "니다.")), nt[-12:])
        self.assertEqual(health_mod.chapter_slide("caution", TITLE, "curiosity", 0)["chapter"], "caution")
        self.assertIn("자주 묻는 질문", health_mod.chapter_narration("faq", TITLE, "curiosity"))
        self.assertIn("엘리베이터", health_mod.chapter_narration("caution", TITLE, "curiosity"))


# ---------------------------------------------------------------- ⑤ 심화 품질 점검
class DepthReportTest(unittest.TestCase):
    def test_depth_elements_and_report(self):
        el = cu.depth_elements(GOOD_TEXT)
        self.assertTrue(el["mechanism"])
        self.assertTrue(el["numbers"])
        self.assertTrue(el["myth"])
        self.assertTrue(el["warning"])
        rep = cu.depth_report([{"text": GOOD_TEXT}, {"text": GOOD_TEXT}])
        self.assertTrue(rep["ok"], rep)
        self.assertEqual(rep["missing"], [])
        self.assertGreaterEqual(rep["score"], cu.DEPTH_MIN_SCORE)
        self.assertIn("일상·도시 원리 점검", cu.depth_text(rep))

    def test_depth_report_flags_tone_and_missing(self):
        rep = cu.depth_report([{"text": BAD_TEXT}, {"text": "그냥 재미있는 이야기입니다."}])
        self.assertFalse(rep["ok"])
        self.assertEqual(len(rep["shallow"]), 1)
        self.assertEqual(rep["shallow"][0]["scene"], 1)
        self.assertIn("mechanism", rep["missing"])
        self.assertTrue(cu.tone_report("에 따르면")["ok"])   # 1개까지는 통과
        self.assertFalse(cu.tone_report("꾸준히 운동하세요. 영양제를 드세요.")["ok"])

    def test_deepen_prompt(self):
        src = {"no": 2, "heading": "통념 반전", "text": "그냥 떨어집니다.", "slide": {"type": "photo", "title": "통념"},
               "keyword_ko": "엘리베이터"}
        p = cu.deepen_prompt(src, "앞 장면", "[자료]", 320)
        self.assertIn("[장면: 엘리베이터 | ]", p)
        self.assertIn("A가 벌어지면", p)
        self.assertIn("320자", p)
        self.assertIn("통념 반전", p)


# ---------------------------------------------------------------- ⑥ 전용 검색어 풀 · 금지어 필터
class FilterAndQueryTest(unittest.TestCase):
    def test_blocked_query_and_topic_queries(self):
        for q in ("vitamin capsules pills", "hospital doctor", "gym workout", "chicken food meal",
                  "supplement", "영양제 사진", ""):
            self.assertTrue(cu.is_blocked_query(q), q)
        for q in ("elevator shaft cables", "underground sewer pipe", "road salt winter",
                  "water treatment plant", "traffic light"):
            self.assertFalse(cu.is_blocked_query(q), q)
        qs = cu.topic_queries("아파트 15층 엘리베이터, 케이블이 끊어지면 조속기와 비상정지장치가 가이드 레일을 잡는다",
                              limit=8)
        self.assertEqual(qs[0], "elevator shaft")
        self.assertIn("steel cable", qs)
        self.assertTrue(any("rail" in x for x in qs), qs)
        self.assertTrue(cu.topic_queries("변기에 버린 물티슈가 하수처리장까지 간다"))
        for _, ens in cu.KO_EN:
            for e in ens:
                self.assertFalse(cu.is_blocked_query(e), e)
        for q in cu.PHOTO_POOL + cu.VIDEO_POOL:
            self.assertFalse(cu.is_blocked_query(q), q)

    def test_penalty_and_offtopic_filters(self):
        pills = {"tags": "vitamin capsules supplement pharmacy pills", "title": "supplement capsules"}
        self.assertEqual(cu.penalty(pills, "elevator shaft"), 3)
        self.assertTrue(cu.has_offtopic(pills))
        hosp = {"title": "doctor hospital nurse", "tags": "hospital doctor"}
        self.assertGreaterEqual(cu.penalty(hosp, "elevator shaft"), 3)
        gym = {"tags": "fitness gym workout exercise"}
        self.assertGreaterEqual(cu.penalty(gym, "elevator shaft"), 3)
        food = {"tags": "food meal chicken restaurant"}
        self.assertGreaterEqual(cu.penalty(food, "elevator shaft"), 3)
        ok = {"tags": "elevator shaft cables steel", "title": "elevator cables"}
        self.assertEqual(cu.penalty(ok, "elevator shaft"), 0)
        # 검색어가 직접 요청한 낱말은 허용 (예: 'road salt' → salt)
        salt = {"tags": "road salt winter snow"}
        self.assertEqual(cu.penalty(salt, "road salt winter"), 0)
        # 도시 원리 소재인 자동차·기차는 막지 않는다
        self.assertFalse(cu.is_offtopic({"tags": "automobile engine car"}))
        self.assertFalse(cu.is_offtopic({"tags": "locomotive train railway"}))
        self.assertTrue(cu.is_offtopic({"tags": "handgun rifle weapon"}))
        # 얼굴 클로즈업 감점
        self.assertEqual(cu.penalty({"tags": "face portrait"}), 2)

    def test_relevance_and_cut_queries(self):
        self.assertGreaterEqual(cu.subtitle_relevance("elevator shaft", {"tags": "elevator shaft cables steel"}), 0.5)
        self.assertEqual(cu.subtitle_relevance("elevator shaft", {"tags": "bread butter toast"}), 0.0)
        self.assertEqual(cu.subtitle_relevance("elevator shaft", {"tags": "elevator building view"}), 0.5)
        # 대사 → 전용 검색어 (health 운동 검색어가 섞이지 않는다)
        qs = cu.queries_for_cut("케이블이 끊어지면 비상정지장치가 레일을 잡습니다.", ["urban photo"])
        self.assertEqual(qs[0], "steel cable")
        self.assertIn("urban photo", qs)
        for q in qs:
            self.assertFalse(cu.is_blocked_query(q))
        # strict_action: 대사 전용 검색어만
        self.assertEqual(cu.queries_for_cut("케이블이 끊어지면", ["urban photo"], strict_action=True),
                         ["steel cable", "wire rope"])
        # health.queries_for_cut 라우팅
        routed = health_mod.queries_for_cut("하수구 냄새가 올라온다", preset="curiosity")
        self.assertTrue(routed)
        self.assertFalse(any("exercise" in q or "squat" in q or "senior" in q for q in routed), routed)
        vq = cu.video_queries_for_cut("물이 하수관을 따라 흘러간다")
        self.assertTrue(vq)
        self.assertEqual(vq[0], "sewer pipe")
        self.assertTrue(cu.is_motion_text("물이 파이프를 타고 흘러간다"))
        self.assertFalse(cu.is_motion_text("이 구조는 강철로 만들었다"))
        self.assertEqual(cu.aux_queries("엘리베이터 케이블", limit=3)[0], "elevator shaft")


# ---------------------------------------------------------------- ⑦ 사진 매칭 (금지어 컷 차단)
class ResolvePhotosTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2350_rp_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _search(self, q, s, limit=12, page=1):
        toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
        out = []
        for k in range(max(int(limit or 12), 8)):
            h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
            if k % 3 == 0:
                tags = " ".join(toks + ["supplement", "capsule", "vitamin", "pharmacy"])
                title = "pills capsules vitamin"
            else:
                tags = " ".join(toks + (["tunnel"] if k % 2 else ["elevator"]))
                title = tags
            out.append({"id": "cid_" + h, "url": "https://pixabay.test/c_%s.jpg" % h, "title": title,
                        "tags": tags, "creator": "Pixer", "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/" + h, "width": 1600, "height": 900})
        return out

    def test_resolve_photos_skips_banned_candidates(self):
        board = {"preset": "curiosity", "title": TITLE, "slides": [
            {"type": "hook", "big": "15층", "title": "아파트 15층 엘리베이터, 정말 떨어질까?",
             "sub": "숫자로 푸는 구조", "query": "elevator shaft cables", "theme": "ivory"},
            {"type": "photo", "big": "8가닥", "title": "케이블 8가닥 중 하나가 끊어지면",
             "sub": "조속기와 비상정지장치", "query": "steel cable pulley", "theme": "dark"},
            {"type": "photo", "big": "레일", "title": "비상정지장치가 가이드 레일을 잡는다",
             "sub": "1~2m 안에 정지", "query": "guide rail steel", "theme": "ivory"},
        ]}
        seen = []

        def search(q, s, limit=12, page=1):
            seen.append(q)
            return self._search(q, s, limit, page)

        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 190)
        try:
            res = health_mod.resolve_photos(board, self.td, settings={}, log=lambda *_: None,
                                            searcher=search)
        finally:
            health_mod.download_photo = old
        self.assertEqual(res["resolved"], 3, res)
        for q in seen:
            self.assertFalse(cu.is_blocked_query(q), q)
            for w in ("vitamin", "capsule", "supplement", "pharmacy", "hospital"):
                self.assertNotIn(w, q.lower())
        for sl in board["slides"]:
            self.assertTrue(sl.get("photo") and os.path.isfile(sl["photo"]), sl)
            tags = str(sl.get("asset_tags") or "").lower()
            self.assertNotIn("supplement", tags)
            self.assertNotIn("vitamin", tags)
            self.assertNotIn("capsule", tags)
            self.assertTrue(sl.get("match_ok"), sl)
            self.assertGreaterEqual(sl.get("asset_relevance"), health_mod.SUBTITLE_MATCH_MIN)
        self.assertIn("elevator", str(board["slides"][0].get("asset_tags") or ""))


# ---------------------------------------------------------------- ⑧ 컷 확장 (빠른 컷 · 전용 클립)
class ExpandCutsTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2350_ec_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _search(self, q, s, limit=12, page=1):
        toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
        out = []
        for k in range(max(int(limit or 12), 12)):
            h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
            if k % 4 == 0:
                tags = " ".join(toks + ["vitamin", "capsule", "hospital"])
                title = "vitamin capsules hospital"
            else:
                tags = " ".join(toks + (["tunnel"] if k % 2 else ["elevator"]))
                title = tags
            out.append({"id": "cid_" + h, "url": "https://pixabay.test/e_%s.jpg" % h, "title": title,
                        "tags": tags, "creator": "Pixer", "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/" + h, "width": 1600, "height": 900})
        return out

    def _job(self, n_scenes=8):
        tp = cu.templates(TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(n_scenes):
            t = GOOD_TEXT if i % 2 == 0 else (
                "에스컬레이터 30m, 발판 하나가 사라지면 무슨 일이 벌어질까요? 지하철 터널 15km 구간에도 "
                "같은 안전장치가 있습니다. 케이블 8가닥이 12.5mm 강철 와이어로 만들어집니다.")
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": t})
            sents = []
            for k, p in enumerate(re.split(r"(?<=[.?!])\s+", t)):
                if not p:
                    continue
                if not p.rstrip().endswith((".", "?", "!")):
                    p = p.rstrip() + "."
                sents.append({"text": p.strip(), "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
            narr.append({"text": t, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 3.1 + 0.6, 2), "cues": []})
        board = {"preset": "curiosity", "title": TITLE, "slides": slides}
        stills = health_mod.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    def test_expand_cuts_curiosity_fast_cuts_and_clean_queries(self):
        board, scenes, narr, sp, stills = self._job(8)
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 190)
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=self._search, videos=False, max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old
        self.assertGreater(len(cuts), 8)
        self.assertLessEqual(info["maxSeg"], cu.MAX_SEG, "일상·도시 원리는 컷 최대 4.6초(빠른 전환)")
        self.assertEqual(len(cuts), len(plan))
        assets = [c for c in cuts if c.get("asset_id")]
        self.assertEqual(len(assets), len(cuts), "후보가 충분하면 모든 컷이 실사로 채워진다")
        for c in cuts:
            self.assertTrue(c.get("query"), c)
            self.assertFalse(cu.is_blocked_query(c["query"]), c["query"])
            tags = str(c.get("tags") or "").lower()
            for w in ("vitamin", "capsule", "hospital"):
                self.assertNotIn(w, tags, c["query"])
        # 동영상 비율 상수도 건강 모드보다 높다
        self.assertGreater(cu.VIDEO_TARGET_RATIO, 0.30)
        self.assertLessEqual(cu.VIDEO_MAX_RATIO, 0.60)
        self.assertLess(cu.MAX_SEG, 5.2)
        self.assertLess(cu.BRIGHT_MIN, health_mod.HEALTH_BRIGHT_MIN)

    def test_video_schedule_uses_curiosity_ratio(self):
        flags = [False] * 20
        motion, periodic, target = health_mod.video_schedule(flags, cu.VIDEO_TARGET_RATIO, cu.VIDEO_MAX_RATIO)
        self.assertEqual(target, int(20 * cu.VIDEO_TARGET_RATIO))
        self.assertTrue(motion or periodic)


# ---------------------------------------------------------------- ⑨ 서버 · 메타 · 원격 명령
class _FakeG(object):
    def __init__(self, payload):
        self.payload = payload

    def generate(self, *a, **k):
        return self.payload


META_JSON = json.dumps({
    "titles": [TITLE, "15층 엘리베이터 케이블이 끊어지면?"],
    "thumbnail_lines": ["15층 엘리베이터", "정말 떨어질까?"],
    "thumbnail_alt_lines": ["정말 떨어질까?", "15층 엘리베이터"],
    "thumbnail_tag": "8분이면 아는 도시의 원리",
    "thumbnail_subject": "아파트 엘리베이터",
    "description": "아파트 엘리베이터는 케이블이 끊어져도 조속기와 비상정지장치 덕분에 바로 떨어지지 않습니다.",
    "hashtags": ["#일상원리", "#엘리베이터", "#구조"],
    "tags": ["엘리베이터", "아파트", "구조", "원리"],
    "references": [], "keywords": ["엘리베이터", "케이블"],
    "playlist": "일상·도시 원리",
    "pinned_comment": ("1. 케이블은 8가닥\n2. 조속기가 회전을 감지\n3. 비상정지장치가 레일을 잡음\n"
                       "4. 완충기가 마지막으로 받음\n5. 점검이 생명\n어느 대목이 제일 의외였나요?"),
}, ensure_ascii=False)


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2350", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


class ServerMetaTest(unittest.TestCase):
    def test_make_meta_curiosity_formula_and_notices(self):
        td = tempfile.mkdtemp(prefix="hm2350_srv_")
        self.addCleanup(shutil.rmtree, td, True)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(td, "설정.json")
        util_mod.BASE = td
        util_mod.OUTPUT_ROOT = os.path.join(td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        srv = _load_server()
        srv.util = util_mod
        scenes = [{"heading": "도입", "text": GOOD_TEXT}]
        plan = {"title": TITLE, "hook": "15층 엘리베이터, 케이블이 끊어지면 어떨까요?", "category": "",
                "scenes": []}
        with mock.patch.object(srv, "_script_gemini", return_value=_FakeG(META_JSON)):
            meta = srv._make_meta({"geminiKeys": ["k"]}, plan, scenes, {}, 9,
                                  mode="health", preset="curiosity")
        self.assertEqual(meta["titles"][0], TITLE)
        self.assertTrue(cu.title_ok(meta["titles"][0]))
        self.assertEqual(len(meta["thumbnail_lines"]), 2)
        self.assertTrue(any(cu.title_has_number(x) for x in meta["thumbnail_lines"]), meta["thumbnail_lines"])
        self.assertEqual(meta.get("ctrTitles"), [], "일상·도시 원리는 CTR 대체 제목을 따로 만들지 않는다")
        self.assertEqual(meta.get("preset"), "curiosity")
        self.assertIn("channelName", meta)
        self.assertTrue(meta.get("pinned_comment"))
        # 설명란 — 일상·도시 원리 고지 + AI 안내, 의학 고지 없음
        desc = srv._description_text(meta, [], {}, [], mode="health")
        self.assertIn("일상·도시 원리", desc)
        self.assertIn("AI", desc)
        self.assertIn("Pixabay", desc)
        self.assertNotIn("의학적 진단", desc)
        # 머니체크 TV(기본 프리셋 squat · 금융 주제)는 기존 건강 정보 고지 그대로
        money_plan = {"title": "연금 조기수령 실수 5가지", "hook": "", "category": "", "scenes": []}
        money_json = json.dumps({
            "titles": ["연금 조기수령 실수 5가지"], "thumbnail_lines": ["연금 조기수령", "실수 5가지"],
            "thumbnail_alt_lines": ["실수 5가지", "연금 조기수령"], "thumbnail_tag": "놓치면 손해",
            "thumbnail_subject": "연금", "description": "연금 조기수령 실수", "hashtags": ["#연금"],
            "tags": ["연금"], "references": [], "keywords": ["연금"], "playlist": "머니체크 TV",
            "pinned_comment": "1. 확인\n질문?",
        }, ensure_ascii=False)
        with mock.patch.object(srv, "_script_gemini", return_value=_FakeG(money_json)):
            m2 = srv._make_meta({"geminiKeys": ["k"]}, money_plan,
                                [{"heading": "도입", "text": "연금은 60세부터 받을 수 있습니다."}], {}, 9,
                                mode="health", preset="squat")
        self.assertNotEqual(m2.get("preset"), "curiosity")
        self.assertTrue(m2.get("ctrTitles"), "머니체크 TV(기존 경로)는 CTR 제목 3안을 그대로 만든다")
        d2 = srv._description_text(m2, [], {}, [], mode="health")
        self.assertTrue(("의학" in d2) or ("전문가" in d2) or ("참고" in d2), d2[:400])


class BatchPresetTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2350_bp_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _server(self):
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        srv = _load_server()
        srv.util = util_mod
        if not os.path.exists(util_mod.SETTINGS_PATH):
            # v2.3.53 — voiceEngine=typecast 로 배치를 시작하는 시험이므로 Typecast 키가 저장된 PC 로 본다
            util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "health",
                                                        "typecastKey": "tc_test_key_2353"})
        return srv

    def _run(self, srv, body, settings=None):
        if settings is not None:
            util_mod.write_json(util_mod.SETTINGS_PATH, settings)

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                pass

            def start(self):
                return None

        with mock.patch.object(srv.threading, "Thread", DummyThread), \
                mock.patch.object(srv.topics_mod, "remember_topics", return_value=None), \
                mock.patch.object(srv.auto_mod, "history_titles", return_value=[]):
            code, out = srv.start_auto_batch(body)
        srv.RUNNING["id"] = None
        self.assertEqual(code, 200, out)
        return out, srv.BATCHES[out["id"]]

    def test_channel_preset_isolation_and_pilot_command(self):
        srv = self._server()
        # 1호 파일럿 명령 형태 — 제목 공식을 준 주제가 그대로 들어오고 preset curiosity 로 큐에 오른다
        out, batch = self._run(srv, {
            "count": 1, "mode": "health", "preset": "curiosity", "input": TOPIC,
            "minutes": 9, "action": "local", "shorts": True, "upload": True,
            "channelId": "algobomyeon", "voiceEngine": "typecast"})
        self.assertEqual(batch.base.get("preset"), "curiosity")
        self.assertEqual(batch.base.get("channelId"), "algobomyeon")
        self.assertEqual(batch.base.get("mode"), "health")
        selfassert_title = out["topics"][0]["title"]
        self.assertIn("엘리베이터", selfassert_title)
        self.assertIn("15층", selfassert_title)
        blob = "\n".join(batch.logs)
        self.assertIn("일상·도시 원리", blob)
        self.assertIn("전용 실사 풀", blob)
        # 이제 설정의 storyPreset 은 curiosity — 그러나 머니체크 TV(2호)는 squat 로 격리된다
        s = util_mod.load_settings()
        self.assertEqual(s.get("storyPreset"), "curiosity")
        out2, b2 = self._run(srv, {"count": 1, "mode": "health", "action": "local",
                                   "channelId": "moneycheck", "input": "연금 조기수령 실수 5가지"})
        self.assertEqual(b2.base.get("preset"), "squat", "2호(금융·절세)에 curiosity 가 넘어오면 안 된다")
        self.assertFalse(cu.is_curiosity_preset(b2.base.get("preset")))
        # 1호는 프리셋을 안 줘도 채널 기본값 curiosity
        out3, b3 = self._run(srv, {"count": 1, "mode": "health", "action": "local",
                                   "channelId": "algobomyeon",
                                   "input": "도로 한가운데 맨홀 뚜껑은 왜 하나같이 둥글까?"})
        self.assertEqual(b3.base.get("preset"), "curiosity")


class RemotePilotCommandTest(unittest.TestCase):
    def _payload(self, **kw):
        cmd = {"id": PILOT_ID, "kind": "auto_batch", "approved": True,
               "channel_id": "algobomyeon", "channelId": "algobomyeon", "mode": "health",
               "preset": "curiosity", "topic": TOPIC, "title": TITLE, "minutes": 9, "count": 1,
               "voiceEngine": "typecast", "publishMode": "youtube_unlisted", "shorts": True,
               "upload": True, "minVersion": "2.3.50",
               "note": "v2.3.50 1호 파일럿 · 일상·도시 원리 · 알고보면 TV · 일부공개"}
        cmd.update(kw)
        return json.dumps({"approved": True, "commands": [cmd]}, ensure_ascii=False)

    def test_pilot_command_schema_and_build_request(self):
        cmds = rc.parse_payload(self._payload())
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["kind"], "auto_batch")
        self.assertTrue(c["approved"])
        self.assertEqual(c["preset"], "curiosity")
        self.assertEqual(c["action"], "unlisted")
        self.assertTrue(c["upload"])
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertEqual(c["minVersion"], "2.3.50")
        self.assertEqual(c["topic"], TOPIC)
        # 전체 필드를 준 명령은 '한 줄 지시(oneShot)'로 덮이지 않는다 → 일부공개 업로드 유지
        self.assertFalse(c["oneShot"])
        req = rc.build_request(c)
        self.assertEqual(req["mode"], "health")
        self.assertEqual(req["preset"], "curiosity")
        self.assertEqual(req["action"], "unlisted")
        self.assertTrue(req["upload"])
        self.assertTrue(req["shorts"])
        self.assertEqual(req["minutes"], 9)
        self.assertEqual(req["count"], 1)
        self.assertEqual(req["channelId"], "algobomyeon")
        self.assertEqual(req["input"], TOPIC)
        self.assertEqual(req["voiceEngine"], "typecast")
        # 승인되지 않은 명령은 실행 대상이 아니다
        cmds2 = rc.parse_payload(self._payload(approved=False))
        self.assertFalse(cmds2 and cmds2[0]["approved"])

    def test_preview_payload_if_present(self):
        p = os.path.join(tempfile.gettempdir(), "hm2350_pilot_cmd.json")
        if not os.path.exists(p):
            self.skipTest("파일럿 명령 파일 없음")
        cmds = rc.parse_payload(open(p, encoding="utf-8").read())
        self.assertEqual(cmds[0]["id"], PILOT_ID)
        self.assertEqual(cmds[0]["preset"], "curiosity")
        self.assertEqual(cmds[0]["action"], "unlisted")
        self.assertTrue(cmds[0]["upload"])


class _FlowG(object):
    """대본·설계도 대역 — 프롬프트를 기록하고 정해진 답을 돌려준다."""
    def __init__(self):
        self.prompts = []

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        if "설계도" in prompt:
            slides = [{"type": "hook", "big": "15층", "title": "아파트 15층 엘리베이터, 정말 떨어질까?",
                       "sub": "숫자로 푸는 구조", "query": "elevator shaft cables"},
                      {"type": "big_number", "number": "8가닥", "label": "케이블 가닥",
                       "sub": "강철 와이어", "query": "steel cable pulley"}]
            for i in range(3, 13):
                slides.append({"type": "photo", "big": "%d" % i,
                               "title": "장면 %d — 엘리베이터 구조" % i, "sub": "케이블과 조속기",
                               "query": "elevator shaft"})
            return json.dumps({"title": TITLE, "hook": "15층 엘리베이터, 케이블이 끊어지면 어떨까요?",
                               "theme": "ivory", "slides": slides}, ensure_ascii=False)
        lines = []
        for i in range(1, 13):
            lines.append("[장면: 엘리베이터 %d | elevator]" % i)
            lines.append(GOOD_TEXT)
        return "\n".join(lines)


class ScriptFlowTest(unittest.TestCase):
    def test_plan_and_write_scenes_use_curiosity_prompts(self):
        g = _FlowG()
        plan = script_mod.plan_scenes(g, "[자료 1] 엘리베이터는 강철 로프와 조속기로 지탱된다.", TITLE, 9, 12,
                                      log=lambda *_: None, mode="health", preset="curiosity",
                                      axis="home", channel="알고보면 TV")
        self.assertEqual(plan.get("preset"), "curiosity")
        self.assertEqual(plan["title"], TITLE)
        self.assertEqual(len(plan["board"]["slides"]), 12)
        for s in plan["board"]["slides"]:
            self.assertIn(s["type"], ("hook", "big_number", "photo"))
            self.assertTrue(s.get("query"))
        p0 = g.prompts[0]
        self.assertIn("일상·도시 원리", p0)
        self.assertIn("구체적 숫자", p0)
        self.assertIn("첫 15초", p0)
        self.assertIn("주의할 점 · 흔한 오해", p0)
        self.assertNotIn("스쿼트", p0)
        # 대본 쓰기 — 일상·도시 원리 규칙으로, 헬마드·운동 규칙 없이
        g.prompts = []
        scenes = script_mod.write_scenes(g, plan, "[자료]", 9, 380, log=lambda *_: None,
                                         mode="health", preset="curiosity", axis="home",
                                         channel="알고보면 TV")
        self.assertEqual(len(scenes), 12)
        joined = "\n".join(g.prompts)
        self.assertIn("일상·도시 원리", joined)
        self.assertIn("A가 벌어지면", joined)
        self.assertIn("건강 정보·설교 톤 금지", joined)
        self.assertNotIn("10초×6세트", joined)
        self.assertNotIn("스쿼트", joined)
        self.assertNotIn("헬마드", joined)
        # 얼짜 장면 내레이션 — 전용 규칙·실사 컷 힌트
        g.prompts = []
        nt = script_mod._chapter_narration(g, "caution", cu.chapter_slide("caution", TITLE),
                                           "[전체 장면]", "[자료]", 380, "curiosity", TITLE,
                                           "앞 장면", log=lambda *_: None, axis="home",
                                           channel="알고보면 TV")
        self.assertTrue(nt)
        self.assertIn("일상·도시 원리", g.prompts[0])
        self.assertIn("주의할 점 · 흔한 오해", g.prompts[0])
        self.assertIn("화면 실사 컷", g.prompts[0])

    def test_deepen_curiosity_scenes_rewrites_weak_scene(self):
        weak = [{"heading": "도입", "text": GOOD_TEXT},
                {"heading": "통념", "text": "꾸준히 운동하세요. 영양제를 드세요."}]
        g = _FlowG()
        fixed = script_mod.deepen_curiosity_scenes(g, {}, weak, "[자료]", 380, log=lambda *_: None)
        self.assertEqual(fixed, 1)
        self.assertTrue(any("일상·도시 원리" in p or "A가 벌어지면" in p for p in g.prompts))
        self.assertGreater(len(weak[1]["text"]), len("꾸준히 운동하세요. 영양제를 드세요."))


class ThumbnailCopyTest(unittest.TestCase):
    def test_copy_has_number_and_two_lines(self):
        lines, alt, tag, subject = cu.clean_thumbnail_copy(
            [], [], "", "", topic=TOPIC, title=TITLE, channel_name="알고보면 TV")
        self.assertEqual(len(lines), 2)
        self.assertTrue(cu.title_has_number(lines[0]), lines)
        self.assertEqual(lines[0], "15층 엘리베이터")
        self.assertIn("떨어질까", lines[1])
        self.assertEqual(alt, list(reversed(lines)))
        for x in lines:
            self.assertNotIn("알고보면", x)
        # 채널 이름이 문구에 섞여 들어오면 지운다
        lines2, _, _, _ = cu.clean_thumbnail_copy(["알고보면 TV"], ["TV"], "알고보면 TV", "알고보면 TV",
                                                  topic=TOPIC, title=TITLE)
        self.assertNotIn("TV", " ".join(lines2))
        # 숫자 없는 문구 2줄은 제목에서 다시 만든다
        lines3, _, tag3, sub3 = cu.clean_thumbnail_copy(["아파트 엘리베이터", "케이블의 비밀"], [],
                                                        "", "", topic=TOPIC, title=TITLE)
        self.assertTrue(any(cu.title_has_number(x) for x in lines3), lines3)
        self.assertEqual(tag3, "일상·도시 원리")
        self.assertTrue(sub3)
        h = cu.thumbnail_hint("알고보면 TV")
        self.assertIn("큰 숫자 + 핵심어", h)
        self.assertIn("알고보면 TV", h)
        m = cu.meta_prompt_extra("알고보면 TV")
        self.assertIn("질문 한 문장", m)
        self.assertIn("알고보면 TV", m)
        self.assertIn("일상원리", " ".join(cu.hashtags("알고보면 TV")))
        self.assertEqual(cu.playlist(), "일상·도시 원리")
        self.assertIn("어느 대목", cu.first_comment(TITLE, ""))


if __name__ == "__main__":
    unittest.main()
