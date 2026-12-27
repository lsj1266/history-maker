# -*- coding: utf-8 -*-
"""v2.3.57 — 🏆 주간 성적표 → 잘 터진 주제 자동 복제 + 저비용 벤치마킹(주간 1~10등)
           + 전개 구조 자동 로테이션 + 주제 큐 관리.

성재님 2026-12-27 — `"주간 성적표 → 잘 터진 주제 자동 복제"` ·
`"저비용 벤치마킹(주간 1~10등) + 전개 구조 자동 로테이션 + 큐 관리"` · `"영상창고 기능에 다넣어"`.

· 전개 구조 로테이션: A→B→C 원리 → 오해→반전 → A vs B 비교 → 극단 가정 (4개 순환)
· 주제뱅크 시드 큐: `reports/알고보면TV_일상도시원리_주제뱅크_10선.md` 표를 읽어 큐로 시드
· 벤치마킹 큐: `reports/주간_벤치마킹_큐_YYYY-MM-DD.md` (또는 .json) 의 제목을 읽어 구조를 돌려 넣는다
· 주간 성적표: [{title, views, watchMinutes}] → 상위 1~2개(조회수·시청지속시간) 기준으로
  큐 항목에 가산점(bonus) → 다음 편 뽑을 때 앞으로. notes/JSON 을 큐 파일 옆에 남긴다.
"""
import json
import os
import re
import time

from . import util

STRUCTURES = (
    {"key": "abc", "label": "A→B→C 원리",
     "rule": ("[전개 구조 — A→B→C 원리] A(일어나는 일) → B(막히는 지점·통념) → C(실제 구조 덕분에 버틴다) "
              "3단 추리로 장면을 한 칸씩 쌓는다.")},
    {"key": "twist", "label": "오해→반전",
     "rule": ("[전개 구조 — 오해→반전] 흔히 믿는 통념을 먼저 제대로 설명한 뒤, 40~60% 지점에서 "
              "\"다들 ~인 줄 알지만 사실은\" 반전 한 번으로 뒤집는다.")},
    {"key": "compare", "label": "A vs B 비교",
     "rule": ("[전개 구조 — A vs B 비교] 비슷해 보이는 두 방식·두 수치를 나란히 놓고 차이를 하나씩 "
              "대조하며 왜 결과가 다른지 설명한다.")},
    {"key": "extreme", "label": "극단 가정",
     "rule": ("[전개 구조 — 극단 가정] \"만약 ~라면?\"처럼 극단적인 상황을 가정해 한계와 구조를 "
              "사고실험으로 풀어낸다.")},
)
STRUCTURE_LABELS = tuple(s["label"] for s in STRUCTURES)
QUEUE_FILE = ".topic_queue_%s.json"
SCORECARD_FILE = "주간성적표_%s.json"
BANK_FILENAME = "알고보면TV_일상도시원리_주제뱅크_10선.md"
_STOP = set(("어떻게", "왜", "정말", "까요", "그리고", "하는", "있을까", "것일까", "때", "더", "수",
             "것", "이", "그", "저", "은", "는", "이란", "가", "에", "에서", "으로", "로", "와", "과",
             "도", "만", "까지", "부터", "한다", "된다", "있는", "없는", "어디로", "무슨", "일이"))


# ------------------------------------------------------------------ 전개 구조 로테이션
def structure_info(label_or_key):
    s = str(label_or_key or "").strip()
    low = s.lower()
    for i, st in enumerate(STRUCTURES):
        if not s:
            break
        if low in (st["key"], st["label"].lower()) or st["label"] in s or st["key"] == low:
            return dict(st, index=i)
    return {}


def next_structure(index=0):
    """index 번째 전개 구조 (4개 순환)."""
    try:
        i = int(index or 0)
    except Exception:
        i = 0
    st = STRUCTURES[i % len(STRUCTURES)]
    return {"key": st["key"], "label": st["label"], "index": i % len(STRUCTURES),
            "rule": st["rule"]}


