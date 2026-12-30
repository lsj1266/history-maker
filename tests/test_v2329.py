# -*- coding: utf-8 -*-
"""v2.3.29 — 💪 건강창고 `health` 모드 (0원 합법 무료 실사 + 스틱맨·도표 · 워터마크 '건강창고').

성재님 2026-12-19 — "히스토리 에넣어봐" · "실사가 들어가야지" · 채널 이름 `건강창고` 확정.

핵심 약속을 시험으로 고정한다.
 · health 모드는 AI 그림 서버를 한 번도 부르지 않는다(imageEngine local_graphic 고정 · 0원).
 · 합법·무료 실사 사진(Pexels·Unsplash 키 → Openverse → Wikimedia Commons)을 자동 매칭해 배경으로 깔고,
   그 위에 '건강창고' 워터마크·큰 핵심 숫자/라벨·하단 큰 자막을 얹는다. 못 구하면 코드 도표로 조용히 대체.
 · 스틱맨 자세 도해(올바른 자세 vs 틀린 자세)·비교 막대/꺾은선·체크리스트·30일 루틴 타임라인·큰 숫자를
   1920×1080 코드 렌더링(Pillow · 0원)으로 중간 설명 컷에 교차 배치한다.
 · 대본은 건강시간 공식(후킹 질문 → 통념 반전 → 정확한 루틴 → 비교 수치 → 정리), 1인 내레이터, 정속·Charon/Aoede,
   질병 치료·완치 과장 표현 배제.
 · 건강창고는 별도 채널 슬롯(youtube_token_health.json) — 역사창고 채널로 대신 올리지 않는다(폴백 없음).

    python -m unittest tests.test_v2329 -v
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
sys.path.insert(0, ROOT)

from engine import cost as cost_mod        # noqa: E402
from engine import health as health_mod    # noqa: E402
from engine import remote_cmd as rc        # noqa: E402
from engine import script as script_mod    # noqa: E402
from engine import speech as speech_mod    # noqa: E402
from engine import gemini_tts as gtts_mod  # noqa: E402
from engine import story as story_mod      # noqa: E402
from engine import util                    # noqa: E402
from engine import version as version_mod  # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


def _fake_photo(path, w=1280, h=720):
    """시험용 가짜 '실사' JPEG — 네트워크 없이 사진 배경 렌더를 확인한다."""
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (44, 92, 130))
    d = ImageDraw.Draw(im)
    for i in range(0, w, 80):
        d.rectangle([i, 0, i + 40, h], fill=(60 + (i // 80) * 6, 120, 150))
    d.ellipse([w // 4, h // 5, w * 3 // 4, h * 4 // 5], fill=(230, 190, 110))
    im.save(path, "JPEG", quality=88)
    return path


# ------------------------------------------------------------------ 1. 버전
class VersionTest(unittest.TestCase):
    def test_version_is_2329(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 29))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_mentions_healthchanggo(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        # v2.3.68 상단 요약이 길어져 '실사' 첫 위치가 8896자 → 10000 · v2.3.70 상단 요약(슬림 리파인)으로 11176자 → 12500 · v2.3.71 상단 요약(밝은 배경)으로 12252자 → 13500 · v2.3.72 상단 요약(반복 구도·0원 모션)으로 13726자 → 15500
        # v2.3.80 상단 요약(업로드 토큰 슬롯 수리)으로 '실사' 가 15628자 → 16500
        self.assertIn("건강창고", readme[:16500])
        self.assertIn("실사", readme[:16500])


# ----------------------------------------------------------------- G. 2. 모드
class ModeTest(unittest.TestCase):
    def test_health_mode_wired(self):
        self.assertIn("health", story_mod.MODES)
        self.assertTrue(story_mod.is_health("health"))
        self.assertTrue(story_mod.is_health("HEALTH"))
        self.assertTrue(story_mod.is_health("fitness_board"))
        self.assertTrue(story_mod.is_health("건강시간"))
        self.assertTrue(story_mod.is_health("건강창고"))
        self.assertFalse(story_mod.is_health("history"))
        self.assertTrue(story_mod.has_presets("health"))
        self.assertTrue(story_mod.is_zero_cost("health"))
        self.assertTrue(story_mod.is_text_mode("health"))
        self.assertIn("알고보면 TV", story_mod.MODE_LABEL["health"])
        self.assertEqual(story_mod.MODE_EMOJI["health"], "💪")
        self.assertEqual(story_mod.MODE_TOKEN["health"], "youtube_token_health.json")
        # 역사창고(history) 채널 토큰으로 대신 올리지 않는다 — 폴백 없음
        self.assertNotIn("health", story_mod.MODE_TOKEN_FALLBACK)
        self.assertEqual(len(set(story_mod.MODE_TOKEN.values())), 8)

    def test_presets(self):
        keys = [p["key"] for p in story_mod.preset_list("health")]
        for k in ("squat", "core", "walk", "posture"):
            self.assertIn(k, keys, k)
        self.assertEqual(story_mod.normalize_preset("", "health"), health_mod.DEFAULT_PRESET)
        hints = " ".join(story_mod.topic_hints("health", "squat"))
        self.assertIn("스쿼트 10주", hints)
        self.assertIn("3배", hints)

    def test_notices_and_meta_texts(self):
        t = " ".join(story_mod.notices("health"))
        self.assertIn("알고보면 TV", t)
        self.assertIn("의학적 진단", t)
        self.assertIn("AI", story_mod.ai_notice("health"))
        self.assertTrue(story_mod.alt_title_hint("health"))
        self.assertTrue(story_mod.thumbnail_hint("health"))
        self.assertTrue(story_mod.first_comment("제목", "", "squat"))
        self.assertIn("#건강", story_mod.hashtags("health"))
        self.assertEqual(story_mod.playlist("health"), "건강·운동 도표")
        self.assertIn("질병", story_mod.meta_extra("health"))
        self.assertIn("알고보면 TV", health_mod.meta_prompt_extra())


# ------------------------------------------------------------------ 3. 대본 규칙
class ScriptRulesTest(unittest.TestCase):
    def test_script_rules_health_time_formula_and_safety(self):
        t = story_mod.script_rules("health", "squat")
        for w in ("후킹 질문", "통념 반전", "정확한 루틴", "10초", "1인 내레이터", "치료", "완치"):
            self.assertIn(w, t)
        self.assertIn("스쿼트", t)
        self.assertEqual(script_mod.doc_block("health"), "")
        self.assertEqual(script_mod.talk_block("health"), "")
        self.assertIn("AI 그림을 그리지 않는다", story_mod.image_prompt_rules("health"))
        self.assertIn("10초×6세트", health_mod.narration_hint("squat"))

    def test_plan_prompt_slides_schema(self):
        p = script_mod._plan_prompt("자료", "스쿼트 10주", 5, 17, "", "", "health", "squat")
        for w in ('"slides"', "stick_compare", "checklist", "timeline", "bar", "line",
                  "big_number", "photo", '"query"', "squat_good", "squat_wrong", "17개"):
            self.assertIn(w, p)
        self.assertIn("의료", p)


# ------------------------------------------------------------------ 4. 정규화
class NormalizeTest(unittest.TestCase):
    def test_resolve_pose(self):
        self.assertEqual(health_mod.resolve_pose("squat_wrong"), "squat_wrong")
        self.assertEqual(health_mod.resolve_pose("스쿼트 틀린 자세"), "squat_wrong")
        self.assertEqual(health_mod.resolve_pose("plank good"), "plank_good")
        self.assertEqual(health_mod.resolve_pose("walk_good"), "posture_good")
        self.assertEqual(health_mod.resolve_pose("nope", "squat_good"), "squat_good")

    def test_normalize_board_mixed_and_padded(self):
        raw = {
            "title": "스쿼트 10주, 엉덩이는 3배?", "theme": "dark",
            "slides": [
                {"type": "hook", "big": "3배", "title": "스쿼트 10주", "sub": "차이는 자세",
                 "query": "squat exercise gym"},
                {"type": "stick_compare", "title": "스쿼트 자세",
                 "left": {"label": "틀린 자세", "pose": "squat_wrong", "note": "무릎 앞으로"},
                 "right": {"label": "올바른 자세", "pose": "squat_good", "note": "엉덩이 뒤로"}},
                {"type": "bar", "title": "10주 변화", "unit": "회",
                 "items": [{"name": "매일", "value": 24}, {"name": "안 함", "value": 8}]},
                {"type": "checklist", "title": "루틴", "items": ["10초", "6세트"]},
                {"type": "timeline", "title": "30일", "steps": [{"label": "1주", "text": "3세트"},
                                                               {"label": "4주", "text": "6세트"}]},
                {"type": "line", "title": "주별", "unit": "분", "labels": ["1주", "4주"],
                 "values": [1, 4]},
                {"type": "summary", "title": "정리", "items": ["자세", "세트"]},
            ],
        }
        b = health_mod.normalize_board(raw, "스쿼트", 10, "squat")
        self.assertEqual(len(b["slides"]), 10)        # 모자란 장면은 프리셋 도표로 채운다
        self.assertEqual([s["type"] for s in b["slides"][:2]], ["hook", "stick_compare"])
        # 실사 컷 query 보존 · 자세 이름 해석 · 테마 교차
        self.assertEqual(b["slides"][0]["query"], "squat exercise gym")
        self.assertEqual(b["slides"][1]["left"]["pose"], "squat_wrong")
        self.assertEqual(b["slides"][1]["right"]["pose"], "squat_good")
        self.assertEqual(b["slides"][0]["theme"], "dark")
        self.assertEqual(b["slides"][1]["theme"], "ivory")
        self.assertFalse(b["fallback"])
        self.assertEqual(b["preset"], "squat")
        # 도표로 쓸 수 없는 응답은 None
        self.assertIsNone(health_mod.normalize_board({"slides": []}, "x", 5, "squat"))
        self.assertIsNone(health_mod.normalize_board("nope", "x", 5, "squat"))

    def test_fallback_board_and_photo_slides(self):
        b = health_mod.fallback_board("스쿼트 10주", "squat", 10)
        self.assertTrue(b["fallback"])
        self.assertEqual(len(b["slides"]), 10)
        types = [s["type"] for s in b["slides"]]
        for t in ("hook", "stick_compare", "bar", "checklist", "timeline", "line",
                  "big_number", "photo", "summary"):
            self.assertIn(t, types, t)
        # 기본 도표에는 실사 검색어(query)가 붙은 컷이 여러 개 있다
        with_q = [s for s in b["slides"] if s.get("query")]
        self.assertGreaterEqual(len(with_q), 3)
        for k in ("core", "walk", "posture"):
            bb = health_mod.fallback_board("x", k, 10)
            self.assertEqual(len(bb["slides"]), 10)
            self.assertTrue(any(s.get("query") for s in bb["slides"]))


# ------------------------------------------------------------------ 5. 실사 사진 검색·매칭
class PhotoTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2329_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_photo_ok_and_rank_rejects_mismatch(self):
        good = {"url": "https://upload.wikimedia.org/x/squat.jpg", "title": "Woman doing squat in gym",
                "width": 3000, "height": 2000, "tags": "squat fitness gym"}
        sea = {"url": "https://upload.wikimedia.org/x/sea.jpg", "title": "MEDITERRANEAN SEA",
               "width": 3000, "height": 2000, "tags": "sea"}
        self.assertTrue(health_mod._photo_ok(good))
        self.assertTrue(health_mod._photo_ok(sea))
        ranked = health_mod._rank_photos([sea, good], "squat exercise gym")
        self.assertEqual(ranked[0]["title"], "Woman doing squat in gym")   # 관련도 높은 사진이 먼저
        self.assertEqual(len(ranked), 1)                                  # '지중해' 사진은 걸러진다
        # 세로 사진·작은 사진·금지어·썸네일 경로는 버린다
        self.assertFalse(health_mod._photo_ok({"url": "https://x/a.jpg", "title": "a",
                                               "width": 800, "height": 1400}))
        self.assertFalse(health_mod._photo_ok({"url": "https://x/logo.png", "title": "Fitness logo",
                                               "width": 1200, "height": 800}))
        self.assertFalse(health_mod._photo_ok({"url": "https://cdn.stocksnap.io/img-thumbs/960w/x.jpg",
                                               "title": "squat", "width": 1200, "height": 800}))

    def test_search_openverse_and_wikimedia_parse(self):
        ov_payload = {"results": [
            {"url": "https://upload.wikimedia.org/a/squat1.jpg", "title": "Squat exercise",
             "creator": "Kim", "license": "by", "license_version": "4.0", "source": "wikimedia",
             "foreign_landing_url": "https://commons.wikimedia.org/wiki/File:squat1.jpg",
             "width": 2400, "height": 1600, "tags": [{"name": "squat"}]},
            {"url": "https://upload.wikimedia.org/a/cat.jpg", "title": "Sleeping cat", "creator": "X",
             "license": "cc0", "license_version": "1.0", "source": "flickr",
             "foreign_landing_url": "", "width": 2400, "height": 1600, "tags": []},
        ]}
        with mock.patch.object(health_mod, "_http_get", return_value=json.dumps(ov_payload).encode()):
            got = health_mod.search_openverse("squat exercise gym", 8)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["creator"], "Kim")
        self.assertIn("BY", got[0]["license"])
        wm_payload = {"query": {"pages": {
            "1": {"index": 1, "title": "File:Plank workout.jpg", "imageinfo": [{
                "mime": "image/jpeg", "width": 3000, "height": 2000,
                "thumburl": "https://upload.wikimedia.org/p/plank.jpg",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Plank_workout.jpg",
                "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"},
                                "Artist": {"value": "<a href='x'>Jane</a>"},
                                "Categories": {"value": "Plank (exercise)"}}}]},
            "2": {"index": 2, "title": "File:A_map.jpg", "imageinfo": [{
                "mime": "image/jpeg", "width": 3000, "height": 2000,
                "thumburl": "https://upload.wikimedia.org/p/map.jpg"}]},
        }}}
        with mock.patch.object(health_mod, "_http_get", return_value=json.dumps(wm_payload).encode()):
            got = health_mod.search_wikimedia("plank exercise", 8)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["creator"], "Jane")
        self.assertEqual(got[0]["source"], "wikimedia")

    def test_resolve_photos_uses_key_provider_and_falls_back(self):
        board = health_mod.fallback_board("스쿼트 10주", "squat", 10)
        calls = []

        def fake_search(q, settings, limit=8):
            calls.append((q, dict(settings or {})))
            return [{"query": q, "url": "https://upload.wikimedia.org/x/%d.jpg" % len(calls),
                     "title": "squat exercise", "creator": "Kim", "license": "BY 4.0",
                     "source": "wikimedia", "page": "https://commons.wikimedia.org/wiki/File:x",
                     "width": 2400, "height": 1600}]

        def fake_dl(url, dest, timeout=25):
            return _fake_photo(dest, 960, 540)

        with mock.patch.object(health_mod, "download_photo", side_effect=fake_dl):
            res = health_mod.resolve_photos(board, self.td, settings={"pexelsKey": ""},
                                            log=lambda *_: None, searcher=fake_search)
        photos = [s for s in board["slides"] if s.get("photo")]
        self.assertGreaterEqual(len(photos), 3)
        self.assertEqual(res["resolved"], len(photos))
        self.assertEqual(res["total"], len(photos))
        self.assertTrue(all(os.path.isfile(s["photo"]) for s in photos))
        self.assertIn("Wikimedia Commons", health_mod.photo_credit_line(photos[0]))
        self.assertEqual(board["photoStats"]["resolved"], len(photos))
        self.assertGreaterEqual(len(health_mod.photo_credits(board)), 1)

        # 검색이 아무것도 못 찾으면 photo 를 비워 두고 예외 없이 도표로 대체
        board2 = health_mod.fallback_board("스쿼트 10주", "squat", 6)
        res2 = health_mod.resolve_photos(board2, os.path.join(self.td, "none"), log=lambda *_: None,
                                         searcher=lambda q, s, limit=8: [])
        self.assertEqual(res2["resolved"], 0)
        self.assertTrue(all(not s.get("photo") for s in board2["slides"]))

    def test_search_photos_provider_order_with_keys(self):
        seen = []
        def fake_get(url, headers=None, timeout=18):
            seen.append((url, dict(headers or {})))
            if "pexels.com" in url:
                return json.dumps({"photos": [{"src": {"large2x": "https://images.pexels.com/squat.jpg"},
                                               "alt": "squat workout", "photographer": "Pex",
                                               "url": "https://pexels.com/p/1", "width": 2400,
                                               "height": 1600}]}).encode()
            return b"{}"
        health_mod._SEARCH_MEMO.clear()
        with mock.patch.object(health_mod, "_http_get", side_effect=fake_get):
            got = health_mod.search_photos("squat exercise gym", {"pexelsKey": "KEY123"}, limit=5)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["source"], "pexels")
        self.assertIn("pexels.com", seen[0][0])
        self.assertEqual(seen[0][1].get("Authorization"), "KEY123")
        health_mod._SEARCH_MEMO.clear()


# ------------------------------------------------------------------ 6. 렌더링 (스틱맨·도표·실사·워터마크·자막)
class RenderTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2329r_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_all_slide_types_render_1920x1080(self):
        from PIL import Image
        b = health_mod.fallback_board("스쿼트 10주", "squat", 10)
        seen = set()
        for i, sl in enumerate(b["slides"]):
            if sl["type"] in seen:
                continue
            seen.add(sl["type"])
            p = os.path.join(self.td, "s_%s.png" % sl["type"])
            health_mod.render_still(sl, i, len(b["slides"]), p)
            self.assertTrue(os.path.isfile(p), sl["type"])
            with Image.open(p) as im:
                self.assertEqual(im.size, (1920, 1080))
                ext = im.convert("RGB").getextrema()
                self.assertTrue(any(lo < 250 and hi > 5 for lo, hi in ext), sl["type"])
        self.assertGreaterEqual(len(seen), 8)

    def test_photo_slide_uses_real_photo_and_keeps_watermark_name(self):
        from PIL import Image
        ph = _fake_photo(os.path.join(self.td, "photo.jpg"))
        sl = {"type": "hook", "big": "3배", "title": "스쿼트 10주", "sub": "차이는 자세",
              "photo": ph, "theme": "dark"}
        p1 = os.path.join(self.td, "with_photo.png")
        health_mod.render_still(sl, 0, 5, p1)
        sl2 = dict(sl); sl2.pop("photo")
        p2 = os.path.join(self.td, "no_photo.png")
        health_mod.render_still(sl2, 0, 5, p2)
        a = Image.open(p1).convert("RGB").resize((64, 36))
        b = Image.open(p2).convert("RGB").resize((64, 36))
        diff = sum(abs(x[0] - y[0]) + abs(x[1] - y[1]) + abs(x[2] - y[2])
                   for x, y in zip(a.getdata(), b.getdata()))
        self.assertGreater(diff, 5000)      # 실사 배경이 실제로 깔렸다
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")
        self.assertEqual(health_mod.PHOTO_TYPES, ("hook", "big_number", "photo"))
        # 워터마크 이름은 기본 '알고보면' — draw_slide 시그니처 기본값
        import inspect
        sig = inspect.signature(health_mod.draw_slide)
        self.assertEqual(sig.parameters["watermark"].default, "알고보면 TV")

    def test_build_stills_makes_scene_images_and_credits(self):
        from PIL import Image
        b = health_mod.fallback_board("스쿼트 10주", "squat", 4)
        out = health_mod.build_stills(b, 4, self.td, log=lambda *_: None, photos=False,
                                      watermark="건강창고")
        self.assertEqual(len(out), 4)
        self.assertTrue(all(o["source"] == "health" for o in out))
        self.assertTrue(all(os.path.isfile(o["path"]) for o in out))
        with Image.open(out[0]["path"]) as im:
            self.assertEqual(im.size, (1920, 1080))
        self.assertTrue(os.path.isfile(os.path.join(self.td, "도표.json")))

    def test_subtitle_overlay_and_chapter_markers(self):
        from PIL import Image
        narr = [{"duration": 6.0, "text": "스쿼트 10주, 왜 엉덩이는 3배 차이 날까요? 자세가 먼저입니다."},
                {"duration": 5.0, "text": "무릎과 발끝 방향을 맞추고 10초씩 6세트를 합니다."}]
        plan = [{"duration": 6.0}, {"duration": 5.0}]
        scenes = [{"heading": "후킹 질문"}, {"heading": "스쿼트 자세"}]
        ov = health_mod.render_scene_overlays(scenes, narr, plan, os.path.join(self.td, "subs"),
                                              subs_on=True, tail=0.8, log=lambda *_: None)
        rows = ov.get(0) or []
        self.assertGreaterEqual(len(rows), 1)
        for c in rows:
            self.assertTrue(os.path.isfile(c["png"]))
            with Image.open(c["png"]) as im:
                self.assertEqual(im.mode, "RGBA")
                self.assertGreaterEqual(c["start"], 0)
                self.assertLessEqual(c["end"], 6.0)
                self.assertLessEqual(c["y"] + im.height, 1080)
        ch = health_mod.chapter_markers(plan, scenes)
        self.assertEqual([c["label"] for c in ch], ["후킹 질문", "스쿼트 자세"])
        self.assertEqual(ch[0]["t"], 0)

    def test_contact_sheet_helper(self):
        from PIL import Image
        b = health_mod.fallback_board("스쿼트 10주", "squat", 4)
        imgs = []
        for i, sl in enumerate(b["slides"][:4]):
            p = os.path.join(self.td, "c%d.png" % i)
            health_mod.render_still(sl, i, 4, p)
            imgs.append((p, "샘플 %d" % (i + 1)))
        sheet = health_mod.make_contact_sheet(imgs, os.path.join(self.td, "sheet.png"),
                                              cols=2, cell=(640, 360))
        with Image.open(sheet) as im:
            self.assertEqual(im.size, (2 * 640 + 72, 2 * (360 + 52) + 72))
        self.assertEqual(health_mod.brand_palette()["themes"], ["dark", "ivory"])


# ------------------------------------------------------------------ 7. 대본 파이프라인 (가짜 Gemini)
class PlanScenesTest(unittest.TestCase):
    def test_plan_scenes_health_board_and_scenes(self):
        reply = json.dumps({
            "title": "스쿼트 10주, 엉덩이는 정말 3배 커질까?", "hook": "스쿼트 10주, 왜 3배 차이일까요?",
            "theme": "dark",
            "slides": [
                {"type": "hook", "big": "3배", "title": "스쿼트 10주", "sub": "차이는 자세",
                 "query": "squat exercise gym"},
                {"type": "stick_compare", "title": "스쿼트 자세",
                 "left": {"label": "틀린 자세", "pose": "squat_wrong", "note": "무릎 앞으로"},
                 "right": {"label": "올바른 자세", "pose": "squat_good", "note": "엉덩이 뒤로"}},
                {"type": "bar", "title": "10주 후 반복 횟수", "unit": "회",
                 "items": [{"name": "매일", "value": 24}, {"name": "안 함", "value": 8}]},
                {"type": "checklist", "title": "매일 루틴", "items": ["10초 내려가기", "10초 × 6세트"]},
                {"type": "timeline", "title": "30일 루틴",
                 "steps": [{"label": "1주", "text": "3세트"}, {"label": "4주", "text": "6세트"}]},
                {"type": "summary", "title": "정리", "items": ["자세", "세트"]},
            ],
        })

        class G:
            def generate(self, prompt, **kw):
                return reply

        plan = script_mod.plan_scenes(G(), "자료", "스쿼트 10주", 5, 6,
                                      log=lambda *_: None, mode="health", preset="squat")
        self.assertEqual(len(plan["scenes"]), 6)
        self.assertEqual(len(plan["board"]["slides"]), 6)
        self.assertEqual(plan["board"]["slides"][0]["type"], "hook")
        self.assertEqual(plan["scenes"][0]["slide"]["type"], "hook")
        self.assertEqual(plan["scenes"][1]["slide"]["left"]["pose"], "squat_wrong")
        self.assertEqual(plan["scenes"][1]["heading"], "스쿼트 자세")

    def test_write_scenes_health_prompt_has_slide_and_rules(self):
        seen = []

        class G:
            def generate(self, prompt, **kw):
                seen.append(prompt)
                return "\n\n".join(
                    "[장면: 스쿼트 | squat]\n" + ("스쿼트는 무릎과 발끝 방향을 맞추는 게 먼저입니다. " * 3)
                    for _ in range(2))

        scenes = [
            {"no": 1, "heading": "스쿼트 자세", "keyword_ko": "스쿼트", "keyword_en": "", "text": "",
             "imagePromptEn": "", "shot": "",
             "slide": {"type": "stick_compare", "title": "스쿼트 자세",
                       "left": {"label": "틀린 자세", "pose": "squat_wrong", "note": "무릎 앞으로"},
                       "right": {"label": "올바른 자세", "pose": "squat_good", "note": "엉덩이 뒤로"}}},
            {"no": 2, "heading": "10초 × 6세트", "keyword_ko": "스쿼트", "keyword_en": "", "text": "",
             "imagePromptEn": "", "shot": "",
             "slide": {"type": "big_number", "number": "10초 × 6세트", "label": "하루 1분",
                       "sub": "세트 사이 30초 휴식"}},
        ]
        plan = {"title": "스쿼트 10주", "hook": "왜 3배일까요?", "scenes": scenes,
                "mode": "health", "preset": "squat", "category": ""}
        out = script_mod.write_scenes(G(), plan, "자료", 5, 60, log=lambda *_: None,
                                      mode="health", preset="squat")
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["slide"]["type"], "stick_compare")
        p = seen[0]
        self.assertIn("화면 도표", p)
        self.assertIn("스틱맨 자세 비교", p)
        self.assertIn("10초 × 6세트", p)
        self.assertIn("치료", p)                 # 안전 톤 규칙이 대본 프롬프트에 들어간다


# ------------------------------------------------------------------ 8. 성우 · 원격 · 서버
class WiringTest(unittest.TestCase):
    def test_speech_health_voice_charon_or_aoede_normal_speed(self):
        f = speech_mod.fixed_doc_voice("health")
        self.assertEqual(f["gemini"], "Charon")
        self.assertEqual(f["rate"], "+0%")
        self.assertEqual(f["pitch"], "+0Hz")
        self.assertEqual(speech_mod.HEALTH_GEMINI_VOICES, ("Charon", "Aoede"))
        self.assertIsNone(speech_mod.fixed_doc_voice("sleep"))
        self.assertIsNone(speech_mod.fixed_doc_voice("chart"))
        saved = {"mode": "health", "voiceProfile": "sleep_narration",
                 "voice": "ko-KR-HyunsuMultilingualNeural", "rate": "-10%", "pitch": "-8Hz",
                 "sentencePause": 0.44, "gap": 1.5}
        v = speech_mod.normalize_voice(saved)
        self.assertEqual(v["rate"], "+0%")
        self.assertEqual(v["pitch"], "+0Hz")
        self.assertLessEqual(v["sentencePause"], 0.2)
        self.assertNotIn("slow", gtts_mod.style_text({"mode": "health"}).lower())

    def test_remote_cmd_health_aliases_and_speed(self):
        self.assertEqual(rc.clamp_mode("health"), "health")
        self.assertEqual(rc.clamp_mode("fitness_board"), "health")
        self.assertEqual(rc.clamp_mode("건강창고"), "health")
        self.assertEqual(rc.clamp_mode("건강시간"), "health")
        req = rc.build_request({"kind": "auto_batch", "mode": "health", "topic": "스쿼트 10주",
                                "approved": True})
        self.assertEqual(req["rate"], "+0%")
        self.assertEqual(req["pitch"], "+0Hz")
        self.assertIn("건강", rc.command_label({"mode": "health", "topic": "스쿼트"}))
        self.assertEqual(rc.clamp_image_engine("local_graphic"), "local_graphic")

    def test_cost_estimate_health_is_zero(self):
        est = cost_mod.estimate(5, "local_graphic", False, "gemini", mode="health",
                                free_keys=True, paid_key=False)
        self.assertEqual(est["total"], 0)
        self.assertEqual(cost_mod.IMAGE_MODELS["local_graphic"]["per_image_usd"], 0.0)
        est2 = cost_mod.estimate(5, "free", False, "gemini", mode="health",
                                 free_keys=True, paid_key=False)
        self.assertEqual(est2["total"], 0)

    def test_util_engines_has_local_graphic(self):
        self.assertIn("local_graphic", util.ENGINES)
        self.assertIn("pexelsKey", util.DEFAULT_SETTINGS)
        self.assertIn("unsplashKey", util.DEFAULT_SETTINGS)

    def test_server_health_wiring(self):
        srv = _server()
        self.assertEqual(srv._norm_minutes(60, "health"), 30)
        self.assertEqual(srv._norm_minutes(15, "health"), 15)
        # v2.3.39 — 본편 기본이 8~9분(중간광고)으로 오르고, 0(미지정)은 그 기본값을 따른다 · 5는 5~6분 선택 옵션
        self.assertEqual(srv._norm_minutes(0, "health"), 9)
        self.assertEqual(srv._norm_minutes(5, "health"), 5)
        self.assertEqual(srv._health_budget(5)[0], 17)
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("health_mod.build_stills", "health_mod.render_scene_overlays",
                  "health_mod.chapter_markers", "health_mod.photo_credits",
                  "local_graphic", "건강창고", "healthPhotoCredits", "실사 사진 출처"):
            self.assertIn(w, src, w)
        html = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        for w in ('data-v="health"', "isHealth()", "알고보면 TV 도표 만들기", "알고보면 TV 프리셋",
                  "saveStockKeys", "pexelsKey"):
            self.assertIn(w, html, w)
        # 상태 페이로드에 health 모드·프리셋·채널 이름
        st = srv.state_payload()
        self.assertIn("health", [m["key"] for m in st["modes"]])
        self.assertTrue(st["modePresets"].get("health"))
        self.assertEqual(st.get("healthChannelName"), "알고보면 TV")
        self.assertIn("youtube_token_health.json",
                      [m["tokenFile"] for m in st["modes"] if m["key"] == "health"])


if __name__ == "__main__":
    unittest.main()
