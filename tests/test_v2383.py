# -*- coding: utf-8 -*-
"""v2.3.83 — 🎙 Gemini 성우 모델 고르기·쿨다운 대기 수리 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2383 -v

v2.3.81 하드 가드로 재제작하자 gemini-3.8-flash-tts 무료 한도(429)가 말라 10라운드 내내 429만 받고 중단됐다.
  · `_keys_for_try(ready_only=True)` — 쉬는 키를 건드려 쿨다운을 연장하지 않는다
  · `cool_wait_seconds()` — 키가 풀릴 때까지 남은 초를 재서 그만큼 기다린다
  · `_pick_gemini_model()` — 한 문단도 성공하기 전에만 되는 모델 하나를 골라 고정한다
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

from engine import gemini_tts as gtts                    # noqa: E402
from engine import version as version_mod                # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2383_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 83))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_notes_and_readme_describe_tts_quota_fix(self):
        v = json.loads(_read("version.json"))
        notes = v.get("notes") or ""
        for word in ("v2.3.83", "cool_wait_seconds", "모델"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertIn("## v2.3.83 자세히", readme)
        self.assertIn("## v2.3.82 자세히", readme)
        self.assertIn("## v2.3.81 자세히", readme)

    def test_wiring(self):
        sp = _read(os.path.join("engine", "speech.py"))
        gs = _read(os.path.join("engine", "gemini_tts.py"))
        for token in ("_pick_gemini_model", "gemini_model_lock.txt", "cool_wait_seconds",
                      "ready_only=bool(lock_model)", "lk2"):
            self.assertIn(token, gs + sp, token)
        self.assertTrue(hasattr(gtts, "cool_wait_seconds"))


if __name__ == "__main__":
    unittest.main()
