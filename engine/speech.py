# -*- coding: utf-8 -*-
"""4단계 — 성우 내레이션.

· 0원 자동 : Gemini 다큐 성우(engine/gemini_tts.py) — 무료 Gemini 키가 있으면 0원,
             없거나 실패하면 edge-tts(한국어 다큐 성우 · 기본 "차분한 다큐 남성" ko-KR-InJoonNeural)
· 유료    : ElevenLabs eleven_multilingual_v2 (stability .65 / similarity .75 / style .25)

v2.3.4 — 레퍼런스(글로비TV「창경궁」) 목소리를 기준으로 삼아
  ① 목소리·속도·음높이를 '프로파일'로 묶어 차분한 다큐 톤이 기본이 되게 하고,
  ② 문장 단위로 끊어 읽고 문장 사이에 쉼(기본 0.34초)을 넣어 또박또박한 다큐 호흡을 만든다.

v2.3.14 — 성재님 "해설톤이 ai야" · "너무어색해" · "무료로 그 정도 수준 만드는 방법 찾아"
  ① Gemini TTS(gemini-3.8-flash-tts)를 1순위 — 무료 키 풀 0원 → 유료 키 → edge-tts 폴백
  ② Gemini 에는 '잘듣세(잘 때 듣는 세계사)' 결의 잔잔한 다큐 톤을 style 로 지시
  ③ 문장 사이 쉼을 0.1초 더 넣어 급하지 않은 호흡을 만든다

문단별 음성을 만든 뒤 48kHz 모노 WAV로 규격을 통일해 이어 붙인다
(edge-tts 24kHz · ElevenLabs 44.1kHz · Gemini 24kHz를 섞어도 안전).
"""
import asyncio
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import eleven
from . import gemini_tts
from . import typecast_tts
from .util import ensure_dir, probe_duration, run, sha1_text

# v2.3.14 — Gemini 성우는 호흡이 길어 문장 사이 쉼을 조금 더 준다(급하지 않게)
GEMINI_PAUSE_EXTRA = 0.10
# v2.3.30 — 성재님 "인경궁 … 유료로만들어서좋은데 성우는 ai티가 너무나":
#   Gemini 문서 모드 성우는 문장을 2~3개 묶어 한 호흡으로 읽게 하고,
#   문장 끝 부호에 맞춘 미세 무음(0.25~0.5초)을 둔다 (edge-tts·sleep 경로는 기존 값 그대로).
GEMINI_DOC_PAUSE = 0.30
GEMINI_PAUSE_MAX = 0.50
# v2.3.88 — 🎙 인생사연 라디오(senior) 기본 호흡: 문단(2~3문장) 사이 0.45초 휴지 → 과장·급함 없이 담담하고 따뜻한 라디오 톤
SENIOR_RADIO_PAUSE = 0.45
GEMINI_UNIT_CHARS = 170
GEMINI_UNIT_SENTENCES = 3
# v2.3.54 — Typecast 는 문단을 하나씩(workers=1) 순서대로 부르고 요청 사이 이만큼 쉰다(0.3~0.5초)
TYPECAST_REQUEST_GAP = 0.4


class TTSReuseMissing(RuntimeError):
    """v2.3.58 — 성우 재사용(reuse_only) 모드에서 캐시가 비어 있을 때 (새 TTS 호출 금지)."""


# v2.3.81 — 🎙 성우 일관성 하드 가드: 한 편 안에서 성우(모델·보이스)가 절대 바뀌지 않는다.
#   v2.3.79 15분편은 gemini-3.8-flash-tts 가 429 를 내자 같은 문단을 3.8-flash-lite → 3.1-preview →
#   2.5-pro-preview → 2.5-flash-preview 로 갈아타며 합성해 후반부 목소리가 바뀌었다(같은 'Charon' 이름이어도
#   모델마다 목소리·말투가 다르고 3.8 만 말투 style 을 받는다).
#   이제 한 편 = 모델·성우 하나 고정, 실패하면 같은 성우로 재시도, 끝내 실패하면 편 전체를 오류로 중단한다.
GEMINI_LOCKED_ROUNDS = 10      # 같은 모델·성우로 다시 부르는 최대 라운드
GEMINI_LOCKED_WAIT = 60.0      # 429 뒤 같은 성우로 다시 부르기 전에 기다리는 초


def voice_consistency_report(narration_or_manifest):
    """v2.3.81 — 한 편 내레이션의 문단별 성우 기록(engine·model·voice)이 한 가지 조합인지 검사.

    build_narration 이 남기는 voiceManifest({"units": [{scene, key, engine, model, voice}, ...]})나
    narration 전체를 받는다. 조합이 두 가지 이상이면 ok=False — 품질 게이트가 업로드를 차단한다.
    """
    m = narration_or_manifest if isinstance(narration_or_manifest, dict) else {}
    man = m.get("voiceManifest") if isinstance(m.get("voiceManifest"), dict) else m
    units = list((man or {}).get("units") or [])
    combos = []
    counts = {}
    for u in units:
        if not isinstance(u, dict):
            continue
        c = (str(u.get("engine") or ""), str(u.get("model") or ""), str(u.get("voice") or ""))
        if c not in counts:
            combos.append(c)
            counts[c] = 0
        counts[c] += 1
    combo_list = [{"engine": c[0], "model": c[1], "voice": c[2], "count": counts[c]} for c in combos]

    def _lab(c):
        bits = [x for x in (c.get("engine"), c.get("model"), c.get("voice")) if x]
        return " · ".join(bits) or "unknown"

    if not combo_list:
        line = "문단별 성우 기록 없음"
    elif len(combo_list) == 1:
        line = "모두 %s (%d문단)" % (_lab(combo_list[0]), int(combo_list[0].get("count") or 0))
    else:
        line = ("섞임 %d종: " % len(combo_list)
                + ", ".join("%s %d문단" % (_lab(c), int(c.get("count") or 0)) for c in combo_list[:6]))
    return {"ok": len(combo_list) <= 1, "comboCount": len(combo_list), "combos": combo_list,
            "segments": len(units), "line": line}


def gemini_units(text, limit=GEMINI_UNIT_CHARS, max_sentences=GEMINI_UNIT_SENTENCES):
    """v2.3.30 — Gemini TTS 한 번에 읽을 단위: 문장 2~3개(≤170자)를 묶어 연결된 억양으로 읽힌다.

    문장을 하나씩 따로 합성하면 문장 끝이 매번 똑같은 억양으로 끊겨 'AI 티'가 난다.
    문장 부호·쉼표를 살린 채 2~3문장을 붙여 한 호흡으로 읽게 한다.
    """
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    shaped = re.sub(r"([,;:])(?=\S)", r"\1 ", text)
    shaped = re.sub(r"\s+([.!?])", r"\1", shaped)
    sents = [x.strip() for x in re.split(r"(?<=[.!?。…])\s+", shaped) if x.strip()]
    out, cur = [], []
    for s in sents:
        if len(s) > limit:
            if cur:
                out.append(" ".join(cur))
                cur = []
            out.extend(split_paragraphs(s, limit=limit))
            continue
        joined = " ".join(cur + [s])
        if cur and (len(joined) > limit or len(cur) >= max_sentences):
            out.append(" ".join(cur))
            cur = [s]
        else:
            cur.append(s)
    if cur:
        out.append(" ".join(cur))
    return out


def pause_for_units(prev_text, base=GEMINI_DOC_PAUSE):
    """v2.3.30 — 앞 묶음이 끝난 부호에 맞춘 미세 무음(0.25~0.5초)."""
    t = str(prev_text or "").rstrip(" \"'”’)」』")
    try:
        b = float(base)
    except Exception:
        b = GEMINI_DOC_PAUSE
    b = max(0.25, min(0.40, b))
    if t.endswith("…") or t.endswith("..."):
        return 0.50
    if t.endswith("?") or t.endswith("!"):
        return min(GEMINI_PAUSE_MAX, round(b + 0.08, 3))
    if t.endswith("."):
        return round(b, 3)
    return 0.25


def _unit_sentences(para):
    """묶음 단위 본문 → 문장 목록 (자막·컷 시각을 문장별로 나눌 때 쓴다)."""
    t = re.sub(r"\s+", " ", str(para or "")).strip()
    if not t:
        return []
    return [x.strip() for x in re.split(r"(?<=[.!?。…])\s+", t) if x.strip()] or [t]


def narration_pause(base_pause, engine):
    """문장 사이 쉼 — Gemini 성우는 호흡이 길어 0.1초 더 준다(급하지 않게)."""
    try:
        p = float(base_pause)
    except Exception:
        p = 0.34
    if str(engine or "") == "gemini":
        return min(0.8, round(p + GEMINI_PAUSE_EXTRA, 3))
    return max(0.0, min(0.8, p))


