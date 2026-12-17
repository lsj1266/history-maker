# -*- coding: utf-8 -*-
"""v2.2.9 — 무료(0원) AI 실사 사극 그림 모드 시험.

실제 네트워크 없이 다음을 검사한다.
 · 프롬프트·URL 만들기 (장면 설명 → 영문 시네마틱 그림 프롬프트, 16:9·글자 없음)
 · 45초/1장 한도(402)·일시 장애(503) 응답을 'Retry after Ns' 대로 기다렸다 다시 시도하는지
 · 받은 파일이 진짜 그림인지 검사 (깨진 HTML·단색·너무 작은 파일 거르기)
 · 워터마크(pollinations.ai)·액자 테두리 잘라 내고 1920x1080 JPEG로 저장하는지
 · 무료 모드에서 위키백과 사진이 함부로 섞이지 않고, 실패한 칸은 대체 카드로 채우는지
 · 화면·비용표 문구가 '무료 AI 그림'으로 바뀌었는지
"""
import io
import os
import shutil
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import images as img_mod
from engine import cost as cost_mod


def _picture(w=1024, h=576, watermark=False, frame=0):
    """그라데이션 + (선택) 검은 액자 테두리 + (선택) 오른쪽 아래 흰 워터마크."""
    im = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / float(h)
        d.line([(0, y), (w, y)], fill=(int(40 + 150 * t), int(30 + 110 * t), int(20 + 60 * t)))
    d.ellipse([w * 0.55, h * 0.15, w * 0.8, h * 0.45], fill=(235, 210, 160))
    if frame:
        d.rectangle([0, 0, w - 1, frame], fill=(0, 0, 0))
        d.rectangle([0, h - 1 - frame, w - 1, h - 1], fill=(0, 0, 0))
        d.rectangle([0, 0, frame, h - 1], fill=(0, 0, 0))
        d.rectangle([w - 1 - frame, 0, w - 1, h - 1], fill=(0, 0, 0))
    if watermark:
        d.text((int(w * 0.86), int(h * 0.95)), "pollinations.ai", fill=(255, 255, 255))
        for i in range(40):
            d.point((int(w * 0.84) + i, int(h * 0.96)), fill=(255, 255, 255))
    return im


def _bytes(im, fmt="JPEG"):
    b = io.BytesIO()
    im.save(b, fmt, quality=92)
    return b.getvalue()


