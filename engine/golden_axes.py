# -*- coding: utf-8 -*-
"""v2.3.32 — 🏆 황금 3축 주제 자동 로테이션 (비용 최저 · 고RPM) 기본값.

성재님 2026-12-22 확정 ("이방향으로 가자. 히스토리에 기늣저장"):
 · 1축 중장년 건강·몸 신호            — 50%
 · 2축 연금·절약·생활비·지원금 팁       — 30%
 · 3축 집 관리·가전·생활 반전 상식      — 20%

설정.json 의 `topicAxes` 에 {enabled, ratios{health:50, money:30, home:20}} 로 저장하고,
주제 큐를 만들 때 이 비율을 '부드러운 가중 라운드로빈'으로 돌려 배정한다.
(10편이면 5/3/2, 20편이면 10/6/4 가 정확히 나온다 — 한 축이 몰리지 않게 번갈아 간다.)
"""
import json
import os
import re
import time
from math import gcd

DEFAULT_RATIOS = {"health": 50, "money": 30, "home": 20}
# v2.3.36 — 생활상식 20% 축 안에서 기존 생활/집관리 주제와 원리·공학(how_it_works)을 50:50 로테이션
DEFAULT_HOW_IT_WORKS = {"enabled": True, "share": 50}
_HOME_FORMATS = ("home", "how_it_works")

AXES = (
    {"key": "health", "label": "중장년 건강·몸 신호", "ratio": 50, "emoji": "🩺",
     "desc": "40~70대가 놓치기 쉬운 몸의 신호 — 밤 다리 쥐, 손발 저림, 어깨·무릎, 혈당·혈압, 수면, 단백질",
     "hints": ("밤마다 다리 쥐가 나는 의외의 이유",
               "손발이 저릴 때 놓치기 쉬운 몸 신호",
               "아침에 어깨가 굳는 이유와 3분 풀기",
               "물만 마셔도 붓는 사람이 놓치는 것",
               "걸을 때 무릎이 뻐근한 진짜 원인",
               # v2.3.41 — 헬마드 공식 확장 주제 풀 (중복 없이 오래 순환)
               "아침에 벌떡 일어나면 어지러운 이유",
               "하루 10분 걷기의 4주·3개월 변화",
               "종아리 근육이 제2의 심장이라 불리는 원리",
               "식후 10분 걷기가 혈당에 하는 일",
               "밀크·단백질, 60대 근육에 필요한 양",
               "잘 때 다리가 저려 깨는 사람이 확인할 것",
               "의자에 앉아 하는 하체 운동 3단계")},
    {"key": "money", "label": "연금·절약·생활비·지원금 팁", "ratio": 30, "emoji": "💰",
     "desc": "기초연금·국민연금·건강보험료·통신비·전기요금·연말정산 — 매달 새는 돈을 막는 실전 팁",
     "hints": ("기초연금 받는 조건, 놓치면 손해 보는 것",
               "전기요금 누진제에서 숨은 절약법",
               "통신비 매달 2만 원 줄이는 방법",
               "건강보험료 피부양자 등록 조건",
               "국민연금 수령 시기, 언제 받는 게 유리한가",
               # v2.3.41 — 헬마드 공식 확장 주제 풀 (수치 출처·연도 기준 안내 필수)
               "50~60대가 몰라서 매달 손해 보는 연금·생활비 실수 5가지",
               "국민연금 조기수령·연기수령, 한 달에 얼마가 달라지나",
               "건강보험료 피부양자에서 빠지는 기준 3가지",
               "기초연금 소득인정액, 부부 감액 계산해 보기",
               "전기요금 절약, 대기전력부터 끊는 법",
               "연말정산 놓치기 쉬운 공제항목 5가지",
               "통신비·구독료 매달 새는 돈 점검 체크표",
               "상속·증여 공제 한도, 숫자로 먼저 보기")},
    {"key": "home", "label": "집 관리·가전·생활 반전 상식", "ratio": 20, "emoji": "🏠",
     "desc": "보일러·에어컨·세탁기·냉장고·곰팡이·누수 — 살면서 다 아는 줄 알았는데 반대인 집 관리 상식",
     "hints": ("제습기를 이렇게 틀면 곰팡이가 그대로 남는다",
               "보일러 외출 모드, 실제로 절약이 될까",
               "세탁기 고무패킹을 안 닦으면 생기는 일",
               "에어컨 걷어내기 전에 꼭 해야 하는 것",
               "겨울 창문 결로, 닦지 말고 막아야 하는 이유",
               # v2.3.41 — 헬마드 공식 확장 주제 풀
               "냉장고 문을 자주 여는 것보다 한 번에 꺼내는 게 나은 이유",
               "전기장판과 온수매트, 전기요금 차이",
               "환풍기 필터 청소 주기와 습기 원리",
               "분리수거 안 하면 생기는 생활비 차이",
               "정수기·가습기 곰팡이를 막는 건조 원리",
               "현관 결로·곰팡이, 한 번에 막는 법",
               "에어컨 필터 한 달 방치의 숫자")},
)
AXIS_KEYS = tuple(a["key"] for a in AXES)
AXIS_BY_KEY = {a["key"]: a for a in AXES}


