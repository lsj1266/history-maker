# -*- coding: utf-8 -*-
"""v2.3.9 — 0원 자동 그림 검수 (무료 Gemini Vision).

성재님 2026-12-15
  "왜 사람 얼굴이 뭉개져 있어. 네가 제대로 좀 해 보라고."
  "필요한 무료 프로그램들이 있으면 어플로 연결해서 쓰면 되잖아. 장착해서."

무엇을 하나
  무료 그림 엔진(Pollinations·Hugging Face)으로 그림을 그린 뒤, PC에 이미 넣어 둔
  **무료 Gemini 키(설정 ③, 0원)** 로 그 그림을 짧게 들여다본다.

  ① 사람 얼굴이 뭉개졌는가 (melted / distorted / uncanny face, 손가락이 이상한가)
  ② 한국사인데 일본 기모노·유럽 성·현대 원룸이 나왔는가
  ③ 글자·워터마크·로고가 박혔는가, 너무 흐리거나 빈 그림인가

  불량이면 `engine/images.py` 가 프롬프트를 보완해 최대 2번 다시 그린다.
  (1차 = 같은 장면을 더 단순·강한 금지 문구로, 2차 = 얼굴 문제면 사람을 빼고 건축·유물·풍경으로)

원칙
  · 0원 — 무료 Gemini 키만 쓴다. 유료 키(paidGeminiKey)는 절대 쓰지 않는다.
  · 키가 없거나 할당량이 끝났거나 인터넷이 끊기면 **조용히 통과**한다(규칙 기반 필터는 그대로 돈다).
  · 한 편에 너무 많이 부르지 않는다(기본 14장 · 시간 예산 4분). 영상 제작이 검수 때문에 멈추지 않게.
  · 판정은 '보이는 것'만. 뒤에서 본 먼 인물·작은 인물은 정상이다.
"""
import base64
import io
import json
import os
import re
import time

PROBLEM_KO = {"face": "얼굴 뭉개짐", "cross_culture": "기모노·유럽 성", "modern": "현대 물건",
              "text": "글자·워터마크", "lowres": "저해상도·흐림", "other": "기타"}
PROBLEMS = tuple(PROBLEM_KO.keys())
MAX_CALLS = 14           # 한 편에 검수할 최대 장수 (0원 한도·시간 보호)
TIME_BUDGET = 240.0      # 검수에 쓸 최대 시간(초)
MAX_SIDE = 768           # Gemini 에 보낼 때 줄이는 긴 변(토큰·시간 절약)

PROMPT = """You are a strict picture editor for a Korean history documentary on YouTube.
Look at the image and judge ONLY what is visible.

Report these problems:
- "face": a human face is melted, distorted, smeared, uncanny, deformed, or a hand has extra/missing fingers
- "cross_culture": a KOREAN history scene shows Japanese kimono/yukata/samurai/tatami, a European castle or Gothic fortress, or other clearly non-Korean costume/architecture
- "modern": modern apartment blocks, modern glass windows, cars, power lines, road signs, or 21st-century objects in a pre-modern Korean scene
- "text": watermark, caption, logo, lettering or subtitles inside the picture
- "lowres": very low resolution, heavy blur, or an almost empty/abstract picture

Normal and acceptable: a small figure seen from behind or in side profile, distant anonymous crowds, dark night or firelight scenes, period-accurate props.
Be strict about faces only when a face is clearly the subject or clearly malformed.

Answer with ONLY this JSON and nothing else:
{"ok": true or false, "problems": ["face"], "reason": "one short sentence"}

If the picture is fine, answer {"ok": true, "problems": [], "reason": "clean"}.
"""


def keys_from_settings(settings):
    """무료 Gemini 키만 꺼낸다 — 유료 키(paidGeminiKey)는 쓰지 않는다."""
    settings = settings or {}
    keys = settings.get("geminiKeys") or []
    if isinstance(keys, str):
        keys = re.split(r"[\n,;]+", keys)
    out = []
    for k in keys:
        k = str(k or "").strip()
        if k and k not in out:
            out.append(k)
    return out


def available(settings):
    """검수를 돌릴 수 있는가 — 무료 Gemini 키가 하나라도 있으면 True."""
    return bool(keys_from_settings(settings))


def _image_b64(path, max_side=MAX_SIDE):
    """그림 → (mime, base64). 긴 변을 max_side 로 줄여 토큰·시간을 아낀다."""
    from PIL import Image
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        s = min(1.0, float(max_side) / max(1, max(w, h)))
        if s < 0.999:
            im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=82)
    return "image/jpeg", base64.b64encode(buf.getvalue()).decode("ascii")


def parse_verdict(text):
    """Gemini 응답 → {'ok','problems','reason'}. 형식이 깨져도 안전하게 해석한다."""
    raw = str(text or "").strip()
    if not raw:
        return {"ok": True, "problems": [], "reason": "빈 응답", "parsed": False}
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    obj = None
    try:
        obj = json.loads(raw)
    except Exception:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
            except Exception:
                obj = None
    if not isinstance(obj, dict):
        low = raw.lower()
        if any(w in low for w in ("\"ok\": false", "ok: false", "false")):
            probs = [p for p in PROBLEMS if p in low]
            return {"ok": False, "problems": probs or ["other"],
                    "reason": raw[:120], "parsed": True}
        return {"ok": True, "problems": [], "reason": raw[:120], "parsed": False}
    ok = obj.get("ok")
    if isinstance(ok, str):
        ok = ok.strip().lower() not in ("false", "no", "0")
    probs = obj.get("problems") or []
    if isinstance(probs, str):
        probs = [probs]
    clean = []
    for p in probs:
        p = str(p or "").strip().lower()
        if p in PROBLEMS and p not in clean:
            clean.append(p)
        elif p and "other" not in clean:
            clean.append("other")
    # ok 가 없으면 problems 로 판단
    ok = (not clean) if ok is None else bool(ok)
    if not ok and not clean:
        clean = ["other"]
    if ok:
        clean = []
    return {"ok": bool(ok), "problems": clean, "reason": str(obj.get("reason") or "")[:140],
            "parsed": True}


