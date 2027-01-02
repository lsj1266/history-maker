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
import re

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
        scene_no = (int(scene) + 1) if scene is not None else 0
        # v2.3.91 — 같은 자산이 id·url·sha1 세 키로 세 번 세어지던 것(51건 = 17컷×3)을 컷 단위 1건으로 센다
        dup_first, dup_key = None, ""
        reuse_key = ""
        for k in keys:
            if k in seen and seen[k] != cut_no:
                if dup_first is None:
                    dup_first, dup_key = seen[k], k
            else:
                seen.setdefault(k, cut_no)
            if k in used_keys and not reuse_key:
                reuse_key = k
        p = str(rec.get("photo_path") or rec.get("path") or "")
        if p and os.path.isfile(p):
            h = _file_hash(p)
            if h:
                if h in hashes and hashes[h] != cut_no:
                    if dup_first is None:
                        dup_first, dup_key = hashes[h], "sha1:" + h[:12]
                hashes.setdefault(h, cut_no)
            ah = _ahash(p)
            if ah:
                for first_cut, first_h in ahash.items():
                    if first_cut != cut_no and _ham(ah, first_h) <= 2:
                        similar.append({"cut": cut_no, "first": first_cut,
                                        "distance": _ham(ah, first_h)})
                        break
                ahash.setdefault(cut_no, ah)
        if dup_first is not None:
            dup.append({"cut": cut_no, "first": dup_first, "key": dup_key, "scene": scene_no})
        if reuse_key:
            reuse.append({"cut": cut_no, "key": reuse_key, "scene": scene_no})
    return {"dupCount": len(dup), "reuseCount": len(reuse), "similarCount": len(similar),
            "duplicates": dup[:30], "reused": reuse[:30], "similar": similar[:30],
            "checked": checked}


# ================================================================== v2.3.57 — ④ 첫 15초 이탈 방지 게이트
FIRST15_SEC = 15.0
TWIST_WORDS = ("반전", "실제로는", "사실은", "그런데", "하지만", "다들", "통념", "알고 보면",
               "정말", "진짜", "의외로", "사실", "않습니다", "아닙니다", "인 줄 알았")
_QUESTION_WORDS = ("?", "？", "까요", "나요", "일까", "을까", "인가요", "던가요")


def first15_report(scene_plan=None, scenes=None, records=None, window_sec=FIRST15_SEC,
                   xfade=0.8, mode="", preset=""):
    """첫 15초 안에 ① 질문 ② 반전 훅 ③ 대표 단면·핵심 컷 이 있는지 자동 점검.

    · scene_plan(scene_plan) 과 scenes(대사·text) 로 첫 window_sec 초에 해당하는 장면을 고른다.
    · records(scene_images) 에서 그 장면 컷들(또는 cut_no 1) 중 AI 설명 그림·도면·첫 컷을 대표 컷으로 본다.
    · v2.3.78 — story(현대 인생사연) 모드: 단면도 검사 조건을 빼고, 사연 훅(대사·숫자·갈등)으로만 점검한다.
    반환: {ok, windowSec, scenes, seconds, question, twist, twistHits, keyCut, keyCutTypes,
           cuts, issues[], line}
    """
    story_mode = False
    try:
        from . import story as _story_mod
        story_mode = _story_mod.is_story(mode)
    except Exception:
        story_mode = str(mode or "").strip().lower() == "story"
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
    if story_mode:
        # v2.3.78 — 사연 모드: 단면도 검사 없음. 첫 15초에 대사·숫자·갈등 훅이 있으면 통과
        has_num = bool(re.search(r"\d|[영일이삼사오육칠팔구십백천만억]+\s*(?:원|만|억|년|살|세|개월|일|명|번)",
                                 text_blob))
        has_quote = bool(re.search(r"[\"“”「『'][^\"“”「』』\n]{2,}[\"“”」』']", text_blob))
        has_conflict = any(w in text_blob for w in (
            "퇴직금", "돈", "빚", "병원", "수술", "쓰러", "돌아가", "유언", "상속", "장례", "소송",
            "이혼", "파산", "빼앗", "속았", "후회", "떠났", "몰랐", "그날", "새벽", "집", "자식",
            "아들", "딸", "며느리", "사위", "아내", "남편"))
        hook_ok = bool(question or twist or has_num or has_quote or has_conflict)
        twist = bool(twist or has_num or has_quote or has_conflict)
        if not hook_ok:
            issues.append("첫 15초 사연 훅 없음 — 대사·숫자·갈등 중 하나로 시작해 주세요")
        return {"ok": not issues, "windowSec": float(window_sec), "scenes": n_sc,
                "seconds": secs[-1] if secs else 0.0, "question": bool(question),
                "twist": bool(twist), "twistHits": twist_hits[:4], "keyCut": False,
                "keyCutTypes": [], "cuts": len(cut_rows), "issues": issues,
                "text": text_blob[:180], "mode": "story",
                "line": ("첫 15초 게이트 ✓ — 사연 훅(대사·숫자·갈등) 있음" if not issues else
                         "⚠ [첫 15초 게이트] " + " · ".join(issues))}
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


