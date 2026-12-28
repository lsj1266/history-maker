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
INFO_URL = HF_SPACE + "/gradio_api/info"
UPLOAD_URL = HF_SPACE + "/gradio_api/upload"
CALL_URL = HF_SPACE + "/gradio_api/call/generate_video"
UA = "HistoryMaker/2.3.11"

MAX_SCENES = 3                 # 무료 ZeroGPU 보호 — 앞 3장만
STEPS = 6                      # 6 이상이어야 잔상이 줄어든다(검증값)
# v2.3.11 — Space 가 받는 상한(0.5~5.0초). 3초씩 넣으면 12초 장면에서 같은 동작이 4번 반복돼
#   'AI 티'가 났다. 5초로 늘려 반복 횟수를 줄인다.
# v2.3.21 — 클립은 이제 장면당 딱 한 번만 재생된다(video.py 의 반복 재생 제거).
#   끝난 뒤는 원본 정지 그림의 느린 줌으로 부드럽게 이어진다.
DURATION_FRAMES = 5.0
CLIP_TRIES = 3                 # 한 장면당 시도 횟수 (무료 GPU 대기열이 차면 빈 오류로 떨어진다)
RETRY_WAIT = 6.0
BACKOFF = (6.0, 15.0, 30.0)    # 시도 사이 대기(초)
TIMEOUT = 600                  # 한 장면 최대 10분
TOTAL_BUDGET = 14 * 60         # 전체 움직임 작업 예산(초)
# v2.3.65 — 3D 단면·건축 그림(알고보면 TV curiosity)에 맞춘 안전 프롬프트.
#   검증된 'static camera · locked background · no camera pan' 골격은 그대로 두고,
#   사람(눈깜박·고개) 대신 '건축 부품의 아주 작은 기계 움직임'만 허용한다 — 형상 고정 · 잔상/뭉개짐 금지.
#   (검증된 Gradio 서명 10인지 그대로 · hfvideo.motion_data 참조)
MOTION_PROMPT = ("static camera, locked background, locked geometry, subtle natural mechanical motion only "
                 "(faint dust motes drifting, tiny cable or rope sway, gentle glow on the illustrated parts), "
                 "no camera pan, no morphing, no warping")
MOTION_PROMPT_CUTAWAY = MOTION_PROMPT
NEGATIVE = ("blurry, ghosting, afterimage, camera shake, distorted, deformed, watermark, "
            "morphing, warping, extra objects, text, letters")


def motion_prompt(kind="cutaway"):
    """움직임 프롬프트 — 3D 단면·건축 그림 기본(잠금 형상 · 잔상 금지)."""
    return MOTION_PROMPT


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
    """generate_video 인자 — Space의 /gradio_api/info 서명 순서 그대로(10개)."""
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
    """3단계 — SSE 에서 완료 이벤트의 mp4 주소.

    v2.3.11 — Space 는 대기 중 `event: heartbeat / data: null` 을 보내고, GPU 를 못 받으면
    `event: error / data: null`(메시지 없음)을 보낸다. 전판은 이 빈 오류를 그대로 실패로
    기록해 3장을 연동아 버렸다(제작로그: "Hugging Face Space 오류: null").
    지금은 원인을 한국어로 남기고, 재시도할 수 있는 오류(transient)와 한도 오류(fatal)를 나뉜다.
    v2.3.65 — ZeroGPU 대기열이 길어 소켓 시간 초과(socket.timeout / TimeoutError)가 나도
      예외로 튀지 않고 HFVideoError(비치명적) 로 돌려준다 — 부르는 쪽이 정지 그림으로 이어 간다.
    """
    req = urllib.request.Request(CALL_URL + "/" + str(event_id), headers=_headers(token))
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as ex:
        raise HFVideoError("Hugging Face 진행 상태를 읽지 못했습니다 (%d)" % ex.code,
                           status=ex.code)
    except Exception as ex:
        raise HFVideoError("Hugging Face 응답 시간 초과·연결 실패 (%s)" % str(ex)[:90], status=0)
    event = ""
    try:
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
                    if not msg or low in ("null", "none", "undefined"):
                        raise HFVideoError("무료 AI 움직임 서버가 지금 GPU를 내어주지 않습니다 "
                                           "(무료 GPU 대기열이 찼을 때 나오는 빈 응답)", status=503)
                    fatal = ("quota" in low or "exceeded" in low or "zerogpu" in low
                             or "limit" in low or "too many" in low)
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
    except HFVideoError:
        raise
    except Exception as ex:
        raise HFVideoError("Hugging Face 응답 시간 초과 또는 연결 끊김 (%s)" % str(ex)[:90], status=0)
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


