# -*- coding: utf-8 -*-
"""v2.3.35 — 🖼 장편 건강 영상 화면 반복 제거 · 자막↔화면 1:1 매칭 · Pixabay 영상 클립 혼합.

성재님 2026-12-23 — "유튜브 건강관련 본편영상 화면이 반복돼." · "자막과 영상을 일치시켜봐"

  · 장편(30컷 이상)은 영상 전체에서 used_urls/used_ids 를 공유해 같은 Pixabay 사진/영상 ID를
    다시 쓰지 않는다. 컷 수에 맞춰 per_page 20~50 · 페이지 최대 4 · 폴백 검색어로 풀을 넓힌다.
  · 자막 구간 문장의 실제 동작·사물(ACTION_QUERIES 확장)로 검색어를 만들고, 컷마다
    segment_idx · query · tags · asset_id · relevance · match_ok 를 직접 바인딩한다.
  · 자막 검색어 핵심 낱말 ∩ Pixabay 태그 겹침(SUBTITLE_MATCH_MIN)을 먼저 보고,
    빵·버터·정크푸드·자동차 같은 무관한 음식·사물 태그는 거른다.
  · Pixabay videos API medium/small(960×540 이상) 짧은 클립을 기본 ON 으로 섞고,
    맞는 클립이 없으면 조용히 고유 사진으로 폴백한다.
  · 고유 자산/전체 컷 · 재사용 · 자막-화면 일치율을 로그·info 로 남기고
    허용치(5%)를 넘는 재사용 · 80% 미만 일치는 경고를 남긴다.

    python -m unittest tests.test_v2335 -v
"""
import hashlib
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
sys.path.insert(0, ROOT)

from engine import health as health_mod       # noqa: E402
from engine import pixabay as pb              # noqa: E402
from engine import updater as updater_mod     # noqa: E402
from engine import version as version_mod     # noqa: E402


def _solid(path, luma=190, w=640, h=360):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, luma, luma)).save(path, "JPEG", quality=80)
    return path


def _core(q):
    return [w for w in re.split(r"[^a-z0-9]+", str(q or "").lower())
            if len(w) >= 3 and w not in health_mod._STOP_TOKENS
            and w not in health_mod._TONE_TOKENS]


def _fake_search_factory(n_per_call=30):
    """검색어·페이지·번째마다 고유한 Pixabay 모양 후보를 돌려주는 가짜 검색기."""
    def fake_search(q, s, limit=12, page=1):
        cs = _core(q) or ["health"]
        out = []
        n = max(int(limit or 12), int(n_per_call))
        for k in range(n):
            h = hashlib.md5(("%s|%s|%s|%s" % (q, page, k, limit)).encode("utf-8")).hexdigest()[:12]
            tags = " ".join(cs + (["stretching"] if k % 2 else ["morning"]))
            out.append({"id": "id_" + h, "url": "https://pixabay.test/photo_%s.jpg" % h,
                        "title": tags, "tags": tags, "creator": "Pixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/%s" % h,
                        "width": 1280, "height": 720})
        return out
    return fake_search


def _fake_download(url, dest):
    _solid(dest, 190)
    return dest


TEXTS = [
    "침대에서 벌떡 일어나면 어지럽습니다. 상체를 천천히 일으켜 앉으세요. 물을 한 잔 마시면 좋습니다.",
    "아침에 혈압이 크게 오릅니다. 혈압을 재어 보세요. 의자 스쿼트를 30초 동안 합니다.",
    "누워서 발목을 까딱까딱 움직입니다. 침대 끝에 걸터앉아 30초 기다립니다. 서서 30초 버팁니다.",
    "미지근한 물을 천천히 마십니다. 화장실에서 세수하고 욕실을 따뜻하게 합니다. 겨울 아침 운동은 늦춥니다.",
]


