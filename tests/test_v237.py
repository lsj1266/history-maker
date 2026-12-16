# -*- coding: utf-8 -*-
"""v2.3.7 — 실제 옛 사진 검색 + 흑백 컬러 복원('고사진 타임슬립') 회귀 시험.

성재님(2026-12-15 10:29~10:31): 「그날의 사진첩」의 `100년 전 경주는 이랬습니다` 를 보내며
"이정도 수준만되면좋겠네" · "그래"(v2.3.7 로 붙이라는 승인).

이 판에서 잠그는 것
 1. 커먼즈 응답 파싱 · 라이선스 관문(PD·CC0·CC BY·CC BY-SA 만, NC·ND 제외)
 2. 옛 사진 관문 — 촬영 연도 1975년 이전 또는 PD-old 계열 라이선스.
    2021년에 찍은 '부에노스아이레스 다보탑 복제품'이 1910년 사진으로 둔갑하지 않는다.
 3. 지도·도장·신문·우표 같은 '사진 아닌 것' 제외
 4. 장면별 검색어·배분(중복 없음) · 시대 배경 사진 채우기
 5. 흑백 판별 · 컬러 복원(색이 살아나되 분홍빛으로 돌지 않음) · 16:9 액자(세로 사진 안 자름)
 6. 무료 AI 컬러화(DeOldify 공개 Space) — SSE 파싱 · 실패하면 조용히 톤 복원
 7. 화면: 2줄 챕터 카드('동궁과 월지' / '지금의 안압지') · 우하단 사진 출처 크레딧
 8. 영상: 흑백 → 컬러로 살아나는 전환(eq saturation + eval=frame)
 9. 설명란 '■ 사진 출처' — 저작자·라이선스·촬영 연도
10. 그림 엔진 'photo' 가 목록·비용·설정·실행 경로에 모두 연결됨

    python -m unittest tests.test_v237 -v
"""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import archive_photos as ap      # noqa: E402
from engine import cost as cost_mod          # noqa: E402
from engine import images as img_mod         # noqa: E402
from engine import places as places_mod      # noqa: E402
from engine import restore as restore_mod    # noqa: E402
from engine import subtitle as sub_mod       # noqa: E402
from engine import util as util_mod          # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import video as video_mod        # noqa: E402

