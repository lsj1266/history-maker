# -*- coding: utf-8 -*-
"""자동 업데이트 (v2.1) — 표준 라이브러리만 사용.

흐름
  1. 원격 `version.json`을 읽어 지금 버전(`engine/version.py`)보다 새 버전인지 확인
  2. 새 버전이면 ZIP을 받아 `프로그램 파일만` 덮어쓴다 (설정·영상·토큰·캐시는 절대 건드리지 않음)
  3. 서버가 스스로 다시 시작한다 (실패하면 `히스토리메이커_실행.bat`의 재시작 루프가 이어받는다)

원칙
  · git 없이 동작한다 — urllib / zipfile / json / hashlib 만 사용
  · 업데이트는 `작업이 없을 때`만 한다 (영상 만드는 중에는 시작하지 않고, 끝나기를 기다렸다 적용)
  · 지워지는 파일은 없다. ZIP에 있는 프로그램 파일을 덮어쓰기만 한다.
  · 받은 ZIP의 sha256이 version.json과 다르면 적용하지 않는다.

v2.3.16 — 감시가 한 번 돌고 멈추던 문제(성재님 2026-12-17 "히스토리는 업데이트문제해결해")
  · 확인 주기 6시간 → 10분. 감시 스레드가 어떤 오류에도 죽지 않게 바깥 try 로 감쌌다.
  · 제작 중에는 20초마다 idle 인지만 다시 보고, 끝나는 즉시 확인·적용·재기동한다.
  · 재기동 뒤에도 .update_state.json 의 applied·latest 로 실제 버전과 upToDate 를 맞춘다.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

VERSION_URL = "https://raw.githubusercontent.com/lsj1266/history-maker/main/version.json"
STATE_PATH = os.path.join(BASE, ".update_state.json")
PENDING_PATH = os.path.join(BASE, ".update_pending")
FAIL_PATH = os.path.join(BASE, ".update_failed")

INTERVAL = 10 * 60            # 새 버전 확인 주기 (초) — v2.3.16: 6시간 → 10분마다
START_DELAY = 25              # 프로그램을 켠 뒤 첫 확인까지 (초)
BUSY_POLL = 20                # 영상 제작 중(idle=False)일 때 다시 idle 인지 보는 간격 (초)
RETRY_DELAY = 15 * 60         # (예전 이름 유지) 오류가 났을 때 다시 보기까지 (초)
SLEEP_STEP = 1.0              # 대기 중 깨어 확인하는 최대 간격 (초)
TIMEOUT = 15                  # version.json 요청 제한 시간
DL_TIMEOUT = 120              # ZIP 내려받기 제한 시간
MAX_ZIP = 150 * 1024 * 1024   # 150MB 넘는 ZIP은 받지 않는다
RESTART_CODE = 42             # bat 재시작 루프가 알아보는 종료 코드

UA = "HistoryMaker-Updater/2.2 (python-urllib)"

# 절대 덮어쓰지 않는 파일 / 폴더 (사용자 데이터)
PROTECTED_FILES = {
    "설정.json",
    "client_secrets.json",
    "youtube_token.json",
    "제작이력.json",
    ".update_state.json",
    ".update_pending",
    ".update_failed",
    ".remote_seen.json",
    ".remote_state.json",
    ".remote_uploads.json",
    ".remote_reshorts.json",    # v2.3.48 쇼츠 재굽기 원장(이 PC 전용)
    "used_media.json",          # v2.3.44 편 간 실사 사진 중복 방지 기록(이 PC 전용)
    "used_media_ledger.json",   # v2.3.90 채널별 최근 사용 실사 장부(이 PC 전용)
    ".share_done.json",
    ".history_topics",
    ".auto_state.json",
    ".update_restarting",
}
# v2.3.40 — 모드별 토큰(youtube_token_history/story/health/essay….json) · client_secrets 변형도 ZIP으로 덮어쓰지 않는다
PROTECTED_PREFIXES = ("youtube_token", "client_secrets", ".auto_state_", "제작이력_")  # v2.3.41 채널별 상태·이력
PROTECTED_DIRS = {
    "영상",        # 결과물 (OUTPUT_ROOT)
    "output",      # 예전 이름
    ".tts_cache",
    "cache",
    "tools",       # 내려받은 ffmpeg 등
    "logs",
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "내목소리",     # v2.3.31 내 녹음 음성 (이 PC 전용)
    ".yt_story",   # 유튜브 스토리 자료 캐시 (이 PC 전용)
}


# ------------------------------------------------------------------ 버전
def current_version():
    from . import version as version_mod
    return version_mod.VERSION


def build_date():
    from . import version as version_mod
    return getattr(version_mod, "BUILD", "")


def parse_version(text):
    """'v2.1.0' / '2.1' / '2.1.0.3' → (2, 1, 0) 형태의 비교용 튜플."""
    nums = []
    cur = ""
    for ch in str(text or ""):
        if ch.isdigit():
            cur += ch
        elif cur:
            nums.append(int(cur))
            cur = ""
            if len(nums) >= 4:
                break
    if cur and len(nums) < 4:
        nums.append(int(cur))
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:4])


def is_newer(remote, local):
    a, b = parse_version(remote), parse_version(local)
    return a > b


# ------------------------------------------------------------------ 상태 파일
def _now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def _write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def read_state():
    return _read_json(STATE_PATH, {}) or {}


def write_state(**kw):
    st = read_state()
    st.update(kw)
    st["current"] = current_version()
    try:
        _write_json(STATE_PATH, st)
    except Exception:
        pass
    return st


def status(enabled=True):
    """화면·상태 보고(history_state.json) 표시용 상태.

    v2.3.16 — 업데이트 후 새 버전으로 다시 켜졌을 때도 숫자가 실제와 맞게:
      · applied  : 방금 적용되어 지금 돌고 있는 버전 (재기동 뒤에는 상태 파일에 남는다)
      · version  : 지금 켜져 있는 버전
      · latest   : 원격 최신(또는 방금 적용한) 버전
      · upToDate : 지금 켜져 있는 버전이 latest 이상이면 True (lastResult 가 error 일 때만 False)
    """
    st = read_state()
    cur = current_version()
    applied = ""
    if os.path.isfile(PENDING_PATH):
        applied = str(_read_json(PENDING_PATH, {}).get("applied", "") or "")
    if not applied:
        applied = str(st.get("applied") or "")
    latest = str(st.get("latest") or "")
    if not latest and applied:
        latest = applied
    if applied and is_newer(applied, latest):
        latest = applied
    up_to_date = bool(latest) and (not is_newer(latest, cur)) and st.get("lastResult") != "error"
    return {
        "version": cur,
        "build": build_date(),
        "enabled": bool(enabled),
        "latest": latest,
        "lastCheck": st.get("lastCheck", ""),
        "lastResult": st.get("lastResult", ""),
        "message": st.get("message", ""),
        "upToDate": up_to_date,
        "applied": applied,
        "appliedAt": str(st.get("appliedAt") or ""),
        "autoRestart": True,
        "remote": st.get("remote") or VERSION_URL,
    }


# ------------------------------------------------------------------ 원격 확인
def _open(url, timeout=TIMEOUT, headers=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    return urllib.request.urlopen(req, timeout=timeout)


def cache_bust(url, now=None):
    """raw.githubusercontent.com의 5분 CDN 캐시를 피해 매번 새 version.json을 받는다 (v2.2.3)."""
    u = str(url or "")
    if not u:
        return u
    t = int(now if now is not None else time.time())
    if re.search(r"([?&])t=\d+", u):
        return re.sub(r"([?&])t=\d+", r"\g<1>t=%d" % t, u, count=1)
    return "%s%st=%d" % (u, "&" if "?" in u else "?", t)


def fetch_remote(version_url=None, timeout=TIMEOUT):
    """원격 version.json을 읽는다. 실패하면 RuntimeError."""
    url = cache_bust(version_url or VERSION_URL)
    try:
        with _open(url, timeout=timeout,
                   headers={"Cache-Control": "no-cache, no-store, max-age=0", "Pragma": "no-cache"}) as r:
            if getattr(r, "status", 200) != 200:
                raise RuntimeError("HTTP %s" % r.status)
            raw = r.read(2 * 1024 * 1024)
    except urllib.error.HTTPError as ex:
        raise RuntimeError("원격 주소 응답 %s" % ex.code)
    except urllib.error.URLError as ex:
        raise RuntimeError("인터넷 연결 실패 (%s)" % getattr(ex, "reason", ex))
    except Exception as ex:
        raise RuntimeError("원격 확인 실패: %s" % str(ex)[:120])
    try:
        info = json.loads(raw.decode("utf-8-sig"))
    except Exception:
        raise RuntimeError("원격 version.json 형식이 올바르지 않습니다")
    if not isinstance(info, dict) or not info.get("version"):
        raise RuntimeError("원격 version.json에 version이 없습니다")
    return info


def check(version_url=None, timeout=TIMEOUT):
    """원격 버전만 확인 (내려받지 않음)."""
    info = fetch_remote(version_url, timeout)
    latest = str(info.get("version"))
    cur = current_version()
    return {"ok": True, "info": info, "latest": latest, "current": cur,
            "newer": is_newer(latest, cur), "newerOk": bool(info.get("mandatory", False)),
            "checked": _now_text()}


def zip_url_of(info, version_url=None):
    """version.json에서 ZIP 주소를 고른다. 상대 경로면 version.json 위치 기준."""
    raw = str(info.get("zip") or info.get("zipUrl") or "").strip()
    fallback = str(info.get("zipFallback") or "").strip()
    base = version_url or VERSION_URL
    if raw and not raw.startswith(("http://", "https://")):
        raw = urllib.parse.urljoin(base, raw)
    if fallback and not fallback.startswith(("http://", "https://")):
        fallback = urllib.parse.urljoin(base, fallback)
    return raw, fallback


# ------------------------------------------------------------------ 내려받기
def download(url, dest, timeout=DL_TIMEOUT, max_bytes=MAX_ZIP, log=None):
    """ZIP을 dest에 저장하고 (크기, sha256)을 돌려준다."""
    size = 0
    digest = hashlib.sha256()
    with _open(url, timeout=timeout) as r, open(dest, "wb") as f:
        total = 0
        try:
            total = int(r.headers.get("Content-Length") or 0)
        except Exception:
            total = 0
        if total and total > max_bytes:
            raise RuntimeError("파일이 너무 큽니다 (%dMB)" % (total // 1048576))
        while True:
            chunk = r.read(262144)
            if not chunk:
                break
            size += len(chunk)
            if size > max_bytes:
                raise RuntimeError("파일이 너무 큽니다")
            digest.update(chunk)
            f.write(chunk)
    if size == 0:
        raise RuntimeError("빈 파일을 받았습니다")
    if log:
        log("업데이트 파일 내려받음 (%.1fMB)" % (size / 1048576.0))
    return size, digest.hexdigest()


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(262144)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


# ------------------------------------------------------------------ ZIP 적용
def _archive_prefix(names):
    """GitHub 아카이브처럼 최상위 폴더가 하나면 그 폴더를 벗긴다."""
    tops = set()
    for n in names:
        parts = n.split("/")
        if len(parts) > 1 and parts[0]:
            tops.add(parts[0])
    if len(tops) != 1:
        return ""
    top = tops.pop()
    if (top + "/서버.py") in names or (top + "/engine/version.py") in names:
        return top + "/"
    return ""


def _is_protected(rel):
    parts = [p for p in rel.replace("\\", "/").split("/") if p]
    if not parts:
        return True
    for p in parts:
        if p in PROTECTED_DIRS:
            return True
    name = parts[-1]
    if "/".join(parts) in PROTECTED_FILES or name in PROTECTED_FILES:
        return True
    if name.startswith(PROTECTED_PREFIXES):
        return True
    if name.endswith((".pyc", ".pyo")):
        return True
    if name.startswith(".tmp_"):
        return True
    return False


def safe_target(base, rel):
    """base 밖으로 나가는 경로(../, 절대경로)를 막는다."""
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or rel.startswith("../") or "/../" in rel or rel == "..":
        return None
    target = os.path.abspath(os.path.join(base, *rel.split("/")))
    root = os.path.abspath(base)
    if target != root and not target.startswith(root + os.sep):
        return None
    return target


def apply_zip(zip_path, base=None, log=None, expected_version=""):
    """프로그램 파일만 덮어쓴다. 보호 대상은 그대로 둔다."""
    base = base or BASE
    updated, skipped, failed = [], [], []
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        prefix = _archive_prefix(names)
        for name in names:
            rel = name[len(prefix):] if prefix and name.startswith(prefix) else name
            if not rel or rel.endswith("/"):
                continue
            if _is_protected(rel):
                skipped.append(rel)
                continue
            target = safe_target(base, rel)
            if not target:
                skipped.append(rel)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".upd_", suffix=".tmp")
            try:
                with z.open(name) as src, os.fdopen(fd, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                if os.path.exists(target):
                    try:
                        os.chmod(tmp, os.stat(target).st_mode)
                    except Exception:
                        pass
                os.replace(tmp, target)
                updated.append(rel)
            except Exception as ex:
                failed.append("%s (%s)" % (rel, str(ex)[:60]))
                try:
                    if os.path.exists(tmp):
                        os.remove(tmp)
                except Exception:
                    pass
    if not updated:
        raise RuntimeError("ZIP에 적용할 프로그램 파일이 없습니다")
    if log:
        log("프로그램 파일 %d개 갱신 · 보호 파일 %d개 유지" % (len(updated), len(skipped)))
        if failed:
            log("다음 실행 때 반영될 파일: " + ", ".join(failed[:5]))
    return {"ok": True, "files": len(updated), "updated": updated,
            "skipped": skipped, "failed": failed, "version": expected_version}


# ------------------------------------------------------------------ 확인 + 적용
def check_and_update(version_url=None, base=None, log=None, enabled=True,
                     dry_run=False, apply=True, before_apply=None):
    """한 번 확인하고, 새 버전이면 적용까지. 결과 dict를 돌려준다.

    before_apply: v2.3.13 — 적용 **직전**에 한 번 불린다(로이에게 '업데이트 중'을 알리는 용도).
                  이 안에서 무슨 일이 있어도 업데이트는 그대로 진행한다.
    """
    base = base or BASE
    if not enabled:
        write_state(lastResult="disabled", message="자동 업데이트가 꺼져 있습니다", lastCheck=_now_text())
        return {"ok": True, "status": "disabled", "current": current_version()}

    cur = current_version()
    try:
        r = check(version_url)
    except RuntimeError as ex:
        write_state(lastResult="error", message=str(ex), lastCheck=_now_text(),
                    remote=version_url or VERSION_URL)
        return {"ok": False, "status": "error", "error": str(ex), "current": cur}

    info = r["info"]
    latest = r["latest"]
    if not r["newer"]:
        # v2.3.16 — 최신임을 확인했으니 '방금 업데이트됨' 표시(applied)는 내린다
        write_state(lastResult="uptodate", latest=latest, applied="", appliedAt="",
                    message="최신 버전입니다",
                    lastCheck=r["checked"], remote=version_url or VERSION_URL)
        return {"ok": True, "status": "uptodate", "current": cur, "latest": latest}

    if dry_run or not apply:
        write_state(lastResult="available", latest=latest,
                    message="새 버전 %s 있음" % latest, lastCheck=r["checked"],
                    remote=version_url or VERSION_URL)
        return {"ok": True, "status": "available", "current": cur, "latest": latest,
                "notes": info.get("notes", "")}

    if log:
        log("새 버전 %s 발견 — 내려받는 중…" % latest)
    url, fallback = zip_url_of(info, version_url)
    errors = []
    tmpdir = tempfile.mkdtemp(prefix="hm_upd_")
    zp = os.path.join(tmpdir, "update.zip")
    size = 0
    digest = ""
    for u in [x for x in (url, fallback) if x]:
        try:
            size, digest = download(u, zp, log=log)
            break
        except Exception as ex:
            errors.append("%s → %s" % (u, str(ex)[:100]))
            digest = ""
    if not digest:
        shutil.rmtree(tmpdir, ignore_errors=True)
        msg = "업데이트 파일을 받지 못했습니다: " + (" / ".join(errors) or "주소 없음")
        write_state(lastResult="error", latest=latest, message=msg[:300],
                    lastCheck=r["checked"], remote=version_url or VERSION_URL)
        return {"ok": False, "status": "error", "error": msg, "current": cur, "latest": latest}

    want = str(info.get("sha256") or "").strip().lower()
    if want and want != digest:
        shutil.rmtree(tmpdir, ignore_errors=True)
        msg = "내려받은 파일이 원본과 다릅니다 (검사값 불일치)"
        write_state(lastResult="error", latest=latest, message=msg,
                    lastCheck=r["checked"], remote=version_url or VERSION_URL)
        return {"ok": False, "status": "error", "error": msg, "current": cur, "latest": latest}

    try:
        # v2.3.13 — 적용 직전 한 번 (상태 보고). 실패해도 업데이트를 막지 않는다.
        if before_apply:
            try:
                before_apply(latest)
            except Exception:
                pass
        res = apply_zip(zp, base=base, log=log, expected_version=latest)
    except Exception as ex:
        shutil.rmtree(tmpdir, ignore_errors=True)
        msg = "업데이트 적용 실패: %s" % str(ex)[:200]
        write_state(lastResult="error", latest=latest, message=msg,
                    lastCheck=r["checked"], remote=version_url or VERSION_URL)
        return {"ok": False, "status": "error", "error": msg, "current": cur, "latest": latest}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    try:
        _write_json(PENDING_PATH, {"applied": latest, "at": _now_text(),
                                   "files": res["files"], "previous": cur})
    except Exception:
        pass
    write_state(lastResult="updated", latest=latest, applied="", appliedAt="",
                message="새 버전 %s 적용 완료" % latest,
                lastCheck=r["checked"], remote=version_url or VERSION_URL,
                updatedAt=_now_text(), previous=cur)
    return {"ok": True, "status": "updated", "current": cur, "latest": latest,
            "files": res["files"], "bytes": size, "notes": info.get("notes", "")}


def mark_started():
    """새로 켜졌을 때: 적용 표시가 있으면 '방금 업데이트됨'으로 남긴다.

    v2.3.16 — 재기동 뒤에도 applied·latest·upToDate 가 실제 상태와 맞도록
    적용한 버전을 상태 파일에 남긴다(다음 '최신 버전' 확인 때 지워진다).
    """
    if not os.path.isfile(PENDING_PATH):
        return {}
    info = _read_json(PENDING_PATH, {}) or {}
    applied = str(info.get("applied") or "")
    kw = {"lastResult": "updated",
          "message": "새 버전 %s로 업데이트되었습니다" % applied,
          "updatedAt": info.get("at", ""), "lastCheck": _now_text(),
          "applied": applied, "appliedAt": info.get("at", "")}
    if applied:
        kw["latest"] = applied
    if info.get("previous"):
        kw["previous"] = info.get("previous")
    write_state(**kw)
    try:
        os.remove(PENDING_PATH)
    except Exception:
        pass
    return info


# ------------------------------------------------------------------ 백그라운드
_BUSY = {"checking": False}
_LOOP = {"stopped": False}        # v2.3.16 — 업데이트를 적용해 재기동하는 중이면 감시를 다시 띄우지 않는다


def _supervise(spawn, is_done=None, log=None, every=60):
    """감시 스레드가 어떤 이유로든 끝났으면 다시 띄우는 감독 루프 (테스트용으로 분리).

    · is_done() 이 참이면(업데이트 적용 완료 → 곧 재기동) 다시 띄우지 않고 끝난다.
    · spawn() 은 새 스레드를 돌려준다.
    """
    cur = spawn()
    while True:
        try:
            time.sleep(float(every))
        except Exception:
            return
        try:
            if is_done and is_done():
                return
            if not cur.is_alive():
                if log:
                    try:
                        log("업데이트 감시가 멈춰 있어 다시 시작합니다")
                    except Exception:
                        pass
                cur = spawn()
        except Exception:
            return


def start_background(is_idle=None, log=None, on_updated=None, enabled_fn=None,
                     interval=INTERVAL, delay=START_DELAY, version_url=None, base=None,
                     before_apply=None, busy_poll=BUSY_POLL):
    """서버가 켜질 때 한 번 부르면, 이후 주기적으로 확인하는 스레드를 띄운다.

    v2.3.16 —
      · 켜진 뒤 delay(25초) 뒤 첫 확인, 그 다음부터는 interval(10분)마다 version.json 확인
      · 영상 제작 중(is_idle() == False)이면 네트워크를 건드리지 않고 busy_poll(20초)마다
        idle 인지만 다시 본다 → 제작이 끝나는 즉시 확인하고 새 버전이면 내려받아 적용·재기동
      · 어떤 오류가 나도 이 감시 스레드는 죽지 않는다 (한 번 실패해도 다음 주기에 또 본다)
    """
    def _log(msg):
        if log:
            try:
                log(msg)
            except Exception:
                pass

    def _loop():
        try:
            if delay:
                time.sleep(delay)
        except Exception:
            pass
        next_at = 0.0
        while True:
            if _LOOP.get("stopped"):
                return          # 업데이트 적용(재기동) 또는 시험이 감시를 내렸다
            try:
                wait = next_at - time.monotonic()
                if wait > 0:
                    time.sleep(min(wait, SLEEP_STEP))
                    continue
                if _BUSY["checking"]:
                    next_at = time.monotonic() + 60
                    continue
                enabled = True
                if enabled_fn:
                    try:
                        enabled = bool(enabled_fn())
                    except Exception:
                        enabled = True
                if not enabled:
                    next_at = time.monotonic() + max(0.05, float(interval))
                    continue
                idle = True
                if is_idle:
                    try:
                        idle = bool(is_idle())
                    except Exception as ex:
                        _log("작업 상태를 확인하지 못했습니다: %s" % str(ex)[:120])
                        idle = False
                if not idle:
                    # 영상 만드는 중 — 끝날 때까지 기다렸다가 idle 이 되면 바로 확인·적용
                    next_at = time.monotonic() + max(0.01, float(busy_poll))
                    continue
                _BUSY["checking"] = True
                out = {}
                try:
                    out = check_and_update(version_url=version_url, base=base, log=log,
                                           before_apply=before_apply)
                except Exception as ex:
                    _log("업데이트 확인 오류: %s" % str(ex)[:150])
                    out = {"status": "error"}
                finally:
                    _BUSY["checking"] = False
                if out.get("status") == "updated":
                    _log("업데이트 완료 — 프로그램을 다시 시작합니다")
                    _LOOP["stopped"] = True
                    if on_updated:
                        try:
                            on_updated(out)
                        except Exception:   # 재기동 요청이 실패해도 다음 기동 때 새 코드로 뜬다
                            pass
                    return
                next_at = time.monotonic() + max(0.05, float(interval))
            except Exception as ex:
                _log("업데이트 감시 오류: %s" % str(ex)[:150])
                next_at = time.monotonic() + max(0.05, float(interval))

    def _spawn():
        th = threading.Thread(target=_loop, name="hm-updater", daemon=True)
        th.start()
        return th

    t = _spawn()
    threading.Thread(
        target=_supervise,
        args=(_spawn, lambda: bool(_LOOP.get("stopped")), _log),
        kwargs={"every": 60},
        name="hm-updater-supervisor", daemon=True).start()
    return t


# ------------------------------------------------------------------ 재기동
def restart(main_script=None):
    """지금 프로세스를 새 코드로 다시 실행한다. 실패하면 False.

    v2.3.16 — 새 프로세스는 HM_RESTARTED=1 환경변수를 물려받아, 옛 소켓이 잠깐 남아 있어도
    같은 포트(브라우저 탭이 보고 있는 주소)를 잠깐 기다렸다 다시 잡는다.
    """
    main_script = main_script or os.path.join(BASE, "서버.py")
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    except Exception:
        pass
    try:
        os.environ["HM_RESTARTED"] = "1"
    except Exception:
        pass
    try:
        os.execv(sys.executable, [sys.executable, main_script] + list(sys.argv[1:]))
        return True
    except Exception:
        return False
