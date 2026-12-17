# -*- coding: utf-8 -*-
"""v2.2.5 — 유입용 세로 쇼츠 (본편 1편 + 쇼츠 1편 세트).

성재님: "이방식으로 쇼츠하나 본편하나 만드는패턴으로 업데이트해"
(「숨겨진 역사 이야기」 쇼츠처럼 본편의 가장 긴장감 있는 대목 50~60초를 잘라 쇼츠로 올리고,
 "본편에서 이어집니다"로 본편에 사람을 보내는 방식)

· 추가 AI 비용 0원 — 본편의 영상·오디오를 그대로 잘라 쓴다.
· 끝에 '본편에서 이어집니다' 카드(약 4초)를 붙여 1분을 넘지 않게 한다 (SHORTS_MAX).
· 유튜브 설명·고정 안내에는 본편 링크가 자동으로 들어간다 (engine/auto.shorts_description).

    pick_window(scene_plan, scenes, total)  → (start, dur) 본편에서 잘라 낼 구간
    make_card(path, title)                  → '본편에서 이어집니다' 세로 카드 PNG

v2.3.16 — 카드형 역사 쇼츠 (성재님 2026-12-17 "영상질이 딱이렇게",
  참고 화면 downloads/2026-12-17/D0UmItdTUec_hq.jpg)
  · 흰 카드 위에 ① 굵은 검정 후킹 제목(1~2줄) ② 가운데 16:9 실사 영상 ③ 아래 검정 핵심 대사
  · 카드 밖은 같은 장면을 흐리게 깐 배경 (참고 화면과 같은 결)
  · 로이창고 쇼핑 쇼츠(무자막·꿀템창고)와는 별개 — 히스토리메이커 예고편 전용 스타일
    make_card_frame(...) → 흰 카드 PNG + 가운데 영상 자리(media box)
"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

from . import thumbnail as thumb_mod

SHORTS_MAX = 59.0        # 유튜브 쇼츠 1분 제한보다 살짝 아래
SHORTS_MIN = 45.0        # 너무 짧으면 몰입이 안 된다
CARD_SEC = 4.0           # 마지막 '본편에서 이어집니다' 카드
TARGET = 55.0            # 카드 포함 전체 길이 목표
XFADE = 0.8              # video.XFADE 와 같은 값 (장면 시작 시각 계산용)

# ---- v2.3.16 카드형 역사 쇼츠 레이아웃 (1080×1920)
CARD_W, CARD_H = 1080, 1920
CARD_WHITE = (255, 255, 255)
CARD_INK = (17, 17, 17)          # 제목·대사 검정
CARD_DIM = (90, 90, 90)
CARD_X = 48                      # 흰 카드 좌우 여백
CARD_Y = 150                     # 카드 위 여백
CARD_PAD = 44                    # 카드 안쪽 여백
MEDIA_RATIO = 16 / 9.0           # 가운데 영상 비율 (16:9)
TITLE_SIZE = 78                  # 후킹 제목 (굵게)
CAPTION_SIZE = 52                # 핵심 대사

# 긴장감이 높은 대목 표시 — 반전·질문·전환에서 사람이 멈춘다
HOOK_WORDS = ("그런데", "그 순간", "그때", "결국", "아무도", "몰랐", "진짜", "반전",
              "왜", "비밀", "마지막", "그날", "그 밤", "그러나", "하지만", "문제는")


def scene_offsets(scene_plan):
    """장면별 본편 시작 시각 — video.render 의 디졸브 겹침(0.8초)을 반영한다."""
    out, acc = [], 0.0
    for sc in scene_plan or []:
        out.append(round(acc, 3))
        acc += max(0.0, float(sc.get("duration") or 0) - XFADE)
    return out


def hook_score(text):
    """대본 한 토막의 긴장감 점수 (0원 · 문자열만 본다)."""
    t = str(text or "")
    if not t.strip():
        return 0.0
    s = 0.0
    for w in HOOK_WORDS:
        s += 1.2 * t.count(w)
    s += 1.5 * min(4, t.count("?"))          # 질문은 이탈을 막는다
    s += 0.6 * min(6, len(re.findall(r"\d", t)))   # 숫자·연도는 구체성을 준다
    s += min(2.0, len(t) / 260.0)            # 너무 짧은 컷은 피한다
    return round(s, 3)


def pick_window(scene_plan, scenes=None, total=None, target=TARGET, card_sec=CARD_SEC):
    """가장 긴장감 있는 구간을 고른다 → (start, dur).

    · 도입부(첫 장면)에 가산점 — 훅이 이미 앞에 심겨 있다.
    · 마지막 장면은 여운/마무리라 감점 — 중간에서 끊겨야 '본편에서 이어집니다'가 산다.
    · 본편이 목표보다 짧으면 처음부터 끝까지 쓴다.
    """
    durs = [max(0.0, float(s.get("duration") or 0)) for s in (scene_plan or [])]
    if not durs:
        return 0.0, max(SHORTS_MIN, min(SHORTS_MAX - card_sec, target - card_sec))
    full = sum(durs) - XFADE * (len(durs) - 1)
    total = float(total or full)
    body = max(15.0, min(target - card_sec, SHORTS_MAX - card_sec))
    if total <= body:
        return 0.0, round(max(1.0, total), 2)
    offs = scene_offsets(scene_plan)
    texts = [str((s or {}).get("text") or "") for s in (scenes or [])]
    best, best_score = (0.0, round(body, 2)), -1.0
    for i, off in enumerate(offs):
        start = min(off, max(0.0, total - body))
        score = hook_score(texts[i]) if i < len(texts) else 0.0
        if i == 0:
            score += 3.0                     # 도입부 우선
        if i == len(offs) - 1:
            score -= 2.0                     # 마무리 대목은 피한다
        if score > best_score:
            best, best_score = (round(start, 2), round(body, 2)), score
    return best


def _wrap(draw, text, font, max_w):
    """한글 문장을 폭에 맞춰 줄바꿈한다 (공백 기준, 단어가 길면 글자 단위)."""
    words = str(text or "").split()
    if not words:
        return [""]
    lines, cur = [], words[0]
    for w in words[1:]:
        trial = cur + " " + w
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def make_card(path, title="", line1="본편에서 이어집니다", line2="", w=1080, h=1920):
    """쇼츠 끝에 붙는 세로 카드 — '본편에서 이어집니다' + 본편 제목 (v2.3.16 흰 카드형)."""
    img = Image.new("RGB", (w, h), CARD_WHITE)
    draw = ImageDraw.Draw(img)
    fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
    if not fp:
        img.save(path)
        return path
    ink, dim, gold = CARD_INK, CARD_DIM, (200, 150, 20)
    big = ImageFont.truetype(fp, 84)
    mid = ImageFont.truetype(fp, 50)
    small = ImageFont.truetype(fp, 38)

    y = int(h * 0.34)
    for ln in _wrap(draw, line1, big, int(w * 0.84))[:2]:
        tw = draw.textlength(ln, font=big)
        draw.text(((w - tw) / 2, y), ln, font=big, fill=ink)
        y += int(big.size * 1.3)

    y += int(h * 0.02)
    draw.line([(w * 0.30, y), (w * 0.70, y)], fill=(214, 214, 214), width=3)
    y += int(h * 0.045)

    for ln in _wrap(draw, title, mid, int(w * 0.82))[:3]:
        tw = draw.textlength(ln, font=mid)
        draw.text(((w - tw) / 2, y), ln, font=mid, fill=gold)
        y += int(mid.size * 1.34)

    if line2:
        y += int(h * 0.02)
        for ln in _wrap(draw, line2, small, int(w * 0.80))[:2]:
            tw = draw.textlength(ln, font=small)
            draw.text(((w - tw) / 2, y), ln, font=small, fill=dim)
            y += int(small.size * 1.4)

    img.save(path, "PNG" if str(path).lower().endswith(".png") else None)
    return path


def card_media_box(w=CARD_W, card_x=CARD_X, card_pad=CARD_PAD, title_lines=2,
                   title_size=TITLE_SIZE, card_y=CARD_Y, badge=True):
    """흰 카드 안 '가운데 영상' 자리 (x, y, w, h) — 제목 아래에 16:9 로 꽉 차게."""
    mw = w - 2 * (card_x + card_pad)
    mh = int(round(mw / MEDIA_RATIO / 2.0) * 2)
    my = card_y + 66 + (66 if badge else 0) + title_lines * int(title_size * 1.28) + 46
    return card_x + card_pad, my, mw, mh


def _fit_lines(draw, text, font_path, size, max_w, max_lines, min_size=34):
    """폭에 맞춰 줄바꿈하고, 너무 길면 글자를 줄여 max_lines 안에 넣는다."""
    size = int(size)
    while size >= min_size:
        font = ImageFont.truetype(font_path, size)
        lines = _wrap(draw, text, font, max_w)
        if len(lines) <= max_lines:
            return font, lines
        size -= 4
    font = ImageFont.truetype(font_path, min_size)
    return font, _wrap(draw, text, font, max_w)[:max_lines]


def pick_caption(scene_plan, scenes=None, start=0.0, dur=0.0, max_chars=58):
    """쇼츠에 깔 '핵심 대사' 한 줄 — 잘라 낸 구간에서 가장 훅이 센 문장."""
    offs = scene_offsets(scene_plan)
    texts = [str((sc or {}).get("text") or "") for sc in (scene_plan or [])]
    if not texts and scenes:
        texts = [str((sc or {}).get("text") or "") for sc in (scenes or [])]
        offs = [0.0] * len(texts)
    if not texts:
        return ""
    end = float(start or 0) + max(1.0, float(dur or 0))
    pool = [(i, t) for i, t in enumerate(texts)
            if not any(offs) or (offs[i] + 1.0 >= float(start or 0) and offs[i] < end)]
    pool = pool or list(enumerate(texts))
    best, best_score = "", -1.0
    for i, t in pool:
        for sent in re.split(r"(?<=[.!?。？！])\s+", t):
            sent = sent.strip().strip('"\'“”‘’')
            if len(sent) < 8 or len(sent) > max_chars + 20:
                continue
            sc = hook_score(sent)
            if sc > best_score:
                best, best_score = sent, sc
    if not best:
        best = (pool[0][1] if pool else "").strip()
    best = best.strip()
    if len(best) > max_chars:
        cut = best[:max_chars]
        if " " in cut:
            cut = cut[:cut.rfind(" ")]
        best = cut.rstrip(" ,·") + "…"
    return best


def make_card_frame(path, title="", caption="", w=CARD_W, h=CARD_H, media=None,
                    badge="역사 다큐", title_lines=2):
    """카드형 역사 쇼츠의 흰 카드 PNG (가운데는 투명 — 거기에 실사 영상이 들어간다).

    반환: {"path":..., "media": (x, y, w, h), "size": (w, h), "title":..., "caption":...}
    """
    box = tuple(media) if media else card_media_box(w=w, title_lines=title_lines,
                                                   badge=bool(badge))
    mx, my, mw, mh = box
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
    card_bottom = min(h - CARD_Y, my + mh + 56 + 2 * int(CAPTION_SIZE * 1.38) + 120)
    draw.rounded_rectangle([CARD_X, CARD_Y, w - CARD_X, card_bottom],
                           radius=26, fill=CARD_WHITE + (255,))
    if not fp:
        img.save(path, "PNG")
        return {"path": path, "media": box, "size": (w, h), "title": title, "caption": caption}

    inner_w = w - 2 * (CARD_X + CARD_PAD)
    y = CARD_Y + 66
    if badge:                               # 작은 노란 이름표 (참고 화면의 채널 배지 자리)
        bf = ImageFont.truetype(fp, 30)
        bw = draw.textlength(badge, font=bf)
        draw.rounded_rectangle([CARD_X + CARD_PAD, y - 8, CARD_X + CARD_PAD + bw + 34, y + 44],
                               radius=16, fill=(245, 197, 20))
        draw.text((CARD_X + CARD_PAD + 17, y - 2), badge, font=bf, fill=CARD_INK)
        y += 66
    tf, tlines = _fit_lines(draw, str(title or "").strip(), fp, TITLE_SIZE, inner_w,
                            title_lines, min_size=48)
    for ln in tlines:                       # ① 굵은 검정 후킹 제목
        tw = draw.textlength(ln, font=tf)
        draw.text(((w - tw) / 2, y), ln, font=tf, fill=CARD_INK)
        y += int(tf.size * 1.28)
    draw.rectangle([mx, my, mx + mw, my + mh], fill=(0, 0, 0, 0))    # ② 영상 자리(투명)
    cy = my + mh + 56
    if str(caption or "").strip():          # ③ 검정 핵심 대사
        cf, clines = _fit_lines(draw, '"%s"' % str(caption).strip(), fp, CAPTION_SIZE,
                                inner_w, 2, min_size=36)
        for ln in clines:
            cw = draw.textlength(ln, font=cf)
            draw.text(((w - cw) / 2, cy), ln, font=cf, fill=CARD_INK)
            cy += int(cf.size * 1.38)
    img.save(path, "PNG")
    return {"path": path, "media": box, "size": (w, h), "title": title, "caption": caption}


def inflow_note(title="", url=""):
    """쇼츠 설명·고정 문구에 들어가는 본편 안내."""
    head = "본편에서 이어집니다"
    if title:
        head += " · " + str(title).strip()
    if url:
        head += "\n▶ 본편 전체 보기 " + str(url).strip()
    return head
