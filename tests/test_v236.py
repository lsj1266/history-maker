# -*- coding: utf-8 -*-
"""v2.3.6 — 밝은 다큐 화풍 + '영상이 아예 안 만들어지던' 문제 회귀 시험.

성재님(2026-12-15 07:53~08:00):
  · "히스토리 작업사진 봤는데 너무 어둡고 올드" · "예시준거대로안나"
  · "사진만있고 영상이없니" · "아예없어"

이 판에서 잠그는 것
 1. 그림 문구에서 어둡고 올드하게 만드는 표현(chiaroscuro·muted·film grain·sepia·vignette…)을 뺐다
 2. 기본 화풍 = 밝은 자연광·맑은 채광·선명한 색의 현대 역사 다큐 일러스트 (밤·화재만 예외)
 3. 영상 색보정(GRADE)에서 비네트·채도 감소·음수 밝기를 뺐다
 4. mp4 는 '영상+음성 스트림·0초 아님'까지 확인한 뒤에만 성공으로 넘어간다(check_video)
 5. 자막·챕터 카드를 얹다 실패해도 영상을 잃지 않는다(burn_cues 예외 → 자막 없이 계속)
 6. 고급 렌더가 실패하면 '기본 렌더'로 반드시 mp4 를 만든다(render_simple)

    python -m unittest tests.test_v236 -v
"""
import importlib.util
import io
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

from engine import images as img_mod        # noqa: E402
from engine import subtitle as sub_mod      # noqa: E402
from engine import version as version_mod   # noqa: E402
from engine import video as video_mod       # noqa: E402

spec = importlib.util.spec_from_file_location("srv_v236", os.path.join(ROOT, "서버.py"))
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)

DARK_WORDS = ("chiaroscuro", "muted filmic", "film grain", "sepia", "vintage", "gloomy",
              "moody", "heavy shadows", "deep shadows", "oil painting", "dark and gritty")


def _ffmpeg():
    return video_mod.find_ffmpeg(log=lambda *_: None)


# ------------------------------------------------------------------ 1. 밝은 화풍
class BrightStyleTest(unittest.TestCase):
    def test_style_is_bright_modern_documentary(self):
        s = img_mod.STYLE.lower()
        for token in ("modern high-definition historical documentary illustration",
                      "bright natural daylight", "crisp clean lighting",
                      "vibrant balanced colors", "clear focal subject"):
            self.assertIn(token, s, token)
        for bad in DARK_WORDS:
            self.assertNotIn(bad, s, bad)

    def test_free_styles_are_bright_and_clean(self):
        for const in ("FREE_STYLE", "FREE_STYLE_WORLD", "FREE_STYLE_SHORT",
                      "FREE_STYLE_SHORT_WORLD", "FREE_COLOR", "MODERN_LOOK", "BRIGHT"):
            v = getattr(img_mod, const)
            low = (v if isinstance(v, str) else " ".join(v)).lower()
            for bad in DARK_WORDS:
                self.assertNotIn(bad, low, "%s: %s" % (const, bad))
        self.assertIn("bright natural daylight", img_mod.BRIGHT)
        self.assertIn("documentary illustration", img_mod.FREE_STYLE)

    def test_prompt_has_no_dark_phrases(self):
        sc = {"heading": "1418년 수강궁", "keyword_ko": "조선 궁궐",
              "imagePromptEn": "the year 1418 in Joseon Korea, the throne hall of Changgyeonggung "
                               "palace with painted eaves and a stone courtyard",
              "shot": "wide establishing shot"}
        for i in range(4):
            p = img_mod.free_ai_prompt(sc, i).lower()
            for bad in DARK_WORDS + ("vignette",):
                self.assertNotIn(bad, p, "%d: %s" % (i, bad))
            self.assertIn("bright natural daylight", p)

        pd = img_mod.scene_prompt(sc, 0).lower()
        self.assertIn("bright natural daylight", pd)
        for bad in DARK_WORDS:
            self.assertNotIn(bad, pd, bad)

    def test_night_and_fire_are_the_only_dark_scenes(self):
        day = {"heading": "1420년 집현전", "imagePromptEn": "the year 1420 in Joseon Korea, scholars in a bright courtyard",
               "shot": "wide shot"}
        night = {"heading": "1592년 화재", "imagePromptEn": "the year 1592 in Hanseong, a palace burning at night",
                 "shot": "medium shot"}
        self.assertFalse(img_mod.is_night_scene(day["imagePromptEn"]))
        self.assertTrue(img_mod.is_night_scene(night["imagePromptEn"], night["heading"]))
        self.assertIn("bright natural daylight", img_mod.free_ai_prompt(day, 1))
        pn = img_mod.free_ai_prompt(night, 1)
        self.assertNotIn("bright natural daylight", pn)
        self.assertIn("torchlight", pn)          # 그 순간의 빛만 쓴다

    def test_year_anchor_is_not_used_as_person_subject(self):
        # v2.3.4의 연도 앵커가 주어로 잡혀 'portrait of the year 1418' 같은 그림이 나오던 문제
        sc = {"heading": "1418년 수강궁", "keyword_ko": "왕과 신하",
              "imagePromptEn": "the year 1418 in Joseon Korea, a king walking with officials in a palace courtyard",
              "shot": "wide establishing shot"}
        for i in range(3):
            p = img_mod.free_ai_prompt(sc, i)
            self.assertNotIn("portrait of the year", p.lower())
            self.assertNotIn("the year 1418 in Joseon Korea, adult", p.lower())

    def test_grade_is_bright(self):
        g = video_mod.GRADE
        self.assertNotIn("vignette", g)
        self.assertNotIn("-0.012", g)
        self.assertIn("brightness=0.025", g)
        self.assertIn("saturation=1.10", g)

    def test_thumbnail_does_not_darken_whole_image(self):
        src = io.open(os.path.join(ROOT, "engine", "thumbnail.py"), encoding="utf-8").read()
        self.assertIn("Image.blend(img, dark, 0.10)", src)
        self.assertNotIn("Image.blend(img, dark, 0.22)", src)


