# -*- coding: utf-8 -*-
"""v2.3.15 — 0원 고화질 업스케일: Real-ESRGAN 자동 설치·연동 (CPU 안전 가드).

성재님: "Real-ESRGAN(고화질 업스케일)까지 이번 v2.3.15에 자동 설치·연동
(미설치 시 자동 설치, 실패 시 기존 FFmpeg/성우 길이 기반 안전 폴백)으로 … CPU 환경에서도 안정적".

동작
  · 미설치면 백그라운드로 'pip install torch(cpu) + realesrgan' 자동 설치를 시작한다.
    (설치가 끝날 때까지 이번 편은 기존 Lanczos 업스케일로 그대로 만든다 — 제작을 막지 않는다)
  · 설치돼 있으면 장면 그림을 한 장씩 Real-ESRGAN x4 로 올린 뒤 1920×1080 으로 다듬는다.
  · CPU 안전: 한 번에 한 장 · 타일 처리(192px) · 장당 시간 제한(45초) · 전체 예산(240초) ·
    남은 메모리 부족 시 건너뜀 · 실패한 장은 원본 그대로 유지(안전 폴백).
  · 버튼·설정은 늘리지 않는다 — 기존 원클릭 제작 흐름 뒤에서 자동으로만 돈다.
"""
import gc
import os
import time
import urllib.request

from . import sysguard

STATE = {"checked": False, "installed": False, "installing": False, "error": "",
         "last": {}}

MIN_FREE_GB = 1.2
PER_IMAGE_TIMEOUT = 45.0
TOTAL_BUDGET = 240.0
TILE = 192
WEIGHTS_NAME = "RealESRGAN_x4plus.pth"
WEIGHTS_URL = ("https://github.com/xinntao/Real-ESRGAN/releases/download/"
               "v0.1.0/RealESRGAN_x4plus.pth")
CACHE_DIR = os.path.join(os.path.expanduser("~"), ".cache", "historymaker")


def _log(log, msg):
    if log:
        try:
            log(msg)
        except Exception:
            pass


def installed():
    """torch 와 realesrgan 을 지금 쓸 수 있는가."""
    if STATE.get("installed"):
        return True
    ok = sysguard.has_module("torch") and sysguard.has_module("realesrgan")
    STATE["installed"] = bool(ok)
    return STATE["installed"]


def install_commands():
    """자동 설치 명령 목록 — 시험에서 확인한다."""
    return [
        ["torch", "torchvision", "--index-url", "https://download.pytorch.org/whl/cpu"],
        ["realesrgan", "basicsr", "--no-deps"],
        ["basicsr"],
    ]


def warm_up_async(log=None):
    """미설치면 백그라운드로 자동 설치를 시작한다(제작은 그대로 진행)."""
    if installed() or STATE.get("installing"):
        return None
    if not sysguard.install_allowed():
        return None
    STATE["installing"] = True

    def _run():
        try:
            try:
                if sysguard.mem_available_gb() < 2.0:
                    STATE["error"] = "남은 메모리 부족 — Real-ESRGAN 자동 설치를 건너뜁니다"
                    return
            except Exception:
                pass
            if not sysguard.has_module("torch"):
                sysguard.pip_install(["torch", "torchvision", "--index-url",
                                      "https://download.pytorch.org/whl/cpu"], timeout=480, log=log)
            if sysguard.has_module("torch") and not sysguard.has_module("realesrgan"):
                sysguard.pip_install(["realesrgan"], timeout=240, log=log)
                sysguard.pip_install(["basicsr"], timeout=180, log=log)
            STATE["installed"] = installed() if not STATE.get("installed") else True
            STATE["installed"] = bool(sysguard.has_module("torch")
                                      and sysguard.has_module("realesrgan"))
            if STATE["installed"]:
                _log(log, "Real-ESRGAN 자동 설치 완료 — 다음 제작부터 고화질 업스케일을 씁니다 (0원)")
            else:
                STATE["error"] = "자동 설치 실패 — 기존 Lanczos 업스케일로 안전하게 진행합니다"
        except Exception as ex:
            STATE["error"] = str(ex)[:120]
        finally:
            STATE["installing"] = False

    return sysguard.run_async(_run, name="hm-esrgan-install")


def _weights_path(log=None, timeout=120):
    path = os.path.join(CACHE_DIR, WEIGHTS_NAME)
    if os.path.isfile(path) and os.path.getsize(path) > 10 * 1024 * 1024:
        return path
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        _log(log, "Real-ESRGAN 가중치 내려받는 중 (약 64MB · 0원)")
        req = urllib.request.Request(WEIGHTS_URL, headers={"User-Agent": "HistoryMaker/2.3.15"})
        with urllib.request.urlopen(req, timeout=timeout) as r, open(path + ".part", "wb") as f:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                f.write(chunk)
        os.replace(path + ".part", path)
        return path
    except Exception as ex:
        _log(log, "Real-ESRGAN 가중치 내려받기 실패(기존 업스케일 유지): %s" % str(ex)[:100])
        return ""


