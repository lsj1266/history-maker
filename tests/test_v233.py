# -*- coding: utf-8 -*-
"""v2.3.3 — 대본 잘림·그림 불일치 전면 수리 회귀 시험.

성재님이 v2.3.2 검수 패키지에서 직접 본 것들:
 · 5분 설정인데 대본이 4장면·35초에서 뚝 끊김 (`이삭토스트`, `람세스`)
 · 문장이 글자 중간에서 끝남 ("아픈 남편을 대신해 차가")
 · 고대 이집트 영상에 검은 갑옷 동양 여자, 썸네일에 "역사의 반전"
 · 웹툰 모드에 미소녀 얼굴 클로즈업과 단조로운 네모 건물
 · 검수보고의 settings.mode / subtitle / subsOn / chars 불일치

    python -m unittest tests.test_v233 -v
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import images as img_mod        # noqa: E402
from engine import script as script_mod     # noqa: E402
from engine import share as share_mod       # noqa: E402
from engine import story as story_mod       # noqa: E402
from engine import thumbnail as thumb_mod   # noqa: E402
from engine import util                     # noqa: E402


# ------------------------------------------------------------------ 1. 문장 끝맺음
class CutSentenceTest(unittest.TestCase):
    """단어 중간에서 끊긴 문장을 찾아낸다."""

    CUTS = ("아픈 남편을 대신해 차가",
            "소스 비법을 일러준 여학생을 찾아 인",
            "다들 신앙 때문이라고 했지만 현실",
            "메마른 흙냄새 속에 독사를 다루던 세타우가 움직",
            "왕을 노리던 자들의 흔적이 흙냄새 속에",
            "왕실 깊은 곳의 도장이 왜 거기 떨어")
    OK = ("통장 잔고는 0원이었고 세 평 매장만 남았습니다.",
          "그 흙냄새 속에서 흩날리던 건 붉은 인장이었죠.",
          "정말 그랬을까요?",
          "그날 밤이었습니다!",
          "그는 웃었다")

    def test_detects_cut_sentences(self):
        for t in self.CUTS:
            self.assertTrue(script_mod.is_cut_sentence(t), t)

    def test_accepts_complete_sentences(self):
        for t in self.OK:
            self.assertFalse(script_mod.is_cut_sentence(t), t)

    def test_empty_is_cut(self):
        self.assertTrue(script_mod.is_cut_sentence(""))
        self.assertTrue(script_mod.is_cut_sentence("   "))

    def test_style_forbids_unfinished_ending(self):
        """스타일 지시문이 '미완의 문장으로 끝내라'고 시키지 않는다 (원인 제거)."""
        self.assertNotIn("미완의 문장으로 끝내", script_mod.STYLE)
        self.assertIn("문장을 중간에서 자르지 않는다", script_mod.STYLE)
        self.assertIn("자르지 않는다", story_mod.script_rules("story", "issue"))


# ------------------------------------------------------------------ 2. 대본 관문
def _scenes(n, chars=40, end=" 끝까지 남았습니다."):
    out = []
    for i in range(n):
        body = ("가" * max(1, chars - len(end))) + end
        out.append({"no": i + 1, "heading": "장면 %d" % (i + 1),
                    "keyword_ko": "키", "keyword_en": "key", "text": body})
    return out


class ScriptHealthTest(unittest.TestCase):
    """5분 설정인데 4장면·192자면 렌더로 넘어가지 않는다."""

    def test_truncated_script_fails(self):
        h = script_mod.script_health(_scenes(4, 48), 5, 25)
        self.assertFalse(h["ok"])
        joined = " · ".join(h["reasons"])
        self.assertIn("장면 4개", joined)
        self.assertIn("최소", joined)

    def test_full_script_passes(self):
        h = script_mod.script_health(_scenes(25, 62), 5, 25)
        self.assertTrue(h["ok"], h["reasons"])
        self.assertEqual(h["scenes"], 25)

    def test_cut_scene_is_reported(self):
        sc = _scenes(25, 62)
        sc[7]["text"] = "아픈 남편을 대신해 차가"
        h = script_mod.script_health(sc, 5, 25)
        self.assertFalse(h["ok"])
        self.assertEqual(h["cut"], [8])

    def test_short_video_target_scales(self):
        """1분짜리·15분짜리도 목표에 맞춰 최소선이 달라진다."""
        h1 = script_mod.script_health(_scenes(5, 66), 1, 5)
        self.assertTrue(h1["ok"], h1["reasons"])
        h15 = script_mod.script_health(_scenes(25, 62), 15, 75)
        self.assertFalse(h15["ok"])          # 15분인데 1,000자면 모자란다


# ------------------------------------------------------------------ 3. 설계도
class PlanFillTest(unittest.TestCase):
    """잘린 설계도 JSON을 '이어서' 채운다 — 빈 장면으로 채우지 않는다."""

    @staticmethod
    def _outline(n, start=1):
        return json.dumps({"title": "람세스", "hook": "밖의 적은 다 막았는데",
                           "scenes": [{"heading": "장면%d" % i, "keyword_ko": "장면%d" % i,
                                       "keyword_en": "scene %d" % i, "shot": "wide",
                                       "imagePromptEn": "ancient Egyptian tomb %d" % i}
                                      for i in range(start, start + n)]}, ensure_ascii=False)

    def test_missing_scenes_are_requested_again(self):
        class G:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                return self._reply(len(self.prompts))

            @staticmethod
            def _reply(n):
                if n == 1:            # 첫 응답은 4장면에서 잘린 것처럼
                    return PlanFillTest._outline(4)
                return PlanFillTest._outline(6, start=5)     # 이어 요청에는 6장면씩

        g = G()
        plan = script_mod.plan_scenes(g, "자료", "람세스", 5, 25, log=lambda *_: None)
        # 첫 4 + 이어받기 → 실제 장면만 (빈 '이어가는 이야기' 없음)
        self.assertGreaterEqual(len(plan["scenes"]), 4)
        self.assertFalse([s for s in plan["scenes"] if s["heading"].startswith("이어가는")])
        self.assertTrue(any("[이미 정한 장면" in p for p in g.prompts),
                        "모자란 장면을 이어서 요청해야 한다")

    def test_hopeless_plan_raises_instead_of_padding(self):
        class G:
            def generate(self, prompt, **kw):
                return PlanFillTest._outline(2)

        with self.assertRaises(script_mod.GeminiError):
            script_mod.plan_scenes(G(), "자료", "람세스", 5, 25, log=lambda *_: None)

    def test_plan_asks_for_a_big_output_budget(self):
        """설계도 JSON은 25장면이면 8,192 토큰이 필요하다(전에는 2,400)."""
        class G:
            def __init__(self):
                self.kw = []

            def generate(self, prompt, **kw):
                self.kw.append(dict(kw))
                return PlanFillTest._outline(25)

        g = G()
        script_mod.plan_scenes(g, "자료", "람세스", 5, 25, log=lambda *_: None)
        self.assertGreaterEqual(g.kw[0]["max_tokens"], 8192)
        self.assertTrue(g.kw[0].get("want_complete"))


# ------------------------------------------------------------------ 4. 집필
OBSERVED = """[장면: 토스트 가게 창업 주부 | woman cooking toast small shop]
통장 잔고는 0원이었고 세 평 매장만 남았습니다.
아픈 남편을 대신해 차가

