# -*- coding: utf-8 -*-
"""v2.2.2 — 긴 AI 제목 자료 수집 버그(0건 즉시 실패) 회귀 시험.

    python -m unittest tests.test_research -v
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod        # noqa: E402
from engine import script as script_mod    # noqa: E402
from engine import sources as sources_mod  # noqa: E402
from engine import topics as topics_mod    # noqa: E402

import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("srv_research", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)

LONG = "통영 이순신의 핏빛 결단과 박경리 토지의 숨겨진 비극"


class KeywordSplitTest(unittest.TestCase):
    def test_long_title_splits_to_core_names(self):
        self.assertEqual(sources_mod.split_keywords(LONG), ["통영", "이순신", "박경리", "토지"])

    def test_fallback_queries_drop_whole_sentence(self):
        qs = sources_mod._fallback_queries(LONG)
        self.assertNotIn(LONG, qs)
        self.assertIn("이순신", qs)
        self.assertIn("토지", qs)
        # AI가 준 키를 먼저 쓴다
        qs2 = sources_mod._fallback_queries(LONG, ["통영", "이순신"])
        self.assertEqual(qs2[:2], ["통영", "이순신"])

    def test_meaningful_query(self):
        self.assertTrue(sources_mod.meaningful_query(LONG))
        self.assertTrue(sources_mod.meaningful_query("삼풍백화점"))
        self.assertFalse(sources_mod.meaningful_query("!!!"))
        self.assertFalse(sources_mod.meaningful_query(""))

    def test_knowledge_stub_facts(self):
        data = sources_mod.knowledge_stub(LONG)
        self.assertTrue(data["knowledge"])
        facts = sources_mod.facts_text(data)
        self.assertIn("자료 없음", facts)
        self.assertIn("통영", facts)


class CollectFallbackTest(unittest.TestCase):
    """전체 문장 검색 0건 → 핵심어 재검색으로 문서를 합치는지 (네트워크 없이)."""

    def setUp(self):
        self._namu = sources_mod.fetch_namu
        self._search = sources_mod.wiki_search
        self._extract = sources_mod.wiki_extract
        # v2.2.6 — 우리역사넷은 네트워크를 타므로 이 시험에서는 끈다 (위키 폴백만 본다)
        self._hn = sources_mod.fetch_historynet
        sources_mod.fetch_historynet = lambda q, log=None: []
        self.seen = []

        def namu(q, log=None):
            self.seen.append(("namu", q))
            return None

        def search(lang, q, limit=6):
            self.seen.append(("search", lang, q))
            if q == LONG:
                return []
            if q in ("이순신", "통영") and lang == "ko":
                return [q]
            return []

        def extract(lang, title):
            if lang == "ko" and title in ("이순신", "통영"):
                return {"title": title, "text": ("%s에 관한 공식 기록. " % title) * 40}
            return None

        sources_mod.fetch_namu = namu
        sources_mod.wiki_search = search
        sources_mod.wiki_extract = extract

    def tearDown(self):
        sources_mod.fetch_namu = self._namu
        sources_mod.wiki_search = self._search
        sources_mod.wiki_extract = self._extract
        sources_mod.fetch_historynet = self._hn

    def test_retry_with_core_words(self):
        data = sources_mod.collect(LONG, log=lambda *_: None)
        self.assertTrue(data["ko"])
        self.assertIn("이순신", data["ko"])
        self.assertTrue(any(p["title"] == "이순신" for p in data["pages"]))
        self.assertEqual([x for x in self.seen if x[0] == "search" and x[1] == "ko"
                          and x[2] == "이순신"], [("search", "ko", "이순신")])

    def test_uses_ai_provided_keys_first(self):
        data = sources_mod.collect(LONG, log=lambda *_: None, keywords=["통영", "이순신"])
        self.assertTrue(data["ko"])
        searched = [x[2] for x in self.seen if x[0] == "search" and x[1] == "ko"]
        self.assertLess(searched.index("통영"), 2)

    def test_raises_when_nothing_found(self):
        def search_none(lang, q, limit=6):
            return []
        sources_mod.wiki_search = search_none
        with self.assertRaises(RuntimeError) as ctx:
            sources_mod.collect(LONG, log=lambda *_: None)
        self.assertIn("자료를 찾지 못했습니다", str(ctx.exception))


class JobCollectGuardTest(unittest.TestCase):
    """자료 0건이어도 파이프라인이 죽지 않고 AI 지식 개요로 넘어가는지."""

    def setUp(self):
        self._collect = srv.src_mod.collect

    def tearDown(self):
        srv.src_mod.collect = self._collect

    def test_no_sources_uses_knowledge_stub(self):
        def boom(*a, **k):
            raise RuntimeError("자료를 찾지 못했습니다. 주제를 더 구체적으로 적어 주세요.")
        srv.src_mod.collect = boom
        logs = []
        data = srv.collect_for_job(LONG, ["통영"], log=logs.append)
        self.assertTrue(data.get("knowledge"))
        self.assertEqual(data["title"], LONG)
        self.assertTrue(any("AI 역사 지식" in m for m in logs))

    def test_meaningless_input_still_fails(self):
        def boom(*a, **k):
            raise RuntimeError("자료를 찾지 못했습니다.")
        srv.src_mod.collect = boom
        with self.assertRaises(RuntimeError) as ctx:
            srv.collect_for_job("!!!", log=lambda *_: None)
        self.assertIn("알아볼 수 없습니다", str(ctx.exception))

    def test_other_errors_propagate(self):
        def boom(*a, **k):
            raise RuntimeError("인터넷 연결 실패")
        srv.src_mod.collect = boom
        with self.assertRaises(RuntimeError) as ctx:
            srv.collect_for_job("삼풍백화점", log=lambda *_: None)
        self.assertIn("인터넷", str(ctx.exception))


class TopicKeysTest(unittest.TestCase):
    def test_pick_topics_returns_search_keys(self):
        got = auto_mod.pick_topics(3, exclude=[], keys=[], log=lambda *_: None)
        self.assertEqual(len(got), 3)
        for g in got:
            self.assertTrue(g.get("keys"), g)
            self.assertTrue(all(len(k) >= 2 for k in g["keys"]))

    def test_case_category_keys(self):
        got = auto_mod.pick_topics(2, exclude=[], keys=[], category=topics_mod.CASE_KEY,
                                   log=lambda *_: None)
        # v2.2.5에서 주요 사건(MAJOR_EVENTS)에도 사건 분야가 붙어 풀에 함께 들어온다
        pool = {t["title"] for t in topics_mod.pool(topics_mod.CASE_KEY)}
        self.assertTrue(pool)
        for g in got:
            self.assertIn(g["title"], pool)
            self.assertTrue(g.get("keys"))

    def test_suggest_fallback_includes_keys(self):
        got = script_mod.suggest_topics([], 2, exclude=[], category=topics_mod.CASE_KEY,
                                        log=lambda *_: None)
        for g in got:
            self.assertTrue(g.get("keys"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
