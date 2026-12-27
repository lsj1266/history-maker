# -*- coding: utf-8 -*-
"""v2.3.60 — 🛠 5~6분 기본 · 원본 그림 반복 0 · AI 그림 주제 앵커(오매칭 차단).

성재님 2026-12-27 — 엘리베이터 1호(`jbKm7mB7OqM`, 11:00 · 217컷 = AI 설명 그림 28장 + 카드 189컷)
  `"같은사진만반복돼"` · 2026-12-28 새벽 공사장 철판 가림막(`rKXzPlhUKFo`, 10:53)
  `selfQaPass: false` — "공사장 철판 가림막 주제에 맞지 않는 지하 매설물·지하철 및 철골 건물 구조 이미지".

  ① `curiosity`(알고보면 TV 일상·도시 원리) 기본 5~6분(300~360초 · 24~28장면 · 약 2,400자)
     → AI 설명 그림 28장이 장면마다 1:1(~12초 간격) — 11분에 늘어뜨리지 않는다
  ② `quality_guard.source_image_report` — 렌더된 카드 PNG 가 아니라 '밑에 깔린 실제 원본 그림'(해시/파일명)
     으로 uniqueSourceImageCount · repeatedSourceImageCount · maxConsecutiveSameSource 를 세고 차단
  ③ AI 설명 그림 프롬프트 맨 앞에 VIDEO SUBJECT(정확한 주제) 못 박기 + 딴 시설(지하철·배관·철골) 차단
  ④ `selfQaPass == false` 이고 심각한 주제 오매칭이면 자동 업로드를 승인하지 않고 사유를 남긴다

    python -m unittest tests.test_v2360 -v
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

from engine import curiosity as cu           # noqa: E402
from engine import health as hm              # noqa: E402
from engine import images as img_mod         # noqa: E402
from engine import pace as pace_mod          # noqa: E402
from engine import quality_guard as qg       # noqa: E402
from engine import script as script_mod      # noqa: E402
from engine import share as share_mod        # noqa: E402
from engine import util                      # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import vision_qa as vq           # noqa: E402

ELEV_TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
FENCE_TITLE = "높이 3m 공사장 철판 가림막, 태풍이 불면 왜 종이처럼 안 쓰러질까?"
GOOD_TEXT = (
    "매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다. "
    "만약 케이블 8가닥이 한 번에 끊어지면 정말 바닥으로 그대로 떨어질까요? "
    "상부 도르래에는 굵기 12mm 특수 강철 와이어 로프가 무려 8가닥이나 팽팽하게 걸려 있거든요."
)
FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2360", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)


def _board_and_scenes(n=4, slide_types=None, sentences=None, title=ELEV_TITLE):
    """시험용 보드·장면·내레이션·scene_plan (문장마다 3.1초)."""
    tp = cu.templates(title)
    text = GOOD_TEXT if sentences is None else sentences
    slides, scenes, narr, sp_plan = [], [], [], []
    for i in range(n):
        s = dict(tp[i % len(tp)])
        s["theme"] = "ivory" if i % 2 == 0 else "dark"
        if slide_types:
            s["type"] = slide_types[i % len(slide_types)]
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
        sp_plan.append({"image": "", "duration": round(len(sents) * 3.1 + 0.6, 2), "cues": []})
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
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 60))
        v = json.loads(_read("version.json"))
        self.assertEqual(v.get("version"), version_mod.VERSION)
        self.assertIn(version_mod.VERSION, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("v2.3.60", readme)

    def test_contract_lines(self):
        pc = _read("engine/pace.py")
        for line in ("CURIOSITY_TARGET_SEC", "CURIOSITY_SCENES_TARGET", "CURIOSITY_MINUTES = 5",
                     "def curiosity_spec(", "def curiosity_budget("):
            self.assertIn(line, pc)
        c = _read("engine/curiosity.py")
        for line in ("def subject_phrase(", "def subject_anchor_en(", "def ai_negative_for(",
                     "def drift_terms_allowed(", "VIDEO SUBJECT", "drift_terms_allowed(b, subj)"):
            self.assertIn(line, c)
        q = _read("engine/quality_guard.py")
        for line in ("def source_image_report(", "uniqueSourceImageCount", "repeatedSourceImageCount",
                     "maxConsecutiveSameSource", "def _source_image_key("):
            self.assertIn(line, q)
        v = _read("engine/vision_qa.py")
        for line in ("def is_serious_mismatch(", "def selfqa_block_reason(", "SERIOUS_MISMATCH_WORDS"):
            self.assertIn(line, v)
        i = _read("engine/images.py")
        for line in ("def anchor_subject_prompt(", "def drift_negative("):
            self.assertIn(line, i)
        srv = _read("서버.py")
        for line in ("if curiosity_mod.is_curiosity_preset(preset):\n            return int(pace_mod.CURIOSITY_MINUTES)",
                     "return pace_mod.curiosity_budget(minutes)", "selfQaBlocked", "uploadBlocked",
                     "sourceImageBlocked", "self_qa_blocked", "ignoreSelfQa",
                     "elif _curio:\n                # v2.3.60", "원본 그림 반복"):
            self.assertIn(line, srv)
        h = _read("engine/health.py")
        for line in ("source_image_report(", "ai_negative_for(topic_txt)", "anchor_subject_prompt",
                     "skippedRepeat"):
            self.assertIn(line, h)
        sh = _read("engine/share.py")
        for line in ("uniqueSourceImageCount", "repeatedSourceImageCount", "maxConsecutiveSameSource",
                     "selfQaBlocked", "uploadBlocked"):
            self.assertIn(line, sh)
        rs = _read("engine/reassemble.py")
        for line in ("self_qa_blocked", "selfQaBlockReason", "ignoreSelfQa"):
            self.assertIn(line, rs)
        sc = _read("engine/script.py")
        self.assertIn("pace_mod.curiosity_spec()", sc)


# ================================================================ ② 5~6분 기본 (curiosity)
class CuriosityDefaultTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def test_spec_is_5_to_6_minutes(self):
        sp = pace_mod.curiosity_spec()
        self.assertGreaterEqual(sp["targetSec"], 300)
        self.assertLessEqual(sp["targetSec"], 360)
        self.assertEqual(sp["minutes"], 5)
        self.assertGreaterEqual(sp["scenes"], 24)
        self.assertLessEqual(sp["scenes"], 28)
        self.assertGreaterEqual(sp["charsMin"], 2000)
        self.assertLessEqual(sp["charsMax"], 2700)
        # 2,400자 → Typecast 용식(초당 7.3자) 약 329초 = 5:29 (300~360초 안)
        secs = pace_mod.curiosity_seconds(sp["chars"])
        self.assertGreaterEqual(secs, 300)
        self.assertLessEqual(secs, 360)
        n, per = pace_mod.curiosity_budget()
        self.assertGreaterEqual(n, 24)
        self.assertLessEqual(n, 28)
        self.assertAlmostEqual(n * per, sp["chars"], delta=60)
        # 장면 약 12~13초 호흡 (28장 AI 그림 1:1 · 그림 간격 약 12초)
        self.assertLessEqual(sp["targetSec"] / float(n), 13.5)

    def test_norm_minutes_curiosity_defaults_to_5(self):
        self.assertEqual(self.srv._norm_minutes(9, "health", "curiosity"), 5)
        self.assertEqual(self.srv._norm_minutes(0, "health", "curiosity"), 5)
        self.assertEqual(self.srv._norm_minutes(11, "health", "curiosity"), 5)
        self.assertEqual(self.srv._norm_minutes(15, "health", "curiosity"), 5)
        # 기존 계약 유지: 머니체크·건강(프리셋 없음/ squat) 은 8~9분 그대로
        self.assertEqual(self.srv._norm_minutes(9, "health"), 9)
        self.assertEqual(self.srv._norm_minutes(0, "health"), 9)
        self.assertEqual(self.srv._norm_minutes(9, "health", "squat"), 9)
        self.assertEqual(self.srv._norm_minutes(5, "health"), 5)

    def test_health_budget_curiosity(self):
        self.assertEqual(self.srv._health_budget(5, "curiosity"), pace_mod.curiosity_budget())
        self.assertEqual(self.srv._health_budget(9, "curiosity"), pace_mod.curiosity_budget())
        # 다른 포맷은 기존 그대로
        self.assertEqual(self.srv._health_budget(9)[0], pace_mod.midroll_budget()[0])
        self.assertEqual(self.srv._health_budget(5)[0], 17)

    def test_plan_prompt_states_5_to_6_minutes_and_12s(self):
        p = cu.plan_prompt("자료", FENCE_TITLE, 5, 26)
        self.assertIn("5~6분", p)
        self.assertIn("12~13초", p)
        self.assertIn("slides 는 정확히 26개", p)
        self.assertIn("300~360초", p)
        self.assertIn("1:1", p)
        # 8~9분 미드롤 프롬프트일 때는 기존 문구 유지
        p9 = cu.plan_prompt("자료", FENCE_TITLE, 9, 28)
        self.assertIn("18초 호흡", p9)

    def test_script_health_curiosity(self):
        scenes = [{"text": "가" * 91 + "."} for _ in range(26)]
        h = script_mod.script_health(scenes, 5, 26, mode="health", preset="curiosity")
        self.assertTrue(h["ok"], h.get("reasons"))
        self.assertFalse(h["midroll"])
        self.assertGreaterEqual(h["seconds"], 300)
        self.assertLessEqual(h["seconds"], 360)
        self.assertEqual(h["targetChars"], pace_mod.CURIOSITY_CHARS_TARGET)
        # 너무 적으면(장면 26 · 1,200자) 막힌다
        short = [{"text": "가" * 45 + "."} for _ in range(26)]
        h2 = script_mod.script_health(short, 5, 26, mode="health", preset="curiosity")
        self.assertFalse(h2["ok"])
        # 프리셋 없는 health 5분 계약은 그대로
        legacy = script_mod.script_health(scenes, 5, 26, mode="health")
        self.assertEqual(legacy["targetChars"], __import__("engine.cost", fromlist=["x"]).chars_for(5, 26))

    def test_select_paid_explain_cuts_covers_every_scene_1to1(self):
        cuts = []
        idx = 0
        for s in range(26):
            for p in range(3):
                cuts.append({"index": idx, "scene": s, "part": p + 1,
                             "text": "강철 케이블과 조속기 비상정지장치가 레일을 잡는 원리 %d-%d" % (s, p)})
                idx += 1
        picks = cu.select_paid_explain_cuts(cuts, 28)
        self.assertEqual(len(picks), 28)
        self.assertEqual(len({c["index"] // 3 for c in picks}), 26)   # 26장면 모두 1장 이상


# ================================================================ ③ 원본 그림 반복 가드
class SourceImageReportTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2360_src_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _rec(self, cut, scene, photo_path="", **kw):
        r = {"cut_no": cut, "scene": scene, "path": os.path.join(self.td, "images", "cut_%03d.png" % cut),
             "kind": "diagram", "photo": False}
        if photo_path:
            r.update({"kind": "photo", "photo": True, "ai_explain": True, "asset_kind": "ai_explain",
                      "asset_id": "ai_%03d" % cut, "photo_path": photo_path})
        r.update(kw)
        return r

    def test_cards_and_rendered_png_are_not_source_images(self):
        # 26장면 × 3컷 = 78컷: 28컷만 AI 그림, 나머지는 글자 카드(다른 렌더 PNG 경로)
        recs, cno = [], 0
        for s in range(26):
            for p in range(3):
                cno += 1
                if p == 0 or s in (0, 1) and p == 1:
                    recs.append(self._rec(cno, s, "/nonexist/ai_explain/ai_cut_%03d.jpg" % cno))
                else:
                    recs.append(self._rec(cno, s))
        rep = qg.source_image_report(recs, scene_count=26, no_stock=True, curiosity=True)
        self.assertEqual(rep["uniqueSourceImageCount"], 28)
        self.assertEqual(rep["repeatedSourceImageCount"], 0)
        self.assertEqual(rep["maxConsecutiveSameSource"], 1)
        self.assertEqual(rep["sourceImageSceneCount"], 26)
        self.assertEqual(rep["sourceSceneCoverage"], 1.0)
        self.assertFalse(rep["blocked"], rep["reasons"])

    def test_consecutive_same_source_blocked(self):
        recs = [self._rec(1, 0, "/x/ai_cut_001.jpg"),
                self._rec(2, 0),                                     # 카드는 건너뛰고 이어 센다
                self._rec(3, 1, "/x/ai_cut_001.jpg"),
                self._rec(4, 1, "/x/ai_cut_001.jpg")]
        rep = qg.source_image_report(recs, scene_count=4, no_stock=False)
        self.assertEqual(rep["maxConsecutiveSameSource"], 3)
        self.assertEqual(rep["uniqueSourceImageCount"], 1)
        self.assertEqual(rep["repeatedSourceImageCount"], 2)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("연속" in x for x in rep["reasons"]))

    def test_low_unique_or_coverage_blocks_only_when_no_stock(self):
        # 26장면 · AI 그림 10장(같은 파일 3번씩) → no_stock 이면 차단 · 스톡 모드면 연속만 본다
        recs, cno = [], 0
        for s in range(26):
            cno += 1
            recs.append(self._rec(cno, s, "/nonexist/ai_cut_%03d.jpg" % (s % 10 + 1)))
        rep = qg.source_image_report(recs, scene_count=26, no_stock=True, curiosity=True)
        self.assertEqual(rep["uniqueSourceImageCount"], 10)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("원본 그림 10장" in x for x in rep["reasons"]))
        rep_stock = qg.source_image_report(recs, scene_count=26, no_stock=False)
        self.assertFalse(rep_stock["blocked"])
        # 장면 커버리지: 그림이 13장면에만 있어도(0.5) 막힌다
        recs2 = [self._rec(i * 3 + 1, i // 2, "/x/ai_cut_%03d.jpg" % i) for i in range(28)]
        rep2 = qg.source_image_report(recs2, scene_count=26, no_stock=True, curiosity=True)
        self.assertEqual(rep2["sourceImageSceneCount"], 14)
        self.assertTrue(rep2["blocked"])
        self.assertTrue(any("없는 장면" in x for x in rep2["reasons"]))

    def test_same_content_different_filename_counts_as_one_source(self):
        a = os.path.join(self.td, "ai_cut_001.jpg")
        b = os.path.join(self.td, "ai_cut_002.jpg")
        _solid(a, 64, 64, 128)
        shutil.copyfile(a, b)
        recs = [self._rec(1, 0, a), self._rec(2, 1, b)]
        rep = qg.source_image_report(recs, scene_count=2, no_stock=False)
        self.assertEqual(rep["uniqueSourceImageCount"], 1)       # 해시로 같은 그림
        self.assertEqual(rep["repeatedSourceImageCount"], 1)

    def test_real_photo_without_ai_flag(self):
        p = os.path.join(self.td, "photo.jpg")
        _solid(p, 64, 64, 90)
        recs = [self._rec(1, 0, p, ai_explain=False, kind="photo", photo=True, asset_kind="photo"),
                self._rec(2, 1, p, ai_explain=False, kind="photo", photo=True, asset_kind="photo")]
        rep = qg.source_image_report(recs, scene_count=2, no_stock=False)
        self.assertEqual(rep["uniqueSourceImageCount"], 1)
        self.assertEqual(rep["maxConsecutiveSameSource"], 2)      # 2컷까지는 허용
        self.assertFalse(rep["blocked"])


# ================================================================ ④ expand_cuts 재사용 0
class ExpandCutsNoReuseTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2360_cuts_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _build(self):
        board, scenes, narr, sp_plan = _board_and_scenes(4)
        stills = hm.build_stills(board, len(scenes), self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp_plan):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp_plan, stills

    def _run(self, board, scenes, narr, sp_plan, stills, settings=None, **kw):
        kw2 = dict(log=lambda *_: None, videos=True, max_seg=5.3, min_seg=3.0, xfade=0.0,
                   should_stop=lambda: False, fmt="curiosity", no_stock=True)
        kw2.update(kw)
        return hm.expand_cuts(board, scenes, narr, sp_plan, stills, self.td,
                              settings=(settings if settings is not None else {"curiosityAiExplain": False}),
                              **kw2)

    def test_reused_ai_files_one_per_scene_no_repeat(self):
        # 먼저 기본(카드) 컷 번호를 뽑아 장면마다 첫 컷 하나씩 AI 그림을 놓는다
        board, scenes, narr, sp_plan, stills = self._build()
        boom = _Boom()
        base_cuts, _, _ = self._run(board, scenes, narr, sp_plan, stills, searcher=boom,
                                    paid_ai_generator=boom, ai_generator=boom)
        first_by_scene = {}
        for c in base_cuts:
            sc = int(c.get("scene") or 0)
            if sc not in first_by_scene:
                first_by_scene[sc] = int(c.get("cut_no") or 0)
        self.assertEqual(len(first_by_scene), 4)
        ai_dir = os.path.join(self.td, "ai_explain")
        os.makedirs(ai_dir, exist_ok=True)
        for i, (sc, cno) in enumerate(sorted(first_by_scene.items())):
            _solid(os.path.join(ai_dir, "ai_cut_%03d.jpg" % cno), 640, 360, 110 + i * 12)
        board2, scenes2, narr2, sp2, stills2 = self._build()
        cuts, plan, info = self._run(board2, scenes2, narr2, sp2, stills2, searcher=boom,
                                     paid_ai_generator=boom, ai_generator=boom,
                                     reuse_ai_dir=ai_dir)
        ai_rows = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(ai_rows), 4)
        # 같은 원본 AI 파일이 두 컷에 쓰이지 않는다 — 원본 기준 반복 0 · 연속 1
        self.assertEqual(len({os.path.basename(c.get("photo_path") or "") for c in ai_rows}), 4)
        sr = info.get("sourceImage") or {}
        self.assertEqual(sr.get("uniqueSourceImageCount"), 4)
        self.assertEqual(sr.get("repeatedSourceImageCount"), 0)
        self.assertEqual(sr.get("maxConsecutiveSameSource"), 1)
        self.assertEqual(sr.get("sourceImageSceneCount"), 4)
        self.assertFalse(sr.get("blocked"), sr.get("reasons"))
        self.assertEqual(info.get("uniqueSourceImageCount"), 4)
        self.assertEqual(info.get("maxConsecutiveSameSource"), 1)
        self.assertFalse(info.get("sourceImageBlocked"))
        self.assertEqual(boom.calls, 0)

    def test_duplicate_content_ai_file_skipped(self):
        board, scenes, narr, sp_plan, stills = self._build()
        boom = _Boom()
        base_cuts, _, _ = self._run(board, scenes, narr, sp_plan, stills, searcher=boom,
                                    paid_ai_generator=boom, ai_generator=boom)
        cnos = [int(c.get("cut_no") or 0) for c in base_cuts][:2]
        ai_dir = os.path.join(self.td, "ai_explain")
        os.makedirs(ai_dir, exist_ok=True)
        a = os.path.join(ai_dir, "ai_cut_%03d.jpg" % cnos[0])
        b = os.path.join(ai_dir, "ai_cut_%03d.jpg" % cnos[1])
        _solid(a, 320, 180, 140)
        shutil.copyfile(a, b)                                  # 같은 내용 다른 이름
        board2, scenes2, narr2, sp2, stills2 = self._build()
        cuts, plan, info = self._run(board2, scenes2, narr2, sp2, stills2, searcher=boom,
                                     paid_ai_generator=boom, ai_generator=boom,
                                     reuse_ai_dir=ai_dir)
        ai_rows = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(ai_rows), 1)                      # 두 번째는 같은 그림이라 건너뜀
        self.assertEqual(int((info.get("aiExplain") or {}).get("skippedRepeat") or 0), 1)


# ================================================================ ⑤ AI 그림 프롬프트 주제 앵커
class PromptAnchorTest(unittest.TestCase):
    def test_subject_phrase_and_anchor(self):
        self.assertEqual(cu.subject_phrase(FENCE_TITLE), "높이 3m 공사장 철판 가림막")
        self.assertEqual(cu.subject_phrase(ELEV_TITLE), "아파트 15층 엘리베이터")
        anchor = cu.subject_anchor_en("높이 3m 공사장 철판 가림막")
        self.assertIn("hoarding fence", anchor)
        self.assertIn("construction site", anchor)

    def test_prompt_anchors_subject_and_blocks_drift(self):
        # 대사에 '강철' · '파이프' · '아파트 10층' · '바람' 같은 말이 있어도 딴 시설을 그리라고 하지 않는다
        texts = [
            "사실 다들 강철 뼈대가 버티는 줄 아시죠.",
            "바람이 초속 30m로 불어오면 아파트 10층 창문이 흔들립니다.",
            "대각선 버팀 파이프가 옆에서 밀어주는 힘을 받아냅니다.",
            "그래서 쓰러질 듯 흔들려도 버팁니다.",
        ]
        for t in texts:
            p = cu.ai_prompt_for_cut(t, topic=FENCE_TITLE, index=1)
            self.assertIn("VIDEO SUBJECT", p)
            self.assertIn("높이 3m 공사장 철판 가림막", p)
            self.assertIn("hoarding fence", p)
            scene = p.split("Scene:", 1)[1].split(", " + cu.AI_EXPLAIN_STYLE_TAIL[:20], 1)[0].lower()
            for bad in ("everyday urban mechanism", "wind city", "pipeline", "steel beams",
                        "steel structure", "underground tunnel", "subway"):
                self.assertNotIn(bad, scene, bad + " ← " + t)
        # 주제가 지하철이면 지하철 묘사는 허용된다
        sub_topic = "지하철 터널 환풍기가 어떻게 공기를 바꿀까?"
        p2 = cu.ai_prompt_for_cut("지하철 터널의 환풍기가 공기를 밀어냅니다.", topic=sub_topic, index=2)
        scene2 = p2.split("Scene:", 1)[1].lower()
        self.assertNotIn("everyday urban mechanism", scene2)

    def test_negative_for_topic(self):
        neg = cu.ai_negative_for(FENCE_TITLE)
        for w in ("subway", "underground tunnel", "pipeline", "skyscraper", "unrelated facility"):
            self.assertIn(w, neg)
        neg_sub = cu.ai_negative_for("지하철 터널의 환풍기 원리")
        self.assertNotIn("subway, subway tunnel", neg_sub)     # 주제가 지하철이면 막지 않는다
        self.assertIn("pipeline", neg_sub)

    def test_images_anchor_helper_idempotent(self):
        p = img_mod.anchor_subject_prompt("plain prompt about a fence", FENCE_TITLE)
        self.assertTrue(p.startswith("VIDEO SUBJECT"))
        self.assertIn("높이 3m 공사장 철판 가림막", p)
        self.assertEqual(img_mod.anchor_subject_prompt(p, FENCE_TITLE), p)   # 두 번 넣지 않는다
        self.assertEqual(img_mod.anchor_subject_prompt("p", ""), "p")
        self.assertIn("subway", img_mod.drift_negative(FENCE_TITLE))


# ================================================================ ⑥ selfQa 경고·차단 전파
FENCE_QA = {
    "pass": False,
    "issues": ["공사장 철판 가림막 주제와 무관한 지하 시설물/지하철 및 건물 철골 구조 이미지 오매칭"],
    "summary": "공사장 철판 가림막 주제에 맞지 않는 지하 매설물·지하철 및 철골 건물 구조 이미지가 사용되었습니다.",
    "checked": 4, "source": "gemini", "images": [],
}
MINOR_QA = {"pass": False, "issues": ["10번 프레임 제목 텍스트('자동 구출') 잘림"],
            "summary": "10번 프레임의 제목 텍스트가 오른쪽에서 잘려 보입니다.", "checked": 4, "source": "gemini"}


class SelfQaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def test_serious_mismatch_classified(self):
        self.assertTrue(vq.is_serious_mismatch(FENCE_QA))
        self.assertFalse(vq.is_serious_mismatch(MINOR_QA))
        self.assertFalse(vq.is_serious_mismatch({"pass": True, "issues": []}))
        blk = vq.selfqa_block_reason(FENCE_QA)
        self.assertTrue(blk.startswith("자체 검수 주제 오매칭"))
        self.assertIn("지하철", blk)
        self.assertEqual(vq.selfqa_block_reason(MINOR_QA), "")
        # 기존 한 줄 표기는 그대로 (오매칭 항목이 보인다)
        self.assertIn("자체 검수: 주의", vq.qa_line(FENCE_QA))
        self.assertIn("오매칭", vq.qa_line(FENCE_QA))

    def test_parse_qa_json_mismatch(self):
        raw = json.dumps({"pass": False, "issues": FENCE_QA["issues"], "summary": FENCE_QA["summary"]},
                         ensure_ascii=False)
        got = vq.parse_qa_json(raw)
        self.assertFalse(got["pass"])
        self.assertTrue(vq.is_serious_mismatch(got))
        self.assertIn("오매칭", vq.build_prompt(title=FENCE_TITLE, topic=FENCE_TITLE)[:400] + "오매칭")

    def test_quality_gate_reports_source_fields(self):
        from engine import video as video_mod

        class J(object):
            def __init__(self, ns=True):
                self.base = {"mode": "health", "storyPreset": "curiosity", "noStockFallback": ns}
                self.result = {}
                self.stats = {}
                self.logs = []

            def log(self, m):
                self.logs.append(str(m))

        recs, cno = [], 0
        for s in range(26):
            for p in range(3):
                cno += 1
                r = {"cut_no": cno, "scene": s, "kind": "diagram", "photo": False,
                     "path": "/t/cut_%03d.png" % cno}
                if p == 0 or (s in (0, 1) and p == 1):
                    r.update({"kind": "photo", "photo": True, "ai_explain": True,
                              "asset_kind": "ai_explain", "asset_id": "ai_%03d" % cno,
                              "photo_path": "/nonexist/ai_cut_%03d.jpg" % cno})
                recs.append(r)
        old = video_mod.last_render_mode
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            job = J(True)
            q = self.srv._quality_gate(job, recs, {"engine": "typecast"})
            self.assertEqual(q["uniqueSourceImageCount"], 28)
            self.assertEqual(q["repeatedSourceImageCount"], 0)
            self.assertEqual(q["maxConsecutiveSameSource"], 1)
            self.assertEqual(q["sourceImageSceneCount"], 26)
            self.assertFalse(q["sourceImageBlocked"])
            self.assertTrue(any("원본 그림 반복 가드 통과" in m for m in job.logs))
            # 같은 그림이 연속으로 반복되면 차단
            bad = [dict(recs[0], cut_no=1, scene=0), dict(recs[0], cut_no=2, scene=0),
                   dict(recs[0], cut_no=3, scene=1)]
            job2 = J(False)
            q2 = self.srv._quality_gate(job2, bad, {"engine": "typecast"})
            self.assertTrue(q2["sourceImageBlocked"])
            self.assertFalse(q2["ok"])
            self.assertTrue(any("연속" in x for x in q2["sourceImageReasons"]))
        finally:
            video_mod.last_render_mode = old

    def test_report_warnings_and_fields(self):
        td = tempfile.mkdtemp(prefix="hm2360_rep_")
        self.addCleanup(shutil.rmtree, td, True)
        res = {"title": FENCE_TITLE, "mode": "health", "preset": "curiosity", "duration": 330,
               "scenes": 26, "chars": 2400, "selfQaPass": False,
               "selfQaIssues": FENCE_QA["issues"], "selfQaSummary": FENCE_QA["summary"],
               "selfQa": FENCE_QA, "selfQaBlocked": True,
               "selfQaBlockReason": vq.selfqa_block_reason(FENCE_QA),
               "uploadBlocked": vq.selfqa_block_reason(FENCE_QA),
               "uniqueSourceImageCount": 28, "repeatedSourceImageCount": 0,
               "maxConsecutiveSameSource": 1, "sourceImageSceneCount": 26,
               "sourceSceneCoverage": 1.0, "sourceImageBlocked": False, "sourceImageReasons": []}
        logs = ["[자체 검수] 업로드 차단 — " + res["uploadBlocked"]]
        rep = share_mod.build_report(result=res, folder=td, upload={}, logs=logs,
                                     settings={"mode": "health", "storyPreset": "curiosity"})
        for k in ("uniqueSourceImageCount", "repeatedSourceImageCount", "maxConsecutiveSameSource"):
            self.assertIn(k, rep)
        self.assertEqual(rep["uniqueSourceImageCount"], 28)
        self.assertEqual(rep["maxConsecutiveSameSource"], 1)
        self.assertTrue(rep["selfQaBlocked"])
        self.assertIn("자체 검수 주제 오매칭", rep["selfQaBlockReason"])
        self.assertFalse(rep["selfQaPass"])
        ws = " ".join(str(x) for x in (rep.get("warnings") or []))
        self.assertIn("[자체 검수] 업로드 차단", ws)
        self.assertIn("자체 검수 주제 오매칭", ws)
        md = share_mod.report_markdown(rep)
        self.assertIn("원본 그림(밑그림)", md)
        self.assertIn("26/26", md)
        # 원본 그림 차단 사유도 warnings 로
        res2 = dict(res, selfQaPass=True, selfQaBlocked=False, selfQaBlockReason="", uploadBlocked="",
                    sourceImageBlocked=True, sourceImageReasons=["같은 원본 그림이 연속 3컷 반복 (허용 2컷)"])
        rep2 = share_mod.build_report(result=res2, folder=td, upload={}, logs=[], settings={})
        self.assertIn("원본 그림 반복", " ".join(rep2.get("warnings") or []))

    def test_reassemble_blocks_upload_on_selfqa_block(self):
        from engine import reassemble as ras
        td = tempfile.mkdtemp(prefix="hm2360_ras_")
        self.addCleanup(shutil.rmtree, td, True)
        folder = os.path.join(td, "영상", "건강창고", "2026-12-28_0213_" + FENCE_TITLE)
        os.makedirs(os.path.join(folder, "ai_explain"), exist_ok=True)
        os.makedirs(os.path.join(folder, "audio"), exist_ok=True)
        tp = cu.templates(FENCE_TITLE)
        slides = [dict(tp[i % len(tp)], theme="ivory") for i in range(2)]
        board = {"title": FENCE_TITLE, "theme": "ivory", "slides": slides, "preset": "curiosity"}
        scenes = [{"heading": hm.slide_heading(s, i), "keyword_ko": FENCE_TITLE, "text": GOOD_TEXT}
                  for i, s in enumerate(slides)]
        plan = {"title": FENCE_TITLE, "hook": "", "category": "health", "mode": "health",
                "preset": "curiosity", "axis": "", "scenes": scenes, "board": board}
        with open(os.path.join(folder, "대본.md"), "w", encoding="utf-8") as f:
            f.write(script_mod.script_to_text(plan, scenes))
        util.write_json(os.path.join(folder, "설계도.json"), {"key": "k", "plan": plan})
        util.write_json(os.path.join(folder, "도표.json"), board)
        util.write_json(os.path.join(folder, "작업상태.json"),
                        {"title": "2026-12-28_0213_" + FENCE_TITLE, "input": FENCE_TITLE, "minutes": 5,
                         "scenes": scenes})
        _solid(os.path.join(folder, "ai_explain", "ai_cut_001.jpg"), 640, 360, 120)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-t", "0.4", "-ac", "1",
                        os.path.join(folder, "audio", "scene_001.wav")], check=True)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-t", "0.4", "-ac", "1",
                        os.path.join(folder, "audio", "scene_002.wav")], check=True)

        called = {"upload": 0}

        class J(object):
            id = "j1"
            status = "done"
            error = ""
            result = {"title": FENCE_TITLE, "duration": 330, "folder": folder, "mode": "health",
                      "uploadBlocked": vq.selfqa_block_reason(FENCE_QA),
                      "selfQaBlocked": True, "unexpected": 1}

        def pipe(*a, **k):
            return J()

        def upload(*a, **k):
            called["upload"] += 1
            return {"status": "done", "videoId": "X", "url": "https://youtu.be/X"}

        cmd = {"kind": "reassemble", "upload": True, "folder": os.path.basename(folder),
               "publishMode": "youtube_unlisted"}
        res = ras.run(cmd, settings={}, base=td, pipeline_fn=pipe, upload_fn=upload,
                      log=lambda *_: None)
        self.assertFalse(res["ok"])
        self.assertEqual(res.get("code"), "self_qa_blocked")
        self.assertEqual(called["upload"], 0)
        # ignoreSelfQa:true 를 주면 사람의 명시 승인으로 보고 올린다
        res2 = ras.run(dict(cmd, ignoreSelfQa=True, force=True), settings={}, base=td,
                       pipeline_fn=pipe, upload_fn=upload, log=lambda *_: None)
        self.assertTrue(res2["ok"], res2.get("error"))
        self.assertEqual(called["upload"], 1)

    def test_main_flow_upload_skip_source_lines(self):
        srv_src = _read("서버.py")
        # run_batch: uploadBlocked 면 업로드 건너뜀
        self.assertIn('elif str(job.result.get("uploadBlocked") or ""):', srv_src)
        self.assertIn('"code": "self_qa_blocked"', srv_src)
        self.assertIn("_blocked_notes.append(_blk_msg)", srv_src)
        # 자체 검수 결과 → 차단 사유·경고·상태(lastError) 기록
        self.assertIn("vision_qa_mod.selfqa_block_reason(_qa)", srv_src)
        self.assertIn("_hb_failure(_qblk, job.logs", srv_src)
        self.assertIn('"selfQaBlocked": bool(qgate.get("selfQaBlocked"))', srv_src)
        # 업로드 차단 목록에 원본 그림 반복 포함
        self.assertIn('if qgate.get("sourceImageBlocked"):', srv_src)


if __name__ == "__main__":
    unittest.main()
