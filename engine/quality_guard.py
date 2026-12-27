# -*- coding: utf-8 -*-
"""v2.3.56 — 🧹 자동 문지기: 백지·단색 컷 차단(렌더 전·후) + 미디어 중복·재사용 점검.

성재님 2026-12-27 — `zR2Jts0HWko`(r2 · v2.3.54) 모바일 캡처:
  · `07/192`·`08/192` 컷이 **흰 백지** — 사진을 못 구한 컷의 폴백이 photo 타입 슬라이드를
    사진 없이 그려 `_draw_photo` → 빈 카드만 남긴 버그(health.expand_cuts).
  · 같은 편에 **딴 주제(지하철 터널·폭우·배수)** 와 **침대·기상** 사진이 섞임.
  · `"같은사진은 쓰지마"` — 한 편 안 중복 0 + 이전 편에서 쓴 실사 스톡 ID 재사용 차단.

이 모듈은 순수 계산만 둔다(네트워크·서버 없음):
  ①  `blank_report(im)` / `is_blank_image(path)` — 내부 영역 표준편차 극저 · 순백/순흑 비율 과다 판정
  ②  `blank_cuts(records)` — 렌더된 컷 목록에서 백지·단색 컷 찾기(업로드 전 게이트용)
  ③  `video_blank_samples(video_path, ...)` — 렌더 후 최종 본편.mp4 에서 n프레임 샘플 점검
  ④  `media_dedupe_report(records, used_keys)` — 한 편 내 중복(자산 ID·URL·파일 해시·유사도)
      + 이전 편에서 쓴 실사 스톡 ID 재사용 점검(채널별 used_media 이력 기준)
"""
import hashlib
import math
import os

# ---- 백지·단색 판정 기준 (내부 영역만 본다 — 좌상단 배지·우상단 번호 칩은 제외) ----
CENTRE_BOX = (0.15, 0.28, 0.85, 0.72)      # x0, y0, x1, y1 (비율) — 배지·번호 칩·카드 테두리 밖
WHITE_LEVEL = 245                          # 이 값 이상을 '순백' 픽셀로 본다
BLACK_LEVEL = 10                           # 이 값 이하를 '순흑' 픽셀로 본다
WHITE_RATIO_MAX = 0.985                    # 내부 영역의 98.5% 이상이 순백이면 백지
BLACK_RATIO_MAX = 0.985
FLAT_STD = 4.0                             # 표준편차가 이보다 작으면 '단색'
HIGH_MEAN = 236.0                          # 단색이면서 이만큼 밝으면 백지
LOW_MEAN = 18.0                            # 단색이면서 이만큼 어두우면 흑지
SAMPLE_W, SAMPLE_H = 64, 36


def _centre_crop(im):
    w, h = im.size
    x0 = int(w * CENTRE_BOX[0])
    y0 = int(h * CENTRE_BOX[1])
    x1 = max(x0 + 1, int(w * CENTRE_BOX[2]))
    y1 = max(y0 + 1, int(h * CENTRE_BOX[3]))
    return im.crop((x0, y0, x1, y1))


def blank_report(im):
    """PIL 이미지 1장 → {"blank", "reason", "mean", "std", "whiteRatio", "blackRatio"}.

    내부 영역(가운데 84%×60%)을 64×36 으로 줄여 밝기 분포를 본다.
      · 순백/순흑 비율이 98.5% 이상 → 백지/흑지
      · 표준편차 < 4 이면서 평균이 236 이상(백지)·18 이하(흑지) → 단색 백지/흑지
    """
    out = {"blank": False, "reason": "", "mean": 0.0, "std": 0.0,
           "whiteRatio": 0.0, "blackRatio": 0.0}
    try:
        from PIL import Image
        if im is None:
            out.update(blank=True, reason="missing")
            return out
        g = _centre_crop(im.convert("L")).resize((SAMPLE_W, SAMPLE_H), Image.BILINEAR)
        hist = g.histogram()
        total = float(sum(hist) or 1)
        mean = sum(i * n for i, n in enumerate(hist)) / total
        var = sum(((i - mean) ** 2) * n for i, n in enumerate(hist)) / total
        std = math.sqrt(max(0.0, var))
        white = sum(hist[WHITE_LEVEL + 1:]) / total
        black = sum(hist[:BLACK_LEVEL + 1]) / total
        out.update(mean=round(mean, 2), std=round(std, 2),
                   whiteRatio=round(white, 4), blackRatio=round(black, 4))
        if white >= WHITE_RATIO_MAX:
            out.update(blank=True, reason="white-ratio")
        elif black >= BLACK_RATIO_MAX:
            out.update(blank=True, reason="black-ratio")
        elif std < FLAT_STD and mean >= HIGH_MEAN:
            out.update(blank=True, reason="white-flat")
        elif std < FLAT_STD and mean <= LOW_MEAN:
            out.update(blank=True, reason="black-flat")
    except Exception as ex:
        out["error"] = str(ex)[:120]
    return out


