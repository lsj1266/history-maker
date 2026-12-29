# -*- coding: utf-8 -*-
"""v2.3.72 — 🎥 대사 동기화 0원 모션 오버레이 + 0원 도면·데이터 시각화 그래픽 (Pillow + ffmpeg · 추가 비용 0원).

성재님 2026-12-29 (ytsFIvWMPmk `3m 공사장 철판 가림막` 검수):
  · "그림이 뒤에도 추가적으로 나와야 하고, 그림이 움직임 같은 게, 아니면 화살표나 대사에 맞는
     그림들이 더 들어가야 하거든. 똑같은 그림 말고. 뒤에는 글자만 나오면 어떡해?"
  · "대사에 맞는 그림 움직임이 나와야 된다고."
  · 예: "바람이 밀면" → 그 대사 시점에 좌→우 바람 벡터 화살표가 뻗음
       "땅속 1m 깊이" → 아래 방향 치수선 + 수치 카운트업
       "삼각 버팀대가 분산" → 삼각형 세 변이 차례로 켜지며 지면으로 힘 화살표
       "하중/압력/증가" → 강조 링·막대가 그 단어 타이밍에 팽창·상승

이 모듈은 두 가지를 한다(둘 다 0원 · 외부 API 0회 · Pillow + ffmpeg 만):
  ① **대사 동기화 모션 오버레이** — `detect_beats(sentences, cut_dur)` 가 컷의 문장별
     타임스탬프(start·end)에서 대사에 맞는 움직임 비트를 뽑고, `build_cut_motion(...)` 이
     컷 그림 위에 그 비트를 프레임마다 그려 짧은 mp4 클립으로 만든다(12fps · veryfast · CRF 20).
     → health.expand_cuts 가 AI 설명 그림·0원 도면 컷의 `item["video"]` 로 연결한다.
  ② **0원 도면·데이터 시각화 그래픽** — `render_graphic(text, out_path, topic, variant)` 가
     AI 그림이 없거나 실패한 장면의 '단색 글자 카드'를 밝은 설계도 배경의 구조 도해
     (판넬·기둥·화살표·치수선·막대 + 대사 숫자/키워드 반투명 오버레이)로 그린다.
"""
import math
import os
import re
import subprocess

from .util import ensure_dir, unit_word_boundary

# ---------------------------------------------------------------- 설정값
MOTION_FPS = 12
MOTION_CRF = "20"
MOTION_PRESET = "veryfast"
BEAT_MIN_DUR = 1.25          # 비트 하나가 그려지는 최소 시간(초)
BEAT_GAP_AFTER = 0.25        # 문장 끝 뒤 잠깐 유지

# 색 — 밝은 단면도 배경 위에서 또렷하게 보이는 고채도 + 흰 헤일로
C_ORANGE = (255, 122, 26)
C_BLUE = (37, 99, 235)
C_TEAL = (13, 148, 136)
C_NAVY = (24, 38, 64)
C_RED = (220, 38, 38)
C_GOLD = (245, 178, 30)
C_WHITE = (255, 255, 255)

# 안전 영역 — 좌상단 채널 배지(y 30~72)·우상단 번호 칩·하단 자막(y 850+)을 피한다
ART_X0, ART_X1 = 150, 1770
ART_Y0, ART_Y1 = 120, 820

# ---------------------------------------------------------------- 대사 → 움직임 비트
_NUM_RE = re.compile(
    r"(\d+(?:\.\d+)?)\s*(mm|cm|km|kg|kN|MPa|m|톤|퍼센트|%|도|층|개월|개|가닥|배|초|분)")

_WIND_WORDS = ("바람", "강풍", "태풍", "돌풍", "휘몰", "밀어", "밀려", "밀림", "밀어붙", "부딪", "누르", "압력")
_DOWN_WORDS = ("땅속", "지하", "깊이", "박혀", "박힌", "꽂", "파묻", "지면", "아래로", "내려", "내려가",
               "아래쪽", "하부", "기초", "피트")
_UP_WORDS = ("위로", "올라", "상승", "솟", "꼭대기", "상부", "윗부분", "높이")
_TRI_WORDS = ("삼각", "버팀", "대각선", "사선", "트러스", "지지대")
_LOAD_WORDS = ("하중", "무게", "힘", "분산", "당김", "당겨", "지탱", "버티", "버팁", "받쳐", "받아",
               "상쇄", "균형", "흔들", "전달")
_GROW_WORDS = ("증가", "커지", "커집", "커진", "늘어", "높아", "강해", "세지", "버틴", "버팀")
_BLOCK_WORDS = ("막아", "차단", "고정", "붙잡", "잡아", "멈추", "잠금", "묶어")

# 우선순위: 숫자 치수 → 방향(바람/아래/위) → 삼각 버팀 → 하중·증가 → 차단 → 기본 강조
BEAT_TYPES = ("dimension", "wind", "down", "up", "brace", "bar", "grow", "block", "pulse")


