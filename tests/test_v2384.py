# -*- coding: utf-8 -*-
"""v2.3.84 — 🐕 이웃 깨우기 v2 — 집 PC 로컬 신호만 (0원 · 표준 라이브러리만).

    python -m unittest tests.test_v2384 -v

v2.3.82 는 GitHub 의 roichanggo_state.json at 을 토큰으로 읽으려 했지만 비공개 저장소라 조용히 넘어갔다.
v2.3.84 는 GitHub 를 전혀 읽지 않는다 —
  ① http://127.0.0.1:4311/ 프로버트(5초) → 응답 없으면 로이창고_서버.bat /quiet 최소화 → 8초 뒤 재확인
  ② tasklist / PowerShell 의 창 제목·명령줄로 「로이창고 자동 업데이트」 프로세스 생존 확인 →
     없으면 로이창고_자동업데이트.bat 최소화 시작 (cmd /c start /min "" <bat>)
  ③ 4311 이 살아 있으면 webbrowser.open(4311) 로 화면 한 번
  ④ 한 일·실패 원인을 [roi_wake] 로그(콜백 + roi_wake.log)에 남기고 15분 쿨다운 · 정상이면 로그 0
"""
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import version as version_mod               # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2384_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 84))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_v2384_wake_symbols_kept(self):
        src = _read(os.path.join("engine", "roi_wake.py"))
        for token in ("roi_wake.log", "로이창고_자동업데이트.bat", "로이창고 자동 업데이트"):
            self.assertIn(token, src, token)


if __name__ == "__main__":
    unittest.main()
