# -*- coding: utf-8 -*-
"""v2.3.13 — 실시간 상태 보고 (`cmd` 브랜치 `sync/history_state.json`).

성재님 2026-12-16 11:34
  "그럼 실시간 버전 보고를 파일을 네가 만들면 되잖아."
  → 로이가 '지금 깔린 버전·작업 상태'를 영상 기록이 아니라 실시간 파일로 본다.

① heartbeat.build_state — version·updatedAt·device·status·currentTask·lastTask·updater·veoOpening
② push_once — 검수 배달과 같은 토큰/방식으로 파일 **하나만** 올린다 (토큰 없으면 조용히 건너뜀)
③ 기동 1회 + 10분 주기 + 이벤트(명령 시작/완료·업데이트 직전) — 커밋이 쏟아지지 않게 60초 간격
④ 같은 브랜치에 검수 패키지와 동시에 올라가지 않게 share.PUSH_LOCK
⑤ 업데이트 직전 보고(updater before_apply)와 서버 연결 지점
"""
import base64
import inspect
import json
import os
import sys
import threading
import time
import unittest
import unittest.mock as mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import heartbeat as hb      # noqa: E402
from engine import share as share_mod   # noqa: E402
from engine import updater as updater_mod  # noqa: E402

SETTINGS = {"githubToken": "ghp_test", "githubRepo": "lsj1266/history-maker",
            "githubBranch": "cmd", "stateReport": True, "autoUpdate": True,
            "mode": "history", "veoOpening": True, "openingClips": 1}

RUNNING_SNAP = {
    "runningJob": {"kind": "batch", "id": "auto261216-1155-1", "title": "475년 백제 한성 함락",
                   "stepName": "그림 그리는 중", "message": "3/12장", "overall": 41.5,
                   "elapsed": 420, "count": 1},
    "mode": "history",
    "veoOpening": True,
    "openingClips": 1,
    "remote": {"lastCheck": "2026-12-16 11:55:00", "lastResult": "ran",
               "lastId": "2026-12-16-hm-11", "lastTitle": "백제 편 · 1편"},
}


def fake_http(responses):
    """(url 조각, 상태, 본문[, 메서드]) 규칙을 순서대로 맞춰 주는 가짜 통신 (test_share 와 같은 방식)."""
    calls = []

    def _http(method, url, headers, data=None, timeout=None):
        calls.append({"method": method, "url": url, "headers": headers, "data": data})
        for rule in responses:
            key, status, body = rule[0], rule[1], rule[2]
            method_want = rule[3] if len(rule) > 3 else None
            if key in url and (method_want is None or method_want == method):
                return status, body
        return 404, {"message": "not found"}

    _http.calls = calls
    return _http


def push_rules():
    return [
        ("/git/ref/heads/cmd", 200, {"object": {"sha": "head1"}}, "GET"),
        ("/git/commits/head1", 200, {"tree": {"sha": "tree1"}}, "GET"),
        ("/git/blobs", 201, {"sha": "blobX"}, "POST"),
        ("/git/trees", 201, {"sha": "tree2"}, "POST"),
        ("/git/commits", 201, {"sha": "commit2"}, "POST"),
        ("/git/refs/heads/cmd", 200, {"object": {"sha": "commit2"}}, "PATCH"),
    ]


def pushed_payload(http):
    """마지막으로 올린 blob 본문 → dict."""
    blobs = [c for c in http.calls if c["url"].endswith("/git/blobs")]
    body = json.loads(blobs[-1]["data"].decode("utf-8"))
    return json.loads(base64.b64decode(body["content"]).decode("utf-8")), body


class BuildStateTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()

    def tearDown(self):
        hb._reset_for_tests()

    def test_idle_when_nothing_runs(self):
        st = hb.build_state(snapshot={}, settings=SETTINGS)
        self.assertEqual(st["schema"], 1)
        self.assertEqual(st["status"], "idle")
        self.assertIsNone(st["currentTask"])
        self.assertIn("쉬는 중", st["statusNote"])
        self.assertTrue(st["version"])
        self.assertTrue(st["updatedAt"])
        self.assertTrue(st["device"])
        self.assertIn("sync/history_state.json", st["stateUrl"])

    def test_running_task_is_described(self):
        st = hb.build_state(snapshot=RUNNING_SNAP, settings=SETTINGS)
        self.assertEqual(st["status"], "running")
        task = st["currentTask"]
        self.assertEqual(task["id"], "auto261216-1155-1")
        self.assertEqual(task["title"], "475년 백제 한성 함락")
        self.assertEqual(task["stepName"], "그림 그리는 중")
        self.assertEqual(task["overall"], 41.5)
        self.assertIn("제작 중", st["statusNote"])
        self.assertIn("41.5%", st["statusNote"])
        self.assertEqual(st["mode"], "history")
        self.assertEqual(st["remote"]["lastId"], "2026-12-16-hm-11")

    def test_updating_status_wins(self):
        st = hb.build_state(snapshot=RUNNING_SNAP, settings=SETTINGS, status="updating")
        self.assertEqual(st["status"], "updating")
        self.assertIn("업데이트", st["statusNote"])
        # 진행 중이던 작업 정보는 지우지 않는다
        self.assertIsNotNone(st["currentTask"])

    def test_last_task_remains_after_finish(self):
        self.assertIsNone(hb.build_state(snapshot=RUNNING_SNAP, settings=SETTINGS)["lastTask"])
        st = hb.build_state(snapshot={}, settings=SETTINGS)
        self.assertEqual(st["status"], "idle")
        self.assertEqual(st["lastTask"]["id"], "auto261216-1155-1")
        self.assertTrue(st["lastTask"]["endedAt"])

    def test_opening_fields(self):
        st = hb.build_state(snapshot={}, settings=dict(SETTINGS, veoOpening=True, openingClips=3))
        self.assertTrue(st["veoOpening"])
        self.assertEqual(st["openingClips"], 3)
        st2 = hb.build_state(snapshot={}, settings=dict(SETTINGS, veoOpening=False, openingClips=2))
        self.assertFalse(st2["veoOpening"])
        self.assertEqual(st2["openingClips"], 1, "2컷 같은 값은 1컷으로")

    def test_updater_state_is_included(self):
        up = {"enabled": True, "lastCheck": "2026-12-16 11:50:00", "lastResult": "uptodate",
              "latest": "2.3.13", "applied": "", "message": "최신 버전입니다", "upToDate": True}
        st = hb.build_state(snapshot={}, settings=SETTINGS, updater=up)
        self.assertEqual(st["updater"]["latest"], "2.3.13")
        self.assertTrue(st["updater"]["upToDate"])
        self.assertIn("최신 버전", st["statusNote"])

    def test_iso_time_has_timezone(self):
        st = hb.build_state(snapshot={}, settings=SETTINGS)
        self.assertRegex(st["updatedAtIso"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")


class PayloadTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()

    def test_small_and_readable(self):
        st = hb.build_state(snapshot=RUNNING_SNAP, settings=SETTINGS)
        data = hb.payload_bytes(st)
        self.assertLess(len(data), 4096, "10분마다 올리는 파일이라 가벼워야 한다")
        body = json.loads(data.decode("utf-8"))
        self.assertEqual(body["version"], st["version"])
        self.assertIn("475년 백제", data.decode("utf-8"), "한글이 깨지지 않은 UTF-8 JSON")

    def test_trims_when_over_limit(self):
        old = hb.MAX_BYTES
        hb.MAX_BYTES = 200
        try:
            st = hb.build_state(snapshot=RUNNING_SNAP, settings=SETTINGS)
            data = hb.payload_bytes(st)
        finally:
            hb.MAX_BYTES = old
        self.assertLessEqual(len(data), old)
        self.assertTrue(json.loads(data.decode("utf-8"))["version"])


class GithubCfgTest(unittest.TestCase):
    def test_uses_shared_token_and_branch(self):
        cfg = hb.github_cfg(SETTINGS)
        self.assertEqual(cfg["token"], "ghp_test")
        self.assertEqual(cfg["repo"], "lsj1266/history-maker")
        self.assertEqual(cfg["branch"], "cmd")
        self.assertTrue(cfg["enabled"])

    def test_defaults_and_off(self):
        cfg = hb.github_cfg({"stateReport": False})
        self.assertEqual(cfg["repo"], share_mod.DEFAULT_REPO)
        self.assertEqual(cfg["branch"], share_mod.DEFAULT_BRANCH)
        self.assertEqual(cfg["token"], "")
        self.assertFalse(cfg["enabled"])

    def test_state_url(self):
        self.assertEqual(hb.state_url(),
                         "https://raw.githubusercontent.com/lsj1266/history-maker/cmd/"
                         "sync/history_state.json")


class PushTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()

    def tearDown(self):
        hb._reset_for_tests()

    def test_pushes_one_file_to_cmd_branch(self):
        http = fake_http(push_rules())
        out = hb.push_once(snapshot=RUNNING_SNAP, settings=SETTINGS, http=http)
        self.assertTrue(out["ok"], out)
        self.assertEqual(out["commit"], "commit2")
        body = json.loads(http.calls[2]["data"].decode("utf-8"))
        self.assertEqual(body["encoding"], "base64")
        tree = [c for c in http.calls if c["url"].endswith("/git/trees")][0]
        entries = json.loads(tree["data"].decode("utf-8"))["tree"]
        self.assertEqual(len(entries), 1, "다른 파일(remote_cmd.json·검수 패키지)은 건드리지 않는다")
        self.assertEqual(entries[0]["path"], "sync/history_state.json")
        payload, _ = pushed_payload(http)
        self.assertEqual(payload["status"], "running")
        self.assertEqual(payload["currentTask"]["title"], "475년 백제 한성 함락")
        self.assertTrue(payload["version"])

    def test_commit_message_says_state_report(self):
        http = fake_http(push_rules())
        hb.push_once(snapshot=RUNNING_SNAP, settings=SETTINGS, http=http, status="updating")
        commit = [c for c in http.calls if c["url"].endswith("/git/commits")][0]
        msg = json.loads(commit["data"].decode("utf-8"))["message"]
        self.assertIn("상태 보고", msg)
        self.assertIn("업데이트 직전", msg)

    def test_no_token_skips_quietly(self):
        http = fake_http(push_rules())
        out = hb.push_once(snapshot=RUNNING_SNAP, settings={"stateReport": True}, http=http)
        self.assertFalse(out["ok"])
        self.assertIn("토큰", out["skipped"])
        self.assertEqual(http.calls, [], "토큰이 없으면 통신하지 않는다")

    def test_disabled_skips(self):
        http = fake_http(push_rules())
        out = hb.push_once(snapshot=RUNNING_SNAP, settings=dict(SETTINGS, stateReport=False), http=http)
        self.assertFalse(out["ok"])
        self.assertIn("꺼져", out["skipped"])
        self.assertEqual(http.calls, [])

    def test_api_failure_is_swallowed(self):
        http = fake_http([("/git/ref/heads/cmd", 500, {"message": "boom"}, "GET")])
        out = hb.push_once(snapshot=RUNNING_SNAP, settings=SETTINGS, http=http)
        self.assertFalse(out["ok"])
        self.assertTrue(out["error"])
        self.assertEqual(hb.status()["ok"], False)

    def test_status_remembers_last_push(self):
        http = fake_http(push_rules())
        hb.push_once(snapshot={}, settings=SETTINGS, http=http)
        st = hb.status()
        self.assertTrue(st["ok"])
        self.assertEqual(st["commit"], "commit2")
        self.assertIn("history_state.json", st["url"])


class BackgroundTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()

    def tearDown(self):
        hb._reset_for_tests()

    def _blobs(self, http):
        return len([c for c in http.calls if c["url"].endswith("/git/blobs")])

    def test_first_report_then_event_report(self):
        http = fake_http(push_rules())
        with mock.patch.object(hb.util, "load_settings", lambda: dict(SETTINGS)):
            hb.start_background(snapshot=lambda: RUNNING_SNAP, http=http,
                                delay=0, interval=30, min_gap=0)
            for _ in range(100):
                if self._blobs(http):
                    break
                time.sleep(0.05)
            self.assertEqual(self._blobs(http), 1, "켜면 1회 올린다")
            hb.record_event("batch-start")
            for _ in range(100):
                if self._blobs(http) >= 2:
                    break
                time.sleep(0.05)
            self.assertGreaterEqual(self._blobs(http), 2, "명령이 시작되면 바로 한 번 더")

    def test_record_event_does_not_block(self):
        t0 = time.time()
        for i in range(50):
            hb.record_event("x%d" % i)
        self.assertLess(time.time() - t0, 1.0, "이벤트는 통신하지 않고 깨우기만 한다")


class PushLockTest(unittest.TestCase):
    def test_two_pushes_never_overlap(self):
        class Guard:
            def __init__(self):
                self.lock = threading.Lock()
                self.inside = 0
                self.max_inside = 0

            def __call__(self, method, url, headers, data=None, timeout=None):
                with self.lock:
                    self.inside += 1
                    self.max_inside = max(self.max_inside, self.inside)
                try:
                    time.sleep(0.01)
                    if method == "GET" and "/git/ref/heads/cmd" in url:
                        return 200, {"object": {"sha": "head1"}}
                    if method == "GET" and "/git/commits/head1" in url:
                        return 200, {"tree": {"sha": "tree1"}}
                    if url.endswith("/git/blobs"):
                        return 201, {"sha": "blobX"}
                    if url.endswith("/git/trees"):
                        return 201, {"sha": "tree2"}
                    if method == "POST" and url.endswith("/git/commits"):
                        return 201, {"sha": "commit2"}
                    if method == "PATCH" and "/git/refs/heads/cmd" in url:
                        return 200, {"object": {"sha": "commit2"}}
                    return 404, {"message": "not found"}
                finally:
                    with self.lock:
                        self.inside -= 1

        guard = Guard()
        cfg = hb.github_cfg(SETTINGS)
        results = []

        def _push(i):
            results.append(share_mod.push_github([("f%d.json" % i, b"{}")], cfg, http=guard))

        threads = [threading.Thread(target=_push, args=(i,)) for i in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(guard.max_inside, 1, "같은 브랜치 PATCH 가 겹치면 422 가 난다")
        self.assertTrue(all(r["ok"] for r in results), results)


class UpdaterHookTest(unittest.TestCase):
    def _info(self):
        return {"version": "9.9.9", "zip": "https://example.com/u.zip", "sha256": "", "notes": ""}

    def _run(self, before_apply):
        calls = []

        def _download(url, dest, timeout=None, max_bytes=None, log=None):
            with open(dest, "wb") as f:
                f.write(b"zip")
            return 3, "digest"

        def _apply(zp, base=None, log=None, expected_version=""):
            calls.append("apply")
            return {"files": 1, "updated": [], "skipped": [], "failed": []}

        with mock.patch.object(updater_mod, "current_version", return_value="2.3.12"), \
                mock.patch.object(updater_mod, "check",
                                  return_value={"ok": True, "info": self._info(), "latest": "9.9.9",
                                                "current": "2.3.12", "newer": True, "newerOk": False,
                                                "checked": "2026-12-16 11:50:00"}), \
                mock.patch.object(updater_mod, "zip_url_of", return_value=("https://example.com/u.zip", "")), \
                mock.patch.object(updater_mod, "download", side_effect=_download), \
                mock.patch.object(updater_mod, "apply_zip", side_effect=_apply), \
                mock.patch.object(updater_mod, "write_state", side_effect=lambda **kw: {}), \
                mock.patch.object(updater_mod, "_write_json", side_effect=lambda *a, **kw: None):
            res = updater_mod.check_and_update(before_apply=before_apply)
        return res, calls

    def test_before_apply_runs_before_apply(self):
        order = []
        res, _ = self._run(lambda latest: order.append("before:" + latest))
        self.assertTrue(res["ok"], res)
        self.assertEqual(order, ["before:9.9.9"])
        self.assertEqual(len(order), 1)

    def test_before_apply_error_does_not_block_update(self):
        def _boom(latest):
            raise RuntimeError("통신 실패")

        res, calls = self._run(_boom)
        self.assertTrue(res["ok"])
        self.assertEqual(calls, ["apply"], "상태 보고가 실패해도 업데이트는 그대로")

    def test_background_accepts_hook(self):
        self.assertIn("before_apply", inspect.signature(updater_mod.start_background).parameters)
        self.assertIn("before_apply", inspect.signature(updater_mod.check_and_update).parameters)


def load_server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("srv_v2313", os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class ServerWiringTest(unittest.TestCase):
    """⑤ 서버가 실제로 붙였는가 — 스냅숏·이벤트·기동·업데이트 직전."""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            cls.src = f.read()
        cls.srv = load_server()

    def test_snapshot_collects_running_job(self):
        snap = self.srv._hb_snapshot()
        self.assertIn("runningJob", snap)
        self.assertIn("remote", snap)
        self.assertIn("mode", snap)
        self.assertIn("veoOpening", snap)
        self.assertIn("openingClips", snap)
        self.assertNotIn("geminiKeys", json.dumps(snap), "비밀 키는 상태 보고에 싣지 않는다")

    def test_event_helper_is_safe(self):
        self.srv._hb_event("test")          # 예외 없이 즉시 반환

    def test_hooks_present(self):
        for line in ('_hb_event("batch-start")', '_hb_event("job-end")', '_hb_event("batch-end")',
                     'heartbeat_mod.start_background(', 'before_apply=',
                     '"stateReport": heartbeat_mod.status()'):
            self.assertIn(line, self.src, line)

    def test_heartbeat_never_blocks_start(self):
        # start_auto_batch 가 상태 보고를 기다리지 않는다 (통신은 하트비트 스레드 몫)
        i = self.src.index('_hb_event("batch-start")')
        block = self.src[i - 400:i + 200]
        self.assertIn("threading.Thread(target=run_batch", block)


class SettingsTest(unittest.TestCase):
    def test_state_report_default_on(self):
        from engine import util
        self.assertTrue(util.DEFAULT_SETTINGS.get("stateReport"))
        s = util.load_settings()
        self.assertIn("stateReport", s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
