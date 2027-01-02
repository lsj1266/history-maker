# -*- coding: utf-8 -*-
"""v2.3.88 — 🖼 시니어 인생사연: 고화질 실사 사진 · 대사 연관 피사체 · 2K(2560×1440) · 건강 문구 제거 (0원).

    python -m unittest tests.test_v2388 -v

  · 실사 사진 우선(최소 가로 1920px) · 저해상도 무료 AI 폴백 금지
  · 대사·키워드 → 구체 사물·행동 검색어 (빈 방·빈 창가 금지 · 빈 공간 ≤15% · 연속 0회)
  · 2K QHD 2560×1440 렌더(lanczos · maxrate 28M) + 시니어 기본 2K
  · story 설명란에서 옛 건강 채널 면책 문구 제거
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import senior_photos as sp                   # noqa: E402
from engine import story as story_mod                    # noqa: E402
from engine import version as version_mod                # noqa: E402
from engine import video as video_mod                    # noqa: E402
from engine import audiobook as ab_mod                   # noqa: E402
from engine import speech as speech_mod                  # noqa: E402
from engine import remote_cmd as rc_mod                  # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _load_server(modname="srv_v2388"):
    import importlib.util
    spec = importlib.util.spec_from_file_location(modname, os.path.join(ROOT, "서버.py"))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[modname] = mod
    spec.loader.exec_module(mod)
    return mod


def _jpeg(path, size=(640, 360), base=(150, 142, 130), seed=0):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, base)
    d = ImageDraw.Draw(im)
    d.rectangle([20 + seed * 3, 20, 260, 240], fill=(min(255, base[0] + 60), base[1], base[2]))
    d.ellipse([300, 80, 420 + seed, 200], fill=(90, 100, 130))
    im.save(path, quality=92)
    return path


class VersionContractTest(unittest.TestCase):
    def test_version_is_2388_everywhere(self):
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 88))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])
        self.assertIn("## v2.3.88 자세히", _read("README_사용법.md"))
        notes = v.get("notes") or ""
        for word in ("실사", "1920", "2560", "빈 공간", "의학적 진단"):
            self.assertIn(word, notes, word)


class SubjectQueryTest(unittest.TestCase):
    def test_retirement_scene_yields_concrete_queries(self):
        sc = {"heading": "거실 식탁 위",
              "text": "퇴직금 3억 원을 통장에서 다 빼서 아들 딸에게 나눠 주었습니다. 영수증도 없었습니다.",
              "imagePromptEn": "empty room, sunlit window, distant silhouette"}
        qs = sp.queries_for_scene(sc, 0, title="퇴직금 나눠주고 아내가 쓰러진 날")
        joined = " | ".join(qs)
        for word in ("retirement", "korean won", "receipt"):
            self.assertIn(word, joined, word)
        for bad in sp.EMPTY_SPACE_QUERY_WORDS:
            self.assertNotIn(bad, joined.lower(), bad)

    def test_hospital_and_phone_scene(self):
        sc = {"heading": "응급실",
              "text": "아내가 쓰러져 119 구급차를 불렀고 병원 응급실에서 약을 받았습니다. "
                      "전화기를 들었지만 자식은 받지 않았습니다."}
        qs = sp.queries_for_scene(sc, 3)
        joined = " | ".join(qs)
        for word in ("ambulance", "hospital", "medicine", "smartphone", "family"):
            self.assertIn(word, joined, word)

    def test_queries_are_diverse_and_never_empty_space(self):
        voice = ("퇴직금 통장 아내 병원 전화기 식탁", "아버지 응급실 약 자식 현관 아파트",
                 "서류 도장 지갑 공원 시장 버스", "장례 편지 카페 시골 대출 보험")
        scenes = [{"heading": "장면 %d" % i, "text": voice[i % len(voice)]} for i in range(12)]
        all_q = [sp.queries_for_scene(s, i) for i, s in enumerate(scenes)]
        firsts = [q[0] for q in all_q]
        self.assertGreaterEqual(len(set(firsts)), 4)       # 장면 번호에 따라 시작 검색어가 돌아간다
        for qs in all_q:
            for q in qs:
                self.assertFalse(sp.is_empty_space_query(q), q)
        flat = {q for qs in all_q for q in qs}
        self.assertGreaterEqual(len(flat), 20)

    def test_generic_pool_is_concrete(self):
        for q in sp.GENERIC_QUERIES:
            self.assertFalse(sp.is_empty_space_query(q), q)
            self.assertNotIn("empty", q.lower())
            self.assertNotIn("window", q.lower())


class EmptySpaceGuardTest(unittest.TestCase):
    def test_record_and_query_detection(self):
        self.assertTrue(sp.is_empty_space_record({"title": "Empty room with sunlit window"}))
        self.assertTrue(sp.is_empty_space_record({"tags": "blank wall, nobody"}))
        self.assertTrue(sp.is_empty_space_query("empty hallway"))
        self.assertFalse(sp.is_empty_space_record({"title": "hospital corridor with chairs"}))
        self.assertFalse(sp.is_empty_space_record({"title": "bankbook and cash on desk"}))

    def test_report_flags_consecutive_and_ratio(self):
        recs = [{"emptySpace": False} for _ in range(10)]
        recs[2]["emptySpace"] = True
        recs[3]["emptySpace"] = True
        recs[7]["emptySpace"] = True
        rep = sp.empty_space_report(recs)
        self.assertFalse(rep["ok"])
        self.assertEqual(rep["count"], 3)
        self.assertEqual(rep["consecutiveCount"], 1)
        self.assertIn(4, rep["consecutiveScenes"])
        self.assertTrue(rep["over"])
        ok_recs = [{"emptySpace": i == 5} for i in range(10)]
        self.assertTrue(sp.empty_space_report(ok_recs)["ok"])

    def test_empty_allowed_consecutive_zero_and_cap_15(self):
        # 연속 불가
        self.assertFalse(sp.empty_allowed(0, 20, 1, True))
        # 20장의 15% = 3장까지
        self.assertTrue(sp.empty_allowed(2, 20, 3, False))
        self.assertFalse(sp.empty_allowed(3, 20, 4, False))
        # 75장 → 11장까지
        self.assertTrue(sp.empty_allowed(10, 75, 20, False))
        self.assertFalse(sp.empty_allowed(11, 75, 20, False))


class BuildSeniorPhotosTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2388_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _fake_quality(self, dims_by_url=None, default=(1920, 1080)):
        def q(path):
            w, h = default
            base = os.path.basename(path)
            for key, dims in (dims_by_url or {}).items():
                if key in base:
                    w, h = dims
            return {"ok": True, "reason": "", "width": w, "height": h, "sharp": 6.0,
                    "spread": 40.0, "luma": 140.0}
        return q

    def _fake_downloader(self, calls):
        def dl(url, dest):
            calls.append(url)
            with open(dest, "wb") as f:
                f.write((str(url) + "|").encode("utf-8") * 200)
            return dest
        return dl

    def _cand(self, url, w=1920, h=1080, title="bankbook cash", tags="money", cid=None):
        return {"url": url, "width": w, "height": h, "title": title, "tags": tags,
                "id": cid or url.split("/")[-1], "source": "pixabay", "license": "Pixabay License",
                "creator": "tester", "page": "https://pixabay.com/x"}

    def test_hires_preferred_and_no_duplicates(self):
        def searcher(q, settings, limit=15):
            return [self._cand("https://img/%s_%d.jpg" % ("q", k), 1920, 1080,
                               title="bankbook cash %d" % k, cid="%s-%d" % (q, k))
                    for k in range(6)]

        scenes = [{"heading": "장면 %d" % i, "text": "퇴직금 통장"} for i in range(3)]
        out = sp.build_senior_photos(scenes, {}, self.td, {}, log=lambda *_: None,
                                     searcher=searcher,
                                     downloader=self._fake_downloader([]),
                                     quality_fn=self._fake_quality())
        self.assertEqual(len(out), 3)
        self.assertTrue(all(r and r["quality"] == "hires" for r in out))
        urls = [r["url"] for r in out]
        self.assertEqual(len(urls), len(set(urls)))
        self.assertTrue(all(r["source"] == "pixabay" and r["stock"] for r in out))
        self.assertTrue(all(r["width"] == 1920 for r in out))
        self.assertTrue(all(os.path.isfile(r["path"]) for r in out))

    def test_lowres_fallback_used_only_when_hires_missing(self):
        def searcher(q, settings, limit=15):
            return [self._cand("https://img/low_%s_%d.jpg" % (q.replace(" ", "_"), k),
                               1280, 720, title="cash", cid="low-%s-%d" % (q, k))
                    for k in range(4)]

        out = sp.build_senior_photos([{"heading": "x", "text": "퇴직금"}], {}, self.td, {},
                                     log=lambda *_: None, searcher=searcher,
                                     downloader=self._fake_downloader([]),
                                     quality_fn=self._fake_quality(default=(1280, 720)))
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["quality"], "fallback")

    def test_small_or_unsharp_photo_is_rejected(self):
        # 후보 메타가 1280 미만이면 다운로드조차 하지 않는다
        self.assertFalse(sp._cand_dims_ok({"url": "https://img/a.jpg", "width": 1024, "height": 640}))
        self.assertFalse(sp._cand_dims_ok({"url": "https://img/a.png", "width": 1080, "height": 1920}))
        self.assertTrue(sp._cand_dims_ok({"url": "https://img/a.jpg", "width": 1920, "height": 1080}))
        # 실제 사진 품질 — 작은 사진은 lowres
        small = _jpeg(os.path.join(self.td, "small.jpg"), size=(640, 360))
        q = sp.photo_quality(small)
        self.assertFalse(q["ok"])
        self.assertEqual(q["reason"], "lowres")

    def test_empty_space_only_candidates_respect_guard(self):
        def searcher(q, settings, limit=15):
            return [self._cand("https://img/e_%s_%d.jpg" % (q.replace(" ", "_"), k), 1920, 1080,
                               title="empty room blank wall", tags="empty room",
                               cid="e-%s-%d" % (q, k))
                    for k in range(3)]

        scenes = [{"heading": "장면 %d" % i, "text": "퇴직금"} for i in range(10)]
        out = sp.build_senior_photos(scenes, {}, self.td, {}, log=lambda *_: None,
                                     searcher=searcher,
                                     downloader=self._fake_downloader([]),
                                     quality_fn=self._fake_quality())
        got = [r for r in out if r]
        self.assertEqual(len(got), 1)                 # 10장의 15% = 1장까지만 빈 공간 허용
        self.assertTrue(got[0]["emptySpace"])
        self.assertFalse(any(out[i] and out[i - 1] for i in range(1, len(out)) if out[i] and out[i].get("emptySpace")))

    def test_missed_scene_is_none_not_ai(self):
        def searcher(q, settings, limit=15):
            return []

        out = sp.build_senior_photos([{"heading": "x"}], {}, self.td, {},
                                     log=lambda *_: None, searcher=searcher,
                                     downloader=self._fake_downloader([]),
                                     quality_fn=self._fake_quality())
        self.assertEqual(out, [None])


class SeniorPlanWiringTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2388w_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_build_image_plan_senior_uses_stock_not_ai(self):
        from engine import images as img_mod
        scenes = [{"heading": "장면 %d" % i, "text": "퇴직금 통장", "imagePromptEn": "empty room"}
                  for i in range(2)]
        paths = [_jpeg(os.path.join(self.td, "p%d.jpg" % i), seed=i) for i in range(2)]
        recs = [{"path": paths[i], "source": "pixabay", "stock": True, "engine": "photo",
                 "credit": "tester", "license": "Pixabay License", "title": "t%d" % i,
                 "page": "https://pixabay.com/%d" % i, "query": "bankbook", "width": 1920,
                 "height": 1080, "quality": "hires", "emptySpace": False}
                for i in range(2)]
        calls = {"ai": 0}

        def boom(*a, **k):
            calls["ai"] += 1
            raise AssertionError("시니어 사연은 AI 그림 폴백 금지")

        old = (img_mod._hf_images, img_mod._free_ai_images, sp.build_senior_photos)
        img_mod._hf_images, img_mod._free_ai_images = boom, boom
        sp.build_senior_photos = lambda *a, **k: [dict(r) for r in recs]
        try:
            out = img_mod.build_image_plan(
                scenes, {"title": "t"}, self.td, log=lambda *_: None,
                settings={"imageEngine": "free", "hfToken": "hf_tok", "mode": "story",
                          "storyPreset": "senior", "layout": "photo"})
        finally:
            img_mod._hf_images, img_mod._free_ai_images, sp.build_senior_photos = old
        self.assertEqual(calls["ai"], 0)
        self.assertEqual(len(out), 2)
        self.assertEqual([r["source"] for r in out], ["pixabay", "pixabay"])
        src = _read(os.path.join("engine", "images.py"))
        for tok in ("senior_photos", "build_senior_photos", "senior_photo_mode",
                    "regen_bright", "실사 사진 재채우기"):
            self.assertIn(tok, src, tok)

    def test_unique_fill_for_senior_never_calls_ai(self):
        from engine import images as img_mod
        calls = {"ai": 0}

        def boom(*a, **k):
            calls["ai"] += 1
            raise AssertionError("AI 금지")

        old = (img_mod._hf_images, img_mod._free_ai_images, sp.fill_one, img_mod.generate_free_ai_image)
        img_mod._hf_images, img_mod._free_ai_images = boom, boom
        img_mod.generate_free_ai_image = boom
        sp.fill_one = lambda *a, **k: None
        try:
            rec = img_mod._unique_fill_one(0, {"heading": "x"}, "", {}, self.td, img_mod.ImageLedger(),
                                           lambda *_: None, None, "hf_tok", {}, "story", "senior")
        finally:
            (img_mod._hf_images, img_mod._free_ai_images, sp.fill_one,
             img_mod.generate_free_ai_image) = old
        self.assertIsNone(rec)
        self.assertEqual(calls["ai"], 0)


class TwoKRenderTest(unittest.TestCase):
    def test_render_size_defaults_to_2k_for_senior_only(self):
        self.assertEqual(video_mod.render_size_for({}, "story", "senior"), (2560, 1440))
        self.assertEqual(video_mod.render_size_for({}, "story", story_mod.SENIOR_PRESET), (2560, 1440))
        self.assertIsNone(video_mod.render_size_for({}, "story", "issue"))
        self.assertIsNone(video_mod.render_size_for({}, "history", ""))
        self.assertIsNone(video_mod.render_size_for({}, "health", "squat"))
        self.assertEqual(video_mod.render_size_for({"renderQuality": "4k"}, "story", "senior"), (3840, 2160))
        self.assertIsNone(video_mod.render_size_for({"renderQuality": "1080p"}, "story", "senior"))
        self.assertEqual(video_mod.render_size_for({"videoQuality": "2k"}, "history", ""), (2560, 1440))

    def test_2k_bitrate_is_higher_than_1080p(self):
        self.assertEqual(video_mod.encode_bitrate_for(1920, 1080), ("16M", "32M"))
        self.assertEqual(video_mod.encode_bitrate_for(2560, 1440), ("28M", "56M"))
        self.assertEqual(video_mod.encode_bitrate_for(3840, 2160), ("45M", "90M"))
        self.assertEqual(video_mod.ENCODE_CRF, "16")

    def test_image_filter_upscales_with_lanczos_to_2k(self):
        f = video_mod._image_filter(0, 25, 4.0, 2560, 1440, 2730, 1536, "null", motion=True)
        self.assertIn("flags=lanczos", f)
        self.assertIn("s=2560x1440", f)
        self.assertIn("zoompan", f)

    def test_video_module_wires_2k_encode(self):
        src = _read(os.path.join("engine", "video.py"))
        for tok in ("encode_bitrate_for(w, h)", "maxrate=enc_maxrate", "QUALITY_2K",
                    "encode_bitrate_for(2560, 1440)" if False else "28M"):
            self.assertIn(tok, src, tok)
        srv = _read("서버.py")
        self.assertIn("video_mod.render_size_for(s, mode, preset)", srv)
        self.assertIn("size=_render_size", srv)


class HealthDisclaimerRemovedTest(unittest.TestCase):
    HEALTH = "이 영상은 참고용 건강·생활 정보이며 의학적 진단·치료를 대신하지 않습니다."

    def test_scrub_removes_only_health_line(self):
        self.assertTrue(story_mod.is_health_disclaimer_text(self.HEALTH))
        text = "사연 설명입니다.\n\n" + self.HEALTH + "\n\n" + story_mod.SENIOR_NOTICE
        out = story_mod.scrub_health_disclaimer(text)
        self.assertNotIn("의학적 진단", out)
        self.assertNotIn("참고용 건강", out)
        self.assertIn("사연 설명입니다.", out)
        self.assertIn(story_mod.SENIOR_NOTICE, out)

    def test_description_text_for_story_has_no_health_disclaimer(self):
        srv = _load_server("srv_v2388_d")
        meta = {"description": "사연 소개", "title": "퇴직금 사연", "topic": "퇴직금",
                "preset": "senior", "hashtags": ["#인생사연"], "tags": ["퇴직금"],
                "channelDisclaimer": self.HEALTH}
        desc = srv._description_text(meta, [{"t": 0, "label": "시작"}], {"pages": []}, None,
                                     mode="story")
        self.assertNotIn("의학적 진단", desc)
        self.assertNotIn("참고용 건강", desc)
        self.assertIn(story_mod.SENIOR_NOTICE, desc)

    def test_server_wiring_blocks_channel_disclaimer_for_story(self):
        srv = _read("서버.py")
        self.assertIn('if _ch and _ch.get("disclaimer") and not story_mod.is_story(mode):', srv)
        self.assertIn("meta[\"description\"] = story_mod.scrub_health_disclaimer(", srv)
        self.assertIn("story_mod.is_health_disclaimer_text(t)", srv)

    def test_story_ai_notice_keeps_senior_notice(self):
        self.assertEqual(story_mod.notices("story", preset="senior"), [story_mod.SENIOR_NOTICE])
        self.assertNotIn("의학적 진단", story_mod.SENIOR_NOTICE)


class AudiobookLayoutTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2388ab_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_is_audiobook_default_for_senior_only(self):
        self.assertTrue(ab_mod.is_audiobook("story", "senior"))
        self.assertTrue(ab_mod.is_audiobook("story", "senior", {}))
        self.assertFalse(ab_mod.is_audiobook("story", "senior", {"layout": "photo"}))
        self.assertFalse(ab_mod.is_audiobook("story", "issue"))
        self.assertTrue(ab_mod.is_audiobook("story", "issue", {"layout": "audiobook"}))
        self.assertFalse(ab_mod.is_audiobook("history", "", {"layout": "scenes"}))

    def test_key_scene_indices_spread_to_24(self):
        # v2.3.90 — 액자 카드 9 → 24장 (고유 실사 15~25장 이상)
        self.assertEqual(ab_mod.CARD_COUNT, 24)
        self.assertGreaterEqual(ab_mod.CARD_MIN_COUNT, 15)
        for n in (75, 60, 45, 30, 12):
            ks = ab_mod.key_scene_indices(n)
            self.assertGreaterEqual(len(ks), 1)
            self.assertLessEqual(len(ks), min(24, n))
            if n >= 40:
                self.assertEqual(len(ks), 24)
            self.assertEqual(ks, sorted(set(ks)))
            self.assertEqual(ks[0], 0)
            self.assertEqual(ks[-1], n - 1)
            for a, b in zip(ks, ks[1:]):
                self.assertGreater(b, a)
        ks75 = ab_mod.key_scene_indices(75, 24)
        self.assertEqual(len(ks75), 24)
        self.assertLessEqual(max(b - a for a, b in zip(ks75, ks75[1:])), 6)

    def test_background_rotates_four(self):
        # v2.3.90 — 배경 1~2장으로 전체를 덮지 않는다: 4장을 고르게 돌려 쓴다
        self.assertEqual(len(ab_mod.BACKGROUND_QUERY_SETS), 4)
        idxs = [ab_mod.background_index_for(i, 75) for i in range(75)]
        self.assertEqual(idxs[0], 0)
        self.assertEqual(idxs[-1], 3)
        switches = sum(1 for a, b in zip(idxs, idxs[1:]) if a != b)
        self.assertEqual(switches, 3)

    def test_waveform_geometry_and_cmd(self):
        ww, wh, y = video_mod.waveform_geometry(2560, 1440)
        self.assertGreater(ww, 1000)
        self.assertGreaterEqual(wh, 26)
        self.assertLessEqual(y + wh, 1440)
        self.assertGreaterEqual(y, 1352)              # 자막 박스(아래 1352) 아래
        g = video_mod.waveform_graph(2560, 1440)
        self.assertIn("showwaves", g)
        self.assertIn("overlay", g)
        self.assertIn("colorkey", g)
        cmd = video_mod.waveform_cmd("ffmpeg", "in.mp4", "a.wav", "out.mp4", w=2560, h=1440)
        self.assertIn("libx264", cmd)
        self.assertIn("copy", cmd)
        self.assertIn("28M", cmd)
        src = _read(os.path.join("engine", "video.py"))
        for tok in ("waveform_cmd(", "waveform_graph(", "def render(", "waveform=False"):
            self.assertIn(tok, src, tok)

    def test_to_2k_and_compose_card_make_2560x1440(self):
        from PIL import Image
        bg = _jpeg(os.path.join(self.td, "bg.jpg"), size=(1280, 853), base=(210, 195, 170))
        ph = _jpeg(os.path.join(self.td, "ph.jpg"), size=(1280, 853), base=(140, 150, 170), seed=2)
        bg2k = os.path.join(self.td, "bg_2k.jpg")
        ab_mod.to_2k(bg, bg2k)
        with Image.open(bg2k) as im:
            self.assertEqual(im.size, (2560, 1440))
        card = os.path.join(self.td, "card.jpg")
        ab_mod.compose_card(bg2k, ph, card)
        with Image.open(card) as im:
            self.assertEqual(im.size, (2560, 1440))
            # 액자 카드가 들어간 자리와 아래 자막 자리(비움) 확인
            px = im.convert("L").getpixel((1280, 600))
            self.assertGreater(px, 40)

    def _fake_quality(self):
        def q(path):
            base = os.path.basename(path)
            if base.startswith("bg_") and "2k" in base:
                from PIL import Image
                with Image.open(path) as im:
                    w, h = im.size
                return {"ok": True, "reason": "", "width": w, "height": h, "sharp": 5.0,
                        "spread": 40.0, "luma": 150.0}
            return {"ok": True, "reason": "", "width": 1280, "height": 853, "sharp": 6.0,
                    "spread": 40.0, "luma": 150.0}
        return q

    def test_build_audiobook_images_structure(self):
        from PIL import Image
        def searcher(q, settings, limit=15):
            slug = q.replace(" ", "_")
            return [{"url": "https://img/%s_%d.jpg" % (slug, k), "width": 1280, "height": 853,
                     "title": "%s %d" % (q, k), "tags": q, "id": "%s-%d" % (q, k),
                     "source": "pixabay", "license": "Pixabay License", "creator": "t",
                     "page": "https://pixabay.com/x"} for k in range(20)]

        def dl(url, dest):
            # 진짜 사진 파일을 만든다(합성·2K 변환용) — URL 마다 바이트가 달라야 중복 해시로 버려지지 않는다
            _jpeg(dest, size=(1280, 853), base=(160, 150, 140), seed=abs(hash(url)) % 5)
            with open(dest, "ab") as f:
                f.write(str(url).encode("utf-8"))
            return dest

        scenes = [{"heading": "장면 %d" % i, "text": "통장 병원 약 전화기 식탁"} for i in range(20)]
        stats = {}
        out = ab_mod.build_audiobook_images(scenes, {}, self.td, {}, log=lambda *_: None,
                                            stats=stats, plan={"title": "t"}, searcher=searcher,
                                            downloader=dl, quality_fn=self._fake_quality())
        self.assertEqual(len(out), 20)
        roles = [r.get("audiobookRole") for r in out]
        # v2.3.90 — 액자 카드 최소 15장(20장면 중 15장) + 배경 4장
        self.assertGreaterEqual(roles.count("key"), 15)
        self.assertLessEqual(roles.count("key"), 24)
        self.assertGreaterEqual(roles.count("background"), 1)
        bg_paths = {r["path"] for r in out if r.get("audiobookRole") == "background"}
        self.assertLessEqual(len(bg_paths), 4)
        key_paths = [r["path"] for r in out if r.get("audiobookRole") == "key"]
        self.assertEqual(len(key_paths), len(set(key_paths)))
        for p in set(r["path"] for r in out):
            self.assertTrue(os.path.isfile(p), p)
        # v2.3.90 — 연속 같은 사진 금지
        paths = [r["path"] for r in out]
        self.assertEqual(sum(1 for a, b in zip(paths, paths[1:]) if a == b), 0)
        st = stats["audiobook"]
        self.assertEqual(st["backgrounds"], 4)
        self.assertEqual(st["cards"], roles.count("key"))
        self.assertGreaterEqual(st["uniquePhotos"], 15)
        self.assertEqual(st["consecutiveSamePhoto"], 0)
        self.assertTrue(all(r.get("source") == "pixabay" for r in out))
        self.assertTrue(all(r.get("stock") for r in out))

    def test_build_image_plan_senior_uses_audiobook_by_default(self):
        from engine import images as img_mod
        scenes = [{"heading": "장면 %d" % i, "text": "통장"} for i in range(10)]
        bgp = _jpeg(os.path.join(self.td, "bg_1_2k.jpg"), size=(2560, 1440), base=(205, 190, 170))
        keyp = [_jpeg(os.path.join(self.td, "scene_%03d.jpg" % i), size=(2560, 1440), seed=i)
                for i in range(10)]
        fake = []
        for i in range(10):
            if i in (0, 5):
                fake.append({"path": keyp[i], "source": "pixabay", "stock": True,
                             "engine": "photo", "credit": "t", "license": "Pixabay License",
                             "title": "key %d" % i, "page": "", "query": "korean won",
                             "width": 1280, "height": 853, "audiobookRole": "key"})
            else:
                fake.append({"path": bgp, "source": "pixabay", "stock": True, "engine": "photo",
                             "credit": "t", "license": "Pixabay License", "title": "bg",
                             "page": "", "query": "cafe table", "width": 2560, "height": 1440,
                             "audiobookRole": "background"})
        calls = {"ai": 0}
        def boom(*a, **k):
            calls["ai"] += 1
            raise AssertionError("AI 그림 금지")
        old = (img_mod._hf_images, img_mod._free_ai_images, ab_mod.build_audiobook_images)
        img_mod._hf_images, img_mod._free_ai_images = boom, boom
        ab_mod.build_audiobook_images = lambda *a, **k: [dict(r) for r in fake]
        try:
            out = img_mod.build_image_plan(scenes, {"title": "t"}, self.td, log=lambda *_: None,
                                           settings={"imageEngine": "free", "hfToken": "hf",
                                                     "mode": "story", "storyPreset": "senior"})
        finally:
            img_mod._hf_images, img_mod._free_ai_images, ab_mod.build_audiobook_images = old
        self.assertEqual(calls["ai"], 0)
        self.assertEqual(len(out), 10)
        self.assertEqual(sum(1 for r in out if r.get("audiobookRole") == "key"), 2)
        # 같은 배경이 여러 장면에 반복돼도(의도) 그대로 살아 있다
        self.assertEqual(sum(1 for r in out if r.get("path") == bgp), 8)


class SeniorVoiceLockTest(unittest.TestCase):
    def test_resolve_engine_locks_typecast_for_senior(self):
        self.assertEqual(speech_mod.resolve_engine({"mode": "story", "storyPreset": "senior"}),
                         "typecast")
        self.assertEqual(speech_mod.resolve_engine({"mode": "story", "storyPreset": "senior",
                                                    "voiceEngine": "gemini", "geminiKeys": ["k"]}),
                         "typecast")
        # 다른 모드는 기존 그대로
        self.assertEqual(speech_mod.resolve_engine({"geminiKeys": ["k"]}), "gemini")
        self.assertEqual(speech_mod.resolve_engine({"mode": "history"}), "free")

    def test_senior_pause_and_voice_defaults(self):
        self.assertGreaterEqual(speech_mod.SENIOR_RADIO_PAUSE, 0.4)
        from engine import typecast_tts as tc
        self.assertEqual(tc.DEFAULT_VOICE_ID, "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(tc.DEFAULT_MODEL, "ssfm-v30")
        self.assertEqual(tc.DEFAULT_TEMPO, 0.9)
        self.assertEqual(tc.emotion({}), "smart")
        self.assertEqual(tc.voice_id({}), "tc_5feb2085cca1a479e73bac37")
        self.assertEqual(tc.tempo({}), 0.9)
        self.assertEqual(tc.model({}), "ssfm-v30")
        sp = _read(os.path.join("engine", "speech.py"))
        self.assertIn("SENIOR_RADIO_PAUSE = 0.45", sp)
        srv = _read("서버.py")
        for tok in ("typecast_mod.DEFAULT_VOICE_ID", "speech_mod.SENIOR_RADIO_PAUSE",
                    "if story_mod.is_senior(mode, preset):"):
            self.assertIn(tok, srv, tok)


class SeniorTopicRotationTest(unittest.TestCase):
    def test_five_categories_and_interleaved_hints(self):
        cats = story_mod.SENIOR_TOPIC_CATEGORIES
        self.assertEqual(len(cats), 5)
        keys = [c["key"] for c in cats]
        self.assertEqual(keys, ["cider", "second_act", "reconcile", "twilight", "good_thought"])
        for c in cats:
            self.assertTrue(c.get("label"))
            self.assertGreaterEqual(len(c.get("hints") or []), 4)
        hints = story_mod.topic_hints("story", "senior")
        self.assertEqual(hints, story_mod.SENIOR_TOPIC_HINTS)
        self.assertGreaterEqual(len(hints), 20)
        # 첫 5개는 서로 다른 5갈래에서 하나씩 (하루 1편씩 써도 결이 돌아간다)
        first5 = [story_mod.senior_topic_category(h) for h in hints[:5]]
        self.assertEqual(first5, keys)
        # 기존 '퇴직금+아내 쓰러짐' 연속 반복이 사라졌다
        for h in hints[:5]:
            self.assertNotIn("퇴직금", h)
            self.assertNotIn("아내가 쓰러진", h)
        self.assertEqual(story_mod.history_leak_hits(" ".join(hints)), [])
        # 좋은생각형은 긍정·따뜻한 결
        good = [h for h in hints if story_mod.senior_topic_category(h) == "good_thought"]
        self.assertTrue(any("행복" in h or "감사" in h or "괜찮" in h for h in good))

    def test_remote_cmd_carries_layout(self):
        c = rc_mod.normalize({"id": "x-1", "kind": "auto_batch", "approved": True,
                              "mode": "story", "preset": "senior", "layout": "audiobook",
                              "minutes": 9, "voiceEngine": "typecast"})
        self.assertEqual(c["layout"], "audiobook")
        req = rc_mod.build_request(c)
        self.assertEqual(req.get("layout"), "audiobook")
        self.assertEqual(req.get("voiceEngine"), "typecast")


if __name__ == "__main__":
    unittest.main()
