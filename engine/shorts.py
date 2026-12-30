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
from . import shorts_safe

SHORTS_MAX = 59.0        # 유튜브 쇼츠 1분 제한보다 살짝 아래
SHORTS_MIN = 45.0        # 너무 짧으면 몰입이 안 된다
CARD_SEC = 4.0           # 마지막 '본편에서 이어집니다' 카드
TARGET = 55.0            # 카드 포함 전체 길이 목표
XFADE = 0.8              # video.XFADE 와 같은 값 (장면 시작 시각 계산용)
# v2.3.57 — ③ 쇼츠 마지막 멘트 고정 (성재님 "뒷원리는 아래 관련 동영상")
END_LINE_FIXED = "뒷원리는 아래 관련 동영상"

# v2.3.77 — 성재님 11:06 "앞으로 쇼츠가 먼저가 아니라 본편을 제대로 만들고 본편에 있는 앞부분을 쇼츠로 떼서 보내면 되잖아."
OPENING_PICK_SEC = 45.0     # 쇼츠는 완성된 본편의 앞부분(0~45초)에서 가장 강렬한 구간을 뽑는다
SHORTS_MIN_BODY = 20.0      # 문장 경계로 줄여도 이보다 짧아지면 자르지 않는다


def end_card_lines(main_title=""):
    """쇼츠 끝카드 두 줄 — 고정 멘트 + 본편 안내."""
    return (END_LINE_FIXED, "본편 전체 보기")

# ---- v2.3.16 카드형 역사 쇼츠 레이아웃 (1080×1920)
CARD_W, CARD_H = 1080, 1920
CARD_WHITE = (255, 255, 255)
CARD_INK = (17, 17, 17)          # 제목·대사 검정
CARD_DIM = (90, 90, 90)
CARD_X = 48                      # 흰 카드 좌우 여백
# v2.3.77 — 카드 글씨·대사가 유튜브 쇼츠 하단 UI(화면 위 65% 부터)와 겹치지 않게 카드 전체를 위로 올렸다
CARD_Y = 120                     # 카드 위 여백 (150 → 120)
CARD_PAD = 44                    # 카드 안쪽 여백
MEDIA_RATIO = 16 / 9.0           # 가운데 영상 비율 (16:9)
TITLE_SIZE = 78                  # 후킹 제목 (굵게)
CAPTION_SIZE = 52                # 핵심 대사

# 긴장감이 높은 대목 표시 — 반전·질문·전환에서 사람이 멈춘다
HOOK_WORDS = ("그런데", "그 순간", "그때", "결국", "아무도", "몰랐", "진짜", "반전",
              "왜", "비밀", "마지막", "그날", "그 밤", "그러나", "하지만", "문제는")


def scene_offsets(scene_plan, xfade=None):
    """장면별 본편 시작 시각 — video.render 의 디졸브 겹침을 반영한다.

    v2.3.44 — xfade 를 주면 그 값(건강창고 하드 컷 0초)으로 계산한다.
    """
    xf = float(XFADE if xfade is None else xfade)
    out, acc = [], 0.0
    for sc in scene_plan or []:
        out.append(round(acc, 3))
        acc += max(0.0, float(sc.get("duration") or 0) - xf)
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