def _load_upsampler(log=None):
    """RealESRGANer(CPU, 타일) — 실패하면 None."""
    try:
        import torch
        from basicsr.archs.rrdbnet_arch import RRDBNet
        from realesrgan import RealESRGANer
        weights = _weights_path(log)
        if not weights:
            return None
        model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23,
                        num_grow_ch=32, scale=4)
        up = RealESRGANer(scale=4, model_path=weights, model=model, tile=TILE,
                          tile_pad=10, pre_pad=0, half=False,
                          device="cuda" if torch.cuda.is_available() else "cpu")
        return up
    except Exception as ex:
        _log(log, "Real-ESRGAN 초기화 실패(기존 업스케일 유지): %s" % str(ex)[:120])
        return None


def _enhance_one(path, upsampler):
    """그림 1장 → x4 업스케일 → 원래 크기로 다듬어 JPEG 저장. 실패하면 False(원본 유지)."""
    from PIL import Image
    tmp = path + ".esr.jpg"
    with Image.open(path) as im:
        im = im.convert("RGB")
        w, h = im.size
        # CPU 부담을 줄이려 1280×720 이하로 줄여 넣고 x4 → 다시 원래 크기(디테일 보강)
        work = im
        if w * h > 1280 * 720:
            work = im.resize((max(320, w // 2), max(180, h // 2)), Image.LANCZOS)
        import numpy as np
        arr = np.array(work)[:, :, ::-1]        # RGB → BGR (RealESRGANer 규약)
        out, _ = upsampler.enhance(arr, outscale=4)
        res = Image.fromarray(out[:, :, ::-1])
        if res.size != (w, h):
            res = res.resize((w, h), Image.LANCZOS)
        res.save(tmp, "JPEG", quality=93)
    os.replace(tmp, path)
    return True


def enhance_images(paths, log=None, should_stop=None, stats=None,
                   per_image_timeout=PER_IMAGE_TIMEOUT, total_budget=TOTAL_BUDGET):
    """장면 그림 목록을 Real-ESRGAN 으로 다듬는다 — 어떤 경우에도 예외 없이 폴백.

    반환: {"ok": bool, "engine": "real-esrgan" | "lanczos", "processed": n, "total": m, "note": ""}
    """
    paths = [p for p in (paths or []) if p and os.path.isfile(p)]
    total = len(paths)
    out = {"ok": False, "engine": "lanczos", "processed": 0, "total": total, "note": ""}
    try:
        if not total:
            return out
        if str(os.environ.get("HM_UPSCALE") or "") == "0":
            out["note"] = "HM_UPSCALE=0"
            return out
        if not installed():
            warm_up_async(log)
            out["note"] = ("Real-ESRGAN 미설치 — 자동 설치를 시작했고 이번 편은 기존 업스케일로 진행"
                           if not STATE.get("installing") else
                           "Real-ESRGAN 자동 설치 중 — 이번 편은 기존 업스케일로 진행")
            if stats is not None:
                stats["upscale"] = dict(out)
            return out
        try:
            if sysguard.mem_available_gb() < MIN_FREE_GB:
                out["note"] = "남은 메모리 부족 — 기존 업스케일로 진행"
                if stats is not None:
                    stats["upscale"] = dict(out)
                return out
        except Exception:
            pass
        upsampler = _load_upsampler(log)
        if upsampler is None:
            out["note"] = "Real-ESRGAN 모델 준비 실패 — 기존 업스케일로 진행"
            if stats is not None:
                stats["upscale"] = dict(out)
            return out
        _log(log, "Real-ESRGAN 고화질 업스케일 시작 (%d장 · CPU 타일 %dpx · 예산 %.0f초)"
             % (total, TILE, float(total_budget)))
        t0 = time.time()
        done = 0
        failed = 0
        for p in paths:
            if should_stop and should_stop():
                break
            if time.time() - t0 > float(total_budget):
                out["note"] = "시간 예산(%.0f초) 도달 — 나머지 %d장은 기존 업스케일" % (
                    float(total_budget), total - done - failed)
                break
            left = max(5.0, float(total_budget) - (time.time() - t0))
            ok, res = sysguard.call_with_timeout(
                lambda: _enhance_one(p, upsampler),
                min(float(per_image_timeout), left), default=False)
            if ok and res:
                done += 1
            else:
                failed += 1
        try:
            del upsampler
        except Exception:
            pass
        gc.collect()
        out["ok"] = done > 0
        out["engine"] = "real-esrgan" if done > 0 else "lanczos"
        out["processed"] = done
        if done and not out["note"]:
            out["note"] = "Real-ESRGAN %d/%d장 업스케일 완료 (%.0f초)" % (done, total, time.time() - t0)
        elif failed and not out["note"]:
            out["note"] = "Real-ESRGAN 업스케일 실패 — 기존 업스케일 유지"
        if stats is not None:
            stats["upscale"] = dict(out)
        if out["note"]:
            _log(log, out["note"])
        return out
    except Exception as ex:
        out["note"] = "Real-ESRGAN 건너뜀(기존 업스케일 유지): %s" % str(ex)[:100]
        if stats is not None:
            stats["upscale"] = dict(out)
        _log(log, out["note"])
        return out


def status():
    return {"installed": installed(), "installing": bool(STATE.get("installing")),
            "error": STATE.get("error") or "", "last": dict(STATE.get("last") or {})}