def typecast_key_missing_message(settings=None):
    """v2.3.53 — Typecast 를 골랐는데 API 키가 없을 때의 안내 문구(화면·로그·원격 상태 공용).

    키 값은 절대 담지 않는다 — 어디에 넣어야 하는지만 알려 준다.
    """
    return ("Typecast API 키가 저장돼 있지 않습니다 — 집 PC 「알고보면 스튜디오」 상단 API 키 → "
            "③ 성우 엔진 → 「🎙 Typecast API 키」 칸에 키를 넣고 「키 저장」을 눌러 주세요 "
            "(또는 설정.json typecastKey · 환경변수 TYPECAST_API_KEY). "
            "Gemini(Charon) 등 다른 성우로 바꾸지 않고 중단합니다.")


def engine_name(engine):
    """검수보고용 실제 성우 엔진 이름 — gemini | edge-tts | elevenlabs | typecast."""
    e = str(engine or "").strip().lower()
    return {"gemini": "gemini", "elevenlabs": "elevenlabs", "free": "edge-tts",
            "edge": "edge-tts", "typecast": "typecast"}.get(e, e or "")


def resolve_engine(settings):
    """이번 제작에 쓸 성우 엔진 — gemini | elevenlabs | free.

    성재님은 설정을 다시 만지지 않아도 되길 원했다("원클릭").
      · voiceEngine 이 'gemini'/'elevenlabs' 면 그대로 (없는 키면 무료로 내린다)
      · 'free'(기본값 · 예전 설정 포함) + voiceAuto(기본 켜짐) → Gemini 키가 있으면 Gemini(0원)
      · freeOnly(0원 고정)면 유료 키는 쓰지 않고 무료 Gemini 키만 쓴다
    """
    s = dict(settings or {})
    # v2.3.88 — 🎙 인생사연 라디오(story · senior) 성우 절대 고정: Typecast · ssfm-v30 · Yongsik · tempo 0.9
    #   한 문단이라도 실패하면 다른 성우(Gemini · edge-tts)로 절대 갈아타지 않고 안전 중단한다.
    try:
        from . import story as _story_mod
        if _story_mod.is_senior(s.get("mode"), s.get("storyPreset") or s.get("preset") or ""):
            return "typecast"
    except Exception:
        pass
    free_only = bool(s.get("freeOnly"))
    choice = str(s.get("voiceEngine") or "").strip().lower()
    has_gemini = gemini_tts.available(s, free_only=free_only)
    el_key = str(s.get("elevenKey") or "").strip()
    el_voice = str(s.get("elevenVoiceId") or "").strip()
    # v2.3.32 — Typecast 공식 API(용식 · 유료 크레딧). 직접 고른 경우에만 쓴다.
    # v2.3.53 — 성재님 "어디 성우톤으로 제작해": Typecast 를 명시적으로 골랐으면(원격 명령 voiceEngine=typecast 포함)
    #   API 키가 없어도 Gemini(Charon)·무료 성우로 **몰래 내리지 않는다.**
    #   v2.3.32~52 는 키가 없으면 여기서 조용히 "gemini"를 돌려줘, 건강창고(health) 제작이 전부
    #   Gemini Charon 으로 나가는 줄 모르고 성우가 바뀌었다. 이제는 build_narration 이 이유를 로그에
    #   남기고 중단하고, start_auto_batch 는 시작 전에 안내 문구와 함께 막는다.
    if choice == "typecast":
        return "typecast"
    if choice == "elevenlabs":
        return "elevenlabs" if (el_key and el_voice) else ("gemini" if has_gemini else "free")
    if choice == "gemini":
        return "gemini" if has_gemini else "free"
    # 'free' · 'auto' · 빈 값 → 0원 우선 자동
    if bool(s.get("voiceAuto", True)) and has_gemini:
        return "gemini"
    if el_key and el_voice and not free_only:
        return "elevenlabs"
    return "free"


# ------------------------------------------------------------------ 목소리 프로파일 (v2.3.4 · v2.3.17)
# 성재님: "음성은 딱 이게 좋은 것 같아" (글로비TV 창경궁 편) → 과장·급함 없이 차분하고 또박또박.
# 2026-12-17 「잡학다식한 만물상」을 공식 기준으로 지정: "영상 수준. 목소리톤."
#   타입캐스트의 차분하고 중후한 다큐 내레이션에 가장 가깝게 다듬었다 —
#   기본 -6%/-2Hz → **-8% / -6Hz · 문장 사이 0.36초 쉼**. 실제 합성해 재 보니 같은 문장이
#   13.27초 → 13.56초(+2.2%), 기본음 157Hz → 152Hz 로 조금 느리고 낮아졌다(과장·빠른 톤 배제).
#   예전처럼 -12%/-8Hz 로 확 누르면 "목소리 너무이상해"(실제 반려) — -10% 아래로는 내리지 않는다.
VOICE_PROFILES = {
    "doc_male_calm": {"label": "차분한 다큐 남성 (기본)", "voice": "ko-KR-InJoonNeural",
                      "rate": "+0%", "pitch": "+0Hz", "sentencePause": 0.18, "gap": 0.95,
                      "desc": "정속(+0% · +0Hz) 담담한 다큐 내레이터 · 문장 사이 0.18초 쉼 · 0원"},
    "doc_male_deep": {"label": "낮고 묵직한 다큐 남성", "voice": "ko-KR-HyunsuMultilingualNeural",
                      "rate": "+0%", "pitch": "+0Hz", "sentencePause": 0.18, "gap": 1.0,
                      "desc": "더 낮고 무게 있는 목소리 · 정속 · 장엄한 사건편 · 0원"},
    "doc_male_soft": {"label": "부드러운 다큐 남성", "voice": "ko-KR-HyunsuMultilingualNeural",
                      "rate": "+0%", "pitch": "+0Hz", "sentencePause": 0.18, "gap": 0.9,
                      "desc": "조금 더 자연스럽고 부드러운 남성 · 정속 · 0원"},
    "doc_female_calm": {"label": "차분한 다큐 여성", "voice": "ko-KR-SunHiNeural",
                        "rate": "+0%", "pitch": "+0Hz", "sentencePause": 0.18, "gap": 0.9,
                        "desc": "차분한 여성 내레이터 · 정속 · 0원"},
    # v2.3.23 — 🌙 수면 낭독: 낮고 잔잔하게 · 약간 느리게(-10%) · 문장 사이 0.55초 쉼 · 장면 여백 1.5초
    "sleep_narration": {"label": "수면 낭독 (낮고 잔잔하게)", "voice": "ko-KR-HyunsuMultilingualNeural",
                        "rate": "-10%", "pitch": "-8Hz", "sentencePause": 0.55, "gap": 1.5,
                        "desc": "잠자리에서 듣는 낮고 느린 목소리 · 문장 사이 0.55초 쉼 · 0원"},
    "custom": {"label": "직접 설정 (목소리·속도·음높이)",
               "voice": "ko-KR-InJoonNeural", "rate": "+0%", "pitch": "+0Hz",
               "sentencePause": 0.18, "gap": 0.8, "desc": "직접 고른 목소리 (일반 다큐는 정속 고정)"},
}
DEFAULT_VOICE_PROFILE = "doc_male_calm"
# v2.3.28 — 일반 다큐(역사·인포그래픽·스토리…)는 PC에 무슨 프로파일이 저장돼 있든 정속으로 강제한다.
#   수면 낭독(sleep)만 느린 프로파일(-10% · -8Hz · 0.55초 쉼)을 쓴다.
NORMAL_RATE = "+0%"
NORMAL_PITCH = "+0Hz"
NORMAL_PAUSE = 0.18
NORMAL_PAUSE_MAX = 0.20
# v2.3.28 — 구독 전환 기준 '일관된 채널 톤': 다큐/인포그래픽은 매 편 같은 성우(Charon · 0원 InJoon)로 고정
# v2.3.29 — 건강 도표(건강창고)도 정속 고정 성우 — 무료 Gemini Charon 또는 Aoede(설정 geminiVoice)
FIXED_DOC_MODES = ("history", "infographic", "health")
FIXED_DOC_GEMINI_VOICE = "Charon"
FIXED_DOC_EDGE_VOICE = "ko-KR-InJoonNeural"
HEALTH_GEMINI_VOICES = ("Charon", "Aoede")


def fixed_doc_voice(mode=""):
    """다큐/인포그래픽 고정 성우 + 정속 — 다른 모드는 None."""
    if str(mode or "").strip().lower() in FIXED_DOC_MODES:
        return {"gemini": FIXED_DOC_GEMINI_VOICE, "edge": FIXED_DOC_EDGE_VOICE,
                "rate": NORMAL_RATE, "pitch": NORMAL_PITCH}
    return None


def voice_profiles():
    """화면에 보여 줄 선택지 — [{key,label,desc,voice,rate,pitch}] (custom 포함)."""
    return [{"key": k, "label": v["label"], "desc": v["desc"], "voice": v["voice"],
             "rate": v["rate"], "pitch": v["pitch"]} for k, v in VOICE_PROFILES.items()]


def _pct(v, default=0.0):
    """'-6%' → -6.0 (숫자만)."""
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)", str(v or ""))
    return float(m.group(1)) if m else float(default)


