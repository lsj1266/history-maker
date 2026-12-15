# -*- coding: utf-8 -*-
"""v2.3.9 — 불량 옛 영상 정리 (0원 · 되돌릴 수 있게 '옮긴다').

성재님 2026-12-15 — "다지우고 다시" (v2.3.7 백제 편: 썸네일 얼굴 뭉개짐 + 현대 원룸·일본 기모노·유럽 성)

무엇을 하나
  · `영상/` 폴더에서 **미리보기·샘플·테스트**로 만든 편과, **본편.mp4 가 0바이트인 깨진 편**을 찾는다.
  · 기본은 **미리보기(dry-run)** — 무엇이 대상인지 목록만 보여 주고 아무것도 지우지 않는다.
  · apply=True 일 때만 `영상/_정리백업/<시각>/` 로 **옮긴다**. 지우지 않으므로 언제든 되돌릴 수 있다.

쓰는 곳
  · 원격 명령(remote_cmd.json) `kind: "clean_previews"` — confirm: true 일 때만 실제로 옮긴다.
  · 로컬: 서버의 `/api/cleanup/previews` (미리보기) · `?apply=1` (실행)

원칙
  · 성재님이 만든 정상 영상은 건드리지 않는다 — 이름에 미리보기 표시가 있거나 0바이트로 깨진 것만.
  · 특정 편(예: 백제 편)을 지우려면 names 로 그 이름을 넘긴다(추측으로 지우지 않는다).
"""
import os
import shutil
import time

from . import util

PREVIEW_HINTS = ("미리보기", "preview", "샘플", "테스트", "test", "임시", "draft")
BACKUP_DIR = "_정리백업"
BROKEN_SIZE = 1024          # 본편.mp4 가 이보다 작으면 깨진 파일로 본다


def output_root(root=None):
    return os.path.abspath(root or util.OUTPUT_ROOT)


def _episode_dirs(root):
    """영상/<모드>/<편> 폴더들 → [(절대경로, 상대경로)]"""
    out = []
    if not os.path.isdir(root):
        return out
    for mode in sorted(os.listdir(root)):
        mdir = os.path.join(root, mode)
        if not os.path.isdir(mdir) or mode == BACKUP_DIR:
            continue
        for name in sorted(os.listdir(mdir)):
            full = os.path.join(mdir, name)
            if os.path.isdir(full):
                out.append((full, os.path.relpath(full, root).replace(os.sep, "/")))
    return out


def _dir_size(path):
    total = 0
    for dp, _dn, fns in os.walk(path):
        for fn in fns:
            try:
                total += os.path.getsize(os.path.join(dp, fn))
            except Exception:
                pass
    return total


def preview_candidates(root=None, names=None, include_broken=True):
    """정리 후보 목록 → [{path, rel, reason, mb, mtime}]. 아무것도 지우지 않는다."""
    root = output_root(root)
    # 이름 비교는 띄어쓰기·밑줄을 같게 본다("백제의 마지막" == "백제의_마지막_밤")
    wants = [str(x).strip().lower().replace("_", " ") for x in (names or []) if str(x or "").strip()]
    out = []
    for full, rel in _episode_dirs(root):
        low = rel.lower()
        low_norm = low.replace("_", " ")
        reason = ""
        if wants:
            if not any(w in low_norm for w in wants):
                continue
            reason = "이름으로 지정"
        elif any(h in low for h in PREVIEW_HINTS):
            reason = "미리보기·샘플·테스트"
        elif include_broken:
            main = os.path.join(full, "본편.mp4")
            if os.path.isfile(main):
                try:
                    if os.path.getsize(main) < BROKEN_SIZE:
                        reason = "본편.mp4 가 깨짐"
                except Exception:
                    reason = "본편.mp4 를 읽지 못함"
        if not reason:
            continue
        try:
            mtime = time.strftime("%Y-%m-%d %H:%M", time.localtime(os.path.getmtime(full)))
        except Exception:
            mtime = ""
        out.append({"path": full, "rel": rel, "reason": reason,
                    "mb": round(_dir_size(full) / 1048576.0, 1), "mtime": mtime})
    return out


def backup_dir(root=None, stamp=None):
    root = output_root(root)
    stamp = stamp or time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(root, BACKUP_DIR, stamp)


def clear_failed_previews(root=None, apply=False, names=None, log=print, include_broken=True):
    """불량·미리보기 편 정리. 기본은 미리보기만, apply=True 면 백업 폴더로 옮긴다.

    반환: {'ok', 'applied', 'found':[...], 'moved':[...], 'backup': 경로, 'message': 한 줄}
    """
    root = output_root(root)
    log = log or (lambda *_: None)
    found = preview_candidates(root, names=names, include_broken=include_broken)
    if not found:
        msg = "정리할 미리보기·불량 편이 없습니다"
        log(msg)
        return {"ok": True, "applied": False, "found": [], "moved": [], "backup": "",
                "message": msg}
    lines = ["%s (%s · %.1fMB)" % (f["rel"], f["reason"], f["mb"]) for f in found[:8]]
    if not apply:
        msg = "정리 후보 %d편 — 미리보기만 했습니다 (옮기지 않음): %s" % (len(found), " · ".join(lines))
        log(msg)
        return {"ok": True, "applied": False, "found": found, "moved": [], "backup": "",
                "message": msg}
    dest_root = backup_dir(root)
    moved = []
    for f in found:
        try:
            dest = os.path.join(dest_root, f["rel"].replace("/", os.sep))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest):
                dest = dest + "_" + time.strftime("%H%M%S")
            shutil.move(f["path"], dest)
            moved.append(f["rel"])
        except Exception as ex:
            log("정리하지 못했습니다 — %s: %s" % (f["rel"], str(ex)[:80]))
    msg = "미리보기·불량 %d편을 %s 로 옮겼습니다 (지우지 않아 되돌릴 수 있습니다)" % (
        len(moved), os.path.relpath(dest_root, root).replace(os.sep, "/"))
    log(msg)
    return {"ok": True, "applied": True, "found": found, "moved": moved,
            "backup": dest_root, "message": msg}


def restore(backup, root=None, log=print):
    """백업 폴더를 원래 자리로 되돌린다."""
    root = output_root(root)
    backup = os.path.abspath(backup or "")
    base = os.path.join(root, BACKUP_DIR)
    if not backup.startswith(base) or not os.path.isdir(backup):
        return {"ok": False, "message": "이 백업 폴더는 되돌릴 수 없습니다: %s" % backup}
    moved = 0
    for dp, _dn, fns in os.walk(backup):
        if not fns:
            continue
        rel = os.path.relpath(dp, backup)
        dest = os.path.join(root, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        try:
            shutil.move(dp, dest)
            moved += 1
        except Exception as ex:
            if log:
                log("되돌리지 못했습니다 — %s: %s" % (rel, str(ex)[:80]))
    return {"ok": True, "restored": moved, "message": "%d개 폴더를 되돌렸습니다" % moved}
