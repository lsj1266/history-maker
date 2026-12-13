# -*- coding: utf-8 -*-
"""v2.2.7 — Gemini '400 Request contains an invalid argument.' 자동 복구 시험.

실제 Gemini를 부르지 않는다. `script._http`를 가짜로 바꿔 400/429/성공 응답을
차례로 돌려주고, 보낸 payload(모델·generationConfig)를 그대로 검사한다.

    python -m unittest tests.test_gemini_retry -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import script  # noqa: E402

INVALID = {"error": {"message": "Request contains an invalid argument."}, "_status": 400}
KEY_BAD = {"error": {"message": "API key not valid. Please pass a valid API key."}, "_status": 400}
RATE = {"error": {"message": "Resource has been exhausted (e.g. check quota)."}, "_status": 429}


def ok(text="본문"):
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


class FakeGemini(script.Gemini):
    """모델 목록을 네트워크 없이 고정한다."""

    def __init__(self, models, keys=("K1", "K2", "K3")):
        script.Gemini.__init__(self, list(keys), log=lambda *_: None)
        self.fixed = list(models)

    def _list_models(self, key):
        return list(self.fixed), {}


class FakeHttp:
    """정해진 응답을 순서대로 돌려주고, 보낸 url·payload를 기록한다."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, url, payload=None, timeout=180):
        self.calls.append({"url": url, "model": script.urllib.parse.unquote(
            url.split("/models/")[1].split(":generateContent")[0]), "payload": payload})
        if not self.replies:
            return {"error": {"message": "no more fake replies"}, "_status": 599}
        return self.replies.pop(0)

    def gen(self, i=0):
        return self.calls[i]["payload"]["generationConfig"]


