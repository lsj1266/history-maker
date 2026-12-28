# -*- coding: utf-8 -*-
"""v2.3.68 — 🎬 0원 9:16 단면도·기계장치 애니메이션 엔진 (cutaway_shorts · 추가 비용 0원).

성재님이 2026-12-28 엘리베이터 데모(`downloads/엘리베이터_추락브레이크_애니메이션_데모.mp4`)를 보고
`"그래"` 로 승인한 **9:16 단면도 애니메이션 엔진**을 히스토리메이커에 장착한 것입니다.
  · v2.3.68 — "화질이 별로야" · "선명해야지" 후속 2K 칼선명 업그레이드:
    {W,H}=1080×1920 좌표계 그대로 **3배 슈퍼샘플(SS=3) → LANCZOS 1440×2560 (2K) 출력** · 필름 그레인 제거(0)
    · libx264 **CRF 15 · preset slow · tune animation · High@5.1 · bt709** · ffmpeg `unsharp=3:3:0.35` 약한 샤프닝
    · 유튜브가 2K 세로 영상에 고선명 VP9 코덱을 할당 · 기본 설명란 끝에 AI 합성 표시 문구.
  · 그림: 순수 Pillow 벡터 드로잉(3배 슈퍼샘플 → LANCZOS) — **1440×2560 @ 30fps 네이티브 세로 화면**
    (가로 영상을 잘라내지 않으므로 `"5층 45…"` 처럼 글자가 잘리는 일이 없습니다).
  · 소리: 0원 합성 SFX(무료 numpy 필터 — 85Hz 4차 하이패스 · DC 0 · 피크 리미트 · 클리핑 0)
  · 성우: 무료 Gemini TTS 풀(`free_only=True` · `Charon`) — Typecast 등 유료 API 호출 0회.
  · 싱크: 성우 음성(비트별) 실제 길이에 맞춰 장면의 비트 경계를 늘리고 줄입니다
    (`Timeline` — 비트 안의 동작·속도·불꽃·카메라·진행바가 같은 비율로 따라 움직임).
  · SFX 는 성우 내레이션 아래에 조용히 깔립니다(더킹 · 피크 리미트 — 클리핑 0 · DC 0).

장면 등록부(SCENES)
  · `elevator_safety_drop` — 엘리베이터 추락 · 비상브레이크(첫 장면)
      탑승 미세 흔들림 → 장력 경고 + 조속기 붉은 점멸 → 와이어 절단 + 되감김 + 불꽃
      → 자유낙하(실제 물리) + 떠오르는 사람 + 반대로 올라가는 균형추
      → 쐐기 브레이크가 레일을 물고(마찰 불꽃 · 충격 링 2겹 · 반동) → 안전 정지 녹색등
      HUD 속도/층 · 한글 자막(비트 타임스탬프에 고정) · 진행바.
  · 새 장면은 `register_scene({...})` 로 추가합니다 — `make_bg(scene)`, `frame(bg, t, tl, scene)`,
    `sfx(sr)` 만 구현하면 타임라인·성우 합성·SFX 믹스·렌더·업로드·보고는 그대로 재사용됩니다.

원격 명령 (cmd 브랜치 `remote_cmd.json`)
    {"id": "2026-12-28-cutaway-elevator-shorts-v2368", "kind": "cutaway_shorts", "approved": true,
     "scene": "elevator_safety_drop", "channelId": "algobomyeon",
     "voiceEngine": "gemini", "geminiVoice": "Charon",
     "publishMode": "youtube_unlisted", "upload": true, "minVersion": "2.3.68"}
  → `컷어웨이/<id>/컷어웨이_쇼츠.mp4` (1440×2560 · 30fps · CRF 15 · AAC 192k) + `컷어웨이.json`/`.md` + `콘택트시트.jpg`
  → 유튜브 일부공개 업로드(기존 영상 무접촉 · `upload:true` 안전 가드)
  → `sync/history_previews/<id>_cutaway/` 로 보고서·콘택트시트 배달(0원)
"""
import json
import math
import os
import random
import re
import subprocess
import time
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from . import util

# ==================================================================== 상수
W, H = 1080, 1920                # 디자인 좌표계(기존 장면·시험 호환) — 최종 출력은 아래 2K
FPS = 30
DEFAULT_SR = 48000
# v2.3.68 — 2K 칼선명 업그레이드: 3배 슈퍼샘플(좌표 1080×1920 × SS=3) → LANCZOS 1440×2560
#   · CRF 21 → 15 · preset slow · tune animation · High@5.1 · bt709 · 약한 unsharp
#   · 유튜브는 1440×2560(2K) 세로 영상에 고선명 VP9 코덱을 할당
SS = 3
M = 90
CW, CH = W * SS + 2 * M, H * SS + 2 * M
CUTAWAY_OUT_W, CUTAWAY_OUT_H = 1440, 2560   # v2.3.68 — 최종 출력 2K (9:16)
OUT_W, OUT_H = CUTAWAY_OUT_W, CUTAWAY_OUT_H

CRF = "15"                       # libx264 화질(v2.3.68 — 21→15 · 선과 글자에 비트레이트 집중)
PRESET = "slow"
TUNE = "animation"               # v2.3.68 — 애니메이션용 디블로킹·참조 프레임
X264_LEVEL = "5.1"               # 1440×2560@30 High 프로파일
COLOR_TAGS = ("-colorspace", "bt709", "-color_primaries", "bt709",
              "-color_trc", "bt709", "-color_range", "tv")
UNSHARP = "unsharp=3:3:0.35:3:3:0.0"   # v2.3.68 — 아주 약한 luma 샤프닝(색번짐 0)
GRAIN = False                    # v2.3.68 — 필름 그레인 제거(노이즈가 비트레이트를 먹고 뿌옇게 만듦)
AUDIO_BITRATE = "192k"
AI_DISCLOSURE = "※ 본 영상은 자체 제작 2D 단면도 애니메이션과 AI 합성 음성으로 제작되었습니다."

KIND = "cutaway_shorts"
DEFAULT_SCENE = "elevator_safety_drop"
OUT_SUBDIR = "컷어웨이"
GH_PREFIX = "sync/history_previews"
LEDGER_FILE = ".remote_cutaway.json"
REPORT_JSON = "컷어웨이.json"
REPORT_MD = "컷어웨이.md"
MP4_NAME = "컷어웨이_쇼츠.mp4"
WAV_NAME = "컷어웨이_오디오.wav"
SHEET_NAME = "콘택트시트.jpg"
VOICE_SUBDIR = "음성"

# 성우 내레이션 배치(비트 시작 뒤 lead 초에 말이 시작되고, 말이 끝난 뒤 tail 초에 다음 비트)
NARR_LEAD = 0.22
NARR_TAIL = 0.28
NARR_FIRST_LEAD = 0.22
NARR_LAST_TAIL = 0.75
MIN_BEAT = 0.70

# 오디오 믹스 기본값
SFX_HP_HZ = 85.0                 # SFX 하이패스(≥85Hz)
SFX_UNDER_GAIN = 0.55            # 성우 아래에 깔리는 SFX 게인
VOICE_RMS_TARGET = 0.14          # 성우 활성 구간 RMS(≈ -17 dBFS)
VOICE_DUCK = 0.45                # 말하는 동안 SFX 를 최대 45% 더 낮춤
PEAK_TARGET = 0.62               # 최종 피크(≈ -4.1 dBFS · 클리핑 0)

SUB_SIZE = 42
SUB_MIN_SIZE = 30
# 콘택트시트에 뽑을 대표 시각(전체 길이에 대한 비율)
SHEET_FRACTIONS = (0.06, 0.24, 0.40, 0.54, 0.68, 0.88)

# ---------------- palette ----------------
PAPER = (245, 237, 222)
PAPER_WARM = (251, 244, 231)
INK = (25, 37, 58)
INK_SOFT = (52, 68, 92)
STEEL = (92, 110, 136)
STEEL_L = (138, 155, 178)
CREAM = (255, 250, 238)
DEEP = (15, 24, 41)
ORANGE = (231, 108, 38)
AMBER = (243, 170, 62)
RED = (206, 50, 42)
GREEN = (42, 156, 108)

# ---------------- geometry (elevator_safety_drop) ----------------
SX0, SX1 = 200.0, 732.0        # shaft outer block
IX0, IX1 = 216.0, 716.0        # shaft inner
MRY0, MRY1 = 200.0, 404.0      # machine room
SY0, SY1 = 404.0, 1504.0       # shaft inner top/bottom
CAB_X0, CAB_X1 = 336.0, 596.0
CAB_CX = (CAB_X0 + CAB_X1) / 2.0
CAB_W = CAB_X1 - CAB_X0
CAB_H = 204.0
Y15 = 660.0
FH = 56.0
RAIL_L = (300.0, 314.0)
RAIL_R = (618.0, 632.0)
CW_X0, CW_X1 = 664.0, 714.0

# ---------------- timing / physics (nominal 12s timeline) ----------------
T_SNAP = 3.50
A_FALL = 2.70
T_FALL = 2.731
V_CLAMP = A_FALL * T_FALL
F_CLAMP = 15.0 - 0.03 - 0.5 * A_FALL * T_FALL ** 2
A_BRAKE = 30.0
T_CLAMP = T_SNAP + T_FALL
T_STOP = T_CLAMP + V_CLAMP / A_BRAKE
F_FLOOR = 3.3


def yfloor(f):
    return Y15 + (15.0 - f) * FH


# ==================================================================== 수학
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def ease_out(x, p=2.0):
    return 1 - (1 - clamp(x)) ** p


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t, a1=255, a2=255):
    t = clamp(t)
    return (int(lerp(c1[0], c2[0], t)), int(lerp(c1[1], c2[1], t)),
            int(lerp(c1[2], c2[2], t)), int(lerp(a1, a2, t)))


def with_alpha(c, a):
    return (c[0], c[1], c[2], int(max(0, min(255, a))))


# ==================================================================== 타임라인
class Timeline:
    """장면 기준(nominal) 시각 ↔ 실제 오디오 길이(actual) 시각을 잇는 구간별 선형 시간축.

    비트 경계(i번째 비트 시작/끝)는 actual 과 nominal 에서 1:1 로 맞물립니다.
    그 안쪽의 시각은 비율에 따라 늘거나 줄어듭니다 — 비트 안의 동작(절단·추락·제동·안정)이
    내레이션 길이와 상관없이 그 비트 안에서 정확히 끝납니다.
    """

    def __init__(self, nominal_edges, actual_edges):
        nom = [float(x) for x in nominal_edges]
        act = [float(x) for x in actual_edges]
        if len(nom) < 2 or len(nom) != len(act):
            raise ValueError("timeline edges must have the same length >= 2 (%d vs %d)"
                             % (len(nom), len(act)))
        for i in range(1, len(nom)):
            if nom[i] <= nom[i - 1]:
                raise ValueError("nominal edges must be increasing")
            if act[i] <= act[i - 1]:
                raise ValueError("actual edges must be increasing")
        if abs(nom[0]) > 1e-6 or abs(act[0]) > 1e-6:
            raise ValueError("timeline edges must start at 0")
        self.nominal_edges = nom
        self.actual_edges = act

    @property
    def beats(self):
        return len(self.nominal_edges) - 1

    @property
    def nominal_total(self):
        return self.nominal_edges[-1]

    @property
    def total(self):
        return self.actual_edges[-1]

    def beat_at(self, t):
        """actual t 가 속한 비트 번호(없으면 -1)."""
        t = float(t)
        if t < 0 or t > self.total:
            return -1
        for i in range(self.beats):
            if t < self.actual_edges[i + 1] or i == self.beats - 1:
                return i
        return -1

    def warp(self, t):
        """actual t → nominal t (비트 경계는 그대로 맞춘다)."""
        t = float(t)
        if t <= 0:
            return 0.0
        if t >= self.total:
            return self.nominal_total
        for i in range(self.beats):
            a0, a1 = self.actual_edges[i], self.actual_edges[i + 1]
            if t <= a1:
                k = (t - a0) / (a1 - a0) if a1 > a0 else 0.0
                return self.nominal_edges[i] + k * (self.nominal_edges[i + 1] - self.nominal_edges[i])
        return self.nominal_total

    def unwarp(self, tn):
        """nominal t → actual t (SFX·자막 시각을 실제 타임라인에 놓을 때)."""
        tn = float(tn)
        if tn <= 0:
            return 0.0
        if tn >= self.nominal_total:
            return self.total
        for i in range(self.beats):
            n0, n1 = self.nominal_edges[i], self.nominal_edges[i + 1]
            if tn <= n1:
                k = (tn - n0) / (n1 - n0) if n1 > n0 else 0.0
                return self.actual_edges[i] + k * (self.actual_edges[i + 1] - self.actual_edges[i])
        return self.total

    def scaled(self, k):
        """전체 길이만 k 배로 줄인 타임라인(미리보기 · 시험용)."""
        k = float(k)
        return Timeline(self.nominal_edges, [e * k for e in self.actual_edges])

    def span(self, i):
        return self.actual_edges[i], self.actual_edges[i + 1]


def nominal_edges(scene):
    beats = (scene or {}).get("beats") or []
    if not beats:
        return [0.0, float((scene or {}).get("nominal") or 12.0)]
    return [float(beats[0]["start"])] + [float(b["end"]) for b in beats]


def build_timeline(scene, voice_durs=None, lead=NARR_LEAD, tail=NARR_TAIL,
                   first_lead=NARR_FIRST_LEAD, last_tail=NARR_LAST_TAIL, min_beat=MIN_BEAT):
    """비트별 성우 음성 길이(초) → Timeline. 음성이 없으면 기준 타임라인 그대로."""
    edges_n = nominal_edges(scene)
    nb = len(edges_n) - 1
    if not voice_durs or len(voice_durs) != nb:
        return Timeline(edges_n, edges_n)
    try:
        durs = [max(0.0, float(d or 0.0)) for d in voice_durs]
    except Exception:
        return Timeline(edges_n, edges_n)
    if sum(durs) <= 0:
        return Timeline(edges_n, edges_n)
    act = [0.0]
    for i in range(nb):
        li = first_lead if i == 0 else lead
        ti = last_tail if i == nb - 1 else tail
        span = max(float(min_beat), li + durs[i] + ti)
        act.append(round(act[-1] + span, 4))
    return Timeline(edges_n, act)


def voice_offsets(tl, lead=NARR_LEAD, first_lead=NARR_FIRST_LEAD):
    """각 비트 성우 음성이 시작하는 actual 시각."""
    return [tl.actual_edges[i] + (first_lead if i == 0 else lead) for i in range(tl.beats)]


# ==================================================================== 글꼴
_FONT_PATHS = None


