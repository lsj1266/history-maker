# -*- coding: utf-8 -*-
"""v2.3.62 — 🔊 기존 영상 잡음(지지직) 제거 + 음량 보정 원격 수리 (원격 명령 kind: "audio_fix").

성재님 2026-12-28 — 머니체크 TV 쇼츠 `eNTiJ63Bnu4` "잡음이있어" → "지지직거리는소리".
  · "수정해서 다시올려" — 기존 공개본은 건드리지 않고, 소리만 고친 판을 일부공개로 새로 올린다.

흐름
  1. 로이는 `cmd` 브랜치 루트 `remote_cmd.json` 에 `kind: "audio_fix"` 명령을 올린다.
       {"id": "...", "kind": "audio_fix", "approved": true,
        "folder": "2026-12-26_1349_대한민국 제21대 대통령 선거",   # 또는 videoId
        "channelId": "moneycheck",
        "target": "shorts",            # shorts(기본) | main(분석만)
        "analysisOnly": true,          # true 면 재지 않기만 하고 소리 표본·통계만 배달
        "upload": true,                # 수리+업로드 (analysisOnly 가 아니면 필수 · 안전 가드)
        "publishMode": "youtube_unlisted",
        "minVersion": "2.3.62"}
  2. 영상공장이 approved · minVersion · upload 가 통과하면
     · 폴더의 `쇼츠_예고편.mp4`(또는 본편) 소리를 ffmpeg 로 읽어 **재기만** 한다
       (피크·클리핑·샘플 급점프(지지직)·대역별 에너지·-14 LUFS loudnorm 측정)
     · 소리 표본(mp3)과 `오디오수리.json`/`오디오수리.md` 를 `sync/history_previews/<…>_audiofix/` 에 올린다
     · analysisOnly 가 아니면: 고친 소리만 새 파일(`쇼츠_예고편_오디오수리.mp4`)로 만들어
       영상은 그대로 복사(-c:v copy) · 소리만 새로 인코딩 → 다시 재서 before/after 를 남기고
       `youtube_upload.upload_shorts` 로 지정 채널에 **일부공개** 로 올린다
  3. 유료 API 0회 (Typecast·Nano Banana·유료 Gemini 없음) · ffmpeg 만 쓴다.

원칙
  · 기존 파일(쇼츠_예고편.mp4 · 본편.mp4)은 절대 덮어쓰지 않는다 — 옆에 새 파일만 만든다
  · 기존 공개 영상의 삭제·공개상태 변경은 하지 않는다 (유튜브 삭제 API 를 부르지 않는다)
  · upload: true 를 명시하지 않으면 올리지 않는다 (안전 가드)
  · 본편(target: main)은 분석만 — 수정·업로드하지 않는다
  · 지정 채널의 토큰이 없으면 다른 채널 토큰으로 대신 올리지 않는다 (폴백 없음)
  · 같은 폴더·대상은 두 번 수리하지 않는다 (`force: true` 예외) — 원장 `.remote_audiofix.json`
"""
import json
import math
import os
import shutil
import subprocess
import tempfile
import time

from . import audio_norm as an_mod
from . import auto as auto_mod
from . import channels as channels_mod
from . import remote_upload as ru
from . import reshorts as reshorts_mod
from . import story as story_mod
from . import util

KIND = "audio_fix"
LEDGER_FILE = ".remote_audiofix.json"
REPORT_JSON = "오디오수리.json"
REPORT_MD = "오디오수리.md"
SHORTS_NAME = "쇼츠_예고편.mp4"
MAIN_NAME = "본편.mp4"
FIXED_NAME = "쇼츠_예고편_오디오수리.mp4"
META_JSON = "메타.json"
PREVIEW_KIND = "히스토리메이커 오디오 수리 보고"
PREVIEW_SUBDIR = os.path.join("검수", "오디오수리")
GH_PREFIX = "sync/history_previews"
SAMPLE_ORIG = "원본_오디오.mp3"
SAMPLE_FIXED = "수리_오디오.mp3"
SAMPLE_MAIN = "본편_앞부분_오디오.mp3"
SAMPLE_MAIN_SEC = 28.0
JUMP_THRESH = 0.30          # (옛) 샘플 사이 급점프 기준 — 지금은 clickEvents(국소 대비)를 쓴다
CLICK_RATIO = 8.0           # 국소 10ms 평균 급점프의 몇 배를 클릭으로 볼까
CLICK_FLOOR = 0.15          # 아무리 작은 급점프라도 이 아래는 클릭으로 안 봄 (RMS 0.1 기준)
CLICK_WIN_SEC = 0.010
CLICK_MAX_SEC = 120.0       # 클릭·대역 분석은 앞 120초만 (메모리 안전)
DECODE_SR = 48000
EXTRA_TAIL_SEC = 0.0

_LOCK = None


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _version():
    try:
        from . import version as version_mod
        return str(getattr(version_mod, "VERSION", "") or "")
    except Exception:
        return ""


def _db(v):
    try:
        v = float(v)
    except Exception:
        return None
    if v <= 0:
        return -120.0
    return round(20.0 * math.log10(v), 2)


def _num(v):
    """loudnorm 문자열 → float (실패·inf 는 None)."""
    try:
        x = float(str(v).strip())
    except Exception:
        return None
    if math.isnan(x) or math.isinf(x):
        return None
    return round(x, 2)


