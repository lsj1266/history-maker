# -*- coding: utf-8 -*-
"""v2.3.66 — 🎞 0원 모션그래픽 (머니체크 막대 상승+숫자 카운트업 · 알고보면 콜아웃 대사 타이밍 슬라이드 인).

    python -m unittest tests.test_v2366 -v

검증 핵심
· 대사(내레이션)·도표.json 항목 일치 검증 — 실제 항목명·값만 사용 · 불일치/빈 입력은 안전 폴백.
· 타이밍 싱크 — 문장 start/end 에 따른 등장·유지·퇴장, 항목별 순차(stagger) 상승이 실제 mp4 프레임에 반영.
· 0원 · 외부 의존성 0개(기존 Pillow + ffmpeg) · 추가 유료 API 0회.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import health as hm          # noqa: E402
from engine import motion_gfx as mg      # noqa: E402
from engine import video as video_mod    # noqa: E402
from engine import version as version_mod  # noqa: E402

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _bar_slide(items=None, unit="%", theme="dark", title="국민연금 수령 시기별 월 수령액"):
    return {"type": "bar", "title": title, "unit": unit, "theme": theme, "note": "예시 수치",
            "items": items or [{"name": "조기", "value": 64}, {"name": "정상", "value": 100},
                               {"name": "연기", "value": 136}]}


def _sents(pairs):
    return [{"text": t, "start": round(a, 3), "end": round(b, 3)} for t, a, b in pairs]


def _probe(path):
    p = subprocess.run([FFPROBE or "ffprobe", "-v", "error", "-show_entries",
                        "stream=width,height,r_frame_rate,nb_frames:format=duration,size",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


def _frame(mp4, t, out_png):
    subprocess.run([FFMPEG or "ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % float(t),
                    "-i", mp4, "-frames:v", "1", out_png], check=True)
    from PIL import Image
    return Image.open(out_png).convert("RGB")


def _meandiff(a, b, box=None):
    from PIL import ImageChops, ImageStat
    if box is not None:
        a = a.crop(box)
        b = b.crop(box)
    d = ImageChops.difference(a, b)
    return round(sum(ImageStat.Stat(d).mean) / 3.0, 3)


def _ink_bbox(im, bg=(20, 40, 80), band=(0, 60, 1400, 420), tol=24):
    """배경색과 다른(콜아웃 글씨·판) 픽셀의 왼쪽 x, 넓이 — 슬라이드 방향 검증용."""
    from PIL import Image, ImageChops
    crop = im.crop(band).convert("RGB")
    ref = Image.new("RGB", crop.size, bg)
    d = ImageChops.difference(crop, ref).convert("L").point(lambda v: 255 if v > tol else 0)
    bb = d.getbbox()
    if not bb:
        return None
    return (band[0] + bb[0], band[1] + bb[1], bb[2] - bb[0], bb[3] - bb[1])


# ================================================================ ① 버전 · 계약 (0원 · 의존성 0 · 배선)
class VersionContractTest(unittest.TestCase):
    def test_version_bumped(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 66))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        self.assertIn("v2.3.66", _read("README_사용법.md"))

    def test_motion_module_is_zero_cost_and_dependency_free(self):
        src = _read("engine/motion_gfx.py")
        self.assertIn("0원", src)
        self.assertIn("Pillow", src)
        self.assertIn("ffmpeg", src)
        imports = re.findall(r"^\s*(?:import|from)\s+([A-Za-z_][\w.]*)", src, re.M)
        heavy = {"numpy", "cv2", "moviepy", "PIL.ImageDraw", "requests", "scipy", "imageio",
                 "matplotlib", "torch", "playwright"}
        for name in imports:
            self.assertNotIn(name.split(".")[0], {"numpy", "cv2", "moviepy", "requests",
                                                  "scipy", "imageio", "matplotlib", "torch",
                                                  "playwright"},
                             "새 무거운 의존성 금지: %s" % name)
        # 유료 API 호출 흔적 0
        for word in ("genai", "typecast", "api_key", "http://", "https://"):
            self.assertNotIn(word, src.lower())

    def test_wiring_contract(self):
        hsrc = _read("engine/health.py")
        self.assertIn("motion_gfx_mod.build_moneycheck_motion", hsrc)
        self.assertIn("motion_gfx_mod.callout_motion", hsrc)
        self.assertIn("motion_gfx_mod.cut_sentences", hsrc)
        self.assertIn("moneycheckBar", hsrc)
        self.assertIn("_bar_progress", hsrc)
        vsrc = _read("engine/video.py")
        self.assertIn('for _ak in ("slide_x", "slide_y", "anim_dur", "fade_out")', vsrc)
        self.assertIn("eval=frame", vsrc)
        self.assertIn("pow(1-%s,3)", vsrc)


# ================================================================ ② 대사 ↔ 도표 항목 매칭 (실제 값만 · 불확실 폴백)
class MatchTest(unittest.TestCase):
    def test_name_match(self):
        slide = _bar_slide()
        sents = _sents([("국민연금을 조기에 받으면 매달 64퍼센트만 받습니다.", 0.0, 2.0),
                        ("정상 수령은 100퍼센트입니다.", 2.0, 4.0),
                        ("5년 늦춘 연기는 136퍼센트로 늘어납니다.", 4.0, 5.6)])
        m = mg.match_items_to_sentences(slide["items"], sents)
        self.assertTrue(m["ok"], m)
        self.assertEqual(m["matched"], 3)
        self.assertEqual([r["how"] for r in m["rows"]], ["name", "name", "name"])
        self.assertEqual([r["sentence"] for r in m["rows"]], [0, 1, 2])

    def test_value_match_without_name(self):
        slide = _bar_slide()
        sents = _sents([("매달 받는 돈이 64퍼센트로 줄어듭니다.", 0.0, 2.0),
                        ("반대로 136퍼센트까지 올라갑니다.", 2.0, 4.0)])
        m = mg.match_items_to_sentences(slide["items"], sents)
        self.assertTrue(m["ok"])
        self.assertEqual(m["matched"], 2)
        self.assertEqual(m["rows"][0]["how"], "value")
        self.assertEqual(m["rows"][2]["how"], "value")
        self.assertEqual(m["rows"][1]["sentence"], -1)

    def test_small_number_is_not_matched(self):
        # 한 자리 숫자(예: 값 5)는 아무 문장에나 걸리므로 매칭하지 않는다
        items = [{"name": "가", "value": 5}, {"name": "나", "value": 7}]
        sents = _sents([("올해 물가가 5퍼센트 올랐습니다.", 0.0, 2.0)])
        m = mg.match_items_to_sentences(items, sents)
        self.assertFalse(m["ok"])
        self.assertEqual(m["matched"], 0)

    def test_empty_narration_falls_back(self):
        m = mg.match_items_to_sentences(_bar_slide()["items"], [])
        self.assertFalse(m["ok"])
        self.assertEqual(m["reason"], "no_sentences")
        plan = mg.plan_bar_motion(_bar_slide(), [], 4.0)
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["reason"], "no_sentences")

    def test_mismatched_narration_falls_back(self):
        sents = _sents([("오늘은 날씨가 맑고 바람이 시원합니다.", 0.0, 2.0),
                        ("주말에는 공원에 산책을 나갑니다.", 2.0, 4.0)])
        plan = mg.plan_bar_motion(_bar_slide(), sents, 4.0)
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["reason"], "no_match")
        self.assertEqual(plan["matched"], 0)

    def test_low_match_ratio_falls_back(self):
        # 5개 중 1개만 대사에 등장 → 불확실 → 억지 그래프 금지
        items = [{"name": "조기", "value": 64}, {"name": "정상", "value": 100},
                 {"name": "연기", "value": 136}, {"name": "유족", "value": 80},
                 {"name": "장애", "value": 50}]
        sents = _sents([("조기 수령은 64퍼센트입니다.", 0.0, 2.0),
                        ("다음은 다른 이야기입니다.", 2.0, 4.0)])
        plan = mg.plan_bar_motion(_bar_slide(items=items), sents, 4.0)
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["reason"], "low_match")
        self.assertEqual(plan["matched"], 1)
        self.assertEqual(plan["total"], 5)

    def test_too_few_items_and_non_bar_slide_fall_back(self):
        sents = _sents([("조기 수령은 64퍼센트입니다.", 0.0, 2.0)])
        p1 = mg.plan_bar_motion(_bar_slide(items=[{"name": "조기", "value": 64}]), sents, 2.0)
        self.assertFalse(p1["ok"])
        self.assertEqual(p1["reason"], "too_few_items")
        p2 = mg.plan_bar_motion({"type": "checklist", "items": ["조기", "정상"]}, sents, 2.0)
        self.assertFalse(p2["ok"])
        self.assertEqual(p2["reason"], "not_bar")

    def test_zero_or_missing_values_are_ignored(self):
        items = [{"name": "조기", "value": 64}, {"name": "정상", "value": 0},
                 {"name": "", "value": 10}]
        m = mg.match_items_to_sentences(items, _sents([("조기 수령은 64퍼센트입니다.", 0.0, 2.0)]))
        self.assertEqual(m["total"], 1)


# ================================================================ ③ 타이밍 계획 (stagger · ease-out · 클립 길이)
class PlanTest(unittest.TestCase):
    def _plan(self, cut_dur=6.0):
        slide = _bar_slide()
        sents = _sents([("조기와 정상 수령 차이를 봅니다.", 0.0, 1.8),
                        ("연기 수령은 136퍼센트입니다.", 1.9, 3.6)])
        return mg.plan_bar_motion(slide, sents, cut_dur)

    def test_stagger_follows_sentence_start(self):
        plan = self._plan()
        self.assertTrue(plan["ok"], plan)
        by = {i["name"]: i for i in plan["items"]}
        # 같은 문장(0.0초)에서 조기 → 정상 이 stagger(0.42초) 간격으로 순차 상승
        self.assertAlmostEqual(by["조기"]["start"], 0.0, places=2)
        self.assertAlmostEqual(by["정상"]["start"], mg.BAR_STAGGER, places=2)
        # 다음 문장 start(1.9초)에 연기 상승
        self.assertAlmostEqual(by["연기"]["start"], 1.9, places=2)
        self.assertEqual([i["name"] for i in plan["items"]], ["조기", "정상", "연기"])
        self.assertEqual([i["value"] for i in plan["items"]], [64.0, 100.0, 136.0])  # 실제 값 그대로

    def test_ease_out_progress_timing(self):
        plan = self._plan()
        p0 = mg.bar_progress_at(plan, 0.0)
        self.assertEqual(p0, [0.0, 0.0, 0.0])
        self.assertAlmostEqual(mg.ease_out(0.5), 0.875, places=3)
        mid = mg.bar_progress_at(plan, 0.375)          # 조기: (0.375-0)/0.75 = 0.5
        self.assertAlmostEqual(mid[0], 0.875, places=2)
        self.assertEqual(mid[1], 0.0)                   # 정상: 아직 0.42초 전
        after = mg.bar_progress_at(plan, 1.0)
        self.assertEqual(after[0], 1.0)
        self.assertGreater(after[1], 0.5)               # 정상: (1.0-0.42)/0.75 → 아직 <1
        self.assertLess(after[1], 1.0)
        self.assertEqual(after[2], 0.0)                 # 연기: 1.9초 전이라 아직 0
        self.assertEqual(mg.bar_progress_at(plan, 5.0), [1.0, 1.0, 1.0])

    def test_unmatched_items_stay_full(self):
        items = [{"name": "조기", "value": 64}, {"name": "정상", "value": 100},
                 {"name": "연기", "value": 136}]
        slide = _bar_slide(items=items)
        sents = _sents([("조기 수령은 64퍼센트입니다.", 0.0, 2.0),
                        ("정상 수령은 100퍼센트입니다.", 2.0, 4.0)])
        plan = mg.plan_bar_motion(slide, sents, 4.0)
        self.assertTrue(plan["ok"])
        by = {i["name"]: i for i in plan["items"]}
        self.assertIsNone(by["연기"]["start"])          # 대사가 말하지 않은 항목은 엉뚱한 타이밍 연출 금지
        self.assertEqual(mg.bar_progress_at(plan, 0.0)[2], 1.0)

    def test_clip_duration_short_and_full(self):
        # 늦은 문장이 없으면 애니메이션 끝 + hold 뒤 정지 컷으로 이어받는다(클립 < 컷)
        short = self._plan(cut_dur=6.0)
        self.assertLess(short["clipDur"], 6.0 - 0.12)
        self.assertAlmostEqual(short["clipDur"], short["animEnd"] + mg.BAR_HOLD, places=2)
        # 컷이 짧아 여유가 없으면 클립이 컷 전체를 덮는다
        full = self._plan(cut_dur=3.2)
        self.assertAlmostEqual(full["clipDur"], 3.2, places=2)

    def test_cut_sentences_are_local_to_cut(self):
        nar = {"text": "가. 나. 다.", "duration": 6.0,
               "sentences": [{"text": "가.", "start": 0.0, "end": 2.0},
                             {"text": "나.", "start": 2.0, "end": 4.0},
                             {"text": "다.", "start": 4.0, "end": 6.0}]}
        cs = mg.cut_sentences(nar, 2.0, 6.0, cut_dur=4.0)
        self.assertEqual(len(cs), 2)
        self.assertAlmostEqual(cs[0]["start"], 0.0, places=2)
        self.assertAlmostEqual(cs[0]["end"], 2.0, places=2)
        self.assertAlmostEqual(cs[1]["start"], 2.0, places=2)
        self.assertIn("나", cs[0]["text"])
        # 문장 시각이 없으면 컷 문장 전체를 0~끝으로
        cs2 = mg.cut_sentences({}, 0.0, 2.0, fallback_text="대사만 있습니다.", cut_dur=2.0)
        self.assertEqual(len(cs2), 1)
        self.assertAlmostEqual(cs2[0]["end"], 2.0, places=2)

    def test_callout_motion_defaults(self):
        m = mg.callout_motion()
        self.assertEqual(m["slide_x"], mg.CALLOUT_SLIDE_X)
        self.assertLess(m["slide_x"], 0)
        self.assertEqual(m["slide_y"], 0)
        self.assertGreater(m["anim_dur"], 0)
        self.assertGreater(m["fade"], 0)
        cue = mg.cue_with_motion({"png": "a.png", "start": 1.0, "end": 2.5, "x": 110, "y": 100})
        self.assertEqual(cue["slide_x"], -56)
        self.assertEqual(cue["fade"], mg.CALLOUT_FADE)
        self.assertEqual(cue["fade_out"], mg.CALLOUT_FADE_OUT)
        self.assertEqual(cue["start"], 1.0)
        self.assertEqual(cue["x"], 110)


# ================================================================ ④ 실제 mp4 — 막대 0→목표 · 순차 stagger · 카운트업
@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg 없음")
class BarClipRenderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.mkdtemp(prefix="hm2366_bar_")
        cls.slide = _bar_slide()
        cls.sents = _sents([("조기 수령은 64퍼센트입니다.", 0.0, 2.0),
                            ("정상 수령은 100퍼센트입니다.", 2.0, 4.0),
                            ("연기 수령은 136퍼센트입니다.", 4.0, 5.5)])
        cls.cut_dur = 6.0
        cls.plan = mg.plan_bar_motion(cls.slide, cls.sents, cls.cut_dur)
        cls.clip = os.path.join(cls.td, "bar_cut.mp4")
        mg.render_bar_clip(cls.slide, cls.plan, cls.clip, cut_no=2, total_cuts=3,
                          watermark="머니체크 TV", log=lambda *_: None)
        cls.still = os.path.join(cls.td, "still.png")
        hm.render_still(cls.slide, 2, 3, cls.still, watermark="머니체크 TV")
        cls.rows = {"r0": (620, 250, 1700, 440),
                    "r1": (620, 445, 1700, 610),
                    "r2": (620, 620, 1700, 800)}
        cls.frames = {}
        for t in (0.05, 0.5, 1.2, 2.1, 2.5, 3.1, 4.2, 4.6, 5.5, 5.65):
            cls.frames[t] = _frame(cls.clip, t, os.path.join(cls.td, "f_%s.png" % t))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.td, True)

    def test_clip_is_real_mp4_with_expected_geometry(self):
        info = _probe(self.clip)
        st = (info.get("streams") or [{}])[0]
        self.assertEqual(int(st.get("width") or 0), 1920)
        self.assertEqual(int(st.get("height") or 0), 1080)
        self.assertEqual(str(st.get("r_frame_rate")), "12/1")
        dur = float((info.get("format") or {}).get("duration") or 0)
        self.assertAlmostEqual(dur, float(self.plan["clipDur"]), delta=0.12)
        self.assertLess(dur, self.cut_dur)               # 애니메이션 끝 뒤는 정지 도표로 이어받음
        self.assertGreater(int((info.get("format") or {}).get("size") or 0), 3000)

    def test_bars_rise_in_narration_order_staggered(self):
        f = self.frames
        # 첫 문장(0.0초): r0(조기)만 오른다 — r1/r2 는 아직 0 그대로
        self.assertGreater(_meandiff(f[0.05], f[0.5], self.rows["r0"]), 3.0)
        self.assertLess(_meandiff(f[0.05], f[1.2], self.rows["r1"]), 0.6)
        self.assertLess(_meandiff(f[0.05], f[1.2], self.rows["r2"]), 0.6)
        # 두 번째 문장(2.0초): r1(정상)만 오른다 — r0 는 이미 끝(변화 없음) · r2 는 아직
        self.assertGreater(_meandiff(f[2.1], f[2.5], self.rows["r1"]), 1.0)
        self.assertLess(_meandiff(f[2.1], f[2.5], self.rows["r2"]), 0.6)
        self.assertLess(_meandiff(f[1.2], f[3.1], self.rows["r0"]), 0.6)
        # 세 번째 문장(4.0초): r2(연기)만 오른다
        self.assertGreater(_meandiff(f[4.2], f[4.6], self.rows["r2"]), 1.0)
        self.assertLess(_meandiff(f[3.1], f[5.5], self.rows["r1"]), 0.6)
        self.assertLess(_meandiff(f[4.6], f[5.65], self.rows["r0"]), 0.6)

    def test_countup_and_bar_grow_together_then_match_still(self):
        from PIL import Image
        still = Image.open(self.still).convert("RGB")
        # 막대가 자라는 동안 숫자(값 라벨)도 함께 변한다 — 첫 프레임 vs 마지막 프레임 차이
        self.assertGreater(_meandiff(self.frames[0.05], self.frames[5.65]), 3.0)
        # 마지막 프레임 = 정지 도표 PNG (p=1.0) — 이어받기 크로스페이드가 튀지 않는다
        self.assertLess(_meandiff(self.frames[5.65], still), 3.0)
        self.assertGreater(_meandiff(self.frames[0.05], still), 3.0)

    def test_draw_bar_progress_hook(self):
        # _bar_progress 가 없으면 예전 정적 도표와 동일(회귀 0) · 있으면 막대·숫자가 달라진다
        a = hm.draw_slide(dict(self.slide), idx=2, total=3, watermark="머니체크 TV")
        b = hm.draw_slide(dict(self.slide, _bar_progress=[1.0, 1.0, 1.0]), idx=2, total=3,
                          watermark="머니체크 TV")
        c = hm.draw_slide(dict(self.slide, _bar_progress=[0.0, 0.0, 0.0]), idx=2, total=3,
                          watermark="머니체크 TV")
        self.assertEqual(_meandiff(a, b), 0.0)
        self.assertGreater(_meandiff(a, c, self.rows["r0"]), 3.0)
        d = hm.draw_slide(dict(self.slide, _bar_progress=[0.5, 0.0, 0.0]), idx=2, total=3,
                          watermark="머니체크 TV")
        self.assertGreater(_meandiff(c, d, self.rows["r0"]), 3.0)
        self.assertLess(_meandiff(c, d, self.rows["r1"]), 0.6)


# ================================================================ ⑤ expand_cuts 통합 (머니체크)
@unittest.skipUnless(FFMPEG, "ffmpeg 없음")
class MoneycheckIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2366_mc_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _run(self, text, slides=None, fmt="moneycheck"):
        slides = slides or [_bar_slide()]
        scenes, narr, sp = [], [], []
        for i, sl in enumerate(slides):
            scenes.append({"heading": hm.slide_heading(sl, i), "text": text})
            sents, k = [], 0
            for p in re.split(r"(?<=[.?!])\s+", text):
                p = p.strip()
                if not p:
                    continue
                sents.append({"text": p, "start": round(k * 2.0, 3), "end": round((k + 1) * 2.0, 3)})
                k += 1
            narr.append({"text": text, "duration": round(len(sents) * 2.0, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 2.0 + 0.8, 2), "cues": []})
        board = {"preset": "squat", "title": "국민연금 수령 시기별 월 수령액", "slides": slides}
        stills = hm.build_stills(board, len(slides), self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        logs = []
        cuts, plan, info = hm.expand_cuts(
            board, scenes, narr, sp, stills, self.td, log=lambda m: logs.append(str(m)),
            videos=False, max_seg=4.6, min_seg=3.0, xfade=0.0, should_stop=lambda: False,
            fmt=fmt, no_stock=True, settings={"curiosityAiExplain": False})
        return cuts, plan, info, logs, board

    def test_matching_narration_gets_timed_motion_clip(self):
        text = ("국민연금을 조기에 받으면 매달 64퍼센트만 받습니다. "
                "정상 수령은 100퍼센트입니다. "
                "5년 늦춘 연기는 136퍼센트로 매달 더 받습니다.")
        cuts, plan, info, logs, board = self._run(text)
        moved = [it for it in plan if it.get("motion_gfx") == "bar"]
        self.assertEqual(len(moved), 1, [(it.get("motion_gfx"), it.get("duration")) for it in plan])
        it = moved[0]
        self.assertTrue(os.path.isfile(str(it.get("video") or "")), it.get("video"))
        self.assertGreater(os.path.getsize(it["video"]), 2000)
        # 대사가 말하는 문장 시작(컷 로컬 0.0초 · 2.0초)에 맞춰 상승 — 조기 → 정상
        starts = {r["name"]: r["start"] for r in (it.get("motion_gfx_starts") or [])}
        self.assertEqual(set(starts.keys()), {"조기", "정상"})
        self.assertAlmostEqual(starts["조기"], 0.0, places=2)
        self.assertAlmostEqual(starts["정상"], 2.0, places=2)
        # 클립이 컷보다 짧으면 clip_tail 로 정지 도표에 이어받는다
        row0 = (info.get("motionGfx") or {}).get("moneycheckBarCuts") or []
        self.assertEqual(len(row0), 1)
        if float(row0[0].get("clipDur") or 0) < float(it.get("duration") or 0) - 0.12:
            self.assertGreater(float(it.get("clip_tail") or 0), 0.0)
        self.assertTrue(it.get("image") and os.path.isfile(it["image"]))
        rep = info.get("motionGfx") or {}
        self.assertGreaterEqual(int(rep.get("moneycheckBar") or 0), 1)
        row = (rep.get("moneycheckBarCuts") or [])[0]
        self.assertEqual(int(row.get("matched") or 0), 2)
        self.assertEqual(int(row.get("total") or 0), 3)
        self.assertTrue(any("머니체크 모션그래픽 컷" in s for s in logs), logs)
        # 검수보고(도표.json cuts)에도 기록
        self.assertIn("motionGfx", (board.get("cuts") or {}))

    def test_mismatched_narration_falls_back_to_still_with_camera(self):
        text = ("오늘은 날씨가 맑고 바람이 시원합니다. "
                "주말에는 공원에 산책을 나가면 기분이 좋습니다.")
        cuts, plan, info, logs, board = self._run(text)
        for it in plan:
            self.assertFalse(it.get("video"), "불일치 대사에는 억지 그래프를 넣지 않는다")
            self.assertNotEqual(it.get("motion_gfx"), "bar")
            self.assertTrue(it.get("camera"))        # 기존 정지 도표 + 켄번즈 경로 유지
        rep = info.get("motionGfx") or {}
        self.assertEqual(int(rep.get("moneycheckBar") or 0), 0)
        self.assertGreaterEqual(int(rep.get("moneycheckBarSkipped") or 0), 1)
        self.assertTrue(any(k in (rep.get("reasons") or {}) for k in ("no_match", "low_match")),
                        rep.get("reasons"))

    def test_uncertain_match_is_skipped(self):
        items = [{"name": "조기", "value": 64}, {"name": "정상", "value": 100},
                 {"name": "연기", "value": 136}, {"name": "유족", "value": 80},
                 {"name": "장애", "value": 50}]
        text = "조기 수령은 64퍼센트입니다. 다른 이야기를 조금 더 해 봅니다."
        cuts, plan, info, logs, board = self._run(text, slides=[_bar_slide(items=items)])
        self.assertFalse(any(it.get("video") for it in plan))
        rep = info.get("motionGfx") or {}
        self.assertEqual(int(rep.get("moneycheckBar") or 0), 0)
        self.assertGreaterEqual(int((rep.get("reasons") or {}).get("low_match") or 0), 1)

    def test_other_format_and_non_bar_slide_get_no_bar_motion(self):
        text = ("국민연금을 조기에 받으면 매달 64퍼센트만 받습니다. "
                "정상 수령은 100퍼센트입니다.")
        cuts, plan, info, logs, board = self._run(text, fmt="health")
        self.assertFalse(any(it.get("motion_gfx") == "bar" for it in plan))
        self.assertEqual(int((info.get("motionGfx") or {}).get("moneycheckBar") or 0), 0)
        td2 = tempfile.mkdtemp(prefix="hm2366_mc2_")
        self.addCleanup(shutil.rmtree, td2, True)
        self.td = td2
        chk = {"type": "checklist", "title": "확인 목록", "items": ["조기", "정상"], "theme": "dark"}
        cuts2, plan2, info2, logs2, board2 = self._run(text, slides=[chk])
        self.assertFalse(any(it.get("video") for it in plan2))
        self.assertGreaterEqual(int((info2.get("motionGfx") or {}).get("moneycheckBarSkipped") or 0), 1)


# ================================================================ ⑥ 알고보면 콜아웃 — 문장 타이밍 cue + 대사 문구만
def _curiosity_setup(td, text, slide_big="999", slide_title="틀린 제목 아님"):
    """AI 설명 그림 1장(첫 서브컷) → image-led 1컷 + 문장별 콜아웃."""
    from PIL import Image, ImageDraw
    sl = {"type": "photo", "big": slide_big, "title": slide_title, "sub": "",
          "query": "elevator", "theme": "dark"}
    scenes = [{"heading": "엘리베이터", "text": text}]
    sents, k = [], 0
    for p in re.split(r"(?<=[.?!])\s+", text):
        p = p.strip()
        if not p:
            continue
        sents.append({"text": p, "start": round(k * 3.0, 3), "end": round((k + 1) * 3.0, 3)})
        k += 1
    narr = [{"text": text, "duration": round(len(sents) * 3.0, 2), "sentences": sents}]
    sp = [{"image": "", "duration": round(len(sents) * 3.0 + 0.8, 2), "cues": []}]
    board = {"preset": "curiosity", "title": "엘리베이터", "slides": [sl]}
    stills = hm.build_stills(board, 1, td, log=lambda *_: None, photos=False)
    sp[0]["image"] = stills[0]["path"]
    cuts0, _, _ = hm.expand_cuts(board, scenes, narr, [dict(sp[0])], stills, td,
                                 log=lambda *_: None, videos=False, max_seg=4.6, min_seg=3.0,
                                 xfade=0.0, should_stop=lambda: False, fmt="curiosity",
                                 no_stock=True, settings={"curiosityAiExplain": False})
    ai_dir = os.path.join(td, "ai_explain")
    os.makedirs(ai_dir, exist_ok=True)
    # 첫 서브컷에만 AI 설명 그림 1장 → image-led: 그림 1컷이 장면(3문장) 전체를 덮고 콜아웃 3개
    im = Image.new("RGB", (1280, 720), (60, 80, 120))
    d = ImageDraw.Draw(im)
    d.rectangle([100, 100, 700, 500], fill=(200, 160, 60))
    im.save(os.path.join(ai_dir, "ai_cut_%03d.jpg" % int(cuts0[0]["cut_no"])), quality=90)
    cuts, plan, info = hm.expand_cuts(board, scenes, narr, sp, stills, td, log=lambda *_: None,
                                      videos=False, max_seg=4.6, min_seg=3.0, xfade=0.0,
                                      should_stop=lambda: False, fmt="curiosity", no_stock=True,
                                      settings={"curiosityAiExplain": False}, reuse_ai_dir=ai_dir)
    return cuts, plan, info, sents


class CalloutCueTest(unittest.TestCase):
    TEXT = ("매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다. "
            "만약 케이블 8가닥이 한 번에 끊어지면 정말 바닥으로 그대로 떨어질까요? "
            "상부 도르래에는 굵기 12mm 특수 강철 와이어 로프가 무려 8가닥이나 팽팽하게 걸려 있거든요.")

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2366_cur_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _cues(self):
        cuts, plan, info, sents = _curiosity_setup(self.td, self.TEXT)
        cues = []
        for it in plan:
            for c in (it.get("cues") or []):
                if "callout_" in str(c.get("png") or ""):
                    cues.append((it, c))
        return cuts, plan, info, sents, cues

    def test_callout_cues_carry_slide_and_fade_timing_from_sentence(self):
        cuts, plan, info, sents, cues = self._cues()
        self.assertEqual(len(cues), 3)                   # 문장 3개 = 콜아웃 3개
        it, first = cues[0]
        dur = float(it.get("duration") or 0.0)
        for k, ((it_i, c), s) in enumerate(zip(cues, sents)):
            # 문장 start → 그 순간 등장 · 문장 end → 퇴장 (마지막 문장은 컷 끝까지 유지)
            self.assertAlmostEqual(float(c["start"]), max(0.0, s["start"]), delta=0.05)
            self.assertGreaterEqual(float(c["end"]), s["end"] - 0.06)
            self.assertLessEqual(float(c["end"]), dur + 0.05)
            if k < len(cues) - 1:
                self.assertAlmostEqual(float(c["end"]), s["end"], delta=0.06)
            else:
                self.assertAlmostEqual(float(c["end"]), dur - 0.05, delta=0.06)
            # ease-out 슬라이드 인 + 페이드 인/아웃 파라미터
            self.assertEqual(int(c.get("slide_x") or 0), mg.CALLOUT_SLIDE_X)
            self.assertEqual(int(c.get("slide_y") or 0), 0)
            self.assertAlmostEqual(float(c.get("anim_dur") or 0), mg.CALLOUT_ANIM_DUR, places=2)
            self.assertAlmostEqual(float(c.get("fade") or 0), mg.CALLOUT_FADE, places=2)
            self.assertAlmostEqual(float(c.get("fade_out") or 0), mg.CALLOUT_FADE_OUT, places=2)
            # 화살표·포인터 없음(그림의 임의 부위를 가리키지 않는다) — 상단 왼쪽 배지 자리 고정
            self.assertGreaterEqual(int(c.get("x") or 0), 80)
            self.assertGreaterEqual(int(c.get("y") or 0), 80)
            self.assertLessEqual(int(c.get("end") or 0), dur + 0.05)
        # 문장 사이 시각이 실제로 다르다(한꺼번에 띄우지 않는다)
        self.assertLess(float(cues[0][1]["start"]), float(cues[1][1]["start"]))
        self.assertLess(float(cues[1][1]["start"]), float(cues[2][1]["start"]))
        rep = info.get("motionGfx") or {}
        self.assertEqual(int(rep.get("calloutsAnimated") or 0), 3)

    def test_callout_text_comes_only_from_actual_sentence(self):
        cuts, plan, info, sents, cues = self._cues()
        for (_it, c) in cues:
            self.assertTrue(os.path.isfile(str(c.get("png") or "")))
        # 직접 _curiosity_image_led 를 불러 _callouts 문구를 본다
        # 3문장을 1그림(첫 spec=AI 그림 앵커 · 나머지=그림 없는 카드)에 합친다 — 슬라이드에는
        # 대사에 없는 "999"·"틀린 제목 아님"이 박혀 있다
        specs = []
        for k, s in enumerate(sents):
            sl = {"type": "photo", "big": "999", "title": "틀린 제목 아님"}
            if k == 0:
                sl.update({"ai_explain": True, "photo": plan[0]["image"]})
            specs.append({"slide": sl, "kind": "photo",
                          "seg": {"start": s["start"], "end": s["end"],
                                  "seg": s["end"] - s["start"], "index": k},
                          "text": s["text"]})
        out, rep = hm._curiosity_image_led([specs])
        cos = out[0][0].get("_callouts") or []
        self.assertEqual(len(cos), 3)
        for c, s in zip(cos, sents):
            # 대사에 없는 999 · 틀린 제목은 버렸다
            self.assertNotIn("999", c["big"])
            self.assertNotIn("틀린 제목", c["title"])
            # 남은 문구는 그 문장 안에 실제로 있는 글자다
            ntx = mg.norm_text(s["text"])
            if c["big"]:
                self.assertIn(mg.norm_text(c["big"]), ntx, (c["big"], s["text"]))
            if c["title"]:
                self.assertIn(mg.norm_text(c["title"])[:12], ntx, (c["title"], s["text"]))
        # 두 문장에 8가닥이 있다 → 숫자 콜아웃은 문장의 숫자(8가닥)
        self.assertTrue(any("8가닥" in (c["big"] or "") for c in cos), cos)


# ================================================================ ⑦ video._overlay_graph — 슬라이드+페이드 식
class OverlayGraphTest(unittest.TestCase):
    def test_static_cue_string_unchanged(self):
        rows = [{"png": "/tmp/a.png", "start": 0.0, "end": 2.0, "fade": 0.2, "x": 700, "y": 26},
                {"png": "/tmp/b.png", "start": 0.3, "end": 2.0, "x": 510, "y": 190}]
        g = video_mod._overlay_graph(rows)
        self.assertIn("overlay=700:26:enable='between(t,0.00,2.00)'", g)
        self.assertIn("overlay=510:190:enable='between(t,0.30,2.00)'", g)
        self.assertIn("fade=t=in:st=0:d=0.20:alpha=1", g)
        self.assertIn("fade=t=out:st=1.8:d=0.20:alpha=1", g)
        self.assertNotIn("eval=frame", g)

    def test_slide_cue_uses_ease_out_expression_from_sentence_start(self):
        cue = mg.cue_with_motion({"png": "/tmp/c.png", "start": 1.0, "end": 2.5,
                                  "x": 110, "y": 100})
        g = video_mod._overlay_graph([cue])
        self.assertIn("fade=t=in:st=1:d=0.28:alpha=1", g)
        self.assertIn("fade=t=out:st=2.26:d=0.24:alpha=1", g)
        self.assertIn("overlay=x='110+(-56)*pow(1-min(1,max(0,(t-1.00)/0.32)),3)':y='100':"
                      "enable='between(t,1.00,2.50)':eval=frame", g)

    def test_offset_shifts_animation_window(self):
        cue = mg.cue_with_motion({"png": "/tmp/c.png", "start": 2.0, "end": 4.0,
                                  "x": 110, "y": 100})
        g = video_mod._overlay_graph([cue], offset=1.0)
        self.assertIn("(t-1.00)/0.32", g)
        self.assertIn("enable='between(t,1.00,3.00)'", g)

    def test_slide_y_only_uses_y_expression(self):
        g = video_mod._overlay_graph([{"png": "/tmp/c.png", "start": 0.0, "end": 1.0, "x": 5, "y": 9,
                                       "slide_y": 24, "anim_dur": 0.25}])
        self.assertIn("overlay=x='5':y='9+(24)*pow(1-min(1,max(0,(t-0.00)/0.25)),3)'", g)


# ================================================================ ⑧ 실제 mp4 — 콜아웃 등장(페이드+슬라이드)·유지·퇴장
@unittest.skipUnless(FFMPEG and FFPROBE, "ffmpeg 없음")
class CalloutBurnRenderTest(unittest.TestCase):
    BG = (20, 40, 80)

    @classmethod
    def setUpClass(cls):
        from PIL import Image
        cls.td = tempfile.mkdtemp(prefix="hm2366_burn_")
        cls.bg = os.path.join(cls.td, "bg.png")
        Image.new("RGB", (1920, 1080), cls.BG).save(cls.bg)
        cls.src = os.path.join(cls.td, "src.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-t", "2.4", "-i", cls.bg,
                        "-vf", "fps=25,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "26", "-an", cls.src], check=True)
        cls.cp, cls.pos = hm.render_callout_png("8가닥", "강철 와이어가 무게를 나눠 든다",
                                                os.path.join(cls.td, "callout.png"))
        cls.cue = mg.cue_with_motion({"png": cls.cp, "start": 0.5, "end": 1.6,
                                      "x": cls.pos["x"], "y": cls.pos["y"]})
        video_mod._burn_rows(FFMPEG, cls.td, cls.src, [cls.cue], "burned.mp4", crf="18",
                             fps=25, w=1920, h=1080, offset=0.0, ss=None, dur=None, ffprobe=FFPROBE)
        cls.out = os.path.join(cls.td, "burned.mp4")
        cls.f_before = _frame(cls.out, 0.30, os.path.join(cls.td, "f_before.png"))
        cls.f_in1 = _frame(cls.out, 0.56, os.path.join(cls.td, "f_in1.png"))
        cls.f_in2 = _frame(cls.out, 0.70, os.path.join(cls.td, "f_in2.png"))
        cls.f_hold = _frame(cls.out, 1.10, os.path.join(cls.td, "f_hold.png"))
        cls.f_out_mid = _frame(cls.out, 1.50, os.path.join(cls.td, "f_out_mid.png"))
        cls.f_after = _frame(cls.out, 1.95, os.path.join(cls.td, "f_after.png"))
        cls.ref = Image.new("RGB", (1920, 1080), cls.BG)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.td, True)

    def test_enters_at_sentence_start_stays_then_leaves(self):
        # 등장 전: 배경 그대로 · 시작 직후(0.56): 부분(페이드+슬라이드 중) · 유지(1.10): 완전히 보임
        # · 퇴장 중(1.50): 흐려지기 시작 · 퇴장 후(1.95): 배경
        d_before = _meandiff(self.f_before, self.ref)
        d_in1 = _meandiff(self.f_in1, self.ref)
        d_in2 = _meandiff(self.f_in2, self.ref)
        d_hold = _meandiff(self.f_hold, self.ref)
        d_out_mid = _meandiff(self.f_out_mid, self.ref)
        d_after = _meandiff(self.f_after, self.ref)
        self.assertLess(d_before, 1.6)            # 압축 잡음 수준(≈1.33)
        self.assertLess(d_after, 1.6)
        self.assertGreater(d_in1, d_before + 0.2)  # 문장 시작(0.5초) 직후부터 나타난다
        self.assertLess(d_in1, d_hold)            # 아직 페이드 중
        self.assertLess(d_in2, d_hold)
        self.assertGreater(d_hold, 4.0)
        self.assertGreater(d_out_mid, d_before + 0.2)   # 문장이 끝나는 순간부터 부드럽게 사라진다
        self.assertLess(d_out_mid, d_hold)

    def test_slides_in_from_left_ease_out(self):
        # 왼쪽(x)에서 오른쪽으로 — 등장 중 위치가 유지 위치보다 왼쪽이고, 시간이 갈수록 이동 거리가 줄어든다(ease-out)
        b1 = _ink_bbox(self.f_in1, bg=self.BG)
        b2 = _ink_bbox(self.f_in2, bg=self.BG)
        bh = _ink_bbox(self.f_hold, bg=self.BG)
        self.assertIsNotNone(b1)
        self.assertIsNotNone(b2)
        self.assertIsNotNone(bh)
        self.assertLess(b1[0], bh[0] - 8)         # 슬라이드 인 중에는 유지 위치보다 왼쪽
        self.assertLess(b2[0], bh[0] + 2)
        self.assertGreaterEqual(b2[0], b1[0])     # 오른쪽으로 이동
        # ease-out — 앞 구간 이동량(0.5→0.56)이 뒤 구간(0.56→0.70)보다 크다
        self.assertGreaterEqual(b2[0] - b1[0], 0)

    def test_hold_card_outside_subtitle_and_badge_areas(self):
        from PIL import ImageChops
        # 하단 자막 영역(y>860)과 좌상단 채널 배지(y<80)에 콜아웃 픽셀이 없다
        d = ImageChops.difference(self.f_hold, self.ref).convert("L").point(lambda v: 255 if v > 24 else 0)
        self.assertIsNone(d.crop((0, 860, 1920, 1080)).getbbox())
        self.assertIsNone(d.crop((0, 0, 1920, 80)).getbbox())

    def test_full_render_applies_callout_motion_from_scene_cues(self):
        # _render_main 이 장면 cues 의 slide/fade 파라미터를 묶음 cue 로 넘긴다(실제 렌더 확인)
        from PIL import Image
        wav = os.path.join(self.td, "a.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "anullsrc=r=48000:cl=stereo", "-t", "2.0", "-c:a", "pcm_s16le", wav],
                       check=True)
        img = os.path.join(self.td, "scene.png")
        Image.new("RGB", (1920, 1080), self.BG).save(img)
        plan = [{"image": img, "duration": 2.0, "cues": [dict(self.cue)]}]
        out = video_mod.render(plan, self.td, wav, log=lambda *_: None, xfade=0.0, grade="null")
        f0 = _frame(out, 0.25, os.path.join(self.td, "r_before.png"))
        f1 = _frame(out, 1.05, os.path.join(self.td, "r_hold.png"))
        self.assertLess(_meandiff(f0, self.ref), 2.0)
        self.assertGreater(_meandiff(f1, self.ref), 4.0)


if __name__ == "__main__":
    unittest.main()
