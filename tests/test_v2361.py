# -*- coding: utf-8 -*-
"""v2.3.61 — ✂️ 장면 부분집합(keepScenes) 0원 재조립 — 기존 엘리베이터 1호 5분 11초 압축판.

성재님 2026-12-28 — "기존 엘리베이터 편을 추가 0원으로 5분 11초 압축판으로 다시 묶어 주세요."
  · 기존 28장면(11:00 · `jbKm7mB7OqM`) 중 **1~13 + 28(결론)** 만 골라 14장면(5:11)으로 다시 묶는다
  · 원본 폴더는 그대로 두고 옆에 사본(`<원본>_5m11_trim`)을 만든다
  · 기존 AI 설명 그림(앞쪽 장면 것만 · 컷 번호 그대로) · Typecast 음성(audio/scene_*.wav · .tts_cache)
    · 대본을 그대로 재사용 — 새 유료 AI 호출 0회 · 새 TTS 호출 0회 · 추가 0원
  · 원격 명령 kind reassemble + keepScenes: [1..13, 28]

    python -m unittest tests.test_v2361 -v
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
import threading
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
    spec = importlib.util.spec_from_file_location("srv_v2361", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)


def _wav(path, sec=0.5, freq=440):
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "sine=frequency=%d:sample_rate=48000" % freq, "-t", str(sec),
                    "-ac", "1", path], check=True)


def _text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def _make_episode(td, n=8, ai_cuts=None, with_report=True):
    """시험용 원본 폴더 (n장면 · speech 캐시 채운 실제 wav · ai_explain · 옛 검수보고)."""
    folder = os.path.join(td, "영상", "건강창고", "2026-12-27_1911_" + TITLE)
    for d in ("ai_explain", "audio", ".tts_cache"):
        os.makedirs(os.path.join(folder, d), exist_ok=True)
    tp = cu.templates(TITLE)
    slides, scenes = [], []
    for i in range(n):
        s = dict(tp[i % len(tp)])
        s["theme"] = "ivory" if i % 2 == 0 else "dark"
        slides.append(s)
        scenes.append({"heading": hm.slide_heading(s, i), "keyword_ko": TITLE,
                       "keyword_en": "elevator", "text": GOOD_TEXT})
    board = {"title": TITLE, "theme": "ivory", "slides": slides, "preset": "curiosity",
             "fallback": False}
    plan = {"title": TITLE, "hook": "", "category": "health", "mode": "health",
            "preset": "curiosity", "axis": "", "scenes": scenes, "board": board}
    with open(os.path.join(folder, "대본.md"), "w", encoding="utf-8") as f:
        f.write(script_mod.script_to_text(plan, scenes))
    util.write_json(os.path.join(folder, "설계도.json"), {"key": "k", "plan": plan})
    util.write_json(os.path.join(folder, "도표.json"), board)
    util.write_json(os.path.join(folder, "작업상태.json"), {
        "title": "2026-12-27_1911_" + TITLE, "input": TITLE, "minutes": 9,
        "sources": ["https://example.com/a"], "scenes": scenes})
    if ai_cuts is None:
        ai_cuts = list(range(1, n + 1))
    for cno in ai_cuts:
        _solid(os.path.join(folder, "ai_explain", "ai_cut_%03d.jpg" % cno), 1280, 720,
               120 + (int(cno) % 20) * 4)
    # 기존 음성 — 진짜 wav (0.5초 · 오래된 판)
    for i in range(n):
        _wav(os.path.join(folder, "audio", "scene_%03d.wav" % (i + 1)), 0.5, 420 + i)
    if with_report:
        util.write_json(os.path.join(folder, "검수보고.json"), {
            "kind": "히스토리메이커 검수보고", "version": "2.3.60", "title": TITLE,
            "duration": 600, "scenes": n,
            "aiExplain": {"reuseOnly": True, "cuts": [
                {"cut": c, "scene": c, "engine": "Nano Banana 3 (gemini-nano-banana-3)"}
                for c in sorted(int(x) for x in ai_cuts)]}})
    return folder, plan, scenes


# ================================================================ ① 버전 · 계약
class VersionTest(unittest.TestCase):
    def test_version_bumped(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 61))
        v = json.loads(_read("version.json"))
        self.assertEqual(v.get("version"), version_mod.VERSION)
        self.assertIn(version_mod.VERSION, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("v2.3.61", readme)
        self.assertIn("## v2.3.61 자세히", readme)

    def test_contract_lines(self):
        r = _read("engine/reassemble.py")
        for line in ("def parse_keep_scenes(", "def prepare_trimmed_folder(", "def trim_script_md(",
                     "def trim_plan_doc(", "def trim_board_doc(", "def trim_work_doc(",
                     "def plan_ai_cuts(", "def trimmed_folder_name(", "TRIM_INFO",
                     "keepScenes", "trim_copy_failed", "keep_scenes_out_of_range"):
            self.assertIn(line, r, line)
        rc_src = _read("engine/remote_cmd.py")
        self.assertIn('"keepScenes"', rc_src)
        self.assertIn("장면만", rc_src)


# ================================================================ ② keepScenes 해석 · 원격 명령
class KeepParseTest(unittest.TestCase):
    def test_parse_forms(self):
        want = list(range(1, 14)) + [28]
        self.assertEqual(ras.parse_keep_scenes(want), want)
        self.assertEqual(ras.parse_keep_scenes("1-13,28"), want)
        self.assertEqual(ras.parse_keep_scenes("1..13, 28"), want)
        self.assertEqual(ras.parse_keep_scenes(["1", "13"]), [1, 13])
        self.assertEqual(ras.parse_keep_scenes([13, 1, 13]), [1, 13])     # 정렬 · 중복 제거
        self.assertEqual(ras.parse_keep_scenes(None), [])
        self.assertEqual(ras.parse_keep_scenes([]), [])

    def test_parse_rejects_bad(self):
        for bad in ([1], "abc", [0, 2], [-1, 3], "1-13,x", "5-3", 5, {"a": 1}, [True, 2]):
            self.assertIsNone(ras.parse_keep_scenes(bad), str(bad))
        self.assertIsNone(ras.parse_keep_scenes([1, 29], scene_count=28))
        self.assertEqual(ras.parse_keep_scenes([1, 28], scene_count=28), [1, 28])

    def test_prefix(self):
        self.assertEqual(ras._keep_prefix([1, 2, 3, 13, 28]), 3)
        self.assertEqual(ras._keep_prefix(list(range(1, 14)) + [28]), 13)
        self.assertEqual(ras._keep_prefix([2, 3]), 0)
        self.assertEqual(ras._keep_prefix([1, 2, 3]), 3)

    def test_validate_keep(self):
        ok = ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                           "publishMode": "youtube_unlisted", "keepScenes": [1, 2, 13, 28]})
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["keepScenes"], [1, 2, 13, 28])
        self.assertEqual(ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                                       "publishMode": "youtube_unlisted"})["keepScenes"], [])
        bad = ras.validate({"kind": "reassemble", "upload": True, "folder": "f",
                            "publishMode": "youtube_unlisted", "keepScenes": "x"})
        self.assertFalse(bad["ok"])
        self.assertEqual(bad["code"], "keep_scenes_invalid")

    def test_remote_cmd_normalize_and_label(self):
        c = rc.normalize({"id": "2026-12-28-trim-elevator-5m11-v2361", "kind": "reassemble",
                          "approved": True, "folder": "2026-12-27_1911_" + TITLE,
                          "publishMode": "youtube_unlisted", "upload": True,
                          "noStockFallback": True, "minVersion": "2.3.61",
                          "keepScenes": list(range(1, 14)) + [28]})
        self.assertEqual(c["kind"], "reassemble")
        self.assertEqual(len(c["keepScenes"]), 14)
        self.assertEqual(c["keepScenes"][-1], 28)
        self.assertTrue(c["upload"])
        self.assertTrue(c["noStockFallback"])
        lab = rc.command_label(c)
        self.assertIn("무료 스톡 0% 재조립", lab)
        self.assertIn("14장면만", lab)
        self.assertIn("youtube_unlisted", lab)
        c2 = rc.normalize({"id": "x1", "kind": "reassemble", "approved": True, "folder": "f",
                           "publishMode": "youtube_unlisted", "upload": True})
        self.assertIsNone(c2["keepScenes"])
        items = rc.parse_payload({"approved": True, "commands": [{
            "id": "c1", "kind": "reassemble", "approved": True, "folder": "f", "upload": True,
            "publishMode": "youtube_unlisted", "keepScenes": [1, 2, 3]}]})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["keepScenes"], [1, 2, 3])


# ================================================================ ③ 대본·설계도·도표·상태 자르기
class TrimDocsTest(unittest.TestCase):
    def _docs(self, n=6):
        tp = cu.templates(TITLE)
        slides, scenes = [], []
        for i in range(n):
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": hm.slide_heading(s, i), "keyword_ko": TITLE,
                           "keyword_en": "elevator", "text": GOOD_TEXT + (" %d번 장면." % (i + 1))})
        board = {"title": TITLE, "slides": slides, "preset": "curiosity"}
        plan = {"title": TITLE, "hook": "후킹 문장", "scenes": scenes, "board": board}
        return plan, scenes, board

    def test_trim_script_md(self):
        plan, scenes, board = self._docs(6)
        md = script_mod.script_to_text(plan, scenes)
        out = ras.trim_script_md(md, [1, 2, 3, 6])
        parsed = script_mod.parse_script(out)
        self.assertEqual(len(parsed), 4)
        self.assertEqual([p["text"] for p in parsed], [scenes[i]["text"] for i in (0, 1, 2, 5)])
        self.assertIn("# " + TITLE, out)
        self.assertIn("(후킹) 후킹 문장", out)
        self.assertEqual(len(script_mod.parse_script(md)), 6)      # 원본 문자열은 그대로

    def test_trim_plan_board_work(self):
        plan, scenes, board = self._docs(6)
        saved = {"key": "k", "plan": plan}
        out = ras.trim_plan_doc(saved, [1, 2, 3, 6])
        self.assertEqual(len(out["plan"]["scenes"]), 4)
        self.assertEqual(len(out["plan"]["board"]["slides"]), 4)
        self.assertEqual(out["plan"]["scenes"][3]["text"], scenes[5]["text"])
        self.assertEqual(out["plan"]["title"], TITLE)
        self.assertEqual(len(saved["plan"]["scenes"]), 6)            # 원본 dict 불변
        b2 = ras.trim_board_doc(board, [1, 2, 3, 6])
        self.assertEqual(len(b2["slides"]), 4)
        self.assertEqual(len(board["slides"]), 6)
        w2 = ras.trim_work_doc({"title": "t", "minutes": 9, "sources": ["u"], "scenes": scenes},
                               [1, 2, 3, 6], minutes=5)
        self.assertEqual(len(w2["scenes"]), 4)
        self.assertEqual(w2["minutes"], 5)
        self.assertEqual(w2["sources"], ["u"])

    def test_plan_ai_cuts_by_report(self):
        names = ["ai_cut_%03d.jpg" % c for c in (1, 9, 11, 16, 20, 23, 26, 30, 36, 40, 43, 46,
                                                50, 53, 57, 64, 72, 77, 78, 81, 107, 128, 130,
                                                133, 163, 197, 198, 201)]
        report = {"aiExplain": {"cuts": [{"cut": 1, "scene": 1}, {"cut": 9, "scene": 2},
                                         {"cut": 81, "scene": 12}, {"cut": 107, "scene": 15},
                                         {"cut": 128, "scene": 18}, {"cut": 201, "scene": 26}]}}
        keep = list(range(1, 14)) + [28]
        ap = ras.plan_ai_cuts(names, keep, report)
        self.assertEqual(ap["keep"], ["ai_cut_001.jpg", "ai_cut_009.jpg", "ai_cut_081.jpg"])
        self.assertEqual(len(ap["drop"]), 25)
        self.assertEqual(ap["source"], "report")
        self.assertEqual(ap["prefix"], 13)

    def test_plan_ai_cuts_prefix_and_no_report(self):
        names = ["ai_cut_001.jpg", "ai_cut_005.jpg", "ai_cut_009.jpg"]
        ap = ras.plan_ai_cuts(names, [1, 2, 3, 4], None)       # 앞에서부터 잘라내기만
        self.assertEqual(ap["keep"], names)
        self.assertEqual(ap["source"], "prefix")
        ap2 = ras.plan_ai_cuts(names, [1, 2, 5], None)         # 건너뛴 장면 있음 · 옛 보고 없음
        self.assertEqual(ap2["keep"], [])
        self.assertEqual(ap2["source"], "none")


# ================================================================ ④ 사본 폴더 만들기
class PrepareFolderTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2361_prep_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_prepare_copy_and_original_untouched(self):
        src, plan, scenes = _make_episode(self.td, n=8, ai_cuts=list(range(1, 9)))
        md_before = _sha1(os.path.join(src, "대본.md"))
        board_before = _sha1(os.path.join(src, "도표.json"))
        tr = ras.prepare_trimmed_folder(src, [1, 2, 3, 4, 5, 8], settings={"mode": "health"},
                                        probe=lambda p: 1.0, log=lambda *_: None)
        self.assertTrue(tr["ok"], tr.get("error"))
        dst = tr["folder"]
        self.assertTrue(os.path.isdir(dst))
        self.assertNotEqual(os.path.abspath(dst), os.path.abspath(src))
        self.assertTrue(os.path.basename(dst).endswith("_trim"))
        self.assertIn("_0m11_", os.path.basename(dst))   # probe 1.0×6 + gap 0.95×6 = 11.7초 → 0m11 (버림)
        # 원본은 그대로
        self.assertEqual(_sha1(os.path.join(src, "대본.md")), md_before)
        self.assertEqual(_sha1(os.path.join(src, "도표.json")), board_before)
        self.assertEqual(len(os.listdir(os.path.join(src, "ai_explain"))), 8)
        self.assertEqual(len(script_mod.parse_script(_text(os.path.join(src, "대본.md")))), 8)
        self.assertTrue(os.path.isfile(os.path.join(src, "audio", "scene_008.wav")))
        # 사본: 대본·설계도·도표·상태 6장면
        parsed = script_mod.parse_script(_text(os.path.join(dst, "대본.md")))
        self.assertEqual(len(parsed), 6)
        self.assertEqual(parsed[5]["text"], scenes[7]["text"])
        jp = util.read_json(os.path.join(dst, "설계도.json"), {})
        self.assertEqual(len(jp["plan"]["scenes"]), 6)
        self.assertEqual(len(jp["plan"]["board"]["slides"]), 6)
        self.assertEqual(len(util.read_json(os.path.join(dst, "도표.json"), {})["slides"]), 6)
        w = util.read_json(os.path.join(dst, "작업상태.json"), {})
        self.assertEqual(len(w["scenes"]), 6)
        self.assertEqual(w["minutes"], 1)             # probe 1.0 × 6 + 0.8 × 6 = 10.8초 → 0분 반올림 → 1
        # AI 컷 — 1..5 장면(앞쪽) 것만 (8번 컷은 새 6번 컷과 어긋나므로 버림)
        self.assertEqual(sorted(os.listdir(os.path.join(dst, "ai_explain"))),
                         ["ai_cut_%03d.jpg" % c for c in (1, 2, 3, 4, 5)])
        self.assertEqual(tr["aiKept"], 5)
        self.assertEqual(tr["aiDropped"], 3)
        self.assertEqual(tr["aiSource"], "report")
        # 음성 — 옛 8 → 새 6
        for i in (1, 2, 3, 4, 5, 6):
            self.assertTrue(os.path.isfile(os.path.join(dst, "audio", "scene_%03d.wav" % i)))
        self.assertFalse(os.path.isfile(os.path.join(dst, "audio", "scene_007.wav")))
        self.assertEqual(_sha1(os.path.join(dst, "audio", "scene_006.wav")),
                         _sha1(os.path.join(src, "audio", "scene_008.wav")))
        self.assertEqual(_sha1(os.path.join(dst, "audio", "scene_001.wav")),
                         _sha1(os.path.join(src, "audio", "scene_001.wav")))
        self.assertTrue(os.path.isfile(os.path.join(dst, ras.TRIM_INFO)))
        info = util.read_json(os.path.join(dst, ras.TRIM_INFO), {})
        self.assertEqual(info["keepScenes"], [1, 2, 3, 4, 5, 8])
        self.assertEqual(info["sourceScenes"], 8)
        self.assertFalse(os.path.isfile(os.path.join(dst, "검수보고.json")))   # 옛 보고는 안 가져간다

    def test_prepare_refuses_foreign_folder(self):
        src, _, _ = _make_episode(self.td, n=4, ai_cuts=[1, 2])
        tr0 = ras.prepare_trimmed_folder(src, [1, 2, 4], settings={}, probe=lambda p: 1.0)
        self.assertTrue(tr0["ok"], tr0.get("error"))
        # 표식을 지운 남의 폴더가 같은 이름으로 있으면 건드리지 않는다
        os.remove(os.path.join(tr0["folder"], ras.TRIM_INFO))
        marker = os.path.join(tr0["folder"], "내파일.txt")
        with open(marker, "w", encoding="utf-8") as f:
            f.write("keep")
        tr1 = ras.prepare_trimmed_folder(src, [1, 2, 4], settings={}, probe=lambda p: 1.0)
        self.assertFalse(tr1["ok"])
        self.assertEqual(tr1["code"], "trim_target_exists")
        self.assertTrue(os.path.isfile(marker))

    def test_prepare_errors(self):
        src, _, _ = _make_episode(self.td, n=4, ai_cuts=[1, 2])
        tr = ras.prepare_trimmed_folder(src, [1, 9], settings={}, probe=lambda p: 1.0)
        self.assertFalse(tr["ok"])
        self.assertEqual(tr["code"], "keep_scenes_out_of_range")
        os.remove(os.path.join(src, "audio", "scene_004.wav"))
        tr2 = ras.prepare_trimmed_folder(src, [1, 2, 4], settings={}, probe=lambda p: 1.0)
        self.assertFalse(tr2["ok"])
        self.assertEqual(tr2["code"], "trim_audio_missing")


# ================================================================ ⑤ run() — keepScenes 경로
class RunTrimTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2361_run_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_run_uses_copy_and_ledger_key(self):
        src, plan, scenes = _make_episode(self.td, n=8, ai_cuts=list(range(1, 9)))
        seen = {}

        class FakeJob(object):
            def __init__(self):
                self.id = "job1"
                self.status = "done"
                self.error = ""
                self.result = {"title": TITLE, "duration": 60, "mode": "health"}

        def pipe(plan_, scenes_, folder_, minutes_, job_base_, log, prog):
            seen.update({"folder": folder_, "scenes": len(scenes_), "minutes": minutes_,
                         "base": dict(job_base_), "plan": plan_})
            return FakeJob()

        def upload(result, action, publish_at, log):
            return {"status": "done", "videoId": "VIDTRIM", "url": "https://youtu.be/VIDTRIM",
                    "privacy": "unlisted", "action": action,
                    "shorts": {"videoId": "SHRTRIM", "url": "https://youtu.be/SHRTRIM"}}

        cmd = {"kind": "reassemble", "upload": True, "folder": os.path.basename(src),
               "publishMode": "youtube_unlisted", "channelId": "algobomyeon",
               "noStockFallback": True, "keepScenes": [1, 2, 3, 4, 5, 8]}
        res = ras.run(cmd, settings={"mode": "health"}, base=self.td, pipeline_fn=pipe,
                      upload_fn=upload, log=lambda *_: None)
        self.assertTrue(res["ok"], "%s / %s" % (res.get("code"), str(res.get("error"))[:300]))
        self.assertEqual(res["code"], "reassembled")
        self.assertEqual(res["videoId"], "VIDTRIM")
        self.assertEqual(seen["scenes"], 6)
        self.assertNotEqual(os.path.abspath(seen["folder"]), os.path.abspath(src))
        self.assertTrue(os.path.basename(seen["folder"]).endswith("_trim"))
        self.assertEqual(len(seen["plan"]["scenes"]), 6)
        self.assertTrue(seen["base"].get("noStockFallback"))
        self.assertTrue(seen["base"].get("ttsReuseOnly"))
        self.assertTrue(seen["base"].get("reuseAi"))
        # 원본 폴더는 그대로 (AI 8장 · 대본 8장면)
        self.assertEqual(len(os.listdir(os.path.join(src, "ai_explain"))), 8)
        # 원장 — 사본 키로 기록 → 같은 명령 두 번째는 건너뜀
        led = util.read_json(ras.ledger_path(self.td), {})
        rows = led.get("reassembled") or {}
        self.assertEqual(len(rows), 1)
        only_key = list(rows.keys())[0]
        self.assertTrue(only_key.endswith("_trim"))
        self.assertEqual(rows[only_key].get("keepScenes"), [1, 2, 3, 4, 5, 8])
        res2 = ras.run(cmd, settings={"mode": "health"}, base=self.td, pipeline_fn=pipe,
                       upload_fn=upload, log=lambda *_: None)
        self.assertTrue(res2.get("skipped"))
        self.assertEqual(res2.get("code"), "already_reassembled")
        # 원본 폴더 키로는 원장이 없다 — 다른 keep 목록은 새 사본으로 돈다
        self.assertNotIn(os.path.basename(src), rows)

    def test_run_keep_errors(self):
        src, _, _ = _make_episode(self.td, n=4, ai_cuts=[1, 2])
        cmd = {"kind": "reassemble", "upload": True, "folder": os.path.basename(src),
               "publishMode": "youtube_unlisted", "keepScenes": [1, 9]}
        r = ras.run(cmd, settings={}, base=self.td, pipeline_fn=lambda *a: None,
                    upload_fn=lambda *a: {}, log=lambda *_: None)
        self.assertFalse(r["ok"])
        self.assertEqual(r["code"], "keep_scenes_out_of_range")


# ================================================================ ⑥ 재조립 끝-끝 (모의 · 네트워크 0)
class ReassembleTrimE2ETest(unittest.TestCase):
    """8장면 합성 에피소드(장면마다 1컷) → keepScenes [1..5, 8] 로 6장면 → reassemble.run → run_pipeline."""

    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2361_e2e_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_trim_end_to_end_zero_new_paid_or_tts_calls(self):
        srv = self.srv
        src, plan0, scenes0 = _make_episode(self.td, n=8, ai_cuts=list(range(1, 9)))
        settings = {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
                    "typecastKey": "DUMMYKEY", "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
                    "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart",
                    "explainImageEngine": "nano3", "paidExplainCount": 8,
                    "paidGeminiKey": "DUMMY", "geminiKeys": ["DUMMY"],
                    "voice": "ko-KR-InJoonNeural", "rate": "+0%", "pitch": "+0Hz",
                    "bgmVolume": 0.11, "storySubs": True, "sceneSec": 12,
                    "imageEngine": "local_graphic", "imageReview": False, "autoSelfQa": False}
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
            # ① 원본 폴더 캐시 채우기 — 가짜 합성(0.7초 × 3문장 = 장면 2.7초 → 장면마다 1컷)
            sp.build_narration([{"text": x["text"]} for x in scenes0], src,
                               dict(settings, mode="health"), log=lambda *_: None)
            self.assertGreater(counters["synth"], 0)
            synth_before = counters["synth"]
            # 원본 audio/scene_*.wav 는 장면당 문단 1개(0.7초) → 장면마다 1컷 (컷 n = 장면 n)
            dur = util.probe_duration(os.path.join(src, "audio", "scene_001.wav"), FFPROBE)
            self.assertAlmostEqual(float(dur), 0.7, delta=0.2)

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
                return {"status": "done", "action": action, "videoId": "SIMTRIM",
                        "url": "https://youtu.be/SIMTRIM", "privacy": "unlisted", "publishAt": "",
                        "shorts": {"videoId": "SIMSHRT", "url": "https://youtu.be/SIMSHRT"}}

            cmd = {"id": "e2e-trim-1", "kind": "reassemble", "approved": True,
                   "folder": os.path.basename(src), "publishMode": "youtube_unlisted",
                   "upload": True, "channelId": "algobomyeon", "noStockFallback": True,
                   "keepScenes": [1, 2, 3, 4, 5, 8], "minVersion": "2.3.61"}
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
        self.assertTrue(res.get("ok"), "%s / %s\n%s" % (
            res.get("code"), str(res.get("error"))[:300], "\n".join((job.logs or [])[-14:])))
        dst = job.folder
        self.assertNotEqual(os.path.abspath(dst), os.path.abspath(src))
        self.assertTrue(os.path.basename(dst).endswith("_trim"))
        # 유료·TTS·스톡 새 호출 0회
        self.assertEqual(counters["paid"], 0)
        self.assertEqual(counters["search"], 0)
        self.assertEqual(counters["synth"], synth_before)
        # 결과물 파일은 사본 폴더에
        for fn in ("본편.mp4", "쇼츠_예고편.mp4", "썸네일.png", "메타.json", "유튜브_제목설명.txt",
                   "도표.json", "제작로그.txt", "제작품질.json"):
            p = os.path.join(dst, fn)
            self.assertTrue(os.path.isfile(p) and os.path.getsize(p) > 0, fn)
        # 원본 폴더에는 새 결과물이 생기지 않는다 (본편.mp4 없음)
        self.assertFalse(os.path.isfile(os.path.join(src, "본편.mp4")))
        self.assertEqual(len(os.listdir(os.path.join(src, "ai_explain"))), 8)
        r = job.result
        self.assertEqual(int(r.get("scenes") or 0), 6)
        self.assertTrue(r.get("healthCuts", {}).get("noStock"))
        self.assertEqual(int(r.get("paidAiCount") or 0), 0)
        self.assertEqual(int(r.get("blankFrameCount") or 0), 0)
        self.assertEqual(int(r.get("mediaDuplicateCount") or 0), 0)
        self.assertEqual(int(r.get("healthCuts", {}).get("aiReused") or 0), 5)
        self.assertEqual(r.get("actualVoiceEngine"), "typecast")
        qgate = r.get("qualityGate") or {}
        self.assertTrue(qgate.get("ok"), str(qgate.get("warnings"))[:300])
        self.assertEqual(int(qgate.get("uniqueSourceImageCount") or 0), 5)
        self.assertEqual(int(qgate.get("repeatedSourceImageCount") or 0), 0)
        self.assertEqual(int(qgate.get("maxConsecutiveSameSource") or 0), 1)
        self.assertEqual(int(qgate.get("sourceImageSceneCount") or 0), 5)
        self.assertEqual(int(qgate.get("sceneCount") or 0), 6)
        self.assertAlmostEqual(float(qgate.get("sourceSceneCoverage") or 0), 5 / 6.0, places=3)
        self.assertFalse(qgate.get("sourceImageBlocked"))
        self.assertEqual(str(r.get("uploadBlocked") or ""), "")
        self.assertFalse(qgate.get("selfQaBlocked"))
        # 새 컷 6(옛 28 결론)은 AI 그림 없이 핵심 문구 카드
        doc = util.read_json(os.path.join(dst, "도표.json"), {})
        self.assertTrue((doc.get("cuts") or {}).get("noStock"))
        self.assertEqual(int((doc.get("cuts") or {}).get("videos") or 0), 0)
        self.assertEqual(state["up_result"].get("video"), "본편.mp4")
        self.assertEqual(state["up_result"].get("shorts"), "쇼츠_예고편.mp4")


if __name__ == "__main__":
    unittest.main()
