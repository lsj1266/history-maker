# -*- coding: utf-8 -*-
"""v2.3.65 — 🎧 Qwen3-TTS 로컬 어댑터 훅 (선택 · 가중치 0바이트 · 없어도 아무것도 깨지지 않음).

성재님 2026-12-28 `"그래서 영상창고에장착해"` — 0원 보이스 비교(gemini 무료 · Typecast 용식)에
로컬 Qwen3-TTS 를 '선택'으로 얹을 수 있는 얇은 연결만 둔다.

원칙
  · **모델 가중치를 ZIP 에 넣지 않는다** — 로컬에 이미 받아 둔 qwen3-tts / 호환 HTTP 서버만 찾아 부른다.
  · 설치돼 있지 않으면 `status()` 가 이유와 GPU 요구 사항을 알려 주고, `synthesize()` 는
    `{"ok": False, "error": ...}` 만 돌려준다(부르는 쪽이 조용히 건너뛴다 · 제작 실패 0).
  · 탐지 순서
      ① 설정 `qwen3TtsUrl` · 환경변수 `QWEN3_TTS_URL` · 기본 `http://127.0.0.1:9880` 의 호환 HTTP 서버
         (`/health` 또는 `/` 에 응답하면 살아 있음)
      ② 로컬 CLI `qwen3-tts`(PATH) 또는 파이썬 모듈 `qwen3_tts`
      ③ 없음 → "설치 안 됨 — CUDA GPU(VRAM 6GB+ 권장) …" 안내
  · 합성
      - 서버: POST `{url}/tts` `{"text":…, "voice":…}` (또는 `/api/tts` · `/v1/audio/speech`) → 오디오 바이트
      - 모듈: `qwen3_tts.synthesize(text=…, out=…)` / `speak(text, out_path)` / `Qwen3TTS(...).synthesize(...)`
      - CLI : `qwen3-tts --text <문장> --out <파일>`
"""
import importlib.util
import json
import os
import shutil
import subprocess
import urllib.error
import urllib.request

from .util import ensure_dir

DEFAULT_URL = "http://127.0.0.1:9880"
URL_SETTING = "qwen3TtsUrl"
VOICE_SETTING = "qwen3Voice"
DEFAULT_VOICE = "default"
PROBE_TIMEOUT = 1.5
REQUIREMENT = "로컬 CUDA GPU(VRAM 6GB+ 권장 · CPU 는 매우 느림) + qwen3-tts 설치 또는 127.0.0.1 호환 서버"
UA = "HistoryMaker-Qwen3TTS/2.3.65"


def server_url(settings=None):
    """로컬 Qwen3-TTS 호환 서버 주소 — 설정 → 환경변수 → 기본 127.0.0.1:9880."""
    s = settings if isinstance(settings, dict) else {}
    u = str(s.get(URL_SETTING) or os.environ.get("QWEN3_TTS_URL") or "").strip()
    return (u or DEFAULT_URL).rstrip("/")


def voice_name(settings=None):
    s = settings if isinstance(settings, dict) else {}
    return str(s.get(VOICE_SETTING) or os.environ.get("QWEN3_TTS_VOICE") or DEFAULT_VOICE).strip() or DEFAULT_VOICE


def _probe_http(url, timeout=PROBE_TIMEOUT):
    """서버가 살아 있나 — /health → / 순서로 짧게 본다. (ok, note)"""
    for path in ("/health", "/"):
        try:
            req = urllib.request.Request(url + path, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return True, "응답 %s" % getattr(r, "status", 200)
        except urllib.error.HTTPError as ex:
            if ex.code < 500:
                return True, "응답 %d" % ex.code
        except Exception:
            continue
    return False, "응답 없음"


def cli_path():
    try:
        return shutil.which("qwen3-tts") or shutil.which("qwen3_tts") or ""
    except Exception:
        return ""


def module_available():
    try:
        return bool(importlib.util.find_spec("qwen3_tts"))
    except Exception:
        return False


def gpu_info():
    """nvidia-smi 로 GPU 한 줄 — 없으면 ''. (빠르게 2초 제한)"""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return ""
    try:
        p = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=2)
        if p.returncode == 0:
            return " · ".join(x.strip() for x in (p.stdout or "").splitlines() if x.strip())[:120]
    except Exception:
        pass
    return ""


def status(settings=None, probe=None, probe_http=None):
    """화면·보고용 상태 — 설치·서버·GPU·요구 사항. 네트워크가 없어도 예외 없이 dict 를 준다."""
    s = settings if isinstance(settings, dict) else {}
    url = server_url(s)
    cli = cli_path()
    mod = module_available()
    explicit = bool(str(s.get(URL_SETTING) or os.environ.get("QWEN3_TTS_URL") or "").strip())
    srv_ok, srv_note = False, "설정 안 됨"
    # 기본 127.0.0.1 은 '명시했거나 qwen3TtsProbe=true' 일 때만 두드린다(불필요한 지연 0)
    if probe is not None:
        srv_ok, srv_note = probe(url)
    elif probe_http is not None:
        srv_ok, srv_note = probe_http(url)
    elif explicit or s.get("qwen3TtsProbe") is True:
        srv_ok, srv_note = _probe_http(url)
    gpu = gpu_info()
    installed = bool(srv_ok or cli or mod)
    if installed:
        how = "로컬 서버 %s" % url if srv_ok else ("CLI %s" % cli if cli else "python 모듈 qwen3_tts")
        msg = "Qwen3-TTS 사용 가능 — %s%s" % (how, (" · GPU " + gpu) if gpu else "")
    else:
        msg = ("Qwen3-TTS 없음 — %s%s" % (REQUIREMENT,
                                        (" · 이 PC GPU: " + gpu) if gpu else " · NVIDIA GPU 없음"))
    return {"ok": bool(installed), "installed": bool(installed),
            "server": {"url": url, "ok": bool(srv_ok), "note": srv_note},
            "cli": cli, "module": bool(mod), "gpu": gpu,
            "requirement": REQUIREMENT, "message": msg}


