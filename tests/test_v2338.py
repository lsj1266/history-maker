# -*- coding: utf-8 -*-
"""v2.3.38 — 🛠 회차별 원리·공학(how_it_works) 교대 (생활상식 20% 축 안 50:50 · offset 영속 저장).

문제: 자동 배치 편수(auto.COUNTS = 1, 3, 5)가 1·3·5편이면 생활상식 축 슬롯이 1편뿐이라
      how_it_works_sequence(1, share=50, offset=0) 이 늘 home 을 반환 → 실제 자동 배치에서
      원리·공학 쇼츠가 영원히 안 뽑혔다.

해결:
  · how_it_works_sequence(offset) = '지금까지 배정된 home 슬롯 누적 수'(전역 위치).
    가중 라운드로빈 주기 100/gcd(share,100) 에서 offset 위치부터 n개를 잘라 준다.
  · pick_topics(..., how_offset=None) — 넘기면 생활상식 축 교대에 그 누적 offset 사용,
    생략하면 기존처럼 offset 사용(호환 유지).
  · .auto_state.json(util.BASE) 에 {"homeOffset": 누적 슬롯 수} 를 저장/증가.
  · start_auto_batch: load → pick_topics(how_offset) → 이번 home 슬롯 수만큼 advance + 로그.

    python -m unittest tests.test_v2338 -v
"""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import golden_axes as gx       # noqa: E402
from engine import health as health_mod    # noqa: E402
from engine import how_it_works as hiw     # noqa: E402
from engine import shorts as shorts_mod    # noqa: E402
from engine import updater as updater_mod  # noqa: E402
from engine import util as util_mod        # noqa: E402
from engine import version as version_mod  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2338_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전·배포·문서
class VersionTest(unittest.TestCase):
    def test_version_is_2338_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 38))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        self.assertTrue(str(v.get("notes") or "").strip())

    def test_readme_mentions_v2338_rotation(self):
        readme = open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8").read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        for w in ("v2.3.38", "회차별", "원리·공학", "교대", ".auto_state.json", "how_offset"):
            self.assertIn(w, readme, w)
        self.assertIn("## v2.3.38 자세히", readme)
        # 앞선 문서 절(2.3.37·2.3.36)은 그대로 남는다
        self.assertIn("## v2.3.37 자세히", readme)
        self.assertIn("v2.3.36 (2026-12-23)", readme)
        # 앞선 회귀 검사 구간(README[:9000] · [:12000])을 밀지 않았는지 (v2.3.58 16000→18000 · v2.3.61 18000→19500 (v2.3.62)·→21500 (v2.3.63)·v2.3.65 21500→24500)
        # v2.3.77 상단 v2.3.77 절 추가로 30000 → 38000
        self.assertIn("2.3.30", readme[:38000])
        self.assertIn("2.3.24", readme[:38000])

    def test_state_file_is_git_and_zip_ignored(self):
        ig = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read()
        self.assertIn(".auto_state.json", ig)
        br = open(os.path.join(ROOT, "build_release.py"), encoding="utf-8").read()
        self.assertIn('".auto_state.json"', br)
        self.assertEqual(gx.AUTO_STATE_FILE, ".auto_state.json")


