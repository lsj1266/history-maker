# -*- coding: utf-8 -*-
"""v2.3.52 — 🏙 핵심 원리 10~15컷 AI 설명 그림(단면도·작동) 자동 생성 + 나머지 실사.

성재님 2026-12-27 — 「신비한 건축사전」처럼 설명에 맞는 그림·영상을 넣어 달라 →
선택 카드 「핵심 원리 10~15컷만 AI 그림(단면도·작동) 생성 + 나머지 실사 (추천 · 가성비)」 확정.

  ① curiosity 프리셋 전용 · 기본 ON(설정 dict 에 curiosityAiExplain 이 없으면 ON · 최대 15컷)
  ② 설명력 높은 컷 선별(구조·작동·힘/흐름 표지) + '신비한 건축사전' 결 프롬프트(16:9 · 글자 금지)
  ③ 무료 엔진 폴백: HF Z-Image/Qwen → HF FLUX → Pollinations → 실패 시 주제 맞는 실사 유지
  ④ AI 컷은 켄번즈 줌·팬 카메라 + 동영상 클립/사진 재사용 슬롯에서 제외
  ⑤ 실사 오매칭 보강: 고양이·키보드(동물·컴퓨터·사무용품) 후보 감점 3
  ⑥ 머니체크 TV(squat)·기존 공개 영상 보호 — curiosity 일 때만 동작

    python -m unittest tests.test_v2352 -v
"""
import hashlib
import io
import json
import os
import py_compile
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import curiosity as cu            # noqa: E402
from engine import freeimg as freeimg_mod     # noqa: E402
from engine import health as health_mod       # noqa: E402
from engine import images as img_mod          # noqa: E402
from engine import remote_cmd as rc           # noqa: E402
from engine import speech as speech_mod       # noqa: E402
from engine import typecast_tts as tc         # noqa: E402
from engine import updater as updater_mod     # noqa: E402
from engine import version as version_mod     # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
GOOD_TEXT = (
    "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까요? 케이블 8가닥 중 하나가 끊어지면 "
    "조속기가 회전을 감지해 비상정지장치가 가이드 레일을 조입니다. 그래서 1~2m 안에 멈춥니다. "
    "다들 그대로 떨어진다고 생각하기 쉽지만 사실은 구조 덕분에 버팁니다."
)
E1 = "케이블 8가닥이 모두 느슨해지면 평형추가 반대쪽으로 내려가고 카는 수직 통로 안에서 아래로 떨어진다."
E2 = "하지만 조속기가 회전을 감지하면 스프링이 비상정지장치를 밀어 가이드 레일을 단단히 잡습니다."
E3 = "여러 가닥 강철 케이블이 무게를 나눠 지고 도르래 위에서 힘의 방향이 바뀌어 하중이 분산됩니다."


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, w=1920, h=1080, luma=180):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma - 8, luma - 16)).save(path, "JPEG", quality=88)
    return path


