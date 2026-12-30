# -*- coding: utf-8 -*-
"""v2.3.36 — 🛠 원리·공학 「시도 → 실패 → 다음 해법 → 완성」 쇼츠 템플릿 (생활상식 20% 축 혼합).

성재님 2026-12-23 — `지식통` 쇼츠 「바다 한가운데 교각은 어떻게 세울까?」를 보내며
"이것도 좋네" → 선택 카드 「알고보면 TV의 '생활상식 20%' 축에 섞어 자동 생성 (채널 하나로 집중)」.

  · `engine/how_it_works.py` — 예시 주제 시드 16개 · 5단계(hook → attempt1_fail →
    attempt2_fail → breakthrough → complete) 대본 프롬프트 · 구조 검증기 · 폴백 ·
    단계별 검색어/장면 계획 · 9:16 알고보면 TV 안전 구역/배지/색감.
  · 길이: 60~72초 · 384~460자(6.4자/초) · 단계별 최소 글자 수.
  · `golden_axes` 생활상식(집관리) 20% 축 안에서 기존 생활 주제와 50:50 로테이션
    (설정 topicAxes.howItWorks {enabled, share} · 화면 토글 howOpt · 비율 howShare).
  · 기존 건강 50% · 연금 30% · essay 모드 · 9:16 안전 구역은 그대로 보존.

    python -m unittest tests.test_v2336 -v
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import golden_axes as gx       # noqa: E402
from engine import health as health_mod    # noqa: E402
from engine import how_it_works as hiw    # noqa: E402
from engine import shorts as shorts_mod    # noqa: E402
from engine import updater as updater_mod  # noqa: E402
from engine import util as util_mod        # noqa: E402
from engine import version as version_mod  # noqa: E402

STAGE_KO = ("① 후킹 질문", "② 1차 시도", "③ 2차 시도", "④ 돌파 해법", "⑤ 완성")


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2336_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전·배포
class VersionTest(unittest.TestCase):
    def test_version_is_2336_and_version_json(self):
        # v2.3.37 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.36 기능이 남아 있는지 본다)
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 36))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertIn("sha256", v)
        self.assertIn("size", v)
        self.assertTrue(str(v.get("notes") or "").strip())

    def test_readme_and_ui_mention_v2336(self):
        readme = open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8").read()
        self.assertIn("v2.3.36", readme)
        self.assertIn("원리·공학", readme)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ("howOpt", "howShare", "saveHowOpt", "howItWorksEnabled", "howItWorksShare",
                  "원리·공학", "「시도→실패→해결」", "생활상식 축 안"):
            self.assertIn(w, html, w)


# ---------------------------------------------------------------- ② 예시 주제 시드
class SeedsTest(unittest.TestCase):
    def test_minimum_seeds_unique(self):
        for attr in ("SEEDS", "SEED_KEYS", "SEED_BY_KEY", "STAGES", "STAGE_LABELS",
                     "STAGE_MIN_CHARS", "SEC_MIN", "SEC_MAX", "CHARS_MIN", "CHARS_MAX",
                     "CHARS_PER_SEC"):
            self.assertTrue(hasattr(hiw, attr), attr)
        self.assertGreaterEqual(len(hiw.SEEDS), 12)
        self.assertEqual(len(hiw.SEEDS), 16)
        self.assertEqual(len(set(hiw.SEED_KEYS)), len(hiw.SEEDS))
        titles = [s["title"] for s in hiw.SEEDS]
        self.assertEqual(len(set(gx._norm_title(t) for t in titles)), len(titles))
        self.assertEqual(len(hiw.seed_list()), len(hiw.SEEDS))
        for s in hiw.SEEDS:
            self.assertTrue(s["key"] and s["title"])
            self.assertEqual(tuple(s["stages"].keys()), hiw.STAGES)
            self.assertEqual(tuple(s["queries"].keys()), hiw.STAGES)
            qs = [q.lower() for q in s["queries"].values()]
            self.assertEqual(len(qs), len(set(qs)), "단계별 검색어가 겹치면 안 된다: " + s["key"])

    def test_example_topics_include_brief_seeds(self):
        joined = " ".join(s["title"] + " " + " ".join(s["stages"].values()) for s in hiw.SEEDS)
        for kw in ("교각", "코퍼댐", "트레미관", "비행기 창문", "지하철", "현수교",
                   "테트라포드", "댐퍼", "에스컬레이터", "압력밥솥"):
            self.assertIn(kw, joined, kw)

    def test_every_seed_script_is_valid_structure_and_length(self):
        for s in hiw.SEEDS:
            sc = hiw.fallback_script(s)
            v = hiw.validate(sc)
            self.assertTrue(v["ok"], "%s: %s" % (s["key"], v["issues"]))
            self.assertEqual(v["stageOrder"], list(hiw.STAGES))
            self.assertGreaterEqual(v["chars"], hiw.CHARS_MIN)
            self.assertLessEqual(v["chars"], hiw.CHARS_MAX)
            self.assertGreaterEqual(v["seconds"], hiw.SEC_MIN)
            self.assertLessEqual(v["seconds"], hiw.SEC_MAX)
            self.assertEqual(v["missing"], [])
            self.assertEqual(v["shortStages"], [])
            for k in hiw.STAGES:
                self.assertGreaterEqual(v["stages"][k]["chars"], hiw.STAGE_MIN_CHARS[k])

    def test_target_constants(self):
        self.assertEqual((hiw.SEC_MIN, hiw.SEC_MAX), (60, 72))
        self.assertEqual(hiw.CHARS_PER_SEC, 6.4)
        self.assertGreaterEqual(hiw.CHARS_MIN, 380)
        self.assertLessEqual(hiw.CHARS_MIN, 384)
        self.assertLessEqual(hiw.CHARS_MAX, 460)
        self.assertEqual(round(hiw.CHARS_MIN / hiw.CHARS_PER_SEC, 1), 60.0)
        self.assertLessEqual(hiw.estimate_seconds(hiw.CHARS_MAX), 72.0)


# ---------------------------------------------------------------- ③ 5단계 구조 검증기
class ValidatorTest(Base):
    def _sc(self, key="sea_bridge"):
        return hiw.fallback_script(hiw.SEED_BY_KEY[key])

    def test_fallback_and_validate_ok(self):
        sc = self._sc()
        v = hiw.validate(sc)
        self.assertTrue(v["ok"])
        self.assertTrue(v["lengthOk"] and v["secOk"] and v["orderOk"])
        self.assertEqual(v["issues"], [])
        self.assertEqual(len(sc["stages"]), 5)

    def test_missing_stage_fails(self):
        sc = self._sc()
        bad = {"stages": [x for x in sc["stages"] if x["stage"] != "breakthrough"]}
        v = hiw.validate(bad)
        self.assertFalse(v["ok"])
        self.assertEqual(v["missing"], ["breakthrough"])
        self.assertTrue(any("빠진 단계" in i for i in v["issues"]))
        # 4단계뿐이라도 순서는 맞지만 통과하지 못한다
        self.assertFalse(hiw.validate({"stages": sc["stages"][:4]})["ok"])

    def test_wrong_order_fails(self):
        sc = self._sc()
        st = list(sc["stages"])
        st[1], st[2] = st[2], st[1]
        v = hiw.validate({"stages": st})
        self.assertFalse(v["ok"])
        self.assertFalse(v["orderOk"])

    def test_short_stage_fails(self):
        sc = self._sc()
        st = [dict(x) for x in sc["stages"]]
        st[3]["text"] = st[3]["text"][:20]
        v = hiw.validate({"stages": st})
        self.assertFalse(v["ok"])
        self.assertIn("breakthrough", v["shortStages"])
        self.assertTrue(any("짧음" in i for i in v["issues"]))

    def test_too_short_and_too_long_fail(self):
        sc = self._sc()
        short = {"stages": [{"stage": k, "text": t["text"][:3]} for k, t in zip(hiw.STAGES, sc["stages"])]}
        v = hiw.validate(short)
        self.assertFalse(v["ok"])
        self.assertFalse(v["lengthOk"])
        long_sc = {"stages": [{"stage": k, "text": t["text"] + " " + t["text"]}
                              for k, t in zip(hiw.STAGES, sc["stages"])]}
        v2 = hiw.validate(long_sc)
        self.assertFalse(v2["ok"])
        self.assertFalse(v2["lengthOk"])
        self.assertGreater(v2["chars"], hiw.CHARS_MAX)

    def test_unstructured_text_is_rejected(self):
        v = hiw.validate("바다 한가운데 교각은 이렇게 세웁니다. 아주 긴 줄글입니다.")
        self.assertFalse(v["ok"])
        self.assertEqual(len(v["missing"]), 5)

    def test_parse_json_string_and_dict(self):
        sc = self._sc("plane_window")
        raw = json.dumps({"title": "비행기 창문은 왜 둥글까?", "hook": sc["stages"][0]["text"],
                          "stages": sc["stages"], "queries": sc["queries"]}, ensure_ascii=False)
        p = hiw.parse_script(raw)
        self.assertEqual(p["title"], "비행기 창문은 왜 둥글까?")
        self.assertEqual([x["stage"] for x in p["stages"]], list(hiw.STAGES))
        self.assertTrue(hiw.validate(p)["ok"])
        p2 = hiw.parse_script({"stages": {k: x["text"] for k, x in zip(hiw.STAGES, sc["stages"])},
                               "queries": sc["queries"]})
        self.assertEqual([x["stage"] for x in p2["stages"]], list(hiw.STAGES))
        self.assertTrue(hiw.validate(p2)["ok"])

    def test_parse_plain_text_with_korean_stage_heads(self):
        sc = self._sc("subway_tunnel")
        text = "\n".join("%s: %s" % (STAGE_KO[i], sc["stages"][i]["text"]) for i in range(5))
        p = hiw.parse_script(text)
        self.assertEqual([x["stage"] for x in p["stages"]], list(hiw.STAGES))
        v = hiw.validate(p)
        self.assertTrue(v["ok"], v["issues"])
        # '1. ~ 5.' 번호만 붙은 다섯 줄도 순서대로 5단계로 읽는다
        text2 = "\n".join("%d. %s" % (i + 1, sc["stages"][i]["text"]) for i in range(5))
        p2 = hiw.parse_script(text2)
        self.assertEqual([x["stage"] for x in p2["stages"]], list(hiw.STAGES))
        self.assertTrue(hiw.validate(p2)["ok"])
        # JSON 에 섞인 잡문이 있어도 JSON 블록을 꺼낸다
        raw3 = "다음은 대본입니다.\n" + json.dumps({"title": "T", "stages": sc["stages"]},
                                                ensure_ascii=False) + "\n끝."
        self.assertTrue(hiw.validate(hiw.parse_script(raw3))["ok"])


# ---------------------------------------------------------------- ④ 대본 프롬프트
class PromptTest(unittest.TestCase):
    def test_build_prompt_has_structure_length_and_visual_rules(self):
        topic = {"title": "바다 한가운데 교각은 어떻게 세울까?", "hook": "어떻게 세울까요?",
                 "seedKey": "sea_bridge"}
        pr = hiw.build_prompt(topic)
        for k in hiw.STAGES:
            self.assertIn(k, pr)
        for w in ("알고보면 TV", "384~460자", "60~72초", "5단계", "Pixabay", "밝은",
                  "중복 0", "JSON", "queries", "attempt1_fail", "breakthrough", "complete",
                  "바다 한가운데 교각은 어떻게 세울까?", "코퍼댐"):
            self.assertIn(w, pr, w)

    def test_build_prompt_topic_only_and_extra_rules(self):
        pr = hiw.build_prompt("비행기 창문은 왜 둥글까?", extra_rules="숫자는 연도만 쓴다.")
        self.assertIn("비행기 창문은 왜 둥글까?", pr)
        self.assertIn("숫자는 연도만 쓴다.", pr)
        self.assertIn("사실 근거", hiw.build_prompt({"title": hiw.SEEDS[0]["title"]}))
        # 시드를 따로 넘기면 그 사실 근거가 들어간다
        pr2 = hiw.build_prompt("새 주제", seed=hiw.SEED_BY_KEY["tetrapod"])
        self.assertIn("테트라포드", pr2)

    def test_prompt_output_schema_roundtrip(self):
        sc = hiw.fallback_script(hiw.SEEDS[2])
        out = {"title": hiw.SEEDS[2]["title"], "hook": sc["stages"][0]["text"],
               "stages": sc["stages"], "queries": sc["queries"]}
        parsed = hiw.parse_script(json.dumps(out, ensure_ascii=False))
        self.assertTrue(hiw.validate(parsed)["ok"])
        self.assertEqual(hiw.queries_for(parsed), [sc["queries"][k] for k in hiw.STAGES])


# ---------------------------------------------------------------- ⑤ 장면 계획·시각 규칙·9:16 안전 구역
class SceneStyleTest(Base):
    def test_scene_plan_five_beats_and_timing(self):
        sc = hiw.fallback_script(hiw.SEEDS[0])
        plan = hiw.scene_plan(sc)
        self.assertEqual([p["stage"] for p in plan], list(hiw.STAGES))
        self.assertEqual([p["index"] for p in plan], [0, 1, 2, 3, 4])
        prev_end = 0.0
        for p in plan:
            self.assertAlmostEqual(p["start"], prev_end, places=2)
            self.assertGreater(p["end"], p["start"])
            self.assertEqual(p["chars"], hiw._chars(p["text"]))
            self.assertAlmostEqual(p["seconds"], round(p["chars"] / hiw.CHARS_PER_SEC, 2), places=2)
            self.assertTrue(p["query"])
            prev_end = p["end"]
        v = hiw.validate(sc)
        self.assertAlmostEqual(prev_end, v["seconds"], delta=1.0)
        self.assertGreaterEqual(v["seconds"], 60)
        self.assertLessEqual(v["seconds"], 72)
        qs = hiw.queries_for(sc)
        self.assertEqual(len(qs), 5)
        self.assertEqual(len(set(q.lower() for q in qs)), 5)

    def test_style_spec_keeps_algobomyeon_safe_zone_and_palette(self):
        sp = hiw.style_spec()
        z = shorts_mod.vertical_safe_zone(720, 1280)
        self.assertEqual(sp["safeZone"], z)
        self.assertEqual(sp["safeZone"]["badgeMinY"], 122)
        self.assertEqual(sp["safeZone"]["titleTop"], 179)
        self.assertEqual(sp["safeZone"]["titleBottom"], 307)
        # v2.3.77 — 864(0.675H) → 653(0.51H): 유튜브 쇼츠 하단 UI(화면 위 65%) 위로 자막을 올림
        self.assertEqual(sp["safeZone"]["subBottom"], 653)
        self.assertEqual(sp["safeZone"]["left"], 58)
        self.assertEqual(sp["safeZone"]["right"], 605)
        self.assertEqual(sp["badge"], "알고보면")
        self.assertEqual(sp["aspect"], "9:16")
        self.assertEqual(sp["frame"], "shorts.make_health_frame")
        self.assertEqual(sp["palette"]["chipFill"], shorts_mod.VERT_CHIP_FILL)
        self.assertEqual(sp["palette"]["chipLine"], shorts_mod.VERT_CHIP_LINE)
        self.assertEqual(sp["palette"]["ink"], shorts_mod.VERT_INK)
        self.assertEqual(sp["palette"]["dot"], shorts_mod.VERT_DOT)
        self.assertEqual(sp["photoBrightMin"], health_mod.HEALTH_BRIGHT_MIN)
        self.assertTrue(sp["videoClips"] and sp["uniqueAssets"])
        self.assertEqual(sp["cardSec"], 0.0)

    def test_health_frame_with_how_title_and_subtitle_stays_safe(self):
        from PIL import Image
        for i, seed in enumerate(hiw.SEEDS[:6]):
            sc = hiw.fallback_script(seed)
            plan = hiw.scene_plan(sc)
            p = os.path.join(self.td, "f%d.png" % i)
            info = shorts_mod.make_health_frame(p, title=seed["title"],
                                                subtitle=plan[3]["text"], badge=hiw.BADGE)
            self.assertTrue(os.path.isfile(p))
            im = Image.open(p).convert("RGBA")
            self.assertEqual(im.size, (720, 1280))
            bx0, by0, bx1, by1 = info["badge"]
            self.assertGreaterEqual(by0, 122, "배지 y>=122px")
            self.assertTrue(info["titleBoxes"])
            self.assertGreaterEqual(min(b[1] for b in info["titleBoxes"]), 179)
            self.assertLessEqual(max(b[3] for b in info["titleBoxes"]), 307 + 1)
            for b in info["titleBoxes"]:
                self.assertGreaterEqual(b[0], 58)
                self.assertLessEqual(b[2], 605 + 1)
            sx0, sy0, sx1, sy1 = info["subtitle"]
            self.assertLessEqual(sy1, 864)
            self.assertLessEqual(sx1, 605 + 1)
            self.assertGreaterEqual(sx0, 58)
            self.assertEqual(im.getpixel((700, 1100))[3], 0)
            self.assertEqual(im.getpixel((360, 1000))[3], 0)

    def test_summary_line(self):
        line = hiw.summary_line()
        for w in ("원리·공학", "60~72", "384~460", "hook", "attempt1_fail", "complete",
                  "알고보면", "16"):
            self.assertIn(w, line)
        self.assertEqual(hiw.topic_payload(hiw.SEEDS[0])["format"], hiw.FORMAT)
        pl = hiw.topic_payload(hiw.SEEDS[0])
        self.assertTrue(pl["howItWorks"]["ok"])
        self.assertEqual(len(pl["howItWorks"]["stages"]), 5)


# ---------------------------------------------------------------- ⑥ 황금 3축 생활상식 20% 축 로테이션
class RotationTest(unittest.TestCase):
    def test_defaults_and_normalize(self):
        self.assertEqual(util_mod.DEFAULT_SETTINGS["topicAxes"]["ratios"],
                         {"health": 50, "money": 30, "home": 20})
        self.assertEqual(util_mod.DEFAULT_SETTINGS["topicAxes"]["howItWorks"],
                         {"enabled": True, "share": 50})
        d = gx.default_axes()
        self.assertEqual(d["howItWorks"], {"enabled": True, "share": 50})
        n = gx.normalize({})
        self.assertEqual(n["howItWorks"], {"enabled": True, "share": 50})
        self.assertEqual(n["ratios"], {"health": 50, "money": 30, "home": 20})
        n2 = gx.normalize({"topicAxes": {"howItWorks": {"enabled": False, "share": 300}}})
        self.assertEqual(n2["howItWorks"], {"enabled": False, "share": 100})
        n3 = gx.normalize({"topicAxes": {"howItWorks": {"share": -20}}})
        self.assertEqual(n3["howItWorks"]["share"], 0)
        sm = gx.summary({})
        self.assertEqual(sm["howItWorks"], {"enabled": True, "share": 50})
        self.assertIn("원리·공학 50%", sm["line"])
        self.assertIn("원리·공학", sm["howLine"])
        # 기존 비율 문구는 그대로 남는다
        self.assertEqual([a["percent"] for a in sm["axes"]], [50, 30, 20])
        self.assertEqual(gx.counts_for(10), {"health": 5, "money": 3, "home": 2})

    def test_how_it_works_sequence_alternates(self):
        self.assertEqual(gx.how_it_works_sequence(4), ["home", "how_it_works", "home", "how_it_works"])
        self.assertEqual(gx.how_it_works_counts(4), {"home": 2, "how_it_works": 2})
        self.assertEqual(gx.how_it_works_counts(10), {"home": 5, "how_it_works": 5})
        self.assertEqual(gx.how_it_works_sequence(4, 0), ["home"] * 4)
        self.assertEqual(gx.how_it_works_sequence(4, 100), ["how_it_works"] * 4)
        self.assertEqual(gx.how_it_works_counts(4, 25), {"home": 3, "how_it_works": 1})
        self.assertEqual(gx.how_it_works_counts(4, 75), {"home": 1, "how_it_works": 3})
        seq = gx.how_it_works_sequence(6, 50)
        for x, y in zip(seq, seq[1:]):
            self.assertNotEqual(x, y, "50%는 한 번씩 번갈아 나온다")
        self.assertEqual(gx.how_it_works_sequence(4, 50, offset=1)[0], "how_it_works")

    def test_pick_topics_10_mixes_one_how_in_two_home(self):
        got = gx.pick_topics(10, exclude=[], settings={})
        self.assertEqual(len(got), 10)
        axes = [g["axis"] for g in got]
        self.assertEqual(axes.count("health"), 5)
        self.assertEqual(axes.count("money"), 3)
        self.assertEqual(axes.count("home"), 2)
        homes = [g for g in got if g["axis"] == "home"]
        hows = [g for g in homes if g.get("format") == "how_it_works"]
        self.assertEqual(len(hows), 1)
        self.assertEqual(len([g for g in homes if not g.get("format")]), 1)
        h = hows[0]
        self.assertEqual(h["formatLabel"], hiw.FORMAT_LABEL)
        self.assertEqual(h["stageOrder"], list(hiw.STAGES))
        self.assertTrue(h["seedKey"])
        self.assertTrue(h["howItWorks"]["ok"])
        self.assertEqual([x["stage"] for x in h["howItWorks"]["stages"]], list(hiw.STAGES))
        self.assertEqual(len(h["howItWorks"]["queries"]), 5)
        self.assertTrue(h.get("axisLabel") and h.get("ratio") == 20)
        self.assertEqual(h["title"], hiw.SEED_BY_KEY[h["seedKey"]]["title"])
        # 건강·연금 축에는 원리·공학이 섞이지 않는다
        for g in got:
            if g["axis"] in ("health", "money"):
                self.assertNotIn("format", g)
        self.assertEqual(len({gx._norm_title(g["title"]) for g in got}), 10)

    def test_pick_topics_20_mixes_two_each(self):
        got = gx.pick_topics(20, settings={})
        homes = [g for g in got if g["axis"] == "home"]
        self.assertEqual(len(homes), 4)
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 2)
        self.assertEqual(sum(1 for g in homes if not g.get("format")), 2)
        keys = [g.get("seedKey") for g in homes if g.get("format") == "how_it_works"]
        self.assertEqual(len(set(keys)), 2, "시드는 겹치지 않게 고른다")

    def test_toggle_off_and_share_100(self):
        off = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": False}}})
        self.assertEqual([g for g in off if g.get("format") == "how_it_works"], [])
        off2 = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": True, "share": 0}}})
        self.assertEqual([g for g in off2 if g.get("format") == "how_it_works"], [])
        allhow = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": True, "share": 100}}})
        homes = [g for g in allhow if g["axis"] == "home"]
        self.assertEqual(len(homes), 2)
        self.assertTrue(all(g.get("format") == "how_it_works" for g in homes))
        self.assertEqual(len({g["seedKey"] for g in homes}), 2)
        # 생활상식 2편에는 25% → 0편(내림), 60% → 1편이 원리·공학
        q = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": True, "share": 25}}})
        homes = [g for g in q if g["axis"] == "home"]
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 0)
        q2 = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": True, "share": 60}}})
        homes2 = [g for g in q2 if g["axis"] == "home"]
        self.assertEqual(sum(1 for g in homes2 if g.get("format") == "how_it_works"), 1)

    def test_axes_off_still_health_only_and_suggest_untouched(self):
        off = gx.pick_topics(3, settings={"topicAxes": {"enabled": False}})
        self.assertEqual({g["axis"] for g in off}, {"health"})
        calls = []

        def suggest(key, hint):
            calls.append(key)
            return {"title": "AI주제 " + key, "hook": "훅"}

        got = gx.pick_topics(10, settings={}, suggest=suggest)
        self.assertEqual(len(calls), 9, "원리·공학 자리는 AI 추천 대신 시드를 쓰고 나머지 9편만 추천")
        homes = [g for g in got if g["axis"] == "home"]
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 1)
        normal = [g for g in homes if not g.get("format")]
        self.assertEqual(normal[0]["title"], "AI주제 home")

    def test_used_seed_is_skipped_and_exhausted_falls_back(self):
        seed0 = hiw.SEEDS[0]
        got = gx.pick_topics(10, exclude=[seed0["title"]], settings={})
        hows = [g for g in got if g.get("format") == "how_it_works"]
        self.assertEqual(len(hows), 1)
        self.assertNotEqual(hows[0]["seedKey"], seed0["key"])
        # 시드 16개를 모두 제외하면 생활 주제로 안전하게 대체한다
        all_titles = [s["title"] for s in hiw.SEEDS]
        got2 = gx.pick_topics(10, exclude=all_titles, settings={})
        self.assertEqual([g for g in got2 if g.get("format") == "how_it_works"], [])
        self.assertEqual(len(got2), 10)
        # 시드는 순서대로 겹치지 않게 나온다
        self.assertEqual(hiw.next_seed([seed0["title"]])["key"], hiw.SEEDS[1]["key"])

    def test_offset_rotates_how_slot(self):
        got = gx.pick_topics(10, settings={}, offset=1)
        homes = [g for g in got if g["axis"] == "home"]
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 1)


# ---------------------------------------------------------------- ⑦ 서버·설정 연결 + 기존 회귀 무결성
class ServerRegressionTest(Base):
    def _server(self, tmp):
        spec = importlib.util.spec_from_file_location("srv_hiw2336", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        srv.util.SETTINGS_PATH = os.path.join(tmp, "설정.json")
        srv.util.BASE = tmp
        return srv

    def test_server_wiring_and_logs(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("from engine import how_it_works as how_mod", "axes_mod.how_line(s)",
                  "how_mod.FORMAT", "how_mod.summary_line()", "howItWorksEnabled",
                  "howItWorksShare", "ep.get(\"format\")"):
            self.assertIn(w, src, w)
        self.assertIn("axes_mod.pick_topics", src)
        self.assertIn("axes_mod.ratio_line", src)
        srv = self._server(self.td)
        st = srv.state_payload()
        ax = st.get("topicAxes") or {}
        self.assertEqual(ax.get("howItWorks"), {"enabled": True, "share": 50})
        self.assertIn("howLine", ax)
        self.assertIn("원리·공학", ax.get("line", ""))

    def test_settings_endpoint_toggles_how_it_works(self):
        tmp = self.td
        srv = self._server(tmp)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        port = httpd.server_address[1]
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            def post(body):
                req = urllib.request.Request("http://127.0.0.1:%d/api/settings" % port,
                                             data=json.dumps(body).encode("utf-8"), method="POST",
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))

            r1 = post({"howItWorksShare": 25, "validate": False})
            self.assertEqual(r1["state"]["topicAxes"]["howItWorks"], {"enabled": True, "share": 25})
            r2 = post({"howItWorksEnabled": False, "validate": False})
            self.assertEqual(r2["state"]["topicAxes"]["howItWorks"], {"enabled": False, "share": 25})
            r3 = post({"topicAxes": {"howItWorks": {"enabled": True, "share": 75}}, "validate": False})
            self.assertEqual(r3["state"]["topicAxes"]["howItWorks"], {"enabled": True, "share": 75})
            saved = srv.util.load_settings().get("topicAxes") or {}
            self.assertEqual(saved.get("howItWorks"), {"enabled": True, "share": 75})
            # 기존 3축 비율도 그대로 저장·유지된다
            r4 = post({"topicAxes": {"enabled": True, "ratios": {"health": 60, "money": 20, "home": 20}},
                       "validate": False})
            self.assertEqual(r4["state"]["topicAxes"]["ratios"], {"health": 60, "money": 20, "home": 20})
            self.assertEqual(r4["state"]["topicAxes"]["howItWorks"], {"enabled": True, "share": 75})
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_existing_health_money_essay_intact(self):
        # 건강 50 / 연금 30 / 생활 20 기존 비율·로테이션 그대로
        self.assertEqual(gx.DEFAULT_RATIOS, {"health": 50, "money": 30, "home": 20})
        self.assertEqual(gx.counts_for(10), {"health": 5, "money": 3, "home": 2})
        seq = gx.weighted_sequence(10)
        run, best = 1, 1
        for a, b in zip(seq, seq[1:]):
            run = run + 1 if a == b else 1
            best = max(best, run)
        self.assertLessEqual(best, 2)
        self.assertIn("집 관리·가전·생활 반전 상식 20%", gx.ratio_line({}))
        # 건강 밝은 톤 기준·스틱맨·9:16 프레임 그대로
        self.assertEqual(health_mod.HEALTH_BRIGHT_MIN, 58.0)
        self.assertEqual(health_mod.HEALTH_BRIGHT_GOOD, 105.0)
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")
        self.assertEqual(health_mod.CHANNEL_HANDLE, "@algobomyeon_tv")
        # v2.3.77 — 864 → 653 (유튜브 쇼츠 하단 UI 위 62% 안전선)
        self.assertEqual(shorts_mod.vertical_safe_zone()["subBottom"], 653)
        # 교양 만화(essay) 모드 그대로
        from engine import essay as essay_mod
        self.assertTrue(hasattr(essay_mod, "make_essay_frame"))
        self.assertTrue(hasattr(essay_mod, "ESSAY_GRADE"))
        self.assertTrue(hasattr(essay_mod, "visual_prompt"))
        # 업로드 안전 기본값 upload:false 유지
        from engine import pace as pace_mod
        self.assertFalse(pace_mod.normalize({})["upload"])
        self.assertTrue(util_mod.DEFAULT_SETTINGS.get("pace", {}).get("upload") is False)


if __name__ == "__main__":
    unittest.main()