# ---------------------------------------------------------------- ② how_it_works_sequence 전역 offset
class HowSequenceOffsetTest(unittest.TestCase):
    def test_single_slot_alternates_by_offset(self):
        # 5편 배치(생활상식 슬롯 1편)에서 회차 offset 0,1,2,3… → home, how, home, how…
        got = [gx.how_it_works_sequence(1, 50, offset=k)[0] for k in range(8)]
        self.assertEqual(got, ["home", "how_it_works"] * 4)
        for k, want in enumerate(got):
            self.assertEqual(gx.how_it_works_sequence(1, 50, offset=k), [want])

    def test_existing_offset_zero_contract_unchanged(self):
        self.assertEqual(gx.how_it_works_sequence(4), ["home", "how_it_works", "home", "how_it_works"])
        self.assertEqual(gx.how_it_works_counts(4), {"home": 2, "how_it_works": 2})
        self.assertEqual(gx.how_it_works_counts(10), {"home": 5, "how_it_works": 5})
        self.assertEqual(gx.how_it_works_sequence(4, 0), ["home"] * 4)
        self.assertEqual(gx.how_it_works_sequence(4, 100), ["how_it_works"] * 4)
        self.assertEqual(gx.how_it_works_counts(4, 25), {"home": 3, "how_it_works": 1})
        self.assertEqual(gx.how_it_works_counts(4, 75), {"home": 1, "how_it_works": 3})
        # v2.3.36 계약: offset=1 이면 첫 자리가 how_it_works
        self.assertEqual(gx.how_it_works_sequence(4, 50, offset=1)[0], "how_it_works")
        self.assertEqual(gx.how_it_works_sequence(4, 50, offset=1),
                         ["how_it_works", "home", "how_it_works", "home"])

    def test_offset_is_global_slice_of_sequence(self):
        for sh in (25, 30, 50, 60, 75):
            full = gx.how_it_works_sequence(12, sh)
            for k in range(7):
                self.assertEqual(gx.how_it_works_sequence(4, sh, offset=k), full[k:k + 4],
                                 "share=%s offset=%d" % (sh, k))
            # 1편 슬롯도 전역 위치를 따른다
            for k in range(6):
                self.assertEqual(gx.how_it_works_sequence(1, sh, offset=k), [full[k]])

    def test_offset_is_periodic_and_safe(self):
        from math import gcd
        for sh in (20, 25, 30, 40, 50, 60, 75, 80):
            period = 100 // gcd(sh, 100)
            base = gx.how_it_works_sequence(3, sh, offset=0)
            self.assertEqual(gx.how_it_works_sequence(3, sh, offset=period), base)
            self.assertEqual(gx.how_it_works_sequence(3, sh, offset=period * 250), base)
        # 큰 offset 도 빠르게 · 음수/이상값은 0으로
        self.assertEqual(gx.how_it_works_sequence(1, 50, offset=10 ** 9)[0], "home")
        self.assertEqual(gx.how_it_works_sequence(2, 50, offset=-5), ["home", "how_it_works"])
        self.assertEqual(gx.how_it_works_sequence(2, 50, offset="bad"), ["home", "how_it_works"])
        self.assertEqual(gx.how_it_works_sequence(0, 50, offset=3), [])
        # share 경계는 offset 과 무관
        for k in (0, 1, 2, 7):
            self.assertEqual(gx.how_it_works_sequence(2, 0, offset=k), ["home", "home"])
            self.assertEqual(gx.how_it_works_sequence(2, 100, offset=k), ["how_it_works"] * 2)

    def test_long_alternation_never_repeats_at_50(self):
        seq = gx.how_it_works_sequence(40, 50)
        for a, b in zip(seq, seq[1:]):
            self.assertNotEqual(a, b)
        # 1편씩 40회차 교대도 정확히 20:20
        one = [gx.how_it_works_sequence(1, 50, offset=k)[0] for k in range(40)]
        self.assertEqual(one.count("home"), 20)
        self.assertEqual(one.count("how_it_works"), 20)


