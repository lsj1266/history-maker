# -*- coding: utf-8 -*-
"""v2.3.15 시험 — 중복 그림 차단 · 떨림 없는 모션 · 오디오 더킹 · 정밀 싱크 ·
Real-ESRGAN/Whisper 자동 연동 · 품질 게이트 검수보고 · 대본 벤치마크 규칙.
"""
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import images as img_mod          # noqa: E402
from engine import video as video_mod          # noqa: E402
from engine import music as music_mod          # noqa: E402
from engine import subtitle as sub_mod         # noqa: E402
from engine import speech as speech_mod        # noqa: E402
from engine import share as share_mod          # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import scenemap as sm              # noqa: E402
from engine import whisper_sync as wh_mod      # noqa: E402
from engine import upscale as up_mod           # noqa: E402
from engine import util                        # noqa: E402
from PIL import Image, ImageDraw               # noqa: E402


def _pic(path, color=(40, 90, 160), shape=0, w=320, h=180):
    im = Image.new("RGB", (w, h), color)
    d = ImageDraw.Draw(im)
    d.rectangle([shape * 20 % w, 20, (shape * 20 % w) + 90, 120],
                fill=(200 - shape * 9 % 150, 120 + shape * 7 % 100, 40))
    d.ellipse([w - 110, 20 + shape * 5 % 60, w - 20, 110 + shape * 5 % 60],
              fill=(60, 190, 90 + shape * 12 % 100))
    im.save(path, "JPEG", quality=90)
    return path


def _wav(path, seconds, freq=440.0, amp=0.3, rate=44100, chan=1):
    import math
    import struct
    n = int(seconds * rate)
    with wave.open(path, "wb") as w:
        w.setnchannels(chan)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        for i in range(n):
            v = int(32767 * amp * math.sin(2 * math.pi * freq * i / rate))
            for _ in range(chan):
                frames += struct.pack("<h", v)
        w.writeframes(bytes(frames))
    return path


