# -*- coding: utf-8 -*-
"""v2.3.59 — 📦 검수 패키지 새로 만들기 (repack · 옛 판 프레임 재사용 차단).

v2.3.58 재조립은 영상·업로드까지 성공했는데, share.collect_files 의 `_reuse_frames` 가
그 폴더에 남아 있던 **20:32 실패 판(스톡 사진 시절) 검수 패키지**의 프레임을 그대로 복사해
새 검수보고·콘택트시트가 옛 스톡 사진으로 보였고, 자체 AI 눈 검수도 옛 콘택트시트를 보고
"침실·블랙홀·꽃" 주의를 남겼다.

  ① reassemble 전에 옛 검수 산출물(검수/패키지·루트 콘택트시트·자체검수시트·검수보고)을
     `검수/이전_<시각>/` 으로 옮긴다 (지우지 않는다) — share 가 옛 프레임을 재사용하지 못하게
  ② 원격 명령 kind: "repack" — 재렌더·재업로드 없이 본편.mp4 에서 프레임·콘택트시트를 새로 뽑고,
     자체 AI 눈 검수를 다시 돌리고, 검수보고·검수 패키지를 다시 배달한다.

    python -m unittest tests.test_v2359 -v
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import reassemble as ras         # noqa: E402
from engine import remote_cmd as rc          # noqa: E402
from engine import util                      # noqa: E402
from engine import version as version_mod    # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
FOLDER = "2026-12-27_1911_" + TITLE


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    mode = "wb" if isinstance(data, bytes) else "w"
    kw = {} if isinstance(data, bytes) else {"encoding": "utf-8"}
    with open(path, mode, **kw) as f:
        f.write(data)


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2359", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


def _make_folder(td, with_pkg=True, with_video=True, with_report=True):
    folder = os.path.join(td, "영상", "건강창고", FOLDER)
    os.makedirs(folder, exist_ok=True)
    _write(os.path.join(folder, "본편.mp4"), b"x" * 2048)
    if not with_video:
        os.remove(os.path.join(folder, "본편.mp4"))
    _write(os.path.join(folder, "썸네일.png"), b"TN")
    _write(os.path.join(folder, "썸네일_B.png"), b"TB")
    _write(os.path.join(folder, "제작로그.txt"), "22:23:25  무료 스톡 0% 모드: 실사 스톡 0컷\n")
    _write(os.path.join(folder, "대본.md"), "# 대본\n")
    # 옛 판(스톡 시절) 산출물
    _write(os.path.join(folder, "콘택트시트.jpg"), b"OLD-SHEET")
    _write(os.path.join(folder, "자체검수_콘택트시트.jpg"), b"OLD-QA-SHEET")
    if with_report:
        _write(os.path.join(folder, "검수보고.json"), json.dumps({"title": TITLE}, ensure_ascii=False))
    if with_pkg:
        pkg = os.path.join(folder, "검수", "패키지")
        _write(os.path.join(pkg, "검수보고.json"), json.dumps({
            "title": TITLE, "mode": "health", "preset": "curiosity", "duration": 660,
            "scenes": 28, "chars": 4904, "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
            "shortsSec": 32.0, "thumbnail": "썸네일.png", "uniqueImageCount": 217,
            "totalSceneCount": 217, "duplicateImageCount": 0, "actualVoiceEngine": "typecast",
            "renderMode": "kenburns", "paidAiCount": 0, "paidAiUsd": 0.0, "paidAiWon": 0,
            "blankFrameCount": 0, "crossEpisodeReuseCount": 0, "mediaDuplicateCount": 0,
            "selfQaPass": False, "selfQaIssues": ["주제 및 대사와 무관한 이미지 사용"],
            "selfQaSummary": "침실·블랙홀·꽃", "selfQa": {"pass": False, "issues": ["오매칭"]},
            "upload": {"status": "done", "action": "unlisted", "videoId": "jbKm7mB7OqM",
                       "url": "https://youtu.be/jbKm7mB7OqM", "privacy": "unlisted"},
            "youtubeUrl": "https://youtu.be/jbKm7mB7OqM", "shortsUrl": "https://youtu.be/UksFI-wMKLU",
            "frames": [{"file": "frame_01.jpg", "t": 30, "label": "00:30"}],
        }, ensure_ascii=False))
        _write(os.path.join(pkg, "콘택트시트.jpg"), b"OLD-SHEET")
        _write(os.path.join(pkg, "frames", "frame_01.jpg"), b"OLD-FRAME")
    return folder


# ================================================================ ① 버전 · 계약
class VersionTest(unittest.TestCase):
    def test_version_bumped(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 59))
        v = json.loads(_read("version.json"))
        self.assertEqual(v.get("version"), version_mod.VERSION)
        self.assertIn(version_mod.VERSION, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertIn("repack", _read("engine/reassemble.py") + _read("README_사용법.md"))
        self.assertIn("v" + version_mod.VERSION, _read("README_사용법.md").splitlines()[0])

    def test_contract_lines(self):
        rs = _read("engine/reassemble.py")
        for line in ("def archive_stale_review(", "def repack(", "archive_stale_review(folder, _log)",
                     "검수", "extract_frames(", "force_github=True"):
            self.assertIn(line, rs)
        srv = _read("서버.py")
        for line in ("def _remote_repack_task(", "if kind == \"repack\":", "reassemble_mod.repack(cmd"):
            self.assertIn(line, srv)
        rcs = _read("engine/remote_cmd.py")
        self.assertIn("\"repack\"", rcs)
        self.assertIn("검수 패키지 새로 만들기", rcs)


# ================================================================ ② 원격 명령 스키마
class RemoteCmdTest(unittest.TestCase):
    def test_kinds_alias_label(self):
        self.assertIn("repack", rc.KINDS)
        for alias in ("repack", "repack_task", "refresh_report", "repack_report", "재포장"):
            self.assertEqual(rc.KIND_ALIASES.get(alias), "repack")
        c = rc.normalize({"id": "2026-12-27-repack-pilot1-elevator-v2359", "kind": "repack",
                          "approved": True, "folder": FOLDER})
        self.assertEqual(c["kind"], "repack")
        self.assertTrue(c["supported"])
        self.assertTrue(c["approved"])
        self.assertEqual(c["folder"], FOLDER)
        lab = rc.command_label(c)
        self.assertIn("검수 패키지 새로 만들기", lab)
        items = rc.parse_payload({"approved": True, "commands": [{
            "id": "r1", "kind": "repack", "approved": True, "folder": FOLDER}]})
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["kind"], "repack")
        self.assertTrue(items[0]["supported"])

    def test_version_gate(self):
        self.assertFalse(rc.version_ok("2.3.59", current="2.3.58"))
        self.assertTrue(rc.version_ok("2.3.59", current="2.3.59"))


# ================================================================ ③ 옛 판 검수 산출물 치우기
class ArchiveStaleReviewTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2359_arc_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_moves_only_review_artifacts(self):
        folder = _make_folder(self.td)
        moved = ras.archive_stale_review(folder)
        paths = [m["from"] for m in moved]
        # 옛 패키지·루트 콘택트시트·자체검수시트·검수보고 가 옮겨졌다
        self.assertEqual(len(moved), 4)
        self.assertFalse(os.path.exists(os.path.join(folder, "검수", "패키지")))
        self.assertFalse(os.path.exists(os.path.join(folder, "콘택트시트.jpg")))
        self.assertFalse(os.path.exists(os.path.join(folder, "자체검수_콘택트시트.jpg")))
        self.assertFalse(os.path.exists(os.path.join(folder, "검수보고.json")))
        # 지웠지 않고 검수/이전_<시각>/ 에 보관
        hold = [d for d in os.listdir(os.path.join(folder, "검수")) if d.startswith("이전_")]
        self.assertEqual(len(hold), 1)
        hd = os.path.join(folder, "검수", hold[0])
        self.assertTrue(os.path.isfile(os.path.join(hd, "패키지", "검수보고.json")))
        self.assertTrue(os.path.isfile(os.path.join(hd, "패키지", "frames", "frame_01.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(hd, "콘택트시트.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(hd, "자체검수_콘택트시트.jpg")))
        # 영상 산출물은 그대로
        for fn in ("본편.mp4", "썸네일.png", "썸네일_B.png", "제작로그.txt", "대본.md"):
            self.assertTrue(os.path.isfile(os.path.join(folder, fn)), fn)

    def test_noop_when_clean(self):
        td = tempfile.mkdtemp(prefix="hm2359_arc2_")
        self.addCleanup(shutil.rmtree, td, True)
        self.assertEqual(ras.archive_stale_review(td), [])
        self.assertEqual(ras.archive_stale_review(""), [])

    def test_run_archives_before_pipeline(self):
        folder = _make_folder(self.td)
        seen = {}

        class J(object):
            id = "j1"
            status = "done"
            error = ""
            result = {"title": TITLE, "duration": 600, "folder": folder, "mode": "health"}

        def pipe(plan, scenes, folder_, minutes, job_base, log, prog):
            seen["pkg_exists"] = os.path.isdir(os.path.join(folder_, "검수", "패키지"))
            seen["sheet_exists"] = os.path.isfile(os.path.join(folder_, "콘택트시트.jpg"))
            return J()

        # load_episode 가 실패하지 않게 최소 대본·설계도·도표·AI·음성을 넣는다
        from engine import curiosity as cu
        from engine import health as hm
        from engine import script as script_mod
        tp = cu.templates(TITLE)
        slides = [dict(tp[i % len(tp)], theme="ivory", type="photo") for i in range(2)]
        text = "매일 타는 아파트 15층 엘리베이터, 높이만 무려 45미터나 됩니다. 정말 떨어질까요?"
        scenes = [{"heading": hm.slide_heading(s, i), "keyword_ko": TITLE, "keyword_en": "elevator",
                   "text": text} for i, s in enumerate(slides)]
        board = {"title": TITLE, "theme": "ivory", "slides": slides, "preset": "curiosity"}
        plan = {"title": TITLE, "hook": "", "category": "health", "mode": "health",
                "preset": "curiosity", "axis": "", "scenes": scenes, "board": board}
        _write(os.path.join(folder, "대본.md"), script_mod.script_to_text(plan, scenes))
        util.write_json(os.path.join(folder, "설계도.json"), {"key": "k", "plan": plan})
        util.write_json(os.path.join(folder, "도표.json"), board)
        util.write_json(os.path.join(folder, "작업상태.json"),
                        {"title": FOLDER, "input": TITLE, "minutes": 9, "sources": [], "scenes": scenes})
        _write(os.path.join(folder, "ai_explain", "ai_cut_001.jpg"), b"x" * 4096)
        _write(os.path.join(folder, "audio", "scene_001.wav"), b"x" * 4096)
        _write(os.path.join(folder, "audio", "scene_002.wav"), b"x" * 4096)
        res = ras.run({"kind": "reassemble", "upload": True, "folder": FOLDER,
                       "publishMode": "youtube_unlisted"},
                      settings={}, base=self.td, pipeline_fn=pipe,
                      upload_fn=lambda *a: {"status": "done", "videoId": "V1", "url": "https://youtu.be/V1"},
                      log=lambda *_: None)
        self.assertTrue(res.get("ok"), res.get("error"))
        self.assertFalse(seen["pkg_exists"])      # 파이프라인 시작 전에 옛 패키지가 옮겨졌다
        self.assertFalse(seen["sheet_exists"])


# ================================================================ ④ repack
class RepackTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2359_rp_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.calls = {}

    def _fake_share(self, qa_report_pass=True):
        calls = self.calls

        class FakeShare(object):
            SHEET = "콘택트시트.jpg"

            @staticmethod
            def _pick_from_folder(folder):
                p = os.path.join(folder, "본편.mp4")
                return p if os.path.isfile(p) else ""

            @staticmethod
            def extract_frames(video, work_dir, dur=None, runner=None, ffmpeg=None, log=None, **kw):
                calls["extract"] = {"video": video, "work": work_dir, "dur": dur}
                os.makedirs(work_dir, exist_ok=True)
                _write(os.path.join(work_dir, "frame_01.jpg"), b"NEW-FRAME-1")
                _write(os.path.join(work_dir, "frame_02.jpg"), b"NEW-FRAME-2")
                _write(os.path.join(work_dir, FakeShare.SHEET), b"NEW-SHEET")
                return {"ok": True, "frames": [{"file": "frame_01.jpg", "t": 30, "label": "00:30"},
                                               {"file": "frame_02.jpg", "t": 80, "label": "01:20"}],
                        "sheet": FakeShare.SHEET, "error": ""}

            @staticmethod
            def finish(result=None, folder=None, upload=None, logs=None, settings=None, log=None,
                       force_github=False, **kw):
                calls["finish"] = {"result": dict(result or {}), "folder": folder,
                                   "upload": dict(upload or {}), "force_github": force_github,
                                   "logs": logs}
                pkg = os.path.join(folder, "검수", "패키지")
                os.makedirs(pkg, exist_ok=True)
                rep = {k: result.get(k) for k in ("title", "mode", "duration", "paidAiCount",
                                                  "crossEpisodeReuseCount", "blankFrameCount",
                                                  "selfQaPass", "selfQaIssues", "selfQaSummary",
                                                  "selfQa", "upload", "youtubeUrl", "shortsUrl")}
                rep["frames"] = [{"file": "frame_01.jpg"}, {"file": "frame_02.jpg"}]
                util.write_json(os.path.join(pkg, "검수보고.json"), rep)
                shutil.copyfile(os.path.join(folder, FakeShare.SHEET),
                                os.path.join(pkg, FakeShare.SHEET))
                return {"ok": True, "github": {"ok": True, "folder": "sync/history_previews/x"}}

        return FakeShare

    def _qa(self, passed=True):
        calls = self.calls

        def qa_fn(folder=None, title="", settings=None, log=None, **kw):
            calls["qa"] = {"folder": folder, "title": title,
                           "sheet": open(os.path.join(folder, "콘택트시트.jpg"), "rb").read()
                           if os.path.isfile(os.path.join(folder, "콘택트시트.jpg")) else b""}
            return {"pass": passed, "issues": [] if passed else ["오매칭"],
                    "summary": "좋습니다" if passed else "문제 있음", "checked": 3,
                    "source": "gemini", "images": ["썸네일.png", "썸네일_B.png", "콘택트시트.jpg"]}
        return qa_fn

    def test_repack_success_uses_fresh_sheet_and_rebuilds_report(self):
        folder = _make_folder(self.td)
        res = ras.repack({"kind": "repack", "folder": FOLDER}, settings={}, base=self.td,
                         share_mod_=self._fake_share(), qa_fn=self._qa(True), log=lambda *_: None)
        self.assertTrue(res.get("ok"), res.get("error"))
        self.assertEqual(res.get("code"), "repacked")
        self.assertEqual(res.get("frames"), 2)
        self.assertEqual(res.get("archived"), 4)
        self.assertTrue(res.get("selfQaPass"))
        self.assertIn("검수 패키지 새로 만듦", res.get("message"))
        self.assertIn("자체 검수 합격", res.get("message"))
        # QA 는 옛 시트가 아니라 새로 뽑은 시트를 봤다
        self.assertEqual(self.calls["qa"]["sheet"], b"NEW-SHEET")
        self.assertEqual(self.calls["qa"]["title"], TITLE)
        # finish 에 새 selfQa 결과와 기존 업로드 정보가 그대로 전달된다
        f = self.calls["finish"]
        self.assertTrue(f["result"]["selfQaPass"])
        self.assertEqual(f["result"]["selfQa"]["summary"], "좋습니다")
        self.assertTrue(f["force_github"])
        self.assertEqual(f["upload"]["videoId"], "jbKm7mB7OqM")
        self.assertEqual(f["upload"]["shorts"]["url"], "https://youtu.be/UksFI-wMKLU")
        # 폴더 루트 사본도 새것
        self.assertEqual(open(os.path.join(folder, "콘택트시트.jpg"), "rb").read(), b"NEW-SHEET")
        rep = util.read_json(os.path.join(folder, "검수보고.json"), {})
        self.assertTrue(rep.get("selfQaPass"))
        # 옛 판은 보관
        hold = [d for d in os.listdir(os.path.join(folder, "검수")) if d.startswith("이전_")]
        self.assertEqual(len(hold), 1)
        self.assertTrue(os.path.isfile(os.path.join(folder, "검수", hold[0], "패키지",
                                                    "frames", "frame_01.jpg")))

    def test_repack_qa_warning_propagates(self):
        _make_folder(self.td)
        res = ras.repack({"kind": "repack", "folder": FOLDER}, settings={}, base=self.td,
                         share_mod_=self._fake_share(), qa_fn=self._qa(False), log=lambda *_: None)
        self.assertTrue(res.get("ok"))
        self.assertFalse(res.get("selfQaPass"))
        self.assertIn("자체 검수 주의", res.get("message"))
        self.assertTrue(self.calls["finish"]["result"]["selfQaIssues"])

    def test_repack_failures(self):
        r = ras.repack({"kind": "repack"}, settings={}, base=self.td, log=lambda *_: None)
        self.assertEqual(r["code"], "folder_missing")
        r = ras.repack({"kind": "repack", "folder": "없는폴더"}, settings={}, base=self.td,
                       log=lambda *_: None)
        self.assertEqual(r["code"], "folder_not_found")
        td2 = tempfile.mkdtemp(prefix="hm2359_rp2_")
        self.addCleanup(shutil.rmtree, td2, True)
        _make_folder(td2, with_pkg=False, with_report=False)
        r = ras.repack({"kind": "repack", "folder": FOLDER}, settings={}, base=td2,
                       share_mod_=self._fake_share(), qa_fn=self._qa(True), log=lambda *_: None)
        self.assertEqual(r["code"], "no_report")
        td3 = tempfile.mkdtemp(prefix="hm2359_rp3_")
        self.addCleanup(shutil.rmtree, td3, True)
        _make_folder(td3, with_video=False)
        r = ras.repack({"kind": "repack", "folder": FOLDER}, settings={}, base=td3,
                       share_mod_=self._fake_share(), qa_fn=self._qa(True), log=lambda *_: None)
        self.assertEqual(r["code"], "no_video")

    def test_repack_without_frames_fails_before_touching_report(self):
        folder = _make_folder(self.td)

        class NoFrames(object):
            SHEET = "콘택트시트.jpg"
            _pick_from_folder = staticmethod(lambda folder: os.path.join(folder, "본편.mp4"))

            @staticmethod
            def extract_frames(*a, **k):
                return {"ok": False, "frames": [], "sheet": "", "error": "ffmpeg 실패"}

            @staticmethod
            def finish(*a, **k):
                raise AssertionError("프레임을 못 뽑았는데 배달하면 안 됩니다")

        r = ras.repack({"kind": "repack", "folder": FOLDER}, settings={}, base=self.td,
                       share_mod_=NoFrames(), qa_fn=self._qa(True), log=lambda *_: None)
        self.assertEqual(r["code"], "frames_failed")
        # 옛 산출물은 지워지지 않고 보관돼 있다
        hold = [d for d in os.listdir(os.path.join(folder, "검수")) if d.startswith("이전_")]
        self.assertEqual(len(hold), 1)


# ================================================================ ⑤ 서버 라우팅
class ServerRepackTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = _load_server()

    def test_remote_execute_routes_repack(self):
        called = {}
        old = self.srv._remote_repack_task

        def fake(cmd):
            called["cmd"] = cmd
            return {"ok": True, "code": "repacked", "message": "ok"}
        self.srv._remote_repack_task = fake
        try:
            res = self.srv._remote_execute({"kind": "repack", "folder": "x"})
        finally:
            self.srv._remote_repack_task = old
        self.assertTrue(res.get("ok"))
        self.assertEqual(called["cmd"]["folder"], "x")

    def test_repack_handler_busy_retry(self):
        old = self.srv.RUNNING["id"]
        self.srv.RUNNING["id"] = "job-1"
        try:
            res = self.srv._remote_repack_task({"kind": "repack", "folder": "x"})
        finally:
            self.srv.RUNNING["id"] = old
        self.assertFalse(res.get("ok"))
        self.assertTrue(res.get("retry"))

    def test_repack_handler_validates_before_touching_disk(self):
        old = self.srv.RUNNING["id"]
        old_hb = (self.srv._hb_event, self.srv._hb_failure)
        old_load = util.load_settings
        self.srv.RUNNING["id"] = None
        self.srv._hb_event = lambda *a, **k: None
        self.srv._hb_failure = lambda *a, **k: None
        util.load_settings = lambda *a, **k: {"mode": "health"}
        try:
            res = self.srv._remote_repack_task({"kind": "repack"})
        finally:
            util.load_settings = old_load
            self.srv._hb_event, self.srv._hb_failure = old_hb
            self.srv.RUNNING["id"] = old
        self.assertFalse(res.get("ok"))
        self.assertEqual(res.get("code"), "folder_missing")


if __name__ == "__main__":
    unittest.main()
