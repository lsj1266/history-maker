# -*- coding: utf-8 -*-
"""v2.3.85 — 🐕 이웃 깨우기 v3 — 로컬 HTTP(/api/health) 신선도 + 진단 노출 (0원).

    python -m unittest tests.test_v2385 -v

  · /api/health 의 heartbeat.ageMs 로 "서버는 살아 있지만 앱(화면)이 얼었는지"를 로컬에서 판정 (10분 기준)
  · 정상 = 4311 응답 + heartbeat 신선 + 자동 업데이트 창 있음 → 아무 것도 안 함(로그 0)
  · 그 밖(멈춤·신선도 모름) → 서버 bat(없을 때) → 자동 업데이트 bat(없을 때) → 4311 살아 있으면 화면 열기 → 로그 한 줄
  · 15분 쿨다운 · 연속 깨우기 3번 초과면 1시간으로 물러남(정상 점검을 만나면 0으로)
  · status() 로 history_state.json 의 roiWake 에 실린다 (heartbeat 스냅샷에 연결)
"""
import base64
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import roi_wake as wake_mod                 # noqa: E402
from engine import version as version_mod               # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2385_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 85))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_notes_and_heartbeat_wiring(self):
        v = json.loads(_read("version.json"))
        notes = v.get("notes") or ""
        for word in ("v2.3.85", "/api/health", "roiWake"):
            self.assertIn(word, notes, word)
        srv = _read("서버.py")
        self.assertIn("roiWake", srv)
        self.assertIn("roi_wake_mod.status()", srv)
        readme = _read("README_사용법.md")
        self.assertIn("## v2.3.85 자세히", readme)


