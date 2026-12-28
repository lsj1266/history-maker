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

# v2.3.39 — 본편 기본을 8분 30초(중간광고 · 미드롤)로 올리고, 기존 5~6분은 선택 옵션으로 남긴다.
#   · 8~9분 프로필: 4,400~5,000자 (목표 4,600자) · 목표 510초 · 8분(480초) 이상이면 중간광고 가능
#   · 자수→초 환산은 Typecast 용식 실측 기준(초당 약 9자 · 2편 2,389자 → 5:11 @ tempo 0.9 → tempo 1 환산)
#   · 기존 5~6분 프로필(2,000~2,400자)의 기본 상수는 그대로 둔다 (v2.3.32 계약 유지)
MAIN_MINUTES_MIN = 5
MAIN_MINUTES_MAX = 7
MAIN_CHARS_MIN = 2000
MAIN_CHARS_MAX = 2400
MAIN_CHARS_TARGET = 2200
MAIN_EVERY_DAYS = 2            # 이틀에 1편
MAIN_PER_WEEK = "3~4편"

# ---------------------------------------------------------------- v2.3.39 미드롤(8~9분) 본편
MIDROLL_MINUTES = 9            # UI '8~9분 (중간광고 추천 · 기본)' 버튼의 minutes 값 (8·8.5 도 같은 프로필)
MIDROLL_TARGET_SEC = 510       # 8분 30초
MIDROLL_MIN_SEC = 480          # 유튜브 중간광고 기준 8분
MIDROLL_CHARS_MIN = 4400
MIDROLL_CHARS_MAX = 5000
MIDROLL_CHARS_TARGET = 4600
MIDROLL_CHARS_PER_SEC = 9.0    # Typecast 용식 실측 환산 (초당 약 9자)
MIDROLL_READY = True
MIDROLL_SCENE_SEC = 18.0       # 건강창고 도표 장면 호흡
MIDROLL_PROFILE_LABEL = "8~9분 (중간광고 추천 · 기본)"
LEGACY_PROFILE_LABEL = "5~6분 (선택)"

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
        "main": "본편 8~9분(중간광고) %s자 · 5~6분 %s자 선택 · %s에 1편 (주 %s)"
                % (format(MIDROLL_CHARS_TARGET, ","), format(MAIN_CHARS_TARGET, ","),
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


# ================================================================ v2.3.60 — 알고보면 TV(curiosity) 5~6분 기본
# 성재님 2026-12-27 `"같은사진만반복돼"` (엘리베이터 1호 11:00 · 217컷 = AI 설명 그림 28장 + 핵심 문구 카드 189컷):
#   AI 설명 그림 28장을 11분에 늘어뜨려 ~23.5초마다 1장 → 같은 그림·같은 카드만 도는 것처럼 보였다.
#   → 일상·도시 원리(curiosity) 기본을 5~6분(300~360초 · 24~28장면 · 약 2,400자)으로 묶어
#      AI 설명 그림 28장이 장면마다 1:1(장면 약 12~13초 · 그림 간격 약 12초)로 들어가게 한다.
#   · 실측: Typecast 용식 4,721자→653초(10:53) · 4,904자→660초(11:00) = 초당 약 7.3자
#   · 330초 × 7.3자 = 약 2,409자 → 목표 2,400자 (300초=2,190자 ~ 360초=2,628자)
CURIOSITY_MINUTES = 5              # 화면 5분 버튼 값 · 5~6분 프로필
CURIOSITY_TARGET_SEC = 330         # 5분 30초 (허용 300~360초)
CURIOSITY_MIN_SEC = 300
CURIOSITY_MAX_SEC = 360
CURIOSITY_SCENES_MIN = 24
CURIOSITY_SCENES_TARGET = 26
CURIOSITY_SCENES_MAX = 28
CURIOSITY_CHARS_PER_SEC = 7.3      # Typecast 용식 실측 (초당 약 7.3자)
CURIOSITY_CHARS_TARGET = 2400      # 330초 × 7.3자/초 ≈ 2,409자
CURIOSITY_CHARS_MIN = 2200         # 300초 × 7.3 ≈ 2,190자
CURIOSITY_CHARS_MAX = 2630         # 360초 × 7.3 ≈ 2,628자
CURIOSITY_SCENE_SEC = 12.7         # 330초 ÷ 26장면
CURIOSITY_PROFILE_LABEL = "5~6분 (일상·도시 원리 기본 · AI 그림 28장 1:1)"

# ================================================================ v2.3.65 — curiosity 2~3분 고밀도 프로필(선택)
# 성재님 2026-12-28 — `"벤치마킹영상처럼"` · 28장 AI 3D 그림이 말하는 문장 거의 다 덮게 — 그림 간격 ~6초.
#   · 기본(5~6분)은 그대로 두고, 설정 curiosityDense=true(또는 원격 명령 curiosityDense: true) 일 때만.
#   · 165초(2분 45초) × 7.3자/초 ≈ 1,200자 · 장면 14개 · AI 그림 28장 → ~5.9초마다 다른 3D 그림.
CURIOSITY_DENSE_SETTING = "curiosityDense"
CURIOSITY_DENSE_TARGET_SEC = 165
CURIOSITY_DENSE_MIN_SEC = 120
CURIOSITY_DENSE_MAX_SEC = 195
CURIOSITY_DENSE_SCENES = 14
CURIOSITY_DENSE_SCENES_MIN = 12
CURIOSITY_DENSE_SCENES_MAX = 16
CURIOSITY_DENSE_CHARS_TARGET = 1200
CURIOSITY_DENSE_CHARS_MIN = 950
CURIOSITY_DENSE_CHARS_MAX = 1420
CURIOSITY_DENSE_SCENE_SEC = 11.8
CURIOSITY_DENSE_PROFILE_LABEL = "2~3분 고밀도 (일상·도시 원리 · AI 그림 28장이 ~6초마다)"


def curiosity_dense(settings=None):
    """curiosity 2~3분 고밀도 프로필인가 — 설정 curiosityDense(기본 꺼짐)."""
    if not isinstance(settings, dict):
        return False
    v = settings.get(CURIOSITY_DENSE_SETTING)
    if v is None:
        v = settings.get("curiosityTarget") in (2, 2.5, 3, "2", "2.5", "3", "2~3분", "2-3분")
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "off", "no", "n")
    return bool(v)


