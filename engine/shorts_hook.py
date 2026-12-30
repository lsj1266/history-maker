# -*- coding: utf-8 -*-
"""v2.3.74 — 🎯 쇼츠 마지막 2.5초 '본편 유입 엔딩 훅' (0원 · 결정적 · 유료 API 0회).

성재님 2026-12-29 17:22 `"그래 해봐"` — 쇼츠는 `500~1,237회` 타는데 본편은 `2~15회`.
앞으로 만들어지는 쇼츠(`알고보면 TV` · `머니체크 TV` · `cutaway` 단면도 공통)의
**마지막 2~2.5초**에 본편으로 사람을 보내는 '엔딩 훅'을 그린다.

  ① 엔딩 내레이션 1줄  — `진짜 이유는 아래 본편에서`
     · `cliffhanger()` 가 잘라 낸 구간이 **핵심 반전(반전 표지 문장) 직전**이면 그 문장 앞에서
       끊는다. 문장 중간에서 끊길 자리면 직전 문장 경계로 살짝 줄인다(최대 2.5초 · 60% 이상 유지).
       길이를 늘리지 않는다(강제 길이 초과 0).
  ② 움직이는 아래쪽 화살표 + 선명한 CTA 배지 — `↓ 전체 원리는 아래 관련 동영상`
     · 0원 Pillow 오버레이(Pretendard Bold/ExtraBold · OFL 번들) 8단계 바운스.
     · 자막/HUD 와 겹침 0 + v2.3.77 유튜브 Shorts UI 위(화면 위 62% = 1190px): 720×1280 건강 프레임
       (안전 가로 58~605 → 1080 기준 87~907)과 자막 박스(0.51H → 980) 아래 992~1172. cutaway 는
       자막 캡슐(SUB_BOTTOM 1190) 위 · HUD 아래(912~1056 · 1080×1920 좌표). 카드(4초 끝카드)도 992~1172.
  ③ 설명란·고정댓글 초안 — `shorts_funnel`/`shorts_description`/`with_hook_guide` 가
     첫 줄 유도 문구를 유지한 채 엔딩 훅 한 줄을 붙인다.

설정(기본 ON · 끄려면 `shortsHook: false`, 길이는 `shortsHookSec` 2.0~2.5):
    {"shortsHook": true, "shortsHookSec": 2.5}
원격 명령(cutaway 등)은 `"endingHook": false` 로 끌 수 있다.

    enabled(settings=None, cmd=None)      → True/False
    hook_sec(settings=None, cmd=None)     → 2.0~2.5
    cliffhanger(plan, scenes, start, dur) → (new_dur, info)
    build_sequence(out_dir, kind)         → 8단계 PNG 묶음 {"pattern": ..., "fps": 8, ...}
    make_layer(kind, phase)               → PIL RGBA 오버레이 1장
    hook_guide(main_url="", main_title="") → 설명란·고정댓글용 유도 한 줄
"""
import math
import os
import re

from PIL import Image, ImageDraw, ImageFont

HOOK_SEC = 2.5                   # 마지막 2.5초
HOOK_SEC_MIN = 2.0
HOOK_SEC_MAX = 2.5
HOOK_LINE = "진짜 이유는 아래 본편에서"
CTA_TEXT = "↓ 전체 원리는 아래 관련 동영상"
CTA_PLAIN = "전체 원리는 아래 관련 동영상"      # 화살표 기호는 벡터로 따로 그린다
HOOK_SETTING = "shortsHook"
HOOK_SEC_SETTING = "shortsHookSec"
PHASES = 8                       # 화살표 바운스 8단계
SEQ_FPS = 8                      # 초당 8단계 → 1초에 한 번 톡 튀는 바운스
SALVAGE_RATIO = 0.90             # 대본이 최소 글자 수의 90% 이상이면 살린다

# 색 — 고대비 (노란 배지 + 짙은 네이비 글씨 + 크림 훅 칩)
GOLD = (255, 205, 48)
GOLD_HI = (255, 232, 130)
NAVY = (12, 22, 40)
INK = (16, 26, 46)
CREAM = (255, 252, 244)
GOLD_LINE = (255, 190, 70)
SHADOW = (0, 0, 0)

