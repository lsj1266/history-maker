# -*- coding: utf-8 -*-
"""v2.3.16 — 자동 업데이트가 멈추지 않게 · 업데이트되면 화면이 저절로 새로 고쳐지게.

성재님 2026-12-17 09:22 "히스토리는 업데이트문제해결해"
  · 어제 15:56 이후 v2.3.15 자동 업데이트를 못 잡았다 (확인이 6시간 주기였고, 감시가 한 번 끝나면
    아무도 다시 띄우지 않았다)
  · 껐다 켜도 브라우저 화면에 2.3.14 가 남아 있었다 (탭이 스스로 새로 고치지 못했다)

① updater — 확인 주기 10분, 오류에도 죽지 않는 감시, 감독(supervisor)이 다시 띄운다
② updater — 제작 중에는 20초마다 idle 만 보고, 끝나는 즉시 확인·적용·재기동
③ 상태 보고 — 재기동 뒤에도 applied·latest·upToDate 가 실제 버전과 같다
④ 화면 — 탭을 연 버전과 서버 버전이 다르면 저절로 location.reload(), 제작 중이면 끝난 뒤에
⑤ 서버 — 자동 재기동 때 같은 포트를 먼저 기다려 잡고, 새 창을 또 띄우지 않는다
"""
import hashlib
import json
import os
import socket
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

from engine import heartbeat as hb      # noqa: E402
from engine import updater              # noqa: E402


def make_zip(path, files, prefix=""):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(prefix + name, data)
    return path


def read(p):
    with open(p, "rb") as f:
        return f.read()