def curiosity_dense_spec():
    """v2.3.65 — 알고보면 TV 2~3분 고밀도 프로필 한 묶음."""
    return {"minutes": 3, "profile": "2~3분", "label": CURIOSITY_DENSE_PROFILE_LABEL,
            "dense": True, "targetSec": CURIOSITY_DENSE_TARGET_SEC,
            "minSec": CURIOSITY_DENSE_MIN_SEC, "maxSec": CURIOSITY_DENSE_MAX_SEC,
            "scenes": CURIOSITY_DENSE_SCENES, "scenesMin": CURIOSITY_DENSE_SCENES_MIN,
            "scenesMax": CURIOSITY_DENSE_SCENES_MAX,
            "chars": CURIOSITY_DENSE_CHARS_TARGET, "charsMin": CURIOSITY_DENSE_CHARS_MIN,
            "charsMax": CURIOSITY_DENSE_CHARS_MAX, "charsPerSec": CURIOSITY_CHARS_PER_SEC,
            "sceneSec": CURIOSITY_DENSE_SCENE_SEC}


def curiosity_spec(settings=None):
    """v2.3.60 — 알고보면 TV(일상·도시 원리) 5~6분 프로필 한 묶음.

    v2.3.65 — settings 에 curiosityDense 가 켜져 있으면 2~3분 고밀도 프로필을 돌려준다.
    """
    if curiosity_dense(settings):
        return curiosity_dense_spec()
    return {"minutes": CURIOSITY_MINUTES, "profile": "5~6분", "label": CURIOSITY_PROFILE_LABEL,
            "dense": False, "targetSec": CURIOSITY_TARGET_SEC, "minSec": CURIOSITY_MIN_SEC,
            "maxSec": CURIOSITY_MAX_SEC, "scenes": CURIOSITY_SCENES_TARGET,
            "scenesMin": CURIOSITY_SCENES_MIN, "scenesMax": CURIOSITY_SCENES_MAX,
            "chars": CURIOSITY_CHARS_TARGET, "charsMin": CURIOSITY_CHARS_MIN,
            "charsMax": CURIOSITY_CHARS_MAX, "charsPerSec": CURIOSITY_CHARS_PER_SEC,
            "sceneSec": CURIOSITY_SCENE_SEC}


