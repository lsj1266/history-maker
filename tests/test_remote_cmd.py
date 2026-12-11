# -*- coding: utf-8 -*-
"""v2.2 원격 명령 테스트 — 진짜 HTTP 서버로 remote_cmd.json 을 내려 주고 확인한다.

    python -m unittest tests.test_remote_cmd -v
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import remote_cmd as rc  # noqa: E402


class JsonServer:
    """경로마다 문자열을 내려 주는 작은 서버 (404가 기본)."""

    def __init__(self, root):
        self.root = root
        self.hits = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.hits.append({"path": self.path, "headers": dict(self.headers)})
                name = self.path.split("?")[0].lstrip("/")
                p = os.path.join(outer.root, name)
                if not os.path.isfile(p):
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                with open(p, "rb") as f:
                    data = f.read()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base(self):
        return "http://127.0.0.1:%d" % self.port

    def put(self, name, data):
        p = os.path.join(self.root, name)
        if isinstance(data, (dict, list)):
            data = json.dumps(data, ensure_ascii=False)
        with open(p, "w", encoding="utf-8") as f:
            f.write(data)
        return p

    def close(self):
        self.httpd.shutdown()


CMD_OK = {
    "id": "2026-12-11-hm-01",
    "kind": "auto_batch",
    "count": 3,
    "topic": "",
    "minutes": 15,
    "sceneSec": 12,
    "publishMode": "youtube_schedule",
    "approved": True,
}


class ParseTest(unittest.TestCase):
    def test_single_object(self):
        c = rc.parse_payload(CMD_OK)
        self.assertEqual(len(c), 1)
        self.assertEqual(c[0]["id"], "2026-12-11-hm-01")
        self.assertEqual(c[0]["action"], "scheduled")
        self.assertEqual(c[0]["minutes"], 15)
        self.assertTrue(c[0]["approved"])

    def test_commands_list(self):
        c = rc.parse_payload({"commands": [CMD_OK, dict(CMD_OK, id="hm-02")]})
        self.assertEqual([x["id"] for x in c], ["2026-12-11-hm-01", "hm-02"])

    def test_list_root(self):
        self.assertEqual(len(rc.parse_payload([CMD_OK])), 1)

    def test_disabled_means_nothing(self):
        self.assertEqual(rc.parse_payload({"enabled": False, "commands": [CMD_OK]}), [])

    def test_empty_and_broken(self):
        for v in ("", "   ", None, "{", "[]", 42, {"x": 1}):
            self.assertEqual(rc.parse_payload(v), [], msg=repr(v))

    def test_id_required(self):
        self.assertEqual(rc.parse_payload({"kind": "auto_batch", "approved": True}), [])

    def test_publish_modes(self):
        self.assertEqual(rc.publish_action("youtube_schedule"), "scheduled")
        self.assertEqual(rc.publish_action("scheduled"), "scheduled")
        self.assertEqual(rc.publish_action("youtube_unlisted"), "unlisted")
        self.assertEqual(rc.publish_action("local"), "local")
        self.assertEqual(rc.publish_action(""), "local")
        self.assertEqual(rc.publish_action("weird"), "local")

    def test_clamps(self):
        self.assertEqual(rc.clamp_count(2), 3)      # 1·3·5만 지원
        self.assertEqual(rc.clamp_count(4), 5)
        self.assertEqual(rc.clamp_count("x"), 1)
        self.assertEqual(rc.clamp_minutes(7), 5)
        self.assertEqual(rc.clamp_minutes(20), 15)
        self.assertEqual(rc.clamp_scene_sec(10), 12)
        self.assertEqual(rc.clamp_scene_sec(6), 8)
        self.assertEqual(rc.clamp_hour(99), 10)

    def test_build_request(self):
        req = rc.build_request(rc.normalize(CMD_OK))
        self.assertEqual(req["count"], 3)
        self.assertEqual(req["minutes"], 15)
        self.assertEqual(req["action"], "scheduled")
        self.assertEqual(req["sceneSec"], 12)
        self.assertTrue(req["shorts"])
        self.assertEqual(req["input"], "")

    def test_command_label(self):
        self.assertIn("1편", rc.command_label(rc.normalize(dict(CMD_OK, topic="", count=1))))
        self.assertEqual(rc.command_label(rc.normalize(dict(CMD_OK, topic="명량해전", count=1))), "명량해전")


class SeenTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.seen = os.path.join(self.td, ".remote_seen.json")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_mark_and_load(self):
        c = rc.normalize(CMD_OK)
        self.assertFalse(rc.is_seen(c, self.seen))
        rc.mark_seen(c, "done", {"batchId": "auto1"}, self.seen)
        self.assertTrue(rc.is_seen(c, self.seen))
        self.assertEqual(rc.load_seen(self.seen)[c["id"]]["status"], "done")

    def test_broken_file_is_empty(self):
        with open(self.seen, "w", encoding="utf-8") as f:
            f.write("not json")
        self.assertEqual(rc.load_seen(self.seen), {})

    def test_old_list_format(self):
        with open(self.seen, "w", encoding="utf-8") as f:
            json.dump({"ids": ["a", "b"]}, f)
        self.assertEqual(set(rc.load_seen(self.seen)), {"a", "b"})

    def test_cap_keeps_newest(self):
        old = rc.SEEN_MAX
        rc.SEEN_MAX = 3
        try:
            for i in range(5):
                rc.mark_seen({"id": "id%d" % i}, "done", path=self.seen)
            self.assertEqual(len(rc.load_seen(self.seen)), 3)
            self.assertIn("id4", rc.load_seen(self.seen))
        finally:
            rc.SEEN_MAX = old


class PollTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.srv = JsonServer(self.td)
        self.url = self.srv.base + "/remote_cmd.json"
        self.seen = os.path.join(self.td, ".remote_seen.json")
        self.logs = []
        self.calls = []
        rc._reset_state_for_tests()

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.td, ignore_errors=True)
        rc._reset_state_for_tests()

    def _execute(self, cmd):
        self.calls.append(cmd)
        return {"ok": True, "batchId": "auto-1", "topics": ["테스트 주제"]}

    def test_no_file_is_idle_not_error(self):
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertTrue(out["ok"])
        self.assertEqual(out["status"], "idle")
        self.assertEqual(self.calls, [])

    def test_approved_runs_once(self):
        self.srv.put("remote_cmd.json", CMD_OK)
        a = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(a["status"], "ran")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["action"], "scheduled")
        b = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(b["status"], "idle")
        self.assertEqual(len(self.calls), 1, "같은 id를 두 번 실행하면 안 된다")
        self.assertTrue(os.path.isfile(self.seen))

    def test_unapproved_never_runs(self):
        self.srv.put("remote_cmd.json", dict(CMD_OK, approved=False))
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(out["status"], "ignored")
        self.assertEqual(self.calls, [])

    def test_missing_approved_flag_is_unapproved(self):
        cmd = dict(CMD_OK)
        cmd.pop("approved")
        self.srv.put("remote_cmd.json", cmd)
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(out["status"], "ignored")
        self.assertEqual(self.calls, [])

    def test_busy_retries_then_runs(self):
        self.srv.put("remote_cmd.json", CMD_OK)
        busy = {"ok": False, "retry": True, "error": "이미 작업이 진행 중입니다"}
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=lambda c: busy,
                           log=self.logs.append)
        self.assertEqual(out["status"], "busy")
        self.assertFalse(rc.is_seen(rc.normalize(CMD_OK), self.seen), "기다리는 명령은 처리됨으로 남기지 않는다")
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(out["status"], "ran")
        self.assertEqual(len(self.calls), 1)

    def test_busy_expires(self):
        old = rc.MAX_BUSY_POLLS
        rc.MAX_BUSY_POLLS = 2
        try:
            self.srv.put("remote_cmd.json", CMD_OK)
            busy = {"ok": False, "retry": True, "error": "바쁨"}
            for _ in range(3):
                out = rc.poll_once(url=self.url, seen_path_=self.seen,
                                   execute=lambda c: busy, log=self.logs.append)
            self.assertEqual(out["status"], "busy")
            info = rc.load_seen(self.seen).get(CMD_OK["id"]) or {}
            self.assertEqual(info.get("status"), "expired")
            self.assertEqual(rc.status()["lastResult"], "failed")
        finally:
            rc.MAX_BUSY_POLLS = old

    def test_failure_is_recorded_not_retried(self):
        self.srv.put("remote_cmd.json", CMD_OK)
        bad = {"ok": False, "error": "유튜브가 연결되어 있지 않습니다"}
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=lambda c: bad,
                           log=self.logs.append)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(rc.load_seen(self.seen)[CMD_OK["id"]]["status"], "failed")
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertEqual(out["status"], "idle")
        self.assertEqual(self.calls, [])
        # 15초 뒤 명령이 없어도 실패 안내는 사라지면 안 된다
        self.assertEqual(rc.status(path=self.seen)["lastResult"], "failed")
        self.assertIn("유튜브", rc.status(path=self.seen)["lastError"])

    def test_execute_raises(self):
        self.srv.put("remote_cmd.json", CMD_OK)

        def boom(cmd):
            raise RuntimeError("터짐")

        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=boom, log=self.logs.append)
        self.assertEqual(out["status"], "failed")
        self.assertIn("터짐", rc.status()["lastError"])

    def test_unsupported_kind_ignored(self):
        self.srv.put("remote_cmd.json", dict(CMD_OK, kind="delete_everything"))
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertEqual(out["status"], "ignored")
        self.assertEqual(self.calls, [])
        self.assertEqual(rc.load_seen(self.seen)[CMD_OK["id"]]["status"], "ignored")

    def test_one_command_per_poll_in_order(self):
        self.srv.put("remote_cmd.json", {"commands": [CMD_OK, dict(CMD_OK, id="hm-02", topic="두 번째")]})
        rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual([c["id"] for c in self.calls], [CMD_OK["id"]])
        rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual([c["id"] for c in self.calls], [CMD_OK["id"], "hm-02"])
        self.assertEqual(self.calls[1]["topic"], "두 번째")

    def test_broken_json_is_idle(self):
        self.srv.put("remote_cmd.json", "{이건 json 아님")
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertTrue(out["ok"])
        self.assertEqual(out["status"], "idle")

    def test_network_error_reported(self):
        out = rc.poll_once(url="http://127.0.0.1:1/remote_cmd.json", seen_path_=self.seen,
                           execute=self._execute, log=self.logs.append, timeout=2)
        self.assertEqual(out["status"], "error")
        self.assertEqual(rc.status()["lastResult"], "error")

    def test_network_error_clears_on_next_success(self):
        rc.poll_once(url="http://127.0.0.1:1/remote_cmd.json", seen_path_=self.seen,
                     execute=self._execute, log=self.logs.append, timeout=1)
        self.assertEqual(rc.status(path=self.seen)["lastResult"], "error")
        self.srv.put("remote_cmd.json", {"enabled": True, "commands": []})
        rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(rc.status(path=self.seen)["lastResult"], "idle")
        self.assertEqual(rc.status(path=self.seen)["lastError"], "")

    def test_status_for_ui(self):
        self.srv.put("remote_cmd.json", CMD_OK)
        rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        st = rc.status(enabled=True, path=self.seen)
        for k in ("enabled", "url", "interval", "lastCheck", "lastResult", "current",
                  "lastId", "lastTitle", "seenCount"):
            self.assertIn(k, st)
        self.assertEqual(st["lastResult"], "ran")
        self.assertEqual(st["seenCount"], 1)
        self.assertTrue(st["url"].endswith("remote_cmd.json"))

    def test_background_thread_runs(self):
        self.srv.put("remote_cmd.json", CMD_OK)
        done = threading.Event()

        def execute(cmd):
            self.calls.append(cmd)
            done.set()
            return {"ok": True, "batchId": "auto-bg", "topics": ["배경 실행"]}

        rc.start_background(execute=execute, interval=0.2, delay=0.1, url=self.url,
                            seen_path_=self.seen, log=self.logs.append)
        self.assertTrue(done.wait(10), "원격 명령 스레드가 명령을 실행하지 않음")
        for _ in range(50):                     # 처리 기록이 쓰일 때까지 잠깐 기다린다
            if self.server_seen():
                break
            time.sleep(0.1)
        self.assertEqual(len(self.server_seen()), 1)
        self.assertEqual(rc.status(path=self.seen)["seenCount"], 1)

    def server_seen(self):
        return [k for k, v in rc.load_seen(self.seen).items() if v.get("status") == "done"]


class CacheBustTest(unittest.TestCase):
    """v2.2.3 — GitHub raw CDN의 5분 캐시를 매번 건너뛴다."""

    def test_cache_bust_adds_timestamp(self):
        u = rc.cache_bust("https://raw.githubusercontent.com/a/b/cmd/remote_cmd.json", now=1700000000)
        self.assertEqual(u, "https://raw.githubusercontent.com/a/b/cmd/remote_cmd.json?t=1700000000")
        self.assertEqual(rc.cache_bust("http://x/y?z=1", now=12), "http://x/y?z=1&t=12")
        self.assertEqual(rc.cache_bust("http://x/y?t=1&z=2", now=99), "http://x/y?t=99&z=2")
        self.assertEqual(rc.cache_bust(""), "")

    def test_cache_bust_differs_per_second(self):
        u = "https://x/remote_cmd.json"
        self.assertNotEqual(rc.cache_bust(u, now=100), rc.cache_bust(u, now=101))

    def test_fetch_sends_no_cache(self):
        td = tempfile.mkdtemp()
        srv = JsonServer(td)
        try:
            srv.put("remote_cmd.json", CMD_OK)
            text, err = rc.fetch(srv.base + "/remote_cmd.json")
            self.assertEqual(err, "")
            self.assertIn(CMD_OK["id"], text)
            hit = srv.hits[-1]
            self.assertIn("?t=", hit["path"])
            self.assertIn("no-cache", hit["headers"].get("Cache-Control", ""))
            self.assertIn("no-cache", hit["headers"].get("Pragma", ""))
        finally:
            srv.close()
            shutil.rmtree(td, ignore_errors=True)

    def test_every_poll_asks_fresh_url(self):
        td = tempfile.mkdtemp()
        srv = JsonServer(td)
        seen = os.path.join(td, ".remote_seen.json")
        try:
            srv.put("remote_cmd.json", {"enabled": True, "commands": []})
            url = srv.base + "/remote_cmd.json"
            rc.poll_once(url=url, seen_path_=seen, log=lambda *_: None)
            rc.poll_once(url=url, seen_path_=seen, log=lambda *_: None)
            paths = [h["path"] for h in srv.hits]
            self.assertEqual(len(paths), 2)
            self.assertTrue(all("?t=" in p for p in paths), paths)
        finally:
            srv.close()
            shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
