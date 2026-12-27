# -*- coding: utf-8 -*-
"""v2.3.57(14) — 👁 0원 자체 AI 눈 검수 (engine/vision_qa.py).

성재님 2026-12-27 — `"검수도 너대신 영상창고가 할수있으면좋을텐데"`.

이미 있는 **무료 Gemini 키 풀(`settings["geminiKeys"]`)** 만으로(유료 키 사용 0 · 0원)
업로드 전에 **썸네일 + 콘택트시트(대표 장면)** 를 Gemini Vision 에게 직접 보여 주고 스스로 점검한다:
  ① 주제·대사와 전혀 안 맞는 오매칭 사진(침대·기상, 고양이·강아지, 배수·하수, 시골 풍경 등)
  ② 글자 겹침·잘림 · 백지 · 깨진 그림

결과: {"pass": bool, "issues": [...], "summary": "...", "checked": n, "source": "gemini|no-key|error|unparsed"}
· 무료 Gemini 호출 실패·키 없음·응답 해석 실패 → 크래시 없이 기존 `quality_guard` 숫자 검수만으로
  안전하게 fallback 한다(pass=True · summary 에 안내).
· 서버는 결과를 `검수보고.json` 의 `selfQaPass` / `selfQaIssues` / `selfQaSummary` 와
  제작로그 `"자체 검수: 합격"` / `"자체 검수: 주의 (항목)"` 한 줄로 남긴다.
"""
import base64
import io
import json
import os
import re

from . import util

ENABLED_KEY = "autoSelfQa"
MAX_IMAGES = 4
TILE_W, TILE_H = 640, 360
_IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
_BAD_PATTERNS = {
    "mismatch": ("오매칭", "불일치", "무관", "어울리지", "안 맞", "다른 주제", "침대", "고양이", "강아지",
                 "배수", "시골", "오두막", "음식", "병원", "mismatch", "unrelated", "wrong"),
    "overlap": ("겹", "겹침", "잘림", "잘렸", "깨짐", "깨진", "overlap", "clipped", "cut off", "broken"),
    "blank": ("백지", "빈 화면", "빈 그림", "흰색", "blank", "empty"),
}
# v2.3.60 — 심각한 '주제 오매칭'(딴 주제 그림)만 골라 자동 업로드를 막는다.
#   글자 잘림 같은 사소한 지적은 경고만 남기고 업로드를 막지 않는다.
SERIOUS_MISMATCH_WORDS = (
    "오매칭", "불일치", "무관", "다른 주제", "딴 주제", "주제와", "주제에 맞지", "주제와 맞지",
    "어울리지", "안 맞", "안어울", "mismatch", "unrelated", "off-topic", "off topic", "wrong subject",
    "wrong image", "different topic",
)


def is_serious_mismatch(qa=None):
    """v2.3.60 — 자체 AI 눈 검수 결과가 '주제와 무관한 딴 그림' 같은 심각한 오매칭인가."""
    q = qa if isinstance(qa, dict) else {}
    if q.get("pass", True):
        return False
    blob = " ".join([str(x or "") for x in (q.get("issues") or [])] + [str(q.get("summary") or "")]).lower()
    return any(w.lower() in blob for w in SERIOUS_MISMATCH_WORDS)


def selfqa_block_reason(qa=None):
    """v2.3.60 — 자동 업로드를 승인하면 안 되는 심각한 오매칭이면 한 줄 사유, 아니면 ''."""
    if not is_serious_mismatch(qa):
        return ""
    q = qa if isinstance(qa, dict) else {}
    items = [str(x).strip() for x in (q.get("issues") or []) if str(x).strip()]
    msg = " · ".join(items[:2]) or str(q.get("summary") or "주제와 무관한 그림")
    return "자체 검수 주제 오매칭 — " + msg[:220]


def enabled(settings=None):
    """자체 AI 눈 검수 스위치 (기본 ON)."""
    s = settings if isinstance(settings, dict) else {}
    return bool(s.get(ENABLED_KEY, True))


