# -*- coding: utf-8 -*-
"""v2.2.5 — 본편 1편 + 유입용 세로 쇼츠 1편 세트.

성재님: "이방식으로 쇼츠하나 본편하나 만드는패턴으로 업데이트해"
· 본편에서 가장 긴장감 있는 50~60초를 잘라 1분 이내 세로 쇼츠를 만든다 (추가 AI 비용 0원)
· 끝에 '본편에서 이어집니다' 카드를 붙인다
· 유튜브에는 본편과 쇼츠가 한 세트로 올라가고, 쇼츠 설명에 본편 제목·링크가 자동으로 들어간다

    python -m unittest tests.test_shorts -v
"""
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

from engine import auto as auto_mod          # noqa: E402
from engine import shorts as shorts_mod      # noqa: E402
from engine import video as video_mod        # noqa: E402
from engine import util                      # noqa: E402


def plan_of(*durs):
    return [{"image": "x", "duration": d} for d in durs]


class PickWindowTest(unittest.TestCase):
    def test_window_fits_under_one_minute(self):
        start, dur = shorts_mod.pick_window(plan_of(*[12] * 30), total=350)
        self.assertEqual(dur, round(shorts_mod.TARGET - shorts_mod.CARD_SEC, 2))
        self.assertLessEqual(dur + shorts_mod.CARD_SEC, shorts_mod.SHORTS_MAX)
        self.assertGreaterEqual(start, 0)

    def test_short_video_uses_everything(self):
        start, dur = shorts_mod.pick_window(plan_of(*[10] * 3), total=28)
        self.assertEqual(start, 0.0)
        self.assertAlmostEqual(dur, 28.0, places=1)

    def test_first_scene_wins_when_nothing_stands_out(self):
        scenes = [{"text": "그날 성문은 조용했습니다."} for _ in range(8)]
        start, _dur = shorts_mod.pick_window(plan_of(*[12] * 8), scenes, total=100)
        self.assertEqual(start, 0.0)

    def test_tension_scene_beats_boring_opening(self):
        scenes = [{"text": "조용한 아침이었습니다."},
                  {"text": "그런데 그 순간, 아무도 몰랐던 반전이 시작됐습니다. 왜?"},
                  {"text": "결국 그는 돌아섰습니다. 문제는 그다음이었습니다. 정말?"},
                  {"text": "이야기는 여기서 끝납니다."}]
        start, _dur = shorts_mod.pick_window(plan_of(*[12] * 4), scenes, total=200)
        offs = shorts_mod.scene_offsets(plan_of(*[12] * 4))
        self.assertIn(start, [round(x, 2) for x in offs])
        self.assertNotEqual(start, 0.0)
        self.assertNotEqual(start, round(offs[-1], 2), "마지막 여운 대목은 고르지 않는다")

    def test_window_never_runs_past_the_end(self):
        scenes = [{"text": "그런데 왜? 정말?"} for _ in range(6)]
        start, dur = shorts_mod.pick_window(plan_of(*[12] * 6), scenes, total=72)
        self.assertLessEqual(round(start + dur, 2), 72.2)

    def test_empty_plan_is_safe(self):
        start, dur = shorts_mod.pick_window([], [], total=0)
        self.assertEqual(start, 0.0)
        self.assertGreater(dur, 10)

    def test_offsets_count_dissolve_overlap(self):
        offs = shorts_mod.scene_offsets(plan_of(12, 12, 12))
        self.assertEqual(offs, [0.0, 11.2, 22.4])


class HookScoreTest(unittest.TestCase):
    def test_hook_words_and_questions_rank_higher(self):
        plain = shorts_mod.hook_score("성문이 닫혔습니다. 사람들이 걸었습니다.")
        hook = shorts_mod.hook_score("그런데 그 순간, 아무도 몰랐던 반전. 왜 그랬을까요? 정말?")
        self.assertGreater(hook, plain)
        self.assertEqual(shorts_mod.hook_score(""), 0.0)


class CardTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hs_card_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_card_is_1080x1920_with_visible_text(self):
        from PIL import Image
        p = os.path.join(self.td, "card.png")
        shorts_mod.make_card(p, "왕건과 궁예, 고려 개국의 갈림길", line2="본편 전체 보기")
        self.assertTrue(os.path.isfile(p))
        with Image.open(p) as im:
            self.assertEqual(im.size, (1080, 1920))
            px = im.convert("L").load()
            bright = sum(1 for y in range(0, 1920, 4) for x in range(0, 1080, 4)
                         if px[x, y] >= 170)
        self.assertGreater(bright, 200, "카드 글씨가 밝게 그려지지 않았습니다")

    def test_inflow_note(self):
        note = shorts_mod.inflow_note("왕건과 궁예", "https://youtu.be/abc")
        self.assertIn("본편에서 이어집니다", note)
        self.assertIn("왕건과 궁예", note)
        self.assertIn("https://youtu.be/abc", note)


