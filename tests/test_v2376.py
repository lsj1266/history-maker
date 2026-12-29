# -*- coding: utf-8 -*-
"""v2.3.76 — 🛠 라벨 잘림·도면 '0' 콜아웃·주제 일관성 가드 뒤 1회 보강 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2376 -v

성재님 지시(`"자동차그냥올리고 다음편은 보완"`) — 승용차 v2.3.75 검수와 경복궁 돌마당 새벽 실패에서
드러난 세 가지를 고친다.
  ① 한글 단어 잘림 — 대사 '평범한 4도어 세단' 의 숫자 '4' + 단위 '도' 가 '4도' 라벨로 떴다.
     숫자+단위 뒤에 낱말이 이어지면 숫자로 보지 않고('4도어' 유지), 자르기는 공백 경계에서.
  ② 도면 숫자 콜아웃 '0' — 숫자 없는 문장에 치수 도해를 고르면 값이 0 으로 찍혔다.
     숫자가 없으면 치수 도해를 고르지 않고, 유효한 양수/라벨이 없으면 '0' 을 그리지 않는다.
  ③ 주제 일관성 가드가 딴 주제 장면을 덜어내 최소 분량 미달(2,228자 → 1,858자 < 2,200자)이 되면
     바로 실패하지 않고 현재 주제에 맞는 장면만 1회 보강한 뒤 다시 점검한다(실패 시에만 중단).
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PIL import Image, ImageDraw            # noqa: E402

from engine import curiosity as cu          # noqa: E402
from engine import health as hm             # noqa: E402
from engine import infographic as info_mod   # noqa: E402
from engine import narration_motion as nm   # noqa: E402
from engine import script as script_mod     # noqa: E402
from engine import sources as src_mod       # noqa: E402
from engine import util                     # noqa: E402
from engine import version as version_mod   # noqa: E402

TITLE = "평범한 4도어 세단 에스페로, 왜 스포츠카처럼 낮고 넓게 안 만들었을까 — 왜 그럴까?"
CUT14 = "매일 보는 평범한 4도어 세단, 왜 스포츠카처럼 낮게 안 만들까요?"
FOREIGN = ("지하철 터널의 배수 펌프는 폭우 때 물을 퍼냅니다. "
           "상수도관 수압이 높아지면 배수관이 먼저 견뎌야 합니다.")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2376_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 76))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertIn(cur, str(v.get("zipFallback") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("4도어", "unit_word_boundary", "whole_word_at", "topic_guard_shortfall",
                     "topicGuardSalvage", "현재 주제 장면만", "shorten_words", "historynet",
                     "[안내]"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertTrue(readme.splitlines()[0].startswith("# 영상공장 v" + cur))
        self.assertIn("v2.3.76 (2026-12-30)", readme)
        self.assertIn("## v2.3.76 자세히", readme)
        self.assertIn("## v2.3.75 자세히", readme)

    def test_contract_lines(self):
        u = _read(os.path.join("engine", "util.py"))
        for line in ("def unit_word_boundary(", "def whole_word_at(", "UNIT_TAIL_PARTICLES"):
            self.assertIn(line, u, line)
        n = _read(os.path.join("engine", "narration_motion.py"))
        for line in ("unit_word_boundary", "def _shorten_words(", "개월|개", "if v > 0:",
                     "(\"mechanism\", \"load\", \"brace\")"):
            self.assertIn(line, n, line)
        self.assertNotIn("value or 0", n)
        c = _read(os.path.join("engine", "curiosity.py"))
        for line in ("def num_matches(", "unit_word_boundary", "num_matches(t)"):
            self.assertIn(line, c, line)
        h = _read(os.path.join("engine", "health.py"))
        self.assertIn("whole_word_at(txt, big, 14)", h)
        s = _read(os.path.join("engine", "script.py"))
        for line in ("def topic_guard_shortfall(", "다른 시설·다른 주제·다음 편 예고는 넣지 않는다"):
            self.assertIn(line, s, line)
        sv = _read("서버.py")
        for line in ("script_mod.topic_guard_shortfall(_tg_rep, health)",
                     "topicGuardSalvage", "topicGuardAfterSalvage",
                     "현재 주제 장면만 1회 보강합니다", "not _tg_salvaged",
                     "curiosity_mod.guard_topic_scenes(scenes, topic_text, plan=plan"):
            self.assertIn(line, sv, line)
        # v2.3.76 추가 3건 — 설명란 타임스탬프 어절 경계 · 역사 사료 스킵 · [안내] 중복 제거
        for line in ("_notice_grams", "_dedupe_notices",
                     "historynet=_use_histnet", "_use_histnet = not (",
                     "historynet=historynet"):
            self.assertIn(line, sv, line)
        for line in ("def shorten_words(", "_TRAILING_PARTICLES"):
            self.assertIn(line, u, line)
        srcs_py = _read(os.path.join("engine", "sources.py"))
        for line in ("GENERIC_TOPIC_TERMS", "def collect(user_input, log=print, progress=None, keywords=None, historynet=True)",
                     "if historynet and info[\"kind\"]"):
            self.assertIn(line, srcs_py, line)

    def test_release_zip_exists_matches_sha256(self):
        v = json.loads(_read("version.json"))
        cur = version_mod.VERSION
        zp = os.path.join(ROOT, "history-maker-%s.zip" % cur)
        self.assertTrue(os.path.isfile(zp), os.path.basename(zp) + " 이 저장소 루트에 없습니다")
        h = hashlib.sha256()
        with open(zp, "rb") as f:
            for chunk in iter(lambda: f.read(262144), b""):
                h.update(chunk)
        self.assertEqual(h.hexdigest(), v["sha256"])
        self.assertEqual(os.path.getsize(zp), int(v["size"]))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
            self.assertIn("히스토리메이커/engine/util.py", names)
            self.assertIn("히스토리메이커/tests/test_v2376.py", names)
            ver = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % cur, ver)
            u = z.read("히스토리메이커/engine/util.py").decode("utf-8")
            self.assertIn("def unit_word_boundary(", u)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % cur, " ".join(names))


# ================================================================ ① 한글 단어 잘림 방지 ('4도어' → '4도')
class WordBoundaryTest(unittest.TestCase):
    def test_4door_is_not_a_number(self):
        self.assertIsNone(nm._num_of(CUT14))
        self.assertEqual(nm._short_keyword(CUT14), "")
        self.assertEqual(cu.num_matches(CUT14), [])
        self.assertNotEqual(cu.first_number(CUT14), "4도")
        self.assertEqual(cu.first_number(CUT14), "4")          # 숫자 자체는 남지만 '4도' 는 아니다
        beats = nm.detect_beats([{"text": CUT14, "start": 0.0, "end": 3.0}], 3.0)
        self.assertEqual(len(beats), 1)
        self.assertNotEqual(beats[0]["type"], "dimension")
        self.assertEqual(beats[0]["label"], "")

    def test_valid_number_units_are_kept(self):
        self.assertEqual(nm._num_of("간격은 1.5m입니다")[2], "1.5m")
        self.assertEqual(nm._num_of("6개의 창문 구조")[2], "6개")
        self.assertEqual(nm._num_of("사각지대가 2배 이상")[2], "2배")
        self.assertEqual(nm._num_of("12개월 뒤")[2], "12개월")
        self.assertEqual(nm._num_of("45도의 각도")[2], "45도")
        self.assertEqual(nm._num_of("10mm 두께")[2], "10mm")
        self.assertEqual([m.group(0) for m in cu.num_matches("6개의 창문, 2배 이상, 45도")],
                         ["6개", "2배", "45도"])
        self.assertEqual(cu.first_number("간격은 1.5m입니다"), "1.5m")
        self.assertEqual(cu.first_number("12개월짜리 공사"), "12개월")

    def test_unit_word_boundary_and_whole_word(self):
        self.assertFalse(util.unit_word_boundary(CUT14, CUT14.find("4도") + 2))
        self.assertTrue(util.unit_word_boundary("6개의 창문", 2))
        self.assertTrue(util.unit_word_boundary("1.5m입니다", 4))
        self.assertEqual(util.whole_word_at(CUT14, "4도", 14), "4도어")
        self.assertEqual(util.whole_word_at(CUT14, "4도어", 14), "4도어")
        self.assertEqual(util.whole_word_at("간격은 1.5m입니다", "1.5m", 14), "1.5m")
        self.assertEqual(util.whole_word_at("6개의 창문", "6개", 14), "6개")
        self.assertEqual(util.whole_word_at("아주아주아주아주아주아주긴낱말", "아주", 6), "")

    def test_graphic_title_strip_cuts_at_word_boundary(self):
        got = nm._shorten_words(TITLE, 34)
        self.assertLessEqual(len(got), 34)
        self.assertTrue(TITLE.startswith(got))
        nxt = TITLE[len(got):len(got) + 1]
        self.assertTrue(nxt == "" or nxt == " ")   # 낱말 중간('…안 만')에서 자르지 않는다
        self.assertNotIn("안 만", got)

    def test_callout_big_is_whole_word_4door(self):
        td = tempfile.mkdtemp(prefix="hm2376_co_")
        self.addCleanup(shutil.rmtree, td, True)
        photo = os.path.join(td, "ai.png")
        Image.new("RGB", (64, 64), (120, 120, 120)).save(photo)
        spec = {"kind": "photo", "text": CUT14, "seg": {"start": 0.0, "end": 4.0, "seg": 4.0},
                "slide": {"type": "photo", "photo": photo, "ai_explain": True,
                          "big": "4도", "title": "평범한 4도어 세단"}}
        out, rep = hm._curiosity_image_led([[spec]])
        cos = out[0][0].get("_callouts") or []
        self.assertEqual(len(cos), 1)
        self.assertEqual(cos[0]["big"], "4도어")
        # 정상 숫자 콜아웃은 그대로
        spec2 = {"kind": "photo", "text": "기둥 간격은 1.5m입니다.", "seg": {"start": 0.0, "end": 4.0, "seg": 4.0},
                 "slide": {"type": "photo", "photo": photo, "ai_explain": True,
                           "big": "1.5m", "title": "기둥 간격"}}
        out2, _ = hm._curiosity_image_led([[spec2]])
        self.assertEqual(out2[0][0]["_callouts"][0]["big"], "1.5m")


# ================================================================ ② 도면 숫자 콜아웃 '0' placeholder
class ZeroCalloutTest(unittest.TestCase):
    def test_schematic_kind_never_picks_dimension_without_number(self):
        text = "스포츠카처럼 무작정 낮추면 도심 주행에서 문제가 터집니다"
        for v in range(8):
            self.assertNotEqual(nm.schematic_kind(text, v), "dimension")
        self.assertEqual(nm.schematic_kind("기둥 간격은 1.5m입니다", 0), "dimension")

    def _scene(self, **kw):
        im = Image.new("RGB", (1920, 1080), (240, 240, 240))
        d = ImageDraw.Draw(im, "RGBA")
        seen = []

        def fake_pill(_d, cx, cy, text, **k):
            seen.append(str(text))
            return 10, 10

        with mock.patch.object(nm, "_label_pill", side_effect=fake_pill):
            nm._g_dimension_scene(d, 1920, 1080, (255, 122, 26), **kw)
        return seen

    def test_dimension_scene_never_draws_zero(self):
        self.assertEqual(self._scene(label="", value=None, unit=""), [])
        self.assertEqual(self._scene(label="", value=0.0, unit="m"), [])
        self.assertEqual(self._scene(label="", value=None, unit=""), [])
        self.assertEqual(self._scene(label="5m", value=5.0, unit="m"), ["5m"])
        self.assertEqual(self._scene(label="", value=2.5, unit="m"), ["2.5m"])

    def test_render_graphic_without_number_has_no_zero_label(self):
        td = tempfile.mkdtemp(prefix="hm2376_gr_")
        self.addCleanup(shutil.rmtree, td, True)
        seen = []

        def fake_pill(_d, cx, cy, text, **k):
            seen.append(str(text))
            return 10, 10

        with mock.patch.object(nm, "_label_pill", side_effect=fake_pill):
            g = nm.render_graphic("스포츠카처럼 무작정 낮추면 도심 주행에서 문제가 터집니다",
                                  os.path.join(td, "z.png"), topic=TITLE, variant=0)
        self.assertEqual(g["kind"], "mechanism")
        self.assertEqual(g["label"], "")
        self.assertNotIn("0", seen)

        seen2 = []
        with mock.patch.object(nm, "_label_pill", side_effect=lambda _d, cx, cy, text, **k: (seen2.append(str(text)) or (10, 10))):
            g2 = nm.render_graphic("기둥 간격은 1.5m입니다", os.path.join(td, "n.png"),
                                   topic=TITLE, variant=0)
        self.assertEqual(g2["kind"], "dimension")
        self.assertIn("1.5m", seen2)
        self.assertNotIn("0", seen2)


_SRV = {}


def _load_server():
    if "mod" not in _SRV:
        spec = importlib.util.spec_from_file_location("srv_v2376", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        _SRV["mod"] = srv
    return _SRV["mod"]


# ================================================================ ④ 설명란 타임스탬프 어절 경계
class ChapterLabelTest(unittest.TestCase):
    def test_timestamp_label_not_cut_mid_word(self):
        heading = "4도어 세단 — 매일 보는 평범한 4도어 세단, 왜 스포츠카처럼 낮고 넓게 안 만들까?"
        self.assertNotEqual(util.shorten_words(heading, 24), heading[:24])
        label = hm.chapter_markers([{"duration": 12.0}], [{"heading": heading, "text": "t"}])[0]["label"]
        self.assertEqual(label, "4도어 세단 — 매일 보는 평범한 4도어")
        self.assertTrue(heading.startswith(label))
        self.assertEqual(heading[len(label)], " ")          # 낱말 중간이 아니라 어절 경계
        self.assertLessEqual(len(label), 24)

    def test_all_car_headings_cut_at_word_boundary(self):
        heads = ["1990년 대우자동차의 첫 고유 모델 에스페로",
                 "뒷창문 주변을 유리로 감싼 파격적인 디자인",
                 "달릴 때 차체를 누르는 바람의 힘과 싸우는 구조",
                 "풍동 실험에서 이끌어낸 매끈한 공기저항 계수"]
        for h in heads:
            label = util.shorten_words(h, 24)
            self.assertLessEqual(len(label), 24)
            self.assertTrue(h.startswith(label))
            self.assertTrue(len(label) == len(h) or h[len(label)] == " ", (h, label))

    def test_trailing_particle_and_infographic(self):
        self.assertEqual(util.shorten_words("가나다 라마바 사아자 의 그리고", 14), "가나다 라마바 사아자")
        got = info_mod._clean_short("첫 번째 이야기입니다", 8)
        self.assertTrue("첫 번째 이야기입니다".startswith(got))
        full = "첫 번째 이야기입니다"
        self.assertTrue(len(got) == len(full) or full[len(got)] == " ")


# ================================================================ ⑤ 주제 무관 역사 사료(우리역사넷) 혼입 차단
class HistorySourceGuardTest(unittest.TestCase):
    CAR = "평범한 4도어 세단 에스페로, 왜 스포츠카처럼 낮고 넓게 안 만들었을까"

    def test_generic_terms_not_counted_as_topic_match(self):
        terms = src_mod.relevance_terms(self.CAR)
        self.assertNotIn("평범한", terms)
        self.assertNotIn("낮고", terms)
        self.assertNotIn("스포츠카처럼", terms)
        # 발췌에 '평범한' 이 있어도 딴 역사 사료는 주제 일치가 아니다
        for title in ("고조선의 범금 8조", "원광과 세속오계", "이색의 시무상소"):
            self.assertFalse(src_mod.is_relevant_hit(
                {"title": title, "snippet": "평범한 백성에게 적용된 규정이었다"}, terms), title)
        # 진짜 역사 주제는 그대로 통과(기존 동작 유지)
        ht = src_mod.relevance_terms("인경궁 — 광해군이 세우고 인조가 헐어버린 비운의 궁궐")
        self.assertTrue(src_mod.is_relevant_hit(
            {"title": "04. 조선 왕조의 궁 궐", "snippet": "광해군은 인경궁(仁慶宮)을 지었다"}, ht))

    def test_collect_historynet_flag(self):
        calls = []
        with mock.patch.object(src_mod, "fetch_namu", lambda *a, **k: None), \
                mock.patch.object(src_mod, "fetch_historynet",
                                  lambda *a, **k: (calls.append(1) or [])), \
                mock.patch.object(src_mod, "wiki_search", lambda *a, **k: []), \
                mock.patch.object(src_mod, "wiki_langlink", lambda *a, **k: ""), \
                mock.patch.object(src_mod, "wiki_extract", lambda *a, **k: None):
            with self.assertRaises(RuntimeError):
                src_mod.collect(self.CAR, log=lambda *a: None, historynet=False)
            self.assertEqual(calls, [])                     # 비역사 주제 — 우리역사넷 수집 안 함
            with self.assertRaises(RuntimeError):
                src_mod.collect(self.CAR, log=lambda *a: None)
            self.assertEqual(len(calls), 1)                 # 기본값은 기존대로 수집


# ================================================================ ⑥ 설명란 [안내] AI 표시 중복 제거
class DescriptionNoticeTest(unittest.TestCase):
    def test_ai_notice_appears_once(self):
        srv = _load_server()
        heading = "4도어 세단 — 매일 보는 평범한 4도어 세단, 왜 스포츠카처럼 낮고 넓게 안 만들까?"
        meta = {"description": "한 줄 소개", "channelName": "알고보면 TV",
                "preset": "curiosity", "topic": heading,
                "factCheckNote": cu.factcheck_note(), "hashtags": ["#자동차"]}
        chapters = [{"t": 0, "label": "4도어 세단 — 매일 보는 평범한 4도어", "scene": 0, "sub": ""}]
        desc = srv._description_text(meta, chapters, {"pages": []}, None, mode="health")
        self.assertEqual(desc.count("[안내]"), 1)
        self.assertIn("내레이션 목소리는 무료 AI로 만들었습니다", desc)
        self.assertNotIn("목소리는 AI로 만들었습니다.", desc)   # 짧은 중복 줄 제거
        self.assertEqual(desc.count("■ 기준 안내"), 0)         # 면책에 이미 담긴 기준 안내 제거
        self.assertEqual(desc.count("※"), 1)
        self.assertIn("⏱ 타임스탬프", desc)
        self.assertIn("00:00 4도어 세단 — 매일 보는 평범한 4도어", desc)

    def test_dedupe_notices_helper(self):
        srv = _load_server()
        a = "[안내] '알고보면 TV'의 실사 사진·영상은 무료 스톡(Pixabay 등)이며, 핵심 원리 설명용 단면·작동 그림 일부와 내레이션 목소리는 무료 AI로 만들었습니다."
        b = "[안내] '알고보면 TV'의 실사 사진·영상은 무료 스톡(Pixabay 등)이며, 목소리는 AI로 만들었습니다."
        out = srv._dedupe_notices([(a, ""), (b, ""), ("완전히 다른 안내 문구입니다.", "")])
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0][0], a)


# ================================================================ ③ 주제 일관성 가드 뒤 분량 부족 1회 보강
class TopicGuardSalvageTest(unittest.TestCase):
    def test_topic_guard_shortfall_predicate(self):
        h = {"ok": False, "chars": 1858, "minChars": 2200, "minCharsOriginal": 2200,
             "reasons": ["대본 1858자(최소 2200자)"]}
        g = {"removedSentences": 6, "droppedScenes": [5, 12, 20], "before": 26, "after": 23}
        self.assertTrue(script_mod.topic_guard_shortfall(g, h))
        # 가드가 아무것도 덜어내지 않았으면 대상 아님
        self.assertFalse(script_mod.topic_guard_shortfall({"removedSentences": 0, "droppedScenes": []}, h))
        # 건강하면 대상 아님
        self.assertFalse(script_mod.topic_guard_shortfall(g, dict(h, ok=True)))
        # 장면 수·잘린 문장 문제가 함께 있으면 대상 아님
        self.assertFalse(script_mod.topic_guard_shortfall(
            g, dict(h, reasons=["장면 4개(최소 20개)", "대본 1858자(최소 2200자)"])))
        self.assertFalse(script_mod.topic_guard_shortfall(
            g, dict(h, reasons=["문장이 중간에 끊긴 장면 1개 (3)"])))
        # 최소 글자 수를 채웠으면 대상 아님
        self.assertFalse(script_mod.topic_guard_shortfall(
            g, dict(h, chars=2250, reasons=["대본 2250자(최소 2200자)"])))

    def _scenes(self):
        """26장면 2,228자 — 딴 주제 3장면(6문장)을 가드가 덜어내면 1,858자(23장면)."""
        kept = []
        # 23장면 × 약 80.8자 = 1,858자
        lens = [80] * 23
        lens[0] += 18                                   # 23×80 = 1,840 + 18 = 1,858
        for i, ln in enumerate(lens):
            body = "경복궁 돌마당은 비 온 뒤에도 물이 잘 빠지도록 흙과 자갈을 다져 만든 길입니다"
            txt = body
            while len(txt) < ln - 1:
                txt += " 그리고 자갈 사이로 물길이 고르게 퍼집니다"
            txt = txt[:ln - 1] + "."
            kept.append(txt)
        f_rem = 2228 - sum(len(t) for t in kept)
        f_lens = [f_rem // 3, f_rem // 3, f_rem - 2 * (f_rem // 3)]
        parts = FOREIGN[:-1].split(". ")
        f_texts = []
        for fl in f_lens:
            s1, s2 = parts[0], parts[1]
            pad = fl - (len(s1) + len(s2) + 3)
            a = pad // 2
            b = pad - a
            f_texts.append(s1 + "다" * a + ". " + s2 + "다" * b + ".")
        all_texts = list(kept[:4]) + [f_texts[0]] + list(kept[4:11]) + [f_texts[1]] + \
            list(kept[11:19]) + [f_texts[2]] + list(kept[19:])
        all_texts = all_texts[:26]
        scenes = [{"no": i + 1, "heading": "경복궁 돌마당 %d" % (i + 1), "text": t}
                  for i, t in enumerate(all_texts)]
        plan = {"title": "경복궁 돌마당은 왜 비가 와도 질척거리지 않을까?",
                "scenes": [dict(s) for s in scenes],
                "board": {"slides": [{"title": "s%d" % i} for i in range(len(scenes))]}}
        return scenes, plan

    def test_guard_drop_then_one_augment_recovers(self):
        scenes, plan = self._scenes()
        before = sum(len(s["text"]) for s in scenes)
        self.assertEqual(len(scenes), 26)
        self.assertEqual(before, 2228)
        rep = cu.guard_topic_scenes(scenes, plan["title"], plan=plan, log=lambda *a: None)
        self.assertEqual(rep["removedSentences"], 6)
        self.assertEqual(len(rep["droppedScenes"]), 3)
        after = sum(len(s["text"]) for s in scenes)
        self.assertEqual(len(scenes), 23)
        self.assertEqual(after, 1858)
        h = script_mod.script_health(scenes, 5, len(plan["scenes"]), mode="health", preset="curiosity")
        self.assertFalse(h["ok"])
        self.assertTrue(script_mod.topic_guard_shortfall(rep, h))
        # v2.3.74 90% 살리기 대상(1,980자)보다도 작다 — 새 보강이 없으면 실패로 폭사하던 규모
        self.assertEqual(script_mod.script_shortfall(scenes, h), "")

        calls = []

        class FakeG(object):
            def generate(self, prompt, **kw):
                calls.append(prompt)
                nums = []
                for m in re.finditer(r"\[장면 (\d+)\]", prompt):
                    if int(m.group(1)) not in nums:
                        nums.append(int(m.group(1)))
                out = []
                for n in nums:
                    out.append("[[장면 %d]]\n%s" % (n, scenes[n - 1]["text"] + " " + ("가나다라마바사아자차카타파하" * 8) + "."))
                return "\n".join(out)

        need = 2200 - after
        aug = script_mod.augment_short_script(FakeG(), plan, scenes, "", need,
                                              log=lambda *a: None, mode="health", preset="curiosity")
        self.assertEqual(len(calls), 1)                      # 보강 호출 1회
        self.assertGreaterEqual(aug["augmented"], 1)
        self.assertIn("다른 시설·다른 주제·다음 편 예고는 넣지 않는다", calls[0])
        scenes2 = aug["scenes"]
        rep2 = cu.guard_topic_scenes(scenes2, plan["title"], plan=plan, log=lambda *a: None)
        self.assertEqual(rep2["removedSentences"], 0)
        h2 = script_mod.script_health(scenes2, 5, len(plan["scenes"]), mode="health", preset="curiosity")
        self.assertTrue(h2["ok"], h2.get("reasons"))

    def test_augment_failure_leaves_shortfall_for_safe_stop(self):
        scenes, plan = self._scenes()
        rep = cu.guard_topic_scenes(scenes, plan["title"], plan=plan, log=lambda *a: None)
        h = script_mod.script_health(scenes, 5, len(plan["scenes"]), mode="health", preset="curiosity")
        self.assertTrue(script_mod.topic_guard_shortfall(rep, h))

        class BadG(object):
            def generate(self, prompt, **kw):
                raise RuntimeError("timeout")

        aug = script_mod.augment_short_script(BadG(), plan, scenes, "", 342,
                                              log=lambda *a: None, mode="health", preset="curiosity")
        self.assertFalse(aug["ok"])
        h_after = script_mod.script_health(scenes, 5, len(plan["scenes"]), mode="health", preset="curiosity")
        self.assertFalse(h_after["ok"])                      # 실패 시 그대로 안전 중단


class PreserveOldTest(unittest.TestCase):
    def test_v2372_v2375_intact(self):
        self.assertEqual(len(cu.AI_SHOT_ANGLES), 8)
        self.assertIn("def guard_topic_scenes(", _read(os.path.join("engine", "curiosity.py")))
        self.assertIn("def render_graphic(", _read(os.path.join("engine", "narration_motion.py")))
        self.assertIn("def script_shortfall(", _read(os.path.join("engine", "script.py")))
        self.assertIn("def is_architecture_topic(", _read(os.path.join("engine", "curiosity.py")))


if __name__ == "__main__":
    unittest.main()
