# -*- coding: utf-8 -*-
"""v2.3.32 — Typecast API 공식 성우 연동 (용식 · ssfm-v30) + 20만 자 상한 안전 가드.

성재님 2026-12-22 — 타입캐스트 API 라이트(월 200,000크레딧)를 결제하고 금고에
`TYPECAST_API_KEY` 를 저장했다. 히스토리메이커가 공식 API 로 내레이션을 만든다.

· 음성 생성 : POST https://api.typecast.ai/v1/text-to-speech   (헤더 X-API-KEY)
               기본 보이스 Yongsik (tc_5feb2085cca1a479e73bac37) · 모델 ssfm-v30
· 잔여 크레딧: GET  https://api.typecast.ai/v1/users/me/subscription
               → {plan, credits:{plan_credits, used_credits}, limits:{...}}
· 200,000자 상한 안전 가드 — 남은 크레딧이 '요청 글자 수 + 안전 버퍼(기본 500자)'보다
  적으면 생성을 차단한다. Lite 플랜은 한도를 넘기면 $9(100,000크레딧)가 자동으로
  추가 결제되므로, 한도 안에서만 쓰도록 미리 막는다.
· 음량 정규화 — loudnorm (-13 ~ -12 LUFS) + alimiter 리미터.

키는 런타임에만 읽는다 — 설정.json 의 `typecastKey` 또는 환경변수 `TYPECAST_API_KEY`.
키 값은 코드·로그·파일 이름 어디에도 남기지 않는다.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import util

API_BASE = "https://api.typecast.ai"
TTS_URL = API_BASE + "/v1/text-to-speech"
SUBSCRIPTION_URL = API_BASE + "/v1/users/me/subscription"

DEFAULT_VOICE_NAME = "Yongsik"                       # 타입캐스트 '용식'
DEFAULT_VOICE_ID = "tc_5feb2085cca1a479e73bac37"     # Yongsik (2026-12-22 확인)
DEFAULT_MODEL = "ssfm-v30"
MODELS = ("ssfm-v30", "ssfm-v31", "ssfm-v21")
VOICE_ID_RE = re.compile(r"^(tc|uc)_[0-9a-fA-F]{16,40}$")   # 내장(tc_) · 본인 복제(uc_)

MAX_TEXT_CHARS = 2000          # Typecast 1회 요청 최대 글자 수
MONTHLY_CAP = 200000           # 200,000자 상한 (초과 시 $9 자동 결제 방지)
# v2.3.52 — 1편 「아침에 벌떡 일어나면 40~70대는 위험합니다」(lfRfBEGmkd8) 실제 제작
#   tts_gen.py 값 고정: Yongsik(tc_...bac37) · ssfm-v30 · kor · tempo 0.9 · emotion smart · volume 100 · pitch 0
DEFAULT_TEMPO = 0.9
DEFAULT_EMOTION = "smart"
DEFAULT_VOLUME = 100
DEFAULT_PITCH = 0
TEMPO_MIN = 0.5
TEMPO_MAX = 2.0
# 429·5xx 등 일시 오류는 다른 성우로 바꾸지 않고 같은 성우로 충분히 기다렸다 다시 시도한다.
RETRY_TRIES = 7                # 한 조각당 최대 시도(첫 요청 + 6회 재시도)
RETRY_BASE = 8.0               # 지수 백오프 시작(초)
RETRY_MAX = 180.0              # 한 번에 최대 대기(초)
RETRY_AFTER_MAX = 300.0        # 서버 Retry-After 상한(초)
_GATE_LOCK = threading.Lock()
_GATE_UNTIL = [0.0]            # 429 뒤 모든 작업이 함께 기다릴 시각(스레드 공용)
CREDIT_BUFFER = 500            # 안전 버퍼(자)
TARGET_LUFS = -13.0            # -13 ~ -12 LUFS
LUFS_MIN = -13.0
LUFS_MAX = -12.0
UA = "HistoryMaker/2.3.32 (typecast-tts; python-urllib)"
# v2.3.55 — API 키 점검: HTTP 헤더(X-API-KEY)는 latin-1 로만 보낼 수 있다.
#   한글·'…'·전각문자·줄바꿈이 섞이면 UnicodeEncodeError('ordinal not in range(256)') 로 죽는다
#   (2026-12-27 집 PC 실제 오류 — 저장된 키에 비ASCII 글자가 섞여 있었다).
KEY_ASCII_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")

# 음량 정규화 필터 — 방송 기준 -13 LUFS + 리미터(피크 -1dB)
LUFS_AF = "loudnorm=I=-13:TP=-1.0:LRA=7,alimiter=limit=0.95"


class BudgetError(RuntimeError):
    """200,000자 상한(추가 결제)을 막기 위해 생성을 차단할 때 올리는 오류."""


class TypecastError(RuntimeError):
    """Typecast 호출 오류 — fatal(월 한도·401·403 등)과 retryable(429·5xx)을 구분."""

    def __init__(self, message, status=0, fatal=False, retryable=False):
        RuntimeError.__init__(self, message)
        self.status = int(status or 0)
        self.fatal = bool(fatal)
        self.retryable = bool(retryable)


# ------------------------------------------------------------------ 키
def api_key(settings=None):
    """런타임 키 — 설정.json 의 typecastKey → 환경변수 TYPECAST_API_KEY."""
    s = settings if isinstance(settings, dict) else {}
    return str(s.get("typecastKey") or os.environ.get("TYPECAST_API_KEY") or "").strip()


def has_key(settings=None):
    return bool(api_key(settings))


def available(settings=None):
    return has_key(settings)


def key_problem(key_or_settings=None):
    """v2.3.55 — Typecast API 키 점검. 문제가 있으면 안내 문구, 없으면 "" (키 값은 절대 담지 않는다).

    전달: 설정 dict 또는 키 문자열. 값이 아니라 '어떤 종류의 글자가 몇 개'만 말한다.
    """
    try:
        if isinstance(key_or_settings, dict):
            k = api_key(key_or_settings)
        elif key_or_settings is None:
            k = api_key(None)
        else:
            k = str(key_or_settings).strip()
    except Exception:
        k = ""
    if not k:
        return "Typecast API 키가 없습니다."
    bad = [ch for ch in k if ord(ch) > 126 or ord(ch) < 33]
    if bad:
        kinds = []
        if any(ord(c) > 126 for c in bad):
            kinds.append("한글·‘…’ 같은 비ASCII 글자")
        if any(ord(c) < 33 for c in bad):
            kinds.append("공백·줄바꿈")
        return ("Typecast API 키에 %s가 %d개 섞여 있습니다 — 「Typecast 키 지우기」 후 실제 키만 그대로 다시 붙여넣어 주세요 "
                "(가린 키 ‘…’ 가 들어가면 이 오류가 납니다)." % ("·".join(kinds), len(bad)))
    if not KEY_ASCII_RE.match(k):
        return "Typecast API 키에 쓸 수 없는 글자가 있습니다 — 실제 키만 다시 붙여넣어 주세요."
    return ""


def key_looks_valid(settings=None):
    """v2.3.55 — 키가 있고 형식이 정상(ASCII · 충분한 길이)인가."""
    return bool(api_key(settings)) and not key_problem(settings)


def voice_id(settings=None):
    """설정의 보이스 ID — 없거나 형식이 틀리면 기본 용식(tc_...)."""
    s = settings if isinstance(settings, dict) else {}
    v = str(s.get("typecastVoiceId") or "").strip()
    return v if VOICE_ID_RE.match(v) else DEFAULT_VOICE_ID


def voice_name(settings=None):
    v = voice_id(settings)
    return DEFAULT_VOICE_NAME if v == DEFAULT_VOICE_ID else v


def model(settings=None):
    s = settings if isinstance(settings, dict) else {}
    m = str(s.get("typecastModel") or "").strip()
    return m if m in MODELS else DEFAULT_MODEL


def tempo(settings=None):
    """1편과 같은 말 빠르기 — 기본 0.9 (설정 typecastTempo 로만 바꾼다)."""
    s = settings if isinstance(settings, dict) else {}
    v = s.get("typecastTempo") if isinstance(s, dict) else None
    try:
        f = float(v) if str(v if v is not None else "").strip() else DEFAULT_TEMPO
    except Exception:
        f = DEFAULT_TEMPO
    return max(TEMPO_MIN, min(TEMPO_MAX, round(f, 2)))


def emotion(settings=None):
    """1편과 같은 톤 — 기본 smart prompt (typecastEmotion 으로만 바꾼다)."""
    s = settings if isinstance(settings, dict) else {}
    e = str(s.get("typecastEmotion") or "").strip()
    return e[:24] if e else DEFAULT_EMOTION


def target_lufs(value=None):
    """-13 ~ -12 LUFS 사이로 고정."""
    try:
        v = float(value if value is not None else TARGET_LUFS)
    except Exception:
        v = TARGET_LUFS
    return max(LUFS_MIN, min(LUFS_MAX, round(v, 1)))


def lufs_filter(lufs=None):
    """ffmpeg -af 문자열 — loudnorm(-13 ~ -12 LUFS) + alimiter 리미터."""
    return "loudnorm=I=%.1f:TP=-1.0:LRA=7,alimiter=limit=0.95" % target_lufs(lufs)


# ------------------------------------------------------------------ HTTP
def _open(req, timeout=20, opener=None):
    """요청 → 본문 bytes. 시험에서는 opener 로 갈아 끼운다."""
    if opener is not None:
        r = opener(req, timeout)
        return r.read() if hasattr(r, "read") else r
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def _err_text(ex):
    """오류 한 줄 — 키·긴 본문은 뺀다."""
    code = getattr(ex, "code", None)
    reason = getattr(ex, "reason", "") or str(ex)
    return ("HTTP %s %s" % (code, str(reason)[:80])).strip() if code else str(reason)[:120]


# ------------------------------------------------------------------ 잔여 크레딧
def parse_subscription(d):
    """GET /v1/users/me/subscription 응답 → 남은 크레딧(200,000자 상한 기준)."""
    d = d if isinstance(d, dict) else {}
    cr = d.get("credits") if isinstance(d.get("credits"), dict) else {}
    try:
        plan_credits = int(cr.get("plan_credits") or 0)
    except Exception:
        plan_credits = 0
    try:
        used = int(cr.get("used_credits") or 0)
    except Exception:
        used = 0
    if plan_credits <= 0:
        plan_credits = MONTHLY_CAP
    cap = min(MONTHLY_CAP, plan_credits)       # 200,000자 상한
    remaining = max(0, cap - used)
    return {"ok": True, "plan": str(d.get("plan") or ""),
            "planCredits": plan_credits, "usedCredits": used,
            "cap": cap, "remaining": remaining,
            "planRemaining": max(0, plan_credits - used)}


def subscription(key=None, settings=None, timeout=15, opener=None):
    """GET /v1/users/me/subscription — 잔여 크레딧 조회."""
    k = str(key).strip() if key is not None else api_key(settings)
    k = k or ""
    if not k:
        return {"ok": False, "error": "Typecast API 키가 없습니다. 설정 ③에 키를 넣어 주세요."}
    _prob = key_problem(k)
    if _prob:
        return {"ok": False, "error": _prob}
    req = urllib.request.Request(SUBSCRIPTION_URL, headers={
        "X-API-KEY": k, "Accept": "application/json", "User-Agent": UA})
    # v2.3.54 — 잔여 크레딧 확인이 429·5xx 로 잠깐 막히면(일시) 한두 번 더 물어본다
    #   (여기서 그냥 실패하면 성우 시작 전에 편 전체가 멈춘다 · 1.5초 → 3초)
    d = None
    for attempt in range(3):
        try:
            raw = _open(req, timeout=timeout, opener=opener)
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", "replace")
            d = json.loads(raw or "{}")
            break
        except urllib.error.HTTPError as ex:
            code = int(getattr(ex, "code", 0) or 0)
            if code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(min(4.0, 1.5 * (2 ** attempt)))
                continue
            return {"ok": False, "error": "Typecast 연결 실패: " + _err_text(ex)}
        except Exception as ex:
            if attempt < 2:
                time.sleep(min(4.0, 1.5 * (2 ** attempt)))
                continue
            return {"ok": False, "error": "Typecast 연결 실패: " + _err_text(ex)}
    out = parse_subscription(d if isinstance(d, dict) else {})
    out["checkedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    return out


# ------------------------------------------------------------------ 상한 가드
def guard_budget(chars, settings=None, sub=None, buffer=CREDIT_BUFFER, cap=MONTHLY_CAP,
                 opener=None, key=None):
    """요청 글자 수 + 안전 버퍼(500자)보다 남은 크레딧이 적으면 차단.

    반환: {ok, need, remaining, requested, buffer, cap, blocked, message}
      ok=False & blocked=True  → 200,000자 상한(추가 결제) 방지 차단
      ok=False & blocked=False → 키 없음·연결 실패(다른 오류)
    """
    try:
        n = int(chars or 0)
    except Exception:
        n = 0
    n = max(0, n)
    buf = max(0, int(buffer if buffer is not None else CREDIT_BUFFER))
    capn = int(cap or MONTHLY_CAP)
    need = n + buf
    out = {"ok": False, "requested": n, "buffer": buf, "need": need, "remaining": None,
           "cap": capn, "blocked": False, "message": ""}
    eff_key = api_key(settings) if key is None else str(key).strip()
    if not eff_key:
        out["message"] = "Typecast API 키가 없습니다."
        return out
    sub = sub if isinstance(sub, dict) else subscription(settings=settings, opener=opener,
                                                         key=eff_key)
    if not sub.get("ok"):
        out["message"] = str(sub.get("error") or "Typecast 잔여 크레딧을 확인하지 못했습니다.")
        return out
    rem = max(0, int(sub.get("remaining") or 0))
    out["remaining"] = rem
    if rem < need:
        out["blocked"] = True
        out["message"] = (
            "Typecast 크레딧 부족 — 생성을 차단했습니다. 남은 %s자 · 이번 요청 %s자(+안전 버퍼 %s자 = %s자). "
            "한도(%s자)를 넘기면 $9가 자동 추가 결제되므로 미리 막았습니다."
            % (format(rem, ","), format(n, ","), format(buf, ","), format(need, ","),
               format(capn, ",")))
        return out
    out["ok"] = True
    out["remainingAfter"] = rem - n
    return out


def remaining(settings=None, opener=None):
    """남은 크레딧(자) — 실패하면 None."""
    sub = subscription(settings=settings, opener=opener)
    return int(sub["remaining"]) if sub.get("ok") else None


# ------------------------------------------------------------------ 음성 생성
def chunk_text(text, limit=MAX_TEXT_CHARS):
    """1회 2,000자 제한에 맞춰 문장 경계로 나눈다."""
    limit = max(200, int(limit or MAX_TEXT_CHARS))
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return []
    if len(t) <= limit:
        return [t]
    sents = [x.strip() for x in re.split(r"(?<=[.!?。…])\s+", t) if x.strip()]
    out, cur = [], ""
    for s in sents:
        if len(s) > limit:                       # 문장 하나가 너무 길면 잘라서
            if cur:
                out.append(cur)
                cur = ""
            for i in range(0, len(s), limit):
                out.append(s[i:i + limit])
            continue
        joined = (cur + " " + s).strip() if cur else s
        if len(joined) > limit:
            out.append(cur)
            cur = s
        else:
            cur = joined
    if cur:
        out.append(cur)
    return out


def tts_payload(text, voice=None, model_name=None, lufs=None, previous_text="", next_text="",
                tempo_value=None, emotion_value=None):
    """POST /v1/text-to-speech 본문 — v2.3.52 1편(lfRfBEGmkd8) tts_gen.py 와 동일.

    prompt: {emotion_type: "smart", previous_text, next_text}
    output: {volume: 100, audio_pitch: 0, audio_tempo: 0.9, audio_format: "wav"}
    """
    tp = DEFAULT_TEMPO if tempo_value is None else max(TEMPO_MIN, min(TEMPO_MAX, round(float(tempo_value), 2)))
    em = str(emotion_value or DEFAULT_EMOTION).strip()[:24] or DEFAULT_EMOTION
    return {
        "voice_id": str(voice or DEFAULT_VOICE_ID),
        "text": str(text or ""),
        "model": str(model_name if model_name in MODELS else DEFAULT_MODEL),
        "language": "kor",
        "prompt": {"emotion_type": em,
                   "previous_text": str(previous_text or ""),
                   "next_text": str(next_text or "")},
        "output": {"volume": DEFAULT_VOLUME, "audio_pitch": DEFAULT_PITCH,
                   "audio_tempo": tp, "audio_format": "wav"},
    }


def _err_body(ex):
    try:
        raw = ex.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        return re.sub(r"\s+", " ", str(raw or ""))[:240]
    except Exception:
        return ""


def _retry_after(ex):
    try:
        h = ex.headers.get("Retry-After") if getattr(ex, "headers", None) is not None else ""
        if str(h).strip():
            return max(0.0, min(RETRY_AFTER_MAX, float(str(h).strip())))
    except Exception:
        pass
    return 0.0


def _is_quota_error(body=""):
    """429 본문이 '월 한도·크레딧 소진'(복구 불가)인지 — 단순 'rate limit exceeded'(일시)는 빼고 본다.

    v2.3.54 — Typecast 문서의 429 는 'Rate limit exceeded'(일시). 예전에는 'limit exceeded' 가
      걸려 429 가 곧바로 fatal 이 되었고, 그 뒤 백오프 재시도를 하지 못했다.
    """
    low = str(body or "").lower()
    low = re.sub(r"(?:rate[\s_-]?limit|too many requests|throttl\w*)", " ", low)
    return any(w in low for w in ("credit", "quota", "limit exceeded", "monthly", "plan limit",
                                  "usage limit", "billing", "insufficient"))


def _backoff(attempt, retry_after=0.0):
    wait = min(RETRY_MAX, RETRY_BASE * (2 ** max(0, int(attempt))))
    return min(RETRY_AFTER_MAX, max(float(retry_after or 0.0), wait))


def _set_gate(sec):
    """429 뒤 모든 스레드가 같은 간격으로 쉬게 한다 — 동시 재요청이 다시 429를 부르지 않게."""
    with _GATE_LOCK:
        target = time.time() + max(0.0, float(sec or 0.0))
        if target > _GATE_UNTIL[0]:
            _GATE_UNTIL[0] = target
        return max(0.0, _GATE_UNTIL[0] - time.time())


def _gate_wait(should_stop=None):
    while True:
        with _GATE_LOCK:
            left = _GATE_UNTIL[0] - time.time()
        if left <= 0:
            return True
        if should_stop and should_stop():
            return False
        time.sleep(min(left, 0.5))


def _post_chunk(text, key, voice, model_name, timeout=120, opener=None,
                previous_text="", next_text="", tempo_value=None, emotion_value=None,
                log=None, should_stop=None):
    """한 조각 합성 → WAV bytes. 429·5xx 는 같은 성우로 지수 백오프 재시도.

    401/403/402 또는 429 본문이 월 한도·크레딧 소진이면 fatal=True 로 즉시 알린다.
    """
    log = log or (lambda *_: None)
    body0 = tts_payload(text, voice, model_name, previous_text=previous_text, next_text=next_text,
                        tempo_value=tempo_value, emotion_value=emotion_value)
    body = json.dumps(body0, ensure_ascii=False).encode("utf-8")
    headers = {"X-API-KEY": key, "Content-Type": "application/json",
               "Accept": "audio/wav, audio/mpeg, */*", "User-Agent": UA}
    for attempt in range(RETRY_TRIES):
        if should_stop and should_stop():
            raise TypecastError("사용자가 중지했습니다", retryable=False)
        if not _gate_wait(should_stop):
            raise TypecastError("사용자가 중지했습니다", retryable=False)
        req = urllib.request.Request(TTS_URL, data=body, method="POST", headers=headers)
        try:
            raw = _open(req, timeout=timeout, opener=opener)
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            if not raw or len(raw) < 400:
                # 빈 응답도 일시 오류로 보고 같은 성우로 재시도
                if attempt >= RETRY_TRIES - 1:
                    raise TypecastError("Typecast 음성 응답이 비어 있습니다 (재시도 끝)", retryable=True)
                wait = _set_gate(_backoff(attempt))
                log("Typecast 빈 응답 — 같은 성우로 %d/%d 재시도 · %.0f초 대기"
                    % (attempt + 1, RETRY_TRIES, wait))
                continue
            return raw
        except TypecastError:
            raise
        except UnicodeError:
            raise TypecastError(key_problem(key) or "Typecast API 키에 ASCII가 아닌 글자가 섞여 있습니다",
                                fatal=True, retryable=False)
        except urllib.error.HTTPError as ex:
            code = int(getattr(ex, "code", 0) or 0)
            txt = _err_body(ex)
            low = txt.lower()
            if code in (401, 403, 402) or (code == 429 and _is_quota_error(txt)):
                raise TypecastError(
                    "Typecast 복구 불가 오류 HTTP %d — %s" % (code, txt[:160] or str(ex)[:160]),
                    status=code, fatal=True, retryable=False)
            if code == 429 or 500 <= code <= 599:
                if attempt >= RETRY_TRIES - 1:
                    raise TypecastError(
                        "Typecast HTTP %d — 백오프 재시도 %d회를 마쳤는데도 실패 (%s)"
                        % (code, RETRY_TRIES, txt[:120] or ""),
                        status=code, fatal=False, retryable=True)
                wait = _set_gate(_backoff(attempt, _retry_after(ex)))
                log("Typecast %s(HTTP %d) — 같은 성우로 계속 재시도 %d/%d · %.0f초 대기"
                    % ("한도·혼잡" if code == 429 else "일시 서버 오류", code,
                       attempt + 1, RETRY_TRIES, wait))
                continue
            raise TypecastError("Typecast 요청 오류 HTTP %d — %s" % (code, txt[:160]),
                                status=code, fatal=True, retryable=False)
        except Exception as ex:
            if attempt >= RETRY_TRIES - 1:
                raise TypecastError("Typecast 연결 실패 — %s" % _err_text(ex), retryable=True)
            wait = _set_gate(_backoff(attempt))
            log("Typecast 연결 실패 (%s) — 같은 성우로 %d/%d 재시도 · %.0f초 대기"
                % (_err_text(ex), attempt + 1, RETRY_TRIES, wait))
            continue
    raise TypecastError("Typecast 재시도를 마쳤습니다", retryable=True)


def normalize_loudness(src, dst, ffmpeg=None, lufs=None, log=None):
    """loudnorm(-13 ~ -12 LUFS) + alimiter 리미터 → 48kHz 모노 WAV."""
    if ffmpeg is None:
        try:
            ffmpeg, _fp = util.find_ffmpeg(lambda *_: None)
        except Exception:
            ffmpeg = None
    if not ffmpeg:
        if os.path.abspath(str(src)) != os.path.abspath(str(dst)):
            try:
                import shutil
                shutil.copyfile(src, dst)
            except Exception:
                pass
        return dst
    util.run([str(ffmpeg), "-v", "error", "-y", "-i", str(src), "-af", lufs_filter(lufs),
              "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(dst)], check=True)
    return dst


def synthesize(text, path, settings=None, voice=None, model_name=None, ffmpeg=None,
               log=None, lufs=None, normalize=True, timeout=120, opener=None,
               previous_text="", next_text="", should_stop=None):
    """Typecast 음성 생성 → WAV 저장. 긴 글은 2,000자씩 나눠 합치고 음량을 맞춘다.

    v2.3.52 — 1편과 같은 Yongsik · ssfm-v30 · tempo 0.9 · smart prompt · volume 100 · pitch 0.
    normalize=False 면 음량 정규화를 건너뛴다(내레이션 전체를 한 번에 맞출 때).
    """
    s = settings if isinstance(settings, dict) else {}
    key = api_key(s)
    if not key:
        raise RuntimeError("Typecast API 키가 없습니다. 설정 ③에 키를 넣어 주세요.")
    _prob = key_problem(key)
    if _prob:
        raise TypecastError(_prob, fatal=True)
    vid = str(voice or voice_id(s))
    mdl = model_name if model_name in MODELS else model(s)
    tp = tempo(s)
    em = emotion(s)
    chunks = chunk_text(text)
    if not chunks:
        raise RuntimeError("Typecast 에 보낼 글자가 없습니다")
    util.ensure_dir(os.path.dirname(os.path.abspath(str(path))))
    raw_parts = []
    tmp_files = []
    try:
        for i, ch in enumerate(chunks):
            pv = (chunks[i - 1][-300:] if i > 0 else str(previous_text or ""))
            nx = (chunks[i + 1][:300] if i + 1 < len(chunks) else str(next_text or ""))
            raw = _post_chunk(ch, key, vid, mdl, timeout=timeout, opener=opener,
                              previous_text=pv, next_text=nx, tempo_value=tp,
                              emotion_value=em, log=log, should_stop=should_stop)
            tmp = "%s.part%02d.wav" % (str(path), i)
            with open(tmp, "wb") as f:
                f.write(raw)
            tmp_files.append(tmp)
            raw_parts.append(tmp)
        src = raw_parts[0] if len(raw_parts) == 1 else None
        if src is None:
            # 여러 조각 → concat
            if ffmpeg is None:
                try:
                    ffmpeg, _fp = util.find_ffmpeg(lambda *_: None)
                except Exception:
                    ffmpeg = None
            if not ffmpeg:
                raise RuntimeError("Typecast 음성 조각을 이어 붙일 ffmpeg 가 없습니다")
            lst = "%s.concat.txt" % str(path)
            with open(lst, "w", encoding="utf-8") as f:
                for p in raw_parts:
                    f.write("file '%s'\n" % os.path.abspath(p).replace("\\", "/"))
            joined = "%s.joined.wav" % str(path)
            util.run([str(ffmpeg), "-v", "error", "-y", "-f", "concat", "-safe", "0",
                      "-i", lst, "-c:a", "pcm_s16le", joined], check=True)
            src = joined
            tmp_files.append(lst)
            tmp_files.append(joined)
        if normalize:
            normalize_loudness(src, path, ffmpeg=ffmpeg, lufs=lufs, log=log)
        elif os.path.abspath(src) != os.path.abspath(str(path)):
            import shutil
            shutil.copyfile(src, path)
    finally:
        for p in tmp_files:
            try:
                if os.path.abspath(p) != os.path.abspath(str(path)):
                    os.remove(p)
            except Exception:
                pass
    if not os.path.isfile(str(path)) or os.path.getsize(str(path)) < 400:
        raise RuntimeError("Typecast 음성 파일을 만들지 못했습니다")
    return str(path)


def status(settings=None, credit=None):
    """화면·상태 보고용 — 키 유무·보이스·모델·마지막 잔여 크레딧."""
    s = settings if isinstance(settings, dict) else {}
    out = {"available": available(s), "keyMasked": util.mask_key(api_key(s)) if api_key(s) else "",
           "keyValid": key_looks_valid(s), "keyProblem": key_problem(s) if api_key(s) else "",
           "voiceId": voice_id(s), "voiceName": voice_name(s), "model": model(s),
           "tempo": tempo(s), "emotion": emotion(s),
           "cap": MONTHLY_CAP, "buffer": CREDIT_BUFFER, "lufs": target_lufs(),
           "remaining": None, "plan": "", "usedCredits": None, "checkedAt": ""}
    if isinstance(credit, dict) and credit.get("ok"):
        out.update({"remaining": credit.get("remaining"), "plan": credit.get("plan") or "",
                    "usedCredits": credit.get("usedCredits"),
                    "planCredits": credit.get("planCredits"),
                    "checkedAt": credit.get("checkedAt") or ""})
    return out