# 레이아웃(출력 해상도 px) — 1080×1920
# v2.3.77 — 📱 유튜브 Shorts 하단 UI 안전 구역(engine/shorts_safe.py): UI 가 화면 위 65%(1248px)부터
#   시작해서(성재님 12-30 10:37 폰 캡처: 자막이 @채널명·제목·AI 배지·관련 동영상과 겹침) 훅 칩·CTA 배지·
#   화살표는 모두 화면 위 62%(safe_bottom(1920)=1190px) 위에서 끝난다.
#  · health : 건강 쇼츠 프레임(720×1280 ×1.5) — 자막 박스(0.51H ×1.5=980) 아래 992~1172
#  · card   : 4초 끝카드(1080×1920) — 카드 글씨(≈956) 아래 992~1172
#  · cutaway: 컷어웨이 1080×1920 좌표계 — 자막 캡슐(SUB_BOTTOM 1190 · 2줄 위끝 ≈1068) 위 912~1056
LAYOUTS = {
    "health": {"w": 1080, "h": 1920, "left": 87, "right": 907,
               "hookTop": 992, "hookH": 78, "hookFont": 40,
               "gap": 14, "ctaH": 88, "ctaFont": 40,
               "arrowW": 34, "arrowH": 44, "bounce": 12, "pad": 32},
    "card": {"w": 1080, "h": 1920, "left": 70, "right": 1010,
             "hookTop": 992, "hookH": 78, "hookFont": 40,
             "gap": 14, "ctaH": 88, "ctaFont": 40,
             "arrowW": 34, "arrowH": 44, "bounce": 12, "pad": 32},
    "cutaway": {"w": 1080, "h": 1920, "left": 80, "right": 1000,
                "hookTop": 912, "hookH": 62, "hookFont": 32,
                "gap": 12, "ctaH": 70, "ctaFont": 32,
                "arrowW": 28, "arrowH": 36, "bounce": 10, "pad": 26},
}
HOOK_KINDS = tuple(LAYOUTS.keys())


# ================================================================== 설정
def _truthy(v, default=True):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    t = str(v).strip().lower()
    if t in ("0", "false", "off", "no", "n", "아니", "아니오", "끔", "비활성"):
        return False
    if t in ("1", "true", "on", "yes", "y", "네", "켬", "활성"):
        return True
    return default


def enabled(settings=None, cmd=None, default=True):
    """엔딩 훅 ON/OFF — 기본 ON. cmd.endingHook > settings.shortsHook."""
    if isinstance(cmd, dict) and cmd.get("endingHook") is not None:
        return _truthy(cmd.get("endingHook"), default)
    if isinstance(settings, dict) and settings.get(HOOK_SETTING) is not None:
        return _truthy(settings.get(HOOK_SETTING), default)
    return bool(default)


def hook_sec(settings=None, cmd=None):
    """엔딩 훅 길이(초) — 2.0~2.5 로 자른다."""
    v = None
    if isinstance(cmd, dict) and cmd.get("hookSec") is not None:
        v = cmd.get("hookSec")
    elif isinstance(settings, dict) and settings.get(HOOK_SEC_SETTING) is not None:
        v = settings.get(HOOK_SEC_SETTING)
    try:
        x = float(v)
    except Exception:
        x = HOOK_SEC
    if math.isnan(x) or x <= 0:
        x = HOOK_SEC
    return round(max(HOOK_SEC_MIN, min(HOOK_SEC_MAX, x)), 2)


def hook_line(settings=None, main_title=""):
    """엔딩 내레이션 1줄 — 기본 `진짜 이유는 아래 본편에서`."""
    if isinstance(settings, dict):
        custom = str(settings.get("shortsHookLine") or "").strip()
        if custom:
            return custom[:40]
    return HOOK_LINE


def cta_text(settings=None):
    if isinstance(settings, dict):
        custom = str(settings.get("shortsHookCta") or "").strip()
        if custom:
            return custom[:40]
    return CTA_TEXT


def hook_guide(main_url="", main_title=""):
    """설명란·고정댓글에 붙는 유도 한 줄 (본편 링크 포함)."""
    url = str(main_url or "").strip()
    s = HOOK_LINE
    if main_title:
        s += " · " + str(main_title).strip()[:60]
    if url:
        s += " ▶ " + url
    return s


