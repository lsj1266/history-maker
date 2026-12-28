# -*- coding: utf-8 -*-
"""v2.3.66 — 🎞 0원 모션그래픽 층 (Pillow + ffmpeg 만 · 추가 비용 0원 · 외부 의존성 0개).

성재님 2026-12-28 — `"쓸데없는거 말고 진짜장착해서 업그레이드시켜야돼"` ·
`"사진만보여주면 안봐. 요즘시대에. 머니체크도 너무사진만보여주면안돼"` ·
`"대사에 맞는 그림영상이어야해"` · `"사진만 맞추는게아니라"` (타이밍) ·
`"건축영상 벤치마킹해"` (신비한 건축사전 — 차분한 다크 네이비 판 + 골드 강조선 + ease-out 슬라이드).

① 머니체크 TV — **움직이는 막대그래프 + 숫자 카운트업**
   · `도표.json` 슬라이드 `type == "bar"` 의 `items` 에 있는 **실제 항목명·값·단위만** 쓴다.
     임의 숫자·장식용 라벨을 새로 만들지 않는다(그림은 `health.draw_slide` 그대로 다시 그린다).
   · 컷 대사(내레이션 문장)가 실제로 말하는 항목/숫자를 찾아, **그 문장이 발화되는 순간
     (sentence start)** 에 0 → 목표값으로 ease-out 상승 + 숫자 카운트업.
     한 문장에 여러 항목이 걸리면 stagger 간격으로 순차 상승.
   · 대사와 도표 항목의 매칭이 불확실하면(절반 미만) 억지 그래프를 넣지 않고 None →
     기존 정지 도표 + 켄번즈 폴백 (제작 중단 0건 · 실패해도 폴백).
   · 만든 클립은 `cut_plan[i]["video"]` 에 연결하고, 애니메이션이 끝난 뒤는 컷 PNG(정지 도표)로
     `clip_tail` 크로스페이드로 자연스럽게 이어받는다(마지막 프레임 = 정지 도표와 동일).

② 알고보면 TV — **콜아웃 배지 슬라이드+페이드 인** (cue 파라미터만 제공 · 실제 합성은 video.py)
   · `callout_motion()` 이 cue 에 붙일 slide_x / anim_dur / fade 값을 돌려준다.
   · 슬라이드는 항상 왼쪽에서 -56px → 0 (ease-out) · 페이드 0.28초, 그림의 어느 부위도
     가리키지 않는다(오매칭 0 — 화살표/포인터 없음 · 얇은 골드 강조선은 배지 자체에 그려짐).
   · 등장 시각 = 그 문장의 start, 퇴장 = 그 문장의 end (health._curiosity_image_led 의 _callouts).
"""
import math
import os
import re
import subprocess

from .util import ensure_dir, find_ffmpeg

# ---------------------------------------------------------------- 설정값
BAR_FPS = 12               # 12fps 애니메이션(일반 CPU PC에서도 빠르게 · 뒤는 정지 컷으로 폴백)
BAR_RISE = 0.75            # 항목 하나가 0 → 목표값까지 오르는 시간(초)
BAR_STAGGER = 0.42         # 같은 문장에서 두 항목째가 늦게 오르는 간격(초)
BAR_HOLD = 0.95            # 애니메이션 끝 뒤 정지 컷으로 넘기기 전 여유(초 · clip_tail 0.6 크로스페이드 포함)
BAR_MATCH_MIN = 0.5        # 도표 항목 중 대사가 실제로 말한 비율(미만이면 폴백)
BAR_MIN_ITEMS = 2          # 막대 2개 미만이면 그래프가 아니다 → 폴백
BAR_MIN_NUMBER = 10        # 숫자 매칭은 10 이상(한 자리 숫자는 아무 문장에나 걸린다)
BAR_MIN_NAME = 2           # 이름 매칭은 2글자 이상
BAR_CRF = "20"

CALLOUT_SLIDE_X = -56      # 왼쪽에서 56px → 0 (ease-out)
CALLOUT_SLIDE_Y = 0
CALLOUT_ANIM_DUR = 0.32
CALLOUT_FADE = 0.28
CALLOUT_FADE_OUT = 0.24


