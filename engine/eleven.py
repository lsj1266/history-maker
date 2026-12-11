# -*- coding: utf-8 -*-
"""4단계(선택) — ElevenLabs 다큐 성우.

POST /v1/text-to-speech/{voice_id}
  model_id: eleven_multilingual_v2
  voice_settings: stability 0.65, similarity_boost 0.75, style 0.25
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.elevenlabs.io/v1"


class ElevenError(RuntimeError):
    pass


def _friendly(status, body):
    try:
        j = json.loads(body)
        msg = (j.get("detail") or {}).get("message") or str(j)[:200]
    except Exception:
        msg = str(body)[:200]
    low = (msg or "").lower()
    if status == 401 or "invalid api key" in low:
        return "ElevenLabs API 키가 올바르지 않습니다. 설정에서 키를 확인해 주세요."
    if status == 429 or "quota" in low:
        return "ElevenLabs 글자 한도를 넘었습니다. 요금제(크레딧)를 확인해 주세요. (%s)" % msg[:120]
    if status == 422:
        return "ElevenLabs 요청 형식 오류: %s" % msg[:160]
    return "ElevenLabs 오류 (%s): %s" % (status, msg[:180])


def tts(text, path, key, voice_id, model="eleven_multilingual_v2", timeout=240,
        stability=0.65, similarity_boost=0.75, style=0.25, tries=3):
    if not key:
        raise ElevenError("ElevenLabs API 키가 없습니다. 설정에서 키를 넣어 주세요.")
    if not voice_id:
        raise ElevenError("ElevenLabs Voice ID가 없습니다. 설정에서 목소리를 골라 주세요.")
    url = "%s/text-to-speech/%s?output_format=mp3_44100_128" % (API, urllib.parse.quote(str(voice_id)))
    body = json.dumps({
        "text": text,
        "model_id": model or "eleven_multilingual_v2",
        "voice_settings": {"stability": float(stability), "similarity_boost": float(similarity_boost),
                           "style": float(style), "use_speaker_boost": True},
    }).encode("utf-8")
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "xi-api-key": str(key), "Content-Type": "application/json", "Accept": "audio/mpeg"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if len(data) < 800:
                raise ElevenError("ElevenLabs 응답이 비어 있습니다.")
            with open(path, "wb") as f:
                f.write(data)
            return True
        except urllib.error.HTTPError as e:
            bodytxt = e.read().decode("utf-8", "replace")
            last = ElevenError(_friendly(e.code, bodytxt))
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(3 * (attempt + 1))
                continue
            raise last
        except urllib.error.URLError as e:
            last = ElevenError("ElevenLabs에 연결하지 못했습니다. (%s)" % str(e.reason)[:100])
            time.sleep(2 * (attempt + 1))
        except ElevenError as ex:
            last = ex
            time.sleep(2 * (attempt + 1))
    raise last or ElevenError("ElevenLabs 음성 생성에 실패했습니다.")


def list_voices(key, timeout=60):
    """저장된 목소리 목록 (설정 화면의 '목소리 불러오기')."""
    if not key:
        raise ElevenError("ElevenLabs API 키가 없습니다.")
    req = urllib.request.Request(API + "/voices", headers={"xi-api-key": str(key)})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        raise ElevenError(_friendly(e.code, e.read().decode("utf-8", "replace")))
    except urllib.error.URLError as e:
        raise ElevenError("ElevenLabs에 연결하지 못했습니다. (%s)" % str(e.reason)[:100])
    out = []
    for v in d.get("voices") or []:
        labels = v.get("labels") or {}
        out.append({"id": v.get("voice_id") or "", "name": v.get("name") or "",
                    "desc": ", ".join(str(x) for x in (labels.get("description"), labels.get("accent"),
                                                       labels.get("gender")) if x)})
    return out
