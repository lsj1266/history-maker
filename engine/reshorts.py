# -*- coding: utf-8 -*-
"""v2.3.48 — 기존 편의 쇼츠만 다시 굽고 단독 업로드 (원격 명령 kind: "reshorts_task").

성재님 2026-12-26 — "쇼츠만 빠르게 다시 만들어 교체·공개 (추천)"

흐름
  1. 로이는 `cmd` 브랜치 루트 `remote_cmd.json` 에 `kind: "reshorts_task"` 명령을 올린다.
       {"id": "...", "kind": "reshorts_task", "approved": true,
        "taskId": "auto261226-104835-684",           # 제작이력.json 의 batch id
        "publishMode": "youtube_unlisted",           # youtube_unlisted | youtube_schedule | public
        "upload": true,                              # 필수 · 명시적 true (안전 가드)
        "channelId": "algobomyeon",                  # 선택 · engine/channels.py 프로필 id
        "minVersion": "2.3.48"}
  2. 영상공장이 approved · minVersion · upload 가 모두 통과하면
     · 제작이력(제작이력.json + 채널별 제작이력_<id>.json)에서 taskId(또는 본편 videoId) 로 완성 편을 찾는다
     · 폴더의 기존 `본편.mp4` · `메타.json` · `검수보고.json` 만 읽는다 (본편 재렌더·재업로드 없음)
     · `검수보고.json` 의 `script`(장면별 대본) + `chapters`(장면 시작 시각) 로 장면 길이·대사를 되살려
       v2.3.47 의 쇼츠 경로 그대로 — `shorts.pick_window` → `shorts.pick_caption` →
       `shorts.make_health_frame` → `video.make_card_shorts` — 로 `쇼츠_예고편.mp4` 를 새로 굽는다
       (본편 위 80% 크롭 · 어절 경계 자막 · 완결 문장 대사 — v2.3.47 품질)
     · 기존 쇼츠는 `쇼츠_예고편_구버전.mp4` 로 백업하고 새 파일로 교체
     · 새 쇼츠만 단독 업로드 (`youtube_upload.upload_shorts`) — 지정 채널 OAuth 토큰 · 일부공개
     · 미리보기 프레임·콘택트시트·검수보고를 `sync/history_previews/<폴더>_reshorts/` 에 올린다

원칙
  · 본편(본편.mp4) 재렌더 · 재업로드 · 공개상태 변경은 절대 하지 않는다
  · `upload: true` 를 명시하지 않으면 올리지 않는다 (안전 가드)
  · 지정 채널의 토큰이 없으면 다른 채널 토큰으로 대신 올리지 않는다 (폴백 없음)
  · 같은 taskId 는 두 번 다시 굽지 않는다 (`force: true` 예외) — 원장 `.remote_reshorts.json`
  · 원본 제작이력 행의 본편 videoId · 쇼츠 shortsId 는 건드리지 않고 새 쇼츠 ID 만 따로 남긴다
"""
import os
import re
import shutil
import threading
import time

from . import auto as auto_mod
from . import channels as channels_mod
from . import health as health_mod
from . import pace as pace_mod
from . import remote_upload as ru
from . import share as share_mod
from . import shorts as shorts_mod
from . import shorts_hook as shorts_hook_mod
from . import story as story_mod
from . import util
from . import video as video_mod

KIND = "reshorts_task"
LEDGER_FILE = ".remote_reshorts.json"
SHORTS_NAME = "쇼츠_예고편.mp4"
SHORTS_BACKUP = "쇼츠_예고편_구버전.mp4"
SHORTS_TMP = "쇼츠_예고편_재굽기_tmp.mp4"
FRAME_NAME = "쇼츠_프레임.png"
END_CARD = "쇼츠_끝카드.png"
REPORT_JSON = "검수보고.json"
META_JSON = "메타.json"
LOCAL_REPORT = "쇼츠재굽기.json"
PREVIEW_SUBDIR = os.path.join("검수", "쇼츠재굽기_미리보기")
PREVIEW_TITLE_SUFFIX = " · 쇼츠 재굽기"
PREVIEW_KIND = "히스토리메이커 쇼츠 재굽기 보고"

