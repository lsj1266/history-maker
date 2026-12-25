# -*- coding: utf-8 -*-
"""v2.3.41 — 💰 수익화 핵심 기능 6가지 (영상공장 내장 · 0원 · 결정적 생성).

성재님 2026-12-24 — `"수익이 나오기위한모든 기능 넣어 영상창고에"`

1. CTR 제목·썸네일 3안 자동 생성 (숫자형 · 금액/손실 회피형 · 질문·반전형 + 밝은 고대비 썸네일 문구)
2. 8분 30초 중간광고 길이 가드 (≥ 480초 체크 · 부족 시 경고 + 필요한 글자 수)
3. 쇼츠 → 본편 유입 연결 자동화 (`{MAIN_VIDEO_URL}` 자리 · 관련 동영상 연결 체크 항목)
4. 고정댓글 수익화 슬롯 (5줄 체크표 + 질문 + 선택형 안내/제휴 링크 자리 · 대가성 표기 안내)
5. 수익화 안전 가드 (의료·금융 단정 · 자극/금지어 감지·완화)
6. 채널별 수익화 게이지 (구독자 1,000명 · 시청시간 4,000시간 진행률)
"""
import re

from . import helmand as helmand_mod

# ---------------------------------------------------------------- 1. CTR 제목·썸네일 3안
TITLE_TYPES = ("숫자형", "손실 회피형", "질문·반전형")
_BAD_TITLE = ("충격", "경악", "소름", "최악", "미쳤", "섬뜩", "공포")
_NUM_TOKEN = re.compile(r"\d[\d,\.]*\s*(?:만\s*)?원|\d+(?:\.\d+)?\s*(?:초|분|시간|일|주|개월|년|%|회|세트|가지|단계|번)")


def _clean(s, limit=60):
    t = re.sub(r"\s+", " ", str(s or "")).strip(" .·-–—:;\"'")
    t = t.replace("**", "")
    for w in _BAD_TITLE:
        t = t.replace(w, "")
    t = re.sub(r"\s+", " ", t).strip()
    return t[:limit].rstrip() if len(t) > limit else t


def _numbers_from(slides, text=""):
    out = []
    for sl in (slides or []):
        if not isinstance(sl, dict):
            continue
        for k in ("big", "number"):
            v = str(sl.get(k) or "").strip()
            if v and v != "?" and any(ch.isdigit() for ch in v):
                out.append(v)
        for it in (sl.get("items") or []):
            if isinstance(it, dict):
                v = it.get("name")
                if v and any(ch.isdigit() for ch in str(v)):
                    out.append(str(v))
    for m in _NUM_TOKEN.findall(str(text or "")):
        out.append(m.strip())
    uniq, seen = [], set()
    for x in out:
        k = re.sub(r"\s+", "", str(x))
        if k and k not in seen:
            seen.add(k)
            uniq.append(str(x).strip())
    return uniq[:4]


def _trim_to(text, limit):
    t = _clean(text, limit + 10)
    if len(t) <= limit:
        return t
    cut = t[:limit]
    for sep in (" — ", " · ", ", ", " "):
        i = cut.rfind(sep)
        if i >= max(8, limit - 12):
            return cut[:i].strip(" —-·,")
    return cut.rstrip()