def _server():
    path = os.path.join(ROOT, "서버.py")
    spec = importlib.util.spec_from_file_location("hm_server_v2315", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ 1. 중복 그림 차단
class UniqueImageTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_ledger_blocks_same_bytes_and_same_picture(self):
        a = _pic(os.path.join(self.td, "a.jpg"), shape=0)
        a2 = os.path.join(self.td, "a2.jpg")
        Image.open(a).save(a2, "JPEG", quality=70)      # 다시 인코딩 — 바이트는 다르지만 같은 그림
        b = _pic(os.path.join(self.td, "b.jpg"), (120, 20, 30), shape=3)
        led = img_mod.ImageLedger()
        self.assertTrue(led.accept(0, a))
        self.assertFalse(led.accept(1, a))
        self.assertFalse(led.accept(1, a2))
        self.assertTrue(led.accept(1, b))
        self.assertEqual(led.count_unique(), 2)

    def test_uniqueness_stats_counts_duplicates(self):
        a = _pic(os.path.join(self.td, "a.jpg"), shape=0)
        b = _pic(os.path.join(self.td, "b.jpg"), (90, 30, 30), shape=4)
        st = img_mod.uniqueness_stats([a, b, a])
        self.assertEqual((st["total"], st["unique"], st["duplicates"]), (3, 2, 1))
        self.assertEqual(st["duplicateScenes"], [3])

    def test_placeholder_cards_are_distinct(self):
        ps = [img_mod.placeholder(os.path.join(self.td, "p%d.jpg" % i), i) for i in range(4)]
        st = img_mod.uniqueness_stats(ps)
        self.assertEqual(st["duplicates"], 0)

    def test_dedupe_fills_instead_of_copying(self):
        scenes = [{"heading": "장면 %d" % i} for i in range(3)]
        img_dir = os.path.join(self.td, "images")
        os.makedirs(img_dir)
        a = _pic(os.path.join(img_dir, "scene_001.jpg"), shape=0)
        dup = os.path.join(img_dir, "scene_002.jpg")
        shutil.copy(a, dup)
        # scene_003 없음
        result = {0: {"path": a, "source": "ai"}, 1: {"path": dup, "source": "ai"}}
        calls = []

        def fake_fill(gi, scene, cat, data, idir, ledger, log, should_stop, hf, st, mode, preset):
            calls.append(gi)
            p = _pic(os.path.join(idir, "scene_%03d.jpg" % (gi + 1)), (10 + gi * 80, 60, 140),
                     shape=gi + 1)
            return {"path": p, "source": "ai", "title": "fill"}

        old = img_mod._unique_fill_one
        img_mod._unique_fill_one = fake_fill
        try:
            out, led, uni = img_mod._dedupe_and_fill(
                scenes, {}, img_dir, 3, result, log=lambda *_: None, progress=None,
                should_stop=None, settings={}, hf_token="", engine="free", mode="history",
                preset="", stats={})
        finally:
            img_mod._unique_fill_one = old
        self.assertEqual(calls, [1, 2])           # 중복(1)과 빈 칸(2)만 새로 채운다
        self.assertEqual(len(out), 3)
        self.assertEqual(uni["duplicates"], 0)
        self.assertNotEqual(open(out[0]["path"], "rb").read(), open(out[1]["path"], "rb").read())

    def test_build_image_plan_never_repeats_good_image(self):
        td = tempfile.mkdtemp()
        old_fill = img_mod._unique_fill_one
        old_free = img_mod._free_ai_images

        def fake_free(scenes, data, img_dir, *a, **k):
            idx = k.get("indices") or list(range(len(scenes)))
            out = {}
            p = _pic(os.path.join(img_dir, "scene_%03d.jpg" % (idx[0] + 1)), shape=0)
            for j, gi in enumerate(idx):          # 모두 같은 그림을 돌려준다(고장난 체인 가정)
                if j > 0:
                    q = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
                    shutil.copy(p, q)
                    p = q
                out[gi] = {"path": p, "source": "ai"}
            return out

        img_mod._free_ai_images = fake_free
        img_mod._unique_fill_one = lambda *a, **k: None
        try:
            scenes = [{"heading": "장면 %d" % i} for i in range(3)]
            out = img_mod.build_image_plan(scenes, {"title": "t"}, td, log=lambda *_: None,
                                           settings={"imageEngine": "free"})
            self.assertEqual(len(out), 3)
            st = img_mod.uniqueness_stats_records(out)
            self.assertEqual(st["duplicates"], 0)
            # 성공한 첫 그림을 복제한 것이 아니라, 나머지는 서로 다른 대체 카드로 채워진다
            self.assertNotEqual(os.path.getsize(out[0]["path"]), os.path.getsize(out[1]["path"]))
        finally:
            img_mod._free_ai_images = old_free
            img_mod._unique_fill_one = old_fill
            shutil.rmtree(td, ignore_errors=True)

    def test_source_has_no_round_robin_copy(self):
        src = io.open(os.path.join(ROOT, "engine", "images.py"), encoding="utf-8").read()
        self.assertNotIn("dict(good[i % len(good)])", src)
        self.assertNotIn("result[i] = dict(good", src)
        self.assertIn("class ImageLedger", src)


# ------------------------------------------------------------------ 2. 떨림 없는 모션 + 디졸브
class MotionJitterTest(unittest.TestCase):
    def test_zoompan_upscales_before_zoom(self):
        f = video_mod._image_filter(0, 100, 4.0, video_mod.W, video_mod.H, video_mod.SW,
                                    video_mod.SH, video_mod.GRADE)
        up = video_mod.ZOOM_UP
        self.assertGreaterEqual(up, 3)
        self.assertIn("scale=%d:%d" % (video_mod.SW * up, video_mod.SH * up), f)
        self.assertIn("zoompan", f)
        self.assertIn("s=1920x1080", f)
        self.assertAlmostEqual(video_mod.XFADE, 0.8)      # 크로스디졸브 유지

    def test_cameras_are_balanced_and_varied(self):
        scenes = [{"text": "장군이 성문 앞에 섰다", "camera": "zoom_in"} for _ in range(8)]
        cams = sm.balance_cameras(scenes)
        self.assertGreaterEqual(len(set(cams)), 3)
        self.assertNotIn(True, [cams[i] == cams[i - 1] for i in range(1, len(cams))])
        self.assertIn("zoom_out", cams)
        self.assertTrue(any(c.startswith("pan_") for c in cams))

    def test_render_mode_recorded(self):
        old = video_mod.last_render_mode()
        try:
            video_mod._set_render_mode("kenburns")
            self.assertEqual(video_mod.last_render_mode(), "kenburns")
            self.assertIn("켄번즈", video_mod.render_mode_label())
            video_mod._set_render_mode("simple")
            self.assertEqual(video_mod.render_mode_label(), "기본 렌더(정지 그림 이어 붙이기)")
        finally:
            video_mod._set_render_mode(old)

    def test_real_ffmpeg_motion_clip_renders(self):
        ffmpeg, ffprobe = util.find_ffmpeg(lambda *_: None)
        td = tempfile.mkdtemp()
        try:
            p = _pic(os.path.join(td, "a.jpg"))
            filt = video_mod._image_filter(0, 25, 1.0, 320, 180, 320, 180, "null")
            cmd = [ffmpeg, "-v", "error", "-y", "-loop", "1", "-framerate", "25", "-i", p,
                   "-filter_complex", filt, "-map", "[v0]", "-t", "1.0", "-r", "25",
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "o.mp4"]
            subprocess.run(cmd, cwd=td, check=True)
            ok, info = video_mod.check_video(os.path.join(td, "o.mp4"), ffprobe, need_audio=False)
            self.assertTrue(ok, info)
            self.assertAlmostEqual(info["duration"], 1.0, delta=0.2)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 3. 오디오 더킹
class DuckingTest(unittest.TestCase):
    def test_filter_has_sidechaincompress(self):
        f = music_mod.mix_filter(0.11, ducking=True)
        self.assertIn("sidechaincompress", f)
        self.assertIn("asplit=2[voice][key]", f)
        self.assertIn("loudnorm=I=-14", f)
        self.assertNotIn("sidechaincompress", music_mod.mix_filter(0.11, ducking=False))

    def test_real_mix_audio_ducking(self):
        ffmpeg, _ = util.find_ffmpeg(lambda *_: None)
        td = tempfile.mkdtemp()
        try:
            vo = _wav(os.path.join(td, "vo.wav"), 2.0, 500.0, 0.35)
            bgm = _wav(os.path.join(td, "bgm.wav"), 2.5, 220.0, 0.2, chan=2)
            out = os.path.join(td, "mix.wav")
            music_mod.mix_audio(vo, bgm, out, ffmpeg, volume=0.11, total=2.0)
            self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 1000)
            d = util.probe_duration(out)
            self.assertAlmostEqual(float(d), 2.0, delta=0.25)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 4. 실측 오디오 길이 싱크
