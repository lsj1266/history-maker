# -*- coding: utf-8 -*-
"""v2.3.57 — 🔊 유튜브 표준 음량(-14 LUFS) 자동 맞춤 — ffmpeg loudnorm 안전 래퍼.

성재님 2026-12-27 — `"유튜브 표준 음량(-14 LUFS) 자동 맞춤: 성우 목소리가 BGM에 묻히거나
편마다 소리 크기 다른 문제 해결"` · `"전부 기능에넣어"`.

· 유튜브는 -14 LUFS 를 기준으로 음량을 정규화한다. 여기에 맞춰 두면 편마다 소리가 달라
  보이거나 BGM 에 목소리가 묻히는 일이 줄어든다.
· `loudnorm_filter()` — 필터 문자열(I=-14:LRA=11:TP=-1)
· `measure_loudness(ffmpeg, path, runner=None)` — 1패스 측정(loudnorm print_format=json)
· `normalize_file(ffmpeg, src, dst, runner=None, ...)` — 2패스(측정값이 있으면 linear) → 실패 시 1패스
· `mux_af(base_af)` — 최종 합성 `-af` 체인에 loudnorm 을 붙여 두는 안전 래퍼
· `cleanup_filter()` — v2.3.62 말소리 잡음 제거(highpass 70 · lowpass 14000 · afftdn)
· `final_af(base_af)` — v2.3.62 최종 체인(잡음 제거 + loudnorm + alimiter)
시험 환경에서는 runner(콜백) 로 ffmpeg 호출을 mock 할 수 있다.
"""
import json
import os
import re
import subprocess

TARGET_LUFS = -14.0
TARGET_TP = -1.0
TARGET_LRA = 11.0
SAMPLE_RATE = 48000
# 마지막으로 합성에 적용한 결과 (제작로그·검수보고용)
LAST = {"applied": False, "fallback": False, "filter": "", "targetLufs": TARGET_LUFS}


def loudnorm_filter(target=TARGET_LUFS, tp=TARGET_TP, lra=TARGET_LRA,
                    measured=None, offset=None):
    """loudnorm 필터 문자열 — 측정값이 있으면 2패스(linear) 형식."""
    try:
        t = float(target if target is not None else TARGET_LUFS)
    except Exception:
        t = TARGET_LUFS
    try:
        p = float(tp if tp is not None else TARGET_TP)
    except Exception:
        p = TARGET_TP
    try:
        l = float(lra if lra is not None else TARGET_LRA)
    except Exception:
        l = TARGET_LRA
    base = "loudnorm=I=%.1f:LRA=%.1f:TP=%.1f" % (t, l, p)
    if not measured:
        return base
    mi = str(measured.get("input_i") or "").strip()
    mtp = str(measured.get("input_tp") or "").strip()
    ml = str(measured.get("input_lra") or "").strip()
    mth = str(measured.get("input_thresh") or "").strip()
    off = str(offset if offset is not None else (measured.get("target_offset") or "")).strip()
    if not (mi and mtp and ml and mth) or "inf" in (mi + mtp).lower() or "nan" in (mi + mtp).lower():
        return base
    return (base + ":measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true"
            % (mi, mtp, ml, mth, off or "0.0"))


def parse_loudnorm_json(text):
    """loudnorm print_format=json 출력 → {input_i, input_tp, input_lra, input_thresh, target_offset}."""
    s = str(text or "")
    if not s.strip():
        return None
    for m in reversed(list(re.finditer(r"\{[^{}]*\"input_i\"[^{}]*\}", s, re.S))):
        try:
            d = json.loads(m.group(0))
        except Exception:
            continue
        if isinstance(d, dict) and "input_i" in d:
            out = {}
            for k in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
                out[k] = str(d.get(k, "")).strip()
            return out
    return None


def _cmd_output(res):
    """runner 결과(CompletedProcess / 튜플 / dict / 문자열) → 합친 출력 문자열."""
    if res is None:
        return ""
    if isinstance(res, str):
        return res
    if isinstance(res, (bytes, bytearray)):
        return res.decode("utf-8", "replace")
    if isinstance(res, dict):
        return str(res.get("stderr") or "") + "\n" + str(res.get("stdout") or "")
    if isinstance(res, (tuple, list)):
        parts = []
        for x in res:
            parts.append(_cmd_output(x))
        return "\n".join(p for p in parts if p)
    return str(getattr(res, "stderr", "") or "") + "\n" + str(getattr(res, "stdout", "") or "")


def _returncode(res):
    if res is None:
        return 0
    if isinstance(res, int):
        return res
    if isinstance(res, dict):
        return int(res.get("returncode", res.get("rc", 0)) or 0)
    return int(getattr(res, "returncode", 0) or 0)


def measure_loudness(ffmpeg, path, runner=None, timeout=120, target=TARGET_LUFS,
                     tp=TARGET_TP, lra=TARGET_LRA):
    """파일의 현재 음량을 잰다 → {ok, input_i, input_tp, input_lra, input_thresh, target_offset, error}."""
    out = {"ok": False, "input_i": "", "input_tp": "", "input_lra": "",
           "input_thresh": "", "target_offset": "", "error": ""}
    if not ffmpeg or not path or not os.path.isfile(str(path)):
        out["error"] = "파일 없음"
        return out
    filt = loudnorm_filter(target, tp, lra) + ":print_format=json"
    cmd = [str(ffmpeg), "-hide_banner", "-nostats", "-i", str(path), "-af", filt,
           "-f", "null", os.devnull]
    try:
        if runner is not None:
            res = runner(cmd)
        else:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        text = _cmd_output(res)
        d = parse_loudnorm_json(text)
        if not d:
            out["error"] = "측정값을 읽지 못했습니다"
            return out
        out.update(d)
        out["ok"] = True
    except Exception as ex:
        out["error"] = str(ex)[:160]
    return out


