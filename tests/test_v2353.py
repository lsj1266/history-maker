# -*- coding: utf-8 -*-
"""v2.3.53 — 🛠 성우 Typecast Yongsik 고정 수리 (건강창고·일상·도시 원리가 조용히 Gemini Charon으로 내려가던 버그).

성재님 2026-12-27 — v2.3.52 재제작본(GSgwOKhzxxE)을 보고 "여기 성우톤으로 제작해"
(알고보면 TV 1편 lfRfBEGmkd8 · Typecast Yongsik) → 선택 카드 「성우 Yongsik 고정 버그만 고쳐서 다시 뽑기」.

  · 원인: speech.resolve_engine() 이 voiceEngine=="typecast" 인데 Typecast API 키가 없으면
          아무 로그 없이 "gemini" 를 돌려주던 것 (health/curiosity 가 덮어쓰는 코드는 없음).
  · 수정: 명시적 typecast 는 키가 없어도 다른 성우로 몰래 내리지 않는다 → 안내 로그 + 중단,
          start_auto_batch 는 시작 전에 400 + 안내, 상태 보고에 hasTypecastKey·voiceResolved 를 싣는다.
  · 고정값: Yongsik tc_5feb2085cca1a479e73bac37 · ssfm-v30 · kor · smart · tempo 0.9 · 앞뒤 300자 문맥.

    python -m unittest tests.test_v2353 -v
"""
import importlib.util
import json
import os
import py_compile
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import heartbeat as hb               # noqa: E402
from engine import remote_cmd as rc              # noqa: E402
from engine import speech as speech_mod          # noqa: E402
from engine import typecast_tts as tc            # noqa: E402
from engine import updater as updater_mod        # noqa: E402
from engine import util as util_mod              # noqa: E402
from engine import version as version_mod        # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
CMD_ID = "2026-12-27-remake-pilot1-elevator-v2353"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2353", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