def _post_server(url, text, out_path, voice, settings=None, timeout=120):
    """호환 HTTP 서버에 합성 요청 → 오디오 바이트 저장. 성공하면 True."""
    body = json.dumps({"text": text, "voice": voice, "format": "wav"}, ensure_ascii=False).encode("utf-8")
    last = ""
    for path in ("/tts", "/api/tts", "/v1/audio/speech"):
        try:
            req = urllib.request.Request(url + path, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            if len(raw) >= 500:
                ensure_dir(os.path.dirname(os.path.abspath(out_path)))
                with open(out_path, "wb") as f:
                    f.write(raw)
                return True, "%s%s" % (url, path)
            last = "%s 응답이 비었습니다" % path
        except Exception as ex:
            last = str(ex)[:120]
            continue
    return False, last


def _call_module(text, out_path, voice, settings=None):
    try:
        import qwen3_tts as q3                                    # noqa: F401
    except Exception as ex:
        return False, "모듈 import 실패: %s" % str(ex)[:80]
    try:
        if hasattr(q3, "synthesize"):
            try:
                res = q3.synthesize(text=text, out=out_path, voice=voice)
            except TypeError:
                res = q3.synthesize(text, out_path)
            if isinstance(res, (bytes, bytearray)) and res:
                with open(out_path, "wb") as f:
                    f.write(res)
            return (os.path.isfile(out_path) and os.path.getsize(out_path) > 500), ""
        if hasattr(q3, "speak"):
            q3.speak(text, out_path)
            return (os.path.isfile(out_path) and os.path.getsize(out_path) > 500), ""
    except Exception as ex:
        return False, "모듈 합성 실패: %s" % str(ex)[:100]
    return False, "모듈에 synthesize/speak 함수가 없습니다"


def _call_cli(cli, text, out_path, voice):
    try:
        p = subprocess.run([cli, "--text", text, "--out", out_path, "--voice", voice],
                           capture_output=True, text=True, timeout=300)
        ok = p.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 500
        return ok, ("" if ok else (p.stderr or p.stdout or "CLI 실패")[:120])
    except Exception as ex:
        return False, str(ex)[:120]


def synthesize(text, out_path, settings=None, log=None, probe=None):
    """로컬 Qwen3-TTS 로 문장 하나 합성 → {"ok", "path", "engine": "qwen3", "how", "error"}.

    설치 안 됨·실패는 예외 없이 {"ok": False, ...} 로 돌려준다(제작을 절대 멈추지 않는다).
    """
    t = str(text or "").strip()
    if not t:
        return {"ok": False, "path": "", "engine": "qwen3", "how": "", "error": "읽을 문장이 비어 있습니다"}
    s = settings if isinstance(settings, dict) else {}
    url = server_url(s)
    voice = voice_name(s)
    ex_ = log or (lambda *_: None)
    # ① 로컬 서버 (명시 설정 · 환경변수 · probe 로 확인된 경우 · 기본 127.0.0.1 은 probe 가 있을 때만)
    try_srv = bool(str(s.get(URL_SETTING) or os.environ.get("QWEN3_TTS_URL") or "").strip()) \
        or s.get("qwen3TtsProbe") is True or probe is not None
    if try_srv:
        ok_srv = True if probe is None else bool(probe(url)[0])
        if ok_srv:
            ok, how = _post_server(url, t, out_path, voice, settings=s)
            if ok:
                return {"ok": True, "path": out_path, "engine": "qwen3", "how": how, "error": ""}
            ex_("Qwen3-TTS 로컬 서버 실패: %s" % str(how)[:100])
    # ② 파이썬 모듈
    if module_available():
        ok, err = _call_module(t, out_path, voice, settings=s)
        if ok:
            return {"ok": True, "path": out_path, "engine": "qwen3", "how": "python 모듈 qwen3_tts", "error": ""}
        ex_("Qwen3-TTS 모듈 실패: %s" % str(err)[:100])
    # ③ CLI
    cli = cli_path()
    if cli:
        ok, err = _call_cli(cli, t, out_path, voice)
        if ok:
            return {"ok": True, "path": out_path, "engine": "qwen3", "how": "CLI " + cli, "error": ""}
        ex_("Qwen3-TTS CLI 실패: %s" % str(err)[:100])
    st = status(s, probe=probe)
    return {"ok": False, "path": "", "engine": "qwen3", "how": "",
            "error": st.get("message") or ("Qwen3-TTS 없음 — " + REQUIREMENT)}