def free_keys(settings=None):
    """무료 Gemini 키 풀만 (유료 키 절대 안 씀 · 0원)."""
    s = settings if isinstance(settings, dict) else {}
    return [str(k).strip() for k in (s.get("geminiKeys") or []) if k and str(k).strip()]


# ------------------------------------------------------------------ 이미지 준비 (0원 PIL)
def image_part(path, max_side=1024):
    """파일 → Gemini inline_data {mime, b64}. 실패하면 None."""
    p = str(path or "")
    if not p or not os.path.isfile(p):
        return None
    try:
        from PIL import Image
        with Image.open(p) as im:
            im = im.convert("RGB")
            w, h = im.size
            if max(w, h) > int(max_side):
                sc = float(max_side) / float(max(w, h))
                im = im.resize((max(1, int(w * sc)), max(1, int(h * sc))))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=82)
        return {"mime": "image/jpeg", "b64": base64.b64encode(buf.getvalue()).decode("ascii")}
    except Exception:
        return None


def make_contact_sheet(paths, out_path, cols=2, tile=(TILE_W, TILE_H)):
    """대표 장면 n장 → 2x2 콘택트시트 1장 (0원 Pillow). 반환: out_path 또는 ''."""
    rows = [str(p) for p in (paths or []) if p and os.path.isfile(str(p))]
    if not rows:
        return ""
    try:
        from PIL import Image
        cols = max(1, int(cols or 2))
        n = min(len(rows), cols * cols)
        rn = (n + cols - 1) // cols
        tw, th = int(tile[0]), int(tile[1])
        sheet = Image.new("RGB", (cols * tw, rn * th), (245, 245, 245))
        for i, p in enumerate(rows[:n]):
            try:
                with Image.open(p) as im:
                    im = im.convert("RGB")
                    iw, ih = im.size
                    sc = min(tw / float(iw or 1), th / float(ih or 1))
                    im = im.resize((max(1, int(iw * sc)), max(1, int(ih * sc))))
                    x = (i % cols) * tw + (tw - im.size[0]) // 2
                    y = (i // cols) * th + (th - im.size[1]) // 2
                    sheet.paste(im, (x, y))
            except Exception:
                continue
        util.ensure_dir(os.path.dirname(os.path.abspath(out_path)))
        sheet.save(out_path, "JPEG", quality=85)
        return out_path
    except Exception:
        return ""


def gather_images(folder="", images=None, max_images=MAX_IMAGES, work_dir=None):
    """검수할 이미지 경로 모으기 — 썸네일(A·B) + 콘택트시트(없으면 대표 장면으로 만든다)."""
    out = []
    for p in (images or []):
        p = str(p or "")
        if p and os.path.isfile(p) and p not in out:
            out.append(p)
    if folder and os.path.isdir(folder):
        for fn in ("썸네일.png", "썸네일_A.png", "썸네일_B.png", "썸네일.jpg"):
            p = os.path.join(folder, fn)
            if os.path.isfile(p) and p not in out:
                out.append(p)
        # 콘택트시트가 이미 있으면 우선
        for sub in ("", "검수", os.path.join("검수", "패키지")):
            d = os.path.join(folder, sub) if sub else folder
            try:
                for fn in sorted(os.listdir(d)):
                    if "콘택트" in fn and fn.lower().endswith(_IMG_EXT):
                        p = os.path.join(d, fn)
                        if p not in out:
                            out.append(p)
            except Exception:
                continue
    return out[:max(1, int(max_images or MAX_IMAGES))]


# ------------------------------------------------------------------ 프롬프트 · 응답 해석
def build_prompt(title="", topic="", texts=None, labels=None):
    t = str(title or topic or "").strip()[:120]
    body = " ".join([str(x or "").strip() for x in (texts or []) if str(x or "").strip()])[:500]
    lab = ", ".join([str(x) for x in (labels or []) if str(x or "").strip()])[:200]
    return (
        "너는 유튜브 영상 업로드 전 최종 검수자다. 첨부한 이미지는 이 영상의 썸네일과 대표 장면이다.\n"
        "[제목] %s\n[대표 대사] %s\n[이미지] %s\n"
        "① 주제·대사와 전혀 안 맞는 오매칭 사진(지하철·지하 매설물, 다른 시설·다른 구조물, 침대·기상, "
        "고양이·강아지, 배수·하수, 시골 풍경·오두막, 음식, 병원 등)이 있는지 보라.\n"
        "   영상의 주제(제목)가 아닌 다른 시설(예: 공사장 가림막 영상에 지하철·지하 배관·철골 건물)이 "
        "메인 그림으로 크게 보이면 반드시 pass=false 로 표시한다.\n"
        "② 글자가 서로 겹치거나 잘렸는지, 백지·깨진 그림이 있는지 보라.\n"
        "반드시 JSON 하나만 출력한다: {\"pass\": true 또는 false, \"issues\": [\"항목\", ...], "
        "\"summary\": \"한 줄 요약\"}. 문제가 없을 때만 pass=true 로 한다."
        % (t, body, lab or "순서대로"))


def parse_qa_json(text):
    """Gemini 응답 → {pass, issues, summary} 또는 None (해석 실패)."""
    s = str(text or "").strip()
    if not s:
        return None
    cand = s
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.S)
    if m:
        cand = m.group(1)
    if not cand.lstrip().startswith("{"):
        m2 = re.search(r"\{.*\}", s, re.S)
        if m2:
            cand = m2.group(0)
    d = None
    try:
        d = json.loads(cand)
    except Exception:
        try:
            d = json.loads(cand.replace("'", '"'))
        except Exception:
            d = None
    if isinstance(d, dict):
        issues = d.get("issues") or []
        if isinstance(issues, str):
            issues = [issues]
        issues = [re.sub(r"\s+", " ", str(x)).strip() for x in issues if str(x or "").strip()]
        pv = d.get("pass", d.get("ok"))
        if isinstance(pv, str):
            pv = pv.strip().lower() in ("true", "yes", "1", "pass", "합격", "통과")
        passed = bool(pv) and not issues
        summary = re.sub(r"\s+", " ", str(d.get("summary") or "")).strip()
        return {"pass": passed, "issues": [] if passed else issues, "summary": summary}
    # JSON 이 아니면 간단한 글 해석: 부정 표현이 없으면 합격
    low = s.lower()
    bad = []
    for k, words in _BAD_PATTERNS.items():
        if any(w.lower() in low for w in words):
            bad.append(k)
    if any(w in s for w in ("문제없", "이상 없", "이상없", "합격", "통과")) and not bad:
        return {"pass": True, "issues": [], "summary": s[:160]}
    if bad:
        return {"pass": False, "issues": bad, "summary": s[:160]}
    return None