# ---------------------------------------------------------------- ① 버전 · 문서
class VersionTest(unittest.TestCase):
    def test_version_is_2353_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 53))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2353(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.53 자세히", readme)
        self.assertIn("resolve_engine", readme)
        self.assertIn("hasTypecastKey", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/speech.py", "engine/heartbeat.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        sp = _read("engine/speech.py")
        self.assertIn("def typecast_key_missing_message(", sp)
        self.assertIn("Typecast 성우로 설정됐지만 API 키가 없습니다", sp)
        self.assertIn("건강창고 성우: Typecast %s", sp)
        self.assertNotIn("Typecast API 키가 없어 무료 성우로 진행합니다", sp)
        srv = _read("서버.py")
        self.assertIn("speech_mod.typecast_key_missing_message(s)", srv)
        self.assertIn("\"hasTypecastKey\": typecast_mod.available(s)", srv)
        hbd = _read("engine/heartbeat.py")
        self.assertIn("\"hasTypecastKey\"", hbd)
        self.assertIn("\"voiceResolved\"", hbd)


# ---------------------------------------------------------------- ② resolve_engine
class ResolveEngineTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_explicit_typecast_is_never_silently_downgraded(self):
        # 건강창고(health)+curiosity · 0원 고정(freeOnly) · 무료 Gemini 키 있음 이어도 Typecast 를 그대로 고른다
        cases = [
            {"voiceEngine": "typecast"},
            {"voiceEngine": "typecast", "typecastKey": ""},
            {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
             "geminiKeys": ["gk"], "freeOnly": True},
            {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
             "typecastKey": "k", "geminiKeys": ["gk"], "freeOnly": True},
        ]
        for s in cases:
            self.assertEqual(speech_mod.resolve_engine(s), "typecast", s)

    def test_auto_and_gemini_paths_unchanged(self):
        self.assertEqual(speech_mod.resolve_engine({"voiceEngine": "free", "geminiKeys": ["k"]}),
                         "gemini")
        self.assertEqual(speech_mod.resolve_engine({"voiceEngine": "gemini", "geminiKeys": ["k"]}),
                         "gemini")
        self.assertEqual(speech_mod.resolve_engine({"voiceEngine": "free"}), "free")
        # Typecast 키가 있어도 자동 모드는 Typecast 를 고르지 않는다
        self.assertNotEqual(speech_mod.resolve_engine(
            {"voiceEngine": "free", "typecastKey": "k"}), "typecast")

    def test_missing_message_points_to_settings_and_never_leaks_key(self):
        msg = speech_mod.typecast_key_missing_message({"typecastKey": "SECRET_KEY_123456"})
        self.assertIn("Typecast API 키가 저장돼 있지 않습니다", msg)
        self.assertIn("③ 성우 엔진", msg)
        self.assertIn("Typecast API 키", msg)
        self.assertNotIn("SECRET_KEY_123456", msg)


# ---------------------------------------------------------------- ③ health+curiosity 실제 분기
class HealthCuriosityVoicePipelineTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2353_voice_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)
        tc._GATE_UNTIL[0] = 0.0

    def _wav(self, path):
        from tests.test_v2332 import _make_wav
        return _make_wav(path, [("tone", 0.4)])

    def _settings(self, **kw):
        s = {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
             "typecastKey": "k", "geminiKeys": ["gk"], "freeOnly": True,
             "typecastVoiceId": tc.DEFAULT_VOICE_ID, "typecastModel": "ssfm-v30",
             "typecastTempo": 0.9, "typecastEmotion": "smart"}
        s.update(kw)
        return s

    def test_health_curiosity_typecast_calls_yongsik_with_episode_tone(self):
        scenes = [
            {"heading": "a", "text": "아파트 15층 엘리베이터, 케이블 8가닥이 끊어지면 정말 떨어질까요?"},
            {"heading": "b", "text": "조속기가 회전을 감지해 비상정지장치가 가이드 레일을 잡습니다."},
        ]
        calls, logs = [], []

        def fake_synth(text, path, settings=None, **kw):
            calls.append(dict(kw, text=text))
            self._wav(path)
            return path

        g = {"ok": True, "need": 900, "remaining": 199000, "buffer": 500, "cap": 200000}
        with mock.patch.object(tc, "guard_budget", return_value=g) as gb, \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth) as syn, \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini / Charon fallback")):
            res = speech_mod.build_narration(scenes, os.path.join(self.td, "v1"),
                                             self._settings(), log=logs.append)
        # 검수보고 actualVoiceEngine 에 들어가는 값 = engine_name(res["engine"])
        self.assertEqual(res["engine"], "typecast")
        self.assertEqual(speech_mod.engine_name(res.get("engine")), "typecast")
        self.assertEqual(gb.call_count, 1)
        self.assertGreaterEqual(syn.call_count, 2)
        self.assertTrue(calls)
        for c in calls:
            self.assertEqual(c.get("voice"), "tc_5feb2085cca1a479e73bac37")
            self.assertEqual(c.get("model_name"), "ssfm-v30")
            self.assertEqual(c.get("lufs"), -13.0)
            self.assertFalse(c.get("normalize"))
            self.assertLessEqual(len(c.get("previous_text") or ""), 300)
            self.assertLessEqual(len(c.get("next_text") or ""), 300)
        # 앞뒤 문맥이 실제로 전달된다 (첫 문단의 next_text = 다음 문단 앞부분)
        self.assertTrue(any("조속기가 회전을" in (c.get("next_text") or "") for c in calls), calls)
        blob = "\n".join(str(x) for x in logs)
        self.assertIn("성우 엔진: Typecast (Yongsik tc_5feb2085cca1a479e73bac37 · ssfm-v30 · tempo 0.90 · smart prompt",
                      blob)
        self.assertIn("건강창고 성우: Typecast Yongsik", blob)
        self.assertNotIn("건강창고 성우: Charon", blob)
        self.assertNotIn("Gemini 다큐 성우", blob)
        # 실제 요청 본문도 1편 값 그대로 — tempo 0.9 · smart · volume 100 · pitch 0
        p = tc.tts_payload("문장", tc.DEFAULT_VOICE_ID, "ssfm-v30", previous_text="앞", next_text="뒤",
                           tempo_value=tc.tempo(self._settings()),
                           emotion_value=tc.emotion(self._settings()))
        self.assertEqual(p["voice_id"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(p["model"], "ssfm-v30")
        self.assertEqual(p["language"], "kor")
        self.assertEqual(p["prompt"]["emotion_type"], "smart")
        self.assertEqual(p["output"]["audio_tempo"], 0.9)

    def test_missing_key_logs_reason_and_stops_without_gemini(self):
        scenes = [{"heading": "a", "text": "첫 문장입니다. 두 번째 문장입니다."}]
        logs = []
        with mock.patch.object(speech_mod.gemini_tts, "synthesize",
                               side_effect=AssertionError("no gemini fallback")), \
                mock.patch.object(tc, "synthesize",
                                  side_effect=AssertionError("no typecast call without key")):
            with self.assertRaises(RuntimeError) as cm:
                speech_mod.build_narration(scenes, os.path.join(self.td, "v2"),
                                           self._settings(typecastKey=""), log=logs.append)
        self.assertIn("Typecast API 키가 저장돼 있지 않습니다", str(cm.exception))
        self.assertIn("③ 성우 엔진", str(cm.exception))
        blob = "\n".join(str(x) for x in logs)
        self.assertIn("⚠ Typecast 성우로 설정됐지만 API 키가 없습니다", blob)
        self.assertNotIn("Gemini 다큐 성우", blob)
        self.assertFalse(os.path.isdir(os.path.join(self.td, "v2", "audio")))

    def test_env_key_still_works_for_health(self):
        # 설정.json 에 없어도 환경변수 TYPECAST_API_KEY 가 있으면 정상 Typecast 경로
        scenes = [{"heading": "a", "text": "첫 문장입니다."}]
        calls = []

        def fake_synth(text, path, settings=None, **kw):
            calls.append(kw)
            self._wav(path)
            return path

        g = {"ok": True, "need": 600, "remaining": 199000, "buffer": 500, "cap": 200000}
        with mock.patch.dict(os.environ, {"TYPECAST_API_KEY": "env-key"}), \
                mock.patch.object(tc, "guard_budget", return_value=g), \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth), \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")):
            res = speech_mod.build_narration(scenes, os.path.join(self.td, "v3"),
                                             self._settings(typecastKey=""), log=lambda *_: None)
        self.assertEqual(res["engine"], "typecast")
        self.assertTrue(calls)


# ---------------------------------------------------------------- ④ start_auto_batch 사전 확인
class AutoBatchPreflightTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2353_bp_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)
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

    def _body(self, **kw):
        b = {"count": 1, "mode": "health", "preset": "curiosity", "input": TITLE,
             "minutes": 9, "action": "local", "shorts": True, "channelId": "algobomyeon",
             "voiceEngine": "typecast", "typecastVoiceId": tc.DEFAULT_VOICE_ID,
             "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart"}
        b.update(kw)
        return b

    def test_missing_typecast_key_blocks_before_start(self):
        util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "health"})
        code, out = self.srv.start_auto_batch(self._body())
        self.assertEqual(code, 400, out)
        self.assertIn("Typecast API 키가 저장돼 있지 않습니다", out.get("error", ""))
        self.assertIn("③ 성우 엔진", out.get("error", ""))
        # 배치가 만들어지지 않았다
        self.assertEqual(len(self.srv.BATCHES), 0)
        self.assertIsNone(self.srv.RUNNING.get("id"))

    def test_with_key_batch_starts_and_logs_typecast(self):
        util_mod.write_json(util_mod.SETTINGS_PATH, {"geminiKeys": ["k"], "mode": "health",
                                                     "typecastKey": "tc_test_key"})

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                pass

            def start(self):
                return None

        with mock.patch.object(self.srv.threading, "Thread", DummyThread), \
                mock.patch.object(self.srv.topics_mod, "remember_topics", return_value=None), \
                mock.patch.object(self.srv.auto_mod, "history_titles", return_value=[]):
            code, out = self.srv.start_auto_batch(self._body())
        self.assertEqual(code, 200, out)
        batch = self.srv.BATCHES[out["id"]]
        blob = "\n".join(batch.logs)
        self.assertIn("성우 엔진: Typecast (Yongsik tc_5feb2085cca1a479e73bac37 · ssfm-v30 · tempo 0.90 · smart prompt",
                      blob)
        s = util_mod.load_settings()
        self.assertEqual(s.get("voiceEngine"), "typecast")
        self.assertEqual(s.get("typecastTempo"), 0.9)
        self.assertEqual(s.get("typecastEmotion"), "smart")
        self.assertEqual(self.srv.speech_mod.resolve_engine(s), "typecast")