def normalize_file(ffmpeg, src, dst, runner=None, target=TARGET_LUFS, tp=TARGET_TP,
                   lra=TARGET_LRA, timeout=300, log=None):
    """음량 -14 LUFS 로 정규화한 파일을 만든다 → {ok, path, mode, filter, measured}."""
    res = {"ok": False, "path": str(dst or ""), "mode": "", "filter": "", "measured": {},
           "error": ""}
    if not ffmpeg or not src or not os.path.isfile(str(src)):
        res["error"] = "원본 파일 없음"
        return res
    meas = measure_loudness(ffmpeg, src, runner=runner, timeout=timeout,
                            target=target, tp=tp, lra=lra)
    res["measured"] = meas
    passes = []
    if meas.get("ok"):
        passes.append(("two-pass", loudnorm_filter(target, tp, lra, measured=meas)))
    passes.append(("single-pass", loudnorm_filter(target, tp, lra)))

    def _run(cmd):
        if runner is not None:
            return runner(cmd)
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)

    for mode, filt in passes:
        cmd = [str(ffmpeg), "-hide_banner", "-v", "error", "-y", "-i", str(src),
               "-af", filt, "-ar", str(SAMPLE_RATE), "-c:a", "aac", "-b:a", "192k", str(dst)]
        try:
            r = _run(cmd)
            rc = _returncode(r)
            if rc == 0 and os.path.isfile(str(dst)) and os.path.getsize(str(dst)) > 0:
                res.update(ok=True, mode=mode, filter=filt)
                if log:
                    log("음량 정규화(-14 LUFS): %s (%s)" % (os.path.basename(str(dst)), mode))
                return res
            res["error"] = "ffmpeg 종료코드 %s" % rc
        except Exception as ex:
            res["error"] = str(ex)[:160]
    return res


def mux_af(base_af="", target=TARGET_LUFS, tp=TARGET_TP, lra=TARGET_LRA):
    """최종 합성 -af 체인에 loudnorm 을 이어 붙인다 (기존 페이드 등 유지)."""
    base = str(base_af or "").strip()
    ln = loudnorm_filter(target, tp, lra)
    if not base or base == "anull":
        return ln
    return base + "," + ln


def is_loudnorm_chain(af):
    return "loudnorm=" in str(af or "")


# ================================================================== v2.3.62 — 🔊 말소리 잡음 제거
# 성재님 2026-12-28 — 머니체크 TV 쇼츠 `eNTiJ63Bnu4` "잡음이있어" → "지지직거리는소리".
#   · 저역 럼블·고역 히스·배경 노이즈를 걷어 내고(-14 LUFS · TP -1.5) 리미터로 피크 찢어짐을 막는다.
#   · `cleanup_filter()` — highpass=f=70,lowpass=f=14000,afftdn=nr=12:nf=-25:tn=0
#   · `final_af(base_af)` — 최종 합성 -af 체인(기존 페이드 + 잡음 제거 + loudnorm + alimiter)
#   · video._mux_audio 와 쇼츠 굽기(make_card_shorts·make_shorts)가 이 체인을 쓴다
CLEANUP_HP = 70              # Hz — 우렁찬 저역 럼블·험밍 제거
CLEANUP_LP = 14000           # Hz — 고역 히스 제거
CLEANUP_DENOISE = "afftdn=nr=12:nf=-25:tn=0"
CLEANUP_LIMIT = 0.891        # alimiter 선형 한계 ≈ -1.0 dBFS (AAC 뒤에도 피크 찢어짐 방지)
FINAL_TP = -1.5              # loudnorm TP


def cleanup_filter(hp=CLEANUP_HP, lp=CLEANUP_LP, denoise=True):
    """말소리 잡음 제거 접두 필터 — 고역 히스·저역 럼블·배경 노이즈."""
    parts = []
    try:
        if hp and float(hp) > 0:
            parts.append("highpass=f=%d" % int(hp))
    except Exception:
        pass
    try:
        if lp and float(lp) > 0:
            parts.append("lowpass=f=%d" % int(lp))
    except Exception:
        pass
    if denoise is True:
        parts.append(CLEANUP_DENOISE)
    elif denoise:
        parts.append(str(denoise))
    return ",".join(parts)


def final_af(base_af="", target=TARGET_LUFS, tp=FINAL_TP, lra=TARGET_LRA,
             denoise=True, limit=CLEANUP_LIMIT, cleanup=True):
    """v2.3.62 — 최종 합성 -af: 기존 페이드 → 잡음 제거 → loudnorm(-14 LUFS) → alimiter.

    v2.3.63 — loudnorm 뒤에 `aresample=48000` 으로 내리고 리미터는 `level=0:latency=1`
    (자동 레벨로 다시 올라가는 것을 막고, 리미터 지연 보상) — 피크가 -1 dB 아래로 진짜 잡힌다.
    """
    parts = []
    base = str(base_af or "").strip()
    if base and base != "anull":
        parts.append(base)
    if cleanup:
        c = cleanup_filter(denoise=denoise)
        if c:
            parts.append(c)
    parts.append(loudnorm_filter(target, tp, lra))
    if limit and float(limit) > 0:
        parts.append("aresample=%d" % SAMPLE_RATE)
        parts.append("alimiter=limit=%.3f:level=0:latency=1" % float(limit))
    return ",".join(parts)


def cleanup_prefix(denoise=False):
    """쇼츠처럼 이미 섞인 소리를 잘라 쓸 때의 가벼운 접두 체인(기본 highpass/lowpass)."""
    return cleanup_filter(denoise=denoise)
