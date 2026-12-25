# -*- coding: utf-8 -*-
"""v2.3.41 — 원격 명령에서 8~9분(중간광고) 본편 `minutes: 9` 유지.

v2.3.39 에서 알고보면 TV(health) 본편 기본이 8~9분(미드롤)으로 바뀌었지만
원격 명령 `remote_cmd.json` 의 clamp_minutes 가 5·15·30·60만 알아서
`minutes: 9`(또는 8·8.5)가 5(5~6분 판)로 잘려 실행되던 문제를 고친다.

    python -m unittest tests.test_v2341 -v
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import remote_cmd as rc          # noqa: E402
from engine import version as version_mod    # noqa: E402


class ClampMinutesMidrollTest(unittest.TestCase):
    def test_midroll_values_keep_9(self):
        for v in (8, 8.0, 8.5, 9, 9.0, 9.9, "8.5", "9"):
            self.assertEqual(rc.clamp_minutes(v), 9, v)

    def test_legacy_clamp_unchanged(self):
        self.assertEqual(rc.clamp_minutes(5), 5)
        self.assertEqual(rc.clamp_minutes(7), 5)
        self.assertEqual(rc.clamp_minutes(10), 15)
        self.assertEqual(rc.clamp_minutes(15), 15)
        self.assertEqual(rc.clamp_minutes(20), 15)
        self.assertEqual(rc.clamp_minutes(30), 30)
        self.assertEqual(rc.clamp_minutes(60), 60)
        self.assertEqual(rc.clamp_minutes(None), 5)

    def test_constants(self):
        self.assertEqual(rc.MIDROLL_MINUTES, 9)
        self.assertEqual(rc.MINUTES, (5, 15, 30, 60))


class RemotePayloadMidrollTest(unittest.TestCase):
    def _payload(self, minutes):
        return json.dumps({
            "approved": True,
            "commands": [{
                "id": "test-ep3", "approved": True, "mode": "health",
                "topic": "연금·생활비 실수 5가지", "minutes": minutes,
                "voiceEngine": "typecast", "publishMode": "local",
                "upload": False, "minVersion": "2.3.41",
            }],
        }, ensure_ascii=False)

    def test_parse_and_build_request_keeps_9(self):
        cmds = rc.parse_payload(self._payload(9))
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertTrue(c["approved"])
        self.assertEqual(c["minutes"], 9)
        self.assertTrue(c["supported"])
        req = rc.build_request(c)
        self.assertEqual(req["minutes"], 9)
        self.assertEqual(req["mode"], "health")
        self.assertEqual(req["voiceEngine"], "typecast")
        self.assertEqual(req["action"], "local")
        self.assertNotIn("upload", req)      # upload 는 true 일 때만 실린다 (업로드 안 함)
        self.assertTrue(req.get("shorts"))

    def test_float_minutes_8_5_in_json(self):
        cmds = rc.parse_payload(self._payload(8.5))
        self.assertEqual(cmds[0]["minutes"], 9)
        self.assertEqual(rc.build_request(cmds[0])["minutes"], 9)

    def test_min_version_gate_kept(self):
        cmds = rc.parse_payload(self._payload(9))
        self.assertEqual(cmds[0]["minVersion"], "2.3.41")


class VersionReadmeTest(unittest.TestCase):
    def test_version_and_readme(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 41))
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.41 자세히", readme)
        self.assertIn("## v2.3.40 자세히", readme)
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v["sha256"]), 64)
        self.assertIn("v" + version_mod.VERSION, v["notes"])


if __name__ == "__main__":
    unittest.main()
