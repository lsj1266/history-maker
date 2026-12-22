# -*- coding: utf-8 -*-
"""v2.3.23 — 0원 스타일 5종 한 판.

성재님 2026-12-18 — "방향을 바꾸자 — 무료(0원) 수면용 잔잔한 낭독 + 기업·재벌·경제사" · "이것도 추가해" ·
"추가해만들어"
 ① 🌙 수면 낭독(sleep) — 고화질 배경 1~3장 + 빗소리/벽난로 + 30분 잔잔한 낭독 (0원)
 ② 📊 랭킹·비교 차트(chart) — AI 그림 없이 Pillow+FFmpeg 움직이는 막대그래프 (0원)
 ③ 🏃 스틱맨 확장 — 경제·심리·생활 잡학 썰 프리셋 추가
 ④ 우주·심해·사라진 문명 미스터리(mystery) 카테고리/프리셋
 ⑤ 기업·재벌·경제사 흥망스토리(economy) 카테고리/프리셋

    python -m unittest tests.test_v2323 -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import chart as chart_mod         # noqa: E402
from engine import cost as cost_mod           # noqa: E402
from engine import gemini_tts as gtts_mod     # noqa: E402
from engine import music as music_mod         # noqa: E402
from engine import remote_cmd as rc           # noqa: E402
from engine import script as script_mod       # noqa: E402
from engine import sleep as sleep_mod         # noqa: E402
from engine import speech as speech_mod       # noqa: E402
from engine import stickman as stick_mod      # noqa: E402
from engine import story as story_mod         # noqa: E402
from engine import topics as topics_mod       # noqa: E402
from engine import util                       # noqa: E402
from engine import version as version_mod     # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


# ------------------------------------------------------------------ 1. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2323(self):
        # v2.3.24 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.23 기능이 남아 있는지 본다)
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 23))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_leads_with_version(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        for word in ("수면 낭독", "랭킹", "스틱맨", "미스터리", "경제사"):
            self.assertIn(word, readme[:6000], word)


# ------------------------------------------------------------------ 2. 모드
class ModesTest(unittest.TestCase):
    def test_modes_include_sleep_and_chart(self):
        self.assertEqual(story_mod.MODES,
                         ("history", "story", "stickman", "sleep", "chart", "infographic", "health", "essay"))
        self.assertEqual(story_mod.normalize_mode("sleep"), "sleep")
        self.assertEqual(story_mod.normalize_mode("SLEEP"), "sleep")
        self.assertEqual(story_mod.normalize_mode("chart"), "chart")
        self.assertTrue(story_mod.is_sleep("sleep"))
        self.assertTrue(story_mod.is_chart("chart"))
        self.assertTrue(story_mod.is_zero_cost("sleep"))
        self.assertTrue(story_mod.is_zero_cost("chart"))
        self.assertTrue(story_mod.is_zero_cost("stickman"))
        self.assertFalse(story_mod.is_zero_cost("history"))
        self.assertFalse(story_mod.is_text_mode("sleep"))
        self.assertFalse(story_mod.is_text_mode("chart"))

    def test_labels_dirs_tokens_are_separate(self):
        self.assertIn("수면", story_mod.MODE_LABEL["sleep"])
        self.assertIn("차트", story_mod.MODE_LABEL["chart"])
        self.assertEqual(story_mod.MODE_EMOJI["sleep"], "🌙")
        self.assertEqual(story_mod.MODE_EMOJI["chart"], "📊")
        self.assertEqual(story_mod.MODE_DIR["sleep"], "수면낭독")
        self.assertEqual(story_mod.MODE_DIR["chart"], "랭킹차트")
        self.assertEqual(story_mod.MODE_TOKEN["sleep"], "youtube_token_sleep.json")
        self.assertEqual(story_mod.MODE_TOKEN["chart"], "youtube_token_chart.json")
        self.assertEqual(len(set(story_mod.MODE_TOKEN.values())), 8)

    def test_has_presets_and_lists(self):
        self.assertTrue(story_mod.has_presets("sleep"))
        self.assertTrue(story_mod.has_presets("chart"))
        sleep_keys = [p["key"] for p in story_mod.preset_list("sleep")]
        for k in ("economy", "world", "myth", "mystery", "wisdom"):
            self.assertIn(k, sleep_keys, k)
        chart_keys = [p["key"] for p in story_mod.preset_list("chart")]
        for k in ("wealth", "price", "power", "company"):
            self.assertIn(k, chart_keys, k)
        self.assertTrue(story_mod.topic_hints("sleep", "economy"))
        self.assertTrue(story_mod.topic_hints("chart", "wealth"))
        self.assertEqual(story_mod.normalize_preset("", "sleep"), sleep_mod.DEFAULT_PRESET)
        self.assertEqual(story_mod.normalize_preset("", "chart"), chart_mod.DEFAULT_PRESET)

    def test_notices_titles_comments_per_mode(self):
        self.assertIn("수면", " ".join(story_mod.notices("sleep")))
        self.assertIn("수면", story_mod.ai_notice("sleep"))
        self.assertIn("차트", " ".join(story_mod.notices("chart")))
        self.assertIn("차트", story_mod.ai_notice("chart"))
        self.assertIn("수면", story_mod.alt_title_hint("sleep"))
        self.assertIn("잔잔", story_mod.thumbnail_hint("sleep"))
        self.assertIn("순위", story_mod.alt_title_hint("chart"))
        self.assertTrue(story_mod.first_comment("sleep", "제목", "", "economy"))
        self.assertTrue(story_mod.first_comment("chart", "제목", "", "wealth"))
        self.assertIn("#수면낭독", story_mod.hashtags("sleep"))
        self.assertIn("#차트", story_mod.hashtags("chart"))
        self.assertIn("수면", story_mod.playlist("sleep"))
        self.assertIn("차트", story_mod.playlist("chart"))
        self.assertIn("수면", story_mod.meta_extra("sleep"))
        self.assertIn("차트", story_mod.meta_extra("chart"))

    def test_script_and_image_rules(self):
        self.assertIn("수면 낭독", story_mod.script_rules("sleep", "economy"))
        self.assertIn("랭킹·비교 차트", story_mod.script_rules("chart", "wealth"))
        self.assertIn("인물 클로즈업", story_mod.image_prompt_rules("sleep"))
        self.assertIn("AI 그림을 그리지 않는다", story_mod.image_prompt_rules("chart"))
        # 역사 다큐 전용 규칙은 수면·차트에 붙지 않는다
        self.assertEqual(script_mod.doc_block("sleep"), "")
        self.assertEqual(script_mod.doc_block("chart"), "")
        self.assertEqual(script_mod.talk_block("sleep"), "")
        self.assertEqual(script_mod.talk_block("chart"), "")


# ------------------------------------------------------------------ 3. 수면 낭독
class SleepRulesTest(unittest.TestCase):
    def test_rules_calm_and_ban_ai_cliches(self):
        t = sleep_mod.SLEEP_RULES
        for w in ("수면 낭독", "잔잔", "자극", "과장", "30자", "잠들",
                  "흥미롭게도", "결론적으로", "역사의 아이러니", "구독과 좋아요"):
            self.assertIn(w, t, w)
        for k in sleep_mod.PRESET_KEYS:
            self.assertIn(k, sleep_mod.PRESET_RULES)
        self.assertIn("기업", sleep_mod.PRESET_RULES["economy"])
        self.assertIn("우주", sleep_mod.PRESET_RULES["mystery"])
        self.assertIn("추정", sleep_mod.PRESET_RULES["mystery"])

    def test_plan_prompt_landscape_only(self):
        p = story_mod.script_rules("sleep", "economy") + \
            script_mod._plan_prompt("자료", "조선 보부상", 30, 40, "economy", "", "sleep", "economy")
        self.assertIn("수면 낭독", p)
        self.assertIn("인물 클로즈업", p)
        self.assertIn("no people", p)
        self.assertIn("기업·재벌·경제사", p)
        # 경제 분야 지침도 함께 붙는다
        self.assertIn("기업·재벌·경제사 흥망스토리", p)

    def test_background_prompts_three_no_face(self):
        ps = sleep_mod.background_prompts("실크로드 이야기", "world", 3)
        self.assertEqual(len(ps), 3)
        self.assertEqual(len(set(ps)), 3)
        for pr in ps:
            self.assertLessEqual(len(pr), 760)
            self.assertIn("no people", pr)
            self.assertIn("no faces", pr)
            self.assertIn("no text", pr)
        self.assertEqual(sleep_mod.bg_count(10), 2)
        self.assertEqual(sleep_mod.bg_count(30), 3)
        self.assertEqual(len(sleep_mod.background_scenes("t", "myth", 2)), 2)
        self.assertEqual(sleep_mod.ambient_style("world"), "rain")
        self.assertEqual(sleep_mod.ambient_style("economy"), "fireplace")
        self.assertEqual(sleep_mod.ambient_style("mystery"), "night")

    def test_fallback_background_is_real_image(self):
        from PIL import Image
        td = tempfile.mkdtemp()
        try:
            p = sleep_mod.make_fallback_background(os.path.join(td, "bg.jpg"), variant=1, seed=7)
            with Image.open(p) as im:
                self.assertEqual(im.size, (1920, 1080))
                self.assertGreater(os.path.getsize(p), 20000)
        finally:
            shutil.rmtree(td, ignore_errors=True)


class SleepVoiceTest(unittest.TestCase):
    def test_sleep_profile_is_low_slow_with_pauses(self):
        v = speech_mod.normalize_voice({"mode": "sleep"})
        self.assertEqual(v["profile"], "sleep_narration")
        self.assertEqual(v["rate"], "-10%")
        self.assertIn("-8", v["pitch"])
        self.assertGreaterEqual(v["sentencePause"], 0.5)
        self.assertGreaterEqual(v["gap"], 1.4)
        self.assertIn("수면", v["label"])
        # 0원 edge-tts / Gemini 어느 쪽이든 쓸 수 있는 목소리 이름
        self.assertTrue(v["voice"].startswith("ko-KR-"))

    def test_history_voice_unchanged_and_custom_kept(self):
        v = speech_mod.normalize_voice({"mode": "history"})
        self.assertEqual(v["profile"], "doc_male_calm")
        c = speech_mod.normalize_voice({"mode": "sleep", "voiceProfile": "custom",
                                        "voice": "ko-KR-SunHiNeural", "rate": "-5%", "pitch": "-1Hz"})
        self.assertEqual(c["profile"], "custom")

    def test_gemini_sleep_style_differs(self):
        a = gtts_mod.style_text({"mode": "history"})
        b = gtts_mod.style_text({"mode": "sleep"})
        self.assertNotEqual(a, b)
        self.assertIn("sleep", b)
        self.assertIn("slow", b)


class SleepMusicTest(unittest.TestCase):
    def test_ambient_styles_write_stereo_wav(self):
        import wave
        td = tempfile.mkdtemp()
        try:
            for st in ("rain", "fireplace", "night"):
                p = os.path.join(td, st + ".wav")
                music_mod.make_bgm(p, 3, style=st)
                self.assertTrue(os.path.isfile(p))
                with wave.open(p, "rb") as w:
                    self.assertEqual(w.getnchannels(), 2)
                    self.assertAlmostEqual(w.getnframes() / float(w.getframerate()), 3.0, delta=0.2)
            self.assertGreater(os.path.getsize(os.path.join(td, "rain.wav")), 100000)
            with open(os.path.join(td, "rain.wav"), "rb") as fa, \
                    open(os.path.join(td, "fireplace.wav"), "rb") as fb:
                self.assertNotEqual(fa.read()[2000:12000], fb.read()[2000:12000])
            # 'sleep' 별칭도 동작
            p = os.path.join(td, "sleep.wav")
            music_mod.make_bgm(p, 2, style="sleep")
            self.assertTrue(os.path.isfile(p))
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 4. 랭킹 차트
class ChartDataTest(unittest.TestCase):
    def test_normalize_valid_and_invalid(self):
        raw = {"unit": "조 원", "unitNote": "시가총액", "periods": ["2000", "2010", "2020"],
               "items": [{"name": "A", "values": [10, 20, 30]},
                         {"name": "B", "values": ["5", "15", "25"]}], "note": "보도 기준"}
        spec = chart_mod.normalize_chart(raw, "시총", 3, "wealth")
        self.assertEqual(spec["periods"], ["2000", "2010", "2020"])
        self.assertEqual(len(spec["items"]), 2)
        self.assertEqual(spec["items"][0]["values"], [10.0, 20.0, 30.0])
        self.assertFalse(spec["fallback"])
        # 짧은 values 는 마지막 값으로 채운다
        raw2 = dict(raw, items=[{"name": "A", "values": [1]}, {"name": "B", "values": [2, 3]}])
        sp2 = chart_mod.normalize_chart(raw2, "x")
        self.assertEqual(sp2["items"][0]["values"], [1.0, 1.0, 1.0])
        self.assertEqual(sp2["items"][1]["values"], [2.0, 3.0, 3.0])
        for bad in (None, {}, {"periods": ["2020"], "items": []},
                    {"periods": ["2020", "2021"], "items": [{"name": "A", "values": [1, 2]}]}):
            self.assertIsNone(chart_mod.normalize_chart(bad, "x"), bad)

    def test_fallback_chart_marked(self):
        c = chart_mod.fallback_chart("세계 GDP 순위 변화", "power", 5)
        self.assertTrue(c["fallback"])
        self.assertEqual(c["periods"][-1], "2025")
        self.assertEqual(len(c["items"]), 8)
        self.assertTrue(all(len(it["values"]) == 5 for it in c["items"]))
        self.assertIn("GDP", c["unitNote"])
        self.assertIn("예시", c["note"])

    def test_format_value(self):
        self.assertEqual(chart_mod.format_value(1234.5, "조 원"), "1,234 조 원")
        self.assertEqual(chart_mod.format_value(77.4, "조 원"), "77.4 조 원")
        self.assertEqual(chart_mod.format_value(6.25, ""), "6.25")

    def test_presets_prompt_and_rules(self):
        self.assertGreaterEqual(len(chart_mod.CHART_PRESETS), 4)
        for k in ("wealth", "price", "power", "company"):
            self.assertIn(k, chart_mod.CHART_PRESETS)
            self.assertTrue(chart_mod.CHART_PRESETS[k]["topicHints"])
        self.assertEqual(chart_mod.normalize_preset("부자"), "wealth")
        p = chart_mod.plan_prompt("자료", "한국 기업 시총", 5, 8, "wealth", "")
        for w in ("chart", "periods", "items", "values", "periods 는 정확히 8개",
                  "흥미롭게도", "출력"):
            self.assertIn(w, p if isinstance(p, str) else "", w)
        self.assertIn("랭킹·비교 차트", chart_mod.script_rules("wealth"))
        self.assertIn("막대그래프", chart_mod.narration_hint())


class ChartRenderTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.spec = chart_mod.fallback_chart("테스트 차트", "wealth", 4)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_draw_chart_frames_differ_over_time(self):
        from PIL import Image
        a = chart_mod.draw_chart(self.spec, 2, t=0.0, w=640, h=360)
        b = chart_mod.draw_chart(self.spec, 2, t=1.0, w=640, h=360)
        self.assertEqual(a.size, (640, 360))
        self.assertNotEqual(a.tobytes(), b.tobytes())
        # 막대 색이 실제로 찍힌다
        colours = {c for _n, c in b.getcolors(maxcolors=100000)}
        self.assertGreater(len(colours), 20)

    def test_build_stills_and_still_size(self):
        from PIL import Image
        recs = chart_mod.build_stills(self.spec, 4, self.td, log=lambda *_: None)
        self.assertEqual(len(recs), 4)
        self.assertEqual(recs[0]["source"], "chart")
        with Image.open(recs[0]["path"]) as im:
            self.assertEqual(im.size, (1920, 1080))

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg 없음")
    def test_encode_clip_is_real_video(self):
        out = os.path.join(self.td, "clip.mp4")
        chart_mod.encode_clip(self.spec, 1, 2.5, out, "ffmpeg", fps=8)
        self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 5000)
        ok, info = __import__("engine.video", fromlist=["check_video"]).check_video(
            out, need_audio=False)
        self.assertTrue(ok, info)
        self.assertAlmostEqual(info["duration"], 2.5, delta=0.35)
        self.assertEqual((info["width"], info["height"]), (1920, 1080))


# ------------------------------------------------------------------ 5. 스틱맨 확장
class StickmanExpandTest(unittest.TestCase):
    def test_new_presets_economy_psychology_life(self):
        for k in ("economy", "psychology", "life"):
            self.assertIn(k, stick_mod.PRESETS)
            self.assertTrue(stick_mod.PRESETS[k]["topicHints"])
            self.assertTrue(stick_mod.PRESET_RULE.get(k))
            self.assertIn(k, stick_mod.FALLBACK_SCENES)
        self.assertIn("경제", stick_mod.PRESETS["economy"]["label"])
        self.assertIn("심리", stick_mod.PRESETS["psychology"]["label"])
        self.assertEqual(stick_mod.normalize_preset("economy"), "economy")
        # 기존 프리셋은 그대로
        for k in ("habit", "money", "boss", "asset"):
            self.assertIn(k, stick_mod.PRESETS)

    def test_fallback_plan_for_new_presets(self):
        for k in ("economy", "psychology", "life"):
            plan = stick_mod.fallback_plan("주제", 4, k)
            self.assertEqual(len(plan["scenes"]), 4)
            self.assertTrue(plan["scenes"][0]["leftCaption"])

    def test_rules_and_comments(self):
        r = stick_mod.script_rules("psychology")
        self.assertIn("심리 썰", r)
        self.assertIn("경제·심리·생활", stick_mod.STICKMAN_SCRIPT)
        self.assertTrue(stick_mod.first_comment("", "", "economy"))
        self.assertIn("경제", stick_mod.first_comment("", "", "economy"))
        p = stick_mod.plan_prompt("자료", "월급 300", 5, 5, preset="life")
        self.assertIn("심리 썰", p) if "psychology" in p else None
        self.assertIn("생활 잡학 썰", p)


# ------------------------------------------------------------------ 6. 새 카테고리
class NewCategoriesTest(unittest.TestCase):
    def test_categories_registered_after_case(self):
        keys = list(topics_mod.CATEGORY_KEYS)
        self.assertIn("mystery", keys)
        self.assertIn("economy", keys)
        # 기존 분야 순서는 그대로 앞에 있고 새 분야는 뒤에 붙는다
        self.assertEqual(keys[:5], ["world", "korea_history", "korea_novel", "korea_city",
                                    "korea_case"])
        self.assertGreaterEqual(len(topics_mod.pool("mystery")), 12)
        self.assertGreaterEqual(len(topics_mod.pool("economy")), 12)

    def test_detect_and_alias(self):
        self.assertEqual(topics_mod.detect_category("보이저 1호와 금빛 레코드"), "mystery")
        self.assertEqual(topics_mod.detect_category("마리아나 해구 깊이의 바다"), "mystery")
        self.assertEqual(topics_mod.detect_category("삼성전자 시가총액 변천사"), "economy")
        self.assertEqual(topics_mod.detect_category("기업 재벌 흥망"), "economy")
        self.assertEqual(topics_mod.normalize_category("경제사"), "economy")
        self.assertEqual(topics_mod.normalize_category("미스터리"), "mystery")
        self.assertEqual(topics_mod.normalize_category("사건·미스터리"), topics_mod.CASE_KEY)
        # 기존 동작 유지
        self.assertEqual(topics_mod.detect_category("삼풍백화점 붕괴"), topics_mod.CASE_KEY)
        self.assertEqual(topics_mod.detect_category("정복자 티무르"), "world")

    def test_category_tone_prompts(self):
        self.assertIn("노란딱지", topics_mod.category_tone("mystery"))
        self.assertIn("추정", topics_mod.category_tone("mystery"))
        self.assertIn("충격", topics_mod.category_tone("mystery"))
        self.assertIn("기업·재벌", topics_mod.category_tone("economy"))
        self.assertIn("시가총액", topics_mod.category_tone("economy"))
        self.assertEqual(topics_mod.category_tone(topics_mod.CASE_KEY), topics_mod.CASE_TONE)
        self.assertEqual(topics_mod.category_tone("world"), "")
        # 내장 주제는 모두 카테고리 키가 맞다
        for t in topics_mod.CURATED_TOPICS:
            self.assertIn(t["category"], topics_mod.CATEGORY_KEYS)
            self.assertTrue(t["title"].strip() and t["hook"].strip())


# ------------------------------------------------------------------ 7. 대본 프롬프트 (수면·차트)
class ScriptPromptTest(unittest.TestCase):
    def test_sleep_write_prompt_has_no_hook_or_dialogue(self):
        seen = []

        class G:
            def generate(self, prompt, **kw):
                seen.append(prompt)
                return "\n\n".join(
                    "[장면: 이야기 %d | story %d]\n밤바람이 창문을 스쳤습니다. "
                    "불빛이 조용히 흔들렸습니다. 이야기가 이어집니다." % (i, i)
                    for i in range(2))

        scenes = [{"no": i + 1, "heading": "장면 %d" % (i + 1), "keyword_ko": "조선", "keyword_en": "",
                   "text": ""} for i in range(2)]
        plan = {"title": "잠 잘 때 듣는 조선 보부상 이야기", "hook": "밤이었습니다", "scenes": scenes,
                "mode": "sleep", "preset": "economy", "category": "economy"}
        out = script_mod.write_scenes(G(), plan, "자료", 30, 60, log=lambda *_: None,
                                      mode="sleep", preset="economy")
        self.assertTrue(out)
        self.assertTrue(seen)
        p = seen[0]
        self.assertIn("수면 낭독", p)
        self.assertIn("기업·재벌·경제사 흥망", p)
        self.assertNotIn("첫 30초 후킹", p)
        self.assertNotIn("대사가 들리는 장면", p)
        self.assertIn("흥미롭게도", p)          # 금지 목록에는 적혀 있다(쓰지 말라는 지시)

    def test_chart_plan_scenes_builds_from_chart_spec(self):
        reply = json.dumps({
            "title": "한국 기업 시총 순위", "hook": "2000년 1위는 누구였나",
            "chart": {"unit": "조 원", "unitNote": "시가총액",
                      "periods": ["2000", "2010", "2020"],
                      "items": [{"name": "삼성전자", "values": [50, 120, 400]},
                                {"name": "현대차", "values": [15, 40, 80]},
                                {"name": "SK하이닉스", "values": [8, 30, 90]}]}
        }, ensure_ascii=False)

        class G:
            def __init__(self):
                self.prompts = []

            def generate(self, prompt, **kw):
                self.prompts.append(prompt)
                return reply

        g = G()
        plan = script_mod.plan_scenes(g, "자료", "한국 기업 시총", 5, 8, log=lambda *_: None,
                                      category="economy", mode="chart", preset="wealth")
        self.assertEqual(len(plan["scenes"]), 3)
        self.assertEqual([s["heading"] for s in plan["scenes"]], ["2000", "2010", "2020"])
        self.assertEqual(plan["chart"]["periods"], ["2000", "2010", "2020"])
        self.assertFalse(plan["chart"]["fallback"])
        self.assertIn("랭킹·비교 차트", g.prompts[0])
        self.assertIn("기업·재벌", g.prompts[0])

    def test_chart_plan_falls_back_to_sample_and_marks_it(self):
        class BadG:
            def generate(self, prompt, **kw):
                return '{"title": "깨진 응답"}'

        plan = script_mod.plan_scenes(BadG(), "자료", "세계 GDP 순위", 5, 6,
                                      log=lambda *_: None, mode="chart", preset="power")
        self.assertTrue(plan["chart"]["fallback"])
        self.assertEqual(len(plan["scenes"]), len(plan["chart"]["periods"]))

    def test_sleep_plan_scenes(self):
        reply = json.dumps({
            "title": "밤에 듣는 실크로드 이야기", "hook": "모래 위로 달빛이 내렸습니다",
            "scenes": [{"heading": "사막의 밤 %d" % (i + 1), "keyword_ko": "실크로드",
                        "keyword_en": "silk road", "imagePromptEn": "desert night, no people"}
                       for i in range(4)]
        }, ensure_ascii=False)

        class G:
            def generate(self, prompt, **kw):
                self.p = prompt
                return reply

        g = G()
        plan = script_mod.plan_scenes(g, "자료", "실크로드", 30, 4, log=lambda *_: None,
                                      mode="sleep", preset="world")
        self.assertEqual(len(plan["scenes"]), 4)
        self.assertEqual(plan["mode"], "sleep")
        self.assertIn("수면 낭독", g.p)
        self.assertNotIn("첫 30초", g.p)


# ------------------------------------------------------------------ 8. 서버 연결
class ServerWiringTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.old_base = util.BASE
        util.BASE = self.tmp
        self.srv = _server()

    def tearDown(self):
        util.BASE = self.old_base
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_state_has_new_modes_and_presets(self):
        st = self.srv.state_payload()
        self.assertEqual([m["key"] for m in st["modes"]],
                         ["history", "story", "stickman", "sleep", "chart", "infographic", "health", "essay"])
        self.assertTrue(st["modePresets"]["sleep"])
        self.assertTrue(st["modePresets"]["chart"])
        self.assertTrue(st["sleep"]["presets"])
        self.assertTrue(st["chart"]["presets"])
        tokens = [m["tokenFile"] for m in st["modes"]]
        self.assertIn("youtube_token_sleep.json", tokens)
        self.assertIn("youtube_token_chart.json", tokens)
        self.assertGreaterEqual(len(st["stickman"]["presets"]), 7)
        # 60분 견적도 들어 있다
        self.assertIn("60", st["estimates"])

    def test_zero_cost_engines_and_estimates(self):
        for m in ("sleep", "chart", "stickman"):
            self.assertTrue(self.srv._engine_ok({"imageEngine": "nano3"}, m))
            self.assertEqual(self.srv._engine_error({"imageEngine": "hf", "hfToken": ""}, m), "")
        for m in ("sleep", "chart"):
            est = cost_mod.estimate(30 if m == "sleep" else 5, "nano3", True, "free", mode=m)
            img = [p for p in est["parts"] if p["key"] == "image"][0]
            self.assertEqual(img["won"], 0)
            self.assertTrue("0원" in img["label"])

    def test_budget_helpers(self):
        self.assertEqual(self.srv._norm_minutes(None, "sleep"), 30)
        self.assertEqual(self.srv._norm_minutes(45, "sleep"), 60)
        self.assertEqual(self.srv._norm_minutes(60, "history"), 60)   # 60분도 허용
        self.assertEqual(self.srv._norm_minutes(99, "history"), 5)
        self.assertEqual(self.srv._norm_minutes(None, "history"), 5)
        n, per = self.srv._sleep_budget(30)
        self.assertEqual(n, 40)
        self.assertTrue(180 <= per <= 260, per)
        n2, per2 = self.srv._chart_budget(5)
        self.assertEqual(n2, 8)
        self.assertTrue(per2 >= 40)

    def test_meta_defaults_for_sleep_and_chart(self):
        class FailG:
            def __init__(self, *a, **k):
                pass

            def generate(self, *a, **k):
                raise RuntimeError("no ai")

        old = self.srv.script_mod.Gemini
        self.srv.script_mod.Gemini = FailG
        try:
            ms = self.srv._make_meta({"geminiKeys": ["k"]}, {"title": "제목", "scenes": []},
                                     [{"text": "밤 풍경입니다."}], {}, 30,
                                     mode="sleep", preset="economy")
            mc = self.srv._make_meta({"geminiKeys": ["k"]}, {"title": "순위", "scenes": []},
                                     [{"text": "1위입니다."}], {}, 5,
                                     mode="chart", preset="wealth")
        finally:
            self.srv.script_mod.Gemini = old
        self.assertIn("#수면낭독", ms["hashtags"])
        self.assertIn("수면", ms["playlist"])
        self.assertIn("#차트", mc["hashtags"])
        self.assertIn("차트", mc["playlist"])

    def test_descriptions_and_credits(self):
        d1 = self.srv._description_text({"description": "설명", "chartNote": "단위: 조 원"},
                                        [], {}, [], mode="chart")
        self.assertIn("차트 기준", d1)
        self.assertIn("차트", d1)
        d2 = self.srv._description_text({"description": "설명"}, [], {}, [], mode="sleep")
        self.assertIn("수면", d2)
        self.assertIn("배경 그림", d2)
        rows = [{"source": "sleep_bg", "title": "수면 배경 1"},
                {"source": "chart", "title": "차트 1"},
                {"source": "wikimedia", "title": "사진"}]
        self.assertEqual([g["file"] for g in self.srv._credits(rows)], ["사진"])

    def test_quality_gate_allows_sleep_background_cycle(self):
        td = tempfile.mkdtemp()
        try:
            from PIL import Image
            p = os.path.join(td, "bg.jpg")
            Image.new("RGB", (1920, 1080), (10, 20, 40)).save(p)
            recs = [{"path": p, "source": "sleep_bg"} for _ in range(6)]

            class J:
                base = {"mode": "sleep"}
                logs = []

                def log(self, m):
                    self.logs.append(m)

            from engine import video as video_mod
            old_rm = video_mod.last_render_mode()
            video_mod._set_render_mode("kenburns")
            try:
                q = self.srv._quality_gate(J(), recs, {"engine": "free"})
            finally:
                video_mod._set_render_mode(old_rm)
            self.assertEqual(q["duplicateImageCount"], 0)
            self.assertEqual(q["uniqueImageCount"], 1)
            self.assertTrue(q["ok"])
            self.assertEqual(q["warnings"], [])
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_index_ui_has_new_modes(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        for s in ('data-v="sleep"', 'data-v="chart"', "🌙 수면 낭독", "📊 랭킹·비교 차트",
                  "modePresets", "youtube_token_sleep.json", "youtube_token_chart.json",
                  "data-v=\"60\""):
            self.assertIn(s, html, s)


# ------------------------------------------------------------------ 9. 원격 명령
class RemoteModeTest(unittest.TestCase):
    def test_normalize_mode_and_style(self):
        c = rc.normalize({"id": "hm-10", "approved": True, "style": "sleep",
                          "preset": "economy"})
        self.assertEqual(c["mode"], "sleep")
        self.assertEqual(c["preset"], "economy")
        self.assertEqual(c["minutes"], 30)        # 수면 낭독 기본 30분
        c2 = rc.normalize({"id": "hm-11", "mode": "chart", "minutes": 10, "preset": "wealth"})
        self.assertEqual(c2["mode"], "chart")
        self.assertEqual(c2["minutes"], 15)
        c3 = rc.normalize({"id": "hm-12", "mode": "stickman", "preset": "psychology"})
        self.assertEqual(c3["mode"], "stickman")
        self.assertEqual(c3["minutes"], 5)
        c4 = rc.normalize({"id": "hm-13", "mode": "sleep", "minutes": 60})
        self.assertEqual(c4["minutes"], 60)
        c5 = rc.normalize({"id": "hm-14", "mode": "weird"})
        self.assertEqual(c5["mode"], "")

    def test_build_request_carries_mode_and_preset(self):
        c = rc.normalize({"id": "hm-15", "approved": True, "style": "chart",
                          "preset": "power", "topic": "세계 GDP 순위", "minutes": 5})
        req = rc.build_request(c)
        self.assertEqual(req["mode"], "chart")
        self.assertEqual(req["preset"], "power")
        self.assertEqual(req["input"], "세계 GDP 순위")
        self.assertEqual(req["minutes"], 5)
        # 모드가 없으면 요청에 싣지 않는다(PC 설정 유지)
        c2 = rc.normalize({"id": "hm-16", "approved": True, "topic": "인경궁", "minutes": 5})
        self.assertNotIn("mode", rc.build_request(c2))
        self.assertEqual(rc.clamp_mode("수면 낭독"), "sleep")
        self.assertEqual(rc.clamp_mode("랭킹 차트"), "chart")
        self.assertEqual(rc.clamp_mode("졸라맨"), "stickman")

    def test_minutes_clamp_keeps_old_values(self):
        self.assertEqual(rc.clamp_minutes(7), 5)
        self.assertEqual(rc.clamp_minutes(20), 15)
        self.assertEqual(rc.clamp_minutes(30), 30)
        self.assertEqual(rc.clamp_minutes(60), 60)

    def test_command_label_shows_mode(self):
        c = rc.normalize({"id": "hm-17", "mode": "sleep", "topic": "보부상 이야기"})
        lab = rc.command_label(c)
        self.assertIn("수면 낭독", lab)
        self.assertIn("보부상", lab)


if __name__ == "__main__":
    unittest.main(verbosity=2)
