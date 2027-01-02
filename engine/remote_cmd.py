# -*- coding: utf-8 -*-
"""v2.2 원격 명령 — 로이창고와 같은 방식(공개 저장소 폴링, 0원).

흐름
  1. 사용자가 로이에게 지시하면 로이가 공개 저장소 `cmd` 브랜치에 `remote_cmd.json`만 올린다
     (main의 version.json과 분리해 자동 업데이트 커밋과 부딪히지 않게)
  2. 이 PC의 히스토리메이커가 15초마다 표준 urllib으로 그 파일을 읽는다 (토큰·크레딧 없음)
  3. `approved: true` 이고 아직 처리하지 않은 id만 골라 기존 자동 제작 큐에 넣는다
  4. 처리한 id는 `.remote_seen.json`에 남겨 다시 실행하지 않는다 (프로그램을 껐다 켜도 유지)
  5. 매 확인마다 `?t=<시각>`과 `Cache-Control: no-cache`를 붙여 GitHub CDN의 5분 캐시를 건너뛴다 (v2.2.3)
6. v2.3.12 — 오프닝 움직이는 영상(veoOpening)·컷 수(openingClips)도 명령에 실어 보낸다.
   minVersion 을 적어 두면 그보다 낮은 버전의 PC는 명령을 실행하지도, 처리됨으로 남기지도 않는다
   (자동 업데이트가 끝난 뒤 새 버전이 이어받는다).

원칙
  · 영상 제작·유튜브 업로드는 전부 이 PC에서 돈다 — 피클 크레딧을 쓰지 않는다.
  · 지금 작업이 돌고 있으면 끼어들지 않고 15초 뒤에 다시 본다 (409 → 재시도).
  · 같은 id는 어떤 경우에도 두 번 실행하지 않는다. 승인(approved) 없는 명령은 실행하지 않는다.
"""
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

from . import util

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CMD_URL = "https://raw.githubusercontent.com/lsj1266/history-maker/cmd/remote_cmd.json"
SEEN_PATH = os.path.join(BASE, ".remote_seen.json")

INTERVAL = 15                 # 확인 주기 (초)
START_DELAY = 8               # 프로그램을 켠 뒤 첫 확인까지 (초)
TIMEOUT = 12                  # 요청 제한 시간
MAX_BYTES = 256 * 1024        # 256KB 넘는 파일은 읽지 않는다
SEEN_MAX = 200                # 기억할 명령 id 수
MAX_BUSY_POLLS = 1440         # 작업 중이라 기다리는 최대 횟수 (15초 × 1440 = 6시간)
# v2.3.42 — upload_task: 완성된 로컬 작업(taskId)을 지정 채널 YouTube 로 올리는 원격 업로드 명령
# v2.3.48 — reshorts_task: 기존 본편은 그대로 두고 쇼츠만 다시 굽고 단독 업로드
# v2.3.58 — reassemble: 기존 폴더의 AI 설명 그림·Typecast 음성·대본을 재사용해 무료 스톡 0%로 재조립
# v2.3.59 — repack: 재렌더·재업로드 없이 검수 패키지(프레임·콘택트시트·자체 눈 검수·검수보고)만 새로 만든다
# v2.3.62 — audio_fix: 기존 쇼츠의 지지직 잡음을 지우고 -14 LUFS로 보정해 일부공개로 새로 올린다
# v2.3.65 — voice_sample: 같은 문장을 Gemini 무료 TTS · Typecast 용식 캐시 · 로컬 Qwen3-TTS 로 비교(0원)
# v2.3.67 — cutaway_shorts: 0원 9:16 단면도 애니메이션 쇼츠 (elevator_safety_drop · Gemini 무료 Charon · 합성 SFX)
KINDS = ("auto_batch", "clean_previews", "stop", "cancel", "upload_task", "reshorts_task", "reassemble", "repack", "audio_fix", "voice_sample", "cutaway_shorts", "video_privacy", "video_thumbnail")
# v2.3.41 — 원격 1줄 지시 완주 경로: approved:true + 주제(또는 "auto") 한 줄만 보내면
#   대분(8분 30초 4,400~5,000자 + 쇼츠) → TTS → 실사/클립 → 본편·쇼츠 MP4 → 제목·설명·고정댓글 체크표까지 자동 제작
KIND_ALIASES = {"one": "auto_batch", "one_shot": "auto_batch", "oneshot": "auto_batch",
                "helmand": "auto_batch", "make": "auto_batch", "video": "auto_batch",
                "1line": "auto_batch", "one_line": "auto_batch",
                # v2.3.42 — 원격 업로드 명령 별칭
                "upload_task": "upload_task", "uploadtask": "upload_task", "upload-task": "upload_task",
                "upload": "upload_task", "upload_video": "upload_task",
                "youtube_upload": "upload_task", "task_upload": "upload_task",
                # v2.3.48 — 쇼츠만 다시 굽기 원격 명령 별칭
                "reshorts_task": "reshorts_task", "reshorts": "reshorts_task",
                "reshorts-task": "reshorts_task", "reshoot_shorts": "reshorts_task",
                "shorts_reshoot": "reshorts_task", "shorts_remake": "reshorts_task",
                "reshoot": "reshorts_task",
                # v2.3.91 — 원격 썸네일 교체 별칭
                "video_thumbnail": "video_thumbnail", "set_thumbnail": "video_thumbnail",
                "thumbnail_set": "video_thumbnail", "video_thumb": "video_thumbnail",
                "썸네일교체": "video_thumbnail",
                # v2.3.58 — 무료 스톡 0% 재조립 원격 명령 별칭
                "reassemble": "reassemble", "reassemble_task": "reassemble",
                "reassemble-task": "reassemble", "rebuild": "reassemble",
                "no_stock_rebuild": "reassemble", "restock_zero": "reassemble",
                "재조립": "reassemble",
                # v2.3.59 — 검수 패키지 재포장(프레임·콘택트시트·검수보고 다시)
                "repack": "repack", "repack_task": "repack", "repack-report": "repack",
                "refresh_report": "repack", "repack_report": "repack", "재포장": "repack",
                "검수보고 새로": "repack", "검수패키지 새로": "repack",
                # v2.3.62 — 🔊 기존 영상 잡음(지지직) 제거 + 음량 보정 재수리
                "audio_fix": "audio_fix", "audiofix": "audio_fix", "audio-fix": "audio_fix",
                "audio_clean": "audio_fix", "audio_repair": "audio_fix",
                "fix_audio": "audio_fix", "noise_fix": "audio_fix",
                "잡음제거": "audio_fix", "오디오수리": "audio_fix",
                # v2.3.65 — 🎤 보이스 비교 샘플 (Gemini 무료 TTS · Typecast 용식 캐시 · 로컬 Qwen3-TTS)
                "voice_sample": "voice_sample", "voicesample": "voice_sample",
                "voice-sample": "voice_sample", "voice_compare": "voice_sample",
                "voicecompare": "voice_sample", "voice_compare_sample": "voice_sample",
                "보이스비교": "voice_sample", "보이스샘플": "voice_sample",
                "목소리비교": "voice_sample", "보이스 샘플": "voice_sample",
                # v2.3.67 — 🎬 0원 9:16 단면도·기계장치 애니메이션 쇼츠 (elevator_safety_drop)
                "cutaway_shorts": "cutaway_shorts", "cutawayshorts": "cutaway_shorts",
                "cutaway-shorts": "cutaway_shorts", "cutaway": "cutaway_shorts",
                "cutaway_anim": "cutaway_shorts", "단면도쇼츠": "cutaway_shorts",
                "단면도 쇼츠": "cutaway_shorts", "애니쇼츠": "cutaway_shorts"}
