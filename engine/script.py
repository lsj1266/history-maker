# -*- coding: utf-8 -*-
"""2단계 — 대본: 무료 Gemini API (여러 키 자동 순환, 429 자동 대기).

v2.3.22 — 성재님 2026-12-18 "스토리대본이 너무 재미없어. 대사같이 만들어야지"(백제 편을 보고).
  교과서·백과사전·다큐 해설문투를 금지하고 **대사형 스토리텔링**으로 바꾼다:
  첫 15초를 대사·장면으로 열고, 장면 둘 중 하나에는 큰따옴표 대사·독백이 들리게 하며,
  사건의 긴장 → 반전 → 여운의 리듬으로 쓴다. 설계도에 장면별 '말하는 사람'(voices)을 넣고,
  대사가 없는 장면은 제한된 횟수 안에서 대사가 들리는 장면으로 다시 쓴다.

v2.3.18 — 응답 시간 초과(`The read operation timed out`)로 한 편이 통째로 실패하던 문제
  (성재님 2026-12-17 20:36 「인경궁」 편): 읽기 시간 초과·끊김을 '재시도할 수 있는 실패'로
  바꿔 키·모델을 바꿔 가며 다시 받고, 그래도 안 되면 짧은 분할 호출로 넘어가며,
  만든 설계도와 묶음 대본은 폴더에 남겨 다시 시작할 때 그 지점부터 잇는다.
"""
import hashlib
import http.client
import json
import math
import os
import re
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from . import jsonfix
from . import cost as cost_mod
from . import sources as sources_mod
from . import stickman as stick_mod
from . import story as story_mod
from . import sleep as sleep_mod
from . import chart as chart_mod
from . import infographic as info_mod
from . import health as health_mod
from . import essay as essay_mod
from . import topics as topics_mod
from . import pace as pace_mod
from . import helmand as helmand_mod      # v2.3.41 헬마드 공식 + 참여형 대본 엔진
from . import curiosity as curiosity_mod   # v2.3.50 🏙️ 일상·도시 원리 전용 프리셋

API = "https://generativelanguage.googleapis.com/v1beta/models/"

# 자료가 부족해도 쓸 수 있는 추천 주제 (분야 표시 포함 · engine/topics.py)
# 1960년대 이후 한국 사건·미스터리(CASE_TOPICS)도 같은 목록에 들어 있다.
CURATED_TOPICS = topics_mod.CURATED_TOPICS


class GeminiError(RuntimeError):
    pass


# v2.3.3 — 응답이 '중간에서 끊긴' 상태로 돌아온 경우 (maxOutputTokens 초과·안전 차단).
#   전에는 이걸 그냥 정상 응답으로 써서 4장면 35초짜리 대본이 완성본으로 나갔다.
class TruncatedOutput(GeminiError):
    def __init__(self, text="", finish=""):
        self.text = str(text or "")
        self.finish = str(finish or "")
        GeminiError.__init__(self, "응답이 중간에 끊겼습니다(%s)" % (self.finish or "길이 한도"))


# v2.3.18 — 재시도·키·모델을 다 동원했는데도 응답이 끝까지 오지 않았다 (시간 초과).
#   부르는 쪽은 이것을 보면 같은 묶음을 또 붙잡지 않고 '장면 하나씩 짧게'로 넘어간다.
class GeminiTimeout(GeminiError):
    pass


# 글자가 있어도 '다 쓴 응답'이 아닌 finishReason 들
CUT_FINISH = ("MAX_TOKENS", "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT",
              "SPII", "IMAGE_SAFETY", "LANGUAGE")


# ------------------------------------------------------------------ 시간 초과 대응 (v2.3.18)
READ_TIMEOUT = 240                  # 대본 요청 한 번의 읽기 제한 시간(초) — 전판 180초
RETRY_TIMEOUT = 120                 # 재시도할 때는 더 짧게 기다린다(멈춘 응답을 빨리 끊는다)
CALL_BUDGET = 600                   # 한 번의 요청에 쓰는 전체 시간(초) — 넘으면 접고 분할로 넘어간다
# v2.3.74 — 대본 단계 전체 시간 상한(12-29 집 PC: 대본 작성만 36분 57초 소모)
# v2.3.79 — 대본 집필 시간 상한 15분 → 30분 (v2.3.78 15분 테스트가 대본 8/13묶음·42장면에서 멈춘 결함 수리)
#   · 설계도 7분 · 대본 집필 30분 · 최소 글자 수의 90% 이상이면 짧은 보강 1회로 살린다
PLAN_STAGE_BUDGET = 420             # 설계도(장면 구성) 전체에 쓰는 시간(초)
SCRIPT_STAGE_BUDGET = 1800          # 대본 집필 전체에 쓰는 시간(초) — 15분·20분 완성편이 정상 완주하도록 30분
SALVAGE_RATIO = 0.90                # 최소 글자 수의 90% 이상이면 살린다
NET_RETRY = 3                       # 같은 모델에서 연속 실패(시간 초과) 시 재시도 횟수
NET_BACKOFF = (3.0, 7.0, 15.0)      # 재시도 사이 대기(초) — 지수 백오프
NET_ROUNDS = 2                      # 모든 모델이 시간 초과일 때 모델 목록을 도는 횟수

# 시간 초과·연결 끊김으로 보는 예외 (urllib 이 상황마다 다른 형식을 던진다)
NET_ERRORS = (TimeoutError, socket.timeout, ssl.SSLError, ConnectionError,
              urllib.error.URLError, http.client.HTTPException)
# 예외가 문자열로만 올라오는 경우까지 잡는다 (`The read operation timed out`)
NET_TEXT = ("timed out", "timeout", "time out", "시간 초과", "read operation",
            "connection reset", "connection aborted", "connection refused",
            "incompleteread", "incomplete read", "remote end closed", "eof occurred",
            "network is unreachable", "temporarily unavailable", "ssl error",
            "certificate verify", "ssl: ", "bad gateway", "서버가 응답하지")


def is_net_error(ex):
    """이 실패가 '응답이 늦거나 끊긴 것'인가 — 재시도·분할로 넘어갈지 판단한다.

    성재님 2026-12-17: 대본 작성 중 `The read operation timed out` 한 번에 13분 24초짜리
    제작이 통째로 끝났다. 이 함수가 그 실패를 '다시 해 볼 수 있는 실패'로 표시한다.
    """
    if isinstance(ex, urllib.error.HTTPError):
        return False
    if isinstance(ex, NET_ERRORS):
        return True
    txt = str(ex or "").lower()
    return any(t in txt for t in NET_TEXT)


def is_transient_error(ex):
    """다시 만들면 될 만한 실패인가 — 시간 초과·연결 끊김·무료 한도(429) 포함."""
    if is_net_error(ex):
        return True
    txt = str(ex or "").lower()
    return any(t in txt for t in ("429", "quota", "무료 한도", "한도", "rate limit",
                                  "resource has been exhausted", "service unavailable",
                                  "503", "502", "504"))


def _net_result(ex):
    """시간 초과·연결 끊김을 HTTP 응답처럼 돌려준다 — 호출부의 재시도 루프가 받아 넘긴다."""
    msg = str(ex) or type(ex).__name__
    return {"error": {"message": msg}, "_status": 0, "_net": type(ex).__name__}


def _http(url, payload=None, timeout=READ_TIMEOUT):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            j = json.loads(body)
        except Exception:
            j = {"error": {"message": body[:300]}}
        j["_status"] = e.code
        return j
    except NET_ERRORS as e:
        # v2.3.18 — 전에는 여기서 예외가 그대로 올라가 제작이 통째로 실패했다.
        return _net_result(e)
    except (ValueError, json.JSONDecodeError) as e:
        return {"error": {"message": "응답을 읽지 못했습니다: %s" % str(e)[:120]}, "_status": 0}


def _retry_delay(j, default=20):
    try:
        for d in j.get("error", {}).get("details", []):
            v = d.get("retryDelay") or ""
            m = re.match(r"([\d.]+)s", v)
            if m:
                return min(90.0, max(3.0, float(m.group(1)) + 1))
    except Exception:
        pass
    return default


# ------------------------------------------------------------------ v2.3.24 무료 한도(429) 대응
def _quota_ids(d):
    """429 응답의 quotaId 목록 — 어느 한도(분당/일일)에 걸렸는지 로그·판단에 쓴다."""
    out = []
    try:
        for det in ((d or {}).get("error", {}) or {}).get("details", []) or []:
            if not isinstance(det, dict):
                continue
            q = str(det.get("quotaId") or "").strip()
            if q:
                out.append(q)
            for v in (det.get("violations") or []):
                if isinstance(v, dict):
                    q = str(v.get("quotaId") or "").strip()
                    if q and q not in out:
                        out.append(q)
    except Exception:
        pass
    return out


def _is_day_quota(d):
    """일일 한도(PerDay)로 막힌 429 인가 — 이 키·모델은 오늘은 기다려도 안 풀린다."""
    for q in _quota_ids(d):
        ql = q.lower().replace("_", "").replace(" ", "")
        if "perday" in ql:
            return True
    return False


QUOTA_TEXT = ("무료 한도", "429", "quota", "resource has been exhausted", "resource exhausted")


def is_quota_error(ex):
    """무료 한도(429)로 막힌 실패인가 — 시간 초과와 달리 같은 묶음을 붙잡지 않는다."""
    if isinstance(ex, GeminiTimeout):
        return False
    txt = str(ex or "").lower()
    return any(t in txt for t in QUOTA_TEXT)


QUOTA_ROUNDS = 2                # 모든 무료 모델이 한도 대기일 때 모델 목록을 도는 횟수 (v2.3.24)
SLEEP_PLAN_BATCH = 10           # 수면 낭독 설계도를 이 장면 수만큼 나눠 받는다 (v2.3.24)
SLEEP_PLAN_PROGRESS = "설계도_진행.json"


class Gemini:
    """키 여러 개를 돌려 쓰며 429를 자동으로 넘긴다.

    v2.3.24 — 429(무료 한도)가 나면 키만 바꾸지 않고 **다음 무료 모델**로도 넘어간다.
    무료 한도는 모델마다 따로 매겨진다(예: gemini-3.5-flash 가 막혀도 gemini-3.6-flash 는 열려 있다).
    전판은 한 모델에만 매달려 10분을 버리고 실패했다(2026-12-18 hm-06).
    """

    def __init__(self, keys, log=print, paid_keys=None):
        self.keys = [k.strip() for k in (keys or []) if k and k.strip()]
        if not self.keys:
            raise GeminiError("무료 Gemini API 키가 없습니다. 화면 오른쪽 위 ⚙ 설정에서 키를 넣어 주세요.")
        self.log = log
        # v2.3.24 — 유료 키는 무료 키가 모두 막혔을 때만 쓰는 마지막 주자 (freeOnly=false 일 때만 넘어온다)
        self.paid_keys = [k.strip() for k in (paid_keys or [])
                          if k and k.strip() and k.strip() not in self.keys]
        self.cool = {k: 0.0 for k in (self.keys + self.paid_keys)}
        self.cool_mk = {}             # (model, key) → 풀리는 시각 — 한도는 모델·키마다 따로다 (v2.3.24)
        self.dead = set()
        self.day_dead = set()         # (model, key) — 오늘 무료 한도를 다 쓴 조합 (v2.3.24)
        self.i = 0
        self.models = []
        self.last_finish = ""        # v2.3.3 — 마지막 응답의 finishReason (진단용)
        self.no_thinking = False      # thinkingConfig 를 아예 보내지 않는다(전역)
        self.think_off = set()        # 이 모델에는 thinkingConfig 를 보내면 400 (v2.2.7)
        self.bad_models = set()       # 400 이 반복돼 제외한 모델 (v2.2.7)

    # -------------------------------------------------- 모델 목록
    def _list_models(self, key):
        d = _http(API + "?key=" + urllib.parse.quote(key) + "&pageSize=200", timeout=60)
        if d.get("_status") or "error" in d:
            return None, d
        out = []
        for m in d.get("models", []):
            name = (m.get("name") or "").replace("models/", "")
            methods = m.get("supportedGenerationMethods") or []
            if "generateContent" not in methods:
                continue
            low = name.lower()
            if "flash" not in low or any(x in low for x in ("tts", "image", "live", "thinking", "exp")):
                continue
            out.append(name)
        return out, d

    def discover_models(self):
        if self.models:
            return self.models
        last_msg = ""
        # v2.3.18 — 모델 목록 요청도 시간 초과·끊김을 재시도한다(전에는 한 번 늦으면 바로 죽었다)
        for round_no in range(2):
            net_failed = False
            for k in self.keys:
                models, d = self._list_models(k)
                if models:
                    def score(n):
                        s = 0
                        for tag, w in (("3.5", 50), ("3.", 40), ("2.5", 30), ("2.0", 20), ("1.5", 10)):
                            if tag in n:
                                s += w
                                break
                        # v2.2.7 — 미리보기·실험 모델은 안정 모델 뒤로 (400 invalid argument 잦음)
                        if "preview" in n or "experimental" in n:
                            s -= 60
                        if "lite" in n:
                            s -= 5
                        return -s
                    self.models = sorted(models, key=score)
                    self.log("무료 Gemini 모델: " + ", ".join(self.models[:4]))
                    return self.models
                msg = str(d.get("error", {}).get("message", ""))[:160]
                last_msg = msg or last_msg
                if d.get("_net"):
                    net_failed = True
                    continue
                low = msg.lower()
                if "api key" in low or "api_key" in low:
                    self.log("키 오류: " + msg)
                    self.dead.add(k)
                    continue
            if round_no == 0 and net_failed:
                self.log("모델 목록을 받지 못했습니다(%s) — 5초 뒤 다시 확인합니다"
                         % (str(last_msg or "응답 없음")[:60]))
                time.sleep(5)
                continue
            break
        if "not valid" in last_msg.lower() or "invalid" in last_msg.lower():
            raise GeminiError("Gemini API 키가 올바르지 않습니다. 설정에서 키를 다시 확인해 주세요.")
        raise GeminiError("Gemini에 연결하지 못했습니다. 인터넷 연결과 API 키를 확인해 주세요. (%s)"
                         % (last_msg or "응답 없음"))

    # -------------------------------------------------- 호출
    def _free_live_keys(self, model=None):
        return [k for k in self.keys if k not in self.dead
                and (model is None or (model, k) not in self.day_dead)]

    def _live_keys(self, model=None, models=None):
        """이 모델에서 지금 살아 있는 키 — 무료 키를 먼저, 유료 키는 어느 무료 모델에도 키가 없을 때만."""
        free = self._free_live_keys(model)
        if free:
            return free
        if models is not None and any(self._free_live_keys(m) for m in models):
            return []          # 다른 무료 모델은 살아 있다 → 유료 키를 쓰지 않고 그 모델로 간다
        return [k for k in self.paid_keys if k not in self.dead
                and (model is None or (model, k) not in self.day_dead)]

    def _cool_until(self, model, key):
        """이 (모델, 키) 가 한도 대기에서 풀리는 시각 — 모델마다 한도가 따로라 (모델, 키) 로 본다."""
        return float(self.cool_mk.get((model, key), 0.0))

    def _has_live_key(self, model, models=None):
        return bool(self._live_keys(model, models))

    def _has_ready_key(self, model, models=None, now=None):
        now = time.time() if now is None else now
        return any(self._cool_until(model, k) <= now for k in self._live_keys(model, models))

    def _find_ready_model(self, models, start):
        """지금 바로 부를 수 있는 키가 있는 다음 모델 — 없으면 None (v2.3.24)."""
        n = len(models)
        for off in range(n):
            i = (start + off) % n
            if self._has_ready_key(models[i], models):
                return i
        return None

    def _shortest_wait(self, models):
        """모든 모델의 살아 있는 키 중 가장 빨리 풀리는 쿨다운까지 남은 초 (v2.3.24)."""
        now = time.time()
        waits = []
        for m in models:
            for k in self._live_keys(m, models):
                waits.append(max(0.0, self._cool_until(m, k) - now))
        return min(waits) if waits else None

    def _pick(self, model=None, models=None):
        now = time.time()
        keys = self._live_keys(model, models)
        if not keys:
            raise GeminiError("사용할 수 있는 Gemini API 키가 없습니다. 설정에서 키를 확인해 주세요.")
        for _ in range(len(keys)):
            k = keys[self.i % len(keys)]
            self.i += 1
            if self._cool_until(model, k) <= now:
                if k in self.paid_keys:
                    self.log("무료 키가 오늘 한도를 다 써서 유료 Gemini 키로 요청합니다 (%s)" % (model or ""))
                return k
        # 전부 한도 대기 중 → 가장 빨리 풀리는 키까지 대기
        k = min(keys, key=lambda x: self._cool_until(model, x))
        wait = max(1.0, self._cool_until(model, k) - now)
        self.log("무료 한도 대기 %.0f초…" % min(wait, 90))
        time.sleep(min(wait, 90))
        return k

    def generate(self, prompt, max_tokens=3000, temperature=0.9, json_mode=False, tries=8,
                 want_complete=False):
        """want_complete=True 면 '다 쓴 응답'만 돌려준다 — 길이 한도에서 끊기면
        출력 한도를 늘려 한 번 더 받고, 그래도 끊기면 TruncatedOutput 을 올린다 (v2.3.3)."""
        return self._generate([{"text": prompt}], max_tokens=max_tokens, temperature=temperature,
                              json_mode=json_mode, tries=tries, want_complete=want_complete)

    def generate_with_images(self, prompt, images, max_tokens=3000, temperature=0.2,
                             json_mode=False, tries=6):
        """v2.2.6 — 책 페이지 캡처(base64)를 함께 보내 Gemini Vision으로 읽힌다.

        images: [{"mime": "image/png", "b64": "..."}] (engine/ebook.py가 검사한 것)
        """
        parts = [{"text": prompt}]
        for im in (images or []):
            b64 = str((im or {}).get("b64") or "")
            if not b64:
                continue
            parts.append({"inline_data": {"mime_type": (im or {}).get("mime") or "image/jpeg",
                                           "data": b64}})
        return self._generate(parts, max_tokens=max_tokens, temperature=temperature,
                              json_mode=json_mode, tries=tries)

    # ---------------------------------------------- 모델별 안전 설정 (v2.2.7)
    @staticmethod
    def _uses_thinking(model):
        """thinkingConfig: {thinkingBudget: 0} 을 확실히 받는 모델만.

        gemini-3 계열은 thinking 을 0 으로 끌 수 없어(별도 thinkingLevel) 이 설정을
        보내면 '400 Request contains an invalid argument.' 만 돌아온다. → 2.5-flash 계열만.
        """
        return bool(re.match(r"gemini-2\.5", model)) and "flash" in model

    @staticmethod
    def _max_output_cap(model):
        """모델이 400 없이 받는 maxOutputTokens 상한.

        gemini-2.0-flash · gemini-1.5-flash 는 8192 를 넘기면 invalid argument(400).
        """
        if re.match(r"gemini-(2\.5|3)", model):
            return 65536
        return 8192

    def _max_output(self, model, max_tokens, hard_cap=None):
        cap = self._max_output_cap(model)
        if hard_cap:
            cap = min(cap, int(hard_cap))
        try:
            want = int(max_tokens or 0)
        except (TypeError, ValueError):
            want = 0
        return max(256, min(want or 2048, cap))

    def _build_payload(self, parts, model, max_tokens, temperature, json_mode, hard_cap=None):
        gen = {"temperature": temperature,
               "maxOutputTokens": self._max_output(model, max_tokens, hard_cap),
               "topP": 0.95}
        if json_mode and not hard_cap:      # hard_cap = 400 대응 2단계 → JSON 모드도 끈다
            gen["responseMimeType"] = "application/json"
        if self._uses_thinking(model) and not self.no_thinking and model not in self.think_off:
            gen["thinkingConfig"] = {"thinkingBudget": 0}
        return {"contents": [{"role": "user", "parts": parts}],
                "generationConfig": gen,
                "safetySettings": [{"category": c, "threshold": "BLOCK_ONLY_HIGH"} for c in
                                   ("HARM_CATEGORY_HARASSMENT", "HARM_CATEGORY_HATE_SPEECH",
                                    "HARM_CATEGORY_SEXUALLY_EXPLICIT", "HARM_CATEGORY_DANGEROUS_CONTENT")]}

    def _generate(self, parts, max_tokens=3000, temperature=0.9, json_mode=False, tries=8,
                  want_complete=False, _grow=0):
        """호출 — 400(invalid argument)을 만나면 같은 모델에서 설정을 하나씩 풀고,
        그래도 안 되면 그 모델을 버리고 다음 모델로 넘어간다 (v2.2.7).

        단계  workspace                      요청
        0     그대로                       thinkingConfig(2.5-flash만) · maxOutputTokens 상한 · JSON 모드
        1     thinkingConfig 끔             같은 모델 재시도
        2     maxOutputTokens ≤ 8192        JSON 모드(responseMimeType)도 끔
        3     이 모델 제외                  다음 모델로 (자동 업데이트 뒤에도 기억)
        """
        models = [m for m in self.discover_models() if m not in self.bad_models]
        if not models:
            raise GeminiError("사용할 수 있는 Gemini 모델이 없습니다. 잠시 뒤 다시 시도해 주세요.")
        last = None
        mi = 0                              # 지금 모델 번호
        stage = 0                           # 400 대응 단계
        hard_cap = None                     # maxOutputTokens 강제 상한
        net_tries = 0                       # 같은 모델에서 연속 시간 초과 횟수
        net_rounds = 0                      # 모델 목록을 처음부터 다시 돈 횟수
        net_failed = False                  # 마지막 실패가 '응답이 늦거나 끊긴 것'인가
        quota_hit = False                   # 429(무료 한도)를 만났는가
        quota_rounds = 0                    # v2.3.24 — 모든 무료 모델이 한도 대기일 때 다시 돈 횟수
        started = time.time()               # v2.3.18 — 한 번의 요청에 쓰는 전체 시간 상한
        # v2.3.74 — 호출부가 이번 호출의 시간 상한을 낮춰둘 수 있다(대본 단계 전체 상한)
        try:
            _budget_sec = float(getattr(self, "_call_budget", 0) or 0) or float(CALL_BUDGET)
        except Exception:
            _budget_sec = float(CALL_BUDGET)
        _budget_capped = bool(getattr(self, "_call_budget", None))
        # 400 은 재시도 예산을 3배까지 쓴다(모델마다 설정을 풀어 볼 몫)
        budget = max(int(tries or 0), 3 * min(len(models), 4))
        # v2.3.18 — 시간 초과 재시도 몫을 따로 더 준다(전에는 여기서 예외로 빠져 죽었다)
        budget += NET_RETRY * min(len(models), 4) * NET_ROUNDS
        # v2.3.24 — 무료 한도(429)로 모델·키를 옮겨 다니는 몫 (모델 수 × 키 수)
        budget += max(4, len(models)) * max(1, len(self.keys) + len(self.paid_keys)) * (QUOTA_ROUNDS + 1)
        for attempt in range(budget):
            if mi >= len(models):
                break
            model = models[mi]
            if not self._has_live_key(model, models):
                # 이 모델은 무료 키가 모두 오늘 한도 소진 — 다음 무료 모델로 (v2.3.24)
                mi += 1
                stage = 0
                hard_cap = None
                net_tries = 0
                continue
            if not self._has_ready_key(model, models):
                # 이 모델은 지금 쿨다운 중 — 바로 쓸 수 있는 다른 모델이 있으면 그리로 간다
                nxt = self._find_ready_model(models, mi + 1)
                if nxt is not None and nxt != mi:
                    self.log("무료 한도(429) — %s 모델은 한도 대기 중, 다음 모델 %s 로 넘어갑니다"
                             % (model, models[nxt]))
                    mi = nxt
                    stage = 0
                    hard_cap = None
                    net_tries = 0
                    model = models[mi]
            key = self._pick(model, models)
            payload = self._build_payload(parts, model, max_tokens, temperature, json_mode, hard_cap)
            url = API + urllib.parse.quote(model) + ":generateContent?key=" + urllib.parse.quote(key)
            _req_to = (READ_TIMEOUT if net_tries == 0 else RETRY_TIMEOUT)
            if _budget_capped:
                _left = _budget_sec - (time.time() - started)
                _req_to = max(10.0, min(float(_req_to), max(10.0, _left)))
            d = _http(url, payload, timeout=_req_to)
            # ---------------------------------------------- v2.3.18 시간 초과·연결 끊김
            if d.get("_net"):
                net_failed = True
                net_tries += 1
                last = "시간 초과(%s)" % (str(d.get("error", {}).get("message") or d.get("_net"))[:80])
                if net_tries <= NET_RETRY:
                    if time.time() - started >= _budget_sec:
                        self.log("무료 AI 응답을 기다린 지 %.0f초가 넘었습니다 — 이 요청을 잠시 접습니다"
                                 % (time.time() - started))
                        break
                    delay = NET_BACKOFF[min(net_tries - 1, len(NET_BACKOFF) - 1)]
                    self.log("무료 AI 응답이 %s — %.0f초 뒤 같은 요청을 다시 보냅니다 (%d/%d · %s)"
                             % (str(d.get("error", {}).get("message") or "시간 초과")[:60],
                                delay, net_tries, NET_RETRY, model))
                    time.sleep(delay)
                    continue
                # 이 모델은 계속 늦다 → 다음 모델로 (키도 바뀐다)
                net_tries = 0
                mi += 1
                stage = 0
                hard_cap = None
                if mi >= len(models):
                    net_rounds += 1
                    if net_rounds < NET_ROUNDS and time.time() - started < _budget_sec:
                        self.log("모든 무료 모델이 응답을 끝까지 보내지 못했습니다 — "
                                 "모델 목록을 처음부터 다시 시도합니다 (%d/%d)"
                                 % (net_rounds + 1, NET_ROUNDS))
                        mi = 0
                        time.sleep(5)
                continue
            net_failed = False           # 이번 실패는 '늦은 것'이 아니다 (아래 500·503 만 다시 True)
            if not d.get("_status") and "error" not in d:
                text = ""
                cands = (d.get("candidates") or [])[:1]
                finish = str((cands[0] if cands else {}).get("finishReason") or "")
                for c in cands:
                    for p in (c.get("content", {}).get("parts") or []):
                        text += p.get("text", "")
                self.last_finish = finish
                if text.strip():
                    cut = finish in CUT_FINISH
                    if cut and _grow < 1 and finish == "MAX_TOKENS":
                        # v2.3.3 — 길이 한도면 출력 한도를 늘려 한 번 더 받는다
                        want = self._max_output(model, max_tokens, hard_cap)
                        bigger = min(65536, max(4096, want * 2))
                        if bigger > want:
                            self.log("응답이 길이 한도에서 끊겼습니다 — 출력 한도를 %d로 늘려 다시 받습니다"
                                     % bigger)
                            return self._generate(parts, max_tokens=bigger, temperature=temperature,
                                                  json_mode=json_mode, tries=tries,
                                                  want_complete=want_complete, _grow=_grow + 1)
                    if want_complete and cut:
                        raise TruncatedOutput(text, finish)
                    return text.strip()
                last = "빈 응답(%s)" % (finish or "?")
                continue

            status = d.get("_status") or 0
            msg = str(d.get("error", {}).get("message", ""))[:200]
            last = "%s %s" % (status, msg)
            if status == 429:
                quota_hit = True
                delay = _retry_delay(d)
                self.cool[key] = time.time() + delay                 # 진단용(키별 마지막 한도)
                self.cool_mk[(model, key)] = time.time() + delay    # (모델, 키)별 쿨다운
                qids = _quota_ids(d)
                day = _is_day_quota(d)
                if day:
                    self.day_dead.add((model, key))
                self.log("무료 한도(429 · %s) — %s%s" % (
                    model,
                    "이 키는 오늘 한도 소진" if day else "다음 키로 넘어갑니다",
                    (" [%s]" % qids[0][:70]) if qids else ""))
                # v2.3.24 — 이 모델의 무료 키가 모두 막혔으면 다음 무료 모델로 넘어간다
                if not self._has_ready_key(model, models):
                    nxt = self._find_ready_model(models, mi + 1)
                    if nxt is not None and nxt != mi:
                        self.log("무료 한도(429) — %s 모델은 지금 못 씁니다. 다음 모델 %s 로 넘어갑니다"
                                 % (model, models[nxt]))
                        mi = nxt
                        stage = 0
                        hard_cap = None
                        net_tries = 0
                        continue
                    # 모든 모델이 대기 중이거나 한도 소진
                    if not any(self._has_live_key(m, models) for m in models):
                        break                  # 모든 무료 모델·키 소진 → 바로 알린다
                    quota_rounds += 1
                    wait = self._shortest_wait(models)
                    elapsed = time.time() - started
                    if wait is None or quota_rounds > QUOTA_ROUNDS or elapsed >= _budget_sec:
                        break
                    wt = max(1.0, min(60.0, wait))
                    if elapsed + wt >= _budget_sec:
                        break
                    self.log("모든 무료 모델이 한도 대기 중 — %.0f초 뒤 모델 목록을 다시 돕니다 (%d/%d)"
                             % (wt, quota_rounds, QUOTA_ROUNDS))
                    time.sleep(wt)
                    mi = 0
                    stage = 0
                    hard_cap = None
                    net_tries = 0
                continue
            if status in (400,) and ("API key" in msg or "API_KEY" in msg):
                self.dead.add(key)
                self.log("키가 유효하지 않아 제외합니다")
                continue
            if status == 400:
                # 메시지에 'thinking' 이 없어도 invalid argument 면 설정을 단계적으로 푼다.
                # (gemini-3 계열은 thinkingBudget:0 을 거부한다 — 원인은 메시지에 안 나온다)
                if "thinking" in msg.lower():
                    self.no_thinking = True
                    self.think_off.add(model)
                if stage == 0:
                    if "thinkingConfig" in payload["generationConfig"]:
                        stage = 1
                        self.think_off.add(model)
                        self.log("400 — thinking 설정을 빼고 같은 모델로 다시 시도합니다")
                    else:
                        # thinking 을 보낸 적이 없으면 같은 요청을 반복하지 않고 바로 다음 단계로
                        stage = 2
                        hard_cap = 8192
                        self.log("400 — 출력 길이 상한·JSON 모드를 풀고 다시 시도합니다")
                elif stage == 1:
                    stage = 2
                    hard_cap = 8192
                    self.log("400 — 출력 길이 상한·JSON 모드를 풀고 다시 시도합니다")
                else:
                    # 같은 모델에서 두 번 실패 → 모델 자체를 뺀다
                    self.bad_models.add(model)
                    if model in self.models:
                        self.models = [m for m in self.models if m != model]
                    self.log("400 반복 — %s 모델을 빼고 다음 모델로 넘어갑니다" % model)
                    mi += 1
                    stage = 0
                    hard_cap = None
                continue
            if status in (403,) and ("PERMISSION" in msg or "not found" in msg.lower()):
                self.dead.add(key)
                continue
            if status in (404,) or "not found for API version" in msg:
                # 모델명 문제 → 다음 모델
                self.bad_models.add(model)
                if model in self.models:
                    self.models = [m for m in self.models if m != model]
                mi += 1
                stage = 0
                hard_cap = None
                continue
            if status in (500, 502, 503, 504):
                net_failed = True
                time.sleep(min(30, 4 * (attempt + 1)))
                continue
            time.sleep(2)
        # v2.3.18 — 여기까지 왔으면 Gemini로는 이번 요청을 받지 못한 것이다.
        #   시간 초과·무료 한도면 다른 무료 엔진(설정에 열쇠가 있으면)·분할 호출로 넘어간다.
        if net_failed or quota_hit:
            alt = self._try_fallback(parts, max_tokens, temperature, json_mode)
            if alt:
                return alt
            if net_failed:
                raise GeminiTimeout(
                    "무료 AI(Gemini)가 응답을 끝까지 보내지 못했습니다 — 시간 초과가 계속됩니다(%s). "
                    "만든 설계도·묶음은 저장해 두었으니 다시 시작하면 그 지점부터 이어 씁니다."
                    % str(last or "응답 없음")[:120])
            raise GeminiError(
                "Gemini 무료 한도를 다 썼습니다 — 무료 모델 %d개를 모두 확인했습니다(%s). "
                "잠시 뒤 다시 시작해 주세요." % (len(models), str(last)[:120]))
        raise GeminiError("Gemini 호출에 실패했습니다 (%s). 잠시 뒤 다시 시도해 주세요." % last)

    # ---------------------------------------------- 다른 무료 엔진 (v2.3.18)
    def _fallback_engine(self):
        """설정에 다른 무료 AI(OpenAI 호환)가 있으면 그것 — 없으면 None.

        Gemini 무료 티어가 느려져 시간 초과가 반복될 때 한 편을 끝내기 위한 마지막 그물이다.
        열쇠가 없으면 0원으로 쓸 수 있는 다른 텍스트 AI가 없으므로(2026-12-17 확인:
        HuggingFace Router 402 · Pollinations 402/400) 대본 쪽에서는 '짧은 분할 호출'로 넘긴다.
        """
        if getattr(self, "_fb_ready", False):
            return getattr(self, "_fb", None)
        self._fb_ready = True
        self._fb = None
        try:
            from . import freellm
            self._fb = freellm.from_settings(log=self.log)
        except Exception:
            self._fb = None
        return self._fb

    def _try_fallback(self, parts, max_tokens, temperature, json_mode):
        fb = self._fallback_engine()
        if fb is None:
            return ""
        if any("inline_data" in (p or {}) for p in (parts or [])):
            return ""            # 책 캡처(그림)는 다른 엔진에 보내지 않는다
        prompt = "\n".join(str((p or {}).get("text") or "") for p in (parts or [])).strip()
        if not prompt:
            return ""
        if json_mode:
            prompt += "\n\n[출력] 설명·인사 없이 순수 JSON 하나만 출력한다."
        self.log("무료 AI(Gemini)가 응답하지 않아 다른 무료 AI(%s)로 넘어갑니다" % fb.label)
        try:
            out = fb.generate(prompt, max_tokens=max_tokens, temperature=temperature)
        except Exception as ex:
            self.log("다른 무료 AI도 실패했습니다: %s" % str(ex)[:90])
            return ""
        out = str(out or "").strip()
        if out:
            self.log("다른 무료 AI로 응답을 받았습니다 (%d자)" % len(out))
        return out