# ================================================================== v2.3.60 — '밑에 깔린 실제 원본 그림' 반복 가드
# 성재님 2026-12-27 `"같은사진만반복돼"` (엘리베이터 1호 11:00 · 217컷 = AI 설명 그림 28장 + 카드 189컷).
#   전에는 uniqueImageCount 가 **렌더된 컷 PNG**(cut_001_01.png … 카드마다 다른 글자)를 세어 217장 고유로 통과했다.
#   정작 밑에 깔린 원본 그림(AI 설명 그림·실사 사진 파일)은 28장뿐이었고 11분에 늘어뜨려 ~23.5초마다 1장 꼴이었다.
# → 렌더 결과(path)가 아니라 **원본 그림 파일의 해시/이름(photo_path)** 으로 다시 센다.
#   글자 카드·도표(원본 사진 없음)는 원본 그림 수에서 뺀다.
SOURCE_PATH_KEYS = ("photo_path", "ai_path", "source_path", "src_path")


def _source_image_key(rec):
    """컷 기록 1개 → 밑에 깔린 실제 원본 그림 열쇠("sha1:…" 또는 "name:파일명"). 카드·도표면 ""."""
    if not isinstance(rec, dict):
        return ""
    kind = str(rec.get("kind") or "")
    is_photo = bool(rec.get("photo")) or kind == "photo" or bool(rec.get("ai_explain"))
    if not is_photo:
        return ""
    p = ""
    for k in SOURCE_PATH_KEYS:
        v = str(rec.get(k) or "").strip()
        if v:
            p = v
            break
    if not p:
        # 원본 경로가 없으면 자산 id·url 로, 그것도 없으면 사람이 준 경로가 'cut_' 렌더물이 아닐 때만
        url = _norm_url(rec.get("photo_url") or rec.get("asset_url") or rec.get("url"))
        aid = str(rec.get("photo_asset_id") or rec.get("ai_asset_id") or rec.get("asset_id") or "").strip()
        if rec.get("ai_explain") and aid:
            return "id:" + aid
        if url:
            return "url:" + url
        if aid and not aid.startswith("ai_"):
            return "id:" + aid
        p = str(rec.get("path") or "").strip()
        if p and os.path.basename(p).lower().startswith(("cut_", "scene_")):
            return ""                      # 렌더된 컷 PNG 는 원본이 아니다
    if not p:
        return ""
    if os.path.isfile(p):
        h = _file_hash(p)
        if h:
            return "sha1:" + h[:12]
    base = os.path.basename(p).lower()
    return ("name:" + base) if base else ""


# ================================================================== v2.3.65 — 지각 해시(dHash · aHash)
# 성재님 2026-12-28 `"올린영상 반복사진이 있어"` — 바이트(SHA1)가 조금 달라도 '같은 그림처럼 보이는'
#   AI 설명 그림·실사 사진이 서로 다른 그림으로 세어져 반복 가드를 통과했다.
#   → 표준 라이브러리 + Pillow 만으로 64비트 dHash(차이 해시) · aHash(평균 해시) 를 계산해
#      해밍거리가 가까우면(같은 그림처럼 보임) 같은 원본으로 묶는다(유료 API 0원).
PERCEPTUAL_DHASH_MAX = 8       # 64비트 dHash 다른 비트 수 이하 → 시각적으로 같은 그림
PERCEPTUAL_AHASH_MAX = 2       # 64비트 aHash 다른 비트 수 이하 → 시각적으로 같은 그림
_PHASH_MEMO = {}