AUTO_TOPICS = ("auto", "자동", "자동선택", "자동 선택", "알아서", "random", "*", "any", "아무거나", "랜덤")
# 이 필드들이 하나도 없으면 '한 줄 지시'로 보고 알고보면 TV 8~9분 미드롤 기본값을 채운다
_ONELINE_FIELDS = ("mode", "style", "modeKey", "minutes", "count", "publishMode", "action",
                   "upload", "paceSchedule", "sceneSec", "shorts", "startDate", "intervalDays",
                   "hour", "imageEngine", "voiceEngine", "freeOnly", "paidImage", "lowCost",
                   "rate", "pitch", "preset", "category", "source", "format", "seedKey",
                   "typecastVoiceId", "typecastModel", "typecastTempo", "typecastEmotion",
                   "explainImageEngine", "paidExplainCount", "noStockFallback", "folder")
ONELINE_MINUTES = 9          # 8~9분(중간광고 · 8분 30초 목표 · 4,400~5,000자)
ONELINE_MODE = "health"      # 알고보면 TV
# v2.3.20 — 원격 명령에서 그림 엔진 고르기 (유료 nano3/flash · 무료 free/hf/photo)
IMAGE_ENGINES = ("free", "photo", "hf", "nano3", "flash", "local_graphic")
# v2.3.54 — 핵심 원리 유료 AI 설명 그림(Nano Banana 3) — health+curiosity 전용 · 25~30컷 · 하드 캡 30
EXPLAIN_ENGINES = ("nano3", "free")
PAID_EXPLAIN_MIN = 25
PAID_EXPLAIN_MAX = 30
PAID_EXPLAIN_TARGET = 28
UA = "HistoryMaker-Remote/2.3.12 (python-urllib)"

# publishMode → 기존 자동 모드 action
PUBLISH_ACTIONS = {
    "youtube_schedule": "scheduled", "scheduled": "scheduled",
    "youtube_unlisted": "unlisted", "unlisted": "unlisted",
    # v2.3.42 — 즉시 공개 업로드 (upload_task · auto_batch 공용)
    "public": "public", "youtube_public": "public",
    "local": "local", "none": "local", "": "local",
}
COUNTS = (1, 3, 5)
MINUTES = (5, 15, 30, 60)
MIDROLL_MINUTES = 9          # v2.3.41 — 8~9분(중간광고·미드롤) 프로필 (health 모드)
PACES = (18, 12, 8)
# v2.3.23 — 원격 명령에서 고르는 제작 스타일/모드 (mode 또는 style 키로 받는다)
SELECT_MODES = ("history", "story", "stickman", "sleep", "chart", "infographic", "health")
_MODE_ALIASES = {
    "sleep": "sleep", "수면": "sleep", "수면낭독": "sleep", "수면 낭독": "sleep",
    "낭독": "sleep", "잠잘때": "sleep",
    "chart": "chart", "차트": "chart", "랭킹": "chart", "랭킹차트": "chart",
    "랭킹 차트": "chart", "차트모드": "chart",
    "stickman": "stickman", "스틱맨": "stickman", "스틱맨 비교": "stickman", "졸라맨": "stickman",
    "story": "story", "스토리": "story", "웹툰": "story",
    "history": "history", "역사": "history", "다큐": "history",
    # v2.3.28 — 📋 인포그래픽 다큐 (요약카드·핵심라벨)
    "infographic": "infographic", "info": "infographic", "인포그래픽": "infographic",
    "인포그래픽 다큐": "infographic", "인포그래픽다큐": "infographic", "요약카드": "infographic",
    "핵심라벨": "infographic", "방구석인류": "infographic", "방구석": "infographic",
    # v2.3.29 — 💪 건강·운동 도표 (건강창고)
    "health": "health", "fitness_board": "health", "fitness-board": "health", "fitness": "health",
    "건강": "health", "건강시간": "health", "건강창고": "health", "건강 도표": "health",
    "알고보면": "health", "알고보면 tv": "health", "알고보면 TV": "health",
    "알고보면 도표": "health", "알고보면도표": "health",
    "건강도표": "health", "운동": "health", "헬스": "health",
}


def clamp_mode(v):
    """mode/style 값 → 모드 키. 모르는 값·빈 값은 ''(이번 명령에서는 PC 설정 유지)."""
    key = str(v or "").strip().lower()
    if not key:
        return ""
    if key in SELECT_MODES:
        return key
    return _MODE_ALIASES.get(str(v or "").strip()) or _MODE_ALIASES.get(key) or ""

_LOCK = threading.Lock()
_STATE = {
    "enabled": True,
    "lastCheck": "",
    "lastResult": "",      # idle | ran | busy | ignored | error
    "lastId": "",
    "lastTitle": "",
    "lastAt": "",
    "lastError": "",
    "current": "",         # 실행 중인 명령 설명
    "lastMessage": "",
}
_POLLS = {}                # id → 기다린 횟수 (실행 중이라 미룬 경우)
_REPORTED = set()          # 이번 실행에서 이미 콘솔에 알린 id (같은 경고 반복 방지)


def _now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _nearest(value, allowed, default):
    try:
        v = int(value)
    except Exception:
        return default
    if v in allowed:
        return v
    return min(allowed, key=lambda x: (abs(x - v), -x))


def clamp_count(v):
    """1·3·5편만 지원 — 2편처럼 어중간한 값은 가장 가까운 값으로."""
    return _nearest(v, COUNTS, 1)


def clamp_minutes(v):
    """v2.3.41 — 8~9분(미드롤) 값은 9로 그대로 둔다.

    v2.3.39 에서 health 본편 기본이 8~9분(중간광고)으로 바뀌었지만 원격 명령 쪽
    클램프가 5·15·30·60만 알아서 minutes: 9 가 5(5~6분 판)로 잘렸다.
    8 이상 10 미만은 미드롤(9)로 통과시키고, 나머지는 기존대로 가까운 값으로.
    """
    try:
        n = float(v)
    except Exception:
        n = None
    if n is not None and 8.0 <= n < 10.0:
        return MIDROLL_MINUTES
    return _nearest(v, MINUTES, 5)