def normalize_voice(settings):
    """설정 → {profile, voice, rate, pitch, sentencePause, gap, label}.

    기본은 '차분한 다큐 남성'(doc_male_calm). 예전 설정(설정.json에 voiceProfile이 없는 경우)도
    이 기본을 따른다 — 자동 업데이트가 설정을 보존해도 새 다큐 톤이 기본이 되게 하려는 것이다.
    'custom'을 고르면 그때만 설정의 voice/rate/pitch를 그대로 쓴다.
    """
    s = dict(settings or {})
    mode = str(s.get("mode") or "").strip().lower()
    key = str(s.get("voiceProfile") or "").strip()
    if mode == "sleep":
        if key != "custom":
            # v2.3.23 — 수면 낭독 모드는 언제나 낮고 느린 수면 톤을 기본으로 쓴다(0원)
            key = "sleep_narration"
    else:
        # v2.3.28 — PC에 수면 프로파일이 저장돼 있어도 일반 다큐 모드에는 절대 덮지 않는다
        if key == "sleep_narration" or key not in VOICE_PROFILES:
            key = DEFAULT_VOICE_PROFILE
    p = dict(VOICE_PROFILES[key])
    voice = str(s.get("voice") or "").strip() if key == "custom" else p["voice"]
    rate = str(s.get("rate") or "").strip() if key == "custom" else p["rate"]
    pitch = str(s.get("pitch") or "").strip() if key == "custom" else p["pitch"]
    if mode != "sleep":
        # v2.3.28 — 일반 다큐는 정속 강제. 어떤 프로파일·저장값이 와도 +0% / +0Hz · 짧은 쉼.
        try:
            gap = float(s.get("gap", p["gap"]))
        except Exception:
            gap = p["gap"]
        gap = max(0.4, min(1.0, gap))
        return {"profile": key, "label": p["label"], "voice": voice or p["voice"],
                "rate": NORMAL_RATE, "pitch": NORMAL_PITCH,
                "sentencePause": round(NORMAL_PAUSE, 3), "gap": round(gap, 3)}
    # 속도 제한 — 수면 낭독만 느린 톤 허용 (너무 느리면 "목소리 이상해")
    rate_num = max(-10.0, min(6.0, _pct(rate, _pct(p["rate"]))))
    rate = ("%+.0f%%" % rate_num) if rate_num else "+0%"
    try:
        pause = float(s.get("sentencePause", p["sentencePause"]))
    except Exception:
        pause = p["sentencePause"]
    pause = max(0.0, min(0.8, pause))
    try:
        gap = float(s.get("gap", p["gap"]))
    except Exception:
        gap = p["gap"]
    gap = max(0.4, min(1.6, gap))
    return {"profile": key, "label": p["label"], "voice": voice or p["voice"],
            "rate": rate, "pitch": pitch or p["pitch"],
            "sentencePause": round(pause, 3), "gap": round(gap, 3)}


def speech_units(text, limit=220, sentence_pause=0.0):
    """내레이션 → TTS 단위 목록.

    sentence_pause > 0이면 **문장마다 따로 읽고** 그 사이에 쉼을 넣는다(다큐 호흡).
    문장이 limit보다 길면 지금처럼 쉼표 기준으로 나눈다.
    """
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    shaped = re.sub(r"([,;:])(?=\S)", r"\1 ", text)
    shaped = re.sub(r"\s+([.!?])", r"\1", shaped)
    if sentence_pause <= 0:
        return split_paragraphs(shaped, limit=limit)
    out = []
    for sent in re.split(r"(?<=[.!?。…])\s+", shaped):
        sent = sent.strip()
        if not sent:
            continue
        if len(sent) <= limit:
            out.append(sent)
        else:
            out.extend(split_paragraphs(sent, limit=limit))
    return out


def split_paragraphs(text, limit=220):
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return [text] if text else []
    sents = re.split(r"(?<=[.!?。…])\s+", text)
    out, buf = [], ""
    for s in sents:
        if not s:
            continue
        if len(buf) + len(s) + 1 <= limit:
            buf = (buf + " " + s).strip()
        else:
            if buf:
                out.append(buf)
            if len(s) > limit:
                parts = re.split(r"(?<=[,])\s+", s)
                cur = ""
                for p in parts:
                    if len(cur) + len(p) + 1 <= limit:
                        cur = (cur + " " + p).strip()
                    else:
                        if cur:
                            out.append(cur)
                        cur = p
                buf = cur
            else:
                buf = s
    if buf:
        out.append(buf)
    return out


async def _tts_async(text, path, voice, rate, pitch):
    import edge_tts
    c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
    await c.save(path)


FALLBACK_VOICE = "ko-KR-InJoonNeural"
VOICE_GONE_HINTS = ("1007", "Invalid voice", "NoAudioReceived", "ConnectionClosedBeforeAudio")


def _voice_gone(msg):
    """edge-tts 에서 이 목소리를 더 이상 쓰지 못하는 실패인가."""
    m = str(msg or "")
    return any(h.lower() in m.lower() for h in VOICE_GONE_HINTS)


def tts(text, path, voice, rate, pitch, tries=3, used=None):
    """edge-tts 한 조각 합성 — 목소리가 서비스에서 사라졌으면 기본 목소리로 다시 읽는다.

    v2.3.17 — ko-KR-GookMinNeural 이 edge-tts 목록에서 빠져(연결 1007) '낮고 묵직한 다큐 남성'이
    통째로 실패하던 문제를 막는다. 목소리를 찾지 못하는 실패면 바로 기본(InJoon)으로 넘어간다.
    v2.3.81 — used(dict) 를 주면 실제로 읽은 목소리(기본 목소리로 바뀌었으면 그 이름)를 적는다.
    """
    last = None
    voices = [voice] + ([FALLBACK_VOICE] if str(voice) != FALLBACK_VOICE else [])
    for v in voices:
        for i in range(tries):
            try:
                asyncio.run(_tts_async(text, path, v, rate, pitch))
                if os.path.isfile(path) and os.path.getsize(path) > 800:
                    if isinstance(used, dict):
                        try:
                            used["voice"] = v
                        except Exception:
                            pass
                    return True
            except Exception as ex:
                last = ex
                if _voice_gone(str(ex)):
                    break                    # 목소리가 없음 → 같은 목소리 재시도는 낭비
                import time
                time.sleep(1.5 * (i + 1))
    if last:
        raise RuntimeError("음성 생성 실패: %s" % str(last)[:150])
    return False


def _silence(path, seconds, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i",
         "anullsrc=r=48000:cl=mono", "-t", "%.3f" % seconds,
         "-c:a", "pcm_s16le", path], check=True)


def _to_wav(src, dst, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-i", src, "-ar", "48000", "-ac", "1",
         "-c:a", "pcm_s16le", dst], check=True)


def _concat_wav(list_path, out_path, ffmpeg):
    run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", list_path,
         "-c:a", "pcm_s16le", out_path], check=True)


# ------------------------------------------------------------------ 🎙 내 녹음 음성 (v2.3.31)
# 성재님 2026-12-22 — 설정 화면에서 내 녹음 음성 파일(.m4a/.mp3/.wav)을 고르면 AI 성우 대신
# 그 목소리를 그대로 내레이션으로 쓴다.
# 성재님 피드백("음성은 잡음이 섞여있네" → 강한 2단 afftdn+agate 는 "너무 울림이 있어"):
#   가볍고 담백한 건조 EQ + 강한 1단 afftdn · deesser · loudnorm. anlmdn 은 쓰지 않는다(SIGABRT).
MYVOICE_AF = ("highpass=f=110,lowpass=f=6800,"
              "equalizer=f=120:t=q:w=3:g=-10,equalizer=f=250:t=q:w=2:g=-7,equalizer=f=420:t=q:w=2:g=-5,"
              "afftdn=nr=10:nf=-40:tn=0,deesser=i=0.4,equalizer=f=2800:t=q:w=1.5:g=2,"
              "loudnorm=I=-16:TP=-1.5:LRA=8")
MYVOICE_NOISE_DB = -35.0       # 무음 기준 (dB)
MYVOICE_MIN_SILENCE = 0.28     # 이보다 긴 무음만 문장 경계로 본다(초)


def my_voice_file(settings):
    """설정의 내 녹음 음성 파일 경로(있으면). 없거나 파일이 사라졌으면 빈 문자열."""
    s = settings if isinstance(settings, dict) else {}
    p = str(s.get("voiceFile") or "").strip().strip('"')
    if not p:
        return ""
    if not os.path.isabs(p):
        try:
            from .util import BASE
            cand = os.path.join(BASE, p)
            if os.path.isfile(cand):
                p = cand
        except Exception:
            pass
    return p if os.path.isfile(p) else ""


