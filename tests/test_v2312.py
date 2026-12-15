# -*- coding: utf-8 -*-
"""v2.3.12 — 원격 명령으로 오프닝 움직이는 영상(veoOpening)·컷 수(openingClips) 제어.

성재님 2026-12-15 21:5x
  "체크칸만들면되잖아"  → 원격 명령에서도 설정 화면의 체크칸처럼 바로 켜고 끌 수 있게.

① remote_cmd.normalize / build_request — 값이 있을 때만 싣고, 없으면 None(PC 설정 유지)
② minVersion — 그보다 낮은 버전의 PC는 실행하지도, .remote_seen.json 에 남기지도 않는다
③ 서버 — /api/auto/start·/api/start 가 요청 값을 이번 배치/작업에 그대로 반영, run_pipeline 이 job.base 우선
④ 화면 — 두 시작 버튼 모두 veoOpening·openingClips 를 보낸다
"""
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import remote_cmd as rc  # noqa: E402
from tests.test_remote_cmd import CMD_OK, JsonServer  # noqa: E402


def _server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("srv_v2312", os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class NormalizeVeoTest(unittest.TestCase):
    def test_absent_means_none(self):
        c = rc.normalize(CMD_OK)
        self.assertIsNone(c["veoOpening"], "생략하면 PC 설정을 건드리지 않는다")
        self.assertIsNone(c["openingClips"])
        req = rc.build_request(c)
        self.assertNotIn("veoOpening", req)
        self.assertNotIn("openingClips", req)

    def test_true_and_false_are_kept(self):
        self.assertTrue(rc.normalize(dict(CMD_OK, veoOpening=True))["veoOpening"])
        self.assertFalse(rc.normalize(dict(CMD_OK, veoOpening=False))["veoOpening"])

    def test_clips_only_1_or_3(self):
        self.assertEqual(rc.normalize(dict(CMD_OK, openingClips=3))["openingClips"], 3)
        self.assertEqual(rc.normalize(dict(CMD_OK, openingClips="3"))["openingClips"], 3)
        for v in (1, 2, 0, -1, "x", None):
            got = rc.normalize(dict(CMD_OK, openingClips=v))["openingClips"]
            if v is None:
                self.assertIsNone(got)
            else:
                self.assertEqual(got, 1, v)

    def test_build_request_carries_values(self):
        req = rc.build_request(rc.normalize(dict(CMD_OK, veoOpening=True, openingClips=3)))
        self.assertTrue(req["veoOpening"])
        self.assertEqual(req["openingClips"], 3)
        req2 = rc.build_request(rc.normalize(dict(CMD_OK, veoOpening=False)))
        self.assertFalse(req2["veoOpening"])
        self.assertNotIn("openingClips", req2)

    def test_min_version_is_trimmed(self):
        c = rc.normalize(dict(CMD_OK, minVersion="  2.3.12  "))
        self.assertEqual(c["minVersion"], "2.3.12")
        self.assertEqual(rc.normalize(dict(CMD_OK))["minVersion"], "")
        long = rc.normalize(dict(CMD_OK, minVersion="9" * 60))["minVersion"]
        self.assertEqual(len(long), 20)

    def test_version_ok(self):
        self.assertTrue(rc.version_ok(""))                 # 비어 있으면 언제나 실행
        self.assertTrue(rc.version_ok("2.3.9", current="2.3.12"))
        self.assertTrue(rc.version_ok("2.3.12", current="2.3.12"))
        self.assertFalse(rc.version_ok("2.3.12", current="2.3.9"))
        self.assertFalse(rc.version_ok("2.4", current="2.3.12"))
        self.assertTrue(rc.version_ok("v2.3.12", current="2.3.12"))


class MinVersionPollTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.srv = JsonServer(self.td)
        self.url = self.srv.base + "/remote_cmd.json"
        self.seen = os.path.join(self.td, ".remote_seen.json")
        self.logs = []
        self.calls = []
        rc._reset_state_for_tests()

    def tearDown(self):
        self.srv.close()
        shutil.rmtree(self.td, ignore_errors=True)
        rc._reset_state_for_tests()

    def _execute(self, cmd):
        self.calls.append(cmd)
        return {"ok": True, "batchId": "auto-1", "topics": ["테스트"]}

    def test_too_new_is_waited_not_consumed(self):
        self.srv.put("remote_cmd.json", dict(CMD_OK, minVersion="99.0"))
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertEqual(out["status"], "ignored")
        self.assertEqual(self.calls, [], "낮은 버전은 명령을 실행하지 않는다")
        self.assertEqual(rc.load_seen(self.seen), {}, "처리됨으로 남기면 안 된다(업데이트 후 다시 받아야 함)")
        self.assertIn("99.0", rc.status(path=self.seen)["lastMessage"])
        self.assertTrue(any("99.0" in m for m in self.logs), self.logs)
        # 같은 안내를 15초마다 되풀이하지 않는다
        n = len(self.logs)
        rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute, log=self.logs.append)
        self.assertEqual(len(self.logs), n)

    def test_old_enough_runs_and_is_seen(self):
        self.srv.put("remote_cmd.json", dict(CMD_OK, minVersion="2.3.0"))
        out = rc.poll_once(url=self.url, seen_path_=self.seen, execute=self._execute,
                           log=self.logs.append)
        self.assertEqual(out["status"], "ran")
        self.assertEqual(len(self.calls), 1)
        self.assertIn(CMD_OK["id"], rc.load_seen(self.seen))