def clamp_scene_sec(v):
    return _nearest(v, PACES, 12)


def clamp_interval(v):
    return _nearest(v, (1, 2, 3), 1)


def clamp_hour(v):
    try:
        h = int(v)
    except Exception:
        return 10
    return h if 0 <= h <= 23 else 10


def publish_action(mode):
    key = str(mode or "").strip().lower()
    return PUBLISH_ACTIONS.get(key, "local")


def clamp_opening_clips(v):
    """오프닝 컷 수 — 3컷이면 3, 그 밖의 값은 1컷(가장 싼 쪽). v2.3.12"""
    try:
        return 3 if int(v) == 3 else 1
    except Exception:
        return 1


def clamp_image_look(v):
    """그림 화풍 — v2.3.16. cinematic(실사 영화 스틸, 기본) | editorial(옛 다큐 일러스트)"""
    key = str(v or "").strip().lower()
    return "editorial" if key in ("editorial", "illustration", "illust", "paint") else "cinematic"


def clamp_image_engine(v):
    """그림 엔진 — v2.3.20. 모르는 값·빈 값은 ''(생략)."""
    key = str(v or "").strip().lower()
    return key if key in IMAGE_ENGINES else ""


def clamp_voice_engine(v):
    """성우 엔진 — v2.3.14. gemini(0원 다큐 성우) | free(0원 자동) | edge(edge-tts 고정) | elevenlabs | typecast | auto"""
    key = str(v or "").strip().lower()
    return key if key in ("gemini", "free", "edge", "elevenlabs", "typecast", "auto") else "auto"


def clamp_explain_engine(v):
    """v2.3.54 — 핵심 원리 설명 그림 엔진. nano3(유료 Nano Banana 3) | free(무료) | ''(생략)."""
    key = str(v or "").strip().lower()
    if key in ("nano3", "nano", "nano-banana-3", "nano_banana_3", "nanobanana3",
               "gemini-nano-banana-3", "paid"):
        return "nano3"
    if key in ("free", "off", "none", "0", "false", "무료"):
        return "free"
    return ""


def clamp_paid_explain_count(v):
    """v2.3.54 — 유료 AI 설명 그림 장수 (1~30 · 하드 캡 30). 없거나 틀리면 None.

    · 알고보면 TV(curiosity) 25~30컷 · 머니체크 TV 15~20컷 처럼 채널마다 다르게 보낼 수 있게 하한은 1.
    """
    if v is None or str(v).strip() == "":
        return None
    try:
        n = int(float(str(v).strip()))
    except Exception:
        return None
    return max(1, min(PAID_EXPLAIN_MAX, n))


def clamp_duration_scale(v):
    """v2.3.67 — cutaway_shorts 미리보기 길이 배율(0.1~2.0). 없거나 틀리면 None."""
    if v is None or str(v).strip() == "":
        return None
    try:
        f = float(v)
    except Exception:
        return None
    if f <= 0 or f != f:
        return None
    return round(max(0.1, min(2.0, f)), 3)


def clamp_tempo(v):
    """v2.3.52 — Typecast 말 빠르기(0.5~2.0). 없거나 틀리면 None(PC 설정 유지)."""
    if v is None or str(v).strip() == "":
        return None
    try:
        f = float(v)
    except Exception:
        return None
    return max(0.5, min(2.0, round(f, 2)))


# ------------------------------------------------------------------ 버전 비교 (minVersion)
def app_version():
    """지금 켜져 있는 프로그램 버전."""
    try:
        from . import version as version_mod
        return str(getattr(version_mod, "VERSION", "") or "")
    except Exception:
        return ""


def version_tuple(text):
    try:
        from . import updater as updater_mod
        return updater_mod.parse_version(text)
    except Exception:
        return (0, 0, 0, 0)


def version_ok(min_version, current=None):
    """minVersion 이 비어 있으면 언제나 True. 지금 버전이 그보다 낮으면 False (v2.3.12)."""
    need = str(min_version or "").strip()
    if not need:
        return True
    return version_tuple(current or app_version()) >= version_tuple(need)