spec = importlib.util.spec_from_file_location("srv_v237", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


def _meta(**kw):
    return {k: {"value": v} for k, v in kw.items()}


def _page(title, w=1600, h=900, mime="image/jpeg", lic="CC BY-SA 4.0", artist="홍길동",
          date_original="", date="", categories="", desc="", width=None, height=None):
    return {"title": title, "imageinfo": [{
        "mime": mime, "width": width or w, "height": height or h,
        "thumburl": "https://upload.wikimedia.org/x/1600px-%s" % title.replace(" ", "_"),
        "descriptionurl": "https://commons.wikimedia.org/wiki/" + title.replace(" ", "_"),
        "extmetadata": _meta(LicenseShortName=lic, Artist=artist, DateTimeOriginal=date_original,
                             DateTime=date, Categories=categories, ImageDescription=desc)}]}


# ------------------------------------------------------------------ 1. 라이선스 관문
class LicenseTest(unittest.TestCase):
    def test_allows_free_licenses_for_monetized_video(self):
        for lic in ("Public domain", "PD-Art (PD-old-70)", "CC0", "CC BY 4.0",
                    "CC BY-SA 4.0", "KOGl Type 1", "No restrictions"):
            self.assertTrue(ap.license_ok(lic), lic)

    def test_rejects_noncommercial_and_noderiv(self):
        for lic in ("CC BY-NC 4.0", "CC BY-ND 4.0", "All rights reserved", "Fair use",
                    "Copyrighted free use?"[0:0] or "Non-free", ""):
            self.assertFalse(ap.license_ok(lic), lic)

    def test_age_license_recognised(self):
        self.assertTrue(ap.age_license("PD-Art (PD-old-70)"))
        self.assertTrue(ap.age_license("PD-South Korea"))
        self.assertFalse(ap.age_license("Public domain"))
        self.assertFalse(ap.age_license("CC BY 4.0"))


# ------------------------------------------------------------------ 2. 옛 사진 관문
class OldPhotoTest(unittest.TestCase):
    def test_year_from_title_first(self):
        self.assertEqual(ap.photo_year(title="File:1900s gyeongju.jpg"), 1900)
        self.assertEqual(ap.photo_year(title="File:1930 Cheomseongdae, Gyeongju.jpeg"), 1930)
        self.assertEqual(ap.photo_year(title="File:1953년 석굴암.jpg"), 1953)

    def test_year_ignores_building_years_in_categories(self):
        # 분류의 '1910 monuments and memorials' 는 사진 촬영 연도가 아니다
        self.assertEqual(ap.photo_year(title="Pagoda Dabotap, Buenos Aires 01.jpg",
                                       date_original="2021-09-18 18:43:47"), 2021)

    def test_year_needs_photographic_era(self):
        self.assertIsNone(ap.photo_year(title="Hanseong Sunbo 漢城旬報第一號"))

    def test_description_year_only_when_explicit(self):
        self.assertEqual(ap.photo_year(description="Photo taken in 1897"), 1897)
        self.assertEqual(ap.photo_year(description="(1904) A Korean bull cart"), 1904)
        self.assertIsNone(ap.photo_year(description="Rebuilt 1962 using stones from 751"))

    def test_modern_replica_is_not_old(self):
        rec = ap.item_record(_page("File:Pagoda Dabotap, Buenos Aires 01.jpg",
                                   lic="CC BY-SA 4.0", date_original="2021-09-18",
                                   categories="1910 monuments and memorials|Dabotap"))
        self.assertIsNotNone(rec)
        self.assertFalse(rec["old"])

    def test_genuine_old_photo_is_old(self):
        rec = ap.item_record(_page("File:1900s gyeongju.jpg", w=1000, h=700,
                                   lic="Public domain", date_original="2008-08-01"))
        self.assertTrue(rec["old"])
        self.assertEqual(rec["year"], 1900)

    def test_pd_old_scan_without_year_is_old(self):
        rec = ap.item_record(_page("File:Portrait of Gojong 01.jpg",
                                   lic="PD-Art (PD-old-70)", date_original="2011-10-26"))
        self.assertTrue(rec["old"])
        self.assertIsNone(rec["year"])          # 연도를 지어내지 않는다


# ------------------------------------------------------------------ 3. 사진이 아닌 것 제외
class KindFilterTest(unittest.TestCase):
    def test_rejects_non_photographs(self):
        for title, cats in (("File:Map of Joseon 1750.jpg", "Maps"),
                            ("File:Korean seal 1901.jpg", "Seals"),
                            ("File:1910년대 조선 신문.jpg", "Newspapers"),
                            ("File:Korean stamp 1902.jpg", "Stamps"),
                            ("File:Dabotap replica.jpg", "Replicas")):
            self.assertIsNone(ap.item_record(_page(title, lic="Public domain", categories=cats)),
                              title)

    def test_rejects_tiny_and_svg(self):
        self.assertIsNone(ap.item_record(_page("File:small.jpg", w=300, h=200,
                                               lic="Public domain")))
        self.assertIsNone(ap.item_record(_page("File:x.svg", mime="image/svg+xml",
                                               lic="Public domain")))

    def test_parse_search_keeps_only_usable_old_photos(self):
        data = {"query": {"pages": [
            _page("File:1900s seoul.jpg", lic="Public domain", date_original="1900"),
            _page("File:2021 seoul.jpg", lic="CC BY 4.0", date_original="2021-05-01"),
            _page("File:old but nc.jpg", lic="CC BY-NC 4.0", date_original="1900"),
        ]}}
        got = ap.parse_search(data, "seoul")
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["year"], 1900)
        self.assertEqual(got[0]["source"], "commons")


