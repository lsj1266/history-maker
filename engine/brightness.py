# -*- coding: utf-8 -*-
"""v2.3.81 — 🖼 그림 밝기 가드 (0원 · PIL 만 사용).

성재님 지시(2026-12-31): 「배경이 너무어둡고」 · 「여기 어차피 사진인데 내용은 어두우면서 그림까지
어둡게 하면 너무 무겁잖아. 좀 밝게 가라. 아니, 적당하게 밝게.」

v2.3.79 15분 시니어 사연 편(202612310124_fb662d)의 12프레임 평균 휘도가 76~129(평균 96.6/255)로
전부 어두웠다. 원인은 후처리가 아니라 프롬프트(장면 키워드의 노을·어둠·dim·dusk·night +
'warm window light / distant silhouette' 고정 문구)였고, 그림이 만들어진 뒤 밝기를 재는 관문이
없었다. 이 모듈은 생성 직후 모든 장면 그림의 평균 휘도(0~255, PIL 'L')를 재서

  · 하한(BRIGHT_FLOOR) 보다 어두우면 → 감마 보정으로 목표(BRIGHT_TARGET)까지 올린다.
  · 보정으로도 하한에 못 미치면(거의 검은 그림) → 부르는 쪽의 재생성 콜백(regen)으로 한 번 더 그린다.
  · 상한(BRIGHT_CEILING) 보다 밝으면(과노출) → 살짝 낮춘다.

'적당하게 밝게' = 너무 어둡지도, 쨍하게 날아가지도 않은 중간밝기(평균 110~205, 목표 140 근처).
"""
import os

BRIGHT_FLOOR = 110.0      # 평균 휘도(0~255) 하한 — 이보다 어두우면 '어두운 장면'
BRIGHT_TARGET = 140.0     # 어두운 그림을 끌어올릴 때 목표 평균 휘도
BRIGHT_CEILING = 205.0    # 과노출 상한 — 이보다 밝으면 살짝 낮춘다
BRIGHT_OVER_TARGET = 190.0
GAMMA_MIN = 0.30          # 감마 보정 범위(작을수록 그림자가 크게 밝아진다)
GAMMA_MAX = 2.20


def _open_gray(path):
    from PIL import Image
    with Image.open(path) as im:
        g = im.convert("L")
        g.thumbnail((96, 96))
        return g


def luma_stats(path):
    """(평균, 중앙값) 휘도 0~255 — PIL 'L'. 읽지 못하면 None."""
    try:
        from PIL import ImageStat
        g = _open_gray(path)
        mean = float(ImageStat.Stat(g).mean[0])
        h = g.histogram()
        total = sum(h) or 1
        acc = 0
        med = 0
        for i, c in enumerate(h):
            acc += c
            if acc * 2 >= total:
                med = i
                break
        return round(mean, 1), float(med)
    except Exception:
        return None


def mean_luma(path):
    st = luma_stats(path)
    return float(st[0]) if st else None


def _lut(gamma):
    g = max(GAMMA_MIN, min(GAMMA_MAX, float(gamma)))
    return [min(255, int(round(255.0 * ((i / 255.0) ** g)))) for i in range(256)]


def _mean_after_gamma(gray, gamma):
    lut = _lut(gamma)
    out = gray.point(lut)
    from PIL import ImageStat
    return float(ImageStat.Stat(out).mean[0])


def fit_gamma(gray, target):
    """이 썸네일의 평균 휘도가 target 이 되게 하는 감마(이진 탐색). 변화가 없으면 None."""
    lo, hi = GAMMA_MIN, GAMMA_MAX
    m_lo = _mean_after_gamma(gray, lo)
    m_hi = _mean_after_gamma(gray, hi)
    # 감마↓ → 밝아짐(평균↑). target 이 [m_hi, m_lo] 밖이면 가장 가까운 끝값.
    if target >= m_lo:
        return lo
    if target <= m_hi:
        return hi
    for _ in range(14):
        mid = (lo + hi) / 2.0
        m = _mean_after_gamma(gray, mid)
        if m > target:
            lo = mid            # 너무 밝다 → 감마를 키운다
        else:
            hi = mid
    return (lo + hi) / 2.0


def adjust_brightness(path, target=BRIGHT_TARGET):
    """그림 파일을 감마 보정해 평균 휘도를 target 근처로 맞춘다(제자리 저장). 보정 후 평균 휘도 반환."""
    from PIL import Image
    gray = _open_gray(path)
    g = fit_gamma(gray, float(target))
    if g is None:
        return mean_luma(path)
    lut = _lut(g)
    with Image.open(path) as im:
        mode = im.mode
        if mode in ("RGB", "RGBA"):
            rgb = im.convert("RGB")
            out = rgb.point(lut * 3)
            if mode == "RGBA":
                out.putalpha(im.convert("RGBA").split()[-1])
        elif mode == "L":
            out = im.point(lut)
        else:
            out = im.convert("RGB").point(lut * 3)
        ext = os.path.splitext(path)[1].lower()
        tmp = path + ".bright.tmp" + (ext or ".jpg")
        if ext in (".jpg", ".jpeg"):
            out.save(tmp, "JPEG", quality=95, subsampling=1)
        elif ext == ".png":
            out.save(tmp, "PNG")
        elif ext == ".webp":
            out.save(tmp, "WEBP", quality=95)
        else:
            out.save(tmp, "JPEG", quality=95)
    os.replace(tmp, path)
    return mean_luma(path)


