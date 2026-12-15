# -*- coding: utf-8 -*-
"""v2.3.7 — 옛 사진 복원·컬러 복원 (0원 · 열쇠 없음).

「그날의 사진첩」의 `100년 전 경주는 이랬습니다` 처럼 **실제 옛 사진에 색을 입힌** 화면을
만들기 위한 마지막 단계다. 성재님은 "이정도 수준만되면좋겠네"(2026-12-15 10:30)라고 하셨고,
유료 구독(월정액)은 싫어하시므로 **돈이 드는 AI 컬러화는 쓰지 않는다**.

하는 일
 ① 흑백·세피아 판별 — 채도가 거의 없거나(흑백) 누렇게 바랜(알부민·세피아) 사진을 찾는다.
 ② 컬러 복원 — ①번 길: **DeOldify**(오픈소스 컬러화 AI)를 무료 공개 Space 로 돌린다
    (열쇠·결제 없음, 2026-12 확인). 실패하면 ②번 길: 누런 색을 중화(화이트밸런스)한 뒤
    밝기 단계마다 아주 옅은 색온도만 얹는 '톤 복원'. 어느 길이든 화면에는
    '컬러 복원 · 재현' 이라고 밝힌다 — 원본 색을 찾아낸 것이 아니라 재현한 것이다.
 ③ 복원 — 국소 대비(CLAHE)로 흐린 옛 사진의 결을 살리고, 작은 원본은 1920×1080 으로 키운 뒤
    가벼운 샤픈·미세 그레인으로 확대 흐림을 가린다.
 ④ 액자 — 16:9 화면: 가로 사진은 꽉 채워 자르고, 세로 사진(옛 사진에 흔하다)은 잘라 버리지
    않고 흐린 배경 위에 통째로 얹는다(인물 얼굴이 잘리던 문제를 막는다).

화면에는 '컬러 복원 · 재현' 이라고 밝힌다 — 원본 색을 찾아낸 것이 아니라 재현한 것이다.
"""
import io
import json
import os
import re
import time
import urllib.request

from .util import UA, ensure_dir

COMMONS_SPACE_API = "https://%s.hf.space/gradio_api"
SPACES = ("leonelhs-deoldify", "afondiel-image-colorizer-deoldify",
          "manhkhanhuit-image-restoration-colorization")
AI_ENABLED = True             # 무료 공개 Space 컬러화를 먼저 시도한다
AI_COOLDOWN_FAILS = 2         # 이만큼 연달아 실패하면 이번 제작에서는 시도하지 않는다
AI_TIMEOUT = 180              # 한 장에 기다리는 최대 시간(초) — 첫 호출은 Space 깨어나느라 느리다

TARGET_W, TARGET_H = 1920, 1080
MONO_SAT = 0.10           # 이보다 채도가 낮으면 흑백으로 본다 (0~1)
MONO_HUE = 0.92           # 색조가 한 가지뿐이면 '색이 없는 사진'(푸른 스캔·누런 바램)
MONO_SAT_MAX = 0.32       # 한 색조라도 이보다 진하면 컬러 사진으로 본다
COLOR_STRENGTH = 0.55     # 톤 복원(폴백) 세기 — 과하면 분홍빛이 돈다(실측)
COLOR_SAT = 0.16          # 되살리는 채도 세기(0=흑백, 1=과함)


def _np():
    try:
        import numpy
        return numpy
    except Exception:
        return None


def _cv2():
    try:
        import cv2
        return cv2
    except Exception:
        return None


def open_photo(path):
    """사진 열기 — EXIF 회전 반영 · RGB."""
    from PIL import Image, ImageOps
    im = Image.open(path)
    im.load()
    try:
        im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    return im.convert("RGB")


def saturation(im):
    """채도 평균(0~1) — 흑백 판별용."""
    np = _np()
    if np is None:
        return 0.0
    a = np.asarray(im.convert("RGB"), dtype=np.float32)
    mx = a.max(axis=2)
    mn = a.min(axis=2)
    return float(((mx - mn) / (mx + 1e-6)).mean())


def cast_rgb(im):
    """채널 평균비 — 세피아(누런) 사진 판별용. (r/g, b/g)"""
    np = _np()
    if np is None:
        return (1.0, 1.0)
    a = np.asarray(im.convert("RGB"), dtype=np.float32)
    m = a.reshape(-1, 3).mean(axis=0)
    g = float(m[1]) or 1.0
    return (float(m[0]) / g, float(m[2]) / g)


