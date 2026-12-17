# -*- coding: utf-8 -*-
"""0원(무료) 품질 점검 — 영상미·해설·오디오·썸네일·유튜브 설명란이 허술하지 않은지 확인한다.

    python -m unittest tests.test_quality -v
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import auto as auto_mod  # noqa: E402
from engine import images as img_mod  # noqa: E402
from engine import music as music_mod  # noqa: E402
from engine import script as script_mod  # noqa: E402
from engine import thumbnail as thumb_mod  # noqa: E402
from engine import util  # noqa: E402
from engine import video as video_mod  # noqa: E402


class ZeroCostDefaultsTest(unittest.TestCase):
    def test_defaults_are_free(self):
        s = util.DEFAULT_SETTINGS
        self.assertEqual(s["imageEngine"], "free")
        self.assertEqual(s["voiceEngine"], "free")
        self.assertFalse(s["veoOpening"])
        self.assertEqual(s["bgmVolume"], 0.11)
        self.assertEqual(s["sceneSec"], 12)

    def test_free_plan_needs_no_paid_key(self):
        est = __import__("engine.cost", fromlist=["estimate"]).estimate(5, "free", False, "free")
        self.assertEqual(est["total"], 0)


class FreeGeminiRotationTest(unittest.TestCase):
    """무료 키 여러 개를 돌려 쓰고 429를 넘겨 0원으로 대본을 받아 오는지."""

    def setUp(self):
        self.old = script_mod._http
        self.seen_keys = []

    def tearDown(self):
        script_mod._http = self.old

    def test_second_key_used_after_429(self):
        def fake_http(url, payload=None, timeout=180):
            key = url.split("key=")[-1]
            self.seen_keys.append(key)
            if key == "k1":
                return {"error": {"message": "quota"}, "_status": 429}
            return {"candidates": [{"content": {"parts": [{"text": "대본 문장입니다."}]}}]}

        script_mod._http = fake_http

        class G(script_mod.Gemini):
            def discover_models(self):
                return ["gemini-2.5-flash"]

        g = G(["k1", "k2"], log=lambda *_: None)
        out = g.generate("프롬프트")
        self.assertEqual(out, "대본 문장입니다.")
        self.assertIn("k2", self.seen_keys)
        self.assertEqual(len(self.seen_keys), 2)


class ImagePromptTest(unittest.TestCase):
    def setUp(self):
        # v2.3.16 — 이 시험들은 '편집 다큐 일러스트' 화풍의 규칙을 지킨다 (기본 화풍은 실사 시네마틱)
        img_mod.set_look("editorial")

    def tearDown(self):
        img_mod.set_look("cinematic")

    def test_prompt_has_cinematic_spec(self):
        # v2.3.6 — 화풍이 '밝고 선명한 현대 다큐 일러스트'로 바뀌었다(어둡고 올드한 문구 제거).
        p = img_mod.scene_prompt({"imagePromptEn": "a lone scholar in a hanok courtyard",
                                  "shot": "wide establishing shot"}, 0)
        low = p.lower()
        for token in ("modern high-definition historical documentary illustration",
                      "bright natural daylight", "crisp clean lighting",
                      "vibrant balanced colors", "no text", "no watermark", "no logo",
                      "wide establishing shot"):
            self.assertIn(token, low, token)
        for gone in ("chiaroscuro", "muted", "film grain", "sepia", "golden rim"):
            self.assertNotIn(gone, low, gone)

    def test_prompt_never_asks_for_letters(self):
        p = img_mod.scene_prompt({"imagePromptEn": "market street", "keyword_en": "market"}, 1)
        self.assertIn("no lettering", p.lower())
        self.assertIn("no signage", p.lower())

    def test_prompt_falls_back_to_keywords(self):
        p = img_mod.scene_prompt({"keyword_en": "Cheomseongdae at night"}, 2)
        self.assertIn("Cheomseongdae at night", p)

    def test_shots_alternate(self):
        used = set()
        for i in range(6):
            p = img_mod.scene_prompt({"imagePromptEn": "x"}, i)
            hits = [s for s in img_mod.SHOTS if s in p]
            self.assertEqual(len(hits), 1, p)
            used.add(hits[0])
        self.assertGreaterEqual(len(used), 4)


class FreeImagePlanTest(unittest.TestCase):
    """무료 엔진이 사진을 못 구해도 모든 장면이 채워져 영상이 멈추지 않는지 (0원)."""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.old = img_mod._free_ai_images
        self.old_fill = img_mod._unique_fill_one
        img_mod._free_ai_images = lambda *a, **k: {}
        # v2.3.15 — 빈 칸은 '다른 그림 재시도'를 거친 뒤 대체 카드가 된다(시험은 네트워크 없이 확인)
        img_mod._unique_fill_one = lambda *a, **k: None

    def tearDown(self):
        img_mod._free_ai_images = self.old
        img_mod._unique_fill_one = self.old_fill
        shutil.rmtree(self.td, ignore_errors=True)

    def test_placeholder_fills_every_scene(self):
        scenes = [{"heading": "장면 %d" % i, "keyword_ko": "테스트", "keyword_en": "test"}
                  for i in range(4)]
        out = img_mod.build_image_plan(scenes, {"title": "테스트"}, self.td,
                                       log=lambda *_: None, settings={"imageEngine": "free"})
        self.assertEqual(len(out), 4)
        for rec in out:
            self.assertTrue(os.path.isfile(rec["path"]))
        self.assertTrue(all(r["source"] == "placeholder" for r in out))

    def test_paid_engine_without_key_says_free_alternative(self):
        with self.assertRaises(RuntimeError) as ctx:
            img_mod.build_image_plan([{"heading": "x"}], {}, self.td,
                                     log=lambda *_: None, settings={"imageEngine": "nano3"})
        self.assertIn("0원", str(ctx.exception))


class TimingTest(unittest.TestCase):
    """컷 전환이 내레이션 전환과 같은 순간에 시작되는지 (장면 수와 무관)."""

    def test_dissolve_matches_voice(self):
        durs = [9.4, 12.1, 8.0, 15.6, 11.2]
        rows = video_mod.sequence_offsets(durs, gap=0.8)
        for r in rows:
            self.assertAlmostEqual(r["pictureStart"], r["voiceStart"], places=2)
        # 그림이 음성보다 먼저 끝나지 않는다
        total_pic = rows[-1]["pictureStart"] + rows[-1]["duration"]
        total_voice = rows[-1]["voiceStart"] + durs[-1]
        self.assertGreater(total_pic, total_voice)

    def test_tail_includes_gap_and_dissolve(self):
        self.assertAlmostEqual(video_mod.scene_tail(0.8), 0.8 + video_mod.XFADE, places=3)
        self.assertAlmostEqual(video_mod.scene_tail(1.0), 1.0 + video_mod.XFADE, places=3)

    def test_motion_is_slow_and_varied(self):
        """v2.3.4 — 8가지 움직임(줌인/아웃·좌우/상하/대각)에 줌 양 4.5~8%로 장면마다 다르다."""
        rows = [video_mod._motion(i, 300) for i in range(8)]
        self.assertGreaterEqual(len({(z[1], z[2]) for z in rows}), 6)
        deltas = []
        for z, x, y in rows:
            m = re.search(r"0\.(\d{3})", z)
            self.assertIsNotNone(m, z)
            deltas.append(int(m.group(1)) / 1000.0)
        self.assertGreaterEqual(min(deltas), 0.04)
        self.assertLessEqual(max(deltas), 0.09)
        self.assertGreaterEqual(len(set(deltas)), 5)       # 장면마다 줌 속도가 다르다
        self.assertIn("on/299*on/299*(3-2*on/299)", rows[0][0])   # 시작·끝이 부드러운 곡선


class NarrationReportTest(unittest.TestCase):
    def test_counts_report_tone(self):
        s = [{"text": "그는 문을 열었다. 젖은 흙 냄새가 올라왔다. 이것은 충격적입니다."},
             {"text": "조선왕조실록에 따르면 이 배는 침몰했다. 그런데 그날 밤 바다로 나갔던 사람들은 "
                      "배가 부서지는 소리를 듣고도 끝까지 노를 젓고 있었다는 기록이 남아 있다. "
                      "하지만 아무도 그 이유를 몰랐다."}]
        rep = script_mod.narration_report(s)
        self.assertEqual(rep["scenes"], 2)
        self.assertGreaterEqual(rep["banned"], 2)
        self.assertGreaterEqual(rep["longSentences"], 1)
        self.assertGreaterEqual(rep["sensory"], 1)
        self.assertIn("상투어", script_mod.report_text(rep))

    def test_prompt_demands_spoken_rhythm(self):
        style = script_mod.STYLE
        for word in ("낭독체", "25자", "감각", "따라서", "여러분"):
            self.assertIn(word, style, word)


class ThumbnailTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _base(self):
        from PIL import Image, ImageDraw
        p = os.path.join(self.td, "base.jpg")
        im = Image.new("RGB", (1600, 900), (60, 52, 44))
        ImageDraw.Draw(im).rectangle([300, 200, 1200, 700], fill=(120, 110, 95))
        im.save(p, "JPEG", quality=90)
        return p

    def test_text_is_legible(self):
        from PIL import Image
        out = os.path.join(self.td, "thumb.png")
        thumb_mod.make_thumbnail(self._base(), out, ["별을 읽은 탑", "숨은 숫자 362"])
        with Image.open(out) as im:
            self.assertEqual(im.size, (1280, 720))
            px = im.convert("L").load()
            bright = 0
            # v2.3.17 — 「만물상」 구도에서는 글자가 왼쪽 여백(0~42%) 안에만 있다
            for y in range(int(720 * 0.14), 720, 2):
                for x in range(0, int(1280 * 0.42), 2):
                    if px[x, y] >= 200:
                        bright += 1
            self.assertGreater(bright, 500, "썸네일 글자가 밝게 얹히지 않음")
            top = im.convert("L").crop((0, 0, 1280, 40))
            self.assertIsNotNone(top)

    def test_empty_lines_use_default(self):
        from PIL import Image
        out = os.path.join(self.td, "thumb2.png")
        thumb_mod.make_thumbnail(self._base(), out, [])
        with Image.open(out) as im:
            self.assertEqual(im.size, (1280, 720))


class AudioTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.ffmpeg, _ = util.find_ffmpeg()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _vol(self, path):
        p = subprocess.run([self.ffmpeg, "-hide_banner", "-i", path, "-af", "volumedetect",
                            "-f", "null", "-"], capture_output=True, text=True)
        out = p.stderr
        mean = maxv = None
        for line in out.splitlines():
            if "mean_volume:" in line:
                mean = float(line.split("mean_volume:")[1].split("dB")[0])
            if "max_volume:" in line:
                maxv = float(line.split("max_volume:")[1].split("dB")[0])
        return mean, maxv

    def test_bgm_has_headroom(self):
        bgm = os.path.join(self.td, "bgm.wav")
        music_mod.make_bgm(bgm, 4.0, volume=0.11)
        mean, maxv = self._vol(bgm)
        self.assertIsNotNone(mean)
        self.assertGreater(mean, -25)       # 완전 무음은 아니다
        self.assertLessEqual(maxv, -4)      # 피크 0.55 → 약 -5dB, 클리핑 없음
        self.assertLess(maxv, 0.0)

    def test_mix_keeps_voice_on_top(self):
        nar = os.path.join(self.td, "nar.wav")
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=210:duration=3", "-af", "volume=0.5",
                        "-c:a", "pcm_s16le", nar], check=True)
        bgm = os.path.join(self.td, "bgm.wav")
        music_mod.make_bgm(bgm, 5.0, volume=0.11)
        out = os.path.join(self.td, "mix.wav")
        music_mod.mix_audio(nar, bgm, out, self.ffmpeg, volume=0.11, total=3)
        mean, maxv = self._vol(out)
        self.assertLess(mean, -8)          # 과하게 크지 않다 (방송 기준)
        self.assertGreater(mean, -30)      # 너무 작지도 않다
        self.assertLessEqual(maxv, -0.5)   # 피크 억제


class DescriptionTest(unittest.TestCase):
    def _meta(self):
        return {"titles": ["제목"], "description": "경주 한복판에 숨은 숫자가 있었습니다.",
                "hashtags": ["#역사", "#신라"], "tags": ["첨성대"], "playlist": "경주",
                "pinned_comment": "여러분은 어떻게 생각하시나요?"}

    def _chapters(self):
        return [{"t": 0, "label": "오프닝"}, {"t": 120, "label": "별을 읽는 탑"},
                {"t": 260, "label": "숫자 362"}]

    def _data(self):
        return {"pages": [{"title": "첨성대", "site": "위키백과", "url": "https://ko.wikipedia.org/wiki/x"}]}

    def test_description_bundle_is_complete(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_desc", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        credits = [{"file": "Cheomseongdae.jpg", "artist": "홍길동", "license": "CC BY-SA",
                    "page": "https://commons.wikimedia.org/wiki/File:x"}]
        desc = srv._description_text(self._meta(), self._chapters(), self._data(), credits)
        self.assertIn("00:00", desc)
        self.assertIn("02:00", desc)                       # 120초 = 02:00
        self.assertIn(srv.AI_NOTICE, desc)
        self.assertIn("자료:", desc)
        self.assertIn("#역사", desc)
        self.assertIn("Cheomseongdae.jpg", desc)
        self.assertIn("CC BY-SA", desc)
        order = [desc.index(x) for x in ("00:00", "02:00", "04:20")]
        self.assertEqual(order, sorted(order))

    def test_chapters_are_spaced_and_ordered(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_chap", os.path.join(ROOT, "서버.py"))
        srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(srv)
        plan = {"scenes": [{"heading": "장면 %d" % i} for i in range(30)]}
        scenes = [{"text": "문장"} for _ in range(30)]
        scene_plan = [{"duration": 12.8} for _ in range(30)]
        ch = srv._chapters(scene_plan, plan, scenes)
        self.assertEqual(ch[0]["t"], 0)
        times = [c["t"] for c in ch[1:]]
        self.assertEqual(times, sorted(times))
        for a, b in zip(times, times[1:]):
            self.assertGreaterEqual(b - a, 40)      # v2.3.4 — 레퍼런스처럼 촘촘하게(최소 25초)
        self.assertGreaterEqual(len(ch), 6)          # 6분 영상이면 7~9챕터
        breaks = srv._ad_breaks(scene_plan, 384)
        self.assertTrue(all(30 < b < 384 - 30 for b in breaks))
        self.assertEqual(breaks, sorted(breaks))

    def test_upload_payload_respects_limits(self):
        long_title = "가" * 150
        p = auto_mod.upload_payload({"title": long_title, "folder": "/tmp",
                                     "titles": [long_title], "description": "설명"})
        self.assertLessEqual(len(p["title"]), 100)
        self.assertLessEqual(len(p["description"]), 4900)
        self.assertIn(auto_mod.AI_NOTICE, p["description"])


class UiOneClickTest(unittest.TestCase):
    """첫 화면 큰 원클릭 버튼과 접히는 세부 옵션 — 초보자 화면 점검."""

    def setUp(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.html = f.read()

    def test_hero_button_first_and_wired(self):
        hero = self.html.find('id="heroCard"')
        auto = self.html.find('id="autoCard"')
        self.assertGreater(hero, 0)
        self.assertLess(hero, auto, "원클릭 카드가 세부 옵션보다 위에 있어야 한다")
        self.assertIn('onclick="oneClickStart()"', self.html)
        self.assertIn("⚡ 한 번에 끝내기", self.html)
        self.assertIn("function oneClickStart()", self.html)

    def test_details_are_folded(self):
        self.assertIn('<details class="card" id="manualCard">', self.html)
        self.assertNotIn('<details class="adv" open id="autoAdv">', self.html)

    def test_all_referenced_ids_exist(self):
        import re
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        from collections import Counter
        dup = [k for k, v in Counter(ids).items() if v > 1]
        self.assertEqual(dup, [])
        refs = set(re.findall(r"getElementById\('([^']+)'\)", self.html))
        self.assertEqual(sorted(r for r in refs if r not in ids), [])

    def test_remote_badge_present(self):
        self.assertIn('id="rcPill"', self.html)
        self.assertIn("원격 명령 대기 중", self.html)
        self.assertIn("function renderRemote(r)", self.html)


class RemoteQueueTest(unittest.TestCase):
    """원격 명령이 수동 제작과 같은 큐를 쓰고, 돌고 있으면 끼어들지 않는지."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_q", os.path.join(ROOT, "서버.py"))
        self.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.srv)
        self.td = tempfile.mkdtemp()
        self.old_settings = util.SETTINGS_PATH
        util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        s = dict(util.DEFAULT_SETTINGS)
        s["geminiKeys"] = ["FAKE"]
        util.save_settings(s)
        self.old_pick = self.srv.auto_mod.pick_topics
        self.old_run = self.srv.run_batch
        self.srv.auto_mod.pick_topics = lambda n, **k: [{"title": "테스트 주제", "hook": ""}]
        self.srv.run_batch = lambda b: None
        self.old_base = util.BASE
        util.BASE = self.td
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None

    def tearDown(self):
        self.srv.auto_mod.pick_topics = self.old_pick
        self.srv.run_batch = self.old_run
        util.SETTINGS_PATH = self.old_settings
        util.BASE = self.old_base
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None
        shutil.rmtree(self.td, ignore_errors=True)

    def test_start_creates_batch_and_blocks_second(self):
        code, out = self.srv.start_auto_batch({"count": 1, "action": "local", "minutes": 5,
                                               "sceneSec": 12, "input": ""})
        self.assertEqual(code, 200, msg=str(out))
        self.assertEqual(len(out["topics"]), 1)
        self.assertIn(out["id"], self.srv.BATCHES)
        code2, out2 = self.srv.start_auto_batch({"count": 1, "action": "local"})
        self.assertEqual(code2, 409)
        self.assertIn("진행 중", out2["error"])

    def test_remote_execute_local_runs(self):
        res = self.srv._remote_execute({"kind": "auto_batch", "count": 1, "minutes": 5,
                                        "sceneSec": 12, "topic": "", "publishMode": "local",
                                        "approved": True})
        self.assertTrue(res["ok"], msg=str(res))
        self.assertEqual(res["topics"], ["테스트 주제"])

    def test_remote_execute_waits_when_busy(self):
        self.srv.RUNNING["id"] = "someone-else"
        res = self.srv._remote_execute({"kind": "auto_batch", "count": 1, "publishMode": "local"})
        self.assertFalse(res["ok"])
        self.assertTrue(res["retry"])

    def test_remote_execute_needs_youtube_for_upload(self):
        res = self.srv._remote_execute({"kind": "auto_batch", "count": 1,
                                        "publishMode": "youtube_schedule"})
        self.assertFalse(res["ok"])
        self.assertFalse(res.get("retry"))
        self.assertIn("유튜브", res["error"])