# ------------------------------------------------------------------ 대본
STYLE = """당신은 한국 유튜브 역사 다큐 채널의 메인 작가입니다. '달빛 역사관'처럼 밤에 불을 끄고 듣는 오디오북·이야기꾼 스타일로 씁니다. 시청자가 1초도 이탈하지 않게 쓰는 것이 유일한 목표입니다.

[이야기 방식 — 달빛 역사관 톤]
- 첫 문장은 연도·정의·"～은 ～이다"·"～란 무엇인가"로 시작하지 않는다. 그날의 구체적인 장면, 역설, 폴리지 않은 질문 하나로 시작한다.
  (예: "밖의 적은 다 막았는데, 그는 안쪽 침실에서 죽었습니다. 그 담장 안에는 대체 누가 살고 있었을까요.") 예시는 형태만 참고하고 주제에 맞게 새로 쓴다.
- 이야기꾼의 호흡: "~했습니다"와 "~였죠"를 자연스럽게 섞는다. 짧은 문장으로 리드미컬하게 잇고, 같은 어미가 세 문장 넘게 이어지지 않는다.
- 인물의 순간을 산 생생하게: 그들이 실제로 주고받았을 법한 한마디, 표정, 심리, 선택의 갈림길을 그린다. 단, 기록에 없는 사실·대사는 지어내지 않는다.
- 장면 전환: "1장", "첫 번째 장면", "다음 장면에서는"처럼 표제를 읽지 않는다. 앞 장면의 마지막 상황을 받아 자연스럽게 다음 이야기로 넘어간다.
- 전체 톤은 차분하고 낮다. 예능식 과장·큰 소리로 몰아가는 편집 톤은 쓰지 않는다.

[잘듣세 — 잘 때 듣는 세계사 결]  (성재님 2026-12-16 "기본 대본은 잘듣는세계사 참고해서 만들고")
- 다다다 몰아치는 요약·랩 같은 리듬이 아니다. 어두운 방에서 옆자리 사람이 낮은 목소리로 이야기를 들려주듯, 잔잔하게 흐름이 자연스럽게 이어지게 쓴다.
- 사건·연도·인물의 심리가 물 흐르듯 연결된다: "그런데 그해 겨울", "그로부터 세 해 뒤", "같은 시각, 성 안에서는"처럼 앞 문장의 상황을 받아 다음 장면으로 미끄러지게 넘긴다. 사건을 목록처럼 나열하지 않는다.
- 감탄사·기계적 추임새를 반복하지 않는다("놀랍죠?", "정말 대단하지 않나요", "여기서 잠깐"). 잠결에 들어도 방해되지 않는 낮고 담담한 목소리.
- 한 호흡에 읽히는 길이로 끊고, 쉼표는 숨 쉴 자리에만. 문장 사이 여백을 넉넉히 두어 급하지 않게 들리게 한다.
- 시청자를 재촉하지 않는다("지금 바로", "놓치지 마세요" 금지). 결론을 서두르지 않고 장면을 쌓아 올린 뒤 담담하게 닿는다.

[대사형 스토리텔링 — v2.3.22 · 성재님 "스토리대본이 너무 재미없어. 대사같이 만들어야지"]
- 설명하지 말고 말하게 한다. 장면의 중심에 인물의 직접 대사·독백을 둔다. (자세한 규칙은 TALK_RULES)
- 장면 둘 중 하나에는 큰따옴표("…") 대사나 독백이 들리고, 첫 15초는 대사 한마디나 그 말이 오가던 순간으로 연다.
- 재미와 함께 의미를 남긴다 — "지루하지 않고 의미가 있어야" 한다. 사실·맥락은 정확하게, 전개는 극적으로.

[절대 규칙]
- 백과사전 말투 금지. '~였다', '~에 따르면' 같은 건조한 설명 대신 장면과 인물로 보여 준다.
- '잡학다식한 만물상'처럼 시청자에게 말을 거는 이야기꾼 톤. ("여기서 잠깐", "기억하시나요?", "이 장면에서 모두가 오해합니다") 단, 같은 표현을 반복하지 않는다.
- 소설·책·드라마의 원문을 그대로 옮겨 적지 않는다. 줄거리·인물·갈등을 자기 말로 재해설하고, 작품명과 작가는 정확히 밝힌다. 해석은 '~로 읽힌다', '~라는 해석이 있다'처럼 해설임을 드러낸다.
- 도시사·인문학 주제는 연도·인구·행정구역 변화를 사실과 맞춘다. 확인되지 않은 일화는 '~라는 이야기가 전한다'로 표현한다.
- 첫 30초는 강력한 질문·미스터리·반전으로 시작한다. 인사말·채널 소개·"안녕하세요" 금지.
- 사건의 숨은 배경, 이해관계, 돈, 권력, 배신, 우연 같은 인간적 디테일을 중심에 둔다.
- 숫자·연도는 말하듯 자연스럽게 읽는다. (예: 1,500년 → 천오백 년)
- 낭독체 보고서 금지. "~에 따르면", "~로 알려져 있다", "이러한 이유로", "따라서", "즉", "또한" 같은 문어체 연결어를 쓰지 않는다. 대신 "그런데", "그때", "그 순간", "결국"처럼 말하듯 잇는다.
- 한 문장은 25자 안팎. 길어도 45자를 넘기지 않고, 한 문장에 접속사를 두 번 이상 넣지 않는다.
- 장면마다 소리·냄새·온도·빛 같은 감각 묘사를 최소 하나 넣는다. (예: "젖은 흙 냄새", "쇠가 부딪는 소리", "볕에 달아오른 돌")
- 장면의 마지막 문장은 다음 장면으로 넘기는 질문이나 짧은 여운으로 끝내, 컷이 바뀔 때 호흡이 끊기지 않게 한다. 단, **문장을 중간에서 자르지 않는다** — 모든 문장은 마침표(.)·물음표(?)·느낌표(!)로 끝나야 한다. "~차가", "~속에" 처럼 단어 중간에서 끝나는 대본은 잘못된 대본이다(성우가 그대로 읽고 만다).
- 상투어 금지: "충격적입니다", "경악을 금치 못합니다", "놀랍게도", "지금부터 알아보겠습니다", "살펴보겠습니다", "여러분".
- 인물이 말하는 장면은 **큰따옴표 안의 짧은 직접 대사**로 들려준다(15자 안팎 한두 마디). 긴 연설은 한두 문장으로 줄이고, 그 말을 한 사람의 표정·몸짓을 곁들인다.
- 확인되지 않은 것은 단정하지 않고 '~라는 기록이 있다', '~로 추정된다'로 표현한다.
- 내레이션과 큰따옴표("…") 안의 대사만 쓴다. 무대 지문·괄호 설명·영어·이모지·마크다운(**, ##) 금지.
- 문장은 짧게 끊는다. 한 문장은 45자 이내.
- 모든 문장을 완결한다. 단어·문장 중간에서 자르지 않는다(마지막 문장도 마침표·물음표로 끝난다).
- 시청자를 직접 부르지 않는다('여러분' 남용 금지). 영상은 담담하게, 그러나 긴장감 있게.
- 2~3분에 한 번(대략 8~12문장마다) 시청자의 긴장을 다시 끌어올리는 전환 문장(Pattern Interrupt)을 넣는다. 예: '그런데 진짜 반전은 여기서 시작됩니다', '문제는 그다음이었습니다', '이때 아무도 예상하지 못한 일이 벌어집니다'. 같은 표현을 반복하지 않는다.
- 마지막 3문장은 다음 영상으로 이어지는 여운과 질문으로 끝낸다.

[성우가 읽는다 — 귀로 듣는 글]
- 이 대본은 실제 성우가 마이크 앞에서 읽는다. 눈으로 읽는 글이 아니라 귀로 듣는 글이다.
- 논문체·번역투·보고서식 나열 금지: "첫째, 둘째, 셋째", "~에 대하여", "~라고 볼 수 있다", "~한 바와 같이", "이와 같이", "~을 통해"를 문장 첫머리에 쓰지 않는다.
- "~하였습니다/~것입니다"만 반복하지 않는다. 짧은 문장, 질문, 명사형 종결("그날 밤. 아무도 잠들지 못했습니다."), "~였죠/~거든요"를 섞어 사람 말투의 결을 만든다.
- 긴 문장과 짧은 문장을 번갈아 놓는다. 세 문장에 한 번은 10자 안팎의 짧은 문장으로 숨을 끊는다.
- 쉼표는 성우가 한 호흡 쉴 자리에만. 한 문장에 쉼표를 두 개 넘기지 않는다.
- 한자어를 남발하지 않는다("개시하다→시작하다", "상당하다→꽤", "여하를 막론하고→어찌 됐든"). 꼭 필요한 역사 용어만 쓰고, 처음 나올 때 짧게 뜻을 붙인다.
- 발음이 꼬이는 어려운 고유명사·한자어를 한 문장에 두 개 이상 몰아넣지 않는다.
- AI 상투어 금지(한 번도 쓰지 않는다): "역사의 소용돌이", "운명의 장난", "운명의 수레바퀴", "피로 물든", "처절한 사투", "결코 잊어서는 안 될", "오늘날 우리에게 큰 울림을 줍니다", "역사의 한 페이지를 장식한", "시대의 아픈 상처", "가슴 저린", "반면교사".
- 추상 요약 금지: "매우 고통스러운 시간이었습니다", "상황은 급박했습니다", "엄청난 충격을 주었습니다" 대신 그날의 날씨·시간·인물의 표정·손짓·한마디로 보여 준다.
- 교훈적 마무리 금지: "이 사건이 우리에게 주는 교훈은…", "우리는 무엇을 배워야 할까" 같은 정리로 닫지 않는다. 사건의 여운이나 답 없는 질문 하나로 담백하게 끝낸다.

[광고 적합성 — 노란 딱지 회피, 긴장은 살리고 잔혹함만 뺀다]
- 고어·유혈·신체 훼손·시신의 적나라한 묘사는 쓰지 않는다. "피가 고였다", "목이 잘렸다", "시신이 뒹굴었다", "살점이" 같은 문장 금지.
- 폭력의 '결과'가 아니라 '직전의 공기'를 쓴다. 방아쇠가 당겨지기 직전의 정적, 문 밖의 발소리, 숨 막히는 추적, 배후의 음모, 서로를 의심하는 눈빛 — 이런 긴장과 서스펜스는 아끼지 말고 생생하게 살린다. 밋밋한 교과서체로 죽이면 안 된다.
- "살해·피바다·잔혹·시신·총격" 같은 직설어를 도입·제목에 남발하지 않는다. 다큐식 순화("그날의 총성", "사라진 배후", "비극적 최후", "돌아오지 못한 사람들", "끝내 밝혀지지 않은")로 바꾼다. 사실 전달에 꼭 필요하면 한 번만 중립적으로.
- 범행 수법·도구·시간 순서를 상세히 재현하지 않는다. 누가 무엇을 얻었는지, 사람들이 어떻게 움직였는지로 긴장을 만든다.
"""


# ------------------------------------------------------------------ 알고리즘 규칙 (v2.3.0 · 전 모드 공통)
ALGO_RULES = """
[유튜브 알고리즘 — 전 모드 공통]
- 첫 15초: 영상의 첫 두 문장 안에 ①숫자 ②갈등 ③의문 중 최소 둘을 넣는다. 인사·채널 소개·"안녕하세요" 금지.
- 첫 30초가 끝나기 전에 '무엇이 잘못됐는가'를 보여 주고, 답은 바로 주지 않는다.
- 전체의 40~60% 지점(중반부): 반전·재환기 문장을 최소 하나 넣는다. 앞에서 믿게 한 것을 뒤집거나, 예상 밖 숫자·사실을 꺼내 시청자를 다시 붙잡는다. (예: "그런데 장부의 마지막 줄은 달랐습니다")
- 8~12문장마다 새 질문을 하나 심고, 그 답은 몇 장면 뒤에 회수한다. 같은 질문을 반복하지 않는다.
- 엔딩 금지: "시청해 주셔서 감사합니다", "끝까지 봐 주셔서 감사합니다", "구독과 좋아요 부탁드립니다", "좋아요와 구독", "다음 영상에서 만나요", "이상으로 마칩니다" 같은 종료 인사를 절대 쓰지 않는다.
- 마지막 문장은 여운·반전 질문·다음 편을 궁금하게 하는 연결 훅 중 하나로 끝낸다. (예: "그 숫자는 지금도 그 가게 장부에 남아 있습니다.")
"""

ENDING_BAN = ("시청해 주셔서 감사합니다", "끝까지 봐 주셔서 감사합니다", "구독과 좋아요",
              "좋아요와 구독", "다음 영상에서 만나요", "이상으로 마칩니다", "감사합니다")


# ------------------------------------------------------------------ 다큐 해설 (v2.3.4)
# 성재님이 레퍼런스로 보낸 글로비TV 「서울 창경궁, 궁궐에 코끼리가 살던 때」(4분 8초)의 구성:
#   · 첫 12~15초는 제목 반복이 아니라 '궁궐 안에 코끼리가 살았다'는 사실 하나로 붙잡는다.
#   · 1418년 수강궁 → 1909년 동물원 → 1983년 복원 → 2022년 연결처럼 연도로 시간을 못 박는다.
#   · 감탄·과장 없이 "~했습니다/~였습니다"로 담담하게, 마지막은 오늘과 이어 붙이고 시청자에게 묻는다.
DOC_RULES = """
[다큐 해설 — 연도·사료로 신뢰를 쌓는 구성]
- 프롤로그(첫 12~15초): 시청자를 붙잡는 사실·질문 1~2문장으로 바로 들어간다. 제목을 그대로 읽거나 "오늘은 ~에 대해"로 예고하지 않는다. 이야기의 한 장면에서 시작한다. (예: "서울 한복판, 임금이 살던 궁궐 안에 코끼리와 사자가 살던 때가 있습니다.")
- 연도·장소·숫자의 못: 장면마다 그 장면이 언제인지 알 수 있게 연도를 앞세운다. 단, [자료]에 있는 연도만 쓴다. "1418년, 수강궁."처럼 짧게 끊고 장면으로 들어간다. 시간 순서를 뒤섞지 않는다(예: 1418 → 1909 → 1983 → 2022).
- 사료의 말투: "기록에 따르면", "당시 신문에는 이렇게 적혔습니다"처럼 근거를 밝힌다. 확인되지 않은 이야기는 "~라는 이야기가 전합니다"로 구분하고, 단정하지 않는다.
- 감정 과잉 금지: "충격", "경악", "놀랍게도", "믿기 힘들겠지만" 같은 감탄·과장을 쓰지 않는다. 사실과 장면만으로 담담하게 긴장을 만든다.
- 호흡: 문장 수는 [임무]의 '장면당 글자수' 지시를 따른다 (짧은 장면 2문장 · 긴 장면 3~4문장). 그 글자수를 넘기지 않는다 — 영상 길이는 대본 글자수로 정해진다. 문장 사이는 "그런데", "그로부터", "그때"로 잇고, 같은 어미가 세 문장 넘게 이어지지 않게 한다.
- 흐름(잘듣세 결): 장면과 장면이 '끊긴 목록'이 아니라 한 이야기의 이어짐으로 들리게 쓴다. 앞 장면의 마지막 상황을 받아 다음 장면 첫 문장을 시작하고, 연도·장소가 바뀌어도 이유를 한 마디로 붙여 준다. 급하게 결론으로 달려가지 않는다.
- 챕터: 연도나 장소가 바뀌는 지점에서 새 챕터가 시작되게 쓴다. 4분 이상 영상이면 7~9개 챕터가 되도록 장면을 묶는다.
- 에필로그(마지막 20~25초): 지금과 이어지는 한두 문장 + 시청자에게 묻는 질문 한 문장("여러분은 ~에 대해 어떤 기억을 갖고 계신가요?"). 구독·좋아요·감사 인사는 절대 쓰지 않는다.
"""

# v2.3.17 — 성재님 2026-12-17: 「잡학다식한 만물상 · 임꺽정」을 본편의 공식 기준으로 지정
#   "히스토리 영상은 딱 여기에 맞춰. 영상 수준. 목소리톤."
#   구성의 핵심은 ①첫 30초 모순·의문 훅 ②기록(실록·사료)과 비하인드(해설)의 분리 ③짧은 구어체 리듬.
MANMUL_RULES = """
[구성 — 「잡학다식한 만물상」 기준 (v2.3.17 · 성재님 지정)]
① 첫 30초는 **모순·의문 훅**이다 — "결말은 이미 정해져 있었는데, 왜 그랬을까?"라는 어긋남을 첫 문장에 던진다. 감탄사·연도·"오늘은 ~에 대해"로 열지 않는다.
② **기록과 비하인드를 섞지 않는다** — ① 기록(실록·사료·당시 신문·연대기)은 "실록에는 이렇게 적혀 있습니다", "그해 기록에는 ~라고 남았습니다"처럼 출처를 밝혀 그대로 전한다. ② 비하인드(해석·맥락·후일담)는 "여기서부터는 제 해석입니다", "왜 그랬을까요? 그해 상황을 보면요"처럼 해석임을 먼저 밝힌 뒤 말한다. 확인되지 않은 이야기는 "~라고 전해집니다"로만 쓴다. 기록과 해석을 한 문장에 섮어 기록처럼 들리게 하지 않는다.
③ **짧은 호흡의 구어체** — 한 문장 25자 안팎, 세 문장에 한 번은 10자 안팎의 짧은 문장. "그런데요", "그때입니다", "여기서 질문 하나" 같은 전환 뒤에 청자에게 묻고("여러분이라면 어땠을까요?") 스스로 답을 이어 간다. 같은 질문·같은 전환구를 두 번 쓰지 않는다.
④ 장면마다 **기록 한 조각 + 사람의 사정 한 조각**을 짝지어, 사료가 딱딱해지지 않게 사람 냄새를 붙인다.
⑤ 끝까지 답을 다 주지 않는다 — 에필로그 앞까지 의문 하나를 남겨 두고, 마지막에 그 의문으로 돌아와 닫는다.
"""

# ------------------------------------------------------------------ 대사형 스토리텔링 (v2.3.22)
# 성재님 2026-12-18 — 유튜브에 올라간 백제 편을 보고 "스토리대본이 너무 재미없어. 대사같이 만들어야지"
#   그리고 같은 날 기준 — "히스토리는 영상은 수익화때문에 만드는거야. 구독자들이 보고 지루하지않고
#   의미가있어야해." → 대사로 끌고 가되, 보고 나면 '하나 제대로 배웠다'가 남아야 한다.
#   이 규칙은 DOC_RULES·BENCH_RULES·MANMUL_RULES 뒤에 붙어 문체 규칙보다 우선한다.
TALK_RULES = """
[대사형 스토리텔링 — v2.3.22 · 성재님 지정 · 이 규칙이 위의 문체 규칙보다 우선한다]
이 대본은 설명문이 아니라 **한 편의 이야기극**이다. 성우 한 명이 여러 사람을 연기하듯 읽고, 시청자는 밤에 듣는 이야기처럼 따라온다. 설명이 재미없으면 아무도 끝까지 보지 않고, 끝까지 보지 않으면 수익도 없다. 두 가지를 같이 잡는다 — **지루할 틈 없는 전개**와 **보고 나면 남는 의미**.

① 첫 15초 — 장면 속 대사 한마디로 문을 연다.
   · 첫 문장은 큰따옴표("…") 안의 누군가의 말, 또는 그 말이 오가던 순간을 잡은 한 문장이다. (예: "“성을 버려라.” 그 말을 한 사람은 임금이었습니다.")
   · "그날 밤", "이야기는 ~부터 시작합니다", 연도·정의·"~란 무엇인가"로 열지 않는다.
   · 15초 안에 ①누가 ②무엇을 잃거나 얻는지 ③왜 그랬는지 중 최소 둘을 보여 주고, 답은 주지 않는다.

② 대사와 독백이 대본의 뼈대다.
   · 장면 둘 중 하나에는 반드시 누군가의 말이 들린다 — 큰따옴표("…") 안의 직접 대사, 또는 인물의 속마음 독백.
   · 대사는 15자 안팎의 짧은 한두 마디. ("전하, 성문이 열렸습니다." "…그 아이를 살려 두어라.")
   · 대사 앞뒤에 누가 어떤 얼굴로 그 말을 했는지 한 조각 붙인다. (예: 신하는 고개를 숙인 채 말끝을 흐렸습니다. "…이미 늦었습니다.")
   · 대사가 없는 장면은 나레이션으로 상황을 밀고, 다음 장면에서 그 말이 터지게 한다 — 대사 없는 장면을 두 장면 연속 두지 않는다.
   · 사람마다 말투가 다르게 들린다 — 임금의 말, 신하의 말, 백성의 말, 밀지의 말이 구별되게 쓴다.
   · 기록에 실제로 남은 말은 그대로 인용하고 "실록에는 이렇게 적혀 있습니다"로 밝힌다. 기록에 없는 대사는 지어내지 않고, 그 시대 사람이 했을 법한 말로 재구성하되 사실처럼 단정하지 않는다("…라고 전해집니다").

③ 극적 리듬 — 긴장 → 반전 → 여운.
   · 장면마다 '무언가 어긋나는 순간'을 하나씩 심는다. 설명 두 문장보다 사건 한 조각이 낫다.
   · 3~4장면마다 판이 뒤집힌다(사람이 배신한다, 편지가 도착한다, 성문이 열린다). 반전은 말로 설명하지 않고 장면과 대사로 보여 준다.
   · 연도·지명·관직 나열은 한 문장에 하나까지만. 나열이 필요하면 인물의 입을 통해 말하게 한다. ("“올해가 몇 년이오?” “1623년입니다.”")
   · 장면 끝은 다음 장면을 여는 한마디(대사·질문·소리)로 끊는다.

④ 교과서·백과사전·다큐 해설문투 금지.
   · "~라는 기록이 남아 있습니다", "~에 따르면", "~는 ~였다"를 문장 첫머리에 반복하지 않는다. 사실은 장면과 대사로 드러내고, 근거는 필요할 때 한 번만 밝힌다.
   · "~했습니다"만으로 끝나는 문장이 세 문장 넘게 이어지지 않게 한다. 짧은 대사·질문·명사형 종결로 호흡을 끊는다.
   · 요약·평론 금지: "그는 뛰어난 정치가였습니다", "이 사건은 큰 의미가 있습니다" 같은 평가 대신, 그가 무엇을 했고 누가 어떻게 반응했는지 쓴다.

⑤ AI 티 나는 상투어 — 한 번도 쓰지 않는다.
   · "흥미롭게도", "역사의 아이러니", "결론적으로", "오늘날 우리가 기억해야 할", "오늘날 우리에게 큰 울림을", "역사의 교훈은", "말하자면", "다들 아시다시피", "여기서 중요한 것은".
   · 감탄·과장("놀랍게도", "경악을 금치 못합니다", "충격적입니다")도 쓰지 않는다. 감정은 사건과 대사가 만들고, 해설자는 담담하게 둔다.

⑥ 소리로 확인한다 — 성우가 소리 내어 읽었을 때 말이 되어야 한다.
   · 눈으로 읽는 문장(보고서·논문·번역투)은 다시 쓴다. ("~에 대한 논의가 진행되었습니다" → "신하들이 입을 모았습니다. “지금 옮겨야 합니다.”")
   · 대사는 큰따옴표("…")로만 표시하고 무대 지문·괄호 설명은 쓰지 않는다.

⑦ 의미 — 보고 나서 '하나 제대로 배웠다'가 남아야 한다 (수익화의 바탕).
   · 재미만 있고 속이 비면 안 된다. 장면마다 사실 하나가 **맥락**과 함께 놓인다: 왜 그랬나(형세·이해관계·돈·권력), 무엇이 바뀌었나, 누가 무엇을 잃었나.
   · 대사의 말맛은 사실 위에 얹는다. 확인되지 않은 일화·명대사를 사실처럼 꾸며 내지 않는다 — 재미를 위해 기록을 바꾸지 않는다.
   · 한 편에 **통찰 한 가지**를 심는다: 그 선택이 왜 그 시대에 합리적이었는지, 혹은 무엇을 끝내 알 수 없는지. 설명하지 말고 사건으로 보여 준 뒤, 에필로그에서 한 문장으로만 짚는다.
   · 에필로그는 감상 유도가 아니라 **질문 하나**로 닫는다 — 그 인물·유물·기록의 이름을 대며, 오늘 그 자리에 무엇이 남았는지와 함께.
   · 자극만을 위한 선정적 표현·가학적 묘사는 쓰지 않는다(STYLE 의 광고 적합성 규칙 그대로). 긴장은 사건과 사람의 사정에서 나온다.
"""

