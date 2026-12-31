# -*- coding: utf-8 -*-
"""v2.3.84 — 🐕 이웃 깨우기 v2 — 집 PC 로컬 신호만 (0원 · 표준 라이브러리만).

    python -m unittest tests.test_v2384 -v

v2.3.82 는 GitHub 의 roichanggo_state.json at 을 토큰으로 읽으려 했지만 비공개 저장소라 조용히 넘어갔다.
v2.3.84 는 GitHub 를 전혀 읽지 않는다 —
  ① http://127.0.0.1:4311/ 프로버트(5초) → 응답 없으면 로이창고_서버.bat /quiet 최소화 → 8초 뒤 재확인
  ② tasklist / PowerShell 의 창 제목·명령줄로 「로이창고 자동 업데이트」 프로세스 생존 확인 →
     없으면 로이창고_자동업데이트.bat 최소화 시작 (cmd /c start /min "" <bat>)
  ③ 4311 이 살아 있으면 webbrowser.open(4311) 로 화면 한 번
  ④ 한 일·실패 원인을 [roi_wake] 로그(콜백 + roi_wake.log)에 남기고 15분 쿨다운 · 정상이면 로그 0
"""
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
    def test_version_is_2384_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 84))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_no_github_reading_any_more(self):
        src = _read(os.path.join("engine", "roi_wake.py"))
        for bad in ("roichanggo_state.json", "api.github.com", "raw.githubusercontent.com", "lsj1266"):
            self.assertNotIn(bad, src, bad)
        self.assertIn("roi_wake.log", src)
        self.assertIn("로이창고_자동업데이트.bat", src)
        self.assertIn("로이창고 자동 업데이트", src)