def _phash_raw(path):
    """파일 → (dhash_hex16, ahash_hex16, std) — 단색·읽기 실패면 ('', '', std)."""
    try:
        from PIL import Image
        import math
        with Image.open(path) as im:
            g8 = im.convert("L").resize((8, 8), Image.BILINEAR)
            vals = list(g8.get_flattened_data() if hasattr(g8, "get_flattened_data") else g8.getdata())
            if len(vals) != 64:
                return "", "", 0.0
            mean = sum(vals) / 64.0
            var = sum((v - mean) ** 2 for v in vals) / 64.0
            std = math.sqrt(max(0.0, var))
            if std < FLAT_STD:
                return "", "", round(std, 2)          # 단색(빈 카드·시험용 고체)은 지각 비교 제외
            ah = 0
            for v in vals:
                ah = (ah << 1) | (1 if v >= mean else 0)
            g9 = im.convert("L").resize((9, 8), Image.LANCZOS)
            px = list(g9.get_flattened_data() if hasattr(g9, "get_flattened_data") else g9.getdata())
            dh = 0
            for y in range(8):
                row = px[y * 9:(y + 1) * 9]
                for x in range(8):
                    dh = (dh << 1) | (1 if row[x] > row[x + 1] else 0)
            return "%016x" % dh, "%016x" % ah, round(std, 2)
    except Exception:
        return "", "", 0.0


def perceptual_info(path):
    """파일 → {dhash, ahash, std, flat, path} — 64비트 지각 해시(메모 캐시). 실패면 {}."""
    p = str(path or "")
    if not p or not os.path.isfile(p):
        return {}
    try:
        st = os.stat(p)
        memo_key = (os.path.abspath(p), int(st.st_mtime), int(st.st_size))
    except Exception:
        memo_key = (os.path.abspath(p), 0, 0)
    if memo_key in _PHASH_MEMO:
        return dict(_PHASH_MEMO[memo_key])
    dh, ah, std = _phash_raw(p)
    out = {"dhash": dh, "ahash": ah, "std": std, "flat": not (dh and ah), "path": p}
    if len(_PHASH_MEMO) > 4000:
        _PHASH_MEMO.clear()
    _PHASH_MEMO[memo_key] = dict(out)
    return out


def _hex_ham(a, b):
    try:
        return bin(int(str(a), 16) ^ int(str(b), 16)).count("1")
    except Exception:
        return 99


def perceptual_distance(a, b):
    """두 perceptual_info → (dHash 해밍거리, aHash 해밍거리). 없으면 (99, 99)."""
    a = a or {}
    b = b or {}
    if not a.get("dhash") or not b.get("dhash"):
        return 99, 99
    return _hex_ham(a.get("dhash"), b.get("dhash")), _hex_ham(a.get("ahash"), b.get("ahash"))


def perceptual_same(a, b, dhash_max=None, ahash_max=None):
    """두 perceptual_info 가 시각적으로 같은 그림인가 (dHash ≤ 8 또는 aHash ≤ 4 · 단색 제외)."""
    a = a or {}
    b = b or {}
    if a.get("flat") or b.get("flat"):
        return False
    if not a.get("dhash") or not b.get("dhash"):
        return False
    dm = PERCEPTUAL_DHASH_MAX if dhash_max is None else int(dhash_max)
    am = PERCEPTUAL_AHASH_MAX if ahash_max is None else int(ahash_max)
    dh, ah = perceptual_distance(a, b)
    return dh <= dm or ah <= am