def qa_line(result):
    """제작로그·화면용 한 줄 — '자체 검수: 합격' / '자체 검수: 주의 (항목)'."""
    r = result if isinstance(result, dict) else {}
    if r.get("pass", True):
        extra = str(r.get("summary") or "").strip()
        return "자체 검수: 합격" + ((" — " + extra[:80]) if extra else "")
    items = [str(x).strip() for x in (r.get("issues") or []) if str(x or "").strip()]
    if not items and r.get("summary"):
        items = [str(r["summary"])[:60]]
    return "자체 검수: 주의 (%s)" % ", ".join(items[:3] or ["확인 필요"])


# ------------------------------------------------------------------ 본체
def qa_images(images=None, title="", topic="", texts=None, labels=None, settings=None,
              generator=None, log=None, max_images=MAX_IMAGES):
    """이미지 목록 → 0원 Gemini Vision 자체 검수 결과 dict (절대 예외를 올리지 않는다)."""
    out = {"pass": True, "issues": [], "summary": "자체 AI 눈 검수를 건너뜀 (숫자 검수만 적용)",
           "checked": 0, "source": "skipped", "error": "", "images": []}
    if not enabled(settings):
        out["summary"] = "자체 AI 눈 검수 OFF — 숫자 검수만 적용"
        out["source"] = "off"
        return out
    paths = [str(p) for p in (images or []) if p and os.path.isfile(str(p))][:max(1, int(max_images or MAX_IMAGES))]
    out["images"] = [os.path.basename(p) for p in paths]
    if not paths:
        out["summary"] = "검수할 이미지가 없어 숫자 검수만 적용"
        out["source"] = "no-images"
        return out
    parts = []
    labels = list(labels or [])
    for i, p in enumerate(paths):
        ip = image_part(p)
        if ip:
            parts.append(ip)
            if i >= len(labels):
                labels.append(os.path.basename(p))
    if not parts:
        out["summary"] = "이미지를 읽지 못해 숫자 검수만 적용"
        out["source"] = "unreadable"
        return out
    out["checked"] = len(parts)
    prompt = build_prompt(title=title, topic=topic, texts=texts, labels=labels)
    text = ""
    if generator is not None:
        try:
            text = str(generator(prompt, parts) or "")
            out["source"] = "gemini"
        except Exception as ex:
            out["error"] = str(ex)[:160]
            out["source"] = "error"
    else:
        keys = free_keys(settings)
        if not keys:
            out["summary"] = "무료 Gemini 키가 없어 숫자 검수만 적용"
            out["source"] = "no-key"
            return out
        try:
            from . import script as script_mod
            g = script_mod.Gemini(keys, log=log or (lambda *_: None))
            text = str(g.generate_with_images(prompt, parts, max_tokens=600, temperature=0.1,
                                              json_mode=True, tries=2) or "")
            out["source"] = "gemini"
        except Exception as ex:
            out["error"] = str(ex)[:160]
            out["source"] = "error"
    if out["source"] == "error":
        out["summary"] = "무료 Gemini 눈 검수 호출 실패 — 숫자 검수만으로 안전하게 진행"
        if log:
            log("자체 AI 눈 검수: 무료 Gemini 호출 실패 → 숫자 검수만 적용 (%s)" % out["error"][:80])
        return out
    parsed = parse_qa_json(text)
    if not parsed:
        out["source"] = "unparsed"
        out["summary"] = "자체 검수 응답을 해석하지 못해 숫자 검수만 적용"
        return out
    out.update({"pass": bool(parsed["pass"]), "issues": list(parsed["issues"]),
                "summary": parsed.get("summary") or ("" if parsed["pass"] else "확인 필요")})
    return out


