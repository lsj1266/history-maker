# -*- coding: utf-8 -*-
"""v2.3.25 — 🌙 수면 낭독은 역사창고(역사 다큐 채널)로 올라간다 · 원격 명령 연결 확인은 명령의 mode 로.

2026-12-18 16:56 v2.3.24 로 업데이트된 PC 가 `2026-12-18-hm-07`(sleep · 60분 · youtube_unlisted)을 받자마자
실패했다 — "유튜브가 연결되어 있지 않습니다. 설정 ④에서 연결한 뒤 로이에게 다시 명령해 주세요."
  · `_remote_execute` 가 명령의 mode(sleep)가 아니라 `is_connected()` (현재 설정 mode = sleep) 를 봤고
  · v2.3.23 에서 수면 낭독에 따로 준 토큰 슬롯 `youtube_token_sleep.json` 이 비어 있었다(연결된 채널은
    역사 다큐 슬롯 = 역사창고 `youtube_token_history.json` 뿐).
성재님 의도 — "역사창고 채널에는 역사 이야기(0원 수면용 역사 낭독이나 역사 다큐)만 쭉 올리도록".
  → 수면 낭독 전용 토큰이 없으면 역사 다큐(역사창고) 토큰을 그대로 쓰는 폴백을 둔다.
  → 원격 명령의 유튜브 연결 확인은 그 명령의 mode 로 한다.

    python -m unittest tests.test_v2325 -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import story as story_mod              # noqa: E402
from engine import util                            # noqa: E402
from engine import version as version_mod          # noqa: E402
from engine import youtube_upload as yt_mod        # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2325(self):
        # v2.3.26 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.25 기능이 남아 있는지 본다)
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 25))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_version(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])


class SleepChannelFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2325_")
        self.old_base = util.BASE
        util.BASE = self.tmp
        yt_mod._VERIFY.clear()
        self.hist_tok = {
            "access_token": "A_H", "refresh_token": "R_H", "expires_at": 9999999999,
            "scope": "https://www.googleapis.com/auth/youtube " + yt_mod.COMMENT_SCOPE,
            "mode": "history",
            "channel": {"title": "역사창고", "id": "UC_HIST"},
        }
        self.sleep_tok = {
            "access_token": "A_S", "refresh_token": "R_S", "expires_at": 9999999999,
            "scope": yt_mod.COMMENT_SCOPE, "mode": "sleep",
            "channel": {"title": "수면 전용", "id": "UC_SLEEP"},
        }
        self._write(story_mod.MODE_TOKEN["history"], self.hist_tok)

    def tearDown(self):
        util.BASE = self.old_base
        yt_mod._VERIFY.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _write(self, name, d):
        with open(os.path.join(self.tmp, name), "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)

    def test_fallback_map_only_sleep_to_history(self):
        # v2.3.28 — 인포그래픽 다큐도 같은 역사창고 채널을 기본으로 쓴다
        # v2.3.80 — story(현대 인생사연)는 1호 알고보면 TV 슬롯(health)으로 폴백한다
        self.assertEqual(story_mod.MODE_TOKEN_FALLBACK,
                         {"sleep": "history", "infographic": "history", "story": "health"})

    def test_sleep_uses_history_token_when_no_sleep_token(self):
        tok = yt_mod.load_token("sleep")
        self.assertEqual(tok.get("refresh_token"), "R_H")
        self.assertEqual((tok.get("channel") or {}).get("title"), "역사창고")
        self.assertTrue(yt_mod.is_connected("sleep"))
        st = yt_mod.status("sleep")
        self.assertTrue(st["connected"])
        self.assertTrue(st["canComment"])
        self.assertEqual(st["state"], "ok")

    def test_chart_is_not_given_history_token(self):
        self.assertEqual(yt_mod.load_token("chart"), {})
        self.assertFalse(yt_mod.is_connected("chart"))

    def test_sleep_own_token_wins_when_present(self):
        self._write(story_mod.MODE_TOKEN["sleep"], self.sleep_tok)
        tok = yt_mod.load_token("sleep")
        self.assertEqual(tok.get("refresh_token"), "R_S")
        self.assertEqual((tok.get("channel") or {}).get("title"), "수면 전용")

    def test_refresh_keeps_shared_token_file(self):
        tok = yt_mod.load_token("sleep")
        tok["access_token"] = "A_NEW"
        yt_mod.save_token(tok, "sleep", keep_path=True)
        # 역사 다듀(역사창고) 토큰 파일이 갱신되고, 수면 전용 파일은 새로 만들지 않는다
        hist = util.read_json(os.path.join(self.tmp, story_mod.MODE_TOKEN["history"]), {})
        self.assertEqual(hist.get("access_token"), "A_NEW")
        self.assertFalse(os.path.isfile(os.path.join(self.tmp, story_mod.MODE_TOKEN["sleep"])))

    def test_new_sleep_connection_goes_to_own_slot(self):
        yt_mod.save_token(dict(self.sleep_tok, access_token="A_S2"), "sleep")
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, story_mod.MODE_TOKEN["sleep"])))
        hist = util.read_json(os.path.join(self.tmp, story_mod.MODE_TOKEN["history"]), {})
        self.assertEqual(hist.get("access_token"), "A_H")      # 역사창고 토큰은 그대로

    def test_bearer_uses_fallback_token(self):
        self.assertEqual(yt_mod._bearer("sleep"), "A_H")


class RemoteModeCheckTest(unittest.TestCase):
    """_remote_execute 가 명령의 mode 로 유튜브 연결을 확인하는가."""

    def setUp(self):
        self.srv = _server()
        self.old_build = self.srv.remote_mod.build_request
        self.old_conn = self.srv.yt_mod.is_connected
        self.old_status = self.srv.yt_mod.status
        self.old_start = self.srv.start_auto_batch
        self.seen = []

    def tearDown(self):
        self.srv.remote_mod.build_request = self.old_build
        self.srv.yt_mod.is_connected = self.old_conn
        self.srv.yt_mod.status = self.old_status
        self.srv.start_auto_batch = self.old_start

    def test_checks_connection_with_command_mode(self):
        self.srv.remote_mod.build_request = lambda cmd: {
            "action": "youtube_unlisted", "mode": "sleep", "minutes": 60, "count": 1,
            "input": "경복궁의 밤"}
        self.srv.yt_mod.is_connected = lambda mode=None: self.seen.append(mode) or False
        self.srv.yt_mod.status = lambda mode=None: {"needsReconnect": False}
        res = self.srv._remote_execute({"kind": "auto_batch", "mode": "sleep"})
        self.assertFalse(res.get("ok"))
        self.assertIn("유튜브가 연결되어 있지 않습니다", res.get("error"))
        self.assertEqual(self.seen, ["sleep"])           # 현재 설정 mode 가 아니라 명령의 mode

    def test_sleep_command_passes_when_history_token_connected(self):
        self.srv.remote_mod.build_request = lambda cmd: {
            "action": "youtube_unlisted", "mode": "sleep", "minutes": 60, "count": 1,
            "input": "경복궁의 밤"}
        self.srv.yt_mod.is_connected = lambda mode=None: self.seen.append(mode) or (mode == "sleep")
        self.srv.start_auto_batch = lambda req: (200, {"id": "b1", "topics": [{"title": "t"}]})
        res = self.srv._remote_execute({"kind": "auto_batch", "mode": "sleep"})
        self.assertTrue(res.get("ok"))
        self.assertEqual(res.get("batchId"), "b1")
        self.assertEqual(self.seen, ["sleep"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