def is_blank_pil(im):
    """PIL 이미지가 백지·단색인가 (빠른 판정)."""
    return bool(blank_report(im).get("blank"))


def blank_report_path(path):
    """파일 경로 → blank_report. 파일이 없거나 못 읽으면 백지 취급."""
    p = str(path or "")
    if not p or not os.path.isfile(p):
        return {"blank": True, "reason": "missing", "path": p,
                "mean": 0.0, "std": 0.0, "whiteRatio": 0.0, "blackRatio": 0.0}
    try:
        from PIL import Image
        with Image.open(p) as im:
            im.load()
            rep = blank_report(im)
    except Exception as ex:
        return {"blank": True, "reason": "unreadable: %s" % str(ex)[:60], "path": p,
                "mean": 0.0, "std": 0.0, "whiteRatio": 0.0, "blackRatio": 0.0}
    rep["path"] = p
    return rep


def is_blank_image(path):
    return bool(blank_report_path(path).get("blank"))


def blank_cuts(records, key="path", limit=30):
    """렌더된 컷 목록 → 백지·단색 컷 목록.

    records: [{"path": ..., "cut_no": ..., "scene": ..., "text": ...}, ...]
    반환: {"count": n, "checked": n, "cuts": [{"cut":..,"scene":..,"path":..,"reason":..}]}
    """
    cuts = []
    rows = list(records or [])
    for i, rec in enumerate(rows):
        if not isinstance(rec, dict):
            continue
        p = rec.get(key) or rec.get("photo_path") or rec.get("path") or ""
        rep = blank_report_path(p)
        if not rep.get("blank"):
            continue
        cuts.append({"cut": int(rec.get("cut_no") or (i + 1)),
                     "scene": int(rec.get("scene") or 0) + 1 if rec.get("scene") is not None else 0,
                     "path": str(p), "reason": str(rep.get("reason") or ""),
                     "text": str(rec.get("text") or "")[:60]})
        if len(cuts) >= int(limit):
            break
    return {"count": len(cuts), "checked": len(rows), "cuts": cuts}


# ------------------------------------------------------------------ 렌더 후 최종 샘플
def video_blank_samples(video_path, ffmpeg=None, n=12, duration=None, log=None, limit=30):
    """렌더된 본편.mp4 에서 n프레임을 균등 샘플링해 백지·단색 프레임을 센다.

    반환: {"count": n_blank, "checked": n, "times": [...], "cuts": [...]}
    ffmpeg 가 없으면 checked=0 (판정 못 함 — 차단하지 않는다).
    """
    out = {"count": 0, "checked": 0, "times": [], "cuts": []}
    try:
        import subprocess
        import tempfile
        if not video_path or not os.path.isfile(video_path):
            return out
        ff = str(ffmpeg or "")
        if not ff or not os.path.isfile(ff):
            try:
                from . import util as _util
                ff, _fp = _util.find_ffmpeg(lambda *_: None)
            except Exception:
                ff = ""
        if not ff:
            return out
        dur = float(duration or 0.0)
        if dur <= 0:
            try:
                from . import util as _util
                dur = float(_util.probe_duration(video_path) or 0.0)
            except Exception:
                dur = 0.0
        if dur <= 0:
            return out
        n = max(3, int(n or 12))
        tmp_dir = tempfile.mkdtemp(prefix="hm_blank_")
        times = [round(dur * (i + 0.5) / float(n), 2) for i in range(n)]
        for t in times:
            fp = os.path.join(tmp_dir, "s_%05.1f.jpg" % t)
            try:
                subprocess.run([ff, "-v", "error", "-y", "-ss", "%.2f" % t, "-i", video_path,
                                "-frames:v", "1", "-vf", "scale=320:-2", fp],
                               capture_output=True, timeout=30)
            except Exception:
                continue
            if not os.path.isfile(fp):
                continue
            rep = blank_report_path(fp)
            out["checked"] += 1
            if rep.get("blank"):
                out["times"].append(t)
                if len(out["cuts"]) < int(limit):
                    out["cuts"].append({"t": t, "reason": rep.get("reason") or "",
                                        "mean": rep.get("mean"), "std": rep.get("std")})
        out["count"] = len(out["times"])
        try:
            for fn in os.listdir(tmp_dir):
                try:
                    os.remove(os.path.join(tmp_dir, fn))
                except Exception:
                    pass
            os.rmdir(tmp_dir)
        except Exception:
            pass
    except Exception as ex:
        out["error"] = str(ex)[:120]
    return out