def qa_episode(folder="", title="", topic="", texts=None, settings=None, generator=None,
               log=None, images=None, max_images=MAX_IMAGES, work_dir=None):
    """영상 폴더/이미지 → 자체 AI 눈 검수 (썸네일 + 콘택트시트).

    썸네일·콘택트시트가 없으면 대표 장면(대사·씬 이미지)으로 콘택트시트를 만들어 보낸다.
    절대 예외를 올리지 않는다(실패 시 숫자 검수 fallback).
    """
    try:
        imgs = gather_images(folder=folder, images=images, max_images=max_images)
        # 콘택트시트가 없으면 대표 장면으로 만들어 추가 (최대 4장 남짓)
        if folder and os.path.isdir(folder) and not any("콘택트" in os.path.basename(p) for p in imgs):
            scene_paths = []
            for sub in ("", "images"):
                d = os.path.join(folder, sub) if sub else folder
                try:
                    for fn in sorted(os.listdir(d)):
                        if fn.lower().endswith(_IMG_EXT) and ("scene" in fn.lower() or "컷" in fn):
                            scene_paths.append(os.path.join(d, fn))
                except Exception:
                    continue
            if scene_paths:
                wd = work_dir or folder
                cs = make_contact_sheet(scene_paths[:4], os.path.join(wd, "자체검수_콘택트시트.jpg"))
                if cs:
                    imgs = (imgs + [cs])[:max(1, int(max_images or MAX_IMAGES))]
        res = qa_images(imgs, title=title, topic=topic, texts=texts, settings=settings,
                        generator=generator, log=log, max_images=max_images)
        if log:
            log(qa_line(res))
        return res
    except Exception as ex:
        return {"pass": True, "issues": [], "summary": "자체 AI 눈 검수 건너뜀 — 숫자 검수만 적용",
                "checked": 0, "source": "error", "error": str(ex)[:160], "images": []}