def _no_window_kwargs():
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000      # CREATE_NO_WINDOW
    return kw


# ---------------------------------------------------------------- 수학
def ease_out(t):
    """ease-out (cubic) — 빠르게 시작해 부드럽게 멈춘다(신비한 건축사전 결)."""
    try:
        t = float(t)
    except Exception:
        t = 0.0
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


# ---------------------------------------------------------------- ① 대사 ↔ 도표 항목 매칭
_NORM_RE = re.compile(r"[\s,·.\-_/%~'\"()\[\]{}:;!?]+")


def norm_text(s):
    """매칭용 정규화 — 공백·구두점 제거 + 소문자."""
    return _NORM_RE.sub("", str(s or "")).lower()


def _num_tokens(v):
    """값 → 문장에서 찾을 숫자 표기들(정규화된 형태)."""
    out = set()
    try:
        f = float(v)
    except Exception:
        return out
    if f <= 0:
        return out
    if abs(f - round(f)) < 0.05:
        out.add(str(int(round(f))))
    else:
        out.add(("%.2f" % f).rstrip("0").rstrip("."))
        out.add(("%.1f" % f))
    return out


def match_items_to_sentences(items, sentences, min_ratio=BAR_MATCH_MIN):
    """도표 막대 항목(items) ↔ 컷 대사 문장(sentences) 매칭.

    · 항목명이 문장에 그대로 나오거나(2글자 이상), 항목 값이 문장에 나오면(10 이상) 매칭.
    · 반환: {"ok", "reason", "matched", "total", "ratio", "rows": [...]}
      rows[i] = {"index", "name", "value", "sentence"(0-based|-1), "how"(name|value|""),
                 "start", "end", "text"}
    """
    rows = []
    total = 0
    for i, it in enumerate(items or []):
        if not isinstance(it, dict):
            continue
        name = re.sub(r"\s+", " ", str(it.get("name") or "")).strip()
        try:
            val = float(it.get("value"))
        except Exception:
            continue
        if not name or val <= 0:
            continue
        rows.append({"index": i, "name": name, "value": val, "sentence": -1,
                     "how": "", "start": None, "end": None, "text": ""})
        total += 1
    res = {"ok": False, "reason": "", "matched": 0, "total": total, "ratio": 0.0, "rows": rows}
    if total < BAR_MIN_ITEMS:
        res["reason"] = "too_few_items"
        return res
    sens = []
    for k, s in enumerate(sentences or []):
        if not isinstance(s, dict):
            continue
        tx = str(s.get("text") or "")
        if not norm_text(tx):
            continue
        sens.append((k, norm_text(tx), tx, float(s.get("start") or 0.0),
                     float(s.get("end") if s.get("end") is not None else (float(s.get("start") or 0.0) + 1.0))))
    if not sens:
        res["reason"] = "no_sentences"
        return res
    # 이름 매칭을 먼저 — 같은 문장에 여러 항목이면 뒤쪽 항목이 stagger 로 붙는다
    for row in rows:
        nm = norm_text(row["name"])
        toks = _num_tokens(row["value"])
        hit = None
        for k, ntx, tx, st, en in sens:
            if len(nm) >= BAR_MIN_NAME and nm in ntx:
                hit = (k, ntx, tx, st, en, "name")
                break
        if hit is None:
            for k, ntx, tx, st, en in sens:
                for tk in toks:
                    if len(tk) >= 2 and tk in ntx and (
                            "." in tk or (tk.isdigit() and int(tk) >= BAR_MIN_NUMBER)):
                        hit = (k, ntx, tx, st, en, "value")
                        break
                if hit:
                    break
        if hit is not None:
            row["sentence"] = hit[0]
            row["how"] = hit[5]
            row["start"] = hit[3]
            row["end"] = hit[4]
            row["text"] = hit[2]
    matched = sum(1 for r in rows if r["sentence"] >= 0)
    res["matched"] = matched
    res["ratio"] = round(matched / float(max(1, total)), 3)
    if matched <= 0:
        res["reason"] = "no_match"
        return res
    if res["ratio"] < float(min_ratio):
        res["reason"] = "low_match"          # 불확실 → 억지 그래프 금지(정지 컷 폴백)
        return res
    res["ok"] = True
    res["reason"] = "ok"
    return res