class NeighborWakeV3Test(unittest.TestCase):
    def setUp(self):
        wake_mod.reset_for_tests()
        self.td = tempfile.mkdtemp(prefix="hm2385_")

    def tearDown(self):
        wake_mod.reset_for_tests()

    @staticmethod
    def _health(age_ms, version="3.5.225"):
        return {"ok": True, "app": "로이창고", "version": version,
                "heartbeat": {"at": 0, "ageMs": age_ms, "gapSec": 600}}

    def _run(self, healths, updater, now=1_800_000_000.0, start_ok=True, gh=None):
        calls = {"health": 0, "start_server": 0, "start_updater": 0, "open": 0, "sleep": [], "logs": [], "gh": 0}
        state = {"i": 0}

        def health_fn():
            calls["health"] += 1
            i = min(state["i"], len(healths) - 1)
            state["i"] += 1
            return healths[i]

        def gh_fn():
            calls["gh"] += 1
            return gh or ("http404", "", 0)

        res = wake_mod.check_and_wake(
            settings={"wakeLog": os.path.join(self.td, "roi_wake.log")}, now=lambda: now,
            log=calls["logs"].append, health_fn=health_fn, procs=lambda: updater,
            start_server=lambda: (calls.__setitem__("start_server", calls["start_server"] + 1) or start_ok),
            start_updater=lambda: (calls.__setitem__("start_updater", calls["start_updater"] + 1) or start_ok),
            open_url=lambda u: (calls.__setitem__("open", calls["open"] + 1), calls.__setitem__("open_url", u)),
            sleep=lambda s: calls["sleep"].append(s), gh_fn=gh_fn, base=self.td)
        return res, calls

    def test_normal_fresh_heartbeat_and_updater_does_nothing(self):
        res, c = self._run([self._health(3000)], True)
        self.assertFalse(res["acted"])
        self.assertEqual(res["reason"], "ok")
        self.assertEqual(res["server4311"], "ok")
        self.assertEqual(res["start_server"], 0) if "start_server" in res else None
        self.assertEqual(c["start_server"], 0)
        self.assertEqual(c["start_updater"], 0)
        self.assertEqual(c["open"], 0)
        self.assertEqual(c["logs"], [])
        self.assertEqual(c["gh"], 0)
        self.assertFalse(os.path.exists(os.path.join(self.td, "roi_wake.log")))
        st = wake_mod.status()
        self.assertEqual(st["server4311"], "ok")
        self.assertTrue(st["updaterProc"])
        self.assertEqual(st["heartbeatAgeMs"], 3000)
        self.assertEqual(st["version"], "3.5.225")

    def test_stale_heartbeat_means_frozen_app_and_wakes(self):
        """서버는 살아 있지만 heartbeat 가 10분 넘게 없으면 얼은 것 → 업데이터 확인·화면 열기."""
        res, c = self._run([self._health(12 * 60 * 1000)], True)
        self.assertTrue(res["acted"])
        self.assertEqual(res["server4311"], "ok")
        self.assertFalse(res["fresh"])
        self.assertEqual(c["start_server"], 0)          # 4311 은 살아 있으니 서버 bat 는 안 돌림
        self.assertEqual(c["start_updater"], 0)         # 업데이터 창은 있음
        self.assertEqual(c["open"], 1)
        self.assertEqual(c["open_url"], "http://127.0.0.1:4311/")
        self.assertIn("heartbeat", c["logs"][0])
        self.assertIn("앱 화면 열기", c["logs"][0])

    def test_down_server_starts_bat_and_rechecks_health(self):
        res, c = self._run([None, self._health(1000)], True)
        self.assertTrue(res["acted"])
        self.assertEqual(res["server4311"], "started")
        self.assertEqual(c["start_server"], 1)
        self.assertEqual(c["sleep"], [wake_mod.REOPEN_DELAY])
        self.assertEqual(c["health"], 2)
        self.assertEqual(c["start_updater"], 0)
        self.assertEqual(c["open"], 1)
        self.assertIn("4311 응답 없음 → 서버 bat", c["logs"][0])
        self.assertIn("8초 뒤 4311 응답 있음", c["logs"][0])

    def test_unknown_freshness_reads_github_for_diag_and_wakes(self):
        """heartbeat.ageMs 가 없으면 신선도 모름 → 깨우고, 진단으로 GitHub 도 한 번 읽어 코드를 남긴다."""
        h = {"ok": True, "version": "3.5.225", "heartbeat": {"ageMs": -1}}
        res, c = self._run([h], False, gh=("http404", "", 0))
        self.assertTrue(res["acted"])
        self.assertEqual(c["gh"], 1)
        self.assertEqual(res["ghRead"], "http404")
        self.assertEqual(c["start_updater"], 1)
        self.assertEqual(c["open"], 1)
        st = wake_mod.status()
        self.assertEqual(st["ghRead"], "http404")
        self.assertIn("신선도를 모름", c["logs"][0])
        self.assertIn("자동 업데이트 창 없음 → 시작", c["logs"][0])

    def test_cooldown_and_backoff_after_three_consecutive_wakes(self):
        t = 1_800_000_000.0
        stale = [self._health(12 * 60 * 1000)]
        r1, c1 = self._run(stale, True, now=t)
        self.assertEqual(r1["cooldown"], wake_mod.COOLDOWN)
        r_cd, c_cd = self._run(stale, True, now=t + 60)
        self.assertEqual(r_cd["reason"], "cooldown")
        self.assertEqual(c_cd["health"], 0)
        r2, _ = self._run(stale, True, now=t + 16 * 60)
        self.assertEqual(r2["consecutive"], 2)
        r3, _ = self._run(stale, True, now=t + 32 * 60)
        self.assertEqual(r3["consecutive"], 3)
        self.assertEqual(r3["cooldown"], wake_mod.COOLDOWN)
        r4, _ = self._run(stale, True, now=t + 48 * 60)
        self.assertEqual(r4["consecutive"], 4)
        self.assertEqual(r4["cooldown"], wake_mod.BACKOFF_COOLDOWN)   # 4번째 = 1시간으로 물러남
        r5, c5 = self._run(stale, True, now=t + 48 * 60 + 10 * 60)
        self.assertEqual(r5["reason"], "cooldown")
        # 정상 점검을 만나면 연속 횟수 0
        r6, _ = self._run([self._health(1000)], True, now=t + 48 * 60 + 3600)
        self.assertEqual(r6["reason"], "ok")
        self.assertEqual(wake_mod.status()["consecutive"], 0)

    def test_status_keeps_last_five_acts(self):
        for i in range(7):
            wake_mod.write_log("줄%d" % i, settings={"wakeLog": os.path.join(self.td, "roi_wake.log")}, base=self.td)
        st = wake_mod.status()
        self.assertEqual(len(st["acts"]), 5)
        self.assertIn("줄6", st["acts"][-1])
        self.assertNotIn("줄1", " ".join(st["acts"]))
        for k in ("checkedAt", "server4311", "updaterProc", "ghRead", "acts", "lastError", "lastWakeAt"):
            self.assertIn(k, st)

    def test_gh_read_codes(self):
        self.assertEqual(wake_mod.gh_read({})[0], "no_token")

        import urllib.error

        def opener_http(code):
            def _o(req, timeout):
                raise urllib.error.HTTPError(req.full_url, code, "x", {}, None)
            return _o

        self.assertEqual(wake_mod.gh_read({"githubToken": "t"}, opener=opener_http(404))[0], "http404")
        self.assertEqual(wake_mod.gh_read({"githubToken": "t"}, opener=opener_http(403))[0], "http403")
        self.assertEqual(wake_mod.gh_read({"githubToken": "t"}, opener=opener_http(500))[0], "err")

        content = base64.b64encode(json.dumps({"version": "3.5.227", "at": 1798669999999}).encode()).decode()

        def opener_ok(req, timeout):
            return json.dumps({"content": content}).encode()

        code, ver, at = wake_mod.gh_read({"githubToken": "t"}, opener=opener_ok)
        self.assertEqual((code, ver, at), ("ok", "3.5.227", 1798669999999))

    def test_bat_paths_minimized_and_updater_detection(self):
        seen = []
        ok = wake_mod.start_server_bat(settings={"roichanggoDir": r"C:\로이창고"},
                                       runner=lambda args, folder: (seen.append((args, folder)) or True))
        self.assertTrue(ok)
        self.assertEqual(seen[0][0][:2], ["cmd", "/c"])
        self.assertTrue(seen[0][0][2].endswith("로이창고_서버.bat"))
        ok2 = wake_mod.start_updater_bat(settings={"roichanggoDir": r"C:\로이창고"},
                                         runner=lambda args, folder: (seen.append((args, folder)) or True))
        self.assertTrue(ok2)
        self.assertEqual(seen[1][0][:5], ["cmd", "/c", "start", "/min", ""])
        self.assertTrue(seen[1][0][5].endswith("로이창고_자동업데이트.bat"))
        tl = '"cmd.exe","1","Console","1","5,000 K","Running","PC\\u","0:00:01","로이창고 자동 업데이트 - 1분마다 새 판 확인"\r\n'
        self.assertTrue(wake_mod.updater_alive({}, runner=lambda a: tl if a[0] == "tasklist" else ""))
        self.assertFalse(wake_mod.updater_alive({}, runner=lambda a: '"chrome.exe","1","x"' if a[0] == "tasklist" else ""))

    def test_enabled_flag_and_health_parser(self):
        old = os.environ.get(wake_mod.ENV_ENABLE)
        try:
            os.environ[wake_mod.ENV_ENABLE] = "0"
            self.assertFalse(wake_mod.enabled({}))
            os.environ.pop(wake_mod.ENV_ENABLE, None)
            self.assertTrue(wake_mod.enabled({}))
            self.assertFalse(wake_mod.enabled({"neighborWake": False}))
        finally:
            if old is None:
                os.environ.pop(wake_mod.ENV_ENABLE, None)
            else:
                os.environ[wake_mod.ENV_ENABLE] = old
        self.assertEqual(wake_mod.health_fresh(self._health(1000)), (True, 1000))
        self.assertEqual(wake_mod.health_fresh(self._health(11 * 60 * 1000)), (False, 11 * 60 * 1000))
        self.assertEqual(wake_mod.health_fresh({"heartbeat": {"ageMs": -1}}), (None, -1))
        self.assertEqual(wake_mod.health_fresh(None), (None, None))
        h = wake_mod.fetch_health(opener=lambda req, t: b'{"ok":true,"version":"3.5.225","heartbeat":{"ageMs":5}}')
        self.assertEqual(h["version"], "3.5.225")
        self.assertIsNone(wake_mod.fetch_health(opener=lambda req, t: b"not json"))
        self.assertEqual(wake_mod.INTERVAL, 180.0)
        self.assertEqual(wake_mod.COOLDOWN, 15 * 60.0)
        self.assertEqual(wake_mod.BACKOFF_COOLDOWN, 3600.0)


if __name__ == "__main__":
    unittest.main()
