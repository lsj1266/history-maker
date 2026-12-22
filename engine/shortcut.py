# -*- coding: utf-8 -*-
"""바탕화면 바로가기 (v2.2.1) — 표준 라이브러리만 사용.

Windows에서 프로그램을 켜면 바탕화면에 `히스토리메이커.lnk`가 없을 때 한 번만 조용히 만든다.
  · 대상: `C:\\히스토리메이커\\히스토리메이커_실행.bat`이 있으면 그 파일(로이창고와 같은 방식),
          없으면 프로그램이 실제로 돌고 있는 폴더의 `히스토리메이커_실행.bat`
  · 바탕화면: `%USERPROFILE%\\Desktop` + OneDrive 바탕화면 폴더(있으면 그 폴더에도)
  · 이미 바로가기가 있으면 아무것도 하지 않는다.
  · PowerShell `WScript.Shell`의 `CreateShortcut`을 조용히(창 없이) 실행한다.
  · 어떤 실패도 서버 기동을 막지 않는다 — 예외를 밖으로 던지지 않고 결과만 돌려준다.
  · Windows가 아니면(리눅스·테스트) 안전하게 no-op.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading

from engine import icon as icon_mod
from engine import util

BASE = util.BASE
LNK_NAME = "히스토리메이커.lnk"
BAT_NAME = "히스토리메이커_실행.bat"
HOME_FOLDER = "히스토리메이커"
DESCRIPTION = "알고보면 스튜디오 — AI 건강·다큐 스튜디오"
TIMEOUT = 25
CREATE_NO_WINDOW = 0x08000000


# ---------------------------------------------------------------- 경로
def _is_win_path(p):
    """윈도우식 경로인가 (테스트가 리눅스에서 윈도우 경로를 넣을 때도 맞게 다룬다)."""
    p = str(p)
    return os.name == "nt" or ("\\" in p and "/" not in p)


def _join(d, name):
    d = str(d)
    if _is_win_path(d):
        return d.rstrip("\\/") + "\\" + name
    return os.path.join(d, name)


def _dirname(p):
    p = str(p)
    if _is_win_path(p):
        head = p.rsplit("\\", 1)[0] if "\\" in p else ""
        return head or "."
    return os.path.dirname(p) or "."


def preferred_home(env=None):
    """C:\\히스토리메이커 (SystemDrive가 D:면 D:\\히스토리메이커)."""
    env = os.environ if env is None else env
    drive = str(env.get("SystemDrive") or "C:").strip().rstrip("\\/").rstrip(":")
    if not drive:
        drive = "C:"
    return drive + ":\\" + HOME_FOLDER


def bat_candidates(env=None, base=None):
    """바로가기가 가리킬 실행 파일 후보 — 먼저 C:\\히스토리메이커, 다음 현재 폴더."""
    env = os.environ if env is None else env
    base = base or BASE
    return [
        _join(preferred_home(env), BAT_NAME),
        _join(base, BAT_NAME),
    ]


def resolve_bat(env=None, base=None, home_dir=None):
    """실제로 존재하는 실행 파일을 고른다. 없으면 현재 폴더의 bat을 그대로 쓴다."""
    if home_dir:
        cands = [_join(home_dir, BAT_NAME), _join(base or BASE, BAT_NAME)]
    else:
        cands = bat_candidates(env=env, base=base)
    for p in cands:
        try:
            if os.path.isfile(p):
                return p
        except Exception:
            continue
    return cands[-1]


def desktop_dirs(env=None):
    """지금 실제로 있는 바탕화면 폴더 — 한국어 Windows의 `바탕 화면`도 포함한다.

    USERPROFILE 폴더 먼저, OneDrive 폴더들 다음(중복 제거).
    실제 Windows에서는 ensure_shortcut이 [Environment]::GetFolderPath('Desktop') 결과를
    맨 앞에 넣어 리다이렉트된 진짜 바탕화면을 놓치지 않는다.
    """
    env = os.environ if env is None else env
    cands = []
    up = env.get("USERPROFILE")
    if up:
        cands += [os.path.join(up, "Desktop"), os.path.join(up, "바탕 화면")]
    for key in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        root = env.get(key)
        if root:
            cands += [os.path.join(root, "Desktop"), os.path.join(root, "바탕 화면")]
    out, seen = [], set()
    for p in cands:
        try:
            if not os.path.isdir(p):
                continue
            key = os.path.normcase(os.path.abspath(p))
        except Exception:
            continue
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


def query_windows_desktop(timeout=10):
    """PowerShell [Environment]::GetFolderPath('Desktop') — 리다이렉트된 실제 바탕화면."""
    try:
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = CREATE_NO_WINDOW
        p = subprocess.run(
            [_powershell(), "-NoProfile", "-NonInteractive", "-Command",
             "[Environment]::GetFolderPath('Desktop')"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, **kw)
        if p.returncode != 0:
            return ""
        for line in reversed((p.stdout or "").splitlines()):
            line = line.strip()
            if line and os.path.isdir(line):
                return line
    except Exception:
        pass
    return ""


def lnk_paths(env=None):
    return [os.path.join(d, LNK_NAME) for d in desktop_dirs(env=env)]


def missing_lnks(env=None):
    return [p for p in lnk_paths(env=env) if not os.path.isfile(p)]


def existing_lnks(env=None):
    return [p for p in lnk_paths(env=env) if os.path.isfile(p)]


# ---------------------------------------------------------------- PowerShell
def _q(path):
    """PowerShell 작은따옴표 문자열로 안전하게 감싼다."""
    return "'" + str(path).replace("'", "''") + "'"


def build_ps1(lnk, bat, workdir=None, icon=None):
    """바로가기 하나를 만드는 PowerShell 스크립트.

    Windows 11은 `.bat`을 직접 가리키는 바로가기의 작업표시줄 고정을 막는다.
    그래서 TargetPath는 `cmd.exe`, 실행할 bat은 Arguments(`/c "..."`)로 넘긴다.
    """
    if workdir is None:
        workdir = _dirname(bat)
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$ws = New-Object -ComObject WScript.Shell",
        "$sc = $ws.CreateShortcut(%s)" % _q(lnk),
        "$sc.TargetPath = \"$env:SystemRoot\\System32\\cmd.exe\"",
        "$sc.Arguments = %s" % _q('/c "%s"' % str(bat)),
        "$sc.WorkingDirectory = %s" % _q(workdir),
        "$sc.Description = %s" % _q(DESCRIPTION),
    ]
    if icon:
        lines.append("$sc.IconLocation = %s" % _q(str(icon) + ",0"))
    lines += [
        "$sc.Save()",
        "if (Test-Path -LiteralPath %s) { exit 0 }" % _q(lnk),
        "exit 1",
    ]
    return "\r\n".join(lines) + "\r\n"


def _powershell():
    for name in ("powershell", "pwsh"):
        p = shutil.which(name)
        if p:
            return p
    return "powershell.exe"


def _run_powershell(script, timeout=TIMEOUT):
    """스크립트를 UTF-8(BOM) 파일로 저장해 창 없이 실행한다 (한글 경로 안전)."""
    fd, path = tempfile.mkstemp(suffix=".ps1", prefix="hm_shortcut_")
    try:
        with os.fdopen(fd, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write(script)
        kw = {}
        if os.name == "nt":
            kw["creationflags"] = CREATE_NO_WINDOW
        p = subprocess.run(
            [_powershell(), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", path],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, **kw)
        return p.returncode, ((p.stdout or "") + (p.stderr or ""))[-600:]
    except Exception as ex:
        return 1, str(ex)[:300]
    finally:
        try:
            os.remove(path)
        except Exception:
            pass


# ---------------------------------------------------------------- 설정 플래그
def _settings_path(settings_path=None):
    return settings_path or util.SETTINGS_PATH


def _flag(settings_path=None):
    try:
        return bool(util.read_json(_settings_path(settings_path), {}).get("shortcutCreated"))
    except Exception:
        return False


def _mark_created(settings_path=None):
    """설정에 shortcutCreated=true만 더한다 (다른 설정은 그대로)."""
    path = _settings_path(settings_path)
    try:
        data = util.read_json(path, {}) or {}
        if not isinstance(data, dict):
            data = {}
        if data.get("shortcutCreated") is True:
            return True
        data["shortcutCreated"] = True
        util.write_json(path, data)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 실행
def _icon_flag(settings_path=None):
    try:
        return str(util.read_json(_settings_path(settings_path), {}).get("shortcutIconVersion") or "")
    except Exception:
        return ""


def _mark_icon_version(version, settings_path=None):
    path = _settings_path(settings_path)
    try:
        data = util.read_json(path, {}) or {}
        if not isinstance(data, dict):
            data = {}
        if str(data.get("shortcutIconVersion") or "") == str(version):
            return True
        data["shortcutIconVersion"] = str(version)
        util.write_json(path, data)
        return True
    except Exception:
        return False


def ensure_shortcut(env=None, platform=None, settings_path=None, base=None,
                    home_dir=None, runner=None, log=None, force=False,
                    desktop_probe=None):
    """바탕화면 바로가기를 만들거나 색깔 아이콘으로 갱신한다. 예외를 던지지 않는다.

    status: skipped(비Windows·설정 플래그·바탕화면 없음) / already(이미 최신)
            / created / updated(아이콘 갱신) / partial / failed
    """
    env = dict(os.environ if env is None else env)
    platform = sys.platform if platform is None else platform
    runner = runner or _run_powershell
    res = {"status": "skipped", "reason": "", "bat": "", "icon": "",
           "created": [], "updated": [], "failed": []}
    if platform != "win32":
        res["reason"] = "not-windows"
        return res

    icon = icon_mod.ensure_icon()
    res["icon"] = icon or ""
    need_icon = bool(icon) and _icon_flag(settings_path) != icon_mod.ICON_VERSION
    if _flag(settings_path) and not force and not need_icon:
        res["reason"] = "already-marked"
        return res

    dirs = desktop_dirs(env=env)
    probe = desktop_probe
    if probe is None and os.name == "nt":
        probe = query_windows_desktop
    if probe:
        try:
            real = str(probe() or "").strip()
        except Exception:
            real = ""
        if real and os.path.isdir(real):
            key = os.path.normcase(os.path.abspath(real))
            dirs = [d for d in dirs if os.path.normcase(os.path.abspath(d)) != key]
            dirs.insert(0, real)
    if not dirs:
        res["reason"] = "no-desktop"
        return res

    bat = resolve_bat(env=env, base=base, home_dir=home_dir)
    res["bat"] = bat
    existing = [os.path.join(d, LNK_NAME) for d in dirs
                if os.path.isfile(os.path.join(d, LNK_NAME))]
    if existing and not force and not need_icon:
        _mark_created(settings_path)
        res["status"] = "already"
        return res
    refreshing = bool(existing) and not force
    targets = existing if refreshing else [os.path.join(d, LNK_NAME) for d in dirs]

    for lnk in targets:
        try:
            code, out = runner(build_ps1(lnk, bat, _dirname(bat),
                                         icon=icon or None), TIMEOUT)
        except Exception as ex:
            code, out = 1, str(ex)[:300]
        if code == 0:
            res["created"].append(lnk)
            if refreshing:
                res["updated"].append(lnk)
        else:
            res["failed"].append(lnk)
            if log:
                try:
                    log("바로가기를 만들지 못했습니다: %s (%s)"
                        % (lnk, str(out).replace("\n", " ")[:160]))
                except Exception:
                    pass

    if res["created"] and not res["failed"]:
        res["status"] = "updated" if refreshing else "created"
        _mark_created(settings_path)
        if icon:
            _mark_icon_version(icon_mod.ICON_VERSION, settings_path)
        if log:
            try:
                log(("바로가기 아이콘을 색깔 아이콘으로 바꿨습니다: " if refreshing
                     else "바탕화면 바로가기를 만들었습니다: ") + res["created"][0])
            except Exception:
                pass
    elif res["created"]:
        res["status"] = "partial"
    else:
        res["status"] = "failed"
    return res


def ensure_shortcut_async(delay=3.0, log=None, **kw):
    """서버 기동을 막지 않도록 잠시 뒤 백그라운드에서 실행한다."""
    def _run():
        try:
            ensure_shortcut(log=log, **kw)
        except Exception:
            pass

    try:
        t = threading.Timer(float(delay), _run)
        t.daemon = True
        t.start()
        return t
    except Exception:
        _run()
        return None
