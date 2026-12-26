# -*- coding: utf-8 -*-
"""v2.3.30 — 대본 문장·절 경계로 긴 장면을 3~6초 서브컷으로 나누는 공용 도구.

성재님 2026-12-20: "히스토리 완성된영상보니 한사진이 너무 계속돼 ~대본과함 께 계속 다른사진이 나와야지"

원인: health·infographic 모드 모두 장면(약 18~20초)마다 컷이 딱 1장이라
한 사진/도표가 15~40초씩 머물렀다. 이 모듈은 그 장면을 대본 문장(sentences) 경계에
맞춰 3~6초 단위 서브컷으로 나누고, 각 컷의 내레이션 시간을 그대로 보존한다.

시간 계산 (engine/video.py 와 같은 규칙):
  · 장면 i 의 그림 길이 D = narration_dur + gap + XFADE
  · 컷 j 의 길이 e_j = seg_j + XFADE  (seg_j: 내레이션 위에서 이 컷이 차지하는 시간)
  · 컷 사이 xfade(XFADE초)가 겹치므로 컷 j 가 완전히 보이는 시간은 seg_j,
    다음 컷 전환은 정확히 seg_j 가 끝나는 순간(문장 경계) 시작된다.
  · 그룹 총 길이 = sum(e_j) - XFADE*(k-1) = (sum seg_j) + XFADE = (D - XFADE) + XFADE = D.
  · 마지막 컷에는 다음 장면과의 여백 gap 을 붙여 합이 D - XFADE 가 되게 한다.
"""
import math
import re

XFADE = 0.8
# v2.3.31 — 컷 간 호흡을 3~5초로 다듬었다(성재님 "네가 만지는 기능과 같은 수준" 기준).
#   한 문장이 5.0초 + 뒤 여백 0.2초를 먹으면 5.2초가 되므로 경계값을 5.2로 둔다.
MAX_SEG = 5.2        # 한 컷이 화면에 머무는 최대 시간(초) — item duration = seg + XFADE ≈ 6.0초
MIN_SEG = 3.0        # 너무 짧은 컷(플래시) 방지

_CONJ_RE = re.compile(r"(?<=\s)(?=(?:그리고|하지만|그런데|그래서|그러나|또는|혹은|즉|다만)\s)")
_SENT_RE = re.compile(r"(?<=[.!?。…])\s+")
# v2.3.33 — 항목 나열(첫째·둘째·셋째 / 첫 번째·두 번째 / 1.·2. / 1단계·2단계)을
#   각각 별도 장면·컷으로 쪼갠다. 성재님 "첫째.둘째. ..해당사진"
_ENUM_TOKEN = re.compile(
    r"(?:첫째|둘째|셋째|넷째|다섯째|여섯째|일곱째|여덟째|아홉째|열째)"
    r"|(?:첫 번째|두 번째|세 번째|네 번째|다섯 번째|여섯 번째|일곱 번째|여덟 번째|아홉 번째|열 번째)"
    r"|(?:[1-9]\d?\s*(?:단계|번째|번))"
    r"|(?:[1-9]\d?\s*\.(?=\s))"
)
_ENUM_ORD = {
    "첫째": 1, "둘째": 2, "셋째": 3, "넷째": 4, "다섯째": 5,
    "여섯째": 6, "일곱째": 7, "여덟째": 8, "아홉째": 9, "열째": 10,
    "첫 번째": 1, "두 번째": 2, "세 번째": 3, "네 번째": 4, "다섯 번째": 5,
    "여섯 번째": 6, "일곱 번째": 7, "여덟 번째": 8, "아홉 번째": 9, "열 번째": 10,
}


def _clean(txt):
    return re.sub(r"\s+", " ", str(txt or "")).strip()


def _enum_ordinal(label):
    lb = re.sub(r"\s+", " ", str(label or "")).strip()
    if lb in _ENUM_ORD:
        return _ENUM_ORD[lb]
    m = re.match(r"(\d+)", lb)
    return int(m.group(1)) if m else 0


