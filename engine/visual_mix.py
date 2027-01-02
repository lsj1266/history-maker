# -*- coding: utf-8 -*-
"""v2.3.90 — 🧮 시각 다양성 회계 (실사·도표·단순 글자 카드) — 눈속임 차단.

성재님 2027-01-02 — 머니체크 TV 새벽 2편(`NbqvH2dMUbA`) 콘택트시트 12칸 중 9칸이
똑같은 네이비/흰 바탕 + 큰 글씨 텍스트 카드였다. 그런데도 검수보고는
`고유 그림 179/179 · 중복 0` 으로 통과시켰다 — 글자 한 자만 바뀌면 렌더된 컷 PNG 가
서로 다른 파일(해시)이라 '고유 그림'으로 세어졌기 때문이다.

이 모듈은 컷 기록을 **화면에 실제로 보이는 것** 기준으로 나눠 센다:
  · real_photo — 합법 무료 실사 사진(또는 오디오북 액자·배경) 이 화면에 보이는 컷
  · chart      — 막대·꺾은선·비교표·체크리스트·타임라인·정리 카드(도표/표/목록)
  · text_card  — 네이비/흰 바탕 + 큰 숫자·제목만 있는 단순 글자 카드
  · other      — AI 설명 그림 등 그 밖의 그림

그리고 검수보고에 실제 집계값을 남긴다:
  realPhotoCount · chartCount · textCardCount · textCardRatio · maxConsecutiveSameLayout
차단(blocked) 기준:
  · textCardRatio > 0.25 (단순 글자 카드가 4분의 1을 넘음)
  · 머니체크·오디오북인데 realPhotoCount < 10 (오디오북은 고유 실사 15장 미만)
  · 머니체크에서 같은 단순 글자 카드가 연속 2컷 이상
순수 계산만 둔다(네트워크·서버 없음 · 시험 가능).
"""
import re

CHART_LAYOUTS = frozenset(("bar", "line", "checklist", "timeline", "summary", "stick_compare"))
TEXT_CARD_LAYOUTS = frozenset(("hook", "big_number", "photo", "key_card", ""))

# 목표 비율 (머니체크 TV · 생활경제 도표)
MONEY_REAL_PHOTO_TARGET = 0.60
MONEY_CHART_TARGET = 0.30
MONEY_TEXT_CARD_TARGET = 0.10
MONEY_TEXT_CARD_MAX_RATIO = 0.10      # 하드 가드 — 이 비율을 넘으면 글자 카드를 실사·도표로 바꾼다
MONEY_CHART_MIN_RATIO = 0.20          # 도표가 이보다 적으면 도표 변형을 늘린다
MONEY_CHART_MAX_RATIO = 0.40

TEXT_CARD_BLOCK_RATIO = 0.25          # v2.3.90 — 25% 초과면 업로드 차단
REAL_PHOTO_MIN = 10                   # 머니체크 TV 최소 실사 컷
# v2.3.92 — 실사 비율 하한(목표 60% · 차단 45% 미만) · 같은 레이아웃 연속 경고 기준
MONEY_REAL_PHOTO_BLOCK_MIN = 0.45
SAME_LAYOUT_TARGET_MAX = 3
AUDIOBOOK_PHOTO_MIN = 15              # 오디오북 2K 최소 고유 실사 장
AUDIOBOOK_PHOTO_TARGET = 25           # 오디오북 목표(15~25장 이상)
MAX_CONSECUTIVE_TEXT_CARD = 1         # 단순 글자 카드 연속 최대 1장(2장 연속 금지)


def _norm(v):
    return re.sub(r"\s+", " ", str(v or "")).strip().lower()


def photo_key(rec):
    """컷이 보여 주는 실사 원본의 열쇠(같은 사진인지 비교용). 없으면 ''."""
    if not isinstance(rec, dict):
        return ""
    for k in ("photo_path", "source_path", "src_path"):
        p = str(rec.get(k) or "").strip()
        if p:
            return "path:" + _norm(p)
    for k in ("photo_url", "asset_url"):
        u = str(rec.get(k) or "").strip().split("?")[0].split("#")[0].lower()
        if u:
            return "url:" + u
    for k in ("photo_id", "photo_asset_id"):
        v = str(rec.get(k) or "").strip()
        if v:
            return "id:" + v
    u = str(rec.get("url") or "").strip().split("?")[0].split("#")[0].lower()
    if u:
        return "url:" + u
    v = str(rec.get("id") or "").strip()
    if v and v != "None":
        return "id:" + v
    p = str(rec.get("path") or "").strip()
    return ("path:" + _norm(p)) if p else ""