def perceptual_duplicate_report(records, key="photo_path", dhash_max=None, ahash_max=None):
    """컷 목록 → 지각 해시가 같은(비슷하게 생긴) 원본 그림 그룹.

    반환: {checked, groups: [{first, cuts: [..], dHash, aHash, path}], duplicateCuts: [..], count}
    단색·빈 그림·읽기 실패는 세지 않는다.
    """
    rows = [r for r in (records or []) if isinstance(r, dict)]
    seen = {}                      # (path abs) → info
    groups = []                    # [{first_cut, info, path, cuts: [{cut, dHash, aHash}]}]
    dup_cuts = []
    checked = 0
    for i, r in enumerate(rows):
        p = str(r.get(key) or r.get("ai_path") or r.get("source_path") or "")
        if not p:
            p = str(r.get("photo_path") or "")
        if not p or not os.path.isfile(p):
            continue
        cut_no = int(r.get("cut_no") or (i + 1)) if str(r.get("cut_no") or "").isdigit() or r.get("cut_no") else (i + 1)
        info = seen.get(p) or perceptual_info(p)
        seen[p] = info
        if info.get("flat"):
            continue
        checked += 1
        hit = None
        for g in groups:
            if perceptual_same(info, g["info"], dhash_max=dhash_max, ahash_max=ahash_max):
                hit = g
                break
        if hit is None:
            groups.append({"first": cut_no, "info": info, "path": p, "cuts": []})
        else:
            dh, ah = perceptual_distance(info, hit["info"])
            hit["cuts"].append({"cut": cut_no, "dHash": dh, "aHash": ah})
            dup_cuts.append({"cut": cut_no, "first": hit["first"], "dHash": dh, "aHash": ah})
    out_groups = [{"first": g["first"], "cuts": g["cuts"], "path": g["path"]}
                  for g in groups if g["cuts"]]
    return {"checked": checked, "groups": out_groups, "duplicateCuts": dup_cuts,
            "count": len(dup_cuts)}


