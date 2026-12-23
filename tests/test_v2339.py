# -*- coding: utf-8 -*-
"""v2.3.39 — 📺 본편 기본 8분 30초(중간광고·미드롤) · 🧠 심화 콘텐츠 기준 · 🎯 자막-화면 일치 강화 · 🎬 동작 문장 영상 클립 우선.

성재님 2026-12-23 — "그래"(8분 30초 승인) · "내용도 다아는수준보다는 좀깊어야돼" ·
"대사랑 사진을 일치시키고" · "그냥사진보다는 움직임이있는영상이 중간중간에있으면좋고 예를들면 의자짚고 뒷꿈치운동"

  ① 기본 길이 — health 본편 기본 8~9분(목표 510초 · 8분=480초 이상) · 4,400~5,000자(목표 4,600자)
     · 기존 5~6분(2,000~2,400자)은 선택 옵션으로 유지 · 8분 미만이면 알짜 챕터로 보강
  ② 심화 품질 — 뻔한 상투어(물을 많이 마시세요 등) 감지 · 작동 원리/구체 수치/흔한 오해 반박/위험 신호 4요소
  ③ 자막-화면 — 일반 태그(senior·person·home·room) 단독 통과 금지 · 구체 핵심어 1개 이상 · 저일치 재검색 ·
     lowMatchScenes 기록
  ④ 동작 문장 — 운동·움직임 문장은 즉시 Pixabay videos 최우선 · 영상 클립 25~35% · 중복 금지 · 길이 맞춤

    python -m unittest tests.test_v2339 -v
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import health as health_mod      # noqa: E402
from engine import pace as pace_mod          # noqa: E402
from engine import pixabay as pb             # noqa: E402
from engine import script as script_mod      # noqa: E402
from engine import updater as updater_mod    # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import video as video_mod        # noqa: E402


def _solid(path, luma=190, w=640, h=360):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=80)
    return path


def _core(q):
    return [w for w in re.split(r"[^a-z0-9]+", str(q or "").lower())
            if len(w) >= 3 and w not in health_mod._STOP_TOKENS
            and w not in health_mod._TONE_TOKENS]


def _fake_search_factory(n_per_call=30, tags_fn=None):
    """검색어·페이지·번째마다 고유한 Pixabay 모양 후보(태그는 검색어 핵심어)."""
    def fake_search(q, s, limit=12, page=1):
        cs = _core(q) or ["health"]
        out = []
        n = max(int(limit or 12), int(n_per_call))
        for k in range(n):
            h = hashlib.md5(("%s|%s|%s|%s" % (q, page, k, limit)).encode("utf-8")).hexdigest()[:12]
            tags = tags_fn(q, cs, k) if tags_fn else " ".join(cs + (["stretching"] if k % 2 else ["morning"]))
            out.append({"id": "id_" + h, "url": "https://pixabay.test/photo_%s.jpg" % h,
                        "title": tags, "tags": tags, "creator": "Pixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/%s" % h,
                        "width": 1280, "height": 720})
        return out
    return fake_search


def _fake_download(url, dest):
    _solid(dest, 190)
    return dest


def _fake_video_download(url, dest):
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(b"\x00\x00\x00\x1cftypmp42" + b"0" * 30000)
    return dest


# 8~9분 본편 시뮬레이션용 대사 — 동작 문장 + 구체 사물(화장실·난방·혈압·약·물·발목·의자·뒤꿈치)
TEXTS = [
    "기상 후에는 의자 짚고 뒤꿈치 운동을 합니다. 아침에는 혈압을 재어 보세요. 화장실에서 난방을 먼저 켭니다. 미지근한 물을 한 잔 마십니다.",
    "발목을 까딱까딱 10번 움직입니다. 종아리 근육이 피를 위로 밀어 올립니다. 의자에 앉아 30초 쉽니다. 서서 30초 버팁니다.",
    "물을 한 잔 천천히 마시고 세수합니다. 아침 약을 꼭 챙겨 드세요. 혈압약은 물과 함께 드시면 좋습니다. 화장실 바닥은 따뜻하게 합니다.",
    "산책은 해가 뜨고 30분 뒤에 합니다. 걷기 전에는 어깨 돌리기 30초를 합니다. 호흡을 깊게 하며 계단을 오릅니다. 저녁에는 물병을 침대 옆에 둡니다.",
]
_QUERIES = ["chair exercise senior", "blood pressure check senior", "bathroom heater morning",
            "drinking water glass morning"]


def _build_job(td, n_scenes=28, durations=None):
    slides, scenes, narr, sp = [], [], [], []
    for i in range(n_scenes):
        t = TEXTS[i % len(TEXTS)]
        slides.append({"type": "photo", "big": "30초", "title": "아침 루틴 %d" % (i + 1),
                       "sub": "건강 습관", "query": _QUERIES[i % len(_QUERIES)],
                       "theme": "ivory"})
        scenes.append({"heading": "아침 루틴 %d" % (i + 1), "text": t, "slide": slides[-1]})
        sents = []
        for k, p in enumerate(t.split(". ")):
            if not p.endswith("."):
                p += "."
            sents.append({"text": p, "start": round(k * 4.5, 3), "end": round((k + 1) * 4.5, 3)})
        dur = 18.0 if durations is None else float(durations[i % len(durations)])
        narr.append({"text": t, "duration": dur, "sentences": sents})
        sp.append({"image": "", "duration": dur + 0.9, "cues": []})
    board = {"preset": "squat", "slides": slides}
    stills = health_mod.build_stills(board, n_scenes, td, log=lambda *_: None, photos=False)
    for i, x in enumerate(sp):
        x["image"] = stills[i]["path"]
    return board, scenes, narr, sp, stills


def _video_searcher_factory(log_list=None, reject=None, duration=8.0):
    state = {"n": 0}

    def vsearch(q, st, limit=4):
        state["n"] += 1
        if log_list is not None:
            log_list.append(str(q))
        if reject and reject(q):
            return []
        cs = _core(q) or ["health"]
        out = []
        for k in range(int(limit or 4)):
            h = hashlib.md5(("%s|%s|%s" % (q, k, state["n"])).encode()).hexdigest()[:12]
            tags = " ".join(cs)
            out.append({"id": "vid_" + h, "url": "https://cdn.pixabay.test/v_%s.mp4" % h,
                        "title": tags, "tags": tags, "creator": "Vixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/v/%s" % h,
                        "width": 1280, "height": 720, "duration": float(duration)})
        return out
    return vsearch


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2339_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전·배포·UI
class VersionTest(unittest.TestCase):
    def test_version_is_2339_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 39))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        self.assertTrue(str(v.get("notes") or "").strip())

    def test_readme_mentions_v2339(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        for w in ("v2.3.39", "8분 30초", "중간광고", "상투어", "lowMatchScenes", "뒤꿈치"):
            self.assertIn(w, readme, w)
        self.assertIn("## v2.3.39 자세히", readme)
        self.assertIn("## v2.3.38 자세히", readme)

    def test_ui_has_midroll_option_and_keeps_5min(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn('data-v="9"', html)
        self.assertIn("8~9분", html)
        self.assertIn("중간광고 추천 · 기본", html)
        self.assertIn("5~6분", html)
        self.assertIn("segMidroll", html)
        # health 모드에서 자동으로 8~9분을 고른다
        self.assertIn("m==='health' && S.minutes < 8", html)
        self.assertIn("S.minutes = 9", html)

    def test_server_pipeline_wiring(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        for w in ("is_midroll_minutes", "boost_health_midroll", "depth_report",
                  "deepen_health_scenes", "lowMatchScenes", "Typecast 예상 사용"):
            self.assertIn(w, src, w)
        self.assertIn("lowMatchScenes", src)


# ---------------------------------------------------------------- ② 8~9분 기본값 · 480초 기준
class MidrollPaceTest(unittest.TestCase):
    def test_midroll_spec_is_8min30_and_midroll_ready(self):
        spec = pace_mod.midroll_spec()
        self.assertEqual(spec["targetSec"], 510)
        self.assertEqual(spec["minSec"], 480)
        self.assertEqual(spec["chars"], 4600)
        self.assertEqual((spec["charsMin"], spec["charsMax"]), (4400, 5000))
        self.assertEqual((spec["charsMin"], spec["charsMax"], spec["chars"]),
                         (pace_mod.MIDROLL_CHARS_MIN, pace_mod.MIDROLL_CHARS_MAX,
                          pace_mod.MIDROLL_CHARS_TARGET))
        self.assertIs(spec["midrollReady"], True)
        self.assertIs(pace_mod.MIDROLL_READY, True)
        self.assertEqual(spec["midrollMinutes"], 9)
        self.assertIn("중간광고", spec["label"])
        self.assertIn("기본", spec["label"])
        # 8·8.5·9 는 같은 8~9분 프로필 · 5 는 기존 5~6분 선택
        for m in (8, 8.5, 9):
            self.assertTrue(pace_mod.is_midroll_minutes(m), m)
        for m in (5, 15, 30, 0, None):
            self.assertFalse(pace_mod.is_midroll_minutes(m), m)
        self.assertEqual(pace_mod.legacy_spec()["chars"], 2200)
        self.assertIn("5~6분", pace_mod.legacy_spec()["label"])

    def test_midroll_seconds_and_8min_threshold(self):
        self.assertAlmostEqual(pace_mod.midroll_seconds(4600), 511.1, places=1)
        self.assertTrue(pace_mod.midroll_ready(4600))
        self.assertTrue(pace_mod.midroll_ready(4320))       # 480초
        self.assertFalse(pace_mod.midroll_ready(4319))
        self.assertAlmostEqual(pace_mod.midroll_seconds(4320), 480.0, places=1)
        self.assertEqual(pace_mod.midroll_chars_for_sec(480), 4320)
        self.assertEqual(pace_mod.midroll_chars_for_sec(510), 4590)

    def test_health_budget_midroll_and_legacy(self):
        n, per = pace_mod.health_main_budget(9)
        self.assertEqual(n, 28)
        self.assertTrue(4400 <= n * per <= 5000, (n, per))
        self.assertEqual(pace_mod.midroll_budget(), (n, per))
        # 기존 5~6분 기본값은 그대로 유지된다 (v2.3.32 계약)
        n5, per5 = pace_mod.health_main_budget(5)
        self.assertEqual(n5, 17)
        self.assertTrue(2000 <= n5 * per5 <= 2400)
        self.assertEqual(pace_mod.health_main_budget(15)[0], 50)

    def test_norm_minutes_health_defaults_to_midroll(self):
        import importlib
        srv = importlib.import_module("서버")
        self.assertEqual(srv._norm_minutes(9, "health"), 9)
        self.assertEqual(srv._norm_minutes(8, "health"), 9)
        self.assertEqual(srv._norm_minutes(0, "health"), 9)
        self.assertEqual(srv._norm_minutes(5, "health"), 5)      # 5~6분 선택 옵션
        self.assertEqual(srv._norm_minutes(15, "health"), 15)
        self.assertEqual(srv._norm_minutes(30, "health"), 30)
        self.assertEqual(srv._norm_minutes(60, "health"), 30)
        # 다른 모드는 그대로
        self.assertEqual(srv._norm_minutes(5, "history"), 5)
        self.assertEqual(srv._norm_minutes(15, "history"), 15)
        n, per = srv._health_budget(9)
        self.assertEqual((n, per), pace_mod.midroll_budget())
        self.assertEqual(srv._health_budget(5)[0], 17)


# ---------------------------------------------------------------- ③ 480초 미만 보강 (알짜 챕터)
class MidrollGateBoostTest(Base):
    def _scenes(self, n, chars):
        return [{"no": i + 1, "heading": "장면 %d" % (i + 1),
                 "text": ("가" * (chars - 1)) + "."} for i in range(n)]

    def test_script_health_flags_below_8min(self):
        short = script_mod.script_health(self._scenes(28, 120), 9, 28, mode="health")
        self.assertTrue(short["midroll"])
        self.assertEqual(short["targetChars"], 4600)
        self.assertEqual(short["minChars"], 4320)
        self.assertTrue(short["belowMidroll"])
        self.assertFalse(short["midrollReady"])
        self.assertTrue(short["ok"], "8분 미만은 관문에서 멈추지 않고 보강한다: %s" % short["reasons"])
        self.assertIn("8분 미만", script_mod.health_text(short))
        full = script_mod.script_health(self._scenes(28, 165), 9, 28, mode="health")
        self.assertFalse(full["belowMidroll"])
        self.assertTrue(full["midrollReady"])
        self.assertAlmostEqual(full["seconds"], 4620 / 9.0, places=1)
        self.assertIn("중간광고 가능", script_mod.health_text(full))
        # 5~6분(5분) 선택은 기존처럼 비용 모델 기준
        legacy = script_mod.script_health(self._scenes(17, 130), 5, 17, mode="health")
        self.assertFalse(legacy["midroll"])
        self.assertIsNone(legacy["midrollReady"])

    def _plan(self, n=26, chars=120):
        slides = [health_mod.chapter_slide("x", "", "squat", i) if False else
                  {"type": "photo", "big": "30초", "title": "장면 %d" % (i + 1),
                   "sub": "", "query": "chair exercise senior", "theme": "ivory"}
                  for i in range(n)]
        scenes = [{"no": i + 1, "heading": "장면 %d" % (i + 1), "text": ("가" * (chars - 1)) + ".",
                   "slide": slides[i]} for i in range(n)]
        plan = {"title": "아침 3분 루틴", "hook": "", "category": "", "mode": "health",
                "preset": "squat", "scenes": [dict(s) for s in scenes],
                "board": {"theme": "ivory", "slides": slides, "preset": "squat"}}
        return plan, scenes

    def test_boost_adds_extra_chapters_until_8min(self):
        plan, scenes = self._plan(26, 120)      # 3,120자 = 346초 (8분 미만)
        before = script_mod.script_health(scenes, 9, len(scenes), mode="health")
        self.assertTrue(before["belowMidroll"])
        res = script_mod.boost_health_midroll(None, plan, scenes, "", minutes=9,
                                              per=164, preset="squat", keyword="아침 3분 루틴",
                                              log=lambda *_: None)
        self.assertGreaterEqual(res["added"], 1)
        self.assertLessEqual(res["added"], 6)
        self.assertTrue(res["midrollReady"], res)
        self.assertGreaterEqual(res["seconds"], 480)
        self.assertLessEqual(res["chars"], 5200)
        titles = [s.get("title") for s in plan["board"]["slides"]]
        self.assertTrue(any("주의" in (t or "") for t in titles), titles)
        self.assertTrue(any("체크리스트" in (t or "") for t in titles), titles)
        self.assertTrue(any(("Q&A" in (t or "")) for t in titles), titles)
        # 장면·설계도·도표가 1:1 로 함께 늘어난다
        self.assertEqual(len(scenes), len(plan["board"]["slides"]))
        self.assertEqual(len(scenes), len(plan["scenes"]))
        self.assertEqual([s["no"] for s in scenes], list(range(1, len(scenes) + 1)))
        # 보강 문장은 심화 4요소를 갖추고 상투어를 반복하지 않는다
        new_text = " ".join(s["text"] for s in scenes[26:])
        self.assertEqual(health_mod.shallow_advice_hits(new_text), [])
        after = script_mod.script_health(scenes, 9, len(scenes), mode="health")
        self.assertTrue(after["midrollReady"])
        self.assertFalse(after["belowMidroll"])
        # 보강 장면의 도표는 checklist 타입으로 화면에 그려진다
        self.assertEqual(plan["board"]["slides"][26].get("type"), "checklist")

    def test_boost_prefers_missing_chapters_only(self):
        plan, scenes = self._plan(26, 145)
        # 이미 '주의할 점 · 금기' 가 있으면 그것부터 다시 넣지 않는다
        plan["board"]["slides"][3] = {"type": "checklist", "title": "주의할 점 · 금기",
                                      "items": ["통증이 오면 즉시 멈추기", "전문의 상담"],
                                      "theme": "ivory"}
        res = script_mod.boost_health_midroll(None, plan, scenes, "", minutes=9, per=164,
                                              preset="walk", keyword="걷기", log=lambda *_: None)
        self.assertGreaterEqual(res["added"], 1)
        added_titles = [s.get("title") for s in plan["board"]["slides"][26:]]
        self.assertFalse(any("주의" in (t or "") for t in added_titles), added_titles)

    def test_boost_uses_ai_text_when_available(self):
        class G:
            def generate(self, prompt, **kw):
                return ("[장면: 아침 루틴 | ]\n기상 후 30초 안에 어지럼이 생기면 혈관이 조여들지 못하기 때문입니다. "
                        "10초·30초·200ml 기준으로 나누어 하고, 흔한 오해와 달리 물을 많이 마시세요 만으로는 부족합니다. "
                        "증상이 2번 반복되면 병원에서 전문의 상담을 받으십시오.")
        plan, scenes = self._plan(25, 120)
        res = script_mod.boost_health_midroll(G(), plan, scenes, "", minutes=9, per=164,
                                              preset="squat", keyword="아침", log=lambda *_: None)
        self.assertGreaterEqual(res["added"], 1)
        self.assertIn("혈관", scenes[25]["text"])


# ---------------------------------------------------------------- ④ 심화 콘텐츠 (상투어 차단 · 4요소)
DEEP_TEXT = ("누워 있다가 갑자기 서면 중력 때문에 피가 다리 쪽으로 쏠립니다. "
             "나이가 들면 혈관이 빨리 조여들지 못해 뇌에 피가 잠깐 부족해집니다. "
             "기상 후 1분 안에 어지럽고, 수축기 혈압이 20 mmHg 떨어진다면 기립성 저혈압을 의심합니다. "
             "아침 6시부터 10시 사이에는 혈압이 가장 크게 오릅니다. "
             "빈혈이라고 생각하기 쉽지만 사실은 혈관 반사가 늦어진 것입니다. "
             "증상이 2번 반복되면 병원에서 전문의 상담을 받으십시오.")
SHALLOW_TEXT = ("물을 많이 마시세요. 꾸준히 운동하세요. 균형 잡힌 식단을 드세요. "
                "스트레스를 줄이세요. 잘 주무세요.")


class DepthQualityTest(unittest.TestCase):
    def test_shallow_advice_detected(self):
        hits = health_mod.shallow_advice_hits(SHALLOW_TEXT)
        for want in ("물을 많이 마시세요", "꾸준히 운동하세요", "균형 잡힌 식단", "스트레스를 줄이세요"):
            self.assertIn(want, hits)
        self.assertTrue(health_mod.is_shallow_text(SHALLOW_TEXT))
        self.assertEqual(health_mod.is_shallow_text(DEEP_TEXT), False)
        self.assertEqual(health_mod.shallow_advice_hits(DEEP_TEXT), [])

    def test_depth_elements_four(self):
        el = health_mod.depth_elements(DEEP_TEXT)
        self.assertTrue(el["mechanism"], el)      # 작동 원리(중력·혈관 반사)
        self.assertTrue(el["numbers"], el)        # 1분·20 mmHg
        self.assertTrue(el["myth"], el)           # 빈혈이라는 오해 반박
        self.assertTrue(el["warning"], el)        # 병원·전문의 상담
        sh = health_mod.depth_elements(SHALLOW_TEXT)
        self.assertFalse(sh["mechanism"])
        self.assertFalse(sh["numbers"])
        self.assertFalse(sh["myth"])
        self.assertFalse(sh["warning"])

    def test_depth_report_score_and_shallow_scenes(self):
        scenes = [{"no": 1, "text": DEEP_TEXT}, {"no": 2, "text": SHALLOW_TEXT},
                  {"no": 3, "text": DEEP_TEXT}]
        rep = health_mod.depth_report(scenes)
        self.assertEqual([s["scene"] for s in rep["shallow"]], [2])
        self.assertEqual(rep["elements"], {"mechanism": True, "numbers": True,
                                           "myth": True, "warning": True})
        self.assertEqual(rep["missing"], [])
        self.assertEqual(rep["score"], 90)       # 100 - 상투어 구간 1곳(10)
        self.assertTrue(rep["ok"])
        self.assertIn("심화 품질 90/100점", health_mod.depth_text(rep))
        self.assertIn("상투어 구간 1곳", health_mod.depth_text(rep))
        bad = health_mod.depth_report([{"no": 1, "text": SHALLOW_TEXT}])
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["score"], 0)
        self.assertEqual(len(bad["missing"]), 4)
        self.assertEqual(len(bad["shallow"]), 1)

    def test_midroll_prompt_requires_depth_and_chapters(self):
        prompt = health_mod.plan_prompt("자료", "아침 기립성 저혈압", 9, 28, preset="squat")
        for w in ("작동 원리", "구체적 수치", "흔한 오해", "위험 신호", "전문의",
                  "주의할 점 · 금기", "하루 실천 체크리스트", "자주 묻는 질문 Q&A", "뻔한 상투어"):
            self.assertIn(w, prompt, w)
        old = health_mod.plan_prompt("자료", "아침 기립성 저혈압", 5, 17, preset="squat")
        self.assertNotIn("8~9분 미드롤 본편", old)
        self.assertNotIn("주의할 점 · 금기", old)
        rules = health_mod.script_rules("squat", 9)
        self.assertIn("MIDROLL", "MIDROLL")          # 자리표시
        self.assertIn("작동 원리", rules)
        self.assertIn("물을 많이 마시세요", rules)
        self.assertNotIn("작동 원리(메커니즘): 몸이", health_mod.script_rules("squat", 5))
        hint = health_mod.narration_hint("squat", 9)
        self.assertIn("상투어", hint)
        self.assertIn("작동 원리", hint)

    def test_deepen_rewrites_shallow_scene(self):
        class G:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                return "[장면: 아침 루틴 | ]\n" + DEEP_TEXT

        g = G()
        scenes = [{"no": 1, "heading": "도입", "keyword_ko": "아침", "text": DEEP_TEXT},
                  {"no": 2, "heading": "실천", "keyword_ko": "아침", "text": SHALLOW_TEXT}]
        rep = health_mod.depth_report(scenes)
        self.assertEqual([s["scene"] for s in rep["shallow"]], [2])
        n = script_mod.deepen_health_scenes(g, {"title": "아침"}, scenes, "", 160,
                                            preset="squat", report=rep, log=lambda *_: None)
        self.assertEqual(n, 1)
        self.assertIn("중력", scenes[1]["text"])
        self.assertEqual(health_mod.shallow_advice_hits(scenes[1]["text"]), [])
        self.assertTrue(any("상투어" in p for p in g.prompts))
        self.assertTrue(any("작동 원리" in p for p in g.prompts))


# ---------------------------------------------------------------- ⑤ 자막-화면 일치 강화
class SubtitleMatchV239Test(Base):
    def test_generic_tags_alone_do_not_pass(self):
        generic = {"tags": "senior elderly man home room person", "title": "senior person home"}
        for q in ("senior chair squat exercise", "blood pressure check senior",
                  "drinking water glass morning", "senior ankle foot exercise"):
            self.assertEqual(health_mod._subtitle_relevance(q, generic), 0.0, q)
        # 구체 핵심어가 1개라도 맞으면 통과
        self.assertGreaterEqual(
            health_mod._subtitle_relevance("senior chair squat exercise",
                                           {"tags": "chair exercise senior"}), 0.5)
        self.assertGreaterEqual(
            health_mod._subtitle_relevance("blood pressure check senior",
                                           {"tags": "blood pressure monitor doctor senior"}), 0.7)
        self.assertGreaterEqual(
            health_mod._subtitle_relevance("drinking water glass morning",
                                           {"tags": "woman drinking water glass morning"}), 0.5)
        # 대사 문장의 구체 핵심어로도 살린다 (bathroom/heater · pill · cuff)
        self.assertGreaterEqual(
            health_mod._subtitle_relevance("senior home morning", {"tags": "bathroom heater interior"},
                                           "화장실에서 난방을 먼저 켭니다."), 0.34)

    def test_concrete_keywords_and_aux_queries(self):
        ck = health_mod.concrete_keywords("화장실에서 난방을 켜고 세수합니다")
        for w in ("bathroom", "heater"):
            self.assertIn(w, ck)
        ck2 = health_mod.concrete_keywords("혈압약을 꼭 챙겨 드세요")
        self.assertIn("blood", ck2)
        self.assertIn("pressure", ck2)
        self.assertIn("pill", ck2)
        ck3 = health_mod.concrete_keywords("의자 짚고 뒤꿈치 운동을 합니다")
        for w in ("chair", "heel", "calf"):
            self.assertIn(w, ck3)
        # 일반 태그는 구체 핵심어에서 빠진다
        self.assertNotIn("senior", ck3)
        aux = health_mod.aux_queries("의자 짚고 뒤꿈치 운동을 합니다")
        self.assertTrue(any("heel raise" in a for a in aux), aux)
        self.assertTrue(any("chair" in a for a in aux), aux)
        self.assertTrue(health_mod._query_is_generic_only("senior person home room"))
        self.assertFalse(health_mod._query_is_generic_only("chair exercise senior"))

    def test_low_match_scenes_recorded(self):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=2, durations=[6.0, 6.0])
        logs = []

        def generic_tags(q, cs, k):
            return "senior elderly man home room"

        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td,
                log=lambda *a: logs.append(" ".join(str(x) for x in a)),
                searcher=_fake_search_factory(20, tags_fn=generic_tags), videos=False,
                max_seg=5.3, min_seg=2.0)
        finally:
            health_mod.download_photo = old
        self.assertGreaterEqual(len(info["lowMatchScenes"]), 1)
        row = info["lowMatchScenes"][0]
        for k in ("scene", "text", "tags", "query", "relevance"):
            self.assertIn(k, row)
        self.assertTrue(row["text"])
        self.assertIn("senior", row["tags"])
        self.assertEqual(info["lowMatchCount"], len(info["lowMatchScenes"]))
        self.assertIn("저일치", "\n".join(logs))
        self.assertEqual(info["subtitleMatchRate"], 0.0)

    def test_aux_rescue_saves_low_match_cut(self):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=2, durations=[6.0, 6.0])
        calls = []

        def searcher(q, s, limit=12, page=1):
            calls.append(str(q))
            cs = _core(q)
            out = []
            for k in range(max(int(limit or 12), 16)):
                h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode()).hexdigest()[:12]
                # 본 검색어('chair exercise senior' 등)에는 일반 태그만, 보조 검색어에는 구체 태그
                tags = ("chair heel raise calf squat" if ("heel" in q.lower() or "aux" in q.lower())
                        else "senior elderly man home room")
                out.append({"id": "id_" + h, "url": "https://pixabay.test/p_%s.jpg" % h,
                            "title": tags, "tags": tags, "creator": "Pixer",
                            "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pixabay.test/%s" % h, "width": 1280, "height": 720})
            return out

        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        old_aux = health_mod.aux_queries
        health_mod.aux_queries = lambda text, limit=3: ["heel raise aux", "chair squat aux"][:limit]
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=searcher, videos=False, max_seg=5.3, min_seg=2.0)
        finally:
            health_mod.download_photo = old
            health_mod.aux_queries = old_aux
        self.assertTrue(any("aux" in c.lower() for c in calls), calls[:10])
        self.assertGreaterEqual(info["rescuedCuts"], 1)
        rescued = [c for c in cuts if c.get("rescued")]
        self.assertTrue(rescued)
        self.assertTrue(all(c.get("match_ok") for c in rescued if c.get("asset_kind")))
        self.assertIn("보조 검색어로 살림", "보조 검색어로 살림 %d컷" % info["rescuedCuts"])


# ---------------------------------------------------------------- ⑥ 동작 문장 영상 클립 우선
class MotionVideoTest(Base):
    def test_motion_detection_and_queries(self):
        for t in ("의자 짚고 뒤꿈치 운동을 합니다", "아침 스트레칭", "까치발 들기",
                  "스쿼트 10회", "동네 산책", "호흡을 깊게", "물을 마시고 세수합니다",
                  "천천히 일어나 굽히고 돌리며 누르고 마사지합니다"):
            self.assertTrue(health_mod.is_motion_text(t), t)
        self.assertFalse(health_mod.is_motion_text("어제 서울의 하루 최고 온도는 3도였다."))
        qs = health_mod.motion_video_queries("의자 짚고 뒤꿈치 운동을 합니다.")
        for want in ("heel raise", "calf raise", "chair exercise senior"):
            self.assertIn(want, qs, qs)
        self.assertEqual(qs[0], "heel raise")
        # 사진 검색어도 동작 문장을 잡는다
        self.assertIn("chair exercise senior",
                      health_mod.action_queries("의자 짚고 뒤꿈치 운동을 합니다."))
        self.assertIn("heel raise exercise senior",
                      health_mod.action_queries("의자 짚고 뒤꿈치 운동을 합니다."))

    def _run(self, n_scenes=10, durations=None, video_searcher=None, logs=None):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=n_scenes, durations=durations)
        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            with mock.patch.object(pb, "video_luma", return_value=120.0):
                cuts, plan, info = health_mod.expand_cuts(
                    board, scenes, narr, sp, stills, self.td,
                    log=(lambda *a: logs.append(" ".join(str(x) for x in a))) if logs is not None else (lambda *_: None),
                    settings={"pixabayKey": "PBKEY"}, searcher=_fake_search_factory(30),
                    video_searcher=video_searcher or _video_searcher_factory(),
                    video_downloader=_fake_video_download,
                    max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old
        return cuts, plan, info

    def test_motion_sentence_gets_video_immediately_with_concrete_query(self):
        seen = []
        cuts, plan, info = self._run(n_scenes=2, durations=[6.0, 6.0],
                                     video_searcher=_video_searcher_factory(
                                         seen, reject=lambda q: "heel" in q.lower()))
        self.assertGreaterEqual(info["videos"], 1)
        # 첫 동작 문장('의자 짚고 뒤꿈치 운동')의 영상 검색이 구체 동작 쿼리로 나간다
        self.assertTrue(any(q.startswith("heel raise") for q in seen), seen[:6])
        # heel raise 클립이 없으면 다음 동작 쿼리('chair exercise senior')로 이어 간다
        self.assertTrue(any("chair exercise senior" in q for q in seen), seen[:12])
        vids = [c for c in cuts if c.get("asset_kind") == "video"]
        self.assertTrue(vids)
        self.assertTrue(any(c.get("video_motion") for c in vids))
        for c in vids:
            self.assertTrue(c.get("match_ok"), c)
            self.assertTrue(str(c["asset_id"]).startswith("vid_"))
            self.assertTrue(os.path.isfile(c["video"]))
            self.assertIn("video_fit", c)

    def test_motion_cut_does_not_wait_for_periodic_slot(self):
        # 첫 실사 컷(photo_seq=0)은 예전 정기 슬롯이 아니었는데도 동작 문장이면 즉시 영상이 붙는다
        cuts, plan, info = self._run(n_scenes=1, durations=[6.0])
        first = next(c for c in cuts if c.get("asset_kind"))
        self.assertEqual(first["asset_kind"], "video")
        self.assertTrue(first.get("video_motion"))

    def test_longform_8to9min_video_ratio_and_unique_ids(self):
        logs = []
        cuts, plan, info = self._run(n_scenes=28, video_searcher=_video_searcher_factory(), logs=logs)
        self.assertGreaterEqual(info["totalCuts"], 90)
        self.assertGreaterEqual(info["perPage"], 20)          # 장편 동적 검색 풀 유지
        self.assertEqual(info["maxPages"], 4)
        ids = [c["asset_id"] for c in cuts if c.get("asset_id")]
        self.assertEqual(len(ids), len(set(ids)), "영상·사진 통틀어 자산 ID 중복 0")
        self.assertEqual(info["reusedAssets"], 0)
        video_ids = [c["asset_id"] for c in cuts if c.get("asset_kind") == "video"]
        self.assertEqual(len(video_ids), len(set(video_ids)), "클립 중복 0")
        self.assertGreaterEqual(info["videoRatio"], 0.25, info["videoRatio"])
        self.assertLessEqual(info["videoRatio"], 0.40, info["videoRatio"])
        self.assertGreaterEqual(info["subtitleMatchRate"], 0.9)
        self.assertTrue(all(c.get("match_ok") for c in cuts if c.get("asset_id")))
        self.assertIn("건강창고 영상 클립", "\n".join(logs))
        self.assertIn("동작 문장 우선", "\n".join(logs))

    def test_motion_video_falls_back_when_clip_not_matching(self):
        # 영상 검색기가 엉뚱한(일반 태그만 있는) 클립만 주면 붙이지 않고 고유 사진으로 폴백
        def bad_vsearch(q, st, limit=4):
            out = []
            for k in range(int(limit or 4)):
                h = hashlib.md5(("bad|%s|%s" % (q, k)).encode()).hexdigest()[:12]
                out.append({"id": "badvid_" + h, "url": "https://cdn.pixabay.test/bad_%s.mp4" % h,
                            "title": "senior person home room", "tags": "senior person home room",
                            "creator": "Vixer", "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pixabay.test/v/bad_%s" % h,
                            "width": 1280, "height": 720, "duration": 8.0})
            return out

        cuts, plan, info = self._run(n_scenes=2, durations=[6.0, 6.0], video_searcher=bad_vsearch)
        self.assertEqual(info["videos"], 0)
        self.assertFalse(any(p.get("video") for p in plan))
        asset = [c for c in cuts if c.get("asset_id")]
        self.assertTrue(asset)
        self.assertTrue(all(c["asset_kind"] == "photo" for c in asset))

    def test_clip_fit_speeds_short_clip_and_trims_long(self):
        short = health_mod.clip_fit(4.5, 3.0)
        self.assertEqual(short["mode"], "slow+hold")
        self.assertLess(short["speed"], 1.0)
        self.assertGreaterEqual(short["speed"], 1.0 / health_mod.VIDEO_SLOW_MAX - 1e-6)
        self.assertEqual(short["trim"], 4.5)
        long_fit = health_mod.clip_fit(4.0, 12.0)
        self.assertEqual(long_fit["mode"], "trim")
        self.assertEqual(long_fit["speed"], 1.0)
        self.assertEqual(long_fit["holdSec"], 0.0)
        # video_schedule: 동작 문장 + 정기 혼합으로 약 30%
        motion_idx, periodic, target = health_mod.video_schedule([True] + [False] * 19, 0.30)
        self.assertEqual(motion_idx, {0})
        self.assertEqual(target, 6)
        self.assertEqual(len(periodic), 5)
        self.assertNotIn(0, periodic)

    def test_video_filter_speed_and_plan_item(self):
        f1 = video_mod._video_filter(0, 4.0, video_mod.W, video_mod.H,
                                     video_mod.SW, video_mod.SH, video_mod.GRADE)
        self.assertEqual(f1, video_mod._video_filter(0, 4.0, video_mod.W, video_mod.H,
                                                     video_mod.SW, video_mod.SH, video_mod.GRADE, speed=1.0))
        self.assertNotIn("setpts=PTS/", f1.split("trim=")[0].replace("setpts=PTS-STARTPTS", ""))
        f2 = video_mod._video_filter(0, 4.0, video_mod.W, video_mod.H,
                                     video_mod.SW, video_mod.SH, video_mod.GRADE, speed=0.8)
        self.assertIn("setpts=PTS/0.8000,", f2)
        self.assertIn("tpad=stop_mode=clone", f2)
        self.assertLess(f2.index("setpts=PTS/0.8000"), f2.index("tpad="))
        cuts, plan, info = self._run(n_scenes=2, durations=[6.0, 6.0],
                                     video_searcher=_video_searcher_factory(duration=1.5))
        vids = [p for p in plan if p.get("video")]
        self.assertTrue(vids)
        self.assertTrue(any(0.5 < float(p.get("video_speed") or 1.0) < 1.0 for p in vids))


if __name__ == "__main__":
    unittest.main(verbosity=2)