class NeighborWakeV2Test(unittest.TestCase):
    def setUp(self):
        wake_mod.reset_for_tests()
        self.td = tempfile.mkdtemp(prefix="hm2384_")

    def tearDown(self):
        wake_mod.reset_for_tests()

    def _run(self, probes, updater, now=1_800_000_000.0, start_ok=True, **kw):
        calls = {"probe": 0, "start_server": 0, "start_updater": 0, "open": 0, "sleep": [], "logs": []}
        state = {"i": 0}

        def probe(*a, **k):
            calls["probe"] += 1
            i = min(state["i"], len(probes) - 1)
            state["i"] += 1
            return probes[i]

        res = wake_mod.check_and_wake(
            settings={"wakeLog": os.path.join(self.td, "roi_wake.log")}, now=lambda: now,
            log=calls["logs"].append, probe=probe, procs=lambda: updater,
            start_server=lambda: (calls.__setitem__("start_server", calls["start_server"] + 1) or start_ok),
            start_updater=lambda: (calls.__setitem__("start_updater", calls["start_updater"] + 1) or start_ok),
            open_url=lambda u: (calls.__setitem__("open", calls["open"] + 1), calls.__setitem__("open_url", u)),
            sleep=lambda s: calls["sleep"].append(s), base=self.td, **kw)
        return res, calls

    def test_normal_does_nothing_and_logs_nothing(self):
        res, c = self._run([True], True)
        self.assertFalse(res["acted"])
        self.assertEqual(res["reason"], "ok")
        self.assertEqual(c["start_server"], 0)
        self.assertEqual(c["start_updater"], 0)
        self.assertEqual(c["open"], 0)
        self.assertEqual(c["logs"], [])
        self.assertFalse(os.path.exists(os.path.join(self.td, "roi_wake.log")))

    def test_no_server_starts_server_bat_then_rechecks(self):
        res, c = self._run([False, True], True)
        self.assertTrue(res["acted"])
        self.assertEqual(c["start_server"], 1)
        self.assertEqual(c["sleep"], [wake_mod.REOPEN_DELAY])
        self.assertEqual(c["probe"], 2)                    # ① → 8초 뒤 재확인
        self.assertEqual(c["start_updater"], 0)            # 업데이터 창은 살아 있음
        self.assertEqual(c["open"], 1)
        self.assertEqual(c["open_url"], "http://127.0.0.1:4311/")
        self.assertTrue(res["alive"])
        self.assertEqual(len(c["logs"]), 1)
        self.assertIn("4311 응답 없음 → 서버 bat", c["logs"][0])
        self.assertIn("8초 뒤 4311 응답 있음", c["logs"][0])
        txt = io.open(os.path.join(self.td, "roi_wake.log"), encoding="utf-8").read()
        self.assertIn("[roi_wake] 4311 응답 없음", txt)

    def test_no_updater_starts_auto_update_bat(self):
        res, c = self._run([True], False)
        self.assertTrue(res["acted"])
        self.assertEqual(c["start_updater"], 1)
        self.assertEqual(c["start_server"], 0)
        self.assertEqual(c["open"], 1)
        self.assertIn("자동 업데이트 창 없음 → 시작", c["logs"][0])

    def test_both_missing_starts_both_and_opens_once(self):
        res, c = self._run([False, False], False)
        self.assertTrue(res["acted"])
        self.assertEqual(c["start_server"], 1)
        self.assertEqual(c["start_updater"], 1)
        self.assertEqual(c["open"], 0)                     # 4311 이 여전히 없으면 화면은 안 연다
        self.assertIn("여전히 응답 없음", c["logs"][0])

    def test_cooldown_blocks_second_wake_within_15min(self):
        res1, c1 = self._run([False, True], True, now=1_800_000_000.0)
        self.assertTrue(res1["acted"])
        res2, c2 = self._run([False, True], True, now=1_800_000_000.0 + 5 * 60)
        self.assertFalse(res2["acted"])
        self.assertEqual(res2["reason"], "cooldown")
        self.assertEqual(c2["probe"], 0)
        self.assertEqual(c2["start_server"], 0)
        self.assertEqual(c2["start_updater"], 0)
        res3, c3 = self._run([False, True], True, now=1_800_000_000.0 + 16 * 60)
        self.assertTrue(res3["acted"])
        self.assertEqual(c3["start_server"], 1)

    def test_bat_paths_and_minimized_start(self):
        seen = []
        ok = wake_mod.start_server_bat(settings={"roichanggoDir": r"C:\로이창고"},
                                       runner=lambda args, folder: (seen.append((args, folder)) or True))
        self.assertTrue(ok)
        self.assertEqual(seen[0][0][:2], ["cmd", "/c"])
        self.assertTrue(seen[0][0][2].endswith("로이창고_서버.bat"))
        self.assertEqual(seen[0][0][3:], ["/quiet"])
        ok2 = wake_mod.start_updater_bat(settings={"roichanggoDir": r"C:\로이창고"},
                                         runner=lambda args, folder: (seen.append((args, folder)) or True))
        self.assertTrue(ok2)
        self.assertEqual(seen[1][0][:5], ["cmd", "/c", "start", "/min", ""])
        self.assertTrue(seen[1][0][5].endswith("로이창고_자동업데이트.bat"))

    def test_updater_detection_from_fake_process_list(self):
        tl = ('"cmd.exe","1234","Console","1","5,000 K","Running","PC\\user","0:00:01",'
              '"로이창고 자동 업데이트 - 1분마다 새 판 확인"\r\n'
              '"chrome.exe","2222","Console","1","300,000 K","Running","PC\\user","0:01:00","크롬"\r\n')

        def runner(args):
            return tl if args and args[0] == "tasklist" else ""

        self.assertTrue(wake_mod.updater_alive({}, runner=runner))
        self.assertTrue(wake_mod.updater_alive({}, runner=lambda a: "cmd /c 로이창고_자동업데이트.bat" if a[0] == "powershell" else ""))
        self.assertFalse(wake_mod.updater_alive({}, runner=lambda a: '"chrome.exe","1","x","1","0","Running","u","0","브라우저"' if a[0] == "tasklist" else ""))
        self.assertFalse(wake_mod.updater_alive({}, runner=lambda a: ""))

    def test_enabled_flag_and_wiring_and_log_path(self):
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
        src = _read("서버.py")
        for token in ("roi_wake_mod.start_background", "roi_wake_mod.enabled", "이웃 깨우기"):
            self.assertIn(token, src, token)
        self.assertEqual(wake_mod.INTERVAL, 180.0)
        self.assertEqual(wake_mod.COOLDOWN, 15 * 60.0)
        self.assertEqual(wake_mod.REOPEN_DELAY, 8.0)
        self.assertEqual(wake_mod.PROBE_TIMEOUT, 5.0)
        self.assertTrue(wake_mod.log_path({}, base="/tmp/x").endswith("roi_wake.log"))
        self.assertEqual(wake_mod.roichanggo_dir({}, env={}), r"C:\로이창고")
        self.assertEqual(wake_mod.roichanggo_dir({"roichanggoDir": "D:\\RC"}, env={}), "D:\\RC")
        self.assertEqual(wake_mod.roichanggo_dir({}, env={"ROICHANGGO_DIR": "E:\\X"}), "E:\\X")


if __name__ == "__main__":
    unittest.main()