def ctr_titles(title, axis="health", slides=None, text="", limit=3, channel=""):
    """CTR 제목 3안 — 숫자형 · 금액/손실 회피형 · 질문·반전형 (낚시 없이 사실 근거)."""
    ax = helmand_mod.normalize_axis(axis, default="health")
    ch_name = str(channel or "").strip() or "알고보면 TV"
    core = _clean(title, 46) or ch_name
    nums = _numbers_from(slides, text or core)
    out = []
    # ① 숫자형 — 제목에 숫자가 있으면 그대로, 없으면 숫자 비교 문구
    if any(ch.isdigit() for ch in core):
        a = _trim_to(core, 60)
    elif nums:
        a = _trim_to("%s — %s" % (nums[0], core), 60)
    else:
        a = _trim_to("%s — 숫자로 3단계 정리" % core, 60)
    # ② 금액·손실 회피형
    if any(w in core for w in ("손해", "절약", "놓치", "실수", "아끼", "아깝")):
        b = _trim_to(core, 60)
    elif ax == "money":
        b = _trim_to("매달 새는 돈 — %s" % core, 60)
    elif ax == "home":
        b = _trim_to("이대로 두면 손해 — %s" % core, 60)
    else:
        b = _trim_to("놓치면 후회 — %s" % core, 60)
    # ③ 질문·반전형
    if core.endswith("?"):
        c = core
    else:
        c = _trim_to("%s? 진짜 이유" % core, 60)
    # 같은 문장이 겹치면 결이 다른 변형으로 바꿔 3안이 서로 다르게
    if b == a:
        b = _trim_to("총정리 — " + core, 60) if not core.startswith("총정리") else _trim_to("핵심만 — " + core, 60)
    if c == a or c == b:
        c = _trim_to("왜 %s일까요?" % core.rstrip("?"), 60)
    for t in (a, b, c):
        if t and t not in out:
            out.append(t)
    return [{"type": TITLE_TYPES[i % len(TITLE_TYPES)], "title": t} for i, t in enumerate(out[:limit])]


def ctr_thumbnail_lines(title, axis="health", slides=None, text="", channel=""):
    """밝은 고대비 썸네일 문구 2~3줄 — 4~6단어 이내로 짧게 끊는다."""
    ax = helmand_mod.normalize_axis(axis, default="health")
    ch_name = str(channel or "").strip() or "알고보면 TV"
    base = _clean(title, 40) or ch_name.replace(" TV", "")
    nums = _numbers_from(slides, text or base)
    words = [w for w in re.split(r"[\s·,]+", base) if w]
    out = []
    if nums:
        out.append("%s 손해" % nums[0] if ax == "money" else "%s 핵심" % nums[0])
    if ax == "money":
        out += ["놓치면 손해", "체크표 저장"]
    elif ax == "home":
        out += ["이게 반전", "숫자로 비교"]
    else:
        out += ["3분이면 됩니다", "오늘 바로 시작"]
    cleaned = []
    for x in out:
        t = " ".join(re.split(r"\s+", _clean(x, 22))[:6])
        if t and t not in cleaned:
            cleaned.append(t)
    return [{"text": t, "words": len(t.split()), "tone": "bright_high_contrast"} for t in cleaned[:3]]


def apply_ctr(meta, plan, scenes=None, axis="health", limit=3, channel=""):
    """메타의 titles 뒤에 CTR 3안을 붙이고, 썸네일 문구가 비면 4~6단어 문구로 채운다."""
    meta = dict(meta or {})
    slides = ((plan or {}).get("board") or {}).get("slides") if isinstance(plan, dict) else []
    text = " ".join(str(s.get("text") or "")[:400] for s in (scenes or [])[:8]) if scenes else ""
    title = (meta.get("titles") or [plan.get("title") if isinstance(plan, dict) else ""] or [""])[0] or ""
    ctr = ctr_titles(title, axis=axis, slides=slides, text=text, limit=limit, channel=channel)
    titles = [str(t).strip() for t in (meta.get("titles") or []) if str(t or "").strip()]
    if title and title not in titles:
        titles.insert(0, title)
    for c in ctr:
        if c["title"] and c["title"] not in titles:
            titles.append(c["title"])
    meta["titles"] = titles[:max(4, int(limit or 3) + 1)]
    meta["ctrTitles"] = ctr
    tl = [str(x).strip() for x in (meta.get("thumbnail_lines") or []) if str(x or "").strip()]
    if not tl:
        meta["thumbnail_lines"] = [x["text"] for x in ctr_thumbnail_lines(title, axis=axis,
                                                                           slides=slides, text=text,
                                                                           channel=channel)][:2]
    meta["ctrThumbnailLines"] = ctr_thumbnail_lines(title, axis=axis, slides=slides, text=text, channel=channel)
    return meta