# ------------------------------------------------------------------ 명령 해석
def normalize(raw):
    """remote_cmd.json의 한 항목 → 실행에 필요한 값만 추린 dict. 형식이 틀리면 None."""
    if not isinstance(raw, dict):
        return None
    cid = str(raw.get("id") or raw.get("commandId") or "").strip()
    if not cid or len(cid) > 120:
        return None
    if any(ch in cid for ch in "\r\n\t"):
        return None
    kind = str(raw.get("kind") or raw.get("type") or "auto_batch").strip().lower()
    kind = KIND_ALIASES.get(kind, kind)
    topic_raw = str(raw.get("topic") or raw.get("input") or "").strip()[:200]
    auto_topic = topic_raw.strip().lower() in AUTO_TOPICS
    if auto_topic:
        topic_raw = ""
    one_shot = not any(k in raw for k in _ONELINE_FIELDS)
    return {
        "id": cid,
        "kind": kind,
        "supported": kind in KINDS,
        "approved": bool(raw.get("approved", False)),
        "created": str(raw.get("created") or raw.get("at") or "")[:40],
        "note": str(raw.get("note") or raw.get("message") or "").strip()[:200],
        # v2.3.9 — 불량·미리보기 영상 정리(clean_previews)는 confirm=true 일 때만 실제로 옮긴다
        "confirm": bool(raw.get("confirm", False)),
        "names": [str(x).strip()[:80] for x in (raw.get("names") or []) if str(x or "").strip()][:20]
                 if isinstance(raw.get("names") or [], list) else [],
        "topic": topic_raw,
        # v2.3.41 — "auto" 는 자동 선택(축 로테이션) · 한 줄 지시면 모드·분량 기본값을 채운다
        "autoTopic": bool(auto_topic),
        "oneShot": bool(one_shot),
        # v2.3.41 — 다채널: channel_id 로 채널 프로필을 고른다 (없으면 활성 채널)
        "channelId": str(raw.get("channel_id") or raw.get("channelId") or raw.get("channel") or "").strip()[:60],
        "category": str(raw.get("category") or raw.get("field") or "").strip()[:40],
        # v2.3.8 — source: "jaldeutse" 면 잘듣세 채널에서 아직 안 만든 영상을 골라 제작
        "source": str(raw.get("source") or raw.get("channel") or "").strip()[:60],
        "count": clamp_count(raw.get("count")),
        "minutes": (30 if (str(raw.get("mode") or raw.get("style") or "").strip().lower() in ("sleep", "수면", "수면 낭독", "수면낭독") and raw.get("minutes") is None)
                    else clamp_minutes(raw.get("minutes"))),
        "mode": clamp_mode(raw.get("mode") or raw.get("style") or raw.get("modeKey")),
        "preset": str(raw.get("preset") or raw.get("storyPreset") or "").strip()[:40],
        # v2.3.28 — 저비용 그림 재활용 옵션(없으면 None = PC 설정 유지)
        "lowCost": (bool(raw.get("lowCost")) if raw.get("lowCost") is not None else None),
        "rate": str(raw.get("rate") or "").strip()[:12],
        "pitch": str(raw.get("pitch") or "").strip()[:12],
        "sceneSec": clamp_scene_sec(raw.get("sceneSec")),
        "action": publish_action(raw.get("publishMode") or raw.get("action") or raw.get("mode")),
        "shorts": bool(raw.get("shorts", True)),
        "startDate": str(raw.get("startDate") or "")[:20],
        "intervalDays": clamp_interval(raw.get("intervalDays")),
        "hour": clamp_hour(raw.get("hour")),
        # v2.3.12 — 오프닝 움직이는 영상·컷 수 (없으면 None = 이 PC 설정 그대로 둔다)
        "veoOpening": (bool(raw.get("veoOpening")) if raw.get("veoOpening") is not None else None),
        "openingClips": (clamp_opening_clips(raw.get("openingClips"))
                         if raw.get("openingClips") is not None else None),
        # v2.3.14 — 성우 엔진·Gemini 목소리·0원 고정 (없으면 None = 이 PC 설정 그대로)
        "voiceEngine": (clamp_voice_engine(raw.get("voiceEngine"))
                        if raw.get("voiceEngine") is not None else None),
        "geminiVoice": str(raw.get("geminiVoice") or raw.get("voiceName") or "").strip()[:40],
        # v2.3.52 — Typecast 1편(lfRfBEGmkd8) 성우·톤 고정값을 원격 명령에 실어 보낸다
        "typecastVoiceId": str(raw.get("typecastVoiceId") or "").strip()[:60],
        "typecastModel": str(raw.get("typecastModel") or "").strip()[:20],
        "typecastTempo": clamp_tempo(raw.get("typecastTempo")),
        "typecastEmotion": str(raw.get("typecastEmotion") or "").strip()[:24],
        # v2.3.54 — 핵심 원리 유료 AI 설명 그림 (health+curiosity 전용 · Nano Banana 3 · 최대 30장)
        "explainImageEngine": (clamp_explain_engine(raw.get("explainImageEngine") or raw.get("paidExplainEngine"))
                               if raw.get("explainImageEngine") is not None or raw.get("paidExplainEngine") is not None
                               else None),
        "paidExplainCount": clamp_paid_explain_count(raw.get("paidExplainCount")),
        "freeOnly": (bool(raw.get("freeOnly")) if raw.get("freeOnly") is not None else None),
        "paidImage": (bool(raw.get("paidImage")) if raw.get("paidImage") is not None else None),
        # v2.3.12 — 이 버전보다 낮은 PC는 실행하지 않고 기다린다 ("2.3.12") 
        "minVersion": str(raw.get("minVersion") or "").strip()[:20],
        # v2.3.16 — 그림 화풍 (없으면 None = 이 PC 설정 그대로)
        "imageLook": (clamp_image_look(raw.get("imageLook"))
                      if raw.get("imageLook") is not None else None),
        # v2.3.20 — 그림 엔진 (free · photo · hf · nano3 · flash, 없으면 '' = 이번 명령에서는 바꾸지 않음)
        "imageEngine": clamp_image_engine(raw.get("imageEngine") or raw.get("image")),
        # v2.3.88 — 오디오북 라디오 레이아웃 (audiobook | photo · 없으면 '' = PC/기본값)
        "layout": str(raw.get("layout") or raw.get("videoLayout") or "").strip().lower()[:20],
        # v2.3.32 — 건강창고 비축 페이스(본편 2일 · 쇼츠 1일) 기본 스케줄 (없으면 None = PC 설정)
        "paceSchedule": (bool(raw.get("paceSchedule")) if raw.get("paceSchedule") is not None else None),
        # v2.3.32 — 자동 업로드 스위치. 기본은 False(안전) — true 를 명시해야만 업로드한다.
        "upload": (raw.get("upload") is True),
        # v2.3.79 — 썸네일 배지 on/off. 전에는 normalize·build_request 가 이 값을 버려서
        #   명령에 "thumbnailBadge": "off" 를 넣어도 서버까지 전달되지 않았다.
        "thumbnailBadge": (("off" if raw.get("thumbnailBadge") is False else
                            ("on" if raw.get("thumbnailBadge") is True else
                             str(raw.get("thumbnailBadge")).strip().lower()[:12]))
                           if raw.get("thumbnailBadge") is not None else None),
        # v2.3.42 — 원격 업로드(upload_task): 완성된 로컬 작업(taskId = 제작이력 batch id)을 올린다
        "taskId": str(raw.get("taskId") or raw.get("task_id") or raw.get("batchId") or "").strip()[:80],
        # v2.3.48 — reshorts_task: taskId 대신 본편 videoId 로도 대상을 찾는다
        "videoId": str(raw.get("videoId") or raw.get("video_id") or "").strip()[:40],
        # v2.3.87 — video_privacy: 이미 올린 영상의 공개 상태 (unlisted · private · public)
        "privacy": str(raw.get("privacy") or raw.get("privacyStatus") or "").strip().lower()[:12],
        # v2.3.91 — video_thumbnail: 이미 올린 영상의 썸네일만 바꾼다 (imageUrl 의 그림으로 thumbnails.set)
        "imageUrl": str(raw.get("imageUrl") or raw.get("image_url") or raw.get("thumbUrl")
                        or raw.get("thumbnailUrl") or "").strip()[:600],
        "publishMode": str(raw.get("publishMode") or raw.get("publish_mode") or "").strip().lower()[:30],
        "publishAt": str(raw.get("publishAt") or raw.get("publish_at") or "").strip()[:40],
        "force": (raw.get("force") is True),
        "comment": bool(raw.get("comment", True)),
        # v2.3.58 — 무료 스톡 0% 모드 (Pixabay 실사 스톡 완전 차단 · AI 그림 + 핵심 문구 카드만)
        "noStockFallback": (bool(raw.get("noStockFallback")) if raw.get("noStockFallback") is not None else None),
        # v2.3.58 — reassemble: 재조립할 대상 폴더 (폴더 이름 또는 경로)
        "folder": str(raw.get("folder") or raw.get("targetFolder") or
                        (raw.get("target") if str(raw.get("target") or "").strip().lower()
                         not in ("shorts", "main", "short", "long", "video") else "") or "").strip()[:200],
        # v2.3.61 — reassemble: 장면 부분집합만 남겨 다시 묶기 (예 [1..13, 28] 또는 "1-13,28")
        "keepScenes": (raw.get("keepScenes") if isinstance(raw.get("keepScenes"), (list, tuple, str)) else None),
        # v2.3.62 — audio_fix: 쇼츠/본편 고르기 · 재기만(analysisOnly) · 필터 직접 지정
        "target": str(raw.get("target") or raw.get("which") or "shorts").strip().lower()[:20],
        "analysisOnly": bool(raw.get("analysisOnly") or raw.get("analyzeOnly") or raw.get("dryRun")),
        "filter": str(raw.get("filter") or "").strip()[:600],
        "episode": (int(raw.get("episode")) if str(raw.get("episode") or "").strip().isdigit() else None),
        # v2.3.65 — voice_sample: 읽을 문장(선택) · Typecast 캐시 음성 경로(선택) · 밀크 비교 옵션
        "sampleText": str(raw.get("text") or raw.get("sampleText") or raw.get("sentence") or "").strip()[:400],
        "typecastSource": str(raw.get("typecastSource") or raw.get("typecastPath") or "").strip()[:300],
        # v2.3.65 — curiosity 2~3분 고밀도 타겟 옵션(28장 AI 그림이 말하는 문장 거의 다 덮게)
        "curiosityDense": (bool(raw.get("curiosityDense")) if raw.get("curiosityDense") is not None
                          else (bool(raw.get("dense")) if raw.get("dense") is not None else None)),
        # v2.3.65 — 무료 Wan 2.2 움직임 컷 수(앞 3컷 · 0원) · 끄기 선택
        "hfMotion": (bool(raw.get("hfMotion")) if raw.get("hfMotion") is not None else None),
        # v2.3.67 — cutaway_shorts: 단면도 애니메이션 장면 id · 제목·설명·태그 · 길이 배율(미리보기)
        "scene": str(raw.get("scene") or raw.get("sceneId") or raw.get("template") or "").strip()[:60],
        "title": str(raw.get("title") or "").strip()[:160],
        "description": str(raw.get("description") or raw.get("desc") or "").strip()[:2000],
        "tags": ([str(x).strip()[:40] for x in (raw.get("tags") or []) if str(x or "").strip()][:30]
                 if isinstance(raw.get("tags"), list) else []),
        "durationScale": clamp_duration_scale(raw.get("durationScale")),
    }


