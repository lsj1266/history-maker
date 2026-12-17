# -*- coding: utf-8 -*-
"""다른 무료 AI 엔진 (v2.3.18) — Gemini가 응답하지 않을 때 대본을 이어 받는 마지막 그물.

왜 넣었나
  성재님 2026-12-17 20:36 「인경궁」 편이 대본 작성 단계에서 `The read operation timed out`
  하나로 13분 24초 만에 통째로 끝났다. Gemini 무료 티어가 느려질 때 다른 무료 AI로 넘어가
  한 편을 끝까지 만드는 길을 열어 둔다.

어떻게 쓰나
  {설정.json} 에 아래 세 줄이 있으면 그것을 쓴다(OpenAI 호환이면 무엇이든).
      "freeLlmUrl": "https://api.groq.com/openai/v1",
      "freeLlmKey": "gsk_...",          # 그 서비스의 무료 열쇠
      "freeLlmModel": "llama-3.3-70b-versatile"
  열쇠가 없으면 None 을 돌려주고, 대본 쪽은 '짧게 나눠 다시 받기'로 넘어간다.
  (2026-12-17 확인 — 열쇠 없이 쓸 수 있는 다른 텍스트 AI 둘은 지금 못 쓴다:
   HuggingFace Router 는 402 'Purchase pre-paid credits', Pollinations 는 402 'FREE_LIMIT'
   에 열쇠 없는 호출은 400 'Invalid model'. 그래서 '무료 제공자'는 열쇠가 있을 때만 붙는다.)
"""
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

NET_ERRORS = (TimeoutError, socket.timeout, ssl.SSLError, ConnectionError,
              urllib.error.URLError, http.client.HTTPException)
TIMEOUT = 180          # 응답 읽기 제한 시간(초)
RETRY_DELAY = (3.0, 8.0)


def _post(url, payload, headers, timeout=TIMEOUT):
    """POST 한 번 — 시간 초과·끊김은 예외로 올리지 않고 {'_net':...} 로 돌려준다."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        return {"_status": e.code, "error": {"message": body[:300]}}
    except NET_ERRORS as e:
        return {"_net": type(e).__name__, "error": {"message": str(e)[:200]}}


class OpenAICompat:
    """OpenAI 채팅 형식을 받는 무료 서비스 — Groq·Cerebras·OpenRouter 등."""

    def __init__(self, base_url, api_key="", model="", log=print, label="무료 AI", tries=3):
        self.base_url = str(base_url or "").rstrip("/")
        self.api_key = str(api_key or "")
        self.model = str(model or "")
        self.log = log or (lambda *_: None)
        self.label = label or "무료 AI"
        self.tries = max(1, int(tries or 1))

    def url(self):
        return self.base_url + "/chat/completions"

    def generate(self, prompt, max_tokens=3000, temperature=0.9):
        """프롬프트 하나 → 글. 실패하면 RuntimeError(한국어 이유)."""
        if not self.base_url or not self.model:
            raise RuntimeError("다른 무료 AI 주소·모델이 설정되지 않았습니다")
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        body = {"model": self.model,
                "messages": [{"role": "user", "content": str(prompt or "")}],
                "max_tokens": max(256, int(max_tokens or 2048)),
                "temperature": float(temperature or 0.9)}
        last = ""
        for attempt in range(self.tries):
            d = _post(self.url(), body, headers)
            if not d.get("_net") and not d.get("_status"):
                try:
                    return str(((d.get("choices") or [{}])[0].get("message") or {})
                               .get("content") or "").strip()
                except Exception:
                    last = "응답 형식을 읽지 못했습니다"
                    continue
            last = str(d.get("error", {}).get("message") or d.get("_net") or "응답 없음")[:160]
            if attempt < self.tries - 1:
                time.sleep(RETRY_DELAY[min(attempt, len(RETRY_DELAY) - 1)])
        raise RuntimeError("%s 응답을 받지 못했습니다 (%s)" % (self.label, last or "응답 없음"))


def from_settings(settings=None, log=print):
    """설정에 다른 무료 AI 열쇠가 있으면 그 엔진, 없으면 None."""
    if settings is None:
        try:
            from . import util
            settings = util.load_settings()
        except Exception:
            settings = {}
    url = str((settings or {}).get("freeLlmUrl") or "").strip()
    key = str((settings or {}).get("freeLlmKey") or "").strip()
    model = str((settings or {}).get("freeLlmModel") or "").strip()
    if not url or not model:
        return None
    if not url.startswith("https://"):
        try:
            (log or print)("다른 무료 AI 주소는 https 만 씁니다 — 건너뜁니다: %s" % url[:60])
        except Exception:
            pass
        return None
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except Exception:
        host = ""
    return OpenAICompat(url, api_key=key, model=model, log=log,
                        label="다른 무료 AI(%s)" % (host or "OpenAI 호환"))
