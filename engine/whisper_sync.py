# -*- coding: utf-8 -*-
"""v2.3.15 — 0원 정밀 싱크: faster-whisper 로 실제 음성을 듣고 문장·장면 시각을 맞춘다.

성재님: "Whisper(faster-whisper) 정밀 음성-자막/장면 싱크 … 자동 설치·연동
(미설치 시 자동 설치, 실패 시 기존 FFmpeg/성우 길이 기반 안전 폴백) … CPU 환경에서도 안정적".

원칙
  · 버튼·설정을 늘리지 않는다 — 기존 원클릭 제작 흐름 안에서 자동으로만 동작한다.
  · 0원: pip 자동 설치 + Hugging Face 의 무료 Whisper 모델(기본 base/small 중 메모리에 맞게).
  · CPU 안전: int8 연산 · 스레드 수 제한 · 메모리 부족하면 건너뜀 · 시간 제한 초과 시 기존
    '실측 장면/문장 wav 길이' 타임라인을 그대로 쓴다(안전 폴백).
  · 어떤 경우에도 예외를 던지지 않는다 — 제작을 막지 않는다.
"""
import gc
import os

from . import sysguard

STATE = {"checked": False, "installed": False, "installing": False, "error": "",
         "last": {}}
_MODEL_CACHE = {"size": "", "model": None}     # 같은 편/다음 편에서 모델 재사용(메모리 1개만)

MODEL_SIZE_DEFAULT = "base"        # base(약 75MB) — 한국어 인식·CPU 속도 균형
MAX_SEGMENTS = 1200
MIN_FREE_GB = 1.0                  # 남은 메모리가 이보다 적으면 Whisper 를 건너뛴다


def _log(log, msg):
    if log:
        try:
            log(msg)
        except Exception:
            pass


def installed():
    """faster-whisper 를 지금 쓸 수 있는가."""
    if STATE.get("installed"):
        return True
    ok = sysguard.has_module("faster_whisper")
    STATE["installed"] = bool(ok)
    return STATE["installed"]


def warm_up_async(log=None):
    """미설치면 백그라운드로 pip 자동 설치를 시작한다(제작은 멈추지 않는다)."""
    if installed():
        return None
    if STATE.get("installing"):
        return None
    if not sysguard.install_allowed():
        return None
    STATE["installing"] = True

    def _run():
        try:
            if not sysguard.has_module("faster_whisper"):
                sysguard.pip_install(["faster-whisper"], timeout=420, log=log)
            STATE["installed"] = sysguard.has_module("faster_whisper")
            if STATE["installed"]:
                _log(log, "Whisper(faster-whisper) 자동 설치 완료 — 다음 제작부터 정밀 싱크에 씁니다")
            else:
                STATE["error"] = "자동 설치 실패 — 기존 실측 음성 길이 기준으로 싱크합니다"
        except Exception as ex:
            STATE["error"] = str(ex)[:120]
        finally:
            STATE["installing"] = False

    return sysguard.run_async(_run, name="hm-whisper-install")


def pick_model(duration=0.0, log=None):
    """메모리·영상 길이에 맞는 Whisper 모델 크기."""
    env = str(os.environ.get("HM_WHISPER_MODEL") or "").strip()
    if env:
        return env
    try:
        mem = sysguard.mem_available_gb()
    except Exception:
        mem = 4.0
    if mem < 2.0:
        return "tiny"
    # 기본은 base(약 75MB · CPU 에서 빠름). 더 정확히 원하면 환경변수 HM_WHISPER_MODEL=small
    return MODEL_SIZE_DEFAULT


def _load_audio_16k(wav, log=None):
    """wav → 16kHz 모노 float32 numpy 배열.

    faster-whisper 의 파일 디코더(PyAV)가 버전에 따라 깨지는 경우가 있어
    ffmpeg 으로 직접 디코드해 안전하게 넘긴다(CPU 전용 · 메모리 작게).
    """
    import numpy as np
    import subprocess
    try:
        from .util import find_ffmpeg
        ffmpeg, _probe = find_ffmpeg(log)
    except Exception:
        ffmpeg = "ffmpeg"
    cmd = [ffmpeg or "ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "16000",
           "-f", "s16le", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180).stdout
    if not raw:
        raise RuntimeError("음성을 16kHz 로 변환하지 못했습니다")
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


