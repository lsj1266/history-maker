# -*- coding: utf-8 -*-
"""v2.3.56 — 🧩 포맷 완전 분리: curiosity(일상·도시 원리) / moneycheck(머니체크 TV) / health(옛 건강).

성재님 2026-12-27 — `"포맷때문에 그런거면 포맷을 여러개맞춰서놔"`.
  · `curiosity`     = 알고보면 TV · 일상·도시 원리 (mode=health · storyPreset=curiosity)
  · `moneycheck`    = 머니체크 TV · 지원금·절세·연금 (mode=health · 축 money 또는 머니체크 채널)
  · `health`        = 옛 건강·운동 (mode=health 기본)
  · 그 밖의 모드(역사·스토리·수면 등)는 ""(해당 없음).

`health.py` 의 옛 건강 폴백(침대·기상·운동 검색어 / GENERIC_INFO_PHOTO_QUERIES: 야채·영양제·약·
병원·의사 등)이 curiosity·moneycheck 로 새지 않도록 **포맷별 검색어 풀을 여기서 따로 둔다**.
이 모듈은 순수 문자열만 둔다(네트워크·서버 없음).
"""
import re

CURIOSITY = "curiosity"
MONEYCHECK = "moneycheck"
HEALTH = "health"

LABELS = {CURIOSITY: "일상·도시 원리", MONEYCHECK: "머니체크(지원금·절세·연금)", HEALTH: "건강·운동"}


def detect(mode="", preset="", axis="", channel_id="", channel_name="", title=""):
    """이번 작업의 포맷 — curiosity | moneycheck | health | ""(해당 없음)."""
    m = str(mode or "").strip().lower()
    if m != "health":
        return ""
    p = str(preset or "").strip().lower()
    if p in ("curiosity", "urban", "city") or "일상·도시" in str(preset or "") \
            or "건축사전" in str(preset or ""):
        return CURIOSITY
    cid = str(channel_id or "").strip().lower()
    cn = str(channel_name or "")
    if "moneycheck" in cid or "머니체크" in cn:
        return MONEYCHECK
    ax = str(axis or "").strip().lower()
    if ax == "money":
        return MONEYCHECK
    t = str(title or "")
    if t and any(w in t for w in ("연금", "절세", "세금", "지원금", "건강보험", "건보료", "수당",
                                  "환급", "공과금", "전기요금", "가스요금", "통신비", "연말정산",
                                  "피부양자", "퇴직금", "실업급여")):
        return MONEYCHECK
    return HEALTH


def is_curiosity(fmt):
    return str(fmt or "") == CURIOSITY


def is_moneycheck(fmt):
    return str(fmt or "") == MONEYCHECK


def is_health(fmt):
    return str(fmt or "") == HEALTH


# ------------------------------------------------------------------ 머니체크 전용 검색어
# 머니체크 TV(지원금·절세·연금·건강보험료)의 폴백 사진·영상 검색어.
# health 의 GENERIC_INFO_PHOTO_QUERIES(야채·영양제·약·병원·의사)를 절대 쓰지 않는다.
MONEY_PHOTO_POOL = (
    "pension document paperwork", "tax form calculator", "health insurance bill",
    "government office desk", "calculator finance paperwork", "retirement planning document",
    "bankbook bank account", "subsidy application form", "utility bill payment",
    "receipt paperwork desk", "pension office counter", "bank office counter",
    "savings jar coins", "paperwork documents desk", "apartment contract document",
    "household budget notebook", "credit card bill statement", "korean government office",
)
MONEY_GENERIC_PHOTO_QUERIES = MONEY_PHOTO_POOL
MONEY_VIDEO_POOL = (
    "calculator working", "paperwork document signing", "government office counter",
    "bank counter service", "cash counting machine", "utility bill payment",
    "pension office consultation", "tax document review", "writing receipt desk",
)