def pick_window(scene_plan, scenes=None, total=None, target=TARGET, card_sec=CARD_SEC, xfade=None,
                opening_sec=OPENING_PICK_SEC, snap=True):
    """가장 긴장감 있는 구간을 고른다 → (start, dur).

    · 도입부(첫 장면)에 가산점 — 훅이 이미 앞에 심겨 있다.
    · 마지막 장면은 여운/마무리라 감점 — 중간에서 끊겨야 '본편에서 이어집니다'가 산다.
    · 본편이 목표보다 짧으면 처음부터 끝까지 쓴다.
    v2.3.44 — xfade(장면 전환 겹침) 인자. 건강창고는 0(하드 컷).
    v2.3.77 — 성재님 11:06 "본편을 제대로 만들고 본편에 있는 앞부분을 쇼츠로 떼서 보내면 되잖아":
      완성된 본편의 **앞부분(0~45초)** 안에서 가장 강렬한 구간을 고르고(opening_sec),
      끝은 **문장 경계**에 맞춘다(snap — 문장 중간 컷 금지 · 길이는 늘리지 않는다).
    """
    xf = float(XFADE if xfade is None else xfade)
    durs = [max(0.0, float(s.get("duration") or 0)) for s in (scene_plan or [])]
    if not durs:
        return 0.0, max(SHORTS_MIN, min(SHORTS_MAX - card_sec, target - card_sec))
    full = sum(durs) - xf * (len(durs) - 1)
    total = float(total or full)
    body = max(15.0, min(target - card_sec, SHORTS_MAX - card_sec))
    if total <= body:
        return 0.0, round(max(1.0, total), 2)
    offs = scene_offsets(scene_plan, xfade=xf)
    texts = [str((s or {}).get("text") or "") for s in (scenes or [])]
    best, best_score = (0.0, round(body, 2)), -1.0
    for i, off in enumerate(offs):
        start = min(off, max(0.0, total - body))
        if opening_sec is not None and start > float(opening_sec):
            continue                     # v2.3.77 — 본편 앞부분(0~45초) 우선
        score = hook_score(texts[i]) if i < len(texts) else 0.0
        if i == 0:
            score += 3.0                     # 도입부 우선
        if i == len(offs) - 1:
            score -= 2.0                     # 마무리 대목은 피한다
        if score > best_score:
            best, best_score = (round(start, 2), round(body, 2)), score
    start, dur = best
    if snap:
        dur = snap_sentence_end(scene_plan, scenes, start, dur, xfade=xf)
    return round(start, 2), round(dur, 2)


def sentence_ends(scene_plan, scenes=None, xfade=None):
    """v2.3.77 — 장면 대본을 문장 단위로 나눠 각 문장이 끝나는 본편 시각(초) 목록."""
    xf = float(XFADE if xfade is None else xfade)
    offs = scene_offsets(scene_plan, xfade=xf)
    out = []
    for i, sc in enumerate(scene_plan or []):
        dur = max(0.0, float((sc or {}).get("duration") or 0.0))
        if dur <= 0:
            continue
        txt = ""
        if scenes and i < len(scenes):
            txt = str((scenes[i] or {}).get("text") or "")
        if not txt:
            txt = str((sc or {}).get("text") or "")
        parts = [p.strip() for p in re.split(r"(?<=[.!?。？！])\s+", txt.strip()) if p.strip()]
        if not parts:
            continue
        tot = sum(len(p) for p in parts) or 1
        cur = offs[i]
        for p in parts:
            cur += dur * (len(p) / float(tot))
            out.append(round(min(offs[i] + dur, cur), 2))
    return sorted(out)


def snap_sentence_end(scene_plan, scenes, start, dur, xfade=None, min_dur=SHORTS_MIN_BODY):
    """v2.3.77 — 잘라 낼 구간 끝을 문장 경계에 맞춘다(문장 중간에서 끊지 않는다 · 길이는 늘리지 않는다)."""
    try:
        start = float(start)
        dur = float(dur)
    except Exception:
        return dur
    if dur <= 0:
        return dur
    end = start + dur
    try:
        ends = [b for b in sentence_ends(scene_plan, scenes, xfade=xfade) if start < b <= end + 1e-6]
    except Exception:
        return dur
    if not ends:
        return dur
    last = max(ends)
    if end - last <= 0.35:          # 이미 문장 끝에 붙어 있다
        return dur
    trimmed = round(last - start, 2)
    if trimmed <= 0 or trimmed >= dur or trimmed < float(min_dur):
        return dur
    return trimmed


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

    y = int(h * 0.14)               # v2.3.77 — 0.34 → 0.14: 끝카드 글씨가 쇼츠 하단 UI 위에서 끝나게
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


