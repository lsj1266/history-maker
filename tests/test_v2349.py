# -*- coding: utf-8 -*-
"""v2.3.49 — 🔧 쇼츠 재굽기(reshorts_task): 검수보고 찾기 수리.

    python -m unittest tests.test_v2349 -v

v2.3.48 은 완성 폴더 루트의 검수보고.json 만 봤는데 실제 폴더에는 `검수/패키지/검수보고.json`
에만 있어 3건이 artifacts_missing 으로 멈췄다 → load_report 가 하위 폴더에서 찾고,
대본.md·메타.json 으로 보강 · chapters `scene` 인덱스 반영 · 본편 링크는 videoId 로 보충.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import remote_cmd as rc        # noqa: E402
from engine import reshorts as rs          # noqa: E402
from engine import updater as updater_mod  # noqa: E402
from engine import util as util_mod        # noqa: E402
from engine import version as version_mod  # noqa: E402

TASK_ID = "auto261226-104835-684"
MAIN_URL = "https://youtu.be/R6fTYCtQOqI"
TITLE = "매일 먹는 이 식습관, 5060 신장 혈관 망치는 5가지 실수"
CAPTION = "특히 50대와 60대분들이 자주 범하는 식습관 실수 5가지가 있습니다."

SCRIPT = """# %s

(후킹) 매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?

[장면: 신장 건강 | kidney]
매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?
특히 50대와 60대분들이 자주 범하는 식습관 실수 5가지가 있습니다.
몸에 좋다고 믿었던 식탁 위 습관들이 문제인데요.

[장면: 나트륨 기준 | sodium]
가장 먼저 체크할 수치는 바로 2,000mg입니다.
공개된 하루 나트륨 권장 기준인데요.