def _ease(p):
    try:
        p = float(p)
    except Exception:
        p = 0.0
    p = max(0.0, min(1.0, p))
    return 1.0 - (1.0 - p) ** 3


def _num_of(text):
    """문장 → (값, 단위, 표기) — 예 '1.5m' → (1.5, 'm', '1.5m').

    v2.3.76 — '4도어' 의 '4도' 처럼 단위가 더 큰 낱말의 앞부분이면 숫자로 보지 않고
    다음 후보를 찾는다(단어 중간을 잘라 '4도' 라벨을 만들지 않는다).
    """
    t = str(text or "")
    pos = 0
    m = None
    while pos < len(t):
        m = _NUM_RE.search(t, pos)
        if not m:
            return None
        if not unit_word_boundary(t, m.end()):
            pos = m.start() + 1
            m = None
            continue
        break
    if not m:
        return None
    try:
        v = float(m.group(1))
    except Exception:
        return None
    unit = m.group(2) or ""
    if unit == "퍼센트":
        unit = "%"
    return v, unit, "%s%s" % (m.group(1), unit)


def _has(text, words):
    t = str(text or "")
    return any(w and w in t for w in words)


def classify_sentence(text=""):
    """문장 1개 → 움직임 비트 종류(우선순위)."""
    t = str(text or "")
    if not t.strip():
        return ""
    if _has(t, _WIND_WORDS):
        return "wind"
    if _has(t, _DOWN_WORDS):
        return "down"
    if _has(t, _TRI_WORDS):
        return "brace"
    if _has(t, _UP_WORDS):
        return "up"
    if _has(t, _LOAD_WORDS):
        return "bar"
    if _has(t, _GROW_WORDS):
        return "grow"
    if _has(t, _BLOCK_WORDS):
        return "block"
    if _num_of(t):
        return "dimension"
    return "pulse"


def detect_beats(sentences, cut_dur=0.0):
    """컷의 문장 목록([{text,start,end}]) → 대사에 맞는 움직임 비트 목록.

    반환: [{"type","start","end","dur","text","label","value","unit","dir","word","index"}]
      · start/end 는 컷 로컬 시각(초), dur 는 애니메이션이 자라는 시간(ease-out).
      · 모든 비트는 실제 문장의 start 시각에 시작한다(임의 시각·임의 화살표 금지).
    """
    try:
        cd = float(cut_dur or 0.0)
    except Exception:
        cd = 0.0
    out = []
    for k, s in enumerate(list(sentences or [])):
        if not isinstance(s, dict):
            continue
        text = str(s.get("text") or "").strip()
        if not text:
            continue
        try:
            st = max(0.0, float(s.get("start") or 0.0))
        except Exception:
            st = 0.0
        try:
            en = float(s.get("end"))
        except Exception:
            en = st + 1.0
        if cd > 0.0:
            en = min(en, cd)
            st = min(st, max(0.0, cd - 0.4))
        if en <= st + 0.05:
            continue
        kind = classify_sentence(text)
        num = _num_of(text)
        # 같은 문장에 숫자가 있으면 치수 표기를 함께 얹는다(축/값은 문장에서만)
        word = ""
        for w in (_WIND_WORDS + _DOWN_WORDS + _TRI_WORDS + _UP_WORDS + _LOAD_WORDS
                  + _GROW_WORDS + _BLOCK_WORDS):
            if w and w in text:
                word = w
                break
        span = max(0.5, en - st)
        dur = max(0.55, min(float(BEAT_MIN_DUR), span * 0.72))
        beat = {"index": len(out), "type": kind, "start": round(st + 0.03, 3),
                "end": round(en, 3), "dur": round(dur, 3), "text": text[:90],
                "label": (num[2] if num else ""),
                "value": (num[0] if num else None), "unit": (num[1] if num else ""),
                "dir": "", "word": word}
        # 숫자만 따로 문장에 있는데 종류가 pulse 면 치수선으로
        if kind == "pulse" and num:
            beat["type"] = "dimension"
        if beat["type"] == "wind":
            beat["dir"] = "right"
        out.append(beat)
    return out


# ---------------------------------------------------------------- 그리기 기본 도우미
def _lerp(a, b, p):
    return a + (b - a) * p