def source_image_report(records, scene_count=None, no_stock=False, curiosity=None):
    """컷 목록 → '밑에 깔린 실제 원본 그림' 기준 반복·커버리지 점검 (v2.3.60).

    · uniqueSourceImageCount   : 서로 다른 원본 그림(파일 해시/이름) 수
    · repeatedSourceImageCount : 이미 쓴 원본 그림을 다시 쓴 컷 수 (사진 컷 - 고유 그림)
    · maxConsecutiveSameSource : 사진 컷(카드·도표는 건너뛰고)을 순서대로 이었을 때 같은 원본이 연달아 나온 최대 길이
    · sourceImageSceneCount    : 원본 그림이 하나라도 있는 장면 수 · sourceSceneCoverage = 그 비율
    차단(blocked):
      ① maxConsecutiveSameSource > 2  — 같은 원본 그림이 연속 3컷 이상
      ② no_stock(무료 스톡 0%) 이고 curiosity(일상·도시 원리: 장면 <= 그림 수 1:1) 일 때
         · uniqueSourceImageCount < sceneCount * 0.8  (그림이 장면 수에 못 미침)
         · sourceSceneCoverage < 0.8                  (그림이 없는 장면이 20% 넘음)
    """
    rows = [r for r in (records or []) if isinstance(r, dict)]
    # 컷 번호가 있으면 그 순서로 (원래 목록도 컷 순서지만 시험·정렬 안전)
    try:
        if any(int(r.get("cut_no") or 0) for r in rows):
            rows = sorted(rows, key=lambda r: int(r.get("cut_no") or 0))
    except Exception:
        pass
    keys = []                              # (cut_no, scene, key, path)
    graph_scenes = set()                   # v2.3.72 — 0원 도면·시각화 그래픽으로 채운 장면
    for i, r in enumerate(rows):
        if r.get("narration_graphic") or str(r.get("asset_kind") or "") == "narration_graphic" \
                or str(r.get("graphic_path") or ""):
            sc = r.get("scene")
            if isinstance(sc, (int, float)) or (isinstance(sc, str) and str(sc).isdigit()):
                graph_scenes.add(int(sc))
        k = _source_image_key(r)
        if not k:
            continue
        cno = int(r.get("cut_no") or (i + 1)) if str(r.get("cut_no") or "").isdigit() else (i + 1)
        sc = r.get("scene")
        p = ""
        for kk in SOURCE_PATH_KEYS:
            v = str(r.get(kk) or "").strip()
            if v and os.path.isfile(v):
                p = v
                break
        keys.append((cno, sc, k, p))
    uniq = []
    seen = {}
    repeats = []
    first_path = {}
    for cno, sc, k, p in keys:
        if k in seen:
            repeats.append({"cut": int(cno), "first": int(seen[k]),
                            "scene": (int(sc) + 1) if isinstance(sc, int) else sc})
        else:
            seen[k] = cno
            uniq.append(k)
        if k not in first_path and p and os.path.isfile(p):
            first_path[k] = p
    # v2.3.65 — 지각 해시(dHash · aHash): 바이트·파일명이 달라도 '같은 그림처럼 보이는' 원본은
    #   같은 원본으로 묶는다(uniqueSourceImageCount 에서 빠짐 · repeatedSourceImageCount 에 더해짐).
    cluster_of = {}
    reps = []                              # [{cluster, cut, key, info}]
    perceptual_pairs = []
    n_clusters = 0
    for cno, sc, k, _p in keys:
        if k in cluster_of:
            continue
        info = perceptual_info(first_path.get(k, "")) if first_path.get(k) else {}
        hit = None
        if info and not info.get("flat"):
            for rp in reps:
                if rp.get("info") and perceptual_same(info, rp["info"]):
                    hit = rp
                    break
        if hit is not None:
            dh, ah = perceptual_distance(info, hit["info"])
            cluster_of[k] = hit["cluster"]
            perceptual_pairs.append({"cut": int(cno), "first": int(hit["cut"]),
                                     "dHash": int(dh), "aHash": int(ah)})
        else:
            cluster_of[k] = "c%d" % n_clusters
            n_clusters += 1
            reps.append({"cluster": cluster_of[k], "cut": cno, "key": k, "info": info})
    max_run = 0
    run_key, run_len = None, 0
    for _cno, _sc, k, _p in keys:
        ck = cluster_of.get(k, k)
        if ck == run_key:
            run_len += 1
        else:
            run_key, run_len = ck, 1
        if run_len > max_run:
            max_run = run_len
    if scene_count is None:
        scs = set()
        for r in rows:
            sc = r.get("scene")
            if sc is not None:
                try:
                    scs.add(int(sc))
                except Exception:
                    pass
        scene_count = len(scs)
    scene_count = int(scene_count or 0)
    src_scenes = set()
    for _cno, sc, _k, _p in keys:
        if isinstance(sc, (int, float)) or (isinstance(sc, str) and str(sc).isdigit()):
            src_scenes.add(int(sc))
    unique_n = int(n_clusters)              # 시각적으로 서로 다른 원본 그림 수 (v2.3.65 지각 해시 반영)
    cut_n = len(keys)
    coverage = round(len(src_scenes) / float(scene_count), 3) if scene_count > 0 else 0.0
    ratio = round(unique_n / float(scene_count), 3) if scene_count > 0 else 0.0
    # v2.3.72 — 0원 도면·시각화 그래픽은 '빈 글자 카드'가 아니라 그림으로 커버리지를 채운다
    #   (uniqueSourceImageCount 에는 AI·실사 그림만 센다 — 기존 계약 유지)
    visual_scenes = set(src_scenes) | set(graph_scenes)
    visual_coverage = round(len(visual_scenes) / float(scene_count), 3) if scene_count > 0 else 0.0
    graphic_scene_n = len(graph_scenes - src_scenes)
    reasons = []
    if max_run > 2:
        reasons.append("같은 원본 그림이 연속 %d컷 반복 (허용 2컷)" % max_run)
    if perceptual_pairs and no_stock and curiosity is not False:
        reasons.append("비슷하게 생긴 원본 그림 %d컷 (지각 해시 유사 — 컷 %s)"
                       % (len(perceptual_pairs),
                          ", ".join(str(x["cut"]) for x in perceptual_pairs[:8])))
    if no_stock and curiosity is not False and scene_count > 0:
        if unique_n < scene_count * 0.8:
            # v2.3.72 — 0원 도면 그래픽이 장면을 채워 '그림 있는 장면 ≥80%' 이고
            #   실제 그림 장면마다 고유 그림이면(봐도 중복 0) 통과시킨다
            _pic_scene_n = len(src_scenes)
            _covered = bool(graphic_scene_n > 0 and unique_n >= _pic_scene_n and visual_coverage >= 0.8)
            if not _covered:
                reasons.append("원본 그림 %d장 < 장면 %d×80%% (%.1f장 필요)"
                               % (unique_n, scene_count, scene_count * 0.8))
        if visual_coverage < 0.8:
            reasons.append("원본 그림이 없는 장면 %d/%d (그림 있는 장면 %.0f%%)"
                           % (scene_count - len(visual_scenes), scene_count, visual_coverage * 100.0))
    out = {
        "uniqueSourceImageCount": int(unique_n),
        "repeatedSourceImageCount": int(max(0, cut_n - unique_n)),
        "maxConsecutiveSameSource": int(max_run),
        "sourceImageCutCount": int(cut_n),
        "sourceImageSceneCount": int(len(src_scenes)),
        "graphicSceneCount": int(graphic_scene_n),
        "visualSceneCount": int(len(visual_scenes)),
        "visualSceneCoverage": float(visual_coverage),
        "sceneCount": int(scene_count),
        "sourceSceneCoverage": float(coverage),
        "sourceImageRatio": float(ratio),
        "perceptualDuplicateCount": int(len(perceptual_pairs)),
        "perceptualPairs": perceptual_pairs[:20],
        "noStock": bool(no_stock),
        "blocked": bool(reasons),
        "reasons": reasons,
        "repeats": repeats[:20],
    }
    out["line"] = ("원본 그림 %d장(사진 컷 %d · 재사용 %d컷 · 최대 연속 %d · 그림 있는 장면 %d/%d · 지각 중복 %d컷%s%s)"
                   % (unique_n, cut_n, out["repeatedSourceImageCount"], max_run,
                      len(visual_scenes), scene_count, len(perceptual_pairs),
                      (" · 0원 도면 그래픽 %d장면" % graphic_scene_n) if graphic_scene_n else "",
                      (" · 차단: " + " · ".join(reasons)) if reasons else ""))
    return out


