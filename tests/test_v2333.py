# -*- coding: utf-8 -*-
"""v2.3.33 — 쇼츠 안전 구역 · 동작 키워드 사진 매칭 · 첫째/둘째 장면 분리 · 첫 화면 밝기.

성재님 2026-12-22 실제 폰 캡처 확인 후 수리
 ① 쇼츠 9:16(720×1280): 하단 자막이 유튜브 쇼츠 하단 UI와 겹침 · 좌상단 배지가 ← 화살표와 겹침
    → 배지 y>=0.095H(120px) · 제목 y=0.14H~0.24H · 자막 박스 하단<=0.675H(864px) · 가로 0.08W~0.84W
 ② "그리고 의자 스쿼드 와 해당사진이 들어가면좋을듯" · "첫째.둘째. ..해당사진"
    → 핵심 동작 전용 검색어(의자 스쿼트·허벅지·물 마시기·산책·기상) · 빵·버터 같은 음식 사진 차단
    → 첫째/둘째/셋째 / 첫 번째·두 번째 / 1.·2. / 1단계·2단계 항목을 별도 장면(컷)으로 분리 + 각기 다른 사진
 ③ "첫화면이 어두워" → 검은 화면 페이드인 없음 · 첫 장면은 후보 중 가장 밝은 자연광 사진 · 첫 프레임 밝기/채도 보정

    python -m unittest tests.test_v2333 -v
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import health as health_mod       # noqa: E402
from engine import multicut                   # noqa: E402
from engine import shorts as shorts_mod       # noqa: E402
from engine import updater as updater_mod     # noqa: E402
from engine import version as version_mod     # noqa: E402
from engine import video as video_mod         # noqa: E402


def _mean_luma(im):
    from PIL import ImageStat
    return ImageStat.Stat(im.convert("L")).mean[0]


def _solid(path, luma, w=1280, h=720):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=95)
    return path


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2333_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전
class VersionTest(Base):
    def test_version_is_2333(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 33))
        import json
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])


# ---------------------------------------------------------------- ② 쇼츠 안전 구역
class ShortsSafeZoneTest(Base):
    def _frame(self, title="매일 1만 보 걸어도\n허벅지 힘 빠지는 이유",
               subtitle="방법을 확인해 보세요.", name="f.png"):
        p = os.path.join(self.td, name)
        return shorts_mod.make_health_frame(p, title=title, subtitle=subtitle, badge="알고보면"), p

    def test_safe_zone_pixels_720x1280(self):
        from PIL import Image
        info, p = self._frame()
        self.assertTrue(os.path.isfile(p))
        im = Image.open(p).convert("RGBA")
        self.assertEqual(im.size, (720, 1280))
        self.assertTrue(info.get("full"))
        self.assertEqual(tuple(info.get("media")), (0, 0, 720, 1280))
        # ① 배지 — 좌상단 ← 화살표 아래 (y >= 120px)
        bx0, by0, bx1, by1 = info["badge"]
        self.assertGreaterEqual(by0, 120, "배지는 ← 화살표를 피해 y>=120px")
        self.assertGreater(im.getpixel((bx0 + 20, (by0 + by1) // 2))[3], 200, "배지가 실제로 그려짐")
        # ② 후킹 제목 — y = 0.14H ~ 0.24H (179 ~ 307px), 안전 가로 범위 안
        self.assertTrue(info["titleBoxes"])
        top = min(b[1] for b in info["titleBoxes"])
        bottom = max(b[3] for b in info["titleBoxes"])
        self.assertGreaterEqual(top, int(1280 * 0.14), "제목 박스는 y=0.14H 아래에서 시작")
        self.assertLessEqual(bottom, int(1280 * 0.24) + 1, "제목 박스는 y=0.24H 안에")
        for b in info["titleBoxes"]:
            self.assertGreaterEqual(b[0], int(round(720 * 0.08)))
            self.assertLessEqual(b[2], int(round(720 * 0.84)) + 1)
        # ③ 하단 자막 — 박스 하단 <= 870px, 우측 여백 16% (right <= 610px)
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertLessEqual(sy1, 870, "자막 박스 하단 <= 870px")
        self.assertLessEqual(sy1, int(1280 * 0.675) + 1)
        self.assertLessEqual(sx1, 610, "자막 우측 여백 >= 16% (right <= 610px)")
        self.assertGreaterEqual(sx0, 57, "자막 왼쪽 여백 >= 8%")
        # v2.3.77 — 유튜브 쇼츠 하단 UI(화면 위 65%부터) 위로 자막을 올렸다: 0.51H(653) 아래끝 · 중상단(40%) 아래
        self.assertLessEqual(sy1, int(1280 * 0.62) + 1, "v2.3.77 쇼츠 UI 안전선(62%) 위")
        self.assertGreater(sy0, int(1280 * 0.40), "자막이 화면 중상단으로 올라가지 않음")
        self.assertGreater(im.getpixel(((sx0 + sx1) // 2, (sy0 + sy1) // 2))[3], 200, "자막 박스가 실제로 그려짐")
        # 안전 구역 밖(하단 20%·우측 끝)은 완전 투명
        for x, y in ((10, 10), (700, 1100), (660, 820), (360, 1180), (360, 1000)):
            self.assertEqual(im.getpixel((x, y))[3], 0, "안전 구역 밖 %s,%s 는 비어야 한다" % (x, y))

    def test_long_subtitle_two_lines_stays_in_safe_zone(self):
        from PIL import Image
        long_sub = "허벅지 근육이 계속 빠지는 이유는 아침에 벌떡 일어나기 때문입니다. 오늘부터 3분만 따라 해 보세요."
        info, p = self._frame(title="아침에 벌떡 일어나면 40~70대는 위험합니다", subtitle=long_sub,
                              name="f_long.png")
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertLessEqual(sy1, 870)
        self.assertLessEqual(sx1, 610)
        self.assertGreaterEqual(sx0, 57)
        self.assertLessEqual(sy0, sy1)
        im = Image.open(p).convert("RGBA")
        # 자막 박스 아래쪽(890px 이하)은 비어 있다
        bottom_band = im.crop((0, 880, 720, 1280))
        self.assertEqual(sum(px[3] for px in bottom_band.getdata()), 0)

    def test_main_16x9_layout_untouched_and_card_style_kept(self):
        from PIL import Image
        # 16:9 본편 자막은 기존 하단 위치 그대로 (SUB_MARGIN_B = 24)
        self.assertEqual(health_mod.SUB_MARGIN_B, 24)
        path, box = health_mod.render_subtitle_png("본편 자막입니다", os.path.join(self.td, "s.png"))
        self.assertGreater(box["y"], int(1080 * 0.8), "16:9 본편 자막은 기존 하단 그대로")
        # 역사 카드형 쇼츠(흰 카드 1080×1920)는 그대로 유지
        cf = shorts_mod.make_card_frame(os.path.join(self.td, "card.png"), title="테스트", caption="대사")
        self.assertEqual(tuple(cf.get("size")), (1080, 1920))
        self.assertFalse(cf.get("full"))

    def test_server_health_shorts_use_safe_frame_and_first_boost(self):
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("shorts_mod.make_health_frame(", src)
        self.assertIn("first_boost=bool(health_on)", src)
        self.assertIn("video_mod.HEALTH_GRADE", src)

    def test_full_frame_short_composes_1080x1920_and_first_frame_is_bright(self):
        from engine import util as util_mod
        ffmpeg, _ = util_mod.find_ffmpeg()
        if not ffmpeg:
            self.skipTest("ffmpeg 없음")
        src = os.path.join(self.td, "src.mp4")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=0xAAAAAA:size=1280x720:rate=25:duration=4",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=4",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", src], check=True)
        info, fp = self._frame(title="아침에 벌떡 일어나면\n40~70대는 위험합니다", name="hf.png")
        out = os.path.join(self.td, "short.mp4")
        video_mod.make_card_shorts(src, out, ffmpeg, 0.0, 3.0, frame=info)
        self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 10000)
        probe = subprocess.run([ffmpeg, "-i", out], capture_output=True, text=True).stderr
        self.assertIn("1080x1920", probe)
        shot = os.path.join(self.td, "f0.png")
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", "0.0", "-i", out,
                        "-frames:v", "1", shot], check=True)
        from PIL import Image
        im = Image.open(shot).convert("RGB")
        self.assertEqual(im.size, (1080, 1920))
        self.assertGreaterEqual(_mean_luma(im), 140.0, "쇼츠 첫 프레임이 밝아야 한다 (검은 페이드인 없음)")
        # 배지(좌상단 y>=120px 기준을 1080×1920 으로 환산) 자리에 프레임이 실제로 얹혔다
        bx0, by0, bx1, by1 = info["badge"]
        sc = 1080 / 720.0
        # 배지 칩 안쪽(점·글씨·테두리 바깥의 크림 화이트 바탕)을 본다
        px = im.getpixel((int((bx0 + 20) * sc), int((by0 + 8) * sc)))
        self.assertTrue(min(px) > 180, "배지 칩(크림 화이트)이 얹혀야 한다: %s" % (px,))


# ---------------------------------------------------------------- ③ 동작 키워드 사진 매칭
class PhotoMatchingTest(Base):
    def test_action_keyword_queries(self):
        cases = {
            "의자 스쿼트를 30초 동안 합니다.": "senior chair squat exercise",
            "허벅지 근육이 계속 빠집니다.": "senior leg exercise",
            "아침에 벌떡 일어나면 위험합니다.": "morning wake up bed senior",
            "물을 한 잔 천천히 마십니다.": "drinking water glass morning",
            "저녁 산책을 30분 합니다.": "senior walking park",
        }
        for text, want in cases.items():
            ag = health_mod.action_queries(text)
            self.assertIn(want, ag, text)
            qs = health_mod.queries_for_cut(text)
            self.assertIn(want, qs[0], "전용 검색어가 맨 앞에 와야 한다: %s → %s" % (text, qs[0]))

    def test_bread_butter_filtered_on_exercise_query(self):
        recs = [
            {"url": "https://x/bread.jpg", "title": "fresh bread and butter on breakfast table",
             "tags": "bread butter breakfast toast", "width": 1280, "height": 720},
            {"url": "https://x/squat.jpg", "title": "senior chair squat exercise bright home",
             "tags": "chair squat exercise senior", "width": 1280, "height": 720},
        ]
        ranked = health_mod._rank_photos(recs, "senior chair squat exercise")
        urls = [r["url"] for r in ranked]
        self.assertEqual(urls, ["https://x/squat.jpg"], "운동 검색어에 빵·버터 사진은 거른다")
        self.assertFalse(health_mod._photo_ok(recs[0], "senior chair squat exercise"))
        self.assertTrue(health_mod._photo_ok(recs[1], "senior chair squat exercise"))

    def test_normalize_slide_prefers_action_query(self):
        sl = health_mod.normalize_slide(
            {"type": "photo", "big": "30초", "title": "의자 스쿼트 자세",
             "sub": "허벅지 힘이 살아납니다", "query": "healthy breakfast table bread"},
            i=0, keyword="허벅지", preset="squat")
        self.assertEqual(sl["query"], "senior chair squat exercise")
        self.assertIn("senior chair squat exercise", sl.get("_queries") or [])

    def test_find_cut_photo_first_picks_brightest_and_skips_dark_words(self):
        pdir = os.path.join(self.td, "photos")
        os.makedirs(pdir)
        luma_map = {"https://f/a.jpg": 130, "https://f/b.jpg": 170, "https://f/c.jpg": 195}
        cands = [
            {"url": "https://f/dark_words.jpg", "title": "backlit silhouette theme",
             "tags": "silhouette dark room", "width": 1280, "height": 720},
            {"url": "https://f/a.jpg", "title": "chair squat exercise", "tags": "chair squat",
             "width": 1280, "height": 720},
            {"url": "https://f/b.jpg", "title": "senior chair squat exercise bright",
             "tags": "chair squat exercise", "width": 1280, "height": 720},
            {"url": "https://f/c.jpg", "title": "senior chair squat exercise sunny",
             "tags": "chair squat exercise", "width": 1280, "height": 720},
        ]

        def searcher(q, s, limit=12, page=1):
            return [dict(c) for c in cands]

        old_dl = health_mod.download_photo

        def fake_dl(u, dest):
            _solid(dest, luma_map[u])
            return dest
        health_mod.download_photo = fake_dl
        try:
            rec = health_mod._find_cut_photo(
                ["senior chair squat exercise bright natural light"], {}, set(), pdir, "001_01",
                {}, searcher, best_bright=True)
        finally:
            health_mod.download_photo = old_dl
        self.assertTrue(rec, "가장 밝은 후보를 골라야 한다")
        self.assertEqual(rec["url"], "https://f/c.jpg")
        self.assertGreaterEqual(rec.get("brightness") or 0, 190)


# ---------------------------------------------------------------- ④ 첫째·둘째 장면 분리
class EnumerationSceneTest(Base):
    def test_split_enumeration_variants(self):
        t1 = "첫째, 의자 스쿼트를 30초 합니다. 둘째, 물을 한 잔 마십니다. 셋째, 산책을 합니다."
        items = multicut.split_enumeration(t1)
        self.assertEqual([it["label"] for it in items], ["첫째", "둘째", "셋째"])
        t2 = "첫 번째는 의자 스쿼트이고 두 번째는 물 마시기입니다."
        self.assertEqual([it["label"] for it in multicut.split_enumeration(t2)], ["첫 번째", "두 번째"])
        t3 = "1. 의자 스쿼트를 합니다. 2. 물을 마십니다."
        self.assertEqual([it["label"] for it in multicut.split_enumeration(t3)], ["1.", "2."])
        t4 = "1단계로 의자 스쿼트를 하고 2단계로 물을 마십니다."
        self.assertEqual([it["label"] for it in multicut.split_enumeration(t4)], ["1단계", "2단계"])

    def test_enum_items_get_distinct_dedicated_queries(self):
        t = ("첫째, 의자 스쿼트를 30초 동안 합니다. 둘째, 물을 한 잔 천천히 마십니다. "
             "셋째, 아침에 침대에서 천천히 일어납니다.")
        items = multicut.split_enumeration(t)
        firsts = []
        for it in items:
            qs = health_mod.queries_for_cut(it["raw"], [], "walk", strict_action=True)
            self.assertTrue(qs, it["label"])
            firsts.append(qs[0].split(" bright")[0])
        self.assertEqual(firsts, ["senior chair squat exercise", "drinking water glass morning",
                                  "morning wake up bed senior"])
        self.assertEqual(len(set(firsts)), 3, "항목마다 전용 검색어가 달라야 한다")

    def test_scene_cuts_split_enum_items(self):
        t = ("첫째, 의자 스쿼트를 30초 동안 합니다. 둘째, 물을 한 잔 천천히 마십니다. "
             "셋째, 아침에 침대에서 천천히 일어납니다.")
        segs = multicut.scene_cuts({"text": t, "duration": 12.0}, 12.0, gap=0.8)
        self.assertEqual(len(segs), 3, segs)
        self.assertEqual([multicut.enum_label(s["text"]) for s in segs], ["첫째", "둘째", "셋째"])
        self.assertAlmostEqual(sum(s["seg"] for s in segs), 12.8, places=1)

    def test_expand_cuts_enum_dedicated_photos_and_bright_first(self):
        from PIL import Image
        tmp = os.path.join(self.td, "job")
        os.makedirs(os.path.join(tmp, "photos"))
        os.makedirs(os.path.join(tmp, "images"))

        lum = {"https://f/chair_dark.jpg": 130, "https://f/chair_bright.jpg": 185,
               "https://f/water.jpg": 200, "https://f/bed.jpg": 190}
        groups = {
            "chair": [{"url": "https://f/chair_dark.jpg", "title": "chair squat exercise",
                       "tags": "chair squat", "width": 1280, "height": 720, "source": "pixabay"},
                      {"url": "https://f/chair_bright.jpg", "title": "senior chair squat exercise bright",
                       "tags": "chair squat exercise", "width": 1280, "height": 720, "source": "pixabay"}],
            "water": [{"url": "https://f/water.jpg", "title": "drinking water glass morning",
                       "tags": "water glass morning", "width": 1280, "height": 720, "source": "pixabay"}],
            "bed": [{"url": "https://f/bed.jpg", "title": "morning wake up bed senior",
                     "tags": "wake up bed senior", "width": 1280, "height": 720, "source": "pixabay"}],
        }
        seen = []

        def searcher(q, s, limit=12, page=1):
            seen.append(q)
            ql = q.lower()
            if "chair squat" in ql:
                return [dict(c) for c in groups["chair"]]
            if "water" in ql:
                return [dict(c) for c in groups["water"]]
            if "wake up" in ql or "morning wake" in ql:
                return [dict(c) for c in groups["bed"]]
            return []

        old_dl = health_mod.download_photo

        def fake_dl(u, dest):
            Image.new("RGB", (1280, 720), (lum[u],) * 3).save(dest, "JPEG", quality=95)
            return dest
        health_mod.download_photo = fake_dl
        try:
            slide = {"type": "checklist", "title": "아침 3분 루틴",
                     "items": ["의자 스쿼트", "물 마시기", "천천히 일어나기"], "theme": "ivory"}
            board = {"preset": "squat", "slides": [slide]}
            text = ("첫째, 의자 스쿼트를 30초 동안 합니다. 둘째, 물을 한 잔 천천히 마십니다. "
                    "셋째, 아침에 침대에서 천천히 일어납니다.")
            scene = {"heading": "아침 3분 루틴", "slide": slide}
            nar = {"text": text, "duration": 12.0,
                   "sentences": [{"start": 0, "end": 4, "text": "첫째, 의자 스쿼트를 30초 동안 합니다."},
                                 {"start": 4, "end": 8, "text": "둘째, 물을 한 잔 천천히 마십니다."},
                                 {"start": 8, "end": 12, "text": "셋째, 아침에 침대에서 천천히 일어납니다."}]}
            plan = [{"duration": 13.0, "image": "", "cues": []}]
            imgs = [{"path": os.path.join(tmp, "none.png")}]
            cut_images, cut_plan, info = health_mod.expand_cuts(
                board, [scene], [nar], plan, imgs, tmp, log=lambda *a, **k: None,
                searcher=searcher, videos=False)
        finally:
            health_mod.download_photo = old_dl
        self.assertEqual(len(cut_plan), 3, "첫째·둘째·셋째가 각각 별도 장면(컷)으로")
        labels = [ci.get("title") for ci in cut_images]
        self.assertEqual(labels, ["첫째", "둘째", "셋째"])
        self.assertEqual([ci.get("part") for ci in cut_images], [0, 1, 2])
        credits = list(info.get("credits") or [])
        self.assertEqual(len(credits), 3, credits)
        self.assertIn("senior chair squat exercise bright", credits[0], "첫 컷은 가장 밝은 사진")
        self.assertIn("drinking water glass morning", credits[1])
        self.assertIn("morning wake up bed senior", credits[2])
        self.assertEqual(len(set(credits)), 3, "항목마다 다른 사진 — 재사용 금지")
        first_queries = {}
        for q in seen:
            for key in ("chair squat", "drinking water", "wake up"):
                if key in q.lower() and key not in first_queries:
                    first_queries[key] = q.lower()
        self.assertEqual(len(first_queries), 3, seen)
        self.assertTrue(any(c.get("kind") == "photo" for c in cut_images))


# ---------------------------------------------------------------- ⑤ 첫 화면 밝기
class FirstFrameBrightnessTest(Base):
    def test_photo_canvas_first_boost(self):
        from PIL import Image
        p = _solid(os.path.join(self.td, "g.jpg"), 120)
        regular = health_mod.photo_canvas(p, 1920, 1080, first=False)
        first = health_mod.photo_canvas(p, 1920, 1080, first=True)
        self.assertGreater(_mean_luma(first), _mean_luma(regular) + 8,
                           "첫 프레임은 더 밝게 보정")
        self.assertGreaterEqual(_mean_luma(first), 125.0, "첫 프레임 평균 휘도 기준")

    def test_draw_slide_first_scene_is_bright(self):
        p = _solid(os.path.join(self.td, "g2.jpg"), 120)
        sl = {"type": "photo", "big": "3분", "title": "아침 스쿼트 루틴",
              "sub": "의자 스쿼트 30초", "photo": p,
              "photo_source": "pixabay", "photo_title": "t", "photo_creator": "c",
              "photo_license": "cc0", "query": "senior chair squat exercise"}
        im0 = health_mod.draw_slide(sl, idx=0, total=5, w=1280, h=720)
        im2 = health_mod.draw_slide(sl, idx=2, total=5, w=1280, h=720)
        self.assertGreater(_mean_luma(im0), _mean_luma(im2), "첫 장면(idx=0)은 밝게")
        self.assertGreaterEqual(_mean_luma(im0), 118.0, "첫 장면 평균 휘도 기준")
        # 비교적 어두운 사진도 첫 화면에서는 +0.08·×1.10 보정
        self.assertGreaterEqual(health_mod.FIRST_FRAME_BRIGHT, 1.15)
        self.assertGreaterEqual(health_mod.FIRST_FRAME_SATURATION, 1.10)

    def test_resolve_photos_first_slide_picks_brightest(self):
        from PIL import Image
        folder = os.path.join(self.td, "job2")
        os.makedirs(folder)
        luma_map = {"https://f/dim.jpg": 110, "https://f/bright.jpg": 165, "https://f/dark.jpg": 90}
        recs = [
            {"url": "https://f/dim.jpg", "title": "morning wake up bed senior",
             "tags": "wake up bed", "width": 1280, "height": 720, "source": "pixabay"},
            {"url": "https://f/dark.jpg", "title": "walking park dark",
             "tags": "walking park", "width": 1280, "height": 720, "source": "pixabay"},
            {"url": "https://f/bright.jpg", "title": "morning wake up bed senior sunny white",
             "tags": "wake up bed senior", "width": 1280, "height": 720, "source": "pixabay"},
        ]
        board = {"preset": "walk", "slides": [
            {"type": "hook", "big": "1만 보", "title": "아침에 벌떡 일어나면 위험합니다",
             "sub": "허벅지 힘 빠지는 이유", "query": "morning wake up bed senior"},
            {"type": "photo", "big": "30일", "title": "산책 루틴", "sub": "매일 30분",
             "query": "senior walking park"},
        ]}

        def searcher(q, s, limit=12, page=1):
            return [dict(c) for c in recs]

        old_dl = health_mod.download_photo

        def fake_dl(u, dest):
            Image.new("RGB", (1280, 720), (luma_map[u],) * 3).save(dest, "JPEG", quality=95)
            return dest
        health_mod.download_photo = fake_dl
        try:
            health_mod.resolve_photos(board, folder, settings={},
                                      log=lambda *a, **k: None, searcher=searcher)
        finally:
            health_mod.download_photo = old_dl
        first = board["slides"][0]
        self.assertTrue(first.get("photo"))
        self.assertEqual(first.get("photo_url"), "https://f/bright.jpg",
                         "첫 장면은 후보 중 가장 밝은 자연광 사진")
        from PIL import Image as I
        self.assertGreaterEqual(_mean_luma(I.open(first["photo"])), 150.0, "첫 장면 사진 휘도 >= 150")

    def test_first_scene_boost_and_no_fade_in_from_black(self):
        text, _last, _total = video_mod._scene_graph(
            [("image", "a.jpg"), ("image", "b.jpg")], [3.0, 3.0], [0, 1],
            grade=video_mod.HEALTH_GRADE, motion=False, first_boost=True)
        self.assertEqual(text.count(video_mod.FIRST_FRAME_BOOST), 1, "보정은 첫 장면에 한 번만")
        self.assertIn(video_mod.FIRST_FRAME_BOOST, text.split(";")[0], "첫 장면 필터에 밝기 보정")
        self.assertNotIn("fade=t=in", text, "검은 화면 페이드인 금지")
        self.assertIn("brightness=0.08", video_mod.FIRST_FRAME_BOOST)
        self.assertIn("saturation=1.10", video_mod.FIRST_FRAME_BOOST)


if __name__ == "__main__":
    unittest.main()