def layout_of(rec):
    """컷 기록 1개 → 화면 레이아웃 이름('real_photo' | 'chart' | 'text_card' | 'other')."""
    if not isinstance(rec, dict):
        return "other"
    if rec.get("ai_explain") or str(rec.get("asset_kind") or "") == "ai_explain":
        return "other"
    kind = str(rec.get("kind") or "").strip().lower()
    lay = str(rec.get("layout") or rec.get("slide_type") or rec.get("slideType") or "").strip().lower()
    role = str(rec.get("audiobookRole") or "").strip().lower()
    if role in ("key", "background"):
        return "real_photo"
    if rec.get("narration_graphic") or str(rec.get("asset_kind") or "") == "narration_graphic":
        return "chart"
    has_photo = (bool(rec.get("photo")) or bool(str(rec.get("photo_path") or "").strip())
                 or bool(str(rec.get("photo_url") or "").strip()))
    if kind == "photo" and has_photo:
        return "real_photo"
    if kind in ("photo", "image") and has_photo and not lay:
        return "real_photo"
    if kind == "diagram" or rec.get("narration_graphic"):
        if lay in CHART_LAYOUTS:
            return "chart"
        return "text_card"
    if lay in CHART_LAYOUTS:
        return "chart"
    if lay and lay in TEXT_CARD_LAYOUTS:
        return "text_card"
    # v2.3.90 — 옛 컷 기록(health 사진 컷: asset_kind=photo · photo_url)도 실사로 센다
    if str(rec.get("asset_kind") or "").strip().lower() in ("photo", "stock"):
        return "real_photo"
    if has_photo and kind in ("", "image", "photo"):
        return "real_photo"
    if rec.get("stock") or str(rec.get("engine") or "") == "photo":
        return "real_photo"
    return "other"


def layout_key(rec, kind=None):
    """연속 같은 레이아웃인지 비교하는 열쇠 — 실사는 사진이 다르면 다른 레이아웃."""
    kind = kind or layout_of(rec)
    lay = str(rec.get("layout") or "").strip().lower() or str(rec.get("kind") or "").strip().lower()
    if kind == "real_photo":
        return "real_photo:" + (photo_key(rec) or "?")
    return "%s:%s" % (kind, lay or "?")