def _arrow(d, x0, y0, x1, y1, p=1.0, color=C_ORANGE, width=16, halo=True, head=True):
    """p(0~1) 만큼 자란 화살표 — 흰 헤일로 + 색 몸통 + 촉."""
    p = _ease(p)
    if p <= 0.001:
        return
    tx, ty = _lerp(x0, x1, p), _lerp(y0, y1, p)
    if halo:
        d.line([(x0, y0), (tx, ty)], fill=(255, 255, 255, 220), width=int(width + 10))
    d.line([(x0, y0), (tx, ty)], fill=tuple(color) + (255,), width=int(width))
    if not head:
        return
    ang = math.atan2(ty - y0, tx - x0)
    hl = 28 + width * 1.2
    hw = 0.52
    ax, ay = tx - hl * math.cos(ang), ty - hl * math.sin(ang)
    p1 = (ax + hl * 0.56 * math.cos(ang + math.pi / 2), ay + hl * 0.56 * math.sin(ang + math.pi / 2))
    p2 = (ax + hl * 0.56 * math.cos(ang - math.pi / 2), ay + hl * 0.56 * math.sin(ang - math.pi / 2))
    tri = [(tx, ty), p1, p2]
    if halo:
        d.polygon(tri, fill=(255, 255, 255, 230))
    d.polygon([(tx - 3 * math.cos(ang), ty - 3 * math.sin(ang)),
               (p1[0] - 3 * math.cos(ang), p1[1] - 3 * math.sin(ang)),
               (p2[0] - 3 * math.cos(ang), p2[1] - 3 * math.sin(ang))], fill=tuple(color) + (255,))


def _tick(d, x, y, ang, ln=26, color=C_NAVY, width=8):
    nx, ny = -(ln) * math.sin(ang), (ln) * math.cos(ang)
    d.line([(x - nx, y - ny), (x + nx, y + ny)], fill=(255, 255, 255, 220), width=width + 8)
    d.line([(x - nx, y - ny), (x + nx, y + ny)], fill=tuple(color) + (255,), width=width)


def _label_pill(d, cx, cy, text, size=56, fg=C_GOLD, bg=(12, 20, 34, 205), accent=C_GOLD,
                min_w=0):
    """반투명 다크네이비 알약 + 굵은 글씨(골드) — 그림 위 숫자·키워드 오버레이."""
    if not str(text or "").strip():
        return 0, 0
    from . import health as hm
    f = hm._font(int(size), True)
    probe = hm._probe()
    try:
        tw = int(probe.textlength(str(text), font=f)) if f is not None else int(len(str(text)) * size * 0.6)
    except Exception:
        tw = int(len(str(text)) * size * 0.6)
    asc = sum(f.getmetrics()) if f is not None else int(size * 1.2)
    pad_x, pad_y = 30, 16
    bw = max(int(min_w), tw + pad_x * 2 + 18)
    bh = asc + pad_y * 2 + 8
    x0, y0 = int(cx - bw / 2.0), int(cy - bh / 2.0)
    d.rounded_rectangle([x0 + 4, y0 + 6, x0 + bw + 4, y0 + bh + 6], radius=24,
                        fill=(0, 0, 0, 60))
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=24, fill=tuple(bg),
                        outline=tuple(accent) + (235,), width=4)
    d.rounded_rectangle([x0 + 12, y0 + 12, x0 + 22, y0 + bh - 12], radius=5,
                        fill=tuple(accent) + (255,))
    if f is not None:
        d.text((x0 + pad_x + 12, y0 + pad_y + 2), str(text), font=f,
               fill=tuple(fg) + (255,), stroke_width=4, stroke_fill=(8, 12, 20, 255))
    return bw, bh


def _ring(d, cx, cy, r0, r1, p, color=C_ORANGE, width=16):
    p = _ease(p)
    r = _lerp(r0, r1, p)
    alpha = int(235 * (1.0 - 0.55 * p))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 255, 255, 200), width=int(width + 8))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=tuple(color) + (alpha,), width=int(width))


def _bars(d, x, y, w, h, p, color=C_BLUE, n=3):
    p = _ease(p)
    gap = int(w * 0.08)
    bw = (w - gap * (n - 1)) / float(n)
    for i in range(n):
        frac = min(1.0, max(0.0, (p * n - i)))
        bh = max(8.0, h * (0.38 + 0.62 * frac) * ((i + 2) / float(n + 1)))
        x0 = x + i * (bw + gap)
        d.rounded_rectangle([x0, y + h - bh, x0 + bw, y + h], radius=14,
                            fill=(255, 255, 255, 200))
        d.rounded_rectangle([x0 + 5, y + h - bh + 5, x0 + bw - 5, y + h - 5], radius=10,
                            fill=tuple(color) + (235,))


def _triangle(d, cx, cy, size, p, color=C_ORANGE):
    """삼각 버팀대 — 세 변이 차례로 켜진다(0~1)."""
    p = _ease(p)
    pts = [(cx, cy - size), (cx - size * 0.86, cy + size * 0.62), (cx + size * 0.86, cy + size * 0.62)]
    edges = [(0, 1), (1, 2), (2, 0)]
    for i, (a, b) in enumerate(edges):
        q = max(0.0, min(1.0, p * 3.0 - i))
        if q <= 0.0:
            continue
        x0, y0 = pts[a]
        x1, y1 = pts[b]
        _arrow(d, x0, y0, x1, y1, q, color=(color if i != 1 else C_NAVY), width=14, head=False)
    for (px, py) in pts:
        d.ellipse([px - 20, py - 20, px + 20, py + 20], fill=(255, 255, 255, 235))
        d.ellipse([px - 13, py - 13, px + 13, py + 13], fill=tuple(color) + (255,))