class RetryTest(unittest.TestCase):
    def setUp(self):
        self._old = script._http

    def tearDown(self):
        script._http = self._old

    def run_gemini(self, replies, models, **kw):
        fake = FakeHttp(replies)
        script._http = fake
        g = FakeGemini(models)
        out = g.generate("프롬프트", **kw)
        return g, fake, out

    # ------------------------------------------------ 모델 선택
    def test_stable_model_before_preview(self):
        g = FakeGemini(["gemini-1.5-flash", "gemini-3-flash-preview",
                        "gemini-2.0-flash", "gemini-2.5-flash"])
        self.assertEqual(g.discover_models(),
                         ["gemini-2.5-flash", "gemini-2.0-flash",
                          "gemini-1.5-flash", "gemini-3-flash-preview"])

    def test_gemini3_never_gets_thinking_budget(self):
        g, fake, out = self.run_gemini([ok()], ["gemini-3-flash-preview"])
        self.assertNotIn("thinkingConfig", fake.gen())
        self.assertEqual(out, "본문")

    def test_gemini25_gets_thinking_budget_zero(self):
        _g, fake, _out = self.run_gemini([ok()], ["gemini-2.5-flash"])
        self.assertEqual(fake.gen()["thinkingConfig"], {"thinkingBudget": 0})

    # ------------------------------------------------ 400 복구
    def test_invalid_argument_drops_thinking_and_retries_same_model(self):
        g, fake, out = self.run_gemini([INVALID, ok("복구")], ["gemini-2.5-flash"])
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(fake.calls[0]["model"], "gemini-2.5-flash")
        self.assertEqual(fake.calls[1]["model"], "gemini-2.5-flash")
        self.assertIn("thinkingConfig", fake.calls[0]["payload"]["generationConfig"])
        self.assertNotIn("thinkingConfig", fake.calls[1]["payload"]["generationConfig"])
        self.assertIn("gemini-2.5-flash", g.think_off)
        self.assertNotIn("gemini-2.5-flash", g.bad_models)
        self.assertEqual(out, "복구")

    def test_400_message_without_thinking_still_recovers(self):
        """원인 단어('thinking')가 메시지에 없어도 400이면 설정을 푼다 — 이번 사고의 핵심."""
        self.assertNotIn("thinking", INVALID["error"]["message"].lower())
        g, fake, out = self.run_gemini([INVALID, ok()], ["gemini-2.5-flash"])
        self.assertEqual(out, "본문")
        self.assertTrue(g.think_off)

    def test_max_tokens_clamped_for_old_models(self):
        _g, fake, _out = self.run_gemini([ok()], ["gemini-2.0-flash"], max_tokens=20000)
        self.assertEqual(fake.gen()["maxOutputTokens"], 8192)
        _g, fake, _out = self.run_gemini([ok()], ["gemini-1.5-flash"], max_tokens=9000)
        self.assertEqual(fake.gen()["maxOutputTokens"], 8192)

    def test_new_models_keep_large_max_tokens(self):
        _g, fake, _out = self.run_gemini([ok()], ["gemini-2.5-flash"], max_tokens=13000)
        self.assertEqual(fake.gen()["maxOutputTokens"], 13000)

    def test_400_without_thinking_skips_straight_to_output_clamp(self):
        # gemini-2.0-flash 에는 thinking 을 보내지 않는다 → 같은 요청 반복 없이 바로 2단계
        g, fake, out = self.run_gemini([INVALID, ok('{"b": 2}')], ["gemini-2.0-flash"],
                                       max_tokens=20000, json_mode=True)
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(fake.gen(0)["responseMimeType"], "application/json")
        self.assertNotIn("responseMimeType", fake.gen(1))
        self.assertEqual(fake.gen(1)["maxOutputTokens"], 8192)
        self.assertEqual(out, '{"b": 2}')

    def test_second_400_clamps_output_and_disables_json_mode(self):
        # 2.5-flash · json_mode=True · max_tokens 큼 → 400 두 번이면 8192 + JSON 모드 끔
        g, fake, out = self.run_gemini([INVALID, INVALID, ok('{"a": 1}')],
                                       ["gemini-2.5-flash"], max_tokens=20000, json_mode=True)
        self.assertEqual(len(fake.calls), 3)
        last = fake.calls[2]["payload"]["generationConfig"]
        self.assertEqual(last["maxOutputTokens"], 8192)
        self.assertNotIn("responseMimeType", last)
        self.assertNotIn("thinkingConfig", last)
        self.assertEqual(fake.calls[0]["payload"]["generationConfig"]["responseMimeType"],
                         "application/json")
        self.assertEqual(out, '{"a": 1}')

    def test_model_excluded_after_repeated_400(self):
        g, fake, out = self.run_gemini([INVALID, INVALID, INVALID, ok("다른 모델")],
                                       ["gemini-2.5-flash", "gemini-2.0-flash"])
        self.assertEqual([c["model"] for c in fake.calls],
                         ["gemini-2.5-flash"] * 3 + ["gemini-2.0-flash"])
        self.assertIn("gemini-2.5-flash", g.bad_models)
        self.assertNotIn("gemini-2.5-flash", g.discover_models())
        self.assertEqual(out, "다른 모델")

    def test_excluded_model_not_used_next_call(self):
        fake = FakeHttp([INVALID, INVALID, INVALID, ok("1")])
        script._http = fake
        g = FakeGemini(["gemini-2.5-flash", "gemini-2.0-flash"])
        g.generate("첫 번째")
        script._http = FakeHttp([ok("2")])
        g.generate("두 번째")
        self.assertEqual(script._http.calls[0]["model"], "gemini-2.0-flash")

    def test_all_models_400_raises_friendly_error(self):
        with self.assertRaises(script.GeminiError) as cm:
            self.run_gemini([INVALID] * 9, ["gemini-2.0-flash", "gemini-1.5-flash"])
        self.assertIn("invalid argument", str(cm.exception))
        self.assertIn("잠시 뒤 다시 시도", str(cm.exception))

    def test_api_key_400_excludes_key_only(self):
        g, fake, out = self.run_gemini([KEY_BAD, ok("키2")], ["gemini-2.5-flash"])
        self.assertIn("K1", g.dead)
        self.assertEqual(fake.gen(1)["thinkingConfig"], {"thinkingBudget": 0})
        self.assertEqual(out, "키2")

    def test_429_moves_to_next_key(self):
        g, fake, out = self.run_gemini([RATE, ok("키2")], ["gemini-2.5-flash"])
        self.assertEqual(out, "키2")
        self.assertGreater(g.cool["K1"], 0)

    def test_json_mode_alone_does_not_send_thinking_to_gemini3(self):
        g, fake, out = self.run_gemini([ok('{"ok": true}')], ["gemini-3-flash-preview"],
                                       json_mode=True, max_tokens=1200)
        gen = fake.gen()
        self.assertEqual(gen["responseMimeType"], "application/json")
        self.assertNotIn("thinkingConfig", gen)

    # ------------------------------------------------ 이미지(Vision) 경로
    def test_vision_parts_survive_400_recovery(self):
        fake = FakeHttp([INVALID, ok("캡처 읽음")])
        script._http = fake
        g = FakeGemini(["gemini-2.5-flash"])
        out = g.generate_with_images("이 캡처를 읽어라",
                                     [{"mime": "image/jpeg", "b64": "QUJD"}], max_tokens=2000)
        self.assertEqual(out, "캡처 읽음")
        for c in fake.calls:
            parts = c["payload"]["contents"][0]["parts"]
            self.assertEqual(parts[0]["text"], "이 캡처를 읽어라")
            self.assertEqual(parts[1]["inline_data"]["data"], "QUJD")
        self.assertNotIn("thinkingConfig", fake.calls[1]["payload"]["generationConfig"])

    # ------------------------------------------------ 대본 집필 경로
    def test_write_big_token_request_is_clamped(self):
        """write_scenes 가 만드는 큰 max_tokens 도 모델 상한으로 잘린다."""
        g = FakeGemini(["gemini-2.0-flash"])
        payload = g._build_payload([{"text": "x"}], "gemini-2.0-flash",
                                   6 * 900 * 2 + 700, 0.9, False)
        self.assertLessEqual(payload["generationConfig"]["maxOutputTokens"], 8192)


if __name__ == "__main__":
    unittest.main(verbosity=2)