def _transcribe_sync(wav, model_size, log, should_stop):
    from faster_whisper import WhisperModel
    cpu = max(1, min(4, (os.cpu_count() or 2)))
    _log(log, "Whisper 정밀 분석 시작 (%s 모델 · CPU int8 · 스레드 %d)" % (model_size, cpu))
    audio = _load_audio_16k(wav, log)
    model = _MODEL_CACHE.get("model") if _MODEL_CACHE.get("size") == model_size else None
    if model is None:
        model = WhisperModel(model_size, device="cpu", compute_type="int8", cpu_threads=cpu)
        _MODEL_CACHE["size"] = model_size
        _MODEL_CACHE["model"] = model
    try:
        segments, _info = model.transcribe(
            audio, language="ko", word_timestamps=True, vad_filter=True, beam_size=1)
        out = []
        for i, sg in enumerate(segments):
            if should_stop and should_stop():
                break
            if i >= MAX_SEGMENTS:
                break
            words = []
            for w in (getattr(sg, "words", None) or []):
                try:
                    words.append({"start": round(float(w.start), 3), "end": round(float(w.end), 3),
                                  "word": str(w.word or "")})
                except Exception:
                    pass
            out.append({"start": round(float(sg.start), 3), "end": round(float(sg.end), 3),
                        "text": str(sg.text or "").strip(), "words": words})
        return out
    finally:
        gc.collect()


def transcribe(wav, log=None, should_stop=None, duration=0.0, timeout=None):
    """내레이션 wav → {ok, model, segments, error}. 시간 초과·실패 시 ok=False."""
    if not wav or not os.path.isfile(wav):
        return {"ok": False, "error": "음성 파일이 없습니다", "segments": []}
    if not installed():
        warm_up_async(log)
        return {"ok": False, "error": "faster-whisper 미설치(자동 설치 시도 중) — 실측 길이 기준으로 진행",
                "segments": []}
    try:
        if sysguard.mem_available_gb() < MIN_FREE_GB:
            return {"ok": False, "error": "남은 메모리 부족 — 실측 길이 기준으로 진행", "segments": []}
    except Exception:
        pass
    model_size = pick_model(duration, log)
    try:
        dur = float(duration or 0.0)
    except Exception:
        dur = 0.0
    limit = float(timeout or (60.0 + dur * 1.5))
    limit = max(60.0, min(900.0, limit))
    done, res = sysguard.call_with_timeout(
        lambda: _transcribe_sync(wav, model_size, log, should_stop), limit, default=None)
    if not done:
        return {"ok": False, "error": "Whisper 시간 제한(%.0f초) 초과 — 실측 길이 기준으로 진행" % limit,
                "model": model_size, "segments": []}
    if not res:
        return {"ok": False, "error": "Whisper 가 음성을 읽지 못했습니다 — 실측 길이 기준으로 진행",
                "model": model_size, "segments": []}
    return {"ok": True, "engine": "faster-whisper", "model": model_size, "segments": res, "error": ""}


def _words_of(segments):
    words = []
    for sg in segments or []:
        ws = sg.get("words") or []
        if ws:
            for w in ws:
                try:
                    words.append((float(w["start"]), float(w["end"]), str(w.get("word") or "")))
                except Exception:
                    pass
        else:
            try:
                words.append((float(sg.get("start")), float(sg.get("end")),
                              str(sg.get("text") or "")))
            except Exception:
                pass
    words.sort(key=lambda x: x[0])
    return words


