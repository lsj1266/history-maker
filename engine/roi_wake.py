# -*- coding: utf-8 -*-
"""v2.3.85 — 🐕 이웃 깨우기 v3 — 로컬 HTTP(/api/health) 신선도 + 진단 노출 (0원 · 표준 라이브러리만).

v2.3.82(v1)는 로이창고 저장소 상태 파일을 GitHub 토큰으로 읽으려다 비공개 저장소라 조용히 넘어갔다.
v2.3.84(v2)는 4311 프로버트·자동 업데이트 프로세스만 봐서 "서버는 살아 있는데 화면(앱)이 얼었는지"를
알 수 없었고, 그 결과를 원격에서 볼 수도 없었다.

v2.3.85(v3)
  ① 로이창고 서버(4311)의 `GET /api/health` 를 5초 안에 읽는다 — 답에 `heartbeat.ageMs`(앱이 마지막으로
     서버와 이야기한 지 지난 ms · 로이창고 HEARTBEAT_GAP 600초), `version`, `autoUpdate.lastVer` 가 들어 있다.
     · 응답 없음 → down
     · heartbeat.ageMs 가 10분(600000ms) 넘거나 알 수 없음(-1) → 신선도 모름/멈춤
     · 10분 안쪽 → 신선(fresh)
  ② 자동 업데이터 프로세스 생존 확인 — `tasklist /v /fo csv` 창 제목(「로이창고 자동 업데이트」) ·
     PowerShell `Get-CimInstance Win32_Process` 명령줄(`로이창고_자동업데이트.bat`).
  ③ 정상 = 4311 응답 + heartbeat 신선 + 자동 업데이트 창 있음 → 아무 것도 안 하고 로그 0.
     그 밖(멈춤이거나 신선도를 모르면) →
        4311 응답 없으면 `로이창고_서버.bat /quiet` 최소화 → 8초 뒤 재확인
        자동 업데이트 창 없으면 `로이창고_자동업데이트.bat` (`cmd /c start /min "" <bat>`)
        4311 이 살아 있으면 `webbrowser.open("http://127.0.0.1:4311/")`
        `[roi_wake] …` 한 줄을 콘솔 + `roi_wake.log` 에 남김
  ④ 쿨다운 15분. 연속 깨우기가 3번을 넘으면 1시간 간격으로 물러난다(무한 반복 방지) — 정상인 점검을
     만나면 연속 횟수는 0으로 돌아간다.
  ⑤ 진단 노출 — 마지막 점검 요약을 `status()` 로 돌려주고, 영상공장 heartbeat 가 `sync/history_state.json`
     의 `roiWake` 에 싣는다: {checkedAt, server4311: ok|down|started, updaterProc, ghRead, ghVersion, ghAt,
     heartbeatAgeMs, version, acts[최근 5줄], lastError, lastWakeAt, consecutive, cooldownUntil}.
     ghRead 는 로컬 신선도를 모를 때만 GitHub API(설정 githubToken)로 로이창고 상태 파일을 한 번 읽어 본 결과
     코드(ok|http404|http403|err|no_token|local).
  ⑥ 끄기 — `HISTORY_NEIGHBOR_WAKE=0/off` 또는 설정 `neighborWake: false`. 경로 `roichanggoDir`/`ROICHANGGO_DIR`
     (기본 `C:\\로이창고`) · 로그 `wakeLog`/`roi_wake.log`.
"""
import csv
import io
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
import webbrowser

INTERVAL = 180.0
COOLDOWN = 15 * 60.0
BACKOFF_COOLDOWN = 60 * 60.0
MAX_WAKES_BEFORE_BACKOFF = 3
PROBE_TIMEOUT = 5.0
PROBE_URL = "http://127.0.0.1:4311/"
HEALTH_URL = "http://127.0.0.1:4311/api/health"
HEALTH_STALE_MS = 10 * 60 * 1000      # heartbeat.ageMs > 10분 = 멈춤 (로이창고 HEARTBEAT_GAP 600초)
REOPEN_DELAY = 8.0
START_DELAY = 8.0
DEFAULT_DIR = r"C:\로이창고"
BAT_NAME = "로이창고_서버.bat"
UPDATER_BAT = "로이창고_자동업데이트.bat"
UPDATER_TITLE = "로이창고 자동 업데이트"
UA = "HistoryMaker-RoiWake/2.3.85"
ENV_ENABLE = "HISTORY_NEIGHBOR_WAKE"
LOG_NAME = "roi_wake.log"
GH_API_URL = "https://api.github.com/repos/lsj1266/roichanggo/contents/sync/roichanggo_state.json?ref=sync"
ACTS_KEEP = 5

_COOLDOWN = {"until": 0.0}
_STATS = {"checks": 0, "wakes": 0, "last": "", "consecutive": 0}
_SUMMARY = {"checkedAt": "", "server4311": "", "updaterProc": None, "ghRead": "",
            "ghVersion": "", "ghAt": 0, "heartbeatAgeMs": None, "version": "",
            "acts": [], "lastError": "", "lastWakeAt": ""}