def draw_beat(d, beat, t, w=1920, h=1080):
    """비트 1개를 시각 t(컷 로컬 초)에 맞춰 그린다 — 그릴 때가 아니면 False."""
    try:
        st = float(beat.get("start") or 0.0)
        en = float(beat.get("end") or st + 1.0)
        dur = max(0.2, float(beat.get("dur") or 1.0))
    except Exception:
        return False
    if t < st - 0.001 or t > en + 0.0001:
        return False
    p = (t - st) / dur
    p = max(0.0, min(1.0, p))
    kind = str(beat.get("type") or "pulse")
    label = str(beat.get("label") or "")
    val = beat.get("value")
    idx = int(beat.get("index") or 0)

    if kind == "wind":
        # 좌→우 바람 벡터 화살표 3줄 — 위·가운데·아래가 살짝 늦게 따라온다
        ys = (360, 470, 580)
        for i, y in enumerate(ys):
            q = max(0.0, min(1.0, p * 1.5 - i * 0.22))
            off = idx % 3
            x0 = ART_X0 + 60 + (i % 2) * 60
            x1 = ART_X1 - 120 - (i % 2) * 80
            _arrow(d, x0, y + off * 12, x1, y + off * 12, q, color=C_BLUE, width=18)
        # 패널이 받는 힘 — 오른쪽에서 되미는 주황 화살표
        q2 = max(0.0, min(1.0, p * 1.4 - 0.25))
        _arrow(d, ART_X1 - 150, 470, ART_X1 - 560, 470, q2, color=C_ORANGE, width=16)
        if label:
            shown = label
            if val is not None:
                shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
            _label_pill(d, 960, 690, shown, size=64)
        elif beat.get("word"):
            _label_pill(d, 960, 690, str(beat.get("word")), size=54)
        return True

    if kind in ("down", "up"):
        cx = 960 + (idx % 2) * 220
        if kind == "down":
            _arrow(d, cx, ART_Y0 + 40, cx, ART_Y1 - 90, p, color=C_ORANGE, width=20)
            _tick(d, cx, ART_Y0 + 40, 0.0, ln=44, color=C_NAVY, width=10)
            _tick(d, cx, ART_Y1 - 90, 0.0, ln=44, color=C_NAVY, width=10)
        else:
            _arrow(d, cx, ART_Y1 - 90, cx, ART_Y0 + 40, p, color=C_TEAL, width=20)
            _tick(d, cx, ART_Y0 + 40, 0.0, ln=44, color=C_NAVY, width=10)
            _tick(d, cx, ART_Y1 - 90, 0.0, ln=44, color=C_NAVY, width=10)
        shown = label
        if label and val is not None:
            shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
        if not shown:
            shown = str(beat.get("word") or "")
        if shown:
            _label_pill(d, min(1600, cx + 240), 470, shown, size=62)
        return True

    if kind == "dimension":
        # 가로 치수선(눈금 양끝 + 양쪽 화살촉) + 숫자 카운트업
        y = 560
        x0, x1 = 420, 1500
        xm = _lerp(x0, x1, _ease(p))
        d.line([(x0, y), (xm, y)], fill=(255, 255, 255, 220), width=22)
        d.line([(x0, y), (xm, y)], fill=tuple(C_NAVY) + (255,), width=12)
        _tick(d, x0, y, 0.0, ln=46, color=C_NAVY, width=10)
        if p >= 0.98:
            _tick(d, x1, y, 0.0, ln=46, color=C_NAVY, width=10)
        _arrow(d, x0 + 6, y, xm, y, 1.0, color=C_ORANGE, width=12, halo=False)
        if p >= 0.2:
            _arrow(d, x1 - 6, y, xm, y, 1.0, color=C_ORANGE, width=12, halo=False)
        shown = label
        if label and val is not None:
            shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
        if shown:
            _label_pill(d, (x0 + x1) / 2.0, y - 96, shown, size=80)
        return True

    if kind == "brace":
        cx, cy = 960, 470
        _triangle(d, cx, cy, 250, p, color=C_ORANGE)
        q2 = max(0.0, min(1.0, p * 1.2 - 0.35))
        _arrow(d, cx + 190, cy + 150, cx + 190, cy + 320, q2, color=C_BLUE, width=16)
        if label:
            shown = label
            if val is not None:
                shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
            _label_pill(d, 600, 690, shown, size=60)
        elif beat.get("word"):
            _label_pill(d, 600, 690, str(beat.get("word")), size=52)
        return True

    if kind == "bar":
        _bars(d, 700, 400, 520, 300, p, color=C_BLUE, n=3)
        q2 = max(0.0, min(1.0, p * 1.3 - 0.2))
        _arrow(d, 1220, 300, 1220, 640, q2, color=C_ORANGE, width=18)
        if label:
            shown = label
            if val is not None:
                shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
            _label_pill(d, 960, 300, shown, size=70)
        elif beat.get("word"):
            _label_pill(d, 960, 300, str(beat.get("word")), size=54)
        return True

    if kind == "grow":
        _ring(d, 960, 450, 70, 300, p, color=C_ORANGE, width=18)
        _ring(d, 960, 450, 40, 200, max(0.0, min(1.0, p * 1.3 - 0.2)), color=C_BLUE, width=12)
        if label:
            shown = label
            if val is not None:
                shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
            _label_pill(d, 960, 450, shown, size=78)
        return True

    if kind == "block":
        _ring(d, 960, 450, 120, 250, p, color=C_RED, width=18)
        q2 = max(0.0, min(1.0, p * 1.4))
        _arrow(d, 760, 450, 1160, 450, q2, color=C_RED, width=16)
        if beat.get("word"):
            _label_pill(d, 960, 680, str(beat.get("word")), size=52)
        return True

    # pulse — 대사 시작에 맞춘 강조 링 펄스(+숫자 있으면 치수 표기)
    cx = 960 + ((idx % 3) - 1) * 170
    cy = 450
    _ring(d, cx, cy, 60, 190, p, color=C_TEAL, width=14)
    d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14], fill=tuple(C_TEAL) + (255,))
    if label:
        shown = label
        if val is not None:
            shown = "%g%s" % (round(float(val) * _ease(p), 1), str(beat.get("unit") or ""))
        _label_pill(d, cx + 30, cy + 230, shown, size=58)
    return True


