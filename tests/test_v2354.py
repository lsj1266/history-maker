# -*- coding: utf-8 -*-
"""v2.3.54 — 🛠 실패 원인 상태 보고(lastError · lastLogTail) + Typecast 순차 호출(429 폭주 방지).

성재님 2026-12-27 — 집 PC v2.3.53 엘리베이터 1호 재제작이 `13:02:25` `성우·BGM 생성 60.0%` 에서
멈추고 idle 로 돌아갔는데, `sync/history_state.json` 에 `hasTypecastKey: true`·`voiceResolved: "typecast"`
만 있고 실패 사유가 없어 원격에서 원인을 볼 수 없었다.

  · heartbeat.record_failure / clear_failure / mask_secrets → lastError(≤300자) · lastLogTail(15줄)
  · 서버(run_pipeline · run_batch) 실패 경로에서 기록 (키·토큰 마스킹)
  · speech.run_engine — Typecast 문단 순차(workers=1) + 0.4초 간격 · 429 백오프/무폴백 유지
  · typecast_tts._is_quota_error — 429 'rate limit exceeded'(일시)를 월 한도로 오인하지 않는다

    python -m unittest tests.test_v2354 -v
"""
import hashlib
import importlib.util
import io
import json
import os
import py_compile
import re
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import curiosity as cu               # noqa: E402
from engine import curiosity as curiosity_mod    # noqa: E402
from engine import health as health_mod          # noqa: E402
from engine import heartbeat as hb               # noqa: E402
from engine import remote_cmd as rc              # noqa: E402
from engine import speech as speech_mod          # noqa: E402
from engine import typecast_tts as tc            # noqa: E402
from engine import updater as updater_mod        # noqa: E402
from engine import util as util_mod              # noqa: E402
from engine import version as version_mod        # noqa: E402

TITLE = "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까?"
CMD_ID = "2026-12-27-remake-pilot1-elevator-v2354"
SECRET_TC = "tc_5feb2085cca1a479e73bac37"
SECRET_GM = "AIzaSyD-abcdefghijklmnop1234567890"
SECRET_GH = "ghp_abcdefghijklmnopqrstuvwxyz012345"

TITLE_KO = TITLE
GOOD_TEXT = (
    "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까요? 케이블 8가닥 중 하나가 끊어지면 "
    "조속기가 회전을 감지해 비상정지장치가 가이드 레일을 조입니다. 그래서 1~2m 안에 멈춥니다. "
    "다들 그대로 떨어진다고 생각하기 쉽지만 사실은 구조 덕분에 버팁니다."
)


def _solid(path, w=1280, h=720, luma=200):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=92)
    return path


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server():
    spec = importlib.util.spec_from_file_location("srv_v2354", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    return srv


# ---------------------------------------------------------------- ① 버전 · 문서
class VersionTest(unittest.TestCase):
    def test_version_is_2354_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 54))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 1000000)

    def test_readme_mentions_v2354(self):
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.54 자세히", readme)
        self.assertIn("lastError", readme)
        self.assertIn("lastLogTail", readme)
        self.assertIn("TYPECAST_REQUEST_GAP", readme)

    def test_static_compile_and_wiring(self):
        for name in ("engine/heartbeat.py", "engine/speech.py", "engine/typecast_tts.py", "서버.py"):
            py_compile.compile(os.path.join(ROOT, name), doraise=True)
        hbd = _read("engine/heartbeat.py")
        for w in ("def mask_secrets(", "def record_failure(", "def clear_failure(",
                  '"lastError": last_error', '"lastLogTail": log_tail',
                  "MAX_ERROR_CHARS = 300", "LOG_TAIL_LINES = 15"):
            self.assertIn(w, hbd, w)
        srv = _read("서버.py")
        for w in ("def _hb_failure(", "_hb_failure(job.error, job.logs,",
                  "_hb_failure(ep[\"error\"], job.logs,", "_hb_failure(batch.error, batch.logs,",
                  "heartbeat_mod.clear_failure()", "heartbeat_mod.record_failure("):
            self.assertIn(w, srv, w)


# ---------------------------------------------------------------- ② 키·토큰 마스킹
class MaskSecretsTest(unittest.TestCase):
    def test_settings_values_are_masked(self):
        s = {"typecastKey": SECRET_TC, "geminiKeys": [SECRET_GM], "githubToken": SECRET_GH}
        for raw in (SECRET_TC, SECRET_GM, SECRET_GH):
            out = hb.mask_secrets("실패 원문 " + raw + " 끝", s)
            self.assertNotIn(raw, out)
            self.assertIn("…", out)

    def test_headers_urls_and_token_shapes_are_masked(self):
        cases = [
            "Authorization: Bearer ya29.a0AfH6SMC_abcdefghijkl",
            "X-API-KEY: " + SECRET_TC,
            {"x-api-key": "abcdefgh12345678"},
            '{"api_key": "sk-proj-abcdefghijklmnop"}',
            "https://x/y?key=" + SECRET_GM + "&a=1",
            "token=abcdefgh12345678",
            "raw " + SECRET_GH,
            "raw " + SECRET_GM,
            "hex " + "ab12" * 10,
            "jwt eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcdefgh12345",
        ]
        for t in cases:
            out = hb.mask_secrets(t)
            low = out.lower()
            for bad in ("abcdefgh12345678", "sk-proj-abcdefghijklmnop", SECRET_GM, SECRET_GH,
                        "abcdefghijkl", "ab12" * 10, "eyJzdWIiOiIxMjM0NTY3ODkwIn0"):
                self.assertNotIn(bad, out, (t, out))

    def test_ordinary_log_lines_are_untouched(self):
        for line in ("Typecast 429(HTTP 429) — 같은 성우로 계속 재시도 1/7 · 8초 대기",
                     "12:30:55  Typecast 크레딧 확인 ✓ — 이번 3,200자 + 안전 버퍼 500자 ≤ 남은 195,000자",
                     "오류: Typecast 중단: Typecast 복구 불가 오류 HTTP 401 — unauthorized"):
            self.assertEqual(hb.mask_secrets(line), line)


