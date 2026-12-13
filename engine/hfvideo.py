# -*- coding: utf-8 -*-
"""v2.3.1 — 🤗 무료 AI 움직임 (Wan 2.2 Image-to-Video, Hugging Face Space).

앞 1~3장 '훅' 장면만 살짝 움직이게 만든다(0원 · Hugging Face 토큰 필요).
 · 검증된 경로(2026-12): upsampler-wan-2-2-14b-image-to-video.hf.space 의 Gradio API
     1) POST /gradio_api/upload (multipart files) → ["/tmp/gradio/..."]
     2) POST /gradio_api/call/generate_video → event_id
     3) GET  /gradio_api/call/generate_video/{event_id} (SSE) → event: complete → data[0].url
     4) GET  {url} → mp4
 · 잔상 방지: steps 6 + "static camera, locked background, subtle natural character motion" 프롬프트
 · ZeroGPU 하루 한도·오류·시간 초과면 조용히 {} 를 돌려주고, 부르는 쪽이 기존
   정지 이미지 + Ken Burns 로 그대로 진행한다(제작 실패로 번지지 않는다).
"""
import json
import os
import re
import urllib.error
import urllib.request
import uuid

from .util import ensure_dir

HF_SPACE = "https://upsampler-wan-2-2-14b-image-to-video.hf.space"
UPLOAD_URL = HF_SPACE + "/gradio_api/upload"
CALL_URL = HF_SPACE + "/gradio_api/call/generate_video"
UA = "HistoryMaker/2.3.1"

MAX_SCENES = 3                 # 무료 ZeroGPU 보호 — 앞 3장만
STEPS = 6                      # 6 이상이어야 잔상이 줄어든다(검증값)
DURATION_FRAMES = 3
TIMEOUT = 600                  # 한 장면 최대 10분
TOTAL_BUDGET = 15 * 60         # 전체 움직임 작업 예산(초)
MOTION_PROMPT = ("static camera, locked background, subtle natural character motion only "
                 "(blinking eyes, slight head nod, breathing), no camera pan")
NEGATIVE = ("blurry, ghosting, afterimage, camera shake, distorted, deformed, watermark")


class HFVideoError(RuntimeError):
    def __init__(self, message, fatal=False, status=0):
        RuntimeError.__init__(self, message)
        self.fatal = bool(fatal)
        self.status = int(status or 0)


def _headers(token, extra=None):
    h = {"Authorization": "Bearer " + str(token or "").strip(), "User-Agent": UA}
    h.update(extra or {})
    return h


def motion_data(uploaded_path, prompt=MOTION_PROMPT):
    """generate_video 인자 — 검증된 순서 그대로."""
    return [{"path": str(uploaded_path), "meta": {"_type": "gradio.FileData"}},
            prompt, STEPS, NEGATIVE, DURATION_FRAMES, 1.0, 1.0, 0, True, None]


def upload_payload(path):
    """multipart 본문 — Gradio upload 는 files 필드 하나를 받는다."""
    name = os.path.basename(path)
    ctype = "image/png" if name.lower().endswith(".png") else "image/jpeg"
    with open(path, "rb") as f:
        raw = f.read()
    boundary = "----HistoryMaker" + uuid.uuid4().hex
    body = b"".join([
        ("--%s\r\n" % boundary).encode(),
        ('Content-Disposition: form-data; name="files"; filename="%s"\r\n' % name).encode(),
        ("Content-Type: %s\r\n\r\n" % ctype).encode(),
        raw, b"\r\n",
        ("--%s--\r\n" % boundary).encode(),
    ])
    return body, "multipart/form-data; boundary=" + boundary


def _json_or_error(req, timeout):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as ex:
        body = ""
        try:
            body = ex.read()[:400].decode("utf-8", "replace")
        except Exception:
            pass
        if ex.code in (401, 403):
            raise HFVideoError("Hugging Face 토큰 권한이 없습니다 (%d)" % ex.code,
                               fatal=True, status=ex.code)
        if ex.code in (402, 429, 503):
            raise HFVideoError("Hugging Face Space가 붐빕니다 (%d)" % ex.code, status=ex.code)
        raise HFVideoError("Hugging Face 오류 (%d) %s" % (ex.code, re.sub(r"\s+", " ", body)[:150]),
                           fatal=ex.code in (400, 404, 410, 422), status=ex.code)


def upload_image(path, token, timeout=120):
    """1단계 — 그림을 Space 에 올리고 서버 경로(/tmp/gradio/...)를 받는다."""
    body, ctype = upload_payload(path)
    req = urllib.request.Request(UPLOAD_URL, data=body, method="POST",
                                 headers=_headers(token, {"Content-Type": ctype}))
    d = _json_or_error(req, timeout)
    if isinstance(d, list) and d:
        first = d[0]
        if isinstance(first, str):
            return first
        if isinstance(first, dict):
            return first.get("path") or ""
    if isinstance(d, dict):
        for key in ("files", "path", "name"):
            v = d.get(key)
            if isinstance(v, list) and v:
                return v[0] if isinstance(v[0], str) else v[0].get("path", "")
            if isinstance(v, str):
                return v
    raise HFVideoError("Hugging Face 업로드 응답을 읽지 못했습니다: %s" % str(d)[:150])