def refine_scene_timings(segments, scene_audios, gap=0.8, log=None):
    """Whisper 단어 시각 → 장면별 문장(start/end)을 실제 발화에 맞춰 보정한다.

    장면 사이 음성 창은 speech.build_narration 이 잰 실측 장면 wav 길이로 정한다.
    그 창 안의 첫 단어 시작·마지막 단어 끝을 Whisper 로 찾아 문장 비율을 그 안에 다시 맞춘다.
    """
    words = _words_of(segments)
    if not words:
        return {"ok": False, "error": "Whisper 단어 시각이 없습니다"}
    acc = 0.0
    used_scenes = 0
    sentences_n = 0
    max_drift = 0.0
    for sc in scene_audios or []:
        dur = float(sc.get("duration") or 0.0)
        vs, ve = acc, acc + dur
        inside = [(s, e) for s, e, _t in words
                  if vs - 0.25 <= (s + e) / 2.0 <= ve + 0.25]
        sens = sc.get("sentences") or []
        if inside and sens:
            ws = max(0.0, inside[0][0] - vs)
            we = min(dur, inside[-1][1] - vs)
            if we - ws >= 0.4:
                try:
                    o0 = float(sens[0].get("start") or 0.0)
                    o1 = float(sens[-1].get("end") or dur)
                except Exception:
                    o0, o1 = 0.0, dur
                max_drift = max(max_drift, abs(ws - o0), abs(we - o1))
                span_o = max(0.1, o1 - o0)
                span_w = max(0.2, we - ws)
                for sn in sens:
                    try:
                        a = float(sn.get("start") or 0.0)
                        b = float(sn.get("end") if sn.get("end") is not None else a + 0.2)
                    except Exception:
                        continue
                    sn["measuredStart"] = round(a, 3)
                    sn["measuredEnd"] = round(b, 3)
                    sn["start"] = round(ws + (a - o0) / span_o * span_w, 3)
                    sn["end"] = round(ws + (b - o0) / span_o * span_w, 3)
                sc["whisper"] = {"speechStart": round(ws, 3), "speechEnd": round(we, 3)}
                used_scenes += 1
                sentences_n += len(sens)
        acc = ve + float(gap)
    return {"ok": used_scenes > 0, "engine": "faster-whisper", "scenes": used_scenes,
            "sentences": sentences_n, "maxDrift": round(max_drift, 2)}


def refine_narration(wav, scene_audios, gap=0.8, log=None, should_stop=None, duration=0.0):
    """제작 흐름에 끼워 넣는 한 줄 진입점 — Whisper 로 장면·문장 시각을 보정한다.

    실패하면 아무것도 바꾸지 않고 ok=False 만 돌려준다(기존 실측 길이 타임라인 유지).
    """
    try:
        tr = transcribe(wav, log=log, should_stop=should_stop, duration=duration)
        if not tr.get("ok"):
            info = {"ok": False, "engine": "measured", "error": tr.get("error") or ""}
            STATE["last"] = info
            _log(log, "Whisper 정밀 싱크 건너뜀 — %s" % (info["error"] or "이유 없음"))
            return info
        info = refine_scene_timings(tr.get("segments") or [], scene_audios, gap=gap, log=log)
        info["model"] = tr.get("model") or ""
        info["segments"] = len(tr.get("segments") or [])
        info["engine"] = "faster-whisper"
        if info.get("ok"):
            _log(log, "Whisper 정밀 싱크 적용: 장면 %d · 문장 %d · 실측 대비 경계 차이 최대 %.2f초 (%s)"
                 % (info.get("scenes", 0), info.get("sentences", 0),
                    float(info.get("maxDrift") or 0.0), info.get("model") or ""))
        else:
            _log(log, "Whisper 정밀 싱크: 발화 구간을 맞추지 못해 실측 길이 기준으로 진행합니다")
        STATE["last"] = info
        return info
    except Exception as ex:
        info = {"ok": False, "engine": "measured", "error": str(ex)[:120]}
        STATE["last"] = info
        _log(log, "Whisper 정밀 싱크 오류 — 실측 길이 기준으로 진행합니다: %s" % str(ex)[:100])
        return info


def status():
    return {"installed": installed(), "installing": bool(STATE.get("installing")),
            "model": pick_model(), "error": STATE.get("error") or "",
            "last": dict(STATE.get("last") or {})}