def enum_label(text):
    """문장이 항목 표시로 시작하면 그 라벨(첫째·둘째·1단계…)을 돌려준다."""
    t = str(text or "").lstrip(" \t\n-·•\"'‘“(")
    m = _ENUM_TOKEN.match(t)
    return m.group(0).strip() if m else ""


def split_enumeration(text):
    """대본 한 덩어리를 항목 나열로 쪼갠다 → [{'label','ordinal','text','raw'}].

    첫째·둘째·셋째 / 첫 번째·두 번째 / 1.·2. / 1단계·2단계 / 1번·2번 이 2개 이상 나오면
    항목마다 별도 항목으로 나눈다. 항목이 2개 미만이면 빈 목록.
    """
    t = _clean(text)
    if not t:
        return []
    ms = list(_ENUM_TOKEN.finditer(t))
    if len(ms) < 2:
        return []
    idxs = []
    last_ord = 0
    for m in ms:
        lb = m.group(0).strip()
        o = _enum_ordinal(lb)
        # 번호가 실제로 커지는 흐름만 인정 (문장 속 우연한 '1.' 등 오검출 방지)
        if o > last_ord:
            idxs.append((m, lb, o))
            last_ord = o
    if len(idxs) < 2:
        return []
    out = []
    for k, (m, lb, o) in enumerate(idxs):
        start = 0 if k == 0 else m.start()
        end = idxs[k + 1][0].start() if k + 1 < len(idxs) else len(t)
        raw = t[start:end].strip(" ,.;")
        body = t[m.end():end].strip(" ,.;:")
        if not body and not raw:
            continue
        out.append({"label": lb, "ordinal": o, "text": body or raw, "raw": raw})
    return out


def _sentences_of(text):
    """문장 경계로 나누기 — 단, '1. 의자…' 처럼 번호 나열의 '1.' 뒤에서는 자르지 않는다(v2.3.33)."""
    t = _clean(text)
    prot = re.sub(r"(?:^|(?<=\s))([1-9]\d?)\.(?=\s)", lambda m: m.group(1) + "\u2024", t)
    parts = [p.replace("\u2024", ".").strip() for p in _SENT_RE.split(prot) if p.strip()]
    return parts or [t]


def _starts_enum(text):
    return bool(enum_label(text))


def _text_pieces(text, k):
    """문장 하나를 k 조각으로 — 쉼표·접속부사 경계 우선, 모자라면 어절 경계로 균등.

    v2.3.47 — 글자 수 중간 절단 금지. 예전에는 '특히 50대와 60대분들이 자주 범하' /
    '는 식습관 실수 5가지가 있습니다.' 처럼 단어 중간(범하|는)에서 잘렸고, 그 조각이
    쇼츠 자막으로 그대로 나왔다. 이제는 공백(어절) 경계에서만 나눈다.
    """
    t = _clean(text)
    k = max(1, int(k))
    if k <= 1 or not t:
        return [t] * k
    parts = [p.strip() for p in re.split(r"(?<=[,;])\s+", t) if p.strip()]
    extra = []
    for p in parts:
        bits = [b.strip() for b in _CONJ_RE.split(p) if b.strip()]
        extra.extend(bits or [p])
    parts = extra if len(extra) >= k else parts
    if len(parts) < k:
        words = t.split()
        n = len(words)
        if n <= 1:
            # 한 어절뿐이면 어절 경계가 없다 — 이 경우만 부득이 글자 수로 나눈다
            n = len(t)
            cuts = [t[int(round(i * n / float(k))):int(round((i + 1) * n / float(k)))].strip()
                    for i in range(k)]
            return [c for c in cuts if c] or [t]
        kk = min(k, n)
        pre = [0]
        for w in words:
            pre.append(pre[-1] + len(w))

        def _pos(b):            # words[:b] 의 글자 수(사이 공백 b-1개 포함)
            return pre[b] + max(0, b - 1)

        total = _pos(n)
        bounds = [0]
        for i in range(1, kk):
            lo = bounds[-1] + 1
            hi = n - (kk - i)          # 남은 조각 수만큼 어절을 남긴다
            if lo > hi:
                break
            target = total * i / float(kk)
            best_b = min(range(lo, hi + 1), key=lambda b: (abs(_pos(b) - target), b))
            bounds.append(best_b)
        bounds.append(n)
        out = [" ".join(words[bounds[i]:bounds[i + 1]]) for i in range(len(bounds) - 1)]
        return [c for c in out if c] or [t]
    # 가장 짧은 이웃 둘을 합치며 k조각으로
    while len(parts) > k:
        best_i, best_len = 0, None
        for i in range(len(parts) - 1):
            ln = len(parts[i]) + len(parts[i + 1])
            if best_len is None or ln < best_len:
                best_i, best_len = i, ln
        parts[best_i] = (parts[best_i] + " " + parts[best_i + 1]).strip()
        parts.pop(best_i + 1)
    return parts


