# -*- coding: utf-8 -*-
"""v2.3.55 — 🛠 Typecast API 키 형식 점검 (비ASCII 글자·‘…’ 가린 키 차단).

성재님 2026-12-27 — 집 PC v2.3.54 재제작이 `15:46:39` `성우·BGM 생성 60.0%` 에서 멈춤.
새 lastError/lastLogTail 회수 결과: `Typecast 오류: Typecast 연결 실패: ordinal not in range(256)`
→ 집 PC에 저장된 typecastKey 값에 HTTP 헤더(latin-1)로 못 보내는 글자(한글·‘…’ 등)가 섞여 있었다.

    python -m unittest tests.test_v2355 -v
"""
import importlib.util
import io
import json
import os
import py_compile
import shutil
import sys
import tempfile
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import heartbeat as hb               # noqa: E402
from engine import speech as speech_mod          # noqa: E402
from engine import typecast_tts as tc            # noqa: E402
from engine import updater as updater_mod        # noqa: E402
from engine import util as util_mod              # noqa: E402
from engine import version as version_mod        # noqa: E402

GOOD_KEY = "tc_5feb2085cca1a479e73bac37"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2355", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


class VersionTest(unittest.TestCase):
    def test_version_is_2355_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 55))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_mentions_v2355(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.55 자세히", readme)
        self.assertIn("typecastKeyValid", readme)
        self.assertIn("ordinal not in range(256)", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/typecast_tts.py", "engine/speech.py", "engine/heartbeat.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        tcs = _read("engine/typecast_tts.py")
        for w in ("def key_problem(", "def key_looks_valid(", "KEY_ASCII_RE", "keyValid"):
            self.assertIn(w, tcs, w)
        srv = _read("서버.py")
        for w in ("typecast_mod.key_problem(", "typecastKeyValid"):
            self.assertIn(w, srv, w)
        sp = _read("engine/speech.py")
        self.assertIn("Typecast API 키에 문제가 있습니다", sp)
        hbd = _read("engine/heartbeat.py")
        self.assertIn('"typecastKeyValid"', hbd)


class KeyProblemTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_good_key_has_no_problem(self):
        self.assertEqual(tc.key_problem(GOOD_KEY), "")
        self.assertEqual(tc.key_problem({"typecastKey": GOOD_KEY}), "")
        self.assertTrue(tc.key_looks_valid({"typecastKey": GOOD_KEY}))

    def test_ascii_non_key_chars_are_flagged(self):
        for bad in ("가나다라마바사아자차카타파하", "tc_5feb…ac37",
                    "tc_5feb2085cca1a479e73ba\u2028c37", "  ", "tc_5feb 2085 cca1",
                    "tc_5feb2085\rcca1a479e73bac37"):
            msg = tc.key_problem(bad)
            self.assertTrue(msg, repr(bad))
            self.assertNotIn(bad.strip() or "\u0000", msg.replace("‘…’", ""), "키 값이 메시지에 담기면 안 된다")

    def test_missing_and_good_messages(self):
        self.assertIn("Typecast API 키가 없습니다", tc.key_problem(""))
        msg = tc.key_problem("tc_5feb…ac37")
        self.assertIn("비ASCII", msg)
        self.assertIn("Typecast 키 지우기", msg)
        self.assertIn("‘…’", msg)
        self.assertTrue(tc.key_problem("tc_5feb2085cca1a479e73bac37가").startswith("Typecast API 키에"))
        self.assertFalse(tc.key_looks_valid({"typecastKey": "tc_5feb…ac37"}))
        self.assertFalse(tc.key_looks_valid({}))

    def test_subscription_fails_fast_without_network(self):
        with mock.patch.object(tc, "_open", side_effect=AssertionError("no network")):
            r = tc.subscription(key="tc_5feb…ac37")
        self.assertFalse(r["ok"])
        self.assertIn("비ASCII", r["error"])
        r2 = tc.subscription(key="")
        self.assertFalse(r2["ok"])
        self.assertIn("Typecast API 키가 없습니다", r2["error"])

    def test_synthesize_raises_fatal_typecast_error(self):
        with mock.patch.object(tc, "_open", side_effect=AssertionError("no network")):
            with self.assertRaises(tc.TypecastError) as cm:
                tc.synthesize("안녕하세요", os.path.join(tempfile.gettempdir(), "x_v2355.wav"),
                              settings={"typecastKey": "tc_5feb…ac37"})
        self.assertTrue(cm.exception.fatal)
        self.assertIn("비ASCII", str(cm.exception))

    def test_post_chunk_unicode_error_is_fatal_not_retried(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            raise UnicodeEncodeError("latin-1", "x", 0, 1, "ordinal not in range(256)")

        with self.assertRaises(tc.TypecastError) as cm:
            tc._post_chunk("안녕", "tc_5feb…ac37", tc.DEFAULT_VOICE_ID, "ssfm-v30", opener=opener)
        self.assertTrue(cm.exception.fatal)
        self.assertEqual(len(calls), 1)
        self.assertIn("비ASCII", str(cm.exception))

    def test_status_reports_key_valid(self):
        st = tc.status({"typecastKey": "tc_5feb…ac37"})
        self.assertTrue(st["available"])
        self.assertFalse(st["keyValid"])
        self.assertIn("비ASCII", st["keyProblem"])
        self.assertNotIn("tc_5feb…ac37", json.dumps(st, ensure_ascii=False))
        st2 = tc.status({"typecastKey": GOOD_KEY})
        self.assertTrue(st2["keyValid"])
        self.assertEqual(st2["keyProblem"], "")


class SpeechGuardTest(unittest.TestCase):
    def test_build_narration_stops_with_clear_message_for_bad_key(self):
        td = tempfile.mkdtemp(prefix="hm2355_sp_")
        self.addCleanup(shutil.rmtree, td, True)
        logs = []
        scenes = [{"heading": "a", "text": "첫 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "tc_5feb…ac37"}
        with mock.patch.object(tc, "synthesize", side_effect=AssertionError("no call")), \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")):
            with self.assertRaises(RuntimeError) as cm:
                speech_mod.build_narration(scenes, os.path.join(td, "v1"), settings, log=logs.append)
        self.assertIn("비ASCII", str(cm.exception))
        self.assertTrue(any("⚠ Typecast API 키에 문제가 있습니다" in x for x in logs), logs)


class ServerGuardTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()
        self.addCleanup(hb._reset_for_tests)
        self.td = tempfile.mkdtemp(prefix="hm2355_srv_")
        self.addCleanup(shutil.rmtree, self.td, True)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util_mod.BASE = self.td
        util_mod.OUTPUT_ROOT = os.path.join(self.td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        self.srv = _load_server()
        self.srv.util = util_mod
        self.srv.RUNNING["id"] = None
        self.addCleanup(lambda: self.srv.RUNNING.__setitem__("id", None))

    def test_start_batch_blocks_bad_key_before_start(self):
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["k"], "mode": "health", "voiceEngine": "typecast",
                             "typecastKey": "tc_5feb…ac37"})
        code, out = self.srv.start_auto_batch({"count": 1, "mode": "health", "preset": "curiosity",
                                               "input": "아파트 15층 엘리베이터",
                                               "minutes": 9, "action": "local",
                                               "voiceEngine": "typecast"})
        self.assertEqual(code, 400, out)
        self.assertIn("비ASCII", out.get("error", ""))
        self.assertEqual(len(self.srv.BATCHES), 0)
        self.assertIsNone(self.srv.RUNNING.get("id"))

    def test_hb_snapshot_reports_typecast_key_valid(self):
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["k"], "voiceEngine": "typecast",
                             "typecastKey": "tc_5feb…ac37", "mode": "health"})
        with mock.patch.object(self.srv.remote_mod, "status", return_value={}):
            snap = self.srv._hb_snapshot()
        self.assertIs(snap.get("hasTypecastKey"), True)
        self.assertIs(snap.get("typecastKeyValid"), False)
        st = hb.build_state(snapshot=snap, settings=util_mod.load_settings(),
                            updater={"version": version_mod.VERSION})
        self.assertIs(st["typecastKeyValid"], False)
        self.assertNotIn("tc_5feb…ac37", json.dumps(st, ensure_ascii=False))
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["k"], "voiceEngine": "typecast",
                             "typecastKey": GOOD_KEY, "mode": "health"})
        with mock.patch.object(self.srv.remote_mod, "status", return_value={}):
            snap2 = self.srv._hb_snapshot()
        self.assertIs(snap2.get("typecastKeyValid"), True)
        st2 = hb.build_state(snapshot={}, settings=util_mod.load_settings(),
                             updater={"version": version_mod.VERSION})
        self.assertIs(st2["typecastKeyValid"], True)

    def test_settings_handler_rejects_bad_typecast_key(self):
        src = _read("서버.py")
        i = src.index('if p == "/api/settings":')
        blk = src[i:i + 900]
        self.assertIn("typecast_mod.key_problem(", blk)
        self.assertIn("return self._json({\"ok\": False, \"error\": _kp}, 400)", blk)