# ---------------------------------------------------------------- ① 대사 동기화 클립
def _no_window_kwargs():
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000
    return kw


def build_cut_motion(base_image, sentences, cut_dur, folder, cut_no,
                     fps=MOTION_FPS, crf=MOTION_CRF, preset=MOTION_PRESET,
                     log=None, should_stop=None, beats=None):
    """컷 그림 1장 위에 대사 동기화 모션 오버레이를 그려 움직이는 mp4 클립으로 만든다.

    반환: {"applied": bool, "clip": path, "beats": n, "types": [...], "seconds": dur,
           "frames": n, "reason": str}
    · 실패·ffmpeg 없음·비트 없음 → applied=False (호출자는 정지 그림 + 켄번즈로 그대로 간다).
    """
    rep = {"applied": False, "clip": "", "beats": 0, "types": [], "seconds": 0.0,
           "frames": 0, "reason": ""}
    try:
        if not base_image or not os.path.isfile(str(base_image)):
            rep["reason"] = "no_image"
            return rep
        if not beats:
            beats = detect_beats(sentences, cut_dur)
        beats = [b for b in (beats or []) if b]
        if not beats:
            rep["reason"] = "no_beats"
            return rep
        dur = max(0.5, float(cut_dur or 0.0))
        from PIL import Image
        from .util import find_ffmpeg
        ffmpeg, _ffprobe = find_ffmpeg(log or (lambda *_: None))
        if not ffmpeg:
            rep["reason"] = "no_ffmpeg"
            return rep
        out_dir = ensure_dir(os.path.join(str(folder), "motion_overlay"))
        out_path = os.path.join(out_dir, "overlay_cut_%03d.mp4" % int(cut_no))
        base = Image.open(str(base_image)).convert("RGB")
        w, h = base.size
        frames = max(2, int(math.ceil(dur * float(fps))))
        cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "%dx%d" % (w, h), "-r", str(int(fps)), "-i", "-",
               "-c:v", "libx264", "-preset", str(preset), "-crf", str(crf),
               "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart", out_path]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, **_no_window_kwargs())
        try:
            for k in range(frames):
                if should_stop and should_stop():
                    raise InterruptedError("사용자가 중지했습니다")
                t = k / float(fps)
                im = base.copy()
                d = _Drawer(im)
                for b in beats:
                    try:
                        draw_beat(d, b, t, w=w, h=h)
                    except Exception:
                        pass
                proc.stdin.write(im.tobytes())
            proc.stdin.close()
            err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
            try:
                if proc.stderr:
                    proc.stderr.close()
            except Exception:
                pass
            rc = proc.wait()
        except InterruptedError:
            try:
                proc.kill()
            except Exception:
                pass
            raise
        except Exception as ex:
            try:
                proc.kill()
            except Exception:
                pass
            raise RuntimeError("모션 오버레이 프레임을 쓰지 못했습니다: %s" % str(ex)[:150])
        if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) < 800:
            try:
                if os.path.isfile(out_path):
                    os.remove(out_path)
            except Exception:
                pass
            rep["reason"] = "encode_fail: " + (err or ("rc=%s" % rc))[:120]
            return rep
        rep.update({"applied": True, "clip": out_path, "beats": len(beats),
                    "types": [str(b.get("type") or "") for b in beats],
                    "seconds": round(frames / float(fps), 3), "frames": frames,
                    "reason": "ok"})
    except InterruptedError:
        raise
    except Exception as ex:
        rep["reason"] = "error: " + str(ex)[:140]
    return rep


