# -*- coding: utf-8 -*-
"""0원 유튜브 역사 다큐 스튜디오 — 썸네일 생성기 (Pillow)."""
import os
import re

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# v2.3.3 — 썸네일 기본 문구
#  전에는 메타 JSON 이 잘려 thumbnail_lines 가 비면 "역사의 반전"이 박혔다.
#  이제는 그 편 제목·훅에서 카피를 뽑는다.
def _short(p, width):
    """단어 중간을 자르지 않고 width 자로 줄인다."""
    p = re.sub(r"\s+", " ", str(p or "")).strip(" .,!?…'\"·-")
    if len(p) <= width:
        return p
    cut = p[:width]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.·-")


def fallback_lines(title="", hook="", limit=2, width=16, default="인생사연"):
    """제목·훅에서 썸네일 카피 1~2줄을 뽑는다 (고정 문구 금지)."""
    out = []
    for src in (title, hook):
        parts = re.split(r"[,·:;~—\-\"()\[\]]|\?|!", str(src or ""))
        for part in parts:
            p = _short(part, width)
            if len(p) < 2:
                continue
            if p not in out:
                out.append(p)
            if len(out) >= limit:
                return out
    return out or [default]

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
    r"C:\Windows\Fonts\NanumGothicBold.ttf",
    r"C:\Windows\Fonts\gulim.ttc",
    r"C:\Windows\Fonts\batang.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/AppleSDGothicNeo.ttc",
]

FONT_BOLD_CANDIDATES = [
    r"C:\Windows\Fonts\malgunbd.ttf",
    r"C:\Windows\Fonts\NanumGothicBold.ttf",
    r"C:\Windows\Fonts\malgun.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Bold.otf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
]


def find_font(bold=False):
    """한글 폰트 — bold=True 면 굵은 고딕(malgunbd · NanumGothicBold · NotoSansCJK Bold)을 먼저."""
    if bold:
        for p in FONT_BOLD_CANDIDATES:
            if os.path.isfile(p):
                return p
    for p in FONT_CANDIDATES:
        if os.path.isfile(p):
            return p
    # 배포 환경마다 한글 폰트 위치가 달라 마지막으로 폴더를 훑는다 (v2.2.6)
    import glob
    for pat in ("/usr/share/fonts/*/NotoSansCJK*", "/usr/share/fonts/**/NotoSansCJK*",
                "/usr/share/fonts/**/NanumGothic*", "/usr/share/fonts/**/*CJK*"):
        hits = sorted(glob.glob(pat, recursive=True))
        for h in hits:
            if os.path.isfile(h) and h.lower().endswith((".ttf", ".otf", ".ttc")):
                return h
    return None


# ---------------------------------------------------------------- v2.3.74 고클릭(CTR) 썸네일 공식
# 번들 Pretendard ExtraBold(OFL 1.1) — 굵은 노란(#FFD400)·흰색 고대비 + 두꺼운 외곽선/그림자
CTR_YELLOW = (255, 212, 0)          # #FFD400
CTR_WHITE = (255, 255, 255)
CTR_MAX_WORDS = 5                   # 3~5단어 임팩트 카피
CTR_MIN_WORDS = 3


def ctr_font(weight="extrabold"):
    """v2.3.74 — CTR 썸네일 전용 글씨체: 번들 Pretendard ExtraBold → Bold → 시스템 굵은 고딕."""
    try:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "fonts")
        names = (("Pretendard-ExtraBold.otf", "Pretendard-Bold.otf") if str(weight).lower() in
                 ("extrabold", "black") else ("Pretendard-Bold.otf", "Pretendard-ExtraBold.otf"))
        for n in names:
            p = os.path.join(base, n)
            if os.path.isfile(p):
                return p
    except Exception:
        pass
    return find_font(bold=True) or find_font()


_CTR_FILLER = (
    "그리고", "그래서", "하지만", "그러나", "또는", "및", "여러분", "정말로", "바로",
    "이렇게", "그렇게", "위해", "대한", "관한", "통해", "있습니다", "합니다", "됩니다",
    "입니다", "인데요", "때문에", "때문입니다", "어떤", "무엇보다", "정리", "총정리",
)
_CTR_TAIL = re.compile(
    r"(?:합니다|습니다|입니다|해요|예요|이에요|인데요|거든요|때문입니다|때문이다|"
    r"하는 이유|하는 방법|알아보겠습니다|살펴보겠습니다)[.!?~]*$")
_CTR_WEAK_END = re.compile(r"(?:하는|되는|있는|없는|같은|다른|모든|어떤|매우|너무|아주|고|며|이고|이며)$")


def _compact_ctr_one(text, max_words=CTR_MAX_WORDS):
    """한 줄을 3~5단어 임팩트 카피로 압축 — 설명 문장 꼬리·수식어를 덜어낸다."""
    t = re.sub(r"\s+", " ", str(text or "")).strip().strip("\"'“”‘’[]()·,.-—")
    t = re.sub(r"[!?~]+$", "", t).strip()
    t = _CTR_TAIL.sub("", t).strip(" ,·.-—")
    if not t:
        return ""
    toks = [w for w in t.split(" ") if w and w not in _CTR_FILLER]
    while len(toks) > int(max_words):
        drop = None
        for i in range(len(toks) - 1, 0, -1):
            if _CTR_WEAK_END.search(toks[i]) or len(toks[i]) >= 9:
                drop = i
                break
        if drop is None:
            drop = len(toks) - 1
        toks.pop(drop)
    out = " ".join(toks).strip(" ,·.-—")
    return out[:22].rstrip()