def font_paths():
    """(한글 고딕, 숫자·영문 모노) — Windows(malgun/consola) · Linux(Noto) · macOS 공용."""
    global _FONT_PATHS
    if _FONT_PATHS is None:
        reg = ""
        try:
            from . import thumbnail as thumb_mod
            reg = thumb_mod.find_font(False) or thumb_mod.find_font(True) or ""
        except Exception:
            reg = ""
        mono = ""
        for p in (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\consolab.ttf",
                  "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                  "/System/Library/Fonts/Menlo.ttc"):
            if os.path.isfile(p):
                mono = p
                break
        if not mono:
            mono = reg
        _FONT_PATHS = (reg or mono, mono or reg)
    return _FONT_PATHS


def font_regular():
    return font_paths()[0]


def font_mono():
    return font_paths()[1]


# ==================================================================== 드로잉 래퍼
_tile_cache = {}


def reset_caches():
    _tile_cache.clear()


class Dr:
    """Pillow ImageDraw 래퍼 — 2배 슈퍼샘플 좌표(SS) + 여백(M) 변환 · 반투명 글자 캐시."""

    def __init__(self, im):
        self.im = im
        self.d = ImageDraw.Draw(im, "RGBA")
        self.fonts = {}

    def P(self, x, y):
        return (x * SS + M, y * SS + M)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1, r=0):
        a = self.P(min(x0, x1), min(y0, y1))
        b = self.P(max(x0, x1), max(y0, y1))
        box = [a[0], a[1], b[0], b[1]]
        w = max(1, int(round(width * SS)))
        if r > 0:
            self.d.rounded_rectangle(box, radius=r * SS, fill=fill, outline=outline, width=w)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=w)

    def line(self, pts, fill, width=1.0, cap=False):
        p = [self.P(x, y) for (x, y) in pts]
        w = max(1, int(round(width * SS)))
        self.d.line(p, fill=fill, width=w, joint="curve")
        if cap:
            rr = width * SS / 2.0
            for q in (p[0], p[-1]):
                self.d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=fill)

    def poly(self, pts, fill=None, outline=None, width=1.0):
        p = [self.P(x, y) for (x, y) in pts]
        self.d.polygon(p, fill=fill)
        if outline:
            self.d.line(p + [p[0]], fill=outline, width=max(1, int(round(width * SS))),
                        joint="curve")

    def ell(self, cx, cy, rx, ry, fill=None, outline=None, width=1.0):
        a = self.P(cx - rx, cy - ry)
        b = self.P(cx + rx, cy + ry)
        self.d.ellipse([a[0], a[1], b[0], b[1]], fill=fill, outline=outline,
                       width=max(1, int(round(width * SS))))

    def arc(self, cx, cy, rx, ry, a0, a1, fill, width=1.0):
        a = self.P(cx - rx, cy - ry)
        b = self.P(cx + rx, cy + ry)
        self.d.arc([a[0], a[1], b[0], b[1]], a0, a1, fill=fill,
                   width=max(1, int(round(width * SS))))

    def font(self, path, size):
        key = (path, round(size, 1))
        if key not in self.fonts:
            fp = path or font_regular()
            try:
                if not fp:
                    raise OSError("no font")
                self.fonts[key] = ImageFont.truetype(fp, int(round(size * SS)))
            except Exception:
                self.fonts[key] = ImageFont.load_default()
        return self.fonts[key]

    def text(self, x, y, s, size, fill, anchor="la", bold=0.0, font=None):
        path = font or font_regular()
        a = fill[3] if len(fill) == 4 else 255
        f = self.font(path, size)
        sw = int(round(bold * SS))
        if a >= 248:
            self.d.text(self.P(x, y), s, font=f, fill=fill[:3] + (255,), anchor=anchor,
                        stroke_width=sw, stroke_fill=fill[:3] + (255,))
            return
        key = (s, size, fill[:3], bold, path, anchor, sw)
        t = _tile_cache.get(key)
        if t is None:
            bbox = self.d.textbbox((0, 0), s, font=f, anchor=anchor, stroke_width=sw)
            pad = 2
            w = max(1, bbox[2] - bbox[0] + pad * 2)
            h = max(1, bbox[3] - bbox[1] + pad * 2)
            tile = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            td.text((pad - bbox[0], pad - bbox[1]), s, font=f, fill=fill[:3] + (255,),
                    anchor=anchor, stroke_width=sw, stroke_fill=fill[:3] + (255,))
            t = (tile, bbox[0] - pad, bbox[1] - pad)
            if len(_tile_cache) < 900:
                _tile_cache[key] = t
        tile, ox, oy = t
        px = int(round(x * SS + M + ox))
        py = int(round(y * SS + M + oy))
        if a >= 250:
            mask = tile.getchannel("A")
        else:
            mask = tile.getchannel("A").point(lambda v: (v * a) // 255)
        self.im.paste(tile.convert("RGB"), (px, py), mask)

    def tlen(self, s, size, font=None, bold=0.0):
        f = self.font(font or font_regular(), size)
        return f.getlength(s) / SS

    def glow(self, cx, cy, r, color, alpha=120, steps=8):
        for i in range(steps, 0, -1):
            rr = r * i / steps
            a = alpha * (1 - i / (steps + 1.0)) ** 1.6
            self.ell(cx, cy, rr, rr, fill=with_alpha(color, a))


# ==================================================================== 엘리베이터 동작(기준 시각)
def tremor(t):
    ramp = smoothstep(2.2, 3.30, t)
    amp = 0.017 + 0.013 * ramp
    osc = (math.sin(2 * math.pi * 0.55 * t) * 0.55
           + math.sin(2 * math.pi * 2.3 * t + 0.9) * 0.25
           + math.sin(2 * math.pi * 9.0 * t) * 0.14
           + math.sin(2 * math.pi * 23.0 * t + 1.1) * 0.06)
    jit = 0.0
    if 3.26 <= t < 3.50:      # 스냅 직전 미세한 당김과 멈춤
        u = (t - 3.26) / 0.24
        jit = -0.010 * math.sin(math.pi * u) * (1 - 0.35 * u)
    return amp * osc * (0.34 + 0.66 * ramp) + jit


def cab_floor(t):
    if t <= T_SNAP:
        return 15.0 + tremor(t)
    tau = t - T_SNAP
    f = 15.0 - 0.03 * smoothstep(0.0, 0.08, tau) - 0.5 * A_FALL * tau * tau
    if f < F_CLAMP:
        f = F_CLAMP
    if t >= T_CLAMP:
        u = t - T_CLAMP
        if u < V_CLAMP / A_BRAKE:
            v = V_CLAMP - A_BRAKE * u
            f = F_CLAMP - (V_CLAMP ** 2 - v * v) / (2 * A_BRAKE)
        else:
            uu = u - V_CLAMP / A_BRAKE
            f = 4.0 + 0.055 * math.exp(-4.2 * uu) * math.sin(2 * math.pi * 1.9 * uu)
    return f


def cab_speed(t):
    if t <= T_SNAP:
        return 0.0
    if t < T_CLAMP:
        return A_FALL * (t - T_SNAP)
    u = t - T_CLAMP
    tt = V_CLAMP / A_BRAKE
    if u < tt:
        return V_CLAMP - A_BRAKE * u
    return 0.0


def cab_speed_ms(t):
    return cab_speed(t) * F_FLOOR


def camera(t):
    dx = dy = 0.0
    zoom = 1.0
    dy += 0.45 * math.sin(2 * math.pi * 0.11 * t)
    dx += 0.35 * math.sin(2 * math.pi * 0.17 * t + 1.4)
    if t > 2.2:
        amt = 0.8 * smoothstep(2.2, 3.4, t)
        dx += amt * math.sin(2 * math.pi * 7.3 * t)
        dy += amt * math.sin(2 * math.pi * 9.1 * t + 0.7)
    if t >= T_SNAP:
        u = t - T_SNAP
        jolt = 2.4 * math.exp(-6.0 * u)
        dx += jolt * math.sin(2 * math.pi * 15 * u)
        dy += jolt * math.cos(2 * math.pi * 13 * u)
    if T_SNAP < t < T_CLAMP:
        rum = 0.8 + 0.9 * smoothstep(T_SNAP, T_CLAMP, t)
        dx += rum * math.sin(2 * math.pi * 17.0 * t)
        dy += rum * math.sin(2 * math.pi * 21.0 * t + 2.0)
        zoom += 0.020 * smoothstep(T_SNAP, T_CLAMP, t)
    if t >= T_CLAMP:
        u = t - T_CLAMP
        hit = 6.5 * math.exp(-8.0 * u)
        dx += hit * math.sin(2 * math.pi * 11 * u + 0.3)
        dy += hit * math.cos(2 * math.pi * 8.5 * u)
        tail = 1.5 * math.exp(-2.4 * u)
        dx += tail * math.sin(2 * math.pi * 5.2 * u)
        dy += tail * math.sin(2 * math.pi * 4.1 * u + 1.2)
        zoom += 0.020 * (1 - smoothstep(T_CLAMP, T_CLAMP + 1.7, t))
    zoom -= 0.008 * smoothstep(8.4, 11.6, t)
    return dx, dy, zoom


# ==================================================================== 배경
def make_grain():
    """v2.3.68 — 그레인 0(제거). 호환을 위해 함수는 남기지만 노이즈를 만들지 않는다."""
    if not GRAIN:
        return np.zeros((CH, CW), dtype=np.int16)
    rng = np.random.default_rng(7)
    g = rng.normal(0, 6.5, (CH, CW))
    return np.clip(g, -20, 20).astype(np.int16)


def _elev_bg(scene=None):
    scene = scene or {}
    header = str(scene.get("header") or "승강기 안전 원리")
    episode = str(scene.get("episode") or "EP. 01")
    headline = str(scene.get("headline") or "케이블이 끊어진 순간")
    img = Image.new("RGBA", (CW, CH), PAPER + (255,))
    yy = np.linspace(0, 1, CH)[:, None]
    grad = np.zeros((CH, CW, 3), dtype=np.uint8)
    for i in range(3):
        grad[:, :, i] = np.broadcast_to(
            (PAPER_WARM[i] * (1 - yy * 0.6) + PAPER[i] * (yy * 0.6)).astype(np.uint8), (CH, CW))
    img.alpha_composite(Image.fromarray(grad).convert("RGBA"))
    d = Dr(img)

    # vignette
    vg = Image.new("L", (CW, CH), 0)
    vd = ImageDraw.Draw(vg)
    vd.ellipse([-CW * 0.18, -CH * 0.10, CW * 1.18, CH * 1.10], fill=255)
    msk = Image.eval(vg.filter(ImageFilter.GaussianBlur(150)), lambda v: int((255 - v) * 0.16))
    shadow = Image.new("RGBA", (CW, CH), (126, 96, 58, 255))
    shadow.putalpha(msk)
    img.alpha_composite(shadow)

    # blueprint dots
    dot = Image.new("RGBA", (CW, CH), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dot)
    for y in range(0, H + 44, 44):
        for x in range(0, W + 44, 44):
            if (x // 44 + y // 44) % 2 == 0:
                dd.ellipse([x * SS + M - 2, y * SS + M - 2, x * SS + M + 2, y * SS + M + 2],
                           fill=(120, 105, 82, 24))
    img.alpha_composite(dot)
    img = img.convert("RGB")
    d = Dr(img)

    # ---- header
    d.rect(60, 62, 67, 96, fill=ORANGE, r=3)
    d.text(79, 79, header, 23, with_alpha(INK, 190), anchor="lm", bold=0.25)
    d.text(1020, 79, episode, 21, with_alpha(INK, 120), anchor="rm", bold=0.15)
    d.text(58, 112, headline, 55, INK, anchor="la", bold=0.6)
    d.line([(60, 186), (1020, 186)], with_alpha(INK, 34), 1.2)

    # ---- machine room
    d.rect(190, MRY0, 742, MRY1, fill=(23, 35, 55), r=8)
    d.rect(190, MRY0, 742, MRY1, outline=with_alpha(CREAM, 42), width=1.4, r=8)
    d.rect(190, MRY0, 742, MRY0 + 12, fill=(38, 52, 78))
    d.text(202, MRY0 + 30, "기계실", 16, with_alpha(CREAM, 95), anchor="lm", bold=0.2)
    d.rect(190, MRY1 - 13, 742, MRY1, fill=(40, 55, 82))
    d.line([(190, MRY1 - 13), (742, MRY1 - 13)], with_alpha(CREAM, 55), 1.2)
    # motor housing
    d.rect(318, 230, 452, 334, fill=(36, 51, 79), outline=with_alpha(CREAM, 70), width=1.4, r=8)
    for i in range(5):
        x = 334 + i * 15
        d.line([(x, 244), (x, 320)], with_alpha(CREAM, 45), 2.2)
    d.rect(452, 230, 476, 334, fill=(44, 60, 88), outline=with_alpha(CREAM, 55), width=1.2, r=4)
    d.rect(190, MRY1 - 30, 220, MRY1 - 13, fill=(44, 60, 88), r=2)
    for x in (232, 262, 700, 726):
        d.ell(x, MRY1 - 22, 3.6, 3.6, fill=with_alpha(CREAM, 55))
    # 제어반
    d.rect(202, 246, 292, 340, fill=(30, 43, 66), outline=with_alpha(CREAM, 60), width=1.2, r=6)
    for i, c in enumerate(((90, 200, 150), (240, 170, 70), (110, 160, 220))):
        d.ell(220 + i * 24, 268, 4.2, 4.2, fill=with_alpha(c, 235))
        d.rect(212 + i * 24, 286, 228 + i * 24, 294, fill=with_alpha(CREAM, 32), r=2)
    d.rect(212, 306, 282, 330, fill=with_alpha(CREAM, 12), r=3)
    for i in range(3):
        d.line([(216, 312 + i * 6), (278, 312 + i * 6)], with_alpha(CREAM, 40), 1.0)

    # machine room inner glow
    d.rect(196, MRY0 + 14, 736, MRY1 - 15, fill=(30, 44, 70, 26), r=4)

    # ---- shaft
    d.rect(SX0, SY0, SX1, SY1, fill=(230, 220, 202), r=6)
    d.rect(SX0 + 7, SY0, SX1 - 7, SY1, fill=(238, 229, 212))
    a = d.P(IX0, SY0)
    b = d.P(IX1, SY1)
    bw, bh = int(b[0] - a[0]), int(b[1] - a[1])
    grad = np.zeros((bh, bw, 4), dtype=np.uint8)
    yv = np.linspace(0, 1, bh)[:, None]
    top_c = np.array((17, 26, 43), float)
    bot_c = np.array((31, 47, 75), float)
    for i in range(3):
        grad[:, :, i] = np.broadcast_to((top_c[i] * (1 - yv) + bot_c[i] * yv).astype(np.uint8),
                                        (bh, bw))
    grad[:, :, 3] = 255
    img.paste(Image.fromarray(grad).convert("RGBA"), (int(a[0]), int(a[1])))
    d = Dr(img)
    d.rect(IX0, SY0, IX1, SY1, outline=with_alpha(CREAM, 35), width=1.2)

    # wall panel seams
    for i in range(1, 9):
        x = IX0 + i * (IX1 - IX0) / 9.0
        d.line([(x, SY0 + 4), (x, SY1 - 4)], with_alpha(CREAM, 8), 1.0)

    # far-wall landing door panels (질감)
    for f in range(1, 16):
        y = yfloor(f)
        d.rect(IX0 + 92, y - 46, IX1 - 92, y - 2, fill=with_alpha(CREAM, 5), r=2)
        d.rect(IX0 + 92, y - 46, IX1 - 92, y - 2, outline=with_alpha(CREAM, 22), width=1.0, r=2)
        d.line([(IX0 + 200, y - 44), (IX0 + 200, y - 4)], with_alpha(CREAM, 18), 1.0)

    # floors
    for f in range(1, 16):
        y = yfloor(f)
        key = f in (1, 5, 10, 15)
        d.line([(IX0, y), (IX1, y)], with_alpha(CREAM, 30 if key else 15), 1.2)
        # landing slab lips
        d.rect(IX0, y - 5, IX0 + 22, y + 5, fill=with_alpha((226, 214, 194), 210))
        d.rect(IX1 - 22, y - 5, IX1, y + 5, fill=with_alpha((226, 214, 194), 210))
        d.line([(IX0, y - 5), (IX0 + 22, y - 5)], with_alpha(INK, 90), 1.0)
        d.line([(IX1 - 22, y - 5), (IX1, y - 5)], with_alpha(INK, 90), 1.0)
        # wall slab band
        d.rect(SX0 + 7, y - 7, IX0, y + 7, fill=with_alpha((238, 229, 212), 255))
        d.rect(IX1, y - 7, SX1 - 7, y + 7, fill=with_alpha((238, 229, 212), 255))
        d.line([(SX0 + 7, y - 7), (IX0, y - 7)], with_alpha(INK, 55), 1.0)
        d.line([(IX1, y - 7), (SX1 - 7, y - 7)], with_alpha(INK, 55), 1.0)

    # floor labels
    for f, lab in ((15, "15"), (10, "10"), (5, "5"), (1, "1")):
        y = yfloor(f)
        d.text(186, y - 1, lab, 31, with_alpha(INK, 228), anchor="rm", bold=0.5)
        d.text(188, y + 1, "F", 17, with_alpha(INK, 155), anchor="lm", bold=0.2)
        d.line([(192, y), (IX0, y)], with_alpha(INK, 120), 1.5)

    # 샤프트 안쪽 층 표시
    for f in range(2, 15):
        y = yfloor(f)
        d.text(IX0 + 12, y - 4, "%d" % f, 14, with_alpha(CREAM, 95), anchor="ls", bold=0.15,
               font=font_mono())
        d.line([(IX1 - 10, y), (IX1 - 2, y)], with_alpha(CREAM, 40), 1.2)

    # guide rails
    for (rx0, rx1) in (RAIL_L, RAIL_R):
        d.rect(rx0, SY0 + 6, rx1, SY1 - 6, fill=(86, 103, 130))
        d.rect(rx0, SY0 + 6, rx1, SY1 - 6, outline=with_alpha(CREAM, 40), width=1.0)
        d.line([(rx0 + 4.5, SY0 + 10), (rx0 + 4.5, SY1 - 10)], with_alpha(CREAM, 110), 2.0)
        d.line([(rx1 - 3.0, SY0 + 10), (rx1 - 3.0, SY1 - 10)], with_alpha((0, 0, 0), 45), 1.0)
        for f in range(1, 16):
            y = yfloor(f) - 18
            d.line([(rx0 - 4, y), (rx1 + 4, y)], with_alpha(CREAM, 50), 1.2)
    # counterweight rails
    for rx in (650.0, 716.0):
        d.rect(rx - 3, SY0 + 6, rx + 3, SY1 - 6, fill=(66, 82, 108))
        d.line([(rx - 1, SY0 + 10), (rx - 1, SY1 - 10)], with_alpha(CREAM, 55), 1.0)

    # pit
    d.rect(IX0, 1448, IX1, SY1, fill=(19, 29, 47))
    for i in range(11):
        x = IX0 + 12 + i * 44
        d.line([(x, SY1 - 8), (x + 22, 1456)], with_alpha(CREAM, 20), 1.4)
    d.line([(IX0, 1448), (IX1, 1448)], with_alpha(CREAM, 35), 1.4)

    # dimension line
    dx = 108
    y_top, y_bot = yfloor(15), yfloor(1)
    d.line([(dx, y_top), (dx, y_bot)], with_alpha(INK, 55), 1.2)
    for yv2 in (y_top, y_bot):
        d.line([(dx - 6, yv2 + 6), (dx, yv2), (dx + 6, yv2 + 6)], with_alpha(INK, 70), 1.3)
        d.line([(dx - 9, yv2), (dx + 9, yv2)], with_alpha(INK, 58), 1.2)
    tmp = Image.new("RGBA", (240, 34), (0, 0, 0, 0))
    ImageDraw.Draw(tmp).text((8, 17), "약 45 m", font=ImageFont.truetype(font_regular(), 15 * SS),
                             fill=with_alpha(INK, 115), anchor="lm")
    tmp = tmp.rotate(90, expand=True)
    img.paste(tmp.convert("RGB"), (int((dx - 13) * SS + M - tmp.width / 2 + 2),
                                   int((y_top + y_bot) / 2 * SS + M - tmp.height / 2)), tmp)

    # grain — v2.3.68 부터 끔(배경을 깨끗한 그라데이션으로 유지 → 비트레이트를 선·글자에 집중)
    if GRAIN:
        g = make_grain()
        arr = np.asarray(img).astype(np.int16)
        for i in range(3):
            arr[:, :, i] = np.clip(arr[:, :, i] + g, 0, 255)
        img = Image.fromarray(arr.astype(np.uint8))
    return img


# ==================================================================== 사람(스티커 스타일 실루엣)
RIM = (255, 247, 228)


def rot(p, ang):
    ca, sa = math.cos(ang), math.sin(ang)
    return (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca)


def draw_person(d, cx, ground, st, scale=1.0):
    """단일 실루엣 마스크 -> 외곽선 1겹 (스티커 스타일)"""
    s = scale
    crouch = st.get("crouch", 0.0)
    arms = st.get("arms", 0.0)
    lean = math.radians(st.get("lean", 0.0))
    hair = st.get("hair", 0.0)
    breath = st.get("breath", 0.0)
    sway = st.get("sway", 0.0)
    headt = math.radians(st.get("head", 0.0))
    drop = st.get("drop", 0.0)
    col = st.get("col", (25, 37, 59))
    haircol = st.get("haircol", (13, 20, 34))

    x = cx + sway
    hip_y = ground - (52 - crouch * 10) * s
    torso = (38 + breath * 2.6 - drop * 2.6) * s
    hip = (x, hip_y)
    sh = (hip[0] + math.sin(lean) * torso, hip[1] - math.cos(lean) * torso)
    shw = 19.0 * s
    hipw = 12.0 * s
    hr = 9.4 * s
    head_c = (sh[0] + math.sin(lean + headt) * (5.5 * s + hr),
              sh[1] - math.cos(lean + headt) * (5.5 * s + hr) + drop * 1.8 * s)

    def bp(px, py):
        rx, ry = rot((px, py), -lean)
        return (hip[0] + rx, hip[1] + ry)

    bx0, by0 = cx - 96 * s, ground - 168 * s
    bw, bh = 192 * s, 182 * s
    m = Image.new("L", (int(bw * SS), int(bh * SS)), 0)
    md = ImageDraw.Draw(m)

    def MP(px, py):
        return ((px - bx0) * SS, (py - by0) * SS)

    def mline(p0, p1, r):
        md.line([MP(*p0), MP(*p1)], fill=255, width=max(2, int(round(r * 2 * SS))))
        for q in (p0, p1):
            a = MP(*q)
            rr = r * SS
            md.ellipse([a[0] - rr, a[1] - rr, a[0] + rr, a[1] + rr], fill=255)

    def mpoly(pts):
        md.polygon([MP(*px) for px in pts], fill=255)

    def mell(cx_, cy_, rx, ry):
        a = MP(cx_ - rx, cy_ - ry)
        b = MP(cx_ + rx, cy_ + ry)
        md.ellipse([a[0], a[1], b[0], b[1]], fill=255)

    # 바닥 그림자
    d.ell(x, ground + 1.6, 15 * s, 3.4 * s, fill=(120, 88, 50, 60))

    # --- 다리
    for side in (-1, 1):
        ankle = (x + side * 6.6 * s, ground - 3.0 * s)
        knee = (x + side * 4.2 * s + crouch * 11 * s, ground - (26 - crouch * 3.4) * s)
        hipj = (hip[0] + side * hipw * 0.75, hip[1] + 1)
        mline(hipj, knee, 6.2 * s)
        mline(knee, ankle, 5.2 * s)
        # 발
        fx = ankle[0] + side * 5.0 * s
        mline((ankle[0] - 2.0 * s, ground - 3.0 * s), (fx, ground - 3.0 * s), 4.2 * s)
        mell(fx, ground - 3.2 * s, 4.6 * s, 3.8 * s)

    # --- 몸통
    torso_pts = [bp(-shw, -torso + 1), bp(-shw + 3, -torso * 0.55), bp(-hipw - 1.0, 2),
                 bp(hipw + 1.0, 2), bp(shw - 3, -torso * 0.55), bp(shw, -torso + 1)]
    mpoly(torso_pts)
    mell(hip[0], hip[1] + 1, hipw + 1.4, 6.0 * s)

    # --- 목 + 머리
    mline((sh[0], sh[1] - 2), (head_c[0], head_c[1] + hr * 0.4), 4.2 * s)
    mell(head_c[0], head_c[1], hr, hr * 1.07)

    # --- 뒤통수 묶음 + 꼬리
    bx_ = head_c[0] - hr * 0.95
    by_ = head_c[1] - hr * 0.15
    mell(bx_, by_, hr * 0.46, hr * 0.46)
    hair_pts = []
    for k in range(2):
        ph = hair * (1.0 + k * 0.5) * 3.4 * s
        wav = math.sin(hair * 5.0 + k * 1.4) * 1.4 * s
        ox = bx_ - k * 1.6 * s
        pts = [(ox + 3.4 * s, by_ - 2.4 * s),
               (ox - 5.0 * s - ph * 0.6 + wav, by_ + 3.0 * s - ph * 1.2),
               (ox - 3.4 * s - ph * 0.5 + wav, by_ + 6.4 * s - ph * 0.7),
               (ox + 3.0 * s, by_ + 2.4 * s)]
        hair_pts.append(pts)
        mpoly(pts)

    # --- 팔
    def arm(shoulder, side, back=False):
        up_len, fore_len = 23 * s, 20 * s
        asym = 7.0 * side        # 좌우 비대칭
        a1 = math.radians(13 + arms * 100 + asym * arms) * side - lean
        p1 = (shoulder[0] + math.sin(a1) * up_len, shoulder[1] + math.cos(a1) * up_len)
        a2 = a1 + math.radians(arms * (18 - asym * 0.9)) * side
        p2 = (p1[0] + math.sin(a2) * fore_len, p1[1] + math.cos(a2) * fore_len)
        mline(shoulder, p1, 5.0 * s)
        mline(p1, p2, 4.2 * s)
        mell(p2[0], p2[1], 4.4 * s, 4.4 * s)

    arm(bp(-shw - 0.5, -torso + 5), -1)
    arm(bp(shw + 0.5, -torso + 5), 1)

    # --- 합성: 외곽선 + 채우기
    dil = m.filter(ImageFilter.MaxFilter(size=int(round(4.0 * SS)) + 1))
    X = int(round(bx0 * SS)) + M
    Y = int(round(by0 * SS)) + M
    img = d.im
    img.paste(Image.new("RGB", m.size, RIM), (X, Y), dil)
    img.paste(Image.new("RGB", m.size, col), (X, Y), m)

    # --- 머리카락 색
    for pts in hair_pts:
        d.poly(pts, fill=haircol)
    d.ell(bx_, by_, hr * 0.44, hr * 0.44, fill=haircol)
    # --- 스카프
    d.line([(sh[0] - 7.0 * s, sh[1] + 1.0), (sh[0] + 7.0 * s, sh[1] + 1.0)], ORANGE, 4.6 * s,
           cap=True)
    wx = hair
    d.poly([(sh[0] - 4.0 * s, sh[1] + 0.5 * s),
            (sh[0] - 11.0 * s - wx * 8.0 * s, sh[1] + 4.5 * s - wx * 13 * s),
            (sh[0] - 8.0 * s - wx * 7.0 * s, sh[1] + 9.0 * s - wx * 10 * s),
            (sh[0] - 1.4 * s, sh[1] + 4.0 * s)], fill=ORANGE)


# ==================================================================== 캡 · 표시창
def draw_cab(d, t, top, glow_on=1.0):
    bottom = top + CAB_H
    x0, x1 = CAB_X0, CAB_X1
    d.rect(x0 + 3, bottom + 3, x1 + 3, bottom + 16, fill=(0, 0, 0, 55), r=7)
    d.rect(x0, top, x1, bottom, fill=(58, 74, 100), r=10)
    d.rect(x0 + 2, top + 2, x1 - 2, bottom - 2, fill=(78, 95, 122), r=9)
    d.rect(x0, top, x1, bottom, outline=with_alpha(INK, 150), width=2.0, r=10)
    d.line([(x0 + 12, top + 3), (x1 - 12, top + 3)], with_alpha(CREAM, 110), 2.2)
    d.rect(x0 + 9, top + 9, x1 - 9, bottom - 7, fill=(246, 219, 176), r=5)
    for i in range(9):
        a = int(58 * (1 - i / 9.0) ** 1.5)
        d.rect(x0 + 9, top + 9 + i * 9, x1 - 9, top + 9 + (i + 1) * 9, fill=(255, 245, 216, a))
    d.rect(x0 + 9, top + 9, x1 - 9, bottom - 7, fill=(214, 158, 96, 30), r=5)
    lw = 0.7 + 0.3 * glow_on
    d.rect(x0 + 86, top + 11, x1 - 86, top + 18, fill=(255, 253, 240, int(255 * lw)), r=3)
    d.poly([(x0 + 84, top + 18), (x1 - 84, top + 18), (x1 - 56, bottom - 12), (x0 + 56, bottom - 12)],
           fill=(255, 246, 222, int(16 * lw)))
    d.rect(x0, top, x0 + 9, bottom, fill=(84, 101, 128), r=4)
    d.rect(x1 - 9, top, x1, bottom, fill=(84, 101, 128), r=4)
    # 손잡이
    d.line([(x1 - 18, top + 66), (x1 - 18, bottom - 30)], with_alpha((190, 150, 100), 190), 3.4)
    d.line([(x0 + 18, top + 66), (x0 + 18, bottom - 30)], with_alpha((190, 150, 100), 190), 3.4)
    # 바닥 + 문턱
    d.rect(x0 + 9, bottom - 13, x1 - 9, bottom - 6, fill=(150, 128, 100), r=2)
    d.rect(x0 + 9, bottom - 13, x1 - 9, bottom - 11, fill=(196, 172, 138), r=1)
    d.rect(x0 + 6, bottom - 3, x1 - 6, bottom + 2, fill=(42, 55, 78), r=2)
    # 도어 이음새
    d.line([(x0 + 58, top + 22), (x0 + 58, bottom - 14)], with_alpha(INK, 22), 1.4)
    d.line([(x1 - 58, top + 22), (x1 - 58, bottom - 14)], with_alpha(INK, 22), 1.4)
    # 지붕 히치
    d.rect(CAB_CX - 40, top - 13, CAB_CX + 40, top + 1, fill=(66, 82, 108), r=3)
    d.rect(CAB_CX - 40, top - 13, CAB_CX + 40, top + 1, outline=with_alpha(CREAM, 65), width=1.0,
           r=3)
    d.line([(x0, bottom), (x1, bottom)], with_alpha((0, 0, 0), 45), 2.0)


def draw_led(d, cx, top, t, floor_txt, color, blink_on=True):
    w, h = 96, 30
    x0 = cx - w / 2
    y0 = top - 13 - h - 6
    d.rect(x0, y0, x0 + w, y0 + h, fill=(13, 20, 33), r=6)
    d.rect(x0, y0, x0 + w, y0 + h, outline=with_alpha(CREAM, 55), width=1.2, r=6)
    if blink_on:
        d.text(cx, y0 + h / 2 + 1.5, floor_txt, 23, color, anchor="mm", bold=0.3,
               font=font_mono())
    d.line([(cx - 16, y0 + h), (cx - 16, top - 15)], with_alpha(CREAM, 60), 2.0)
    d.line([(cx + 16, y0 + h), (cx + 16, top - 15)], with_alpha(CREAM, 60), 2.0)


# ==================================================================== 기계 부품
def draw_sheave(d, cx, cy, r, ang, speed):
    d.ell(cx, cy, r, r, fill=(44, 59, 85), outline=with_alpha(CREAM, 70), width=1.6)
    d.ell(cx, cy, r - 5, r - 5, fill=(56, 73, 101), outline=with_alpha(CREAM, 26), width=1.0)
    for i in range(12):
        a = ang + i * math.pi / 6
        d.line([(cx + math.cos(a) * (r - 6), cy + math.sin(a) * (r - 6)),
                (cx + math.cos(a) * (r - 1.5), cy + math.sin(a) * (r - 1.5))],
               with_alpha(CREAM, 80), 1.6)
    d.ell(cx, cy, r * 0.40, r * 0.40, fill=(88, 106, 132), outline=with_alpha(CREAM, 50), width=1.2)
    for i in range(4):
        a = ang + i * math.pi / 2
        d.line([(cx + math.cos(a) * r * 0.18, cy + math.sin(a) * r * 0.18),
                (cx + math.cos(a) * r * 0.38, cy + math.sin(a) * r * 0.38)],
               with_alpha(CREAM, 55), 2.2)
    d.ell(cx, cy, 5, 5, fill=(28, 40, 62))
    if speed > 3:
        for i in range(3):
            a0 = math.degrees(ang) - 26 - i * 30
            d.arc(cx, cy, r + 6 + i * 4, r + 6 + i * 4, a0, a0 + 26,
                  with_alpha(CREAM, int(85 - i * 24)), 2.0)


def draw_governor(d, cx, cy, r, ang, locked_amt, flash):
    d.ell(cx, cy, r + 4, r + 4, fill=(24, 36, 56, 210))
    d.ell(cx, cy, r, r, fill=(70, 84, 108), outline=mix(CREAM, RED, flash, 90, 235), width=2.2)
    d.ell(cx, cy, r - 7, r - 7, fill=(32, 45, 68), outline=with_alpha(CREAM, 38), width=1.0)
    for i in range(6):
        a = ang + i * math.pi / 3
        d.line([(cx + math.cos(a) * 6, cy + math.sin(a) * 6),
                (cx + math.cos(a) * (r - 9), cy + math.sin(a) * (r - 9))],
               with_alpha(CREAM, 62), 1.8)
    d.ell(cx, cy, 4.4, 4.4, fill=(18, 28, 45))
    for sgn in (-1, 1):
        a = ang + sgn * 0.9
        px = cx + math.cos(a) * (r - 4)
        py = cy + math.sin(a) * (r - 4)
        d.ell(px, py, 4.2, 4.2, fill=mix(STEEL_L, RED, flash, 200, 250))
    if flash > 0.02:
        d.glow(cx, cy, r * 2.1, RED, int(140 * flash), 7)


def draw_counterweight(d, t, top, speed):
    x0, x1 = CW_X0, CW_X1
    h = 168
    y0, y1 = top, top + h
    d.rect(x0, y0, x1, y1, fill=(74, 90, 116), r=4)
    d.rect(x0, y0, x1, y1, outline=with_alpha(CREAM, 55), width=1.3, r=4)
    for i in range(7):
        py = y0 + 13 + i * 21
        d.rect(x0 + 5, py, x1 - 5, py + 15, fill=(104, 121, 148), r=2)
        d.line([(x0 + 5, py), (x1 - 5, py)], with_alpha(CREAM, 40), 1.0)
    for yy in (y0 + 8, y1 - 36):
        d.rect(x0 - 5, yy, x0 + 2, yy + 28, fill=(120, 136, 160), r=2)
        d.rect(x1 - 2, yy, x1 + 5, yy + 28, fill=(120, 136, 160), r=2)
    d.ell((x0 + x1) / 2, y1 - 9, 5, 5, fill=(140, 154, 176))
    if speed > 4:
        for i in range(3):
            d.line([(x0 - 12 - i * 9, y1 + 16 + i * 26), (x0 - 12 - i * 9, y1 + 56 + i * 26)],
                   with_alpha(CREAM, 55 - i * 14), 2.0)


def draw_machine_dyn(d, t, f, v):
    rot_a = (15.0 - f) * FH / 52.0
    # 1) 도르래 먼저
    draw_sheave(d, CAB_CX, 268, 52, rot_a, v)
    # 2) 로프 밴드 (도르래 위 -> 디플렉터 -> 카운터웨이트)
    band = []
    for k in range(10):
        a = math.radians(180 + k * 10)
        band.append((CAB_CX + math.cos(a) * 53, 268 + math.sin(a) * 53))
    for k in range(1, 9):
        band.append((CAB_CX + 20 + k * 24, 215 + 0.2 * k))
    for k in range(10):
        a = math.radians(270 + k * 10)
        band.append((665 + math.cos(a) * 26, 240 + math.sin(a) * 26))
    band.append((691, 320))
    d.line(band, (78, 94, 122), 7.0)
    d.line(band, (128, 145, 172), 2.6)
    # 3) 디플렉터
    dcx, dcy, dr = 665, 240, 25
    d.ell(dcx, dcy, dr, dr, fill=(50, 65, 91), outline=with_alpha(CREAM, 70), width=1.5)
    d.ell(dcx, dcy, dr - 8, dr - 8, fill=(32, 45, 70))
    ang = -rot_a * 2.0
    for i in range(6):
        a = ang + i * math.pi / 3
        d.line([(dcx + math.cos(a) * 5, dcy + math.sin(a) * 5),
                (dcx + math.cos(a) * (dr - 9), dcy + math.sin(a) * (dr - 9))],
               with_alpha(CREAM, 50), 1.6)
    d.ell(dcx, dcy, 4, 4, fill=(20, 31, 50))
    # 4) 카운터웨이트 로프
    for i in range(7):
        xx = 689 + (i - 3) * 2.4
        d.line([(xx, 268), (xx, 1500)], (66, 82, 110), 1.9)
    # 5) 조속기
    flash = 0.0
    if 2.25 < t < T_SNAP:
        flash = (0.30 + 0.70 * (0.5 + 0.5 * math.sin(2 * math.pi * 3.2 * (t - 2.25)))) * smoothstep(2.25, 2.9, t)
    elif T_SNAP <= t < T_CLAMP + 1.0:
        flash = max(0.0, 1.0 - (t - T_SNAP) / 3.0) * (0.75 + 0.25 * math.sin(2 * math.pi * 6 * t))
    lock = smoothstep(T_CLAMP - 0.02, T_CLAMP + 0.10, t)
    draw_governor(d, 585, 350, 27, rot_a * 1.6, lock, flash)


# ==================================================================== 케이블 · 입자
def draw_cables(d, t, cab_top):
    xs = [CAB_CX + (i - 3.5) * 4.6 for i in range(8)]
    y_sh = 320.0
    y_hitch = cab_top - 13
    if t < T_SNAP:
        ten = smoothstep(2.2, 3.45, t)
        for i, x in enumerate(xs):
            pts = []
            for k in range(10):
                s = k / 9.0
                yy = y_sh + (y_hitch - y_sh) * s
                wob = (0.5 + 3.6 * ten) * math.sin(2 * math.pi * (2.6 + 0.35 * i) * t + i * 0.8 + s * 1.8) * (s ** 1.3)
                pts.append((x + wob, yy))
            d.line(pts, (44, 58, 84), 2.6)
            d.line([(p[0] - 0.7, p[1]) for p in pts], with_alpha((200, 214, 232), 120), 0.9)
        d.rect(CAB_CX - 26, y_hitch - 8, CAB_CX + 26, y_hitch + 2, fill=(94, 110, 136), r=2)
        if ten > 0.6:
            sparks(d, t, T_SNAP - 1.35 + (t % 0.31) * 0, CAB_CX - 22, y_hitch + 30, 2, 41,
                   spread=0.45, life=0.26, size=1.6, grav=500)
    else:
        u = t - T_SNAP
        for i, x in enumerate(xs):
            y_end = y_sh + (y_hitch - y_sh) * math.exp(-u / 0.15) \
                    + 9 * math.exp(-2.4 * u) * math.sin(2 * math.pi * 3.4 * u - i * 0.42)
            amp = (9 + i * 1.1) * math.exp(-1.15 * u)
            pts = []
            m = 16
            for k in range(m + 1):
                s = k / m
                yy = y_sh + (y_end - y_sh) * s
                lat = amp * math.sin(2 * math.pi * 1.8 * u - 1.5 + s * 3.4 + i * 0.3) * (s ** 2.1)
                pts.append((x + lat, yy))
            d.line(pts, (44, 58, 84), 2.3)
            d.line([(p[0] - 0.7, p[1]) for p in pts], with_alpha((200, 214, 232), 85), 0.8)
        if u < 0.9:
            for i, x in enumerate(xs):
                ln = 28 * math.exp(-u / 0.25)
                d.line([(x, y_hitch), (x + 5 * math.sin(u * 22 + i), y_hitch + ln)],
                       (44, 58, 84), 2.2)


def sparks(d, t, birth, x, y, n, seed, spread=1.0, life=0.5, size=3.0,
           dir_lo=0.0, dir_hi=6.283, speed=(120, 380), grav=1000.0,
           c0=(255, 240, 176), c1=(240, 96, 34)):
    for i in range(n):
        rng = random.Random(seed * 977 + i * 31)
        ang = rng.uniform(dir_lo, dir_hi)
        sp = rng.uniform(*speed) * spread
        vx, vy = math.cos(ang) * sp, math.sin(ang) * sp
        lf = life * rng.uniform(0.55, 1.3)
        age = t - birth - rng.uniform(0.0, 0.05)
        if age < 0 or age > lf:
            continue
        px = x + vx * age
        py = y + vy * age + 0.5 * grav * age * age
        k = age / lf
        a = int(255 * (1 - k) ** 1.3)
        r = size * (0.35 + 0.85 * (1 - k)) * rng.uniform(0.7, 1.25)
        col = mix(c0, c1, k ** 0.7)
        tx = px - vx * 0.010
        ty = py - (vy + grav * age) * 0.010
        d.line([(tx, ty), (px, py)], with_alpha(col, int(a * 0.85)), max(1.0, r * 0.9))
        d.ell(px, py, r, r, fill=with_alpha(col, a))
        if r > 2.4:
            d.glow(px, py, r * 3.0, col, int(a * 0.28), 4)


def shock(d, t, birth, cx, cy, r0, r1, life=0.55, color=ORANGE, w=3.5):
    age = t - birth
    if age < 0 or age > life:
        return
    k = age / life
    r = r0 + (r1 - r0) * ease_out(k, 2.4)
    a = (1 - k) ** 1.7
    d.ell(cx, cy, r, r, outline=with_alpha(color, int(210 * a)), width=w * (1 - 0.55 * k))
    if k < 0.5:
        d.ell(cx, cy, r * 0.72, r * 0.72, outline=with_alpha(CREAM, int(120 * (1 - k * 2))), width=1.6)


def speed_streaks(d, t, f, v):
    if v < 0.4:
        return
    base = (15.0 - f) * FH
    for i in range(20):
        rng = random.Random(3300 + i)
        xx = rng.uniform(IX0 + 8, IX1 - 8)
        y0 = rng.uniform(SY0, SY1 - 60)
        y = SY0 + ((y0 - SY0 + base * 1.02 + t * 30) % (SY1 - SY0 - 40))
        ln = min(210.0, 14 + v * 14)
        a = int(min(120, 14 + v * 5.0))
        d.line([(xx, y), (xx, y + ln)], with_alpha((255, 250, 235), a), 1.9)


# ==================================================================== HUD · 배지
HUD_BOX = (762, 556, 1044, 910)     # x0, y0, x1, y1 — 1080 안쪽(오른쪽 여백 36)


def draw_hud(d, t, f, v):
    x0, y0, x1, y1 = HUD_BOX
    d.rect(x0 + 3, y0 + 5, x1 + 3, y1 + 5, fill=(120, 96, 60, 26), r=18)
    d.rect(x0, y0, x1, y1, fill=(253, 248, 236, 244), r=18)
    d.rect(x0, y0, x1, y1, outline=with_alpha(INK, 55), width=1.4, r=18)

    d.text(x0 + 22, y0 + 20, "속도", 20, with_alpha(INK, 150), anchor="la", bold=0.3)
    d.text(x1 - 22, y0 + 21, "SPEED", 14, with_alpha(INK, 85), anchor="ra", bold=0.1)
    col = INK if v < 8 else (RED if v > 12 else ORANGE)
    d.text(x0 + 20, y0 + 46, "%4.1f" % v, 62, col, anchor="la", bold=0.12, font=font_mono())
    d.text(x1 - 22, y0 + 90, "m/s", 22, with_alpha(INK, 140), anchor="rs", bold=0.2)

    gx0, gx1, gy = x0 + 22, x1 - 22, y0 + 132
    d.rect(gx0, gy, gx1, gy + 14, fill=(232, 222, 205, 255), r=7)
    frac = clamp(v / 26.0)
    if frac > 0.01:
        colf = mix(GREEN, ORANGE, clamp(frac * 2.2))
        colf = mix(colf, RED, clamp((frac - 0.45) * 2.0))
        d.rect(gx0, gy, gx0 + max(6, (gx1 - gx0) * frac), gy + 14, fill=with_alpha(colf, 235), r=7)
    for i in range(1, 4):
        xx = gx0 + (gx1 - gx0) * i / 4
        d.line([(xx, gy + 1), (xx, gy + 13)], with_alpha(INK, 45), 1.0)
    d.text(gx0, gy + 20, "0", 13, with_alpha(INK, 90), anchor="la")
    d.text(gx1, gy + 20, "26", 13, with_alpha(INK, 90), anchor="ra")

    d.line([(x0 + 20, y0 + 178), (x1 - 20, y0 + 178)], with_alpha(INK, 28), 1.1)

    d.text(x0 + 22, y0 + 192, "층", 20, with_alpha(INK, 150), anchor="la", bold=0.3)
    d.text(x1 - 22, y0 + 193, "FLOOR", 14, with_alpha(INK, 85), anchor="ra", bold=0.1)
    fl = int(round(clamp(f, 1, 15)))
    d.text(x0 + 20, y0 + 218, "%d" % fl, 54, INK, anchor="la", bold=0.15, font=font_mono())
    d.text(x0 + 20 + d.tlen("%d" % fl, 54, font_mono()) + 3, y0 + 264, "F", 24,
           with_alpha(INK, 145), anchor="ls", bold=0.25)

    if t < 2.2:
        st, sc = "정상 운행", (52, 104, 158)
    elif t < T_SNAP:
        st, sc = "이상 진동 감지", AMBER
    elif t < T_CLAMP:
        st, sc = "와이어 절단", RED
    elif t < 8.2:
        st, sc = "비상 제동", ORANGE
    else:
        st, sc = "안전 정지", GREEN
    cy = y0 + 306
    pulse = 0.55 + 0.45 * math.sin(2 * math.pi * (2.4 if t > 2.2 else 1.0) * t)
    if t > 8.2:
        pulse = 1.0
    d.ell(x0 + 32, cy + 12, 4.4, 4.4, fill=with_alpha(sc, int(255 * pulse)))
    d.text(x0 + 46, cy + 12, st, 22, with_alpha(sc, 255), anchor="lm", bold=0.35)
    if t > 8.2:
        # 체크
        d.line([(x1 - 46, cy + 12), (x1 - 40, cy + 19), (x1 - 26, cy + 2)],
               with_alpha(GREEN, 235), 3.0, cap=True)


def badge_width(d, main, sub="", size=26):
    tw = d.tlen(main, size)
    sw = d.tlen(sub, 13) if sub else 0
    return max(tw, sw) + 54


def draw_badge(d, x0, y0, main, sub, alpha, accent=ORANGE, leader=None, size=26,
               anchor_right=None):
    if alpha <= 0.01:
        return
    w = badge_width(d, main, sub, size)
    if anchor_right is not None:
        x0 = anchor_right - w
    h = 62 if sub else 50
    if leader:
        d.line(leader, with_alpha(INK, int(115 * alpha)), 1.3)
        d.ell(leader[-1][0], leader[-1][1], 3.6, 3.6, fill=with_alpha(accent, int(235 * alpha)))
        d.ell(leader[-1][0], leader[-1][1], 8.0, 8.0, outline=with_alpha(accent, int(90 * alpha)),
              width=1.4)
    d.rect(x0 + 2, y0 + 3, x0 + w + 2, y0 + h + 3, fill=(110, 88, 56, int(24 * alpha)), r=12)
    d.rect(x0, y0, x0 + w, y0 + h, fill=with_alpha((255, 250, 239), int(242 * alpha)), r=12)
    d.rect(x0, y0, x0 + w, y0 + h, outline=with_alpha(INK, int(52 * alpha)), width=1.2, r=12)
    d.rect(x0 + 11, y0 + 14, x0 + 16, y0 + h - 14, fill=with_alpha(accent, int(255 * alpha)), r=3)
    d.text(x0 + 29, y0 + (31 if sub else h / 2), main, size,
           with_alpha(INK, int(255 * alpha)), anchor="lm", bold=0.32)
    if sub:
        d.text(x0 + 29, y0 + 47, sub, 13, with_alpha(INK, int(118 * alpha)), anchor="lm", bold=0.1)


# ==================================================================== 자막 · 진행바 (actual 타임라인)
def _measure_lines(lines, size):
    """글자 크기(size)에서 각 줄의 폭(px, 1080 기준)."""
    fp = font_regular()
    try:
        f = ImageFont.truetype(fp, int(round(size * SS))) if fp else ImageFont.load_default()
        return [float(f.getlength(str(s))) / SS for s in lines]
    except Exception:
        return [0.0 for _ in lines]


def _truncate_to_fit(s, size, max_w):
    """max_w 안에 들어오게 줄 끝을 '…' 로 줄인다. (최소 크기에서도 넘칠 때만)"""
    s = str(s)
    if _measure_lines([s], size)[0] <= max_w:
        return s
    n = len(s)
    while n > 1:
        n -= 1
        cand = s[:n].rstrip() + "…"
        if _measure_lines([cand], size)[0] <= max_w:
            return cand
    return "…"


def fit_subtitle_lines(lines, size=SUB_SIZE, min_size=SUB_MIN_SIZE, max_panel=1000):
    """(자막 줄들, 글자 크기) — 너무 넓으면 글자를 줄이고, 최소 크기에서도 넘치면 '…' 로 자른다."""
    lines = [str(x) for x in (lines or []) if str(x or "").strip()]
    if not lines:
        return [], int(size)
    max_w = float(max_panel) - 90.0          # 패널 좌우 여백 45 씩
    sz = int(size)
    widths = _measure_lines(lines, sz)
    while sz > int(min_size) and max(widths) > max_w:
        sz -= 2
        widths = _measure_lines(lines, sz)
    if max(widths) > max_w:
        lines = [_truncate_to_fit(s, sz, max_w) for s in lines]
    return lines, sz


def subtitle_fit_size(lines, size=SUB_SIZE, min_size=SUB_MIN_SIZE, max_panel=1000):
    """가장 긴 자막 줄 + 좌우 여백(90)이 화면(1080) 안쪽 max_panel 에 들어오는 글자 크기."""
    return fit_subtitle_lines(lines, size, min_size, max_panel)[1]


def subtitle_metrics(lines, size=None):
    """자막 패널의 실제 폭·좌우 경계(1080 안쪽인지) — 시험·검수용."""
    raw = [str(x) for x in (lines or []) if str(x or "").strip()]
    if not raw:
        return {"size": 0, "maxLineWidth": 0.0, "panelWidth": 0.0,
                "left": 540.0, "right": 540.0, "fits": True, "lines": [], "truncated": False}
    if size:
        fitted, sz = raw, int(size)
    else:
        fitted, sz = fit_subtitle_lines(raw)
    w = max(_measure_lines(fitted, sz)) if fitted else 0.0
    pw = w + 90.0
    left = 540.0 - pw / 2.0
    right = 540.0 + pw / 2.0
    return {"size": sz, "maxLineWidth": round(w, 2), "panelWidth": round(pw, 2),
            "left": round(left, 2), "right": round(right, 2),
            "fits": bool(left >= 0.0 and right <= float(W)),
            "lines": fitted, "truncated": bool(fitted != raw)}


def beat_sub_window(tl, scene, i):
    """i번째 비트 자막이 보이는 actual 시각 구간 — 기준 비트 안쪽 여백을 비율대로 맞춘다."""
    beats = (scene or {}).get("beats") or []
    if i < 0 or i >= len(beats) or i >= tl.beats:
        return 0.0, 0.0
    a0, a1 = tl.actual_edges[i], tl.actual_edges[i + 1]
    n0, n1 = tl.nominal_edges[i], tl.nominal_edges[i + 1]
    ratio = (a1 - a0) / (n1 - n0) if n1 > n0 else 1.0
    pad = beats[i].get("sub_pad") or (0.04, 0.04)
    s = a0 + min(float(pad[0]) * ratio, 0.35 * (a1 - a0))
    e = a1 - min(float(pad[1]) * ratio, 0.25 * (a1 - a0))
    if e <= s:
        s, e = a0, a1
    return s, e


def draw_subs(d, t, tl, scene):
    beats = (scene or {}).get("beats") or []
    for i, b in enumerate(beats):
        if i >= tl.beats:
            break
        s, e = beat_sub_window(tl, scene, i)
        if not (s <= t <= e):
            continue
        lines = [str(x) for x in (b.get("sub") or []) if str(x or "").strip()]
        if lines:
            pass
        elif b.get("say"):
            lines = [str(b.get("say"))[:22], str(b.get("say"))[22:] if len(str(b.get("say"))) > 22 else ""]
            lines = [x for x in lines if x]
        if not lines:
            continue
        ai = smoothstep(s, s + 0.20, t)
        ao = 1 - smoothstep(e - 0.14, e, t)
        al = ai * ao
        rise = (1 - ai) * 10
        lines, size = fit_subtitle_lines(lines)
        lh = int(round(size * 55.0 / 42.0))
        wmax = max(d.tlen(x, size) for x in lines)
        pw = wmax + 90
        ph = lh * len(lines) + 34
        px = 540 - pw / 2
        py = 1726 - ph + rise
        d.rect(px + 2, py + 3, px + pw + 2, py + ph + 3, fill=(110, 88, 56, int(26 * al)), r=20)
        d.rect(px, py, px + pw, py + ph, fill=(253, 247, 234, int(230 * al)), r=20)
        d.rect(px, py, px + pw, py + ph, outline=with_alpha(INK, int(40 * al)), width=1.2, r=20)
        d.rect(px + 17, py + ph / 2 - 20, px + 23, py + ph / 2 + 20,
               fill=with_alpha(ORANGE, int(235 * al)), r=3)
        for i2, sline in enumerate(lines):
            d.text(540 + 4, py + 17 + lh * i2 + lh / 2, sline, size,
                   with_alpha(INK, int(255 * al)), anchor="mm", bold=0.28)


def draw_progress(d, t, tl):
    y = 1802
    d.line([(60, y), (1020, y)], with_alpha(INK, 34), 3.0)
    frac = clamp(t / max(tl.total, 1e-6))
    xw = 960 * frac
    d.line([(60, y), (60 + xw, y)], with_alpha(ORANGE, 235), 3.0)
    for i in range(1, tl.beats):
        bt = tl.actual_edges[i]
        x = 60 + 960 * clamp(bt / max(tl.total, 1e-6))
        d.line([(x, y - 7), (x, y + 7)], with_alpha(INK, 150 if t >= bt else 80), 1.6)
    d.ell(60 + xw, y, 4.5, 4.5, fill=with_alpha(ORANGE, 255))


# ==================================================================== 쐐기 브레이크
def draw_wedges(d, t, top):
    ext = smoothstep(6.11, 6.24, t)
    if ext <= 0:
        return
    cy = top + CAB_H * 0.60
    hot = clamp((t - 6.12) / 0.45) * (1 - smoothstep(7.2, 8.2, t))
    for side in (-1, 1):
        if side < 0:
            ox = lerp(CAB_X0 - 2, RAIL_L[0] + 8, ease_out(ext, 2.0))
            ix = ox + 30
        else:
            ox = lerp(CAB_X1 + 2, RAIL_R[1] - 8, ease_out(ext, 2.0))
            ix = ox - 30
        hw = 30
        pts = [(ox, cy - hw), (ox, cy + hw), (ix, cy + hw * 0.62), (ix, cy - hw * 0.62)]
        d.poly(pts, fill=(62, 76, 100))
        # 상단 하이라이트
        d.line([(ox + side * 2, cy - hw), (ix, cy - hw * 0.62)], with_alpha(CREAM, 90), 1.6)
        d.poly(pts, outline=with_alpha(CREAM, 110), width=1.4)
        # 마찰면 (달궈짐)
        fc = mix((150, 164, 186), (255, 176, 80), hot)
        d.line([(ox, cy - hw), (ox, cy + hw)], with_alpha(fc, 255), 5.0)
        if hot > 0.05:
            d.line([(ox, cy - hw * 0.9), (ox, cy + hw * 0.9)], with_alpha((255, 236, 190), int(200 * hot)), 2.0)
        for k in (-1, 1):
            d.ell((ox + ix) / 2 - side * 3, cy + k * 13, 3.0, 3.0, fill=(168, 182, 202))
        if ext > 0.75:
            d.glow(ox, cy, 40, ORANGE, int(130 * hot), 6)


def draw_brake_fx(d, t):
    cy = yfloor(cab_floor(t)) - CAB_H + CAB_H * 0.60
    for sx in (RAIL_L[0] + 8, RAIL_R[1] - 8):
        sparks(d, t, 6.17, sx, cy - 8, 14, int(sx), spread=1.1, life=0.55, size=3.0,
               dir_lo=1.9, dir_hi=4.4, speed=(120, 340), grav=780)
        sparks(d, t, 6.27, sx, cy + 4, 18, int(sx) + 3, spread=1.35, life=0.52, size=3.4,
               dir_lo=1.7, dir_hi=4.6, speed=(150, 460), grav=900)
        sparks(d, t, 6.42, sx, cy + 12, 9, int(sx) + 7, spread=1.0, life=0.42, size=2.5,
               dir_lo=2.0, dir_hi=4.2, speed=(100, 260), grav=820)
        shock(d, t, 6.25, sx, cy, 8, 100, life=0.55, color=(255, 196, 118), w=3.2)
        shock(d, t, 6.30, sx, cy, 6, 158, life=0.80, color=ORANGE, w=2.2)


# ==================================================================== 사람 상태
def person_state(t, f):
    tens = smoothstep(2.25, 3.45, t)
    fallk = smoothstep(T_SNAP, T_SNAP + 0.24, t)
    after = smoothstep(T_CLAMP + 0.15, T_CLAMP + 1.5, t)
    spike = smoothstep(T_CLAMP - 0.04, T_CLAMP + 0.06, t) * math.exp(-max(0.0, t - T_CLAMP) / 0.26)
    calm = smoothstep(8.6, 9.6, t) * (1 - smoothstep(11.3, 11.9, t))
    flutter = 0.5 + 0.5 * math.sin(2 * math.pi * 7.5 * t)

    if t < 8.4:
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * 0.42 * t - 0.4)
    else:
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * 0.30 * (t - 8.4) - 0.2)

    return {
        "breath": breath,
        "sway": (2.4 * math.sin(2 * math.pi * 0.23 * t)) * (1 - 0.4 * fallk),
        "crouch": clamp(0.10 * tens + 0.22 * fallk * (1 - after) + 0.95 * spike),
        "arms": clamp(0.04 + 0.10 * tens
                      + 0.92 * fallk * (1 - 0.90 * smoothstep(T_CLAMP + 0.10, T_CLAMP + 1.5, t))
                      + 0.20 * spike),
        "lean": -1.2 * tens - 2.6 * fallk * (1 - after) + 11.0 * spike,
        "head": -3.2 * fallk * (1 - 0.9 * after) + 13.0 * spike + 1.5 * tens,
        "hair": clamp(fallk * (1 - 0.88 * after) * (0.75 + 0.45 * flutter)),
        "float": 5.0 * fallk * (1 - 0.92 * after),
        "drop": 0.9 * calm,
        "col": (25, 37, 59),
        "haircol": (12, 19, 33),
    }