# ---------------------------------------------------------------- ① 버전 · 배포
class VersionTest(unittest.TestCase):
    def test_version_is_2352_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 52))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2352(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.52 자세히", readme)
        self.assertIn("AI 설명 그림", readme)
        self.assertIn("select_ai_cuts", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/curiosity.py", "engine/images.py", "engine/freeimg.py",
                     "engine/health.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        cur = _read("engine/curiosity.py")
        for must in ("def select_ai_cuts(", "def ai_prompt_for_cut(", "def ai_explain_enabled(",
                     "AI_EXPLAIN_MAX = 15", "AI_EXPLAIN_MIN = 10", "MISMATCH_WORDS"):
            self.assertIn(must, cur, must)
        imgs = _read("engine/images.py")
        self.assertIn("def generate_explain_image(", imgs)
        block = imgs[imgs.index("def generate_explain_image("):]
        block = block[:block.index("\ndef _hf_images(")]
        self.assertLess(block.index("freeimg.generate_raw("), block.index("generate_hf_image("))
        self.assertLess(block.index("generate_hf_image("), block.index("generate_free_ai_image("))
        hth = _read("engine/health.py")
        self.assertIn("curio.ai_explain_enabled(settings)", hth)
        self.assertIn("curio.select_ai_cuts(ai_cands)", hth)
        self.assertIn("generate_explain_image", hth)
        self.assertIn("ai_explain_enabled(settings)", hth)
        tcs = _read("engine/typecast_tts.py")
        for must in ("DEFAULT_TEMPO = 0.9", "DEFAULT_EMOTION = \"smart\"", "class TypecastError",
                     "def _post_chunk(", "RETRY_TRIES = 7"):
            self.assertIn(must, tcs, must)
        sp = _read("engine/speech.py")
        self.assertIn("tc|%s|%s|%.1f|%.2f|%s", sp)
        self.assertIn("다른 성우로 바꾸지 않고 중단합니다", sp)
        srv = _read("서버.py")
        i = srv.index("cut_images, cut_plan, cut_info = health_mod.expand_cuts(")
        blk = srv[i:i + 900]
        self.assertIn("should_stop=job.stop.is_set", blk)


# ---------------------------------------------------------------- ② 선별 · 프롬프트
class SelectionPromptTest(unittest.TestCase):
    def test_enabled_default_and_switches(self):
        self.assertTrue(cu.ai_explain_enabled({}))
        self.assertTrue(cu.ai_explain_enabled({"mode": "health"}))
        self.assertTrue(cu.ai_explain_enabled({"curiosityAiExplain": True}))
        self.assertTrue(cu.ai_explain_enabled({"curiosityAiExplain": "1"}))
        for v in (False, "0", "false", "off", "no", 0):
            self.assertFalse(cu.ai_explain_enabled({"curiosityAiExplain": v}), v)
        # 설정 dict 없이 부르는 순수 시험·미리보기는 네트워크를 부르지 않는다
        self.assertFalse(cu.ai_explain_enabled(None))

    def _cuts(self):
        strong = [E1, E2, E3, GOOD_TEXT,
                  "기계실의 모터와 도르래가 케이블을 당겨 카를 위로 올리고 무게는 여러 가닥에 분산됩니다.",
                  "완충기가 아래쪽 피트에서 마지막 충격을 흡수해 카를 받쳐 줍니다."]
        weak = ["Q&A 자주 묻는 질문입니다. 정리합니다.",
                "그럼 다음 도시의 구조는 무엇일까요? 다음 편 예고입니다.",
                "오늘 기억할 숫자 세 가지를 체크리스트로 정리합니다."]
        out = []
        for i in range(48):
            text = strong[i % len(strong)] if i % 4 != 3 else weak[i % len(weak)]
            out.append({"index": i, "scene": i // 4, "text": text})
        return out

    def test_select_10_to_15_explanatory_cuts(self):
        picks = cu.select_ai_cuts(self._cuts())
        self.assertGreaterEqual(len(picks), 10)
        self.assertLessEqual(len(picks), 15)
        self.assertLessEqual(len(picks), cu.AI_EXPLAIN_MAX)
        idxs = [p["index"] for p in picks]
        self.assertEqual(idxs, sorted(idxs))
        self.assertEqual(len(idxs), len(set(idxs)))
        # 고른 컷은 전부 설명 표지가 있는 문장
        for p in picks:
            self.assertGreater(p["score"], 0, p)
            self.assertNotIn("Q&A", p["text"])
            self.assertNotIn("다음 편 예고", p["text"])
        # 스프링처럼 앞뒤로 붙지 않게 고르되 너무 띄엄띄엄하지도 않다
        gaps = [b - a for a, b in zip(idxs, idxs[1:])]
        self.assertTrue(all(g >= 1 for g in gaps), gaps)
        self.assertLess(max(gaps), 16, gaps)

    def test_select_respects_max_cap(self):
        picks = cu.select_ai_cuts(self._cuts(), max_n=99)
        self.assertLessEqual(len(picks), cu.AI_EXPLAIN_MAX)
        picks2 = cu.select_ai_cuts(self._cuts(), max_n=10, min_n=10)
        self.assertEqual(len(picks2), 10)

    def test_select_handles_strings_and_short_input(self):
        picks = cu.select_ai_cuts([E1, E2, E3])
        self.assertEqual(len(picks), 3)
        self.assertEqual(cu.select_ai_cuts([]), [])
        self.assertEqual(cu.select_ai_cuts(["짧다", "아주 짧음"]), [])

    def test_prompts_are_style_consistent_and_text_free(self):
        p1 = cu.ai_prompt_for_cut(E1, topic=TITLE, index=1)
        p2 = cu.ai_prompt_for_cut(E2, topic=TITLE, index=2)
        p3 = cu.ai_prompt_for_cut(E3, topic=TITLE, index=3)
        for p in (p1, p2, p3):
            self.assertTrue(p.startswith(cu.AI_EXPLAIN_STYLE_PREFIX), p[:80])
            self.assertIn("16:9", p)
            self.assertIn("cutaway", p.lower())
            for ban in ("no letters", "no words", "no labels", "no numbers", "no captions"):
                self.assertIn(ban, p)
            # v2.3.60 — 맨 앞 VIDEO SUBJECT 의 따옴표 안 '정확한 주제(한글)'만 허용, 나머지 묘사는 영문
            _noko = re.sub(r"'[^']*'", "", p)
            self.assertIsNone(re.search(r"[가-힣]", _noko), "주제 앵커 밖에는 한글이 들어가면 안 된다")
            self.assertIn("VIDEO SUBJECT", p)
            self.assertLessEqual(len(p), 1400)
        self.assertIn("counterweight", p1.lower())
        self.assertIn("guide rails", p1.lower())
        self.assertIn("speed governor", p2.lower())
        self.assertIn("safety gear clamp", p2.lower())
        self.assertIn("braided steel hoist ropes", p3.lower())
        self.assertIn("force arrows", p3.lower())
        # 같은 주제 안 스타일 꼬리는 똑같고, 재시도 variant 만 구도가 달라진다
        self.assertIn(cu.AI_EXPLAIN_STYLE_TAIL, p1)
        v1 = cu.ai_prompt_for_cut(E1, topic=TITLE, index=1, variant=1)
        self.assertNotEqual(v1, p1)
        self.assertIn(cu.AI_EXPLAIN_STYLE_TAIL, v1)

    def test_camera_motion_cycles(self):
        cams = [cu.ai_camera_for(i) for i in range(8)]
        for c in cams:
            self.assertIn(c, cu.AI_EXPLAIN_CAMERAS)
        self.assertEqual(len(set(cams[:4])), 4)
        self.assertEqual(cams[0], cams[4])


# ---------------------------------------------------------------- ③ 무료 엔진 폴백
class EngineFallbackTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2352_eng_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.path = os.path.join(self.td, "ai.jpg")

    def _fake_save(self, raw, path):
        return _solid(path, 640, 360, 170)

    def _fake_hf(self, prompt, path, token, seed=None, log=None, should_stop=None):
        _solid(path, 640, 360, 160)
        return path

    def _fake_poll(self, prompt, path, seed=None, log=None, should_stop=None):
        _solid(path, 640, 360, 150)
        return path

    def test_freehd_first_when_hf_token(self):
        with mock.patch.object(freeimg_mod, "generate_raw", return_value=b"PNGDATA") as fr, \
                mock.patch.object(img_mod, "_save_hf_image", side_effect=self._fake_save), \
                mock.patch.object(img_mod, "generate_hf_image") as hf, \
                mock.patch.object(img_mod, "generate_free_ai_image") as poll:
            res = img_mod.generate_explain_image("prompt", self.path,
                                                 settings={"hfToken": "hf_test"},
                                                 seed=7, negative="text")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engineKey"], "freehd")
        self.assertEqual(res["cost"], 0)
        self.assertTrue(os.path.isfile(self.path))
        fr.assert_called_once()
        self.assertEqual(fr.call_args.kwargs.get("negative"), "text")
        hf.assert_not_called()
        poll.assert_not_called()

    def test_fallback_freehd_to_hf_then_pollinations(self):
        with mock.patch.object(freeimg_mod, "generate_raw", side_effect=RuntimeError("quota")) as fr, \
                mock.patch.object(img_mod, "_save_hf_image", side_effect=self._fake_save), \
                mock.patch.object(img_mod, "generate_hf_image", side_effect=RuntimeError("hf busy")) as hf, \
                mock.patch.object(img_mod, "generate_free_ai_image", side_effect=self._fake_poll) as poll:
            res = img_mod.generate_explain_image("prompt", self.path,
                                                 settings={"hfToken": "hf_test"}, seed=9)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engineKey"], "pollinations")
        self.assertEqual(res["cost"], 0)
        self.assertEqual(fr.call_count, 1)
        self.assertEqual(hf.call_count, 1)
        self.assertEqual(poll.call_count, 1)
        self.assertGreaterEqual(res["seconds"], 0.0)

    def test_freehd_fails_hf_succeeds(self):
        with mock.patch.object(freeimg_mod, "generate_raw", side_effect=RuntimeError("down")), \
                mock.patch.object(img_mod, "generate_hf_image", side_effect=self._fake_hf) as hf, \
                mock.patch.object(img_mod, "generate_free_ai_image") as poll:
            res = img_mod.generate_explain_image("prompt", self.path,
                                                 settings={"hfToken": "hf_test"})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engineKey"], "hf")
        hf.assert_called_once()
        poll.assert_not_called()

    def test_no_hf_token_tries_public_zimage_first(self):
        with mock.patch.object(freeimg_mod, "generate_raw", return_value=b"PNG") as fr, \
                mock.patch.object(img_mod, "_save_hf_image", side_effect=self._fake_save), \
                mock.patch.object(img_mod, "generate_hf_image") as hf, \
                mock.patch.object(img_mod, "generate_free_ai_image") as poll:
            res = img_mod.generate_explain_image("prompt", self.path, settings={})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engineKey"], "freehd")
        self.assertIn("익명", res["engine"])
        self.assertTrue(fr.call_args.kwargs.get("allow_anonymous"))
        hf.assert_not_called()
        poll.assert_not_called()

    def test_no_hf_token_public_fails_then_pollinations(self):
        with mock.patch.object(freeimg_mod, "generate_raw", side_effect=RuntimeError("down")) as fr, \
                mock.patch.object(img_mod, "generate_hf_image") as hf, \
                mock.patch.object(img_mod, "generate_free_ai_image", side_effect=self._fake_poll) as poll:
            res = img_mod.generate_explain_image("prompt", self.path, settings={})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["engineKey"], "pollinations")
        self.assertEqual(fr.call_count, 1)
        self.assertTrue(fr.call_args.kwargs.get("allow_anonymous"))
        hf.assert_not_called()
        poll.assert_called_once()

    def test_all_engines_fail_returns_not_ok(self):
        with mock.patch.object(freeimg_mod, "generate_raw", side_effect=RuntimeError("a")), \
                mock.patch.object(img_mod, "generate_hf_image", side_effect=RuntimeError("b")), \
                mock.patch.object(img_mod, "generate_free_ai_image", return_value=None):
            res = img_mod.generate_explain_image("prompt", self.path,
                                                 settings={"hfToken": "hf_test"})
        self.assertFalse(res["ok"])
        self.assertEqual(res["path"], "")
        self.assertEqual(res["cost"], 0)
        self.assertTrue(res.get("tried"))


# ---------------------------------------------------------------- ④ expand_cuts 통합
class ExpandAiCutsTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2352_int_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _search(self, q, s, limit=12, page=1):
        toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
        out = []
        for k in range(max(int(limit or 12), 12)):
            h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
            tags = " ".join(toks + (["elevator", "shaft"] if k % 2 else ["cable", "steel"]))
            out.append({"id": "cid_" + h, "url": "https://pix.test/c_%s.jpg" % h,
                        "title": tags, "tags": tags, "creator": "Pixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pix.test/" + h, "width": 1600, "height": 900})
        return out

    def _job(self, preset="curiosity", n_scenes=8):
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
        board = {"preset": preset, "title": TITLE, "slides": slides}
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            stills = health_mod.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=True)
        finally:
            health_mod.download_photo = old
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    class _FakeAi(object):
        def __init__(self, ok=True):
            self.calls = []
            self.ok = ok

        def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                     seed=0, negative=""):
            self.calls.append({"prompt": prompt, "path": path, "seed": seed, "negative": negative})
            if not self.ok:
                return {"ok": False, "path": "", "error": "test fail", "cost": 0}
            _solid(path, 1280, 720, 205)
            return {"ok": True, "path": path, "engine": "테스트 무료 AI", "engineKey": "test",
                    "seconds": 0.2, "cost": 0}

    def _run(self, preset="curiosity", settings=None, fake=None, n_scenes=8):
        board, scenes, narr, sp, stills = self._job(preset=preset, n_scenes=n_scenes)
        fake = fake or self._FakeAi()
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=self._search, videos=False, max_seg=5.3, min_seg=3.0,
                settings=settings, xfade=0.0, should_stop=lambda: False, ai_generator=fake)
        finally:
            health_mod.download_photo = old
        return board, cuts, plan, info, fake

    def test_curiosity_generates_10_to_15_ai_cuts_with_motion(self):
        board, cuts, plan, info, fake = self._run(settings={"curiosityAiExplain": True})
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("enabled"), ai)
        self.assertGreaterEqual(ai.get("selected", 0), 10, ai)
        self.assertLessEqual(ai.get("selected", 0), 15, ai)
        self.assertEqual(ai.get("generated"), ai.get("selected"))
        self.assertEqual(ai.get("failed"), 0)
        self.assertEqual(len(fake.calls), ai.get("generated"))
        ai_cuts = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(ai_cuts), ai.get("generated"))
        ai_idx = {int(c["cut_no"]) - 1 for c in ai_cuts}
        for i, c in enumerate(cuts):
            if i in ai_idx:
                self.assertEqual(c.get("kind"), "photo")
                self.assertEqual(c.get("asset_kind"), "ai_explain")
                self.assertEqual(c.get("photo_source"), "ai_explain")
                self.assertEqual(c.get("ai_engine"), "테스트 무료 AI")
                self.assertEqual(c.get("ai_cost"), 0)
                self.assertNotIn("video", c)
                self.assertEqual(c.get("photo_asset_id"), "")
                self.assertTrue(os.path.isfile(c.get("photo_path") or c.get("path") or ""))
                self.assertIn(plan[i].get("camera"), cu.AI_EXPLAIN_CAMERAS)
            else:
                self.assertEqual(plan[i].get("camera"), "")
        for call in fake.calls:
            self.assertIn("no letters", call["prompt"])
            self.assertIn("16:9", call["prompt"])
            # v2.3.60 — VIDEO SUBJECT 따옴표 안 '정확한 주제(한글)'만 허용
            self.assertIsNone(re.search(r"[가-힣]", re.sub(r"'[^']*'", "", call["prompt"])))
            self.assertIn("text", call["negative"])
        self.assertTrue(any("AI 생성 설명 그림" in str(x) for x in (info.get("credits") or [])))
        self.assertIn("aiExplain", (board.get("cuts") or {}))

    def test_disabled_setting_does_not_call_ai(self):
        _, cuts, _, info, fake = self._run(settings={"curiosityAiExplain": False})
        self.assertFalse((info.get("aiExplain") or {}).get("enabled"))
        self.assertEqual(fake.calls, [])
        self.assertFalse(any(c.get("ai_explain") for c in cuts))

    def test_moneycheck_squat_is_isolated_even_with_setting_on(self):
        _, cuts, _, info, fake = self._run(preset="squat", settings={"curiosityAiExplain": True})
        self.assertFalse((info.get("aiExplain") or {}).get("enabled"))
        self.assertEqual(fake.calls, [])
        self.assertFalse(any(c.get("ai_explain") for c in cuts))

    def test_ai_failure_keeps_real_photo(self):
        _, cuts, _, info, fake = self._run(settings={"curiosityAiExplain": True},
                                           fake=self._FakeAi(ok=False))
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("enabled"))
        self.assertEqual(ai.get("generated"), 0)
        self.assertGreaterEqual(ai.get("failed", 0), 10)
        self.assertFalse(any(c.get("ai_explain") for c in cuts))
        self.assertTrue(any(c.get("kind") == "photo" and c.get("photo_path") for c in cuts))


