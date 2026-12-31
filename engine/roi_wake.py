# -*- coding: utf-8 -*-
"""v2.3.81 — 🐕 이웃 깨우기(로이창고 살아 있게) — 0원 · 표준 라이브러리만.

성재님 2026-12-31: 집 PC 의 로이창고(포트 4311 · 다른 프로그램) 창이 06:15부터 얼어 동기화가 멈췄는데
v3.5.227 을 배포해도 받지 못하고 있다. 영상공장(Python 서버)은 살아 있으므로, 영상공장이 로이창고를
대신 살펴 보고 멈췄으면 깨운다.

흐름 (3분마다 · 정상이면 아무 것도 안 하고 로그도 0)
  1) GitHub `lsj1266/roichanggo` `sync` 브랜치 `sync/roichanggo_state.json` 의 `at`(ms) 을 읽는다
     (인증 없이 raw URL · 실패하면 조용히 넘어감 · 토큰이 있으면 API 로 한 번 더)
  2) 지금 - at > 10분 이면 '멈춤'
  3) 멈춤이면
       ① http://127.0.0.1:4311/ 에 5초 요청해 살아 있는지 보고, 응답이 없으면
          `C:\\로이창고\\로이창고_서버.bat /quiet` 를 최소화로 실행 (경로는 설정 roichanggoDir / 환경변수
          ROICHANGGO_DIR · 기본 C:\\로이창고)
       ② 8초 뒤 webbrowser.open("http://127.0.0.1:4311/") 로 앱 화면을 새 탭으로 연다
       ③ 영상공장 로그에 한 줄 남긴다
       ④ 15분에 1번만 깨우도록 쿨다운
  4) 테스트에서는 환경변수 `HISTORY_NEIGHBOR_WAKE=0` 또는 설정 `neighborWake: false` 로 끈다.
"""
import json
import os
import subprocess
import threading
import time
import urllib.request
import webbrowser

INTERVAL = 180.0            # 3분마다 점검
STALE_MS = 10 * 60 * 1000   # 로이창고 상태 at 이 10분 넘게 낡으면 '멈춤'
COOLDOWN = 15 * 60.0        # 15분에 1번만 깨운다
PROBE_TIMEOUT = 5.0
PROBE_URL = "http://127.0.0.1:4311/"
REOPEN_DELAY = 8.0          # bat 실행 뒤 화면 열기까지
START_DELAY = 8.0           # 서버가 켜진 뒤 첫 점검까지
STATE_URL = "https://raw.githubusercontent.com/lsj1266/roichanggo/sync/sync/roichanggo_state.json"
API_URL = "https://api.github.com/repos/lsj1266/roichanggo/contents/sync/roichanggo_state.json?ref=sync"
DEFAULT_DIR = r"C:\로이창고"
BAT_NAME = "로이창고_서버.bat"
UA = "HistoryMaker-RoiWake/2.3.81"
ENV_ENABLE = "HISTORY_NEIGHBOR_WAKE"

_COOLDOWN = {"until": 0.0}
_STATS = {"checks": 0, "wakes": 0, "last": ""}
_LOCK = threading.Lock()


def enabled(settings=None):
    """이 기능을 켤지 — 환경변수 HISTORY_NEIGHBOR_WAKE=0/off 이거나 설정 neighborWake=false 면 끈다."""
    env = str(os.environ.get(ENV_ENABLE, "") or "").strip().lower()
    if env in ("0", "off", "false", "no", "끄기"):
        return False
    s = settings if isinstance(settings, dict) else {}
    return s.get("neighborWake") is not False


def state_url(settings=None, env=None):
    s = settings if isinstance(settings, dict) else {}
    e = env if env is not None else os.environ
    return str(s.get("roichanggoStateUrl") or e.get("ROICHANGGO_STATE_URL") or STATE_URL)


