# -*- coding: utf-8 -*-
"""v2.3.2 완성 영상 자동 검수 배달 — 만든 영상을 로이가 직접 볼 수 있게..

성재님: "히스토리 만든영상을 네가 볼수없나" → "그래" · "업데이트하고 네가 봐봐"

왜 필요한가
  히스토리메이커는 지금까지 완성본을 이 PC(`영상\날짜_제목\`)에만 두었다.
  그래서 로이는 영상이 어떻게 나왔는지(그림·자막·구성·대본)를 볼 수 없었고,
  성재님이 화면을 찍어 보내야만 확인할 수 있었다.

무엇을 하나 (영상 1편이 완성될 때마다 자동 · 0원)
  1) 검수 패키지를 만든다 — 15초 간격 핵심 프레임(8~12장) + 한 장에 모은 콘택트시트
     + 썸네일 + 대본 + 자막 + 유튜브 메타 + 검수보고(JSON/MD) + 제작로그(경고·오류)
  2) 배달한다 — 세 갈래 중 되는 것을 전부 (하나가 막혀도 나머지는 그대로 간다)
     ㉠ 원드라이브·구글드라이브 '동기화 폴더'  … 설정 0. PC 에 원드라이브가 깔려 있으면 바로 동작
        `%OneDrive%\\히스토리메이커_완성영상\\<편>` → 클라우드로 올라가 로이가 내려받아 본다
     ㉡ GitHub `cmd` 브랜치 `sync/history_previews/<편>/`  … 깃허브 토큰을 한 번 넣으면 동작
        raw.githubusercontent.com 주소라 로이가 인증 없이 바로 읽는다 (JPG·JSON·TXT 만, MP4 제외)
     ㉢ 실패해도 이 PC 의 `영상\<편>\검수\` 에 그대로 남는다 (나중에 다시 보낼 수 있다)
  3) `.remote_state.json` 에 최근 20편의 제목·길이·유튜브 주소·배달 결과를 남긴다

원칙
  · 영상 제작·업로드를 절대 막지 않는다 — 배달은 별도 스레드, 모든 예외는 삼키고 로그만 남긴다
  · 유료 API·피클 크레딧 0원 (urllib + ffmpeg 만)
  · 큰 MP4 는 올리지 않는다 — GitHub 용량·회선 부담 없이 '보이는 것'만 보낸다
    (원드라이브 쪽에는 이미 만든 쇼츠 예고편 MP4 하나만, 20MB 이하일 때)
  · 처음 켤 때(v2.3.2 첫 실행) 이미 만들어 둔 최근 2~3편도 한 번 올려서,
    성재님이 다시 만들지 않아도 로이가 바로 볼 수 있게 한다
"""
import base64
import json
import math
import os
import re
import shutil
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import util
from . import story as story_mod

MARK_DIR = "히스토리메이커_완성영상"          # 배달 폴더 이름 (동기화 폴더 안)
STATE_FILE = ".remote_state.json"             # 최근 편 기록 (이 PC 에만 · 배포 ZIP 제외)
DONE_FILE = ".share_done.json"                # 백필 1회 기록

FRAME_EVERY = 15          # 초마다 한 장
FRAME_MIN, FRAME_MAX = 8, 12
FRAME_W = 1280            # 프레임 가로 (읽기 좋고 용량은 작게)
SHEET_TILE = 480          # 콘택트시트 한 칸

GH_API = "https://api.github.com"
DEFAULT_REPO = "lsj1266/history-maker"
DEFAULT_BRANCH = "cmd"
GH_PREFIX = "sync/history_previews"
RAW_HEAD = "https://raw.githubusercontent.com/%s/%s/%s"

STATE_MAX = 20            # .remote_state.json 에 남길 편수
KEEP = 10                 # 동기화 폴더에 남길 최근 편수 (패키지는 1~2MB라 작다)
MAX_GH_BYTES = 3 * 1024 * 1024     # GitHub 에 올릴 파일 하나의 상한 (프레임·JSON 뿐)
MAX_MOVIE_MB = 20         # 동기화 폴더에 같이 넣을 예고편 MP4 상한
LOG_TAIL = 60             # 제작로그에서 담을 줄 수
TIMEOUT = 25
UA = "HistoryMaker-Share/2.3 (personal history documentary tool; python-urllib)"

REPORT_JSON = "검수보고.json"
REPORT_MD = "검수보고.md"
FAIL_MD = "실패보고.md"           # v2.3.6 — 영상이 안 만들어진 건의 이유
FAIL_PREFIX = "sync/history_failures"
SCRIPT_TXT = "대본.md"
META_TXT = "유튜브_제목설명.txt"
SUB_SRT = "자막.srt"
THUMB = "썸네일.png"
SHEET = "콘택트시트.jpg"
SHORTS_MP4 = "쇼츠_예고편.mp4"
LOG_TXT = "제작로그.txt"

# 로그에서 '사람이 봐야 할 줄'만 골라내는 표시
WARN_MARKS = ("실패", "오류", "경고", "건너", "대체", "없습니다", "못했", "못 합", "!", "⚠", "✗")

_LOCK = threading.Lock()
# v2.3.13 — 같은 브랜치(cmd)에 검수 패키지와 상태 보고가 동시에 올라가면
#   한쪽 PATCH 가 422(브랜치가 바뀜)로 실패한다. 한 프로세스 안에서는 순서를 지킨다.
PUSH_LOCK = threading.Lock()
_LAST = {"at": "", "ok": False, "summary": "", "id": ""}
_ROOTS = {"at": 0.0, "roots": None}      # sync_roots 60초 기억


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _stamp():
    return time.strftime("%Y%m%d-%H%M%S")


def _log(log, msg):
    if log:
        try:
            log(msg)
        except Exception:
            pass


# ================================================================== 이름/경로
def safe_id(stamp, title, limit=40):
    """배달 폴더 이름 — `20261214-0937_제목` (윈도우에서 못 쓰는 글자는 지운다)."""
    return "%s_%s" % (stamp, util.safe_name(title, limit)) if title else "%s_영상" % stamp


def slug(stamp, seed=""):
    """GitHub 경로용 — 한글·공백 없이 URL 에 그대로 써도 되는 이름."""
    st = re.sub(r"[^0-9A-Za-z]", "", str(stamp or ""))[:14] or time.strftime("%Y%m%d%H%M%S")
    h = util.sha1_text("%s|%s" % (stamp, seed))[:6]
    return "%s_%s" % (st, h)


def mark_root(sync_root, mark=MARK_DIR):
    return os.path.join(sync_root, mark)


def package_dir(root, pid):
    return os.path.join(root, MARK_DIR, pid)