# ---------------------------------------------------------------- ⑤ 1편 성우톤 고정 · 429 재시도
class VoiceToneTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2352_voice_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)
        tc._GATE_UNTIL[0] = 0.0

    def _http_err(self, code, body="rate limited", retry_after=""):
        hdrs = {"Retry-After": retry_after} if retry_after else {}
        return urllib.error.HTTPError(tc.TTS_URL, code, "err", hdrs, io.BytesIO(body.encode("utf-8")))

    def test_episode_voice_defaults_exact(self):
        # 1편 lfRfBEGmkd8: Yongsik tc_5feb2085cca1a479e73bac37 · ssfm-v30 · tempo 0.9 · smart prompt
        self.assertEqual(tc.DEFAULT_VOICE_ID, "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(tc.DEFAULT_VOICE_NAME, "Yongsik")
        self.assertEqual(tc.DEFAULT_MODEL, "ssfm-v30")
        self.assertEqual(tc.DEFAULT_TEMPO, 0.9)
        self.assertEqual(tc.DEFAULT_EMOTION, "smart")
        self.assertEqual(tc.tempo({}), 0.9)
        self.assertEqual(tc.emotion({}), "smart")
        self.assertEqual(tc.tempo({"typecastTempo": 1.2}), 1.2)
        self.assertEqual(tc.tempo({"typecastTempo": 9}), 2.0)
        self.assertEqual(tc.emotion({"typecastEmotion": "calm"}), "calm")
        p = tc.tts_payload("안녕하세요.", tc.DEFAULT_VOICE_ID, "ssfm-v30",
                           previous_text="앞 문장", next_text="뒤 문장")
        self.assertEqual(p["voice_id"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(p["model"], "ssfm-v30")
        self.assertEqual(p["language"], "kor")
        self.assertEqual(p["prompt"]["emotion_type"], "smart")
        self.assertEqual(p["prompt"]["previous_text"], "앞 문장")
        self.assertEqual(p["prompt"]["next_text"], "뒤 문장")
        self.assertEqual(p["output"]["volume"], 100)
        self.assertEqual(p["output"]["audio_pitch"], 0)
        self.assertEqual(p["output"]["audio_tempo"], 0.9)
        self.assertEqual(p["output"]["audio_format"], "wav")

    def test_429_retries_with_exponential_backoff_and_same_voice(self):
        calls, gates, logs = [], [], []
        wav = b"RIFF" + b"0" * 900

        def opener(req, timeout):
            body = json.loads(req.data.decode("utf-8"))
            calls.append(body)
            if len(calls) <= 2:
                raise self._http_err(429, "Too Many Requests")
            return wav

        class _Gate(object):
            pass

        def fake_gate(sec):
            gates.append(float(sec))
            return 0.0

        with mock.patch.object(tc, "_set_gate", side_effect=fake_gate):
            raw = tc._post_chunk("안녕하세요.", "k", tc.DEFAULT_VOICE_ID, "ssfm-v30",
                                 opener=opener, previous_text="앞", next_text="뒤",
                                 log=logs.append)
        self.assertEqual(raw, wav)
        self.assertEqual(len(calls), 3)
        self.assertEqual(gates[0], 8.0)
        self.assertGreater(gates[1], gates[0])
        for body in calls:
            self.assertEqual(body["voice_id"], tc.DEFAULT_VOICE_ID)
            self.assertEqual(body["output"]["audio_tempo"], 0.9)
            self.assertEqual(body["prompt"]["emotion_type"], "smart")
        self.assertTrue(any("같은 성우로 계속 재시도" in x for x in logs), logs)

    def test_401_and_quota_429_are_fatal_without_retry(self):
        for code, body in ((401, "unauthorized"), (403, "forbidden"),
                           (429, "monthly usage limit exceeded"), (402, "credit exhausted")):
            calls = []

            def opener(req, timeout, _c=code, _b=body):
                calls.append(1)
                raise self._http_err(_c, _b)

            with self.assertRaises(tc.TypecastError) as cm:
                tc._post_chunk("안녕", "k", tc.DEFAULT_VOICE_ID, "ssfm-v30", opener=opener)
            self.assertTrue(cm.exception.fatal, (code, body))
            self.assertEqual(len(calls), 1, (code, body))

    def test_429_exhausted_is_retryable_error_not_fatal(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            raise self._http_err(429, "rate limit")

        with mock.patch.object(tc, "_set_gate", return_value=0.0):
            with self.assertRaises(tc.TypecastError) as cm:
                tc._post_chunk("안녕", "k", tc.DEFAULT_VOICE_ID, "ssfm-v30", opener=opener)
        self.assertFalse(cm.exception.fatal)
        self.assertTrue(cm.exception.retryable)
        self.assertEqual(len(calls), tc.RETRY_TRIES)

    def _wav(self, path):
        from tests.test_v2332 import _make_wav
        return _make_wav(path, [("tone", 0.4)])

    def test_speech_retries_typecast_instead_of_switching_to_gemini(self):
        state = {"calls": 0}

        def fake_synth(text, path, settings=None, **kw):
            state["calls"] += 1
            if state["calls"] == 1:
                raise tc.TypecastError("HTTP 429", status=429, retryable=True)
            self._wav(path)
            return path

        scenes = [{"heading": "a", "text": "첫 문장입니다. 두 번째 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k"}
        g = {"ok": True, "need": 600, "remaining": 199844, "buffer": 500, "cap": 200000}
        logs, sleeps = [], []

        def fake_sleep(sec):
            sleeps.append(sec)
            # build_narration 30초 대기 루프를 즉시 통과시키는 가짜 시계
            t0[0] += float(sec) + 31.0

        t0 = [time.time()]
        with mock.patch.object(tc, "guard_budget", return_value=g), \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth) as syn, \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")), \
                mock.patch.object(speech_mod.time, "time", side_effect=lambda: t0[0]), \
                mock.patch.object(speech_mod.time, "sleep", side_effect=fake_sleep):
            res = speech_mod.build_narration(scenes, os.path.join(self.td, "v1"), settings,
                                             log=logs.append)
        self.assertEqual(res["engine"], "typecast")
        self.assertGreaterEqual(syn.call_count, 2)
        self.assertTrue(any("같은 성우 유지" in x for x in logs), logs)
        self.assertTrue(any("30초 뒤" in x for x in logs), logs)
        self.assertTrue(sleeps)

    def test_speech_fatal_typecast_stops_with_warning_no_gemini(self):
        def fake_synth(text, path, settings=None, **kw):
            raise tc.TypecastError("HTTP 429 monthly limit", status=429, fatal=True)

        scenes = [{"heading": "a", "text": "첫 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k"}
        g = {"ok": True, "need": 600, "remaining": 199844, "buffer": 500, "cap": 200000}
        logs = []
        with mock.patch.object(tc, "guard_budget", return_value=g), \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth), \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")):
            with self.assertRaises(RuntimeError) as cm:
                speech_mod.build_narration(scenes, os.path.join(self.td, "v2"), settings,
                                           log=logs.append)
        self.assertIn("Typecast 중단", str(cm.exception))
        self.assertTrue(any("복구 불가" in x and "다른 성우로 바꾸지 않음" in x for x in logs), logs)

    def test_remote_command_carries_episode_voice_settings(self):
        raw = {"approved": True, "commands": [{
            "id": "2026-12-27-remake-pilot1-elevator-v2352", "kind": "auto_batch",
            "approved": True, "channel_id": "algobomyeon", "channelId": "algobomyeon",
            "mode": "health", "preset": "curiosity", "topic": TITLE, "title": TITLE,
            "minutes": 9, "count": 1, "voiceEngine": "typecast",
            "typecastVoiceId": tc.DEFAULT_VOICE_ID, "typecastModel": "ssfm-v30",
            "typecastTempo": 0.9, "typecastEmotion": "smart",
            "publishMode": "youtube_unlisted", "shorts": True, "upload": True,
            "minVersion": "2.3.52"}]}
        cmds = rc.parse_payload(json.dumps(raw, ensure_ascii=False))
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["voiceEngine"], "typecast")
        self.assertEqual(c["typecastVoiceId"], tc.DEFAULT_VOICE_ID)
        self.assertEqual(c["typecastModel"], "ssfm-v30")
        self.assertEqual(c["typecastTempo"], 0.9)
        self.assertEqual(c["typecastEmotion"], "smart")
        req = rc.build_request(c)
        self.assertEqual(req["voiceEngine"], "typecast")
        self.assertEqual(req["typecastVoiceId"], tc.DEFAULT_VOICE_ID)
        self.assertEqual(req["typecastModel"], "ssfm-v30")
        self.assertEqual(req["typecastTempo"], 0.9)
        self.assertEqual(req["typecastEmotion"], "smart")
        srv = _read("서버.py")
        self.assertIn("def _apply_typecast_voice(", srv)
        self.assertIn("_apply_typecast_voice(s, b)", srv)
        self.assertIn("typecast_mod.tempo(s)", srv)


# ---------------------------------------------------------------- ⑥ 실사 오매칭 보강
class MismatchFilterTest(unittest.TestCase):
    def test_cat_keyboard_words_added_and_penalized(self):
        for w in ("cat", "kitten", "dog", "keyboard", "typing", "laptop", "computer", "고양이", "키보드"):
            self.assertIn(w, cu.MISMATCH_WORDS)
        for tags in ("cat on a sofa", "cute kitten", "keyboard typing hands", "person on laptop computer",
                     "고양이", "키보드 두드리는 사람"):
            self.assertEqual(cu.penalty({"tags": tags}, "elevator shaft"), 3, tags)
        self.assertEqual(cu.penalty({"tags": "elevator shaft cable steel"}, "elevator shaft"), 0)
        # 검색어가 직접 부른 낱말은 허용 (키보드 주제를 다룰 때)
        self.assertEqual(cu.penalty({"tags": "keyboard typing keys"}, "keyboard typing"), 0)

    def test_find_cut_photo_skips_cat_and_keyboard_candidates(self):
        td = tempfile.mkdtemp(prefix="hm2352_mm_")
        self.addCleanup(shutil.rmtree, td, True)
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        cands = [
            {"id": "c1", "url": "https://pix.test/cat.jpg", "title": "cat on sofa",
             "tags": "cat, kitten, sofa", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/1", "width": 1920, "height": 1080},
            {"id": "c2", "url": "https://pix.test/kb.jpg", "title": "hands typing keyboard",
             "tags": "keyboard, typing, laptop, computer", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/2", "width": 1920, "height": 1080},
            {"id": "c3", "url": "https://pix.test/elev.jpg", "title": "elevator shaft cables",
             "tags": "elevator, shaft, cables, steel", "creator": "x", "license": "Pixabay License",
             "source": "pixabay", "page": "https://pix.test/3", "width": 1920, "height": 1080},
        ]
        try:
            rec = health_mod._find_cut_photo(
                ["elevator shaft"], {}, set(), td, "001_01", {}, lambda q, s, limit=12, page=1: list(cands),
                downloader=health_mod.download_photo, match_query="elevator shaft", curio=cu)
        finally:
            health_mod.download_photo = old
        self.assertTrue(rec, "주제 사진을 고르지 못했습니다")
        self.assertEqual(rec.get("id"), "c3")


if __name__ == "__main__":
    unittest.main(verbosity=2)
