# -*- coding: utf-8 -*-
"""v2.3.11 — 백제 편 검수에서 나온 결함 수리 회귀 시험.

성재님 2026-12-15 19:56
  "히스토리 영상봤는데 문제가있어 너가봐" → "문제점파악하고 다수정하는 기능 업데이트해"

① 움직임 0초 — Hugging Face Wan 2.2 가 `event: error / data: null`(GPU 대기열)로 떨어지면
   재시도 없이 3장을 다 버렸다. 빈 오류는 '다시 해 볼 오류'로 다루고 한국어로 알린다.
② 자막 — 역사 다큐는 무자막 모드인데 로그가 챕터 카드를 '하단 자막 N줄'로 적어
   자막이 빠진 것처럼 보였다. 로그·검수보고를 정확히 나눈다(카드가 실제로 박히는지 ffmpeg 로 확인).
③ 5분 요청 → 9분 05초 — 성우 속도를 3.4자/초로 잘못 잡고(실측 5.6), 다큐 규칙이
   '장면당 40자' 지시를 덮어썼으며, 길이 상한을 보는 곳이 없었다.
④ 고증·마무리 — 다른 나라 조정(북위·양)을 한국 궁궐로, 웅진성을 만리장성으로,
   마지막을 '여러분은 ~에 가 본 적 있나요'로 끝내던 문제.
"""
import io
import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import cost, hfvideo, script, scenemap, share, video  # noqa: E402
from engine import subtitle as sub_mod  # noqa: E402