# ---------------------------------------------------------------- ⑤ 상태 보고 진단
class HeartbeatDiagnosticTest(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_state_reports_has_typecast_key_without_value(self):
        st = hb.build_state(snapshot={"hasTypecastKey": True, "voiceEngine": "typecast",
                                      "voiceResolved": "typecast", "keySummary": "무료 Gemini 5개 · Typecast"},
                            settings={"typecastKey": "SECRET_KEY_123456", "voiceEngine": "typecast"},
                            updater={"version": version_mod.VERSION, "upToDate": True})
        self.assertTrue(st["hasTypecastKey"])
        self.assertEqual(st["voiceEngine"], "typecast")
        self.assertEqual(st["voiceResolved"], "typecast")
        self.assertIn("Typecast", st["keySummary"])
        self.assertNotIn("SECRET_KEY_123456", json.dumps(st, ensure_ascii=False))
        st2 = hb.build_state(snapshot={"hasTypecastKey": False, "voiceEngine": "typecast",
                                       "voiceResolved": "typecast", "keySummary": "무료 Gemini 5개"},
                             settings={"typecastKey": "", "voiceEngine": "typecast"},
                             updater={"version": version_mod.VERSION, "upToDate": True})
        self.assertFalse(st2["hasTypecastKey"])

    def test_server_hb_snapshot_collects_voice_diagnostics(self):
        td = tempfile.mkdtemp(prefix="hm2353_hb_")
        self.addCleanup(shutil.rmtree, td, True)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(td, "설정.json")
        util_mod.BASE = td
        util_mod.OUTPUT_ROOT = os.path.join(td, "영상")
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["k"], "voiceEngine": "typecast", "typecastKey": "",
                             "mode": "health", "storyPreset": "curiosity"})
        srv = _load_server()
        srv.util = util_mod
        with mock.patch.object(srv.remote_mod, "status", return_value={}):
            snap = srv._hb_snapshot()
        self.assertIs(snap.get("hasTypecastKey"), False)
        self.assertEqual(snap.get("voiceEngine"), "typecast")
        self.assertEqual(snap.get("voiceResolved"), "typecast")
        self.assertIn("Gemini", snap.get("keySummary") or "")
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["k"], "voiceEngine": "typecast",
                             "typecastKey": "SECRET_KEY_123456", "mode": "health"})
        with mock.patch.object(srv.remote_mod, "status", return_value={}):
            snap2 = srv._hb_snapshot()
        self.assertIs(snap2.get("hasTypecastKey"), True)
        self.assertNotIn("SECRET_KEY_123456", json.dumps(snap2, ensure_ascii=False))


