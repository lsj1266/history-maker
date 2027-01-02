# -*- coding: utf-8 -*-
"""v2.3.45 — 🛠 비운동 주제 자세·6세트 버그 수리 + 채널명 동적 표기(머니체크 TV) + 이전 스타일 복원.

    python -m unittest tests.test_v2345 -v

성재님 2026-12-25 실물 검수:
 · 알고보면 TV 5편(「오메가3 vs 크릴오일」) 썸네일에 `10초 6세트`·`바른 자세 비교 / 가슴 편 바른 자세` 스틱맨 도표.
 · 4편(「5060 신장 혈관 망치는 식습관 5가지」) 썸네일에 `건강 루틴`·`신장 망치는 식습관`.
 · 머니체크 TV 3편 썸네일 라벨에 `| 알고보면 TV`.
 · "이전올린것처럼" — 밝은 전체 실사 사진 + 작은 좌상단 채널 배지 + 하단 자막 박스만.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import channels as ch_mod          # noqa: E402
from engine import health as health_mod        # noqa: E402
from engine import helmand as helmand_mod      # noqa: E402
from engine import story as story_mod          # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import updater as updater_mod      # noqa: E402
from engine import used_media as um_mod        # noqa: E402
from engine import util as util_mod            # noqa: E402
from engine import version as version_mod      # noqa: E402

JARGON = ("10초 6세트", "10초×6세트", "10초 × 6세트", "6세트", "바른 자세", "가슴 편",
          "거북목", "건강 루틴", "라운드숄더")
NON_EXERCISE = ("오메가3 vs 크릴오일", "5060 신장·혈관 망치는 식습관 5가지", "연금·생활비 실수 5가지")
EXERCISE = ("거북목 스트레칭", "매일 스쿼트")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _photo(color=(190, 200, 210), w=1920, h=1080, name="p.jpg"):
    from PIL import Image
    td = tempfile.mkdtemp(prefix="hm2345p_")
    p = os.path.join(td, name)
    Image.new("RGB", (w, h), color).save(p, "JPEG", quality=95)
    return p


def _server(tmp, settings=None):
    import importlib.util
    spec = importlib.util.spec_from_file_location("srv_v2345", os.path.join(ROOT, "서버.py"))
    srv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(srv)
    old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
    util_mod.SETTINGS_PATH = os.path.join(tmp, "설정.json")
    util_mod.BASE = tmp
    util_mod.OUTPUT_ROOT = os.path.join(tmp, "영상")
    srv.util = util_mod
    util_mod.write_json(util_mod.SETTINGS_PATH,
                        settings or {"geminiKeys": ["k"], "mode": "health"})
    return srv, old


class _Arrangement(object):
    """__enter__/__exit__ 로 util 경로를 되돌린다."""

    def __init__(self, tmp, settings=None):
        self.tmp, self.settings = tmp, settings
        self.srv = None

    def __enter__(self):
        self.srv, old = _server(self.tmp, self.settings)
        self.old = old
        return self.srv

    def __exit__(self, *a):
        util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT = self.old
        return False


# ------------------------------------------------------------------ ① 비운동 주제: 자세 도표·10초 6세트 금지
class NonExerciseTopicTest(unittest.TestCase):
    def test_topics_are_classified(self):
        for t in NON_EXERCISE:
            self.assertFalse(health_mod.is_exercise_topic(t), t)
            self.assertTrue(health_mod.is_info_topic(t), t)
        for t in EXERCISE:
            self.assertTrue(health_mod.is_exercise_topic(t), t)
        # 주제 없이 운동 프리셋만 주면 기존처럼 운동 주제로 본다 (기존 시험·도구 호환)
        self.assertTrue(health_mod.is_exercise_topic("", preset="squat"))
        self.assertEqual(health_mod._ab_pair("오메가3 vs 크릴오일, 50대 혈관"),
                         ("오메가3", "크릴오일"))
        self.assertEqual(health_mod._ab_pair("5060 신장·혈관 망치는 식습관 5가지"), ("", ""))

    def test_non_exercise_boards_have_zero_stick_compare(self):
        raw = {
            "title": "오메가3 vs 크릴오일",
            "slides": [
                {"type": "hook", "big": "vs", "title": "오메가3 vs 크릴오일", "sub": "비교",
                 "query": "fish oil capsule"},
                {"type": "stick_compare", "title": "바른 자세 비교",
                 "left": {"label": "가슴 편 자세", "pose": "posture_wrong"},
                 "right": {"label": "가슴 편 바른 자세", "pose": "posture_good"}},
                {"type": "bar", "title": "가격 비교", "unit": "원",
                 "items": [{"name": "오메가3", "value": 100}, {"name": "크릴오일", "value": 160}]},
                {"type": "checklist", "title": "흡수율·가격·부작용 비교",
                 "items": ["흡수율", "가격", "부작용"]},
                {"type": "big_number", "number": "2,000mg", "label": "하루 기준",
                 "query": "supplement capsule"},
                {"type": "line", "title": "하루 비용", "unit": "원",
                 "labels": ["1개월", "3개월"], "values": [9000, 27000]},
            ],
        }
        for t in NON_EXERCISE:
            raw["title"] = t
            b = health_mod.normalize_board(raw, t, 8, "squat")
            self.assertEqual(len(b["slides"]), 8)
            self.assertEqual(sum(1 for s in b["slides"] if s.get("type") == "stick_compare"), 0,
                             "%s: AI 가 자세 도표를 줘도 버린다" % t)
            fb = health_mod.fallback_board(t, "squat", 10)
            self.assertEqual(sum(1 for s in fb["slides"] if s.get("type") == "stick_compare"), 0,
                             "%s: 폴백에도 자세 도표 없음" % t)
            self.assertTrue(any(s.get("query") for s in fb["slides"]), t)
            blob = json.dumps(b, ensure_ascii=False) + json.dumps(fb, ensure_ascii=False)
            for w in JARGON:
                self.assertNotIn(w, blob, (t, w))
            # 단독 정규화도 stick_compare 를 거부
            self.assertIsNone(health_mod.normalize_slide(
                {"type": "stick_compare", "title": "자세 비교",
                 "left": {"label": "틀린 자세", "pose": "squat_wrong"},
                 "right": {"label": "올바른 자세", "pose": "squat_good"}}, 1, t, "squat"))

    def test_non_exercise_prompts_rules_hints_have_no_exercise_jargon(self):
        for t in NON_EXERCISE:
            for mins in (9, 5):
                p = health_mod.plan_prompt("자료", t, mins, 20, preset="squat")
                for w in JARGON + ("stick_compare", "10초", "스틱맨 자세"):
                    self.assertNotIn(w, p, (t, mins, w))
                self.assertIn("ivory", p)
                self.assertIn("의료", p)
                self.assertIn("slides", p)
                self.assertIn("20개", p)
            mid = health_mod.plan_prompt("자료", t, 9, 20, preset="squat")
            for w in ("작동 원리", "구체적 수치", "흔한 오해", "위험 신호", "전문의",
                      "주의할 점 · 금기", "하루 실천 체크리스트", "자주 묻는 질문 Q&A", "뻔한 상투어"):
                self.assertIn(w, mid, (t, w))
            short = health_mod.plan_prompt("자료", t, 5, 17, preset="squat")
            self.assertNotIn("8~9분 미드롤 본편", short)
            self.assertNotIn("주의할 점 · 금기", short)
            for txt in (health_mod.script_rules("squat", 9, topic=t),
                        health_mod.narration_hint("squat", 9, topic=t),
                        health_mod.thumbnail_hint(topic=t),
                        health_mod.meta_prompt_extra(topic=t),
                        story_mod.script_rules("health", "squat", topic=t)):
                for w in JARGON + ("10초", "스틱맨 자세"):
                    self.assertNotIn(w, txt, (t, w))
            hs = health_mod.hashtags("squat", topic=t)
            for w in ("#운동", "#홈트", "#자세교정", "#루틴"):
                self.assertNotIn(w, hs, (t, w))

    def test_midroll_chapters_for_non_exercise_have_no_exercise_items(self):
        for k in ("caution", "daily_checklist", "faq"):
            sl = health_mod.chapter_slide(k, "5060 신장·혈관 망치는 식습관 5가지", "squat", 2)
            blob = " ".join(sl.get("items") or [])
            for w in JARGON + ("10초", "무릎", "뒤꿈치", "스쿼트", "기상 후"):
                self.assertNotIn(w, blob, (k, w))
            nar = health_mod.chapter_narration(k, "5060 신장·혈관 망치는 식습관 5가지", "squat")
            for w in JARGON + ("10초", "무릎", "뒤꿈치", "스쿼트"):
                self.assertNotIn(w, nar, (k, w))
            self.assertEqual(health_mod.shallow_advice_hits(nar), [])


# ------------------------------------------------------------------ ② 운동 주제: 기존 자세 도표·루틴 허용
class ExerciseTopicTest(unittest.TestCase):
    def test_exercise_topics_keep_posture_diagram_and_routine(self):
        for t in EXERCISE:
            p = health_mod.plan_prompt("자료", t, 9, 20, preset="squat")
            for w in ("stick_compare", "10초×6세트", "자세", "squat_good", "squat_wrong"):
                self.assertIn(w, p, (t, w))
            sr = health_mod.script_rules("squat", 9, topic=t)
            nh = health_mod.narration_hint("squat", 9, topic=t)
            self.assertIn("10초×6세트", sr)
            self.assertIn("10초×6세트", nh)
            fb = health_mod.fallback_board(t, "squat", 10)
            self.assertTrue(any(s["type"] == "stick_compare" for s in fb["slides"]), t)
            raw = {"title": t, "slides": [
                {"type": "hook", "big": "3배", "title": t, "query": "squat exercise"},
                {"type": "stick_compare", "title": "스쿼트 자세",
                 "left": {"label": "틀린 자세", "pose": "squat_wrong"},
                 "right": {"label": "올바른 자세", "pose": "squat_good"}},
                {"type": "bar", "title": "비교", "unit": "회",
                 "items": [{"name": "매일", "value": 24}, {"name": "안 함", "value": 8}]},
            ]}
            b = health_mod.normalize_board(raw, t, 6, "squat")
            self.assertEqual(sum(1 for s in b["slides"] if s.get("type") == "stick_compare"), 1, t)
            self.assertEqual(b["slides"][1]["type"], "stick_compare")
        # 주제 없는 기존 호출도 그대로
        self.assertIn("10초×6세트", health_mod.narration_hint("squat"))
        self.assertIn("#알고보면TV", health_mod.hashtags("squat"))
        self.assertEqual(story_mod.playlist("health"), "건강·운동 도표")


# ------------------------------------------------------------------ ③ A vs B 썸네일 문구
class AbThumbnailCopyTest(unittest.TestCase):
    def test_omega3_vs_krill_thumbnail_gets_real_comparison_keywords(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["오메가3 VS 크릴오일", "10초 6세트"], ["건강 루틴"],
            "알고보면 TV | 5060 건강 루틴", "가슴 편 바른 자세",
            topic="오메가3 vs 크릴오일, 50대 혈관엔 뭐가 좋을까?", channel_name="알고보면 TV")
        joined = " ".join(lines)
        self.assertIn("오메가3 vs 크릴오일", joined)
        self.assertIn("흡수율·가격·부작용 비교", joined)
        self.assertEqual(len(lines), 2)
        blob = " ".join(lines + alt + [tag, subject])
        for w in JARGON + ("알고보면", "TV |", '"'):
            self.assertNotIn(w, blob, w)

    def test_sodium_topic_thumbnail_drops_routine_but_keeps_topic(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["신장 망치는", "10초 6세트"], ["건강 루틴", "5060 건강 루틴"],
            "알고보면 TV | 5060 건강 루틴", "5060 건강 루틴",
            topic="5060 신장·혈관 망치는 식습관 5가지", channel_name="알고보면 TV")
        blob = " ".join(lines + alt + [tag, subject])
        for w in JARGON + ("알고보면",):
            self.assertNotIn(w, blob, w)
        self.assertIn("신장 망치는", " ".join(lines))
        self.assertIn("신장", tag)

    def test_thumbnail_hint_names_ab_keywords(self):
        h = health_mod.thumbnail_hint(topic="오메가3 vs 크릴오일", channel="머니체크 TV")
        self.assertIn("흡수율·가격·부작용 비교", h)
        self.assertIn("머니체크 TV", h)
        self.assertNotIn("10초", h)
        self.assertNotIn("바른 자세", h)

    def test_exercise_topic_copy_is_untouched(self):
        lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
            ["10초 × 6세트", "무릎? 엉덩이?"], ["자세 비교"], "스쿼트 루틴", "스쿼트",
            topic="매일 스쿼트", channel_name="알고보면 TV")
        self.assertEqual(lines, ["10초 × 6세트", "무릎? 엉덩이?"])
        self.assertEqual(tag, "스쿼트 루틴")


# ------------------------------------------------------------------ ④ 머니체크 TV 채널명 동적 표기
class MoneycheckChannelTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2345c_")
        self.addCleanup(shutil.rmtree, self.td, True)
        self.prof = ch_mod.resolve({}, "moneycheck")
        self.settings = {"geminiKeys": ["k"], "mode": "health",
                         "channels": [dict(ch_mod.ALGOBOMYEON), dict(ch_mod.MONEY_TAX)]}

    def _meta_json(self):
        return json.dumps({
            "titles": ["연금 조기수령 실수 5가지", "대체 제목"],
            "thumbnail_lines": ["연금 10초 6세트", "건강 루틴"],
            "thumbnail_alt_lines": ["바른 자세 비교"],
            "thumbnail_tag": "알고보면 TV | 5060 건강 루틴",
            "thumbnail_subject": "가슴 편 바른 자세",
            "description": "알고보면 TV에서 알려드립니다. 연금·생활비 실수 5가지를 짚어 봅니다. 건강창고에서 이어집니다.",
            "hashtags": ["#알고보면TV", "#연금", "#생활비"],
            "tags": ["알고보면TV", "연금", "생활비"],
            "references": [], "playlist": "알고보면 TV",
            "pinned_comment": "1. 국민연금 조기수령\n2. 건강보험 피부양자\n3. 기초연금 소득인정액\n"
                              "4. 부부 감액\n5. 신청 기간\n\n몇 번이 제일 헷갈리셨나요?",
        }, ensure_ascii=False)

    def test_channel_display_name_comes_from_profile(self):
        with _Arrangement(self.td, self.settings) as srv:
            self.assertEqual(srv._channel_display_name(self.settings, self.prof), "머니체크 TV")
            self.assertEqual(srv._channel_display_name(self.settings, None), "알고보면 TV")
            self.assertEqual(srv._channel_display_name(self.settings, ch_mod.resolve(self.settings, "algobomyeon")),
                             "알고보면 TV")

    def test_moneycheck_meta_and_description_have_zero_algobomyeon(self):
        meta_json = self._meta_json()

        class FakeG(object):
            def generate(self, *a, **k):
                return meta_json

        plan = {"title": "연금·생활비 실수 5가지", "hook": "매달 새는 돈이 있습니다.",
                "category": "경제", "scenes": [{"no": 1, "heading": "서론"}],
                "board": {"slides": [{"type": "big_number", "number": "월 12만 원"},
                                     {"type": "bar", "title": "비교", "unit": "만 원",
                                      "items": [{"name": "월", "value": 12}, {"name": "1년", "value": 144}]}]}}
        scenes = [{"no": 1, "heading": "서론", "text": "국민연금 조기수령은 한 달에 12만 원이 깎입니다."}]
        with _Arrangement(self.td, self.settings) as srv:
            with mock.patch.object(srv, "_script_gemini", return_value=FakeG()):
                meta = srv._make_meta(self.settings, plan, scenes, {}, 9, mode="health",
                                      preset="squat", axis="money", channel=self.prof)
            self.assertEqual(meta.get("channelName"), "머니체크 TV")
            self.assertEqual(meta.get("channelId"), "moneycheck")
            self.assertEqual(meta.get("playlist"), "머니체크 TV")
            self.assertTrue(any("#머니체크TV" in h for h in (meta.get("hashtags") or [])),
                            meta.get("hashtags"))
            blob = json.dumps({k: meta.get(k) for k in ("titles", "thumbnail_lines",
                                                        "thumbnail_alt_lines", "thumbnail_tag",
                                                        "thumbnail_subject", "description",
                                                        "hashtags", "tags", "pinned_comment")},
                              ensure_ascii=False)
            for w in ("알고보면", "건강창고", "10초", "6세트", "바른 자세", "가슴 편", "건강 루틴"):
                self.assertNotIn(w, blob, w)
            # 썸네일 문구는 주제에서 뽑힌 깔끔한 카피
            self.assertTrue(meta.get("thumbnail_lines"), meta)
            self.assertIn("연금", " ".join(meta["thumbnail_lines"] + meta["thumbnail_alt_lines"]
                                         + [meta.get("thumbnail_tag") or ""]))
            desc = srv._description_text(meta, [], {"pages": []}, None, mode="health")
            self.assertIn("머니체크 TV", desc)
            for w in ("알고보면", "건강창고"):
                self.assertNotIn(w, desc, w)

    def test_algobomyeon_channel_keeps_its_own_name(self):
        prof = ch_mod.resolve(self.settings, "algobomyeon")
        self.assertEqual(prof["name"], "알고보면 TV")
        n = " ".join(health_mod.notices("알고보면 TV", "식습관"))
        self.assertIn("알고보면 TV", n)
        m = health_mod.meta_prompt_extra(topic="연금 실수 5가지", channel="머니체크 TV", handle="@moneycheck_tv")
        self.assertIn("머니체크 TV", m)
        self.assertIn("@moneycheck_tv", m)
        self.assertNotIn("알고보면", m)

    def test_notices_and_ai_notice_follow_channel(self):
        for fn in (lambda: " ".join(health_mod.notices("머니체크 TV", "연금·생활비 실수 5가지")),
                   lambda: health_mod.ai_notice("머니체크 TV"),
                   lambda: story_mod.ai_notice("health", channel="머니체크 TV"),
                   lambda: " ".join(story_mod.notices("health", channel="머니체크 TV",
                                                      topic="연금·생활비 실수 5가지"))):
            t = fn()
            self.assertIn("머니체크 TV", t)
            self.assertNotIn("알고보면", t)
            self.assertNotIn("건강창고", t)

    def test_moneycheck_thumbnail_file_gets_channel_badge_and_safe_title(self):
        bg = _photo((190, 200, 210), 1920, 1080)
        folder = os.path.join(self.td, "job")
        os.makedirs(folder, exist_ok=True)
        thumbs = thumb_mod.make_variants(
            bg, folder, ["연금 조기수령 실수", "월 12만 원 손해"], ["생활비 실수 5가지"],
            fallback_text="연금·생활비 실수 5가지", minutes=9, safe=True, full=True, badge="머니체크 TV")
        for k in ("a", "b"):
            self.assertTrue(os.path.isfile(thumbs[k]), k)
        from PIL import Image
        with Image.open(thumbs["a"]) as im:
            rgb = im.convert("RGB")
            self.assertEqual(rgb.size, (1280, 720))
            tl = rgb.crop((0, 0, 400, 140))
            green = sum(1 for r, g, b in tl.getdata() if (r, g, b) == (38, 132, 74))
            self.assertGreater(green, 100, "좌상단 채널 배지가 있어야 한다")
            # 분할 검은 반쪽 없음 — 왼쪽 절반 평균 밝기가 밝다
            left = rgb.crop((0, 0, int(1280 * 0.41), 720)).convert("L")
            stat = sum(left.getdata()) / float(left.width * left.height)
            self.assertGreater(stat, 110.0, "어두운 분할 반쪽이 없어야 한다")

    def test_server_wires_channel_name_to_watermark_thumbnail_and_shorts(self):
        src = _read("서버.py")
        for tok in ("_ch_name = _channel_display_name(s, _ch)",
                    "health_wm = _channel_display_name(s, _ch)",
                    "watermark=health_wm",
                    # v2.3.77 — 인생사연 라디오(senior) 배지까지: health 아니면 senior 채널명, 그 밖은 ""
                    # v2.3.90 — 썸네일 배지 겹침 수리: 원본 사진일 때만 배지(_tb_use)
                    "_tb_use = (health_wm if health_on else _thumb_badge)",
                    "badge=_tb_use",
                    "full=bool(health_on or _senior_story)",
                    "badge=health_mod.channel_badge(health_wm)",
                    "channel=_ch",
                    "channel=_ch_name"):
            self.assertIn(tok, src, tok)


# ------------------------------------------------------------------ ⑤ 이전 스타일 기본값 (본편·썸네일)
class PreviousStyleTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2345s_")
        self.addCleanup(shutil.rmtree, self.td, True)

    def test_photo_still_has_only_channel_badge_index_and_subtitle(self):
        from PIL import Image
        ph = _photo((150, 170, 190))
        sl = {"type": "photo", "big": "신장 부담", "title": "찌개 국물", "sub": "나트륨",
              "photo": ph, "theme": "dark"}
        self.assertIs(health_mod.PHOTO_TEXT_DEFAULT, False)
        im = health_mod.draw_slide(sl, 4, 224, watermark="머니체크 TV").convert("RGB")
        self.assertEqual(im.size, (1920, 1080))
        # ① 작은 좌상단 채널명 배지 (크림 칩)
        tag = im.crop((110, 30, 470, 76))
        cream = sum(1 for r, g, b in tag.getdata() if min(r, g, b) > 225)
        self.assertGreater(cream, 200, "좌상단 채널명 배지")
        # ② 작은 우상단 번호 알약
        reg = im.crop((1500, 28, 1830, 68))
        dark = sum(1 for r, g, b in reg.getdata() if (r, g, b) == (10, 16, 26))
        self.assertGreater(dark, 80, "작은 우상단 번호 칩")
        # ③ 우상단 워터마크 문구(흰 글씨) 없음 — 번호 칩 왼쪽 영역에는 흰 글씨가 없다
        far = im.crop((1150, 24, 1690, 80))
        white = sum(1 for r, g, b in far.getdata() if r > 235 and g > 235 and b > 225)
        self.assertLess(white, 50, "우상단 워터마크 문구 없음")
        # ④ 가운데 노란 키워드 없음
        center = im.crop((110, 300, 1810, 860))
        yellow = sum(1 for r, g, b in center.getdata() if r > 200 and g > 170 and b < 130)
        self.assertLess(yellow, 100, "가운데 노란 글자 없음")

    def test_diagram_chip_uses_channel_name_too(self):
        from PIL import Image
        sl = {"type": "bar", "title": "가격 비교", "unit": "원",
              "items": [{"name": "오메가3", "value": 100}, {"name": "크릴오일", "value": 160}],
              "theme": "ivory"}
        im = health_mod.draw_slide(sl, 1, 6, watermark="머니체크 TV").convert("RGB")
        accent = health_mod.THEMES["ivory"]["accent"]
        chip = im.crop((110, 42, 420, 96))
        n_accent = sum(1 for px in chip.getdata() if tuple(px) == tuple(accent))
        self.assertGreater(n_accent, 200, "도표 컷 좌상단 배지가 채널명 색 칩으로 그려진다")

    def test_subtitle_box_is_single_line_when_short_and_at_most_two(self):
        from PIL import Image
        p1, pos1 = health_mod.render_subtitle_png("오메가3, 크릴오일 뭐가 좋을까요?",
                                                  os.path.join(self.td, "s1.png"))
        long_txt = ("오메가3와 크릴오일은 흡수율과 가격, 부작용에서 차이가 납니다. "
                    "하루 기준으로 따져야 합니다.")
        p2, pos2 = health_mod.render_subtitle_png(long_txt, os.path.join(self.td, "s2.png"))
        with Image.open(p1) as im1, Image.open(p2) as im2:
            self.assertLessEqual(im1.height, 130, "짧은 자막은 1줄 박스")
            self.assertLessEqual(im2.height, 220, "긴 자막은 최대 2줄 박스")
            self.assertGreater(im2.height, im1.height)
        self.assertLessEqual(pos1["y"] + pos1["h"], 1080)
        self.assertLessEqual(pos2["y"] + pos2["h"], 1080)
        self.assertAlmostEqual(pos1["x"] + pos1["w"] / 2.0, 960, delta=12)   # 하단 중앙

    def test_full_photo_thumbnail_has_no_split_and_keeps_text_in_safe_margin(self):
        from PIL import Image
        bg = _photo((190, 200, 210), 1280, 720, "bg.jpg")
        out = os.path.join(self.td, "thumb.png")
        thumb_mod.make_thumbnail(bg, out, ["신장 혈관 망치는 식습관 다섯 가지와 숨은 나트륨"],
                                 default_text="5060 신장·혈관 망치는 식습관 5가지",
                                 tag="5060 건강 루틴", subject="가슴 편 바른 자세",
                                 badge="알고보면 TV", full=True, safe=True)
        with Image.open(out) as im:
            rgb = im.convert("RGB")
        w, h = rgb.size
        self.assertEqual((w, h), (1280, 720))
        left = rgb.crop((0, 0, int(w * 0.41), h)).convert("L")
        self.assertGreater(sum(left.getdata()) / float(left.width * left.height), 110.0,
                           "왼쪽 어두운 분할 반쪽이 없다")
        pad_x = int(round(w * thumb_mod.SAFE_X))
        pad_y = int(round(h * thumb_mod.SAFE_Y))
        strips = [rgb.crop((0, 0, pad_x - 3, h)), rgb.crop((w - pad_x + 3, 0, w, h)),
                  rgb.crop((0, 0, w, pad_y - 3)), rgb.crop((0, h - pad_y + 3, w, h))]
        for st in strips:
            bright = sum(1 for r, g, b in st.getdata() if r > 225 and g > 225 and b > 215)
            self.assertEqual(bright, 0, "안전 여백 밖으로 글자가 넘치면 안 된다")
        yellow = sum(1 for r, g, b in rgb.getdata() if r > 200 and g > 170 and b < 130)
        self.assertGreater(yellow, 500, "제목 글자가 충분히 보인다")
        tl = rgb.crop((0, 0, 400, 140))
        green = sum(1 for px in tl.getdata() if tuple(px) == (38, 132, 74))
        self.assertGreater(green, 100, "좌상단 채널 배지")

    def test_photo_title_fit_limits_lines_to_two(self):
        from PIL import Image, ImageDraw, ImageFont
        fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        f, stroke, fit, hs, hts, gap = thumb_mod._photo_title_fit(
            d, fp, ["신장 혈관 망치는 식습관 다섯 가지와 숨은 나트륨"], 1280 - 142, 300, 720)
        self.assertLessEqual(len(fit), 2)
        self.assertEqual(thumb_mod.PHOTO_TITLE_MAX_LINES, 2)
        for t in fit:
            self.assertLessEqual(d.textlength(t, font=f) + stroke * 2, 1280 - 142)

    def test_v2344_features_still_in_place(self):
        self.assertEqual(health_mod.XFADE_CUT, 0.0)
        self.assertIs(health_mod.PHOTO_TEXT_DEFAULT, False)
        self.assertEqual(um_mod.FILENAME, "used_media.json")
        self.assertTrue(any("오메가3" in x[0] for x in health_mod.TOPIC_KO_EN))
        self.assertIs(util_mod.DEFAULT_SETTINGS.get("healthPhotoText"), False)


class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2345(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 45))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), version_mod.VERSION)
        self.assertEqual(len(vj.get("sha256") or ""), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.45 자세히", readme)


if __name__ == "__main__":
    unittest.main()