def _build_job(td, n_scenes=30):
    slides, scenes, narr, sp = [], [], [], []
    for i in range(n_scenes):
        t = TEXTS[i % len(TEXTS)]
        slides.append({"type": "photo", "big": "30초", "title": "아침 루틴 %d" % (i + 1),
                       "sub": "건강 습관", "query": "healthy morning routine senior",
                       "theme": "ivory"})
        scenes.append({"heading": "아침 루틴 %d" % (i + 1), "text": t})
        sents = []
        for k, p in enumerate(t.split(". ")):
            if not p.endswith("."):
                p += "."
            sents.append({"text": p, "start": round(k * 3.3, 3), "end": round((k + 1) * 3.3, 3)})
        narr.append({"text": t, "duration": 9.9, "sentences": sents})
        sp.append({"image": "", "duration": 11.5, "cues": []})
    board = {"preset": "walk", "slides": slides}
    stills = health_mod.build_stills(board, n_scenes, td, log=lambda *_: None, photos=False)
    for i, x in enumerate(sp):
        x["image"] = stills[i]["path"]
    return board, scenes, narr, sp, stills


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2335_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ---------------------------------------------------------------- ① 버전·배포
class VersionTest(unittest.TestCase):
    def test_version_is_2335_and_version_json(self):
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 35))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertIn("sha256", v)
        self.assertIn("size", v)

    def test_readme_mentions_v2335(self):
        with open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8") as f:
            readme = f.read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("화면 반복 제거", readme)
        self.assertIn("자막↔화면 1:1", readme)


# ---------------------------------------------------------------- ② 자막별 검색어·관련도
class SubtitleQueryTest(unittest.TestCase):
    def test_steering_examples_map_to_topic_queries(self):
        cases = {
            "침대에서 상체를 일으켜 앉습니다.": "morning wake up bed senior",
            "물을 한 잔 천천히 마십니다.": "drinking water glass morning",
            "혈압을 측정합니다.": "blood pressure check senior",
            "의자 스쿼트를 30초 동안 합니다.": "senior chair squat exercise",
            "어지럽고 눈앞이 캄캄합니다.": "senior dizzy vertigo",
        }
        firsts = []
        for text, want in cases.items():
            qs = health_mod.queries_for_cut(text, preset="walk")
            self.assertTrue(qs, text)
            self.assertIn(want, qs[0], "%s → %s" % (text, qs[0]))
            self.assertIn(want, health_mod.action_queries(text, limit=3), text)
            firsts.append(qs[0].split(" bright")[0])
        self.assertEqual(len(set(firsts)), len(firsts),
                         "서로 다른 자막은 서로 다른 주제 검색어를 받아야 한다: %s" % firsts)
        # '아침에 벌떡 일어나기'도 같은 기상/침대 주제로 묶인다
        self.assertIn("morning wake up bed senior",
                      health_mod.queries_for_cut("아침에 눈을 뜨자마자 벌떡 일어납니다.")[0])

    def test_more_health_concepts_expanded(self):
        cases = {
            "혈압약을 꼭 챙겨 드세요.": "senior medicine pills water",
            "어지러우면 병원 진료를 받으세요.": "doctor consultation senior",
            "화장실에서 세수합니다.": "senior bathroom morning",
            "겨울 아침 해가 뜨면 운동합니다.": "winter morning sunlight",
            "누워서 발목을 까딱까딱 움직입니다.": "senior ankle foot exercise",
            "침대 끝에 걸터앉아 30초 기다립니다.": "senior sitting on bed edge",
            "서서 30초 버팁니다.": "senior standing balance",
            "국민연금 연금저축을 확인합니다.": "senior pension retirement planning",
            "전기요금 절약 방법입니다.": "utility bill savings home",
            "정부 지원금 신청 서류입니다.": "government subsidy paperwork",
            "건강보험 병원비 실비를 챙깁니다.": "health insurance documents",
        }
        for text, want in cases.items():
            self.assertIn(want, health_mod.action_queries(text, limit=3), text)
        # 침대에서 상체를 일으키는 자막은 기상/침대 + 침대방 보조 검색어를 함께 받는다
        self.assertIn("morning wake up bed senior",
                      health_mod.action_queries("침대에서 상체를 일으켜 앉습니다.", limit=3))
        self.assertIn("bedroom morning wake up",
                      health_mod.action_queries("침대에서 상체를 일으켜 앉습니다.", limit=3))

    def test_relevance_overlap_and_offtopic_filter(self):
        good = {"tags": "blood pressure monitor doctor senior"}
        self.assertGreaterEqual(
            health_mod._subtitle_relevance("blood pressure check senior", good), 0.7)
        bread = {"title": "fresh bread and butter on breakfast table",
                 "tags": "bread butter breakfast toast", "width": 1280, "height": 720,
                 "url": "https://x/bread.jpg"}
        self.assertEqual(
            health_mod._subtitle_relevance("drinking water glass morning", bread), 0.0)
        self.assertTrue(health_mod._is_offtopic(bread, "drinking water glass morning"))
        self.assertFalse(health_mod._photo_ok(bread, "drinking water glass morning"))
        # 단백질·아침식사처럼 음식이 주제인 검색어에서는 음식을 허용하되 정크푸드·술은 계속 막는다
        self.assertFalse(health_mod._is_offtopic(
            {"tags": "healthy breakfast egg tofu"}, "healthy breakfast senior"))
        self.assertTrue(health_mod._is_offtopic(
            {"tags": "pizza beer burger"}, "healthy breakfast senior"))
        self.assertTrue(health_mod._is_offtopic(
            {"tags": "automobile engine"}, "blood pressure check senior"))
        # 운동 검색어에서는 빵·버터가 계속 차단된다(v2.3.33 회귀)
        self.assertTrue(health_mod._is_offtopic(bread, "senior chair squat exercise"))