def pinned_comment_draft(main_url="", main_title=""):
    """v2.3.74 — 쇼츠→본편 클릭을 유도하는 짧은 고정댓글 초안 1줄."""
    url = str(main_url or "").strip() or "{MAIN_VIDEO_URL}"
    return (HOOK_LINE + " ▶ 본편 전체 보기 " + url)[:200]


def first_comment(main_url="", main_title=""):
    """업로드 직후 commentThreads.insert 로 다는 첫 댓글 문구 (핀 고정은 API 미지원)."""
    url = str(main_url or "").strip()
    if url:
        return (HOOK_LINE + " ▶ 본편 전체 보기 " + url)[:300]
    return (HOOK_LINE + " — 전체 원리는 채널 본편 영상에서 이어서 확인하세요.")[:300]


def with_hook_guide(desc, main_url="", main_title="", ai_disclosure=""):
    """설명란에 엔딩 훅 유도 한 줄을 넣는다 — 이미 있으면 그대로.

    AI 표시 문구가 있으면 그 앞에 끼워 넣어 첫 줄(기존 문구)과 끝 문구를 둘 다 지킨다.
    """
    d = str(desc or "").strip()
    guide = hook_guide(main_url, main_title)
    if HOOK_LINE in d:
        return d
    if not d:
        return guide
    dis = str(ai_disclosure or "").strip()
    if dis and dis in d:
        head, tail = d.split(dis, 1)
        head = head.rstrip()
        return ((head + "\n\n" if head else "") + guide + "\n\n" + dis + tail).strip()
    return (d + "\n\n" + guide).strip()


# ================================================================== 문장 시각 · 반전 앞 끊기
_REVEAL_WORDS = (
    "그런데", "하지만", "그러나", "바로 그때", "그 순간", "진짜", "사실은", "비밀은",
    "반전", "정체는", "이유는", "문제는", "결국", "알고 보면", "알고보면", "의외로",
)


def _reveal_score(text):
    t = str(text or "")
    if not t.strip():
        return 0.0
    s = 0.0
    for w in _REVEAL_WORDS:
        if w in t:
            s += 1.5
    s += 1.2 * min(3, t.count("?"))
    s += 0.6 * min(4, len(re.findall(r"\d", t)))
    s += min(1.0, len(t) / 260.0)
    return round(s, 3)


def sentence_times(scene_plan, scenes, xfade=None):
    """장면별 대본을 문장 단위 [{start, end, text, scene}] 로 나눈다.

    문장 길이 비례(장면 시간 안에서 글자 수 비율) 로 시작 시각을 추정한다.
    """
    plan = list(scene_plan or [])
    texts = [str((s or {}).get("text") or "") for s in (scenes or [])]
    if not texts:
        texts = [str((s or {}).get("text") or "") for s in plan]
    xf = 0.8 if xfade is None else float(xfade)
    offs, acc = [], 0.0
    for sc in plan:
        offs.append(acc)
        acc += max(0.0, float((sc or {}).get("duration") or 0.0) - xf)
    out = []
    for i, sc in enumerate(plan):
        dur = max(0.0, float((sc or {}).get("duration") or 0.0))
        t = re.sub(r"\s+", " ", texts[i] if i < len(texts) else "").strip()
        if not t or dur <= 0:
            continue
        parts = [p.strip() for p in re.split(r"(?<=[.!?。？！])\s+", t) if p.strip()]
        if not parts:
            parts = [t]
        total_chars = sum(len(p) for p in parts) or 1
        cur = offs[i]
        for p in parts:
            seg = dur * (len(p) / float(total_chars))
            out.append({"start": round(cur, 3), "end": round(cur + seg, 3),
                        "text": p, "scene": i})
            cur += seg
    return out