def default_axes():
    return {"enabled": True, "ratios": dict(DEFAULT_RATIOS),
            "howItWorks": dict(DEFAULT_HOW_IT_WORKS)}


def _int(v, default):
    try:
        return max(0, int(v))
    except Exception:
        return int(default)


def normalize(settings=None):
    """설정['topicAxes'] → {enabled, ratios}. 없으면 황금 3축 기본값 50/30/20."""
    s = settings if isinstance(settings, dict) else {}
    raw = s.get("topicAxes") if isinstance(s.get("topicAxes"), dict) else {}
    out = default_axes()
    if raw.get("enabled") is not None:
        out["enabled"] = bool(raw.get("enabled"))
    rr = raw.get("ratios") if isinstance(raw.get("ratios"), dict) else {}
    ratios = {}
    for k in AXIS_KEYS:
        ratios[k] = _int(rr.get(k), DEFAULT_RATIOS[k])
    # 모두 0이면 기본값으로 되돌린다
    if sum(ratios.values()) <= 0:
        ratios = dict(DEFAULT_RATIOS)
    out["ratios"] = ratios
    # v2.3.36 — 원리·공학 쇼츠 템플릿 토글·비율(생활상식 축 안 0~100%)
    hiw = raw.get("howItWorks") if isinstance(raw.get("howItWorks"), dict) else {}
    share = _int(hiw.get("share"), DEFAULT_HOW_IT_WORKS["share"])
    out["howItWorks"] = {"enabled": bool(hiw.get("enabled", DEFAULT_HOW_IT_WORKS["enabled"])),
                         "share": max(0, min(100, share))}
    return out


def ratio_line(settings=None):
    """화면·로그용 한 줄 — 비율(50/30/20)이 그대로 보이게."""
    p = normalize(settings)
    total = float(sum(p["ratios"].values())) or 100.0
    parts = []
    for a in AXES:
        r = p["ratios"][a["key"]]
        pct = int(round(r * 100.0 / total))
        parts.append("%s %d%%" % (a["label"], pct))
    line = " · ".join(parts)
    hiw = p["howItWorks"]
    if hiw["enabled"] and hiw["share"] > 0:
        line += " · 🛠 생활상식 축 안 원리·공학 %d%%" % hiw["share"]
    return line


def how_line(settings=None):
    """원리·공학 템플릿 한 줄 — 로그·화면용."""
    hiw = normalize(settings)["howItWorks"]
    if not hiw["enabled"]:
        return "원리·공학 「시도→실패→해결」 쇼츠 템플릿: 꺼짐"
    if hiw["share"] <= 0:
        return "원리·공학 「시도→실패→해결」 쇼츠 템플릿: 0% (생활 주제만)"
    return ("원리·공학 「시도→실패→해결」 쇼츠 템플릿: 생활상식 축 안 %d%% 로테이션 "
            "(기존 생활 주제와 %d:%d)" % (hiw["share"], 100 - hiw["share"], hiw["share"]))