def parse_payload(payload):
    """remote_cmd.json 전체 → 명령 리스트.

    지원 형식
      {"commands": [ {...}, ... ]}   (권장)
      {"command": {...}}
      {...}                          (명령 하나만)
      [ {...}, ... ]
      상단 "enabled": false → 빈 목록 (전체 중지)
    """
    if payload is None:
        return []
    if isinstance(payload, (bytes, bytearray)):
        payload = payload.decode("utf-8-sig", "replace")
    if isinstance(payload, str):
        text = payload.strip()
        if not text:
            return []
        try:
            payload = json.loads(text)
        except Exception:
            return []
    if isinstance(payload, dict):
        if payload.get("enabled") is False:
            return []
        for key in ("commands", "cmds", "queue", "items"):
            v = payload.get(key)
            if isinstance(v, list):
                items = v
                break
        else:
            inner = payload.get("command")
            items = [inner] if isinstance(inner, dict) else [payload]
    elif isinstance(payload, list):
        items = payload
    else:
        return []
    out = []
    for it in items:
        c = normalize(it)
        if c:
            out.append(c)
    return out


def build_request(cmd):
    """명령 → /api/auto/start 와 같은 형태의 요청 dict."""
    cmd = cmd or {}
    req = {
        "count": clamp_count(cmd.get("count")),
        "input": str(cmd.get("topic") or "").strip(),
        "source": str(cmd.get("source") or "").strip(),
        "category": str(cmd.get("category") or "").strip(),
        "minutes": clamp_minutes(cmd.get("minutes")),
        "action": publish_action(cmd.get("action") or cmd.get("publishMode")),
        "sceneSec": clamp_scene_sec(cmd.get("sceneSec")),
        "shorts": bool(cmd.get("shorts", True)),
        "startDate": str(cmd.get("startDate") or "").strip(),
        "intervalDays": clamp_interval(cmd.get("intervalDays")),
        "hour": clamp_hour(cmd.get("hour")),
    }
    # v2.3.41 — 한 줄 지시 완주 기본값: 알고보면 TV · 8~9분(8분 30초) · 1편 · 내 PC 저장(안전)
    if cmd.get("oneShot"):
        req.update({"mode": ONELINE_MODE, "minutes": ONELINE_MINUTES, "count": 1,
                    "action": "local", "shorts": True, "oneShot": True})
    # v2.3.41 — 채널 프로필 (channel_id 지정 · 미지정이면 서버가 활성 채널로 채운다)
    if str(cmd.get("channelId") or "").strip():
        req["channelId"] = str(cmd.get("channelId")).strip()[:60]
    # v2.3.23 — 제작 스타일/프리셋 (sleep · chart · stickman …) — 있을 때만 싣는다
    if cmd.get("mode"):
        req["mode"] = clamp_mode(cmd.get("mode"))
    # v2.3.28 — 일반 다큐 모드(역사·인포그래픽 등)는 정속(+0% / +0Hz) 기본값을 명시해 내려 보낸다.
    #   수면 낭독만 느린 프로파일(-10% · -8Hz)을 쓴다.
    _m = req.get("mode") or ""
    if _m and _m != "sleep":
        req["rate"] = str(cmd.get("rate") or "").strip() or "+0%"
        req["pitch"] = str(cmd.get("pitch") or "").strip() or "+0Hz"
    if cmd.get("lowCost") is not None:
        req["lowCost"] = bool(cmd.get("lowCost"))
    if str(cmd.get("preset") or "").strip():
        req["preset"] = str(cmd.get("preset")).strip()[:40]
    # v2.3.12 — 값이 있을 때만 싣는다 (생략 = PC 설정 유지)
    if cmd.get("veoOpening") is not None:
        req["veoOpening"] = bool(cmd.get("veoOpening"))
    if cmd.get("openingClips") is not None:
        req["openingClips"] = clamp_opening_clips(cmd.get("openingClips"))
    # v2.3.14 — 성우 엔진·목소리·0원 고정
    if cmd.get("voiceEngine") is not None:
        req["voiceEngine"] = clamp_voice_engine(cmd.get("voiceEngine"))
    if str(cmd.get("geminiVoice") or "").strip():
        req["geminiVoice"] = str(cmd.get("geminiVoice")).strip()[:40]
    if str(cmd.get("typecastVoiceId") or "").strip():
        req["typecastVoiceId"] = str(cmd.get("typecastVoiceId")).strip()[:60]
    if str(cmd.get("typecastModel") or "").strip():
        req["typecastModel"] = str(cmd.get("typecastModel")).strip()[:20]
    if cmd.get("typecastTempo") is not None:
        req["typecastTempo"] = clamp_tempo(cmd.get("typecastTempo"))
    if str(cmd.get("typecastEmotion") or "").strip():
        req["typecastEmotion"] = str(cmd.get("typecastEmotion")).strip()[:24]
    # v2.3.54 — 핵심 원리 유료 AI 설명 그림 (explainImageEngine · paidExplainCount)
    if cmd.get("explainImageEngine") is not None:
        _ee = clamp_explain_engine(cmd.get("explainImageEngine"))
        req["explainImageEngine"] = "nano3" if _ee == "nano3" else ("free" if _ee == "free" else "")
    if cmd.get("paidExplainCount") is not None:
        _pc = clamp_paid_explain_count(cmd.get("paidExplainCount"))
        if _pc is not None:
            req["paidExplainCount"] = _pc
    if cmd.get("freeOnly") is not None:
        req["freeOnly"] = bool(cmd.get("freeOnly"))
    if cmd.get("paidImage") is not None:
        req["paidImage"] = bool(cmd.get("paidImage"))
    # v2.3.65 — curiosity 2~3분 고밀도 · 무료 Wan 2.2 움직임 (명시된 경우에만)
    if cmd.get("curiosityDense") is not None:
        req["curiosityDense"] = bool(cmd.get("curiosityDense"))
    if cmd.get("hfMotion") is not None:
        req["hfMotion"] = bool(cmd.get("hfMotion"))
    if cmd.get("imageLook"):                     # v2.3.16 — 화풍
        req["imageLook"] = clamp_image_look(cmd.get("imageLook"))
    if cmd.get("imageEngine"):                   # v2.3.20 — 그림 엔진
        req["imageEngine"] = clamp_image_engine(cmd.get("imageEngine"))
    if str(cmd.get("layout") or "").strip():    # v2.3.88 — 오디오북 라디오 레이아웃
        req["layout"] = str(cmd.get("layout")).strip().lower()[:20]
    if cmd.get("paceSchedule") is not None:
        req["paceSchedule"] = bool(cmd.get("paceSchedule"))
    # v2.3.58 — 무료 스톡 0% 모드 (명시된 경우에만 싣는다)
    if cmd.get("noStockFallback") is not None:
        req["noStockFallback"] = bool(cmd.get("noStockFallback"))
    if cmd.get("upload") is True:                # v2.3.32 — 명시적으로 true 일 때만
        req["upload"] = True
    # v2.3.79 — 썸네일 배지 on/off 를 요청에도 그대로 싣는다 (전에는 명령에서 버려져 "off" 가 무시됐다)
    if cmd.get("thumbnailBadge") is not None:
        req["thumbnailBadge"] = str(cmd.get("thumbnailBadge")).strip().lower()[:12]
    # v2.3.42 — upload_task 매개변수 되돌려 싣기 (서버 _remote_execute 가 사용)
    if str(cmd.get("taskId") or "").strip():
        req["taskId"] = str(cmd.get("taskId")).strip()[:80]
        req["publishMode"] = str(cmd.get("publishMode") or "").strip().lower()[:30]
        if str(cmd.get("publishAt") or "").strip():
            req["publishAt"] = str(cmd.get("publishAt")).strip()[:40]
        if cmd.get("force") is True:
            req["force"] = True
        if cmd.get("comment") is False:
            req["comment"] = False
        if cmd.get("episode"):
            req["episode"] = cmd.get("episode")
    return req