def cliffhanger(scene_plan, scenes, start, dur, xfade=None, max_trim=2.5,
                min_ratio=0.6, min_keep=15.0):
    """쇼츠 잘라 낸 구간을 **핵심 반전 직전**에서 끊는다 → (new_dur, info).

    · 반전 표지가 강한 문장이 구간 뒤쪽(40% 이후)에 있으면 그 문장 '앞'에서 자른다.
    · 아니면 구간 끝이 문장 중간일 때, 직전 문장 경계까지 2.5초 이내로 살짝 줄인다.
    · 길이는 절대 늘리지 않는다(<= dur). 너무 짧아지면(60% 미만) 그대로 둔다.
    """
    dur = round(float(dur or 0.0), 3)
    info = {"trimmed": False, "reason": "", "beforeReveal": False, "cutSec": 0.0,
            "revealText": "", "from": dur, "to": dur, "line": HOOK_LINE}
    try:
        start = float(start or 0.0)
    except Exception:
        start = 0.0
    if dur <= 0 or not scene_plan:
        return dur, info
    try:
        sents = sentence_times(scene_plan, scenes, xfade=xfade)
    except Exception:
        return dur, info
    if not sents:
        return dur, info
    end = start + dur
    floor_dur = max(min_keep, dur * float(min_ratio))
    # ① 핵심 반전 문장 앞에서 끊기
    best, best_sc = None, 0.0
    for s in sents:
        if s["start"] < start + dur * 0.4 or s["start"] > end - 0.8:
            continue
        if len(s["text"]) < 8:
            continue
        sc = _reveal_score(s["text"])
        if sc > best_sc:
            best, best_sc = s, sc
    if best is not None and best_sc >= 2.5:
        new_dur = round(best["start"] - start, 2)
        if new_dur >= floor_dur:
            info.update(trimmed=True, reason="before_reveal", beforeReveal=True,
                        cutSec=round(dur - new_dur, 2), revealText=best["text"][:80],
                        to=new_dur)
            return new_dur, info
    # ② 문장 경계로 살짝 줄이기 (끝이 문장 중간일 때)
    holder = None
    for s in sents:
        if s["start"] < end - 0.05 < s["end"] - 0.05:
            holder = s
            break
    if holder is not None:
        cut = round(end - holder["start"], 3)
        new_dur = round(holder["start"] - start, 2)
        if 0.05 < cut <= float(max_trim) and new_dur >= floor_dur:
            info.update(trimmed=True, reason="sentence_boundary",
                        cutSec=round(dur - new_dur, 2), to=new_dur)
            return new_dur, info
    return dur, info


# ================================================================== 그리기 (0원 Pillow)
def _font_file(weight="bold"):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    base = os.path.join(root, "assets", "fonts")
    name = "Pretendard-ExtraBold.otf" if str(weight).lower() in ("extrabold", "black") \
        else "Pretendard-Bold.otf"
    p = os.path.join(base, name)
    if os.path.isfile(p):
        return p
    try:
        from . import thumbnail as thumb_mod
        return thumb_mod.find_font(bold=True) or thumb_mod.find_font() or ""
    except Exception:
        return ""


def _font(size, weight="bold"):
    fp = _font_file(weight) or _font_file("bold")
    if not fp:
        return None
    try:
        return ImageFont.truetype(fp, int(size))
    except Exception:
        return None


def bounce_dy(phase, amp=12):
    """아래쪽 화살표 바운스 오프셋(px) — 0 → amp → 0, 8단계."""
    k = int(phase) % PHASES
    return int(round(float(amp) * 0.5 * (1.0 - math.cos(2.0 * math.pi * k / float(PHASES)))))


def pulse(phase):
    """배지 글로우 0..1 (화살표와 반대 위상)."""
    k = int(phase) % PHASES
    return round(0.5 + 0.5 * math.cos(2.0 * math.pi * k / float(PHASES)), 3)


def _text_w(draw, text, font):
    try:
        bb = draw.textbbox((0, 0), str(text), font=font)
    except Exception:
        bb = draw.textbbox((0, 0), str(text or ""), font=font)
    return max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1]), bb


def _fit_size(draw, text, kind, max_w, weight="bold", floor=20):
    lay = LAYOUTS.get(kind) or LAYOUTS["health"]
    size = int(lay.get("hookFont" if weight == "bold" else "ctaFont") or 40)
    while size >= floor:
        f = _font(size, weight)
        if f is None:
            return None
        if _text_w(draw, text, f)[0] <= max_w:
            return f
        size -= 2
    return _font(floor, weight)


def _rrect(draw, box, r, fill=None, outline=None, width=1):
    try:
        draw.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)
    except Exception:
        draw.rectangle(box, fill=fill, outline=outline, width=width)


