# -*- coding: utf-8 -*-
"""v2.3.14 — 🎙️ Gemini 다큐 성우 (0원 우선 · 편당 약 50~120원).

왜: 성재님이 백제 편을 보고 "해설톤이 ai야" · "너무어색해"라고 했다.
   edge-tts 는 억양이 규칙적이라 다큐 해설이 기계적으로 들린다. Gemini TTS 는
   문장부호·호흡·강세를 스스로 만들고, '잠들기 전 듣는 세계사'(잘듣세)처럼
   잔잔하게 이어 읽는 톤을 style 로 지시할 수 있다.

2026-12 기준 Google AI Studio 공식 문서(ai.google.dev/gemini-api/docs/speech-generation):
  · 최신 모델 : gemini-3.8-flash-tts (2026-09) · gemini-3.8-flash-lite-tts
                 → Interactions API (POST /v1beta/interactions, response_format audio)
                 → 단일 요청은 WAV(24kHz 모노 16bit) 로 돌아온다
  · 예전 모델 : gemini-3.1-flash-tts-preview / gemini-2.5-pro-preview-tts /
                 gemini-2.5-flash-preview-tts → generateContent + speechConfig
  · 2.5-flash-preview-tts 는 2026-11-17 종료 예정이라 **1순위로 쓰지 않는다**(폴백 목록 맨 뒤).
  · 가격 : 무료 등급(Free Tier)은 텍스트 입력·오디오 출력 모두 0원.
            유료 등급은 2026-12-31 까지 입력 $0.50/1M · 오디오 $9.00/1M 토큰
            (오디오 1초 = 25토큰 → 10초에 $0.00225 → 5분 편 약 100원 안쪽).
  · 입력 한도 8,192 토큰 → 문단(문장) 단위로 잘라 부른다(engine/speech.py 가 이미 나눈다).

키 사용 순서 (성재님 2026-12-16 "무료로 그 정도 수준 만드는 방법 찾아"):
  ① 무료 Gemini 키 풀(설정 ①의 geminiKeys) → 0원
  ② 유료 키(paidGeminiKey) — 무료 키가 한도(429)에 걸렸을 때만
  ③ 다 실패하면 engine/speech.py 가 edge-tts 로 조용히 폴백한다(fail-safe)

성우 이름(voice): 공식 prebuilt 30종 중 다큐 남성에 맞는 것부터 고른다.
  Charon(정보형·차분) → Orus(단단) → Alnilam(단단·낮음) → Algenib(굵고 낮음)
  → Gacrux(성숙) → Iapetus(맑고 또렷) → Achird(친근) → Sulafat(따뜻)
  여성 프로파일은 Kore. 확장 보이스 라이브러리에 한국어 남성 낭독 voice 가 있으면
  그것을 먼저 쓴다(discover_korean_voice — 실패하면 위 prebuilt 로 그대로).
"""
import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from .util import ensure_dir

ROOT = "https://generativelanguage.googleapis.com/v1beta"
UA = "HistoryMaker/2.3.14 (python-urllib)"

# 1순위 최신 → 예전 preview (2.5-flash-preview-tts 는 종료 예정이라 맨 뒤)
MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts",
          "gemini-3.1-flash-tts-preview", "gemini-2.5-pro-preview-tts",
          "gemini-2.5-flash-preview-tts")
PRIMARY_MODEL = MODELS[0]
# Interactions API 로 부르는 모델 (3.8 계열). 나머지는 generateContent.
INTERACTION_MODELS = ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts")

DEFAULT_VOICE = "Charon"
VOICES = (
    ("Charon", "차분한 남성 (정보형) · 기본"),
    ("Orus", "단단한 남성"),
    ("Alnilam", "단단하고 낮은 남성"),
    ("Algenib", "굵고 낮은 남성"),
    ("Gacrux", "성숙한 남성"),
    ("Iapetus", "맑고 또렷한 남성"),
    ("Achird", "친근한 남성"),
    ("Sulafat", "따뜻한 목소리"),
    ("Kore", "단호한 여성"),
    ("Aoede", "산뜻한 여성"),
)
VOICE_NAMES = tuple(v[0] for v in VOICES)