_LOCK = threading.Lock()


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ 안전 검증
def validate(cmd):
    """reshorts_task 명령 → {ok, code, error, action, taskId, videoId, publishMode, publishAt}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — reshorts_task 명령이 아닙니다"}
    if cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 쇼츠 원격 재굽기도 upload:true 를 명시해야 실행합니다 (안전 가드)"}
    tid = ru.normalize_task_id(cmd.get("taskId"))
    vid = str(cmd.get("videoId") or cmd.get("video_id") or "").strip()[:40]
    if not tid and not vid:
        return {"ok": False, "code": "task_id_missing",
                "error": "task_id_missing — taskId(제작이력 batch id) 또는 videoId(본편 영상 ID)가 필요합니다"}
    if tid and not ru.task_id_ok(tid):
        return {"ok": False, "code": "task_id_invalid",
                "error": "task_id_invalid — taskId 에 쓸 수 없는 문자가 있습니다: %s" % tid[:40]}
    pm = str(cmd.get("publishMode") or "").strip().lower()
    action = ru.publish_action(pm)
    if not action:
        return {"ok": False, "code": "unsupported_publish_mode",
                "error": "unsupported_publish_mode — publishMode 는 youtube_unlisted · "
                         "youtube_schedule · public 중 하나여야 합니다 (받은 값: %s)" % (pm or "없음")}
    publish_at = str(cmd.get("publishAt") or "").strip()[:40]
    if action == "scheduled" and not publish_at:
        return {"ok": False, "code": "publish_at_missing",
                "error": "publish_at_missing — youtube_schedule 은 publishAt(예약 시각)이 필요합니다"}
    return {"ok": True, "code": "", "error": "", "action": action, "publishMode": pm,
            "taskId": tid, "videoId": vid, "publishAt": publish_at}


# ------------------------------------------------------------------ 원장 (.remote_reshorts.json)
def ledger_path(base=None):
    return os.path.join(base or util.BASE, LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    if not isinstance(d, dict):
        return {}
    rows = d.get("reshoots")
    return rows if isinstance(rows, dict) else {}


def record_reshoot(task_id, entry, path=None):
    """taskId → {shortsId, url, channelId, caption, …} 영구 기록."""
    tid = ru.normalize_task_id(task_id)
    if not tid:
        return {}
    p = path or ledger_path()
    with _LOCK:
        rows = load_ledger(p)
        e = dict(entry or {})
        e.setdefault("at", now_text())
        rows[tid] = e
        if len(rows) > 300:
            for k in sorted(rows, key=lambda x: str((rows.get(x) or {}).get("at") or ""))[:len(rows) - 300]:
                rows.pop(k, None)
        try:
            util.write_json(p, {"reshoots": rows, "updated": now_text()})
        except Exception:
            pass
        return rows


def find_reshoot_trace(task_id, path=None):
    hit = load_ledger(path).get(ru.normalize_task_id(task_id))
    if isinstance(hit, dict) and hit.get("shortsId"):
        return {"reshooted": True, "shortsId": str(hit.get("shortsId") or ""),
                "url": str(hit.get("url") or ""), "channelId": str(hit.get("channelId") or "")}
    return {"reshooted": False}


def mark_history_reshorts(history_path, task_id, info, now=None):
    """제작이력의 해당 batch 행에 새 쇼츠 ID 만 따로 적는다 (본편 videoId · 기존 shortsId 불변)."""
    tid = ru.normalize_task_id(task_id)
    rows = util.read_json(history_path, []) if history_path else []
    if not isinstance(rows, list) or not tid:
        return False
    changed = False
    for row in rows:
        if not isinstance(row, dict) or str(row.get("batch") or row.get("taskId") or "") != tid:
            continue
        row["reshortsId"] = str(info.get("shortsId") or "")
        row["reshortsUrl"] = str(info.get("url") or "")
        row["reshortsAt"] = str(now or now_text())
        row["reshortsPrivacy"] = str(info.get("privacy") or "")
        row["reshootsBy"] = "remote_reshorts"
        changed = True
    if changed:
        util.write_json(history_path, rows)
    return changed


# ------------------------------------------------------------------ 제작이력에서 작업 찾기
def find_task_by_video(video_id, base=None, settings=None, episode=None):
    """본편 videoId 로 완성 작업을 찾는다 → find_task 와 같은 모양."""
    vid = str(video_id or "").strip()
    matches = []
    for path in ru.history_paths(base, settings):
        rows = util.read_json(path, [])
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            if str(row.get("videoId") or "").strip() == vid and vid:
                matches.append({"entry": row, "historyPath": path,
                                "folder": str(row.get("folder") or "").strip()})
    if not matches:
        return {"found": False, "taskId": "", "code": "task_not_found",
                "error": "task_not_found — 본편 videoId %s 에 해당하는 완성 작업을 제작 이력에서 찾지 못했습니다"
                         % (vid or "(없음)")}
    matches.sort(key=lambda m: str((m.get("entry") or {}).get("created") or ""))
    pick = matches[-1]
    try:
        n = int(episode)
        if 1 <= n <= len(matches):
            pick = matches[n - 1]
    except Exception:
        pass
    ent = pick.get("entry") or {}
    tid = str(ent.get("batch") or ent.get("taskId") or "").strip() or ("vid_" + vid)
    out = {"found": True, "taskId": tid, "count": len(matches)}
    out.update(pick)
    return out


# ------------------------------------------------------------------ 검수보고 → 장면 계획 되살리기
def parse_script_scenes(script):
    """`대본.md`/검수보고 script → 장면별 대사 목록.

    형식: `[장면: 키워드 | 키워드]` 줄로 시작하고 그 아래에 장면 대사가 줄줄이 온다.
    `(노란 배지) …` · `(요약카드: …) …` 줄은 화면 보조 표시라 대사에서 뺀다.
    """
    blocks, cur = [], None
    for line in str(script or "").splitlines():
        st = line.strip()
        if st.startswith("[장면:"):
            cur = []
            blocks.append(cur)
            continue
        if cur is None:
            continue
        if not st:
            continue
        if st.startswith("(노란 배지)") or st.startswith("(요약카드:"):
            continue
        cur.append(st)
    out = []
    for b in blocks:
        out.append(re.sub(r"\s+", " ", " ".join(b)).strip())
    return out


REPORT_CANDIDATES = ("검수보고.json", os.path.join("검수", "패키지", "검수보고.json"),
                     os.path.join("검수", "reshorts", "검수보고.json"))


def _read_text(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except Exception:
        return ""


def _hhmmss_to_sec(text):
    parts = str(text or "").strip().split(":")
    if not parts or any(not p.strip().isdigit() for p in parts):
        return None
    try:
        nums = [int(p.strip()) for p in parts]
    except Exception:
        return None
    sec = 0
    for n in nums:
        sec = sec * 60 + n
    return float(sec)


def load_report(folder, report=None, meta=None):
    """작업 폴더의 검수보고 — 루트에 없으면 검수/패키지/검수보고.json 등에서 찾는다 (v2.3.49).

    v2.3.48 은 폴더 루트의 검수보고.json 만 봤는데, 실제 완성 폴더에는 검수 패키지 배달 때
    `폴더/검수/패키지/검수보고.json` 에만 저장돼 있어 3건이 artifacts_missing 으로 멈췄다.
    없으면 `대본.md`(script) · `메타.json`(chapters(time) · duration · title · mode)으로 보강한다.
    반환: (report dict, 찾은 경로 or "")
    """
    folder = str(folder or "")
    rep = dict(report) if isinstance(report, dict) else {}
    found = ""
    if not rep:
        for rel in REPORT_CANDIDATES:
            p = os.path.join(folder, rel)
            if os.path.isfile(p):
                d = util.read_json(p, {})
                if isinstance(d, dict) and d:
                    rep, found = dict(d), p
                    break
    if not rep and folder and os.path.isdir(folder):
        for root, dirs, files in os.walk(folder):
            depth = root[len(folder):].count(os.sep)
            if depth > 3:
                dirs[:] = []
                continue
            for fn in files:
                if fn == "검수보고.json" or (fn.startswith("검수보고") and fn.endswith(".json")):
                    p = os.path.join(root, fn)
                    d = util.read_json(p, {})
                    if isinstance(d, dict) and d.get("script"):
                        rep, found = dict(d), p
                        break
            if rep:
                break
    meta = meta if isinstance(meta, dict) else util.read_json(os.path.join(folder, META_JSON), {})
    if not isinstance(meta, dict):
        meta = {}
    if folder and not rep.get("script"):
        md = _read_text(os.path.join(folder, "대본.md"))
        if md.strip():
            rep["script"] = md
    if not rep.get("chapters"):
        out = []
        for c in (meta.get("chapters") or []):
            if not isinstance(c, dict):
                continue
            sec = _hhmmss_to_sec(c.get("time"))
            if sec is not None:
                out.append({"t": sec, "label": c.get("label") or ""})
        if out:
            rep["chapters"] = out
    if not rep.get("duration"):
        try:
            rep["duration"] = int(meta.get("duration") or 0)
        except Exception:
            rep["duration"] = 0
    if not rep.get("mode"):
        rep["mode"] = str(meta.get("mode") or "")
    if not rep.get("title"):
        rep["title"] = str(meta.get("title") or "")
    return rep, found


def _scene_offsets(chapters, n, total_v):
    """chapters → (장면 시작 시각 목록, 장면 수). 'scene' 인덱스가 있으면 그 자리에 배치하고 빈칸은 보간."""
    pts = []
    has_scene = False
    for i, c in enumerate(chapters or []):
        if not isinstance(c, dict):
            continue
        try:
            t = float(c.get("t"))
        except Exception:
            continue
        sc = c.get("scene")
        idx = None
        if sc is not None and str(sc).strip().lstrip("-").isdigit():
            idx = int(sc)
            has_scene = True
        pts.append((i if idx is None else idx, t))
    if not pts:
        return None
    if not has_scene:
        n_use = min(n, len(pts))
        t0 = pts[0][1]
        return [round(max(0.0, pts[i][1] - t0), 3) for i in range(n_use)], n_use
    off = [None] * n
    for idx, t in pts:
        if 0 <= idx < n and off[idx] is None:
            off[idx] = t
    known = [i for i, v in enumerate(off) if v is not None]
    if not known:
        return None
    t0 = off[known[0]]
    for i in range(known[0]):
        off[i] = t0
    i = 0
    while i < n:
        if off[i] is not None:
            i += 1
            continue
        j = i
        while j < n and off[j] is None:
            j += 1
        a = off[i - 1]
        steps = (j - i + 1)
        if j < n:
            b = off[j]
        else:
            b = max(total_v, a + 1.0 * (n - i))
        for m in range(i, j):
            off[m] = round(a + (b - a) * (m - (i - 1)) / float(steps), 3)
        i = j
    base = off[0]
    return [round(max(0.0, v - base), 3) for v in off], n


def build_scene_plan(report, total=None):
    """검수보고(script·chapters·duration) → (scene_plan, scenes, dur, error).

    scene_plan: [{"duration": 초, "text": 장면 대사}] — shorts.pick_window / pick_caption 이 쓰는 모양.
    chapters 의 t(초) 로 장면 길이를 되살린다 ('scene' 인덱스가 있으면 그 자리에 · 빈칸은 보간).
    """
    rep = report if isinstance(report, dict) else {}
    texts = parse_script_scenes(rep.get("script"))
    if len(texts) < 2:
        return None, None, 0.0, "reshoot_data_missing — 검수보고.json 의 script(대본)에서 장면 대사를 읽지 못했습니다"
    chapters = [c for c in (rep.get("chapters") or []) if isinstance(c, dict)]
    try:
        total_v = float(total or rep.get("duration") or 0.0)
    except Exception:
        total_v = 0.0
    res = _scene_offsets(chapters, len(texts), total_v)
    if not res or res[1] < 2:
        return None, None, 0.0, "reshoot_data_missing — 검수보고.json 에 chapters(장면 시작 시각)가 없습니다"
    off, n = res
    texts = texts[:n]
    if total_v <= off[-1] + 0.5:
        total_v = off[-1] + 1.0
    durs = []
    for i in range(n):
        d = (off[i + 1] - off[i]) if i < n - 1 else (total_v - off[i])
        durs.append(round(max(0.1, d), 3))
    scene_plan = [{"duration": d, "text": t} for d, t in zip(durs, texts)]
    scenes = [{"text": t} for t in texts]
    return scene_plan, scenes, round(total_v, 3), ""


# ------------------------------------------------------------------ 다시 굽기
def _backup_path(folder):
    p = os.path.join(folder, SHORTS_BACKUP)
    if os.path.exists(p):
        p = os.path.join(folder, "쇼츠_예고편_구버전_%s.mp4" % time.strftime("%H%M%S"))
    return p


def rebake(folder, report, meta, settings, channel_name="", log=None, ffmpeg=None,
           ffprobe=None, probe=None):
    """기존 본편.mp4 + 검수보고.json 으로 쇼츠_예고편.mp4 만 새로 굽는다 (v2.3.47 경로 그대로).

    반환: {ok, code, error, start, sec, caption, hookTitle, badge, backup, frame, duration, width, height}
    · 실패하면 기존 쇼츠 파일은 건드리지 않는다 (임시 파일에 굽고 성공했을 때만 교체).
    """
    log = log or (lambda *_: None)
    rep = report if isinstance(report, dict) else {}
    meta = meta if isinstance(meta, dict) else {}
    mode = story_mod.normalize_mode(rep.get("mode") or meta.get("mode") or
                                    (settings or {}).get("mode"))
    if not story_mod.is_health(mode):
        return {"ok": False, "code": "unsupported_mode",
                "error": "unsupported_mode — reshoots_task 는 지금 건강(알고보면·머니체크) 쇼츠만 다시 굽습니다 (mode: %s)"
                         % (mode or "?")}
    video_name = ru._pick_video(folder, rep)
    video_path = os.path.join(folder, video_name) if video_name else ""
    if not video_path or not os.path.isfile(video_path):
        return {"ok": False, "code": "artifacts_missing",
                "error": "artifacts_missing — 다시 구울 본편 MP4 가 없습니다 (%s)" % folder}
    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = util.find_ffmpeg(log)
    if probe is None:
        def probe(p):
            return util.probe_duration(p, ffprobe)
    total = 0.0
    try:
        total = float(probe(video_path) or 0.0)
    except Exception:
        total = 0.0
    scene_plan, scenes, dur, err = build_scene_plan(rep, total=total or rep.get("duration"))
    if err:
        return {"ok": False, "code": "reshoot_data_missing", "error": err}
    xf = float(health_mod.XFADE_CUT)
    sw = pace_mod.shorts_window(settings)
    start, sec = shorts_mod.pick_window(scene_plan, scenes, dur,
                                        target=sw["target"], card_sec=sw["cardSec"], xfade=xf)
    # v2.3.74 — 🎯 마지막 2.5초 본편 유입 엔딩 훅 (0원 · 길이 증가 0)
    hk_on = bool(shorts_hook_mod.enabled(settings))
    hk_sec = shorts_hook_mod.hook_sec(settings) if hk_on else 0.0
    hk_info = {"enabled": hk_on, "sec": hk_sec, "line": shorts_hook_mod.hook_line(settings),
               "ctaText": shorts_hook_mod.cta_text(settings)}
    if hk_on:
        try:
            _sec0 = float(sec)
            sec, _hk_cut = shorts_hook_mod.cliffhanger(scene_plan, scenes, start, sec, xfade=xf)
            hk_info["trim"] = _hk_cut
            if _hk_cut.get("trimmed"):
                log("쇼츠 엔딩 훅: 핵심 반전 직전에서 깔끔히 끊음 %.1f초 → %.1f초 (%s)"
                    % (_sec0, float(sec), "반전 앞" if _hk_cut.get("beforeReveal") else "문장 경계"))
        except Exception as ex:
            log("쇼츠 엔딩 훅 컷 조정을 건너뜁니다: %s" % str(ex)[:80])
    caption = shorts_mod.pick_caption(scene_plan, scenes, start, sec, xfade=xf)
    hook = str(meta.get("title") or rep.get("title") or "").strip()
    badge = health_mod.channel_badge(channel_name or health_mod.DEFAULT_CHANNEL_NAME)
    frame = shorts_mod.make_health_frame(os.path.join(folder, FRAME_NAME),
                                         title=hook, subtitle=caption, badge=badge)
    card = shorts_mod.make_card(os.path.join(folder, END_CARD), hook, line2="본편 전체 보기")
    tmp = os.path.join(folder, SHORTS_TMP)
    hk_body, hk_card = None, None
    if hk_on and hk_sec > 0.2:
        try:
            hk_body = shorts_hook_mod.build_sequence(
                os.path.join(folder, "쇼츠_훅"), "health", line=hk_info["line"],
                cta=hk_info["ctaText"], settings=settings)
            hk_card = shorts_hook_mod.build_sequence(
                os.path.join(folder, "쇼츠_훅_카드"), "card", line=hk_info["line"],
                cta=hk_info["ctaText"], settings=settings)
            hk_info["body"] = {"count": hk_body["count"], "fps": hk_body["fps"],
                               "hookBox": list(hk_body["hookBox"] or []),
                               "ctaBox": list(hk_body["ctaBox"] or [])}
        except Exception as ex:
            log("쇼츠 엔딩 훅 오버레이를 건너뜁니다: %s" % str(ex)[:80])
    try:
        video_mod.make_card_shorts(video_path, tmp, ffmpeg, start, sec,
                                   frame=frame, end_card=card,
                                   end_sec=shorts_mod.CARD_SEC if card else 0.0,
                                   hook_seq=hk_body, hook_sec=hk_sec if hk_body else 0.0,
                                   card_hook_seq=hk_card,
                                   card_hook_sec=hk_sec if hk_card else 0.0)
    except Exception as ex:
        try:
            if os.path.isfile(tmp):
                os.remove(tmp)
        except Exception:
            pass
        return {"ok": False, "code": "render_failed",
                "error": "render_failed — 쇼츠를 다시 굽지 못했습니다: %s" % str(ex)[:160]}
    vok, vinfo = video_mod.check_video(tmp, ffprobe)
    if not vok or int(vinfo.get("width") or 0) != 1080 or int(vinfo.get("height") or 0) != 1920:
        try:
            os.remove(tmp)
        except Exception:
            pass
        return {"ok": False, "code": "render_invalid",
                "error": "render_invalid — 새 쇼츠 파일이 1080×1920 영상이 아닙니다 (%s · %s×%s)"
                         % (vinfo.get("reason") or "?", vinfo.get("width"), vinfo.get("height"))}
    sp = os.path.join(folder, SHORTS_NAME)
    backup = ""
    try:
        if os.path.isfile(sp):
            backup = _backup_path(folder)
            os.replace(sp, backup)
        os.replace(tmp, sp)
    except Exception as ex:
        return {"ok": False, "code": "replace_failed",
                "error": "replace_failed — 새 쇼츠로 교체하지 못했습니다: %s" % str(ex)[:160]}
    total_sec = round(float(sec) + (shorts_mod.CARD_SEC if card else 0.0), 1)
    return {"ok": True, "code": "", "error": "", "start": float(start), "sec": total_sec,
            "bodySec": float(sec), "caption": caption, "hookTitle": hook, "badge": badge,
            "backup": os.path.basename(backup) if backup else "",
            "shorts": SHORTS_NAME, "shortsPath": sp,
            "duration": round(float(vinfo.get("duration") or total_sec), 3),
            "width": int(vinfo.get("width") or 0), "height": int(vinfo.get("height") or 0),
            "size": int(vinfo.get("size") or 0),
            "hook": hk_info,
            "frame": {"size": list(frame.get("size") or []),
                      "badge": frame.get("badgeText") or "", "titleText": frame.get("titleText") or "",
                      "titleLines": list(frame.get("titleLines") or []),
                      "subtitleLines": list(frame.get("subtitleLines") or []),
                      "titleSize": int(frame.get("titleSize") or 0),
                      "subtitleSize": int(frame.get("subtitleSize") or 0)},
            "scenes": len(scene_plan), "video": video_name}


# ------------------------------------------------------------------ 미리보기 패키지 (sync/history_previews)
def preview_report(folder, info, meta, rep, prof, upload_info, frames, sheet, created=None):
    """쇼츠 재굽기 미리보기 보고(dict) — 메인이 sync/history_previews 에서 바로 읽는다."""
    base = os.path.basename(str(folder or "").rstrip("\\/")) or "쇼츠"
    ent = rep or {}
    return {
        "kind": PREVIEW_KIND,
        "version": _version(),
        "id": "%s_reshorts" % base,
        "created": created or now_text(),
        "title": str((meta or {}).get("title") or info.get("hookTitle") or ""),
        "channelId": str((prof or {}).get("id") or ""),
        "channelName": str((prof or {}).get("name") or ""),
        "mode": "health",
        "folder": folder,
        "shorts": SHORTS_NAME,
        "shortsSec": info.get("sec", 0.0),
        "duration": int(round(float(info.get("duration") or info.get("sec") or 0))),
        "durationLabel": share_mod.ts_label(info.get("sec") or 0),
        "shortsUrl": str((upload_info or {}).get("url") or ""),
        "youtubeUrl": str(ent.get("youtubeUrl") or ""),
        "upload": {k: (upload_info or {}).get(k) for k in
                   ("status", "action", "videoId", "url", "privacy", "publishAt") if (upload_info or {}).get(k)},
        "reshoot": {
            "taskId": str(info.get("taskId") or ""),
            "start": info.get("start", 0.0),
            "startLabel": share_mod.ts_label(info.get("start") or 0),
            "bodySec": info.get("bodySec", 0.0),
            "cardSec": round(float(info.get("sec") or 0) - float(info.get("bodySec") or 0), 1),
            "hookTitle": info.get("hookTitle") or "",
            "caption": info.get("caption") or "",
            "badge": info.get("badge") or "",
            "frame": info.get("frame") or {},
            "backup": info.get("backup") or "",
            "oldShortsUrl": str(ent.get("shortsUrl") or ""),
            "oldShortsId": str(ent.get("shortsId") or ""),
            "video": info.get("video") or "본편.mp4",
            "width": info.get("width"), "height": info.get("height"),
            "scenes": info.get("scenes"),
            "version": _version(),
        },
        "frames": list(frames or []),
        "sheet": sheet or "",
        "warnings": [],
        "logTail": [str(x)[:300] for x in (info.get("logs") or [])[-40:]],
    }


def preview_markdown(prep, title_note=""):
    r = prep or {}
    rs = r.get("reshoot") or {}
    up = r.get("upload") or {}
    L = ["# 🔁 %s — 쇼츠만 다시 구움 (v%s)" % (r.get("title") or "제목 없음", r.get("version") or ""), ""]
    if title_note:
        L += [title_note, ""]
    L.append("- 만든 때: %s · 채널: %s (%s)" % (r.get("created", ""), r.get("channelName") or "-",
                                             r.get("channelId") or "-"))
    L.append("- 새 쇼츠: **%s** · **%s초** · 상태 **%s** · 시작 %s부터" % (
        r.get("shortsUrl") or "(업로드 없음)", r.get("shortsSec", 0),
        up.get("privacy") or up.get("action") or "-", rs.get("startLabel") or "0:00"))
    L.append("- 후킹 제목(쇼츠 상단): %s" % (rs.get("hookTitle") or ""))
    L.append("- 자막(하단 핵심 대사): %s" % (rs.get("caption") or ""))
    L.append("- 배지: %s · 자막 %d줄 · 제목 %d줄" % (rs.get("badge") or "", len((rs.get("frame") or {}).get("subtitleLines") or []),
                                             len((rs.get("frame") or {}).get("titleLines") or [])))
    L.append("- 백업: %s · 이전 쇼츠: %s" % (rs.get("backup") or "-", rs.get("oldShortsUrl") or "-"))
    L.append("- 본편(그대로): %s" % (r.get("youtubeUrl") or "-"))
    fr = r.get("frames") or []
    if fr:
        L += ["", "## 미리보기 프레임 (%d장)" % len(fr),
              ", ".join("%s=%s" % (f.get("file", ""), f.get("label", "")) for f in fr)]
    if r.get("sheet"):
        L += ["", "콘택트시트: %s" % r["sheet"]]
    L += ["", "_파일: %s · %s · frames/ · %s_" % (REPORT_JSON, "검수보고.md", r.get("sheet") or "")]
    return "\n".join(L) + "\n"


def _version():
    try:
        from . import version as version_mod
        return str(getattr(version_mod, "VERSION", "") or "")
    except Exception:
        return ""


def build_preview(folder, info, meta, rep, prof, upload_info, settings, log=None,
                  ffmpeg=None, ffprobe=None):
    """새 쇼츠 → 미리보기 프레임·콘택트시트·검수보고 패키지 + cmd 브랜치 push.

    반환: {ok, folder(원격 경로), commit, frames, sheet, reportUrl, error}
    """
    log = log or (lambda *_: None)
    out = {"ok": False, "folder": "", "commit": "", "frames": [], "sheet": "", "reportUrl": "", "error": ""}
    shorts_path = info.get("shortsPath") or os.path.join(folder, SHORTS_NAME)
    work = os.path.join(folder, PREVIEW_SUBDIR)
    try:
        if os.path.isdir(work):
            shutil.rmtree(work, ignore_errors=True)
    except Exception:
        pass
    try:
        got = share_mod.extract_frames(shorts_path, work, dur=float(info.get("sec") or 0) or None,
                                       ffmpeg=ffmpeg, log=log)
    except Exception as ex:
        got = {"ok": False, "frames": [], "sheet": "", "error": str(ex)[:120]}
    frames = got.get("frames") or []
    sheet = got.get("sheet") or ""
    prep = preview_report(folder, info, meta, rep, prof, upload_info, frames, sheet)
    try:
        util.write_json(os.path.join(folder, LOCAL_REPORT), dict(prep, frames=[f.get("file") for f in frames]))
    except Exception:
        pass
    files = {}
    files[REPORT_JSON] = _json_bytes(prep)
    files["검수보고.md"] = preview_markdown(prep).encode("utf-8")
    text = "■ 새 쇼츠 제목\n%s\n\n■ 새 쇼츠 설명\n%s\n\n■ 새 쇼츠 주소\n%s\n" % (
        info.get("uploadTitle") or "", info.get("uploadDescription") or "", upload_info.get("url") or "")
    files["쇼츠_제목설명.txt"] = text.encode("utf-8")
    for f in frames:
        p = os.path.join(work, f.get("file") or "")
        if os.path.isfile(p):
            try:
                with open(p, "rb") as fh:
                    files["frames/" + f["file"]] = fh.read()
            except Exception:
                pass
    if sheet:
        p = os.path.join(work, sheet)
        if os.path.isfile(p):
            try:
                with open(p, "rb") as fh:
                    files[sheet] = fh.read()
            except Exception:
                pass
    gh, folder_remote = share_mod.gh_files(prep, files)
    out["folder"] = folder_remote
    out["frames"] = [f.get("file") for f in frames]
    out["sheet"] = sheet
    out["reportUrl"] = share_mod.raw_url(folder_remote, REPORT_JSON)
    cfg = share_mod.github_cfg(settings if isinstance(settings, dict) else util.load_settings(), force=True)
    if not cfg.get("enabled"):
        out["error"] = "깃허브 토큰이 없어 미리보기를 올리지 못했습니다"
        return out
    try:
        res = share_mod.push_github(gh, cfg,
                                    message="쇼츠 재굽기 검수: %s (%s)" % (
                                        str(prep.get("title") or "")[:40], upload_info.get("url") or ""),
                                    log=log) or {}
    except Exception as ex:
        res = {"ok": False, "error": str(ex)[:160]}
    out["commit"] = str(res.get("commit") or "")
    out["ok"] = bool(res.get("ok"))
    out["error"] = "" if out["ok"] else str(res.get("error") or "미리보기를 올리지 못했습니다")[:160]
    return out


def _json_bytes(obj):
    import json
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


# ------------------------------------------------------------------ 실행
def _fail(code, message, task_id=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": task_id,
            "topics": []}


def run(cmd, settings=None, base=None, ledger_path_=None,
        status_fn=None, token_fn=None, token_reader=None, upload_fn=None,
        on_progress=None, log=None, ffmpeg=None, ffprobe=None,
        publish_preview=True, extra_logs=None):
    """reshorts_task 명령 1건 → {ok, code, error, message, shortsId, url, batchId, topics}.

    upload_fn(shorts_path, title, description, tags, privacy, publish_at, token, log)
      → {videoId, url, privacy, publishAt}  (서버가 youtube_upload.upload_shorts 를 주입)
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    log = log or (lambda *_: None)
    logs = list(extra_logs or [])

    def _log(msg):
        s = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
        logs.append(s)
        try:
            log(str(msg))
        except Exception:
            pass

    def _prog(msg):
        try:
            if on_progress:
                on_progress(str(msg))
        except Exception:
            pass
        _log(str(msg))

    v = validate(cmd)
    if not v.get("ok"):
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 reshorts_task 명령입니다")

    action = v["action"]
    publish_at = v["publishAt"]
    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or util.BASE

    # 1) 로컬 완성 작업 찾기 (taskId 우선 · 없으면 본편 videoId)
    if v["taskId"]:
        task = ru.find_task(v["taskId"], base=base, settings=s, episode=cmd.get("episode"))
    else:
        task = find_task_by_video(v["videoId"], base=base, settings=s, episode=cmd.get("episode"))
    if not task.get("found"):
        return _fail(task.get("code") or "task_not_found", task.get("error"))
    task_id = str(task.get("taskId") or v["taskId"] or "").strip()
    if task_id and not ru.task_id_ok(task_id):
        return _fail("task_id_invalid", "task_id_invalid — 제작이력의 taskId 에 쓸 수 없는 문자가 있습니다: %s"
                     % task_id[:40], task_id)

    # 2) 산출물 검증 — 기존 본편.mp4 · 메타.json · 검수보고.json (썸네일은 필요 없음)
    art = ru.collect_artifacts(task, require_thumbnail=False)
    if not art.get("ok"):
        return _fail(art.get("code") or "artifacts_missing", art.get("error"), task_id)
    result = dict(art["result"])
    entry = task.get("entry") or {}
    folder = task.get("folder") or ""
    meta = art.get("meta") or {}
    # v2.3.49 — 검수보고는 폴더 루트가 아니라 `검수/패키지/검수보고.json` 에만 있는 경우가 많다
    report, report_path = load_report(folder, art.get("report") or {}, meta)
    if report_path:
        _log("검수보고: %s" % report_path)
    if not report.get("script") and not report.get("chapters"):
        return _fail("artifacts_missing",
                     "artifacts_missing — 작업 폴더에 검수보고.json(또는 검수/패키지/검수보고.json · 대본.md)이 "
                     "없어 장면 시각·대본을 읽지 못했습니다 (%s)" % folder, task_id)
    mode = story_mod.normalize_mode(result.get("mode") or report.get("mode") or s.get("mode"))
    if not story_mod.is_health(mode):
        return _fail("unsupported_mode",
                     "unsupported_mode — reshoots_task 는 지금 건강(알고보면·머니체크) 쇼츠만 다시 굽습니다 (mode: %s)"
                     % (mode or "?"), task_id)
    # 다시 굽기에 필요한 대본·장면 시각이 검수보고에 있는지 먼저 본다 (없으면 임의 재제작 금지 · 보고만)
    _, _, _, data_err = build_scene_plan(report, total=report.get("duration"))
    if data_err:
        return _fail("reshoot_data_missing", data_err, task_id)

    # 3) 중복 재굽기 차단 (force: true 예외)
    force = cmd.get("force") is True
    lp = ledger_path_ or ledger_path(base)
    trace = find_reshoot_trace(task_id, lp)
    if trace.get("reshooted") and not force:
        url = trace.get("url") or ("https://youtu.be/%s" % trace["shortsId"] if trace.get("shortsId") else "")
        msg = ("already_reshooted — 이미 쇼츠를 다시 구운 작업입니다 (shortsId %s%s). force:true 이면 다시 굽습니다."
               % (trace.get("shortsId") or "?", (" · " + url) if url else ""))
        return {"ok": True, "skipped": True, "code": "already_reshooted", "message": msg,
                "shortsId": trace.get("shortsId") or "", "url": url, "batchId": task_id,
                "topics": [url or msg]}

    # 4) 채널 프로필 — 명령의 channelId 우선, 없으면 제작 당시 채널, 그래도 없으면 활성 채널
    profiles = channels_mod.normalize(s)
    ref = str(cmd.get("channelId") or "").strip()
    prof = None
    if ref:
        prof = channels_mod.resolve(s, ref, profiles=profiles)
        if not prof:
            return _fail("channel_not_found",
                         "channel_not_found — channelId '%s' 에 해당하는 채널 프로필이 없습니다" % ref[:40],
                         task_id)
    else:
        ent_ch = str(entry.get("channelId") or "").strip()
        if ent_ch:
            prof = channels_mod.resolve(s, ent_ch, profiles=profiles)
        if not prof:
            prof = channels_mod.resolve(s, "", profiles=profiles)
    if not prof:
        return _fail("channel_not_found", "channel_not_found — 채널 프로필을 찾지 못했습니다", task_id)
    ch_name = str(prof.get("name") or prof["id"])
    ch_arg = "" if prof.get("inherit_mode_tokens") else str(prof["id"])
    token_file = channels_mod.token_file_name(prof, mode, story_mod.MODE_TOKEN.get(mode, "")) or ""

    # 5) OAuth — 지정 채널 토큰이 없으면 다른 채널로 대신 올리지 않는다
    try:
        st = (status_fn(mode, ch_arg) if status_fn else {}) or {}
    except Exception as ex:
        st = {"connected": False, "state": "error", "reason": str(ex)[:120]}
    if not st.get("connected"):
        state = str(st.get("state") or "")
        if state == "expired" or (st.get("tokenPresent") and st.get("needsReconnect")):
            reason = str(st.get("reason") or "유튜브 연결이 만료되었습니다")[:100]
            return _fail("oauth_expired",
                         "oauth_expired — '%s' 유튜브 연결이 만료되었습니다: %s" % (ch_name, reason), task_id)
        return _fail("oauth_missing",
                     "oauth_missing — '%s' 유튜브 OAuth 토큰이 없습니다 (%s). 설정 ④에서 이 채널을 "
                     "연결한 뒤 다시 명령해 주세요." % (ch_name, token_file or "토큰 파일 없음"), task_id)
    try:
        tok_info = (token_reader(mode, ch_arg) if token_reader else {}) or {}
    except Exception:
        tok_info = {}
    tok_ch = tok_info.get("channel") if isinstance(tok_info, dict) else None
    want_id = str(prof.get("youtube_channel_id") or "").strip()
    got_id = str((tok_ch or {}).get("id") or "").strip() if isinstance(tok_ch, dict) else ""
    if want_id and got_id and want_id != got_id:
        return _fail("oauth_channel_mismatch",
                     "oauth_channel_mismatch — '%s' 토큰이 다른 채널(%s)에 연결돼 있습니다. 설정 ④에서 다시 "
                     "연결해 주세요." % (ch_name, str((tok_ch or {}).get("title") or got_id)[:40]), task_id)
    try:
        token = token_fn(mode, ch_arg) if token_fn else ""
    except Exception as ex:
        return _fail("oauth_token_failed",
                     "oauth_token_failed — '%s' 유튜브 토큰을 갱신하지 못했습니다: %s"
                     % (ch_name, str(ex)[:110]), task_id)
    if not token:
        return _fail("oauth_token_failed",
                     "oauth_token_failed — '%s' 유튜브 액세스 토큰을 받지 못했습니다. 설정 ④에서 다시 "
                     "연결해 주세요." % ch_name, task_id)

    # 6) 다시 굽기 — 기존 본편.mp4 · 검수보고.json 그대로, 쇼츠만 교체
    _prog("'%s' 쇼츠 다시 굽는 중: %s" % (ch_name, str(result.get("title") or task_id)[:40]))
    info = rebake(folder, report, meta, s, channel_name=ch_name, log=_log,
                  ffmpeg=ffmpeg, ffprobe=ffprobe)
    if not info.get("ok"):
        return _fail(info.get("code") or "render_failed", info.get("error"), task_id)
    info["taskId"] = task_id
    _log("쇼츠 다시 구움: %.1f초 · 본편 %s부터 · 대사: %s" % (
        info.get("sec") or 0, share_mod.ts_label(info.get("start") or 0), info.get("caption") or ""))

    # 7) 업로드 문구 — 기존 쇼츠 업로드와 같은 규칙 (제목 + " #Shorts" · 본편 링크 설명 · 태그)
    result["shorts"] = SHORTS_NAME
    result["shortsStart"] = info.get("start", 0.0)
    result["shortsSec"] = info.get("sec", 0.0)
    result["shortsCaption"] = info.get("caption", "")
    result["channelId"] = prof["id"]
    result["channelName"] = ch_name
    payload = auto_mod.upload_payload(result, mode=mode)
    main_url = str(report.get("youtubeUrl") or "").strip()
    if not main_url and str(entry.get("videoId") or "").strip():
        main_url = "https://youtu.be/%s" % str(entry.get("videoId")).strip()
    up_title = str(payload.get("shorts_title") or "")[:100]
    up_desc = auto_mod.shorts_description(payload, main_url, payload.get("title") or "")
    up_tags = list(payload.get("tags") or [])
    info["uploadTitle"] = up_title
    info["uploadDescription"] = up_desc

    privacy = "private" if action in ("scheduled", "golden") else (
        "public" if action == "public" else "unlisted")
    at = publish_at if action in ("scheduled", "golden") else None
    if upload_fn is None:
        return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", task_id)
    _prog("새 쇼츠 업로드 시작: %s" % up_title[:40])
    try:
        up = upload_fn(info.get("shortsPath") or os.path.join(folder, SHORTS_NAME),
                       up_title, up_desc, up_tags, privacy, at, token, _log) or {}
    except Exception as ex:
        return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], task_id)
    short_id = str(up.get("videoId") or "")
    if not short_id:
        why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
        return _fail("upload_failed", "upload_failed — 쇼츠 업로드가 완료되지 않았습니다 (%s)" % why, task_id)
    short_url = str(up.get("url") or ("https://youtu.be/%s" % short_id))
    up_info = {"status": "done", "action": action, "videoId": short_id, "url": short_url,
               "privacy": str(up.get("privacy") or privacy),
               "publishAt": str(up.get("publishAt") or at or "")}
    at_text = now_text()

    # 8) 기록 — 원장 · 제작이력(새 쇼츠 ID 만 따로) · 채널 업로드 이력
    rec = {"taskId": task_id, "shortsId": short_id, "url": short_url, "channelId": prof["id"],
           "channelName": ch_name, "publishMode": v["publishMode"], "action": action,
           "privacy": up_info["privacy"], "publishAt": up_info["publishAt"],
           "title": up_title, "caption": info.get("caption") or "",
           "start": info.get("start", 0.0), "sec": info.get("sec", 0.0),
           "hookTitle": info.get("hookTitle") or "", "badge": info.get("badge") or "",
           "backup": info.get("backup") or "", "oldShortsId": str(entry.get("shortsId") or ""),
           "at": at_text}
    try:
        record_reshoot(task_id, rec, lp)
    except Exception as ex:
        _log("쇼츠 재굽기 원장 기록 실패: %s" % str(ex)[:120])
    try:
        mark_history_reshorts(task.get("historyPath") or "", task_id,
                              dict(rec, shortsId=short_id, url=short_url), now=at_text)
    except Exception as ex:
        _log("제작이력 기록 실패: %s" % str(ex)[:120])
    try:
        channels_mod.add_upload_history(s, prof["id"], {
            "title": up_title, "videoId": "",
            "shortsId": short_id, "action": action, "publishAt": up_info["publishAt"]})
    except Exception as ex:
        _log("채널 업로드 이력 기록 실패: %s" % str(ex)[:120])

    # 9) 미리보기 패키지 → sync/history_previews/<폴더>_reshorts/
    info["logs"] = list(logs)
    preview = {"ok": False, "folder": "", "commit": "", "reportUrl": "", "error": ""}
    if publish_preview:
        _prog("미리보기 프레임·보고 정리 중…")
        try:
            preview = build_preview(folder, info, meta, report, prof, up_info, s, log=_log,
                                    ffmpeg=ffmpeg, ffprobe=ffprobe)
        except Exception as ex:
            preview = {"ok": False, "folder": "", "commit": "", "reportUrl": "",
                       "error": str(ex)[:160]}
        if not preview.get("ok"):
            _log("미리보기 패키지 올리기 실패(업로드는 성공): %s" % (preview.get("error") or ""))

    bits = ["쇼츠 재굽기 완료", short_url, up_info["privacy"]]
    if preview.get("folder"):
        bits.append(preview["folder"])
    msg = " · ".join(bits)
    return {"ok": True, "code": "reshooted", "shortsId": short_id, "videoId": "",
            "url": short_url, "shortsUrl": short_url, "message": msg, "batchId": task_id,
            "topics": [short_url], "detail": dict(rec, preview=preview),
            "caption": info.get("caption") or "", "sec": info.get("sec") or 0,
            "preview": preview}
