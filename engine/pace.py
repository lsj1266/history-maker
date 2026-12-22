# -*- coding: utf-8 -*-
"""v2.3.32 — 건강창고 수익화 업로드 페이스 기본값.

성재님 2026-12-22 확정 ("이렇게 히스토리설정해"):
 · 본편 : 5~7분 풀 대본 (2,000~2,400자) · 이틀에 1편 (주 3~4편)
 · 쇼츠 : 약 28~35초 (180~230자) · 하루 1편 (본편 링크 자동 포함)
 · 일괄 비축(예약 발행) 시 스팸 방지용 기본 스케줄 — 본편 2일 간격 · 쇼츠 1일 간격
 · 자동 업로드 자체는 기존 안전 기본값(upload: false — 내 PC에만 저장)을 그대로 둔다.
"""
import re
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

MAIN_MINUTES_MIN = 5
MAIN_MINUTES_MAX = 7
MAIN_CHARS_MIN = 2000
MAIN_CHARS_MAX = 2400
MAIN_CHARS_TARGET = 2200
MAIN_EVERY_DAYS = 2            # 이틀에 1편
MAIN_PER_WEEK = "3~4편"

SHORTS_SEC_MIN = 28
SHORTS_SEC_MAX = 35
SHORTS_CHARS_MIN = 180
SHORTS_CHARS_MAX = 230
SHORTS_CHARS_TARGET = 205
SHORTS_EVERY_DAYS = 1          # 하루 1편
SHORTS_CARD_SEC = 4.0          # 끝 '본편에서 이어집니다' 카드
SHORTS_WINDOW_TARGET = 32.0    # 카드 포함 목표(28~35초 안)
SHORTS_CHARS_PER_SEC = 6.0     # 30초 × 6자 ≈ 180자

UPLOAD_DEFAULT = False         # 자동 업로드 안전 기본값 유지(upload: false)

DEFAULT_PACE = {
    "enabled": True,
    "mainEveryDays": MAIN_EVERY_DAYS,
    "shortsEveryDays": SHORTS_EVERY_DAYS,
    "mainCharsMin": MAIN_CHARS_MIN,
    "mainCharsMax": MAIN_CHARS_MAX,
    "shortsCharsMin": SHORTS_CHARS_MIN,
    "shortsCharsMax": SHORTS_CHARS_MAX,
    "shortsSecMin": SHORTS_SEC_MIN,
    "shortsSecMax": SHORTS_SEC_MAX,
    "upload": UPLOAD_DEFAULT,
}


def default_pace():
    return dict(DEFAULT_PACE)


def _int(v, lo, hi, default):
    try:
        n = int(v)
    except Exception:
        n = int(default)
    return max(lo, min(hi, n))


def normalize(settings=None):
    """설정['pace'] → 정규화된 페이스 dict. upload 기본은 언제나 False."""
    s = settings if isinstance(settings, dict) else {}
    raw = s.get("pace") if isinstance(s.get("pace"), dict) else {}
    if not isinstance(s.get("pace"), dict) and any(
            k in s for k in ("paceMainEveryDays", "paceShortsEveryDays", "paceAutoSchedule")):
        # 평평한 설정 키로 저장한 경우도 받아 준다
        raw = {"mainEveryDays": s.get("paceMainEveryDays"),
               "shortsEveryDays": s.get("paceShortsEveryDays"),
               "enabled": s.get("paceAutoSchedule", True),
               "upload": s.get("paceUpload", False)}
    out = default_pace()
    exp = raw.get("enabled")
    if exp is not None:
        out["enabled"] = bool(exp)
    out["mainEveryDays"] = _int(raw.get("mainEveryDays"), 1, 14, MAIN_EVERY_DAYS)
    out["shortsEveryDays"] = _int(raw.get("shortsEveryDays"), 1, 7, SHORTS_EVERY_DAYS)
    out["mainCharsMin"] = _int(raw.get("mainCharsMin"), 500, 20000, MAIN_CHARS_MIN)
    out["mainCharsMax"] = _int(raw.get("mainCharsMax"), out["mainCharsMin"], 30000, MAIN_CHARS_MAX)
    out["shortsCharsMin"] = _int(raw.get("shortsCharsMin"), 60, 2000, SHORTS_CHARS_MIN)
    out["shortsCharsMax"] = _int(raw.get("shortsCharsMax"), out["shortsCharsMin"], 3000, SHORTS_CHARS_MAX)
    out["shortsSecMin"] = _int(raw.get("shortsSecMin"), 10, 120, SHORTS_SEC_MIN)
    out["shortsSecMax"] = _int(raw.get("shortsSecMax"), out["shortsSecMin"], 180, SHORTS_SEC_MAX)
    # 자동 업로드는 명시적으로 true 를 넣은 경우에만 켜진다(안전 기본값 upload:false)
    out["upload"] = bool(raw.get("upload") is True)
    return out