def _server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("srv_v2311", os.path.join(ROOT, "서버.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _sent(n_chars, tail=" 끝까지 남았습니다."):
    return ("가" * max(1, n_chars - len(tail))) + tail


class SpeechRateTest(unittest.TestCase):
    """③ 성우 속도·분량 계산 — 실측 5.2자/초(v2.3.17 -8% · 0.36초 쉼)."""

    def test_rate_is_measured_value(self):
        self.assertAlmostEqual(cost.CHARS_PER_SEC, 5.2, places=1)

    def test_chars_for_5min_matches_measured_rate(self):
        chars = cost.chars_for(5, 25)
        self.assertTrue(1400 <= chars <= 1600, chars)          # 5분 ≈ 1,475자
        self.assertAlmostEqual(cost.seconds_for(chars, 25) / 60.0, 5.0, delta=0.15)

    def test_seconds_for_scales_with_minutes(self):
        for mins in (5, 15, 30):
            n = int(round(mins * 60 / 12.0))
            sec = cost.seconds_for(cost.chars_for(mins, n), n)
            self.assertAlmostEqual(sec / 60.0, mins, delta=mins * 0.08)

    def test_budget_per_scene_fits_conversation_pace(self):
        srv = _server()
        n5, per5 = srv._budget(5)
        self.assertEqual(n5, 25)
        self.assertTrue(55 <= per5 <= 75, per5)                # 12초 장면 ≈ 62자
        n18, per18 = srv._budget(5, 18)
        self.assertEqual(n18, 17)
        self.assertTrue(85 <= per18 <= 105, per18)


class ScriptLengthTest(unittest.TestCase):
    """③ 5분 설정에 2배 긴 대본이 통과하지 않는다."""

    def test_health_reports_over_length(self):
        scenes = [{"text": _sent(112), "no": i + 1} for i in range(25)]
        h = script.script_health(scenes, 5, 25)
        self.assertTrue(h["ok"], h["reasons"])                 # 길어도 '실패'로 멈추지는 않는다
        self.assertGreater(h["over"], 0)
        self.assertGreater(h["seconds"], 6 * 60)

    def test_health_passes_target_length(self):
        scenes = [{"text": _sent(62), "no": i + 1} for i in range(25)]
        h = script.script_health(scenes, 5, 25)
        self.assertTrue(h["ok"], h["reasons"])
        self.assertEqual(h["over"], 0)
        self.assertLess(abs(h["seconds"] - 300), 40, h["seconds"])

    def test_fit_length_compresses_over_long_script(self):
        class G:
            def generate(self, prompt, **kw):
                n = prompt.count("[장면 ")
                return "\n".join(["[장면: k | e]\n" + _sent(60) for _ in range(max(1, n))])

        scenes = [{"text": _sent(112), "no": i + 1, "keyword_ko": "k", "keyword_en": "e",
                   "heading": "장면"} for i in range(25)]
        out = script.fit_length(G(), {}, scenes, 62, log=lambda *_: None)
        total = sum(len(s["text"]) for s in out)
        self.assertLess(total, 25 * 112)
        self.assertLessEqual(total, int(62 * 25 * 1.08) + 5)

    def test_trim_keeps_sentence_boundary(self):
        t = "첫 문장입니다. 두 번째 문장입니다. 세 번째 문장입니다."
        out = script._trim_sentences(t, 20)
        self.assertTrue(out.endswith("."))
        self.assertFalse(script.is_cut_sentence(out))

    def test_write_prompt_carries_total_budget(self):
        src = io.open(os.path.join(ROOT, "engine", "script.py"), encoding="utf-8").read()
        self.assertIn("[분량 — 이번 묶음]", src)
        self.assertIn("넘으면 ", src)


class EpilogueTest(unittest.TestCase):
    """④ 마지막 장면 '여행 안내문' 질문 금지."""

    def test_actual_bad_ending_is_flagged(self):
        self.assertTrue(script.epilogue_issue(
            "여러분은 해 질 녘 아차산에 올라 굽이쳐 흐르는 강물을 바라본 적이 있으신가요."))

    def test_good_ending_is_not_flagged(self):
        self.assertFalse(script.epilogue_issue(
            "무령왕릉에서 나온 그 무덤의 주인은, 끝내 누구였을까요."))

    def test_epilogue_rules_ban_travel_question(self):
        self.assertIn("가 본 적", script.EPILOGUE_RULES)
        self.assertNotIn("여러분은 그 자리에 서 보신 적이 있나요", script.EPILOGUE_RULES)

    def test_bad_ending_is_rewritten(self):
        class G:
            def generate(self, prompt, **kw):
                return ("[장면: k | e]\n475년 한성의 성문은 지금도 흙 속에 남아 있습니다. "
                        "그 문을 연 손은 누구였을까요.")

        scenes = [{"text": _sent(62), "no": 24},
                  {"text": "여러분은 해 질 녘 아차산에 올라 강물을 바라본 적이 있으신가요.",
                   "no": 25, "heading": "아차성"}]
        out = script.fix_epilogue(G(), {}, scenes, "자료", 62, log=lambda *_: None)
        self.assertFalse(script.epilogue_issue(out[-1]["text"]))
        self.assertIn("성문", out[-1]["text"])


class DocRulesTest(unittest.TestCase):
    """③④ 규칙이 서로 부딪히지 않는다."""

    def test_doc_rules_no_longer_forces_3_to_5_sentences(self):
        self.assertNotIn("한 장면은 짧은 문장 3~5개", script.DOC_RULES)
        self.assertIn("장면당 글자수", script.DOC_RULES)

    def test_plan_prompt_asks_for_polity_and_characters(self):
        p = script._plan_prompt("자료", "평양 천도", 5, 25, "history", "", "history", "")
        for must in ('"polity"', '"placeEn"', '"characters"', "[나라·장소 — v2.3.11]",
                     "[성곽 — v2.3.11]", "만리장성"):
            self.assertIn(must, p)

    def test_plan_keeps_polity_and_characters(self):
        body = {
            "title": "평양 천도", "hook": "왜 굳이 남쪽이었을까요.",
            "characters": [{"name": "개로왕", "look": "dark red silk robe"}],
            "scenes": [{"heading": "427년 평양 천도", "polity": "고구려",
                        "placeEn": "Pyongyang fortress gate", "keyword_ko": "평양",
                        "keyword_en": "Pyongyang fortress",
                        "imagePromptEn": "the year 427 in Goguryeo Korea, Pyongyang"}],
        }

        class G:
            def generate(self, prompt, **kw):
                return json.dumps(body, ensure_ascii=False)

        plan = script.plan_scenes(G(), "자료", "평양 천도", 5, 1, log=lambda *_: None)
        self.assertEqual(plan["scenes"][0]["polity"], "고구려")
        self.assertEqual(plan["scenes"][0]["placeEn"], "Pyongyang fortress gate")
        self.assertEqual(plan["characters"][0]["name"], "개로왕")


class PolityMapTest(unittest.TestCase):
    """④ 다른 나라 조정을 한국 궁궐로 그리지 않는다."""

    def test_polity_region(self):
        self.assertEqual(scenemap.polity_region("북위"), "china")
        self.assertEqual(scenemap.polity_region("양"), "china")
        self.assertEqual(scenemap.polity_region("백제"), "korea")
        self.assertEqual(scenemap.polity_region("왜국"), "japan")
        self.assertEqual(scenemap.polity_region(""), "")

    def test_northern_wei_court_is_china_not_korea(self):
        scene = {"text": "472년, 북위 조정에서 백제 사신이 비단을 바쳤습니다.",
                 "heading": "472년 북위 외교", "polity": "북위",
                 "imagePromptEn": "a Korean royal palace, silk cloth", "keyword_ko": "북위 사신"}
        chk = scenemap.check_scene(scene)
        self.assertEqual(chk["facts"]["region"], "china")
        self.assertIn("region", chk["issues"])

    def test_fix_scene_scrubs_korean_palace_for_china(self):
        scene = {"text": "472년, 북위 조정에서 백제 사신이 비단을 바쳤습니다.",
                 "heading": "472년 북위 외교", "polity": "북위", "placeEn": "Northern Wei court hall",
                 "imagePromptEn": "the year 472 in Korea, a Korean royal palace with hanbok officials, "
                                  "silk cloth",
                 "keyword_ko": "북위 궁궐", "keyword_en": "Northern Wei palace"}
        fixed, _ = scenemap.fix_scene(scene)
        low = fixed["imagePromptEn"].lower()
        self.assertIn("china", low)
        self.assertNotIn("hanbok", low.split("no ")[0])      # 긍정 토막에서 한국 복식이 빠진다
        self.assertIn("northern wei court hall", low)

    def test_great_wall_is_flagged_on_fortress_scene(self):
        scene = {"text": "526년 겨울, 웅진성에 쇠 망치 소리가 끊이지 않았습니다.",
                 "heading": "526년 웅진성 수축", "polity": "백제",
                 "imagePromptEn": "the year 526 in Korea, the Great Wall of China with beacon towers, "
                                  "workers carrying stone",
                 "keyword_ko": "웅진성 성벽", "keyword_en": "Korean fortress wall"}
        chk = scenemap.check_scene(scene)
        self.assertIn("fortress", chk["issues"])
        fixed, _ = scenemap.fix_scene(scene, chk)
        low = fixed["imagePromptEn"].lower()
        self.assertNotIn("great wall of china with beacon", low)
        self.assertIn("korean stone-and-earth fortress", low)


class MotionFixTest(unittest.TestCase):
    """① 움직임 0초 — 빈 오류는 다시 시도하고, 원인을 한국어로 남긴다."""

    def test_empty_error_is_retryable(self):
        src = io.open(os.path.join(ROOT, "engine", "hfvideo.py"), encoding="utf-8").read()
        self.assertIn("GPU를 내어주지 않습니다", src)
        self.assertIn("CLIP_TRIES = 3", src)
        self.assertIn("def space_status", src)
        self.assertIn("stats", src.split("def make_clips")[1])

    def test_clip_is_5_seconds(self):
        self.assertAlmostEqual(float(hfvideo.DURATION_FRAMES), 5.0, places=1)

    def test_make_clip_retries_transient_error(self):
        calls = {"n": 0}

        def fake_upload(path, token, timeout=120):
            return "/tmp/gradio/x.png"

        def fake_submit(up, token, prompt=hfvideo.MOTION_PROMPT, timeout=120):
            return "ev1"

        def fake_wait(ev, token, timeout=600):
            calls["n"] += 1
            if calls["n"] < 2:
                raise hfvideo.HFVideoError("무료 AI 움직임 서버가 지금 GPU를 내어주지 않습니다", status=503)
            return "https://x/y.mp4"

        def fake_download(url, out, token, timeout=600):
            return out

        old = (hfvideo.upload_image, hfvideo.submit, hfvideo.wait, hfvideo.download,
               hfvideo.RETRY_WAIT, hfvideo.BACKOFF)
        hfvideo.upload_image, hfvideo.submit = fake_upload, fake_submit
        hfvideo.wait, hfvideo.download = fake_wait, fake_download
        hfvideo.BACKOFF = (0.0, 0.0, 0.0)
        try:
            out = hfvideo.make_clip("a.png", "b.mp4", "tok", log=lambda *_: None)
        finally:
            (hfvideo.upload_image, hfvideo.submit, hfvideo.wait, hfvideo.download,
             hfvideo.RETRY_WAIT, hfvideo.BACKOFF) = old
        self.assertEqual(out, "b.mp4")
        self.assertEqual(calls["n"], 2)

    def test_fatal_error_is_not_retried(self):
        def boom(*a, **kw):
            raise hfvideo.HFVideoError("quota exceeded", fatal=True, status=503)

        old = (hfvideo.upload_image, hfvideo.BACKOFF)
        hfvideo.upload_image, hfvideo.BACKOFF = boom, (0.0,)
        try:
            with self.assertRaises(hfvideo.HFVideoError):
                hfvideo.make_clip("a.png", "b.mp4", "tok", log=lambda *_: None)
        finally:
            hfvideo.upload_image, hfvideo.BACKOFF = old

    def test_motion_plan_reports_zero(self):
        srv = _server()
        plan = srv._motion_plan({"hfToken": "", "hfMotion": True, "veoOpening": False}, "history")
        self.assertFalse(plan["ok"])
        self.assertEqual(plan["totalSeconds"], 0.0)
        plan2 = srv._motion_plan({"hfToken": "hf_x", "veoOpening": True, "openingClips": 1}, "history")
        self.assertTrue(plan2["ok"])
        self.assertEqual(plan2["paidClips"], 1)

    def test_report_warns_when_motion_zero(self):
        rep = share.build_report(result={"title": "t", "folder": "",
                                        "motionSeconds": 0, "mode": "history"},
                                 logs=[], settings={"mode": "history"})
        self.assertFalse(rep["motion"]["ok"])
        self.assertTrue(any("[검수]" in w for w in rep["warnings"]))
        self.assertIn("0초", rep["motion"]["note"])

    def test_report_shows_motion_seconds(self):
        rep = share.build_report(result={"title": "t", "folder": "", "motionSeconds": 15.0,
                                        "motionFreeClips": 3, "mode": "history"},
                                 logs=[], settings={"mode": "history"})
        self.assertTrue(rep["motion"]["ok"])
        self.assertIn("15", rep["motion"]["note"])


class SubtitleExplainTest(unittest.TestCase):
    """② 자막 — 카드와 자막을 구분해 로그·보고에 적는다."""

    def test_burn_log_says_card_not_subtitle(self):
        card = {"png": "a.png", "start": 0, "end": 1.0, "x": 40, "y": 800}
        sub = {"png": "b.png", "start": 0, "end": 1.0}
        self.assertIn("챕터 카드 1장", video._burn_log([card]))
        self.assertNotIn("하단 자막", video._burn_log([card]))
        self.assertIn("하단 자막 1줄", video._burn_log([sub]))
        both = video._burn_log([card, sub, card])
        self.assertIn("하단 자막 1줄", both)
        self.assertIn("챕터 카드 2장", both)

    def test_report_says_subtitle_free_mode(self):
        rep = share.build_report(result={"title": "t", "folder": "", "mode": "history",
                                        "chapters": [{"t": 0, "label": "427년 평양 천도"}],
                                        "subsOn": False},
                                 logs=[], settings={"mode": "history"})
        self.assertFalse(rep["subsOn"])
        self.assertEqual(rep["chapterCards"], 1)
        self.assertIn("무자막", rep["subsNote"])
        self.assertIn("챕터 카드 1장", rep["subsNote"])

    def test_report_with_subtitles_says_lines(self):
        rep = share.build_report(result={"title": "t", "folder": "", "mode": "story",
                                        "subtitle": "자막/자막.srt", "subsOn": True},
                                 logs=[], settings={"mode": "story"})
        self.assertTrue(rep["subsOn"])
        self.assertIn("하단 자막", rep["subsNote"])


class ChapterCardRenderTest(unittest.TestCase):
    """② 챕터 카드가 실제 영상에 박히는지 ffmpeg 로 확인한다."""

    def test_real_render_burns_chapter_card(self):
        try:
            ffmpeg, ffprobe = video.find_ffmpeg(log=lambda *_: None)
        except Exception:
            self.skipTest("ffmpeg 없음")
        td = tempfile.mkdtemp()
        try:
            from PIL import Image
            w, h = 480, 270
            Image.new("RGB", (w, h), (30, 40, 60)).save(os.path.join(td, "bg.png"))
            subprocess.run([ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", "25",
                            "-i", "bg.png", "-t", "2.5", "-r", "25", "-pix_fmt", "yuv420p",
                            "-c:v", "libx264", "base.mp4"], cwd=td, check=True)
            cards = sub_mod.render_chapter_cards(
                [{"label": "427년 평양 천도", "scene": 0, "duration": 2.4}],
                os.path.join(td, "챕터"), w=w, h=h)
            rows = []
            for cue in cards.get(0) or []:
                rows.append({"png": cue["png"], "start": 0.05, "end": 1.6,
                             "fade": 0.2, "x": cue["x"], "y": cue["y"]})
            self.assertTrue(rows, "챕터 카드가 만들어지지 않았습니다")
            out = video.burn_cues(ffmpeg, td, "base.mp4", rows, "out.mp4", log=lambda *_: None,
                                  ffprobe=ffprobe, w=w, h=h)
            self.assertTrue(os.path.isfile(os.path.join(td, out)))

            def frame(name, ts):
                raw = subprocess.run([ffmpeg, "-v", "error", "-ss", ts, "-i", name,
                                      "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                      "-"], cwd=td, check=True, capture_output=True).stdout
                return Image.frombytes("RGB", (w, h), raw)

            inside = frame("out.mp4", "0.80")
            outside = frame("out.mp4", "2.10")
            # 카드가 놓인 영역(왼쪽 아래)만 비교한다
            x0, y0 = int(rows[0]["x"]), int(rows[0]["y"])
            box = (max(0, x0), max(0, y0), min(w, x0 + 200), min(h, y0 + 60))
            a_crop = inside.crop(box)
            b_crop = outside.crop(box)
            changed = sum(abs(p[i] - q[i]) for p, q in zip(a_crop.getdata(), b_crop.getdata())
                          for i in range(3))
            self.assertGreater(changed, 0, "챕터 카드가 영상에 얹히지 않았습니다")
        finally:
            shutil.rmtree(td, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
