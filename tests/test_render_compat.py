# -*- coding: utf-8 -*-
"""v2.2.4 — ffmpeg 호환성(인라인 필터) 검증 + 12가지 영상 렌더 E2E.

왜: v2.2.3은 필터 그래프를 파일로 넘기는 옵션을 썼는데, ffmpeg 8에서 그 옵션이
사라져 사용자 PC(ffmpeg 9 빌드)에서 마지막 합치기 단계가
"Unrecognized option ... Error splitting the argument list: Option not found" 로 죽었다.
v2.2.4는 인라인 -filter_complex 만 쓰고, 명령줄이 길면 묶음을 쪼갠다.

    python -m unittest tests.test_render_compat -v
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from engine import omni as omni_mod, util, video as video_mod  # noqa: E402

try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None


def _ffmpeg():
    return util.find_ffmpeg()


def _silence(path, seconds):
    ffmpeg, _ = _ffmpeg()
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-t", "%.2f" % seconds, path],
                   check=True)


def _images(td, n):
    out = []
    for i in range(n):
        p = os.path.join(td, "img_%02d.jpg" % i)
        im = Image.new("RGB", (1024, 576), (24 + (i * 37) % 190, 40, 70))
        im.save(p, quality=85)
        out.append(p)
    return out


def _clip(td, name, seconds=2.0):
    ffmpeg, _ = _ffmpeg()
    p = os.path.join(td, name)
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=size=640x360:rate=25", "-t", "%.2f" % seconds,
                    "-pix_fmt", "yuv420p", p], check=True)
    return p


def _duration(path):
    _ff, fp = _ffmpeg()
    return float(util.probe_duration(path, fp))


class RenderCompatCase(unittest.TestCase):
    """렌더 1회를 실제 ffmpeg로 끝까지 돌리고 결과·명령줄을 검사한다."""

    def render(self, plan, audio_seconds, monkey_cmd_cap=None):
        td = tempfile.mkdtemp(prefix="hs_compat_")
        wav = os.path.join(td, "voice.wav")
        _silence(wav, audio_seconds)
        seen = []
        real = video_mod._run_ffmpeg

        def spy(cmd, *a, **k):
            seen.append(cmd)
            return real(cmd, *a, **k)

        old_cap = video_mod.MAX_CMD
        video_mod._run_ffmpeg = spy
        if monkey_cmd_cap:
            video_mod.MAX_CMD = monkey_cmd_cap
        try:
            out = video_mod.render(plan, td, wav, log=lambda m: None)
        finally:
            video_mod._run_ffmpeg = real
            video_mod.MAX_CMD = old_cap
        return td, out, seen

    def check(self, plan, expected, monkey_cmd_cap=None):
        td, out, cmds = self.render(plan, expected, monkey_cmd_cap)
        self.assertTrue(os.path.isfile(out), "본편 파일이 없습니다")
        # v2.3.6 — 비네트를 빼자 단색 시험 그림은 아주 작게 압축된다(약 7KB).
        #   크기 대신 '영상+음성 스트림이 실제로 있는지'로 확인한다.
        self.assertGreater(os.path.getsize(out), 2000)
        ok, info = video_mod.check_video(out)
        self.assertTrue(ok, info)
        self.assertEqual((info["video"], info["audio"]), (1, 1))
        self.assertAlmostEqual(_duration(out), expected, delta=0.8)
        # 필터는 파일이 아니라 명령줄로만 넘어간다
        stray = [f for f in os.listdir(os.path.join(td, "render"))
                 if re.search(r"filter_.*\.txt|merge_.*\.txt|opening_filter", f)]
        self.assertEqual(stray, [], "필터 스크립트 파일이 생겼습니다: %s" % stray)
        self.assertTrue(cmds)
        for cmd in cmds:
            self.assertIn("-filter_complex", cmd)
            self.assertNotIn(BAD_OPT, cmd)
            self.assertLessEqual(util.cmd_length(cmd), video_mod.MAX_CMD,
                                 "명령줄이 한계를 넘었습니다: %d자" % util.cmd_length(cmd))
        return out


BAD_OPT = "-" + "filter_complex" + "_script"   # 찾는 문자열 자체는 조각으로 만든다


class InlineFilterTest(RenderCompatCase):
    """1) 옵션 자체 검사 — 버전과 무관하게 인라인 -filter_complex 만 쓴다."""

    def test_filter_args_are_inline(self):
        self.assertEqual(util.filter_complex_args("ffmpeg", "a[v]"),
                         ["-filter_complex", "a[v]"])

    def test_no_script_option_in_source(self):
        hits = []
        for dirpath, dirnames, files in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames
                           if d not in (".git", "__pycache__", "영상", "tools", "_e2e_tmp")]
            for fn in files:
                if not fn.endswith((".py", ".html", ".js", ".bat")):
                    continue
                p = os.path.join(dirpath, fn)
                if os.path.abspath(p) == os.path.abspath(__file__):
                    continue          # 이 테스트 파일 자신은 검사 대상이 아니다
                with open(p, encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        if BAD_OPT in line:
                            hits.append("%s:%d" % (os.path.relpath(p, ROOT), i))
        self.assertEqual(hits, [], "구버전 전용 옵션이 남아 있습니다: %s" % hits)

    def test_cmd_length_helper(self):
        self.assertGreaterEqual(util.cmd_length(["ffmpeg", "-y", "x" * 100]), 100)

    def test_error_message_has_engine_version(self):
        td = tempfile.mkdtemp(prefix="hs_err_")
        wav = os.path.join(td, "voice.wav")
        _silence(wav, 3.0)
        plan = [{"image": os.path.join(td, "없는그림.jpg"), "duration": 2.0}]
        with self.assertRaises(Exception) as ctx:
            video_mod.render(plan, td, wav, log=lambda m: None)
        msg = str(ctx.exception)
        self.assertIn("영상 엔진", msg)
        self.assertIn("ffmpeg version", msg)


class TwelveVideoRenderTest(RenderCompatCase):
    """2) 12가지 구성으로 실제 렌더 — 장면 수·묶음 경계·오프닝 영상·명령줄 분할."""

    D = 1.5

    def _plan_images(self, n, d=None):
        d = d or self.D
        td = tempfile.mkdtemp(prefix="hs_img_")
        imgs = _images(td, n)
        return [{"image": p, "duration": d} for p in imgs], n * d - video_mod.XFADE * (n - 1)

    def case_n(self, n, d=None):
        plan, expected = self._plan_images(n, d)
        return self.check(plan, expected)

    def test_01_one_scene(self):
        self.case_n(1)

    def test_02_two_scenes(self):
        self.case_n(2)

    def test_03_three_scenes(self):
        self.case_n(3)

    def test_04_batch_edge_four(self):
        self.case_n(4)

    def test_05_batch_edge_five(self):
        self.case_n(5)

    def test_06_eight_scenes_two_batches(self):
        self.case_n(8)

    def test_07_nine_scenes(self):
        self.case_n(9)

    def test_08_twelve_scenes(self):
        self.case_n(12)

    def test_09_thirteen_scenes_odd_tail(self):
        self.case_n(13)

    def test_10_opening_video_then_images(self):
        td = tempfile.mkdtemp(prefix="hs_open_")
        clip = _clip(td, "clip.mp4", 2.0)
        imgs = _images(td, 3)
        plan = [{"video": clip, "duration": 2.0}] + \
               [{"image": p, "duration": 2.0} for p in imgs]
        self.check(plan, 4 * 2.0 - video_mod.XFADE * 3)

    def test_11_command_line_forced_split(self):
        """명령줄 한도를 작게 잡아 '쪼개 굽기' 경로를 실제로 태운다."""
        plan, expected = self._plan_images(6)
        td, out, cmds = self.render(plan, expected, monkey_cmd_cap=1500)
        self.assertTrue(os.path.isfile(out))
        self.assertAlmostEqual(_duration(out), expected, delta=0.8)
        files = os.listdir(os.path.join(td, "render"))
        self.assertTrue(any(re.match(r"batch_\d+a\.mp4", f) for f in files),
                        "쪼개 굽기 산출물이 없습니다: %s" % files)
        for cmd in cmds:
            self.assertLessEqual(util.cmd_length(cmd), 1500)

    def test_12_merge_level_two(self):
        """묶음 5개(20장면) → 병합 2단계까지 실제로 돈다."""
        plan, expected = self._plan_images(20, 1.0)
        td, out, cmds = self.render(plan, expected)
        self.assertTrue(os.path.isfile(out))
        self.assertAlmostEqual(_duration(out), expected, delta=1.0)
        files = os.listdir(os.path.join(td, "render"))
        self.assertTrue(any(f.startswith("merged_1_") for f in files), files)
        for cmd in cmds:
            self.assertLessEqual(util.cmd_length(cmd), video_mod.MAX_CMD)


class OmniMergeTest(unittest.TestCase):
    """3) 오프닝 클립 합치기도 파일 없이 인라인 필터로."""

    def test_opening_merge(self):
        td = tempfile.mkdtemp(prefix="hs_omni_")
        clips = [_clip(td, "c%d.mp4" % i, 2.0) for i in range(3)]
        out = os.path.join(td, "opening.mp4")
        path, total = omni_mod._merge(clips, out, lambda m: None)
        self.assertTrue(os.path.isfile(path))
        self.assertAlmostEqual(total, 3 * 2.0 - 0.6 * 2, delta=0.3)
        self.assertFalse([f for f in os.listdir(td) if "filter" in f])


if __name__ == "__main__":
    if Image is None:
        raise SystemExit("Pillow가 필요합니다")
    unittest.main(verbosity=2)
