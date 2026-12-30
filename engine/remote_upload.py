# -*- coding: utf-8 -*-
"""v2.3.42 — 완성된 로컬 작업(taskId)을 원격 명령으로 YouTube 에 올린다 (upload_task).

성재님 2026-12-25 — `"자동화로 올려"` · `"알아서"` → `"진행"`

흐름
  1. 로이는 `cmd` 브랜치 루트 `remote_cmd.json` 에 `kind: "upload_task"` 명령을 올린다.
       {"id": "...", "kind": "upload_task", "approved": true,
        "taskId": "auto261225-100034-289",          # 제작이력.json 의 batch id
        "publishMode": "youtube_unlisted",          # youtube_unlisted | youtube_schedule | public
        "upload": true,                             # 필수 · 명시적 true (안전 가드)
        "channelId": "algobomyeon",                 # 선택 · engine/channels.py 프로필 id
        "minVersion": "2.3.42"}
  2. 영상공장이 15초마다 확인하다가 approved · minVersion · upload 가 모두 통과하면
     · 모든 채널의 제작이력 파일에서 `batch == taskId` 인 완성 편을 찾는다
     · 그 폴더의 산출물(본편 MP4 · 메타.json · 썸네일)이 실제로 있는지 확인한다
     · 같은 taskId 를 이미 올린 흔적(원장 `.remote_uploads.json` · 이력 videoId · 검수보고 upload)이
       있으면 `force: true` 가 아닌 한 건너뛴다 (already_uploaded)
     · 지정한 채널(channelId)의 YouTube OAuth 토큰이 없으면 다른 채널로 올리지 않고
       `oauth_missing` / `oauth_expired` / `oauth_channel_mismatch` 로 멈춘다
  3. 통과하면 기존 업로더(`auto.upload_episode` → `youtube_upload.upload_video`)로 본편(+쇼츠)을
     올리고 원장 · 채널 업로드 이력 · 제작이력(videoId)에 결과를 남긴다.

원칙
  · `upload: true` 를 명시하지 않으면 절대 올리지 않는다 (안전 가드)
  · channelId 의 토큰이 없으면 절대 다른 채널 토큰으로 대신 올리지 않는다 (폴백 없음)
  · 같은 taskId 는 두 번 올리지 않는다 (`force: true` 예외)
  · 실패는 예외로 터뜨리지 않고 `{ok: False, code, error}` 로 돌려준다 —
    서버가 lastResult/lastMessage 를 history_state.json 에 그대로 남긴다.
"""
import json
import os
import re
import threading
import time

from . import channels as channels_mod
from . import util

LEDGER_FILE = ".remote_uploads.json"
UPLOAD_KIND = "upload_task"
META_JSON = "메타.json"
REPORT_JSON = "검수보고.json"
VIDEO_CANDIDATES = ("본편.mp4",)
SHORTS_CANDIDATES = ("쇼츠_예고편.mp4",)
THUMB_CANDIDATES = ("썸네일.png", "썸네일.jpg", "thumbnail.png", "thumbnail.jpg")
TASK_ID_MAX = 80
# publishMode 원문 → auto.ACTIONS 의 action
PUBLISH_ACTIONS = {
    "youtube_unlisted": "unlisted", "unlisted": "unlisted",
    "youtube_schedule": "scheduled", "scheduled": "scheduled",
    "public": "public", "youtube_public": "public",
}
PUBLISH_MODES = tuple(PUBLISH_ACTIONS.keys())

_LOCK = threading.Lock()


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def normalize_task_id(value):
    return str(value or "").strip()[:TASK_ID_MAX]


def task_id_ok(value):
    """taskId 는 영문·숫자·-·_ 만 (경로/명령 주입 방지)."""
    s = normalize_task_id(value)
    return bool(s) and re.match(r"^[A-Za-z0-9_.-]+$", s) is not None


def publish_action(mode):
    """publishMode 원문 → upload_episode 의 action. 모르는 값은 ''."""
    return PUBLISH_ACTIONS.get(str(mode or "").strip().lower(), "")