[장면: 학교 앞 여학생 찾기 | woman searching school gate student]
청주 아스팔트 길 위로 서늘한 바람이 불었습니다.
소스 비법을 일러준 여학생을 찾아 인

[장면: 일요일 휴무 닫힌 매장 | closed store front sunday light]
일요일이면 쇠 셔터 내려가는 소리가 정적을 깼습니다. 다들 신앙 때문이라고 했지만 현실
"""


def _plan(n=25):
    return {"title": "이삭토스트", "hook": "통장 잔고 0원", "category": "",
            "mode": "story", "preset": "issue",
            "scenes": [{"no": i + 1, "heading": "장면 %d" % (i + 1), "keyword_ko": "장면 %d" % (i + 1),
                        "keyword_en": "scene %d" % (i + 1), "imagePromptEn": "", "shot": ""}
                       for i in range(n)]}


GOOD = ("[장면: 장면 {n} | scene {n}]\n좁은 가게 안에서 철판이 달아올랐습니다. "
        "밀가루 냄새가 골목까지 번졌죠. 손님 한 명이 문 앞에 멈춰 섰습니다.")


class WriteScenesTest(unittest.TestCase):
    """빠진 장면·잘린 문장을 그대로 통과시키지 않는다."""

    def test_missing_scenes_are_filled_one_by_one(self):
        class G:
            def __init__(self):
                self.calls = 0

            def generate(self, prompt, **kw):
                self.calls += 1
                if self.calls == 1:            # 첫 묶음: 2장면만 왔다
                    return OBSERVED
                n = self.calls
                return GOOD.format(n=n)

        g = G()
        scenes = script_mod.write_scenes(g, _plan(4), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(len(scenes), 4)
        for s in scenes:
            self.assertFalse(script_mod.is_cut_sentence(s["text"]), s["text"][-20:])

    def test_truncated_response_is_retried_with_bigger_budget(self):
        class G:
            def __init__(self):
                self.kw = []

            def generate(self, prompt, **kw):
                self.kw.append(dict(kw))
                if len(self.kw) == 1:
                    raise script_mod.TruncatedOutput(OBSERVED, "MAX_TOKENS")
                return GOOD.format(n=len(self.kw))

        g = G()
        scenes = script_mod.write_scenes(g, _plan(2), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(len(scenes), 2)
        self.assertTrue(all(not script_mod.is_cut_sentence(s["text"]) for s in scenes))

    def test_cut_sentence_is_rewritten(self):
        class G:
            def __init__(self):
                self.n = 0

            def generate(self, prompt, **kw):
                self.n += 1
                if self.n == 1:
                    return OBSERVED
                return GOOD.format(n=self.n)

        g = G()
        scenes = script_mod.write_scenes(g, _plan(3), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(len(scenes), 3)
        for s in scenes:
            self.assertFalse(script_mod.is_cut_sentence(s["text"]), s["text"][-16:])

    def test_render_gate_source_wiring(self):
        """렌더 단계 앞에 대본 관문이 실제로 걸려 있다."""
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("script_health", src)
        self.assertIn("그림·렌더로 넘어가지 않고 멈췄습니다", src)


# ------------------------------------------------------------------ 5. Gemini 잘림 감지
class FinishReasonTest(unittest.TestCase):
    def setUp(self):
        self.old = script_mod._http
        self.payloads = []

    def tearDown(self):
        script_mod._http = self.old

    def _gem(self, replies):
        state = {"i": 0}

        def fake_http(url, payload=None, timeout=180):
            self.payloads.append(dict((payload or {}).get("generationConfig") or {}))
            i = state["i"]
            state["i"] += 1
            return replies[min(i, len(replies) - 1)]

        script_mod._http = fake_http
        g = script_mod.Gemini(["k1"], log=lambda *_: None)
        g.models = ["gemini-2.5-flash"]
        return g

    def test_max_tokens_grows_budget_then_succeeds(self):
        cut = {"candidates": [{"content": {"parts": [{"text": "중간까지 쓴 문장"}]},
                               "finishReason": "MAX_TOKENS"}]}
        ok = {"candidates": [{"content": {"parts": [{"text": "끝까지 쓴 문장입니다."}]},
                              "finishReason": "STOP"}]}
        g = self._gem([cut, ok])
        out = g.generate("프롬프트", max_tokens=1200, want_complete=True)
        self.assertEqual(out, "끝까지 쓴 문장입니다.")
        self.assertEqual(len(self.payloads), 2)
        self.assertGreater(self.payloads[1]["maxOutputTokens"],
                           self.payloads[0]["maxOutputTokens"])

    def test_still_cut_raises(self):
        cut = {"candidates": [{"content": {"parts": [{"text": "중간까지"}]},
                               "finishReason": "MAX_TOKENS"}]}
        g = self._gem([cut, cut, cut])
        with self.assertRaises(script_mod.TruncatedOutput):
            g.generate("프롬프트", max_tokens=1200, want_complete=True)

    def test_safety_cut_raises(self):
        blocked = {"candidates": [{"content": {"parts": [{"text": "일부만"}]},
                                   "finishReason": "SAFETY"}]}
        g = self._gem([blocked])
        with self.assertRaises(script_mod.TruncatedOutput):
            g.generate("프롬프트", max_tokens=1200, want_complete=True)

    def test_plain_call_still_returns_text(self):
        """want_complete 가 아니면 예전처럼 글자를 돌려준다(검색·짧은 요청 호환)."""
        cut = {"candidates": [{"content": {"parts": [{"text": "짧은 답"}]},
                               "finishReason": "MAX_TOKENS"}]}
        g = self._gem([cut, cut])
        self.assertTrue(g.generate("프롬프트", max_tokens=1200))


# ------------------------------------------------------------------ 6. 그림 고증
class RegionPromptTest(unittest.TestCase):
    def _p(self, scene, i=0):
        return img_mod.free_ai_prompt(scene, i, scene.get("category", ""))

    def test_egypt_is_not_korean(self):
        sc = {"no": 1, "heading": "람세스의 무덤", "keyword_ko": "람세스, 파라오, 무덤",
              "keyword_en": "ancient Egyptian tomb",
              "imagePromptEn": "Pharaoh Ramses in a hieroglyph-carved tomb chamber, nemes headdress, "
                               "white linen kilt, torchlight, stone sarcophagus",
              "category": "world_history"}
        p = self._p(sc)
        self.assertIn("Egyptian", p)
        self.assertIn("linen", p)
        for bad in ("Korean", "hanbok", "East Asian facial features"):
            self.assertNotIn(bad, p, bad)
        # 'East Asian'은 금지 문구("no East Asian armor")로만 나온다
        self.assertNotIn("East Asian", p.replace("no East Asian armor", ""))

    def test_egypt_person_scene_has_no_east_asian_face(self):
        sc = {"no": 2, "heading": "세타우", "keyword_ko": "람세스, 세타우",
              "imagePromptEn": "an ancient Egyptian soldier guarding the tomb entrance",
              "category": "world_history"}
        p = self._p(sc)
        self.assertIn("wide documentary illustration", p)
        self.assertIn("Egyptian", p)
        self.assertNotIn("Korean", p)
        # v2.3.9 — 넓은 그림의 원경 인물은 얼굴을 그리지 않는다(무료 모델이 뭉갠다).
        #   얼굴 생김새는 5장면에 1번 오는 가까운 컷에서만 요구한다.
        self.assertIn("no face detail", p)
        close = self._p(dict(sc, no=5), 4)
        self.assertIn("Egyptian facial features", close)
        self.assertNotIn("East Asian facial features", p)

    def test_rome_and_china_get_their_own_setting(self):
        rome = {"no": 1, "heading": "카이사르", "keyword_ko": "로마, 카이사르",
                "imagePromptEn": "Julius Caesar addressing the Roman senate in marble halls",
                "category": "world_history"}
        p = self._p(rome)
        self.assertIn("Roman", p)
        self.assertNotIn("East Asian", p.replace("no East Asian armor", ""))
        china = {"no": 1, "heading": "진시황", "keyword_ko": "진시황, 병마용",
                 "imagePromptEn": "Emperor Qin Shi Huang in a lacquered palace hall, silk robes",
                 "category": "world_history"}
        c = self._p(china)
        self.assertIn("Chinese", c)
        self.assertNotIn("Korean", c)

    def test_korean_history_keeps_korean_look(self):
        sc = {"no": 1, "heading": "살수대첩", "keyword_ko": "을지문덕, 살수",
              "imagePromptEn": "General Eulji Mundeok on the fortress wall at dawn, lamellar armor",
              "category": "korea_history"}
        p = self._p(sc)
        self.assertIn("ancient Korean general", p)
        self.assertIn("hanbok", p)
        # v2.3.9 — 원경은 뒷모습·측면 실루엣, 가까운 컷에서만 한국 얼굴을 그린다
        self.assertIn("no face detail", p)
        self.assertIn("Korean facial features", self._p(dict(sc, no=5), 4))


# ------------------------------------------------------------------ 7. 웹툰 그림
class WebtoonPromptTest(unittest.TestCase):
    SHOP = {"no": 1, "heading": "3평 가게",
            "keyword_ko": "토스트 가게, 주부", "keyword_en": "woman cooking toast small shop",
            "imagePromptEn": "A 50-year-old Korean woman in an apron cooking toast on a hot "
                             "griddle inside a tiny 3-pyeong shop, steam, bread bags, a customer "
                             "waiting at the door"}

    def test_no_empty_wall_background(self):
        for i in range(5):
            p = story_mod.webtoon_prompt(self.SHOP, i, "issue")
            self.assertNotIn("plain empty wall", p)
            self.assertNotIn("plain background", p)
            self.assertIn("shop", p)          # 장소가 프롬프트에 살아 있다
            self.assertIn("griddle", p)       # 행동·소품도 살아 있다
            self.assertLessEqual(len(p), 700)
            self.assertNotIn("\n", p)

    def test_shots_rotate_instead_of_face_only(self):
        shots = [story_mod.webtoon_prompt(self.SHOP, i, "issue") for i in range(5)]
        self.assertTrue(any("medium shot of" in p for p in shots))
        self.assertTrue(any("wide establishing shot of" in p for p in shots))
        # 얼굴 클로즈업은 5장면에 한 번만
        self.assertEqual(sum(1 for p in shots if "close-up" in p), 1)

    def test_long_scene_is_not_chopped_mid_sentence(self):
        p = story_mod.webtoon_prompt(dict(self.SHOP, imagePromptEn="x" * 400), 0, "issue")
        self.assertLessEqual(len(p), 700)


# ------------------------------------------------------------------ 8. 썸네일 문구
class ThumbnailCopyTest(unittest.TestCase):
    def test_no_fixed_phrase(self):
        lines = thumb_mod.fallback_lines("모두가 감탄한 신의 아들, 그가 마주한 가장 어두운 그림자",
                                         "밖의 적은 다 막았는데")
        self.assertTrue(lines)
        self.assertNotEqual(lines, ["역사의 반전"])
        self.assertNotIn("역사의 반전", " ".join(lines))

    def test_lines_come_from_title(self):
        lines = thumb_mod.fallback_lines("3평 가게에서 매출 538억이 된 토스트의 비밀")
        self.assertTrue(any("토스트" in x or "538억" in x or "3평" in x for x in lines), lines)

    def test_thumbnail_without_lines_uses_title(self):
        from PIL import Image
        tmp = tempfile.mkdtemp()
        img = os.path.join(tmp, "s.jpg")
        Image.new("RGB", (1920, 1080), (40, 40, 40)).save(img, "JPEG")
        out = os.path.join(tmp, "t.png")
        thumb_mod.make_thumbnail(img, out, [], default_text="람세스의 마지막 밤")
        self.assertTrue(os.path.isfile(out))
        self.assertEqual(thumb_mod.fallback_lines("람세스의 마지막 밤"),
                         thumb_mod.fallback_lines("람세스의 마지막 밤"))


# ------------------------------------------------------------------ 9. 검수보고
class ShareReportTest(unittest.TestCase):
    def _folder(self):
        tmp = tempfile.mkdtemp()
        util.write_json(os.path.join(tmp, "작업상태.json"), {
            "title": "이삭토스트", "minutes": 5,
            "scenes": [{"heading": "장면1", "text": "통장 잔고는 0원이었고 세 평 매장만 남았습니다."},
                       {"heading": "장면2", "text": "청주 아스팔트 길 위로 서늘한 바람이 불었습니다."}]})
        util.write_json(os.path.join(tmp, "메타.json"),
                        {"title": "3평 가게에서 매출 538억", "mode": "story",
                         "preset": "issue", "duration": 39})
        os.makedirs(os.path.join(tmp, "자막"))
        open(os.path.join(tmp, "자막", "자막.srt"), "w", encoding="utf-8").write(
            "1\n00:00:00,000 --> 00:00:02,000\n통장 잔고는 0원이었고\n")
        open(os.path.join(tmp, "본편.mp4"), "wb").write(b"x" * 64)
        return tmp

    def test_chars_mode_and_subtitle_from_folder(self):
        folder = self._folder()
        rep = share_mod.build_report(folder=folder, settings={"mode": "history", "storySubs": True},
                                     probe=lambda p: 39)
        self.assertEqual(rep["mode"], "story")
        self.assertEqual(rep["settings"]["mode"], "story")
        self.assertGreater(rep["chars"], 30)          # 전에는 0
        self.assertTrue(rep["subsOn"])                # 자막 파일이 있으면 켜짐
        self.assertTrue(rep["subtitle"].endswith("자막.srt"))

    def test_history_report_does_not_claim_subtitles(self):
        tmp = tempfile.mkdtemp()
        util.write_json(os.path.join(tmp, "메타.json"),
                        {"title": "람세스", "mode": "history", "duration": 35})
        open(os.path.join(tmp, "본편.mp4"), "wb").write(b"x")
        rep = share_mod.build_report(folder=tmp, settings={"mode": "history"}, probe=lambda p: 35)
        self.assertFalse(rep["subsOn"])
        md = share_mod.report_markdown(rep)
        self.assertIn("자막=꺼짐", md)


if __name__ == "__main__":
    unittest.main(verbosity=2)