def summary(settings=None):
    p = normalize(settings)
    total = float(sum(p["ratios"].values())) or 100.0
    out = {"enabled": p["enabled"], "ratios": dict(p["ratios"]),
           "howItWorks": dict(p["howItWorks"]), "howLine": how_line(settings),
           "axes": [{"key": a["key"], "label": a["label"], "emoji": a["emoji"],
                     "ratio": p["ratios"][a["key"]],
                     "percent": int(round(p["ratios"][a["key"]] * 100.0 / total)),
                     "desc": a["desc"]} for a in AXES],
           "line": ratio_line(settings), "defaults": dict(DEFAULT_RATIOS)}
    # v2.3.41 — 로테이션 큐 강화: 다음 편 추천 + 사이클 + 헬마드 공식 한 줄
    try:
        nxt = next_recommendation(settings)
        out["next"] = {"axis": nxt.get("axis"), "axisLabel": nxt.get("axisLabel"),
                       "emoji": nxt.get("axisEmoji"), "title": nxt.get("title"),
                       "position": nxt.get("position"), "cycle": nxt.get("cycle"),
                       "reason": nxt.get("reason"), "factCheck": nxt.get("factCheck") or {}}
        out["cycle"] = rotation_cycle(settings)
    except Exception:
        out["next"] = {}
    try:
        from . import helmand as _hm
        out["formulaLine"] = _hm.FORMULA_LINE
        out["formula"] = {"enabled": True, "line": _hm.FORMULA_LINE,
                          "pinnedHeader": _hm.PINNED_HEADER}
    except Exception:
        pass
    return out


def weighted_sequence(count, ratios=None, offset=0):
    """부드러운 가중 라운드로빈으로 축 키 count개를 만든다 (10편 → 5/3/2).

    offset 은 이어 돌리기(회차가 넘어가도 앞선 마지막 축 다음에서 시작).
    """
    try:
        n = max(0, int(count or 0))
    except Exception:
        n = 0
    r = dict(DEFAULT_RATIOS)
    if isinstance(ratios, dict):
        r = {k: _int(ratios.get(k), DEFAULT_RATIOS[k]) for k in AXIS_KEYS}
    total = float(sum(r.values())) or 100.0
    r = {k: r[k] * 100.0 / total for k in AXIS_KEYS}
    w = {k: 0.0 for k in AXIS_KEYS}
    seq = []
    for _ in range(n):
        for k in AXIS_KEYS:
            w[k] += r[k]
        # 가장 큰 가중치 — 같으면 비율이 큰 축(앞 순서)
        pick = max(AXIS_KEYS, key=lambda k: (round(w[k], 6), r[k], -AXIS_KEYS.index(k)))
        w[pick] -= 100.0
        seq.append(pick)
    try:
        off = int(offset or 0) % n if n else 0
    except Exception:
        off = 0
    return seq[off:] + seq[:off] if off else seq


def counts_for(count, ratios=None, offset=0):
    """비율별 배정 편수 — 시험·로그용."""
    seq = weighted_sequence(count, ratios, offset=offset)
    return {k: seq.count(k) for k in AXIS_KEYS}


def axis_for(index, ratios=None, offset=0):
    seq = weighted_sequence(index + 1, ratios, offset=offset)
    return seq[index] if seq else AXIS_KEYS[0]


def how_it_works_sequence(n, share=50, offset=0):
    """생활상식(집관리) 축 안에서 기존 생활 주제(home) ↔ 원리·공학(how_it_works) 로테이션.

    기본 share=50 이면 ['home', 'how_it_works', 'home', 'how_it_works', …] 로 번갈아 간다.
    share=0 이면 모두 home, share=100 이면 모두 how_it_works.

    v2.3.38 — offset 은 '지금까지 배정된 생활상식(home) 축 슬롯 수'(전역 위치)다.
    전역 수열(주기 100/gcd(share,100))에서 index=offset 위치부터 n개를 잘라 준다.
    그래서 n=1 인 5편 배치에서도 offset 이 0,1,2,3… 으로 늘면
    home → how_it_works → home → how_it_works … 로 정확히 교대한다.
    offset=0 이면 기존과 똑같다(호환 유지).
    """
    try:
        n = max(0, int(n or 0))
    except Exception:
        n = 0
    if n <= 0:
        return []
    sh = max(0, min(100, _int(share, DEFAULT_HOW_IT_WORKS["share"])))
    if sh <= 0:
        return ["home"] * n
    if sh >= 100:
        return ["how_it_works"] * n
    try:
        off = max(0, int(offset or 0))
    except Exception:
        off = 0
    weights = {"home": 100 - sh, "how_it_works": sh}
    period = 100 // gcd(sh, 100)          # 가중 라운드로빈 주기 (50%→2 · 25%→4 · 30%→10)
    off = off % period
    w = {k: 0.0 for k in _HOME_FORMATS}
    seq = []
    for _ in range(off + n):
        for k in _HOME_FORMATS:
            w[k] += weights[k]
        pick = max(_HOME_FORMATS,
                   key=lambda k: (round(w[k], 6), weights[k], -_HOME_FORMATS.index(k)))
        w[pick] -= 100.0
        seq.append(pick)
    return seq[off:off + n]