# v2.3.27 — TTS 모델이 실제로 받는 prebuilt 성우 이름(영문 소문자 기준).
#   확장 보이스 라이브러리(/voices?language_code=ko-KR)에서 발견한 'ko-kr-advisor-1' 같은 id 는
#   TTS 모델이 `400 Voice name ko-kr-advisor-1 is not supported. Allowed voice names are: ...` 로
#   거부한다(2026-12-18 인경궁 실측 — 그래서 Gemini 성우가 통째로 edge-tts 로 폴백됐다).
PREBUILT_VOICE_NAMES = tuple(sorted(set(
    [n.lower() for n in VOICE_NAMES] +
    ["achernar", "achird", "algenib", "algieba", "alnilam", "aoede", "autonoe", "callirrhoe",
     "charon", "despina", "enceladus", "erinome", "fenrir", "gacrux", "iapetus", "kore",
     "laomedeia", "leda", "orus", "puck", "pulcherrima", "rasalgethi", "sadachbia",
     "sadaltager", "schedar", "sulafat", "umbriel", "vindemiatrix", "zephyr",
     "zubenelgenubi"])))


def is_prebuilt_voice(name):
    """v2.3.27 — TTS 모델이 받아 주는 prebuilt 성우 이름인가(대소문자 무관)."""
    return str(name or "").strip().lower() in PREBUILT_VOICE_NAMES


def canonical_voice(name):
    """받아 주는 이름이면 VOICES 표기의 이름으로 돌려준다(모르는 이름이면 '')."""
    low = str(name or "").strip().lower()
    if not low:
        return ""
    for n in VOICE_NAMES:
        if n.lower() == low:
            return n
    return low if low in PREBUILT_VOICE_NAMES else ""

# 프로파일별 기본 성우 (engine/speech.VOICE_PROFILES 와 짝)
PROFILE_VOICE = {
    "doc_male_calm": "Charon",
    "doc_male_deep": "Alnilam",
    "doc_male_soft": "Iapetus",
    "doc_female_calm": "Kore",
}

# 다큐 내레이션 톤 — 잠들기 전 듣는 세계사(잘듣세) 결.
#   3.8 모델은 text 를 '읽을 대본'으로만 쓰므로, 말투 지시는 style 로만 보낸다.
# v2.3.28 — "목소리가 너무느려"(hm-12) — 감속을 지시하지 않고 정속으로.
#   "톤이 낭독톤이어야해. 낮게" (신비한 지식도서관) — deep, calm, low-pitched documentary narration.
# v2.3.30 — 성재님 "인경궁 … 유료로만들어서좋은데 성우는 ai티가 너무나":
#   낭독(=책 읽기) 느낌을 빼고 '한 사람에게 말로 설명하듯' 지시를 넣는다.
#   문장 끝은 자연스럽게 내려가고, 쉼표·문장 사이 미세한 숨 호흡을 둔다.
#   (기존 시험이 low-pitched · calm · documentary · steady natural pace · no excitement · 'slow' 없음을 확인한다)
STYLE_DOC = ("natural Korean documentary narrator speaking warmly to one listener, like a real person, "
             "not reading aloud; deep, calm, low-pitched voice; steady natural pace; "
             "gentle natural falling intonation at the end of sentences, relaxed varied rhythm mid-sentence, "
             "soft natural breaths at commas and sentence breaks, clear pronunciation, "
             "warm but factual, no excitement, no melodrama, no rising quiz intonation, "
             "no exaggerated emphasis, no salesy or robotic delivery")
