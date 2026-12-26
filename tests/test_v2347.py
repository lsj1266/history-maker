# -*- coding: utf-8 -*-
"""v2.3.47 — 🛠 쇼츠 자막 겹침·단어 중간 잘림 수리.

    python -m unittest tests.test_v2347 -v

성재님 2026-12-26 실물 캡처(알고보면 TV 4편 재제작 쇼츠 `Idu21Auta5g`):
 ① 쇼츠 맨 아래에 본편(16:9) 하단 구운 자막이 그대로 확대·잘려 나옴
    (`습관 실수 5가지가 있습니`) — 본편 전체 높이를 9:16 으로 크롭했기 때문
    → video.make_card_shorts: 본편 위 80%(`SHORTS_SRC_KEEP_TOP=0.80`)만 잘라 쓴다
 ② 쇼츠 가운데 자막이 단어 중간에서 잘림 (`특히 50대와 60대분들이 자주` / `범하`)
    → multicut._text_pieces 가 글자 수로 컷을 나누던 것(범하|는) · pick_caption 이 그 컷
      조각을 그대로 대사로 쓰던 것 · _fit_vertical_lines 가 줄을 통째로 버리던 것
    → 어절(공백) 경계 분할 · 컷을 이어 붙인 완결 문장 · 글씨 자동 축소 · 어절 경계 …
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
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import health as health_mod        # noqa: E402
from engine import multicut as mc              # noqa: E402
from engine import shorts as shorts_mod        # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import updater as updater_mod      # noqa: E402
from engine import util as util_mod            # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402

CAPTION = "특히 50대와 60대분들이 자주 범하는 식습관 실수 5가지가 있습니다."
TITLE = "매일 먹는 이 식습관, 5060 신장 혈관 망치는 5가지 실수"


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2347_")
        self.addCleanup(shutil.rmtree, self.td, True)


# ------------------------------------------------------------------ ① 글자 중간 분할 금지
class WordBoundaryCutTest(Base):
    def test_text_pieces_splits_only_at_word_boundary(self):
        for k in (2, 3):
            pieces = mc._text_pieces(CAPTION, k)
            self.assertGreaterEqual(len(pieces), 2)
            self.assertEqual(" ".join(pieces), CAPTION, "잘린 조각을 이어 붙이면 원문 그대로")
            for p in pieces:
                self.assertTrue(p and p.strip() == p)
            self.assertFalse(any(p.endswith("범하") for p in pieces),
                             "단어 중간 절단 금지: %s" % (pieces,))
            self.assertIn("범하는", " ".join(pieces).split())

    def test_scene_cuts_long_sentence_never_ends_mid_word(self):
        sens = [
            {"text": "매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?",
             "start": 0.0, "end": 3.8},
            {"text": CAPTION, "start": 3.8, "end": 11.0},
            {"text": "몸에 좋다고 믿었던 식탁 위 습관들이 문제인데요.",
             "start": 11.0, "end": 15.0},
        ]
        nar = {"sentences": sens, "text": " ".join(s["text"] for s in sens), "duration": 15.0}
        segs = mc.scene_cuts(nar, 15.0, gap=0.8)
        joined = " ".join(s["text"] for s in segs)
        self.assertIn(CAPTION, joined, "문장이 단어 중간에서 찢어지지 않고 그대로 이어진다")
        for s in segs:
            self.assertLessEqual(s["seg"], mc.MAX_SEG + 1e-6)
            self.assertFalse(s["text"].endswith("범하"), s["text"])
            for w in s["text"].split():
                self.assertIn(w, joined.split())

    def test_item_text_for_scene_keeps_whole_words(self):
        sens = [{"text": CAPTION, "start": 0.0, "end": 7.5}]
        nar = {"sentences": sens, "text": CAPTION, "duration": 7.5}
        segs = mc.scene_cuts(nar, 7.5, gap=0.8)
        items = mc.items_for_scene({"image": "a.png", "duration": 8.3, "cues": []}, segs, xfade=0.0)
        for it in items:
            self.assertFalse(str(it.get("text") or "").endswith("범하"), it.get("text"))


# ------------------------------------------------------------------ ② 쇼츠 대사 = 완결 문장
class CaptionTest(Base):
    def test_caption_rebuilt_across_cut_boundary(self):
        sens = [
            {"text": "매일 건강을 위해 먹은 음식이 몸을 망치고 있다면 어떨까요?",
             "start": 0.0, "end": 3.8},
            {"text": CAPTION, "start": 3.8, "end": 11.0},
            {"text": "몸에 좋다고 믿었던 식탁 위 습관들이 문제인데요.",
             "start": 11.0, "end": 15.0},
        ]
        nar = {"sentences": sens, "text": " ".join(s["text"] for s in sens), "duration": 15.0}
        segs = mc.scene_cuts(nar, 15.0, gap=0.8)
        plan = [{"duration": round(s["seg"], 3), "text": s["text"]} for s in segs]
        # 컷이 실제로 문장을 쪼갰는지 확인 (이 문장이 2컷 이상에 걸침)
        self.assertGreaterEqual(sum(1 for p in plan if p["text"] and p["text"] in CAPTION), 2)
        cap = shorts_mod.pick_caption(plan, None, 0.0, 32.0, xfade=0.0)
        self.assertEqual(cap, CAPTION, "컷 조각이 아니라 이어 붙인 완결 문장이 대사가 되어야 한다")
        self.assertFalse(cap.endswith("범하"))

    def test_caption_truncates_only_at_word_boundary(self):
        long_sent = ("특히 50대와 60대분들이 자주 범하는 식습관 실수 다섯 가지가 있고 "
                     "이것을 하나씩 짚어 보겠습니다 정말로 중요합니다.")
        plan = [{"duration": 20.0, "text": long_sent}]
        cap = shorts_mod.pick_caption(plan, None, 0.0, 20.0, xfade=0.0, max_chars=30)
        self.assertLessEqual(len(cap), 31)
        self.assertTrue(cap.endswith("…"))
        words = long_sent.split()
        body = cap[:-1].strip()
        self.assertEqual(body.split(), words[:len(body.split())],
                         "단어 중간에서 자르지 않고 앞쪽 단어들만 남는다")
        self.assertNotIn(body.split()[-1][:-1], ("범하",), "잘린 단어 금지")


# ------------------------------------------------------------------ ③ 세로 프레임 자막 줄바꿈
class HealthFrameTextTest(Base):
    def _frame(self, subtitle, name="f.png", title=TITLE):
        p = os.path.join(self.td, name)
        return shorts_mod.make_health_frame(p, title=title, subtitle=subtitle, badge="알고보면"), p

    def _max_width(self, lines, size):
        from PIL import Image, ImageDraw, ImageFont
        fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
        font = ImageFont.truetype(fp, int(size))
        d = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
        return max(d.textlength(ln, font=font) for ln in lines)

    def test_caption_two_clean_lines_without_midword_cut(self):
        info, p = self._frame(CAPTION, "cap.png")
        self.assertTrue(os.path.isfile(p))
        lines = info["subtitleLines"]
        self.assertGreaterEqual(len(lines), 1)
        self.assertLessEqual(len(lines), 2)
        self.assertEqual(" ".join(lines), CAPTION, "글자를 버리지 않고 어절 단위로만 줄바꿈")
        self.assertTrue(all(not ln.endswith("범하") for ln in lines))
        zone = info["safe"]
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertGreaterEqual(sx0, zone["left"])
        self.assertLessEqual(sx1, zone["right"])
        self.assertLessEqual(sy1, zone["subBottom"])
        self.assertGreaterEqual(sy0, zone["subTop"])
        inner_w = (zone["right"] - zone["left"]) - 2 * 20 - 8 - 10
        self.assertLessEqual(self._max_width(lines, info["subtitleSize"]), inner_w + 0.5,
                             "좌우 잘림 0건 — 줄 폭이 자막 박스 안에 들어온다")

    def test_long_caption_auto_shrinks_stays_in_box(self):
        long_sub = ("특히 50대와 60대분들이 자주 범하는 식습관 실수 다섯 가지가 있고 "
                    "이것을 하나씩 짚어 보겠습니다 정말로 중요합니다.")
        info, p = self._frame(long_sub, "long.png")
        lines = info["subtitleLines"]
        self.assertLessEqual(len(lines), 2)
        self.assertLess(info["subtitleSize"], shorts_mod.VERT_SUB_SIZE,
                        "긴 문장은 글씨를 자동으로 줄여 2줄 안에")
        zone = info["safe"]
        sx0, sy0, sx1, sy1 = info["subtitle"]
        self.assertGreaterEqual(sx0, zone["left"])
        self.assertLessEqual(sx1, zone["right"])
        self.assertLessEqual(sy1, zone["subBottom"])
        inner_w = (zone["right"] - zone["left"]) - 2 * 20 - 8 - 10
        self.assertLessEqual(self._max_width(lines, info["subtitleSize"]), inner_w + 0.5)
        joined = " ".join(lines)
        body = joined[:-1] if joined.endswith("…") else joined
        self.assertEqual(body.rstrip(), long_sub[:len(body.rstrip())].rstrip(),
                         "어절 단위로만 줄바꿈·생략 — 단어 중간 절단 0")
        self.assertFalse(any(ln.endswith("범하") for ln in lines))

    def test_absurdly_long_caption_ellipsis_at_word_boundary(self):
        huge = " ".join(["건강습관"] * 30)
        info, p = self._frame(huge, "huge.png")
        lines = info["subtitleLines"]
        self.assertLessEqual(len(lines), 2)
        self.assertTrue(lines[-1].endswith("…"), lines)
        for ln in lines:
            for tok in ln.replace("…", "").split():
                self.assertEqual(tok, "건강습관", "단어 중간 절단 금지: %s" % (tok,))


# ------------------------------------------------------------------ ④ 쇼츠 배경에서 본편 자막 제거
class ShortsBackgroundCropTest(Base):
    def setUp(self):
        super().setUp()
        self.ffmpeg, self.ffprobe = util_mod.find_ffmpeg()
        if not self.ffmpeg:
            self.skipTest("ffmpeg 없음")
        self.src = os.path.join(self.td, "main.mp4")
        # 위 80% = 밝은 하늘색(배경), 아래 20% = 순빨강(본편 하단 구워진 자막 영역 모사)
        vf = ("drawbox=x=0:y=0:w=iw:h=ih:color=0x9CCBEA:t=fill,"
              "drawbox=x=0:y=ih*0.80:w=iw:h=ih*0.20:color=0xFF0000:t=fill")
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-f", "lavfi",
                        "-i", "color=c=0x9CCBEA:size=1920x1080:rate=25:duration=4",
                        "-f", "lavfi", "-i", "sine=frequency=220:duration=4",
                        "-vf", vf, "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", self.src], check=True)

    def _frame_png(self, out_mp4, at=1.0):
        from PIL import Image
        shot = os.path.join(self.td, "shot_%s.png" % os.path.basename(out_mp4))
        subprocess.run([self.ffmpeg, "-v", "error", "-y", "-ss", "%.2f" % at, "-i", out_mp4,
                        "-frames:v", "1", shot], check=True)
        return Image.open(shot).convert("RGB")

    @staticmethod
    def _red_pixels(im, box=None):
        rgb = im.crop(box) if box else im
        return sum(1 for r, g, b in rgb.getdata() if r > 180 and g < 80 and b < 80)

    def test_constant_and_filter_string(self):
        self.assertAlmostEqual(video_mod.SHORTS_SRC_KEEP_TOP, 0.80)
        f = video_mod._shorts_src_crop(video_mod.SHORTS_SRC_KEEP_TOP)
        self.assertIn("crop=iw:trunc(ih*0.8000/2)*2:0:0", f)
        self.assertEqual(video_mod._shorts_src_crop(None), "")
        int(round(1080 * video_mod.SHORTS_SRC_KEEP_TOP))  # 864px
        self.assertLessEqual(int(round(1080 * video_mod.SHORTS_SRC_KEEP_TOP)), 864)

    def test_full_health_shorts_has_no_main_caption_remnant(self):
        frame = shorts_mod.make_health_frame(os.path.join(self.td, "frame.png"),
                                             title=TITLE, subtitle=CAPTION, badge="알고보면")
        out = os.path.join(self.td, "short_health.mp4")
        video_mod.make_card_shorts(self.src, out, self.ffmpeg, 0.0, 2.0, frame=frame)
        self.assertTrue(os.path.isfile(out) and os.path.getsize(out) > 10000)
        im = self._frame_png(out)
        self.assertEqual(im.size, (1080, 1920))
        self.assertEqual(self._red_pixels(im), 0,
                         "본편 하단(빨강) 자막 영역이 쇼츠에 단 1픽셀도 남지 않는다")
        # 쇼츠 자체 프레임(배지·제목·자막 칩)은 정상으로 얹혀 있다
        sx0, sy0, sx1, sy1 = frame["subtitle"]
        sc = 1080 / 720.0
        px = im.getpixel((int((sx0 + sx1) / 2 * sc), int((sy0 + 6) * sc)))
        self.assertTrue(min(px) > 150, "자막 칩이 얹혀야 한다: %s" % (px,))

    def test_card_frame_with_src_keep_top_crops_caption_band(self):
        frame = shorts_mod.make_card_frame(os.path.join(self.td, "card.png"),
                                           title="테스트 제목", caption="대사")
        frame["srcKeepTop"] = video_mod.SHORTS_SRC_KEEP_TOP
        out = os.path.join(self.td, "short_card.mp4")
        video_mod.make_card_shorts(self.src, out, self.ffmpeg, 0.0, 2.0, frame=frame)
        im = self._frame_png(out)
        mx, my, mw, mh = frame["media"]
        # 가운데 16:9 영상 상자 안에 빨강(본편 하단)이 들어오지 않는다
        self.assertEqual(self._red_pixels(im, (mx + 4, my + 4, mx + mw - 4, my + mh - 4)), 0)
        # 상자 가운데는 하늘색 배경이어야 한다 (영상이 실제로 들어 있음)
        r, g, b = im.getpixel((mx + mw // 2, my + mh // 2))
        self.assertLess(r, 220)
        self.assertGreater(b, 150)

    def test_plain_fallback_with_keep_top_crops_caption_band(self):
        out = os.path.join(self.td, "short_plain.mp4")
        video_mod.make_shorts(self.src, out, self.ffmpeg, 0.0, 2.0,
                              keep_top=video_mod.SHORTS_SRC_KEEP_TOP)
        im = self._frame_png(out)
        self.assertEqual(im.size, (1080, 1920))
        self.assertEqual(self._red_pixels(im), 0)


# ------------------------------------------------------------------ ⑤ 서버 연결
class ServerWiringTest(unittest.TestCase):
    def setUp(self):
        self.src = _read("서버.py")

    def test_health_and_essay_full_frames_go_through_make_card_shorts(self):
        self.assertIn("shorts_mod.make_health_frame(", self.src)
        self.assertIn("essay_mod.make_essay_frame(", self.src)
        self.assertIn("video_mod.make_card_shorts(video_path, sp, narration[\"ffmpeg\"], start, sec,",
                      self.src)

    def test_card_mode_with_subtitles_sets_src_keep_top(self):
        i = self.src.index("frame = shorts_mod.make_card_frame(")
        seg = self.src[i:i + 700]
        self.assertIn("if subs_on or info_on:", seg)
        self.assertIn("frame[\"srcKeepTop\"] = video_mod.SHORTS_SRC_KEEP_TOP", seg)

    def test_shorts_caption_uses_rebuilt_sentences(self):
        self.assertIn("def _cut_sentences(", _read(os.path.join("engine", "shorts.py")))
        self.assertIn("sents = _cut_sentences(texts, offs, ends)",
                      _read(os.path.join("engine", "shorts.py")))


# ------------------------------------------------------------------ ⑥ 버전
class VersionTest(unittest.TestCase):
    def test_version_is_2347_and_readme(self):
        self.assertEqual(version_mod.VERSION, "2.3.47")
        self.assertGreaterEqual(updater_mod.parse_version(version_mod.VERSION), (2, 3, 47))
        vj = json.loads(_read("version.json"))
        self.assertEqual(vj.get("version"), "2.3.47")
        self.assertIn("history-maker-2.3.47.zip", vj.get("zip") or "")
        self.assertEqual(len(vj.get("sha256") or ""), 64)
        readme = _read("README_사용법.md")
        self.assertIn("v" + version_mod.VERSION, readme.splitlines()[0])
        self.assertIn("## v2.3.47 자세히", readme)


if __name__ == "__main__":
    unittest.main()