def _cut_sentences(texts, starts, ends):
    """컷 텍스트 목록 → 문장 목록 [{start,end,text}].

    v2.3.47 — 컷 경계에서 문장이 반 토막(예: '…자주 범하' / '는 식습관…') 나도
    이어 붙여서 완결된 문장으로 되살린다 (쇼츠 대사가 단어 중간에서 끝나지 않게).
    """
    out, cur, cur_st, cur_en = [], "", None, None
    for i, t in enumerate(texts or []):
        t = re.sub(r"\s+", " ", str(t or "")).strip()
        if not t:
            continue
        st = float(starts[i]) if i < len(starts or []) else 0.0
        en = float(ends[i]) if i < len(ends or []) else st
        buf = (cur + " " + t).strip() if cur else t
        if cur_st is None:
            cur_st = st
        cur_en = en
        parts = re.split(r"(?<=[.!?。？！])\s+", buf)
        for sent in parts[:-1]:
            sent = sent.strip()
            if sent:
                out.append({"start": cur_st, "end": cur_en, "text": sent})
            cur_st = st
        cur = parts[-1].strip()
    if cur:
        out.append({"start": cur_st if cur_st is not None else 0.0,
                    "end": cur_en if cur_en is not None else 0.0, "text": cur})
    return out


def _trim_words(text, max_chars):
    """최대 글자 수를 넘으면 단어 경계에서만 줄이고 … — 단어 중간 절단 금지."""
    best = str(text or "").strip()
    if len(best) <= max_chars:
        return best
    cut = best[:max_chars]
    p = cut.rfind(" ")
    if p > 0:
        cut = cut[:p]
    return cut.rstrip(" ,·") + "…"


def pick_caption(scene_plan, scenes=None, start=0.0, dur=0.0, max_chars=58, xfade=None):
    """쇼츠에 깔 '핵심 대사' 한 줄 — 잘라 낸 구간에서 가장 훅이 센 문장.

    v2.3.47 — 컷 조각이 아니라 이어 붙인 완결 문장에서 고른다(단어 중간에서 끝나지 않게).
    """
    offs = scene_offsets(scene_plan, xfade=xfade)
    durs = [max(0.0, float((sc or {}).get("duration") or 0.0)) for sc in (scene_plan or [])]
    texts = [str((sc or {}).get("text") or "") for sc in (scene_plan or [])]
    if not texts and scenes:
        texts = [str((sc or {}).get("text") or "") for sc in (scenes or [])]
        offs = [0.0] * len(texts)
        durs = [0.0] * len(texts)
    if not texts:
        return ""
    xs = float(XFADE if xfade is None else xfade)
    ends = [offs[i] + max(0.0, durs[i] - xs) if durs[i] else offs[i] for i in range(len(texts))]
    sents = _cut_sentences(texts, offs, ends)
    if not sents:
        return ""
    w_st = float(start or 0)
    w_en = w_st + max(1.0, float(dur or 0))
    pool = [s for s in sents if s["start"] < w_en and s["end"] > w_st]
    if not any(offs) or not pool:
        pool = sents
    best, best_score = "", -1.0
    for s in pool:
        sent = str(s.get("text") or "").strip().strip('"\'“”‘’')
        if len(sent) < 8 or len(sent) > max_chars + 20:
            continue
        sc = hook_score(sent)
        if sc > best_score:
            best, best_score = sent, sc
    if not best:
        best = str(pool[0].get("text") or "").strip()
    return _trim_words(best.strip(), max_chars)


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
    card_bottom = min(h - CARD_Y, my + mh + 32 + 2 * int(CAPTION_SIZE * 1.38) + 120,
                      shorts_safe.safe_bottom(h))   # v2.3.77 — 카드도 유튜브 쇼츠 UI 위(62%)까지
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
    cy = my + mh + 32                 # v2.3.77 — 56 → 32: 핵심 대사 2줄까지 62% 안에 들어온다
    if str(caption or "").strip():          # ③ 검정 핵심 대사
        cf, clines = _fit_lines(draw, '"%s"' % str(caption).strip(), fp, CAPTION_SIZE,
                                inner_w, 2, min_size=36)
        for ln in clines:
            cw = draw.textlength(ln, font=cf)
            draw.text(((w - cw) / 2, cy), ln, font=cf, fill=CARD_INK)
            cy += int(cf.size * 1.38)
    img.save(path, "PNG")
    return {"path": path, "media": box, "size": (w, h), "title": title, "caption": caption}