# ================================================================== v2.3.72 — 엄격한 업로드 차단 게이트
# 성재님 2026-12-29 — ytsFIvWMPmk(`3m 공사장 철판 가림막`) 검수:
#   · 30장면 중 그림 18컷이 앞쪽에 몰리고, 뒤 14컷은 단색 배경+글자 카드(`1.5m`·`1m`·`10분할 조립`)로 빠짐
#   · 컷 5/8/11/13/20/26/28 이 같은 아이소메트릭 구도로 "같은 그림이 번갈아 나온다"고 느껴짐
#   · 그런데도 자동 문지기(원본 그림 반복 가드)가 경고에서 끝나 unlisted 업로드가 그대로 진행됨
# → 경고에서 끝내지 않고 **업로드를 차단**한다:
#    ① 그림 있는 장면 비율 < 80%      ② 단색 글자만 있는 카드 비율 > 15%
#    ③ 연속 유사 구도(같은 앵글/지각 유사) 컷 ≥ 2   ④ 후반 30% 구간 그림 커버리지 < 75%
STRICT_PICTURE_SCENE_MIN = 0.80
STRICT_BLANK_CARD_MAX = 0.15
STRICT_TAIL30_COVERAGE_MIN = 0.75
STRICT_SIMILAR_RUN_MAX = 1          # 연속 2컷(런 길이 2) 부터 차단
TAIL_SHARE = 0.30


def _rec_is_visual(rec):
    """컷 기록 1개 → (visual, kind) — 그림(실사·AI) 또는 0원 도면 그래픽이면 visual=True."""
    if not isinstance(rec, dict):
        return False, ""
    kind = str(rec.get("kind") or "")
    if rec.get("ai_explain"):
        return True, "ai_explain"
    if rec.get("narration_graphic") or str(rec.get("asset_kind") or "") == "narration_graphic":
        return True, "narration_graphic"
    if str(rec.get("photo_path") or "").strip():
        return True, "photo"
    if kind == "photo" and rec.get("photo"):
        return True, "photo"
    if str(rec.get("asset_kind") or "") == "photo":
        return True, "photo"
    if rec.get("photo"):
        return True, "photo"
    return False, ""