# ==================================================================== 엘리베이터 프레임
def _elev_frame(bg, t, tl, scene=None):
    tn = tl.warp(t)          # 화면 동작은 기준(nominal) 시각으로
    img = bg.copy()
    d = Dr(img)
    f = cab_floor(tn)
    v = cab_speed_ms(tn)
    top = yfloor(f) - CAB_H
    cabbot = top + CAB_H

    draw_machine_dyn(d, tn, f, v)

    safe = smoothstep(8.2, 9.2, tn)
    if safe > 0:
        d.glow(CAB_CX, top + CAB_H * 0.5, 245, GREEN, int(50 * safe), 10)

    cw_top = 1090.0 - (15.0 - f) * FH
    draw_counterweight(d, tn, cw_top, v)

    speed_streaks(d, tn, f, v)
    draw_cables(d, tn, top)

    if v > 3:
        for k in (3, 2, 1):
            off = min(64.0, v * 1.9) * k * 0.42
            a = int(62 / (k + 1))
            d.rect(CAB_X0, top - off, CAB_X1, cabbot - off, fill=(255, 246, 224, a), r=10)
            d.rect(CAB_X0, top - off, CAB_X1, cabbot - off, outline=(255, 250, 235, a + 30),
                   width=1.5, r=10)

    flick = 1.0
    if T_SNAP - 0.7 < tn < T_SNAP + 0.25:
        flick = 0.70 + 0.30 * (0.5 + 0.5 * math.sin(2 * math.pi * 17 * tn))
    draw_cab(d, tn, top, flick)
    st = person_state(tn, f)
    draw_person(d, CAB_CX, cabbot - 14 - st["float"], st, 1.40)

    if tn < 2.2:
        txt, col, blink = "15F", (255, 196, 96, 255), True
    elif tn < T_SNAP:
        txt, col = "!", (255, 92, 76, 255)
        blink = math.sin(2 * math.pi * 3.4 * (tn - 2.2)) > -0.25
    elif tn < T_CLAMP:
        txt, col, blink = "%dF" % int(round(clamp(f, 1, 15))), (255, 150, 90, 255), True
    elif tn < 8.2:
        txt, col, blink = "4F", (255, 176, 96, 255), math.sin(2 * math.pi * 5 * tn) > -0.5
    else:
        txt, col, blink = "4F", (110, 236, 176, 255), True
    draw_led(d, CAB_CX, top, tn, txt, col, blink)

    draw_wedges(d, tn, top)
    draw_brake_fx(d, tn)
    if tn >= T_SNAP:
        sparks(d, tn, T_SNAP, CAB_CX, top - 12, 28, 11, spread=1.0, life=0.68, size=3.3,
               dir_lo=0.1, dir_hi=3.0, speed=(180, 540), grav=1100)

    if 2.25 < tn < T_SNAP:
        k = smoothstep(2.25, 2.7, tn) * (1 - smoothstep(3.35, T_SNAP, tn))
        pul = 0.55 + 0.45 * math.sin(2 * math.pi * 3.2 * (tn - 2.25))
        d.rect(0, 0, W, H, fill=(206, 50, 42, int(13 * k * pul)))
    if T_SNAP <= tn < T_CLAMP:
        k = smoothstep(T_SNAP, T_SNAP + 0.4, tn)
        d.rect(0, 0, W, H, fill=(12, 18, 34, int(17 * k)))
    fl = smoothstep(6.23, 6.255, tn) * (1 - smoothstep(6.27, 6.46, tn))
    if fl > 0:
        d.rect(0, 0, W, H, fill=(255, 238, 214, int(30 * fl)))
    if tn > 8.4:
        k = smoothstep(8.4, 9.6, tn)
        d.rect(0, 0, W, H, fill=(255, 208, 150, int(10 * k)))

    draw_hud(d, tn, f, v)

    b1 = smoothstep(0.45, 0.95, tn) * (1 - smoothstep(1.94, 2.20, tn))
    draw_badge(d, 0, 414, "15층 · 8가닥 와이어", "SUSPENSION ROPES", b1,
               leader=[(762, 445), (CAB_CX + 44, yfloor(15) - CAB_H - 2)], size=26,
               anchor_right=1042)
    b2 = smoothstep(6.42, 6.90, tn) * (1 - smoothstep(8.10, 8.36, tn))
    draw_badge(d, 636, 1014, "쐐기 브레이크 작동", "GOVERNOR TRIP · 레일 고정", b2,
               leader=[(636, 1048), (RAIL_R[1] - 2, yfloor(4) - CAB_H + CAB_H * 0.60)], size=26)

    draw_subs(d, t, tl, scene)
    draw_progress(d, t, tl)

    dx, dy, zoom = camera(tn)
    cw_ = W * SS / zoom
    ch_ = H * SS / zoom
    cx = M + dx * SS + (W * SS - cw_) / 2
    cy = M + dy * SS + (H * SS - ch_) / 2
    box = (int(round(cx)), int(round(cy)), int(round(cx + cw_)), int(round(cy + ch_)))
    # v2.3.68 — SS=3 슈퍼샘플(3240×5760) → LANCZOS 1440×2560 (2K) : 글자 가장자리 계단·번짐 없음
    return img.crop(box).resize((CUTAWAY_OUT_W, CUTAWAY_OUT_H), Image.LANCZOS)


