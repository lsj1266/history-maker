# -*- coding: utf-8 -*-
"""v2.3.82 — 🐕 이웃 깨우기(로이창고 4311 살아 있게) (0원 · 표준 라이브러리만).

    python -m unittest tests.test_v2382 -v

성재님 2026-12-31: 집 PC의 로이창고(다른 프로그램 · 포트 4311) 창이 06:15부터 얼어 동기화가 멈춘 채
v3.5.227 을 받지 못했는데, 같은 PC의 영상공장(Python 서버)은 살아 있었다. 그래서 영상공장 서버가
3분마다 로이창고 상태(sync/roichanggo_state.json 의 at ms)를 읽어 10분 넘게 낡으면(멈춤)
① 127.0.0.1:4311 프로버트 ② 응답 없으면 C:\로이창고\로이창고_서버.bat /quiet 최소화 실행
③ 8초 뒤 브라우저로 4311 화면 열기 ④ 로그 한 줄 ⑤ 15분 쿨다운. 정상이면 아무 것도 안 한다(로그 0).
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

from engine import version as version_mod               # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2382_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 82))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertIn("history-maker-%s.zip" % cur, v["zipFallback"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])

    def test_notes_and_readme_describe_neighbor_wake(self):
        v = json.loads(_read("version.json"))
        notes = v.get("notes") or ""
        for word in ("이웃 깨우기", "로이창고", "v2.3.82"):
            self.assertIn(word, notes, word)
        readme = _read("README_사용법.md")
        self.assertIn("## v2.3.82 자세히", readme)
        self.assertIn("이웃 깨우기", readme)
        self.assertIn("## v2.3.81 자세히", readme)


if __name__ == "__main__":
    unittest.main()
