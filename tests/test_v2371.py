# -*- coding: utf-8 -*-
"""v2.3.71 — 🎬 밝은 건축·공학 단면도 배경 + 타이포그래피 업그레이드(신비한 건축사전 결 · Pretendard Bold/ExtraBold).

    python -m unittest tests.test_v2371 -v

성재님이 v2.3.70 6컷 시트를 보고 "배경을밝게해" · "신비한건축같은 글씨체.영상수준으로".

검증 핵심
· 밝은 팔레트 — 승강로 #E5EAF2~#D5DDE9 · 콘크리트 벽 #BCC6D6~#C9D2DF · 건축선 #24324A/#4A5A73
  · 스틸 레일 #7A899E~#A0AEC0 · 카 크림 #FFF9EC + 프레임 #2B3B55 · 안전등 #10B981 · 경광등 #EF4444.
· 배경 캔버스가 밝고(평균 170+) 가장자리까지 꽉 참 · 노랑/차콜 경고 줄무늬 유지 · 다크네이비 건축선 존재 · 치수 눈금.
· 오버레이 대비 — 밝은 쿨화이트 베일 위 다크네이비 2톤 타이틀(오렌지 키워드) · 짙은 네이비 유리 HUD(262×116) · 다크 캡슐 자막(38px) + 골드 하이라이트.
· 타이포그래피 — 번들 Pretendard Bold/ExtraBold(OFL 1.1) 실제 굵은 웨이트 · 타이트 자간(track) · bold 이중 긋기 제거.
· 1컷 '8가닥 와이어' 콜아웃 — 오른쪽 HUD와 가로 완전 분리 · HUD 아래·카 지붕 위 여백 · LED 15F 표시창과도 겹침 0 · 꺾임 지시선 + 원형 점.
· 품질 기준 유지 — 카메라 5샷(줌 프로파일 동일) · PAD=M×SS · draw_person · 1440×2560 · CRF 14 · unsharp 0.55 · tune animation · bt709 · AI 표시 · 0원.
· 버전 2.3.71 · zip sha256 · README · 이전 기능 그대로.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import unittest
import wave
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import numpy as np                        # noqa: E402
from PIL import Image, ImageChops         # noqa: E402

from engine import cutaway_anim as ca     # noqa: E402
from engine import remote_cmd as rc       # noqa: E402
from engine import version as version_mod  # noqa: E402

OUT_SCALE = ca.CUTAWAY_OUT_W / float(ca.W)
FONTS_DIR = os.path.join(ROOT, "assets", "fonts")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _luma(im):
    return np.asarray(im.convert("L"), dtype=np.float32)


def _view(tn):
    """기준 시각 tn 에서 화면이 보는 월드 창 — (cx, cy, z, view_top, view_left)."""
    cx, cy, z = ca.camera_pose(tn)
    shx, shy = ca.camera_shake(tn)
    cx, cy, z = ca._cam_clamp(cx + shx, cy + shy, z)
    vw, vh = ca.W / z, ca.H / z
    return cx, cy, z, cy - vh / 2.0, cx - vw / 2.0


def _scratch_dr():
    return ca.Dr(Image.new("RGB", (16, 16)))


def _write_tone_wav(path, seconds, sr=48000, freq=220.0, amp=0.12):
    n = max(1, int(round(sr * float(seconds))))
    t = np.arange(n) / float(sr)
    x = amp * np.sin(2 * np.pi * freq * t) * np.hanning(n) if n > 2 else np.zeros(n)
    pcm = (np.clip(x, -0.999, 0.999) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


# ================================================================ ① 밝은 건축·공학 단면도 팔레트
class BrightPaletteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.bg = ca.build_bg(cls.sc)

    def test_palette_hex_matches_brief(self):
        self.assertEqual(ca.SHAFT_C, (229, 234, 242))      # #E5EAF2 승강로 내부
        self.assertEqual(ca.SHAFT_C2, (213, 221, 233))     # #D5DDE9
        self.assertEqual(ca.WALL_C, (188, 198, 214))       # #BCC6D6 콘크리트 벽
        self.assertEqual(ca.WALL_HI, (201, 210, 223))      # #C9D2DF 슬래브
        self.assertEqual(ca.EDGE_DARK, (36, 50, 74))       # #24324A 건축선·외곽
        self.assertEqual(ca.LINE_SOFT, (74, 90, 115))      # #4A5A73 보조선
        self.assertEqual(ca.RAIL_C, (122, 137, 158))       # #7A899E 가이드 레일
        self.assertEqual(ca.RAIL_MID, (160, 174, 192))     # #A0AEC0 레일 밝은 면
        self.assertEqual(ca.CAB_IN, (255, 249, 236))       # #FFF9EC 카 내부
        self.assertEqual(ca.CAB_FRAME, (43, 59, 85))       # #2B3B55 카 프레임
        self.assertEqual(ca.GREEN, (16, 185, 129))         # #10B981 안전등
        self.assertEqual(ca.RED, (239, 68, 68))            # #EF4444 경광등
        self.assertLess(sum(ca.GLASS), 120)                # 유리 HUD 는 짙은 네이비 유지
        self.assertEqual(ca.NIGHT, ca.SHAFT_C)             # 옛 승강로 이름도 밝은 쿨화이트
        self.assertEqual(ca.NIGHT_2, ca.SHAFT_C2)
        src = _read("engine/cutaway_anim.py")
        for old in ("(8, 13, 26)", "(17, 27, 47)", "(28, 44, 72)", "(46, 60, 86)", "(5, 9, 18)"):
            self.assertNotIn(old, src)                     # 옛 밤 네이비 배경값 제거
        self.assertIn("def _elev_bg(", src)

    def test_background_canvas_is_bright_architectural_cutaway(self):
        arr = _luma(self.bg)
        self.assertEqual(self.bg.size, (ca.CW, ca.CH))
        # 모서리까지 밝은 쿨화이트·블루그레이 (밤 네이비 아님)
        for v in (arr[2, 2], arr[2, -3], arr[-3, 2], arr[-3, -3]):
            self.assertGreater(float(v), 140.0)
        self.assertGreater(float(arr.mean()), 170.0)
        self.assertGreater(float(arr.max()), 230.0)
        self.assertLess(float(arr.min()), 70.0)            # 다크네이비 건축선·외곽선
        bgc = np.asarray(self.bg, dtype=np.int16)
        yellow = ((bgc[:, :, 0] > 225) & (bgc[:, :, 1] > 160) & (bgc[:, :, 2] < 120)).mean()
        self.assertGreater(float(yellow), 0.002)           # 노랑/차콜 경고 줄무늬 유지
        beige = ((np.abs(bgc[:, :, 0] - 245) < 5) & (np.abs(bgc[:, :, 1] - 237) < 5)
                 & (np.abs(bgc[:, :, 2] - 222) < 5)).mean()
        self.assertLess(float(beige), 0.005)               # 옛 종이 베이지 0

    def test_bg_color_regions_shaft_wall_rail_pit(self):
        def px(wx, wy):
            return self.bg.getpixel((int(round(wx * ca.SS + ca.PAD)), int(round(wy * ca.SS + ca.PAD))))
        # 승강로 먼쪽 벽 — 밝은 쿨화이트 (#E5EAF2~#D5DDE9 계열)
        s = px(120, 1500)
        self.assertTrue(s[0] >= 205 and s[1] >= 212 and s[2] >= 225, s)
        self.assertLessEqual(s[0], 240)
        # 콘크리트 벽 — 중명도 블루그레이 (#BCC6D6~#C9D2DF 계열)
        w = px(36, 1500)
        self.assertTrue(170 <= w[0] <= 215 and 180 <= w[1] <= 225 and 195 <= w[2] <= 235, w)
        # 가이드 레일 — 메탈릭 스틸 그레이 (#7A899E)
        r = px(245, 1500)
        self.assertLessEqual(abs(r[0] - ca.RAIL_C[0]) + abs(r[1] - ca.RAIL_C[1])
                             + abs(r[2] - ca.RAIL_C[2]), 12, r)
        # 기계실 경고 빔 — 선명한 노랑 줄무늬
        b = px(300, 338)
        self.assertGreater(b[0], 220)
        self.assertGreater(b[1], 170)
        self.assertLess(b[2], 120)
        # 피트 — 라이트 콘크리트
        p = px(540, 1870)
        self.assertGreater(p[0], 180)
        self.assertGreater(p[1], 190)
        self.assertGreater(p[2], 200)

    def test_dimension_ticks_and_soft_lighting_present(self):
        src = _read("engine/cutaway_anim.py")
        self.assertIn("dimension ticks", src)              # 치수 눈금
        self.assertIn("dimx", src)                         # 세로 치수선
        self.assertIn("그라데이션", src)                    # 벽면 그라데이션 셰이딩
        self.assertIn("부드러운 조명", src)
        # 벽면 그라데이션: 벽 바깥쪽이 승강로 쪽보다 살짝 어둡다
        def px(wx, wy):
            return self.bg.getpixel((int(round(wx * ca.SS + ca.PAD)), int(round(wy * ca.SS + ca.PAD))))
        outer = sum(px(-100, 1500)[:3]) / 3.0
        inner = sum(px(40, 1500)[:3]) / 3.0
        self.assertLess(outer, inner, (outer, inner))


# ================================================================ ② 밝은 배경 위 오버레이 대비
class BrightOverlayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)
        cls.im = ca.render_frame(cls.sc, cls.bg, 1.0, cls.tl)
        cls.lum = _luma(cls.im)

    def test_frame_is_bright_yet_high_contrast(self):
        lum = self.lum
        self.assertGreater(float((lum > 180).mean()), 0.55)     # 밝은 단면도가 화면 대부분
        self.assertGreater(float((lum > 210).mean()), 0.45)
        self.assertGreater(float(np.percentile(lum, 99)), 235.0)
        self.assertLess(float(np.percentile(lum, 5)), 70.0)     # 짙은 선·글씨
        self.assertGreater(float(np.percentile(lum, 95) - np.percentile(lum, 5)), 180.0)

    def test_top_title_is_two_tone_dark_navy_on_light_veil(self):
        # 상단 쿨화이트 베일 — 밝고 균일
        top = self.lum[:int(100 * OUT_SCALE), :]
        self.assertGreater(float(top.mean()), 200.0)
        # 타이틀 띠: 짙은 다크네이비 글씨 + 오렌지 키워드(2톤), 흰 글씨 아님
        y = ca.TOP_TITLE_Y
        band = self.lum[int((y - 40) * OUT_SCALE):int((y + 30) * OUT_SCALE), :]
        self.assertLess(float(band.min()), 60.0)
        self.assertGreater(float((band < 80).mean()), 0.04)
        self.assertGreater(float((band > 235).mean()), 0.02)       # 흰 헤일로(밝은 배경용)
        rgb = np.asarray(self.im, dtype=np.int16)[int((y - 40) * OUT_SCALE):int((y + 30) * OUT_SCALE), :]
        navy = ((np.abs(rgb[:, :, 0] - ca.TITLE_NAVY[0]) < 25) & (np.abs(rgb[:, :, 1] - ca.TITLE_NAVY[1]) < 25)
                & (np.abs(rgb[:, :, 2] - ca.TITLE_NAVY[2]) < 30)).sum()
        orange = ((rgb[:, :, 0] > 200) & (rgb[:, :, 1] > 80) & (rgb[:, :, 1] < 150)
                  & (rgb[:, :, 2] < 80)).sum()
        self.assertGreater(int(navy), 3000)                         # 짙은 네이비 본문
        self.assertGreater(int(orange), 1500)                       # 오렌지 강조 키워드

    def test_hud_and_subtitle_stay_dark_glass_with_bright_text(self):
        x0, y0, x1, y1 = ca.HUD_BOX
        left = self.lum[int((y0 + 4) * OUT_SCALE):int((y1 - 4) * OUT_SCALE),
                        int((x0 + 6) * OUT_SCALE):int((x0 + ca.HUD_BADGE_W - 6) * OUT_SCALE)]
        self.assertLess(float(left.mean()), 90.0)
        self.assertGreater(float(left.max()), 200.0)
        self.assertGreater(float((left > 195).mean()), 0.012)
        right = self.lum[int((y0 + 4) * OUT_SCALE):int((y1 - 4) * OUT_SCALE),
                         int((ca.HUD_RIGHT_X + 6) * OUT_SCALE):int((ca.HUD_RIGHT_X + ca.HUD_BADGE_W - 6) * OUT_SCALE)]
        self.assertLess(float(right.mean()), 90.0)
        self.assertGreater(float(right.max()), 200.0)

    def test_subtitle_capsule_gold_highlight(self):
        sc_nosub = dict(self.sc)
        sc_nosub["beats"] = [dict(b, sub=[], hl=[]) for b in self.sc["beats"]]
        a = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        b = ca.render_frame(sc_nosub, self.bg, 2.8, self.tl)
        diff = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 8 else 0)
        bb = diff.getbbox()
        self.assertIsNotNone(bb)
        x0, y0, x1, y1 = [v / OUT_SCALE for v in bb]
        self.assertGreaterEqual(x0, 60.0)
        self.assertLessEqual(x1, ca.W - 60.0)
        self.assertGreaterEqual(y0, ca.SUB_BOTTOM - 150.0)
        self.assertLessEqual(y1, ca.SUB_BOTTOM + 8.0)
        self.assertLessEqual(y1, ca.H * 0.62 + 8.0)
        self.assertLessEqual(y1 - y0, 132.0)
        patch = _luma(a)[bb[1]:bb[3], bb[0]:bb[2]]
        self.assertLess(float(patch.min()), 30.0)                  # 짙은 유리 캡슐
        self.assertGreater(float(patch.max()), 235.0)              # 밝은 흰 글씨
        rgb = np.asarray(a.crop(bb), dtype=np.int16)
        gold = ((rgb[:, :, 0] > 230) & (rgb[:, :, 1] > 160) & (rgb[:, :, 2] < 140)).sum()
        self.assertGreater(int(gold), 800)                         # 핵심어 골드 하이라이트
        self.assertGreater(int((rgb > 235).all(axis=2).sum()), 800)  # 나머지 흰 글씨

    def test_sizes_kept_from_v2370(self):
        self.assertEqual(ca.TITLE_PX, 52)
        self.assertEqual(ca.SUB_SIZE, 38)
        self.assertEqual((ca.HUD_BADGE_W, ca.HUD_BADGE_H), (262.0, 116.0))
        self.assertEqual(ca.HUD_BOX, (34.0, 262.0, 1046.0, 378.0))
        # v2.3.77 — 유튜브 쇼츠 하단 UI 안전 구역: 1528(79.6%) → 1190(62%)
        self.assertEqual(ca.SUB_BOTTOM, 1190.0)
        self.assertEqual(ca.CALL_OUT_H, 74.0)
        self.assertEqual(ca.CALL_OUT_WINDOWS, ((0.45, 2.32), (6.42, 8.30)))

    def test_green_safety_and_red_warning_pop_on_bright(self):
        im = ca.render_frame(self.sc, self.bg, 9.2, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        green = ((rgb[:, :, 1] > 140) & (rgb[:, :, 0] < 90) & (rgb[:, :, 2] < 180)
                 & ((rgb[:, :, 1] - rgb[:, :, 0]) > 70)).sum()
        self.assertGreater(int(green), 1500)                       # 초록 안전등 #10B981
        im2 = ca.render_frame(self.sc, self.bg, 2.9, self.tl)
        rgb2 = np.asarray(im2, dtype=np.int16)
        red = ((rgb2[:, :, 0] > 190) & (rgb2[:, :, 1] < 110) & (rgb2[:, :, 2] < 110)).sum()
        self.assertGreater(int(red), 1000)                         # 빨간 경광등 #EF4444


# ================================================================ ③ 타이포그래피 — Pretendard Bold/ExtraBold
class TypographyTest(unittest.TestCase):
    def test_bundled_pretendard_fonts_exist_with_ofl(self):
        bold = os.path.join(FONTS_DIR, "Pretendard-Bold.otf")
        xbold = os.path.join(FONTS_DIR, "Pretendard-ExtraBold.otf")
        ofl = os.path.join(FONTS_DIR, "OFL.txt")
        self.assertTrue(os.path.isfile(bold), bold)
        self.assertTrue(os.path.isfile(xbold), xbold)
        self.assertTrue(os.path.isfile(ofl), ofl)
        self.assertGreater(os.path.getsize(bold), 500000)
        self.assertGreater(os.path.getsize(xbold), 500000)
        with open(ofl, encoding="utf-8") as fh:
            lic = fh.read()
        self.assertIn("SIL OPEN FONT LICENSE", lic.upper())
        self.assertIn("Pretendard", lic)
        # 실제로 이 폰트들로 해석된다
        self.assertTrue(ca.font_regular().endswith("Pretendard-Bold.otf"), ca.font_regular())
        self.assertTrue(ca.font_display().endswith("Pretendard-ExtraBold.otf"), ca.font_display())
        self.assertNotEqual(ca.font_regular(), ca.font_display())   # 실제 굵은 웨이트 2종
        f = ca.ImageFont.truetype(ca.font_regular(), 40)
        self.assertGreater(f.getlength("케이블이 끊어진 순간"), 100.0)   # 한글 글리프 정상

    def test_tight_tracking_and_real_weight_no_double_draw(self):
        d = _scratch_dr()
        w0 = d.tlen_tracked("케이블이 끊어진 순간", 52, font=ca.font_display(), track=0.0)
        w1 = d.tlen_tracked("케이블이 끊어진 순간", 52, font=ca.font_display(), track=ca.TITLE_TRACK)
        self.assertLess(ca.TITLE_TRACK, 0.0)                       # 타이트(음수) 자간
        self.assertLess(w1, w0 - 5.0)                              # 10자 → 9간격 × -1.4px
        # 자간 적용 Dr.text 가 실제로 더 좁게 그린다
        im0 = Image.new("RGB", (1400, 200), (240, 240, 240))
        im1 = Image.new("RGB", (1400, 200), (240, 240, 240))
        ca.Dr(im0, scale=1.0, ox=0, oy=0).text(700, 100, "케이블이 끊어진 순간", 52, (10, 20, 40, 255),
                                             anchor="mm", font=ca.font_display())
        ca.Dr(im1, scale=1.0, ox=0, oy=0).text(700, 100, "케이블이 끊어진 순간", 52, (10, 20, 40, 255),
                                             anchor="mm", font=ca.font_display(), track=ca.TITLE_TRACK)
        a0 = np.asarray(im0.convert("L"), dtype=np.float32)
        a1 = np.asarray(im1.convert("L"), dtype=np.float32)
        cols0 = np.where((a0 < 120).any(axis=0))[0]
        cols1 = np.where((a1 < 120).any(axis=0))[0]
        self.assertLess(cols1.max() - cols1.min(), cols0.max() - cols0.min())
        # 제목/자막 그리기는 bold 이중 긋기 시뮬레이션 대신 실제 웨이트 + 자간
        src = _read("engine/cutaway_anim.py")
        self.assertIn("font_display()", src)
        self.assertIn("def draw_text_runs(", src)
        self.assertIn("track=TITLE_TRACK", src)
        self.assertIn("def _bundle_font(", src)
        self.assertIn("Pretendard-Bold.otf", src)
        self.assertIn("Pretendard-ExtraBold.otf", src)

    def test_headline_two_tone_and_subtitle_hl_runs(self):
        sc = ca.get_scene("elevator_safety_drop")
        self.assertIn(sc["headlineEmphasis"], sc["headline"])
        runs = ca._headline_runs(sc, sc["headline"])
        self.assertEqual(len(runs), 2)
        self.assertEqual(runs[0][0] + runs[1][0], sc["headline"])
        self.assertEqual(runs[1][1][:3], ca.ORANGE)
        self.assertEqual(runs[0][1][:3], ca.TITLE_NAVY)
        # 자막 핵심어 하이라이트
        for b in sc["beats"]:
            self.assertTrue(b.get("hl"), b["id"])
            for w in b["hl"]:
                self.assertTrue(any(w in ln for ln in b["sub"]), (b["id"], w))
        r = ca._hl_runs("15층, 8가닥 와이어에", ["8가닥 와이어"], (255, 255, 255, 255), (255, 198, 92, 255))
        self.assertEqual("".join(t for t, _c in r), "15층, 8가닥 와이어에")
        hl = [t for t, c in r if c[:3] == ca.SUB_HL]
        self.assertEqual(hl, ["8가닥 와이어"])
        r2 = ca._hl_runs("쐐기 브레이크가 레일을 콱 잡습니다!", ["쐐기 브레이크"], (255, 255, 255, 255),
                         (255, 198, 92, 255))
        self.assertEqual([t for t, c in r2 if c[:3] == ca.SUB_HL], ["쐐기 브레이크"])


# ================================================================ ④ 1컷 콜아웃 완전 분리 (HUD · 카 · LED)
class CalloutSeparationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)
        cls.d = _scratch_dr()
        cls.w1 = ca.badge_width(cls.d, "8가닥 와이어", "SUSPENSION ROPES", 28)
        cls.w2 = ca.badge_width(cls.d, "쐐기 브레이크 작동", "GOVERNOR TRIP · 레일 고정", 28)
        cls.x1 = ca.CALL_OUT_1_RIGHT - cls.w1
        cls.y1 = ca.CALL_OUT_1[1]

    def test_callout1_world_box_clears_hud_led_and_cab(self):
        # 오른쪽 HUD 배지(784~1046)와 가로로 완전히 분리
        self.assertLess(self.x1 + self.w1, ca.HUD_RIGHT_X - 200.0)
        # 카 LED 표시창(월드 471~609 · y 346~390) 왼쪽으로 비켜 — 겹침 0
        self.assertLessEqual(self.x1 + self.w1 + 3.0, 540.0 - 69.0 - 4.0)
        # 태그는 HUD 아래·카 지붕(420) 위 띠
        self.assertLessEqual(self.y1 + ca.CALL_OUT_H + 3.0, 420.0 - 8.0)
        self.assertGreater(self.y1, 300.0)

    def test_callout1_clear_every_frame_of_window(self):
        t0, t1 = ca.CALL_OUT_WINDOWS[0]
        t = t0 + 0.001
        while t <= t1:
            cx, cy, z, vt, vl = _view(t)
            box_top = (self.y1 - 3.0 - vt) * z
            box_bot = (self.y1 + ca.CALL_OUT_H + 3.0 - vt) * z
            box_right = (self.x1 + self.w1 + 3.0 - vl) * z
            self.assertGreaterEqual(box_top - ca.HUD_BOX[3], ca.HUD_MIN_GAP, (t, box_top))
            self.assertLessEqual(box_right, ca.HUD_RIGHT_X - 24.0, (t, box_right))   # 오른쪽 HUD 열과 분리
            cab_top = (ca.yfloor(ca.cab_floor(t)) - ca.CAB_H - vt) * z
            self.assertLessEqual(box_bot, cab_top - 8.0, (t, box_bot, cab_top))
            self.assertGreater(box_top, 0.0)
            self.assertGreater((self.x1 - vl) * z, 40.0)                              # 화면 밖으로 안 나감
            t += 0.05

    def test_rendered_callout_pixels_clear_of_hud_and_led(self):
        orig = ca.draw_world_tag

        def _nop(*a, **k):
            return None

        try:
            for t, min_gap in ((0.8, 40.0), (1.0, 40.0), (1.5, 40.0), (2.0, 40.0)):
                a = ca.render_frame(self.sc, self.bg, t, self.tl)
                ca.draw_world_tag = _nop
                b = ca.render_frame(self.sc, self.bg, t, self.tl)
                ca.draw_world_tag = orig
                d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 10 else 0)
                bb = d.getbbox()
                self.assertIsNotNone(bb, t)
                top, right = bb[1] / OUT_SCALE, bb[2] / OUT_SCALE
                self.assertGreaterEqual(top - ca.HUD_BOX[3], min_gap, (t, top))
                self.assertLessEqual(right, ca.HUD_RIGHT_X - 20.0, (t, right))
                # 카 LED 15F 표시창 영역에는 태그·지시선 픽셀이 하나도 없다 (완전 분리)
                cx, cy, z, vt, vl = _view(t)
                lx0 = int((540.0 - 69.0 - 6.0 - vl) * z * OUT_SCALE)
                lx1 = int((540.0 + 69.0 + 6.0 - vl) * z * OUT_SCALE)
                ly0 = int((346.0 - 6.0 - vt) * z * OUT_SCALE)
                ly1 = int((390.0 + 6.0 - vt) * z * OUT_SCALE)
                led_hits = int((np.asarray(d, dtype=np.uint8)[max(0, ly0):ly1, max(0, lx0):lx1] > 0).sum())
                self.assertEqual(led_hits, 0, (t, led_hits))
        finally:
            ca.draw_world_tag = orig

    def test_callout2_still_below_hud_with_elbow_leader(self):
        t0, t1 = ca.CALL_OUT_WINDOWS[1]
        t = t0 + 0.001
        while t <= t1:
            cx, cy, z, vt, vl = _view(t)
            box_top = (ca.CALL_OUT_2[1] - 3.0 - vt) * z
            self.assertGreaterEqual(box_top - ca.HUD_BOX[3], ca.HUD_MIN_GAP, (t, box_top))
            self.assertLess((ca.CALL_OUT_2[0] - vl) * z, ca.W - 100.0)
            t += 0.05
        src = _read("engine/cutaway_anim.py")
        self.assertIn("l2x + 46.0", src)             # 꺾임 지시선
        self.assertIn("leader=[(lx1, c1y), (lx1, 296.0), (CAB_CX + 24, 296.0)]", src)
        self.assertIn("d.ell(ex, ey, 9.0, 9.0", src)  # 원형 점
        # 원형 점 색(오렌지)이 렌더에 존재
        im = ca.render_frame(self.sc, self.bg, 7.4, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        ora = ((rgb[:, :, 0] > 190) & (rgb[:, :, 1] > 70) & (rgb[:, :, 1] < 160)
               & (rgb[:, :, 2] < 90)).sum()
        self.assertGreater(int(ora), 1500)           # 오렌지 지시선·점·강조 바


# ================================================================ ⑤ 품질 기준 유지 · 월드 캔버스 · 풀백
class QualityKeptTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_quality_constants_unchanged(self):
        self.assertEqual(ca.CRF, "14")
        self.assertEqual(ca.PRESET, "slow")
        self.assertEqual(ca.TUNE, "animation")
        self.assertEqual(ca.X264_LEVEL, "5.1")
        self.assertEqual(ca.UNSHARP, "unsharp=3:3:0.55:3:3:0.0")
        self.assertIs(ca.GRAIN, False)
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))
        self.assertEqual(ca.SS, 3)
        self.assertEqual(ca.PAD, ca.M * ca.SS)
        self.assertEqual((ca.CW, ca.CH), (ca.W * ca.SS + 2 * ca.PAD, ca.H * ca.SS + 2 * ca.PAD))
        self.assertEqual(self.bg.size, (ca.CW, ca.CH))
        sc = self.sc
        self.assertIn(ca.AI_DISCLOSURE, sc["default_description"])
        self.assertIn("AI 합성 음성", ca.AI_DISCLOSURE)
        src = _read("engine/cutaway_anim.py")
        self.assertIn('"unsharp=3:3:0.55:3:3:0.0"', src)
        self.assertIn("def draw_person(", src)
        self.assertIn("def person_state(", src)
        self.assertIn("free_only=True", src)
        self.assertNotIn("paidGeminiKey", src)
        self.assertNotIn("typecast_tts", src)

    def test_camera_zoom_profile_unchanged_from_v2370(self):
        z = lambda t: ca.camera_pose(t)[2]
        self.assertAlmostEqual(z(0.0), 1.05, delta=0.01)
        self.assertAlmostEqual(z(2.0), 1.16, delta=0.015)
        self.assertAlmostEqual(z(3.3), 1.48, delta=0.02)
        self.assertAlmostEqual(z(5.0), 1.18, delta=0.03)
        self.assertAlmostEqual(z(6.45), 1.42, delta=0.03)
        self.assertTrue(1.30 <= z(8.0) <= 1.40, z(8.0))
        self.assertAlmostEqual(z(8.78), 1.45, delta=0.02)
        self.assertAlmostEqual(z(11.6), 1.14, delta=0.02)

    def test_person_and_cab_high_contrast_on_bright_bg(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        box = rgb[int(620 * OUT_SCALE):int(900 * OUT_SCALE),
                  int(430 * OUT_SCALE):int(640 * OUT_SCALE)].reshape(-1, 3)

        def count(c, tol=8):
            c = np.array(c)
            return int((np.abs(box - c).max(axis=1) <= tol).sum())

        self.assertGreater(count(ca.JACKET), 400)
        self.assertGreater(count(ca.PANTS), 400)
        self.assertGreater(count(ca.SKIN), 250)
        self.assertGreater(count(ca.HAIR), 250)
        self.assertGreater(count(ca.CAB_IN, 10), 20000)   # 크림 화이트 내부
        # 카 프레임 짙은 네이비(#2B3B55)도 실제로 있다 (카 두께 포함 넓은 영역)
        frame = ((np.abs(rgb - np.array(ca.CAB_FRAME)).max(axis=2) <= 12))
        dark = int(frame.sum())
        self.assertGreater(dark, 20000)

    def test_pullback_frame_cab_bottom_above_subtitle(self):
        im = ca.render_frame(self.sc, self.bg, 11.6, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        col = rgb[:, int(700 * OUT_SCALE):int(760 * OUT_SCALE), :]
        cream = ((col[:, :, 0] > 244) & (col[:, :, 1] > 236)
                 & ((col[:, :, 0] - col[:, :, 2]) > 8)).mean(axis=1)
        rows = np.where(cream > 0.5)[0]
        self.assertGreater(len(rows), 10)
        self.assertGreater(rows.max() / OUT_SCALE, 1100.0)
        self.assertLess(rows.max() / OUT_SCALE, 1406.0 - 40.0)
        sc_nosub = dict(self.sc)
        sc_nosub["beats"] = [dict(b, sub=[], hl=[]) for b in self.sc["beats"]]
        im2 = ca.render_frame(sc_nosub, self.bg, 11.6, self.tl)
        d = ImageChops.difference(im, im2).convert("L").point(lambda v: 255 if v > 8 else 0)
        bb = d.getbbox()
        # v2.3.77 — 캡슐이 위로 올라와 카 아래끝을 스치지만 유튜브 쇼츠 UI 안전선(62%) 위에서 끝난다
        self.assertGreaterEqual(bb[1] / OUT_SCALE, ca.SUB_BOTTOM - 150.0)
        self.assertLessEqual(bb[3] / OUT_SCALE, ca.H * 0.62 + 10.0)


# ================================================================ ⑥ 보고서 · 버전 · zip
class ReportVersionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca2371_")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_run_report_has_v2371_layout(self):
        def fake_synth(text, out, voice):
            return _write_tone_wav(out, 0.3)

        cmd = {"id": "test-cutaway-2371-report", "kind": "cutaway_shorts", "approved": True,
               "scene": "elevator_safety_drop", "channelId": "algobomyeon",
               "voiceEngine": "gemini", "geminiVoice": "Charon", "upload": True,
               "publishMode": "local"}
        res = ca.run(cmd, settings={}, base=self.tmp, synth_fn=fake_synth,
                     publish_preview=False, render=False)
        self.assertTrue(res["ok"], res)
        rep = res["report"]
        lay = rep["layout"]
        self.assertEqual(lay["style"], "v2.3.71-bright-blueprint")
        self.assertEqual(lay["theme"], "bright_architectural_cutaway")
        self.assertEqual(lay["palette"], "light_concrete_bluegrey")
        self.assertTrue(lay["fullBleed"])
        self.assertEqual(lay["camera"], "dynamic_tracking_5shot")
        self.assertEqual(lay["zoom"], "slim_v2370")
        self.assertEqual(lay["titlePx"], ca.TITLE_PX)
        self.assertEqual(lay["titleStyle"], "two_tone_navy_orange")
        self.assertEqual(lay["titleTracking"], ca.TITLE_TRACK)
        self.assertEqual(lay["hud"], "glass_top_left_right")
        self.assertEqual(lay["hudSize"], [ca.HUD_BADGE_W, ca.HUD_BADGE_H])
        self.assertEqual(lay["hudBox"], list(ca.HUD_BOX))
        self.assertEqual(lay["subtitlePx"], ca.SUB_SIZE)
        self.assertTrue(lay["subtitleHighlight"])
        self.assertEqual(lay["subtitleSafeBottom"], ca.SUB_BOTTOM)
        self.assertEqual(lay["calloutMinGap"], ca.HUD_MIN_GAP)
        self.assertEqual(lay["callout1Right"], ca.CALL_OUT_1_RIGHT)
        self.assertEqual(lay["callout1Y"], ca.CALL_OUT_1[1])
        self.assertIn("Pretendard", lay["fonts"])
        self.assertEqual(lay["crf"], "14")
        self.assertIn("0.55", lay["sharpen"])
        self.assertEqual(rep["paidWon"], 0)
        self.assertEqual(rep["paidApiCalls"], 0)
        md = ca.report_markdown(rep)
        self.assertIn("풀블리드", md)
        self.assertIn("52px", md)
        self.assertIn("38px", md)
        self.assertIn("CRF 14", md)
        self.assertIn("1440×2560", md)
        self.assertIn("밝은 건축·공학 단면도", md)
        self.assertIn("Pretendard", md)
        self.assertIn("핵심어 골드", md)

    def test_version_is_2371_everywhere(self):
        # v2.3.72 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 71))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("밝은", "E5EAF2", "FFF9EC", "2B3B55", "24324A", "A0AEC0", "10B981", "EF4444",
                     "Pretendard", "ExtraBold", "치수", "2톤", "하이라이트", "tracking",
                     "CRF 14", "0.55", "1440×2560", "audio_fix"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.71 자세히", readme)
        self.assertIn("## v2.3.70 자세히", readme)
        self.assertIn("## v2.3.69 자세히", readme)

    def test_release_zip_exists_matches_sha256_and_has_fonts(self):
        v = json.loads(_read("version.json"))
        cur = version_mod.VERSION
        zp = os.path.join(ROOT, "history-maker-%s.zip" % cur)
        self.assertTrue(os.path.isfile(zp), os.path.basename(zp) + " 이 저장소 루트에 없습니다")
        h = hashlib.sha256()
        with open(zp, "rb") as f:
            for chunk in iter(lambda: f.read(262144), b""):
                h.update(chunk)
        self.assertEqual(h.hexdigest(), v["sha256"])
        self.assertEqual(os.path.getsize(zp), int(v["size"]))
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
            self.assertIn("히스토리메이커/engine/cutaway_anim.py", names)
            self.assertIn("히스토리메이커/engine/version.py", names)
            self.assertIn("히스토리메이커/tests/test_v2371.py", names)
            self.assertIn("히스토리메이커/assets/fonts/Pretendard-Bold.otf", names)
            self.assertIn("히스토리메이커/assets/fonts/Pretendard-ExtraBold.otf", names)
            self.assertIn("히스토리메이커/assets/fonts/OFL.txt", names)
            ver_src = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % cur, ver_src)
            ca_src = z.read("히스토리메이커/engine/cutaway_anim.py").decode("utf-8")
            self.assertIn("SHAFT_C = (229, 234, 242)", ca_src)
            self.assertIn("CAB_IN = (255, 249, 236)", ca_src)
            self.assertIn("Pretendard-ExtraBold.otf", ca_src)
            self.assertIn("def draw_text_runs(", ca_src)
            self.assertIn("unsharp=3:3:0.55:3:3:0.0", ca_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % cur, " ".join(names))

    def test_previous_features_intact(self):
        self.assertIn("cutaway_shorts", rc.KINDS)
        src = _read("서버.py")
        self.assertIn("def _remote_cutaway_shorts_task(cmd):", src)
        self.assertIn("v2.3.71", src[src.index("def _remote_cutaway_shorts_task(cmd):"):][:1400])  # v2.3.77 머리글 한 줄 추가 · v2.3.80 머리글 한 줄 추가로 800→1000 · v2.3.90 1000→1200 · v2.3.93 1200→1400
        mod = _read("engine/cutaway_anim.py")
        for fn in ("def register_scene(", "def build_timeline(", "def mix_voice_sfx(",
                   "def render_video(", "def make_contact_sheet(", "def run(",
                   "def with_ai_disclosure(", "def camera_pose(", "def draw_person(",
                   "def draw_glass_hud(", "def draw_subs(", "def draw_top_title(",
                   "def person_state(", "def draw_world_tag(", "def _elev_bg(",
                   "def font_display(", "def _bundle_font(", "def draw_text_runs("):
            self.assertIn(fn, mod)
        self.assertNotIn("typecast_tts", mod)
        self.assertNotIn("import typecast", mod)
        self.assertNotIn("elevenlabs", mod.lower())
        self.assertIn("free_only=True", mod)


if __name__ == "__main__":
    unittest.main()
