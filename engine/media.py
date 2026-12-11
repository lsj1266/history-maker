# -*- coding: utf-8 -*-
"""v2.0 — Gemini 미디어 생성 클라이언트 (Interactions API).

2026-12 기준 Google Gemini API:
  · 그림  : gemini-nano-banana-3 (구 Imagen 계열 종료)  POST /v1beta/interactions
  · 영상  : gemini-omni-1.2-flash (Veo 3.1 preview는 2026-10-22 종료)

유료 키는 대본용 무료 키와 분리해서 이 모듈에만 넘긴다.
"""
import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.request

ROOT = "https://generativelanguage.googleapis.com/v1beta"
REVISION = "2026-05-20"
UA = "HistoryMaker/2.1 (local history documentary studio)"


class MediaError(RuntimeError):
    pass


def _friendly(status, body):
    try:
        j = json.loads(body)
        msg = str((j.get("error") or {}).get("message") or j)
    except Exception:
        msg = str(body)[:200]
    low = (msg or "").lower()
    if status == 400 and ("api key not valid" in low or "api_key_invalid" in low):
        return "유료 Gemini API 키가 올바르지 않습니다. 설정에서 키를 다시 확인해 주세요."
    if status in (401, 403) or "billing" in low or "permission" in low:
        return ("이 키로는 유료 모델을 쓸 수 없습니다. Google AI Studio에서 결제(유료 등급)가 "
                "켜진 키인지 확인해 주세요. (%s)" % msg[:160])
    if status == 429 or "quota" in low or "resource_exhausted" in low:
        return "무료/분당 한도를 넘었습니다. 잠시 뒤 다시 시도해 주세요. (%s)" % msg[:140]
    if status in (500, 502, 503, 504, 408):
        return "Gemini 서버가 잠시 응답하지 않습니다. 다시 시도해 주세요. (%s)" % msg[:140]
    return "Gemini 요청 실패 (%s): %s" % (status, msg[:220])


def _request(method, path, key, payload=None, timeout=300):
    url = ROOT + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"x-goog-api-key": str(key), "Content-Type": "application/json",
               "Api-Revision": REVISION, "User-Agent": UA}
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        raise MediaError(_friendly(e.code, body))
    except urllib.error.URLError as e:
        raise MediaError("Gemini에 연결하지 못했습니다. 인터넷 연결을 확인해 주세요. (%s)" % str(e.reason)[:120])
    except TimeoutError:
        raise MediaError("Gemini 응답이 오래 걸려 끊겼습니다. 잠시 뒤 다시 시도해 주세요.")


def _media_b64(resp, kind):
    """steps 안의 model_output → content[type=kind].data (base64)"""
    for step in reversed(resp.get("steps") or []):
        if step.get("type") != "model_output":
            continue
        for c in (step.get("content") or []):
            if c.get("type") == kind and c.get("data"):
                return c["data"]
    return None


def _status(resp):
    return str(resp.get("status") or "").lower()


def _err_text(resp):
    errs = resp.get("errors") or []
    if isinstance(errs, list) and errs:
        return json.dumps(errs, ensure_ascii=False)[:240]
    return _status(resp) or "응답 없음"


def _wait(resp, key, timeout=1200, poll=10):
    """백그라운드(in_progress)로 돌아온 경우 완료까지 조회."""
    iid = resp.get("id")
    if not iid:
        return resp
    t0 = time.time()
    while _status(resp) in ("in_progress", "pending", "queued", "requires_action"):
        if time.time() - t0 > timeout:
            raise MediaError("영상 생성이 시간 안에 끝나지 않았습니다. 잠시 뒤 다시 시도해 주세요.")
        time.sleep(poll)
        resp = _request("GET", "/interactions/" + str(iid), key, None, timeout=120)
    return resp


