# -*- coding: utf-8 -*-
"""v2.3.37 — 🛠 원리·공학(how_it_works) 독립 60~72초 세로 쇼츠 렌더 파이프라인.

성재님 2026-12-23 — v2.3.36 에서 템플릿(5단계 대본·검색어·9:16 안전 구역)을 만든 뒤,
`run_pipeline` / 자동 배치에서 how_it_works 에피소드가 본편(5~7분) + 하이라이트 잘라내기 대신
**독립 세로 쇼츠(720×1280 · 60~72초)만** 바로 렌더되게 연결했다.

  · `how_it_works.render_how_it_works_shorts(payload, out_dir, settings, ...)`
      - 입력: 5단계 JSON · howItWorks 페이로드 · fallback_script(seed)
      - 음성: speech.build_narration 경유(Typecast 키 있으면 Typecast · 20만 자 상한 가드 그대로,
              미설정·시험은 기존 TTS/narrator 주입 폴백)
      - 시각: queries_for() 기반 밝은 Pixabay 실사 사진 + 영상 클립, used_urls/used_ids 중복 0,
              첫 프레임은 가장 밝은 사진 + eq=brightness=0.08:saturation=1.10 · 0초 검은 페이드인 없음
      - 레이아웃: 5단계 풀프레임 전환, 4초 유입 카드 없음, shorts.make_health_frame 안전 구역
                  (배지 y≥122 · 제목 179~298 · 자막 bottom≤864 · right≤605 @ 720×1280)
  · `서버.py` run_pipeline 이 format='how_it_works' 또는 howItWorks 페이로드 에피소드를
    `_run_how_it_works_pipeline` 으로 분기, run_batch 는 upload:false 기본값(내 PC에만 저장) 유지.
  · 기존 건강 50% · 연금 30% · 생활상식(본편+쇼츠) · essay 경로는 건드리지 않는다.

    python -m unittest tests.test_v2337 -v
"""
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod          # noqa: E402
from engine import golden_axes as gx         # noqa: E402
from engine import health as health_mod      # noqa: E402
from engine import how_it_works as hiw       # noqa: E402
from engine import pace as pace_mod          # noqa: E402
from engine import pixabay as pb             # noqa: E402
from engine import shorts as shorts_mod      # noqa: E402
from engine import speech as speech_mod      # noqa: E402
from engine import typecast_tts as tc        # noqa: E402
from engine import updater as updater_mod    # noqa: E402
from engine import util as util_mod          # noqa: E402
from engine import version as version_mod    # noqa: E402
from engine import video as video_mod        # noqa: E402

STAGE_KO = ("① 후킹 질문", "② 1차 시도", "③ 2차 시도", "④ 돌파 해법", "⑤ 완성")


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2337_")
        self.addCleanup(shutil.rmtree, self.td, True)


def _solid_photo(path, luma=190, w=1280, h=720):
    from PIL import Image
    Image.new("RGB", (w, h), (luma, min(255, luma - 10), min(255, luma - 25))).save(
        path, "JPEG", quality=85)
    return path


