# -*- coding: utf-8 -*-
"""v2.3.18 — 대본 작성 중 `The read operation timed out` 로 한 편이 통째로 끝나던 문제.

성재님 2026-12-17 20:36: `2026-12-17-hm-17`(「인경궁」) 편이 대본 작성 단계에서
13분 24초 만에 `제작 실패 · The read operation timed out` 으로 끝났다.

이 판에서 확인하는 것
 ① 읽기 시간 초과·연결 끊김은 예외로 새어 나가지 않고 '다시 해 볼 수 있는 실패'가 된다
 ② 같은 모델에서 3회 재시도(지수 백오프) → 다음 모델·키 → 모델 목록 한 바퀴 더
 ③ 그래도 안 되면 다른 무료 AI(설정에 열쇠가 있을 때) → 없으면 짧은 분할 호출
 ④ 이미 쓴 설계도·묶음은 폴더에 남겨 다시 시작할 때 그 지점부터 잇는다
 ⑤ 한 편이 멈춰도 자동 제작(배치)이 그 편을 한 번 더 만든다

    python -m unittest tests.test_v2318 -v
"""
import http.client
import importlib.util
import io
import json
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import freellm as freellm_mod   # noqa: E402
from engine import script as script_mod     # noqa: E402

TIMEOUT_MSG = "The read operation timed out"
NET_REPLY = {"_status": 0, "_net": "TimeoutError", "error": {"message": TIMEOUT_MSG}}
INVALID = {"error": {"message": "Request contains an invalid argument."}, "_status": 400}


def ok(text="본문입니다."):
    return {"candidates": [{"content": {"parts": [{"text": text}]},
                            "finishReason": "STOP"}]}


class FakeGemini(script_mod.Gemini):
    """모델 목록·키를 네트워크 없이 고정한 Gemini."""

    def __init__(self, models=("gemini-2.5-flash",), keys=("K1", "K2", "K3")):
        script_mod.Gemini.__init__(self, list(keys), log=lambda *_: None)
        self.fixed = list(models)
        self.logs = []

    def _list_models(self, key):
        return list(self.fixed), {}


class FakeHttp:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, payload=None, timeout=180):
        self.calls.append({"url": url, "timeout": timeout, "payload": payload})
        if not self.replies:
            return {"error": {"message": "no more fake replies"}, "_status": 599}
        return self.replies.pop(0)


class NoSleep:
    """time.sleep 을 기다리지 않고 기록만 한다."""

    def __init__(self):
        self.calls = []

    def __call__(self, sec):
        self.calls.append(sec)


class _Resp:
    def __init__(self, body):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return self._body


class HttpLayerTest(unittest.TestCase):
    """① _http 는 시간 초과·끊김을 예외로 올리지 않는다."""

    def _call_with(self, raiser):
        old = script_mod.urllib.request.urlopen
        script_mod.urllib.request.urlopen = raiser
        try:
            return script_mod._http("https://example.invalid/generateContent", {"a": 1})
        finally:
            script_mod.urllib.request.urlopen = old

    def test_socket_timeout_becomes_net_result(self):
        def boom(req, timeout=None):
            raise socket.timeout(TIMEOUT_MSG)
        d = self._call_with(boom)
        self.assertEqual(d["_status"], 0)
        self.assertTrue(d["_net"])
        self.assertIn("read operation", d["error"]["message"])

    def test_timeout_error_and_incomplete_read(self):
        for exc in (TimeoutError(TIMEOUT_MSG),
                    urllib.error.URLError(TIMEOUT_MSG),
                    http.client.IncompleteRead(b"half")):
            d = self._call_with(lambda req, timeout=None, e=exc: (_ for _ in ()).throw(e))
            self.assertTrue(d.get("_net"), type(exc).__name__)
            self.assertEqual(d["_status"], 0)

    def test_read_timeout_is_longer_and_passed_through(self):
        self.assertEqual(script_mod.READ_TIMEOUT, 240)
        self.assertLess(script_mod.RETRY_TIMEOUT, script_mod.READ_TIMEOUT)
        seen = {}

        def fake(req, timeout=None):
            seen["timeout"] = timeout
            return _Resp(b'{"candidates": []}')

        self._call_with(fake)
        self.assertEqual(seen["timeout"], script_mod.READ_TIMEOUT)

    def test_is_net_error_recognises_the_real_message(self):
        self.assertTrue(script_mod.is_net_error(Exception(TIMEOUT_MSG)))
        self.assertTrue(script_mod.is_net_error(socket.timeout("timed out")))
        self.assertTrue(script_mod.is_net_error(ConnectionResetError("reset")))
        self.assertTrue(script_mod.is_net_error(Exception("connection aborted")))
        self.assertFalse(script_mod.is_net_error(Exception("400 invalid argument")))
        self.assertFalse(script_mod.is_net_error(urllib.error.HTTPError(
            "u", 400, "bad", {}, io.BytesIO(b""))))

    def test_transient_error_covers_timeout_and_quota(self):
        for txt in (TIMEOUT_MSG, "429 quota", "무료 한도", "503 Service Unavailable"):
            self.assertTrue(script_mod.is_transient_error(Exception(txt)), txt)
        self.assertFalse(script_mod.is_transient_error(Exception("400 invalid argument")))