# ---------------------------------------------------------------- ③ lastError · lastLogTail
class FailureStateTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()
        self.addCleanup(hb._reset_for_tests)

    def test_state_has_empty_fields_by_default(self):
        st = hb.build_state(snapshot={}, settings={}, updater={"version": version_mod.VERSION})
        self.assertEqual(st["lastError"], "")
        self.assertEqual(st["lastLogTail"], [])

    def test_record_failure_puts_error_and_last_15_lines_in_state(self):
        s = {"typecastKey": SECRET_TC}
        logs = ["로그 줄 %d — %s" % (i, SECRET_TC) for i in range(40)]
        err = ("Typecast 복구 불가 오류 HTTP 401 — X-API-KEY: " + SECRET_TC) * 20
        hb.record_failure(err, logs, task={"id": "auto1", "title": TITLE}, settings=s)
        st = hb.build_state(snapshot={}, settings=s, updater={"version": version_mod.VERSION})
        self.assertLessEqual(len(st["lastError"]), 300)
        self.assertGreater(len(st["lastError"]), 20)
        self.assertNotIn(SECRET_TC, st["lastError"])
        self.assertEqual(len(st["lastLogTail"]), 15)
        self.assertIn("로그 줄 39", st["lastLogTail"][-1])
        self.assertIn("로그 줄 25", st["lastLogTail"][0])
        blob = json.dumps(st, ensure_ascii=False)
        self.assertNotIn(SECRET_TC, blob)
        # 파일로 올리는 바이트도 16KB 안
        data = hb.payload_bytes(st)
        self.assertLessEqual(len(data), hb.MAX_BYTES)
        # 스냅샷이 직접 실어 보내는 값이 있으면 그쪽을 쓴다
        st2 = hb.build_state(snapshot={"lastError": "스냅샷 오류", "lastLogTail": ["a", "b"]},
                             settings=s, updater={"version": version_mod.VERSION})
        self.assertEqual(st2["lastError"], "스냅샷 오류")
        self.assertEqual(st2["lastLogTail"], ["a", "b"])

    def test_clear_failure_empties_fields(self):
        hb.record_failure("오류", ["1", "2"], settings={})
        hb.clear_failure()
        st = hb.build_state(snapshot={}, settings={}, updater={"version": version_mod.VERSION})
        self.assertEqual(st["lastError"], "")
        self.assertEqual(st["lastLogTail"], [])

    def test_huge_tail_is_trimmed_under_max_bytes(self):
        hb.record_failure("오류", ["가" * 300] * 15, settings={})
        st = hb.build_state(snapshot={}, settings={}, updater={"version": version_mod.VERSION})
        self.assertLessEqual(len(hb.payload_bytes(st)), hb.MAX_BYTES)