# ------------------------------------------------------------------ 중복·재사용 미디어
def _norm_url(u):
    return str(u or "").strip().split("?")[0].split("#")[0].strip().lower()


def _file_hash(path):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def _ahash(path):
    """8×8 평균 해시(유사 구도 점검용) — 실패하면 빈 문자열."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            g = im.convert("L").resize((8, 8), Image.BILINEAR)
            vals = list(g.getdata())
        avg = sum(vals) / float(len(vals) or 1)
        return "".join("1" if v >= avg else "0" for v in vals)
    except Exception:
        return ""


def _ham(a, b):
    if not a or not b or len(a) != len(b):
        return 99
    return sum(1 for x, y in zip(a, b) if x != y)


def media_dedupe_report(records, used_keys=None):
    """한 편 내 중복 + 이전 편에서 쓴 실사 스톡 ID 재사용 점검.

    · 같은 편 중복: 자산 ID·정규화 URL·파일 해시(sha1) 가 컷 2개 이상에서 겹치면 중복.
    · 이전 편 재사용: used_keys({"id:123", "url:https://…"}) 와 겹치면 재사용(자동 차단 대상).
    · 유사 구도: 8×8 평균 해시 해밍거리 ≤ 2 인 쌍은 warning(similarCount)으로만 기록.
    · AI 설명 그림(asset_kind == "ai_explain")은 스톡이 아니라 제외한다
      (같은 편 재제작 시 ai_cut_*.jpg 재사용 검토는 별도).
    반환: {"dupCount", "reuseCount", "similarCount", "duplicates": [...], "reused": [...],
           "similar": [...], "checked": n}
    """
    used_keys = set(str(k) for k in (used_keys or []))
    seen = {}
    hashes = {}
    ahash = {}
    dup, reuse, similar = [], [], []
    checked = 0
    for i, rec in enumerate(records or []):
        if not isinstance(rec, dict):
            continue
        if rec.get("ai_explain") or str(rec.get("asset_kind") or "") == "ai_explain":
            continue
        keys = []
        for k in ("asset_id", "photo_id", "photo_asset_id", "video_asset_id", "id"):
            v = rec.get(k)
            if v is not None and str(v).strip() != "":
                keys.append("id:" + str(v).strip())
        for k in ("photo_url", "video_url", "asset_url", "url"):
            u = _norm_url(rec.get(k))
            if u:
                keys.append("url:" + u)
        keys = [k for j, k in enumerate(keys) if k not in keys[:j]]
        if not keys:
            continue
        checked += 1
        cut_no = int(rec.get("cut_no") or (i + 1))
        scene = rec.get("scene")
        for k in keys:
            if k in seen and seen[k] != cut_no:
                dup.append({"cut": cut_no, "first": seen[k], "key": k,
                            "scene": (int(scene) + 1) if scene is not None else 0})
            else:
                seen.setdefault(k, cut_no)
            if k in used_keys:
                reuse.append({"cut": cut_no, "key": k,
                              "scene": (int(scene) + 1) if scene is not None else 0})
        p = str(rec.get("photo_path") or rec.get("path") or "")
        if p and os.path.isfile(p):
            h = _file_hash(p)
            if h:
                if h in hashes and hashes[h] != cut_no:
                    dup.append({"cut": cut_no, "first": hashes[h], "key": "sha1:" + h[:12],
                                "scene": (int(scene) + 1) if scene is not None else 0})
                hashes.setdefault(h, cut_no)
            ah = _ahash(p)
            if ah:
                for first_cut, first_h in ahash.items():
                    if first_cut != cut_no and _ham(ah, first_h) <= 2:
                        similar.append({"cut": cut_no, "first": first_cut,
                                        "distance": _ham(ah, first_h)})
                        break
                ahash.setdefault(cut_no, ah)
    return {"dupCount": len(dup), "reuseCount": len(reuse), "similarCount": len(similar),
            "duplicates": dup[:30], "reused": reuse[:30], "similar": similar[:30],
            "checked": checked}


# ================================================================== v2.3.57 — ④ 첫 15초 이탈 방지 게이트
FIRST15_SEC = 15.0
TWIST_WORDS = ("반전", "실제로는", "사실은", "그런데", "하지만", "다들", "통념", "알고 보면",
               "정말", "진짜", "의외로", "사실", "않습니다", "아닙니다", "인 줄 알았")
_QUESTION_WORDS = ("?", "？", "까요", "나요", "일까", "을까", "인가요", "던가요")


def first15_report(scene_plan=None, scenes=None, records=None, window_sec=FIRST15_SEC,
                   xfade=0.8):
    """첫 15초 안에 ① 질문 ② 반전 훅 ③ 대표 단면·핵심 컷 이 있는지 자동 점검.

    · scene_plan(scene_plan) 과 scenes(대사·text) 로 첫 window_sec 초에 해당하는 장면을 고른다.
    · records(scene_images) 에서 그 장면 컷들(또는 cut_no 1) 중 AI 설명 그림·도면·첫 컷을 대표 컷으로 본다.
    반환: {ok, windowSec, scenes, seconds, question, twist, twistHits, keyCut, keyCutTypes,
           cuts, issues[], line}
    """
    rows_plan = list(scene_plan or [])
    rows_sc = list(scenes or [])
    recs = [r for r in (records or []) if isinstance(r, dict)]
    secs, n_sc, acc = [], 0, 0.0
    for i, sc in enumerate(rows_plan):
        dur = float((sc or {}).get("duration") or 0.0)
        acc += max(0.0, dur - (float(xfade) if i else 0.0))
        secs.append(round(acc, 2))
        n_sc += 1
        if acc >= float(window_sec):
            break
    if not n_sc:
        n_sc = min(len(rows_sc), 2) if rows_sc else 0
    text_blob = " ".join(str((s or {}).get("text") or "") for s in rows_sc[:max(1, n_sc)])
    question = any(w in text_blob for w in _QUESTION_WORDS)
    twist_hits = [w for w in TWIST_WORDS if w and w in text_blob]
    twist = bool(twist_hits)
    # 첫 15초 컷: scene < n_sc (0-기반) 또는 첫 컷(cut_no 1)
    cut_rows = []
    for r in recs:
        try:
            sc_i = int(r.get("scene"))
        except Exception:
            sc_i = 999
        try:
            cno = int(r.get("cut_no") or 0)
        except Exception:
            cno = 0
        if sc_i < n_sc or cno == 1:
            cut_rows.append(r)
    key_types = []
    for r in cut_rows:
        if r.get("ai_explain"):
            key_types.append("ai_explain")
        elif str(r.get("kind") or "") in ("diagram", "hook"):
            key_types.append(str(r.get("kind")))
        elif int(r.get("cut_no") or 0) == 1:
            key_types.append("first-cut")
    key_types = list(dict.fromkeys(key_types))
    key_cut = bool(key_types)
    issues = []
    if not question:
        issues.append("질문 없음 — 첫 15초에 반전 질문을 넣어 주세요")
    if not twist:
        issues.append("반전 훅 없음 — 통념을 뒤집는 한 마디가 필요합니다")
    if not key_cut:
        issues.append("대표 단면·핵심 컷 없음 — 첫 15초에 대표 단면·핵심 컷이 필요합니다")
    ok = not issues
    return {"ok": ok, "windowSec": float(window_sec), "scenes": n_sc,
            "seconds": secs[-1] if secs else 0.0, "question": bool(question),
            "twist": bool(twist), "twistHits": twist_hits[:4], "keyCut": bool(key_cut),
            "keyCutTypes": key_types[:4], "cuts": len(cut_rows), "issues": issues,
            "text": text_blob[:180],
            "line": ("첫 15초 게이트 ✓ — 질문·반전 훅·대표 컷 모두 있음" if ok else
                     "⚠ [첫 15초 게이트] " + " · ".join(issues))}