class RetryTest(unittest.TestCase):
    """② 시간 초과는 재시도·모델·키 순환으로 넘어간다."""

    def setUp(self):
        self._old_http = script_mod._http
        self._old_sleep = script_mod.time.sleep

    def tearDown(self):
        script_mod._http = self._old_http
        script_mod.time.sleep = self._old_sleep

    def _run(self, replies, models=("gemini-2.5-flash",), keys=("K1", "K2", "K3"), **kw):
        fake = FakeHttp(replies)
        script_mod._http = fake
        sleep = NoSleep()
        script_mod.time.sleep = sleep
        g = FakeGemini(models, keys=keys)
        out = g.generate("프롬프트", **kw)
        return g, fake, sleep, out

    def test_retries_same_model_after_timeout(self):
        g, fake, sleep, out = self._run([NET_REPLY, ok("이어 쓴 본문")])
        self.assertEqual(out, "이어 쓴 본문")
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(sleep.calls, [script_mod.NET_BACKOFF[0]])

    def test_three_timeouts_then_next_model(self):
        g, fake, sleep, out = self._run([NET_REPLY] * 4 + [ok("다른 모델")],
                                        models=("gemini-2.5-flash", "gemini-2.0-flash"))
        self.assertEqual(out, "다른 모델")
        self.assertEqual(len(fake.calls), 5)
        self.assertIn("gemini-2.5-flash", fake.calls[3]["url"])
        self.assertIn("gemini-2.0-flash", fake.calls[4]["url"])
        self.assertEqual(sleep.calls[:3], list(script_mod.NET_BACKOFF))

    def test_backoff_grows(self):
        self.assertEqual(script_mod.NET_BACKOFF, (3.0, 7.0, 15.0))
        self.assertEqual(script_mod.NET_RETRY, 3)

    def test_keys_rotate_while_retrying(self):
        g, fake, sleep, out = self._run([NET_REPLY] * 3 + [ok("키가 바뀐 응답")],
                                        keys=("K1", "K2", "K3"))
        self.assertEqual(out, "키가 바뀐 응답")
        keys = [c["url"].split("key=")[1] for c in fake.calls]
        self.assertEqual(len(set(keys)), 3)

    def test_all_models_timeout_goes_round_again_then_korean_error(self):
        g, fake, sleep, _ = None, FakeHttp([NET_REPLY] * 40), NoSleep(), None
        script_mod._http = fake
        script_mod.time.sleep = sleep
        g = FakeGemini(("gemini-2.5-flash",))
        with self.assertRaises(script_mod.GeminiError) as cm:
            g.generate("프롬프트")
        msg = str(cm.exception)
        self.assertIn("시간 초과", msg)
        self.assertIn("이어 씁니다", msg)
        # 모델 목록을 한 바퀴 더 돌았다 (NET_ROUNDS)
        self.assertGreaterEqual(len(fake.calls), script_mod.NET_RETRY * script_mod.NET_ROUNDS)

    def test_400_still_raises_friendly_error_without_retry_sleep(self):
        g = FakeGemini(("gemini-2.0-flash",))
        script_mod._http = FakeHttp([INVALID] * 9)
        script_mod.time.sleep = NoSleep()
        with self.assertRaises(script_mod.GeminiError) as cm:
            g.generate("프롬프트")
        self.assertIn("invalid argument", str(cm.exception))
        self.assertIn("잠시 뒤 다시 시도", str(cm.exception))

    def test_call_budget_stops_endless_waiting(self):
        """10분을 넘기면 같은 요청을 붙잡고 있지 않고 짧은 분할 쪽으로 넘긴다."""
        old_budget = script_mod.CALL_BUDGET
        script_mod.CALL_BUDGET = 0
        try:
            script_mod._http = FakeHttp([NET_REPLY] * 20)
            script_mod.time.sleep = NoSleep()
            g = FakeGemini(("gemini-2.5-flash", "gemini-2.0-flash"))
            with self.assertRaises(script_mod.GeminiError) as cm:
                g.generate("프롬프트")
        finally:
            script_mod.CALL_BUDGET = old_budget
        self.assertIn("시간 초과", str(cm.exception))