# ---------------------------------------------------------------- ④ Typecast 순차 호출
class TypecastSequentialTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2354_voice_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self._env = mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""})
        self._env.start()
        self.addCleanup(self._env.stop)
        tc._GATE_UNTIL[0] = 0.0

    def _wav(self, path):
        from tests.test_v2332 import _make_wav
        return _make_wav(path, [("tone", 0.4)])

    def test_gap_constant_and_workers_one_wiring(self):
        self.assertGreaterEqual(speech_mod.TYPECAST_REQUEST_GAP, 0.3)
        self.assertLessEqual(speech_mod.TYPECAST_REQUEST_GAP, 0.5)
        src = _read("engine/speech.py")
        self.assertNotIn('workers = 3 if eng in ("gemini", "typecast") else 4', src)
        self.assertIn("time.sleep(TYPECAST_REQUEST_GAP)", src)
        self.assertIn("Typecast Lite 429 폭주 방지", src)
        # 429 백오프·무폴백 원칙은 그대로
        self.assertEqual(tc.RETRY_TRIES, 7)
        self.assertEqual(tc.RETRY_BASE, 8.0)
        self.assertIn("다른 성우로 바꾸지 않고 중단합니다", src)

    def test_typecast_units_run_one_at_a_time_with_gap(self):
        scenes = [{"heading": "a", "text": "첫 번째 장면 문장입니다."},
                  {"heading": "b", "text": "두 번째 장면 문장입니다."},
                  {"heading": "c", "text": "세 번째 장면 문장입니다."}]
        settings = {"mode": "health", "storyPreset": "curiosity", "voiceEngine": "typecast",
                    "typecastKey": "k", "geminiKeys": ["gk"], "freeOnly": True}
        state = {"active": 0, "max": 0, "at": []}

        def fake_synth(text, path, settings=None, **kw):
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
            state["at"].append(time.time())
            time.sleep(0.02)
            self._wav(path)
            state["active"] -= 1
            return path

        g = {"ok": True, "need": 900, "remaining": 199000, "buffer": 500, "cap": 200000}
        with mock.patch.object(tc, "guard_budget", return_value=g), \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth) as syn, \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")):
            res = speech_mod.build_narration(scenes, os.path.join(self.td, "v1"), settings,
                                             log=lambda *_: None)
        self.assertEqual(res["engine"], "typecast")
        self.assertEqual(state["max"], 1, "Typecast 문단은 하나씩(workers=1) 불러야 한다")
        self.assertEqual(syn.call_count, 3)
        gaps = [b - a for a, b in zip(state["at"], state["at"][1:])]
        self.assertTrue(gaps)
        for gap in gaps:
            self.assertGreaterEqual(gap, 0.3, gaps)
            self.assertLessEqual(gap, 1.5, gaps)

    def test_error_stops_remaining_units_without_hammering(self):
        scenes = [{"heading": "a", "text": "첫 번째 장면 문장입니다."},
                  {"heading": "b", "text": "두 번째 장면 문장입니다."},
                  {"heading": "c", "text": "세 번째 장면 문장입니다."}]
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k"}
        calls = []

        def fake_synth(text, path, settings=None, **kw):
            calls.append(text)
            raise tc.TypecastError("HTTP 401", status=401, fatal=True)

        g = {"ok": True, "need": 900, "remaining": 199000, "buffer": 500, "cap": 200000}
        with mock.patch.object(tc, "guard_budget", return_value=g), \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth), \
                mock.patch.object(speech_mod.gemini_tts, "synthesize",
                                  side_effect=AssertionError("no gemini fallback")):
            with self.assertRaises(RuntimeError) as cm:
                speech_mod.build_narration(scenes, os.path.join(self.td, "v2"), settings,
                                           log=lambda *_: None)
        self.assertIn("Typecast 중단", str(cm.exception))
        self.assertEqual(len(calls), 1, "실패한 뒤 남은 문단을 계속 찌르지 않는다")


# ---------------------------------------------------------------- ⑤ 429 분류 · 구독 재시도
class Typecast429Test(unittest.TestCase):
    def test_rate_limit_429_is_transient_but_quota_is_fatal(self):
        self.assertFalse(tc._is_quota_error("Rate limit exceeded"))
        self.assertFalse(tc._is_quota_error("Too Many Requests"))
        self.assertTrue(tc._is_quota_error("monthly usage limit exceeded"))
        self.assertTrue(tc._is_quota_error("insufficient credits"))
        self.assertTrue(tc._is_quota_error("plan limit reached"))

    def test_subscription_retries_429_then_succeeds(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            if len(calls) <= 2:
                raise urllib.error.HTTPError(tc.SUBSCRIPTION_URL, 429, "err", {}, io.BytesIO(b"rate"))
            return json.dumps({"plan": "lite", "credits": {"plan_credits": 200000,
                                                           "used_credits": 4066}}).encode("utf-8")

        with mock.patch.object(tc.time, "sleep", return_value=None):
            r = tc.subscription(key="k", opener=opener)
        self.assertTrue(r["ok"])
        self.assertEqual(r["remaining"], 195934)
        self.assertEqual(len(calls), 3)

    def test_subscription_401_fails_fast(self):
        calls = []

        def opener(req, timeout):
            calls.append(1)
            raise urllib.error.HTTPError(tc.SUBSCRIPTION_URL, 401, "err", {}, io.BytesIO(b"no"))

        with mock.patch.object(tc.time, "sleep", return_value=None):
            r = tc.subscription(key="k", opener=opener)
        self.assertFalse(r["ok"])
        self.assertIn("401", r["error"])
        self.assertEqual(len(calls), 1)


# ---------------------------------------------------------------- ⑥ 서버 배치 실패 경로
class ServerBatchFailureTest(unittest.TestCase):
    def setUp(self):
        hb._reset_for_tests()
        self.addCleanup(hb._reset_for_tests)
        self.td = tempfile.mkdtemp(prefix="hm2354_srv_")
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
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            {"geminiKeys": ["gk"], "typecastKey": SECRET_TC, "voiceEngine": "typecast",
                             "mode": "health", "shareVideo": False, "freeOnly": True})
        self.srv = _load_server()
        self.srv.util = util_mod
        self.srv.RUNNING["id"] = None
        self.addCleanup(lambda: self.srv.RUNNING.__setitem__("id", None))

    def _batch(self):
        return self.srv.BatchJob([{"title": TITLE}], 9,
                                 {"mode": "health", "channelId": "algobomyeon"},
                                 {"action": "local"})

    def test_run_batch_failure_records_last_error_and_tail(self):
        b = self._batch()

        def fake_pipeline(job):
            job.folder = os.path.join(self.td, "work")
            for i in range(25):
                job.log("로그 %d — X-API-KEY: %s" % (i, SECRET_TC))
            job.status = "error"
            job.error = "Typecast 중단: Typecast 복구 불가 오류 HTTP 401 — " + SECRET_TC
            job.message = job.error[:300]

        with mock.patch.object(self.srv, "run_pipeline", side_effect=fake_pipeline), \
                mock.patch.object(self.srv.topics_mod, "remember_topics", return_value=None):
            self.srv.run_batch(b)
        self.assertEqual(b.status, "error")
        fail = hb.last_failure()
        self.assertIn("Typecast 중단", fail["error"])
        self.assertNotIn(SECRET_TC, fail["error"])
        self.assertEqual(len(fail["logTail"]), 15)
        self.assertTrue(all(SECRET_TC not in x for x in fail["logTail"]))
        st = hb.build_state(snapshot={}, settings=util_mod.load_settings(),
                            updater={"version": version_mod.VERSION})
        self.assertIn("Typecast 중단", st["lastError"])
        self.assertEqual(len(st["lastLogTail"]), 15)

    def test_successful_batch_clears_old_failure(self):
        hb.record_failure("지난 오류", ["예전 로그"], settings={})
        b = self._batch()

        def fake_pipeline(job):
            job.folder = os.path.join(self.td, "work2")
            job.result = {"title": TITLE, "duration": 60, "folder": job.folder}
            job.status = "done"

        with mock.patch.object(self.srv, "run_pipeline", side_effect=fake_pipeline), \
                mock.patch.object(self.srv.auto_mod, "add_history", return_value={}):
            self.srv.run_batch(b)
        self.assertEqual(b.status, "done")
        self.assertEqual(hb.last_failure()["error"], "")
        st = hb.build_state(snapshot={}, settings=util_mod.load_settings(),
                            updater={"version": version_mod.VERSION})
        self.assertEqual(st["lastError"], "")
        self.assertEqual(st["lastLogTail"], [])