# ---------------------------------------------------------------- ③ pick_topics how_offset
class PickTopicsHowOffsetTest(unittest.TestCase):
    def _homes(self, items):
        return [g for g in items if g["axis"] == "home"]

    def test_five_item_pick_alternates_with_how_offset(self):
        wants = [None, "how_it_works", None, "how_it_works", None, "how_it_works"]
        for k, want in enumerate(wants):
            got = gx.pick_topics(5, exclude=[], settings={}, how_offset=k)
            self.assertEqual([g["axis"] for g in got],
                             ["health", "money", "home", "health", "health"])
            homes = self._homes(got)
            self.assertEqual(len(homes), 1, "5편 배치의 생활상식 슬롯은 1편")
            self.assertEqual(homes[0].get("format"), want, "how_offset=%d" % k)
            if want:
                h = homes[0]
                self.assertEqual(h["formatLabel"], hiw.FORMAT_LABEL)
                self.assertEqual(h["stageOrder"], list(hiw.STAGES))
                self.assertTrue(h["seedKey"])
                self.assertTrue(h["howItWorks"]["ok"])
                self.assertEqual([x["stage"] for x in h["howItWorks"]["stages"]],
                                 list(hiw.STAGES))
                self.assertEqual(len(h["howItWorks"]["queries"]), 5)
                self.assertEqual(h["title"], hiw.SEED_BY_KEY[h["seedKey"]]["title"])
                self.assertEqual(h["axisLabel"], gx.AXIS_BY_KEY["home"]["label"])
                self.assertEqual(h["ratio"], 20)
            # 건강·연금 축에는 원리·공학이 섞이지 않는다
            for g in got:
                if g["axis"] in ("health", "money"):
                    self.assertNotIn("format", g)

    def test_how_offset_none_keeps_old_contract(self):
        # how_offset 생략 = 기존처럼 offset 사용. 10편이면 생활상식 2편 중 1편 원리·공학
        got = gx.pick_topics(10, exclude=[], settings={})
        homes = self._homes(got)
        self.assertEqual(len(homes), 2)
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 1)
        # how_offset=0 명시와 동일
        got0 = gx.pick_topics(10, exclude=[], settings={}, how_offset=0)
        self.assertEqual([g.get("format") for g in self._homes(got0)],
                         [g.get("format") for g in homes])
        # offset=1 (how_offset 생략) 도 기존처럼 1편 원리·공학
        got1 = gx.pick_topics(10, exclude=[], settings={}, offset=1)
        self.assertEqual(sum(1 for g in self._homes(got1)
                             if g.get("format") == "how_it_works"), 1)
        # 4편(생활상식 1편)은 기본이 home, how_offset=1 이면 원리·공학
        self.assertNotIn("format", self._homes(gx.pick_topics(4, settings={}))[0])
        self.assertEqual(self._homes(gx.pick_topics(4, settings={}, how_offset=1))[0].get("format"),
                         "how_it_works")
        # axis offset(offset)는 how_offset 과 따로 논다
        got_off = gx.pick_topics(5, settings={}, offset=1, how_offset=0)
        self.assertEqual(len(self._homes(got_off)), 1)
        self.assertNotIn("format", self._homes(got_off)[0])

    def test_boundaries_disabled_share0_share100(self):
        for k in (0, 1, 2, 3):
            off = gx.pick_topics(10, settings={"topicAxes": {"howItWorks": {"enabled": False}}},
                                 how_offset=k)
            self.assertEqual([g for g in off if g.get("format") == "how_it_works"], [])
            z = gx.pick_topics(10,
                               settings={"topicAxes": {"howItWorks": {"enabled": True, "share": 0}}},
                               how_offset=k)
            self.assertEqual([g for g in z if g.get("format") == "how_it_works"], [])
            full = gx.pick_topics(5,
                                  settings={"topicAxes": {"howItWorks": {"enabled": True,
                                                                         "share": 100}}},
                                  how_offset=k)
            homes = self._homes(full)
            self.assertEqual(len(homes), 1)
            self.assertEqual(homes[0].get("format"), "how_it_works", "share=100 k=%d" % k)

    def test_consecutive_how_picks_use_different_seeds(self):
        h1 = self._homes(gx.pick_topics(5, exclude=[], settings={}, how_offset=1))[0]
        h2 = self._homes(gx.pick_topics(5, exclude=[h1["title"]], settings={}, how_offset=3))[0]
        self.assertEqual(h1.get("format"), "how_it_works")
        self.assertEqual(h2.get("format"), "how_it_works")
        self.assertNotEqual(h1["seedKey"], h2["seedKey"])
        self.assertNotEqual(h1["title"], h2["title"])


