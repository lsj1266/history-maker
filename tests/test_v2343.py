# -*- coding: utf-8 -*-
"""v2.3.43 — 📺 설정 ④ 유튜브 자동 업로드: channelId 기반 채널 프로필(알고보면 TV · 머니체크 TV)로
유튜브 계정 연결 버튼 추가 + 백엔드 channelId/토큰 파일명 해석 확인.

    python -m unittest tests.test_v2343 -v

검증
  · index.html ④ 영역: 채널 프로필 버튼(알고보면 TV → youtube_token_health.json ·
    머니체크 TV → youtube_token_moneycheck.json) + 기존 history/story/stickman 버튼 유지
  · JS: pickYtChannel · renderYtChannelPick · pollYt/completeYoutubeManual 의 channelId 전달 · node --check
  · channels.resolve: 토큰/클라이언트 파일명으로도 채널을 찾는다 (youtube_token_moneycheck.json → moneycheck)
  · channels.summary: mode 포함 (토큰 슬롯을 고르기 위해)
  · youtube_upload: 채널별 client/token 경로 (moneycheck → *_moneycheck.json, algobomyeon → 기본 health 토큰)
  · 서버 /api/youtube/connect·status·client·code 가 channelId 를 채널 인자로 넘긴다
"""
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
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import channels as ch_mod        # noqa: E402
from engine import util as util_mod          # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import youtube_upload as yt_mod  # noqa: E402

