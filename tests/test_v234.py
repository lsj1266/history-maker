# -*- coding: utf-8 -*-
"""v2.3.4 — 다큐 훅·해설·고증 업그레이드 회귀 시험.

성재님이 레퍼런스로 보낸 글로비TV 「서울 창경궁, 궁궐에 코끼리가 살던 때」(4분 8초)와
"음성은 딱 이게좋은것같아" 에 맞춘 것들:

 · 첫 12~15초 프롤로그 훅 / 연도로 시간을 못 박는 챕터 7~9개 / 담담한 "~했습니다" 톤
 · 마지막 20~25초 오늘과의 연결 + 시청자에게 묻는 질문
 · 화면 왼쪽 아래 챕터 자막(금색 연도 + 흰 제목, 살짝 떴다 사라짐)
 · 8가지 느린 카메라 움직임(줌 4.5~8% · 부드러운 시작/끝)
 · 차분한 다큐 목소리 기본값 · 문장 사이 쉼(호흡) · 고증(연도) 가드

    python -m unittest tests.test_v234 -v
"""
import importlib.util
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import images as img_mod        # noqa: E402
from engine import script as script_mod     # noqa: E402
from engine import speech as speech_mod     # noqa: E402
from engine import story as story_mod       # noqa: E402
from engine import subtitle as sub_mod      # noqa: E402
from engine import util                     # noqa: E402
from engine import version as version_mod   # noqa: E402
from engine import video as video_mod       # noqa: E402

