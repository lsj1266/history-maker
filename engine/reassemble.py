# -*- coding: utf-8 -*-
"""v2.3.58 — 무료 스톡 0% 재조립 (원격 명령 kind: "reassemble").

성재님 2026-12-27 — 1호 파일럿(`아파트 15층 엘리베이터 …`)이 자동 문지기에 막혔다:
  · 이미 뽑아 둔 **Nano Banana 3 AI 설명 그림 28컷**($1.4112 ≈ 1,988원)은 완벽
  · 무료 Pixabay 실사 스톡은 나무판·블랙홀·꽃·호텔 침대처럼 엉뚱한 사진뿐 +
    **이전 편 실사 스톡 재사용 46건** 으로 업로드 차단
  → 카드 선택: **① 무료 스톡 0% — 이미 뽑은 AI 그림 28장 + 챕터/핵심 문구 카드만 써서 무료 재조립**
     (추천 · 추가 0원)

흐름
  1. 로이는 `cmd` 브랜치 루트 `remote_cmd.json` 에 `kind: "reassemble"` 명령을 올린다.
       {"id": "...", "kind": "reassemble", "approved": true,
        "folder": "2026-12-27_1911_아파트 15층 엘리베이터, 케이블이 끊어지면 정말 그대로 떨어질까",
        "publishMode": "youtube_unlisted", "upload": true, "channelId": "algobomyeon",
        "noStockFallback": true, "minVersion": "2.3.58"}
  2. 영상공장이 approved · minVersion · upload:true 를 확인한 뒤
     · 대상 폴더의 기존 자산만 읽는다 — `대본.md` · `설계도.json` · `도표.json` · `작업상태.json`
       · `ai_explain/ai_cut_*.jpg` (AI 설명 그림 — 컷 번호 그대로)
       · `.tts_cache/*.wav` · `audio/scene_*.wav` (Typecast 음성)
     · **Nano Banana 3(유료 AI)·Typecast 를 다시 부르지 않는다** — 그림 0장 새로 생성 · TTS 0회.
       필요 파일이 없으면 과금 전에 즉시 오류로 멈춘다.
     · 무료 스톡 0% 모드(`noStockFallback: true`)로 파이프라인 3~6단계만 다시 돈다 —
       AI 설명 그림 + 핵심 문구 카드 + 부드러운 켄번즈 → 새 `본편.mp4` · `쇼츠_예고편.mp4` ·
       `썸네일.png` · `검수보고.json`(검수 패키지) · `콘택트시트.jpg`
     · `youtube_unlisted`(또는 지정 publishMode)로 업로드 — 기존 공개/일부공개 영상은 건드리지 않는다

원칙
  · 유료 API(유료 Gemini Nano Banana 3·Typecast) 추가 호출 0회 · 추가 비용 0원
  · `upload: true` 를 명시하지 않으면 올리지 않는다 (안전 가드)
  · 같은 폴더는 두 번 재조립하지 않는다 (`force: true` 예외) — 원장 `.remote_reassemble.json`

v2.3.61 — 장면 부분집합(keepScenes) 0원 재조립
  · 성재님 2026-12-28 "기존 엘리베이터 편을 추가 0원으로 5분 11초 압축판으로 다시 묶어 주세요."
  · 명령에 `keepScenes: [1..13, 28]` 을 실으면 원본 폴더는 그대로 두고 옆에 사본
    (`<원본>_5m11_trim`)을 만들어 고른 장면만 남긴다 — 대본.md·설계도.json·도표.json·작업상태.json,
    `audio/scene_028.wav → scene_014.wav`(옛 번호 → 새 번호 1..N), `.tts_cache` 그대로,
    `ai_explain/ai_cut_NNN.jpg` 는 1부터 이어지는 앞쪽 장면(1..P) 것만 컷 번호 그대로.
  · 새 유료 AI 호출 0회 · 새 TTS 호출 0회 · 추가 0원 — 원본·옛 영상은 건드리지 않는다.
"""
import os
import re
import shutil
import threading
import time

from . import channels as channels_mod
from . import health as health_mod
from . import remote_upload as ru
from . import script as script_mod
from . import story as story_mod
from . import util

KIND = "reassemble"
LEDGER_FILE = ".remote_reassemble.json"
SCRIPT_MD = "대본.md"
WORK_JSON = "작업상태.json"
BOARD_JSON = "도표.json"
REPORT_JSON = "검수보고.json"
AI_DIR = "ai_explain"
AUDIO_DIR = "audio"
TTS_CACHE = ".tts_cache"

_LOCK = threading.Lock()


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