# ---------------------------------------------------------------- ③ 장편 중복 0 · 1:1 바인딩
class LongFormNoRepeatTest(Base):
    def test_simulated_5min_30_scenes_zero_duplicate_assets_and_topic_binding(self):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=30)
        logs = []
        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td,
                log=lambda *a: logs.append(" ".join(str(x) for x in a)),
                searcher=_fake_search_factory(40), videos=False,
                max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old

        # 30장면 × 3문장 = 90컷짜리 5분 분량 시뮬레이션
        self.assertGreaterEqual(len(cuts), 60, "30장면이면 컷이 충분히 나뉘어야 한다")
        self.assertEqual(len(plan), len(cuts))
        self.assertEqual(info["longForm"], True)
        self.assertGreaterEqual(info["perPage"], 20, "장편 동적 per_page 20~50")
        self.assertLessEqual(info["perPage"], 50)
        self.assertGreaterEqual(info["maxPages"], 4, "장편은 페이지를 더 깊게 넘긴다")

        asset_cuts = [c for c in cuts if c.get("asset_id")]
        self.assertEqual(len(asset_cuts), len(cuts), "충분한 후보가 있으면 모두 실사로 채워진다")
        ids = [c["asset_id"] for c in cuts]
        self.assertTrue(all(ids), "모든 컷에 asset_id 가 바인딩돼야 한다")
        self.assertEqual(len(ids), len(set(ids)), "동일 자산 ID 중복 0")
        self.assertEqual(info["uniqueAssets"], len(set(ids)))
        self.assertEqual(info["totalCuts"], len(cuts))
        self.assertEqual(info["reusedAssets"], 0, "후보가 충분하면 재사용 0")
        self.assertGreaterEqual(info["subtitleMatchRate"], 0.9,
                                "자막-화면 일치율이 높아야 한다: %s" % info["subtitleMatchRate"])
        self.assertTrue(all(c.get("match_ok") for c in asset_cuts))
        self.assertGreaterEqual(info["uniqueRatio"], 0.99)

        # 전역 segment_idx 0..N-1 · 검색어/태그/자산 바인딩
        self.assertEqual([c["segment_idx"] for c in cuts], list(range(len(cuts))))
        self.assertEqual([c["cut_no"] for c in cuts], list(range(1, len(cuts) + 1)))
        for c in asset_cuts:
            self.assertTrue(c["query"], c)
            self.assertTrue(c["tags"], c)
            self.assertEqual(c["asset_kind"], "photo")
            self.assertIsNotNone(c["relevance"])

        # 첫 12컷: 스티어링 예시 자막마다 주제 맞는 검색어·태그가 묶이고 자산이 모두 다르다
        first12 = cuts[:12]
        self.assertEqual(len({c["asset_id"] for c in first12}), len(first12))
        expectations = [
            ("침대에서 벌떡", "morning wake up bed"),
            ("상체를 천천히 일으켜", "morning wake up bed"),
            ("물을 한 잔", "drinking water glass"),
            ("아침에 혈압이", "blood pressure"),
            ("혈압을 재어", "blood pressure"),
            ("의자 스쿼트", "chair squat"),
            ("누워서 발목", "ankle foot exercise"),
            ("침대 끝에 걸터앉아", "sitting on bed edge"),
            ("서서 30초", "standing balance"),
        ]
        for prefix, want in expectations:
            row = next(c for c in first12 if c["text"].startswith(prefix))
            self.assertIn(want, row["query"].lower(), "%s → %s" % (prefix, row["query"]))
            self.assertTrue(row["match_ok"], row)
            self.assertGreaterEqual(row["relevance"], health_mod.SUBTITLE_MATCH_MIN, row)

        # 로그 가드 문구: 고유 자산 / 전체 컷 · 자막-화면 일치
        blob = "\n".join(logs)
        self.assertIn("고유 자산 %d / 전체 컷 %d" % (len(set(ids)), len(cuts)), blob)
        self.assertIn("자막-화면 일치", blob)
        self.assertIn("재사용 0컷", blob)

    def test_short_video_also_no_repeat_and_binds_segments(self):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=8)
        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                searcher=_fake_search_factory(30), videos=False,
                max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old
        ids = [c["asset_id"] for c in cuts if c.get("asset_id")]
        self.assertGreaterEqual(len(ids), 12)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(info["subtitleMatchRate"], 0.9)
        self.assertEqual([c["segment_idx"] for c in cuts], list(range(len(cuts))))