class SyncTest(unittest.TestCase):
    def test_sentence_cues_use_measured_times(self):
        cues = sub_mod.sentence_cues([
            {"text": "첫 문장입니다.", "start": 0.0, "end": 1.2},
            {"text": "두 번째 문장은 조금 깁니다. 그리고 이어집니다.", "start": 1.5, "end": 4.0}])
        self.assertEqual(cues[0]["start"], 0.0)
        self.assertAlmostEqual(cues[0]["end"], 1.2, places=2)
        self.assertTrue(any(abs(c["start"] - 1.5) < 1e-6 for c in cues))

    def test_build_cues_prefers_sentences_over_char_guess(self):
        audios = [{"text": "가나다라마바사.", "duration": 5.0,
                   "sentences": [{"text": "가나다라마바사.", "start": 0.0, "end": 2.0},
                                 {"text": "끝.", "start": 3.0, "end": 4.5}]}]
        got = sub_mod.build_cues(audios, gap=0.8, tail=0.8)
        ends = [c["end"] for c in got["scenes"][0]]
        self.assertAlmostEqual(ends[0], 2.0, places=2)
        self.assertAlmostEqual(max(ends), 4.5, places=2)

    def test_engine_name_mapping(self):
        self.assertEqual(speech_mod.engine_name("free"), "edge-tts")
        self.assertEqual(speech_mod.engine_name("gemini"), "gemini")
        self.assertEqual(speech_mod.engine_name("elevenlabs"), "elevenlabs")

    def test_whisper_refine_uses_word_times(self):
        audios = [{"duration": 4.0, "sentences": [
            {"text": "하나.", "start": 0.0, "end": 2.0},
            {"text": "둘.", "start": 2.0, "end": 4.0}]},
            {"duration": 3.0, "sentences": [
                {"text": "셋.", "start": 0.0, "end": 3.0}]}]
        segs = [{"start": 0.4, "end": 3.6, "words": [
            {"start": 0.4, "end": 1.8, "word": "하나"},
            {"start": 2.1, "end": 3.6, "word": "둘"}]},
            {"start": 5.6, "end": 7.4, "words": [
                {"start": 5.6, "end": 7.4, "word": "셋"}]}]      # 두 번째 장면 시작 4.8
        info = wh_mod.refine_scene_timings(segs, audios, gap=0.8)
        self.assertTrue(info["ok"])
        self.assertEqual(info["sentences"], 3)
        self.assertAlmostEqual(audios[0]["sentences"][0]["start"], 0.4, places=2)
        self.assertAlmostEqual(audios[0]["sentences"][-1]["end"], 3.6, places=2)
        self.assertAlmostEqual(audios[1]["sentences"][0]["start"], 0.8, places=2)   # 5.6-4.8

    def test_whisper_timeout_falls_back_without_changing(self):
        td = tempfile.mkdtemp()
        old_installed, old_call = wh_mod.installed, wh_mod.sysguard.call_with_timeout
        try:
            w = _wav(os.path.join(td, "n.wav"), 1.0)
            wh_mod.installed = lambda: True
            wh_mod.sysguard.call_with_timeout = lambda fn, timeout, default=None: (False, default)
            audios = [{"duration": 1.0, "sentences": [{"text": "가.", "start": 0.0, "end": 1.0}]}]
            before = [dict(s) for s in audios[0]["sentences"]]
            info = wh_mod.refine_narration(w, audios, log=lambda *_: None)
            self.assertFalse(info["ok"])
            self.assertEqual(audios[0]["sentences"], before)
        finally:
            wh_mod.installed, wh_mod.sysguard.call_with_timeout = old_installed, old_call
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 5. Real-ESRGAN 안전 가드
class UpscaleTest(unittest.TestCase):
    def test_install_commands_and_fallback_when_missing(self):
        cmds = up_mod.install_commands()
        self.assertTrue(any("torch" in c for c in cmds))
        self.assertTrue(any("https://download.pytorch.org/whl/cpu" in c for c in cmds))
        old_installed, old_warm = up_mod.installed, up_mod.warm_up_async
        td = tempfile.mkdtemp()
        try:
            up_mod.installed = lambda: False
            up_mod.warm_up_async = lambda log=None: None
            p = _pic(os.path.join(td, "scene_001.jpg"))
            before = open(p, "rb").read()
            stats = {}
            res = up_mod.enhance_images([p], log=lambda *_: None, stats=stats)
            self.assertFalse(res["ok"])
            self.assertEqual(res["engine"], "lanczos")
            self.assertEqual(open(p, "rb").read(), before)      # 원본 그대로(안전 폴백)
            self.assertIn("upscale", stats)
        finally:
            up_mod.installed, up_mod.warm_up_async = old_installed, old_warm
            shutil.rmtree(td, ignore_errors=True)

    def test_enhance_overwrites_with_upscaled_output(self):
        import numpy as np
        td = tempfile.mkdtemp()
        old_installed, old_load, old_mem = up_mod.installed, up_mod._load_upsampler, up_mod.sysguard.mem_available_gb
        try:
            p = _pic(os.path.join(td, "scene_001.jpg"))
            old_size = Image.open(p).size

            class FakeUp(object):
                def enhance(self, arr, outscale=4):
                    h, w = arr.shape[:2]
                    big = np.repeat(np.repeat(arr, 4, axis=0), 4, axis=1)
                    return big, None

            up_mod.installed = lambda: True
            up_mod._load_upsampler = lambda log=None: FakeUp()
            up_mod.sysguard.mem_available_gb = lambda: 8.0
            stats = {}
            res = up_mod.enhance_images([p], log=lambda *_: None, stats=stats)
            self.assertTrue(res["ok"])
            self.assertEqual(res["engine"], "real-esrgan")
            self.assertEqual(res["processed"], 1)
            self.assertEqual(Image.open(p).size, old_size)
        finally:
            up_mod.installed, up_mod._load_upsampler = old_installed, old_load
            up_mod.sysguard.mem_available_gb = old_mem
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ 6. 품질 게이트 · 검수보고 · 항상 업로드
class ReportGateTest(unittest.TestCase):
    def setUp(self):
        self.srv = _server()
        self.folder = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.folder, "images"))
        for i in range(3):
            _pic(os.path.join(self.folder, "images", "scene_%03d.jpg" % (i + 1)),
                 (30 + i * 70, 80, 150), shape=i + 1)
        with open(os.path.join(self.folder, "본편.mp4"), "wb") as f:
            f.write(b"0" * 2048)
        with open(os.path.join(self.folder, "제작로그.txt"), "w", encoding="utf-8") as f:
            f.write("로그 첫 줄\n완성\n")

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_report_has_gate_fields(self):
        res = {"title": "시험", "folder": self.folder, "duration": 60, "scenes": 3,
               "uniqueImageCount": 3, "totalSceneCount": 3, "duplicateImageCount": 0,
               "actualVoiceEngine": "gemini", "renderMode": "kenburns"}
        rep = share_mod.build_report(result=res, folder=self.folder, logs=["완성"],
                                     settings={"voiceEngine": "free"})
        self.assertEqual(rep["uniqueImageCount"], 3)
        self.assertEqual(rep["totalSceneCount"], 3)
        self.assertEqual(rep["duplicateImageCount"], 0)
        self.assertEqual(rep["actualVoiceEngine"], "gemini")
        self.assertEqual(rep["renderMode"], "kenburns")
        md = share_mod.report_markdown(rep)
        self.assertIn("고유 그림", md)

    def test_report_computes_counts_from_folder_and_warns_duplicate(self):
        shutil.copy(os.path.join(self.folder, "images", "scene_001.jpg"),
                    os.path.join(self.folder, "images", "scene_002.jpg"))
        rep = share_mod.build_report(folder=self.folder, logs=["완성"], settings={})
        self.assertEqual(rep["duplicateImageCount"], 1)
        self.assertEqual(rep["uniqueImageCount"], 2)
        self.assertTrue(any("중복" in w for w in rep["warnings"]))

    def test_collect_files_always_includes_production_log(self):
        rep = {"id": "x", "title": "t", "duration": 1, "frames": [], "warnings": []}
        files = share_mod.collect_files(rep, self.folder, os.path.join(self.folder, "work"),
                                        runner=lambda *a, **k: None)
        self.assertIn(share_mod.LOG_TXT, files)
        self.assertIn("로그 첫 줄", files[share_mod.LOG_TXT].decode("utf-8"))
        self.assertIn(share_mod.REPORT_JSON, files)

    def test_force_github_for_local_test(self):
        cfg = share_mod.github_cfg({"githubToken": "ghp_x", "shareGithub": False}, force=False)
        self.assertFalse(cfg["enabled"])
        cfg2 = share_mod.github_cfg({"githubToken": "ghp_x", "shareGithub": False}, force=True)
        self.assertTrue(cfg2["enabled"])
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("force_github=True", src)

    def test_quality_gate_function(self):
        class J(object):
            def __init__(self):
                self.logs = []

            def log(self, m):
                self.logs.append(m)

        job = J()
        recs = [{"path": os.path.join(self.folder, "images", "scene_%03d.jpg" % (i + 1))}
                for i in range(3)]
        old_mode = video_mod.last_render_mode
        video_mod.last_render_mode = lambda: "kenburns"
        try:
            q = self.srv._quality_gate(job, recs, {"engine": "gemini"})
        finally:
            video_mod.last_render_mode = old_mode
        self.assertEqual(q["uniqueImageCount"], 3)
        self.assertEqual(q["totalSceneCount"], 3)
        self.assertEqual(q["duplicateImageCount"], 0)
        self.assertEqual(q["actualVoiceEngine"], "gemini")
        self.assertEqual(q["renderMode"], "kenburns")
        self.assertTrue(q["ok"])
        # 중복이면 경고
        q2 = self.srv._quality_gate(job, [recs[0], recs[0], recs[2]], {"engine": "free"})
        self.assertEqual(q2["duplicateImageCount"], 1)
        self.assertFalse(q2["ok"])
        self.assertTrue(any("중복" in m for m in job.logs))

    def test_server_wiring_quality_gate_and_whisper(self):
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        for token in ("_quality_gate", "제작품질.json", "whisper_mod.refine_narration",
                      "actualVoiceEngine", "renderMode", "uniqueImageCount",
                      "totalSceneCount", "duplicateImageCount", "upscale_mod.warm_up_async"):
            self.assertIn(token, src)