class FallbackEngineTest(unittest.TestCase):
    """③ Gemini가 계속 늦으면 다른 무료 AI → 없으면 짧은 분할."""

    def setUp(self):
        self._old_http = script_mod._http
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod._http = self._old_http
        script_mod.time.sleep = self._old_sleep

    def test_uses_other_free_engine_when_gemini_keeps_timing_out(self):
        script_mod._http = FakeHttp([NET_REPLY] * 40)
        g = FakeGemini(("gemini-2.5-flash",))
        asked = []

        class Alt:
            label = "테스트 AI"

            def generate(self, prompt, max_tokens=3000, temperature=0.9):
                asked.append(prompt)
                return "다른 AI가 쓴 본문입니다."

        g._fallback_engine = lambda: Alt()
        out = g.generate("프롬프트")
        self.assertEqual(out, "다른 AI가 쓴 본문입니다.")
        self.assertTrue(asked)

    def test_fallback_gets_json_instruction(self):
        script_mod._http = FakeHttp([NET_REPLY] * 40)
        g = FakeGemini(("gemini-2.5-flash",))
        seen = []

        class Alt:
            label = "테스트 AI"

            def generate(self, prompt, max_tokens=3000, temperature=0.9):
                seen.append(prompt)
                return '{"ok": true}'

        g._fallback_engine = lambda: Alt()
        self.assertEqual(g.generate("프롬프트", json_mode=True), '{"ok": true}')
        self.assertIn("순수 JSON", seen[0])

    def test_vision_parts_are_not_sent_to_other_engine(self):
        script_mod._http = FakeHttp([NET_REPLY] * 40)
        g = FakeGemini(("gemini-2.5-flash",))
        called = []
        g._fallback_engine = lambda: type("Alt", (), {
            "label": "테스트 AI",
            "generate": lambda self, p, **k: called.append(p) or "x"})()
        with self.assertRaises(script_mod.GeminiError):
            g.generate_with_images("캡처를 읽어라", [{"mime": "image/png", "b64": "QUJD"}])
        self.assertEqual(called, [])

    def test_fallback_is_none_without_settings(self):
        self.assertIsNone(freellm_mod.from_settings({}, log=lambda *_: None))
        self.assertIsNone(freellm_mod.from_settings(
            {"freeLlmUrl": "http://insecure.local/v1", "freeLlmModel": "m"},
            log=lambda *_: None))

    def test_other_engine_reads_openai_reply(self):
        client = freellm_mod.OpenAICompat("https://api.example.com/v1", api_key="k",
                                          model="m", log=lambda *_: None)
        bodies = []

        def fake_post(url, payload, headers, timeout=180):
            bodies.append((url, payload, headers))
            return {"choices": [{"message": {"content": " 받은 글 "}}]}

        old = freellm_mod._post
        freellm_mod._post = fake_post
        try:
            out = client.generate("프롬프트", max_tokens=100)
        finally:
            freellm_mod._post = old
        self.assertEqual(out, "받은 글")
        self.assertTrue(bodies[0][0].endswith("/chat/completions"))
        self.assertEqual(bodies[0][2]["Authorization"], "Bearer k")


def make_plan(n, title="인경궁"):
    return {"title": title, "hook": "광해군이 세운 궁궐",
            "category": "korea_history", "mode": "history", "preset": "",
            "scenes": [{"no": i + 1, "heading": "장면 %d" % (i + 1),
                        "keyword_ko": "인경궁", "keyword_en": "Ingyeonggung",
                        "imagePromptEn": "a palace hall", "shot": "wide"} for i in range(n)]}