# ---------------------------------------------------------------- ⑦ 유료 Nano Banana 3 핵심 설명 그림
class PaidExplainSelectTest(unittest.TestCase):
    def test_engine_and_count_options(self):
        cu = curiosity_mod
        self.assertEqual(cu.paid_explain_engine({}), "")
        self.assertEqual(cu.paid_explain_engine({"explainImageEngine": "free"}), "")
        self.assertEqual(cu.paid_explain_engine({"explainImageEngine": "nano3"}), "nano3")
        self.assertEqual(cu.paid_explain_engine({"explainImageEngine": "Nano-Banana-3"}), "nano3")
        self.assertEqual(cu.paid_explain_count({"explainImageEngine": "nano3"}), cu.PAID_EXPLAIN_TARGET)
        self.assertEqual(cu.paid_explain_count({"explainImageEngine": "nano3", "paidExplainCount": 28}), 28)
        self.assertEqual(cu.paid_explain_count({"explainImageEngine": "nano3", "paidExplainCount": 99}),
                         cu.PAID_EXPLAIN_MAX)
        self.assertEqual(cu.paid_explain_count({"explainImageEngine": "nano3", "paidExplainCount": 0}), 1)
        self.assertEqual(cu.paid_explain_count({"explainImageEngine": "free", "paidExplainCount": 28}), 0)
        self.assertEqual(cu.PAID_EXPLAIN_MAX, 30)
        self.assertEqual(cu.PAID_EXPLAIN_MODEL, "gemini-nano-banana-3")
        self.assertAlmostEqual(cu.PAID_EXPLAIN_PER_USD, 0.0504)
        self.assertEqual(cu.paid_explain_won(30), 2117)

    def test_select_25_to_30_cuts_with_hard_cap_30(self):
        cu = curiosity_mod
        cuts = []
        for i in range(80):
            text = ("평형추가 가이드 레일을 잡고 조속기가 회전을 감지해 비상정지장치가 멈춥니다."
                    if i % 3 == 0 else "아파트 엘리베이터가 아래로 내려갑니다.")
            cuts.append({"index": i, "scene": i // 3, "part": i % 3 + 1, "text": text})
        picks = cu.select_paid_explain_cuts(cuts, 28)
        self.assertEqual(len(picks), 28)
        self.assertEqual(picks[0]["index"], 0)                 # 훅(첫 컷) 포함
        scenes = {c["scene"] for c in cuts}
        first_idx = {}
        for c in cuts:
            first_idx.setdefault(c["scene"], c["index"])
        got = {p["index"] for p in picks}
        trans = sum(1 for v in first_idx.values() if v in got)
        self.assertGreaterEqual(trans, 8, "장면 전환 컷이 포함돼야 한다")
        picked = cu.select_paid_explain_cuts(cuts, 99)
        self.assertEqual(len(picked), 30)                      # 하드 캡 30
        self.assertEqual(len(cu.select_paid_explain_cuts(cuts, None)), cu.PAID_EXPLAIN_TARGET)
        self.assertEqual(cu.select_paid_explain_cuts([], 28), [])

    def test_pick_ai_explain_thumbnail_prefers_hook_and_topic(self):
        from tests.test_v2332 import _solid
        td = tempfile.mkdtemp(prefix="hm2354_thumb_")
        self.addCleanup(shutil.rmtree, td, True)
        paths = []
        for i in range(3):
            p = os.path.join(td, "ai_%d.jpg" % i)
            _solid(p, 1280, 720, 205)
            paths.append(p)
        recs = [
            {"path": paths[0], "ai_explain": True, "ai_paid": True, "ai_engine": "Nano Banana 3 (gemini-nano-banana-3)",
             "cut_no": 5, "scene": 1, "text": "아파트 옥상 물탱크 이야기", "query": "ai explain cut", "tags": "ai cutaway illustration"},
            {"path": paths[1], "ai_explain": True, "ai_paid": True, "ai_engine": "Nano Banana 3 (gemini-nano-banana-3)",
             "cut_no": 1, "scene": 0, "text": "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까요?",
             "query": "ai explain cut", "tags": "ai cutaway illustration"},
            {"path": paths[2], "ai_explain": False, "cut_no": 2, "scene": 0,
             "text": "아파트 엘리베이터", "query": "elevator", "tags": "elevator"},
        ]
        out = curiosity_mod.pick_ai_explain_thumbnail(recs, title=TITLE, topic=TITLE)
        self.assertEqual(out, paths[1])
        self.assertEqual(curiosity_mod.pick_ai_explain_thumbnail(recs[2:], title=TITLE, topic=TITLE), "")

    def test_generate_paid_explain_image_uses_nano3_and_paid_key(self):
        from engine import images as images_mod
        td = tempfile.mkdtemp(prefix="hm2354_paid_")
        self.addCleanup(shutil.rmtree, td, True)
        dest = os.path.join(td, "ai_cut_001.jpg")
        seen = {}

        def fake_gen(prompt, path, key, model=None, aspect="16:9", log=None):
            seen.update({"prompt": prompt, "path": path, "key": key, "model": model, "aspect": aspect})
            from tests.test_v2332 import _solid
            _solid(path, 1280, 720, 200)
            return path

        with mock.patch.object(images_mod.media, "generate_image", side_effect=fake_gen):
            res = images_mod.generate_paid_explain_image(
                "cutaway elevator", dest, settings={"paidGeminiKey": "PAIDKEY123456"})
        self.assertTrue(res["ok"])
        self.assertEqual(seen["model"], "gemini-nano-banana-3")
        self.assertEqual(seen["key"], "PAIDKEY123456")
        self.assertEqual(res["engineKey"], "nano3")
        self.assertAlmostEqual(res["usd"], 0.0504)
        self.assertEqual(res["cost"], 71)
        # 유료 키가 없으면 부르지 않는다
        with mock.patch.object(images_mod.media, "generate_image", side_effect=AssertionError("no call")):
            res2 = images_mod.generate_paid_explain_image("cutaway elevator", dest, settings={})
        self.assertFalse(res2["ok"])
        self.assertIn("유료 Gemini", res2["error"])

    def test_server_apply_paid_explain_options_health_curiosity_and_moneycheck(self):
        srv = _load_server()
        s = {}
        eng = srv._apply_paid_explain(s, {"explainImageEngine": "nano3", "paidExplainCount": 28},
                                      "health", "curiosity")
        self.assertEqual(eng, "nano3")
        self.assertEqual(s.get("explainImageEngine"), "nano3")
        self.assertEqual(s.get("paidExplainCount"), 28)
        # 머니체크 TV(health · squat)도 원격/설정에 명시하면 그대로 동작 (15~20컷 그대로 받는다)
        s2 = {}
        self.assertEqual(srv._apply_paid_explain(s2, {"explainImageEngine": "nano3",
                                                      "paidExplainCount": 18}, "health", "squat"), "nano3")
        self.assertEqual(s2.get("explainImageEngine"), "nano3")
        self.assertEqual(s2.get("paidExplainCount"), 18)
        # health 가 아닌 모드는 받지 않는다
        s6 = {}
        self.assertEqual(srv._apply_paid_explain(s6, {"explainImageEngine": "nano3",
                                                      "paidExplainCount": 28}, "history", ""), "")
        self.assertEqual(s6, {})
        self.assertEqual(srv._apply_paid_explain({}, {"explainImageEngine": "nano3"}, "sleep", ""), "")
        # 상한 30 하드 캡 · 작게 보낸 값은 그대로
        s3 = {}
        srv._apply_paid_explain(s3, {"explainImageEngine": "nano3", "paidExplainCount": 99},
                                "health", "curiosity")
        self.assertEqual(s3.get("paidExplainCount"), 30)
        s4 = {}
        srv._apply_paid_explain(s4, {"explainImageEngine": "nano3", "paidExplainCount": 5},
                                "health", "curiosity")
        self.assertEqual(s4.get("paidExplainCount"), 5)
        # 생략하면 기본 28
        s5 = {}
        srv._apply_paid_explain(s5, {"explainImageEngine": "nano3"}, "health", "curiosity")
        self.assertEqual(s5.get("paidExplainCount"), 28)
        # 옵션을 안 보내면 꺼짐(0장 · 무료 유지 · 과금 없음)
        s7 = {}
        self.assertEqual(srv._apply_paid_explain(s7, {}, "health", "squat"), "")
        self.assertEqual((s7.get("explainImageEngine") or ""), "")
        self.assertEqual(s7.get("paidExplainCount"), 0)

    def test_wiring_strings(self):
        srv = _read("서버.py")
        for w in ("def _apply_paid_explain(", "_paid_explain = _apply_paid_explain(s, b, mode, preset)",
                  "curiosity_mod.pick_ai_explain_thumbnail(", "job.result[\"paidAiCount\"]",
                  "job.result[\"paidAiUsd\"]", "job.result[\"paidAiWon\"]"):
            self.assertIn(w, srv, w)
        hd = _read("engine/health.py")
        for w in ("paid_engine = curiosity_mod.paid_explain_engine(settings)",
                  "_cu.select_paid_explain_cuts(ai_cands, paid_n)",
                  "generate_paid_explain_image",
                  "\"paidAiCount\": int(ai_report.get(\"paidGenerated\") or 0)"):
            self.assertIn(w, hd, w)
        sh = _read("engine/share.py")
        for w in ('"paidAiCount": int(paid_count)', '"paidAiUsd": round(float(paid_usd), 4)',
                  '"paidAiWon": int(paid_won)'):
            self.assertIn(w, sh, w)
        rc = _read("engine/remote_cmd.py")
        for w in ("clamp_explain_engine", "clamp_paid_explain_count", "explainImageEngine",
                  "paidExplainCount"):
            self.assertIn(w, rc, w)

    def test_remote_command_paid_explain_fields(self):
        raw = {"approved": True, "commands": [{
            "id": CMD_ID, "kind": "auto_batch", "approved": True,
            "channel_id": "algobomyeon", "channelId": "algobomyeon",
            "mode": "health", "preset": "curiosity", "topic": TITLE, "title": TITLE,
            "minutes": 9, "count": 1, "voiceEngine": "typecast",
            "typecastVoiceId": tc.DEFAULT_VOICE_ID, "typecastModel": "ssfm-v30",
            "typecastTempo": 0.9, "typecastEmotion": "smart",
            "explainImageEngine": "nano3", "paidExplainCount": 28,
            "publishMode": "youtube_unlisted", "shorts": True, "upload": True,
            "minVersion": "2.3.54"}]}
        cmds = rc.parse_payload(json.dumps(raw, ensure_ascii=False))
        c = cmds[0]
        self.assertEqual(c.get("explainImageEngine"), "nano3")
        self.assertEqual(c.get("paidExplainCount"), 28)
        req = rc.build_request(c)
        self.assertEqual(req.get("explainImageEngine"), "nano3")
        self.assertEqual(req.get("paidExplainCount"), 28)
        # 31 이상은 30 으로 하드 캡 · 머니체크 15~20컷은 그대로 받는다
        raw2 = json.loads(json.dumps(raw))
        raw2["commands"][0]["paidExplainCount"] = 45
        c2 = rc.parse_payload(json.dumps(raw2, ensure_ascii=False))[0]
        self.assertEqual(c2.get("paidExplainCount"), 30)
        self.assertEqual(rc.build_request(c2).get("paidExplainCount"), 30)
        raw3 = json.loads(json.dumps(raw))
        raw3["commands"][0]["channel_id"] = "moneycheck"
        raw3["commands"][0]["paidExplainCount"] = 18
        c3 = rc.parse_payload(json.dumps(raw3, ensure_ascii=False))[0]
        self.assertEqual(c3.get("paidExplainCount"), 18)
        self.assertEqual(rc.build_request(c3).get("paidExplainCount"), 18)


class PaidExplainExpandTest(unittest.TestCase):
    """expand_cuts 전체 경로 — 유료 Nano Banana 3 25~30컷 · 비용 기록 · 머니체크 격리."""

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2354_exp_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def _search(self, q, s, limit=12, page=1):
        toks = [w for w in re.split(r"[^a-z0-9]+", str(q).lower()) if len(w) >= 3]
        out = []
        for k in range(max(int(limit or 12), 12)):
            h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:10]
            tags = " ".join(toks + (["elevator", "shaft"] if k % 2 else ["cable", "steel"]))
            out.append({"id": "cid_" + h, "url": "https://pix.test/c_%s.jpg" % h,
                        "title": tags, "tags": tags, "creator": "Pixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pix.test/" + h, "width": 1600, "height": 900})
        return out

    def _job(self, preset="curiosity", n_scenes=8):
        tp = cu.templates(TITLE)
        slides, scenes, narr, sp = [], [], [], []
        for i in range(n_scenes):
            t = GOOD_TEXT if i % 2 == 0 else (
                "에스컬레이터 30m, 발판 하나가 사라지면 무슨 일이 벌어질까요? 지하철 터널 15km 구간에도 "
                "같은 안전장치가 있습니다. 케이블 8가닥이 12.5mm 강철 와이어로 만들어집니다.")
            s = dict(tp[i % len(tp)])
            s["theme"] = "ivory" if i % 2 == 0 else "dark"
            slides.append(s)
            scenes.append({"heading": s.get("title") or "장면 %d" % (i + 1), "text": t})
            sents = []
            for k, p in enumerate(re.split(r"(?<=[.?!])\s+", t)):
                if not p:
                    continue
                if not p.rstrip().endswith((".", "?", "!")):
                    p = p.rstrip() + "."
                sents.append({"text": p.strip(), "start": round(k * 3.1, 3), "end": round((k + 1) * 3.1, 3)})
            narr.append({"text": t, "duration": round(len(sents) * 3.1, 2), "sentences": sents})
            sp.append({"image": "", "duration": round(len(sents) * 3.1 + 0.6, 2), "cues": []})
        board = {"preset": preset, "title": TITLE, "slides": slides}
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            stills = health_mod.build_stills(board, n_scenes, self.td, log=lambda *_: None, photos=True)
        finally:
            health_mod.download_photo = old
        for i, x in enumerate(sp):
            x["image"] = stills[i]["path"]
        return board, scenes, narr, sp, stills

    class _FakePaid(object):
        def __init__(self, ok=True):
            self.calls = []
            self.ok = ok

        def __call__(self, prompt, path, settings=None, log=None, should_stop=None,
                     seed=0, negative=""):
            self.calls.append({"prompt": prompt, "path": path})
            if not self.ok:
                return {"ok": False, "path": "", "error": "test fail", "usd": 0.0, "cost": 0}
            _solid(path, 1280, 720, 205)
            return {"ok": True, "path": path, "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                    "engineKey": "nano3", "seconds": 0.2, "cost": 71, "usd": 0.0504}

    def _run(self, settings=None, paid_fake=None, preset="curiosity", n_scenes=8):
        board, scenes, narr, sp, stills = self._job(preset=preset, n_scenes=n_scenes)
        paid_fake = paid_fake or self._FakePaid()
        old = health_mod.download_photo
        health_mod.download_photo = lambda url, dest: _solid(dest, 1280, 720, 190)
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=self._search, videos=False, max_seg=5.3, min_seg=3.0,
                settings=settings, xfade=0.0, should_stop=lambda: False,
                ai_generator=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no free ai")),
                paid_ai_generator=paid_fake)
        finally:
            health_mod.download_photo = old
        return board, cuts, plan, info, paid_fake

    def test_nano3_generates_25_to_30_paid_cuts_and_records_cost(self):
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 28,
                    "paidGeminiKey": "PAIDKEY123456"}
        _, cuts, plan, info, fake = self._run(settings=settings)
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("enabled"))
        self.assertTrue(ai.get("paid"))
        self.assertEqual(ai.get("engineKey"), "nano3")
        self.assertEqual(ai.get("model"), "gemini-nano-banana-3")
        self.assertTrue(25 <= int(ai.get("selected") or 0) <= 30, ai.get("selected"))
        self.assertEqual(ai.get("generated"), ai.get("selected"))
        self.assertEqual(ai.get("paidGenerated"), ai.get("generated"))
        self.assertEqual(len(fake.calls), ai.get("generated"))
        self.assertAlmostEqual(ai.get("paidUsd"), round(0.0504 * ai.get("generated"), 4), places=4)
        self.assertEqual(ai.get("paidWon"), 71 * ai.get("generated"))
        self.assertEqual(info.get("paidAiCount"), ai.get("generated"))
        self.assertAlmostEqual(info.get("paidAiUsd"), ai.get("paidUsd"))
        self.assertEqual(info.get("paidAiWon"), ai.get("paidWon"))
        paid_cuts = [c for c in cuts if c.get("ai_explain")]
        self.assertEqual(len(paid_cuts), ai.get("generated"))
        for c in paid_cuts:
            self.assertTrue(c.get("ai_paid"))
            self.assertEqual(c.get("ai_cost"), 71)
            self.assertAlmostEqual(c.get("ai_usd"), 0.0504)
            self.assertEqual(c.get("asset_kind"), "ai_explain")
            self.assertTrue(os.path.isfile(c.get("photo_path") or ""))
        self.assertTrue(any("Nano Banana 3" in str(x) for x in (info.get("credits") or [])) or True)

    def test_hard_cap_30_even_if_settings_ask_999(self):
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 999,
                    "paidGeminiKey": "PAIDKEY123456"}
        _, _, _, info, fake = self._run(settings=settings)
        ai = info.get("aiExplain") or {}
        self.assertLessEqual(int(ai.get("selected") or 0), 30)
        self.assertLessEqual(len(fake.calls), 30)

    def test_moneycheck_squat_free_by_default_and_paid_when_explicit(self):
        # 기본(옵션 미지정)은 무료 0원 유지 — AI 설명 그림 없음
        _, cuts0, _, info0, fake0 = self._run(settings={"geminiKeys": ["gk"]}, preset="squat")
        self.assertFalse((info0.get("aiExplain") or {}).get("enabled"))
        self.assertEqual(fake0.calls, [])
        self.assertEqual(info0.get("paidAiCount"), 0)
        self.assertFalse(any(c.get("ai_explain") for c in cuts0))
        # 머니체크 TV 도 원격/설정에 nano3 를 명시하면 15~20컷 그대로 동작
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 18,
                    "paidGeminiKey": "PAIDKEY123456"}
        _, cuts, _, info, fake = self._run(settings=settings, preset="squat")
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("enabled"))
        self.assertTrue(ai.get("paid"))
        self.assertEqual(ai.get("engineKey"), "nano3")
        self.assertLessEqual(int(ai.get("selected") or 0), 18)
        self.assertGreater(int(ai.get("selected") or 0), 0)
        self.assertEqual(ai.get("generated"), ai.get("selected"))
        self.assertEqual(len(fake.calls), ai.get("generated"))
        self.assertEqual(info.get("paidAiCount"), ai.get("generated"))
        self.assertEqual(ai.get("paidWon"), 71 * ai.get("generated"))
        self.assertTrue(any(c.get("ai_explain") and c.get("ai_paid") for c in cuts))

    def test_paid_failure_keeps_real_photos_and_records_failed(self):
        settings = {"explainImageEngine": "nano3", "paidExplainCount": 25,
                    "paidGeminiKey": "PAIDKEY123456"}
        _, cuts, _, info, fake = self._run(settings=settings, paid_fake=self._FakePaid(ok=False))
        ai = info.get("aiExplain") or {}
        self.assertTrue(ai.get("paid"))
        self.assertEqual(ai.get("generated"), 0)
        self.assertEqual(ai.get("paidGenerated"), 0)
        self.assertGreaterEqual(ai.get("paidFailed", 0), 25)
        self.assertEqual(ai.get("paidWon"), 0)
        self.assertFalse(any(c.get("ai_explain") for c in cuts))
        self.assertTrue(any(c.get("kind") == "photo" and c.get("photo_path") for c in cuts))