# ================================================================== 프레임 계획
def frames_plan(dur, every=FRAME_EVERY, lo=FRAME_MIN, hi=FRAME_MAX):
    """영상 길이 → 캡처 시각 목록 [(번호, 초)] — 8~12장, 고르게.

    15초마다 잡되 너무 많아지면 12장으로 줄이고(고르게), 짧은 영상은 8장을 채운다.
    """
    try:
        dur = float(dur or 0)
    except Exception:
        return []
    if dur <= 1.0:
        return []
    n = int(dur // max(1, int(every))) + 1
    n = max(int(lo), min(int(hi), n))
    n = max(1, min(n, int(dur)))          # 1초에 한 장보다 촘촘할 수는 없다
    step = dur / float(n)
    out = []
    for i in range(n):
        sec = round(step * (i + 0.5), 2)
        sec = max(0.0, min(sec, dur - 0.3))
        out.append((i + 1, sec))
    return out


def ts_label(sec):
    """초 → `M:SS` (검수보고에 사람이 읽는 시각)."""
    try:
        sec = max(0, int(float(sec)))
    except Exception:
        sec = 0
    return "%d:%02d" % (sec // 60, sec % 60)


def frame_name(no):
    return "frame_%02d.jpg" % int(no)


def frame_args(ffmpeg, video, seconds, out_path, width=FRAME_W):
    """ffmpeg 한 장 캡처 — `-ss`를 입력 앞에 두어 빠르게(키프레임 탐색)."""
    return [ffmpeg, "-v", "error", "-y", "-ss", "%.2f" % max(0.0, float(seconds)),
            "-i", video, "-frames:v", "1", "-vf", "scale=%d:-2" % int(width),
            "-q:v", "4", out_path]


def sheet_args(ffmpeg, pattern, out_path, count, cols=4, tile=SHEET_TILE):
    """콘택트시트 — 프레임을 한 장에 모아 로이가 한 번에 본다 (실패해도 무해)."""
    count = max(1, int(count))
    cols = max(1, min(int(cols), count))
    rows = max(1, int(math.ceil(count / float(cols))))
    return [ffmpeg, "-v", "error", "-y", "-start_number", "1", "-i", pattern,
            "-frames:v", "1",
            "-vf", "scale=%d:-2,tile=%dx%d:padding=4:margin=4:color=0x111111" % (tile, cols, rows),
            out_path]


def extract_frames(video, work_dir, dur=None, runner=None, ffmpeg=None, log=None,
                   every=FRAME_EVERY, lo=FRAME_MIN, hi=FRAME_MAX):
    """완성본 → 검수용 프레임 + 콘택트시트. {ok, frames:[{file,t,label}], sheet, error}"""
    if runner is None:
        runner = util.run
    out = {"ok": False, "frames": [], "sheet": "", "error": ""}
    if not video or not os.path.isfile(video):
        out["error"] = "영상 파일이 없습니다"
        return out
    try:
        util.ensure_dir(work_dir)
    except Exception as ex:
        out["error"] = str(ex)[:120]
        return out
    if not dur:
        try:
            dur = util.probe_duration(video, "ffprobe") or 0
        except Exception:
            dur = 0
    plan = frames_plan(dur, every=every, lo=lo, hi=hi)
    if not plan:
        out["error"] = "영상 길이를 알 수 없어 프레임을 잡지 못했습니다"
        return out
    if not ffmpeg:
        try:
            ffmpeg = util.find_ffmpeg(log)[0]
        except Exception as ex:
            out["error"] = "ffmpeg 없음: %s" % str(ex)[:100]
            return out
    for no, sec in plan:
        path = os.path.join(work_dir, frame_name(no))
        try:
            args = frame_args(ffmpeg, video, sec, path)
            if runner is util.run:
                runner(args, timeout=180)
            else:
                runner(args)
            if os.path.isfile(path) and os.path.getsize(path) > 0:
                out["frames"].append({"file": frame_name(no), "t": sec, "label": ts_label(sec)})
        except Exception as ex:
            _log(log, "검수 프레임 %s 실패: %s" % (frame_name(no), str(ex)[:90]))
    if not out["frames"]:
        out["error"] = "프레임을 한 장도 만들지 못했습니다"
        return out
    out["ok"] = True
    # 콘택트시트 (한 장에 모아 보기) — 실패해도 프레임은 그대로 쓴다
    sheet = os.path.join(work_dir, SHEET)
    try:
        pattern = os.path.join(work_dir, "frame_%02d.jpg")
        args = sheet_args(ffmpeg, pattern, sheet, len(out["frames"]))
        if runner is util.run:
            runner(args, timeout=180)
        else:
            runner(args)
        if os.path.isfile(sheet) and os.path.getsize(sheet) > 0:
            out["sheet"] = SHEET
    except Exception as ex:
        _log(log, "콘택트시트는 건너뜁니다: %s" % str(ex)[:80])
    return out


# ================================================================== 동기화 폴더 찾기
def sync_roots(env=None, isdir=None, listdir=None):
    """이 PC 에서 '클라우드로 자동으로 올라가는 폴더' 후보를 찾는다.

    윈도우 기본값을 쓴다 — 실제로는 존재하는 폴더만 돌려준다.
      · 원드라이브: %OneDrive% · %OneDriveConsumer% · %OneDriveCommercial%
                    %USERPROFILE%\\OneDrive · OneDrive - 회사이름
      · 구글 드라이브(데스크톱): %USERPROFILE%\\Google Drive · 내 드라이브 · G:\\내 드라이브
    반환: [{"kind": "onedrive"|"gdrive", "root": 절대경로, "label": "원드라이브"}, …]

    실제 환경으로 부를 때는 60초 동안 결과를 기억한다 — 화면 상태를 자주 읽어도 폴더를
    매번 훑지 않게(홈 폴더가 큰 PC 에서 느려지지 않게).
    """
    if env is None and isdir is None and listdir is None:
        now = time.time()
        if _ROOTS["roots"] is not None and now - _ROOTS["at"] < 60:
            return [dict(r) for r in _ROOTS["roots"]]
        roots = _scan_roots({}, os.path.isdir, os.listdir)
        _ROOTS["at"], _ROOTS["roots"] = now, roots
        return [dict(r) for r in roots]
    return _scan_roots(env, isdir, listdir)


def _scan_roots(env, isdir, listdir):
    env = dict(os.environ if env is None else env)
    isdir = isdir or (lambda p: os.path.isdir(p))
    listdir = listdir or (lambda p: os.listdir(p))

    def expand(p):
        return os.path.expandvars(str(p or "")).strip().rstrip("\\/")

    kind_label = {"onedrive": "원드라이브", "gdrive": "구글 드라이브"}
    found, seen = [], set()

    def push(kind, path, label=""):
        p = expand(path)
        if not p or len(p) < 4:
            return
        norm = os.path.normcase(os.path.abspath(p))
        if norm in seen:
            return
        try:
            if not isdir(p):
                return
        except Exception:
            return
        seen.add(norm)
        found.append({"kind": kind, "root": p, "label": label or kind_label.get(kind, kind)})

    # 1) 환경변수 (원드라이브 설치 시 윈도우가 넣어 준다)
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        v = env.get(k)
        if v:
            push("onedrive", v, "원드라이브")
    # 2) 사용자 폴더 안
    home = env.get("USERPROFILE") or (
        (env.get("HOMEDRIVE", "") + env.get("HOMEPATH", "")) if env.get("HOMEDRIVE") else "")
    home = expand(home)
    if home:
        for sub in ("OneDrive", "OneDrive - Personal", "내 드라이브", "Google Drive", "GoogleDrive"):
            push("onedrive" if "OneDrive" in sub else "gdrive", os.path.join(home, sub))
        try:
            for name in listdir(home):
                n = str(name)
                if n.lower().startswith("onedrive"):
                    push("onedrive", os.path.join(home, n), "원드라이브")
                elif n.lower() in ("google drive", "googledrive"):
                    push("gdrive", os.path.join(home, n), "구글 드라이브")
        except Exception:
            pass
    # 3) 구글 드라이브 데스크톱의 가상 드라이브 문자
    for drive in ("G:", "H:", "I:"):
        for sub in ("내 드라이브", "My Drive", "Google Drive"):
            push("gdrive", "%s\\%s" % (drive, sub), "구글 드라이브")
    return found


# ================================================================== 검수보고
def _mode_label(mode):
    try:
        from . import story as story_mod
        return story_mod.MODE_LABEL.get(story_mod.normalize_mode(mode), "")
    except Exception:
        return ""


MONEYCHECK_MODE_LABEL = "머니체크 TV (생활경제 실사·도해 · 0원)"
TYL_VOICE_NAMES = {"tc_5feb2085cca1a479e73bac37": "Yongsik"}


def _is_moneycheck_report(result, meta, hashtags=None):
    """v2.3.92 — 이 검수보고가 머니체크 TV 편인가(채널 이름 또는 해시태그 #머니체크TV)."""
    try:
        chn = str((result or {}).get("channelName") or (meta or {}).get("channelName") or "")
        if "머니체크" in chn.replace(" ", ""):
            return True
        for h in (hashtags or (result or {}).get("hashtags") or (meta or {}).get("hashtags") or []):
            if "머니체크" in str(h):
                return True
    except Exception:
        pass
    return False


def _voice_setting_text(rep):
    """v2.3.92 — 검수보고 '화질 설정' 성우 칸 — 실제로 쓴 엔진·목소리를 적는다.

    전에는 저장 설정의 voice(edge-tts 기본 ko-KR-InJoonNeural)를 그대로 찍어 Typecast Yongsik·
    Gemini Charon 으로 만든 편에도 'typecast(ko-KR-InJoonNeural)' 잔재가 남았다.
    """
    r = rep or {}
    s = r.get("settings") or {}
    combos = r.get("voiceCombos") or []
    if len(combos) == 1 and isinstance(combos[0], dict):
        c = combos[0]
        eng = str(c.get("engine") or "").strip().lower()
        voice = str(c.get("voice") or "").strip()
        if eng == "gemini":
            return "gemini(%s)" % (voice if voice and not voice.startswith("gemini") else
                                    (s.get("geminiVoice") or "Charon"))
        if eng == "typecast":
            return "typecast(%s)" % (TYL_VOICE_NAMES.get(voice, voice or s.get("typecastVoice") or "Yongsik"))
        if eng:
            return "%s(%s)" % (eng, voice or c.get("model") or "")
    av = str(r.get("actualVoiceEngine") or s.get("voiceEngine") or "").strip().lower()
    if av == "gemini":
        return "gemini(%s)" % (s.get("geminiVoice") or "Charon")
    if av == "typecast":
        return "typecast(%s)" % (TYL_VOICE_NAMES.get(str(s.get("typecastVoiceId") or ""),
                                                       s.get("typecastVoice") or "Yongsik"))
    if av in ("edge", "edge-tts", "free"):
        return "edge-tts(%s)" % (s.get("voice") or "-")
    return "%s(%s)" % (s.get("voiceEngine", "-"), s.get("voice", "-"))


def _narration_text(rep_script):
    try:
        from . import script as script_mod
        return script_mod.report_text(rep_script.get("narrationCheck") or {})
    except Exception:
        return ""


def _motion_info(result, meta=None, logs=None):
    """검수보고용 '움직이는 장면' 정보 (v2.3.11).

    성재님: "ai로만든그림이 움직여야지". 그런데 완성 보고에는 움직임이 0초였는지
    아무 데도 적혀 있지 않았다(백제 편: 정지 그림만 9분). 이제 초·클립 수·안내를 같이 보낸다.
    """
    result = result or {}
    meta = meta or {}
    known = ("motionSeconds" in result) or ("motionSeconds" in meta)
    sec = result.get("motionSeconds", meta.get("motionSeconds"))
    try:
        sec = round(float(sec or 0.0), 1)
    except Exception:
        sec = 0.0
    if not known:
        # 이 필드가 없던 판(v2.3.10 이전)의 영상 — 짐작해서 경고하지 않는다
        return {"seconds": 0.0, "freeClips": 0, "freeErrors": [], "openingSeconds": 0.0,
                "note": "움직임 기록 없음(이전 판 영상)", "known": False, "ok": True}
    try:
        free_clips = int(result.get("motionFreeClips") or 0)
    except Exception:
        free_clips = 0
    opening_sec = 0.0
    if result.get("opening"):
        opening_sec = round(sec - free_clips * 5.0, 1) if sec > free_clips * 5.0 else 7.0
    if sec <= 0:
        note = ("움직이는 장면 0초 — 정지 그림 + 느린 줌만 들어갔습니다. "
                "설정 ②의 '오프닝 움직이는 영상'(1컷)을 켜면 첫 장면이 AI로 움직입니다.")
    else:
        note = "움직이는 장면 약 %.0f초 (무료 AI 클립 %d장%s)" % (
            sec, free_clips, (" + 오프닝" if opening_sec else ""))
    return {"seconds": sec, "freeClips": free_clips,
            "freeErrors": [str(x)[:120] for x in (result.get("motionFreeErrors") or [])][:3],
            "openingSeconds": opening_sec, "note": note,
            "known": True, "ok": sec > 0}


def _warnings(lines):
    out = []
    for ln in lines or []:
        s = str(ln or "").strip()
        if not s:
            continue
        if any(m in s for m in WARN_MARKS):
            out.append(s)
    # 중복 제거 + 너무 많으면 뒤쪽(최근) 위주로
    uniq = []
    for s in out:
        if s not in uniq:
            uniq.append(s)
    return uniq[-30:]


def _settings_snapshot(settings):
    """키는 절대 담지 않는다 — 화질 판단에 필요한 값만."""
    s = settings or {}
    keep = ("mode", "storyPreset", "imageEngine", "imageFallback", "veoOpening", "openingClips",
            "voiceEngine", "voice", "rate", "pitch", "bgmVolume", "sceneSec", "storySubs",
            "autoComment", "hfMotion", "hfPreferred",
            "explainImageEngine", "paidExplainCount", "typecastVoiceId", "typecastModel",
            "typecastTempo", "typecastEmotion")
    snap = {k: s.get(k) for k in keep if k in s}
    snap["hf"] = bool(s.get("hfToken"))
    snap["paidImage"] = bool(s.get("paidGeminiKey"))
    snap["eleven"] = bool(s.get("elevenKey"))
    return snap


def _file_info(folder, name):
    if not folder or not name:
        return {"name": "", "bytes": 0}
    p = os.path.join(folder, name)
    try:
        return {"name": name, "bytes": os.path.getsize(p)}
    except Exception:
        return {"name": name, "bytes": 0}


def _pick_from_folder(folder):
    """폴더 하나에서 '본편' 을 찾는다 (백필·재전송용)."""
    if not folder or not os.path.isdir(folder):
        return ""
    direct = os.path.join(folder, "본편.mp4")
    if os.path.isfile(direct):
        return direct
    best, size = "", 0
    try:
        for name in os.listdir(folder):
            if not name.lower().endswith(".mp4"):
                continue
            if "쇼츠" in name or "shorts" in name.lower():
                continue
            p = os.path.join(folder, name)
            try:
                sz = os.path.getsize(p)
            except Exception:
                sz = 0
            if sz > size:
                best, size = p, sz
    except Exception:
        pass
    return best


def build_report(result=None, folder=None, upload=None, logs=None, settings=None,
                 probe=None, extra=None, pid=None):
    """검수보고(dict) — 완성 직후(result) 또는 예전 폴더(folder) 어느 쪽에서도 만든다."""
    result = dict(result or {})
    folder = folder or result.get("folder") or ""
    probe = probe or (lambda p: util.probe_duration(p))
    meta = util.read_json(os.path.join(folder, "메타.json"), {}) if folder else {}
    if not isinstance(meta, dict):
        meta = {}
    work = util.read_json(os.path.join(folder, "작업상태.json"), {}) if folder else {}
    if not isinstance(work, dict):
        work = {}
    video_path = ""
    if folder:
        video_path = _pick_from_folder(folder) or ""
    dur = result.get("duration") or meta.get("duration") or 0
    if not dur and video_path:
        try:
            dur = int(round(probe(video_path) or 0))
        except Exception:
            dur = 0
    title = str(result.get("title") or meta.get("title") or
                (os.path.basename(folder.rstrip("\\/")) if folder else "") or "영상")
    mode = result.get("mode") or meta.get("mode") or (settings or {}).get("mode") or ""
    scenes = result.get("scenes") or len(work.get("scenes") or []) or 0
    # v2.3.3 — 대본 글자 수: 결과에 없으면(폴더에서 다시 만드는 경로) 작업상태·대본.md에서 센다.
    #  전에는 여기가 항상 0이라 검수보고에 "대본 0자"로 적혔다.
    chars = result.get("chars") or 0
    if not chars:
        try:
            chars = sum(len(str(s.get("text") or "")) for s in (work.get("scenes") or []))
        except Exception:
            chars = 0
    script_text = str(result.get("script") or "")
    if not script_text and folder:
        p = os.path.join(folder, SCRIPT_TXT)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    script_text = f.read()
            except Exception:
                script_text = ""
    if not chars and script_text:
        # '[장면: …]' 마커·제목 줄을 뺀 내레이션 글자 수
        body = [ln for ln in script_text.splitlines()
                if ln.strip() and not ln.strip().startswith(("#", "[장면", "(후킹)"))]
        chars = sum(len(ln.strip()) for ln in body)
    # 자막 파일이 실제로 있는지 (모드·설정과 무관하게 폴더에 남은 사실을 본다)
    sub_rel = str(result.get("subtitle") or "")
    if not sub_rel and folder:
        for cand in (os.path.join("자막", SUB_SRT), SUB_SRT):
            if os.path.isfile(os.path.join(folder, cand)):
                sub_rel = cand.replace(os.sep, "/")
                break
    subs_on = bool(result.get("subsOn")) or bool(sub_rel)
    # v2.3.11 — 왜 '자막이 없다'고 보이는지 검수보고에 바로 읽히게 적는다.
    #   역사 다큐는 무자막 모드이고 화면에는 챕터 카드만 얹힌다(로그가 그걸 '하단 자막'이라 불러 혼동).
    card_n = result.get("chapterCards")
    if card_n is None:
        card_n = len(result.get("chapters") or meta.get("chapters") or [])
    try:
        card_n = int(card_n or 0)
    except Exception:
        card_n = 0
    if subs_on:
        subs_note = "하단 자막 %s · 챕터 카드 %d장" % (sub_rel or "자막.srt", card_n)
    elif story_mod.is_text_mode(mode):
        subs_note = "하단 자막 없음(자막 파일을 만들지 못함) · 챕터 카드 %d장" % card_n
    else:
        subs_note = "무자막 모드(%s) — 화면 왼쪽 아래 챕터 카드 %d장만 얹었습니다" % (
            story_mod.MODE_SHORT.get(story_mod.normalize_mode(mode), "역사 다큐"), card_n)
    motion = _motion_info(result, meta, logs)
    narration = result.get("narrationCheck") or {}
    up = upload or result.get("upload") or {}
    if not isinstance(up, dict):
        up = {}
    title_url = ""
    for k in ("url", "youtubeUrl"):
        if up.get(k):
            title_url = str(up[k])
            break
    if not logs and folder:
        # v2.3.3 — 폴더에 남긴 제작로그를 읽어 경고·로그 꼬리를 채운다
        p = os.path.join(folder, LOG_TXT)
        if os.path.isfile(p):
            try:
                with open(p, encoding="utf-8") as f:
                    logs = [ln.rstrip("\n") for ln in f.readlines() if ln.strip()][-200:]
            except Exception:
                logs = None
    shorts = up.get("shorts") if isinstance(up.get("shorts"), dict) else {}
    if pid is None:
        # 폴더 이름을 그대로 쓴다 — 같은 편을 다시 보내면 같은 자리에 덮어쓴다(중복 방지)
        base = os.path.basename(folder.rstrip("\\/")) if folder else ""
        pid = util.safe_name(base, 50) if base else safe_id(_stamp(), title)
    # v2.3.15 — 검수보고 고유 그림·성우·렌더 방식(품질 게이트 기록)
    qfile = util.read_json(os.path.join(folder, "제작품질.json"), {}) if folder else {}
    if not isinstance(qfile, dict):
        qfile = {}
    img_uni = {"total": 0, "unique": 0, "duplicates": 0, "duplicateScenes": []}
    if result.get("uniqueImageCount") is not None or result.get("duplicateImageCount") is not None:
        try:
            tot = int(result.get("totalSceneCount") or scenes or 0)
            dup = int(result.get("duplicateImageCount") or 0)
            uni = result.get("uniqueImageCount")
            uni = int(uni) if uni is not None else max(0, tot - dup)
            img_uni = {"total": tot, "unique": uni, "duplicates": dup,
                       "duplicateScenes": list(result.get("duplicateScenes") or [])}
        except Exception:
            pass
    elif folder:
        paths = []
        try:
            idir = os.path.join(folder, "images")
            names = sorted(n for n in os.listdir(idir) if re.match(r"scene_\d+\.jpg$", n))
            paths = [os.path.join(idir, n) for n in names]
        except Exception:
            paths = []
        if paths:
            try:
                from . import images as images_mod
                st = images_mod.uniqueness_stats(paths)
                img_uni = {"total": st["total"], "unique": st["unique"],
                           "duplicates": st["duplicates"],
                           "duplicateScenes": st.get("duplicateScenes") or []}
            except Exception:
                pass
    total_scene = int(result.get("totalSceneCount") or qfile.get("totalSceneCount")
                      or img_uni.get("total") or scenes or 0)
    if not img_uni.get("total") and total_scene:
        img_uni["total"] = total_scene
        img_uni["unique"] = max(0, total_scene - int(img_uni.get("duplicates") or 0))
    actual_voice = str(result.get("actualVoiceEngine") or qfile.get("actualVoiceEngine") or
                       (meta.get("actualVoiceEngine") if isinstance(meta, dict) else "") or "").strip()
    if not actual_voice:
        ve = str((settings or {}).get("voiceEngine") or "").strip().lower()
        actual_voice = {"gemini": "gemini", "elevenlabs": "elevenlabs", "free": "edge-tts",
                        "edge": "edge-tts"}.get(ve, ve or "unknown")
    # v2.3.54 — 유료 AI 설명 그림(Nano Banana 3) 장수·금액 (검수보고 paidAiCount · paidAiUsd · paidAiWon)
    _hc = result.get("healthCuts") if isinstance(result.get("healthCuts"), dict) else {}
    ai_expl = _hc.get("aiExplain") if isinstance(_hc.get("aiExplain"), dict) else {}
    if not ai_expl and isinstance(qfile.get("aiExplain"), dict):
        ai_expl = qfile.get("aiExplain") or {}

    def _num0(v, fl=False):
        try:
            return float(v or 0) if fl else int(float(v or 0))
        except Exception:
            return 0.0 if fl else 0

    # 세 곳(결과 · 제작품질.json · aiExplain) 중 가장 큰 값을 쓴다 — 한 곳이 0 으로 비어도 값이 살아나게
    paid_count = max(_num0(result.get("paidAiCount")), _num0(qfile.get("paidAiCount")),
                     _num0(ai_expl.get("paidGenerated")))
    paid_usd = max(_num0(result.get("paidAiUsd"), fl=True), _num0(qfile.get("paidAiUsd"), fl=True),
                   _num0(ai_expl.get("paidUsd"), fl=True))
    paid_won = max(_num0(result.get("paidAiWon")), _num0(qfile.get("paidAiWon")),
                   _num0(ai_expl.get("paidWon")))
    render_mode = str(result.get("renderMode") or qfile.get("renderMode") or "").strip()
    render_label = str(result.get("renderModeLabel") or qfile.get("renderModeLabel") or
                       ({"kenburns": "고급 렌더(떨림 없는 켄번즈 줌·크로스디졸브)",
                         "simple": "기본 렌더(정지 그림 이어 붙이기)"}.get(render_mode, "")))
    # v2.3.57(14) — 👁 0원 자체 AI 눈 검수 (썸네일 + 콘택트시트) 결과
    _selfqa = result.get("selfQa") if isinstance(result.get("selfQa"), dict) else None
    if not _selfqa and isinstance(qfile.get("selfQa"), dict):
        _selfqa = qfile.get("selfQa") or {}
    _selfqa = _selfqa or {}
    _sq_pass = bool(_selfqa.get("pass", result.get("selfQaPass", True)))
    _sq_issues = list(_selfqa.get("issues") or result.get("selfQaIssues") or [])
    _sq_summary = str(_selfqa.get("summary") or result.get("selfQaSummary") or "")
    # v2.3.90 — 🧮 시각 다양성(화면에 보이는 것 기준: 실사·도표·단순 글자 카드) — 눈속임 차단
    _vd0 = {}
    _qg0 = qfile.get("qualityGate") if isinstance(qfile.get("qualityGate"), dict) else {}
    _hc0 = result.get("healthCuts") if isinstance(result.get("healthCuts"), dict) else {}
    for _cand in (_qg0.get("visualDiversity"), _hc0.get("visualDiversity"), result.get("visualDiversity")):
        if isinstance(_cand, dict) and _cand.get("totalCuts"):
            _vd0 = _cand
            break
    if not _vd0 and _qg0.get("textCardCount") is not None:
        _vd0 = {k: _qg0.get(k) for k in ("realPhotoCount", "realPhotoUniqueCount", "chartCount",
                                         "textCardCount", "textCardRatio", "maxConsecutiveSameLayout",
                                         "maxConsecutiveTextCard")}
        _vd0["totalCuts"] = int(_qg0.get("totalCuts") or 0)
        _vd0["blocked"] = bool(_qg0.get("visualDiversityBlocked"))
        _vd0["reasons"] = list(_qg0.get("visualDiversityReasons") or [])
        _vd0["warnings"] = list(_qg0.get("visualDiversityWarnings") or [])
        _vd0["line"] = str(_qg0.get("visualDiversityLine") or "")
    # v2.3.92 — 머니체크 TV 편이면 '건강·운동 도표 (0원 스틱맨·도표 · 알고보면 TV)' 라벨 대신 채널 라벨
    _mc_report = _is_moneycheck_report(result, meta)
    _mode_label_txt = MONEYCHECK_MODE_LABEL if _mc_report else _mode_label(mode)
    rep = {
        "kind": "히스토리메이커 검수보고",
        "version": _version(),
        "id": pid,
        "created": _now(),
        "title": title,
        "titles": result.get("titles") or meta.get("titles") or [],
        "mode": mode,
        "modeLabel": _mode_label_txt,
        "preset": result.get("preset") or meta.get("preset") or "",
        "duration": int(dur or 0),
        "durationLabel": ts_label(dur),
        "scenes": int(scenes or 0),
        "chars": int(chars or 0),
        "charsPerMin": round((chars or 0) / max(1.0, (dur or 0) / 60.0), 0) if chars and dur else 0,
        "folder": folder,
        "video": os.path.basename(video_path) if video_path else "",
        "videoInfo": _file_info(folder, os.path.basename(video_path)) if video_path else {},
        "shorts": result.get("shorts") or "",
        "shortsSec": result.get("shortsSec") or 0,
        "thumbnail": (result.get("thumbnail") or
                      _first_existing(folder, ("썸네일.png", "썸네일_A.png", "썸네일.jpg"))),
        "subtitle": sub_rel,
        "subsOn": subs_on,
        "subsNote": subs_note,
        "chapterCards": card_n,
        "motion": motion,
        # v2.3.65 — 🤗 무료 Wan 2.2 움직임 클립 시도·성공·초 (HF ZeroGPU 시간 초과·실패면 0 으로 남는다)
        "hfVideoClipsAttempted": int(result.get("hfVideoClipsAttempted") or 0),
        "hfVideoClipsSucceeded": int(result.get("hfVideoClipsSucceeded") or int(motion.get("freeClips") or 0)),
        "hfVideoSeconds": float(result.get("hfVideoSeconds") or 0.0),
        # v2.3.65 — 장면 그림 우선(고밀도) · 지각 해시(dHash·aHash) 중복 점검 결과
        "imageLed": (_hc.get("imageLed") if isinstance(_hc.get("imageLed"), dict) else {}),
        "perceptualDuplicateCount": int(((qfile.get("qualityGate") or {}).get("perceptualDuplicateCount")) or
                                        result.get("perceptualDuplicateCount") or 0),
        "perceptualPairs": list(((qfile.get("qualityGate") or {}).get("perceptualPairs")) or
                                 result.get("perceptualPairs") or []),
        # v2.3.15 — 품질 게이트 기록(중복 그림 자동 차단/경고 · 실제 성우 · 렌더 방식)
        "uniqueImageCount": int(img_uni.get("unique") or 0),
        "totalSceneCount": total_scene,
        "duplicateImageCount": int(img_uni.get("duplicates") or 0),
        "duplicateImageScenes": img_uni.get("duplicateScenes") or [],
        "similarImageCount": int(((qfile.get("qualityGate") or {}).get("similarImageCount")) or 0),
        "similarImageScenes": ((qfile.get("qualityGate") or {}).get("similarImageScenes")) or [],
        "actualVoiceEngine": actual_voice,
        # v2.3.81 — 한 편 성우 혼합 자동 검사(문단별 엔진·모델·보이스) · 그림 밝기 가드
        "voiceMixOk": bool(result.get("voiceMixOk") if result.get("voiceMixOk") is not None
                           else ((qfile.get("qualityGate") or {}).get("voiceMixOk", True))),
        "voiceCombos": list(result.get("voiceCombos") or (qfile.get("qualityGate") or {}).get("voiceCombos") or []),
        "voiceSummary": str(result.get("voiceSummary") or (qfile.get("qualityGate") or {}).get("voiceSummaryLine") or ""),
        "brightnessMean": (result.get("brightnessMean") if result.get("brightnessMean") is not None
                           else (qfile.get("qualityGate") or {}).get("brightnessMean")),
        "brightnessMin": (result.get("brightnessMin") if result.get("brightnessMin") is not None
                          else (qfile.get("qualityGate") or {}).get("brightnessMin")),
        "darkSceneCount": int(result.get("darkSceneCount") or (qfile.get("qualityGate") or {}).get("darkSceneCount") or 0),
        "brightnessLine": str(result.get("brightnessLine") or (qfile.get("qualityGate") or {}).get("brightnessLine") or ""),
        "renderMode": render_mode,
        "renderModeLabel": render_label,
        # v2.3.54 — 핵심 원리 유료 AI 설명 그림(Nano Banana 3 · health+curiosity 전용)
        "paidAiCount": int(paid_count),
        "paidAiUsd": round(float(paid_usd), 4),
        "paidAiWon": int(paid_won),
        "aiExplain": ai_expl,
        # v2.3.56 — 자동 문지기(백지·단색 컷 · 중복 · 이전 편 재사용) 결과
        "blankFrameCount": int(((qfile.get("qualityGate") or {}).get("blankFrameCount")) or
                               result.get("blankFrameCount") or 0),
        "blankFrameCuts": ((qfile.get("qualityGate") or {}).get("blankFrameCuts")) or [],
        "mediaDuplicateCount": int(((qfile.get("qualityGate") or {}).get("mediaDuplicateCount")) or
                                    result.get("mediaDuplicateCount") or 0),
        "crossEpisodeReuseCount": int(((qfile.get("qualityGate") or {}).get("crossEpisodeReuseCount")) or
                                       result.get("crossEpisodeReuseCount") or 0),
        # v2.3.60 — 밑에 깔린 '실제 원본 그림'(해시/파일명) 기준 반복 지표 (렌더된 카드 PNG 아님)
        "uniqueSourceImageCount": int(((qfile.get("qualityGate") or {}).get("uniqueSourceImageCount")) or
                                      result.get("uniqueSourceImageCount") or 0),
        "repeatedSourceImageCount": int(((qfile.get("qualityGate") or {}).get("repeatedSourceImageCount")) or
                                        result.get("repeatedSourceImageCount") or 0),
        "maxConsecutiveSameSource": int(((qfile.get("qualityGate") or {}).get("maxConsecutiveSameSource")) or
                                        result.get("maxConsecutiveSameSource") or 0),
        "sourceImageSceneCount": int(((qfile.get("qualityGate") or {}).get("sourceImageSceneCount")) or
                                      result.get("sourceImageSceneCount") or 0),
        "sourceSceneCoverage": float(((qfile.get("qualityGate") or {}).get("sourceSceneCoverage")) or
                                     result.get("sourceSceneCoverage") or 0.0),
        "sourceImageBlocked": bool(((qfile.get("qualityGate") or {}).get("sourceImageBlocked")) or
                                   result.get("sourceImageBlocked") or False),
        "sourceImageReasons": list(((qfile.get("qualityGate") or {}).get("sourceImageReasons")) or []),
        # v2.3.72 — 엄격 품질 게이트(그림 커버리지·빈 글자 카드·연속 유사 구도·후반 30%) · 대사 동기화 오버레이
        "strictGateBlocked": bool(((qfile.get("qualityGate") or {}).get("strictGateBlocked")) or
                                  result.get("strictGateBlocked") or False),
        "strictGateReasons": list(((qfile.get("qualityGate") or {}).get("strictGateReasons")) or
                                  result.get("strictGateReasons") or []),
        "pictureSceneCount": int(((qfile.get("qualityGate") or {}).get("pictureSceneCount")) or
                                 result.get("pictureSceneCount") or 0),
        "pictureSceneRatio": float(((qfile.get("qualityGate") or {}).get("pictureSceneRatio")) or
                                   result.get("pictureSceneRatio") or 0.0),
        "blankCardCuts": int(((qfile.get("qualityGate") or {}).get("blankCardCuts")) or
                             result.get("blankCardCuts") or 0),
        "blankCardRatio": float(((qfile.get("qualityGate") or {}).get("blankCardRatio")) or
                                result.get("blankCardRatio") or 0.0),
        "similarRunMax": int(((qfile.get("qualityGate") or {}).get("similarRunMax")) or
                             result.get("similarRunMax") or 0),
        "tail30Coverage": float(((qfile.get("qualityGate") or {}).get("tail30Coverage")) or
                                result.get("tail30Coverage") or 0.0),
        # v2.3.90 — 시각 다양성(실사·도표·단순 글자 카드) — 글자 한 자만 다른 카드를 '고유 그림'으로 세지 않는다
        "realPhotoCount": int(_vd0.get("realPhotoCount") or 0),
        "realPhotoUniqueCount": int(_vd0.get("realPhotoUniqueCount") or 0),
        "chartCount": int(_vd0.get("chartCount") or 0),
        "textCardCount": int(_vd0.get("textCardCount") or 0),
        "textCardRatio": float(_vd0.get("textCardRatio") or 0.0),
        "maxConsecutiveSameLayout": int(_vd0.get("maxConsecutiveSameLayout") or 0),
        "maxConsecutiveTextCard": int(_vd0.get("maxConsecutiveTextCard") or 0),
        "visualDiversityTotalCuts": int(_vd0.get("totalCuts") or 0),
        "visualDiversityBlocked": bool(_vd0.get("blocked")),
        "visualDiversityReasons": list(_vd0.get("reasons") or []),
        "visualDiversityWarnings": list(_vd0.get("warnings") or []),
        "visualDiversityLine": str(_vd0.get("line") or ""),
        "motionOverlay": (_hc.get("motionOverlay") if isinstance(_hc.get("motionOverlay"), dict) else
                          (result.get("motionOverlay") if isinstance(result.get("motionOverlay"), dict) else {})),
        "narrationGraphics": (_hc.get("narrationGraphics") if isinstance(_hc.get("narrationGraphics"), dict) else
                              (result.get("narrationGraphics") if isinstance(result.get("narrationGraphics"), dict) else {})),
        "qualityGate": qfile.get("qualityGate") if isinstance(qfile.get("qualityGate"), dict) else None,
        # v2.3.57 — ④ 첫 15초 게이트 · ⑤ A/B 후보 3세트 · ③ 쇼츠 유입 · ⑪ 재생목록 · ⑩ 전개 구조
        "first15Gate": (result.get("first15Gate") or
                         ((qfile.get("qualityGate") or {}).get("first15Gate")) or {}),
        "abSets": result.get("abSets") or meta.get("abSets") or [],
        "shortsFunnel": result.get("shortsFunnel") or meta.get("shortsFunnel") or {},
        "playlistAuto": result.get("playlistAuto") or up.get("playlist") or {},
        "structure": result.get("structure") or "",
        # v2.3.57(14) — 0원 자체 AI 눈 검수 결과
        "selfQaPass": _sq_pass,
        "selfQaIssues": _sq_issues,
        "selfQaSummary": _sq_summary,
        "selfQa": _selfqa,
        # v2.3.60 — 심각한 주제 오매칭으로 자동 업로드를 막은 사유
        "selfQaBlocked": bool(result.get("selfQaBlocked") or
                              ((qfile.get("qualityGate") or {}).get("selfQaBlocked")) or False),
        "selfQaBlockReason": str(result.get("selfQaBlockReason") or
                                 ((qfile.get("qualityGate") or {}).get("selfQaBlockReason")) or ""),
        "uploadBlocked": str(result.get("uploadBlocked") or ""),
        "hashtags": result.get("hashtags") or meta.get("hashtags") or [],
        "chapters": result.get("chapters") or meta.get("chapters") or [],
        "upload": {k: up.get(k) for k in ("status", "action", "videoId", "url", "privacy",
                                          "publishAt", "error", "reason") if up.get(k)},
        "youtubeUrl": title_url,
        "shortsUrl": shorts.get("url") or "",
        "narration": narration,
        "narrationText": _narration_text({"narrationCheck": narration}),
        "script": script_text[:20000],
        "warnings": _warnings(logs),
        "logTail": [str(x)[:300] for x in (logs or [])[-LOG_TAIL:]],
        "settings": _settings_snapshot(dict((settings or {}), mode=mode,
                                             storyPreset=(result.get("preset") or
                                                          meta.get("preset") or
                                                          (settings or {}).get("storyPreset") or ""))),
    }
    if extra:
        rep.update({k: v for k, v in extra.items() if v not in (None, "")})
    # v2.3.15 — 같은 그림 중복은 검수보고 맨 위 경고로 남긴다
    if int(rep.get("duplicateImageCount") or 0) > 0:
        rep["warnings"] = (["[검수] 같은 그림이 %d장면에 중복 사용됨 (장면 %s)" % (
            int(rep.get("duplicateImageCount") or 0),
            ", ".join(str(x) for x in (rep.get("duplicateImageScenes") or [])[:8]) or "?")]
            + list(rep.get("warnings") or []))[:30]
    # v2.3.27 — 서로 다른 파일이지만 구도가 비슷한 그림(같은 화면 반복처럼 보임)도 경고로 남긴다
    if int(rep.get("similarImageCount") or 0) > 0:
        rep["warnings"] = (["[검수] 비슷한 구도의 그림 %d쌍 (장면 %s)" % (
            int(rep.get("similarImageCount") or 0),
            ", ".join(str(x) for x in (rep.get("similarImageScenes") or [])[:8]) or "?")]
            + list(rep.get("warnings") or []))[:30]
    # v2.3.11 — 움직임 0초는 '사람이 봐야 할 것'으로 맨 위에 남긴다
    if motion.get("known") and not motion.get("ok"):
        rep["warnings"] = (["[검수] " + str(motion.get("note"))] + list(rep.get("warnings") or []))[:30]
    # v2.3.57 — 첫 15초 이탈 방지 게이트 경고
    _f15 = rep.get("first15Gate") or {}
    if isinstance(_f15, dict) and _f15 and not _f15.get("ok"):
        rep["warnings"] = (["[첫 15초 게이트] " + " · ".join(_f15.get("issues") or [])]
                           + list(rep.get("warnings") or []))[:30]
    # v2.3.57(14) — 자체 AI 눈 검수 주의 항목 경고
    if not rep.get("selfQaPass", True):
        rep["warnings"] = (["[자체 검수] 주의 — " + ", ".join(
            str(x) for x in (rep.get("selfQaIssues") or [])[:3] or ["확인 필요"])]
            + list(rep.get("warnings") or []))[:30]
    # v2.3.60 — 자체 검수 주제 오매칭으로 자동 업로드 차단된 사유 / 원본 그림 반복 차단
    if rep.get("selfQaBlocked") or rep.get("uploadBlocked"):
        _why = str(rep.get("selfQaBlockReason") or rep.get("uploadBlocked") or "주제 오매칭")
        rep["warnings"] = (["[자체 검수] 업로드 차단 — " + _why] + list(rep.get("warnings") or []))[:30]
    if rep.get("sourceImageBlocked"):
        _sr = "[자동 문지기] 원본 그림 반복 — " + " · ".join(rep.get("sourceImageReasons") or [])
        rep["warnings"] = ([_sr] + list(rep.get("warnings") or []))[:30]
    # v2.3.72 — 엄격 품질 게이트 추단 사유(그림 커버리지·빈 글자 카드·연속 유사 구도·후반 30%)
    if rep.get("strictGateBlocked"):
        _sg = "[엄격 품질 게이트] 업로드 차단 — " + " · ".join(rep.get("strictGateReasons") or [])
        rep["warnings"] = ([_sg] + list(rep.get("warnings") or []))[:30]
        if not rep.get("uploadBlocked"):
            rep["uploadBlocked"] = "엄격 품질 게이트 — " + " · ".join(rep.get("strictGateReasons") or [])
    # v2.3.65 — 지각 해시(dHash·aHash)로 잡힌 '비슷하게 생긴 그림' 경고
    if int(rep.get("perceptualDuplicateCount") or 0) > 0:
        _pd = "[검수] 지각 해시 유사 그림 %d컷 (컷 %s)" % (
            int(rep.get("perceptualDuplicateCount") or 0),
            ", ".join(str(x.get("cut")) for x in (rep.get("perceptualPairs") or [])[:8]) or "?")
        rep["warnings"] = ([_pd] + list(rep.get("warnings") or []))[:30]
    # v2.3.90 — 시각 다양성: 단순 글자 카드 비율·실사 장수 경고/차단
    if rep.get("visualDiversityBlocked"):
        _vdm = "[시각 다양성] 업로드 차단 — " + " · ".join(rep.get("visualDiversityReasons") or [])
        rep["warnings"] = ([_vdm] + list(rep.get("warnings") or []))[:30]
        if not rep.get("uploadBlocked"):
            rep["uploadBlocked"] = "시각 다양성 — " + " · ".join(rep.get("visualDiversityReasons") or [])
    for _vw in (rep.get("visualDiversityWarnings") or []):
        rep["warnings"] = (["[시각 다양성] " + str(_vw)] + list(rep.get("warnings") or []))[:30]
    return rep


def _reuse_frames(prev_dir, work_dir):
    """지난번에 만든 패키지의 프레임을 그대로 다시 쓴다 (다시 인코딩하지 않는다)."""
    rep = util.read_json(os.path.join(prev_dir or "", REPORT_JSON), {})
    frames = (rep or {}).get("frames") or []
    if not frames:
        return None
    src = os.path.join(prev_dir, "frames")
    util.ensure_dir(work_dir)
    ok = []
    for fr in frames:
        name = fr.get("file") or ""
        p = os.path.join(src, name)
        if not name or not os.path.isfile(p):
            continue
        try:
            shutil.copy2(p, os.path.join(work_dir, name))
        except Exception:
            continue
        ok.append(fr)
    if not ok:
        return None
    out = {"ok": True, "frames": ok, "sheet": "", "error": ""}
    sheet = os.path.join(prev_dir, SHEET)
    if os.path.isfile(sheet):
        try:
            shutil.copy2(sheet, os.path.join(work_dir, SHEET))
            out["sheet"] = SHEET
        except Exception:
            pass
    return out


def _first_existing(folder, names):
    for n in names:
        if folder and os.path.isfile(os.path.join(folder, n)):
            return n
    return ""


def _version():
    try:
        from . import version as version_mod
        return version_mod.VERSION
    except Exception:
        return ""


def report_markdown(rep):
    """로이가 먼저 읽는 요약 — 제목·길이·자막·목소리·업로드·경고를 한눈에."""
    r = rep or {}
    L = []
    L.append("# 🎬 %s" % (r.get("title") or "제목 없음"))
    L.append("")
    L.append("- 만든 때: %s · 모드: %s%s · v%s" % (
        r.get("created", ""), r.get("modeLabel") or r.get("mode") or "-",
        ((" · " + r["preset"]) if (r.get("preset") and not str(r.get("modeLabel") or "").startswith("머니체크")) else ""),
        r.get("version", "")))
    L.append("- 길이: **%s** (%s초) · 장면 %s개 · 대본 %s자 (분당 %s자)" % (
        r.get("durationLabel", "0:00"), r.get("duration", 0), r.get("scenes", 0),
        r.get("chars", 0), r.get("charsPerMin", 0)))
    s = r.get("settings") or {}
    L.append("- 화질 설정: 그림=%s · 움직임=%s · 성우=%s · 자막=%s · BGM=%s" % (
        s.get("imageEngine", "-"), "HF 움직임" if s.get("hfMotion") else "정지+줌",
        _voice_setting_text(r),
        "켜짐" if r.get("subsOn") else "꺼짐", s.get("bgmVolume", "-")))
    L.append("- 고유 그림: %s장면 중 %s장 고유 · 중복 %s장면 · 실제 성우: %s · 렌더: %s" % (
        r.get("totalSceneCount", r.get("scenes", 0)), r.get("uniqueImageCount", 0),
        r.get("duplicateImageCount", 0), r.get("actualVoiceEngine", "-"),
        r.get("renderModeLabel") or r.get("renderMode") or "-"))
    # v2.3.90 — 🧮 시각 다양성(화면에 보이는 것 기준: 실사·도표·단순 글자 카드)
    if int(r.get("visualDiversityTotalCuts") or 0) > 0 or r.get("visualDiversityLine"):
        if r.get("visualDiversityLine"):
            L.append("- 시각 다양성: %s%s" % (r.get("visualDiversityLine"),
                                          " · ⚠ 표시" if r.get("visualDiversityBlocked") else ""))
        else:
            _tt = max(1, int(r.get("visualDiversityTotalCuts") or 0))
            L.append("- 시각 다양성: 실사 %s컷(%.0f%% · 고유 %s장) · 도표 %s컷(%.0f%%) · 단순 글자 카드 %s컷(%.0f%%) · 글자 카드 최대 연속 %s · 같은 레이아웃 최대 연속 %s%s" % (
                r.get("realPhotoCount", 0), float(r.get("realPhotoCount") or 0) / _tt * 100.0,
                r.get("realPhotoUniqueCount", 0), r.get("chartCount", 0),
                float(r.get("chartCount") or 0) / _tt * 100.0, r.get("textCardCount", 0),
                float(r.get("textCardRatio") or 0.0) * 100.0, r.get("maxConsecutiveTextCard", 0),
                r.get("maxConsecutiveSameLayout", 0),
                (" · ⚠ 차단: " + " · ".join(r.get("visualDiversityReasons") or []))
                if r.get("visualDiversityBlocked") else ""))
    # v2.3.81 — 한 편 성우 기록(혼합 검사) · 그림 밝기 가드
    if r.get("voiceSummary"):
        L.append("- 성우 기록: %s%s" % (r.get("voiceSummary"),
                                      " · ⚠ 성우 혼합" if r.get("voiceMixOk") is False else ""))
    if r.get("brightnessLine"):
        L.append("- 그림 밝기: %s%s" % (r.get("brightnessLine"),
                                      " · ⚠ 어두운 장면 남음" if int(r.get("darkSceneCount") or 0) > 0 else ""))
    if r.get("uniqueSourceImageCount") or r.get("repeatedSourceImageCount") or r.get("maxConsecutiveSameSource"):
        L.append("- 원본 그림(밑그림): %s장 고유 · 재사용 %s컷 · 최대 연속 %s · 그림 있는 장면 %s/%s%s" % (
            r.get("uniqueSourceImageCount", 0), r.get("repeatedSourceImageCount", 0),
            r.get("maxConsecutiveSameSource", 0), r.get("sourceImageSceneCount", 0),
            r.get("scenes", 0), " · ⚠ 반복 차단" if r.get("sourceImageBlocked") else ""))
    # v2.3.72 — 엄격 품질 게이트 지표 + 대사 동기화 모션 오버레이
    if r.get("pictureSceneRatio") or r.get("tail30Coverage") or r.get("strictGateBlocked"):
        L.append("- 엄격 품질 게이트: 그림 있는 장면 %.0f%%(%s/%s) · 빈 글자 카드 %.0f%%(%s컷) · 연속 유사 구도 %s컷 · 후반 30%% 그림 %.0f%%%s" % (
            float(r.get("pictureSceneRatio") or 0.0) * 100.0, r.get("pictureSceneCount", 0),
            r.get("scenes", 0), float(r.get("blankCardRatio") or 0.0) * 100.0,
            r.get("blankCardCuts", 0), r.get("similarRunMax", 0),
            float(r.get("tail30Coverage") or 0.0) * 100.0,
            (" · ⚠ " + " · ".join(r.get("strictGateReasons") or [])) if r.get("strictGateBlocked") else ""))
    _mo = r.get("motionOverlay") or {}
    if isinstance(_mo, dict) and int(_mo.get("cuts") or 0) > 0:
        L.append("- 대사 동기화 모션 오버레이: %s컷 · 비트 %s개 · %s (0원)" % (
            _mo.get("cuts", 0), _mo.get("beats", 0),
            ", ".join(str(x) for x in (_mo.get("types") or [])[:8]) or "-"))
    up = r.get("upload") or {}
    if r.get("youtubeUrl"):
        L.append("- 유튜브: %s (%s%s)" % (r["youtubeUrl"], up.get("privacy") or "",
                                       (" · " + up["publishAt"]) if up.get("publishAt") else ""))
    else:
        L.append("- 유튜브: %s" % (up.get("reason") or up.get("status") or "올리지 않음"))
    if r.get("shortsUrl"):
        L.append("- 쇼츠: %s" % r["shortsUrl"])
    nt = r.get("narrationText") or ""
    if nt:
        L.append("")
        L.append("## 목소리 점검")
        for line in str(nt).splitlines():
            if line.strip():
                L.append("- " + line.strip())
    ch = r.get("chapters") or []
    if ch:
        L.append("")
        L.append("## 구성 (챕터)")
        for c in ch[:14]:
            if isinstance(c, dict):
                L.append("- %s %s" % (c.get("time", ""), c.get("label", "")))
    if r.get("title" ) or r.get("titles"):
        L.append("")
        L.append("## 제목안")
        for i, t in enumerate((r.get("titles") or [])[:4], 1):
            L.append("%d. %s" % (i, t))
    w = r.get("warnings") or []
    L.append("")
    L.append("## 제작 중 경고·오류 %d줄" % len(w))
    if w:
        for x in w[-12:]:
            L.append("- " + x)
    else:
        L.append("- 없음")
    fr = r.get("frames") or []
    if fr:
        L.append("")
        L.append("## 프레임 (%d장 · 15초 간격)" % len(fr))
        L.append(", ".join("%s=%s" % (f.get("file", ""), f.get("label", "")) for f in fr))
    L.append("")
    L.append("_파일: %s · %s · %s · %s · 프레임 %s장_%s" % (
        REPORT_JSON, SCRIPT_TXT, META_TXT, SUB_SRT, len(fr),
        (" · " + SHEET) if r.get("sheet") else ""))
    return "\n".join(L) + "\n"


# ================================================================== 파일 모으기
def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except Exception:
        return b""


def collect_files(rep, folder, work_dir, runner=None, log=None, with_movie=True,
                  prev_dir=None):
    """검수 패키지 파일 {상대이름: bytes} + 프레임 추출 결과.

    work_dir 안에 프레임·콘택트시트를 새로 만들고, 나머지는 완성 폴더에서 복사한다.
    prev_dir(지난번 패키지)에 프레임이 이미 있으면 다시 인코딩하지 않고 그대로 쓴다.
    """
    runner = runner or util.run
    video = _pick_from_folder(folder)
    ffmpeg = ""
    if video and not rep.get("duration"):
        try:
            ffmpeg, ffprobe = util.find_ffmpeg(None)
            dur = int(round(util.probe_duration(video, ffprobe) or 0))
            if dur > 0:
                rep["duration"] = dur
                rep["durationLabel"] = ts_label(dur)
        except Exception as ex:
            _log(log, "영상 길이를 읽지 못했습니다: %s" % str(ex)[:100])
    got = None
    if prev_dir:
        got = _reuse_frames(prev_dir, work_dir)
    if not got:
        got = extract_frames(video, work_dir, dur=rep.get("duration"), runner=runner,
                            ffmpeg=ffmpeg or None, log=log)
    rep["frames"] = got.get("frames") or []
    rep["sheet"] = got.get("sheet") or ""
    files = {}
    # 1) 보고서 2종 (프레임 목록이 확정된 뒤에 만든다)
    files[REPORT_JSON] = json.dumps(rep, ensure_ascii=False, indent=2).encode("utf-8")
    files[REPORT_MD] = report_markdown(rep).encode("utf-8")
    # 2) 완성 폴더의 원문
    for name in (SCRIPT_TXT, META_TXT):
        p = os.path.join(folder, name) if folder else ""
        if p and os.path.isfile(p):
            files[name] = _read(p)
    sub = os.path.join(folder, "자막", SUB_SRT) if folder else ""
    if sub and os.path.isfile(sub):
        files[SUB_SRT] = _read(sub)
    thumb = rep.get("thumbnail") or ""
    if thumb and folder:
        p = os.path.join(folder, thumb)
        if os.path.isfile(p):
            files[thumb] = _read(p)
    # 3) 제작로그 — v2.3.15: 경고가 없어도 항상 싣는다(메인이 바로 검수)
    full_log = ""
    if folder:
        lp = os.path.join(folder, LOG_TXT)
        if os.path.isfile(lp):
            try:
                with open(lp, encoding="utf-8") as f:
                    full_log = f.read()
            except Exception:
                full_log = ""
    if not full_log:
        log_lines = list(rep.get("warnings") or [])
        tail = [str(x) for x in (rep.get("logTail") or [])]
        full_log = "\n".join(tail or log_lines or ["경고·오류 없음 (제작로그 꼬리 없음)"]) + "\n"
    files[LOG_TXT] = str(full_log).encode("utf-8")
    # 4) 프레임 + 콘택트시트
    for fr in rep.get("frames") or []:
        p = os.path.join(work_dir, fr.get("file", ""))
        if os.path.isfile(p):
            files["frames/" + fr["file"]] = _read(p)
    if rep.get("sheet"):
        p = os.path.join(work_dir, rep["sheet"])
        if os.path.isfile(p):
            files[SHEET] = _read(p)
    # 5) 예고편 MP4 (동기화 폴더용 — GitHub 에는 올리지 않는다)
    if with_movie and folder:
        mp4 = os.path.join(folder, SHORTS_MP4)
        if os.path.isfile(mp4):
            try:
                mb = os.path.getsize(mp4) / (1024.0 * 1024.0)
                if mb <= MAX_MOVIE_MB:
                    files["__movie__" + SHORTS_MP4] = _read(mp4)
            except Exception:
                pass
    return files


# ================================================================== 동기화 폴더 배달
def deliver_sync(rep, files, roots, keep=KEEP, log=None):
    """클라우드 동기화 폴더에 패키지를 쓴다. {ok, paths[], error}"""
    out = {"ok": False, "paths": [], "error": ""}
    if not roots:
        out["error"] = "동기화 폴더를 찾지 못했습니다"
        return out
    pid = rep.get("id") or _stamp()
    for r in roots:
        root = r.get("root") or ""
        try:
            dest = package_dir(root, pid)
            util.ensure_dir(dest)
            frame_dir = os.path.join(dest, "frames")
            for name, data in files.items():
                if name.startswith("frames/"):
                    util.ensure_dir(frame_dir)
                    path = os.path.join(dest, name.replace("/", os.sep))
                elif name.startswith("__movie__"):
                    name = name[len("__movie__"):]
                    path = os.path.join(dest, name)
                else:
                    path = os.path.join(dest, name.replace("/", os.sep))
                with open(path, "wb") as f:
                    f.write(data)
            out["paths"].append(dest)
            _log(log, "검수 패키지 배달: %s (%d개 파일)" % (dest, len(files)))
        except Exception as ex:
            out["error"] = "%s: %s" % (r.get("label", root), str(ex)[:120])
            _log(log, "검수 패키지 배달 실패(%s): %s" % (root, str(ex)[:120]))
    out["ok"] = bool(out["paths"])
    try:
        prune_sync(roots, keep=keep, log=log)
    except Exception:
        pass
    return out


def prune_sync(roots, keep=KEEP, log=None):
    """동기화 폴더에 쌓인 배달본 중 오래된 것 정리 (우리가 만든 것만 · 원본은 영상 폴더에 그대로)."""
    keep = max(1, int(keep or KEEP))
    removed = []
    for r in roots or []:
        root = mark_root(r.get("root") or "")
        try:
            names = [n for n in os.listdir(root)
                     if os.path.isfile(os.path.join(root, n, REPORT_JSON))]
        except Exception:
            continue
        names.sort(reverse=True)          # 이름이 날짜로 시작 → 최신이 앞
        for n in names[keep:]:
            try:
                shutil.rmtree(os.path.join(root, n), ignore_errors=True)
                removed.append(n)
            except Exception:
                pass
    if removed:
        _log(log, "오래된 검수본 %d개 정리 (원본 영상은 그대로)" % len(removed))
    return removed


# ================================================================== GitHub (cmd 브랜치)
def github_cfg(settings=None, force=False):
    s = settings or {}
    token = str(s.get("githubToken") or "").strip()
    repo = str(s.get("githubRepo") or DEFAULT_REPO).strip() or DEFAULT_REPO
    branch = str(s.get("githubBranch") or DEFAULT_BRANCH).strip() or DEFAULT_BRANCH
    # v2.3.15 — 검수 패키지(feat. 콘택트시트·검수보고·제작로그)는 local 테스트 제작이라도
    #   항상 cmd 브랜치에 올려 메인이 바로 검수할 수 있게 한다(force=True).
    on = bool(token) and (bool(s.get("shareGithub", True)) or bool(force))
    return {"token": token, "repo": repo, "branch": branch, "enabled": on}


def _http_json(method, url, headers, data=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            try:
                return r.status, json.loads(body.decode("utf-8") or "{}")
            except Exception:
                return r.status, {}
    except urllib.error.HTTPError as ex:
        try:
            body = ex.read().decode("utf-8", "replace")
        except Exception:
            body = ""
        try:
            return ex.code, json.loads(body or "{}")
        except Exception:
            return ex.code, {"message": body[:200]}
    except urllib.error.URLError as ex:
        return 0, {"message": "인터넷 연결 실패 (%s)" % str(getattr(ex, "reason", ex))[:80]}
    except Exception as ex:
        return 0, {"message": str(ex)[:120]}


def _gh(method, url, token, body=None, http=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    headers = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
               "Content-Type": "application/json", "User-Agent": UA}
    if http is not None:
        return http(method, url, headers, data)
    return _http_json(method, url, headers, data)


def gh_files(rep, files, prefix=None):
    """패키지 → GitHub 커밋 목록 [(repo path, bytes)] (큰 파일·MP4 제외)."""
    prefix = (prefix or GH_PREFIX).strip("/")
    folder = "%s/%s" % (prefix, slug(rep.get("id") or rep.get("created", ""),
                                     rep.get("title", "")))
    out = []
    for name, data in (files or {}).items():
        if name.startswith("__movie__"):
            continue
        if len(data) > MAX_GH_BYTES:
            continue
        out.append(("%s/%s" % (folder, name), data))
    return out, folder


def push_github(files, cfg, message="", http=None, log=None):
    """Git Data API 로 한 커밋에 여러 파일을 올린다 — 동시 호출은 PUSH_LOCK 으로 순서를 지킨다.

    파일이 없으면 아무것도 하지 않는다. 실패는 dict 로 돌려주고 예외를 던지지 않는다.
    """
    with PUSH_LOCK:
        return _push_github(files, cfg, message=message, http=http, log=log)


def _push_github(files, cfg, message="", http=None, log=None):
    """push_github 본체 (blob → tree → commit → ref)."""
    out = {"ok": False, "commit": "", "error": "", "folder": ""}
    token = (cfg or {}).get("token") or ""
    repo = (cfg or {}).get("repo") or DEFAULT_REPO
    branch = (cfg or {}).get("branch") or DEFAULT_BRANCH
    if not token:
        out["error"] = "깃허브 토큰이 없습니다"
        return out
    if not files:
        out["error"] = "올릴 파일이 없습니다"
        return out
    api = "%s/repos/%s" % (GH_API, repo)
    st, d = _gh("GET", "%s/git/ref/heads/%s" % (api, branch), token, http=http)
    if st == 404:                                   # cmd 브랜치가 아직 없다 → 기본 브랜치에서 만든다
        st2, repo_info = _gh("GET", api, token, http=http)
        base = str((repo_info or {}).get("default_branch") or "main")
        st3, d3 = _gh("GET", "%s/git/ref/heads/%s" % (api, base), token, http=http)
        if st3 != 200:
            out["error"] = "기본 브랜치(%s)를 읽지 못했습니다 (%s)" % (base, st3)
            return out
        base_sha = ((d3.get("object") or {}).get("sha")) or ""
        if not base_sha:
            out["error"] = "기본 브랜치 커밋을 찾지 못했습니다"
            return out
        st4, _ = _gh("POST", "%s/git/refs" % api, token,
                     {"ref": "refs/heads/" + branch, "sha": base_sha}, http=http)
        if st4 not in (200, 201):
            out["error"] = "cmd 브랜치를 만들지 못했습니다 (%s)" % st4
            return out
        d = {"object": {"sha": base_sha}}
    elif st != 200:
        out["error"] = "브랜치 확인 실패 (%s) %s" % (st, (d or {}).get("message", ""))
        return out
    head = ((d.get("object") or {}).get("sha")) or ""
    st, c = _gh("GET", "%s/git/commits/%s" % (api, head), token, http=http)
    if st != 200:
        out["error"] = "기준 커밋을 읽지 못했습니다 (%s)" % st
        return out
    base_tree = ((c.get("tree") or {}).get("sha")) or ""
    entries = []
    for path, data in files:
        st, b = _gh("POST", "%s/git/blobs" % api, token,
                    {"content": base64.b64encode(data).decode("ascii"), "encoding": "base64"},
                    http=http)
        if st not in (200, 201) or not b.get("sha"):
            out["error"] = "blob 실패 %s (%s)" % (path, st)
            return out
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": b["sha"]})
    st, t = _gh("POST", "%s/git/trees" % api, token,
                {"base_tree": base_tree, "tree": entries}, http=http)
    if st not in (200, 201) or not t.get("sha"):
        out["error"] = "tree 실패 (%s) %s" % (st, (t or {}).get("message", ""))
        return out
    st, cm = _gh("POST", "%s/git/commits" % api, token,
                 {"message": message or "검수 패키지", "tree": t["sha"], "parents": [head]},
                 http=http)
    if st not in (200, 201) or not cm.get("sha"):
        out["error"] = "commit 실패 (%s) %s" % (st, (cm or {}).get("message", ""))
        return out
    st, rf = _gh("PATCH", "%s/git/refs/heads/%s" % (api, branch), token,
                 {"sha": cm["sha"], "force": False}, http=http)
    if st not in (200, 201):
        out["error"] = "브랜치 갱신 실패 (%s) %s" % (st, (rf or {}).get("message", ""))
        return out
    out.update({"ok": True, "commit": cm["sha"], "folder": ""})
    _log(log, "GitHub cmd 브랜치에 검수 패키지 %d개 올림 (%s)" % (len(files), cm["sha"][:8]))
    return out


def raw_url(rep_or_folder, name, repo=None, branch=None, prefix=None):
    """로이가 바로 읽는 주소 (인증 없음).

    raw_url("", "index.json")               → sync/history_previews/index.json
    raw_url("sync/history_previews/2026…", "검수보고.json") → 그 편의 보고서
    """
    pre = (prefix or GH_PREFIX).strip("/")
    folder = str(rep_or_folder or "").strip("/")
    if folder and not folder.startswith(pre + "/"):
        folder = "%s/%s" % (pre, folder)
    path = (folder + "/" if folder else pre + "/") + str(name or "").lstrip("/")
    return RAW_HEAD % (repo or DEFAULT_REPO, branch or DEFAULT_BRANCH,
                       urllib.parse.quote(path, safe="/"))


def publish_index(state, cfg=None, http=None, log=None):
    """`sync/history_previews/index.json` — 최근 편 목록 (로이가 가장 먼저 보는 파일)."""
    cfg = cfg or {}
    rows = []
    for v in (state or {}).get("videos") or []:
        rows.append({k: v.get(k) for k in ("id", "title", "at", "duration", "mode", "youtubeUrl",
                                           "shortsUrl", "folder", "ghFolder")
                     if v.get(k) is not None})
    body = {"updated": _now(), "version": _version(), "count": len(rows),
            "note": "히스토리메이커가 만든 영상의 검수 패키지 목록 (최신이 앞)",
            "videos": rows}
    data = json.dumps(body, ensure_ascii=False, indent=2).encode("utf-8")
    return [("%s/index.json" % GH_PREFIX.strip("/"), data)]


# ================================================================== 구글 드라이브(선택)
def drive_cfg(settings=None, base=None):
    """드라이브 업로드는 '토큰이 이미 있을 때'만 — 없으면 조용히 건너뛴다.

    (원드라이브 동기화 폴더가 없는 PC 를 위한 예비 경로. 새로 동의를 받는 흐름은 두지 않는다 —
     유튜브 연결을 건드리지 않기 위해서다.)
    """
    s = settings or {}
    path = os.path.join(base or util.BASE, "drive_token.json")
    if not os.path.isfile(path):
        return {"enabled": False, "reason": "드라이브 토큰 없음"}
    d = util.read_json(path, {})
    tok = str((d or {}).get("accessToken") or (d or {}).get("access_token") or "").strip()
    if not tok:
        return {"enabled": False, "reason": "드라이브 토큰이 비어 있음"}
    return {"enabled": bool(s.get("shareDriveApi", True)), "token": tok,
            "folder": str(s.get("driveFolder") or MARK_DIR), "reason": ""}


def drive_folder_query(name):
    """드라이브에서 폴더를 찾는 q (이름 + 폴더 + 휴지통 아님)."""
    safe = str(name or MARK_DIR).replace("\\", "\\\\").replace("'", "\\'")
    return "mimeType='application/vnd.google-apps.folder' and name='%s' and trashed=false" % safe


def upload_drive(files, cfg, http=None, log=None):
    """드라이브 폴더로 올린다 (멀티파트 업로드, 5MB 이하 파일). {ok, folderId, error}"""
    out = {"ok": False, "folderId": "", "error": ""}
    cfg = cfg or {}
    if not cfg.get("enabled") or not cfg.get("token"):
        out["error"] = cfg.get("reason") or "드라이브 사용 안 함"
        return out
    http = http or _http_json
    auth = {"Authorization": "Bearer " + cfg["token"], "User-Agent": UA}
    name = cfg.get("folder") or MARK_DIR
    q = drive_folder_query(name)
    url = ("https://www.googleapis.com/drive/v3/files?q=%s&fields=files(id,name)&pageSize=1"
           % urllib.parse.quote(q))
    st, d = http("GET", url, auth, None)
    folder_id = ""
    if st == 200 and (d.get("files") or []):
        folder_id = (d["files"][0] or {}).get("id") or ""
    if not folder_id:
        st, d = http("POST", "https://www.googleapis.com/drive/v3/files", auth,
                     json.dumps({"name": name,
                                 "mimeType": "application/vnd.google-apps.folder"}).encode("utf-8"))
        if st not in (200, 201):
            out["error"] = "드라이브 폴더 만들기 실패 (%s)" % st
            return out
        folder_id = (d or {}).get("id") or ""
    if not folder_id:
        out["error"] = "드라이브 폴더 id 를 받지 못했습니다"
        return out
    ok = 0
    for fname, data in (files or {}).items():
        if fname.startswith("__movie__"):
            continue
        meta = {"name": fname.replace("/", "_"), "parents": [folder_id]}
        boundary = "hm" + util.sha1_text(fname + _now())[:16]
        body = (("--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n%s\r\n"
                 "--%s\r\nContent-Type: application/octet-stream\r\n\r\n" % (boundary,
                                                                           json.dumps(meta), boundary))
                ).encode("utf-8") + data + ("\r\n--%s--\r\n" % boundary).encode("utf-8")
        st, d = http("POST", "https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart",
                     dict(auth, **{"Content-Type": "multipart/related; boundary=" + boundary}), body)
        if st in (200, 201):
            ok += 1
    out["ok"] = ok > 0
    out["folderId"] = folder_id
    if not ok:
        out["error"] = "드라이브 업로드 0건"
    return out


# ================================================================== 기록 (.remote_state.json)
def state_path(base=None):
    return os.path.join(base or util.BASE, STATE_FILE)


def load_state(base=None):
    d = util.read_json(state_path(base), {})
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("videos"), list):
        d["videos"] = []
    return d


def save_state(state, base=None):
    state = dict(state or {})
    state["updated"] = _now()
    vids = [v for v in (state.get("videos") or []) if isinstance(v, dict)]
    state["videos"] = vids[:STATE_MAX]
    state["count"] = len(state["videos"])
    try:
        util.write_json(state_path(base), state)
    except Exception:
        pass
    return state


def state_push(state, entry):
    """같은 id 는 갱신, 새 id 는 맨 앞으로."""
    state = dict(state or {})
    vids = [v for v in (state.get("videos") or []) if isinstance(v, dict)]
    vid = str((entry or {}).get("id") or "")
    vids = [v for v in vids if str(v.get("id")) != vid]
    vids.insert(0, dict(entry or {}))
    state["videos"] = vids[:STATE_MAX]
    state["count"] = len(state["videos"])
    return state


# ================================================================== 한 편 배달 (총괄)
def deliver(rep, files, settings=None, roots=None, http=None, log=None, runner=None,
            base=None, with_movie=True, force_github=False):
    """패키지 한 벌을 모든 갈래로 배달하고 결과를 모은다. 예외를 던지지 않는다."""
    s = settings or util.load_settings()
    res = {"id": rep.get("id"), "at": _now(), "onedrive": {}, "github": {}, "drive": {},
           "local": ""}
    roots = sync_roots() if roots is None else roots
    if s.get("shareOneDrive", True) and roots:
        res["onedrive"] = deliver_sync(rep, files, roots, keep=s.get("shareKeep", KEEP), log=log)
    elif roots:
        res["onedrive"] = {"ok": False, "error": "동기화 폴더 배달 꺼짐"}
    else:
        res["onedrive"] = {"ok": False, "error": "동기화 폴더 없음"}
    cfg = github_cfg(s, force=force_github)
    if cfg.get("enabled"):
        gh, folder = gh_files(rep, files)
        res["github"] = push_github(gh, cfg, message="검수: %s" % (rep.get("title") or ""),
                                    http=http, log=log)
        if res["github"].get("ok"):
            res["github"]["folder"] = folder
            res["github"]["index"] = raw_url("", "index.json")
            res["github"]["report"] = raw_url(folder, REPORT_JSON)
            res["github"]["sheet"] = raw_url(folder, SHEET)
    else:
        res["github"] = {"ok": False, "error": "깃허브 토큰 없음 (설정 ⑥에 한 번 넣으면 켜집니다)"}
    dcfg = drive_cfg(s, base=base)
    if dcfg.get("enabled"):
        res["drive"] = upload_drive(files, dcfg, http=http, log=log)
    else:
        res["drive"] = {"ok": False, "error": dcfg.get("reason") or "사용 안 함"}
    return res


def _share_dir(folder):
    return os.path.join(folder, "검수") if folder else ""


def finish(result=None, folder=None, upload=None, logs=None, settings=None, log=None,
           runner=None, http=None, base=None, with_movie=True, roots=None,
           force_github=False):
    """완성 직후(또는 예전 폴더) 한 편을 검수 배달한다. 어떤 경우에도 예외를 던지지 않는다.

    v2.3.15 — force_github=True 면 local 테스트 제작이라도 검수 패키지를 cmd 브랜치에 올린다.
    반환: {"ok": bool, "id", "at", "onedrive", "github", "drive", "local", "summary"}
    """
    s = settings or util.load_settings()
    out = {"ok": False, "id": "", "at": _now(), "onedrive": {}, "github": {}, "drive": {},
           "local": "", "summary": "", "skipped": ""}
    try:
        if not s.get("shareVideo", True):
            out["skipped"] = "검수 배달 꺼짐"
            return out
        rep = build_report(result=result, folder=folder, upload=upload, logs=logs, settings=s)
        if not rep.get("folder"):
            out["skipped"] = "영상 폴더를 찾지 못했습니다"
            return out
        if not _pick_from_folder(rep["folder"]):
            out["skipped"] = "완성본(본편 mp4)이 없는 폴더입니다"
            return out
        here = _share_dir(rep["folder"])
        work = os.path.join(here, "frames_tmp")
        prev = os.path.join(here, "패키지")
        if os.path.isdir(work):
            shutil.rmtree(work, ignore_errors=True)
        files = collect_files(rep, rep["folder"], work, runner=runner, log=log,
                              with_movie=with_movie,
                              prev_dir=prev if os.path.isdir(prev) else None)
        res = deliver(rep, files, settings=s, roots=roots, http=http, log=log,
                      base=base, with_movie=with_movie, force_github=force_github)
        # 이 PC 에도 한 벌 남긴다 (배달이 다 실패해도 여기서 다시 보낼 수 있다)
        local = os.path.join(here, "패키지")
        try:
            util.ensure_dir(local)
            for name, data in files.items():
                if name.startswith("__movie__"):
                    continue
                path = os.path.join(local, name.replace("/", os.sep))
                util.ensure_dir(os.path.dirname(path))
                with open(path, "wb") as f:
                    f.write(data)
            out["local"] = local
            _log(log, "검수 패키지 이 PC 보관: %s" % local)
        except Exception:
            pass
        # 패키지에 넣은 임시 프레임 폴더는 지운다 (패키지 안에 이미 있음)
        try:
            if os.path.isdir(work):
                shutil.rmtree(work, ignore_errors=True)
        except Exception:
            pass
        # 기록
        with _LOCK:
            state = load_state(base=base)
            entry = {
                "id": rep.get("id"), "title": rep.get("title"), "at": rep.get("created"),
                "duration": rep.get("duration"), "mode": rep.get("mode"),
                "folder": rep.get("folder"), "youtubeUrl": rep.get("youtubeUrl"),
                "shortsUrl": rep.get("shortsUrl"),
                "frames": [f.get("file") for f in rep.get("frames") or []],
                "onedrive": (res.get("onedrive") or {}).get("paths") or [],
                "github": (res.get("github") or {}).get("folder") or "",
                "githubReport": (res.get("github") or {}).get("report") or "",
                "drive": (res.get("drive") or {}).get("folderId") or "",
            }
            state = state_push(state, entry)
            save_state(state, base=base)
        # 깃허브 목록(index.json)도 함께 갱신
        gcfg = github_cfg(s, force=force_github)
        if gcfg.get("enabled") and (res.get("github") or {}).get("ok"):
            try:
                idx = publish_index(load_state(base=base), gcfg)
                push_github(idx, gcfg, message="검수 목록 갱신 (%d편)" % load_state(base=base).get("count", 0),
                            http=http, log=log)
            except Exception:
                pass
        out.update({"id": rep.get("id"), "onedrive": res["onedrive"], "github": res["github"],
                    "drive": res["drive"]})
        out["ok"] = bool((res.get("onedrive") or {}).get("ok") or
                         (res.get("github") or {}).get("ok") or
                         (res.get("drive") or {}).get("ok"))
        out["summary"] = summary_line(out)
        with _LOCK:
            _LAST.update({"at": out["at"], "ok": out["ok"], "summary": out["summary"],
                          "id": out["id"]})
        return out
    except Exception as ex:
        out["error"] = str(ex)[:200]
        _log(log, "검수 배달 오류: %s" % str(ex)[:200])
        return out


def failure_id(folder=""):
    """제작 실패 건의 id — 폴더 이름 + `_FAIL`."""
    base = (re.split(r"[\\/]", str(folder or "").rstrip("/\\"))[-1]) or "unknown"
    return "%s_FAIL" % base


def failure_markdown(folder="", error="", logs=None, settings=None):
    """v2.3.6 — 영상이 나오지 않은 이유를 그 자리에서 읽을 수 있게 적는다."""
    s = settings or {}
    lines = list(logs or [])
    warn = _warnings(lines)
    parts = ["# ⚠ 제작이 끝까지 가지 못했습니다", ""]
    parts.append("- 폴더: `%s`" % (folder or "(알 수 없음)"))
    parts.append("- 시각: %s · 버전: v%s" % (_now(), _version()))
    parts.append("- 이유: **%s**" % (str(error or "알 수 없는 이유")[:600]))
    parts.append("- 그림 모드: %s · 성우: %s" % (s.get("imageEngine", "free"),
                                                s.get("voiceEngine", "free")))
    if warn:
        parts += ["", "## 경고·오류", ""] + ["- " + str(w)[:300] for w in warn[:25]]
    parts += (["", "## 제작로그 마지막 60줄", "", "```"]
              + [str(x)[:400] for x in lines[-60:]] + ["```", ""])
    return "\n".join(parts)


def share_failure(folder="", error="", logs=None, settings=None, log=None, http=None,
                  base=None):
    """영상이 안 만들어진 건도 로이가 볼 수 있게 보낸다(검수 배달과 같은 갈래).

    완성본이 없어 `finish()`가 건너뛰는 경우에도 **이유·로그**는 전달해야 다음에 바로 고친다.
    예외를 던지지 않는다.
    """
    out = {"ok": False, "id": "", "local": "", "github": {}, "skipped": "", "error": ""}
    try:
        s = settings or util.load_settings()
        if not s.get("shareVideo", True):
            out["skipped"] = "검수 배달 꺼짐"
            return out
        lines = list(logs or [])
        md = failure_markdown(folder, error, lines, s)
        files = {FAIL_MD: md.encode("utf-8"),
                 LOG_TXT: ("\n".join(str(x) for x in lines) + "\n").encode("utf-8")}
        out["id"] = failure_id(folder)
        try:
            if folder:
                local = util.ensure_dir(os.path.join(_share_dir(folder), "패키지"))
                for name, data in files.items():
                    with open(os.path.join(local, name), "wb") as f:
                        f.write(data)
                out["local"] = local
        except Exception:
            pass
        try:
            roots = sync_roots()
            if roots and s.get("shareOneDrive", True):
                rep = {"id": out["id"], "title": os.path.basename(str(folder or "")),
                       "created": _now()}
                deliver_sync(rep, dict(files), roots, keep=KEEP, log=log)
        except Exception:
            pass
        cfg = github_cfg(s)
        if cfg.get("enabled"):
            rep = {"id": out["id"], "title": os.path.basename(str(folder or "")),
                   "created": _now()}
            gh, fpath = gh_files(rep, files, prefix=FAIL_PREFIX)
            res = push_github(gh, cfg, message="제작 실패 보고: %s" % (rep.get("title") or ""),
                              http=http, log=log)
            out["github"] = res
            if res.get("ok"):
                out["github"]["folder"] = fpath
                out["report"] = raw_url(fpath, FAIL_MD, prefix=FAIL_PREFIX)
        out["ok"] = bool((out.get("github") or {}).get("ok") or out.get("local"))
        _log(log, "제작 실패 보고를 보냈습니다: %s"
             % (out.get("report") or out.get("local") or "(실패)"))
        return out
    except Exception as ex:
        out["error"] = str(ex)[:200]
        _log(log, "제작 실패 보고 오류: %s" % str(ex)[:200])
        return out


def share_failure_async(folder="", error="", logs=None, settings=None, log=None):
    """제작을 막지 않게 별도 스레드로 실패 보고를 보낸다."""
    def _run():
        try:
            share_failure(folder=folder, error=error, logs=logs, settings=settings, log=log)
        except Exception:
            pass
    t = threading.Thread(target=_run, name="hm-fail", daemon=True)
    t.start()
    return t


def summary_line(res):
    """화면에 한 줄로 — `원드라이브 ✓ · 깃허브 ✓` / 안 되는 것은 이유까지."""
    parts = []
    od = (res or {}).get("onedrive") or {}
    gh = (res or {}).get("github") or {}
    dr = (res or {}).get("drive") or {}
    if od.get("ok"):
        parts.append("원드라이브 ✓")
    elif od.get("error"):
        parts.append("원드라이브 ✗")
    if gh.get("ok"):
        parts.append("깃허브 ✓")
    elif gh.get("error"):
        parts.append("깃허브 ✗")
    if dr.get("ok"):
        parts.append("드라이브 ✓")
    if not parts:
        return "보낼 곳이 없습니다"
    return " · ".join(parts)


def finish_async(result=None, folder=None, upload=None, logs=None, settings=None, log=None,
                 base=None, runner=None, http=None, force_github=False):
    """제작·업로드를 막지 않게 별도 스레드로 배달."""
    def _run():
        try:
            finish(result=result, folder=folder, upload=upload, logs=logs, settings=settings,
                   log=log, base=base, runner=runner, http=http, force_github=force_github)
        except Exception:
            pass
    t = threading.Thread(target=_run, name="hm-share", daemon=True)
    t.start()
    return t


# ================================================================== 처음 켤 때 (백필)
def backfill_targets(root=None, limit=3, isdir=None, listdir=None, skip_sent=True):
    """`영상` 폴더에서 '완성된 최근 편' 최대 limit개 (최신이 앞).

    모드별 폴더(`영상\웨톤스토리`, `영상\스틱맨`) 아래에도 있어 한 단계 더 들여다본다.
    완성 판정: 본편(또는 가장 큰 mp4) 있고 썸네일이나 메타가 있는 폴더. `검수` 폴더는 제외.
    """
    root = root or util.OUTPUT_ROOT
    isdir = isdir or (lambda p: os.path.isdir(p))
    listdir = listdir or (lambda p: os.listdir(p))

    def children(base):
        try:
            return sorted((n for n in listdir(base) if isdir(os.path.join(base, n))),
                          reverse=True)
        except Exception:
            return []

    cands = []
    for name in children(root):
        path = os.path.join(root, name)
        if name in ("검수",):
            continue
        if _pick_from_folder(path):
            cands.append(path)
            continue
        for sub in children(path):          # 모드별 폴더
            deep = os.path.join(path, sub)
            if _pick_from_folder(deep):
                cands.append(deep)
    out = []
    for folder in cands:
        if not (os.path.isfile(os.path.join(folder, "메타.json")) or
                os.path.isfile(os.path.join(folder, "썸네일.png")) or
                os.path.isfile(os.path.join(folder, "유튜브_제목설명.txt")) or
                os.path.isfile(os.path.join(folder, "대본.md"))):
            continue
        if skip_sent and os.path.isdir(os.path.join(folder, "검수", "패키지")):
            continue                       # 이미 보낸 편
        out.append(folder)
    # 폴더 이름이 `날짜_시각_제목` 이므로 이름 큰 것이 최신
    out.sort(key=lambda p: os.path.basename(p).lower(), reverse=True)
    return out[:max(1, int(limit))]


def backfill(settings=None, log=None, limit=3, runner=None, roots=None, http=None, base=None,
             force=False, root=None):
    """이미 만들어 둔 최근 편을 한 번 올린다 (v2.3.2 를 처음 켤 때 1회).

    `force`면 .share_done.json 을 무시하고 다시 보낸다.
    """
    s = settings or util.load_settings()
    out = {"ok": False, "sent": [], "skipped": "", "error": ""}
    if not s.get("shareVideo", True):
        out["skipped"] = "검수 배달 꺼짐"
        return out
    done_path = os.path.join(base or util.BASE, DONE_FILE)
    done = util.read_json(done_path, {})
    if not isinstance(done, dict):
        done = {}
    retry = 0
    if done.get("version") == _version() and not force:
        # 지난번 배달이 전부 실패했다면 최대 3번까지 다시 시도한다(패키지는 이미 있으니 빠름)
        if done.get("failed") and int(done.get("tries") or 0) < 3:
            retry = int(done.get("tries") or 0) + 1
            force = True
        else:
            out["skipped"] = "이미 한 번 보냈습니다 (v%s)" % _version()
            return out
    targets = backfill_targets(root=root, limit=limit, skip_sent=not force)
    if not targets:
        out["skipped"] = "보낼 완성본이 없습니다"
        try:
            util.write_json(done_path, {"version": _version(), "at": _now(), "ids": []})
        except Exception:
            pass
        return out
    for folder in targets:
        try:
            res = finish(folder=folder, logs=[], settings=s, log=log, runner=runner,
                         roots=roots, http=http, base=base)
            out["sent"].append({"folder": folder, "ok": res.get("ok"),
                                "summary": res.get("summary", ""), "error": res.get("error", "")})
        except Exception as ex:
            out["sent"].append({"folder": folder, "ok": False, "error": str(ex)[:150]})
    out["ok"] = any(x.get("ok") for x in out["sent"])
    if log:
        log("예전에 만든 영상 %d편 검수 배달: %s" % (
            len(out["sent"]), ", ".join("%s %s" % (os.path.basename(x["folder"]),
                                                  "✓" if x.get("ok") else "✗")
                                        for x in out["sent"])))
    try:
        util.write_json(done_path, {"version": _version(), "at": _now(),
                                    "ids": [os.path.basename(f) for f in targets],
                                    "failed": not out["ok"], "tries": retry})
    except Exception:
        pass
    return out


_BACKFILL = {"started": False}


def start_backfill(settings=None, log=None, delay=45, limit=3, base=None):
    """서버가 켜진 뒤 한 번 — 예전 완성본을 로이에게 보낸다 (제작 중이면 건너뛴다)."""
    if _BACKFILL["started"]:
        return None
    _BACKFILL["started"] = True

    def _run():
        try:
            time.sleep(max(0, int(delay)))
            backfill(settings=settings, log=log, limit=limit, base=base)
        except Exception as ex:
            _log(log, "예전 영상 배달 건너뜀: %s" % str(ex)[:120])
    t = threading.Thread(target=_run, name="hm-share-backfill", daemon=True)
    t.start()
    return t


# ================================================================== 화면 상태
def status(settings=None, roots=None):
    """설정 화면·상태 API 에 보여 줄 값."""
    s = settings or util.load_settings()
    roots = sync_roots() if roots is None else roots
    cfg = github_cfg(s)
    dcfg = drive_cfg(s)
    with _LOCK:
        last = dict(_LAST)
    state = load_state()
    return {
        "on": bool(s.get("shareVideo", True)),
        "onedrive": {"on": bool(s.get("shareOneDrive", True)),
                     "roots": [{"root": r["root"], "label": r["label"]} for r in roots]},
        "github": {"on": bool(cfg.get("enabled")), "pref": bool(s.get("shareGithub", True)),
                   "repo": cfg.get("repo"),
                   "branch": cfg.get("branch"),
                   "tokenMasked": util.mask_key(cfg["token"]) if cfg.get("token") else "",
                   "index": raw_url("", "index.json", cfg.get("repo"), cfg.get("branch"))},
        "drive": {"on": bool(dcfg.get("enabled")), "reason": dcfg.get("reason", "")},
        "last": last,
        "count": len(state.get("videos") or []),
        "recent": [{"id": v.get("id"), "title": v.get("title"), "at": v.get("at"),
                    "duration": v.get("duration"), "youtubeUrl": v.get("youtubeUrl"),
                    "onedrive": bool(v.get("onedrive")), "github": bool(v.get("github"))}
                   for v in (state.get("videos") or [])[:5]],
        "mark": MARK_DIR,
    }