# ================================================================== 명령 검증
def validate(cmd):
    """audio_fix 명령 → {ok, code, error, target, analysisOnly, action, publishMode, publishAt}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — audio_fix 명령이 아닙니다"}
    target = str(cmd.get("target") or "shorts").strip().lower()
    if target in ("쇼츠", "short"):
        target = "shorts"
    elif target in ("본편", "video", "long", "longform"):
        target = "main"
    if target not in ("shorts", "main"):
        return {"ok": False, "code": "bad_target",
                "error": "bad_target — target 은 shorts 또는 main 만 됩니다: %s" % target[:20]}
    analysis_only = bool(cmd.get("analysisOnly"))
    if not analysis_only and target != "shorts":
        return {"ok": False, "code": "main_upload_blocked",
                "error": "main_upload_blocked — 본편(target: main)은 분석만 합니다 (수정·업로드 안 함). "
                         "쇼츠를 고치려면 target: shorts 로 명령해 주세요"}
    if not analysis_only and cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 오디오 수리는 upload:true 를 명시해야 실행합니다 (안전 가드)"}
    pm = str(cmd.get("publishMode") or "").strip().lower() or "youtube_unlisted"
    action = ru.publish_action(pm)
    if not action:
        return {"ok": False, "code": "unsupported_publish_mode",
                "error": "unsupported_publish_mode — publishMode 는 youtube_unlisted · "
                         "youtube_schedule · public 중 하나여야 합니다 (받은 값: %s)" % (pm or "없음")}
    publish_at = str(cmd.get("publishAt") or "").strip()[:40]
    if action == "scheduled" and not publish_at:
        return {"ok": False, "code": "publish_at_missing",
                "error": "publish_at_missing — youtube_schedule 은 publishAt(예약 시각)이 필요합니다"}
    if not (str(cmd.get("folder") or "").strip() or str(cmd.get("videoId") or "").strip()
            or str(cmd.get("shortsId") or "").strip() or str(cmd.get("taskId") or "").strip()):
        return {"ok": False, "code": "target_missing",
                "error": "target_missing — folder · videoId · shortsId · taskId 중 하나가 필요합니다"}
    return {"ok": True, "code": "", "error": "", "target": target, "analysisOnly": analysis_only,
            "action": action, "publishMode": pm, "publishAt": publish_at}


def find_folder(cmd, base=None, settings=None):
    """명령의 folder(폴더 이름·경로) · videoId(본편 ID) · shortsId · taskId → 실제 폴더."""
    cmd = cmd if isinstance(cmd, dict) else {}
    base = base or util.BASE
    search_root = os.path.join(base, "영상") if base else getattr(util, "OUTPUT_ROOT", "")
    if not os.path.isdir(search_root):
        search_root = getattr(util, "OUTPUT_ROOT", "")
    name = str(cmd.get("folder") or "").strip()
    tid = str(cmd.get("taskId") or "").strip()
    if name or tid:
        try:
            from . import reassemble as reassemble_mod
            hit = reassemble_mod.find_folder(name, base=search_root, settings=settings, task_id=tid)
        except Exception:
            hit = ""
        if hit and os.path.isdir(hit):
            return os.path.abspath(hit)
    vid = str(cmd.get("videoId") or "").strip()
    if vid:
        try:
            t = reshorts_mod.find_task_by_video(vid, base=base, settings=settings) or {}
        except Exception:
            t = {}
        fld = str(t.get("folder") or "")
        if fld and os.path.isdir(fld):
            return os.path.abspath(fld)
    sid = str(cmd.get("shortsId") or "").strip()
    if sid:
        try:
            hit = _folder_by_shorts_id(sid, base)
        except Exception:
            hit = ""
        if hit:
            return hit
    return ""


def _folder_by_shorts_id(sid, base):
    """제작이력·상태 파일에서 쇼츠 ID 로 폴더 찾기 (보조 경로)."""
    sid = str(sid or "").strip()
    if not sid:
        return ""
    try:
        root = os.path.join(base or util.BASE, "영상")
    except Exception:
        root = ""
    cands = []
    for base_dir in (base or util.BASE, os.path.join(base or util.BASE, "영상")):
        try:
            for fn in os.listdir(base_dir):
                if fn.endswith(".json") and ("제작이력" in fn or fn in ("메타.json",)):
                    cands.append(os.path.join(base_dir, fn))
        except Exception:
            pass
    for p in cands:
        try:
            d = util.read_json(p, {})
        except Exception:
            continue
        rows = d.get("videos") if isinstance(d, dict) else d
        for r in (rows or []):
            if not isinstance(r, dict):
                continue
            blob = json.dumps(r, ensure_ascii=False)
            if sid in blob and r.get("folder") and os.path.isdir(r.get("folder")):
                return os.path.abspath(r["folder"])
    return ""


# ================================================================== 소리 재기
def _run_bytes(cmd, timeout=600):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
    return p.returncode, p.stdout, (p.stderr or b"").decode("utf-8", "replace")


def probe_audio(path, ffprobe):
    """파일의 소리 스트림 정보 (코덱·표본율·채널·비트율·길이)."""
    info = {"width": 0, "height": 0, "duration": 0.0, "vc": "", "ac": "", "sr": 0, "ch": 0,
            "aBitrate": 0, "hasAudio": False, "hasVideo": False}
    p = subprocess.run([str(ffprobe), "-v", "error", "-print_format", "json",
                        "-show_format", "-show_streams", str(path)],
                       capture_output=True, text=True, timeout=120,
                       encoding="utf-8", errors="replace")
    d = json.loads(p.stdout or "{}")
    for st in (d.get("streams") or []):
        if st.get("codec_type") == "video":
            info["hasVideo"] = True
            info["vc"] = str(st.get("codec_name") or "")
            info["width"] = int(st.get("width") or 0)
            info["height"] = int(st.get("height") or 0)
        elif st.get("codec_type") == "audio":
            info["hasAudio"] = True
            info["ac"] = str(st.get("codec_name") or "")
            info["sr"] = int(st.get("sample_rate") or 0)
            info["ch"] = int(st.get("channels") or 0)
            try:
                info["aBitrate"] = int(st.get("bit_rate") or 0)
            except Exception:
                info["aBitrate"] = 0
    try:
        info["duration"] = round(float((d.get("format") or {}).get("duration") or 0.0), 3)
    except Exception:
        info["duration"] = 0.0
    return info


def decode_channels(path, ffmpeg, sr=DECODE_SR, max_sec=None, channels=None):
    """소리만 48kHz float32 로 읽는다 → (numpy 배열 (n, ch), 오류문).

    v2.3.64 — 예전엔 `-ac 1` 로 바로 모노로 줄였는데, ffmpeg 의 스테레오→모노 다운믹스는
    계수가 1/√2 라서 **같은 소리(L≈R)가 +3 dB 로 부풀었다**(가짜 피크·가짜 클리핑).
    이제는 채널 그대로 읽고(channels=스트림 채널 수), 피크·클리핑은 채널 기준,
    소리 분석은 단순 평균((L+R)/2)을 쓴다.
    """
    try:
        import numpy as np
    except Exception as ex:
        return None, "numpy 없음: %s" % str(ex)[:80]
    cmd = [str(ffmpeg), "-v", "error", "-i", str(path), "-vn"]
    if max_sec:
        cmd += ["-t", "%.3f" % float(max_sec)]
    cmd += ["-ar", str(int(sr)), "-f", "f32le", "-"]
    try:
        rc, out, err = _run_bytes(cmd, timeout=600)
    except Exception as ex:
        return None, str(ex)[:160]
    if rc != 0 or not out:
        return None, (err or "decode_failed")[:200]
    x = np.frombuffer(out, dtype="<f4").astype("float64")
    try:
        ch = int(channels or 0)
    except Exception:
        ch = 0
    if ch <= 0:
        ch = 1
    while ch > 1 and len(x) % ch != 0 and ch > 1:
        ch -= 1
    if ch > 1:
        n = len(x) // ch
        x = x[:n * ch].reshape(n, ch)
    else:
        x = x.reshape(-1, 1)
    return x, ""


def decode_mono(path, ffmpeg, sr=DECODE_SR, max_sec=None):
    """소리만 48kHz 모노(채널 단순 평균)로 읽는다 → (numpy 배열, 오류문)."""
    arr, err = decode_channels(path, ffmpeg, sr=sr, max_sec=max_sec)
    if arr is None:
        return None, err
    return (arr.mean(axis=1) if arr.shape[1] > 1 else arr[:, 0]), ""


def stats_from_samples(x, sr=DECODE_SR):
    """소리 표본 통계 — 피크·클리핑·급점프(지지직)·대역별 에너지·프레임 바닥."""
    import numpy as np
    n = int(len(x))
    out = {"samples": n, "sr": int(sr), "seconds": round(n / float(sr), 2) if sr else 0.0}
    if n <= 0:
        return out
    ax = np.abs(x)
    peak = float(ax.max())
    rms = float(np.sqrt(np.mean(x * x)))
    clipped = int((ax >= 0.999).sum())
    out.update({
        "peak": round(peak, 4), "peakDb": _db(peak), "rmsDb": _db(rms),
        "dcOffset": round(float(np.mean(x)), 5),
        "clippedSamples": clipped,
        "nearClipSamples": int((ax >= 0.98).sum()),
        "clipPct": round(100.0 * float(clipped) / n, 4),
        "crestDb": round((_db(peak) or 0.0) - (_db(rms) or 0.0), 2),
    })
    flat = (ax >= 0.999).astype(np.int8)
    longest = 0
    if clipped:
        edges = np.flatnonzero(np.diff(np.concatenate(([0], flat, [0]))))
        if len(edges) >= 2:
            longest = int((edges[1::2] - edges[0::2]).max())
    out["longestClipRun"] = longest
    # 샘플 급점프(지지직·클릭) — 음량과 무관하게 RMS 0.1 로 맞춘 뒤 국소 10ms 대비 8배 넘는 튐만
    lim = min(n, int(sr * CLICK_MAX_SEC))
    if lim > 64:
        y = x[:lim] * (0.1 / (rms if rms > 1e-6 else 1.0))
        dy = np.abs(np.diff(y))
        w = max(8, int(sr * CLICK_WIN_SEC))
        half = w // 2
        cs = np.cumsum(np.concatenate(([0.0], dy)))
        k = np.arange(len(dy))
        hi = np.minimum(len(dy), k + half + 1)
        lo = np.maximum(0, k - half)
        c = (cs[hi] - cs[lo]) / np.maximum(1, hi - lo)
        thr = np.maximum(CLICK_FLOOR, CLICK_RATIO * c)
        idx = np.flatnonzero(dy > thr)
        ev = int(1 + (np.diff(idx) > 64).sum()) if len(idx) else 0
        out["maxJump"] = round(float(dy.max()), 3)
        out["clickEvents"] = ev
        out["clicksPerMin"] = round(ev * 60.0 * float(sr) / float(lim), 1)
    else:
        out["maxJump"] = 0.0
        out["clickEvents"] = 0
        out["clicksPerMin"] = 0.0
    # 대역별 에너지 비율 (앞 60초)
    m = min(n, int(sr) * 60)
    if m >= 2048:
        seg = x[:m] - float(np.mean(x[:m]))
        w = np.hanning(m)
        S = np.abs(np.fft.rfft(seg * w)) ** 2
        f = np.fft.rfftfreq(m, 1.0 / float(sr))
        tot = float(S.sum()) or 1e-20
        bands = (("sub_0_70", 0, 70), ("low_70_300", 70, 300), ("mid_300_3400", 300, 3400),
                 ("pres_3400_8000", 3400, 8000), ("high_8000_14000", 8000, 14000),
                 ("ultra_14000_up", 14000, max(14000.0, sr / 2.0)))
        bp = {}
        for key, a, b in bands:
            bp[key] = round(100.0 * float(S[(f >= a) & (f < b)].sum()) / tot, 2)
        out["bandPct"] = bp
        out["hfAbove8kPct"] = round(bp["high_8000_14000"] + bp["ultra_14000_up"], 2)
        hf = S[f >= 8000]
        wsum = float(np.sum(w * w)) or 1.0
        hf_rms = math.sqrt(max(0.0, 2.0 * float(hf.sum()) / (m * wsum)))
        out["hfRmsDb"] = _db(hf_rms)
    # 20ms 프레임 에너지 — 소음 바닥과 조용한 틈
    fl = max(1, int(sr * 0.02))
    nf = n // fl
    if nf >= 10:
        fr = x[:nf * fl].reshape(nf, fl)
        frms = np.sqrt(np.mean(fr * fr, axis=1))
        frdb = 20.0 * np.log10(np.maximum(frms, 1e-9))
        out["frameFloorDb"] = round(float(np.percentile(frdb, 5)), 2)
        out["frameMedianDb"] = round(float(np.percentile(frdb, 50)), 2)
        out["framePeakDb"] = round(float(np.percentile(frdb, 99)), 2)
        out["quietFramePct"] = round(100.0 * float((frdb < -45.0).mean()), 2)
    return out


def loudness_of_samples(x, sr, ffmpeg):
    """표본(1차원 모노 또는 (n, ch) 배열) → loudnorm 측정값 (input_i · input_tp · input_lra).

    v2.3.64 — 채널 수를 그대로 살려 wav 를 쓴다 (스테레오는 스테레오 loudness 로 재야 실제 음량).
    """
    import wave
    import numpy as np
    td = tempfile.mkdtemp(prefix="hm_afix_")
    path = os.path.join(td, "meas.wav")
    try:
        arr = np.asarray(x, dtype="float64")
        if arr.ndim == 1:
            arr = arr.reshape(-1, 1)
        ch = int(arr.shape[1]) if arr.ndim == 2 else 1
        data = (np.clip(arr, -1.0, 1.0) * 32767.0).astype("<i2")
        with wave.open(path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(2)
            w.setframerate(int(sr))
            w.writeframes(data.tobytes())
        return an_mod.measure_loudness(ffmpeg, path) or {}
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:120]}
    finally:
        shutil.rmtree(td, ignore_errors=True)


def analyze_file(path, ffmpeg, ffprobe, max_sec=None):
    """파일 한 개 → 재기 결과 dict (probe · stats · lufs/truePeak/lra).

    v2.3.64 — 채널 그대로 읽어 피크·클리핑은 채널 기준, 소리 분석은 (L+R)/2 평균,
    loudnorm 음량 측정은 채널 그대로(스테레오는 스테레오)로 잰다.
    """
    out = {"path": str(path), "ok": False, "error": ""}
    try:
        out["probe"] = probe_audio(path, ffprobe)
    except Exception as ex:
        out["probe"] = {}
        out["error"] = "probe: %s" % str(ex)[:120]
    ch = int((out.get("probe") or {}).get("ch") or 1)
    arr, err = decode_channels(path, ffmpeg, sr=DECODE_SR, max_sec=max_sec, channels=ch)
    if arr is None:
        out["error"] = err or "decode_failed"
        return out
    x = arr.mean(axis=1) if arr.shape[1] > 1 else arr[:, 0]
    out.update(stats_from_samples(x, DECODE_SR))
    out["channels"] = int(arr.shape[1])
    if arr.shape[1] > 1:
        # 채널별 실제 피크 — 모노 평균은 채널이 같을 때 −3 dB 낮게 보인다
        import numpy as np
        ax = np.abs(arr)
        pk = float(ax.max())
        clipped = int((ax >= 0.999).sum())
        out.update({
            "peak": round(pk, 4), "peakDb": _db(pk),
            "clippedSamples": clipped, "nearClipSamples": int((ax >= 0.98).sum()),
            "clipPct": round(100.0 * float(clipped) / float(arr.size), 4),
        })
    meas = loudness_of_samples(arr, DECODE_SR, ffmpeg) or {}
    out["lufs"] = _num(meas.get("input_i"))
    out["truePeak"] = _num(meas.get("input_tp"))
    out["lra"] = _num(meas.get("input_lra"))
    out["ok"] = True
    return out


# ================================================================== 필터 고르기
def choose_filter(before=None, override=""):
    """before 통계를 보고 잡음 제거 체인을 고른다 (v2.3.62).

    · 언제나 highpass 70 · lowpass 14000 · afftdn(nr=12, nf=-25) · loudnorm(-14 LUFS, TP -1.5) · alimiter
    · 피크 찢어짐(클리핑)이 보이면 adeclip, 샘플 급점프(지지직)가 보이면 adeclick 을 앞에 더한다
    """
    ov = str(override or "").strip()
    if ov:
        return ov
    before = before or {}
    parts = ["highpass=f=%d" % an_mod.CLEANUP_HP, "lowpass=f=%d" % an_mod.CLEANUP_LP]
    clipped = int(before.get("clippedSamples") or 0)
    peak_db = before.get("peakDb")
    tp = before.get("truePeak")
    is_clipped = bool(clipped > 0
                      or (peak_db is not None and float(peak_db) >= -0.1)
                      or (tp is not None and float(tp) >= -0.5))
    if is_clipped:
        parts.append("adeclip=window=55:overlap=75:arorder=8:threshold=10")
    clicks = int(before.get("clickEvents") or 0)
    clicks_pm = before.get("clicksPerMin")
    try:
        clicks_pm = float(clicks_pm) if clicks_pm is not None else 0.0
    except Exception:
        clicks_pm = 0.0
    if is_clipped or clicks_pm >= 60.0 or clicks >= 3:
        parts.append("adeclick=window=55:overlap=75:arorder=2:threshold=2:burst=2")
    parts.append(str(an_mod.CLEANUP_DENOISE))
    parts.append("loudnorm=I=%.1f:TP=%.1f:LRA=%.0f" % (an_mod.TARGET_LUFS, an_mod.FINAL_TP,
                                                      an_mod.TARGET_LRA))
    # v2.3.63 — resample 뒤 리미터(자동 레벨 0 · 지연 보상) — 피크가 -1 dB 아래로 잡힌다
    parts.append("aresample=48000")
    parts.append("alimiter=limit=%.3f:level=0:latency=1" % an_mod.CLEANUP_LIMIT)
    return ",".join(parts)


def clean_file(src, dst, ffmpeg, ffprobe, af, log=None):
    """영상은 그대로 두고(-c:v copy) 소리만 필터를 씌워 새 파일로 → {ok, path, filter, error}."""
    out = {"ok": False, "path": str(dst), "filter": str(af), "error": ""}
    log = log or (lambda *_: None)
    tmp = str(dst) + ".tmp.wav"
    try:
        cmd1 = [str(ffmpeg), "-v", "error", "-y", "-i", str(src), "-vn", "-af", str(af),
                "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", tmp]
        rc, _o, err = _run_bytes(cmd1, timeout=900)
        if rc != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) < 1000:
            out["error"] = "ffmpeg 소리 필터 실패: %s" % (err or ("종료코드 %s" % rc))[-300:]
            return out
        cmd2 = [str(ffmpeg), "-v", "error", "-y", "-i", str(src), "-i", tmp,
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-af", "apad", "-shortest", "-movflags", "+faststart", str(dst)]
        rc2, _o2, err2 = _run_bytes(cmd2, timeout=900)
        if rc2 != 0 or not os.path.isfile(dst) or os.path.getsize(dst) < 1000:
            out["error"] = "ffmpeg 합치기 실패: %s" % (err2 or ("종료코드 %s" % rc2))[-300:]
            return out
        out["ok"] = True
        out["bytes"] = os.path.getsize(dst)
        log("고친 소리로 새 파일을 만들었습니다: %s (%d바이트)" % (os.path.basename(dst), out["bytes"]))
        return out
    except Exception as ex:
        out["error"] = str(ex)[:200]
        return out
    finally:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except Exception:
            pass


def export_audio(src, dst_mp3, ffmpeg, max_sec=None):
    """소리 표본만 뽑는다 — mp3 128k (실패하면 m4a/aac)."""
    cmd = [str(ffmpeg), "-v", "error", "-y", "-i", str(src), "-vn"]
    if max_sec:
        cmd += ["-t", "%.3f" % float(max_sec)]
    cmd += ["-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "128k", str(dst_mp3)]
    try:
        rc, _o, _e = _run_bytes(cmd, timeout=300)
        if rc == 0 and os.path.isfile(dst_mp3) and os.path.getsize(dst_mp3) > 1000:
            return dst_mp3
    except Exception:
        pass
    alt = os.path.splitext(str(dst_mp3))[0] + ".m4a"
    cmd2 = [str(ffmpeg), "-v", "error", "-y", "-i", str(src), "-vn"]
    if max_sec:
        cmd2 += ["-t", "%.3f" % float(max_sec)]
    cmd2 += ["-ac", "2", "-ar", "44100", "-c:a", "aac", "-b:a", "128k", alt]
    try:
        rc2, _o2, _e2 = _run_bytes(cmd2, timeout=300)
        if rc2 == 0 and os.path.isfile(alt) and os.path.getsize(alt) > 1000:
            return alt
    except Exception:
        pass
    return ""


# ================================================================== 원장
def ledger_path(base=None):
    return os.path.join(base or util.BASE, LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    if not isinstance(d, dict):
        return {}
    rows = d.get("fixes")
    return rows if isinstance(rows, dict) else {}


def record_fix(key, entry, path=None):
    p = path or ledger_path()
    with _lock():
        rows = load_ledger(p)
        rows[str(key)] = entry
        util.write_json(p, {"fixes": rows, "updated": now_text()})
    return entry


def _lock():
    global _LOCK
    if _LOCK is None:
        import threading
        _LOCK = threading.Lock()
    return _LOCK


# ================================================================== 보고서
def _report_markdown(rep):
    r = rep or {}
    b = r.get("before") or {}
    a = r.get("after") or {}
    up = r.get("upload") or {}
    prev = r.get("previous") or {}
    L = ["# 🔊 %s — 오디오 수리 보고 (v%s)" % (r.get("title") or "제목 없음", r.get("version") or ""), ""]
    L.append("- 만든 때: %s · 채널: %s (%s)" % (r.get("created", ""), r.get("channelName") or "-",
                                             r.get("channelId") or "-"))
    L.append("- 대상: %s · %s" % (r.get("file") or "-", "분석만" if r.get("analysisOnly") else "수리"))
    L.append("- 이전 영상(그대로 둠): %s" % (prev.get("shortsUrl") or "-"))
    L.append("- 본편(그대로 둠): %s" % (prev.get("mainUrl") or "-"))
    if up.get("url"):
        L.append("- 새 일부공개 영상: **%s** (%s)" % (up.get("url"), up.get("privacy") or up.get("action") or "-"))
    L.append("")
    L.append("## 소리 재기 (전 → 후)")
    for key, label, unit in (("lufs", "음량 LUFS", ""), ("truePeak", "트루피크 dBTP", ""),
                             ("peakDb", "최대 피크 dBFS", ""), ("rmsDb", "RMS dBFS", ""),
                             ("clippedSamples", "찢어진 샘플(클리핑)", "개"),
                             ("clipPct", "클리핑 비율", "%"),
                             ("clickEvents", "지지직 클릭", "건"),
                             ("clicksPerMin", "클릭/분", "건"),
                             ("hfAbove8kPct", "8kHz 위 에너지 비율", "%"),
                             ("hfRmsDb", "8kHz 위 절대 레벨 dBFS", ""),
                             ("frameFloorDb", "소음 바닥(20ms 프레임 5%) dBFS", ""),
                             ("quietFramePct", "조용한 틈(-45dB 아래) 비율", "%")):
        bv = b.get(key)
        av = a.get(key) if a else None
        if bv is None and av is None:
            continue
        L.append("- %s: %s%s → %s%s" % (label, bv if bv is not None else "-", unit,
                                         av if av is not None else "-", unit))
    if r.get("filter"):
        L += ["", "필터: `%s`" % r.get("filter")]
    if r.get("mainBefore"):
        mb = r.get("mainBefore") or {}
        L += ["", "## 본편 앞부분(=쇼츠가 가져온 대목) 재기",
              "- LUFS %s · 트루피크 %s · 클리핑 %s개 · 클릭 %s건 · 8kHz 위 %s%%" % (
                  mb.get("lufs"), mb.get("truePeak"), mb.get("clippedSamples"),
                  mb.get("clickEvents"), mb.get("hfAbove8kPct"))]
    if r.get("samples"):
        L += ["", "## 표본 파일", ", ".join(r.get("samples") or [])]
    L += ["", "## 로그"] + ["- %s" % x for x in (r.get("logTail") or [])[-30:]]
    return "\n".join(L) + "\n"


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def _push_preview(rep, files, settings, log=None):
    """sync/history_previews/<…>_audiofix/ 로 보고서·표본을 올린다 → {ok, folder, commit, error}."""
    out = {"ok": False, "folder": "", "commit": "", "error": ""}
    try:
        gh, folder_remote = share_gh_files(rep, files)
    except Exception as ex:
        out["error"] = str(ex)[:160]
        return out
    out["folder"] = folder_remote
    cfg = _share_mod().github_cfg(settings if isinstance(settings, dict) else util.load_settings(),
                                  force=True)
    if not cfg.get("enabled"):
        out["error"] = "깃허브 토큰이 없어 보고를 올리지 못했습니다"
        return out
    try:
        res = _share_mod().push_github(gh, cfg,
                                       message="오디오 수리: %s" % str(rep.get("title") or "")[:40],
                                       log=log) or {}
    except Exception as ex:
        res = {"ok": False, "error": str(ex)[:160]}
    out["ok"] = bool(res.get("ok"))
    out["commit"] = str(res.get("commit") or "")
    out["error"] = "" if out["ok"] else str(res.get("error") or "")[:160]
    return out


def _share_mod():
    from . import share as share_mod
    return share_mod


def share_gh_files(rep, files, prefix=None):
    """보고서·표본 → ([(repo path, bytes)], 원격 폴더). 큰 파일(3MB↑)은 건너뛴다."""
    prefix = (prefix or GH_PREFIX).strip("/")
    folder = "%s/%s" % (prefix, _share_mod().slug(str(rep.get("id") or rep.get("created") or ""),
                                                 str(rep.get("title") or "")))
    out = []
    for name, data in (files or {}).items():
        if data is None:
            continue
        if len(data) > 3 * 1024 * 1024:
            continue
        out.append(("%s/%s" % (folder, name), data))
    return out, folder


# ================================================================== 실행
def _fail(code, message, key=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": key, "topics": []}


def _build_result(meta, report, prof, folder):
    """업로드 문구용 result — reshorts 와 같은 규칙(제목 + ' #Shorts' · 본편 링크 설명 · 태그)."""
    meta = meta if isinstance(meta, dict) else {}
    report = report if isinstance(report, dict) else {}
    title = str(meta.get("title") or report.get("title") or "").strip()
    titles = [str(x).strip() for x in (meta.get("titles") or []) if str(x or "").strip()]
    if not titles:
        titles = [title] if title else []
    return {
        "title": title,
        "titles": titles,
        "mode": str(meta.get("mode") or report.get("mode") or "health").strip(),
        "preset": str(meta.get("preset") or ""),
        "description": str(meta.get("description") or ""),
        "hashtags": list(meta.get("hashtags") or report.get("hashtags") or []),
        "tags": list(meta.get("tags") or []),
        "video": MAIN_NAME,
        "shorts": SHORTS_NAME,
        "thumbnail": "썸네일.png",
        "folder": folder,
        "duration": int(meta.get("duration") or report.get("duration") or 0),
        "channelId": str((prof or {}).get("id") or report.get("channelId") or ""),
        "channelName": str((prof or {}).get("name") or report.get("channelName") or ""),
        "youtubeUrl": str(report.get("youtubeUrl") or ""),
    }


def run(cmd, settings=None, base=None, ledger_path_=None,
        status_fn=None, token_fn=None, token_reader=None, upload_fn=None,
        on_progress=None, log=None, ffmpeg=None, ffprobe=None,
        publish_preview=True, extra_logs=None):
    """audio_fix 명령 1건 → {ok, code, error, message, url, batchId, topics, detail}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = list(extra_logs or [])
    log = log or (lambda *_: None)

    def _log(msg):
        s = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
        logs.append(s)
        try:
            log(str(msg))
        except Exception:
            pass

    def _prog(msg):
        try:
            if on_progress:
                on_progress(str(msg))
        except Exception:
            pass
        _log(str(msg))

    v = validate(cmd)
    if not v.get("ok"):
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 audio_fix 명령입니다")

    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or util.BASE
    folder = find_folder(cmd, base=base, settings=s)
    if not folder:
        return _fail("folder_not_found",
                     "folder_not_found — 대상 폴더를 찾지 못했습니다 (folder=%s videoId=%s)"
                     % (str(cmd.get("folder") or "")[:60], str(cmd.get("videoId") or "")[:20]))
    key = os.path.basename(folder.rstrip("\\/"))
    analysis_only = bool(v["analysisOnly"])
    target = v["target"]
    src_name = SHORTS_NAME if target == "shorts" else MAIN_NAME
    src_path = os.path.join(folder, src_name)
    if not os.path.isfile(src_path):
        return _fail("source_missing", "source_missing — %s 파일이 없습니다: %s" % (src_name, folder), key)
    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = util.find_ffmpeg(_log)
    if not ffmpeg or not ffprobe:
        return _fail("no_ffmpeg", "no_ffmpeg — ffmpeg 를 찾지 못했습니다", key)

    meta = util.read_json(os.path.join(folder, META_JSON), {}) or {}
    report, _rp = reshorts_mod.load_report(folder, {}, meta)
    report = report if isinstance(report, dict) else {}
    channel_ref = str(cmd.get("channelId") or report.get("channelId") or "").strip()
    prof = None
    try:
        prof = channels_mod.resolve(s, channel_ref, profiles=channels_mod.normalize(s)) if channel_ref else None
    except Exception:
        prof = None
    ch_name = str((prof or {}).get("name") or channel_ref or "")
    title = str(meta.get("title") or report.get("title") or key)
    prev_shorts_id = str(report.get("upload", {}).get("videoId") or "") if str(report.get("shorts") or "") == SHORTS_NAME else ""
    prev_shorts_url = str(report.get("shortsUrl") or "")
    main_url = str(report.get("youtubeUrl") or "")

    # 원장 — 같은 폴더·대상은 두 번 수리하지 않는다 (force 예외)
    force = cmd.get("force") is True
    lp = ledger_path_ or ledger_path(base)
    led_key = "%s|%s" % (key, target)
    if not analysis_only and not force:
        old = load_ledger(lp).get(led_key) or {}
        if old.get("url"):
            msg = "already_fixed — 이미 오디오를 수리해 올렸습니다 (%s). force:true 이면 다시 합니다." % old.get("url")
            _log(msg)
            return {"ok": True, "skipped": True, "code": "already_fixed", "message": msg,
                    "url": old.get("url") or "", "batchId": key, "topics": [old.get("url") or msg]}

    _prog("오디오 재는 중: %s" % src_name)
    before = analyze_file(src_path, ffmpeg, ffprobe)
    if not before.get("ok"):
        return _fail("analysis_failed", "analysis_failed — 소리를 읽지 못했습니다: %s"
                     % str(before.get("error") or "")[:160], key)
    _log("전: LUFS %s · 트루피크 %s · 클리핑 %s개 · 클릭 %s건(분 %.1f) · 8kHz 위 %s%%" % (
        before.get("lufs"), before.get("truePeak"), before.get("clippedSamples"),
        before.get("clickEvents"), before.get("clicksPerMin") or 0, before.get("hfAbove8kPct")))

    main_before = {}
    if target == "shorts" and os.path.isfile(os.path.join(folder, MAIN_NAME)):
        # 쇼츠가 가져온 대목(앞 28초)이 본편에도 같은 잡음이 있는지 비교용
        try:
            main_before = analyze_file(os.path.join(folder, MAIN_NAME), ffmpeg, ffprobe,
                                       max_sec=SAMPLE_MAIN_SEC)
            if main_before.get("ok"):
                _log("본편 앞 %.0f초: LUFS %s · 트루피크 %s · 클리핑 %s개 · 클릭 %s건 · 8kHz 위 %s%%" % (
                    SAMPLE_MAIN_SEC, main_before.get("lufs"), main_before.get("truePeak"),
                    main_before.get("clippedSamples"), main_before.get("clickEvents"),
                    main_before.get("hfAbove8kPct")))
        except Exception as ex:
            main_before = {"ok": False, "error": str(ex)[:120]}

    filter_chain = choose_filter(before, override=str(cmd.get("filter") or ""))
    _log("필터: %s" % filter_chain)

    after = {}
    fixed_path = ""
    upload_info = {}
    action = v["action"]
    privacy = "private" if action in ("scheduled", "golden") else (
        "public" if action == "public" else "unlisted")

    if not analysis_only:
        # 채널·OAuth 확인 — 지정 채널 토큰이 없으면 다른 채널로 대신 올리지 않는다
        if not prof:
            return _fail("channel_not_found",
                         "channel_not_found — channelId '%s' 에 해당하는 채널 프로필이 없습니다"
                         % channel_ref[:40], key)
        mode = story_mod.normalize_mode(report.get("mode") or meta.get("mode") or s.get("mode") or "health")
        ch_arg = "" if prof.get("inherit_mode_tokens") else str(prof["id"])
        token_file = channels_mod.token_file_name(prof, mode, story_mod.MODE_TOKEN.get(mode, "")) or ""
        try:
            st = (status_fn(mode, ch_arg) if status_fn else {}) or {}
        except Exception as ex:
            st = {"connected": False, "state": "error", "reason": str(ex)[:120]}
        if not st.get("connected"):
            reason = str(st.get("reason") or "유튜브 연결이 없습니다")[:100]
            code = "oauth_expired" if str(st.get("state") or "") == "expired" else "oauth_missing"
            return _fail(code, "%s — '%s' 유튜브 OAuth 연결을 확인해 주세요 (%s)"
                         % (code, ch_name, reason or token_file), key)
        try:
            tok_info = (token_reader(mode, ch_arg) if token_reader else {}) or {}
        except Exception:
            tok_info = {}
        tok_ch = tok_info.get("channel") if isinstance(tok_info, dict) else None
        want_id = str(prof.get("youtube_channel_id") or "").strip()
        got_id = str((tok_ch or {}).get("id") or "").strip() if isinstance(tok_ch, dict) else ""
        if want_id and got_id and want_id != got_id:
            return _fail("oauth_channel_mismatch",
                         "oauth_channel_mismatch — '%s' 토큰이 다른 채널(%s)에 연결돼 있습니다"
                         % (ch_name, str((tok_ch or {}).get("title") or got_id)[:40]), key)
        try:
            token = token_fn(mode, ch_arg) if token_fn else ""
        except Exception as ex:
            return _fail("oauth_token_failed", "oauth_token_failed — '%s' 토큰 갱신 실패: %s"
                         % (ch_name, str(ex)[:110]), key)
        if not token:
            return _fail("oauth_token_failed",
                         "oauth_token_failed — '%s' 액세스 토큰을 받지 못했습니다" % ch_name, key)

        _prog("잡음 지우는 중…")
        fixed_path = os.path.join(folder, FIXED_NAME)
        cl = clean_file(src_path, fixed_path, ffmpeg, ffprobe, filter_chain, log=_log)
        if not cl.get("ok"):
            return _fail("clean_failed", "clean_failed — %s" % str(cl.get("error") or "")[:200], key)
        _prog("고친 소리 다시 재는 중…")
        after = analyze_file(fixed_path, ffmpeg, ffprobe)
        if not after.get("ok"):
            return _fail("after_failed", "after_failed — 고친 파일을 읽지 못했습니다: %s"
                         % str(after.get("error") or "")[:160], key)
        lo, hi = before.get("lufs"), after.get("lufs")
        _log("후: LUFS %s · 트루피크 %s · 클리핑 %s개 · 클릭 %s건(분 %.1f) · 8kHz 위 %s%%" % (
            hi, after.get("truePeak"), after.get("clippedSamples"), after.get("clickEvents"),
            after.get("clicksPerMin") or 0, after.get("hfAbove8kPct")))
        # 영상 스트림이 그대로 복사됐는지 (해상도·길이)
        pb, pa = before.get("probe") or {}, after.get("probe") or {}
        if (pa.get("width"), pa.get("height")) != (pb.get("width"), pb.get("height")):
            return _fail("video_changed", "video_changed — 고친 파일의 영상 크기가 달라졌습니다 (%sx%s → %sx%s)"
                         % (pb.get("width"), pb.get("height"), pa.get("width"), pa.get("height")), key)
        if abs(float(pa.get("duration") or 0) - float(pb.get("duration") or 0)) > 0.5:
            return _fail("length_changed", "length_changed — 고친 파일의 길이가 달라졌습니다 (%.2f → %.2f)"
                         % (float(pb.get("duration") or 0), float(pa.get("duration") or 0)), key)
        # 안전 점검: 고친 뒤에도 찢어지거나 클리핑이 늘면 올리지 않는다
        if after.get("clippedSamples", 0) > max(0, before.get("clippedSamples", 0)):
            return _fail("not_improved", "not_improved — 고친 파일에서 클리핑이 %s개 늘었습니다"
                         % after.get("clippedSamples"), key)

        payload_result = _build_result(meta, report, prof, folder)
        payload = auto_mod.upload_payload(payload_result, mode=mode)
        up_title = str(payload.get("shorts_title") or "")[:100]
        up_main_url = main_url or payload_result.get("youtubeUrl") or ""
        up_desc = auto_mod.shorts_description(payload, up_main_url, payload.get("title") or "")
        up_tags = list(payload.get("tags") or [])
        if upload_fn is None:
            return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", key)
        _prog("새 일부공개 영상 올리는 중: %s" % up_title[:40])
        try:
            up = upload_fn(fixed_path, up_title, up_desc, up_tags, privacy,
                           v["publishAt"] if action == "scheduled" else None, token, _log) or {}
        except Exception as ex:
            return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], key)
        vid = str(up.get("videoId") or "")
        if not vid:
            why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
            return _fail("upload_failed", "upload_failed — 새 영상이 올라가지 않았습니다 (%s)" % why, key)
        url = str(up.get("url") or ("https://youtu.be/%s" % vid))
        upload_info = {"status": "done", "action": action, "videoId": vid, "url": url,
                       "privacy": str(up.get("privacy") or privacy),
                       "publishAt": str(up.get("publishAt") or v["publishAt"] or ""),
                       "title": up_title}
        _log("올림: %s (%s)" % (url, upload_info["privacy"]))

    # ---------------- 보고서
    created = now_text()
    rep = {
        "kind": PREVIEW_KIND,
        "version": _version(),
        "id": "%s_audiofix" % key,
        "created": created,
        "title": title,
        "channelId": str((prof or {}).get("id") or channel_ref or ""),
        "channelName": ch_name,
        "mode": "health",
        "folder": folder,
        "target": target,
        "file": src_name,
        "fixedFile": os.path.basename(fixed_path) if fixed_path else "",
        "analysisOnly": analysis_only,
        "previous": {"shortsId": prev_shorts_id, "shortsUrl": prev_shorts_url,
                     "mainUrl": main_url, "untouched": True},
        "before": before,
        "mainBefore": main_before if main_before.get("ok") else {},
        "after": after,
        "filter": filter_chain,
        "upload": upload_info,
        "samples": [],
        "logTail": [str(x)[:300] for x in logs[-60:]],
    }

    samples = {}
    if publish_preview:
        _prog("보고서·소리 표본 정리 중…")
        work = os.path.join(folder, PREVIEW_SUBDIR)
        try:
            os.makedirs(work, exist_ok=True)
        except Exception:
            pass
        try:
            p = export_audio(src_path, os.path.join(work, SAMPLE_ORIG), ffmpeg)
            if p and os.path.isfile(p):
                with open(p, "rb") as fh:
                    samples[os.path.basename(p)] = fh.read()
        except Exception as ex:
            _log("원본 표본 실패: %s" % str(ex)[:100])
        if fixed_path and os.path.isfile(fixed_path):
            try:
                p = export_audio(fixed_path, os.path.join(work, SAMPLE_FIXED), ffmpeg)
                if p and os.path.isfile(p):
                    with open(p, "rb") as fh:
                        samples[os.path.basename(p)] = fh.read()
            except Exception as ex:
                _log("수리 표본 실패: %s" % str(ex)[:100])
        if main_before.get("ok"):
            try:
                p = export_audio(os.path.join(folder, MAIN_NAME), os.path.join(work, SAMPLE_MAIN),
                                 ffmpeg, max_sec=SAMPLE_MAIN_SEC)
                if p and os.path.isfile(p):
                    with open(p, "rb") as fh:
                        samples[os.path.basename(p)] = fh.read()
            except Exception as ex:
                _log("본편 표본 실패: %s" % str(ex)[:100])
        rep["samples"] = sorted(samples.keys())
        files = {REPORT_JSON: _json_bytes(rep), REPORT_MD: _report_markdown(rep).encode("utf-8")}
        files.update(samples)
        try:
            prev = _push_preview(rep, files, s, log=_log) or {}
        except Exception as ex:
            prev = {"ok": False, "error": str(ex)[:160]}
        rep["preview"] = {"ok": bool(prev.get("ok")), "folder": str(prev.get("folder") or ""),
                          "commit": str(prev.get("commit") or ""), "error": str(prev.get("error") or "")}
        try:
            util.write_json(os.path.join(folder, REPORT_JSON), rep)
            with open(os.path.join(folder, REPORT_MD), "w", encoding="utf-8") as f:
                f.write(_report_markdown(rep))
        except Exception:
            pass
    if not publish_preview:
        try:
            util.write_json(os.path.join(folder, REPORT_JSON), rep)
        except Exception:
            pass

    if not analysis_only:
        try:
            record_fix(led_key, {
                "folder": folder, "target": target, "videoId": upload_info.get("videoId") or "",
                "url": upload_info.get("url") or "", "privacy": upload_info.get("privacy") or "",
                "previous": prev_shorts_url, "filter": filter_chain, "at": created,
                "before": {k: before.get(k) for k in ("lufs", "truePeak", "clippedSamples",
                                                      "clickEvents", "hfAbove8kPct")},
                "after": {k: after.get(k) for k in ("lufs", "truePeak", "clippedSamples",
                                                    "clickEvents", "hfAbove8kPct")},
            }, lp)
        except Exception as ex:
            _log("원장 기록 실패: %s" % str(ex)[:120])
        msg = "오디오 수리 완료 · %s · %s · LUFS %s→%s · 클리핑 %s→%s · 지지직 %s→%s" % (
            upload_info.get("url"), upload_info.get("privacy"),
            before.get("lufs"), after.get("lufs"),
            before.get("clippedSamples"), after.get("clippedSamples"),
            before.get("clickEvents"), after.get("clickEvents"))
        return {"ok": True, "code": "fixed", "videoId": upload_info.get("videoId") or "",
                "shortsId": upload_info.get("videoId") or "", "url": upload_info.get("url") or "",
                "shortsUrl": upload_info.get("url") or "", "message": msg[:200], "batchId": key,
                "topics": [upload_info.get("url") or "", msg[:120]], "detail": rep,
                "report": rep, "preview": rep.get("preview") or {}, "logs": logs}

    # 분석만
    msg = "오디오 분석만 · %s · LUFS %s · 트루피크 %s · 클리핑 %s개 · 클릭 %s건(분 %.1f) · 8kHz 위 %s%% · 표본 %d개" % (
        key, before.get("lufs"), before.get("truePeak"), before.get("clippedSamples"),
        before.get("clickEvents"), before.get("clicksPerMin") or 0, before.get("hfAbove8kPct"),
        len(rep.get("samples") or []))
    return {"ok": True, "code": "analyzed", "message": msg[:200], "batchId": key,
            "topics": [key], "detail": rep, "report": rep,
            "preview": rep.get("preview") or {}, "logs": logs}