# ---------------------------------------------------------------- ④ Pixabay 영상 클립 + 사진 폴백
class VideoMixTest(Base):
    def test_video_ok_accepts_medium_small_but_not_tiny(self):
        base = {"url": "https://cdn.pixabay.com/video/x_small.mp4", "title": "squat gym",
                "duration": 8}
        self.assertTrue(pb._video_ok(dict(base, width=960, height=540)))
        self.assertTrue(pb._video_ok(dict(base, width=1280, height=720)))
        self.assertFalse(pb._video_ok(dict(base, width=640, height=360)))
        self.assertFalse(pb._video_ok(dict(base, width=1080, height=1920)))

    def test_search_videos_keeps_small_960x540_clip(self):
        payload = {"totalHits": 2, "hits": [
            {"id": 77, "pageURL": "https://pixabay.com/videos/id-77/",
             "tags": "morning wake up bed senior", "duration": 6, "user": "Pixer",
             "isAiGenerated": False,
             "videos": {
                 "medium": {"url": "https://cdn.pixabay.com/video/77-medium.mp4",
                            "width": 1280, "height": 720, "size": 900000, "thumbnail": "t.jpg"},
                 "small": {"url": "https://cdn.pixabay.com/video/77_small.mp4",
                           "width": 960, "height": 540, "size": 400000, "thumbnail": "t.jpg"},
                 "tiny": {"url": "https://cdn.pixabay.com/video/77_tiny.mp4",
                          "width": 640, "height": 360, "size": 100000, "thumbnail": "t.jpg"}}},
        ]}
        seen = []

        def fake_get(url, headers=None, timeout=18):
            seen.append((url, dict(headers or {})))
            return json.dumps(payload).encode("utf-8")

        got = pb.search_videos("morning wake up bed senior", "TESTKEY", limit=10,
                               cache=False, getter=fake_get)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]["id"], 77)
        self.assertEqual(got[0]["kind"], "video")
        self.assertIn("pixabay.com/api/videos/", seen[0][0])
        self.assertEqual(seen[0][1]["Referer"], "https://pixabay.com/")
        self.assertIn("Mozilla/5.0", seen[0][1]["User-Agent"])

    def _run_video_job(self, video_searcher, n_scenes=10):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=n_scenes)
        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            with mock.patch.object(pb, "video_luma", return_value=120.0):
                cuts, plan, info = health_mod.expand_cuts(
                    board, scenes, narr, sp, stills, self.td, log=lambda *_: None,
                    settings={"pixabayKey": "PBKEY"}, searcher=_fake_search_factory(30),
                    video_searcher=video_searcher, video_downloader=_fake_video_download,
                    max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old
        return cuts, plan, info

    def test_expand_cuts_mixes_video_clips_and_falls_back_to_photo(self):
        state = {"n": 0}

        def vsearch(q, st, limit=4):
            state["n"] += 1
            if "water" in q.lower():
                return []                      # 물 자막은 맞는 클립이 없다 → 고유 사진 폴백
            cs = _core(q) or ["health"]
            out = []
            for k in range(int(limit or 4)):
                h = hashlib.md5(("%s|%s|%s" % (q, k, state["n"])).encode()).hexdigest()[:12]
                tags = " ".join(cs)
                out.append({"id": "vid_" + h, "url": "https://cdn.pixabay.test/v_%s.mp4" % h,
                            "title": tags, "tags": tags, "creator": "Vixer",
                            "license": "Pixabay License", "source": "pixabay",
                            "page": "https://pixabay.test/v/%s" % h,
                            "width": 1280, "height": 720, "duration": 8.0})
            return out

        cuts, plan, info = self._run_video_job(vsearch, n_scenes=10)
        self.assertGreaterEqual(info["videos"], 2, "장편 실사 컷 사이에 영상 클립이 섞여야 한다")
        self.assertGreater(len(cuts) - info["videos"], 5, "영상과 사진이 교차 배치")
        vids = [c for c in cuts if c.get("asset_kind") == "video"]
        self.assertEqual(len(vids), info["videos"])
        vids_plan = [p for p in plan if p.get("video")]
        self.assertEqual(len(vids_plan), info["videos"])
        for c in vids:
            self.assertTrue(str(c["asset_id"]).startswith("vid_"), c)
            self.assertTrue(c["query"])
            self.assertTrue(c["tags"])
            self.assertTrue(c["match_ok"], "영상 클립도 자막 주제와 맞아야 한다")
            self.assertGreaterEqual(c["relevance"], health_mod.SUBTITLE_MATCH_MIN)
            self.assertTrue(os.path.isfile(c["video"]))
        for p in vids_plan:
            ov = [cue for cue in (p.get("cues") or []) if "ov_" in str(cue.get("png") or "")]
            self.assertTrue(ov, "영상 위 투명 글자 오버레이 cue 가 있어야 한다")

        # 물 자막 컷은 맞는 클립이 없으므로 전부 고유 사진으로 폴백
        water = [c for c in cuts if "물" in c["text"]]
        self.assertGreaterEqual(len(water), 4)
        for c in water:
            self.assertEqual(c["asset_kind"], "photo", c)
            self.assertTrue(c["match_ok"], c)
            self.assertNotIn("video", c)

        # 전체 자산(영상+사진) ID 중복 0
        ids = [c["asset_id"] for c in cuts if c.get("asset_id")]
        self.assertEqual(len(ids), len(set(ids)), "영상·사진을 통틀어 자산 ID 중복 0")
        self.assertEqual(info["reusedAssets"], 0)
        self.assertGreaterEqual(info["subtitleMatchRate"], 0.9)

    def test_no_video_clip_falls_back_to_unique_photos(self):
        cuts, plan, info = self._run_video_job(lambda q, st, limit=4: [], n_scenes=8)
        self.assertEqual(info["videos"], 0)
        self.assertFalse(any(p.get("video") for p in plan))
        ids = [c["asset_id"] for c in cuts if c.get("asset_id")]
        self.assertGreaterEqual(len(ids), 12)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all(c["asset_kind"] == "photo" for c in cuts if c["asset_id"]))


