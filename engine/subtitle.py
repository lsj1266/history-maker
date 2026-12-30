# -*- coding: utf-8 -*-
"""v2.3.0 — 하단 핵심 단어 강조 자막 (ASS/SRT).

`오부장`류 이슈 영상처럼 화면 아래에 **어두운 반투명 박스 + 흰 글씨 + 핵심 숫자/단어 노란색**
자막을 넣는다. 역사 다큐 모드는 지금처럼 무자막이 기본이고, 웹툰·실화 스토리 모드에서만 켠다.

· 장면 내레이션 글자 수에 비례해 자막 시간을 나눈다(성우 낭독 속도가 일정하기 때문).
· 숫자·퍼센트·금액·연도는 자동으로 노란색(#FFD600)으로 강조한다.
· 장면마다 작은 ASS 파일을 만들어 그 장면을 굽는 순간에 태운다
  (영상 전체를 다시 인코딩하지 않아 느려지지 않는다).
"""
import os
import re

from . import thumbnail as thumb_mod
from .util import ensure_dir

# ASS 색은 &HBBGGRR& — #FFD600 → BB=00, GG=D6, RR=FF
YELLOW = "&H00D6FF&"
WHITE = "&H00FFFFFF&"
BOX = "&H8C000000&"          # 반투명 검정(박스) — 알파 8C ≈ 55% 불투명
CUE_LIMIT = 18               # 한 줄 최대 글자 수(모바일 가독)
MIN_CUE = 0.85               # 자막 한 줄 최소 노출(초)

# 강조 대상: 숫자·금액·퍼센트·연도·개월/년 같은 단위
_EMPH_RE = re.compile(
    r"(\d[\d,]*(?:\.\d+)?\s*(?:%|퍼센트|원|만\s*원|억\s*원|천\s*원|만|억|개|명|곳|건|년|개월|일|시간|분|초|배|위)?)")


def _font_family():
    """윈도우는 맑은 고딕, 그 밖은 설치된 한글 폰트 이름."""
    if os.name == "nt":
        return "Malgun Gothic"
    for p, name in (("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf", "Noto Sans CJK KR"),
                    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", "Noto Sans CJK KR"),
                    ("/System/Library/Fonts/AppleSDGothicNeo.ttc", "Apple SD Gothic Neo")):
        if os.path.isfile(p):
            return name
    return "Noto Sans CJK KR"


def ass_time(t):
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = t % 60
    return "%d:%02d:%05.2f" % (h, m, s)


