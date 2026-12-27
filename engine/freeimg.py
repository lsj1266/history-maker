# -*- coding: utf-8 -*-
"""v2.3.14 — 0원 고화질 그림 1순위 (Z-Image-Turbo · Qwen-Image, Hugging Face Space).

성재님 2026-12-16: "무료로 그 정도 수준 만드는 방법 찾아" · "0원 최고품질로 한 번 만들어봐"
  · 지금까지 0원 그림은 FLUX.1-schnell(Hugging Face) → Pollinations 순이었다.
  · 2026-12 기준 무료로 더 나은 결과를 주는 모델:
       ① Tongyi-MAI **Z-Image-Turbo** (6B · 8스텝 · rapidd 1~5초/장)
       ② **Qwen-Image** (Alibaba · 긴 프롬프트·글자·구도 안정)
    둘 다 공식 Space 가 ZeroGPU 무료 등급으로 돌아간다(토큰 필요 · 0원).
  · Space 는 /gradio_api/info 로 인자 이름을 먼저 읽어 그 이름에 맞춰 보낸다
    (Space 마다 prompt/height/width/steps/resolution/aspect_ratio 이름이 다르다).
  · 한 Space 가 오류·대기·한도로 막히면 30분 동안 건너뛰고 다음 Space 로 넘어간다.
    다 막히면 부르는 쪽(engine/images.py)이 FLUX.1-schnell → Pollinations 로 채운다.
"""
import json
import re
import time
import urllib.error
import urllib.request
import uuid

UA = "HistoryMaker/2.3.14 (python-urllib)"

# 1순위 Z-Image-Turbo → Qwen-Image (검증: 2026-12-16 이 환경에서 Z-Image 1280x720 1장 4.6초)
SPACES = (
    {"id": "mrfakename/Z-Image-Turbo", "api": "generate_image", "kind": "zimage",
     "label": "Z-Image-Turbo"},
    {"id": "laruss5/Z-Image-Turbo", "api": "generate_image", "kind": "zimage",
     "label": "Z-Image-Turbo (2)"},
    {"id": "Qwen/Qwen-Image", "api": "infer", "kind": "qwen", "label": "Qwen-Image"},
)
# Space 마다 16:9 로 쓸 해상도 (없으면 width/height 슬라이더로)
W, H = 1280, 720
STEPS = {"zimage": 8, "qwen": 20}
TIMEOUT = 150          # 한 장 기다리는 시간
TRIES = 2              # Space 하나당 시도
DEAD_SEC = 1800.0      # 막힌 Space 는 30분 쉰다
DEAD_LONG = 6 * 3600.0  # ZeroGPU 하루 한도("You have exceeded your ZeroGPU runs limit")는 6시간 쉰다

_INFO = {}             # space id → /gradio_api/info (프로세스 안에서 한 번만)
_DEAD = {}             # space id → 다시 시도할 시각


class FreeHDError(RuntimeError):
    def __init__(self, message, status=0, fatal=False):
        RuntimeError.__init__(self, message)
        self.status = int(status or 0)
        self.fatal = bool(fatal)


def base_url(space_id):
    return "https://" + str(space_id).replace("/", "-").replace("_", "-").lower() + ".hf.space"


def _headers(token, extra=None):
    h = {"User-Agent": UA}
    tok = str(token or "").strip()
    if tok:
        h["Authorization"] = "Bearer " + tok
    h.update(extra or {})
    return h