# ------------------------------------------------------------------ 7. 대본 벤치마크 규칙
class ScriptBenchTest(unittest.TestCase):
    def test_bench_rules_cover_four_benchmarks(self):
        d = script_mod.BENCH_RULES
        self.assertIn("첫 30초 3단 훅", d)
        self.assertIn("근데요", d)
        self.assertIn("오늘날로 따지면요", d)
        self.assertIn("브리지 훅", d)
        self.assertIn("[1막]", d)
        self.assertIn("현대 사회 비유", d)
        self.assertIn("원초 연대기", d)
        self.assertIn("눈앞에 그려지는 시각 장면", d)
        self.assertIn("달빛 역사관", d)
        self.assertIn("역설적 훅", d)
        self.assertIn("직접 대사", d)
        self.assertIn("침묵 묘사", d)
        self.assertIn("로빈의 역사 기록", d)
        self.assertIn("인과관계", d)
        self.assertIn("유적·유물·연대 근거", d)

    def test_doc_block_and_prompts_include_bench(self):
        self.assertIn(script_mod.BENCH_RULES, script_mod.doc_block("history"))
        self.assertEqual(script_mod.doc_block("story"), "")
        p = script_mod._plan_prompt("자료", "조선", 5, 25, "", "", "history", "")
        self.assertIn("첫 30초 3단 훅", p)
        self.assertIn("[막 구조", p)
        self.assertIn('"act"', p)
        self.assertIn("3단 훅", script_mod.PROLOGUE_RULES)
        self.assertIn("현대 사회 비유", script_mod.BENCH_RULES)


