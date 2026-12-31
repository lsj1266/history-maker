# -*- coding: utf-8 -*-
"""v2.3.84 — 🐕 이웃 깨우기 v2 — 집 PC **로컬 신호만**으로 로이창고(4311)를 살린다 (0원 · 표준 라이브러리만).

v2.3.82(이웃 깨우기 v1)는 로이창고 저장소의 상태 파일 at(ms)을 GitHub 토큰으로
읽어 멈춤을 판정하려 했다. 그런데 roichanggo 는 **비공개 저장소**라 raw 주소가 404이고, 집 PC 의 githubToken
으로도 읽지 못해 조용히 넘어갔다(2026-12-31 11:06~11:22 · roichanggo at 06:15:23 그대로). 그래서 v2 는
GitHub 를 전혀 읽지 않고 **이 PC 안에서 보이는 신호**만 본다.

흐름 (3분마다 · 정상이면 아무 것도 안 하고 로그 0 · 15분 쿨다운)
  ① `http://127.0.0.1:4311/` 에 5초 요청해 살아 있는지 본다.
     응답이 없으면 → `C:\\로이창고\\로이창고_서버.bat /quiet` 를 최소화로 실행 → 8초 뒤 다시 본다.
  ② **자동 업데이터 프로세스 생존 확인** — `tasklist /v /fo csv` 의 창 제목과
     `Get-CimInstance Win32_Process` 의 명령줄에서 「로이창고 자동 업데이트」 / `로이창고_자동업데이트.bat`
     로 도는 프로세스를 찾는다. 없으면 → `C:\\로이창고\\로이창고_자동업데이트.bat` 를 최소화로 시작
     (`cmd /c start /min "" <bat>`) — 그 창이 1분 안에 최신 main 을 받아 새 자동업데이트(:HEAL 포함)로
     갈아타고 서버를 다시 켠다.
  ③ 4311 이 살아 있으면 `webbrowser.open("http://127.0.0.1:4311/")` 로 앱 화면을 한 번 연다.
  ④ 한 일·실패 원인을 영상공장 로그(콜백)와 `roi_wake.log` 파일에 한 줄로 남기고 15분 쿨다운.
  ⑤ 설정 `HISTORY_NEIGHBOR_WAKE=0/off` 또는 설정 `neighborWake: false` 면 끈다.
     경로는 설정 `roichanggoDir` / 환경변수 `ROICHANGGO_DIR` (기본 `C:\\로이창고`).
"""
import csv
import io
import json
import os
import subprocess
import threading
import time
import urllib.request
import webbrowser

INTERVAL = 180.0            # 3분마다 점검
COOLDOWN = 15 * 60.0        # 15분에 1번만 깨운다
PROBE_TIMEOUT = 5.0
PROBE_URL = "http://127.0.0.1:4311/"
REOPEN_DELAY = 8.0          # 서버 bat 실행 뒤 다시 보기까지
START_DELAY = 8.0           # 서버가 켜진 뒤 첫 점검까지
DEFAULT_DIR = r"C:\로이창고"
BAT_NAME = "로이창고_서버.bat"
UPDATER_BAT = "로이창고_자동업데이트.bat"
UPDATER_TITLE = "로이창고 자동 업데이트"
UA = "HistoryMaker-RoiWake/2.3.84"
ENV_ENABLE = "HISTORY_NEIGHBOR_WAKE"
LOG_NAME = "roi_wake.log"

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


def roichanggo_dir(settings=None, env=None):
    s = settings if isinstance(settings, dict) else {}
    e = env if env is not None else os.environ
    return str(s.get("roichanggoDir") or e.get("ROICHANGGO_DIR") or DEFAULT_DIR)


def log_path(settings=None, base=None):
    """이웃 깨우기 로그 파일 — 영상공장 폴더의 roi_wake.log (설정 wakeLog 경로로 바꿀 수 있음)."""
    s = settings if isinstance(settings, dict) else {}
    p = str(s.get("wakeLog") or "").strip()
    if p:
        return p
    root = base or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, LOG_NAME)