def command_label(cmd):
    """헤더에 짧게 보여 줄 이름."""
    cmd = cmd or {}
    if str(cmd.get("kind") or "") in ("stop", "cancel"):
        return "제작 중지"
    if str(cmd.get("kind") or "") == "clean_previews":
        return "미리보기·불량 영상 정리" + (" (실행)" if cmd.get("confirm") else " (미리보기)")
    if str(cmd.get("kind") or "") == "upload_task":
        tid = str(cmd.get("taskId") or "").strip() or "taskId 없음"
        pm = str(cmd.get("publishMode") or "").strip() or "?"
        return "📤 원격 업로드 · %s (%s)" % (tid[:36], pm)
    if str(cmd.get("kind") or "") == "reshorts_task":
        tid = str(cmd.get("taskId") or cmd.get("videoId") or "").strip() or "대상 없음"
        pm = str(cmd.get("publishMode") or "").strip() or "?"
        return "🔁 쇼츠 재굽기 · %s (%s)" % (tid[:36], pm)
    if str(cmd.get("kind") or "") == "repack":
        fld = str(cmd.get("folder") or cmd.get("taskId") or "").strip() or "대상 없음"
        return "📦 검수 패키지 새로 만들기 · %s" % os.path.basename(fld.replace("\\", "/").rstrip("/"))[:36]
    if str(cmd.get("kind") or "") == "reassemble":
        fld = str(cmd.get("folder") or cmd.get("taskId") or "").strip() or "대상 없음"
        pm = str(cmd.get("publishMode") or "").strip() or "?"
        ks = cmd.get("keepScenes")
        ktag = ""
        if isinstance(ks, (list, tuple)) and ks:
            ktag = " · %d장면만" % len(ks)
        elif isinstance(ks, str) and ks.strip():
            ktag = " · %s" % ks.strip()[:24]
        return "🧩 무료 스톡 0%% 재조립%s · %s (%s)" % (ktag, os.path.basename(fld.replace("\\", "/").rstrip("/"))[:36], pm)
    if str(cmd.get("kind") or "") == "audio_fix":
        fld = str(cmd.get("folder") or cmd.get("videoId") or "").strip() or "대상 없음"
        tg = "쇼츠" if str(cmd.get("target") or "shorts").lower() == "shorts" else "본편"
        if cmd.get("analysisOnly"):
            return "🔎 오디오 재기만 · %s" % os.path.basename(fld.replace("\\", "/").rstrip("/"))[:36]
        pm = str(cmd.get("publishMode") or "").strip() or "?"
        return "🔊 오디오 잡음 수리 · %s · %s (%s)" % (
            tg, os.path.basename(fld.replace("\\", "/").rstrip("/"))[:36], pm)
    if str(cmd.get("kind") or "") == "voice_sample":
        tx = str(cmd.get("sampleText") or cmd.get("text") or "").strip()
        return "🎤 보이스 비교 샘플 (Gemini 무료 · Typecast 용식 · Qwen3 · 0원)%s" % (
            (" · " + tx[:24]) if tx else "")
    if str(cmd.get("kind") or "") == "cutaway_shorts":
        sc = str(cmd.get("scene") or "elevator_safety_drop").strip()
        tt = str(cmd.get("title") or "").strip()
        pm = str(cmd.get("publishMode") or cmd.get("action") or "").strip() or "?"
        return "🎬 단면도 애니 쇼츠 · %s%s (%s)" % (sc[:24], (" · " + tt[:24]) if tt else "", pm)
    if str(cmd.get("kind") or "") == "video_privacy":
        return "🔒 원격 공개상태 · %s → %s" % (str(cmd.get("videoId") or "?")[:16],
                                              str(cmd.get("privacy") or "unlisted")[:12])
    if str(cmd.get("kind") or "") == "video_thumbnail":
        return "🖼 원격 썸네일 교체 · %s" % str(cmd.get("videoId") or "?")[:16]
    topic = str(cmd.get("topic") or "").strip()
    n = clamp_count(cmd.get("count"))
    if cmd.get("oneShot"):
        if topic:
            return "🔥 1줄 제작 · %s" % topic[:30]
        return "🔥 1줄 제작 · 주제 자동(3축 로테이션)"
    if not topic and str(cmd.get("source") or "").strip():
        topic = "%s 채널" % str(cmd.get("source")).strip()[:20]
    if str(cmd.get("mode") or "") in SELECT_MODES:
        mlab = {"sleep": "수면 낭독", "chart": "랭킹 차트", "stickman": "스틱맨",
                "story": "웹툰 스토리", "history": "역사 다큐", "infographic": "인포그래픽 다큐",
                "health": "건강 도표"}[str(cmd.get("mode"))]
        if topic:
            return "[%s] %s%s" % (mlab, topic[:24], " · %d편" % n if n > 1 else "")
        return "[%s] 주제 자동 선정 · %d편" % (mlab, n)
    if topic:
        return "%s · %d편" % (topic[:24], n) if n > 1 else topic[:34]
    return "주제 자동 선정 · %d편" % n


