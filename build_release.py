# -*- coding: utf-8 -*-
"""배포용 ZIP 만들기 — 사용자 설치 파일과 자동 업데이트 파일이 같은 내용이 되도록 한 곳에서 만든다.

    python build_release.py                       → ../downloads/히스토리메이커_설치.zip
    python build_release.py out.zip               → 지정 경로
    python build_release.py out.zip --no-prefix   → 최상위 폴더 없이

ZIP에는 프로그램 파일만 들어간다. 설정·영상·토큰·캐시·깃 정보는 절대 넣지 않는다.
"""
import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
TOP = "히스토리메이커"
BAT_NAME = "히스토리메이커_실행.bat"
ICON_NAME = "히스토리메이커.ico"

SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode", ".venv", "venv",
             "영상", "output", ".tts_cache", "cache", "tools", "logs", "_e2e_tmp",
             ".yt_story", "내목소리"}          # v2.3.31 — 내 녹음 음성은 이 PC 전용(배포 ZIP 금지)
SKIP_FILES = {"설정.json", "client_secrets.json", "youtube_token.json", "제작이력.json",
              "version.json", ".update_state.json", ".update_pending", ".update_failed",
              ".remote_seen.json", ".remote_state.json", ".share_done.json", ".history_topics",
              ".auto_state.json", ".remote_uploads.json", ".remote_reshorts.json", ".remote_reassemble.json", "used_media.json", "used_media_ledger.json", ".DS_Store", "Thumbs.db"}
# v2.3.40 — 모드별 유튜브 토큰(youtube_token_history/story/health/essay….json)과 client_secrets 변형도 배포 ZIP에 넣지 않는다
SKIP_PREFIXES = ("youtube_token", "client_secrets", ".auto_state_", "제작이력_",
                 ".topic_queue_", ".comment_reply_state", "주간성적표_")  # v2.3.41 채널별 상태·이력 · v2.3.57 큐·댓글 답글 상태
SKIP_EXT = (".pyc", ".pyo", ".log", ".tmp")


def wanted(rel, name):
    if name in SKIP_FILES or name.startswith(".upd_") or name.startswith(SKIP_PREFIXES):
        return False
    # v2.3.69 — 배포 ZIP 파일 자체(history-maker-*.zip)는 다음 ZIP에 넣지 않는다(자기 자신을 포함하는 사고 방지)
    if name.startswith("history-maker-") and name.endswith(".zip"):
        return False
    if name.endswith(SKIP_EXT):
        return False
    parts = rel.split("/")
    return not any(p in SKIP_DIRS for p in parts[:-1])


def check_ascii_bat(path=None, fix=True):
    """실행 bat은 100% 순수 ASCII + CRLF 여야 cmd 창에서 한글이 깨지지 않는다.

    · UTF-8 BOM은 제거하고, 줄바꿈은 모두 CRLF로 맞춘다 (원본 파일 자체를 고침).
    · ASCII가 아닌 바이트가 있으면 배포를 중단한다 (조용히 깨진 파일을 내보내지 않음).
    · ZIP에는 이 파일을 변환 없이 바이트 그대로 넣는다.
    """
    path = path or os.path.join(ROOT, BAT_NAME)
    with open(path, "rb") as f:
        raw = f.read()
    changed = False
    if raw[:3] == b"\xef\xbb\xbf":
        raw = raw[3:]
        changed = True
    bad = [i for i, b in enumerate(raw) if b > 127]
    if bad:
        raise RuntimeError("%s 에 ASCII가 아닌 바이트 %d개가 있습니다(위치 %s). "
                           "bat은 순수 ASCII로 유지해야 합니다." % (BAT_NAME, len(bad), bad[:5]))
    norm = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n").replace(b"\n", b"\r\n")
    if norm != raw:
        raw = norm
        changed = True
    if changed:
        if not fix:
            raise RuntimeError("%s 의 줄바꿈이 CRLF가 아닙니다." % BAT_NAME)
        with open(path, "wb") as f:
            f.write(raw)
    lone_lf = raw.replace(b"\r\n", b"").count(b"\n")
    return {"path": path, "bytes": len(raw), "changed": changed, "ascii": True,
            "crlf": raw.count(b"\r\n"), "lone_lf": lone_lf,
            "ends_crlf": raw.endswith(b"\r\n")}


def collect():
    out = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            rel = os.path.relpath(full, ROOT).replace(os.sep, "/")
            if wanted(rel, fn):
                out.append((full, rel))
    return out


def build(dest, prefix=TOP + "/"):
    info = check_ascii_bat()
    print("BAT  :", BAT_NAME, "= 순수 ASCII · CRLF",
          "(%d bytes, %d줄%s)" % (info["bytes"], info["crlf"],
                                 ", 줄바꿈 교정" if info["changed"] else ""))
    # 색깔 아이콘 — 없거나 낡았으면 만들어 ZIP에 넣는다
    try:
        sys.path.insert(0, ROOT)
        from engine import icon as icon_mod
        icon = icon_mod.ensure_icon()
        print("ICON :", ICON_NAME, "(%s bytes)" % os.path.getsize(icon))
    except Exception as ex:
        icon = ""
        print("ICON : 만들지 못했습니다 —", str(ex)[:120])
    files = collect()
    if not any(rel == BAT_NAME for _full, rel in files):
        raise RuntimeError("%s 가 배포 ZIP 목록에 없습니다." % BAT_NAME)
    if icon and not any(rel == ICON_NAME for _full, rel in files):
        raise RuntimeError("%s 가 배포 ZIP 목록에 없습니다." % ICON_NAME)
    os.makedirs(os.path.dirname(os.path.abspath(dest)) or ".", exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in files:
            z.write(full, prefix + rel)
    # ZIP 안의 실행 bat이 원본과 바이트까지 같은지 확인한다 (변환 없이 그대로 들어갔는가)
    with open(os.path.join(ROOT, BAT_NAME), "rb") as f:
        src_bat = f.read()
    with zipfile.ZipFile(dest) as z:
        zip_bat = z.read(prefix + BAT_NAME)
    if zip_bat != src_bat:
        raise RuntimeError("ZIP 안의 %s 가 원본과 다릅니다." % BAT_NAME)
    print("확인 : ZIP 안 bat == 원본 (%d bytes, sha256 %s)"
          % (len(zip_bat), hashlib.sha256(zip_bat).hexdigest()[:16]))
    h = hashlib.sha256()
    with open(dest, "rb") as f:
        while True:
            b = f.read(262144)
            if not b:
                break
            h.update(b)
    size = os.path.getsize(dest)
    print("ZIP  :", dest)
    print("파일 :", len(files), "개")
    print("크기 :", size, "bytes (%.1f KB)" % (size / 1024.0))
    print("sha256:", h.hexdigest())
    return {"path": dest, "files": len(files), "size": size, "sha256": h.hexdigest()}


if __name__ == "__main__":
    dest = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "..", "downloads", "히스토리메이커_설치.zip")
    pre = "" if "--no-prefix" in sys.argv else TOP + "/"
    build(dest, pre)
