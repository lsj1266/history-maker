# -*- coding: utf-8 -*-
"""자동 업데이트 테스트 — 진짜 HTTP 서버와 진짜 ZIP으로 확인한다."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import updater  # noqa: E402
from engine import version as version_mod  # noqa: E402


def make_zip(path, files, prefix=""):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(prefix + name, data)
    return path


def read(p):
    with open(p, "rb") as f:
        return f.read()


class Updateserver:
    """version.json 과 ZIP을 내려 주는 아주 작은 HTTP 서버."""

    def __init__(self, root):
        self.root = root
        self.hits = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.hits.append(self.path)
                name = self.path.split("?")[0].lstrip("/")
                p = os.path.join(outer.root, name)
                if not os.path.isfile(p):
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                data = read(p)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    @property
    def base(self):
        return "http://127.0.0.1:%d" % self.port

    def close(self):
        self.httpd.shutdown()


class VersionTest(unittest.TestCase):
    def test_cache_bust(self):
        self.assertEqual(updater.cache_bust("https://x/version.json", now=1700000000),
                         "https://x/version.json?t=1700000000")
        self.assertEqual(updater.cache_bust("https://x/v.json?a=1", now=7),
                         "https://x/v.json?a=1&t=7")
        self.assertEqual(updater.cache_bust("https://x/v.json?t=1", now=8),
                         "https://x/v.json?t=8")

    def test_parse(self):
        self.assertEqual(updater.parse_version("2.1.0"), (2, 1, 0))
        self.assertEqual(updater.parse_version("v2.1"), (2, 1, 0))
        self.assertEqual(updater.parse_version("2.10.3"), (2, 10, 3))
        self.assertEqual(updater.parse_version(""), (0, 0, 0))

    def test_newer(self):
        self.assertTrue(updater.is_newer("2.1.1", "2.1.0"))
        self.assertTrue(updater.is_newer("2.2", "2.1.9"))
        self.assertTrue(updater.is_newer("3.0.0", "2.99.99"))
        self.assertFalse(updater.is_newer("2.1.0", "2.1.0"))
        self.assertFalse(updater.is_newer("2.0.9", "2.1.0"))
        self.assertFalse(updater.is_newer("1.9.9", "2.1.0"))

    def test_current_version(self):
        self.assertEqual(updater.current_version(), version_mod.VERSION)
        self.assertGreaterEqual(updater.parse_version(version_mod.VERSION), (2, 1, 0))


class ApplyZipTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.base = os.path.join(self.td, "app")
        os.makedirs(os.path.join(self.base, "engine"))
        os.makedirs(os.path.join(self.base, "영상", "2026-12-11_주제"))
        os.makedirs(os.path.join(self.base, ".tts_cache"))
        # 사용자 데이터 / 보호 대상
        files = {
            "설정.json": b'{"geminiKeys":["SECRET"]}',
            "client_secrets.json": b'{"installed":{"client_id":"x"}}',
            "youtube_token.json": b'{"refresh_token":"y"}',
            ".tts_cache/a.mp3": b"cache",
            "영상/2026-12-11_주제/본편.mp4": b"video",
            "engine/old.py": "옛 코드".encode(),
        }
        for rel, data in files.items():
            p = os.path.join(self.base, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(data)
        # 프로그램 파일
        with open(os.path.join(self.base, "서버.py"), "wb") as f:
            f.write(b"old server")
        with open(os.path.join(self.base, "index.html"), "wb") as f:
            f.write(b"old html")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _zip(self, files, prefix=""):
        p = os.path.join(self.td, "u.zip")
        make_zip(p, files, prefix=prefix)
        return p

    def test_protected_files_kept_program_updated(self):
        z = self._zip({
            "서버.py": b"new server",
            "index.html": b"new html",
            "engine/version.py": b"VERSION='2.2.0'",
            "설정.json": b'{"geminiKeys":["HACKED"]}',
            "client_secrets.json": b"hacked",
            "youtube_token.json": b"hacked",
            "영상/2026-12-11_주제/본편.mp4": b"zero",
            "영상/새영상.mp4": b"added",
            ".tts_cache/a.mp3": b"zero",
            "cache/x.json": b"zero",
            "engine/__pycache__/x.cpython-312.pyc": b"pyc",
            "tools/ffmpeg.exe": b"bin",
        })
        res = updater.apply_zip(z, base=self.base, expected_version="2.2.0")
        self.assertGreaterEqual(res["files"], 3)
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"new server")
        self.assertEqual(read(os.path.join(self.base, "index.html")), b"new html")
        self.assertEqual(read(os.path.join(self.base, "engine", "version.py")), b"VERSION='2.2.0'")
        # 보호 대상 그대로
        self.assertIn(b"SECRET", read(os.path.join(self.base, "설정.json")))
        self.assertEqual(read(os.path.join(self.base, "client_secrets.json")),
                         b'{"installed":{"client_id":"x"}}')
        self.assertEqual(read(os.path.join(self.base, "youtube_token.json")), b'{"refresh_token":"y"}')
        self.assertEqual(read(os.path.join(self.base, "영상", "2026-12-11_주제", "본편.mp4")), b"video")
        self.assertFalse(os.path.exists(os.path.join(self.base, "영상", "새영상.mp4")))
        self.assertEqual(read(os.path.join(self.base, ".tts_cache", "a.mp3")), b"cache")
        self.assertFalse(os.path.exists(os.path.join(self.base, "cache", "x.json")))
        self.assertFalse(os.path.exists(os.path.join(self.base, "engine", "__pycache__", "x.cpython-312.pyc")))
        # 덮어쓰지 않은 기존 파일은 지우지 않는다
        self.assertEqual(read(os.path.join(self.base, "engine", "old.py")), "옛 코드".encode())

    def test_github_archive_prefix(self):
        z = self._zip({"서버.py": b"new server", "engine/version.py": b"v"},
                      prefix="history-maker-main/")
        res = updater.apply_zip(z, base=self.base)
        self.assertEqual(res["files"], 2)
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"new server")
        self.assertFalse(os.path.exists(os.path.join(self.base, "history-maker-main")))

    def test_path_traversal_blocked(self):
        z = self._zip({"../../evil.txt": b"evil", "서버.py": b"new"})
        updater.apply_zip(z, base=self.base)
        self.assertFalse(os.path.exists(os.path.join(self.td, "evil.txt")))
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.td), "evil.txt")))

    def test_empty_zip_raises(self):
        z = self._zip({"영상/a.mp4": b"x", "설정.json": b"{}"})
        with self.assertRaises(RuntimeError):
            updater.apply_zip(z, base=self.base)


class RemoteFlowTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.srvdir = os.path.join(self.td, "www")
        os.makedirs(self.srvdir)
        self.base = os.path.join(self.td, "app")
        os.makedirs(os.path.join(self.base, "engine"))
        with open(os.path.join(self.base, "서버.py"), "w", encoding="utf-8") as f:
            f.write("old")
        with open(os.path.join(self.base, "설정.json"), "w", encoding="utf-8") as f:
            f.write('{"geminiKeys":["KEEP"]}')
        # ZIP
        zp = os.path.join(self.srvdir, "history-maker-9.9.9.zip")
        make_zip(zp, {"서버.py": b"new 9.9.9", "engine/version.py": b"VERSION='9.9.9'",
                      "설정.json": b'{"geminiKeys":["HACK"]}'})
        self.digest = hashlib.sha256(read(zp)).hexdigest()
        self.http = Updateserver(self.srvdir)
        self._old = (updater.STATE_PATH, updater.PENDING_PATH, updater.VERSION_URL)
        updater.STATE_PATH = os.path.join(self.base, ".update_state.json")
        updater.PENDING_PATH = os.path.join(self.base, ".update_pending")
        updater.VERSION_URL = self.http.base + "/version.json"

    def tearDown(self):
        updater.STATE_PATH, updater.PENDING_PATH, updater.VERSION_URL = self._old
        self.http.close()
        shutil.rmtree(self.td, ignore_errors=True)

    def _version_json(self, version="9.9.9", sha=None, notes="테스트"):
        info = {"version": version, "released": "2026-12-11", "notes": notes,
                "zip": self.http.base + "/history-maker-9.9.9.zip",
                "sha256": self.digest if sha is None else sha}
        with open(os.path.join(self.srvdir, "version.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)

    def test_uptodate(self):
        self._version_json(version=updater.current_version())
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "uptodate")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")

    def test_version_json_fetched_without_cache(self):
        self._version_json(version=updater.current_version())
        updater.check_and_update(base=self.base)
        self.assertTrue(any("?t=" in p and p.startswith("/version.json") for p in self.http.hits),
                        self.http.hits)

    def test_disabled(self):
        out = updater.check_and_update(base=self.base, enabled=False)
        self.assertEqual(out["status"], "disabled")

    def test_update_applied_and_pending_written(self):
        self._version_json()
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "updated", msg=str(out))
        self.assertEqual(out["latest"], "9.9.9")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"new 9.9.9")
        self.assertIn(b"KEEP", read(os.path.join(self.base, "설정.json")))
        self.assertTrue(os.path.isfile(updater.PENDING_PATH))
        st = updater.status(enabled=True)
        self.assertEqual(st["applied"], "9.9.9")
        self.assertEqual(st["latest"], "9.9.9")
        # 새로 켜졌을 때 '업데이트됨' 표시가 한 번 남고 pending은 사라진다
        info = updater.mark_started()
        self.assertEqual(info["applied"], "9.9.9")
        self.assertFalse(os.path.isfile(updater.PENDING_PATH))
        self.assertEqual(updater.status()["message"][:2], "새 ")

    def test_sha_mismatch_blocks(self):
        self._version_json(sha="0" * 64)
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "error")
        self.assertIn("검사값", out["error"])
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")
        self.assertFalse(os.path.isfile(updater.PENDING_PATH))

    def test_missing_zip_errors_cleanly(self):
        self._version_json()
        os.remove(os.path.join(self.srvdir, "history-maker-9.9.9.zip"))
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "error")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")

    def test_no_remote_errors_cleanly(self):
        updater.VERSION_URL = self.http.base + "/nope.json"
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "error")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")

    def test_check_only_reports_available(self):
        self._version_json()
        out = updater.check_and_update(base=self.base, apply=False)
        self.assertEqual(out["status"], "available")
        self.assertEqual(out["latest"], "9.9.9")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")

    def test_background_thread_updates_and_calls_back(self):
        self._version_json()
        done = threading.Event()
        seen = {}

        def on_updated(info):
            seen.update(info)
            done.set()

        updater.start_background(is_idle=lambda: True, on_updated=on_updated,
                                 interval=1, delay=0.2, base=self.base)
        self.assertTrue(done.wait(20), msg="업데이트 스레드가 콜백을 부르지 않음")
        self.assertEqual(seen["status"], "updated")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"new 9.9.9")

    def test_background_waits_while_busy(self):
        self._version_json()
        called = threading.Event()
        updater.start_background(is_idle=lambda: False, on_updated=lambda i: called.set(),
                                 interval=1, delay=0.2, base=self.base)
        self.assertFalse(called.wait(2))
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")


class ServerApiTest(unittest.TestCase):
    """서버 /api/update 와 화면 상태."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_update", os.path.join(ROOT, "서버.py"))
        self.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.srv)
        self.td = tempfile.mkdtemp()
        self._set = self.srv.util.SETTINGS_PATH
        self.srv.util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        self._state = updater.STATE_PATH
        updater.STATE_PATH = os.path.join(self.td, ".update_state.json")
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.srv.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.srv.util.SETTINGS_PATH = self._set
        updater.STATE_PATH = self._state
        shutil.rmtree(self.td, ignore_errors=True)

    def _get(self, path):
        import urllib.request
        return json.loads(urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path), timeout=10).read())

    def _post(self, path, body):
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path),
                                     data=json.dumps(body).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=20).read())

    def test_state_has_version_and_update(self):
        st = self._get("/api/state")
        self.assertEqual(st["version"], version_mod.VERSION)
        self.assertIn("update", st)
        self.assertEqual(st["update"]["version"], version_mod.VERSION)
        self.assertTrue(st["update"]["enabled"])

    def test_get_update(self):
        r = self._get("/api/update")
        self.assertTrue(r["ok"])
        self.assertTrue(r["update"]["autoRestart"])
        self.assertEqual(r["update"]["version"], version_mod.VERSION)

    def test_toggle_off_on(self):
        r = self._post("/api/update", {"enabled": False})
        self.assertFalse(r["update"]["enabled"])
        self.assertFalse(self.srv.util.load_settings()["autoUpdate"])
        self.assertFalse(self._get("/api/state")["update"]["enabled"])
        r = self._post("/api/update", {"enabled": True})
        self.assertTrue(r["update"]["enabled"])

    def test_settings_saves_flag(self):
        self._post("/api/settings", {"autoUpdate": False, "validate": False})
        self.assertFalse(self.srv.util.load_settings()["autoUpdate"])

    def test_idle_detection(self):
        self.assertTrue(self.srv._is_idle())
        self.srv.RUNNING["id"] = "x"
        self.assertFalse(self.srv._is_idle())
        self.srv.RUNNING["id"] = None

    def _get_text(self, path):
        import urllib.request
        return json.loads(urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path), timeout=10).read())

    def test_home_shows_badge(self):
        import urllib.request
        home = urllib.request.urlopen("http://127.0.0.1:%d/" % self.port, timeout=10).read().decode("utf-8")
        self.assertIn("verPill", home)
        self.assertIn("자동 업데이트 켜짐", home)
        self.assertIn("v" + version_mod.VERSION, home)
        self.assertIn("checkUpdateNow", home)


if __name__ == "__main__":
    unittest.main()