# ------------------------------------------------------------------ 2. mp4 확인
class CheckVideoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.td = tempfile.mkdtemp(prefix="v236_media_")
        ff, fp = _ffmpeg()
        cls.ff, cls.fp = ff, fp
        cls.with_audio = os.path.join(cls.td, "ok.mp4")
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=blue:s=320x180:d=2", "-f", "lavfi", "-i",
                        "sine=frequency=300:duration=2", "-c:v", "libx264", "-c:a", "aac",
                        "-shortest", cls.with_audio], check=True)
        cls.mute = os.path.join(cls.td, "mute.mp4")
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "color=c=red:s=320x180:d=2", "-c:v", "libx264", cls.mute], check=True)
        cls.tiny = os.path.join(cls.td, "tiny.mp4")
        with open(cls.tiny, "wb") as f:
            f.write(b"0" * 100)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.td, ignore_errors=True)

    def test_valid_mp4_with_audio(self):
        ok, info = video_mod.check_video(self.with_audio, self.fp)
        self.assertTrue(ok, info)
        self.assertEqual(info["video"], 1)
        self.assertEqual(info["audio"], 1)
        self.assertGreater(info["duration"], 1.5)

    def test_missing_file(self):
        ok, info = video_mod.check_video(os.path.join(self.td, "nope.mp4"), self.fp)
        self.assertFalse(ok)
        self.assertIn("없습니다", info["reason"])

    def test_video_without_audio_is_not_a_finished_episode(self):
        ok, info = video_mod.check_video(self.mute, self.fp)
        self.assertFalse(ok)
        self.assertIn("음성", info["reason"])
        ok2, _ = video_mod.check_video(self.mute, self.fp, need_audio=False)
        self.assertTrue(ok2)          # 중간 산출물(무음)은 통과

    def test_tiny_file_is_rejected(self):
        ok, info = video_mod.check_video(self.tiny, self.fp)
        self.assertFalse(ok)
        self.assertIn("작습니다", info["reason"])


# ------------------------------------------------------------------ 3. 영상이 반드시 나온다
class NeverPhotosOnlyTest(unittest.TestCase):
    """고급 렌더·자막이 실패해도 mp4 가 남는지 실제로 렌더해서 확인한다."""

    def setUp(self):
        from PIL import Image
        self.td = tempfile.mkdtemp(prefix="v236_render_")
        self.imgs = []
        for i in range(2):
            p = os.path.join(self.td, "img%d.png" % i)
            Image.new("RGB", (640, 360), (90 + i * 20, 120, 150)).save(p)
            self.imgs.append(p)
        self.wav = os.path.join(self.td, "a.wav")
        ff, _fp = _ffmpeg()
        subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                        "sine=frequency=220:duration=9", "-ar", "48000", "-ac", "2",
                        self.wav], check=True)
        self.plan = [{"image": p, "duration": 4.4, "cues": []} for p in self.imgs]

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_falls_back_to_simple_render_when_fancy_render_fails(self):
        orig = video_mod._encode_group
        logs = []

        def dead(*a, **k):
            raise RuntimeError("가짜 고급 렌더 실패")

        video_mod._encode_group = dead
        try:
            out = video_mod.render(self.plan, self.td, self.wav, log=logs.append)
        finally:
            video_mod._encode_group = orig
        self.assertTrue(os.path.isfile(out))
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertEqual(info["video"], 1)
        self.assertEqual(info["audio"], 1)
        self.assertTrue(any("기본 렌더" in x for x in logs))

    def test_subtitle_burn_failure_keeps_the_video(self):
        orig = video_mod.burn_cues
        logs = []

        def boom(*a, **k):
            raise RuntimeError("가짜 자막 실패")

        video_mod.burn_cues = boom
        self.plan[0]["cues"] = [{"png": os.path.join(self.td, "none.png"),
                                 "start": 0.0, "end": 2.0}]
        try:
            out = video_mod.render(self.plan, self.td, self.wav, log=logs.append)
        finally:
            video_mod.burn_cues = orig
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertTrue(any("자막" in x and "계속" in x for x in logs))