class PromptTest(unittest.TestCase):
    def setUp(self):
        # v2.3.16 — 이 시험들은 '편집 다큐 일러스트' 화풍의 규칙을 지킨다 (기본 화풍은 실사 시네마틱)
        img_mod.set_look("editorial")

    def tearDown(self):
        img_mod.set_look("cinematic")

    def _general(self, **kw):
        s = {"heading": "살수대첩", "keyword_ko": "살수대첩",
             "imagePromptEn": "General Eulji Mundeok on the fortress wall at dawn, "
                              "Sui soldiers crossing the flooded Salsu river below",
             "shot": "wide establishing shot", "category": "korea_history"}
        s.update(kw)
        return s

    def _landscape(self, **kw):
        s = {"heading": "성벽", "keyword_ko": "성벽",
             "imagePromptEn": "Goguryeo stone fortress wall on a mountain ridge at dawn, "
                              "tiled roofs below",
             "shot": "wide establishing shot", "category": "korea_history"}
        s.update(kw)
        return s

    def test_prompt_is_one_line_with_style_and_shot(self):
        p = img_mod.free_ai_prompt(self._landscape(), 0)
        self.assertNotIn("\n", p)
        # v2.3.9 — 'fortress'는 한국 산성으로 바뀌어 쓰인다(FLUX 가 유럽 성을 그리는 문제)
        self.assertIn("Goguryeo stone", p)
        self.assertIn("mountain fortress", p)
        self.assertIn("modern Korean historical documentary illustration", p)
        self.assertIn("wide establishing shot", p)
        self.assertLessEqual(len(p), 1400)

    def test_style_is_live_action_not_oil_painting(self):
        p = img_mod.free_ai_prompt(self._landscape(), 3)
        self.assertIn("clear detailed realism", p)
        self.assertNotIn("oil painting", p)
        self.assertNotIn("film still", p)        # 'film still' 은 두 칸 필름 그림을 만든다

    def test_korean_scene_gets_korean_look(self):
        p = img_mod.free_ai_prompt(self._landscape(), 3)
        self.assertIn("Korean lamellar armor", p)
        self.assertIn("East Asian Korean faces", p)
        # 한국사가 아닌 장면에는 한국 문구를 넣지 않는다
        other = img_mod.free_ai_prompt(
            {"heading": "로마", "imagePromptEn": "Roman forum at noon, senators in togas"}, 0)
        self.assertNotIn("Korean lamellar", other)
        self.assertNotIn("Korean armor", other)

    def test_no_letterbox_phrase(self):
        sc = self._landscape(imagePromptEn="A castle, 16:9 widescreen cinematic composition, dusk")
        p = img_mod.free_ai_prompt(sc, 0)
        self.assertNotIn("16:9 widescreen cinematic composition", p)
        self.assertIn("full-frame", p)

    def test_person_scene_gets_face_closeup(self):
        # v2.3.6 — 정면 증명사진 대신 사건·건축·풍경이 보이는 넓은 그림이 기본.
        p = img_mod.free_ai_prompt(self._general(), 0)
        self.assertIn("wide documentary illustration of this historical scene", p)
        self.assertIn("full scene visible", p)
        self.assertIn("not staring at the viewer", p)
        # v2.3.9 — 넓은 그림 속 작은 실사 얼굴은 무료 모델이 100% 뭉갠다(성재님 지적).
        #   원경 인물은 뒷모습·측면 실루엣으로 두고 얼굴을 묘사하지 않는다.
        self.assertIn("figure seen from behind or in side profile", p)
        self.assertIn("no face detail", p)
        self.assertNotIn("detailed realistic Korean facial features", p)
        self.assertNotIn("East Asian", p.replace("no East Asian armor", ""))
        self.assertIn("an ancient Korean general", p)      # 이름만으로는 FLUX 가 역할을 모른다
        self.assertIn("adult Korean man", p)
        self.assertNotIn("close-up portrait", p.replace("no close-up portraits", ""))
        self.assertLessEqual(len(p), img_mod.PERSON_PROMPT_LIMIT)
        # 5장면에 1번 오는 가까운 컷에서만 얼굴을 그린다(3/4 각도 · 자연스러운 표정)
        close = img_mod.free_ai_prompt(self._general(), 4)
        self.assertIn("detailed realistic Korean facial features", close)
        self.assertIn("natural three-quarter view", close)

    def test_close_scene_is_rare_and_stays_in_the_scene(self):
        p1 = img_mod.free_ai_prompt(self._general(), 4)     # 5장면에 1번만 조금 가까이
        self.assertIn("medium-shot documentary illustration", p1)
        self.assertIn("waist-up figure", p1)
        self.assertIn("looking toward the scene", p1)

    def test_queen_is_woman(self):
        p = img_mod.free_ai_prompt({"heading": "선덕여왕", "keyword_ko": "선덕여왕",
                                    "imagePromptEn": "Queen Seondeok seated in the palace hall"},
                                   0, "korea_history")
        self.assertIn("adult Korean woman", p)
        self.assertIn("an ancient Korean queen", p)

    def test_group_scene_has_no_gender(self):
        p = img_mod.free_ai_prompt({"heading": "안시성", "keyword_ko": "안시성",
                                    "imagePromptEn": "Tang soldiers charging the wall at night"}, 0)
        self.assertNotIn("adult Korean man", p)
        self.assertNotIn("adult Korean woman", p)

    def test_object_scene_is_not_a_portrait(self):
        p = img_mod.free_ai_prompt({"heading": "왕의 검", "keyword_ko": "왕의 검",
                                    "imagePromptEn": "ancient iron sword in a stone tomb"}, 0)
        self.assertNotIn("portrait photograph", p)

    def test_prompt_has_period_guard(self):
        p = img_mod.free_ai_prompt(self._general(), 0)
        for w in ("no western hats", "no eyeglasses", "no modern objects", "no cartoon"):
            self.assertIn(w, p)
        self.assertTrue(p.rstrip().endswith("no cartoon"))

    def test_modern_case_has_no_armor_guard(self):
        p = img_mod.free_ai_prompt({"heading": "6·25 피란민", "keyword_ko": "6·25 피란민",
                                    "imagePromptEn": "Refugees walking south in 1950"}, 3, "korea_case")
        self.assertIn("20th century", p)
        self.assertNotIn("no modern buildings", p)
        self.assertNotIn("ancient Korean armor", p)

    def test_has_person(self):
        self.assertTrue(img_mod.has_person("Sui soldiers wading across the river"))
        self.assertTrue(img_mod.has_person("a king on the throne"))
        self.assertTrue(img_mod.has_person("조선의 왕"))
        self.assertFalse(img_mod.has_person("kingdom of silla"))
        self.assertFalse(img_mod.has_person("no people, empty fortress wall"))
        self.assertFalse(img_mod.has_person("ancient stone pagoda at dawn"))

    def test_falls_back_to_keyword_when_no_prompt(self):
        p = img_mod.free_ai_prompt({"heading": "장면", "keyword_en": "ancient well"}, 2)
        self.assertIn("ancient well", p)

    def test_url_encodes_and_carries_params(self):
        u = img_mod.free_ai_url("고구려 기마병, cinematic", seed=42)
        self.assertTrue(u.startswith(img_mod.FREE_AI_URL))
        self.assertIn("width=%d" % img_mod.FREE_AI_W, u)
        self.assertIn("height=%d" % img_mod.FREE_AI_H, u)
        self.assertIn("model=flux", u)
        self.assertIn("nologo=true", u)
        self.assertIn("seed=42", u)
        self.assertNotIn(" ", u)
        self.assertIn("%EA%B3%A0", u)          # 한글은 URL 인코딩

    def test_url_has_no_referrer(self):
        # referrer 를 넣으면 CDN 이 프롬프트를 무시한 옛 그림을 돌려줬다(2026-12 확인)
        self.assertNotIn("referrer", img_mod.free_ai_url("x", 1))