# ------------------------------------------------------------------ 안전 검증
def validate(cmd):
    """upload_task 명령 → {ok, code, error, action, taskId, publishAt}.

    · upload: true 가 아니면 절대 올리지 않는다 (upload_not_allowed)
    · publishMode 는 youtube_unlisted · youtube_schedule · public 중 하나
    · youtube_schedule 은 publishAt 필수
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != UPLOAD_KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — upload_task 명령이 아닙니다"}
    if cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 원격 업로드는 upload:true 를 명시해야 실행합니다 (안전 가드)"}
    tid = normalize_task_id(cmd.get("taskId"))
    if not tid:
        return {"ok": False, "code": "task_id_missing",
                "error": "task_id_missing — taskId 가 비어 있습니다"}
    if not task_id_ok(tid):
        return {"ok": False, "code": "task_id_invalid",
                "error": "task_id_invalid — taskId 에 쓸 수 없는 문자가 있습니다: %s" % tid[:40]}
    pm = str(cmd.get("publishMode") or "").strip().lower()
    action = publish_action(pm)
    if not action:
        return {"ok": False, "code": "unsupported_publish_mode",
                "error": "unsupported_publish_mode — publishMode 는 youtube_unlisted · "
                         "youtube_schedule · public 중 하나여야 합니다 (받은 값: %s)" % (pm or "없음")}
    publish_at = str(cmd.get("publishAt") or "").strip()[:40]
    if action == "scheduled" and not publish_at:
        return {"ok": False, "code": "publish_at_missing",
                "error": "publish_at_missing — youtube_schedule 은 publishAt(예약 시각)이 필요합니다"}
    return {"ok": True, "code": "", "error": "", "action": action, "publishMode": pm,
            "taskId": tid, "publishAt": publish_at}


# ------------------------------------------------------------------ 업로드 원장 (.remote_uploads.json)
def ledger_path(base=None):
    return os.path.join(base or util.BASE, LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    if not isinstance(d, dict):
        return {}
    ups = d.get("uploads")
    return ups if isinstance(ups, dict) else {}


def record_upload(task_id, entry, path=None):
    """taskId → {videoId, shortsId, url, channelId, ...} 영구 기록."""
    tid = normalize_task_id(task_id)
    if not tid:
        return {}
    p = path or ledger_path()
    with _LOCK:
        ups = load_ledger(p)
        e = dict(entry or {})
        e.setdefault("at", now_text())
        ups[tid] = e
        if len(ups) > 300:
            for k in sorted(ups, key=lambda x: str((ups.get(x) or {}).get("at") or ""))[:len(ups) - 300]:
                ups.pop(k, None)
        try:
            util.write_json(p, {"uploads": ups, "updated": now_text()})
        except Exception:
            pass
        return ups


# ------------------------------------------------------------------ 제작 이력에서 작업 찾기
def history_paths(base=None, settings=None):
    """모든 채널의 제작이력 파일 경로 (기본 제작이력.json + 채널별 제작이력_<id>.json)."""
    base = base or util.BASE
    s = settings if isinstance(settings, dict) else {}
    names = ["제작이력.json"]
    try:
        for prof in channels_mod.normalize(s):
            fn = channels_mod.history_file_name(prof, "제작이력.json") or "제작이력.json"
            names.append(fn)
    except Exception:
        pass
    out, seen = [], set()
    for n in names:
        path = os.path.join(base, n)
        key = os.path.normcase(os.path.abspath(path))
        if key in seen:
            continue
        seen.add(key)
        out.append(path)
    return out


def find_task(task_id, base=None, settings=None, episode=None):
    """taskId(batch id) 로 완성 작업을 찾는다 → {found, entry, historyPath, folder, count}."""
    tid = normalize_task_id(task_id)
    matches = []
    for path in history_paths(base, settings):
        rows = util.read_json(path, [])
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            if str(row.get("batch") or "") == tid or str(row.get("taskId") or "") == tid:
                matches.append({"entry": row, "historyPath": path,
                                "folder": str(row.get("folder") or "").strip()})
    if not matches:
        return {"found": False, "taskId": tid, "code": "task_not_found",
                "error": "task_not_found — taskId %s 에 해당하는 완성 작업을 제작 이력에서 찾지 못했습니다"
                         % (tid or "(없음)")}
    matches.sort(key=lambda m: str((m.get("entry") or {}).get("created") or ""))
    pick = matches[-1]
    try:
        n = int(episode)
        if 1 <= n <= len(matches):
            pick = matches[n - 1]
    except Exception:
        pass
    out = {"found": True, "taskId": tid, "count": len(matches)}
    out.update(pick)
    return out


# ------------------------------------------------------------------ 산출물 검증
def _size(path):
    try:
        return os.path.getsize(path) if os.path.isfile(path) else 0
    except Exception:
        return 0


def _pick_video(folder, report=None):
    name = str((report or {}).get("video") or "").strip()
    if name and _size(os.path.join(folder, name)) > 0:
        return name
    for n in VIDEO_CANDIDATES:
        if _size(os.path.join(folder, n)) > 0:
            return n
    best, size = "", 0
    try:
        for n in os.listdir(folder):
            low = n.lower()
            if not low.endswith(".mp4") or "쇼츠" in n or "shorts" in low:
                continue
            sz = _size(os.path.join(folder, n))
            if sz > size:
                best, size = n, sz
    except Exception:
        pass
    return best


def _pick_shorts(folder, report=None):
    name = str((report or {}).get("shorts") or "").strip()
    if name and _size(os.path.join(folder, name)) > 0:
        return name
    for n in SHORTS_CANDIDATES:
        if _size(os.path.join(folder, n)) > 0:
            return n
    return ""


def _pick_thumb(folder, report=None):
    name = str((report or {}).get("thumbnail") or "").strip()
    if name and _size(os.path.join(folder, name)) > 0:
        return name
    for n in THUMB_CANDIDATES:
        if _size(os.path.join(folder, n)) > 0:
            return n
    return ""


def collect_artifacts(task, require_thumbnail=True):
    """찾은 작업의 폴더에서 완성 산출물을 검증하고 upload_episode 용 result 를 만든다."""
    task = task or {}
    entry = task.get("entry") or {}
    folder = str(task.get("folder") or "").strip()
    if not folder:
        return {"ok": False, "code": "artifacts_missing", "missing": ["작업 폴더"],
                "error": "artifacts_missing — 제작 이력에 작업 폴더가 없습니다"}
    if not os.path.isdir(folder):
        return {"ok": False, "code": "artifacts_missing", "missing": ["작업 폴더"],
                "folder": folder,
                "error": "artifacts_missing — 작업 폴더가 없습니다: %s" % folder}
    report = util.read_json(os.path.join(folder, REPORT_JSON), {})
    if not isinstance(report, dict):
        report = {}
    meta = util.read_json(os.path.join(folder, META_JSON), {})
    if not isinstance(meta, dict):
        meta = {}

    video = _pick_video(folder, report)
    shorts = _pick_shorts(folder, report)
    thumb = _pick_thumb(folder, report)
    title = str(meta.get("title") or entry.get("title") or report.get("title") or "").strip()
    description = str(meta.get("description") or "").strip()

    missing = []
    if not video:
        missing.append("본편 MP4")
    if not title:
        missing.append("메타.json(제목)")
    if not description:
        missing.append("메타.json(설명)")
    if require_thumbnail and not thumb:
        missing.append("썸네일")
    if missing:
        return {"ok": False, "code": "artifacts_missing", "missing": missing,
                "folder": folder, "meta": meta, "report": report,
                "error": "artifacts_missing — 완성 산출물이 없습니다: %s (%s)"
                         % (", ".join(missing), folder)}

    titles = [str(x).strip() for x in (meta.get("titles") or []) if str(x or "").strip()]
    if not titles:
        titles = [title]
    result = {
        "title": title,
        "titles": titles,
        "mode": str(meta.get("mode") or report.get("mode") or entry.get("mode") or "").strip(),
        "preset": str(meta.get("preset") or ""),
        "description": description,
        "hashtags": list(meta.get("hashtags") or []),
        "tags": list(meta.get("tags") or []),
        "pinned_comment": str(meta.get("pinned_comment") or ""),
        "pinnedComment": str(meta.get("pinned_comment") or ""),
        "video": video,
        "shorts": shorts,
        "thumbnail": thumb,
        "folder": folder,
        "duration": int(meta.get("duration") or entry.get("duration") or 0),
        "channelId": str(entry.get("channelId") or ""),
        "channelName": "",
        "axis": str(entry.get("axis") or ""),
        "aiNotice": str(meta.get("aiNotice") or ""),
        "ctrTitles": list(meta.get("ctrTitles") or []),
    }
    return {"ok": True, "code": "", "error": "", "missing": [], "result": result,
            "folder": folder, "meta": meta, "report": report,
            "files": {"video": video, "shorts": shorts, "thumbnail": thumb}}


# ------------------------------------------------------------------ 중복 업로드 차단
def find_upload_trace(task_id, folder=None, base=None, settings=None, ledger_path_=None):
    """이미 올라간 흔적 → {uploaded, videoId, shortsId, url, source}."""
    tid = normalize_task_id(task_id)
    led = load_ledger(ledger_path_ or ledger_path(base))
    hit = led.get(tid)
    if isinstance(hit, dict) and (hit.get("videoId") or hit.get("shortsId")):
        return {"uploaded": True, "source": "ledger",
                "videoId": str(hit.get("videoId") or ""),
                "shortsId": str(hit.get("shortsId") or ""),
                "url": str(hit.get("url") or ""),
                "channelId": str(hit.get("channelId") or "")}
    for path in history_paths(base, settings):
        rows = util.read_json(path, [])
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            if str(row.get("batch") or row.get("taskId") or "") != tid:
                continue
            vid = str(row.get("videoId") or "").strip()
            sid = str(row.get("shortsId") or "").strip()
            if vid or sid:
                return {"uploaded": True, "source": "history", "videoId": vid, "shortsId": sid,
                        "url": ("https://youtu.be/%s" % vid) if vid else "",
                        "channelId": str(row.get("channelId") or "")}
    if folder and os.path.isdir(folder):
        rep = util.read_json(os.path.join(folder, REPORT_JSON), {})
        up = (rep or {}).get("upload") if isinstance(rep, dict) else None
        if isinstance(up, dict) and str(up.get("status") or "") == "done" and up.get("videoId"):
            sh = up.get("shorts") or {}
            return {"uploaded": True, "source": "report",
                    "videoId": str(up.get("videoId") or ""),
                    "shortsId": str((sh.get("videoId") if isinstance(sh, dict) else "") or ""),
                    "url": str(up.get("url") or ""), "channelId": ""}
    return {"uploaded": False}


def mark_history_uploaded(history_path, task_id, info, now=None):
    """제작이력의 해당 batch 행에 videoId·업로드 결과를 채워 넣는다 (행 추가 없음)."""
    tid = normalize_task_id(task_id)
    rows = util.read_json(history_path, [])
    if not isinstance(rows, list) or not tid:
        return False
    changed = False
    for row in rows:
        if not isinstance(row, dict) or str(row.get("batch") or "") != tid:
            continue
        row["videoId"] = str(info.get("videoId") or row.get("videoId") or "")
        row["shortsId"] = str(info.get("shortsId") or row.get("shortsId") or "")
        row["action"] = str(info.get("action") or row.get("action") or "")
        row["privacy"] = str(info.get("privacy") or row.get("privacy") or "")
        row["publishAt"] = str(info.get("publishAt") or row.get("publishAt") or "")
        row["uploadedAt"] = str((now or now_text()))
        row["uploadedBy"] = "remote_upload"
        changed = True
    if changed:
        util.write_json(history_path, rows)
    return changed


# ------------------------------------------------------------------ 실행
def _fail(code, message, task_id=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": task_id,
            "topics": []}


def run(cmd, settings=None, base=None, ledger_path_=None,
        status_fn=None, token_fn=None, token_reader=None, upload_fn=None,
        on_progress=None, log=None, require_thumbnail=True):
    """upload_task 명령 1건 실행 → {ok, code, error, message, videoId, url, shortsId, batchId, topics}.

    status_fn(mode, ch_arg) · token_fn(mode, ch_arg) · token_reader(mode, ch_arg) ·
    upload_fn(result, action, publish_at, log, token, mode, comment) 는 서버가 주입한다 (시험용).
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    log = log or (lambda *_: None)

    def _prog(msg):
        try:
            if on_progress:
                on_progress(str(msg))
        except Exception:
            pass
        try:
            log(str(msg))
        except Exception:
            pass

    v = validate(cmd)
    if not v.get("ok"):
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 upload_task 명령입니다")

    task_id = v["taskId"]
    action = v["action"]
    publish_at = v["publishAt"]
    s = settings if isinstance(settings, dict) else util.load_settings() or {}
    base = base or util.BASE

    # 1) 로컬 완성 작업 찾기
    task = find_task(task_id, base=base, settings=s, episode=cmd.get("episode"))
    if not task.get("found"):
        return _fail(task.get("code") or "task_not_found", task.get("error"), task_id)

    # 2) 산출물 검증 (없으면 올리지 않는다)
    art = collect_artifacts(task, require_thumbnail=require_thumbnail)
    if not art.get("ok"):
        return _fail(art.get("code") or "artifacts_missing", art.get("error"), task_id)
    result = dict(art["result"])
    entry = task.get("entry") or {}
    folder = task.get("folder") or ""

    # 3) 중복 업로드 차단 (force: true 예외)
    force = cmd.get("force") is True
    dupe = find_upload_trace(task_id, folder=folder, base=base, settings=s,
                             ledger_path_=ledger_path_)
    if dupe.get("uploaded") and not force:
        url = dupe.get("url") or (("https://youtu.be/%s" % dupe["videoId"]) if dupe.get("videoId") else "")
        msg = ("already_uploaded — 이미 업로드된 작업입니다 (videoId %s%s). force:true 이면 다시 올립니다."
               % (dupe.get("videoId") or "?", (" · " + url) if url else ""))
        return {"ok": True, "skipped": True, "code": "already_uploaded", "message": msg,
                "videoId": dupe.get("videoId") or "", "shortsId": dupe.get("shortsId") or "",
                "url": url, "batchId": task_id, "topics": [url or msg]}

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

    from . import story as story_mod
    mode = story_mod.normalize_mode(result.get("mode") or prof.get("mode") or s.get("mode"))
    result["mode"] = mode
    result["channelId"] = prof["id"]
    result["channelName"] = str(prof.get("name") or "")
    if not cmd.get("shorts", True):
        result["shorts"] = ""

    ch_name = str(prof.get("name") or prof["id"])
    ch_arg = "" if prof.get("inherit_mode_tokens") else str(prof["id"])
    # v2.3.80 — 승계 채널(1호 알고보면 TV)의 토큰 슬롯은 작업 mode 가 아니라 채널 프로필의 mode(health)다.
    #   (story → youtube_token_story.json 이 비어 oauth_missing 으로 막힌 결함 수리 · 실제 읽는 규칙은
    #    youtube_upload._token_read_path · story.MODE_TOKEN_FALLBACK[story]=health 가 맡는다)
    slot_mode = mode
    if prof.get("inherit_mode_tokens"):
        slot_mode = story_mod.normalize_mode(prof.get("mode") or mode)
    token_file = channels_mod.token_file_name(
        prof, slot_mode, story_mod.MODE_TOKEN.get(slot_mode, "")) or ""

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
                         "oauth_expired — '%s' 유튜브 연결이 만료되었습니다: %s" % (ch_name, reason),
                         task_id)
        return _fail("oauth_missing",
                     "oauth_missing — '%s' 유튜브 OAuth 토큰이 없습니다 (%s). 설정 ④에서 이 채널을 "
                     "연결한 뒤 다시 명령해 주세요." % (ch_name, token_file or "토큰 파일 없음"),
                     task_id)

    # 토큰이 다른 채널의 것인지 확인 (둘 다 id 가 있을 때만)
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
                     "연결해 주세요." % (ch_name, str((tok_ch or {}).get("title") or got_id)[:40]),
                     task_id)

    _prog("'%s' 유튜브 토큰 확인 중…" % ch_name)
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

    # 6) 업로드 (본편 + 쇼츠 + 첫 댓글 — 기존 업로더 그대로)
    if upload_fn is None:
        return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", task_id)
    _prog("유튜브 업로드 시작: %s" % str(result.get("title") or task_id)[:40])
    try:
        up = upload_fn(result, action, publish_at, _prog, token, mode, bool(cmd.get("comment", True))) or {}
    except Exception as ex:
        return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], task_id)
    if str(up.get("status") or "") != "done" or not up.get("videoId"):
        why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
        return _fail("upload_failed", "upload_failed — 업로드가 완료되지 않았습니다 (%s)" % why, task_id)

    video_id = str(up.get("videoId") or "")
    shorts_block = up.get("shorts") if isinstance(up.get("shorts"), dict) else {}
    shorts_id = str(shorts_block.get("videoId") or "")
    url = str(up.get("url") or ("https://youtu.be/%s" % video_id))
    shorts_url = str(shorts_block.get("url") or (("https://youtu.be/%s" % shorts_id) if shorts_id else ""))
    at = now_text()
    comment_block = up.get("comment") if isinstance(up.get("comment"), dict) else {}
    info = {
        "taskId": task_id, "videoId": video_id, "shortsId": shorts_id, "url": url,
        "shortsUrl": shorts_url, "channelId": prof["id"], "channelName": ch_name,
        "publishMode": str(cmd.get("publishMode") or ""), "action": action,
        "privacy": str(up.get("privacy") or ""), "publishAt": str(up.get("publishAt") or ""),
        "title": str(up.get("title") or result.get("title") or ""),
        "commentId": str(comment_block.get("commentId") or ""),
        "shortsError": str(shorts_block.get("error") or ""),
        "commentError": str(comment_block.get("error") or ""),
        "at": at,
    }

    # 7) 기록 — 원장 · 제작이력(videoId) · 채널 업로드 이력
    try:
        record_upload(task_id, info, ledger_path_ or ledger_path(base))
    except Exception as ex:
        log("업로드 원장 기록 실패: %s" % str(ex)[:120])
    try:
        mark_history_uploaded(task.get("historyPath") or "", task_id,
                              dict(info, videoId=video_id, shortsId=shorts_id), now=at)
    except Exception as ex:
        log("제작이력 기록 실패: %s" % str(ex)[:120])
    try:
        channels_mod.add_upload_history(s, prof["id"], {
            "title": info["title"], "videoId": video_id, "shortsId": shorts_id,
            "action": action, "publishAt": info["publishAt"]})
    except Exception as ex:
        log("채널 업로드 이력 기록 실패: %s" % str(ex)[:120])

    bits = ["업로드 완료", url]
    if shorts_id:
        bits.append("쇼츠 " + shorts_url)
    bits.append(str(up.get("privacy") or action))
    msg = " · ".join(bits)
    return {"ok": True, "code": "uploaded", "videoId": video_id, "shortsId": shorts_id,
            "url": url, "shortsUrl": shorts_url, "message": msg, "batchId": task_id,
            "topics": [url], "detail": info,
            "shortsError": info["shortsError"], "commentError": info["commentError"]}