def plan_bar_motion(slide, sentences, cut_dur,
                    rise=BAR_RISE, stagger=BAR_STAGGER, hold=BAR_HOLD,
                    min_ratio=BAR_MATCH_MIN):
    """막대그래프 컷 → 대사 발화 시각에 맞춘 상승/카운트업 계획.

    반환: {"ok", "reason", "items": [{index,name,value,start,rise|None}], "matched", "total",
           "ratio", "animEnd", "clipDur"}  · 실패/불확실 → ok=False (호출자가 폴백).
    """
    slide = slide if isinstance(slide, dict) else {}
    out = {"ok": False, "reason": "", "items": [], "matched": 0, "total": 0, "ratio": 0.0,
           "animEnd": 0.0, "clipDur": 0.0}
    if str(slide.get("type") or "") != "bar":
        out["reason"] = "not_bar"
        return out
    try:
        cut_dur = max(0.5, float(cut_dur or 0.0))
    except Exception:
        cut_dur = 0.5
    m = match_items_to_sentences(slide.get("items") or [], sentences, min_ratio=min_ratio)
    out["matched"] = m["matched"]
    out["total"] = m["total"]
    out["ratio"] = m["ratio"]
    if not m["ok"]:
        out["reason"] = m["reason"]
        return out
    # 문장별로 묶어 순서대로(stagger) 시작 시각을 잡는다
    by_sent = {}
    for row in m["rows"]:
        if row["sentence"] >= 0:
            by_sent.setdefault(row["sentence"], []).append(row)
    starts = {}
    for k, group in by_sent.items():
        group.sort(key=lambda r: r["index"])
        s_st = max(0.0, float(group[0].get("start") or 0.0))
        s_en = float(group[0].get("end") if group[0].get("end") is not None else s_st + 1.0)
        for j, row in enumerate(group):
            st = s_st + j * float(stagger)
            # 문장이 끝나기 전에 다 오르도록 — 그래도 늦어지면 컷이 끝나기 전에 맞춘다
            if st > cut_dur - 0.35:
                st = max(0.0, cut_dur - 0.35)
            span = max(0.0, s_en - st)
            rs = min(float(rise), max(0.32, span if j == 0 else span))
            rs = min(rs, max(0.32, cut_dur - st))
            starts[row["index"]] = (round(st, 3), round(max(0.2, rs), 3))
    items = []
    anim_end = 0.0
    for i, it in enumerate(slide.get("items") or []):
        if not isinstance(it, dict):
            continue
        if i in starts:
            st, rs = starts[i]
            items.append({"index": i, "name": str(it.get("name") or ""),
                          "value": float(it.get("value") or 0.0), "start": st, "rise": rs})
            anim_end = max(anim_end, st + rs)
        else:
            # 대사가 말하지 않은 항목은 처음부터 목표값 그대로(엉뚱한 타이밍 연출 금지)
            items.append({"index": i, "name": str(it.get("name") or ""),
                          "value": float(it.get("value") or 0.0), "start": None, "rise": None})
    if not items:
        out["reason"] = "no_items"
        return out
    out["items"] = items
    out["animEnd"] = round(anim_end, 3)
    clip_dur = float(cut_dur)
    if anim_end > 0.01 and anim_end + float(hold) < cut_dur - 0.12:
        clip_dur = round(anim_end + float(hold), 3)
    out["clipDur"] = round(max(0.5, min(float(cut_dur), clip_dur)), 3)
    out["ok"] = True
    out["reason"] = "ok"
    return out


def bar_progress_at(plan, t):
    """시각 t(초)의 항목별 진행률 0~1 목록(항목 순서대로 · 대사가 말하지 않은 항목은 1.0)."""
    out = []
    for row in (plan or {}).get("items") or []:
        st = row.get("start")
        if st is None:
            out.append(1.0)
            continue
        rs = max(0.05, float(row.get("rise") or BAR_RISE))
        out.append(ease_out((float(t) - float(st)) / rs))
    return out