def write_log(line, settings=None, log=None, base=None):
    """콜백(콘솔 로그) + roi_wake.log 파일에 한 줄."""
    text = "[roi_wake] " + str(line)[:400]
    if log:
        try:
            log(text)
        except Exception:
            pass
    try:
        p = log_path(settings, base)
        d = os.path.dirname(p)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        with io.open(p, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")
    except Exception:
        pass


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


def _run_text(args, runner=None, timeout=12):
    try:
        if runner is not None:
            out = runner(args)
        else:
            out = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=timeout).stdout
        if isinstance(out, bytes):
            out = out.decode("cp949", "replace")
        return str(out or "")
    except Exception:
        return ""


def process_markers(settings=None, runner=None):
    """프로세스 목록의 창 제목·명령줄 글자들 — 자동 업데이트 창을 찾는 데 쓴다.

    ① `tasklist /v /fo csv /nh` — 마지막 칸이 창 제목 (`title 로이창고 자동 업데이트 - 1분마다 새 판 확인`)
    ② PowerShell `Get-CimInstance Win32_Process | Select-Object CommandLine` — 명령줄 (`로이창고_자동업데이트.bat`)
    """
    out = []
    txt = _run_text(["tasklist", "/v", "/fo", "csv", "/nh"], runner=runner)
    if txt.strip():
        try:
            for row in csv.reader(io.StringIO(txt)):
                if row:
                    out.append(" ".join(str(c) for c in row))
        except Exception:
            out.extend(txt.splitlines())
    ps = _run_text(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process | Select-Object -ExpandProperty CommandLine"],
                   runner=runner)
    if ps.strip():
        out.extend(ps.splitlines())
    return out


def updater_alive(settings=None, runner=None):
    """「로이창고 자동 업데이트」 창/프로세스가 살아 있는가."""
    try:
        marks = process_markers(settings, runner=runner)
    except Exception:
        return False
    for m in marks:
        m = str(m or "")
        if UPDATER_TITLE in m or UPDATER_BAT in m or "로이창고 자동업데이트" in m or "로이창고_자동 업데이트" in m:
            return True
    return False


def _popen_min(cmd_args, folder, runner=None):
    try:
        if runner is not None:
            return bool(runner(cmd_args, folder))
        kw = {"cwd": folder}
        if hasattr(subprocess, "STARTUPINFO"):
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 7                      # SW_SHOWMINNOACTIVE
            kw["startupinfo"] = si
        subprocess.Popen(cmd_args, **kw)
        return True
    except Exception:
        return False


def start_server_bat(settings=None, runner=None, env=None):
    """`로이창고_서버.bat /quiet` 최소화 실행. 실행했으면 True."""
    folder = roichanggo_dir(settings, env)
    bat = os.path.join(folder, BAT_NAME)
    if runner is None and not os.path.isfile(bat):
        return False
    return _popen_min(["cmd", "/c", bat, "/quiet"], folder, runner=runner)


def start_updater_bat(settings=None, runner=None, env=None):
    """`로이창고_자동업데이트.bat` 최소화 시작 — `cmd /c start /min "" <bat>`."""
    folder = roichanggo_dir(settings, env)
    bat = os.path.join(folder, UPDATER_BAT)
    if runner is None and not os.path.isfile(bat):
        return False
    return _popen_min(["cmd", "/c", "start", "/min", "", bat], folder, runner=runner)


