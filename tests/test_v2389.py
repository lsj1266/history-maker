# -*- coding: utf-8 -*-
"""v2.3.89 — 🏷 A vs B 썸네일·도표 비교 문구 오염 수리 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2389 -v

2027-01-01 머니체크 TV 새해 1편(「2027년 1월 월급명세서 A vs B」)이 v2.3.88 에서
  · 썸네일 카피가 ['2027년 1월 월급명세서 A vs', '흡수율·가격·부작용 비교'] 로 강제되고
  · 자체 AI 눈 검수가 「썸네일 텍스트 오매칭」으로 업로드를 막았다.
원인은 A vs B 를 영양제 비교로만 보던 하드코딩(`AB_THUMB_KEYWORDS`)과
'월급명세서 A vs B' 같은 자리표시자·문장 조각을 비교 쌍으로 읽던 `_ab_pair`.

  · 영양제 비교일 때만 '흡수율·가격·부작용 비교' — 그 밖은 연도·일반 비교 문구
  · 'A vs B' 자리표시자·문장 조각은 비교 쌍이 아니다(오메가3 vs 크릴오일은 그대로)
  · 머니체크 TV 썸네일 힌트·메타·해시태그·폴백 도표에 영양제 문구 0건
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

from engine import health as health_mod                  # noqa: E402
from engine import version as version_mod                # noqa: E402

TITLE = "2027년 1월 월급명세서 A vs B: 얼마나 더 빠질까"
TOPIC = ("2027년 1월 월급명세서에서 더 빠지는 돈 A vs B(2026 vs 2027): 국민연금 9.5→10%, "
         "고용보험 0.9→1%, 장기요양 13.14→13.90%, 건강보험 7.19% 동결. 월급 300만원 직장인은 "
         "국민연금 +7,500·고용보험 +3,000·장기요양 +819로 월 11,319원(연 13만 5,828원) 더 내고, 지역가입자는 2배")
SUPP = "오메가3 vs 크릴오일, 50대 혈관엔 뭐가 좋을까?"
BAD = "흡수율·가격·부작용 비교"


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class VersionContractTest(unittest.TestCase):
    def test_version_is_2389_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 89))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])
        self.assertIn("## v2.3.89 자세히", _read("README_사용법.md"))


class AbPairPlaceholderTest(unittest.TestCase):
    def test_placeholder_ab_is_not_a_comparison_pair(self):
        self.assertEqual(health_mod._ab_pair(TITLE), ("", ""))
        self.assertEqual(health_mod._ab_pair(TOPIC), ("", ""))
        self.assertEqual(health_mod._ab_pair("2027년 1월 월급명세서에서 더 빠지는 돈 A vs B"), ("", ""))

    def test_real_ab_pair_still_works(self):
        self.assertEqual(health_mod._ab_pair("오메가3 vs 크릴오일, 50대 혈관"), ("오메가3", "크릴오일"))
        self.assertEqual(health_mod._ab_pair("국민연금 vs 개인연금, 뭐가 유리할까"), ("국민연금", "개인연금"))


class CompareKeywordTest(unittest.TestCase):
    def test_supplement_uses_supplement_keywords_only(self):
        self.assertTrue(health_mod.is_supplement_topic(SUPP))
        self.assertEqual(health_mod._ab_compare_keywords(SUPP), BAD)

    def test_moneycheck_topic_never_gets_supplement_keywords(self):
        self.assertFalse(health_mod.is_supplement_topic(TOPIC))
        kw = health_mod._ab_compare_keywords(TOPIC)
        self.assertNotIn("흡수율", kw)
        self.assertNotIn("부작용", kw)
        self.assertEqual(kw, "2026 vs 2027 비교")
        self.assertEqual(health_mod._ab_compare_keywords("국민연금 vs 개인연금"), "항목별 차이 비교")


class ThumbnailCopyTest(unittest.TestCase):
    def test_moneycheck_thumbnail_never_gets_supplement_line(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["국민연금 9.5→10%", BAD], ["월 11,319원 더"], "9분 완성", "2027년 4대보험 공제 비교",
            topic=TITLE, title=TITLE, channel_name="머니체크 TV", preset="squat")
        joined = " ".join(lines + alt + [tag, subject])
        self.assertNotIn("흡수율", joined)
        self.assertNotIn("부작용", joined)
        self.assertNotIn("A vs", joined)
        self.assertIn("국민연금 9.5→10%", joined)

    def test_moneycheck_thumbnail_all_bad_lines_fall_back_without_supplement(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            [BAD], ["영양제 비교"], "9분 완성", "2027년 4대보험 공제 비교",
            topic=TITLE, title=TITLE, channel_name="머니체크 TV", preset="squat")
        joined = " ".join(lines + alt)
        self.assertNotIn("흡수율", joined)
        self.assertTrue(lines)

    def test_supplement_topic_keeps_existing_keywords(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["오메가3 VS 크릴오일", "10초 6세트"], ["건강 루틴"],
            "알고보면 TV | 5060 건강 루틴", "가슴 편 바른 자세",
            topic=SUPP, channel_name="알고보면 TV")
        self.assertIn("오메가3 vs 크릴오일", " ".join(lines))
        self.assertIn(BAD, " ".join(lines))

    def test_short_moneycheck_ab_has_no_supplement_keywords(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["국민연금 vs 개인연금"], [], "", "",
            topic="국민연금 vs 개인연금, 뭐가 유리할까", channel_name="머니체크 TV")
        joined = " ".join(lines + alt + [tag, subject])
        self.assertNotIn("흡수율", joined)
        self.assertIn("국민연금 vs 개인연금", joined)


class HintMetaHashtagTest(unittest.TestCase):
    def test_thumbnail_hint_moneycheck_has_no_supplement_words(self):
        h = health_mod.thumbnail_hint(topic=TITLE, title=TITLE, channel="머니체크 TV", preset="squat")
        self.assertNotIn("흡수율", h)
        self.assertIn("머니체크 TV", h)
        self.assertIn("금액", h)

    def test_thumbnail_hint_supplement_keeps_keywords(self):
        h = health_mod.thumbnail_hint(topic="오메가3 vs 크릴오일", channel="머니체크 TV")
        self.assertIn(BAD, h)

    def test_meta_prompt_extra_moneycheck_points_to_finance(self):
        m = health_mod.meta_prompt_extra(topic=TITLE, title=TITLE, channel="머니체크 TV",
                                         handle="@moneycheck_tv", preset="squat")
        self.assertNotIn("흡수율", m)
        self.assertIn("생활 금융", m)
        self.assertIn("머니체크 TV", m)

    def test_hashtags_moneycheck_have_no_supplement_tag(self):
        hs = health_mod.hashtags("squat", topic=TITLE, title=TITLE, channel="머니체크 TV")
        self.assertNotIn("#흡수율비교", hs)
        self.assertIn("#머니체크TV", hs)
        hs2 = health_mod.hashtags("squat", topic="국민연금 vs 개인연금", channel="머니체크 TV")
        self.assertNotIn("#흡수율비교", hs2)
        hs3 = health_mod.hashtags("squat", topic=SUPP, channel="머니체크 TV")
        self.assertIn("#흡수율비교", hs3)


class PlanAndFallbackTest(unittest.TestCase):
    def test_plan_prompt_moneycheck_has_no_supplement_comparison_template(self):
        p = health_mod.plan_prompt("자료", TOPIC, 8, 20, preset="squat")
        self.assertNotIn(BAD, p)
        self.assertNotIn("흡수율·함량", p)
        self.assertIn("머니체크 TV", p)

    def test_plan_prompt_supplement_keeps_comparison_template(self):
        p = health_mod.plan_prompt("자료", SUPP, 8, 20, preset="squat")
        self.assertIn(BAD, p)

    def test_fallback_board_moneycheck_has_no_supplement_words(self):
        fb = health_mod.fallback_board(TITLE, "squat", 8)
        blob = json.dumps(fb, ensure_ascii=False)
        self.assertNotIn("흡수율", blob)
        self.assertNotIn("부작용", blob)
        fb2 = health_mod.fallback_board(SUPP, "squat", 8)
        self.assertIn(BAD, json.dumps(fb2, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