def space_status(token="", timeout=20):
    """Space 가 살아 있는지 빠르게 본다 → (ok, 설명).

    움직임을 3장 시도하기 전에 한 번만 부른다. Space 가 내려가 있으면 세 번 삽질하지 않고
    바로 정지 이미지로 되돌리기 위해서다.
    """
    req = urllib.request.Request(INFO_URL, headers=_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except Exception as ex:
        return False, "연결 실패: %s" % str(ex)[:80]
    names = list(((d or {}).get("named_endpoints") or {}).keys())
    if "/generate_video" not in names:
        return False, "generate_video 엔드포인트가 없습니다 (%s)" % ", ".join(names[:4] or ["없음"])
    return True, "정상"


def make_clip(image_path, out_path, token, prompt=MOTION_PROMPT, tries=None, log=None, timeout=None):
    """그림 1장 → 짧은 mp4 (업로드→호출→SSE→다운로드).

    v2.3.11 — 빈 오류·대기 시간 초과처럼 다시 해 볼 수 있는 실패는 한 번 더 시도한다.
    v2.3.65 — timeout(남은 예산)을 넘기면 wait 가 그 안에서 끊는다 · 시간 초과도 HFVideoError 로.
    """
    import time
    tries = max(1, int(tries or CLIP_TRIES))
    last = None
    for k in range(tries):
        try:
            uploaded = upload_image(image_path, token)
            if not uploaded:
                raise HFVideoError("Hugging Face 업로드 경로가 비었습니다")
            event_id = submit(uploaded, token, prompt)
            url = wait(event_id, token, timeout=float(timeout or TIMEOUT))
            return download(url, out_path, token, timeout=float(timeout or TIMEOUT))
        except HFVideoError as ex:
            last = ex
            if ex.fatal or k >= tries - 1:
                raise
            if log:
                log("무료 AI 움직임 다시 시도합니다 (%d/%d): %s" % (k + 2, tries, str(ex)[:70]))
            time.sleep(BACKOFF[min(k, len(BACKOFF) - 1)])
        except Exception as ex:
            # v2.3.65 — 소켓 시간 초과·연결 끊김 같은 주변 오류도 재시도 가능한 HFVideoError 로
            last = HFVideoError("무료 AI 움직임 연결 오류: %s" % str(ex)[:90], status=0)
            if k >= tries - 1:
                raise last
            if log:
                log("무료 AI 움직임 다시 시도합니다 (%d/%d): %s" % (k + 2, tries, str(ex)[:70]))
            time.sleep(BACKOFF[min(k, len(BACKOFF) - 1)])
    raise last or HFVideoError("무료 AI 움직임을 만들지 못했습니다")


def make_clips(scene_images, folder, token, max_scenes=MAX_SCENES, log=print,
               should_stop=None, budget=TOTAL_BUDGET, stats=None, prompt=None):
    """앞 1~max_scenes 장만 움직이는 영상으로 → {장면 인덱스: mp4 경로}.

    실패·한도 초과·시간 초과는 조용히 건너뛴다(부르는 쪽은 정지 이미지로 계속).
    v2.3.11 — stats['errors'] 에 원인을 모아 둔다(검수보고에 '왜 0초다'를 남기기 위해서).
    v2.3.65 — stats['attempted'] · stats['succeeded'] · stats['seconds'] 를 함께 남긴다
      → 검수보고.json 의 hfVideoClipsAttempted · hfVideoClipsSucceeded · hfVideoSeconds.
    """
    import time
    out = {}
    stats = stats if stats is not None else {}
    stats.setdefault("errors", [])
    stats["tried"] = int(stats.get("tried") or 0)
    stats["succeeded"] = 0
    stats["seconds"] = 0.0
    stats["attempted"] = 0
    stats["maxScenes"] = int(max_scenes or 0)
    if not str(token or "").strip():
        stats["attempted"] = 0
        return out
    prompt = prompt or MOTION_PROMPT
    ok, why = space_status(token)
    if not ok:
        # 연결이 잠간 불안정할 수도 있으니 바로 포기하지 않고 한 장은 시도한다
        log("무료 AI 움직임 서버 상태 확인 실패 (%s) — 그래도 한 번 시도합니다" % why)
        stats["errors"].append("서버 상태 확인 실패: %s" % why)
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
        stats["tried"] = stats.get("tried", 0) + 1
        stats["attempted"] = stats["attempted"] + 1
        remain = max(30.0, budget - (time.time() - started))
        try:
            log("무료 AI 움직임 %d장째 만드는 중… (Wan 2.2 · 0원 · 1~3분)" % (i + 1))
            make_clip(path, dest, token, prompt=prompt, log=log, timeout=min(float(TIMEOUT), remain))
            if os.path.isfile(dest) and os.path.getsize(dest) > 5000:
                out[i] = dest
                log("무료 AI 움직임 %d장 완성" % (i + 1))
        except HFVideoError as ex:
            stats["errors"].append(str(ex)[:160])
            if ex.fatal:
                log("무료 AI 움직임을 쓸 수 없습니다 (%s) — 정지 이미지로 계속합니다" % str(ex)[:110])
                break
            log("무료 AI 움직임 %d장 실패 (%s) — 정지 이미지로 계속합니다"
                % (i + 1, str(ex)[:90]))
        except Exception as ex:
            stats["errors"].append(str(ex)[:160])
            log("무료 AI 움직임 %d장 실패 (%s) — 정지 이미지로 계속합니다"
                % (i + 1, str(ex)[:90]))
    stats["succeeded"] = len(out)
    stats["seconds"] = round(len(out) * float(DURATION_FRAMES), 1)
    return out


def motion_summary(stats=None, clips=None):
    """검수보고용 요약 — 시도·성공·초를 한 곳에서 (hfVideoClipsAttempted 등)."""
    st = stats if isinstance(stats, dict) else {}
    got = len(clips or {}) if clips is not None else int(st.get("succeeded") or 0)
    return {"attempted": int(st.get("attempted") if st.get("attempted") is not None
                               else st.get("tried") or 0),
            "succeeded": int(got),
            "seconds": round(got * float(DURATION_FRAMES), 1)}
