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


def fallback_lines(title="", hook="", limit=2, width=16):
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
    return out or ["역사 다큐"]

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

def find_font():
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


def make_thumbnail(image_path, out_path, lines, w=1280, h=720,
                   accent=(255, 214, 0), default_text="", variant="a"):
    """강렬한 사진 1장 + 2~4어절 굵은 글씨 1~2줄.

    variant="b"는 A/B 테스트용 두 번째 시안이다 — 같은 사진을 조금 더 당겨 자르고,
    글자를 위쪽에 놓고 노란색/흰색을 뒤집는다(유튜브 스튜디오 '테스트 및 비교'용).
    v2.3.3 — 문구가 비면 default_text(보통 그 편 제목)·에서 카피를 뽑아 쓴다.
    """
    lines = [str(x).strip() for x in (lines or []) if str(x).strip()][:2]
    if not lines:
        lines = fallback_lines(default_text)
    img = Image.open(image_path)
    if str(variant).lower() == "b":
        # 조금 더 당겨 자르고(인물을 크게) 아래쪽을 살짝 밝게
        img = _cover(img, w, h)
        img = img.crop((int(w * 0.06), int(h * 0.04), int(w * 0.06) + int(w * 0.9),
                        int(h * 0.04) + int(h * 0.9))).resize((w, h), Image.LANCZOS)
    else:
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


def make_variants(image_path, folder, lines, alt_lines=None, name_a="썸네일",
                  name_b="썸네일_B", fallback_text=""):
    """썸네일 A/B 두 장 — {"a": 경로, "b": 경로}. 실패한 쪽은 빈 문자열."""
    out = {"a": "", "b": ""}
    pa = os.path.join(folder, name_a + ".png")
    try:
        out["a"] = make_thumbnail(image_path, pa, lines, default_text=fallback_text)
    except Exception:
        out["a"] = ""
    pb = os.path.join(folder, name_b + ".png")
    try:
        out["b"] = make_thumbnail(image_path, pb, alt_lines or lines, variant="b",
                                  default_text=fallback_text)
    except Exception:
        out["b"] = ""
    return out