[장면: 국물 습관 | soup]
국물 한 그릇만 마셔도 기준의 절반입니다.
짜게 먹는 습관을 줄여야 합니다.
""" % TITLE

CHAPTERS = [{"t": 0, "scene": 0, "label": "도입"},
            {"t": 30, "scene": 1, "label": "나트륨"},
            {"t": 60, "scene": 2, "label": "국물"}]


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _cmd(**kw):
    raw = {"id": "2026-12-26-reshorts-ep4-v2349", "kind": "reshorts_task", "approved": True,
           "taskId": TASK_ID, "publishMode": "youtube_unlisted", "upload": True,
           "channelId": "algobomyeon", "minVersion": "2.3.49"}
    raw.update(kw)
    return rc.normalize(raw)


# ---------------------------------------------------------------- ① 검수보고 위치 찾기
class LoadReportTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2349_lr_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _report(self, **kw):
        rep = {"kind": "히스토리메이커 검수보고", "version": "2.3.45", "title": TITLE,
               "mode": "health", "duration": 90, "youtubeUrl": MAIN_URL,
               "script": SCRIPT, "chapters": CHAPTERS}
        rep.update(kw)
        return rep

    def test_root_report_first(self):
        util_mod.write_json(os.path.join(self.td, "검수보고.json"), self._report())
        rep, path = rs.load_report(self.td)
        self.assertEqual(os.path.basename(path), "검수보고.json")
        self.assertEqual(rep["title"], TITLE)

    def test_finds_package_report_under_geomshim(self):
        # v2.3.48 이 놓친 실제 자리 — 폴더/검수/패키지/검수보고.json
        d = os.path.join(self.td, "검수", "패키지")
        os.makedirs(d)
        util_mod.write_json(os.path.join(d, "검수보고.json"), self._report())
        rep, path = rs.load_report(self.td)
        self.assertTrue(path.endswith(os.path.join("검수", "패키지", "검수보고.json")))
        self.assertEqual(rep["title"], TITLE)
        self.assertEqual(len(rs.parse_script_scenes(rep["script"])), 3)

    def test_finds_report_in_other_subfolder(self):
        d = os.path.join(self.td, "검수", "예전")
        os.makedirs(d)
        util_mod.write_json(os.path.join(d, "검수보고.json"), self._report())
        rep, path = rs.load_report(self.td)
        self.assertTrue(path.endswith("검수보고.json"))
        self.assertEqual(rep["script"], SCRIPT)

    def test_enriches_from_daebon_and_meta(self):
        # 검수보고 JSON 이 어디에도 없고 대본.md + 메타.json(chapters time) 만 있는 경우
        with open(os.path.join(self.td, "대본.md"), "w", encoding="utf-8") as f:
            f.write(SCRIPT)
        util_mod.write_json(os.path.join(self.td, "메타.json"), {
            "title": TITLE, "mode": "health", "duration": 90,
            "chapters": [{"time": "0:00", "label": "도입"}, {"time": "0:30", "label": "나트륨"},
                         {"time": "1:00", "label": "국물"}]})
        rep, path = rs.load_report(self.td)
        self.assertEqual(path, "")
        self.assertEqual(rep["script"], SCRIPT)
        self.assertEqual([c["t"] for c in rep["chapters"]], [0.0, 30.0, 60.0])
        self.assertEqual(rep["duration"], 90)
        self.assertEqual(rep["mode"], "health")
        plan, scenes, dur, err = rs.build_scene_plan(rep, total=90)
        self.assertEqual(err, "")
        self.assertEqual([p["duration"] for p in plan], [30.0, 30.0, 30.0])

    def test_hhmmss_parse(self):
        self.assertEqual(rs._hhmmss_to_sec("0:25"), 25.0)
        self.assertEqual(rs._hhmmss_to_sec("12:51"), 771.0)
        self.assertEqual(rs._hhmmss_to_sec("1:02:03"), 3723.0)
        self.assertIsNone(rs._hhmmss_to_sec(""))
        self.assertIsNone(rs._hhmmss_to_sec("abc"))


# ---------------------------------------------------------------- ② chapters scene 인덱스
class SceneOffsetTest(unittest.TestCase):
    def test_scene_index_gaps_interpolated(self):
        chapters = [{"t": 0, "scene": 0}, {"t": 20, "scene": 2}, {"t": 50, "scene": 4}]
        rep = {"script": "".join("[장면: s%d | k]\n장면 %d 대사입니다. 둘째 문장.\n\n" % (i, i)
                                 for i in range(5)),
               "chapters": chapters, "duration": 80}
        plan, scenes, dur, err = rs.build_scene_plan(rep, total=80)
        self.assertEqual(err, "")
        self.assertEqual(len(plan), 5)
        offs, acc = [], 0.0
        for p in plan:
            offs.append(acc)
            acc += p["duration"]
        self.assertEqual(offs, [0.0, 10.0, 20.0, 35.0, 50.0])
        self.assertEqual(plan[-1]["duration"], 30.0)
        self.assertEqual(sum(p["duration"] for p in plan), 80.0)

    def test_scene_index_trailing_gap_spread(self):
        chapters = [{"t": 0, "scene": 0}, {"t": 30, "scene": 1}]
        rep = {"script": "".join("[장면: s%d | k]\n장면 %d 대사입니다.\n\n" % (i, i) for i in range(4)),
               "chapters": chapters, "duration": 90}
        plan, scenes, dur, err = rs.build_scene_plan(rep, total=90)
        self.assertEqual(err, "")
        self.assertEqual(len(plan), 4)
        # 1번(30초) 뒤 빈칸 2·3은 30→90 사이 균등 분배 → 50, 70 (마지막 장면은 20초)
        self.assertEqual([p["duration"] for p in plan], [30.0, 20.0, 20.0, 20.0])

    def test_sequential_chapters_without_scene_key_unchanged(self):
        rep = {"script": SCRIPT, "chapters": [{"t": 0}, {"t": 30}, {"t": 60}], "duration": 90}
        plan, scenes, dur, err = rs.build_scene_plan(rep, total=90)
        self.assertEqual([p["duration"] for p in plan], [30.0, 30.0, 30.0])
        start, sec = rs.shorts_mod.pick_window(plan, scenes, dur, target=32.0, card_sec=4.0, xfade=0.0)
        self.assertEqual(start, 0.0)
        self.assertEqual(rs.shorts_mod.pick_caption(plan, scenes, start, sec, xfade=0.0), CAPTION)


# ---------------------------------------------------------------- ③ 실행 — 검수보고가 하위 폴더에만 있어도 성공
class RunFallbackTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2349_run_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(self._restore)
        util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "health"})
        self.folder = os.path.join(self.td, "영상", "건강창고", "2026-12-26_1048_테스트")
        os.makedirs(self.folder)
        for n, data in (("본편.mp4", b"0" * 2048), ("쇼츠_예고편.mp4", b"OLD" * 64)):
            with open(os.path.join(self.folder, n), "wb") as f:
                f.write(data)
        util_mod.write_json(os.path.join(self.folder, "메타.json"), {
            "title": TITLE, "titles": [TITLE, "대체 제목"], "mode": "health",
            "description": "설명 첫 문장.\n\n[안내] 안내", "hashtags": ["#알고보면TV"],
            "tags": ["신장건강"], "duration": 90, "created": "2026-12-26 10:48"})
        util_mod.write_json(os.path.join(self.td, "제작이력.json"), [
            {"title": TITLE, "folder": self.folder, "videoId": "R6fTYCtQOqI",
             "shortsId": "Idu21Auta5g", "batch": TASK_ID, "channelId": "algobomyeon",
             "created": "2026-12-26 11:56:00"}])
        self.uploads = []
        self.rebake_seen = []

    def _restore(self):
        util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT = self.old

    def _write_package_report(self, rep=None):
        d = os.path.join(self.folder, "검수", "패키지")
        os.makedirs(d, exist_ok=True)
        rep = rep if rep is not None else {
            "kind": "히스토리메이커 검수보고", "version": "2.3.45", "title": TITLE, "mode": "health",
            "folder": self.folder, "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
            "duration": 90, "youtubeUrl": MAIN_URL, "shortsUrl": "https://youtu.be/Idu21Auta5g",
            "script": SCRIPT, "chapters": CHAPTERS}
        util_mod.write_json(os.path.join(d, "검수보고.json"), rep)

    def _fake_rebake(self, folder, report, meta, settings, channel_name="", log=None, **kw):
        self.rebake_seen.append(report)
        sp = os.path.join(folder, "쇼츠_예고편.mp4")
        with open(sp, "wb") as f:
            f.write(b"NEW-SHORTS" * 8)
        return {"ok": True, "code": "", "error": "", "start": 0.0, "sec": 32.0, "bodySec": 28.0,
                "caption": CAPTION, "hookTitle": TITLE, "badge": "알고보면",
                "backup": "쇼츠_예고편_구버전.mp4", "shorts": "쇼츠_예고편.mp4", "shortsPath": sp,
                "duration": 32.0, "width": 1080, "height": 1920, "size": 1024,
                "frame": {"subtitleLines": [], "titleLines": []}, "scenes": 3, "video": "본편.mp4"}

    def _run(self, **kw):
        def upload_fn(shorts_path, title, description, tags, privacy, publish_at, tok, log):
            self.uploads.append({"title": title, "description": description, "privacy": privacy,
                                 "tags": tags})
            return {"videoId": "SHNEW999", "url": "https://youtu.be/SHNEW999", "privacy": privacy}
        args = dict(settings=util_mod.load_settings(), base=self.td,
                    ledger_path_=rs.ledger_path(self.td),
                    status_fn=lambda mode, ch: {"connected": True, "state": "ok"},
                    token_reader=lambda mode, ch: {"channel": {"id": "UCDzu0AlMNMF4VlOR70bCafA"}},
                    token_fn=lambda mode, ch: "TOKEN",
                    upload_fn=upload_fn, publish_preview=False)
        args.update(kw)
        with mock.patch.object(rs, "rebake", side_effect=self._fake_rebake):
            return rs.run(_cmd(), **args)

    def test_package_report_is_found_and_used(self):
        self._write_package_report()
        res = self._run()
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["shortsId"], "SHNEW999")
        rep = self.rebake_seen[0]
        self.assertEqual(rep["title"], TITLE)
        self.assertIn("신장", rep["script"])
        self.assertEqual(rep["youtubeUrl"], MAIN_URL)

    def test_daebon_meta_fallback_when_no_report_json(self):
        with open(os.path.join(self.folder, "대본.md"), "w", encoding="utf-8") as f:
            f.write(SCRIPT)
        meta = util_mod.read_json(os.path.join(self.folder, "메타.json"), {})
        meta["chapters"] = [{"time": "0:00", "label": "도입"}, {"time": "0:30", "label": "나트륨"},
                            {"time": "1:00", "label": "국물"}]
        util_mod.write_json(os.path.join(self.folder, "메타.json"), meta)
        res = self._run()
        self.assertTrue(res["ok"], res)
        rep = self.rebake_seen[0]
        self.assertEqual(len(rs.parse_script_scenes(rep["script"])), 3)
        self.assertEqual([c["t"] for c in rep["chapters"]], [0.0, 30.0, 60.0])

    def test_nothing_to_read_is_artifacts_missing(self):
        res = self._run()
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "artifacts_missing")
        self.assertIn("검수보고.json", res["error"])
        self.assertEqual(self.uploads, [])

    def test_main_url_falls_back_to_history_video_id(self):
        self._write_package_report({
            "kind": "히스토리메이커 검수보고", "title": TITLE, "mode": "health",
            "duration": 90, "script": SCRIPT, "chapters": CHAPTERS})   # youtubeUrl 없음
        res = self._run()
        self.assertTrue(res["ok"], res)
        self.assertIn("본편 전체 보기 " + MAIN_URL, self.uploads[0]["description"])

    def test_report_without_chapters_is_reshoot_data_missing(self):
        self._write_package_report({"title": TITLE, "mode": "health", "duration": 90,
                                    "script": SCRIPT, "chapters": []})
        res = self._run()
        self.assertFalse(res["ok"])
        self.assertEqual(res["code"], "reshoot_data_missing")


# ---------------------------------------------------------------- ④ 버전
class VersionTest(unittest.TestCase):
    def test_version_is_2349_and_readme(self):
        # v2.3.50 — 이후 버전에서도 통과하도록 '이상'으로 확인한다(v2.3.49 가 test_v2348 에 한 것과 같은 방식)
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 49))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, vj.get("zip") or "")
        self.assertEqual(len(vj.get("sha256") or ""), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.49 자세히", readme)
        self.assertIn("## v2.3.48 자세히", readme)


if __name__ == "__main__":
    unittest.main()
