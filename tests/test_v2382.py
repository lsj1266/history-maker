# -*- coding: utf-8 -*-
"""v2.3.82 — 🐕 이웃 깨우기(로이창고 4311 살아 있게) (0원 · 표준 라이브러리만).

    python -m unittest tests.test_v2382 -v

성재님 2026-12-31: 집 PC의 로이창고(다른 프로그램 · 포트 4311) 창이 06:15부터 얼어 동기화가 멈춘 채
v3.5.227 을 받지 못했는데, 같은 PC의 영상공장(Python 서버)은 살아 있었다. 그래서 영상공장 서버가
3분마다 로이창고 상태(sync/roichanggo_state.json 의 at ms)를 읽어 10분 넘게 낡으면(멈춤)
① 127.0.0.1:4311 프로버트 ② 응답 없으면 C:\로이창고\로이창고_서버.bat /quiet 최소화 실행
③ 8초 뒤 브라우저로 4311 화면 열기 ④ 로그 한 줄 ⑤ 15분 쿨다운. 정상이면 아무 것도 안 한다(로그 0).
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

from engine import roi_wake as wake_mod                 # noqa: E402
from engine import version as version_mod               # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2382_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 82))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_notes_and_readme_describe_neighbor_wake(self):
        v = json.loads(_read("version.json"))
        notes = v.get("notes") or ""
        for word in ("이웃 깨우기", "로이창고", "v2.3.82"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertIn("## v2.3.82 자세히", readme)
        self.assertIn("이웃 깨우기", readme)
        self.assertIn("## v2.3.81 자세히", readme)


# ================================================================ ⑥ 이웃 깨우기 (로이창고 4311 살아 있게 · 0원)
class NeighborWakeTest(unittest.TestCase):
    """v2.3.82 — 3분 점검 · at 이 10분 넘게 낡으면 멈춤 · 4311 프로버트 · bat 최소화 실행 · 8초 뒤 화면 · 15분 쿨다운."""

    def setUp(self):
        wake_mod.reset_for_tests()

    def tearDown(self):
        wake_mod.reset_for_tests()

    def _run(self, at_ms, now_ms, probe=False, start=True, **kw):
        calls = {"fetch": 0, "probe": 0, "start": 0, "open": 0, "sleep": [], "logs": []}

        def fetch(settings=None, now_ms=None, **k):
            calls["fetch"] += 1
            return at_ms

        def _probe(*a, **k):
            calls["probe"] += 1
            return probe

        def _start(*a, **k):
            calls["start"] += 1
            return start

        def _open(url):
            calls["open"] += 1
            calls["open_url"] = url
            return True

        def _sleep(sec):
            calls["sleep"].append(sec)

        res = wake_mod.check_and_wake(settings={}, now_ms=now_ms, log=calls["logs"].append,
                                      fetch=fetch, probe=_probe, start=_start, open_url=_open,
                                      sleep=_sleep, **kw)
        return res, calls

    def test_fresh_state_does_nothing_and_logs_nothing(self):
        now = 1_800_000_000_000
        res, c = self._run(now - 2 * 60 * 1000, now)          # 2분 전 = 정상
        self.assertFalse(res["acted"])
        self.assertEqual(res["reason"], "fresh")
        self.assertEqual(c["probe"], 0)
        self.assertEqual(c["start"], 0)
        self.assertEqual(c["open"], 0)
        self.assertEqual(c["logs"], [])

    def test_stale_over_10min_wakes_once(self):
        now = 1_800_000_000_000
        res, c = self._run(now - 11 * 60 * 1000, now, probe=False, start=True)
        self.assertTrue(res["acted"])
        self.assertEqual(res["reason"], "woken")
        self.assertEqual(c["probe"], 1)
        self.assertEqual(c["start"], 1)                      # 4311 응답 없음 → bat 실행
        self.assertEqual(c["sleep"], [wake_mod.REOPEN_DELAY])
        self.assertEqual(c["open"], 1)                       # 8초 뒤 앱 화면
        self.assertEqual(c["open_url"], "http://127.0.0.1:4311/")
        self.assertEqual(len(c["logs"]), 1)                  # 로그 한 줄
        self.assertIn("로이창고", c["logs"][0])

    def test_cooldown_blocks_second_wake_within_15min(self):
        now = 1_800_000_000_000
        res1, c1 = self._run(now - 20 * 60 * 1000, now)
        self.assertTrue(res1["acted"])
        # 5분 뒤 다시 호출 → 쿨다운 동안 아무것도 안 함
        res2, c2 = self._run(now - 20 * 60 * 1000, now + 5 * 60 * 1000)
        self.assertFalse(res2["acted"])
        self.assertEqual(res2["reason"], "cooldown")
        self.assertEqual(c2["fetch"], 0)
        self.assertEqual(c2["start"], 0)
        # 16분 뒤에는 다시 깨운다
        res3, c3 = self._run(now - 20 * 60 * 1000, now + 16 * 60 * 1000)
        self.assertTrue(res3["acted"])

    def test_dead_server_runs_bat_minimized(self):
        seen = []
        ok = wake_mod.start_roichanggo(settings={"roichanggoDir": r"C:\\로이창고"},
                                       runner=lambda bat, folder: (seen.append((bat, folder)) or True))
        self.assertTrue(ok)
        self.assertTrue(seen[0][0].endswith("로이창고_서버.bat"))
        self.assertEqual(seen[0][1], r"C:\\로이창고")
        self.assertFalse(wake_mod.start_roichanggo(settings={}, runner=lambda b, f: False))

    def test_alive_server_is_not_started(self):
        now = 1_800_000_000_000
        res, c = self._run(now - 15 * 60 * 1000, now, probe=True, start=True)
        self.assertFalse(res["acted"])
        self.assertEqual(res["reason"], "alive")
        self.assertEqual(c["probe"], 1)
        self.assertEqual(c["start"], 0)
        self.assertEqual(c["open"], 0)

    def test_parse_at_and_stale_boundary(self):
        self.assertEqual(wake_mod.parse_at(1800000000000), 1800000000000)
        self.assertEqual(wake_mod.parse_at("1800000000000"), 1800000000000)
        self.assertEqual(wake_mod.parse_at(1800000000), 1800000000000)          # 초 단위
        self.assertIsNotNone(wake_mod.parse_at("2026-12-31T06:15:00+09:00"))
        self.assertIsNone(wake_mod.parse_at(None))
        now = 1_800_000_000_000
        self.assertTrue(wake_mod.is_stale(now - 10 * 60 * 1000 - 1, now))
        self.assertFalse(wake_mod.is_stale(now - 10 * 60 * 1000 + 1, now))
        self.assertFalse(wake_mod.is_stale(None, now))

    def test_fetch_state_reads_at_from_fake_github(self):
        def opener(req, i):
            return json.dumps({"at": 1800000000000, "status": "ok"}).encode("utf-8")

        self.assertEqual(wake_mod.fetch_state_at(settings={}, opener=opener, now_ms=1), 1800000000000)

        def opener_bad(req, i):
            raise RuntimeError("no net")

        self.assertIsNone(wake_mod.fetch_state_at(settings={}, opener=opener_bad, now_ms=1))

    def test_enabled_flag_and_server_wiring(self):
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
            self.assertIn(token, src)
        self.assertEqual(wake_mod.INTERVAL, 180.0)
        self.assertEqual(wake_mod.STALE_MS, 10 * 60 * 1000)
        self.assertEqual(wake_mod.COOLDOWN, 15 * 60.0)
        self.assertEqual(wake_mod.REOPEN_DELAY, 8.0)

if __name__ == "__main__":
    unittest.main()