def detect_speech_segments(wav, ffmpeg, total=None, noise_db=MYVOICE_NOISE_DB,
                           min_silence=MYVOICE_MIN_SILENCE):
    """ffmpeg silencedetect 로 '말하는 구간' 목록 [(start, end), ...] 를 찾는다."""
    if total is None or float(total or 0) <= 0:
        try:
            from .util import find_ffmpeg
            _ff, fp = find_ffmpeg(lambda *_: None)
            total = probe_duration(wav, fp or str(ffmpeg))
        except Exception:
            total = 0.0
    total = float(total or 0.0)
    if total <= 0:
        return []
    p = run([str(ffmpeg), "-hide_banner", "-nostats", "-i", str(wav), "-af",
             "silencedetect=noise=%.1fdB:d=%.2f" % (float(noise_db), float(min_silence)),
             "-f", "null", "-"], timeout=300)
    txt = (p.stderr or "") + "\n" + (p.stdout or "")
    sil = []
    cur = None
    for line in txt.splitlines():
        m = re.search(r"silence_start:\s*(-?[0-9.]+)", line)
        if m:
            cur = max(0.0, min(total, float(m.group(1))))
            continue
        m = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m:
            en = max(0.0, min(total, float(m.group(1))))
            st = cur if cur is not None else 0.0
            if en > st:
                sil.append((st, en))
            cur = None
    if cur is not None and total > cur:
        sil.append((cur, total))
    segs = []
    prev = 0.0
    for a, b in sil:
        if a - prev >= 0.22:
            segs.append((round(prev, 3), round(a, 3)))
        prev = max(prev, b)
    if total - prev >= 0.22:
        segs.append((round(prev, 3), round(total, 3)))
    if not segs and total > 0.2:
        segs = [(0.0, round(total, 3))]
    return segs


def align_sentences(sentences, speech_segs):
    """대본 문장들을 실제 말소리 구간(무음 제외)에 글자 수 비례로 맞춰 시각을 정한다.

    말소리 구간 사이의 무음은 문장 경계로 남기고, 문장이 구간 중간에서 끝나면 그 지점에서
    다음 문장이 시작한다 — 자막과 컷 타이밍이 실제 녹음의 길이·무음 구간에 맞는다.
    """
    sents = [re.sub(r"\s+", " ", str(x or "")).strip() for x in (sentences or [])]
    sents = [x for x in sents if x]
    segs = [(float(a), float(b)) for a, b in (speech_segs or []) if float(b) > float(a)]
    if not sents or not segs:
        return []
    cum = [0.0]
    for a, b in segs:
        cum.append(cum[-1] + (b - a))
    speech_total = cum[-1]

    def _t_at(pos, edge):
        pos = max(0.0, min(speech_total, float(pos)))
        for idx, (a, b) in enumerate(segs):
            if pos < cum[idx + 1] - 1e-9:
                return a + (pos - cum[idx])
            if abs(pos - cum[idx + 1]) <= 1e-9:
                if edge == "end":
                    return b
                return segs[idx + 1][0] if idx + 1 < len(segs) else b
        return segs[-1][1]

    weights = [max(2, len(x)) for x in sents]
    wtot = float(sum(weights)) or 1.0
    # 말소리 구간이 문장 수 이상이면 구간 경계를 문장 경계로 그대로 쓴다(무음 = 문장 사이).
    if len(segs) >= len(sents):
        out = []
        idx = 0
        for i, (x, w) in enumerate(zip(sents, weights)):
            left = len(sents) - i
            if left == 1:
                take_until = len(segs)
            else:
                target = speech_total * w / wtot
                take_until = idx + 1
                while take_until < len(segs) - (left - 1):
                    cur_d = sum(segs[k][1] - segs[k][0] for k in range(idx, take_until))
                    if cur_d >= target - 0.05:
                        break
                    take_until += 1
            st = segs[idx][0]
            en = segs[take_until - 1][1]
            out.append({"text": x, "start": round(st, 3), "end": round(max(st + 0.05, en), 3)})
            idx = take_until
        return out
    # 말소리 구간이 문장보다 적으면 말소리 시간축을 글자 수 비례로 나눈다.
    out = []
    acc = 0.0
    for x, w in zip(sents, weights):
        s0 = speech_total * acc / wtot
        acc += w
        s1 = speech_total * acc / wtot
        a = _t_at(s0, "start")
        b = _t_at(s1, "end")
        if b < a + 0.05:
            b = a + 0.05
        out.append({"text": x, "start": round(a, 3), "end": round(b, 3)})
    return out