# ==================================================================== 소리 (0원 합성 SFX · numpy 필터)
def _fft_filter(x, sr, kind="band", lo=100.0, hi=None, order=3, zero_phase=False):
    """numpy 만으로 만드는 버터워스 크기 응답 필터(FFT · scipy 불필요 · 위상 0)."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    if n < 4:
        return x.copy()
    f = np.fft.rfftfreq(n, 1.0 / float(sr))
    fs = np.maximum(f, 1e-6)
    if kind == "high":
        mag = 1.0 / np.sqrt(1.0 + (float(lo) / fs) ** (2.0 * order))
    elif kind == "low":
        mag = 1.0 / np.sqrt(1.0 + (fs / float(lo)) ** (2.0 * order))
    else:
        mag = 1.0 / np.sqrt((1.0 + (float(lo) / fs) ** (2.0 * order))
                            * (1.0 + (fs / float(hi)) ** (2.0 * order)))
    if zero_phase:
        mag = mag ** 2
    return np.fft.irfft(np.fft.rfft(x) * mag, n)


def _sweep_tone(t, sr, f0, f1, t0, t1, envelope, amp=1.0):
    """t0~t1 사이 주파수 스윕 (위상 누적)."""
    n = len(t)
    f = np.full(n, float(f0), dtype=float)
    m = (t >= t0) & (t <= t1)
    if t1 > t0:
        f[m] = f0 * (f1 / f0) ** ((t[m] - t0) / (t1 - t0))
    f[t > t1] = f1
    ph = 2 * np.pi * np.cumsum(f) / sr
    return amp * np.sin(ph) * envelope


def _elev_sfx(sr=DEFAULT_SR):
    """엘리베이터 12초 기준 타임라인 SFX(순수 합성 · 0원) → (N,2) float.

    승인된 데모(`elev_demo/audio.py`)의 소리를 그대로 옮기되, scipy 대신 numpy FFT 필터를 씁니다.
    DC 제거 → 85Hz 4차 하이패스 → 피크 0.62(-4.1 dBFS) → 소프트 리미트 → 스테레오.
    """
    dur = 12.0
    n = int(round(sr * dur))
    t = np.arange(n) / float(sr)
    rng = np.random.default_rng(20261228)

    def smooth_env(t0, atk, dec):
        e = np.zeros(n)
        i0 = int(max(0, t0 * sr))
        i1 = int(min(n, (t0 + atk + dec * 5) * sr))
        if i1 <= i0:
            return e
        tt = t[i0:i1] - t0
        a = np.clip(tt / max(atk, 1e-4), 0, 1) ** 0.6
        d = np.exp(-np.clip(tt - atk, 0, None) / max(dec, 1e-4))
        e[i0:i1] = a * d
        return e

    def band_noise(lo, hi, order=4, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "band", lo, hi, order, zero_phase=False)

    def lp_noise(hi, order=3, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "low", hi, None, order, zero_phase=False)

    def hp_noise(lo, order=3, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "high", lo, None, order, zero_phase=False)

    def tone(f, envelope, amp=1.0, phase=0.0):
        return amp * np.sin(2 * np.pi * f * t + phase) * envelope

    mix = np.zeros(n)

    # ── 1. 실내 정숙음 (전 구간, 아주 작게)
    amb = (0.020 * np.sin(2 * np.pi * 100 * t)
           + 0.011 * np.sin(2 * np.pi * 150 * t + 1.1)
           + 0.007 * np.sin(2 * np.pi * 250 * t + 2.0))
    amb *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.13 * t)
    amb *= np.clip((1 - smooth_env(4.2, 0.01, 0.35) * 0.55), 0, 1)   # 급강하 중 살짝 눌림
    amb *= np.clip(smooth_env(0.0, 0.4, 40.0), 0, 1)
    amb *= np.clip(1 - smooth_env(10.9, 0.02, 0.30), 0, 1)
    mix += amb * 2.4
    mix += 0.032 * band_noise(120, 620) * np.clip(smooth_env(0.0, 0.6, 30.0), 0, 1)

    # ── 2. 모터 험 (탑승~이상징후)
    hum_env = np.clip(smooth_env(0.0, 0.5, 12.0), 0, 1) * np.clip(1 - smooth_env(3.42, 0.02, 0.10), 0, 1)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 6.2 * t)
    for f, a in ((200, 0.082), (300, 0.050), (400, 0.030), (600, 0.014)):
        mix += tone(f * 1.0, hum_env * vib, a)

    # ── 3. 미세 크리크 (탑승 중)
    for t0, amp in ((1.15, 0.085), (1.92, 0.070)):
        e = smooth_env(t0, 0.02, 0.07)
        nz = band_noise(300, 900)
        mix += amp * nz * e * 0.55
        mix += 0.040 * tone(430, e) + 0.028 * tone(645, e)

    # ── 4. 장력 라이저 (2.25 ~ 3.50)
    rz = np.clip((t - 2.25) / (3.50 - 2.25), 0, 1)
    rz_env = (rz ** 1.7) * np.clip(1 - np.clip((t - 3.48) / 0.03, 0, 1), 0, 1)
    riser = band_noise(280, 1500, 3)
    mix += 0.155 * riser * rz_env
    mix += 0.058 * _sweep_tone(t, sr, 300, 900, 2.25, 3.5, rz_env)
    creak_w = np.sign(np.sin(2 * np.pi * 92 * t)) * 0.5 + rng.normal(0, 0.4, n)
    creak = band_noise(180, 900, 3, white=creak_w)
    mix += 0.048 * creak * rz_env * (0.6 + 0.4 * np.sin(2 * np.pi * 3.1 * t))

    # ── 5. 와이어 절단 (3.50)
    e = smooth_env(3.50, 0.0015, 0.11)
    mix += 0.55 * hp_noise(1100) * e * 0.7
    mix += 0.30 * band_noise(2200, 9000) * e * 0.5
    # 금속 트왕
    for f, a, d in ((640, 0.16, 0.24), (985, 0.12, 0.20), (1490, 0.09, 0.16),
                    (2230, 0.06, 0.12), (3120, 0.04, 0.09)):
        mix += tone(f, smooth_env(3.502, 0.002, d), a)
    # 몸통 타격
    mix += _sweep_tone(t, sr, 150, 82, 3.50, 3.57, smooth_env(3.505, 0.004, 0.09), 0.28)

    # ── 6. 케이블 채찍 (3.55~3.9)
    mix += _sweep_tone(t, sr, 1500, 260, 3.56, 3.86, smooth_env(3.56, 0.01, 0.09), 0.075)

    # ── 7. 추락 와우 (3.56 ~ 6.23)
    fw = np.clip((t - 3.56) / 1.2, 0, 1)
    fw_env = (np.clip((t - 3.56) / 0.25, 0, 1) ** 0.7
              * np.clip(1 - np.clip((t - 6.20) / 0.06, 0, 1), 0, 1))
    whoosh_n = band_noise(200, 2400, 2)
    mix += 0.36 * whoosh_n * fw_env * (0.45 + 0.55 * fw)
    mix += 0.070 * hp_noise(3000) * fw_env * (0.3 + 0.7 * fw)
    # 저역 럼블 (속도에 따라 커짐)
    rum = 0.048 * np.sin(2 * np.pi * 92 * t) + 0.034 * np.sin(2 * np.pi * 124 * t + 0.8)
    rum *= fw_env * (0.5 + 0.5 * fw) * (0.85 + 0.15 * np.sin(2 * np.pi * 9.0 * t))
    mix += rum
    # 하강 톤
    mix += 0.085 * _sweep_tone(t, sr, 560, 120, 3.6, 6.2, fw_env ** 0.8)

    # ── 8. 브레이크 스크리치 (6.13 ~ 6.26)
    sc = np.clip((t - 6.13) / 0.05, 0, 1) * np.clip(1 - np.clip((t - 6.245) / 0.02, 0, 1), 0, 1)
    flut = 0.55 + 0.45 * np.sin(2 * np.pi * 46 * (t - 6.13))
    mix += 0.095 * band_noise(1650, 2100, 4) * sc * flut
    mix += 0.070 * band_noise(2500, 3200, 4) * sc * flut

    # ── 9. 클램프 "콱" (6.24)
    mix += _sweep_tone(t, sr, 120, 70, 6.24, 6.44, smooth_env(6.242, 0.004, 0.13), 0.55)
    mix += 0.42 * hp_noise(1400) * smooth_env(6.242, 0.002, 0.05) * 0.6
    for f, a, d in ((415, 0.16, 0.35), (690, 0.13, 0.30), (1130, 0.10, 0.24),
                    (1770, 0.07, 0.18), (2640, 0.045, 0.12)):
        mix += tone(f, smooth_env(6.245, 0.003, d), a)
    # 금속 신음
    mix += 0.055 * tone(118, smooth_env(6.26, 0.02, 0.45)) * (0.9 + 0.1 * np.sin(2 * np.pi * 4 * t))
    # 서보 감속
    mix += 0.045 * _sweep_tone(t, sr, 640, 460, 6.30, 7.10, smooth_env(6.30, 0.04, 0.35))
    # 리바운드 두 번
    mix += _sweep_tone(t, sr, 110, 78, 6.73, 6.86, smooth_env(6.735, 0.004, 0.08), 0.22)
    mix += 0.09 * tone(880, smooth_env(6.74, 0.003, 0.10))
    mix += _sweep_tone(t, sr, 104, 76, 7.02, 7.14, smooth_env(7.025, 0.004, 0.07), 0.13)
    mix += 0.05 * tone(760, smooth_env(7.03, 0.003, 0.08))

    # ── 10. 안전 차임 (8.30)
    for f, a, d, t0 in ((659.3, 0.150, 0.95, 8.30), (987.8, 0.095, 0.80, 8.30),
                        (1318.5, 0.050, 0.55, 8.30), (659.3, 0.070, 0.70, 8.62)):
        mix += tone(f, smooth_env(t0, 0.012, d), a)

    # ── 11. 안도 한숨 (8.6 ~ 9.9)
    br = smooth_env(8.62, 0.28, 0.55)
    breath = band_noise(220, 1100, 3)
    mix += 0.080 * breath * br * (0.75 + 0.25 * np.sin(2 * np.pi * 2.2 * (t - 8.6)))

    # ── 마무리 페이드아웃
    fade = np.clip((dur - t) / 0.55, 0, 1) ** 1.4
    mix *= fade
    mix *= np.clip(t / 0.02, 0, 1)

    # ── 후처리: DC 제거 -> 85Hz 4차 하이패스(영위상) -> 피크 리미트
    mix -= mix.mean()
    mix = _fft_filter(mix, sr, "high", SFX_HP_HZ, None, 4, zero_phase=True)
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * PEAK_TARGET
    # 부드러운 리미팅 (혹시 남은 피크)
    mix = np.tanh(mix * 1.02) / np.tanh(1.02)
    mix *= PEAK_TARGET / max(float(np.max(np.abs(mix))), 1e-9)

    # 스테레오: 본체는 모노, 아주 미세한 폭(0.4ms)
    dd = int(0.0004 * sr)
    R = mix.copy()
    if dd > 0:
        R[dd:] = 0.86 * mix[dd:] + 0.14 * mix[:-dd]
    return np.stack([mix, R], axis=1)


def synth_sfx(scene, sr=DEFAULT_SR):
    """장면의 기준 타임라인 SFX → (N,2) float. 장면에 'sfx' 가 없으면 빈 무음."""
    fn = (scene or {}).get("sfx")
    if callable(fn):
        out = np.asarray(fn(int(sr)), dtype=np.float64)
        if out.ndim == 1:
            out = np.stack([out, out], axis=1)
        return out
    n = int(round(float((scene or {}).get("nominal") or 12.0) * sr))
    return np.zeros((n, 2), dtype=np.float64)


def warp_audio(audio, tl, sr=DEFAULT_SR):
    """기준 타임라인 소리 → actual 타임라인 길이로 비트별 리샘플(장면과 소리 싱크 유지)."""
    a = np.asarray(audio, dtype=np.float64)
    if a.ndim == 1:
        a = np.stack([a, a], axis=1)
    n = int(round(tl.total * sr))
    ch = a.shape[1]
    out = np.zeros((n, ch), dtype=np.float64)
    for i in range(tl.beats):
        n0 = int(round(tl.nominal_edges[i] * sr))
        n1 = int(round(tl.nominal_edges[i + 1] * sr))
        a0 = int(round(tl.actual_edges[i] * sr))
        a1 = min(n, int(round(tl.actual_edges[i + 1] * sr)))
        seg = a[max(0, n0):min(len(a), n1)]
        if len(seg) < 2 or a1 <= a0:
            continue
        src = np.linspace(0.0, float(len(seg) - 1), max(1, a1 - a0))
        for c in range(ch):
            out[a0:a1, c] = np.interp(src, np.arange(len(seg)), seg[:, c])
    return out


def load_voice_wav(path, sr=DEFAULT_SR):
    """WAV(16bit 권장) → 모노 float 배열(sr 로 리샘플)."""
    with wave.open(path, "rb") as w:
        ch = w.getnchannels()
        sw = w.getsampwidth()
        fr = w.getframerate()
        nf = w.getnframes()
        raw = w.readframes(nf)
    if sw == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif sw == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    elif sw == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError("unsupported wav sample width %s" % sw)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if fr != sr and len(a) > 1:
        idx = np.linspace(0.0, float(len(a) - 1), int(round(len(a) * float(sr) / fr)))
        a = np.interp(idx, np.arange(len(a)), a)
    return a


def place_voice(tl, voices, sr=DEFAULT_SR, lead=NARR_LEAD, first_lead=NARR_FIRST_LEAD):
    """비트별 성우 음성 → actual 타임라인 전체 길이의 모노 배열(비트 시작 + lead 초에 배치)."""
    n = int(round(tl.total * sr))
    out = np.zeros(n, dtype=np.float64)
    offs = voice_offsets(tl, lead=lead, first_lead=first_lead)
    for i, v in enumerate(voices or []):
        if v is None or i >= len(offs):
            continue
        a = int(round(offs[i] * sr))
        if a >= n:
            continue
        vv = np.asarray(v, dtype=np.float64)
        b = min(n, a + len(vv))
        out[a:b] += vv[:b - a]
    return out


def _db(x):
    return 20.0 * math.log10(max(float(x), 1e-12))


def audio_stats(stereo, sr=DEFAULT_SR):
    """피크 · RMS · DC · 80Hz 아래 에너지 비율 · 클리핑 개수."""
    x = np.asarray(stereo, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    mono = x.mean(axis=1)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    rms = float(np.sqrt(np.mean(mono ** 2))) if len(mono) else 0.0
    dc = float(mono.mean()) if len(mono) else 0.0
    lf = 0.0
    if len(mono) > 16:
        P = np.abs(np.fft.rfft(mono)) ** 2
        f = np.fft.rfftfreq(len(mono), 1.0 / float(sr))
        tot = float(P.sum()) or 1e-12
        lf = float(P[f < 80.0].sum() / tot)
    clipped = int(np.sum(np.abs(x) >= 0.999))
    return {"peak": round(peak, 5), "peakDbfs": round(_db(peak), 2),
            "rmsDbfs": round(_db(rms), 2), "dc": round(dc, 8),
            "lf80Ratio": round(lf, 6), "clipped": clipped,
            "seconds": round(len(mono) / float(sr), 3), "sr": int(sr)}


def mix_voice_sfx(sfx, voice, sr=DEFAULT_SR, sfx_gain=SFX_UNDER_GAIN, voice_rms=VOICE_RMS_TARGET,
                  duck=VOICE_DUCK, peak_target=PEAK_TARGET, hp_sfx=SFX_HP_HZ):
    """성우 + 85Hz 하이패스 SFX → 클리핑 0 · DC 0 믹스. 반환 (mix(N,2), stats)."""
    sfx = np.asarray(sfx, dtype=np.float64)
    if sfx.ndim == 1:
        sfx = np.stack([sfx, sfx], axis=1)
    n = sfx.shape[0]
    v = np.asarray(voice, dtype=np.float64)
    if v.ndim > 1:
        v = v.mean(axis=1)
    if len(v) < n:
        v = np.pad(v, (0, n - len(v)))
    elif len(v) > n:
        v = v[:n]
    # 음성: 활성 구간 RMS 정규화
    vmax = float(np.max(np.abs(v))) if len(v) else 0.0
    if vmax > 1e-9:
        act = v[np.abs(v) > 0.05 * vmax]
        cur = float(np.sqrt(np.mean(act ** 2))) if len(act) else 0.0
        if cur > 1e-9:
            v = v * (float(voice_rms) / cur)
    # 말하는 동안의 음성 활동 엔벨로프(40ms 이동평균) → SFX 더킹
    w = max(1, int(sr * 0.04))
    env = np.convolve(np.abs(v), np.ones(w) / w, mode="same") if len(v) else np.zeros(n)
    top = float(env.max()) if len(env) else 0.0
    if top > 1e-9:
        env = np.clip(env / top, 0.0, 1.0)
    # SFX 다시 85Hz 하이패스(>=85Hz) + 더킹 + 낮은 게인
    sfx2 = np.empty_like(sfx)
    for c in range(sfx.shape[1]):
        sfx2[:, c] = _fft_filter(sfx[:, c], sr, "high", float(hp_sfx), None, 4, zero_phase=True)
    sfx2 *= float(sfx_gain) * (1.0 - float(duck) * env)[:, None]
    mix = sfx2 + v[:, None]
    mix -= mix.mean(axis=0, keepdims=True)                 # DC 제거
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 1e-9:
        mix *= float(peak_target) / peak                  # 최종 피크 0.62(-4.1 dBFS) 로 맞춤 — 클리핑 0
    stats = audio_stats(mix, sr)
    stats["voiceRmsDbfs"] = round(_db(float(np.sqrt(np.mean(v ** 2)))) if len(v) else -120.0, 2)
    stats["sfxBedRmsDbfs"] = audio_stats(sfx2, sr)["rmsDbfs"]
    stats["sfxGain"] = float(sfx_gain)
    stats["duck"] = float(duck)
    stats["highpassHz"] = float(hp_sfx)
    return mix, stats


def write_wav(path, stereo, sr=DEFAULT_SR):
    """(N,2) float → 16bit PCM WAV (48kHz · 클리핑 0)."""
    x = np.asarray(stereo, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    pcm = (np.clip(x, -0.999, 0.999) * 32767.0).astype(np.int16)
    util.ensure_dir(os.path.dirname(os.path.abspath(path)))
    with wave.open(path, "wb") as w:
        w.setnchannels(pcm.shape[1])
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())
    return path


# ==================================================================== 장면 등록부
SCENES = {}


def register_scene(spec):
    """장면 등록 — spec: {id, label, header, episode, headline, nominal, beats, make_bg, frame, sfx, ...}."""
    if not isinstance(spec, dict):
        raise ValueError("scene spec must be a dict")
    sid = str(spec.get("id") or "").strip().lower()
    if not sid:
        raise ValueError("scene spec.id is required")
    if not callable(spec.get("make_bg")) or not callable(spec.get("frame")):
        raise ValueError("scene spec needs make_bg(scene) and frame(bg, t, tl, scene)")
    spec = dict(spec)
    spec["id"] = sid
    SCENES[sid] = spec
    return spec


def get_scene(scene_id=None):
    """장면 id → spec. 비면 기본 장면, 모르는 id 면 None."""
    sid = str(scene_id or "").strip().lower()
    if not sid:
        return SCENES.get(DEFAULT_SCENE)
    return SCENES.get(sid)


def list_scenes():
    return sorted(SCENES.keys())


def build_bg(scene):
    """장면 배경 그림(한 번 만들어 모든 프레임에서 복사)."""
    return scene["make_bg"](scene)


def render_frame(scene, bg, t, tl=None):
    """actual t 초의 1440×2560 프레임(PIL RGB · v2.3.68 2K). tl 이 없으면 기준 타임라인 그대로."""
    # 장면 frame() 은 SS=3 슈퍼샘플 캔버스에서 1080×1920 좌표로 그린 뒤 1440×2560 으로 내려 준다.
    if tl is None:
        e = nominal_edges(scene)
        tl = Timeline(e, e)
    return scene["frame"](bg, float(t), tl, scene)


# ---------------- 장면 1: 엘리베이터 추락 · 비상브레이크 ----------------
_ELEV_BEATS = [
    {"id": "board", "start": 0.0, "end": 2.2,
     "sub": ["15층, 8가닥 와이어에", "매달린 엘리베이터"],
     "say": "15층, 여덟 가닥 와이어에 매달린 엘리베이터.",
     "sub_pad": (0.20, 0.04)},
    {"id": "warn", "start": 2.2, "end": 3.5,
     "sub": ["갑자기 케이블이 흔들리고,", "경고등이 켜집니다"],
     "say": "갑자기 케이블이 흔들리고, 경고등이 켜집니다.",
     "sub_pad": (0.04, 0.04)},
    {"id": "snap", "start": 3.5, "end": 6.2,
     "sub": ["와이어가 끊어지며,", "순식간에 추락합니다!"],
     "say": "와이어가 끊어지며, 순식간에 추락합니다!",
     "sub_pad": (0.04, 0.04)},
    {"id": "catch", "start": 6.2, "end": 8.2,
     "sub": ["바로 그때, 조속기와", "쐐기 브레이크가 레일을 콱 잡습니다!"],
     "say": "바로 그때, 조속기와 쐐기 브레이크가 레일을 콱 잡습니다!",
     "sub_pad": (0.04, 0.04)},
    {"id": "safe", "start": 8.2, "end": 12.0,
     "sub": ["8가닥이 다 끊겨도,", "이렇게 안전하게 멈춥니다."],
     "say": "여덟 가닥이 다 끊겨도, 이렇게 안전하게 멈춥니다.",
     "sub_pad": (0.04, 0.16)},
]

ELEVATOR_SCENE = register_scene({
    "id": "elevator_safety_drop",
    "label": "엘리베이터 추락 · 비상브레이크",
    "header": "승강기 안전 원리",
    "episode": "EP. 01",
    "headline": "케이블이 끊어진 순간",
    "nominal": 12.0,
    "beats": _ELEV_BEATS,
    "make_bg": _elev_bg,
    "frame": _elev_frame,
    "sfx": _elev_sfx,
    "default_title": "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts",
    "default_description": (
        "15층 엘리베이터가 추락하는 순간, 8가닥 와이어가 모두 끊겨도 승객을 살리는 장치는 따로 있습니다.\n"
        "조속기가 과속을 감지해 레일을 움켜쥐는 '쐐기 브레이크'의 원리를 9:16 단면도 애니메이션으로 그렸습니다.\n\n"
        "구독과 좋아요는 더 좋은 원리 영상을 만드는 데 큰 힘이 됩니다.\n"
        "#Shorts #엘리베이터 #승강기 #안전장치 #원리\n\n" + AI_DISCLOSURE
    ),
    "tags": ["엘리베이터", "승강기", "비상브레이크", "조속기", "쐐기 브레이크", "안전장치",
             "원리", "알고보면", "Shorts"],
})


# ==================================================================== 영상 렌더
def with_ai_disclosure(desc):
    """v2.3.68 — 설명란 끝에 AI 합성 표시 문구를 기본으로 붙인다(이미 있으면 그대로).

    유튜브 가이드(변형/합성 콘텐츠 표시) + youtube_upload.validate_metadata 의
    '설명란에 AI 그림·합성 사실 표시가 없습니다' 경고를 없앤다.
    """
    d = str(desc or "").strip()
    if AI_DISCLOSURE in d or "AI 합성 음성" in d:
        return d
    if not d:
        return AI_DISCLOSURE
    return d + "\n\n" + AI_DISCLOSURE


def _no_window_kwargs():
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000      # CREATE_NO_WINDOW
    return kw


def render_video(scene, bg, tl, mp4_path, wav_path, ffmpeg, fps=FPS, crf=CRF, preset=PRESET,
                 total_seconds=None, log=None, tune=TUNE, sharpen=UNSHARP):
    """프레임을 ffmpeg 파이프로 흘려 1440×2560(2K) @ fps · AAC wav 포함 mp4 로 굽는다.

    v2.3.68 — CRF 15 · preset slow · tune animation · High@5.1 · bt709 · unsharp 3:3:0.35 · yuv420p.
    """
    log = log or (lambda *_: None)
    total = float(total_seconds if total_seconds is not None else tl.total)
    nframes = max(1, int(round(total * fps)))
    util.ensure_dir(os.path.dirname(os.path.abspath(mp4_path)))
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (CUTAWAY_OUT_W, CUTAWAY_OUT_H),
        "-r", str(fps),
        "-i", "-",
        "-i", wav_path,
        "-vf", str(sharpen),
        "-c:v", "libx264", "-preset", str(preset), "-tune", str(tune), "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", str(X264_LEVEL),
        "-g", str(int(fps) * 2), "-bf", "2",
    ] + list(COLOR_TAGS) + [
        "-c:a", "aac", "-b:a", AUDIO_BITRATE, "-ar", str(DEFAULT_SR),
        "-shortest", "-movflags", "+faststart", mp4_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, **_no_window_kwargs())
    last_pct = -1
    try:
        for i in range(nframes):
            t = i / float(fps)
            im = render_frame(scene, bg, t, tl)
            if im.size != (CUTAWAY_OUT_W, CUTAWAY_OUT_H):
                im = im.resize((CUTAWAY_OUT_W, CUTAWAY_OUT_H), Image.LANCZOS)
            if im.mode != "RGB":
                im = im.convert("RGB")
            proc.stdin.write(im.tobytes())
            pct = int(100 * (i + 1) / nframes)
            if pct >= last_pct + 20 or i == nframes - 1:
                last_pct = pct
                log("그리는 중 %d%% (%d/%d 프레임)" % (pct, i + 1, nframes))
        proc.stdin.close()
    except Exception:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.kill()
        except Exception:
            pass
        raise
    err = ""
    if proc.stderr:
        try:
            err = proc.stderr.read().decode("utf-8", "replace")
        finally:
            try:
                proc.stderr.close()
            except Exception:
                pass
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg 실패(rc=%s): %s" % (rc, err.strip()[:300]))
    size = os.path.getsize(mp4_path) if os.path.isfile(mp4_path) else 0
    secs = round(nframes / float(fps), 3)
    kbps = round((size * 8.0 / 1000.0 / secs), 1) if secs > 0 else 0.0
    return {"frames": nframes, "seconds": secs, "bytes": size,
            "bitrateKbps": kbps,
            "width": CUTAWAY_OUT_W, "height": CUTAWAY_OUT_H, "fps": fps, "crf": str(crf),
            "preset": str(preset), "tune": str(tune), "level": str(X264_LEVEL),
            "pixFmt": "yuv420p", "sharpen": str(sharpen), "grain": bool(GRAIN),
            "supersample": int(SS), "colorspace": "bt709"}


def make_contact_sheet(scene, bg, tl, out_jpg, times=None, tile=(360, 640), cols=3, quality=85):
    """대표 6컷 콘택트시트(3×2) — 검수·미리보기용."""
    total = tl.total
    if times is None:
        times = [total * f for f in SHEET_FRACTIONS]
    ims = [render_frame(scene, bg, min(max(0.0, float(t)), max(0.0, total - 1e-3)), tl)
           for t in times]
    rows = int(math.ceil(len(ims) / float(cols)))
    sheet = Image.new("RGB", (tile[0] * cols, tile[1] * rows), (20, 24, 32))
    for i, im in enumerate(ims):
        th = im.resize(tile, Image.LANCZOS)
        sheet.paste(th, ((i % cols) * tile[0], (i // cols) * tile[1]))
    util.ensure_dir(os.path.dirname(os.path.abspath(out_jpg)))
    sheet.save(out_jpg, quality=int(quality))
    return {"path": out_jpg, "times": [round(float(t), 3) for t in times],
            "width": sheet.width, "height": sheet.height, "bytes": os.path.getsize(out_jpg)}


# ==================================================================== 원격 명령 (cutaway_shorts)
def _version():
    try:
        from . import version as v
        return str(getattr(v, "VERSION", "") or "")
    except Exception:
        return ""


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _safe_name(s):
    return re.sub(r"[^0-9A-Za-z가-힣_.-]+", "_", str(s or "").strip())[:90] or "cutaway"


def _fail(code, message, key=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": key, "topics": []}


def validate(cmd):
    """cutaway_shorts 명령 검증 → {ok, code, error, scene, action, publishMode, publishAt}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — cutaway_shorts 명령이 아닙니다"}
    sid = str(cmd.get("scene") or DEFAULT_SCENE).strip().lower()
    if not get_scene(sid):
        return {"ok": False, "code": "unknown_scene",
                "error": "unknown_scene — '%s' 장면이 없습니다 (가능: %s)"
                         % (sid[:40], ", ".join(list_scenes()))}
    pm = str(cmd.get("publishMode") or "").strip().lower() or "youtube_unlisted"
    if pm in ("local", "none", "로컬", "저장만"):
        action = "local"
    else:
        try:
            from . import remote_upload as ru
            action = ru.publish_action(pm)
        except Exception:
            action = {"youtube_unlisted": "unlisted", "unlisted": "unlisted", "public": "public",
                      "youtube_public": "public", "youtube_schedule": "scheduled",
                      "scheduled": "scheduled"}.get(pm, "")
    if not action:
        return {"ok": False, "code": "unsupported_publish_mode",
                "error": "unsupported_publish_mode — publishMode 는 youtube_unlisted · "
                         "youtube_schedule · public · local 중 하나여야 합니다 (받은 값: %s)" % (pm or "없음")}
    if action != "local" and cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 업로드는 upload:true 를 명시해야 실행합니다 (안전 가드). "
                         "로컬 파일만 만들려면 publishMode: local"}
    publish_at = str(cmd.get("publishAt") or "").strip()[:40]
    if action == "scheduled" and not publish_at:
        return {"ok": False, "code": "publish_at_missing",
                "error": "publish_at_missing — youtube_schedule 은 publishAt(예약 시각)이 필요합니다"}
    return {"ok": True, "code": "", "error": "", "scene": sid, "action": action,
            "publishMode": pm, "publishAt": publish_at}