class TinyServer:
    """version.json 과 ZIP을 내려 주는 작은 HTTP 서버 (요청 기록을 남긴다)."""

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
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    @property
    def base(self):
        return "http://127.0.0.1:%d" % self.port

    def count(self, needle):
        return sum(1 for h in list(self.hits) if needle in h)

    def close(self):
        self.httpd.shutdown()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.www = os.path.join(self.td, "www")
        os.makedirs(self.www)
        self.base = os.path.join(self.td, "app")
        os.makedirs(os.path.join(self.base, "engine"))
        with open(os.path.join(self.base, "서버.py"), "w", encoding="utf-8") as f:
            f.write("old")
        self.srv = TinyServer(self.www)
        self._old = (updater.STATE_PATH, updater.PENDING_PATH, updater.VERSION_URL)
        updater.STATE_PATH = os.path.join(self.base, ".update_state.json")
        updater.PENDING_PATH = os.path.join(self.base, ".update_pending")
        updater.VERSION_URL = self.srv.base + "/version.json"
        updater._LOOP["stopped"] = False
        updater._BUSY["checking"] = False
        self.zip_path = make_zip(os.path.join(self.www, "history-maker-9.9.9.zip"),
                                 {"서버.py": b"new 9.9.9",
                                  "engine/version.py": b'VERSION = "9.9.9"',
                                  "설정.json": b'{"geminiKeys":["HACK"]}'})

    def tearDown(self):
        updater._LOOP["stopped"] = True          # 이 시험이 띄운 감시 스레드들을 내린다
        time.sleep(0.35)
        updater.STATE_PATH, updater.PENDING_PATH, updater.VERSION_URL = self._old
        updater._LOOP["stopped"] = False
        self.srv.close()

    def version_json(self, version, sha=None):
        info = {"version": version, "released": "2026-12-17",
                "notes": "테스트", "zip": self.srv.base + "/history-maker-9.9.9.zip",
                "sha256": hashlib.sha256(read(self.zip_path)).hexdigest() if sha is None else sha}
        with open(os.path.join(self.www, "version.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, ensure_ascii=False)


# ---------------------------------------------------------------- ① 주기·감시
class WatchCadenceTest(Base):
    def test_check_interval_is_ten_minutes(self):
        self.assertEqual(updater.INTERVAL, 600, "10분마다 확인")
        self.assertLessEqual(updater.BUSY_POLL, 60, "제작 중에는 자주 idle 인지 본다")
        self.assertLessEqual(updater.START_DELAY, 60, "켠 뒤 1분 안에 첫 확인")

    def test_watcher_repeats_checks(self):
        """예전 버그: 켤 때 한 번 확인하고 그 뒤로 다시 보지 않았다."""
        self.version_json(updater.current_version())
        done = threading.Event()
        updater.start_background(is_idle=lambda: True, interval=0.25, delay=0,
                                 on_updated=lambda i: done.set(), base=self.base)
        deadline = time.time() + 8
        while time.time() < deadline and self.srv.count("/version.json") < 3:
            time.sleep(0.05)
        self.assertGreaterEqual(self.srv.count("/version.json"), 3,
                                "설정한 주기마다 계속 확인해야 한다: %s" % self.srv.hits[:8])

    def test_watcher_keeps_going_after_error(self):
        """확인 한 번이 실패해도 감시가 죽지 않고, 다음 차례에 새 버전을 잡는다."""
        (done := threading.Event())
        got = {}
        updater.start_background(is_idle=lambda: True, interval=0.2, delay=0, base=self.base,
                                 on_updated=lambda i: (got.update(i), done.set()))
        time.sleep(0.5)                      # version.json 이 없어 404 → error 기록
        self.assertIn(updater.read_state().get("lastResult"), ("error", ""))
        self.version_json("9.9.9")
        self.assertTrue(done.wait(20), "오류 뒤에도 다음 확인에서 업데이트를 잡아야 한다")
        self.assertEqual(got.get("status"), "updated")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"new 9.9.9")

    def test_watcher_waits_while_running_then_applies(self):
        """영상 제작 중에는 손대지 않고, 끝나면(idle) 바로 적용한다."""
        self.version_json("9.9.9")
        state = {"busy": True}
        done = threading.Event()
        updater.start_background(is_idle=lambda: not state["busy"], interval=0.2, delay=0,
                                 busy_poll=0.05, base=self.base,
                                 on_updated=lambda i: done.set())
        time.sleep(0.5)
        self.assertEqual(self.srv.count("/version.json"), 0,
                         "제작 중에는 원격 확인도 하지 않는다(끝난 뒤 한 번에)")
        self.assertEqual(read(os.path.join(self.base, "서버.py")), b"old")
        state["busy"] = False
        t0 = time.time()
        self.assertTrue(done.wait(20), "idle 이 되면 바로 확인·적용해야 한다")
        self.assertLess(time.time() - t0, 5, "20초를 기다리지 않고 바로 적용")

    def test_update_applies_once_and_stops_watcher(self):
        self.version_json("9.9.9")
        calls = []
        updater.start_background(is_idle=lambda: True, interval=0.15, delay=0, base=self.base,
                                 on_updated=lambda i: calls.append(i))
        deadline = time.time() + 15
        while time.time() < deadline and not calls:
            time.sleep(0.05)
        self.assertTrue(calls, "업데이트 후 on_updated(재기동 요청)가 불려야 한다")
        self.assertTrue(updater._LOOP["stopped"], "재기동 중에는 감시를 다시 띄우지 않는다")
        n = self.srv.count(".zip")
        time.sleep(0.6)
        self.assertEqual(self.srv.count(".zip"), n, "같은 ZIP을 두 번 받지 않는다")


class SupervisorTest(unittest.TestCase):
    def test_supervisor_respawns_dead_watcher(self):
        spawned = []

        def spawn():
            t = threading.Thread(target=lambda: None)   # 바로 끝나는 감시
            t.start()
            spawned.append(t)
            return t

        th = threading.Thread(target=updater._supervise,
                              args=(spawn, lambda: False, None), kwargs={"every": 0.1},
                              daemon=True)
        th.start()
        time.sleep(0.8)
        self.assertGreaterEqual(len(spawned), 2, "감시가 끝나면 감독이 다시 띄운다")

    def test_supervisor_stops_after_update(self):
        spawned = []

        def spawn():
            t = threading.Thread(target=lambda: None)
            t.start()
            spawned.append(t)
            return t

        threading.Thread(target=updater._supervise,
                         args=(spawn, lambda: True, None), kwargs={"every": 0.05},
                         daemon=True).start()
        time.sleep(0.4)
        self.assertEqual(len(spawned), 1, "업데이트 적용 뒤에는 다시 띄우지 않는다")


# ---------------------------------------------------------------- ③ 상태 정확화
class StatusAccuracyTest(Base):
    def _pending(self, applied=None, previous="2.3.15"):
        applied = applied or updater.current_version()
        with open(updater.PENDING_PATH, "w", encoding="utf-8") as f:
            json.dump({"applied": applied, "at": "2026-12-17 09:30:00",
                       "files": 12, "previous": previous}, f)

    def test_mark_started_matches_real_version(self):
        self._pending()
        cur = updater.current_version()
        info = updater.mark_started()
        self.assertEqual(info.get("applied"), cur)
        st = updater.status(enabled=True)
        self.assertEqual(st["version"], updater.current_version())
        self.assertEqual(st["applied"], cur, "재기동 뒤에도 '방금 적용한 버전'이 남는다")
        self.assertEqual(st["latest"], cur)
        self.assertTrue(st["upToDate"], "지금 버전이 최신이면 upToDate=True")
        self.assertEqual(st["message"][:2], "새 ")
        self.assertFalse(os.path.isfile(updater.PENDING_PATH))

    def test_uptodate_check_clears_applied(self):
        self._pending()
        updater.mark_started()
        updater.check_and_update(base=self.base)      # version.json 없음 → error
        self.version_json(updater.current_version())
        out = updater.check_and_update(base=self.base)
        self.assertEqual(out["status"], "uptodate")
        st = updater.status(enabled=True)
        self.assertEqual(st["applied"], "", "최신임을 확인했으면 '방금 업데이트됨'은 내린다")
        self.assertTrue(st["upToDate"])

    def test_newer_remote_means_not_uptodate(self):
        updater.write_state(lastResult="uptodate", latest="99.0.0", lastCheck="2026-12-17 09:00:00")
        self.assertFalse(updater.status()["upToDate"])

    def test_heartbeat_reads_updater_version_and_applied(self):
        self._pending()
        updater.mark_started()
        up = hb._updater_state({"autoUpdate": True})
        self.assertEqual(up["applied"], updater.current_version())
        self.assertEqual(up["version"], updater.current_version())
        self.assertTrue(up["upToDate"])
        note = hb.status_note("idle", None, up)
        self.assertIn("업데이트됨", note)

    def test_history_state_updater_block_has_applied(self):
        self._pending()
        updater.mark_started()
        st = hb.build_state(snapshot={}, settings={"stateReport": True, "autoUpdate": True})
        self.assertEqual(st["updater"]["applied"], updater.current_version())
        self.assertEqual(st["updater"]["version"], updater.current_version())
        self.assertIn("업데이트됨", st["statusNote"])


# ---------------------------------------------------------------- ④ 화면
class FrontendReloadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            cls.html = f.read()

    def test_tab_remembers_version_it_opened_with(self):
        self.assertIn("S.pageVersion = s.version", self.html)
        self.assertIn("function pageVersion()", self.html)

    def test_reloads_when_server_version_changes(self):
        i = self.html.index("async function heartbeat()")
        body = self.html[i:i + 2600]
        self.assertIn("cur !== s.version", body)
        self.assertIn("doReload(", body)
        self.assertIn("/api/state", body)
        fn = self.html[self.html.index("function doReload("):]
        self.assertIn("location.reload()", fn[:400])

    def test_does_not_interrupt_running_job_or_typing(self):
        self.assertIn("function isBusyState(s)", self.html)
        self.assertIn("function userTyping()", self.html)
        i = self.html.index("async function heartbeat()")
        body = self.html[i:i + 2600]
        self.assertIn("isBusyState(s) || userTyping()", body)
        self.assertLess(body.index("isBusyState(s) || userTyping()"), body.index("doReload('version')"),
                        "작업 중이면 새로 고치지 않고 기다린다")

    def test_shows_a_note_instead_of_silence(self):
        self.assertIn('id="reloadNote"', self.html)
        self.assertIn("작업이 끝나면 화면을 새로 고칩니다", self.html)
        self.assertIn("서버 다시 켜는 중", self.html)

    def test_heartbeat_runs_from_boot(self):
        self.assertIn("setTimeout(heartbeat, 5000)", self.html)


# ---------------------------------------------------------------- ⑤ 서버
class ServerRestartTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_v2316", os.path.join(ROOT, "서버.py"))
        cls.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.srv)
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            cls.src = f.read()

    def test_is_idle_ignores_finished_batch_states(self):
        class B:
            def __init__(self, status):
                self.status = status
                self.current = None

        self.srv.RUNNING["id"] = None
        self.srv.BATCHES.clear()
        self.srv.JOBS.clear()
        for st in ("done", "error", "cancelled", "partial"):
            self.srv.BATCHES["b-" + st] = B(st)
            self.assertTrue(self.srv._is_idle(), "%s 는 끝난 작업 — 업데이트를 막지 않는다" % st)
        self.srv.BATCHES["b-run"] = B("running")
        self.assertFalse(self.srv._is_idle(), "도는 중이면 기다린다")
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = "x"
        self.assertFalse(self.srv._is_idle())
        self.srv.RUNNING["id"] = None

    def test_restart_keeps_same_port(self):
        self.assertIn("def _open_server(", self.src)
        self.assertIn('os.environ.get("HM_RESTARTED")', self.src)
        port = free_port()
        got, httpd = self.srv._open_server(port)
        try:
            self.assertIsNotNone(httpd, "빈 포트는 그 자리에서 열린다")
            self.assertEqual(got, port)
        finally:
            if httpd is not None:
                httpd.server_close()

    def test_restart_sets_env_marker(self):
        old = os.environ.pop("HM_RESTARTED", None)
        real = os.execv
        try:
            os.execv = lambda *a, **k: (_ for _ in ()).throw(OSError("test"))
            self.assertFalse(updater.restart())
            self.assertEqual(os.environ.get("HM_RESTARTED"), "1",
                             "다시 켜진 프로세스가 같은 포트를 기다렸다 잡을 수 있게 표시")
        finally:
            os.execv = real
            os.environ.pop("HM_RESTARTED", None)
            if old is not None:
                os.environ["HM_RESTARTED"] = old

    def test_second_browser_tab_is_not_opened_on_restart(self):
        self.assertIn("def _maybe_open()", self.src)
        i = self.src.index("def _maybe_open()")
        block = self.src[i:i + 700]
        self.assertIn("STATE_HITS[\"at\"] >= boot_at", block,
                      "살아 있는 화면이 있으면 새 창을 띄우지 않는다")
        self.assertIn("webbrowser.open(url)", block)