# ================================================================== v2.3.90 — 시각 다양성 게이트
# 성재님 2027-01-02 — 머니체크 TV 새벽 2편: 콘택트시트 12칸 중 9칸이 똑같은 글자 카드인데도
#   검수보고가 '고유 그림 179/179 · 중복 0' 으로 통과시켰다(글자 한 자만 다르면 다른 PNG 파일).
# → 렌더된 PNG 가 아니라 **화면에 보이는 것** 기준(실사·도표·단순 글자 카드)으로 다시 센다.
def visual_diversity_report(records, fmt="", audiobook=False, moneycheck=None):
    """컷 기록 → 시각 다양성 집계(visual_mix.diversity_report 위임)."""
    from . import visual_mix as _vm
    return _vm.diversity_report(records, fmt=fmt, audiobook=audiobook, moneycheck=moneycheck)


def strict_visual_report(records, scene_count=None):
    """컷 목록 → 그림 커버리지·빈 글자 카드·연속 유사 구도·후반 30% 커버리지 (v2.3.72).

    반환: {"checked", "sceneCount", "pictureSceneCount", "pictureSceneRatio",
           "blankCardCuts", "blankCardRatio", "similarRunMax", "similarPairs",
           "tail30Seconds", "tail30VisualSeconds", "tail30Coverage", "blocked", "reasons", "line"}
    """
    rows = [r for r in (records or []) if isinstance(r, dict)]
    try:
        if any(int(r.get("cut_no") or 0) for r in rows):
            rows = sorted(rows, key=lambda r: int(r.get("cut_no") or 0))
    except Exception:
        pass
    n = len(rows)
    out = {"checked": n, "sceneCount": 0, "pictureSceneCount": 0, "pictureSceneRatio": 0.0,
           "blankCardCuts": 0, "blankCardRatio": 0.0, "similarRunMax": 0, "similarPairs": [],
           "tail30Seconds": 0.0, "tail30VisualSeconds": 0.0, "tail30Coverage": 0.0,
           "blocked": False, "reasons": [], "line": ""}
    if not rows:
        return out
    vis_scenes = set()
    blank_cuts = []
    durs, vis_flags, vis_rows = [], [], []
    for i, r in enumerate(rows):
        cno = int(r.get("cut_no") or (i + 1)) if str(r.get("cut_no") or "").isdigit() else (i + 1)
        vis, vkind = _rec_is_visual(r)
        try:
            d = float(r.get("seg") or r.get("duration") or 1.0)
        except Exception:
            d = 1.0
        d = max(0.05, d)
        durs.append(d)
        vis_flags.append(vis)
        if vis:
            sc = r.get("scene")
            if isinstance(sc, (int, float)) or (isinstance(sc, str) and str(sc).isdigit()):
                vis_scenes.add(int(sc))
            # v2.3.72 — 0원 도면 그래픽은 같은 도해 틀을 쓰므로 '유사 구도' 비교에서는 빼다
            #   (연속 유사 구도 게이트는 AI·사진 그림의 같은 앵글/지각 유사 컷을 잡는다)
            if vkind != "narration_graphic":
                vis_rows.append((cno, r))
        else:
            blank_cuts.append({"cut": cno, "scene": r.get("scene"),
                               "text": str(r.get("text") or "")[:50]})
    if not scene_count:
        scs = set()
        for r in rows:
            sc = r.get("scene")
            if sc is not None:
                try:
                    scs.add(int(sc))
                except Exception:
                    pass
        scene_count = len(scs) or n
    scene_count = max(0, int(scene_count))
    # ① 그림 있는 장면 비율
    pic_ratio = round(len(vis_scenes) / float(scene_count), 3) if scene_count else 0.0
    # ② 단색 글자만 있는 카드 비율
    blank_ratio = round(len(blank_cuts) / float(n), 3) if n else 0.0
    # ③ 연속 유사 구도 — 같은 ai_shot id 또는 지각 해시 유사
    max_run, run = 0, 0
    prev_shot, prev_info = "", {}
    prev_cno = 0
    similar_pairs = []
    for cno, r in vis_rows:
        shot = str(r.get("ai_shot") or "").strip()
        p = str(r.get("photo_path") or r.get("graphic_path") or "")
        info = perceptual_info(p) if (p and os.path.isfile(p)) else {}
        same = False
        how = ""
        if shot and prev_shot and shot == prev_shot:
            same, how = True, "shot:" + shot
        elif info and prev_info and not info.get("flat") and not prev_info.get("flat") \
                and perceptual_same(info, prev_info):
            same, how = True, "dHash"
        if same:
            run = run + 1 if run else 2
            similar_pairs.append({"cut": cno, "prevCut": prev_cno, "how": how})
        else:
            run = 1
        if run > max_run:
            max_run = run
        prev_cno = cno
        # v2.3.73 — 앵글 id 가 없는 컷(실사·0원 도면)은 앞 컷의 앵글 id 를 물려받지 않는다
        #   (전에는 shot 이 빈 컷 뒤에서도 앞의 앵글 id 가 남아, 사이에 다른 그림이 끼어도 '같은 앵글'로 오탐)
        prev_shot = shot
        prev_info = info or {}
    # ④ 후반 30% 구간(시간 기준) 그림 커버리지
    total = sum(durs) or 0.0
    tail = total * float(TAIL_SHARE)
    tail_start = total - tail
    acc, tail_vis = 0.0, 0.0
    for d, v in zip(durs, vis_flags):
        s0, s1 = acc, acc + d
        acc = s1
        lo, hi = max(s0, tail_start), min(s1, total)
        if hi > lo and v:
            tail_vis += (hi - lo)
    tail_cov = round(tail_vis / float(tail), 3) if tail > 0 else 0.0

    reasons = []
    if scene_count and pic_ratio < STRICT_PICTURE_SCENE_MIN:
        reasons.append("그림 있는 장면 비율 %d%% < 80%% (그림 장면 %d/%d)"
                       % (int(round(pic_ratio * 100)), len(vis_scenes), scene_count))
    if blank_ratio > STRICT_BLANK_CARD_MAX:
        reasons.append("단색 글자만 있는 카드 %d컷(%.0f%%) > 15%%"
                       % (len(blank_cuts), blank_ratio * 100.0))
    if max_run > STRICT_SIMILAR_RUN_MAX:
        # v2.3.73 — 원인을 구분해 남긴다: 앵글 id 가 같은 쌍(shot) vs 지각 해시가 겹친 쌍(dHash/aHash)
        _how_shot = sum(1 for x in similar_pairs if str(x.get("how") or "").startswith("shot:"))
        _how_ph = len(similar_pairs) - _how_shot
        _cause = []
        if _how_shot:
            _cause.append("같은 앵글 %d쌍" % _how_shot)
        if _how_ph:
            _cause.append("지각 유사(dHash·aHash) %d쌍" % _how_ph)
        reasons.append("연속 유사 구도(같은 앵글) %d컷 — 컷 %s%s"
                       % (max_run, ", ".join(str(x["cut"]) for x in similar_pairs[:8]),
                          (" · 원인 " + " · ".join(_cause)) if _cause else ""))
    if scene_count and tail_cov < STRICT_TAIL30_COVERAGE_MIN:
        reasons.append("후반 30%% 구간 그림 커버리지 %.0f%% < 75%%" % (tail_cov * 100.0))
    out.update({
        "sceneCount": scene_count, "pictureSceneCount": len(vis_scenes),
        "pictureSceneRatio": float(pic_ratio), "blankCardCuts": len(blank_cuts),
        "blankCardExamples": blank_cuts[:12], "blankCardRatio": float(blank_ratio),
        "similarRunMax": int(max_run), "similarPairs": similar_pairs[:20],
        "tail30Seconds": round(tail, 2), "tail30VisualSeconds": round(tail_vis, 2),
        "tail30Coverage": float(tail_cov), "blocked": bool(reasons), "reasons": reasons,
    })
    out["line"] = ("그림 있는 장면 %d/%d(%.0f%%) · 빈 글자 카드 %d컷(%.0f%%) · 연속 유사 구도 최대 %d컷 · "
                   "후반 30%% 그림 %.0f%%%s"
                   % (len(vis_scenes), scene_count, pic_ratio * 100.0, len(blank_cuts),
                      blank_ratio * 100.0, max_run, tail_cov * 100.0,
                      (" · 차단: " + " · ".join(reasons)) if reasons else ""))
    return out
