# -*- coding: utf-8 -*-
"""히스토리메이커 색깔 아이콘 (v2.2.2).

바탕화면 바로가기(`.lnk`)와 브라우저 탭(`/favicon.ico`)이 같은 아이콘을 쓰도록
프로그램 폴더의 `히스토리메이커.ico` 한 곳에서 만든다.

· 딥네이비 바탕 + 골드 테두리/시계 + 크림슨 필름 띠 + 필름 구멍
· 16·32·48·64·128·256px 다중 해상도 ICO
· Pillow만 사용 (실행 중 아이콘이 없으면 자동 생성)
"""
import os

from . import util

ICON_NAME = "히스토리메이커.ico"
ICON_VERSION = "2.2.2"
SIZES = [256, 128, 64, 48, 32, 16]

NAVY = (13, 22, 40, 255)
NAVY_LIGHT = (26, 40, 66, 255)
GOLD = (226, 183, 74, 255)
GOLD_DARK = (158, 118, 38, 255)
CREAM = (247, 238, 214, 255)
CRIMSON = (196, 58, 58, 255)


def icon_path(base=None):
    return os.path.join(base or util.BASE, ICON_NAME)


def draw_icon(size=1024):
    """색깔 있는 아이콘 한 장 (RGBA)."""
    from PIL import Image, ImageDraw

    s = int(size)
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = int(s * 0.19)

    # 바탕 — 딥네이비 둥근 사각형 + 위쪽 밝은 결
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, fill=NAVY)
    d.rounded_rectangle([int(s * 0.04), int(s * 0.04), int(s * 0.96), int(s * 0.55)],
                        radius=int(r * 0.8), fill=NAVY_LIGHT)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=r, outline=GOLD,
                        width=max(2, int(s * 0.028)))

    # 양옆 필름 구멍 — 색이 살아 있게
    hole_w, hole_h = int(s * 0.075), int(s * 0.095)
    for i in range(4):
        cy = int(s * (0.17 + i * 0.20))
        d.rounded_rectangle([int(s * 0.095), cy, int(s * 0.095) + hole_w, cy + hole_h],
                            radius=int(hole_h * 0.35), fill=CREAM)
        d.rounded_rectangle([s - int(s * 0.095) - hole_w, cy, s - int(s * 0.095),
                             cy + hole_h], radius=int(hole_h * 0.35), fill=CREAM)

    # 가운데 금빛 시계 테 + 크림슨 바늘 (역사·기록)
    cx = cy = s // 2
    R = int(s * 0.255)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], fill=CREAM)
    d.ellipse([cx - R, cy - R, cx + R, cy + R], outline=GOLD, width=max(3, int(s * 0.045)))
    d.ellipse([cx - int(R * 0.82), cy - int(R * 0.82), cx + int(R * 0.82), cy + int(R * 0.82)],
              outline=GOLD_DARK, width=max(2, int(s * 0.012)))
    hand = max(3, int(s * 0.038))
    d.line([cx, cy, cx, cy - int(R * 0.62)], fill=CRIMSON, width=hand)
    d.line([cx, cy, cx + int(R * 0.50), cy + int(R * 0.10)], fill=CRIMSON, width=hand)
    d.ellipse([cx - int(s * 0.032), cy - int(s * 0.032), cx + int(s * 0.032), cy + int(s * 0.032)],
              fill=NAVY)

    # 아래 크림슨 띠 — 영화 필름/다큐 느낌
    band_top = int(s * 0.795)
    d.rounded_rectangle([int(s * 0.10), band_top, int(s * 0.90), int(s * 0.905)],
                        radius=int(s * 0.03), fill=CRIMSON)
    d.rectangle([int(s * 0.10), band_top, int(s * 0.90), band_top + max(2, int(s * 0.014))],
                fill=GOLD)
    for i in range(3):
        bx = int(s * (0.36 + i * 0.14))
        d.ellipse([bx, band_top + int(s * 0.035), bx + int(s * 0.032),
                   band_top + int(s * 0.067)], fill=CREAM)

    return im


def make_icon(path=None, size=1024):
    """ICO 파일을 만든다 (16~256px 다중 해상도)."""
    from PIL import Image

    path = path or icon_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    im = draw_icon(size)
    tmp = path + ".png"
    im.save(tmp, "PNG")
    try:
        with Image.open(tmp) as src:
            src.save(path, format="ICO", sizes=[(x, x) for x in SIZES])
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass
    return path


def ensure_icon(path=None, force=False):
    """아이콘이 없으면 만든다. 실패해도 예외를 밖으로 던지지 않는다."""
    path = path or icon_path()
    try:
        if os.path.isfile(path) and os.path.getsize(path) > 1000 and not force:
            return path
        return make_icon(path)
    except Exception:
        return path if os.path.isfile(path) else ""