# ---- v2.3.33 건강(알고보면) 9:16 쇼츠 안전 구역 레이아웃 (720×1280 기준)
# 성재님 2026-12-22 실제 폰 캡처(attachments/2026-12-22/3193-b1d8af616f8b4284990bf7a040eefd87.jpg):
#   · 하단 자막 박스가 유튜브 쇼츠 하단 UI(@handle · 제목 · 조회수 · 동영상 공유)와 겹침
#   · 좌상단 배지가 ← 뒤로가기 화살표와 겹침 · 우측 좋아요/댓글/공유 버튼 열 주의
#   → 아래 비율 밖에는 아무것도 그리지 않는다(720×1280 기준 픽셀: 배지 y>=122 · 제목 179~307 ·
#     자막 박스 하단 <=864 · 가로 58~605 = 우측 여백 16%)
VERT_W, VERT_H = 720, 1280
SAFE_BADGE_MIN_Y = 0.095        # 좌상단 ← 화살표(≈6~9.5%) 아래 — 1280 기준 122px
SAFE_TITLE_TOP = 0.14           # 상단 상태바·뒤로가기 화살표 피해 후킹 제목 시작 (179px)
SAFE_TITLE_BOTTOM = 0.24        # 후킹 제목 박스 끝 (307px)
SAFE_SUB_TOP = shorts_safe.HEALTH_SUB_TOP_RATIO    # v2.3.77 — 0.56 → 0.36 (자막을 위로 올린 만큼 공간을 넓힘)
# v2.3.77 — 하단 자막 박스 아랫선: 0.675(864px) → 0.51(653px · 1080×1920 기준 980px)
#   유튜브 Shorts UI(@채널명·제목·AI 배지·관련 동영상)가 화면 위 65%(832px)부터 시작해서
#   0.675(864px)는 UI와 완전히 겹쳤다(성재님 12-30 10:37 폰 캡처 적발). 그 아래 엔딩 훅(≈1172px)까지 UI(1190px) 위.
SAFE_SUB_BOTTOM = shorts_safe.HEALTH_SUB_BOTTOM_RATIO
SAFE_LEFT = 0.08                # 720 기준 58px
SAFE_RIGHT = 0.84               # 720 기준 605px — 우측 좋아요·댓글·공유 버튼 피해 16% 여백
VERT_BADGE_SIZE = 24
VERT_TITLE_SIZE = 36
VERT_SUB_SIZE = 34
VERT_CHIP_FILL = (255, 252, 244, 242)      # v2.3.32 건강화사 크림 화이트 칩
VERT_CHIP_LINE = (255, 190, 70, 255)       # 따뜻한 골드 테두리
VERT_INK = (16, 86, 60)                    # 짙은 그린 글씨
VERT_INK_DARK = (22, 28, 38)
VERT_DOT = (255, 176, 32)


def vertical_safe_zone(w=VERT_W, h=VERT_H):
    """세로 쇼츠 안전 구역 픽셀 사각형 (720×1280 기준)."""
    w, h = int(w), int(h)
    return {"w": w, "h": h,
            "badgeMinY": int(round(h * SAFE_BADGE_MIN_Y)),      # 1280 → 122
            "titleTop": int(round(h * SAFE_TITLE_TOP)),          # 1280 → 179
            "titleBottom": int(round(h * SAFE_TITLE_BOTTOM)),    # 1280 → 307
            "subTop": int(round(h * SAFE_SUB_TOP)),              # 1280 → 717
            "subBottom": int(round(h * SAFE_SUB_BOTTOM)),        # 1280 → 864
            "left": int(round(w * SAFE_LEFT)),                    # 720 → 58
            "right": int(round(w * SAFE_RIGHT))}                  # 720 → 605


def _v_bbox_h(draw, text, font):
    bb = draw.textbbox((0, 0), str(text or ""), font=font)
    return max(1, bb[3] - bb[1]), bb[1]


def _v_wrap_words(draw, text, font, max_w):
    """어절(공백) 단위 줄바꿈 — 단어 중간에서 꿄지 않는다.

    한 어절이 줄 폭보다 넓을 때만(한글에서는 거의 없음) 글자 단위로 나눈다.
    """
    words = str(text or "").split()
    if not words:
        return []
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip() if cur else w
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            continue
        if cur:
            lines.append(cur)
            cur = ""
        if draw.textlength(w, font=font) <= max_w:
            cur = w
            continue
        piece = ""
        for ch in w:
            if piece and draw.textlength(piece + ch, font=font) > max_w:
                lines.append(piece)
                piece = ch
            else:
                piece += ch
        cur = piece
    if cur:
        lines.append(cur)
    return lines