# ---------------------------------------------------------------- ⑥ 원격 명령 스키마
class RemoteCommandTest(unittest.TestCase):
    def test_v2353_remake_command_schema(self):
        raw = {"approved": True, "commands": [{
            "id": CMD_ID, "kind": "auto_batch", "approved": True,
            "channel_id": "algobomyeon", "channelId": "algobomyeon",
            "mode": "health", "preset": "curiosity", "topic": TITLE, "title": TITLE,
            "minutes": 9, "count": 1, "voiceEngine": "typecast",
            "typecastVoiceName": "Yongsik", "typecastVoiceId": tc.DEFAULT_VOICE_ID,
            "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart",
            "publishMode": "youtube_unlisted", "shorts": True, "upload": True,
            "minVersion": "2.3.53"}]}
        cmds = rc.parse_payload(json.dumps(raw, ensure_ascii=False))
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["id"], CMD_ID)
        self.assertEqual(c["voiceEngine"], "typecast")
        self.assertEqual(c["typecastVoiceId"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(c["typecastModel"], "ssfm-v30")
        self.assertEqual(c["typecastTempo"], 0.9)
        self.assertEqual(c["typecastEmotion"], "smart")
        self.assertEqual(c["minVersion"], "2.3.53")
        self.assertEqual(c["action"], "unlisted")
        self.assertFalse(c["oneShot"])
        req = rc.build_request(c)
        self.assertEqual(req["voiceEngine"], "typecast")
        self.assertEqual(req["typecastVoiceId"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(req["typecastTempo"], 0.9)
        self.assertEqual(req["typecastEmotion"], "smart")
        self.assertEqual(req["preset"], "curiosity")
        self.assertEqual(req["mode"], "health")
        self.assertTrue(req.get("upload"))
        self.assertEqual(req.get("action"), "unlisted")
        self.assertTrue(rc.version_ok("2.3.53"))
        self.assertFalse(rc.version_ok("2.3.55"))   # v2.3.54 뒤 버전은 아직 실행하지 않는다


if __name__ == "__main__":
    unittest.main()