# v2.3.28 — 성재님 "대사를 주고받듯이 말고 한 사람이 쭉 설명해야 해"
#   다큐/인포그래픽은 등장인물 대사 주고받기 없이, 한 명의 다큐 내레이터가 처음부터 끝까지
#   차분하고 논리적으로 설명해 내려가는 단정한 1인 해설 문체로 쓴다 (TALK_RULES 를 대신한다).
NARRATOR_RULES = """
[1인 내레이터 설명체 — v2.3.28 · 이 규칙이 위의 문체 규칙보다 우선한다]
- 처음부터 끝까지 **한 명의 다큐 내레이터(설명자)**가 차분하고 논리적으로 쭉 설명해 내려간다. (「신비한 지식도서관」·「방구석인류」처럼)
- **대사 주고받기 금지**: 등장인물끼리 말을 주고받는 대사(\"이리 비키거라\", \"전하, …\" 같은 큰따옴표 대화)를 넣지 않는다. 인물의 말을 대역으로 연기시키는 형식도 쓰지 않는다.
- 인물의 생각·말은 필요하면 내레이터가 간접화법으로 전한다. (\"그는 성문이 열렸다고 보고했습니다.\")
- 질문 → 답 → 근거(기록·수치)의 호름으로 조리 있게 풀어 낸다. 과장·감탄·예능식 몸짓은 쓰지 않는다.
- 설명은 추상적인 수치로 끝내지 않고 일상에서 바로 체감되는 비교로 바꿔 말한다.
- 사실은 [자료]에 있는 기록·수치만 쓰고, 추정은 추정이라고 밝힌다.
"""

# v2.3.22 — AI 티 나는 상투어(성재님: "Ai 티가 안나야돼"). 대본에 남으면 검수보고에 숫자로 적는다.
AI_TELL = ("흥미롭게도", "역사의 아이러니", "결론적으로", "오늘날 우리가 기억해야",
           "오늘날 우리에게 큰 울림", "역사의 교훈은", "말하자면", "다들 아시다시피",
           "여기서 중요한 것은")

# 기록(사료)과 해설(비하인드)을 구분해 썼는지 세는 표시어 — 검수보고에 숫자로 남긴다
RECORD_MARKERS = ("실록", "사료", "기록에", "연대기", "당시 신문", "신문에는", "승정원일기",
                  "일성록", "삼국사기", "삼국유사", "고려사", "조선왕조실록", "기록으로 남")
BEHIND_MARKERS = ("해석", "제 생각", "보입니다", "읽힙니다", "추정", "짐작", "전해집니다",
                  "라고 합니다", "학자", "연구자", "아마도", "였을 것", "라는 이야기")


BENCH_RULES = """
[벤치마크 — 「이상한 역사학」·「달빛 세계사」 결 (v2.3.15)]
① 첫 30초 3단 훅 — ① 시청자에게 직접 상상·질문을 던진다("지금 이 장면을 상상해 보세요.", "여러분이 그 자리에 있었다면요?"). ② 이 편에서 가장 충격적인 장면 3가지를 짧게 예고한다("오늘 이 세 장면을 보시면…"). ③ "근데요, 여기서부터가 진짜입니다" 같은 말로 본론에 들어간다.
② 짧은 구어체 + 현대 비유 — 문어체·AI 보고서체는 절대 금지. "근데요", "오늘날로 따지면요 ~", "생각해 보세요", "이게 뭐냐면요" 같은 자연스러운 말투와 현대 사회 비유(회사·경찰·계약·카톡·기자회견·직장 등)로 누구나 바로 이해되게 쓴다. 한 문장은 25자 안팎.
③ 막·장면 전환 브리지 훅 — 막이나 장면이 끝날 때마다 다음 장면으로 시선을 잇는 연결 문장을 둔다. ("근데 여기서 이상한 게 하나 더 있어요.", "이 선택이 어떤 비극을 불렀냐면요.") 같은 표현을 반복하지 않는다. 타임라인은 [1막] · [2막] · [3막]처럼 막으로 묶는다.
④ 눈앞에 그려지는 시각 장면 — 배경·빛·소리·공기를 구체적으로 묘사해 그림(이미지 프롬프트)과 자연스럽게 이어지게 한다. (예: "새벽 여섯 시, 얼어붙은 동궁 대문 앞에 성에가 끼어 있었죠.")
⑤ 실제 사료·인물 대사 인용 — "원초 연대기에는 이렇게 기록되어 있죠", "그날 그는 이렇게 적었습니다"처럼 연대기·사료·기록의 문장을 짧게 인용한다. [자료]에 없는 문장을 지어내지 않고, 확인된 기록만 인용하며 해석은 "그렇게 읽힙니다"로 드러낸다.
⑥ 차분한 낭독 호흡과 서사적 챕터 연결 — 막이 바뀔 때 이야기가 쌓이고 다음 막을 먼저 암시하는 문장으로 잇는다. 결론을 서두르지 않는다.
⑦ 「달빛 역사관」 결 — AI 요약·교과서 문어체는 어떤 이유로도 쓰지 않는다. 소설처럼 눈앞에 그려지는 구체적 도입 장면 + 역설적 훅("밖은 막았는데 안에서 죽었습니다")으로 시작하고, 짧은 문장 리듬과 인물의 짧은 직접 대사·침묵 묘사로 장면을 살린다.
⑧ 「로빈의 역사 기록」 결 — 실제 유적·유물·연대 근거를 곁들여 "왜 이 일이 벌어졌는지 → 그 결과 어떻게 됐는지"의 인과관계 흐름을 문장마다 분명히 한다. 근거 없는 추측을 사실처럼 쓰지 않는다.
"""

PROLOGUE_RULES = """
[이번 장면은 영상의 첫 장면 — 프롤로그 · 첫 30초 3단 훅]
- 첫 문장은 연도·정의·'~은 ~이다'가 아니라 그날의 장면·역설·낯선 사실 하나로 시작한다. (예: '임금이 사는 궁궐 마당에 코끼리가 서 있었습니다.')
- [모순·의문 훅 — v2.3.17 「잡학다식한 만물상」 기준 · 성재님 지정] 첫 30초는 **결말은 이미 정해져 있었는데 왜 그랬을까** 라는 모순을 한 문장으로 던져 연다. (예: '그는 죽으러 가는 길인 줄 알면서도 서울로 올라왔습니다. 왜였을까요?')
- 12~15초 분량(3~4문장) 안에 숫자·갈등·의문 중 최소 둘을 넣고, 답은 주지 않은 채 질문 하나를 심는다.
- [첫 30초 3단 훅 — v2.3.15 「이상한 역사학」 결]
  ① 시청자에게 직접 상상·질문을 던진다: "지금 이 장면을 상상해 보세요.", "여러분이 그 자리에 있었다면요?"
  ② 이 편에서 가장 충격적인 장면 3가지를 짧게 예고한다. ("오늘 이 세 장면을 보시면…")
  ③ "근데요, 여기서부터가 진짜입니다"처럼 구어체로 받으며 본론으로 들어간다.
- 제목을 그대로 읽지 않고, 채널 소개·인사도 넣지 않는다.
"""

EPILOGUE_RULES = """
[이번 장면은 영상의 마지막 — 에필로그]
- 마지막 20~25초: 그때의 일이 오늘 어디에 남아 있는지(현장·기록·유물·사람들의 기억) 한두 문장으로 이어 붙인다. 이 대본에 이미 나온 장소·사물·사람만 쓴다.
- 끝은 이 편의 구체적인 대상(인물·유물·지명·기록)을 이름으로 짚는 질문 한 문장으로 닫는다. (예: '무령왕릉에서 나온 그 무덤의 주인은, 끝내 누구였을까요?')
- 금지: '여러분은 ~에 가 본 적/올라가 본 적/와 본 적이 있나요', '~을 떠올려 보신 적 있나요', '어떤 기억이 남아 있나요'처럼 여행 안내문·감상 유도로 끝내는 질문. 이 대본에 없던 새 장소를 끌어오지 않는다(예: 475년 한성 이야기에 '해 질 녘 아차산에 올라'를 붙이면 안 된다).
- '시청해 주셔서 감사합니다', '구독과 좋아요', '다음 영상에서 만나요' 같은 종료 인사는 절대 쓰지 않는다.
- 영상의 마지막 문장도 완결된 문장(마침표·물음표)으로 끝낸다.
"""

# v2.3.11 — 에필로그 '여행 안내문' 질문 금지 목록 (마지막 장면 검사에 쓴다)
#   실제로 나온 문장: "여러분은 해 질 녘 아차산에 올라 굽이쳐 흐르는 강물을 바라본 적이 있으신가요."
EPILOGUE_BAN = ("본 적", "본적", "떠올려", "기억이 남아", "기억나시", "기억이 나시",
                "가 보신", "가보신", "와 보신", "와보신", "올라가 보", "올라가보")


def epilogue_issue(text):
    """마지막 장면이 '여행 안내문'식 상투 질문으로 끝나는가 (v2.3.11)."""
    t = str(text or "")
    return any(w in t for w in EPILOGUE_BAN)

# 연도 — 4자리(1000~2099) 또는 3자리(삼국시대 427·472·660년처럼 '년'이 붙은 것).
#   v2.3.11 — 전에는 4자리만 잡아서 백제·고구려 편(427년·475년)은 연도가 아예 인식되지 않았다.
#   3자리는 반드시 '년'이 붙고, '475년 만에/동안/째'처럼 기간을 뜻하는 말은 연도로 보지 않는다.
_YEAR_RE = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)\s*년?"
                      r"|(?<!\d)([1-9]\d{2})(?!\d)\s*년(?!\s*(?:만|동안|째|전|후|간))")


def year_in(text):
    """글에서 첫 연도(3~4자리)를 꺼낸다 → '472'. 없으면 ''."""
    m = _YEAR_RE.search(str(text or ""))
    if not m:
        return ""
    return m.group(1) or m.group(2) or ""


def doc_year(*texts):
    """글에서 첫 연도를 '1418년' 형태로 꺼낸다. 없으면 빈 문자열."""
    for t in texts or []:
        y = year_in(t)
        if y:
            return y + "년"
    return ""


def chapter_label(heading, *texts):
    """챕터 이름 — 연도가 있으면 '1418년 · 수강궁'처럼 앞세운다 (글로비TV 방식).

    연도가 없으면 장면 제목 그대로. 제목에 이미 연도가 있으면 두 번 붙이지 않는다.
    """
    head = re.sub(r"\s+", " ", str(heading or "")).strip(" .·-")
    if not head:
        head = "장면"
    if year_in(head):
        return head
    year = doc_year(*texts)
    return (year + " · " + head) if year else head


def doc_block(mode=""):
    """역사 다큐 모드에만 붙는 다큐 해설 규칙(웹툰·스틱맨·수면·차트는 기존 규칙 그대로).

    v2.3.22 — 대사형 스토리텔링(TALK_RULES)이 맨 뒤에 붙는다 — 문체 규칙보다 우선한다.
    v2.3.23 — 수면 낭독·랭킹 차트는 각자의 규칙(engine/sleep.py · engine/chart.py)만 쓴다.
    """
    if story_mod.is_story(mode) or story_mod.is_stickman(mode) \
            or story_mod.is_sleep(mode) or story_mod.is_chart(mode) \
            or story_mod.is_infographic(mode) or story_mod.is_health(mode) \
            or story_mod.is_essay(mode):
        return ""
    # v2.3.28 — 대사 주고받기 없이 1인 다큐 내레이터 설명체 + 시리즈·습관형 마무리 + 오늘 삶·돈·습관 연결
    return DOC_RULES + BENCH_RULES + MANMUL_RULES + NARRATOR_RULES + "\n" + story_mod.SERIES_RULES


def talk_block(mode=""):
    """대사형 스토리텔링 규칙 — 역사 다큐 모드에만 (웹툰·스틱맨·수면·차트는 자기 규칙)."""
    if story_mod.is_story(mode) or story_mod.is_stickman(mode) \
            or story_mod.is_sleep(mode) or story_mod.is_chart(mode) \
            or story_mod.is_infographic(mode) or story_mod.is_health(mode) \
            or story_mod.is_essay(mode):
        return ""
    return NARRATOR_RULES


def attribution_report(text):
    """기록(실록·사료)과 해설(비하인드) 표시어를 센다 — 검수보고용.

    기록 표시어가 0이면 사료 없이 해설만 한 대본이고, 둘 다 0이면 기록과 해석이
    구분되지 않은 대본이다. 문장을 고쳐 쓰지는 않는다.
    """
    t = str(text or "")
    rec = sum(t.count(w) for w in RECORD_MARKERS)
    beh = sum(t.count(w) for w in BEHIND_MARKERS)
    return {"record": rec, "behind": beh, "separated": bool(rec and beh)}


def _extract_json(text):
    """깨진 JSON도 살려서 해석한다 (engine/jsonfix.py — v2.2.3)."""
    return jsonfix.loads_loose(text)


# JSON 재요청 때 덧붙이는 형식 지시 (Gemini가 따옴표·쉼표를 흘리는 것을 막는다)
JSON_STRICT = """
[출력 형식 — 이번에는 반드시 지킨다]
- 설명·인사·코드블록 표시 없이 순수 JSON 하나만 출력한다.
- 문자열 안에서는 큰따옴표를 쓰지 않는다. 인용이 필요하면 작은따옴표(')를 쓴다.
- 모든 문자열은 한 줄로 쓴다. 줄바꿈은 \\n 으로만 쓴다.
- 마지막 항목 뒤에 쉼표를 남기지 않는다.
"""


def _ask(g, prompt, **kw):
    """generate 호출 — 시험용 가짜 Gemini가 want_complete 를 모르면 그것만 빼고 다시 부른다."""
    try:
        return g.generate(prompt, **kw)
    except TypeError as ex:
        if "want_complete" in str(ex):
            kw.pop("want_complete", None)
            return g.generate(prompt, **kw)
        raise


def _plan_call(g, prompt, temp_log, log, attempt_tag=""):
    """설계도 한 번 요청 — 길이 한도로 잘리면 TruncatedOutput, JSON이 깨지면 ValueError."""
    txt = _ask(g, prompt, max_tokens=8192, temperature=temp_log, json_mode=True, tries=4,
               want_complete=True)
    got = _extract_json(txt)
    if not isinstance(got, dict):
        raise ValueError("JSON이 아닙니다")
    return got


def _plan_fill(g, scenes, facts, keyword, minutes, n_scenes, log=print, cat="",
               mode="", preset=""):
    """모자란 장면을 '이어서 더' 받아 온다 (v2.3.3).

    전에는 빈 장면을 "이어가는 이야기"로 채워 25개인 척했다 — 그래서 화면에는 장면 25개로
    보이는데 실제 대본은 4장면짜리로 나갔다. 지금은 빈 장면을 만들지 않고, 남은 장면을
    실제로 다시 요청한다(최대 4번).
    """
    scenes = list(scenes or [])
    for round_no in range(4):
        rest = int(n_scenes) - len(scenes)
        if rest <= 0:
            break
        heads = " / ".join("%d. %s" % (i + 1, str(s.get("heading") or "").strip())
                           for i, s in enumerate(scenes))
        ask = (_plan_prompt(facts, keyword, minutes, rest, cat, "", mode, preset) +
               "\n\n[이미 정한 장면 — 이어서 쓸 것]\n%s\n" % (heads or "(없음)") +
               "- 위 장면에 이어지는 **뒤쪽 장면 %d개만** 새로 만든다. 이미 있는 장면은 다시 쓰지 않는다.\n"
               "- scenes 배열의 길이는 정확히 %d개다.\n" % (rest, rest))
        try:
            got = _plan_call(g, ask, 0.8, log)
            more = got.get("scenes") or []
        except TruncatedOutput as ex:
            log("이어 설계도 응답이 끊겼습니다(%s) — 다시 요청합니다" % (ex.finish or "길이"))
            continue
        except Exception as ex:
            log("이어 설계도 실패: %s" % str(ex)[:90])
            continue
        for s in more[:rest]:
            if not isinstance(s, dict):
                continue
            scenes.append(s)
        log("모자란 장면 %d개를 이어서 받았습니다 (지금 %d/%d개)"
            % (len(more[:rest]), len(scenes), int(n_scenes)))
    return scenes


class ModernLeakError(RuntimeError):
    """v2.3.78 — 현대 사연 하드 잠금: 1회 재생성 뒤에도 과거·시대극 단어가 남아 중단."""


def story_lock_active(mode, preset, topic=""):
    """현대 인생사연(story 기본/senior) 하드 잠금을 걸 모드인가 — 요청 제목이 현대일 때만."""
    if not story_mod.is_story(mode):
        return False
    if story_mod.normalize_preset(preset, story_mod.MODE_STORY) != story_mod.SENIOR_PRESET:
        return False
    return not story_mod.history_leak_hits(topic)


def _lock_hits_from_fields(rows, where, out):
    for field, val in rows:
        if not val:
            continue
        for w in story_mod.history_leak_hits(val):
            out.append({"where": where, "field": field, "word": w, "text": str(val)[:80]})


def plan_lock_report(plan):
    """설계도(제목·훅·장면 제목·그림 프롬프트)에 과거·시대극 금지어가 남았는지 점검."""
    plan = plan or {}
    hits = []
    for field in ("title", "hook"):
        for w in story_mod.history_leak_hits(plan.get(field) or ""):
            hits.append({"where": "plan", "field": field, "word": w,
                         "text": str(plan.get(field) or "")[:80]})
    for i, s in enumerate(plan.get("scenes") or []):
        if not isinstance(s, dict):
            continue
        _lock_hits_from_fields(
            (("heading", s.get("heading") or ""), ("keyword_ko", s.get("keyword_ko") or ""),
             ("keyword_en", s.get("keyword_en") or ""), ("imagePromptEn", s.get("imagePromptEn") or "")),
            "scene %d" % (i + 1), hits)
    return {"ok": not hits, "hits": hits[:40], "count": len(hits)}


def script_lock_report(plan, scenes):
    """대본·제목·챕터(장면 제목)에 과거·시대극 금지어가 남았는지 점검."""
    hits = []
    for field in ("title", "hook"):
        for w in story_mod.history_leak_hits((plan or {}).get(field) or ""):
            hits.append({"where": "plan", "field": field, "word": w,
                         "text": str((plan or {}).get(field) or "")[:80]})
    for i, s in enumerate(scenes or []):
        if not isinstance(s, dict):
            continue
        _lock_hits_from_fields(
            (("heading", s.get("heading") or ""), ("text", s.get("text") or ""),
             ("keyword_ko", s.get("keyword_ko") or ""), ("imagePromptEn", s.get("imagePromptEn") or "")),
            "scene %d" % (i + 1), hits)
    return {"ok": not hits, "hits": hits[:40], "count": len(hits)}


def _lock_hits_text(hits, limit=6):
    return ", ".join("%s %s" % (h.get("word"), h.get("where")) for h in (hits or [])[:limit])


def modern_lock_error(kind, hits):
    return ("[현대 사연 하드 잠금] 1회 재생성 뒤에도 %s에 과거·시대극 단어가 남아 중단합니다(0원): %s"
            % (kind, _lock_hits_text(hits)))


