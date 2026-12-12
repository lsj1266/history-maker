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
    """쇼츠 끝에 붙는 세로 카드 — '본편에서 이어집니다' + 본편 제목."""
    img = Image.new("RGB", (w, h), (8, 10, 15))
    draw = ImageDraw.Draw(img)
    # 아래에서 위로 밝아지는 은은한 금빛 (썸네일과 같은 톤)
    for y in range(h):
        t = y / float(h)
        r = int(8 + 26 * t * t)
        g = int(10 + 20 * t * t)
        b = int(15 + 12 * t * t)
        draw.line([(0, y), (w, y)], fill=(r, g, b))
    fp = thumb_mod.find_font()
    if not fp:
        img.save(path)
        return path
    gold, white, dim = (255, 210, 74), (248, 250, 252), (203, 213, 225)
    big = ImageFont.truetype(fp, 92)
    mid = ImageFont.truetype(fp, 54)
    small = ImageFont.truetype(fp, 40)

    y = int(h * 0.30)
    for ln in _wrap(draw, line1, big, int(w * 0.86)):
        tw = draw.textlength(ln, font=big)
        draw.text(((w - tw) / 2, y), ln, font=big, fill=gold, stroke_width=6,
                  stroke_fill=(0, 0, 0))
        y += int(big.size * 1.32)

    y += int(h * 0.03)
    draw.line([(w * 0.28, y), (w * 0.72, y)], fill=(90, 100, 120), width=3)
    y += int(h * 0.05)

    for ln in _wrap(draw, title, mid, int(w * 0.84))[:3]:
        tw = draw.textlength(ln, font=mid)
        draw.text(((w - tw) / 2, y), ln, font=mid, fill=white, stroke_width=5,
                  stroke_fill=(0, 0, 0))
        y += int(mid.size * 1.34)

    if line2:
        y += int(h * 0.02)
        for ln in _wrap(draw, line2, small, int(w * 0.82))[:2]:
            tw = draw.textlength(ln, font=small)
            draw.text(((w - tw) / 2, y), ln, font=small, fill=dim)
            y += int(small.size * 1.4)

    img.save(path)
    return path


def inflow_note(title="", url=""):
    """쇼츠 설명·고정 문구에 들어가는 본편 안내."""
    head = "본편에서 이어집니다"
    if title:
        head += " · " + str(title).strip()
    if url:
        head += "\n▶ 본편 전체 보기 " + str(url).strip()
    return head