def compact_ctr_lines(lines=None, title="", limit=2, max_words=CTR_MAX_WORDS):
    """v2.3.74 — 썸네일 카피를 3~5단어 짧은 임팩트 문구로 압축한다(설명 문장 배제 · 숫자 유지).

    · 주어진 라인을 우선 압축하고, 모자라면 제목에서 뽑아 채운다.
    · 결과는 최대 limit(기본 2)줄 · 각 5단어 이하. 빈 줄은 버린다.
    """
    out = []
    for x in (lines or []):
        c = _compact_ctr_one(x, max_words=max_words)
        if len(c) < 2:
            continue
        if c not in out:
            out.append(c)
        if len(out) >= int(limit):
            break
    if len(out) < int(limit):
        t = re.sub(r"\s+", " ", str(title or "")).strip()
        for p in re.split(r"[,·:;—\-]|\?|!", t):
            c = _compact_ctr_one(p, max_words=max_words)
            if len(c) >= 2 and c not in out:
                out.append(c)
            if len(out) >= int(limit):
                break
    if not out:
        out = fallback_lines(title or "", "", limit=int(limit), width=14)
    return out[:int(limit)]



def _cover(im, w, h):
    im = im.convert("RGB")
    s = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * s + 0.5), int(im.height * s + 0.5)), Image.LANCZOS)
    x = (im.width - w) // 2
    y = (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _fit_font(draw, lines, font_path, max_w, max_size=150, min_size=48):
    size = max_size
    while size >= min_size:
        f = ImageFont.truetype(font_path, size)
        ok = True
        for ln in lines:
            b = draw.textbbox((0, 0), ln, font=f, stroke_width=6)
            if b[2] - b[0] > max_w:
                ok = False
                break
        if ok:
            return f
        size -= 6
    return ImageFont.truetype(font_path, min_size)


# ------------------------------------------------------------------ v2.3.17 좌/우 분할 다큐 썸네일
# 성재님 2026-12-17 — 「잡학다식한 만물상 · 임꺽정」을 본편 썸네일의 공식 기준으로 지정:
#   "히스토리 영상은 딱 여기에 맞춰. 영상 수준. 목소리톤."
#   · 왼쪽 42~45% = 검은 그라데이션 여백, 오른쪽 55~58% = 선명한 역사 장면 그림 한 장
#   · 왼쪽 위: 노란 세로 막대 + 작은 서브 태그 한 줄 ("임꺽정 10권을 30분에")
#   · 가운데: 굵은 고딕 제목 2~3줄 (노란색 #FFD400 + 흰색 대비, 두꺼운 검은 외곽선)
#   · 왼쪽 아래: 노란 테두리 박스 안에 인물·주제명 ("홍명희 「임꺽정」")
#   가운데 큰 글씨 한 덩어리로 사진을 덮던 예전 방식은 세로 영상·정사각에서만 쓴다.
SPLIT_COLUMN = 0.425     # 왼쪽 검은 여백이 차지하는 비율 (성재님 지정 42~45%)
SPLIT_FADE = 0.075       # 여백 → 그림으로 넘어가는 그라데이션 폭
SPLIT_TEXT_EDGE = 0.405  # 왼쪽 글자가 넘지 않는 오른쪽 한계
TITLE_YELLOW = (255, 212, 0)   # #FFD400


def _smoothstep(t):
    t = max(0.0, min(1.0, float(t)))
    return t * t * (3 - 2 * t)


def _cover_right(im, w, h, focus=0.72, min_w=0.60):
    """그림의 가운데가 **보이는 오른쪽 영역(약 0.72 지점)** 에 오게 앉힌다.

    왼쪽 42~45%는 검게 덮이므로, 사진을 그대로 가운데 정렬하면 주인공이 검은 여백에
    반쯤 가린다. 그래서 그림을 조금 오른쪽으로 옮기고, 보이는 띠(55~58%)는 어떤 비율의
    그림이든 빈틈없이 차게 최소 폭을 보장한다.
    """
    im = im.convert("RGB")
    s = max(h / float(im.height), (min_w * w) / float(im.width))
    nw = max(1, int(im.width * s + 0.5))
    nh = max(1, int(im.height * s + 0.5))
    im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGB", (w, h), (8, 8, 10))
    canvas.paste(im, (int(round(focus * w - nw / 2.0)), int(round((h - nh) / 2.0))))
    return canvas


def _split_mask(w, h, split=SPLIT_COLUMN, fade=SPLIT_FADE):
    """왼쪽은 완전한 검정(255), 오른쪽은 그림 그대로(0)인 마스크."""
    px = []
    x0 = split * w
    x1 = (split + fade) * w
    for x in range(w):
        if x <= x0:
            v = 255
        elif x >= x1:
            v = 0
        else:
            v = int(round(255 * (1.0 - _smoothstep((x - x0) / max(1.0, (x1 - x0))))))
        px.append(v)
    row = Image.new("L", (w, 1))
    row.putdata(px)
    return row.resize((w, h))


def _text_w(draw, text, font, stroke=0):
    b = draw.textbbox((0, 0), text, font=font, stroke_width=stroke)
    return b[2] - b[0], b


def _fit_line(draw, text, font_path, max_w, max_size, min_size=18, stroke_ratio=0.0):
    """한 줄이 max_w 안에 들어오는 가장 큰 폰트."""
    size = int(max_size)
    while size > min_size:
        f = ImageFont.truetype(font_path, size)
        w, _ = _text_w(draw, text, f, max(2, int(size * stroke_ratio)))
        if w <= max_w:
            return f
        size -= 2
    return ImageFont.truetype(font_path, int(min_size))


def _wrap_title_line(draw, text, font, max_w, stroke=0):
    """v2.3.44 — 한 줄 제목이 max_w 를 넘으면 단어 경계로 줄바꿈한다(오른쪽 경계 잘림 방지)."""
    words = str(text or "").split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for w in words[1:]:
        trial = cur + " " + w
        tw, _ = _text_w(draw, trial, font, stroke)
        if tw <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def _ellipsis_text(draw, text, font, max_w, stroke=0):
    """폰트를 더 줄일 수 없을 때만 — max_w 안에 들어오게 끝을 …로 자른다."""
    t = str(text or "")
    if not t or _text_w(draw, t, font, stroke)[0] <= max_w:
        return t
    while len(t) > 1 and _text_w(draw, t + "…", font, stroke)[0] > max_w:
        t = t[:-1]
    return t.rstrip(" ·") + "…"


def doc_copy(lines=None, title="", hook="", tag="", subject="", minutes=0, limit=3):
    """좌/우 분할 썸네일 세 문구 → (서브 태그 1줄, 굵은 제목 2~3줄, 하단 박스 주제).

    메타 JSON 이 잘리거나 옛 편을 다시 만들 때도 빈 칸이 생기지 않게 제목·훅에서 만든다.
      · 서브 태그 = "임꺽정 10권을 30분에" 같은 한 줄 약속 (없으면 '제목 · N분')
      · 하단 박스 = "홍명희 「임꺽정」" 같은 인물·작품명 (없으면 제목)
    """
    out = []
    for x in (lines or []):
        p = _short(x, 14)
        if not p:
            continue
        if p not in out:
            out.append(p)
        if len(out) >= limit:
            break
    if not out:
        out = fallback_lines(title or "", hook or "", limit=limit, width=14)
    tag = re.sub(r"\s+", " ", str(tag or "")).strip(" .,·-")
    if not tag:
        base = _short(title or hook, 18)
        try:
            mins = int(minutes or 0)
        except Exception:
            mins = 0
        tag = ("%s · %d분" % (base, mins)) if (base and mins) else (base or "이야기")
    subject = re.sub(r"\s+", " ", str(subject or "")).strip(" .,·-")
    if not subject:
        subject = _short(title, 26) or "이야기"
    return tag[:28], out, subject[:30]


def make_documentary_split(image_path, out_path, tag="", lines=None, subject="",
                           w=1280, h=720, accent=TITLE_YELLOW, variant="a", safe=False):
    """「잡학다식한 만물상」 구도 — 왼쪽 검은 여백 + 오른쪽 선명한 역사 그림 1장.

    variant="b" 는 같은 구도에서 노란색/흰색만 뒤집은 A/B 시안이다(유튜브 '테스트 및 비교').
    v2.3.44 — safe=True(건강창고): 왼쪽 글자가 사진 경계에서 잘리지 않도록 안전 여백·
      제목 텍스트 박스·줄바꿈·… 처리를 적용한다.
    """
    lines = [re.sub(r"\s+", " ", str(x)).strip() for x in (lines or []) if str(x).strip()][:3]
    if not lines:
        lines = fallback_lines("", "", limit=2, width=14)
    img = _cover_right(Image.open(image_path), w, h)
    img = Image.composite(Image.new("RGB", (w, h), (7, 7, 9)), img, _split_mask(w, h))
    draw = ImageDraw.Draw(img)
    fp = find_font(bold=True) or find_font()
    if not fp:
        img.save(out_path)
        return out_path

    b = str(variant).lower() == "b"
    pad = int(w * 0.034)
    # v2.3.44 — safe: 글자가 넘지 않는 오른쪽 한계를 안전 여백만큼 더 안쪽으로
    text_edge = SPLIT_TEXT_EDGE - (0.03 if safe else 0.0)
    text_max_w = int(w * text_edge) - pad
    max_title_lines = 3

    # ① 왼쪽 위 서브 태그 — 노란 세로 막대 + 한 줄
    tag = re.sub(r"\s+", " ", str(tag or "")).strip()
    tag_bar_w = max(4, int(w * 0.0042))
    tag_gap = max(8, int(w * 0.011))
    tag_font = _fit_line(draw, tag, fp, text_max_w - tag_bar_w - tag_gap,
                         max(14, int(h * 0.041)), min_size=14)
    if safe and tag and tag_font is not None:
        tag = _ellipsis_text(draw, tag, tag_font, text_max_w - tag_bar_w - tag_gap)
    tag_y = int(h * 0.155)
    tag_h = int(tag_font.size * 1.18)

    # ② 왼쪽 아래 테두리 박스 — 인물·주제명
    subject = re.sub(r"\s+", " ", str(subject or "")).strip()
    subj_font = None
    box_top = box_bottom = 0
    box_x1 = 0
    if subject:
        subj_font = _fit_line(draw, subject, fp, text_max_w - int(w * 0.05),
                              max(14, int(h * 0.038)), min_size=13)
        if safe and subj_font is not None:
            subject = _ellipsis_text(draw, subject, subj_font, text_max_w - int(w * 0.05))
        sub_h = int(subj_font.size * 1.9)
        box_bottom = h - int(h * 0.058)
        box_top = box_bottom - sub_h
        tw, _ = _text_w(draw, subject, subj_font)
        box_x1 = min(pad + tw + int(w * 0.05), int(w * text_edge))

    # ③ 메인 제목 2~3줄 — 폭과 높이에 맞는 가장 큰 굵은 고딕
    title_top = tag_y + int(tag_font.size * 1.8)
    limit = (box_top - int(h * 0.05)) if box_top else (h - pad)
    size = int(h * 0.185)
    min_size = 34
    font, heights, stroke, fit_lines = None, [], 0, []
    while size >= min_size:
        f = ImageFont.truetype(fp, size)
        stroke = max(4, int(size * 0.075))
        trial = []
        for ln in lines:
            trial.extend(_wrap_title_line(draw, ln, f, text_max_w, stroke))
        if len(trial) <= max_title_lines and all(_text_w(draw, t, f, stroke)[0] <= text_max_w
                                                 for t in trial):
            hs = []
            for t in trial:
                bbx = _text_w(draw, t, f, stroke)[1]
                hs.append(bbx[3] - bbx[1])
            total = sum(hs) + int(size * 0.10) * (len(trial) - 1)
            if title_top + total <= limit:
                font, heights, fit_lines = f, hs, trial
                break
        size -= 3
    if font is None:
        font = ImageFont.truetype(fp, min_size)
        stroke = max(4, int(min_size * 0.075))
        fit_lines = []
        for ln in lines:
            fit_lines.extend(_wrap_title_line(draw, ln, font, text_max_w, stroke))
        fit_lines = fit_lines[:4]
        heights = []
        for t in fit_lines:
            bbx = _text_w(draw, t, font, stroke)[1]
            heights.append(bbx[3] - bbx[1])
    lines = fit_lines or lines
    # safe: 그래도 넘는 한 줄은 …로 자른다(절대 사진 경계를 넘지 않게)
    if safe:
        lines = [_ellipsis_text(draw, t, font, text_max_w, stroke) for t in lines]
    gap = int(font.size * 0.10)

    # ④ 그리기 — 노란색·흰색 대비 + 두꺼운 검은 외곽선
    if safe and lines:
        # 제목 뒤 어두운 텍스트 박스 — 글자가 사진·밝은 배경에 묻히거나 잘리지 않게
        box_w = max(_text_w(draw, t, font, stroke)[0] for t in lines)
        tp = int(font.size * 0.22)
        ty_end = title_top + sum(heights[:len(lines)]) + gap * (len(lines) - 1)
        draw.rounded_rectangle([max(0, pad - tp), max(0, title_top - tp // 2),
                                min(int(w * text_edge), pad + box_w + tp), ty_end + tp // 2],
                               radius=int(font.size * 0.16), fill=(5, 7, 11))
    if tag:
        draw.rectangle([pad, tag_y, pad + tag_bar_w, tag_y + tag_h], fill=accent)
        draw.text((pad + tag_bar_w + tag_gap, tag_y), tag, font=tag_font,
                  fill=(255, 255, 255), stroke_width=max(2, int(tag_font.size * 0.10)),
                  stroke_fill=(0, 0, 0))
    colors = [(255, 255, 255), accent, (255, 255, 255)] if b else [TITLE_YELLOW, (255, 255, 255), TITLE_YELLOW]
    if accent and tuple(accent) != TITLE_YELLOW:
        colors = [tuple(accent) if c == TITLE_YELLOW else c for c in colors]
    y = title_top
    off = max(3, int(font.size * 0.045))
    for i, ln in enumerate(lines):
        _, bb = _text_w(draw, ln, font, stroke)
        x = pad - bb[0]
        # v2.3.44 — x + 글자폭이 오른쪽 한계를 넘지 않게 한 번 더 막는다
        max_x = int(w * text_edge)
        if safe and x + (bb[2] - bb[0]) > max_x:
            x = max(pad - bb[0], max_x - (bb[2] - bb[0]))
        draw.text((x + off, y + off), ln, font=font, fill=(0, 0, 0), stroke_width=stroke,
                  stroke_fill=(0, 0, 0))
        draw.text((x, y), ln, font=font, fill=colors[i % len(colors)], stroke_width=stroke,
                  stroke_fill=(10, 10, 10))
        y += heights[i] + gap

    # ⑤ 왼쪽 아래 테두리 박스
    if subject and subj_font:
        bw = max(2, int(w * 0.0024))
        draw.rectangle([pad, box_top, box_x1, box_bottom], outline=accent, width=bw)
        tw, bb = _text_w(draw, subject, subj_font)
        tx = pad + int(((box_x1 - pad) - tw) / 2) - bb[0]
        ty = box_top + int(((box_bottom - box_top) - (bb[3] - bb[1])) / 2) - bb[1]
        draw.text((tx, ty), subject, font=subj_font, fill=(255, 255, 255),
                  stroke_width=max(2, int(subj_font.size * 0.09)), stroke_fill=(0, 0, 0))

    img.save(out_path, "PNG")
    return out_path


# ------------------------------------------------------------------ v2.3.45 건강창고 기본 썸네일
# 성재님 1·2편 실물 기준(이전올린것처럼): 어두운 반쪽 분할 박스·반쪽 스틱맨 도표·
# 경계에서 잘리는 거대한 노란 글자 없이, 선명한 전체 실사 사진 + 안전 여백 안의 짧은 1~2줄 제목만.
SAFE_X = 0.055              # 좌우 안전 여백 비율
SAFE_Y = 0.055              # 상하 안전 여백 비율
PHOTO_TITLE_MAX_LINES = 2   # 제목은 최대 2줄
# v2.3.46 — 유튜브 앱 썸네일 우하단 재생시간 배지(예: 12:51)가 x>=0.78W · y>=0.76H 를 덮는다.
#   (v2.3.45 5편에서 둘째 줄 끝 '비교'가 배지에 가려짐) → 하단 제목의 오른쪽 경계를 0.76*W 로 제한한다.
REPLAY_SAFE_X = 0.76        # 하단 제목 글자가 절대 넘지 않는 오른쪽 경계 비율
REPLAY_BADGE_ZONE = (0.78, 0.76)   # 재생시간 배지가 덮는 영역 시작점 비율 (x, y)


def _photo_title_fit(draw, fp, lines, max_w, avail_h, h, stroke_ratio=0.085):
    """전체 실사 썸네일 제목 배치 — 최대 2줄·안전 폭 안에 들어가는 가장 큰 글씨.

    v2.3.46 — 외곽선(stroke)까지 포함한 실제 글자 폭(textbbox)으로 맞춰,
    우하단 재생시간 배지 안전 경계(max_w = 0.76*W - pad_x)를 넘지 않게 한다.
    v2.3.74 — stroke_ratio 로 더 두꺼운 외곽선(CTR 고대비)을 선택할 수 있다.
    """
    sr = max(0.04, float(stroke_ratio or 0.085))
    size = int(h * 0.165)
    min_size = 30
    while size >= min_size:
        f = ImageFont.truetype(fp, size)
        stroke = max(4, int(size * sr))
        fit = []
        for ln in lines:
            fit.extend(_wrap_title_line(draw, ln, f, max_w, stroke))
        if len(fit) <= PHOTO_TITLE_MAX_LINES:
            hs = [draw.textbbox((0, 0), t, font=f, stroke_width=stroke) for t in fit]
            hts = [bb[3] - bb[1] for bb in hs]
            if all((bb[2] - bb[0]) <= max_w for bb in hs):
                gap = int(size * 0.14)
                if sum(hts) + gap * max(0, len(fit) - 1) <= avail_h:
                    return (f, stroke, fit, hs, hts, gap)
        size -= 3
    f = ImageFont.truetype(fp, min_size)
    stroke = max(4, int(min_size * sr))
    fit = []
    for ln in lines:
        fit.extend(_wrap_title_line(draw, ln, f, max_w, stroke))
    fit = fit[:PHOTO_TITLE_MAX_LINES]
    fit = [_ellipsis_text(draw, t, f, max_w, stroke) for t in fit]
    hs = [draw.textbbox((0, 0), t, font=f, stroke_width=stroke) for t in fit]
    hts = [bb[3] - bb[1] for bb in hs]
    gap = int(min_size * 0.14)
    return (f, stroke, fit, hs, hts, gap)


def photo_title_rects(fit, hs, hts, gap, y_start, pad_x, right_limit):
    """제목 줄들의 실제 글자 상자(외곽선 포함) [(x0, y0, x1, y1), …] — 배지 겹침 검증용."""
    rects = []
    y = int(y_start)
    for i in range(len(fit)):
        bb = hs[i]
        tw = bb[2] - bb[0]
        x0 = int(pad_x)
        if x0 + tw > right_limit:
            x0 = max(0, int(right_limit) - tw)
        rects.append((x0, int(y + bb[1]), x0 + tw, int(y + bb[3])))
        y += int(hts[i]) + int(gap)
    return rects


def rects_hit_replay_badge(rects, w=1280, h=720, zone=None):
    """글자 상자가 유튜브 우하단 재생시간 배지 영역(x>=0.78W AND y>=0.76H)과 겹치나."""
    zx, zy = zone if zone else (int(round(w * REPLAY_BADGE_ZONE[0])), int(round(h * REPLAY_BADGE_ZONE[1])))
    for (x0, y0, x1, y1) in (rects or []):
        if x1 > zx and y1 > zy and x0 < w and y0 < h:
            return True
    return False


def make_photo_thumbnail(image_path, out_path, lines=None, badge="", w=1280, h=720,
                         accent=TITLE_YELLOW, variant="a", layout_out=None, default_text=""):
    """v2.3.45 — 건강·생활 정보 기본 썸네일: 밝은 전체 실사 사진 + 안전 여백 안 1~2줄 제목.

    · 왼쪽 검은 분할 반쪽·스틱맨 도표·경계에서 잘리는 거대한 글자를 쓰지 않는다.
    · 제목은 사진 아래쪽, 좌우·상하 5.5% 안전 여백 안에만 놓는다(최대 2줄, 넘치면 …).
    · 좌상단에는 작은 채널명 배지(알고보면 TV / 머니체크 TV).
    v2.3.46 — 유튜브 우하단 재생시간 배지 안전 여백: 제목의 오른쪽 경계를 0.76*W 로 제한한다.
      (넘치면 글자 크기를 줄이거나 줄바꿈·… — 배지 영역 x>=0.78W · y>=0.76H 에 절대 들어가지 않는다)
      layout_out(dict)을 주면 제목 글자 상자(rects)·경계값을 담아 돌려준다(시험·검증용).
    """
    lines = [re.sub(r"\s+", " ", str(x)).strip() for x in (lines or []) if str(x).strip()]
    lines = lines[:PHOTO_TITLE_MAX_LINES]
    if not lines:
        lines = fallback_lines(default_text or "", "", limit=2, width=14)
    # v2.3.74 — 고클릭(CTR) 공식: 3~5단어 임팩트 카피로 압축
    lines = compact_ctr_lines(lines, limit=PHOTO_TITLE_MAX_LINES) or lines
    img = _cover(Image.open(image_path), w, h)
    # 아래쪽 짙은 그라데이션 — 글자 읽힘용 (v2.3.74 강한 명암 대비)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    top = int(h * 0.46)
    for yy in range(top, h):
        t = (yy - top) / float(max(1, h - top - 1))
        od.line([(0, yy), (w, yy)], fill=(8, 12, 20, int(168 * t ** 1.55)))
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    draw = ImageDraw.Draw(img)
    # v2.3.74 — Pretendard ExtraBold (번들 OFL) 우선
    fp = ctr_font("extrabold") or find_font(bold=True) or find_font()
    if not fp:
        img.save(out_path)
        return out_path
    pad_x = int(round(w * SAFE_X))
    pad_y = int(round(h * SAFE_Y))
    # v2.3.46 — 재생시간 배지 안전 경계(오른쪽)를 넘지 않는 제목 폭
    right_limit = min(w - pad_x, int(round(w * REPLAY_SAFE_X)))
    max_w = max(120, right_limit - pad_x)
    b = str(variant).lower() == "b"
    # ① 좌상단 채널명 배지 (안전 여백 안)
    badge = re.sub(r"\s+", " ", str(badge or "")).strip()
    badge_bottom = 0
    if badge:
        bf = ImageFont.truetype(fp, max(16, int(h * 0.038)))
        btxt = badge
        while draw.textlength(btxt, font=bf) + int(h * 0.05) > max_w * 0.55 and len(btxt) > 2:
            btxt = btxt[:-1]
        bw_ = int(draw.textlength(btxt, font=bf) + int(h * 0.05))
        bh_ = int(bf.size * 1.55)
        draw.rounded_rectangle([pad_x, pad_y, pad_x + bw_, pad_y + bh_],
                               radius=bh_ // 2, fill=(38, 132, 74))
        draw.text((pad_x + int(h * 0.025), pad_y + int(bh_ * 0.16)), btxt, font=bf,
                  fill=(255, 255, 255))
        badge_bottom = pad_y + bh_
    # ② 제목 1~2줄 — 아래쪽 정렬, 안전 여백 안 + 우하단 배지 경계 안 (두꺼운 외곽선 · 그림자)
    block_bottom = h - pad_y
    avail_h = block_bottom - (badge_bottom + int(h * 0.07))
    f, stroke, fit, hs, hts, gap = _photo_title_fit(draw, fp, lines, max_w, avail_h, h,
                                                   stroke_ratio=0.105)
    total = sum(hts) + gap * max(0, len(fit) - 1)
    y = max(pad_y, block_bottom - total)
    rects = photo_title_rects(fit, hs, hts, gap, y, pad_x, right_limit)
    colors = [(255, 255, 255), accent] if b else [accent, (255, 255, 255)]
    if accent and tuple(accent) != TITLE_YELLOW:
        colors = [tuple(accent) if c == TITLE_YELLOW else c for c in colors]
    off = max(4, int(f.size * 0.06))
    for i, ln in enumerate(fit):
        bb = hs[i]
        x0 = rects[i][0]                        # 글자(외곽선) 왼쪽 x — 항상 pad_x 이상·right_limit 이하
        x = x0 - bb[0]
        # 그림자 2겹 + 두꺼운 검정 외곽선 → 밝은 배경에서도 또렷한 고대비
        draw.text((x + off + 3, y + off + 4), ln, font=f, fill=(0, 0, 0), stroke_width=stroke,
                  stroke_fill=(0, 0, 0))
        draw.text((x + off, y + off), ln, font=f, fill=(0, 0, 0), stroke_width=stroke,
                  stroke_fill=(0, 0, 0))
        draw.text((x, y), ln, font=f, fill=colors[i % len(colors)], stroke_width=stroke,
                  stroke_fill=(8, 8, 10))
        y += hts[i] + gap
    if isinstance(layout_out, dict):
        layout_out["rects"] = rects
        layout_out["font_size"] = int(f.size)
        layout_out["lines"] = list(fit)
        layout_out["right_limit"] = int(right_limit)
        layout_out["max_w"] = int(max_w)
        layout_out["fontPath"] = fp
        layout_out["stroke"] = int(stroke)
        layout_out["accent"] = tuple(accent)
        layout_out["ctrFormula"] = "v2.3.74-extraBold-yellow-white-thick-outline-shadow"
        layout_out["badge_zone"] = (int(round(w * REPLAY_BADGE_ZONE[0])),
                                    int(round(h * REPLAY_BADGE_ZONE[1])), w, h)
    img.save(out_path, "PNG")
    return out_path


def _legacy_thumbnail(image_path, out_path, lines, w=1280, h=720,
                      accent=(255, 214, 0), default_text="", variant="a"):
    """세로·정사각용 예전 구도 — 가운데 큰 글씨. (가로 16:9 는 분할 구도를 쓴다)"""
    lines = [str(x).strip() for x in (lines or []) if str(x).strip()][:2]
    if not lines:
        lines = fallback_lines(default_text)
    img = Image.open(image_path)
    # v2.3.9 — b안도 더 당겨 자르지 않는다. 전에는 90%로 잘라 인물 얼굴이 커졌고,
    #   그 확대가 무료 AI 얼굴 뭉개짐을 그대로 드러냈다. 이제 구도는 같고 글자만 바뀐다.
    img = _cover(img, w, h)

    # 가독성: 아래쪽 그라데이션을 주되, 화면 전체를 어둡게 만들지 않는다 (v2.3.6 — "너무 어둡고 올드")
    dark = Image.new("RGB", (w, h), (0, 0, 0))
    img = Image.blend(img, dark, 0.10)
    grad = Image.new("L", (1, h), 0)
    for y in range(h):
        t = y / h
        grad.putpixel((0, y), int(252 * max(0.0, (t - 0.32)) ** 1.05))
    grad = grad.resize((w, h))
    img = Image.composite(Image.new("RGB", (w, h), (4, 4, 6)), img, grad)

    draw = ImageDraw.Draw(img)
    fp = find_font()
    if not fp:
        img.save(out_path)
        return out_path

    max_w = int(w * 0.88)
    font = _fit_font(draw, lines, fp, max_w)
    # 줄 간격과 전체 높이 계산
    heights = []
    for ln in lines:
        b = draw.textbbox((0, 0), ln, font=font, stroke_width=8)
        heights.append(b[3] - b[1])
    gap = int(font.size * 0.14)
    total_h = sum(heights) + gap * (len(lines) - 1)
    if str(variant).lower() == "b":
        y = int(h * 0.075)
        colors = [(255, 255, 255), accent]
    else:
        y = h - int(h * 0.075) - total_h
        colors = [accent, (255, 255, 255)]

    for i, ln in enumerate(lines):
        b = draw.textbbox((0, 0), ln, font=font, stroke_width=8)
        tw = b[2] - b[0]
        x = int((w - tw) / 2) - b[0]
        draw.text((x + 5, y + 6), ln, font=font, fill=(0, 0, 0), stroke_width=8,
                  stroke_fill=(0, 0, 0))
        draw.text((x, y), ln, font=font, fill=colors[i % 2], stroke_width=8,
                  stroke_fill=(10, 10, 10))
        y += heights[i] + gap

    # 좌상단 얇은 포인트 바 (b안은 아래쪽)
    if str(variant).lower() == "b":
        draw.rectangle([0, h - max(6, int(w * 0.007)), w, h], fill=accent)
    else:
        draw.rectangle([0, 0, w, max(6, int(w * 0.007))], fill=accent)
    img.save(out_path, "PNG")
    return out_path


def make_thumbnail(image_path, out_path, lines, w=1280, h=720,
                   accent=TITLE_YELLOW, default_text="", variant="a",
                   tag="", subject="", minutes=0, safe=False, full=False, badge="",
                   layout_out=None):
    """썸네일 1장 — 가로 16:9 는 「만물상」 좌/우 분할 다큐 구도(v2.3.17 기본).

    variant="b" 는 노란색/흰색을 뒤집은 A/B 테스트용 두 번째 시안이다.
    문구가 비면 default_text(그 편 제목)에서 카피를 뽑는다(고정 문구 금지 · v2.3.3).
    세로(9:16)·정사각은 글자가 잘리지 않도록 예전 가운데 구도를 그대로 쓴다.
    v2.3.44 — safe=True(건강창고): 분할 썸네일 좌우 글자 잘림 방지(안전 여백·텍스트 박스·줄바꿈).
    v2.3.45 — full=True(건강창고 기본): 밝은 전체 실사 사진 + 안전 여백 안 1~2줄 제목.
    """
    try:
        ratio = float(w) / max(1.0, float(h))
    except Exception:
        ratio = 16 / 9.0
    if ratio >= 1.5:
        if full:
            ls = [re.sub(r"\s+", " ", str(x)).strip() for x in (lines or []) if str(x).strip()][:2]
            if not ls:
                ls = fallback_lines(default_text, "", limit=2, width=14)
            return make_photo_thumbnail(image_path, out_path, lines=ls, badge=badge, w=w, h=h,
                                        accent=accent, variant=variant, layout_out=layout_out,
                                        default_text=default_text)
        t, ls, subj = doc_copy(lines, title=default_text, tag=tag, subject=subject,
                               minutes=minutes)
        return make_documentary_split(image_path, out_path, tag=t, lines=ls, subject=subj,
                                      w=w, h=h, accent=accent, variant=variant, safe=safe)
    return _legacy_thumbnail(image_path, out_path, lines, w=w, h=h, accent=accent,
                             default_text=default_text, variant=variant)


# ------------------------------------------------------------------ v2.3.9 배경 고르기
# 성재님 2026-12-15 — "썸네일 얼굴 뭉개짐" · "썸네일 후보는 인물 얼굴 없는 깔끔한 대표 장면만"
#   썸네일은 1280×720으로 크게 보이므로, 장면 그림 속 작은 얼굴이 확대되면 뭉개짐이 그대로 드러난다.
#   그래서 배경은 ①넓은 풍경·건축·유적·유물·군중 원경 ②초점이 살아 있는 가로 컷을 먼저 고르고,
#   사람 클로즈업(5장면마다 오는 가까운 컷)·증명사진 컷은 뒤로 미룬다.
WIDE_WORDS = ("landscape", "countryside", "panorama", "aerial", "skyline", "fortress", "castle",
              "palace", "temple", "pagoda", "shrine", "wall", "gate", "bridge", "street", "market",
              "harbor", "river", "mountain", "field", "ruin", "tomb", "statue", "artifact",
              "armor", "sword", "crown", "pottery", "crowd", "army", "battle", "procession",
              "village", "courtyard", "hall", "roof", "성벽", "궁", "사찰", "탑", "유적", "시장")
FACE_WORDS = ("close-up", "closeup", "portrait", "headshot", "face", "medium shot", "waist-up",
              "looking at the camera", "정면", "얼굴", "초상", "클로즈업")


def image_stats(path):
    """(가로, 세로, 초점) — 썸네일 후보의 해상도·선명도. 읽지 못하면 (0,0,0)."""
    try:
        from PIL import Image, ImageFilter, ImageStat
        with Image.open(path) as im:
            w, h = im.size
            gray = im.convert("L")
            small = gray.resize((240, max(60, int(240.0 * h / max(1, w)))))
        sharp = float(ImageStat.Stat(small.filter(ImageFilter.FIND_EDGES)).stddev[0])
        return w, h, sharp
    except Exception:
        return 0, 0, 0.0


def scene_thumb_score(record, scene, index=0):
    """장면 1개 → 썸네일 배경 점수(높을수록 좋다). 얼굴 클로즈업은 깎는다."""
    scene = scene or {}
    record = record or {}
    text = " ".join(str(x or "") for x in (scene.get("imagePromptEn"), scene.get("keyword_en"),
                                           scene.get("heading"), record.get("title")))
    low = text.lower()
    score = 1.0
    score += 0.35 * sum(1 for w in WIDE_WORDS if w.lower() in low)
    score -= 0.55 * sum(1 for w in FACE_WORDS if w.lower() in low)
    if index % 5 == 4:              # images.py 가 '가까운 컷'을 넣는 자리 — 얼굴이 크다
        score -= 0.7
    if str(record.get("source") or "") == "placeholder":
        score -= 3.0
    # v2.3.90 — 글자 카드·도표 컷은 썸네일 배경으로 뺀다(2027-01-02 머니체크 썸네일이 글자 카드였음)
    if str(record.get("kind") or "") == "diagram" and not record.get("photo"):
        score -= 2.5
    return score


def pick_background(scene_images, scenes=None, settings=None, reviewer=None, log=None):
    """썸네일 배경 1장 — 사람 얼굴 클로즈업·뭉개진 컷을 빼고 넓은 장면을 고른다.

    · 해상도·가로형·초점을 점수에 넣는다(작고 흐린 컷은 뒤로).
    · 무료 Gemini 검수(reviewer)가 있으면 상위 3장을 보고 얼굴 뭉개짐이 있는 컷만 건너뛴다(0원).
    · 고를 게 없으면 빈 문자열.
    """
    scenes = list(scenes or [])
    cands = []
    real_cands = []
    for i, rec in enumerate(list(scene_images or [])[:24]):
        rec = rec or {}
        path = str(rec.get("path") or "")
        if not path or not os.path.isfile(path):
            continue
        sc = scenes[i] if i < len(scenes) else {}
        w, h, sharp = image_stats(path)
        if w and w < 800:
            continue                     # 썸네일 크기로 늘리면 뭉개진다
        score = scene_thumb_score(rec, sc, i)
        if w and h:
            score *= 1.6 if w > h else 0.7
            score *= 1.0 + min(0.45, sharp / 60.0)
        score -= i * 0.05                # 앞 장면을 조금 더 선호(도입부 대표 컷)
        cands.append((score, i, path, sc))
        if str(rec.get("kind") or "") != "diagram" and not rec.get("ai_explain") \
                and not os.path.basename(path).lower().startswith("cut_"):
            real_cands.append((score, i, path, sc))
    if not cands:
        return ""
    # v2.3.90 — 원본 사진(실사) 후보가 있으면 글자 카드·도표 컷은 배경에서 뺀다
    if real_cands:
        cands = real_cands
    cands.sort(key=lambda x: -x[0])
    if reviewer is not None:
        for score, i, path, sc in cands[:3]:
            try:
                j = reviewer.judge(path, sc)
            except Exception:
                j = {}
            if "face" in (j.get("problems") or []):
                if log:
                    log("썸네일 후보 %d번은 얼굴이 뭉개져 다음 후보로 넘깁니다" % (i + 1))
                continue
            return path
    return cands[0][2]


def make_variants(image_path, folder, lines, alt_lines=None, name_a="썸네일",
                  name_b="썸네일_B", fallback_text="", tag="", subject="", minutes=0,
                  safe=False, full=False, badge=""):
    """썸네일 A/B 두 장 — {"a": 경로, "b": 경로}. 실패한 쪽은 빈 문자열.

    v2.3.17 — 두 장 모두 「만물상」 좌/우 분할 구도다. 서브 태그·하단 박스는 A/B 가 같은 글자를
    쓰고, 제목만 각 시안의 카피(노란색/흰색 배치도 뒤집힌다)를 쓴다.
    v2.3.44 — safe=True(건강창고): 분할 썸네일 글자 잘림 방지 안전 여백.
    v2.3.45 — full=True(건강창고 기본): 밝은 전체 실사 사진 + 안전 여백 안 1~2줄 제목 + 채널 배지.
    """
    out = {"a": "", "b": ""}
    pa = os.path.join(folder, name_a + ".png")
    try:
        out["a"] = make_thumbnail(image_path, pa, lines, default_text=fallback_text,
                                  tag=tag, subject=subject, minutes=minutes, safe=safe,
                                  full=full, badge=badge)
    except Exception:
        out["a"] = ""
    pb = os.path.join(folder, name_b + ".png")
    try:
        out["b"] = make_thumbnail(image_path, pb, alt_lines or lines, variant="b",
                                  default_text=fallback_text, tag=tag, subject=subject,
                                  minutes=minutes, safe=safe, full=full, badge=badge)
    except Exception:
        out["b"] = ""
    return out