# ------------------------------------------------------------------ 8. 진행 배너 · 실시간 상태
class RunningBannerTest(unittest.TestCase):
    def test_heartbeat_state_has_running_current_task(self):
        from engine import heartbeat as hb
        hb._reset_for_tests()
        snap = {"runningJob": {"id": "j1", "kind": "job", "title": "백제 한성 함락",
                               "step": 3, "stepName": "그림 준비", "stepPct": 40,
                               "message": "그림 4/10장", "overall": 52.5, "elapsed": 95,
                               "count": 1}}
        st = hb.build_state(snapshot=snap, settings={"githubToken": "x"})
        self.assertEqual(st["status"], "running")
        self.assertIn("제작 중", st["statusNote"])
        ct = st["currentTask"]
        self.assertEqual(ct["title"], "백제 한성 함락")
        self.assertEqual(ct["stepName"], "그림 준비")
        self.assertEqual(ct["overall"], 52.5)
        self.assertEqual(ct["percent"], 52.5)
        self.assertEqual(ct["step"], 3)
        # 완료되면 status idle · currentTask None
        st2 = hb.build_state(snapshot={"runningJob": None}, settings={"githubToken": "x"})
        self.assertEqual(st2["status"], "idle")
        self.assertIsNone(st2["currentTask"])

    def test_server_step_pings_and_remote_banner(self):
        srv = _server()
        src = io.open(os.path.join(ROOT, "서버.py"), encoding="utf-8").read()
        self.assertIn("_hb_progress_ping(self)", src)
        self.assertIn("kind\": \"remote\"", src)
        html = io.open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
        self.assertIn('id="liveJobBanner"', html)
        self.assertIn("원격 명령 처리 중", html)
        self.assertIn("box.style.display = 'none'", html)
        self.assertIn("setInterval(pollRemote, 5000)", html)
        # 단계가 바뀌면 상태 이벤트를 깨운다
        old = srv._hb_event
        calls = []
        srv._hb_event = lambda reason="": calls.append(reason)
        try:
            srv._HB_PING["key"] = ""
            srv._HB_PING["at"] = 0.0
            j = srv.Job("테스트 주제", 5)
            j.set_step(2, 10, "대본 집필")
        finally:
            srv._hb_event = old
        self.assertIn("step", calls)


if __name__ == "__main__":
    unittest.main()