# ------------------------------------------------------------------ 그림
def generate_image(prompt, out_path, key, model="gemini-nano-banana-3",
                   aspect="16:9", size="2K", timeout=240, log=None):
    """장면 1장 생성 → 2560×1440 JPEG 저장. 실패하면 MediaError."""
    if not key:
        raise MediaError("유료 Gemini API 키가 없습니다. 설정에서 유료 키를 넣어 주세요.")
    body = {
        "model": model,
        "input": [{"type": "text", "text": prompt}],
        "response_format": {"type": "image", "mime_type": "image/jpeg",
                            "aspect_ratio": aspect, "image_size": size},
        "store": False,
    }
    payload = None
    last = None
    for attempt in range(3):
        try:
            payload = _request("POST", "/interactions", key, body, timeout=timeout)
            break
        except MediaError as ex:
            last = ex
            msg = str(ex)
            if "store" in body and ("store" in msg.lower() or "unknown field" in msg.lower()):
                body.pop("store", None)         # store 미지원이면 빼고 1회 재시도
                continue
            if "한도" in msg or "서버" in msg:
                time.sleep(4 * (attempt + 1))
                continue
            raise
    if payload is None:
        raise last or MediaError("그림 생성에 실패했습니다.")
    if _status(payload) in ("failed", "cancelled"):
        raise MediaError("그림 생성 실패: " + _err_text(payload))
    b64 = _media_b64(payload, "image")
    if not b64:
        raise MediaError("그림 응답에 이미지가 없습니다. (%s)" % _err_text(payload))
    try:
        raw = base64.b64decode(b64)
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.mode != "RGB":
            im = im.convert("RGB")
        tw, th = (1440, 2560) if aspect == "9:16" else (2560, 1440)
        im = _fit_aspect(im, tw, th)
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        im.save(out_path, "JPEG", quality=92)
        return out_path
    except MediaError:
        raise
    except Exception as ex:
        raise MediaError("그림 파일을 저장하지 못했습니다: %s" % str(ex)[:120])


def _fit_aspect(im, w, h):
    """가운데 기준으로 목표 비율 크롭 후 리사이즈."""
    tw, th = w, h
    src_ar = im.width / max(1, im.height)
    dst_ar = tw / th
    if src_ar > dst_ar:
        nw = int(im.height * dst_ar)
        x = (im.width - nw) // 2
        im = im.crop((x, 0, x + nw, im.height))
    elif src_ar < dst_ar:
        nh = int(im.width / dst_ar)
        y = (im.height - nh) // 2
        im = im.crop((0, y, im.width, y + nh))
    from PIL import Image
    return im.resize((tw, th), Image.LANCZOS)


# ------------------------------------------------------------------ 영상
def generate_video(prompt, out_path, key, model="gemini-omni-1.2-flash", image_path=None,
                   seconds=7, resolution="1080p", aspect="16:9", timeout=900, log=None):
    """오프닝 클립 1개 생성 → mp4 저장. 실패하면 MediaError."""
    if not key:
        raise MediaError("유료 Gemini API 키가 없습니다. 설정에서 유료 키를 넣어 주세요.")
    inp = []
    if image_path and os.path.isfile(image_path):
        with open(image_path, "rb") as f:
            b = f.read()
        inp.append({"type": "image", "mime_type": "image/jpeg",
                    "data": base64.b64encode(b).decode("ascii")})
    inp.append({"type": "text", "text": prompt})
    body = {
        "model": model,
        "input": inp,
        "response_format": {"type": "video", "aspect_ratio": aspect,
                            "duration": "%ds" % int(seconds), "resolution": resolution},
        "store": False,
    }
    payload = _request("POST", "/interactions", key, body, timeout=timeout)
    payload = _wait(payload, key, timeout=timeout + 600)
    if _status(payload) in ("failed", "cancelled"):
        raise MediaError("오프닝 영상 생성 실패: " + _err_text(payload))
    b64 = _media_b64(payload, "video")
    if not b64:
        raise MediaError("영상 응답에 비디오가 없습니다. (%s)" % _err_text(payload))
    try:
        raw = base64.b64decode(b64)
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        tmp = out_path + ".src.mp4"
        with open(tmp, "wb") as f:
            f.write(raw)
        from .util import find_ffmpeg, run
        ffmpeg, _ = find_ffmpeg(log)
        # 1920×1080 · 25fps · 소리 없는 클립으로 규격 통일
        run([ffmpeg, "-v", "error", "-y", "-i", tmp, "-an",
             "-vf", "scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"
                    "crop=1920:1080,setsar=1,fps=25",
             "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", out_path],
            check=True)
        try:
            os.remove(tmp)
        except Exception:
            pass
        return out_path
    except MediaError:
        raise
    except Exception as ex:
        raise MediaError("영상 파일을 저장하지 못했습니다: %s" % str(ex)[:140])


def list_models(key, timeout=60):
    """유료 키로 쓸 수 있는 이미지/영상 모델 이름 확인 (설정 진단용)."""
    d = _request("GET", "/models?pageSize=200", key, None, timeout=timeout)
    out = []
    for m in d.get("models") or []:
        name = (m.get("name") or "").replace("models/", "")
        if re.search(r"(image|banana|omni|veo)", name, re.I):
            out.append(name)
    return out