def build_my_voice_narration(scenes, workdir, src_path, settings=None, log=print, progress=None,
                             should_stop=None, gap=None, ffmpeg=None, ffprobe=None):
    """내 녹음 음성 파일 하나 → 장면별 음성·문장별 실측 시각(자막·컷 싱크).

    ① highpass/lowpass·건조 EQ·약한 1단 afftdn·deesser·loudnorm 으로 정리 → 48kHz 모노 WAV
    ② silencedetect 무음 구간으로 말소리 구간을 찾고, 대본 문장을 글자 수 비례로 맞춘다
    ③ 장면별로 잘라 이어 붙인다(장면 사이 쉼은 기존 gap 그대로)
    """
    from .util import find_ffmpeg
    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = find_ffmpeg(log)
    settings = settings or {}
    if gap is None:
        try:
            gap = float(normalize_voice(settings).get("gap") or 0.8)
        except Exception:
            gap = 0.8
    gap = max(0.4, min(1.6, float(gap)))
    audio_dir = ensure_dir(os.path.join(workdir, "audio"))
    cleaned = os.path.join(audio_dir, "myvoice_clean.wav")
    log("🎙 내 녹음 음성 파일로 내레이션: %s (고역 110Hz 컷 · 건조 EQ · 약한 잡음제거 · deesser · loudnorm -16LUFS)"
        % os.path.basename(str(src_path)))
    run([str(ffmpeg), "-v", "error", "-y", "-i", str(src_path), "-af", MYVOICE_AF,
         "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", cleaned], check=True)
    total = float(probe_duration(cleaned, ffprobe) or 0.0)
    if total < 0.3:
        raise RuntimeError("음성 파일이 비어 있습니다")
    if progress:
        progress(20, "내 녹음 음성 잡음 정리 완료")
    segs = detect_speech_segments(cleaned, ffmpeg, total=total)
    if not segs:
        raise RuntimeError("음성에서 말소리를 찾지 못했습니다")
    flat = []
    for si, s in enumerate(scenes or []):
        for part in _unit_sentences((s or {}).get("text") or ""):
            flat.append((si, part))
    if not flat:
        raise RuntimeError("대본 문장이 없습니다")
    aligned = align_sentences([p for _si, p in flat], segs)
    per_scene = {}
    for (si, _p), a in zip(flat, aligned):
        per_scene.setdefault(si, []).append(a)
    scene_audio = []
    for si, s in enumerate(scenes or []):
        rows = per_scene.get(si) or []
        if not rows:
            raise RuntimeError("내레이션이 비어 있는 장면이 있습니다: %s" % (s or {}).get("heading"))
        st = max(0.0, min(total - 0.2, float(rows[0]["start"])))
        en = max(st + 0.2, min(total, float(rows[-1]["end"])))
        dur = round(en - st, 3)
        out = os.path.join(audio_dir, "scene_%03d.wav" % (si + 1))
        run([str(ffmpeg), "-v", "error", "-y", "-ss", "%.3f" % st, "-t", "%.3f" % dur,
             "-i", cleaned, "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", out], check=True)
        sents = []
        for r_ in rows:
            a = max(0.0, min(dur, float(r_["start"]) - st))
            b = max(a + 0.05, min(dur, float(r_["end"]) - st))
            sents.append({"text": r_["text"], "start": round(a, 3), "end": round(b, 3)})
        scene_audio.append({"path": out, "duration": dur, "text": (s or {}).get("text") or "",
                            "sentences": sents})
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        if progress:
            progress(20 + int(70 * (si + 1) / max(1, len(scenes))), "음성 %d/%d" % (si + 1, len(scenes)))
    cache_dir = ensure_dir(os.path.join(workdir, ".tts_cache"))
    gap_file = os.path.join(cache_dir, "_gap%03d.wav" % int(gap * 100))
    if not os.path.isfile(gap_file):
        _silence(gap_file, gap, ffmpeg)
    all_list = os.path.join(audio_dir, "all_myvoice.txt")
    with open(all_list, "w", encoding="utf-8") as f:
        for i, a in enumerate(scene_audio):
            f.write("file '%s'\n" % os.path.abspath(a["path"]).replace("\\", "/"))
            if i < len(scene_audio) - 1:
                f.write("file '%s'\n" % os.path.abspath(gap_file).replace("\\", "/"))
    wav = os.path.join(audio_dir, "narration.wav")
    _concat_wav(all_list, wav, ffmpeg)
    dur_total = sum(a["duration"] for a in scene_audio) + gap * (len(scene_audio) - 1)
    log("내레이션 완성: %d장면 · 약 %d분 %02d초 (내 녹음 음성 · 문장 %d개 싱크)"
        % (len(scene_audio), int(dur_total // 60), int(dur_total % 60), len(aligned)))
    if progress:
        progress(100, "음성 완료")
    return {"scenes": scene_audio, "wav": wav, "duration": dur_total, "ffmpeg": ffmpeg,
            "ffprobe": ffprobe, "engine": "myvoice", "gap": gap,
            "voiceFile": os.path.basename(str(src_path)), "speechSegments": len(segs)}


def prepare_my_voice(scenes, workdir, settings, v=None, log=print, progress=None,
                     should_stop=None):
    """내 녹음 음성이 설정돼 있으면 그 길로 내레이션을 만든다 — 없거나 실패하면 None(AI 성우로)."""
    path = my_voice_file(settings)
    if not path:
        return None
    gap = (v or {}).get("gap") if isinstance(v, dict) else None
    try:
        return build_my_voice_narration(scenes, workdir, path, settings=settings, log=log,
                                        progress=progress, should_stop=should_stop, gap=gap)
    except InterruptedError:
        raise
    except Exception as ex:
        log("내 녹음 음성 파일을 쓰지 못해 AI 성우로 진행합니다: %s" % str(ex)[:140])
        return None


def build_narration(scenes, workdir, settings, log=print, progress=None, should_stop=None,
                    reuse_only=False):
    """장면별 음성을 만들고 (파일, 길이) 목록을 돌려준다.

    v2.3.58 — reuse_only=True(또는 설정 `_ttsReuseOnly: true`): 이미 받아 둔 성우 캐시(.tts_cache/*.wav)만
    이어 붙인다. 캐시가 한 조각이라도 비면 Typecast·Gemini 등 유료/외부 TTS 를 부르지 않고,
    이미 만들어 둔 audio/scene_*.wav 로 되살린다(reassemble.narration_from_existing_audio).
    그것도 없으면 TTSReuseMissing 으로 멈춘다 (무료 스톡 0% 재조립 — 추가 과금 0원).
    """
    reuse_only = bool(reuse_only or (settings or {}).get("_ttsReuseOnly") is True)
    from .util import find_ffmpeg
    ffmpeg, ffprobe = find_ffmpeg(log)
    v = normalize_voice(settings or {})
    # v2.3.31 — 🎙 내 녹음 음성 파일이 있으면 AI TTS 대신 그 목소리로 내레이션
    myvoice = prepare_my_voice(scenes, workdir, settings or {}, v, log=log,
                               progress=progress, should_stop=should_stop)
    if myvoice:
        return myvoice
    mode_key = str((settings or {}).get("mode") or "").strip().lower()
    fix = fixed_doc_voice(mode_key)
    if fix:
        v = dict(v, voice=fix["edge"], rate=fix["rate"], pitch=fix["pitch"])
    voice, rate, pitch = v["voice"], v["rate"], v["pitch"]
    sentence_pause = v["sentencePause"]
    engine = resolve_engine(settings or {})
    free_only = bool((settings or {}).get("freeOnly"))
    el_key = settings.get("elevenKey") or ""
    el_voice = settings.get("elevenVoiceId") or ""
    el_model = settings.get("elevenModel") or "eleven_multilingual_v2"
    gem_voice = (fix["gemini"] if fix
                 else gemini_tts.voice_for_profile(v.get("profile"), settings))
    # v2.3.32 — Typecast 공식 성우 설정(보이스 용식 · ssfm-v30 · -13 LUFS)
    tc_voice = typecast_tts.voice_id(settings or {})
    tc_model = typecast_tts.model(settings or {})
    tc_lufs = typecast_tts.target_lufs((settings or {}).get("typecastLufs"))
    # v2.3.52 — 1편(lfRfBEGmkd8)과 같은 톤: tempo 0.9 · smart prompt (Yongsik · ssfm-v30)
    tc_tempo = typecast_tts.tempo(settings or {})
    tc_emotion = typecast_tts.emotion(settings or {})
    health_fix = (mode_key == "health")
    if health_fix:
        hv = gemini_tts.canonical_voice((settings or {}).get("geminiVoice"))
        if hv in HEALTH_GEMINI_VOICES:
            gem_voice = hv
    if engine == "gemini":
        # 무료 키로도 0원. 확장 라이브러리에 한국어 남성 낭독 voice 가 있으면 먼저 쓴다
        keys = gemini_tts.key_pool(settings or {}, free_only=free_only)
        pick = gemini_tts.korean_voice_or_default(settings or {}, keys[0] if keys else "")
        if pick and not fix:
            gem_voice = pick
        if pick:
            gem_voice = pick
            log("Gemini 한국어 목소리: %s" % pick)
        if health_fix:
            # v2.3.29 — 건강창고는 Charon(묵직한 설명) 또는 Aoede(부드러운 설명)만, 정속
            hv = gemini_tts.canonical_voice((settings or {}).get("geminiVoice"))
            gem_voice = hv if hv in HEALTH_GEMINI_VOICES else "Charon"
            log("건강창고 성우: %s (정속 +0%% · +0Hz)" % gem_voice)
        log("성우 엔진: Gemini 다큐 성우 (%s · 무료 키 %d개%s)"
            % (gem_voice, len(gemini_tts.key_pool(settings or {}, free_only=True)),
               "" if free_only else (" · 유료 키 대기" if str((settings or {}).get("paidGeminiKey") or "").strip() else "")))
        # v2.3.28 — Gemini 에도 일반 다큐는 감속·과도한 무음(0.44초)을 넣지 않는다. 수면 낭독만 느린 호흡.
        if str((settings or {}).get("mode") or "").strip().lower() == "sleep":
            sentence_pause = narration_pause(sentence_pause, "gemini")
        else:
            sentence_pause = min(NORMAL_PAUSE_MAX, float(sentence_pause or NORMAL_PAUSE))
    if str((settings or {}).get("mode") or "").strip().lower() != "sleep":
        sentence_pause = min(NORMAL_PAUSE_MAX, float(sentence_pause or NORMAL_PAUSE))
    if engine == "gemini" and mode_key != "sleep":
        # v2.3.30 — 0.18초는 너무 촘촘해 말이 이어 붙는다. Gemini 문서 성우는 0.30초 기본 + 부호별 0.25~0.5초
        sentence_pause = GEMINI_DOC_PAUSE
    if engine == "typecast":
        if not reuse_only and not typecast_tts.available(settings or {}):
            # v2.3.53 — 키가 없다고 Gemini(Charon)·무료 성우로 조용히 바꾸지 않는다.
            #   (v2.3.32~52: 여기서 engine="free" 로 내려가거나 resolve_engine 이 gemini 를 돌려줬다)
            msg = typecast_key_missing_message(settings or {})
            log("⚠ Typecast 성우로 설정됐지만 API 키가 없습니다 — " + msg)
            raise RuntimeError(msg)
        _kp = "" if reuse_only else typecast_tts.key_problem(settings or {})
        if _kp:
            # v2.3.55 — 키에 한글·‘…’ 같은 비ASCII 글자가 섞이면 헤더에서 'ordinal not in range(256)' 로 죽는다
            log("⚠ Typecast API 키에 문제가 있습니다 — " + _kp)
            raise RuntimeError(_kp)
        log("성우 엔진: Typecast (%s %s · %s · tempo %.2f · %s prompt · %.1f LUFS + 리미터 · 20만 자 상한 가드)"
            % (typecast_tts.voice_name(settings or {}), tc_voice, tc_model, tc_tempo,
               tc_emotion, tc_lufs))
        if mode_key == "health":
            # v2.3.53 — 건강창고(알고보면 TV)에서도 Gemini Charon 고정 덮어쓰기 없이 Typecast 그대로 간다
            log("건강창고 성우: Typecast %s (%s · tempo %.2f · %s prompt)"
                % (typecast_tts.voice_name(settings or {}), tc_voice, tc_tempo, tc_emotion))
        if mode_key != "sleep":
            sentence_pause = GEMINI_DOC_PAUSE
        try:
            from . import story as _story_mod
            if _story_mod.is_senior(mode_key, (settings or {}).get("storyPreset") or ""):
                # v2.3.88 — 시니어 라디오 기본: 문단 사이 더 여유 있는 호흡(담담·따뜻한 라디오 톤)
                sentence_pause = SENIOR_RADIO_PAUSE
        except Exception:
            pass
    if reuse_only:
        log("성우 재사용 모드 — 이미 받아 둔 음성 캐시만 이어 붙입니다 (Typecast·Gemini 등 TTS 새 호출 0회)")
    if engine == "elevenlabs" and not (el_key and el_voice):
        log("ElevenLabs 키/Voice ID가 없어 무료 성우로 진행합니다")
        engine = "free"

    audio_dir = ensure_dir(os.path.join(workdir, "audio"))
    cache_dir = ensure_dir(os.path.join(workdir, ".tts_cache"))
    gap = v["gap"]
    log("성우 프로파일: %s · %s · 속도 %s · 음높이 %s · 문장 사이 %.2f초 쉼%s"
        % (v["label"], voice, rate, pitch, sentence_pause,
           " · 수면 낭독(3문장마다 더 긴 쉼)" if str((settings or {}).get("mode") or "") == "sleep" else ""))
    sil = os.path.join(cache_dir, "_sil_empty.wav")
    if not os.path.isfile(sil):
        _silence(sil, 0.01, ffmpeg)

    # v2.3.4 — 문장 단위로 끊어 읽고 문장 사이에 쉼을 넣는다(다큐 호흡)
    def make_units(eng):
        out_units = []               # [(scene_idx, 문단)]
        for si, s in enumerate(scenes):
            if str(eng or "") in ("gemini", "typecast") and mode_key != "sleep":
                texts = gemini_units(s["text"])
            else:
                texts = speech_units(s["text"], sentence_pause=sentence_pause)
            for para in texts:
                out_units.append((si, para))
        return out_units

    units = make_units(engine)
    # v2.3.81 — 한 편 성우 일관성 하드 가드: 이 편에서 쓸 Gemini 모델 하나를 고정한다.
    #   (v2.3.79 15분편: 429를 만나면 3.8-flash → lite → 3.1-preview → 2.5-preview 로 갈아타 후반부 목소리가 바뀠다)
    # v2.3.81(재배포) — 고정 모델은 **한 문단도 성공하기 전에만** 고른다(되는 모델 하나를 pick).
    #   첫 배포처럼 3.8-flash-tts 일일 한도가 이미 말라 있으면 10라운드 내내 429만 받고 중단됐다.
    #   고른 뒤에는 그 모델 하나만 쓰고, 실패하면 같은 모델로만 다시 부른다(다른 모델·다른 성우로 안 바꿈).
    #   고른 모델은 .tts_cache/gemini_model_lock.txt 에 적어 재시작해도 같은 모델을 쓴다.
    GEM_LOCK_FILE = os.path.join(cache_dir, "gemini_model_lock.txt")
    gem_lock = {"model": ""}
    if engine == "gemini" and os.path.isfile(GEM_LOCK_FILE):
        try:
            with open(GEM_LOCK_FILE, encoding="utf-8") as _f:
                gem_lock["model"] = _f.read().strip()
        except Exception:
            gem_lock["model"] = ""

    def _sleep_wait(seconds):
        end_wait = time.time() + max(0.0, float(seconds or 0.0))
        while time.time() < end_wait:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            time.sleep(min(0.5, max(0.0, end_wait - time.time())))

    def _pick_gemini_model(paras):
        """한 문단도 성공하기 전에: 이 편의 Gemini 모델 하나를 골라 고정한다."""
        chain = list(gemini_tts.model_chain(settings or {}))
        sample = ""
        for _si, p in paras:
            if str(p or "").strip():
                sample = str(p)
                break
        if not sample:
            raise RuntimeError("Gemini 성우로 읽을 문단이 없습니다")
        rounds = 0
        last = None
        while True:
            for cand in chain:
                tmp = os.path.join(cache_dir, "_pick_%s.wav" % cand)
                used = {}
                try:
                    gemini_tts.synthesize(sample, tmp, settings or {}, ffmpeg=ffmpeg, log=log,
                                          free_only=free_only, voice=gem_voice,
                                          only_model=cand, used=used)
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                    return used.get("model") or cand
                except Exception as ex:
                    last = ex
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                    if gemini_tts.is_retryable_error(ex):
                        log("Gemini 모델 %s 는 지금 한도 — 이 편의 다른 모델을 고릅니다" % cand)
                        continue
                    raise
            rounds += 1
            if rounds > GEMINI_LOCKED_ROUNDS:
                raise RuntimeError(
                    "Gemini 성우(%s) 모델을 하나도 고르지 못해 편 전체를 중단합니다 (다른 성우로 바꾸지 않음): %s"
                    % (gem_voice, str(last)[:160]))
            _w = max(GEMINI_LOCKED_WAIT,
                     gemini_tts.cool_wait_seconds(settings or {}, free_only=free_only) + 1.5)
            log("Gemini TTS 모든 모델이 한도 — %.0f초 뒤 같은 성우(%s)로 다시 고릅니다 (%d/%d)"
                % (_w, gem_voice, rounds, GEMINI_LOCKED_ROUNDS))
            _sleep_wait(_w)

    def run_engine(eng):
        """(engine별 캐시 키, 생성 함수)로 모든 문단 준비 → [(scene_idx, wav)]"""
        paras = make_units(eng)
        if eng == "gemini" and not gem_lock["model"] and paras and not reuse_only:
            gem_lock["model"] = _pick_gemini_model(paras)
            try:
                with open(GEM_LOCK_FILE, "w", encoding="utf-8") as _f:
                    _f.write(gem_lock["model"])
            except Exception:
                pass
            log("Gemini 성우 모델 고정: %s · %s — 이 편 내내 이 모델·성우 하나만 씁니다 (다른 모델·다른 성우로 안 바꿈)"
                % (gem_lock["model"], gem_voice))
        if eng == "elevenlabs":
            tag = "el|%s|%s|%s" % (el_voice, el_model, "0.65/0.75/0.25")
        elif eng == "typecast":
            # v2.3.32 — 보이스·모델·음량까지 캐시 키에 넣는다(설정을 바꾸면 새로 만든다)
            # v2.3.52 — tempo 0.9 · smart prompt 를 넣어 예전(tempo 1 · prompt 없음) 캐시와 구분
            tag = "tc|%s|%s|%.1f|%.2f|%s" % (tc_voice, tc_model, tc_lufs, tc_tempo, tc_emotion)
        elif eng == "gemini":
            # v2.3.14 — 모델·목소리·말투까지 캐시 키에 넣는다(설정을 바꾸면 새로 만든다)
            # v2.3.81(재배포) — 고정한 모델 이름 + 잠금 표시(lk2)로 캐시 키를 만든다 — 예전에 다른 모델로 섞인 조각·
            #   3.8-flash 로 시도하다 실패한 조각을 재사용하지 않는다.
            tag = "gem|%s|%s|%s|lk2" % (gem_lock["model"] or "pick", gem_voice,
                                    sha1_text(gemini_tts.style_text(settings or {}))[:8])
        else:
            tag = "edge|%s|%s|%s" % (voice, rate, pitch)
        uniq = {}
        jobs = []
        flat = [p for _si, p in paras]
        for pi, (si, para) in enumerate(paras):
            key = sha1_text(para + "|" + tag)[:16]
            if key not in uniq:
                uniq[key] = {"key": key, "para": para,
                             "prev": (flat[pi - 1][-300:] if pi > 0 else ""),
                             "next": (flat[pi + 1][:300] if pi + 1 < len(flat) else ""),
                             "raw": os.path.join(cache_dir, key + ".raw.mp3"),
                             "wav": os.path.join(cache_dir, key + ".wav")}
            jobs.append((si, uniq[key]))
        todo = [u for u in uniq.values()
                if not (os.path.isfile(u["wav"]) and os.path.getsize(u["wav"]) > 2000)]
        if reuse_only and todo:
            # v2.3.58 — 캐시가 비면 어떤 TTS 도 부르지 않고 즉시 멈춘다 (추가 과금 0원)
            raise TTSReuseMissing(
                "tts_reuse_missing — 기존 성우 캐시가 부족해 새로 합성하지 않고 멈춥니다 "
                "(필요 %d조각 · 캐시에 있음 %d조각)" % (len(todo), len(uniq) - len(todo)))
        if eng == "typecast" and todo and not reuse_only:
            # v2.3.32 — 20만 자 상한 안전 가드: 남은 크레딧 < 요청 글자 수 + 500자 면 차단
            need_chars = sum(len(str(u.get("para") or "")) for u in todo)
            g = typecast_tts.guard_budget(need_chars, settings or {})
            if not g.get("ok"):
                if g.get("blocked"):
                    raise typecast_tts.BudgetError(g.get("message") or "Typecast 크레딧 부족")
                raise RuntimeError(g.get("message") or "Typecast 잔여 크레딧을 확인하지 못했습니다")
            log("Typecast 크레딧 확인 ✓ — 이번 %s자 + 안전 버퍼 %s자 ≤ 남은 %s자 (한도 %s자)"
                % (format(need_chars, ","), format(int(g.get("buffer") or 0), ","),
                   format(int(g.get("remaining") or 0), ","), format(int(g.get("cap") or 0), ",")))
        names = {"elevenlabs": "ElevenLabs", "gemini": "Gemini 다큐 성우",
                 "typecast": "Typecast 성우"}
        log("%s: 문단 %d개 (새로 생성 %d개, 나머지는 캐시)"
            % (names.get(eng, "무료"), len(jobs), len(todo)))
        if eng == "gemini":
            log("Gemini 성우 고정: 모델 %s · 성우 %s — 한 편 내내 이 모델·성우만 씁니다 (다른 모델로 폴백 금지)"
                % (gem_lock["model"], gem_voice))
        done = [0]
        errors = []

        def work(u):
            if should_stop and should_stop():
                return
            para, raw, wav = u["para"], u["raw"], u["wav"]
            try:
                if eng == "elevenlabs":
                    eleven.tts(para, raw, el_key, el_voice, model=el_model)
                    _to_wav(raw, wav, ffmpeg)
                    u["voice"] = {"engine": "elevenlabs", "model": el_model, "voice": el_voice}
                elif eng == "gemini":
                    # v2.3.81 — only_model 로 모델을 고정하고, 실제로 쓴 모델·성우를 문단마다 적는다
                    gused = {}
                    gemini_tts.synthesize(para, wav, settings or {}, ffmpeg=ffmpeg,
                                          log=log, free_only=free_only, voice=gem_voice,
                                          only_model=gem_lock["model"], used=gused)
                    u["voice"] = {"engine": "gemini",
                                  "model": gused.get("model") or gem_lock["model"],
                                  "voice": gused.get("voice") or gem_voice}
                elif eng == "typecast":
                    # 조각별로는 음량 정규화를 건너뛰고, 전체 내레이션을 한 번에 맞춘다
                    typecast_tts.synthesize(para, wav, settings or {}, voice=tc_voice,
                                            model_name=tc_model, ffmpeg=ffmpeg, log=log,
                                            lufs=tc_lufs, normalize=False,
                                            previous_text=u.get("prev") or "",
                                            next_text=u.get("next") or "",
                                            should_stop=should_stop)
                    u["voice"] = {"engine": "typecast", "model": tc_model, "voice": tc_voice}
                else:
                    eused = {}
                    tts(para, raw, voice, rate, pitch, used=eused)
                    _to_wav(raw, wav, ffmpeg)
                    u["voice"] = {"engine": "edge-tts", "model": "",
                                  "voice": eused.get("voice") or voice}
                try:
                    os.remove(raw)
                except Exception:
                    pass
            except Exception as ex:
                errors.append(ex)
            finally:
                done[0] += 1
                if progress and done[0] % 3 == 0:
                    progress(int(60 * done[0] / max(1, len(todo))),
                             "성우 녹음 %d/%d" % (done[0], len(todo)))

        if todo:
            if eng == "typecast":
                # v2.3.54 — Typecast Lite 429 폭주 방지: 문단을 하나씩(workers=1) 순서대로,
                #   요청 사이 0.4초 간격으로 부른다. 429 백오프·같은 성우 유지 원칙은 그대로.
                for _i, u in enumerate(todo):
                    if should_stop and should_stop():
                        break
                    work(u)
                    if errors:
                        break            # 한 문단이 재시도 끝에 실패하면 더 찌르지 않는다
                    if _i < len(todo) - 1:
                        time.sleep(TYPECAST_REQUEST_GAP)
            elif eng == "gemini":
                # v2.3.81 — 같은 모델·같은 성우로만 다시 부른다. 429·5xx 같은 일시 오류면 키가 쉬는
                #   시간만큼 기다렸다가 **남은 문단만** 같은 성우로 재시도, 끝내 안 되면 편 전체를 중단한다
                #   (예전처럼 다른 모델·edge-tts 의 다른 목소리로 갈아타 부분 합성하지 않음).
                pending = list(todo)
                rounds = 0
                while pending:
                    del errors[:]
                    with ThreadPoolExecutor(max_workers=3) as ex:
                        list(ex.map(work, pending))
                    if not errors:
                        break
                    if should_stop and should_stop():
                        raise InterruptedError("사용자가 중지했습니다")
                    err = errors[0]
                    if not gemini_tts.is_retryable_error(err):
                        raise err
                    rounds += 1
                    if rounds > GEMINI_LOCKED_ROUNDS:
                        raise RuntimeError(
                            "Gemini 성우(%s · %s)로 %d번 다시 시도해도 실패해 편 전체를 중단합니다 "
                            "(다른 모델·다른 성우로 바꿔 부분 합성하지 않음): %s"
                            % (gem_voice, gem_lock["model"], GEMINI_LOCKED_ROUNDS, str(err)[:160]))
                    pending = [u for u in pending if not u.get("voice")]
                    _w = max(GEMINI_LOCKED_WAIT,
                             gemini_tts.cool_wait_seconds(settings or {}, free_only=free_only) + 1.5)
                    log("Gemini TTS 한도·일시 오류 — 같은 성우(%s · %s)로 %.0f초 뒤 남은 문단 %d개를 다시 부릅니다 (%d/%d)"
                        % (gem_voice, gem_lock["model"], _w, len(pending),
                           rounds, GEMINI_LOCKED_ROUNDS))
                    _sleep_wait(_w)
            else:
                # edge-tts 는 무료 키 한도가 없다 — 4개씩
                workers = 4
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    list(ex.map(work, todo))
        if errors:
            raise errors[0]
        return jobs

    jobs = None
    if reuse_only:
        # v2.3.58 — 재사용 모드: 캐시 이어 붙이기만 한다. 캐시가 비면 어떤 TTS 도 부르지 않고
        #   이미 만들어 둔 audio/scene_*.wav 로 되살린다 (그것도 없으면 TTSReuseMissing).
        try:
            jobs = run_engine(engine)
        except TTSReuseMissing:
            from . import reassemble as _ras
            log("성우 재사용 캐시가 부족합니다 — 이미 만들어 둔 audio/scene_*.wav 로 내레이션을 되살립니다")
            try:
                return _ras.narration_from_existing_audio(
                    [dict(x, text=x.get("text") or "") for x in (scenes or [])], workdir,
                    settings or {}, log=log)
            except Exception as ex:
                raise TTSReuseMissing(
                    "tts_reuse_missing — 기존 성우 캐시도 장면 음성 파일도 없어 새로 합성하지 않고 멈춥니다 (%s)"
                    % str(ex)[:120])
    if jobs is None and engine == "gemini":
        try:
            jobs = run_engine("gemini")
        except Exception as ex:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            if isinstance(ex, InterruptedError):
                raise
            if not gemini_tts.is_retryable_error(ex):
                log("⚠ Gemini 성우(%s · %s) 오류 — 같은 성우로 더 부를 수 없어 편 전체를 중단합니다 "
                    "(다른 성우로 바꾸지 않음): %s" % (gem_voice, gem_lock["model"], str(ex)[:160]))
                raise RuntimeError("Gemini 성우(%s · %s) 중단 — 다른 성우로 바꾸지 않습니다: %s"
                                   % (gem_voice, gem_lock["model"], str(ex)[:160]))
            # v2.3.81 — 성우 일관성 하드 가드: Gemini 가 실패해도 edge-tts(다른 목소리)로 갈아타지 않는다.
            #   같은 모델·같은 성우로 남은 문단만 한 번 더 부르고, 그래도 안 되면 편 전체를 오류로 중단한다.
            log("Gemini 성우(%s · %s) 실패(%s) — 같은 성우로 2초 뒤 남은 문단만 한 번 더 부릅니다"
                % (gem_voice, gem_lock["model"], str(ex)[:120]))
            time.sleep(2.0)
            try:
                jobs = run_engine("gemini")
            except Exception as ex2:
                if should_stop and should_stop():
                    raise InterruptedError("사용자가 중지했습니다")
                log("⚠ Gemini 성우(%s · %s)로 완성하지 못했습니다 — 다른 성우(edge-tts)로 바꾸지 않고 편 전체를 중단합니다: %s"
                    % (gem_voice, gem_lock["model"], str(ex2)[:160]))
                raise RuntimeError("Gemini 성우(%s · %s) 같은 성우 재시도 끝 실패 — 다른 성우로 바꾸지 않고 중단합니다: %s"
                                   % (gem_voice, gem_lock["model"], str(ex2)[:160]))
    if jobs is None and engine == "typecast":
        try:
            jobs = run_engine("typecast")
        except typecast_tts.BudgetError as ex:
            # 크레딧 상한 가드 — 다른 성우로 조용히 넘기지 않고 멈춘다(추가 결제 방지)
            raise RuntimeError(str(ex))
        except typecast_tts.TypecastError as ex:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            if ex.fatal:
                # 월 한도 초과·401/403 등 복구 불가 — 다른 성우로 바꾸지 않고 분명히 경고하고 중단
                log("⚠ Typecast 복구 불가 오류 — 같은 성우(%s)로 만들 수 없어 중단합니다 (Gemini 등 다른 성우로 바꾸지 않음): %s"
                    % (typecast_tts.voice_name(settings or {}), str(ex)[:180]))
                raise RuntimeError("Typecast 중단: " + str(ex))
            # v2.3.52 — 429·5xx 일시 오류: 바로 Gemini 로 폴백하지 않고 같은 성우로 한 번 더
            log("Typecast 일시 오류(같은 성우 유지) — 30초 뒤 남은 문단만 한 번 더 시도합니다: %s"
                % str(ex)[:140])
            end_wait = time.time() + 30.0
            while time.time() < end_wait:
                if should_stop and should_stop():
                    raise InterruptedError("사용자가 중지했습니다")
                time.sleep(min(0.5, max(0.0, end_wait - time.time())))
            try:
                jobs = run_engine("typecast")
            except typecast_tts.BudgetError:
                raise
            except Exception as ex2:
                if should_stop and should_stop():
                    raise InterruptedError("사용자가 중지했습니다")
                log("⚠ Typecast 429·일시 오류가 계속돼 같은 성우(%s)로 완성하지 못했습니다 — 다른 성우로 바꾸지 않고 중단합니다: %s"
                    % (typecast_tts.voice_name(settings or {}), str(ex2)[:180]))
                raise RuntimeError("Typecast 같은 성우 재시도 끝 실패: " + str(ex2))
        except Exception as ex:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            # 예상 못 한 오류도 Typecast 를 쓰는 편에서는 조용히 Gemini 로 바꾸지 않는다.
            log("⚠ Typecast 성우 오류 — 같은 성우(%s)로 진행할 수 없어 중단합니다 (다른 성우로 바꾸지 않음): %s"
                % (typecast_tts.voice_name(settings or {}), str(ex)[:180]))
            raise RuntimeError("Typecast 오류: " + str(ex))
    if jobs is None and engine == "elevenlabs":
        try:
            jobs = run_engine("elevenlabs")
        except Exception as ex:
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            # v2.3.81 — 성우 일관성 하드 가드: ElevenLabs 가 실패해도 무료 edge-tts(다른 목소리)로 바꾸지 않는다
            log("⚠ ElevenLabs 성우(%s)로 완성하지 못했습니다 — 다른 성우(edge-tts)로 바꾸지 않고 편 전체를 중단합니다: %s"
                % (el_voice, str(ex)[:150]))
            raise RuntimeError("ElevenLabs 성우(%s) 실패 — 다른 성우로 바꾸지 않고 중단합니다: %s"
                               % (el_voice, str(ex)[:150]))
    if jobs is None:
        jobs = run_engine("free")

    if progress:
        progress(62, "장면별 음성 이어 붙이는 중…")

    used_gemini_doc = (engine == "gemini" and mode_key != "sleep")
    # v2.3.81 — 문단별 실제 성우 기록(엔진·모델·보이스) → 한 편 성우 혼합 자동 검사·검수보고·업로드 차단 근거
    voice_units = []
    for _si, _u in jobs:
        _v = dict(_u.get("voice") or {})
        voice_units.append({
            "scene": int(_si) + 1, "key": str(_u.get("key") or ""),
            "engine": str(_v.get("engine") or engine_name(engine)),
            "model": str(_v.get("model") or (gem_lock["model"] if engine == "gemini" else "")),
            "voice": str(_v.get("voice") or (gem_voice if engine == "gemini" else voice)),
        })
    voice_manifest = {"engine": engine, "units": voice_units,
                      "geminiLockedModel": gem_lock["model"] if engine == "gemini" else ""}
    voice_report = voice_consistency_report(voice_manifest)
    voice_manifest["summary"] = {"ok": voice_report["ok"], "comboCount": voice_report["comboCount"],
                                 "combos": voice_report["combos"], "line": voice_report["line"]}
    try:
        from .util import write_json
        write_json(os.path.join(audio_dir, "성우기록.json"), voice_manifest)
    except Exception:
        pass
    if voice_report.get("segments"):
        if voice_report.get("ok"):
            log("성우 일관성 검사 통과: " + str(voice_report.get("line") or ""))
        else:
            log("⚠ 성우 일관성 검사 실패(성우가 섞였습니다) — " + str(voice_report.get("line") or ""))
    # 문장 사이 쉼 파일 (프로파일 값 · 캐시) — 부호별로 다른 길이를 쓸 수 있어 필요할 때 만든다
    def pause_path(sec):
        try:
            sec = max(0.0, float(sec))
        except Exception:
            sec = 0.0
        pf = os.path.join(cache_dir, "_pause%03d.wav" % int(round(sec * 100)))
        if sec > 0 and not os.path.isfile(pf):
            _silence(pf, sec, ffmpeg)
        return pf

    # v2.3.23 — 수면 낭독: 문단처럼 3문장마다 조금 더 긴 쉼(0.55초 + 0.45초)을 넣는다
    sleep_mode = str((settings or {}).get("mode") or "").strip().lower() == "sleep"

    # 장면별 이어 붙이기
    scene_audio = []
    for si, s in enumerate(scenes):
        parts = [j for j in jobs if j[0] == si]
        if not parts:
            raise RuntimeError("내레이션이 비어 있는 장면이 있습니다: %s" % s.get("heading"))
        lst = os.path.join(audio_dir, "scene_%03d.txt" % (si + 1))
        with open(lst, "w", encoding="utf-8") as f:
            for k, j in enumerate(parts):
                f.write("file '%s'\n" % os.path.abspath(j[1]["wav"]).replace("\\", "/"))
                if k < len(parts) - 1:
                    if used_gemini_doc:
                        use_pause = pause_for_units(j[1].get("para") or "", sentence_pause)
                    else:
                        use_pause = sentence_pause
                        if sleep_mode and (k + 1) % 3 == 0:
                            use_pause = min(1.2, sentence_pause + 0.45)
                    if use_pause > 0:
                        f.write("file '%s'\n" % os.path.abspath(pause_path(use_pause)).replace("\\", "/"))
                    else:
                        f.write("file '%s'\n" % os.path.abspath(sil).replace("\\", "/"))
        out = os.path.join(audio_dir, "scene_%03d.wav" % (si + 1))
        _concat_wav(lst, out, ffmpeg)
        dur = probe_duration(out, ffprobe)
        # v2.3.15 — 문장(문단)별로 실제로 만든 wav 길이를 찍어 둔다 — 자막·화면 전환을
        #   글자 수 짐작이 아니라 실측 오디오 길이에 맞춘다.
        # v2.3.30 — Gemini 묶음(2~3문장)은 문장별로 글자 수 비율에 따라 시각을 나눈다.
        sentences = []
        s_acc = 0.0
        for k, j in enumerate(parts):
            try:
                pd = max(0.05, float(probe_duration(j[1]["wav"], ffprobe) or 0.0))
            except Exception:
                pd = 0.05
            para = str(j[1].get("para") or "")
            sents = _unit_sentences(para)
            if len(sents) <= 1:
                sentences.append({"text": para, "start": round(s_acc, 3), "end": round(s_acc + pd, 3)})
            else:
                w = [max(2, len(x)) for x in sents]
                tot = float(sum(w)) or 1.0
                a2 = s_acc
                for x, wx in zip(sents, w):
                    dd = pd * wx / tot
                    sentences.append({"text": x, "start": round(a2, 3), "end": round(a2 + dd, 3)})
                    a2 += dd
            if k < len(parts) - 1:
                if used_gemini_doc:
                    use_pause = pause_for_units(para, sentence_pause)
                else:
                    use_pause = sentence_pause
                    if sleep_mode and (k + 1) % 3 == 0:
                        use_pause = min(1.2, sentence_pause + 0.45)
                s_acc += pd + max(0.0, float(use_pause))
            else:
                s_acc += pd
        scene_audio.append({"path": out, "duration": round(dur, 3), "text": s["text"],
                            "sentences": sentences})
        if progress and si % 3 == 0:
            progress(62 + int(16 * si / max(1, len(scenes))), "음성 %d/%d" % (si + 1, len(scenes)))

    # 전체 내레이션 한 트랙 (장면 사이 0.8초 여백)
    gap_file = os.path.join(cache_dir, "_gap%03d.wav" % int(gap * 100))
    if not os.path.isfile(gap_file):
        _silence(gap_file, gap, ffmpeg)
    all_list = os.path.join(audio_dir, "all.txt")
    with open(all_list, "w", encoding="utf-8") as f:
        for i, a in enumerate(scene_audio):
            f.write("file '%s'\n" % os.path.abspath(a["path"]).replace("\\", "/"))
            if i < len(scene_audio) - 1:
                f.write("file '%s'\n" % os.path.abspath(gap_file).replace("\\", "/"))
    raw_full = os.path.join(audio_dir, "narration_raw.wav")
    _concat_wav(all_list, raw_full, ffmpeg)

    # 음량 정규화 — Typecast 는 방송 기준 -13 LUFS + 리미터, 나머지는 -14 LUFS
    wav = os.path.join(audio_dir, "narration.wav")
    norm_af = typecast_tts.lufs_filter(tc_lufs) if engine == "typecast" else "loudnorm=I=-14:TP=-1.5:LRA=11"
    run([ffmpeg, "-v", "error", "-y", "-i", raw_full, "-af", norm_af,
         "-ar", "48000", "-ac", "1", wav], check=True)
    total = sum(a["duration"] for a in scene_audio) + gap * (len(scene_audio) - 1)
    eng_label = {"elevenlabs": "ElevenLabs", "gemini": "Gemini 다큐 성우",
                 "typecast": "Typecast 성우 (%s)" % typecast_tts.voice_name(settings or {})}.get(engine, "무료 edge-tts")
    log("내레이션 완성: %d장면 · 약 %d분 %02d초 (%s)"
        % (len(scene_audio), int(total // 60), int(total % 60), eng_label))
    if progress:
        progress(100, "음성 완료")
    return {"scenes": scene_audio, "wav": wav, "duration": total, "ffmpeg": ffmpeg,
            "ffprobe": ffprobe, "engine": engine, "gap": gap,
            "voiceManifest": voice_manifest, "voiceSummary": voice_report}