def _get_json(url, token, timeout=25):
    req = urllib.request.Request(url, headers=_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as ex:
        body = ""
        try:
            body = ex.read()[:300].decode("utf-8", "replace")
        except Exception:
            pass
        raise FreeHDError("Space 정보를 읽지 못했습니다 (%d) %s" % (ex.code, body[:120]),
                          status=ex.code, fatal=ex.code in (401, 403, 404))
    except Exception as ex:
        raise FreeHDError("Space 에 연결하지 못했습니다 (%s)" % str(ex)[:120])


def info(space, token):
    """지금 Space 가 받는 인자 이름·기본값 (한 번만 읽고 기억)."""
    sid = space["id"]
    if sid in _INFO:
        return _INFO[sid]
    d = _get_json(base_url(sid) + "/gradio_api/info", token)
    _INFO[sid] = d or {}
    return _INFO[sid]


def endpoint(space, token):
    """/gradio_api/info 에서 그림을 그리는 api 이름과 인자 목록."""
    d = info(space, token)
    named = (d or {}).get("named_endpoints") or {}
    want = space.get("api") or ""
    if want in named:
        return want, named[want].get("parameters") or []
    # 이름이 바뀌었으면 prompt 를 받는 첫 엔드포인트
    for name, v in named.items():
        params = v.get("parameters") or []
        if any((p.get("parameter_name") or "").lower() in ("prompt", "text") for p in params):
            return name, params
    raise FreeHDError("그림 엔드포인트를 찾지 못했습니다 (%s)" % sid, fatal=True)


def _pick_ratio(values):
    """16:9 에 가장 가까운 선택지."""
    best, best_diff = "", 99.0
    for v in values or []:
        txt = str(v)
        m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", txt)
        if m:
            w, h = float(m.group(1)), float(m.group(2))
            diff = abs(w / h - 16 / 9.0)
            if diff < best_diff:
                best, best_diff = txt, diff
            continue
        if "16:9" in txt or "16 : 9" in txt:
            return txt
    return best


def build_data(params, prompt, seed=0, width=W, height=H, steps=8, negative=""):
    """Space 인자 이름에 맞춰 값을 채운다 (모르는 인자는 Space 기본값)."""
    data = []
    for p in params or []:
        name = (p.get("parameter_name") or "").lower()
        enum = (p.get("type") or {}).get("enum") if isinstance(p.get("type"), dict) else None
        if name in ("prompt", "text", "input_prompt", "instruction"):
            v = prompt
        elif name in ("negative_prompt", "negative"):
            v = negative
        elif name == "height":
            v = int(height)
        elif name == "width":
            v = int(width)
        elif name in ("num_inference_steps", "steps", "num_steps", "inference_steps"):
            v = int(steps)
        elif name in ("guidance_scale", "cfg_scale", "true_cfg_scale"):
            v = 4.0
        elif name == "seed":
            v = int(seed or 0)
        elif name in ("randomize_seed", "random_seed", "randomize"):
            v = not bool(seed)
        elif name == "resolution":
            v = _pick_ratio(enum) or "1280x720 ( 16:9 )"
        elif name == "aspect_ratio":
            v = _pick_ratio(enum) or "16:9"
        elif name == "prompt_enhance":
            v = False
        elif name in ("shift", "time_shift"):
            v = 3.0
        else:
            v = p.get("parameter_default")
        data.append(v)
    return data


def submit(space, api, data, token):
    body = json.dumps({"data": data, "session_hash": uuid.uuid4().hex[:11]}).encode("utf-8")
    req = urllib.request.Request(base_url(space["id"]) + "/gradio_api/call/" + api, data=body,
                                 method="POST", headers=_headers(token,
                                                                 {"Content-Type": "application/json"}))
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as ex:
        # 404 는 Space 가 자다가 깨어날 때도 나온다 — 바로 버리지 않고 한 번 더 본다
        raise FreeHDError("Space 접수 실패 (%d)" % ex.code, status=ex.code,
                          fatal=ex.code in (401, 403, 410))
    eid = str((d or {}).get("event_id") or "").strip()
    if not eid:
        raise FreeHDError("Space 가 event_id 를 주지 않았습니다")
    return eid


def _file_url(node):
    if isinstance(node, dict):
        url = node.get("url") or ""
        if url:
            return url
        path = node.get("path") or ""
        if path:
            return path
    elif isinstance(node, str) and node.startswith("http"):
        return node
    return ""


def poll(space, api, event_id, token, timeout=TIMEOUT):
    url = base_url(space["id"]) + "/gradio_api/call/" + api + "/" + event_id
    req = urllib.request.Request(url, headers=_headers(token))
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as ex:
        raise FreeHDError("Space 진행 상태를 읽지 못했습니다 (%d)" % ex.code, status=ex.code)
    event = ""
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
            if not line:
                continue
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
                continue
            if not line.startswith("data:"):
                continue
            payload = line.split(":", 1)[1].strip()
            if event == "error":
                msg = re.sub(r"\s+", " ", payload)[:160]
                low = msg.lower()
                raise FreeHDError("Space 오류: " + msg,
                                  status=503, fatal=("quota" in low or "exceeded" in low))
            if event not in ("complete", ""):
                continue
            try:
                arr = json.loads(payload)
            except Exception:
                continue
            for item in (arr if isinstance(arr, list) else [arr]):
                u = _file_url(item)
                if u:
                    if u.startswith("/"):
                        u = base_url(space["id"]) + "/gradio_api/file=" + u.lstrip("/")
                    return u
    raise FreeHDError("Space 가 그림 주소를 주지 않았습니다 (event=%s)" % (event or "없음"))


def download(url, token, timeout=60):
    req = urllib.request.Request(url, headers=_headers(token))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        ctype = (r.headers.get("Content-Type") or "").lower()
        raw = r.read()
    if not raw:
        raise FreeHDError("그림이 비어 있습니다")
    if ctype and not (ctype.startswith("image/") or ctype == "application/octet-stream"):
        raise FreeHDError("그림이 아닌 응답(%s)" % ctype)
    return raw


def alive_spaces(now=None):
    now = time.time() if now is None else now
    return [s for s in SPACES if _DEAD.get(s["id"], 0) <= now]


def generate_raw(prompt, token, seed=0, log=None, should_stop=None, spaces=None, negative="",
                 allow_anonymous=False):
    """그림 1장(원본 바이트) — 되는 Space 를 찾아 끝까지 시도한다.

    v2.3.52 — negative 를 주면 Space 가 negative_prompt/negative 인자를 받을 때 함께 넘긴다
    (일상·도시 원리 AI 설명 그림의 글자·라벨 금지용 · 기본값 ""이면 기존 동작 그대로).
    allow_anonymous=True 면 토큰이 없어도 공개 Space 를 익명으로 한 번 시도한다(0원 · 설명 그림 전용).
    """
    log = log or (lambda *_: None)
    if not str(token or "").strip() and not allow_anonymous:
        raise FreeHDError("Hugging Face 토큰이 없습니다", fatal=True)
    last = None
    for space in (spaces if spaces is not None else alive_spaces()):
        if should_stop and should_stop():
            return b""
        label = space.get("label") or space["id"]
        for attempt in range(TRIES):
            try:
                api, params = endpoint(space, token)
                data = build_data(params, prompt, seed=seed, steps=STEPS.get(space["kind"], 8),
                                  negative=negative)
                eid = submit(space, api, data, token)
                url = poll(space, api, eid, token)
                raw = download(url, token)
                if raw[:4] == b"\x89PNG" or raw[:2] == b"\xff\xd8":
                    return raw
                raise FreeHDError("그림 형식이 아닙니다 (%d bytes)" % len(raw))
            except FreeHDError as ex:
                last = ex
                low = str(ex).lower()
                if "exceeded" in low or "quota" in low:
                    # 무료 GPU 하루 한도 — 30분 뒤에 다시 걸어도 그대로다 (6시간 쉬고 FLUX·Pollinations 로)
                    _DEAD[space["id"]] = time.time() + DEAD_LONG
                    log("무료 GPU 한도가 찼습니다 (%s) — FLUX·Pollinations 로 이어 그립니다 (0원)" % label)
                    break
                if ex.fatal:
                    _DEAD[space["id"]] = time.time() + DEAD_SEC
                    log("%s 사용할 수 없음 (%s) — 다음 무료 고화질로" % (label, str(ex)[:80]))
                    break
                wait = 4.0 * (attempt + 1)
                log("%s 혼잡 (%s) — %.0f초 뒤 다시" % (label, str(ex)[:70], wait))
                if not _sleep(wait, should_stop):
                    return b""
            except Exception as ex:
                last = FreeHDError(str(ex)[:160])
                log("%s 실패 (%s)" % (label, str(ex)[:80]))
                if not _sleep(2.0 * (attempt + 1), should_stop):
                    return b""
    if last:
        raise last
    raise FreeHDError("무료 고화질 Space 가 모두 막혀 있습니다")


def _sleep(sec, should_stop=None):
    end = time.time() + max(0.0, float(sec))
    while time.time() < end:
        if should_stop and should_stop():
            return False
        time.sleep(min(0.5, max(0.0, end - time.time())))
    return True


def status(token=None):
    """화면·로그용 — 어떤 Space 를 1순위로 쓰는지."""
    spaces = alive_spaces()
    return {"token": bool(str(token or "").strip()),
            "primary": (spaces[0]["label"] if spaces else ""),
            "chain": [s["label"] for s in spaces],
            "fallback": ["FLUX.1-schnell", "Pollinations"]}