class SceneWriter:
    """장면 수에 맞춰 대본 형식으로 답하는 대역. 지정한 묶음은 시간 초과를 낸다."""

    def __init__(self, fail_chunks=(), fail_all=False):
        self.prompts = []
        self.fail_chunks = set(fail_chunks)
        self.fail_all = fail_all

    @staticmethod
    def _scene_count(prompt):
        body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
        return len(re.findall(r"^\s*\d+\.\s", body, re.M)) or 1

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        if self.fail_all:
            raise TimeoutError(TIMEOUT_MSG)
        if "[이번에 쓸 장면]" in prompt:
            n = self._scene_count(prompt)
            if n > 1 and any("%d. " % (c + 1) in prompt.split("[이번에 쓸 장면]")[1][:60]
                             for c in self.fail_chunks):
                raise TimeoutError(TIMEOUT_MSG)
            out = []
            for i in range(n):
                out.append("[장면: 장면 %d | scene %d]\n그날 밤 성문은 조용했습니다. "
                           "안쪽에서 등불 하나가 꺼졌죠. 바람이 차가웠습니다." % (i + 1, i + 1))
            return "\n\n".join(out)
        return "[장면: 장면 | scene]\n그날 밤 성문은 조용했습니다. 바람이 차가웠습니다."


class SplitOnTimeoutTest(unittest.TestCase):
    """③ 묶음이 늦으면 장면 하나씩 짧게 나눠 받는다."""

    @staticmethod
    def _chunk_calls(g):
        """묶음·장면 집필 요청만 — v2.3.22 대사 보강 요청(DIALOGUE_MARK)은 빼고 센다."""
        return [p for p in g.prompts if script_mod.DIALOGUE_MARK not in p]

    def setUp(self):
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod.time.sleep = self._old_sleep

    def test_chunk_timeout_falls_back_to_single_scene_calls(self):
        g = SceneWriter(fail_chunks=(0,))
        scenes = script_mod.write_scenes(g, make_plan(6), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(len(scenes), 6)
        for s in scenes:
            self.assertGreaterEqual(len(s["text"]), script_mod.MIN_SCENE_CHARS)
        # 묶음이 두 번 늦은 뒤 장면 6개를 하나씩 따로 받았다(같은 묶음을 또 붙잡지 않는다)
        calls = self._chunk_calls(g)
        self.assertEqual(len(calls), 2 + 6)
        self.assertEqual(sum(1 for p in calls if "장면 1개" in p), 6)

    def test_gemini_timeout_splits_without_reasking_same_chunk(self):
        """모든 재시도를 다 쓴 GeminiTimeout 이면 같은 묶음을 또 붙잡지 않고 바로 나눈다."""
        class Dead:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                raise script_mod.GeminiTimeout("시간 초과가 계속됩니다")

        g = Dead()
        scenes = script_mod.write_scenes(g, make_plan(4), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(scenes, [])
        self.assertEqual(sum(1 for p in g.prompts if "장면 4개" in p), 1)

    def test_single_scene_failure_is_left_out_not_fatal(self):
        class Bad(SceneWriter):
            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                raise TimeoutError(TIMEOUT_MSG)

        g = Bad()
        scenes = script_mod.write_scenes(g, make_plan(4), "자료", 5, 60, log=lambda *_: None)
        self.assertEqual(scenes, [])      # 한 장면도 못 썼지만 예외로 죽지는 않는다


class ResumeTest(unittest.TestCase):
    """④ 이미 쓴 묶음은 폴더에 남겨 다시 시작할 때 잇는다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2318_")
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod.time.sleep = self._old_sleep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_progress_file_keeps_finished_chunks(self):
        plan = make_plan(12)
        g1 = SceneWriter()
        first = script_mod.write_scenes(g1, plan, "자료", 5, 60, log=lambda *_: None,
                                        folder=self.tmp)
        self.assertEqual(len(first), 12)
        path = os.path.join(self.tmp, script_mod.PROGRESS_FILE)
        self.assertTrue(os.path.isfile(path))
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertEqual(sorted(saved["chunks"]), ["0", "1"])

        # 두 번째 실행 — 같은 설계도면 묶음을 다시 받지 않는다
        g2 = SceneWriter()
        again = script_mod.write_scenes(g2, plan, "자료", 5, 60, log=lambda *_: None,
                                        folder=self.tmp)
        self.assertEqual([p for p in g2.prompts if script_mod.DIALOGUE_MARK not in p], [])
        self.assertEqual(len(again), 12)
        self.assertEqual([x["text"] for x in again], [x["text"] for x in first])

    def test_second_run_resumes_from_middle(self):
        plan = make_plan(12)

        class Half(SceneWriter):
            """첫 묶음만 쓰고, 그 뒤로는 계속 시간 초과 — 실제 실패와 같은 모양."""

            def __init__(self):
                SceneWriter.__init__(self)
                self.first_done = False

            def generate(self, prompt, **kw):
                if not self.first_done:
                    out = SceneWriter.generate(self, prompt, **kw)
                    self.first_done = True
                    return out
                self.prompts.append(prompt)
                raise TimeoutError(TIMEOUT_MSG)

        first = script_mod.write_scenes(Half(), plan, "자료", 5, 60, log=lambda *_: None,
                                        folder=self.tmp)
        self.assertEqual(len(first), 6)

        g2 = SceneWriter()
        again = script_mod.write_scenes(g2, plan, "자료", 5, 60, log=lambda *_: None,
                                        folder=self.tmp)
        self.assertEqual(len(again), 12)
        # 첫 묶음(장면 1~6)은 다시 요청하지 않고, 둘째 묶음만 받았다
        calls = [p for p in g2.prompts if script_mod.DIALOGUE_MARK not in p]
        self.assertEqual(len(calls), 1)
        self.assertIn("7. 장면 7", calls[0])
        self.assertEqual(again[0]["text"], first[0]["text"])

    def test_progress_is_dropped_when_plan_changes(self):
        plan = make_plan(6)
        script_mod.write_scenes(SceneWriter(), plan, "자료", 5, 60, log=lambda *_: None,
                                folder=self.tmp)
        other = make_plan(6, title="다른 편")
        g2 = SceneWriter()
        again = script_mod.write_scenes(g2, other, "자료", 5, 60, log=lambda *_: None,
                                        folder=self.tmp)
        self.assertEqual(len(again), 6)
        self.assertEqual(len([p for p in g2.prompts if script_mod.DIALOGUE_MARK not in p]), 1)
        # 다른 편이므로 새로 쓴다


class PlanCacheTest(unittest.TestCase):
    """④ 설계도도 폴더에 남겨 다시 받지 않는다."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2318p_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _reply(self, n=4):
        return json.dumps({"title": "인경궁", "hook": "훅",
                           "scenes": [{"heading": "장면 %d" % i, "keyword_ko": "인경궁",
                                       "keyword_en": "Ingyeonggung", "shot": "wide",
                                       "imagePromptEn": "hall"} for i in range(1, n + 1)]},
                          ensure_ascii=False)

    def test_plan_is_reused_after_timeout(self):
        g1 = SceneWriter()
        g1.generate = lambda prompt, **kw: (g1.prompts.append(prompt) or self._reply(4))
        first = script_mod.plan_scenes(g1, "자료", "인경궁", 5, 4, log=lambda *_: None,
                                       folder=self.tmp)
        self.assertEqual(len(first["scenes"]), 4)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, script_mod.PLAN_FILE)))

        class Dead:
            def generate(self, prompt, **kw):
                raise TimeoutError(TIMEOUT_MSG)

        again = script_mod.plan_scenes(Dead(), "자료", "인경궁", 5, 4, log=lambda *_: None,
                                       folder=self.tmp)
        self.assertEqual([s["heading"] for s in again["scenes"]],
                         [s["heading"] for s in first["scenes"]])

    def test_other_topic_does_not_reuse_plan(self):
        g1 = SceneWriter()
        g1.generate = lambda prompt, **kw: (g1.prompts.append(prompt) or self._reply(4))
        script_mod.plan_scenes(g1, "자료", "인경궁", 5, 4, log=lambda *_: None, folder=self.tmp)

        class Dead:
            def generate(self, prompt, **kw):
                raise TimeoutError(TIMEOUT_MSG)

        with self.assertRaises(Exception):
            script_mod.plan_scenes(Dead(), "자료", "경복궁", 5, 4, log=lambda *_: None,
                                   folder=self.tmp)


