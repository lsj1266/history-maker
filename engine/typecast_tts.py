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
CREDIT_BUFFER = 500            # 안전 버퍼(자)
TARGET_LUFS = -13.0            # -13 ~ -12 LUFS
LUFS_MIN = -13.0
LUFS_MAX = -12.0
UA = "HistoryMaker/2.3.32 (typecast-tts; python-urllib)"

# 음량 정규화 필터 — 방송 기준 -13 LUFS + 리미터(피크 -1dB)
LUFS_AF = "loudnorm=I=-13:TP=-1.0:LRA=7,alimiter=limit=0.95"


class BudgetError(RuntimeError):
    """200,000자 상한(추가 결제)을 막기 위해 생성을 차단할 때 올리는 오류."""


# ------------------------------------------------------------------ 키
def api_key(settings=None):
    """런타임 키 — 설정.json 의 typecastKey → 환경변수 TYPECAST_API_KEY."""
    s = settings if isinstance(settings, dict) else {}
    return str(s.get("typecastKey") or os.environ.get("TYPECAST_API_KEY") or "").strip()


def has_key(settings=None):
    return bool(api_key(settings))


def available(settings=None):
    return has_key(settings)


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
    req = urllib.request.Request(SUBSCRIPTION_URL, headers={
        "X-API-KEY": k, "Accept": "application/json", "User-Agent": UA})
    try:
        raw = _open(req, timeout=timeout, opener=opener)
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        d = json.loads(raw or "{}")
    except urllib.error.HTTPError as ex:
        return {"ok": False, "error": "Typecast 연결 실패: " + _err_text(ex)}
    except Exception as ex:
        return {"ok": False, "error": "Typecast 연결 실패: " + _err_text(ex)}
    out = parse_subscription(d)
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


def tts_payload(text, voice=None, model_name=None, lufs=None):
    """POST /v1/text-to-speech 본문."""
    return {
        "voice_id": str(voice or DEFAULT_VOICE_ID),
        "text": str(text or ""),
        "model": str(model_name if model_name in MODELS else DEFAULT_MODEL),
        "language": "kor",
        "output": {"audio_format": "wav", "audio_tempo": 1, "audio_pitch": 0},
    }


def _post_chunk(text, key, voice, model_name, timeout=120, opener=None):
    """한 조각 합성 → WAV bytes."""
    body = json.dumps(tts_payload(text, voice, model_name), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(TTS_URL, data=body, method="POST", headers={
        "X-API-KEY": key, "Content-Type": "application/json",
        "Accept": "audio/wav, audio/mpeg, */*", "User-Agent": UA})
    raw = _open(req, timeout=timeout, opener=opener)
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not raw or len(raw) < 400:
        raise RuntimeError("Typecast 음성 응답이 비어 있습니다")
    return raw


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
               log=None, lufs=None, normalize=True, timeout=120, opener=None):
    """Typecast 음성 생성 → WAV 저장. 긴 글은 2,000자씩 나눠 합치고 음량을 맞춘다.

    normalize=False 면 음량 정규화를 건너뛴다(내레이션 전체를 한 번에 맞출 때).
    """
    s = settings if isinstance(settings, dict) else {}
    key = api_key(s)
    if not key:
        raise RuntimeError("Typecast API 키가 없습니다. 설정 ③에 키를 넣어 주세요.")
    vid = str(voice or voice_id(s))
    mdl = model_name if model_name in MODELS else model(s)
    chunks = chunk_text(text)
    if not chunks:
        raise RuntimeError("Typecast 에 보낼 글자가 없습니다")
    util.ensure_dir(os.path.dirname(os.path.abspath(str(path))))
    raw_parts = []
    tmp_files = []
    try:
        for i, ch in enumerate(chunks):
            raw = _post_chunk(ch, key, vid, mdl, timeout=timeout, opener=opener)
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
           "voiceId": voice_id(s), "voiceName": voice_name(s), "model": model(s),
           "cap": MONTHLY_CAP, "buffer": CREDIT_BUFFER, "lufs": target_lufs(),
           "remaining": None, "plan": "", "usedCredits": None, "checkedAt": ""}
    if isinstance(credit, dict) and credit.get("ok"):
        out.update({"remaining": credit.get("remaining"), "plan": credit.get("plan") or "",
                    "usedCredits": credit.get("usedCredits"),
                    "planCredits": credit.get("planCredits"),
                    "checkedAt": credit.get("checkedAt") or ""})
    return out