# 대사·제목의 금융·복지 낱말 → 머니체크 전용 영어 검색어
MONEY_KO_EN = (
    ("국민연금", ("national pension document", "pension office")),
    ("기초연금", ("basic pension document", "pension office")),
    ("주택연금", ("pension document", "house contract document")),
    ("연금저축", ("pension savings passbook", "pension document")),
    ("연금", ("pension retirement document", "pension paperwork")),
    ("건강보험", ("health insurance document", "insurance paperwork")),
    ("건보료", ("health insurance bill", "insurance paperwork")),
    ("보험료", ("insurance bill", "insurance paperwork")),
    ("피부양자", ("family registration document", "insurance form")),
    ("연말정산", ("tax return form", "tax documents calculator")),
    ("종합소득세", ("tax return form", "tax documents")),
    ("재산세", ("property tax bill", "tax document")),
    ("세금", ("tax document calculator", "tax bill")),
    ("절세", ("tax saving calculator", "tax document")),
    ("지원금", ("government subsidy document", "subsidy application form")),
    ("수당", ("subsidy application form", "government office desk")),
    ("환급", ("tax refund document", "tax refund")),
    ("공과금", ("utility bill payment", "utility bill")),
    ("전기요금", ("electricity bill", "electric bill")),
    ("가스요금", ("gas bill", "utility bill")),
    ("통신비", ("phone bill", "phone bill payment")),
    ("관리비", ("apartment maintenance bill", "utility bill")),
    ("대출", ("loan document", "loan contract")),
    ("예금", ("bank account money", "bankbook")),
    ("적금", ("savings bankbook", "bankbook")),
    ("퇴직금", ("retirement settlement document", "pension document")),
    ("퇴직", ("retirement document", "pension document")),
    ("실업급여", ("employment office", "unemployment document")),
    ("복지", ("welfare office desk", "government office desk")),
    ("감면", ("tax reduction document", "tax document")),
    ("소득", ("income tax form", "tax document")),
    ("청약", ("housing subscription document", "apartment contract document")),
    ("통장", ("bankbook bank account", "bankbook")),
    ("영수증", ("receipt paper", "receipt")),
    ("카드", ("credit card", "card payment")),
    ("지갑", ("wallet money", "wallet")),
    ("절약", ("saving jar coins", "budget notebook")),
    ("신청", ("application form", "government office desk")),
    ("서류", ("paperwork documents", "application form")),
    ("병원비", ("hospital receipt bill", "medical bill")),
    ("의료비", ("medical expense receipt", "medical bill")),
)


def _ko_has(text, key):
    t = str(text or "")
    k = str(key or "")
    if not k:
        return False
    if len(k) == 1:
        return bool(re.search(r"(?<![가-힣])" + re.escape(k), t))
    return k in t


def money_topic_queries(text, limit=3):
    """대사·제목의 금융·복지 낱말 → 머니체크 전용 영어 검색어."""
    t = str(text or "")
    out = []
    for ko, ens in MONEY_KO_EN:
        if not _ko_has(t, ko):
            continue
        for e in ens:
            if e and e not in out:
                out.append(e)
        if len(out) >= int(limit):
            break
    return out[:max(1, int(limit))]


def money_queries_for_cut(text, base=None, limit=None):
    """머니체크 컷 하나의 검색어 후보 — 대사 금융어 → 슬라이드 검색어 → 머니체크 풀."""
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out:
            out.append(q)

    for q in money_topic_queries(text, limit=3):
        add(q)
    for q in (base or []):
        add(q)
    for q in MONEY_PHOTO_POOL:
        add(q)
    return out if limit is None else out[:int(limit)]


def money_video_queries_for_cut(text, base=None, motion=False):
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out:
            out.append(q)

    for q in money_topic_queries(text, limit=3):
        add(q)
    for q in (base or []):
        add(q)
    for q in MONEY_VIDEO_POOL:
        add(q)
    return out


def is_health_only_query(query):
    """health(옛 건강) 전용 낱말이 들었는지 — curiosity·moneycheck 검색어에서 차단하는 표지."""
    q = str(query or "").lower()
    toks = set(re.findall(r"[a-z0-9가-힣]+", q))
    bad = ("senior", "elderly", "vitamin", "supplement", "pills", "medicine", "doctor",
           "patient", "blood pressure", "squat", "workout", "gym", "exercise", "stretching",
           "yoga", "walking", "bedroom", "wake up", "bed", "sleeping", "neck", "knee",
           "영양제", "비타민", "약", "병원", "의사", "운동", "헬스", "침대", "기상")
    for w in bad:
        if (" " in w or "-" in w):
            if w in q:
                return True
        elif w in toks:
            return True
    return False