# ------------------------------------------------------------------ 처리 기록
def seen_path(path=None):
    return path or SEEN_PATH


def load_seen(path=None):
    d = util.read_json(seen_path(path), {})
    if not isinstance(d, dict):
        return {}
    seen = d.get("seen")
    if isinstance(seen, dict):
        return seen
    # 예전 형식(리스트)도 읽어 준다
    if isinstance(d.get("ids"), list):
        return {str(x): {"at": "", "status": "done"} for x in d["ids"]}
    return {}


def mark_seen(cmd, status="done", detail=None, path=None):
    """처리한 명령 id를 남긴다. 실패해도 실행 자체를 막지는 않는다."""
    p = seen_path(path)
    with _LOCK:
        seen = load_seen(p)
        cid = str((cmd or {}).get("id") or "").strip()
        if not cid:
            return seen
        seen[cid] = {"at": _now_text(), "status": str(status), "detail": detail or {}}
        if len(seen) > SEEN_MAX:
            for k in sorted(seen, key=lambda x: str((seen.get(x) or {}).get("at") or ""))[:len(seen) - SEEN_MAX]:
                seen.pop(k, None)
        try:
            util.write_json(p, {"seen": seen, "updated": _now_text()})
        except Exception:
            pass
        return seen


def is_seen(cmd, path=None):
    cid = str((cmd or {}).get("id") or "").strip()
    return bool(cid) and cid in load_seen(path)


# ------------------------------------------------------------------ 상태(화면)
def _reset_state_for_tests():
    with _LOCK:
        for k in ("lastCheck", "lastResult", "lastId", "lastTitle", "lastAt",
                  "lastError", "current", "lastMessage"):
            _STATE[k] = ""
        _POLLS.clear()
        _REPORTED.clear()


def status(enabled=True, path=None):
    with _LOCK:
        st = dict(_STATE)
    st["enabled"] = bool(enabled)
    st["url"] = CMD_URL
    st["interval"] = INTERVAL
    st["seenCount"] = len(load_seen(path))
    # 실패는 30분 동안만 눈에 띄게 (그 뒤로는 조용히 대기)
    if st["lastResult"] in ("error", "failed") and st.get("lastAt"):
        try:
            from datetime import datetime
            then = datetime.strptime(st["lastAt"], "%Y-%m-%d %H:%M:%S")
            if (datetime.now() - then).total_seconds() > 1800:
                st["lastResult"] = "idle"
                st["lastError"] = ""
        except Exception:
            pass
    return st


def _set(**kw):
    with _LOCK:
        _STATE.update(kw)


def set_progress(message=""):
    """실행 중인 원격 명령의 진행 메시지(업로드 %)를 바꿔 둔다 — history_state.json 의 remote.lastMessage 로 나간다."""
    with _LOCK:
        _STATE["lastMessage"] = str(message or "")[:200]
        return dict(_STATE)


# ------------------------------------------------------------------ 원격 읽기
def cache_bust(url, now=None):
    """raw.githubusercontent.com 의 5분 CDN 캐시를 피하려고 매 요청에 ?t=<시각> 을 붙인다."""
    u = str(url or "")
    if not u:
        return u
    t = int(now if now is not None else time.time())
    if re.search(r"([?&])t=\d+", u):
        return re.sub(r"([?&])t=\d+", r"\g<1>t=%d" % t, u, count=1)
    sep = "&" if "?" in u else "?"
    return "%s%st=%d" % (u, sep, t)