def _v_ellipsis_lines(draw, text, font, max_w, max_lines):
    """최후 수단 — 어절 경계까지만 보여 주고 마지막 줄 끝에 … 를 붙인다."""
    words = str(text or "").split()
    lines, cur, i = [], "", 0
    while i < len(words) and len(lines) < max_lines:
        w = words[i]
        trial = (cur + " " + w).strip() if cur else w
        if draw.textlength(trial, font=font) <= max_w:
            cur = trial
            i += 1
            continue
        if cur:
            lines.append(cur)
            cur = ""
            continue
        # 한 어절이 폭보다 넓을 때만 글자 단위
        piece = ""
        for ch in w:
            if piece and draw.textlength(piece + ch, font=font) > max_w:
                lines.append(piece)
                piece = ch
            else:
                piece += ch
        cur = piece
        i += 1
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if i < len(words) and lines:
        last = lines[-1]
        while last and draw.textlength(last + "…", font=font) > max_w:
            sp = last.rfind(" ")
            last = last[:sp] if sp > 0 else last[:-1]
        lines[-1] = (last.rstrip() + "…") if last else "…"
    return lines


def _fit_vertical_lines(draw, text, font_path, max_w, max_lines, sizes, gap,
                        pad_t, pad_b, max_h=None):
    """세로 쇼츠 글자 맞춤 — 폭·줄 수·높이(max_h)에 드는 가장 큰 글씨를 고른다.

    v2.3.47 — 어절 단위 줄바꿈(단어 중간 절단 0) · 좌우로 넘치면 글씨 자동 축소 ·
    아무리 줄여도 안 들어가면 어절 경계에서 … 로 줄인다(글자 중간 절단·줄 통째 버리기 금지).
    """
    raw = str(text or "").strip()
    if not raw:
        return None, [], 0
    explicit = [ln.strip() for ln in raw.split("\n") if ln.strip()] or [raw]
    fallback = None
    for size in sizes:
        font = ImageFont.truetype(font_path, int(size))
        lines = []
        for ln in explicit:
            lines.extend(_v_wrap_words(draw, ln, font, max_w))
        if len(lines) > max_lines:
            continue
        if any(draw.textlength(ln, font=font) > max_w + 0.5 for ln in lines):
            continue
        ths = [_v_bbox_h(draw, ln, font)[0] for ln in lines]
        pt, pb = int(round(size * pad_t)), int(round(size * pad_b))
        total = sum(t + pt + pb for t in ths) + gap * max(0, len(lines) - 1)
        if max_h is None or total <= max_h:
            return font, lines, total
        if fallback is None:
            fallback = (font, lines, total)
    if fallback is not None:
        if max_h is None or fallback[2] <= max_h:
            return fallback
    msize = int(min(list(sizes)))
    font = ImageFont.truetype(font_path, msize)
    lines = []
    for k, ln in enumerate(explicit):
        rest = " ".join(explicit[k:])
        room = max_lines - len(lines)
        if room <= 0:
            break
        got = _v_wrap_words(draw, rest, font, max_w)
        if len(got) <= room:
            lines.extend(got)
            break
        lines.extend(_v_ellipsis_lines(draw, rest, font, max_w, room))
        break
    ths = [_v_bbox_h(draw, ln, font)[0] for ln in lines]
    pt, pb = int(round(msize * pad_t)), int(round(msize * pad_b))
    total = sum(t + pt + pb for t in ths) + gap * max(0, len(lines) - 1)
    return font, lines, total


def _v_chip(draw, box, radius):
    """화사한 크림 화이트 칩 + 골드 테두리 + 옅은 그림자."""
    x0, y0, x1, y1 = box
    draw.rounded_rectangle([x0 + 2, y0 + 4, x1 + 2, y1 + 4], radius=radius, fill=(0, 0, 0, 46))
    draw.rounded_rectangle(box, radius=radius, fill=VERT_CHIP_FILL,
                           outline=VERT_CHIP_LINE, width=3)