# ---------------------------------------------------------------- 2. 8분 30초 중간광고 가드
MIDROLL_MIN_SEC = 480
MIDROLL_TARGET_SEC = 510
MIDROLL_CHARS_PER_SEC = 9.0


def midroll_guard(seconds=None, chars=None):
    """본편 길이 ≥ 480초(8분) 중간광고 가능 판정 → {ok, seconds, needSec, deficitSec, needChars, warn}."""
    sec = None
    if seconds is not None:
        try:
            sec = float(seconds)
        except Exception:
            sec = None
    if sec is None and chars is not None:
        try:
            sec = round(float(chars) / MIDROLL_CHARS_PER_SEC, 1)
        except Exception:
            sec = 0.0
    sec = float(sec or 0.0)
    ok = sec >= MIDROLL_MIN_SEC
    deficit = max(0.0, MIDROLL_MIN_SEC - sec)
    need_chars = int(round(deficit * MIDROLL_CHARS_PER_SEC))
    warn = ""
    if not ok:
        warn = ("⚠ [중간광고 8분 미만] 예상 %d초(%.1f분) — 8분(480초)까지 %d초 부족. "
                "얼짜 챕터 보강 또는 약 %s자 이상 자동 확장이 필요합니다."
                % (int(round(sec)), sec / 60.0, int(round(deficit)), format(need_chars, ",")))
    return {"ok": ok, "seconds": sec, "needSec": MIDROLL_MIN_SEC, "targetSec": MIDROLL_TARGET_SEC,
            "deficitSec": round(deficit, 1), "needChars": need_chars, "warn": warn,
            "midrollReady": ok}


def midroll_line(seconds=None, chars=None):
    g = midroll_guard(seconds=seconds, chars=chars)
    if g["ok"]:
        return ("✓ 중간광고 가드: %d초(%.1f분) — 8분(480초) 이상, 중간광고 넣기 좋은 구간"
                % (int(round(g["seconds"])), g["seconds"] / 60.0))
    return g["warn"]


# ---------------------------------------------------------------- 3. 쇼츠 → 본편 유입 연결
MAIN_URL_PLACEHOLDER = "{MAIN_VIDEO_URL}"


def shorts_funnel(main_url="", main_title=""):
    """쇼츠 설명란·고정댓글에 본편 URL 자리 + `관련 동영상` 연결 체크 항목."""
    url = str(main_url or "").strip() or MAIN_URL_PLACEHOLDER
    title = str(main_title or "").strip()
    desc = ["본편에서 이어집니다"]
    if title:
        desc.append("▶ " + title[:70])
    desc.append("▶ 본편 전체 보기 " + url)
    desc += ["", "#Shorts"]
    comment = "본편 전체 영상은 여기 → %s\n궁금한 점은 댓글로 남겨 주세요." % url
    checklist = [
        "쇼츠 설명란 맨 앞에 본편 URL 넣기 (자리: %s)" % MAIN_URL_PLACEHOLDER,
        "유튜브 스튜디오 → 콘텐츠 → 쇼츠 → '관련 동영상' → 본편 선택",
        "쇼츠 고정댓글에 본편 링크 남기기",
        "본편 설명란에 쇼츠 기능은 자동 연결(같은 채널 업로드 시)",
    ]
    return {"placeholder": MAIN_URL_PLACEHOLDER, "mainUrl": str(main_url or ""),
            "description": "\n".join(desc).strip()[:4900], "comment": comment[:1200],
            "checklist": checklist}


# ---------------------------------------------------------------- 4. 고정댓글 수익화 슬롯
DEFAULT_DISCLOSURE = ("※ 이 영상에는 협찬·제휴 링크가 포함될 수 있으며, 링크를 통한 구매 시 "
                      "채널이 일정 수수료를 받을 수 있습니다. (대가성 표기)")