def summary(settings=None):
    """화면 표시용 한 줄 요약."""
    p = normalize(settings)
    return {
        "enabled": p["enabled"],
        "upload": p["upload"],
        "mainEveryDays": p["mainEveryDays"],
        "shortsEveryDays": p["shortsEveryDays"],
        "mainCharsMin": p["mainCharsMin"], "mainCharsMax": p["mainCharsMax"],
        "shortsCharsMin": p["shortsCharsMin"], "shortsCharsMax": p["shortsCharsMax"],
        "shortsSecMin": p["shortsSecMin"], "shortsSecMax": p["shortsSecMax"],
        "main": "본편 %d~%d분 · %s자 · %s에 1편 (주 %s)"
                % (MAIN_MINUTES_MIN, MAIN_MINUTES_MAX, format(MAIN_CHARS_TARGET, ","),
                   "이틀" if p["mainEveryDays"] == 2 else "%d일" % p["mainEveryDays"], MAIN_PER_WEEK),
        "shorts": "쇼츠 %d~%d초 · %s자 · %s (본편 링크 자동)"
                  % (SHORTS_SEC_MIN, SHORTS_SEC_MAX, SHORTS_CHARS_TARGET,
                     "하루 1편" if p["shortsEveryDays"] == 1
                     else "%d일마다 1편" % p["shortsEveryDays"]),
        "uploadNote": "자동 업로드 안전 기본값 유지 (upload: false — 내 PC에만 저장)",
    }


# ------------------------------------------------------------------ 분량
def clamp_int(v, lo, hi, default):
    return _int(v, lo, hi, default)


def main_chars_range(settings=None):
    p = normalize(settings)
    return p["mainCharsMin"], p["mainCharsMax"]


def shorts_chars_range(settings=None):
    p = normalize(settings)
    return p["shortsCharsMin"], p["shortsCharsMax"]


def shorts_sec_range(settings=None):
    p = normalize(settings)
    return p["shortsSecMin"], p["shortsSecMax"]


def check_chars(text, kind="main", settings=None):
    """대본 글자 수가 페이스 범위 안인지 → {ok, chars, min, max, kind}."""
    chars = len(re.sub(r"\s+", " ", str(text or "")).strip())
    if str(kind).lower().startswith("short"):
        lo, hi = shorts_chars_range(settings)
    else:
        lo, hi = main_chars_range(settings)
    return {"ok": lo <= chars <= hi, "chars": chars, "min": lo, "max": hi, "kind": kind}