class ServerVeoTest(unittest.TestCase):
    """③ 서버가 요청 값을 이번 실행에 그대로 반영하는가."""

    def setUp(self):
        self.srv = _server()
        self.saved = {}
        self.base_settings = {
            "geminiKeys": ["k"], "imageEngine": "free", "paidGeminiKey": "", "mode": "history",
            "veoOpening": False, "openingClips": 1, "storySubs": True, "autoComment": True,
            "sceneSec": 12, "remoteCmd": True,
        }
        self._old = (self.srv.util.load_settings, self.srv.util.save_settings,
                     self.srv.util.read_json, self.srv.topics_mod.remember_topics,
                     self.srv.run_batch)
        self.srv.util.load_settings = lambda: dict(self.base_settings)
        self.srv.util.save_settings = lambda s: self.saved.update(dict(s))
        self.srv.util.read_json = lambda p, d=None: d if d is not None else {}
        self.srv.topics_mod.remember_topics = lambda *a, **kw: None
        self.srv.run_batch = lambda batch: None          # 실제 제작 스레드는 돌리지 않는다
        self.srv.auto_mod.history_titles = lambda: []

    def tearDown(self):
        (self.srv.util.load_settings, self.srv.util.save_settings,
         self.srv.util.read_json, self.srv.topics_mod.remember_topics,
         self.srv.run_batch) = self._old

    def _start(self, req):
        self.srv.RUNNING["id"] = None
        body = {"input": "임진왜란", "count": 1, "action": "local", "minutes": 5,
                "sceneSec": 12, "mode": "history"}
        body.update(req)
        return self.srv.start_auto_batch(body)

    def test_override_helper(self):
        s = {"veoOpening": False, "openingClips": 1}
        self.assertEqual(self.srv._veo_override(s, {}), (False, 1))
        self.assertEqual(self.srv._veo_override(s, {"veoOpening": True}), (True, 1))
        self.assertEqual(self.srv._veo_override(s, {"openingClips": 3}), (False, 3))
        self.assertEqual(self.srv._veo_override(s, {"veoOpening": True, "openingClips": 3}), (True, 3))
        self.assertEqual(self.srv._veo_override({"veoOpening": True, "openingClips": 3}, {}), (True, 3))

    def test_remote_values_land_in_batch_and_settings(self):
        self.base_settings["paidGeminiKey"] = "paid"
        code, out = self._start({"veoOpening": True, "openingClips": 3})
        self.assertEqual(code, 200, out)
        batch = self.srv.BATCHES[out["id"]]
        self.assertTrue(batch.base["veoOpening"])
        self.assertEqual(batch.base["openingClips"], 3)
        self.assertTrue(self.saved.get("veoOpening"))
        self.assertEqual(self.saved.get("openingClips"), 3)
        self.assertTrue(any("오프닝 움직이는 영상" in l for l in batch.logs), batch.logs)

    def test_absent_keeps_pc_setting(self):
        self.base_settings["veoOpening"] = True
        self.base_settings["openingClips"] = 3
        self.base_settings["paidGeminiKey"] = "paid"
        code, out = self._start({})
        self.assertEqual(code, 200, out)
        batch = self.srv.BATCHES[out["id"]]
        self.assertTrue(batch.base["veoOpening"])
        self.assertEqual(batch.base["openingClips"], 3)

    def test_off_turns_it_off_for_this_run(self):
        self.base_settings["veoOpening"] = True
        self.base_settings["openingClips"] = 3
        self.base_settings["paidGeminiKey"] = "paid"
        code, out = self._start({"veoOpening": False})
        self.assertEqual(code, 200, out)
        batch = self.srv.BATCHES[out["id"]]
        self.assertFalse(batch.base["veoOpening"])
        self.assertFalse(self.saved.get("veoOpening"))

    def test_on_without_paid_key_is_refused(self):
        code, out = self._start({"veoOpening": True})
        self.assertEqual(code, 400)
        self.assertIn("유료", out["error"])

    def test_pipeline_prefers_job_base(self):
        # run_pipeline 안에서 job.base 가 settings 보다 먼저 읽히는지 (소스 계약 검사)
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('(job.base or {}).get("veoOpening", s.get("veoOpening"))', src)
        self.assertIn('(job.base or {}).get("openingClips", s.get("openingClips"))', src)


class UiPayloadTest(unittest.TestCase):
    """④ 화면의 두 시작 버튼이 오프닝 설정을 같이 보내는가."""

    def test_start_calls_send_veo(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        for path in ("/api/auto/start", "/api/start"):
            i = html.index(path)
            block = html[i:i + 900]
            self.assertIn("veoOpening", block, path)
            self.assertIn("openingClips", block, path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
