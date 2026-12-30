# -*- coding: utf-8 -*-
"""v2.3.69 — 🎬 풀블리드·추적카메라·쇼츠 오버레이·자연스러운 사람·더 분명하게 (CRF 14 · unsharp 0.55).

    python -m unittest tests.test_v2369 -v

성재님 지적 (v2.3.68 6컷 시트): "화면을 가득채울수없나?" · "누가찍은걸 다시 재생한느낌"
· "사람이 이상해" · "더 분명하게" → ② 엘리베이터도 풀스크린(v2.3.69)으로 한 번 더 굽기 (추가 0원)

검증 핵심
· 풀블리드 9:16 — 베이지 여백 0 · 승강로 단면(벽·레일·층수 눈금·균형추·기계실·피트)이 화면을 가득 채움.
· 동적 추적 카메라 — 비트 타임라인 5샷(미디엄 → 절단 줌인 → 자유낙하 추적 → 제동 줌인 → 안전 클로즈업/풀백),
  이어진 카메라(끊김 없는 view-top 이동) · 월드 범위 제한.
· 쇼츠 네이티브 오버레이 — 상단 굵은 타이틀 · 좌/우 상단 다크네이비 반투명 유리 HUD(속도·층·상태)
  · 하단 안전 영역(SUB_BOTTOM=1528) 반투명 캡슐 자막(글자 잘림 0 · 우측 버튼 열 회피).
· 자연스러운 사람 — 둥근 어깨 · 자연 비율 머리/헤어 · 얇아지는 팔/다리 · 재킷+바지 2톤 · 피부/머리.
  포즈: 편안히 서기 → 양팔 균형(놀람, T-포즈 금지) → 무릎 굽힌 낙하 → 깊은 스쿼트 충격(손잡이 잡기) → 일어서기.
· 더 분명하게 — 어두운 승강로 vs 밝은 카/불꽃/초록등/노란 경고 고대비 · 굵은 윤곽/하이라이트 ·
  CRF 14 · unsharp 3:3:0.55 · 1440×2560 · tune animation · bt709.
· 버전 2.3.69 — version.py / version.json / zip sha256 / README · 이전 기능 그대로 · 추가 비용 0원.
"""
import hashlib
import json
import os
import shutil
import subprocess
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

FFMPEG, FFPROBE = util.find_ffmpeg(lambda *_: None)
OUT_SCALE = ca.CUTAWAY_OUT_W / float(ca.W)


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _probe(path):
    p = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                        "stream=codec_type,codec_name,profile,level,width,height,pix_fmt,"
                        "color_space,r_frame_rate,sample_rate,channels,bit_rate:"
                        "format=duration,size,bit_rate",
                        "-of", "json", path], capture_output=True, text=True)
    return json.loads(p.stdout or "{}")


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


def _luma(im):
    return np.asarray(im.convert("L"), dtype=np.float32)