class RetrySecsTest(unittest.TestCase):
    def test_parses_retry_after(self):
        self.assertEqual(img_mod._retry_secs('{"error":"Free limit reached... Retry after 37s"}'), 37.0)
        self.assertEqual(img_mod._retry_secs("Retry after 10s"), 10.0)
        self.assertEqual(img_mod._retry_secs("no hint"), 0.0)
        self.assertEqual(img_mod._retry_secs(None), 0.0)


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.old = img_mod.urllib.request.urlopen

    def tearDown(self):
        img_mod.urllib.request.urlopen = self.old

    def _raise(self, code, body):
        import urllib.error

        def fake(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, code, "x", {},
                                         io.BytesIO(body.encode("utf-8")))
        img_mod.urllib.request.urlopen = fake

    def test_402_is_rate_limited_with_hint(self):
        from engine.images import _RateLimited
        self._raise(402, '{"error":{"code":"FREE_LIMIT","message":"Free limit reached: 1 image every '
                         '45 seconds per IP. Retry after 37s"}}')
        with self.assertRaises(_RateLimited) as ctx:
            img_mod._fetch_ai("https://image.pollinations.ai/prompt/x")
        self.assertEqual(ctx.exception.wait, 37.0)

    def test_503_waits_a_little(self):
        from engine.images import _RateLimited
        self._raise(503, '{"error":{"code":"SERVICE_UNAVAILABLE","message":"Retry after 10s"}}')
        with self.assertRaises(_RateLimited) as ctx:
            img_mod._fetch_ai("https://image.pollinations.ai/prompt/x")
        self.assertEqual(ctx.exception.wait, 10.0)

    def test_html_answer_is_rejected(self):
        class R(io.BytesIO):
            headers = {"Content-Type": "text/html"}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False
        img_mod.urllib.request.urlopen = lambda req, timeout=None: R(b"<html>oops</html>")
        with self.assertRaises(RuntimeError):
            img_mod._fetch_ai("https://image.pollinations.ai/prompt/x")


class SaveTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_saves_1920x1080_jpeg(self):
        p = os.path.join(self.td, "a.jpg")
        img_mod._save_ai_image(_bytes(_picture()), p)
        im = Image.open(p)
        self.assertEqual(im.format, "JPEG")
        self.assertEqual(im.size, (1920, 1080))

    def test_watermark_removed(self):
        raw = _bytes(_picture(watermark=True))
        self.assertTrue(img_mod._has_watermark(Image.open(io.BytesIO(raw))))
        p = os.path.join(self.td, "b.jpg")
        img_mod._save_ai_image(raw, p)
        self.assertFalse(img_mod._has_watermark(Image.open(p)))

    def test_black_frame_trimmed(self):
        raw = _bytes(_picture(frame=40), "PNG")
        out = img_mod._trim_frame(Image.open(io.BytesIO(raw)))
        self.assertLess(out.size[1], 576)
        self.assertEqual(out.size[0], 1024)        # 좌우 구도는 건드리지 않는다

    def test_frame_free_picture_is_untouched(self):
        im = _picture(watermark=False)
        self.assertEqual(img_mod._trim_frame(im).size, im.size)

    def test_too_small_or_flat_is_rejected(self):
        with self.assertRaises(ValueError):
            img_mod._save_ai_image(_bytes(Image.new("RGB", (400, 200), (10, 10, 10))),
                                   os.path.join(self.td, "c.jpg"))
        with self.assertRaises(ValueError):
            img_mod._save_ai_image(_bytes(Image.new("RGB", (1024, 576), (10, 10, 10))),
                                   os.path.join(self.td, "d.jpg"))

    def test_broken_bytes_raise(self):
        with self.assertRaises(Exception):
            img_mod._save_ai_image(b"<html>not an image</html>", os.path.join(self.td, "e.jpg"))