def srt_time(t):
    t = max(0.0, float(t))
    h = int(t // 3600)
    m = int((t % 3600) // 60)
    s = int(t % 60)
    ms = int(round((t - int(t)) * 1000))
    if ms >= 1000:
        s, ms = s + 1, 0
    return "%02d:%02d:%02d,%03d" % (h, m, s, ms)


def _clean(text):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t.replace("**", "").replace("{", "").replace("}", "")
    return t


def split_cues(text, limit=CUE_LIMIT):
    """내레이션 → 자막 한 줄들. 문장 → 쉼표 → 띄어쓰기 순으로 자른다."""
    out = []
    for sent in re.split(r"(?<=[.!?。…])\s+", _clean(text)):
        sent = sent.strip()
        while sent:
            if len(sent) <= limit:
                out.append(sent)
                break
            cut = -1
            for mark in (", ", " · ", " "):
                p = sent.rfind(mark, 0, limit + 1)
                if p > cut:
                    cut = p
            if cut <= 0:
                cut = limit
            piece = sent[:cut].strip(" ,")
            if piece:
                out.append(piece)
            sent = sent[cut:].strip(" ,")
    return [x for x in out if x]


def scene_cues(text, duration, limit=CUE_LIMIT, start=0.0, gap_tail=0.0):
    """장면 하나 → [{start,end,text}] (장면 로컬 시간)."""
    cues = split_cues(text, limit)
    if not cues:
        return []
    duration = max(0.4, float(duration or 0.4))
    # 꼬리(장면 사이 여백·디졸브)는 자막에 쓰지 않는다
    usable = max(0.4, duration - max(0.0, float(gap_tail or 0.0)))
    weights = [max(2, len(c)) for c in cues]
    total = float(sum(weights))
    out, acc = [], 0.0
    for c, w in zip(cues, weights):
        d = usable * w / total
        st = start + acc
        acc += d
        out.append({"start": round(st, 3), "end": round(st + max(MIN_CUE, d), 3), "text": c})
    # 마지막 자막이 장면 끝을 넘지 않게
    end_cap = start + duration
    if out and out[-1]["end"] > end_cap:
        out[-1]["end"] = round(max(out[-1]["start"] + 0.4, end_cap), 3)
    return out


def sentence_cues(sentences, limit=CUE_LIMIT):
    """v2.3.15 — 실측 문장 목록 [{text,start,end}] → 자막 줄 [{start,end,text}].

    글자 수 짐작이 아니라 실제로 만든 문장 오디오의 길이(start/end)에 맞춘다.
    """
    out = []
    for sen in sentences or []:
        try:
            st = max(0.0, float(sen.get("start") or 0.0))
            en = float(sen.get("end") if sen.get("end") is not None else st + 0.4)
        except Exception:
            continue
        if en <= st:
            en = st + 0.4
        lines = split_cues(sen.get("text") or "", limit)
        if not lines:
            continue
        weights = [max(2, len(c)) for c in lines]
        total = float(sum(weights)) or 1.0
        acc = st
        for c, w in zip(lines, weights):
            d = (en - st) * w / total
            out.append({"start": round(acc, 3),
                        "end": round(acc + max(MIN_CUE, d), 3), "text": c})
            acc += d
    return out


def build_cues(scene_audios, gap=0.8, limit=CUE_LIMIT, tail=0.8):
    """성우 장면 목록 → 장면별·전체 자막. {scenes: [[cue]], all: [cue]}

    v2.3.15 — 장면에 실측 문장 시각(sentences)이 있으면 그 시간축에 자막을 맞춘다.
    """
    per_scene, all_cues = [], []
    acc = 0.0
    for sc in scene_audios or []:
        dur = float(sc.get("duration") or 0.0)
        if sc.get("sentences"):
            cues = sentence_cues(sc.get("sentences"), limit=limit)
            cap = max(0.4, dur + float(tail))
            for c in cues:
                c["end"] = round(min(cap, max(c["start"] + 0.2, c["end"])), 3)
        else:
            cues = scene_cues(sc.get("text") or "", dur + float(tail), limit=limit,
                              start=0.0, gap_tail=float(tail))
        per_scene.append(cues)
        for c in cues:
            all_cues.append({"start": round(acc + c["start"], 3),
                             "end": round(acc + c["end"], 3), "text": c["text"]})
        acc += dur + float(gap)
    return {"scenes": per_scene, "all": all_cues}


def emphasize(text):
    """자막 한 줄 → ASS 인라인 태그(숫자·금액 노란색)."""
    t = _clean(text)
    parts = []
    pos = 0
    for m in _EMPH_RE.finditer(t):
        if m.start() > pos:
            parts.append(t[pos:m.start()])
        parts.append("{\\c%s}%s{\\c%s}" % (YELLOW, m.group(0), WHITE))
        pos = m.end()
    if pos < len(t):
        parts.append(t[pos:])
    return "".join(parts) or t


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,%(font)s,58,&H00FFFFFF,&H00FFFFFF,&H00101010,&H8C000000,-1,0,0,0,100,100,0,0,3,16,0,2,120,120,52,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_ass(cues, path, font=None):
    """자막 목록 → ASS 파일(어두운 박스 + 흰 글씨 + 노란 강조)."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    lines = [ASS_HEAD % {"font": font or _font_family()}]
    for c in cues or []:
        text = emphasize(c.get("text"))
        if not text:
            continue
        lines.append("Dialogue: 0,%s,%s,Caption,,0,0,0,,%s"
                     % (ass_time(c["start"]), ass_time(max(c["start"] + 0.2, c["end"])), text))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def write_srt(cues, path):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    out = []
    for i, c in enumerate(cues or [], 1):
        out.append("%d" % i)
        out.append("%s --> %s" % (srt_time(c["start"]),
                                  srt_time(max(c["start"] + 0.2, c["end"]))))
        out.append(_clean(c.get("text")))
        out.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path


def write_scene_files(per_scene, subs_dir, prefix="scene"):
    """장면별 ASS 파일 → {장면 인덱스: 경로}."""
    ensure_dir(subs_dir)
    out = {}
    for i, cues in enumerate(per_scene or []):
        out[i] = write_ass(cues, os.path.join(subs_dir, "%s_%03d.ass" % (prefix, i + 1)))
    return out


def filter_arg(path, cwd):
    """ffmpeg subtitles 필터 인자 — 작업 폴더(cwd) 기준 상대 경로로 안전하게."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(cwd or ".")).replace("\\", "/")
    rel = rel.replace("'", "\\'").replace(":", "\\:")
    return "subtitles=filename='%s'" % rel


# ------------------------------------------------------------------ 화면에 굽는 자막 (PIL)
# ffmpeg 의 ASS(subtitles) 필터는 시스템 폰트 설정(fontconfig)이 깨진 PC에서 글씨를 아예
# 그리지 않는다(2026-12 실제 확인). 그래서 자막 한 줄을 투명 PNG 로 미리 그려 두고
# ffmpeg overlay 로 장면 위에 얹는다 — 폰트 파일을 직접 쓰므로 어느 PC에서나 똑같이 보인다.
CAP_W, CAP_H = 1920, 1080
CAP_SIZE = 52
CAP_MARGIN_V = 54

# ================================================================== v2.3.77 — 시니어 가독성 큰 자막 프리셋
# 성재님 2026-12-30 "시니어 위한 크고 또렷한 자막 프리셋 옵션" — 인생사연 라디오(senior)에서만 쓴다.
# 기본 모드(size 52 · margin 54 · 한 줄 18자 · 외곽선 0)는 완전히 그대로다.
SENIOR_SIZE = 70              # 52 → 70 (약 +35%)
SENIOR_MARGIN_V = 66
SENIOR_CUE_LIMIT = 14         # 한 줄 글자 수를 줄여 글씨를 더 크게
SENIOR_STROKE = 4             # 검정 외곽선 4px — 밝은 배경에서도 또렷하게
SENIOR_PRESET = "senior"
CAPTION_PRESETS = {
    "default": {"key": "default", "label": "기본 자막 (모바일 가독)",
                 "size": CAP_SIZE, "marginV": CAP_MARGIN_V, "cueLimit": CUE_LIMIT, "stroke": 0},
    "senior": {"key": "senior", "label": "시니어 큰 자막 (크고 또렷하게)",
                "size": SENIOR_SIZE, "marginV": SENIOR_MARGIN_V, "cueLimit": SENIOR_CUE_LIMIT,
                "stroke": SENIOR_STROKE},
}


def normalize_caption_preset(preset=""):
    """v2.3.77 — 자막 프리셋 이름 → "default" | "senior"."""
    p = str(preset or "").strip().lower()
    if p in ("senior", "large", "big", "시니어", "큰자막", "큰 자막", "큰글씨"):
        return "senior"
    return "default"


def caption_style(preset="", settings=None, mode=""):
    """v2.3.77 — 자막 렌더 스타일 선택. senior(인생사연 라디오)나 settings.subtitlePreset='senior' 만 큰 자막.

    기존 모드·기본값은 지금과 완전히 같다(size 52 · marginV 54 · cueLimit 18 · stroke 0).
    """
    s = settings if isinstance(settings, dict) else {}
    p = normalize_caption_preset(preset)
    if p == "default" and normalize_caption_preset(s.get("subtitlePreset") or "") == "senior":
        p = "senior"
    st = dict(CAPTION_PRESETS[p])
    st["preset"] = p
    return st


def caption_font():
    return thumb_mod.find_font()


def _segments(text):
    """자막 한 줄 → [(문자열, 강조여부)] — 숫자·금액만 노란색."""
    t = _clean(text)
    out, pos = [], 0
    for m in _EMPH_RE.finditer(t):
        if m.start() > pos:
            out.append((t[pos:m.start()], False))
        out.append((m.group(0), True))
        pos = m.end()
    if pos < len(t):
        out.append((t[pos:], False))
    return out or [(t, False)]


def shorts_margin_v(h=1920):
    """v2.3.77 — 9:16 쇼츠 자막 margin_v: 자막 박스 아랫선을 화면 위에서 62% 로 올린다.

    유튜브 Shorts UI(@채널명·제목·AI 배지·관련 동영상·더보기)가 화면 위 65% 부터 시작하므로
    하단 여백 38%(1920 → 730px)를 비워 자막이 절대 UI 와 겹치지 않게 한다.
    """
    try:
        hh = float(h or 1920)
    except Exception:
        hh = 1920.0
    # +16 = 자막 박스 아래쪽 패딩(pad_y 14)이 1190 밑으로 삐져나오지 않게
    return int(round(hh * 0.38)) + 16


def render_cue_png(text, path, w=CAP_W, h=CAP_H, size=CAP_SIZE, margin_v=CAP_MARGIN_V,
                   font_path=None, stroke=0):
    """자막 한 줄 → 1920×1080 투명 PNG (아래쪽 어두운 박스 + 흰 글씨 + 숫자 노란색).

    v2.3.77 — stroke>0 이면 검정 외곽선을 둘러 시니어 큰 자막에서도 밝은 배경에 또렷하게.
    """
    from PIL import Image, ImageDraw, ImageFont
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = font_path or caption_font()
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if not fp:
        im.save(path)
        return path
    font = ImageFont.truetype(fp, size)
    segs = _segments(text)
    widths = [d.textlength(t, font=font) for t, _ in segs]
    total = sum(widths)
    max_w = int(w * 0.86)
    if total > max_w and total > 0:                 # 길면 글씨를 줄인다
        size = max(30, int(size * max_w / total))
        font = ImageFont.truetype(fp, size)
        widths = [d.textlength(t, font=font) for t, _ in segs]
        total = sum(widths)
    asc, desc = font.getmetrics()
    line_h = asc + desc
    sw = max(0, int(stroke or 0))
    if sw:
        pad_x, pad_y = int(size * 0.55), int(size * 0.30)
    else:
        pad_x, pad_y = 26, 14
    x = int((w - total) / 2)
    y = int(h - margin_v - line_h)
    box = [x - pad_x, y - pad_y, x + int(total) + pad_x, y + line_h + pad_y]
    d.rounded_rectangle(box, radius=10, fill=(0, 0, 0, 170 if sw else 140))
    cx = float(x)
    for (t, emph), wd in zip(segs, widths):
        if sw:
            d.text((cx, y), t, font=font, fill=(255, 214, 0, 255) if emph else (255, 255, 255, 255),
                   stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        else:
            d.text((cx, y), t, font=font, fill=(255, 214, 0, 255) if emph else (255, 255, 255, 255))
        cx += wd
    im.save(path, "PNG")
    return path


def render_scene_pngs(per_scene, subs_dir, prefix="cap", w=CAP_W, h=CAP_H,
                      size=CAP_SIZE, margin_v=CAP_MARGIN_V, stroke=0):
    """장면별 자막 PNG → [[{png,start,end}]] (장면 로컬 시간)."""
    ensure_dir(subs_dir)
    fp = caption_font()
    out = []
    for i, cues in enumerate(per_scene or []):
        rows = []
        for j, c in enumerate(cues or []):
            p = os.path.join(subs_dir, "%s_%03d_%02d.png" % (prefix, i + 1, j + 1))
            render_cue_png(c.get("text") or "", p, w=w, h=h, size=size, margin_v=margin_v,
                           font_path=fp, stroke=stroke)
            rows.append({"png": p, "start": float(c["start"]), "end": float(c["end"])})
        out.append(rows)
    return out


def overlay_filters(vlabel, inputs, cues, out_label="v"):
    """ffmpeg overlay 필터 — vlabel(이미 [..] 형태) 위에 자막 PNG 를 시간대별로 얹는다."""
    lines = []
    cur = vlabel if str(vlabel).startswith("[") else "[%s]" % vlabel
    name = str(vlabel).strip("[]")
    for k, c in enumerate(cues or []):
        tag = "s%s_%d" % (name, k)
        lines.append("[%d:v]scale=%d:%d,setsar=1,format=yuva420p[%s];"
                     % (c["idx"], CAP_W, CAP_H, tag))
        nxt = "o%s" % tag
        lines.append("%s[%s]overlay=0:0:enable='between(t,%.2f,%.2f)'[%s];"
                     % (cur, tag, float(c["start"]), float(c["end"]), nxt))
        cur = "[%s]" % nxt
    return "".join(lines), cur.strip("[]")


def count_emphasis(cues):
    n = 0
    for c in cues or []:
        n += len(_EMPH_RE.findall(_clean(c.get("text"))))
    return n


# ------------------------------------------------------------------ 챕터 자막 (v2.3.4)
# 글로비TV「창경궁」처럼 화면 왼쪽 아래에 **장(chapter) 제목이 잠깐 떴다 사라진다**.
# 자막(하단 대사)과 달리 박스 없이 얇은 금색 선 + 연도(금색) + 제목(흰색)만 — 다큐 스타일.
GOLD = (198, 162, 92, 255)
WHITE_A = (255, 255, 255, 255)
CH_CARD_SEC = 4.4          # 챕터 제목이 화면에 머무는 시간(초)
CH_FADE = 0.55             # 나타났다 사라지는 시간(초)
CH_CARD_W, CH_CARD_H = 1100, 210     # 전면 1920×1080 대신 카드 크기만(메모리 1/8)
CH_CARD_H2 = 262                    # v2.3.7 — 2줄 카드('동궁과 월지' / '지금의 안압지')
CREDIT_W, CREDIT_H = 720, 58        # v2.3.7 — 우하단 사진 출처 크레딧


def _split_chapter(label):
    """'1418년 · 수강궁' → ('1418년', '수강궁'). 연도가 없으면 ('', 제목)."""
    t = _clean(label)
    if "·" in t:
        a, b = t.split("·", 1)
        return a.strip(), b.strip() or a.strip()
    m = re.match(r"^\s*(\d{3,4}\s*년?)\s*,?\s*(.+)$", t)
    if m and m.group(2).strip():
        return m.group(1).strip(), m.group(2).strip()
    return "", t


def chapter_card(label, path, w=CAP_W, h=CAP_H, font_path=None, kicker="CHAPTER", sub=""):
    """챕터 제목 → 작은 투명 PNG(기본 1100×300) + 화면에 놓일 위치.

    v2.3.4 — 1920×1080 전면 PNG 를 6~8장 겹치면 4GB PC 에서 ffmpeg 가 메모리 부족으로 죽었다.
    그래서 글자가 들어갈 만큼만 큰 카드(1100×300)를 만들어 왼쪽 아래에 얹는다(메모리 1/8).

    돌려주는 값: (경로, {"x":.., "y":.., "w":1100, "h":300})
    """
    from PIL import Image, ImageDraw, ImageFont
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = font_path or caption_font()
    cw, ch = CH_CARD_W, CH_CARD_H
    if sub:
        ch = CH_CARD_H2
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if not fp:
        im.save(path)
        return path, {"x": 0, "y": 0, "w": cw, "h": ch}
    d = ImageDraw.Draw(im)
    year, title = _split_chapter(label)
    f_kick = ImageFont.truetype(fp, 22)
    f_year = ImageFont.truetype(fp, 38)
    size = 62
    f_title = ImageFont.truetype(fp, size)
    while size > 34 and d.textlength(title, font=f_title) > cw - 70:
        size -= 2
        f_title = ImageFont.truetype(fp, size)
    # 배경 박스는 글자 폭에 맞춘다 — 짧은 제목에 긴 검은 띠가 남지 않게
    tw = d.textlength(title, font=f_title)
    yw = d.textlength(year, font=f_year) if year else 0
    kw = d.textlength(" ".join(str(kicker or "CHAPTER")), font=f_kick)
    box_w = int(min(cw, max(tw, yw, kw) + 34 * 2))
    d.rounded_rectangle([0, 0, box_w, ch - 1], radius=6, fill=(0, 0, 0, 132))
    d.rectangle([0, 0, 5, ch - 1], fill=GOLD)                # 금색 세로 막대
    x = 34
    d.text((x, 16), " ".join(str(kicker or "CHAPTER")), font=f_kick, fill=GOLD)
    ty = 52
    if year:
        d.text((x, ty), year, font=f_year, fill=GOLD)
        ty += 50
    d.text((x, ty), title, font=f_title, fill=WHITE_A)
    # v2.3.7 — 둘째 줄: '지금의 안압지' 처럼 지금의 이름을 작게 (성재님이 보낸 「그날의 사진첩」 방식)
    if sub:
        f_sub = ImageFont.truetype(fp, 30)
        st = _clean(sub)
        while d.textlength(st, font=f_sub) > cw - 70 and f_sub.size > 20:
            f_sub = ImageFont.truetype(fp, f_sub.size - 2)
        d.text((x, ty + size + 10), st, font=f_sub, fill=(226, 226, 226, 235))
    im.save(path, "PNG")
    ox = max(0, int(w * 0.065) - 26)
    oy = max(0, int(h - 150) - ch)
    return path, {"x": ox, "y": oy, "w": cw, "h": ch}


def render_chapter_cards(rows, subs_dir, w=CAP_W, h=CAP_H, limit=CH_CARD_SEC,
                         fade=CH_FADE):
    """[{label, scene, duration?}] → {장면 번호: [{png,start,end,fade,x,y}]} (장면 로컬 시간).

    첫 챕터(0:00)는 장면이 시작되자마자 뜨고, 나머지도 장면 머리에서 뜬다.
    장면이 짧아 카드가 장면 끝을 넘으면 그 장면 길이에 맞춰 줄인다.
    """
    ensure_dir(subs_dir)
    fp = caption_font()
    out = {}
    for i, r in enumerate(rows or []):
        scene = int(r.get("scene") or 0)
        dur = float(r.get("duration") or limit)
        end = max(0.8, min(float(limit), dur - 0.15))
        p = os.path.join(subs_dir, "chapter_%03d.png" % (i + 1))
        _p, pos = chapter_card(r.get("label") or "", p, w=w, h=h, font_path=fp,
                               sub=r.get("sub") or "")
        cue = {"png": p, "start": 0.0, "end": round(end, 3), "fade": float(fade)}
        cue.update(pos)
        out.setdefault(scene, []).append(cue)
    return out


# ------------------------------------------------------------------ 사진 출처 크레딧 (v2.3.7)
# 실제 옛 사진(Wikimedia Commons 등)을 쓸 때 화면 우하단에 작게 남긴다 — 라이선스 표기 의무.
#   '사진 출처 · CC BY-SA 4.0' / '1915년 사진 · 사진 출처 · 퍼블릭 도메인'
def credit_card(text, path, w=CAP_W, h=CAP_H, font_path=None):
    """크레딧 한 줄 → 작은 투명 PNG + 화면 오른쪽 아래 위치."""
    from PIL import Image, ImageDraw, ImageFont
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = font_path or caption_font()
    cw, ch = CREDIT_W, CREDIT_H
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    if not fp:
        im.save(path)
        return path, {"x": 0, "y": 0, "w": cw, "h": ch}
    d = ImageDraw.Draw(im)
    t = _clean(text)
    size = 26
    f = ImageFont.truetype(fp, size)
    while size > 16 and d.textlength(t, font=f) > cw - 44:
        size -= 1
        f = ImageFont.truetype(fp, size)
    tw = d.textlength(t, font=f)
    box_w = int(min(cw, tw + 36))
    # 박스를 카드 오른쪽 끝에 붙여 그린다 — 화면 오른쪽 여백에 딱 맞게 놓기 위해서
    bx = cw - box_w
    d.rounded_rectangle([bx, 0, cw - 1, ch - 1], radius=5, fill=(0, 0, 0, 108))
    d.text((bx + 18, (ch - size) / 2 - 3), t, font=f, fill=(240, 240, 240, 215))
    im.save(path, "PNG")
    ox = max(0, int(w) - cw - 46)
    oy = max(0, int(h) - ch - 34)
    return path, {"x": ox, "y": oy, "w": cw, "h": ch}


def render_credit_cards(rows, subs_dir, w=CAP_W, h=CAP_H, fade=0.5):
    """[{text, scene, duration}] → {장면 번호: [{png,start,end,fade,x,y}]}.

    크레딧은 장면이 바뀔 때까지 계속 떠 있는다(옛 사진마다 출처를 밝혀야 한다).
    """
    ensure_dir(subs_dir)
    fp = caption_font()
    out = {}
    for i, r in enumerate(rows or []):
        scene = int(r.get("scene") or 0)
        dur = float(r.get("duration") or 0.0)
        if dur <= 0.6:
            continue
        p = os.path.join(subs_dir, "credit_%03d.png" % (i + 1))
        _p, pos = credit_card(r.get("text") or "", p, w=w, h=h, font_path=fp)
        cue = {"png": p, "start": 0.15, "end": round(max(0.5, dur - 0.15), 3), "fade": float(fade)}
        cue.update(pos)
        out.setdefault(scene, []).append(cue)
    return out
