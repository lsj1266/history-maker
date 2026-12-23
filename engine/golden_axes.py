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
               "걸을 때 무릎이 뻐근한 진짜 원인")},
    {"key": "money", "label": "연금·절약·생활비·지원금 팁", "ratio": 30, "emoji": "💰",
     "desc": "기초연금·국민연금·건강보험료·통신비·전기요금·연말정산 — 매달 새는 돈을 막는 실전 팁",
     "hints": ("기초연금 받는 조건, 놓치면 손해 보는 것",
               "전기요금 누진제에서 숨은 절약법",
               "통신비 매달 2만 원 줄이는 방법",
               "건강보험료 피부양자 등록 조건",
               "국민연금 수령 시기, 언제 받는 게 유리한가")},
    {"key": "home", "label": "집 관리·가전·생활 반전 상식", "ratio": 20, "emoji": "🏠",
     "desc": "보일러·에어컨·세탁기·냉장고·곰팡이·누수 — 살면서 다 아는 줄 알았는데 반대인 집 관리 상식",
     "hints": ("제습기를 이렇게 틀면 곰팡이가 그대로 남는다",
               "보일러 외출 모드, 실제로 절약이 될까",
               "세탁기 고무패킹을 안 닦으면 생기는 일",
               "에어컨 걷어내기 전에 꼭 해야 하는 것",
               "겨울 창문 결로, 닦지 말고 막아야 하는 이유")},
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
    return {"enabled": p["enabled"], "ratios": dict(p["ratios"]),
            "howItWorks": dict(p["howItWorks"]), "howLine": how_line(settings),
            "axes": [{"key": a["key"], "label": a["label"], "emoji": a["emoji"],
                      "ratio": p["ratios"][a["key"]],
                      "percent": int(round(p["ratios"][a["key"]] * 100.0 / total)),
                      "desc": a["desc"]} for a in AXES],
            "line": ratio_line(settings), "defaults": dict(DEFAULT_RATIOS)}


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


def auto_state_path(base=None):
    """회차 교대 카운터 파일 경로 — 기본은 util.BASE(프로그램 폴더)의 .auto_state.json."""
    if base is None:
        try:
            from . import util as _util
            base = _util.BASE
        except Exception:
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, AUTO_STATE_FILE)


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


def load_home_offset(path=None, base=None):
    """지금까지 배정된 생활상식(home) 축 슬롯 누적 횟수 (없거나 깨졌으면 0)."""
    p = path or auto_state_path(base)
    return _int(_read_auto_state(p).get("homeOffset"), 0)


def save_home_offset(value, path=None, base=None):
    """누적 offset 저장 → 저장한 값. 상태 파일이 깨져 있어도 덮어쓰고, 실패는 조용히 넘긴다."""
    v = max(0, int(value or 0))
    p = path or auto_state_path(base)
    data = _read_auto_state(p)
    data["homeOffset"] = v
    data["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        os.makedirs(os.path.dirname(os.path.abspath(p)) or ".", exist_ok=True)
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, p)
    except Exception:
        pass
    return v


def advance_home_offset(home_slots, path=None, base=None):
    """이번 회차에 배정한 생활상식(home) 슬롯 수만큼 누적 offset을 늘려 저장 → 새 offset."""
    add = max(0, int(home_slots or 0))
    cur = load_home_offset(path=path, base=base)
    return save_home_offset(cur + add, path=path, base=base)


def prompt_hint(axis_key):
    """주제 추천 프롬프트에 넣는 축 지시 한 줄."""
    a = AXIS_BY_KEY.get(str(axis_key or ""))
    if not a:
        return ""
    return ("[황금 3축 — %s] %s. 예: %s" % (a["label"], a["desc"], ", ".join(a["hints"][:3])))


def _norm_title(t):
    return re.sub(r"[\s\W_]+", "", str(t or "")).lower()


def pick_topics(count, exclude=None, settings=None, offset=0, suggest=None, log=None,
                how_offset=None):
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
        out.append({"title": title, "hook": hook, "keys": [],
                    "axis": key, "axisLabel": a["label"], "axisEmoji": a["emoji"],
                    "ratio": p["ratios"][key]})
    return out
