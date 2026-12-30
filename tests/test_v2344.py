# -*- coding: utf-8 -*-
"""v2.3.44 — 🛠 영상공장 화질·자막겹침·사진매칭 수리 + 편 간 실사 사진 중복 방지.

    python -m unittest tests.test_v2344 -v

성재님 4편 실물 검수(https://youtu.be/p00zen-haek)에서 나온 4가지 결함 + 추가 지시.

 ① 3중 텍스트 겹침 — 실사 배경 위 가운데 노란 강조 글자(키워드 오버레이) 기본 OFF,
    하단 자막 1개 레이어(1~2줄), 배지 축소·번호 알약 배경
 ② 장면 전환 겹침 — 건강창고는 크로스페이드 없는 하드 컷(xfade=0 → ffmpeg concat)
 ③ 대사↔사진 불일치 — 식습관·금융·생활 핵심 어휘 영문 매핑(TOPIC_KO_EN),
    스포츠·자전거·스킨케어·인물 클로즈업 태그 감점/제외, 첫 컷도 대사 일치 우선
 ④ 화질·썸네일 잘림 — 고해상도 URL(fullHD/large)만, 1280×720 이상, LANCZOS + 약한 선명화,
    분할 썸네일 안전 여백·텍스트 박스·줄바꿈, 건강창고 썸네일은 글자 없는 원본 사진
 ⑤ (추가 지시) 편 간 실사 사진 중복 방지 — used_media.json(id·url) 기록, 다음 편 검색에서 제외,
    편 안에서도 중복 금지, updater·build_release·.gitignore 보호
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

from engine import health as health_mod      # noqa: E402
from engine import pixabay as pb             # noqa: E402
from engine import shorts as shorts_mod      # noqa: E402
from engine import thumbnail as thumb_mod    # noqa: E402
from engine import used_media as um          # noqa: E402
from engine import util as util_mod          # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import video as video_mod        # noqa: E402


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _solid(path, luma=190, w=1280, h=720):
    from PIL import Image
    Image.new("RGB", (w, h), (int(luma), int(luma), int(luma))).save(path, "JPEG", quality=95)
    return path


def _photo(color=(150, 170, 190), w=1280, h=720, name="p.jpg"):
    from PIL import Image
    td = tempfile.mkdtemp(prefix="hm2344p_")
    p = os.path.join(td, name)
    Image.new("RGB", (w, h), color).save(p, "JPEG", quality=95)
    return p


def _scene_job(td, text="찌개 국물에 나트륨이 많습니다. 소금과 햄도 조심하세요.", dur=8.0, tail=0.8,
               slide=None):
    """1장면 · 2문장 → 2컷 이상 나오는 최소 건강창고 작업."""
    sl = slide or {"type": "photo", "big": "나트륨", "title": "찌개 국물",
                   "sub": "소금", "query": "korean stew soup", "theme": "ivory"}
    board = {"preset": "squat", "slides": [sl]}
    scenes = [{"heading": "나트륨", "text": text, "slide": sl}]
    sents = []
    for k, part in enumerate(text.split(". ")):
        if not part.endswith("."):
            part += "."
        sents.append({"text": part, "start": round(k * (dur / 2.0), 3),
                      "end": round((k + 1) * (dur / 2.0), 3)})
    narr = [{"text": text, "duration": dur, "sentences": sents}]
    sp = [{"image": "", "duration": round(dur + tail, 3), "cues": []}]
    stills = health_mod.build_stills(board, 1, td, log=lambda *_: None, photos=False)
    sp[0]["image"] = stills[0]["path"]
    return board, scenes, narr, sp, stills


# ------------------------------------------------------------------ ① 텍스트 오버레이 단순화
class TextOverlayTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2344t_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _yellow_pixels(self, im, box=(110, 300, 1810, 860)):
        c = im.crop(box).convert("RGB")
        return sum(1 for r, g, b in c.getdata() if r > 200 and g > 170 and b < 130)

    def test_center_photo_text_is_off_by_default_and_opt_in(self):
        ph = _photo()
        sl = {"type": "photo", "big": "신장 부담", "title": "찌개 국물·나트륨",
              "sub": "하루 권장 기준 2,000mg", "photo": ph, "theme": "dark"}
        self.assertIs(health_mod.PHOTO_TEXT_DEFAULT, False)
        im_off = health_mod.draw_slide(sl, 0, 5)
        im_on = health_mod.draw_slide(sl, 0, 5, photo_text=True)
        self.assertEqual(im_off.size, (1920, 1080))
        self.assertLess(self._yellow_pixels(im_off), 100)       # 가운데 노란 글자 없음
        self.assertGreater(self._yellow_pixels(im_on), 3000)    # photo_text=True 면 그대로 나옴

    def test_draw_photo_text_respects_flag_directly(self):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (1920, 1080), (120, 130, 140))
        before = im.tobytes()
        d = ImageDraw.Draw(im)
        health_mod._draw_photo_text(d, {"type": "photo", "big": "신장 부담",
                                        "title": "찌개 국물"}, (110, 196, 1810, 852),
                                    health_mod.THEMES["dark"], photo=True)
        self.assertEqual(im.tobytes(), before)                   # 기본은 아무것도 안 그린다

    def test_photo_still_has_no_text_layer_at_bottom_or_center(self):
        ph = _photo((150, 170, 190))
        sl = {"type": "photo", "big": "신장 부담", "title": "찌개 국물·나트륨",
              "sub": "하루 권장 기준 2,000mg", "photo": ph, "theme": "dark",
              "photo_source": "pixabay", "photo_title": "stew", "photo_creator": "a",
              "photo_license": "Pixabay License"}
        im = health_mod.draw_slide(sl, 0, 224).convert("RGB")
        bottom = im.crop((0, int(1080 * 0.80), 1920, 1080))
        bright = sum(1 for r, g, b in bottom.getdata() if r > 235 and g > 235 and b > 220)
        self.assertEqual(bright, 0, "하단 자막 박스와 겹칠 꼬리 안내문·사진 출처 줄이 없어야 한다")

    def test_subtitle_is_single_box_within_two_lines(self):
        from PIL import Image
        long_text = ("찌개 국물과 가공육, 소시지, 햄까지 매일 먹으면 하루 권장 기준 "
                     "나트륨 2,000mg을 훌쩍 넘기게 됩니다.")
        p, pos = health_mod.render_subtitle_png(long_text, os.path.join(self.td, "s.png"))
        with Image.open(p) as im:
            self.assertEqual(im.mode, "RGBA")
            # 글자 크기 56 기준 한 줄 ≈ 70px + 여백 → 2줄이면 300px 안쪽
            self.assertLessEqual(im.height, 300, "자막은 1~2줄 이내")
        self.assertLessEqual(pos["y"] + pos["h"], 1080)
        self.assertGreater(pos["y"], 700)

    def test_badges_compact_with_dark_index_pill(self):
        ph = _photo((150, 170, 190))
        sl = {"type": "photo", "big": "x", "title": "t", "photo": ph}
        im = health_mod.draw_slide(sl, 4, 224).convert("RGB")
        # 우상단 배지 번호 뒤 어두운 알약 배경(10,16,26)
        reg = im.crop((1300, 28, 1910, 68))
        dark = sum(1 for r, g, b in reg.getdata() if (r, g, b) == (10, 16, 26))
        self.assertGreater(dark, 80, "번호 배지는 어두운 알약 배경 위에")
        # 좌상단 칩은 크림 화이트 유지
        tag = im.crop((110, 30, 380, 76))
        cream = sum(1 for r, g, b in tag.getdata() if min(r, g, b) > 225)
        self.assertGreater(cream, 200)


# ------------------------------------------------------------------ ② 장면 전환 겹침 제거(하드 컷)
class HardCutTest(unittest.TestCase):
    def test_xfade_chain_zero_builds_concat(self):
        lines, last, total = video_mod._xfade_chain(3, [2.0, 3.0, 2.5], xfade=0.0)
        text = "".join(lines)
        self.assertIn("concat=n=3", text)
        self.assertNotIn("xfade", text)
        self.assertEqual(last, "x2")
        self.assertAlmostEqual(total, 7.5, places=3)
        # 기존 크로스페이드(0.8)는 그대로
        lines2, last2, total2 = video_mod._xfade_chain(2, [2.0, 2.0], xfade=0.8)
        self.assertIn("xfade=transition=fade", "".join(lines2))
        self.assertAlmostEqual(total2, 3.2, places=3)

    def test_scene_graph_hard_cut_and_no_tail_crossfade(self):
        text, last, total = video_mod._scene_graph(
            [("image", "a.jpg"), ("image", "b.jpg")], [3.0, 3.0], [0, 1],
            grade="null", motion=False, xfade=0.0)
        self.assertNotIn("xfade", text)
        self.assertIn("concat=n=2", text)
        self.assertAlmostEqual(total, 6.0, places=3)
        self.assertIsNone(video_mod._tail_crossfade(2.0, 3.0, xfade=0.0))
        self.assertEqual(health_mod.XFADE_CUT, 0.0)

    def test_server_passes_health_hard_cut_and_chapter_timing(self):
        src = _read("서버.py")
        self.assertIn("xfade_v = float(health_mod.XFADE_CUT) if health_on else float(video_mod.XFADE)", src)
        self.assertIn("tail = video_mod.scene_tail(gap, xfade_v)", src)
        self.assertIn("xfade=xfade_v", src)
        # 챕터·광고 지점·쇼츠 시각도 같은 전환 길이를 쓴다
        ch = health_mod.chapter_markers([{"duration": 3.0}, {"duration": 2.0}],
                                        [{"heading": "A"}, {"heading": "B"}])
        self.assertEqual([c["t"] for c in ch], [0, 3])
        plan = [{"duration": 3.0}, {"duration": 2.0}]
        self.assertEqual(shorts_mod.scene_offsets(plan, xfade=0.0), [0.0, 3.0])
        self.assertEqual(shorts_mod.scene_offsets(plan)[1], 2.2)   # 기본 0.8 크로스페이드 유지

    def test_expand_cuts_with_zero_xfade_preserves_scene_timeline(self):
        td = tempfile.mkdtemp(prefix="hm2344x_")
        try:
            board, scenes, narr, sp, stills = _scene_job(td)

            def searcher(q, s, limit=12, page=1):
                tags = "korean stew soup bowl salt"
                out = []
                for k in range(6):
                    h = "%s_%d_%d" % (re.sub(r"[^a-z]", "", q.lower())[:8], page, k)
                    out.append({"id": "id_" + h, "url": "https://pixabay.test/%s.jpg" % h,
                                "title": tags, "tags": tags, "creator": "P", "license": "Pixabay License",
                                "source": "pixabay", "page": "https://pixabay.test/%s" % h,
                                "width": 1280, "height": 720})
                return out

            with mock.patch.object(health_mod, "download_photo",
                                   side_effect=lambda u, dest: _solid(dest, 190)):
                cuts, plan, info = health_mod.expand_cuts(
                    board, scenes, narr, sp, stills, td, gap=0.8, xfade=0.0,
                    log=lambda *_: None, searcher=searcher, videos=False)
            self.assertGreaterEqual(len(cuts), 2)
            self.assertAlmostEqual(sum(c["seg"] for c in cuts), sp[0]["duration"], places=2)
            for it in plan:
                self.assertAlmostEqual(it["duration"], it["seg"], places=3)   # 컷 길이 = seg (겹침 0)
            for c in cuts:
                for cue in (c.get("cues") or []):
                    self.assertLessEqual(cue.get("end") or 0, float(c.get("duration") or 0) + 0.05)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ ③ 대사↔사진 매칭
class PhotoMatchTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2344m_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_topic_vocabulary_maps_listed_words(self):
        cases = [("나트륨", "salt"), ("소금", "salt"), ("찌개", "stew"), ("국물", "soup"),
                 ("반찬", "side"), ("절임", "pickle"), ("가공육", "processed"), ("햄", "ham"),
                 ("소시지", "sausage"), ("커피", "coffee"), ("탄산", "soda"), ("물", "water"),
                 ("신장", "kidney"), ("혈관", "blood"), ("단백질", "protein"),
                 ("오메가3", "omega"), ("크릴오일", "krill"), ("연금", "pension"),
                 ("세금", "tax"), ("건보료", "insurance"), ("통장", "bankbook"),
                 ("영수증", "receipt")]
        for word, expect in cases:
            qs = health_mod.topic_queries("오늘은 %s 이야기를 합니다" % word, limit=2)
            self.assertTrue(qs, word)
            self.assertTrue(any(expect in q for q in qs), (word, qs))

    def test_korean_one_char_keys_ignore_compound_words(self):
        self.assertFalse(health_mod._ko_has("국물이 짜요", "물"))
        self.assertTrue(health_mod._ko_has("물을 한 잔 마십니다", "물"))
        terms = health_mod.sentence_terms("찌개 국물이 짜요")
        self.assertNotIn("water bottle", terms)

    def test_sodium_sentence_queries_are_topic_first_without_exercise_suffix(self):
        qs = health_mod.queries_for_cut("찌개 국물·하루 권장 기준 나트륨 2,000mg", [], "squat")
        first = qs[0].lower()
        self.assertTrue(any(w in first for w in ("stew", "soup", "salt", "sodium")), qs[:3])
        self.assertNotIn("exercise", first)
        self.assertNotIn("workout", first)
        for q in qs[:3]:
            self.assertNotIn("exercise", q.lower(), qs[:5])
        # 운동 문장은 여전히 동작 검색어 + exercise 를 쓴다
        qs2 = health_mod.queries_for_cut("의자 짚고 뒤꿈치 운동을 합니다", [], "squat")
        self.assertIn("chair", qs2[0].lower())

    def test_topic_penalty_excludes_sports_and_skincare(self):
        cyclist = {"tags": "cycling road bike human sports adult man helmet speed race competition",
                   "title": "cyclist on road bike", "description": ""}
        skin = {"tags": "skincare cosmetic face smile woman beauty", "title": "skincare"}
        face = {"tags": "portrait face smile man", "title": "smiling man"}
        self.assertGreaterEqual(health_mod._topic_penalty(cyclist, "salt sodium"), 3)
        self.assertGreaterEqual(health_mod._topic_penalty(skin, "salt sodium"), 3)
        self.assertGreaterEqual(health_mod._topic_penalty(face, "salt sodium"), 2)
        # 운동 검색어에서는 스포츠 태그를 허용한다
        self.assertEqual(health_mod._topic_penalty(
            {"tags": "cycling sport helmet"}, "senior walking park"), 0)

    def test_relevance_and_ranking_reject_cyclist_for_stew_sentence(self):
        cyclist = {"url": "https://f/cyc.jpg", "title": "cyclist road bike",
                   "tags": "cycling road bike bicycle helmet sport race water", "width": 1280, "height": 720}
        soup = {"url": "https://f/soup.jpg", "title": "korean stew soup",
                "tags": "korean stew soup bowl salt", "width": 1280, "height": 720}
        text = "찌개 국물·하루 권장 기준 나트륨 2,000mg"
        self.assertLess(health_mod._subtitle_relevance("korean stew soup salt sodium", cyclist, text),
                        health_mod.SUBTITLE_MATCH_MIN)
        self.assertGreaterEqual(health_mod._subtitle_relevance("korean stew soup salt", soup, text),
                                health_mod.SUBTITLE_MATCH_MIN)
        ranked = health_mod._rank_photos([cyclist, soup], "korean stew soup salt")
        self.assertEqual(ranked[0]["url"], "https://f/soup.jpg")
        self.assertTrue(all("cycling" not in r["tags"] for r in ranked))

    def test_find_cut_photo_first_cut_prefers_matching_over_bright_mismatch(self):
        pdir = os.path.join(self.td, "photos")
        os.makedirs(pdir)
        cands = [
            {"id": "cyc1", "url": "https://f/cyc.jpg", "title": "cyclist road bike",
             "tags": "cycling road bike bicycle helmet sport race", "width": 1280, "height": 720},
            {"id": "face1", "url": "https://f/face.jpg", "title": "smiling man portrait",
             "tags": "portrait face smile man", "width": 1280, "height": 720},
            {"id": "soup1", "url": "https://f/soup.jpg", "title": "korean stew soup",
             "tags": "korean stew soup bowl salt", "width": 1280, "height": 720},
        ]
        luma = {"https://f/cyc.jpg": 210, "https://f/face.jpg": 215, "https://f/soup.jpg": 150}

        def searcher(q, s, limit=12, page=1):
            return [dict(c) for c in cands]

        def dl(u, dest):
            _solid(dest, luma[u])
            return dest

        q = "korean stew soup salt"
        rec = health_mod._find_cut_photo(
            [q], {}, set(), pdir, "001_01", {}, searcher, downloader=dl, best_bright=True,
            match_query=q, match_text="찌개 국물·하루 권장 기준 나트륨 2,000mg")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["id"], "soup1")
        self.assertTrue(rec["match_ok"])

    def test_find_cut_photo_regular_cut_skips_cyclist(self):
        pdir = os.path.join(self.td, "photos2")
        os.makedirs(pdir)
        cands = [
            {"id": "cyc1", "url": "https://f/cyc.jpg", "title": "cyclist road bike",
             "tags": "cycling road bike bicycle helmet sport race", "width": 1280, "height": 720},
            {"id": "soup1", "url": "https://f/soup.jpg", "title": "korean stew soup",
             "tags": "korean stew soup bowl salt", "width": 1280, "height": 720},
        ]

        def searcher(q, s, limit=12, page=1):
            return [dict(c) for c in cands]

        def dl(u, dest):
            _solid(dest, 190)
            return dest

        q = "korean stew soup salt"
        rec = health_mod._find_cut_photo([q], {}, set(), pdir, "002_01", {}, searcher,
                                         downloader=dl, match_query=q,
                                         match_text="찌개 국물·하루 권장 기준 나트륨 2,000mg")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["id"], "soup1")


# ------------------------------------------------------------------ ④ 화질·썸네일
class QualityTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2344q_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_photo_ok_rejects_lowres_urls_and_tiny_sizes(self):
        ok = {"url": "https://cdn.pixabay.com/photo/x_1280.jpg", "title": "soup bowl",
              "tags": "soup", "width": 1280, "height": 720}
        self.assertTrue(health_mod._photo_ok(ok))
        self.assertFalse(health_mod._photo_ok(dict(ok, url="https://cdn.pixabay.com/photo/x_640.jpg")))
        self.assertFalse(health_mod._photo_ok(dict(ok, url="https://cdn.pixabay.com/photo/x_340.jpg")))
        self.assertFalse(health_mod._photo_ok(dict(ok, width=960, height=540)))

    def test_pixabay_records_prefer_fullhd_then_large_and_never_webformat(self):
        payload = {"hits": [
            {"id": 1, "tags": "soup stew", "isAiGenerated": False,
             "imageWidth": 4000, "imageHeight": 3000, "user": "u", "pageURL": "p1",
             "webformatURL": "https://pixabay.com/get/a_640.jpg",
             "largeImageURL": "https://pixabay.com/get/a_1280.jpg",
             "fullHDURL": "https://pixabay.com/get/a_1920.jpg",
             "imageURL": "https://pixabay.com/get/a.jpg"},
            {"id": 2, "tags": "soup", "isAiGenerated": False,
             "imageWidth": 3000, "imageHeight": 2000, "user": "u", "pageURL": "p2",
             "webformatURL": "https://pixabay.com/get/b_640.jpg",
             "largeImageURL": "https://pixabay.com/get/b_1280.jpg"},
            {"id": 3, "tags": "soup", "isAiGenerated": False,
             "imageWidth": 3000, "imageHeight": 2000, "user": "u", "pageURL": "p3",
             "webformatURL": "https://pixabay.com/get/c_640.jpg"},
        ]}
        recs = pb._photo_records(payload, "soup")
        self.assertEqual(len(recs), 2)                       # webformat 뿐인 3번은 버린다
        by_id = {r["id"]: r for r in recs}
        self.assertTrue(by_id[1]["url"].endswith("a_1920.jpg"))
        self.assertTrue(by_id[2]["url"].endswith("b_1280.jpg"))

    def test_download_rejects_lowres_bytes(self):
        import io
        from PIL import Image

        def _bytes(w, h):
            buf = io.BytesIO()
            Image.new("RGB", (w, h), (200, 180, 120)).save(buf, "JPEG", quality=85)
            return buf.getvalue()

        with self.assertRaises(RuntimeError):
            pb.download_photo("https://pixabay.com/get/x_1280.jpg",
                              os.path.join(self.td, "small.jpg"),
                              getter=lambda url, headers=None, timeout=18: _bytes(960, 540))
        dst = os.path.join(self.td, "ok.jpg")
        pb.download_photo("https://pixabay.com/get/x_1280.jpg", dst,
                          getter=lambda url, headers=None, timeout=18: _bytes(1280, 720))
        self.assertTrue(os.path.isfile(dst))

    def test_photo_canvas_sharpens_upscaled_photo(self):
        from PIL import Image, ImageFilter, ImageStat
        src = os.path.join(self.td, "chk.jpg")
        im = Image.new("RGB", (1280, 720), (130, 140, 150))
        px = im.load()
        for y in range(0, 720, 8):
            for x in range(0, 1280, 8):
                if ((x // 8) + (y // 8)) % 2 == 0:
                    for dy in range(8):
                        for dx in range(8):
                            px[x + dx, y + dy] = (110, 120, 130)
        im.save(src, "JPEG", quality=95)
        out = health_mod.photo_canvas(src, 1920, 1080)
        plain = Image.open(src).convert("RGB").resize((1920, 1080), Image.LANCZOS)

        def _edge(img):
            g = img.crop((1500, 40, 1900, 400)).convert("L")
            return ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).stddev[0]

        self.assertGreater(_edge(out), _edge(plain))
        self.assertEqual(len(health_mod.PHOTO_SHARPEN), 3)

    def test_documentary_split_safe_keeps_text_inside_left_panel(self):
        from PIL import Image
        ph = _photo((20, 30, 60), 1280, 720, "bg.jpg")
        long_lines = ["신장 혈관 망치는 식습관 다섯 가지와 숨은 나트륨"]
        out = os.path.join(self.td, "thumb.png")
        thumb_mod.make_thumbnail(ph, out, long_lines, default_text="아무 제목",
                                 tag="알고보면 TV · 13분", subject="신장 · 혈관 건강 식습관",
                                 safe=True)
        with Image.open(out) as im:
            rgb = im.convert("RGB")
            w = rgb.width
            edge_x = int(w * 0.41)
            region = rgb.crop((edge_x, 0, w, rgb.height))
            bright = sum(1 for r, g, b in region.getdata() if r > 170 and g > 150)
        self.assertEqual(bright, 0, "safe 썸네일 글자가 사진 경계를 넘지 않는다")

    def test_wrap_title_line_splits_long_line(self):
        from PIL import Image, ImageDraw, ImageFont
        fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        f = ImageFont.truetype(fp, 80)
        lines = thumb_mod._wrap_title_line(d, "신장 혈관 망치는 식습관 다섯 가지와 숨은 나트륨", f, 420, 6)
        self.assertGreaterEqual(len(lines), 2)

    def test_server_uses_raw_photo_and_safe_thumbnail_for_health(self):
        src = _read("서버.py")
        for token in ("photo_path", "safe=bool(health_on or _senior_story)", "원본 실사 사진으로 고름"):  # v2.3.77 senior 안전 썸네일
            self.assertIn(token, src, token)
        self.assertIn("used_media_mod.remember", src)


# ------------------------------------------------------------------ ⑤ 편 간 실사 사진 중복 방지
class UsedMediaTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2344u_")
        self.upath = os.path.join(self.td, "used_media.json")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_remember_and_used_sets_channel_scoped(self):
        n = um.remember([{"id": 123, "url": "https://cdn.pixabay.com/photo/a_1280.jpg",
                          "source": "pixabay"}],
                        channel="algobomyeon", episode="ep1", path=self.upath)
        self.assertEqual(n, 1)
        ids, urls = um.used_sets("algobomyeon", self.upath)
        self.assertIn("123", ids)
        self.assertIn("https://cdn.pixabay.com/photo/a_1280.jpg", urls)
        # 다른 채널은 자기 기록만 본다
        ids2, urls2 = um.used_sets("moneycheck", self.upath)
        self.assertNotIn("123", ids2)
        self.assertNotIn("https://cdn.pixabay.com/photo/a_1280.jpg", urls2)
        # 전체 공용 기록('')은 모든 채널이 본다
        um.remember([{"url": "https://x/shared.jpg"}], channel="", path=self.upath)
        self.assertIn("https://x/shared.jpg", um.used_sets("moneycheck", self.upath)[1])
        # 또 기억해도 늘지 않는다
        self.assertEqual(um.remember([{"id": 123, "url": "https://cdn.pixabay.com/photo/a_1280.jpg"}],
                                     channel="algobomyeon", path=self.upath), 0)

    def test_url_normalized_for_query_and_case(self):
        um.remember([{"url": "https://CDN.Pixabay.com/photo/x.jpg?foo=1"}], path=self.upath)
        _, urls = um.used_sets("", self.upath)
        self.assertIn("https://cdn.pixabay.com/photo/x.jpg", urls)

    def test_next_episode_expand_cuts_skips_used_and_within_episode_unique(self):
        td = tempfile.mkdtemp(prefix="hm2344u2_")
        try:
            cands = []
            for k in range(1, 7):
                cands.append({"id": "s%d" % k, "url": "https://pixabay.test/s%d.jpg" % k,
                              "title": "korean stew soup", "tags": "korean stew soup bowl salt",
                              "creator": "P", "license": "Pixabay License", "source": "pixabay",
                              "page": "https://pixabay.test/s%d" % k, "width": 1280, "height": 720})

            def searcher(q, s, limit=12, page=1):
                return [dict(c) for c in cands]

            def run_episode(ep):
                sub = os.path.join(td, ep)
                os.makedirs(sub, exist_ok=True)
                board, scenes, narr, sp, stills = _scene_job(sub)
                skip_ids, skip_urls = um.used_sets("algobomyeon", self.upath)
                with mock.patch.object(health_mod, "download_photo",
                                       side_effect=lambda u, dest: _solid(dest, 190)):
                    cuts, plan, info = health_mod.expand_cuts(
                        board, scenes, narr, sp, stills, sub, gap=0.8, xfade=0.0,
                        log=lambda *_: None, searcher=searcher, videos=False,
                        skip_ids=skip_ids, skip_urls=skip_urls)
                urls = [c.get("asset_url") for c in cuts if c.get("asset_url")]
                self.assertGreaterEqual(len(urls), 2)
                self.assertEqual(len(urls), len(set(urls)), "같은 편 안에서 같은 사진 반복 금지")
                added = um.remember([c for c in cuts if c.get("photo_asset_id")],
                                    channel="algobomyeon", episode=ep, path=self.upath)
                self.assertGreaterEqual(added, 2)
                return urls

            ep1 = run_episode("ep1")
            ep2 = run_episode("ep2")
            self.assertFalse(set(ep1) & set(ep2), "다음 편은 이전 편 사진을 다시 쓰지 않는다")
            self.assertTrue(all(u.startswith("https://pixabay.test/s") for u in ep1 + ep2))
            self.assertEqual(len(set(ep1) | set(ep2)), len(ep1) + len(ep2))
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_resolve_photos_skips_used_urls(self):
        folder = os.path.join(self.td, "job")
        os.makedirs(folder)
        recs = [
            {"id": "a1", "url": "https://pixabay.test/a1.jpg", "title": "korean stew soup",
             "tags": "korean stew soup bowl salt", "width": 1280, "height": 720, "source": "pixabay"},
            {"id": "a2", "url": "https://pixabay.test/a2.jpg", "title": "korean stew soup",
             "tags": "korean stew soup bowl salt", "width": 1280, "height": 720, "source": "pixabay"},
        ]

        def searcher(q, s, limit=12, page=1):
            return [dict(c) for c in recs]

        board = {"preset": "squat", "slides": [
            {"type": "photo", "big": "나트륨", "title": "찌개 국물", "sub": "소금",
             "query": "korean stew soup"}]}
        um.remember([recs[0]], channel="algobomyeon", path=self.upath)
        skip_ids, skip_urls = um.used_sets("algobomyeon", self.upath)
        with mock.patch.object(health_mod, "download_photo",
                               side_effect=lambda u, dest: _solid(dest, 190)):
            health_mod.resolve_photos(board, folder, settings={}, log=lambda *a: None,
                                      searcher=searcher, skip_ids=skip_ids, skip_urls=skip_urls)
        self.assertEqual(board["slides"][0].get("photo_url"), "https://pixabay.test/a2.jpg")

    def test_used_media_file_is_protected_everywhere(self):
        self.assertEqual(um.FILENAME, "used_media.json")
        self.assertIn("used_media.json", _read(".gitignore"))
        self.assertIn("used_media.json", _read("build_release.py"))
        self.assertIn("used_media.json", _read(os.path.join("engine", "updater.py")))

    def test_server_wires_used_media_defaults_and_photo_text(self):
        src = _read("서버.py")
        for token in ("used_media_mod.used_sets", "used_media_mod.remember",
                      "skip_ids=um_skip_ids", "skip_urls=um_skip_urls",
                      "photo_text=health_photo_text", 'healthPhotoText'):
            self.assertIn(token, src, token)
        self.assertIs(util_mod.DEFAULT_SETTINGS.get("healthPhotoText"), False)


class VersionTest(unittest.TestCase):
    def test_version_is_at_least_2344(self):
        from engine import updater as _upd
        self.assertGreaterEqual(_upd.parse_version(version_mod.VERSION), (2, 3, 44))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), version_mod.VERSION)


if __name__ == "__main__":
    unittest.main()