def hue_stats(im, w=256):
    """(평균 채도, 따뜻한 색 비율, 푸른 색 비율, 초록 비율) — 색이 몇 가지인지 본다.

    2026-12 실측: 1930년 흑백 사진을 푸르스름하게 스캔한 자료는 평균 채도가 0.11 로
    컬러 사진(0.09~0.35)과 구분되지 않았다. 대신 '색조가 하나뿐' 인지로 보면 확실히 갈린다
    (푸른 스캔 = 푸른색 100% · 컬러 복원 사진 = 따뜻함 82% + 푸름 18%).
    """
    np = _np()
    if np is None:
        return (0.0, 0.0, 0.0, 0.0)
    try:
        im2 = im.convert("RGB")
        w = max(64, min(int(w), im2.width))
        im2 = im2.resize((w, max(1, int(im2.height * w / float(im2.width)))))
        a = np.asarray(im2, dtype=np.float32)
        r, g, b = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        mx, mn = a.max(axis=2), a.min(axis=2)
        ch = (mx - mn) / (mx + 1e-6)
        mask = ch > 0.12
        n = int(mask.sum())
        if n < 50:
            return (float(ch.mean()), 0.0, 0.0, 0.0)
        warm = float(((r - b) > 0)[mask].mean())
        green = float(((g - (r + b) / 2.0) > 8)[mask].mean())
        return (float(ch.mean()), warm, 1.0 - warm, green)
    except Exception:
        return (0.0, 0.0, 0.0, 0.0)


def is_mono(im):
    """색이 없는 사진(흑백·푸른 스캔·누런 바램)인가 — 컬러 복원 대상."""
    sat, warm, cool, _green = hue_stats(im)
    if sat <= MONO_SAT:
        return True
    return max(warm, cool) >= MONO_HUE and sat <= MONO_SAT_MAX


def _clahe(L, clip=2.0):
    """국소 대비 — 흐린 옛 사진의 결을 살린다."""
    cv = _cv2()
    np = _np()
    if cv is not None and np is not None:
        try:
            try:
                tile = cv.typing  # noqa: F841  (구버전 호환 확인용)
            except Exception:
                pass
            obj = cv.createCLAHE(clipLimit=float(clip), tileGridSize=(8, 8))
            return obj.apply(L)
        except Exception:
            pass
    from PIL import Image, ImageOps
    return np.asarray(ImageOps.autocontrast(Image.fromarray(L), cutoff=1)) if np is not None else L


# 밝기(L)별로 되살릴 색온도 — 그늘은 푸르게, 중간은 따뜻하게, 밝은 곳은 크림빛
RAMP_L = (0, 48, 96, 144, 200, 255)
RAMP_CB = (-3, -2, -1, 1, 2, 3)       # + = 푸른 쪽
RAMP_CR = (1, 2, 4, 6, 5, 3)          # + = 붉은 쪽 (분홍으로 돌지 않게 낮게)


def tone_restore(im, strength=COLOR_STRENGTH, sat=COLOR_SAT):
    """흑백·세피아 사진 → 자연스러운 컬러 재현. 실패하면 원본을 돌려준다."""
    np = _np()
    if np is None:
        return im
    try:
        from PIL import Image
        a = np.asarray(im.convert("RGB"), dtype=np.float32)
        # ① 누런 색 중화 — 채널 평균을 맞춘다(과하지 않게 ±14% 안에서)
        mean = a.reshape(-1, 3).mean(axis=0)
        gray = float(mean.mean()) or 1.0
        for c in range(3):
            m = float(mean[c]) or gray
            k = min(1.14, max(0.88, gray / m))
            a[:, :, c] = a[:, :, c] * k
        # ② 밝기 + 국소 대비
        L = (0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2])
        L = np.clip(L, 0, 255).astype(np.uint8)
        L2 = _clahe(L, 2.2)
        # ③ 밝기 단계별 색온도 되살리기 (YCbCr)
        cb = np.interp(L2, RAMP_L, RAMP_CB) * float(strength)
        cr = np.interp(L2, RAMP_L, RAMP_CR) * float(strength)
        ycc = np.dstack([L2.astype(np.float32),
                         128.0 + cb * (float(sat) / 0.42),
                         128.0 + cr * (float(sat) / 0.42)])
        ycc = np.clip(ycc, 0, 255).astype(np.uint8)
        out = Image.fromarray(ycc, "YCbCr").convert("RGB")
        # ④ 결 살리기 — 확대 흐림을 가리는 정도만
        from PIL import ImageFilter
        out = out.filter(ImageFilter.UnsharpMask(radius=2, percent=70, threshold=3))
        return out
    except Exception:
        return im


# ------------------------------------------------------------------ 무료 AI 컬러화 (DeOldify)
# 2026-12 확인: Hugging Face 공개 Space 는 열쇠·결제 없이 브라우저 API 로 돌릴 수 있다.
#   Gradio 5 의 /gradio_api/upload → /gradio_api/call/predict → SSE 결과 순서다.
_STATE = {"fails": 0, "tried": 0, "last": ""}