CLIENT_JSON = {"installed": {"client_id": "1234567890-abcdef.apps.googleusercontent.com",
                             "client_secret": "GOCSPX-fake-secret",
                             "project_id": "hm-test", "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                             "token_uri": "https://oauth2.googleapis.com/token"}}


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class HtmlUiTest(unittest.TestCase):
    def setUp(self):
        self.html = _read("index.html")
        a = self.html.find('id="ytSection"')
        b = self.html.find("</section>", a)
        self.sec = self.html[a:b]

    def test_channel_pick_buttons_in_yt_section(self):
        s = self.sec
        self.assertIn("ytChannelPickRow", s)
        self.assertIn("알고보면 TV", s)
        self.assertIn("머니체크 TV", s)
        self.assertIn("onclick=\"pickYtChannel('algobomyeon')\"", s)
        self.assertIn("onclick=\"pickYtChannel('moneycheck')\"", s)
        self.assertIn("data-ch=\"algobomyeon\"", s)
        self.assertIn("data-ch=\"moneycheck\"", s)
        self.assertIn("youtube_token_health.json", s)
        self.assertIn("youtube_token_moneycheck.json", s)
        self.assertIn("ytChannelPickNote", s)
        # 기존 모드별 버튼은 그대로 유지된다
        for m in ("history", "story", "stickman"):
            self.assertIn("onclick=\"setMode('%s')\"" % m, s, m)

    def test_connect_and_poll_pass_channel_id(self):
        h = self.html
        self.assertIn("onclick=\"connectYoutube()\"", self.sec)
        self.assertIn("channelId:activeChannelId()", h)
        # 연결 상태 확인·수동 코드 완료도 channelId 를 함께 보낸다
        self.assertIn("/api/youtube/status?mode=' + encodeURIComponent(currentMode()) + '&channelId=' + encodeURIComponent(activeChannelId())", h)
        self.assertIn("/api/youtube/code', {code:v, mode:currentMode(), channelId:activeChannelId()}", h)

    def test_js_functions_and_highlight(self):
        h = self.html
        for w in ("function pickYtChannel(chId)", "function renderYtChannelPick()",
                  "function channelProfileList()", "function ytPickTokenFile(id, prof)",
                  "function ytPickClientFile(id, prof)", "classList.toggle('on', id === cur)",
                  "ytPick-moneycheck", "ytPick-algobomyeon", ".btn.ytChPick.on",
                  "renderYtChannelPick();"):
            self.assertIn(w, h, w)
        # pickYtChannel 은 채널 프로필의 mode 로 맞춰 토큰 슬롯(youtube_token_health.json)을 고정한다
        self.assertIn("if(prof.mode && currentMode() !== prof.mode)", h)
        self.assertIn("await setMode(prof.mode)", h)
        self.assertIn("await switchChannel(chId)", h)
        # renderYt · renderChannels 에서 강조/안내를 다시 그린다
        self.assertGreaterEqual(h.count("renderYtChannelPick()"), 4)

    def test_inline_js_syntax_node_check(self):
        node = shutil.which("node")
        for cand in ("/workspace/tools/node-v22.14.0-linux-x64/bin/node",):
            if not node and os.path.exists(cand):
                node = cand
        if not node:
            self.skipTest("node 없음 — JS 문법 검사 건너뜀")
        blocks = re.findall(r"<script[^>]*>(.*?)</script>", self.html, re.S)
        self.assertTrue(blocks)
        td = tempfile.mkdtemp(prefix="hm2343_js_")
        self.addCleanup(shutil.rmtree, td, True)
        for i, b in enumerate(blocks):
            if not b.strip():
                continue
            fp = os.path.join(td, "b%d.js" % i)
            with open(fp, "w", encoding="utf-8") as f:
                f.write(b)
            r = subprocess.run([node, "--check", fp], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, (i, r.stderr[:500]))


class ChannelsResolveTest(unittest.TestCase):
    def test_resolve_by_token_and_client_filename(self):
        s = {"mode": "health"}
        for ref in ("moneycheck", "머니체크 TV", "@moneycheck_tv",
                    "youtube_token_moneycheck.json", "YOUTUBE_TOKEN_MONEYCHECK.JSON",
                    "client_secrets_moneycheck.json", "youtube_token_moneycheck"):
            p = ch_mod.resolve(s, ref)
            self.assertTrue(p, ref)
            self.assertEqual(p["id"], "moneycheck", ref)
        for ref in ("algobomyeon", "알고보면 TV", "UCDzu0AlMNMF4VlOR70bCafA"):
            p = ch_mod.resolve(s, ref)
            self.assertTrue(p, ref)
            self.assertEqual(p["id"], "algobomyeon", ref)
        self.assertIsNone(ch_mod.resolve(s, "youtube_token_history.json"))
        self.assertIsNone(ch_mod.resolve(s, "nope"))

    def test_summary_has_mode(self):
        sm = ch_mod.summary({"mode": "health"})
        by = {c["id"]: c for c in sm["channels"]}
        self.assertEqual(by["algobomyeon"].get("mode"), "health")
        self.assertEqual(by["moneycheck"].get("mode"), "health")
        self.assertEqual(by["algobomyeon"].get("inheritModeTokens"), True)
        self.assertEqual(by["moneycheck"].get("tokenPath"), "youtube_token_moneycheck.json")
        self.assertEqual(by["moneycheck"].get("clientSecrets"), "client_secrets_moneycheck.json")


class TokenPathsTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2343_tok_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.old = (util_mod.BASE, util_mod.SETTINGS_PATH, util_mod.OUTPUT_ROOT)
        util_mod.BASE = self.td
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        util_mod.write_json(util_mod.SETTINGS_PATH, {"mode": "health"})
        self.addCleanup(self._restore)

    def _restore(self):
        util_mod.BASE, util_mod.SETTINGS_PATH, util_mod.OUTPUT_ROOT = self.old

    def test_token_paths_per_channel(self):
        self.assertEqual(os.path.basename(yt_mod.token_path("health", channel="moneycheck")),
                         "youtube_token_moneycheck.json")
        self.assertEqual(os.path.basename(yt_mod.token_path("health", channel="algobomyeon")),
                         "youtube_token_health.json")
        self.assertEqual(os.path.basename(yt_mod.token_path("health")), "youtube_token_health.json")
        # 토큰 파일명으로 불러도 같은 채널이다
        self.assertEqual(os.path.basename(yt_mod.token_path("health", channel="youtube_token_moneycheck.json")),
                         "youtube_token_moneycheck.json")

    def test_client_paths_per_channel(self):
        self.assertEqual(os.path.basename(yt_mod.client_path("moneycheck")),
                         "client_secrets_moneycheck.json")
        self.assertEqual(os.path.basename(yt_mod.client_path("algobomyeon")), "client_secrets.json")
        self.assertEqual(os.path.basename(yt_mod.client_path(None)), "client_secrets.json")

    def test_save_client_saves_to_channel_file(self):
        yt_mod.save_client(CLIENT_JSON, channel="moneycheck")
        self.assertTrue(os.path.isfile(os.path.join(self.td, "client_secrets_moneycheck.json")))
        self.assertFalse(os.path.isfile(os.path.join(self.td, "client_secrets.json")))
        yt_mod.save_client(CLIENT_JSON, channel="algobomyeon")
        self.assertTrue(os.path.isfile(os.path.join(self.td, "client_secrets.json")))
        self.assertIsNotNone(yt_mod.load_client("moneycheck"))
        self.assertIsNotNone(yt_mod.load_client("algobomyeon"))

    def test_status_reports_channel_token_file(self):
        yt_mod.save_client(CLIENT_JSON, channel="moneycheck")
        st = yt_mod.status("health", verify_net=False, channel="moneycheck")
        self.assertEqual(st.get("tokenFile"), "youtube_token_moneycheck.json")
        self.assertFalse(st.get("tokenPresent"))
        self.assertFalse(st.get("connected"))
        st2 = yt_mod.status("health", verify_net=False, channel=None)
        self.assertEqual(st2.get("tokenFile"), "youtube_token_health.json")


class ServerYoutubeChannelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2343_srv_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        spec = importlib.util.spec_from_file_location("srv_2343", os.path.join(ROOT, "서버.py"))
        self.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.srv)
        self.old = (util_mod.BASE, util_mod.SETTINGS_PATH, util_mod.OUTPUT_ROOT)
        util_mod.BASE = self.tmp
        util_mod.SETTINGS_PATH = os.path.join(self.tmp, "설정.json")
        util_mod.OUTPUT_ROOT = os.path.join(self.tmp, "영상")
        util_mod.write_json(util_mod.SETTINGS_PATH, {"mode": "health"})
        self.addCleanup(self._restore)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), self.srv.Handler)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.addCleanup(self.httpd.shutdown)

    def _restore(self):
        util_mod.BASE, util_mod.SETTINGS_PATH, util_mod.OUTPUT_ROOT = self.old

    def post(self, path, body):
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path),
                                     data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    def get(self, path):
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path), timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_client_endpoint_saves_by_channel_id(self):
        r = self.post("/api/youtube/client", {"json": json.dumps(CLIENT_JSON), "channelId": "moneycheck"})
        self.assertTrue(r.get("ok"), r)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "client_secrets_moneycheck.json")))
        # 토큰 파일명으로 보내도 moneycheck 클라이언트로 저장된다
        r2 = self.post("/api/youtube/client", {"json": json.dumps(CLIENT_JSON),
                                               "channelId": "youtube_token_moneycheck.json"})
        self.assertTrue(r2.get("ok"), r2)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "client_secrets_moneycheck.json")))
        # 알고보면 TV(1호 승계)는 기존 client_secrets.json
        r3 = self.post("/api/youtube/client", {"json": json.dumps(CLIENT_JSON), "channelId": "algobomyeon"})
        self.assertTrue(r3.get("ok"), r3)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "client_secrets.json")))

    def test_connect_endpoint_passes_channel_id(self):
        calls = []

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                self.target, self.args = target, args

            def start(self):
                return None

        def fake_connect(log=None, open_browser=True, mode=None, channel=None):
            calls.append({"mode": mode, "channel": channel, "open": open_browser})
            return {"state": "st-%d" % len(calls), "authUrl": "https://accounts.google.com/o/oauth2/v2/auth?x=1",
                    "redirectUri": "http://127.0.0.1:9/oauth2callback", "port": 9}

        with mock.patch.object(self.srv.yt_mod, "connect", side_effect=fake_connect), \
                mock.patch.object(self.srv, "_yt_wait", lambda state: None):
            r = self.post("/api/youtube/connect", {"open": False, "mode": "health",
                                                   "channelId": "moneycheck"})
            self.assertTrue(r.get("ok"), r)
            self.assertIn("authUrl", r)
            r2 = self.post("/api/youtube/connect", {"open": False, "mode": "health",
                                                    "channelId": "algobomyeon"})
            self.assertTrue(r2.get("ok"), r2)
            # 토큰 파일명으로 보내도 moneycheck 로 해석된다
            r3 = self.post("/api/youtube/connect", {"open": False, "mode": "health",
                                                    "channelId": "youtube_token_moneycheck.json"})
            self.assertTrue(r3.get("ok"), r3)
        self.assertEqual(calls[0]["channel"], "moneycheck")
        self.assertEqual(calls[0]["mode"], "health")
        self.assertIsNone(calls[1]["channel"])          # 1호 알고보면 TV = 기존 승계 토큰 슬롯
        self.assertEqual(calls[2]["channel"], "moneycheck")

    def test_status_endpoint_uses_channel_token_file(self):
        self.post("/api/youtube/client", {"json": json.dumps(CLIENT_JSON), "channelId": "moneycheck"})
        r = self.get("/api/youtube/status?mode=health&verify=0&channelId=moneycheck")
        yt = r.get("youtube") or {}
        self.assertEqual(yt.get("channelId"), "moneycheck")
        self.assertEqual(yt.get("tokenFile"), "youtube_token_moneycheck.json")
        self.assertTrue(yt.get("clientReady"))
        r2 = self.get("/api/youtube/status?mode=health&verify=0&channelId=algobomyeon")
        yt2 = r2.get("youtube") or {}
        self.assertEqual(yt2.get("tokenFile"), "youtube_token_health.json")

    def test_manual_code_endpoint_reports_channel(self):
        with mock.patch.object(self.srv.yt_mod, "complete_manual", return_value={}), \
                mock.patch.object(self.srv.yt_mod, "status",
                                  return_value={"connected": True, "mode": "health"}) as st:
            r = self.post("/api/youtube/code", {"code": "abc", "mode": "health",
                                                "channelId": "moneycheck"})
        self.assertTrue(r.get("ok"), r)
        self.assertTrue(st.called)
        args, kwargs = st.call_args
        self.assertEqual(kwargs.get("channel"), "moneycheck")

    def test_server_source_wiring(self):
        src = _read("서버.py")
        self.assertIn("yt_mod.connect(", src)
        self.assertIn("channel=_yc_arg", src)
        self.assertIn("/api/youtube/code", src)
        self.assertIn("channel=_yc_arg)", src)


class VersionReadmeTest(unittest.TestCase):
    def test_version_and_readme(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 43))
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.43 자세히", readme)
        self.assertIn("pickYtChannel", readme)
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v["sha256"]), 64)
        self.assertIn("v" + version_mod.VERSION, v["notes"])


if __name__ == "__main__":
    unittest.main()