def _make_wav(path, seconds, sr=44100):
    """무음 WAV 한 개 (모킹 성우용 · 0원)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"\x00\x00" * int(sr * seconds))
    return path


def _core_tokens(q):
    return [w for w in re.split(r"[^a-z0-9]+", str(q or "").lower()) if len(w) >= 3]


def _fake_photo_search_factory(n_per=8, luma_hint=None):
    """검색어·페이지·k 마다 서로 다른 Pixabay 모양 사진 후보."""
    def fake(q, settings, limit=12, page=1):
        cs = _core_tokens(q) or ["topic"]
        out = []
        for k in range(max(int(limit or 12), n_per)):
            h = hashlib.md5(("%s|%s|%s" % (q, page, k)).encode("utf-8")).hexdigest()[:12]
            tags = " ".join(cs + ["daylight", "bright"])
            out.append({"id": "pid_" + h, "url": "https://pixabay.test/photo_%s.jpg" % h,
                        "title": tags, "tags": tags, "creator": "Pixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/%s" % h,
                        "width": 1280, "height": 720})
        return out
    return fake


def _fake_photo_download(url, dest):
    h = hashlib.md5(str(url).encode("utf-8")).hexdigest()
    lv = 150 + int(h[:2], 16) % 70
    return _solid_photo(dest, lv)


def _fake_photo_luma(path):
    return pb.image_luma(path)


def _fake_video_search_factory():
    def fake(q, settings, limit=4, page=1):
        cs = _core_tokens(q) or ["topic"]
        out = []
        for k in range(2):
            h = hashlib.md5(("v|%s|%s" % (q, k)).encode("utf-8")).hexdigest()[:12]
            tags = " ".join(cs)
            out.append({"id": "vid_" + h, "url": "https://pixabay.test/v_%s.mp4" % h,
                        "title": tags, "tags": tags, "creator": "Vixer",
                        "license": "Pixabay License", "source": "pixabay",
                        "page": "https://pixabay.test/v/%s" % h,
                        "width": 960, "height": 540, "duration": 8.0})
        return out
    return fake


def _fake_video_luma(path):
    return 150.0


def _fake_video_download(url, dest):
    """진짜 mp4 클립(작게)을 ffmpeg 로 만들어 내려받은 척 한다."""
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    ff, _fp = util_mod.find_ffmpeg(lambda *_: None)
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi",
                    "-i", "testsrc2=size=960x540:rate=25:duration=1.4",
                    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", dest],
                   check=True, capture_output=True)
    return dest


def _fake_narrator(scenes, workdir, settings, log=None, progress=None, should_stop=None, **kw):
    """무음 WAV 5장면 — 실제 speech.build_narration 과 같은 모양으로 돌려준다."""
    os.makedirs(os.path.join(workdir, "audio"), exist_ok=True)
    out, gap = [], 0.4
    for i, s in enumerate(scenes):
        d = 0.9
        wav = _make_wav(os.path.join(workdir, "audio", "scene_%03d.wav" % (i + 1)), d)
        out.append({"path": wav, "duration": d, "text": s["text"],
                    "sentences": [{"text": s["text"], "start": 0.0, "end": d}]})
        if progress:
            progress(100 * (i + 1) / len(scenes), "성우 %d/%d" % (i + 1, len(scenes)))
    total = sum(x["duration"] for x in out) + gap * (len(out) - 1)
    full = _make_wav(os.path.join(workdir, "audio", "narration.wav"), total)
    return {"scenes": out, "wav": full, "duration": total, "ffmpeg": "ffmpeg",
            "ffprobe": "ffprobe", "engine": "fake", "gap": gap}


# ---------------------------------------------------------------- ① 버전·배포
class VersionTest(unittest.TestCase):
    def test_version_is_2337_and_version_json(self):
        # v2.3.38 — 버전 표시는 최신판을 따른다(이 시험은 v2.3.37 기능이 남아 있는지 본다)
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 37))
        with open(os.path.join(ROOT, "version.json"), encoding="utf-8") as f:
            v = json.load(f)
        self.assertEqual(v["version"], version_mod.VERSION)
        self.assertIn("history-maker-%s.zip" % version_mod.VERSION, v["zip"])
        self.assertEqual(len(v.get("sha256") or ""), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        self.assertTrue(str(v.get("notes") or "").strip())

    def test_readme_mentions_v2337_independent_short(self):
        readme = open(os.path.join(ROOT, "README_사용법.md"), encoding="utf-8").read()
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        # 본문 설명은 문서 끝 「v2.3.37 자세히」에 있다 (앞선 v2.3.24·2.3.30 검사 구간을 밀지 않게)
        for w in ("v2.3.37", "독립", "세로 쇼츠", "원리·공학", "720×1280", "60~72"):
            self.assertIn(w, readme, w)
        self.assertIn("## v2.3.37 자세히", readme)
        # 앞선 회귀 검사 구간(README[:9000] · [:12000])을 밀지 않았는지 (v2.3.58 16000→18000 · v2.3.61 18000→19500 (v2.3.62)·→21500 (v2.3.63)·v2.3.65 21500→24500)
        # v2.3.77 상단 v2.3.77 절 추가로 30000 → 38000
        self.assertIn("2.3.30", readme[:38000])
        self.assertIn("2.3.24", readme[:38000])


# ---------------------------------------------------------------- ② 대본 입력 해석
class ResolveScriptTest(Base):
    def test_resolve_from_how_it_works_payload(self):
        seed = hiw.SEEDS[0]
        payload = {"title": seed["title"], "seedKey": seed["key"],
                   "howItWorks": hiw.topic_payload(seed)["howItWorks"]}
        sc = hiw.resolve_script(payload)
        self.assertTrue(hiw.validate(sc)["ok"])
        self.assertEqual(sc["title"], seed["title"])
        self.assertEqual([x["stage"] for x in sc["stages"]], list(hiw.STAGES))
        self.assertEqual(sc["queries"].get("breakthrough"), seed["queries"]["breakthrough"])

    def test_resolve_from_seed_key_title_and_none(self):
        sc = hiw.resolve_script({"title": "테트라포드", "seedKey": "tetrapod"})
        self.assertEqual(sc["title"], hiw.SEED_BY_KEY["tetrapod"]["title"])
        self.assertTrue(hiw.validate(sc)["ok"])
        sc2 = hiw.resolve_script(hiw.SEED_BY_KEY["plane_window"]["title"])
        self.assertEqual(sc2["seedKey"], "plane_window")
        sc3 = hiw.resolve_script(None)
        self.assertTrue(hiw.validate(sc3)["ok"])

    def test_resolve_from_stages_dict_and_json_string(self):
        seed = hiw.SEEDS[3]
        sc0 = hiw.fallback_script(seed)
        as_dict = {"stages": {k: x["text"] for k, x in zip(hiw.STAGES, sc0["stages"])},
                   "queries": sc0["queries"]}
        sc = hiw.resolve_script({"title": "현수교", "stages": as_dict["stages"],
                                 "queries": sc0["queries"]})
        self.assertTrue(hiw.validate(sc)["ok"])
        self.assertEqual(sc["title"], "현수교")
        raw = json.dumps({"title": seed["title"], "stages": sc0["stages"],
                          "queries": sc0["queries"]}, ensure_ascii=False)
        sc2 = hiw.resolve_script(raw)
        self.assertTrue(hiw.validate(sc2)["ok"])
        self.assertEqual(sc2["title"], seed["title"])
        # '① 후킹 질문:' 줄글도 읽는다
        text = "\n".join("%s: %s" % (STAGE_KO[i], sc0["stages"][i]["text"]) for i in range(5))
        sc3 = hiw.resolve_script(text)
        self.assertTrue(hiw.validate(sc3)["ok"])

    def test_invalid_script_falls_back_to_seed_script(self):
        bad = {"title": "바다 교각", "seedKey": "sea_bridge",
               "stages": [{"stage": "hook", "text": "너무 짧은 대본"}]}
        sc = hiw.resolve_script(bad)
        self.assertEqual(sc["seedKey"], "sea_bridge")
        self.assertTrue(hiw.validate(sc)["ok"])
        self.assertTrue(sc.get("fallbackReason"))
        # 시드도 없이 구조가 깨진 대본 → 그래도 5단계 폴백(제작이 멈추지 않는다)
        sc2 = hiw.resolve_script({"title": "새 주제", "stages": [{"stage": "hook", "text": "짧음"}]})
        self.assertTrue(hiw.validate(sc2)["ok"])

    def test_is_how_it_works_job_detection(self):
        self.assertTrue(hiw.is_how_it_works_job({"format": "how_it_works"}))
        self.assertTrue(hiw.is_how_it_works_job({"format": "HOW_IT_WORKS"}))
        self.assertTrue(hiw.is_how_it_works_job(
            {"howItWorks": hiw.topic_payload(hiw.SEEDS[0])["howItWorks"]}))
        self.assertTrue(hiw.is_how_it_works_job({"seedKey": "x", "how_it_works": {"queries": {"hook": "a"}}}))
        self.assertFalse(hiw.is_how_it_works_job({"mode": "health", "howItWorks": {}}))
        self.assertFalse(hiw.is_how_it_works_job({"format": "history"}))
        self.assertFalse(hiw.is_how_it_works_job({}))
        self.assertFalse(hiw.is_how_it_works_job(None))


# ---------------------------------------------------------------- ③ 자막 조각·타임라인
class CueTest(Base):
    def test_split_subtitles_caps_length_and_keeps_text(self):
        for s in hiw.SEEDS:
            sc = hiw.fallback_script(s)
            for k in hiw.STAGES:
                txt = hiw.script_text({"stages": [x for x in sc["stages"] if x["stage"] == k]})
                chunks = hiw.split_subtitles(txt, hiw.SUB_MAX_CHARS)
                self.assertTrue(chunks, k)
                self.assertTrue(all(1 <= len(c) <= hiw.SUB_MAX_CHARS for c in chunks),
                                (s["key"], k, max(len(c) for c in chunks)))
                self.assertEqual(hiw._clean(" ".join(chunks)), hiw._clean(txt),
                                 "자막 조각을 합치면 원문 그대로여야 한다 (%s/%s)" % (s["key"], k))

    def test_beat_cues_follow_narrator_sentence_timing(self):
        sc = hiw.fallback_script(hiw.SEEDS[0])
        beats = hiw.stage_beats(sc)
        b = beats[3]
        nsc = {"duration": 8.0, "sentences": [{"text": b["text"], "start": 0.0, "end": 8.0}]}
        cues = hiw.beat_cues(b, nsc)
        self.assertGreaterEqual(len(cues), 3)
        self.assertEqual(cues[0]["start"], 0.0)
        self.assertAlmostEqual(cues[-1]["end"], 8.0, places=2)
        for a, c in zip(cues, cues[1:]):
            self.assertAlmostEqual(a["end"], c["start"], places=3)
            self.assertGreater(a["end"], a["start"])
        self.assertEqual(hiw._clean(" ".join(c["text"] for c in cues)), hiw._clean(b["text"]))
        for c in cues:
            self.assertLessEqual(len(c["text"]), hiw.SUB_MAX_CHARS)

    def test_beat_cues_uses_multiple_sentences_and_falls_back(self):
        sc = hiw.fallback_script(hiw.SEEDS[7])
        b = hiw.stage_beats(sc)[1]
        sents = [{"text": "첫 문장입니다.", "start": 0.0, "end": 1.0},
                 {"text": "두 번째 문장은 조금 더 깁니다.", "start": 1.2, "end": 3.0}]
        # 문장 내용이 대본과 다르면 시각만 쓰면 안 된다 → 글자 비례 배분으로 대체
        cues = hiw.beat_cues(b, {"duration": 4.0, "sentences": sents})
        self.assertEqual(hiw._clean(" ".join(c["text"] for c in cues)), hiw._clean(b["text"]))
        self.assertEqual(cues[0]["start"], 0.0)
        self.assertAlmostEqual(cues[-1]["end"], 4.0, places=2)
        # 문장이 없어도 대본 글자 비례 초로 채운다
        cues2 = hiw.beat_cues(b, {"duration": 3.0})
        self.assertEqual(cues2[0]["start"], 0.0)
        self.assertAlmostEqual(cues2[-1]["end"], 3.0, places=2)

    def test_scene_timeline_five_beats_with_xfade_overlap(self):
        beats = hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[1]))
        narr = [{"duration": d} for d in (10.0, 10.5, 11.0, 14.0, 8.5)]
        tl = hiw.scene_timeline(beats, narr, gap=0.8)
        self.assertEqual(len(tl), 5)
        self.assertEqual([t["stage"] for t in tl], list(hiw.STAGES))
        self.assertEqual(tl[0]["voiceStart"], 0.0)
        for i in range(1, 5):
            self.assertAlmostEqual(tl[i]["voiceStart"], tl[i - 1]["voiceStart"] + narr[i - 1]["duration"] + 0.8,
                                   places=2)
        total = tl[-1]["voiceStart"] + tl[-1]["duration"]
        audio = sum(x["duration"] for x in narr) + 0.8 * 4
        self.assertGreater(total, audio)
        self.assertLess(total - audio, 3.0, "꼬리(xfade+여운)는 짧게")


# ---------------------------------------------------------------- ④ 밝은 실사 소재 (사진 + 영상 · 중복 0)
class AssetsTest(Base):
    def _settings(self):
        return {"mode": "health", "pixabayKey": "TESTKEY"}

    def test_collect_assets_unique_and_mixed(self):
        beats = hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[0]))
        logs = []
        assets, info = hiw.collect_assets(
            beats, self.td, settings=self._settings(), log=logs.append,
            searcher=_fake_photo_search_factory(), downloader=_fake_photo_download,
            video_searcher=_fake_video_search_factory(), video_downloader=_fake_video_download,
            luma_fn=_fake_photo_luma, video_luma_fn=_fake_video_luma)
        self.assertEqual(len(assets), 5)
        self.assertEqual(info["photos"], 5)
        self.assertEqual(info["videos"], 2, "5단계 가운데 2단계는 Pixabay 영상 클립")
        self.assertEqual(info["duplicates"], 0)
        self.assertTrue(info["uniqueOk"])
        ids = [x for x in info["ids"] if x]
        self.assertEqual(len(ids), len(set(ids)), "사진·영상 자산 ID 중복 0")
        self.assertEqual(info["uniqueAssets"], 7)
        # 5단계 모두 서로 다른 검색어·다른 자산
        self.assertEqual(len({a["query"] for a in assets}), 5)
        # 첫 단계 사진은 가장 밝은 자연광(평균 휘도 120 이상)
        self.assertGreaterEqual(assets[0]["photo"]["brightness"], hiw.FIRST_FRAME_MIN_LUMA)
        for a in assets:
            self.assertTrue(os.path.isfile(a["photo"]["path"]))
            self.assertGreaterEqual(a["photo"]["brightness"], hiw.PHOTO_BRIGHT_MIN)
            if a["video"]:
                self.assertTrue(os.path.isfile(a["video"]["path"]))
        self.assertTrue(any("중복 0" in x for x in logs))
        self.assertTrue(info["credits"])
        self.assertGreaterEqual(len(info["credits"]), 6)

    def test_first_beat_picks_brightest_photo_and_skips_dark(self):
        from PIL import Image
        ladder = {"n": 0, "lum": [35, 48, 125, 160, 205, 70]}

        def dl(url, dest):
            lv = ladder["lum"][ladder["n"] % len(ladder["lum"])]
            ladder["n"] += 1
            Image.new("RGB", (1280, 720), (lv, lv, lv)).save(dest, "JPEG", quality=85)
            return dest

        rec = hiw.pick_photo(["bright test photo"], self._settings(),
                             os.path.join(self.td, "p"), "01", searcher=_fake_photo_search_factory(6),
                             downloader=dl, luma_fn=_fake_photo_luma, best_bright=True)
        self.assertIsNotNone(rec)
        self.assertGreaterEqual(rec["brightness"], hiw.FIRST_FRAME_MIN_LUMA)
        self.assertEqual(rec["brightness"], 205, "후보 중 가장 밝은 첫 프레임 사진")

    def test_clip_failure_falls_back_to_unique_photos(self):
        beats = hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[2]))
        assets, info = hiw.collect_assets(
            beats, self.td, settings=self._settings(), log=lambda *_: None,
            searcher=_fake_photo_search_factory(), downloader=_fake_photo_download,
            video_searcher=lambda q, st, limit=4: [], video_downloader=_fake_video_download,
            luma_fn=_fake_photo_luma, video_luma_fn=_fake_video_luma)
        self.assertEqual(info["videos"], 0)
        self.assertEqual(info["photos"], 5)
        self.assertEqual(info["duplicates"], 0)
        self.assertFalse(any(a["video"] for a in assets))

    def test_no_photo_falls_back_to_code_background(self):
        beats = hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[4]))
        logs = []
        assets, info = hiw.collect_assets(
            beats, self.td, settings=self._settings(), log=logs.append,
            searcher=lambda q, st, limit=12, page=1: [], downloader=_fake_photo_download,
            video_searcher=_fake_video_search_factory(), video_downloader=_fake_video_download,
            luma_fn=_fake_photo_luma, video_luma_fn=_fake_video_luma)
        self.assertEqual(info["photos"], 0)
        self.assertEqual(info["fallbackBackgrounds"], 5)
        self.assertEqual(info["videos"], 0, "사진이 없으면 클립도 얹지 않고 코드 배경")
        for a in assets:
            self.assertTrue(a["photo"].get("fallback"))
            self.assertTrue(os.path.isfile(a["photo"]["path"]))
            self.assertGreaterEqual(pb.image_luma(a["photo"]["path"]) or 0, 120.0)
        self.assertEqual(info["duplicates"], 0)
        self.assertTrue(any("코드 배경 5" in x for x in logs))

    def test_same_candidate_never_used_twice(self):
        one = {"id": "pid_only", "url": "https://pixabay.test/only.jpg", "title": "topic bright",
               "tags": "topic bright", "creator": "Pixer", "license": "Pixabay License",
               "source": "pixabay", "page": "https://pixabay.test/only", "width": 1280, "height": 720}
        beats = hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[5]))
        assets, info = hiw.collect_assets(
            beats, self.td, settings=self._settings(), log=lambda *_: None,
            searcher=lambda q, st, limit=12, page=1: [dict(one)], downloader=_fake_photo_download,
            video_searcher=lambda q, st, limit=4: [], video_downloader=_fake_video_download,
            luma_fn=_fake_photo_luma, video_luma_fn=_fake_video_luma)
        used = [a for a in assets if not a["photo"].get("fallback")]
        self.assertEqual(len(used), 1, "같은 사진은 한 번만 쓴다")
        self.assertEqual(info["duplicates"], 0)
        self.assertEqual(info["photos"] + info["fallbackBackgrounds"], 5)


# ---------------------------------------------------------------- ⑤ 9:16 안전 구역 프레임
class FrameSafeZoneTest(Base):
    def test_stage_frames_stay_inside_safe_zone_179_298(self):
        from PIL import Image
        sc = hiw.fallback_script(hiw.SEEDS[0])
        beats = hiw.stage_beats(sc)
        cues = [hiw.beat_cues(b, {"duration": 5.0}) for b in beats]
        frames = hiw.make_stage_frames(cues, sc["title"], self.td)
        self.assertEqual(len(frames), sum(len(c) for c in cues))
        for i, cs in enumerate(cues):
            for c in cs:
                box = c["box"]
                bx0, by0, bx1, by1 = box["badge"]
                self.assertGreaterEqual(by0, 122, "배지 y>=122")
                self.assertTrue(box["titleBoxes"])
                self.assertGreaterEqual(min(b[1] for b in box["titleBoxes"]), 179)
                self.assertLessEqual(max(b[3] for b in box["titleBoxes"]), 298,
                                     "제목 박스는 179~298 안")
                for b in box["titleBoxes"]:
                    self.assertGreaterEqual(b[0], 58)
                    self.assertLessEqual(b[2], 605 + 1)
                sx0, sy0, sx1, sy1 = box["subtitle"]
                self.assertLessEqual(sy1, 864, "하단 자막 bottom<=864")
                self.assertLessEqual(sx1, 605 + 1, "right<=605")
                self.assertGreaterEqual(sx0, 58)
                self.assertEqual(box["titleText"], sc["title"])
                self.assertEqual(box["subtitleText"], c["text"])
                im = Image.open(c["png"]).convert("RGBA")
                self.assertEqual(im.size, (720, 1280))
                self.assertEqual(im.getpixel((700, 1100))[3], 0, "하단 우측 여백은 비어 있다")
                self.assertEqual(im.getpixel((360, 1000))[3], 0)

    def test_all_seeds_title_stays_under_298(self):
        for s in hiw.SEEDS:
            sc = hiw.fallback_script(s)
            b = hiw.stage_beats(sc)[0]
            p = os.path.join(self.td, "t_%s.png" % s["key"])
            info = hiw.make_beat_frame(p, s["title"], b["text"][:20])
            self.assertGreaterEqual(min(x[1] for x in info["titleBoxes"]), 179)
            self.assertLessEqual(max(x[3] for x in info["titleBoxes"]), 298, s["key"])
            self.assertLessEqual(info["subtitle"][3], 864)
            self.assertLessEqual(info["subtitle"][2], 606)

    def test_make_health_frame_default_unchanged(self):
        # 기존 호출(title_bottom_max 없음)은 v2.3.33 그대로 최대 307px 까지 허용한다
        p = os.path.join(self.td, "default.png")
        info = shorts_mod.make_health_frame(p, title="바다 한가운데 교각은 어떻게 세울까?",
                                            subtitle="강철판을 박아 사각형 울타리 코퍼댐을 만들고,",
                                            badge="알고보면")
        self.assertLessEqual(max(x[3] for x in info["titleBoxes"]), 307 + 1)
        self.assertEqual(info["badge"][1], 122)
        self.assertLessEqual(info["subtitle"][3], 864)


# ---------------------------------------------------------------- ⑥ 첫 프레임 밝기 · 페이드인 없음 · 끝 카드 없음
class FirstFrameTest(unittest.TestCase):
    def test_first_frame_boost_only_on_first_scene(self):
        inputs = [("image", "a.jpg"), ("image", "b.jpg"), ("image", "c.jpg")]
        durs = [2.0, 2.0, 2.0]
        g_boost, _last, _t = video_mod._scene_graph(
            inputs, durs, [0, 1, 2], w=720, h=1280, sw=768, sh=1365,
            grade=video_mod.HEALTH_GRADE, first_boost=True)
        parts = [p for p in g_boost.split(";") if "zoompan=" in p]
        self.assertEqual(len(parts), 3)
        self.assertIn("eq=brightness=0.08:saturation=1.10", parts[0])
        self.assertEqual(video_mod.FIRST_FRAME_BOOST, "eq=brightness=0.08:saturation=1.10")
        self.assertNotIn("eq=brightness=0.08:saturation=1.10", parts[1])
        self.assertNotIn("eq=brightness=0.08:saturation=1.10", parts[2])
        # first_boost 없이 부르면 어느 장면에도 더해지지 않는다 (기존 경로 그대로)
        g_plain, _l2, _t2 = video_mod._scene_graph(
            inputs, durs, [0, 1, 2], w=720, h=1280, sw=768, sh=1365,
            grade=video_mod.HEALTH_GRADE, first_boost=False)
        self.assertNotIn("eq=brightness=0.08:saturation=1.10", g_plain)

    def test_no_black_fadein_from_zero(self):
        g, _last, _t = video_mod._scene_graph(
            [("image", "a.jpg"), ("image", "b.jpg")], [2.0, 2.0], [0, 1],
            w=720, h=1280, sw=768, sh=1365, grade=video_mod.HEALTH_GRADE, first_boost=True)
        self.assertNotIn("fade=t=in", g, "0초 검은 페이드인 없음")
        self.assertNotIn("fade=t=in:st=0", g)
        # 프레임 자막 오버레이도 페이드 없이 바로 켜진다 (5단계 풀프레임 전환)
        og = video_mod._overlay_graph([{"png": "f.png", "start": 0.0, "end": 2.0}], w=720, h=1280)
        self.assertNotIn("fade=t=in", og)
        self.assertIn("overlay=0:0:enable='between(t,0.00,2.00)'", og)

    def test_no_4sec_inflow_card_in_short_renderer(self):
        import inspect
        self.assertEqual(hiw.SHORTS_CARD_SEC, 0.0)
        self.assertEqual(shorts_mod.CARD_SEC, 4.0, "기존 역사 카드형 쇼츠 4초는 그대로")
        src = inspect.getsource(hiw.render_how_it_works_shorts)
        self.assertNotIn("make_card(", src)
        self.assertNotIn("본편에서 이어집니다", src)
        self.assertIn("first_boost=True", src)
        self.assertIn("SHORTS_W, SHORTS_H", src)


# ---------------------------------------------------------------- ⑦ Typecast 20만 자 상한 가드 연동
class TypecastGuardTest(Base):
    def test_guard_blocks_short_render_before_assets(self):
        # 음성(Typecast) 단계에서 20만 자 상한 가드가 차단하면 — 자산 다운로드 전에 멈춘다
        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k",
                    "pixabayKey": "TEST"}
        blocked = {"ok": False, "blocked": True, "need": 900, "remaining": 100,
                   "buffer": 500, "cap": 200000,
                   "message": "Typecast 크레딧 부족 — 생성을 차단했습니다. $9 자동 추가 결제 방지"}
        called = {"search": 0}

        def search(q, st, limit=12, page=1):
            called["search"] += 1
            return []

        with mock.patch.object(tc, "guard_budget", return_value=blocked), \
                mock.patch.object(tc, "synthesize", side_effect=AssertionError("no tts")), \
                mock.patch.object(tc, "subscription", side_effect=AssertionError("no sub")):
            with self.assertRaises(RuntimeError) as cm:
                hiw.render_how_it_works_shorts(
                    hiw.SEEDS[0], self.td, settings=settings, log=lambda *_: None,
                    searcher=search, downloader=_fake_photo_download,
                    video_searcher=lambda *a, **k: [], video_downloader=_fake_video_download,
                    bgm=False)
        self.assertIn("차단", str(cm.exception))
        self.assertIn("$9", str(cm.exception))
        self.assertEqual(called["search"], 0, "가드가 막으면 소재 다운로드도 하지 않는다")
        self.assertFalse(os.path.isfile(os.path.join(self.td, "shorts.mp4")))

    def test_typecast_path_passes_guard_and_uses_settings(self):
        def fake_synth(text, path, settings=None, **kw):
            _make_wav(path, 0.4)
            return path

        settings = {"mode": "health", "voiceEngine": "typecast", "typecastKey": "k",
                    "typecastVoiceId": tc.DEFAULT_VOICE_ID, "typecastModel": "ssfm-v30"}
        g = {"ok": True, "need": 900, "remaining": 199000, "buffer": 500, "cap": 200000}
        sc = hiw.fallback_script(hiw.SEEDS[0])
        scenes = [{"heading": b["label"], "text": b["text"]} for b in hiw.stage_beats(sc)]
        with mock.patch.object(tc, "guard_budget", return_value=g) as gb, \
                mock.patch.object(tc, "synthesize", side_effect=fake_synth) as syn:
            res = speech_mod.build_narration(scenes, os.path.join(self.td, "n"), settings,
                                             log=lambda *_: None)
        self.assertEqual(res["engine"], "typecast")
        self.assertEqual(len(res["scenes"]), 5)
        self.assertEqual(gb.call_count, 1)
        total_chars = sum(len(x["text"]) for x in scenes)
        self.assertAlmostEqual(gb.call_args.args[0], total_chars, delta=10)
        self.assertGreaterEqual(syn.call_count, 5)

    def test_default_narrator_is_speech_build_narration(self):
        # 렌더러는 speech.build_narration 을 그대로 부른다
        # v2.3.53 — Typecast 키가 없어도 resolve_engine 은 다른 성우(Gemini·무료)로 조용히 내리지 않는다
        with mock.patch.dict(os.environ, {"TYPECAST_API_KEY": ""}):
            self.assertEqual(speech_mod.resolve_engine(
                {"voiceEngine": "typecast", "typecastKey": ""}), "typecast")
        src = open(os.path.join(ROOT, "engine", "how_it_works.py"), encoding="utf-8").read()
        self.assertIn("narrator or speech_mod.build_narration", src)
        seen = {}

        def fake_narr(scenes, workdir, settings, log=None, progress=None, should_stop=None, **kw):
            seen["scenes"] = scenes
            seen["settings"] = settings
            raise RuntimeError("stop-here")

        with self.assertRaises(RuntimeError) as cm:
            hiw.render_how_it_works_shorts(
                hiw.SEEDS[0], self.td, settings={"voiceEngine": "typecast", "mode": "health"},
                log=lambda *_: None, narrator=fake_narr)
        self.assertEqual(str(cm.exception), "stop-here")
        self.assertEqual([s["text"] for s in seen["scenes"]],
                         [b["text"] for b in hiw.stage_beats(hiw.fallback_script(hiw.SEEDS[0]))])
        self.assertEqual(seen["settings"]["voiceEngine"], "typecast")


# ---------------------------------------------------------------- ⑧ 실제 FFmpeg 렌더 통합 (모킹 소재)
class RenderIntegrationTest(Base):
    def _run(self, motion=True):
        ff, fp = util_mod.find_ffmpeg(lambda *_: None)
        if not ff:
            self.skipTest("ffmpeg 없음")
        logs, cmds = [], []
        real = video_mod._run_ffmpeg

        def spy(cmd, *a, **kw):
            cmds.append(" ".join(str(c) for c in cmd))
            return real(cmd, *a, **kw)

        out = os.path.join(self.td, "out")
        with mock.patch.object(video_mod, "_run_ffmpeg", side_effect=spy):
            info = hiw.render_how_it_works_shorts(
                hiw.SEEDS[0], out, settings={"mode": "health", "pixabayKey": "TESTKEY"},
                log=logs.append, narrator=_fake_narrator, searcher=_fake_photo_search_factory(),
                downloader=_fake_photo_download, video_searcher=_fake_video_search_factory(),
                video_downloader=_fake_video_download, luma_fn=_fake_photo_luma,
                video_luma_fn=_fake_video_luma, bgm=False, motion=motion)
        return info, logs, cmds, out, ff, fp

    def test_render_short_mp4_720x1280_and_safe_zone(self):
        info, logs, cmds, out, ff, fp = self._run(motion=True)
        path = info["shortsPath"]
        self.assertEqual(os.path.basename(path), "shorts.mp4")
        self.assertTrue(os.path.isfile(path))
        self.assertGreater(os.path.getsize(path), 50000)
        ok, vinfo = video_mod.check_video(path, fp)
        self.assertTrue(ok, vinfo)
        self.assertEqual((vinfo["width"], vinfo["height"]), (720, 1280))
        self.assertGreaterEqual(vinfo["audio"], 1, "성우 음성 스트림 포함")
        # 0.9초×5 + gap 0.4×4 + xfade 0.8 + 여운 0.6 = 7.5초 근처
        self.assertGreaterEqual(info["seconds"], 6.8)
        self.assertLessEqual(info["seconds"], 8.6)
        self.assertEqual(info["width"], 720)
        self.assertEqual(info["height"], 1280)
        # 5단계 풀프레임 · 끝 카드 없음
        self.assertEqual(info["stages"], list(hiw.STAGES))
        self.assertEqual(info["beats"], 5)
        self.assertFalse(info["card"])
        self.assertEqual(info["cardSec"], 0.0)
        self.assertEqual(info["endCard"], "")
        names = []
        for dp, _dn, fns in os.walk(out):
            names += fns
        self.assertFalse(any(("끝카드" in n or "예고편" in n or "쇼츠_카드" in n) for n in names),
                         "4초 유입 카드 파일이 없어야 한다")
        # 사진 5 + 클립 2 · 자산 중복 0 · 모든 자막 프레임 9:16 안전 구역
        self.assertEqual(info["photos"], 5)
        self.assertEqual(info["videos"], 2)
        self.assertEqual(info["duplicates"], 0)
        self.assertEqual(info["uniqueAssets"], 7)
        self.assertEqual(len(set(info["assetIds"])), len(info["assetIds"]))
        self.assertEqual(info["cueCount"], len(info["frames"]))
        self.assertGreaterEqual(info["cueCount"], 10)
        for c in info["cues"]:
            self.assertTrue(os.path.isfile(c["png"]))
            box = c["box"]
            self.assertGreaterEqual(box["badge"][1], 122)
            self.assertLessEqual(max(b[3] for b in box["titleBoxes"]), 298)
            self.assertLessEqual(box["subtitle"][3], 864)
            self.assertLessEqual(box["subtitle"][2], 605 + 1)
        # 첫 프레임 밝기 보정 · 0초 검은 페이드인 없음
        joined = "\n".join(cmds)
        self.assertIn(video_mod.FIRST_FRAME_BOOST, joined)
        self.assertNotIn("fade=t=in", joined)
        # 실제 첫 프레임이 어둡지 않다
        f0 = os.path.join(self.td, "f0.png")
        subprocess.run([ff, "-v", "error", "-y", "-ss", "0", "-i", path, "-frames:v", "1", f0],
                       check=True)
        self.assertEqual(pb.image_luma(f0) >= 120.0, True)
        self.assertTrue(any("원리·공학 쇼츠 완성" in x for x in logs))
        self.assertTrue(any("끝 카드 없음" in x for x in logs))
        self.assertTrue(any("중복 0" in x for x in logs))
        # 화면 크기 720×1280 로 렌더 명령이 내려갔다
        self.assertIn("720", joined)

    def test_render_without_motion_still_valid(self):
        info, logs, cmds, out, ff, fp = self._run(motion=False)
        ok, vinfo = video_mod.check_video(info["shortsPath"], fp)
        self.assertTrue(ok, vinfo)
        self.assertEqual((vinfo["width"], vinfo["height"]), (720, 1280))
        self.assertIn(video_mod.FIRST_FRAME_BOOST, "\n".join(cmds))


# ---------------------------------------------------------------- ⑨ 서버 연결 · 배치 · 회귀 무결성
class ServerWiringTest(Base):
    def _server(self, tmp, settings=None):
        spec = importlib.util.spec_from_file_location("srv_hiw2337", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        old = (util_mod.SETTINGS_PATH, util_mod.BASE, util_mod.OUTPUT_ROOT)
        util_mod.SETTINGS_PATH = os.path.join(tmp, "설정.json")
        util_mod.BASE = tmp
        util_mod.OUTPUT_ROOT = os.path.join(tmp, "영상")
        srv.util = util_mod
        self.addCleanup(lambda: (setattr(util_mod, "SETTINGS_PATH", old[0]),
                                 setattr(util_mod, "BASE", old[1]),
                                 setattr(util_mod, "OUTPUT_ROOT", old[2])))
        util_mod.write_json(util_mod.SETTINGS_PATH, settings or {"geminiKeys": ["k"], "mode": "health"})
        return srv

    def _fake_render(self, store):
        def fake(script, out_dir, settings=None, log=print, progress=None, should_stop=None, **kw):
            store["called"] += 1
            store["script"] = script
            store["out_dir"] = out_dir
            os.makedirs(out_dir, exist_ok=True)
            p = os.path.join(out_dir, "shorts.mp4")
            with open(p, "wb") as f:
                f.write(b"\x00" * 4096)
            if progress:
                progress(10, "성우 녹음 중…")
                progress(50, "실사 소재 정리 중…")
                progress(100, "완성")
            v = hiw.validate(script)
            return {"ok": True, "shorts": "shorts.mp4", "shortsPath": p, "folder": out_dir,
                    "title": script["title"], "script": script, "scriptText": hiw.script_text(script),
                    "stages": list(hiw.STAGES), "beats": 5, "stageOrder": list(hiw.STAGES),
                    "chars": v["chars"], "estimateSeconds": v["seconds"], "seconds": 65.0,
                    "width": 720, "height": 1280, "voiceEngine": "typecast",
                    "audioDuration": 63.4, "photos": 5, "videos": 2, "fallbackBackgrounds": 0,
                    "assets": [], "assetIds": ["a", "b", "c", "d", "e", "f", "g"],
                    "uniqueAssets": 7, "duplicates": 0,
                    "credits": ["사진 · Pixer · Pixabay License · Pixabay"],
                    "assetLine": "원리·공학 실사 소재: 사진 5 · 영상 클립 2 · 코드 배경 0 · 고유 자산 7 / 7 (중복 0)",
                    "card": False, "endCard": "", "cardSec": 0.0, "fullFrameStages": True,
                    "firstBoost": True, "firstFrameBoost": video_mod.FIRST_FRAME_BOOST,
                    "cueCount": 16, "cues": [], "frames": [], "timeline": [],
                    "safeZone": shorts_mod.vertical_safe_zone(720, 1280),
                    "targetSec": [60, 72], "targetChars": [384, 460], "upload": False}
        return fake

    def test_run_pipeline_routes_how_it_works_to_independent_short(self):
        srv = self._server(self.td, settings={"mode": "health"})   # Gemini 키 없이도 쇼츠 경로는 동작
        store = {"called": 0}
        job = srv.Job("바다 한가운데 교각은 어떻게 세울까?", 5)
        job.base = {"mode": "health", "deferShare": True, "format": hiw.FORMAT,
                    "seedKey": hiw.SEEDS[0]["key"], "howItWorks": hiw.topic_payload(hiw.SEEDS[0])["howItWorks"]}
        with mock.patch.object(srv.how_mod, "render_how_it_works_shorts",
                               side_effect=self._fake_render(store)):
            srv.run_pipeline(job)
        self.assertEqual(store["called"], 1)
        self.assertEqual(job.status, "done", job.error)
        r = job.result
        self.assertEqual(r["format"], "how_it_works")
        self.assertEqual(r["video"], "shorts.mp4")
        self.assertEqual(r["shorts"], "shorts.mp4")
        self.assertEqual(r["shortsStyle"], "how_it_works")
        self.assertEqual(r["width"] if "width" in r else r["howItWorks"]["width"], 720)
        self.assertEqual(r["howItWorks"]["height"], 1280)
        self.assertIs(r["upload"], False)
        self.assertIs(r["howItWorks"]["card"], False)
        self.assertEqual(r["duration"], 65)
        self.assertTrue(r["hashtags"])
        self.assertIn("5단계로 보는 원리", r["description"])
        self.assertTrue(r["description"].strip())
        self.assertIn("#알고보면", r["description"])
        self.assertEqual(r["formatLabel"], hiw.FORMAT_LABEL)
        blob = "\n".join(job.logs)
        self.assertIn("독립 렌더 경로", blob)
        self.assertIn("upload:false", blob)
        for fn in ("shorts.mp4", "대본.md", "메타.json", "유튜브_제목설명.txt", "작업상태.json"):
            self.assertTrue(os.path.isfile(os.path.join(job.folder, fn)), fn)
        meta = json.loads(open(os.path.join(job.folder, "메타.json"), encoding="utf-8").read())
        self.assertEqual(meta["format"], "how_it_works")
        self.assertEqual(meta["width"], 720)
        self.assertIs(meta["upload"], False)
        self.assertEqual(len(meta["stages"]), 5)
        self.assertTrue(meta["hashtags"])
        self.assertTrue(meta["description"])
        txt = open(os.path.join(job.folder, "유튜브_제목설명.txt"), encoding="utf-8").read()
        self.assertIn("해시태그", txt)
        self.assertIn("설명란", txt)
        self.assertIn("#알고보면", txt)

    def test_run_pipeline_routes_when_only_payload_present(self):
        srv = self._server(self.td)
        store = {"called": 0}
        job = srv.Job("비행기 창문은 왜 둥글까?", 5)
        job.base = {"mode": "health", "deferShare": True,
                    "howItWorks": hiw.topic_payload(hiw.SEED_BY_KEY["plane_window"])["howItWorks"]}
        with mock.patch.object(srv.how_mod, "render_how_it_works_shorts",
                               side_effect=self._fake_render(store)):
            srv.run_pipeline(job)
        self.assertEqual(store["called"], 1)
        self.assertEqual(job.status, "done", job.error)
        self.assertEqual(job.result["title"], "비행기 창문은 왜 둥글까?")
        self.assertIn("독립 렌더 경로", "\n".join(job.logs))

    def test_plain_health_job_does_not_take_short_route(self):
        # how_it_works 가 아닌 일반 건강 에피소드는 기존 경로 그대로 (여기서는 Gemini 키 없음 → 기존 오류)
        srv = self._server(self.td, settings={"mode": "health"})
        store = {"called": 0}
        job = srv.Job("어깨가 아플 때 스트레칭", 5)
        job.base = {"mode": "health", "deferShare": True}
        with mock.patch.object(srv.how_mod, "render_how_it_works_shorts",
                               side_effect=self._fake_render(store)):
            srv.run_pipeline(job)
        self.assertEqual(store["called"], 0, "일반 건강 편은 독립 쇼츠 경로를 타면 안 된다")
        self.assertEqual(job.status, "error")
        self.assertIn("Gemini API 키", job.error)

    def test_run_batch_how_it_works_keeps_upload_false_default(self):
        srv = self._server(self.td)
        topic = {"title": hiw.SEEDS[1]["title"], "hook": hiw.SEEDS[1]["stages"]["hook"], "keys": [],
                 "format": hiw.FORMAT, "seedKey": "plane_window",
                 "howItWorks": hiw.topic_payload(hiw.SEED_BY_KEY["plane_window"])["howItWorks"]}
        batch = srv.BatchJob([topic], 5, {"shorts": True, "sceneSec": 12, "mode": "health",
                                          "preset": "", "subs": True, "autoComment": True},
                             {"action": "local", "slots": [], "label": "내 PC에만 저장",
                              "intervalDays": 1, "intervalLabel": "매일"})
        self.assertEqual(batch.episodes[0]["format"], hiw.FORMAT)
        self.assertTrue(batch.episodes[0]["howItWorks"]["stages"])

        def fake_pipe(job, *a, **k):
            job.folder = os.path.join(self.td, "ep1")
            os.makedirs(job.folder, exist_ok=True)
            job.result = {"title": topic["title"], "folder": job.folder, "video": "shorts.mp4",
                          "shorts": "shorts.mp4", "format": hiw.FORMAT, "upload": False}
            job.status = "done"

        with mock.patch.object(srv, "run_pipeline", side_effect=fake_pipe), \
                mock.patch.object(srv, "_share_later", return_value=None):
            srv.run_batch(batch)
        self.assertEqual(batch.status, "done")
        ep = batch.episodes[0]
        self.assertEqual(ep["upload"]["status"], "skipped")
        self.assertIn("upload:false", ep["upload"]["reason"])
        blob = "\n".join(batch.logs)
        self.assertIn("원리·공학 독립 쇼츠 — upload:false", blob)

    def test_start_auto_batch_accepts_how_payload_and_logs_route(self):
        srv = self._server(self.td)
        payload = hiw.topic_payload(hiw.SEED_BY_KEY["tetrapod"])["howItWorks"]
        started = []

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                self.target, self.args = target, args

            def start(self):
                started.append(True)

        with mock.patch.object(srv.threading, "Thread", DummyThread), \
                mock.patch.object(srv.topics_mod, "remember_topics", return_value=None):
            code, out = srv.start_auto_batch({
                "count": 1, "mode": "health", "action": "local",
                "format": hiw.FORMAT, "howItWorks": payload, "seedKey": "tetrapod"})
        self.assertEqual(code, 200, out)
        t = out["topics"][0]
        self.assertEqual(t["format"], hiw.FORMAT)
        self.assertEqual(t["title"], hiw.SEEDS[4]["title"])
        self.assertTrue(t["howItWorks"]["ok"])
        self.assertEqual(len(t["howItWorks"]["stages"]), 5)
        b = srv.BATCHES[out["id"]]
        blob = "\n".join(b.logs)
        self.assertIn("원리·공학 쇼츠 1편", blob)
        self.assertIn("upload:false", blob)
        self.assertTrue(started)

    def test_start_auto_batch_axes_rotation_picks_are_kept(self):
        # 황금 3축 켜짐(기본)이면 axes 주제를 auto 추천으로 덮지 않는다 — 배치 에피소드가 축 비율을 따른다
        srv = self._server(self.td)

        class DummyThread(object):
            def __init__(self, target=None, args=(), daemon=None, **kw):
                self.target, self.args = target, args

            def start(self):
                return None

        with mock.patch.object(srv.threading, "Thread", DummyThread), \
                mock.patch.object(srv.auto_mod, "history_titles", return_value=[]), \
                mock.patch.object(srv.topics_mod, "remember_topics", return_value=None), \
                mock.patch.object(srv.auto_mod, "pick_topics",
                                  side_effect=AssertionError("축 로테이션을 덮으면 안 된다")):
            code, out = srv.start_auto_batch({"count": 5, "mode": "health", "action": "local"})
        self.assertEqual(code, 200, out)
        topics = out["topics"]
        self.assertEqual(len(topics), 5)
        self.assertEqual([t["axis"] for t in topics],
                         ["health", "money", "home", "health", "health"])
        self.assertNotIn("format", topics[2])
        # 10편 로테이션(생활상식 2편 중 1편 원리·공학)은 golden_axes 단위으로 보장 (test_v2336)
        got = gx.pick_topics(10, exclude=[], settings={})
        hows = [g for g in got if g.get("format") == hiw.FORMAT]
        self.assertEqual(len(hows), 1)
        self.assertTrue(hows[0]["howItWorks"]["ok"])
        self.assertEqual(len(hows[0]["howItWorks"]["stages"]), 5)

    def test_upload_payload_single_upload_for_how_short(self):
        res = {"folder": "/tmp/x", "title": "바다 교각", "titles": ["바다 교각"],
               "video": "shorts.mp4", "shorts": "shorts.mp4", "format": hiw.FORMAT,
               "description": "설명", "hashtags": ["#알고보면"], "tags": ["원리"],
               "mode": "health"}
        p = auto_mod.upload_payload(res)
        self.assertTrue(p["video_path"].endswith("shorts.mp4"))
        self.assertEqual(p["shorts_path"], "", "같은 파일을 본편+쇼츠로 두 번 올리지 않는다")
        # 기존 본편+쇼츠 세트는 그대로 둘 다 올린다
        res2 = dict(res, video="본편.mp4", shorts="쇼츠_예고편.mp4", format="")
        p2 = auto_mod.upload_payload(res2)
        self.assertTrue(p2["shorts_path"].endswith("쇼츠_예고편.mp4"))

    def test_existing_health_money_essay_paths_preserved(self):
        # 건강 50% · 연금 30% · 생활상식 20% · essay 경로 그대로
        self.assertEqual(gx.DEFAULT_RATIOS, {"health": 50, "money": 30, "home": 20})
        got = gx.pick_topics(10, exclude=[], settings={})
        self.assertEqual([g["axis"] for g in got].count("health"), 5)
        self.assertEqual([g["axis"] for g in got].count("money"), 3)
        homes = [g for g in got if g["axis"] == "home"]
        self.assertEqual(len(homes), 2)
        self.assertEqual(sum(1 for g in homes if g.get("format") == hiw.FORMAT), 1)
        self.assertEqual(gx.counts_for(10), {"health": 5, "money": 3, "home": 2})
        self.assertEqual(health_mod.HEALTH_BRIGHT_MIN, 58.0)
        self.assertEqual(health_mod.DEFAULT_CHANNEL_NAME, "알고보면 TV")
        # v2.3.77 — 864 → 653 (유튜브 쇼츠 하단 UI 위 62% 안전선)
        self.assertEqual(shorts_mod.vertical_safe_zone()["subBottom"], 653)
        from engine import essay as essay_mod
        self.assertTrue(hasattr(essay_mod, "make_essay_frame"))
        self.assertTrue(hasattr(essay_mod, "ESSAY_GRADE"))
        # 업로드 안전 기본값 upload:false 그대로
        self.assertFalse(pace_mod.normalize({})["upload"])
        self.assertIs(util_mod.DEFAULT_SETTINGS.get("pace", {}).get("upload"), False)
        # 서버의 기존 건강·essay·카드형 쇼츠 경로가 그대로 남아 있다
        src = open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for w in ("from engine import how_it_works as how_mod", "def _run_how_it_works_pipeline",
                  "how_mod.is_how_it_works_job", "shorts_mod.make_health_frame(",
                  "essay_mod.make_essay_frame(", "_run_how_it_works_pipeline(job, s)",
                  "def start_auto_batch(", "shorts_mod.make_card_frame(",
                  "def _stick_shorts(", "elif health_on:", "elif essay_on:"):
            self.assertIn(w, src, w)
        self.assertIn("shorts_mod.make_health_frame(", src)
        # v2.3.36 의 서버 설정·로그 연결도 그대로
        for w in ("axes_mod.how_line(s)", "how_mod.summary_line()", "howItWorksEnabled",
                  "howItWorksShare", "axes_mod.pick_topics"):
            self.assertIn(w, src, w)

    def test_settings_endpoint_and_state_unchanged(self):
        srv = self._server(self.td)
        st = srv.state_payload()
        self.assertEqual((st.get("topicAxes") or {}).get("howItWorks"), {"enabled": True, "share": 50})
        self.assertIn("원리·공학", (st.get("topicAxes") or {}).get("line", ""))


if __name__ == "__main__":
    unittest.main()