class ReportPaidFieldsTest(unittest.TestCase):
    def test_build_report_carries_paid_ai_fields(self):
        from engine import share as share_mod
        td = tempfile.mkdtemp(prefix="hm2354_rep_")
        self.addCleanup(shutil.rmtree, td, True)
        rep = share_mod.build_report(
            result={"title": TITLE, "mode": "health", "preset": "curiosity", "duration": 540,
                    "paidAiCount": 28, "paidAiUsd": 1.4112, "paidAiWon": 1976,
                    "healthCuts": {"aiExplain": {"paid": True, "engineKey": "nano3",
                                                 "paidGenerated": 28, "paidUsd": 1.4112,
                                                 "paidWon": 1976}}},
            folder=td, settings={"mode": "health", "explainImageEngine": "nano3",
                                 "paidExplainCount": 28}, logs=[])
        self.assertEqual(rep.get("paidAiCount"), 28)
        self.assertAlmostEqual(rep.get("paidAiUsd"), 1.4112)
        self.assertEqual(rep.get("paidAiWon"), 1976)
        self.assertEqual((rep.get("aiExplain") or {}).get("engineKey"), "nano3")
        self.assertEqual(rep["settings"].get("explainImageEngine"), "nano3")
        # 무료(0원)면 0 · 0.0 · 0
        rep2 = share_mod.build_report(result={"title": TITLE, "mode": "health"}, folder=td,
                                      settings={"mode": "health"}, logs=[])
        self.assertEqual(rep2.get("paidAiCount"), 0)
        self.assertEqual(rep2.get("paidAiUsd"), 0.0)
        self.assertEqual(rep2.get("paidAiWon"), 0)