def curiosity_budget(minutes=None, settings=None):
    """v2.3.60 — 일상·도시 원리 5~6분 예산 → (장면 수 26, 장면당 글자 수 92).

    장면 26개 × 92자 = 2,392자 → Typecast 용식(초당 7.3자) 약 328초 = 5분 28초.
    장면 26개 ≈ AI 설명 그림 28장 → 장면마다 1장(1:1) · 그림 간격 약 12초.
    v2.3.65 — curiosityDense(2~3분 고밀도)면 14장면 × 86자 = 1,204자(약 165초) → 28장이 ~5.9초마다.
    """
    if curiosity_dense(settings):
        n = int(CURIOSITY_DENSE_SCENES)
        per = max(40, min(160, int(round(float(CURIOSITY_DENSE_CHARS_TARGET) / n))))
        return n, per
    n = int(CURIOSITY_SCENES_TARGET)
    per = max(40, min(160, int(round(float(CURIOSITY_CHARS_TARGET) / n))))
    return n, per


def curiosity_seconds(chars):
    """v2.3.60 — 대본 글자수 → 예상 낭독 길이(초) · Typecast 용식 실측 초당 7.3자."""
    try:
        c = float(chars or 0)
    except Exception:
        c = 0.0
    return round(c / float(CURIOSITY_CHARS_PER_SEC), 1)


def is_midroll_minutes(minutes):
    """v2.3.39 — minutes 가 8~9분(중간광고) 본편 프로필인가 (8 · 8.5 · 9)."""
    try:
        m = float(minutes or 0)
    except Exception:
        return False
    return 8.0 <= m < 10.0


def midroll_spec():
    """v2.3.39 — 8~9분 본편 프로필 한 묶음 (target 510초 · midrollReady)."""
    return {"minutes": 8.5, "profile": "8~9분", "label": MIDROLL_PROFILE_LABEL,
            "targetSec": MIDROLL_TARGET_SEC, "minSec": MIDROLL_MIN_SEC,
            "chars": MIDROLL_CHARS_TARGET, "charsMin": MIDROLL_CHARS_MIN,
            "charsMax": MIDROLL_CHARS_MAX, "charsPerSec": MIDROLL_CHARS_PER_SEC,
            "midrollReady": bool(MIDROLL_READY), "midrollMinutes": MIDROLL_MINUTES}


def legacy_spec():
    """v2.3.32 — 기존 5~6분 본편 프로필 (선택 옵션으로 유지)."""
    return {"minutes": 5, "profile": "5~6분", "label": LEGACY_PROFILE_LABEL,
            "chars": MAIN_CHARS_TARGET, "charsMin": MAIN_CHARS_MIN,
            "charsMax": MAIN_CHARS_MAX, "midrollReady": False, "midrollMinutes": 5}


def midroll_seconds(chars):
    """v2.3.39 — 본편 대본 글자수 → 예상 낭독 길이(초) · Typecast 용식 기준(초당 9자)."""
    try:
        c = float(chars or 0)
    except Exception:
        c = 0.0
    return round(c / float(MIDROLL_CHARS_PER_SEC), 1)


def midroll_ready(chars):
    """v2.3.39 — 8분(480초) 이상인가 = 유튜브 중간광고(미드롤)를 붙일 수 있는가."""
    return midroll_seconds(chars) >= float(MIDROLL_MIN_SEC)


def midroll_chars_for_sec(sec):
    """초 → 글자수 (480초면 4,320자)."""
    try:
        s = float(sec or 0)
    except Exception:
        s = 0.0
    return int(round(s * float(MIDROLL_CHARS_PER_SEC)))


def midroll_budget():
    """v2.3.39 — 8~9분 본편 장면 수·장면당 글자 수 (28장면 × 약 164자 = 4,592자)."""
    n = max(10, int(round(MIDROLL_TARGET_SEC / float(MIDROLL_SCENE_SEC))))
    per = max(40, min(260, int(round(float(MIDROLL_CHARS_TARGET) / n))))
    return n, per


def health_main_budget(minutes=5, settings=None):
    """건강창고 본편 분량 — 5분(기본)이면 2,000~2,400자(5~7분) 풀 대본.

    장면 호흡은 기존 그대로(18초 → 5분이면 17장면 · v2.3.29 시험 고정값)이고,
    장면 글자 수를 올려 2,200자를 채운다(17장면 × 129자 = 2,193자 → 약 7분).
    15·30분을 고르면 기존 호흡(18초 · 5.2자/초) 그대로. 반환: (장면 수, 장면당 글자 수)
    v2.3.39 — 8~9분(중간광고) 프로필이면 28장면 × 약 164자 = 약 4,600자.
    """
    try:
        m = int(minutes or 5)
    except Exception:
        m = 5
    if is_midroll_minutes(minutes):
        return midroll_budget()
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