# ---------------------------------------------------------------- ④ .auto_state.json 영속 저장
class PersistenceTest(Base):
    def test_save_load_advance_roundtrip(self):
        p = gx.auto_state_path(base=self.td)
        self.assertTrue(p.endswith(".auto_state.json"))
        self.assertEqual(gx.load_home_offset(base=self.td), 0)
        self.assertEqual(gx.advance_home_offset(1, base=self.td), 1)
        self.assertEqual(gx.load_home_offset(base=self.td), 1)
        data = json.loads(open(p, encoding="utf-8").read())
        self.assertEqual(data["homeOffset"], 1)
        self.assertTrue(data.get("updatedAt"))
        self.assertEqual(gx.advance_home_offset(3, base=self.td), 4)
        self.assertEqual(gx.load_home_offset(base=self.td), 4)
        # 0 이하/0 슬롯은 늘지 않는다
        self.assertEqual(gx.advance_home_offset(0, base=self.td), 4)
        self.assertEqual(gx.advance_home_offset(-5, base=self.td), 4)
        self.assertEqual(gx.save_home_offset(-9, base=self.td), 0)
        self.assertEqual(gx.load_home_offset(base=self.td), 0)

    def test_corrupt_or_missing_file_is_zero(self):
        p = gx.auto_state_path(base=self.td)
        self.assertEqual(gx.load_home_offset(path=os.path.join(self.td, "없는파일.json")), 0)
        with open(p, "w", encoding="utf-8") as f:
            f.write("{깨진 json")
        self.assertEqual(gx.load_home_offset(base=self.td), 0)
        self.assertEqual(gx.advance_home_offset(2, base=self.td), 2)
        self.assertEqual(gx.load_home_offset(base=self.td), 2)
        # 숫자만 들어 있는 옛/단순 형식도 읽는다
        with open(p, "w", encoding="utf-8") as f:
            json.dump(7, f)
        self.assertEqual(gx.load_home_offset(base=self.td), 7)

    def test_path_follows_util_base_dynamically(self):
        old = (util_mod.BASE,)
        util_mod.BASE = self.td
        self.addCleanup(lambda: setattr(util_mod, "BASE", old[0]))
        self.assertEqual(gx.auto_state_path(), os.path.join(self.td, ".auto_state.json"))
        self.assertEqual(gx.advance_home_offset(1), 1)
        self.assertTrue(os.path.isfile(os.path.join(self.td, ".auto_state.json")))
        self.assertEqual(gx.load_home_offset(), 1)