def health_main_budget(minutes=5, settings=None):
    """건강창고 본편 분량 — 5분(기본)이면 2,000~2,400자(5~7분) 풀 대본.

    장면 호흡은 기존 그대로(18초 → 5분이면 17장면 · v2.3.29 시험 고정값)이고,
    장면당 글자 수를 올려 2,200자를 채운다(17장면 × 129자 = 2,193자 → 약 7분).
    15·30분을 고르면 기존 호흡(18초 · 5.2자/초) 그대로. 반환: (장면 수, 장면당 글자 수)
    """
    try:
        m = int(minutes or 5)
    except Exception:
        m = 5
    if m <= 5:
        lo, hi = main_chars_range(settings)
        target = max(lo, min(hi, MAIN_CHARS_TARGET))
        n = max(10, int(round(300 / 18.0)))
        per = max(40, min(150, int(round(float(target) / n))))
        return n, per
    target_sec = float(m) * 60
    n = max(10, int(round(target_sec / 18.0)))
    chars = max(200, int((target_sec - 0.95 * max(0, n - 1)) * 5.2))
    per = max(40, min(150, int(round(float(chars) / n))))
    return n, per


def shorts_window(settings=None):
    """쇼츠 잘라 낼 구간 설정 — 전체 28~35초(카드 4초 포함)."""
    lo, hi = shorts_sec_range(settings)
    target = max(float(lo), min(float(hi), SHORTS_WINDOW_TARGET))
    body = max(10.0, target - SHORTS_CARD_SEC)
    return {"target": target, "body": body, "cardSec": SHORTS_CARD_SEC,
            "secMin": lo, "secMax": hi, "charsMin": shorts_chars_range(settings)[0],
            "charsMax": shorts_chars_range(settings)[1]}


def shorts_sec_for(chars, settings=None):
    """쇼츠 대본 글자 수 → 예상 길이(초). 28~35초 범위에 드는지 볼 때 쓴다."""
    try:
        n = float(chars or 0)
    except Exception:
        n = 0.0
    return round(n / SHORTS_CHARS_PER_SEC, 1)


# ------------------------------------------------------------------ 일괄 비축 스케줄
def _schedule_slots(count, start_date, interval_days, hour, now=None, tz=KST):
    from . import auto as auto_mod
    return auto_mod.schedule_slots(count, start_date, interval_days, hour, 0, tz=tz, now=now)


def plan_slots(main_count, shorts_count=None, start_date=None, hour=10, now=None,
               settings=None, tz=KST):
    """일괄 비축 기본 스케줄 — 본편은 2일 간격 · 쇼츠는 1일 간격(하루 1편).

    반환: {mains[], shorts[], mainIntervalDays, shortsIntervalDays, upload:false, ...}
    · upload 는 언제나 설정값(기본 False) — 이 스케줄이 업로드를 켜지 않는다.
    """
    p = normalize(settings)
    try:
        n = max(1, int(main_count or 1))
    except Exception:
        n = 1
    try:
        sn = max(1, int(shorts_count if shorts_count is not None else n))
    except Exception:
        sn = n
    mains = _schedule_slots(n, start_date, p["mainEveryDays"], hour, now=now, tz=tz)
    shorts = _schedule_slots(sn, start_date, p["shortsEveryDays"], hour, now=now, tz=tz)
    return {"mains": mains, "shorts": shorts,
            "mainIntervalDays": p["mainEveryDays"],
            "shortsIntervalDays": p["shortsEveryDays"],
            "mainIntervalLabel": {1: "매일", 2: "2일마다", 3: "3일마다"}.get(
                p["mainEveryDays"], "%d일마다" % p["mainEveryDays"]),
            "shortsIntervalLabel": {1: "매일", 2: "2일마다", 3: "3일마다"}.get(
                p["shortsEveryDays"], "%d일마다" % p["shortsEveryDays"]),
            "upload": p["upload"], "enabled": p["enabled"],
            "perWeek": MAIN_PER_WEEK,
            "label": "알고보면 비축 페이스 — 본편 %s · 쇼츠 %s"
                     % ("이틀에 1편" if p["mainEveryDays"] == 2 else "%d일마다" % p["mainEveryDays"],
                        "하루 1편" if p["shortsEveryDays"] == 1 else "%d일마다" % p["shortsEveryDays"])}
