# -*- coding: utf-8 -*-
"""v2.3.9 — 유튜브 가이드 · 얼굴 뭉개짐 · 고증 강화 회귀 시험.

성재님 2026-12-15 (v2.3.7 백제 편 검수)
  "썸네일 얼굴 뭉개짐" · "현대 원룸·일본 기모노·유럽 성이 섞임" · "유튜브 가이드 기준에 따라 만들어야 돼"
  "다지우고 다시" · "왜 사람 얼굴이 뭉개져 있어. 네가 제대로 좀 해 보라고."
  "필요한 무료 프로그램들이 있으면 어플로 연결해서 쓰면 되잖아. 장착해서." (무료 Gemini 키 = 0원 검수)

이 판에서 잠그는 것
 1. 한국사 프롬프트에 일본 기모노·유카타·사무라이·다다미, 유럽 성·고딕 요새, 현대 아파트·창문 금지 문구가
    강제로 들어가고, 세계사에는 들어가지 않는다.
 2. 모든 장면에 얼굴 뭉개짐(왜곡·기형·녹은 얼굴·손가락)·증명사진 구도 금지가 들어간다.
 3. 화풍은 실사가 아니라 '깔끔한 편집 다큐 일러스트'(자연스러운 인물 비율·따뜻한 빛·고증 의상).
 4. 원경 인물은 얼굴을 그리지 않는다(뒷모습·측면 실루엣) — 가까운 컷에서만 3/4 얼굴.
 5. 금지 문구가 길어져도 장면 설명·연도는 잘리지 않는다(프롬프트 자르기 순서).
 6. 로컬 품질 검사(해상도·흐림·빈 화면) + 무료 Gemini Vision 검수(0원) → 불량이면 최대 2번 다시 그림.
 7. 썸네일은 얼굴 클로즈업을 빼고 넓은 풍경·건축·유물을 고른다(검수에서 얼굴 문제면 다음 후보).
 8. 장면 매핑(scenemap)이 기모노·유럽 성·현대 원룸을 찾아 지우고 고증 가드를 다시 붙인다.
 9. 유튜브 videos.insert status.containsSyntheticMedia = True(기본) + 메타데이터 검사(자극·오인·AI 표시).
10. 불량·미리보기 영상 정리(clear_failed_previews)는 기본이 미리보기이고, 실행해도 지우지 않고 백업으로 옮긴다.
11. 화면 설정(그림 자동 검수) · 원격 명령(clean_previews) · 버전 2.3.9.

    python -m unittest tests.test_v239_youtube_guideline -v
"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import cleanup as cleanup_mod      # noqa: E402
from engine import images as img_mod           # noqa: E402
from engine import remote_cmd as remote_mod    # noqa: E402
from engine import review as review_mod        # noqa: E402
from engine import scenemap as sm              # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import youtube_upload as yt        # noqa: E402


def read_text(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


HTML = read_text(os.path.join(ROOT, "index.html"))
SERVER = read_text(os.path.join(ROOT, "서버.py"))
README = read_text(os.path.join(ROOT, "README_사용법.md"))
VERSION_JSON = json.loads(read_text(os.path.join(ROOT, "version.json")))


def make_image(path, w=1600, h=900, frame=None, blur=0, flat=False):
    """시험용 그림 — frame=(r,g,b) 이면 가장자리에 띠를, blur>0 이면 흐리게, flat=True 면 단색."""
    from PIL import Image, ImageDraw, ImageFilter
    im = Image.new("RGB", (w, h), (40, 60, 90))
    d = ImageDraw.Draw(im)
    if not flat:
        for i in range(0, w, 37):          # 초점(윤곽)을 만드는 무늬
            d.line([(i, 0), (w - i, h)], fill=(200, 180, 120), width=3)
            d.line([(0, i % max(1, h)), (w, (i * 3) % max(1, h))], fill=(120, 200, 160), width=2)
    if frame:
        d.rectangle([0, 0, w - 1, max(2, h // 90)], fill=frame)
        d.rectangle([0, h - max(3, h // 90), w - 1, h - 1], fill=frame)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    im.save(path, "JPEG", quality=92)
    return path


# ================================================================== 1. 금지 문구
class NegativePromptTest(unittest.TestCase):
    KOREA_SCENES = [
        {"heading": "고구려 안시성", "keyword_ko": "안시성", "category": "korea_history",
         "imagePromptEn": "Goguryeo soldiers defending a mountain fortress wall"},
        {"heading": "백제 한성", "keyword_ko": "백제", "category": "korea_history",
         "imagePromptEn": "Baekje royal palace hall with tiled roof, court officials"},
        {"heading": "신라 경주", "keyword_ko": "신라", "category": "korea_history",
         "imagePromptEn": "Silla stone pagoda in a temple courtyard at dawn"},
        {"heading": "고려 개경", "keyword_ko": "고려", "category": "korea_history",
         "imagePromptEn": "Goryeo palace gate with guards in armor"},
        {"heading": "조선 한양", "keyword_ko": "조선", "category": "korea_history",
         "imagePromptEn": "Joseon market street with hanbok merchants"},
        {"heading": "대한제국", "keyword_ko": "대한제국", "category": "korea_history",
         "imagePromptEn": "Korean officials of the Korean Empire in ceremonial robes"},
    ]

    def test_word_lists_exist(self):
        for w in ("kimono", "yukata", "samurai", "tatami", "european medieval castle",
                  "gothic fortress", "modern apartment", "modern window"):
            self.assertIn(w, img_mod.KOREA_NEGATIVE_WORDS, w)
        for w in ("distorted face", "ugly face", "deformed face", "uncanny valley",
                  "melted features", "extra fingers", "close-up portrait", "watermark", "text"):
            self.assertIn(w, img_mod.FACE_NEGATIVE_WORDS, w)
        self.assertIn("kimono", img_mod.NEGATIVE_WORDS)
        self.assertIn("melted features", img_mod.NEGATIVE_WORDS)

    def test_korean_history_scenes_block_japanese_european_and_modern(self):
        for sc in self.KOREA_SCENES:
            p = img_mod.free_ai_prompt(sc, 0, "korea_history").lower()
            for w in ("no kimono", "yukata", "samurai", "tatami", "european medieval castle",
                      "gothic fortress", "modern apartment", "modern window"):
                self.assertIn(w, p, "%s — %s" % (sc["heading"], w))

    def test_face_negative_in_every_scene(self):
        cases = self.KOREA_SCENES + [
            {"heading": "로마", "imagePromptEn": "Roman forum at noon, senators in togas"},
            {"heading": "이집트", "imagePromptEn": "ancient Egyptian temple with hieroglyphs"},
        ]
        for sc in cases:
            p = img_mod.free_ai_prompt(sc, 2).lower()
            self.assertIn("distorted", p, sc["heading"])
            self.assertIn("melted", p, sc["heading"])
            self.assertIn("extra fingers", p, sc["heading"])
            self.assertIn("close-up portrait", p, sc["heading"])

    def test_world_scene_has_no_korea_block(self):
        p = img_mod.free_ai_prompt(
            {"heading": "로마", "imagePromptEn": "Roman forum at noon, senators in togas"}, 0)
        self.assertNotIn(img_mod.KOREA_NEGATIVE, p)
        self.assertNotIn("no tatami", p.lower())

    def test_modern_korean_scene_blocks_kimono_but_not_armor_guard(self):
        p = img_mod.free_ai_prompt({"heading": "6·25 피란민", "keyword_ko": "6·25 피란민",
                                    "imagePromptEn": "Refugees walking south in 1950"},
                                   3, "korea_case").lower()
        self.assertIn("no kimono", p)
        self.assertNotIn("ancient korean armor", p)
        self.assertNotIn("no modern buildings", p)
        self.assertIn("20th century", p)

    def test_scene_prompt_paid_path_blocks_korea_style(self):
        p = img_mod.scene_prompt({"imagePromptEn": "Baekje palace hall", "category": "korea_history"},
                                 0, "korea_history")
        self.assertIn("no kimono", p)
        self.assertIn("modern apartment", p)
        self.assertIn("distorted face", p)


# ================================================================== 2. 화풍
class EditorialStyleTest(unittest.TestCase):
    def setUp(self):
        # v2.3.16 — 이 시험들은 '편집 다큐 일러스트' 화풍의 규칙을 지킨다 (기본 화풍은 실사 시네마틱)
        img_mod.set_look("editorial")

    def tearDown(self):
        img_mod.set_look("cinematic")

    def test_style_is_editorial_illustration_not_photoreal(self):
        st = img_mod.STYLE.lower()
        for token in ("clean editorial documentary illustration", "digital painting look",
                      "natural human proportions", "expressive warm lighting",
                      "coherent historical attire", "not photorealistic"):
            self.assertIn(token, st, token)

    def test_free_style_is_editorial(self):
        p = img_mod.free_ai_prompt({"heading": "백제", "keyword_ko": "백제",
                                    "imagePromptEn": "Baekje palace hall"}, 0, "korea_history").lower()
        self.assertIn("clean editorial", p)
        self.assertIn("natural human proportions", p)
        self.assertIn("not photorealistic", p)
        self.assertNotIn("oil painting", p)
        self.assertNotIn("photorealistic photo", p)

    def test_korea_fortress_words_become_sanseong(self):
        self.assertIn("mountain fortress", img_mod.korea_landmarks("a stone fortress wall at dawn"))
        self.assertIn("sanseong", img_mod.korea_landmarks("a castle on the ridge"))
        self.assertNotIn("fortress", img_mod.korea_landmarks("a castle walls").replace("fortress", ""))

    def test_wide_person_has_no_face_detail(self):
        sc = {"heading": "을지문덕", "keyword_ko": "을지문덕 장군", "category": "korea_history",
              "imagePromptEn": "General Eulji Mundeok on the fortress wall, Sui soldiers below"}
        p = img_mod.free_ai_prompt(sc, 0)
        self.assertIn("figure seen from behind or in side profile", p)
        self.assertIn("no face detail", p)
        self.assertNotIn("detailed realistic Korean facial features", p)

    def test_close_person_is_three_quarter(self):
        sc = {"heading": "을지문덕", "keyword_ko": "을지문덕 장군", "category": "korea_history",
              "imagePromptEn": "General Eulji Mundeok on the fortress wall, Sui soldiers below"}
        p = img_mod.free_ai_prompt(sc, 4)
        self.assertIn("natural three-quarter view", p)
        self.assertIn("detailed realistic Korean facial features", p)
        self.assertIn("calm natural expression", p)

    def test_prompt_keeps_scene_and_year_even_when_long(self):
        sc = {"heading": "1418년 수강궁", "keyword_ko": "수강궁", "category": "korea_history",
              "imagePromptEn": "a Goguryeo stone fortress wall on a mountain ridge at dawn, "
                               "tiled roofs in the valley below"}
        p = img_mod.free_ai_prompt(sc, 0, "korea_history")
        self.assertIn("Goguryeo stone", p)
        self.assertIn("mountain fortress", p)      # 'fortress' → 한국 산성으로 바뀐다
        self.assertIn("the year 1418", p)
        self.assertLessEqual(len(p), 1400)
        self.assertIn("no cartoon", p)

    def test_person_prompt_limit_and_guard_intact(self):
        sc = {"heading": "을지문덕", "keyword_ko": "을지문덕 장군", "category": "korea_history",
              "imagePromptEn": "General Eulji Mundeok on the fortress wall, Sui soldiers below"}
        p = img_mod.free_ai_prompt(sc, 0)
        self.assertLessEqual(len(p), img_mod.PERSON_PROMPT_LIMIT)
        self.assertTrue(p.rstrip().endswith("no cartoon"))

    def test_strict_and_no_people_variants(self):
        sc = {"heading": "백제", "keyword_ko": "백제", "category": "korea_history",
              "imagePromptEn": "Baekje king and officials in a palace hall"}
        strict = img_mod.free_ai_prompt(sc, 1, strict=True)
        self.assertIn("clean simple editorial illustration", strict)
        self.assertIn("melted faces", strict)
        alone = img_mod.free_ai_prompt(sc, 1, no_people=True)
        self.assertIn("no people", alone.lower())
        self.assertIn("no faces", alone.lower())
        self.assertNotIn("wide documentary illustration of this historical scene", alone)


# ================================================================== 3. 로컬 품질
class ImageQualityTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="v239_q_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_sharp_image_passes(self):
        p = make_image(os.path.join(self.td, "a.jpg"))
        q = img_mod.image_quality(p)
        self.assertTrue(q["ok"], q)
        self.assertGreater(q["sharp"], 5)

    def test_blurry_image_flagged(self):
        p = make_image(os.path.join(self.td, "b.jpg"), blur=9)
        q = img_mod.image_quality(p)
        self.assertFalse(q["ok"])
        self.assertEqual(q["reason"], "lowres")

    def test_tiny_image_flagged(self):
        p = make_image(os.path.join(self.td, "c.jpg"), w=640, h=360)
        q = img_mod.image_quality(p)
        self.assertFalse(q["ok"])
        self.assertEqual(q["reason"], "lowres")

    def test_flat_image_flagged(self):
        p = make_image(os.path.join(self.td, "d.jpg"), flat=True)
        q = img_mod.image_quality(p)
        self.assertFalse(q["ok"])

    def test_missing_file_is_not_fatal(self):
        q = img_mod.image_quality(os.path.join(self.td, "none.jpg"))
        self.assertTrue(q["ok"])          # 읽지 못해도 제작을 막지 않는다


# ================================================================== 4. 무료 Gemini 검수
class FakeGemini:
    def __init__(self, answers=None, raise_exc=None):
        self.answers = list(answers or [])
        self.raise_exc = raise_exc
        self.calls = 0
        self.seen = []

    def generate_with_images(self, prompt, images, **kw):
        self.calls += 1
        self.seen.append((prompt, images, kw))
        if self.raise_exc:
            raise self.raise_exc
        return self.answers.pop(0) if self.answers else '{"ok": true, "problems": [], "reason": "clean"}'


class ReviewParseTest(unittest.TestCase):
    def test_clean_json(self):
        v = review_mod.parse_verdict('{"ok": true, "problems": [], "reason": "clean"}')
        self.assertTrue(v["ok"])
        self.assertEqual(v["problems"], [])

    def test_problem_json(self):
        v = review_mod.parse_verdict('{"ok": false, "problems": ["face", "cross_culture"], '
                                     '"reason": "melted face and kimono"}')
        self.assertFalse(v["ok"])
        self.assertIn("face", v["problems"])
        self.assertIn("cross_culture", v["problems"])

    def test_code_fence_is_stripped(self):
        v = review_mod.parse_verdict('```json\n{"ok": false, "problems": ["modern"]}\n```')
        self.assertFalse(v["ok"])
        self.assertEqual(v["problems"], ["modern"])

    def test_ok_string_false(self):
        v = review_mod.parse_verdict('{"ok": "false", "problems": []}')
        self.assertFalse(v["ok"])
        self.assertEqual(v["problems"], ["other"])

    def test_garbage_is_treated_as_pass(self):
        v = review_mod.parse_verdict("I cannot see the image clearly.")
        self.assertTrue(v["ok"])

    def test_unknown_problem_becomes_other(self):
        v = review_mod.parse_verdict('{"ok": false, "problems": ["weird_hat"]}')
        self.assertEqual(v["problems"], ["other"])

    def test_verdict_text(self):
        t = review_mod.verdict_text({"ok": False, "problems": ["face"], "reason": "melted"})
        self.assertIn("얼굴 뭉개짐", t)
        self.assertIn("검수 통과", review_mod.verdict_text({"ok": True, "problems": []}))


class ReviewerTest(unittest.TestCase):
    def setUp(self):
        # v2.3.16 — 이 시험들은 '편집 다큐 일러스트' 화풍의 규칙을 지킨다 (기본 화풍은 실사 시네마틱)
        img_mod.set_look("editorial")

        self.td = tempfile.mkdtemp(prefix="v239_r_")
        self.path = make_image(os.path.join(self.td, "scene.jpg"))

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_disabled_without_keys(self):
        self.assertIsNone(review_mod.make_reviewer({"geminiKeys": []}))
        self.assertIsNone(review_mod.make_reviewer({"geminiKeys": ["k"], "imageReview": False}))
        self.assertFalse(review_mod.available({"geminiKeys": []}))

    def test_prompt_has_guideline_checks(self):
        g = FakeGemini(['{"ok": true, "problems": []}'])
        r = review_mod.Reviewer(["k"], log=lambda *_: None, gemini=g)
        v = r.judge(self.path, {"heading": "백제", "imagePromptEn": "Baekje palace"})
        self.assertTrue(v["ok"])
        prompt = g.seen[0][0]
        for token in ("face", "cross_culture", "modern", "text", "lowres",
                      "kimono", "European castle", "melted"):
            self.assertIn(token, prompt, token)
        self.assertIn("백제", prompt)                      # 장면 맥락이 함께 간다
        self.assertTrue(g.seen[0][1][0]["b64"])            # 그림이 base64 로 간다

    def test_reports_problem(self):
        g = FakeGemini(['{"ok": false, "problems": ["face"], "reason": "melted"}'])
        r = review_mod.Reviewer(["k"], log=lambda *_: None, gemini=g)
        v = r.judge(self.path, {})
        self.assertFalse(v["ok"])
        self.assertEqual(v["problems"], ["face"])

    def test_error_is_silent_and_stops(self):
        g = FakeGemini(raise_exc=RuntimeError("429 quota"))
        r = review_mod.Reviewer(["k"], log=lambda *_: None, gemini=g)
        v = r.judge(self.path, {})
        self.assertTrue(v["ok"])            # 검수 실패가 제작을 막지 않는다
        self.assertTrue(r.broken)
        self.assertIsNone(r.judge(self.path, {})["problems"] or None)

    def test_call_cap(self):
        g = FakeGemini(['{"ok": true, "problems": []}'] * 5)
        r = review_mod.Reviewer(["k"], log=lambda *_: None, gemini=g, max_calls=2)
        for _ in range(4):
            r.judge(self.path, {})
        self.assertEqual(g.calls, 2)
        self.assertFalse(r.available)

    def test_paid_key_is_never_used(self):
        keys = review_mod.keys_from_settings({"geminiKeys": ["free1", "free2"],
                                              "paidGeminiKey": "PAID"})
        self.assertEqual(keys, ["free1", "free2"])

    def test_stats_and_summary(self):
        st = review_mod.review_stats(12, 3, review_mod.Reviewer(["k"], gemini=FakeGemini()))
        self.assertTrue(st["used"])
        self.assertIn("3장", review_mod.summary_text(st))

    def test_review_scene_image_retries_then_gives_up(self):
        """검수 불량 → 1차(단순 구도) → 2차(사람 빼기) 순서로 다시 그리고, 그래도 안 되면 그대로 쓴다."""
        calls = []

        def fake_gen(prompt, path, **kw):
            calls.append(prompt)
            make_image(path)
            return path

        class AlwaysBad:
            calls = 0

            def judge(self, path, scene=None):
                self.calls += 1
                return {"ok": False, "problems": ["face"], "reason": "melted"}

        old = img_mod.generate_free_ai_image
        img_mod.generate_free_ai_image = fake_gen
        try:
            sc = {"heading": "백제", "keyword_ko": "백제", "category": "korea_history",
                  "imagePromptEn": "Baekje king in a palace hall"}
            path, probs = img_mod._review_scene_image(sc, 0, self.path, lambda *_: None,
                                                      lambda: False, 0.0, "", "", AlwaysBad())
        finally:
            img_mod.generate_free_ai_image = old
        self.assertEqual(len(calls), 2)
        self.assertIn("clean simple editorial illustration", calls[0])
        self.assertIn("no faces", calls[1].lower())
        self.assertIn("face", probs)
        self.assertTrue(os.path.isfile(path))

    def test_review_scene_image_passes_clean(self):
        class Clean:
            def judge(self, path, scene=None):
                return {"ok": True, "problems": []}

        path, probs = img_mod._review_scene_image({"heading": "백제"}, 0, self.path,
                                                  lambda *_: None, lambda: False, 0.0,
                                                  "", "", Clean())
        self.assertEqual(probs, [])
        self.assertEqual(path, self.path)


# ================================================================== 5. 썸네일
class ThumbnailBackgroundTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="v239_t_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_prefers_wide_landscape_over_face_closeup(self):
        wide = make_image(os.path.join(self.td, "wide.jpg"), 1600, 900)
        close = make_image(os.path.join(self.td, "close.jpg"), 1600, 900)
        images = [{"path": close, "source": "ai", "title": "인물"},
                  {"path": wide, "source": "ai", "title": "성벽"}]
        scenes = [{"heading": "왕", "imagePromptEn": "close-up portrait of a Korean king, "
                                                     "looking directly at the camera"},
                  {"heading": "성벽", "imagePromptEn": "wide landscape of the fortress wall and "
                                                      "mountain ridge at dawn"}]
        self.assertEqual(thumb_mod.pick_background(images, scenes), wide)

    def test_placeholders_and_tiny_images_skipped(self):
        tiny = make_image(os.path.join(self.td, "tiny.jpg"), 640, 360)
        ok = make_image(os.path.join(self.td, "ok.jpg"), 1600, 900)
        images = [{"path": tiny, "source": "ai"}, {"path": ok, "source": "ai"}]
        self.assertEqual(thumb_mod.pick_background(images, [{}, {}]), ok)
        self.assertEqual(thumb_mod.pick_background([{"path": tiny}], [{}]), "")

    def test_reviewer_skips_melted_face_candidate(self):
        a = make_image(os.path.join(self.td, "a.jpg"), 1600, 900)
        b = make_image(os.path.join(self.td, "b.jpg"), 1600, 900)

        class Bad:
            def judge(self, path, scene=None):
                return {"ok": False, "problems": ["face"]} if path == a else {"ok": True, "problems": []}

        images = [{"path": a, "source": "ai"}, {"path": b, "source": "ai"}]
        got = thumb_mod.pick_background(images, [{}, {}], reviewer=Bad())
        self.assertEqual(got, b)

    def test_no_zoom_in_variant_b(self):
        """b안은 a안과 같은 구도다 — 더 당겨 자르지 않는다(확대가 얼굴 뭉개짐을 드러내던 문제).

        v2.3.17 — 썸네일이 좌/우 분할 구도가 되어 왼쪽 가장자리는 검은 여백이다.
        그래서 '가장자리 픽셀' 대신 **그림 영역이 두 장에서 픽셀까지 같은지**로 본다.
        """
        src = os.path.join(self.td, "src.jpg")
        make_image(src, 1600, 900, frame=(255, 0, 0))
        out = thumb_mod.make_variants(src, self.td, ["백제의 마지막 밤"], ["숨은 기록"])
        self.assertTrue(out["a"] and out["b"])
        from PIL import Image
        with Image.open(out["a"]) as ia, Image.open(out["b"]) as ib:
            a, b = ia.convert("RGB"), ib.convert("RGB")
            box = (int(1280 * 0.55), 0, 1280, 720)
            self.assertEqual(a.crop(box).tobytes(), b.crop(box).tobytes())
            # 원본 위쪽 가장자리의 빨간 띠가 두 장 모두 그림 영역에 남아 있다
            self.assertGreater(a.getpixel((1279, 2))[0], 150)
            self.assertGreater(b.getpixel((1279, 2))[0], 150)

    def test_source_has_no_crop_zoom(self):
        src = read_text(os.path.join(ROOT, "engine", "thumbnail.py"))
        self.assertNotIn("w * 0.06", src)
        self.assertIn("Image.blend(img, dark, 0.10)", src)


# ================================================================== 6. 장면 매핑
class SceneMapV239Test(unittest.TestCase):
    def _scene(self, **kw):
        base = {"no": 1, "heading": "백제", "keyword_ko": "백제", "keyword_en": "Baekje",
                "imagePromptEn": "the year 475 in Baekje Korea, a palace hall, bright daylight",
                "text": "475년, 백제는 한성에 도읍을 두었습니다."}
        base.update(kw)
        return base

    def test_cross_style_detected_and_fixed(self):
        s = self._scene(imagePromptEn="the year 475 in Baekje Korea, a king wearing a kimono "
                                      "in front of a European medieval castle, modern apartment behind")
        chk = sm.check_scene(s)
        self.assertIn("cross_style", chk["issues"])
        fixed, _ = sm.fix_scene(s, chk)
        low = fixed["imagePromptEn"].lower()
        positive = sm._positive_clauses(fixed["imagePromptEn"]).lower()   # 금지 문구('no kimono…')는 빼고
        for w in ("kimono", "european medieval castle", "modern apartment"):
            self.assertNotIn(w, positive)
        self.assertIn("no kimono", low)
        self.assertIn("no distorted or melted faces", low)
        self.assertEqual(sm.check_scene(fixed)["issues"], [])

    def test_clean_korean_prompt_not_flagged(self):
        s = self._scene(imagePromptEn="the year 475 in Baekje Korea, a king greeting officials "
                                      "in a palace courtyard, bright daylight")
        self.assertEqual(sm.check_scene(s)["issues"], [])

    def test_guard_words_do_not_look_like_region_mismatch(self):
        # 'no Japanese costume' 같은 금지 문구를 일본 장면으로 오인하지 않는다
        p = "authentic Korean architecture, a palace hall, no Japanese or Western costume, " \
            "no kimono, no European castle"
        self.assertEqual(sm._prompt_regions(p), {"korea"})

    def test_map_text_names_the_style_fix(self):
        scenes = [self._scene(imagePromptEn="a king in a kimono in a European medieval castle")]
        stats = sm.enforce(scenes)
        self.assertIn("화풍", sm.map_text(stats))

    def test_guard_has_face_terms(self):
        self.assertIn("no distorted or melted faces", sm.guard_en("korea", "ancient"))
        self.assertIn("no headshot framing", sm.guard_en("rome", "ancient"))
        self.assertIn("no distorted or melted faces", sm.guard_en("korea", "modern"))


# ================================================================== 7. 유튜브 가이드
class YouTubeGuidelineTest(unittest.TestCase):
    def test_synthetic_media_default_on(self):
        body = yt.build_video_body("제목", "AI로 만든 역사 다큐")
        self.assertTrue(body["status"]["containsSyntheticMedia"])

    def test_synthetic_media_can_be_turned_off(self):
        body = yt.build_video_body("제목", "설명", synthetic_media=False)
        self.assertFalse(body["status"]["containsSyntheticMedia"])

    def test_kids_and_publish_at_still_work(self):
        body = yt.build_video_body("제목", "설명", privacy="public",
                                   publish_at="2026-12-20T10:00:00+09:00", made_for_kids=True)
        self.assertEqual(body["status"]["privacyStatus"], "private")
        self.assertEqual(body["status"]["publishAt"], "2026-12-20T10:00:00+09:00")
        self.assertTrue(body["status"]["selfDeclaredMadeForKids"])
        self.assertTrue(body["status"]["containsSyntheticMedia"])
        self.assertEqual(body["snippet"]["categoryId"], "27")

    def test_validate_metadata_clean(self):
        r = yt.validate_metadata("백제의 마지막 밤", "AI 재현 그림으로 만든 역사 다큐입니다.", ["백제", "역사"])
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["warnings"], [])

    def test_validate_metadata_sensational_title_neutralized(self):
        r = yt.validate_metadata("충격! 100% 사실, 백제의 비밀", "AI 그림 다큐", ["백제"])
        self.assertFalse(r["ok"])
        self.assertNotIn("충격", r["title"])
        self.assertNotIn("100% 사실", r["title"])
        self.assertTrue(any("자극" in w for w in r["warnings"]))

    def test_validate_metadata_requires_ai_notice(self):
        r = yt.validate_metadata("백제의 밤", "그날의 이야기를 담았습니다.", ["백제"])
        self.assertTrue(any("AI" in w for w in r["warnings"]))

    def test_validate_metadata_limits(self):
        r = yt.validate_metadata("가" * 200, "설명 " * 2000, ["태그%d" % i for i in range(60)])
        self.assertLessEqual(len(r["title"]), 100)
        self.assertLessEqual(len(r["description"]), 4900)
        self.assertLessEqual(len(r["tags"]), 40)
        self.assertTrue(r["warnings"])

    def test_tags_string_is_split(self):
        r = yt.validate_metadata("제목", "AI 다큐", "백제, 역사; 고구려")
        self.assertEqual(r["tags"], ["백제", "역사", "고구려"])

    def test_upload_sends_synthetic_flag(self):
        td = tempfile.mkdtemp(prefix="v239_u_")
        try:
            video = os.path.join(td, "a.mp4")
            with open(video, "wb") as f:
                f.write(b"x" * 2048)
            seen = {}
            old_http, old_put = yt._http, yt._put_chunks

            def fake_http(method, url, data=None, headers=None, timeout=120):
                seen["body"] = json.loads((data or b"{}").decode("utf-8"))
                seen["url"] = url
                return 200, {"location": "https://upload.example/x"}, b"{}"

            yt._http = fake_http
            yt._put_chunks = lambda location, path, size, token, log=print, tries=3: {
                "id": "VID123", "status": {"privacyStatus": "unlisted"},
                "snippet": {"title": "제목"}}
            try:
                out = yt.upload_video(video, "제목", "AI 다큐", tags=["역사"],
                                      privacy="unlisted", log=lambda *_: None, token="T")
            finally:
                yt._http, yt._put_chunks = old_http, old_put
            self.assertTrue(seen["body"]["status"]["containsSyntheticMedia"])
            self.assertTrue(out["syntheticMedia"])
            self.assertIn("part=snippet,status", seen["url"])
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_upload_sanitizes_metadata_before_sending(self):
        td = tempfile.mkdtemp(prefix="v239_u2_")
        try:
            video = os.path.join(td, "a.mp4")
            with open(video, "wb") as f:
                f.write(b"x" * 2048)
            seen = {}
            logs = []
            old_http, old_put = yt._http, yt._put_chunks

            def fake_http(method, url, data=None, headers=None, timeout=120):
                seen["body"] = json.loads((data or b"{}").decode("utf-8"))
                return 200, {"location": "https://upload.example/x"}, b"{}"

            yt._http = fake_http
            yt._put_chunks = lambda *a, **k: {"id": "V2", "status": {"privacyStatus": "unlisted"}}
            try:
                yt.upload_video(video, "충격! 100% 사실", "AI 그림", log=logs.append, token="T")
            finally:
                yt._http, yt._put_chunks = old_http, old_put
            self.assertNotIn("충격", seen["body"]["snippet"]["title"])
            self.assertTrue(any("메타데이터 확인" in x for x in logs))
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ================================================================== 8. 영상 정리
class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="v239_c_")
        for rel, broken in (("역사다큐/2026-12-14_1010_미리보기_백제", False),
                            ("역사다큐/2026-12-14_1111_백제의_마지막_밤", False),
                            ("역사다큐/2026-12-14_1212_깨진편", True)):
            d = os.path.join(self.root, rel)
            os.makedirs(d)
            with open(os.path.join(d, "본편.mp4"), "wb") as f:
                f.write(b"" if broken else b"x" * 4096)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def test_candidates_find_preview_and_broken_only(self):
        got = {c["rel"] for c in cleanup_mod.preview_candidates(self.root)}
        self.assertIn("역사다큐/2026-12-14_1010_미리보기_백제", got)
        self.assertIn("역사다큐/2026-12-14_1212_깨진편", got)
        self.assertNotIn("역사다큐/2026-12-14_1111_백제의_마지막_밤", got)

    def test_dry_run_moves_nothing(self):
        res = cleanup_mod.clear_failed_previews(self.root, apply=False, log=lambda *_: None)
        self.assertFalse(res["applied"])
        self.assertEqual(res["moved"], [])
        self.assertTrue(os.path.isdir(os.path.join(self.root, "역사다큐/2026-12-14_1010_미리보기_백제")))
        self.assertIn("미리보기만", res["message"])

    def test_apply_moves_to_backup_and_keeps_normal(self):
        res = cleanup_mod.clear_failed_previews(self.root, apply=True, log=lambda *_: None)
        self.assertTrue(res["applied"])
        self.assertEqual(len(res["moved"]), 2)
        self.assertTrue(os.path.isdir(res["backup"]))
        self.assertFalse(os.path.exists(
            os.path.join(self.root, "역사다큐/2026-12-14_1010_미리보기_백제")))
        self.assertTrue(os.path.isdir(
            os.path.join(self.root, "역사다큐/2026-12-14_1111_백제의_마지막_밤")))
        moved_files = []
        for dp, _dn, fns in os.walk(res["backup"]):
            moved_files += fns
        self.assertTrue(moved_files)          # 지우지 않고 옮겨 두었다

    def test_names_targets_specific_episode(self):
        got = cleanup_mod.preview_candidates(self.root, names=["백제의 마지막"])
        self.assertEqual([c["rel"] for c in got], ["역사다큐/2026-12-14_1111_백제의_마지막_밤"])

    def test_nothing_to_clean(self):
        empty = tempfile.mkdtemp(prefix="v239_c2_")
        try:
            res = cleanup_mod.clear_failed_previews(empty, log=lambda *_: None)
            self.assertEqual(res["found"], [])
            self.assertIn("없습니다", res["message"])
        finally:
            shutil.rmtree(empty, ignore_errors=True)

    def test_remote_command_kind(self):
        cmd = remote_mod.normalize({"id": "c1", "kind": "clean_previews", "approved": True,
                                    "confirm": True, "names": ["백제"]})
        self.assertTrue(cmd["supported"])
        self.assertTrue(cmd["confirm"])
        self.assertEqual(cmd["names"], ["백제"])
        self.assertIn("정리", remote_mod.command_label(cmd))
        self.assertIn("미리보기", remote_mod.command_label(
            remote_mod.normalize({"id": "c2", "kind": "clean_previews"})))


# ================================================================== 9. 화면·서버·버전
class WiringTest(unittest.TestCase):
    def test_index_has_review_toggle(self):
        self.assertIn('id="imgReviewOpt"', HTML)
        self.assertIn("saveImgReview", HTML)
        self.assertIn("/api/settings', {imageReview", HTML.replace('"', "'"))

    def test_server_accepts_image_review_and_cleanup(self):
        self.assertIn('"imageReview" in b', SERVER)
        self.assertIn('"/api/cleanup/previews"', SERVER)
        self.assertIn('"clean_previews"', SERVER)

    def test_settings_default_has_review(self):
        from engine import util as util_mod
        self.assertNotIn("imageReview", util_mod.DEFAULT_SETTINGS)   # 없으면 켜진 것으로 본다
        self.assertIsNot(img_mod.__dict__.get("image_quality"), None)

    def test_pipeline_uses_pick_background(self):
        self.assertIn("_pick_thumb_source(scene_images, scenes, settings=s, log=job.log)", SERVER)
        self.assertIn("thumb_mod.pick_background", SERVER)

    def test_version_is_239(self):
        # v2.3.11 — 판이 올라가도 이 시험은 '2.3.9 이후 기능이 남아 있는지'만 본다
        self.assertGreaterEqual(tuple(int(x) for x in version_mod.VERSION.split(".")),
                                (2, 3, 9))
        self.assertGreaterEqual(tuple(int(x) for x in VERSION_JSON["version"].split(".")),
                                (2, 3, 9))
        self.assertEqual(VERSION_JSON["version"], version_mod.VERSION)   # 두 곳이 항상 같다

    def test_readme_mentions_guideline(self):
        self.assertIn("2.3.9", README)
        self.assertIn("containsSyntheticMedia", README)


if __name__ == "__main__":
    unittest.main(verbosity=2)