class ShortsUploadMetaTest(unittest.TestCase):
    def payload(self):
        return {"title": "왕건과 궁예", "hashtags": ["#역사", "#고려"], "tags": ["역사"]}

    def test_shorts_description_points_to_main(self):
        d = auto_mod.shorts_description(self.payload(), "https://youtu.be/MAIN1", "왕건과 궁예")
        self.assertTrue(d.startswith("본편에서 이어집니다"))
        self.assertIn("왕건과 궁예", d)
        self.assertIn("https://youtu.be/MAIN1", d)
        self.assertIn("#Shorts", d)
        self.assertIn(auto_mod.AI_NOTICE, d)

    def test_upload_episode_uploads_main_and_shorts_as_a_set(self):
        td = tempfile.mkdtemp(prefix="hs_up_")
        try:
            for n in ("본편.mp4", "쇼츠_예고편.mp4"):
                with open(os.path.join(td, n), "wb") as f:
                    f.write(b"x" * 32)
            result = {"title": "왕건과 궁예", "titles": ["왕건과 궁예"], "description": "설명",
                      "folder": td, "video": "본편.mp4", "shorts": "쇼츠_예고편.mp4",
                      "shortsSec": 49.0}
            calls = []

            def uploader(path, title, desc, **kw):
                calls.append({"path": path, "title": title, "desc": desc, "kw": kw})
                return {"videoId": "V%d" % len(calls), "url": "https://youtu.be/V%d" % len(calls),
                        "privacy": kw.get("privacy")}

            up = auto_mod.upload_episode(result, "unlisted", uploader=uploader, log=lambda *_: None)
            self.assertEqual(len(calls), 2)
            self.assertTrue(calls[1]["path"].endswith("쇼츠_예고편.mp4"))
            self.assertIn("https://youtu.be/V1", calls[1]["desc"])
            self.assertIn("본편에서 이어집니다", calls[1]["desc"])
            self.assertIn("#Shorts", calls[1]["title"])
            self.assertTrue(up["shorts"]["url"].startswith("https://youtu.be/"))
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_payload_keeps_shorts_fields(self):
        p = auto_mod.upload_payload({"folder": "/tmp/ep", "video": "본편.mp4",
                                     "shorts": "쇼츠_예고편.mp4", "titles": ["제목"],
                                     "shortsSec": 49.0})
        self.assertTrue(p["shorts_path"].endswith("쇼츠_예고편.mp4"))
        self.assertIn("#Shorts", p["shorts_title"])


class CutWithFfmpegTest(unittest.TestCase):
    """실제 ffmpeg — 9:16 · 1분 이내 · 마지막에 카드."""

    @classmethod
    def setUpClass(cls):
        try:
            cls.ff, cls.fp = util.find_ffmpeg()
        except Exception:
            raise unittest.SkipTest("ffmpeg 없음")

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hs_cut_")
        self.src = os.path.join(self.td, "본편.mp4")
        subprocess.run([self.ff, "-v", "error", "-y",
                        "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=25:duration=30",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=30",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-shortest", self.src], check=True)

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def probe(self, path):
        out = subprocess.run([self.fp, "-v", "error", "-select_streams", "v:0",
                              "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                             capture_output=True, text=True).stdout.strip()
        dur = util.probe_duration(path, self.fp)
        audio = subprocess.run([self.fp, "-v", "error", "-select_streams", "a:0",
                                "-show_entries", "stream=codec_name", "-of", "csv=p=0", path],
                               capture_output=True, text=True).stdout.strip()
        return out.replace(" ", ""), round(dur, 1), audio

    def test_cut_plus_card_is_vertical_and_under_a_minute(self):
        card = shorts_mod.make_card(os.path.join(self.td, "card.png"), "왕건과 궁예")
        out = os.path.join(self.td, "쇼츠.mp4")
        video_mod.make_shorts(self.src, out, self.ff, 2.0, 24.0, card=card,
                              card_sec=shorts_mod.CARD_SEC)
        size, dur, audio = self.probe(out)
        self.assertEqual(size, "1080,1920")
        self.assertAlmostEqual(dur, 28.0, delta=1.0)
        self.assertLessEqual(dur, shorts_mod.SHORTS_MAX)
        self.assertTrue(audio.startswith("aac"), audio)

    def test_plain_cut_without_card(self):
        out = os.path.join(self.td, "plain.mp4")
        video_mod.make_shorts(self.src, out, self.ff, 0.0, 10.0)
        size, dur, audio = self.probe(out)
        self.assertEqual(size, "1080,1920")
        self.assertAlmostEqual(dur, 10.0, delta=0.8)

    def test_bad_card_falls_back_to_cut(self):
        out = os.path.join(self.td, "fallback.mp4")
        video_mod.make_shorts(self.src, out, self.ff, 0.0, 8.0,
                              card=os.path.join(self.td, "없는카드.png"), card_sec=4.0)
        size, dur, _audio = self.probe(out)
        self.assertEqual(size, "1080,1920")
        self.assertAlmostEqual(dur, 8.0, delta=0.8)


class ServerWiringTest(unittest.TestCase):
    """서버 파이프라인이 실제로 새 쇼츠를 쓰는지 (소스 계약)."""

    def setUp(self):
        with open(os.path.join(ROOT, "서버.py"), encoding="utf-8") as f:
            self.src = f.read()

    def test_pipeline_uses_pick_window_and_card(self):
        self.assertIn("shorts_mod.pick_window(", self.src)
        self.assertIn("shorts_mod.make_card(", self.src)
        self.assertIn("shorts_mod.CARD_SEC", self.src)
        self.assertIn('"shortsSec"', self.src)
        self.assertNotIn("video_mod.make_shorts(video_path, sp, narration[\"ffmpeg\"], 0.0, 30.0)",
                         self.src)

    def test_ui_mentions_inflow_shorts(self):
        with open(os.path.join(ROOT, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("유입용 세로 쇼츠", html)
        self.assertIn("shortsLine(", html)
        self.assertIn("본편에서 이어집니다", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
