# -*- coding: utf-8 -*-
"""v2.3.46 — 🛠 썸네일 우하단 재생시간 배지 안전 여백 + 비운동 주제 운동·헬스장 사진 차단.

    python -m unittest tests.test_v2346 -v

성재님 2026-12-26 실물 검수:
 · `알고보면 TV` 5편(`n103J4ZkuWA`, 12:51) 썸네일 둘째 줄 끝글자(`비교`)가
   유튜브 앱 우하단 재생시간 배지(`12:51`)에 가려짐.
 · 같은 편 본편 콘택트시트에 팔굽혀펴기·덤벨 등 운동/헬스장 사진이 섞여 들어감.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import health as health_mod        # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import updater as updater_mod      # noqa: E402
from engine import version as version_mod      # noqa: E402

# 유튜브 앱 우하단 재생시간 배지 영역 (1280×720 기준 · 0.78W=998.4≈1000 · 0.76H=547.2≈550)
ZONE = (1000, 550, 1280, 720)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _bg(color=(255, 255, 255), w=1280, h=720):
    from PIL import Image
    td = tempfile.mkdtemp(prefix="hm2346b_")
    p = os.path.join(td, "bg.jpg")
    Image.new("RGB", (w, h), color).save(p, "JPEG", quality=95)
    return p


def _solid_jpeg(path, color=(200, 200, 200), w=960, h=540):
    from PIL import Image
    Image.new("RGB", (w, h), color).save(path, "JPEG", quality=95)
    return path


def _zone_text_pixels(path, zone=ZONE):
    """배지 영역 안의 글자 픽셀 수 — 노랑·흰색·검은 외곽선(밝은 배경에서)."""
    from PIL import Image
    with Image.open(path) as im:
        rgb = im.convert("RGB").crop(zone)
    out = 0
    for r, g, b in rgb.getdata():
        if (r > 235 and g > 235 and b > 235) or (r > 200 and g > 160 and b < 120) \
                or (r < 60 and g < 60 and b < 60):
            out += 1
    return out


def _count_yellow(path):
    from PIL import Image
    with Image.open(path) as im:
        rgb = im.convert("RGB")
    return sum(1 for r, g, b in rgb.getdata() if r > 200 and g > 170 and b < 130)


# ------------------------------------------------------------------ ① 썸네일 재생시간 배지 안전 여백
class ReplayBadgeSafeZoneTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2346t_")
        self.bg = _bg()
        self.bg_dir = os.path.dirname(self.bg)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)
        shutil.rmtree(self.bg_dir, ignore_errors=True)

    def _render(self, lines, badge, name):
        out = os.path.join(self.td, name)
        lo = {}
        thumb_mod.make_thumbnail(self.bg, out, lines, badge=badge, full=True, safe=True,
                                 layout_out=lo)
        return out, lo

    def test_constants_keep_title_left_of_badge(self):
        self.assertAlmostEqual(thumb_mod.REPLAY_SAFE_X, 0.76)
        self.assertEqual(thumb_mod.REPLAY_BADGE_ZONE, (0.78, 0.76))
        self.assertLessEqual(int(round(1280 * thumb_mod.REPLAY_SAFE_X)), ZONE[0] - 20)
        self.assertLessEqual(int(round(720 * thumb_mod.REPLAY_BADGE_ZONE[1])), ZONE[1] + 5)

    def test_samples_avoid_badge_zone_both_titles(self):
        cases = [
            ("s1.png", ["오메가3 vs 크릴오일", "흡수율·가격·부작용 비교"], "머니체크 TV"),
            ("s2.png", ["2026년 국민연금 3.6% 인상 총정리", "국민연금·기초연금 수령액 비교"], "머니체크 TV"),
        ]
        for fn, lines, badge in cases:
            out, lo = self._render(lines, badge, fn)
            rects = lo.get("rects") or []
            self.assertEqual(len(rects), 2, fn)
            bz = lo.get("badge_zone") or (0, 0, 0, 0)
            self.assertLessEqual(bz[0], ZONE[0])     # 0.78W=998 <= 1000
            self.assertLessEqual(bz[1], ZONE[1])     # 0.76H=547 <= 550
            self.assertEqual(bz[2:], (1280, 720))
            for (x0, y0, x1, y1) in rects:
                self.assertGreaterEqual(x0, int(round(1280 * thumb_mod.SAFE_X)), fn)
                self.assertLessEqual(x1, lo["right_limit"], fn)       # 0.76*W(973) 이내
                self.assertLessEqual(x1, ZONE[0], fn)                 # 배지 영역 x=1000 미만
                self.assertFalse(x1 > ZONE[0] and y1 > ZONE[1], (fn, x0, y0, x1, y1))
            self.assertFalse(thumb_mod.rects_hit_replay_badge(rects), fn)
            self.assertEqual(_zone_text_pixels(out), 0, "배지 영역에 글자 픽셀 0건: " + fn)
            self.assertGreater(_count_yellow(out), 800, "제목 글자가 보이긴 해야 한다: " + fn)

    def test_long_title_auto_shrinks_or_wraps_within_limit(self):
        from PIL import Image, ImageDraw
        fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        max_w = 973 - int(round(1280 * thumb_mod.SAFE_X))
        f, stroke, fit, hs, hts, gap = thumb_mod._photo_title_fit(
            d, fp, ["신장 혈관 망치는 식습관 다섯 가지와 숨은 나트륨"], max_w, 300, 720)
        self.assertLessEqual(len(fit), 2)
        self.assertGreaterEqual(f.size, 30)
        for bb in hs:
            self.assertLessEqual(bb[2] - bb[0], max_w)

    def test_unbroken_long_title_is_ellipsized_within_limit(self):
        out, lo = self._render(["가나다라마바사아자차카타파하" * 6], "머니체크 TV", "long.png")
        max_w = lo["right_limit"] - int(round(1280 * thumb_mod.SAFE_X))
        self.assertLessEqual(len(lo["lines"]), 2)
        for t, rect in zip(lo["lines"], lo["rects"]):
            self.assertLessEqual(rect[2] - rect[0], max_w, t)
            self.assertLessEqual(rect[2], lo["right_limit"])
        self.assertFalse(thumb_mod.rects_hit_replay_badge(lo["rects"]))
        self.assertEqual(_zone_text_pixels(out), 0)

    def test_photo_title_rects_detect_badge_overlap(self):
        self.assertTrue(thumb_mod.rects_hit_replay_badge([(900, 500, 1100, 600)]))
        self.assertFalse(thumb_mod.rects_hit_replay_badge([(100, 500, 973, 690)]))
        self.assertFalse(thumb_mod.rects_hit_replay_badge([(900, 500, 1100, 540)]))  # y<550 이면 무관


# ------------------------------------------------------------------ ② 비운동 주제 운동·헬스장 사진 차단
EXERCISE_RECS = [
    {"title": "man doing push ups", "tags": "pushup push-up workout gym fitness exercise man"},
    {"title": "dumbbell training", "tags": "dumbbell gym workout fitness"},
    {"title": "senior stretching", "tags": "stretching yoga exercise senior"},
    {"title": "러닝 운동", "tags": "운동 헬스장 덤벨"},
    {"title": "woman running", "tags": "running athlete bodybuilding weightlifting deadlift barbell squat"},
    {"title": "요가 클래스", "tags": "요가 헬스"},
]
INFO_RECS = [
    {"title": "omega 3 fish oil capsule", "tags": "omega 3 fish oil capsule supplement pill"},
    {"title": "krill oil softgel", "tags": "krill oil capsule supplement"},
    {"title": "vitamin pills on table", "tags": "vitamin supplement pills"},
]


class NonExercisePhotoFilterTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2346p_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_exercise_words_detected_and_blocked_only_for_non_exercise(self):
        for rec in EXERCISE_RECS:
            self.assertTrue(health_mod.has_exercise_keyword(rec), rec)
            self.assertGreaterEqual(
                health_mod._topic_penalty(rec, "fish oil capsule", exercise_ok=False), 3, rec)
            # 운동 주제(exercise_ok=True)에서는 그대로 허용
            self.assertEqual(
                health_mod._topic_penalty(rec, "squat exercise gym", exercise_ok=True), 0, rec)
        for rec in INFO_RECS:
            self.assertFalse(health_mod.has_exercise_keyword(rec), rec)
            self.assertEqual(
                health_mod._topic_penalty(rec, "fish oil capsule", exercise_ok=False), 0, rec)

    def test_topic_flag_comes_from_is_exercise_topic(self):
        for t in ("오메가3 vs 크릴오일", "5060 신장·혈관 망치는 식습관 5가지", "연금·생활비 실수 5가지"):
            self.assertFalse(health_mod.is_exercise_topic(t), t)
        for t in ("거북목 스트레칭", "매일 스쿼트"):
            self.assertTrue(health_mod.is_exercise_topic(t), t)

    def test_non_exercise_queries_drop_exercise_pools(self):
        qs = health_mod.queries_for_cut("오메가3와 크릴오일 흡수율 비교", [], "squat", exercise_ok=False)
        self.assertTrue(qs)
        for q in qs:
            self.assertFalse(health_mod._query_looks_exercise(q), q)
        self.assertTrue(any(("fish oil" in q) or ("omega" in q) for q in qs), qs[:6])
        self.assertTrue(any(q in qs for q in health_mod.GENERIC_INFO_PHOTO_QUERIES), qs[-8:])
        # 기존 기본값(None)은 이전 동작 유지 — 운동 폴백 검색어가 들어간다
        qs_old = health_mod.queries_for_cut("오메가3와 크릴오일 흡수율 비교", [], "squat")
        self.assertTrue(any(health_mod._query_looks_exercise(q) for q in qs_old), qs_old[-6:])
        # 운동 주제는 운동 접미사 유지
        qs_ex = health_mod.queries_for_cut("스쿼트 10초 6세트", [], "squat", exercise_ok=True)
        self.assertTrue(any("exercise" in q.lower() for q in qs_ex[:4]), qs_ex[:6])
        # 비운동 주제 영상 검색어에서도 운동 검색어 제거
        vq = health_mod.video_queries_for_cut("오메가3와 크릴오일 흡수율 비교", [], "squat",
                                              exercise_ok=False)
        for q in vq:
            self.assertFalse(health_mod._query_looks_exercise(q), q)

    def test_find_cut_photo_skips_exercise_candidate_that_matches_tags(self):
        pdir = os.path.join(self.td, "p1")
        os.makedirs(pdir)
        gym = {"id": "gym1", "url": "https://f/gym1.jpg", "title": "gym dumbbell workout fish oil",
               "tags": "gym dumbbell workout fish oil capsule supplement",
               "width": 1280, "height": 720}
        fish = {"id": "fish1", "url": "https://f/fish1.jpg", "title": "omega 3 fish oil capsule",
                "tags": "omega 3 fish oil capsule supplement", "width": 1280, "height": 720}
        colors = {"https://f/gym1.jpg": (230, 230, 230), "https://f/fish1.jpg": (170, 170, 170)}

        def searcher(q, s, limit=12, page=1):
            return [dict(gym), dict(fish)]

        def dl(u, dest):
            _solid_jpeg(dest, colors[u])
            return dest

        q = "omega 3 fish oil capsule"
        rec = health_mod._find_cut_photo(
            [q], {}, set(), pdir, "001_01", {}, searcher, downloader=dl, match_query=q,
            match_text="오메가3와 크릴오일 흡수율 비교", exercise_ok=False)
        self.assertIsNotNone(rec)
        self.assertEqual(rec["id"], "fish1")
        self.assertFalse(health_mod.has_exercise_keyword(rec))

    def test_find_cut_photo_returns_none_when_only_exercise_candidates(self):
        pdir = os.path.join(self.td, "p2")
        os.makedirs(pdir)
        gym = {"id": "gym1", "url": "https://f/gym1.jpg", "title": "gym dumbbell workout fish oil",
               "tags": "gym dumbbell workout fish oil capsule", "width": 1280, "height": 720}

        def searcher(q, s, limit=12, page=1):
            return [dict(gym)]

        def dl(u, dest):
            _solid_jpeg(dest, (230, 230, 230))
            return dest

        q = "omega 3 fish oil capsule"
        rec = health_mod._find_cut_photo(
            [q], {}, set(), pdir, "002_01", {}, searcher, downloader=dl, match_query=q,
            match_text="오메가3 흡수율", exercise_ok=False)
        self.assertIsNone(rec)
        self.assertEqual(os.listdir(pdir), [])

    def test_resolve_photos_non_exercise_topic_blocks_exercise_and_queries(self):
        board = {"title": "오메가3 vs 크릴오일", "preset": "squat", "slides": [
            {"type": "hook", "big": "vs", "title": "오메가3 vs 크릴오일",
             "query": "fish oil capsule", "theme": "ivory"}]}
        calls = []
        gym = {"id": "gym1", "url": "https://f/gym1.jpg", "title": "gym dumbbell workout fish oil",
               "tags": "gym dumbbell workout fish oil capsule", "width": 1280, "height": 720}
        fish = {"id": "fish1", "url": "https://f/fish1.jpg", "title": "omega 3 fish oil capsule",
                "tags": "omega 3 fish oil capsule supplement", "width": 1280, "height": 720}
        colors = {"https://f/gym1.jpg": (235, 235, 235), "https://f/fish1.jpg": (170, 170, 170)}

        def searcher(q, s, limit=12, **kw):
            calls.append(q)
            return [dict(gym), dict(fish)]

        def dl(u, dest, timeout=25):
            _solid_jpeg(dest, colors[u])
            return dest

        with mock.patch.object(health_mod, "download_photo", side_effect=dl):
            res = health_mod.resolve_photos(board, self.td, settings={}, log=lambda *_: None,
                                            searcher=searcher)
        self.assertGreaterEqual(res["resolved"], 1)
        sl = board["slides"][0]
        self.assertEqual(sl.get("photo_id"), "fish1")
        self.assertFalse(health_mod.has_exercise_keyword(
            {"title": sl.get("photo_title") or "", "tags": sl.get("photo_tags") or ""}))
        self.assertTrue(calls)
        for q in calls:
            self.assertFalse(health_mod._query_looks_exercise(q), q)

    def test_resolve_photos_exercise_topic_still_allows_exercise(self):
        board = {"title": "스쿼트 10주", "preset": "squat", "slides": [
            {"type": "hook", "big": "10주", "title": "스쿼트 10주",
             "query": "squat exercise gym", "theme": "ivory"}]}
        gym = {"id": "gym1", "url": "https://f/gym1.jpg", "title": "squat gym dumbbell workout",
               "tags": "squat gym dumbbell workout exercise", "width": 1280, "height": 720}

        def searcher(q, s, limit=12, **kw):
            return [dict(gym)]

        def dl(u, dest, timeout=25):
            _solid_jpeg(dest, (210, 210, 210))
            return dest

        with mock.patch.object(health_mod, "download_photo", side_effect=dl):
            res = health_mod.resolve_photos(board, self.td, settings={}, log=lambda *_: None,
                                            searcher=searcher)
        self.assertGreaterEqual(res["resolved"], 1)
        self.assertEqual(board["slides"][0].get("photo_id"), "gym1")

    def test_expand_cuts_non_exercise_topic_never_picks_exercise_photo(self):
        board = {"title": "오메가3 vs 크릴오일", "preset": "squat", "slides": [
            {"type": "photo", "big": "vs", "title": "오메가3 vs 크릴오일", "sub": "흡수율 비교",
             "query": "fish oil capsule", "theme": "ivory"}]}
        text = "오메가3는 흡수율이 높습니다. 크릴오일은 가격이 비쌉니다."
        narr = [{"text": text, "duration": 8.0, "sentences": [
            {"text": "오메가3는 흡수율이 높습니다.", "start": 0.0, "end": 4.0},
            {"text": "크릴오일은 가격이 비쌉니다.", "start": 4.0, "end": 8.0}]}]
        sp = [{"image": "", "duration": 8.9, "cues": []}]
        scenes = [{"heading": "오메가3 vs 크릴오일", "text": text, "slide": board["slides"][0]}]
        stills = health_mod.build_stills(board, 1, self.td, log=lambda *_: None, photos=False)
        sp[0]["image"] = stills[0]["path"]
        gym = {"id": "gym1", "url": "https://f/gym1.jpg", "title": "gym dumbbell workout fish oil",
               "tags": "gym dumbbell workout fish oil capsule", "width": 1280, "height": 720}
        fish = {"id": "fish1", "url": "https://f/fish1.jpg", "title": "omega 3 fish oil capsule",
                "tags": "omega 3 fish oil capsule supplement", "width": 1280, "height": 720}
        fish2 = {"id": "fish2", "url": "https://f/fish2.jpg", "title": "krill oil softgel capsule",
                 "tags": "krill oil capsule supplement omega", "width": 1280, "height": 720}

        def searcher(q, s, limit=12, page=1):
            return [dict(gym), dict(fish), dict(fish2)]

        def dl(u, dest, timeout=25):
            _solid_jpeg(dest, (200, 200, 200))
            return dest

        with mock.patch.object(health_mod, "download_photo", side_effect=dl):
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, gap=0.8, log=lambda *_: None,
                searcher=searcher, videos=False)
        used = [c for c in cuts if c.get("kind") == "photo"]
        self.assertTrue(used)
        for c in used:
            self.assertNotEqual(str(c.get("photo_id") or ""), "gym1")
            self.assertFalse(health_mod.has_exercise_keyword(
                {"title": c.get("title") or "", "tags": c.get("tags") or c.get("photo_tags") or ""}),
                c)


class VersionTest(unittest.TestCase):
    def test_version_is_2346_and_readme(self):
        self.assertEqual(version_mod.VERSION, "2.3.46")
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 46))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), "2.3.46")
        self.assertIn("history-maker-2.3.46.zip", vj.get("zip") or "")
        self.assertEqual(len(vj.get("sha256") or ""), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.46 자세히", readme)


if __name__ == "__main__":
    unittest.main()