# ---------------------------------------------------------------- ① 렌더 (Pillow → ffmpeg rawvideo)
def render_bar_clip(slide, plan, out_path, cut_no=1, total_cuts=1, w=1920, h=1080,
                    fps=BAR_FPS, fallback=False, watermark="", photo_text=None,
                    log=None, should_stop=None):
    """막대그래프 슬라이드 한 컷을 움직이는 mp4 로 굽는다(0원 · Pillow + ffmpeg).

    매 프레임을 health.draw_slide 로 다시 그린다(같은 슬라이드 · 같은 테마 · 같은 배지/자막)
    — `_bar_progress` 만 바꿔 막대 길이·숫자를 함께 올린다. 마지막 프레임은 p=1.0 = 정지 컷 PNG 와 동일.
    """
    from . import health as hm
    ffmpeg, _ffprobe = find_ffmpeg(log or (lambda *_: None))
    if not ffmpeg:
        raise RuntimeError("ffmpeg 없음 — 모션그래픽을 건너뜁니다")
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    dur = max(0.3, float(plan.get("clipDur") or 0.0))
    frames = max(2, int(math.ceil(dur * float(fps))))
    cmd = [ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (w, h), "-r", str(fps), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", str(BAR_CRF),
           "-pix_fmt", "yuv420p", "-threads", "2", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, **_no_window_kwargs())
    try:
        for k in range(frames):
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            t = k / float(fps)
            prog = bar_progress_at(plan, t)
            sl2 = dict(slide)
            sl2["_bar_progress"] = prog
            im = hm.draw_slide(sl2, idx=cut_no, total=total_cuts, w=w, h=h,
                               fallback=bool(fallback), watermark=str(watermark or ""),
                               photo_text=photo_text)
            proc.stdin.write(im.convert("RGB").tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
        try:
            if proc.stderr:
                proc.stderr.close()
        except Exception:
            pass
        rc = proc.wait()
    except InterruptedError:
        try:
            proc.kill()
        except Exception:
            pass
        raise
    except Exception as ex:
        try:
            proc.kill()
        except Exception:
            pass
        raise RuntimeError("모션그래픽 프레임을 쓰지 못했습니다: %s" % str(ex)[:150])
    if rc != 0 or not os.path.isfile(out_path) or os.path.getsize(out_path) < 1000:
        try:
            if os.path.isfile(out_path):
                os.remove(out_path)
        except Exception:
            pass
        raise RuntimeError("모션그래픽 인코딩 실패: %s" % (err or ("rc=%s" % rc))[:200])
    return out_path


def build_moneycheck_motion(item, slide, sentences, cut_dur, folder, cut_no,
                            total_cuts, fallback=False, watermark="", photo_text=None,
                            log=None, should_stop=None):
    """머니체크 TV 막대그래프 도표 컷 → `item["video"]` 연결. 실패·불확실 → 폴백(정지 컷).

    반환 report: {"applied", "reason", "clip", "clipDur", "matched", "total", "ratio", "starts"}
    """
    rep = {"applied": False, "reason": "", "clip": "", "clipDur": 0.0,
           "matched": 0, "total": 0, "ratio": 0.0, "starts": []}
    try:
        slide = slide if isinstance(slide, dict) else {}
        if str(slide.get("type") or "") != "bar":
            rep["reason"] = "not_bar"
            return rep
        if item.get("video"):
            rep["reason"] = "has_video"        # 실사 동영상 클립이 이미 있으면 양보
            return rep
        plan = plan_bar_motion(slide, sentences, cut_dur)
        rep["matched"] = int(plan.get("matched") or 0)
        rep["total"] = int(plan.get("total") or 0)
        rep["ratio"] = float(plan.get("ratio") or 0.0)
        if not plan.get("ok"):
            rep["reason"] = plan.get("reason") or "no_match"
            return rep
        out_path = os.path.join(ensure_dir(os.path.join(folder, "motion_gfx")),
                                "bar_cut_%03d.mp4" % int(cut_no))
        render_bar_clip(slide, plan, out_path, cut_no=cut_no, total_cuts=total_cuts,
                        fallback=fallback, watermark=watermark, photo_text=photo_text,
                        log=log, should_stop=should_stop)
        clip_dur = float(plan.get("clipDur") or 0.0)
        item["video"] = out_path
        item["motion_gfx"] = "bar"
        item["motion_gfx_starts"] = [
            {"name": r.get("name"), "start": r.get("start"), "rise": r.get("rise")}
            for r in plan.get("items") or [] if r.get("start") is not None]
        if clip_dur < float(cut_dur) - 0.12:
            item["clip_tail"] = 0.6            # 끝나면 정지 도표로 부드럽게 이어받기
        rep.update({"applied": True, "reason": "ok", "clip": out_path, "clipDur": clip_dur,
                    "starts": list(item["motion_gfx_starts"])})
    except InterruptedError:
        raise
    except Exception as ex:
        rep["reason"] = "error: " + str(ex)[:140]
    return rep


# ---------------------------------------------------------------- ② 콜아웃 등장 모션 (cue 파라미터)
def callout_motion(slide_x=CALLOUT_SLIDE_X, slide_y=CALLOUT_SLIDE_Y,
                   anim_dur=CALLOUT_ANIM_DUR, fade=CALLOUT_FADE, fade_out=CALLOUT_FADE_OUT):
    """콜아웃 배지 cue 에 붙이는 모션 파라미터 — 왼쪽에서 ease-out 슬라이드 인 + 페이드."""
    return {"slide_x": int(slide_x), "slide_y": int(slide_y),
            "anim_dur": float(anim_dur), "fade": float(fade), "fade_out": float(fade_out)}


def cue_with_motion(cue, motion=None, stagger=0.0):
    """정적 cue(dict) → 등장 모션 파라미터가 붙은 새 cue."""
    m = dict(motion or callout_motion())
    out = dict(cue or {})
    out["fade"] = float(m.get("fade") or CALLOUT_FADE)
    out["fade_out"] = float(m.get("fade_out") or CALLOUT_FADE_OUT)
    if int(m.get("slide_x") or 0):
        out["slide_x"] = int(m["slide_x"])
    if int(m.get("slide_y") or 0):
        out["slide_y"] = int(m["slide_y"])
    out["anim_dur"] = float(m.get("anim_dur") or CALLOUT_ANIM_DUR)
    return out


# ---------------------------------------------------------------- ② 대사 문장 타이밍 헬퍼
def cut_sentences(nar, seg_start, seg_end, fallback_text="", cut_dur=None):
    """장면 내레이션(nar) → 컷 구간 [seg_start, seg_end] 에 걸친 문장들(컷 로컬 시각).

    · 반환: [{"text", "start", "end"}] — start/end 는 컷 시작 기준(0초 = 컷 시작).
    · 실측 sentences 가 없으면 글자 수 비례로 나눈 문장(멀티컷과 같은 규칙)을 쓴다.
    """
    from . import multicut
    seg_start = max(0.0, float(seg_start or 0.0))
    seg_end = max(seg_start + 0.05, float(seg_end or (seg_start + 1.0)))
    dur = float(cut_dur) if cut_dur else max(0.05, seg_end - seg_start)
    spans = []
    try:
        nd = float((nar or {}).get("duration") or 0.0)
        spans = multicut.sentence_spans(nar or {}, max(nd, seg_end))
    except Exception:
        spans = []
    out = []
    for st, en, tx in spans:
        try:
            st, en = float(st), float(en)
        except Exception:
            continue
        if en <= seg_start + 0.02 or st >= seg_end - 0.02:
            continue
        ls = max(0.0, round(st - seg_start, 3))
        le = min(round(dur, 3), round(en - seg_start, 3))
        if le <= ls + 0.05:
            continue
        out.append({"text": str(tx or ""), "start": ls, "end": le})
    if not out:
        tx = str(fallback_text or "").strip()
        if tx:
            out.append({"text": tx, "start": 0.0, "end": round(dur, 3)})
    return out