class GenerateRetryTest(unittest.TestCase):
    """한도(402)와 일시 장애를 스스로 풀어 가며 결국 한 장을 남기는지."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old_fetch = img_mod._fetch_ai
        self.old_sleep = img_mod._ai_sleep
        self.sleeps = []
        img_mod._ai_sleep = lambda secs, stop=None: self.sleeps.append(round(secs, 1)) or True
        img_mod._pace_last[0] = 0.0

    def tearDown(self):
        img_mod._fetch_ai = self.old_fetch
        img_mod._ai_sleep = self.old_sleep
        shutil.rmtree(self.td, ignore_errors=True)

    def test_waits_retry_after_then_succeeds(self):
        calls = {"n": 0}

        def fake(url, timeout=None):
            calls["n"] += 1
            if calls["n"] == 1:
                raise img_mod._RateLimited(30)
            return _bytes(_picture())

        img_mod._fetch_ai = fake
        p = img_mod.generate_free_ai_image("수양대군, cinematic", os.path.join(self.td, "s.jpg"),
                                           seed=7, gap=0)
        self.assertTrue(p and os.path.isfile(p))
        self.assertEqual(calls["n"], 2)
        self.assertEqual(self.sleeps[0], 31.0)          # Retry after 30s + 1초 여유

    def test_hard_errors_give_up_without_file(self):
        def fake(url, timeout=None):
            raise RuntimeError("HTTP 400 bad prompt")

        img_mod._fetch_ai = fake
        p = img_mod.generate_free_ai_image("x", os.path.join(self.td, "s.jpg"), seed=1, gap=0)
        self.assertIsNone(p)
        self.assertFalse(os.path.exists(os.path.join(self.td, "s.jpg")))

    def test_stop_request_ends_wait(self):
        img_mod._fetch_ai = lambda url, timeout=None: (_ for _ in ()).throw(img_mod._RateLimited(60))
        p = img_mod.generate_free_ai_image("x", os.path.join(self.td, "s.jpg"), seed=1, gap=0,
                                           should_stop=lambda: True)
        self.assertIsNone(p)


class PlanTest(unittest.TestCase):
    """build_image_plan 무료 모드 — AI 그림이 기본, 위키백과 사진은 설정했을 때만."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old_ai = img_mod._free_ai_images
        self.old_wiki = img_mod._wiki_images
        self.wiki_called = {"n": 0}

    def tearDown(self):
        img_mod._free_ai_images = self.old_ai
        img_mod._wiki_images = self.old_wiki
        shutil.rmtree(self.td, ignore_errors=True)

    def _fake_ai(self, scenes, data, img_dir, log=print, progress=None, should_stop=None,
                 indices=None, span=(0, 100), gap=None, mode="", preset=""):
        out = {}
        for i, sc in enumerate(scenes):
            p = os.path.join(img_dir, "scene_%03d.jpg" % (i + 1))
            im = _picture()
            d = ImageDraw.Draw(im)
            # v2.3.15 — 장면마다 다른 그림(중복 해시 가드에 걸리지 않게)
            d.rectangle([40 + i * 90, 60, 220 + i * 90, 260], fill=(30 + i * 60, 90, 200 - i * 40))
            im.save(p, "JPEG")
            out[i] = {"path": p, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                      "license": "AI generated", "title": "무료 AI 그림 %d" % (i + 1),
                      "page": "", "source": "ai"}
        return out

    def test_free_mode_uses_ai_images_only(self):
        img_mod._free_ai_images = self._fake_ai
        img_mod._wiki_images = lambda *a, **k: self.wiki_called.__setitem__("n", 1) or {}
        scenes = [{"heading": "장면 %d" % i, "imagePromptEn": "Goguryeo scene %d" % i}
                  for i in range(3)]
        out = img_mod.build_image_plan(scenes, {"title": "살수대첩"}, self.td,
                                       log=lambda *_: None, settings={"imageEngine": "free"})
        self.assertEqual(len(out), 3)
        self.assertTrue(all(r["source"] == "ai" for r in out))
        self.assertEqual(self.wiki_called["n"], 0)

    def test_free_failure_fills_placeholder_not_wikipedia(self):
        img_mod._free_ai_images = lambda *a, **k: {}
        img_mod._wiki_images = lambda *a, **k: self.wiki_called.__setitem__("n", 1) or {}
        old_fill = img_mod._unique_fill_one
        img_mod._unique_fill_one = lambda *a, **k: None      # v2.3.15 — 재시도는 네트워크 없이 시험
        try:
            scenes = [{"heading": "장면 %d" % i} for i in range(2)]
            out = img_mod.build_image_plan(scenes, {"title": "t"}, self.td,
                                           log=lambda *_: None, settings={"imageEngine": "free"})
        finally:
            img_mod._unique_fill_one = old_fill
        self.assertTrue(all(r["source"] == "placeholder" for r in out))
        self.assertEqual(self.wiki_called["n"], 0)

    def test_wiki_fallback_only_when_asked(self):
        img_mod._free_ai_images = lambda *a, **k: {}
        fake = {"path": os.path.join(self.td, "w.jpg"), "credit": "", "license": "",
                "title": "위키 사진", "page": "", "source": "wikimedia"}
        _picture().save(fake["path"], "JPEG")
        img_mod._wiki_images = lambda *a, **k: self.wiki_called.__setitem__("n", 1) or {0: fake}
        scenes = [{"heading": "장면"}]
        out = img_mod.build_image_plan(scenes, {"title": "t"}, self.td, log=lambda *_: None,
                                       settings={"imageEngine": "free", "freeImageFallback": "wiki"})
        self.assertEqual(self.wiki_called["n"], 1)
        self.assertEqual(out[0]["source"], "wikimedia")


class LabelTest(unittest.TestCase):
    def test_cost_label_says_free_ai(self):
        label = cost_mod.IMAGE_MODELS["free"]["label"]
        self.assertIn("AI", label)
        self.assertNotIn("위키백과", label)
        self.assertEqual(cost_mod.IMAGE_MODELS["free"]["per_image_usd"], 0.0)
        est = cost_mod.estimate(5, "free")
        self.assertEqual(est["total"], 0)

    def test_screen_label_says_free_ai(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("무료 — 0원 AI 다큐 일러스트 그림", html)
        self.assertNotIn("무료 — 위키백과·커먼즈 사진", html)
        self.assertIn("(사진 아님)", html)
        self.assertIn("밝은 다큐 일러스트", html)
        self.assertNotIn("유화", html)

    def test_cost_label_says_live_action(self):
        self.assertIn("다큐 일러스트", cost_mod.IMAGE_MODELS["free"]["label"])


if __name__ == "__main__":
    unittest.main()
