# -*- coding: utf-8 -*-
"""v2.3.70 — 🎬 시원한 구도 리파인 (카메라 줌 한 단계 완화 · HUD 262×116 · 자막 38px · 타이틀 52px · 콜아웃 겹침 해소).

    python -m unittest tests.test_v2370 -v

성재님이 v2.3.69 6컷 시트를 보고 "화면좀줄이자" → ③ 둘 다 조금씩 줄여서 시원하게 맞추기.

검증 핵심
· 카메라 줌 한 단계씩 완화 — ① 15F 미디엄 z 1.05→1.16 · ② 절단 줌인 z≈1.48 · ③ 자유낙하 추적 z≈1.18
  · ④ 4F 쐐기 브레이크 z≈1.42 → 반동 후 1.35 · ⑤ 안전 정지 z≈1.45 → 풀백 z≈1.14.
  풀블리드 9:16(베이지 여백 0%) · 월드 경계 클램프 · 연속성 유지.
· 상단 타이틀 52px · 유리 HUD 262×116(폰트 비례 축소) · 상단 여백 정리.
· 하단 자막 캡슐 38px · 패딩·높이 슬림(2줄 122px) · SUB_BOTTOM(안전 영역) 유지 · 글자 잘림 0.
· 콜아웃 '8가닥 와이어' · '쐐기 브레이크 작동' 이 HUD 아래끝과 최소 HUD_MIN_GAP 이상 수직 간격(겹침 0).
· 월드 캔버스 여백 PAD = M×SS — 월드 −120..2040 이 캔버스 전체와 정확히 일치 · 풀백 컷이 자막 위에서 깔끔히 선다.
· 품질 기준 유지 — draw_person 리뉴얼 · 고대비 · 1440×2560 · CRF 14 · unsharp 3:3:0.55 · tune animation · bt709 · AI 표시 · 0원.
· 버전 2.3.70 · zip sha256 · README · 이전 기능 그대로.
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
from engine import util                   # noqa: E402
from engine import version as version_mod  # noqa: E402

OUT_SCALE = ca.CUTAWAY_OUT_W / float(ca.W)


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


# ================================================================ ① 카메라 줌 한 단계 완화
class ZoomSlimTest(unittest.TestCase):
    # v2.3.69 (이전) 기준값 — 각 샷의 줌이 한 단계씩 내려갔는지 확인용
    OLD = {"board_a": 1.18, "board_b": 1.32, "snap": 1.78, "fall": 1.36,
           "brake": 1.70, "brake_after": 1.60, "safe": 1.74, "pullback": 1.345}

    def test_five_shot_zoom_profile_slimmed(self):
        z = lambda t: ca.camera_pose(t)[2]
        self.assertAlmostEqual(z(0.0), 1.05, delta=0.01)          # ① 15F 미디엄 시작
        self.assertAlmostEqual(z(2.0), 1.16, delta=0.015)         # ① 15F 미디엄 끝
        self.assertAlmostEqual(z(3.3), 1.48, delta=0.02)          # ② 절단 부위 줌인
        self.assertAlmostEqual(z(5.0), 1.18, delta=0.03)          # ③ 자유낙하 추적
        self.assertAlmostEqual(z(6.45), 1.42, delta=0.03)         # ④ 4F 쐐기 브레이크 줌인
        self.assertTrue(1.30 <= z(8.0) <= 1.40, z(8.0))           # ④ 반동 후 ~1.35
        self.assertAlmostEqual(z(8.78), 1.45, delta=0.02)         # ⑤ 안전 정지 클로즈업
        self.assertAlmostEqual(z(11.6), 1.14, delta=0.02)         # ⑤ 안정 풀백

    def test_every_shot_is_wider_than_v2369(self):
        z = lambda t: ca.camera_pose(t)[2]
        pairs = [(z(0.0), self.OLD["board_a"]), (z(2.0), self.OLD["board_b"]),
                 (z(3.3), self.OLD["snap"]), (z(5.0), self.OLD["fall"]),
                 (z(6.45), self.OLD["brake"]), (z(8.0), self.OLD["brake_after"]),
                 (z(8.78), self.OLD["safe"]), (z(11.6), self.OLD["pullback"])]
        for new, old in pairs:
            self.assertLess(new, old - 0.03, (new, old))          # 한 단계씩 완화
            self.assertLess(new - old, 0.0)
        # 5샷 구조(줌인·추적·줌인·클로즈업·풀백)는 그대로 살아 있다
        self.assertGreater(z(3.3), z(2.0) + 0.2)
        self.assertLess(z(5.0), z(3.3) - 0.2)
        self.assertGreater(z(6.45), z(5.0) + 0.15)
        self.assertGreater(z(8.78), z(8.0) + 0.05)
        self.assertLess(z(11.6), z(8.78) - 0.2)

    def test_view_stays_inside_world_and_continuous(self):
        prev = None
        max_top, max_z = 0.0, 0.0
        for k in range(0, 1201):
            t = 12.0 * k / 1200.0
            cx, cy, z, vt, vl = _view(t)
            vw, vh = ca.W / z, ca.H / z
            self.assertGreaterEqual(vl, -1e-6)
            self.assertLessEqual(vl + vw, ca.W + 1e-6)
            self.assertGreaterEqual(vt, ca.WORLD_Y0 - 1e-6)
            self.assertLessEqual(vt + vh, ca.WORLD_Y1 + 1e-6)
            self.assertGreaterEqual(z, 1.0)
            if prev is not None:
                max_top = max(max_top, abs(vt - prev[0]))
                max_z = max(max_z, abs(z - prev[1]))
            prev = (vt, z)
        self.assertLess(max_top, 30.0)          # 0.01초에 30px 넘게 튀지 않는다(충격 반동 포함)
        self.assertLess(max_z, 0.06)

    def test_camera_follows_cab_down_during_free_fall(self):
        cen = []
        for tn in (4.6, 5.2, 5.8, 6.15):
            cx, cy, z, vt, vl = _view(tn)
            cab_y = ca.yfloor(ca.cab_floor(tn)) - ca.CAB_H * 0.5
            screen_y = (cab_y - vt) * z
            self.assertGreaterEqual(screen_y, 470.0, (tn, screen_y))     # HUD 아래
            self.assertLessEqual(screen_y, 1160.0, (tn, screen_y))       # 자막 위
            cen.append(cy)
        self.assertTrue(cen[0] < cen[1] < cen[2], cen)

    def test_camera_shake_impact_recoil_kept(self):
        amp = lambda t: (lambda d: (d[0] ** 2 + d[1] ** 2) ** 0.5)(ca.camera_shake(t))
        idle = max(amp(0.5 + 0.01 * i) for i in range(100))
        self.assertLess(idle, 2.0)
        self.assertGreater(amp(ca.T_CLAMP + 0.02), 6.0)


# ================================================================ ②③ 상단 타이틀·유리 HUD·자막 슬림
class SlimOverlayTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_hud_box_is_slim(self):
        self.assertTrue(250.0 <= ca.HUD_BADGE_W <= 270.0, ca.HUD_BADGE_W)
        self.assertTrue(110.0 <= ca.HUD_BADGE_H <= 118.0, ca.HUD_BADGE_H)
        self.assertEqual(ca.HUD_BOX, (ca.HUD_LEFT_X, ca.HUD_BADGE_Y, ca.W - ca.HUD_LEFT_X,
                                      ca.HUD_BADGE_Y + ca.HUD_BADGE_H))
        x0, y0, x1, y1 = ca.HUD_BOX
        self.assertGreaterEqual(x0, 20.0)
        self.assertLessEqual(x1, ca.W - 20.0)
        self.assertGreaterEqual(y0, 240.0)
        self.assertLessEqual(y1, 470.0)
        self.assertAlmostEqual(ca.HUD_RIGHT_X, ca.W - ca.HUD_LEFT_X - ca.HUD_BADGE_W, places=3)
        self.assertGreater(ca.HUD_RIGHT_X, ca.HUD_LEFT_X + ca.HUD_BADGE_W + 200.0)   # 좌우 배지 사이 여유
        # v2.3.69(330×150)보다 가로·세로 모두 줄었다
        self.assertLess(ca.HUD_BADGE_W, 330.0 - 40.0)
        self.assertLess(ca.HUD_BADGE_H, 150.0 - 20.0)

    def test_title_size_is_slim(self):
        self.assertTrue(50 <= ca.TITLE_PX <= 52, ca.TITLE_PX)
        self.assertLess(ca.TOP_TITLE_Y, 230.0)                 # 상단 여백 정리(위로)
        self.assertGreater(ca.HUD_BADGE_Y, ca.TOP_TITLE_Y + ca.TITLE_PX * 0.5)
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        y = ca.TOP_TITLE_Y
        band = lum[int((y - 40) * OUT_SCALE):int((y + 30) * OUT_SCALE), :]
        # v2.3.71 — 밝은 배경 위 다크네이비 2톤 타이틀(짙은 글씨 + 오렌지 키워드)
        self.assertLess(float(band.min()), 60.0)
        self.assertGreater(float((band < 80).mean()), 0.04)
        top = lum[:int(100 * OUT_SCALE), :]
        self.assertGreater(float(top.mean()), 200.0)             # 밝은 쿨화이트 베일 위 → 고대비

    def test_hud_render_is_dark_glass_with_bright_text(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        x0, y0, x1, y1 = ca.HUD_BOX
        left = lum[int((y0 + 4) * OUT_SCALE):int((y1 - 4) * OUT_SCALE),
                   int((x0 + 6) * OUT_SCALE):int((x0 + ca.HUD_BADGE_W - 6) * OUT_SCALE)]
        self.assertLess(float(left.mean()), 90.0)              # 예전 흰 사이드 박스 아님
        self.assertGreater(float(left.max()), 200.0)           # 밝은 글씨(0.0 · 속도)
        self.assertGreater(float((left > 195).mean()), 0.012)
        right = lum[int((y0 + 4) * OUT_SCALE):int((y1 - 4) * OUT_SCALE),
                    int((ca.HUD_RIGHT_X + 6) * OUT_SCALE):int((ca.HUD_RIGHT_X + ca.HUD_BADGE_W - 6) * OUT_SCALE)]
        self.assertLess(float(right.mean()), 90.0)
        self.assertGreater(float(right.max()), 200.0)          # 15F · 상태 문구

    def test_hud_status_colors_change_by_beat(self):
        self.assertIn("정상", ca.status_info(1.0)[0])
        self.assertIn("진동", ca.status_info(3.0)[0])
        self.assertIn("절단", ca.status_info(5.0)[0])
        self.assertIn("제동", ca.status_info(7.0)[0])
        self.assertIn("안전", ca.status_info(9.0)[0])
        im = ca.render_frame(self.sc, self.bg, 5.2, self.tl)
        hud = np.asarray(im, dtype=np.int16)[int((ca.HUD_BADGE_Y + 4) * OUT_SCALE):int((ca.HUD_BADGE_Y + ca.HUD_BADGE_H - 4) * OUT_SCALE),
                                              int(ca.HUD_RIGHT_X * OUT_SCALE):int((ca.HUD_RIGHT_X + ca.HUD_BADGE_W) * OUT_SCALE)]
        self.assertGreater(int(((hud[:, :, 0] > 200) & (hud[:, :, 1] < 125) & (hud[:, :, 2] < 115)).sum()), 200)
        im = ca.render_frame(self.sc, self.bg, 9.2, self.tl)
        hud = np.asarray(im, dtype=np.int16)[int((ca.HUD_BADGE_Y + 4) * OUT_SCALE):int((ca.HUD_BADGE_Y + ca.HUD_BADGE_H - 4) * OUT_SCALE),
                                              int(ca.HUD_RIGHT_X * OUT_SCALE):int((ca.HUD_RIGHT_X + ca.HUD_BADGE_W) * OUT_SCALE)]
        self.assertGreater(int(((hud[:, :, 1] > 190) & (hud[:, :, 0] < 170)).sum()), 200)

    def test_subtitle_size_and_capsule_are_slim(self):
        self.assertTrue(36 <= ca.SUB_SIZE <= 38, ca.SUB_SIZE)
        self.assertLess(ca.SUB_MIN_SIZE, 32)
        self.assertLess(ca.SUB_PAD_X, 96.0)
        self.assertLess(ca.SUB_PAD_Y, 42.0)
        lh = int(round(ca.SUB_SIZE * ca.SUB_LINE_H))
        ph_two = lh * 2 + ca.SUB_PAD_Y
        self.assertLessEqual(ph_two, 130)                      # 2줄 캡슐이 슬림(162 → 122)
        self.assertGreaterEqual(ph_two, 100)
        # 비트 자막은 모두 38px 그대로 — 축소·말줄임 없이 안전 영역 안에 들어온다
        for b in self.sc["beats"]:
            lines, sz = ca.fit_subtitle_lines(b["sub"], max_panel=ca.SUB_MAX_PANEL - 6.0)
            self.assertEqual(sz, ca.SUB_SIZE, (b["id"], lines, sz))
            self.assertEqual(lines, b["sub"])                  # 글자 잘림 0
            w = max(ca._measure_lines(lines, sz))
            self.assertLessEqual(w + ca.SUB_PAD_X, ca.SUB_MAX_PANEL)
            m = ca.subtitle_metrics(b["sub"])
            self.assertTrue(m["fits"])
            self.assertGreaterEqual(m["left"], 80.0)           # 좌우 여백 넉넉(≥80)
            self.assertLessEqual(m["right"], ca.W - 80.0)
        # v2.3.77 — 유튜브 쇼츠 하단 UI(화면 위 65%부터) 위: SUB_BOTTOM 1528 → 1190(62%)
        self.assertLessEqual(ca.SUB_BOTTOM, ca.H * 0.62 + 1.0)
        self.assertGreaterEqual(ca.SUB_BOTTOM, ca.H * 0.50)

    def test_subtitle_render_is_slim_capsule_no_clipping(self):
        sc_nosub = dict(self.sc)
        sc_nosub["beats"] = [dict(b, sub=[]) for b in self.sc["beats"]]
        im = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        im2 = ca.render_frame(sc_nosub, self.bg, 2.8, self.tl)
        diff = ImageChops.difference(im, im2).convert("L").point(lambda v: 255 if v > 8 else 0)
        bb = diff.getbbox()
        self.assertIsNotNone(bb)
        x0, y0, x1, y1 = [v / OUT_SCALE for v in bb]
        self.assertGreaterEqual(x0, 60.0)
        self.assertLessEqual(x1, ca.W - 60.0)
        self.assertGreaterEqual(y0, ca.SUB_BOTTOM - 150.0)
        self.assertLessEqual(y1, ca.SUB_BOTTOM + 8.0)
        self.assertLessEqual(y1, ca.H * 0.62 + 8.0)
        self.assertLessEqual(y1 - y0, 132.0)                   # 캡슐(그림자 포함) 높이 슬림
        patch = _luma(im)[bb[1]:bb[3], bb[0]:bb[2]]
        self.assertLess(float(patch.min()), 30.0)              # 어두운 유리 캡슐
        self.assertGreater(float(patch.max()), 235.0)          # 밝고 굵은 흰 글씨
        self.assertGreater(float(np.percentile(patch, 98) - np.percentile(patch, 2)), 170.0)

    def test_long_subtitle_truncates_instead_of_clipping(self):
        lines, sz = ca.fit_subtitle_lines(["가" * 120], max_panel=ca.SUB_MAX_PANEL - 6.0)
        self.assertEqual(sz, ca.SUB_MIN_SIZE)
        self.assertTrue(lines[0].endswith("…"))
        w = ca._measure_lines(lines, sz)[0]
        self.assertLessEqual(w + ca.SUB_PAD_X, ca.SUB_MAX_PANEL)
        m = ca.subtitle_metrics(lines)
        self.assertTrue(m["fits"])
        self.assertGreaterEqual(m["left"], 0.0)
        self.assertLessEqual(m["right"], float(ca.W))


# ================================================================ ④ 콜아웃–HUD 겹침 해소
class CalloutClearanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_callout_boxes_stay_well_below_hud_every_frame(self):
        hud_bottom = ca.HUD_BOX[3]
        subs = [(ca.CALL_OUT_1, ca.CALL_OUT_WINDOWS[0]), (ca.CALL_OUT_2, ca.CALL_OUT_WINDOWS[1])]
        for (wx, wy), (t0, t1) in subs:
            t = t0 + 0.001
            while t <= t1:
                cx, cy, z, vt, vl = _view(t)
                box_top = (wy - 3.0 - vt) * z              # draw_world_tag 외곽(3px) 포함
                box_bot = (wy + ca.CALL_OUT_H + 3.0 - vt) * z
                self.assertGreaterEqual(box_top - hud_bottom, ca.HUD_MIN_GAP, (t, box_top))
                self.assertLess(box_bot, ca.SUB_BOTTOM - 150.0, (t, box_bot))
                self.assertGreater(box_top, 0.0)
                t += 0.05

    def test_rendered_callout_pixels_do_not_touch_hud(self):
        orig = ca.draw_world_tag

        def _nop(*a, **k):
            return None

        try:
            for t, min_gap in ((1.0, 40.0), (1.8, 40.0), (7.4, 150.0)):
                a = ca.render_frame(self.sc, self.bg, t, self.tl)
                ca.draw_world_tag = _nop
                b = ca.render_frame(self.sc, self.bg, t, self.tl)
                ca.draw_world_tag = orig
                d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 10 else 0)
                bb = d.getbbox()
                self.assertIsNotNone(bb, t)                # 태그가 실제로 그려졌다
                top = bb[1] / OUT_SCALE
                self.assertGreaterEqual(top - ca.HUD_BOX[3], min_gap, (t, top))
        finally:
            ca.draw_world_tag = orig


# ================================================================ ⑤ 월드 캔버스 · 풀백 컷
class WorldCanvasTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_canvas_matches_world_bounds(self):
        self.assertEqual(ca.PAD, ca.M * ca.SS)
        self.assertEqual((ca.CW, ca.CH), (ca.W * ca.SS + 2 * ca.PAD, ca.H * ca.SS + 2 * ca.PAD))
        self.assertEqual(self.bg.size, (ca.CW, ca.CH))
        d = ca.Dr(self.bg.copy())
        self.assertEqual(d.P(0.0, ca.WORLD_Y0), (float(ca.PAD), 0.0))
        self.assertEqual(d.P(0.0, ca.WORLD_Y1), (float(ca.PAD), float(ca.CH)))
        self.assertEqual(d.P(ca.W, 0.0)[0], float(ca.CW - ca.PAD))

    def test_full_bleed_without_beige_margin_kept(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        ring = np.concatenate([rgb[:30, :].reshape(-1, 3), rgb[-30:, :].reshape(-1, 3),
                               rgb[:, :30].reshape(-1, 3), rgb[:, -30:].reshape(-1, 3)])
        beige = ((np.abs(ring[:, 0] - 245) < 6) & (np.abs(ring[:, 1] - 237) < 6)
                 & (np.abs(ring[:, 2] - 222) < 6))
        self.assertEqual(float(beige.mean()), 0.0)                # 옛 베이지 종이 없음
        # v2.3.71 — 밝은 단면도 배경이 가장자리까지 꽉 찼다
        self.assertGreater(float(ring.mean(axis=1).mean()), 150.0)
        # 아래 가장자리(피트)도 베이지 없음
        foot = rgb[-60:, :].reshape(-1, 3)
        beige2 = ((np.abs(foot[:, 0] - 245) < 6) & (np.abs(foot[:, 1] - 237) < 6)
                  & (np.abs(foot[:, 2] - 222) < 6))
        self.assertEqual(float(beige2.mean()), 0.0)

    def test_pullback_frame_is_wide_and_clean(self):
        # ⑤ 풀백(11.6초): 캔버스 바닥에 먼저 걸리지 않고 월드 아래끝(2040)까지 내려와 넓게 보인다
        cx, cy, z, vt, vl = _view(11.6)
        vw, vh = ca.W / z, ca.H / z
        self.assertAlmostEqual(vt + vh, ca.WORLD_Y1, delta=1.0)          # 아래끝 = 월드 바닥
        self.assertGreaterEqual(vh, 1600.0)                              # 넓게(월드 1600px 이상)
        self.assertGreaterEqual(vt, ca.BEAM_Y1 - 1.0)                    # 기계실 경고 빔은 화면 위로 빠진다
        im = ca.render_frame(self.sc, self.bg, 11.6, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        top = rgb[:int(80 * OUT_SCALE), :]
        yel = ((top[:, :, 0] > 150) & (top[:, :, 1] > 110) & (top[:, :, 2] < 90))
        self.assertLess(float(yel.mean()), 0.002)                        # 위쪽에 경고 줄무늬 없음
        # v2.3.71 — 밝은 배경 위 카 내부(크림 #FFF9EC)의 아래끝이 자막 캡슐 위에 깔끔히 서 있다
        rgbp = np.asarray(im, dtype=np.int16)
        col = rgbp[:, int(700 * OUT_SCALE):int(760 * OUT_SCALE), :]
        cream = ((col[:, :, 0] > 244) & (col[:, :, 1] > 236)
                 & ((col[:, :, 0] - col[:, :, 2]) > 8)).mean(axis=1)
        rows = np.where(cream > 0.5)[0]
        self.assertGreater(rows.max() / OUT_SCALE, 1100.0)
        self.assertLess(rows.max() / OUT_SCALE, 1406.0 - 40.0)
        # 자막 캡슐은 카 바닥을 가리지 않는다
        sc_nosub = dict(self.sc)
        sc_nosub["beats"] = [dict(b, sub=[]) for b in self.sc["beats"]]
        im2 = ca.render_frame(sc_nosub, self.bg, 11.6, self.tl)
        d = ImageChops.difference(im, im2).convert("L").point(lambda v: 255 if v > 8 else 0)
        bb = d.getbbox()
        # v2.3.77 — 캡슐이 위로 올라와 카 아래끝(1366)을 스치지만, 유튜브 쇼츠 UI 안전선(62%) 위에서 끝난다
        self.assertGreaterEqual(bb[1] / OUT_SCALE, ca.SUB_BOTTOM - 150.0)
        self.assertLessEqual(bb[3] / OUT_SCALE, ca.SUB_BOTTOM + 8.0)
        self.assertLessEqual(bb[3] / OUT_SCALE, ca.H * 0.62 + 10.0)

    def test_person_and_contrast_kept(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        self.assertGreater(float(np.percentile(lum, 99)), 225.0)
        self.assertLess(float(np.percentile(lum, 5)), 45.0)
        self.assertGreater(float(np.percentile(lum, 95) - np.percentile(lum, 5)), 180.0)
        rgb = np.asarray(im, dtype=np.int16)
        # 카 내부 영역에서 사람 색(재킷·바지·피부·머리·외곽선)이 실제로 찍혀 있다
        box = rgb[int(620 * OUT_SCALE):int(900 * OUT_SCALE),
                  int(430 * OUT_SCALE):int(640 * OUT_SCALE)].reshape(-1, 3)

        def count(c, tol=8):
            c = np.array(c)
            return int((np.abs(box - c).max(axis=1) <= tol).sum())

        self.assertGreater(count(ca.JACKET), 400)
        self.assertGreater(count(ca.PANTS), 400)
        self.assertGreater(count(ca.SKIN), 250)
        self.assertGreater(count(ca.HAIR), 250)


# ================================================================ ⑥ 품질 기준 · 보고서 · 버전
class QualityAndReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca2370_")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_quality_constants_unchanged(self):
        self.assertEqual(ca.CRF, "14")
        self.assertEqual(ca.PRESET, "slow")
        self.assertEqual(ca.TUNE, "animation")
        self.assertEqual(ca.X264_LEVEL, "5.1")
        self.assertEqual(ca.UNSHARP, "unsharp=3:3:0.55:3:3:0.0")
        self.assertIs(ca.GRAIN, False)
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))
        self.assertEqual(ca.SS, 3)
        sc = ca.get_scene("elevator_safety_drop")
        self.assertIn(ca.AI_DISCLOSURE, sc["default_description"])
        self.assertIn("AI 합성 음성", ca.AI_DISCLOSURE)
        self.assertEqual(ca.with_ai_disclosure("설명"), "설명\n\n" + ca.AI_DISCLOSURE)
        src = _read("engine/cutaway_anim.py")
        self.assertIn('"unsharp=3:3:0.55:3:3:0.0"', src)
        self.assertIn("def draw_person(", src)
        self.assertIn("def person_state(", src)
        self.assertIn("free_only=True", src)          # 0원 무료 Gemini TTS 풀만
        self.assertNotIn("paidGeminiKey", src)
        self.assertNotIn("typecast_tts", src)

    def test_run_report_has_v2370_layout(self):
        def fake_synth(text, out, voice):
            return _write_tone_wav(out, 0.3)

        cmd = {"id": "test-cutaway-2370-report", "kind": "cutaway_shorts", "approved": True,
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
        self.assertTrue(lay["subtitleHighlight"])
        self.assertEqual(lay["titleStyle"], "two_tone_navy_orange")
        self.assertTrue(lay["fullBleed"])
        self.assertEqual(lay["camera"], "dynamic_tracking_5shot")
        self.assertEqual(lay["zoom"], "slim_v2370")
        self.assertEqual(lay["titlePx"], ca.TITLE_PX)
        self.assertEqual(lay["hud"], "glass_top_left_right")
        self.assertEqual(lay["hudSize"], [ca.HUD_BADGE_W, ca.HUD_BADGE_H])
        self.assertEqual(lay["hudBox"], list(ca.HUD_BOX))
        self.assertEqual(lay["subtitlePx"], ca.SUB_SIZE)
        self.assertEqual(lay["subtitleSafeBottom"], ca.SUB_BOTTOM)
        self.assertEqual(lay["calloutMinGap"], ca.HUD_MIN_GAP)
        self.assertEqual(lay["crf"], "14")
        self.assertIn("0.55", lay["sharpen"])
        self.assertEqual(rep["paidWon"], 0)
        self.assertEqual(rep["paidApiCalls"], 0)
        md = ca.report_markdown(rep)
        self.assertIn("풀블리드", md)
        self.assertIn("슬림", md)
        self.assertIn("52px", md)
        self.assertIn("38px", md)
        self.assertIn("CRF 14", md)
        self.assertIn("1440×2560", md)


class VersionTest(unittest.TestCase):
    def test_version_is_2370_everywhere(self):
        # v2.3.71 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 70))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("262×116", "52px", "38px", "CRF 14", "0.55", "1440×2560", "audio_fix"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
        self.assertIn("## v2.3.70 자세히", readme)
        self.assertIn("## v2.3.69 자세히", readme)
        self.assertIn("## v2.3.68 자세히", readme)

    def test_release_zip_exists_matches_sha256_and_has_module(self):
        v = json.loads(_read("version.json"))
        zp = os.path.join(ROOT, "history-maker-%s.zip" % version_mod.VERSION)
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
            self.assertIn("히스토리메이커/tests/test_v2370.py", names)
            ver_src = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % version_mod.VERSION, ver_src)
            ca_src = z.read("히스토리메이커/engine/cutaway_anim.py").decode("utf-8")
            self.assertIn("PAD = M * SS", ca_src)
            self.assertIn("TITLE_PX = 52", ca_src)
            self.assertIn("unsharp=3:3:0.55:3:3:0.0", ca_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))
            self.assertNotIn("history-maker-%s.zip" % version_mod.VERSION, " ".join(names))

    def test_previous_features_intact(self):
        self.assertIn("cutaway_shorts", rc.KINDS)
        src = _read("서버.py")
        self.assertIn("def _remote_cutaway_shorts_task(cmd):", src)
        self.assertIn("v" + version_mod.VERSION, src[src.index("def _remote_cutaway_shorts_task(cmd):"):][:400])
        mod = _read("engine/cutaway_anim.py")
        for fn in ("def register_scene(", "def build_timeline(", "def mix_voice_sfx(",
                   "def render_video(", "def make_contact_sheet(", "def run(",
                   "def with_ai_disclosure(", "def camera_pose(", "def draw_person(",
                   "def draw_glass_hud(", "def draw_subs(", "def draw_top_title(",
                   "def person_state(", "def draw_world_tag("):
            self.assertIn(fn, mod)
        self.assertNotIn("typecast_tts", mod)
        self.assertNotIn("import typecast", mod)
        self.assertNotIn("elevenlabs", mod.lower())
        self.assertIn("free_only=True", mod)


if __name__ == "__main__":
    unittest.main()