def _draw_arrow(draw, cx, cy, w, h, dy, color=INK):
    """벡터 아래쪽 화살표 — 몸통 + 삼각 머리."""
    x0 = int(round(cx - w / 2.0))
    x1 = int(round(cx + w / 2.0))
    top = int(round(cy - h / 2.0 + dy))
    bot = int(round(cy + h / 2.0 + dy))
    shaft_w = max(5, int(round(w * 0.30)))
    head_h = int(round(h * 0.46))
    mid = bot - head_h
    draw.rectangle([cx - shaft_w / 2.0, top, cx + shaft_w / 2.0, mid + 2], fill=color)
    draw.polygon([(x0, mid), (x1, mid), (cx, bot)], fill=color)
    return (int(x0), int(top), int(x1), int(bot))


def make_layer(kind="health", phase=0, line=None, cta=None, settings=None):
    """엔딩 훅 오버레이 1장(RGBA · 해당 종류 해상도) → (PIL.Image, info)."""
    kind = str(kind or "health").lower()
    lay = dict(LAYOUTS.get(kind) or LAYOUTS["health"])
    w, h = int(lay["w"]), int(lay["h"])
    line = str(line if line is not None else hook_line(settings)).strip() or HOOK_LINE
    cta_raw = str(cta if cta is not None else cta_text(settings)).strip() or CTA_TEXT
    cta_plain = cta_raw
    if cta_plain.startswith("↓"):
        cta_plain = cta_plain.lstrip("↓").strip()
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = (lay["left"] + lay["right"]) / 2.0
    max_w = int(lay["right"] - lay["left"])
    info = {"kind": kind, "size": (w, h), "phase": int(phase) % PHASES,
            "line": line, "ctaText": CTA_TEXT if cta_raw.startswith("↓") else cta_raw,
            "hookBox": None, "ctaBox": None, "arrowBox": None}

    # ---------- ① 엔딩 내레이션 1줄 칩 (짙은 네이비 + 골드 테두리)
    pad_x = int(lay["pad"])
    hf = _fit_size(draw, line, kind, max_w - pad_x * 2, weight="bold", floor=18)
    if hf is not None:
        tw, th, bb = _text_w(draw, line, hf)
        bw = min(max_w, int(tw + pad_x * 2))
        bh = int(lay["hookH"])
        x0 = int(round(max(lay["left"], min(lay["right"] - bw, cx - bw / 2.0))))
        y0 = int(lay["hookTop"])
        box = (x0, y0, x0 + bw, y0 + bh)
        _rrect(draw, (x0 + 2, y0 + 5, x0 + bw + 2, y0 + bh + 5), 18, fill=(0, 0, 0, 80))
        _rrect(draw, box, 18, fill=NAVY + (255,), outline=GOLD_LINE + (255,), width=3)
        # 위쪽 밝은 띠 — RGBA 직접 그리기라 반투명 대신 불투명 혼합색을 쓴다
        _rrect(draw, (x0 + 4, y0 + 4, x0 + bw - 4, y0 + int(bh * 0.44)), 14,
               fill=(27, 40, 64, 255))
        tx = box[0] + (bw - tw) / 2.0 - bb[0]
        ty = y0 + (bh - th) / 2.0 - bb[1]
        draw.text((tx, ty), line, font=hf, fill=CREAM + (255,))
        info["hookBox"] = box

        # ---------- ② 선명한 CTA 배지 + 움직이는 아래쪽 화살표
        gap = int(lay["gap"])
        cy0 = y0 + bh + gap
        ch = int(lay["ctaH"])
        cf = _fit_size(draw, cta_plain, kind, max_w - (pad_x * 2 + lay["arrowW"] + 12),
                       weight="extrabold", floor=18)
        if cf is not None:
            ctw, cth, cbb = _text_w(draw, cta_plain, cf)
            cw = min(max_w, int(pad_x * 2 + lay["arrowW"] + 12 + ctw))
            cx0 = int(round(max(lay["left"], min(lay["right"] - cw, cx - cw / 2.0))))
            cbox = (cx0, cy0, cx0 + cw, cy0 + ch)
            pl = pulse(phase)
            # 글로우 링(반짝)
            if pl > 0.05:
                _rrect(draw, (cx0 - 6, cy0 - 6, cx0 + cw + 6, cy0 + ch + 6), 25,
                       outline=GOLD_HI + (int(80 + 130 * pl),), width=5)
            _rrect(draw, (cx0 + 2, cy0 + 6, cx0 + cw + 2, cy0 + ch + 6), 20, fill=(0, 0, 0, 96))
            _rrect(draw, cbox, 20, fill=GOLD + (255,), outline=INK + (255,), width=5)
            _rrect(draw, (cx0 + 5, cy0 + 4, cx0 + cw - 5, cy0 + int(ch * 0.46)), 15,
                   fill=(255, 224, 108, 255))
            # 화살표 — 바운스
            dy = bounce_dy(phase, lay["bounce"])
            ax = cx0 + pad_x + lay["arrowW"] / 2.0
            acy = cy0 + ch / 2.0
            abox = _draw_arrow(draw, ax, acy, lay["arrowW"], lay["arrowH"], dy, color=INK + (255,))
            # 글씨
            tx2 = cx0 + pad_x + lay["arrowW"] + 12 - cbb[0]
            ty2 = cy0 + (ch - cth) / 2.0 - cbb[1]
            draw.text((tx2, ty2), cta_plain, font=cf, fill=INK + (255,))
            info["ctaBox"] = cbox
            info["arrowBox"] = abox
            info["arrowDy"] = dy
    info["fontPath"] = _font_file("bold")
    info["ctaFontPath"] = _font_file("extrabold")
    return img, info


