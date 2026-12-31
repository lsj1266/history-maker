# -*- coding: utf-8 -*-
"""v2.3.13 실시간 상태 보고 — 이 PC의 버전·작업 상태를 로이가 바로 읽는 파일로 올린다.

성재님 (2026-12-16 11:34): "그럼 실시간 버전 보고를 파일을 네가 만들면 되잖아."

왜 필요한가
  지금까지 이 PC는 '완성본 검수 패키지'(sync/history_previews)와 명령(remote_cmd.json)만
  주고받았다. 그래서 로이는 지금 깔린 버전이 몇인지, 자동 업데이트가 언제 무엇을 했는지,
  지금 무슨 작업이 몇 %인지 알 길이 없어 어젯밤 영상 기록(v2.3.9)만 보고
  "아직 v2.3.9 그대로"라고 잘못 말했다(2026-12-16 아침).

무엇을 하나 (0원 · 표준 라이브러리 · 검수 배달과 같은 GitHub 토큰 재사용)
  1) 켜지면 1회, 그 뒤 10분마다, 그리고 작업·원격 명령이 시작/끝날 때와 업데이트 직전에만
     `cmd` 브랜치 `sync/history_state.json` 한 파일을 새로 쓴다
  2) 담는 것: version · updatedAt · device · status · currentTask · lastTask · updater ·
     veoOpening/openingClips · mode · remote(마지막 명령 확인)
  3) 로이는
     https://raw.githubusercontent.com/lsj1266/history-maker/cmd/sync/history_state.json
     을 인증 없이 그대로 읽는다 (검수보고와 같은 방식)

원칙
  · 영상 제작·업로드·업데이트를 절대 막지 않는다 — 별도 스레드, 모든 예외는 삼키고 로그만
  · 남의 파일은 건드리지 않는다 — remote_cmd.json·검수 패키지는 그대로, 이 파일 하나만 덮어쓴다
  · 두 번 올리는 사이 최소 60초 — 명령 하나에 커밋이 쏟아지지 않게 한다
  · 토큰이 없거나 상태 보고를 끄면(설정 stateReport) 조용히 아무것도 하지 않는다

v2.3.16 — updater 에 version·applied·appliedAt 을 함께 싣고, 재기동 뒤 한 줄 설명도 실제 버전에 맞춘다.

v2.3.54 — 실패 원인(lastError · 최대 300자)과 제작로그 마지막 15줄(lastLogTail)을 상태 파일에 싣는다.
  2026-12-27 13:02 엘리베이터 재제작이 '성우·BGM 생성 60%'에서 멈췄는데 상태 파일에 사유가 없어
  원격에서 원인을 볼 수 없었다. 키·토큰은 가리고(앞 6자…뒤 4자) 담는다.
"""
import json
import os
import re
import socket
import threading
import time

from . import share as share_mod
from . import updater as updater_mod
from . import util
from . import version as version_mod

GH_PATH = "sync/history_state.json"
SCHEMA = 1
INTERVAL = 10 * 60            # 정기 보고 주기 (초)
START_DELAY = 15              # 프로그램을 켠 뒤 첫 보고까지 (초)
MIN_GAP = 60                  # 두 보고 사이 최소 간격 (초)
MAX_BYTES = 16 * 1024         # 올릴 파일 상한 (넘으면 긴 문장을 줄인다)
WHAT = "히스토리메이커 실시간 상태 — 프로그램이 자동으로 씁니다 (로이가 바로 읽는 파일)"

# v2.3.54 — 실패 사유·제작로그 마지막 줄 (키·토큰은 가린다)
MAX_ERROR_CHARS = 300         # lastError 최대 글자
LOG_TAIL_LINES = 15           # lastLogTail 줄 수
MAX_TAIL_LINE_CHARS = 300     # 한 줄 최대 글자

_SECRET_SETTING_KEYS = ("typecastKey", "paidGeminiKey", "pixabayKey", "pexelsKey",
                        "unsplashKey", "hfToken", "elevenKey", "githubToken")