def affiliate_settings(settings=None):
    s = settings if isinstance(settings, dict) else {}
    mon = s.get("monetization") if isinstance(s.get("monetization"), dict) else {}
    aff = mon.get("affiliate") if isinstance(mon.get("affiliate"), dict) else {}
    return {"enabled": bool(aff.get("enabled")), "url": str(aff.get("url") or "").strip()[:300],
            "label": str(aff.get("label") or "").strip()[:60],
            "disclosure": str(aff.get("disclosure") or DEFAULT_DISCLOSURE).strip()[:300]}


def affiliate_slot(settings=None):
    """선택형 안내/제휴 링크 자리 — 꺼져 있으면 '' (고정댓글에는 체크표+질문만)."""
    a = affiliate_settings(settings)
    if not a["enabled"]:
        return ""
    lines = ["", "📎 안내"]
    if a["label"]:
        lines.append(a["label"])
    if a["url"]:
        lines.append(a["url"])
    lines.append(a["disclosure"])
    return "\n".join(lines)


def pinned_with_slot(pinned_text, settings=None):
    """고정댓글 끝에 제휴 링크 자리를 붙인다 (켜져 있을 때만 · 중복 방지)."""
    text = str(pinned_text or "").rstrip()
    slot = affiliate_slot(settings)
    if not slot:
        return text
    if "📎 안내" in text:
        return text
    return (text + slot).strip()


# ---------------------------------------------------------------- 5. 수익화 안전 가드
# (찾을 말, 바꿀 말, 종류)
SAFETY_RULES = (
    # 의료 진단·치료 단정
    ("완치됩니다", "관리에 도움이 될 수 있습니다", "의료 단정"),
    ("완치", "관리", "의료 단정"),
    ("치료됩니다", "도움이 될 수 있습니다", "의료 단정"),
    ("치료 효과", "도움 가능성", "의료 단정"),
    ("예방 효능", "예방에 도움이 될 수 있다는 연구", "의료 단정"),
    ("재발 방지", "재발 관리", "의료 단정"),
    ("진단합니다", "확인해 보시길 권합니다", "의료 단정"),
    ("처방합니다", "전문의와 상담하시길 권합니다", "의료 단정"),
    # 확정 수익·원금 보장
    ("원금 보장", "원금은 상품 조건을 확인하세요", "금융 단정"),
    ("원금 보전", "원금은 상품 조건을 확인하세요", "금융 단정"),
    ("확정 수익", "기대 수익(확정 아님)", "금융 단정"),
    ("수익 보장", "수익은 변동될 수 있습니다", "금융 단정"),
    ("100% 수익", "수익 가능성", "금융 단정"),
    ("무조건 오릅니다", "오를 수도 있습니다", "금융 단정"),
    ("무조건 오른다", "오를 수 있습니다", "금융 단정"),
    ("반드시 오릅니다", "오를 수 있습니다", "금융 단정"),
    # 과도한 자극 (노란딱지)
    ("충격", "", "자극 표현"),
    ("경악", "", "자극 표현"),
    ("소름", "", "자극 표현"),
    ("최악", "아쉬운", "자극 표현"),
    ("섬뜩", "", "자극 표현"),
    ("미쳤다", "대단한", "자극 표현"),
    ("미친 ", "대단한 ", "자극 표현"),
    ("100% 사실", "확인된 기록", "과장"),
    ("절대 사실", "확인된 기록", "과장"),
    ("유일한 진실", "기록", "과장"),
)


def safety_scan(text):
    """수익화 안전 가드 — 의료·금융 단정·자극어 감지 + 완화 문장."""
    t = str(text or "")
    hits = []
    fixed = t
    for bad, good, kind in SAFETY_RULES:
        if bad and bad in fixed:
            n = fixed.count(bad)
            hits.append({"word": bad, "replace": good, "kind": kind, "count": n})
            fixed = fixed.replace(bad, good)
    fixed = re.sub(r"\s{2,}", " ", fixed).strip()
    kinds = sorted({h["kind"] for h in hits})
    return {"ok": not hits, "hits": hits, "kinds": kinds, "fixed": fixed,
            "changed": bool(hits),
            "line": ("수익화 안전 가드: 위험 표현 %d건 완화 (%s)" % (len(hits), ", ".join(kinds))
                     if hits else "수익화 안전 가드: 위험 표현 0건")}