class PlanLinesRetryTest(unittest.TestCase):
    """줄글 설계도도 시간 초과면 한 번 더 받는다."""

    def setUp(self):
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod.time.sleep = self._old_sleep

    def test_plan_from_lines_safe_retries_once(self):
        class Flaky:
            def __init__(self):
                self.calls = 0

            def generate(self, prompt, **kw):
                self.calls += 1
                if self.calls == 1:
                    raise TimeoutError(TIMEOUT_MSG)
                return "1. 성문 | 인경궁 | palace gate\n2. 불길 | 인경궁 | fire"

        g = Flaky()
        out = script_mod._plan_from_lines_safe(g, "자료", "인경궁", 5, 2, log=lambda *_: None)
        self.assertEqual(len(out["scenes"]), 2)
        self.assertEqual(g.calls, 2)


class PipelineTimeoutTest(unittest.TestCase):
    """실제 파이프라인 — 설계도 요청이 시간 초과여도 대본 단계를 끝낸다."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("srv2318p", os.path.join(ROOT, "서버.py"))
        cls.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.srv)

    def setUp(self):
        self.srv = PipelineTimeoutTest.srv
        self.tmp = tempfile.mkdtemp(prefix="hm2318pipe_")
        self._gm = self.srv.script_mod.Gemini
        self._cl = self.srv.collect_for_job
        self._img = self.srv.img_mod.build_image_plan
        self._root = self.srv.util.OUTPUT_ROOT
        self._ls = self.srv.util.load_settings
        self._sleep = self.srv.script_mod.time.sleep
        self.srv.script_mod.time.sleep = lambda *_: None
        self.calls = {"n": 0}
        outer = self

        class TimeoutThenOk:
            """첫 두 번은 실제 사고와 같은 시간 초과, 그 뒤에는 정상 설계도·대본."""

            def __init__(self, keys, log=print):
                pass

            def generate(self, prompt, **kw):
                outer.calls["n"] += 1
                if outer.calls["n"] <= 2:
                    raise TimeoutError(TIMEOUT_MSG)
                if "설계도" in prompt:
                    n = 2
                    body = prompt.split("장면")[0]
                    m = re.search(r"(\d+)\s*개", prompt)
                    if m:
                        n = int(m.group(1)) if int(m.group(1)) < 40 else 5
                    scenes = [{"heading": "장면 %d" % (i + 1), "keyword_ko": "인경궁",
                               "keyword_en": "palace %d" % (i + 1), "shot": "wide",
                               "imagePromptEn": "palace hall %d" % (i + 1)} for i in range(n)]
                    return json.dumps({"title": "인경궁", "hook": "광해군이 세운 궁궐",
                                       "scenes": scenes}, ensure_ascii=False)
                blocks = []
                for i in range(30):
                    blocks.append("[장면: 장면 %d | palace]\n밤이 깊었습니다. 성 안이 조용했습니다. "
                                  "등불 하나가 바람에 흔들렸습니다. 그리고 새벽 세 시, 성문이 열렸습니다."
                                  % (i + 1))
                return "\n\n".join(blocks)

        self.srv.script_mod.Gemini = TimeoutThenOk
        self.srv.collect_for_job = lambda *a, **k: {
            "title": "인경궁", "ko": "인경궁은 광해군이 세운 궁궐이다.", "en": "",
            "pages": [{"site": "위키백과", "title": "인경궁", "url": "https://ko.wikipedia.org/x"}],
            "image_queries": ["인경궁"]}

        def stop(*a, **k):
            raise RuntimeError("STOP-AFTER-SCRIPT")

        self.srv.img_mod.build_image_plan = stop
        self.srv.util.OUTPUT_ROOT = self.tmp
        self.srv.util.load_settings = lambda: {"geminiKeys": ["k"], "sceneSec": 12,
                                               "imageEngine": "free", "veoOpening": False,
                                               "bgmVolume": 0.11, "autoUpdate": False,
                                               "remoteCmd": False}

    def tearDown(self):
        s = self.srv
        s.script_mod.Gemini = self._gm
        s.collect_for_job = self._cl
        s.img_mod.build_image_plan = self._img
        s.util.OUTPUT_ROOT = self._root
        s.util.load_settings = self._ls
        s.script_mod.time.sleep = self._sleep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_script_stage_survives_a_timeout(self):
        job = self.srv.Job("인경궁", 5)
        job.base = {"shorts": False, "sceneSec": 12, "keywords": []}
        self.srv.run_pipeline(job)
        # 대본 단계를 지나 그림 단계에서만 멈췄다 = 시간 초과로 편이 죽지 않았다
        self.assertIn("STOP-AFTER-SCRIPT", job.error)
        self.assertGreaterEqual(self.calls["n"], 3)
        self.assertTrue(os.path.isfile(os.path.join(job.folder, "대본.md")))
        self.assertTrue(os.path.isfile(os.path.join(job.folder, script_mod.PLAN_FILE)))
        self.assertTrue(os.path.isfile(os.path.join(job.folder, script_mod.PROGRESS_FILE)))


class BatchRetryTest(unittest.TestCase):
    """⑤ 한 편이 시간 초과로 멈춰도 자동 제작이 그 편을 한 번 더 만든다."""

    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("srv2318", os.path.join(ROOT, "서버.py"))
        cls.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.srv)

    def setUp(self):
        self.srv = BatchRetryTest.srv
        self._old = (self.srv.Job, self.srv.run_pipeline, self.srv.time.sleep)
        self._old_share = self.srv._share_later
        self._old_add = self.srv.auto_mod.add_history
        self.srv.time.sleep = lambda *_: None
        self.srv._share_later = lambda *a, **k: None
        self.srv.auto_mod.add_history = lambda *a, **k: {}

    def tearDown(self):
        (self.srv.Job, self.srv.run_pipeline, self.srv.time.sleep) = self._old
        self.srv._share_later = self._old_share
        self.srv.auto_mod.add_history = self._old_add

    def _fake_job(self):
        srv = self.srv
        counter = {"n": 0}

        class FakeJob:
            def __init__(self, topic, minutes, folder=None, base=None):
                counter["n"] += 1
                self.id = "job%d" % counter["n"]
                self.input = topic
                self.minutes = minutes
                self.folder = folder or "/tmp/hm2318/job%d" % counter["n"]
                self.base = base or {}
                self.status = "running"
                self.result = {}
                self.logs = []
                self.message = ""
                self.error = ""
                self.stop = threading.Event()

            def log(self, msg):
                self.logs.append(msg)

        return FakeJob

    def _batch(self):
        b = self.srv.BatchJob([{"title": "인경궁", "hook": "", "keys": []}], 5, {},
                              {"action": "local", "slots": [""]})
        return b

    def test_transient_failure_retries_the_episode(self):
        self.srv.Job = self._fake_job()
        calls = {"n": 0}

        def pipeline(job):
            calls["n"] += 1
            if calls["n"] == 1:
                job.status = "error"
                job.error = TIMEOUT_MSG
                job.folder = "/tmp/hm2318/job1"     # 이어 쓸 폴더를 남긴다
            else:
                job.status = "done"
                job.result = {"title": "인경궁"}

        self.srv.run_pipeline = pipeline
        b = self._batch()
        self.srv.run_batch(b)
        self.assertEqual(calls["n"], 2)
        self.assertEqual(b.episodes[0]["status"], "done")
        self.assertEqual(b.episodes[0].get("retried"), 1)

    def test_hard_failure_is_not_retried(self):
        self.srv.Job = self._fake_job()
        calls = {"n": 0}

        def pipeline(job):
            calls["n"] += 1
            job.status = "error"
            job.error = "대본이 완성되지 않아 그림·렌더로 넘어가지 않고 멈췄습니다"

        self.srv.run_pipeline = pipeline
        b = self._batch()
        self.srv.run_batch(b)
        self.assertEqual(calls["n"], 1)
        self.assertEqual(b.episodes[0]["status"], "error")


class VersionTest(unittest.TestCase):
    def test_version_files_agree_and_have_hash(self):
        from engine import version as version_mod
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)

    def test_settings_hold_other_free_engine_slots(self):
        from engine import util
        for key in ("freeLlmUrl", "freeLlmKey", "freeLlmModel"):
            self.assertIn(key, util.DEFAULT_SETTINGS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