def roichanggo_dir(settings=None, env=None):
    s = settings if isinstance(settings, dict) else {}
    e = env if env is not None else os.environ
    return str(s.get("roichanggoDir") or e.get("ROICHANGGO_DIR") or DEFAULT_DIR)


def parse_at(value):
    """상태 파일의 at → epoch ms(int). 숫자·숫자문자열·ISO 문자열 모두 받는다. 못 읽으면 None."""
    if value is None:
        return None
    try:
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            v = float(value)
            return int(v * 1000) if v < 1e11 else int(v)   # 초 단위로 준 경우도 받아 준다
        t = str(value).strip()
        if not t:
            return None
        if t.replace(".", "", 1).isdigit():
            v = float(t)
            return int(v * 1000) if v < 1e11 else int(v)
        # ISO 날짜 (2026-12-31T06:15:00+09:00)
        import datetime
        dt = datetime.datetime.fromisoformat(t.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.astimezone()
        return int(dt.timestamp() * 1000)
    except Exception:
        return None


def fetch_state_at(settings=None, timeout=8.0, opener=None, now_ms=None):
    """로이창고 상태 파일의 at(ms) → int. 실패하면 None (조용히 넘어감)."""
    s = settings if isinstance(settings, dict) else {}
    base = state_url(s)
    tok = str(s.get("githubToken") or "").strip()
    urls = [base + ("&" if "?" in base else "?") + "t=%d" % int(now_ms or int(time.time() * 1000))]
    if tok:
        urls.append(API_URL)
    for i, url in enumerate(urls):
        try:
            hdr = {"User-Agent": UA, "Cache-Control": "no-cache"}
            if i == 1:
                hdr["Authorization"] = "Bearer " + tok
                hdr["Accept"] = "application/vnd.github+json"
            req = urllib.request.Request(url, headers=hdr)
            if opener is not None:
                raw = opener(req, i)
            else:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read()
            if isinstance(raw, str):
                raw = raw.encode("utf-8")
            if i == 1:
                import base64
                j = json.loads(raw.decode("utf-8", "replace"))
                raw = base64.b64decode(j.get("content") or "")
            d = json.loads(raw.decode("utf-8", "replace"))
            at = parse_at(d.get("at"))
            if at is not None:
                return at
        except Exception:
            continue
    return None


def is_stale(at_ms, now_ms=None):
    """지금 - at > 10분 이면 멈춤."""
    if at_ms is None:
        return False
    now = int(now_ms if now_ms is not None else int(time.time() * 1000))
    return (now - int(at_ms)) > STALE_MS


def probe_alive(url=PROBE_URL, timeout=PROBE_TIMEOUT, opener=None):
    """http://127.0.0.1:4311/ 이 5초 안에 응답하는가."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        if opener is not None:
            opener(req, timeout)
            return True
        with urllib.request.urlopen(req, timeout=timeout) as r:
            try:
                r.read(64)
            except Exception:
                pass
        return True
    except Exception:
        return False


def start_roichanggo(settings=None, runner=None, env=None):
    """`로이창고_서버.bat /quiet` 를 최소화로 실행. 실행했으면 True."""
    folder = roichanggo_dir(settings, env)
    bat = os.path.join(folder, BAT_NAME)
    if runner is not None:
        try:
            return bool(runner(bat, folder))
        except Exception:
            return False
    try:
        if not os.path.isfile(bat):
            return False
        kw = {"cwd": folder}
        if hasattr(subprocess, "STARTUPINFO"):          # Windows: 최소화 창으로
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 7                          # SW_SHOWMINNOACTIVE
            kw["startupinfo"] = si
            kw["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen(["cmd", "/c", bat, "/quiet"], **kw)
        else:
            # Windows 가 아니면 bat 를 직접 돌릴 수 없다(리눅스 시험 환경)
            return False
        return True
    except Exception:
        return False


def check_and_wake(settings=None, now_ms=None, log=None, fetch=None, probe=None, start=None,
                   open_url=None, sleep=None, now=None):
    """한 번 점검. 정상이면 아무 것도 안 하고 조용히 돌아간다.

    돌려주는 dict: {"acted": bool, "reason": "fresh|no_state|cooldown|alive|woken|start_failed"}.
    """
    now_s = float(now() if now is not None else time.time())
    now_ms = int(now_ms if now_ms is not None else now_s * 1000)
    if now is None and now_ms is not None:
        # 가짜 시각(now_ms)을 주면 쿨다운도 그 시계로 센다 (테스트)
        now_s = float(now_ms) / 1000.0
    fetch = fetch or fetch_state_at
    probe = probe or probe_alive
    start = start or start_roichanggo
    open_url = open_url or webbrowser.open
    sleep = sleep or time.sleep
    with _LOCK:
        if now_s < float(_COOLDOWN.get("until") or 0.0):
            return {"acted": False, "reason": "cooldown"}
    _STATS["checks"] += 1
    try:
        at = fetch(settings=settings, now_ms=now_ms)
    except TypeError:
        at = fetch(settings, now_ms=now_ms)
    except Exception:
        at = None
    if at is None:
        return {"acted": False, "reason": "no_state"}
    if not is_stale(at, now_ms):
        return {"acted": False, "reason": "fresh"}
    stale_min = max(0, int((now_ms - int(at)) / 60000))
    if probe():
        # 4311 은 살아 있다 — 상태 파일만 낡았을 뿐이라 깨우지는 않는다 (쿨다운으로 로그 폭주만 막음)
        with _LOCK:
            _COOLDOWN["until"] = now_s + COOLDOWN
        _STATS["last"] = "alive_stale"
        if log:
            log("로이창고 4311 응답 있음 — 상태 파일만 %d분 낡음 (깨우지 않음)" % stale_min)
        return {"acted": False, "reason": "alive"}
    started = False
    try:
        started = bool(start(settings=settings))
    except TypeError:
        try:
            started = bool(start(settings))
        except Exception:
            started = False
    except Exception:
        started = False
    sleep(REOPEN_DELAY)
    try:
        open_url(PROBE_URL)
    except Exception:
        pass
    with _LOCK:
        _COOLDOWN["until"] = now_s + COOLDOWN
    _STATS["wakes"] += 1
    _STATS["last"] = "woken" if started else "start_failed"
    if log:
        log("로이창고 멈춤 감지(상태 %d분 낡음) → %s · 8초 뒤 앱 화면 열기 · 15분 쿨다운"
            % (stale_min, "깨우기 실행(로이창고_서버.bat /quiet)" if started else "bat 실행 실패(경로 확인)"))
    return {"acted": True, "reason": "woken" if started else "start_failed", "staleMin": stale_min}


def status():
    with _LOCK:
        return {"enabled": enabled(), "interval": INTERVAL, "staleMs": STALE_MS,
                "cooldown": COOLDOWN, "checks": _STATS["checks"], "wakes": _STATS["wakes"],
                "last": _STATS["last"], "cooldownUntil": _COOLDOWN.get("until") or 0.0}


def reset_for_tests():
    with _LOCK:
        _COOLDOWN["until"] = 0.0
    _STATS.update({"checks": 0, "wakes": 0, "last": ""})


def start_background(log=None, settings_fn=None, interval=INTERVAL, start_delay=START_DELAY,
                     stop_event=None, run_check=None):
    """v2.3.81 — 3분마다 도는 가벼운 점검 스레드(daemon). 모든 예외는 삼킨다."""
    stop = stop_event or threading.Event()
    settings_fn = settings_fn or (lambda: {})

    def _loop():
        if stop.wait(float(start_delay or 0)):
            return
        while not stop.is_set():
            try:
                s = settings_fn() or {}
                if enabled(s):
                    (run_check or check_and_wake)(settings=s, log=log)
            except Exception:
                pass
            if stop.wait(float(interval or INTERVAL)):
                return

    t = threading.Thread(target=_loop, name="roi-wake", daemon=True)
    t.start()
    return t