def soften(text):
    return safety_scan(text)["fixed"]


def guard_meta(meta, extra_texts=None):
    """제목·썸네일 문구·설명을 안전 가드로 완화 → {meta, report}."""
    meta = dict(meta or {})
    h = []
    titles = []
    for t in (meta.get("titles") or []):
        sc = safety_scan(t)
        if sc["changed"]:
            h += sc["hits"]
        titles.append(sc["fixed"])
    meta["titles"] = [t for t in titles if str(t).strip()]
    for key in ("thumbnail_lines", "thumbnail_alt_lines"):
        rows = []
        for t in (meta.get(key) or []):
            sc = safety_scan(t)
            if sc["changed"]:
                h += sc["hits"]
            rows.append(sc["fixed"])
        meta[key] = rows
    for key in ("description", "pinned_comment"):
        if meta.get(key):
            sc = safety_scan(meta.get(key))
            if sc["changed"]:
                h += sc["hits"]
            meta[key] = sc["fixed"]
    for t in (extra_texts or []):
        sc = safety_scan(t)
        if sc["changed"]:
            h += sc["hits"]
    uniq, seen = [], set()
    for x in h:
        k = (x["word"], x["replace"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    kinds = sorted({x["kind"] for x in uniq})
    rep = {"ok": not uniq, "hits": uniq, "kinds": kinds,
           "line": ("수익화 안전 가드: 위험 표현 %d건 완화 (%s)" % (len(uniq), ", ".join(kinds))
                    if uniq else "수익화 안전 가드: 위험 표현 0건")}
    return {"meta": meta, "report": rep}


# ---------------------------------------------------------------- 6. 채널별 수익화 게이지
SUB_TARGET = 1000
HOURS_TARGET = 4000


def gauge(profile=None):
    """채널별 수익화 게이지 — 구독자 1,000명 · 시청시간 4,000시간 진행률."""
    p = profile if isinstance(profile, dict) else {}
    m = p.get("monetization") if isinstance(p.get("monetization"), dict) else {}
    try:
        subs = max(0, int(m.get("subscribers") or 0))
    except Exception:
        subs = 0
    try:
        hours = max(0.0, float(m.get("watchHours") or 0))
    except Exception:
        hours = 0.0
    try:
        tsub = max(1, int(m.get("targetSubscribers") or SUB_TARGET))
    except Exception:
        tsub = SUB_TARGET
    try:
        th = max(1.0, float(m.get("targetWatchHours") or HOURS_TARGET))
    except Exception:
        th = float(HOURS_TARGET)
    sp = round(min(100.0, subs * 100.0 / tsub), 1)
    hp = round(min(100.0, hours * 100.0 / th), 1)
    return {
        "channelId": p.get("id") or "", "name": p.get("name") or "",
        "subscribers": subs, "targetSubscribers": tsub, "subscribersPct": sp,
        "watchHours": round(hours, 1), "targetWatchHours": int(th) if th == int(th) else th,
        "watchHoursPct": hp,
        "remainingSubscribers": max(0, tsub - subs),
        "remainingWatchHours": round(max(0.0, th - hours), 1),
        "eligible": bool(subs >= tsub and hours >= th),
        "source": str(m.get("source") or ("youtube" if m.get("youtube") else "manual")),
        "updatedAt": str(m.get("updatedAt") or ""),
        "line": "구독자 %s/%s (%.1f%%) · 시청시간 %s/%s시간 (%.1f%%)%s"
                % (format(subs, ","), format(tsub, ","), sp,
                   format(int(round(hours)), ","), format(int(th), ","), hp,
                   " · 수익화 조건 충족" if (subs >= tsub and hours >= th) else ""),
    }