def sentence_spans(scene, duration):
    """장면 내레이션 → 문장별 [start, end, text] (0 ~ duration 꽉 채움).

    실측 sentences 가 있으면 그 시간을 쓰고(쉼은 앞 문장에 붙임), 없으면 글자 수로 나눈다.
    """
    d = max(0.2, float(duration or 0.2))
    sens = []
    for s in ((scene or {}).get("sentences") or []):
        if not isinstance(s, dict):
            continue
        try:
            st = float(s.get("start") or 0.0)
            en = float(s.get("end") if s.get("end") is not None else st + 0.4)
        except Exception:
            continue
        tx = _clean(s.get("text"))
        if not tx and en <= st:
            continue
        st = max(0.0, min(d, st))
        en = max(st + 0.05, min(d, en))
        sens.append([st, en, tx])
    if not sens:
        text = _clean((scene or {}).get("text")) or "장면"
        parts = _sentences_of(text) or [text]
        w = [max(2, len(p)) for p in parts]
        tot = float(sum(w)) or 1.0
        acc = 0.0
        for p, x in zip(parts, w):
            dd = d * x / tot
            sens.append([acc, acc + dd, p])
            acc += dd
        if sens:
            sens[-1][1] = d
    # 빈틈/겹침 정리: 첫 문장은 0에서 시작, 문장 사이 쉼은 앞 문장에 붙임
    out = []
    for i, (st, en, tx) in enumerate(sens):
        if i == 0:
            st = 0.0
        else:
            prev_end = out[-1][1]
            if st > prev_end + 0.02:
                out[-1][1] = st
            elif st < prev_end - 0.02:
                st = prev_end
        en = max(st + 0.05, min(d, en))
        if tx or en > st:
            out.append([st, en, tx or "장면"])
    if not out:
        out = [[0.0, d, _clean((scene or {}).get("text")) or "장면"]]
    out[-1][1] = d
    return out


def _split_long_piece(st, en, tx, max_seg):
    """max_seg 보다 긴 문장 하나 → max_seg 이하 조각들 (긴 조각은 다시 균등 분할)."""
    d = en - st
    if d <= max_seg + 1e-6:
        return [[st, en, tx]]
    label = enum_label(tx)
    body = tx
    if label:
        body = tx[len(label):].lstrip(" ,.;:")
        if not body:
            body = tx
    k = int(math.ceil(d / max_seg))
    pieces = _text_pieces(body, k)
    if label and pieces:
        pieces[0] = (label + " " + pieces[0]).strip()
    w = [max(2, len(p)) for p in pieces]
    tot = float(sum(w)) or 1.0
    out, acc = [], st
    for p, x in zip(pieces, w):
        dd = d * x / tot
        out.append([acc, acc + dd, p])
        acc += dd
    out[-1][1] = en
    # 글자 길이가 고르지 않아 max_seg 를 넘는 조각은 반으로 더 쪼갠다
    final = []
    for a, b, p in out:
        if (b - a) > max_seg + 1e-6:
            final.extend(_split_long_piece(a, b, p, max_seg))
        else:
            final.append([a, b, p])
    return final