def submit(uploaded_path, token, prompt=MOTION_PROMPT, timeout=120):
    """2단계 — event_id."""
    data = json.dumps({"data": motion_data(uploaded_path, prompt)}).encode("utf-8")
    req = urllib.request.Request(CALL_URL, data=data, method="POST",
                                 headers=_headers(token, {"Content-Type": "application/json"}))
    d = _json_or_error(req, timeout)
    ev = str((d or {}).get("event_id") or "").strip()
    if not ev:
        raise HFVideoError("Hugging Face가 event_id 를 주지 않았습니다: %s" % str(d)[:150])
    return ev


def _find_url(obj):
    """SSE 완료 데이터에서 mp4 주소를 찾는다(중첩 dict 도 훑는다)."""
    if isinstance(obj, str):
        if obj.startswith("http") and (".mp4" in obj.lower() or ".webm" in obj.lower()
                                       or "/file=" in obj):
            return obj
        return ""
    if isinstance(obj, dict):
        for key in ("url", "path", "video", "name"):
            if key in obj:
                got = _find_url(obj[key])
                if got:
                    return got
        for v in obj.values():
            got = _find_url(v)
            if got:
                return got
    if isinstance(obj, list):
        for v in obj:
            got = _find_url(v)
            if got:
                return got
    return ""


def wait(event_id, token, timeout=TIMEOUT):
    """3단계 — SSE 에서 완료 이벤트의 mp4 주소."""
    req = urllib.request.Request(CALL_URL + "/" + str(event_id), headers=_headers(token))
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as ex:
        raise HFVideoError("Hugging Face 진행 상태를 읽지 못했습니다 (%d)" % ex.code,
                           status=ex.code)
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
                fatal = ("quota" in msg.lower() or "exceeded" in msg.lower()
                         or "ZeroGPU" in msg)
                raise HFVideoError("Hugging Face Space 오류: " + msg, fatal=fatal, status=503)
            if event not in ("complete", "generating", ""):
                continue
            try:
                arr = json.loads(payload)
            except Exception:
                continue
            url = _find_url(arr)
            if url:
                return url
    raise HFVideoError("Hugging Face가 영상 주소를 주지 않았습니다 (event=%s)" % (event or "없음"))


def download(url, out_path, token, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers=_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as ex:
        raise HFVideoError("Hugging Face 영상 내려받기 실패 (%d)" % ex.code, status=ex.code)
    if len(raw) < 5000:
        raise HFVideoError("Hugging Face 영상이 비어 있습니다")
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    with open(out_path, "wb") as f:
        f.write(raw)
    return out_path


def make_clip(image_path, out_path, token, prompt=MOTION_PROMPT):
    """그림 1장 → 짧은 mp4 (업로드→호출→SSE→다운로드)."""
    uploaded = upload_image(image_path, token)
    if not uploaded:
        raise HFVideoError("Hugging Face 업로드 경로가 비었습니다")
    event_id = submit(uploaded, token, prompt)
    url = wait(event_id, token)
    return download(url, out_path, token)


def make_clips(scene_images, folder, token, max_scenes=MAX_SCENES, log=print,
               should_stop=None, budget=TOTAL_BUDGET):
    """앞 1~max_scenes 장만 움직이는 영상으로 → {장면 인덱스: mp4 경로}.

    실패·한도 초과·시간 초과는 조용히 건너뛴다(부르는 쪽은 정지 이미지로 계속).
    """
    import time
    out = {}
    if not str(token or "").strip():
        return out
    clip_dir = ensure_dir(os.path.join(folder, "images", "움직임"))
    started = time.time()
    for i, im in enumerate((scene_images or [])[:max(0, int(max_scenes))]):
        if should_stop and should_stop():
            break
        if time.time() - started > budget:
            log("무료 AI 움직임 시간 예산 초과 — 남은 장면은 정지 이미지로 진행합니다")
            break
        path = (im or {}).get("path") or ""
        if not path or not os.path.isfile(path):
            continue
        dest = os.path.join(clip_dir, "motion_%03d.mp4" % (i + 1))
        try:
            log("무료 AI 움직임 %d장째 만드는 중… (Wan 2.2 · 0원 · 1~3분)" % (i + 1))
            make_clip(path, dest, token)
            if os.path.isfile(dest) and os.path.getsize(dest) > 5000:
                out[i] = dest
                log("무료 AI 움직임 %d장 완성" % (i + 1))
        except HFVideoError as ex:
            if ex.fatal:
                log("무료 AI 움직임을 쓸 수 없습니다 (%s) — 정지 이미지로 계속합니다" % str(ex)[:110])
                break
            log("무료 AI 움직임 %d장 실패 (%s) — 정지 이미지로 계속합니다"
                % (i + 1, str(ex)[:90]))
        except Exception as ex:
            log("무료 AI 움직임 %d장 실패 (%s) — 정지 이미지로 계속합니다"
                % (i + 1, str(ex)[:90]))
    return out