# ------------------------------------------------------------------ 4. 검색어·배분
class AssignTest(unittest.TestCase):
    def _rec(self, title, url, year=1910, w=1600):
        return {"title": title, "url": url, "year": year, "width": w, "height": 900,
                "old": True, "license": "Public domain", "credit": "작가", "page": "",
                "source": "commons", "query": ""}

    def test_scene_queries_prefer_english_then_korean(self):
        qs = ap.scene_queries({"keyword_en": "Bulguksa", "keyword_ko": "불국사"}, {})
        self.assertEqual(qs[:2], ["Bulguksa", "불국사"])

    def test_pick_per_scene_uses_each_photo_once(self):
        scenes = [{"keyword_en": "Bulguksa"}, {"keyword_en": "Seokguram"}]
        pools = {0: [self._rec("File:Bulguksa 1910.jpg", "u1")],
                 1: [self._rec("File:Bulguksa 1910.jpg", "u1"),
                     self._rec("File:Seokguram 1915.jpg", "u2")]}
        got = ap.pick_per_scene(scenes, pools)
        self.assertEqual(sorted(got), [0, 1])
        self.assertEqual(len({r["url"] for r in got.values()}), 2)
        self.assertEqual(got[1]["url"], "u2")       # 키워드가 맞는 사진을 고른다

    def test_fill_period_never_repeats(self):
        scenes = [{"keyword_en": "a"}, {"keyword_en": "b"}]
        picked = {0: self._rec("File:x.jpg", "u1")}
        pool = [self._rec("File:p1.jpg", "p1", 1904), self._rec("File:p2.jpg", "p2", 1905)]
        got = ap.fill_period(picked, scenes, pool, topic_keys=["seoul"])
        self.assertEqual(sorted(got), [0, 1])
        self.assertEqual(len({r["url"] for r in got.values()}), 2)

    def test_period_pool_only_for_modern_episodes(self):
        silla = [{"text": "751년 불국사를 세웠다."}]
        modern = [{"text": "1910년 경복궁 앞에서"}]
        self.assertFalse(ap.period_ok(silla))
        self.assertTrue(ap.period_ok(modern))
        self.assertEqual(ap.episode_years(modern), (1910, 1910))

    def test_credit_artist_html_is_unescaped(self):
        rec = ap.item_record(_page("File:1900s seoul.jpg", lic="Public domain",
                                   date_original="1900", artist="&lt;COLLIER'S WEEKLY&gt;"))
        self.assertEqual(rec["credit"], "<COLLIER'S WEEKLY>")

    def test_credit_line(self):
        self.assertEqual(ap.credit_line({"license": "CC BY-SA 4.0", "year": 1915}),
                         "1915년 사진 · 사진 출처 · CC BY-SA")
        self.assertEqual(ap.credit_line({"license": "Public domain"}),
                         "사진 출처 · 퍼블릭 도메인")