# ---------------------------------------------------------------- ⑤ 서버 start_auto_batch 회차 교대
class ServerRotationTest(Base):
    def _server(self, tmp, settings=None):
        spec = importlib.util.spec_from_file_location("srv_hiw2338", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(tmp, "설정.json")
        util_mod.BASE = tmp
        util_mod.OUTPUT_ROOT = os.path.join(tmp, "영상")
        srv.util = util_mod
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        util_mod.write_json(util_mod.SETTINGS_PATH,
                            settings or {"geminiKeys": ["k"], "mode": "health"})
        return srv

    @staticmethod
    def _home(topics):
        """축 순서는 history offset 으로 회전할 수 있으므로 axis=='home' 슬롯을 찾아 돌려준다."""
        hits = [(i, t) for i, t in enumerate(topics) if t.get("axis") == "home"]
        assert len(hits) == 1, hits
        return hits[0]

    def _run(self, srv, seen, body, settings=None):
        """start_auto_batch 1회 — 스레드·주제기억만 가짜로 바꿔 큐 등록까지만 본다."""
        if settings is not None:
            util_mod.write_json(util_mod.SETTINGS_PATH, settings)

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                pass

            def start(self):
                return None

        with mock.patch.object(srv.threading, "Thread", DummyThread), \
                mock.patch.object(srv.auto_mod, "history_titles", side_effect=lambda: list(seen)), \
                mock.patch.object(srv.topics_mod, "remember_topics",
                                  side_effect=lambda ts, st=None: seen.extend(ts)):
            code, out = srv.start_auto_batch(body)
        srv.RUNNING["id"] = None          # 가짜 스레드라 RUNNING 이 풀리지 않는다
        self.assertEqual(code, 200, out)
        return out, srv.BATCHES[out["id"]]

    def test_four_consecutive_five_item_batches_alternate_and_persist(self):
        srv = self._server(self.td)
        state_path = os.path.join(self.td, ".auto_state.json")
        self.assertFalse(os.path.exists(state_path))
        seen = []
        formats, seeds, offsets = [], [], []
        for i in range(4):
            out, batch = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"})
            topics = out["topics"]
            self.assertEqual(len(topics), 5)
            self.assertEqual([t["axis"] for t in topics],
                             ["health", "money", "home", "health", "health"])
            home = topics[2]
            formats.append(home.get("format"))
            seeds.append(home.get("seedKey"))
            self.assertEqual(batch.episodes[2]["format"], home.get("format") or "")
            offsets.append(gx.load_home_offset())
            self.assertEqual(json.loads(open(state_path, encoding="utf-8").read())["homeOffset"],
                             i + 1)
            blob = "\n".join(batch.logs)
            self.assertIn("생활상식 축 회차 교대", blob)
            self.assertIn("누적 offset %d → %d" % (i, i + 1), blob)
            time.sleep(0.005)             # 배치 id(밀리초) 충돌 방지
        self.assertEqual(formats, [None, "how_it_works", None, "how_it_works"])
        self.assertEqual(offsets, [1, 2, 3, 4])
        # 두 번의 원리·공학 편은 서로 다른 시드
        self.assertTrue(seeds[1] and seeds[3])
        self.assertNotEqual(seeds[1], seeds[3])
        # 원리·공학 편은 5단계 대본·검색어 페이로드를 달고 있다
        out2, _b = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"},
                             settings={"geminiKeys": ["k"], "mode": "health"})
        # 다섯 번째 회차는 다시 home (offset 4 → 5)
        self.assertNotIn("format", out2["topics"][2])
        self.assertEqual(gx.load_home_offset(), 5)

    def test_three_one_five_item_batches_alternate(self):
        srv = self._server(self.td)
        seen = []
        # 3편 → 생활상식 1편 · offset 0 → home
        out, _b = self._run(srv, seen, {"count": 3, "mode": "health", "action": "local"})
        self.assertEqual(sorted(t["axis"] for t in out["topics"]),
                         ["health", "home", "money"])
        _i, h = self._home(out["topics"])
        self.assertNotIn("format", h)
        self.assertEqual(gx.load_home_offset(), 1)
        time.sleep(0.005)
        # 1편 → 생활상식 슬롯 없음(건강) · offset 그대로
        out1, _b1 = self._run(srv, seen, {"count": 1, "mode": "health", "action": "local"})
        self.assertEqual([t["axis"] for t in out1["topics"]], ["health"])
        self.assertEqual(gx.load_home_offset(), 1)
        time.sleep(0.005)
        # 3편 → offset 1 → how_it_works
        out2, _b2 = self._run(srv, seen, {"count": 3, "mode": "health", "action": "local"})
        _i2, h2 = self._home(out2["topics"])
        self.assertEqual(h2.get("format"), "how_it_works")
        self.assertEqual(gx.load_home_offset(), 2)
        time.sleep(0.005)
        # 5편 → offset 2 → home, 다음 5편 → offset 3 → how_it_works
        out3, _b3 = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"})
        _i3, h3 = self._home(out3["topics"])
        self.assertNotIn("format", h3)
        self.assertEqual(gx.load_home_offset(), 3)
        time.sleep(0.005)
        out4, _b4 = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"})
        _i4, h4 = self._home(out4["topics"])
        self.assertEqual(h4.get("format"), "how_it_works")
        self.assertEqual(gx.load_home_offset(), 4)

    def test_server_boundary_settings(self):
        srv = self._server(self.td)
        seen = []
        base = {"geminiKeys": ["k"], "mode": "health"}
        # share=0 → offset 이 홀수여도 항상 home
        out, _b = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"},
                            settings=dict(base, topicAxes={"howItWorks": {"enabled": True,
                                                                          "share": 0}}))
        self.assertNotIn("format", self._home(out["topics"])[1])
        self.assertEqual(gx.load_home_offset(), 1)
        time.sleep(0.005)
        # enabled=False → 항상 home
        out, _b = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"},
                            settings=dict(base, topicAxes={"howItWorks": {"enabled": False,
                                                                          "share": 50}}))
        self.assertNotIn("format", self._home(out["topics"])[1])
        self.assertEqual(gx.load_home_offset(), 2)
        time.sleep(0.005)
        # share=100 → 항상 how_it_works
        out, _b = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"},
                            settings=dict(base, topicAxes={"howItWorks": {"enabled": True,
                                                                          "share": 100}}))
        self.assertEqual(self._home(out["topics"])[1].get("format"), "how_it_works")
        self.assertEqual(gx.load_home_offset(), 3)

    def test_direct_how_payload_does_not_advance_offset(self):
        srv = self._server(self.td)
        payload = hiw.topic_payload(hiw.SEED_BY_KEY["tetrapod"])["howItWorks"]
        seen = []
        out, batch = self._run(srv, seen, {
            "count": 1, "mode": "health", "action": "local",
            "format": hiw.FORMAT, "howItWorks": payload, "seedKey": "tetrapod"})
        self.assertEqual(out["topics"][0]["format"], hiw.FORMAT)
        self.assertEqual(gx.load_home_offset(), 0)
        self.assertFalse(os.path.exists(os.path.join(self.td, ".auto_state.json")))

    def test_how_episode_from_rotation_takes_independent_pipeline(self):
        srv = self._server(self.td)
        seen = []
        out, batch = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"})
        self.assertNotIn("format", self._home(out["topics"])[1])
        time.sleep(0.005)
        out2, batch2 = self._run(srv, seen, {"count": 5, "mode": "health", "action": "local"})
        hi, topic = self._home(out2["topics"])
        self.assertEqual(topic.get("format"), hiw.FORMAT)
        self.assertTrue(topic["howItWorks"]["ok"])
        self.assertEqual(batch2.episodes[hi]["format"], hiw.FORMAT)
        self.assertEqual(batch2.episodes[hi]["howItWorks"]["seedKey"], topic["seedKey"])
        blob = "\n".join(batch2.logs)
        self.assertIn("원리·공학 쇼츠 1편", blob)
        self.assertIn("upload:false", blob)
        # 회전으로 뽑힌 how_it_works 주제를 배치가 그대로 job.base 로 넘기면 독립 파이프라인 분기
        job = srv.Job(topic["title"], 5)
        job.base = {"mode": "health", "deferShare": True, "format": topic["format"],
                    "seedKey": topic["seedKey"], "howItWorks": topic["howItWorks"]}
        self.assertTrue(hiw.is_how_it_works_job(job.base))
        called = []

        def fake_how(j, s):
            called.append(j)
            return {"ok": True}

        with mock.patch.object(srv, "_run_how_it_works_pipeline", side_effect=fake_how):
            res = srv.run_pipeline(job)
        self.assertEqual(len(called), 1)
        self.assertEqual(res, {"ok": True})
        # 일반 건강 편은 이 분기를 타지 않는다 (키 없음 → 기존 오류 경로)
        plain = srv.Job("어깨가 아플 때 스트레칭", 5)
        plain.base = {"mode": "health", "deferShare": True}
        self.assertFalse(hiw.is_how_it_works_job(plain.base))
        with mock.patch.object(srv, "_run_how_it_works_pipeline", side_effect=fake_how):
            try:
                srv.run_pipeline(plain)
            except Exception:
                pass
        self.assertEqual(len(called), 1, "일반 건강 편은 원리·공학 분기를 타면 안 된다")

    def test_server_source_wiring(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        # v2.3.41 — 채널별 상태 파일(channel=) 인자가 붙어도 같은 함수 호출을 유지한다
        for w in ("axes_mod.load_home_offset(", "how_offset=_how_off",
                  "axes_mod.advance_home_offset(_home_slots", "생활상식 축 회차 교대",
                  "def start_auto_batch", "_run_how_it_works_pipeline(job, s)",
                  "axes_mod.how_line(s)", "howItWorksEnabled", "howItWorksShare"):
            self.assertIn(w, src, w)


# ---------------------------------------------------------------- ⑥ 기존 건강·연금·essay 무결성
class RegressionIntegrityTest(Base):
    def test_health_money_home_ratios_and_axes_unchanged(self):
        self.assertEqual(gx.DEFAULT_RATIOS, {"health": 50, "money": 30, "home": 20})
        self.assertEqual(gx.counts_for(10), {"health": 5, "money": 3, "home": 2})
        seq = gx.weighted_sequence(10)
        run, best = 1, 1
        for a, b in zip(seq, seq[1:]):
            run = run + 1 if a == b else 1
            best = max(best, run)
        self.assertLessEqual(best, 2)
        self.assertIn("집 관리·가전·생활 반전 상식 20%", gx.ratio_line({}))
        self.assertIn("원리·공학 50%", gx.summary({})["line"])
        self.assertTrue(gx.normalize({})["enabled"])
        got = gx.pick_topics(10, exclude=[], settings={})
        self.assertEqual([g["axis"] for g in got].count("health"), 5)
        self.assertEqual([g["axis"] for g in got].count("money"), 3)
        homes = [g for g in got if g["axis"] == "home"]
        self.assertEqual(len(homes), 2)
        self.assertEqual(sum(1 for g in homes if g.get("format") == "how_it_works"), 1)

    def test_settings_state_and_how_line_unchanged(self):
        # 상태 payload 의 topicAxes.howItWorks 는 {enabled, share} 그대로 (homeOffset 미노출)
        self.assertEqual(gx.summary({})["howItWorks"], {"enabled": True, "share": 50})
        self.assertNotIn("homeOffset", gx.summary({})["howItWorks"])
        n = gx.normalize({"topicAxes": {"howItWorks": {"enabled": False, "share": 300}}})
        self.assertEqual(n["howItWorks"], {"enabled": False, "share": 100})
        self.assertEqual(gx.normalize({})["howItWorks"], {"enabled": True, "share": 50})
        self.assertIn("꺼짐", gx.how_line({"topicAxes": {"howItWorks": {"enabled": False}}}))
        self.assertIn("0%", gx.how_line({"topicAxes": {"howItWorks": {"enabled": True, "share": 0}}}))
        self.assertIn("50:50", gx.how_line({}))

    def test_existing_health_shorts_essay_paths_preserved(self):
        self.assertEqual(health_mod.HEALTH_BRIGHT_MIN, 58.0)
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")
        self.assertEqual(health_mod.CHANNEL_HANDLE, "@algobomyeon_tv")
        # v2.3.77 — 864 → 653 (유튜브 쇼츠 하단 UI 위 62% 안전선)
        self.assertEqual(shorts_mod.vertical_safe_zone()["subBottom"], 653)
        from engine import essay as essay_mod
        self.assertTrue(hasattr(essay_mod, "make_essay_frame"))
        self.assertTrue(hasattr(essay_mod, "ESSAY_GRADE"))
        from engine import pace as pace_mod
        self.assertFalse(pace_mod.normalize({})["upload"])
        self.assertIs(util_mod.DEFAULT_SETTINGS.get("pace", {}).get("upload"), False)
        # v2.3.36 계약(기본 how_it_works 50:50·시드 16개) 그대로
        self.assertEqual(len(hiw.SEEDS), 16)
        self.assertTrue(hiw.topic_payload(hiw.SEEDS[0])["howItWorks"]["ok"])
        self.assertEqual(gx.how_it_works_counts(10), {"home": 5, "how_it_works": 5})


if __name__ == "__main__":
    unittest.main()