STYLE_DOC_KO = ("한 사람에게 차분하게 이야기해 주듯이, 책을 읽지 않고 말로 설명하는 느낌으로 낮고 차분하게, "
                "빠르지도 느리지도 않은 정속으로, 문장 끝은 자연스럽게 내려가며 쉼표와 문장 사이에 가벼운 숨을 쉬어 주세요.")

# v2.3.30 — 이 모델이 speech_metadata(style) 주석을 400 으로 거부하면 기억해 두고 다음부터는 본문만 보낸다
_NO_STYLE_MODELS = set()

# v2.3.23 — 🌙 수면 낭독: 더 낮고 느리게, 잠자리에서 속삭이듯 차분하게
STYLE_SLEEP = ("very calm, low, soft Korean sleep-story narrator for bedtime listening; "
               "slow unhurried pace with long gentle pauses, soothing and lulling, "
               "no excitement, no emphasis, no melodrama, no salesy or robotic delivery")

TIMEOUT = 90          # 문단 하나(6~10초 분량) 기다리는 시간
TRIES_PER_MODEL = 2   # (예전 이름 유지) 한 모델에서 먼저 시도할 '안 쉬는 무료 키' 수
FREE_TRY_PER_MODEL = TRIES_PER_MODEL
COOL_SEC = 90.0       # 429(분당 한도) 키 쉬는 시간
MAX_INPUT_CHARS = 1200  # 8,192 토큰 한도 안쪽으로 넉넉히


class GeminiTTSError(RuntimeError):
    """Gemini TTS 실패 — fatal 이면 키·모델을 바꿔도 소용없다."""

    def __init__(self, message, fatal=False, status=0, rate_limited=False):
        RuntimeError.__init__(self, message)
        self.fatal = bool(fatal)
        self.status = int(status or 0)
        self.rate_limited = bool(rate_limited)


_COOL = {}      # key → 쉬는 만료 시각
_DEAD = set()   # 잘못된 키


# ------------------------------------------------------------------ 설정 해석
def key_pool(settings, free_only=False):
    """쓸 키 목록 — 무료 키 먼저, 유료 키는 마지막(무료가 한도에 걸렸을 때만)."""
    s = settings or {}
    out = []
    for k in (s.get("geminiKeys") or []):
        k = str(k or "").strip()
        if k and k not in out:
            out.append(k)
    if not free_only:
        paid = str(s.get("paidGeminiKey") or "").strip()
        if paid and paid not in out:
            out.append(paid)
    return out


def available(settings, free_only=False):
    return bool(key_pool(settings, free_only=free_only))


def voice_for_profile(profile, settings=None):
    """설정의 geminiVoice > 프로파일 기본 > DEFAULT_VOICE."""
    s = settings or {}
    pick = canonical_voice(s.get("geminiVoice"))
    if pick:
        return pick
    return PROFILE_VOICE.get(str(profile or ""), DEFAULT_VOICE)


def style_text(settings=None):
    """말투 지시 — 설정에서 직접 바꿀 수 있고, 기본은 잘듣세 결의 잔잔한 다큐(수면 모드는 더 낮게)."""
    s = settings or {}
    custom = str(s.get("geminiStyle") or "").strip()
    if custom:
        return custom
    if str(s.get("mode") or "").strip().lower() == "sleep":
        return STYLE_SLEEP
    return STYLE_DOC


def model_chain(settings=None):
    """시도할 모델 순서 — 설정에서 하나를 고르면 그것부터."""
    s = settings or {}
    pick = str(s.get("geminiTtsModel") or "").strip()
    if pick in MODELS:
        return (pick,) + tuple(m for m in MODELS if m != pick)
    return MODELS


# ------------------------------------------------------------------ 요청 본문
def interaction_body(text, voice, style, model=PRIMARY_MODEL, mime="audio/wav"):
    """Interactions API 본문 (3.8 계열 · REST)."""
    part = {"type": "text", "text": str(text or "")}
    if style:
        part["annotations"] = [{"type": "speech_metadata", "style": str(style)}]
    return {
        "model": model,
        "input": [{"type": "user_input", "content": [part]}],
        "response_format": {"type": "audio", "mime_type": mime},
        "generation_config": {"speech_config": [{"voice": str(voice)}]},
        "store": False,
    }


