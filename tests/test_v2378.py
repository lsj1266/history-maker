# -*- coding: utf-8 -*-
"""v2.3.78 — 🧹 story 기본 포맷 = 현대 인생사연 · 역사 오염 하드 잠금 · 이미지 프롬프트 단일 출구 sanitizer (0원).

    python -m unittest tests.test_v2378 -v

성재님 지시(2026-12-30):
  · `"사람얼굴 귀신같이 나오게하면안된다"` · `"안튀게만들어. 한번에작업되게"` · `"역사안하니 포맷바꿔"`
  · story(v2.3.77 시니어 사연 15분 파일럿)에서 제목·대본·챕터가 1205년 조선 사료로 튀고,
    12컷 중 10컷이 얼굴 클로즈업·말풍선·분할 그림으로 나온 결함을 근본 차단한다.
  ① story 기본 프리셋·시스템 프롬프트·화풍·라벨·해시태그·썸네일을 현대 인생사연으로 교체
  ② story + 현대 주제에서 과거·시대극 금지어 감지 → 1회 재생성 → 또 남으면 중단(ModernLeakError · 0원)
  ③ 이미지 API 호출 직전 단일 출구 sanitizer — 금지 패턴 강제 제거 + 긍정 앵커(back view·distant silhouette·
     hands·empty room·warm atmospheric landscape) 부착
  ④ 첫 15초 게이트에서 사연 모드의 '대표 단면' 경고 제거
  ⑤ 썸네일 배지 = 채널명(인생사연 라디오) 또는 설정으로 빼기
"""
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw                        # noqa: E402

from engine import images as img_mod                   # noqa: E402
from engine import quality_guard as qg                 # noqa: E402
from engine import script as script_mod                # noqa: E402
from engine import story as story_mod                  # noqa: E402
from engine import thumbnail as thumb_mod              # noqa: E402
from engine import version as version_mod              # noqa: E402

MODERN_TITLE = ("정년퇴직 후 자식들한테 퇴직금을 나눠주고 나서, 아내가 쓰러진 날 "
                "아무도 오지 않았습니다 — 68세 아버지가 깨달은 노후의 현실")
BANNED_EN = ("close-up face", "closeup face", "portrait", "speech bubble", "comic panel",
             "split screen", "split-screen", "webtoon", "manhwa", "hanok", "joseon", "hanbok",
             "클로즈업", "말풍선", "웹툰", "분할", "한옥", "조선", "고려", "한복")
HISTORY_BAD = ("조선", "고려시대", "신라", "백제", "고구려", "한옥", "한복", "궁궐", "관직",
               "벼슬", "봉익대부", "아전", "군정", "대청마루", "백골징포", "실록", "사료", "역사")
ANCHORS = ("back view", "distant silhouette", "hands", "empty room", "warm atmospheric landscape")


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server(name="srv_v2378"):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _outline(title, head, n=75, image="back view, distant silhouette, empty dining table, warm window light"):
    return json.dumps({"title": title, "hook": head, "scenes": [
        {"heading": (head if i == 0 else "거실 식탁 %d" % i), "keyword_ko": "퇴직금",
         "keyword_en": "pension", "shot": "wide", "imagePromptEn": image}
        for i in range(n)]}, ensure_ascii=False)


class FakePlanGemini:
    """contaminated=True 면 과거 오염 설계도를, False 면 깨끗한 현대 사연 설계도를 돌려준다."""

    def __init__(self, contaminated_plan=None, clean_then=False):
        self.prompts = []
        self.calls = 0
        self.contaminated_plan = contaminated_plan
        self.clean_then = clean_then

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        self.calls += 1
        bad = self.contaminated_plan
        if bad is None:
            bad = _outline("세금 대신 살을 내어준 아버지의 기록", "고지서가 놓인 대청마루", 75)
        good = _outline("퇴직금을 나눠준 68세 아버지의 마지막 식탁",
                        "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.", 75)
        if self.clean_then and self.calls == 1:
            return good
        if self.clean_then and self.calls > 1:
            return bad
        if self.calls == 1:
            return bad
        return good


