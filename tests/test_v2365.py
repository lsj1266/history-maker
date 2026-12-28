# -*- coding: utf-8 -*-
"""v2.3.65 — 🏙 장면 그림 우선(고밀도) + 무료 Wan 2.2 움직임 + 지각 해시(dHash/aHash)
+ 자기 댓글 답글 금지 + 🎤 보이스 비교 샘플(voice_sample) + Qwen3-TTS 어댑터 + 머니체크 정지화면 금지.

    python -m unittest tests.test_v2365 -v
"""
import hashlib
import importlib.util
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

from engine import comment_reply as cr        # noqa: E402
from engine import curiosity as cu            # noqa: E402
from engine import health as hm               # noqa: E402
from engine import hfvideo as hv              # noqa: E402
from engine import pace as pace_mod           # noqa: E402
from engine import quality_guard as qg        # noqa: E402
from engine import qwen3_tts as q3            # noqa: E402
from engine import reassemble as ras          # noqa: E402
from engine import remote_cmd as rc           # noqa: E402
from engine import share as share_mod         # noqa: E402
from engine import video as video_mod         # noqa: E402
from engine import voice_sample as vs         # noqa: E402
from engine import version as version_mod     # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
GOOD_TEXT = (
    "매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다. "
    "만약 케이블 8가닥이 한 번에 끊어지면 정말 바닥으로 그대로 떨어질까요? "
    "상부 도르래에는 굵기 12mm 특수 강철 와이어 로프가 무려 8가닥이나 팽팽하게 걸려 있거든요."
)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2365", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _pattern_image(path, seed=0, w=320, h=180):
    """비단색(패턴 있는) 시험 그림 — 지각 해시가 의미를 갖도록."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (238, 240, 244))
    d = ImageDraw.Draw(im)
    for k in range(7):
        x0 = (seed * 37 + k * 53) % (w - 40)
        y0 = (seed * 19 + k * 29) % (h - 30)
        col = ((60 + seed * 31 + k * 41) % 255, (90 + k * 23) % 255, (140 + seed * 17) % 255)
        d.rectangle([x0, y0, x0 + 70, y0 + 46], fill=col, outline=(20, 24, 32), width=3)
    d.ellipse([w - 90 - seed * 3, 12 + seed * 5, w - 20, 80 + seed * 5],
              fill=((200 + seed * 13) % 255, 170, 60), outline=(20, 20, 20), width=2)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, "JPEG", quality=92)
    return path


def _flat(path, w=320, h=180, luma=170):
    from PIL import Image
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)
    return path


def _board_and_scenes(n=4, sentences=None, title=TITLE):
    tp = cu.templates(title)
    text = GOOD_TEXT if sentences is None else sentences
    slides, scenes, narr, sp_plan = [], [], [], []
    for i in range(n):
        s = dict(tp[i % len(tp)])
        s["theme"] = "ivory" if i % 2 == 0 else "dark"
        slides.append(s)
        scenes.append({"heading": hm.slide_heading(s, i), "text": text})
        sents, k = [], 0
        for p in re.split(r"(?<=[.?!])\s+", text):
            p = p.strip()
            if not p:
                continue
            if not p.endswith((".", "?", "!")):
                p += "."
            sents.append({"text": p, "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
            k += 1
        narr.append({"text": text, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
        sp_plan.append({"image": "", "duration": round(len(sents) * 3.1 + 0.8, 2),
                        "cues": [{"png": "/x/sub.png", "start": 0.1, "end": 2.9, "x": 10, "y": 900}]})
    board = {"preset": "curiosity", "title": title, "slides": slides}
    return board, scenes, narr, sp_plan


class _Boom(object):
    def __init__(self):
        self.calls = 0

    def __call__(self, *a, **k):
        self.calls += 1
        raise AssertionError("무료 스톡 0% / 재사용 모드인데 외부 호출이 일어났습니다")


# ================================================================ ① 버전 · 계약
class VersionTest(unittest.TestCase):
    def test_version_bumped(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 65))
        v = json.loads(_read("version.json"))
        self.assertEqual(v.get("version"), version_mod.VERSION)
        self.assertIn(version_mod.VERSION, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("v2.3.65", readme)
        self.assertIn("## v2.3.65 자세히", readme)

    def test_contract_lines(self):
        hm_src = _read("engine/health.py")
        for line in ("def _curiosity_image_led(", "def render_callout_png(", "_callouts",
                     "장면 그림 우선", "ai_camera_for"):
            self.assertIn(line, hm_src, line)
        hv_src = _read("engine/hfvideo.py")
        for line in ("locked geometry", "no camera pan", "def motion_summary(",
                     "attempted", "succeeded", "seconds", "MOTION_PROMPT_CUTAWAY"):
            self.assertIn(line, hv_src, line)
        qg_src = _read("engine/quality_guard.py")
        for line in ("def perceptual_info(", "def perceptual_same(", "PERCEPTUAL_DHASH_MAX",
                     "PERCEPTUAL_AHASH_MAX", "perceptualDuplicateCount"):
            self.assertIn(line, qg_src, line)
        cr_src = _read("engine/comment_reply.py")
        for line in ("def self_comment_reason(", "def is_own_comment(", "OWN_PINNED_MARKERS",
                     "skippedSelf", "isChannelOwner"):
            self.assertIn(line, cr_src, line)
        vs_src = _read("engine/voice_sample.py")
        for line in ("def run(", "free_only=True", "find_typecast_sample", "voice_sample"):
            self.assertIn(line, vs_src, line)
        q3_src = _read("engine/qwen3_tts.py")
        for line in ("def status(", "def synthesize(", "REQUIREMENT", "127.0.0.1"):
            self.assertIn(line, q3_src, line)
        rc_src = _read("engine/remote_cmd.py")
        for line in ('"voice_sample"', '"sampleText"', '"curiosityDense"', '"hfMotion"'):
            self.assertIn(line, rc_src, line)
        srv = _read("서버.py")
        for line in ("_remote_voice_sample_task", "_apply_curiosity_opts",
                     "hfVideoClipsAttempted", "hfVideoClipsSucceeded", "hfVideoSeconds",
                     "무료 AI 움직임(Wan 2.2 · 앞 3컷 · 0원)", 'str(_fmt or "") == "moneycheck"'):
            self.assertIn(line, srv, line)
        self.assertIn("hfVideoClipsAttempted", _read("engine/share.py"))
        self.assertIn('job_base["hfMotion"]', _read("engine/reassemble.py"))


# ================================================================ ② 장면 그림 우선(image-led)
class ImageLedTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_led_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _stills(self, board, n, folder):
        stills = hm.build_stills(board, n, folder, log=lambda *_: None, photos=False)
        return stills

    def _run(self, n=3, ai_map=None, settings=None, **kw):
        """ai_map: {장면(0-based): [그 서브컷 인덱스(0-based), ...]} — 그 컷에 AI 그림 파일을 둔다."""
        board, scenes, narr, sp = _board_and_scenes(n)
        base_dir = os.path.join(self.td, "base_%d" % len(os.listdir(self.td)))
        stills0 = self._stills(board, n, base_dir)
        for i, x in enumerate(sp):
            x["image"] = stills0[i]["path"]
        # 먼저 기본 컷 번호(장면별 서브컷)를 뽑는다
        cuts0, _, _ = hm.expand_cuts(board, scenes, narr, [dict(x) for x in sp], stills0, base_dir,
                                     log=lambda *_: None, videos=False, max_seg=4.6, min_seg=3.0,
                                     xfade=0.0, should_stop=lambda: False, fmt="curiosity",
                                     no_stock=True, settings={"curiosityAiExplain": False})
        by_scene = {}
        for c in cuts0:
            by_scene.setdefault(int(c.get("scene") or 0), []).append(int(c.get("cut_no") or 0))
        ai_dir = os.path.join(self.td, "ai_explain_%d" % len(os.listdir(self.td)))
        os.makedirs(ai_dir, exist_ok=True)
        ai_cuts = []
        for sc, parts in (ai_map or {}).items():
            cn = by_scene.get(int(sc), [])
            for pidx in parts:
                if pidx < len(cn):
                    cno = cn[pidx]
                    _pattern_image(os.path.join(ai_dir, "ai_cut_%03d.jpg" % cno), seed=len(ai_cuts) + 1)
                    ai_cuts.append(cno)
        run_dir = os.path.join(self.td, "run_%d" % len(os.listdir(self.td)))
        board2, scenes2, narr2, sp2 = _board_and_scenes(n)
        stills = self._stills(board2, n, run_dir)
        for i, x in enumerate(sp2):
            x["image"] = stills[i]["path"]
        cuts, plan, info = hm.expand_cuts(board2, scenes2, narr2, sp2, stills, run_dir,
                                          log=lambda *_: None, videos=False, max_seg=4.6, min_seg=3.0,
                                          xfade=0.0, should_stop=lambda: False, fmt="curiosity",
                                          no_stock=True,
                                          settings=(settings if settings is not None else
                                                    {"curiosityAiExplain": False}),
                                          reuse_ai_dir=ai_dir, **kw)
        return cuts, plan, info, ai_cuts, by_scene, run_dir

    def test_image_led_collapses_subcuts_to_ai_images_with_callouts(self):
        # 장면 0: 서브컷 2개 모두 AI? → 서브컷 0 에 AI 1장(그림 1컷이 장면 전체를 덮는다) · 장면 1: 서브컷 0 에 AI 1장 · 장면 2: AI 없음
        cuts, plan, info, ai_cuts, by_scene, run_dir = self._run(n=3, ai_map={0: [0], 1: [0]})
        led = info.get("imageLed") or {}
        self.assertTrue(led.get("enabled"))
        self.assertEqual(led.get("imageCuts"), 2)
        self.assertEqual(led.get("cardCuts"), 1)              # 그림 없는 장면 1장짜리 챕터 카드
        self.assertEqual(len(cuts), 3)
        self.assertEqual(len(plan), 3)
        self.assertEqual(led.get("cuts"), 3)
        self.assertAlmostEqual(float(led.get("cardRatio") or 0), 1 / 3.0, places=2)
        ai_rows = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(ai_rows), 2)
        # AI 1컷이 장면의 모든 서브컷 시간(9.3초 + gap 0.8 = 10.1초)을 덮는다
        for c in ai_rows:
            self.assertAlmostEqual(float(c.get("seg") or 0), 10.1, places=1)
            self.assertGreaterEqual(int(c.get("calloutCount") or 0), 3)   # 문장 3개가 그림 위 콜아웃으로
        # 콜아웃 PNG 가 실제로 만들어졌고 비어 있지 않다 + 시간이 컷 안에 들어간다
        callout_pngs = []
        for it in plan:
            dur = float(it.get("duration") or 0)
            for cue in (it.get("cues") or []):
                self.assertGreaterEqual(float(cue.get("start") or 0), -0.001)
                self.assertLessEqual(float(cue.get("end") or 0), dur + 0.05)
                if "callout_" in str(cue.get("png") or ""):
                    callout_pngs.append(cue["png"])
        self.assertGreaterEqual(len(callout_pngs), 6)
        for p in callout_pngs[:3]:
            self.assertTrue(os.path.isfile(p), p)
            self.assertGreater(os.path.getsize(p), 1500)
        # 카메라: 이어지는 컷끼리 같은 방향이 아니다
        cams = [str(it.get("camera") or "") for it in plan]
        self.assertTrue(all(cams), cams)
        for a, b in zip(cams, cams[1:]):
            self.assertNotEqual(a, b, cams)
        for c in cams:
            self.assertIn(c, cu.AI_EXPLAIN_CAMERAS)
        # 원본 그림 반복 가드: 그림 2장(서로 다름) · 장면 3 → 차단 없음(repeated 0)
        sr = info.get("sourceImage") or {}
        self.assertEqual(sr.get("uniqueSourceImageCount"), 2)
        self.assertEqual(sr.get("repeatedSourceImageCount"), 0)
        self.assertEqual(sr.get("maxConsecutiveSameSource"), 1)
        self.assertEqual(sr.get("perceptualDuplicateCount"), 0)
        # aiExplain.cuts 컷 번호가 새 컷 번호(1, 2)로 맞춰졌다
        ai_rep = info.get("aiExplain") or {}
        self.assertEqual(sorted(r["cut"] for r in ai_rep.get("cuts") or []), [1, 2])

    def test_two_ai_images_in_one_scene_split_the_scene_span(self):
        # 장면 0 의 서브컷 0·1 에 AI 2장 → 장면 0 이 2컷으로 나뉜다(그림마다 1컷)
        cuts, plan, info, ai_cuts, by_scene, run_dir = self._run(n=2, ai_map={0: [0, 1], 1: [0]})
        led = info.get("imageLed") or {}
        self.assertEqual(led.get("imageCuts"), 3)
        self.assertEqual(led.get("cardCuts"), 0)
        self.assertEqual(len(cuts), 3)
        scene0 = [c for c in cuts if int(c.get("scene") or 0) == 0]
        self.assertEqual(len(scene0), 2)
        self.assertAlmostEqual(sum(float(c.get("seg") or 0) for c in scene0), 10.1, places=1)
        self.assertTrue(all(c.get("ai_explain") for c in cuts))

    def test_no_ai_images_keeps_old_behavior(self):
        # AI 그림이 없으면(no_stock + curiosityAiExplain=False) 예전처럼 서브컷 그대로(카드)
        board, scenes, narr, sp = _board_and_scenes(2)
        d = os.path.join(self.td, "noai")
        stills = self._stills(board, 2, d)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        boom = _Boom()
        cuts, plan, info = hm.expand_cuts(board, scenes, narr, sp, stills, d, log=lambda *_: None,
                                          videos=False, max_seg=4.6, min_seg=3.0, xfade=0.0,
                                          should_stop=lambda: False, fmt="curiosity", no_stock=True,
                                          settings={"curiosityAiExplain": False},
                                          searcher=boom, paid_ai_generator=boom, ai_generator=boom)
        self.assertFalse((info.get("imageLed") or {}).get("enabled"))
        self.assertGreater(len(cuts), 2)

    def test_callout_png_draws_badge_on_transparent_canvas(self):
        from PIL import Image
        p = os.path.join(self.td, "callout.png")
        path, pos = hm.render_callout_png("8가닥", "강철 와이어가 무게를 나눠 든다", p)
        self.assertTrue(os.path.isfile(path))
        im = Image.open(path)
        self.assertEqual(im.size, (hm.W, hm.H))
        self.assertEqual(im.mode, "RGBA")
        self.assertGreater(pos["w"], 100)
        self.assertGreater(pos["h"], 60)
        self.assertGreaterEqual(pos["y"], 80)                 # 채널 배지(y30~72) 아래
        # 하단 자막 영역(y > 850)에는 아무것도 그리지 않는다
        crop = im.crop((0, 860, hm.W, hm.H)).convert("RGBA")
        alpha = crop.getchannel("A")
        self.assertEqual(alpha.getextrema()[1], 0)
        # 빈 문구는 빈 PNG
        p2 = os.path.join(self.td, "empty.png")
        _, pos2 = hm.render_callout_png("", "", p2)
        self.assertEqual(pos2["w"], 8)


# ================================================================ ③ 지각 해시(dHash · aHash)
class PerceptualHashTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_ph_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _rec(self, cut, scene, path):
        return {"cut_no": cut, "scene": scene, "kind": "photo", "photo": True,
                "ai_explain": True, "asset_kind": "ai_explain", "asset_id": "ai_%03d" % cut,
                "photo_path": path}

    def test_near_duplicate_different_bytes_is_caught(self):
        from PIL import Image
        a = _pattern_image(os.path.join(self.td, "a.jpg"), seed=1)
        # 같은 그림을 다시 인코딩(바이트·SHA1 은 다름) → 지각 해시는 같은 그림
        im = Image.open(a).convert("RGB")
        b = os.path.join(self.td, "b.jpg")
        im.save(b, "JPEG", quality=70)
        self.assertNotEqual(qg._file_hash(a), qg._file_hash(b))
        ia, ib = qg.perceptual_info(a), qg.perceptual_info(b)
        self.assertFalse(ia.get("flat"))
        self.assertTrue(qg.perceptual_same(ia, ib))
        rep = qg.source_image_report([self._rec(1, 0, a), self._rec(2, 1, b)],
                                     scene_count=2, no_stock=True, curiosity=True)
        self.assertEqual(rep["uniqueSourceImageCount"], 1)        # 같은 그림으로 센다
        self.assertEqual(rep["perceptualDuplicateCount"], 1)
        self.assertEqual(rep["perceptualDuplicateCount"], rep["repeatedSourceImageCount"])
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("지각 해시" in r for r in rep["reasons"]), rep["reasons"])
        self.assertEqual(rep["perceptualPairs"][0]["cut"], 2)
        self.assertEqual(rep["perceptualPairs"][0]["first"], 1)

    def test_distinct_pictures_stay_unique(self):
        paths = [_pattern_image(os.path.join(self.td, "d%d.jpg" % i), seed=i + 1) for i in range(4)]
        rep = qg.source_image_report([self._rec(i + 1, i, p) for i, p in enumerate(paths)],
                                     scene_count=4, no_stock=True, curiosity=True)
        self.assertEqual(rep["uniqueSourceImageCount"], 4)
        self.assertEqual(rep["perceptualDuplicateCount"], 0)
        self.assertFalse(rep["blocked"], rep["reasons"])

    def test_flat_solid_images_are_ignored_by_perceptual_check(self):
        a = _flat(os.path.join(self.td, "s1.jpg"), luma=150)
        b = _flat(os.path.join(self.td, "s2.jpg"), luma=180)
        self.assertTrue(qg.perceptual_info(a).get("flat"))
        self.assertFalse(qg.perceptual_same(qg.perceptual_info(a), qg.perceptual_info(b)))
        rep = qg.source_image_report([self._rec(1, 0, a), self._rec(2, 1, b)],
                                     scene_count=2, no_stock=False)
        self.assertEqual(rep["uniqueSourceImageCount"], 2)
        self.assertEqual(rep["perceptualDuplicateCount"], 0)

    def test_perceptual_duplicate_report_lists_groups(self):
        a = _pattern_image(os.path.join(self.td, "g1.jpg"), seed=3)
        b = os.path.join(self.td, "g2.jpg")
        from PIL import Image
        Image.open(a).convert("RGB").save(b, "JPEG", quality=80)
        c = _pattern_image(os.path.join(self.td, "g3.jpg"), seed=9)
        rep = qg.perceptual_duplicate_report([self._rec(1, 0, a), self._rec(2, 1, b),
                                              self._rec(3, 2, c)])
        self.assertEqual(rep["count"], 1)
        self.assertEqual(rep["groups"][0]["first"], 1)
        self.assertEqual(rep["groups"][0]["cuts"][0]["cut"], 2)
        self.assertEqual(rep["duplicateCuts"][0]["cut"], 2)

    def test_three_in_a_row_same_visual_blocks(self):
        a = _pattern_image(os.path.join(self.td, "r1.jpg"), seed=4)
        b = os.path.join(self.td, "r2.jpg")
        from PIL import Image
        Image.open(a).convert("RGB").save(b, "JPEG", quality=75)
        rep = qg.source_image_report([self._rec(1, 0, a), self._rec(2, 1, b), self._rec(3, 2, a)],
                                     scene_count=3, no_stock=False)
        self.assertEqual(rep["maxConsecutiveSameSource"], 3)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("연속" in r for r in rep["reasons"]))


# ================================================================ ④ 무료 Wan 2.2 움직임
class WanMotionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_wan_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.img = _pattern_image(os.path.join(self.td, "cut_001.png"), seed=1, w=1280, h=720)

    def test_motion_prompt_is_cutaway_safe_and_api_signature_unchanged(self):
        p = hv.MOTION_PROMPT
        for w in ("static camera", "locked background", "no camera pan", "locked geometry"):
            self.assertIn(w, p)
        self.assertNotIn("blinking eyes", p)
        self.assertIn("ghosting", hv.NEGATIVE)
        self.assertIn("morphing", hv.NEGATIVE)
        self.assertEqual(hv.motion_prompt("cutaway"), p)
        d = hv.motion_data("/tmp/gradio/x.jpg")
        self.assertEqual(len(d), 10)                 # 검증된 Gradio 서명 그대로
        self.assertEqual(d[2], 6)
        self.assertEqual(d[4], 5.0)
        self.assertIn("static camera", d[1])

    def test_make_clips_records_attempted_succeeded_seconds(self):
        stats = {}
        old = (hv.space_status, hv.make_clip)
        hv.space_status = lambda tok, timeout=20: (True, "정상")

        def fake_clip(path, dest, token, prompt=None, **kw):
            with open(dest, "wb") as f:
                f.write(b"\x00" * 6000)
            return dest

        hv.make_clip = fake_clip
        try:
            got = hv.make_clips([{"path": self.img} for _ in range(4)], self.td, "hf_tok",
                                max_scenes=3, log=lambda *_: None, stats=stats)
        finally:
            hv.space_status, hv.make_clip = old
        self.assertEqual(len(got), 3)
        self.assertEqual(stats["attempted"], 3)
        self.assertEqual(stats["succeeded"], 3)
        self.assertEqual(stats["seconds"], 15.0)
        sm = hv.motion_summary(stats, got)
        self.assertEqual(sm, {"attempted": 3, "succeeded": 3, "seconds": 15.0})

    def test_zero_gpu_timeout_falls_back_and_reports_zero(self):
        class _Timeout(object):
            def __init__(self, *a, **k):
                pass

            def __iter__(self):
                raise TimeoutError("timed out")

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def close(self):
                pass

        old = (hv.urllib.request.urlopen, hv.BACKOFF)
        hv.urllib.request.urlopen = lambda *a, **k: _Timeout()
        hv.BACKOFF = (0.0, 0.0, 0.0)
        try:
            with self.assertRaises(hv.HFVideoError) as ctx:
                hv.wait("ev1", "tok", timeout=0.5)
            self.assertIn("시간 초과", str(ctx.exception))
            stats = {}
            got = hv.make_clips([{"path": self.img}], self.td, "hf_tok",
                                max_scenes=1, log=lambda *_: None, stats=stats, budget=0.01)
            self.assertEqual(got, {})
            self.assertEqual(stats.get("succeeded"), 0)
            self.assertEqual(stats.get("seconds"), 0.0)
            sm = hv.motion_summary(stats, got)
            self.assertEqual(sm["succeeded"], 0)
            self.assertEqual(sm["seconds"], 0.0)
        finally:
            hv.urllib.request.urlopen, hv.BACKOFF = old

    def test_clip_tail_crossfade_allowed_for_opted_in_hard_cut(self):
        # 기본 계약: 하드 컷(xfade=0)에서 _tail_crossfade 는 None — 그대로
        self.assertIsNone(video_mod._tail_crossfade(2.0, 3.0, xfade=0.0))
        # v2.3.65 — clip_tail 옵트인 컷은 하드 컷 체인에서도 클립→정지그림 꼬리 xfade 를 만든다
        text, last, total = video_mod._scene_graph(
            [("video", "clip.mp4"), ("image", "b.jpg")], [10.0, 3.0], [0, 1],
            grade="null", motion=False, stills={0: "still.jpg"}, clip_durs={0: 5.0},
            clip_speeds={0: 0.5}, xfade=0.0, tail_xfade={0: 0.8})
        self.assertIn("xfade=transition=fade", text)       # 클립→정지그림 꼬리 디졸브
        self.assertIn("concat=n=2", text)                  # 컷 전환은 하드 컷 그대로
        self.assertNotIn("c[0][s0]xfade=transition=fade:duration=0.80:offset=0.000", text)
        self.assertAlmostEqual(total, 13.0, places=3)

    def test_server_wires_wan_after_expand_cuts_for_curiosity_and_moneycheck(self):
        src = _read("서버.py")
        i_cut = src.index("cut_images, cut_plan, cut_info = health_mod.expand_cuts(")
        i_motion = src.index("hfvideo_mod.make_clips(", i_cut)
        self.assertGreater(i_motion, i_cut)                # expand_cuts 다음(컷이 정해진 뒤)
        self.assertIn('if (_curio or str(_fmt or "") == "moneycheck") and cut_images and cut_plan:', src)
        self.assertIn('if str(_rec.get("kind") or "") != "photo":', src)   # 표·차트 컷 제외
        self.assertIn('_it["clip_tail"] = 0.8', src)
        self.assertIn('job.result["hfVideoClipsAttempted"]', src)


# ================================================================ ⑤ 자기 댓글 답글 금지
class CommentSelfGuardTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_cr_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_self_comment_reason_detects_all_signals(self):
        own_id = cr.DEFAULT_OWN_CHANNEL_IDS[0]
        self.assertEqual(cr.self_comment_reason({"authorChannelId": own_id, "text": "안녕하세요"}),
                         "own-channel")
        self.assertEqual(cr.self_comment_reason(
            {"authorChannelUrl": "https://www.youtube.com/@algobomyeon_tv", "text": "질문 있습니다"}),
            "own-channel")
        self.assertEqual(cr.self_comment_reason({"authorDisplayName": "알고보면 TV", "text": "감사합니다"}),
                         "own-channel")
        self.assertEqual(cr.self_comment_reason({"authorDisplayName": "@moneycheck_tv", "text": "x"}),
                         "own-channel")
        self.assertEqual(cr.self_comment_reason({"text": "안녕하세요", "isChannelOwner": True}),
                         "own-pinned")
        self.assertEqual(cr.self_comment_reason({"text": "질문", "isPinned": True}), "own-pinned")
        self.assertEqual(cr.self_comment_reason("📌 저장용 5줄 체크표\n1. 첫 번째"), "own-pinned")
        self.assertEqual(cr.self_comment_reason("뒷원리는 아래 관련 동영상 → https://youtu.be/x"),
                         "own-pinned")
        # 일반 시청자 댓글은 통과
        self.assertEqual(cr.self_comment_reason(
            {"authorChannelId": "UC_viewer_123", "authorDisplayName": "홍길동",
             "authorChannelUrl": "https://www.youtube.com/@gil", "text": "정말 안 떨어지나요?"}), "")
        self.assertTrue(cr.is_own_comment({"authorChannelId": own_id, "text": "hi"}))
        self.assertEqual(cr.skip_reason("📌 저장용 5줄 체크표"), "own-pinned")

    def test_process_video_never_replies_to_own_or_pinned(self):
        own_id = cr.DEFAULT_OWN_CHANNEL_IDS[0]
        comments = [
            {"id": "own1", "text": "📌 저장용 5줄 체크표 · 오늘의 핵심 3가지", "authorChannelId": own_id,
             "authorDisplayName": "알고보면 TV"},
            {"id": "own2", "text": "저도 궁금하네요 확인해 볼게요", "authorChannelId": own_id,
             "authorDisplayName": "알고보면 TV"},
            {"id": "own3", "text": "핸들로도 우리 채널입니다",
             "authorChannelUrl": "https://www.youtube.com/@algobomyeon_tv"},
            {"id": "own4", "text": "이름으로도 우리 채널", "authorDisplayName": "머니체크 TV"},
            {"id": "pin1", "text": "고정 댓글입니다 질문 남겨 주세요", "isPinned": True},
            {"id": "user1", "text": "정말 떨어지지 않나요? 원리가 궁금해요",
             "authorChannelId": "UC_viewer_9", "authorDisplayName": "시청자"},
        ]
        replied = []

        class Rng(object):
            def uniform(self, a, b):
                return 1.0

        res = cr.process_video(
            "vid1", title=TITLE, settings={"autoCommentReply": True, "commentReplyMaxPerRun": 5},
            fetcher=lambda vid: comments,
            replier=lambda vid, cid, text: (replied.append(cid) or {"ok": True}),
            generator=lambda p: "좋은 질문이에요! 영상에서 다뤘습니다.",
            rng=Rng(), sleep=lambda s: None,
            state_path_arg=os.path.join(self.td, "state.json"), log=lambda *_: None)
        self.assertEqual(replied, ["user1"])
        self.assertEqual(res["replied"], 1)
        self.assertEqual(int(res.get("skippedSelf") or 0), 5)
        self.assertEqual(res["skippedComments"], 5)
        self.assertEqual({x["reason"] for x in res.get("selfSkipped") or []},
                         {"own-channel", "own-pinned"})

    def test_list_comments_includes_author_identity_fields(self):
        src = _read("engine/youtube_upload.py")
        self.assertIn("authorDisplayName", src)
        self.assertIn("authorChannelUrl", src)
        self.assertIn("commentThreads?part=snippet&videoId=", src)


# ================================================================ ⑥ voice_sample · qwen3 · gemini 성우
class VoiceSampleTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_vs_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.ffmpeg, self.ffprobe = __import__("engine.util", fromlist=["x"]).find_ffmpeg(lambda *_: None)

    def _wav(self, path, sec=1.0):
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-t", str(sec), "-ac", "1", path],
                       check=True)

    def test_remote_cmd_voice_sample_and_gemini_voice(self):
        self.assertIn("voice_sample", rc.KINDS)
        c = rc.normalize({"id": "v1", "kind": "voice_sample", "approved": True, "text": "안녕하세요 비교 문장"})
        self.assertEqual(c["kind"], "voice_sample")
        self.assertTrue(c["supported"])
        self.assertEqual(c["sampleText"], "안녕하세요 비교 문장")
        c2 = rc.normalize({"id": "v2", "kind": "보이스비교", "approved": True})
        self.assertEqual(c2["kind"], "voice_sample")
        self.assertIn("보이스 비교 샘플", rc.command_label(c2))
        # gemini 성우는 remote_cmd 로 고를 수 있다 (0원 무료 Flash TTS)
        g = rc.normalize({"id": "g1", "kind": "auto_batch", "approved": True, "topic": "연금",
                          "mode": "health", "voiceEngine": "gemini", "geminiVoice": "Charon"})
        self.assertEqual(g["voiceEngine"], "gemini")
        req = rc.build_request(g)
        self.assertEqual(req["voiceEngine"], "gemini")
        self.assertEqual(req["geminiVoice"], "Charon")
        # curiosityDense · hfMotion 원격 필드
        d = rc.normalize({"id": "d1", "kind": "auto_batch", "approved": True,
                          "curiosityDense": True, "hfMotion": False})
        self.assertTrue(d["curiosityDense"])
        self.assertFalse(d["hfMotion"])
        rq = rc.build_request(d)
        self.assertTrue(rq["curiosityDense"])
        self.assertFalse(rq["hfMotion"])

    def test_server_gemini_voice_choice_wiring(self):
        srv = _load_server()
        s = {"voiceEngine": "typecast"}
        self.assertEqual(srv._voice_override(s, {"voiceEngine": "gemini"}), "gemini")
        srv._apply_voice_choice(s, "gemini", "Orus")
        self.assertEqual(s["voiceEngine"], "gemini")
        self.assertEqual(s["geminiVoice"], "Orus")
        self.assertEqual(srv._remote_execute.__name__, "_remote_execute")
        self.assertIn('kind == "voice_sample"', _read("서버.py"))

    def test_voice_sample_run_makes_gemini_and_copies_typecast_cache(self):
        base = os.path.join(self.td, "base")
        ep = os.path.join(base, "영상", "건강창고", "2026-12-27_1911_엘리베이터")
        os.makedirs(os.path.join(ep, "audio"), exist_ok=True)
        self._wav(os.path.join(ep, "audio", "scene_001.wav"), 1.2)
        with open(os.path.join(ep, "검수보고.json"), "w", encoding="utf-8") as f:
            json.dump({"actualVoiceEngine": "typecast",
                       "settings": {"typecastVoiceId": "tc_5feb2085cca1a479e73bac37"}}, f)
        calls = {"gem": 0}

        def fake_gemini(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                        voice=""):
            calls["gem"] += 1
            self.assertTrue(free_only)                       # 무료 키만 — 유료 키 절대 안 씀
            self._wav(out_path, 1.0)
            return out_path

        cmd = {"id": "2026-12-28-voice-sample", "kind": "voice_sample", "approved": True,
               "text": "아파트 15층 엘리베이터는 케이블이 끊겨도 쉽게 떨어지지 않습니다."}
        res = vs.run(cmd, settings={"geminiKeys": ["FREE_KEY_1"], "paidGeminiKey": "PAID",
                                    "geminiVoice": "Charon", "voiceEngine": "typecast"},
                     base=base, log=lambda *_: None, gemini_synth=fake_gemini,
                     qwen3_synth=lambda *a, **k: {"ok": False, "error": "Qwen3-TTS 없음"},
                     push=False, ffprobe=self.ffprobe)
        self.assertTrue(res["ok"], res)
        self.assertEqual(calls["gem"], 1)
        rep = res["report"]
        self.assertEqual(rep["paidWon"], 0)
        self.assertTrue(rep["freeOnly"])
        by_engine = {s["engine"]: s for s in rep["samples"]}
        self.assertTrue(by_engine["gemini"]["ok"])
        self.assertEqual(by_engine["gemini"]["voice"], "Charon")
        self.assertTrue(by_engine["typecast"]["ok"])          # 캐시 복사(새 호출 0회)
        self.assertIn("scene_001.wav", by_engine["typecast"]["copiedFrom"])
        self.assertFalse(by_engine["qwen3"]["ok"])
        self.assertEqual(rep["okCount"], 2)
        d = os.path.join(base, "보이스샘플", "2026-12-28-voice-sample")
        for fn in ("보이스비교.json", "보이스비교.md", "1_gemini_무료.wav", "2_typecast_용식.wav"):
            self.assertTrue(os.path.isfile(os.path.join(d, fn)), fn)
        with open(os.path.join(d, "보이스비교.md"), encoding="utf-8") as _f:
            md = _f.read()
        self.assertIn("추가 유료 비용 0원", md)
        self.assertIn("gemini", md)

    def test_voice_sample_without_free_keys_or_cache_fails_cleanly(self):
        base = os.path.join(self.td, "empty_base")
        os.makedirs(base, exist_ok=True)
        res = vs.run({"id": "vs-empty", "kind": "voice_sample", "approved": True},
                     settings={"paidGeminiKey": "PAID_ONLY"}, base=base, log=lambda *_: None,
                     gemini_synth=None, qwen3_synth=lambda *a, **k: {"ok": False, "error": "없음"},
                     push=False, ffprobe=self.ffprobe)
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "no_sample")
        rep = res["report"]
        self.assertEqual([s["engine"] for s in rep["samples"]], ["gemini", "typecast", "qwen3"])
        self.assertIn("무료 Gemini 키가 없습니다", rep["samples"][0]["error"])
        self.assertIn("Typecast 용식 캐시 음성이 없습니다", rep["samples"][1]["error"])
        # 기본 문장은 ~15초 분량
        self.assertTrue(80 <= len(vs.DEFAULT_TEXT) <= 220)

    def test_validate_requires_kind(self):
        self.assertFalse(vs.validate({"kind": "auto_batch"})["ok"])
        self.assertTrue(vs.validate({"kind": "voice_sample"})["ok"])


class Qwen3HookTest(unittest.TestCase):
    def test_status_reports_requirement_without_installed(self):
        old = (q3.cli_path, q3.module_available, q3.gpu_info)
        q3.cli_path = lambda: ""
        q3.module_available = lambda: False
        q3.gpu_info = lambda: ""
        try:
            st = q3.status({}, probe=lambda url: (False, "응답 없음"))
            self.assertFalse(st["ok"])
            self.assertFalse(st["installed"])
            self.assertIn("GPU", st["message"])
            self.assertIn("VRAM", st["requirement"])
            self.assertEqual(st["server"]["url"], q3.DEFAULT_URL)
        finally:
            q3.cli_path, q3.module_available, q3.gpu_info = old

    def test_synthesize_graceful_when_missing(self):
        old = (q3.cli_path, q3.module_available, q3.gpu_info)
        q3.cli_path = lambda: ""
        q3.module_available = lambda: False
        q3.gpu_info = lambda: ""
        try:
            res = q3.synthesize("안녕하세요", "/tmp/never_q3.wav", settings={})
            self.assertFalse(res["ok"])
            self.assertIn("GPU", res["error"])
            self.assertEqual(res["engine"], "qwen3")
        finally:
            q3.cli_path, q3.module_available, q3.gpu_info = old

    def test_synthesize_uses_local_server_when_available(self):
        old_post = q3._post_server
        called = {}

        def fake_post(url, text, out_path, voice, settings=None, timeout=120):
            called["url"] = url
            called["text"] = text
            with open(out_path, "wb") as f:
                f.write(b"RIFF" + b"\x00" * 2000)
            return True, url + "/tts"

        q3._post_server = fake_post
        try:
            out = os.path.join(tempfile.mkdtemp(prefix="q3_"), "q.wav")
            res = q3.synthesize("테스트 문장", out, settings={"qwen3TtsUrl": "http://127.0.0.1:9880"},
                                probe=lambda url: (True, "응답 200"))
            self.assertTrue(res["ok"], res)
            self.assertEqual(res["engine"], "qwen3")
            self.assertEqual(called["text"], "테스트 문장")
            self.assertTrue(os.path.isfile(out))
        finally:
            q3._post_server = old_post

    def test_qwen3_module_is_lightweight(self):
        src = _read("engine/qwen3_tts.py")
        self.assertIn("0바이트", src)
        self.assertLess(len(src.encode("utf-8")), 12000)      # 가중치·큰 코드 없음


# ================================================================ ⑦ 2~3분 고밀도 프로필
class DensePacingTest(unittest.TestCase):
    def test_dense_spec_and_budget(self):
        base = pace_mod.curiosity_spec()
        self.assertEqual(base["profile"], "5~6분")
        self.assertFalse(base.get("dense"))
        d = pace_mod.curiosity_spec({"curiosityDense": True})
        self.assertEqual(d["profile"], "2~3분")
        self.assertTrue(d.get("dense"))
        self.assertEqual(d["scenes"], 14)
        self.assertLessEqual(d["maxSec"], 195)
        self.assertGreaterEqual(d["minSec"], 120)
        self.assertEqual(pace_mod.curiosity_budget(None, {"curiosityDense": True}), (14, 86))
        self.assertEqual(pace_mod.curiosity_budget(None, {}), (26, 92))
        self.assertTrue(pace_mod.curiosity_dense({"curiosityDense": "true"}))
        self.assertFalse(pace_mod.curiosity_dense({"curiosityDense": "false"}))
        self.assertFalse(pace_mod.curiosity_dense({}))
        # 28장 AI 그림이 165초 안에서 ~5.9초마다
        self.assertAlmostEqual(d["targetSec"] / 28.0, 5.89, delta=0.2)

    def test_plan_prompt_mentions_dense_and_server_budget(self):
        p = cu.plan_prompt("자료", TITLE, 5, 14, settings={"curiosityDense": True})
        self.assertIn("2~3분", p)
        self.assertIn("5.9초", p)
        p0 = cu.plan_prompt("자료", TITLE, 5, 26)
        self.assertIn("5~6분", p0)
        srv = _load_server()
        self.assertEqual(srv._health_budget(5, "curiosity", settings={"curiosityDense": True}), (14, 86))
        self.assertEqual(srv._health_budget(5, "curiosity", settings={}), (26, 92))
        s = {"mode": "health"}
        srv._apply_curiosity_opts(s, {"curiosityDense": True, "hfMotion": False}, "health", "curiosity")
        self.assertTrue(s["curiosityDense"])
        self.assertFalse(s["hfMotion"])
        # curiosity 가 아니면 curiosityDense 는 무시
        s2 = {"mode": "health"}
        srv._apply_curiosity_opts(s2, {"curiosityDense": True}, "health", "squat")
        self.assertNotIn("curiosityDense", s2)


# ================================================================ ⑧ 머니체크도 정지 화면 금지
class MoneycheckMotionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2365_mc_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_moneycheck_diagram_cuts_get_cycling_camera_motion(self):
        # 머니체크 TV 는 도표(표·글자) 컷이 많다 — 컷마다 켄번즈 줌/패닝 방향을 돌린다
        n = 2
        slides, scenes, narr, sp = [], [], [], []
        text = ("국민연금을 앞당겨 받으면 매달 6퍼센트씩 깎입니다. "
                "반대로 5년 늦추면 매달 36퍼센트가 붙습니다. "
                "이 차이를 모르면 매달 20만원을 그냥 버리게 됩니다.")
        for i in range(n):
            sl = {"type": "bar" if i == 0 else "checklist", "title": "연금 감액 비교 %d" % (i + 1),
                  "items": [{"name": "조기", "value": 64}, {"name": "정상", "value": 100},
                            {"name": "연기", "value": 136}] if i == 0 else ["확인", "계산", "신청"],
                  "theme": "ivory"}
            slides.append(sl)
            scenes.append({"heading": hm.slide_heading(sl, i), "text": text})
            sents, k = [], 0
            for p in re.split(r"(?<=[.?!])\s+", text):
                p = p.strip()
                if not p:
                    continue
                sents.append({"text": p, "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
                k += 1
            narr.append({"text": text, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 3.1 + 0.8, 2), "cues": []})
        board = {"preset": "squat", "title": "국민연금 5년 늦추면 매달 얼마나 더 받을까?", "slides": slides}
        stills = hm.build_stills(board, n, self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        cuts, plan, info = hm.expand_cuts(board, scenes, narr, sp, stills, self.td,
                                          log=lambda *_: None, videos=False, max_seg=4.6,
                                          min_seg=3.0, xfade=0.0, should_stop=lambda: False,
                                          fmt="moneycheck", no_stock=True,
                                          settings={"curiosityAiExplain": False})
        self.assertGreaterEqual(len(plan), 4)                 # 도표 장면도 문장 경계로 여러 컷
        cams = [str(it.get("camera") or "") for it in plan]
        self.assertTrue(all(cams), cams)                      # 정지 화면 0 — 모두 카메라 움직임
        for c in cams:
            self.assertIn(c, cu.AI_EXPLAIN_CAMERAS)
        for a, b in zip(cams, cams[1:]):
            self.assertNotEqual(a, b)                          # 이어지는 컷끼리 다른 방향
        self.assertFalse((info.get("imageLed") or {}).get("enabled"))   # 머니체크는 image-led 아님


if __name__ == "__main__":
    unittest.main()