# ================================================================ ① 풀블리드 9:16 (베이지 여백 0)
class FullBleedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_full_bleed_geometry_constants(self):
        # 좌표계·출력 해상도는 그대로 — 2K 1440×2560 (9:16), 좌표계 1080×1920
        self.assertEqual((ca.W, ca.H), (1080, 1920))
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))
        self.assertGreaterEqual(ca.M, 120)                                  # 블리드 여백 ≥120
        self.assertEqual(ca.WORLD_Y0, -float(ca.M))
        self.assertEqual(ca.WORLD_Y1, float(ca.H + ca.M))
        # 승강로 안쪽이 화면 폭의 85% 이상
        self.assertLessEqual(ca.IX0, 80.0)
        self.assertGreaterEqual(ca.IX1, 1000.0)
        self.assertGreaterEqual((ca.IX1 - ca.IX0) / ca.W, 0.85)
        # 레일·카·균형추가 승강로 안쪽에 있고 화면 밖으로 나가지 않는다
        for x in (ca.RAIL_L[0], ca.RAIL_L[1], ca.RAIL_R[0], ca.RAIL_R[1], ca.CW_X0, ca.CW_X1):
            self.assertGreater(x, ca.IX0)
            self.assertLess(x, ca.IX1)
        self.assertGreater(ca.CAB_X0, ca.RAIL_L[1])
        self.assertLess(ca.CAB_X1, ca.RAIL_R[0])
        self.assertGreater(ca.FLOOR1, ca.Y15)
        self.assertLessEqual(ca.FLOOR1, float(ca.H))

    def test_frame_is_full_bleed_without_beige_margin(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        ring = np.concatenate([rgb[:30, :].reshape(-1, 3), rgb[-30:, :].reshape(-1, 3),
                               rgb[:, :30].reshape(-1, 3), rgb[:, -30:].reshape(-1, 3)])
        # 예전 베이지 종이(245,237,222) 가장자리 0 (v2.3.71 밝은 배경은 종이 베이지가 아닌 쿨화이트/블루그레이)
        beige = ((np.abs(ring[:, 0] - 245) < 6) & (np.abs(ring[:, 1] - 237) < 6)
                 & (np.abs(ring[:, 2] - 222) < 6))
        self.assertEqual(float(beige.mean()), 0.0)
        ring_l = ring.mean(axis=1)
        self.assertGreater(float(ring_l.mean()), 150.0)        # v2.3.71 — 가장자리까지 밝은 단면도가 꽉 참
        # 승강로 단면이 화면 90% 이상을 채운다 — 바깥 8% 테두리에 '베이지 여백' 자체가 없다
        bh, bw = int(rgb.shape[0] * 0.08), int(rgb.shape[1] * 0.08)
        band = np.concatenate([rgb[:bh, :].reshape(-1, 3), rgb[-bh:, :].reshape(-1, 3),
                               rgb[:, :bw].reshape(-1, 3), rgb[:, -bw:].reshape(-1, 3)])
        band_beige = ((np.abs(band[:, 0] - 245) < 5) & (np.abs(band[:, 1] - 237) < 5)
                      & (np.abs(band[:, 2] - 222) < 5))
        self.assertLess(float(band_beige.mean()), 0.01)

    def test_background_fills_canvas_with_detailed_dark_shaft(self):
        arr = _luma(self.bg)
        self.assertEqual(self.bg.size, (ca.CW, ca.CH))
        # v2.3.71 — 네 모서리까지 밝은 단면도(쿨화이트·콘크리트) — 밤 네이비가 아니다
        for v in (arr[2, 2], arr[2, -3], arr[-3, 2], arr[-3, -3]):
            self.assertGreater(float(v), 140.0)
        # 배경 전체는 밝은 블루그레이 + 고대비 포인트(층수·경고 줄무늬·건축선)
        bgc = np.asarray(self.bg, dtype=np.int16)
        yellow = ((bgc[:, :, 0] > 225) & (bgc[:, :, 1] > 160) & (bgc[:, :, 2] < 120)).mean()
        self.assertGreater(float(yellow), 0.002)             # 노란 경고 줄무늬(기계실·피트)
        self.assertGreater(float(arr.max()), 230.0)          # 밝은 쿨화이트·하이라이트
        self.assertLess(float(arr.min()), 70.0)              # 짙은 네이비 건축선·외곽선
        self.assertGreater(float(arr.mean()), 170.0)         # 전체적으로 밝은 배경
        beige = ((np.abs(bgc[:, :, 0] - 245) < 5) & (np.abs(bgc[:, :, 1] - 237) < 5)
                 & (np.abs(bgc[:, :, 2] - 222) < 5)).mean()
        self.assertLess(float(beige), 0.01)                  # 베이지 바탕 제거


# ================================================================ ② 동적 추적 카메라
class CameraTest(unittest.TestCase):
    def test_five_shot_zoom_profile(self):
        # v2.3.70 — 줌을 한 단계씩 완화(슬림)했지만 5샷 구조(미디엄→줌인→추적→줌인→클로즈업→풀백)는 그대로다
        z = lambda t: ca.camera_pose(t)[2]
        self.assertTrue(1.00 <= z(1.0) <= 1.25, z(1.0))          # ① 15F 카+기계실 미디엄 샷
        self.assertGreater(z(3.4), 1.40)                          # ② 경고/절단 부위 줌인
        self.assertAlmostEqual(z(5.0), 1.18, delta=0.05)          # ③ 자유낙하 추적(레일·층수 흐름)
        self.assertGreater(z(6.8), 1.34)                          # ④ 비상 제동 쐐기 브레이크 줌인
        self.assertGreater(z(9.0), 1.40)                          # ⑤ 안전 정지 클로즈업
        self.assertLess(z(11.6), 1.20)                            # ⑤ 안정 풀백
        self.assertLess(z(3.4) - z(1.0), 1.0)
        self.assertTrue(1.00 <= z(0.0) <= 1.10)                   # 시작은 조금 더 넓게

    def test_camera_follows_cab_down_during_free_fall(self):
        cen = []
        for tn in (4.6, 5.2, 5.8, 6.15):
            cx, cy, z = ca.camera_pose(tn)
            vh = ca.H / z
            cab_y = ca.yfloor(ca.cab_floor(tn)) - ca.CAB_H * 0.5
            screen_y = (cab_y - (cy - vh / 2.0)) * z            # 카 중심의 화면 세로 위치
            self.assertGreaterEqual(screen_y, 470.0, (tn, screen_y))   # HUD 아래
            self.assertLessEqual(screen_y, 1150.0, (tn, screen_y))     # 자막 위
            cen.append(cy)
        self.assertTrue(cen[0] < cen[1] < cen[2], cen)          # 카메라가 카를 따라 내려간다
        self.assertGreater(cen[3], cen[2] - 1.0)

    def test_camera_view_stays_inside_world(self):
        for k in range(0, 601):
            t = 12.0 * k / 600.0
            cx, cy, z = ca.camera_pose(t)
            vw, vh = ca.W / z, ca.H / z
            self.assertGreaterEqual(cx - vw / 2.0, -1e-6)
            self.assertLessEqual(cx + vw / 2.0, ca.W + 1e-6)
            self.assertGreaterEqual(cy - vh / 2.0, ca.WORLD_Y0 - 1e-6)
            self.assertLessEqual(cy + vh / 2.0, ca.WORLD_Y1 + 1e-6)
            self.assertGreaterEqual(z, 1.0)

    def test_camera_motion_is_continuous(self):
        prev = None
        max_top = 0.0
        max_z = 0.0
        for k in range(0, 1200):
            t = k * 0.01
            cx, cy, z = ca.camera_pose(t)
            top = cy - ca.H / (2.0 * z)
            if prev is not None:
                max_top = max(max_top, abs(top - prev[0]))
                max_z = max(max_z, abs(z - prev[1]))
            prev = (top, z)
        self.assertLess(max_top, 30.0)        # 0.01초에 30px 넘게 튀지 않는다(충격 반동 포함)
        self.assertLess(max_z, 0.06)

    def test_camera_shake_impact_recoil(self):
        def amp(t):
            dx, dy = ca.camera_shake(t)
            return (dx * dx + dy * dy) ** 0.5
        idle = max(amp(0.5 + 0.01 * i) for i in range(100))        # 0.5~1.5초 잔잔한 손떨림
        self.assertLess(idle, 2.0)
        impact = amp(ca.T_CLAMP + 0.02)                            # 쐐기 충격 반동
        self.assertGreater(impact, 6.0)


# ================================================================ ③ 쇼츠 네이티브 오버레이
class OverlayUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_glass_hud_is_compact_top_safe_area_not_white_side_box(self):
        x0, y0, x1, y1 = ca.HUD_BOX
        self.assertGreaterEqual(x0, 20.0)
        self.assertLessEqual(x1, ca.W - 20.0)
        self.assertLessEqual(y1, 470.0)                 # 상단 안전 영역(쇼츠 상단 UI 아래·타이틀 아래)
        self.assertGreaterEqual(y0, 240.0)              # v2.3.70 — 슬림 HUD(262)
        self.assertLess(sum(ca.GLASS), 120)             # 다크 네이비 유리
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        left = lum[int((y0 + 4) * OUT_SCALE):int((y1 - 4) * OUT_SCALE),
                   int((x0 + 6) * OUT_SCALE):int((x0 + ca.HUD_BADGE_W - 6) * OUT_SCALE)]
        self.assertLess(float(left.mean()), 90.0)       # 예전 흰 사이드 박스(≈245)가 아니다
        # 유리 위에 밝은 글씨(속도·층·상태)가 또렷이 있다
        self.assertGreater(float(left.max()), 200.0)
        self.assertGreater(float((left > 195).mean()), 0.015)

    def test_hud_status_colors_change_by_beat(self):
        st, col = ca.status_info(1.0)
        self.assertIn("정상", st)
        st, col = ca.status_info(3.0)
        self.assertIn("진동", st)
        st, col = ca.status_info(5.0)
        self.assertIn("절단", st)
        st, col = ca.status_info(7.0)
        self.assertIn("제동", st)
        st, col = ca.status_info(9.0)
        self.assertIn("안전", st)
        # 실제 프레임: 와이어 절단(5.2초)은 붉은 점, 안전 정지(9.2초)는 초록 점
        im = ca.render_frame(self.sc, self.bg, 5.2, self.tl)
        hud = np.asarray(im, dtype=np.int16)[int(300 * OUT_SCALE):int(440 * OUT_SCALE),
                                              int(720 * OUT_SCALE):int(1040 * OUT_SCALE)]
        self.assertGreater(int(((hud[:, :, 0] > 200) & (hud[:, :, 1] < 125) & (hud[:, :, 2] < 115)).sum()), 200)
        im = ca.render_frame(self.sc, self.bg, 9.2, self.tl)
        hud = np.asarray(im, dtype=np.int16)[int(300 * OUT_SCALE):int(440 * OUT_SCALE),
                                              int(720 * OUT_SCALE):int(1040 * OUT_SCALE)]
        self.assertGreater(int(((hud[:, :, 1] > 190) & (hud[:, :, 0] < 170)).sum()), 200)

    def test_top_title_is_bold_overlay(self):
        # v2.3.71 — 밝은 배경 위 다크네이비 2톤 타이틀(짙은 글씨 + 오렌지 키워드) · 밝은 쿨화이트 베일
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        band = lum[int(120 * OUT_SCALE):int(280 * OUT_SCALE), :]
        self.assertLess(float(band.min()), 60.0)                   # 짙은 다크네이비 타이틀
        self.assertGreater(float((band < 80).mean()), 0.04)
        top = lum[:int(120 * OUT_SCALE), :]
        self.assertGreater(float(top.mean()), 190.0)              # 밝은 베일 위 → 분명한 고대비

    def test_subtitle_capsule_in_lower_safe_zone_no_clipping(self):
        # 기본 비트 자막은 46px 그대로 — 축소·말줄임 없이 안전 영역 안에 들어온다
        for b in self.sc["beats"]:
            lines, sz = ca.fit_subtitle_lines(b["sub"], max_panel=ca.SUB_MAX_PANEL - 6.0)
            self.assertEqual(sz, ca.SUB_SIZE, (b["id"], lines, sz))
            self.assertEqual(lines, b["sub"])
            w = max(ca._measure_lines(lines, sz))
            self.assertLessEqual(w + 96.0, ca.SUB_MAX_PANEL)       # 캡슐 폭 ≤ 920 (좌우 80 여백)
            self.assertTrue(ca.subtitle_metrics(lines)["fits"])
        # v2.3.77 — 유튜브 쇼츠 하단 UI(화면 위 65%부터) 위: SUB_BOTTOM 1528 → 1190(62%)
        self.assertLessEqual(ca.SUB_BOTTOM, ca.H * 0.62 + 1.0)
        self.assertGreaterEqual(ca.SUB_BOTTOM, ca.H * 0.50)
        # 실제 프레임: 자막이 그려진 영역(캡슐)은 좌우·아래가 잘리지 않고 안전 구역 안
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
        self.assertLessEqual(y1, ca.SUB_BOTTOM + 8.0)              # 캡슐 아래끝(+그림자)
        self.assertLessEqual(y1, ca.H * 0.62 + 8.0)                # v2.3.77 유튜브 쇼츠 UI 안전선 위
        patch = _luma(im)[bb[1]:bb[3], bb[0]:bb[2]]
        self.assertLess(float(patch.min()), 30.0)                  # 어두운 유리 캡슐
        self.assertGreater(float(patch.max()), 235.0)              # 밝고 굵은 흰 글씨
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


# ================================================================ ④ 자연스러운 사람
class PersonTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_pose_progression_is_natural(self):
        st = ca.person_state(1.0, 15.0)                      # 정상 운행 — 편하게 서서 살짝 호흡
        self.assertLess(st["hip_drop"], 2.0)
        self.assertAlmostEqual(st["float"], 0.0, places=3)
        self.assertLess(st["arm_l"][0], 20.0)
        self.assertLess(st["arm_l"][1], 20.0)
        self.assertLess(st["arm_r"][0], 20.0)

        st = ca.person_state(3.3, 15.0)                      # 경고 — 양팔로 균형(놀람)
        self.assertTrue(22.0 <= st["arm_l"][0] <= 48.0, st["arm_l"])
        self.assertGreater(st["arm_l"][1], 85.0)             # 팔꿈치를 굽힌다
        self.assertGreater(st["arm_r"][1], 85.0)
        self.assertLess(st["hip_drop"], 6.0)

        st = ca.person_state(4.8, 12.0)                      # 자유낙하 — 무릎 굽힘·살짝 뜬 역동적 자세
        self.assertGreater(st["float"], 5.0)
        self.assertGreater(st["hip_drop"], 4.0)
        self.assertGreater(st["arm_l"][1], 45.0)
        self.assertGreater(st["arm_r"][1], 45.0)

        st = ca.person_state(ca.T_CLAMP + 0.10, 4.9)         # 충격 — 깊은 스쿼트 + 손잡이·바닥 짚기
        self.assertGreater(st["hip_drop"], 20.0)
        self.assertGreater(st["arm_l"][0], 20.0)
        self.assertGreater(st["arm_l"][1], 70.0)            # 왼손은 위로(뒷벽 손잡이)
        self.assertLess(st["arm_r"][1], 30.0)               # 오른손은 아래로 짚음 (비대칭)

        st = ca.person_state(10.6, 4.0)                      # 안전 정지 — 다시 일어서기
        self.assertLess(st["hip_drop"], 2.0)
        self.assertLess(st["arm_l"][0], 20.0)
        self.assertLess(st["arm_r"][0], 22.0)
        self.assertLess(st["arm_l"][1], 25.0)

    def test_no_t_pose_and_arms_always_bent(self):
        for k in range(0, 241):
            t = 12.0 * k / 240.0
            st = ca.person_state(t, 8.0)
            for key in ("arm_l", "arm_r"):
                a1, a2 = st[key]
                self.assertLessEqual(a1, 65.0, (t, key, st[key]))    # 수평 T-포즈(90°) 금지
                self.assertGreaterEqual(a2, 0.0, (t, key, st[key]))  # 팔꿈치는 항상 펴지 않고 굽힘
            if 3.0 <= t < ca.T_CLAMP - 0.02:
                self.assertGreaterEqual(min(st["arm_l"][1], st["arm_r"][1]), 40.0, (t, st))
            if ca.T_CLAMP + 0.05 <= t < ca.T_CLAMP + 0.68:       # 충격: 왼손 손잡이(위)·오른손 짚기(아래)
                self.assertGreaterEqual(st["arm_l"][1], 70.0, (t, st))
                self.assertLessEqual(st["arm_r"][1], 45.0, (t, st))
                self.assertGreaterEqual(st["arm_l"][1] - st["arm_r"][1], 35.0, (t, st))
            if ca.T_CLAMP + 0.68 <= t < 8.3:
                self.assertGreaterEqual(min(st["arm_l"][1], st["arm_r"][1]), 35.0, (t, st))

    def test_person_drawn_as_flat_two_tone_illustration(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        rgb = np.asarray(im, dtype=np.int16)
        # 카 내부(15F) 영역에서 사람 색이 실제로 찍혀 있다
        box = rgb[860:1320, 320:1120].reshape(-1, 3)

        def count(c, tol=8):
            c = np.array(c)
            return int((np.abs(box - c).max(axis=1) <= tol).sum())

        self.assertGreater(count(ca.JACKET), 800)            # 재킷(파랑)
        self.assertGreater(count(ca.PANTS), 800)             # 바지(짙은 네이비)
        self.assertGreater(count(ca.SKIN), 500)              # 피부(얼굴·손)
        self.assertGreater(count(ca.HAIR), 500)              # 머리카락
        self.assertGreater(count(ca.P_OUT), 500)             # 굵은 외곽선
        # 옛 스티커(짙은 단색 실루엣 + 크림 외곽선) 아님 — 피부·재킷 색이 별도로 존재
        self.assertNotEqual(tuple(ca.JACKET), tuple(ca.SKIN))

    def test_back_wall_handrail_for_impact_grip(self):
        im = ca.render_frame(self.sc, self.bg, 6.8, self.tl)
        lum = _luma(im)
        self.assertGreater(float(lum.max()), 235.0)          # 밝은 카 + 어두운 승강로 대비 유지
        # draw_person 은 어떤 포즈에서도 예외 없이 그려진다
        img = self.bg.copy()
        d = ca.Dr(img)
        for t in (1.0, 3.0, 4.8, ca.T_CLAMP + 0.03, 9.0, 11.8):
            st = ca.person_state(t, 8.0)
            ca.draw_person(d, ca.CAB_CX, 1400.0, st, 1.50)
        self.assertEqual(img.size, (ca.CW, ca.CH))


# ================================================================ ⑤ 더 분명하게 (고대비 · CRF 14 · unsharp 0.55)
class ClarityEncodeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.Timeline(ca.nominal_edges(cls.sc), ca.nominal_edges(cls.sc))
        cls.bg = ca.build_bg(cls.sc)

    def test_encoding_constants_crf14_unsharp055(self):
        self.assertEqual(ca.CRF, "14")
        self.assertEqual(ca.PRESET, "slow")
        self.assertEqual(ca.TUNE, "animation")
        self.assertEqual(ca.X264_LEVEL, "5.1")
        self.assertEqual(ca.UNSHARP, "unsharp=3:3:0.55:3:3:0.0")
        self.assertIs(ca.GRAIN, False)
        self.assertEqual((ca.CUTAWAY_OUT_W, ca.CUTAWAY_OUT_H), (1440, 2560))
        src = _read("engine/cutaway_anim.py")
        self.assertIn('"unsharp=3:3:0.55:3:3:0.0"', src)
        self.assertIn('"-tune"', src)
        for tag in ("-colorspace", "bt709", "-color_primaries", "-color_trc", "-color_range"):
            self.assertIn(tag, ca.COLOR_TAGS)

    def test_high_contrast_clear_frame(self):
        im = ca.render_frame(self.sc, self.bg, 1.0, self.tl)
        lum = _luma(im)
        # v2.3.69 의 명암 대비 계약 — v2.3.71 밝은 단면도에서도 짙은 선·글씨와 밝은 면의 대비가 크다
        self.assertGreater(float(np.percentile(lum, 99)), 225.0)
        self.assertLess(float(np.percentile(lum, 5)), 70.0)
        self.assertGreater(float(np.percentile(lum, 95) - np.percentile(lum, 5)), 180.0)
        # 밝은 승강로·콘크리트 면이 화면 대부분을 차지한다
        self.assertGreater(float((lum > 180).mean()), 0.5)
        self.assertGreater(float((lum > 210).mean()), 0.4)
        # 자막 글자 영역의 선명도(검정-흰색 가장자리)
        im2 = ca.render_frame(self.sc, self.bg, 2.8, self.tl)
        l2 = _luma(im2)
        patch = l2[int((ca.SUB_BOTTOM - 140) * OUT_SCALE):int((ca.SUB_BOTTOM + 2) * OUT_SCALE),
                   int(260 * OUT_SCALE):int(820 * OUT_SCALE)]
        self.assertLess(float(patch.min()), 30.0)
        self.assertGreater(float(patch.max()), 235.0)
        self.assertGreater(float(np.percentile(patch, 98) - np.percentile(patch, 2)), 170.0)


# ================================================================ ⑥ 실제 렌더 (ffmpeg · ffprobe) + 보고서
class RenderReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="ca2369_render_")
        cls.sc = ca.get_scene("elevator_safety_drop")
        cls.tl = ca.build_timeline(cls.sc).scaled(0.05)      # 0.6초 = 18프레임
        cls.bg = ca.build_bg(cls.sc)
        cls.wav = os.path.join(cls.tmp, "a.wav")
        ca.write_wav(cls.wav, ca._elev_sfx(ca.DEFAULT_SR)[:int(cls.tl.total * ca.DEFAULT_SR)],
                     ca.DEFAULT_SR)
        cls.mp4 = os.path.join(cls.tmp, "v.mp4")
        cls.info = ca.render_video(cls.sc, cls.bg, cls.tl, cls.mp4, cls.wav, FFMPEG,
                                   total_seconds=cls.tl.total)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_video_is_2k_h264_crf14_unsharp055(self):
        self.assertTrue(os.path.isfile(self.mp4))
        info = _probe(self.mp4)
        v = [s for s in info["streams"] if s["codec_type"] == "video"][0]
        a = [s for s in info["streams"] if s["codec_type"] == "audio"][0]
        self.assertEqual(v["codec_name"], "h264")
        self.assertEqual(v["profile"], "High")
        self.assertEqual(int(v["level"]), 51)
        self.assertEqual((int(v["width"]), int(v["height"])), (1440, 2560))
        self.assertEqual(v["pix_fmt"], "yuv420p")
        self.assertEqual(v["color_space"], "bt709")
        self.assertEqual(v["r_frame_rate"], "30/1")
        self.assertEqual(a["codec_name"], "aac")
        self.assertEqual(int(a["sample_rate"]), 48000)
        self.assertEqual(int(a["channels"]), 2)
        self.assertEqual(self.info["crf"], "14")
        self.assertEqual(self.info["sharpen"], "unsharp=3:3:0.55:3:3:0.0")
        self.assertEqual(self.info["tune"], "animation")
        self.assertEqual(self.info["supersample"], 3)
        self.assertEqual(self.info["bytes"], os.path.getsize(self.mp4))
        self.assertGreater(self.info["bitrateKbps"], 2000.0)

    def test_run_report_has_v2369_layout(self):
        def fake_synth(text, out, voice):
            return _write_tone_wav(out, 0.3)

        cmd = {"id": "test-cutaway-2369-report", "kind": "cutaway_shorts", "approved": True,
               "scene": "elevator_safety_drop", "channelId": "algobomyeon",
               "voiceEngine": "gemini", "geminiVoice": "Charon", "upload": True,
               "publishMode": "local"}
        res = ca.run(cmd, settings={}, base=self.tmp, synth_fn=fake_synth,
                     publish_preview=False, render=False)
        self.assertTrue(res["ok"], res)
        rep = res["report"]
        lay = rep["layout"]
        self.assertTrue(lay["fullBleed"])
        self.assertEqual(lay["camera"], "dynamic_tracking_5shot")
        self.assertEqual(lay["hud"], "glass_top_left_right")
        self.assertEqual(lay["subtitleSafeBottom"], ca.SUB_BOTTOM)
        self.assertEqual(lay["crf"], "14")
        self.assertIn("0.55", lay["sharpen"])
        self.assertEqual(rep["paidWon"], 0)
        self.assertEqual(rep["paidApiCalls"], 0)
        md = ca.report_markdown(rep)
        self.assertIn("풀블리드", md)
        self.assertIn("CRF 14", md)
        self.assertIn("unsharp", md)
        self.assertIn("1440×2560", md)


# ================================================================ ⑦ 버전 2.3.69 · zip · 회귀 가드
class VersionTest(unittest.TestCase):
    def test_version_is_2369_everywhere(self):
        # v2.3.70 — 버전 검사는 현재 버전과 맞는지로 바꿔 이어 간다(기능 시험은 그대로)
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 69))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn(cur, str(v.get("zip") or ""))
        self.assertEqual(len(str(v.get("sha256") or "")), 64)
        self.assertGreater(int(v.get("size") or 0), 100000)
        notes = json.dumps(v, ensure_ascii=False)
        for word in ("풀블리드", "추적", "CRF 14", "0.55", "1440×2560", "audio_fix"):
            self.assertIn(word, notes)
        readme = _read("README_사용법.md")
        self.assertIn("v" + cur, readme.splitlines()[0])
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
            self.assertIn("히스토리메이커/tests/test_v2369.py", names)
            ver_src = z.read("히스토리메이커/engine/version.py").decode("utf-8")
            self.assertIn('VERSION = "%s"' % version_mod.VERSION, ver_src)
            ca_src = z.read("히스토리메이커/engine/cutaway_anim.py").decode("utf-8")
            self.assertIn("def camera_pose(", ca_src)
            self.assertIn("def draw_glass_hud(", ca_src)
            self.assertIn("unsharp=3:3:0.55:3:3:0.0", ca_src)
            self.assertNotIn("설정.json", " ".join(names))
            self.assertNotIn("youtube_token", " ".join(names))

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
                   "def person_state("):
            self.assertIn(fn, mod)
        self.assertNotIn("paidGeminiKey", mod)
        self.assertNotIn("typecast_tts", mod)
        self.assertNotIn("import typecast", mod)
        self.assertNotIn("elevenlabs", mod.lower())
        self.assertIn("free_only=True", mod)         # 0원 무료 Gemini TTS 풀만
        self.assertIn(ca.AI_DISCLOSURE, self.sc_default_desc())
        self.assertEqual(ca.with_ai_disclosure("설명"), "설명\n\n" + ca.AI_DISCLOSURE)

    @staticmethod
    def sc_default_desc():
        return ca.get_scene("elevator_safety_drop")["default_description"]


if __name__ == "__main__":
    unittest.main()