def diversity_report(records, fmt="", audiobook=False, moneycheck=None):
    """컷 기록 목록 → 시각 다양성 집계와 차단 사유.

    반환: {totalCuts, realPhotoCount, realPhotoUniqueCount, chartCount, textCardCount,
           otherCount, realPhotoRatio, chartRatio, textCardRatio, maxConsecutiveTextCard,
           maxConsecutiveSameLayout, blocked, reasons, warnings, line}
    """
    rows = [r for r in (records or []) if isinstance(r, dict)]
    if any(r.get("cut_no") for r in rows):
        try:
            rows = sorted(rows, key=lambda r: int(r.get("cut_no") or 0))
        except Exception:
            pass
    try:
        from . import formats as _fmts
        money = _fmts.is_moneycheck(fmt) if moneycheck is None else bool(moneycheck)
    except Exception:
        money = bool(moneycheck)
    n = len(rows)
    counts = {"real_photo": 0, "chart": 0, "text_card": 0, "other": 0}
    photo_keys = []
    max_text_run = 0
    run_text = 0
    max_same = 0
    prev_key, run_same = None, 0
    for r in rows:
        kind = layout_of(r)
        counts[kind] = counts.get(kind, 0) + 1
        if kind == "real_photo":
            k = photo_key(r)
            if k and k not in photo_keys:
                photo_keys.append(k)
        if kind == "text_card":
            run_text += 1
            if run_text > max_text_run:
                max_text_run = run_text
        else:
            run_text = 0
        lk = layout_key(r, kind)
        if lk == prev_key:
            run_same += 1
        else:
            prev_key, run_same = lk, 1
        if run_same > max_same:
            max_same = run_same
    total = n
    rp = counts["real_photo"]
    ch = counts["chart"]
    tc = counts["text_card"]
    rp_ratio = round(rp / float(total), 3) if total else 0.0
    ch_ratio = round(ch / float(total), 3) if total else 0.0
    tc_ratio = round(tc / float(total), 3) if total else 0.0
    reasons = []
    warnings = []
    if total:
        if tc_ratio > TEXT_CARD_BLOCK_RATIO:
            reasons.append("단순 글자 카드 %d컷(%.0f%%) > 25%%" % (tc, tc_ratio * 100.0))
        if money and rp < REAL_PHOTO_MIN:
            reasons.append("실사 컷 %d < 최소 %d컷 (머니체크 TV 실사 60%% 목표)" % (rp, REAL_PHOTO_MIN))
        if audiobook and len(photo_keys) < AUDIOBOOK_PHOTO_MIN:
            reasons.append("오디오북 고유 실사 %d장 < 최소 %d장" % (len(photo_keys), AUDIOBOOK_PHOTO_MIN))
        if money and max_text_run > MAX_CONSECUTIVE_TEXT_CARD:
            reasons.append("단순 글자 카드 연속 %d컷 (허용 1컷)" % max_text_run)
        if money and rp_ratio < MONEY_REAL_PHOTO_TARGET - 0.10:
            warnings.append("실사 비율 %.0f%% < 목표 60%%" % (rp_ratio * 100.0))
        if money and rp_ratio < MONEY_REAL_PHOTO_BLOCK_MIN:
            reasons.append("실사 비율 %.0f%% < 최소 %.0f%% (목표 60%%)"
                           % (rp_ratio * 100.0, MONEY_REAL_PHOTO_BLOCK_MIN * 100.0))
        if money and max_same > SAME_LAYOUT_TARGET_MAX:
            warnings.append("같은 레이아웃 %d컷 연속 > 목표 %d컷" % (max_same, SAME_LAYOUT_TARGET_MAX))
        if money and tc_ratio > MONEY_TEXT_CARD_MAX_RATIO:
            warnings.append("글자 카드 %.0f%% > 목표 10%%" % (tc_ratio * 100.0))
        if audiobook and len(photo_keys) < AUDIOBOOK_PHOTO_TARGET:
            warnings.append("오디오북 고유 실사 %d장 < 목표 %d장" % (len(photo_keys), AUDIOBOOK_PHOTO_TARGET))
    out = {
        "totalCuts": int(total), "realPhotoCount": int(rp),
        "realPhotoUniqueCount": int(len(photo_keys)),
        "chartCount": int(ch), "textCardCount": int(tc), "otherCount": int(counts["other"]),
        "realPhotoRatio": float(rp_ratio), "chartRatio": float(ch_ratio),
        "textCardRatio": float(tc_ratio),
        "maxConsecutiveTextCard": int(max_text_run),
        "maxConsecutiveSameLayout": int(max_same),
        "targetRealPhotoRatio": float(MONEY_REAL_PHOTO_TARGET),
        "targetChartRatio": float(MONEY_CHART_TARGET),
        "targetTextCardRatio": float(MONEY_TEXT_CARD_TARGET),
        "moneycheck": bool(money), "audiobook": bool(audiobook),
        "blocked": bool(reasons), "reasons": reasons, "warnings": warnings,
    }
    out["line"] = ("실사 %d컷(%.0f%% · 고유 %d장) · 도표 %d컷(%.0f%%) · 글자 카드 %d컷(%.0f%%) · "
                   "글자 카드 최대 연속 %d · 같은 레이아웃 최대 연속 %d%s%s"
                   % (rp, rp_ratio * 100.0, len(photo_keys), ch, ch_ratio * 100.0,
                      tc, tc_ratio * 100.0, max_text_run, max_same,
                      (" · 차단: " + " · ".join(reasons)) if reasons else "",
                      (" · 주의: " + " · ".join(warnings)) if warnings else ""))
    return out