class _Drawer(object):
    """RGB 이미지 위에 RGBA 알파 블렌딩 선·도형을 그리는 얇은 래퍼(Pillow ImageDraw)."""

    def __init__(self, im):
        from PIL import ImageDraw
        self.im = im
        self.d = ImageDraw.Draw(im, "RGBA")

    def __getattr__(self, name):
        return getattr(self.d, name)


# ---------------------------------------------------------------- ② 0원 도면·데이터 시각화 그래픽
def _grad_bg(w, h):
    from PIL import Image
    top = (253, 251, 246)
    bot = (233, 240, 250)
    col = Image.new("RGB", (1, h))
    px = col.load()
    for y in range(h):
        f = y / float(max(1, h - 1))
        px[0, y] = (int(top[0] + (bot[0] - top[0]) * f), int(top[1] + (bot[1] - top[1]) * f),
                    int(top[2] + (bot[2] - top[2]) * f))
    return col.resize((w, h), Image.BILINEAR)


def _grid(d, w, h, color=(36, 70, 130, 26), step=96):
    x = step
    while x < w:
        d.line([(x, 0), (x, h)], fill=color, width=2)
        x += step
    y = step
    while y < h:
        d.line([(0, y), (w, y)], fill=color, width=2)
        y += step


def _g_panel(d, x, y, pw, ph, top=(198, 210, 226), edge=(36, 50, 74), stripes=True):
    """철판 가림막 판넬 도해(약간 기울인 등각 느낌 없이 정면 투시)."""
    d.rectangle([x, y, x + pw, y + ph], fill=tuple(top) + (255,), outline=tuple(edge) + (255,), width=6)
    if stripes:
        sx = x + pw // 4
        while sx < x + pw:
            d.line([(sx, y + 4), (sx, y + ph - 4)], fill=(120, 140, 168, 150), width=3)
            sx += pw // 4