class BrowserOpenTest(unittest.TestCase):
    """재기동 뒤 살아 있는 화면이 없으면 새로 열어 주고, 있으면 새 창을 띄우지 않는다."""

    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_v2316_open", os.path.join(ROOT, "서버.py"))
        cls.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.srv)

    def test_state_request_marks_live_page(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        i = src.index('if p == "/api/state":')
        self.assertIn('STATE_HITS["at"] = time.time()', src[i:i + 300])


# ---------------------------------------------------------------- ⑥ 카드형 역사 쇼츠
class CardFrameTest(Base):
    """흰 카드 + 굵은 제목 + 가운데 16:9 영상 자리 + 아래 핵심 대사."""

    def setUp(self):
        super().setUp()
        from engine import shorts as shorts_mod
        self.shorts = shorts_mod

    def _frame(self, title="421년 만에 밝혀진 조선시대 부부의 비밀",
               caption="다른 부부도 우리와 같을까요?"):
        path = os.path.join(self.td, "쇼츠_카드.png")
        return self.shorts.make_card_frame(path, title=title, caption=caption), path

    def test_media_box_is_16_by_9_inside_white_card(self):
        box = self.shorts.card_media_box()
        x, y, w, h = box
        self.assertAlmostEqual(w / float(h), 16 / 9.0, places=1)
        self.assertGreater(x, self.shorts.CARD_X)
        self.assertLess(x + w, self.shorts.CARD_W - self.shorts.CARD_X)
        self.assertGreater(y, self.shorts.CARD_Y)

    def test_frame_is_white_card_with_transparent_video_hole(self):
        from PIL import Image
        info, path = self._frame()
        self.assertTrue(os.path.isfile(path))
        im = Image.open(path).convert("RGBA")
        self.assertEqual(im.size, (1080, 1920))
        mx, my, mw, mh = info["media"]
        self.assertEqual(im.getpixel((mx + mw // 2, my + mh // 2))[3], 0, "가운데는 투명(영상 자리)")
        self.assertGreater(im.getpixel((540, 200))[3], 250, "위쪽은 흰 카드")
        r, g, b, a = im.getpixel((540, 200))
        self.assertTrue(r > 245 and g > 245 and b > 245, "카드는 순백색")
        # 제목이 실제로 검게 그려졌는지 (카드 안 위쪽에 어두운 픽셀이 있어야)
        box = im.crop((0, self.shorts.CARD_Y, 1080, my))
        dark = sum(1 for px in box.getdata() if px[3] > 200 and sum(px[:3]) < 240)
        self.assertGreater(dark, 800, "굵은 검정 제목이 그려져야 한다")

    def test_caption_comes_from_the_hookiest_sentence(self):
        plan = [{"text": "그때 조선의 백성들은 몰랐다. 421년 뒤 이 편지가 세상을 뒤집을 줄은.",
                 "duration": 6.0},
                {"text": "비가 내렸다.", "duration": 6.0}]
        cap = self.shorts.pick_caption(plan, start=0.0, dur=12.0)
        self.assertTrue(cap)
        self.assertTrue(cap in plan[0]["text"] or cap in plan[1]["text"], cap)
        self.assertLessEqual(len(cap), 60)
        # 다른 문장보다 훅이 센 문장을 고른다 (그때·몰랐 같은 후킹어)
        self.assertIn("몰랐", cap)

    def test_end_card_is_white(self):
        from PIL import Image
        p = os.path.join(self.td, "끝카드.png")
        self.shorts.make_card(p, "바둑 한 판에 국경이 뒤흔들린 날")
        im = Image.open(p).convert("RGB")
        self.assertEqual(im.size, (1080, 1920))
        self.assertTrue(min(im.getpixel((10, 10))) > 245, "끝 카드도 흰 바탕")


class CardShortsRenderTest(Base):
    """카드형 쇼츠가 실제로 9:16 영상으로 나오는가 (ffmpeg 스모크)."""

    def setUp(self):
        super().setUp()
        from engine import video as video_mod, shorts as shorts_mod, util
        self.video, self.shorts, self.util = video_mod, shorts_mod, util
        self.ffmpeg, _ = util.find_ffmpeg()
        self.src = os.path.join(self.td, "main.mp4")

    def _need_tools(self):
        if not self.ffmpeg:
            self.skipTest("ffmpeg 없음")
        import subprocess
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc2=size=1280x720:rate=25:duration=8",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=8",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", self.src], check=True)

    def test_card_short_renders_1080x1920_with_white_card(self):
        self._need_tools()
        import subprocess
        frame = self.shorts.make_card_frame(os.path.join(self.td, "c.png"),
                                            title="421년 만에 밝혀진 조선시대 부부의 비밀",
                                            caption="다른 부부도 우리와 같을까요?")
        card = self.shorts.make_card(os.path.join(self.td, "e.png"), "바둑 한 판")
        out = os.path.join(self.td, "short.mp4")
        self.video.make_card_shorts(self.src, out, self.ffmpeg, 1.0, 5.0,
                                    frame=frame, end_card=card, end_sec=2.0)
        self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 10000)
        probe = subprocess.run([self.ffmpeg, "-i", out], capture_output=True, text=True).stderr
        self.assertIn("1080x1920", probe)
        dur = [ln for ln in probe.splitlines() if "Duration:" in ln]
        self.assertTrue(dur)
        sec = dur[0].split("Duration:")[1].split(",")[0].strip()
        h, m, s2 = sec.split(":")
        total = int(h) * 3600 + int(m) * 60 + float(s2)
        self.assertGreaterEqual(total, 5.0, "본편 대목 + 끝 카드가 붙어야 한다")
        # 가운데는 영상, 카드 바깥은 흐린 배경(순백이 아니다)
        shot = os.path.join(self.td, "f.png")
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-ss", "1.5", "-i", out,
                        "-frames:v", "1", shot], check=True)
        from PIL import Image
        im = Image.open(shot).convert("RGB")
        mx, my, mw, mh = frame["media"]
        card_px = im.getpixel((540, 240))
        self.assertTrue(min(card_px) > 240, "카드 위쪽은 흰색: %s" % (card_px,))
        edge = im.getpixel((8, 900))
        self.assertFalse(min(edge) > 240, "카드 밖은 흐린 배경: %s" % (edge,))

    def test_falls_back_when_frame_missing(self):
        self._need_tools()
        out = os.path.join(self.td, "plain.mp4")
        self.video.make_card_shorts(self.src, out, self.ffmpeg, 0.5, 3.0, frame=None)
        self.assertTrue(os.path.isfile(out))


class CinematicLookTest(Base):
    """v2.3.16 — 카드 쇼츠 가운데 그림은 '선명한 영화 스틸·실사' 화풍 (기본)."""

    def setUp(self):
        super().setUp()
        from engine import images as img_mod, remote_cmd as remote_mod, util
        self.img, self.remote, self.util = img_mod, remote_mod, util
        img_mod.set_look("cinematic")

    def tearDown(self):
        self.img.set_look("cinematic")
        super().tearDown()

    def test_default_is_cinematic_real_look(self):
        self.assertEqual(self.img.look_mode(), "cinematic")
        self.assertIn("photorealistic", self.img.CINEMATIC)
        self.assertIn("35mm", self.img.CINEMATIC)
        self.assertIn("sharp focus", self.img.CINEMATIC)

    def test_history_prompt_asks_for_real_film_still(self):
        p = self.img.free_ai_prompt({"heading": "백제", "keyword_ko": "백제",
                                     "imagePromptEn": "Baekje palace hall"}, 0, "korea_history")
        self.assertIn("cinematic", p)
        self.assertIn("photorealistic", p)
        self.assertNotIn("not photorealistic", p)
        paid = self.img.scene_prompt({"imagePromptEn": "a lone scholar in a hanok courtyard"},
                                     0, engine="nano3")
        self.assertIn("cinematic high-definition historical documentary still", paid)
        self.assertNotIn("illustration", paid.split("no lettering")[0])

    def test_editorial_look_can_be_restored(self):
        self.img.set_look("editorial")
        p = self.img.free_ai_prompt({"heading": "백제", "keyword_ko": "백제",
                                     "imagePromptEn": "Baekje palace hall"}, 0, "korea_history")
        self.assertIn("not photorealistic", p)
        self.img.set_look("cinematic")

    def test_settings_normalize_image_look(self):
        self.assertEqual(self.util.DEFAULT_SETTINGS["imageLook"], "cinematic")
        old = self.util.SETTINGS_PATH
        self.util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        try:
            self.util.write_json(self.util.SETTINGS_PATH, {"imageLook": "editorial"})
            self.assertEqual(self.util.load_settings()["imageLook"], "editorial")
            self.util.write_json(self.util.SETTINGS_PATH, {"imageLook": "???"})
            self.assertEqual(self.util.load_settings()["imageLook"], "cinematic")
        finally:
            self.util.SETTINGS_PATH = old

    def test_remote_command_can_pick_look(self):
        self.assertEqual(self.remote.clamp_image_look("editorial"), "editorial")
        self.assertEqual(self.remote.clamp_image_look(""), "cinematic")
        req = self.remote.build_request({"imageLook": "editorial", "topic": "백제"})
        self.assertEqual(req["imageLook"], "editorial")

    def test_short_quality_is_sharpened(self):
        with open(os.path.join(ROOT, "engine", "video.py"), encoding="utf-8") as f:
            src = f.read()
        i = src.index("def make_card_shorts(")
        self.assertIn("unsharp=", src[i:i + 2500])
        with open(os.path.join(ROOT, "engine", "images.py"), encoding="utf-8") as f:
            img_src = f.read()
        self.assertIn("CINEMATIC", img_src)


if __name__ == "__main__":
    unittest.main()