def ledger_path(base=None):
    return os.path.join(base or getattr(util, "BASE", os.getcwd()), LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    return d if isinstance(d, dict) else {}


def record_ledger(key, entry, path=None):
    p = path or ledger_path()
    d = load_ledger(p)
    d[str(key)] = entry
    try:
        util.write_json(p, d)
    except Exception:
        pass
    return d


def report_markdown(rep):
    r = rep if isinstance(rep, dict) else {}
    tl = r.get("timeline") or {}
    au = r.get("audio") or {}
    up = r.get("upload") or {}
    L = ["# 🎬 컷어웨이 쇼츠 — %s" % str(r.get("title") or r.get("id") or ""), "",
         "- 만든 때: %s · 버전 v%s · **추가 유료 비용 0원**" % (r.get("created") or "", r.get("version") or ""),
         "- 장면: `%s` (%s)" % (r.get("scene") or "", r.get("sceneLabel") or ""),
         "- 화면: %d×%d @ %sfps · %.2f초 (2K 9:16 · 3배 슈퍼샘플 → LANCZOS · 가로 자르기 0)" % (
             int(r.get("width") or CUTAWAY_OUT_W), int(r.get("height") or CUTAWAY_OUT_H),
             r.get("fps") or FPS, float(r.get("duration") or 0)),
         "- 화질: CRF %s · preset %s · tune %s · High@%s · %s · 비트레이트 %s kbps · %s bytes" % (
             (r.get("video") or {}).get("crf") or CRF,
             (r.get("video") or {}).get("preset") or PRESET,
             (r.get("video") or {}).get("tune") or TUNE,
             (r.get("video") or {}).get("level") or X264_LEVEL,
             (r.get("video") or {}).get("sharpen") or UNSHARP,
             (r.get("video") or {}).get("bitrateKbps") or "-",
             (r.get("video") or {}).get("bytes") or 0),
         "- 성우: %s (%s) · 무료 Gemini TTS 풀(free_only) · 유료 API 0회" % (
             r.get("voiceEngine") or "none", r.get("voice") or "-"),
         "- 업로드: %s %s" % (up.get("url") or "(로컬만)", ("(%s)" % up.get("privacy")) if up.get("privacy") else ""),
         "", "## 타임라인 (성우 길이에 맞춘 비트)",
         "- 기준: %s → 실제: %s (%.2f초)" % (
             [round(x, 2) for x in (tl.get("nominalEdges") or [])],
             [round(x, 2) for x in (tl.get("actualEdges") or [])], float(tl.get("total") or 0)), ""]
    for b in (r.get("beats") or []):
        L.append("- **%s** %.2f–%.2f초 · 음성 %s초 · %s" % (
            b.get("id"), float(b.get("start") or 0), float(b.get("end") or 0),
            b.get("voiceSeconds"), str(b.get("say") or "")))
    L += ["", "## 소리 (실측)",
          "- 피크 %.2f dBFS · RMS %.2f dBFS · DC %s · 80Hz 아래 %.3f%% · 클리핑 %s개" % (
              float(au.get("peakDbfs") or 0), float(au.get("rmsDbfs") or 0), au.get("dc"),
              100.0 * float(au.get("lf80Ratio") or 0), au.get("clipped")),
          "- SFX: 85Hz 4차 하이패스 · 성우 아래 %.2f 게인 · 더킹 %.2f" % (
              float(au.get("sfxGain") or 0), float(au.get("duck") or 0)),
          "", "## 로그"] + ["- %s" % x for x in (r.get("logs") or [])[-30:]]
    return "\n".join(L) + "\n"


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def push_preview(rep, files, settings=None, log=None):
    """보고서·콘택트시트 → cmd 브랜치 sync/history_previews/<id>_cutaway/ 로 올린다."""
    out = {"ok": False, "folder": "", "commit": "", "error": "", "files": []}
    try:
        from . import share as share_mod
        folder = "%s/%s_cutaway" % (GH_PREFIX, share_mod.slug(str(rep.get("id") or ""),
                                                              str(rep.get("id") or "cutaway")))
    except Exception:
        folder = "%s/%s_cutaway" % (GH_PREFIX, _safe_name(rep.get("id") or "cutaway"))
    out["folder"] = folder
    items = []
    for name, data in (files or {}).items():
        if data is None or len(data) > 3 * 1024 * 1024:
            continue
        items.append(("%s/%s" % (folder, name), data))
        out["files"].append(name)
    try:
        from . import share as share_mod
        cfg = share_mod.github_cfg(settings if isinstance(settings, dict) else util.load_settings(),
                                   force=True)
        if not cfg.get("enabled"):
            out["error"] = "깃허브 토큰이 없어 보고를 올리지 못했습니다"
            return out
        res = share_mod.push_github(items, cfg,
                                    message="컷어웨이 쇼츠: %s" % str(rep.get("title") or rep.get("id") or "")[:40],
                                    log=log) or {}
        out["ok"] = bool(res.get("ok"))
        out["commit"] = str(res.get("commit") or "")
        if not out["ok"]:
            out["error"] = str(res.get("error") or "")[:160]
    except Exception as ex:
        out["error"] = str(ex)[:160]
    return out


def _default_synth(text, out_path, voice, settings, ffmpeg, log):
    """무료 Gemini TTS 풀(free_only=True · 0원) — 유료 키·Typecast 호출 0회."""
    from . import gemini_tts
    return gemini_tts.synthesize(text, out_path, settings=settings, ffmpeg=ffmpeg,
                                 log=log, free_only=True, voice=voice)


def run(cmd, settings=None, base=None, ledger_path_=None, synth_fn=None,
        status_fn=None, token_fn=None, token_reader=None, upload_fn=None,
        on_progress=None, log=None, ffmpeg=None, ffprobe=None,
        publish_preview=True, timeline=None, sfx_override=None, render=True,
        render_opts=None, out_dir=None):
    """cutaway_shorts 명령 1건 → {ok, code, videoId, shortsId, url, message, batchId, topics, ...}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = []
    log = log or (lambda *_: None)

    def _log(msg):
        s = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
        logs.append(s)
        try:
            log(str(msg))
        except Exception:
            pass

    def _prog(msg):
        try:
            if on_progress:
                on_progress(str(msg))
        except Exception:
            pass
        _log(str(msg))

    v = validate(cmd)
    if not v.get("ok"):
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 cutaway_shorts 명령입니다")

    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or getattr(util, "BASE", os.getcwd())
    scene = get_scene(v["scene"])
    key = _safe_name(cmd.get("id") or ("%s_%s" % (scene["id"], time.strftime("%Y%m%d_%H%M%S"))))
    dest = out_dir or os.path.join(base, OUT_SUBDIR, key)
    util.ensure_dir(dest)
    action = v["action"]
    force = cmd.get("force") is True
    lp = ledger_path_ or ledger_path(base)

    # 원장 — 같은 명령 id 는 두 번 올리지 않는다 (force 예외)
    if action != "local" and not force:
        old = load_ledger(lp).get(key) or {}
        if old.get("url"):
            msg = "already_done — 이미 컷어웨이 쇼츠를 올렸습니다 (%s). force:true 이면 다시 합니다." % old.get("url")
            _log(msg)
            return {"ok": True, "skipped": True, "code": "already_done", "message": msg,
                    "url": old.get("url") or "", "videoId": old.get("videoId") or "",
                    "batchId": key, "topics": [old.get("url") or msg]}

    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = util.find_ffmpeg(_log)
    if not ffmpeg:
        return _fail("no_ffmpeg", "no_ffmpeg — ffmpeg 를 찾지 못했습니다", key)

    # ---------------- 채널·OAuth (업로드할 때만)
    channel_ref = str(cmd.get("channelId") or cmd.get("channel_id") or "algobomyeon").strip()
    prof = None
    ch_name = ""
    mode = "health"
    token = ""
    prof_mod = chan_mod = story_mod = None
    if action != "local":
        try:
            from . import channels as chan_mod
            from . import story as story_mod
            prof = chan_mod.resolve(s, channel_ref, profiles=chan_mod.normalize(s))
        except Exception:
            prof = None
        if not prof:
            return _fail("channel_not_found",
                         "channel_not_found — channelId '%s' 에 해당하는 채널 프로필이 없습니다"
                         % channel_ref[:40], key)
        ch_name = str(prof.get("name") or channel_ref or "")
        mode = story_mod.normalize_mode(prof.get("mode") or s.get("mode") or "health")
        ch_arg = "" if prof.get("inherit_mode_tokens") else str(prof.get("id") or "")
        try:
            st = (status_fn(mode, ch_arg) if status_fn else {}) or {}
        except Exception as ex:
            st = {"connected": False, "state": "error", "reason": str(ex)[:120]}
        if not st.get("connected"):
            reason = str(st.get("reason") or "유튜브 연결이 없습니다")[:100]
            code = "oauth_expired" if str(st.get("state") or "") == "expired" else "oauth_missing"
            return _fail(code, "%s — '%s' 유튜브 OAuth 연결을 확인해 주세요 (%s)"
                         % (code, ch_name, reason), key)
        try:
            tok_info = (token_reader(mode, ch_arg) if token_reader else {}) or {}
        except Exception:
            tok_info = {}
        tok_ch = tok_info.get("channel") if isinstance(tok_info, dict) else None
        want_id = str(prof.get("youtube_channel_id") or "").strip()
        got_id = str((tok_ch or {}).get("id") or "").strip() if isinstance(tok_ch, dict) else ""
        if want_id and got_id and want_id != got_id:
            return _fail("oauth_channel_mismatch",
                         "oauth_channel_mismatch — '%s' 토큰이 다른 채널(%s)에 연결돼 있습니다"
                         % (ch_name, str((tok_ch or {}).get("title") or got_id)[:40]), key)
        try:
            token = token_fn(mode, ch_arg) if token_fn else ""
        except Exception as ex:
            return _fail("oauth_token_failed", "oauth_token_failed — '%s' 토큰 갱신 실패: %s"
                         % (ch_name, str(ex)[:110]), key)
        if not token:
            return _fail("oauth_token_failed", "oauth_token_failed — '%s' 액세스 토큰을 받지 못했습니다"
                         % ch_name, key)

    # ---------------- ① 성우 (무료 Gemini TTS · 0원) + 타임라인
    beats = scene.get("beats") or []
    want_voice = (cmd.get("voice") is not False) and (cmd.get("voiceEngine") in (None, "", "gemini", "free", "auto"))
    voice_name = str(cmd.get("geminiVoice") or s.get("geminiVoice") or "Charon").strip() or "Charon"
    try:
        from . import gemini_tts
        if not gemini_tts.is_prebuilt_voice(voice_name):
            _log("Gemini TTS 가 받지 않는 성우 '%s' — 기본 'Charon' 으로" % voice_name)
            voice_name = "Charon"
    except Exception:
        pass
    voices = []
    voice_durs = []
    if timeline is None:
        if want_voice and beats:
            synth = synth_fn or (lambda text, out, voice: _default_synth(text, out, voice, s, ffmpeg, _log))
            vdir = os.path.join(dest, VOICE_SUBDIR)
            util.ensure_dir(vdir)
            for i, b in enumerate(beats):
                text = str(b.get("say") or " ".join(b.get("sub") or [])).strip()
                out_wav = os.path.join(vdir, "컷_%02d.wav" % (i + 1))
                _prog("성우 합성 %d/%d (Gemini %s · 무료 0원)" % (i + 1, len(beats), voice_name))
                try:
                    res = synth(text, out_wav, voice_name)
                    if res is False:
                        raise RuntimeError("synth returned False")
                except Exception as ex:
                    return _fail("tts_failed", "tts_failed — 성우 합성 %d/%d 실패: %s"
                                 % (i + 1, len(beats), str(ex)[:140]), key)
                if not os.path.isfile(out_wav) or os.path.getsize(out_wav) < 500:
                    return _fail("tts_failed", "tts_failed — 성우 파일이 비었습니다: %s"
                                 % os.path.basename(out_wav), key)
                arr = load_voice_wav(out_wav, DEFAULT_SR)
                voices.append(arr)
                voice_durs.append(round(len(arr) / float(DEFAULT_SR), 4))
                _log("비트 %d(%s) 성우 %.2f초 · %s" % (i + 1, b.get("id") or "", voice_durs[-1], text[:34]))
            tl = build_timeline(scene, voice_durs)
        else:
            tl = build_timeline(scene)
            if cmd.get("durationScale") is not None:
                try:
                    tl = tl.scaled(max(0.05, min(2.0, float(cmd.get("durationScale")))))
                except Exception:
                    pass
    else:
        tl = timeline

    # ---------------- ② SFX (0원 합성) → actual 타임라인으로 → ③ 성우 아래 깔아 믹스
    _prog("소리 합성·믹스 중 (85Hz 하이패스 · 0원)")
    sfx_nom = sfx_override if sfx_override is not None else synth_sfx(scene, DEFAULT_SR)
    sfx_act = warp_audio(sfx_nom, tl, DEFAULT_SR)
    sfx_nom_stats = audio_stats(sfx_nom, DEFAULT_SR)
    if voices:
        voice_track = place_voice(tl, voices, DEFAULT_SR)
        mix, a_stats = mix_voice_sfx(sfx_act, voice_track, DEFAULT_SR)
        used_voice = True
    else:
        mix = sfx_act
        a_stats = audio_stats(mix, DEFAULT_SR)
        used_voice = False
    wav_path = os.path.join(dest, WAV_NAME)
    write_wav(wav_path, mix, DEFAULT_SR)
    mp4_path = os.path.join(dest, MP4_NAME)
    video_info = {"frames": 0, "seconds": round(tl.total, 3), "bytes": 0}

    bg = None
    if render:
        _prog("배경 그리는 중")
        bg = build_bg(scene)
        opts = render_opts if isinstance(render_opts, dict) else {}
        _prog("영상 렌더 중 (%dx%d · %dfps · %.2f초)" % (CUTAWAY_OUT_W, CUTAWAY_OUT_H, FPS, tl.total))
        try:
            video_info = render_video(scene, bg, tl, mp4_path, wav_path, ffmpeg,
                                      fps=int(opts.get("fps") or FPS),
                                      crf=str(opts.get("crf") or CRF),
                                      preset=str(opts.get("preset") or PRESET),
                                      total_seconds=tl.total, log=_prog)
        except Exception as ex:
            return _fail("render_failed", "render_failed — %s" % str(ex)[:200], key)
        _log("영상 완성: %s · %d프레임 %.2f초 · %.2f MB" % (
            os.path.basename(mp4_path), video_info.get("frames") or 0,
            float(video_info.get("seconds") or 0),
            float(video_info.get("bytes") or 0) / 1048576.0))

    # ---------------- ④ 콘택트시트 (검수·미리보기)
    sheet = {}
    if render and bg is not None:
        try:
            sheet = make_contact_sheet(scene, bg, tl, os.path.join(dest, SHEET_NAME))
            _log("콘택트시트: %s" % os.path.basename(sheet.get("path") or ""))
        except Exception as ex:
            _log("콘택트시트 실패: %s" % str(ex)[:120])

    # ---------------- ⑤ 업로드
    up_title = str(cmd.get("title") or scene.get("default_title") or "").strip()[:100]
    # v2.3.68 — 설명란 끝에 AI 합성 표시 문구를 기본으로 포함(유튜브 가이드 경고 해소)
    up_desc = with_ai_disclosure(cmd.get("description") or scene.get("default_description") or "")[:4800]
    up_tags = cmd.get("tags") if isinstance(cmd.get("tags"), list) and cmd.get("tags") else list(scene.get("tags") or [])
    privacy = "private" if action == "scheduled" else ("public" if action == "public" else "unlisted")
    upload_info = {"status": "local", "action": action, "videoId": "", "url": "",
                   "privacy": "", "publishAt": "", "title": up_title}
    if action != "local":
        if upload_fn is None:
            return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", key)
        if not os.path.isfile(mp4_path):
            return _fail("no_video", "no_video — 올릴 영상 파일이 없습니다: %s" % MP4_NAME, key)
        _prog("유튜브 업로드 중 (%s · %s)" % (privacy, up_title[:40]))
        try:
            up = upload_fn(mp4_path, up_title, up_desc, up_tags, privacy,
                           v["publishAt"] if action == "scheduled" else None, token, _log) or {}
        except Exception as ex:
            return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], key)
        vid = str(up.get("videoId") or "")
        if not vid:
            why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
            return _fail("upload_failed", "upload_failed — 새 영상이 올라가지 않았습니다 (%s)" % why, key)
        url = str(up.get("url") or ("https://youtu.be/%s" % vid))
        upload_info = {"status": "done", "action": action, "videoId": vid, "url": url,
                       "privacy": str(up.get("privacy") or privacy),
                       "publishAt": str(up.get("publishAt") or v["publishAt"] or ""),
                       "title": up_title}
        _log("올림: %s (%s)" % (url, upload_info["privacy"]))

    # ---------------- ⑥ 보고서
    created = now_text()
    beat_rows = []
    for i, b in enumerate(beats):
        beat_rows.append({
            "id": b.get("id") or "beat_%d" % (i + 1),
            "start": round(tl.actual_edges[i], 3) if i < tl.beats else None,
            "end": round(tl.actual_edges[i + 1], 3) if i < tl.beats else None,
            "nominalStart": round(tl.nominal_edges[i], 3) if i < tl.beats else None,
            "nominalEnd": round(tl.nominal_edges[i + 1], 3) if i < tl.beats else None,
            "say": b.get("say") or "",
            "sub": list(b.get("sub") or []),
            "voiceSeconds": voice_durs[i] if i < len(voice_durs) else None,
        })
    rep = {
        "kind": "히스토리메이커 컷어웨이 쇼츠",
        "version": _version(),
        "id": key,
        "created": created,
        "title": up_title,
        "scene": scene["id"],
        "sceneLabel": scene.get("label") or "",
        "channelId": str((prof or {}).get("id") or (channel_ref if action != "local" else "")),
        "channelName": ch_name,
        "voiceEngine": "gemini" if used_voice else "none",
        "voice": voice_name if used_voice else "",
        "voicePool": "free_only" if used_voice else "",
        "paidApiCalls": 0, "paidWon": 0,
        "width": CUTAWAY_OUT_W, "height": CUTAWAY_OUT_H, "fps": FPS,
        "aiDisclosure": AI_DISCLOSURE,
        "description": up_desc,
        "duration": round(tl.total, 3),
        "timeline": {"nominalEdges": [round(x, 4) for x in tl.nominal_edges],
                     "actualEdges": [round(x, 4) for x in tl.actual_edges],
                     "total": round(tl.total, 4)},
        "beats": beat_rows,
        "sfxNominal": sfx_nom_stats,
        "audio": a_stats,
        "video": dict(video_info, file=MP4_NAME),
        "sheet": sheet,
        "upload": upload_info,
        "logTail": [str(x)[:300] for x in logs[-60:]],
    }

    if publish_preview:
        _prog("보고서·콘택트시트 배달 중")
        files = {REPORT_JSON: _json_bytes(rep), REPORT_MD: report_markdown(rep).encode("utf-8")}
        if sheet.get("path") and os.path.isfile(sheet["path"]):
            try:
                with open(sheet["path"], "rb") as fh:
                    files[SHEET_NAME] = fh.read()
            except Exception:
                pass
        try:
            prev = push_preview(rep, files, settings=s, log=_log) or {}
        except Exception as ex:
            prev = {"ok": False, "error": str(ex)[:160]}
        rep["delivery"] = {"ok": bool(prev.get("ok")), "folder": str(prev.get("folder") or ""),
                           "commit": str(prev.get("commit") or ""),
                           "error": str(prev.get("error") or ""),
                           "files": list(prev.get("files") or [])}
        try:
            util.write_json(os.path.join(dest, REPORT_JSON), rep)
            with open(os.path.join(dest, REPORT_MD), "w", encoding="utf-8") as f:
                f.write(report_markdown(rep))
        except Exception:
            pass
    else:
        rep["delivery"] = {"ok": False, "folder": "", "commit": "", "error": "skipped", "files": []}
        try:
            util.write_json(os.path.join(dest, REPORT_JSON), rep)
            with open(os.path.join(dest, REPORT_MD), "w", encoding="utf-8") as f:
                f.write(report_markdown(rep))
        except Exception:
            pass

    if action != "local":
        try:
            record_ledger(key, {"scene": scene["id"], "videoId": upload_info.get("videoId") or "",
                                "url": upload_info.get("url") or "",
                                "privacy": upload_info.get("privacy") or "",
                                "title": up_title, "at": created}, lp)
        except Exception as ex:
            _log("원장 기록 실패: %s" % str(ex)[:120])
        msg = "컷어웨이 쇼츠 완료 · %s · %s · %.1f초 · %s · 추가 0원" % (
            upload_info.get("url"), upload_info.get("privacy"), float(tl.total),
            ("Gemini " + voice_name) if used_voice else "자막만")
        return {"ok": True, "code": "published", "videoId": upload_info.get("videoId") or "",
                "shortsId": upload_info.get("videoId") or "", "url": upload_info.get("url") or "",
                "shortsUrl": upload_info.get("url") or "", "message": msg[:200], "batchId": key,
                "topics": [upload_info.get("url") or "", msg[:120]], "detail": rep,
                "report": rep, "preview": rep.get("delivery") or {}, "logs": logs}

    msg = "컷어웨이 쇼츠 로컬 완성 · %s · %.1f초 · %s · 추가 0원" % (
        os.path.join(dest, MP4_NAME), float(tl.total),
        ("Gemini " + voice_name) if used_voice else "자막만")
    return {"ok": True, "code": "rendered", "message": msg[:200], "batchId": key,
            "topics": [key, msg[:120]], "videoPath": mp4_path, "detail": rep,
            "report": rep, "preview": rep.get("delivery") or {}, "logs": logs}