def brighten_if_dark(path, floor=BRIGHT_FLOOR, target=BRIGHT_TARGET, ceiling=BRIGHT_CEILING):
    """한 장 검사·보정 → {"before", "after", "adjusted", "ok", "kind"}.

    kind: "ok"(처음부터 적정) | "brightened"(보정함) | "darkened"(과노출 보정) | "dark"(보정 후에도 어둡다)
    """
    st = luma_stats(path)
    if not st:
        return {"before": None, "after": None, "adjusted": False, "ok": True, "kind": "unreadable"}
    before = m = float(st[0])
    adjusted = False
    kind = "ok" if before >= float(floor) else "dark"
    if before < float(floor):
        m = adjust_brightness(path, target=target)
        adjusted = True
        if m is not None and float(m) >= float(floor):
            kind = "brightened"
        else:
            kind = "dark"
    elif before > float(ceiling):
        m = adjust_brightness(path, target=BRIGHT_OVER_TARGET)
        adjusted = True
        kind = "darkened"
    return {"before": round(before, 1), "after": round(float(m), 1) if m is not None else None,
            "adjusted": adjusted, "ok": kind in ("ok", "brightened", "darkened"), "kind": kind}


def guard_scene_images(records, log=None, should_stop=None, regen=None,
                       floor=BRIGHT_FLOOR, target=BRIGHT_TARGET, ceiling=BRIGHT_CEILING):
    """장면 그림 전체를 검사·보정한다. records(각 {"path": ...})를 제자리에서 고치고 report 를 돌려준다.

    regen(index, path, old_mean) -> bool 인 콜백이 있으면, 보정 후에도 하한에 못 미치는 그림을
    한 번 더 그리게 한다(밝은 프롬프트). 없으면 보정만 한다.
    """
    log = log or (lambda *_: None)
    before = []
    after = []
    adjusted = 0
    regenerated = 0
    dark = []
    items = list(records or [])
    for i, rec in enumerate(items):
        if should_stop and should_stop():
            break
        if not isinstance(rec, dict):
            continue
        path = str(rec.get("path") or "")
        if not path or not os.path.isfile(path):
            continue
        if str(rec.get("source") or "") in ("placeholder", "text_card", "card"):
            continue
        st = luma_stats(path)
        if not st:
            continue
        b0 = float(st[0])
        info = brighten_if_dark(path, floor=floor, target=target, ceiling=ceiling)
        b1 = float(info.get("after") if info.get("after") is not None else b0)
        if info.get("adjusted"):
            adjusted += 1
        if b1 < float(floor) and callable(regen):
            try:
                ok = bool(regen(i, path, b0))
            except Exception as ex:
                ok = False
                log("그림 %d 밝은 그림으로 다시 그리기 실패: %s" % (i + 1, str(ex)[:100]))
            if ok and os.path.isfile(path):
                regenerated += 1
                st2 = luma_stats(path)
                b1 = float(st2[0]) if st2 else b1
                info2 = brighten_if_dark(path, floor=floor, target=target, ceiling=ceiling)
                b1 = float(info2.get("after") if info2.get("after") is not None else b1)
                info["regenerated"] = True
                info["adjusted"] = bool(info.get("adjusted") or info2.get("adjusted"))
                info["after"] = round(b1, 1)
                info["kind"] = info2.get("kind") or info.get("kind")
                info["ok"] = bool(b1 >= float(floor))
        info["before"] = round(b0, 1)
        info["after"] = round(b1, 1)
        rec["brightness"] = info
        before.append(b0)
        after.append(b1)
        if b1 < float(floor):
            dark.append(i + 1)
    rep = {
        "floor": float(floor), "target": float(target), "ceiling": float(ceiling),
        "count": len(after), "adjusted": adjusted, "regenerated": regenerated,
        "darkSceneCount": len(dark), "darkScenes": dark[:30],
        "meanBefore": round(sum(before) / len(before), 1) if before else 0.0,
        "meanAfter": round(sum(after) / len(after), 1) if after else 0.0,
        "minAfter": round(min(after), 1) if after else 0.0,
        "maxAfter": round(max(after), 1) if after else 0.0,
    }
    rep["ok"] = rep["darkSceneCount"] == 0
    rep["line"] = ("그림 %d장 평균 휘도 %.1f→%.1f · 최소 %.1f · 보정 %d장 · 재생성 %d장 · 기준(%.0f) 미달 %d장"
                   % (rep["count"], rep["meanBefore"], rep["meanAfter"], rep["minAfter"],
                      rep["adjusted"], rep["regenerated"], float(floor), rep["darkSceneCount"]))
    return items, rep


def report_paths(paths, floor=BRIGHT_FLOOR, ceiling=BRIGHT_CEILING):
    """경로 목록으로 밝기 요약만 다시 잰다(최종 품질 게이트용)."""
    vals = []
    dark = []
    over = []
    for i, p in enumerate(paths or []):
        if not p or not os.path.isfile(str(p)):
            continue
        m = mean_luma(str(p))
        if m is None:
            continue
        vals.append(float(m))
        if m < float(floor):
            dark.append(i + 1)
        if m > float(ceiling):
            over.append(i + 1)
    rep = {"count": len(vals), "floor": float(floor), "ceiling": float(ceiling),
           "mean": round(sum(vals) / len(vals), 1) if vals else 0.0,
           "min": round(min(vals), 1) if vals else 0.0,
           "max": round(max(vals), 1) if vals else 0.0,
           "darkSceneCount": len(dark), "darkScenes": dark[:30],
           "overSceneCount": len(over), "overScenes": over[:30]}
    rep["ok"] = (rep["darkSceneCount"] == 0 and rep["count"] > 0)
    rep["line"] = ("그림 %d장 평균 휘도 %.1f · 최소 %.1f · 최대 %.1f · 기준(%.0f) 미달 %d장 · 과노출 %d장"
                   % (rep["count"], rep["mean"], rep["min"], rep["max"], float(floor),
                      rep["darkSceneCount"], rep["overSceneCount"]))
    return rep
