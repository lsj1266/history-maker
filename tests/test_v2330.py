# -*- coding: utf-8 -*-
"""v2.3.30 — 🎬 대본 맞춤 다중 컷 전환 + 인포그래픽 실사 사진 중심 + Gemini 성우 AI 티 제거.

성재님 2026-12-20:
  · "히스토리 완성된영상보니 한사진이 너무 계속돼 ~대본과함 께 계속 다른사진이 나와야지"
  · "이런건 만화가아니라 실사 사진이 있어야하지않나"
  · "인경궁 1218. 1317 영상은 유료로만들어서좋은데 성우는 ai티가 너무나"

핵심 약속을 시험으로 고정한다.
 · 긴 장면(약 18~20초)을 대본 문장 경계로 3~6초 서브컷으로 나눈다(최대 컷 ≤ 7초).
 · 컷마다 다른 실사 사진 / 도표 변형을 쓰고 연속 동일 이미지 0건.
 · 인포그래픽 모드도 0원 합법 무료 실사 사진(Openverse/Wikimedia/Pexels/Unsplash) 중심 —
   유료 이미지 API·AI 그림을 부르지 않고, 설명이 필요한 컷에만 깔끔한 도표 카드를 섞는다.
 · Gemini 문서 성우는 문장을 2~3개 묶어 한 호흡으로 읽게 하고 부호별 미세 무음(0.25~0.5초),
   실패 시 한 번 더 시도한 뒤에만 edge-tts 로 내린다.

    python -m unittest tests.test_v2330 -v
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

from engine import gemini_tts as gtts_mod      # noqa: E402
from engine import health as health_mod        # noqa: E402
from engine import infographic as info_mod     # noqa: E402
from engine import multicut as mc              # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import speech as speech_mod        # noqa: E402
from engine import story as story_mod          # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402


def _server():
    import importlib
    if ROOT not in sys.path:
        sys.path.insert(0, ROOT)
    return importlib.import_module("서버")


def _fake_photo(path, w=1280, h=720, seed=0):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), (40 + (seed * 37) % 120, 90, 130))
    d = ImageDraw.Draw(im)
    d.ellipse([w // 4 + (seed * 13) % 50, h // 5, w * 3 // 4, h * 4 // 5], fill=(230, 190, 110))
    d.rectangle([0, (seed * 53) % h, w, (seed * 53) % h + 30], fill=(80, 160, 120))
    im.save(path, "JPEG", quality=85)
    return path


def _make_script(n_scenes, texts_per_scene, dur=4.4, gap=0.2):
    """대본+성우 시각(문장별 start/end)과 scene_plan(그림 길이)을 만든다."""
    narr, plan, scenes = [], [], []
    for i in range(n_scenes):
        sens, t = [], 0.0
        for k, txt in enumerate(texts_per_scene):
            sens.append({"text": txt, "start": round(t, 3), "end": round(t + dur, 3)})
            t += dur + gap
        d = round(t - gap, 3)
        narr.append({"text": " ".join(x["text"] for x in sens), "duration": d, "sentences": sens})
        plan.append({"image": "", "duration": round(d + 0.8 + 0.8, 3),
                     "cues": [{"png": "wm.png", "start": 0.05, "end": round(d + 0.75, 3),
                               "x": 100, "y": 20}]})
        scenes.append({"text": " ".join(x["text"] for x in sens)})
    return narr, plan, scenes


# ------------------------------------------------------------------ 5. 오버레이 묶음·페이드
class OverlayChunkTest(unittest.TestCase):
    def test_cue_chunks_do_not_split_spanning_watermark(self):
        rows = []
        for k in range(4):
            rows.append({"png": "wm.png", "start": 5.0 * k, "end": 5.0 * k + 4.9, "fade": 0.25,
                         "x": 1700, "y": 26})
            rows.append({"png": "s%d.png" % k, "start": 5.0 * k + 0.3, "end": 5.0 * k + 2.0})
            rows.append({"png": "t%d.png" % k, "start": 5.0 * k + 2.2, "end": 5.0 * k + 4.6})
        chunks = video_mod._cue_chunks(rows, size=4)
        self.assertGreater(len(chunks), 1)
        # 자막 수가 많아도 워터마크가 걸친 컷은 잘리지 않는다
        for ch in chunks:
            starts = {r["start"] for r in ch}
            wms = [r for r in ch if r["png"] == "wm.png"]
            for w in wms:
                self.assertIn(w["start"], starts)
        special = [{"png": "wm.png", "start": 0.0, "end": 20.0, "fade": 0.2, "x": 1, "y": 1}]
        special += [{"png": "s%d.png" % i, "start": i * 1.2, "end": i * 1.2 + 1.0} for i in range(12)]
        self.assertEqual(len(video_mod._cue_chunks(special, size=4)), 1)

    def test_overlay_fade_times_follow_cue_window(self):
        g = video_mod._overlay_graph([
            {"png": "/tmp/w.png", "start": 5.0, "end": 9.9, "fade": 0.25, "x": 1700, "y": 26},
            {"png": "/tmp/s.png", "start": 0.3, "end": 2.5}])
        self.assertIn("fade=t=in:st=5:d=0.25:alpha=1", g)
        self.assertIn("fade=t=out:st=9.65:d=0.25:alpha=1", g)
        self.assertIn("overlay=1700:26:enable='between(t,5.00,9.90)'", g)
        self.assertIn("overlay=0:0:enable='between(t,0.30,2.50)'", g)


class VersionTest(unittest.TestCase):
    def test_version_is_2330(self):
        from engine import updater as updater_mod
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 30))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn(version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)

    def test_readme_mentions_multicut_and_photo_first(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        head = readme[:38000]   # v2.3.52 — v2.3.50~52 상단 절이 길어져 12000→16000 · v2.3.60 16000→18000 · v2.3.61 18000→19500 (v2.3.62)·→21500 (v2.3.63)·v2.3.65 21500→24500 · v2.3.80 30000→31000
        for w in ("실사", "다중 컷", "2.3.30"):
            self.assertIn(w, head, w)


# ------------------------------------------------------------------ 1. 다중 컷 공용 도구
class MulticutTest(unittest.TestCase):
    def test_scene_cuts_splits_at_sentence_boundary_and_caps_length(self):
        sens = [
            {"text": "첫 문장입니다.", "start": 0.0, "end": 4.2},
            {"text": "두 번째 문장은 조금 깁니다.", "start": 4.4, "end": 9.4},
            {"text": "세 번째 문장입니다.", "start": 9.6, "end": 13.0},
            {"text": "네 번째 문장은 꽤 길어서 두 컷으로 나뉘어야 합니다 정말로 길게 말합니다.",
             "start": 13.2, "end": 20.0},
        ]
        segs = mc.scene_cuts({"sentences": sens, "text": "x"}, 20.0, gap=0.8)
        self.assertGreaterEqual(len(segs), 4)
        self.assertAlmostEqual(sum(s["seg"] for s in segs), 20.8, places=2)   # duration + gap
        self.assertLessEqual(max(s["seg"] for s in segs), mc.MAX_SEG + 1e-6)
        # 두 번째 컷 경계는 다음 문장이 시작하는 순간(4.4)에서 시작한다 (문장 사이 쉼 포함)
        self.assertAlmostEqual(segs[0]["end"], 4.4, places=1)
        self.assertAlmostEqual(segs[1]["start"], 4.4, places=1)
        for s in segs:
            self.assertGreaterEqual(s["seg"], 1.2)

    def test_no_sentences_falls_back_to_text_and_gap_exact(self):
        segs = mc.scene_cuts({"text": "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다."},
                             12.0, gap=0.8)
        self.assertAlmostEqual(sum(s["seg"] for s in segs), 12.8, places=2)
        self.assertLessEqual(max(s["seg"] for s in segs), mc.MAX_SEG + 1e-6)

    def test_items_for_scene_preserves_original_timeline_and_rebases_cues(self):
        sens = [{"text": "하나입니다.", "start": 0.0, "end": 4.5},
                {"text": "둘입니다.", "start": 4.7, "end": 9.5},
                {"text": "셋입니다.", "start": 9.7, "end": 14.0}]
        nar = {"duration": 14.0, "sentences": sens, "text": "하나입니다. 둘입니다. 셋입니다."}
        plan_item = {"image": "a.png", "duration": round(14.0 + 1.6, 3),
                     "cues": [{"png": "wm.png", "start": 0.05, "end": 14.75, "x": 10, "y": 10},
                              {"png": "s1.png", "start": 0.1, "end": 4.4},
                              {"png": "s2.png", "start": 4.7, "end": 9.4}]}
        segs = mc.scene_cuts(nar, 14.0, gap=0.8)
        items = mc.items_for_scene(plan_item, segs)
        self.assertEqual(len(items), len(segs))
        total = sum(it["duration"] for it in items) - mc.XFADE * (len(items) - 1)
        self.assertAlmostEqual(total, plan_item["duration"], places=2)
        for it in items:
            self.assertLessEqual(it["duration"], 7.0)
            # 컷 전체에 걸친 워터마크 cue 는 모든 컷에 남는다
            self.assertTrue(any(c.get("png") == "wm.png" for c in it["cues"]))
            for c in it["cues"]:
                self.assertGreaterEqual(c["start"], 0.0)
                self.assertLessEqual(c["end"], it["duration"] + 1e-6)
        sub1 = [c for c in items[0]["cues"] if c.get("png") == "s1.png"]
        self.assertEqual(len(sub1), 1)
        self.assertAlmostEqual(sub1[0]["end"], 4.4, places=1)
        sub2 = [c for c in items[1]["cues"] if c.get("png") == "s2.png"]
        self.assertEqual(len(sub2), 1)
        self.assertAlmostEqual(sub2[0]["start"], 0.0, places=1)   # 4.7 - 4.5


# ------------------------------------------------------------------ 2. 건강창고(health) 다중 컷
class HealthMulticutTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2330h_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_variant_slides_render_distinct_frames(self):
        from PIL import Image
        base_board = health_mod.fallback_board("스쿼트 10주", "squat", 10)
        by = {}
        for sl in base_board["slides"]:
            by.setdefault(sl["type"], sl)
        checks = [("bar", [0, 1, 2]), ("checklist", [0, 1, 2]), ("timeline", [0, 1, 2]),
                  ("line", [0, 1]), ("stick_compare", [0, 1, 2]), ("hook", [0, 1])]
        for t, parts in checks:
            sl = by.get(t)
            self.assertIsNotNone(sl, t)
            raws = []
            for part in parts:
                v = health_mod.variant_slide(sl, part, len(parts),
                                             "10초 내려가고 6세트를 합니다. 무릎은 발끝 방향.")
                if v.get("type") in health_mod.PHOTO_TYPES:
                    v["photo"] = _fake_photo(os.path.join(self.td, "p_%s_%d.jpg" % (t, part)),
                                             seed=part)
                p = os.path.join(self.td, "v_%s_%d.png" % (t, part))
                health_mod.render_still(v, part, len(parts), p)
                with Image.open(p) as im:
                    self.assertEqual(im.size, (1920, 1080))
                raws.append(open(p, "rb").read())
            self.assertEqual(len(set(raws)), len(raws), t)   # 컷마다 다른 그림
        # 사진 슬라이드의 추가 컷은 문장 속 숫자를 큰 글씨로 뽑는다
        v = health_mod.variant_slide(by["hook"], 1, 3, "10초씩 6세트를 매일 합니다.")
        self.assertEqual(v["type"], "photo")
        self.assertIn("10초", v["big"])

    def test_expand_cuts_health_breaks_long_scenes(self):
        n = 17
        texts = ["스쿼트 자세는 무릎과 발끝 방향을 맞춥니다.",
                 "10초 내려가고 1초 멈춥니다.",
                 "10초씩 6세트를 매일 합니다.",
                 "세트 사이 30초 쉬면 충분합니다."]
        narr, sp, scenes = _make_script(n, texts)
        board = health_mod.fallback_board("스쿼트 10주", "squat", n)
        stills = health_mod.build_stills(board, n, self.td, log=lambda *_: None, photos=False)
        for i, scp in enumerate(sp):
            scp["image"] = stills[i]["path"]

        calls = {"n": 0}

        def fake_search(q, s, limit=12, page=1):
            calls["n"] += 1
            out = []
            for k in range(3):
                out.append({"url": "https://upload.wikimedia.org/x/%d_%d_%d.jpg" % (calls["n"], page, k),
                            "title": "squat exercise", "creator": "Kim", "license": "CC BY 4.0",
                            "source": "wikimedia", "page": "https://commons.wikimedia.org/x",
                            "width": 2400, "height": 1600})
            return out

        with mock.patch.object(health_mod, "download_photo",
                               side_effect=lambda u, dest, timeout=25: _fake_photo(dest, seed=abs(hash(u)) % 50)):
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, gap=0.8,
                log=lambda *_: None, searcher=fake_search)
        self.assertEqual(len(plan), len(cuts))
        self.assertGreaterEqual(len(cuts), 40)                        # 17장면 → 40컷 이상
        self.assertLessEqual(max(c["seg"] for c in cuts), mc.MAX_SEG + 1e-6)
        self.assertLessEqual(max(p["duration"] for p in plan), 7.0)   # 컷당 최대 7초 이하
        paths = [c["path"] for c in cuts]
        self.assertEqual(len(set(paths)), len(paths))                 # 연속·전체 동일 이미지 0
        self.assertEqual(info["dupes"], 0)
        self.assertGreater(info["photos"], 0)
        # 장면별 타임라인 보존
        acc = {}
        for c in cuts:
            acc[c["scene"]] = acc.get(c["scene"], 0.0) + c["seg"]
        for i, scp in enumerate(sp):
            self.assertAlmostEqual(acc[i] + 0.8, scp["duration"], places=2)
        self.assertTrue(all(os.path.isfile(p) for p in paths))
        self.assertGreaterEqual(len(info["credits"]), 1)
        self.assertIn("실사", health_mod.cut_summary(info))

    def test_expand_cuts_health_without_photos_still_breaks_scenes(self):
        narr, sp, scenes = _make_script(4, ["스쿼트 자세를 맞춥니다.", "10초씩 6세트를 합니다.",
                                            "무릎은 발끝 방향으로 갑니다."])
        board = health_mod.fallback_board("스쿼트 10주", "squat", 4)
        stills = health_mod.build_stills(board, 4, self.td, log=lambda *_: None, photos=False)
        for i, scp in enumerate(sp):
            scp["image"] = stills[i]["path"]
        with mock.patch.object(health_mod, "download_photo", side_effect=RuntimeError("offline")):
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, gap=0.8,
                log=lambda *_: None, searcher=lambda q, s, limit=12, page=1: [])
        self.assertGreater(len(cuts), 4)
        self.assertEqual(info["dupes"], 0)
        self.assertLessEqual(max(p["duration"] for p in plan), 7.0)
        self.assertEqual(len({c["path"] for c in cuts}), len(cuts))


# ------------------------------------------------------------------ 3. 인포그래픽(infographic) 실사 사진 중심 다중 컷
class InfographicPhotoTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2330i_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _scenes(self, n=15):
        out = []
        keys = ["frost window", "winter door cold", "glass condensation", "thermometer cold",
                "ice crystals window", "snow winter house", "warm room window", "breath steam",
                "frost pattern glass", "cold air floor", "boiler radiator", "insulation wall",
                "morning window light", "water drops glass", "winter street snow"]
        for i in range(n):
            out.append({
                "heading": "장면 %d" % (i + 1), "pointLabel": "서리가 안쪽에 낀다",
                "chapter": "질문" if i < 3 else "원리",
                "summaryCard": {"title": "세 가지 원인", "items": ["찬 공기는 무겁다", "바닥에 머문다", "문틈으로 샌다"]}
                if i == 5 else None,
                "keyword_ko": "성에 창문 겨울", "keyword_en": keys[i % len(keys)],
                "photoQueryEn": keys[i % len(keys)],
                "text": "왜 겨울 아침 현관문을 열면 발목부터 시릴까요? 찬 공기는 아래로 가라앉습니다. "
                        "그래서 발끝 온도가 3도나 낮습니다. 창문 안쪽 유리에 성에가 앉습니다.",
                "imagePromptEn": "a frosty window in winter",
                "shot": "medium",
            })
        return out

    def test_prepare_photo_pool_and_zero_cost(self):
        scenes = self._scenes(3)
        counter = {"n": 0}

        def fake_search(q, s, limit=12, page=1):
            counter["n"] += 1
            return [{"url": "https://upload.wikimedia.org/p/%d_%d.jpg" % (counter["n"], k),
                     "title": "frost on window", "creator": "Kim", "license": "CC BY 4.0",
                     "source": "wikimedia", "page": "https://commons.wikimedia.org/p",
                     "width": 2400, "height": 1600} for k in range(3)]

        with mock.patch.object(health_mod, "download_photo",
                               side_effect=lambda u, dest, timeout=25: _fake_photo(dest, seed=abs(hash(u)) % 50)):
            pool = info_mod.prepare_photo_pool(scenes, self.td, log=lambda *_: None,
                                               searcher=fake_search, preset="science",
                                               title="왜 겨울에 창문 성에가 안쪽에 끼나")
        self.assertEqual(len(pool), 3)
        got = [r for row in pool for r in row]
        self.assertGreaterEqual(len(got), 4)
        self.assertEqual(len({r["url"] for r in got}), len(got))      # 같은 사진 재사용 0
        self.assertTrue(all(os.path.isfile(r["path"]) for r in got))
        self.assertTrue(all(r["credit"] for r in got))
        ph = info_mod.placeholder_images(scenes, pool)
        self.assertEqual(len(ph), 3)
        self.assertEqual(ph[0]["path"], pool[0][0]["path"])
        self.assertIn("실사", info_mod.pool_summary(pool))
        # 무료 사진 검색기는 0원 합법 스톡 소스(health.search_photos)를 쓴다
        self.assertTrue(info_mod.scene_photo_queries(scenes[0], preset="science"))

    def test_diagram_cards_render_and_differ(self):
        from PIL import Image
        paths = []
        for kind, data in (
                ("summary", {"title": "세 가지 원인", "items": ["찬 공기는 무겁다", "바닥에 머문다", "문틈으로 샌다"],
                             "active": 2, "label": "서리가 안쪽에 낀다", "heading": "원리"}),
                ("number", {"number": "영하 57도", "text": "냉동실보다 39도 더 추운 밤",
                            "label": "서리가 안쪽에 낀다", "heading": "원리"}),
                ("point", {"label": "서리가 안쪽에 낀다", "heading": "원리", "sub": "질문",
                           "text": "찬 공기는 아래로 가라앉습니다"})):
            p = os.path.join(self.td, "d_%s.png" % kind)
            info_mod.render_diagram_card(kind, data, p)
            with Image.open(p) as im:
                self.assertEqual(im.size, (1920, 1080))
            paths.append(open(p, "rb").read())
        self.assertEqual(len(set(paths)), 3)
        # 요약 카드 단계(active)가 다르면 그림도 다르다
        a = os.path.join(self.td, "s1.png")
        b = os.path.join(self.td, "s2.png")
        info_mod.render_diagram_card("summary", {"title": "원인", "items": ["하나", "둘", "셋"],
                                                 "active": 1, "label": "핵심"}, a)
        info_mod.render_diagram_card("summary", {"title": "원인", "items": ["하나", "둘", "셋"],
                                                 "active": 3, "label": "핵심"}, b)
        self.assertNotEqual(open(a, "rb").read(), open(b, "rb").read())

    def test_expand_cuts_infographic_5min_photo_first(self):
        from PIL import Image
        scenes = self._scenes(15)
        texts = ["왜 겨울 아침 현관문을 열면 발목부터 시릴까요?", "찬 공기는 아래로 가라앉습니다.",
                 "그래서 발끝 온도가 3도나 낮습니다.", "창문 안쪽 유리에 성에가 앉습니다."]
        narr, sp, _ = _make_script(15, texts)
        counter = {"n": 0}

        def fake_search(q, s, limit=12, page=1):
            counter["n"] += 1
            return [{"url": "https://upload.wikimedia.org/p/%d_%d.jpg" % (counter["n"], k),
                     "title": "frost on window", "creator": "Kim", "license": "CC BY 4.0",
                     "source": "wikimedia", "page": "https://commons.wikimedia.org/p",
                     "width": 2400, "height": 1600} for k in range(3)]

        with mock.patch.object(health_mod, "download_photo",
                               side_effect=lambda u, dest, timeout=25: _fake_photo(dest, seed=abs(hash(u)) % 80)):
            pool = info_mod.prepare_photo_pool(scenes, self.td, log=lambda *_: None,
                                               searcher=fake_search, preset="science", max_cuts=4)
            # 유료·무료 AI 그림 생성기는 절대 불리지 않는다 (0원)
            with mock.patch("engine.images.build_image_plan", side_effect=AssertionError("AI 그림 호출 금지")), \
                    mock.patch("engine.freeimg.generate_raw", side_effect=AssertionError("유료/생성 호출 금지")):
                cuts, plan, info = info_mod.expand_cuts(
                    scenes, narr, sp, pool, self.td, gap=0.8, log=lambda *_: None,
                    preset="science", watermark="역사창고")
        self.assertEqual(len(plan), len(cuts))
        self.assertGreaterEqual(len(cuts), 45)                        # 15장면 → 45컷 이상
        self.assertLessEqual(max(c["seg"] for c in cuts), mc.MAX_SEG + 1e-6)
        self.assertLessEqual(max(p["duration"] for p in plan), 7.0)   # 최대 컷 ≤ 7초
        paths = [c["path"] for c in cuts]
        self.assertEqual(len(set(paths)), len(paths))
        self.assertEqual(info["dupes"], 0)
        self.assertEqual(info["aiImages"], 0)
        # 실사 우선 — 전체 컷의 절반 이상은 실제 사진 컷
        self.assertGreaterEqual(info["photos"], len(cuts) / 2.0)
        self.assertTrue(all(os.path.isfile(p) for p in paths))
        # 타임라인 보존 (장면별 합 = 원래 그림 길이)
        acc = {}
        for c in cuts:
            acc[c["scene"]] = acc.get(c["scene"], 0.0) + c["seg"]
        for i, scp in enumerate(sp):
            self.assertAlmostEqual(acc[i] + 0.8, scp["duration"], places=2)
        # 장면마다 서로 다른 사진으로 바뀐다 (같은 사진이 두 컷에 나오지 않음)
        photo_paths = [c["path"] for c in cuts if c["photo"]]
        self.assertEqual(len(photo_paths), len(set(photo_paths)))
        self.assertGreaterEqual(len(info["credits"]), 1)
        with Image.open(paths[0]) as im:
            self.assertEqual(im.size, (1920, 1080))
        # 실제로 컷마다 화면이 다른지 — 연속 두 컷의 픽셀 비교
        a = Image.open(paths[0]).convert("RGB").resize((64, 36))
        b = Image.open(paths[1]).convert("RGB").resize((64, 36))
        diff = sum(abs(x[0] - y[0]) + abs(x[1] - y[1]) + abs(x[2] - y[2])
                   for x, y in zip(a.getdata(), b.getdata()))
        self.assertGreater(diff, 500)
        self.assertIn("실사", info_mod.cut_summary(info))
        self.assertIn("연속 중복 0건", info_mod.cut_summary(info))

    def test_expand_cuts_infographic_no_photos_uses_diagrams(self):
        scenes = self._scenes(3)
        narr, sp, _ = _make_script(3, ["찬 공기는 무겁습니다.", "바닥에 머뭅니다.", "문틈으로 샙니다."])
        cuts, plan, info = info_mod.expand_cuts(
            scenes, narr, sp, [[], [], []], self.td, gap=0.8, log=lambda *_: None, preset="science")
        self.assertGreater(len(cuts), 3)
        self.assertEqual(info["photos"], 0)
        self.assertEqual(info["dupes"], 0)
        self.assertLessEqual(max(p["duration"] for p in plan), 7.0)
        self.assertEqual(len({c["path"] for c in cuts}), len(cuts))

    def test_server_photo_first_wiring(self):
        srv = _server()
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("info_mod.prepare_photo_pool", "info_mod.placeholder_images",
                  "info_mod.expand_cuts", "health_mod.expand_cuts", "infoPhotoFirst",
                  "infographicPhotoCredits", "healthCuts", "infographicCuts",
                  "info_mod.cut_summary", "health_mod.cut_summary"):
            self.assertIn(w, src, w)
        # 인포그래픽도 설명란에 실사 사진 출처를 넣는다
        d = srv._description_text({"description": "설명", "photoCredits": ["Frost window · Kim · CC BY 4.0 · Wikimedia Commons"]},
                                  [], {"pages": []}, None, mode="infographic")
        self.assertIn("실사 사진 출처", d)
        self.assertIn("Wikimedia Commons", d)
        d2 = srv._description_text({"description": "설명"}, [], {"pages": []}, None, mode="infographic")
        self.assertNotIn("실사 사진 출처", d2)

    def test_plan_prompt_asks_real_photo_query(self):
        p = info_mod.plan_prompt("자료", "왜 겨울에 창문 성에가 안쪽에 끼나", 5, 15, preset="science")
        self.assertIn("photoQueryEn", p)
        self.assertIn("실사 사진 중심", p)
        reply = json.dumps({
            "title": "왜 겨울 창문 성에가 안쪽에 낄까?", "hook": "왜일까요?",
            "scenes": [{"heading": "현관문 앞", "pointLabel": "발목부터 시리다", "chapter": "질문",
                        "summaryCard": None, "keyword_ko": "성에", "keyword_en": "frost window",
                        "photoQueryEn": "frost window glass", "shot": "wide establishing",
                        "imagePromptEn": "a frosty window in winter"}],
        })

        class G:
            def generate(self, prompt, **kw):
                return reply

        plan = script_mod.plan_scenes(G(), "자료", "왜 성에가 끼나", 5, 1,
                                      log=lambda *_: None, mode="infographic", preset="science")
        self.assertEqual(plan["scenes"][0]["photoQueryEn"], "frost window glass")


# ------------------------------------------------------------------ 4. Gemini 성우 AI 티 제거
class VoiceNaturalTest(unittest.TestCase):
    def test_style_doc_is_natural_talking_not_reading(self):
        low = gtts_mod.STYLE_DOC.lower()
        for w in ("low-pitched", "calm", "documentary", "steady natural pace", "no excitement"):
            self.assertIn(w, low, w)                 # 기존 기준 유지
        self.assertNotIn("slow", low)
        self.assertIn("natural falling intonation", low)
        self.assertIn("breaths", low)
        self.assertIn("not reading aloud", low)
        self.assertIn("낮고 차분", gtts_mod.STYLE_DOC_KO)
        self.assertIn("정속", gtts_mod.STYLE_DOC_KO)
        self.assertIn("숨", gtts_mod.STYLE_DOC_KO)
        self.assertEqual(gtts_mod.style_text({"mode": "infographic"}),
                         gtts_mod.style_text({"mode": "history"}))
        self.assertNotIn("slow", gtts_mod.style_text({"mode": "health"}).lower())

    def test_gemini_units_group_sentences_for_one_breath(self):
        text = "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다. 네 번째 문장입니다."
        units = speech_mod.gemini_units(text)
        self.assertEqual(len(units), 2)                # 3문장 + 1문장 묶음
        self.assertIn("첫 문장입니다.", units[0])
        self.assertIn("세 번째 문장입니다.", units[0])
        self.assertEqual(units[1], "네 번째 문장입니다.")
        for u in units:
            self.assertLessEqual(len(u), speech_mod.GEMINI_UNIT_CHARS + 20)
        long_sentence = ("아주 긴 문장 하나가 쉼표로 이어지며 계속 길어집니다, " * 8) + "끝입니다."
        for u in speech_mod.gemini_units(long_sentence):
            self.assertLessEqual(len(u), speech_mod.GEMINI_UNIT_CHARS)

    def test_pause_for_units_follows_punctuation_025_to_05(self):
        self.assertAlmostEqual(speech_mod.pause_for_units("문장입니다."), 0.30, places=2)
        self.assertAlmostEqual(speech_mod.pause_for_units("질문입니까?"), 0.38, places=2)
        self.assertAlmostEqual(speech_mod.pause_for_units("여운입니다…"), 0.50, places=2)
        self.assertAlmostEqual(speech_mod.pause_for_units("보통 말"), 0.25, places=2)
        for t in ("문장.", "질문?", "느낌!", "여운…", "말"):
            p = speech_mod.pause_for_units(t)
            self.assertGreaterEqual(p, 0.25)
            self.assertLessEqual(p, 0.50)

    def _run_narration(self, synth, settings=None):
        td = tempfile.mkdtemp(prefix="hm2330v_")
        lists = []
        old = (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
               speech_mod._concat_wav, speech_mod.run, gtts_mod.synthesize)
        try:
            def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
                           voice="", only_model="", used=None):
                if isinstance(used, dict):
                    used.update({"model": only_model or "gemini-3.8-flash-tts",
                                 "voice": voice or "Charon"})
                return synth(text, out_path, voice)

            def fake_silence(path, seconds, ffmpeg):
                with open(path, "wb") as f:
                    f.write(b"sil")

            def fake_to_wav(src, dst, ffmpeg):
                with open(dst, "wb") as f:
                    f.write(b"wav" + b"0" * 3000)

            def fake_concat(list_path, out_path, ffmpeg):
                with open(list_path, encoding="utf-8") as f:
                    lists.append((os.path.basename(list_path), f.read()))
                with open(out_path, "wb") as f:
                    f.write(b"wav" * 1000)

            speech_mod.probe_duration = lambda p, fp: 2.5
            speech_mod._silence = fake_silence
            speech_mod._to_wav = fake_to_wav
            speech_mod._concat_wav = fake_concat
            speech_mod.run = lambda *a, **k: None
            gtts_mod.synthesize = fake_synth
            scenes = [{"text": "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다. 네 번째 문장입니다.",
                       "heading": "장면 1"}]
            s = {"geminiKeys": ["k1"], "mode": "history", "geminiUseKoVoice": False}
            if settings:
                s.update(settings)
            got = speech_mod.build_narration(scenes, td, s, log=lambda *_: None)
            return got, lists, td
        finally:
            (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
             speech_mod._concat_wav, speech_mod.run, gtts_mod.synthesize) = old

    def test_build_narration_gemini_groups_and_pauses(self):
        calls = []

        def synth(text, out_path, voice):
            calls.append(text)
            with open(out_path, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        got, lists, td = self._run_narration(synth)
        try:
            self.assertEqual(got["engine"], "gemini")
            # v2.3.81(재배포) — 앞에 모델 고르기 1회(_pick_)가 붙는다: 1 + 4문장 → 2묶음(3+1)
            self.assertEqual(len(calls), 3)
            scene_list = [txt for name, txt in lists if name.startswith("scene_")]
            self.assertIn("_pause030.wav", scene_list[0])    # 묶음 사이 0.30초 미세 무음
            # 문장 4개의 시각이 각각 남는다 (자막·컷 분할용)
            sens = got["scenes"][0]["sentences"]
            self.assertEqual(len(sens), 4)
            self.assertEqual(sens[0]["text"], "첫 문장입니다.")
            self.assertEqual(sens[1]["text"], "두 번째 문장입니다.")
            self.assertLess(sens[0]["end"], sens[1]["end"])
            self.assertLess(sens[1]["end"], sens[2]["end"])
            self.assertLess(sens[2]["end"], sens[3]["end"])
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_build_narration_gemini_retries_once_before_edge_fallback(self):
        state = {"n": 0}

        def flaky(text, out_path, voice):
            state["n"] += 1
            if state["n"] == 1:
                raise gtts_mod.GeminiTTSError("일시 오류", status=503)
            with open(out_path, "wb") as f:
                f.write(b"wav" + b"0" * 3000)

        logs = []
        td = tempfile.mkdtemp(prefix="hm2330v2_")
        old = (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
               speech_mod._concat_wav, speech_mod.run, gtts_mod.synthesize)
        try:
            def fake_silence(path, seconds, ffmpeg):
                with open(path, "wb") as f:
                    f.write(b"sil")

            def fake_concat(list_path, out_path, ffmpeg):
                with open(out_path, "wb") as f:
                    f.write(b"wav" * 1000)

            speech_mod.probe_duration = lambda p, fp: 2.5
            speech_mod._silence = fake_silence
            speech_mod._to_wav = lambda src, dst, ffmpeg: open(dst, "wb").write(b"wav" + b"0" * 3000)
            speech_mod._concat_wav = fake_concat
            speech_mod.run = lambda *a, **k: None

            def fake_synth(text, out_path, settings=None, ffmpeg=None, log=None,
                           free_only=False, voice="", only_model="", used=None):
                if isinstance(used, dict):
                    used.update({"model": only_model or "gemini-3.8-flash-tts",
                                 "voice": voice or "Charon"})
                return flaky(text, out_path, voice)
            gtts_mod.synthesize = fake_synth
            _old_wait = speech_mod.GEMINI_LOCKED_WAIT
            speech_mod.GEMINI_LOCKED_WAIT = 0.01
            scenes = [{"text": "첫 문장입니다. 두 번째 문장입니다.", "heading": "장면 1"}]
            try:
                got = speech_mod.build_narration(
                    scenes, td, {"geminiKeys": ["k1"], "mode": "history", "geminiUseKoVoice": False},
                    log=lambda m: logs.append(str(m)))
            finally:
                speech_mod.GEMINI_LOCKED_WAIT = _old_wait
            self.assertEqual(got["engine"], "gemini")        # 바로 edge 로 떨어지지 않는다
            # v2.3.81(재배포) — 한 번 실패한 모델 대신 다른 모델 하나를 골라 고정(고르기 1 + 그 모델로 문단 2번)
            self.assertEqual(state["n"], 3)
            self.assertTrue(any("모델" in m and ("고릅니다" in m or "고정" in m) for m in logs), logs)
        finally:
            (speech_mod.probe_duration, speech_mod._silence, speech_mod._to_wav,
             speech_mod._concat_wav, speech_mod.run, gtts_mod.synthesize) = old
            shutil.rmtree(td, ignore_errors=True)

    def test_style_annotation_400_remembers_minimal_body(self):
        calls = []

        class Resp:
            pass

        import base64
        wav_b64 = base64.b64encode(b"RIFF" + b"\x00" * 1300).decode("ascii")

        def fake_post(path, payload, key, timeout=90):
            calls.append(payload)
            if "annotations" in json.dumps(payload, ensure_ascii=False):
                raise gtts_mod.GeminiTTSError("Speech metadata is not supported for this model", status=400)
            return {"steps": [{"type": "model_output", "content": [{"data": wav_b64}]}]}
        gtts_mod._NO_STYLE_MODELS.discard(gtts_mod.PRIMARY_MODEL)
        td = tempfile.mkdtemp(prefix="hm2330v3_")
        try:
            with mock.patch.object(gtts_mod, "_post", side_effect=fake_post), \
                    mock.patch.object(gtts_mod, "save_audio", side_effect=lambda raw, out, ffmpeg=None: out):
                with mock.patch.object(gtts_mod, "key_pool", return_value=["k1"]), \
                        mock.patch.object(gtts_mod, "_keys_for_try", return_value=["k1"]):
                    gtts_mod.synthesize("문장입니다.", os.path.join(td, "a.wav"), {"geminiKeys": ["k1"]})
                    n_first = len(calls)
                    gtts_mod.synthesize("문장입니다.", os.path.join(td, "b.wav"), {"geminiKeys": ["k1"]})
            self.assertIn(gtts_mod.PRIMARY_MODEL, gtts_mod._NO_STYLE_MODELS)
            self.assertEqual(n_first, 2)                     # 주석 본문 400 → 본문만 한 번 더
            self.assertEqual(len(calls), 3)                  # 다음 호출은 바로 본문만
            self.assertNotIn("annotations", json.dumps(calls[-1], ensure_ascii=False))
        finally:
            gtts_mod._NO_STYLE_MODELS.discard(gtts_mod.PRIMARY_MODEL)
            shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
