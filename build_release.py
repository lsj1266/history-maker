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

SKIP_DIRS = {"__pycache__", ".git", ".idea", ".vscode", ".venv", "venv",
             "영상", "output", ".tts_cache", "cache", "tools", "logs", "_e2e_tmp"}
SKIP_FILES = {"설정.json", "client_secrets.json", "youtube_token.json", "제작이력.json",
              "version.json", ".update_state.json", ".update_pending", ".update_failed",
              ".remote_seen.json", ".remote_state.json",
              ".DS_Store", "Thumbs.db"}
SKIP_EXT = (".pyc", ".pyo", ".log", ".tmp")


def wanted(rel, name):
    if name in SKIP_FILES or name.startswith(".upd_"):
        return False
    if name.endswith(SKIP_EXT):
        return False
    parts = rel.split("/")
    return not any(p in SKIP_DIRS for p in parts[:-1])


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
    files = collect()
    os.makedirs(os.path.dirname(os.path.abspath(dest)) or ".", exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for full, rel in files:
            z.write(full, prefix + rel)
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
