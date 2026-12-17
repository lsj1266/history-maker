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
    return score


def pick_background(scene_images, scenes=None, settings=None, reviewer=None, log=None):
    """썸네일 배경 1장 — 사람 얼굴 클로즈업·뭉개진 컷을 빼고 넓은 장면을 고른다.

    · 해상도·가로형·초점을 점수에 넣는다(작고 흐린 컷은 뒤로).
    · 무료 Gemini 검수(reviewer)가 있으면 상위 3장을 보고 얼굴 뭉개짐이 있는 컷만 건너뛴다(0원).
    · 고를 게 없으면 빈 문자열.
    """
    scenes = list(scenes or [])
    cands = []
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
    if not cands:
        return ""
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