def scene_cuts(scene, duration=None, gap=0.8, max_seg=MAX_SEG, min_seg=MIN_SEG):
    """장면 하나 → 서브컷 목록 [{index, start, end, seg, text}].

    start/end 는 장면 내레이션 로컬 시간이고, 마지막 컷 end 에는 다음 장면 여백 gap 이 포함된다
    (sum(seg) == duration + gap). 각 seg 는 max_seg 이하.
    """
    d = float(duration if duration is not None else ((scene or {}).get("duration") or 4.0))
    d = max(0.5, d)
    try:
        gap = max(0.0, float(gap or 0.0))
    except Exception:
        gap = 0.0
    max_seg = max(1.2, float(max_seg))
    min_seg = max(0.0, min(float(min_seg), max_seg - 0.5))
    pieces = []
    for st, en, tx in sentence_spans(scene, d):
        items = split_enumeration(tx)
        if len(items) >= 2:
            # v2.3.33 — 항목 나열은 항목마다 별도 조각으로 (문장 안에 붙어 있어도 쪼갠다)
            wts = [max(2, len(it.get("raw") or it.get("text") or "")) for it in items]
            tot = float(sum(wts)) or 1.0
            acc = st
            for it, w0 in zip(items, wts):
                dd = (en - st) * w0 / tot
                piece = list(_split_long_piece(acc, acc + dd, it.get("raw") or it.get("text") or "", max_seg))
                pieces.extend(piece)
                acc += dd
            pieces[-1][1] = en
            continue
        pieces.extend(_split_long_piece(st, en, tx, max_seg))
    if not pieces:
        pieces = [[0.0, d, _clean((scene or {}).get("text")) or "장면"]]

    def fits(a_end, b_start_index, last_index, n_after):
        """합친 조각이 max_seg 안에 드는가 — 마지막 컷이면 gap 도 더해서 확인."""
        ln = a_end - b_start_index
        if last_index:
            ln += gap
        return ln <= max_seg + 1e-6

    changed = True
    while changed and len(pieces) > 1:
        changed = False
        for i in range(len(pieces)):
            ln = pieces[i][1] - pieces[i][0]
            need = min_seg - (gap if i == len(pieces) - 1 else 0.0)
            if ln >= need:
                continue
            # 다음 조각과 합치기 — 단, 다음 조각이 항목 표시(첫째·둘째…)로 시작하면 합치지 않는다
            if i + 1 < len(pieces) and not _starts_enum(pieces[i + 1][2]):
                merged_end = pieces[i + 1][1]
                if fits(merged_end, pieces[i][0], i + 1 == len(pieces) - 1, 1):
                    pieces[i][1] = merged_end
                    pieces[i][2] = (pieces[i][2] + " " + pieces[i + 1][2]).strip()
                    pieces.pop(i + 1)
                    changed = True
                    break
            # 앞 조각에 합치기 — 현재 조각이 항목 표시로 시작하면 앞 항목에 붙이지 않는다
            if i > 0 and not _starts_enum(pieces[i][2]):
                if fits(pieces[i][1], pieces[i - 1][0], i == len(pieces) - 1, 0):
                    pieces[i - 1][1] = pieces[i][1]
                    pieces[i - 1][2] = (pieces[i - 1][2] + " " + pieces[i][2]).strip()
                    pieces.pop(i)
                    changed = True
                    break
    # 혹시 남은 max_seg 초과 조각은 다시 균등 분할
    fixed = []
    for st, en, tx in pieces:
        if (en - st) > max_seg - (gap if False else 0.0) + 1e-6 and (en - st) > max_seg + 1e-6:
            fixed.extend(_split_long_piece(st, en, tx, max_seg))
        else:
            fixed.append([st, en, tx])
    pieces = fixed
    # 마지막 컷 + gap 이 max_seg 를 넘으면 마지막 조각을 두 개로
    if len(pieces) == 1 and (pieces[0][1] - pieces[0][0] + gap) > max_seg + 1e-6:
        a, b = pieces[0][0], pieces[0][1]
        mid = a + (b - a) / 2.0
        k2 = _text_pieces(pieces[0][2], 2)
        pieces = [[a, mid, k2[0]], [mid, b, k2[-1]]]
    elif len(pieces) >= 2 and (pieces[-1][1] - pieces[-1][0] + gap) > max_seg + 1e-6 \
            and not _starts_enum(pieces[-1][2]):
        st, en, tx = pieces[-1]
        mid = st + (en - st) / 2.0
        k2 = _text_pieces(tx, 2)
        pieces[-1] = [st, mid, k2[0]]
        pieces.append([mid, en, k2[-1]])
    segs = []
    for i, (st, en, tx) in enumerate(pieces):
        e = min(en, d)
        segs.append({"index": i, "start": round(st, 3), "end": round(e, 3),
                     "seg": round(max(0.1, e - st), 3), "text": _clean(tx)})
    # 문장 하나도 안 남을 만큼 짧은 장면은 통째로 1컷
    if not segs:
        segs = [{"index": 0, "start": 0.0, "end": round(d, 3), "seg": round(d, 3),
                 "text": _clean((scene or {}).get("text")) or "장면"}]
    if gap > 0:
        segs[-1]["end"] = round(segs[-1]["end"] + gap, 3)
        segs[-1]["seg"] = round(segs[-1]["end"] - segs[-1]["start"], 3)
    return segs