# ------------------------------------------------------------------ 3b. 무료 그림 한도 대응
class FreeImageRetryTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="v236_free_")
        self.orig = (img_mod._fetch_ai, img_mod._ai_gap_wait, img_mod._ai_sleep,
                     img_mod._save_ai_image, img_mod.generate_free_ai_image)

    def tearDown(self):
        (img_mod._fetch_ai, img_mod._ai_gap_wait, img_mod._ai_sleep,
         img_mod._save_ai_image, img_mod.generate_free_ai_image) = self.orig
        shutil.rmtree(self.td, ignore_errors=True)

    def test_rate_limit_rotates_free_models(self):
        urls = []

        def fetch(url, timeout=None):
            urls.append(url)
            if len(urls) <= 2:
                raise img_mod._RateLimited(0.01)
            return b"jpeg-bytes"

        img_mod._fetch_ai = fetch
        img_mod._ai_gap_wait = lambda *a, **k: True
        img_mod._ai_sleep = lambda *a, **k: True
        img_mod._save_ai_image = lambda raw, path: (open(path, "wb").write(raw), path)[1]
        out = img_mod.generate_free_ai_image("a bright scene", os.path.join(self.td, "x.jpg"),
                                            seed=1, log=lambda *_: None)
        self.assertTrue(out)
        joined = " ".join(urls)
        self.assertIn("model=flux", joined)
        self.assertIn("model=turbo", joined)      # 한도에 걸리면 다른 무료 모델로 넘어간다

    def test_second_pass_fills_scene_that_failed_first(self):
        calls = {"n": 0}

        def gen(prompt, path, seed=None, log=None, should_stop=None, gap=None):
            if os.path.basename(path) == "scene_002.jpg":
                calls["n"] += 1
                if calls["n"] == 1:
                    return None                  # 첫 시도는 실패 → 뒤에서 한 번 더
            with open(path, "wb") as f:
                f.write(b"img")
            return path

        img_mod.generate_free_ai_image = gen
        scenes = [{"heading": "하나", "imagePromptEn": "a palace"},
                  {"heading": "둘", "imagePromptEn": "a ship"}]
        res = img_mod._free_ai_images(scenes, {}, self.td, log=lambda *_: None)
        self.assertIn(0, res)
        self.assertIn(1, res)                     # 두 번째 시도에서 채워진다
        self.assertEqual(calls["n"], 2)


# ------------------------------------------------------------------ 4. 서버 배선
class ServerWiringTest(unittest.TestCase):
    def test_pipeline_verifies_mp4_before_done(self):
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("video_mod.check_video(video_path", src)
        self.assertLess(src.index("video_mod.check_video(video_path"),
                        src.index("job.status = \"done\""))
        self.assertIn("제작실패.txt", src)

    def test_render_has_fallback_path(self):
        src = io.open(os.path.join(ROOT, "engine", "video.py"), encoding="utf-8").read()
        self.assertIn("def render_simple(", src)
        self.assertIn("def check_video(", src)
        self.assertIn("fallback=True", src)
        self.assertIn("기본 렌더", src)

    def test_failure_report_is_written_and_kept(self):
        """영상이 안 나와도 이유·로그가 '실패보고' 로 남는다(검수 배달 갈래)."""
        from engine import share as share_mod
        td = tempfile.mkdtemp(prefix="v236_fail_")
        try:
            md = share_mod.failure_markdown(td, "ffmpeg 렌더 실패 (code 1)",
                                            ["12:00:01 영상 묶음 1/2", "12:00:09 오류: boom"])
            self.assertIn("제작이 끝까지 가지 못했습니다", md)
            self.assertIn("ffmpeg 렌더 실패", md)
            self.assertIn("영상 묶음 1/2", md)
            res = share_mod.share_failure(folder=td, error="boom", logs=["오류: boom"],
                                          settings={"shareVideo": True, "shareGithub": False,
                                                    "shareOneDrive": False},
                                          log=lambda *_: None)
            self.assertTrue(res.get("local"))
            self.assertTrue(os.path.isfile(os.path.join(res["local"], share_mod.FAIL_MD)))
            self.assertIn("_FAIL", res.get("id") or "")
        finally:
            shutil.rmtree(td, ignore_errors=True)

    def test_server_sends_failure_report(self):
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("share_mod.share_failure_async", src)

    def test_version_is_at_least_236(self):
        # 현재 버전의 정확한 값은 그 판의 시험 파일(tests/test_v237.py)이 확인한다.
        # 여기서는 v2.3.6 기능이 이 빌드에 들어 있는지만 본다(다음 판에서도 안 깨지게).
        nums = tuple(int(x) for x in version_mod.VERSION.split(".")[:3])
        self.assertGreaterEqual(nums, (2, 3, 6))


if __name__ == "__main__":
    unittest.main()
