# -*- coding: utf-8 -*-
"""v2.3.87 — 🔒 원격 공개상태(video_privacy): 이미 올린 영상만 비공개·일부공개로 내리기 (0원).

    python -m unittest tests.test_v2387 -v

  · remote_cmd: kind "video_privacy" (approved · videoId · privacy) 를 normalize/build 가 그대로 받는다
  · youtube_upload.set_video_privacy: videos.list(part=status) 로 현재 상태를 읽어 privacyStatus 만 바꿔 videos.update
  · 서버 _remote_execute 가 _remote_video_privacy_task 로 연결 · 작업 중이면 retry
"""
import io
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import remote_cmd as rc                      # noqa: E402
from engine import version as version_mod                # noqa: E402
from engine import youtube_upload as yt                  # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2387_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 87))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])
        self.assertIn("## v2.3.87 자세히", _read("README_사용법.md"))


class VideoPrivacyCommandTest(unittest.TestCase):
    def test_normalize_keeps_kind_and_privacy(self):
        raw = {"id": "2026-12-31-hide-old-episode", "kind": "video_privacy", "approved": True,
               "videoId": "zj9verrQsLE", "privacy": "unlisted", "channelId": "algobomyeon"}
        cmd = rc.normalize(raw)
        self.assertEqual(cmd["kind"], "video_privacy")
        self.assertTrue(cmd["supported"])
        self.assertTrue(cmd["approved"])
        self.assertEqual(cmd["videoId"], "zj9verrQsLE")
        self.assertEqual(cmd["privacy"], "unlisted")
        self.assertIn("zj9verrQsLE", rc.command_label(cmd))
        self.assertIn("unlisted", rc.command_label(cmd))

    def test_server_wired(self):
        srv = _read("서버.py")
        self.assertIn('kind == "video_privacy"', srv)
        self.assertIn("def _remote_video_privacy_task(cmd):", srv)
        self.assertIn("set_video_privacy", srv)


class SetVideoPrivacyTest(unittest.TestCase):
    def setUp(self):
        self._http, self._api = yt._http, yt._yt_api
        self.calls = []

    def tearDown(self):
        yt._http, yt._yt_api = self._http, self._api

    def _patch(self, items):
        def fake_http(method, url, data=None, headers=None, timeout=120):
            self.calls.append((method, url, headers))
            body = json.dumps({"items": items}).encode()
            return 200, {}, body

        def fake_api(method, url, tok, body=None, timeout=60):
            self.calls.append((method, url, body))
            st = dict((body or {}).get("status") or {})
            return {"id": (body or {}).get("id"), "status": st}

        yt._http, yt._yt_api = fake_http, fake_api

    def test_sets_only_privacy_status(self):
        self._patch([{"id": "zj9verrQsLE", "status": {"privacyStatus": "public", "embeddable": True,
                                                       "license": "youtube", "publicStatsViewable": True}}])
        res = yt.set_video_privacy("zj9verrQsLE", "unlisted", token="tok123", mode="story")
        self.assertTrue(res["ok"])
        self.assertEqual(res["privacy"], "unlisted")
        self.assertEqual(res["previous"], "public")
        self.assertEqual(self.calls[0][0], "GET")
        self.assertIn("/videos?part=status&id=zj9verrQsLE", self.calls[0][1])
        self.assertEqual(self.calls[1][0], "PUT")
        sent = self.calls[1][2]
        self.assertEqual(sent["id"], "zj9verrQsLE")
        self.assertEqual(sent["status"]["privacyStatus"], "unlisted")
        self.assertTrue(sent["status"]["embeddable"])          # 다른 status 값은 그대로 합쳐 보낸다

    def test_unknown_video_and_bad_privacy_raise(self):
        self._patch([])
        with self.assertRaises(yt.YouTubeError):
            yt.set_video_privacy("nope1234567", "unlisted", token="t", mode="story")
        with self.assertRaises(yt.YouTubeError):
            yt.set_video_privacy("zj9verrQsLE", "secret", token="t", mode="story")
        with self.assertRaises(yt.YouTubeError):
            yt.set_video_privacy("", "unlisted", token="t", mode="story")


if __name__ == "__main__":
    unittest.main()