def _g_post(d, x, y0, y1, w=24, color=(120, 137, 158)):
    d.rectangle([x - w // 2, y0, x + w // 2, y1], fill=tuple(color) + (255,),
                outline=(36, 50, 74, 255), width=4)


def _g_ground(d, y, x0=ART_X0 - 60, x1=ART_X1 + 20):
    d.rectangle([x0, y, x1, y + 42], fill=(196, 165, 120, 255), outline=(110, 84, 52, 255), width=4)
    d.rectangle([x0, y + 42, x1, y + 84], fill=(176, 144, 100, 255), outline=(110, 84, 52, 255), width=4)


def _g_wind_scene(d, w, h, accent):
    """가림막 + 바람 벡터 + 힘 화살표 구성."""
    _g_ground(d, 660)
    _g_panel(d, 640, 250, 680, 410)
    for px in (640, 980, 1320):
        _g_post(d, px, 250, 720)
    # 대각 버팀대
    d.line([(1320, 300), (1560, 660)], fill=(36, 50, 74, 255), width=14)
    d.line([(1320, 300), (1560, 660)], fill=(160, 174, 192, 255), width=8)
    # 바람 화살표 (좌 → 우)
    for i, y in enumerate((330, 450, 570)):
        _arrow(d, 170, y, 610 - i * 24, y, 1.0, color=C_BLUE, width=18)
        d.line([(210, y - 28), (420, y - 28)], fill=(37, 99, 235, 130), width=6)
    # 판넬이 받는 하중 화살표
    for y in (340, 470, 590):
        _arrow(d, 560, y, 660, y, 1.0, color=C_ORANGE, width=14)
    # 지면으로 내려가는 힘
    _arrow(d, 1560, 660, 1560, 800, 1.0, color=C_TEAL, width=14)
    return "wind"


def _g_ground_scene(d, w, h, accent, label="", value=None):
    """땅속 단면도 — 지면 아래 기둥 + 깊이 치수선."""
    _g_ground(d, 380)
    _g_panel(d, 560, 170, 700, 220)
    _g_post(d, 760, 170, 760, w=30)
    _g_post(d, 1060, 170, 760, w=30)
    # 깊이 치수선
    x0, x1 = 1200, 1500
    d.line([(x0, 384), (x0, 730)], fill=(255, 255, 255, 230), width=22)
    d.line([(x0, 384), (x0, 730)], fill=tuple(C_NAVY) + (255,), width=12)
    _tick(d, x0, 384, math.pi / 2, ln=36, color=C_NAVY, width=10)
    _tick(d, x0, 730, math.pi / 2, ln=36, color=C_NAVY, width=10)
    _arrow(d, x0, 400, x0, 720, 1.0, color=C_ORANGE, width=12, halo=False)
    # 흙 입자 점
    for k in range(18):
        px = 250 + (k * 137) % 1500
        py = 470 + (k * 53) % 270
        d.ellipse([px, py, px + 12, py + 12], fill=(120, 92, 58, 200))
    if label:
        _label_pill(d, 1360, 550, label, size=66)
    return "ground"


def _g_brace_scene(d, w, h, accent, label=""):
    """삼각 버팀대 — 판넬 + 사선 버팀 + 삼각형 강조."""
    _g_ground(d, 640)
    _g_panel(d, 560, 200, 520, 440)
    for px in (560, 820, 1080):
        _g_post(d, px, 200, 700)
    d.line([(1080, 250), (1420, 650)], fill=(255, 255, 255, 220), width=24)
    d.line([(1080, 250), (1420, 650)], fill=(36, 50, 74, 255), width=14)
    d.line([(1080, 250), (1420, 650)], fill=(160, 174, 192, 255), width=7)
    _triangle(d, 1200, 470, 210, 1.0, color=C_ORANGE)
    _arrow(d, 1420, 650, 1420, 800, 1.0, color=C_TEAL, width=14)
    if label:
        _label_pill(d, 380, 330, label, size=60)
    return "brace"


def _g_load_scene(d, w, h, accent, label=""):
    """하중 분산 — 보 위 하중 화살표 + 지면으로 내려가는 힘."""
    d.line([(360, 300), (1560, 300)], fill=(36, 50, 74, 255), width=26)
    d.line([(360, 300), (1560, 300)], fill=(160, 174, 192, 255), width=12)
    for k in range(5):
        x = 460 + k * 250
        _arrow(d, x, 150, x, 285, 1.0, color=C_ORANGE, width=16)
        _g_post(d, x, 300, 620)
    _g_ground(d, 620)
    _bars(d, 420, 690, 460, 120, 1.0, color=C_BLUE, n=3)
    for k in range(2):
        _arrow(d, 1060 + k * 220, 620, 1060 + k * 220, 790, 1.0, color=C_TEAL, width=14)
    if label:
        _label_pill(d, 1450, 730, label, size=56)
    return "load"


def _g_dimension_scene(d, w, h, accent, label="", value=None, unit="m"):
    """치수 도해 — 큰 눈금자 + 값 + 비교 막대.

    v2.3.76 — 유효한 수치(양수)나 라벨이 없으면 '0' 을 그리지 않고 수치 콜아웃을 생략한다.
    """
    y = 560
    x0, x1 = 360, 1560
    d.line([(x0, y), (x1, y)], fill=(255, 255, 255, 230), width=26)
    d.line([(x0, y), (x1, y)], fill=tuple(C_NAVY) + (255,), width=14)
    _tick(d, x0, y, 0.0, ln=52, color=C_NAVY, width=12)
    _tick(d, x1, y, 0.0, ln=52, color=C_NAVY, width=12)
    for k in range(1, 10):
        tx = _lerp(x0, x1, k / 10.0)
        d.line([(tx, y - 18), (tx, y + 18)], fill=(36, 50, 74, 200), width=5)
    _arrow(d, x0 + 8, y, x1 - 8, y, 1.0, color=C_ORANGE, width=12, halo=False)
    _arrow(d, x1 - 8, y, x0 + 8, y, 1.0, color=C_ORANGE, width=12, halo=False)
    _bars(d, 700, 220, 520, 250, 1.0, color=C_BLUE, n=3)
    shown = str(label or "").strip()
    if not shown:
        try:
            v = float(value if value is not None else 0.0)
        except Exception:
            v = 0.0
        if v > 0:
            shown = "%g%s" % (v, str(unit or ""))
    if shown:
        _label_pill(d, 960, 400, shown, size=88)
    return "dimension"


def _g_mechanism_scene(d, w, h, accent, label=""):
    """기본 도해 — 중심 노드에서 갈라지는 흐름 화살표 + 데이터 막대."""
    cx, cy = 860, 470
    for i, ang in enumerate((-0.9, 0.0, 0.9)):
        ex = cx + int(340 * math.cos(ang))
        ey = cy + int(210 * math.sin(ang))
        _arrow(d, cx + int(80 * math.cos(ang)), cy + int(52 * math.sin(ang)), ex, ey, 1.0,
               color=(C_BLUE, C_ORANGE, C_TEAL)[i], width=16)
    d.ellipse([cx - 110, cy - 110, cx + 110, cy + 110], fill=(255, 255, 255, 240),
              outline=tuple(accent) + (255,), width=12)
    d.ellipse([cx - 46, cy - 46, cx + 46, cy + 46], fill=tuple(accent) + (255,))
    _bars(d, 1330, 380, 380, 300, 1.0, color=C_TEAL, n=4)
    if label:
        _label_pill(d, 960, 740, label, size=60)
    return "mechanism"


def schematic_kind(text="", variant=0):
    """문장 → 0원 도해 종류(문장 낱말 기준 · 없으면 variant 로 순환)."""
    t = str(text or "")
    if _has(t, _WIND_WORDS) or _has(t, ("바람", "가림막", "철판", "펜스")):
        return "wind"
    if _has(t, _DOWN_WORDS):
        return "ground"
    if _has(t, _TRI_WORDS):
        return "brace"
    if _has(t, _LOAD_WORDS) or _has(t, ("분산", "하중", "무게")):
        return "load"
    if _num_of(t):
        return "dimension"
    # v2.3.76 — 숫자가 없는 문장에 치수 도해를 고르면 값이 '0' 으로 찍혔다 → 치수 제외
    return ("mechanism", "load", "brace")[int(variant or 0) % 3]


def _short_keyword(text="", limit=16):
    """대사에서 짧은 핵심 표기만(문장에 실제로 있는 숫자·낱말)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    num = _num_of(t)
    if num:
        return num[2]
    for w in (_WIND_WORDS + _DOWN_WORDS + _TRI_WORDS + _UP_WORDS + _LOAD_WORDS
              + _GROW_WORDS + _BLOCK_WORDS):
        if w and w in t:
            return w
    return ""


def _shorten_words(text, limit=34):
    """공백(어절) 경계에서 자른다 — '…낮고 넓게 안 만' 처럼 낱말 중간을 자르지 않는다."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(t) <= int(limit):
        return t
    cut = t[:int(limit)]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,·-—") or t[:int(limit)]


def render_graphic(text, out_path, topic="", variant=0, w=1920, h=1080):
    """0원 도면·데이터 시각화 그래픽 1장(1920×1080 PNG)을 그린다.

    단색 배경 + 글자만 있는 카드 대신: 밝은 설계도 바탕 + 문장에 맞는 구조 도해 +
    대사 숫자/키워드를 반투명 다크네이비 알약에 얹는다.
    반환: {"path","kind","keyword","label"}
    """
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    accent = (C_ORANGE, C_BLUE, C_TEAL)[int(variant or 0) % 3]
    im = _grad_bg(w, h)
    d = ImageDraw.Draw(im, "RGBA")
    _grid(d, w, h)
    # 상단 제목 띠(주제 — 영상 제목 앞머리)
    from . import health as hm
    tp = re.sub(r"\s+", " ", str(topic or "")).strip()
    if tp:
        f_t = hm._font(42, True)
        head = _shorten_words(tp, 34)
        try:
            tw = int(hm._probe().textlength(head, font=f_t)) if f_t is not None else 0
        except Exception:
            tw = 0
        d.rounded_rectangle([150, 110, 150 + tw + 70, 186], radius=18,
                            fill=(255, 252, 244, 225), outline=(255, 190, 70, 255), width=4)
        d.rounded_rectangle([162, 124, 174, 172], radius=4, fill=tuple(accent) + (255,))
        if f_t is not None:
            d.text((190, 122), head, font=f_t, fill=(24, 30, 40, 255))
    kind = schematic_kind(text, variant)
    label = _short_keyword(text)
    num = _num_of(text)
    if kind == "wind":
        _g_wind_scene(d, w, h, accent)
    elif kind == "ground":
        _g_ground_scene(d, w, h, accent, label=label)
    elif kind == "brace":
        _g_brace_scene(d, w, h, accent, label=label)
    elif kind == "load":
        _g_load_scene(d, w, h, accent, label=label)
    elif kind == "dimension":
        _g_dimension_scene(d, w, h, accent, label=label,
                           value=(num[0] if num else None), unit=(num[1] if num else ""))
    else:
        _g_mechanism_scene(d, w, h, accent, label=label)
    # 대사 핵심어 반투명 오버레이(그림 위) — 문장에 실제로 있는 낱말만
    # (치수·땅속 도해는 그림 안에 이미 표기가 있어 두 번 얹지 않는다)
    if label and kind not in ("dimension", "ground"):
        _label_pill(d, 960, 790, label, size=54, accent=accent, fg=tuple(accent))
    im.save(out_path, "PNG")
    return {"path": out_path, "kind": kind, "keyword": label, "label": label}


def graphic_slide(text, out_path, topic="", variant=0):
    """0원 도면 그래픽 슬라이드 dict — draw_slide 가 photo 슬라이드로 그린다."""
    g = render_graphic(text, out_path, topic=topic, variant=variant)
    return {"type": "photo", "photo": out_path, "photo_url": "", "photo_id": "graphic_%s" % g["kind"],
            "photo_title": "0원 도면·시각화 그래픽", "photo_creator": "자체 제작 (0원)",
            "photo_license": "자체 제작", "photo_source": "narration_graphic",
            "photo_tags": "narration schematic diagram", "photo_query": "narration graphic",
            "photo_page": "", "narration_graphic": True, "graphic_kind": g["kind"],
            "big": "", "title": _short_keyword(text) or "", "sub": "", "theme": "ivory"}


def motion_line(rep):
    """모션 오버레이 보고 1줄 요약."""
    r = rep or {}
    return ("대사 동기화 모션 오버레이: %d컷 · 비트 %d개 · %s · 0원"
            % (int(r.get("cuts") or 0), int(r.get("beats") or 0),
               ", ".join(sorted(set(r.get("types") or []))) or "-"))