def check_and_wake(settings=None, now=None, log=None, probe=None, procs=None,
                   start_server=None, start_updater=None, open_url=None, sleep=None,
                   base=None):
    """한 번 점검. 정상(4311 살아 있음 + 자동 업데이트 창 있음)이면 아무 것도 안 하고 로그도 0.

    돌려주는 dict: {"acted", "reason", "alive0", "alive", "updater0", "updater", "serverStarted", "updaterStarted"}
    """
    settings = settings if isinstance(settings, dict) else {}
    now_s = float(now() if now is not None else time.time())
    probe = probe or probe_alive
    procs = procs or (lambda: updater_alive(settings))
    start_server = start_server or (lambda: start_server_bat(settings))
    start_updater = start_updater or (lambda: start_updater_bat(settings))
    open_url = open_url or webbrowser.open
    sleep = sleep or time.sleep
    with _LOCK:
        if now_s < float(_COOLDOWN.get("until") or 0.0):
            return {"acted": False, "reason": "cooldown"}
    _STATS["checks"] += 1
    res = {"acted": False, "reason": "ok", "alive0": False, "alive": False,
           "updater0": False, "updater": False, "serverStarted": False, "updaterStarted": False}
    try:
        alive = bool(probe(PROBE_URL, PROBE_TIMEOUT)) if probe is probe_alive else bool(probe())
        upd = False
        try:
            upd = bool(procs())
        except Exception:
            upd = False
        res["alive0"], res["alive"], res["updater0"], res["updater"] = alive, alive, upd, upd
        if alive and upd:
            return res                                   # 정상 — 아무 것도 안 함(로그 0)
        lines = []
        # ① 서버(4311)가 없으면 서버 bat → 8초 뒤 다시 본다
        if not alive:
            ok = False
            try:
                ok = bool(start_server())
            except Exception as ex:
                lines.append("예외(서버 bat): %s" % str(ex)[:80])
            res["serverStarted"] = ok
            lines.append("4311 응답 없음 → 서버 bat %s" % ("실행" if ok else "실행 실패(경로 확인)"))
            try:
                sleep(REOPEN_DELAY)
            except Exception:
                pass
            try:
                alive = bool(probe(PROBE_URL, PROBE_TIMEOUT)) if probe is probe_alive else bool(probe())
            except Exception:
                alive = False
            res["alive"] = alive
            lines.append("8초 뒤 4311 %s" % ("응답 있음" if alive else "여전히 응답 없음"))
        # ② 자동 업데이트 창이 없으면 자동 업데이트 bat 시작
        if not upd:
            ok2 = False
            try:
                ok2 = bool(start_updater())
            except Exception as ex:
                lines.append("예외(자동 업데이트 bat): %s" % str(ex)[:80])
            res["updaterStarted"] = ok2
            lines.append("자동 업데이트 창 없음 → 시작 %s" % ("완료" if ok2 else "실패(경로 확인)"))
            res["updater"] = True if ok2 else upd
        # 503 — 4311 이 살아 있으면 앱 화면을 한 번 연다
        if alive:
            try:
                open_url(PROBE_URL)
                lines.append("4311 살아 있음 → 앱 화면 열기")
            except Exception as ex:
                lines.append("예외(화면 열기): %s" % str(ex)[:80])
        res["acted"] = True
        res["reason"] = ("woken" if (res["serverStarted"] or res["updaterStarted"]) else "checked")
        with _LOCK:
            _COOLDOWN["until"] = now_s + COOLDOWN
        _STATS["wakes"] += 1
        _STATS["last"] = res["reason"]
        write_log(" · ".join(lines), settings=settings, log=log, base=base)
    except Exception as ex:
        res["reason"] = "error"
        write_log("예외: %s" % str(ex)[:120], settings=settings, log=log, base=base)
    return res


def status():
    with _LOCK:
        return {"enabled": enabled(), "mode": "local", "interval": INTERVAL,
                "cooldown": COOLDOWN, "checks": _STATS["checks"], "wakes": _STATS["wakes"],
                "last": _STATS["last"], "cooldownUntil": _COOLDOWN.get("until") or 0.0}


def reset_for_tests():
    with _LOCK:
        _COOLDOWN["until"] = 0.0
    _STATS.update({"checks": 0, "wakes": 0, "last": ""})


def start_background(log=None, settings_fn=None, interval=INTERVAL, start_delay=START_DELAY,
                     stop_event=None, run_check=None):
    """v2.3.84 — 3분마다 도는 가벼운 점검 스레드(daemon). 모든 예외는 삼킨다."""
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
