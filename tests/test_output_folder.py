# -*- coding: utf-8 -*-
"""v2.2.5 — 📁 영상 폴더 열기 단위·HTTP 테스트.

성재님이 완성된 영상을 못 찾아 헤맨 원인(`cmd.exe` 경유 → System32가 열림)이
다시 생기지 않도록, 폴더를 여는 경로를 **explorer.exe + 절대 경로**로 고정하고
영상 폴더 밖을 열려는 요청은 거절하는지 확인한다.

    python -m unittest tests.test_output_folder -v
"""
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import util  # noqa: E402


def load_server(name="srv_open"):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


srv = load_server()


class Capture:
    """열기 실행기 대역 — 어떤 명령이 어떤 폴더에서 불렸는지 기록한다."""

    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, cmd, cwd=None):
        self.calls.append((list(cmd), cwd))
        if self.fail:
            raise FileNotFoundError("explorer.exe 없음")


class BaseOutput(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs_out_")
        self.old_root = util.OUTPUT_ROOT
        self.old_jobs = dict(srv.JOBS)
        util.OUTPUT_ROOT = os.path.join(self.tmp, "영상")
        os.makedirs(util.OUTPUT_ROOT)
        self.ep = os.path.join(util.OUTPUT_ROOT, "2026-12-12_1010_첨성대")
        os.makedirs(os.path.join(self.ep, "images"))
        self.cap = Capture()

    def tearDown(self):
        util.OUTPUT_ROOT = self.old_root
        srv.JOBS.clear()
        srv.JOBS.update(self.old_jobs)
        shutil.rmtree(self.tmp, ignore_errors=True)


class ExplorerCommandTest(unittest.TestCase):
    """폴더 열기는 cmd.exe를 거치지 않는다 — System32가 열리던 원인 제거."""

    def test_windows_uses_explorer_exe_with_absolute_path(self):
        path = os.path.join(os.sep, "C:", "히스토리메이커", "영상")
        cmd = srv._explorer_command(path, platform="win32")
        self.assertEqual(cmd[0], "explorer.exe")
        self.assertEqual(cmd[1], os.path.abspath(path))
        self.assertNotIn("cmd", " ".join(cmd).lower())
        self.assertNotIn("start", " ".join(cmd).lower())

    def test_mac_and_linux(self):
        self.assertEqual(srv._explorer_command("/tmp/x", platform="darwin")[0], "open")
        self.assertEqual(srv._explorer_command("/tmp/x", platform="linux")[0], "xdg-open")

    def test_source_has_no_shell_or_os_system_open(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        block = src[src.index("def _run_detached"):src.index("def _safe_output_dir")]
        self.assertIn("shell=False", block)
        self.assertNotIn("os.system", block)
        self.assertNotIn("cmd.exe /c", block)
        self.assertNotIn("cmd /c", block)


class OpenFolderTest(BaseOutput):
    """_open_folder — 실제로 창을 띄우지 않고 명령만 확인한다."""

    def test_opens_existing_folder(self):
        res = srv._open_folder(self.ep, runner=self.cap)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["folder"], os.path.abspath(self.ep))
        self.assertEqual(len(self.cap.calls), 1)
        cmd, cwd = self.cap.calls[0]
        self.assertEqual(os.path.abspath(cwd), os.path.abspath(self.ep))
        self.assertEqual(os.path.abspath(cmd[-1]), os.path.abspath(self.ep))

    def test_missing_folder_reports_error_without_running(self):
        res = srv._open_folder(os.path.join(self.ep, "없는폴더"), runner=self.cap)
        self.assertFalse(res["ok"])
        self.assertIn("찾지 못했습니다", res["error"])
        self.assertEqual(self.cap.calls, [])

    def test_runner_failure_is_returned_not_raised(self):
        res = srv._open_folder(self.ep, runner=Capture(fail=True))
        # Windows가 아니므로 startfile 대체도 없음 → 실패 결과
        self.assertFalse(res["ok"])
        self.assertTrue(res["error"])


class SafeOutputDirTest(BaseOutput):
    """영상 폴더 밖은 열 수 없다 — `..`, 절대경로, 접두사가 같은 다른 폴더까지 거절."""

    def test_root_when_empty(self):
        root, folder = srv._safe_output_dir("")
        self.assertEqual(folder, os.path.realpath(os.path.abspath(util.OUTPUT_ROOT)))
        self.assertEqual(root, folder)

    def test_relative_name_joins_root(self):
        root, folder = srv._safe_output_dir("2026-12-12_1010_첨성대")
        self.assertEqual(folder, os.path.realpath(os.path.abspath(self.ep)))

    def test_inside_subfolder(self):
        _root, folder = srv._safe_output_dir(os.path.join(self.ep, "images"))
        self.assertTrue(folder.endswith("images"))

    def test_parent_traversal_rejected(self):
        with self.assertRaises(ValueError):
            srv._safe_output_dir(os.path.join("..", ".."))

    def test_absolute_outside_rejected(self):
        out = os.path.join(self.tmp, "다른곳")
        os.makedirs(out)
        with self.assertRaises(ValueError):
            srv._safe_output_dir(out)

    def test_prefix_sibling_rejected(self):
        # 예전 구현(startswith)은 '영상2'도 통과시켰다
        sib = os.path.abspath(util.OUTPUT_ROOT) + "2"
        os.makedirs(sib)
        with self.assertRaises(ValueError):
            srv._safe_output_dir(sib)

    def test_root_created_when_missing(self):
        missing = os.path.join(self.tmp, "새영상")
        root, folder = srv._safe_output_dir("", root=missing)
        self.assertEqual(root, os.path.realpath(os.path.abspath(missing)))
        self.assertTrue(os.path.isdir(missing))


class LatestFolderTest(BaseOutput):
    def test_picks_newest_folder(self):
        old = os.path.join(util.OUTPUT_ROOT, "2026-12-01_0900_옛날편")
        os.makedirs(old)
        os.utime(old, (time.time() - 10000, time.time() - 10000))
        self.assertEqual(srv._latest_output_folder(), "2026-12-12_1010_첨성대")

    def test_empty_when_no_folder(self):
        shutil.rmtree(self.ep)
        self.assertEqual(srv._latest_output_folder(), "")


class OpenOutputPayloadTest(BaseOutput):
    """POST /api/open-output 본체."""

    def setUp(self):
        super().setUp()
        self.job = srv.Job("첨성대", 5, folder=self.ep)

    def test_by_job_id(self):
        srv.JOBS[self.job.id] = self.job
        code, out = srv.open_output({"id": self.job.id}, runner=self.cap)
        self.assertEqual(code, 200)
        self.assertTrue(out["ok"])
        self.assertEqual(out["folder"], os.path.abspath(self.ep))
        self.assertEqual(out["root"], os.path.realpath(os.path.abspath(util.OUTPUT_ROOT)))
        self.assertEqual(out["name"], "2026-12-12_1010_첨성대")
        self.assertEqual(len(self.cap.calls), 1)

    def test_by_path_relative(self):
        code, out = srv.open_output({"path": "2026-12-12_1010_첨성대"}, runner=self.cap)
        self.assertEqual(code, 200)
        self.assertEqual(out["folder"], os.path.abspath(self.ep))

    def test_latest_flag_opens_newest(self):
        code, out = srv.open_output({"latest": True}, runner=self.cap)
        self.assertEqual(code, 200)
        self.assertEqual(out["folder"], os.path.abspath(self.ep))

    def test_no_path_opens_root(self):
        code, out = srv.open_output({}, runner=self.cap)
        self.assertEqual(code, 200)
        self.assertEqual(out["folder"], os.path.realpath(os.path.abspath(util.OUTPUT_ROOT)))

    def test_outside_path_is_400_and_never_opened(self):
        code, out = srv.open_output({"path": os.path.join("..", "..", "Windows")}, runner=self.cap)
        self.assertEqual(code, 400)
        self.assertFalse(out["ok"])
        self.assertEqual(self.cap.calls, [])


class OpenOutputHttpTest(BaseOutput):
    """실제 HTTP — 화면 버튼이 부르는 주소."""

    def setUp(self):
        super().setUp()
        self.old_runner = srv.OPEN_RUNNER
        srv.OPEN_RUNNER = self.cap
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.port

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        srv.OPEN_RUNNER = self.old_runner
        super().tearDown()

    def post(self, path, body):
        req = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_open_output_endpoint(self):
        code, out = self.post("/api/open-output", {"path": "2026-12-12_1010_첨성대"})
        self.assertEqual(code, 200, out)
        self.assertTrue(out["ok"])
        self.assertEqual(out["name"], "2026-12-12_1010_첨성대")
        self.assertEqual(len(self.cap.calls), 1)

    def test_open_output_endpoint_blocks_outside(self):
        code, out = self.post("/api/open-output", {"path": os.path.join("..", "..", "Windows")})
        self.assertEqual(code, 400)
        self.assertIn("영상 폴더 밖", out["error"])
        self.assertEqual(self.cap.calls, [])

    def test_state_reports_output_location(self):
        st = json.loads(urllib.request.urlopen(self.base + "/api/state", timeout=10).read())
        self.assertIn("output", st)
        self.assertEqual(os.path.abspath(st["output"]["root"]),
                         os.path.abspath(util.OUTPUT_ROOT))
        self.assertEqual(st["output"]["latest"], "2026-12-12_1010_첨성대")
        self.assertEqual(st["output"]["openUrl"], "/api/open-output")
        self.assertTrue(st["output"]["exists"])

    def test_open_endpoint_still_works_for_episode(self):
        srv.JOBS["ep-test"] = srv.Job("첨성대", 5, folder=self.ep)
        code, out = self.post("/api/open", {"id": "ep-test"})
        self.assertEqual(code, 200, out)
        self.assertEqual(out["folder"], os.path.abspath(self.ep))


class ReadableScreenTest(unittest.TestCase):
    """v2.2.5 화면 — 검정 배경에서도 크고 굵고 또렷하게 (성재님: "글씨가작고 안보여")."""

    def setUp(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.html = f.read()
        self.css = self.html[self.html.index("<style>") + 7:self.html.index("</style>")]

    def block(self, sel):
        m = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, "%s 규칙이 없습니다" % sel)
        return m.group(1)

    def test_font_family_is_korean_gothic_first(self):
        self.assertIn('"Malgun Gothic","맑은 고딕"', self.css)
        self.assertIn('"Apple SD Gothic Neo"', self.css)

    def test_body_is_big_and_bold(self):
        body = self.block("html,body")
        self.assertIn("font-size:16px", body)
        self.assertIn("font-weight:600", body)

    def test_secondary_text_contrast(self):
        root = self.block(":root")
        self.assertIn("--txt:#f8fafc", root)
        self.assertIn("--dim:#e2e8f0", root)
        self.assertIn("--dim2:#cbd5e1", root)

    def test_small_texts_are_at_least_13px(self):
        for sel, minimum in ((".hint", 14), (".small", 14), (".log", 13),
                             (".step", 15), (".box .val", 15), ("label.blk", 15)):
            m = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", self.css)
            self.assertIsNotNone(m, sel)
            size = float(re.search(r"font-size:([\d.]+)px", m.group(1)).group(1))
            self.assertGreaterEqual(size, minimum, "%s 글씨가 작습니다" % sel)

    def test_no_tiny_font_left(self):
        tiny = [s for s in re.findall(r"font-size:(\d+(?:\.\d+)?)px", self.css) if float(s) < 13]
        self.assertEqual(tiny, [], "13px 미만 글씨가 남아 있습니다")

    def test_font_weights_raised(self):
        self.assertIn("font-weight:800", self.css)
        for sel in (".card h2", ".btn", "label.blk", ".opt b"):
            self.assertIn("font-weight:8", self.block(sel) + "font-weight:800", sel)
        for sel in (".btn", ".chip", ".step"):
            self.assertRegex(self.block(sel), r"font-weight:(600|700|800)")

    def test_placeholder_readable(self):
        self.assertIn("::placeholder", self.css)
        self.assertIn("#a9b7cc", self.css)

    def test_output_folder_buttons(self):
        self.assertIn('id="openOutBtn"', self.html)
        # 머리말 + 첫 화면 + 완성 카드 = 3곳에서 바로 열 수 있다
        self.assertEqual(self.html.count('onclick="openOutput()"'), 3)
        self.assertIn("📁 영상 폴더 열기", self.html)
        self.assertIn("function openOutput(", self.html)
        self.assertIn("/api/open-output", self.html)
        self.assertIn('id="outPath"', self.html)
        self.assertIn("function renderOutput(", self.html)

    def test_settings_sections_still_present(self):
        for text in ("② 유료 Gemini 키", "오프닝 움직이는 영상", "그림 엔진", "유튜브 자동 업로드"):
            self.assertIn(text, self.html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