_LOCK = threading.Lock()


def enabled(settings=None):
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
    s = settings if isinstance(settings, dict) else {}
    p = str(s.get("wakeLog") or "").strip()
    if p:
        return p
    root = base or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, LOG_NAME)


def _now_text(now_s=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now_s if now_s else time.time()))


def write_log(line, settings=None, log=None, base=None, now_s=None):
    """콜백(콘솔 로그) + roi_wake.log 파일에 한 줄 · 최근 5줄을 요약(acts)에 남긴다."""
    text = "[roi_wake] " + str(line)[:400]
    if log:
        try:
            log(text)
        except Exception:
            pass
    ts = _now_text(now_s)
    try:
        p = log_path(settings, base)
        d = os.path.dirname(p)
        if d and not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
        with io.open(p, "a", encoding="utf-8") as f:
            f.write(ts + " " + text + "\n")
    except Exception:
        pass
    with _LOCK:
        _SUMMARY["acts"] = (list(_SUMMARY.get("acts") or []) + ["%s %s" % (ts[11:], text[:200])])[-ACTS_KEEP:]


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


def fetch_health(url=HEALTH_URL, timeout=PROBE_TIMEOUT, opener=None):
    """로이창고 `GET /api/health` → dict. 응답이 없거나 JSON 이 아니면 None."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        if opener is not None:
            raw = opener(req, timeout)
        else:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        d = json.loads(raw)
        return d if isinstance(d, dict) else None
    except Exception:
        return None


def health_fresh(health):
    """(fresh: bool|None, age_ms: int|None) — None = 신선도를 알 수 없음."""
    if not isinstance(health, dict):
        return None, None
    hb = health.get("heartbeat")
    age = None
    if isinstance(hb, dict):
        try:
            age = int(hb.get("ageMs"))
        except Exception:
            age = None
    if age is None or age < 0:
        return None, age
    return (age <= HEALTH_STALE_MS), age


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
    folder = roichanggo_dir(settings, env)
    bat = os.path.join(folder, BAT_NAME)
    if runner is None and not os.path.isfile(bat):
        return False
    return _popen_min(["cmd", "/c", bat, "/quiet"], folder, runner=runner)


def start_updater_bat(settings=None, runner=None, env=None):
    folder = roichanggo_dir(settings, env)
    bat = os.path.join(folder, UPDATER_BAT)
    if runner is None and not os.path.isfile(bat):
        return False
    return _popen_min(["cmd", "/c", "start", "/min", "", bat], folder, runner=runner)


def gh_read(settings=None, timeout=8.0, opener=None):
    """진단용 — GitHub API(설정 githubToken)로 로이창고 상태 파일을 한 번 읽어 본다 (판정에는 안 씀).

    돌려주는 (code, version, at): code ∈ ok|no_token|http404|http403|err
    """
    s = settings if isinstance(settings, dict) else {}
    tok = str(s.get("githubToken") or "").strip()
    if not tok:
        return "no_token", "", 0
    try:
        req = urllib.request.Request(GH_API_URL, headers={
            "Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": UA})
        if opener is not None:
            raw = opener(req, timeout)
        else:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        j = json.loads(raw)
        import base64
        content = j.get("content") or ""
        d = json.loads(base64.b64decode(content).decode("utf-8", "replace"))
        return "ok", str(d.get("version") or ""), int(d.get("at") or 0)
    except urllib.error.HTTPError as ex:
        code = int(getattr(ex, "code", 0) or 0)
        return ("http404" if code == 404 else "http403" if code in (403, 401) else "err"), "", 0
    except Exception:
        return "err", "", 0


def _set_cooldown(now_s, seconds):
    with _LOCK:
        _COOLDOWN["until"] = now_s + float(seconds)


def check_and_wake(settings=None, now=None, log=None, health_fn=None, procs=None,
                   start_server=None, start_updater=None, open_url=None, sleep=None,
                   gh_fn=None, base=None):
    """한 번 점검. 정상이면 아무 것도 안 하고 로그 0.

    돌려주는 dict: {"acted", "reason", "server4311", "updaterProc", "fresh", "heartbeatAgeMs",
                    "ghRead", "consecutive", "cooldown": 초}
    """
    settings = settings if isinstance(settings, dict) else {}
    now_s = float(now() if now is not None else time.time())
    health_fn = health_fn or (lambda: fetch_health())
    procs = procs or (lambda: updater_alive(settings))
    start_server = start_server or (lambda: start_server_bat(settings))
    start_updater = start_updater or (lambda: start_updater_bat(settings))
    open_url = open_url or webbrowser.open
    sleep = sleep or time.sleep
    with _LOCK:
        if now_s < float(_COOLDOWN.get("until") or 0.0):
            return {"acted": False, "reason": "cooldown"}
    _STATS["checks"] += 1
    res = {"acted": False, "reason": "ok", "server4311": "down", "updaterProc": False,
           "fresh": None, "heartbeatAgeMs": None, "ghRead": "", "consecutive": 0, "cooldown": COOLDOWN}
    try:
        health = health_fn()
        fresh, age = health_fresh(health)
        upd = False
        try:
            upd = bool(procs())
        except Exception:
            upd = False
        res["heartbeatAgeMs"] = age
        res["fresh"] = fresh
        res["updaterProc"] = upd
        ghcode = "local"
        if health is not None and fresh is None:
            # 로컬 신선도를 모를 때만 진단 삼아 GitHub 도 한 번 읽어 본다 (판정에는 안 씀)
            try:
                ghcode, gver, gat = (gh_fn or (lambda: gh_read(settings)))()
            except Exception:
                ghcode, gver, gat = "err", "", 0
            with _LOCK:
                _SUMMARY["ghVersion"], _SUMMARY["ghAt"] = gver, gat
        res["ghRead"] = ghcode
        with _LOCK:
            _SUMMARY.update({"checkedAt": _now_text(now_s), "updaterProc": upd,
                             "ghRead": ghcode, "heartbeatAgeMs": age,
                             "version": str((health or {}).get("version") or "")})
        if health is not None and fresh is True and upd:
            with _LOCK:
                _SUMMARY["server4311"] = "ok"
                _STATS["consecutive"] = 0
                _STATS["last"] = "ok"
            res["server4311"] = "ok"
            res["reason"] = "ok"
            return res                                    # 정상 — 아무 것도 안 함(로그 0)
        # 멈춤이거나 신선도를 모른다 → 깨운다
        lines = []
        alive = health is not None
        server_state = "ok" if alive else "down"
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
            h2 = health_fn()
            alive = h2 is not None
            fresh2, age2 = health_fresh(h2)
            if h2 is not None:
                res["heartbeatAgeMs"] = age2
                res["fresh"] = fresh2
                with _LOCK:
                    _SUMMARY["heartbeatAgeMs"] = age2
            server_state = "started" if alive else "down"
            lines.append("8초 뒤 4311 %s" % ("응답 있음" if alive else "여전히 응답 없음"))
        else:
            if fresh is False:
                lines.append("4311 은 응답하지만 heartbeat %d초 무소식 → 멈춤" % int((age or 0) / 1000))
            else:
                lines.append("4311 응답 있음 · heartbeat 신선도를 모름 → 한 번 깨움")
        if not upd:
            ok2 = False
            try:
                ok2 = bool(start_updater())
            except Exception as ex:
                lines.append("예외(자동 업데이트 bat): %s" % str(ex)[:80])
            res["updaterStarted"] = ok2
            res["updaterProc"] = True if ok2 else upd
            lines.append("자동 업데이트 창 없음 → 시작 %s" % ("완료" if ok2 else "실패(경로 확인)"))
        if alive:
            try:
                open_url(PROBE_URL)
                lines.append("4311 살아 있음 → 앱 화면 열기")
            except Exception as ex:
                lines.append("예외(화면 열기): %s" % str(ex)[:80])
        with _LOCK:
            _STATS["wakes"] += 1
            _STATS["consecutive"] = int(_STATS.get("consecutive") or 0) + 1
            cons = _STATS["consecutive"]
            cd = BACKOFF_COOLDOWN if cons > MAX_WAKES_BEFORE_BACKOFF else COOLDOWN
            _COOLDOWN["until"] = now_s + cd
            _SUMMARY["server4311"] = server_state
            _SUMMARY["lastWakeAt"] = _now_text(now_s)
            _STATS["last"] = "woken"
        res.update({"acted": True, "reason": "woken", "server4311": server_state,
                    "consecutive": cons, "cooldown": cd})
        write_log(" · ".join(lines), settings=settings, log=log, base=base, now_s=now_s)
    except Exception as ex:
        res["reason"] = "error"
        with _LOCK:
            _SUMMARY["lastError"] = str(ex)[:200]
        write_log("예외: %s" % str(ex)[:120], settings=settings, log=log, base=base, now_s=now_s)
    return res


def status():
    """heartbeat(history_state.json) 의 roiWake 에 싣는 요약."""
    with _LOCK:
        out = dict(_SUMMARY)
        out.update({"interval": INTERVAL, "cooldownSec": COOLDOWN,
                    "checkedCount": _STATS["checks"], "wakeCount": _STATS["wakes"],
                    "consecutive": _STATS["consecutive"], "last": _STATS["last"],
                    "cooldownUntil": _COOLDOWN.get("until") or 0.0,
                    "enabled": enabled()})
    return out


def reset_for_tests():
    with _LOCK:
        _COOLDOWN["until"] = 0.0
        _STATS.update({"checks": 0, "wakes": 0, "last": "", "consecutive": 0})
        _SUMMARY.update({"checkedAt": "", "server4311": "", "updaterProc": None, "ghRead": "",
                         "ghVersion": "", "ghAt": 0, "heartbeatAgeMs": None, "version": "",
                         "acts": [], "lastError": "", "lastWakeAt": ""})


def start_background(log=None, settings_fn=None, interval=INTERVAL, start_delay=START_DELAY,
                     stop_event=None, run_check=None):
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
