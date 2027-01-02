# -*- coding: utf-8 -*-
"""v2.3.24 — 수면 낭독 60분 대본: 무료 한도(429) 모델 순환 · 설계도 10장면 분할 · 묶음 분할 폴백.

성재님 2026-12-18 — `2026-12-18-hm-06` (sleep · 15분 · freeOnly)이 `대본 작성 10.5%`에서
29분 만에 실패했다. cmd 브랜치 상태 기록(`history_state.json`)을 보면:
  · 16:06:06 대본 집필 시작 → 16:16:15 `Gemini 무료 한도를 다 썼습니다(429 You exceeded your current quota…)`
  · 16:16:23 자동 재시도 → 16:26:26 같은 자리에서 또 실패
  · 제작로그(15:38~15:48)에서 무료 모델 4개(gemini-3.5-flash, 3.5-flash-lite, 3.6-flash, 3.7-flash)를
    찾아 놓고도, 429 가 나면 **한 모델(gemini-3.5-flash)의 키 5개만** 10분 동안 돌려 쓰다 실패했다.
    무료 한도는 모델마다 따로인데 다음 모델로 넘어가지 않았다.

이 판에서 확인하는 것
 ① 429 가 나면 키를 먼저 돌리고, 그 모델 키가 모두 막히면 **다음 무료 모델**로 넘어간다
 ② 일일 한도(quotaId PerDay)는 (모델, 키)를 기억하고, 모두 막히면 기다리지 않고 바로 알린다
 ③ 유료 키는 freeOnly=false 일 때만, 무료 키가 모두 막혔을 때만 마지막 주자로 쓴다
 ④ 수면 낭독 60분(80장면) 설계도는 10장면씩 나눠 받고 받은 데까지 저장해 이어 쓴다
 ⑤ 묶음이 무료 한도로 막히면 장면 하나씩 짧게 나눠 받아 보고, 그래도 막히면 저장 지점을 알리고 멈춘다

    python -m unittest tests.test_v2324 -v
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import script as script_mod     # noqa: E402
from engine import sleep as sleep_mod       # noqa: E402
from engine import version as version_mod   # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


def ok(text="본문입니다."):
    return {"candidates": [{"content": {"parts": [{"text": text}]},
                            "finishReason": "STOP"}]}


RATE = {"error": {"message": "Resource has been exhausted (e.g. check quota)."}, "_status": 429}
RATE_DAY = {
    "error": {
        "message": "You exceeded your current quota, please check your plan and billing details.",
        "status": "RESOURCE_EXHAUSTED",
        "details": [
            {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier",
                             "quotaValue": "20"}]},
            {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "31s"},
        ],
    },
    "_status": 429,
}


class FakeGemini(script_mod.Gemini):
    def __init__(self, models, keys=("K1", "K2", "K3"), paid_keys=None):
        script_mod.Gemini.__init__(self, list(keys), log=lambda *_: None,
                                   paid_keys=paid_keys)
        self.logs = []
        self.log = lambda m: self.logs.append(str(m))
        self.fixed = list(models)

    def _list_models(self, key):
        return list(self.fixed), {}


class FakeHttp:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, payload=None, timeout=180):
        model = script_mod.urllib.parse.unquote(
            url.split("/models/")[1].split(":generateContent")[0])
        key = url.split("key=")[-1]
        self.calls.append({"model": model, "key": key, "payload": payload})
        if not self.replies:
            return {"error": {"message": "no more fake replies"}, "_status": 599}
        r = self.replies.pop(0)
        return r() if callable(r) else r


class NoSleep:
    def __init__(self):
        self.calls = []

    def __call__(self, sec):
        self.calls.append(sec)


# ------------------------------------------------------------------ 1. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2324(self):
        # v2.3.25 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.24 기능이 남아 있는지 본다)
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 24))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_version(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        # v2.3.58 상단 요약이 붙어 '2.3.24' 가 16578자로 밀려 16000→18000 · v2.3.61 상단 요약으로 18000→19500 (v2.3.62)·→21500 (v2.3.63) · v2.3.67–68 요약으로 24636자 → 26000
        self.assertIn("2.3.24", readme[:42000])   # v2.3.77 절 추가로 30000 → 38000 · v2.3.90 상단 요약으로 42000


# ------------------------------------------------------------------ 2. 429 → 다음 모델
class QuotaModelRotationTest(unittest.TestCase):
    def setUp(self):
        self._old_http = script_mod._http
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod._http = self._old_http
        script_mod.time.sleep = self._old_sleep

    def _run(self, replies, models, keys=("K1", "K2", "K3"), paid=None, **kw):
        fake = FakeHttp(replies)
        script_mod._http = fake
        g = FakeGemini(models, keys=keys, paid_keys=paid)
        try:
            out = g.generate("프롬프트", **kw)
        except Exception as ex:
            return g, fake, ex
        return g, fake, out

    def test_same_model_rotates_keys_first(self):
        g, fake, out = self._run([RATE, ok("키2")], ["gemini-3.5-flash"], keys=("K1", "K2"))
        self.assertEqual(out, "키2")
        self.assertEqual([c["model"] for c in fake.calls], ["gemini-3.5-flash"] * 2)
        self.assertEqual([c["key"] for c in fake.calls], ["K1", "K2"])
        self.assertGreater(g.cool["K1"], 0)

    def test_all_keys_429_moves_to_next_model(self):
        """hm-06 사고의 핵심 — 3.5-flash 키가 다 막히면 3.6-flash 로 넘어가야 한다."""
        g, fake, out = self._run([RATE, RATE, ok("다른 모델이 썼습니다")],
                                 ["gemini-3.5-flash", "gemini-3.6-flash"], keys=("K1", "K2"))
        self.assertEqual(out, "다른 모델이 썼습니다")
        self.assertEqual([c["model"] for c in fake.calls],
                         ["gemini-3.5-flash", "gemini-3.5-flash", "gemini-3.6-flash"])
        self.assertTrue(any("다음 모델" in m for m in g.logs), g.logs)

    def test_day_quota_key_marked_and_next_model_used(self):
        g, fake, out = self._run([RATE_DAY, RATE_DAY, ok("3.7 성공")],
                                 ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.7-flash"],
                                 keys=("K1", "K2"))
        self.assertEqual(out, "3.7 성공")
        self.assertIn(("gemini-3.5-flash", "K1"), g.day_dead)
        self.assertIn(("gemini-3.5-flash", "K2"), g.day_dead)
        # 3.6-flash 는 첫 키로 바로 성공한다
        self.assertEqual(fake.calls[2]["model"], "gemini-3.6-flash")
        self.assertTrue(any("PerDay" in m or "오늘 한도 소진" in m for m in g.logs))

    def test_all_models_day_dead_fails_fast_without_waiting(self):
        g, fake, ex = self._run([RATE_DAY] * 8,
                                ["gemini-3.5-flash", "gemini-3.6-flash"], keys=("K1", "K2"))
        self.assertIsInstance(ex, script_mod.GeminiError)
        self.assertIn("무료 한도", str(ex))
        # 모델 2 × 키 2 = 4 번이면 바로 멈춘다 (10분을 붙잡지 않는다)
        self.assertEqual(len(fake.calls), 4)
        self.assertEqual(script_mod.time.sleep.calls, [])

    def test_429_rounds_back_when_all_models_cooling(self):
        # A·B 모두 429(한도 정보 없음) → 한 바퀴 뒤 A 로 돌아와 성공
        g, fake, out = self._run([RATE, RATE, ok("한 바퀴 뒤 성공")],
                                 ["gemini-3.5-flash", "gemini-3.6-flash"], keys=("K1",))
        self.assertEqual(out, "한 바퀴 뒤 성공")
        self.assertEqual([c["model"] for c in fake.calls],
                         ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.5-flash"])
        self.assertTrue(script_mod.time.sleep.calls)       # 한도 대기 뒤 다시 돈다
        self.assertTrue(any("모든 무료 모델이 한도 대기 중" in m for m in g.logs), g.logs)

    def test_call_budget_stops_quota_loop(self):
        old = script_mod.CALL_BUDGET
        script_mod.CALL_BUDGET = 0
        try:
            g, fake, ex = self._run([RATE] * 20, ["gemini-3.5-flash", "gemini-3.6-flash"],
                                    keys=("K1",))
        finally:
            script_mod.CALL_BUDGET = old
        self.assertIsInstance(ex, script_mod.GeminiError)
        self.assertIn("무료 한도", str(ex))
        self.assertLessEqual(len(fake.calls), 4)

    def test_paid_key_is_last_resort_only(self):
        # 무료 키가 일일 한도로 막히면 유료 키로 이어 쓴다
        g, fake, out = self._run([RATE_DAY, ok("유료 키 성공")], ["gemini-3.5-flash"],
                                 keys=("K1",), paid=["P1"])
        self.assertEqual(out, "유료 키 성공")
        self.assertEqual([c["key"] for c in fake.calls], ["K1", "P1"])
        self.assertTrue(any("유료 Gemini 키" in m for m in g.logs), g.logs)

    def test_paid_key_not_used_while_free_key_only_cooling(self):
        # 무료 키가 잠깐 한도 대기(분당)일 때는 돈 드는 유료 키로 넘어가지 않고 기다린다
        g, fake, out = self._run([RATE, ok("무료 키로 성공")], ["gemini-3.5-flash"],
                                 keys=("K1",), paid=["P1"])
        self.assertEqual(out, "무료 키로 성공")
        self.assertEqual([c["key"] for c in fake.calls], ["K1", "K1"])

    def test_move_to_free_model_before_paid_key(self):
        # 다른 무료 모델이 열려 있으면 유료 키보다 그 모델을 먼저 쓴다
        g, fake, out = self._run([RATE_DAY, ok("무료 3.6 성공")],
                                 ["gemini-3.5-flash", "gemini-3.6-flash"],
                                 keys=("K1",), paid=["P1"])
        self.assertEqual(out, "무료 3.6 성공")
        self.assertEqual([(c["model"], c["key"]) for c in fake.calls],
                         [("gemini-3.5-flash", "K1"), ("gemini-3.6-flash", "K1")])

    def test_quota_error_classifier(self):
        self.assertTrue(script_mod.is_quota_error(
            script_mod.GeminiError("Gemini 무료 한도를 다 썼습니다(429 quota)")))
        self.assertFalse(script_mod.is_quota_error(script_mod.GeminiTimeout("시간 초과가 계속됩니다")))
        self.assertFalse(script_mod.is_quota_error(script_mod.GeminiError("400 invalid argument")))


# ------------------------------------------------------------------ 3. 수면 설계도 분할
class _SleepPlanner:
    """'전체 N개 중 M번째부터 K개' 를 읽어 그만큼 장면을 돌려주는 대역."""

    def __init__(self, fail_on_start=None, empty_on_start=None, quota_on_start=None):
        self.prompts = []
        self.fail_on_start = set(fail_on_start or ())
        self.empty_on_start = set(empty_on_start or ())
        self.quota_on_start = set(quota_on_start or ())

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        m = re.search(r"전체 (\d+)개 중 (\d+)번째부터 (\d+)개", prompt)
        start = int(m.group(2)) if m else 1
        count = int(m.group(3)) if m else 4
        if start in self.quota_on_start:
            raise script_mod.GeminiError("Gemini 무료 한도를 다 썼습니다 — 무료 모델 4개를 모두 확인했습니다(429).")
        if start in self.fail_on_start:
            return "설계도 아님"
        if start in self.empty_on_start:
            return json.dumps({"note": "no scenes"}, ensure_ascii=False)
        scenes = [{"heading": "경복궁의 밤 %d" % (start + i),
                   "keyword_ko": "경복궁"} for i in range(count)]
        d = {"scenes": scenes}
        if start == 1:
            d["title"] = "잠들기 전 듣는 경복궁의 밤"
            d["hook"] = "궁궐의 문이 닫히는 소리가 났습니다."
        return json.dumps(d, ensure_ascii=False)


class SleepPlanChunkedTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2324_")
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod.time.sleep = self._old_sleep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_plan_80_scenes_in_10_scene_batches(self):
        g = _SleepPlanner()
        plan = script_mod.plan_scenes(g, "자료", "경복궁의 밤과 왕의 하루", 60, 80,
                                      log=lambda *_: None, mode="sleep", preset="economy",
                                      folder=self.tmp)
        self.assertEqual(len(plan["scenes"]), 80)
        self.assertEqual(plan["mode"], "sleep")
        self.assertEqual(plan["title"], "잠들기 전 듣는 경복궁의 밤")
        self.assertEqual(len(g.prompts), 8)                # 10장면씩 8번 — 한 번에 80장면이 아니다
        self.assertIn("전체 80개 중 1번째부터 10개", g.prompts[0])
        self.assertIn("전체 80개 중 11번째부터 10개", g.prompts[1])
        self.assertIn("경복궁의 밤 10", g.prompts[1])        # 앞 장면 제목을 이어 받는다
        self.assertIn("수면 낭독", g.prompts[0])
        self.assertNotIn("첫 30초", g.prompts[0])
        self.assertEqual([s["no"] for s in plan["scenes"]], list(range(1, 81)))
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "설계도.json")))
        self.assertFalse(os.path.isfile(os.path.join(self.tmp, script_mod.SLEEP_PLAN_PROGRESS)))

    def test_quota_error_keeps_partial_and_resumes(self):
        g1 = _SleepPlanner(quota_on_start=(11,))
        with self.assertRaises(script_mod.GeminiError) as cm:
            script_mod.plan_scenes(g1, "자료", "경복궁", 60, 40,
                                   log=lambda *_: None, mode="sleep", preset="economy",
                                   folder=self.tmp)
        self.assertIn("10/40장면까지 저장", str(cm.exception))
        partial = os.path.join(self.tmp, script_mod.SLEEP_PLAN_PROGRESS)
        self.assertTrue(os.path.isfile(partial))
        with open(partial, encoding="utf-8") as f:
            p = json.load(f)
        self.assertEqual(len(p["scenes"]), 10)
        self.assertEqual(p["title"], "잠들기 전 듣는 경복궁의 밤")

        g2 = _SleepPlanner()
        plan = script_mod.plan_scenes(g2, "자료", "경복궁", 60, 40,
                                      log=lambda *_: None, mode="sleep", preset="economy",
                                      folder=self.tmp)
        self.assertEqual(len(plan["scenes"]), 40)
        self.assertIn("전체 40개 중 11번째부터 10개", g2.prompts[0])   # 1번 구간은 다시 받지 않는다
        self.assertEqual(len(g2.prompts), 3)                          # 11~20, 21~30, 31~40

    def test_failed_batch_filled_with_default_headings(self):
        g = _SleepPlanner(fail_on_start=(11,))   # 11번째 구간(2번째 묶음)은 두 번 모두 JSON 아님
        plan = script_mod.plan_scenes(g, "자료", "경복궁", 60, 30,
                                      log=lambda *_: None, mode="sleep", preset="economy",
                                      folder=self.tmp)
        self.assertEqual(len(plan["scenes"]), 30)
        self.assertTrue(plan["scenes"][10]["heading"].startswith("경복궁 — 이야기"))
        # 나머지 구간은 계속 받는다
        self.assertEqual(plan["scenes"][20]["heading"], "경복궁의 밤 21")

    def test_cached_plan_skips_all_calls(self):
        g = _SleepPlanner()
        script_mod.plan_scenes(g, "자료", "경복궁", 60, 20, log=lambda *_: None,
                               mode="sleep", preset="economy", folder=self.tmp)
        g2 = _SleepPlanner()
        plan = script_mod.plan_scenes(g2, "자료", "경복궁", 60, 20, log=lambda *_: None,
                                      mode="sleep", preset="economy", folder=self.tmp)
        self.assertEqual(len(plan["scenes"]), 20)
        self.assertEqual(g2.prompts, [])

    def test_sleep_plan_prompt_is_lean_and_keeps_background_rule(self):
        p = sleep_mod.plan_prompt("자료", "경복궁", 60, 80, preset="economy")
        self.assertIn("인물 클로즈업", p)
        self.assertIn("no people", p)
        self.assertIn("수면 낭독", p)
        self.assertNotIn("imagePromptEn", p)       # 장면마다 그림 프롬프트를 받지 않는다
        self.assertIn('"title"', p)
        p2 = sleep_mod.plan_prompt("자료", "경복궁", 60, 80, preset="economy",
                                   part={"start": 11, "count": 10, "total": 80,
                                         "prev": ["경복궁의 밤 10"]})
        self.assertIn("11번째부터 10개", p2)
        self.assertNotIn('"title"', p2)            # 두 번째 구간부터는 scenes 만 받는다
        self.assertIn("경복궁의 밤 10", p2)


# ------------------------------------------------------------------ 4. 60분 집필
class _SleepWriter:
    def __init__(self, quota_on_chunk=False, quota_all=False):
        self.prompts = []
        self.quota_on_chunk = quota_on_chunk
        self.quota_all = quota_all

    @staticmethod
    def _count(prompt):
        body = prompt.split("[이번에 쓸 장면]")[1].split("[자료]")[0]
        return len(re.findall(r"^\s*\d+\.\s", body, re.M)) or 1

    def generate(self, prompt, **kw):
        self.prompts.append(prompt)
        n = self._count(prompt)
        if self.quota_all or (self.quota_on_chunk and n > 1):
            raise script_mod.GeminiError(
                "Gemini 무료 한도를 다 썼습니다 — 무료 모델 4개를 모두 확인했습니다(429).")
        return "\n\n".join(
            "[장면: 경복궁 | palace %d]\n밤바람이 창문을 스쳤습니다. 불빛이 조용히 흔들렸습니다. "
            "이야기가 천천히 이어집니다." % i for i in range(n))


def make_sleep_plan(n):
    return {"title": "잠들기 전 듣는 경복궁의 밤", "hook": "문이 닫히는 소리",
            "category": "korea_history", "mode": "sleep", "preset": "economy",
            "scenes": [{"no": i + 1, "heading": "경복궁의 밤 %d" % (i + 1),
                        "keyword_ko": "경복궁", "keyword_en": "", "imagePromptEn": "",
                        "shot": "wide landscape"} for i in range(n)]}


class SleepWrite60Test(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hm2324w_")
        self._old_sleep = script_mod.time.sleep
        script_mod.time.sleep = NoSleep()

    def tearDown(self):
        script_mod.time.sleep = self._old_sleep
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sleep_60_budget_is_80_scenes_14_chunks(self):
        srv = _server()
        n, per = srv._sleep_budget(60)
        self.assertEqual(n, 80)
        self.assertTrue(180 <= per <= 260, per)
        self.assertEqual((n + 5) // 6, 14)

    def test_write_60_min_script_all_80_scenes(self):
        g = _SleepWriter()
        scenes = script_mod.write_scenes(g, make_sleep_plan(80), "자료", 60, 229,
                                         log=lambda *_: None, mode="sleep", preset="economy",
                                         folder=self.tmp)
        self.assertEqual(len(scenes), 80)
        self.assertEqual(len(g.prompts), 14)
        self.assertIn("수면 낭독", g.prompts[0])
        self.assertNotIn("첫 30초 후킹", g.prompts[0])

    def test_quota_on_chunk_falls_back_to_single_scenes(self):
        g = _SleepWriter(quota_on_chunk=True)
        scenes = script_mod.write_scenes(g, make_sleep_plan(8), "자료", 6, 229,
                                         log=lambda *_: None, mode="sleep", preset="economy",
                                         folder=self.tmp)
        self.assertEqual(len(scenes), 8)
        # 6장면 묶음 → 장면 6개 따로, 2장면 묶음 → 장면 2개 따로
        singles = [p for p in g.prompts if "장면 1개" in p]
        self.assertEqual(len(singles), 8)
        self.assertEqual(len(g.prompts), 10)

    def test_quota_all_raises_with_saved_point(self):
        g = _SleepWriter(quota_all=True)
        with self.assertRaises(script_mod.GeminiError) as cm:
            script_mod.write_scenes(g, make_sleep_plan(8), "자료", 6, 229,
                                    log=lambda *_: None, mode="sleep", preset="economy",
                                    folder=self.tmp)
        self.assertIn("무료 한도", str(cm.exception))
        self.assertIn("묶음까지 저장", str(cm.exception))
        # 6장면 묶음 → 장면 1개로 나눠 보다 첫 장면에서 막히고 멈춘다 (6번 반복하지 않는다)
        self.assertEqual(len(g.prompts), 2)

    def test_quota_after_first_chunk_keeps_progress(self):
        quota_on = {"v": False, "chunks": 0}

        class G(_SleepWriter):
            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                n = self._count(prompt)
                if n > 1:
                    quota_on["chunks"] += 1
                    if quota_on["chunks"] == 2:
                        quota_on["v"] = True
                if quota_on["v"]:
                    raise script_mod.GeminiError(
                        "Gemini 무료 한도를 다 썼습니다 — 무료 모델 4개를 모두 확인했습니다(429).")
                return "\n\n".join(
                    "[장면: 경복궁 | palace %d]\n밤바람이 창문을 스쳤습니다. 불빛이 조용히 흔들렸습니다. "
                    "이야기가 천천히 이어집니다." % i for i in range(n))

        g = G()
        with self.assertRaises(script_mod.GeminiError) as cm:
            script_mod.write_scenes(g, make_sleep_plan(12), "자료", 9, 229,
                                    log=lambda *_: None, mode="sleep", preset="economy",
                                    folder=self.tmp)
        self.assertIn("1/2 묶음까지 저장", str(cm.exception))
        with open(os.path.join(self.tmp, script_mod.PROGRESS_FILE), encoding="utf-8") as f:
            p = json.load(f)
        self.assertIn("0", p["chunks"])
        self.assertEqual(len(p["chunks"]["0"]), 6)
        # 1번 묶음(성공) + 2번 묶음(막힘) + 장면 1개(첫 장면에서 막힘) = 3번에 멈춘다
        self.assertEqual(len(g.prompts), 3)


# ------------------------------------------------------------------ 5. 유료 키 / 0원 고정
class ScriptKeyChoiceTest(unittest.TestCase):
    def test_paid_key_only_when_not_free_only(self):
        srv = _server()
        g_free = srv._script_gemini({"geminiKeys": ["k1"], "paidGeminiKey": "p1",
                                     "freeOnly": True})
        self.assertEqual(g_free.keys, ["k1"])
        self.assertEqual(g_free.paid_keys, [])
        g_paid = srv._script_gemini({"geminiKeys": ["k1"], "paidGeminiKey": "p1",
                                     "freeOnly": False})
        self.assertEqual(g_paid.keys, ["k1"])
        self.assertEqual(g_paid.paid_keys, ["p1"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
