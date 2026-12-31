# -*- coding: utf-8 -*-
"""v2.3.86 — 🐕 이웃 깨우기 진단 수리: history_state.json 의 roiWake (0원).

    python -m unittest tests.test_v2386 -v

v2.3.85 는 _hb_snapshot 에 roiWake 를 넣었지만 heartbeat.build_state() 가 정해진 키만 담아 빠졌다.
build_state() 가 _roi_wake_state() 로 다듬어 싣는다.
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

from engine import heartbeat as hb                      # noqa: E402
from engine import roi_wake as wake_mod                 # noqa: E402
from engine import version as version_mod               # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2386_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 86))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])
        self.assertIn("## v2.3.86 자세히", _read("README_사용법.md"))


class RoiWakeInStateTest(unittest.TestCase):
    def setUp(self):
        wake_mod.reset_for_tests()

    def test_build_state_carries_rain_wake_summary(self):
        wake_mod.write_log("4311 응답 없음 → 서버 bat 실행 · 8초 뒤 4311 응답 있음",
                           settings={"wakeLog": os.path.join(os.environ.get("TEMP", "/tmp"), "hm2386_roi_wake.log")})
        wake_mod._SUMMARY.update({"checkedAt": "2026-12-31 11:47:40", "server4311": "started",
                                  "updaterProc": True, "ghRead": "http404", "heartbeatAgeMs": 2500,
                                  "version": "3.5.225", "lastWakeAt": "2026-12-31 11:47:49",
                                  "lastError": ""})
        wake_mod._STATS["consecutive"] = 1
        snap = {"roiWake": wake_mod.status()}
        st = hb.build_state(snapshot=snap, settings={}, status="idle", updater={"version": "2.3.86"})
        rw = st.get("roiWake")
        self.assertIsInstance(rw, dict)
        for k in ("checkedAt", "server4311", "updaterProc", "ghRead", "heartbeatAgeMs",
                  "version", "lastError", "lastWakeAt", "consecutive", "acts"):
            self.assertIn(k, rw, k)
        self.assertEqual(rw["server4311"], "started")
        self.assertEqual(rw["ghRead"], "http404")
        self.assertEqual(rw["heartbeatAgeMs"], 2500)
        self.assertEqual(rw["consecutive"], 1)
        self.assertTrue(rw["acts"] and "서버 bat" in rw["acts"][-1])
        raw = hb.payload_bytes(st).decode("utf-8")
        self.assertIn('"roiWake"', raw)
        self.assertIn("server4311", raw)

    def test_missing_roi_wake_is_empty_dict_and_long_strings_trimmed(self):
        st = hb.build_state(snapshot={}, settings={}, status="idle", updater={"version": "2.3.86"})
        self.assertEqual(st.get("roiWake"), {})
        rw = hb._roi_wake_state({"checkedAt": "x" * 300, "acts": ["a" * 500] * 9, "bad": "secret", "server4311": "ok"})
        self.assertLessEqual(len(rw["checkedAt"]), 80)
        self.assertEqual(len(rw["acts"]), 5)
        self.assertLessEqual(len(rw["acts"][-1]), 200)
        self.assertNotIn("bad", rw)
        self.assertEqual(hb._roi_wake_state(None), {})

    def test_server_snapshot_has_roi_wake(self):
        srv = _read("서버.py")
        self.assertIn('"roiWake": _roi_wake_summary()', srv)
        self.assertIn("roi_wake_mod.status()", srv)


if __name__ == "__main__":
    unittest.main()