_SECRET_SETTING_LISTS = ("geminiKeys",)
_SECRET_PATTERNS = (
    # Authorization: Bearer xxx
    (2, re.compile(r"(?i)\b(bearer)\s+([A-Za-z0-9._~+/=\-]{8,})")),
    # X-API-KEY: xxx · api_key=xxx · token=xxx · password=xxx (머리글 이름만 남기고 값은 가린다)
    (2, re.compile(r"(?i)((?:x-api-key|api[_-]?key|apikey|authorization|access[_-]?token|"
                   r"refresh[_-]?token|client[_-]?secret|secret|token|password)"
                   r"[\"']?\s*[:=]\s*[\"']?)([A-Za-z0-9._~+/=\-]{8,})")),
    # 주소의 ?key=xxx · &token=xxx
    (2, re.compile(r"(?i)([?&](?:key|api_key|access_token|token)=)([^&\s\"']+)")),
    # 키 모양 그대로 (Google · GitHub · OpenAI · OAuth · JWT)
    (1, re.compile(r"\b(AIza[0-9A-Za-z_\-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|"
                   r"github_pat_[A-Za-z0-9_]{16,}|sk-[A-Za-z0-9_\-]{12,}|"
                   r"ya29\.[A-Za-z0-9_\-.]{12,}|"
                   r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{4,})\b")),
    # 32자 이상 되는 긴 16진수 토큰
    (1, re.compile(r"\b([0-9a-fA-F]{32,})\b")),
)
_FAILURE = {"at": "", "error": "", "logTail": [], "taskId": "", "taskTitle": ""}

_LOCK = threading.Lock()
_WAKE = threading.Event()
_LAST = {"at": "", "ok": False, "commit": "", "skipped": "", "error": "", "reason": "", "bytes": 0}
_TRACK = {"task": None, "at": ""}
_DEVICE = {"name": ""}


# ------------------------------------------------------------------ 작은 도우미
def _now(now=None):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))