def interaction_body_minimal(text, voice, style, model=PRIMARY_MODEL):
    """Interactions API 대안 본문 — 위 형식이 400 이면 한 번 더 시도한다(API 판차이 대미)."""
    return {
        "model": model,
        "input": [{"type": "text", "text": str(text or "")}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": str(voice)}]},
    }


def speech_body(text, voice, style="", model=""):
    """generateContent 본문 (3.1 · 2.5 preview 계열).

    v2.3.20 — `speech_metadata` 는 **3.8 모델 전용**이다. 3.1/2.5 preview 에 넣으면
    `400 Speech metadata is not supported for this model` 로 거부된다(실측 2026-12-18).
    그래서 generateContent 본문에는 말투 지시(style)를 넣지 않는다 — 글(text)만 그대로 보낸다.
    """
    part = {"text": str(text or "")}
    return {
        "contents": [{"role": "user", "parts": [part]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": str(voice)}}},
        },
    }


def _headers(key):
    return {"x-goog-api-key": str(key), "Content-Type": "application/json", "User-Agent": UA}


def _post(path, payload, key, timeout=TIMEOUT):
    req = urllib.request.Request(ROOT + path, data=json.dumps(payload).encode("utf-8"),
                                 method="POST", headers=_headers(key))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8", "replace")
        except Exception:
            pass
        raise _error(e.code, body)
    except urllib.error.URLError as e:
        raise GeminiTTSError("Gemini TTS 에 연결하지 못했습니다 (%s)" % str(getattr(e, "reason", e))[:120])
    except TimeoutError:
        raise GeminiTTSError("Gemini TTS 응답이 오래 걸려 끊겼습니다")


def _error(status, body):
    try:
        j = json.loads(body or "{}")
        msg = str((j.get("error") or {}).get("message") or j)[:240]
    except Exception:
        msg = str(body)[:200]
    low = msg.lower()
    if status == 429 or "quota" in low or "resource_exhausted" in low:
        return GeminiTTSError("한도(429) — 다음 키로 넘어갑니다 (%s)" % msg[:120],
                              status=status, rate_limited=True)
    if status == 400 and ("api key not valid" in low or "api_key_invalid" in low):
        return GeminiTTSError("Gemini 키가 올바르지 않습니다", fatal=True, status=status)
    if status in (401, 403):
        return GeminiTTSError("이 키로는 Gemini TTS 를 쓸 수 없습니다 (%s)" % msg[:120],
                              status=status)
    if status == 404 or "not found" in low:
        return GeminiTTSError("모델을 찾지 못했습니다 (%s)" % msg[:120], status=status)
    if status in (500, 502, 503, 504):
        return GeminiTTSError("Gemini 서버가 잠시 응답하지 않습니다 (%s)" % msg[:100], status=status)
    return GeminiTTSError("Gemini TTS 실패 (%d): %s" % (status, msg[:180]), status=status)


# ------------------------------------------------------------------ 응답에서 소리 꺼내기
def _b64_candidates(node, out=None):
    """응답 JSON 어디에 있든 base64 'data' 문자열을 모은다 (API 판이 바뀌어도 견디게)."""
    out = out if out is not None else []
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("data", "audio", "audioData", "bytesBase64Encoded") and isinstance(v, str) \
                    and len(v) > 400:
                out.append(v)
            else:
                _b64_candidates(v, out)
    elif isinstance(node, list):
        for v in node:
            _b64_candidates(v, out)
    return out


def audio_bytes(resp):
    """응답 → 오디오 바이트. WAV(RIFF)면 그대로, PCM 이면 그대로(뒤에서 ffmpeg 이 해석)."""
    if not isinstance(resp, dict):
        raise GeminiTTSError("Gemini TTS 응답을 읽지 못했습니다")
    if resp.get("error"):
        raise _error(int((resp.get("error") or {}).get("code") or 500),
                     json.dumps(resp.get("error"), ensure_ascii=False))
    best = b""
    for cand in _b64_candidates(resp):
        try:
            raw = base64.b64decode(cand)
        except Exception:
            continue
        if raw[:4] == b"RIFF" or raw[:3] == b"ID3" or raw[:2] in (b"\xff\xfb", b"\xff\xf3"):
            return raw
        if len(raw) > len(best):
            best = raw
    if best:
        return best
    raise GeminiTTSError("Gemini 응답에 소리가 없습니다 (%s)" % json.dumps(resp)[:180])


def save_audio(raw, path, ffmpeg=None):
    """오디오 바이트 → 48kHz 모노 WAV (RIFF/PCM/기타 모두 ffmpeg 이 정리)."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    tmp = path + ".raw"
    with open(tmp, "wb") as f:
        f.write(raw)
    try:
        if ffmpeg:
            from .util import run
            if raw[:4] == b"RIFF":
                run([ffmpeg, "-v", "error", "-y", "-i", tmp, "-ar", "48000", "-ac", "1",
                     "-c:a", "pcm_s16le", path], check=True)
            else:
                # Gemini 2.5/3.1 preview 는 헤더 없는 24kHz 모노 16bit PCM 으로 준다
                run([ffmpeg, "-v", "error", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1",
                     "-i", tmp, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", path],
                    check=True)
        else:
            with open(path, "wb") as f:
                f.write(raw)
        return path
    finally:
        try:
            os.remove(tmp)
        except Exception:
            pass


# ------------------------------------------------------------------ 한국어 목소리 찾기 (선택)
def discover_korean_voice(key, timeout=15):
    """확장 보이스 라이브러리에서 한국어 남성 낭독 voice 를 찾는다 (없으면 '').

    실패해도 제작에는 영향이 없다 — 부르는 쪽이 prebuilt(Charon) 로 그대로 간다.
    """
    if not str(key or "").strip():
        return ""
    q = urllib.parse.urlencode({"language_code": "ko-KR", "gender": "male", "page_size": 20})
    req = urllib.request.Request(ROOT + "/voices?" + q, headers=_headers(key))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return ""
    for v in (d.get("voices") or []):
        vid = str(v.get("id") or v.get("name") or "").strip()
        if not vid:
            continue
        ctx = " ".join([str(x) for x in (v.get("contexts") or [])]).lower()
        if "narrat" in ctx or "audiobook" in ctx or "documentary" in ctx:
            return vid
    for v in (d.get("voices") or []):
        vid = str(v.get("id") or v.get("name") or "").strip()
        if vid:
            return vid
    return ""


def korean_voice_or_default(settings, key):
    """v2.3.27 — 확장 보이스 라이브러리에서 찾은 이름이라도 TTS 모델이 받는 prebuilt 만 쓴다.

    'ko-kr-advisor-1' 처럼 TTS 에서 400 으로 거부되는 id 를 그대로 쓰면 문단 전부가 실패해
    성우 전체가 edge-tts 로 폴백된다 → 받지 않는 이름은 버리고 기본 성우(Charon 등)를 쓴다.
    """
    s = settings or {}
    if not bool(s.get("geminiUseKoVoice", True)):
        return ""
    cached = canonical_voice(s.get("geminiKoVoice"))
    if cached:
        return cached
    try:
        return canonical_voice(discover_korean_voice(key))
    except Exception:
        return ""


# ------------------------------------------------------------------ 합성
def _order_keys(keys, paid_key=""):
    """지금 안 쉬는 무료 키 → (다음에) 유료 키 → 쉬는 키(곧 풀리는 순).

    v2.3.20 — 유료 키(마지막)가 무료 키 뒤에 묻혀 영영 차례가 오지 않던 문제를 고친다:
      무료 키가 전부 쉬는 중이면 유료 키를 **맨 앞**에 둔다(무료 키가 한도일 때만 쓴다).
    """
    now = time.time()
    alive = [k for k in keys if k not in _DEAD]
    paid = str(paid_key or "").strip()
    if paid not in alive:
        paid = ""
    ready_free = [k for k in alive if k != paid and _COOL.get(k, 0) <= now]
    cooled_free = [k for k in alive if k != paid and _COOL.get(k, 0) > now]
    cooled_free.sort(key=lambda k: _COOL.get(k, 0))
    ready_paid = [paid] if (paid and _COOL.get(paid, 0) <= now) else []
    cooled_paid = [paid] if (paid and _COOL.get(paid, 0) > now) else []
    return ready_free + ready_paid + cooled_free + cooled_paid


def _keys_for_try(keys, paid_key="", ready_only=False):
    """이번 모델에서 시도할 키 — 안 쉬는 무료 키(최대 2개) → 유료 키 → (다시 시작하면) 곧 풀리는 키 1개.

    v2.3.81(재배포) — ready_only=True 면 **쉬는 키는 건드리지 않는다**. 한 편 모델 고정모드에서
    아직 쿨다운이 안 끝난 키를 건드리면 429 → _COOL[key] 가 또 90초로 늘어나 키가 영영 안 풀린다
    (v2.3.81 첫 배포 재제작이 10라운드 내내 429만 받고 중단된 원인). 빈 목록이면 부르는 쪽이
    cool_wait_seconds() 만큼 기다렸다가 같은 모델로 다시 부른다.
    """
    now = time.time()
    alive = [k for k in keys if k not in _DEAD]
    paid = str(paid_key or "").strip()
    if paid not in alive:
        paid = ""
    ready_free = [k for k in alive if k != paid and _COOL.get(k, 0) <= now]
    cooled_free = [k for k in alive if k != paid and _COOL.get(k, 0) > now]
    cooled_free.sort(key=lambda k: _COOL.get(k, 0))
    out = list(ready_free[:max(1, int(FREE_TRY_PER_MODEL))])
    if paid and _COOL.get(paid, 0) <= now:
        out.append(paid)
    if not out and cooled_free and not ready_only:
        out.append(cooled_free[0])
    return out


def cool_wait_seconds(settings=None, free_only=False):
    """모든 키가 한도(429)로 쉬는 중일 때, 하나라도 다시 쓸 수 있게 되는 데 남은 초(0이면 지금 쓸 키가 있음)."""
    s = settings or {}
    keys = [k for k in key_pool(s, free_only=free_only) if k not in _DEAD]
    if not keys:
        return 0.0
    now = time.time()
    waits = [max(0.0, float(_COOL.get(k, 0)) - now) for k in keys]
    return round(min(waits), 1) if min(waits) > 0 else 0.0


def is_retryable_error(ex):
    """v2.3.81 — 같은 모델·같은 성우로 다시 불러 볼 만한 일시 오류인가(429 · 5xx · 연결 실패).

    한 편 성우 일관성 하드 가드가 '다른 모델·다른 성우로 넘어가지 않고 같은 성우로 재시도'할지
    판단하는 데 쓴다. 400(형식·성우 거부)·401/403·fatal 은 같은 성우로 다시 불러도 소용없다.
    """
    if not isinstance(ex, GeminiTTSError):
        return False
    if getattr(ex, "fatal", False):
        return False
    status = int(getattr(ex, "status", 0) or 0)
    return bool(getattr(ex, "rate_limited", False)) or status in (0, 429, 500, 502, 503, 504)


def synthesize(text, out_path, settings=None, ffmpeg=None, log=None, free_only=False,
               voice="", only_model="", used=None):
    """문단 하나 → WAV.

    v2.3.81 — only_model 을 주면 **그 모델 하나만** 쓴다(한 편 성우 일관성 하드 가드).
    한 편 안에서 429 를 만나 다른 모델(3.8-flash-lite · 3.1-preview · 2.5-preview)로 갈아타면
    같은 'Charon' 이름이어도 모델마다 목소리·말투가 달라 v2.3.79 15분편처럼 후반부 목소리가
    바뀐다. only_model 을 준 쪽은 실패 시 같은 모델로 재시도하고, 끝내 실패하면 편 전체를 중단한다.
    used(dict) 를 주면 실제로 합성한 model·voice 를 적어 준다(문단별 성우 기록용).
    실패하면 GeminiTTSError (only_model 이 없는 기존 호출은 speech.py 가 예전처럼 다음 모델로 간다).
    """
    log = log or (lambda *_: None)
    text = str(text or "").strip()
    if not text:
        raise GeminiTTSError("읽을 문장이 비어 있습니다", fatal=True)
    if len(text) > MAX_INPUT_CHARS:
        text = text[:MAX_INPUT_CHARS]
    s = settings or {}
    keys = key_pool(s, free_only=free_only)
    if not keys:
        raise GeminiTTSError("Gemini 키가 없습니다", fatal=True)
    paid_key = "" if free_only else str(s.get("paidGeminiKey") or "").strip()
    if paid_key not in keys:
        paid_key = ""
    fallback_voice = voice_for_profile(s.get("voiceProfile"), s)
    voice = str(voice or "").strip() or fallback_voice
    if not is_prebuilt_voice(voice):
        # v2.3.27 — 확장 라이브러리 이름(ko-kr-advisor-1 등)을 모델이 400 으로 거부한다
        log("Gemini TTS 가 받지 않는 성우 이름 '%s' — 기본 성우 '%s' 로 씁니다" % (voice, fallback_voice))
        voice = fallback_voice
    style = style_text(s)
    last = None
    lock_model = str(only_model or "").strip()
    models = (lock_model,) if lock_model else tuple(model_chain(s))

    def _call_once(model, key, v):
        if model in INTERACTION_MODELS:
            if model in _NO_STYLE_MODELS:
                resp = _post("/interactions", interaction_body_minimal(text, v, style, model), key)
            else:
                try:
                    resp = _post("/interactions", interaction_body(text, v, style, model), key)
                except GeminiTTSError as ex0:
                    if ex0.status != 400:
                        raise
                    # 형식이 다른 판이면 말투 annotations 없이 한 번 더 — 이후에는 이 모델에 바로 본문만
                    _NO_STYLE_MODELS.add(model)
                    resp = _post("/interactions", interaction_body_minimal(text, v, style, model), key)
        else:
            path = "/models/%s:generateContent" % urllib.parse.quote(model)
            resp = _post(path, speech_body(text, v, style, model), key)
        raw = audio_bytes(resp)
        if len(raw) < 1200:
            raise GeminiTTSError("Gemini 소리가 너무 짧습니다 (%d bytes)" % len(raw))
        return raw

    for model in models:
        # v2.3.20 — 모델마다: 안 쉬는 무료 키(최대 2개) → 유료 키 → (다 쉬는 중이면) 곧 풀리는 키 1개.
        #   유료 키가 무료 키 목록 맨 뒤에 묻혀 한 번도 쓰이지 못하던 문제를 고친다.
        # v2.3.81(재배포) — 모델 고정모드(only_model)는 쉬는 키를 건드리지 않는다(쿨다운 연장 방지).
        _try_keys = _keys_for_try(keys, paid_key, ready_only=bool(lock_model))
        if not _try_keys:
            last = GeminiTTSError("한도(429) — 모든 키가 쉬는 중입니다 (%.0f초 뒤 같은 성우로 다시)"
                                  % cool_wait_seconds(s, free_only=free_only),
                                  status=429, rate_limited=True)
            if len(models) <= 1:
                raise last
            continue
        for key in _try_keys:
            is_paid = bool(paid_key) and key == paid_key
            try:
                raw = _call_once(model, key, voice)
                if is_paid:
                    log("Gemini TTS 유료 키로 합성했습니다 (모델 %s)" % model)
                if isinstance(used, dict):
                    try:
                        used.update({"model": model, "voice": voice, "paid": bool(is_paid)})
                    except Exception:
                        pass
                return save_audio(raw, out_path, ffmpeg)
            except GeminiTTSError as ex:
                last = ex
                low_msg = str(ex).lower()
                if (ex.status == 400 and "voice" in low_msg
                        and ("not supported" in low_msg or "allowed voice" in low_msg)
                        and voice != fallback_voice):
                    if lock_model:
                        # v2.3.81 — 한 편 성우 고정: 이 문단만 다른 성우로 바꿔 읽지 않는다
                        raise GeminiTTSError(
                            "Gemini TTS 가 성우 '%s' 를 거부해 '%s' 로 바꿔야 하는데, 한 편 성우 고정 규칙으로 "
                            "바꿀 수 없습니다" % (voice, fallback_voice), fatal=True, status=400)
                    # v2.3.27 — 이 모델이 그 성우 이름만 거부한 것 → 기본 성우로 한 번 더
                    log("Gemini TTS 성우 '%s' 를 이 모델이 받지 않습니다 — 기본 성우 '%s' 로 다시 부릅니다"
                        % (voice, fallback_voice))
                    voice = fallback_voice
                    try:
                        raw = _call_once(model, key, voice)
                        if is_paid:
                            log("Gemini TTS 유료 키로 합성했습니다 (모델 %s)" % model)
                        if isinstance(used, dict):
                            try:
                                used.update({"model": model, "voice": voice, "paid": bool(is_paid)})
                            except Exception:
                                pass
                        return save_audio(raw, out_path, ffmpeg)
                    except GeminiTTSError as ex2:
                        last = ex2
                        ex = ex2
                if ex.rate_limited:
                    _COOL[key] = time.time() + COOL_SEC
                    log("Gemini TTS 한도(429) — 다음 키로 (모델 %s%s)"
                        % (model, ", 유료 키" if is_paid else ""))
                    continue
                if ex.status == 400 and "키" in str(ex):
                    _DEAD.add(key)
                    continue
                if ex.status == 404:
                    log("Gemini TTS 모델 %s 없음 — 다음 모델" % model)
                    break
                if ex.status == 400:
                    # 본문 형식이 이 키/모델과 맞지 않는다 → 다음 모델로 (제작은 edge-tts 폴백)
                    log("Gemini TTS %s 형식 거부 (400) — 다음 모델로" % model)
                    break
                if ex.status in (401, 403):
                    # 이 키로는 못 쓴다 — 다음 키로 (유료 키면 키를 바꿔도 같다)
                    if is_paid:
                        break
                    continue
                if ex.status in (0, 500, 502, 503, 504):
                    time.sleep(1.5)
                    continue
                raise
    if last:
        raise last
    raise GeminiTTSError("Gemini TTS 호출에 실패했습니다. 잠시 뒤 다시 시도해 주세요.")


def status(settings=None):
    """화면 표시용 — 쓸 수 있는지, 어떤 모델·목소리인지."""
    s = settings or {}
    free = key_pool(s, free_only=True)
    pool = key_pool(s)
    return {
        "ok": bool(pool),
        "freeKeys": len(free),
        "paidKey": bool(str(s.get("paidGeminiKey") or "").strip()),
        "model": model_chain(s)[0],
        "models": list(MODELS),
        "voice": voice_for_profile(s.get("voiceProfile"), s),
        "voices": [{"name": n, "label": l} for n, l in VOICES],
        "style": STYLE_DOC,
        "styleKo": STYLE_DOC_KO,
        "freeTier": True,
        "wonPer1000Chars": 59,
    }