def verdict_text(judge):
    """로그·검수보고에 쓰는 한 줄."""
    judge = judge or {}
    if judge.get("skipped"):
        return "검수 건너뜀 (%s)" % judge["skipped"]
    probs = judge.get("problems") or []
    if not probs:
        return "검수 통과"
    names = [PROBLEM_KO.get(p, p) for p in probs]
    return "검수 불량 — " + " · ".join(names) + ((" (%s)" % judge["reason"]) if judge.get("reason") else "")


class Reviewer:
    """무료 Gemini Vision 검수기. 어떤 경우에도 예외를 밖으로 던지지 않는다."""

    def __init__(self, keys, log=print, max_calls=MAX_CALLS, budget=TIME_BUDGET, gemini=None):
        self.keys = [str(k).strip() for k in (keys or []) if str(k or "").strip()]
        self.log = log or (lambda *_: None)
        self.max_calls = int(max_calls or MAX_CALLS)
        self.budget = float(budget or TIME_BUDGET)
        self.calls = 0
        self.deadline = time.time() + self.budget
        self.broken = not self.keys
        self.last_error = ""
        self._gem = gemini
        if self._gem is None and self.keys:
            try:
                from . import script as script_mod
                self._gem = script_mod.Gemini(self.keys, log=self.log)
            except Exception as ex:      # 키 모양이 이상해도 제작은 계속
                self.broken = True
                self.last_error = str(ex)[:120]

    @property
    def available(self):
        return bool(self._gem) and not self.broken and self.calls < self.max_calls \
            and time.time() < self.deadline

    def judge(self, path, scene=None, extra=""):
        """그림 1장 → {'ok','problems','reason'}. 실패하면 통과로 본다(제작을 막지 않는다)."""
        if not self.available:
            return {"ok": True, "problems": [], "reason": "", "skipped": "검수 꺼짐·한도"}
        if not path or not os.path.isfile(path):
            return {"ok": True, "problems": [], "reason": "", "skipped": "그림 없음"}
        self.calls += 1
        try:
            mime, b64 = _image_b64(path)
        except Exception as ex:
            self.last_error = "그림을 읽지 못했습니다: %s" % str(ex)[:100]
            return {"ok": True, "problems": [], "reason": "", "skipped": "읽기 실패"}
        ask = PROMPT
        context = _scene_context(scene)
        if context:
            ask += "\nScene context (Korean history documentary): " + context + "\n"
        if extra:
            ask += extra + "\n"
        try:
            text = self._gem.generate_with_images(
                ask, [{"mime": mime, "b64": b64}], max_tokens=256, temperature=0.0,
                json_mode=True, tries=2)
        except Exception as ex:
            # 한도(429)·차단·네트워크 — 이번 편에서는 검수를 접는다(규칙 기반은 계속 돈다)
            self.broken = True
            self.last_error = str(ex)[:160]
            self.log("그림 자동 검수를 접습니다(제작은 계속): %s" % self.last_error)
            return {"ok": True, "problems": [], "reason": "", "skipped": "검수 오류"}
        verdict = parse_verdict(text)
        return verdict


def _scene_context(scene):
    """장면 설명·제목에서 검수에 필요한 맥락만 짧게."""
    scene = scene or {}
    bits = []
    for key in ("heading", "keyword_ko", "imagePromptEn"):
        v = str(scene.get(key) or "").strip()
        if v:
            bits.append(v[:90])
    return " / ".join(bits)[:240]


def make_reviewer(settings, log=print, gemini=None):
    """설정 → Reviewer. 키가 없거나 꺼져 있으면 None."""
    settings = settings or {}
    if settings.get("imageReview") is False:
        return None
    keys = keys_from_settings(settings)
    if not keys:
        return None
    try:
        return Reviewer(keys, log=log, gemini=gemini)
    except Exception:
        return None


def review_stats(judged=None, fixed=None, reviewer=None):
    """검수보고용 요약."""
    judged = int(judged or 0)
    fixed = int(fixed or 0)
    if not reviewer:
        return {"used": False, "judged": 0, "fixed": 0}
    return {"used": True, "judged": judged, "fixed": fixed,
            "calls": int(getattr(reviewer, "calls", 0)),
            "maxCalls": int(getattr(reviewer, "max_calls", MAX_CALLS)),
            "error": str(getattr(reviewer, "last_error", "") or "")[:160]}


def summary_text(stats):
    """로그 한 줄 — '그림 자동 검수: 12장 중 3장 다시 그림 (0원)'"""
    stats = stats or {}
    if not stats.get("used"):
        return ""
    if not stats.get("judged"):
        return "그림 자동 검수: 이번 편에는 검수할 장면이 없었습니다"
    msg = "그림 자동 검수: %d장 중 %d장을 다시 그렸습니다 (0원 · 무료 Gemini Vision)" % (
        int(stats.get("judged") or 0), int(stats.get("fixed") or 0))
    if stats.get("error"):
        msg += " — 일부는 건너뜀: " + str(stats["error"])[:100]
    return msg