# ------------------------------------------------------------------ 5. 복원·컬러 복원
def _make_gray(path, w=1000, h=700):
    """구조가 있는 흑백 시험 사진(하늘·건물·사람 느낌)."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (150, 150, 150))
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w, int(h * 0.35)], fill=(205, 205, 205))       # 하늘
    d.rectangle([int(w * 0.2), int(h * 0.3), int(w * 0.8), h], fill=(70, 70, 70))
    for i in range(12):
        d.rectangle([int(w * 0.22) + i * 20, int(h * 0.4), int(w * 0.22) + i * 20 + 10,
                     int(h * 0.55)], fill=(200, 200, 200))
    im.save(path, "JPEG", quality=92)
    return path


class RestoreTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_mono_detection(self):
        from PIL import Image
        p = _make_gray(os.path.join(self.td, "g.jpg"))
        self.assertTrue(restore_mod.is_mono(restore_mod.open_photo(p)))
        c = Image.new("RGB", (200, 200), (30, 120, 200))
        c.save(os.path.join(self.td, "c.jpg"))
        self.assertFalse(restore_mod.is_mono(restore_mod.open_photo(os.path.join(self.td, "c.jpg"))))

    def test_tone_restore_adds_color_without_pink_cast(self):
        from PIL import Image
        import numpy as np
        p = _make_gray(os.path.join(self.td, "g.jpg"))
        im = restore_mod.open_photo(p)
        out = restore_mod.tone_restore(im)
        s0, s1 = restore_mod.saturation(im), restore_mod.saturation(out)
        self.assertGreater(s1, s0 + 0.01)          # 색이 살아난다
        self.assertLess(s1, 0.25)                  # 과하지 않다
        a = np.asarray(out, dtype=np.float32).reshape(-1, 3).mean(axis=0)
        self.assertLess(abs(float(a[0]) - float(a[2])), 18.0)   # 분홍·자주로 돌지 않는다

    def test_restore_photo_falls_back_to_tone(self):
        src = _make_gray(os.path.join(self.td, "old.jpg"))
        dest = os.path.join(self.td, "out.jpg")
        info = restore_mod.restore_photo(src, dest, log=lambda *_: None, ai=False)
        self.assertTrue(os.path.isfile(dest))
        self.assertFalse(info["colorized"])       # 컬러 복원이 안 됐으면 그렇게 말하지 않는다
        self.assertTrue(info.get("restored"))
        self.assertEqual(info["method"], "tone")
        from PIL import Image
        with Image.open(dest) as im:
            self.assertEqual(im.size, (restore_mod.TARGET_W, restore_mod.TARGET_H))

    def test_portrait_photo_is_not_cropped_away(self):
        from PIL import Image
        im = Image.new("RGB", (600, 1200), (240, 240, 240))
        for y in range(300, 900):
            for x in range(150, 450):
                im.putpixel((x, y), (20, 20, 20))
        out = restore_mod.fit_frame(im)
        self.assertEqual(out.size, (restore_mod.TARGET_W, restore_mod.TARGET_H))
        # 가운데(사진)는 진하고, 가장자리(흐린 배경)는 밝다 → 잘라내지 않고 얹었다
        mid = out.crop((900, 500, 1020, 620)).convert("L")
        edge = out.crop((0, 500, 120, 620)).convert("L")
        self.assertLess(sum(mid.getdata()) / (120 * 120), sum(edge.getdata()) / (120 * 120))

    def test_sse_result_parsing(self):
        raw = (b"event: generating\ndata: null\n\nevent: complete\n"
               b'data: [{"url": "https://x/y.webp", "path": "/tmp/y.webp"}]\n')
        got = restore_mod._sse_result(raw)
        self.assertEqual(got[0]["url"], "https://x/y.webp")
        self.assertIsNone(restore_mod._sse_result(b"event: error\ndata: null\n"))

    def test_ai_colorize_failure_is_quiet(self):
        src = _make_gray(os.path.join(self.td, "old.jpg"))
        orig = restore_mod._post_file
        calls = []

        def boom(*a, **k):
            calls.append(1)
            raise OSError("network down")

        restore_mod._post_file = boom
        try:
            logs = []
            self.assertIsNone(restore_mod.space_colorize(src, log=logs.append, timeout=5))
            self.assertTrue(logs)
        finally:
            restore_mod._post_file = orig


# ------------------------------------------------------------------ 6. 화면(카드·크레딧)
class CardTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_two_line_chapter_card(self):
        from PIL import Image
        p = os.path.join(self.td, "c.png")
        _p, pos = sub_mod.chapter_card("1910년 · 동궁과 월지", p, sub="지금의 안압지")
        with Image.open(p) as im:
            self.assertEqual(im.size, (sub_mod.CH_CARD_W, sub_mod.CH_CARD_H2))
        self.assertLess(pos["y"], 1080 - sub_mod.CH_CARD_H)      # 2줄은 더 위에서 시작
        self.assertLessEqual(pos["y"] + pos["h"], 1080)

    def test_one_line_card_unchanged(self):
        from PIL import Image
        p = os.path.join(self.td, "c2.png")
        _p, pos = sub_mod.chapter_card("남은 질문", p)
        with Image.open(p) as im:
            self.assertEqual(im.size, (sub_mod.CH_CARD_W, sub_mod.CH_CARD_H))

    def test_credit_card_bottom_right(self):
        from PIL import Image
        p = os.path.join(self.td, "cr.png")
        _p, pos = sub_mod.credit_card("사진 출처 · CC BY-SA 4.0", p)
        with Image.open(p) as im:
            self.assertEqual(im.size, (sub_mod.CREDIT_W, sub_mod.CREDIT_H))
            alphas = [px[3] for px in im.crop((sub_mod.CREDIT_W - 400, 0,
                                               sub_mod.CREDIT_W, 50)).getdata()]
        self.assertGreater(max(alphas or [0]), 60)
        self.assertGreater(pos["x"], 1920 // 2)
        self.assertGreater(pos["y"], 1080 // 2)
        self.assertLessEqual(pos["y"] + pos["h"], 1080)

    def test_render_credit_cards_span_the_scene(self):
        got = sub_mod.render_credit_cards([{"text": "사진 출처 · CC0", "scene": 2,
                                            "duration": 12.0}], self.td)
        self.assertEqual(sorted(got), [2])
        cue = got[2][0]
        self.assertTrue(os.path.isfile(cue["png"]))
        self.assertLessEqual(cue["end"], 12.0)
        self.assertGreater(cue["end"], 8.0)
        self.assertIn("x", cue)


# ------------------------------------------------------------------ 7. 영상 전환
class SweepTest(unittest.TestCase):
    def test_image_filter_has_saturation_sweep(self):
        f = video_mod._image_filter(0, 100, 4.0, video_mod.W, video_mod.H, video_mod.SW,
                                    video_mod.SH, video_mod.GRADE, sweep=1.8)
        self.assertIn("eq=saturation='min(1,t/1.80)':eval=frame", f)
        plain = video_mod._image_filter(0, 100, 4.0, video_mod.W, video_mod.H, video_mod.SW,
                                        video_mod.SH, video_mod.GRADE)
        self.assertNotIn("eval=frame", plain)

    def test_scene_graph_only_sweeps_marked_scenes(self):
        inputs = [("image", "a.jpg"), ("image", "b.jpg")]
        text, last, total = video_mod._scene_graph(inputs, [4.0, 4.0], [0, 1],
                                                   sweeps={1: 1.8})
        self.assertEqual(text.count("eval=frame"), 1)
        self.assertIn("v1", text)

    def test_render_main_passes_sweep_from_plan(self):
        src = io.open(os.path.join(ROOT, "engine", "video.py"), encoding="utf-8").read()
        self.assertIn('sc.get("sweep")', src)
        self.assertIn('sweeps=sweeps', src)
        srv_src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn('"sweep": float(scene_images[i].get("sweep") or 0)', srv_src)

    def test_real_ffmpeg_sweep_goes_gray_to_color(self):
        try:
            ffmpeg, _probe = video_mod.find_ffmpeg(log=lambda *_: None)
        except Exception:
            self.skipTest("ffmpeg 없음")
        td = tempfile.mkdtemp()
        try:
            from PIL import Image, ImageDraw
            im = Image.new("RGB", (640, 360), (40, 90, 190))
            dr = ImageDraw.Draw(im)
            dr.rectangle([0, 250, 640, 360], fill=(30, 160, 70))
            dr.ellipse([420, 60, 600, 200], fill=(220, 170, 40))
            im.save(os.path.join(td, "g.jpg"), quality=95)
            w, h = 320, 180
            filt = video_mod._image_filter(0, 50, 2.0, w, h, w, h, "null", sweep=1.5)
            cmd = [ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", "25",
                   "-i", "g.jpg", "-filter_complex", filt, "-map", "[v0]", "-t", "2.0",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "o.mp4"]
            subprocess.run(cmd, cwd=td, check=True)
            from PIL import Image
            vals = []
            for ts in ("0.10", "1.90"):
                raw = subprocess.run([ffmpeg, "-v", "error", "-ss", ts, "-i", "o.mp4",
                                      "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                      "-"], cwd=td, check=True, capture_output=True).stdout
                vals.append(restore_mod.saturation(Image.frombytes("RGB", (w, h), raw))
                            if len(raw) >= w * h * 3 else 0.0)
            self.assertGreater(vals[1], vals[0])       # 뒤쪽이 더 짙은 색
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 8. 지명·설명란·설정
class PlacesTest(unittest.TestCase):
    def test_old_place_to_modern_name(self):
        self.assertEqual(places_mod.modern_name("1910년 · 동궁과 월지"), "지금의 안압지")
        self.assertEqual(places_mod.modern_name("서라벌의 아침"), "지금의 경주")
        self.assertEqual(places_mod.modern_name("남은 질문"), "")
        self.assertEqual(places_mod.modern_name("경복궁"), "")


class ServerWiringTest(unittest.TestCase):
    def test_description_has_photo_credits_with_year(self):
        meta = {"description": "설명", "hashtags": ["#역사"]}
        credits = [{"file": "1900s gyeongju.jpg", "artist": "작가", "license": "Public domain",
                    "page": "https://commons.wikimedia.org/wiki/File:x", "year": 1900,
                    "colorized": True}]
        desc = srv._description_text(meta, [], {"pages": []}, credits)
        self.assertIn("■ 사진 출처", desc)
        self.assertIn("1900년", desc)
        self.assertIn("Public domain", desc)
        self.assertIn("Wikimedia Commons", desc)
        self.assertIn("컬러 복원", desc)

    def test_chapters_carry_modern_place_note(self):
        plan = {"scenes": [{"heading": "동궁과 월지"},
                           {"heading": "두 번째 장면"}, {"heading": "세 번째 장면"}]}
        scenes = [{"text": "동궁과 월지에서"}] * 3
        scene_plan = [{"duration": 12.0}] * 3
        ch = srv._chapters(scene_plan, plan, scenes)
        self.assertEqual(ch[0]["sub"], "지금의 안압지")

    def test_credit_cues_for_archive_scenes(self):
        td = tempfile.mkdtemp()
        try:
            images = [{"path": "a", "source": "archive", "license": "CC BY-SA 4.0", "year": 1915},
                      {"path": "b", "source": "ai"}]
            got = srv._credit_cues(images, [{"duration": 12.0}, {"duration": 10.0}], td,
                                   log=lambda *_: None)
            self.assertEqual(sorted(got), [0])
            cue = got[0][0]
            self.assertTrue(os.path.isfile(cue["png"]))
            self.assertGreater(cue["x"], 1920 // 2)
            self.assertIn("사진출처", cue["png"])
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_photo_engine_needs_no_key(self):
        self.assertTrue(srv._engine_ok({"imageEngine": "photo"}))
        self.assertEqual(srv._engine_error({"imageEngine": "photo"}), "")
        self.assertTrue(srv._engine_ok({"imageEngine": "free"}))

    def test_engine_is_wired_through_model_tables(self):
        self.assertIn("photo", img_mod.IMAGE_MODELS)
        self.assertIn("photo", util_mod.ENGINES)
        est = cost_mod.estimate(5, "photo")
        self.assertEqual(est["total"], cost_mod.estimate(5, "free")["total"])
        self.assertEqual(est["parts"][0]["won"], 0)

    def test_settings_default_colorize_ai(self):
        self.assertTrue(util_mod.DEFAULT_SETTINGS["colorizeAI"])

    def test_ui_offers_photo_style_without_new_button(self):
        html = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        self.assertIn("고사진 타임슬립", html)
        self.assertIn("['photo',", html)
        self.assertIn("imageEngine", html)
        # 버튼을 늘리지 않는다 — 그림 엔진은 기존 라디오 목록 그대로
        self.assertNotIn("onclick=\"setPhoto", html)


# ------------------------------------------------------------------ 9. 그림 준비 경로
class BuildPlanPhotoTest(unittest.TestCase):
    def test_photo_engine_builds_archive_records_then_fills_ai(self):
        td = tempfile.mkdtemp()
        scenes = [{"keyword_en": "A", "heading": "h1", "text": "t1"},
                  {"keyword_en": "B", "heading": "h2", "text": "t2"}]
        logs = []
        orig_collect, orig_dl, orig_ai = (ap.collect, ap.download, img_mod._free_ai_images)
        saved = os.path.join(td, "raw.jpg")
        _make_gray(saved)

        def fake_collect(scenes_, data, log=None, progress=None, should_stop=None, **kw):
            return {0: {"title": "File:old 1900.jpg", "url": "https://x/1.jpg", "license": "CC0",
                        "credit": "작가", "page": "https://commons/1", "year": 1900,
                        "source": "commons"}}

        def fake_dl(rec, dest, log=None, timeout=90):
            shutil.copy(saved, dest)
            return dest

        def fake_ai(scenes_, data, img_dir, log=print, progress=None, should_stop=None,
                    indices=None, **kw):
            out = {}
            for k, i in enumerate(indices or []):
                p = os.path.join(img_dir, "scene_%03d.jpg" % (i + 1))
                # v2.3.15 — 장면마다 다른 그림이어야 중복 가드에 걸리지 않는다
                from PIL import Image, ImageDraw
                im = Image.new("RGB", (1000, 700), (40 + 50 * k, 120, 190))
                d = ImageDraw.Draw(im)
                d.ellipse([100 + 120 * k, 80, 500 + 120 * k, 480], fill=(230, 170, 40))
                d.rectangle([600, 400, 950, 690], fill=(60, 90, 60))
                im.save(p, "JPEG", quality=92)
                out[i] = {"path": p, "credit": "", "license": "", "title": "ai",
                          "page": "", "source": "ai"}
            return out

        orig_restore = restore_mod.restore_photo

        def fake_restore(src, dest, w=1920, h=1080, log=None, sat=None, ai=None):
            shutil.copy(src, dest)
            return {"path": dest, "colorized": True, "method": "ai", "sat_before": 0.0,
                    "sat_after": 0.2, "width": 1920, "height": 1080}

        ap.collect, ap.download, img_mod._free_ai_images = fake_collect, fake_dl, fake_ai
        restore_mod.restore_photo = fake_restore
        try:
            got = img_mod.build_image_plan(scenes, {"title": "t"}, td, log=logs.append,
                                           settings={"imageEngine": "photo", "colorizeAI": True})
        finally:
            ap.collect, ap.download, img_mod._free_ai_images = orig_collect, orig_dl, orig_ai
            restore_mod.restore_photo = orig_restore
        self.assertEqual(len(got), 2)
        self.assertEqual(got[0]["source"], "archive")
        self.assertEqual(got[0]["year"], 1900)
        self.assertTrue(got[0]["colorized"])
        self.assertGreater(got[0]["sweep"], 0)          # 흑백 → 컬러 전환
        self.assertEqual(got[0]["method"], "ai")
        self.assertEqual(got[1]["source"], "ai")
        self.assertEqual(got[1]["sweep"], 0)
        meta = util_mod.read_json(os.path.join(td, "images", "출처.json"), [])
        self.assertEqual(meta[0]["year"], 1900)
        self.assertTrue(meta[0]["colorized"])
        self.assertTrue(any("옛 사진" in m for m in logs))

    def test_reuse_images_keeps_archive_meta(self):
        td = tempfile.mkdtemp()
        try:
            d = os.path.join(td, "images")
            os.makedirs(d)
            _make_gray(os.path.join(d, "scene_001.jpg"))
            util_mod.write_json(os.path.join(d, "출처.json"),
                                [{"file": "File:x.jpg", "source": "archive", "year": 1915,
                                  "colorized": True, "method": "ai", "sweep": 1.8}])
            got = srv._reuse_images(td, 1)
            self.assertEqual(got[0]["source"], "archive")
            self.assertEqual(got[0]["year"], 1915)
            self.assertTrue(got[0]["colorized"])
            self.assertEqual(got[0]["sweep"], 1.8)
        finally:
            shutil.rmtree(td, ignore_errors=True)


class VersionTest(unittest.TestCase):
    def test_version_is_237(self):
        # 현재 버전의 정확한 값은 그 판의 시험 파일(tests/test_v238_jaldeutse_mapping.py)이 확인한다.
        nums = tuple(int(x) for x in version_mod.VERSION.split(".")[:3])
        self.assertGreaterEqual(nums, (2, 3, 7))


if __name__ == "__main__":
    unittest.main()