def make_layer_file(path, kind="health", phase=0, line=None, cta=None, settings=None):
    img, info = make_layer(kind, phase, line=line, cta=cta, settings=settings)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    img.save(path, "PNG")
    info["path"] = path
    return info


def build_sequence(out_dir, kind="health", line=None, cta=None, settings=None,
                   phases=PHASES):
    """바운스 8단계 PNG 묶음 → {"dir","pattern","count","fps","files",...}.

    ffmpeg 가 ffmpeg loop 필터(8단계 · 1초 주기 반복) 로 읽어 오버레이한다.
    """
    os.makedirs(out_dir, exist_ok=True)
    files = []
    infos = []
    for k in range(int(phases)):
        p = os.path.join(out_dir, "hook_%02d.png" % k)
        inf = make_layer_file(p, kind=kind, phase=k, line=line, cta=cta, settings=settings)
        files.append(p)
        infos.append(inf)
    return {"dir": out_dir, "pattern": os.path.join(out_dir, "hook_%02d.png"),
            "count": int(phases), "fps": int(SEQ_FPS), "files": files,
            "kind": kind, "line": infos[0]["line"] if infos else HOOK_LINE,
            "ctaText": infos[0]["ctaText"] if infos else CTA_TEXT,
            "sec": HOOK_SEC, "layout": LAYOUTS.get(kind) or LAYOUTS["health"],
            "hookBox": infos[0]["hookBox"], "ctaBox": infos[0]["ctaBox"]}


def hook_window(total_sec, sec=None):
    """영상 전체 길이에서 마지막 훅 구간 (start, end) — 길이를 늘리지 않는다."""
    try:
        total = float(total_sec or 0.0)
    except Exception:
        total = 0.0
    h = float(sec or HOOK_SEC)
    h = max(HOOK_SEC_MIN, min(HOOK_SEC_MAX, h))
    if total <= 0:
        return 0.0, h
    h = min(h, total)
    return round(max(0.0, total - h), 3), round(total, 3)


def phase_at(t_rel, fps=SEQ_FPS):
    """훅 구간 안 상대 시각(초) → 단계 번호."""
    try:
        return int(max(0.0, float(t_rel)) * float(fps)) % PHASES
    except Exception:
        return 0


def composite(frame_rgb, layers, t_rel, fps=SEQ_FPS):
    """cutaway 렌더 루프용 — 프레임(RGB)에 단계 레이어를 합성한다."""
    if not layers:
        return frame_rgb
    k = phase_at(t_rel, fps=fps) % len(layers)
    base = frame_rgb.convert("RGBA")
    base.alpha_composite(layers[k])
    return base.convert("RGB")