def _iso(now=None):
    """로이가 시간대까지 바로 알아보게 — 2026-12-16T11:40:02+09:00."""
    t = time.localtime(now)
    off = -(time.altzone if t.tm_isdst > 0 else time.timezone)
    sign = "+" if off >= 0 else "-"
    off = abs(off)
    return "%s%s%02d:%02d" % (time.strftime("%Y-%m-%dT%H:%M:%S", t), sign, off // 3600, (off % 3600) // 60)


def _pct(v):
    try:
        return round(max(0.0, min(100.0, float(v))), 1)
    except Exception:
        return 0.0


def _int(v, default=0):
    try:
        return int(v)
    except Exception:
        return default


def device_name():
    """이 PC 이름 — 두 대를 함께 써도 로이가 어느 쪽인지 알 수 있게."""
    with _LOCK:
        if _DEVICE["name"]:
            return _DEVICE["name"]
    name = ""
    try:
        name = str(os.environ.get("COMPUTERNAME") or "").strip()
    except Exception:
        name = ""
    if not name:
        try:
            name = socket.gethostname()
        except Exception:
            name = ""
    name = str(name or "").strip()[:60] or "이 PC"
    with _LOCK:
        _DEVICE["name"] = name
    return name


def mask_secrets(text="", settings=None):
    """v2.3.54 — 오류·로그 원문에 키·토큰이 섞여도 상태 파일에는 가려서 담는다 (앞 6자…뒤 4자)."""
    out = str(text if text is not None else "")
    if not out:
        return out
    try:
        secs = []
        if isinstance(settings, dict):
            for k in _SECRET_SETTING_KEYS:
                v = str(settings.get(k) or "").strip()
                if v:
                    secs.append(v)
            for k in _SECRET_SETTING_LISTS:
                for v in (settings.get(k) or []):
                    v = str(v or "").strip()
                    if v:
                        secs.append(v)
        for v in sorted(set(secs), key=len, reverse=True):
            if len(v) >= 8 and v in out:
                out = out.replace(v, util.mask_key(v))
        for ngroups, rx in _SECRET_PATTERNS:
            if ngroups == 2:
                out = rx.sub(lambda m: m.group(0)[:m.start(2) - m.start(0)] + util.mask_key(m.group(2)), out)
            else:
                out = rx.sub(lambda m: util.mask_key(m.group(1)), out)
    except Exception:
        return out
    return out


def record_failure(error="", logs=None, task=None, settings=None, when=None):
    """v2.3.54 — 작업 실패 순간의 오류(≤300자)와 제작로그 마지막 15줄을 상태 보고에 남긴다.

    · 키·토큰은 가리고 담는다 · 통신은 하지 않는다(하트비트만 깨운다).
    · 배치·단편 파이프라인이 예외로 멈췄을 때 서버가 부른다.
    """
    try:
        s = settings if isinstance(settings, dict) else {}
        err = mask_secrets(str(error or "").strip(), s)[:MAX_ERROR_CHARS]
        if isinstance(logs, str):
            raw_lines = str(logs).splitlines()
        else:
            raw_lines = list(logs or [])
        tail = []
        for ln in raw_lines[-LOG_TAIL_LINES:]:
            tail.append(mask_secrets(str(ln).rstrip(), s)[:MAX_TAIL_LINE_CHARS])
        t = task if isinstance(task, dict) else {}
        with _LOCK:
            _FAILURE.update({"at": _now(when), "error": err, "logTail": tail,
                             "taskId": str(t.get("id") or "")[:80],
                             "taskTitle": str(t.get("title") or "")[:120]})
            _LAST["reason"] = "실패"
    except Exception:
        return
    _WAKE.set()


def clear_failure():
    """v2.3.54 — 새 작업이 시작되거나 성공적으로 끝나면 지난 실패 기록을 비운다."""
    with _LOCK:
        _FAILURE.update({"at": "", "error": "", "logTail": [], "taskId": "", "taskTitle": ""})


def last_failure():
    """v2.3.54 — 마지막 실패 기록 사본(테스트·진단용)."""
    with _LOCK:
        return {"at": _FAILURE["at"], "error": _FAILURE["error"],
                "logTail": list(_FAILURE["logTail"]),
                "taskId": _FAILURE["taskId"], "taskTitle": _FAILURE["taskTitle"]}


def _typecast_key_valid(settings=None):
    """v2.3.55 — Typecast 키가 ASCII 형식으로 정상인지 (한글·‘…’ 등이 섞이면 False)."""
    try:
        from . import typecast_tts as _tc
        return bool(_tc.key_looks_valid(settings or {}))
    except Exception:
        return False


def _clips(v):
    """오프닝 컷 수 — 3컷이면 3, 그 밖의 값은 1컷(가장 싼 쪽). remote_cmd.clamp_opening_clips 와 같은 규칙."""
    try:
        return 3 if int(v) == 3 else 1
    except Exception:
        return 1


def github_cfg(settings=None):
    """검수 배달(share.push_github)과 **같은 토큰·저장소·브랜치**를 그대로 쓴다."""
    s = settings or {}
    return {
        "token": str(s.get("githubToken") or "").strip(),
        "repo": str(s.get("githubRepo") or share_mod.DEFAULT_REPO).strip() or share_mod.DEFAULT_REPO,
        "branch": str(s.get("githubBranch") or share_mod.DEFAULT_BRANCH).strip() or share_mod.DEFAULT_BRANCH,
        "enabled": bool(s.get("stateReport", True)),
    }


def state_url(repo=None, branch=None):
    """로이가 인증 없이 읽는 주소 — share.RAW_HEAD 와 같은 형식."""
    return share_mod.RAW_HEAD % (repo or share_mod.DEFAULT_REPO,
                                 branch or share_mod.DEFAULT_BRANCH, GH_PATH)


def _updater_state(settings=None):
    """자동 업데이트가 마지막으로 언제 무엇을 했는지 (업데이트 직전 보고에도 실린다)."""
    enabled = bool((settings or {}).get("autoUpdate", True))
    out = {"enabled": enabled, "version": "", "lastCheck": "", "lastResult": "", "latest": "",
           "applied": "", "appliedAt": "", "message": "", "upToDate": False}
    try:
        st = updater_mod.status(enabled=enabled) or {}
    except Exception:
        return out
    # v2.3.16 — 재기동 뒤에도 '지금 켜진 버전'·'방금 적용한 버전'이 실제와 같게 실린다
    for k in ("version", "lastCheck", "lastResult", "latest", "applied", "appliedAt", "message"):
        if st.get(k) is not None:
            out[k] = str(st.get(k))[:120]
    out["upToDate"] = bool(st.get("upToDate"))
    return out


def status_note(status, task=None, updater=None):
    """화면·파일 어디서 봐도 한 줄로 뜻이 통하게."""
    st = str(status or "")
    if st == "updating":
        return "업데이트 적용 중 — 곧 새 버전으로 다시 켜집니다"
    if st == "running" and isinstance(task, dict):
        bits = [str(task.get("title") or "작업")]
        if task.get("stepName"):
            bits.append(str(task["stepName"]))
        if task.get("overall"):
            bits.append("%s%%" % _pct(task.get("overall")))
        return "제작 중 — " + " · ".join(bits)
    up = updater or {}
    if up.get("applied"):
        return "쉬는 중 — v%s 로 업데이트됨 (%s)" % (up.get("applied"), up.get("appliedAt") or "")
    if up.get("lastResult") == "updated":
        return "업데이트 적용됨 — 곧 새 버전으로 다시 켜집니다"
    if up.get("lastResult") == "uptodate":
        return "쉬는 중 — 최신 버전 확인됨 (%s)" % (up.get("lastCheck") or "")
    if up.get("lastResult") == "error":
        return "쉬는 중 — 업데이트 확인 실패 (%s)" % (up.get("message") or "")
    return "쉬는 중"


# ------------------------------------------------------------------ 지금 상태
def _track_task(task, now_text):
    """방금까지 돌던 작업이 없어졌으면 '마지막 작업'으로 남긴다 — 로이가 끝난 걸 바로 안다."""
    with _LOCK:
        if isinstance(task, dict) and task:
            _TRACK["task"] = {k: task.get(k) for k in ("id", "kind", "title", "stepName", "overall", "count")}
            _TRACK["at"] = now_text
            return None
        prev = _TRACK.get("task")
        if not prev:
            return None
        done = dict(prev)
        done["endedAt"] = _TRACK.get("at") or ""
        return done


def _current_task(snapshot):
    job = (snapshot or {}).get("runningJob") or None
    if not isinstance(job, dict) or not job:
        return None
    return {
        "id": str(job.get("id") or ""),
        "kind": str(job.get("kind") or ""),
        "title": str(job.get("title") or "")[:120],
        "step": _int(job.get("step")),
        "stepName": str(job.get("stepName") or "")[:60],
        "message": str(job.get("message") or "")[:160],
        "overall": _pct(job.get("overall")),
        "percent": _pct(job.get("overall")),      # v2.3.15 — 진행률(%)
        "stepPct": _pct(job.get("stepPct")),
        "elapsed": _int(job.get("elapsed")),
        "count": _int(job.get("count"), 1) or 1,
    }


def build_state(snapshot=None, settings=None, status=None, updater=None, now=None):
    """로이가 읽는 한 장의 상태 — snapshot 은 서버가 넘겨 준 지금 화면 상태."""
    snap = snapshot or {}
    s = settings or {}
    now_text = _now(now)
    task = _current_task(snap)
    last = _track_task(task, now_text)
    up = updater if isinstance(updater, dict) else _updater_state(s)
    st = str(status or "").strip().lower()
    if st not in ("idle", "running", "updating"):
        st = "running" if task else "idle"
    remote = snap.get("remote") if isinstance(snap.get("remote"), dict) else {}
    cfg = github_cfg(s)
    fail = last_failure()
    last_error = snap.get("lastError") if snap.get("lastError") is not None else fail["error"]
    tail = snap.get("lastLogTail") if snap.get("lastLogTail") is not None else fail["logTail"]
    if isinstance(tail, str):
        tail = tail.splitlines()
    last_error = mask_secrets(str(last_error or "").strip(), s)[:MAX_ERROR_CHARS]
    log_tail = [mask_secrets(str(x or "").rstrip(), s)[:MAX_TAIL_LINE_CHARS]
                for x in list(tail or [])[-LOG_TAIL_LINES:]]
    state = {
        "schema": SCHEMA,
        "what": WHAT,
        "version": str(version_mod.VERSION),
        "updatedAt": now_text,
        "updatedAtIso": _iso(now),
        "device": device_name(),
        "status": st,
        "statusNote": status_note(st, task, up),
        "currentTask": task,
        "lastTask": last,
        "updater": up,
        "mode": str(snap.get("mode") or s.get("mode") or ""),
        "veoOpening": bool(s.get("veoOpening") if snap.get("veoOpening") is None else snap.get("veoOpening")),
        "openingClips": _clips(s.get("openingClips") if snap.get("openingClips") is None else snap.get("openingClips")),
        # v2.3.53 — 성우 진단(키 값은 절대 담지 않는다): 집 PC에 Typecast API 키가 있는지 원격으로 확인
        "hasTypecastKey": (bool(snap.get("hasTypecastKey")) if snap.get("hasTypecastKey") is not None
                           else bool(str(s.get("typecastKey") or os.environ.get("TYPECAST_API_KEY") or "").strip())),
        # v2.3.55 — 키 형식(ASCII · 길이)이 정상인가 · 비ASCII 글자가 있으면 False (키 값은 담지 않는다)
        "typecastKeyValid": (bool(snap.get("typecastKeyValid")) if snap.get("typecastKeyValid") is not None
                             else _typecast_key_valid(s)),
        "voiceEngine": str(snap.get("voiceEngine") or s.get("voiceEngine") or ""),
        "voiceResolved": str(snap.get("voiceResolved") or ""),
        "keySummary": str(snap.get("keySummary") or "")[:120],
        "remote": {k: mask_secrets(str(remote.get(k) or ""), s)[:120] for k in
                   ("lastCheck", "lastResult", "lastId", "lastTitle", "current", "lastMessage",
                    "lastError")},
        # v2.3.54 — 마지막 실패 사유·제작로그 마지막 15줄 (키·토큰은 가림) — 원격에서 원인을 바로 본다
        "lastError": last_error,
        "lastLogTail": log_tail,
        # v2.3.86 — 🐕 이웃 깨우기 진단 요약(원격에서 바로 본다) : checkedAt · server4311 · updaterProc · ghRead ·
        #   heartbeatAgeMs · version · acts[최근 5줄] · lastError · lastWakeAt · consecutive
        "roiWake": _roi_wake_state(snap.get("roiWake")),
        "stateUrl": state_url(cfg["repo"], cfg["branch"]),
    }
    return state


def _roi_wake_state(rw):
    """v2.3.86 — roiWake 요약을 history_state 에 실을 크기로 다듬는다 (키·토큰 없음)."""
    if not isinstance(rw, dict):
        return {}
    out = {}
    for k in ("checkedAt", "server4311", "updaterProc", "ghRead", "ghVersion", "ghAt",
              "heartbeatAgeMs", "version", "lastError", "lastWakeAt", "consecutive",
              "cooldownUntil", "wakeCount", "checkedCount", "last"):
        if k in rw:
            v = rw.get(k)
            out[k] = str(v)[:80] if isinstance(v, str) else v
    acts = rw.get("acts")
    if isinstance(acts, list):
        out["acts"] = [str(x)[:200] for x in acts[-5:]]
    return out


def payload_bytes(state):
    """올릴 바이트 — 사람도 로이도 그대로 읽는 UTF-8 JSON."""
    data = json.dumps(state, ensure_ascii=False, indent=2).encode("utf-8")
    if len(data) > MAX_BYTES:
        slim = dict(state)
        task = slim.get("currentTask")
        if isinstance(task, dict):
            slim["currentTask"] = {k: (str(v)[:80] if isinstance(v, str) else v) for k, v in task.items()}
        tail = slim.get("lastLogTail")
        if isinstance(tail, list) and tail:
            slim["lastLogTail"] = [str(x)[:140] for x in tail[-6:]]
        data = json.dumps(slim, ensure_ascii=False, indent=2).encode("utf-8")
        if len(data) > MAX_BYTES:
            slim["lastLogTail"] = []
            data = json.dumps(slim, ensure_ascii=False, indent=2).encode("utf-8")
    return data


def commit_message(status=None, reason="", now=None):
    tag = {"updating": "업데이트 직전", "running": "제작 중"}.get(str(status or ""))
    tag = tag or str(reason or "").strip() or "정기"
    return "상태 보고 %s — v%s · %s" % (_now(now), version_mod.VERSION, tag)


# ------------------------------------------------------------------ 올리기
def _remember(out):
    with _LOCK:
        _LAST.update({"at": out.get("at", ""), "ok": bool(out.get("ok")),
                      "commit": out.get("commit", ""), "skipped": out.get("skipped", ""),
                      "error": out.get("error", ""), "bytes": out.get("bytes", 0)})


def push_once(snapshot=None, settings=None, log=None, http=None, status=None,
              reason="", now=None):
    """지금 상태를 계산해 **한 번** 올린다. 실패해도 예외를 던지지 않는다."""
    out = {"ok": False, "at": _now(now), "skipped": "", "error": "", "commit": "", "bytes": 0, "url": ""}
    try:
        s = dict(settings if settings is not None else util.load_settings())
    except Exception:
        s = {}
    cfg = github_cfg(s)
    out["url"] = state_url(cfg["repo"], cfg["branch"])
    if not cfg["enabled"]:
        out["skipped"] = "상태 보고가 꺼져 있습니다"
        _remember(out)
        return out
    if not cfg["token"]:
        out["skipped"] = "깃허브 토큰이 없습니다"
        _remember(out)
        return out
    try:
        data = payload_bytes(build_state(snapshot=snapshot() if callable(snapshot) else snapshot,
                                         settings=s, status=status, now=now))
    except Exception as ex:
        out["error"] = "상태를 만들지 못했습니다: %s" % str(ex)[:120]
        _remember(out)
        return out
    out["bytes"] = len(data)
    try:
        res = share_mod.push_github([(GH_PATH, data)], cfg,
                                    message=commit_message(status=status, reason=reason, now=now),
                                    http=http) or {}
    except Exception as ex:
        res = {"ok": False, "error": str(ex)[:160]}
    out["commit"] = str(res.get("commit") or "")
    if res.get("ok"):
        out["ok"] = True
    else:
        out["error"] = str(res.get("error") or "올리지 못했습니다")[:160]
    _remember(out)
    if log:
        try:
            log("상태 보고 %s" % ("올림 (%s)" % out["at"] if out["ok"]
                                 else "실패 — " + (out["error"] or out["skipped"])))
        except Exception:
            pass
    return out


def record_event(reason=""):
    """작업·명령이 시작/끝난 순간 — 다음 보고를 곧바로 하게 깨운다 (여기서는 통신하지 않는다)."""
    with _LOCK:
        _LAST["reason"] = str(reason or "")
    _WAKE.set()


def status():
    """화면·진단용 — 마지막으로 올린 때와 결과."""
    with _LOCK:
        st = dict(_LAST)
        st["task"] = dict(_TRACK.get("task") or {})
    st["url"] = state_url()
    st["interval"] = INTERVAL
    st["minGap"] = MIN_GAP
    return st


def _reset_for_tests():
    with _LOCK:
        _LAST.update({"at": "", "ok": False, "commit": "", "skipped": "", "error": "", "reason": "", "bytes": 0})
        _TRACK["task"] = None
        _TRACK["at"] = ""
        _FAILURE.update({"at": "", "error": "", "logTail": [], "taskId": "", "taskTitle": ""})
    _WAKE.clear()


# ------------------------------------------------------------------ 백그라운드
def start_background(snapshot=None, log=None, interval=INTERVAL, delay=START_DELAY,
                     enabled_fn=None, http=None, min_gap=MIN_GAP):
    """서버가 켜질 때 한 번 부르면, 기동 1회 + 주기 보고 + 이벤트 보고를 하는 스레드를 띄운다."""
    def _loop():
        if delay:
            time.sleep(delay)
        last = 0.0
        while True:
            try:
                enabled = True
                if enabled_fn:
                    try:
                        enabled = bool(enabled_fn())
                    except Exception:
                        enabled = True
                if enabled:
                    wait = min_gap - (time.time() - last)
                    if wait > 0:
                        _WAKE.wait(wait)          # 몰려온 이벤트는 모아서 한 번만
                    _WAKE.clear()
                    with _LOCK:
                        reason = _LAST.get("reason") or ""
                        _LAST["reason"] = ""
                    push_once(snapshot=snapshot, log=log, http=http, reason=reason)
                    last = time.time()
                else:
                    _WAKE.clear()
            except Exception as ex:
                if log:
                    try:
                        log("상태 보고 오류: %s" % str(ex)[:150])
                    except Exception:
                        pass
            _WAKE.wait(interval)

    t = threading.Thread(target=_loop, name="hm-heartbeat", daemon=True)
    t.start()
    return t