def fetch(url=None, timeout=TIMEOUT):
    """remote_cmd.json을 읽는다. 404(아직 없음)는 오류가 아니라 '명령 없음'."""
    url = url or CMD_URL
    req = urllib.request.Request(cache_bust(url), headers={
        "User-Agent": UA, "Accept": "application/json",
        "Cache-Control": "no-cache, no-store, max-age=0", "Pragma": "no-cache"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if getattr(r, "status", 200) != 200:
                return None, "HTTP %s" % getattr(r, "status", "?")
            raw = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as ex:
        if ex.code == 404:
            return "", ""          # 아직 올라온 명령 파일이 없음
        return None, "원격 주소 응답 %s" % ex.code
    except urllib.error.URLError as ex:
        return None, "인터넷 연결 실패 (%s)" % str(getattr(ex, "reason", ex))[:120]
    except Exception as ex:
        return None, "원격 확인 실패: %s" % str(ex)[:120]
    if len(raw) > MAX_BYTES:
        return None, "명령 파일이 너무 큽니다"
    try:
        return raw.decode("utf-8-sig"), ""
    except Exception:
        return None, "명령 파일을 읽지 못했습니다 (UTF-8 아님)"


def poll_once(url=None, seen_path_=None, execute=None, log=None, timeout=TIMEOUT):
    """한 번 확인하고, 실행할 명령이 있으면 execute(cmd)를 부른다.

    execute(cmd) → {"ok": bool, "retry": bool(작업 중이라 나중에), "error": str,
                    "batchId": str, "topics": [str]}
    """
    log = log or (lambda *_: None)
    text, err = fetch(url, timeout=timeout)
    if err:
        _set(lastCheck=_now_text(), lastResult="error", lastError=err, lastAt=_now_text())
        if err not in _REPORTED:
            _REPORTED.add(err)
            log("원격 명령 확인 실패: " + err)
        return {"ok": False, "status": "error", "error": err}

    cmds = parse_payload(text or "")
    # 확인은 됐지만 명령이 없을 때: 지난번 '명령 실패'는 보이게 남겨 두고,
    # 인터넷 오류였다면 연결이 돌아온 것이므로 지운다.
    with _LOCK:
        _STATE["lastCheck"] = _now_text()
        if _STATE["lastResult"] == "error":
            _STATE["lastResult"] = "idle"
            _STATE["lastError"] = ""
        elif not _STATE["lastResult"]:
            _STATE["lastResult"] = "idle"
    if not cmds:
        return {"ok": True, "status": "idle", "count": 0}

    seen = load_seen(seen_path_)
    pending = [c for c in cmds if c["id"] not in seen]
    if not pending:
        return {"ok": True, "status": "idle", "count": 0}

    # v2.3.20 — 중지(stop/cancel) 명령은 대기 중인 다른 명령보다 먼저 처리한다.
    #   (앞에 밀린 auto_batch 가 '작업 중'이라 비켜 있어도 중지가 막히지 않게)
    urgent = [c for c in pending if str(c.get("kind") or "") in ("stop", "cancel")
              and c.get("approved")]
    cmd = urgent[0] if urgent else pending[0]
    if not cmd["approved"]:
        _set(lastResult="ignored", lastId=cmd["id"], lastTitle=command_label(cmd),
             lastAt=_now_text(), lastMessage="승인되지 않은 명령입니다")
        if cmd["id"] not in _REPORTED:
            _REPORTED.add(cmd["id"])
            log("원격 명령 %s 는 approved=true 가 아니라 건너뜁니다" % cmd["id"])
        return {"ok": True, "status": "ignored", "id": cmd["id"]}

    # v2.3.12 — minVersion 보다 낮은 PC는 실행하지도, 처리됨으로 남기지도 않는다.
    #   자동 업데이트가 끝나면 새 버전이 같은 id를 이어받는다 (옛 버전이 먹어 버리지 않게).
    if not version_ok(cmd.get("minVersion")):
        need = str(cmd.get("minVersion") or "").strip()
        msg = ("이 명령은 v%s 이상에서 실행합니다 (지금 v%s) — 자동 업데이트가 끝나면 이어서 실행합니다"
               % (need.lstrip("vV"), app_version() or "?"))
        _set(lastResult="ignored", lastId=cmd["id"], lastTitle=command_label(cmd),
             lastAt=_now_text(), lastMessage=msg)
        if cmd["id"] not in _REPORTED:
            _REPORTED.add(cmd["id"])
            log("원격 명령 %s — %s" % (cmd["id"], msg))
        return {"ok": True, "status": "ignored", "id": cmd["id"], "minVersion": need}

    if not cmd["supported"]:
        mark_seen(cmd, "ignored", {"reason": "지원하지 않는 kind"}, seen_path_)
        _set(lastResult="ignored", lastId=cmd["id"], lastTitle=command_label(cmd),
             lastAt=_now_text(), lastMessage="지원하지 않는 명령 종류: %s" % cmd["kind"])
        log("원격 명령 %s: 지원하지 않는 종류(%s)라 건너뜁니다" % (cmd["id"], cmd["kind"]))
        return {"ok": True, "status": "ignored", "id": cmd["id"]}

    label = command_label(cmd)
    if execute is None:
        return {"ok": True, "status": "idle", "id": cmd["id"]}

    _set(current=label, lastResult="running", lastId=cmd["id"], lastTitle=label,
         lastAt=_now_text(), lastMessage="실행 중")
    log("원격 명령 실행: %s (%s)" % (cmd["id"], label))
    try:
        res = execute(cmd) or {}
    except Exception as ex:
        res = {"ok": False, "error": str(ex)[:200]}

    if res.get("ok"):
        detail = {"batchId": res.get("batchId", ""), "topics": res.get("topics") or []}
        for _k in ("videoId", "shortsId", "url", "code"):
            if res.get(_k):
                detail[_k] = res.get(_k)
        _POLLS.pop(cmd["id"], None)
        if res.get("skipped"):
            detail["skipped"] = True
            done_msg = str(res.get("message") or "건너뜀")[:200]
            mark_seen(cmd, "skipped", detail, seen_path_)
            _set(lastResult="skipped", current="", lastMessage=done_msg)
            log("원격 명령 건너뜀: %s → %s" % (cmd["id"], done_msg))
            return {"ok": True, "status": "skipped", "id": cmd["id"], "detail": detail}
        mark_seen(cmd, "done", detail, seen_path_)
        done_msg = str(res.get("message") or "실행 완료")[:200]
        _set(lastResult="ran", current="", lastMessage=done_msg)
        log("원격 명령 접수 완료: %s → %s"
            % (cmd["id"], ", ".join(str(x) for x in detail["topics"]) or detail["batchId"]))
        return {"ok": True, "status": "ran", "id": cmd["id"], "detail": detail}

    msg = str(res.get("error") or "실행하지 못했습니다")[:200]
    if res.get("retry"):
        n = _POLLS.get(cmd["id"], 0) + 1
        _POLLS[cmd["id"]] = n
        _set(lastResult="busy", current="", lastMessage=msg)
        if n == 1:
            log("원격 명령 %s — 지금 작업이 돌고 있어 끝난 뒤 실행합니다" % cmd["id"])
        if n > MAX_BUSY_POLLS:
            mark_seen(cmd, "expired", {"reason": msg}, seen_path_)
            _POLLS.pop(cmd["id"], None)
            _set(lastResult="failed", lastMessage="기다리다 만료됨: " + msg)
            log("원격 명령 %s — 6시간 넘게 기다려 만료했습니다" % cmd["id"])
        return {"ok": False, "status": "busy", "id": cmd["id"], "error": msg}

    mark_seen(cmd, "failed", {"reason": msg}, seen_path_)
    _POLLS.pop(cmd["id"], None)
    _set(lastResult="failed", current="", lastError=msg, lastMessage=msg)
    log("원격 명령 %s 실패: %s" % (cmd["id"], msg))
    return {"ok": False, "status": "failed", "id": cmd["id"], "error": msg}


# ------------------------------------------------------------------ 백그라운드
_BUSY = {"polling": False}


def start_background(execute=None, is_enabled=None, interval=INTERVAL, delay=START_DELAY,
                     url=None, seen_path_=None, log=None):
    """서버가 켜질 때 한 번 부르면, 이후 주기적으로 원격 명령을 확인하는 스레드를 띄운다."""
    def _loop():
        if delay:
            time.sleep(delay)
        while True:
            enabled = True
            if is_enabled:
                try:
                    enabled = bool(is_enabled())
                except Exception:
                    enabled = True
            if not enabled:
                _set(lastResult="idle", current="", lastMessage="원격 명령이 꺼져 있습니다")
                time.sleep(interval)
                continue
            if _BUSY["polling"]:
                time.sleep(interval)
                continue
            _BUSY["polling"] = True
            try:
                poll_once(url=url, seen_path_=seen_path_, execute=execute, log=log)
            except Exception as ex:
                if log:
                    log("원격 명령 처리 오류: %s" % str(ex)[:150])
            finally:
                _BUSY["polling"] = False
            time.sleep(interval)

    t = threading.Thread(target=_loop, name="hm-remote-cmd", daemon=True)
    t.start()
    return t