def rebase_cues(cues, seg, xfade=XFADE, item_dur=None):
    """장면 로컬 자막 cue 목록 → 서브컷 로컬 시간으로 옮긴다.

    컷 전체에 걸친 cue(워터마크·챕터 배지 등)는 컷 안에서 이어지도록 끝까지 유지한다.
    """
    st0, en0 = float(seg["start"]), float(seg["end"])
    item_dur = float(item_dur or (float(seg["seg"]) + float(xfade)))
    out = []
    for c in (cues or []):
        try:
            cs = float(c.get("start") or 0.0)
            ce = float(c.get("end") if c.get("end") is not None else cs + 0.5)
        except Exception:
            continue
        if ce <= st0 + 0.01 or cs >= en0 - 0.01:
            continue
        a, b = max(cs, st0), min(ce, en0)
        if b - a < 0.05:
            continue
        nc = dict(c)
        nc["start"] = round(max(0.0, a - st0), 3)
        spans_all = (cs <= st0 + 0.1 and ce >= en0 - 0.1)
        if spans_all and en0 < 1e9:
            nc["end"] = round(max(nc["start"] + 0.05, item_dur - 0.05), 3)
        else:
            nc["end"] = round(max(nc["start"] + 0.05, b - st0), 3)
        out.append(nc)
    return out


def items_for_scene(item, segs, xfade=XFADE):
    """원래 장면 scene_plan 항목 1개 → 서브컷 항목 여러 개 (duration·cues 재계산)."""
    item = dict(item or {})
    cues = list(item.get("cues") or [])
    out = []
    for seg in (segs or []):
        it = {k: v for k, v in item.items() if k != "cues"}
        it["duration"] = round(float(seg["seg"]) + float(xfade), 3)
        it["cues"] = rebase_cues(cues, seg, xfade, it["duration"])
        it["part"] = int(seg.get("index") or 0)
        it["seg"] = float(seg["seg"])
        it["text"] = seg.get("text") or ""
        out.append(it)
    return out


def consecutive_duplicates(items, key="image"):
    """바로 앞 컷과 같은 이미지 경로인 컷 번호 목록 (0-based)."""
    out = []
    prev = None
    for i, it in enumerate(items or []):
        p = str((it or {}).get(key) or "")
        if prev is not None and p and p == prev:
            out.append(i)
        prev = p
    return out


def report(items):
    """컷 통계 — 로그·검수·회귀 시험용."""
    durs, segs = [], []
    for it in (items or []):
        it = it or {}
        try:
            d = float(it.get("duration") or 0.0)
        except Exception:
            d = 0.0
        seg = it.get("seg")
        try:
            seg = float(seg) if seg is not None else max(0.0, d - XFADE)
        except Exception:
            seg = max(0.0, d - XFADE)
        durs.append(d)
        segs.append(seg)
    dupes = consecutive_duplicates(items)
    return {"cuts": len(items or []),
            "maxSeg": round(max(segs), 3) if segs else 0.0,
            "avgSeg": round(sum(segs) / float(len(segs)), 3) if segs else 0.0,
            "maxShot": round(max(durs), 3) if durs else 0.0,
            "dupes": len(dupes), "dupeScenes": dupes}