def rotation(n=4, start=0):
    return [next_structure(start + i) for i in range(max(0, int(n or 0)))]


def structure_rule(label):
    """전개 구조 → 대본 프롬프트에 붙일 규칙 한 줄."""
    st = structure_info(label)
    return st.get("rule") or ""


# ------------------------------------------------------------------ 주제 제목 도우미
def _norm_title(t):
    return re.sub(r"[\s\W_]+", "", str(t or "")).lower()


def keywords(text, limit=8):
    """제목에서 비교용 핵심 낱말 (한글 2글자 이상)."""
    out = []
    for w in re.findall(r"[가-힣]{2,}|[A-Za-z]{3,}", str(text or "")):
        if w in _STOP or w in out:
            continue
        out.append(w)
        if len(out) >= int(limit):
            break
    return out


# ------------------------------------------------------------------ 큐 파일
def queue_path(channel="", base=None):
    ch = re.sub(r"[^a-z0-9_]+", "_", str(channel or "default").strip().lower()) or "default"
    return os.path.join(base or util.BASE, QUEUE_FILE % ch)


def load_queue(channel="", path=None):
    d = util.read_json(path or queue_path(channel), {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("channel", str(channel or ""))
    d.setdefault("items", [])
    d.setdefault("rotationIndex", 0)
    d.setdefault("updatedAt", "")
    d.setdefault("notes", [])
    if not isinstance(d["items"], list):
        d["items"] = []
    return d


def save_queue(q, path=None):
    q = dict(q or {})
    q["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        util.write_json(path or queue_path(q.get("channel") or ""), q)
    except Exception:
        pass
    return q


def _merge_items(queue, rows, source="", start_idx=0):
    """큐에 항목을 합친다 (제목 중복 제거 · 전개 구조는 로테이션)."""
    items = list((queue or {}).get("items") or [])
    have = {_norm_title(it.get("title")) for it in items if isinstance(it, dict)}
    idx = int(start_idx)
    added = 0
    for r in (rows or []):
        if not isinstance(r, dict):
            r = {"title": str(r or "")}
        title = str(r.get("title") or "").strip()
        if not title or _norm_title(title) in have:
            continue
        have.add(_norm_title(title))
        st = r.get("structure") or next_structure(idx)["label"]
        idx += 1
        it = {"title": title, "structure": str(st), "bonus": int(r.get("bonus") or 0),
              "source": str(r.get("source") or source or "queue"), "used": False,
              "rank": r.get("rank"), "note": str(r.get("note") or ""),
              "addedAt": time.strftime("%Y-%m-%d %H:%M:%S")}
        items.append(it)
        added += 1
    queue["items"] = items
    return added


# ------------------------------------------------------------------ 주제뱅크 · 벤치마킹 파서
def parse_topic_bank_md(text=None, path=None):
    """주제뱅크 표( | 1 | 제목 | 소재 | ... ) → [{rank, title, topic, numbers, cut}]."""
    s = str(text or "")
    if not s and path and os.path.isfile(str(path)):
        try:
            with open(path, encoding="utf-8") as f:
                s = f.read()
        except Exception:
            s = ""
    out, seen = [], set()
    for ln in s.splitlines():
        t = ln.strip()
        if not t.startswith("|"):
            continue
        cells = [c.strip() for c in t.strip("|").split("|")]
        if not cells or not re.match(r"^\d+$", cells[0] or ""):
            continue
        if len(cells) < 2:
            continue
        title = cells[1].replace("**", "").strip()
        if not title or _norm_title(title) in seen:
            continue
        seen.add(_norm_title(title))
        out.append({"rank": int(cells[0]), "title": title,
                    "topic": cells[2] if len(cells) > 2 else "",
                    "numbers": cells[3] if len(cells) > 3 else "",
                    "cut": cells[4] if len(cells) > 4 else ""})
    out.sort(key=lambda x: x.get("rank") or 0)
    return out


def find_topic_bank(extra_paths=None, base=None):
    """주제뱅크 마크다운 찾기 — 프로그램 폴더/reports, 상위 workspace reports, 설정 경로."""
    cands = []
    for p in (extra_paths or []):
        if p:
            cands.append(str(p))
    b = base or util.BASE
    cands += [os.path.join(b, "reports", BANK_FILENAME),
              os.path.join(os.path.dirname(os.path.abspath(b)), "reports", BANK_FILENAME),
              os.path.join(b, BANK_FILENAME)]
    for p in cands:
        if p and os.path.isfile(p):
            return p
    return ""


def build_seed_queue(channel="algobomyeon", bank_path=None, path=None, base=None):
    """주제뱅크 10선 → 시드 큐 (전개 구조 로테이션 배정)."""
    q = load_queue(channel, path=path)
    bp = bank_path or find_topic_bank(base=base)
    rows = parse_topic_bank_md(path=bp) if bp else []
    if rows:
        _merge_items(q, [{"title": r["title"], "rank": r.get("rank"),
                          "source": "topic-bank", "note": r.get("topic") or ""} for r in rows],
                     source="topic-bank", start_idx=int(q.get("rotationIndex") or 0))
        q["bankPath"] = bp
        save_queue(q, path=path)
    return q


def parse_benchmark_md(text, limit=10):
    """주간 벤치마킹 보고서(md) → [{title, note}]. 표·번호 목록·불릿 모두 시도."""
    s = str(text or "")
    out, seen = [], set()

    def _add(t, note=""):
        t = re.sub(r"\*\*|`", "", str(t or "")).strip(" -·|")
        t = re.sub(r"\s+", " ", t)
        if len(t) < 8 or len(t) > 120 or _norm_title(t) in seen:
            return
        if t.startswith(("제목", "원본", "우리", "참고", "구조", "금지", "구분", "순위")):
            return
        seen.add(_norm_title(t))
        out.append({"title": t, "note": str(note or "")[:80]})

    for ln in s.splitlines():
        t = ln.strip()
        if not t:
            continue
        if t.startswith("|"):
            cells = [c.strip() for c in t.strip("|").split("|")]
            if all(re.match(r"^[-:\s]+$", c or "-") for c in cells):
                continue
            # 가장 긴 셀(제목)을 고른다 — '?' 가 들어간 셀 우선
            cand = sorted(cells, key=lambda c: (("?" in c or "까" in c), len(c)), reverse=True)
            if cand and len(cand[0]) >= 8:
                _add(cand[0], " / ".join(c for c in cells if c != cand[0])[:80])
        else:
            m = re.match(r"^(?:[-*]|\d+[.)])\s+(.*)$", t)
            if m:
                body = m.group(1)
                # 「…」 안의 제목이 있으면 그걸, 없으면 본문 앞부분
                q = re.search(r"[「\"']([^」\"']{8,90})[」\"']", body)
                cand = q.group(1) if q else re.split(r"\s[—–-]\s|:", body)[0]
                if "?" in cand or "까" in cand or len(cand) >= 12:
                    _add(cand, body[:80])
        if len(out) >= int(limit or 10):
            break
    return out[:int(limit or 10)]


def find_benchmark_reports(base=None):
    b = base or util.BASE
    roots = [os.path.join(b, "reports"), os.path.join(os.path.dirname(os.path.abspath(b)), "reports"),
             b]
    found = []
    for r in roots:
        try:
            for fn in os.listdir(r):
                if fn.startswith("주간_벤치마킹_큐") and fn.endswith((".md", ".json")):
                    found.append(os.path.join(r, fn))
        except Exception:
            continue
    found.sort(key=lambda p: os.path.getmtime(p) if os.path.isfile(p) else 0, reverse=True)
    return found


def load_benchmark_rows(paths=None, base=None, limit=10):
    out = []
    for p in (paths if paths is not None else find_benchmark_reports(base=base)):
        if not p or not os.path.isfile(p):
            continue
        try:
            if p.lower().endswith(".json"):
                d = util.read_json(p, [])
                rows = d.get("items") if isinstance(d, dict) else d
                for r in (rows or []):
                    if isinstance(r, dict) and r.get("title"):
                        out.append({"title": str(r["title"]), "note": str(r.get("note") or "")})
                    elif isinstance(r, str):
                        out.append({"title": r, "note": ""})
            else:
                with open(p, encoding="utf-8") as f:
                    out += parse_benchmark_md(f.read(), limit=limit)
        except Exception:
            continue
        if len(out) >= int(limit or 10):
            break
    uniq, seen = [], set()
    for r in out:
        k = _norm_title(r.get("title"))
        if k and k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq[:int(limit or 10)]


def add_benchmark(queue, rows, source="benchmark"):
    """벤치마킹(주간 1~10등) 항목을 큐에 넣는다 — 전개 구조는 로테이션."""
    n = _merge_items(queue, rows, source=source, start_idx=int(queue.get("rotationIndex") or 0))
    save_queue(queue)
    return n


# ------------------------------------------------------------------ 큐에서 다음 주제 꺼내기
def take_next(channel="algobomyeon", n=1, path=None, exclude=None, bank_path=None,
              advance=True, base=None):
    """큐(없으면 주제뱅크 시드)에서 다음 n개를 꺼낸다 → [{title, structure, bonus, source, ...}]."""
    q = load_queue(channel, path=path)
    rot = int(q.get("rotationIndex") or 0)
    if not [it for it in q.get("items") or [] if not it.get("used")]:
        q = build_seed_queue(channel=channel, bank_path=bank_path, path=path, base=base)
    ex = {_norm_title(x) for x in (exclude or []) if str(x or "").strip()}
    items = [it for it in q.get("items") or [] if isinstance(it, dict)]
    live = [it for it in items if not it.get("used") and _norm_title(it.get("title")) not in ex]
    order = sorted(enumerate(live), key=lambda p: (-int(p[1].get("bonus") or 0), p[0]))
    picked = []
    for _i, it in order:
        if len(picked) >= max(1, int(n or 1)):
            break
        if not it.get("structure"):
            it["structure"] = next_structure(rot)["label"]
        rot += 1
        it["used"] = True
        it["pickedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        picked.append(dict(it))
    if advance and picked:
        q["rotationIndex"] = rot
        save_queue(q, path=path)
    return picked


# ------------------------------------------------------------------ 주간 성적표 → 잘 터진 주제 복제(가산점)
def normalize_scorecard(rows, limit=2):
    """[{title, views, watchMinutes}] → 점수(조회수 + 시청분×1.5) 순 상위 limit개."""
    out = []
    for r in (rows or []):
        if not isinstance(r, dict):
            continue
        title = str(r.get("title") or r.get("videoTitle") or r.get("topic") or "").strip()
        if not title:
            continue
        try:
            views = float(r.get("views") if r.get("views") is not None else r.get("viewCount") or 0)
        except Exception:
            views = 0.0
        try:
            wm = float(r.get("watchMinutes") or 0)
            if not wm and r.get("watchTimeMinutes") is not None:
                wm = float(r.get("watchTimeMinutes") or 0)
            if not wm and r.get("watchHours") is not None:
                wm = float(r.get("watchHours") or 0) * 60.0
            if not wm and r.get("averageViewDurationSec") is not None:
                wm = float(r.get("averageViewDurationSec") or 0) * views / 60.0
        except Exception:
            wm = 0.0
        score = views + wm * 1.5
        out.append({"title": title, "views": int(round(views)), "watchMinutes": round(wm, 1),
                    "score": round(score, 1), "keywords": keywords(title, 6)})
    out.sort(key=lambda x: -x["score"])
    for i, x in enumerate(out[:int(limit or 2)]):
        x["rank"] = i + 1
    return out[:int(limit or 2)]


def scorecard_path(channel="", base=None):
    ch = re.sub(r"[^a-z0-9_]+", "_", str(channel or "default").strip().lower()) or "default"
    return os.path.join(base or util.BASE, SCORECARD_FILE % ch)


def load_scorecard(channel="", path=None):
    d = util.read_json(path or scorecard_path(channel), [])
    rows = d.get("items") if isinstance(d, dict) else d
    return list(rows or []) if isinstance(rows, list) else []


def save_scorecard(rows, channel="", path=None):
    rows = list(rows or [])
    util.write_json(path or scorecard_path(channel),
                    {"updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "items": rows})
    return rows


def _overlap(a_kws, b_kws):
    return len(set(a_kws) & set(b_kws))


def apply_scorecard_boost(queue, rows, limit=2, path=None):
    """잘 터진 상위 주제와 낱말이 겹치는 큐 항목에 가산점(bonus)을 주고 notes 를 남긴다."""
    top = normalize_scorecard(rows, limit=limit)
    notes = {"updatedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "top": top,
             "boosted": [], "line": ""}
    if not top:
        notes["line"] = "주간 성적표 없음 — 가산점 0"
        queue["notes"] = list(queue.get("notes") or [])[-20:] + [notes]
        save_queue(queue, path=path)
        return notes
    for it in (queue.get("items") or []):
        if not isinstance(it, dict) or it.get("used"):
            continue
        kws = keywords(it.get("title"), 8)
        gain, based = 0, ""
        for t in top:
            ov = _overlap(kws, t.get("keywords") or [])
            if ov <= 0:
                continue
            g = (3 if t.get("rank") == 1 else 2) + ov
            if g > gain:
                gain, based = g, t.get("title")
        if gain > 0:
            it["bonus"] = int(it.get("bonus") or 0) + gain
            it["basedOn"] = based
            notes["boosted"].append({"title": it.get("title"), "bonus": gain, "basedOn": based})
    notes["line"] = ("주간 성적표 상위 %d개(%s) 기준 큐 가산점: %d개 항목"
                     % (len(top), ", ".join("'%s'" % (t.get("title") or "")[:24] for t in top),
                        len(notes["boosted"])))
    queue["notes"] = (list(queue.get("notes") or [])[-20:] + [notes])
    save_queue(queue, path=path)
    return notes


def boost_topics(topics, rows, limit=2):
    """배치 직전 고른 주제 목록 → 성적표 상위와 겹치는 주제를 앞으로 (안정 정렬)."""
    top = normalize_scorecard(rows, limit=limit)
    arr = list(topics or [])
    if not top or not arr:
        return arr, {"top": top, "boosted": [], "line": "가산점 없음"}
    scored = []
    for i, it in enumerate(arr):
        title = str((it or {}).get("title") or it or "")
        kws = keywords(title, 8)
        gain, based = 0, ""
        for t in top:
            ov = _overlap(kws, t.get("keywords") or [])
            if ov > 0:
                g = (3 if t.get("rank") == 1 else 2) + ov
                if g > gain:
                    gain, based = g, t.get("title")
        item = dict(it) if isinstance(it, dict) else {"title": title}
        if gain:
            item["scorecardBoost"] = gain
            item["basedOn"] = based
        scored.append((i, -gain, item))
    scored.sort(key=lambda p: (p[1], p[0]))
    return [p[2] for p in scored], {
        "top": top, "boosted": [p[2] for p in scored if p[2].get("scorecardBoost")],
        "line": "주간 성적표 가산점: %d개 주제 우선"
                % sum(1 for p in scored if p[2].get("scorecardBoost"))}


def queue_summary(queue):
    items = [it for it in (queue or {}).get("items") or [] if isinstance(it, dict)]
    live = [it for it in items if not it.get("used")]
    return {"total": len(items), "remaining": len(live),
            "rotationIndex": int((queue or {}).get("rotationIndex") or 0),
            "next": (live[0].get("title") if live else ""),
            "line": "주제 큐: 남은 %d개 / 전체 %d개 · 다음 구조 %s"
                    % (len(live), len(items), next_structure((queue or {}).get("rotationIndex") or 0)["label"])}
