# -*- coding: utf-8 -*-
"""v2.3.21 — 짧은 움직임/오프닝 클립이 한 장면 안에서 여러 번 반복 재생되던 문제 제거.

성재님 2026-12-18 — "한번움직이게하고"
  AI 움직임 클립(5초)·Omni 오프닝 클립(7~8초)이 장면 길이(12~20초)에 맞춰 처음부터 끝까지
  2~3번씩 반복돼 같은 동작이 다시 보였다.

· 원인: engine/video.py `_input_args()` 가 동영상 입력에 `-stream_loop -1` 을 붙여 무한 반복했다.
· 수정: `-stream_loop -1` 을 빼고 클립을 장면당 딱 한 번만 재생한다.
        클립이 장면보다 짧으면 ① 그 장면의 원본 정지 그림이 있으면 클립 끝 무렵 크로스디졸브로
        정지 그림 슬로우 줌에 부드럽게 넘긴다(뚝 멈추지 않음). ② 정지 그림이 없으면
        `tpad=stop_mode=clone` 으로 마지막 프레임을 이어 장면 길이를 채운다(고급 렌더·기본 렌더 모두).
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import util, video as video_mod   # noqa: E402

try:
    from PIL import Image, ImageDraw
except Exception:  # pragma: no cover
    Image = ImageDraw = None


def _ffmpeg():
    return util.find_ffmpeg()


def _silence(path, seconds):
    ff, _fp = _ffmpeg()
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-t", "%.2f" % seconds, path],
                   check=True)


def _clip(path, seconds=2.0):
    ff, _fp = _ffmpeg()
    subprocess.run([ff, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=640x360:rate=25", "-t", "%.2f" % seconds,
                    "-pix_fmt", "yuv420p", path], check=True)
    return path


def _still(path):
    im = Image.new("RGB", (1024, 576), (40, 90, 160))
    d = ImageDraw.Draw(im)
    for x in range(0, 1024, 32):
        d.line([(x, 0), (x, 576)], fill=(220, 220, 220), width=2)
    for y in range(0, 576, 32):
        d.line([(0, y), (1024, y)], fill=(220, 220, 220), width=2)
    im.save(path, quality=92)
    return path


def _gray_frame(path, at):
    """영상의 at 초 프레임을 회색 원본 픽셀로 뽑는다."""
    ff, _fp = _ffmpeg()
    p = subprocess.run([ff, "-v", "error", "-ss", "%.3f" % at, "-i", path,
                        "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                       capture_output=True)
    return p.stdout


def _diff(a, b):
    if not a or len(a) != len(b):
        return 999.0
    return sum(abs(x - y) for x, y in zip(a, b)) / float(len(a))


class VideoNoLoopArgsTest(unittest.TestCase):
    """명령줄에 -stream_loop 가 없어야 한다 — 동영상은 한 번만 재생."""

    def test_input_args_video_has_no_stream_loop(self):
        inputs = [("video", "motion.mp4"), ("image", "still.jpg")]
        args = video_mod._input_args(inputs, [0, 1])
        self.assertNotIn("-stream_loop", args)
        self.assertEqual(args, ["-i", "motion.mp4",
                                "-loop", "1", "-framerate", str(video_mod.FPS),
                                "-i", "still.jpg"])

    def test_input_args_image_keeps_loop_for_still(self):
        args = video_mod._input_args([("image", "a.jpg")], [0])
        self.assertIn("-loop", args)
        self.assertIn("1", args)

    def test_input_args_adds_still_tail_right_after_video(self):
        inputs = [("video", "motion.mp4"), ("image", "b.jpg")]
        stills = {0: "same_scene.jpg"}
        args = video_mod._input_args(inputs, [0, 1], stills)
        self.assertNotIn("-stream_loop", args)
        self.assertEqual(args, ["-i", "motion.mp4",
                                "-loop", "1", "-framerate", str(video_mod.FPS),
                                "-i", "same_scene.jpg",
                                "-loop", "1", "-framerate", str(video_mod.FPS),
                                "-i", "b.jpg"])
        slots = video_mod._input_slots(inputs, [0, 1], stills)
        self.assertEqual(slots, [(0, 0, 1), (1, 2, None)])

    def test_video_filter_pads_last_frame_not_loops(self):
        f = video_mod._video_filter(0, 12.0, video_mod.W, video_mod.H,
                                    video_mod.SW, video_mod.SH, video_mod.GRADE)
        self.assertNotIn("stream_loop", f)
        self.assertIn("tpad=stop_mode=clone:stop_duration=13.000", f)
        self.assertIn("trim=duration=12.000", f)
        # 배경 채우기는 자르기(trim)보다 먼저 와야 장면 길이까지 채워진다
        self.assertLess(f.index("tpad="), f.index("trim=duration="))

    def test_simple_filter_pads_video_only(self):
        inputs = [("video", "motion.mp4"), ("image", "still.jpg")]
        text = video_mod._simple_filter(inputs, [6.0, 4.0], [0, 1])
        parts = text.split(";")
        self.assertIn("tpad=stop_mode=clone", parts[0])
        self.assertNotIn("tpad=", parts[1])

    def test_no_stream_loop_left_in_engine_sources(self):
        """engine 어디에도 동영상을 무한 반복하는 -stream_loop 인자가 남으면 안 된다."""
        hits = []
        eng = os.path.join(ROOT, "engine")
        for fn in sorted(os.listdir(eng)):
            if not fn.endswith(".py"):
                continue
            p = os.path.join(eng, fn)
            with open(p, encoding="utf-8", errors="replace") as f:
                for i, line in enumerate(f, 1):
                    s = line.strip()
                    if s.startswith("#"):
                        continue
                    if "\"-stream_loop\"" in line or "'-stream_loop'" in line:
                        hits.append("%s:%d" % (fn, i))
        self.assertEqual(hits, [], "동영상 반복 인자가 남아 있습니다: %s" % hits)


class TailCrossfadeTest(unittest.TestCase):
    """짧은 클립 뒤를 정지 그림 슬로우 줌이 부드럽게 이어받는 길이 계산."""

    def test_short_clip_gets_still_tail_with_same_scene_length(self):
        m = video_mod._tail_crossfade(2.0, 6.0)
        self.assertIsNotNone(m)
        clen, rem, vx, off = m
        self.assertAlmostEqual(clen, 2.08, places=2)
        self.assertAlmostEqual(off, clen - vx, places=3)
        self.assertAlmostEqual(clen + rem - vx, 6.0, places=2)   # 장면 길이 그대로
        self.assertGreater(rem, vx)
        self.assertLessEqual(vx, video_mod.XFADE)

    def test_clip_as_long_as_scene_has_no_tail(self):
        self.assertIsNone(video_mod._tail_crossfade(6.0, 6.0))
        self.assertIsNone(video_mod._tail_crossfade(7.0, 6.0))
        self.assertIsNone(video_mod._tail_crossfade(0.0, 6.0))

    def test_scene_graph_builds_clip_then_still_crossfade(self):
        inputs = [("video", "clip.mp4"), ("image", "b.jpg")]
        text, last, total = video_mod._scene_graph(
            inputs, [6.0, 4.0], [0, 1],
            stills={0: "still.jpg"}, clip_durs={0: 2.0})
        self.assertIn("[0:v]", text)
        self.assertIn("tpad=stop_mode=clone", text)
        self.assertIn("[1:v]", text)
        self.assertIn("zoompan", text)
        self.assertIn("[c0][s0]xfade=transition=fade:duration=0.800:offset=1.280[v0]",
                      text)
        # 정지 그림 입력(1)이 끼어들어도 다음 장면 입력 번호(2)와 라벨(v1)이 맞는다
        self.assertIn("[2:v]", text)
        self.assertIn("[v0][v1]xfade=", text)
        self.assertAlmostEqual(total, 6.0 + 4.0 - video_mod.XFADE, places=3)


class ShortClipNoRepeatRenderTest(unittest.TestCase):
    """실제 ffmpeg 렌더 — 2초 클립을 6초 장면에 넣어도 반복하지 않고 부드럽게 잇는다."""

    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm_v2321_")
        self.clip = _clip(os.path.join(self.td, "clip.mp4"), 2.0)
        self.still = _still(os.path.join(self.td, "still.jpg")) if Image else ""
        self.wav = os.path.join(self.td, "voice.wav")
        _silence(self.wav, 6.0)
        self.wav4 = os.path.join(self.td, "voice4.wav")
        _silence(self.wav4, 4.0)

    def _spy(self):
        seen = []
        real = video_mod._run_ffmpeg

        def spy(cmd, *a, **k):
            seen.append(list(cmd))
            return real(cmd, *a, **k)

        video_mod._run_ffmpeg = spy
        return seen, (lambda: setattr(video_mod, "_run_ffmpeg", real))

    def test_main_render_plays_clip_once_then_dissolves_to_slow_zoom_still(self):
        plan = [{"video": self.clip, "duration": 6.0, "image": self.still}]
        seen, restore = self._spy()
        try:
            out = video_mod.render(plan, self.td, self.wav, log=lambda m: None)
        finally:
            restore()
        self.assertTrue(seen)
        joined = " ".join(" ".join(c) for c in seen)
        self.assertNotIn("-stream_loop", joined)
        self.assertIn("zoompan", joined)             # 정지 그림 슬로우 줌 꼬리
        self.assertIn("xfade=transition=fade", joined)
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertAlmostEqual(info["duration"], 6.0, delta=0.4)
        head = _gray_frame(out, 0.5)      # 움직이는 클립 구간
        mid = _gray_frame(out, 2.8)       # 디졸브가 끝나고 정지 그림 줌이 이어받은 구간
        tail = _gray_frame(out, 4.8)
        self.assertGreater(_diff(head, mid), 1.0, "클립이 움직이지 않았습니다")
        self.assertGreater(_diff(head, tail), 1.0, "클립이 다시 반복됐습니다")
        self.assertLess(_diff(mid, tail), 60.0, "정지 그림 꼬리가 비정상입니다")

    def test_main_render_without_still_holds_last_frame_not_loop(self):
        plan = [{"video": self.clip, "duration": 6.0}]
        out = video_mod.render(plan, self.td, self.wav, log=lambda m: None)
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertAlmostEqual(info["duration"], 6.0, delta=0.4)
        head = _gray_frame(out, 0.5)
        mid = _gray_frame(out, 2.8)
        tail = _gray_frame(out, 4.8)
        self.assertGreater(_diff(head, mid), 1.0, "클립이 움직이지 않았습니다")
        self.assertLess(_diff(mid, tail), 0.2, "클립 꼬리가 마지막 프레임으로 이어지지 않았습니다")

    def test_simple_render_does_not_restart_clip(self):
        plan = [{"video": self.clip, "duration": 4.0, "image": self.still}]
        out = video_mod.render_simple(plan, self.td, self.wav4, log=lambda m: None)
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertAlmostEqual(info["duration"], 4.0, delta=0.4)
        mid = _gray_frame(out, 2.8)
        tail = _gray_frame(out, 3.5)
        self.assertLess(_diff(mid, tail), 0.2, "기본 렌더 꼬리가 반복됐습니다")


if __name__ == "__main__":
    unittest.main(verbosity=2)
