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


# ================================================================== v2.3.57 — 채널별 포맷 자동 고정
# 성재님 2026-12-27 — `"그래 자동으로 포맷쓰는거지"` · `"전부 기능에넣어"`
#   · 알고보면 TV(algobomyeon) → curiosity (일상·도시 원리, health preset curiosity)
#   · 머니체크 TV(moneycheck) → moneycheck (생활 금융, health preset squat)
# 수동 제작이든 자동 배치든, 채널이 정해지면 저장된 전역 preset 이 무엇이든 자기 포맷으로 못 박는다.
CHANNEL_FORMATS = (
    (("algobomyeon", "algobomyeon_tv", "ucdzu0almnmf4vlor70bcafa"),
     ("알고보면tv", "알고보면"), ("@algobomyeon_tv", "algobomyeon"), CURIOSITY, "curiosity"),
    (("moneycheck", "money_check"),
     ("머니체크tv", "머니체크"), ("@moneycheck_tv",), MONEYCHECK, "squat"),
)
FORMAT_PRESET = {CURIOSITY: "curiosity", MONEYCHECK: "squat", HEALTH: "squat"}


def channel_format(channel_id="", channel_name="", handle="", youtube_channel_id=""):
    """채널 → 고정 포맷(curiosity | moneycheck | ""). 채널 이름·핸들·id 어느 쪽으로도 찾는다."""
    cid = str(channel_id or "").strip().lower()
    cn = str(channel_name or "").strip().lower().replace(" ", "")
    hd = str(handle or "").strip().lower()
    yid = str(youtube_channel_id or "").strip().lower()
    for ids, names, handles, fmt, _preset in CHANNEL_FORMATS:
        if cid and cid in ids:
            return fmt
        if yid and yid in ids:
            return fmt
        if hd and hd in handles:
            return fmt
        if cn and any(n in cn for n in names):
            return fmt
    return ""


def lock_for_channel(channel=None, mode="health"):
    """채널 프로필 → {locked, format, preset, label, mode} — 채널이 있으면 포맷을 자동 고정."""
    m = str(mode or "health").strip().lower() or "health"
    prof = channel if isinstance(channel, dict) else {}
    fmt = channel_format(prof.get("id"), prof.get("name"), prof.get("handle"),
                         prof.get("youtube_channel_id"))
    if not fmt:
        fmt = channel_format(str(channel or ""))
    if not fmt or m != "health":
        return {"locked": False, "format": "", "preset": "", "label": "", "mode": m}
    return {"locked": True, "format": fmt, "preset": FORMAT_PRESET.get(fmt, ""),
            "label": LABELS.get(fmt, fmt), "mode": m}


def lock_preset(channel=None, mode="health", preset=""):
    """수동·자동 제작 모두 채널 고정 포맷의 프리셋으로 강제 → (preset, lock)."""
    lk = lock_for_channel(channel, mode)
    if not lk["locked"]:
        return str(preset or ""), lk
    return lk["preset"], lk


def detect(mode="", preset="", axis="", channel_id="", channel_name="", title="", handle=""):
    """이번 작업의 포맷 — curiosity | moneycheck | health | ""(해당 없음)."""
    m = str(mode or "").strip().lower()
    if m != "health":
        return ""
    # v2.3.57 — 채널 고정 포맷이 최우선 (전역 저장 preset 이 넘어와도 섞이지 않게)
    _cf = channel_format(channel_id, channel_name, handle)
    if _cf:
        return _cf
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
                                  "피부양자", "퇴직금", "실업급여", "병원비", "진료비", "외래진료",
                                  "본인부담", "의료비", "약값", "건강검진")):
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


# ================================================================== v2.3.57 — ⑬ 고단가 RPM 키워드 우선 점수제
# 머니체크 TV(지원금·절세·연금·건강보험)에서 광고 단가(RPM) 높은 낱말에 가점·우선순위.
RPM_KEYWORDS = (
    ("국민연금", 12), ("기초연금", 11), ("주택연금", 11), ("연금저축", 10), ("연금", 10),
    ("건보료", 12), ("건강보험", 10), ("피부양자", 11), ("보험료", 9), ("보험", 7),
    ("절세", 11), ("종합소득세", 10), ("연말정산", 10), ("양도세", 10), ("상속세", 10),
    ("재산세", 9), ("세금", 8), ("환급", 9), ("감면", 8),
    ("지원금", 10), ("수당", 9), ("실업급여", 9), ("퇴직금", 9), ("퇴직연금", 9),
    ("대출", 9), ("금리", 8), ("신용점수", 8), ("청약", 8), ("예금", 6), ("적금", 6),
    ("공과금", 6), ("전기요금", 6), ("가스요금", 6), ("통신비", 6), ("관리비", 6),
    ("카드", 4), ("복지", 6),
)


def rpm_report(text=""):
    """고단가 RPM 키워드 점수 → {score, hits, tier}."""
    t = str(text or "")
    hits, used, score = [], set(), 0
    for w, pts in RPM_KEYWORDS:
        if w and w in t and w not in used:
            # 긴 낱말이 이미 잡힌 부분과 겹치면 한 번만 센다 (예: 국민연금 + 연금)
            if any(w in u and w != u for u in used):
                continue
            used.add(w)
            hits.append({"word": w, "points": int(pts)})
            score += int(pts)
    tier = "high" if score >= 16 else ("mid" if score >= 8 else "low")
    return {"score": int(score), "hits": hits, "tier": tier}


def rpm_score(text=""):
    return rpm_report(text)["score"]


def rpm_rank(topics, limit=None):
    """주제 목록(문자열 또는 dict)을 고단가 RPM 점수 순으로 안정 정렬한다."""
    rows = list(topics or [])
    if not rows:
        return []

    def _txt(it):
        if isinstance(it, dict):
            return str(it.get("title") or "") + " " + str(it.get("hook") or "")
        return str(it or "")

    ranked = sorted(enumerate(rows), key=lambda p: (-rpm_score(_txt(p[1])), p[0]))
    out = [r for _i, r in ranked]
    return out if limit is None else out[:int(limit)]