def how_it_works_counts(n, share=50):
    """생활상식 축 n편 중 원리·공학이 몇 편인지 — 시험·로그용."""
    seq = how_it_works_sequence(n, share)
    return {"home": seq.count("home"), "how_it_works": seq.count("how_it_works")}


# ---------------------------------------------------------------- v2.3.38 회차 교대 영속 카운터
AUTO_STATE_FILE = ".auto_state.json"      # 프로그램 폴더(util.BASE)에 두는 이 PC 전용 상태


def auto_state_path(base=None, channel=None):
    """로테이션 카운터 파일 경로 — 기본은 util.BASE(프로그램 폴더)의 .auto_state.json.

    v2.3.41 — channel 을 주면 채널 프로필의 state_file (예: .auto_state_moneycheck.json)로 분리한다.
    1호 알고보면 TV 는 기존 .auto_state.json 그대로다.
    """
    if base is None:
        try:
            from . import util as _util
            base = _util.BASE
        except Exception:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    fn = AUTO_STATE_FILE
    if channel:
        try:
            from . import channels as _ch
            from . import util as _util
            prof = _ch.resolve(_util.load_settings(), channel)
            fn = _ch.state_file_name(prof, AUTO_STATE_FILE) or AUTO_STATE_FILE
        except Exception:
            fn = AUTO_STATE_FILE
    return os.path.join(base, fn)