class FakeScriptGemini:
    """대본 위생 시험용 — 1회차는 오염, 2회차는 깨끗한 대본(always_bad=True 면 계속 오염)."""

    def __init__(self, always_bad=False):
        self.calls = 0
        self.prompts = []
        self.always_bad = always_bad

    def generate(self, prompt, **kw):
        self.calls += 1
        self.prompts.append(prompt)
        bad = (self.always_bad or self.calls == 1)
        t1 = ("대청마루 위로 고지서가 뒹굴고 있었습니다. 아전들의 몽둥이 소리가 들렸죠." if bad
              else "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다. 거실 식탁 위에는 빈 통장만 남았죠.")
        t2 = ("군정의 문란이 극에 달했습니다. 조선의 기록은 이렇게 남았습니다." if bad
              else "그런데 그날 밤 아내가 병원 복도에서 쓰러졌습니다. 아무도 오지 않았죠.")
        return "[장면: 식탁 | table]\n%s\n\n[장면: 병원 | hospital]\n%s" % (t1, t2)


# ================================================================ ① 버전 · 문서 계약
class VersionContractTest(unittest.TestCase):
    def test_version_is_2378_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 78))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("현대 인생사연", "하드 잠금", "sanitizer", "back view", "distant silhouette",
                     "첫 15초 게이트", "인생사연 라디오", "0원"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("## v2.3.78 자세히", readme)
        self.assertIn("v2.3.78 (2026-12-30)", readme)


# ================================================================ ② story 기본 = 현대 인생사연
class StoryDefaultFormatTest(unittest.TestCase):
    def test_default_preset_is_senior(self):
        self.assertEqual(story_mod.normalize_preset("", "story"), "senior")
        self.assertEqual(story_mod.normalize_preset("이상한값", "story"), "senior")
        self.assertEqual(story_mod.normalize_preset("issue", "story"), "issue")
        self.assertEqual(story_mod.normalize_preset("business", "story"), "business")
        keys = [p["key"] for p in story_mod.preset_list("story")]
        self.assertEqual(keys[0], "senior")
        self.assertIn("issue", keys)

    def test_labels_are_modern_life_story(self):
        self.assertIn("현대 인생사연", story_mod.MODE_LABEL["story"])
        self.assertNotIn("웹툰", story_mod.MODE_LABEL["story"])
        self.assertIn("인생사연", story_mod.MODE_SHORT["story"])
        self.assertEqual(story_mod.MODE_DIR["story"], "인생사연")

    def test_default_script_rules_have_zero_history_and_modern_background(self):
        r = story_mod.script_rules("story", minutes=15)
        self.assertEqual(r, story_mod.script_rules("story", "senior", minutes=15))
        self.assertEqual(story_mod.history_leak_hits(r), [])
        for w in ("말풍선", "웹툰", "분할", "만화"):
            self.assertNotIn(w, r, w)
        for w in ("2020년대", "아파트", "병원 복도", "거실 식탁", "통장", "전화기", "공원 벤치", "현대"):
            self.assertIn(w, r, w)
        self.assertIn("0초 인사 금지", r)
        self.assertIn("여러분이라면 어떻게 하셨을까요?", r)
        self.assertIn("인생사연 라디오", r)
        # 예전 story 기본(실화 이슈) 문구는 senior 기본에 없다
        self.assertNotIn("실제 사건·보도·공식 자료의 숫자를 그대로", r)

    def test_default_notices_hashtags_playlist_thumbnail_hint(self):
        self.assertEqual(story_mod.notices("story"), [story_mod.SENIOR_NOTICE])
        hs = story_mod.hashtags("story")
        self.assertIn("#인생사연", hs)
        self.assertNotIn("#역사", " ".join(hs))
        self.assertEqual(story_mod.playlist("story"), "인생사연 라디오")
        hint = story_mod.thumbnail_hint("story")
        for w in ("창가", "빈 식탁", "노을", "뒷모습"):
            self.assertIn(w, hint, w)

    def test_default_image_prompt_rules_forbid_face_and_require_back_view(self):
        ir = story_mod.image_prompt_rules("story")
        self.assertIn("얼굴 클로즈업 금지", ir)
        for w in ("뒷모습", "back view", "distant silhouette", "hands", "empty room",
                  "warm atmospheric landscape", "현대"):
            self.assertIn(w, ir, w)
        for w in ("말풍선", "웹툰", "분할", "만화"):
            self.assertNotIn(w, ir, w)
        self.assertEqual(story_mod.history_leak_hits(ir), [])

    def test_legacy_issue_preset_still_works(self):
        ir = story_mod.image_prompt_rules("story", "issue")
        self.assertIn("웹툰 화풍", ir)
        n = story_mod.notices("story", preset="issue")
        self.assertEqual(len(n), 2)
        self.assertIn(story_mod.FICTION_NOTICE, n[0])


# ================================================================ ③ 설계도 프롬프트 (역사 0 · 얼굴/말풍선 0)
class PlanPromptTest(unittest.TestCase):
    def test_modern_title_prompt_has_zero_history_words(self):
        p = script_mod._plan_prompt("자료: 퇴직금 2억, 아내 수술", MODERN_TITLE, 15, 75, "", "", "story", "senior")
        self.assertEqual(story_mod.history_leak_hits(p), [])
        for w in HISTORY_BAD:
            self.assertNotIn(w, p, w)
        for w in ("말풍선", "웹툰", "분할", "만화"):
            self.assertNotIn(w, p, w)
        self.assertIn("얼굴 클로즈업 금지", p)
        for w in ("뒷모습", "back view", "distant silhouette", "hands", "empty room",
                  "warm atmospheric landscape"):
            self.assertIn(w, p, w)
        for w in ("2020년대", "아파트", "병원 복도", "거실 식탁", "통장", "전화기", "공원 벤치",
                  "창가", "찻잔", "노을"):
            self.assertIn(w, p, w)
        self.assertIn(MODERN_TITLE, p)
        self.assertIn("[주제 — 반드시 이 주제로 만든다]", p)

    def test_default_story_prompt_equals_senior(self):
        p1 = script_mod._plan_prompt("자료", MODERN_TITLE, 15, 75, "", "", "story", "")
        p2 = script_mod._plan_prompt("자료", MODERN_TITLE, 15, 75, "", "", "story", "senior")
        self.assertEqual(p1, p2)

    def test_dirty_facts_are_cleaned_for_modern_story(self):
        dirty = ("[우리역사넷] 1205년 봉익대부 인동장씨 아전 군정 대청마루 백골징포 실록.\n\n"
                 "[위키] 정년퇴직 후 퇴직금을 자식에게 나눠준 68세 아버지의 노후.")
        p = script_mod._plan_prompt(dirty, MODERN_TITLE, 15, 75, "", "", "story", "senior")
        self.assertEqual(story_mod.history_leak_hits(p), [])
        self.assertIn("정년퇴직 후 퇴직금", p)
        self.assertNotIn("봉익대부", p)

    def test_history_mode_prompt_unchanged(self):
        p = script_mod._plan_prompt("1418년 태종이 수강궁을 세웠다", "창경궁", 5, 25,
                                    "korea_history", "", "history", "")
        self.assertIn("역사 다큐", p)
        self.assertIn("Joseon", p)
        self.assertIn("hanbok", p)
        self.assertIn("실록", p)
        self.assertIn("한옥", p)
        self.assertIn("연도를 앞세운다", p)

    def test_plan_from_lines_senior_is_modern(self):
        class G:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                return "\n".join("%s | 퇴직금 | pension %d" % ("거실 식탁 %d" % i, i) for i in range(1, 4))

        g = G()
        d = script_mod._plan_from_lines(g, "자료", MODERN_TITLE, 5, 3, log=lambda *_: None,
                                        mode="story", preset="senior")
        self.assertEqual(story_mod.history_leak_hits(g.prompts[0]), [])
        self.assertNotIn("역사 다큐", g.prompts[0])
        for s in d["scenes"]:
            self.assertIsNone(story_mod.MODERN_IMAGE_BAN_RE.search(s["imagePromptEn"]))
            self.assertIn("back view", s["imagePromptEn"])


# ================================================================ ④ 이미지 프롬프트 sanitizer (단일 출구)
class ImagePromptSanitizerTest(unittest.TestCase):
    def _assert_clean(self, p):
        low = p.lower()
        for w in BANNED_EN:
            self.assertNotIn(w.lower(), low, w)
        self.assertNotIn("얼굴", p)
        self.assertNotIn(" face", low)
        for a in ANCHORS:
            self.assertIn(a, p, a)

    def test_senior_prompt_dirty_scene_is_cleaned_and_anchored(self):
        scene = {"imagePromptEn": ("Korean manhwa webtoon panel, close-up face of an old woman, "
                                   "portrait looking at camera, speech bubble, comic panel, split screen, "
                                   "hanok house, joseon palace, warm window light, empty dining table")}
        p = story_mod.senior_prompt(scene, 0)
        self._assert_clean(p)
        self.assertIn("empty dining table", p)
        self.assertIn("warm window light", p)

    def test_sanitize_is_idempotent_and_bounded(self):
        dirty = "webtoon, close-up face, speech bubble, split screen, hanok, joseon, " + ("x" * 900)
        p1 = story_mod.sanitize_senior_prompt(dirty)
        p2 = story_mod.sanitize_senior_prompt(p1)
        self.assertEqual(p1, p2)
        self.assertLessEqual(len(p1), 900)
        self._assert_clean(p1)
        self._assert_clean(story_mod.sanitize_senior_prompt(""))

    def test_free_and_paid_prompts_go_through_sanitizer(self):
        sc = {"imagePromptEn": "a Korean webtoon panel of a close-up face in a hanok, speech bubble",
              "keyword_ko": "퇴직금", "heading": "거실 식탁"}
        for p in (story_mod.webtoon_prompt(sc, 0, "senior"),
                  img_mod.free_ai_prompt(sc, 0, mode="story"),
                  img_mod.free_ai_prompt(sc, 0, mode="story", variant=2),
                  img_mod.scene_prompt(sc, 0, mode="story"),
                  img_mod.scene_prompt(sc, 0, mode="story", engine="hf")):
            self._assert_clean(p)
        self.assertEqual(story_mod.webtoon_prompt(sc, 0, "senior"), story_mod.senior_prompt(sc, 0))
        # issue 프리셋(명시)은 기존 웹툰 화풍 그대로
        self.assertIn("manhwa webtoon panel", story_mod.webtoon_prompt(sc, 0, "issue"))

    def test_prompt_sanitizer_for_only_modern_story(self):
        self.assertIs(img_mod.prompt_sanitizer_for("story", "senior"), story_mod.sanitize_senior_prompt)
        self.assertIs(img_mod.prompt_sanitizer_for("story", ""), story_mod.sanitize_senior_prompt)
        self.assertIsNone(img_mod.prompt_sanitizer_for("story", "issue"))
        self.assertIsNone(img_mod.prompt_sanitizer_for("history", ""))

    def test_generate_free_ai_image_sanitizes_before_request(self):
        td = tempfile.mkdtemp(prefix="hm2378_img_")
        self.addCleanup(shutil.rmtree, td, True)
        png = os.path.join(td, "tiny.png")
        im = Image.new("RGB", (1280, 720), (120, 100, 80))
        dr = ImageDraw.Draw(im)
        for i in range(0, 1280, 40):
            dr.rectangle([i, 0, i + 20, 720], fill=((i * 3) % 255, (i * 5) % 255, (i * 7) % 255))
        im.save(png, "PNG")
        raw = open(png, "rb").read()
        seen = {}
        old_url, old_fetch = img_mod.free_ai_url, img_mod._fetch_ai

        def fake_url(prompt, seed=None, width=img_mod.FREE_AI_W, height=img_mod.FREE_AI_H,
                     model=img_mod.FREE_AI_MODEL):
            seen["prompt"] = prompt
            return "https://example.invalid/" + urllib.parse.quote(prompt, safe="")

        img_mod.free_ai_url = fake_url
        img_mod._fetch_ai = lambda url, *a, **k: raw
        try:
            out = img_mod.generate_free_ai_image(
                "Korean webtoon panel, close-up face, speech bubble, hanok, joseon",
                os.path.join(td, "out.jpg"), seed=1, gap=0.0,
                sanitizer=story_mod.sanitize_senior_prompt)
        finally:
            img_mod.free_ai_url, img_mod._fetch_ai = old_url, old_fetch
        self.assertTrue(out and os.path.isfile(out))
        self._assert_clean(seen.get("prompt") or "")

    def test_generate_hf_image_sanitizes_before_request(self):
        seen = {}
        old_submit = img_mod.hf_submit

        def fake_submit(prompt, token, seed=0, width=img_mod.HF_W, height=img_mod.HF_H,
                        steps=img_mod.HF_STEPS):
            seen["prompt"] = prompt
            raise img_mod.HFError("stop", fatal=True)

        img_mod.hf_submit = fake_submit
        try:
            with self.assertRaises(img_mod.HFError):
                img_mod.generate_hf_image("manhwa panel, close-up face, split screen, hanok",
                                          "/tmp/none.jpg", "tok",
                                          sanitizer=story_mod.sanitize_senior_prompt)
        finally:
            img_mod.hf_submit = old_submit
        self._assert_clean(seen.get("prompt") or "")


# ================================================================ ⑤ 역사 오염 하드 잠금 (1회 재생성 → 중단)
class HistoryLockTest(unittest.TestCase):
    def test_leak_detection_and_false_positives(self):
        bad = "1205년 봉익대부 인동장씨, 아전들의 몽둥이, 군정의 문란, 대청마루, 백골징포, 실록, 조선"
        hits = story_mod.history_leak_hits(bad)
        for w in ("봉익대부", "아전", "군정", "대청마루", "백골징포", "실록", "조선", "1205년"):
            self.assertIn(w, hits, w)
        ok = ("퇴직금 이억을 나눠주고 아내가 쓰러진 날. 고려해 보니 68세 아버지는 조선소에서 일했고, "
              "신라면 한 그릇을 끓였습니다. 이제 가야 합니다. 1955년에 태어난 아버지.")
        self.assertEqual(story_mod.history_leak_hits(ok), [])

    def test_clean_modern_facts_drops_history(self):
        t = story_mod.clean_modern_facts(
            "[우리역사넷] 1205년 봉익대부 아전 대청마루.\n\n[위키] 정년퇴직과 퇴직금 제도.")
        self.assertEqual(story_mod.history_leak_hits(t), [])
        self.assertIn("정년퇴직", t)

    def test_reports(self):
        plan = {"title": "세금 대신 살을 내어준 아버지의 기록", "hook": "고지서가 놓인 대청마루",
                "scenes": [{"heading": "아전들의 몽둥이", "keyword_ko": "조선", "keyword_en": "",
                            "imagePromptEn": "joseon palace"}]}
        rep = script_mod.plan_lock_report(plan)
        self.assertFalse(rep["ok"])
        self.assertGreaterEqual(rep["count"], 3)
        good = {"title": "퇴직금을 나눠준 68세 아버지", "hook": "퇴직금 이억이 사라졌습니다.",
                "scenes": [{"heading": "빈 식탁", "keyword_ko": "퇴직금", "keyword_en": "pension",
                            "imagePromptEn": "back view, empty dining table"}]}
        self.assertTrue(script_mod.plan_lock_report(good)["ok"])
        self.assertTrue(script_mod.script_lock_report(good, [{"heading": "빈 식탁",
                                                              "text": "퇴직금 이억이 사라졌습니다."}])["ok"])
        self.assertFalse(script_mod.script_lock_report(good, [{"heading": "빈 식탁",
                                                               "text": "아전들의 몽둥이가 무서웠습니다."}])["ok"])

    def test_plan_scenes_regenerates_once_then_passes(self):
        g = FakePlanGemini()
        logs = []
        plan = script_mod.plan_scenes(g, "자료", MODERN_TITLE, 15, 75, log=logs.append,
                                      mode="story", preset="senior")
        self.assertEqual(g.calls, 2)
        self.assertTrue(plan["historyGuard"]["regenerated"])
        self.assertEqual(story_mod.history_leak_hits(plan["title"] + plan["hook"]), [])
        self.assertEqual(script_mod.plan_lock_report(plan)["hits"], [])
        self.assertIn("하드 잠금", g.prompts[1])
        self.assertTrue(any("하드 잠금" in x for x in logs))

    def test_plan_scenes_fail_closed_after_one_retry(self):
        g = FakePlanGemini()

        def gen(prompt, **kw):
            g.prompts.append(prompt)
            g.calls += 1
            return _outline("세금 대신 살을 내어준 아버지의 기록", "고지서가 놓인 대청마루", 75)
        g.generate = gen
        logs = []
        with self.assertRaises(script_mod.ModernLeakError) as cm:
            script_mod.plan_scenes(g, "자료", MODERN_TITLE, 15, 75, log=logs.append,
                                   mode="story", preset="senior")
        self.assertEqual(g.calls, 2)                     # 정확히 1회만 재생성
        msg = str(cm.exception)
        self.assertIn("하드 잠금", msg)
        self.assertIn("중단", msg)
        self.assertIn("0원", msg)
        self.assertTrue(any("하드 잠금" in x and "중단" in x for x in logs))

    def test_plan_scenes_history_mode_is_not_locked(self):
        class G:
            def __init__(self):
                self.calls = 0

            def generate(self, prompt, **kw):
                self.calls += 1
                return _outline("세금 대신 살을 내어준 아버지의 기록", "고지서가 놓인 대청마루", 25,
                                image="the year 1205 in Joseon Korea, hanok courtyard")

        g = G()
        plan = script_mod.plan_scenes(g, "자료", "1205년 세금", 5, 25, log=lambda *_: None,
                                      mode="history", preset="")
        self.assertEqual(g.calls, 1)
        self.assertFalse(plan["historyGuard"]["regenerated"])
        self.assertEqual(plan["title"], "세금 대신 살을 내어준 아버지의 기록")

    def _plan(self):
        return {"title": "퇴직금을 나눠준 68세 아버지", "hook": "퇴직금 이억이 사라졌습니다.",
                "category": "", "mode": "story", "preset": "senior", "topic": MODERN_TITLE,
                "scenes": [
                    {"no": 1, "heading": "빈 식탁", "keyword_ko": "식탁", "keyword_en": "table",
                     "imagePromptEn": "empty dining table, warm window light", "shot": "wide"},
                    {"no": 2, "heading": "병원 복도", "keyword_ko": "병원", "keyword_en": "hospital",
                     "imagePromptEn": "distant silhouette in hospital corridor", "shot": "wide"}]}

    def test_write_scenes_regenerates_once_then_passes(self):
        g = FakeScriptGemini()
        logs = []
        out = script_mod.write_scenes(g, self._plan(), "자료", 1, 60, log=logs.append,
                                      mode="story", preset="senior")
        self.assertEqual(g.calls, 2)
        self.assertNotIn("대청마루", out[0]["text"])
        self.assertNotIn("아전", out[1]["text"])
        self.assertTrue(any("하드 잠금" in x for x in logs))
        self.assertIn("하드 잠금", g.prompts[1])

    def test_write_scenes_fail_closed_after_one_retry(self):
        g = FakeScriptGemini(always_bad=True)
        logs = []
        with self.assertRaises(script_mod.ModernLeakError) as cm:
            script_mod.write_scenes(g, self._plan(), "자료", 1, 60, log=logs.append,
                                    mode="story", preset="senior")
        self.assertEqual(g.calls, 2)
        self.assertIn("하드 잠금", str(cm.exception))
        self.assertIn("0원", str(cm.exception))
        self.assertTrue(any("중단" in x for x in logs))

    def test_story_lock_inactive_for_issue_and_history(self):
        self.assertFalse(script_mod.story_lock_active("story", "issue", MODERN_TITLE))
        self.assertFalse(script_mod.story_lock_active("history", "", MODERN_TITLE))
        self.assertTrue(script_mod.story_lock_active("story", "senior", MODERN_TITLE))
        self.assertFalse(script_mod.story_lock_active("story", "senior", "조선시대 세금 기록"))


# ================================================================ ⑥ 서버 배선 · 메타 정화 · 첫 15초 게이트 · 썸네일 배지
class ServerWiringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()
        cls.src = _read("서버.py")

    def test_source_wiring(self):
        for key in ("_senior_modern_lock", "_clean_senior_meta", "clean_modern_facts",
                    "ModernLeakError", "historyGuardPlan", "historyGuardScript",
                    "first15_report(scene_plan, scenes, scene_images,",
                    "mode=mode, preset=preset", "thumbnailBadge", "_use_histnet"):
            self.assertIn(key, self.src, key)
        # story 모드는 우리역사넷을 붙이지 않는다
        self.assertIn("story_mod.is_story(mode) or story_mod.is_health(mode)", self.src)

    def test_server_lock_helper(self):
        bad_plan = {"title": "세금 대신 살을 내어준 아버지의 기록", "hook": "고지서가 놓인 대청마루",
                    "scenes": [{"heading": "아전", "text": "", "keyword_ko": "", "imagePromptEn": ""}]}
        rep = self.srv._senior_modern_lock("story", "senior", MODERN_TITLE, plan=bad_plan)
        self.assertTrue(rep["active"])
        self.assertFalse(rep["ok"])
        good = {"title": "퇴직금 2억 사연", "hook": "퇴직금 이억이 사라졌습니다.", "scenes": []}
        self.assertTrue(self.srv._senior_modern_lock("story", "senior", MODERN_TITLE, plan=good)["ok"])
        self.assertFalse(self.srv._senior_modern_lock("history", "", "1205년 세금", plan=bad_plan)["active"])

    def test_clean_senior_meta_filters_history(self):
        plan = {"mode": "story", "title": "퇴직금 2억 사연", "hook": "퇴직금 이억이 사라졌습니다."}
        scenes = [{"text": "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다. 여러분이라면 어떻게 하셨을까요?"}]
        out = {"titles": ["세금 대신 살을 내어준 아버지의 기록", "퇴직금 2억 사연", "조선 아전의 기록"],
               "thumbnail_lines": ["아전의 몽둥이", "퇴직금 2억"], "thumbnail_alt_lines": ["대청마루"],
               "hashtags": ["#역사다큐"], "description": "조선 대청마루 이야기입니다.",
               "playlist": "역사 미스터리", "pinned_comment": "대청마루를 아시나요?",
               "viewerQuestion": story_mod.SENIOR_QUESTION_LINE}
        res = self.srv._clean_senior_meta(out, plan, scenes, "senior")
        self.assertEqual(res["titles"][0], "퇴직금 2억 사연")
        self.assertFalse([t for t in res["titles"] if story_mod.history_leak_hits(t)])
        self.assertEqual(res["thumbnail_lines"], ["퇴직금 2억"])
        self.assertNotIn("대청마루", " ".join(res["thumbnail_alt_lines"]))
        self.assertIn("#인생사연", res["hashtags"])
        self.assertNotIn("#역사다큐", res["hashtags"])
        self.assertEqual(res["playlist"], "인생사연 라디오")
        self.assertEqual(story_mod.history_leak_hits(res["description"]), [])
        self.assertEqual(story_mod.history_leak_hits(res["pinned_comment"]), [])

    def test_make_meta_senior_filters_and_prompt_is_modern(self):
        prompts = []

        class MetaGemini:
            def __init__(self, keys=None, log=print):
                pass

            def generate(self, prompt, **kw):
                prompts.append(prompt)
                return json.dumps({
                    "titles": ["세금 대신 살을 내어준 아버지의 기록", "퇴직금 2억 사연",
                               "조선 아전의 기록", "아내가 쓰러진 날"],
                    "thumbnail_lines": ["아전의 몽둥이", "퇴직금 2억"],
                    "thumbnail_alt_lines": ["대청마루", "아내가 쓰러진 날"],
                    "description": "대청마루 이야기입니다.",
                    "hashtags": ["#역사다큐"],
                    "tags": ["퇴직금"],
                    "playlist": "역사 미스터리",
                    "pinned_comment": "대청마루를 아시나요?",
                }, ensure_ascii=False)

        old = script_mod.Gemini
        script_mod.Gemini = MetaGemini
        try:
            meta = self.srv._make_meta(
                {"geminiKeys": ["k"]},
                {"title": "퇴직금 2억 사연", "hook": "퇴직금 이억이 사라졌습니다.", "scenes": []},
                [{"text": "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다. 여러분이라면 어떻게 하셨을까요?"}],
                {}, 15, mode="story", preset="senior",
                channel={"id": "senior_radio", "name": "인생사연 라디오"})
        finally:
            script_mod.Gemini = old
        self.assertEqual(meta["titles"][0], "퇴직금 2억 사연")
        self.assertFalse([t for t in meta["titles"] if story_mod.history_leak_hits(t)])
        self.assertEqual(meta["hashtags"], ["#인생사연", "#시니어", "#가족이야기", "#노후", "#라디오"])
        self.assertEqual(meta["playlist"], "인생사연 라디오")
        self.assertIn("#인생사연", prompts[0])
        self.assertNotIn("#역사", prompts[0])
        self.assertIn("현대 인생사연", prompts[0])

    def test_first15_gate_story_has_no_cutaway_warning(self):
        plan = [{"duration": 10.0}, {"duration": 10.0}]
        good = [{"text": '"아버지, 그 돈은 이제 우리 거예요." 퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.'}]
        rep = qg.first15_report(plan, good, [], mode="story", preset="senior")
        self.assertTrue(rep["ok"], rep)
        self.assertFalse(any("대표 단면" in x for x in rep["issues"]))
        bad = qg.first15_report(plan, [{"text": "가나다라 평범한 아침이었습니다."}], [],
                                mode="story", preset="senior")
        self.assertFalse(bad["ok"])
        self.assertFalse(any("대표 단면" in x for x in bad["issues"]))
        self.assertTrue(any("사연 훅" in x for x in bad["issues"]))
        # history 모드는 기존 그대로 — 단면 경고 유지
        hist = qg.first15_report(plan, [{"text": "질문일까요? 그런데"}], [], mode="history")
        self.assertTrue(any("대표 단면" in x for x in hist["issues"]))

    def test_thumbnail_badge_defaults_and_blank_fallback(self):
        self.assertEqual(thumb_mod.fallback_lines("", "", default="인생사연"), ["인생사연"])
        self.assertNotEqual(thumb_mod.fallback_lines("", ""), ["역사 다큐"])
        self.assertIn("SENIOR_CHANNEL_NAME", self.src)
        self.assertIn("_thumb_badge", self.src)


if __name__ == "__main__":
    unittest.main()