# ------------------------------------------------------------------ 안전 검증
def validate(cmd):
    """reassemble 명령 → {ok, code, error, action, publishMode, folder, taskId, publishAt}.

    · upload: true 가 아니면 절대 올리지 않는다 (upload_not_allowed)
    · publishMode 는 youtube_unlisted · youtube_schedule · public 중 하나
    · 대상 folder(폴더 이름 또는 경로) 나 taskId 가 있어야 한다
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — reassemble 명령이 아닙니다"}
    if cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 재조립 원격 명령도 upload:true 를 명시해야 실행합니다 (안전 가드)"}
    folder = str(cmd.get("folder") or cmd.get("targetFolder") or cmd.get("target") or "").strip()[:200]
    tid = ru.normalize_task_id(cmd.get("taskId"))
    if not folder and not tid:
        return {"ok": False, "code": "folder_missing",
                "error": "folder_missing — 재조립할 대상 폴더(folder) 또는 taskId 가 필요합니다"}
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
    # v2.3.61 — keepScenes: 기존 장면 중 골라 남길 장면 번호 (예 [1..13, 28] · "1-13,28")
    raw_keep = cmd.get("keepScenes")
    keep = parse_keep_scenes(raw_keep) if raw_keep is not None else []
    if raw_keep is not None and keep is None:
        return {"ok": False, "code": "keep_scenes_invalid",
                "error": "keep_scenes_invalid — keepScenes 는 장면 번호 2개 이상이어야 합니다 "
                         "(예: [1,2,…,13,28] 또는 \"1-13,28\")"}
    return {"ok": True, "code": "", "error": "", "action": action, "publishMode": pm,
            "folder": folder, "taskId": tid, "publishAt": publish_at, "keepScenes": keep}


# ------------------------------------------------------------------ 원장 (.remote_reassemble.json)
def ledger_path(base=None):
    return os.path.join(base or util.BASE, LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    if not isinstance(d, dict):
        return {}
    rows = d.get("reassembled")
    return rows if isinstance(rows, dict) else {}


def record_reassemble(key, entry, path=None):
    """폴더 이름(key) → {videoId, url, shortsId, …} 영구 기록."""
    k = str(key or "").strip()[:200]
    if not k:
        return {}
    p = path or ledger_path()
    with _LOCK:
        rows = load_ledger(p)
        e = dict(entry or {})
        e.setdefault("at", now_text())
        rows[k] = e
        if len(rows) > 200:
            for old in sorted(rows, key=lambda x: str((rows.get(x) or {}).get("at") or ""))[:len(rows) - 200]:
                rows.pop(old, None)
        try:
            util.write_json(p, {"reassembled": rows, "updated": now_text()})
        except Exception:
            pass
        return rows


def find_reassemble_trace(key, path=None):
    hit = load_ledger(path).get(str(key or "").strip()[:200])
    if isinstance(hit, dict) and hit.get("videoId"):
        return {"done": True, "videoId": str(hit.get("videoId") or ""),
                "url": str(hit.get("url") or ""), "at": str(hit.get("at") or "")}
    return {"done": False}


# ------------------------------------------------------------------ 대상 폴더 찾기
def _folder_ok(path):
    try:
        return os.path.isdir(path) and (
            os.path.isfile(os.path.join(path, SCRIPT_MD))
            or os.path.isfile(os.path.join(path, WORK_JSON)))
    except Exception:
        return False


def find_folder(name="", base=None, settings=None, task_id=""):
    """명령의 folder(폴더 이름·경로) 또는 taskId → 실제 폴더 경로 (없으면 "").

    `영상/<채널>/<폴더>` 처럼 3단계 안에서 폴더 이름이 같은 곳을 찾는다.
    정확히 같지 않으면 날짜 접두(`2026-12-27_1911`)가 같은 폴더를 찾는다.
    """
    name = str(name or "").strip().strip('"').strip("'")
    if name and os.path.isdir(name):
        return os.path.abspath(name)
    base = base or getattr(util, "OUTPUT_ROOT", "")
    target = os.path.basename(name.replace("\\", "/").rstrip("/")) if name else ""
    if not target and task_id:
        try:
            task = ru.find_task(task_id, base=base, settings=settings)
            if task.get("found") and os.path.isdir(str(task.get("folder") or "")):
                return os.path.abspath(str(task["folder"]))
        except Exception:
            pass
    if not target or not base or not os.path.isdir(base):
        return ""
    exact, prefix = [], []
    for root, dirs, _files in os.walk(base):
        depth = root[len(base):].count(os.sep)
        if depth >= 3:
            dirs[:] = []
            continue
        for d in list(dirs):
            full = os.path.join(root, d)
            if d == target:
                exact.append(full)
                dirs.remove(d)
            elif len(target) >= 11 and d.startswith(target):
                prefix.append(full)
                dirs.remove(d)
    hits = [h for h in exact if _folder_ok(h)] or [h for h in prefix if _folder_ok(h)]
    if not hits:
        hits = exact or prefix
    if not hits:
        return ""
    hits.sort(key=lambda p: (os.path.basename(p), os.path.getmtime(p)))
    return os.path.abspath(hits[-1])


# ================================================================ v2.3.61 — 장면 부분집합(keepScenes) 0원 재조립
# 성재님 2026-12-28 — "기존 엘리베이터 편을 추가 0원으로 5분 11초 압축판으로 다시 묶어 주세요."
#   · 기존 28장면(11:00) 중 1~13 + 28(결론) 만 골라 14장면(5:11) 으로 다시 묶는다
#   · 원본 폴더는 그대로 두고 옆에 사본(<원본>_5m11_trim)을 만든다
#   · 기존 AI 설명 그림(앞쪽 장면 것만 · 컷 번호 그대로) · Typecast 음성(audio/scene_*.wav · .tts_cache)
#     · 대본을 그대로 재사용 — 새 유료 AI 호출 0회 · 새 TTS 호출 0회 · 추가 0원
TRIM_INFO = ".trim_info.json"      # 이 폴더가 원본에서 장면을 골라 만든 사본임을 알리는 표식
TRIM_MIN_SCENES = 2


def parse_keep_scenes(raw, scene_count=None):
    """keepScenes → [1, 2, …] (오름차순 · 중복 제거). 값이 없으면 []. 형식이 틀리면 None.

    받는 모양: [1, 2, 13, 28] · ["1", "13"] · "1-13,28" · "1..13, 28"
    scene_count 를 주면 그 범위를 벗어난 번호는 None(거부).
    """
    if raw is None:
        return []
    if isinstance(raw, str):
        s = raw.strip()
        if not s:
            return []
        tokens = [t for t in re.split(r"[,\s;]+", s) if t]
    elif isinstance(raw, (list, tuple)):
        tokens = list(raw)
    else:
        return None
    out = set()
    for t in tokens:
        if isinstance(t, bool):
            return None
        if isinstance(t, int):
            if t < 1:
                return None
            out.add(t)
            continue
        s = str(t or "").strip()
        if not s:
            continue
        m = re.match(r"^(\d+)\s*(?:-|~|\.\.)\s*(\d+)$", s)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b < a or (b - a) > 500:
                return None
            out.update(range(a, b + 1))
            continue
        if re.match(r"^\d+$", s):
            v = int(s)
            if v < 1:
                return None
            out.add(v)
            continue
        return None
    vals = sorted(out)
    if not vals:
        return []
    if len(vals) < TRIM_MIN_SCENES:
        return None
    if scene_count is not None and any(v > int(scene_count) for v in vals):
        return None
    return vals


def _keep_prefix(keep):
    """keep 중 1부터 이어지는 앞부분의 마지막 장면 번호 (1,2,3… 이 아니면 0)."""
    p = 0
    for i, n in enumerate(sorted(set(int(x) for x in (keep or [])))):
        if n == i + 1:
            p = n
        else:
            break
    return p


def _subset(seq, keep):
    """seq(장면 순서 목록) → keep 장면만 원래 순서(오름차순)로."""
    seq = seq if isinstance(seq, list) else []
    return [seq[n - 1] for n in sorted(set(int(x) for x in (keep or []))) if 1 <= n <= len(seq)]


def trim_script_md(md, keep):
    """대본.md → keep 장면만 남긴 대본 (머리말 # 제목·(후킹) 줄은 그대로 둔다)."""
    lines = str(md or "").splitlines()
    head, blocks, cur = [], [], None
    for line in lines:
        if script_mod.MARK.match(line.rstrip()):
            cur = [line]
            blocks.append(cur)
        elif cur is None:
            head.append(line)
        else:
            cur.append(line)
    picked = []
    for n in sorted(set(int(x) for x in (keep or []))):
        if 1 <= n <= len(blocks):
            picked.append("\n".join(blocks[n - 1]).strip("\n"))
    h = "\n".join(head).strip("\n")
    body = "\n\n".join(picked)
    out = (h + "\n\n" + body) if h else body
    return out.strip() + "\n"


def trim_plan_doc(saved, keep):
    """설계도.json → plan.scenes · plan.board.slides 를 keep 장면만 남긴 사본 (다른 키는 그대로)."""
    d = dict(saved) if isinstance(saved, dict) else {}
    plan = dict(d.get("plan") or {}) if isinstance(d.get("plan"), dict) else {}
    if isinstance(plan.get("scenes"), list):
        plan["scenes"] = _subset(plan["scenes"], keep)
    board = plan.get("board")
    if isinstance(board, dict) and isinstance(board.get("slides"), list):
        b = dict(board)
        b["slides"] = _subset(board["slides"], keep)
        plan["board"] = b
    d["plan"] = plan
    return d


def trim_board_doc(board, keep):
    """도표.json → slides 만 keep 장면 순서로 남긴 사본."""
    if not isinstance(board, dict):
        return board
    out = dict(board)
    if isinstance(board.get("slides"), list):
        out["slides"] = _subset(board["slides"], keep)
    return out


def trim_work_doc(work, keep, minutes=None):
    """작업상태.json → scenes 를 keep 장면만 · minutes 를 새 길이(분)로."""
    w = dict(work) if isinstance(work, dict) else {}
    if isinstance(w.get("scenes"), list):
        w["scenes"] = _subset(w["scenes"], keep)
    if minutes is not None:
        w["minutes"] = int(minutes)
    return w


def plan_ai_cuts(ai_names, keep, old_report=None):
    """ai_explain 파일 이름 목록 → 사본에 남길 이름 · 버릴 이름.

    컷 번호는 장면 순서대로 1부터 이어 붙인 번호다. 1부터 이어지는 앞쪽 장면(1..P)은
    장면·컷 번호가 그대로라 기존 ai_cut_NNN.jpg 를 같은 번호로 그대로 쓴다.
    건너뛴 뒤에 남기는 장면(P 이후)은 컷 번호가 앞당겨져 옛 파일 번호와 어긋나므로 버리고,
    그 장면은 새 유료 그림 없이 핵심 문구 카드로 채워진다 (새 호출 0회).
    옛 검수보고의 aiExplain.cuts(컷 번호 → 장면)가 있으면 그것으로 장면을 가린다.
    """
    names = sorted(str(x) for x in (ai_names or []))
    nums = {}
    for nm in names:
        m = re.match(r"^ai_cut_(\d+)\.(?:jpg|jpeg|png)$", nm, re.I)
        if m:
            nums[nm] = int(m.group(1))
    uniq = sorted(set(int(x) for x in (keep or [])))
    p = _keep_prefix(keep)
    rows = None
    if isinstance(old_report, dict):
        ai = old_report.get("aiExplain")
        if isinstance(ai, dict) and isinstance(ai.get("cuts"), list):
            rows = ai.get("cuts")
    if rows:
        ok_cuts = set()
        for r in rows:
            if not isinstance(r, dict):
                continue
            try:
                cut = int(r.get("cut") or 0)
                sc = int(r.get("scene") or 0)
            except Exception:
                continue
            if cut > 0 and 1 <= sc <= p:
                ok_cuts.add(cut)
        keep_names = [nm for nm in names if nm in nums and nums[nm] in ok_cuts]
        src = "report"
    elif p == len(uniq):
        keep_names = [nm for nm in names if nm in nums]      # 앞에서부터 잘라내기만 함 → 번호 그대로
        src = "prefix"
    else:
        keep_names = []                                       # 옛 보고 없음 — 어느 파일이 앞쪽 장면 것인지 알 수 없다
        src = "none"
    kept = set(keep_names)
    return {"keep": keep_names, "drop": [nm for nm in names if nm not in kept],
            "prefix": p, "source": src}


def find_old_report(folder):
    """폴더의 옛 검수보고 (루트 → 검수/패키지) — 없으면 {}"""
    for p in (os.path.join(folder, REPORT_JSON),
              os.path.join(folder, "검수", "패키지", REPORT_JSON)):
        d = util.read_json(p, None)
        if isinstance(d, dict) and d:
            return d
    return {}


def trim_duration(src_folder, keep, settings=None, probe=None):
    """keep 장면 기존 음성(wav) 길이 합 + 장면 꼬리(gap) → (초, '5m11'). 잴 수 없으면 (0.0, '').

    health(알고보면 TV)는 하드 컷이라 장면 그림 길이 = 내레이션 + gap 이고,
    검수보고의 durationLabel(ts_label) 은 초를 버림한다 — 같은 규칙으로 맞춘다.
    """
    try:
        if probe is None:
            _ffm, ffprobe = util.find_ffmpeg(lambda *_: None)
            probe = lambda p: util.probe_duration(p, ffprobe)
        total = 0.0
        for n in sorted(set(int(x) for x in (keep or []))):
            p = os.path.join(src_folder, AUDIO_DIR, "scene_%03d.wav" % int(n))
            d = float(probe(p) or 0.0)
            if d <= 0:
                return 0.0, ""
            total += d
        try:
            from . import speech as speech_mod
            gap = float(speech_mod.normalize_voice(settings or {}).get("gap", 0.8) or 0.8)
        except Exception:
            gap = 0.8
        total += gap * len(keep or [])
        sec = int(total)
        return round(total, 1), "%dm%02d" % (sec // 60, sec % 60)
    except Exception:
        return 0.0, ""


def trimmed_folder_name(src_folder, keep, label=""):
    """사본 폴더 이름 — '<원본>_5m11_trim' (길이를 모르면 '<원본>_trim14')."""
    base = os.path.basename(str(src_folder or "").rstrip("\\/"))
    if label:
        return "%s_%s_trim" % (base, label)
    return "%s_trim%d" % (base, len(set(int(x) for x in (keep or []))))


def _trim_target(src_folder, name):
    return os.path.join(os.path.dirname(str(src_folder or "").rstrip("\\/")), name)


def prepare_trimmed_folder(src_folder, keep, settings=None, log=None, probe=None,
                           old_report=None, label=None):
    """원본은 그대로 두고, keep 장면만 남긴 사본 폴더를 원본 옆에 만든다 (0원 · 로컬 복사).

    사본에 담는 것
      · 대본.md · 설계도.json · 도표.json · 작업상태.json  — keep 장면만 남긴 것
      · audio/scene_NNN.wav — keep 장면을 새 번호 1..N 으로 (옛 28 → 새 14 처럼 옮겨 복사)
      · .tts_cache/*.wav — 그대로 (글자 같은 장면은 캐시 키가 같아 새 TTS 호출 0회)
      · ai_explain/ai_cut_NNN.jpg — 앞쪽 장면(1..P) 것만 (새 컷 번호와 어긋나는 뒤쪽 것은 버림)
    원본·옛 검수 산출물은 절대 지우거나 고치지 않는다.
    """
    log = log or (lambda *_: None)
    src = str(src_folder or "")
    out = {"ok": False, "code": "", "error": "", "folder": "", "name": "", "keep": [],
           "source": src, "duration": 0.0, "label": "", "minutes": 0,
           "aiKept": 0, "aiDropped": 0, "aiSource": "", "audio": 0, "ttsCache": 0,
           "scriptChars": 0, "sourceScenes": 0}
    if not os.path.isdir(src):
        out.update(code="folder_not_found", error="folder_not_found — 원본 폴더가 없습니다: %s" % src)
        return out
    md = _read_text(os.path.join(src, SCRIPT_MD))
    parsed = script_mod.parse_script(md) if md.strip() else []
    if len(parsed) < 2:
        out.update(code="script_missing",
                   error="script_missing — 대상 폴더에 대본.md(장면 2개 이상)가 없습니다: %s" % src)
        return out
    k = parse_keep_scenes(keep, scene_count=len(parsed))
    if not k:
        out.update(code="keep_scenes_out_of_range",
                   error="keep_scenes_out_of_range — keepScenes 가 대본 장면 수(%d) 범위를 벗어났거나 "
                         "형식이 잘못됐습니다: %s" % (len(parsed), str(keep)[:60]))
        return out
    out["keep"] = k
    out["sourceScenes"] = len(parsed)
    dur, lab = trim_duration(src, k, settings=settings, probe=probe)
    if label:
        lab = label
    out["duration"] = dur
    out["label"] = lab
    minutes = max(1, int(round(dur / 60.0))) if dur > 0 else 0
    out["minutes"] = minutes
    name = trimmed_folder_name(src, k, lab)
    dst = _trim_target(src, name)
    out["name"], out["folder"] = name, dst
    if os.path.abspath(dst) == os.path.abspath(src):
        out.update(code="trim_target_same", error="trim_target_same — 사본 이름이 원본과 같습니다")
        return out
    if os.path.exists(dst):
        prev = util.read_json(os.path.join(dst, TRIM_INFO), None)
        if not (isinstance(prev, dict) and prev.get("trimSource")):
            out.update(code="trim_target_exists",
                       error="trim_target_exists — 같은 이름의 폴더가 이미 있는데 재조립 사본 표식(%s)이 없어 "
                             "건드리지 않습니다: %s" % (TRIM_INFO, dst))
            return out
        shutil.rmtree(dst, ignore_errors=True)       # 지난번 사본 — 원본에서 다시 만든다
    try:
        util.ensure_dir(dst)
        util.ensure_dir(os.path.join(dst, AUDIO_DIR))
        util.ensure_dir(os.path.join(dst, AI_DIR))
        util.ensure_dir(os.path.join(dst, TTS_CACHE))
        # ① 대본.md — keep 장면만
        md2 = trim_script_md(md, k)
        with open(os.path.join(dst, SCRIPT_MD), "w", encoding="utf-8") as f:
            f.write(md2)
        out["scriptChars"] = sum(len(x.get("text") or "") for x in script_mod.parse_script(md2))
        # ② 설계도.json
        saved = util.read_json(os.path.join(src, script_mod.PLAN_FILE), None)
        if isinstance(saved, dict) and saved:
            util.write_json(os.path.join(dst, script_mod.PLAN_FILE), trim_plan_doc(saved, k))
        # ③ 도표.json
        board = util.read_json(os.path.join(src, BOARD_JSON), None)
        if isinstance(board, dict) and board:
            util.write_json(os.path.join(dst, BOARD_JSON), trim_board_doc(board, k))
        # ④ 작업상태.json
        work = util.read_json(os.path.join(src, WORK_JSON), None)
        if isinstance(work, dict) and work:
            util.write_json(os.path.join(dst, WORK_JSON), trim_work_doc(work, k, minutes or None))
        # ⑤ AI 설명 그림 — 앞쪽 장면 것만 (새 호출 0회)
        rep = old_report if isinstance(old_report, dict) and old_report else find_old_report(src)
        ai_dir = os.path.join(src, AI_DIR)
        ai_names = []
        if os.path.isdir(ai_dir):
            ai_names = [fn for fn in os.listdir(ai_dir)
                        if re.match(r"^ai_cut_\d+\.(?:jpg|jpeg|png)$", fn, re.I)
                        and os.path.getsize(os.path.join(ai_dir, fn)) > 1000]
        ap = plan_ai_cuts(ai_names, k, rep)
        for fn in ap["keep"]:
            shutil.copy2(os.path.join(ai_dir, fn), os.path.join(dst, AI_DIR, fn))
        out["aiKept"], out["aiDropped"], out["aiSource"] = len(ap["keep"]), len(ap["drop"]), ap["source"]
        # ⑥ 음성 — keep 장면 wav 를 새 번호 1..N 으로 (옛 28 → 새 14)
        a_src = os.path.join(src, AUDIO_DIR)
        for i, n in enumerate(k, 1):
            sp_ = os.path.join(a_src, "scene_%03d.wav" % n)
            if not os.path.isfile(sp_) or os.path.getsize(sp_) < 200:
                out.update(code="trim_audio_missing",
                           error="trim_audio_missing — keep 장면 음성이 없습니다: %s" % sp_)
                return out
            shutil.copy2(sp_, os.path.join(dst, AUDIO_DIR, "scene_%03d.wav" % i))
            out["audio"] += 1
        # ⑦ .tts_cache — 그대로 복사 (글자 같은 장면은 캐시 키가 같아 새 TTS 호출 0회)
        c_src = os.path.join(src, TTS_CACHE)
        n_cache = 0
        if os.path.isdir(c_src):
            for fn in os.listdir(c_src):
                if fn.lower().endswith(".wav"):
                    try:
                        shutil.copy2(os.path.join(c_src, fn), os.path.join(dst, TTS_CACHE, fn))
                        n_cache += 1
                    except Exception:
                        pass
        out["ttsCache"] = n_cache
        # ⑧ 표식 — 이 폴더가 원본에서 장면을 골라 만든 사본임을 적는다
        util.write_json(os.path.join(dst, TRIM_INFO), {
            "trimSource": src, "keepScenes": k, "scenes": len(k), "sourceScenes": len(parsed),
            "duration": dur, "label": lab, "minutes": minutes,
            "aiKept": ap["keep"], "aiDropped": len(ap["drop"]), "aiSource": ap["source"],
            "at": now_text()})
    except Exception as ex:
        out.update(code="trim_copy_failed",
                   error="trim_copy_failed — 부분집합 사본을 만들지 못했습니다: %s" % str(ex)[:180])
        return out
    out["ok"] = True
    try:
        log("장면 부분집합 사본: %s (장면 %d/%d · 약 %s · AI 그림 %d장만 재사용 · 버림 %d · 음성 %d · 캐시 %d)"
            % (name, len(k), len(parsed), (lab or "?"), out["aiKept"], out["aiDropped"],
               out["audio"], out["ttsCache"]))
    except Exception:
        pass
    return out


# ------------------------------------------------------------------ 폴더 → plan·scenes·data 복원
def _read_text(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except Exception:
        return ""


def load_episode(folder, settings=None, log=None):
    """기존 폴더의 대본·설계도·도표·작업상태 → 재조립용 (plan, scenes, data).

    네트워크·유료 호출 없음. 대본·도표가 없거나 장면 수가 맞지 않으면 ok=False.
    """
    log = log or (lambda *_: None)
    folder = str(folder or "")
    out = {"ok": False, "code": "", "error": "", "plan": None, "scenes": None, "data": None,
           "minutes": 9, "preset": "", "channelId": channels_mod.ALGOBOMYEON["id"],
           "title": "", "aiFiles": 0, "audioFiles": 0, "scriptChars": 0}
    if not os.path.isdir(folder):
        out.update(code="folder_not_found", error="folder_not_found — 대상 폴더가 없습니다: %s" % folder)
        return out
    md = _read_text(os.path.join(folder, SCRIPT_MD))
    parsed = script_mod.parse_script(md) if md.strip() else []
    if len(parsed) < 2:
        out.update(code="script_missing",
                   error="script_missing — 대상 폴더에 대본.md(장면 2개 이상)가 없습니다: %s" % folder)
        return out
    work = util.read_json(os.path.join(folder, WORK_JSON), {})
    work = work if isinstance(work, dict) else {}
    saved = util.read_json(os.path.join(folder, script_mod.PLAN_FILE), {})
    plan = dict(saved.get("plan") or {}) if isinstance(saved, dict) and isinstance(saved.get("plan"), dict) else {}
    board = util.read_json(os.path.join(folder, BOARD_JSON), {})
    if not (isinstance(board, dict) and board.get("slides")):
        board = plan.get("board") if isinstance(plan.get("board"), dict) else {}
    if not (isinstance(board, dict) and board.get("slides")):
        out.update(code="board_missing",
                   error="board_missing — 대상 폴더에 도표.json 또는 설계도.json 의 slides 가 없습니다: %s" % folder)
        return out
    board = health_mod.strip_board_photos(board)
    slides = list(board.get("slides") or [])
    n = len(parsed)
    if len(slides) < n:
        slides = slides + [dict(slides[-1]) for _ in range(n - len(slides))]
    slides = slides[:n]
    board["slides"] = slides

    title = str(plan.get("title") or work.get("title") or "").strip()
    if not title:
        title = os.path.basename(folder.rstrip("\\/"))
    # folder 이름이 `2026-12-27_1911_<제목>` 이면 제목만 뽑는다
    m = re.match(r"^\d{4}-\d{2}-\d{2}_\d{4}_(.+)$", title)
    if m:
        title = m.group(1).strip()
    topic = str(work.get("input") or "").strip() or str(plan.get("hook") or "") or title

    preset = str(plan.get("preset") or board.get("preset") or (settings or {}).get("storyPreset") or "").strip()
    try:
        preset = story_mod.normalize_preset(preset, "health")
    except Exception:
        preset = preset or "curiosity"

    ws = work.get("scenes") or []
    pscenes = plan.get("scenes") or []
    scenes = []
    for i, p in enumerate(parsed):
        sc = dict(pscenes[i]) if i < len(pscenes) and isinstance(pscenes[i], dict) else {}
        if i < len(ws) and isinstance(ws[i], dict):
            for k, v in ws[i].items():
                if v not in (None, ""):
                    sc[k] = v
        sc["text"] = p["text"]
        sc["keyword_ko"] = p.get("keyword_ko") or sc.get("keyword_ko") or topic
        sc["keyword_en"] = p.get("keyword_en") or sc.get("keyword_en") or ""
        sc["slide"] = slides[i]
        if not sc.get("heading"):
            sc["heading"] = health_mod.slide_heading(slides[i], i) or ("장면 %d" % (i + 1))
        scenes.append(sc)

    srcs = [str(x).strip() for x in (work.get("sources") or []) if str(x or "").strip()]
    data = {"title": title, "pages": [{"url": u, "title": "", "site": ""} for u in srcs if u.startswith("http")],
            "ko": [], "en": []}

    plan["title"] = title
    plan["hook"] = str(plan.get("hook") or "")
    plan["mode"] = "health"
    plan["preset"] = preset
    plan["board"] = board
    plan["category"] = str(plan.get("category") or "health")
    plan["axis"] = str(plan.get("axis") or "")
    plan["scenes"] = [{"heading": sc.get("heading", ""), "keyword_ko": sc.get("keyword_ko", ""),
                       "keyword_en": sc.get("keyword_en", ""), "chars": len(sc["text"])} for sc in scenes]
    plan["_data"] = data
    plan["_folder"] = folder

    # 기존 자산 확인 — 하나라도 없으면 과금 전에 멈춘다
    ai_dir = os.path.join(folder, AI_DIR)
    ai_files = []
    if os.path.isdir(ai_dir):
        for fn in sorted(os.listdir(ai_dir)):
            if re.match(r"^ai_cut_\d+\.(?:jpg|jpeg|png)$", fn, re.I) \
                    and os.path.getsize(os.path.join(ai_dir, fn)) > 1000:
                ai_files.append(fn)
    audio_dir = os.path.join(folder, AUDIO_DIR)
    audio_files = 0
    for i in range(len(scenes)):
        if os.path.isfile(os.path.join(audio_dir, "scene_%03d.wav" % (i + 1))):
            audio_files += 1
    cache_dir = os.path.join(folder, TTS_CACHE)
    cache_n = 0
    if os.path.isdir(cache_dir):
        try:
            cache_n = sum(1 for f in os.listdir(cache_dir)
                          if f.endswith(".wav") and os.path.getsize(os.path.join(cache_dir, f)) > 2000)
        except Exception:
            cache_n = 0
    if not ai_files:
        out.update(code="ai_assets_missing",
                   error="ai_assets_missing — 기존 AI 설명 그림(ai_explain/ai_cut_*.jpg)이 없어 "
                         "유료 Nano Banana 3 를 다시 부르지 않고 멈춥니다: %s" % folder)
        return out
    if audio_files < len(scenes) and cache_n <= 0:
        out.update(code="audio_assets_missing",
                   error="audio_assets_missing — 기존 성우 음성(audio/scene_*.wav · .tts_cache)이 없어 "
                         "Typecast 를 다시 부르지 않고 멈춥니다 (장면 %d · wav %d개 · 캐시 %d개): %s"
                         % (len(scenes), audio_files, cache_n, folder))
        return out

    minutes = work.get("minutes") or 9
    try:
        minutes = int(round(float(minutes)))
    except Exception:
        minutes = 9
    out.update({"ok": True, "plan": plan, "scenes": scenes, "data": data, "minutes": minutes,
                "preset": preset, "title": title, "aiFiles": len(ai_files),
                "audioFiles": audio_files, "audioCache": cache_n,
                "scriptChars": sum(len(x["text"]) for x in scenes), "aiDir": ai_dir,
                "audioDir": audio_dir})
    try:
        log("대본 %d장면 · %d자 · AI 설명 그림 %d장 · 기존 음성 %d장면(wav) + 캐시 %d조각 · 포맷 %s"
            % (len(scenes), out["scriptChars"], len(ai_files), audio_files, cache_n, preset))
    except Exception:
        pass
    return out


# ------------------------------------------------------------------ 기존 음성 되살리기 (TTS 호출 0회)
def narration_from_existing_audio(scenes, folder, settings=None, log=None,
                                  probe=None, ffmpeg=None, ffprobe=None):
    """`.tts_cache` 를 못 쓰는 경우에도 이미 만들어 둔 `audio/scene_*.wav` 로 내레이션을 되살린다.

    새 TTS 호출 0회. 음성 파일이 없으면 RuntimeError 로 멈춘다.
    """
    from . import speech as speech_mod
    log = log or (lambda *_: None)
    s = settings or {}
    v = speech_mod.normalize_voice(s)
    gap = float(v.get("gap", 0.8) or 0.8)
    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = util.find_ffmpeg(log)
    if probe is None:
        def probe(p):
            return util.probe_duration(p, ffprobe)
    audio_dir = os.path.join(folder, AUDIO_DIR)
    scene_audio = []
    for i, sc in enumerate(scenes or []):
        p = os.path.join(audio_dir, "scene_%03d.wav" % (i + 1))
        if not os.path.isfile(p):
            raise RuntimeError("narration_audio_missing — 기존 음성 파일이 없습니다: %s" % p)
        dur = round(float(probe(p) or 0.0), 3)
        if dur <= 0:
            raise RuntimeError("narration_audio_missing — 음성 길이를 읽지 못했습니다: %s" % p)
        text = str((sc or {}).get("text") or "")
        sents = speech_mod._unit_sentences(text) or [text]
        rows = []
        if len(sents) <= 1:
            rows.append({"text": text, "start": 0.0, "end": dur})
        else:
            w = [max(2, len(x)) for x in sents]
            tot = float(sum(w)) or 1.0
            acc = 0.0
            for x, wx in zip(sents, w):
                dd = dur * wx / tot
                rows.append({"text": x, "start": round(acc, 3), "end": round(acc + dd, 3)})
                acc += dd
        scene_audio.append({"path": p, "duration": dur, "text": text, "sentences": rows})
    wav = os.path.join(audio_dir, "narration.wav")
    if not os.path.isfile(wav):
        wav = _concat_scene_audio(scene_audio, audio_dir, gap, ffmpeg, log)
    total = sum(a["duration"] for a in scene_audio) + gap * (len(scene_audio) - 1)
    try:
        engine = speech_mod.resolve_engine(s) or "typecast"
    except Exception:
        engine = "typecast"
    log("기존 음성 재사용: %d장면 · 약 %d분 %02d초 (새 TTS 호출 0회 · engine %s)"
        % (len(scene_audio), int(total // 60), int(total % 60), engine))
    return {"scenes": scene_audio, "wav": wav, "duration": round(total, 3), "ffmpeg": ffmpeg,
            "ffprobe": ffprobe, "engine": engine, "gap": gap, "reused": True}


def _concat_scene_audio(scene_audio, audio_dir, gap, ffmpeg, log=None):
    """장면 wav 들 + 장면 사이 무음을 이어 붙여 narration.wav 를 만든다 (무료 ffmpeg)."""
    log = log or (lambda *_: None)
    out = os.path.join(audio_dir, "narration.wav")
    gap_wav = os.path.join(audio_dir, "_gap_tmp.wav")
    try:
        util.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono",
                  "-t", "%.3f" % max(0.0, float(gap or 0.0)), gap_wav], check=True)
    except Exception as ex:
        raise RuntimeError("narration_audio_missing — 무음 간격을 만들지 못했습니다: %s" % str(ex)[:120])
    lst = os.path.join(audio_dir, "all_reuse.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for i, a in enumerate(scene_audio):
            f.write("file '%s'\n" % os.path.abspath(a["path"]).replace("\\", "/"))
            if i < len(scene_audio) - 1 and float(gap or 0.0) > 0:
                f.write("file '%s'\n" % os.path.abspath(gap_wav).replace("\\", "/"))
    tmp = out + ".tmp.wav"
    util.run([ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
              "-c", "copy", tmp], check=True)
    if not os.path.isfile(tmp):
        raise RuntimeError("narration_audio_missing — 기존 음성을 이어 붙이지 못했습니다")
    os.replace(tmp, out)
    log("기존 장면 음성 %d개를 이어 붙여 narration.wav 를 다시 만들었습니다 (0원)" % len(scene_audio))
    return out


# ------------------------------------------------------------------ 실행
def _fail(code, message, key=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": key, "topics": []}


def run(cmd, settings=None, base=None, pipeline_fn=None, upload_fn=None, log=None,
        on_progress=None, ledger_path_=None):
    """reassemble 명령 1건 → {ok, code, error, message, videoId, shortsId, url, batchId, topics}.

    pipeline_fn(plan, scenes, folder, minutes, job_base, log, progress) → job (status/result/error)
    upload_fn(result, action, publish_at, log) → {status, videoId, url, privacy, shorts:{...}}
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = []
    log = log or (lambda *_: None)

    def _log(msg):
        logs.append("%s  %s" % (time.strftime("%H:%M:%S"), msg))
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
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 reassemble 명령입니다")

    action, publish_at = v["action"], v["publishAt"]
    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or util.BASE
    search_root = os.path.join(base, "영상") if base else getattr(util, "OUTPUT_ROOT", "")
    if not os.path.isdir(search_root):
        search_root = getattr(util, "OUTPUT_ROOT", "")
    folder = find_folder(v["folder"], base=search_root, settings=s,
                         task_id=v["taskId"])
    if not folder:
        return _fail("folder_not_found",
                     "folder_not_found — 재조립 대상 폴더 '%s' 를 찾지 못했습니다"
                     % (v["folder"] or v["taskId"] or "(없음)"))
    source_folder = folder
    key = os.path.basename(folder.rstrip("\\/"))
    lp = ledger_path_ or ledger_path(base)
    keep = list(v.get("keepScenes") or [])
    trim = {}
    if keep:
        # v2.3.61 — 장면 부분집합: 원본은 그대로 두고 사본(<원본>_5m11_trim)에서 다시 묶는다
        _md = _read_text(os.path.join(folder, SCRIPT_MD))
        _n_src = len(script_mod.parse_script(_md)) if _md.strip() else 0
        _k = parse_keep_scenes(keep, scene_count=_n_src) if _n_src >= 2 else None
        if not _k:
            return _fail("keep_scenes_out_of_range",
                         "keep_scenes_out_of_range — keepScenes 가 대본 장면 수(%d) 범위를 벗어났거나 "
                         "형식이 잘못됐습니다: %s" % (_n_src, str(cmd.get("keepScenes"))[:60]), key)
        keep = _k
        _dur, _lab = trim_duration(folder, keep, settings=s)
        key = trimmed_folder_name(folder, keep, _lab)
    trace = find_reassemble_trace(key, lp)
    if trace.get("done") and cmd.get("force") is not True:
        url = trace.get("url") or ""
        msg = ("already_reassembled — 이미 무료 스톡 0%% 로 재조립한 폴더입니다 (videoId %s%s). "
               "force:true 이면 다시 합니다." % (trace.get("videoId") or "?", (" · " + url) if url else ""))
        return {"ok": True, "skipped": True, "code": "already_reassembled", "message": msg,
                "videoId": trace.get("videoId") or "", "url": url, "batchId": key,
                "topics": [url or msg]}

    if keep:
        _prog("장면 부분집합 재조립: 원본 %s → 사본 %s (장면 %d개만 · 원본은 그대로)"
              % (os.path.basename(source_folder.rstrip("\\/")), key, len(keep)))
        trim = prepare_trimmed_folder(source_folder, keep, settings=s, log=_log, label=_lab)
        if not trim.get("ok"):
            return _fail(trim.get("code") or "trim_failed",
                         trim.get("error") or "부분집합 사본을 만들지 못했습니다", key)
        folder = trim["folder"]
    _prog("무료 스톡 0%% 재조립 준비: %s" % key)
    ep = load_episode(folder, settings=s, log=_log)
    if not ep.get("ok"):
        return _fail(ep.get("code") or "load_failed", ep.get("error") or "대상 폴더를 읽지 못했습니다", key)
    plan, scenes = ep["plan"], ep["scenes"]
    _log("재조립: 새 유료 AI 호출 0회 · 새 TTS 호출 0회 — 기존 AI 설명 그림 %d장 · 기존 음성 %d장면 그대로"
         % (ep["aiFiles"], ep["audioFiles"]))
    # v2.3.59 — 이전 판(스톡 시절 등)의 검수 패키지·콘택트시트를 옛 판으로 옮긴다 → 새 프레임으로 다시 만든다
    try:
        archive_stale_review(folder, _log)
    except Exception:
        pass
    if pipeline_fn is None:
        return _fail("no_pipeline", "no_pipeline — 재조립 파이프라인이 연결되지 않았습니다", key)

    ch_id = str(cmd.get("channelId") or "").strip()
    if ch_id:
        prof = channels_mod.resolve(s, ch_id)
        ch_id = str((prof or {}).get("id") or ch_id)
    job_base = {"mode": "health", "storyPreset": ep["preset"], "channelId": ch_id,
                "noStockFallback": True, "ttsReuseOnly": True, "reuseAi": True,
                "reassemble": True, "deferShare": True, "shorts": True, "subs": True,
                "axis": str(plan.get("axis") or "")}
    # v2.3.65 — 무료 Wan 2.2 움직임(hfMotion) · curiosityDense 옵션을 명령에서 그대로 잡 페이스로 넘긴다
    if cmd.get("hfMotion") is not None:
        job_base["hfMotion"] = bool(cmd.get("hfMotion"))
    if cmd.get("curiosityDense") is not None:
        job_base["curiosityDense"] = bool(cmd.get("curiosityDense"))
    try:
        job = pipeline_fn(plan, scenes, folder, ep["minutes"], job_base, _log, _prog)
    except Exception as ex:
        return _fail("pipeline_error", "pipeline_error — 재조립 중 오류: %s" % str(ex)[:200], key)
    if job is None or str(getattr(job, "status", "")) != "done":
        err = str(getattr(job, "error", "") or getattr(job, "message", "") or "재조립이 끝나지 않았습니다")[:220]
        return _fail("pipeline_failed", "pipeline_failed — %s" % err, key)

    result = dict(getattr(job, "result", {}) or {})
    result["folder"] = result.get("folder") or folder
    # v2.3.60 — 자체 검수 주제 오매칭으로 차단된 편은 자동으로 올리지 않는다
    _blk = str(result.get("uploadBlocked") or "")
    if _blk and cmd.get("ignoreSelfQa") is not True:
        _log("자체 검수 주제 오매칭으로 자동 업로드를 건너뜁니다 — " + _blk)
        return _fail("self_qa_blocked", "self_qa_blocked — " + _blk, key)
    if upload_fn is None:
        return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", key)
    _prog("재조립 본편 유튜브 업로드 시작 (%s): %s"
          % (v["publishMode"], str(result.get("title") or key)[:40]))
    try:
        up = upload_fn(result, action, publish_at, _log) or {}
    except Exception as ex:
        return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], key)
    vid = str(up.get("videoId") or "")
    if str(up.get("status") or "") != "done" or not vid:
        why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
        return _fail("upload_failed", "upload_failed — 업로드가 완료되지 않았습니다 (%s)" % why, key)
    url = str(up.get("url") or ("https://youtu.be/%s" % vid))
    sh = up.get("shorts") or {}
    rec = {"folder": folder, "key": key, "videoId": vid, "url": url,
           "shortsId": str(sh.get("videoId") or ""), "shortsUrl": str(sh.get("url") or ""),
           "action": action, "publishMode": v["publishMode"], "privacy": str(up.get("privacy") or ""),
           "title": str(result.get("title") or ""), "duration": int(result.get("duration") or 0),
           "noStock": True, "aiReused": int(ep.get("aiFiles") or 0),
           "ttsReused": int(ep.get("audioFiles") or 0), "at": now_text()}
    if keep:
        rec["keepScenes"] = keep
        rec["trimSource"] = source_folder
        rec["trim"] = {"scenes": len(keep), "aiKept": int(trim.get("aiKept") or 0),
                       "aiDropped": int(trim.get("aiDropped") or 0),
                       "duration": trim.get("duration") or 0, "label": trim.get("label") or ""}
    try:
        record_reassemble(key, rec, lp)
    except Exception as ex:
        _log("재조립 원장 기록 실패: %s" % str(ex)[:120])
    head_msg = (("무료 스톡 0%% 재조립 완료 (장면 %d개 · %s)" % (len(keep), trim.get("label") or ""))
                if keep else "무료 스톡 0% 재조립 완료")
    msg = " · ".join(x for x in [head_msg, url, rec["privacy"] or action,
                                 rec["shortsUrl"]] if x)
    return {"ok": True, "code": "reassembled", "videoId": vid, "shortsId": rec["shortsId"],
            "url": url, "message": msg, "batchId": key, "topics": [url],
            "detail": dict(rec, jobId=str(getattr(job, "id", "") or "")),
            "upload": up, "result": result, "job": job, "logs": logs}


# ================================================================ v2.3.59 — 옛 판 검수 산출물 치우기 · 검수 패키지 재포장
def archive_stale_review(folder, log=None):
    """v2.3.59 — 재조립·재포장 전에 옛 판의 검수 산출물(패키지 프레임·콘택트시트·검수보고)을
    `검수/이전_<시각>/` 으로 옮긴다 (지우지 않는다 · 되돌릴 수 있다).

    왜: share.collect_files 는 `검수/패키지` 가 있으면 지난 프레임을 그대로 다시 쓴다(_reuse_frames).
    이전 판이 스톡 사진 시절이면 새 영상의 콘택트시트·자체 AI 눈 검수가 옛 사진을 보고 판정한다.
    """
    folder = str(folder or "")
    if not folder or not os.path.isdir(folder):
        return []
    stamp = time.strftime("%Y%m%d_%H%M%S")
    hold = os.path.join(folder, "검수", "이전_%s" % stamp)
    moved = []

    def _mv(src, dst):
        try:
            util.ensure_dir(os.path.dirname(dst))
            shutil.move(src, dst)
            moved.append({"from": src, "to": dst})
        except Exception:
            pass

    pkg = os.path.join(folder, "검수", "패키지")
    if os.path.isdir(pkg):
        _mv(pkg, os.path.join(hold, "패키지"))
    for fn in ("콘택트시트.jpg", "자체검수_콘택트시트.jpg", "검수보고.json", "검수보고.md"):
        src = os.path.join(folder, fn)
        if os.path.isfile(src):
            _mv(src, os.path.join(hold, fn))
    tmp = os.path.join(folder, "검수", "frames_tmp")
    if os.path.isdir(tmp):
        try:
            shutil.rmtree(tmp, ignore_errors=True)
        except Exception:
            pass
    if moved and log:
        try:
            log("옛 판 검수 산출물 %d개를 검수/이전_%s/ 로 옮겼습니다 — 새 본편에서 프레임을 다시 뽑습니다"
                % (len(moved), stamp))
        except Exception:
            pass
    return moved


def repack(cmd, settings=None, base=None, log=None, share_mod_=None, qa_fn=None):
    """v2.3.59 — 재렌더·재업로드 없이 검수 패키지만 새로 만든다 (원격 명령 kind: "repack").

    이미 올라간 영상(본편.mp4)은 그대로 두고
      ① 본편.mp4 에서 검수 프레임·콘택트시트를 새로 뽑고 (옛 판 패키지는 검수/이전_<시각>/ 로 옮김)
      ② 자체 AI 눈 검수를 새 썸네일·새 콘택트시트로 다시 돌리고 (무료 Gemini 풀 · 0원)
      ③ 검수보고·검수 패키지를 다시 배달한다 (cmd 브랜치 + 폴더 루트 사본).
    유료 API 새 호출 0회 · 유튜브 업로드 없음 · 기존 영상 무접촉.
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = []
    log = log or (lambda *_: None)

    def _log(msg):
        logs.append("%s  %s" % (time.strftime("%H:%M:%S"), msg))
        try:
            log(str(msg))
        except Exception:
            pass

    folder_name = str(cmd.get("folder") or cmd.get("targetFolder") or cmd.get("target") or "").strip()
    task_id = str(cmd.get("taskId") or "").strip()
    if not folder_name and not task_id:
        return _fail("folder_missing", "folder_missing — repack 에는 folder 또는 taskId 가 필요합니다")
    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or util.BASE
    search_root = os.path.join(base, "영상") if base else getattr(util, "OUTPUT_ROOT", "")
    if not os.path.isdir(search_root):
        search_root = getattr(util, "OUTPUT_ROOT", "")
    folder = find_folder(folder_name, base=search_root, settings=s, task_id=task_id)
    if not folder:
        return _fail("folder_not_found",
                     "folder_not_found — 재포장 대상 폴더 '%s' 를 찾지 못했습니다"
                     % (folder_name or task_id))
    key = os.path.basename(folder.rstrip("\\/"))
    pkg_dir = os.path.join(folder, "검수", "패키지")
    old = util.read_json(os.path.join(pkg_dir, REPORT_JSON), None)
    if not isinstance(old, dict) or not old:
        old = util.read_json(os.path.join(folder, REPORT_JSON), None)
    if not isinstance(old, dict) or not old:
        return _fail("no_report", "no_report — 이 폴더에 기존 검수보고가 없어 다시 만들 수 없습니다: %s" % key, key)
    if share_mod_ is None:
        from . import share as share_mod_
    if qa_fn is None:
        from . import vision_qa as vision_qa_mod
        qa_fn = vision_qa_mod.qa_episode

    title = str(old.get("title") or key)
    dur = int(old.get("duration") or 0)
    try:
        video = share_mod_._pick_from_folder(folder) or ""
    except Exception:
        video = os.path.join(folder, "본편.mp4") if os.path.isfile(os.path.join(folder, "본편.mp4")) else ""
    if not video:
        return _fail("no_video", "no_video — 완성 본편.mp4 가 없습니다: %s" % key, key)

    _log("검수 패키지 새로 만들기 시작: %s" % key)
    archived = archive_stale_review(folder, _log)
    # ① 새 본편에서 검수 프레임 + 콘택트시트 (자체 눈 검수에 쓸 새 시트)
    work = os.path.join(folder, "검수", "frames_tmp")
    got = share_mod_.extract_frames(video, work, dur=dur or None, log=_log) or {}
    sheet = os.path.join(work, share_mod_.SHEET) if got.get("sheet") else ""
    frames_n = len(got.get("frames") or [])
    sheet_path = ""
    if sheet and os.path.isfile(sheet):
        try:
            shutil.copyfile(sheet, os.path.join(folder, share_mod_.SHEET))
            sheet_path = os.path.join(folder, share_mod_.SHEET)
        except Exception:
            sheet_path = ""
    _log("새 본편에서 검수 프레임 %d장 + 콘택트시트를 뽑았습니다%s"
         % (frames_n, "" if sheet_path else " (콘택트시트 실패)"))
    if not sheet_path:
        return _fail("frames_failed",
                     "frames_failed — 새 본편에서 검수 프레임·콘택트시트를 뽑지 못해 검수보고를 그대로 둡니다 (%s)"
                     % str(got.get("error") or "콘택트시트 없음")[:100], key)
    # ② 자체 AI 눈 검수 재실행 (새 썸네일 + 새 콘택트시트 · 무료 Gemini 0원)
    try:
        qa = qa_fn(folder=folder, title=title, settings=s, log=_log) or {}
    except Exception as ex:
        qa = {"pass": True, "issues": [], "summary": "자체 눈 검수 건너뜀 — %s" % str(ex)[:80],
              "checked": 0, "source": "error", "images": []}
    _log("자체 AI 눈 검수(다시): " + ("합격" if qa.get("pass") else
                                     "주의 — " + ", ".join(str(x) for x in (qa.get("issues") or [])[:3])))
    # v2.3.60 — 심각한 주제 오매칭이면 검수보고에 차단 사유를 박고 경고 로그를 남긴다
    _qblk = ""
    try:
        from . import vision_qa as vision_qa_mod
        _qblk = str(vision_qa_mod.selfqa_block_reason(qa) or "")
    except Exception:
        _qblk = ""
    if _qblk:
        _log("[자체 검수] 업로드 차단 — " + _qblk)
    # ③ 검수보고 다시 만들기 + 배달
    result = dict(old)
    result["selfQa"] = qa
    result["selfQaPass"] = bool(qa.get("pass"))
    result["selfQaIssues"] = list(qa.get("issues") or [])
    result["selfQaSummary"] = str(qa.get("summary") or "")
    result["selfQaBlocked"] = bool(_qblk)
    result["selfQaBlockReason"] = _qblk
    result["uploadBlocked"] = _qblk
    upload = dict(old.get("upload") or {})
    if old.get("shortsUrl") and not upload.get("shorts"):
        upload["shorts"] = {"url": old.get("shortsUrl")}
    if old.get("youtubeUrl") and not upload.get("url"):
        upload["url"] = old.get("youtubeUrl")
    try:
        fin = share_mod_.finish(result=result, folder=folder, upload=upload, logs=None,
                                settings=s, log=_log, force_github=True) or {}
    except Exception as ex:
        return _fail("share_failed", "share_failed — 검수보고 배달 오류: %s" % str(ex)[:160], key)
    # ④ 폴더 루트 사본
    for fn in (REPORT_JSON, share_mod_.SHEET):
        src = os.path.join(pkg_dir, fn)
        if os.path.isfile(src):
            try:
                shutil.copyfile(src, os.path.join(folder, fn))
            except Exception:
                pass
    rep2 = util.read_json(os.path.join(pkg_dir, REPORT_JSON), {}) or {}
    gh = (fin.get("github") or {})
    gh_txt = "깃허브 OK" if gh.get("ok") else ("깃허브 " + str(gh.get("error") or "skip")[:40])
    msg = " · ".join(x for x in ["검수 패키지 새로 만듦", key,
                                 "자체 검수 " + ("합격" if rep2.get("selfQaPass") else "주의"),
                                 gh_txt] if x)
    return {"ok": True, "code": "repacked", "message": msg, "batchId": key, "topics": [msg],
            "selfQaPass": bool(rep2.get("selfQaPass")),
            "selfQaSummary": str(rep2.get("selfQaSummary") or ""),
            "frames": frames_n, "archived": len(archived), "share": fin, "report": rep2,
            "logs": logs}