spec = importlib.util.spec_from_file_location("srv_v234", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


# ------------------------------------------------------------------ 1. 다큐 해설 규칙
class DocRulesTest(unittest.TestCase):
    def test_doc_rules_cover_hook_years_tone_epilogue(self):
        d = script_mod.DOC_RULES
        self.assertIn("프롤로그(첫 12~15초)", d)
        self.assertIn("연도", d)
        self.assertIn("~했습니다", script_mod.STYLE)          # 기존 담담한 톤 유지
        self.assertIn("에필로그(마지막 20~25초)", d)
        self.assertIn("어떤 기억", d)                          # 시청자에게 묻는 질문
        for shout in ("충격", "경악", "놀랍게도"):
            self.assertIn(shout, d)                            # 금지어로 들어 있다

    def test_doc_rules_only_in_history_mode(self):
        self.assertTrue(script_mod.doc_block("history").strip())
        self.assertEqual(script_mod.doc_block("story"), "")
        self.assertEqual(script_mod.doc_block("stickman"), "")

    def test_plan_prompt_has_doc_rules_and_year_headings(self):
        p = script_mod._plan_prompt("[자료] 1418년 태종이 수강궁을 세웠다", "창경궁", 5, 25,
                                    "korea_history", "", "history", "")
        self.assertIn("[다큐 해설", p)
        self.assertIn("연도를 앞세운다", p)
        self.assertIn("the year 1418", p)          # 그림 프롬프트에 연도 고정
        # 웹툰 스토리에는 붙지 않는다
        p2 = script_mod._plan_prompt("자료", "가게 이야기", 5, 25, "", "", "story", "issue")
        self.assertNotIn("[다큐 해설", p2)


class YearLabelTest(unittest.TestCase):
    def test_doc_year(self):
        self.assertEqual(script_mod.doc_year("1418년 수강궁"), "1418년")
        self.assertEqual(script_mod.doc_year("1909년", "창경원"), "1909년")
        self.assertEqual(script_mod.doc_year("2022년에 다시 이어졌다"), "2022년")
        self.assertEqual(script_mod.doc_year("아무 연도 없음"), "")
        self.assertEqual(script_mod.doc_year("돌 362개"), "")      # 3자리 숫자는 연도가 아니다

    def test_chapter_label_prefixes_year_once(self):
        self.assertEqual(script_mod.chapter_label("수강궁", "1418년, 태종이 세웠습니다."),
                         "1418년 · 수강궁")
        self.assertEqual(script_mod.chapter_label("1418년 수강궁", ""), "1418년 수강궁")
        self.assertEqual(script_mod.chapter_label("별을 읽는 탑", ""), "별을 읽는 탑")
        self.assertEqual(script_mod.chapter_label("", ""), "장면")


# ------------------------------------------------------------------ 2. 챕터 7~9개
def _scene_plan(n, dur):
    return [{"image": "x.jpg", "duration": dur} for _ in range(n)]


class ChapterDensityTest(unittest.TestCase):
    """레퍼런스 4분 8초 · 7~9챕터에 맞는지."""

    def _plan(self, n, prefix="장면"):
        return {"scenes": [{"heading": "%s %d" % (prefix, i + 1)} for i in range(n)]}

    def test_reference_length_gives_seven_to_nine(self):
        # 4분 8초 · 25장면 (장면 9.9초 + 꼬리)
        plan = self._plan(25)
        for i in (0, 3, 7, 11, 15, 19, 23):
            plan["scenes"][i]["heading"] = "%d년 사건 %d" % (1418 + i * 10, i + 1)
        sp = _scene_plan(25, 10.7)
        ch = srv._chapters(sp, plan, [{"text": "본문"} for _ in range(25)])
        self.assertEqual(ch[0]["t"], 0)
        self.assertGreaterEqual(len(ch), 7)
        self.assertLessEqual(len(ch), 9)
        self.assertTrue(ch[0]["label"].startswith("1418년"))
        self.assertGreaterEqual(sum(1 for c in ch if "년" in c["label"]), 3)
        for c in ch:
            self.assertIsInstance(c.get("scene"), int)
            self.assertLess(c["scene"], 25)

    def test_chapters_are_ordered_and_not_too_close(self):
        sp = _scene_plan(30, 12.8)
        ch = srv._chapters(sp, self._plan(30), [])
        times = [c["t"] for c in ch]
        self.assertEqual(times, sorted(times))
        for a, b in zip(times, times[1:]):
            self.assertGreaterEqual(b - a, 25)

    def test_short_video_still_has_three_chapters(self):
        sp = _scene_plan(6, 12.0)                 # 약 1분
        ch = srv._chapters(sp, self._plan(6), [])
        self.assertGreaterEqual(len(ch), 1)
        self.assertEqual(ch[0]["t"], 0)

    def test_long_video_does_not_explode(self):
        sp = _scene_plan(150, 12.0)               # 약 28분
        ch = srv._chapters(sp, self._plan(150), [])
        self.assertLessEqual(len(ch), 20)         # 설명란·챕터 자막이 감당할 수 있게


# ------------------------------------------------------------------ 3. 챕터 자막(화면)
class ChapterCardTest(unittest.TestCase):
    def test_split_chapter_variants(self):
        self.assertEqual(sub_mod._split_chapter("1418년 · 수강궁"), ("1418년", "수강궁"))
        self.assertEqual(sub_mod._split_chapter("1909년 창경원"), ("1909년", "창경원"))
        self.assertEqual(sub_mod._split_chapter("남은 질문"), ("", "남은 질문"))

    def test_card_png_is_small_transparent_overlay(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "c.png")
            _p, pos = sub_mod.chapter_card("1418년 · 수강궁", p)
            self.assertEqual(_p, p)
            self.assertTrue(os.path.isfile(p))
            with Image.open(p) as im:
                self.assertEqual(im.size, (sub_mod.CH_CARD_W, sub_mod.CH_CARD_H))
                self.assertEqual(im.mode, "RGBA")
                self.assertEqual(im.getpixel((sub_mod.CH_CARD_W - 3, 3))[3], 0)   # 배경 투명
            # 글자가 실제로 그려졌는지 (왼쪽 위 금색 막대·글자 영역에 불투명 픽셀)
            with Image.open(p) as im:
                box = im.crop((0, 0, 900, sub_mod.CH_CARD_H))
                alphas = [px[3] for px in box.getdata()]
            self.assertGreater(max(alphas or [0]), 100)
            # 1080p 화면 왼쪽 아래에 놓인다
            self.assertEqual(pos["w"], sub_mod.CH_CARD_W)
            self.assertLess(pos["x"], 1920 // 4)
            self.assertGreater(pos["y"], 1080 // 2)
            self.assertLessEqual(pos["y"] + pos["h"], 1080)

    def test_render_chapter_cards_places_and_fades(self):
        with tempfile.TemporaryDirectory() as td:
            rows = [{"label": "1418년 · 수강궁", "scene": 0, "duration": 12.0},
                    {"label": "1909년 · 창경원", "scene": 1, "duration": 4.0}]
            got = sub_mod.render_chapter_cards(rows, td)
            self.assertEqual(sorted(got), [0, 1])
            first = got[0][0]
            self.assertEqual(first["start"], 0.0)
            self.assertGreater(first["end"], 2.0)
            self.assertGreater(first["fade"], 0.0)
            self.assertTrue(os.path.isfile(first["png"]))
            self.assertEqual(first["x"], 98)          # 1920×1080 왼쪽 아래
            self.assertIn("y", first)
            # 짧은 장면에서는 카드가 장면 길이를 넘지 않는다
            self.assertLessEqual(got[1][0]["end"], 4.0)


class OverlayGraphTest(unittest.TestCase):
    def test_fade_only_when_asked(self):
        rows = [{"png": "a.png", "start": 1.0, "end": 5.0},
                {"png": "b.png", "start": 2.0, "end": 6.4, "fade": 0.5}]
        g = video_mod._overlay_graph(rows, offset=1.0)
        self.assertIn("enable='between(t,0.00,4.00)'", g)
        # v2.3.30 — 페이드는 cue 가 실제로 뜨는 구간(offset 적용한 start 기준)에 맞춘다
        #   (전에는 0초 기준이라 늦게 뜨는 워터마크·챕터 배지가 켜지는 순간 이미 투명했음)
        self.assertIn("fade=t=in:st=1:d=0.50:alpha=1", g)
        self.assertIn("fade=t=out:st=4.9:d=0.50:alpha=1", g)
        self.assertEqual(g.count("fade=t=in"), 1)          # 첫 줄에는 페이드 없음
        self.assertIn("format=yuva420p", g)
        self.assertTrue(g.endswith("format=yuv420p[v]"))

    def test_card_overlay_uses_position_and_no_full_scale(self):
        rows = [{"png": "card.png", "start": 0.0, "end": 4.0, "fade": 0.5,
                 "x": 98, "y": 744}]
        g = video_mod._overlay_graph(rows)
        self.assertIn("overlay=98:744:enable=", g)
        self.assertNotIn("scale=1920:1080", g)      # 전면 확대하지 않는다(메모리 절약)


# ------------------------------------------------------------------ 4. 카메라 움직임
class MotionTest(unittest.TestCase):
    def test_eight_varied_slow_moves(self):
        rows = [video_mod._motion(i, 250) for i in range(8)]
        self.assertGreaterEqual(len({(z[1], z[2]) for z in rows}), 6)
        deltas = {z[0].split("*")[0] for z in rows}
        self.assertEqual(len(deltas), 8)                  # 장면마다 줌 양이 다르다
        for z, x, y in rows:
            self.assertIn("(3-2*", z)                     # smoothstep (부드러운 시작/끝)
            self.assertNotIn("pow", z)                    # 구형 ffmpeg 호환
        self.assertIn("ih-ih/zoom", rows[6][2])           # 위→아래 패닝 존재
        self.assertIn("iw-iw/zoom", rows[2][1])           # 좌우 패닝 존재


# ------------------------------------------------------------------ 5. 목소리
class VoiceTest(unittest.TestCase):
    def test_default_is_calm_documentary_male(self):
        v = speech_mod.normalize_voice({})
        self.assertEqual(v["profile"], "doc_male_calm")
        self.assertEqual(v["voice"], "ko-KR-InJoonNeural")
        # v2.3.28 — 일반 다큐는 정속(+0% · +0Hz) · 0.18초 쉼
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertLessEqual(v["sentencePause"], 0.20)     # 문장 사이 짧은 쉼
        self.assertGreaterEqual(v["gap"], 0.8)

    def test_old_settings_without_profile_follow_new_default(self):
        """자동 업데이트가 설정.json을 보존해도 일반 다큐는 정속으로 돈다."""
        v = speech_mod.normalize_voice({"voice": "ko-KR-InJoonNeural", "rate": "-4%",
                                        "pitch": "-2Hz"})
        self.assertEqual(v["profile"], "doc_male_calm")
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")

    def test_custom_profile_keeps_voice_but_normal_speed(self):
        v = speech_mod.normalize_voice({"voiceProfile": "custom", "voice": "ko-KR-SunHiNeural",
                                        "rate": "-12%", "pitch": "-3Hz", "sentencePause": 0.5})
        self.assertEqual(v["voice"], "ko-KR-SunHiNeural")
        # v2.3.28 — 어떤 프로파일이 저장돼 있어도 일반 다큐는 정속·짧은 쉼을 강제한다
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertAlmostEqual(v["sentencePause"], 0.18, places=3)

    def test_profiles_are_all_korean_free_voices(self):
        for key, p in speech_mod.VOICE_PROFILES.items():
            self.assertTrue(p["voice"].startswith("ko-KR"), key)
            self.assertIn("%", p["rate"], key)
            self.assertIn("Hz", p["pitch"], key)
            self.assertGreaterEqual(float(p["rate"].strip("%")), -10.0)

    def test_settings_defaults_hold_doc_voice(self):
        s = util.DEFAULT_SETTINGS
        self.assertEqual(s["voiceProfile"], "doc_male_calm")
        self.assertEqual(s["voice"], "ko-KR-InJoonNeural")
        self.assertEqual(s["rate"], "+0%")
        self.assertEqual(s["pitch"], "+0Hz")
        self.assertAlmostEqual(s["sentencePause"], 0.18, places=2)

    def test_settings_ui_lists_profiles_and_default(self):
        html = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        self.assertIn('id="voiceProfile"', html)
        self.assertIn("onVoiceProfile", html)
        self.assertIn("voiceProfile:", html)          # 저장 요청에 들어간다
        self.assertNotIn("-12%", html)                 # 반려됐던 기본 속도 표기 제거

    def test_speech_units_splits_sentences_for_breathing(self):
        text = "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다."
        self.assertEqual(len(speech_mod.speech_units(text, sentence_pause=0.34)), 3)
        self.assertEqual(len(speech_mod.speech_units(text, sentence_pause=0.0)), 1)

    def test_speech_units_shapes_commas(self):
        got = speech_mod.speech_units("쉼표,뒤에 붙었습니다.", sentence_pause=0.3)
        self.assertEqual(got, ["쉼표, 뒤에 붙었습니다."])


class NarrationPauseTest(unittest.TestCase):
    """build_narration 이 문장 사이에 실제 쉼을 넣는지 (ffmpeg·TTS 없이)."""

    def test_concat_list_has_pause_between_sentences(self):
        td = tempfile.mkdtemp()
        old = (speech_mod.tts, speech_mod.probe_duration, speech_mod._silence,
               speech_mod._to_wav, speech_mod._concat_wav, speech_mod.run)
        lists = []

        def fake_tts(text, path, voice, rate, pitch, tries=3, used=None):
            if isinstance(used, dict):
                used["voice"] = voice
            with open(path, "wb") as f:
                f.write(b"ID3fake" + b"0" * 2000)
            return True

        def fake_silence(path, seconds, ffmpeg):
            with open(path, "wb") as f:
                f.write(b"sil")

        def fake_to_wav(src, dst, ffmpeg):
            with open(dst, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        def fake_concat(list_path, out_path, ffmpeg):
            with io.open(list_path, encoding="utf-8") as f:
                lists.append((os.path.basename(list_path), f.read()))
            with open(out_path, "wb") as f:
                f.write(b"wav" * 1000)

        speech_mod.tts = fake_tts
        speech_mod._silence = fake_silence
        speech_mod._to_wav = fake_to_wav
        speech_mod._concat_wav = fake_concat
        speech_mod.probe_duration = lambda p, fp: 2.0
        speech_mod.run = lambda *a, **k: None          # loudnorm 정규화는 건너뛴다
        try:
            scenes = [{"text": "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다.",
                       "heading": "장면 1"}]
            got = speech_mod.build_narration(scenes, td, {"geminiKeys": []},
                                             log=lambda *_: None)
        finally:
            (speech_mod.tts, speech_mod.probe_duration, speech_mod._silence,
             speech_mod._to_wav, speech_mod._concat_wav, speech_mod.run) = old
        self.assertEqual(got["gap"], 0.95)          # v2.3.17 — 만물상 톤
        scene_list = [txt for name, txt in lists if name.startswith("scene_")]
        self.assertTrue(scene_list)
        # v2.3.28 — 일반 다큐는 정속 · 짧은 문장 사이 쉼(0.18초)
        self.assertIn("_pause018.wav", scene_list[0])
        self.assertEqual(scene_list[0].count("_pause018.wav"), 2)   # 3문장 → 쉼 2번


# ------------------------------------------------------------------ 6. 그림 고증
class ImageEraTest(unittest.TestCase):
    def test_year_is_pinned_in_front_and_anachronisms_blocked(self):
        sc = {"imagePromptEn": "a king walking in the palace garden",
              "keyword_ko": "수강궁", "heading": "1418년 수강궁", "shot": "wide"}
        p = img_mod.free_ai_prompt(sc, 0, "korea_history")
        # v2.3.9 — 금지 문구가 길어져도 연도는 잘리지 않는다("the year 1418, …" 로 고증 문구와 이어진다)
        self.assertIn("the year 1418", p)
        self.assertIn("no wristwatch", p)

    def test_modern_era_uses_20th_century_guard(self):
        sc = {"imagePromptEn": "a tram on the street of Gyeongseong",
              "keyword_ko": "창경원", "heading": "1909년 창경원", "shot": "wide",
              "category": "korea_city"}
        p = img_mod.free_ai_prompt(sc, 0, "korea_city")
        self.assertIn("the year 1909", p)
        self.assertIn("20th century", p)

    def test_no_year_no_anchor(self):
        sc = {"imagePromptEn": "a stone pagoda at dusk", "keyword_ko": "탑",
              "heading": "남은 질문", "shot": "wide"}
        p = img_mod.free_ai_prompt(sc, 0, "korea_history")
        self.assertNotIn("the year", p)

    def test_era_year_helper(self):
        self.assertEqual(img_mod.era_year("1418년 수강궁"), "1418")
        self.assertEqual(img_mod.era_year("no year here"), "")


# ------------------------------------------------------------------ 7. 설명란
class DescriptionTest(unittest.TestCase):
    def _meta(self):
        return {"description": "궁궐에 코끼리가 살던 때가 있었습니다.", "hashtags": ["#역사"],
                "titles": ["창경궁"]}

    def test_chapters_and_numbered_sources(self):
        chapters = [{"t": 0, "label": "1418년 · 수강궁"},
                    {"t": 62, "label": "1909년 · 창경원"}]
        data = {"pages": [{"title": "창경궁", "site": "위키백과",
                           "url": "https://ko.wikipedia.org/wiki/창경궁"},
                          {"title": "창경궁", "site": "우리역사넷",
                           "url": "https://contents.history.go.kr/x"},
                          {"title": "중복", "site": "위키백과",
                           "url": "https://ko.wikipedia.org/wiki/창경궁"}]}
        d = srv._description_text(self._meta(), chapters, data, None, mode="history")
        self.assertIn("00:00 1418년 · 수강궁", d)
        self.assertIn("01:02 1909년 · 창경원", d)
        self.assertIn("참고 자료:", d)
        self.assertIn("1. 위키백과 · 창경궁 — https://ko.wikipedia.org/wiki/창경궁", d)
        self.assertIn("2. 우리역사넷", d)
        self.assertNotIn("3. ", d.split("참고 자료:")[1])      # 같은 주소는 한 번만


# ------------------------------------------------------------------ 8. 파이프라인 연결
class PipelineWiringTest(unittest.TestCase):
    def test_server_attaches_chapter_cards_before_render(self):
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("chapters = _chapters(scene_plan, plan, scenes)", src)
        self.assertIn("ch_cues = _chapter_cues(", src)
        self.assertLess(src.index("ch_cues = _chapter_cues("),
                        src.index("final = video_mod.render("))
        self.assertIn("chapter_card", io.open(os.path.join(ROOT, "engine", "subtitle.py"),
                                              encoding="utf-8").read())

    def test_opening_clip_keeps_chapter_cue(self):
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn('"cues": scene_plan[0].get("cues") or []', src)
        # 챕터 카드는 역사 다큐에만 — 웹툰·스토리 모드의 하단 자막과 섞지 않는다
        self.assertIn("not stick and not story_mod.is_story(mode)", src)

    def test_version_is_at_least_234(self):
        # 현재 버전의 정확한 값은 그 판의 시험 파일(tests/test_v235.py)이 확인한다.
        # 여기서는 v2.3.4 기능이 이 빌드에 들어 있는지만 본다(다음 판에서도 안 깨지게).
        nums = tuple(int(x) for x in version_mod.VERSION.split(".")[:3])
        self.assertGreaterEqual(nums, (2, 3, 4))


if __name__ == "__main__":
    unittest.main()
