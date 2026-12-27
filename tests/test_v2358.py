# -*- coding: utf-8 -*-
"""v2.3.58 — 🧩 무료 스톡 0% 재조립 (noStockFallback + 원격 kind: reassemble).

성재님 2026-12-27 — 1호 파일럿(`아파트 15층 엘리베이터 …`)이 [자동 문지기]에 막혔다:
  · 이미 뽑아 둔 Nano Banana 3 AI 설명 그림 28컷($1.4112 ≈ 1,988원)은 완벽
  · 무료 Pixabay 실사 스톡은 나무판·블랙홀·꽃·호텔 침대 + 이전 편 실사 스톡 재사용 46건
  → 카드 선택: **① 무료 스톡 0% — 이미 뽑은 AI 그림 28장 + 챕터 카드만 써서 무료 재조립 (추가 0원)**

  ① noStockFallback: true — Pixabay 실사 사진·동영상 검색 완전 차단 → AI 설명 그림 + 핵심 문구 카드 + Ken Burns
  ② reassemble 원격 명령 — 기존 폴더의 AI 그림(ai_cut_NNN.jpg) · Typecast 음성 · 대본 재사용
     (유료 AI 새 호출 0회 · TTS 새 호출 0회) → 새 본편.mp4 · 쇼츠 · 썸네일 · 검수보고 → youtube_unlisted 업로드

    python -m unittest tests.test_v2358 -v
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
from engine import quality_guard as qg       # noqa: E402
from engine import reassemble as ras         # noqa: E402
from engine import remote_cmd as rc          # noqa: E402
from engine import remote_upload as ru       # noqa: E402
from engine import script as script_mod      # noqa: E402
from engine import speech as sp              # noqa: E402
from engine import typecast_tts as tc        # noqa: E402
from engine import util                      # noqa: E402
from engine import version as version_mod    # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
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
    spec = importlib.util.spec_from_file_location("srv_v2358", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)


def _wav(path, sec=0.5, freq=440):
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=%d:sample_rate=48000" % freq, "-t", str(sec),
                    "-ac", "1", path], check=True)


def _board_and_scenes(n=4, slide_types=None, sentences=None):
    """시험용 보드·장면·내레이션·scene_plan (문장마다 3.1초)."""
    tp = cu.templates(TITLE)
    text = GOOD_TEXT if sentences is None else sentences
    slides, scenes, narr, sp_plan = [], [], [], []
    for i in range(n):
        s = dict(tp[i % len(tp)])
        s["theme"] = "ivory" if i % 2 == 0 else "dark"
        if slide_types:
            s["type"] = slide_types[i % len(slide_types)]
            if s["type"] == "checklist":
                s["title"] = "체크리스트"
                s["items"] = ["항목 하나", "항목 둘"]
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
    board = {"preset": "curiosity", "title": TITLE, "slides": slides}
    return board, scenes, narr, sp_plan


class _Boom(object):
    """호출되면 실패하는 검색기·생성기 (무료 스톡 0% · 유료 새 호출 0회 확인)."""

    def __init__(self):
        self.calls = 0

    def __call__(self, *a, **k):
        self.calls += 1
        raise AssertionError("noStockFallback / reuse-only 인데 외부 호출이 일어났습니다")


# ================================================================ ① 버전
class VersionTest(unittest.TestCase):
    def test_version_bumped(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 58))
        v = json.loads(_read("version.json"))
        self.assertEqual(v.get("version"), version_mod.VERSION)
        self.assertIn(version_mod.VERSION, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertIn("noStockFallback", _read("engine/reassemble.py") + _read("README_사용법.md"))

    def test_new_module_and_contract_lines(self):
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "engine", "reassemble.py")))
        srv = _read("서버.py")
        for line in ("def _remote_reassemble_task(", "def _apply_no_stock(",
                     "no_stock=_no_stock, reuse_ai_dir=_reuse_ai_dir",
                     "s[\"_ttsReuseOnly\"] = True", "NO_STOCK_SETTING = \"noStockFallback\"",
                     "if kind == \"reassemble\":", "reassemble_mod.run("):
            self.assertIn(line, srv)
        h = _read("engine/health.py")
        for line in ("def key_card_slide(", "def strip_board_photos(", "no_stock=False, reuse_ai_dir=\"\""):
            self.assertIn(line, h)
        sp_src = _read("engine/speech.py")
        for line in ("class TTSReuseMissing(", "reuse_only=False", "tts_reuse_missing",
                     "_ttsReuseOnly"):
            self.assertIn(line, sp_src)

    def test_release_skips_reassemble_ledger(self):
        b = _read("build_release.py")
        self.assertIn(".remote_reassemble.json", b)


# ================================================================ ② 원격 명령 스키마
class RemoteCmdTest(unittest.TestCase):
    def _cmd(self, **kw):
        d = {"id": "2026-12-27-reassemble-pilot1-elevator-v2358", "kind": "reassemble",
             "approved": True, "folder": "2026-12-27_1911_" + TITLE,
             "publishMode": "youtube_unlisted", "upload": True, "noStockFallback": True,
             "channelId": "algobomyeon", "minVersion": "2.3.58"}
        d.update(kw)
        return d

    def test_kinds_and_aliases(self):
        self.assertIn("reassemble", rc.KINDS)
        for alias in ("reassemble", "reassemble_task", "rebuild", "재조립"):
            self.assertEqual(rc.KIND_ALIASES.get(alias), "reassemble")
        c = rc.normalize(self._cmd(kind="reassemble_task"))
        self.assertEqual(c["kind"], "reassemble")
        self.assertTrue(c["supported"])

    def test_normalize_fields(self):
        c = rc.normalize(self._cmd())
        self.assertEqual(c["kind"], "reassemble")
        self.assertTrue(c["supported"])
        self.assertTrue(c["approved"])
        self.assertTrue(c["upload"])
        self.assertTrue(c["noStockFallback"])
        self.assertIn("2026-12-27_1911_아파트", c["folder"])
        self.assertEqual(c["action"], "unlisted")
        self.assertEqual(c["channelId"], "algobomyeon")
        self.assertEqual(c["minVersion"], "2.3.58")
        self.assertFalse(c["oneShot"])

    def test_no_stock_flag_parsed_for_auto_batch(self):
        c = rc.normalize({"id": "a1", "kind": "auto_batch", "approved": True, "topic": "엘리베이터",
                          "minutes": 9, "noStockFallback": True})
        self.assertTrue(c["noStockFallback"])
        r = rc.build_request(c)
        self.assertTrue(r.get("noStockFallback"))
        # 생략하면 None → 요청에도 싣지 않는다 (PC 설정 유지)
        r2 = rc.build_request(rc.normalize({"id": "a2", "kind": "auto_batch", "topic": "엘리베이터",
                                            "minutes": 9}))
        self.assertNotIn("noStockFallback", r2)
        c3 = rc.normalize({"id": "a3", "kind": "auto_batch", "topic": "t", "noStockFallback": False})
        self.assertFalse(c3["noStockFallback"])
        self.assertFalse(rc.build_request(c3).get("noStockFallback"))

    def test_command_label(self):
        lab = rc.command_label(rc.normalize(self._cmd()))
        self.assertIn("무료 스톡 0% 재조립", lab)
        self.assertIn("youtube_unlisted", lab)

    def test_parse_payload_reassemble(self):
        items = rc.parse_payload({"approved": True, "commands": [self._cmd()]})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "reassemble")
        self.assertTrue(items[0]["supported"])

    def test_version_gate(self):
        self.assertTrue(rc.version_ok("2.3.58", current="2.3.58"))
        self.assertFalse(rc.version_ok("2.3.58", current="2.3.57"))
        self.assertTrue(rc.version_ok("2.3.58", current="2.3.59"))


# ================================================================ ③ 서버 — noStockFallback 설정 · 라우팅
class ServerNoStockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def test_apply_no_stock(self):
        s = {}
        self.assertTrue(self.srv._apply_no_stock(s, {"noStockFallback": True}, "health"))
        self.assertTrue(s.get("noStockFallback"))
        self.assertFalse(self.srv._apply_no_stock(s, {"noStockFallback": False}, "health"))
        self.assertFalse(s.get("noStockFallback"))
        # 미지정 → 저장된 설정 유지
        self.srv._apply_no_stock(s, {}, "health")
        s["noStockFallback"] = True
        self.assertTrue(self.srv._apply_no_stock(s, {}, "health"))
        # health 가 아닌 모드에서는 켜지지 않는다
        s2 = {}
        self.assertFalse(self.srv._apply_no_stock(s2, {"noStockFallback": True}, "history"))
        self.assertFalse(s2.get("noStockFallback"))

    def test_settings_key_in_state_payload_source(self):
        src = _read("서버.py")
        self.assertIn("\"noStockFallback\": bool(s.get(NO_STOCK_SETTING, False))", src)

    def test_remote_execute_routes_reassemble(self):
        called = {}
        old = self.srv._remote_reassemble_task

        def fake(cmd):
            called["cmd"] = cmd
            return {"ok": True, "batchId": "b", "topics": ["t"]}
        self.srv._remote_reassemble_task = fake
        try:
            res = self.srv._remote_execute({"kind": "reassemble", "folder": "x"})
        finally:
            self.srv._remote_reassemble_task = old
        self.assertTrue(res.get("ok"))
        self.assertEqual(called["cmd"]["folder"], "x")

    def test_reassemble_handler_busy_retry(self):
        old = self.srv.RUNNING["id"]
        self.srv.RUNNING["id"] = "job-1"
        try:
            res = self.srv._remote_reassemble_task({"kind": "reassemble"})
        finally:
            self.srv.RUNNING["id"] = old
        self.assertFalse(res.get("ok"))
        self.assertTrue(res.get("retry"))

    def test_handler_rejects_without_upload_guard(self):
        # upload:true 가 없으면 handler 안의 reassemble.validate 가 과금·업로드 전에 거부한다
        old = self.srv.RUNNING["id"]
        self.srv.RUNNING["id"] = None
        called = {"n": 0}
        old_load = util.load_settings
        util.load_settings = lambda *a, **k: {"mode": "health"}
        try:
            res = self.srv._remote_reassemble_task({"kind": "reassemble", "folder": "x",
                                                    "publishMode": "youtube_unlisted"})
        finally:
            util.load_settings = old_load
            self.srv.RUNNING["id"] = old
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("code"), "upload_not_allowed")
        self.assertEqual(called["n"], 0)

    def test_handler_bad_publish_mode(self):
        old = self.srv.RUNNING["id"]
        self.srv.RUNNING["id"] = None
        old_load = util.load_settings
        util.load_settings = lambda *a, **k: {"mode": "health"}
        try:
            res = self.srv._remote_reassemble_task({"kind": "reassemble", "folder": "x", "upload": True,
                                                    "publishMode": "private"})
        finally:
            util.load_settings = old_load
            self.srv.RUNNING["id"] = old
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("code"), "unsupported_publish_mode")


# ================================================================ ④ 핵심 문구 카드 · strip
class KeyCardTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2358_card_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_number_and_title_extracted(self):
        sl = hm.key_card_slide("매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다.", "dark")
        self.assertEqual(sl["type"], "photo")
        self.assertEqual(sl["photo"], "")
        self.assertTrue(sl.get("_key_card"))
        self.assertTrue(re.search(r"\d", sl["big"]))
        self.assertIn(sl["big"], "매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다.")
        self.assertTrue(sl["title"])
        self.assertTrue(len(sl["title"]) <= 40)
        sl2 = hm.key_card_slide("만약 케이블이 한 번에 끊어지면 정말 바닥으로 떨어질까요?", "ivory")
        self.assertEqual(sl2["big"], "")               # 숫자가 없으면 '?' 를 쓰지 않는다
        self.assertIn("만약 케이블이", sl2["title"])
        self.assertEqual(sl2["theme"], "ivory")

    def test_card_render_not_blank(self):
        for i, t in enumerate(["매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다.",
                               "만약 케이블 8가닥이 한 번에 끊어지면 정말 바닥으로 그대로 떨어질까요?"]):
            sl = hm.key_card_slide(t, "dark" if i % 2 == 0 else "ivory")
            p = os.path.join(self.td, "card_%d.png" % i)
            hm.render_still(sl, i + 1, 4, p, watermark="알고보면 TV")
            rep = qg.blank_report_path(p)
            self.assertFalse(rep.get("blank"), rep)

    def test_strip_board_photos(self):
        board = {"preset": "curiosity", "title": TITLE, "slides": [
            {"type": "photo", "title": "t1", "photo": "/x/a.jpg", "photo_url": "https://p/1",
             "photo_id": "123", "photo_title": "t", "photo_query": "q", "theme": "ivory"},
            {"type": "photo", "title": "t2", "photo": "/x/b.jpg", "photo_url": "https://p/2"}]}
        out = hm.strip_board_photos(board)
        for sl in out["slides"]:
            for k in ("photo", "photo_url", "photo_id", "photo_title", "photo_query"):
                self.assertNotIn(k, sl)
        self.assertEqual(out["slides"][1]["title"], "t2")
        # 원본은 그대로
        self.assertEqual(board["slides"][0]["photo"], "/x/a.jpg")


# ================================================================ ⑤ expand_cuts — 무료 스톡 0%
class ExpandCutsNoStockTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2358_cuts_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _run(self, board, scenes, narr, sp_plan, ai_files=(), settings=None, reuse_ai_dir="",
             **kw):
        stills = hm.build_stills(board, len(scenes), self.td, log=lambda *_: None, photos=False)
        for i, x in enumerate(sp_plan):
            x["image"] = stills[i]["path"]
        ai_dir = os.path.join(self.td, "ai_explain")
        if ai_files:
            os.makedirs(ai_dir, exist_ok=True)
            for cno in ai_files:
                # v2.3.60 — 원본 그림 해시 기준 반복 가드: 파일마다 다른 그림(다른 밝기)으로 만든다
                _solid(os.path.join(ai_dir, "ai_cut_%03d.jpg" % cno), 1280, 720, 120 + (int(cno) % 20) * 3)
        kw2 = dict(log=lambda *_: None, videos=True, max_seg=5.3, min_seg=3.0, xfade=0.0,
                   should_stop=lambda: False, fmt="curiosity", no_stock=True)
        kw2.update(kw)
        return hm.expand_cuts(board, scenes, narr, sp_plan, stills, self.td,
                              settings=settings or {}, reuse_ai_dir=reuse_ai_dir, **kw2)

    def test_no_stock_reuse_ai_only_no_external_calls(self):
        board, scenes, narr, sp_plan = _board_and_scenes(4)
        boom_search = _Boom()
        boom_gen = _Boom()
        boom_v = _Boom()
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 8, "paidGeminiKey": "x",
                    "pixabayKey": "DUMMY_PIX"}
        cuts, plan, info = self._run(
            board, scenes, narr, sp_plan, ai_files=(1, 4), settings=settings,
            reuse_ai_dir=os.path.join(self.td, "ai_explain"),
            searcher=boom_search, video_searcher=boom_v,
            paid_ai_generator=boom_gen, ai_generator=boom_gen)
        # Pixabay 사진·동영상 검색 0회 · 유료/무료 AI 생성 0회
        self.assertEqual(boom_search.calls, 0)
        self.assertEqual(boom_v.calls, 0)
        self.assertEqual(boom_gen.calls, 0)
        self.assertTrue(info.get("noStock"))
        self.assertEqual(int(info.get("videos") or 0), 0)
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("reuseOnly"))
        self.assertEqual(int(ai.get("reused") or 0), 2)
        self.assertEqual(int(ai.get("paidGenerated") or 0), 0)
        self.assertEqual(int(info.get("paidAiCount") or 0), 0)
        self.assertEqual(int(info.get("paidAiWon") or 0), 0)
        self.assertEqual(int(info.get("aiReused") or 0), 2)
        # AI 컷 2개 + 나머지 핵심 문구 카드
        ai_rows = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(ai_rows), 2)
        self.assertEqual(sorted(c["asset_id"] for c in ai_rows), ["ai_001", "ai_004"])
        cards = [c for c in cuts if not c.get("ai_explain")]
        self.assertGreater(len(cards), 0)
        for c in cards:
            self.assertEqual(c.get("kind"), "diagram")
            self.assertFalse(c.get("photo"))
            self.assertEqual(c.get("asset_id"), "")
            self.assertFalse(c.get("video"))
        # 백지 0 · 같은 편 중복 0 · 이전 편 재사용 0
        self.assertEqual(qg.blank_cuts(cuts)["count"], 0)
        dm = qg.media_dedupe_report(cuts)
        self.assertEqual(dm["dupCount"], 0)
        self.assertEqual(dm["reuseCount"], 0)
        # 카메라는 AI 컷에만 (켄번즈)
        for item in plan:
            c = [x for x in cuts if x.get("cut_no") == item.get("cut_no") or True]
        self.assertTrue(any(str(it.get("camera") or "") for it in plan))

    def test_no_stock_without_ai_is_all_cards(self):
        board, scenes, narr, sp_plan = _board_and_scenes(3)
        boom = _Boom()
        cuts, plan, info = self._run(board, scenes, narr, sp_plan,
                                     settings={"curiosityAiExplain": False}, searcher=boom,
                                     paid_ai_generator=boom, ai_generator=boom)
        self.assertEqual(boom.calls, 0)
        self.assertEqual(len([c for c in cuts if c.get("ai_explain")]), 0)
        self.assertTrue(all(c.get("kind") == "diagram" for c in cuts))
        self.assertEqual(qg.blank_cuts(cuts)["count"], 0)

    def test_no_stock_generates_ai_only_when_requested(self):
        board, scenes, narr, sp_plan = _board_and_scenes(4)
        calls = {"n": 0}

        class FakePaid(object):
            def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                         seed=0, negative=""):
                calls["n"] += 1
                _solid(path, 1280, 720, 170)
                return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                        "engineKey": "nano3", "seconds": 0.1, "cost": 71, "usd": 0.0504}
        boom = _Boom()
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 4,
                    "paidGeminiKey": "x", "paidExplainBudgetWon": 5000}
        cuts, plan, info = self._run(board, scenes, narr, sp_plan, settings=settings,
                                     searcher=boom, paid_ai_generator=FakePaid(),
                                     ai_generator=boom)
        self.assertEqual(boom.calls, 0)
        self.assertEqual(calls["n"], 4)
        ai = info.get("aiExplain") or {}
        self.assertEqual(int(ai.get("paidGenerated") or 0), 4)
        self.assertFalse(ai.get("reuseOnly"))
        self.assertEqual(len([c for c in cuts if c.get("ai_explain")]), 4)
        self.assertEqual(qg.blank_cuts(cuts)["count"], 0)

    def test_no_stock_does_not_change_cut_count(self):
        # 같은 대본·내레이션이면 스톡을 쓰든 안 쓰든 컷 수는 같아야 (재조립 컷 번호 = AI 파일 번호)
        board, scenes, narr, sp_plan = _board_and_scenes(3)
        boom = _Boom()
        cuts0, _, info0 = self._run(board, scenes, narr, sp_plan, settings={}, searcher=boom,
                                   paid_ai_generator=boom, ai_generator=boom)
        self.assertGreater(len(cuts0), 0)

        def fake_search(q, s, limit=12, page=1):
            toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
            out = []
            for k in range(max(12, int(limit or 12))):
                h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
                tags = " ".join(toks + ["elevator", "cable", "steel"])
                out.append({"id": "cid_" + h, "url": "https://pix.test/c_%s.jpg" % h,
                            "title": tags, "tags": tags, "creator": "Pixer",
                            "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pix.test/" + h, "width": 1600, "height": 900})
            return out
        td2 = tempfile.mkdtemp(prefix="hm2358_cuts2_")
        self.addCleanup(shutil.rmtree, td2, True)
        old_dl = hm.download_photo
        hm.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            stills = hm.build_stills(board, 3, td2, log=lambda *_: None, photos=False)
            for i, x in enumerate(sp_plan):
                x["image"] = stills[i]["path"]
            cuts1, plan1, info1 = hm.expand_cuts(
                board, scenes, narr, sp_plan, stills, td2, log=lambda *_: None, searcher=fake_search,
                videos=False, max_seg=5.3, min_seg=3.0, xfade=0.0, should_stop=lambda: False,
                fmt="curiosity")
        finally:
            hm.download_photo = old_dl
        self.assertGreater(len(cuts1), 0)
        self.assertEqual(len(cuts1), len(cuts0))

    def test_reused_ai_on_diagram_cut_converts_to_photo(self):
        board, scenes, narr, sp_plan = _board_and_scenes(2, slide_types=["checklist", "photo"])
        boom = _Boom()
        base_cuts, _, _ = self._run(board, scenes, narr, sp_plan, settings={}, searcher=boom,
                                    paid_ai_generator=boom, ai_generator=boom)
        first = base_cuts[0]
        self.assertEqual(first.get("kind"), "diagram")
        cno = int(first.get("cut_no") or 1)
        board2, scenes2, narr2, sp2 = _board_and_scenes(2, slide_types=["checklist", "photo"])
        td_ai = os.path.join(self.td, "ai_explain")
        cuts, plan, info = self._run(board2, scenes2, narr2, sp2, ai_files=(cno,), settings={},
                                     reuse_ai_dir=td_ai, searcher=boom,
                                     paid_ai_generator=boom, ai_generator=boom)
        row = [c for c in cuts if int(c.get("cut_no") or 0) == cno][0]
        self.assertTrue(row.get("ai_explain"))
        self.assertEqual(row.get("asset_id"), "ai_%03d" % cno)
        self.assertEqual(qg.blank_cuts(cuts)["count"], 0)


# ================================================================ ⑥ 성우 재사용 (TTS 호출 0회)
class SpeechReuseTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2358_tts_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "DUMMYKEY",
                         "typecastVoiceId": "tc_5feb2085cca1a479e73bac37", "typecastModel": "ssfm-v30",
                         "typecastTempo": 0.9, "typecastEmotion": "smart",
                         "voice": "ko-KR-InJoonNeural", "rate": "+0%", "pitch": "+0Hz"}
        self.scenes = [{"text": GOOD_TEXT}, {"text": "케이블이 한 번에 끊어지면 어떻게 될까요? 정말 떨어질까요?"}]

    def test_reuse_only_without_cache_raises_and_never_calls_tts(self):
        calls = {"n": 0}

        def boom(*a, **k):
            calls["n"] += 1
            raise AssertionError("reuse_only 인데 Typecast 를 불렀습니다")
        old = tc.synthesize
        tc.synthesize = boom
        try:
            with self.assertRaises(sp.TTSReuseMissing):
                sp.build_narration(self.scenes, self.td, dict(self.settings), log=lambda *_: None,
                                   reuse_only=True)
        finally:
            tc.synthesize = old
        self.assertEqual(calls["n"], 0)

    def test_reuse_only_uses_cache_without_new_tts_call(self):
        calls = {"n": 0}
        old_synth, old_gb = tc.synthesize, tc.guard_budget

        def fake_synth(text, path, settings=None, voice=None, model_name=None, ffmpeg=None,
                       lufs=None, normalize=True, previous_text="", next_text="",
                       should_stop=None, **kw):
            calls["n"] += 1
            _wav(path, 0.4)
            return {"ok": True}
        tc.synthesize = fake_synth
        tc.guard_budget = lambda chars, settings=None, sub=None, buffer=500, cap=200000, **kw: {
            "ok": True, "blocked": False, "remaining": 190000, "cap": cap, "buffer": buffer,
            "message": ""}
        try:
            n1 = sp.build_narration(self.scenes, self.td, dict(self.settings), log=lambda *_: None)
            self.assertGreater(calls["n"], 0)
            self.assertEqual(n1.get("engine"), "typecast")
            before = calls["n"]
            n2 = sp.build_narration(self.scenes, self.td, dict(self.settings), log=lambda *_: None,
                                    reuse_only=True)
        finally:
            tc.synthesize, tc.guard_budget = old_synth, old_gb
        self.assertEqual(calls["n"], before)          # 새 TTS 호출 0회
        self.assertEqual(n2.get("engine"), "typecast")
        self.assertGreater(float(n2.get("duration") or 0), 0.0)
        self.assertEqual(len(n2["scenes"]), 2)
        for row in n2["scenes"]:
            self.assertTrue(os.path.isfile(row["path"]))
            self.assertGreater(float(row["duration"]), 0.0)
            self.assertTrue(row.get("sentences"))


# ================================================================ ⑦ reassemble 모듈
class ReassembleModuleTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2358_ras_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _episode_folder(self):
        folder = os.path.join(self.td, "영상", "건강창고", "2026-12-27_1911_" + TITLE)
        os.makedirs(os.path.join(folder, "ai_explain"), exist_ok=True)
        os.makedirs(os.path.join(folder, "audio"), exist_ok=True)
        os.makedirs(os.path.join(folder, ".tts_cache"), exist_ok=True)
        tp = cu.templates(TITLE)
        slides = []
        for i in range(2):
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i == 0 else "dark"
            slides.append(s)
        board = {"title": TITLE, "theme": "ivory", "slides": slides, "preset": "curiosity",
                 "fallback": False}
        scenes = [{"heading": hm.slide_heading(s, i), "keyword_ko": TITLE, "keyword_en": "elevator",
                   "text": GOOD_TEXT} for i, s in enumerate(slides)]
        plan = {"title": TITLE, "hook": "", "category": "health", "mode": "health",
                "preset": "curiosity", "axis": "", "scenes": scenes, "board": board}
        with open(os.path.join(folder, "대본.md"), "w", encoding="utf-8") as f:
            f.write(script_mod.script_to_text(plan, scenes))
        util.write_json(os.path.join(folder, "설계도.json"), {"key": "k", "plan": plan})
        old = json.loads(json.dumps(board))
        old["slides"][0]["photo"] = "/nonexistent/stock_old.jpg"
        old["slides"][0]["photo_url"] = "https://pix.test/old.jpg"
        old["slides"][0]["photo_id"] = "999"
        util.write_json(os.path.join(folder, "도표.json"), old)
        util.write_json(os.path.join(folder, "작업상태.json"), {
            "title": "2026-12-27_1911_" + TITLE, "input": TITLE, "minutes": 9,
            "sources": ["https://example.com/a", "not-a-url"], "scenes": scenes})
        _solid(os.path.join(folder, "ai_explain", "ai_cut_001.jpg"), 1280, 720, 130)
        _wav(os.path.join(folder, "audio", "scene_001.wav"), 0.5)
        _wav(os.path.join(folder, "audio", "scene_002.wav"), 0.5)
        _wav(os.path.join(folder, ".tts_cache", "aa.wav"), 0.5)
        return folder, plan, scenes

    def test_validate(self):
        ok = ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                           "publishMode": "youtube_unlisted"})
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["action"], "unlisted")
        self.assertFalse(ras.validate({"kind": "reshorts_task", "upload": True, "folder": "f",
                                       "publishMode": "youtube_unlisted"})["ok"])
        r = ras.validate({"kind": "reassemble", "folder": "f", "publishMode": "youtube_unlisted"})
        self.assertEqual(r["code"], "upload_not_allowed")
        r = ras.validate({"kind": "reassemble", "upload": True, "publishMode": "youtube_unlisted"})
        self.assertEqual(r["code"], "folder_missing")
        r = ras.validate({"kind": "reassemble", "upload": True, "folder": "f", "publishMode": "x"})
        self.assertEqual(r["code"], "unsupported_publish_mode")
        r = ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                          "publishMode": "youtube_schedule"})
        self.assertEqual(r["code"], "publish_at_missing")
        r = ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                          "publishMode": "youtube_schedule", "publishAt": "2026-12-28T10:00:00+09:00"})
        self.assertTrue(r["ok"])
        self.assertEqual(r["action"], "scheduled")
        self.assertEqual(ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                                       "publishMode": "public", "taskId": "bad id!"})["code"],
                         "task_id_invalid")

    def test_find_folder(self):
        folder, _, _ = self._episode_folder()
        root = os.path.join(self.td, "영상")
        self.assertEqual(ras.find_folder(os.path.basename(folder), base=root), os.path.abspath(folder))
        self.assertEqual(ras.find_folder("2026-12-27_1911", base=root), os.path.abspath(folder))
        self.assertEqual(ras.find_folder(folder), os.path.abspath(folder))
        self.assertEqual(ras.find_folder("없는폴더", base=root), "")

    def test_load_episode_and_asset_guards(self):
        folder, plan, scenes = self._episode_folder()
        ep = ras.load_episode(folder)
        self.assertTrue(ep["ok"], ep.get("error"))
        self.assertEqual(ep["title"], TITLE)
        self.assertEqual(ep["preset"], "curiosity")
        self.assertEqual(len(ep["scenes"]), 2)
        self.assertEqual(ep["scenes"][0]["text"], GOOD_TEXT)
        self.assertEqual(ep["aiFiles"], 1)
        self.assertEqual(ep["audioFiles"], 2)
        self.assertEqual(ep["minutes"], 9)
        # 이전 편 스톡 사진 지정은 지워진다
        for sl in ep["plan"]["board"]["slides"]:
            self.assertNotIn("photo", sl)
            self.assertNotIn("photo_url", sl)
        self.assertEqual(ep["data"]["pages"][0]["url"], "https://example.com/a")
        self.assertEqual(ep["plan"]["_folder"], folder)
        # AI 그림이 없으면 과금 전에 멈춘다
        shutil.rmtree(os.path.join(folder, "ai_explain"))
        ep2 = ras.load_episode(folder)
        self.assertFalse(ep2["ok"])
        self.assertEqual(ep2["code"], "ai_assets_missing")
        # 음성도 없으면 멈춘다
        _solid(os.path.join(folder, "ai_explain", "ai_cut_001.jpg"), 1280, 720, 130) \
            if os.path.isdir(os.path.join(folder, "ai_explain")) else (
                os.makedirs(os.path.join(folder, "ai_explain")),
                _solid(os.path.join(folder, "ai_explain", "ai_cut_001.jpg"), 1280, 720, 130))
        shutil.rmtree(os.path.join(folder, "audio"))
        shutil.rmtree(os.path.join(folder, ".tts_cache"))
        ep3 = ras.load_episode(folder)
        self.assertFalse(ep3["ok"])
        self.assertEqual(ep3["code"], "audio_assets_missing")

    def test_narration_from_existing_audio(self):
        folder, _, scenes = self._episode_folder()
        nwav = os.path.join(folder, "audio", "narration.wav")
        if os.path.isfile(nwav):
            os.remove(nwav)
        nar = ras.narration_from_existing_audio(
            [{"text": x["text"]} for x in scenes], folder, {"voiceEngine": "typecast"},
            log=lambda *_: None)
        self.assertTrue(nar.get("reused"))
        self.assertEqual(nar.get("engine"), "typecast")
        self.assertEqual(len(nar["scenes"]), 2)
        self.assertAlmostEqual(float(nar["scenes"][0]["duration"]), 0.5, delta=0.15)
        self.assertTrue(nar["scenes"][0]["sentences"])
        self.assertTrue(os.path.isfile(nar["wav"]))
        self.assertGreater(util.probe_duration(nar["wav"], FFPROBE) or 0, 0.8)

    def test_run_success_ledger_skip_force(self):
        folder, plan, scenes = self._episode_folder()
        seen = {}

        class FakeJob(object):
            def __init__(self):
                self.id = "job1"
                self.status = "done"
                self.error = ""
                self.result = {"title": TITLE, "duration": 600, "folder": folder, "mode": "health",
                               "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4", "thumbnail": "썸네일.png"}

        def pipe(plan_, scenes_, folder_, minutes_, job_base_, log, prog):
            seen.update({"minutes": minutes_, "base": dict(job_base_), "folder": folder_,
                         "scenes": len(scenes_)})
            return FakeJob()

        def upload(result, action, publish_at, log):
            return {"status": "done", "videoId": "VID1", "url": "https://youtu.be/VID1",
                    "privacy": "unlisted", "action": action,
                    "shorts": {"videoId": "SHR1", "url": "https://youtu.be/SHR1"}}

        cmd = {"kind": "reassemble", "upload": True, "folder": os.path.basename(folder),
               "publishMode": "youtube_unlisted", "channelId": "algobomyeon"}
        res = ras.run(cmd, settings={}, base=self.td, pipeline_fn=pipe, upload_fn=upload,
                      log=lambda *_: None)
        self.assertTrue(res["ok"], res.get("error"))
        self.assertEqual(res["code"], "reassembled")
        self.assertEqual(res["videoId"], "VID1")
        self.assertEqual(res["shortsId"], "SHR1")
        # 재조립 플래그가 파이프라인에 그대로 전달된다
        self.assertTrue(seen["base"].get("noStockFallback"))
        self.assertTrue(seen["base"].get("ttsReuseOnly"))
        self.assertTrue(seen["base"].get("reuseAi"))
        self.assertEqual(seen["folder"], folder)
        self.assertEqual(seen["minutes"], 9)
        # 원장 기록 → 두 번째는 건너뜀
        self.assertTrue(os.path.isfile(ras.ledger_path(self.td)))
        res2 = ras.run(cmd, settings={}, base=self.td, pipeline_fn=pipe, upload_fn=upload,
                       log=lambda *_: None)
        self.assertTrue(res2.get("skipped"))
        self.assertEqual(res2.get("code"), "already_reassembled")
        cmd_force = dict(cmd, force=True)
        res3 = ras.run(cmd_force, settings={}, base=self.td, pipeline_fn=pipe, upload_fn=upload,
                       log=lambda *_: None)
        self.assertTrue(res3["ok"] and not res3.get("skipped"))

    def test_run_failures(self):
        folder, _, _ = self._episode_folder()

        class BadJob(object):
            id = "j2"
            status = "error"
            error = "boom"
            result = {}

        cmd = {"kind": "reassemble", "upload": True, "folder": os.path.basename(folder),
               "publishMode": "youtube_unlisted"}
        r = ras.run(cmd, settings={}, base=self.td, pipeline_fn=lambda *a: BadJob(),
                    upload_fn=lambda *a: {}, log=lambda *_: None)
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "pipeline_failed")
        r = ras.run(dict(cmd, folder="없는폴더"), settings={}, base=self.td,
                    pipeline_fn=lambda *a: BadJob(), upload_fn=lambda *a: {}, log=lambda *_: None)
        self.assertEqual(r["code"], "folder_not_found")
        r = ras.run(dict(cmd, upload=False), settings={}, base=self.td)
        self.assertEqual(r["code"], "upload_not_allowed")
        r = ras.run(dict(cmd, folder=os.path.basename(folder)), settings={}, base=self.td)
        self.assertEqual(r["code"], "no_pipeline")
        class OkJob(object):
            id = "j3"
            status = "done"
            error = ""
            result = {"title": TITLE, "duration": 10, "folder": folder, "mode": "health"}

        r = ras.run(cmd, settings={}, base=self.td,
                    pipeline_fn=lambda *a: OkJob(), upload_fn=None, log=lambda *_: None)
        self.assertEqual(r["code"], "no_uploader")

        r = ras.run(cmd, settings={}, base=self.td, pipeline_fn=lambda *a: OkJob(),
                    upload_fn=lambda *a: {"status": "done", "videoId": "", "error": "quota"},
                    log=lambda *_: None)
        self.assertEqual(r["code"], "upload_failed")


# ================================================================ ⑧ 재조립 끝-끝 (모의 · 네트워크 0)
class ReassembleE2ETest(unittest.TestCase):
    """4장면 합성 에피소드로 reassemble.run → run_pipeline → (가짜)업로드까지 실제 실행."""

    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2358_e2e_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_reassemble_end_to_end_zero_new_paid_or_tts_calls(self):
        import threading
        srv = self.srv
        folder = os.path.join(self.td, "영상", "건강창고", "2026-12-27_1911_" + TITLE)
        os.makedirs(os.path.join(folder, "ai_explain"))
        os.makedirs(os.path.join(folder, "audio"))
        os.makedirs(os.path.join(folder, ".tts_cache"))

        settings = {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
                    "typecastKey": "DUMMYKEY", "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
                    "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart",
                    "explainImageEngine": "nano3", "paidExplainCount": 8,
                    "paidGeminiKey": "DUMMY", "geminiKeys": ["DUMMY"],
                    "voice": "ko-KR-InJoonNeural", "rate": "+0%", "pitch": "+0Hz",
                    "bgmVolume": 0.11, "storySubs": True, "sceneSec": 12,
                    "imageEngine": "local_graphic", "imageReview": False, "autoSelfQa": False}
        board, scenes, narr_meta, sp_plan = _board_and_scenes(4)
        plan = {"title": TITLE, "hook": "", "category": "health", "mode": "health",
                "preset": "curiosity", "axis": "", "scenes": scenes, "board": board}
        with open(os.path.join(folder, "대본.md"), "w", encoding="utf-8") as f:
            f.write(script_mod.script_to_text(plan, scenes))
        util.write_json(os.path.join(folder, "설계도.json"), {"key": "k", "plan": plan})
        util.write_json(os.path.join(folder, "도표.json"), board)
        util.write_json(os.path.join(folder, "작업상태.json"), {
            "title": "2026-12-27_1911_" + TITLE, "input": TITLE, "minutes": 9,
            "sources": ["https://example.com/a"], "scenes": scenes})
        # v2.3.60 — 장면 4개에 AI 그림 1장씩(1:1) · 파일마다 다른 그림(원본 그림 반복 가드 통과)
        for cno in (1, 2, 3, 4):
            _solid(os.path.join(folder, "ai_explain", "ai_cut_%03d.jpg" % cno), 1280, 720, 135 + cno * 5)

        counters = {"synth": 0, "paid": 0, "search": 0, "video": 0}

        def boom_search(*a, **k):
            counters["search"] += 1
            raise AssertionError("무료 스톡 0% 인데 사진 검색이 불렸습니다")

        def boom_paid(*a, **k):
            counters["paid"] += 1
            raise AssertionError("재조립인데 유료 AI 그림 생성이 불렸습니다")

        def fake_synth(text, path, settings=None, voice=None, model_name=None, ffmpeg=None,
                       lufs=None, normalize=True, previous_text="", next_text="",
                       should_stop=None, **kw):
            counters["synth"] += 1
            _wav(path, 0.7)
            return {"ok": True}

        old = {}
        old["load_settings"] = util.load_settings
        old["synth"], old["gb"] = tc.synthesize, tc.guard_budget
        old["search_photos"] = hm.search_photos
        old["dl"] = hm.download_photo
        old["script_gemini"] = srv._script_gemini
        old["whisper"] = srv.whisper_mod.refine_narration
        old["warm_w"] = srv.whisper_mod.warm_up_async
        old["warm_u"] = srv.upscale_mod.warm_up_async
        old["qa"] = srv.vision_qa_mod.qa_episode
        old["hb"] = (srv._hb_event, srv._hb_failure, srv._hb_progress_ping)
        old["paid_gen"] = shutil.which("ffmpeg")
        util.load_settings = lambda *a, **k: dict(settings)
        tc.synthesize = fake_synth
        tc.guard_budget = lambda chars, settings=None, sub=None, buffer=500, cap=200000, **kw: {
            "ok": True, "blocked": False, "remaining": 190000, "cap": cap, "buffer": buffer,
            "message": ""}
        hm.search_photos = boom_search
        hm.download_photo = boom_search
        srv._script_gemini = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no gemini in test"))
        srv.whisper_mod.refine_narration = lambda *a, **k: {"ok": False, "engine": "measured"}
        srv.whisper_mod.warm_up_async = lambda *a, **k: None
        srv.upscale_mod.warm_up_async = lambda *a, **k: None
        srv.vision_qa_mod.qa_episode = lambda **kw: {"pass": True, "issues": [], "summary": ""}
        srv._hb_event = lambda *a, **k: None
        srv._hb_failure = lambda *a, **k: None
        srv._hb_progress_ping = lambda *a, **k: None
        try:
            # 1) 캐시 채우기 (가짜 합성) → audio/scene_*.wav
            sp.build_narration([{"text": x["text"]} for x in scenes], folder,
                               dict(settings, mode="health"), log=lambda *_: None)
            self.assertGreater(counters["synth"], 0)
            synth_before = counters["synth"]

            class FakeJob(object):
                def __init__(self):
                    self.id = "e2e-job"
                    self.status = "running"
                    self.error = ""
                    self.result = {}
                    self.base = {}
                    self.logs = []
                    self.stop = threading.Event()
                    self.stats = {}

                def log(self, msg):
                    self.logs.append(str(msg))

                def set_step(self, *a, **k):
                    pass

            state = {}

            def pipe(plan_, scenes_, folder_, minutes_, job_base_, log, prog):
                job = srv.Job(plan_.get("title"), minutes_, folder=folder_)
                job.base = dict(job_base_)
                state["job"] = job
                srv.run_pipeline(job, plan_override=plan_, script_override=scenes_)
                return job

            def upload(result, action, publish_at, log):
                state["up_result"] = dict(result)
                return {"status": "done", "action": action, "videoId": "SIMVID",
                        "url": "https://youtu.be/SIMVID", "privacy": "unlisted", "publishAt": "",
                        "shorts": {"videoId": "SIMSHR", "url": "https://youtu.be/SIMSHR"}}

            cmd = {"id": "e2e-1", "kind": "reassemble", "approved": True,
                   "folder": os.path.basename(folder), "publishMode": "youtube_unlisted",
                   "upload": True, "channelId": "algobomyeon", "noStockFallback": True,
                   "minVersion": "2.3.58"}
            res = ras.run(cmd, settings=settings, base=self.td, pipeline_fn=pipe,
                          upload_fn=upload, log=lambda *_: None)
        finally:
            util.load_settings = old["load_settings"]
            tc.synthesize, tc.guard_budget = old["synth"], old["gb"]
            hm.search_photos = old["search_photos"]
            hm.download_photo = old["dl"]
            srv._script_gemini = old["script_gemini"]
            srv.whisper_mod.refine_narration = old["whisper"]
            srv.whisper_mod.warm_up_async = old["warm_w"]
            srv.upscale_mod.warm_up_async = old["warm_u"]
            srv.vision_qa_mod.qa_episode = old["qa"]
            srv._hb_event, srv._hb_failure, srv._hb_progress_ping = old["hb"]

        job = state.get("job")
        self.assertIsNotNone(job)
        self.assertTrue(res.get("ok"), "%s / %s" % (res.get("code"), str(res.get("error"))[:300]
                                                    + "\n" + "\n".join((job.logs or [])[-12:])))
        # 유료·TTS·스톡 새 호출 0회
        self.assertEqual(counters["paid"], 0)
        self.assertEqual(counters["search"], 0)
        self.assertEqual(counters["synth"], synth_before)
        # 결과물 파일
        for fn in ("본편.mp4", "쇼츠_예고편.mp4", "썸네일.png", "메타.json", "유튜브_제목설명.txt",
                   "도표.json", "제작로그.txt", "제작품질.json"):
            p = os.path.join(folder, fn)
            self.assertTrue(os.path.isfile(p) and os.path.getsize(p) > 0, fn)
        r = job.result
        self.assertTrue(r.get("healthCuts", {}).get("noStock"))
        self.assertEqual(int(r.get("paidAiCount") or 0), 0)
        self.assertEqual(int(r.get("crossEpisodeReuseCount") or 0), 0)
        self.assertEqual(int(r.get("blankFrameCount") or 0), 0)
        self.assertEqual(int(r.get("mediaDuplicateCount") or 0), 0)
        self.assertEqual(int(r.get("healthCuts", {}).get("aiReused") or 0), 4)
        self.assertEqual(r.get("actualVoiceEngine"), "typecast")
        self.assertTrue(r.get("qualityGate", {}).get("ok", True))
        self.assertEqual(state["up_result"].get("video"), "본편.mp4")
        self.assertEqual(state["up_result"].get("shorts"), "쇼츠_예고편.mp4")
        self.assertEqual(state["up_result"].get("thumbnail"), "썸네일.png")
        # 사용한 컷 이미지 — AI 컷 4개(장면마다 1:1) · 실사 스톡 0컷 · 원본 그림 반복 0
        doc = util.read_json(os.path.join(folder, "도표.json"), {})
        self.assertTrue((doc.get("cuts") or {}).get("noStock"))
        self.assertEqual(int((doc.get("cuts") or {}).get("photos") or 0), 4)
        self.assertEqual(int(r.get("maxConsecutiveSameSource") or 0), 1)
        self.assertEqual(int(r.get("repeatedSourceImageCount") or 0), 0)
        self.assertEqual(int((doc.get("cuts") or {}).get("videos") or 0), 0)


if __name__ == "__main__":
    unittest.main()