def _fake_video_download(url, dest):
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(b"\x00\x00\x00\x1cftypmp42" + b"0" * 30000)
    return dest


# ---------------------------------------------------------------- ⑤ 고갈 가드
class ExhaustionGuardTest(Base):
    def test_exhausted_pool_limits_reuse_and_warns_loudly(self):
        board, scenes, narr, sp, stills = _build_job(self.td, n_scenes=10)   # 30컷
        # 모든 검색어에 같은 후보 3장만 돌려주는 고갈 시나리오
        pool = []
        for k in range(3):
            tags = "morning wake up bed senior drinking water blood pressure chair squat"
            pool.append({"id": "only_%d" % k, "url": "https://pixabay.test/only_%d.jpg" % k,
                         "title": tags, "tags": tags, "creator": "Pixer",
                         "license": "Pixabay License", "source": "pixabay",
                         "width": 1280, "height": 720})

        def depleted(q, s, limit=12, page=1):
            return [dict(x) for x in pool]

        logs = []
        old = health_mod.download_photo
        health_mod.download_photo = _fake_download
        try:
            cuts, plan, info = health_mod.expand_cuts(
                board, scenes, narr, sp, stills, self.td,
                log=lambda *a: logs.append(" ".join(str(x) for x in a)),
                searcher=depleted, videos=False, max_seg=5.3, min_seg=3.0)
        finally:
            health_mod.download_photo = old

        self.assertEqual(info["totalCuts"], len(cuts))
        self.assertEqual(info["uniqueAssets"], 3)
        self.assertLessEqual(info["reusedAssets"], max(1, int(len(cuts) * 0.05)),
                             "고갈 시에도 재사용은 전체 컷의 5% 이내")
        self.assertGreater(info["diagrams"], 0, "후보가 바닥나면 반복 대신 도표로 전환")
        blob = "\n".join(logs)
        self.assertIn("고유 자산 3 / 전체 컷 %d" % len(cuts), blob)
        if info["assetReuseRate"] > health_mod.ASSET_REUSE_MAX_RATIO:
            self.assertIn("동일 자산 재사용이 허용치", blob)
            self.assertIn("경고", blob)


if __name__ == "__main__":
    unittest.main(verbosity=2)