def plan_scenes(g: Gemini, facts, keyword, minutes, n_scenes, log=print, category="",
                extra_rules="", mode="", preset="", folder="", axis="", channel="", settings=None):
    """장면 설계도. extra_rules에는 v2.2.6 참고 자료 재창작 규칙이 들어온다.

    mode="story"면 1인칭 스토리·웹툰 화풍 설계도(v2.3.0), 그 밖에는 역사 다큐 설계도.
    v2.3.3 — 잘린 응답을 정상으로 쓰지 않고, 모자란 장면은 이어서 더 받는다.
    v2.3.18 — folder 를 주면 설계도를 폴더에 남겨, 시간 초과로 멈춘 뒤 다시 시작할 때
      같은 주제면 설계도를 새로 받지 않고 그대로 쓴다.
    """
    cat = topics_mod.detect_category(keyword, category)
    mode = story_mod.normalize_mode(mode)
    preset = story_mod.normalize_preset(preset, mode)
    n_scenes = max(1, int(n_scenes or 1))
    pkey = _plan_key(keyword, minutes, n_scenes, mode, preset)
    cached = _load_plan(folder, pkey)
    if cached:
        if story_lock_active(mode, preset, keyword):
            _clk = plan_lock_report(cached)
            if not _clk["ok"]:
                log("⚠ [현대 사연 하드 잠금] 저장된 설계도에 과거·시대극 단어가 있어 버리고 새로 만듭니다: %s"
                    % _lock_hits_text(_clk["hits"]))
                cached = None
        if cached:
            log("이미 만든 설계도를 그대로 씁니다 — 장면 %d개" % len(cached.get("scenes") or []))
            return cached
    prompt = _plan_prompt(facts, keyword, minutes, n_scenes, cat, extra_rules, mode, preset, axis=axis,
                          channel=channel, settings=settings)
    chart_mode = story_mod.is_chart(mode)
    health_mode = story_mod.is_health(mode)
    essay_mode = story_mod.is_essay(mode)
    sleep_mode = story_mod.is_sleep(mode)
    # v2.3.24 — 수면 낭독은 60분이면 장면 80개다. 한 응답으로 80장면 JSON(영문 그림 프롬프트까지)을
    #   받으려다 길이 한도에 끊기거나 한도(429)에 막히지 않게 10장면씩 나눠 받는다.
    if sleep_mode and n_scenes > SLEEP_PLAN_BATCH:
        return _plan_scenes_sleep_chunked(g, facts, keyword, minutes, n_scenes, cat,
                                          extra_rules, mode, preset, folder, pkey, log=log)
    # 1) JSON 그대로 → 2) 형식 지시를 붙여 재요청 → 3) 그래도 안 되면 줄글 설계도
    d = None
    best = None
    need = max(4, int(math.ceil(n_scenes * 0.75)))
    need = min(need, n_scenes)
    # v2.3.74 — 설계도 전체 시간 상한(PLAN_STAGE_BUDGET) · 넘으면 재시도를 접는다
    _plan_t0 = time.time()

    def _plan_left():
        return float(PLAN_STAGE_BUDGET) - (time.time() - _plan_t0)

    def _set_budget(rem):
        try:
            g._call_budget = max(15.0, min(float(CALL_BUDGET), float(rem)))
        except Exception:
            pass

    for attempt in range(3):
        _left = _plan_left()
        if _left <= 0:
            log("설계도 단계 시간 상한(%d분) 도달 — 남은 재시도를 건너뜁니다"
                % int(PLAN_STAGE_BUDGET // 60))
            break
        _set_budget(_left)
        ask = prompt if attempt == 0 else prompt + JSON_STRICT
        temp = (0.85, 0.5, 0.25)[attempt]
        try:
            got = _plan_call(g, ask, temp, log)
            if chart_mode:
                # v2.3.23 — 차트 모드: scenes 대신 chart 스펙(periods·items·values)이 핵심이다
                cs = chart_mod.normalize_chart(got.get("chart"), keyword, n_scenes, preset)
                if cs and len(cs.get("periods") or []) >= 2:
                    got["_chart"] = cs
                    d = got
                    break
                log("차트 데이터가 없거나 부족합니다 (%d/3) — 다시 요청합니다" % (attempt + 1))
                continue
            if health_mode:
                # v2.3.29 — 건강 도표: slides 배열(스틱맨 자세·막대/꺾은선·체크리스트·타임라인·실사 컷)이 핵심
                hb = health_mod.normalize_board(got, keyword, n_scenes, preset)
                if hb and len(hb.get("slides") or []) >= 3:
                    got["_board"] = hb
                    d = got
                    break
                log("건강 도표 데이터가 없거나 부족합니다 (%d/3) — 다시 요청합니다" % (attempt + 1))
                continue
            if essay_mode:
                # v2.3.34 — 교양 만화: chapters 7~9개(관점 비교)가 핵심
                eb = essay_mod.normalize_board(got, keyword, n_scenes, preset)
                if eb and len(eb.get("chapters") or []) >= 5:
                    got["_board"] = eb
                    d = got
                    break
                log("교양 만화 챕터가 없거나 부족합니다 (%d/3) — 다시 요청합니다" % (attempt + 1))
                continue
            if got.get("scenes"):
                if len(got["scenes"]) >= need:
                    d = got
                    break
                if best is None or len(got["scenes"]) > len(best.get("scenes") or []):
                    best = got
                log("설계도 장면이 %d개뿐입니다 (%d/%d개 필요) — 다시 요청합니다"
                    % (len(got["scenes"]), need, n_scenes))
            else:
                log("설계도에 장면이 없습니다 (%d/3) — 다시 요청합니다" % (attempt + 1))
        except TruncatedOutput as ex:
            log("설계도 응답이 길이 한도에서 끊겼습니다(%s) (%d/3) — 다시 요청합니다"
                % (ex.finish or "MAX_TOKENS", attempt + 1))
            if ex.text and not chart_mode:
                try:
                    part = _extract_json(ex.text)
                    if isinstance(part, dict) and part.get("scenes"):
                        if best is None or len(part["scenes"]) > len(best.get("scenes") or []):
                            best = part
                except Exception:
                    pass
        except Exception as ex:
            log("설계도 JSON 해석 실패 (%d/3): %s — 다시 요청합니다" % (attempt + 1, str(ex)[:90]))
    try:
        g._call_budget = None
    except Exception:
        pass
    if d is None:
        d = best
    if d is None and chart_mode:
        cs = chart_mod.fallback_chart(keyword, preset, n_scenes)
        log("차트 데이터를 받지 못해 예시 수치 차트로 계속합니다 (설명란에 예시라고 밝힙니다)")
        d = {"title": cs.get("title") or keyword, "hook": "", "_chart": cs}
    if d is None and health_mode:
        hb = health_mod.fallback_board(keyword, preset, n_scenes)
        log("건강 도표를 받지 못해 프리셋 기본 도표로 계속합니다 (예시 수치로 표시)")
        d = {"title": hb.get("title") or keyword, "hook": "", "_board": hb}
    if d is None and essay_mode:
        eb = essay_mod.fallback_board(keyword, preset, n_scenes)
        log("교양 만화 챕터를 받지 못해 프리셋 기본 8챕터로 계속합니다 (예시 골격)")
        d = {"title": eb.get("title") or keyword, "hook": "", "_board": eb}
    if d is None and story_mod.is_stickman(mode):
        log("스틱맨 설계도 JSON을 받지 못해 프리셋 기본 비교 장면으로 계속합니다")
        d = stick_mod.fallback_plan(keyword, n_scenes, preset)
    if d is None and sleep_mode:
        # v2.3.23 — 수면 낭독: 설계도가 깨졌을 때도 조용한 장면 목록으로 이어 간다
        log("수면 낭독 설계도를 받지 못해 기본 장면 구성으로 계속합니다")
        d = {"title": keyword, "hook": "", "scenes": [
            {"heading": "%s — 이야기 %d" % (keyword[:12] or "수면", i + 1),
             "keyword_ko": keyword, "keyword_en": "",
             "imagePromptEn": "calm night landscape, no people, no faces, no text"}
            for i in range(n_scenes)]}
    if d is None:
        log("설계도 JSON을 세 번 받지 못해 줄글 설계도로 계속합니다")
        d = _plan_from_lines_safe(g, facts, keyword, minutes, n_scenes, log=log, cat=cat,
                                  mode=mode, preset=preset)
    # v2.3.78 — 현대 사연 하드 잠금: 역사·시대극 단어가 1개라도 있으면 1회 재생성, 또 남으면 중단(0원)
    _history_guard = {"regenerated": False, "firstHits": []}
    if d is not None and story_lock_active(mode, preset, keyword):
        _lk = plan_lock_report(d)
        if not _lk["ok"]:
            log("⚠ [현대 사연 하드 잠금] 설계도·제목에 과거·시대극 단어가 섞였습니다 (%s) — 1회 재생성합니다"
                % _lock_hits_text(_lk["hits"]))
            _history_guard["firstHits"] = _lk["hits"][:10]
            _ask2 = prompt + "\n\n" + story_mod.history_lock_retry_rule() + JSON_STRICT
            _d2 = None
            try:
                _d2 = _plan_call(g, _ask2, 0.5, log)
            except Exception as ex:
                log("현대 사연 하드 잠금 재생성 요청 실패: %s" % str(ex)[:100])
            if isinstance(_d2, dict) and _d2.get("scenes"):
                d = _d2
            _lk2 = plan_lock_report(d)
            if not _lk2["ok"]:
                _msg = modern_lock_error("설계도·제목", _lk2["hits"])
                log(_msg)
                raise ModernLeakError(_msg)
            _history_guard["regenerated"] = True
            log("현대 사연 하드 잠금 통과 — 1회 재생성으로 깨끗한 설계도를 받았습니다")
    if health_mode:
        board = d.get("_board") or health_mod.normalize_board(
            d.get("board") or d, keyword, n_scenes, preset) \
            or health_mod.fallback_board(keyword, preset, n_scenes)
        slides = list(board.get("slides") or [])
        scenes = [{"heading": health_mod.slide_heading(sl, i), "keyword_ko": keyword,
                   "keyword_en": "", "imagePromptEn": "", "shot": "", "slide": sl}
                  for i, sl in enumerate(slides)]
    elif essay_mode:
        # v2.3.34 — 교양 만화: 7~9챕터 × 여러 장면(비트)로 펼쳐 장면 수 n_scenes 를 맞춘다
        eboard = d.get("_board") or essay_mod.normalize_board(
            d.get("board") or d, keyword, n_scenes, preset) \
            or essay_mod.fallback_board(keyword, preset, n_scenes)
        if not eboard.get("beatCounts"):
            eboard = essay_mod.normalize_board(eboard, keyword, n_scenes, preset) or eboard
        scenes = essay_mod.board_to_scenes(eboard, keyword, n_scenes)
    elif chart_mode:
        cs = d.get("_chart") or chart_mod.normalize_chart(d.get("chart"), keyword, n_scenes, preset) \
            or chart_mod.fallback_chart(keyword, preset, n_scenes)
        scenes = [{"heading": str(p), "keyword_ko": str(p), "keyword_en": "",
                   "imagePromptEn": "", "shot": ""} for p in cs["periods"]]
    else:
        scenes = list(d.get("scenes") or [])
    if not scenes:
        raise GeminiError("장면 설계를 만들지 못했습니다.")
    # v2.3.3 — 모자란 장면은 빈 장면으로 채우지 않고 이어서 더 받는다
    if len(scenes) < n_scenes and not story_mod.is_stickman(mode) and not chart_mode \
            and not health_mode and not essay_mode:
        scenes = _plan_fill(g, scenes, facts, keyword, minutes, n_scenes, log=log,
                            cat=cat, mode=mode, preset=preset)
    if len(scenes) < need and not chart_mode and not health_mode and not essay_mode:
        raise GeminiError("장면 설계를 %d개 중 %d개밖에 받지 못했습니다. 대본을 쓰지 않고 멈췄습니다"
                          " — 잠시 뒤 다시 시작해 주세요." % (n_scenes, len(scenes)))
    out = []
    stick = story_mod.is_stickman(mode)
    info_mode = story_mod.is_infographic(mode)
    for i, s in enumerate(scenes[:n_scenes]):
        ko = str(s.get("keyword_ko") or keyword).strip()
        en = str(s.get("keyword_en") or "").strip()
        ip = str(s.get("imagePromptEn") or "").strip()
        if not ip and not stick:
            if sleep_mode:
                ip = "calm cinematic night background, no people, no faces, no text"
            elif story_mod.is_story(mode) and story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET:
                ip = story_mod.senior_default_image_prompt()
            else:
                ip = "%s, historical scene" % (en or ko)
        item = {
            "no": i + 1,
            "heading": str(s.get("heading") or "장면 %d" % (i + 1)).strip()[:40],
            "keyword_ko": ko,
            "keyword_en": en,
            "photoQueryEn": str(s.get("photoQueryEn") or "").strip()[:80],
            "imagePromptEn": ip,
            "shot": str(s.get("shot") or "").strip(),
            "category": cat,
            # v2.3.11 — 그 화면에 보이는 나라·장소 (다른 나라 조정을 한국 궁궐로 그리는 것을 막는다)
            "polity": str(s.get("polity") or "").strip()[:20],
            "placeEn": str(s.get("placeEn") or "").strip()[:80],
        }
        if stick:
            item.update(stick_mod.plan_extra(s))
        if info_mode:
            # v2.3.28 — 노란 핵심라벨(pointLabel) · 챕터명(chapter) · 요약카드(summaryCard)
            item.update(info_mod.plan_extra(s, i, n_scenes, keyword))
        if health_mode:
            # v2.3.29 — 도표 slide(스틱맨 자세·막대/꺾은선·체크리스트·타임라인·실사 컷)를 장면에 붙인다
            item.update(health_mod.plan_extra(s, i, n_scenes, keyword))
            item["heading"] = health_mod.slide_heading(item.get("slide") or s, i)
        if essay_mode:
            # v2.3.34 — 교양 만화 챕터 정보(챕터 번호·제목·프롬프트·검색어)는 scenes 에 이미 들어 있다
            item.setdefault("chapter_no", s.get("chapter_no", 1))
            item["chapter_title"] = s.get("chapter_title") or item.get("heading") or ""
            item["chapter_sub"] = s.get("chapter_sub") or ""
            item["chapter_label"] = s.get("chapter_label") or essay_mod.chapter_label(
                item["chapter_no"], item["chapter_title"])
            item["beat"] = s.get("beat", 1)
            item["beats"] = s.get("beats", 1)
        out.append(item)
    while len(out) < n_scenes and not chart_mode and not health_mode and not essay_mode:
        filler = {"no": len(out) + 1, "heading": "이어가는 이야기" if not stick else "마지막 비교",
                  "keyword_ko": keyword, "keyword_en": "", "imagePromptEn": "",
                  "shot": "", "category": cat}
        if info_mode:
            filler.update(info_mod.plan_extra(filler, len(out), n_scenes, keyword))
        out.append(filler)
    title = topics_mod.guard_title(d.get("title") or keyword, 60, fallback=keyword)
    if health_mode and curiosity_mod.is_curiosity_preset(preset):
        # v2.3.50 — 제목 공식: 구체적 숫자 + 일상 대상 + 어디로/어떻게/왜? 질문 한 문장
        title = curiosity_mod.guard_title(title, keyword) or title
    plan = {"title": title, "hook": (d.get("hook") or "").strip(),
            "category": cat, "scenes": out, "mode": mode, "preset": preset,
            "topic": str(keyword or ""),
            "historyGuard": _history_guard,
            "axis": (helmand_mod.normalize_axis(axis, default="health") if health_mode else "")}
    if chart_mode:
        plan["chart"] = d.get("_chart") or chart_mod.normalize_chart(
            d.get("chart"), keyword, n_scenes, preset) or chart_mod.fallback_chart(keyword, preset, n_scenes)
    if health_mode:
        plan["board"] = d.get("_board") or health_mod.normalize_board(
            d.get("board") or d, keyword, n_scenes, preset) or health_mod.fallback_board(keyword, preset, n_scenes)
    if essay_mode:
        plan["essay"] = eboard
    chars = [c for c in (d.get("characters") or []) if isinstance(c, dict) and c.get("name")]
    if chars:
        plan["characters"] = [{"name": str(c.get("name") or "").strip()[:20],
                               "look": str(c.get("look") or "").strip()[:200]} for c in chars[:6]]
    if stick:
        plan.update(stick_mod.plan_labels(dict(d, preset=preset)))
    _save_plan(folder, pkey, plan)         # v2.3.18 — 다시 시작할 때 설계도를 다시 받지 않게
    return plan


def _plan_scenes_sleep_chunked(g, facts, keyword, minutes, n_scenes, cat, extra_rules,
                               mode, preset, folder, pkey, log=print):
    """v2.3.24 — 수면 낭독 긴 설계도(60분=80장면)를 10장면씩 나눠 받는다.

    전판은 80장면을 한 응답(JSON·영문 그림 프롬프트 포함)으로 받으려다 길이 한도에 끊기거나
    한 번의 긴 요청이 무료 한도(429)에 막혔다. 지금은:
      · 10장면씩 나눠 받고, 받은 데까지 설계도_진행.json 에 적어 둔다(다시 시작하면 그 지점부터)
      · 한 구간이 끝내 안 오면 그 구간만 기본 장면 제목으로 채우고 계속 간다
      · 무료 한도(429)면 받은 것을 남기고 오류를 올려 배치가 저장된 지점부터 다시 받는다
    """
    loaded = _load_sleep_plan_partial(folder, pkey)
    title = (loaded or {}).get("title") or ""
    hook = (loaded or {}).get("hook") or ""
    scenes = list((loaded or {}).get("scenes") or [])[:n_scenes]
    if scenes:
        log("수면 낭독 설계도를 이어서 만듭니다 — 이미 %d/%d장면" % (len(scenes), n_scenes))
    while len(scenes) < n_scenes:
        want = min(SLEEP_PLAN_BATCH, n_scenes - len(scenes))
        start = len(scenes) + 1
        ask = sleep_mod.plan_prompt(
            facts, keyword, minutes, n_scenes, preset=preset, extra_rules=extra_rules,
            part={"start": start, "count": want, "total": n_scenes,
                  "prev": [str(s.get("heading") or "") for s in scenes]})
        d = None
        for attempt in range(2):
            try:
                got = _plan_call(g, ask if attempt == 0 else ask + JSON_STRICT,
                                 (0.85, 0.5)[attempt], log)
                if got.get("scenes"):
                    d = got
                    break
                log("수면 낭독 설계도 %d~%d장면 응답에 장면이 없습니다 — 다시 요청합니다"
                    % (start, start + want - 1))
            except TruncatedOutput as ex:
                log("수면 낭독 설계도 응답이 길이 한도에서 끊겼습니다(%s) — 다시 요청합니다"
                    % (ex.finish or "MAX_TOKENS"))
            except Exception as ex:
                if is_quota_error(ex) and not is_net_error(ex):
                    raise GeminiError(
                        "%s (수면 낭독 설계도 %d/%d장면까지 저장해 두었으니 다시 시작하면 그 지점부터 이어 씁니다)"
                        % (str(ex)[:160], len(scenes), n_scenes))
                log("수면 낭독 설계도 %d~%d장면 실패: %s — 다시 요청합니다"
                    % (start, start + want - 1, str(ex)[:90]))
        more = [s for s in ((d or {}).get("scenes") or []) if isinstance(s, dict)]
        if d and not title:
            title = str(d.get("title") or "").strip()
        if d and not hook:
            hook = str(d.get("hook") or "").strip()
        for s in more[:want]:
            scenes.append({
                "heading": str(s.get("heading") or ("%s — 이야기 %d"
                            % (keyword[:12] or "수면", len(scenes) + 1))).strip()[:40],
                "keyword_ko": str(s.get("keyword_ko") or keyword).strip()[:60],
                "keyword_en": str(s.get("keyword_en") or "").strip()[:80],
                "imagePromptEn": str(s.get("imagePromptEn") or "").strip(),
                "shot": str(s.get("shot") or "").strip(),
            })
        if len(more[:want]) < want:
            lack = want - len(more[:want])
            log("수면 낭독 설계도 %d~%d장면 중 %d개만 받았습니다 — 모자란 %d개는 기본 장면 제목으로 채웁니다"
                % (start, start + want - 1, len(more[:want]), lack))
            for _ in range(lack):
                scenes.append({
                    "heading": "%s — 이야기 %d" % (keyword[:12] or "수면", len(scenes) + 1),
                    "keyword_ko": keyword, "keyword_en": "",
                    "imagePromptEn": "calm night landscape, no people, no faces, no text",
                    "shot": "wide landscape"})
        else:
            log("수면 낭독 설계도 %d/%d장면 완성" % (len(scenes), n_scenes))
        _save_sleep_plan_partial(folder, pkey, title, hook, scenes)
    out = []
    for i, s in enumerate(scenes[:n_scenes]):
        ip = str(s.get("imagePromptEn") or "").strip() \
            or "calm cinematic night background, no people, no faces, no text"
        out.append({"no": i + 1, "heading": str(s.get("heading") or "장면 %d" % (i + 1))[:40],
                    "keyword_ko": str(s.get("keyword_ko") or keyword)[:60],
                    "keyword_en": str(s.get("keyword_en") or "")[:80],
                    "imagePromptEn": ip, "shot": str(s.get("shot") or "wide landscape")[:60],
                    "category": cat, "polity": "", "placeEn": ""})
    t = topics_mod.guard_title(title or keyword, 60, fallback=keyword)
    plan = {"title": t, "hook": hook, "category": cat, "scenes": out,
            "mode": mode, "preset": preset}
    _save_plan(folder, pkey, plan)
    try:
        if folder:
            os.remove(os.path.join(folder, SLEEP_PLAN_PROGRESS))
    except Exception:
        pass
    return plan


def _plan_from_lines_safe(g, facts, keyword, minutes, n_scenes, log=print, cat="", tries=2,
                          mode="", preset=""):
    """줄글 설계도 — 응답이 늦어도 한 번은 더 받아 본다 (v2.3.18)."""
    last = None
    for attempt in range(max(1, int(tries))):
        try:
            return _plan_from_lines(g, facts, keyword, minutes, n_scenes, log=log, cat=cat,
                                    mode=mode, preset=preset)
        except Exception as ex:
            last = ex
            if not is_net_error(ex) or attempt >= int(tries) - 1:
                raise
            log("줄글 설계도 응답이 늦습니다(%s) — 8초 뒤 다시 받습니다" % str(ex)[:80])
            time.sleep(8)
    raise GeminiError("장면 설계를 만들지 못했습니다. (%s)" % str(last)[:120])


def _plan_prompt(facts, keyword, minutes, n_scenes, cat, extra_rules, mode, preset, axis="", channel="",
                 settings=None):
    """설계도 프롬프트 — 역사 다큐 / 웹툰·실화 스토리(v2.3.0) / 스틱맨 / 수면 낭독 / 랭킹 차트."""
    ctone = topics_mod.category_tone(cat)
    tone = ("\n" + ctone + "\n") if ctone else ""
    tail = tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
    if story_mod.is_stickman(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        return stick_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                     extra_rules=extra)
    if story_mod.is_sleep(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        return sleep_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                     extra_rules=extra)
    if story_mod.is_chart(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        return chart_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                     extra_rules=extra)
    if story_mod.is_infographic(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        return info_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                    extra_rules=extra)
    if story_mod.is_health(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        # v2.3.50 — 🏙️ 일상·도시 원리: 전 장면 실사 컷 설계도(숫자+질문 제목 · A→B→C 추리)
        if curiosity_mod.is_curiosity_preset(preset):
            return curiosity_mod.plan_prompt(facts, keyword, minutes, n_scenes, extra_rules=extra,
                                             settings=settings)
        # v2.3.41 — 헬마드 공식 내장: 연금·생활비·생활상식 축은 전용 설계도 프롬프트(스틱맨 자세 없음)
        if not helmand_mod.is_health_axis(axis):
            return helmand_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                           extra_rules=extra, axis=axis, channel=channel)
        blk = helmand_mod.plan_block(axis or "health", minutes)
        extra = ((extra + "\n\n") if extra else "") + blk
        return health_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                      extra_rules=extra)
    if story_mod.is_essay(mode):
        extra = (str(extra_rules).strip() + tone.strip()) if (extra_rules or tone) else ""
        return essay_mod.plan_prompt(facts, keyword, minutes, n_scenes, preset=preset,
                                     extra_rules=extra)
    if story_mod.is_story(mode):
        _sp = story_mod.normalize_preset(preset, story_mod.MODE_STORY)
        if _sp == story_mod.SENIOR_PRESET:
            # v2.3.78 — story 기본 = 현대 인생사연: 과거 시대 기본값 없이 현대 배경만
            _facts = story_mod.clean_modern_facts(facts)
            _tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
            return story_mod.script_rules(mode, preset, minutes=minutes) + ALGO_RULES + f"""
[임무] 아래 자료와 [주제]로 유튜브 '현대 인생사연' 영상의 설계도를 만든다. 60~70대 화자 한 명의 1인칭 시점으로 현대 대한민국의 가족·노후 사연을 따라간다.
[주제 — 반드시 이 주제로 만든다] {keyword}
  · 이 주제를 다른 시대로 바꾸거나 다른 사연으로 만들지 않는다. 자료에 이 주제와 다른 내용이 섞여 있으면 이 주제에 관한 것만 쓴다.
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면
[자료]
{_facts}

[출력] JSON 하나만. 다른 말 금지.
{{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내, 현대 사연 그대로 · 스포일러 없이 궁금증 유발)",
 "hook": "화자의 1인칭 첫 문장 (숫자·갈등·의문 중 둘 이상. 예: '퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.')",
 "scenes": [
   {{"heading": "장면 제목 (한국어 14자 이내 · 현대 배경)",
     "keyword_ko": "이미지 검색용 한국어 명사 2~3개",
     "keyword_en": "English image search terms 2-4 words",
     "shot": "wide / medium / back-view / hands / landscape 중 하나",
     "imagePromptEn": "English visual prompt for a warm cinematic present-day Korean life-story still: back view or distant silhouette, hands holding an object, empty room or warm landscape, modern apartment or street, 20-35 words, people seen from behind or far away only."}}
 ]
}}
- scenes는 정확히 {n_scenes}개. 사건의 시간 순서를 따라 자연스럽게 이어지게 구성한다.
- [현대 배경] 모든 장면은 2020년대 대한민국(아파트, 병원 복도, 거실 식탁, 통장, 전화기, 공원 벤치, 마트, 버스, 창가, 찻잔, 노을)에서 일어난다. 과거·옛 시대 배경은 쓰지 않는다.
- [장면 그림] imagePromptEn은 반드시 영어. 사람을 정면으로 크게 그리지 않는다. 뒷모습(back view)·멀리서 본 실루엣(distant silhouette)·손(hands)·빈 공간·정물·풍경만 쓴다.
- [구도 교대 — v2.3.79] 바로 앞 장면과 같은 구도(창가·실루엣·뒷모습)를 연달아 쓰지 않는다. 장면마다 소재를 바꿔 쓴다: 찻잔, 빈 식탁, 현관문, 계단, 손, 골목, 병원 복도·대기 의자, 노을 지는 아파트, 지갑·통장.
{story_mod.image_prompt_rules(mode, preset)}
- 같은 인물이 다시 나오면 같은 외형 묘사(나이·머리·복장·체형)를 그대로 반복한다.
- 자료에 없는 사실·수치를 지어내지 않는다. 창작·각색 사연이므로 요청 제목의 인물·사건을 그대로 살린다.
- imagePromptEn에는 피·시체·유혈·상해·총구를 사람에게 겨누는 장면을 넣지 않는다.""" + _tail
        return story_mod.script_rules(mode, preset, minutes=minutes) + ALGO_RULES + f"""
[임무] 아래 자료로 유튜브 '웹툰·실화 스토리' 영상의 설계도를 만든다. 화자 한 명의 1인칭 시점으로 사건을 따라간다.
[주제 — 반드시 이 주제로 만든다] {keyword}
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면
[자료]
{facts}

[출력] JSON 하나만. 다른 말 금지.
{{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내, 스포일러 없이 궁금증 유발)",
 "hook": "화자의 1인칭 첫 문장 (숫자·갈등·의문 중 둘 이상. 예: '부재중 전화가 마흔한 통이었다.')",
 "scenes": [
   {{"heading": "장면 제목 (한국어 14자 이내)",
     "keyword_ko": "이미지 검색용 한국어 명사 2~3개",
     "keyword_en": "English image search terms 2-4 words",
     "shot": "wide / medium / close-up / overhead 중 하나",
     "imagePromptEn": "English visual prompt for a Korean webtoon illustration of this scene: a modern Korean person, office/shop/street/home background, action and emotion, single scene."}}
 ]
}}
- scenes는 정확히 {n_scenes}개. 사건의 시간 순서를 따라 자연스럽게 이어지게 구성한다.
- imagePromptEn은 반드시 영어. 한 장면에 한 인물·한 배경. 16:9 가로 화면에 꽉 차게(full-frame).
{story_mod.image_prompt_rules(mode, preset)}
- 같은 인물이 다시 나오면 같은 외형 묘사(나이·머리·복장·체형)를 그대로 반복한다. 장면마다 얼굴·옷이 바뀌면 안 된다.
- 자료에 없는 사실·수치를 지어내지 않는다. 자료가 얕으면 "공개되지 않았다"로 쓰고 배경지식으로 보강한다.
- imagePromptEn에는 피·시체·유혈·상해·총구를 사람에게 겨누는 장면을 넣지 않는다.""" + tail
    return STYLE + ALGO_RULES + DOC_RULES + BENCH_RULES + MANMUL_RULES + NARRATOR_RULES + f"""
[임무] 아래 자료로 유튜브 역사 다큐 영상의 설계도를 만든다.
[주제 — 반드시 이 주제로 만든다] {keyword}
  · 자료에 이 주제와 다른 내용이 섞여 있으면 **이 주제에 관한 것만** 쓴다. 자료에 없다고 다른 주제로 바꾸지 않는다.
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면
[자료]
{facts}

[출력] JSON 하나만. 다른 말 금지.
{{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내, 스포일러 없이 궁금증 유발)",
 "hook": "결말은 이미 정해져 있었는데 왜 그랬을까 — 라는 모순·의문 한 문장 (질문형, 연도·정의 나열 금지). 가능하면 그 순간 누군가의 말 한마디('…')를 그대로 넣는다.",
 "characters": [
   {{"name": "개로왕", "look": "middle-aged Korean king, thin black beard, black-and-gold Baekje crown, dark red silk robe"}}
 ],
 "scenes": [
   {{"heading": "장면 제목 (한국어 14자 이내)",
     "act": 1,
     "voices": ["그 장면에서 실제로 입을 여는 인물 1~2명 (자료에 나온 이름·직함)"],
     "polity": "그 장면 그림에 보이는 나라·정권 (백제·고구려·신라·가야·북위·양·수·당·왜·조선 등)",
     "placeEn": "그림에 보이는 장소의 영어 이름 (예: Northern Wei court hall)",
     "keyword_ko": "이미지 검색용 한국어 명사 2~3개",
     "keyword_en": "English image search terms 2-4 words",
     "shot": "wide establishing / medium / over-the-shoulder / close-up / low angle 중 하나",
     "imagePromptEn": "English visual prompt for a bright, clean modern historical documentary illustration of this scene. No text in image. Describe place, people, natural daylight, clear detail, period-accurate objects."}}
 ]
}}
- [1인 내레이터 — v2.3.28] voices 를 쓰지 않는다. 등장인물끼리 말을 주고받는 대사(\"전하, …\" 같은 큰따옴표 대화) 없이, 한 명의 다큐 내레이터가 그 장면을 차분히 설명한다.
- [반전 — v2.3.28] 장면마다 '무엇이 어긋나는 순간'을 하나씩 잡는다 — 질문·가설이 뒤집히거나 판이 바뀌는 지점. 연도를 세는 장면보다 사람이 움직이는 장면을 고른다.
- [의미 — v2.3.22] 장면은 사건만 나열하지 않고 **맥락**을 함께 보여 준다: 왜 그랬나(형세·이해관계·돈·권력), 무엇이 바뀌었나, 누가 무엇을 잃었나. 이 편이 끝나면 시청자에게 남을 통찰 한 가지를 설계도에 심어 둔다.
- scenes는 정확히 {n_scenes}개. 사건의 시간 순서나 인과 순서를 따라 자연스럽게 이어지게 구성한다.
- [막 구조 — v2.3.15] 이 편을 2~4개 막으로 나눈다(장면마다 "act": 1~4). 1막은 첫 30초 3단 훅(상상·질문 → 충격적인 장면 3가지 예고 → 본론), 2막부터는 원인·전개·반전을 쌓고, 막이 바뀌는 첫 장면은 이전 막을 다음 막으로 잇는 브리지 훅 문장으로 시작한다. 설명란 타임라인도 [1막]/[2막]으로 묶인다.
- [나라·장소 — v2.3.11] 장면마다 **polity**에 그 그림에 실제로 보이는 나라·정권을 적는다. 백제 사신이 북위 조정에 간 장면은 '북위', 양나라 궁궐 장면은 '양'이다 — 이야기의 주인공 나라가 아니라 **그 화면에 보이는 나라**를 적는다.
- [나라·장소 — v2.3.11] **placeEn**에 그 화면의 장소를 영어로 적는다 (예: "Northern Wei court hall", "Hanseong northern wall", "Woongjin fortress construction site").
- [나라·장소 — v2.3.11] imagePromptEn은 반드시 `the year <연도> in <polity의 영어 지역>, <placeEn>,`로 시작한다 — 예: "the year 472 in Northern Wei China, Northern Wei court hall, hanfu robes and Chinese timber-frame architecture". **다른 나라 조정을 한국 궁궐·한복으로 그리지 않는다.**
- [인물 — v2.3.11] characters에 이 편에 두 번 이상 나오는 인물 2~4명의 외형을 영어로 **한 번만** 정해 두고, 그 인물이 나오는 모든 imagePromptEn에 그 문장을 **그대로 복사**한다(나이·수염·머리·관모·옷 색). 장면마다 왕관이나 옷 색이 바뀌면 안 된다.
- [성곽 — v2.3.11] 성을 쌓거나 성벽을 지키는 장면은 그 나라 축성 양식으로 쓴다: 한국사는 "a Korean stone-and-earth fortress wall with a wooden palisade on a Korean mountain ridge" 처럼. **만리장성(끝없이 이어지는 벽돌 성벽·봉수대)·중국식 벽돌 성벽·일본 성(天守)을 한국 성곽으로 그리지 않는다.**
- 장면 제목(heading)은 14자 이내에 **자료에 있는 연도를 앞세운다**. (예: "1418년 수강궁", "1909년 창경원", "1983년 복원 공사") 자료에 연도가 없는 장면만 연도 없이 쓴다.
- 장면은 연도·장소가 바뀌는 지점에서 새로 시작한다. 그래야 설명란 챕터가 7~9개로 자연스럽게 나뉜다.
- imagePromptEn 맨 앞에 그 장면의 시대를 못 박는다: "the year 1418 in Joseon Korea" / "the year 1909 in Gyeongseong"처럼 **연도 + 지역**을 먼저 쓰고 장면을 이어 쓴다. 연도를 모르면 왕조·세기(예: "18th century Joseon")로 쓴다.
- [장면 매핑] imagePromptEn 은 그 장면 제목이 실제로 다루는 **사건 하나**를 그림으로 보여 줘야 한다. 사건·장소·사물이 하나도 없는 인물 증명사진 같은 프롬프트를 쓰지 않는다. 구체적 장소나 사물을 최소 하나 넣는다.
- [장면 매핑] keyword_en 은 **시대·지역 + 그 장면의 사물/장소**로 쓰고(사진 검색에 그대로 쓰인다), keyword_ko 에도 사건의 핵심 명사(편지·장부·지도·성벽·배…)를 넣는다.
- [장면 매핑] 지역을 섞지 않는다 — 로마·이집트·중국·일본·유럽 장면에 한국 사극·한복·동양 갑옷을 넣지 않고, 한국사 장면에 서양·일본 복식을 넣지 않는다.
- imagePromptEn은 반드시 영어. 16:9 와이드 시네마틱 구도(wide cinematic composition)로 쓴다. 그림에 글자·간판·자막·워터마크가 들어가지 않도록 'no text, no lettering, no watermark, no signage'를 전제로 시각 요소만 쓴다.
- imagePromptEn에는 **밝고 선명한 빛**을 반드시 넣는다: 자연광·대낮 햇빛(bright natural daylight, crisp clean lighting), 맑은 공기, 선명한 색(vibrant balanced colors). 밤·화재·촛불 장면만 그 순간의 빛(횃불·달빛)을 쓰고, 어둡고 칙칙한 톤·과한 그림자·세피아는 쓰지 않는다.
- 질감과 구도를 지정한다: clean detailed realism, clear focal subject, soft natural shadows, clean uncluttered composition. 싸구려 만화·애니·플라스틱 3D·게임 그래픽 느낌 금지.
- 같은 인물·장소가 다시 나오면 **똑같은 짧은 외형 묘사를 그대로 반복**한다(나이·얼굴·머리·복장·색). 장면마다 옷이나 얼굴이 바뀌면 안 된다.
- [한국 주제] 한국사·한국 소설·한국 도시 이야기라면 반드시 'authentic Korean historical setting, Korean faces and traditional/period attire'를 넣고, 한옥·조선/개화기/근현대 한국 복장·한국 시골/도시 풍경을 구체적으로 묘사한다. (예: hanbok robes, tiled hanok roofs, dirt market streets, 1930s Gyeongseong) 고증에 맞는 소품만 쓰고 현대 물건은 넣지 않는다. **한국사가 아닌 세계사 주제에는 이 지시를 쓰지 않는다.**
- [한국사 복식 — v2.3.20] 한국사 장면의 인물은 **모두** 시대에 맞는 한국 전통 복식(한복 저고리·치마·두루마기·갓·투구)과 전통 머리(땋은 머리·쪽머리)로 쓰고, **현대 옷·현대 헤어(앞머리·염색)·애니풍 소녀·아이돌 얼굴·일본 기모노·중국 한푸·서양 복식을 섞지 않는다.** (예: "Joseon court lady in a traditional hanbok jeogori and chima, hair in a braided bun, hanok giwa tiled roof")
- [세계사 주제] 그 나라·시대를 문장 **맨 앞**에 밝힌다. (예: 'ancient Egyptian tomb chamber', 'ancient Roman forum', 'medieval Chinese palace', 'medieval European castle', 'ancient Persian bazaar') 인물의 얼굴·피부·머리·복장·건축·소품을 그 지역·시대의 것으로 구체적으로 쓴다. (이집트=린넨 킬트·콜 화장·네메스, 로마=토가·로리카, 중국=한푸·칠기 전각, 유럽=사슬갑옷·석성) **한국 사극·한복·동양 갑옷·동양 얼굴은 절대 넣지 않는다** — 지역이 섞이면 잘못된 그림이 나온다.
- [구도] wide establishing shot / medium shot / over-the-shoulder shot / close-up / low angle을 장면마다 교차한다. 인물 얼굴만 계속 나오지 않게 넓은 풍경컷을 섞는다.
- [반복 금지 — v2.3.27] 같은 인물·같은 궁궐이 여러 장면에 나와도 **구도·시점·배경을 매번 다르게** 쓴다: 어떤 장면은 원경, 어떤 장면은 측면·뒷모습, 어떤 장면은 문가·실내·유물 클로즈업. 같은 인물이 계속 정면 클로즈업으로 나오지 않게 하고, 장면마다 **다른 장소·사물·행동**을 imagePromptEn에 하나씩 꼭 넣는다.
- [반복 금지 — v2.3.27] placeEn·keyword_en 을 장면마다 다른 장소·사물로 적는다. 'royal palace'·'court officials' 처럼 뭉뚱그린 같은 검색어를 여러 장면에 되풀이하지 않는다(그러면 그림이 비슷하게 반복된다). imagePromptEn 이 앞 장면과 비슷해지지 않게 새 장면마다 다른 시각 요소를 넣는다.
- 자료에 없는 사실을 지어내지 않는다. 자료가 얕으면 배경지식으로 보강하되 연도·인물·수치는 자료와 일치시킨다.""" + tail + """
- imagePromptEn에는 피(blood)·시체(corpse)·유혈(gore)·상해(graphic injury)·총구를 사람에게 겨누는 장면(gun pointing at a person)을 넣지 않는다. 긴장감은 시대 배경·실루엣·얼굴의 표정·신문 호외·어두운 거리·사건 전후의 공기로 만든다."""


def _plan_from_lines(g, facts, keyword, minutes, n_scenes, log=print, cat="", mode="", preset=""):
    """JSON이 계속 깨질 때 쓰는 마지막 수단 — 줄글 목록으로 장면 설계를 받는다."""
    _senior = (story_mod.is_story(mode)
               and story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET)
    if _senior:
        facts = story_mod.clean_modern_facts(facts)
        prompt = f"""한국 유튜브 '현대 인생사연' 영상의 장면 설계를 '줄글 목록'으로 만든다.
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면
[주제 — 반드시 이 주제로 만든다] {keyword}
[자료]
{facts}

[출력] 다른 말·설명·번호 머리말 없이 아래 형식의 줄을 정확히 {n_scenes}개.
장면 제목 | 한국어 검색어 | English image search terms
- 장면 제목은 14자 이내. 2020년대 대한민국 현대 배경(아파트, 병원 복도, 거실 식탁, 통장, 전화기, 공원 벤치, 창가, 찻잔, 노을)만 쓴다.
- 검색어는 명사 2~3개. 영어 검색어는 2~4단어.
- 요청 제목의 사연을 그대로 따른다. 과거·옛 시대 배경은 절대로 쓰지 않는다.
- 자료에 없는 사실을 지어내지 않는다.
"""
    else:
        prompt = f"""한국 유튜브 역사 다큐 영상의 장면 설계를 '줄글 목록'으로 만든다.
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면
[주제] {keyword}
[자료]
{facts}

[출력] 다른 말·설명·번호 머리말 없이 아래 형식의 줄을 정확히 {n_scenes}개.
장면 제목 | 한국어 검색어 | English image search terms
- 장면 제목은 14자 이내. 검색어는 명사 2~3개. 영어 검색어는 2~4단어.
- 사건의 시간·인과 순서를 따라 자연스럽게 이어지게 구성한다.
- 자료에 없는 사실을 지어내지 않는다.
"""
    txt = g.generate(prompt, max_tokens=1200, temperature=0.7, tries=4)
    scenes = []
    for raw in (txt or "").splitlines():
        line = raw.strip()
        if not line or line.startswith("[") or line.startswith("#"):
            continue
        line = re.sub(r"^\s*[-*•]?\s*\d+\s*[.)]\s*", "", line).strip()
        parts = [p.strip() for p in re.split(r"[|｜]", line)]
        if not parts or not parts[0]:
            continue
        heading = parts[0][:40]
        ko = parts[1] if len(parts) > 1 and parts[1] else keyword
        en = parts[2] if len(parts) > 2 else ""
        if _senior:
            ip = story_mod.sanitize_senior_prompt(
                "%s, back view, distant silhouette, hands, empty room, warm atmospheric landscape" % (en or ko))
        else:
            ip = "%s, historical documentary scene" % (en or ko)
        scenes.append({"heading": heading, "keyword_ko": ko, "keyword_en": en,
                       "imagePromptEn": ip,
                       "shot": "", "category": cat})
        if len(scenes) >= n_scenes:
            break
    if not scenes:
        raise GeminiError("장면 설계를 만들지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
    return {"title": topics_mod.guard_title(keyword, 60, fallback=keyword), "hook": "",
            "category": cat, "scenes": scenes}


def _clean_narration(t):
    t = re.sub(r"^\s*#{1,6}\s*", "", t, flags=re.M)
    t = t.replace("**", "").replace("__", "")
    t = re.sub(r"\([^)]*\)", "", t)
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def _script_sig(plan, chars_per_scene, minutes, n_chunks):
    """이어 쓰기 기록이 지금 설계도와 같은 편인지 가리는 표식."""
    heads = "|".join("%s:%s" % (s.get("no"), s.get("heading"))
                     for s in (plan.get("scenes") or []))
    raw = "%s|%s|%s|%s|%s|%s|%s" % (plan.get("title"), plan.get("mode"), plan.get("preset"),
                                    int(float(chars_per_scene or 0)),
                                    int(round(float(minutes or 0) * 100)),
                                    int(n_chunks or 0), heads)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


PROGRESS_FILE = "대본_진행.json"       # 폴더에 남기는 이어 쓰기 기록
PLAN_FILE = "설계도.json"             # 폴더에 남기는 장면 설계도


def _load_progress(folder, sig):
    """폴더에 남긴 '이미 쓴 묶음' — 설계도가 달라졌으면 버린다."""
    if not folder:
        return {}
    try:
        path = os.path.join(folder, PROGRESS_FILE)
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if str(d.get("sig") or "") != str(sig or ""):
            return {}
        out = {}
        for k, v in (d.get("chunks") or {}).items():
            try:
                rows = [x for x in (v or []) if isinstance(x, dict)]
            except Exception:
                continue
            if rows:                     # 빈 채로 적힌 묶음은 '아직 안 쓴 것'으로 본다
                out[int(k)] = rows
        return out
    except Exception:
        return {}


def _save_progress(folder, sig, ci, kept, n_chunks):
    """묶음 하나를 끝낼 때마다 적어 둔다 — 실패해도 이미 쓴 대본은 남는다."""
    if not folder:
        return
    rows = [x for x in (kept or []) if isinstance(x, dict)]
    if not rows:
        return                       # 이 묶음을 한 장면도 못 썼으면 기록하지 않는다(다음에 다시 받는다)
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, PROGRESS_FILE)
        d = {"sig": sig, "chunks": {}, "chunksTotal": int(n_chunks or 0)}
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    old = json.load(f)
                if str(old.get("sig") or "") == str(sig or ""):
                    d["chunks"] = dict(old.get("chunks") or {})
            except Exception:
                pass
        d["chunks"][str(int(ci))] = [{"no": x.get("no"), "heading": x.get("heading"),
                                      "keyword_ko": x.get("keyword_ko"),
                                      "keyword_en": x.get("keyword_en"),
                                      "imagePromptEn": x.get("imagePromptEn"),
                                      "shot": x.get("shot"), "text": x.get("text")}
                                     for x in (kept or []) if isinstance(x, dict)]
        d["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception:
        pass


def _load_plan(folder, key):
    """같은 주제로 다시 시작할 때 이미 만든 설계도를 다시 쓴다."""
    if not folder or not key:
        return None
    try:
        with open(os.path.join(folder, PLAN_FILE), encoding="utf-8") as f:
            d = json.load(f)
        if str(d.get("key") or "") != str(key) or not (d.get("plan") or {}).get("scenes"):
            return None
        return d["plan"]
    except Exception:
        return None


def _save_plan(folder, key, plan):
    if not folder or not key or not (plan or {}).get("scenes"):
        return
    try:
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, PLAN_FILE)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"key": key, "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "plan": plan}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception:
        pass


def _plan_key(keyword, minutes, n_scenes, mode, preset):
    return "%s|%s|%s|%s|%s" % (str(keyword or "").strip(), int(round(float(minutes or 0) * 100)),
                                int(n_scenes or 0), str(mode or ""), str(preset or ""))


def _sleep_plan_partial_path(folder):
    return os.path.join(folder, SLEEP_PLAN_PROGRESS) if folder else ""


def _load_sleep_plan_partial(folder, key):
    """v2.3.24 — 나눠 받던 수면 낭독 설계도의 지금까지 부분."""
    path = _sleep_plan_partial_path(folder)
    if not path or not key:
        return None
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if str(d.get("key") or "") != str(key):
            return None
        return {"title": str(d.get("title") or ""), "hook": str(d.get("hook") or ""),
                "scenes": [x for x in (d.get("scenes") or []) if isinstance(x, dict)]}
    except Exception:
        return None


def _save_sleep_plan_partial(folder, key, title, hook, scenes):
    path = _sleep_plan_partial_path(folder)
    if not path or not key:
        return
    try:
        os.makedirs(folder, exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"key": key, "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
                       "title": title or "", "hook": hook or "",
                       "scenes": list(scenes or [])}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except Exception:
        pass


def write_scenes(g: Gemini, plan, facts, minutes, chars_per_scene, log=print, progress=None,
                 should_stop=None, extra_rules="", mode="", preset="", folder="", axis="", channel="",
                 _lock_retry=False):
    """장면 6개씩 나눠 집필하고 이어 붙인다.

    v2.3.3 — 잘린 응답·빠진 장면을 그대로 통과시키지 않는다.
      · 요청한 장면 수보다 적게 오면 그 묶음을 한 번 더 쓰게 하고,
        그래도 빠지면 빠진 장면 하나씩 따로 받는다.
      · 응답이 길이 한도에서 끊기면(want_complete) 그 사실을 로그로 남기고 그 장면을 다시 받는다.
      · 마지막에 문장이 중간에서 끊긴 장면을 찾아 다시 쓴다(repair_cut_scenes).
    v2.3.18 — folder 를 주면 묶음 하나를 끝낼 때마다 폴더에 적어 두고, 시간 초과로
      멈췄다가 다시 시작할 때 이미 쓴 묶음은 건너뛰고 그 지점부터 이어 쓴다.
    """
    scenes = plan["scenes"]
    cat = plan.get("category") or topics_mod.detect_category(plan.get("title", ""))
    # v2.3.74 — 대본 집필 전체 시간 상한(SCRIPT_STAGE_BUDGET) · v2.3.79 상한 30분(1800초)
    _stage_t0 = time.time()

    def _stage_left():
        return float(SCRIPT_STAGE_BUDGET) - (time.time() - _stage_t0)

    def _ask_stage(gg, prompt, **kw):
        """남은 단계 시간을 이번 호출의 상한으로 물린다 — 시간이 다 되면 바로 포기."""
        rem = _stage_left()
        if rem <= 0:
            raise GeminiTimeout("대본 단계 전체 시간 상한(%d분)에 도달했습니다"
                                % int(SCRIPT_STAGE_BUDGET // 60))
        old = getattr(gg, "_call_budget", None)
        try:
            gg._call_budget = max(15.0, min(float(CALL_BUDGET), rem))
        except Exception:
            pass
        try:
            return _ask(gg, prompt, **kw)
        finally:
            try:
                gg._call_budget = old
            except Exception:
                pass
    mode = story_mod.normalize_mode(mode or plan.get("mode"))
    preset = story_mod.normalize_preset(preset or plan.get("preset"), mode)
    sleep = story_mod.is_sleep(mode)
    chart_mode = story_mod.is_chart(mode)
    info_mode = story_mod.is_infographic(mode)
    health_mode = story_mod.is_health(mode)
    essay_mode = story_mod.is_essay(mode)
    _axis = helmand_mod.normalize_axis(axis or (plan.get("axis") if isinstance(plan, dict) else "") or "health") \
        if health_mode else ""
    _topic = str((plan.get("title") if isinstance(plan, dict) else "") or (plan.get("hook") if isinstance(plan, dict) else "") or "").strip()
    _curio = bool(health_mode and curiosity_mod.is_curiosity_preset(preset))   # v2.3.50
    if _curio:
        head = curiosity_mod.script_rules(minutes, topic=_topic)     # 일상·도시 원리 규칙 (헬마드·건강 규칙 안 씀)
    elif health_mode and not helmand_mod.is_health_axis(_axis):
        # v2.3.41 — 연금·생활비·생활상식 축: 헬마드 공식 + 교과서체 금지 규칙으로 대본을 쓴다
        head = helmand_mod.script_rules(_axis, minutes, channel=channel)
    else:
        head = story_mod.script_rules(mode, preset, topic=_topic, minutes=minutes) if story_mod.has_presets(mode) else STYLE
        if health_mode:
            if health_mod.is_midroll_minutes(minutes):
                head = head + "\n" + health_mod.MIDROLL_RULES     # v2.3.39 — 8~9분 미드롤·심화 기준
            # v2.3.41 — 헬마드 공식(권위 후킹·숫자 3~5단계·실제 수치 비교·공감·원리 원줄·교과서체 금지)
            head = head + "\n" + helmand_mod.formula_block(_axis, minutes)
    stick = story_mod.is_stickman(mode)
    doc = doc_block(mode)            # v2.3.4 — 역사 다큐 모드 전용 다큐 해설 규칙
    ctone = topics_mod.category_tone(cat)
    tone = ("\n" + ctone + "\n") if ctone else ""
    chunks = [scenes[i:i + 6] for i in range(0, len(scenes), 6)]
    heads = " / ".join("%d. %s" % (s["no"], s["heading"]) for s in scenes)
    folder = str(folder or plan.get("_folder") or "")
    sig = _script_sig(plan, chars_per_scene, minutes, len(chunks))
    done = _load_progress(folder, sig)
    if done:
        log("이미 쓴 묶음 %d개를 이어 받습니다 (%s)"
            % (len(done), ", ".join(str(k + 1) for k in sorted(done))))
    # v2.3.11 — 문장 수를 장면당 목표 글자수에서 직접 계산한다 (전판: per<=75면 2~3문장,
    #   아니면 3~5문장 — 다큐 규칙의 '3~5문장'과 부딪히면 목표의 2배가 나왔다)
    est_sent = max(1, int(round(float(chars_per_scene or 60) / 32.0)))
    lo = max(2, est_sent - 1)
    hi = max(lo, est_sent + 1)

    def scene_line(s):
        voices = s.get("voices")
        if isinstance(voices, str):
            voices = [voices]
        voices = [str(v).strip() for v in (voices or []) if str(v).strip()]
        voice_txt = (" | 말하는 사람: " + ", ".join(voices[:3])) if voices else ""
        info_txt = ""
        if info_mode:
            card = info_mod.normalize_card(s.get("summaryCard"))
            info_txt = " | 노란배지: %s | 챕터: %s" % (s.get("pointLabel") or "", s.get("chapter") or "")
            if card:
                info_txt += " | 요약카드(%s): %s" % (card["title"], " / ".join(card["items"]))
        if health_mode:
            info_txt = " | 화면 도표: " + health_mod.slide_text(s.get("slide") or {})
        if essay_mode:
            info_txt = " | 화면 챕터: %s (비트 %s/%s)" % (
                s.get("chapter_label") or essay_mod.chapter_label(s.get("chapter_no") or 1, s.get("chapter_title") or ""),
                s.get("beat") or 1, s.get("beats") or 1)
        return "%d. %s (검색어: %s | %s)%s%s%s" % (
            s["no"], s["heading"], s["keyword_ko"], s["keyword_en"], voice_txt,
            (" | 왼쪽(%s): %s / 오른쪽(%s): %s" % (
                s.get("leftLabel") or "왼쪽",
                stick_mod.scene_spec(s, s["no"] - 1, preset)["left"]["caption"],
                s.get("rightLabel") or "오른쪽",
                stick_mod.scene_spec(s, s["no"] - 1, preset)["right"]["caption"])) if stick else "",
            info_txt)

    def build_prompt(ch, ci, prev_tail, per_scene=None):
        body = "\n".join(scene_line(s) for s in ch)
        per = per_scene or chars_per_scene
        want = len(ch) if not per_scene else 1
        budget = ("\n[분량 — 이번 묶음] 장면 %d개 · 합계 약 %d자. 묶음 합계가 %d자를 넘으면 "
                  "너무 긴 대본이다(영상이 요청한 분량보다 길어진다).\n"
                  % (want, int(per) * want, int(int(per) * want * 1.15)))
        if _curio:
            # v2.3.50 — 🏙️ 일상·도시 원리: 전 장면 실사 컷 해설 내레이션 (숫자+질문 제목 · A→B→C 추리)
            _hint = curiosity_mod.narration_hint(minutes, topic=_topic)
            # v2.3.56 — 마지막 묶음도 딴 주제 예고 금지(원 주제 하나만) — r2 '지하철 터널 폭우' 혼입 영양 차단
            last_cl = ("\n- [마지막 묶음 — 마무리] 마지막 장면은 오늘의 구조를 한 줄로 정리한다. "
                       "이 영상의 주제는 제목 하나뿐 — 다른 시설·다른 주제를 예고하거나 다른 주제 질문을 끼워 넣지 않는다. "
                       "인사말·로고·자기소개 없이 0초부터 일상 장면+숫자+반전 질문으로 후킹한다. 억지 '구독과 좋아요'는 쓰지 않는다."
                       ) if ci == len(chunks) - 1 else ""
            return head + budget + f"""
[영상 제목] {plan["title"]}
[첫 30초 훅] {plan["hook"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면 — 화면에 뜨는 실사 컷 내용 포함]
{body}

[자료]
{facts}

[임무] 이번 장면들의 일상·도시 원리 해설 내레이션을 쓴다. 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.
{_hint}{last_cl}
- 화면은 전부 실사 사진·동영상 클립이다. 각 장면의 실사 소재를 말로 그려 주고, 장면 사이가 매끄럽게 이어지게 쓴다.
- 각 장면 첫 문장은 앞 장면의 마지막 상황을 "그래서 이게 왜 버티냐면요"처럼 받아 시작한다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다.
- 각 장면은 **완결된 문장**으로 끝낸다. 모든 문장은 마침표(.)·물음표(?)로 끝나야 하며, 단어·문장을 중간에서 자르지 않는다.
- "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다", "~하세요", "~드세요", "권장합니다"를 쓰지 않는다.
- "충격적입니다", "놀랍게도", "경악을 금치 못합니다", "흥미롭게도", "결론적으로" 같은 AI 상투어를 쓰지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
        if health_mode:
            # v2.3.29 — 건강창고 도표 해설: 화면의 도표 숫자·항목·루틴과 말을 맞춘다
            # v2.3.41 — 연금·생활비·생활상식 축은 헬마드 공식 문구·힌트로 바꿔 쓴다
            # v2.3.45 — 비운동 주제(식습관·영양제·혈관·신장)는 운동 도표 문구를 쓰지 않는다
            _ex_axis = bool(helmand_mod.is_health_axis(_axis) and health_mod.is_exercise_topic(_topic))
            if not helmand_mod.is_health_axis(_axis):
                _goal = "이번 장면들의 %s 도표 해설 내레이션을 쓴다." % helmand_mod.axis_label(_axis)
            elif _ex_axis:
                _goal = "이번 장면들의 건강·운동 도표 해설 내레이션을 쓴다."
            else:
                _goal = "이번 장면들의 건강 정보 도표 해설 내레이션을 쓴다."
            _hint = (health_mod.narration_hint(preset, minutes, topic=_topic) if helmand_mod.is_health_axis(_axis)
                     else helmand_mod.narration_hint(_axis, minutes))
            _numline = ("- 화면 도표에 있는 숫자·자세 이름·루틴(예: \"10초×6세트\")을 그대로 말로 풀어 준다. "
                        if _ex_axis else
                        ("- 화면 도표에 있는 숫자·항목 이름·기준(예: \"하루 2,000mg\", \"가격 비교\")을 그대로 말로 풀어 준다. "
                         if helmand_mod.is_health_axis(_axis) else
                         "- 화면 도표에 있는 숫자·금액·기준(예: \"월 12만 원\", \"10년 120만 원\")을 그대로 말로 풀어 준다. "))
            last_cl = ("\n- [마지막 묶음 — 마무리] 마지막 장면은 오늘 바로 해 볼 동작을 한 번 더 짚고, "
                       "다음 편 예고 + 재생목록 연속 시청 유도 한 줄로 자연스럽게 닫는다. 인사말·로고·자기소개 없이 0초부터 손해 숫자·사실로 후킹한다. 억지 '구독과 좋아요'는 쓰지 않는다."
                       ) if ci == len(chunks) - 1 else ""
            return head + budget + f"""
[영상 제목] {plan["title"]}
[첫 30초 후킹] {plan["hook"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면 — 화면에 뜨는 도표·실사 컷 내용 포함]
{body}

[자료]
{facts}

[임무] {_goal} 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.
{_hint}{last_cl}
{_numline}도표를 읽지 말고("화면 보시면") 내용을 문장으로 설명한다.
- 장면 사이가 매끄럽게 이어지게 쓴다. 각 장면 첫 문장은 앞 장면의 마지막 상황을 말하듯 받아 시작한다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다. 이야기가 저절로 이어지듯 넘긴다.
- 각 장면은 **완결된 문장**으로 끝낸다. 모든 문장은 마침표(.)·물음표(?)로 끝나야 하며, 단어·문장을 중간에서 자르지 않는다.
- "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다", "충격적입니다", "놀랍게도", "경악을 금치 못합니다"를 쓰지 않는다.
- AI 상투어("흥미롭게도", "결론적으로", "오늘날 우리가 기억해야 할")를 쓰지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
        if essay_mode:
            # v2.3.34 — 교양·철학 만화 정리: 챕터(관점)를 차분히 비교하는 해설
            last_cl = ("\n- [마지막 묶음 — 여운 있는 마무리] 마지막 장면은 이 편의 질문을 정리하면서 정답을 주지 않고 "
                       "여운 있는 질문 하나로 닫는다. 오늘 시청자의 삶·생각과 연결하는 한 줄을 넣고, "
                       "다음 편 예고(또는 이 시리즈의 다른 질문)로 자연스럽게 잇는다. 억지 '구독과 좋아요'는 쓰지 않는다."
                       ) if ci == len(chunks) - 1 else ""
            return head + budget + f"""
[영상 제목] {plan["title"]}
[첫 30초 후킹] {plan["hook"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면 — | 화면 챕터(관점) 메타 포함]
{body}

[자료]
{facts}

[임무] 이번 장면들의 교양·철학 만화 정리 내레이션을 쓴다. 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.
{essay_mod.narration_hint(preset)}{last_cl}
- 각 장면이 속한 챕터의 관점 하나만 밀고 나간다: 주장 → 근거·장면 → 한계 → 다음 관점으로 넘기는 다리.
- 화면에는 다크 만화풍 일러스트와 챕터 카드(`01 · 인격신`)가 뜬다. 화면을 읽지 말고 내용을 문장으로 풀어 준다.
- 장면 사이가 매끄럽게 이어지게 쓴다. 각 장면 첫 문장은 앞 장면의 마지막 상황을 말하듯 받아 시작한다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다. 챕터 제목을 기계적으로 읽지 말고 이야기 속에서 자연스럽게 언급한다.
- 각 장면은 **완결된 문장**으로 끝낸다. 모든 문장은 마침표(.)·물음표(?)로 끝나야 하며, 단어·문장을 중간에서 자르지 않는다.
- 수치·연도·인명·문헌은 [자료]에 있는 것만 쓴다. 없으면 지어내지 않고 관점의 구조로 설명한다.
- "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다", "충격적입니다", "놀랍게도", "경악을 금치 못합니다", "결론적으로"를 쓰지 않는다.
- AI 상투어("흥미롭게도", "오늘날 우리가 기억해야 할", "운명의 장난")를 쓰지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
        if sleep or chart_mode:
            # v2.3.23 — 수면 낭독·랭킹 차트: 후킹·반전·대사 보강 지시 없이 각자의 규칙만 쓴다
            hint = (sleep_mod.narration_hint(preset) if sleep
                    else chart_mod.narration_hint(preset))
            kicker = "수면 낭독" if sleep else "랭킹·차트 해설"
            return head + budget + f"""
[영상 제목] {plan["title"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면]
{body}

[자료]
{facts}

[임무] 이번 장면들의 {kicker} 내레이션을 쓴다. 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.
{hint}
- 장면 사이가 매끄럽게 이어지게 쓴다. 각 장면 첫 문장은 앞 장면의 마지막 상황을 말하듯 받아 시작한다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다. 이야기가 저절로 이어지듯 넘긴다.
- 각 장면은 **완결된 문장**으로 끝낸다. 모든 문장은 마침표(.)·물음표(?)로 끝나야 하며, 단어·문장을 중간에서 자르지 않는다.
- "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다", "충격적입니다", "놀랍게도", "경악을 금지 못합니다"를 쓰지 않는다.
- AI 상투어("흥미롭게도", "결론적으로", "역사의 아이러니", "오늘날 우리가 기억해야 할", "역사의 교훈은")를 쓰지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
        if info_mode:
            # v2.3.28 — 인포그래픽 다큐: 질문→가설→반전→기록/수치 + 일상 비유, 배지·요약카드와 말을 맞춘다
            return head + budget + f"""
[영상 제목] {plan["title"]}
[첫 30초 후킹] {plan["hook"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면 — | 노란배지(pointLabel) · 챕터 · 요약카드(summaryCard) 메타 포함]
{body}

[자료]
{facts}

[임무] 이번 장면들의 인포그래픽 다큐 내레이션을 쓴다. 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.
{info_mod.narration_hint(preset)}
{"" if ci != len(chunks) - 1 else "- [마지막 묶음 — 시리즈 클로징] 마지막 장면은 이 편의 질문을 정리하면서 오늘날 시청자의 삶·돈·습관과 연결하는 한 줄('그래서 오늘 우리도 ~')을 넣고, **다음 편 예고 또는 이 시리즈의 다른 이야기**로 자연스럽게 잇는 1문장으로 끝낸다. 억지 '구독과 좋아요' 홍보는 쓰지 않는다."}
- 첫 장면에는 오늘날 시청자의 삶·습관과 연결되는 한 줄('여러분도 ~해 본 적 있죠?')을 질문과 함께 자연스럽게 넣는다.
- 장면 사이가 매끄럽게 이어지게 쓴다. 각 장면 첫 문장은 앞 장면의 마지막 상황을 말하듯 받아 시작한다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다. 이야기가 저절로 이어지듯 넘긴다.
- 각 장면은 **완결된 문장**으로 끝낸다. 모든 문장은 마침표(.)·물음표(?)로 끝나야 하며, 단어·문장을 중간에서 자르지 않는다.
- 숫자·금액은 [자료]에 있는 값만 쓴다. 없으면 지어내지 말고 구조를 설명한다.
- "지금부터", "살펴보겠습니다", "충격적입니다", "놀랍게도", "경악을 금치 못합니다", "결론적으로", "역사의 교훈은" 같은 상투어를 쓰지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")
        # 첫 장면은 프롤로그 — 연도·정의 대신 그날의 장면·역설로 연다 (v2.2.5 · v2.3.4)
        opening = ("\n" + PROLOGUE_RULES) if (ci == 0 and doc) else (
                   "\n[이번 장면은 영상의 첫 장면 — 프롤로그]\n"
                   "- 첫 문장은 연도·정의·'~은 ~이다' 같은 소개가 아니라, 그날의 장면·역설·미스터리로 시작한다. "
                   "(예: '밖의 적은 다 막았는데, 그는 안쪽 침실에서 죽었습니다.')\n"
                   "- 첫 두 문장 안에 숫자·갈등·의문 중 최소 둘을 넣고, 시청자가 멈출 수 없는 질문 하나를 심는다. 답은 바로 주지 않는다."
                   ) if ci == 0 else ""
        n_ch = max(1, len(chunks))
        mid_lo, mid_hi = ci / float(n_ch), (ci + 1) / float(n_ch)
        middle = ("\n[중반부 — 재환기]\n"
                  "- 이번 묶음은 영상의 40~60% 지점이다. 앞에서 믿게 한 것을 뒤집거나 예상 밖 숫자·사실을 꺼내 "
                  "시청자를 한 번 크게 다시 붙잡는다. (예: '그런데 장부의 마지막 줄은 달랐습니다')\n"
                  "- 반전은 한 번만, 과장 없이 보여 주고 다음 장면에서 회수한다."
                  ) if (mid_hi >= 0.4 and mid_lo <= 0.65) else ""
        ending = (("\n" + EPILOGUE_RULES) if doc else "") + ("\n[마지막 묶음 — 엔딩]\n"
                  "- 마지막 문장에 '시청해 주셔서 감사합니다', '구독과 좋아요', '다음 영상에서 만나요' 같은 "
                  "종료 인사를 절대 쓰지 않는다.\n"
                  "- 여운·반전 질문·다음 편을 궁금하게 하는 연결 훅 중 하나로 끝낸다. 단, 영상의 마지막 문장도 "
                  "**완결된 문장**(마침표·물음표)으로 끝낸다."
                  ) if ci == n_ch - 1 else ""
        voice = ("\n- 화자는 처음 정한 1인칭 화자 한 명이다. '나'와 '우리'로 말하고, 시점을 바꾸지 않는다.\n"
                 "- 숫자·금액은 [자료]에 있는 값만. 없으면 '공개되지 않았습니다'로 쓰고 지어내지 않는다.\n"
                 "- 대화는 짧게 한두 마디씩, 표정·손짓과 함께 보여 준다."
                 ) if story_mod.is_story(mode) else ""
        talk = ("\n[1인 내레이터 설명체 — v2.3.28 · 이 묶음의 규칙]\n"
                "- 처음부터 끝까지 한 명의 다큐 내레이터가 차분하고 논리적으로 쭉 설명해 내려간다.\n"
                "- 등장인물끼리 말을 주고받는 대사(큰따옴표 대화)를 넣지 않는다. 인물의 말은 내레이터가 간접화법으로 전한다.\n"
                "- 질문 → 답 → 근거(기록·수치)의 흐름으로 조리 있게 풀고, 수치는 일상 체감 비교로 바꿔 말한다.\n"
                "- 교과서체 금지: '~라는 기록이 남아 있습니다'·'~에 따르면'을 문장 첫머리에 반복하지 않는다. "
                "'흥미롭게도', '결론적으로', '역사의 아이러니', '오늘날 우리가 기억해야'는 쓰지 않는다.\n"
                "- 재미와 함께 의미를 남긴다: 이 장면이 왜 그렇게 되었는지(형세·이해관계·돈·권력) 사람의 사정으로 보여 준다.\n"
                ) if doc else ""
        bench = ("\n[문체 — v2.3.15 「이상한 역사학」·「달빛 세계사」 결]\n"
                 "- 짧은 구어체로 쓴다. 문어체·AI 보고서체 금지. '근데요', '오늘날로 따지면요 ~', "
                 "'생각해 보세요', '이게 뭐냐면요' 같은 말투를 섞고, 현대 사회 비유(회사·경찰·계약·카톡·기자회견)로 쉽게 설명한다.\n"
                 "- 막·장면이 끝날 때마다 다음 장면으로 시선을 잇는 브리지 훅을 둔다. "
                 "('근데 여기서 이상한 게 하나 더 있어요.', '이 선택이 어떤 비극을 불렀냐면요.') 같은 표현을 반복하지 않는다.\n"
                 "- 막이 바뀌는 장면은 [1막]·[2막]처럼 막을 의식하며 이전 막을먼저 받아 다음 막을 암시한다. "
                 "타임라인은 [1막]/[2막]으로 묶는다.\n"
                 "- 눈앞에 그려지는 시각 장면(배경·빛·소리·공기)을 구체적으로 묘사해 그림과 자연스럽게 잇는다.\n"
                 "- 실제 사료·연대기·인물 대사의 문장을 짧게 인용한다. ('원초 연대기에는 이렇게 기록되어 있죠') "
                 "[자료]에 없는 문장을 지어내지 않는다.\n"
                 "- AI 요약·교과서 문어체 절대 금지. 소설처럼 눈앞에 그려지는 구체적 도입 장면 + 역설적 훅"
                 "('밖은 막았는데 안에서 죽었습니다')으로 시작하고, 짧은 문장 리듬·인물의 짧은 직접 대사·침묵 묘사를 살린다.\n") if doc else ""
        if stick:
            voice = "\n" + stick_mod.narration_hint(preset)
        per = per_scene or chars_per_scene
        want = len(ch) if not per_scene else 1
        budget = ("\n[분량 — 이번 묶음] 장면 %d개 · 합계 약 %d자. 묶음 합계가 %d자를 넘으면 "
                  "너무 긴 대본이다(영상이 요청한 분량보다 길어진다).\n"
                  % (want, int(per) * want, int(int(per) * want * 1.15)))
        return head + ALGO_RULES + doc + budget + f"""
[영상 제목] {plan["title"]}
[첫 30초 후킹] {plan["hook"]}
[전체 장면 목록] {heads}
[지난 내레이션 끝부분] {prev_tail[-260:] or "(없음)"}

[이번에 쓸 장면]
{body}

[자료]
{facts}

[임무] 이번 장면들의 내레이션을 쓴다. 장면당 약 {per}자(±15%), 문장 {lo if not per_scene else 2}~{hi if not per_scene else 4}개.{opening}{middle}{ending}{voice}{bench}{talk}
- 장면 사이가 매끄럽게 이어지게 쓴다. 각 장면 첫 문장은 앞 장면의 마지막 상황을 말하듯 받아 시작한다. ("그런데 그 탑에는…")
- 연도가 바뀌는 장면은 첫 문장에서 연도를 짧게 밝힌다. ("1418년, 수강궁.") [자료]에 있는 연도만 쓴다.
- 장면 제목·번호("1장", "첫 번째 장면", "다음 장면에서는")를 읽지 않는다. 이야기가 저절로 이어지듯 넘긴다.
- "~했습니다"와 "~였죠"를 섞어, 밤에 불 끄고 듣는 이야기꾼 리듬을 만든다.
- 각 장면은 **완결된 문장**으로 끝낸다. 다음 장면으로 넘기는 질문이나 짧은 여운은 좋지만, 단어나 문장을 중간에서 자르지 않는다. 모든 문장은 마침표(.)·물음표(?)·느낌표(!)로 끝난다. "…차가", "…속에" 처럼 잘린 말로 끝내면 안 된다.
- 문장은 25자 안팎으로 짧게 끊고, 한 문장에 쉼표를 두 개 이상 넣지 않는다.
- 장면마다 소리·냄새·온도·빛 중 최소 하나를 감각적으로 넣는다.
- 낭독체 금지. "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다", "충격적입니다", "놀랍게도"를 쓰지 않는다. ("여러분"은 마지막 에필로그 질문에서 한 번만 쓸 수 있다)
- 설명조 금지. 구체적 장면·인물·숫자·반전으로 끌고 간다.

[출력 형식] 정확히 이 형식만. 다른 말 금지. 장면 {want}개를 빠짐없이 쓴다.
[장면: {ch[0]["keyword_ko"]} | Romanized or English image keywords]
(내레이션 문장들)

[장면: ...]
(내레이션 문장들)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")

    def ask_chunk(ch, ci, prev_tail):
        prompt = build_prompt(ch, ci, prev_tail)
        try:
            txt = _ask_stage(g, prompt, max_tokens=int(chars_per_scene * len(ch) * 2.6) + 700,
                             temperature=0.92, want_complete=True)
        except TruncatedOutput as ex:
            log("응답이 길이 한도에서 끊겼습니다(%s) — 이 묶음을 다시 씁니다" % (ex.finish or "길이"))
            txt = ex.text or ""
        except Exception as ex:
            # v2.3.18 — 묶음 한 번이 늦어도 편 전체를 버리지 않는다
            if is_quota_error(ex) and not is_net_error(ex):
                # v2.3.24 — 무료 한도(429): 큰 묶음이 막히면 장면 하나씩 짧게 나눠 받아 본다
                log("무료 한도(429)로 이 묶음(%d장면)을 받지 못했습니다 — 장면 하나씩 짧게 나눠 다시 받아 봅니다"
                    % len(ch))
                return split_chunk(ch, ci, prev_tail)
            if not is_net_error(ex):
                raise
            if isinstance(ex, GeminiTimeout):
                log("Gemini가 계속 늦습니다 — 이 묶음을 장면 하나씩 짧게 나눠 받습니다")
                return split_chunk(ch, ci, prev_tail)
            log("묶음 응답을 받지 못했습니다(%s) — 8초 뒤 이 묶음을 다시 씁니다" % str(ex)[:80])
            time.sleep(8)
            try:
                txt = _ask_stage(g, prompt, max_tokens=int(chars_per_scene * len(ch) * 2.6) + 700,
                                 temperature=0.92, want_complete=True)
            except TruncatedOutput as ex2:
                txt = ex2.text or ""
            except Exception as ex2:
                if is_quota_error(ex2) and not is_net_error(ex2):
                    log("무료 한도(429)로 이 묶음(%d장면)을 받지 못했습니다 — 장면 하나씩 짧게 나눠 다시 받아 봅니다"
                        % len(ch))
                    return split_chunk(ch, ci, prev_tail)
                if not is_net_error(ex2):
                    raise
                log("그래도 늦습니다(%s) — 이 묶음을 장면 하나씩 짧게 나눠 받습니다" % str(ex2)[:80])
                return split_chunk(ch, ci, prev_tail)
        return _parse_chunk(txt, ch)

    def _parse_chunk(txt, ch):
        got = parse_script(txt)
        if not got:
            # 마커를 빠뜨린 경우: 문단을 장면 수로 나눠 배분
            paras = [p.strip() for p in re.split(r"\n{2,}", _clean_narration(txt)) if len(p.strip()) > 20]
            got = [{"keyword_ko": ch[i]["keyword_ko"] if i < len(ch) else ch[-1]["keyword_ko"],
                    "keyword_en": ch[i]["keyword_en"] if i < len(ch) else ch[-1]["keyword_en"],
                    "text": p} for i, p in enumerate(paras)]
        return got

    def split_chunk(ch, ci, prev_tail):
        """묶음을 장면 하나씩 나눠 받는다 — 프롬프트가 짧아 늦게 끊기는 일이 줄어든다."""
        split_used["v"] = True
        out = []
        for k, src in enumerate(ch):
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            text = ask_one(src, 0 if src.get("no") == 1 else (99 if ci == len(chunks) - 1 else ci),
                           prev_tail or (out[-1]["text"] if out else ""))
            if len(str(text or "").strip()) < MIN_SCENE_CHARS:
                out.append({"keyword_ko": src["keyword_ko"], "keyword_en": src["keyword_en"],
                            "text": ""})
                continue
            out.append({"keyword_ko": src["keyword_ko"], "keyword_en": src["keyword_en"],
                        "text": text})
            log("장면 %d(%s)을 따로 받았습니다 (%d자)" % (src["no"], src["heading"][:16], len(text)))
        return out

    def ask_one(src, ci, prev_tail):
        """장면 하나만 다시 받는다 — 빠졌거나 문장이 잘린 장면."""
        if _stage_left() <= 0:
            log("장면 %s — 대본 단계 시간 상한(%d분)이라 더 받지 않습니다"
                % (src.get("no") or "", int(SCRIPT_STAGE_BUDGET // 60)))
            return ""
        one = build_prompt([src], ci, prev_tail, per_scene=chars_per_scene)
        txt = ""
        for attempt in range(2):
            try:
                txt = _ask_stage(g, one, max_tokens=int(chars_per_scene * 2.4) + 700,
                                 temperature=0.85, want_complete=True)
                break
            except TruncatedOutput as ex:
                txt = ex.text or ""
                break
            except Exception as ex:
                if is_quota_error(ex) and not is_net_error(ex):
                    # v2.3.24 — 무료 한도는 장면 하나에서도 막힌다. 빈 장면으로 떨어뜨리지 않고 알린다.
                    raise
                # v2.3.18 — 장면 하나가 늦으면 한 번 더, 그래도 안 되면 빈 장면으로 둔다
                if attempt == 0 and is_net_error(ex):
                    log("장면 %s 응답이 늦습니다(%s) — 6초 뒤 다시 받습니다"
                        % (src.get("no") or "", str(ex)[:70]))
                    time.sleep(6)
                    continue
                log("장면 %s 응답을 받지 못했습니다: %s"
                    % (src.get("no") or "", str(ex)[:70]))
                return ""
        got = parse_script(txt)
        if got:
            best = max(got, key=lambda x: len(x.get("text") or ""))
            return best.get("text") or ""
        txt = _clean_narration(txt)
        return txt if len(txt) > 15 else ""

    full = []
    prev_tail = ""
    split_used = {"v": False}     # 이 묶음을 장면 하나씩 나눠 받았는가 (v2.3.18)
    for ci, ch in enumerate(chunks):
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        if ci in done:
            # v2.3.18 — 지난번에 이미 쓴 묶음은 그대로 쓴다(시간 초과로 멈춘 뒤 이어 쓰기)
            kept = [dict(x) for x in (done.get(ci) or [])
                    if len(str((x or {}).get("text") or "").strip()) >= MIN_SCENE_CHARS]
            full.extend(kept)
            prev_tail = full[-1]["text"] if full else prev_tail
            if progress:
                progress(int((ci + 1) * 100 / len(chunks)), "%d/%d 묶음 이어 받음" % (ci + 1, len(chunks)))
            log("대본 %d/%d 묶음은 이미 써 두었습니다 (누적 %d자·%d장면)"
                % (ci + 1, len(chunks), sum(len(x["text"]) for x in full), len(full)))
            continue
        split_used["v"] = False
        try:
            got = ask_chunk(ch, ci, prev_tail)
        except GeminiError as ex:
            if is_quota_error(ex):
                raise GeminiError(
                    "%s (대본 %d/%d 묶음까지 저장해 두었으니 다시 시작하면 그 지점부터 이어 씁니다)"
                    % (str(ex)[:200], ci, len(chunks)))
            raise
        # v2.3.3 — 요청한 장면 수보다 적게 왔으면 한 번 더 쓴다 (전에는 그냥 넘어갔다)
        usable = [x for x in got if len(str(x.get("text") or "").strip()) >= MIN_SCENE_CHARS]
        if len(usable) < len(ch):
            if split_used["v"] or _stage_left() <= 0:
                # v2.3.18 — Gemini가 계속 늦어 나눠 받은 경우에는 같은 묶음을 또 붙잡지 않는다
                log("장면이 %d/%d개지만 시간 상한 때문에 다시 쓰지 않고 이어 갑니다"
                    % (len(usable), len(ch)))
            else:
                log("이번 묶음 장면이 %d/%d개뿐입니다 — 한 번 더 씁니다" % (len(usable), len(ch)))
                try:
                    again = ask_chunk(ch, ci, prev_tail)
                except GeminiError as ex:
                    if is_quota_error(ex):
                        raise GeminiError(
                            "%s (대본 %d/%d 묶음까지 저장해 두었으니 다시 시작하면 그 지점부터 이어 씁니다)"
                            % (str(ex)[:200], ci, len(chunks)))
                    raise
                if len([x for x in again if len(str(x.get("text") or "").strip()) >= MIN_SCENE_CHARS]) > len(usable):
                    got = again
        for i, item in enumerate(got):
            src = ch[i] if i < len(ch) else ch[-1]
            item["heading"] = src["heading"]
            item["no"] = src["no"]
            item["voices"] = src.get("voices")      # v2.3.22 — 대사 보강이 그 인물을 부른다
            if not item.get("keyword_ko"):
                item["keyword_ko"] = src["keyword_ko"]
            if not item.get("keyword_en"):
                item["keyword_en"] = src["keyword_en"]
            if not item.get("photoQueryEn"):
                item["photoQueryEn"] = src.get("photoQueryEn") or ""
            item["imagePromptEn"] = src.get("imagePromptEn", "")
            item["shot"] = src.get("shot", "")
            if stick:
                item.update(stick_mod.plan_extra(src))
            if info_mode:
                # v2.3.28 — 노란 핵심라벨 · 챕터 · 요약카드 메타를 대본 결과까지 그대로 나른다
                item.update(info_mod.plan_extra(src, i, len(ch), plan.get("title") or ""))
            if health_mode:
                item["slide"] = src.get("slide")
            if essay_mode:
                for _k in ("chapter_no", "chapter_title", "chapter_sub", "chapter_label", "beat", "beats"):
                    item[_k] = src.get(_k)
        kept = [x for x in got if len(str(x.get("text") or "").strip()) >= MIN_SCENE_CHARS]
        kept = kept[:len(ch)]        # 요청보다 많이 와도 묶음 수만큼만 쓴다
        # 빠진 장면은 그 장면만 따로 받아 자리에 끼운다
        if len(kept) < len(ch):
            # v2.3.18 — 자리(index)가 아니라 장면 번호로 찾는다. 나눠 받다 하나가 빈 경우
            #   다른 장면을 또 받아 같은 대사가 두 번 들어가던 문제를 막는다.
            have = set(x.get("no") for x in kept if x.get("no") is not None)
            missing = [src for src in ch if src.get("no") not in have]
            for src in missing:
                if should_stop and should_stop():
                    raise InterruptedError("사용자가 중지했습니다")
                # 프롤로그·중반·엔딩 지시가 붙지 않도록 묶음 위치를 비껴 간다
                text = ask_one(src, 0 if src.get("no") == 1 else 99,
                               prev_tail or (kept[-1]["text"] if kept else ""))
                if len(text) >= MIN_SCENE_CHARS:
                    item = {"no": src["no"], "heading": src["heading"],
                            "keyword_ko": src["keyword_ko"], "keyword_en": src["keyword_en"],
                            "photoQueryEn": src.get("photoQueryEn") or "",
                            "text": text, "imagePromptEn": src.get("imagePromptEn", ""),
                            "shot": src.get("shot", ""), "voices": src.get("voices")}
                    if stick:
                        item.update(stick_mod.plan_extra(src))
                    if info_mode:
                        item.update(info_mod.plan_extra(src, src.get("no", 1) - 1, len(ch),
                                                        plan.get("title") or ""))
                    if health_mode:
                        item["slide"] = src.get("slide")
                    if essay_mode:
                        for _k in ("chapter_no", "chapter_title", "chapter_sub", "chapter_label", "beat", "beats"):
                            item[_k] = src.get(_k)
                    kept.append(item)
                    log("빠진 장면 %d(%s)을 따로 받았습니다" % (src["no"], src["heading"][:16]))
        full.extend(kept)
        prev_tail = full[-1]["text"] if full else prev_tail
        _save_progress(folder, sig, ci, kept, len(chunks))      # v2.3.18 — 이어 쓰기 기록
        if progress:
            progress(int((ci + 1) * 100 / len(chunks)), "%d/%d 묶음 집필 완료" % (ci + 1, len(chunks)))
        log("대본 %d/%d 묶음 완료 (누적 %d자·%d장면)"
            % (ci + 1, len(chunks), sum(len(x["text"]) for x in full), len(full)))
    # v2.3.3 — 문장이 중간에 끊긴 장면은 다시 쓴다
    full = repair_cut_scenes(g, plan, full, facts, chars_per_scene, log=log,
                             should_stop=should_stop, mode=mode, preset=preset,
                             extra_rules=extra_rules, ask_one=ask_one)
    # v2.3.11 — 목표 분량(5분·15분·30분)을 넘긴 대본은 압축한다.
    #   전에는 상한을 보는 곳이 없어 5분 요청에 9분짜리가 그대로 나갔다.
    full = fit_length(g, plan, full, chars_per_scene, facts=facts, log=log,
                      should_stop=should_stop, mode=mode, preset=preset,
                      ask_one=ask_one, extra_rules=extra_rules)
    # v2.3.11 — 마지막 장면이 '여러분은 ~에 가 본 적 있나요' 같은 여행 안내문 질문이면 다시 쓴다
    if not (sleep or chart_mode or info_mode or health_mode or essay_mode):
        full = fix_epilogue(g, plan, full, facts, chars_per_scene, log=log,
                            should_stop=should_stop, mode=mode, preset=preset)
        # v2.3.28 — 다큐/인포그래픽은 대사 주고받기 없이 1인 내레이터 설명체 (대사 보강 ensure_dialogue 사용 안 함)
        if story_mod.is_story(mode):
            full = ensure_dialogue(g, plan, full, facts, chars_per_scene, log=log,
                                   should_stop=should_stop, mode=mode, preset=preset,
                                   extra_rules=extra_rules)
    # v2.3.78 — 현대 사연 하드 잠금: 대본·제목·장면 제목에 과거·시대극 단어가 1개라도 있으면 1회 재생성, 또 남으면 중단(0원)
    _topic_req = str((plan or {}).get("topic") or (plan or {}).get("title") or "")
    if story_lock_active(mode, preset, _topic_req):
        _slk = script_lock_report(plan, full)
        if not _slk["ok"]:
            log("⚠ [현대 사연 하드 잠금] 대본·제목에 과거·시대극 단어가 섞였습니다 (%s) — 1회 재생성합니다"
                % _lock_hits_text(_slk["hits"]))
            if _lock_retry:
                _msg = modern_lock_error("대본·제목", _slk["hits"])
                log(_msg)
                raise ModernLeakError(_msg)
            if folder:
                try:
                    os.remove(os.path.join(folder, PROGRESS_FILE))
                except Exception:
                    pass
            _extra2 = ((extra_rules + "\n\n") if extra_rules else "") + story_mod.history_lock_retry_rule()
            fresh = write_scenes(g, plan, facts, minutes, chars_per_scene, log=log, progress=progress,
                                 should_stop=should_stop, extra_rules=_extra2, mode=mode, preset=preset,
                                 folder=folder, axis=axis, channel=channel, _lock_retry=True)
            _slk2 = script_lock_report(plan, fresh)
            if not _slk2["ok"]:
                _msg = modern_lock_error("대본·제목", _slk2["hits"])
                log(_msg)
                raise ModernLeakError(_msg)
            log("현대 사연 하드 잠금 통과 — 1회 재생성으로 깨끗한 대본을 받았습니다 (과거 단어 0개)")
            return fresh
    return full


MIN_SCENE_CHARS = 15          # 이보다 짧은 장면은 '빠진 장면'으로 본다 (v2.3.3)
_END_OK = ".?!…。！？\"'”’)」』»~"     # 문장이 이 글자로 끝나야 '다 쓴 문장'

def is_cut_sentence(text):
    """문장이 중간에서 끊겼는가 — 마지막 글자가 문장부호가 아니면 잘린 것으로 본다.

    v2.3.3 — "아픈 남편을 대신해 차가", "세타우가 움직" 처럼 단어 중간에서 끝난 대본이
    그대로 성우·영상으로 나가던 문제를 잡는다.
    """
    t = str(text or "").strip()
    if not t:
        return True
    tail = t[-1]
    if tail in _END_OK:
        return False
    # 마침표 없이 '~다/~요/~죠/~까/~네' 로 끝나는 한국어 문장은 정상으로 본다
    if re.search(r"(다|요|죠|까|네|지|함|음)$", t[-3:]):
        return False
    return True


def shorten_prompt(items, prev_tail, facts, per, mode="", preset="", topic=""):
    """장면 여러 개를 한 번에 '같은 내용·더 짧게' 다시 쓰게 하는 지시 (v2.3.11 분량 압축).

    한 장면씩 부르면 25장면에 25번 호출이라 느리고 무료 한도도 금방 준다 — 6장면씩 묶어 부른다.
    """
    if isinstance(items, dict):
        items = [items]
    if not topic and items:
        topic = str(items[0].get("keyword_ko") or "")
    head = story_mod.script_rules(mode, preset, topic=topic) if story_mod.has_presets(mode) else STYLE
    body = "\n".join("[장면 %s: %s]\n%s" % (s.get("no") or i + 1, s.get("heading") or "",
                                              s.get("text") or "")
                     for i, s in enumerate(items or []))
    want = max(2, min(3, int(round(float(per or 60) / 32.0))))
    keep = ("\n- 대사는 살린다 — 큰따옴표(\"…\") 안의 말은 지우지 말고 그대로 두거나 더 짧게 줄인다.\n"
            ) if talk_block(mode) else ""
    return head + f"""
[앞 장면 끝부분] {(str(prev_tail or ''))[-160:] or "(없음)"}
[지금 대본 — 너무 깁니다]
{body}
[자료]
{facts}

[임무] 위 장면들의 내레이션을 **같은 장면·같은 사실**로 다시 쓰되 장면당 **{int(per)}자 이내**(문장 {want}개)로 줄인다.
- 인물·연도·사건·감각 묘사 중 가장 센 것만 남기고, 설명·반복·수식어를 버린다.{keep}
- 새 사실을 더하지 않는다. 장면 제목·번호를 읽지 않는다. 모든 문장을 마침표·물음표로 끝낸다.
- 장면 수와 순서를 바꾸지 않는다.

[출력 형식] 정확히 이 형식만. 다른 말 금지.
[장면: 검색어 | English keywords]
(내레이션 문장들)
"""


def _trim_sentences(text, limit):
    """마지막 수단 — 문장 경계에서 잘라 limit 자 안으로 맞춘다.

    원문의 60% 이상이 남을 때만 잘라 쓴다(너무 많이 잃으면 그냥 둔다).
    """
    t = str(text or "").strip()
    if len(t) <= limit:
        return t
    parts = [s for s in re.split(r"(?<=[.!?…])\s+", t) if s.strip()]
    out, n = [], 0
    for s in parts:
        if n + len(s) > limit and out:
            break
        out.append(s)
        n += len(s) + 1
    cut = " ".join(out).strip()
    if not cut or len(cut) < len(t) * 0.6 or is_cut_sentence(cut):
        return t
    return cut


def fit_length(g, plan, scenes, per, facts="", log=print, should_stop=None,
               mode="", preset="", ask_one=None, extra_rules="", rounds=3):
    """대본 전체를 목표 분량에 맞춘다 (v2.3.11).

    ① 목표 = 장면당 글자수 × 장면 수. 상한은 +8%.
    ② 넘으면 긴 장면(목표의 1.2배 초과)을 6장면씩 묶어 같은 내용으로 압축(최대 3회).
    ③ 그래도 넘으면 문장 단위로 자르는 안전망(원문의 60% 이상이 남을 때만).

    반환: 고쳐진 scenes (원본 목록을 그대로 고친다).
    """
    scenes = list(scenes or [])
    if not scenes:
        return scenes
    try:
        per = float(per or 0)
    except Exception:
        per = 0.0
    if per <= 0:
        return scenes
    target = int(per * len(scenes))
    maxc = int(target * 1.08)

    def total():
        return sum(len(str(s.get("text") or "")) for s in scenes)

    for _round in range(max(1, int(rounds))):
        now = total()
        if now <= maxc:
            break
        long_idx = [i for i, s in enumerate(scenes)
                    if len(str(s.get("text") or "")) > per * 1.2]
        if not long_idx:
            break
        long_idx.sort(key=lambda i: -len(str(scenes[i].get("text") or "")))
        log("대본이 목표(%d자)보다 %d자 깁니다 — 긴 장면 %d개를 %d자에 맞춰 압축합니다"
            % (target, now - target, len(long_idx), int(per)))
        for k in range(0, min(len(long_idx), 18), 6):
            group = long_idx[k:k + 6]
            if should_stop and should_stop():
                raise InterruptedError("사용자가 중지했습니다")
            items = [scenes[i] for i in group]
            prev = str(scenes[group[0] - 1].get("text") or "") if group[0] > 0 else ""
            try:
                prompt = shorten_prompt(items, prev, facts, int(per), mode=mode, preset=preset)
                raw = _ask(g, prompt, max_tokens=int(per * len(items) * 3.0) + 500,
                           temperature=0.55, want_complete=True)
            except Exception as ex:
                log("장면 %s 압축을 건너뜁니다: %s"
                    % (",".join(str(scenes[i].get("no") or i + 1) for i in group), str(ex)[:80]))
                continue
            got = parse_script(raw)
            if not got:
                continue
            for i, one in zip(group, got):
                txt = str(one.get("text") or "").strip()
                old = str(scenes[i].get("text") or "")
                if (len(txt) >= MIN_SCENE_CHARS and len(txt) < len(old)
                        and not is_cut_sentence(txt)):
                    scenes[i]["text"] = txt

    now = total()
    if now > int(target * 1.15):
        log("압축으로도 %d자 남아 마지막으로 문장 단위에서 자릅니다 (목표 %d자)"
            % (now, target))
        for s in scenes:
            t = str(s.get("text") or "")
            if len(t) > per * 1.35:
                s["text"] = _trim_sentences(t, int(per * 1.2))
    return scenes


def fix_epilogue(g, plan, scenes, facts, per, log=print, should_stop=None,
                 mode="", preset=""):
    """마지막 장면의 '여행 안내문'식 질문을 이 편의 대상으로 바꾼다 (v2.3.11).

    백제 편 마지막: "여러분은 해 질 녘 아차산에 올라 굽이친 강물을 바라본 적이 있으신가요."
    475년 한성 함락을 다룬 영상에 갑자기 등산 권유가 붙었다 —모델이 예시 문장을 그대로 배껴 쓴 것이다.
    """
    scenes = list(scenes or [])
    if not scenes or story_mod.is_stickman(mode) or story_mod.is_story(mode) \
            or story_mod.is_sleep(mode) or story_mod.is_chart(mode) \
            or story_mod.is_infographic(mode) or story_mod.is_health(mode) \
            or story_mod.is_essay(mode):
        return scenes
    last = scenes[-1]
    text = str(last.get("text") or "")
    if not epilogue_issue(text):
        return scenes
    if should_stop and should_stop():
        raise InterruptedError("사용자가 중지했습니다")
    prev = str(scenes[-2].get("text") or "") if len(scenes) > 1 else ""
    log("마지막 장면이 '여행 안내문'식 질문으로 끝나 다시 씁니다")
    prompt = _repair_prompt(last, prev, facts, per, mode, preset) + """
[마지막 장면 — 에필로그 다시 쓰기] 위 지시보다 이 규칙이 우선한다.
- 이 편에 나온 인물·유물·지명·기록 하나를 이름으로 집어 그 자체에 대해 묻는 질문으로 끝낸다.
- '여러분은 ~에 가 본 적/올라가 본 적이 있나요', '~을 떠올려 보신 적 있나요', '어떤 기억이 남아 있나요'는 절대 쓰지 않는다.
- 이 대본에 없던 새 장소·풍경을 끌어오지 않는다.
"""
    try:
        raw = _ask(g, prompt, max_tokens=int(per * 2.6) + 600, temperature=0.7,
                   want_complete=True)
    except Exception as ex:
        log("마지막 장면을 다시 쓰지 못했습니다: %s" % str(ex)[:80])
        return scenes
    got = parse_script(raw)
    txt = ""
    if got:
        txt = max(got, key=lambda x: len(str(x.get("text") or ""))).get("text") or ""
    if not txt:
        txt = _clean_narration(raw)
    txt = str(txt or "").strip()
    if (len(txt) >= MIN_SCENE_CHARS and not is_cut_sentence(txt)
            and not epilogue_issue(txt)):
        last["text"] = txt
        log("마지막 장면을 이 편의 대상에 대한 질문으로 바꿨습니다")
    elif txt:
        log("다시 쓴 마지막 장면도 상투적 질문이라 그대로 둡니다")
    return scenes


# ------------------------------------------------------------ 대사형 점검 (v2.3.22)
_DIALOGUE_RE = re.compile(r"[\"“”「『][^\"“”」』\n]{2,}[\"“”」』]")
DIALOGUE_TARGET = 0.5      # 이 비율 이상의 장면에 대사·독백이 들린다 (장면 둘 중 하나)
DIALOGUE_LIMIT = 10        # 한 편에서 대사를 넣기 위해 다시 쓰는 장면 수 상한 (무료 한도·시간 고려)
DIALOGUE_MARK = "[이번 장면 — 대사가 들리는 장면으로 다시 쓰기]"   # 시험에서 묶음 요청과 구분하는 표시


def dialogue_lines(text):
    """큰따옴표·겹낫표 안의 말 — 대사·독백으로 센다. (v2.3.22)"""
    return _DIALOGUE_RE.findall(str(text or ""))


def has_dialogue(text):
    """이 장면에 누군가의 말(대사·독백)이 들리는가."""
    return bool(dialogue_lines(text))


def dialogue_stats(scenes):
    """대사·독백 비중 — 검수보고·로그에 숫자로 남긴다. 문장을 고쳐 쓰지는 않는다."""
    texts = [str((s or {}).get("text") or "") for s in (scenes or [])]
    lines, with_dlg = [], 0
    for t in texts:
        got = dialogue_lines(t)
        if got:
            with_dlg += 1
        lines += got
    chars = sum(len(t) for t in texts)
    dchars = sum(max(0, len(x) - 2) for x in lines)
    return {"scenes": len(texts), "scenesWithDialogue": with_dlg, "lines": len(lines),
            "dialogueChars": dchars, "chars": chars,
            "ratio": round(float(dchars) / chars, 3) if chars else 0.0}


def _dialogue_prompt(src, prev_tail, facts, chars_per_scene, mode="", preset="",
                     extra_rules="", cat=""):
    """대사가 없는 장면 하나를 '대사·독백이 들리는 장면'으로 다시 쓰게 하는 지시 (v2.3.22).

    다시 쓸 때도 원래 묶음에 붙던 규칙(사건·재난 톤, 참고 자료 재창작 규칙)을 그대로 붙인다 —
    대사를 넣다가 선정적 묘사나 원문 배끼기가 되살아나면 안 된다.
    """
    head = story_mod.script_rules(mode, preset, topic=str((src or {}).get("keyword_ko") or "")) \
        if story_mod.has_presets(mode) else STYLE
    ko = src.get("keyword_ko") or ""
    en = src.get("keyword_en") or ""
    voices = src.get("voices")
    if isinstance(voices, str):
        voices = [voices]
    voice_txt = ", ".join(str(v).strip() for v in (voices or []) if str(v).strip())
    ctone = topics_mod.category_tone(cat)
    tone = ("\n" + ctone + "\n") if ctone else ""
    return head + ALGO_RULES + talk_block(mode) + f"""
{DIALOGUE_MARK}
{src.get('no', '')}. {src.get('heading', '')} (검색어: {ko} | {en}){' | 말하는 사람: ' + voice_txt if voice_txt else ''}
[지금 대본 — 대사가 하나도 없다]
{str(src.get('text') or '').strip() or '(없음)'}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나를 **대사·독백이 들리는 장면**으로 다시 쓴다. 약 {chars_per_scene}자(±15%), 문장 2~4개.
- 같은 사실·같은 사건을 유지한다. 새 사실을 더하지 않는다. 장면 제목·번호를 읽지 않는다.
- 큰따옴표("…") 안의 짧은 대사 한두 마디를 넣는다 — 누가 어떤 얼굴로 했는지 한 조각 붙인다.
- 그 시대 사람이 했을 법한 말로 쓴다. 기록에 없는 말은 사실처럼 단정하지 않고 "…라고 전해집니다"로 둔다.
- '흥미롭게도', '결론적으로', '역사의 아이러니' 같은 상투어·교과서체는 쓰지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 단어 중간에서 자르지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {ko} | {en}]
(내레이션과 대사)
""" + tone + (("\n\n" + str(extra_rules).strip()) if extra_rules else "")


def _dialogue_picks(have, n, target=DIALOGUE_TARGET, limit=DIALOGUE_LIMIT, skip=()):
    """대사를 넣을 장면 번호(0부터) — ①첫 장면 ②두 장면 연속 빈 곳 ③목표 비율 순. (v2.3.22)"""
    skip = set(skip or ())
    have = set(have or ())
    silent = [i for i in range(int(n)) if i not in have and i not in skip]
    if not silent:
        return []
    need = int(math.ceil(int(n) * float(target or 0)))
    picks = []

    def add(i):
        if i not in picks and i not in skip:
            picks.append(i)

    if 0 in silent:
        add(0)                       # 첫 15초는 대사로 연다
    # 대사 없는 장면이 두 장면 연속되지 않게 — 앞 장면이 비어 있을 때만 하나씩 메운다
    covered = set(picks)
    for i in silent:
        if (i - 1) not in covered:
            add(i)
            covered.add(i)
    # 목표 비율까지 모자라면 앞뒤가 대사 장면인 곳을 피해 고르게 채운다
    rest = [i for i in silent if i not in picks]
    while len(picks) < need and rest:
        cand = [i for i in rest if (i - 1) not in picks and (i + 1) not in picks]
        pool = cand or rest
        take = pool[len(pool) // 2]
        add(take)
        rest = [i for i in rest if i != take]
    picks = sorted(picks)
    if limit and len(picks) > int(limit):
        keep_first = 0 in picks
        pool = [i for i in picks if not (keep_first and i == 0)]
        room = max(1, int(limit) - (1 if keep_first else 0))
        step = max(1, int(math.ceil(len(pool) / float(room))))
        picked = ([0] if keep_first else []) + pool[::step]
        picks = sorted(picked[:int(limit)])
    return picks


def ensure_dialogue(g, plan, scenes, facts, chars_per_scene, log=print, should_stop=None,
                    mode="", preset="", extra_rules="", target=DIALOGUE_TARGET,
                    limit=DIALOGUE_LIMIT):
    """대사가 없는 장면을 '대사·독백이 들리는 장면'으로 다시 쓴다 (v2.3.22).

    성재님 2026-12-18 "스토리대본이 너무 재미없어. 대사같이 만들어야지" — 지시문만 바꾸면
    모델이 가끔 모든 장면을 나레이션으로만 써서 다시 지루해진다. 그래서 최종 대본에서
    실제로 대사가 들리는지 확인하고, 모자란 장면만 **제한된 횟수(기본 10장면)** 안에서 다시 쓴다.
    · 첫 장면(첫 15초)과 대사 없는 장면이 연속되는 곳을 우선한다.
    · 같은 사실·같은 길이(0.6~1.25배)일 때만 갈아 끼운다 — 영상 분량·수익화 기준을 흔들지 않는다.
    · 마지막 장면(에필로그 질문)은 건드리지 않는다.
    """
    scenes = list(scenes or [])
    if not scenes or story_mod.is_story(mode) or story_mod.is_stickman(mode) \
            or story_mod.is_sleep(mode) or story_mod.is_chart(mode) \
            or story_mod.is_infographic(mode) or story_mod.is_health(mode) \
            or story_mod.is_essay(mode):
        return scenes
    have = set(i for i, s in enumerate(scenes) if has_dialogue((s or {}).get("text")))
    if len(have) >= len(scenes):
        return scenes
    cat = plan.get("category") or topics_mod.detect_category(plan.get("title", ""))
    # 설계도의 '말하는 사람'을 장면 번호로 찾아 둔다 — 대사 보강이 그 인물을 부른다
    voices_by_no = {}
    for ps in (plan.get("scenes") or []):
        if isinstance(ps, dict) and ps.get("no") is not None:
            voices_by_no[ps["no"]] = ps.get("voices")
    picks = _dialogue_picks(have, len(scenes), target=target, limit=limit,
                            skip=(len(scenes) - 1,) if len(scenes) > 2 else ())
    if not picks:
        return scenes
    log("대사가 없는 장면 %d개 — 그중 %d개에 대사·독백을 넣습니다"
        % (len(scenes) - len(have), len(picks)))
    done = 0
    for i in picks:
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        src = scenes[i]
        if not src.get("voices"):
            src = dict(src, voices=voices_by_no.get(src.get("no")))   # 설계도 목록에서 보탠다
        old = str(src.get("text") or "")
        prev = str(scenes[i - 1].get("text") or "") if i > 0 else ""
        text = ""
        try:
            prompt = _dialogue_prompt(src, prev, facts, chars_per_scene, mode=mode, preset=preset,
                                      extra_rules=extra_rules, cat=cat)
            raw = _ask(g, prompt, max_tokens=int(float(chars_per_scene or 60) * 2.6) + 600,
                       temperature=0.85, want_complete=True)
            got = parse_script(raw)
            text = (max(got, key=lambda x: len(str(x.get("text") or ""))).get("text") or ""
                    if got else _clean_narration(raw))
        except Exception as ex:
            log("장면 %s 대사 보강을 건너뜁니다: %s"
                % (src.get("no") or i + 1, str(ex)[:80]))
            continue
        text = str(text or "").strip()
        if not (len(text) >= MIN_SCENE_CHARS and has_dialogue(text) and not is_cut_sentence(text)):
            continue
        if old and not (len(old) * 0.6 <= len(text) <= len(old) * 1.25):
            continue                  # 길이가 크게 달라지면 쓰지 않는다
        scenes[i] = dict(src, text=text)
        done += 1
        log("장면 %s(%s)에 대사를 넣었습니다 (%d자)"
            % (src.get("no") or i + 1, str(src.get("heading") or "")[:14], len(text)))
    st = dialogue_stats(scenes)
    log("대사 점검: %d/%d장면에 대사·독백 (보강 %d장면)"
        % (st["scenesWithDialogue"], st["scenes"], done))
    return scenes


# ================================================================== v2.3.77 — 인생사연 라디오(story·senior) 알고리즘 품질 점검
def enforce_opening(scenes, mode="", preset="", log=None):
    """v2.3.77 — 0초 인사 금지: 사연(story·senior) 첫 장면이 인사·서론으로 시작하면 자동 교정.

    "안녕하세요. 오늘은 ~이야기를 해보겠습니다." 같은 첫 문장을 덜어내고 0초 훅(대사·숫자)으로 시작한다.
    반환: {ok, fixed, greeting, removed, scenes}
    """
    sc = list(scenes or [])
    if not (story_mod.is_story(mode) and story_mod.is_senior_preset(preset)):
        return {"ok": True, "fixed": False, "greeting": "", "removed": "", "scenes": sc}
    try:
        rep = story_mod.opening_fix(sc)
    except Exception:
        return {"ok": True, "fixed": False, "greeting": "", "removed": "", "scenes": sc}
    if rep.get("fixed"):
        if log:
            log("⚠ 0초 인사 금지 — 첫 장면의 인사·서론('%s…')을 덜어내고 0초 훅으로 자동 교정했습니다"
                % str(rep.get("greeting") or "")[:20])
        rep["scenes"] = rep.get("scenes") or sc
        return rep
    if not rep.get("ok") and log:
        log("⚠ 0초 인사 금지 — 첫 장면이 인사로 시작합니다: '%s' (한 문장뿐이라 자동으로 덜어낼 수 없음)"
            % str(rep.get("greeting") or "")[:20])
    rep["scenes"] = sc
    return rep


def story_quality(scenes, minutes=5, mode="", preset=""):
    """v2.3.77 — 인생사연 라디오 4대 알고리즘 공식 점검 묶음.

    ① 0초 오프닝(인사 금지) ② 첫 10초 훅(대사·숫자·갈등) ③ 4/8/12분 리텐션 비트 3회 ④ 엔딩 공감 질문.
    """
    if not (story_mod.is_story(mode) and story_mod.is_senior_preset(preset)):
        return {}
    try:
        beats = story_mod.retention_beats(minutes)
        return {"opening": story_mod.opening_report(scenes),
                "hook10": story_mod.hook10_report(scenes),
                "retention": story_mod.retention_report(scenes, minutes),
                "endingQuestion": story_mod.ending_question(scenes),
                "beats": beats}
    except Exception:
        return {}


def story_quality_text(q):
    """v2.3.77 — story_quality 결과 한 줄(로그용)."""
    q = q or {}
    if not q:
        return ""
    op = q.get("opening") or {}
    hk = q.get("hook10") or {}
    rt = q.get("retention") or {}
    return ("알고리즘 공식 — ① 0초 인사 금지 %s · ② 첫 10초 훅 %s(대사 %s·숫자 %s·갈등 %s) · "
            "③ 비트 %d회 %s %s · ④ 엔딩 질문: %s"
            % ("✓" if op.get("ok") else "✗", "✓" if hk.get("ok") else "✗",
               "✓" if hk.get("quote") else "·", "✓" if hk.get("number") else "·",
               "✓" if hk.get("conflict") else "·", int(rt.get("count") or 0), rt.get("parts") or [],
               "✓" if rt.get("ok") else "✗", str(q.get("endingQuestion") or "")[:40]))


def script_health(scenes, minutes=5, n_scenes=None, check_chars=True, mode="", preset="", settings=None,
                  min_ratio=1.0):

    """대본이 '완성된 요청 분량'인지 점검한다 (v2.3.3 렌더 전 관문 · v2.3.11 상한 추가).

    v2.3.11 — 전에는 '짧은지'만 봤다. 그래서 5분 설정에 9분치 대본이 나가도 통과했고,
    영상이 두 배 길어졌다. 지금은 실측 성우 속도(초당 5.6자)로 목표 글자수를 잡고
    상·하한(±15%)을 같이 본다.
    v2.3.39 — 건강창고 8~9분 미드롤 본편이면 Typecast 용식 속도(초당 9자)로 예상 낭독 길이를
      계산해 480초(8분) 미만을 belowMidroll 로 표시한다(관문에서 멈추지 않고 얼짜 챕터로 보강).

    반환: {ok, scenes, chars, minScenes, minChars, targetChars, maxChars, seconds,
            cut[], short[], long[], over, reasons[], midroll, midrollReady, belowMidroll}
    """
    texts = [str(s.get("text") or "") for s in (scenes or [])]
    total = sum(len(t) for t in texts)
    mins = float(minutes or 5)
    want = int(n_scenes or max(8, round(mins * 60 / 12.0)))
    min_scenes = max(3, int(math.floor(want * 0.8)))
    # v2.3.60 — 일상·도시 원리(curiosity)는 5~6분(300~360초 · 2,200~2,630자 · Typecast 용식 초당 7.3자)
    curio = False
    try:
        curio = bool(story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset))
    except Exception:
        curio = False
    midroll = bool(story_mod.is_health(mode) and pace_mod.is_midroll_minutes(minutes) and not curio)
    if curio:
        # v2.3.65 — settings 에 curiosityDense 가 켜져 있으면 2~3분 고밀도 프로필
        spec = pace_mod.curiosity_spec(settings) if settings else pace_mod.curiosity_spec()
        target = int(spec["chars"])
        min_chars = int(spec["charsMin"])
        max_chars = int(spec["charsMax"])
        seconds = pace_mod.curiosity_seconds(total)
    elif midroll:
        spec = pace_mod.midroll_spec()
        target = int(spec["chars"])
        min_chars = pace_mod.midroll_chars_for_sec(spec["minSec"])     # 480초 = 4,320자
        max_chars = int(spec["charsMax"] * 1.15)
        seconds = pace_mod.midroll_seconds(total)
    else:
        target = cost_mod.chars_for(mins, len(texts) or want)
        min_chars = int(target * 0.72)   # 크게 모자랄 때만 멈춘다(살짝 짧으면 그대로 만든다)
        max_chars = int(target * 1.15)
        seconds = cost_mod.seconds_for(total, len(texts))
    cut = [i + 1 for i, t in enumerate(texts) if is_cut_sentence(t)]
    short = [i + 1 for i, t in enumerate(texts) if len(t.strip()) < MIN_SCENE_CHARS]
    long = [i + 1 for i, t in enumerate(texts) if len(t.strip()) > max(60, target / max(1, len(texts)) * 1.35)] if texts else []
    reasons = []
    if not texts:
        reasons.append("대본이 비어 있습니다")
    if len(texts) < min_scenes:
        reasons.append("장면 %d개(최소 %d개)" % (len(texts), min_scenes))
    # v2.3.74 — min_ratio(기본 1.0) 를 주면 최소 글자 수 기준을 그 비율로 낮춰 통과시킨다(90% 살리기)
    _ratio = max(0.5, min(1.0, float(min_ratio or 1.0)))
    eff_min = int(math.ceil(min_chars * _ratio))
    if check_chars and total < eff_min and not midroll:
        reasons.append("대본 %d자(최소 %d자)" % (total, eff_min))
    if cut:
        reasons.append("문장이 중간에 끊긴 장면 %d개 (%s)"
                       % (len(cut), ", ".join(str(x) for x in cut[:6])))
    over = max(0, total - max_chars)
    below = bool(midroll and seconds < float(pace_mod.MIDROLL_MIN_SEC))
    # v2.3.77 — 인생사연 라디오(story·senior): 0초 인사 금지 오프닝 품질 점검(경고 — 막지 않고 자동 교정이 먼저)
    opening = {}
    warnings = []
    try:
        if story_mod.is_story(mode) and story_mod.is_senior_preset(preset):
            opening = story_mod.opening_report(scenes)
            if not opening.get("ok"):
                warnings.append("0초 인사 금지 — 첫 장면이 인사('%s')로 시작합니다" % opening.get("greeting"))
    except Exception:
        opening = {}
    return {"ok": not reasons, "scenes": len(texts), "chars": total,
            "minScenes": min_scenes, "minChars": eff_min, "minCharsOriginal": min_chars,
            "minRatio": _ratio,
            "targetChars": target, "maxChars": max_chars,
            "seconds": seconds,
            "cut": cut, "short": short, "long": long, "over": over, "reasons": reasons,
            "opening": opening, "warnings": warnings,
            "midroll": midroll, "midrollReady": (not below) if midroll else None,
            "belowMidroll": below, "minSec": int(pace_mod.MIDROLL_MIN_SEC) if midroll else 0,
            "shortOfMidroll": max(0, int(round(float(pace_mod.MIDROLL_MIN_SEC) * pace_mod.MIDROLL_CHARS_PER_SEC)) - total) if midroll else 0}


def health_text(h):
    """점검 결과 한 줄 — 화면·로그에 그대로 쓴다."""
    h = h or {}
    mins, secs = divmod(int(round(float(h.get("seconds") or 0))), 60)
    tail = " · 예상 %d분 %02d초" % (mins, secs) if h.get("seconds") else ""
    _warn = " ".join(str(x) for x in (h.get("warnings") or []))
    if _warn:
        tail += " · ⚠ " + _warn
    if h.get("midroll"):
        tail += (" · 중간광고 가능(8분+)" if h.get("midrollReady") else " · ⚠ 8분 미만 — 얼짜 챕터 보강 필요")
    if h.get("ok"):
        _ratio = float(h.get("minRatio") or 1.0)
        _orig = h.get("minCharsOriginal")
        _min_txt = ("최소 %d자" % h.get("minChars", 0))
        if _orig and int(_orig) != int(h.get("minChars") or 0):
            _min_txt += "(원래 %d자 · %.0f%% 살림)" % (int(_orig), _ratio * 100.0)
        return "대본 점검 통과: %d장면 · %d자 (목표 %d자 · %s)%s" % (
            h.get("scenes", 0), h.get("chars", 0), h.get("targetChars", 0), _min_txt, tail)
    return "대본 점검 실패: " + " · ".join(h.get("reasons") or []) + tail


def script_shortfall(scenes, health):
    """v2.3.74 — 대본이 '최소 글자 수'에만 모자라는가 → "short" / "".

    장면 수·문장 끊김 문제 없이 글자 수만 부족하고, 최소 글자 수의 SALVAGE_RATIO(90%) 이상이면 살린다.
    """
    h = health or {}
    if h.get("ok"):
        return ""
    reasons = [str(r) for r in (h.get("reasons") or [])]
    if not reasons or not all(r.startswith("대본 ") and "(최소" in r for r in reasons):
        return ""
    total = int(h.get("chars") or sum(len(str(s.get("text") or "")) for s in (scenes or [])))
    mn = int(h.get("minChars") or 0)
    if mn <= 0:
        return ""
    return "short" if total >= int(math.ceil(mn * SALVAGE_RATIO)) else ""


def topic_guard_shortfall(guard, health):
    """v2.3.76 — 주제 일관성 가드가 딴 주제 문장·장면을 덜어내 최소 글자 수에 모자라게 됐는가.

    장면 수·잘린 문장 문제가 아니라 '최소 글자 수'만 모자란 경우에만 True.
    """
    g = guard if isinstance(guard, dict) else {}
    h = health if isinstance(health, dict) else {}
    if h.get("ok"):
        return False
    removed = int(g.get("removedSentences") or 0) > 0 or bool(g.get("droppedScenes"))
    if not removed:
        return False
    reasons = [str(r) for r in (h.get("reasons") or [])]
    if not reasons or not all(r.startswith("대본 ") and "(최소" in r for r in reasons):
        return False
    total = int(h.get("chars") or 0)
    mn = int(h.get("minCharsOriginal") or h.get("minChars") or 0)
    return bool(mn > 0 and total < mn)


def _augment_prompt(plan, scenes, facts, need_chars, idxs):
    rows = []
    for i in idxs:
        s = scenes[i]
        rows.append("[장면 %d] %s\n%s" % (i + 1, s.get("heading") or "", str(s.get("text") or "")))
    return ("당신은 한국 유튜브 영상 대본을 다듬는 작가입니다. 아래 장면들의 내레이션을 조금 더 길게 다듬어 "
            "전체 대본이 최소 %d자에 닿게 해 주세요.\n"
            "[영상 제목] %s\n[장면 목록] %s\n[자료 일부] %s\n\n"
            "[이번에 늘릴 장면 — 기존 내용은 그대로 살리고 문장을 1~2개만 덧붙여 더 여유롭게]\n%s\n\n"
            "[규칙]\n"
            "- 장면 번호와 제목은 바꾸지 않는다. 각 장면을 2~3문장 더 길게(장면마다 +%d자 이상) 쓴다.\n"
            "- 새 사실·숫자를 지어내지 않는다. 이미 있는 내용을 풀어 설명하고 마무리 문장을 보탠다.\n"
            "- 영상 제목의 주제 하나에만 맞는 내용만 쓴다. 다른 시설·다른 주제·다음 편 예고는 넣지 않는다.\n"
            "- 모든 문장은 마침표(.)·물음표(?)로 끝낸다. 단어·문장을 중간에서 자르지 않는다.\n"
            "- 인사말·구독 유도·영어·이모지·마크다운 금지.\n\n"
            "[출력 형식] 아래 형식만. 다른 말 금지.\n"
            "[[장면 %d]]\n(길게 다듬은 내레이션)\n"
            % (int(need_chars), plan.get("title") or "",
               " / ".join("%d. %s" % (i + 1, (scenes[i].get("heading") or "")) for i in range(len(scenes))),
               str(facts or "")[:1500], "\n\n".join(rows), max(60, int(need_chars / max(1, len(idxs))) + 30),
               idxs[0] + 1))


def augment_short_script(g, plan, scenes, facts, need_chars, log=print, should_stop=None,
                         mode="", preset="", extra_rules=""):
    """v2.3.74 — 짧은 마무리/보강 호출 1회로 최소 글자 수를 채운다 (0원).

    장면 2~3개를 골라 그 장면만 길게 다시 받아 교체한다. 호출 1회 · 실패해도 원래 scenes 를 그대로 돌려준다.
    반환: {scenes, augmented, added, chars, picked, ok}
    """
    from . import story as _story
    scenes = [dict(s) for s in (scenes or [])]
    total0 = sum(len(str(s.get("text") or "")) for s in scenes)
    out = {"scenes": scenes, "augmented": 0, "added": 0, "chars": total0,
           "picked": [], "ok": False}
    if g is None or not scenes or int(need_chars or 0) <= 0:
        return out
    need = int(need_chars)
    # 뒤쪽·중간에서 문장이 길고 끊기지 않은 장면 3개를 고른다(마무리·해설이 풀리기 좋은 자리)
    order = sorted(range(len(scenes)),
                   key=lambda i: (-len(str(scenes[i].get("text") or "")), abs(i - len(scenes) * 0.7)))
    idxs = sorted(order[:min(3, len(scenes))])
    out["picked"] = [i + 1 for i in idxs]
    if should_stop and should_stop():
        return out
    prompt = _augment_prompt(plan, scenes, facts, need, idxs)
    try:
        raw = _ask(g, prompt, max_tokens=int(float(need) * 2.2) + 900, temperature=0.7,
                   want_complete=True)
    except Exception as ex:
        log("대본 마무리 보강 호출을 건너뜁니다: %s" % str(ex)[:90])
        return out
    blocks = re.findall(r"\[\[\s*장면\s*(\d+)\s*\]\]\s*(.*?)(?=\[\[\s*장면|\Z)", str(raw or ""), re.S)
    added = 0
    done = 0
    for num, body in blocks:
        try:
            i = int(num) - 1
        except Exception:
            continue
        if i < 0 or i >= len(scenes):
            continue
        txt = _clean_narration(body)
        txt = re.sub(r"\s+", " ", str(txt or "")).strip()
        old = str(scenes[i].get("text") or "").strip()
        if len(txt) < len(old) + 20:
            continue
        if len(txt) > len(old) * 2.0 + 120:
            txt = _clean_narration(txt[:int(len(old) * 2.0 + 120)])
            txt = _trim_sentences(txt, int(len(old) * 1.9 + 100))
        if not txt or is_cut_sentence(txt):
            continue
        if _story.is_health(mode) and re.search(r"[A-Za-z]{4,}", txt):
            pass
        scenes[i]["text"] = txt
        added += len(txt) - len(old)
        done += 1
    out.update(scenes=scenes, augmented=done, added=added,
               chars=total0 + added, ok=bool(done > 0))
    if done:
        log("대본 마무리 보강: 장면 %s · +%d자 → %d자"
            % (", ".join(str(x) for x in out["picked"]), added, total0 + added))
    return out


def _chapter_narration(g, kind, slide, heads, facts, per, preset, keyword, prev_tail, log=print, axis="",
                       channel=""):
    """v2.3.39 — 얼짜 챕터 1장면 내레이션 (AI가 못 쓰면 기본 문장으로 안전 대체).

    v2.3.50 — 일상·도시 원리 프리셋이면 전용 규칙·제목·기본 문장을 쓴다.
    """
    text = ""
    _curio = curiosity_mod.is_curiosity_preset(preset)
    _title = (curiosity_mod.chapter_title(kind) if _curio else health_mod.chapter_title(kind))
    if g is not None:
        if _curio:
            _hr = curiosity_mod.script_rules(8.5, topic=str(keyword or ""))
            _nh = curiosity_mod.narration_hint(8.5, topic=str(keyword or ""))
            prompt = _hr + f"""
[영상 제목] {keyword}
[전체 장면 목록] {heads}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 8~9분 미들롤 본편의 얼짜 장면 '{_title}' 내레이션 하나만 쓴다. 약 {per}자(±15%), 문장 4~6개.
화면 실사 컷: {health_mod.slide_text(slide)}
{_nh}
- 반드시 구조 추리(원리) · 숫자·거리·시간 · 흔한 오해 반전 · 예외·한계 중 2가지를 넣는다.
- "~하세요", "~드세요", "권장합니다", "~에 따르면" 같은 설교·교과서 톤은 쓰지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 장면 제목·번호를 읽지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {keyword} | ]
(내레이션)
"""
        else:
            _hr = health_mod.MIDROLL_RULES
            if not helmand_mod.is_health_axis(axis):
                _hr = helmand_mod.script_rules(axis, 8.5, channel=channel) + "\n" + _hr
            _nh = (health_mod.narration_hint(preset, 8.5, topic=str(keyword or ""))
                   if helmand_mod.is_health_axis(axis) else helmand_mod.narration_hint(axis, 8.5))
            prompt = _hr + f"""
[영상 제목] {keyword}
[전체 장면 목록] {heads}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 8~9분 미들롤 본편의 얼짜 챕터 '{_title}' 장면 내레이션 하나만 쓴다. 약 {per}자(±15%), 문장 4~6개.
화면 도표: {health_mod.slide_text(slide)}
{_nh}
- 반드시 원리(왜) · 수치·시간 · 흔한 오해 반박 · 위험 신호(병원·전문의 상담 수준) 중 2가지를 넣는다.
- 뻔한 상투어("물을 많이 마시세요", "꾸준히 운동하세요", "균형 잡힌 식단", "스트레스를 줄이세요")를 반복하지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 장면 제목·번호를 읽지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {keyword} | ]
(내레이션)
"""
        try:
            raw = _ask(g, prompt, max_tokens=int(per * 2.6) + 500, temperature=0.8, want_complete=True)
            got = parse_script(raw)
            if got:
                text = max(got, key=lambda x: len(str(x.get("text") or ""))).get("text") or ""
            if not str(text).strip():
                text = _clean_narration(raw)
        except Exception as ex:
            log("얼짜 챕터(%s) 대본을 받지 못해 기본 문장으로 채웁니다: %s"
                % (_title, str(ex)[:80]))
    text = str(text or "").strip()
    if _curio:
        bad_tone = len(curiosity_mod.tone_hits(text)) >= 2
        if len(text) < 60 or is_cut_sentence(text) or bad_tone:
            text = curiosity_mod.chapter_narration(kind, keyword)
        return text
    if (len(text) < 60 or is_cut_sentence(text)
            or len(health_mod.shallow_advice_hits(text)) >= health_mod.SHALLOW_MIN_HITS):
        text = (health_mod.chapter_narration(kind, keyword, preset) if helmand_mod.is_health_axis(axis)
                else helmand_mod.chapter_narration(kind, keyword, axis))
    return text


def boost_health_midroll(g, plan, scenes, facts, minutes=None, per=None, preset="", keyword="",
                         log=print, should_stop=None, max_chapters=6, axis="", channel=""):
    """v2.3.39 — 8분(480초) 미만 본편: 얼짜 챕터(주의·금기 / 하루 실천 체크리스트 / Q&A)로
    8분 이상을 채운다. 도표 슬라이드 · 대본 장면 · 설계도 장면을 함께 늘려 1:1을 지킨다.

    반환: {"added": n, "kinds": [...], "chars": int, "seconds": float, "midrollReady": bool}
    """
    from collections import deque
    board = plan.setdefault("board", {}) if isinstance(plan, dict) else {}
    slides = board.setdefault("slides", []) if isinstance(board, dict) else []
    pscenes = plan.setdefault("scenes", []) if isinstance(plan, dict) else []
    kw = str(keyword or (plan.get("title") if isinstance(plan, dict) else "") or "").strip()
    per = int(per or 0) or pace_mod.midroll_budget()[1]
    target_chars = pace_mod.midroll_chars_for_sec(pace_mod.MIDROLL_MIN_SEC)   # 480초 = 4,320자
    total_chars = sum(len(str((s or {}).get("text") or "")) for s in (scenes or []))
    missing = health_mod.missing_chapters(slides)
    order = list(missing) or list(health_mod.EXTRA_CHAPTERS)
    queue = deque(order)
    uses = {}
    added, kinds = 0, []
    while queue and added < int(max_chapters) and total_chars < target_chars:
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        kind = queue.popleft()
        idx = len(slides)
        _curio = curiosity_mod.is_curiosity_preset(preset)
        if _curio:
            slide = health_mod.chapter_slide(kind, kw, preset, idx)   # v2.3.50 — 실사 컷 얼짜 장면
        else:
            slide = (health_mod.chapter_slide(kind, kw, preset, idx) if helmand_mod.is_health_axis(axis)
                     else helmand_mod.chapter_slide(kind, kw, axis, idx))
        uses[kind] = uses.get(kind, 0) + 1
        if uses[kind] > 1:
            # 같은 얼짜 챕터가 또 필요할 만큼 짧으면 ② ③ 으로 구분한다
            mark = (" ②", " ③", " ④")[min(2, uses[kind] - 2)]
            slide["title"] = (str(slide.get("title") or health_mod.chapter_title(kind)) + mark)[:30]
        title = str(slide.get("title") or health_mod.chapter_title(kind))
        heads = " / ".join("%d. %s" % (i + 1, (s or {}).get("heading") or "")
                          for i, s in enumerate(scenes or []))
        prev_tail = str((scenes[-1] or {}).get("text") or "") if scenes else ""
        text = _chapter_narration(g, kind, slide, heads, facts, per, preset, kw, prev_tail, log=log, axis=axis,
                                  channel=channel)
        heading = health_mod.slide_heading(slide, idx)
        scenes.append({"no": len(scenes) + 1, "heading": heading, "keyword_ko": kw,
                       "keyword_en": "", "imagePromptEn": "", "shot": "",
                       "text": text, "slide": slide})
        pscenes.append({"no": len(pscenes) + 1, "heading": heading, "keyword_ko": kw,
                        "keyword_en": "", "imagePromptEn": "", "shot": "", "slide": slide,
                        "category": (plan or {}).get("category")})
        slides.append(slide)
        added += 1
        kinds.append(kind)
        total_chars += len(text)
        log("얼짜 챕터 보강 %d: '%s' %d자 추가 → 누적 %d자 (예상 %.0f초)"
            % (added, title, len(text), total_chars, pace_mod.midroll_seconds(total_chars)))
        if not queue and added < int(max_chapters) and total_chars < target_chars:
            queue.extend(list(health_mod.EXTRA_CHAPTERS))
    secs = pace_mod.midroll_seconds(total_chars)
    return {"added": added, "kinds": kinds, "chars": total_chars, "seconds": secs,
            "midrollReady": bool(secs >= float(pace_mod.MIDROLL_MIN_SEC))}


def _deepen_prompt(src, prev_tail, facts, per, preset="", axis="", channel=""):
    """v2.3.39 — 뻔한 상투어만 반복하는 장면 하나를 심화 기준으로 다시 쓰게 하는 지시."""
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.deepen_prompt(src, prev_tail, facts, per)   # v2.3.50
    slide = health_mod.slide_text((src or {}).get("slide") or {})
    _topic = str((src or {}).get("keyword_ko") or "")
    _rules = (health_mod.script_rules(preset, 8.5, topic=_topic) if helmand_mod.is_health_axis(axis)
              else helmand_mod.script_rules(axis, 8.5, channel=channel))
    _rules = _rules + "\n" + helmand_mod.formula_block(axis or "health", 8.5)
    return (_rules + f"""
[이번 장면] {(src or {}).get('no', '')}. {(src or {}).get('heading', '')} — 화면 도표: {slide}
[지금 대본 — 뻔한 상투어만 반복됨]
{str((src or {}).get('text') or '').strip() or '(없음)'}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나를 훨씬 깊이 있는 내레이션으로 다시 쓴다. 약 {per}자(±15%), 문장 3~5개.
- "물을 많이 마시세요", "꾸준히 운동하세요", "균형 잡힌 식단", "스트레스를 줄이세요" 같은 뻔한 조언만 남기지 않는다.
- ① 왜 그렇게 되는지(작동 원리) ② 몇 초·몇 분·몇 %·기준 수치 ③ 흔한 오해를 뒤집는 반전 ④ 병원·전문의 상담 수준의 위험 신호·예외 — 이 중 최소 2가지를 반드시 넣는다.
- 질병 완치·치료 효능을 단정하지 않는다. 모든 문장을 마침표·물음표로 끝낸다. 장면 제목·번호를 읽지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {src.get('keyword_ko', '')} | ]
(내레이션 문장들)
""")


def deepen_health_scenes(g, plan, scenes, facts, per, preset="", report=None, log=print,
                         should_stop=None, limit=6, axis="", channel=""):
    """v2.3.39 — 뻔한 상투어 구간·빈약한 장면을 심화 기준으로 다시 쓴다(최대 limit장면).

    길이가 크게 달라지거나(0.6~1.45배 밖) 잘린 문장·상투어 반복이면 쓰지 않는다.
    반환: 다시 쓴 장면 수
    """
    scenes = scenes if isinstance(scenes, list) else []
    if not scenes or g is None:
        return 0
    rep = report or health_mod.depth_report(scenes)
    picks = [int(x.get("scene") or 0) for x in (rep.get("shallow") or [])]
    if rep.get("missing"):
        # 빠진 요소가 있으면 가장 짧은 장면 2개도 함께 보강한다
        order = sorted(range(len(scenes)), key=lambda i: len(str(scenes[i].get("text") or "")))
        for i in order[:2]:
            if (i + 1) not in picks:
                picks.append(i + 1)
    done = 0
    for no in picks[:max(1, int(limit))]:
        i = int(no) - 1
        if i < 0 or i >= len(scenes):
            continue
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        src = scenes[i]
        old = str(src.get("text") or "")
        prev = str(scenes[i - 1].get("text") or "") if i > 0 else ""
        try:
            prompt = _deepen_prompt(src, prev, facts, per, preset=preset, axis=axis, channel=channel)
            raw = _ask(g, prompt, max_tokens=int(per * 2.6) + 600, temperature=0.8, want_complete=True)
            got = parse_script(raw)
            txt = ""
            if got:
                txt = max(got, key=lambda x: len(str(x.get("text") or ""))).get("text") or ""
            if not str(txt).strip():
                txt = _clean_narration(raw)
        except Exception as ex:
            log("장면 %s 심화 재작성을 건너뜁니다: %s" % (no, str(ex)[:80]))
            continue
        txt = str(txt or "").strip()
        if len(txt) < MIN_SCENE_CHARS or is_cut_sentence(txt):
            continue
        if old and not (len(old) * 0.6 <= len(txt) <= max(len(old) * 1.8, 400)):
            continue
        if len(health_mod.shallow_advice_hits(txt)) >= health_mod.SHALLOW_MIN_HITS:
            continue
        el_new = health_mod.depth_elements(txt)
        el_old = health_mod.depth_elements(old)
        if sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el_new.get(k)) \
                <= sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el_old.get(k)):
            continue                 # 심화 요소가 늘지 않으면 그대로 둔다
        scenes[i] = dict(src, text=txt)
        done += 1
        log("장면 %s(%s)를 심화 기준으로 다시 썼습니다 (%d자 → %d자)"
            % (no, str(src.get("heading") or "")[:14], len(old), len(txt)))
    return done


def deepen_curiosity_scenes(g, plan, scenes, facts, per, log=print, should_stop=None,
                            limit=6, preset=""):
    """v2.3.50 — 일상·도시 원리: 구조 추리·숫자·반전·예외가 얇거나 톤이 어긋난 장면을 다시 쓴다.

    길이가 크게 달라지거나(0.6~1.45배 밖) 잘린 문장·건강/설교 톤이면 쓰지 않는다. 반환: 다시 쓴 장면 수
    """
    scenes = scenes if isinstance(scenes, list) else []
    if not scenes or g is None:
        return 0
    rep = curiosity_mod.depth_report(scenes)
    picks = [int(x.get("scene") or 0) for x in (rep.get("shallow") or [])]
    if rep.get("missing"):
        order = sorted(range(len(scenes)), key=lambda i: len(str(scenes[i].get("text") or "")))
        for i in order[:2]:
            if (i + 1) not in picks:
                picks.append(i + 1)
    done = 0
    for no in picks[:max(1, int(limit))]:
        i = int(no) - 1
        if i < 0 or i >= len(scenes):
            continue
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        src = scenes[i]
        old = str(src.get("text") or "")
        prev = str(scenes[i - 1].get("text") or "") if i > 0 else ""
        try:
            prompt = _deepen_prompt(src, prev, facts, per, preset=curiosity_mod.PRESET)
            raw = _ask(g, prompt, max_tokens=int(per * 2.6) + 600, temperature=0.8, want_complete=True)
            got = parse_script(raw)
            txt = ""
            if got:
                txt = max(got, key=lambda x: len(str(x.get("text") or ""))).get("text") or ""
            if not str(txt).strip():
                txt = _clean_narration(raw)
        except Exception as ex:
            log("장면 %s 일상·도시 원리 재작성을 건너뜁니다: %s" % (no, str(ex)[:80]))
            continue
        txt = str(txt or "").strip()
        if len(txt) < MIN_SCENE_CHARS or is_cut_sentence(txt):
            continue
        if old and not (len(old) * 0.6 <= len(txt) <= max(len(old) * 1.8, 400)):
            continue
        if len(curiosity_mod.tone_hits(txt)) >= 2:
            continue
        el_new = curiosity_mod.depth_elements(txt)
        el_old = curiosity_mod.depth_elements(old)
        if sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el_new.get(k)) \
                <= sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el_old.get(k)):
            continue
        scenes[i] = dict(src, text=txt)
        done += 1
        log("장면 %s(%s)를 일상·도시 원리 기준으로 다시 썼습니다 (%d자 → %d자)"
            % (no, str(src.get("heading") or "")[:14], len(old), len(txt)))
    return done


def _repair_prompt(src, prev_tail, facts, chars_per_scene, mode, preset):
    _topic = str((src or {}).get("keyword_ko") or "")
    head = story_mod.script_rules(mode, preset, topic=_topic) if story_mod.has_presets(mode) else STYLE
    ko = src.get("keyword_ko") or ""
    en = src.get("keyword_en") or ""
    if story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset):
        # v2.3.50 — 일상·도시 원리 장면 다시 쓰기
        slide = health_mod.slide_text(src.get("slide") or {})
        return head + f"""
[이번 장면] {src.get('no', '')}. {src.get('heading', '')} — 화면 실사 컷: {slide}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나의 내레이션만 다시 쓴다. 약 {chars_per_scene}자(±15%), 문장 2~4개.
{health_mod.narration_hint(preset, topic=_topic)}
- 화면 실사 컷의 사물·숫자를 말로 풀어 주고, 장면 제목·번호를 읽지 않는다.
- "~하세요", "~드세요", "~에 따르면" 같은 설교·교과서 톤은 쓰지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 단어 중간에서 자르지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {ko} | {en}]
(내레이션 문장들)
"""
    if story_mod.is_health(mode):
        slide = health_mod.slide_text(src.get("slide") or {})
        _num = ("- 화면 도표의 숫자·자세 이름·루틴을 말로 풀어 준다. 장면 제목·번호를 읽지 않는다."
                if health_mod.is_exercise_topic(_topic) else
                "- 화면 도표의 숫자·항목 이름·기준을 말로 풀어 준다. 장면 제목·번호를 읽지 않는다.")
        return head + f"""
[이번 장면] {src.get('no', '')}. {src.get('heading', '')} — 화면 도표: {slide}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나의 내레이션만 다시 쓴다. 약 {chars_per_scene}자(±15%), 문장 2~4개.
{health_mod.narration_hint(preset, topic=_topic)}
{_num}
- 모든 문장을 마침표·물음표로 끝낸다. 단어 중간에서 자르지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {ko} | {en}]
(내레이션 문장들)
"""
    if story_mod.is_essay(mode):
        return head + f"""
[이번 장면] {src.get('no', '')}. {src.get('heading', '')} — 화면 챕터: {src.get('chapter_label') or ''}
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나의 교양·철학 만화 정리 내레이션만 다시 쓴다. 약 {chars_per_scene}자(±15%), 문장 2~4개.
{essay_mod.narration_hint(preset)}
- 이 챕터(관점) 하나만 차분히 풀어 준다. 어느 관점도 조롱·비난하지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 단어 중간에서 자르지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: {ko} | {en}]
(내레이션 문장들)
"""
    return head + ALGO_RULES + talk_block(mode) + f"""
[이번 장면] {src.get('no', '')}. {src.get('heading', '')} (검색어: {ko} | {en})
[앞 장면 끝부분] {(str(prev_tail or ''))[-200:] or "(없음)"}
[자료]
{facts}

[임무] 이 장면 하나의 내레이션만 다시 쓴다. 약 {chars_per_scene}자(±15%), 문장 2~4개.
- 앞 장면에서 이어지게 시작하고, 모든 문장을 마침표·물음표로 끝낸다. 단어 중간에서 자르지 않는다.
- 장면 제목·번호를 읽지 않는다. 감각 묘사 하나를 넣는다.
- 설명보다 말이 앞선다 — 큰따옴표("…") 대사나 독백을 한 번 넣는다.

[출력 형식] 정확히 이 형식만.
[장면: {ko} | {en}]
(내레이션 문장들)
"""


def repair_cut_scenes(g, plan, scenes, facts, chars_per_scene, log=print, should_stop=None,
                      mode="", preset="", extra_rules="", ask_one=None, limit=10):
    """문장이 중간에 끊긴 장면을 하나씩 다시 써서 갈아 끼운다 (v2.3.3)."""
    scenes = list(scenes or [])
    bad = [i for i, s in enumerate(scenes) if is_cut_sentence(s.get("text"))]
    if not bad:
        return scenes
    log("문장이 중간에 끊긴 장면 %d개를 다시 씁니다 (%s)"
        % (len(bad), ", ".join(str(i + 1) for i in bad[:6])))
    for i in bad[:limit]:
        if should_stop and should_stop():
            raise InterruptedError("사용자가 중지했습니다")
        src = scenes[i]
        prev = scenes[i - 1].get("text", "") if i > 0 else ""
        text = ""
        if ask_one:
            try:
                text = ask_one(src, 0, prev)
            except Exception as ex:
                log("장면 %d 다시 쓰기 실패: %s" % (i + 1, str(ex)[:80]))
        if not text or is_cut_sentence(text) or len(text.strip()) < MIN_SCENE_CHARS:
            try:
                prompt = _repair_prompt(src, prev, facts, chars_per_scene, mode, preset)
                txt = _ask(g, prompt, max_tokens=int(chars_per_scene * 2.4) + 700,
                           temperature=0.8, want_complete=True)
                got = parse_script(txt)
                text = (max(got, key=lambda x: len(x.get("text") or ""))["text"]
                        if got else _clean_narration(txt))
            except Exception as ex:
                log("장면 %d 다시 쓰기 실패: %s" % (i + 1, str(ex)[:80]))
                text = ""
        if text and not is_cut_sentence(text) and len(text.strip()) >= MIN_SCENE_CHARS:
            scenes[i] = dict(src, text=text.strip())
            log("장면 %d 다시 씀 (%d자)" % (i + 1, len(text.strip())))
    return scenes


MARK = re.compile(r"^\s*[\[\(]\s*장면\s*[:：]?\s*(.+?)\s*[\]\)]\s*$")

# 낭독체 보고서 냄새가 나는 표현 — 대본 점검에만 쓰고 고쳐 쓰지는 않는다
REPORT_PHRASES = ("에 따르면", "로 알려져 있다", "이러한 이유로", "따라서", "즉,", "또한",
                  "지금부터", "알아보겠습니다", "살펴보겠습니다", "충격적입니다", "놀랍게도",
                  "여러분")
SENSORY_WORDS = ("냄새", "소리", "바람", "볕", "빛", "온기", "추위", "먼지", "김",
                 "습기", "불빛", "어둠", "달빛", "햇살", "비린", "타는 냄새", "쇠")


def narration_report(scenes):
    """대본이 말하듯 읽히는지 간단 점검 — 숫자만 돌려주고 문장을 고쳐 쓰지는 않는다."""
    texts = [str(s.get("text") or "") for s in (scenes or [])]
    sents = []
    for t in texts:
        sents += [x for x in re.split(r"(?<=[.!?。…])\s+", t.strip()) if x]
    long_sents = [s for s in sents if len(s) > 45]
    banned = sum(1 for t in texts for p in REPORT_PHRASES if p in t)
    sensory = sum(1 for t in texts if any(w in t for w in SENSORY_WORDS))
    avg = round(sum(len(s) for s in sents) / len(sents), 1) if sents else 0.0
    att = attribution_report("\n".join(texts))
    dlg = dialogue_stats(scenes)
    ai = sum(1 for t in texts for p in AI_TELL if p in t)
    return {"scenes": len(texts), "sentences": len(sents), "avgLen": avg,
            "longSentences": len(long_sents), "banned": banned, "sensory": sensory,
            "dialogueLines": dlg["lines"], "dialogueScenes": dlg["scenesWithDialogue"],
            "dialogueRatio": dlg["ratio"], "aiTell": ai,
            "recordMarkers": att["record"], "behindMarkers": att["behind"],
            "attributionSeparated": att["separated"]}


def report_text(rep):
    """로그·화면에 한 줄로."""
    rep = rep or {}
    out = ("대본 점검: 문장 %d개 · 평균 %.0f자 · 45자 초과 %d개 · 상투어 %d개 · 감각 묘사 %d/%d장면"
           % (rep.get("sentences", 0), rep.get("avgLen", 0), rep.get("longSentences", 0),
              rep.get("banned", 0), rep.get("sensory", 0), rep.get("scenes", 0)))
    if rep.get("recordMarkers") is not None:
        out += (" · 기록 %d / 해설 %d" % (rep.get("recordMarkers", 0), rep.get("behindMarkers", 0)))
    if rep.get("dialogueLines") is not None:
        out += (" · 대사 %d줄(%d/%d장면 · %.0f%%) · AI 상투어 %d개"
                % (rep.get("dialogueLines", 0), rep.get("dialogueScenes", 0),
                   rep.get("scenes", 0), float(rep.get("dialogueRatio") or 0) * 100,
                   rep.get("aiTell", 0)))
    return out


def parse_script(text):
    """'[장면: 한글 | English]' 마커로 내레이션을 나눈다."""
    out = []
    cur = None
    for raw in (text or "").splitlines():
        line = raw.rstrip()
        m = MARK.match(line)
        if m:
            if cur and len(cur["text"].strip()) > 10:
                out.append(cur)
            inside = m.group(1)
            parts = [p.strip() for p in re.split(r"[|｜/]", inside)]
            ko = parts[0] if parts else ""
            en = parts[1] if len(parts) > 1 else ""
            cur = {"keyword_ko": ko[:60], "keyword_en": en[:80], "text": ""}
        else:
            if cur is not None:
                cur["text"] += line + "\n"
    if cur and len(cur["text"].strip()) > 10:
        out.append(cur)
    res = []
    for i, s in enumerate(out):
        t = _clean_narration(s["text"])
        if t:
            res.append({"no": i + 1, "heading": "", "keyword_ko": s["keyword_ko"],
                        "keyword_en": s["keyword_en"], "text": t})
    return res


def script_to_text(plan, scenes):
    """저장·편집용 대본 문자열."""
    title = plan.get("title") or ""
    lines = ["# %s" % title, ""]
    if plan.get("hook"):
        lines += ["(후킹) " + plan["hook"], ""]
    for s in scenes:
        lines.append("[장면: %s | %s]" % (s.get("keyword_ko", ""), s.get("keyword_en", "")))
        if s.get("pointLabel"):
            lines.append("  (노란 배지) %s%s" % (
                s.get("pointLabel"), (" · 챕터: " + s["chapter"]) if s.get("chapter") else ""))
        card = s.get("summaryCard") if isinstance(s.get("summaryCard"), dict) else None
        if card and card.get("items"):
            lines.append("  (요약카드: %s) %s" % (
                card.get("title") or "정리",
                " / ".join("%d. %s" % (k, it) for k, it in enumerate(card.get("items") or [], 1))))
        lines.append(s["text"].strip())
        lines.append("")
    return "\n".join(lines).strip() + "\n"


# ------------------------------------------------------------------ 유튜브 메타
def yt_meta(g, title, scenes, pages, minutes):
    body = "\n".join(s["text"] for s in scenes)[:9000]
    prompt = f"""역사 다큐 유튜브 영상의 업로드 정보를 만든다.
[제목(가제)] {title}
[길이] 약 {minutes}분
[대본 앞부분]
{body}

[출력] JSON만.
{{"titles": ["클릭률 높은 제목 5개 (각 30자 이내, 자극적이되 낚시 금지)"],
 "description": "설명 3~5문장. 첫 문장은 궁금증 유발. 마지막에 시청자 참여 유도 한 문장.",
 "hashtags": ["#역사", "#다큐", "..."]}}
"""
    try:
        d = _extract_json(g.generate(prompt, max_tokens=1400, temperature=0.9, json_mode=True))
        return {"titles": [topics_mod.guard_title(t, 60) for t in d.get("titles", [])
                           if str(t).strip()][:5],
                "description": str(d.get("description") or "").strip(),
                "hashtags": [h.strip() for h in d.get("hashtags", []) if h.strip()][:10]}
    except Exception:
        first = scenes[0]["text"][:120] if scenes else ""
        return {"titles": [title], "description": first, "hashtags": ["#역사", "#다큐", "#역사를읽다"]}


def suggest_topics(keys, count=5, exclude=None, log=print, category=None):
    """새 역사 미스터리 주제 (Gemini). 실패하면 내장 목록에서 고른다.

    category를 주면 그 분야에서만 고르고, 비우면 최근에 덜 다룬 분야부터 돌린다.
    v2.2.3 — 프롬프트에서 특정 작품·도시 예시를 뺀다. 모델이 예시를 그대로 베끼면
    "박경리 토지"만 반복 선택된다. 대신 회차마다 무작위 시대·분야 힌트를 주고,
    최근 추천·실패 기록(.history_topics)을 빼고 고르게 한다.
    """
    exclude = [str(x) for x in (exclude or []) if str(x or "").strip()]
    cat = str(category or "").strip()
    if cat and not topics_mod.is_category(cat):
        cat = ""
    # 최근에 추천했거나 만들다 실패한 주제는 다시 고르지 않는다
    for t in topics_mod.topic_memory_titles(60):
        if t not in exclude:
            exclude.append(t)
    if cat:
        mix = "이번 주제는 반드시 '%s' 분야에서만 고른다." % topics_mod.CATEGORY_LABEL[cat]
    else:
        mix = ("분야를 고루 섞되 최근에 덜 다룬 분야를 먼저 고른다. 분야: "
               + " · ".join(c["label"] for c in topics_mod.CATEGORIES))
    case_rule = ""
    if topics_mod.is_case(cat):
        case_rule = ("\n - 실제로 일어난 한국 근대·현대의 사건·재난·미제 사건만 고른다. 공식 조사보고서·법원 판결·"
                     "당시 보도로 확인 가능한 것만 쓰고, 확인되지 않은 의혹이나 용의자 지목은 하지 않는다."
                     "\n - 잔혹·선정적 표현 없이, 기록과 질문으로 승부하는 제목을 쓴다.")
    hints = topics_mod.pick_hints()
    try:
        g = Gemini(keys, log=lambda *_: None)
        prompt = ("""한국 유튜브 '잡학다식한 만물상' 스타일 30분 스토리텔링 채널의 기획자다. 시청자가 클릭하지 않고 못 배기는 주제 %d개를 고른다.
조건: %s
 - 사건 중심: 추상 개념·시대 요약·사소한 일화·유물 한 점 소개가 아니라, 역사의 흐름을 바꾼 굵직한 사건과 전환점을 고른다.
   (전쟁·침략·정변·조약·대개혁·대재난처럼 사람이 죽고 살고 나라가 뒤집힌 순간. 30분을 채울 서사가 굵어야 한다)
 - 사건의 안에서 갈린 인물의 선택과 이해관계(권력·돈·배신·충성)가 드러나는 사건을 우선한다.
 - 역사: 사건·인물·유물 중심, 교과서에서 못 들은 반전
 - 대하소설·명작: 30분에 풀어낼 만한 한국 장편 명작 한 편 (원문 인용 없이 재해설 전제)
 - 도시사: 지명과 사람 냄새가 나는 도시 이야기
 - 사건·미스터리: 개항기·일제강점기·해방·6·25부터 1960~2000년대까지 한국의 실제 사건·재난·미제 사건 (공식 기록 기반 다큐 톤)%s

[이번 회차 — 반복 금지]
 - 참고 취향: %s 시기 · %s 쪽 소재를 우선 고려한다. (더 좋은 소재가 있으면 다른 시기·분야여도 된다)
 - 회차 난수 %d. 위 취향과 무관하게 늘 나오는 단골 소재는 피한다.
 - %d개는 서로 다른 시대·분야·지역이어야 한다. 같은 작품·같은 사건의 다른 편은 넣지 않는다.
 - 널리 알려진 작품·도시·인물을 또 고르지 않는다. 위 '이미 쓴 주제'에 있는 것은 절대 쓰지 않는다.
 - 이 지시문에 특정 작품명·지명이 예시로 없다는 점을 기억한다. 스스로 새로운 소재를 찾아라.
한 줄 후킹 포함. 작품·도시·인물 이름은 실제로 존재하는 것으로만.
이미 쓴 주제(제외): %s

JSON만: {"topics":[{"title":"20자 이내","hook":"궁금증을 자극하는 한 줄","keys":["검색용 핵심어 2~4개"]}]}
- keys는 위키백과·나무위키에서 실제로 검색될 짧은 고유명사·지명·인물명으로 쓴다.
""" % (count, mix, case_rule, hints["era"], hints["field"], hints["seed"], count,
               ", ".join(exclude[:60]) or "(없음)"))
        d = _extract_json(g.generate(prompt, max_tokens=900, temperature=1.05, json_mode=True))
        items = [{"title": str(x.get("title", "")).strip(), "hook": str(x.get("hook", "")).strip(),
                  "keys": [str(k).strip() for k in (x.get("keys") or x.get("keywords") or [])
                           if str(k).strip()][:4]}
                 for x in d.get("topics", []) if str(x.get("title", "")).strip()]
        # 같은 응답 안의 중복 제거
        seen, uniq = set(), []
        for it in items:
            k = topics_mod.norm_title(it["title"])
            if not k or k in seen:
                continue
            seen.add(k)
            uniq.append(it)
        items = uniq
        for it in items:
            if not it["keys"]:
                it["keys"] = sources_mod.split_keywords(it["title"], 4)
        if items:
            topics_mod.remember_topics([it["title"] for it in items], "suggested")
            return items[:count]
    except Exception as ex:
        log("주제 추천 실패: %s" % str(ex)[:100])
    import random
    if cat:
        pool = [t for t in topics_mod.pool(cat) if t["title"] not in exclude]
        random.shuffle(pool)
    else:
        pool = [t for t in topics_mod.ordered_pool(exclude) if t["title"] not in exclude]
    return [{"title": t["title"], "hook": t["hook"], "category": t.get("category", ""),
             "keys": sources_mod.split_keywords(t["title"], 4)}
            for t in pool[:count]]