def _draw_v_badge(draw, font_path, text, x, y, size=VERT_BADGE_SIZE):
    """채널 배지('● 알고보면') — 좌상단 ← 화살표 아래(y>=0.095H)에만 그린다. → (x0,y0,x1,y1)"""
    label = str(text or "알고보면").strip() or "알고보면"
    font = ImageFont.truetype(font_path, int(size))
    bb = draw.textbbox((0, 0), label, font=font)
    tw, th = max(1, bb[2] - bb[0]), max(1, bb[3] - bb[1])
    dot = max(8, int(round(size * 0.46)))
    pad_l = dot + int(size * 0.62)
    pad_r = int(size * 0.62)
    pad_y = int(round(size * 0.42))
    bw, bh = pad_l + tw + pad_r, th + pad_y * 2
    box = [int(x), int(y), int(x + bw), int(y + bh)]
    _v_chip(draw, box, radius=max(8, int(round(size * 0.62))))
    cy = box[1] + bh // 2
    draw.ellipse([box[0] + int(size * 0.34), cy - dot // 2,
                  box[0] + int(size * 0.34) + dot, cy - dot // 2 + dot], fill=VERT_DOT)
    draw.text((box[0] + pad_l, box[1] + pad_y - bb[1]), label, font=font, fill=VERT_INK)
    return tuple(box)


def make_health_frame(path, title="", subtitle="", badge="알고보면", w=VERT_W, h=VERT_H,
                      title_lines=2, subtitle_lines=2, title_bottom_max=None):
    """v2.3.33 — 건강(알고보면) 9:16 쇼츠 안전 구역 프레임 (투명 PNG · 기본 720×1280).

    유튜브 쇼츠 UI와 절대 겹치지 않게 세 요소만 안전 구역 안에 그린다:
      ① 채널 배지 '● 알고보면' — 좌상단, y >= 0.095H (← 화살표 아래)
      ② 상단 후킹 제목 박스 — 가운데 정렬, y = 0.14H ~ 0.24H
      ③ 하단 자막 박스 — 가운데 정렬, 가로 0.08W ~ 0.84W · 박스 하단 <= 0.675H (720×1280 → 864px)
    배경은 투명 — 실사 사진/영상 위에 그대로 얹는다(frame['full'] = True).
    v2.3.37 — title_bottom_max(px) 를 주면 제목 박스 아랫선을 그 안으로 더 조인다
    (기본 None → 기존 0.24H(307px) 그대로 · 원리·공학 독립 쇼츠는 298px).
    반환: {path, size, full, media, safe, badge, title, titleBoxes, subtitle, badgeText, subtitleText}
    """
    w, h = int(w), int(h)
    zone = vertical_safe_zone(w, h)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fp = thumb_mod.find_font(bold=True) or thumb_mod.find_font()
    info = {"path": path, "size": (w, h), "full": True, "media": (0, 0, w, h),
            "safe": zone, "badge": (0, 0, 0, 0), "title": (0, 0, 0, 0),
            "titleBoxes": [], "subtitle": (0, 0, 0, 0),
            "badgeText": str(badge or "알고보면"), "subtitleText": str(subtitle or ""),
            "titleText": str(title or ""),
            "titleLines": [], "subtitleLines": [], "titleSize": 0, "subtitleSize": 0}
    if not fp:
        img.save(path, "PNG")
        return info
    max_w = max(40, zone["right"] - zone["left"])

    # ① 채널 배지 — ← 화살표 아래 (y >= badgeMinY)
    info["badge"] = _draw_v_badge(draw, fp, badge, zone["left"], zone["badgeMinY"])

    # ② 상단 후킹 제목 — y = 0.14H ~ 0.24H, 가운데 정렬
    t_title = str(title or "").strip()
    if t_title:
        t_top = max(zone["titleTop"], int(info["badge"][3]) + 12)
        t_bottom = zone["titleBottom"]
        if title_bottom_max is not None:
            t_bottom = min(t_bottom, int(title_bottom_max))
        t_max_h = max(24, t_bottom - t_top)
        tf, tlines, _tot = _fit_vertical_lines(
            draw, t_title, fp, max_w, int(title_lines),
            sizes=range(VERT_TITLE_SIZE, 19, -2), gap=6, pad_t=0.30, pad_b=0.34, max_h=t_max_h)
        info["titleLines"] = list(tlines or [])
        info["titleSize"] = int(tf.size) if tf is not None else 0
        boxes, ty = [], t_top
        for ln in tlines:
            th, top = _v_bbox_h(draw, ln, tf)
            tw = draw.textlength(ln, font=tf)
            pt, pb = int(round(tf.size * 0.30)), int(round(tf.size * 0.34))
            bw = tw + (tf.size * 0.9)
            cx = w / 2.0
            x0 = max(zone["left"], int(round(cx - bw / 2.0)))
            x1 = min(zone["right"], int(round(cx + bw / 2.0)))
            if x1 - x0 < bw and x0 == zone["left"]:
                x1 = min(zone["right"], x0 + int(round(bw)))
            elif x1 - x0 < bw:
                x0 = max(zone["left"], x1 - int(round(bw)))
            box = [x0, ty, x1, ty + th + pt + pb]
            _v_chip(draw, box, radius=16)
            draw.text(((x0 + x1 - tw) / 2.0, box[1] + pt - top), ln, font=tf, fill=VERT_INK)
            boxes.append(tuple(box))
            ty = box[3] + 6
        if boxes:
            info["titleBoxes"] = boxes
            info["title"] = (min(b[0] for b in boxes), boxes[0][1],
                             max(b[2] for b in boxes), boxes[-1][3])

    # ③ 하단 자막 — 가로 0.08W~0.84W · 박스 하단 <= 0.675H
    t_sub = str(subtitle or "").strip()
    if t_sub:
        pad_x, pad_y, gap, bar_w, bar_gap = 20, 12, 4, 8, 10
        inner_w = max(60, max_w - 2 * pad_x - bar_w - bar_gap)
        sf, slines, _tot = _fit_vertical_lines(
            draw, t_sub, fp, inner_w, int(subtitle_lines),
            sizes=range(VERT_SUB_SIZE, 15, -2), gap=gap, pad_t=0.28, pad_b=0.30,
            max_h=max(20, zone["subBottom"] - zone["subTop"]))
        info["subtitleLines"] = list(slines or [])
        info["subtitleSize"] = int(sf.size) if sf is not None else 0
        if sf is not None and slines:
            ths = [_v_bbox_h(draw, ln, sf) for ln in slines]
            pt, pb = int(round(sf.size * 0.28)), int(round(sf.size * 0.30))
            bh = sum(th[0] + pt + pb for th in ths) + gap * max(0, len(slines) - 1)
            tw = max(draw.textlength(ln, font=sf) for ln in slines)
            bw = min(max_w, int(round(tw + 2 * pad_x + bar_w + bar_gap)))
            bx0 = int(round((w - bw) / 2.0))
            bx0 = max(zone["left"], min(bx0, zone["right"] - bw))
            bx1 = bx0 + bw
            by1 = zone["subBottom"]
            by0 = by1 - bh
            box = (bx0, by0, bx1, by1)
            _v_chip(draw, box, radius=20)
            draw.rounded_rectangle([bx0 + 12, by0 + 12, bx0 + 12 + bar_w, by1 - 12],
                                   radius=4, fill=VERT_DOT)
            cy = by0
            # v2.3.48 — 글씨를 실제 칩 안쪽(좌측 바·여백 제외) 안에서 가운데 맞춤 —
            #   inner_w 기준 정렬은 짧은 줄에서 글씨가 칩 오른쪽 테두리 밖으로 몇 px 넘쳤다
            for ln, (th, top) in zip(slines, ths):
                lw = draw.textlength(ln, font=sf)
                _room = bw - (bar_w + bar_gap + 2 * pad_x) - lw
                lx = bx0 + bar_w + bar_gap + pad_x + max(0.0, _room / 2.0)
                draw.text((lx, cy + pt - top), ln, font=sf, fill=VERT_INK_DARK)
                cy += th + pt + pb + gap
            info["subtitle"] = box
    img.save(path, "PNG")
    return info


def inflow_note(title="", url=""):
    """쇼츠 설명·고정 문구에 들어가는 본편 안내."""
    head = "본편에서 이어집니다"
    if title:
        head += " · " + str(title).strip()
    if url:
        head += "\n▶ 본편 전체 보기 " + str(url).strip()
    return head