def ai_enabled(enabled=None):
    """이번 제작에서 무료 AI 컬러화를 시도할지 (연속 실패하면 스스로 꺼진다)."""
    if enabled is not None:
        _STATE["on"] = bool(enabled)
    if not _STATE.get("on", AI_ENABLED):
        return False
    return _STATE["fails"] < AI_COOLDOWN_FAILS


def _post(url, body, ctype, timeout):
    req = urllib.request.Request(url, data=body, headers={"Content-Type": ctype,
                                                          "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _post_file(url, path, timeout=60):
    """multipart/form-data 파일 하나 올리기 → 서버가 돌려준 경로."""
    boundary = "----historymaker%d" % int(time.time() * 1000)
    name = os.path.basename(path).replace('"', "")
    with open(path, "rb") as f:
        data = f.read()
    head = ('--%s\r\nContent-Disposition: form-data; name="files"; filename="%s"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n' % (boundary, name)).encode("utf-8")
    body = head + data + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
    raw = _post(url, body, "multipart/form-data; boundary=%s" % boundary, timeout)
    try:
        got = json.loads(raw.decode("utf-8"))
        if isinstance(got, list) and got:
            return str(got[0])
        if isinstance(got, dict) and got.get("files"):
            return str(got["files"][0])
    except Exception:
        pass
    return ""


def _sse_result(raw):
    """Gradio SSE 응답 → 결과 JSON(리스트). 'event: complete' 뒤의 data 줄을 쓴다."""
    text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    got = None
    for block in re.split(r"\r?\n\r?\n", text):
        ev, data = "", ""
        for ln in [x for x in block.splitlines() if x.strip()]:
            if ln.startswith("event:"):
                ev = ln.split(":", 1)[1].strip()
            elif ln.startswith("data:"):
                data = ln.split(":", 1)[1].strip()
        if ev == "error":
            return None
        if data:
            try:
                got = json.loads(data)
            except Exception:
                continue
    return got if isinstance(got, list) else None


def space_colorize(path, log=None, timeout=AI_TIMEOUT):
    """흑백 사진 → 컬러 사진 바이트 (무료 공개 Space). 실패하면 None."""
    deadline = time.time() + float(timeout)
    for space in SPACES:
        if time.time() > deadline:
            break
        api = COMMONS_SPACE_API % space
        try:
            fn = _post_file(api + "/upload?upload_id=hm%d" % int(time.time()), path, timeout=90)
            if not fn:
                continue
            body = json.dumps({"data": [{"path": fn, "meta": {"_type": "gradio.FileData"}}]
                               }).encode("utf-8")
            ev = json.loads(_post(api + "/call/predict", body, "application/json", 30)
                            .decode("utf-8")).get("event_id")
            if not ev:
                continue
            raw = urllib.request.urlopen(
                urllib.request.Request(api + "/call/predict/" + str(ev),
                                       headers={"User-Agent": UA}),
                timeout=max(30.0, deadline - time.time())).read()
            res = _sse_result(raw)
            if not res:
                continue
            url = ""
            for it in res:
                if isinstance(it, dict) and it.get("url"):
                    url = it["url"]
                    break
                if isinstance(it, str) and it.startswith("http"):
                    url = it
                    break
            if not url:
                continue
            data = urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": UA}), timeout=60).read()
            if data and len(data) > 5000:
                _STATE["last"] = space
                if log:
                    log("무료 AI 컬러화(DeOldify · %s) 성공" % space)
                return data
        except Exception as ex:
            if log:
                log("무료 AI 컬러화(%s) 건너뜀: %s" % (space, str(ex)[:80]))
            continue
    return None


def _grain(im, amount=2.2, seed=7):
    np = _np()
    if np is None:
        return im
    try:
        from PIL import Image
        a = np.asarray(im, dtype=np.float32)
        rnd = np.random.RandomState(seed)
        a = a + rnd.normal(0, float(amount), a.shape)
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
    except Exception:
        return im


def fit_frame(im, w=TARGET_W, h=TARGET_H):
    """16:9 화면에 맞춘다 — 가로 사진은 채워 자르고, 세로 사진은 흐린 배경 위에 통째로."""
    from PIL import Image, ImageFilter
    iw, ih = im.size
    if iw <= 0 or ih <= 0:
        return im.resize((w, h), Image.LANCZOS)
    ar = iw / float(ih)
    if ar >= 1.02:
        k = max(w / float(iw), h / float(ih))
        nw, nh = max(w, int(round(iw * k))), max(h, int(round(ih * k)))
        big = im.resize((nw, nh), Image.LANCZOS)
        x = (nw - w) // 2
        y = (nh - h) // 2
        return big.crop((x, y, x + w, y + h))
    # 세로·정사각 — 흐린 배경 + 원본 통째로
    k = max(w / float(iw), h / float(ih))
    nw, nh = max(w, int(round(iw * k))), max(h, int(round(ih * k)))
    bg = im.resize((nw, nh), Image.LANCZOS).crop(((nw - w) // 2, (nh - h) // 2,
                                                  (nw - w) // 2 + w, (nh - h) // 2 + h))
    bg = bg.filter(ImageFilter.GaussianBlur(28))
    bg = bg.point(lambda v: int(v * 0.62))
    fh = int(h * 0.94)
    fw = max(1, int(round(iw * (fh / float(ih)))))
    if fw > int(w * 0.94):
        fw = int(w * 0.94)
        fh = max(1, int(round(ih * (fw / float(iw)))))
    fg = im.resize((fw, fh), Image.LANCZOS)
    out = bg.copy()
    out.paste(fg, ((w - fw) // 2, (h - fh) // 2))
    return out


def restore_photo(src, dest, w=TARGET_W, h=TARGET_H, log=None, sat=COLOR_SAT, ai=None):
    """옛 사진 한 장 복원 → 1920×1080 JPEG. 무엇을 했는지 dict 로 돌려준다.

    · 이미 컬러인 사진: 액자·업스케일·샤픈만 (색을 건드리지 않는다)
    · 흑백·세피아 사진: ① 무료 AI 컬러화(DeOldify 공개 Space)
                        ② 실패하면 누런 색 중화 + 국소 대비 + 옅은 톤 복원
                        → 액자·업스케일·샤픈·미세 그레인
    """
    from PIL import Image, ImageFilter
    info = {"path": src, "colorized": False, "method": "none", "mono": False,
            "sat_before": 0.0, "sat_after": 0.0, "width": 0, "height": 0, "space": ""}
    try:
        im = open_photo(src)
    except Exception as ex:
        if log:
            log("옛 사진을 열지 못했습니다 (%s) — 원본을 그대로 씁니다" % str(ex)[:60])
        return info
    s0 = saturation(im)
    mono = is_mono(im)
    info["mono"] = mono
    info["sat_before"] = round(s0, 4)
    if mono:
        done = False
        if ai_enabled(ai):
            raw = space_colorize(src, log=log)
            if raw:
                try:
                    got = Image.open(io.BytesIO(raw)).convert("RGB")
                    got.load()
                    if got.size[0] >= 200 and saturation(got) > 0.06:
                        im = got
                        info["colorized"] = True
                        info["method"] = "ai"
                        info["space"] = _STATE.get("last") or ""
                        _STATE["fails"] = 0
                        done = True
                    elif log:
                        log("무료 AI 컬러화 결과가 흑백이라 톤 복원으로 넘어갑니다")
                except Exception as ex:
                    if log:
                        log("무료 AI 컬러화 결과를 읽지 못했습니다: %s" % str(ex)[:60])
        if not done:
            _STATE["fails"] = int(_STATE.get("fails") or 0) + 1
            # v2.3.7 — 무료 AI 컬러화가 안 되면 '컬러 복원' 이라고 하지 않는다.
            #   누런 바램만 중화하고 결을 살린다(정직한 표기: 고사진 복원 · 흑백 그대로).
            im = tone_restore(im, sat=sat)
            info["colorized"] = False
            info["restored"] = True
            info["method"] = "tone"
    out = fit_frame(im, w=w, h=h)
    try:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.6, percent=55, threshold=3))
    except Exception:
        pass
    if info["method"] == "tone":
        out = _grain(out)
    info["sat_after"] = round(saturation(out), 4)
    info["width"], info["height"] = out.size
    try:
        ensure_dir(os.path.dirname(os.path.abspath(dest)))
        out.save(dest, "JPEG", quality=93, optimize=True)
        info["path"] = dest
    except Exception as ex:
        if log:
            log("옛 사진 복원 저장 실패 (%s)" % str(ex)[:60])
        return info
    if log:
        how = {"ai": "무료 AI 컬러 복원", "tone": "흑백 복원(톤) — 색 재현 없음"}.get(
            info["method"], "원본 컬러")
        log("옛 사진 복원: %s → %s · %s (%d×%d · 채도 %.3f→%.3f)"
            % (os.path.basename(str(src))[:36], "컬러 재현" if mono else "원본 컬러", how,
               out.size[0], out.size[1], s0, info["sat_after"]))
    return info


def label_for(info):
    """화면·설명란에 붙일 안내 — 재현임을 밝힌다."""
    if (info or {}).get("colorized"):
        return "컬러 복원 · 재현"
    return ""