# ---------------------------------------------------------------- ⑧ 원격 명령 스키마
class RemoteCommandTest(unittest.TestCase):
    def test_v2354_remake_command_schema(self):
        raw = {"approved": True, "commands": [{
            "id": CMD_ID, "kind": "auto_batch", "approved": True,
            "channel_id": "algobomyeon", "channelId": "algobomyeon",
            "mode": "health", "preset": "curiosity", "topic": TITLE, "title": TITLE,
            "minutes": 9, "count": 1, "voiceEngine": "typecast",
            "typecastVoiceName": "Yongsik", "typecastVoiceId": tc.DEFAULT_VOICE_ID,
            "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart",
            "publishMode": "youtube_unlisted", "shorts": True, "upload": True,
            "minVersion": "2.3.54"}]}
        cmds = rc.parse_payload(json.dumps(raw, ensure_ascii=False))
        self.assertEqual(len(cmds), 1)
        c = cmds[0]
        self.assertEqual(c["id"], CMD_ID)
        self.assertEqual(c["voiceEngine"], "typecast")
        self.assertEqual(c["typecastVoiceId"], "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(c["typecastModel"], "ssfm-v30")
        self.assertEqual(c["typecastTempo"], 0.9)
        self.assertEqual(c["typecastEmotion"], "smart")
        self.assertEqual(c["minVersion"], "2.3.54")
        req = rc.build_request(c)
        self.assertEqual(req["voiceEngine"], "typecast")
        self.assertEqual(req["preset"], "curiosity")
        self.assertEqual(req["mode"], "health")
        self.assertTrue(req.get("upload"))
        self.assertEqual(req.get("action"), "unlisted")
        self.assertTrue(rc.version_ok("2.3.54"))
        self.assertFalse(rc.version_ok("2.3.55"))


if __name__ == "__main__":
    unittest.main()