class OneClickLocalTest(unittest.TestCase):
    """v2.2.3 — 유튜브 미연결에서 노란 큰 버튼은 진짜 '내 PC 저장'으로 시작한다."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("srv_click", os.path.join(ROOT, "서버.py"))
        self.srv = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.srv)
        self.td = tempfile.mkdtemp()
        self.old_settings = util.SETTINGS_PATH
        self.old_base = util.BASE
        util.SETTINGS_PATH = os.path.join(self.td, "설정.json")
        util.BASE = self.td
        s = dict(util.DEFAULT_SETTINGS)
        s["geminiKeys"] = ["FAKE"]
        util.save_settings(s)
        self.old_pick = self.srv.auto_mod.pick_topics
        self.old_run = self.srv.run_batch
        self.srv.auto_mod.pick_topics = lambda n, **k: [{"title": "테스트 주제", "hook": ""}]
        self.srv.run_batch = lambda b: None
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None
        self.old_yt = self.srv.yt_mod.is_connected

    def tearDown(self):
        self.srv.yt_mod.is_connected = self.old_yt
        self.srv.auto_mod.pick_topics = self.old_pick
        self.srv.run_batch = self.old_run
        util.SETTINGS_PATH = self.old_settings
        util.BASE = self.old_base
        self.srv.BATCHES.clear()
        self.srv.RUNNING["id"] = None
        shutil.rmtree(self.td, ignore_errors=True)

    def _start(self, action="scheduled"):
        return self.srv.start_auto_batch({"count": 1, "action": action, "minutes": 5,
                                          "sceneSec": 12, "input": ""})

    def test_scheduled_downgrades_to_local_without_youtube(self):
        self.srv.yt_mod.is_connected = lambda: False
        code, out = self._start("scheduled")
        self.assertEqual(code, 200, msg=str(out))
        self.assertEqual(out["action"], "local")
        self.assertIn("유튜브", out["warning"])
        batch = self.srv.BATCHES[out["id"]]
        self.assertEqual(batch.plan["action"], "local")
        self.assertEqual(batch.plan["slots"], [""])

    def test_unlisted_downgrades_to_local_without_youtube(self):
        self.srv.yt_mod.is_connected = lambda: False
        code, out = self._start("unlisted")
        self.assertEqual(code, 200, msg=str(out))
        self.assertEqual(out["action"], "local")

    def test_scheduled_kept_when_youtube_connected(self):
        self.srv.yt_mod.is_connected = lambda: True
        code, out = self._start("scheduled")
        self.assertEqual(code, 200, msg=str(out))
        self.assertEqual(out["action"], "scheduled")
        self.assertEqual(out["warning"], "")
        self.assertNotEqual(self.srv.BATCHES[out["id"]].plan["slots"], [""])

    def test_remote_youtube_command_still_refused(self):
        """원격 명령으로 명시적 youtube_schedule 을 보낼 때는 기존 거부 가드를 유지한다."""
        self.srv.yt_mod.is_connected = lambda: False
        res = self.srv._remote_execute({"kind": "auto_batch", "count": 1,
                                        "publishMode": "youtube_schedule"})
        self.assertFalse(res["ok"])
        self.assertIn("유튜브", res["error"])
        self.assertEqual(self.srv.BATCHES, {})

    def test_chosen_topics_remembered(self):
        self.srv.yt_mod.is_connected = lambda: False
        self._start("local")
        titles = [r["title"] for r in self.srv.topics_mod.load_topic_memory()]
        self.assertIn("테스트 주제", titles)


class OneClickHtmlTest(unittest.TestCase):
    """화면(index.html)과 서버가 같은 약속을 쓰는지 — 미연결이면 local."""

    def setUp(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            self.html = f.read()

    def test_one_click_uses_local_when_youtube_missing(self):
        self.assertIn("ytOk ? 'golden' : 'local'", self.html)
        self.assertIn("function oneClickStart()", self.html)
        # 예약 발행이라고 안내했다가 막히는 문구는 남기지 않는다
        self.assertNotIn("S.auto.action = 'scheduled'; S.auto.interval = 1;", self.html)

    def test_hero_note_matches_connection(self):
        self.assertIn("전용 채널이 연결되지 않았습니다", self.html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