class ReportPaidRegressionTest(unittest.TestCase):
    def test_build_report_recovers_paid_fields_when_result_and_qfile_are_zero(self):
        from engine import share as share_mod
        td = tempfile.mkdtemp(prefix="hm2355_rep_")
        self.addCleanup(shutil.rmtree, td, True)
        util_mod.write_json(os.path.join(td, "제작품질.json"),
                            {"paidAiCount": 0, "paidAiUsd": 0.0, "paidAiWon": 0})
        ai_expl = {"paid": True, "engineKey": "nano3", "paidGenerated": 28,
                   "paidUsd": 1.4112, "paidWon": 1988}
        rep = share_mod.build_report(
            result={"title": "t", "mode": "health", "preset": "curiosity",
                    "healthCuts": {"aiExplain": ai_expl}},
            folder=td, settings={}, logs=[])
        self.assertEqual(rep.get("paidAiCount"), 28)
        self.assertAlmostEqual(rep.get("paidAiUsd"), 1.4112)
        self.assertEqual(rep.get("paidAiWon"), 1988)
        # 서버 결과 dict(1700줄 구간)에 paidAi* 가 다시 실리는지 정적 확인
        srv = _read("서버.py")
        i = srv.index('"qualityGate": qgate,\n            # v2.3.54')
        self.assertIn('"paidAiCount": int(job.result.get("paidAiCount") or 0)', srv[i:i + 400])


if __name__ == "__main__":
    unittest.main()