def _read_auto_state(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return {}
    if isinstance(data, dict):
        return data
    try:
        return {"homeOffset": int(data)}
    except Exception:
        return {}


def load_home_offset(path=None, base=None, channel=None):
    """지금까지 배정된 생활상식(home) 축 슬롯 누적 횟수 (없거나 깨졌으면 0)."""
    p = path or auto_state_path(base, channel=channel)
    return _int(_read_auto_state(p).get("homeOffset"), 0)


def _save_auto_state(data, path=None, base=None, channel=None):
    p = path or auto_state_path(base, channel=channel)
    data = dict(data or {})
    data["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(os.path.abspath(p)) or ".", exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:
        pass
    return p


def save_home_offset(value, path=None, base=None, channel=None):
    """누적 offset 저장 → 저장한 값. 상태 파일이 깨져 있어도 덮어쓰고, 실패는 조용히 넘긴다."""
    v = max(0, int(value or 0))
    p = path or auto_state_path(base, channel=channel)
    data = _read_auto_state(p)
    data["homeOffset"] = v
    _save_auto_state(data, path=p)
    return v


def advance_home_offset(home_slots, path=None, base=None, channel=None):
    """이번 회차에 배정한 생활상식(home) 슬롯 수만큼 누적 offset을 늘려 저장 → 새 offset."""
    add = max(0, int(home_slots or 0))
    cur = load_home_offset(path=path, base=base, channel=channel)
    return save_home_offset(cur + add, path=path, base=base, channel=channel)


# ---------------------------------------------------------------- v2.3.41 로테이션 큐 강화
def load_state(path=None, base=None, channel=None):
    """로테이션 상태 전체 ({homeOffset, axisCursor, usedTopics[]}) — 없으면 빈 dict."""
    p = path or auto_state_path(base, channel=channel)
    return _read_auto_state(p)


def load_axis_cursor(path=None, base=None, channel=None):
    """자동 로테이션 커서(지금까지 배정한 총 편수) — 없으면 0."""
    st = load_state(path=path, base=base, channel=channel)
    return _int(st.get("axisCursor"), 0)


def save_axis_cursor(value, path=None, base=None, channel=None):
    v = max(0, int(value or 0))
    p = path or auto_state_path(base, channel=channel)
    st = _read_auto_state(p)
    st["axisCursor"] = v
    _save_auto_state(st, path=p)
    return v


def advance_axis_cursor(count, path=None, base=None, channel=None):
    """이번 회차에 배정한 편수만큼 로테이션 커서를 늘려 저장 → 새 커서."""
    add = max(0, int(count or 0))
    cur = load_axis_cursor(path=path, base=base, channel=channel)
    return save_axis_cursor(cur + add, path=path, base=base, channel=channel)


def used_titles(path=None, base=None, channel=None, limit=400):
    """이 PC에서 이미 배정한 주제 제목 (중복 방지용 · .auto_state.json)."""
    st = load_state(path=path, base=base, channel=channel)
    rows = st.get("usedTopics")
    out = []
    for r in (rows or []):
        t = str((r or {}).get("title") if isinstance(r, dict) else r or "").strip()
        if t:
            out.append(t)
    return out[-int(limit or 400):]


def remember_used(items, path=None, base=None, channel=None, keep=300):
    """배정한 주제를 usedTopics 로 기록 (축·시각 포함 · 중복 없이 꼬리 유지)."""
    p = path or auto_state_path(base, channel=channel)
    st = _read_auto_state(p)
    rows = list(st.get("usedTopics") or [])
    have = {_norm_title((r or {}).get("title") if isinstance(r, dict) else r) for r in rows}
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    added = 0
    for it in (items or []):
        if isinstance(it, dict):
            title = str(it.get("title") or "").strip()
            axis = str(it.get("axis") or "")
            fmt = str(it.get("format") or "")
        else:
            title, axis, fmt = str(it or "").strip(), "", ""
        k = _norm_title(title)
        if not k or k in have:
            continue
        have.add(k)
        rows.append({"title": title, "axis": axis, "format": fmt, "at": now})
        added += 1
    st["usedTopics"] = rows[-int(keep or 300):]
    if added or "usedTopics" not in st:
        _save_auto_state(st, path=p)
    return st["usedTopics"]


def rotation_period(ratios=None):
    """황금 3축 가중 라운드로빈의 주기 (기본 50/30/20 → 10)."""
    r = dict(DEFAULT_RATIOS)
    if isinstance(ratios, dict):
        r = {k: _int(ratios.get(k), DEFAULT_RATIOS[k]) for k in AXIS_KEYS}
    vals = [v for v in r.values() if v > 0]
    if not vals:
        return 10
    g = 0
    for v in vals:
        g = gcd(g, int(v))
    return max(1, int(sum(vals) // max(1, g)))


def rotation_cycle(settings=None):
    """글로벌 축 순환 사이클 (기본 10칸: 5 health · 3 money · 2 home).

    편수 1편 자동 명령에서도 축이 골고루 돌도록 커서 % 주기 로 고른다.
    """
    p = normalize(settings)
    if not p["enabled"]:
        return [AXIS_KEYS[0]]
    period = rotation_period(p["ratios"])
    return weighted_sequence(period, p["ratios"], offset=0)


def next_axis_for_cursor(cursor=0, settings=None):
    """커서 위치의 다음 축 — 1편 자동 명령(count=1)에서 축이 고정되는 문제 해결."""
    cyc = rotation_cycle(settings)
    if not cyc:
        return AXIS_KEYS[0]
    try:
        c = max(0, int(cursor or 0))
    except Exception:
        c = 0
    return cyc[c % len(cyc)]


def _axis_item(axis_key, title, hook, p, fmt=""):
    """축 항목 공통 모양 + 축별 사실 검증 주의 표시(연금·생활비 축)."""
    a = AXIS_BY_KEY[axis_key]
    item = {"title": title, "hook": hook, "keys": [],
            "axis": axis_key, "axisLabel": a["label"], "axisEmoji": a["emoji"],
            "ratio": p["ratios"][axis_key]}
    if fmt:
        item["format"] = fmt
    if axis_key == "money":
        try:
            from . import helmand as _hm
            item["factCheck"] = {
                "required": True, "year": _hm.FACTCHECK_YEAR,
                "sources": list(_hm.FACTCHECK_SOURCES),
                "note": _hm.factcheck_note("money"), "short": _hm.factcheck_short("money")}
            item["caution"] = _hm.MONEY_CAUTION
        except Exception:
            item["factCheck"] = {"required": True, "year": "2026"}
    return item


def _pick_one_for_axis(axis_key, p, used, suggest=None, log=None):
    """축 하나에서 아직 안 쓴 주제 하나 (다음 편 추천·1편 명령 공용 로직)."""
    key = axis_key if axis_key in AXIS_BY_KEY else AXIS_KEYS[0]
    a = AXIS_BY_KEY[key]
    hiw_cfg = p.get("howItWorks") or dict(DEFAULT_HOW_IT_WORKS)
    if key == "home" and hiw_cfg.get("enabled") and int(hiw_cfg.get("share") or 0) >= 50:
        try:
            from . import how_it_works as how_mod
            seed = how_mod.next_seed(used)
            if seed is not None:
                title = seed["title"]
                item = _axis_item(key, title, seed["stages"]["hook"], p)
                item.update(how_mod.topic_payload(seed))
                return item
        except Exception:
            pass
    title, hook = "", ""
    if suggest is not None:
        try:
            got = suggest(key, prompt_hint(key))
        except Exception as ex:
            if log:
                log("황금 3축 주제 추천 실패(%s): %s" % (key, str(ex)[:80]))
            got = None
        if isinstance(got, dict):
            title = str(got.get("title") or "").strip()
            hook = str(got.get("hook") or "").strip()
        elif isinstance(got, str):
            title = got.strip()
    if not title or _norm_title(title) in used:
        title, hook = "", ""
        for cand in (a["hints"] or ()):
            if _norm_title(cand) not in used:
                title = cand
                break
        if not title:
            base = a["hints"][0] if a["hints"] else a["label"]
            title = "%s 다시 보기" % base
    return _axis_item(key, title, hook, p)


def next_recommendation(settings=None, exclude=None, base=None, channel=None, suggest=None):
    """다음 편 추천 — 로테이션 커서의 다음 축 + 아직 안 쓴 주제 1개 (상태는 바꾸지 않음)."""
    p = normalize(settings)
    cur = load_axis_cursor(base=base, channel=channel)
    axis_key = next_axis_for_cursor(cur, settings)
    used = {_norm_title(x) for x in (exclude or []) if _norm_title(x)}
    for t in used_titles(base=base, channel=channel):
        used.add(_norm_title(t))
    item = _pick_one_for_axis(axis_key, p, used, suggest=suggest)
    cyc = rotation_cycle(settings)
    item = dict(item)
    item["position"] = (cur % len(cyc)) + 1 if cyc else 1
    item["cursor"] = cur
    item["cycle"] = len(cyc)
    item["reason"] = "황금 3축 로테이션 %d/%d번째 — %s 축 차례" % (item["position"], item["cycle"],
                                                          AXIS_BY_KEY.get(axis_key, {}).get("label", axis_key))
    return item


def rotation_line(settings=None, base=None, channel=None):
    """로그용 다음 편 추천 한 줄."""
    r = next_recommendation(settings, base=base, channel=channel)
    return "다음 편 추천: %s %s — %s (%s)" % (r.get("axisEmoji") or "", r.get("axisLabel") or "",
                                          str(r.get("title") or "")[:40], r.get("reason") or "")


def prompt_hint(axis_key):
    """주제 추천 프롬프트에 넣는 축 지시 한 줄."""
    a = AXIS_BY_KEY.get(str(axis_key or ""))
    if not a:
        return ""
    return ("[황금 3축 — %s] %s. 예: %s" % (a["label"], a["desc"], ", ".join(a["hints"][:3])))


def _norm_title(t):
    return re.sub(r"[\s\W_]+", "", str(t or "")).lower()


def pick_topics(count, exclude=None, settings=None, offset=0, suggest=None, log=None,
                how_offset=None, axis_override=None):
    """황금 3축 비율로 주제 count개를 로테이션 배정 → [{title, hook, keys, axis, axisLabel, ratio}]

    v2.3.36 — 생활상식(집관리) 20% 축은 기존 생활 주제와 원리·공학(how_it_works) 템플릿을
    howItWorks.share 비율(기본 50:50)로 번갈아 고른다. 원리·공학 항목에는
    format='how_it_works' · formatLabel · stageOrder · seedKey · howItWorks(5단계 대본·검색어)가 붙는다.

    v2.3.38 — how_offset: 지금까지 배정된 생활상식(home) 축 슬롯 누적 수.
    생략(None)하면 기존처럼 offset 을 그대로 쓴다(호환). start_auto_batch 는
    .auto_state.json 의 homeOffset 을 넘겨 5편 배치에서도 회차마다 home ↔ how_it_works 로 교대한다.

    suggest(axis_key, hint) 가 있으면 그 결과(제목)를 먼저 쓰고, 비었거나 겹치면 축 기본
    주제 묶음에서 고른다. 같은 주제는 두 번 나오지 않는다.
    """
    try:
        n = max(1, int(count or 1))
    except Exception:
        n = 1
    p = normalize(settings)
    if not p["enabled"]:
        seq = [AXIS_KEYS[0]] * n
    elif str(axis_override or "") in AXIS_BY_KEY:
        # v2.3.41 — 1편 자동 명령: 로테이션 커서가 고른 축을 그대로 쓴다
        seq = [str(axis_override)] * n
    else:
        seq = weighted_sequence(n, p["ratios"], offset=offset)
    used = {_norm_title(x) for x in (exclude or []) if _norm_title(x)}
    pools = {a["key"]: list(a["hints"]) for a in AXES}
    hiw_cfg = p.get("howItWorks") or dict(DEFAULT_HOW_IT_WORKS)
    home_pos = [i for i, k in enumerate(seq) if k == "home"]
    if hiw_cfg.get("enabled") and home_pos:
        _how_off = offset if how_offset is None else how_offset
        fmts = how_it_works_sequence(len(home_pos), hiw_cfg.get("share", 50),
                                     offset=_how_off)
    else:
        fmts = ["home"] * len(home_pos)
    fmt_iter = iter(fmts)
    how_mod = None
    out = []
    for i, key in enumerate(seq):
        a = AXIS_BY_KEY[key]
        fmt = next(fmt_iter) if key == "home" else "home"
        if fmt == "how_it_works":
            if how_mod is None:
                from . import how_it_works as how_mod
            seed = how_mod.next_seed(used)
            if seed is not None:
                title = seed["title"]
                hook = seed["stages"]["hook"]
                used.add(_norm_title(title))
                item = {"title": title, "hook": hook, "keys": [],
                        "axis": key, "axisLabel": a["label"], "axisEmoji": a["emoji"],
                        "ratio": p["ratios"][key]}
                item.update(how_mod.topic_payload(seed))
                out.append(item)
                if log:
                    log("원리·공학 쇼츠 템플릿 선택(%d/%d): %s" % (i + 1, n, title))
                continue
            if log:
                log("원리·공학 시드 %d개를 모두 써서 생활 주제로 대체합니다" % len(how_mod.SEEDS))
        title, hook = "", ""
        if suggest is not None:
            try:
                got = suggest(key, prompt_hint(key))
            except Exception as ex:
                if log:
                    log("황금 3축 주제 추천 실패(%s): %s" % (key, str(ex)[:80]))
                got = None
            if isinstance(got, dict):
                title = str(got.get("title") or "").strip()
                hook = str(got.get("hook") or "").strip()
            elif isinstance(got, str):
                title = got.strip()
        if not title or _norm_title(title) in used:
            title, hook = "", ""
            for cand in pools.get(key) or []:
                if _norm_title(cand) not in used:
                    title = cand
                    break
            if not title:
                base = (a["hints"][i % len(a["hints"])])
                title = "%s %d" % (base, i + 1)
        used.add(_norm_title(title))
        out.append(_axis_item(key, title, hook, p))
    return out
