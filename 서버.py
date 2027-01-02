# -*- coding: utf-8 -*-
"""히스토리메이커 v2.3.17 — 역사 다큐 + 웹툰·실화 스토리 스튜디오 (로컬 서버).

실행:  히스토리메이커_실행.bat  (또는  python 서버.py)
화면:  http://127.0.0.1:4320

v2.3.17 — 성재님 "히스토리 영상은 딱여기에맞춰. 영상수준. 목소리톤" (「잡학다식한 만물상 · 임꺽정」)
 · 🖼 썸네일 좌/우 분할 기본화: 왼쪽 42~45% 검은 여백 + 서브 태그 / 굵은 노란 제목 2~3줄 / 노란 테두리 박스, 오른쪽 55~58% 선명한 역사 그림
 · 📖 대본: 첫 30초 모순·의문 훅, 기록(실록·사료)과 비하인드(해석) 분리, 짧은 구어체 · 검수보고에 기록/해설 계수
 · 🔊 목소리: ko-KR-InJoonNeural -8% · -6Hz · 0.36초 쉼 (만물상 다큐 톤) · 사라진 GookMin 목소리 대체
v2.2.7
 · 🛠 'Gemini 호출에 실패했습니다 (400 Request contains an invalid argument.)' 자동 복구:
  400이 오면(메시지에 'thinking' 이 없어도) thinking 설정을 빼고 같은 모델로 다시 → 출력 길이 상한(8192)·JSON 모드 해제 → 모델 교체 순서로 풀고 이어서 만든다
 · gemini-3 계열에는 thinkingBudget:0 을 보내지 않고(2.5-flash 계열만), gemini-2.0/1.5 는 maxOutputTokens 를 8192로 제한
 · 대본에는 안정 모델(gemini-2.5-flash)을 먼저 쓰고 preview 모델은 뒤로 미룸

v2.2.6
 · 📖 e북 참고 자료 재창작: 화면의 「참고 자료(e북 텍스트·캡처)」에 붙여넣은 글(최대 2만자)과 책 페이지 캡처(1~10장)를
   `POST /api/start`의 `refText`·`refImages`로 받아, Gemini Vision으로 사건·연도·인물·인과만 구조화하고(원문 복사 금지 지시)
   공공 사료와 합쳐 『달빛 역사관』식 대본으로 완전히 새로 쓴다 · 주제가 비어도 자료에서 주제를 잡고, 캡처는 8MB/장·전체 30MB·10장까지
 · 🏛 우리역사넷 자료 수집: 국사편찬위원회 contents.history.go.kr을 검색해 사료·신편 한국사·한국 문화사·한국사 연대기 본문을
   먼저 채운다 (실패하면 조용히 건너뛰고 위키백과·나무위키로 계속)
 · 🗣 성우가 읽는 말투: 논문체·번역투·보고서식 나열 금지, '~했습니다' 3문장 연속 금지, 한자어 순화, 어미·문장 길이 완급
 · 🤖 AI 티 제거: '역사의 소용돌이'·'운명의 수레바퀴'·'오늘날 우리에게 큰 울림' 같은 상투어 금지, 추상 요약 대신 구체 장면, 교훈적 마무리 금지
 · 🟨 노란딱지 균형: 고어·유혈·시신·신체 훼손 묘사만 빼고 방아쇠 직전의 정적·추적·배후 음모 같은 긴장은 살린다 · 그림 프롬프트 기본 금지어에 no blood/no gore/no corpses 추가
 · 🖼 한글 폰트 자동 탐색(Noto CJK .ttf 등) · `POST` 본문 80MB 상한

v2.2.5
 · 🔎 화면 글씨를 크고 굵게: 검정/남색 배경에서 작고 흐리던 회색 글씨를 본문 16px·보조 14px 이상으로 키우고
   글꼴도 맑은 고딕 계열로 통일, 본문 600·제목/버튼 700~800 · 보조 텍스트 색을 #cbd5e1 이상으로 올려
   설정(유료 키·오프닝·그림 엔진·유튜브 안내)까지 한눈에 또렷하게 읽히게 함
 · 📁 영상 폴더 열기 버튼: 머리말·첫 화면·완성 카드에 추가 — 새 주소 `/api/open-output`이 explorer.exe에
   절대 경로를 직접 넘겨 영상 폴더를 바로 연다 (cmd.exe 경유로 System32가 열리던 문제 해결)
 · 🎙 대본은 '달빛 역사관' 오디오북 톤: 첫 문장은 연도·정의 나열 대신 그날의 장면·역설·질문으로 시작하고,
   '~했습니다/~였죠' 구어체 리듬 · 표제(1장·첫 번째 장면) 읽기 금지 · 밤에 불 끄고 듣기 좋은 차분한 흐름
 · 🗂 주요 사건 중심 주제: 왕건과 궁예·서희의 담판·귀주대첩·위화도 회군·5·18·IMF 같은 역사의 전환점을
   내장 주제 맨 앞에 두고, AI 주제 추천도 추상 개념·사소한 일화 대신 사건 중심으로 고르게 함
 · 🎬 쇼츠는 '유입용': 본편에서 가장 긴장감 있는 50~60초를 잘라 1분 이내 세로 쇼츠를 만들고,
   끝에 '본편에서 이어집니다' 카드를 붙임 (추가 AI 비용 0원 · 본편 영상·오디오 재사용) · 유튜브에는 본편+쇼츠 한 세트로,
   쇼츠 설명에 본편 제목·링크 자동
 · 🛡 열기 경로 검사: 영상 폴더 밖(`..`·절대경로·가짜 형제 폴더) 요청은 400으로 거절 · 열기 실패는 예외 대신 결과로

v2.2.4
 · 🎞 영상 합치기 ffmpeg 호환성: 필터를 명령줄로 직접 전달 — ffmpeg 8/9에서 사라진 필터 스크립트 옵션 때문에 나던
   "Unrecognized option ... Option not found" 렌더 실패 해결 (ffmpeg 9·7·4 등 모든 빌드에서 동작)
 · 🧱 장면이 많아 명령줄이 길어지면 묶음을 절반으로 쪼개 굽고 0.8초 디졸브로 결합 (Windows 8191자 한계 없음·메모리↓)
 · 🎬 오프닝 움직이는 영상 합치기도 같은 방식 · 실패 로그에 ffmpeg -version 첫 줄(엔진 버전) 표시

v2.2.3
 · 🧩 깨진 JSON 자동 복구·재요청: 문자열 안 따옴표·줄바꿈·쉼표·코드블록 마커를 살려 해석 (Expecting ',' delimiter 해결)
 · 🚀 노란 큰 버튼: 유튜브 미연결이면 처음부터 '내 PC에만 저장'으로 실제 제작
 · 🎲 주제 다양화: 고정 예시 제거 · 회차별 시대/분야 힌트 · 최근 추천·실패 주제(.history_topics) 제외
 · 📡 원격 명령·version.json ?t= 캐시 우회: GitHub CDN 5분 캐시 없이 즉시 반영

v2.2.2
 · 🧭 분야 선택: 한국 근대·현대 주요 사건·미스터리(개항기~2000년대) 포함 · 덜 다룬 분야 자동 순환
 · 🛡 사건·재난 편은 공식 기록 기반 다큐 톤 · 자극적 제목/썸네일 문구 자동 정화 (노란딱지·명예훼손 가드)
 · 🔎 긴 AI 주제도 실패 없음: 핵심어 재검색 → 그래도 0건이면 AI 역사 지식 개요로 보완
 · 🎨 색깔 아이콘: 바탕화면 바로가기 IconLocation + /favicon.ico
 · 🖥 한국어 Windows `바탕 화면`·리다이렉트된 실제 바탕화면에도 바로가기 생성/아이콘 갱신

v2.1
 · 🔄 자동 업데이트: 새 버전 확인 → 프로그램 파일만 교체 → 스스로 재기동 (설정·영상·토큰 보존)
 · 🚀 AI 완전 자동 모드: 주제 자동 선정 → 1·3·5편 연속 제작 → 유튜브 자동 업로드/예약 발행
 · 유튜브 Data API v3 연동 (경량 OAuth2 로컬 콜백 · 썸네일 등록 · 쇼츠 동시 업로드)

v2.0
 · 그림: Nano Banana 3 (Imagen 후속) 시네마틱 사극 화풍 · 장면별 영문 프롬프트
 · 오프닝(선택): Gemini Omni Flash 3컷 image-to-video (Veo 후속)
 · 성우(선택): ElevenLabs eleven_multilingual_v2 / 무료 edge-tts
 · 영상: 아주 느린 켄번즈 + 영화 톤 색보정 + 0.8초 디졸브
 · BGM: 어둡고 깊은 첼로·저음 앰비언트 드론 (0원 자체 합성)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import wave
import webbrowser
from PIL import Image              # noqa: E402  v2.3.77 쇼츠 끝카드 훅 정적 합성
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from engine import auto as auto_mod            # noqa: E402
from engine import cost as cost_mod            # noqa: E402
from engine import ebook as ebook_mod          # noqa: E402
from engine import eleven as eleven_mod        # noqa: E402
from engine import freeimg as freeimg_mod      # noqa: E402  v2.3.14 0원 고화질(Z-Image·Qwen)
from engine import gemini_tts as gemini_tts_mod  # noqa: E402  v2.3.14 Gemini 다큐 성우
from engine import hfvideo as hfvideo_mod      # noqa: E402
from engine import heartbeat as heartbeat_mod  # noqa: E402  v2.3.13 실시간 상태 보고
from engine import archive_photos as archive_mod  # noqa: E402
from engine import images as img_mod           # noqa: E402
from engine import icon as icon_mod            # noqa: E402
from engine import media as media_mod          # noqa: E402
from engine import music as music_mod          # noqa: E402
from engine import places as places_mod        # noqa: E402
from engine import omni as omni_mod            # noqa: E402
from engine import remote_cmd as remote_mod    # noqa: E402
from engine import scenemap as scenemap_mod    # noqa: E402
from engine import script as script_mod        # noqa: E402
from engine import share as share_mod          # noqa: E402
from engine import shorts as shorts_mod        # noqa: E402
from engine import shortcut as shortcut_mod    # noqa: E402
from engine import sources as src_mod          # noqa: E402
from engine import speech as speech_mod        # noqa: E402
from engine import stickman as stick_mod        # noqa: E402
from engine import sleep as sleep_mod          # noqa: E402  v2.3.23 🌙 수면 낭독
from engine import chart as chart_mod          # noqa: E402  v2.3.23 📊 랭킹·비교 차트
from engine import infographic as info_mod     # noqa: E402  v2.3.28 📋 인포그래픽 다큐(요약카드·핵심라벨)
from engine import health as health_mod        # noqa: E402  v2.3.29 💪 건강·운동 도표(건강창고 · 0원)
from engine import used_media as used_media_mod  # noqa: E402  v2.3.44 편 간 실사 사진 중복 방지
from engine import media_ledger as media_ledger_mod  # noqa: E402  v2.3.90 채널별 최근 사용 실사 장부(used_media_ledger.json)
from engine import essay as essay_mod          # noqa: E402  v2.3.34 📚 교양·철학 만화 정리(밝고 깔끔한 2D 웹툰·애니 선화 비교)
from engine import pace as pace_mod            # noqa: E402  v2.3.32 건강창고 업로드 페이스
from engine import typecast_tts as typecast_mod  # noqa: E402  v2.3.32 Typecast 공식 성우
from engine import golden_axes as axes_mod     # noqa: E402  v2.3.32 황금 3축 주제 로테이션
from engine import how_it_works as how_mod    # noqa: E402  v2.3.36 원리·공학 쇼츠 템플릿
from engine import channels as channels_mod    # noqa: E402  v2.3.41 다채널 프로필(알고보면 TV·머니체크 TV·추가)
from engine import helmand as helmand_mod      # noqa: E402  v2.3.41 헬마드 공식 + 참여형 대본 엔진
from engine import curiosity as curiosity_mod  # noqa: E402  v2.3.50 🏙️ 일상·도시 원리 전용 프리셋
from engine import formats as formats_mod      # noqa: E402  v2.3.56 🧩 포맷 분리(curiosity·moneycheck·health)
from engine import quality_guard as quality_guard_mod  # noqa: E402  v2.3.56 ~ 백지·단색 컷·중복·재사용 문지기
from engine import brightness as bright_mod   # noqa: E402  v2.3.81 🖼 그림 밝기 가드
from engine import roi_wake as roi_wake_mod   # noqa: E402  v2.3.81 🐕 이웃 깨우기(로이창고 4311 살아 있게)
from engine import monetization as mon_mod     # noqa: E402  v2.3.41 수익화 6기능(CTR·중간광고·쇼츠·슬롯·안전·게이지)
from engine import comment_reply as comment_reply_mod  # noqa: E402  v2.3.57 💬 AI 자동 댓글 답글
from engine import audio_norm as audio_norm_mod  # noqa: E402  v2.3.57 🔊 -14 LUFS 음량 정규화
from engine import topic_queue as topic_queue_mod  # noqa: E402  v2.3.57 🏆 주간 성적표·벤치마킹·구조 로테이션 큐
from engine import vision_qa as vision_qa_mod  # noqa: E402  v2.3.57 👁 0원 자체 AI 눈 검수
from engine import reassemble as reassemble_mod  # noqa: E402  v2.3.58 🧩 무료 스톡 0% 재조립
from engine import shorts_hook as shorts_hook_mod  # noqa: E402  v2.3.74 🎯 쇼츠 마지막 2.5초 본편 유입 엔딩 훅(0원)
from engine import story as story_mod          # noqa: E402
from engine import subtitle as sub_mod        # noqa: E402
from engine import thumbnail as thumb_mod      # noqa: E402
from engine import topics as topics_mod       # noqa: E402
from engine import updater as updater_mod      # noqa: E402
from engine import upscale as upscale_mod      # noqa: E402  v2.3.15 Real-ESRGAN 자동 업스케일
from engine import whisper_sync as whisper_mod  # noqa: E402  v2.3.15 Whisper 정밀 싱크
from engine import util                        # noqa: E402
from engine import version as version_mod      # noqa: E402
from engine import video as video_mod          # noqa: E402
from engine import youtube_upload as yt_mod    # noqa: E402
from engine import ytstory as ytstory_mod     # noqa: E402

PORT = 4320
# v2.3.58 — 무료 스톡 0% 모드 설정 키 (Pixabay 실사 스톡 완전 차단 · AI 그림 + 핵심 문구 카드)
NO_STOCK_SETTING = "noStockFallback"
MAX_BODY = 80 * 1024 * 1024        # 요청 본문 상한 (책 캡처 10장 × 수 MB)
JOBS = {}
BATCHES = {}
LOCK = threading.Lock()
RUNNING = {"id": None}
UPDATE_REQ = {"restart": False, "httpd": None}
# v2.3.16 — 열려 있는 화면이 서버에 마지막으로 물어본 시각 (재기동 뒤 새 창을 또 띄울지 판단)
STATE_HITS = {"at": 0.0}
# v2.3.32 — Typecast 마지막 잔여 크레딧 조회 결과(메모리만 · 키는 담지 않는다)
_TC_CREDIT = {"last": None}

STEPS = [
    ("자료 수집", 8),
    ("대본 작성", 25),
    ("시네마틱 그림", 27),
    ("성우·BGM 생성", 18),
    ("영상 조립", 22),
]


class Interrupted(Exception):
    pass


class Job:
    def __init__(self, user_input, minutes, folder=None, base=None):
        self.id = time.strftime("%y%m%d-%H%M%S") + "-" + str(int(time.time() * 1000) % 1000)
        self.input = user_input
        self.minutes = minutes
        self.status = "running"
        self.step = 0
        self.step_pct = 0.0
        self.message = "시작 준비 중…"
        self.logs = []
        self.stop = threading.Event()
        self.started = time.time()
        self.result = {}
        self.folder = folder
        self.base = base or {}
        self.error = ""
        self.stats = {}

    def log(self, msg):
        line = time.strftime("%H:%M:%S  ") + str(msg)
        self.logs.append(line)
        if len(self.logs) > 300:
            self.logs = self.logs[-300:]

    def set_step(self, idx, pct, msg=""):
        self.step = idx
        self.step_pct = max(0.0, min(100.0, float(pct)))
        if msg:
            self.message = msg
        # v2.3.15 — 단계가 바뀔 때마다 실시간 상태(sync/history_state.json)에 반영(과한 요청은 막음)
        try:
            _hb_progress_ping(self)
        except Exception:
            pass

    def overall(self):
        done = sum(w for _, w in STEPS[:max(0, self.step - 1)])
        if 1 <= self.step <= len(STEPS):
            done += STEPS[self.step - 1][1] * self.step_pct / 100.0
        elif self.step > len(STEPS):
            done = 100
        return round(min(100.0, done), 1)

    def state(self):
        return {
            "id": self.id, "status": self.status, "step": self.step,
            "stepName": STEPS[self.step - 1][0] if 1 <= self.step <= len(STEPS) else "완료",
            "steps": [s[0] for s in STEPS],
            "stepPct": round(self.step_pct, 1), "overall": self.overall(),
            "message": self.message, "logs": self.logs[-40:],
            "elapsed": int(time.time() - self.started),
            "error": self.error, "result": self.result, "minutes": self.minutes,
            "input": self.input, "folder": self.folder or "",
            "cost": job_cost(self),
        }


class BatchJob:
    """v2.1 완전 자동 모드 — 여러 편을 이어서 만들고 편마다 유튜브에 올린다."""

    FINISHED = ("done", "error", "cancelled")

    def __init__(self, topics, minutes, base, plan):
        self.id = "auto" + time.strftime("%y%m%d-%H%M%S") + "-" + str(int(time.time() * 1000) % 1000)
        self.topics = topics
        self.minutes = minutes
        self.base = base or {}
        self.plan = plan
        self.status = "running"
        self.message = "자동 제작을 준비하는 중…"
        self.error = ""
        self.logs = []
        self.stop_ev = threading.Event()
        self.started = time.time()
        self.current = None
        self.episodes = [{"no": i + 1, "topic": t.get("title", ""), "hook": t.get("hook", ""),
                          "keys": t.get("keys") or [], "ytPart": int(t.get("ytPart") or 0),
                          "format": t.get("format") or "", "seedKey": t.get("seedKey") or "",
                          "howItWorks": t.get("howItWorks") or {},
                          # v2.3.41 — 축·사실검증 표시·채널을 회차에 그대로 실어 보낸다
                          "axis": t.get("axis") or "",
                          "factCheck": t.get("factCheck") or {},
                          # v2.3.57 — ⑩ 전개 구조 자동 로테이션 (A→B→C · 오해→반전 · A vs B · 극단 가정)
                          "structure": t.get("structure") or "",
                          "status": "pending", "title": "", "folder": "", "error": "",
                          "jobId": "", "upload": {}, "duration": 0}
                         for i, t in enumerate(topics)]

    def log(self, msg):
        self.logs.append(time.strftime("%H:%M:%S  ") + str(msg))
        if len(self.logs) > 400:
            self.logs = self.logs[-400:]

    def stop(self):
        self.stop_ev.set()
        if self.current:
            self.current.stop.set()

    def overall(self):
        n = max(1, len(self.episodes))
        done = sum(1 for e in self.episodes if e["status"] in self.FINISHED)
        frac = 0.0
        if self.current is not None and self.current.status == "running" \
                and self.current.overall() < 100:
            frac = self.current.overall() / 100.0
        return round(min(100.0, (done + frac) / n * 100.0), 1)

    def state(self):
        cur = None
        if self.current is not None:
            c = self.current
            cur = {"id": c.id, "input": c.input, "status": c.status, "step": c.step,
                   "stepName": c.state()["stepName"], "overall": c.overall(),
                   "message": c.message, "logs": c.logs[-30:], "error": c.error}
        return {
            "id": self.id, "status": self.status, "message": self.message,
            "overall": self.overall(), "elapsed": int(time.time() - self.started),
            "count": len(self.episodes), "minutes": self.minutes,
            "action": self.plan.get("action"), "actionLabel": self.plan.get("label"),
            "slots": self.plan.get("slots"), "intervalDays": self.plan.get("intervalDays"),
            "intervalLabel": self.plan.get("intervalLabel"),
            "episodes": self.episodes, "logs": self.logs[-60:], "error": self.error,
            "current": cur,
        }


def job_cost(job):
    """실제 사용량 기준 비용(원)."""
    st = job.stats or {}
    parts = []
    if st.get("ai_images"):
        parts.append({"key": "image", "label": "시네마틱 그림 %d장" % st["ai_images"],
                      "won": cost_mod.won(st.get("image_usd", 0))})
    if st.get("video_clips"):
        parts.append({"key": "video", "label": "오프닝 영상 %d컷" % st["video_clips"],
                      "won": cost_mod.won(st.get("video_usd", 0))})
    if st.get("voice_chars") and st.get("voice_engine") == "elevenlabs":
        parts.append({"key": "voice", "label": "ElevenLabs 성우 %d자" % st["voice_chars"],
                      "won": cost_mod.won(cost_mod.VOICE_MODELS["elevenlabs"]["per_1k_chars_usd"]
                                          * st["voice_chars"] / 1000.0)})
    return {"parts": parts, "total": sum(p["won"] for p in parts)}


def _yt_connected(mode, channel=None):
    """모드·채널 전용 연결 여부 (시험용 대역이 인자 없는 함수여도 동작). v2.3.41 channel"""
    try:
        if channel:
            return yt_mod.is_connected(mode, channel=channel)
        return yt_mod.is_connected(mode)
    except TypeError:
        try:
            return yt_mod.is_connected(mode)
        except TypeError:
            return yt_mod.is_connected()


def _yt_token(mode, channel=None):
    """모드·채널 전용 액세스 토큰 — 없거나 만료되면 None(업로드 쪽에서 다시 판단). v2.3.41 channel"""
    try:
        if channel:
            return yt_mod._bearer(mode, channel=channel)
        return yt_mod._bearer(mode)
    except Exception:
        return None


def _yt_channel_arg(ref):
    """v2.3.43 — channelId(프로필 id·이름·토큰/클라이언트 파일명) → yt_mod 에 넘길 channel 인자.

    · 1호 알고보면 TV(토큰 승계) → None (기존 모드 토큰 슬롯 · 보통 mode=health)
    · 2호 머니체크 TV 등 → 확인된 프로필 id (youtube_token_moneycheck.json 전용)
    · 비면 None, 모르는 값이면 그대로 돌려준다 (기존 동작 유지)
    """
    ref = str(ref or "").strip()
    if not ref:
        return None
    try:
        prof = channels_mod.resolve(util.load_settings(), ref)
    except Exception:
        prof = None
    if not prof:
        return ref
    if prof.get("id") == channels_mod.ALGOBOMYEON["id"] or prof.get("inherit_mode_tokens"):
        return None
    return str(prof.get("id") or ref)


def _check_stop(job):
    if job.stop.is_set():
        raise Interrupted("중지되었습니다")


def _script_gemini(s, log=print):
    """대본용 Gemini (v2.3.24) — 무료 키를 먼저 쓰고, freeOnly=false 이면 유료 키를 마지막 주자로 둔다.

    0원 고정(freeOnly=true)이면 유료 키를 절대 넘지 않는다. 유료 제작(freeOnly=false)에서
    유료 Gemini 키가 연결돼 있으면 무료 키가 모두 막혔을 때만 유료 키로 이어 쓴다.
    """
    s = s or {}
    keys = s.get("geminiKeys")
    paid = "" if s.get("freeOnly") else str(s.get("paidGeminiKey") or "").strip()
    if paid:
        try:
            return script_mod.Gemini(keys, log=log, paid_keys=[paid])
        except TypeError:
            pass          # 시험용 대역이 paid_keys 를 모르면 그냥 무료 키만으로
    return script_mod.Gemini(keys, log=log)


def _budget(minutes, scene_sec=12):
    """장면 수와 장면당 글자 수 (v2.3.11 — 실측 성우 속도로 다시 계산).

    실측(v2.3.17: ko-KR-InJoonNeural · -8% · -6Hz · 문장 사이 0.36초 쉼) 초당 약 5.2자.
    장면 수 = 목표초 / 장면전환초, 장면당 글자수 = 장면전환초 × 5.2자.
    """
    target_sec = float(minutes or 5) * 60
    sec = float(scene_sec or 12)
    n = max(8, int(round(target_sec / sec)))
    chars = cost_mod.chars_for(minutes, n)
    per = int(round(float(chars) / n))
    return n, max(25, min(160, per))


SUPPORTED_MINUTES = (5, 15, 30, 60)


def _norm_minutes(v, mode="", preset=""):
    """v2.3.23 — 분량 검사. 수면 낭독은 기본 30분, 60분까지 허용한다.

    v2.3.39 — 알고보면 TV(health) 본편 기본은 8~9분(중간광고): 8·8.5·9 → 9, 5는 기존 5~6분 선택.
    v2.3.60 — 일상·도시 원리(curiosity · 알고보면 TV)는 5~6분(300~360초 · 24~28장면) 기본 고정:
      AI 설명 그림 28장이 장면마다 1:1 — 11분에 늘어뜨려 '같은 사진만 반복'되던 문제 차단.
    """
    try:
        m = int(v or 0)
    except Exception:
        m = 0
    if story_mod.is_infographic(mode):
        # v2.3.28 — 인포그래픽 다큐는 5·15·30분. 60분을 고르면 30분으로 내린다.
        return 30 if m >= 30 else (15 if m >= 15 else 5)
    if story_mod.is_health(mode):
        # v2.3.60 — 알고보면 TV 일상·도시 원리: 요청이 무엇이든 5~6분 프로필(5)로 묶는다
        if curiosity_mod.is_curiosity_preset(preset):
            return int(pace_mod.CURIOSITY_MINUTES)
        # v2.3.39 — 8~9분(중간광고) 기본 · 5는 5~6분 선택 · 15·30은 기존 호흡
        if m <= 0:
            return int(pace_mod.MIDROLL_MINUTES)
        if m >= 30:
            return 30
        if m >= 15:
            return 15
        if pace_mod.is_midroll_minutes(m):
            return int(pace_mod.MIDROLL_MINUTES)
        return 5
    if story_mod.is_essay(mode):
        # v2.3.34 — 교양·철학 만화 정리는 10~12분 비교 정리(15분 슬롯 → 실제 11.5분 호흡), 5분은 짧은 판
        return 15 if m >= 10 else 5
    if story_mod.is_senior(mode, preset) and 8 <= m <= 12:
        # v2.3.88 — 🎧 인생사연 라디오 오디오북은 8~10분(9분) 편성 (45장면 · 액자 카드 9곳)
        return 9
    if m in SUPPORTED_MINUTES:
        return m
    if m <= 0:
        return 30 if story_mod.is_sleep(mode) else 5
    if story_mod.is_sleep(mode):
        # 수면 낭독은 30분·60분 위주로 맞춘다 (15분 이하는 30분, 45분 이상은 60분)
        return 30 if m < 45 else 60
    return 5


def _sleep_budget(minutes):
    """수면 낭독 분량 — 장면을 길게(45초 분량) 잡아 30분이면 40장면 · 장면당 약 230자."""
    target = float(minutes or 30) * 60
    n = max(8, int(round(target / 45.0)))
    chars = cost_mod.chars_for(minutes, n)
    return n, max(60, min(260, int(round(float(chars) / n))))


def _chart_budget(minutes):
    """랭킹 차트 분량 — 한 장면이 한 시점(기간)이라 5분 8시점 · 최대 12시점."""
    target = float(minutes or 5) * 60
    n = max(5, min(12, int(round(target / 40.0))))
    chars = cost_mod.chars_for(minutes, n)
    return n, max(40, min(220, int(round(float(chars) / n))))


def _infographic_budget(minutes):
    """v2.3.28 — 인포그래픽 다큐 분량: 한 장면 약 20초 호흡(5분 15 · 15분 45 · 30분 90장면).

    장면이 길어야 노란 핵심라벨·요약카드가 한 화면에 충분히 머문다.
    """
    target = float(minutes or 5) * 60
    n = max(10, int(round(target / 20.0)))
    chars = cost_mod.chars_for(minutes, n)
    return n, max(40, min(160, int(round(float(chars) / n))))


def _health_budget(minutes, preset="", settings=None):
    """v2.3.29 — 건강창고 도표 분량: 한 장면 약 18초 호흡.

    v2.3.32 — 5분(기본)이면 페이스 기본값 '5~7분 풀 대본 2,000~2,400자'로 잡는다
    (2,200자 → 24장면 · 장면당 약 92자). 15·30분은 기존 호흡 그대로.
    v2.3.39 — 8~9분(중간광고) 본편이면 28장면 · 장면당 약 164자 = 약 4,600자.
    v2.3.60 — 일상·도시 원리(curiosity)는 5~6분 · 26장면 · 장면당 92자(2,400자) — AI 설명 그림 28장과 1:1.
    v2.3.65 — curiosityDense(2~3분 고밀도)면 14장면 · 1,200자(약 165초) — AI 그림 28장이 ~5.9초마다.
    """
    if curiosity_mod.is_curiosity_preset(preset):
        if settings and pace_mod.curiosity_dense(settings):
            return pace_mod.curiosity_budget(minutes, settings)
        return pace_mod.curiosity_budget(minutes)
    if pace_mod.is_midroll_minutes(minutes):
        return pace_mod.midroll_budget()
    if int(minutes or 5) <= 5:
        return pace_mod.health_main_budget(5)
    target = float(minutes or 5) * 60
    n = max(10, int(round(target / 18.0)))
    chars = cost_mod.chars_for(minutes, n)
    return n, max(40, min(150, int(round(float(chars) / n))))


def _essay_effective_minutes(minutes):
    """v2.3.34 — 교양·철학 만화 정리 길이: 15분 슬롯이면 10~12분(11.5분) 호흡, 5분은 짧은 판."""
    try:
        m = float(minutes or 15)
    except Exception:
        m = 15.0
    if m >= 15:
        return 11.5
    return 5.0 if m <= 5 else m


def _essay_budget(minutes):
    """v2.3.34 — 교양 만화 분량: 한 장면 약 18초 호흡 · 11.5분이면 38장면(장면당 약 90자)."""
    eff = _essay_effective_minutes(minutes)
    target = float(eff) * 60.0
    n = max(20, int(round(target / 18.0)))
    chars = cost_mod.chars_for(eff, n)
    return n, max(30, min(200, int(round(float(chars) / n))))


def _progress(job, idx, base, span):
    def fn(p, m=""):
        job.set_step(idx, base + span * max(0.0, min(100.0, p)) / 100.0, m)
        _check_stop(job)
    return fn


def _ref_material(body):
    """v2.2.6 — 화면에서 온 참고 자료(e북 텍스트·캡처)를 검사해 {'text','images'}로 만든다.

    형식이 틀리면 ValueError(화면에 그대로 보여 줄 한국어 메시지).
    """
    body = body or {}
    text = str(body.get("refText") or "").strip()[:ebook_mod.MAX_TEXT_CHARS]
    images = ebook_mod.normalize_images(body.get("refImages") or [])
    if not text and not images:
        return {}
    return {"text": text, "images": images}


# ------------------------------------------------------------------ v2.3.37 원리·공학 독립 쇼츠
def _how_it_works_payload(job):
    """job.base → how_mod.resolve_script 입력(제목·seedKey·5단계 대본·검색어)."""
    base = job.base or {}
    hiw = base.get("howItWorks")
    if not isinstance(hiw, dict):
        hiw = base.get("how_it_works") if isinstance(base.get("how_it_works"), dict) else {}
    return {"title": str(job.input or hiw.get("title") or base.get("title") or "").strip(),
            "seedKey": str(base.get("seedKey") or hiw.get("seedKey") or "").strip(),
            "stages": hiw.get("stages") or base.get("stages"),
            "queries": hiw.get("queries") or base.get("queries") or {},
            "howItWorks": hiw}


def _run_how_it_works_pipeline(job, s):
    """v2.3.37 — 원리·공학(how_it_works): 본편(5~7분) + 하이라이트 잘라내기 대신
    독립 60~72초 세로 쇼츠(720×1280)를 바로 렌더한다. upload: false 기본값.

    기존 건강·연금·생활상식(본편+쇼츠)·essay 경로는 건드리지 않는다 — 이 함수는
    how_it_works 에피소드(format 또는 howItWorks 페이로드)만 탄다.
    """
    mode = story_mod.normalize_mode((job.base or {}).get("mode") or s.get("mode"))
    preset = story_mod.normalize_preset((job.base or {}).get("storyPreset") or s.get("storyPreset"), mode)
    job.log("제작 모드: " + _mode_log_line(mode, preset, settings=s,
                                          channel_id=str((job.base or {}).get("channelId") or "")))
    job.log("원리·공학 쇼츠 독립 렌더 경로: 본편(5~7분)과 하이라이트 잘라내기 없이 60~72초 세로 쇼츠(720×1280)만 만듭니다")
    payload = _how_it_works_payload(job)
    script = how_mod.resolve_script(payload)
    title = str(script.get("title") or job.input or "원리·공학").strip()
    if not job.folder:
        sub_dir = story_mod.MODE_DIR.get(mode) or story_mod.MODE_DIR.get("health") or "health"
        job.folder = os.path.join(util.OUTPUT_ROOT, sub_dir,
                                  time.strftime("%Y-%m-%d_%H%M") + "_" + util.safe_name(title))
    util.ensure_dir(job.folder)
    v = how_mod.validate(script)
    job.set_step(1, 15, "원리·공학 5단계 대본 확인 중…")
    job.log("원리·공학 쇼츠 템플릿: " + how_mod.summary_line())
    job.log("  단계: " + " → ".join("%s(%s)" % (how_mod.STAGE_LABELS.get(k, k), k) for k in how_mod.STAGES))
    job.log("  대본: %s · %d자 · 약 %.1f초%s" % (
        title, v["chars"], v["seconds"],
        "" if v["ok"] else (" · 구조 경고: " + "; ".join(v["issues"])[:120])))
    if script.get("fallbackReason"):
        job.log("  대본 구조가 기준과 달라 시드 폴백으로 안전하게 대체했습니다")
    try:
        with open(os.path.join(job.folder, "대본.md"), "w", encoding="utf-8") as f:
            f.write(how_mod.script_markdown(script))
    except Exception:
        pass

    def _prog(p, msg=""):
        _check_stop(job)
        try:
            pp = max(0.0, min(100.0, float(p or 0)))
        except Exception:
            pp = 0.0
        if pp < 30:
            job.set_step(4, pp / 30.0 * 100.0, msg or "성우 녹음 중…")
        elif pp < 70:
            job.set_step(3, (pp - 30.0) / 40.0 * 100.0, msg or "밝은 실사 사진·영상 준비 중…")
        else:
            job.set_step(5, (pp - 70.0) / 30.0 * 100.0, msg or "5단계 프레임·영상 조립 중…")

    res = how_mod.render_how_it_works_shorts(script, job.folder, settings=s, log=job.log,
                                             progress=_prog, should_stop=None)
    _check_stop(job)
    chars_n = int(res.get("chars") or v["chars"])
    job.stats["voice_chars"] = chars_n
    job.stats["voice_engine"] = res.get("voiceEngine") or ""
    meta = how_mod.build_meta(script, credits=res.get("credits") or [])
    meta["description"] = how_mod.build_description(script, meta, credits=res.get("credits") or [])
    saved = how_mod.save_meta_files(job.folder, meta, script, res)
    beats = how_mod.stage_beats(script)
    util.write_json(os.path.join(job.folder, "작업상태.json"), {
        "title": title, "input": job.input, "format": how_mod.FORMAT,
        "stages": [b["stage"] for b in beats],
        "shorts": os.path.basename(res.get("shortsPath") or how_mod.SHORTS_FILE),
        "duration": res.get("seconds"), "width": res.get("width"), "height": res.get("height"),
        "upload": False})
    narr_rep = script_mod.narration_report([{"heading": "", "text": b["text"]} for b in beats])
    sec = float(res.get("seconds") or 0)
    w, h = int(res.get("width") or 720), int(res.get("height") or 1280)
    shorts_name = os.path.basename(res.get("shortsPath") or how_mod.SHORTS_FILE)
    job.result = {
        "script": res.get("scriptText") or how_mod.script_markdown(script),
        "title": title, "titles": meta.get("titles") or [title], "altTitles": [],
        "mode": mode, "preset": preset,
        "format": how_mod.FORMAT, "formatLabel": how_mod.FORMAT_LABEL,
        "stageOrder": list(how_mod.STAGES),
        "description": meta.get("description") or "",
        "hashtags": meta.get("hashtags") or [], "tags": meta.get("tags") or [],
        "chapters": [], "adBreaks": [], "credits": res.get("credits") or [],
        "pinned_comment": meta.get("pinned_comment") or "",
        "playlist": meta.get("playlist") or "", "thumbnail": "",
        "video": shorts_name, "shorts": shorts_name,
        "shortsStart": 0.0, "shortsSec": round(sec, 1), "shortsStyle": "how_it_works",
        "shortsCaption": "", "folder": job.folder, "duration": int(round(sec)),
        "scenes": int(res.get("beats") or len(how_mod.STAGES)), "chars": chars_n,
        "narrationCheck": narr_rep, "sources": [], "opening": False,
        "motionSeconds": 0.0, "motionFreeClips": 0, "motionFreeErrors": [],
        "chapterCards": 0, "narrationSubs": True, "aiNotice": AI_NOTICE,
        "refRewrite": False, "subsOn": True,
        "infoOverlays": 0, "healthOverlays": 0, "essayOverlays": 0,
        "essayPhotoCredits": [], "healthPhotoCredits": [], "infographicPhotoCredits": [],
        "healthCuts": {}, "infographicCuts": {},
        "actualVoiceEngine": res.get("voiceEngine") or "",
        "renderMode": video_mod.last_render_mode() or "kenburns",
        "renderModeLabel": video_mod.render_mode_label() or "",
        "uniqueImageCount": int(res.get("uniqueAssets") or 0),
        "totalSceneCount": int(res.get("beats") or len(how_mod.STAGES)),
        "duplicateImageCount": int(res.get("duplicates") or 0), "duplicateImageScenes": [],
        "similarImageCount": 0, "similarImageScenes": [],
        "qualityGate": {"ok": True, "warnings": [], "engine": "health_vertical_short"},
        "whisperSync": {},
        "howItWorks": {
            "stages": [b["stage"] for b in beats],
            "chars": chars_n, "estimateSeconds": v.get("seconds"),
            "seconds": sec, "width": w, "height": h, "photos": res.get("photos"),
            "videos": res.get("videos"), "uniqueAssets": res.get("uniqueAssets"),
            "duplicates": res.get("duplicates"), "cueCount": res.get("cueCount"),
            "card": False, "cardSec": 0.0, "firstBoost": True, "fullFrameStages": True,
            "safeZone": res.get("safeZone"), "assetLine": res.get("assetLine")},
        "metaFiles": {"meta": os.path.basename(saved.get("meta") or "메타.json"),
                      "text": os.path.basename(saved.get("text") or "유튜브_제목설명.txt")},
        "upload": False,
    }
    try:
        util.write_json(os.path.join(job.folder, "제작품질.json"), {
            "version": version_mod.VERSION, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "uniqueImageCount": int(res.get("uniqueAssets") or 0),
            "totalSceneCount": int(res.get("beats") or len(how_mod.STAGES)),
            "duplicateImageCount": int(res.get("duplicates") or 0), "duplicateImageScenes": [],
            "similarImageCount": 0, "similarImageScenes": [],
            "actualVoiceEngine": res.get("voiceEngine") or "",
            "renderMode": video_mod.last_render_mode() or "kenburns",
            "renderModeLabel": video_mod.render_mode_label() or "",
            "ok": True, "warnings": [], "qualityGate": {"ok": True, "warnings": []},
            "whisperSync": {}, "upscale": {}, "imageStats": {}})
    except Exception as ex:
        job.log("품질 기록 저장을 건너뜁니다: %s" % str(ex)[:80])
    setattr(job, "status", "done")     # v2.3.37 — 독립 쇼츠 완료 (본편의 check_video→done 배선은 그대로)
    try:
        with open(os.path.join(job.folder, share_mod.LOG_TXT), "w", encoding="utf-8") as f:
            f.write("\n".join(job.logs) + "\n")
    except Exception:
        pass
    job.set_step(len(STEPS) + 1, 100, "완성!")
    job.log("완성: %s (약 %d초 · %d×%d · 독립 9:16 쇼츠 · upload:false 기본값)" % (
        os.path.join(job.folder, shorts_name), int(round(sec)), w, h))
    if not (job.base or {}).get("deferShare"):
        _share_later(job)
    return job.result


# ------------------------------------------------------------------ 파이프라인
def collect_for_job(user_input, keywords=None, log=print, progress=None, historynet=True):
    """자료 수집 — 0건이어도 바로 죽지 않고 AI 역사 지식 개요로 보완한다.

    의미 없는 문자열(기호·한 글자)만 실패로 돌려보낸다.
    v2.3.76 — historynet=False 면 우리역사넷 수집을 건너뛴다(역사 주제가 아닌 편의 참고 근거)
    """
    try:
        return src_mod.collect(user_input, log=log, progress=progress, keywords=keywords,
                               historynet=historynet)
    except RuntimeError as ex:
        if "자료를 찾지 못했습니다" not in str(ex):
            raise
        if not src_mod.meaningful_query(user_input):
            raise RuntimeError("주제를 알아볼 수 없습니다. 다시 적어 주세요. (%s)"
                               % str(user_input or "")[:60])
        log("사전·백과에서 자료를 찾지 못해 AI 역사 지식으로 개요를 보완합니다")
        return src_mod.knowledge_stub(user_input)


def _senior_modern_lock(mode, preset, topic, plan=None, scenes=None, meta=None):
    """v2.3.78 — 현대 인생사연 하드 잠금 점검(설계도·대본·메타).

    story 기본(senior) + 현대 제목일 때만 동작한다. 금지어가 1개라도 있으면 ok=False.
    """
    try:
        active = bool(script_mod.story_lock_active(mode, preset, topic))
    except Exception:
        active = False
    if not active:
        return {"ok": True, "hits": [], "count": 0, "active": False}
    hits = []
    if plan is not None:
        hits.extend(script_mod.plan_lock_report(plan).get("hits") or [])
    if scenes is not None:
        hits.extend(script_mod.script_lock_report(plan or {}, scenes).get("hits") or [])
    if meta:
        for k in ("titles", "thumbnail_lines", "thumbnail_alt_lines", "hashtags", "description",
                  "playlist", "pinned_comment"):
            v = meta.get(k)
            vals = v if isinstance(v, list) else [v]
            for x in vals:
                for w in story_mod.history_leak_hits(str(x or "").lstrip("#")):
                    hits.append({"where": "meta", "field": k, "word": w, "text": str(x or "")[:80]})
    return {"ok": not hits, "hits": hits[:40], "count": len(hits), "active": True}


def _clean_senior_meta(out, plan, scenes, preset=""):
    """v2.3.78 — 현대 사연(senior) 메타의 제목·해시태그·썸네일 카피·고정댓글에서 과거 오염을 덜어낸다."""
    if not (story_mod.is_story((plan or {}).get("mode") or "story")
            and story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET):
        return out
    out = dict(out or {})
    _pt = str((plan or {}).get("title") or "").strip()
    titles = [t for t in (out.get("titles") or []) if str(t).strip()]
    clean_t = [t for t in titles if not story_mod.history_leak_hits(t)]
    if _pt and not story_mod.history_leak_hits(_pt) and _pt not in clean_t:
        clean_t = [_pt] + clean_t
    if not clean_t:
        clean_t = [t for t in [_pt] if t and not story_mod.history_leak_hits(t)]
    if clean_t:
        out["titles"] = clean_t[:4]
    for k in ("thumbnail_lines", "thumbnail_alt_lines"):
        lines = [x for x in (out.get(k) or []) if not story_mod.history_leak_hits(x)]
        if lines:
            out[k] = lines
        else:
            out[k] = thumb_mod.fallback_lines(_pt, (plan or {}).get("hook") or "", limit=2, width=12)
    hs = [h for h in (out.get("hashtags") or [])
          if not story_mod.history_leak_hits(str(h or "").lstrip("#"))
          and "역사" not in str(h) and "다큐" not in str(h)]
    if len(hs) < 3:
        hs = list(story_mod.hashtags("story", "senior"))
    out["hashtags"] = hs[:5]
    if story_mod.history_leak_hits(out.get("description") or ""):
        body = " ".join(str((s or {}).get("text") or "") for s in (scenes or [])[:3])
        out["description"] = (body[:220] + "\n\n" + story_mod.SENIOR_NOTICE).strip()
    if story_mod.history_leak_hits(out.get("playlist") or "") or not str(out.get("playlist") or "").strip():
        out["playlist"] = story_mod.playlist("story", "senior")
    if story_mod.history_leak_hits(out.get("pinned_comment") or ""):
        out["pinned_comment"] = story_mod.senior_pinned_comment(
            out.get("viewerQuestion") or story_mod.ending_question(scenes))
    return out


def run_pipeline(job, plan_override=None, script_override=None):
    ref_block = ""
    try:
        s = util.load_settings()
        if how_mod.is_how_it_works_job(job.base or {}):
            # v2.3.37 — 원리·공학(how_it_works) 에피소드: 독립 60~72초 세로 쇼츠 경로만 탄다
            return _run_how_it_works_pipeline(job, s)
        if not s.get("geminiKeys"):
            raise RuntimeError("무료 Gemini API 키가 없습니다. 화면 오른쪽 위 ⚙ 설정에서 키를 넣어 주세요.")
        # v2.3.16 — 이번 제작의 그림 화풍 (실사 시네마틱 기본 · imageLook="editorial" 이면 옛 일러스트)
        try:
            img_mod.set_look((job.base or {}).get("imageLook") or s.get("imageLook"))
        except Exception:
            pass
        # v2.3.0 — 제작 모드 · 프리셋 · 자막 (모드별 화풍·대본·채널 분리)
        # v2.3.41 — 다채널 프로필(알고보면 TV · 머니체크 TV · 추가 채널) + 헬마드 공식 축
        _ch_ref = str((job.base or {}).get("channelId") or "").strip()
        _ch = channels_mod.resolve(s, _ch_ref) if _ch_ref else None
        # v2.3.77 — 채널 프로필(3호 인생사연 라디오 등)의 기본 모드·프리셋: 명시 안 되면 채널 값을 따른다
        _ch_defs = channels_mod.production_defaults(_ch) if _ch else {}
        _mode_in = str((job.base or {}).get("mode") or "").strip()
        if not _mode_in and _ch_defs.get("mode"):
            mode = story_mod.normalize_mode(_ch_defs.get("mode"))
        else:
            mode = story_mod.normalize_mode(_mode_in or s.get("mode"))
        _preset_in = str((job.base or {}).get("storyPreset") or "").strip()
        if not _preset_in and _ch_defs.get("preset") and story_mod.has_preset_key(_ch_defs.get("preset"), mode):
            preset = story_mod.normalize_preset(_ch_defs.get("preset"), mode)
        else:
            preset = story_mod.normalize_preset(_preset_in or s.get("storyPreset"), mode)
        # v2.3.57 — ① 채널별 포맷 자동 고정 (수동·자동 모두): 알고보면 TV=curiosity · 머니체크 TV=moneycheck
        try:
            _lock = formats_mod.lock_for_channel(_ch, mode)
        except Exception:
            _lock = {}
        if _lock.get("locked"):
            _want = story_mod.normalize_preset(_lock.get("preset"), mode)
            if preset != _want:
                job.log("채널 고정 포맷: %s → %s (%s)"
                        % (story_mod.preset_label(preset, mode) if story_mod.has_presets(mode) else preset,
                           _lock.get("label") or "", _want))
            preset = _want
        _ch_id = str(_ch.get("id") or "") if _ch else ""
        _ch_arg = "" if _ch_id in ("", channels_mod.ALGOBOMYEON["id"]) else _ch_id
        # v2.3.45 — 이번 작업의 채널 표시명(머니체크 TV 등) — 배지·워터마크·설명란·문구에 동적으로
        _ch_name = _channel_display_name(s, _ch)
        _ch_handle = str((_ch or {}).get("handle") or "") or \
            (health_mod.CHANNEL_HANDLE if _ch_name == health_mod.DEFAULT_CHANNEL_NAME else "")
        if _ch:
            job.log("채널: " + channels_mod.channel_line(_ch))
        # v2.3.88 — 🎧 인생사연 라디오 오디오북 레이아웃 (story · senior 기본)
        _layout_in = str((job.base or {}).get("layout") or s.get("layout") or "").strip().lower()
        try:
            from engine import audiobook as audiobook_mod
            _audiobook_on = audiobook_mod.is_audiobook(mode, preset, {"layout": _layout_in})
        except Exception:
            _audiobook_on = False
        _axis = ""
        if story_mod.is_health(mode):
            _axis = helmand_mod.normalize_axis((job.base or {}).get("axis") or "", default="")
            # v2.3.73 — 일상·도시 원리(curiosity) 주제는 옛 '황금 3축(중장년 건강)'을 붙이지 않는다
            if not _axis and not curiosity_mod.is_curiosity_preset(preset):
                _axis = helmand_mod.axis_of(job.input, default="health")
        subs_on = story_mod.is_text_mode(mode) and bool((job.base or {}).get(
            "subs", s.get("storySubs", True)))
        # v2.3.50 — 🏙️ 일상·도시 원리 프리셋이면 전용 공식·점검·얼짜 장면을 쓴다 (머니체크 TV 불변)
        _curio = bool(story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset))
        # v2.3.77 — 인생사연 라디오(story·senior): 0초 훅 · 4/8/12분 비트 · 큰 자막 · CTR 썸네일
        _senior_story = bool(story_mod.is_story(mode) and story_mod.is_senior_preset(preset))
        _story_q = {}
        # v2.3.56 — 🧩 포맷 완전 분리: curiosity | moneycheck | health (검색어·폴백·보강 프롬프트 격리)
        try:
            _fmt = formats_mod.detect(mode, preset, _axis, _ch_id, _ch_name, job.input or "")
        except Exception:
            _fmt = ""
        job.log("제작 모드: " + _mode_log_line(mode, preset, channel=_ch, settings=s, channel_id=_ch_id))
        # v2.3.58 — 무료 스톡 0% 모드 (job.base 우선 · 없으면 저장 설정) + 재조립 자산 재사용 플래그
        _ns_flag = (job.base or {}).get(NO_STOCK_SETTING)
        if _ns_flag is None:
            _ns_flag = s.get(NO_STOCK_SETTING)
        _no_stock = bool(_ns_flag) and story_mod.is_health(mode) and not formats_mod.is_moneycheck(_fmt)
        if bool(_ns_flag) and formats_mod.is_moneycheck(_fmt):
            job.log("머니체크 TV: 실사 우선 모드 — 무료 스톡 0% 해제 (실사 60% · 도표 30% · 글자 카드 10%)")
        _reuse_tts = bool((job.base or {}).get("ttsReuseOnly") is True)
        _reuse_ai = bool((job.base or {}).get("reuseAi") is True)
        if _reuse_tts:
            s["_ttsReuseOnly"] = True      # build_narration 이 캐시만 이어 붙인다 (TTS 새 호출 0회)
        if _no_stock:
            job.log("무료 스톡 0% 모드: Pixabay 실사 사진·동영상 스톡 0컷 — AI 설명 그림 + 핵심 문구 카드 + 켄번즈"
                    + (" · 기존 AI 그림 재사용 (새 호출 0회)" if _reuse_ai else ""))
        if _curio:
            job.log("일상·도시 원리: " + curiosity_mod.FORMULA_LINE)
        elif story_mod.is_health(mode):
            job.log("헬마드 공식: " + helmand_mod.formula_line(_axis))
        # v2.3.15 — 0원 로컬 AI 도구(Whisper·Real-ESRGAN)가 없으면 백그라운드 자동 설치를 걸어 둔다
        #   (설치가 끝날 때까지 이번 편은 기존 방식으로 안전하게 진행 — 제작을 막지 않는다)
        try:
            whisper_mod.warm_up_async(log=job.log)
            upscale_mod.warm_up_async(log=job.log)
        except Exception:
            pass
        if plan_override and script_override:
            data = plan_override.get("_data") or {}
            plan = plan_override
            scenes = script_override
            job.folder = job.folder or plan_override.get("_folder")
            # v2.3.58 — 재조립: 대본 단계를 건너뛰므로 제목·주제 문자열을 여기서 채운다
            topic_text = str(job.input or plan.get("title") or data.get("title") or "").strip()
            job.log("재조립: 기존 대본·설계도 재사용 — 대본 작성 단계를 건너뜁니다 (%d장면)" % len(scenes))
        else:
            # 0) 참고 자료(e북 텍스트·캡처)가 있으면 사실만 먼저 뽑는다 (v2.2.6)
            ref = (job.base or {}).get("ref") or {}
            ref_block = ""
            ebook_used = ebook_mod.has_material(ref)
            g = None
            if ebook_used:
                job.set_step(1, 0, "참고 자료에서 역사적 사실만 뽑는 중…")
                job.log("참고 자료로 대본을 새로 씁니다 — 원문 문장·표현은 쓰지 않고 사실만 뽑습니다")
                if ref.get("images"):
                    job.log("책 페이지 캡처 %d장을 AI가 읽습니다" % len(ref["images"]))
                g = _script_gemini(s, log=job.log)
                struct = ebook_mod.extract_facts(g, ref.get("text") or "",
                                                 ref.get("images") or [],
                                                 keyword=job.input, log=job.log)
                ref_block = ebook_mod.facts_text(struct)
                _check_stop(job)
                if not job.input:
                    topic = ebook_mod.topic_of(struct)
                    if topic:
                        job.input = topic
                        job.log("자료에서 주제를 잡았습니다: " + topic)
                if not ((job.base or {}).get("keywords") or []):
                    job.base["keywords"] = list(struct.get("search_keys") or [])

            # 1) 자료 수집 (긴 AI 제목은 핵심어로 재검색, 그래도 0건이면 AI 지식 개요)
            job.set_step(1, 0, "자료를 모으는 중…")
            # v2.3.5 — 유튜브 역사 낭독 영상을 주소로 주면, 그 낭독을 스토리 마디로 잘라
            #  한 편에 마디 하나씩 새 다큐로 재창작한다 (engine/ytstory.py)
            yt_prep, yt_part, yt_rules, yt_pages = None, None, "", []
            if ytstory_mod.is_youtube_url(job.input):
                job.set_step(1, 4, "유튜브 스토리 자료를 읽는 중… (제목·목차·자막)")
                try:
                    part_idx = int((job.base or {}).get("ytPart") or 0)
                except Exception:
                    part_idx = 0
                yt_prep = ytstory_mod.prepare(job.input, count=max(1, part_idx + 1), log=job.log)
                if yt_prep.get("ok"):
                    yt_part = ytstory_mod.part_for(yt_prep, part_idx)
                    yt_rules = ytstory_mod.rewrite_rules(yt_prep, yt_part)
                    yt_pages = [ytstory_mod.source_page(yt_prep, yt_part)]
                    unit_n = len(yt_prep.get("units") or [])
                    job.log("유튜브 스토리 자료: 스토리 마디 %d개 중 %d번째를 이번 편으로 씁니다"
                            % (unit_n, (yt_part or {}).get("no") or 1))
                    if yt_part:
                        job.log("이번 마디: %s (%s~%s%s)"
                                % (yt_part.get("partTitle") or yt_part.get("title") or "",
                                   ytstory_mod.ts_label(yt_part.get("start")),
                                   ytstory_mod.ts_label(yt_part.get("end")),
                                   " · 자막 %d자" % yt_part["chars"] if yt_part.get("chars") else ""))
                    if yt_prep.get("source") == "description":
                        job.log("자막 없이 제목·설명·목차만으로 재창작합니다 — 공공 사료로 사실을 보강합니다")
                    # v2.3.8 — 잘듣세 영상을 쓴 것이면 '만든 영상'으로 남긴다(다음 자동 선정에서 빠짐)
                    ytstory_mod.mark_if_channel(yt_prep, yt_part, log=job.log)
                    ref_block = ((ref_block + "\n\n") if ref_block else "") + \
                        ytstory_mod.facts_block(yt_prep, yt_part)
                    job.input = ytstory_mod.part_topic(yt_prep, yt_part) or job.input
                    if not ((job.base or {}).get("keywords") or []):
                        # 영상 주제와 마디 제목 둘 다로 공공 사료를 찾는다 (마디 제목만으로는 좁다)
                        kws_now = src_mod.split_keywords(job.input, 4)
                        for extra in src_mod.split_keywords(yt_prep.get("title") or "", 4):
                            if extra not in kws_now:
                                kws_now.append(extra)
                        job.base["keywords"] = kws_now[:6]
                else:
                    job.log("유튜브 자료를 읽지 못했습니다(%s) — AI 지식으로 계속합니다"
                            % (yt_prep.get("error") or "알 수 없는 이유")[:90])
            # v2.3.0 — 기사·블로그 주소를 주면 본문을 직접 읽어 참고 자료로 쓴다("이슈 URL")
            if src_mod.is_article_url(job.input):
                job.log("기사 주소에서 본문을 읽습니다…")
                art = src_mod.fetch_article(job.input)
                if art:
                    job.log("기사 본문 %d자를 자료로 씁니다: %s" % (art["len"], art["title"][:50]))
                    ref_block = ((ref_block + "\n\n") if ref_block else "") + \
                        "[참고 기사 — %s · %s]\n%s" % (art["site"], art["url"], art["text"])
                    job.input = art["title"] or job.input
                else:
                    job.log("기사 본문을 읽지 못했습니다 — AI 지식으로 계속합니다")
            job.log("주제: " + job.input)
            kws = (job.base or {}).get("keywords") or []
            # v2.3.76 — 일상·도시 원리·건강·인포그래픽 등 비역사 편에는 우리역사넷을 붙이지 않는다
            # v2.3.78 — story(현대 인생사연·웹툰) 모드도 옛 공공 사료를 붙이지 않는다
            _use_histnet = not (story_mod.is_story(mode) or story_mod.is_health(mode)
                                or story_mod.is_infographic(mode)
                                or story_mod.is_essay(mode) or story_mod.is_chart(mode)
                                or story_mod.is_stickman(mode))
            data = collect_for_job(job.input, kws, log=job.log,
                                   progress=_progress(job, 1, 0, 100), historynet=_use_histnet)
            _check_stop(job)
            if yt_pages:                 # 설명란 '참고 자료' 맨 앞에 영상 출처를 남긴다
                data["pages"] = yt_pages + [p for p in (data.get("pages") or [])
                                             if p.get("url") != yt_pages[0].get("url")]
            if data.get("ko") or data.get("en"):
                job.log("자료 출처: " + ", ".join("%s(%s)" % (p["title"], p["site"]) for p in data["pages"][:3]))
            _sub_dir = story_mod.MODE_DIR[mode]
            if _ch:
                _sub_dir = channels_mod.output_dir_name(_ch, _sub_dir) or _sub_dir
            job.folder = job.folder or os.path.join(
                util.OUTPUT_ROOT, _sub_dir,
                time.strftime("%Y-%m-%d_%H%M") + "_" + util.safe_name(data["title"]))
            util.ensure_dir(job.folder)

            n_scenes, per = _budget(job.minutes, (job.base or {}).get("sceneSec") or s.get("sceneSec", 12))
            if story_mod.is_sleep(mode):
                n_scenes, per = _sleep_budget(job.minutes)
                job.log("수면 낭독 분량: 약 %d분 · 장면 %d개 · 장면당 약 %d자 (잔잔한 긴 호흡)"
                        % (job.minutes, n_scenes, per))
            elif story_mod.is_chart(mode):
                n_scenes, per = _chart_budget(job.minutes)
                job.log("랭킹 차트 분량: 약 %d분 · 시점(장면) %d개 — 한 장면이 차트의 한 시점"
                        % (job.minutes, n_scenes))
            elif story_mod.is_infographic(mode):
                n_scenes, per = _infographic_budget(job.minutes)
                job.log("인포그래픽 다큐 분량: 약 %d분 · 장면 %d개 · 장면당 약 %d자 (노란 핵심라벨·요약카드가 머물 20초 호흡)"
                        % (job.minutes, n_scenes, per))
            elif story_mod.is_health(mode):
                n_scenes, per = _health_budget(job.minutes, preset, settings=s)
                if _curio:
                    _cs0 = pace_mod.curiosity_spec(s)
                    job.log("알고보면 TV(일상·도시 원리) 분량: %s · 약 %d~%d초 · 목표 %s자 · 장면 %d개 · 장면당 약 %d자 (AI 설명 그림 %d장과 1:1)"
                            % (_cs0["profile"], _cs0["minSec"], _cs0["maxSec"],
                               format(_cs0["chars"], ","), n_scenes, per,
                               int(curiosity_mod.paid_explain_count(s) or curiosity_mod.AI_EXPLAIN_TARGET)))
                else:
                    job.log("건강창고 도표 분량: 약 %d분 · 장면 %d개 · 장면당 약 %d자 (실사 컷 + 스틱맨·도표 교차)"
                            % (job.minutes, n_scenes, per))
            elif story_mod.is_essay(mode):
                n_scenes, per = _essay_budget(job.minutes)
                job.log("교양 만화 분량: 약 %.1f분 · 장면 %d개 · 장면당 약 %d자 (7~9챕터 관점 비교 · 밝은 웹툰 일러스트)"
                        % (_essay_effective_minutes(job.minutes), n_scenes, per))
            if g is None:
                g = _script_gemini(s, log=job.log)
            if (job.base or {}).get("format") == how_mod.FORMAT:
                job.log("원리·공학 쇼츠 템플릿: " + how_mod.summary_line())
                job.log("  단계: " + " → ".join("%s(%s)" % (how_mod.STAGE_LABELS.get(k, k), k)
                                                for k in how_mod.STAGES))
            cat = topics_mod.detect_category(job.input, (job.base or {}).get("category"))
            if topics_mod.is_case(cat):
                job.log("사건·미스터리 편 — 공식 기록 기반 다큐 톤 · 노란딱지/명예훼손 가드 적용")
            elif cat == topics_mod.MYSTERY_KEY:
                job.log("우주·심해·사라진 문명 미스터리 편 — 사실·추정 구분 · 자극 표현 없이 노딱 회피")
            elif cat == topics_mod.ECONOMY_KEY:
                job.log("기업·재벌·경제사 흥망 편 — 숫자·구조 중심 · 성인·직장인 타깃")

            # 참고 자료 팩트 + 공공 사료(우리역사넷·백과)를 합친다
            facts = src_mod.facts_text(data)
            extra_rules = ""
            if ref_block:
                facts = ref_block + "\n\n[공공 사료 — 우리역사넷·백과·공식 기록]\n" + facts
                extra_rules = "\n\n".join(x for x in (ebook_mod.REWRITE if ebook_used else "",
                                                       yt_rules) if x) or ebook_mod.REWRITE
                job.log("참고 자료 + 공공 사료를 합쳐 새 대본을 씁니다 (원문 표현 0%)")
            if story_mod.is_story(mode):
                # v2.3.78 — story 기본(현대 인생사연): [자료]에 과거·시대극 문장이 섞이지 않게 정화
                facts = story_mod.clean_modern_facts(facts)
            # v2.3.57 — ⑩ 전개 구조 자동 로테이션(주제 큐·벤치마킹) → 대본 규칙에 반영
            _structure = str((job.base or {}).get("structure") or "").strip()
            if _structure:
                try:
                    _srule = topic_queue_mod.structure_rule(_structure)
                except Exception:
                    _srule = ""
                if _srule:
                    extra_rules = ((extra_rules + "\n\n") if extra_rules else "") + _srule
                    job.log("전개 구조: " + _structure)

            # 2) 대본
            job.set_step(2, 2, "설계도(장면 구성) 만드는 중…")
            # v2.3.20 — 주제는 사용자가 준 job.input 을 최우선으로 쓴다.
            #   (전에는 자료 수집이 바꿔 버린 data['title'] 을 썼다 — 쌍성총관부 사고)
            topic_text = str(job.input or data.get("title") or "").strip()
            plan = script_mod.plan_scenes(g, facts, topic_text, job.minutes, n_scenes,
                                          log=job.log, category=cat, extra_rules=extra_rules,
                                          mode=mode, preset=preset, folder=job.folder, axis=_axis,
                                          channel=_ch_name, settings=s)
            plan["_data"] = data
            plan["_folder"] = job.folder
            # v2.3.78 — 현대 사연 하드 잠금(방어 2차): 설계도·제목에 과거·시대극 단어 0 확인
            _lg_plan = _senior_modern_lock(mode, preset, topic_text, plan=plan)
            if not _lg_plan["ok"]:
                _lmsg = script_mod.modern_lock_error("설계도·제목", _lg_plan["hits"])
                job.log(_lmsg)
                raise script_mod.ModernLeakError(_lmsg)
            if _lg_plan.get("active") and (plan.get("historyGuard") or {}).get("regenerated"):
                job.result["historyGuardPlan"] = plan.get("historyGuard")
            job.log("제목: %s · 장면 %d개" % (plan["title"], len(plan["scenes"])))
            # v2.3.3 — 실제 장면 수에 맞춰 장면당 글자 수를 다시 계산한다
            #  (설계도가 모자라 이어 받았다면 장면 수가 달라질 수 있다)
            # v2.3.11 — 3.4자가 아니라 실측 5.6자/초로 계산한다.
            per_cap = (260 if story_mod.is_sleep(mode) else
                       (220 if story_mod.is_chart(mode) else
                        (200 if story_mod.is_essay(mode) else
                         (240 if (story_mod.is_health(mode) and pace_mod.is_midroll_minutes(job.minutes)) else 160))))
            if story_mod.is_essay(mode):
                # v2.3.34 — 교양·철학 만화: 10~12분(11.5분 호흡) 비교 정리 분량
                _em = _essay_effective_minutes(job.minutes)
                per = max(25, min(per_cap, int(round(
                    float(cost_mod.chars_for(_em, len(plan["scenes"])))
                    / max(1, len(plan["scenes"]))))))
                job.log("교양 만화 페이스: 약 %.1f분 목표 · 장면당 약 %d자" % (_em, per))
            elif story_mod.is_health(mode) and pace_mod.is_midroll_minutes(job.minutes):
                # v2.3.39 — 8~9분 미드롤 본편: 4,400~5,000자 (목표 4,600자 · 약 510초 · 중간광고 가능)
                _ms = pace_mod.midroll_spec()
                per = max(25, min(per_cap, int(round(float(_ms["chars"]) / max(1, len(plan["scenes"]))))))
                job.log("알고보면 TV 본편 페이스: 8~9분(중간광고) 목표 %s자(범위 %s~%s자 · 약 %d초) · 장면당 약 %d자"
                        % (format(_ms["chars"], ","), format(_ms["charsMin"], ","),
                           format(_ms["charsMax"], ","), int(_ms["targetSec"]), per))
                job.log("Typecast 예상 사용: 이번 편 약 %s자 (월 %s자 상한의 %.1f%%)"
                        % (format(_ms["chars"], ","), format(typecast_mod.MONTHLY_CAP, ","),
                           _ms["chars"] * 100.0 / float(typecast_mod.MONTHLY_CAP)))
            elif _curio:
                # v2.3.60 — 일상·도시 원리: 5~6분(300~360초) · 약 2,400자 · 장면 26개 · AI 그림 28장 1:1
                # v2.3.65 — curiosityDense면 2~3분 고밀도(165초 · 1,200자 · 14장면 · ~5.9초마다)
                _cs = pace_mod.curiosity_spec(s)
                per = max(25, min(per_cap, int(round(float(_cs["chars"]) / max(1, len(plan["scenes"]))))))
                job.log("알고보면 TV(일상·도시 원리) 페이스: %s · 목표 %s자(%s~%s자 · 약 %d~%d초) · 장면 %d개 · 장면당 약 %d자"
                        % (_cs["profile"], format(_cs["chars"], ","), format(_cs["charsMin"], ","),
                           format(_cs["charsMax"], ","), _cs["minSec"], _cs["maxSec"],
                           len(plan["scenes"]), per))
            elif story_mod.is_health(mode) and int(job.minutes or 5) <= 5:
                # v2.3.32 — 건강창고 기본 페이스: 본편 2,000~2,400자(5~7분) 풀 대본
                _pl, _ph = pace_mod.main_chars_range(s)
                _pt = max(_pl, min(_ph, pace_mod.MAIN_CHARS_TARGET))
                per = max(25, min(per_cap, int(round(float(_pt) / max(1, len(plan["scenes"]))))))
                job.log("건강창고 페이스: 본편 %s자(5~6분) 목표 · 장면당 약 %d자"
                        % (format(_pt, ","), per))
            else:
                per = max(25, min(per_cap, int(round(
                    float(cost_mod.chars_for(job.minutes, len(plan["scenes"])))
                    / max(1, len(plan["scenes"]))))))
            job.set_step(2, 10, "대본 집필 중…")
            scenes = script_mod.write_scenes(
                g, plan, facts, job.minutes, per, log=job.log,
                progress=_progress(job, 2, 10, 90),
                should_stop=job.stop.is_set, extra_rules=extra_rules,
                mode=mode, preset=preset, folder=job.folder, axis=_axis, channel=_ch_name)
            _check_stop(job)
            # v2.3.78 — 현대 사연 하드 잠금(방어 2차): 대본·제목·챕터에 과거·시대극 단어 0 확인
            _lg_script = _senior_modern_lock(mode, preset, topic_text, plan=plan, scenes=scenes)
            if not _lg_script["ok"]:
                _lmsg2 = script_mod.modern_lock_error("대본·제목", _lg_script["hits"])
                job.log(_lmsg2)
                raise script_mod.ModernLeakError(_lmsg2)
            job.result["historyGuardScript"] = {"ok": True, "active": bool(_lg_script.get("active"))}
            # v2.3.77 — 0초 인사 금지: 인생사연 라디오 첫 장면이 "안녕하세요. 오늘은…"으로 시작하면 자동 교정
            if _senior_story:
                try:
                    _oc = script_mod.enforce_opening(scenes, mode=mode, preset=preset, log=job.log)
                    if _oc.get("fixed"):
                        scenes = _oc.get("scenes") or scenes
                        job.result["openingFix"] = {"fixed": True, "greeting": _oc.get("greeting"),
                                                    "removed": str(_oc.get("removed") or "")[:120]}
                except Exception as ex:
                    job.log("0초 인사 점검을 건너뜁니다: %s" % str(ex)[:100])
                try:
                    _story_q = script_mod.story_quality(scenes, job.minutes, mode=mode, preset=preset)
                    if _story_q:
                        job.log(script_mod.story_quality_text(_story_q))
                        job.result["storyQuality"] = _story_q
                except Exception as ex:
                    job.log("알고리즘 공식 점검을 건너뜁니다: %s" % str(ex)[:100])
            # v2.3.56 — 🚦 주제 일관성 가드(curiosity): 딴 주제 문장·장면 제거 — 원 주제 하나만
            _tg_rep = {}
            if _curio:
                try:
                    _tg_rep = curiosity_mod.guard_topic_scenes(scenes, topic_text, plan=plan, log=job.log)
                    job.result["topicGuard"] = _tg_rep
                except Exception as ex:
                    job.log("주제 일관성 가드를 건너뜁니다: %s" % str(ex)[:120])
            chars = sum(len(x["text"]) for x in scenes)
            job.log("대본 완성: %d장면 · %d자" % (len(scenes), chars))
            job.log(script_mod.report_text(script_mod.narration_report(scenes)))
            # v2.3.3 — 🚦 렌더 전 대본 관문: 장면 수·글자 수·문장 끝맺음을 확인한다.
            #  잘린 대본(예: 5분 설정에 4장면 35초)을 완성본으로 내보내지 않는다.
            health = script_mod.script_health(
                scenes,
                _essay_effective_minutes(job.minutes) if story_mod.is_essay(mode) else job.minutes,
                len(plan["scenes"]),
                check_chars=not story_mod.is_stickman(mode), mode=mode, preset=preset, settings=s)
            job.log(script_mod.health_text(health))
            # v2.3.76 — 🚦 주제 일관성 가드가 딴 주제 장면을 덜어내 최소 분량 미달이 되면
            #   바로 실패로 끝내지 않고, 현재 주제에 맞는 장면만 짧게 1회 보강 생성한 뒤 다시 점검한다.
            #   (12-30 02:06 경북궁 돌마당: 2,228자(26장면) → 가드가 6문장·3장면 제거 → 1,858자(23장면)
            #    → 최소 2,200자 실패로 통째 폐기 → 1회 보강으로 살림 · 보강 뒤에도 모자라면 안전 중단)
            _tg_salvaged = False
            if _curio and not health.get("ok") and script_mod.topic_guard_shortfall(_tg_rep, health):
                _tg_salvaged = True
                _need = max(1, int(health.get("minCharsOriginal") or health.get("minChars") or 0)
                            - int(health.get("chars") or 0))
                job.log("주제 일관성 가드로 딴 주제 문장 %d개·장면 %d개가 빠져 대본이 최소 글자 수에 %d자 모자랍니다"
                        "(%d자 / 최소 %d자) — 현재 주제 장면만 1회 보강합니다"
                        % (int(_tg_rep.get("removedSentences") or 0), len(_tg_rep.get("droppedScenes") or []),
                           _need, int(health.get("chars") or 0),
                           int(health.get("minCharsOriginal") or health.get("minChars") or 0)))
                try:
                    _tg_aug = script_mod.augment_short_script(
                        g, plan, scenes, facts, _need, log=job.log,
                        should_stop=job.stop.is_set, mode=mode, preset=preset,
                        extra_rules=extra_rules)
                    if _tg_aug.get("augmented"):
                        scenes = _tg_aug.get("scenes") or scenes
                        job.result["topicGuardSalvage"] = {"augmented": _tg_aug.get("augmented"),
                                                          "added": _tg_aug.get("added"),
                                                          "chars": _tg_aug.get("chars"),
                                                          "picked": _tg_aug.get("picked") or []}
                        try:
                            _tg_rep = curiosity_mod.guard_topic_scenes(scenes, topic_text, plan=plan,
                                                                       log=job.log)
                            job.result["topicGuardAfterSalvage"] = _tg_rep
                        except Exception as ex:
                            job.log("주제 일관성 재점검을 건너뜁니다: %s" % str(ex)[:100])
                except Exception as ex:
                    job.log("주제 일관성 보강을 건너뜁니다: %s" % str(ex)[:100])
                health = script_mod.script_health(
                    scenes,
                    _essay_effective_minutes(job.minutes) if story_mod.is_essay(mode) else job.minutes,
                    len(plan["scenes"]),
                    check_chars=not story_mod.is_stickman(mode), mode=mode, preset=preset, settings=s)
                job.log(script_mod.health_text(health))
            # v2.3.74 — 대본이 최소 글자 수에만 살짝 모자라면(90% 이상) 짧은 마무리 보강 1회로 살린다
            #   (12-29 집 PC: 2,126자 / 최소 2,200자 — 74자 부족으로 36분 57초 작업 통째 폐기 → 수리)
            if not health.get("ok") and not _tg_salvaged and script_mod.script_shortfall(scenes, health):
                _need = max(1, int(health.get("minCharsOriginal") or health.get("minChars") or 0)
                            - int(health.get("chars") or 0))
                job.log("대본이 최소 글자 수에 %d자 모자랍니다(%d자 / 최소 %d자) — 90%% 이상이라 마무리 보강 1회로 살립니다"
                        % (_need, int(health.get("chars") or 0),
                           int(health.get("minCharsOriginal") or health.get("minChars") or 0)))
                try:
                    _aug = script_mod.augment_short_script(
                        g, plan, scenes, facts, _need, log=job.log,
                        should_stop=job.stop.is_set, mode=mode, preset=preset,
                        extra_rules=extra_rules)
                    if _aug.get("augmented"):
                        scenes = _aug.get("scenes") or scenes
                        job.result["scriptSalvage"] = {"augmented": _aug.get("augmented"),
                                                      "added": _aug.get("added"),
                                                      "chars": _aug.get("chars"),
                                                      "picked": _aug.get("picked") or []}
                except Exception as ex:
                    job.log("대본 마무리 보강을 건너뜁니다: %s" % str(ex)[:100])
                health = script_mod.script_health(
                    scenes,
                    _essay_effective_minutes(job.minutes) if story_mod.is_essay(mode) else job.minutes,
                    len(plan["scenes"]),
                    check_chars=not story_mod.is_stickman(mode), mode=mode, preset=preset, settings=s)
                if not health.get("ok") and script_mod.script_shortfall(scenes, health):
                    # 보강 호출로도 못 채웠으면 기준을 90% 로 낮춰 살린다(영상 길이 차이 1% 미만)
                    health = script_mod.script_health(
                        scenes,
                        _essay_effective_minutes(job.minutes) if story_mod.is_essay(mode) else job.minutes,
                        len(plan["scenes"]),
                        check_chars=not story_mod.is_stickman(mode), mode=mode, preset=preset, settings=s,
                        min_ratio=script_mod.SALVAGE_RATIO)
                job.log(script_mod.health_text(health))
            if health.get("over"):
                secs = int(round(float(health.get("seconds") or 0)))
                job.log("대본이 목표 분량보다 %d자 깁니다 — 영상은 약 %d분 %02d초가 됩니다"
                        % (health["over"], secs // 60, secs % 60))
            if not health["ok"]:
                raise RuntimeError(
                    "대본이 완성되지 않아 그림·렌더로 넘어가지 않고 멈췄습니다 — %s. "
                    "무료 AI가 응답을 중간에 끊었을 때 생기는 일입니다. 다시 시작하면 이어서 새로 씁니다."
                    % " · ".join(health["reasons"]))
            # v2.3.39 — 8분 미만이면 얼짜 챕터 보강 + 심화 품질(원리·수치·반전·경고) 점검·재작성
            if story_mod.is_health(mode) and pace_mod.is_midroll_minutes(job.minutes):
                if health.get("belowMidroll"):
                    job.log("⚠ [8분 미만] 예상 낭독 %.0f초(%.1f분) — 얼짜 챕터(주의·금기 / 실천 체크리스트 / Q&A)로 보강합니다"
                            % (float(health.get("seconds") or 0),
                               float(health.get("seconds") or 0) / 60.0))
                    try:
                        _bst = script_mod.boost_health_midroll(
                            g, plan, scenes, facts, minutes=job.minutes, per=per,
                            preset=preset, keyword=topic_text, log=job.log,
                            should_stop=job.stop.is_set, axis=_axis, channel=_ch_name)
                        if _bst.get("added"):
                            job.log("얼짜 챕터 보강 완료: %d장면 추가 (%s) → %d자 · 예상 %.0f초 · %s"
                                    % (_bst["added"], ", ".join(health_mod.chapter_title(k) for k in _bst["kinds"]),
                                       _bst["chars"], _bst["seconds"],
                                       "중간광고 가능(8분+)" if _bst.get("midrollReady") else "아직 8분 미만"))
                        else:
                            job.log("보강할 얼짜 챕터가 남아 있지 않아 그대로 진행합니다")
                    except Exception as ex:
                        job.log("얼짜 챕터 보강을 건너뜁니다: %s" % str(ex)[:120])
                    health = script_mod.script_health(
                        scenes, job.minutes, len(plan["scenes"]),
                        check_chars=False, mode=mode)
                    job.log(script_mod.health_text(health))
                try:
                    if _curio:
                        # v2.3.50 — 일상·도시 원리: 구조 추리(원리)·숫자·반전·예외 + 톤 어긋남 점검
                        _drep = curiosity_mod.depth_report(scenes)
                        job.log(curiosity_mod.depth_text(_drep))
                        if _drep.get("shallow") or _drep.get("missing"):
                            _fixed = script_mod.deepen_curiosity_scenes(
                                g, plan, scenes, facts, per, log=job.log,
                                should_stop=job.stop.is_set, preset=preset)
                            if _fixed:
                                _drep = curiosity_mod.depth_report(scenes)
                                job.log("일상·도시 원리 재작성 %d장면 후: %s"
                                        % (_fixed, curiosity_mod.depth_text(_drep)))
                        job.result["depthReport"] = _drep
                        job.result["depthText"] = curiosity_mod.depth_text(_drep)
                        # v2.3.74 — 다중 반전 구조(앞 1/3 통념 뒤집기 → 중반 2번 → 후반 진짜 이유) 점검·기록
                        try:
                            _tw = curiosity_mod.multi_twist_report(scenes)
                            job.result["multiTwist"] = _tw
                            job.log(curiosity_mod.multi_twist_text(_tw))
                        except Exception as ex:
                            job.log("다중 반전 점검을 건너뜁니다: %s" % str(ex)[:80])
                    else:
                        _drep = health_mod.depth_report(scenes)
                        job.log("심화 품질: " + health_mod.depth_text(_drep))
                        job.log("  요소: 원리=%s · 수치=%s · 반전=%s · 경고=%s · 숫자 %d개 · 상투어 구간 %d곳"
                                % ("✓" if _drep["elements"]["mechanism"] else "✗",
                                   "✓" if _drep["elements"]["numbers"] else "✗",
                                   "✓" if _drep["elements"]["myth"] else "✗",
                                   "✓" if _drep["elements"]["warning"] else "✗",
                                   int(_drep.get("numbers") or 0), len(_drep.get("shallow") or [])))
                        if _drep.get("shallow") or _drep.get("missing"):
                            _fixed = script_mod.deepen_health_scenes(
                                g, plan, scenes, facts, per, preset=preset, report=_drep,
                                log=job.log, should_stop=job.stop.is_set, axis=_axis, channel=_ch_name)
                            if _fixed:
                                _drep = health_mod.depth_report(scenes)
                                job.log("심화 재작성 %d장면 후: %s" % (_fixed, health_mod.depth_text(_drep)))
                        job.result["depthReport"] = _drep
                        job.result["depthText"] = health_mod.depth_text(_drep)
                except Exception as ex:
                    job.log("심화 품질 점검을 건너뜁니다: %s" % str(ex)[:120])
                if _curio:
                    try:
                        _grep2 = curiosity_mod.guard_topic_scenes(scenes, topic_text, plan=plan, log=job.log)
                        job.result["topicGuard2"] = _grep2
                    except Exception as ex:
                        job.log("주제 일관성 재점검을 건너뜁니다: %s" % str(ex)[:100])
            # v2.3.41 — 헬마드 공식(권위후킹·숫자단계·금액비교·공감·원리·구어체) 점검 + 8분 30초 중간광고 길이 가드
            if story_mod.is_health(mode):
                try:
                    if _curio:
                        # v2.3.50 — 제목 공식(숫자+질문) + 15초 훅 점검
                        _trep = curiosity_mod.title_report(plan.get("title") or "", topic_text)
                        job.log("제목 공식(숫자+질문): %s — %s"
                                % ("✓" if _trep.get("ok") else "✗", plan.get("title") or ""))
                        _hkrep = curiosity_mod.hook_report(scenes)
                        job.log(curiosity_mod.hook_report_text(_hkrep))
                        job.result["curiosityReport"] = {"title": _trep, "hook": _hkrep}
                    else:
                        _hrep = helmand_mod.validate(scenes, axis=_axis, hook=plan.get("hook") or "")
                        job.log("헬마드 공식 점검: " + helmand_mod.report_text(_hrep))
                        job.result["helmandReport"] = _hrep
                        job.result["helmandText"] = helmand_mod.report_text(_hrep)
                except Exception as ex:
                    job.log("공식 점검을 건너뜁니다: %s" % str(ex)[:120])
                try:
                    _mg = mon_mod.midroll_guard(seconds=health.get("seconds"))
                    job.log(mon_mod.midroll_line(seconds=health.get("seconds")))
                    job.result["midrollGuard"] = _mg
                except Exception as ex:
                    job.log("중간광고 길이 가드를 건너뜁니다: %s" % str(ex)[:100])
            # v2.3.8 — 장면 ↔ 그림 프롬프트·검색어·카메라 매핑 점검 (대사가 바뀌었으니 그림도 맞춘다)
            # v2.3.23 — 스틱맨·수면 낭독·랭킹 차트는 AI 그림 장면 매핑을 쓰지 않는다
            if not story_mod.is_zero_cost(mode) and not story_mod.is_story(mode) \
                    and not story_mod.is_infographic(mode):
                job.set_step(2, 92, "장면마다 대사·시대·지역을 그림과 맞추는 중…")
                try:
                    map_stats = scenemap_mod.enforce(scenes, log=job.log, category=cat)
                    job.log(scenemap_mod.map_text(map_stats))
                    for no, why in (map_stats.get("examples") or []):
                        job.log("  장면 %s — %s → 대사에 맞게 다시 씀" % (no, why))
                except Exception as ex:
                    job.log("장면 매핑 점검을 건너뜁니다: %s" % str(ex)[:120])
            script_text = script_mod.script_to_text(plan, scenes)
            with open(os.path.join(job.folder, "대본.md"), "w", encoding="utf-8") as f:
                f.write(script_text)
            job.result = {"script": script_text, "title": plan["title"],
                          "folder": job.folder, "mode": mode, "preset": preset,
                          "channelId": _ch_id, "axis": _axis,
                          "storyQuality": _story_q,
                          "depthReport": job.result.get("depthReport") or {},
                          "depthText": job.result.get("depthText") or "",
                          "helmandReport": job.result.get("helmandReport") or {},
                          "helmandText": job.result.get("helmandText") or "",
                          "midrollGuard": job.result.get("midrollGuard") or {},
                          "plan": {"title": plan["title"], "hook": plan.get("hook", ""),
                                                         "scenes": plan_slim(plan, scenes)}}

        util.write_json(os.path.join(job.folder, "작업상태.json"),
                        {"title": plan.get("title"), "input": job.input, "minutes": job.minutes,
                         "sources": [p for p in (data.get("pages") or []) if p.get("url")],
                         "scenes": [{"heading": s.get("heading"), "text": s["text"],
                                     "keyword_ko": s.get("keyword_ko"), "keyword_en": s.get("keyword_en"),
                                     "imagePromptEn": s.get("imagePromptEn"), "shot": s.get("shot"),
                                     "camera": s.get("camera"), "map": s.get("map")}
                                    for s in scenes]})
        _check_stop(job)

        # 3) 그림 — 스틱맨·랭킹 차트는 AI 없이 직접 렌더링(0원), 수면 낭독은 배경 1~3장만
        job.set_step(3, 0, "장면 그림을 준비하는 중…")
        stick = story_mod.is_stickman(mode)
        sleep_on = story_mod.is_sleep(mode)
        chart_on = story_mod.is_chart(mode)
        info_on = story_mod.is_infographic(mode)
        health_on = story_mod.is_health(mode)
        essay_on = story_mod.is_essay(mode)
        health_wm = _channel_display_name(s, _ch)
        essay_wm = _essay_channel_name(s)
        info_reuse = False
        info_photo_first = bool(s.get("infoPhotoFirst", True))
        scene_photos = []
        info_fallback_images = None
        if stick:
            scene_images = stick_mod.build_image_plan(
                scenes, job.folder, log=job.log, progress=_progress(job, 3, 0, 100),
                should_stop=job.stop.is_set, plan=dict(plan, preset=preset, mode=mode),
                preset=preset)
        elif chart_on:
            job.set_step(3, 10, "랭킹 차트를 그리는 중… (0원 · AI 그림 0%)")
            scene_images = chart_mod.build_stills(
                plan.get("chart") or {}, len(scenes), job.folder, log=job.log,
                progress=_progress(job, 3, 0, 100))
        elif health_on:
            # v2.3.29 — 건강창고: 합법 무료 실사 사진(실사 우선) + 스틱맨·비교 도표·체크리스트(0원 코드 렌더링)
            job.set_step(3, 8, "실사 사진·건강 도표를 준비하는 중… (합법 무료 실사 + 코드 도표 · AI 그림 0%)")
            job.log("건강창고: " + health_mod.board_summary(plan.get("board") or {}))
            # v2.3.44 — 편 간 실사 사진 중복 방지: 이전 편에 쓴 id·url 은 이번 검색에서 건너뜀
            health_photo_text = bool(s.get("healthPhotoText", False))
            _um_path = used_media_mod.default_path()
            um_skip_ids, um_skip_urls = set(), set()
            if _no_stock:
                # v2.3.58 — 무료 스톡 0%: Pixabay 실사 사진 검색·used_media 기록을 건너뛴다
                job.set_step(3, 8, "핵심 문구 카드·도표를 그리는 중… (무료 스톡 0% · 사진 없음)")
                job.log("무료 스톡 0%: Pixabay 실사 사진 검색 0회 — 핵심 문구 카드·도표로 장면을 채웁니다")
            else:
                try:
                    um_skip_ids, um_skip_urls = used_media_mod.used_sets(channel=_ch_id, path=_um_path)
                    if um_skip_ids or um_skip_urls:
                        job.log("편 간 사진 중복 방지: 이전 편에 쓴 실사 자산 %d건(id %d · url %d)은 이번 편에서 건너뜁니다"
                                % (len(um_skip_ids) + len(um_skip_urls), len(um_skip_ids), len(um_skip_urls)))
                except Exception as ex:
                    job.log("실사 사진 사용 기록을 읽지 못했습니다: %s" % str(ex)[:80])
                # v2.3.90 — 채널별 최근 사용 실사 장부(used_media_ledger.json)도 함께 회피
                try:
                    _lk = media_ledger_mod.channel_keys(_ch_id)
                    _lids = set(_lk.get("ids") or ())
                    _lurls = set(_lk.get("urls") or ())
                    if _lids or _lurls:
                        um_skip_ids |= _lids
                        um_skip_urls |= _lurls
                        job.log("채널 실사 장부(%s): 최근 사용한 사진 id %d · url %d → 이번 편에서 회피"
                                % (media_ledger_mod.FILENAME, len(_lids), len(_lurls)))
                except Exception as ex:
                    job.log("채널 실사 장부를 읽지 못했습니다: %s" % str(ex)[:80])
            _money_build = formats_mod.is_moneycheck(_fmt)
            scene_images = health_mod.build_stills(
                plan.get("board") or {}, len(scenes), job.folder, log=job.log,
                progress=_progress(job, 3, 0, 100), watermark=health_wm, settings=s,
                skip_ids=um_skip_ids, skip_urls=um_skip_urls, photo_text=health_photo_text, fmt=_fmt,
                photos=(not _no_stock and not _money_build))
            if _money_build:
                job.log("머니체크 TV: 실사 사진은 다중 컷 단계에서 키워드 실사 풀로 배정 — 60% 실사 · 30% 도표 · 10% 글자 카드")
                job.set_step(3, 12, "실사 풀 키워드 준비 중… (실사 60% · 도표 30% · 글자 카드 10%)")
            # v2.3.56 — 이전 편에서 이미 쓴 실사 스톡 ID·URL 스냅샷(remember 전) — 문지기 재사용 검사용
            try:
                job.stats["umUsedKeys"] = set("id:" + str(x) for x in um_skip_ids) | \
                    set("url:" + str(x) for x in um_skip_urls)
            except Exception:
                pass
            try:
                job.result["healthPhotoCredits"] = health_mod.photo_credits(plan.get("board") or {})
            except Exception:
                job.result["healthPhotoCredits"] = []
            job.log("건강창고 컷: %s %d컷 · 도표 %d컷 · 워터마크 '%s'"
                    % (("실사 배경 0컷(무료 스톡 0%)" if _no_stock else
                        ("장면 도표(실사는 다중 컷에서 배정)" if _money_build else "실사 배경")),
                       sum(1 for sl in (plan.get("board") or {}).get("slides") or [] if sl.get("photo")),
                       sum(1 for sl in (plan.get("board") or {}).get("slides") or [] if not sl.get("photo")),
                       health_wm))
        elif essay_on:
            # v2.3.34 — 교양·철학 만화: 로컬 일러스트 1순위 → HF 선택 훅 → 무료 명화·판화 + 실사(ESSAY_GRADE)
            job.set_step(3, 8, "교양 만화 일러스트를 준비하는 중… (로컬 일러스트 우선 · 무료 명화·실사 밝은 웹툰 톤 보정)")
            job.log("교양 만화: " + essay_mod.board_summary(plan.get("essay") or {}))
            scene_images = essay_mod.build_stills(
                plan.get("essay") or {}, scenes, job.folder, log=job.log,
                progress=_progress(job, 3, 0, 100), watermark=essay_wm, settings=s)
            try:
                job.result["essayPhotoCredits"] = essay_mod.photo_credits(plan.get("essay") or {})
            except Exception:
                job.result["essayPhotoCredits"] = []
            job.log("교양 만화 컷: %d컷 · 채널 워터마크 '%s'" % (len(scene_images), essay_wm))
        else:
            reuse = _reuse_images(job.folder, len(scenes))
            if reuse:
                scene_images = reuse
                job.log("이전에 만들어 둔 그림 %d장을 그대로 씁니다" % len(reuse))
            elif info_on and info_photo_first:
                # v2.3.30 — 인포그래픽: 만화 일러스트 대신 0원 합법 무료 실사 사진 중심.
                #   장면 키워드로 실사 사진 풀을 받아 두고, 5단계(성우 녹음 후)에서
                #   대본 문장 경계로 4~6초 컷을 나눠 사진/도표를 배정한다 (AI 그림 0회).
                job.set_step(3, 10, "실사 사진 풀을 받는 중… (합법 무료 스톡 · 0원 · AI 그림 0%)")
                scene_photos = info_mod.prepare_photo_pool(
                    scenes, job.folder, settings=s, log=job.log,
                    progress=_progress(job, 3, 0, 100), preset=preset,
                    title=plan.get("title") or job.input or "",
                    should_stop=job.stop.is_set)
                job.log("인포그래픽 " + info_mod.pool_summary(scene_photos))
                scene_images = info_mod.placeholder_images(scenes, scene_photos)
                job.result["infographicPhotoPool"] = sum(len(x or []) for x in scene_photos)
            elif info_on:
                # v2.3.28 — 저비용 그림: 긴 영상·유료 그림에서 그림을 몇 장만 만들어 줌/패닝·오버레이로 재활용
                low_on = bool(s.get("infoLowCost", True))
                want_cap = (info_mod.low_cost_limit(
                    len(scenes), job.minutes,
                    cap=(s.get("infoImageCap") or 0),
                    engine=str(s.get("imageEngine") or "free")) if low_on else len(scenes))
                if 0 < want_cap < len(scenes):
                    picks = info_mod.pick_image_indices(len(scenes), want_cap)
                    sub_scenes = [scenes[i] for i in picks]
                    job.set_step(3, 0, "인포그래픽 그림 %d장만 그리는 중… (나머지 %d장면은 재활용)"
                                 % (len(picks), len(scenes) - len(picks)))
                    sub_images = img_mod.build_image_plan(
                        sub_scenes, data, job.folder, log=job.log,
                        progress=_progress(job, 3, 0, 100), should_stop=job.stop.is_set,
                        stats=job.stats, settings=dict(s, mode=mode, storyPreset=preset, layout=_layout_in), plan=plan)
                    scene_images = info_mod.expand_images(sub_images, picks, len(scenes))
                    info_reuse = len(picks) < len(scenes)
                    job.log("저비용 그림: %d장만 만들어 %d장면에 줌/패닝·오버레이로 재활용합니다 (유료 그림 비용 최소)"
                            % (len(sub_images), len(scene_images)))
                else:
                    scene_images = img_mod.build_image_plan(
                        scenes, data, job.folder, log=job.log, progress=_progress(job, 3, 0, 100),
                        should_stop=job.stop.is_set, stats=job.stats,
                        settings=dict(s, mode=mode, storyPreset=preset, layout=_layout_in), plan=plan)
                info_fallback_images = scene_images
            else:
                scene_images = img_mod.build_image_plan(
                    scenes, data, job.folder, log=job.log, progress=_progress(job, 3, 0, 100),
                    should_stop=job.stop.is_set, stats=job.stats,
                    settings=dict(s, mode=mode, storyPreset=preset, layout=_layout_in,
                                  channelId=_ch_id), plan=plan)
                # v2.3.90 — 오디오북·실사 사진도 채널 장부에 기록 → 다음 편 같은 사진 회피
                if _audiobook_on or story_mod.is_story(mode):
                    try:
                        _lr = [c for c in (scene_images or []) if isinstance(c, dict)
                               and (c.get("stock") or c.get("url") or c.get("id"))
                               and str(c.get("audiobookRole") or "") != ""]
                        if _lr:
                            _la = media_ledger_mod.remember(
                                _ch_id or "algobomyeon", _lr,
                                episode=os.path.basename(str(job.folder or "").rstrip("\\/")),
                                role="audiobook")
                            if _la:
                                job.log("실사 장부 기록: 새 사진 %d장 → %s" % (_la, media_ledger_mod.FILENAME))
                    except Exception as ex:
                        job.log("실사 장부에 기록하지 못했습니다: %s" % str(ex)[:80])
        _check_stop(job)
        if not scene_images:
            raise RuntimeError("그림을 준비하지 못했습니다.")
        # v2.3.15 — 장면 그림 중복 자동 차단(다시 불러온 그림 경로 포함)
        # v2.3.23 — 수면 낭독(배경 1~3장 순환)·랭킹 차트(시점별 차트 프레임)는 의도된 반복이라 건너뛰다
        # v2.3.28 — 인포그래픽 저비용 재활용도 의도된 반복이라 건너뛴다
        if not (stick or sleep_on or chart_on or info_reuse or health_on or essay_on
                or (info_on and info_photo_first) or _audiobook_on):
            try:
                st0 = img_mod.uniqueness_stats_records(scene_images)
                if int(st0.get("duplicates") or 0) > 0:
                    job.log("[품질 게이트] 같은 그림이 %d장면에 중복 — 그 장면만 새 그림으로 다시 채웁니다"
                            % int(st0["duplicates"]))
                    scene_images, _st1 = img_mod.repair_unique_records(
                        scene_images, scenes, os.path.join(job.folder, "images"), data=data,
                        log=job.log, should_stop=job.stop.is_set,
                        settings=dict(s, mode=mode, storyPreset=preset))
            except Exception as ex:
                job.log("그림 중복 점검을 건너뜁니다: %s" % str(ex)[:100])

        # v2.3.1 — 🤗 무료 AI 움직임(Wan 2.2): HF 토큰이 있으면 앞 3장만 자동으로 움직인다.
        # 실패·한도 초과는 조용히 정지 이미지(Ken Burns)로 되돌린다 — 제작은 절대 멈추지 않는다.
        # v2.3.11 — 실패 원인을 검수보고에 남기고, 마지막에 '움직이는 장면 몇 초'를 따로 알린다.
        motion_clips = {}
        motion_stats = {}
        if (not stick) and (not sleep_on) and (not chart_on) and (not info_on) \
                and (not health_on) and (not essay_on) and str(s.get("hfToken") or "").strip() and s.get("hfMotion", True):
            job.set_step(3, 82, "무료 AI 움직임(앞 3장) 만드는 중…")
            try:
                motion_clips = hfvideo_mod.make_clips(
                    scene_images, job.folder, s.get("hfToken"), max_scenes=3,
                    log=job.log, should_stop=job.stop.is_set, stats=motion_stats)
            except Exception as ex:
                job.log("무료 AI 움직임을 건너뜁니다: %s" % str(ex)[:120])
                motion_clips = {}
            if motion_clips:
                job.log("무료 AI 움직임 %d장 적용 (나머지는 느린 줌)" % len(motion_clips))

        opening = None
        # v2.3.12 — 이번 배치/작업이 받은 값(job.base)이 있으면 그것을 먼저 본다 (원격·화면 체크 그대로)
        veo_on = bool((job.base or {}).get("veoOpening", s.get("veoOpening")))
        opening_clips = cost_mod.video_clips((job.base or {}).get("openingClips", s.get("openingClips")))
        if veo_on and not stick and not sleep_on and not chart_on and not info_on and not health_on and not essay_on:
            job.set_step(3, 78, "오프닝 움직이는 영상 만드는 중… (%d컷)" % opening_clips)
            opening = omni_mod.make_opening(
                scenes, scene_images, job.folder, s, log=job.log, clips=opening_clips,
                progress=_progress(job, 3, 78, 22), should_stop=job.stop.is_set, stats=job.stats)
            if opening:
                job.log("오프닝 영상 %.1f초를 첫 장면에 넣습니다" % opening["seconds"])
            else:
                job.log("오프닝 영상을 만들지 못해 그림으로 진행합니다")
        # v2.3.11 — 'AI 그림이 안 움직인다'를 완성 전에 한 줄로 알린다
        free_sec = len(motion_clips) * float(hfvideo_mod.DURATION_FRAMES)
        paid_sec = float((opening or {}).get("seconds") or 0.0)
        motion_sec = round(free_sec + paid_sec, 1)
        if opening:
            motion_sec = max(motion_sec, paid_sec)      # 오프닝이 첫 장면을 덮어쓴다
        if motion_sec <= 0:
            if sleep_on or chart_on or info_on or health_on or essay_on:
                job.log("0원 모드 — AI 움직이는 장면 없이 %s"
                        % ("수면 배경을 숨쉬듯 천천히 줌하며 이어 갑니다" if sleep_on
                           else ("건강창고 실사·도표 컷(0원 코드 렌더링 — 스틱맨·차트·루틴 + 하단 큰 자막 · 사진 컷은 부드러운 Ken Burns)을 "
                                 "그대로 영상으로 잇습니다" if health_on
                                 else ("교양 만화 일러스트와 크림화이트·네이비 챕터 카드·미니멀 자막을 부드러운 Ken Burns로 "
                                       "그대로 영상으로 잇습니다 (ESSAY_GRADE 통일)" if essay_on
                                       else ("인포그래픽 오버레이(Pillow 0원 — 노란 핵심라벨·요약카드·큰 자막)를 "
                                             "정지 그림 위에 얹습니다" if info_on
                                             else "움직이는 차트 애니메이션으로 만듭니다")))))
            else:
                job.log("움직이는 장면 0초 — 정지 그림 + 느린 줌으로 만들어집니다. "
                        "설정 ②의 '오프닝 움직이는 영상'(1컷 약 %s원)을 켜면 첫 장면이 움직입니다"
                        % format(cost_mod.video_won(1), ","))
        else:
            job.log("움직이는 장면 약 %.0f초 (무료 %d장%s)"
                    % (motion_sec, len(motion_clips),
                       (" + 오프닝 %.1f초" % paid_sec) if paid_sec else ""))

        # 4) 성우 + BGM
        job.set_step(4, 0, "성우 녹음 준비…")
        # v2.3.58 — 재조립(_reuse_tts)은 성우 재사용 모드: 캐시만 이어 붙이고 새 TTS 호출 0회
        #   (캐시가 비면 build_narration 안에서 기존 audio/scene_*.wav 로 되살린다)
        narration = speech_mod.build_narration(
            scenes, job.folder, dict(s, mode=mode, storyPreset=preset), log=job.log, progress=_progress(job, 4, 0, 85),
            should_stop=job.stop.is_set)
        _check_stop(job)
        job.stats["voice_chars"] = sum(len(x["text"]) for x in scenes)
        job.stats["voice_engine"] = narration.get("engine", "free")
        # v2.3.15 — Whisper(faster-whisper) 정밀 싱크: 실제 발화 시각으로 문장·자막 타이밍 보정
        #   (미설치면 백그라운드 자동 설치 · 실패·시간 초과면 실측 음성 길이 타임라인 그대로)
        try:
            wsinfo = whisper_mod.refine_narration(
                narration.get("wav"), narration.get("scenes") or [],
                gap=float(narration.get("gap", 0.8) or 0.8), log=job.log,
                should_stop=job.stop.is_set, duration=float(narration.get("duration") or 0.0))
            job.result["whisperSync"] = wsinfo
        except Exception as ex:
            job.log("Whisper 정밀 싱크를 건너뜁니다 — 실측 길이 기준으로 진행: %s" % str(ex)[:100])
            job.result["whisperSync"] = {"ok": False, "engine": "measured"}
        job.set_step(4, 88, "잔잔한 수면 앰비언트 소리를 만드는 중…" if sleep_on else "다큐 BGM 만드는 중…")
        total_audio = narration["duration"]
        bgm_path = os.path.join(job.folder, "audio", "bgm.wav")
        try:
            base_vol = float(s.get("bgmVolume", 0.11) or 0.11)
        except Exception:
            base_vol = 0.11
        if sleep_on:
            bgm_style = sleep_mod.ambient_style(preset)
            bgm_vol = max(base_vol, 0.16)
            amb_label = {"rain": "잔잔한 빗소리", "fireplace": "벽난로 모닥불",
                         "night": "밤 공기 드론"}.get(bgm_style, bgm_style)
        elif _audiobook_on:
            # v2.3.88 — 오디오북 라디오: 어둡고 무거운 첼로 대신 잔잔하고 편안한 BGM
            bgm_style, bgm_vol, amb_label = "calm", base_vol, "잔잔한 마림바"
        else:
            bgm_style, bgm_vol, amb_label = "doc", base_vol, "첼로"
        music_mod.make_bgm(bgm_path, total_audio + 6, volume=bgm_vol, style=bgm_style)
        mixed = os.path.join(job.folder, "audio", "mix.wav")
        music_mod.mix_audio(narration["wav"], bgm_path, mixed, narration["ffmpeg"],
                            volume=bgm_vol, total=total_audio)
        job.log("내레이션 + %s BGM 믹싱 완료 (%.0f초 · 0원 자체 합성)" % (amb_label, total_audio))

        # 5) 영상
        job.set_step(5, 0, "영상 조립 중…")
        # 컷 전환(xfade 0.8초)이 내레이션 전환 순간에 맞물리도록
        # 장면 그림 길이 = 내레이션 길이 + 장면 사이 여백 + 디졸브
        # (전에는 1.5초 고정이라 장면마다 0.1초씩 어긋나 25장면이면 2.5초 밀렸다)
        try:
            gap = float(narration.get("gap", 0.8) or 0.8)
        except Exception:
            gap = 0.8
        # v2.3.44 — 건강창고는 장면·컷 전환을 크로스페이드 없는 하드 컷(0초)으로 잇는다
        #   (크로스페이드 중 05/224·06/224 배지와 글자가 반투명하게 겹치던 문제 제거)
        xfade_v = float(health_mod.XFADE_CUT) if health_on else float(video_mod.XFADE)
        tail = video_mod.scene_tail(gap, xfade_v)
        # v2.3.0 — 웹툰·실화 스토리 모드: 하단 핵심 단어 강조 자막 (역사 다큐는 무자막 그대로)
        scene_subs = {}
        # v2.3.28 — 인포그래픽 다큐는 자체 0원 오버레이(노란 배지·요약카드·큰 자막)로 자막을 만든다
        if subs_on and not info_on and not health_on and not essay_on:
            job.set_step(5, 0, "하단 자막 만드는 중…")
            try:
                # v2.3.77 — 시니어 큰 자막 프리셋(인생사연 라디오): 기본은 지금과 똑같다(size 52 · 18자 · 외곽선 0)
                _sub_st = sub_mod.caption_style(preset=preset, settings=s, mode=mode)
                cues = sub_mod.build_cues(narration["scenes"], gap=gap, tail=tail,
                                          limit=_sub_st["cueLimit"])
                subs_dir = os.path.join(job.folder, "자막")
                scene_subs = sub_mod.render_scene_pngs(cues["scenes"], subs_dir,
                                                       size=_sub_st["size"], margin_v=_sub_st["marginV"],
                                                       stroke=_sub_st.get("stroke", 0))
                sub_mod.write_srt(cues["all"], os.path.join(subs_dir, "자막.srt"))
                try:
                    sub_mod.write_ass(cues["all"], os.path.join(subs_dir, "자막.ass"))
                except Exception:
                    pass
                job.log("하단 자막 %d줄 · 숫자 강조 %d곳%s (자막/자막.srt 저장)"
                        % (len(cues["all"]), sub_mod.count_emphasis(cues["all"]),
                           (" · 시니어 큰 자막 %dpx" % _sub_st["size"] if _sub_st.get("preset") == "senior" else "")))
            except Exception as ex:
                job.log("하단 자막을 만들지 못해 자막 없이 계속합니다: %s" % str(ex)[:120])
                scene_subs = {}
        scene_plan = []
        # v2.3.23 — 📊 랭킹 차트: 내레이션 길이에 맞춘 움직이는 차트 클립을 장면 동영상으로 넣는다
        chart_clips = {}
        if chart_on:
            try:
                job.set_step(5, 5, "움직이는 차트 애니메이션 만드는 중… (0원)")
                chart_durs = [round(sc["duration"] + tail, 3) for sc in narration["scenes"]]
                clips = chart_mod.build_clips(
                    plan.get("chart") or {}, chart_durs, job.folder, narration["ffmpeg"],
                    log=job.log, progress=_progress(job, 5, 5, 30), should_stop=job.stop.is_set)
                chart_clips = {i: p for i, p in enumerate(clips)}
            except Exception as ex:
                job.log("차트 애니메이션을 만들지 못해 정지 차트로 진행합니다: %s" % str(ex)[:120])
                chart_clips = {}
        for i, sc in enumerate(narration["scenes"]):
            dur = round(sc["duration"] + tail, 3)
            cues = (scene_subs[i] if i < len(scene_subs) else [])
            clip = chart_clips.get(i) or motion_clips.get(i) or ""
            if clip and chart_clips.get(i):
                scene_plan.append({"video": clip, "duration": dur, "cues": cues,
                                   "image": scene_images[i]["path"]})
            elif clip:
                # v2.3.21 — 클립이 장면보다 짧으면 원본 정지 그림의 느린 줌으로 부드럽게 잇는다
                scene_plan.append({"video": clip, "duration": dur, "cues": cues,
                                   "image": scene_images[i]["path"]})
            else:
                # v2.3.7 — 옛 사진이 컬러 복원된 장면은 '흑백 → 컬러' 전환 시간을 넘긴다
                scene_plan.append({"image": scene_images[i]["path"], "duration": dur,
                                   "cues": cues,
                                   "sweep": float(scene_images[i].get("sweep") or 0),
                                   "camera": (scenes[i].get("camera") if i < len(scenes) else "") if not sleep_on else "breathe"})
        if info_on:
            # v2.3.28 — 인포그래픽은 장면마다 줌/패닝을 돌려 재활용 그림도 다른 화면처럼 보이게
            for _idx, _sp in enumerate(scene_plan):
                if _sp.get("image"):
                    _sp["camera"] = info_mod.camera_for(_idx)
        if health_on:
            # v2.3.29 — 건강창고 도표·실사 컷은 글씨·선이 선명해야 하므로 카메라 줌/패닝 없이 1:1 정지
            for _idx, _sp in enumerate(scene_plan):
                _sp["camera"] = ""
        if opening:
            scene_plan[0] = {"video": opening["path"], "duration": scene_plan[0]["duration"],
                             "cues": scene_plan[0].get("cues") or [],
                             "image": scene_images[0]["path"]}      # v2.3.21 오프닝 꼬리 이어받기
        # v2.3.4 — 챕터를 먼저 계산해 화면 챕터 자막(왼쪽 아래 다큐 스타일)을 장면에 붙인다.
        #  설명란 타임스탬프와 영상 자막이 같은 시각·같은 이름을 쓰게 한 곳에서 만든다.
        # v2.3.28 — 인포그래픽은 설계도의 chapter 가 바뀌는 지점을 목차로 쓴다
        if essay_on:
            # v2.3.34 — 교양 만화: 챕터가 바뀌는 지점을 설명란 타임스탬프(`01 · 인격신`)로
            chapters = essay_mod.chapter_markers(scene_plan, scenes)
        elif health_on:
            # v2.3.29 — 건강창고: 도표 제목이 바뀌는 지점을 설명란 타임스탬프로
            chapters = health_mod.chapter_markers(scene_plan, scenes)
        elif info_on:
            chapters = info_mod.chapter_markers(scene_plan, scenes)
        else:
            chapters = _chapters(scene_plan, plan, scenes)
        # v2.3.57 — ⑫ 챕터가 비면 장면 길이로 00:00~ 타임스탬프 자동 생성
        if not chapters:
            try:
                chapters = mon_mod.auto_chapters(scene_plan, scenes, plan=plan)
            except Exception:
                chapters = []
        if essay_on:
            # v2.3.34 — 0원 Pillow 오버레이: 크림화이트·네이비 챕터 타이틀 카드 + 미니멀 하단 자막
            try:
                job.set_step(5, 55, "교양 만화 챕터 카드·자막 그리는 중… (0원)")
                ov = essay_mod.render_scene_overlays(
                    scenes, narration["scenes"], scene_plan,
                    os.path.join(job.folder, "교양만화_오버레이"), chapters=chapters,
                    subs_on=bool(subs_on), tail=tail, log=job.log, watermark=essay_wm)
                for idx, rows_ in (ov or {}).items():
                    if 0 <= int(idx) < len(scene_plan):
                        scene_plan[int(idx)]["cues"] = list(scene_plan[int(idx)].get("cues") or []) + list(rows_ or [])
                job.result["essayOverlays"] = sum(len(v or []) for v in (ov or {}).values())
            except Exception as ex:
                job.log("교양 만화 오버레이를 얹지 못해 계속합니다: %s" % str(ex)[:140])
        elif health_on:
            # v2.3.29 — 0원 Pillow 하단 큰 자막(실사·도표 컷 위에 흰 글씨 + 검정 외곽선 + 반투명 박스)
            try:
                job.set_step(5, 55, "건강창고 큰 자막 그리는 중… (0원)")
                ov = health_mod.render_scene_overlays(
                    scenes, narration["scenes"], scene_plan,
                    os.path.join(job.folder, "건강창고_자막"),
                    subs_on=bool(subs_on), tail=tail, log=job.log)
                for idx, rows_ in (ov or {}).items():
                    if 0 <= int(idx) < len(scene_plan):
                        scene_plan[int(idx)]["cues"] = list(scene_plan[int(idx)].get("cues") or []) + list(rows_ or [])
                job.result["healthOverlays"] = sum(len(v or []) for v in (ov or {}).values())
            except Exception as ex:
                job.log("건강창고 자막을 얹지 못해 계속합니다: %s" % str(ex)[:140])
        elif info_on:
            # v2.3.28 — 0원 Pillow 오버레이: 노란 핵심라벨 · 우상단 챕터 배지 · 요약카드 · 큰 2줄 자막
            try:
                job.set_step(5, 55, "인포그래픽 오버레이 그리는 중… (0원)")
                ov = info_mod.render_scene_overlays(
                    scenes, narration["scenes"], scene_plan,
                    os.path.join(job.folder, "인포그래픽"), chapters=chapters,
                    subs_on=bool(subs_on), tail=tail, log=job.log,
                    show_cards=bool((job.base or {}).get("infoCards", s.get("infoCards", False))),
                    watermark=str(s.get("channelName") or info_mod.CHANNEL_WATERMARK))
                for idx, rows_ in (ov or {}).items():
                    if 0 <= int(idx) < len(scene_plan):
                        scene_plan[int(idx)]["cues"] = list(scene_plan[int(idx)].get("cues") or []) + list(rows_ or [])
                job.result["infographicOverlays"] = sum(len(v or []) for v in (ov or {}).values())
            except Exception as ex:
                job.log("인포그래픽 오버레이를 얹지 못해 계속합니다: %s" % str(ex)[:140])
        elif not stick and not story_mod.is_story(mode) and not sleep_on and not chart_on and not essay_on:      # 역사 다큐에만 챕터 카드
            try:
                ch_cues = _chapter_cues(chapters, scene_plan, job.folder, log=job.log)
                for idx, rows in ch_cues.items():
                    scene_plan[idx]["cues"] = list(scene_plan[idx].get("cues") or []) + rows
            except Exception as ex:
                job.log("챕터 카드를 얹지 못해 계속합니다: %s" % str(ex)[:120])
        # v2.3.7 — 실제 옛 사진을 쓴 장면은 우하단에 사진 출처(라이선스)를 남긴다
        try:
            cr_cues = _credit_cues(scene_images, scene_plan, job.folder, log=job.log)
            for idx, rows_ in cr_cues.items():
                scene_plan[idx]["cues"] = list(scene_plan[idx].get("cues") or []) + rows_
        except Exception as ex:
            job.log("사진 출처 크레딧을 얹지 못해 계속합니다: %s" % str(ex)[:120])
        # v2.3.30 — 대본 문장 맞춤 다중 컷: 한 사진이 15~40초씩 머물지 않게 3~6초 서브컷으로
        #   나누고 컷마다 다른 실사 사진/도표를 넣는다 (health·infographic 공통 · 0원).
        if health_on:
            try:
                # v2.3.58 — 무료 스톡 0% 모드 · 재조립은 기존 ai_explain/ai_cut_*.jpg 만 재사용 (새 유료 호출 0회)
                _reuse_ai_dir = os.path.join(job.folder, "ai_explain") if _reuse_ai else ""
                cut_images, cut_plan, cut_info = health_mod.expand_cuts(
                    plan.get("board") or {}, scenes, narration["scenes"], scene_plan,
                    scene_images, job.folder, gap=gap, settings=s, watermark=health_wm,
                    log=job.log, skip_ids=um_skip_ids, skip_urls=um_skip_urls,
                    xfade=xfade_v, photo_text=health_photo_text,
                    should_stop=job.stop.is_set, fmt=_fmt,
                    no_stock=_no_stock, reuse_ai_dir=_reuse_ai_dir)
                if cut_images and len(cut_plan) == len(cut_images):
                    scene_images, scene_plan = cut_images, cut_plan
                    job.result["healthCuts"] = cut_info
                    job.result["healthPhotoCredits"] = list(cut_info.get("credits") or [])
                    # v2.3.54 — 유료 AI 설명 그림(Nano Banana 3) 장수·금액을 검수보고에 남긴다
                    job.result["paidAiCount"] = int(cut_info.get("paidAiCount") or 0)
                    job.result["paidAiUsd"] = round(float(cut_info.get("paidAiUsd") or 0.0), 4)
                    job.result["paidAiWon"] = int(cut_info.get("paidAiWon") or 0)
                    job.log("건강창고 다중 컷: " + health_mod.cut_summary(cut_info))
                    # v2.3.44 — 이번 편에 쓴 실사 사진·영상을 기록 → 다음 편은 다른 사진을 뽑는다
                    #   (v2.3.58 — 무료 스톡 0% 재조립은 실사 스톡을 쓰지 않으므로 기록·remember 하지 않는다)
                    if not _no_stock:
                        try:
                            _ep = str((job.base or {}).get("batch") or (job.base or {}).get("taskId")
                                      or os.path.basename(job.folder) or "")
                            _added = used_media_mod.remember(
                                [c for c in scene_images if c.get("photo_asset_id") or c.get("video_asset_id")],
                                channel=_ch_id, episode=_ep, path=_um_path)
                            if _added:
                                job.log("편 간 사진 중복 방지 기록: 새 실사 자산 %d건 → %s"
                                        % (_added, used_media_mod.FILENAME))
                            # v2.3.90 — 채널별 최근 사용 실사 장부(해시·dHash 포함)
                            _lrecs = [c for c in scene_images if isinstance(c, dict)
                                      and (c.get("photo_url") or c.get("photo_id") or c.get("photo_path"))]
                            _ladd = media_ledger_mod.remember(_ch_id, _lrecs, episode=_ep, role="health")
                            if _ladd:
                                job.log("실사 장부 기록: 새 사진 %d장 → %s"
                                        % (_ladd, media_ledger_mod.FILENAME))
                        except Exception as ex:
                            job.log("실사 사진 사용 기록을 남기지 못했습니다: %s" % str(ex)[:80])
                    # ============================================== v2.3.65 — 🤗 무료 AI 움직임(Wan 2.2 · 0원)
                    #   원인: curiosity(일상·도시 원리)는 mode='health' 로 돌아 health_on=True →
                    #   위의 v2.3.1 움직임 블록이 health_on 때문에 건너뛰어졌다(그래서 늘 0초).
                    #   여기서 컷이 정해진 뒤 **앞 3컷(우선 AI 설명 그림)** 을 Wan 2.2 로 움직인다.
                    #   실패·ZeroGPU 시간 초과는 조용히 정지 그림 + 느린 켄번즈로 되돌린다(0원).
                    if (_curio or str(_fmt or "") == "moneycheck") and cut_images and cut_plan:
                        try:
                            _hf_on = bool(str(s.get("hfToken") or "").strip()) and bool(
                                (job.base or {}).get("hfMotion", s.get("hfMotion", True)))
                            if _hf_on:
                                _pick = []
                                for _ci, _rec in enumerate(scene_images):
                                    # v2.3.65 — 글자·표·차트 컷(diagram)은 휘어짐이 가독성을 해쳐 건너뛴다(사진·AI 그림 컷만)
                                    if str(_rec.get("kind") or "") != "photo":
                                        continue
                                    # v2.3.72 — 대사 동기화 0원 모션 오버레이가 이미 붙은 컷은 HF가 덮어쓰지 않는다
                                    try:
                                        if _ci < len(cut_plan) and cut_plan[_ci].get("video"):
                                            continue
                                    except Exception:
                                        pass
                                    _pp = str(_rec.get("photo_path") or _rec.get("path") or "")
                                    if not _pp or not os.path.isfile(_pp):
                                        continue
                                    _pick.append((0 if _rec.get("ai_explain") else 1, _ci, _pp))
                                _pick.sort(key=lambda t: (t[0], t[1]))
                                _pick = _pick[:3]
                                if _pick:
                                    job.set_step(3, 86, "무료 AI 움직임(Wan 2.2 · 앞 3컷 · 0원) 만드는 중…")
                                    motion_clips = hfvideo_mod.make_clips(
                                        [{"path": p} for _a, _c, p in _pick], job.folder,
                                        s.get("hfToken"), max_scenes=3, log=job.log,
                                        should_stop=job.stop.is_set, stats=motion_stats)
                                    _clip_map = {}
                                    for _k, _cp in (motion_clips or {}).items():
                                        try:
                                            _ki = int(_k)
                                        except Exception:
                                            continue
                                        if 0 <= _ki < len(_pick):
                                            _clip_map[_pick[_ki][1]] = _cp
                                    if _clip_map:
                                        try:
                                            _ffx, _ffp = util.find_ffmpeg(lambda *_: None)
                                        except Exception:
                                            _ffx, _ffp = "", ""
                                        for _ci, _cp in _clip_map.items():
                                            _it = cut_plan[_ci]
                                            _D = float(_it.get("duration") or 0.0)
                                            try:
                                                _cd = float(util.probe_duration(_cp, _ffp) or 0.0)
                                            except Exception:
                                                _cd = 0.0
                                            if _cd <= 0.2:
                                                _cd = float(hfvideo_mod.DURATION_FRAMES)
                                            _it["video"] = _cp
                                            _it["clip_tail"] = 0.8      # 같은 그림의 느린 켄번즈 꼬리로 이어받기
                                            if _D > _cd + 0.05:
                                                _sp = max(0.5, round(_cd / _D, 3))
                                                if _sp < 0.999:
                                                    _it["video_speed"] = _sp
                                        motion_sec = round(len(_clip_map) * float(hfvideo_mod.DURATION_FRAMES) + paid_sec, 1)
                                        job.log("무료 AI 움직임 %d컷 적용 (Wan 2.2 · 0원 · 앞 3컷 우선 AI 그림 · 나머지는 느린 켄번즈)"
                                                % len(_clip_map))
                                    else:
                                        _err = " · ".join(str(x) for x in (motion_stats.get("errors") or [])[:2])
                                        job.log("무료 AI 움직임 0컷 — 정지 그림 + 느린 켄번즈로 계속합니다%s"
                                                % ((" (" + _err[:120] + ")") if _err else ""))
                                    _hf_sum = hfvideo_mod.motion_summary(motion_stats, motion_clips)
                                    job.stats["hfVideo"] = _hf_sum
                                    job.result["hfVideoClipsAttempted"] = int(_hf_sum.get("attempted") or 0)
                                    job.result["hfVideoClipsSucceeded"] = int(_hf_sum.get("succeeded") or 0)
                                    job.result["hfVideoSeconds"] = float(_hf_sum.get("seconds") or 0.0)
                        except Exception as ex:
                            job.log("무료 AI 움직임을 건너뜁니다: %s" % str(ex)[:120])
            except Exception as ex:
                job.log("건강창고 다중 컷을 만들지 못해 장면당 1컷으로 계속합니다: %s" % str(ex)[:160])
        elif info_on:
            try:
                cut_images, cut_plan, cut_info = info_mod.expand_cuts(
                    scenes, narration["scenes"], scene_plan, scene_photos, job.folder,
                    gap=gap, settings=s, log=job.log, preset=preset,
                    watermark=str(s.get("channelName") or info_mod.CHANNEL_WATERMARK),
                    fallback_images=info_fallback_images, should_stop=job.stop.is_set)
                if cut_images and len(cut_plan) == len(cut_images):
                    scene_images, scene_plan = cut_images, cut_plan
                    job.result["infographicCuts"] = cut_info
                    job.result["infographicPhotoCredits"] = list(cut_info.get("credits") or [])
                    job.log("인포그래픽 다중 컷: " + info_mod.cut_summary(cut_info))
            except Exception as ex:
                job.log("인포그래픽 다중 컷을 만들지 못해 장면당 1컷으로 계속합니다: %s" % str(ex)[:160])
        # v2.3.88 — 출력 해상도: 시니어 인생사연은 기본 2K(2560×1440), 설정 renderQuality 로 조정
        try:
            _render_size = video_mod.render_size_for(s, mode, preset)
        except Exception:
            _render_size = None
        final = video_mod.render(scene_plan, job.folder, mixed, log=job.log,
                                 progress=_progress(job, 5, 0, 100),
                                 should_stop=job.stop.is_set, bgm_volume=bgm_vol,
                                 size=_render_size, waveform=bool(_audiobook_on),
                                 grade=("null" if (stick or chart_on) else
                                        (video_mod.SLEEP_GRADE if sleep_on else
                                         (video_mod.ESSAY_GRADE if essay_on else
                                          (video_mod.HEALTH_GRADE if health_on else None)))),
                                 motion=(not stick), first_boost=bool(health_on),
                                 xfade=xfade_v)
        video_path = os.path.join(job.folder, "본편.mp4")
        if os.path.abspath(final) != os.path.abspath(video_path):
            if os.path.isfile(video_path):
                os.remove(video_path)
            os.replace(final, video_path)
        # v2.3.6 — '사진만 남고 영상이 없다'를 막는 마지막 관문:
        #   이름을 바꾼 뒤 실제 mp4(영상+음성 스트림)인지 다시 확인한다.
        vok, vinfo = video_mod.check_video(video_path, narration["ffprobe"])
        if not vok:
            raise RuntimeError("본편 mp4 를 만들지 못했습니다 — %s (%s). 그림·대본은 %s 에 그대로 있습니다."
                               % (vinfo.get("reason"), video_path, job.folder))
        job.log("영상 확인: %.0f초 · %d×%d · 음성 포함 (%s)"
                % (vinfo.get("duration") or 0, vinfo.get("width") or 0,
                   vinfo.get("height") or 0, os.path.basename(video_path)))
        _check_stop(job)
        # v2.3.15 — 제작 완료 직전 자동 품질 게이트(고유 그림·중복 경고·실제 성우·렌더 방식)
        qgate = _quality_gate(job, scene_images, narration)
        # v2.3.56 — 🧹 렌더 후 최종 샘플 검사: 본편.mp4 에서 12프레임을 뽑아 백지·단색이 있으면 업로드 중단
        if story_mod.is_health(mode):
            try:
                _bs = quality_guard_mod.video_blank_samples(
                    video_path, ffmpeg=(narration or {}).get("ffmpeg"), n=12,
                    duration=(vinfo.get("duration") or narration.get("duration") or 0), log=job.log)
                qgate["blankVideoSamples"] = int(_bs.get("checked") or 0)
                qgate["blankVideoFrameCount"] = int(_bs.get("count") or 0)
                qgate["blankVideoTimes"] = _bs.get("times") or []
                if qgate["blankVideoFrameCount"] > 0:
                    qgate["ok"] = False
                    qgate["blankFrameCount"] = int(qgate.get("blankFrameCount") or 0) + qgate["blankVideoFrameCount"]
                    _bmsg = ("[자동 문지기] 렌더 후 최종 샘플 %d프레임 중 백지·단색 %d프레임 (%s초) — 업로드를 중단합니다"
                             % (qgate["blankVideoSamples"], qgate["blankVideoFrameCount"],
                                ", ".join(str(x) for x in qgate["blankVideoTimes"][:8])))
                    qgate["warnings"].append(_bmsg)
                    job.log(_bmsg)
                else:
                    job.log("렌더 후 최종 샘플 검사 통과: %d프레임 백지·단색 0"
                            % qgate["blankVideoSamples"])
            except Exception as ex:
                job.log("렌더 후 샘플 검사를 건너뜁니다: %s" % str(ex)[:100])
            _blocked = []
            if int(qgate.get("blankFrameCount") or 0) > 0:
                _blocked.append("백지·단색 컷 %d개" % int(qgate.get("blankFrameCount") or 0))
            if int(qgate.get("mediaDuplicateCount") or 0) > 0:
                _blocked.append("한 편 같은 사진 중복 %d건" % int(qgate.get("mediaDuplicateCount") or 0))
            if int(qgate.get("crossEpisodeReuseCount") or 0) > 0:
                _blocked.append("이전 편 실사 스톡 재사용 %d건" % int(qgate.get("crossEpisodeReuseCount") or 0))
            if qgate.get("sourceImageBlocked"):
                _blocked.append("원본 그림 반복 — " + " · ".join(qgate.get("sourceImageReasons") or [])[:140])
            if qgate.get("strictGateBlocked"):
                _blocked.append("엄격 품질 게이트 — " + " · ".join(qgate.get("strictGateReasons") or [])[:180])
            if _blocked:
                # v2.3.73 — 차단은 유지하되 제작 전체를 실패로 끝내지 않는다:
                #   유튜브 업로드만 막고(uploadBlocked) 사람이 눈으로 볼 수 있게
                #   검수 미리보기(콘택트시트.jpg·검수보고.md)를 sync/history_previews 로 배달한다.
                _qblk_q = ("[자동 문지기] 업로드 차단 — " + " · ".join(_blocked)
                           + " (검수보고를 보고 판단해 주세요)")
                qgate["ok"] = False
                qgate["uploadBlocked"] = _qblk_q
                job.log(_qblk_q)
                job.log("자동 문지기 차단 — 유튜브 업로드만 막고 검수 미리보기(콘택트시트·검수보고)를 배달합니다")
                try:
                    _hb_failure(_qblk_q, job.logs,
                                task={"id": job.id, "title": job.input or plan.get("title") or ""})
                except Exception:
                    pass

        # v2.3.57 — ④ 첫 15초 이탈 방지 게이트: 질문 + 반전 훅 + 대표 단면·핵심 컷 자동 점검·경고
        try:
            _f15 = quality_guard_mod.first15_report(scene_plan, scenes, scene_images,
                                                    mode=mode, preset=preset)
            qgate["first15Gate"] = _f15
            job.result["first15Gate"] = _f15
            if _f15.get("ok"):
                job.log("[첫 15초 게이트] " + str(_f15.get("line") or "통과"))
            else:
                qgate["warnings"] = list(qgate.get("warnings") or []) + [str(_f15.get("line") or "")]
                job.log("[첫 15초 게이트 경고] " + " · ".join(_f15.get("issues") or []))
        except Exception as ex:
            job.log("첫 15초 게이트를 건너뜁니다: %s" % str(ex)[:100])

        # 6) 유튜브 메타 (제목 3안·썸네일·설명·재생목록·고정댓글) + 유입용 세로 쇼츠
        job.set_step(5, 97, "유튜브 제목·썸네일 만드는 중…")
        dur = util.probe_duration(video_path, narration["ffprobe"])
        meta = _make_meta(s, plan, scenes, data, job.minutes, mode=mode, preset=preset, axis=_axis,
                          channel=_ch)
        if job.base.get("structure"):
            meta["structure"] = str(job.base.get("structure") or "")
        if _ch and _ch.get("disclaimer") and not story_mod.is_story(mode):
            meta["channelDisclaimer"] = str(_ch.get("disclaimer"))
        if story_mod.is_story(mode):
            # v2.3.88 — 시니어 사연 설명란에는 옛 건강 채널 면책 문구를 절대 넣지 않는다
            meta["channelDisclaimer"] = ""
            meta["description"] = story_mod.scrub_health_disclaimer(meta.get("description") or "")
        if story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset):
            # v2.3.50 — 일상·도시 원리: '의학적 진단' 고지 대신 공개 자료·예시 수치 고지(notices 에 포함)
            meta["channelDisclaimer"] = ""
        if story_mod.is_health(mode):
            meta["shortsFunnel"] = mon_mod.shorts_funnel("", plan.get("title") or "")
            job.log("고정댓글: 저장용 5줄 체크표 + 질문 1줄"
                    + (" + 제휴 안내 슬롯" if "📎 안내" in str(meta.get("pinned_comment") or "") else ""))
            if meta.get("safetyReport"):
                job.log(str(meta["safetyReport"].get("line") or "수익화 안전 가드"))
            for _c in (meta.get("ctrTitles") or []):
                job.log("  CTR 제목[%s]: %s" % (_c.get("type") or "", _c.get("title") or ""))
        if essay_on:
            meta["photoCredits"] = list(job.result.get("essayPhotoCredits") or [])
        elif health_on:
            meta["photoCredits"] = list(job.result.get("healthPhotoCredits") or [])
        elif info_on:
            meta["photoCredits"] = list(job.result.get("infographicPhotoCredits") or [])
        if chart_on and plan.get("chart"):
            cs0 = plan["chart"]
            meta["chartNote"] = ("단위: %s%s · 시점: %s ~ %s · %s" % (
                cs0.get("unit") or "", (" (%s)" % cs0["unitNote"]) if cs0.get("unitNote") else "",
                (cs0.get("periods") or [""])[0], (cs0.get("periods") or [""])[-1],
                cs0.get("note") or ("예시 수치" if cs0.get("fallback") else "공개 자료 기반 재구성")))
        thumb_img = _pick_thumb_source(scene_images, scenes, settings=s, log=job.log)
        _thumb_raw = False           # v2.3.90 — 썸네일 배경이 '배지가 없는 원본 사진'인가
        if health_on:
            # v2.3.44 — 건강창고 썸네일은 글자·배지가 구워 넣은 컷이 아니라 '원본 실사 사진'으로
            #   만든다(분할 썸네일 왼쪽 경계에서 글자가 잘리는 문제 원천 차단)
            try:
                _raw = []
                for c in scene_images:
                    p0 = str(c.get("photo_path") or "")
                    if c.get("kind") == "photo" and p0 and os.path.isfile(p0):
                        _raw.append({"path": p0, "source": "health", "title": str(c.get("query") or ""),
                                     "kind": "photo", "photo": True, "layout": str(c.get("layout") or ""),
                                     "query": str(c.get("query") or c.get("photo_query") or ""),
                                     "tags": str(c.get("tags") or c.get("photo_tags") or ""),
                                     "text": str(c.get("text") or ""),
                                     "scene": int(c.get("scene") or 0),
                                     "cut_no": int(c.get("cut_no") or 0),
                                     "ai_explain": bool(c.get("ai_explain")),
                                     "ai_engine": str(c.get("ai_engine") or ""),
                                     "ai_paid": bool(c.get("ai_paid")),
                                     "ai_prompt": str(c.get("ai_prompt") or "")})
                if _raw:
                    from engine import pixabay as _pb_mod
                    _bright = [r for r in _raw if (_pb_mod.image_luma(r["path"]) or 0) >= 90]
                    cand_thumb = _bright or _raw
                    _t = ""
                    if any(r.get("ai_explain") for r in _raw):
                        # v2.3.54 — 핵심 원리 AI 설명 그림(유료 Nano Banana 3)이 있으면
                        #   그중 가장 주제와 잘 맞는 대표 1장(훅/단면)을 썸네일 배경으로 우선 사용 (알고보면 TV · 머니체크 TV)
                        try:
                            _t = curiosity_mod.pick_ai_explain_thumbnail(
                                _raw, title=str(plan.get("title") or ""),
                                topic=str(topic_text or job.input or ""), log=job.log)
                        except Exception as ex:
                            job.log("AI 설명 그림 썸네일 배경을 고르지 못해 실사 경로로: %s" % str(ex)[:80])
                    if curiosity_mod.is_curiosity_preset(preset):
                        # v2.3.51 — 제목·주제 핵심어(엘리베이터 → elevator)와 직접 맞는 앞쪽 고해상도 컷 최우선
                        #   · 시골·자연 풍경 태그(오두막·헛간·초원·농장·수도꼭지) 배경은 제외
                        #   · 밝기 90 필터로 주제 컷이 빠지지 않게 전체 _raw 후보를 넘긴다
                        if not _t:
                            try:
                                _t = curiosity_mod.pick_thumbnail_photo(
                                    _raw, title=str(plan.get("title") or ""),
                                    topic=str(topic_text or job.input or ""), log=job.log)
                            except Exception as ex:
                                job.log("일상·도시 원리 썸네일 배경을 고르지 못해 기본 방식으로: %s" % str(ex)[:80])
                    # v2.3.91 — 머니체크 TV: 주제와 맞는 실사 사진을 고른다(서류 창고·물류 선반 배제)
                    if not _t and formats_mod.is_moneycheck(_fmt):
                        try:
                            from engine import photo_pool as _pool_thumb
                            _t = _pool_thumb.pick_thumbnail_photo(
                                _raw, title=str(plan.get("title") or ""),
                                topic=str(topic_text or job.input or ""), log=job.log)
                        except Exception as ex:
                            job.log("머니체크 썸네일 배경을 고르지 못해 기본 방식으로: %s" % str(ex)[:80])
                    if not _t:
                        _t = _pick_thumb_source(cand_thumb, None, settings=s, log=job.log)
                    if _t:
                        thumb_img = _t
                        _thumb_raw = True
                        if _no_stock:
                            job.log("건강창고 썸네일 배경: 글자·배지 없는 원본 AI 설명 그림으로 고름")
                        else:
                            job.log("건강창고 썸네일 배경: 글자·배지 없는 원본 실사 사진으로 고름")
            except Exception as ex:
                job.log("건강창고 썸네일 원본 사진을 고르지 못해 컷으로 계속합니다: %s" % str(ex)[:80])
        # v2.3.78 — senior 썸네일 배지: 채널명(인생사연 라디오) 기본 · thumbnailBadge=off 면 뺀다
        # v2.3.79 — 명령(job.base)의 thumbnailBadge 를 먼저 보고, 없을 때만 저장 설정을 본다.
        #   "off"·false·none 이면 채널 지정(channelId=senior_radio)이 있어도 뱃지를 아예 그리지 않는다.
        _thumb_badge = _resolve_thumb_badge(job.base, s, _ch, _senior_story)
        # v2.3.90 — 썸네일 배지 겹침 수리: 배경이 원본 사진이 아니면(배지가 이미 박힌 컷 PNG) 초록 배지를
        #   또 그리지 않는다 — 2027-01-02 머니체크 썸네일 왼쪽 위 '초록 배지 뒤 노란 딱지' 겹침.
        _tb_use = (health_wm if health_on else _thumb_badge) if (not health_on or _thumb_raw) else ""
        if health_on and not _thumb_raw:
            job.log("썸네일 배지: 배경 컷에 채널 배지가 이미 있어 초록 배지를 겹쳐 그리지 않습니다")
        thumbs = thumb_mod.make_variants(thumb_img, job.folder,
                                         meta.get("thumbnail_lines") or [],
                                         meta.get("thumbnail_alt_lines") or [],
                                         fallback_text=plan.get("title") or "",
                                         tag=meta.get("thumbnail_tag") or "",
                                         subject=meta.get("thumbnail_subject") or "",
                                         minutes=job.minutes, safe=bool(health_on or _senior_story),
                                         full=bool(health_on or _senior_story),
                                         badge=_tb_use)
        thumb_path = thumbs.get("a") or ""
        thumb_b = thumbs.get("b") or ""
        if not thumb_path:
            job.log("썸네일 생성 실패")
        if thumb_b:
            job.log("썸네일 2종 완성 (A/B 테스트용)")
        ad_breaks = _ad_breaks(scene_plan, dur, xfade=xfade_v)
        credits = _credits(scene_images)
        try:
            _stock_line = _stock_credit_line(scene_images)
            if _stock_line:
                meta["stockCreditLine"] = _stock_line
        except Exception:
            pass
        shorts = ""
        shorts_info = {}
        health_shorts = health_on and bool(pace_mod.normalize(s).get("enabled", True))
        _ch_shorts = _ch_defs.get("shorts")
        if _ch_shorts is None:
            _ch_shorts = True
        if job.base.get("shorts", _ch_shorts) and not chart_on and not sleep_on \
                and (not health_on or health_shorts):
            job.set_step(5, 98, "유입용 쇼츠 만드는 중…")
            try:
                sp = os.path.join(job.folder, "쇼츠_예고편.mp4")
                if stick:
                    info = _stick_shorts(job, scene_images, narration, tail, mixed, sp,
                                         gap=gap, log=job.log)
                    if not info:
                        raise RuntimeError("세로 쇼츠 장면을 만들지 못했습니다")
                    shorts = os.path.basename(sp)
                    shorts_info = info
                    job.log("스틱맨 세로 쇼츠 완성 (9:16 · %d장면 · %d초 · 본편 링크용)"
                            % (info.get("scenes", 0), round(info.get("sec", 0))))
                else:
                    # v2.3.77 — 쇼츠 기본: 완성된 본편의 앞부분(0~45초 · 문장 경계) 대사·오디오를 그대로 떼어
                    #   2D 졸라맨(0원 벡터 · 9:16) + 96BPM 잔잔 BGM + 끝카드 훅. 실패하면 기존 프레임 경로로 폴백.
                    _sk_info = {}
                    if stick_mod.shorts_visual_default(s) == "stickman":
                        _sk_info = _stickman_shorts_from_main(
                            job, narration, scene_plan, scenes, dur,
                            title=(plan.get("title") or (meta.get("titles") or [""])[0] or ""),
                            s=s, log=job.log)
                    if _sk_info:
                        shorts = os.path.basename(sp)
                        shorts_info = _sk_info
                        job.log("앞부분 졸라맨 쇼츠 완성 (본편 %s초부터 %s초 · 문장 경계 컷 · 96BPM · 9:16 · %d프레임)"
                                % (_sk_info.get("start"), _sk_info.get("sec"), _sk_info.get("frames", 0)))
                    else:
                        # v2.3.32 — 건강창고 쇼츠는 페이스 기본값(28~35초 · 카드 4초 포함) 창을 쓴다
                        sw = pace_mod.shorts_window(s) if (health_on or essay_on) else None
                        if sw:
                            start, sec = shorts_mod.pick_window(scene_plan, scenes, dur,
                                                                target=sw["target"],
                                                                card_sec=sw["cardSec"],
                                                                xfade=xfade_v)
                            job.log("건강창고 쇼츠 페이스: 약 %d~%d초 (본편 링크 자동 포함)"
                                    % (sw["secMin"], sw["secMax"]))
                        else:
                            start, sec = shorts_mod.pick_window(scene_plan, scenes, dur, xfade=xfade_v)
                        # v2.3.74 — 🎯 쇼츠 마지막 2.5초 본편 유입 엔딩 훅 (0원 · 길이 증가 0)
                        # v2.3.77 — 완성된 본편에서 뗀 쇼츠(건강·교양·카드) 전체에 엔딩 훅 적용
                        #   카드형(스토리 등)은 프레임 대사가 62% 아래끝까지 차서 본편 몸통엔 스킵, 끝카드(마지막 2.5초)에 훅
                        hk_on = bool(shorts_hook_mod.enabled(s))
                        hk_sec = shorts_hook_mod.hook_sec(s) if hk_on else 0.0
                        hk_info = {"enabled": hk_on, "sec": hk_sec,
                                   "line": shorts_hook_mod.hook_line(s),
                                   "ctaText": shorts_hook_mod.cta_text(s)}
                        if hk_on:
                            try:
                                _sec_before = float(sec)
                                sec, _hk_cut = shorts_hook_mod.cliffhanger(scene_plan, scenes, start, sec,
                                                                           xfade=xfade_v)
                                hk_info["trim"] = _hk_cut
                                if _hk_cut.get("trimmed"):
                                    job.log("쇼츠 엔딩 훅: 핵심 반전 직전에서 깔끔히 끊음 %.1f초 → %.1f초 (%s)"
                                            % (_sec_before, float(sec),
                                               "반전 앞" if _hk_cut.get("beforeReveal") else "문장 경계"))
                            except Exception as ex:
                                job.log("쇼츠 엔딩 훅 컷 조정을 건너뜁니다: %s" % str(ex)[:80])
                        # v2.3.16 카드형 역사 쇼츠 — 흰 카드 + 위 후킹 제목 + 가운데 실사 영상 + 아래 대사
                        card, frame = None, None
                        hook = (plan.get("title") or (meta.get("titles") or [""])[0] or "").strip()
                        caption = ""
                        try:
                            caption = shorts_mod.pick_caption(scene_plan, scenes, start, sec, xfade=xfade_v)
                            if health_on:
                                # v2.3.33 — 알고보면(건강) 쇼츠는 유튜브 쇼츠 안전 구역 프레임(720×1280)
                                #   배지 y>=0.095H · 제목 0.14~0.24H · 자막 하단<=0.675H · 우측 여백 16%
                                frame = shorts_mod.make_health_frame(
                                    os.path.join(job.folder, "쇼츠_프레임.png"),
                                    title=hook, subtitle=caption, badge=health_mod.channel_badge(health_wm))
                            elif essay_on:
                                # v2.3.34 — 교양 만화 쇼츠: 크림화이트 칩 + 네이비 테두리·글씨 · v2.3.33 안전 구역 그대로
                                frame = essay_mod.make_essay_frame(
                                    os.path.join(job.folder, "쇼츠_프레임.png"),
                                    title=hook, subtitle=caption, badge=(essay_wm or "알고보면 교양"))
                            else:
                                frame = shorts_mod.make_card_frame(
                                    os.path.join(job.folder, "쇼츠_카드.png"),
                                    title=hook, caption=caption,
                                    badge="역사 다큐")
                                # v2.3.47 — 본편 하단에 구워진 자막이 있는 모드(스토리·인포그래픽)는
                                #   쇼츠 배경에서 본편 위 80%만 쓴다(쇼츠에 본편 자막 잡재가 보이지 않게)
                                if subs_on or info_on:
                                    frame["srcKeepTop"] = video_mod.SHORTS_SRC_KEEP_TOP
                            card = shorts_mod.make_card(
                                os.path.join(job.folder, "쇼츠_끝카드.png"),
                                hook, line1=shorts_mod.END_LINE_FIXED, line2="본편 전체 보기")
                        except Exception as ex:
                            job.log("쇼츠 카드 만들기 실패 — 카드 없이 진행: %s" % str(ex)[:80])
                        hk_body, hk_card = None, None
                        if hk_on and hk_sec > 0.2:
                            try:
                                if health_on or essay_on:
                                    hk_body = shorts_hook_mod.build_sequence(
                                        os.path.join(job.folder, "쇼츠_훅"), "health",
                                        line=hk_info["line"], cta=hk_info["ctaText"], settings=s)
                                if card:
                                    hk_card = shorts_hook_mod.build_sequence(
                                        os.path.join(job.folder, "쇼츠_훅_카드"), "card",
                                        line=hk_info["line"], cta=hk_info["ctaText"], settings=s)
                                if hk_body:
                                    hk_info["body"] = {"count": hk_body["count"], "fps": hk_body["fps"],
                                                       "hookBox": list(hk_body["hookBox"] or []),
                                                       "ctaBox": list(hk_body["ctaBox"] or [])}
                                if hk_card:
                                    hk_info["card"] = {"count": hk_card["count"], "fps": hk_card["fps"],
                                                       "hookBox": list(hk_card["hookBox"] or []),
                                                       "ctaBox": list(hk_card["ctaBox"] or [])}
                            except Exception as ex:
                                job.log("쇼츠 엔딩 훅 오버레이를 건너뜁니다: %s" % str(ex)[:80])
                        video_mod.make_card_shorts(video_path, sp, narration["ffmpeg"], start, sec,
                                                   frame=frame, end_card=card,
                                                   end_sec=shorts_mod.CARD_SEC if card else 0.0,
                                                   hook_seq=hk_body, hook_sec=hk_sec if hk_body else 0.0,
                                                   card_hook_seq=hk_card,
                                                   card_hook_sec=hk_sec if hk_card else 0.0)
                        shorts = os.path.basename(sp)
                        total_sec = sec + (shorts_mod.CARD_SEC if card else 0.0)
                        shorts_info = {"start": start, "sec": round(total_sec, 1), "card": bool(card),
                                       "style": "card" if frame else "crop",
                                       "hookTitle": hook, "caption": caption,
                                       "hook": hk_info}
                        job.log("유입용 카드형 쇼츠 완성 (9:16 · 흰 카드 · %d초 · 본편 %d:%02d부터)"
                                % (round(total_sec), int(start) // 60, int(start) % 60))
                        if hk_on:
                            job.log("  쇼츠 엔딩 훅(마지막 %.1f초): \"%s\" + \"%s\" · 바운스 화살표 %d단계%s"
                                    % (hk_sec, hk_info["line"], hk_info["ctaText"],
                                       int(((hk_info.get("body") or hk_info.get("card") or {}).get("count")) or 0),
                                       "" if hk_body else " (끝카드)"))
                        job.log("  카드 제목: %s / 대사: %s" % (hook[:40], (caption or "")[:40]))
            except Exception as ex:
                job.log("쇼츠 실패: %s" % str(ex)[:100])
        _write_meta_files(job.folder, meta, chapters, plan, data, dur, scenes,
                          credits=credits, ad_breaks=ad_breaks, mode=mode, preset=preset,
                          thumbnail_b=os.path.basename(thumb_b) if thumb_b else "")
        # v2.3.57(14) — 👁 0원 자체 AI 눈 검수: 썸네일 + 콘택트시트(대표 장면)을 무료 Gemini Vision 으로 점검
        if story_mod.is_health(mode):
            try:
                _rep = []
                for _c in (scene_images or []):
                    _p = str(_c.get("path") or _c.get("photo_path") or "")
                    if _p and os.path.isfile(_p) and _p not in _rep:
                        _rep.append(_p)
                    if len(_rep) >= 4:
                        break
                _cs = ""
                if _rep:
                    try:
                        _cs = vision_qa_mod.make_contact_sheet(
                            _rep, os.path.join(job.folder, "자체검수_콘택트시트.jpg"))
                    except Exception:
                        _cs = ""
                _qa_imgs = [p for p in (thumb_path, thumb_b, _cs) if p]
                _qa = vision_qa_mod.qa_episode(
                    folder=job.folder, title=str(plan.get("title") or job.input or ""),
                    topic=str(job.input or ""),
                    texts=[str((sc or {}).get("text") or "") for sc in (scenes or [])[:2]],
                    settings=s, log=job.log, images=_qa_imgs, max_images=4)
                qgate["selfQa"] = _qa
                if not _qa.get("pass", True):
                    _qmsg = "[자체 검수] 주의 — " + ", ".join(
                        str(x) for x in (_qa.get("issues") or [])[:3] or ["확인 필요"])
                    qgate["warnings"] = list(qgate.get("warnings") or []) + [_qmsg]
                    # v2.3.60 — 심각한 주제 오매칭(딴 주제 그림)이면 자동 업로드를 승인하지 않는다
                    _qblk = ""
                    try:
                        _qblk = str(vision_qa_mod.selfqa_block_reason(_qa) or "")
                    except Exception:
                        _qblk = ""
                    if _qblk:
                        qgate["ok"] = False
                        qgate["selfQaBlocked"] = True
                        qgate["selfQaBlockReason"] = _qblk
                        _qmsg2 = "[자체 검수] 업로드 차단 — " + _qblk
                        qgate["warnings"] = list(qgate.get("warnings") or []) + [_qmsg2]
                        job.log(_qmsg2)
                        try:
                            _hb_failure(_qblk, job.logs,
                                        task={"id": job.id, "title": job.input or plan.get("title") or ""})
                        except Exception:
                            pass
            except Exception as ex:
                job.log("자체 AI 눈 검수를 건너뜁니다: %s" % str(ex)[:100])
        # 유튜브에 올릴 최종 설명란(챕터·출처·해시태그 포함)을 그대로 결과에 담는다
        full_desc = _description_text(meta, chapters, data, credits, mode=mode)
        _cleanup(job.folder)

        job.result = {
            "script": script_mod.script_to_text(plan, scenes),
            "title": plan["title"], "titles": meta.get("titles") or [plan["title"]],
            "altTitles": (meta.get("titles") or [])[1:4],
            "mode": mode, "preset": preset,
            "description": full_desc,
            "hashtags": meta.get("hashtags", []),
            "tags": meta.get("tags", []),
            "chapters": chapters,
            "adBreaks": ad_breaks,
            "credits": credits,
            "pinned_comment": meta.get("pinned_comment", ""),
            "pinnedComment": meta.get("pinned_comment", ""),
            "channelId": _ch_id, "channelName": str((_ch or {}).get("name") or ""),
            "axis": _axis,
            "ctrTitles": meta.get("ctrTitles") or [],
            "ctrThumbnailLines": meta.get("ctrThumbnailLines") or [],
            "shortsFunnel": meta.get("shortsFunnel") or {},
            "factCheckNote": meta.get("factCheckNote") or "",
            "safetyReport": meta.get("safetyReport") or {},
            "viewerQuestion": meta.get("viewerQuestion") or str(_story_q.get("endingQuestion") or ""),
            "storyQuality": _story_q,
            "ctrFormula": meta.get("ctrFormula") or "",
            "midrollGuard": meta.get("midrollGuard") or job.result.get("midrollGuard") or {},
            "playlist": meta.get("playlist", ""),
            "thumbnail": os.path.basename(thumb_path) if thumb_path else "",
            "thumbnailB": os.path.basename(thumb_b) if thumb_b else "",
            "thumbnail_lines": meta.get("thumbnail_lines") or [],
            "thumbnailTag": meta.get("thumbnail_tag") or "",
            "thumbnailSubject": meta.get("thumbnail_subject") or "",
            "subtitle": ("자막/자막.srt" if scene_subs else ""),
            "video": os.path.basename(video_path),
            "shorts": shorts,
            "shortsStart": shorts_info.get("start", 0.0),
            "shortsSec": shorts_info.get("sec", 0.0),
            "shortsStyle": shorts_info.get("style", ""),          # v2.3.16 card | crop
            "shortsCaption": shorts_info.get("caption", ""),
            "shortsHook": shorts_info.get("hook") or {},
            "folder": job.folder,
            "duration": int(dur),
            "scenes": len(scenes),
            "chars": sum(len(x["text"]) for x in scenes),
            "narrationCheck": script_mod.narration_report(scenes),
            "sources": [p.get("url") for p in (data.get("pages") or [])][:5],
            "opening": bool(opening),
            # v2.3.11 — 실제로 움직인 장면(초). 0이면 검수보고에 경고로 남긴다.
            "motionSeconds": motion_sec,
            "motionFreeClips": len(motion_clips),
            "motionFreeErrors": [str(e)[:120] for e in (motion_stats.get("errors") or [])][:3],
            # v2.3.65 — 무료 Wan 2.2 움직임 시도·성공·초 (HF ZeroGPU 실패면 0 으로 정직하게 남는다)
            "hfVideoClipsAttempted": int(job.result.get("hfVideoClipsAttempted") or motion_stats.get("attempted") or 0),
            "hfVideoClipsSucceeded": int(job.result.get("hfVideoClipsSucceeded") or len(motion_clips or {})),
            "hfVideoSeconds": float(job.result.get("hfVideoSeconds") if job.result.get("hfVideoSeconds") is not None
                                     else round(len(motion_clips or {}) * float(hfvideo_mod.DURATION_FRAMES), 1)),
            "chapterCards": len(chapters or []),
            "narrationSubs": bool(scene_subs),
            "aiNotice": AI_NOTICE,
            "refRewrite": bool(ref_block),
            "subsOn": bool(scene_subs) or bool(info_on) or bool(health_on) or bool(essay_on),
            "infoOverlays": int(job.result.get("infographicOverlays") or 0),
            "healthOverlays": int(job.result.get("healthOverlays") or 0),
            "essayOverlays": int(job.result.get("essayOverlays") or 0),
            "essayPhotoCredits": list(job.result.get("essayPhotoCredits") or []),
            "healthPhotoCredits": list(job.result.get("healthPhotoCredits") or []),
            "infographicPhotoCredits": list(job.result.get("infographicPhotoCredits") or []),
            "healthCuts": job.result.get("healthCuts") or {},
            "lowMatchScenes": (job.result.get("healthCuts") or {}).get("lowMatchScenes") or [],
            "videoRatio": (job.result.get("healthCuts") or {}).get("videoRatio"),
            "depthReport": job.result.get("depthReport") or {},
            "infographicCuts": job.result.get("infographicCuts") or {},
            # v2.3.15 — 품질 게이트(검수보고에 그대로 기록)
            "actualVoiceEngine": qgate.get("actualVoiceEngine") or "",
            "renderMode": qgate.get("renderMode") or "",
            "renderModeLabel": qgate.get("renderModeLabel") or "",
            "uniqueImageCount": int(qgate.get("uniqueImageCount") or 0),
            "totalSceneCount": int(qgate.get("totalSceneCount") or len(scenes)),
            "duplicateImageCount": int(qgate.get("duplicateImageCount") or 0),
            "duplicateImageScenes": qgate.get("duplicateImageScenes") or [],
            "similarImageCount": int(qgate.get("similarImageCount") or 0),
            "similarImageScenes": qgate.get("similarImageScenes") or [],
            "qualityGate": qgate,
            # v2.3.54 — 유료 AI 설명 그림(Nano Banana 3) 장수·금액 — 결과 dict 를 새로 만들 때도 그대로 싣는다
            "paidAiCount": int(job.result.get("paidAiCount") or 0),
            "paidAiUsd": round(float(job.result.get("paidAiUsd") or 0.0), 4),
            "paidAiWon": int(job.result.get("paidAiWon") or 0),
            # v2.3.81 — 한 편 성우 혼합 자동 검사 · 그림 밝기 가드 결과
            "voiceMixOk": bool(qgate.get("voiceMixOk", True)),
            "voiceCombos": qgate.get("voiceCombos") or [],
            "voiceSummary": str(qgate.get("voiceSummaryLine") or ""),
            "brightnessMean": qgate.get("brightnessMean"),
            "brightnessMin": qgate.get("brightnessMin"),
            "darkSceneCount": int(qgate.get("darkSceneCount") or 0),
            "brightnessLine": str(qgate.get("brightnessLine") or ""),
            # v2.3.56 — 자동 문지기 결과(백지·단색 컷 0 · 한 편 중복 0 · 이전 편 재사용 0)
            "blankFrameCount": int(qgate.get("blankFrameCount") or 0),
            "mediaDuplicateCount": int(qgate.get("mediaDuplicateCount") or 0),
            "crossEpisodeReuseCount": int(qgate.get("crossEpisodeReuseCount") or 0),
            # v2.3.57 — ④ 첫 15초 게이트 · ⑤ A/B 3세트 · ⑩ 전개 구조 · ⑥ 유료 예산 · ⑨ 음량
            "first15Gate": qgate.get("first15Gate") or {},
            "abSets": meta.get("abSets") or [],
            "structure": str(job.base.get("structure") or ""),
            "shortsFunnelEndLine": mon_mod.SHORTS_END_LINE,
            "shortsHookLine": mon_mod.SHORTS_HOOK_LINE,
            "shortsHookCta": mon_mod.SHORTS_CTA_TEXT,
            "shortsPinnedComment": shorts_hook_mod.pinned_comment_draft("", plan.get("title") or ""),
            "paidBudgetWon": int(((job.result.get("healthCuts") or {}).get("aiExplain") or {}).get("budgetWon") or 0),
            "paidBudgetBlocked": int(((job.result.get("healthCuts") or {}).get("aiExplain") or {}).get("budgetBlocked") or 0),
            "audioNorm": dict(getattr(audio_norm_mod, "LAST", {}) or {}),
            # v2.3.57(14) — 0원 자체 AI 눈 검수 (썸네일 + 콘택트시트)
            "selfQaPass": bool((qgate.get("selfQa") or {}).get("pass", True)),
            "selfQaIssues": list((qgate.get("selfQa") or {}).get("issues") or []),
            "selfQaSummary": str((qgate.get("selfQa") or {}).get("summary") or ""),
            "selfQa": qgate.get("selfQa") or {},
            # v2.3.60 — 심각한 주제 오매칭이면 자동 업로드 차단 사유를 결과에 남긴다
            "selfQaBlocked": bool(qgate.get("selfQaBlocked")),
            "selfQaBlockReason": str(qgate.get("selfQaBlockReason") or ""),
            "uploadBlocked": str(qgate.get("selfQaBlockReason") or qgate.get("uploadBlocked") or ""),
            # v2.3.60 — 밑에 깔린 실제 원본 그림 기준 반복 지표
            "uniqueSourceImageCount": int(qgate.get("uniqueSourceImageCount") or 0),
            "repeatedSourceImageCount": int(qgate.get("repeatedSourceImageCount") or 0),
            "maxConsecutiveSameSource": int(qgate.get("maxConsecutiveSameSource") or 0),
            "sourceImageBlocked": bool(qgate.get("sourceImageBlocked")),
            "perceptualDuplicateCount": int(qgate.get("perceptualDuplicateCount") or 0),
            "perceptualPairs": list(qgate.get("perceptualPairs") or []),
            # v2.3.72 — 엄격 품질 게이트(그림 커버리지·빈 글자 카드·연속 유사 구도·후반 30%)
            "strictGateBlocked": bool(qgate.get("strictGateBlocked")),
            "strictGateReasons": list(qgate.get("strictGateReasons") or []),
            "pictureSceneCount": int(qgate.get("pictureSceneCount") or 0),
            "pictureSceneRatio": float(qgate.get("pictureSceneRatio") or 0.0),
            "blankCardCuts": int(qgate.get("blankCardCuts") or 0),
            "blankCardRatio": float(qgate.get("blankCardRatio") or 0.0),
            "similarRunMax": int(qgate.get("similarRunMax") or 0),
            "tail30Coverage": float(qgate.get("tail30Coverage") or 0.0),
            "motionOverlay": ((job.result.get("healthCuts") or {}).get("motionOverlay") or {}),
            "narrationGraphics": ((job.result.get("healthCuts") or {}).get("narrationGraphics") or {}),
            "whisperSync": job.result.get("whisperSync") or {},
        }
        # v2.3.15 — 품질 기록 파일(검수보고 백필·재전송 때도 읽는다)
        try:
            util.write_json(os.path.join(job.folder, "제작품질.json"), {
                "version": version_mod.VERSION, "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                **{k: qgate.get(k) for k in ("uniqueImageCount", "totalSceneCount",
                                             "duplicateImageCount", "duplicateImageScenes",
                                             "similarImageCount", "similarImageScenes",
                                             "actualVoiceEngine", "renderMode", "renderModeLabel",
                                             "ok", "warnings",
                                             "blankFrameCount", "blankFrameCuts", "blankVideoSamples",
                                             "blankVideoFrameCount", "blankVideoTimes",
                                             "mediaDuplicateCount", "crossEpisodeReuseCount",
                                             "similarMediaCount", "mediaDuplicateExamples",
                                             "mediaReuseExamples", "mediaChecked",
                                             "uniqueSourceImageCount", "repeatedSourceImageCount",
                                             "maxConsecutiveSameSource", "sourceImageCutCount",
                                             "sourceImageSceneCount", "sourceSceneCoverage",
                                             "sourceImageBlocked", "sourceImageReasons",
                                             "graphicSceneCount", "visualSceneCount", "visualSceneCoverage",
                                             "strictGateBlocked", "strictGateReasons", "pictureSceneCount",
                                             "pictureSceneRatio", "blankCardCuts", "blankCardRatio",
                                             "similarRunMax", "similarPairs", "tail30Coverage",
                                             "voiceMixOk", "voiceComboCount", "voiceCombos",
                                             "voiceSegments", "voiceSummaryLine",
                                             "brightnessMean", "brightnessMin", "brightnessMax",
                                             "brightnessFloor", "darkSceneCount", "darkScenes",
                                             "brightnessLine")},
                "qualityGate": qgate,
                "paidAiCount": int(job.result.get("paidAiCount") or 0),
                "paidAiUsd": round(float(job.result.get("paidAiUsd") or 0.0), 4),
                "paidAiWon": int(job.result.get("paidAiWon") or 0),
                "aiExplain": (job.result.get("healthCuts") or {}).get("aiExplain") or {},
                "selfQa": qgate.get("selfQa") or {},
                "whisperSync": job.result.get("whisperSync") or {},
                "upscale": job.stats.get("upscale") or {},
                "imageStats": {k: job.stats.get(k) for k in
                               ("images_total", "images_unique", "images_duplicate",
                                "duplicate_images_dropped", "unique_refilled")
                               if k in job.stats}})
        except Exception as ex:
            job.log("품질 기록 저장을 건너뜁니다: %s" % str(ex)[:80])
        job.status = "done"
        # v2.3.3 — 제작로그를 폴더에 남긴다 (나중에 검수보고·백필이 읽는다)
        try:
            with open(os.path.join(job.folder, share_mod.LOG_TXT), "w", encoding="utf-8") as f:
                f.write("\n".join(job.logs) + "\n")
        except Exception:
            pass
        job.set_step(len(STEPS) + 1, 100, "완성!")
        job.log("완성: %s (약 %d분 %02d초)" % (video_path, int(dur // 60), int(dur % 60)))
        # v2.3.2 — 완성본을 로이에게 검수 배달 (별도 스레드 · 제작·업로드를 막지 않는다)
        if not (job.base or {}).get("deferShare"):
            _share_later(job)
    except Interrupted as ex:
        job.status = "cancelled"
        job.message = str(ex) or "중지되었습니다"
        job.log("작업 중지")
    except Exception as ex:
        job.status = "error"
        job.error = str(ex)
        job.message = str(ex)[:300]
        job.log("오류: " + str(ex)[:400])
        traceback.print_exc()
        # v2.3.54 — 실패 사유(≤300자)와 제작로그 마지막 15줄을 상태 보고에 남긴다(키·토큰 가림)
        _hb_failure(job.error, job.logs, task={"id": job.id, "title": job.input})
        # v2.3.6 — 실패해도 왜 멈췄는지 폴더에 남긴다(사진만 보고 원인을 모르는 일 방지)
        try:
            if job.folder:
                util.ensure_dir(job.folder)
                with open(os.path.join(job.folder, "제작실패.txt"), "w", encoding="utf-8") as f:
                    f.write("제작이 끝까지 가지 못했습니다.\n"
                            "이유: %s\n\n" % str(ex)[:2000])
                    f.write("PC 에는 남은 그림·대본·음성은 그대로 있습니다.\n"
                            "아래 로그 마지막 줄이 원인입니다 — 이 파일을 로이에게 보내면 바로 고칩니다.\n\n")
                    f.write("\n".join(job.logs[-60:]) + "\n")
                with open(os.path.join(job.folder, share_mod.LOG_TXT), "w", encoding="utf-8") as f:
                    f.write("\n".join(job.logs) + "\n")
                # v2.3.6 — 영상이 안 나온 이유를 로이에게도 보낸다(완성본이 없어도 보고는 간다)
                if not (job.base or {}).get("deferShare"):
                    try:
                        share_mod.share_failure_async(folder=job.folder, error=str(ex),
                                                      logs=list(job.logs), log=job.log)
                    except Exception:
                        pass
        except Exception:
            pass
    finally:
        with LOCK:
            if RUNNING.get("id") == job.id:
                RUNNING["id"] = None
        _hb_event("job-end")      # v2.3.13


# ------------------------------------------------------------------ 완전 자동(배치)
def run_batch(batch):
    """1편씩 파이프라인을 돌리고, 끝난 편마다 유튜브 업로드를 붙인다."""
    action = (batch.plan or {}).get("action") or "local"
    slots = (batch.plan or {}).get("slots") or []
    mode = story_mod.normalize_mode((batch.base or {}).get("mode"))
    _ch_id = str((batch.base or {}).get("channelId") or "")
    # v2.3.54 — 새 배치를 시작하면 지난 실패 기록은 비운다 (이번 실패만 남긴다)
    try:
        heartbeat_mod.clear_failure()
    except Exception:
        pass
    _ch_arg = "" if _ch_id in ("", channels_mod.ALGOBOMYEON["id"]) else _ch_id
    # v2.3.73 — 로그에는 실제 channelId 프로필 이름(알고보면 TV · 머니체크 TV)으로 — 옛 '건강 도표 전용 채널' 라벨 제거
    _ch_log = _channel_log_label(mode, _ch_id)
    yt_ready = False
    _blocked_notes = []          # v2.3.60 — 자체 검수 주제 오매칭 · v2.3.73 — 자동 문지기 차단으로 업로드를 건너뛴 사유
    try:
        if action != "local":
            yt_ready = _yt_connected(mode, _ch_id or None)
            if yt_ready:
                batch.log("유튜브 연결 확인 ✓ (%s 전용 채널) — 편마다 자동 업로드합니다" % _ch_log)
            else:
                st = yt_mod.status(mode)
                if st.get("needsReconnect"):
                    batch.log("%s 유튜브 연결이 만료되었거나 댓글 권한이 없어 재연결이 필요합니다 — "
                              "업로드를 건너뛰고 내 PC에만 저장합니다. (%s)"
                              % (_ch_log, st.get("reason") or ""))
                else:
                    batch.log("%s 전용 유튜브 채널이 연결되어 있지 않아 업로드를 건너뛰고 내 PC에만 저장합니다"
                              % _ch_log)
        for i, ep in enumerate(batch.episodes):
            if batch.stop_ev.is_set():
                batch.status = "cancelled"
                batch.message = "사용자가 중지했습니다"
                batch.log("자동 제작 중지")
                break
            n = len(batch.episodes)
            batch.message = "%d/%d편 제작 중 — %s" % (i + 1, n, ep["topic"])
            batch.log("%d/%d편 시작: %s" % (i + 1, n, ep["topic"]))
            folder_reuse = ""
            job = None
            # v2.3.18 — 응답 시간 초과·연결 끊김로 멈추면 그 편을 바로 한 번 다시 만든다.
            #   같은 폴더에 남긴 설계도·묶음(대본_진행.json)을 이어 받으므로 처음부터가 아니다.
            for try_no in range(2):
                job = Job(ep["topic"], batch.minutes, folder=(folder_reuse or None))
                job.base = dict(batch.base or {})
                job.base["keywords"] = ep.get("keys") or []
                if (batch.base or {}).get("yt"):
                    job.base["ytPart"] = int(ep.get("ytPart") or 0)
                job.base["axis"] = ep.get("axis") or ""
                job.base["channelId"] = _ch_id
                if ep.get("structure"):
                    job.base["structure"] = ep.get("structure")
                    batch.log("%d/%d편 전개 구조: %s" % (i + 1, n, ep.get("structure")))
                if ep.get("format"):
                    job.base["format"] = ep.get("format")
                    job.base["seedKey"] = ep.get("seedKey") or ""
                    job.base["howItWorks"] = ep.get("howItWorks") or {}
                job.base["deferShare"] = True      # 업로드 주소까지 보고 나서 검수 배달
                JOBS[job.id] = job
                ep["jobId"] = job.id
                ep["status"] = "running"
                batch.current = job
                with LOCK:
                    RUNNING["id"] = batch.id
                run_pipeline(job)
                if job.status != "error" or batch.stop_ev.is_set():
                    break
                if try_no == 0 and script_mod.is_transient_error(job.error):
                    folder_reuse = job.folder or ""
                    batch.log("%d편이 응답 시간 초과·연결 문제로 멈췄습니다 — 만든 설계도·대본을 "
                              "이어 받아 한 번 더 만듭니다" % (i + 1))
                    ep["retried"] = 1
                    time.sleep(5)
                    continue
                break
            ep["title"] = job.result.get("title") or job.input
            ep["folder"] = job.folder or ""
            ep["duration"] = int(job.result.get("duration") or 0)
            if job.status == "cancelled" or batch.stop_ev.is_set():
                ep["status"] = "cancelled"
                batch.status = "cancelled"
                batch.message = "사용자가 중지했습니다"
                batch.log("자동 제작 중지")
                break
            if job.status != "done":
                ep["status"] = "error"
                ep["error"] = job.error or job.message or "알 수 없는 오류"
                batch.log("%d편 실패: %s" % (i + 1, ep["error"][:200]))
                # v2.3.54 — 배치 실패 원인·제작로그 마지막 15줄을 상태 보고에 남긴다
                _hb_failure(ep["error"], job.logs,
                            task={"id": job.id, "title": ep.get("title") or ep.get("topic") or ""})
                # 실패한 주제는 기억해 두었다가 다음 주제 추천에서 뺀다
                try:
                    topics_mod.remember_topics([ep["topic"], ep.get("title") or ""], "failed")
                except Exception:
                    pass
                continue
            up = {}
            if ep.get("format") == how_mod.FORMAT:
                # v2.3.37 — 독립 원리·공학 쇼츠는 영상 하나만 · upload:false 기본값(내 PC에만 저장)
                up = {"status": "skipped", "reason": "원리·공학 독립 쇼츠 — upload:false 기본값 (내 PC에만 저장)"}
                batch.log("원리·공학 독립 쇼츠 — upload:false 기본값이라 업로드하지 않고 내 PC에만 저장합니다")
            elif str(job.result.get("uploadBlocked") or ""):
                # v2.3.60 — 자체 AI 눈 검수 주제 오매칭 / v2.3.73 — 자동 문지기 품질 게이트:
                #   저절로 승인하지 않고 업로드를 건너뛴다(검수 미리보기는 그대로 배달).
                _blk_msg = str(job.result.get("uploadBlocked") or "")
                _qgate_blk = _blk_msg.startswith("[자동 문지기]")
                up = {"status": "skipped", "code": "self_qa_blocked",
                      "reason": ("품질 게이트 차단 — " if _qgate_blk else "자체 검수 차단 — ") + _blk_msg}
                _blocked_notes.append(_blk_msg)
                batch.log(("⚠ 자동 문지기 차단 — 유튜브 업로드를 건너뛰고 검수 미리보기를 배달합니다 — "
                           if _qgate_blk else
                           "⚠ 자체 검수 주제 오매칭으로 자동 업로드를 건너뜁니다 — ") + _blk_msg)
            elif action == "local":
                up = {"status": "skipped", "reason": "내 PC에만 저장"}
            elif not yt_ready:
                up = {"status": "skipped", "reason": "유튜브 미연결"}
            else:
                _s_now = util.load_settings()
                _dg = channels_mod.daily_guard(channels_mod.resolve(_s_now, _ch_id))
                if not _dg.get("allowed"):
                    up = {"status": "skipped",
                          "reason": "하루 업로드 한도 가드 (%d/%d) — 내 PC에만 저장" % (_dg.get("count"), _dg.get("max"))}
                    batch.log("채널 하루 한도 가드에 걸려 업로드를 건너뜁니다 (%d/%d)" % (_dg.get("count"), _dg.get("max")))
                else:
                  ep["status"] = "uploading"
                  batch.message = "%d/%d편 유튜브 업로드 중…" % (i + 1, n)
                  batch.log("유튜브 업로드 중: %s" % ep["title"])
                  try:
                    _ss = batch.plan.get("shortsSlots") or []
                    _up_kw = {}
                    if _ss and i < len(_ss):
                        _up_kw["shorts_publish_at"] = _ss[i]
                    up = _call_upload_episode(
                        job.result, action, slots[i] if i < len(slots) else None,
                        log=batch.log, mode=mode,
                        token=_yt_token(mode, _ch_arg or None) if yt_ready else None,
                        comment=bool((batch.base or {}).get("autoComment", True)),
                        settings=_s_now, **_up_kw)
                    if up.get("status") == "done":
                        # v2.3.57 — ⑪ 재생목록 자동 분류 + ② AI 자동 댓글 답글(0원)
                        try:
                            _after_upload_hooks(
                                up, title=ep.get("title") or up.get("title") or "", mode=mode,
                                channel=_ch_arg or None, settings=_s_now, log=batch.log,
                                preset=str((batch.base or {}).get("preset") or ""),
                                axis=str(ep.get("axis") or ""))
                        except Exception as _hx:
                            batch.log("업로드 후 자동 처리(재생목록·댓글 답글)를 건너뜁니다: %s" % str(_hx)[:100])
                    if up.get("status") == "done":
                        try:
                            channels_mod.add_upload_history(_s_now, _ch_id, {
                                "title": ep.get("title") or "", "videoId": up.get("videoId") or "",
                                "shortsId": (up.get("shorts") or {}).get("videoId") or "",
                                "action": action, "publishAt": up.get("publishAt") or ""})
                        except Exception:
                            pass
                  except Exception as ex:
                    up = {"status": "error", "error": str(ex)[:300]}
                    batch.log("업로드 실패: %s" % str(ex)[:200])
            ep["upload"] = up
            ep["status"] = "done"
            # v2.3.2 — 유튜브 주소까지 담아 로이에게 검수 배달 (별도 스레드)
            try:
                job.result["upload"] = up
                _share_later(job, upload=up, log=batch.log)
            except Exception:
                pass
            _hist_entry = {
                "title": ep["title"], "input": ep["topic"], "folder": ep["folder"],
                "videoId": up.get("videoId", ""),
                "shortsId": (up.get("shorts") or {}).get("videoId", ""),
                "action": action, "privacy": up.get("privacy", ""),
                "publishAt": up.get("publishAt", ""), "duration": ep["duration"],
                "batch": batch.id, "channelId": _ch_id, "axis": ep.get("axis") or ""}
            try:
                auto_mod.add_history(_hist_entry, channel=(_ch_arg or None))
            except Exception:
                auto_mod.add_history(_hist_entry)
            batch.log("%d편 완료: %s" % (i + 1, ep["title"]))
        if batch.status == "running":
            ok = sum(1 for e in batch.episodes if e["status"] == "done" and not e.get("error"))
            err = sum(1 for e in batch.episodes if e["status"] == "error")
            if ok == len(batch.episodes):
                batch.status = "done"
                batch.message = "자동 제작 완료 — %d편" % ok
                # v2.3.54 — 이번 배치가 전부 성공했으면 지난 실패 기록을 비운다
                try:
                    heartbeat_mod.clear_failure()
                except Exception:
                    pass
            elif ok:
                batch.status = "partial"
                batch.message = "%d편 성공 · %d편 실패" % (ok, err)
            else:
                batch.status = "error"
                batch.message = "제작에 실패했습니다"
            if _blocked_notes:
                batch.message += " · 업로드 차단 %d편" % len(_blocked_notes)
                # clear_failure 뒤에도 상태 파일 lastError 에 차단 사유가 남게
                try:
                    _hb_failure(" · ".join(_blocked_notes)[:300],
                                task={"id": batch.id, "title": batch.message})
                except Exception:
                    pass
            batch.log(batch.message)
    except Exception as ex:
        batch.status = "error"
        batch.error = str(ex)
        batch.message = str(ex)[:300]
        batch.log("오류: " + str(ex)[:400])
        traceback.print_exc()
        # v2.3.54 — 배치가 통째로 멈춘 원인과 로그 마지막 15줄을 상태 보고에 남긴다
        _hb_failure(batch.error, batch.logs, task={"id": batch.id, "title": batch.message})
    finally:
        with LOCK:
            if RUNNING.get("id") == batch.id:
                RUNNING["id"] = None
        _hb_event("batch-end")      # v2.3.13


def _engine_ok(settings, mode=""):
    """그림 엔진을 지금 바로 쓸 수 있는가 — 스틱맨·수면 낭독·랭킹 차트는 AI 그림을 쓰지 않으므로 항상 참."""
    if story_mod.is_zero_cost(mode or settings.get("mode")):
        return True
    eng = settings.get("imageEngine", "free")
    if eng in ("free", "photo"):        # v2.3.7 — 옛 사진은 커먼즈 공개 자료 + 무료 컬러화
        return True
    if eng == "hf":
        return bool(settings.get("hfToken"))
    return bool(settings.get("paidGeminiKey"))


def _engine_error(settings, mode=""):
    if story_mod.is_zero_cost(mode or settings.get("mode")):
        return ""
    eng = settings.get("imageEngine", "free")
    if eng == "hf":
        return ("무료 고화질(Hugging Face) 그림을 쓰려면 설정 ④에 Hugging Face 토큰(hf_...)이 필요합니다. "
                "(또는 그림 엔진을 '무료'로 바꿔 주세요)")
    if eng not in ("free", "photo"):
        return ("유료 그림 엔진을 쓰려면 설정 ②에 유료 Gemini 키가 필요합니다. "
                "(또는 그림 엔진을 '무료'로 바꿔 주세요)")
    return ""


def _thumbnail_badge_value(value):
    """v2.3.79 — 썸네일 배지 on/off 정규화.

    문자열 "off"·false·none·no·0·빼기·숨김·없음·미표시는 "off", 그 밖(True·"on"·
    그 밖 값)은 "on", 아예 없으면 "" — 저장 설정이 없을 때는 기본 동작(채널명 뱃지 on)이다.
    """
    if value is None:
        return ""
    if isinstance(value, bool):
        return "on" if value else "off"
    t = str(value).strip().lower()
    if not t:
        return ""
    if t in ("off", "none", "no", "false", "0", "빼기", "숨김", "없음", "미표시"):
        return "off"
    return "on"


def _resolve_thumb_badge(job_base, settings, channel, senior_story):
    """v2.3.79 — senior 썸네일 배지 결정.

    명령(job_base)의 thumbnailBadge → 없으면 저장 설정 순으로 보고, off·false·none 이면
    채널 지정(channelId=senior_radio 등)이 있어도 배지 0을 돌려준다.
    on·미지정이면 기존 동작(채널명, 없으면 인생사연 라디오).
    """
    raw = (job_base or {}).get("thumbnailBadge")
    if raw is None or str(raw).strip() == "":
        raw = (settings or {}).get("thumbnailBadge")
    if not senior_story:
        return ""
    if _thumbnail_badge_value(raw) == "off":
        return ""
    name = str((channel or {}).get("name") or "").strip()
    return name or story_mod.SENIOR_CHANNEL_NAME


def _veo_override(settings, req=None):
    """v2.3.12 — 이번 실행의 오프닝 설정 (veoOpening · 컷 수).

    원격 명령이나 화면이 값을 보내면 **그 값이 이 설정보다 우선**하고(체크한 대로 돌아간다),
    보내지 않으면(생략) PC의 저장된 설정을 그대로 쓴다.
    """
    s = settings or {}
    b = req or {}
    veo = bool(b.get("veoOpening")) if b.get("veoOpening") is not None else bool(s.get("veoOpening"))
    clips = (cost_mod.video_clips(b.get("openingClips")) if b.get("openingClips") is not None
             else cost_mod.video_clips(s.get("openingClips")))
    return veo, clips


def _clear_free_if_paid(settings, body):
    """v2.3.14 — 화면에서 유료 그림·오프닝을 직접 켜면 '0원 고정'을 푼다.

    (프리셋의 freeOnly 가 사용자가 눈으로 고른 유료 설정을 계속 덮어쓰지 않게)
    """
    s = settings
    b = body or {}
    if ("imageEngine" in b and b["imageEngine"] not in ("free", "photo")) \
            or b.get("veoOpening") is True:
        s["freeOnly"] = False
    return s


def _voice_override(settings, req=None):
    """v2.3.14 — 이번 실행의 성우 엔진 (gemini · free · elevenlabs · auto).

    원격/화면이 값을 보내면 그 값이 이 설정보다 우선하고, 생략하면 PC 설정을 그대로 쓴다.
      gemini     → Gemini 다큐 성우 고정
      free       → edge-tts 고정(0원)
      elevenlabs → ElevenLabs 고정
      auto       → 0원 자동(무료 Gemini 키가 있으면 Gemini)
    """
    s = settings or {}
    b = req or {}
    choice = str(b.get("voiceEngine") or "").strip().lower()
    if choice in ("gemini", "free", "elevenlabs", "typecast"):
        return choice
    if choice in ("auto", "edge"):
        return choice
    return str(s.get("voiceEngine") or "free")


def _apply_voice_choice(settings, choice, voice_name=""):
    """선택을 설정에 반영한다 — 'free'는 edge-tts 고정, 'auto'는 0원 자동."""
    s = settings
    choice = str(choice or "").strip().lower()
    if choice == "gemini":
        s["voiceEngine"] = "gemini"
    elif choice == "elevenlabs":
        s["voiceEngine"] = "elevenlabs"
    elif choice == "typecast":
        s["voiceEngine"] = "typecast"
    elif choice in ("auto", "free"):
        s["voiceEngine"] = "free"
        s["voiceAuto"] = True
    elif choice == "edge":
        s["voiceEngine"] = "free"
        s["voiceAuto"] = False
    if str(voice_name or "").strip():
        s["geminiVoice"] = str(voice_name).strip()[:40]
    return s


def _apply_typecast_voice(settings, req=None):
    """v2.3.52 — 원격·화면 요청의 Typecast 보이스/모델/tempo/emotion 을 설정에 반영.

    1편(lfRfBEGmkd8) 값: Yongsik tc_5feb2085cca1a479e73bac37 · ssfm-v30 · tempo 0.9 · smart.
    """
    s = settings if isinstance(settings, dict) else {}
    b = req if isinstance(req, dict) else {}
    if "typecastVoiceId" in b:
        v = str(b.get("typecastVoiceId") or "").strip()
        s["typecastVoiceId"] = v if (not v or typecast_mod.VOICE_ID_RE.match(v)) else ""
    if "typecastModel" in b:
        v = str(b.get("typecastModel") or "").strip()
        s["typecastModel"] = v if v in typecast_mod.MODELS else ""
    if "typecastTempo" in b and b.get("typecastTempo") is not None:
        try:
            s["typecastTempo"] = max(typecast_mod.TEMPO_MIN, min(typecast_mod.TEMPO_MAX,
                                                                round(float(b.get("typecastTempo")), 2)))
        except Exception:
            pass
    if "typecastEmotion" in b:
        e = str(b.get("typecastEmotion") or "").strip()[:24]
        s["typecastEmotion"] = e or typecast_mod.DEFAULT_EMOTION
    return s


def _apply_paid_explain(settings, req=None, mode="", preset=""):
    """v2.3.54 — 핵심 원리 유료 AI 설명 그림(Nano Banana 3) 옵션 — health 모드(알고보면 TV · 머니체크 TV).

    explainImageEngine="nano3" · paidExplainCount(기본 28 · 1~30 · 최대 30장 하드 캡).
    · 원격 명령/설정에 명시됐을 때만 켜진다 — 미지정이면 꺼짐(0장 · 무료 유지 · 과금 없음).
    · 알고보면 TV(curiosity) 25~30컷 · 머니체크 TV 15~20컷 처럼 채널별 장수를 그대로 받는다.
    · health 가 아닌 모드는 옵션을 받지 않는다.
    """
    s = settings if isinstance(settings, dict) else {}
    b = req if isinstance(req, dict) else {}
    if not story_mod.is_health(mode):
        return ""
    eng = ""
    if b.get("explainImageEngine") is not None:
        eng = curiosity_mod.paid_explain_engine(
            {curiosity_mod.PAID_EXPLAIN_SETTING: b.get("explainImageEngine")})
        s[curiosity_mod.PAID_EXPLAIN_SETTING] = eng
    else:
        eng = curiosity_mod.paid_explain_engine(s)
    if eng:
        if b.get("paidExplainCount") is not None:
            try:
                n = int(float(str(b.get("paidExplainCount")).strip()))
            except Exception:
                n = curiosity_mod.PAID_EXPLAIN_TARGET
            n = max(1, min(curiosity_mod.PAID_EXPLAIN_MAX, n))
        else:
            n = curiosity_mod.paid_explain_count(s) or curiosity_mod.PAID_EXPLAIN_TARGET
        s[curiosity_mod.PAID_EXPLAIN_COUNT_SETTING] = n
        # v2.3.57 — ⑥ 유료 그림 편당 예산 상한(기본 2,000원) · 요청에 있으면 반영
        if b.get("paidExplainBudgetWon") is not None:
            try:
                _bw = max(0, int(float(str(b.get("paidExplainBudgetWon")).strip())))
                s[curiosity_mod.PAID_EXPLAIN_BUDGET_SETTING] = _bw
            except Exception:
                pass
    else:
        s[curiosity_mod.PAID_EXPLAIN_COUNT_SETTING] = 0
    return eng


def _apply_curiosity_opts(settings, req=None, mode="", preset=""):
    """v2.3.65 — 일상·도시 원리 2~3분 고밀도(curiosityDense) · 무료 Wan 2.2 움직임(hfMotion) 설정 반영."""
    s = settings if isinstance(settings, dict) else {}
    b = req if isinstance(req, dict) else {}
    if story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset):
        if b.get("curiosityDense") is not None:
            s["curiosityDense"] = bool(b.get("curiosityDense"))
    if b.get("hfMotion") is not None:
        s["hfMotion"] = bool(b.get("hfMotion"))
    return s


def _apply_no_stock(settings, req=None, mode="", preset="", channel=None):
    """v2.3.58 — 무료 스톡 0% 모드 (noStockFallback) — health 모드 전용.

    true 명 Pixabay 실사 사진·동영상 스톡을 한 장도 쓰지 않고 AI 설명 그림 + 핵심 문구 카드만으로
    장면을 구성한다(자동 문지기의 이전 편 실사 스톡 재사용 차단도 자연 통과).
    · 명시(false 포함)되면 설정에 그대로 반영, 미지정이면 저장된 설정을 따른다.
    v2.3.90 — 머니체크 TV(생활경제·도표)는 항상 실사 우선 — 무료 스톡 0% 를 해제한다.
      (2027-01-02 머니체크 2편: 글자 카드 9/12칸 지적 → 실사 60% · 도표 30% · 글자 카드 10%)
    """
    s = settings if isinstance(settings, dict) else {}
    b = req if isinstance(req, dict) else {}
    if not story_mod.is_health(mode):
        return False
    cur = bool(s.get(NO_STOCK_SETTING))
    if b.get("noStockFallback") is not None:
        cur = bool(b.get("noStockFallback"))
    try:
        _ch = channel if isinstance(channel, dict) else {}
        _fmt_ns = formats_mod.channel_format(_ch.get("id"), _ch.get("name"), _ch.get("handle"),
                                            _ch.get("youtube_channel_id"))
        if not _fmt_ns:
            _fmt_ns = formats_mod.detect(mode, preset, "", "", "", "")
        if formats_mod.is_moneycheck(_fmt_ns):
            cur = False
    except Exception:
        pass
    s[NO_STOCK_SETTING] = bool(cur)
    return bool(cur)


def _free_override(settings, req=None):
    """v2.3.14 — 0원 고정(원격 freeOnly · paidImage=false · 화면 프리셋).

    유료 그림·유료 오프닝 영상을 켜 둔 채로 무료로 돌리면 카드값이 나간다.
    freeOnly 면 ① 유료 그림 엔진을 무료로 내리고 ② 오프닝 영상을 끈다.

    v2.3.20 — 예전 0원 실행이 남긴 `freeOnly: true` 가 설정에 그대로 남아,
      다음 명령에 `freeOnly: false` (유료) 를 보내도 유료 키가 계속 막히던 문제를 고친다.
      이번 명령이 0원 고정이 아니라고 분명히 말하면 설정의 freeOnly 도 꾸는다.
    """
    s = settings or {}
    b = req or {}
    explicit = b.get("freeOnly")
    free_only = bool(explicit) if explicit is not None else bool(s.get("freeOnly"))
    paid_ok = b.get("paidImage")
    if paid_ok is None:
        paid_ok = not free_only
    if free_only or paid_ok is False:
        if str(s.get("imageEngine") or "free") not in ("free", "photo"):
            s["imageEngine"] = "free"
        s["veoOpening"] = False
    if free_only:
        s["freeOnly"] = True
    elif explicit is False or paid_ok is True:
        s["freeOnly"] = False
    return free_only, bool(paid_ok)


def _image_engine_override(settings, req=None):
    """v2.3.20 — 원격 명령에서 그림 엔진을 직접 고른다 (nano3 · flash · free · hf · photo).

    hm-01 처럼 paidImage:true 만 보내고 imageEngine 을 생략하면 PC 에 남아 있던
    무료 그림(free)으로 돌아, '유료 Gemini 키로 제작' 선택이 반영되지 않는다.
    """
    s = settings or {}
    b = req or {}
    eng = str(b.get("imageEngine") or "").strip().lower()
    if eng and eng in cost_mod.IMAGE_MODELS:
        s["imageEngine"] = eng
        if eng not in ("free", "photo"):
            s["freeOnly"] = False
        return eng
    return ""


def start_auto_batch(b):
    """자동 제작 큐에 넣기 — 화면 버튼과 원격 명령이 **같은 큐**를 쓴다.

    반환: (HTTP 코드, 응답 dict). 원격 명령은 이 함수를 그대로 불러
    수동 제작과 동시에 돌지 않게(409) 막고, 동시에 하나만 돌린다.
    """
    b = b or {}
    with LOCK:
        if RUNNING.get("id"):
            return 409, {"error": "이미 작업이 진행 중입니다. 끝나거나 중지된 뒤 다시 눌러 주세요."}
    try:
        count = auto_mod.clamp_count(b.get("count"))
    except Exception:
        count = 1
    action = auto_mod.clamp_action(b.get("action"))
    s = util.load_settings()
    # v2.3.0 — 모드별 전용 채널·화풍: 모드를 따라 전부 분기한다
    mode = story_mod.normalize_mode(b.get("mode") or b.get("style") or s.get("mode"))
    # v2.3.41 — 다채널: channel_id(또는 channelId)로 프로필 선택 · 미지정이면 활성 채널
    _ch_ref = str(b.get("channelId") or b.get("channel_id") or b.get("channel") or "").strip()
    _ch = channels_mod.resolve(s, _ch_ref)
    if not _ch:
        _ch = channels_mod.resolve(s, "")
    # v2.3.50 — 프리셋: 명령에 없으면 채널 기본 프리셋 → 저장값. (다른 채널의 저장 프리셋이 넘어오지 않게)
    _preset_arg = b.get("preset") or b.get("storyPreset") or ""
    if not str(_preset_arg).strip():
        _preset_arg = str((_ch or {}).get("defaultPreset") or "") or s.get("storyPreset")
    preset = story_mod.normalize_preset(_preset_arg, mode)
    # v2.3.57 — ① 채널별 포맷 자동 고정 (자동 배치): 알고보면 TV=curiosity · 머니체크 TV=moneycheck
    try:
        _lock_b = formats_mod.lock_for_channel(_ch, mode)
        if _lock_b.get("locked"):
            preset = story_mod.normalize_preset(_lock_b.get("preset"), mode)
    except Exception:
        pass
    _curio_b = bool(story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset))
    _ch_id = str(_ch.get("id") or "") if _ch else channels_mod.active_id(s)
    _ch_arg = "" if _ch_id in ("", channels_mod.ALGOBOMYEON["id"]) else _ch_id
    # v2.3.23 — 분량: 수면 낭독은 기본 30분(60분까지), 나머지는 5·15·30분
    # v2.3.60 — 일상·도시 원리(curiosity)는 요청과 무관하게 5~6분(300~360초 · 24~28장면) 프로필
    _req_min = b.get("minutes")
    minutes = _norm_minutes(_req_min, mode, preset)
    # v2.3.12 — 원격 명령·화면에서 오프닝 움직이는 영상·컷 수를 바로 제어 (생략 시 저장된 설정)
    veo_on, veo_clips = _veo_override(s, b)
    # v2.3.79 — 썸네일 배지 on/off: 명령 값 → 없으면 저장 설정 (v2.3.78에서 명령 값이 버려지던 결함 수리)
    _tb_choice = _thumbnail_badge_value(b.get("thumbnailBadge"))
    if not _tb_choice:
        _tb_choice = _thumbnail_badge_value(s.get("thumbnailBadge"))
    # v2.3.14 — 0원 고정·성우 엔진도 이번 실행에 바로 반영
    free_only, paid_ok = _free_override(s, b)
    # v2.3.20 — 원격 명령에서 그림 엔진을 고를 수 있다 (유료 nano3/flash 면 0원 고정도 풀림)
    chosen_engine = _image_engine_override(s, b)
    if chosen_engine and chosen_engine not in ("free", "photo"):
        free_only = False
    # v2.3.23 — 스틱맨·수면 낭독·랭킹 차트는 0원 모드 — 유료 그림·오프닝을 쓰지 않는다
    if story_mod.is_zero_cost(mode):
        s["imageEngine"] = "free"
        s["freeOnly"] = True
        free_only = True
        veo_on, veo_clips = False, veo_clips
    # v2.3.29 — 건강창고는 imageEngine 을 local_graphic(코드 도표 + 합법 무료 실사)으로 고정 — AI 그림 서버 0회
    if story_mod.is_health(mode):
        s["imageEngine"] = "local_graphic"
        s["freeOnly"] = True
        free_only = True
        veo_on, veo_clips = False, veo_clips
    # v2.3.28 — 인포그래픽 다큐는 비싼 AI 동영상(0초). 오버레이는 0원 코드 합성.
    if story_mod.is_infographic(mode):
        veo_on, veo_clips = False, veo_clips
        if b.get("lowCost") is not None:
            s["infoLowCost"] = bool(b.get("lowCost"))
    if free_only or b.get("paidImage") is False:
        veo_on, veo_clips = False, veo_clips
    # v2.3.28 — 일반 다큐 모드는 정속(+0% / +0Hz) · 짧은 쉼(≤0.2s)을 기본으로 내려 보낸다.
    #   PC에 수면 프로파일(sleep_narration)이나 감속값(-10% · -8Hz)이 남아 있어도 덮지 않는다.
    if mode != "sleep":
        if str(s.get("voiceProfile") or "") == "sleep_narration":
            s["voiceProfile"] = speech_mod.DEFAULT_VOICE_PROFILE
        s["rate"] = str(b.get("rate") or speech_mod.NORMAL_RATE)
        if s["rate"] not in ("+0%", "0%"):
            s["rate"] = speech_mod.NORMAL_RATE
        s["pitch"] = str(b.get("pitch") or speech_mod.NORMAL_PITCH)
        if s["pitch"] not in ("+0Hz", "0Hz"):
            s["pitch"] = speech_mod.NORMAL_PITCH
        try:
            s["sentencePause"] = min(speech_mod.NORMAL_PAUSE_MAX,
                                     float(s.get("sentencePause", speech_mod.NORMAL_PAUSE)))
        except Exception:
            s["sentencePause"] = speech_mod.NORMAL_PAUSE
    _apply_typecast_voice(s, b)
    if story_mod.is_senior(mode, preset):
        # v2.3.88 — 🎙 인생사연 라디오 성우 절대 고정: Typecast · ssfm-v30 · Yongsik · tempo 0.9 · smart
        #   한 문단이라도 실패하면 다른 성우로 갈아타지 않고 안전 중단(성우 일관성 검사 통과 필수)
        s["voiceEngine"] = "typecast"
        s["typecastVoiceId"] = typecast_mod.DEFAULT_VOICE_ID
        s["typecastModel"] = typecast_mod.DEFAULT_MODEL
        s["typecastTempo"] = typecast_mod.DEFAULT_TEMPO
        s["typecastEmotion"] = typecast_mod.DEFAULT_EMOTION
        s["sentencePause"] = speech_mod.SENIOR_RADIO_PAUSE
        if not str(b.get("layout") or "").strip():
            s["layout"] = "audiobook"
    # v2.3.54 — 핵심 원리 유료 AI 설명 그림(Nano Banana 3 · health+curiosity 전용 · 최대 30장)
    _paid_explain = _apply_paid_explain(s, b, mode, preset)
    # v2.3.58 — 무료 스톡 0% 모드 (Pixabay 실사 스톡 차단 · AI 설명 그림 + 핵심 문구 카드)
    _no_stock = _apply_no_stock(s, b, mode, preset=preset, channel=_ch)
    _apply_curiosity_opts(s, b, mode, preset)
    if b.get("voiceEngine") is not None or str(b.get("geminiVoice") or "").strip():
        _apply_voice_choice(s, _voice_override(s, b), b.get("geminiVoice"))
    if b.get("imageLook"):                      # v2.3.16 — 화풍(cinematic | editorial)
        s["imageLook"] = "editorial" if str(b.get("imageLook")).strip().lower() in (
            "editorial", "illustration", "illust", "paint") else "cinematic"
    if b.get("veoOpening") is not None or b.get("openingClips") is not None:
        s["veoOpening"], s["openingClips"] = veo_on, veo_clips
    # 2026-12-13 — 유튜브 미연결이면 예약·일부공개를 받아 주지 않고 실제 '내 PC 저장'으로 내린다.
    # 화면 안내문("지금 누르면 업로드만 건너뛰고 내 PC에 저장합니다")과 실제 동작을 맞춘다.
    yt_warn = ""
    if action != "local" and not _yt_connected(mode, _ch_id or None):
        yt_st = yt_mod.status(mode)
        _ch_log_b = _channel_log_label(mode, _ch_id, settings=s, channel=_ch)
        if yt_st.get("needsReconnect"):
            yt_warn = ("%s 유튜브 연결이 만료되어(또는 댓글 권한이 없어) 재연결이 필요합니다 — "
                       "업로드를 건너뛰고 내 PC에만 저장합니다. 설정 ④에서 다시 연결해 주세요. (%s)"
                       % (_ch_log_b, yt_st.get("reason") or ""))
        else:
            yt_warn = ("%s 전용 유튜브 채널이 연결되어 있지 않아 업로드를 건너뛰고 내 PC에만 저장합니다."
                       % _ch_log_b)
        action = "local"
    interval = auto_mod.clamp_interval(b.get("intervalDays"))
    hour = auto_mod.clamp_hour(b.get("hour"))
    if not s.get("geminiKeys"):
        return 400, {"error": "무료 Gemini API 키를 먼저 넣어 주세요. (⚙ 설정 ①)"}
    if not _engine_ok(s, mode):
        return 400, {"error": _engine_error(s, mode)}
    # v2.3.53 — Typecast 를 골랐는데 API 키가 없으면 Gemini(Charon)로 몰래 내리지 않고 시작 전에 멈춘다
    if str(s.get("voiceEngine") or "").strip().lower() == "typecast" and not typecast_mod.available(s):
        return 400, {"error": speech_mod.typecast_key_missing_message(s)}
    # v2.3.55 — 키에 한글·‘…’ 등 비ASCII 글자가 섞이면(HTTP 헤더에서 ordinal not in range(256)) 시작 전에 멈춘다
    if str(s.get("voiceEngine") or "").strip().lower() == "typecast" and typecast_mod.available(s):
        _kp = typecast_mod.key_problem(s)
        if _kp:
            return 400, {"error": _kp}
    # v2.3.54 — 유료 AI 설명 그림(Nano Banana 3)을 고르면 유료 Gemini 키가 있어야 한다
    if _paid_explain and not str(s.get("paidGeminiKey") or "").strip():
        return 400, {"error": "핵심 원리 유료 AI 설명 그림(Nano Banana 3)을 쓰려면 유료 Gemini 키가 필요합니다. (⚙ 설정 ①)"}
    if veo_on and not story_mod.is_zero_cost(mode) and not s.get("paidGeminiKey"):
        return 400, {"error": "오프닝 영상을 쓰려면 유료 Gemini 키가 필요합니다."}
    try:
        sc = int(b.get("sceneSec") or s.get("sceneSec", 12))
    except Exception:
        sc = s.get("sceneSec", 12)
    if sc not in util.PACES:
        sc = 12
    given = str(b.get("input") or "").strip()[:200]
    # v2.3.20 — '세계사'·'한국사' 같은 한글 이름도 분야 키로 받아 준다 (전에는 버려졌다)
    category = topics_mod.normalize_category(b.get("category") or "")
    _hist = auto_mod.history_titles() if not _ch_arg else auto_mod.history_titles(channel=_ch_id)
    exclude = _hist + [str(x) for x in (b.get("exclude") or [])]
    if given:
        exclude.append(given)
    # v2.3.8 — 🎙️ 잘듣세 채널 요청("잘듣세" · source="jaldeutse")이면 아직 안 만든 영상을 골라 쓴다
    jdt_logs = []
    try:
        ch_req = ytstory_mod.channel_request(given, b.get("source") or "")
    except Exception:
        ch_req = {"channel": False, "keyword": ""}
    if ch_req.get("channel") and not ytstory_mod.video_id(given):
        # v2.3.20 — 분야(세계사·한국사)를 넘겨 역사 영상만 고르게 한다 (영화·SF·철학 제외)
        pick = ytstory_mod.request_url(given, b.get("source") or "",
                                       log=lambda m: jdt_logs.append(str(m)),
                                       category=category)
        if not pick.get("ok"):
            return 400, {"error": pick.get("error") or "잘듣세 영상을 고르지 못했습니다."}
        given = pick.get("url") or given
        exclude.append(given)
        jdt_logs.append("잘듣세에서 아직 안 만든 영상을 골랐습니다: %s" % (pick.get("title") or "")[:70])
    # v2.3.5 — 유튜브 역사 낭독 영상 주소면, 그 영상의 스토리 마디를 편수만큼 나눠 시리즈로 만든다
    yt_topics, yt_info, yt_logs = None, {}, list(jdt_logs)
    if given and ytstory_mod.is_youtube_url(given) and not story_mod.has_presets(mode):
        yt_prep = ytstory_mod.prepare(given, count=count, log=lambda m: yt_logs.append(str(m)))
        if yt_prep.get("ok") and yt_prep.get("parts"):
            yt_topics = [{"title": ytstory_mod.part_topic(yt_prep, p), "hook": "",
                          "keys": src_mod.split_keywords(ytstory_mod.part_topic(yt_prep, p), 4),
                          "ytPart": int(p.get("index") or 0)} for p in yt_prep["parts"]]
            yt_info = {"url": yt_prep.get("url") or given, "videoId": yt_prep.get("videoId"),
                       "title": yt_prep.get("title") or "", "parts": len(yt_topics),
                       "source": yt_prep.get("source") or ""}
            yt_logs.append("유튜브 스토리 자료: 스토리 마디 %d개 중 %d편으로 나눕니다 (%s)"
                           % (len(yt_prep.get("units") or []), len(yt_topics),
                              "자막" if yt_prep.get("source") == "transcript" else "설명·목차만"))
        else:
            yt_logs.append("유튜브 자료를 읽지 못했습니다(%s) — 영상 제목으로 만듭니다"
                           % (yt_prep.get("error") or "알 수 없는 이유"))
            title = ytstory_mod.read_title(given) or ""
            if title:
                given = title
                exclude.append(title)
    need = 0 if yt_topics else count - (1 if given else 0)
    picked = []
    # v2.3.32 — 🏆 황금 3축 주제 자동 로테이션 (건강 모드 · 분야 미지정 · 비율 50/30/20)
    _ax = axes_mod.normalize(s)
    _axes_on = (need > 0 and story_mod.is_health(mode) and not category
                and bool(_ax.get("enabled", True)))
    # v2.3.38 — 회차별 생활상식 축 교대: 지금까지 배정된 home 슬롯 누적 수를 offset 으로 넘긴다
    _hiw_direct = (str(b.get("format") or "").strip() == how_mod.FORMAT
                   or isinstance(b.get("howItWorks"), dict))
    _how_off, _how_next, _home_slots, _how_picked = 0, 0, 0, 0
    _cursor0 = 0
    if _axes_on:
        _how_off = axes_mod.load_home_offset(channel=_ch_arg)
        # v2.3.41 — 로테이션 큐 강화: 영속 커서(편수) + usedTopics(채널별) + 채널 허용 축 + 1편이면 글로벌 사이클
        _cursor0 = axes_mod.load_axis_cursor(channel=_ch_arg)
        for _ut in axes_mod.used_titles(channel=_ch_arg):
            if _ut not in exclude:
                exclude.append(_ut)
        _allow = [a for a in (((_ch or {}).get("goldenAxes")) or []) if a in axes_mod.AXIS_BY_KEY]
        _ax_override = ""
        if len(_allow) == 1:
            _ax_override = _allow[0]
        elif need == 1:
            _ax_override = axes_mod.next_axis_for_cursor(_cursor0, s)
            if _allow and _ax_override not in _allow:
                _ax_override = _allow[_cursor0 % len(_allow)]
        elif _allow and len(_allow) < len(axes_mod.AXIS_KEYS):
            picked = []
            for _i in range(need):
                _dd = exclude + [p["title"] for p in picked]
                picked.extend(axes_mod.pick_topics(1, exclude=_dd, settings=s,
                                                   offset=_cursor0 + _i,
                                                   axis_override=_allow[_i % len(_allow)],
                                                   how_offset=_how_off, log=None))
        if not picked:
            picked = axes_mod.pick_topics(need, exclude=exclude, settings=s,
                                          offset=_cursor0,
                                          axis_override=_ax_override or None,
                                          how_offset=_how_off,
                                          log=lambda m: print("[황금3축] " + str(m), flush=True))
        for _t in picked:
            if not _t.get("keys"):
                _t["keys"] = src_mod.split_keywords(_t["title"], 4)
        _home_slots = sum(1 for _t in picked if _t.get("axis") == "home")
        _how_picked = sum(1 for _t in picked if _t.get("format") == how_mod.FORMAT)
        _how_next = _how_off
        if not _hiw_direct:
            if _home_slots:
                # 다음 회차는 이번에 배정한 생활상식 슬롯 수만큼 이어서 돌린다 (.auto_state.json)
                try:
                    _how_next = axes_mod.advance_home_offset(_home_slots, channel=_ch_arg)
                except Exception:
                    _how_next = _how_off + _home_slots
            try:
                axes_mod.advance_axis_cursor(len(picked), channel=_ch_arg)
                axes_mod.remember_used(picked, channel=_ch_arg)
            except Exception:
                pass
    if need > 0 and story_mod.has_presets(mode) and not _axes_on:
        # 스토리·스틱맨 모드는 역사 주제 목록이 아니라 프리셋 예시에서 고른다
        hints = story_mod.topic_hints(mode, preset) or ["요즘 사람들이 겪는 비교"]
        used = {t for t in exclude}
        picked = [{"title": h, "hook": ""} for h in hints if h not in used][:need]
        while len(picked) < need:
            picked.append({"title": hints[len(picked) % len(hints)], "hook": ""})
    elif need > 0 and not _axes_on:
        picked = auto_mod.pick_topics(
            need, exclude=exclude, keys=s.get("geminiKeys"),
            log=lambda m: print("[자동] " + str(m), flush=True), category=category)
    # v2.3.57 — ⑩ 주제 큐(주제뱅크 시드 · 주간 1~10등 벤치마킹)가 있으면 큐에서 먼저 뽑는다
    _queue_note = ""
    if need > 0 and story_mod.is_health(mode) and not category and not _hiw_direct and not yt_topics:
        try:
            _qch = _ch_id or channels_mod.active_id(s) or "algobomyeon"
            _q = topic_queue_mod.load_queue(_qch)
            if [it for it in (_q.get("items") or []) if not it.get("used")]:
                _qitems = topic_queue_mod.take_next(_qch, need, exclude=exclude)
                if _qitems:
                    picked = [{"title": it.get("title"), "hook": "",
                               "keys": src_mod.split_keywords(it.get("title"), 4),
                               "structure": it.get("structure") or "",
                               "source": it.get("source") or "queue"} for it in _qitems]
                    _queue_note = "주제 큐에서 %d개 뽑음 (%s)" % (
                        len(_qitems), ", ".join(str(x.get("structure") or "") for x in _qitems))
        except Exception:
            _queue_note = ""
    # v2.3.57 — ⑦ 주간 성적표(조회수·시청지속시간 상위) → 잘 터진 주제 자동 복제 가산점
    try:
        _sc_rows = topic_queue_mod.load_scorecard(_ch_id or channels_mod.active_id(s) or "algobomyeon")
        if _sc_rows and picked:
            picked, _sc_note = topic_queue_mod.boost_topics(picked, _sc_rows, limit=2)
            if _sc_note.get("boosted"):
                _queue_note = ((_queue_note + " · ") if _queue_note else "") + str(_sc_note.get("line") or "")
    except Exception:
        pass
    _given_item = {"title": given, "hook": ""} if given else None
    if _given_item is not None and story_mod.is_health(mode):
        # v2.3.73 — 일상·도시 원리(curiosity · 알고보면 TV)에 직접 준 주제는 옛 '황금 3축'
        #   (중장년 건강·몸 신호 50%)을 붙이지 않는다 — 실제 프리셋 이름으로 표시한다.
        if _curio_b:
            _given_item.update({"axis": "", "preset": "curiosity",
                                "presetLabel": curiosity_mod.LABEL})
        else:
            # v2.3.41 — 직접 준 주제도 축 자동 판별 + 헬마드 사실검증 표시(연금·생활비 축)
            try:
                _ga = helmand_mod.axis_of(given, default="health")
                _given_item = axes_mod._axis_item(_ga, given, "", axes_mod.normalize(s))
            except Exception:
                _given_item = {"title": given, "hook": "", "axis": helmand_mod.axis_of(given)}
    topics = yt_topics or (([_given_item] if _given_item else []) + picked)
    # v2.3.57 — ⑬ 고단가 RPM 키워드 우선 점수제 (머니체크 TV: 연금·건보료·절세·보험·대출 가점)
    try:
        _fmt_b = formats_mod.detect(mode, preset, "", _ch_id, str((_ch or {}).get("name") or ""), given)
        if _fmt_b == formats_mod.MONEYCHECK and _given_item is None and len(topics) > 1:
            topics = formats_mod.rpm_rank(topics)
            for _t in topics:
                if isinstance(_t, dict):
                    _t["rpmScore"] = formats_mod.rpm_score(str(_t.get("title") or ""))
            if _queue_note:
                _queue_note += " · "
            _queue_note += "고단가 RPM 키워드 순으로 우선 정렬"
    except Exception:
        pass
    if _given_item is not None and story_mod.is_health(mode) and not _hiw_direct:
        try:
            axes_mod.remember_used([_given_item], channel=_ch_arg)
            channels_mod.add_used_topics(util.load_settings(), _ch_id, [given])
        except Exception:
            pass
    _hiw_req = b.get("howItWorks") if isinstance(b.get("howItWorks"), dict) else None
    if str(b.get("format") or "").strip() == how_mod.FORMAT or _hiw_req:
        # v2.3.37 — how_it_works 페이로드를 직접 넘기면 그 주제 하나만 독립 세로 쇼츠로 만든다
        _sc = how_mod.resolve_script({
            "title": given,
            "seedKey": str(b.get("seedKey") or (_hiw_req or {}).get("seedKey") or ""),
            "stages": (_hiw_req or {}).get("stages"),
            "queries": (_hiw_req or {}).get("queries") or {}})
        _v = how_mod.validate(_sc)
        topics = [{"title": _sc.get("title") or given or how_mod.SEEDS[0]["title"],
                   "hook": _sc.get("hook") or "", "keys": [], "axis": "home",
                   "axisLabel": "생활상식", "ratio": 20,
                   "format": how_mod.FORMAT, "formatLabel": how_mod.FORMAT_LABEL,
                   "formatEmoji": how_mod.FORMAT_EMOJI, "stageOrder": list(how_mod.STAGES),
                   "seedKey": _sc.get("seedKey") or "",
                   "howItWorks": {"seedKey": _sc.get("seedKey") or "", "stages": _sc["stages"],
                                  "queries": _sc.get("queries") or {}, "chars": _v["chars"],
                                  "seconds": _v["seconds"], "ok": _v["ok"]}}]
        count = 1
    if not topics:
        return 400, {"error": "주제를 고르지 못했습니다. 잠시 뒤 다시 시도해 주세요."}
    # v2.3.32 — 건강창고 비축 페이스: 예약 발행이면 본편 2일 간격 · 쇼츠 1일 간격 기본 스케줄
    _pace_cfg = pace_mod.normalize(s)
    pace_on = (bool(b.get("paceSchedule")) if b.get("paceSchedule") is not None
               else bool(_pace_cfg.get("enabled", True)))
    if story_mod.is_health(mode) and action == "scheduled" and pace_on:
        plan = auto_mod.plan_batch(count, action, b.get("startDate"), interval, hour, 0,
                                   pace=True)
    else:
        plan = auto_mod.plan_batch(count, action, b.get("startDate"), interval, hour, 0)
    batch = BatchJob(topics, minutes,
                     {"shorts": bool(b.get("shorts", True)), "sceneSec": sc,
                      "category": category, "mode": mode, "preset": preset, "yt": yt_info,
                      "channelId": _ch_id, "layout": str(s.get("layout") or ""),
                      "subs": bool(b.get("subs", s.get("storySubs", True))),
                      "autoComment": bool(b.get("autoComment", s.get("autoComment", True))),
                      "thumbnailBadge": _tb_choice,
                      "veoOpening": veo_on, "openingClips": veo_clips}, plan)
    batch.log("자동 설계: %d편 · %s%s" % (
        count, plan["label"],
        (" · %s %s부터" % (plan["intervalLabel"], plan["slots"][0][:10]))
        if action in ("scheduled", "golden") and plan["slots"] else ""))
    if _queue_note:
        batch.log(_queue_note)
    _how_n = sum(1 for t in topics if t.get("format") == how_mod.FORMAT)
    if _how_n:
        batch.log("원리·공학 쇼츠 %d편: 본편 없이 독립 60~72초 세로 쇼츠(720×1280)로 렌더 · upload:false 기본값" % _how_n)
    if plan.get("pace"):
        batch.log("알고보면 비축 페이스: %s" % plan.get("paceLabel", ""))
        for i, sl_ in enumerate(plan.get("slots") or []):
            sh = (plan.get("shortsSlots") or [])[i] if i < len(plan.get("shortsSlots") or []) else ""
            batch.log("  %d편 본편 %s%s" % (i + 1, sl_[:16].replace("T", " "),
                                          (" · 쇼츠 " + sh[:16].replace("T", " ")) if sh else ""))
        batch.log("  자동 업로드 안전 기본값: upload:false (내 PC에만 저장이 기본 · 예약 발행을 고른 편만 업로드)")
    if story_mod.is_health(mode):
        if _curio_b:
            # v2.3.60 — 일상·도시 원리 5~6분 고정 (AI 설명 그림 28장 1:1 · 11분 반복 차단)
            # v2.3.65 — curiosityDense면 2~3분 고밀도(28장이 ~5.9초마다)
            _cs_b = pace_mod.curiosity_spec(s)
            batch.log("알고보면 TV(일상·도시 원리) 페이스: %s · %s~%s초 · 목표 %s자(%s~%s자) · 장면 %d개 · AI 설명 그림 28장 1:1"
                      % (_cs_b["profile"], _cs_b["minSec"], _cs_b["maxSec"],
                         format(_cs_b["chars"], ","), format(_cs_b["charsMin"], ","),
                         format(_cs_b["charsMax"], ","), _cs_b["scenes"]))
            if _req_min is not None and str(_req_min).strip() not in ("", "5"):
                batch.log("  요청 분량 %s분 → 5~6분 프로필로 맞춰 실행합니다 (같은 AI 그림 반복 차단)" % _req_min)
        elif pace_mod.is_midroll_minutes(minutes):
            _ms = pace_mod.midroll_spec()
            batch.log("알고보면 TV 대본 페이스: 본편 8~9분(중간광고 기본) %s~%s자 (목표 %s자 · 약 %d초 · 1편당 Typecast 약 %s자)"
                      % (format(_ms["charsMin"], ","), format(_ms["charsMax"], ","),
                         format(_ms["chars"], ","), int(_ms["targetSec"]), format(_ms["chars"], ",")))
            batch.log("  기존 5~6분 본편(%s~%s자)은 길이 선택지에서 그대로 고를 수 있습니다"
                      % (format(pace_mod.MAIN_CHARS_MIN, ","), format(pace_mod.MAIN_CHARS_MAX, ",")))
        else:
            batch.log("알고보면 TV 대본 페이스: 본편 5~6분 풀 대본 %s~%s자"
                      % (format(pace_mod.MAIN_CHARS_MIN, ","), format(pace_mod.MAIN_CHARS_MAX, ",")))
        batch.log("채널: " + channels_mod.channel_line(_ch) + (" · " + str(_ch.get("axesNote") or "")
                                                          if (_ch and _ch.get("axesNote")) else ""))
        if not _curio_b:
            # v2.3.73 — 일상·도시 원리 편에는 옛 '황금 3축(중장년 건강·몸 신호 50% …)' 라벨을 찍지 않는다
            batch.log("황금 3축 주제 로테이션: " + axes_mod.ratio_line(s))
            batch.log(axes_mod.how_line(s))
        if _curio_b:
            # v2.3.50 — 🏙️ 일상·도시 원리 프리셋 로그
            batch.log("일상·도시 원리: " + curiosity_mod.FORMULA_LINE)
            batch.log("  전용 실사 풀: 고해상도 동영상 클립 목표 %d%%(최대 %d%%) · 켄번즈 사진 · 컷 최대 %.1f초 · 금지어 필터(건강·운동·음식·영양제·캡슐·병원)"
                      % (int(round(curiosity_mod.VIDEO_TARGET_RATIO * 100)),
                         int(round(curiosity_mod.VIDEO_MAX_RATIO * 100)), curiosity_mod.MAX_SEG))
        if _paid_explain:
            _pn = curiosity_mod.paid_explain_count(s)
            batch.log("핵심 원리 유료 AI 설명 그림: Nano Banana 3 (gemini-nano-banana-3 · 유료 Gemini 키) %d컷 (하드 캡 30장) · 장당 $%.4f ≈ 71원 · 예상 약 %s원"
                      % (_pn, curiosity_mod.PAID_EXPLAIN_PER_USD,
                         format(curiosity_mod.paid_explain_won(_pn), ",")))
        if _no_stock:
            # v2.3.58 — 무료 스톡 0% 모드
            batch.log("무료 스톡 0% 모드: Pixabay 실사 사진·동영상 스톡 0컷 — AI 설명 그림 + 깔끔한 핵심 문구 카드 + 켄번즈로만 구성합니다")
        try:
            if not _curio_b:
                batch.log("황금 3축 " + axes_mod.rotation_line(s, channel=_ch_arg))
        except Exception:
            pass
        if _axes_on:
            batch.log("생활상식 축 회차 교대: 누적 offset %d → %d · 생활상식 %d편 중 원리·공학 %d편"
                      % (_how_off, _how_next, _home_slots, _how_picked))
    batch.log("제작 모드: " + _mode_log_line(mode, preset, channel=_ch, settings=s, channel_id=_ch_id))
    if b.get("veoOpening") is not None or b.get("openingClips") is not None:
        # v2.3.12 — 원격·화면에서 넘어온 오프닝 설정을 로그에 그대로 남긴다
        batch.log("오프닝 움직이는 영상: %s" % (
            "켜짐 · %d컷 (약 %s원)" % (veo_clips, format(cost_mod.video_won(veo_clips), ","))
            if (veo_on and not story_mod.is_zero_cost(mode)) else
            ("꺼짐 (0원 모드는 오프닝 없음)" if veo_on else "꺼짐")))
    if category:
        batch.log("분야: %s" % topics_mod.CATEGORY_LABEL.get(category, category))
    # v2.3.14 — 이번 실행의 성우·0원 상태를 로그에 남긴다
    try:
        eng = speech_mod.resolve_engine(s)
        _eng_txt = {"gemini": "Gemini 다큐 성우 (0원 무료 키 우선)", "elevenlabs": "ElevenLabs",
                    "free": "무료 edge-tts"}.get(eng, eng)
        if eng == "typecast":
            _eng_txt = ("Typecast (%s %s · %s · tempo %.2f · %s prompt)"
                        % (typecast_mod.voice_name(s), typecast_mod.voice_id(s),
                           typecast_mod.model(s), typecast_mod.tempo(s), typecast_mod.emotion(s)))
        batch.log("성우 엔진: %s%s" % (_eng_txt, " · 0원 고정" if s.get("freeOnly") else ""))
        if s.get("freeOnly"):
            if story_mod.is_sleep(mode):
                batch.log("0원 모드: 수면 낭독 — 고화질 배경 1~3장 순환 · 빗소리/벽난로 앰비언트 · 0원 성우")
            elif story_mod.is_chart(mode):
                batch.log("0원 모드: 랭킹 차트 — AI 그림 0% · 직접 그린 움직이는 막대그래프")
            elif story_mod.is_stickman(mode):
                batch.log("0원 모드: 스틱맨 — AI 그림 0% · 직접 그린 2분할 카드")
            elif _curio_b:
                if _paid_explain:
                    batch.log("일상·도시 원리 — 핵심 원리·단면·훅·장면 전환 %d컷을 유료 AI 설명 그림(Nano Banana 3 · gemini-nano-banana-3)으로 + 나머지 합법 무료 실사(동영상 클립+켄번즈 사진) · 워터마크 '%s'"
                              % (curiosity_mod.paid_explain_count(s), _channel_display_name(s, _ch)))
                else:
                    batch.log("0원 모드: 일상·도시 원리 — 핵심 원리 10~15컷 무료 AI 설명 그림(단면·작동) + 나머지 합법 무료 실사(동영상 클립+켄번즈 사진) · 워터마크 '%s'"
                              % _channel_display_name(s, _ch))
            elif story_mod.is_health(mode):
                if _paid_explain:
                    batch.log("건강·도시 원리 — 핵심 원리·단면·훅·장면 전환 %d컷을 유료 AI 설명 그림(Nano Banana 3 · gemini-nano-banana-3)으로 + 나머지 합법 무료 실사 사진 + 코드 도표 · 워터마크 '%s'"
                              % (curiosity_mod.paid_explain_count(s), _channel_display_name(s, _ch)))
                else:
                    batch.log("0원 모드: 건강창고 — 합법 무료 실사 사진 + 코드 도표(스틱맨·차트·체크리스트) · AI 그림 0% · 워터마크 '건강창고'")
            elif story_mod.is_essay(mode):
                batch.log("0원 모드: 교양·철학 만화 정리 — 로컬 일러스트 우선 + 무료 명화·판화·실사(밝은 웹툰 톤 ESSAY_GRADE) · AI 그림 0% · 챕터 카드·미니멀 자막")
            else:
                batch.log("0원 모드: 무료 고화질 그림(Z-Image → FLUX → Pollinations) · 무료 움직임 · 유료 그림·오프닝 끔")
    except Exception:
        pass
    for line in yt_logs:
        batch.log("  " + line)
    if yt_info.get("url"):
        batch.log("유튜브 스토리 자료: %s" % (yt_info.get("title") or yt_info["url"])[:80])
    for i, t in enumerate(topics, 1):
        _axl = ""
        if t.get("presetLabel"):
            # v2.3.73 — 일상·도시 원리 등 프리셋 주제는 옛 황금 3축 라벨 대신 프리셋 이름으로
            _axl = " [%s]" % t.get("presetLabel")
        elif t.get("axis"):
            _axl = " [%s %s %d%%]" % (t.get("axisEmoji") or "", t.get("axisLabel") or "",
                                        int(t.get("ratio") or 0))
        _fml = (" [%s %s]" % (t.get("formatEmoji") or "", t.get("formatLabel") or "")
                if t.get("format") == how_mod.FORMAT else "")
        batch.log("  %d편 주제: %s%s%s%s" % (i, t["title"], _axl, _fml,
                                            (" — " + t["hook"]) if t.get("hook") else ""))
        if (t.get("factCheck") or {}).get("required"):
            batch.log("    ⚠ 사실 검증 주의: 수치 출처·연도 기준 확인 · "
                      + str((t.get("factCheck") or {}).get("short") or "2026년 공개 기준 예시"))
    BATCHES[batch.id] = batch
    with LOCK:
        RUNNING["id"] = batch.id
    s["autoCount"], s["autoAction"] = count, action
    s["autoInterval"], s["autoHour"], s["sceneSec"] = interval, hour, sc
    s["autoCategory"] = category
    s["mode"], s["storyPreset"] = mode, preset
    s["veoOpening"], s["openingClips"] = veo_on, veo_clips
    util.save_settings(s)
    # 이번에 고른 주제는 기억해 둔다 — 다음 회차에 또 나오지 않게
    try:
        topics_mod.remember_topics([t.get("title") for t in topics], "started")
    except Exception:
        pass
    threading.Thread(target=run_batch, args=(batch,), daemon=True).start()
    _hb_event("batch-start")      # v2.3.13 — 로이가 '시작했다'를 바로 본다 (통신은 하트비트 스레드)
    return 200, {"ok": True, "id": batch.id, "topics": topics,
                 "slots": plan["slots"], "action": action, "warning": yt_warn}


def _stop_running_all():
    """v2.3.20 — 원격 stop/cancel 명령: 지금 돌고 있는 자동 배치·수동 작업을 모두 멈춘다.

    로컬 화면의 [중지](/api/auto/stop) 와 같은 동작을 원격에서도 할 수 있게 한다.
    (v2.3.19 까지는 중지 종류 자체가 없어 원격으로 멈출 수 없었다.)
    """
    stopped = []
    for b in list(BATCHES.values()):
        if str(getattr(b, "status", "") or "") in ("running", "uploading"):
            try:
                b.stop()
            except Exception:
                pass
            stopped.append("배치 " + str(getattr(b, "id", "") or ""))
    for j in list(JOBS.values()):
        if str(getattr(j, "status", "") or "") == "running":
            try:
                j.stop.set()
            except Exception:
                pass
            stopped.append("작업 " + str(getattr(j, "input", "") or getattr(j, "id", "") or "")[:40])
    return stopped


def _remote_upload_task(cmd):
    """v2.3.42 — upload_task: 완성된 로컬 작업(taskId)을 지정 채널 YouTube 로 올린다.

    안전 판단(파일 검증 · 중복 차단 · 채널 OAuth)은 engine/remote_upload.run 이 한다.
    여기서는 실제 유튜브 연결(yt_mod)과 업로더(auto_mod.upload_episode)를 주입한다.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 업로드합니다"}
    try:
        from engine import remote_upload as ru_mod
    except Exception as ex:
        return {"ok": False, "code": "no_module", "message": "upload_error — %s" % str(ex)[:120],
                "error": "upload_error — 원격 업로드 모듈을 불러오지 못했습니다: %s" % str(ex)[:120]}

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("업로드 중")
        except Exception:
            pass
        print("[원격 업로드] " + str(msg)[:200], flush=True)

    def _status_fn(mode, ch_arg):
        try:
            return yt_mod.status(mode, channel=ch_arg or None)
        except TypeError:
            return yt_mod.status(mode)

    def _token_reader(mode, ch_arg):
        try:
            return yt_mod.load_token(mode, channel=ch_arg or None)
        except Exception:
            return {}

    def _token_fn(mode, ch_arg):
        return yt_mod._bearer(mode, channel=ch_arg or None)

    def _upload_fn(result, action, publish_at, log, token, mode, comment):
        # v2.3.60 — 자체 검수 주제 오매칭 · v2.3.73 — 자동 문지기 품질 게이트로 막힌 편은 upload_task 로도 저절로 올리지 않는다
        #   (명령에 ignoreSelfQa:true 를 따로 주면 사람의 명시 승인으로 보고 진행)
        _blk = str((result or {}).get("uploadBlocked") or "")
        if _blk and (cmd or {}).get("ignoreSelfQa") is not True:
            try:
                log("업로드 차단 편이라 업로드를 건너뜁니다: " + _blk)
            except Exception:
                pass
            return {"status": "skipped", "code": "self_qa_blocked",
                    "reason": "업로드 차단 — " + _blk}
        _up = auto_mod.upload_episode(result, action, publish_at, log=log, token=token,
                                      comment=comment, mode=mode)
        try:
            _after_upload_hooks(_up, title=str((result or {}).get("title") or ""), mode=mode,
                                channel=str((result or {}).get("channelId") or "") or None,
                                settings=util.load_settings(), log=log,
                                preset=str((result or {}).get("preset") or ""),
                                axis=str((result or {}).get("axis") or ""))
        except Exception:
            pass
        return _up

    _hb_event("원격 업로드 시작")
    try:
        res = ru_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,
                         token_fn=_token_fn, token_reader=_token_reader,
                         upload_fn=_upload_fn, on_progress=_progress)
    except Exception as ex:
        msg = "upload_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "upload_error", "error": msg, "message": msg}
    _hb_event("원격 업로드 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("원격 업로드 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 업로드 명령: %s" % str(res.get("message") or res.get("error") or "")[:200], flush=True)
    return res


def _remote_reshorts_task(cmd):
    """v2.3.48 — reshorts_task: 기존 본편은 손대지 않고 쇼츠만 다시 굽고 단독 업로드.

    기존 본편.mp4 · 메타.json · 검수보고.json 만 읽어 v2.3.47 쇼츠 경로로 다시 굽는다.
    안전 판단(업로드 가드 · 채널 OAuth · 중복 차단)은 engine/reshorts.run 이 한다.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 쇼츠를 다시 굽습니다"}
    try:
        from engine import reshorts as rs_mod
    except Exception as ex:
        return {"ok": False, "code": "no_module", "message": "reshoot_error — %s" % str(ex)[:120],
                "error": "reshoot_error — 쇼츠 재굽기 모듈을 불러오지 못했습니다: %s" % str(ex)[:120]}

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("쇼츠 재굽기 중")
        except Exception:
            pass
        print("[쇼츠 재굽기] " + str(msg)[:200], flush=True)

    def _status_fn(mode, ch_arg):
        try:
            return yt_mod.status(mode, channel=ch_arg or None)
        except TypeError:
            return yt_mod.status(mode)

    def _token_reader(mode, ch_arg):
        try:
            return yt_mod.load_token(mode, channel=ch_arg or None)
        except Exception:
            return {}

    def _token_fn(mode, ch_arg):
        return yt_mod._bearer(mode, channel=ch_arg or None)

    def _upload_fn(shorts_path, title, description, tags, privacy, publish_at, token, log):
        return yt_mod.upload_shorts(shorts_path, title, description, tags=tags, privacy=privacy,
                                    publish_at=publish_at, log=log, token=token)

    _hb_event("쇼츠 재굽기 시작")
    try:
        res = rs_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,
                         token_fn=_token_fn, token_reader=_token_reader,
                         upload_fn=_upload_fn, on_progress=_progress)
    except Exception as ex:
        msg = "reshoot_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "reshoot_error", "error": msg, "message": msg}
    _hb_event("쇼츠 재굽기 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("쇼츠 재굽기 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 쇼츠 재굽기 명령: %s" % str(res.get("message") or res.get("error") or "")[:200], flush=True)
    return res


def _remote_reassemble_task(cmd):
    """v2.3.58 — reassemble: 기존 폴더의 AI 설명 그림·Typecast 음성·대본을 재사용해 무료 스톡 0%로 재조립 + 업로드.

    유료 API(유료 Gemini Nano Banana 3 · Typecast) 새 호출 0회 — 폴더에 그 자산이 없으면
    과금 전에 멈춘다(engine/reassemble.load_episode). 기존 공개/일부공개 영상은 건드리지 않는다.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 무료 스톡 0% 재조립을 시작합니다"}
    s = util.load_settings()
    state = {}

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("무료 스톡 0% 재조립 중")
        except Exception:
            pass
        print("[재조립] " + str(msg)[:200], flush=True)

    def _pipeline(plan, scenes, folder, minutes, job_base, log, progress):
        job = Job(plan.get("title") or (scenes[0].get("text") or "")[:30], minutes, folder=folder)
        job.base = dict(job_base or {})
        JOBS[job.id] = job
        state["job"] = job
        with LOCK:
            RUNNING["id"] = job.id
        run_pipeline(job, plan_override=plan, script_override=scenes)
        return job

    def _upload(result, action, publish_at, log):
        mode = story_mod.normalize_mode(result.get("mode") or "health")
        _chj = str(result.get("channelId") or channels_mod.ALGOBOMYEON["id"])
        _chj_arg = "" if _chj in ("", channels_mod.ALGOBOMYEON["id"]) else _chj
        _us = util.load_settings()
        token = _yt_token(mode, _chj_arg or None)
        state["chArg"] = _chj_arg
        up = _call_upload_episode(result, action, publish_at, log=log, mode=mode, token=token,
                                  comment=bool(_us.get("autoComment", True)), settings=_us)
        state["up"] = up
        return up

    _hb_event("무료 스톡 0% 재조립 시작")
    try:
        res = reassemble_mod.run(cmd, settings=s, pipeline_fn=_pipeline, upload_fn=_upload,
                                 log=_progress, on_progress=_progress)
    except Exception as ex:
        msg = "reassemble_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "reassemble_error", "error": msg, "message": msg}
    job = state.get("job")
    up = state.get("up") or (res.get("upload") if isinstance(res, dict) else None)
    if isinstance(res, dict) and res.get("ok") and not res.get("skipped") and job is not None and up:
        try:
            job.result["upload"] = up
            mode = story_mod.normalize_mode(job.result.get("mode") or "health")
            _after_upload_hooks(up, title=str(job.result.get("title") or job.input or ""), mode=mode,
                                channel=state.get("chArg") or None, settings=util.load_settings(),
                                log=job.log, preset=str(job.result.get("preset") or ""),
                                axis=str(job.result.get("axis") or ""))
            _chj = str(job.result.get("channelId") or "")
            if _chj:
                try:
                    channels_mod.add_upload_history(util.load_settings(), _chj, {
                        "title": job.result.get("title") or job.input or "",
                        "videoId": up.get("videoId") or "",
                        "shortsId": (up.get("shorts") or {}).get("videoId") or "",
                        "action": (up.get("action") or "unlisted"),
                        "publishAt": up.get("publishAt") or ""})
                except Exception:
                    pass
            try:
                auto_mod.add_history({
                    "title": job.result.get("title") or job.input or "", "input": job.input,
                    "folder": job.result.get("folder") or job.folder or "",
                    "videoId": up.get("videoId") or "",
                    "shortsId": (up.get("shorts") or {}).get("videoId") or "",
                    "action": (up.get("action") or "unlisted"),
                    "privacy": up.get("privacy") or "",
                    "publishAt": up.get("publishAt") or "",
                    "duration": job.result.get("duration") or 0,
                    "reassembled": True, "noStock": True},
                    channel=(state.get("chArg") or None))
            except Exception:
                try:
                    auto_mod.add_history({
                        "title": job.result.get("title") or job.input or "",
                        "folder": job.result.get("folder") or job.folder or "",
                        "videoId": up.get("videoId") or "", "reassembled": True, "noStock": True})
                except Exception:
                    pass
            try:
                # v2.3.58 — 유튜브 주소가 붙은 검수보고를 동기로 배달(검수/패키지 + sync/history_previews)
                _fld = job.result.get("folder") or job.folder or ""
                share_mod.finish(result=dict(job.result or {}), folder=_fld, upload=up,
                                 logs=list(job.logs or []), log=_progress,
                                 settings=util.load_settings(), force_github=True)
                # 검수보고.json · 콘택트시트.jpg 를 폴더 루트에도 한 벌 복사 (원본은 검수/패키지)
                _pkg = os.path.join(_fld, "검수", "패키지")
                for _fn in ("검수보고.json", "콘택트시트.jpg"):
                    _src = os.path.join(_pkg, _fn)
                    if os.path.isfile(_src):
                        try:
                            shutil.copyfile(_src, os.path.join(_fld, _fn))
                        except Exception:
                            pass
            except Exception as ex:
                print("[재조립] 검수보고 배달 실패(업로드는 성공): %s" % str(ex)[:160], flush=True)
        except Exception as ex:
            print("[재조립] 업로드 후 처리 실패: %s" % str(ex)[:160], flush=True)
    _hb_event("무료 스톡 0% 재조립 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("무료 스톡 0% 재조립 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 재조립 명령: %s" % str((res or {}).get("message") or (res or {}).get("error") or "")[:200], flush=True)
    return res


def _remote_repack_task(cmd):
    """v2.3.59 — repack: 이미 올라간 영상은 그대로 두고 검수 패키지만 새로 만든다.

    본편.mp4 에서 검수 프레임·콘택트시트를 새로 뽑고(옛 판 패키지는 검수/이전_<시각>/ 로 옮김),
    자체 AI 눈 검수를 다시 돌린 뒤 검수보고를 cmd 브랜치에 다시 배달한다.
    유료 API 새 호출 0회 · 유튜브 업로드 없음 · 기존 영상 무접촉.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 검수 패키지를 새로 만듭니다"}
    s = util.load_settings()

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("검수 패키지 새로 만드는 중")
        except Exception:
            pass
        print("[재포장] " + str(msg)[:200], flush=True)

    _hb_event("검수 패키지 새로 만들기 시작")
    try:
        res = reassemble_mod.repack(cmd, settings=s, log=_progress)
    except Exception as ex:
        msg = "repack_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "repack_error", "error": msg, "message": msg}
    _hb_event("검수 패키지 새로 만들기 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("검수 패키지 새로 만들기 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 검수 패키지 새로 만들기: %s" % str((res or {}).get("message") or (res or {}).get("error") or "")[:200], flush=True)
    return res


def _remote_voice_sample_task(cmd):
    """v2.3.65 — 🎤 보이스 비교 샘플(voice_sample): 같은 문장을 Gemini 무료 TTS · Typecast 용식 캐시 ·
    로컬 Qwen3-TTS 어댑터로 나란히 만들어 미리보기로 배달한다. 추가 유료 비용 0원 · 업로드 없음.
    """
    from engine import voice_sample as vs_mod

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("보이스 비교 샘플 만드는 중")
        except Exception:
            pass
        print("[보이스 샘플] " + str(msg)[:200], flush=True)

    _hb_event("보이스 비교 샘플 시작")
    try:
        res = vs_mod.run(cmd, settings=util.load_settings(), log=_progress)
    except Exception as ex:
        msg = "voice_sample_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "voice_sample_error", "error": msg, "message": msg}
    _hb_event("보이스 비교 샘플 끝")
    print("[원격] 보이스 비교 샘플: %s" % str((res or {}).get("message") or (res or {}).get("error") or "")[:200], flush=True)
    return res


def _remote_audio_fix_task(cmd):
    """v2.3.62 — audio_fix: 기존 쇼츠의 지지직 잡음을 지우고 -14 LUFS 로 보정해 일부공개로 새로 올린다.

    기존 영상·기존 파일은 건드리지 않는다 — 소리만 고친 새 파일을 옆에 만들고 새로 올린다.
    유료 API 0회(ffmpeg 만) · analysisOnly 면 재기만 하고 소리 표본·통계만 배달한다.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 오디오 수리를 시작합니다"}
    try:
        from engine import audio_fix as af_mod
    except Exception as ex:
        return {"ok": False, "code": "no_module", "message": "audio_fix_error — %s" % str(ex)[:120],
                "error": "audio_fix_error — 오디오 수리 모듈을 불러오지 못했습니다: %s" % str(ex)[:120]}

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("오디오 수리 중")
        except Exception:
            pass
        print("[오디오 수리] " + str(msg)[:200], flush=True)

    def _status_fn(mode, ch_arg):
        try:
            return yt_mod.status(mode, channel=ch_arg or None)
        except TypeError:
            return yt_mod.status(mode)

    def _token_reader(mode, ch_arg):
        try:
            return yt_mod.load_token(mode, channel=ch_arg or None)
        except Exception:
            return {}

    def _token_fn(mode, ch_arg):
        return yt_mod._bearer(mode, channel=ch_arg or None)

    def _upload_fn(shorts_path, title, description, tags, privacy, publish_at, token, log):
        return yt_mod.upload_shorts(shorts_path, title, description, tags=tags, privacy=privacy,
                                    publish_at=publish_at, log=log, token=token)

    _hb_event("오디오 수리 시작")
    try:
        res = af_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,
                         token_fn=_token_fn, token_reader=_token_reader,
                         upload_fn=_upload_fn, on_progress=_progress)
    except Exception as ex:
        msg = "audio_fix_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "audio_fix_error", "error": msg, "message": msg}
    _hb_event("오디오 수리 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("오디오 수리 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 오디오 수리 명령: %s" % str((res or {}).get("message") or (res or {}).get("error") or "")[:200], flush=True)
    return res


def _remote_cutaway_shorts_task(cmd):
    """v2.3.93 — 🚫 머니체크 TV 폐가·허브·어두운 사진 차단(밝기 하한 105 · 어두운 픽셀 45%) + 쇼핑카트 썸네일 감점 — cutaway_shorts 그대로.
    v2.3.92 — 🏥 머니체크 TV 라이트 슬레이트 테마·얼굴 없는 사물 실사·서양인 상담 차단·실사 60% 배분 — cutaway_shorts 그대로.
    v2.3.90 — 🖼 실사 대폭 확대(키워드 15개·Pixabay+Wikimedia/Openverse·편내·편간 장부) · 단순 글자 카드 연속 금지 · 문장 잘림 수리 · 시각 다양성 검수 — cutaway_shorts 그대로.
    v2.3.88 — 🎧 인생사연 라디오 오디오북 정식 포맷(2K·실사·성우 고정·주제 5갈래) — cutaway_shorts 그대로.
    v2.3.82 — 🐕 이웃 깨우기(로이창고 4311 살아 있게) — cutaway_shorts 그대로.
    v2.3.81 — 🎙 성우 일관성 하드 가드 + 🖼 그림 밝기 가드 — cutaway_shorts 그대로.
    v2.3.80 — 📤 승계 채널(1호 알고보면 TV) story 토큰 슬롯 폴백(health) — cutaway_shorts 그대로.
    v2.3.79 — 🎧 대본 상한 30분 · thumbnailBadge off 수리 · 참고 자료 필터 · 구도 교대 — cutaway_shorts 그대로.
    v2.3.78 — 🧹 story 기본 포맷 = 현대 인생사연 · 역사 오염 하드 잠금 · 이미지 프롬프트 sanitizer — cutaway_shorts 그대로.
    v2.3.77 — ⚡ 인생사연 라디오 프리셋·4대 알고리즘 공식·쇼츠 하단 UI 안전 구역(62%)·쇼츠 기본 2D 졸라맨 — cutaway_shorts 그대로.
    v2.3.76 — 🛠 라벨 잘림·도면 '0'·설명란·가드 보강 — cutaway_shorts 그대로.
    v2.3.75 — 🏗 AI 설명 그림 건축 고정 프롬프트 제거(비건축 주제 건축 낱말 0 · 핵심 피사체 앵커 · NO BUILDING) — cutaway_shorts 그대로.
    v2.3.74 — 🎯 쇼츠 마지막 2.5초 본편 유입 엔딩 훅(0원) · 업로드 직후 첫 댓글 자동 등록(commentThreads.insert) — cutaway_shorts 그대로.
    v2.3.73 — 🛠 연속 유사 구도 자동 수리 · 차단 시 미리보기 배달 · channelId/preset 라벨 수리.
    v2.3.72 — 🎬 cutaway_shorts 0원 9:16 단면도 애니메이션(밝은 배경 · 2K 1440×2560 · 추적 카메라 · CRF 14).
    v2.3.71 — 성재님 "배경을밝게해" · "신비한건축같은 글씨체.영상수준으로":
    어두운 밤 네이비 승강로를 밝은 라이트 콘크리트·블루그레이 단면도 팔레트(승강로 #E5EAF2~#D5DDE9 · 벽 #BCC6D6~#C9D2DF ·
    건축선 #24324A · 스틸 레일 #7A899E~#A0AEC0 · 카 크림 #FFF9EC + 프레임 #2B3B55 · 안전등 #10B981 · 경광등 #EF4444)로 교체,
    OFL 번들 Pretendard Bold/ExtraBold + 타이트 자간 · 2톤 타이틀(네이비+오렌지 키워드) · 자막 핵심어 골드 하이라이트 ·
    치수 눈금·그라데이션 셰이딩·꺾임 지시선 · 1컷 '8가닥 와이어' 콜아웃을 HUD·카 LED와 완전 분리.

    무료 Gemini TTS(`free_only=True` · Charon) 성우 + 0원 합성 SFX(85Hz 하이패스)를 비트 타임라인에 맞춰
    믹스하고, 풀블리드 승강로 단면(여백 0)을 비트 타임라인 추적 카메라(팬·줌 5샷)로 따라가 1440×2560 @ 30fps
    (3배 슈퍼샘플 → LANCZOS · CRF 14 · unsharp 0.55) 2K 세로 영상을 렌더해 일부공개(`youtube_unlisted`)로
    새로 올린다. 상단 2톤 타이틀 · 좌/우 다크네이비 유리 HUD · 하단 안전 캡슐 자막(핵심어 골드) · 자연스러운 사람.
    기존 영상·기존 파일은 건드리지 않는다(새 폴더 · 새 업로드). 유료 API 0회 · upload:true 안전 가드.
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤 컷어웨이 쇼츠를 만듭니다"}
    try:
        from engine import cutaway_anim as ca_mod
    except Exception as ex:
        return {"ok": False, "code": "no_module", "message": "cutaway_error — %s" % str(ex)[:120],
                "error": "cutaway_error — 단면도 애니메이션 모듈을 불러오지 못했습니다: %s" % str(ex)[:120]}

    def _progress(msg):
        try:
            remote_mod.set_progress(msg)
        except Exception:
            pass
        try:
            _hb_event("단면도 애니 쇼츠 만드는 중")
        except Exception:
            pass
        print("[컷어웨이] " + str(msg)[:200], flush=True)

    def _status_fn(mode, ch_arg):
        try:
            return yt_mod.status(mode, channel=ch_arg or None)
        except TypeError:
            return yt_mod.status(mode)

    def _token_reader(mode, ch_arg):
        try:
            return yt_mod.load_token(mode, channel=ch_arg or None)
        except Exception:
            return {}

    def _token_fn(mode, ch_arg):
        return yt_mod._bearer(mode, channel=ch_arg or None)

    def _upload_fn(shorts_path, title, description, tags, privacy, publish_at, token, log):
        return yt_mod.upload_shorts(shorts_path, title, description, tags=tags, privacy=privacy,
                                    publish_at=publish_at, log=log, token=token)

    _hb_event("단면도 애니 쇼츠 시작")
    try:
        # v2.3.74 — 업로드 직후 본편 유도 첫 댓글 자동 등록(commentThreads.insert · 고정은 API 미지원)
        def _comment_fn(video_id, text, token):
            return yt_mod.post_comment(video_id, text, token=token)

        res = ca_mod.run(cmd, settings=util.load_settings(), status_fn=_status_fn,
                         token_fn=_token_fn, token_reader=_token_reader,
                         upload_fn=_upload_fn, on_progress=_progress, comment_fn=_comment_fn)
    except Exception as ex:
        msg = "cutaway_error — %s" % str(ex)[:160]
        res = {"ok": False, "code": "cutaway_error", "error": msg, "message": msg}
    _hb_event("단면도 애니 쇼츠 끝")
    try:
        # poll_once 가 lastResult("ran"/"failed"/"skipped") 를 정리한 뒤에 한 번 더 상태 보고
        _t = threading.Timer(3.0, lambda: _hb_event("단면도 애니 쇼츠 결과"))
        _t.daemon = True
        _t.start()
    except Exception:
        pass
    print("[원격] 단면도 애니 쇼츠: %s" % str((res or {}).get("message") or (res or {}).get("error") or "")[:200], flush=True)
    return res


def _remote_video_privacy_task(cmd):
    """v2.3.87 — 🔒 원격 공개상태: 이미 올린 영상의 공개 상태만 바꾼다 (videos.update part=status · 제목·설명 권장은 그대로)."""
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤에 공개 상태를 바꿉니다"}
    vid = str((cmd or {}).get("videoId") or "").strip()
    pv = str((cmd or {}).get("privacy") or "unlisted").strip().lower()
    ch_ref = str((cmd or {}).get("channelId") or (cmd or {}).get("channel_id") or "").strip()
    _ch_arg = _yt_channel_arg(ch_ref)
    mode = "story"
    try:
        token = _yt_token(mode, _ch_arg or None)
        res = yt_mod.set_video_privacy(vid, pv, token=token, mode=mode, channel=_ch_arg or None,
                                       log=lambda m: print("[원격] " + str(m), flush=True))
    except Exception as ex:
        msg = "공개 상태 변경 실패: %s" % str(ex)[:200]
        print("[원격] " + msg, flush=True)
        return {"ok": False, "error": msg, "message": msg}
    msg = "영상 %s 공개 상태 %s → %s" % (vid, res.get("previous") or "?", res.get("privacy"))
    print("[원격] " + msg, flush=True)
    res.update({"batchId": "video_privacy", "topics": [msg], "message": msg})
    _hb_event("원격 공개상태 변경")
    return res


def _remote_video_thumbnail_task(cmd):
    """v2.3.91 — 🖼 원격 썸네일 교체: 이미 올린 영상의 대표 이미지만 바꾼다 (thumbnails.set).

    · 제목·설명·공개 상태는 건드리지 않는다 (thumbnails.set 만 부른다)
    · imageUrl 그림을 내려받아(0원) 채널 토큰으로 올린다 · videoId·imageUrl 이 없으면 실패
    · 작업 중이면 retry — 끝난 뒤에 다시 실행한다
    """
    if RUNNING.get("id"):
        return {"ok": False, "retry": True,
                "error": "지금 작업이 진행 중입니다 — 끝난 뒤에 썸네일을 바꿉니다"}
    vid = str((cmd or {}).get("videoId") or "").strip()
    url = str((cmd or {}).get("imageUrl") or "").strip()
    if not vid or not url:
        msg = "썸네일 교체 실패: videoId 와 imageUrl 이 필요합니다"
        return {"ok": False, "error": msg, "message": msg}
    ch_ref = str((cmd or {}).get("channelId") or (cmd or {}).get("channel_id") or "").strip()
    _ch_arg = _yt_channel_arg(ch_ref)
    mode = "health"
    tmp = ""
    try:
        token = _yt_token(mode, _ch_arg or None)
        if not token:
            raise RuntimeError("유튜브 토큰이 없습니다 (%s)" % (ch_ref or "기본"))
        import tempfile
        import urllib.request as _urlreq
        ext = ".png" if str(url).split("?")[0].lower().endswith(".png") else ".jpg"
        fd, tmp = tempfile.mkstemp(prefix="hm_thumb_", suffix=ext)
        os.close(fd)
        req = _urlreq.Request(url, headers={"User-Agent": "HistoryMaker/" + version_mod.VERSION})
        with _urlreq.urlopen(req, timeout=60) as r:
            data = r.read(6 * 1024 * 1024)
        if len(data) < 2000:
            raise RuntimeError("썸네일 그림이 너무 작습니다 (%d bytes)" % len(data))
        with open(tmp, "wb") as f:
            f.write(data)
        yt_mod.set_thumbnail(vid, tmp, token=token)
    except Exception as ex:
        msg = "썸네일 교체 실패: %s" % str(ex)[:200]
        print("[원격] " + msg, flush=True)
        return {"ok": False, "error": msg, "message": msg}
    finally:
        if tmp:
            try:
                os.remove(tmp)
            except Exception:
                pass
    msg = "영상 %s 썸네일 교체 완료 (%s)" % (vid, str(url).split("/")[-1][:48])
    print("[원격] " + msg, flush=True)
    res = {"ok": True, "batchId": "video_thumbnail", "topics": [msg], "message": msg, "videoId": vid}
    try:
        _hb_event("원격 썸네일 교체")
    except Exception:
        pass
    return res


def _remote_execute(cmd):
    """원격 명령 1건 → 자동 제작 큐 또는 불량 영상 정리. 실패 이유를 상태에 그대로 남긴다."""
    kind = str((cmd or {}).get("kind") or "auto_batch")
    if kind == "video_privacy":
        return _remote_video_privacy_task(cmd)
    if kind == "video_thumbnail":
        return _remote_video_thumbnail_task(cmd)
    if kind == "upload_task":
        # v2.3.42 — 완성된 로컬 작업을 원격으로 YouTube 업로드 (upload:true 가드 포함)
        return _remote_upload_task(cmd)
    if kind == "reassemble":
        # v2.3.58 — 기존 AI 그림·Typecast 음성·대본 재사용 → 무료 스톡 0% 재조립 + 업로드
        return _remote_reassemble_task(cmd)
    if kind == "repack":
        # v2.3.59 — 재렌더·재업로드 없이 검수 패키지(프레임·콘택트시트·자체 눈 검수·검수보고)만 새로 만든다
        return _remote_repack_task(cmd)
    if kind == "reshorts_task":
        # v2.3.48 — 기존 본편은 그대로, 쇼츠만 다시 굽고 단독 업로드 (upload:true 가드 포함)
        return _remote_reshorts_task(cmd)
    if kind == "audio_fix":
        # v2.3.62 — 기존 쇼츠 소리의 잡음(지지직) 제거 + 음량 보정 · 새 파일 · 일부공개 재업로드
        return _remote_audio_fix_task(cmd)
    if kind == "voice_sample":
        # v2.3.65 — 🎤 보이스 비교 샘플 (Gemini 무료 TTS · Typecast 용식 캐시 · 로컬 Qwen3-TTS · 0원)
        return _remote_voice_sample_task(cmd)
    if kind == "cutaway_shorts":
        # v2.3.67 — 🎬 0원 9:16 단면도 애니메이션 쇼츠 (Gemini 무료 Charon + 합성 SFX)
        return _remote_cutaway_shorts_task(cmd)
    if kind in ("stop", "cancel"):
        # v2.3.20 — 지금 도는 제작을 원격으로 즉시 멈춘다
        try:
            stopped = _stop_running_all()
        except Exception as ex:
            return {"ok": False, "error": "중지하지 못했습니다: %s" % str(ex)[:160]}
        msg = ("중지했습니다: " + ", ".join(stopped)) if stopped else "지금 돌고 있는 작업이 없습니다"
        print("[원격] " + msg, flush=True)
        return {"ok": True, "batchId": "stop", "topics": [msg]}
    if kind == "clean_previews":
        # v2.3.9 — confirm=true 일 때만 실제로 옮긴다(기본은 미리보기). 지우지 않고 백업으로.
        try:
            from engine import cleanup as cleanup_mod
            res = cleanup_mod.clear_failed_previews(
                apply=bool((cmd or {}).get("confirm")), names=(cmd or {}).get("names") or [],
                log=print)
            return {"ok": True, "batchId": "clean_previews", "topics": [res.get("message") or ""]}
        except Exception as ex:
            return {"ok": False, "error": "영상 정리를 하지 못했습니다: %s" % str(ex)[:160]}
    if kind != "auto_batch":
        return {"ok": False, "error": "지원하지 않는 명령 종류: %s" % kind}
    req = remote_mod.build_request(cmd)
    # v2.3.25 — 연결 확인을 명령의 mode 로 한다 (전판: 현재 설정 mode 로 봐서 수면 낭독 명령이 거부됨)
    cmd_mode = story_mod.normalize_mode(req.get("mode") or (util.load_settings() or {}).get("mode"))
    _ch_cmd = str(req.get("channelId") or "").strip()
    if req.get("action") != "local" and not _yt_connected(cmd_mode, _ch_cmd or None):
        try:
            st = yt_mod.status(cmd_mode)
        except TypeError:
            st = yt_mod.status()
        if st.get("needsReconnect"):
            return {"ok": False, "error": "유튜브 재연결이 필요합니다 — "
                                          + (st.get("reason") or "설정 ④에서 다시 연결해 주세요.")}
        return {"ok": False,
                "error": "유튜브가 연결되어 있지 않습니다. 설정 ④에서 연결한 뒤 로이에게 다시 명령해 주세요."}
    code, out = start_auto_batch(req)
    if code != 200:
        msg = str(out.get("error") or "자동 제작을 시작하지 못했습니다")[:200]
        return {"ok": False, "retry": code == 409, "error": msg}
    return {"ok": True, "batchId": out.get("id", ""),
            "topics": [str(t.get("title") or "") for t in out.get("topics") or []],
            "warning": out.get("warning", "")}


def _call_upload_episode(*args, **kw):
    """v2.3.57 — upload_episode 호환 호출 (settings 인자를 모르는 시험 대역이면 빠고 다시)."""
    try:
        return auto_mod.upload_episode(*args, **kw)
    except TypeError as ex:
        if "settings" in kw and "settings" in str(ex):
            kw2 = dict(kw)
            kw2.pop("settings", None)
            return auto_mod.upload_episode(*args, **kw2)
        raise


def _comment_reply_later(video_id, title="", mode=None, channel=None, settings=None, log=None):
    """v2.3.57 — ② 업로드 직후 AI 자동 댓글 답글을 백그라운드로 (무료 Gemini 0원).

    youtube.force-ssl 권한이 없으면 친절한 안내만 남기고 네트워크 호출 없이 건너뛴다.
    """
    s = settings if isinstance(settings, dict) else util.load_settings()
    if not comment_reply_mod.enabled(s):
        return {"skipped": True, "reason": "자동 답글 OFF"}
    try:
        if not yt_mod.can_comment(mode, channel=channel):
            msg = comment_reply_mod.NEED_SCOPE_MSG
            (log or print)("AI 자동 댓글 답글: " + msg)
            return {"skipped": True, "reason": msg}
    except Exception:
        pass

    def _go():
        try:
            comment_reply_mod.process_video(video_id, title=title or "", settings=s,
                                            mode=mode, channel=channel, log=log or print)
        except Exception as ex:
            (log or print)("AI 자동 댓글 답글 건너뜀: %s" % str(ex)[:120])
    try:
        threading.Thread(target=_go, name="hm-comment-reply", daemon=True).start()
        return {"started": True}
    except Exception as ex:
        return {"started": False, "error": str(ex)[:100]}


def _after_upload_hooks(up, title="", mode=None, channel=None, settings=None, log=None,
                        preset="", fmt="", axis=""):
    """v2.3.57 — 업로드 성공 직후: ⑪ 재생목록 자동 분류 + ② AI 자동 댓글 답글(0원).

    실패는 로그만 남기고 업로드 결과를 막지 않는다.
    """
    if not isinstance(up, dict) or up.get("status") != "done" or not up.get("videoId"):
        return up
    s = settings if isinstance(settings, dict) else util.load_settings()
    log = log or (lambda *_: None)
    vid = up.get("videoId")
    try:
        if bool(s.get("autoPlaylist", True)):
            _f = fmt
            if not _f:
                try:
                    _f = formats_mod.detect(mode or "health", preset or "", axis or "", channel or "", "", "")
                except Exception:
                    _f = ""
            up["playlist"] = yt_mod.auto_playlist_video(
                vid, fmt=_f, mode=mode, preset=preset or "", channel=channel,
                token=_yt_token(mode, channel), log=log)
    except Exception as ex:
        log("재생목록 자동 분류를 건너뜁니다: %s" % str(ex)[:100])
    try:
        _comment_reply_later(vid, title or up.get("title") or "", mode=mode, channel=channel,
                             settings=s, log=log)
    except Exception:
        pass
    return up


def _manual_upload(job, action, publish_at, mode=None):
    """완성된 편 하나를 화면의 업로드 버튼으로 올릴 때."""
    try:
        mode = story_mod.normalize_mode(mode or job.result.get("mode"))
        _chj = str((job.base or {}).get("channelId") or job.result.get("channelId") or "")
        _chj_arg = "" if _chj in ("", channels_mod.ALGOBOMYEON["id"]) else _chj
        _mus = util.load_settings()
        # v2.3.60 — 자체 검수 주제 오매칭 · v2.3.73 — 자동 문지기로 자동 차단된 편이다 — 사람이 버튼으로 올리는 경우에는 경고만 남기고 진행
        if str(job.result.get("uploadBlocked") or ""):
            job.log("⚠ 업로드 차단 사유가 기록된 편입니다 (사람이 직접 올리는 경우에만 진행): "
                    + str(job.result.get("uploadBlocked") or "")[:160])
        up = _call_upload_episode(job.result, action, publish_at, log=job.log, mode=mode,
                                  token=_yt_token(mode, _chj_arg or None),
                                  comment=bool(_mus.get("autoComment", True)),
                                  settings=_mus)
        _after_upload_hooks(up, title=job.result.get("title") or job.input, mode=mode,
                            channel=_chj_arg or None, settings=_mus, log=job.log,
                            preset=str(job.result.get("preset") or ""),
                            axis=str(job.result.get("axis") or ""))
        if up.get("status") == "done" and _chj:
            try:
                channels_mod.add_upload_history(util.load_settings(), _chj, {
                    "title": job.result.get("title") or job.input, "videoId": up.get("videoId") or "",
                    "shortsId": (up.get("shorts") or {}).get("videoId") or "",
                    "action": action, "publishAt": up.get("publishAt") or ""})
            except Exception:
                pass
        job.result["upload"] = up
        if up.get("status") == "done":
            try:
                _share_later(job, upload=up)       # 유튜브 주소가 붙은 검수보고로 다시 배달
            except Exception:
                pass
            auto_mod.add_history({
                "title": job.result.get("title") or job.input, "input": job.input,
                "folder": job.result.get("folder", job.folder or ""),
                "videoId": up.get("videoId", ""),
                "shortsId": (up.get("shorts") or {}).get("videoId", ""),
                "action": action, "privacy": up.get("privacy", ""),
                "publishAt": up.get("publishAt", ""),
                "duration": job.result.get("duration", 0)})
    except Exception as ex:
        job.result["upload"] = {"status": "error", "error": str(ex)[:300]}
        job.log("업로드 실패: %s" % str(ex)[:200])


def _quality_gate(job, scene_images, narration):
    """v2.3.15 — 제작 완료 직전 자동 품질 게이트.

    성재님이 직접 영상을 보고 결함을 찾지 않도록, 완성 전에 스스로 확인한다:
      · 같은 그림 중복(uniqueImageCount / totalSceneCount / duplicateImageCount) → 경고
      · 실제로 쓴 성우 엔진(actualVoiceEngine)
      · 실제 렌더 방식(renderMode — kenburns | simple)
    v2.3.72 — 엄격한 업로드 차단 게이트(quality_guard.strict_visual_report): 그림 있는 장면 <80% ·
      단색 글자만 있는 카드 >15% · 연속 유사 구도 ≥2컷 · 후반 30% 그림 커버리지 <75% 면 업로드를 차단하고
      사유를 남긴다. 자동 배치 base 의 `preset` 키도 읽어(전에는 storyPreset 만 읽어 가드가 꺼져 있었다)
      원본 그림 반복 가드가 실제로 동작한다.
    """
    try:
        st = img_mod.uniqueness_stats_records(scene_images)
    except Exception:
        st = {"total": len(scene_images or []), "unique": len(scene_images or []),
              "duplicates": 0, "duplicateScenes": []}
    # v2.3.23 — 수면 낭독(고화질 배경 1~3장 순환)·랭킹 차트(시점별 차트 프레임)는 일부러 같은 배경을
    #   반복하는 모드다 — '중복 그림' 경고로 잡지 않고 서로 다른 그림 수만 기록한다.
    qmode = story_mod.normalize_mode(((getattr(job, "base", None) or {}).get("mode")))
    _q_jb = getattr(job, "base", None) or {}
    try:
        from engine import audiobook as _ab_mod
        _ab_q = _ab_mod.is_audiobook(qmode, str(_q_jb.get("storyPreset") or _q_jb.get("preset") or ""),
                                     {"layout": str(_q_jb.get("layout") or "")})
    except Exception:
        _ab_q = False
    if story_mod.is_sleep(qmode) or story_mod.is_chart(qmode) or story_mod.is_infographic(qmode) \
            or story_mod.is_health(qmode) or story_mod.is_essay(qmode) or _ab_q:
        paths = {str((im or {}).get("path") or "") for im in (scene_images or [])
                 if str((im or {}).get("path") or "")}
        st = {"total": len(scene_images or []), "unique": len(paths) or int(st.get("unique") or 0),
              "duplicates": 0, "duplicateScenes": []}
    total = len(scene_images or []) or int(st.get("total") or 0)
    try:
        voice = speech_mod.engine_name((narration or {}).get("engine"))
    except Exception:
        voice = str((narration or {}).get("engine") or "")
    if not voice:
        voice = "unknown"
    rmode = ""
    try:
        rmode = video_mod.last_render_mode()
    except Exception:
        rmode = ""
    rlabel = ""
    try:
        rlabel = video_mod.render_mode_label(rmode)
    except Exception:
        rlabel = ""
    q = {"uniqueImageCount": int(st.get("unique") or 0), "totalSceneCount": int(total or 0),
         "duplicateImageCount": int(st.get("duplicates") or 0),
         "duplicateImageScenes": st.get("duplicateScenes") or [],
         "similarImageCount": 0, "similarImageScenes": [],
         "actualVoiceEngine": voice, "renderMode": rmode or "unknown",
         "renderModeLabel": rlabel, "ok": True, "warnings": []}
    # v2.3.81 — 🎙 한 편 성우 혼합 자동 검사: 문단별 성우 기록(엔진·모델·보이스)이 두 종류 이상이면 업로드 차단
    try:
        vrep = speech_mod.voice_consistency_report(narration or {})
        q["voiceMixOk"] = bool(vrep.get("ok"))
        q["voiceComboCount"] = int(vrep.get("comboCount") or 0)
        q["voiceCombos"] = vrep.get("combos") or []
        q["voiceSegments"] = int(vrep.get("segments") or 0)
        q["voiceSummaryLine"] = str(vrep.get("line") or "")
        if int(vrep.get("segments") or 0) > 0:
            if not vrep.get("ok"):
                q["ok"] = False
                _vmsg = ("[자동 문지기] 성우 혼합 — " + str(vrep.get("line") or "")
                         + " — 한 편 성우가 바뀌어 업로드를 차단합니다")
                q["warnings"].append(_vmsg)
                q["uploadBlocked"] = _vmsg
                job.log(_vmsg)
            else:
                job.log("[성우 일관성 검사] 통과: " + str(vrep.get("line") or ""))
    except Exception as ex:
        job.log("성우 일관성 검사를 건너뜁니다: %s" % str(ex)[:100])
    # v2.3.81 — 🖼 그림 밝기 재검사(현대 인생사연): 기준(110) 미달 장면이 남아 있으면 경고·업로드 차단
    try:
        _q_preset = str((getattr(job, "base", {}) or {}).get("storyPreset")
                        or (getattr(job, "base", {}) or {}).get("preset") or "")
        if story_mod.is_senior(qmode, _q_preset or story_mod.STORY_DEFAULT_PRESET):
            _bpaths = [str((im or {}).get("path") or "") for im in (scene_images or [])
                       if isinstance(im, dict) and str((im or {}).get("path") or "")]
            brep = bright_mod.report_paths(_bpaths)
            q["brightnessMean"] = brep.get("mean")
            q["brightnessMin"] = brep.get("min")
            q["brightnessMax"] = brep.get("max")
            q["brightnessFloor"] = brep.get("floor")
            q["darkSceneCount"] = int(brep.get("darkSceneCount") or 0)
            q["darkScenes"] = brep.get("darkScenes") or []
            q["brightnessLine"] = brep.get("line") or ""
            job.log("[품질 게이트] 그림 밝기: " + str(brep.get("line") or ""))
            if brep.get("count") and not brep.get("ok"):
                q["ok"] = False
                _bmsg = ("[자동 문지기] 어두운 그림 %d장 (장면 %s) — " % (
                    int(brep.get("darkSceneCount") or 0),
                    ", ".join(str(x) for x in (brep.get("darkScenes") or [])[:12]))
                    + str(brep.get("line") or "") + " — 업로드를 차단합니다")
                q["warnings"].append(_bmsg)
                if not q.get("uploadBlocked"):
                    q["uploadBlocked"] = _bmsg
                job.log(_bmsg)
    except Exception as ex:
        job.log("그림 밝기 점검을 건너뜁니다: %s" % str(ex)[:100])
    # v2.3.27 — 서로 다른 파일이지만 '비슷한 구도'라 같은 화면처럼 보이는 그림 점검
    if not (story_mod.is_sleep(qmode) or story_mod.is_chart(qmode) or story_mod.is_infographic(qmode)
            or story_mod.is_health(qmode) or story_mod.is_essay(qmode) or _ab_q):
        try:
            simp = img_mod.similar_stats_records(scene_images)
            q["similarImageCount"] = int(simp.get("count") or 0)
            q["similarImageScenes"] = [int(x) + 1 for x in (simp.get("scenes") or [])]
        except Exception:
            pass
    try:
        if q["duplicateImageCount"] > 0:
            msg = ("[품질 게이트] 같은 그림이 %d장면에 중복 사용됨 (장면 %s) — 자동 차단/경고"
                   % (q["duplicateImageCount"],
                      ", ".join(str(x) for x in q["duplicateImageScenes"][:8])))
            q["ok"] = False
            q["warnings"].append(msg)
            job.log(msg)
        elif q["totalSceneCount"] > 0:
            job.log("품질 게이트 통과: 그림 %d/%d 고유 · 중복 0 · 성우 %s · 렌더 %s"
                    % (q["uniqueImageCount"], q["totalSceneCount"], q["actualVoiceEngine"],
                       q["renderMode"]))
        if q.get("similarImageCount"):
            msg = ("[품질 게이트] 비슷한 구도의 그림 %d쌍 (장면 %s) — 같은 화면처럼 보일 수 있음"
                   % (q["similarImageCount"],
                      ", ".join(str(x) for x in q["similarImageScenes"][:8])))
            q["warnings"].append(msg)
            job.log(msg)
        if not rmode:
            q["ok"] = False
            q["warnings"].append("[품질 게이트] 렌더 방식(renderMode) 기록 없음")
            job.log("[품질 게이트 경고] 렌더 방식 기록을 찾지 못했습니다")
    except Exception:
        pass
    # v2.3.56 — 🧹 자동 문지기: ① 백지·단색 컷 ② 한 편 내 중복 사진 ③ 이전 편 실사 스톡 ID 재사용
    if story_mod.is_health(qmode):
        try:
            bc = quality_guard_mod.blank_cuts(scene_images)
            q["blankFrameCount"] = int(bc.get("count") or 0)
            q["blankFrameCuts"] = bc.get("cuts") or []
            if q["blankFrameCount"] > 0:
                q["ok"] = False
                msg = ("[자동 문지기] 백지·단색 컷 %d개 감지 (컷 %s) — 업로드를 중단합니다"
                       % (q["blankFrameCount"],
                          ", ".join(str(x.get("cut")) for x in (bc.get("cuts") or [])[:8]) or "?"))
                q["warnings"].append(msg)
                job.log(msg)
        except Exception as ex:
            q["blankFrameCount"] = int(q.get("blankFrameCount") or 0)
            job.log("백지·단색 컷 점검을 건너뜁니다: %s" % str(ex)[:100])
        try:
            _uk = None
            try:
                _uk = (getattr(job, "stats", {}) or {}).get("umUsedKeys")
            except Exception:
                _uk = None
            dm = quality_guard_mod.media_dedupe_report(scene_images, used_keys=_uk)
            q["mediaDuplicateCount"] = int(dm.get("dupCount") or 0)
            q["crossEpisodeReuseCount"] = int(dm.get("reuseCount") or 0)
            q["similarMediaCount"] = int(dm.get("similarCount") or 0)
            q["mediaDuplicateExamples"] = dm.get("duplicates") or []
            q["mediaReuseExamples"] = dm.get("reused") or []
            q["mediaChecked"] = int(dm.get("checked") or 0)
            if q["mediaDuplicateCount"] > 0:
                q["ok"] = False
                msg = ("[자동 문지기] 한 편 안 같은 사진 중복 %d건 (컷 %s) — 업로드를 중단합니다"
                       % (q["mediaDuplicateCount"],
                          ", ".join(str(x.get("cut")) for x in (dm.get("duplicates") or [])[:8]) or "?"))
                q["warnings"].append(msg)
                job.log(msg)
            if q["crossEpisodeReuseCount"] > 0:
                q["ok"] = False
                msg = ("[자동 문지기] 이전 편에서 이미 쓴 실사 스톡 %d건 재사용 (컷 %s) — 업로드를 중단합니다"
                       % (q["crossEpisodeReuseCount"],
                          ", ".join(str(x.get("cut")) for x in (dm.get("reused") or [])[:8]) or "?"))
                q["warnings"].append(msg)
                job.log(msg)
            if q["mediaDuplicateCount"] == 0 and q["crossEpisodeReuseCount"] == 0:
                job.log("자동 문지기 통과: 백지 0컷 · 한 편 중복 0건 · 이전 편 재사용 0건 (검사 %d컷)"
                        % int(dm.get("checked") or 0))
        except Exception as ex:
            job.log("미디어 중복·재사용 점검을 건너뜁니다: %s" % str(ex)[:100])
        # v2.3.60 — 밑에 깔린 '실제 원본 그림'(AI 설명 그림·실사 파일 해시) 반복 가드
        #   렌더된 컷 PNG·글자 카드가 아니라 원본 그림 기준 — 같은 AI 그림이 여러 장면·연속 컷에 돌면 차단.
        try:
            _jb = getattr(job, "base", None) or {}
            # v2.3.72 — 자동 배치의 base 는 "preset" 키를 쓴다(수동·재조립은 "storyPreset").
            #   전에는 storyPreset 만 읽어 자동 배치 꿈에서 _curio_q 가 늘 False →
            #   원본 그림 반복 가드(no_stock + curiosity)가 **껴져 버렸다**
            #   (ytsFIvWMPmk "원본 그림 13장 < 26×80% · 그림 있는 장면 46%" 경고가 떴는데도 업로드됨).
            _preset_q = str(_jb.get("storyPreset") or _jb.get("preset") or "").strip()
            _curio_q = curiosity_mod.is_curiosity_preset(_preset_q)
            _ns_q = _jb.get(NO_STOCK_SETTING)
            if _ns_q is None:
                _ns_q = ((getattr(job, "result", None) or {}).get("healthCuts") or {}).get("noStock")
            if _ns_q is None:
                try:
                    _ns_q = (util.load_settings() or {}).get(NO_STOCK_SETTING)
                except Exception:
                    _ns_q = False
            _scn = len({int(c.get("scene")) for c in (scene_images or [])
                        if isinstance(c, dict) and c.get("scene") is not None})
            _sr = quality_guard_mod.source_image_report(scene_images, scene_count=_scn,
                                                        no_stock=bool(_ns_q), curiosity=_curio_q)
            q["uniqueSourceImageCount"] = int(_sr.get("uniqueSourceImageCount") or 0)
            q["repeatedSourceImageCount"] = int(_sr.get("repeatedSourceImageCount") or 0)
            q["maxConsecutiveSameSource"] = int(_sr.get("maxConsecutiveSameSource") or 0)
            q["sourceImageCutCount"] = int(_sr.get("sourceImageCutCount") or 0)
            q["sourceImageSceneCount"] = int(_sr.get("sourceImageSceneCount") or 0)
            q["sceneCount"] = int(_sr.get("sceneCount") or _scn)
            q["sourceSceneCoverage"] = float(_sr.get("sourceSceneCoverage") or 0.0)
            q["sourceImageBlocked"] = bool(_sr.get("blocked"))
            q["sourceImageReasons"] = list(_sr.get("reasons") or [])
            q["sourceImageRepeats"] = list(_sr.get("repeats") or [])
            q["perceptualDuplicateCount"] = int(_sr.get("perceptualDuplicateCount") or 0)
            q["perceptualPairs"] = list(_sr.get("perceptualPairs") or [])
            q["graphicSceneCount"] = int(_sr.get("graphicSceneCount") or 0)
            q["visualSceneCount"] = int(_sr.get("visualSceneCount") or 0)
            q["visualSceneCoverage"] = float(_sr.get("visualSceneCoverage") or 0.0)
            if q["perceptualDuplicateCount"] > 0:
                job.log("[자동 문지기] 지각 해시(dHash·aHash) 유사 그림 %d컷 — 컷 %s"
                        % (q["perceptualDuplicateCount"],
                           ", ".join(str(x.get("cut")) for x in q["perceptualPairs"][:8]) or "?"))
            if _sr.get("blocked"):
                q["ok"] = False
                msg = ("[자동 문지기] 원본 그림 반복 — " + " · ".join(_sr.get("reasons") or [])
                       + " — 업로드를 중단합니다")
                q["warnings"].append(msg)
                job.log(msg)
            else:
                job.log("원본 그림 반복 가드 통과: " + str(_sr.get("line") or ""))
            # ============================================== v2.3.72 — 엄격한 업로드 차단 게이트
            #   그림 있는 장면 < 80% · 단색 글자 카드 > 15% · 연속 유사 구도 ≥ 2컷 · 후반 30% 커버리지 < 75%
            if _curio_q and bool(_ns_q):
                _st = quality_guard_mod.strict_visual_report(scene_images, scene_count=_scn)
                q["pictureSceneCount"] = int(_st.get("pictureSceneCount") or 0)
                q["pictureSceneRatio"] = float(_st.get("pictureSceneRatio") or 0.0)
                q["blankCardCuts"] = int(_st.get("blankCardCuts") or 0)
                q["blankCardRatio"] = float(_st.get("blankCardRatio") or 0.0)
                q["similarRunMax"] = int(_st.get("similarRunMax") or 0)
                q["similarPairs"] = list(_st.get("similarPairs") or [])
                q["tail30Coverage"] = float(_st.get("tail30Coverage") or 0.0)
                q["strictGateBlocked"] = bool(_st.get("blocked"))
                q["strictGateReasons"] = list(_st.get("reasons") or [])
                if _st.get("blocked"):
                    q["ok"] = False
                    _smsg = ("[엄격 품질 게이트] " + " · ".join(_st.get("reasons") or [])
                             + " — 업로드를 차단합니다")
                    q["warnings"].append(_smsg)
                    job.log(_smsg)
                else:
                    job.log("엄격 품질 게이트 통과: " + str(_st.get("line") or ""))
        except Exception as ex:
            job.log("원본 그림 반복 점검을 건너뜁니다: %s" % str(ex)[:100])
    # ============================================================== v2.3.90 — 🧮 시각 다양성 게이트
    #   글자 한 자만 다른 동일 레이아웃 카드를 '고유 그림'으로 세지 않고, 화면에 보이는 것 기준으로
    #   realPhotoCount · chartCount · textCardCount · textCardRatio · maxConsecutiveSameLayout 를 센다.
    #   textCardRatio > 0.25 또는 머니체크/오디오북인데 realPhotoCount < 10(오디오북 고유 15장) 이면 차단.
    try:
        _is_health_q = bool(story_mod.is_health(qmode))
        _q_ab_gate = bool(story_mod.is_story(qmode) and _ab_q)
        if _is_health_q or _q_ab_gate:
            _q_ch_q = str(_q_jb.get("channelId") or "")
            _q_pre_q = str(_q_jb.get("preset") or _q_jb.get("storyPreset") or "")
            _q_fmt_q = formats_mod.detect(qmode, _q_pre_q, str(_q_jb.get("axis") or ""),
                                          _q_ch_q, "", "")
            # v2.3.90 — 오디오북 게이트는 실제 오디오북 컷 기록(audiobookRole)이 있을 때만 (단순 시험 기록 제외)
            _has_aud_rec = any(isinstance(_r, dict) and _r.get("audiobookRole")
                               for _r in (scene_images or []))
            _vd = quality_guard_mod.visual_diversity_report(
                scene_images, fmt=_q_fmt_q, audiobook=bool(_q_ab_gate and _has_aud_rec),
                moneycheck=bool(formats_mod.is_moneycheck(_q_fmt_q)))
            q["realPhotoCount"] = int(_vd.get("realPhotoCount") or 0)
            q["realPhotoUniqueCount"] = int(_vd.get("realPhotoUniqueCount") or 0)
            q["chartCount"] = int(_vd.get("chartCount") or 0)
            q["textCardCount"] = int(_vd.get("textCardCount") or 0)
            q["textCardRatio"] = float(_vd.get("textCardRatio") or 0.0)
            q["maxConsecutiveSameLayout"] = int(_vd.get("maxConsecutiveSameLayout") or 0)
            q["maxConsecutiveTextCard"] = int(_vd.get("maxConsecutiveTextCard") or 0)
            q["visualDiversityLine"] = str(_vd.get("line") or "")
            q["visualDiversityWarnings"] = list(_vd.get("warnings") or [])
            q["visualDiversity"] = _vd
            job.log("[시각 다양성] " + str(_vd.get("line") or ""))
            for _vw in (_vd.get("warnings") or []):
                job.log("[시각 다양성 주의] " + str(_vw))
            if _vd.get("blocked"):
                q["ok"] = False
                _vmsg = ("[시각 다양성 차단] " + " · ".join(_vd.get("reasons") or [])
                         + " — 업로드를 차단합니다")
                q["warnings"].append(_vmsg)
                if not q.get("uploadBlocked"):
                    q["uploadBlocked"] = _vmsg
                job.log(_vmsg)
    except Exception as ex:
        job.log("시각 다양성 점검을 건너뛰었습니다: %s" % str(ex)[:100])
    return q


def _share_later(job, upload=None, log=None):
    """v2.3.2 — 완성본 검수 패키지를 로이에게 배달한다 (별도 스레드 · 실패해도 제작은 그대로).

    배달 갈래: 원드라이브·구글드라이브 동기화 폴더(설정 0) → GitHub cmd 브랜치(토큰 있으면)
             → 그래도 안 되면 이 PC `영상/<편>/검수/패키지` 에 남는다.
    """
    try:
        s = util.load_settings()
        if not s.get("shareVideo", True):
            return None
        result = dict(job.result or {})
        result["folder"] = result.get("folder") or job.folder or ""
        return share_mod.finish_async(result=result, upload=upload,
                                      logs=list(job.logs or []),
                                      log=log or job.log, folder=result["folder"],
                                      force_github=True)
    except Exception as ex:
        try:
            job.log("검수 배달 준비 실패: %s" % str(ex)[:120])
        except Exception:
            pass
        return None


def _yt_wait(state):
    try:
        yt_mod.wait_connect(state, log=lambda m: print("[유튜브] " + str(m), flush=True),
                            timeout=300)
    except Exception as ex:
        print("[유튜브] 연결 실패: %s" % str(ex)[:200], flush=True)


def plan_slim(plan, scenes):
    out = []
    for i, s in enumerate(scenes):
        h = ""
        if i < len(plan.get("scenes", [])):
            h = plan["scenes"][i].get("heading", "")
        out.append({"heading": h, "keyword_ko": s.get("keyword_ko", ""),
                    "keyword_en": s.get("keyword_en", ""), "chars": len(s["text"])})
    return out


def _reuse_images(folder, n):
    d = os.path.join(folder, "images")
    if not os.path.isdir(d):
        return None
    files = sorted([f for f in os.listdir(d) if re.match(r"scene_\d+\.jpg$", f)])
    if len(files) != n:
        return None
    meta = util.read_json(os.path.join(d, "출처.json"), []) or []
    out = []
    for i, f in enumerate(files):
        m = meta[i] if i < len(meta) else {}
        out.append({"path": os.path.join(d, f), "credit": m.get("credit", ""),
                    "license": m.get("license", ""), "title": m.get("file", f),
                    "page": m.get("page", ""), "source": m.get("source", ""),
                    "year": m.get("year") or 0, "colorized": bool(m.get("colorized")),
                    "method": m.get("method", ""), "period": bool(m.get("period")),
                    "sweep": float(m.get("sweep") or 0)})
    return out


def _default_hashtags(mode, preset="", topic="", channel=""):
    """설명란 해시태그 기본값 — 모드에 맞게."""
    return story_mod.hashtags(mode, preset, topic=topic, channel=channel)


def _make_meta(s, plan, scenes, data, minutes, mode="", preset="", axis="", channel=None):
    mode = story_mod.normalize_mode(mode or plan.get("mode"))
    # v2.3.45 — 채널 표시명·핸들·주제를 문구·설명란에 동적으로
    _topic_txt = str(plan.get("title") or "").strip()
    _ch_name = _channel_display_name(s, channel) if story_mod.is_health(mode) else ""
    _ch_handle = str((channel or {}).get("handle") or "").strip() if isinstance(channel, dict) else ""
    if not _ch_handle and _ch_name == health_mod.DEFAULT_CHANNEL_NAME:
        _ch_handle = health_mod.CHANNEL_HANDLE

    def _finish(out):
        """v2.3.41 — 알고보면 TV(health) 메타 마무리: 헬마드 고정댓글 체크표 + CTR 3안 + 안전 가드 + 제휴 슬롯."""
        if not story_mod.is_health(mode):
            # v2.3.77 — story 모드에도 CTR 썸네일 공식(3~5단어 압축 카피 + 노란/흰 고대비) 적용 ·
            #   인생사연 라디오(senior)는 시청자 공감 질문 1줄을 설명란·첫 댓글용으로 박는다
            if story_mod.is_story(mode):
                out["preset"] = str(preset or "")
                out["topic"] = _topic_txt
                try:
                    _tl = thumb_mod.compact_ctr_lines(out.get("thumbnail_lines") or [],
                                                      title=_topic_txt, limit=2)
                    if _tl:
                        out["thumbnail_lines"] = _tl
                    _al = thumb_mod.compact_ctr_lines(out.get("thumbnail_alt_lines") or [],
                                                      title=_topic_txt, limit=2)
                    if _al:
                        out["thumbnail_alt_lines"] = _al
                    out["ctrThumbnailLines"] = [
                        {"text": t, "words": len(t.split()), "tone": "bright_high_contrast"}
                        for t in (out.get("thumbnail_lines") or [])[:3]]
                    out["ctrFormula"] = "v2.3.74-extraBold-yellow-white-thick-outline-shadow"
                except Exception:
                    pass
                if story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET:
                    try:
                        _q = story_mod.ending_question(scenes)
                        _chn = str((channel or {}).get("name") or "").strip() if isinstance(channel, dict) else ""
                        out["viewerQuestion"] = _q
                        out["pinned_comment"] = story_mod.senior_pinned_comment(_q)
                        out["channelName"] = _chn or story_mod.SENIOR_CHANNEL_NAME
                        out["channelId"] = str((channel or {}).get("id") or "") if isinstance(channel, dict) else ""
                        out["topic"] = _topic_txt
                        out["preset"] = str(preset or "")
                    except Exception:
                        pass
                # v2.3.78 — 현대 사연 메타에서 과거·시대극 오염 제거(제목·해시태그·카피·고정댓글)
                out = _clean_senior_meta(out, plan, scenes, preset)
            return out
        out["channelName"] = _ch_name
        out["channelId"] = str((channel or {}).get("id") or "") if isinstance(channel, dict) else ""
        out["topic"] = _topic_txt
        out["preset"] = str(preset or "")          # v2.3.50 — 설명란 고지·공지 분기용
        _is_cur = curiosity_mod.is_curiosity_preset(preset)
        try:
            if _is_cur:
                # v2.3.50 — 일상·도시 원리: '의학 고지·금융 고지'가 아닌 공개 자료·예시 수치 기준 안내
                out = helmand_mod.finalize_meta(out, plan, scenes, axis="home")
                out["factCheckNote"] = curiosity_mod.factcheck_note()
                out["ctrTitles"] = []
                out["ctrThumbnailLines"] = []
            else:
                out = helmand_mod.finalize_meta(out, plan, scenes, axis=axis or "health")
                out = mon_mod.apply_ctr(out, plan, scenes, axis=axis or "health", channel=_ch_name)
            g = mon_mod.guard_meta(out, extra_texts=[plan.get("hook") or "", plan.get("title") or ""])
            out = g["meta"]
            out["safetyReport"] = g["report"]
            out["pinned_comment"] = mon_mod.pinned_with_slot(out.get("pinned_comment") or "", s)
        except Exception:
            pass
        # v2.3.74 — ① 고클릭(CTR) 썸네일 공식: 3~5단어 임팩트 카피로 압축 (Pretendard ExtraBold 고대비 렌더)
        try:
            if story_mod.is_health(mode):
                _tl = thumb_mod.compact_ctr_lines(out.get("thumbnail_lines") or [],
                                                  title=_topic_txt, limit=2)
                if _tl:
                    out["thumbnail_lines"] = _tl
                _al = thumb_mod.compact_ctr_lines(out.get("thumbnail_alt_lines") or [],
                                                  title=_topic_txt, limit=2)
                if _al:
                    out["thumbnail_alt_lines"] = _al
                _ct = list(out.get("ctrThumbnailLines") or [])
                if _ct:
                    _new = []
                    for _c in _ct:
                        if not isinstance(_c, dict):
                            _new.append(_c)
                            continue
                        _t = thumb_mod._compact_ctr_one(_c.get("text") or "",
                                                        thumb_mod.CTR_MAX_WORDS) or str(_c.get("text") or "")
                        _new.append(dict(_c, text=_t, words=len(_t.split())))
                    out["ctrThumbnailLines"] = _new if len(_new) == len(_ct) else _ct
                else:
                    out["ctrThumbnailLines"] = [
                        {"text": t, "words": len(t.split()), "tone": "bright_high_contrast"}
                        for t in (out.get("thumbnail_lines") or [])[:3]]
        except Exception:
            pass
        # v2.3.45 — 다른 채널 이름(알고보면 TV·건강창고)이 머니체크 TV 문구·설명란·태그에 섞이지 않게 정리
        if _ch_name and _ch_name != health_mod.DEFAULT_CHANNEL_NAME:
            bad = (health_mod.DEFAULT_CHANNEL_NAME, "@algobomyeon_tv", "알고보면", "건강창고")

            def _sw(v):
                t = str(v or "")
                for w in bad:
                    t = t.replace(w, _ch_name)
                return t

            for k in ("description", "pinned_comment", "factCheckNote"):
                if out.get(k):
                    out[k] = _sw(out[k])
            for k in ("titles", "thumbnail_lines", "thumbnail_alt_lines", "references", "keywords"):
                if isinstance(out.get(k), list):
                    out[k] = [_sw(x) for x in out[k]]
            for k in ("thumbnail_tag", "thumbnail_subject", "playlist"):
                if out.get(k):
                    out[k] = _sw(out[k])
            if isinstance(out.get("hashtags"), list):
                hs = [h for h in out["hashtags"] if not any(b in str(h) for b in bad)]
                ch_tag = "#" + _ch_name.replace(" ", "")
                if ch_tag not in hs:
                    hs = [ch_tag] + hs
                out["hashtags"] = hs[:5]
            if isinstance(out.get("tags"), list):
                out["tags"] = [t for t in out["tags"] if not any(b in str(t) for b in bad)]
        # v2.3.57 — ⑤ 제목·썸네일 A/B 후보 3세트 (검수 패키지에 후보 3개 정리)
        try:
            out["abSets"] = mon_mod.ab_sets(out, plan=plan if isinstance(plan, dict) else None,
                                             scenes=scenes, axis=axis or "health", channel=_ch_name)
        except Exception:
            out["abSets"] = []
        return out

    preset = story_mod.normalize_preset(preset or plan.get("preset"), mode)
    try:
        g = _script_gemini(s, log=lambda *_: None)
        body = "\n".join(x["text"] for x in scenes)[:9000]
        cat = plan.get("category") or topics_mod.detect_category(plan.get("title", ""))
        _senior_meta = bool(story_mod.is_story(mode)
                            and story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET)
        tone = "" if _senior_meta else (("\n" + topics_mod.category_tone(cat) + "\n")
                                         if topics_mod.category_tone(cat) else "")
        _story_kind = "현대 인생사연" if _senior_meta else "실화 스토리"
        kind = ("스틱맨 비교·설명" if story_mod.is_stickman(mode)
                else (_story_kind if story_mod.is_story(mode)
                      else ("수면 낭독" if story_mod.is_sleep(mode)
                            else ("랭킹·비교 차트" if story_mod.is_chart(mode)
                                  else ("인포그래픽 다큐" if story_mod.is_infographic(mode)
                                        else ("일상·도시 원리" if (story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset))
                                              else ("건강 정보 도표" if story_mod.is_health(mode)
                                                    else ("교양·철학 만화 정리" if story_mod.is_essay(mode)
                                                          else "역사 다큐"))))))))
        _hash_ex = ("#인생사연", "#시니어", "#가족이야기") if _senior_meta else ("#역사", "#다큐", "#미스터리")
        _tag_ex = ("예: '퇴직금 2억', '아내가 쓰러진 날'" if _senior_meta
                   else "예: '임꺽정 10권을 30분에', '3만 대군을 막은 12척'")
        _subj_ex = ("예: '68세 아버지 · 퇴직금 2억'" if _senior_meta
                    else "예: '홍명희 「임꺽정」', '이순신 · 명량 1597'")
        _curio = bool(story_mod.is_health(mode) and curiosity_mod.is_curiosity_preset(preset))
        ref_schema = ""
        if story_mod.is_infographic(mode) or story_mod.is_health(mode) or story_mod.is_essay(mode):
            # v2.3.28 — 설명란 '📚 참고 근거자료 / 키워드'용 실제 문헌·사료명
            # v2.3.29 — 건강창고도 같은 구조화 설명란(타임스탬프·참고 근거·사진 출처)
            ref_schema = (",\n \"references\": [\"대본에 인용된 실제 문헌·사료·통계·연구 출처 이름 (예: 『삼국사기』, 기상청 2024 통계). "
                          "대본에 없는 것을 지어내지 않는다. 없으면 빈 배열\"]")
        prompt = f"""{kind} 유튜브 영상의 조회수를 높이는 업로드 세트를 만든다.
[제목(가제)] {plan["title"]}
[길이] 약 {minutes}분
[대본 앞부분]
{body}
{tone}
[출력] JSON만.
{{"titles": ["메인 제목 + 대체 제목 3개, 총 4개. 각 32자 이내. 낚시 금지, 사실에 근거"],
 "thumbnail_lines": ["썸네일용 굵은 카피 2~3줄. 각 10자 이내, 강렬하게. 3~5어절로 끊는다"],
 "thumbnail_alt_lines": ["결이 다른 대체 썸네일 카피 2~3줄. 각 10자 이내"],
 "thumbnail_tag": "썸네일 왼쪽 위작은 서브 태그 한 줄 — 분량·범위의 약속. 26자 이내. {_tag_ex}. 숫자가 들어가면 더 좋다",
 "thumbnail_subject": "썸네일 왼쪽 아래 테두리 박스에 넣을 인물·작품·사건 이름. 26자 이내. {_subj_ex}",
 "description": "설명란 3~5문장. 첫 문장은 핵심 사실로 시작. 마지막에 구독·댓글 유도 한 문장.",
 "hashtags": ["{_hash_ex[0]}", "{_hash_ex[1]}", "{_hash_ex[2]}"],
 "tags": ["유튜브 검색 태그 10개. 실제로 검색할 법한 명사형 키워드, 15자 이내, # 없이"],
 "playlist": "이 영상을 넣으면 좋은 재생목록 이름 (12자 이내)",
 "pinned_comment": "고정 댓글 초안 2~3문장. 시청자에게 질문을 던져 댓글을 유도"{ref_schema}}}
{story_mod.alt_title_hint(mode, preset=preset)}
{story_mod.thumbnail_hint(mode, topic=_topic_txt, channel=_ch_name, handle=_ch_handle, preset=preset)}
{story_mod.meta_extra(mode, preset, topic=_topic_txt, channel=_ch_name, handle=_ch_handle)}
- hashtags는 3~5개. 이 영상에서 실제로 검색될 핵심어로.
"""
        d = script_mod._extract_json(g.generate(prompt, max_tokens=4096, temperature=0.9, json_mode=True))
        titles = [topics_mod.guard_title(t, 60, fallback=plan["title"])
                  for t in d.get("titles", []) if str(t).strip()][:4]
        if plan["title"] not in titles:
            titles = [plan["title"]] + titles[:3]
        if _curio:
            # v2.3.50 — 메인 제목은 '숫자 + 질문' 공식을 반드시 지킨다
            titles = [curiosity_mod.guard_title(titles[0], plan["title"])] + [x for x in titles[1:] if x]
        hashtags = [h.strip() for h in d.get("hashtags", []) if str(h).strip()]
        if not hashtags:
            hashtags = _default_hashtags(mode, preset, topic=_topic_txt, channel=_ch_name)
        _line_limit = 16 if _curio else 12
        lines = topics_mod.guard_lines(d.get("thumbnail_lines", []), limit=_line_limit,
                                       count=2 if (story_mod.is_story(mode) or story_mod.is_stickman(mode)
                                                   or story_mod.is_sleep(mode) or story_mod.is_chart(mode)
                                                   or story_mod.is_infographic(mode)
                                                   or story_mod.is_health(mode)
                                                   or story_mod.is_essay(mode)) else 3)
        alt = topics_mod.guard_lines(d.get("thumbnail_alt_lines", []), limit=_line_limit,
                                     count=2 if (story_mod.is_story(mode) or story_mod.is_stickman(mode)
                                                 or story_mod.is_sleep(mode) or story_mod.is_chart(mode)
                                                 or story_mod.is_infographic(mode)
                                                 or story_mod.is_health(mode)
                                                 or story_mod.is_essay(mode)) else 3)
        if not lines:
            # v2.3.3 — 메타 JSON이 잘려 문구가 비면 그 편 제목·훅에서 뽑는다("역사의 반전" 금지)
            lines = thumb_mod.fallback_lines(plan.get("title") or "", plan.get("hook") or "")
        if not alt:
            alt = thumb_mod.fallback_lines(plan.get("hook") or "", plan.get("title") or "",
                                           width=12)
        # v2.3.17 — 「만물상」 구도의 서브 태그·하단 박스 문구 (없으면 제목에서 만든다)
        tag = topics_mod.guard_text(d.get("thumbnail_tag") or "", 26)
        subject = topics_mod.guard_text(d.get("thumbnail_subject") or "", 26)
        tag, lines, subject = thumb_mod.doc_copy(lines, title=plan.get("title") or "",
                                                 hook=plan.get("hook") or "", tag=tag,
                                                 subject=subject, minutes=minutes)
        if story_mod.is_health(mode):
            # v2.3.45 — 비운동 주제: 운동 상투어·채널명 오염 제거 · A vs B 비교 키워드 보장
            # v2.3.50 — 일상·도시 원리: '큰 숫자 + 핵심어' 2줄 + 질문 2줄
            lines, alt, tag, subject = health_mod.clean_thumbnail_copy(
                lines, alt, tag, subject, topic=_topic_txt, title=plan.get("title") or "",
                channel_name=_ch_name, preset=preset)
        tags = [t.strip().lstrip("#") for t in d.get("tags", []) if str(t).strip()][:10]
        refs = []
        kws = []
        if story_mod.is_infographic(mode) or story_mod.is_health(mode) or story_mod.is_essay(mode):
            refs = [str(x).strip() for x in (d.get("references") or []) if str(x or "").strip()][:8]
            seen_kw = set()
            for sc in (scenes or []):
                for kw in re.split(r"[,\s]+", str((sc or {}).get("keyword_ko") or "")):
                    kw = kw.strip()
                    if kw and kw not in seen_kw:
                        seen_kw.add(kw)
                        kws.append(kw)
            for h in hashtags:
                kw = str(h or "").lstrip("#").strip()
                if kw and kw not in seen_kw:
                    seen_kw.add(kw)
                    kws.append(kw)
        return _finish({
            "titles": titles or [plan["title"]],
            "thumbnail_lines": lines,
            "thumbnail_alt_lines": alt,
            "thumbnail_tag": tag,
            "thumbnail_subject": subject,
            "description": str(d.get("description") or "").strip(),
            "hashtags": hashtags[:5],
            "tags": tags,
            "references": refs,
            "keywords": kws[:14],
            "playlist": str(d.get("playlist") or "").strip(),
            "pinned_comment": str(d.get("pinned_comment") or "").strip(),
        })
    except Exception:
        first = scenes[0]["text"][:150] if scenes else ""
        tone = topics_mod.category_tone(plan.get("category") or "")
        tag, lines, subject = thumb_mod.doc_copy(
            [], title=plan.get("title") or "", hook=plan.get("hook") or "", minutes=minutes)
        _alt_fb = []
        if story_mod.is_health(mode):
            lines, _alt_fb, tag, subject = health_mod.clean_thumbnail_copy(
                lines, [], tag, subject, topic=_topic_txt, title=plan.get("title") or "",
                channel_name=_ch_name, preset=preset)
        return _finish({"titles": [plan["title"]],
                        "thumbnail_lines": lines,
                        "thumbnail_alt_lines": _alt_fb if story_mod.is_health(mode) else [],
                        "thumbnail_tag": tag,
                        "thumbnail_subject": subject,
                        "description": first,
                        "hashtags": _default_hashtags(mode, preset, topic=_topic_txt, channel=_ch_name),
                        "tags": [", ".join(plan["title"].split())],
                        "references": [], "keywords": [],
                        "playlist": story_mod.playlist(mode, preset, topic=_topic_txt, channel=_ch_name),
                        "pinned_comment": "여러분의 생각은 어떠신가요?"})


def _pick_thumb_source(scene_images, scenes, settings=None, log=None):
    """썸네일 배경 1장 — v2.3.9부터는 '사람 얼굴 없는 깔끔한 대표 장면'을 고른다.

    썸네일은 1280×720으로 크게 보여서, 그림 속 작은 AI 얼굴이 확대되면 뭉개짐이 그대로 드러난다.
    engine/thumbnail.pick_background 가 ①넓은 풍경·건축·유적·유물·군중 원경 ②가로형·선명도
    ③무료 Gemini 검수(얼굴 뭉개짐 컷 제외) 순으로 고른다. 실패하면 예전 방식(큰 가로 사진).
    """
    try:
        reviewer = None
        st = settings or {}
        if st.get("imageReview") is not False:
            from engine import review as review_mod
            reviewer = review_mod.make_reviewer(st, log=log or (lambda *_: None))
        path = thumb_mod.pick_background(scene_images, scenes, settings=st,
                                         reviewer=reviewer, log=log)
        if path:
            if log:
                log("썸네일 배경: 얼굴 클로즈업을 뺀 넓은 장면으로 골랐습니다")
            return path
    except Exception as ex:
        if log:
            log("썸네일 배경을 새 방식으로 고르지 못해 예전 방식으로: %s" % str(ex)[:80])
    best, best_score = None, -1
    for i, im in enumerate(scene_images[:18]):
        try:
            from PIL import Image
            with Image.open(im["path"]) as p:
                w, h = p.size
            score = w * (1.6 if w > h else 0.8) - i * 1500
            if score > best_score:
                best, best_score = im["path"], score
        except Exception:
            continue
    return best or (scene_images[0]["path"] if scene_images else "")


def _chapters(scene_plan, plan, scenes, every=None, target=8):
    """설명란 타임스탬프 목차 — 0:00부터 실제 장면 길이로 계산한다.

    v2.3.4 — 레퍼런스(글로비TV「창경궁」 · 4분 8초에 7~9챕터)에 맞춰 챕터를 촘촘하게 한다.
      전에는 every=120초 고정이라 5분 영상이 2~3챕터뿐이었다.
      지금은 영상 길이/8(최소 30초·최대 120초) 간격으로 잡아 대개 7~9챕터가 된다.
    · 챕터 이름은 가능하면 '1418년 · 수강궁'처럼 연도를 앞세운다(script.chapter_label).
    · 'scene' 에 그 챕터가 시작되는 장면 번호를 담아 화면 챕터 자막(subtitle.chapter_card)에 쓴다.
    """
    rows = list(plan.get("scenes") or [])
    heads = []
    for i in range(len(scene_plan)):
        h = ""
        if i < len(rows):
            h = (rows[i] or {}).get("heading") or ""
        heads.append(h)
    total = sum(max(0.0, sc["duration"] - video_mod.XFADE) for sc in scene_plan)
    first = heads[0] if heads and heads[0] else "오프닝"
    first_label = script_mod.chapter_label(first, (scenes[0] if scenes else {}).get("text") or "")
    out = [{"t": 0, "label": first_label, "scene": 0,
            "sub": places_mod.modern_note(first_label, first)}]
    if every is None:
        every = max(30.0, min(120.0, (total / float(max(1, target))) if total else 120.0))
    acc, last = 0.0, 0.0
    bounds = []
    for i, sc in enumerate(scene_plan):
        acc += max(0.0, sc["duration"] - video_mod.XFADE)
        head = heads[i] if i < len(heads) else ""
        bounds.append((acc, head, i))
        if acc - last >= every and head and acc - last >= 25:
            label = script_mod.chapter_label(head, (scenes[i] if i < len(scenes) else {}).get("text") or "")
            out.append({"t": int(acc), "label": label, "scene": i,
                        "sub": places_mod.modern_note(label, head)})
            last = acc
    # 유튜브 목차는 3개 이상이어야 한다 — 모자라면 균등 간격으로 채운다
    if total >= 240 and len(out) < 3:
        for frac in (0.35, 0.7):
            t = total * frac
            best = min(bounds, key=lambda b: abs(b[0] - t))
            if best[1] and all(abs(int(best[0]) - c["t"]) >= 30 for c in out):
                out.append({"t": int(best[0]),
                            "label": script_mod.chapter_label(best[1], ""),
                            "scene": best[2],
                            "sub": places_mod.modern_note(best[1])})
    out = sorted({c["t"]: c for c in out}.values(), key=lambda c: c["t"])
    return out


def _chapter_cues(chapters, scene_plan, folder, log=print, w=1920, h=1080):
    """챕터 제목을 화면 왼쪽 아래 다큐 자막으로 얹기 — {장면 번호: [{png,start,end,fade}]}.

    장면 그림을 굽는 순간에 같이 얹는다(영상을 다시 인코딩하지 않는다).
    """
    rows = []
    for c in chapters or []:
        idx = int(c.get("scene") or 0)
        if idx < 0 or idx >= len(scene_plan):
            continue
        rows.append({"label": c.get("label") or "", "scene": idx,
                     "sub": c.get("sub") or "",
                     "duration": float(scene_plan[idx].get("duration") or 0.0)})
    if not rows:
        return {}
    out = sub_mod.render_chapter_cards(rows, os.path.join(folder, "챕터"), w=w, h=h)
    if out:
        log("챕터 카드 %d장을 화면 왼쪽 아래에 얹습니다 (%s)" % (len(out),
                                               " · ".join(str(c.get("label")) for c in chapters[:3]) + (" …" if len(chapters) > 3 else "")))
    return out


def _credit_cues(scene_images, scene_plan, folder, log=print, w=1920, h=1080):
    """실제 옛 사진을 쓴 장면의 우하단 사진 출처 크레딧 — {장면 번호: [{png,start,end,fade,x,y}]}."""
    rows = []
    for i, im in enumerate(scene_images or []):
        if (im or {}).get("source") != "archive":
            continue
        if i >= len(scene_plan):
            break
        text = archive_mod.credit_line(im)
        if not text:
            continue
        rows.append({"text": text, "scene": i,
                     "duration": float(scene_plan[i].get("duration") or 0.0)})
    if not rows:
        return {}
    out = sub_mod.render_credit_cards(rows, os.path.join(folder, "사진출처"), w=w, h=h)
    if out:
        log("사진 출처 크레딧 %d개를 화면 오른쪽 아래에 얹습니다 (%s%s)"
            % (len(rows), rows[0]["text"], " …" if len(rows) > 1 else ""))
    return out


def _ts(sec):
    return "%02d:%02d" % (int(sec) // 60, int(sec) % 60)


def _ad_breaks(scene_plan, dur, xfade=0.8):
    """8분 이상 영상: 중간광고 넣기 좋은 장면 전환 시점."""
    if dur < 480:
        return []
    bounds = []
    acc = 0.0
    for sc in scene_plan:
        acc += sc["duration"] - float(xfade)
        bounds.append(acc)
    targets = [dur * f for f in (0.22, 0.45, 0.68, 0.88)]
    out = []
    for t in targets:
        best = min(bounds, key=lambda b: abs(b - t))
        if all(abs(best - x) >= 60 for x in out) and 30 < best < dur - 30:
            out.append(round(best))
    return sorted(out)


def _stock_credit_line(scene_images):
    """v2.3.88 — 시니어 사연 실사 스톡 사진의 제공처 한 줄(설명란용)."""
    names = {"pixabay": "Pixabay", "pexels": "Pexels", "unsplash": "Unsplash",
             "openverse": "Openverse", "wikimedia": "Wikimedia Commons"}
    found = []
    for im in (scene_images or []):
        if not isinstance(im, dict) or not im.get("stock"):
            continue
        src = str(im.get("source") or "").strip().lower()
        nm = names.get(src, src.title() or "무료 스톡")
        if nm and nm not in found:
            found.append(nm)
    if not found:
        return ""
    return " · ".join(found) + " (무료 실사 스톡 사진)"


def _credits(scene_images):
    seen, out = set(), []
    for im in scene_images:
        if im.get("source") in ("ai", "stickman", "placeholder", "sleep_bg", "chart", "health", "infographic",
                                "essay_local", "essay_hf", "essay_art", "essay_stock", "essay_card",
                                "pixabay", "pexels", "unsplash", "openverse") or im.get("stock"):
            # v2.3.88 — 시니어 사연 실사 스톡 사진은 '■ 사진 출처' 블록이 아니라 한 줄 출처로 따로 적는다
            continue
        t = (im.get("title") or "").replace("File:", "").strip()
        if not t or t in seen:
            continue
        seen.add(t)
        out.append({"file": t, "artist": im.get("credit") or "", "license": im.get("license") or "",
                    "page": im.get("page") or "", "year": im.get("year") or 0,
                    "colorized": bool(im.get("colorized")), "period": bool(im.get("period"))})
    return out


AI_NOTICE = ("[안내] 본 영상 속 장면은 AI로 재현한 이미지·영상이며, "
             "기록·줄거리를 바탕으로 재구성한 해설 영상입니다.")


def _notice_grams(text):
    """v2.3.76 — 안내 문구 비교용 2글자 묶음 집합(기호·공백 제거)."""
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", str(text or "")).lower()
    return {t[i:i + 2] for i in range(max(0, len(t) - 1))}


def _dedupe_notices(blocks):
    """v2.3.76 — 설명란 안내·면책 블록 중복 제거 — 앞 안내에 이미 담긴 문구는 다시 넣지 않는다."""
    kept, seen = [], []
    for blk in blocks or []:
        text, head = (blk if isinstance(blk, (list, tuple)) else (blk, ""))
        text = str(text or "").strip()
        if not text:
            continue
        g = _notice_grams(text)
        if g and any(len(g & sg) / float(len(g)) >= 0.55 for sg in seen):
            continue
        kept.append((text, str(head or "")))
        seen.append(g)
    return kept


def _story_source_matches(page, meta):
    """v2.3.79 — 현대 인생사연 설명란 '참고 자료'에 주제와 무관한 위키 문서가 붙지 않게 거른다.

    자료 제목의 한국어 2글자 묶음(또는 4글자 이상 영문 단어)이 제목·주제·해시태그·태그 안에
    실제로 들어 있을 때만 남긴다. 예: '정년퇴직' 은 제목의 '퇴직금' 과 '퇴직' 이 겹쳐 남고,
    'BrandNew Music'·'선덕여왕' 은 겹치는 말이 없어 빠진다.
    """
    page = page or {}
    title = re.sub(r"\s+", " ", str(page.get("title") or "")).strip()
    if not title:
        return False
    meta = meta or {}
    ref = " ".join([str(meta.get("topic") or ""), str(meta.get("title") or ""),
                    " ".join(str(x).lstrip("#") for x in (meta.get("hashtags") or [])),
                    " ".join(str(x) for x in (meta.get("tags") or []))])
    ref_n = re.sub(r"[\s\W_]+", "", ref).lower()
    if not ref_n:
        return False
    for tok in re.findall(r"[A-Za-z]{4,}", title):
        if tok.lower() in ref_n:
            return True
    ko = re.sub(r"[^가-힣]", "", title)
    for i in range(max(0, len(ko) - 1)):
        if ko[i:i + 2] in ref_n:
            return True
    return False


def _description_text(meta, chapters, data, credits=None, mode=""):
    """유튜브 설명란(후킹 + AI 안내 + 챕터 타임스탬프 + 자료 + 해시태그 + 이미지 출처)."""
    _chn = str((meta or {}).get("channelName") or "").strip() or None
    _tp = str((meta or {}).get("topic") or "").strip()
    _ps = str((meta or {}).get("preset") or "").strip()      # v2.3.50 — 일상·도시 원리 분기
    desc = [meta.get("description", "").strip(), ""]
    # v2.3.76 — 설명란 [안내]·면책 문구 중복 정리: 같은 안내(예: AI 표시 3줄)는 한 번만
    _nblocks = [(n, "") for n in (story_mod.notices(mode, channel=_chn, topic=_tp, preset=_ps) or [])]
    # v2.3.88 — story(현대 인생사연)는 옛 건강 채널 면책 문구를 넣지 않는다(이중 방어)
    if story_mod.is_story(mode):
        _nblocks = [(t, h) for (t, h) in _nblocks if not story_mod.is_health_disclaimer_text(t)]
    # v2.3.41 — 채널별 면책 안내 + 헬마드 사실 검증 기준 안내(수치 출처·연도 기준)
    if meta.get("channelDisclaimer"):
        _nblocks.append((str(meta.get("channelDisclaimer")).strip(), ""))
    if meta.get("factCheckNote"):
        _nblocks.append((str(meta.get("factCheckNote")).strip(), "■ 기준 안내"))
    _nblocks.append(((story_mod.ai_notice(mode, channel=_chn, preset=_ps) or AI_NOTICE), ""))
    for _ntext, _nhead in _dedupe_notices(_nblocks):
        if _nhead:
            desc += [_nhead, _ntext, ""]
        else:
            desc += [_ntext, ""]
    if meta.get("chartNote"):
        desc += ["■ 차트 기준", str(meta.get("chartNote")), ""]
    is_info = story_mod.is_infographic(mode) or story_mod.is_health(mode) or story_mod.is_essay(mode)
    is_health = story_mod.is_health(mode)
    is_essay = story_mod.is_essay(mode)
    srcs = [p for p in (data.get("pages") or []) if p.get("url")]
    if story_mod.is_story(mode) and not is_info:
        # v2.3.79 — 현대 인생사연은 제목·주제와 실제로 겹치는 자료만 남긴다(무관 위키 링크 제거)
        srcs = [p for p in srcs if _story_source_matches(p, meta)]
    if is_info:
        # v2.3.28 — 신비한 지식도서관식 구조화 설명란: ⏱ 타임스탬프 + 📚 참고 근거자료 / 키워드
        desc.append("⏱ 타임스탬프")
        for c in (chapters or []):
            desc.append("%s %s" % (_ts(c["t"]), c["label"]))
        desc.append("")
        desc.append("📚 참고 근거자료 / 키워드")
        refs = [str(r).strip() for r in (meta.get("references") or []) if str(r or "").strip()]
        for r in refs[:8]:
            desc.append("· " + r)
        seen = set()
        for p in srcs[:8]:
            url = str(p.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            title = str(p.get("title") or "").strip()
            site = str(p.get("site") or "").strip()
            head = (site + " · " + title) if (site and title) else (site or title or "자료")
            desc.append("· %s — %s" % (head, url))
        kws = [str(k).strip() for k in (meta.get("keywords") or []) if str(k or "").strip()]
        if not kws:
            kws = [str(t).lstrip("#").strip() for t in (meta.get("tags") or []) if str(t).strip()][:10]
        if kws:
            desc.append("· 키워드: " + ", ".join(kws[:12]))
        if is_info:
            pc = [str(x).strip() for x in (meta.get("photoCredits") or []) if str(x or "").strip()]
            if pc:
                desc.append("")
                desc.append("🖼 이미지 출처 (무료 명화·판화·실사)" if is_essay
                            else "🖼 실사 사진 출처 (합법 무료 스톡)")
                for line in pc[:12]:
                    desc.append("· " + line)
        desc.append("")
    elif chapters:
        for c in chapters:
            desc.append("%s %s" % (_ts(c["t"]), c["label"]))
        desc.append("")
    if srcs and not is_info:
        # v2.3.4 — 참고 자료를 번호·제목·주소 형식으로 정리한다(레퍼런스 영상 설명란 방식).
        desc.append("참고 자료:")
        seen = set()
        n = 0
        for p in srcs[:10]:
            url = str(p.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            n += 1
            title = str(p.get("title") or "").strip()
            site = str(p.get("site") or "").strip()
            head = (site + " · " + title) if (site and title) else (site or title or "자료")
            desc.append("%d. %s — %s" % (n, head, url))
        desc.append("")
    if meta.get("hashtags"):
        desc.append("")
        desc.append(" ".join(meta["hashtags"][:5]))
    if meta.get("stockCreditLine") and story_mod.is_story(mode):
        desc.append("")
        desc.append("사진 출처: " + str(meta.get("stockCreditLine")))
    if credits:
        # v2.3.7 — 실제 옛 사진은 저작자·라이선스·촬영 연도를 그대로 밝힌다('■ 사진 출처').
        desc.append("")
        desc.append("■ 사진 출처")
        for c in credits[:28]:
            bits = [c["file"]]
            if c.get("artist"):
                bits.append(c["artist"])
            if c.get("license"):
                bits.append(c["license"])
            if c.get("year"):
                bits.append("%d년" % int(c["year"]))
            line = "· " + " / ".join(bits)
            if c.get("page"):
                line += "\n   " + str(c["page"])
            desc.append(line)
        desc.append("사진: Wikimedia Commons (퍼블릭 도메인 · CC BY · CC BY-SA)")
        if any(c.get("colorized") for c in credits):
            desc.append("흑백 사진은 무료 AI 컬러 복원(DeOldify)으로 색을 재현했습니다 — "
                        "원본의 실제 색이 아닙니다.")
    _desc_text = "\n".join(desc).strip()
    if story_mod.is_story(mode):
        # v2.3.88 — 옛 건강 채널 문구가 어느 경로로든 섞이면 설명란에서 통째로 제거
        _desc_text = story_mod.scrub_health_disclaimer(_desc_text)
    # v2.3.57 — ⑫ 챕터 타임스탬프 자동 삽입 (설명란 00:00~ 구간이 없으면 자동으로 넣는다)
    try:
        _desc_text = mon_mod.ensure_chapter_block(_desc_text, chapters)
    except Exception:
        pass
    return _desc_text


def _write_meta_files(folder, meta, chapters, plan, data, dur, scenes, credits=None, ad_breaks=None,
                      mode="", preset="", thumbnail_b=""):
    desc_text = _description_text(meta, chapters, data, credits, mode=mode)
    text = ["■ 추천 제목 — 메인 + 대체 3개 (CTR 테스트용)"]
    for i, t in enumerate(meta.get("titles", []), 1):
        text.append("%d. %s" % (i, t))
    text += ["", "■ 썸네일 카피 A", " ".join(meta.get("thumbnail_lines") or []),
             "■ 썸네일 카피 B", " ".join(meta.get("thumbnail_alt_lines") or []),
             ("· 왼쪽 위 서브 태그: %s" % meta.get("thumbnail_tag")) if meta.get("thumbnail_tag") else "",
             ("· 왼쪽 아래 박스: %s" % meta.get("thumbnail_subject")) if meta.get("thumbnail_subject") else "",
             ("· 두 장 모두 저장됨 (썸네일.png · 썸네일_B.png) — 유튜브 스튜디오 '테스트 및 비교'에 쓰세요"
              if thumbnail_b else ""),
             "", "■ 설명란", desc_text, "",
             "■ 검색 태그(유튜브 태그칸에 붙여넣기)", ", ".join(meta.get("tags", [])), "",
             "■ 재생목록 추천", meta.get("playlist", ""), "",
             "■ 고정 댓글 초안", meta.get("pinned_comment", ""), "",
             "■ 중간광고 넣기 좋은 시점", (" , ".join(_ts(x) for x in (ad_breaks or []))
                                       or ("8분 이상 영상에서만 해당됩니다" if dur < 480 else "자동 배치 권장")), "",
             "■ 영상 정보", "길이: %d분 %02d초 · 장면 %d개 · 대본 %d자"
             % (int(dur // 60), int(dur % 60), len(scenes), sum(len(s["text"]) for s in scenes))]
    # v2.3.41 — 수익화: CTR 제목 3안 + 쇼츠→본편 유입 체크 항목
    if meta.get("ctrTitles"):
        text += ["", "■ 수익화 CTR 제목 3안"]
        for i, c in enumerate(meta.get("ctrTitles") or [], 1):
            text.append("%d. [%s] %s" % (i, (c or {}).get("type") or "", (c or {}).get("title") or ""))
    sf = meta.get("shortsFunnel") or {}
    if sf:
        text += ["", "■ 쇼츠 → 본편 유입 체크", "· 설명란 자리: " + str(sf.get("placeholder") or "{MAIN_VIDEO_URL}")]
        for x in (sf.get("checklist") or []):
            text.append("☑ " + str(x))
        text += ["", "· 쇼츠 설명란: " + str(sf.get("description") or "").replace("\n", " / "), ""]
    # v2.3.74 — 본편 링크 유도 쇼츠 고정댓글 초안 1줄 (업로드 직후 자동 등록 · 실패 시 이 파일 보존)
    _shorts_draft = shorts_hook_mod.pinned_comment_draft("", plan.get("title") or "")
    text += ["■ 쇼츠 고정댓글 초안 (본편 링크 유도 · 업로드 직후 자동 등록 · 고정은 스튜디오에서 1번)",
             _shorts_draft, ""]
    try:
        with open(os.path.join(folder, "쇼츠_고정댓글_초안.txt"), "w", encoding="utf-8") as f:
            f.write(_shorts_draft + "\n")
    except Exception:
        pass
    # v2.3.57 — ⑤ 제목·썸네일 A/B 후보 3세트 + ⑩ 전개 구조
    ab = meta.get("abSets") or []
    if ab:
        text += ["", "■ 제목·썸네일 A/B 후보 3세트 (유튜브 스튜디오 '테스트 및 비교'용)"]
        for s in ab:
            text.append("%s · 제목: %s" % (s.get("id") or "", s.get("title") or ""))
            text.append("   썸네일 문구: %s" % " / ".join(str(x) for x in (s.get("thumbnailLines") or [])))
    if meta.get("structure"):
        text += ["", "■ 전개 구조", str(meta.get("structure"))]
    with open(os.path.join(folder, "유튜브_제목설명.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    util.write_json(os.path.join(folder, "메타.json"), {
        "title": plan["title"], "titles": meta.get("titles"),
        "altTitles": (meta.get("titles") or [])[1:4], "mode": mode, "preset": preset,
        "description": desc_text,
        "abSets": meta.get("abSets") or [],
        "structure": meta.get("structure") or "",
        "hashtags": meta.get("hashtags"), "tags": meta.get("tags"),
        "references": meta.get("references") or [], "keywords": meta.get("keywords") or [],
        "playlist": meta.get("playlist"),
        "pinned_comment": meta.get("pinned_comment"), "thumbnail_lines": meta.get("thumbnail_lines"),
        "thumbnail_alt_lines": meta.get("thumbnail_alt_lines"),
        "thumbnail_tag": meta.get("thumbnail_tag"),
        "thumbnail_subject": meta.get("thumbnail_subject"),
        "thumbnailB": thumbnail_b,
        "chapters": [{"time": _ts(c["t"]), "label": c["label"]} for c in chapters],
        "adBreaks": [_ts(x) for x in (ad_breaks or [])],
        "credits": credits or [],
        "aiNotice": story_mod.ai_notice(mode, channel=(str(meta.get("channelName") or "").strip() or None)) or AI_NOTICE,
        "shortsHookLine": shorts_hook_mod.HOOK_LINE,
        "shortsPinnedComment": _shorts_draft,
        "duration": int(dur), "sources": [p.get("url") for p in (data.get("pages") or [])],
        "created": time.strftime("%Y-%m-%d %H:%M"),
    })


STICK_SHORTS_SEC = 32.0


def _stickman_shorts_from_main(job, narration, scene_plan, scenes, dur, title, s=None, log=print):
    """v2.3.77 — 쇼츠 기본: 완성된 본편의 앞부분(0~45초 · 문장 경계 컷) 대사·오디오를 그대로 떼어
    2D 졸라맨(0원 벡터 · 9:16)으로 다시 그린다 + 96BPM 잔잔 BGM + 끝 4초 본편 유도 끝카드(마지막 2.5초 훅).

    성재님 11:06 · 11:08 — "본편에 있는 앞부분을 쇼츠로 떼서 보내면 되잖아" · "앞으로 쇼츠는 2D 졸라맨으로 기본".
    반환 {} 이면 기존 카드·프레임 쇼츠 경로로 폴백한다(수동 옵션 유지).
    """
    try:
        ff = narration.get("ffmpeg")
        total = float(dur or 0.0)
        start, body = shorts_mod.pick_window(scene_plan, scenes, total, xfade=video_mod.XFADE)
        body = round(min(float(body), max(1.0, total - float(start))), 2)
        if body < 4.0:
            return {}
        win_end = float(start) + body
        # ── 창 안 문장 타임라인 (실측 sentences 가 있으면 그대로 · 없으면 장면 비례)
        gap = float(narration.get("gap", 0.8) or 0.0)
        rows, acc = [], 0.0
        for sc in (narration.get("scenes") or []):
            sd = max(0.0, float(sc.get("duration") or 0.0))
            sents = sc.get("sentences") or []
            txt = str(sc.get("text") or "").strip()
            if sents:
                for sn in sents:
                    a = acc + float(sn.get("start") or 0.0)
                    b = max(a + 0.2, acc + float(sn.get("end") or 0.0))
                    rows.append({"text": str(sn.get("text") or "").strip(), "a": a, "b": b})
            elif txt:
                parts = [p.strip() for p in re.split(r"(?<=[.!?。？！])\s+", txt) if p.strip()] or [txt]
                tot = float(sum(len(p) for p in parts) or 1)
                cur = acc
                for p in parts:
                    seg = sd * len(p) / tot
                    rows.append({"text": p, "a": cur, "b": cur + max(0.2, seg)})
                    cur += seg
            acc += sd + gap
        rows = [r for r in rows if r["text"] and r["b"] > float(start) + 0.05 and r["a"] < win_end - 0.05]
        if not rows:
            return {}
        for r in rows:
            r["a"] = max(r["a"], float(start)) - float(start)
            r["b"] = min(r["b"], win_end) - float(start)
            r["dur"] = max(0.2, r["b"] - r["a"])
        # 짧은 조각(≤0.9초)은 앞 문장에 붙인다
        merged = []
        for r in rows:
            if merged and r["dur"] < 0.9:
                merged[-1]["text"] = (merged[-1]["text"] + " " + r["text"]).strip()
                merged[-1]["dur"] += r["dur"]
            elif merged and merged[-1]["dur"] < 0.9:
                r["text"] = (merged[-1]["text"] + " " + r["text"]).strip()
                r["dur"] += merged[-1]["dur"]
                merged[-1] = r
            else:
                merged.append(r)
        rows = merged
        # ── 2D 졸라맨 프레임 + 큰 자막(유튜브 쇼츠 UI 위 62%)
        fdir = os.path.join(job.folder, "쇼츠_졸라맨")
        util.ensure_dir(fdir)
        hk = str(title or "").strip()
        per_scene, plan_items = [], []
        for k, r in enumerate(rows):
            png = os.path.join(fdir, "frame_%03d.png" % (k + 1))
            stick_mod.render_shorts_frame(r["text"], png, title=hk, index=k)
            cues = sub_mod.split_cues(r["text"], limit=14) or [r["text"]]
            tot = float(sum(len(x) for x in cues) or 1)
            t0, cl = 0.0, []
            for c in cues:
                d = r["dur"] * len(c) / tot
                cl.append({"start": round(t0, 2), "end": round(t0 + d, 2), "text": c})
                t0 += d
            per_scene.append(cl)
            plan_items.append({"image": png, "duration": round(r["dur"], 3)})
        sub_rows = sub_mod.render_scene_pngs(per_scene, os.path.join(job.folder, "자막_세로"),
                                             prefix="short", w=1080, h=1920, size=58,
                                             margin_v=sub_mod.shorts_margin_v(1920), stroke=2)
        for k, p in enumerate(plan_items):
            p["cues"] = sub_rows[k] if k < len(sub_rows) else []
        # ── 끝카드 4초(본편 유도 + 마지막 2.5초 훅 정적 합성)
        card = None
        try:
            card = shorts_mod.make_card(os.path.join(job.folder, "쇼츠_끝카드.png"), hk,
                                        line1=shorts_mod.END_LINE_FIXED, line2="본편 전체 보기")
            if card and shorts_hook_mod.enabled(s):
                layer = shorts_hook_mod.make_layer_file(
                    os.path.join(job.folder, "쇼츠_훅_끝카드.png"), kind="card", phase=0,
                    line=shorts_hook_mod.hook_line(s), cta=shorts_hook_mod.cta_text(s), settings=s)
                lp = layer.get("path") or os.path.join(job.folder, "쇼츠_훅_끝카드.png")
                if os.path.isfile(lp):
                    base = Image.open(card).convert("RGBA")
                    ov = Image.open(lp).convert("RGBA")
                    if ov.size != base.size:
                        ov = ov.resize(base.size)
                    base.alpha_composite(ov)
                    base.convert("RGB").save(card, "PNG")
            if card:
                plan_items.append({"image": card, "duration": round(shorts_mod.CARD_SEC, 3), "cues": []})
        except Exception as ex:
            log("쇼츠 끝카드를 건너뛰다: %s" % str(ex)[:100])
        # ── 오디오: 본편 오디오 앞부분 그대로 + 96BPM 잔잔 BGM + 끝카드 무음
        adir = os.path.join(job.folder, "audio")
        util.ensure_dir(adir)
        cut = os.path.join(adir, "쇼츠_앞부분.wav")
        util.run([ff, "-v", "error", "-y", "-ss", "%.3f" % float(start), "-t", "%.3f" % body,
                  "-i", narration.get("wav") or mixed, "-c:a", "pcm_s16le", cut],
                 check=True, banner=util.ffmpeg_banner(ff))
        bgm = os.path.join(adir, "쇼츠_BGM_96bpm.wav")
        music_mod.make_bgm(bgm, body + 0.5, volume=0.10, style="shorts")
        cut_mix = os.path.join(adir, "쇼츠_앞부분_믹스.wav")
        music_mod.mix_audio(cut, bgm, cut_mix, ff, volume=0.10, total=body)
        # 끝카드 4초 무음을 붙여 영상 길이(본문+카드)와 오디오 길이를 맞춘다
        full_wav = os.path.join(adir, "쇼츠_전체.wav")
        try:
            with wave.open(cut_mix, "rb") as w:
                prm = w.getparams()
                pcm = w.readframes(w.getnframes())
            pad = b"\x00\x00" * (prm.nchannels * prm.sampwidth) * int(prm.framerate
                                                                       * (shorts_mod.CARD_SEC if card else 0.0))
            with wave.open(full_wav, "wb") as w:
                w.setparams(prm)
                w.writeframes(pcm + pad)
        except Exception:
            full_wav = cut_mix
        work = os.path.join(job.folder, "쇼츠렌더")
        util.ensure_dir(work)
        sp = os.path.join(job.folder, "쇼츠_예고편.mp4")
        got = video_mod.render(plan_items, work, full_wav, log=log, size=(1080, 1920),
                               grade="null", motion=False)
        if os.path.isfile(sp):
            os.remove(sp)
        os.replace(got, sp)
        shutil.rmtree(work, ignore_errors=True)
        total_sec = body + (shorts_mod.CARD_SEC if card else 0.0)
        return {"start": round(float(start), 2), "sec": round(total_sec, 1),
                "vertical": True, "style": "stickman", "visual": "stickman",
                "extractedFrom": "main", "bgm": "96bpm", "frames": len(plan_items),
                "hook": bool(card and shorts_hook_mod.enabled(s))}
    except Exception as ex:
        log("본편 앞부분 졸라맨 쇼츠를 만들지 못해 기본 프레임 경로로 넘깁니다: %s" % str(ex)[:120])
        return {}


def _stick_shorts(job, scene_images, narration, tail, mixed, out_path, gap=0.8, log=print):
    """스틱맨 세로 쇼츠 — 앞 장면을 9:16 프레임으로 다시 조립하고 그 길이만큼 음성을 자른다.

    가로 본편을 가운데 잘라 쓰면 2분할 카드가 반씩 잘려 나가므로 세로 프레임을 따로 굽는다.
    """
    try:
        durations = [float(sc.get("duration") or 0.0) + tail
                     for sc in (narration.get("scenes") or [])]
        plan = stick_mod.vertical_plan(scene_images, durations, max_sec=STICK_SHORTS_SEC)
        if not plan:
            return {}
        n = len(plan)
        total = sum(p["duration"] for p in plan) - video_mod.XFADE * (n - 1)
        if total < 3:
            return {}
        cues = sub_mod.build_cues((narration.get("scenes") or [])[:n], gap=gap, tail=tail)
        rows = sub_mod.render_scene_pngs(cues["scenes"], os.path.join(job.folder, "자막_세로"),
                                         prefix="short", w=1080, h=1920, size=50,
                                         margin_v=sub_mod.shorts_margin_v(1920))   # v2.3.77 — 유튜브 쇼츠 UI 위(62%)
        for i, p in enumerate(plan):
            p["cues"] = rows[i] if i < len(rows) else []
        cut = os.path.join(job.folder, "audio", "쇼츠.wav")
        util.ensure_dir(os.path.dirname(cut))
        util.run([narration["ffmpeg"], "-v", "error", "-y", "-i", mixed,
                  "-t", "%.3f" % max(1.0, total), "-c:a", "pcm_s16le", cut],
                 check=True, banner=util.ffmpeg_banner(narration["ffmpeg"]))
        work = os.path.join(job.folder, "쇼츠렌더")
        util.ensure_dir(work)
        got = video_mod.render(plan, work, cut, log=log, size=(1080, 1920),
                               grade="null", motion=False)
        if os.path.isfile(out_path):
            os.remove(out_path)
        os.replace(got, out_path)
        shutil.rmtree(work, ignore_errors=True)
        return {"start": 0.0, "sec": round(total, 1), "vertical": True, "scenes": n}
    except Exception as ex:
        log("세로 쇼츠 실패: %s" % str(ex)[:140])
        return {}


def _cleanup(folder):
    r = os.path.join(folder, "render")
    if os.path.isdir(r):
        shutil.rmtree(r, ignore_errors=True)
    for f in ("본편_무음.mp4",):
        p = os.path.join(folder, f)
        if os.path.isfile(p):
            try:
                os.remove(p)
            except Exception:
                pass


# ------------------------------------------------------------------ 설정/견적
def _motion_plan(s, mode=""):
    """지금 설정으로 '움직이는 장면'이 몇 초 나오는지 (v2.3.11 · 화면 안내용)."""
    s = s or {}
    stick = story_mod.is_zero_cost(mode or s.get("mode")) or story_mod.is_infographic(mode or s.get("mode"))
    free = 0
    if (not stick) and str(s.get("hfToken") or "").strip() and s.get("hfMotion", True):
        free = 3
    paid = cost_mod.video_clips(s.get("openingClips")) if (s.get("veoOpening") and not stick) else 0
    return {"freeClips": free, "paidClips": paid,
            "freeSeconds": round(free * float(hfvideo_mod.DURATION_FRAMES), 1),
            "paidSeconds": paid * int(cost_mod.VIDEO["seconds"]),
            "paidWon": cost_mod.video_won(paid) if paid else 0,
            "totalSeconds": round(max(free * float(hfvideo_mod.DURATION_FRAMES),
                                      paid * int(cost_mod.VIDEO["seconds"])), 1),
            "ok": bool(free or paid)}


def estimates_now(s):
    sc = s.get("sceneSec", 12)
    return {str(m): cost_mod.estimate(m, s.get("imageEngine", "free"),
                                      bool(s.get("veoOpening")), s.get("voiceEngine", "free"),
                                      sec_per_scene=sc, mode=s.get("mode"),
                                      veo_clips=s.get("openingClips"),
                                      free_keys=bool(s.get("geminiKeys")),
                                      paid_key=bool(str(s.get("paidGeminiKey") or "").strip()))
            for m in SUPPORTED_MINUTES}


def _output_payload():
    """화면에 보여 줄 영상 저장 위치 — 탐색기로 바로 열 수 있는 절대 경로."""
    root = os.path.abspath(util.OUTPUT_ROOT)
    return {"root": root, "exists": os.path.isdir(root),
            "latest": _latest_output_folder(root),
            "openUrl": "/api/open-output"}


def _running_job_summary():
    """v2.3.10 — 현재 진행 중인 단편/자동 제작 작업 요약 (화면 상단 배너용).

    v2.3.15 — 원격 명령 처리 중에도 배너에 보이게 하고, 단계·진행률을 그대로 싣는다.
    """
    rid = RUNNING.get("id")
    b = BATCHES.get(rid) if rid else None
    if b is None or b.status != "running":
        b = next((x for x in list(BATCHES.values()) if x.status == "running"), None)
    if b is not None:
        cur = b.current
        ep0 = b.episodes[0] if b.episodes else {}
        title = (cur.input if cur and cur.input else "") or ep0.get("title") or ep0.get("topic") or "자동 제작"
        step_name = cur.state()["stepName"] if cur is not None else "준비"
        msg = (cur.message if cur is not None and cur.message else b.message) or "진행 중…"
        cur_st = cur.state() if cur is not None else {}
        return {
            "kind": "batch",
            "id": b.id,
            "status": b.status,
            "title": str(title),
            "step": int(cur_st.get("step") or 0),
            "stepName": str(step_name),
            "stepPct": cur_st.get("stepPct", 0),
            "message": str(msg),
            "overall": b.overall(),
            "elapsed": int(time.time() - b.started),
            "count": len(b.episodes),
        }
    j = JOBS.get(rid) if rid else None
    if j is None or j.status != "running":
        j = next((x for x in list(JOBS.values()) if x.status == "running"), None)
    if j is not None:
        st = j.state()
        return {
            "kind": "job",
            "id": j.id,
            "status": j.status,
            "title": str(j.input or "단편 제작"),
            "step": int(st.get("step") or 0),
            "stepName": str(st.get("stepName") or "진행"),
            "stepPct": st.get("stepPct", 0),
            "message": str(j.message or "진행 중…"),
            "overall": st.get("overall", 0),
            "elapsed": int(time.time() - j.started),
            "count": 1,
        }
    # v2.3.15 — 원격 명령이 처리 중인데 아직 작업이 안 뜬 짧은 사이도 배너에 보인다
    try:
        s0 = util.load_settings()
        rem = remote_mod.status(enabled=bool(s0.get("remoteCmd", True))) or {}
    except Exception:
        rem = {}
    cur_remote = str(rem.get("current") or "").strip()
    if cur_remote or str(rem.get("lastResult") or "") == "busy":
        return {
            "kind": "remote",
            "id": str(rem.get("lastId") or "remote"),
            "status": "running",
            "title": str(cur_remote or rem.get("lastTitle") or "원격 명령"),
            "step": 0,
            "stepName": "원격 명령",
            "stepPct": 0,
            "message": str(rem.get("lastMessage") or "원격 명령을 처리하는 중…"),
            "overall": 0,
            "elapsed": 0,
            "count": 1,
        }
    return None


_HB_PING = {"at": 0.0, "key": ""}
_HB_PING_LOCK = threading.Lock()


def _hb_progress_ping(job=None, gap_sec=20.0):
    """v2.3.15 — 작업 단계·진행률이 바뀌면 history_state.json 을 곧바로 갱신하도록 깨운다.

    단계(idx)가 바뀌면 즉시, 같은 단계의 진행률은 20초에 한 번만 (커밋 쏠림 방지).
    """
    now = time.time()
    key = "%s|%s" % (getattr(job, "id", ""), getattr(job, "step", ""))
    with _HB_PING_LOCK:
        if key == _HB_PING["key"] and (now - float(_HB_PING["at"] or 0.0)) < float(gap_sec):
            return False
        _HB_PING["key"] = key
        _HB_PING["at"] = now
    _hb_event("step")
    return True


def _hb_snapshot():
    """v2.3.13 — 실시간 상태 보고(sync/history_state.json)에 실을 '지금' 상태만 추린다.

    값을 모으기만 하고 통신은 하지 않는다 — 하트비트 스레드가 따로 올린다.
    """
    s = util.load_settings()
    try:
        rem = remote_mod.status(enabled=bool(s.get("remoteCmd", True))) or {}
    except Exception:
        rem = {}
    return {
        "runningJob": _running_job_summary(),
        "mode": story_mod.normalize_mode(s.get("mode")),
        "veoOpening": bool(s.get("veoOpening")),
        "openingClips": cost_mod.video_clips(s.get("openingClips")),
        # v2.3.53 — 성우 엔진 진단(키 값 없이 이름·개수만): 집 PC에 Typecast API 키가 저장돼 있는지
        #   원격 상태 보고(history_state.json)만으로 확인한다. 키가 없으면 Typecast 대신 Gemini로 조용히 넘어가지 않는다.
        "hasTypecastKey": typecast_mod.available(s),
        # v2.3.55 — 저장된 키가 ASCII 형식으로 정상인지 (비ASCII 글자가 섞이면 False)
        "typecastKeyValid": bool(typecast_mod.available(s) and not typecast_mod.key_problem(s)),
        "voiceEngine": str(s.get("voiceEngine") or "free"),
        "voiceResolved": speech_mod.resolve_engine(s),
        "keySummary": _key_summary(s),
        "remote": {k: rem.get(k) for k in ("lastCheck", "lastResult", "lastId", "lastTitle",
                                           "current", "lastMessage") if k in rem},
        # v2.3.85 — 🐕 이웃 깨우기 진단 요약(원격에서 history_state.json 의 roiWake 로 바로 본다)
        "roiWake": _roi_wake_summary(),
    }


def _roi_wake_summary():
    try:
        return roi_wake_mod.status()
    except Exception as ex:
        return {"error": str(ex)[:120]}


def _hb_event(reason=""):
    """명령·작업이 시작/끝난 순간 — 다음 상태 보고를 곧바로 하게 깨우기만 한다(통신 없음·즉시 반환)."""
    try:
        heartbeat_mod.record_event(reason)
    except Exception:
        pass


def _hb_failure(error="", logs=None, task=None):
    """v2.3.54 — 작업·배치 실패 원인(≤300자)과 제작로그 마지막 15줄을 상태 보고에 싣는다.

    · 키·토큰은 heartbeat.mask_secrets 가 가린다 · 통신 없음 · 실패해도 제작을 막지 않는다.
    """
    try:
        try:
            s = util.load_settings()
        except Exception:
            s = {}
        heartbeat_mod.record_failure(error=error, logs=logs, task=task, settings=s)
    except Exception:
        pass


def _has_any_key(s):
    """v2.3.40 — 무료 Gemini 키 말고도 저장된 열쇠가 하나라도 있는지(값은 내보내지 않는다)."""
    s = s or {}
    return bool(
        s.get("geminiKeys")
        or str(s.get("paidGeminiKey") or "").strip()
        or typecast_mod.available(s)
        or str(s.get("pixabayKey") or os.environ.get("PIXABAY_API_KEY") or "").strip()
        or str(s.get("pexelsKey") or "").strip()
        or str(s.get("unsplashKey") or "").strip()
        or str(s.get("hfToken") or "").strip()
        or str(s.get("elevenKey") or "").strip()
    )


def _key_summary(s):
    """v2.3.40 — 저장된 키 종류 요약(값 없이 이름·개수만) — 상단 알약 말풍선·설정 화면용."""
    s = s or {}
    parts = []
    n = len(s.get("geminiKeys") or [])
    if n:
        parts.append("무료 Gemini %d개" % n)
    if str(s.get("paidGeminiKey") or "").strip():
        parts.append("유료 Gemini")
    if typecast_mod.available(s):
        parts.append("Typecast")
    if str(s.get("pixabayKey") or os.environ.get("PIXABAY_API_KEY") or "").strip():
        parts.append("Pixabay")
    if str(s.get("pexelsKey") or "").strip():
        parts.append("Pexels")
    if str(s.get("unsplashKey") or "").strip():
        parts.append("Unsplash")
    if str(s.get("hfToken") or "").strip():
        parts.append("Hugging Face")
    if str(s.get("elevenKey") or "").strip():
        parts.append("ElevenLabs")
    return " · ".join(parts)


def _health_channel_name(settings=None):
    """v2.3.32 — 건강(알고보면) 채널 이름 · 워터마크.

    기본 채널명은 '알고보면'. 예전 기본값 '건강창고'로 저장돼 있으면 새 기본값으로 맞춘다
    (직접 다른 이름을 넣은 경우는 그대로 둔다 — 기존 설정 호환).
    """
    v = str((settings or {}).get("healthChannelName") or "").strip()
    if not v or v in health_mod.LEGACY_CHANNEL_NAMES:
        return health_mod.DEFAULT_CHANNEL_NAME
    return v


def _resolved_channel(settings=None, channel_id="", channel=None):
    """v2.3.73 — 이번 작업의 채널 프로필 (인자 우선 · 없으면 channelId → 활성)."""
    if isinstance(channel, dict) and channel:
        return channel
    try:
        s2 = settings if isinstance(settings, dict) else util.load_settings()
        return channels_mod.resolve(s2, str(channel_id or ""))
    except Exception:
        return None


def _channel_log_label(mode, channel_id="", settings=None, channel=None):
    """v2.3.73 — 로그용 채널 이름 — 실제 channelId 프로필 이름을 우선한다.

    health 모드에는 모든 채널이 mode='health' 로 들어와(알고보면 TV · 머니체크 TV 둘 다),
    로그가 옛 health 라벨('건강 도표 전용 채널')로 찍히던 혼선을 막는다.
    """
    m = story_mod.normalize_mode(mode)
    if story_mod.is_health(m):
        prof = _resolved_channel(settings, channel_id, channel)
        nm = str((prof or {}).get("name") or "").strip()
        if nm:
            return nm
    return story_mod.MODE_SHORT.get(m, str(mode))


def _mode_log_line(mode, preset="", channel=None, settings=None, channel_id=""):
    """v2.3.73 — '제작 모드:' 한 줄 — 실제 채널 이름 · 프리셋 이름으로 (옛 '건강·운동 도표' 고정 라벨 제거)."""
    m = story_mod.normalize_mode(mode)
    pl = ""
    try:
        if story_mod.has_presets(m):
            pl = story_mod.preset_label(preset, m)
    except Exception:
        pl = ""
    if story_mod.is_health(m):
        prof = _resolved_channel(settings, channel_id, channel)
        nm = str((prof or {}).get("name") or "").strip() or story_mod.MODE_SHORT.get(m, m)
        return ("%s · %s" % (nm, pl)) if pl else nm
    base = story_mod.MODE_LABEL.get(m, str(mode))
    return (base + " · " + pl) if pl else base


def _channel_display_name(settings=None, channel=None):
    """v2.3.45 — 이번 작업 채널의 표시명(배지·워터마크·설명란).

    채널 프로필(channels.resolve 결과)이 있으면 그 name (예: 머니체크 TV · 알고보면 TV),
    없으면 기존 health 채널 이름 설정/기본값을 쓴다.
    """
    if isinstance(channel, dict) and str(channel.get("name") or "").strip():
        return str(channel.get("name")).strip()
    return _health_channel_name(settings)


def _essay_channel_name(settings=None):
    """v2.3.34 — 교양·철학 만화 서브 채널명 · 워터마크.

    기본은 알고보면 TV(기본값 유지) — 설정에서 별도 서브 채널명을 넣으면 그 이름으로 분리 출력,
    유튜브 업로드 토큰도 youtube_token_essay.json 으로 분리된다.
    """
    v = str((settings or {}).get("essayChannelName") or "").strip()
    return v or essay_mod.DEFAULT_CHANNEL_NAME


def state_payload():
    s = util.load_settings()
    mode = story_mod.normalize_mode(s.get("mode"))
    return {
        "version": version_mod.VERSION,
        "mode": mode,
        "storyPreset": story_mod.normalize_preset(s.get("storyPreset"), mode),
        "storySubs": bool(s.get("storySubs", True)),
        "infoLowCost": bool(s.get("infoLowCost", True)),
        "infoImageCap": int(s.get("infoImageCap") or 0),
        "infoCards": bool(s.get("infoCards", False)),
        "channelName": str(s.get("channelName") or "역사창고"),
        "healthChannelName": _health_channel_name(s),
        "essayChannelName": _essay_channel_name(s),
        "essayIllustDir": str(s.get("essayIllustDir") or ""),
        "hasPexelsKey": bool(str(s.get("pexelsKey") or "").strip()),
        "hasPixabayKey": bool(str(s.get("pixabayKey") or os.environ.get("PIXABAY_API_KEY") or "").strip()),
        "hasUnsplashKey": bool(str(s.get("unsplashKey") or "").strip()),
        "hasVoiceFile": bool(speech_mod.my_voice_file(s)),
        "voiceFileName": os.path.basename(speech_mod.my_voice_file(s)) if speech_mod.my_voice_file(s) else "",
        # v2.3.32 — Typecast 공식 성우 + 건강창고 비축 페이스
        "hasTypecastKey": typecast_mod.available(s),
        "typecastKeyMasked": util.mask_key(s.get("typecastKey")) if s.get("typecastKey") else "",
        "typecast": typecast_mod.status(s, _TC_CREDIT.get("last")),
        "pace": pace_mod.summary(s),
        "topicAxes": axes_mod.summary(s),
        "channels": channels_mod.summary(s),
        "activeChannelId": channels_mod.active_id(s),
        "monetization": {"line": " · ".join((c.get("monetization") or {}).get("line") or ""
                                              for c in channels_mod.summary(s).get("channels") or [])},
        "healthChannelHandle": health_mod.CHANNEL_HANDLE,
        "autoComment": bool(s.get("autoComment", True)),
        # v2.3.57 — 수익화 완전체 13종 상태
        "autoCommentReply": bool(s.get("autoCommentReply", True)),
        "commentReplyMaxPerRun": int(s.get("commentReplyMaxPerRun", 3) or 3),
        "goldenPublishAuto": bool(s.get("goldenPublishAuto", True)),
        "goldenPublishEvening": ["%02d:%02d" % auto_mod.GOLDEN_EVENING[0],
                                 "%02d:%02d" % auto_mod.GOLDEN_EVENING[1]],
        "paidExplainBudgetWon": int(s.get("paidExplainBudgetWon", 2000) or 0),
        # v2.3.58 — 무료 스톡 0% 모드 (Pixabay 실사 스톡 차단 · AI 그림 + 핵심 문구 카드)
        "noStockFallback": bool(s.get(NO_STOCK_SETTING, False)),
        "autoPlaylist": bool(s.get("autoPlaylist", True)),
        "benchmarkQueue": bool(s.get("benchmarkQueue", True)),
        "autoSelfQa": bool(s.get("autoSelfQa", True)),
        "audioLoudnormTargetLufs": audio_norm_mod.TARGET_LUFS,
        "modes": [{"key": k, "label": story_mod.MODE_LABEL[k], "short": story_mod.MODE_SHORT[k],
                   "emoji": story_mod.MODE_EMOJI[k], "tokenFile": story_mod.MODE_TOKEN[k]}
                  for k in story_mod.MODES],
        "storyPresets": [{"key": k, "label": v["label"], "desc": v["desc"],
                          "hints": v["topicHints"]} for k, v in story_mod.PRESETS.items()],
        "modePresets": {m: story_mod.preset_list(m) for m in story_mod.MODES},
        "sleep": {"presets": story_mod.preset_list("sleep")},
        "chart": {"presets": story_mod.preset_list("chart"),
                  "unitLabels": {k: v.get("unitNote") or "" for k, v in chart_mod.CHART_PRESETS.items()}},
        "stickman": {"presets": [{"key": k, "label": v["label"], "desc": v["desc"],
                                  "hints": v["topicHints"]} for k, v in stick_mod.PRESETS.items()],
                     "faces": list(stick_mod.FACES), "props": list(stick_mod.PROPS),
                     "sizes": {"wide": list(stick_mod.WIDE["size"]),
                               "short": list(stick_mod.SHORT["size"])}},
        "goldenHours": {"weekday": ["07:30", "18:30"], "weekend": ["09:30"],
                        "next": auto_mod.golden_slots(3)},
        "commentHint": story_mod.PIN_HINT,
        "update": updater_mod.status(enabled=bool(s.get("autoUpdate", True))),
        "share": share_mod.status(s),
        "hasKey": bool(s.get("geminiKeys")),
        "keyCount": len(s.get("geminiKeys") or []),
        "keys": [util.mask_key(k) for k in s.get("geminiKeys") or []],
        # v2.3.40 — 상단 'API 키' 알약: 무료 Gemini 키가 없어도 저장된 다른 키(유료·Typecast·Pixabay·HF 등)를 빨간불로 오인하지 않게
        "hasAnyKey": _has_any_key(s),
        "keySummary": _key_summary(s),
        "paidKeyMasked": util.mask_key(s.get("paidGeminiKey")) if s.get("paidGeminiKey") else "",
        "hfTokenMasked": util.mask_key(s.get("hfToken")) if s.get("hfToken") else "",
        "hasHfToken": bool(s.get("hfToken")),
        "hfPreferred": bool(s.get("hfPreferred", True)),
        "hfMotion": bool(s.get("hfMotion", True)),
        "imageEngine": s.get("imageEngine", "free"),
        "imageLook": s.get("imageLook", "cinematic"),
        "imageFallback": bool(s.get("imageFallback", True)),
        "veoOpening": bool(s.get("veoOpening")),
        "openingClips": cost_mod.video_clips(s.get("openingClips")),
        "videoClipWon": {str(k): cost_mod.video_won(k) for k in (1, 2, 3)},
        "motionPlan": _motion_plan(s, story_mod.normalize_mode(s.get("mode"))),
        "voiceEngine": s.get("voiceEngine", "free"),
        "voiceAuto": bool(s.get("voiceAuto", True)),
        "freeOnly": bool(s.get("freeOnly")),
        "voiceResolved": speech_mod.resolve_engine(s),
        "geminiVoice": speech_mod.gemini_tts.voice_for_profile(s.get("voiceProfile"), s),
        "geminiVoicePick": str(s.get("geminiVoice") or ""),
        "geminiTts": speech_mod.gemini_tts.status(s),
        "freeHd": freeimg_mod.status(s.get("hfToken")),
        "elevenKeyMasked": util.mask_key(s.get("elevenKey")) if s.get("elevenKey") else "",
        "elevenVoiceId": s.get("elevenVoiceId", ""),
        "elevenModel": s.get("elevenModel", "eleven_multilingual_v2"),
        "voice": s.get("voice"),
        "rate": s.get("rate"),
        "pitch": s.get("pitch"),
        "voiceProfile": s.get("voiceProfile"),
        "voiceLabel": speech_mod.normalize_voice(s).get("label"),
        "voiceProfiles": speech_mod.voice_profiles(),
        "sentencePause": s.get("sentencePause"),
        "gap": s.get("gap"),
        "bgmVolume": s.get("bgmVolume", 0.11),
        "sceneSec": s.get("sceneSec", 12),
        "topics": script_mod.CURATED_TOPICS,
        "categories": [dict(c, count=len(topics_mod.pool(c["key"]))) for c in topics_mod.CATEGORIES],
        "estimates": estimates_now(s),
        "usdKrw": cost_mod.USD_KRW,
        "running": RUNNING.get("id"),
        "runningJob": _running_job_summary(),
        "output": _output_payload(),
        "youtube": yt_mod.status(mode),
        "youtubeByMode": {m: yt_mod.status(m) for m in story_mod.MODES},
        "remote": remote_mod.status(enabled=bool(s.get("remoteCmd", True))),
        "auto": {
            "counts": list(auto_mod.COUNTS), "actions": list(auto_mod.ACTIONS),
            "intervals": list(auto_mod.INTERVALS),
            "defaults": {"count": s.get("autoCount", 1), "action": s.get("autoAction", "local"),
                         "intervalDays": s.get("autoInterval", 1), "hour": s.get("autoHour", 10),
                         "category": s.get("autoCategory", "")},
            "historyCount": len(auto_mod.load_history()),
            "actionLabels": dict(auto_mod.ACTION_LABEL),
            "intervalLabels": {str(k): v for k, v in auto_mod.INTERVAL_LABEL.items()},
        },
        "models": {"images": {k: v["label"] for k, v in cost_mod.IMAGE_MODELS.items()},
                   "video": cost_mod.VIDEO["label"],
                   "voice": {k: v["label"] for k, v in cost_mod.VOICE_MODELS.items()}},
    }


# ------------------------------------------------------------------ HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "HistoryMaker/" + version_mod.VERSION

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _json(self, data, code=200):
        self._send(code, json.dumps(data, ensure_ascii=False))

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def _file(self, path, ctype=None):
        if not path or not os.path.isfile(path):
            self._send(404, "파일 없음", "text/plain; charset=utf-8")
            return
        ctype = ctype or "application/octet-stream"
        size = os.path.getsize(path)
        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)", rng)
            start = int(m.group(1) or 0) if m else 0
            end = int(m.group(2)) if (m and m.group(2)) else size - 1
            end = min(end, size - 1)
            length = max(0, end - start + 1)
            self.send_response(206)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.end_headers()
            with open(path, "rb") as f:
                f.seek(start)
                left = length
                while left > 0:
                    chunk = f.read(min(262144, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(size))
        self.send_header("Accept-Ranges", "bytes")
        self.end_headers()
        with open(path, "rb") as f:
            shutil.copyfileobj(f, self.wfile)

    # -------------------------------------------------- GET
    def _page(self):
        """index.html — 버전 표시는 {{VER}}/{{VERSION}} 자리표시자로 채운다."""
        try:
            with open(os.path.join(HERE, "index.html"), encoding="utf-8") as f:
                html = f.read()
        except Exception as ex:
            return self._send(500, "index.html을 읽지 못했습니다: %s" % ex, "text/plain; charset=utf-8")
        html = (html.replace("{{VER}}", "v" + version_mod.VERSION)
                    .replace("{{VERSION}}", version_mod.VERSION))
        return self._send(200, html, "text/html; charset=utf-8")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        p = urllib.parse.unquote(u.path)
        if p in ("/", "/index.html"):
            return self._page()
        if p in ("/favicon.ico", "/" + icon_mod.ICON_NAME):
            return self._file(icon_mod.ensure_icon(), "image/x-icon")
        if p == "/api/state":
            try:
                STATE_HITS["at"] = time.time()      # v2.3.16 — 살아 있는 화면이 있는지
            except Exception:
                pass
            return self._json(state_payload())
        m = re.match(r"^/api/job/([\w-]+)$", p)
        if m:
            job = JOBS.get(m.group(1))
            if not job:
                return self._json({"error": "없는 작업입니다"}, 404)
            return self._json(job.state())
        m = re.match(r"^/api/batch/([\w-]+)$", p)
        if m:
            b = BATCHES.get(m.group(1))
            if not b:
                return self._json({"error": "없는 자동 작업입니다"}, 404)
            return self._json(b.state())
        if p == "/api/youtube/status":
            s = util.load_settings()
            q = urllib.parse.parse_qs(u.query)
            mode = story_mod.normalize_mode((q.get("mode") or [s.get("mode")])[0])
            # v2.3.8 — 화면이 물을 때는 실제 토큰 갱신·채널 조회까지 해 본다(5분 캐시)
            check = str((q.get("verify") or ["1"])[0]).lower() not in ("0", "", "false")
            _yc = str((q.get("channelId") or [""])[0] or "").strip()
            _yc_arg = _yt_channel_arg(_yc)     # v2.3.43 — 프로필 id·토큰 파일명 모두 해석
            first = yt_mod.status(mode, verify_net=check, channel=_yc_arg)
            return self._json({"ok": True, "youtube": first,
                               "youtubeByMode": {m: (first if m == mode
                                                      else yt_mod.status(m, verify_net=check))
                                                 for m in story_mod.MODES}})
        if p == "/api/remote":
            s = util.load_settings()
            return self._json({"ok": True,
                               "remote": remote_mod.status(enabled=bool(s.get("remoteCmd", True))),
                               "runningJob": _running_job_summary(),
                               "stateReport": heartbeat_mod.status()})
        if p == "/api/jaldeutse/videos":
            # v2.3.8 — 🎙️ 잘듣세 채널의 최신 영상 + '이미 만듦' 표시 (유료 API 0원)
            q = urllib.parse.parse_qs(u.query)
            refresh = str((q.get("refresh") or ["0"])[0]).lower() not in ("0", "", "false")
            try:
                lim = int((q.get("limit") or ["15"])[0])
            except Exception:
                lim = 15
            try:
                res = ytstory_mod.videos_with_state(limit=max(3, min(30, lim)), refresh=refresh)
            except Exception as ex:
                return self._json({"ok": False, "videos": [],
                                   "error": "잘듣세 영상 목록을 읽지 못했습니다: %s" % str(ex)[:160]})
            res["handle"] = ytstory_mod.JALDEUTSE_HANDLE
            res["name"] = res.get("name") or ytstory_mod.JALDEUTSE_NAME
            return self._json(res)
        if p == "/api/cleanup/previews":
            # v2.3.9 — 불량·미리보기 영상 정리. 기본은 목록만, ?apply=1 이면 백업으로 옮긴다.
            try:
                from engine import cleanup as cleanup_mod
                q = urllib.parse.parse_qs(u.query or "")
                apply_ = str((q.get("apply") or ["0"])[0]).lower() in ("1", "true", "yes")
                res = cleanup_mod.clear_failed_previews(apply=apply_, log=lambda *_: None)
                return self._json(res)
            except Exception as ex:
                return self._json({"ok": False, "error": str(ex)[:160]})
        if p == "/api/update":
            s = util.load_settings()
            return self._json({"ok": True, "update": updater_mod.status(enabled=bool(s.get("autoUpdate", True)))})
        m = re.match(r"^/video/([\w-]+)\.mp4$", p)
        if m:
            job = JOBS.get(m.group(1))
            if job and job.result.get("video"):
                return self._file(os.path.join(job.result["folder"], job.result["video"]), "video/mp4")
            return self._send(404, "영상 없음", "text/plain; charset=utf-8")
        m = re.match(r"^/thumb/([\w-]+)\.png$", p)
        if m:
            job = JOBS.get(m.group(1))
            if job and job.result.get("thumbnail"):
                return self._file(os.path.join(job.result["folder"], job.result["thumbnail"]), "image/png")
            return self._send(404, "썸네일 없음", "text/plain; charset=utf-8")
        m = re.match(r"^/voice-preview/([A-Za-z0-9_-]+)\.wav$", p)
        if m:
            return self._file(os.path.join(util.OUTPUT_ROOT, "_성우미리듣기", m.group(1) + ".wav"),
                              "audio/wav")
        m = re.match(r"^/thumbb/([\w-]+)\.png$", p)
        if m:
            job = JOBS.get(m.group(1))
            name = job.result.get("thumbnailB") if job else ""
            if name:
                return self._file(os.path.join(job.result["folder"], name), "image/png")
            return self._send(404, "대체 썸네일 없음", "text/plain; charset=utf-8")
        return self._send(404, "없음", "text/plain; charset=utf-8")

    # -------------------------------------------------- POST
    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        p = urllib.parse.unquote(u.path)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except Exception:
            n = 0
        if n > MAX_BODY:
            return self._json({"error": "보낸 내용이 너무 큽니다. 캡처를 %d장 이하로 줄여 주세요."
                                        % ebook_mod.MAX_IMAGES}, 413)
        b = self._body()
        try:
            if p == "/api/comments/reply":
                # v2.3.57 — ② AI 자동 댓글 답글 (수동·단번 실행 · 무료 Gemini 0원)
                s = util.load_settings()
                vid = str(b.get("videoId") or "").strip()
                if not vid:
                    return self._json({"ok": False, "error": "videoId 가 필요합니다."})
                _mode = story_mod.normalize_mode(b.get("mode") or s.get("mode"))
                _chr = str(b.get("channelId") or "").strip()
                _chc = _yt_channel_arg(_chr) if _chr else None
                res = comment_reply_mod.process_video(
                    vid, title=str(b.get("title") or ""), settings=s, mode=_mode,
                    channel=_chc, log=lambda m: print("[댓글답글] " + str(m), flush=True),
                    max_replies=b.get("maxReplies"))
                return self._json(res)
            if p == "/api/keys":
                keys = b.get("keys")
                if isinstance(keys, str):
                    keys = re.split(r"[\n,;]+", keys)
                keys = [str(k).strip() for k in (keys or []) if str(k).strip()]
                # v2.3.40 — 화면에 보이던 가림 표시(AIzaSy…abcd · '…' 포함)를 실제 키로 저장해 원래 키를 덮어쓰는 사고 방지
                keys = [k for k in keys if "…" not in k and "..." not in k]
                s = util.load_settings()
                s["geminiKeys"] = list(dict.fromkeys(keys))
                util.save_settings(s)
                status = _validate_keys(s["geminiKeys"])
                return self._json({"ok": True, "count": len(s["geminiKeys"]), "status": status,
                                   "keys": [util.mask_key(k) for k in s["geminiKeys"]],
                                   "hasAnyKey": _has_any_key(s), "keySummary": _key_summary(s)})
            if p == "/api/preset/free":
                # v2.3.14 — 🎁 0원 최고품질 프리셋 (원클릭): 무료 고화질 그림 + 무료 움직임 + Gemini 0원 성우
                s = util.load_settings()
                s["freeOnly"] = True
                s["imageEngine"] = "free"
                s["veoOpening"] = False
                s["voiceEngine"] = "free"
                s["voiceAuto"] = True
                s["hfPreferred"] = True
                s["hfMotion"] = True
                s["imageReview"] = True
                util.save_settings(s)
                return self._json({"ok": True, "state": state_payload(),
                                   "note": "0원 최고품질: Z-Image-Turbo → FLUX → Pollinations · 무료 움직임 3장 · Gemini 다큐 성우(무료 키)"})
            if p == "/api/voice-preview":
                # v2.3.14 — Gemini 성우 미리듣기 (짧은 한 문장 · 무료 키면 0원)
                s = util.load_settings()
                if not gemini_tts_mod.available(s, free_only=bool(s.get("freeOnly"))):
                    return self._json({"ok": False, "error": "Gemini 무료 키가 없습니다. 설정 ①에서 키를 넣어 주세요."}, 400)
                voice = str(b.get("voice") or s.get("geminiVoice") or "").strip()
                if voice not in gemini_tts_mod.VOICE_NAMES:
                    voice = gemini_tts_mod.voice_for_profile(s.get("voiceProfile"), s)
                text = str(b.get("text") or "").strip() or (
                    "475년, 백제의 한성이 함락되던 밤입니다. 성벽 위에는 아무도 남지 않았습니다."
                    " 잠시 뒤, 강 건너에서 북소리가 한 번 울렸습니다.")
                out_dir = util.ensure_dir(os.path.join(util.OUTPUT_ROOT, "_성우미리듣기"))
                path = os.path.join(out_dir, "%s.wav" % re.sub(r"[^A-Za-z0-9_-]", "", voice))
                try:
                    ffmpeg, ffprobe = util.find_ffmpeg()
                    gemini_tts_mod.synthesize(text[:200], path, s, ffmpeg=ffmpeg,
                                              log=lambda m: print("[성우 미리듣기] " + str(m), flush=True),
                                              free_only=bool(s.get("freeOnly")), voice=voice)
                    dur = util.probe_duration(path, ffprobe)
                except Exception as ex:
                    return self._json({"ok": False, "error": str(ex)[:200]}, 400)
                return self._json({"ok": True, "voice": voice, "seconds": round(dur, 2),
                                   "url": "/voice-preview/%s.wav" % os.path.basename(path)[:-4]})
            if p == "/api/voice-file":
                # v2.3.31 — 🎙 내 녹음 음성 파일(.m4a/.mp3/.wav) 선택 — AI 성우 대신 내 목소리로 만든다
                s = util.load_settings()
                if b.get("clear"):
                    old = str(s.get("voiceFile") or "")
                    s["voiceFile"] = ""
                    util.save_settings(s)
                    return self._json({"ok": True, "hasVoiceFile": False, "voiceFileName": "",
                                       "hadFile": bool(old)})
                import base64
                name = str(b.get("name") or "voice.wav").replace("\\", "/").split("/")[-1].strip()
                ext = os.path.splitext(name)[1].lower()
                if ext not in (".m4a", ".mp3", ".wav"):
                    return self._json({"error": "음성 파일은 .m4a / .mp3 / .wav 만 쓸 수 있습니다."}, 400)
                raw64 = str(b.get("data") or "")
                if "," in raw64[:80]:
                    raw64 = raw64.split(",", 1)[1]
                try:
                    raw = base64.b64decode(raw64)
                except Exception:
                    return self._json({"error": "음성 파일을 읽지 못했습니다."}, 400)
                if len(raw) < 2000:
                    return self._json({"error": "음성 파일이 너무 작습니다."}, 400)
                if len(raw) > 60 * 1024 * 1024:
                    return self._json({"error": "음성 파일이 너무 큽니다(60MB 이하)."}, 400)
                vdir = util.ensure_dir(os.path.join(util.BASE, "내목소리"))
                safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:80].strip(". ")
                if not safe:
                    safe = "voice" + ext
                if not safe.lower().endswith(ext):
                    safe = re.sub(r"\.[A-Za-z0-9]+$", "", safe) + ext
                dest = os.path.join(vdir, safe)
                with open(dest, "wb") as f:
                    f.write(raw)
                s["voiceFile"] = dest
                util.save_settings(s)
                return self._json({"ok": True, "hasVoiceFile": True, "voiceFileName": safe,
                                   "voiceFile": dest, "size": len(raw)})
            if p == "/api/typecast/credits":
                # v2.3.32 — Typecast 잔여 크레딧 확인 (GET /v1/users/me/subscription)
                s = util.load_settings()
                key = str(b.get("key") or "").strip() or typecast_mod.api_key(s)
                sub = typecast_mod.subscription(key=key)
                if sub.get("ok"):
                    _TC_CREDIT["last"] = sub
                return self._json({"ok": bool(sub.get("ok")), "credit": sub,
                                   "typecast": typecast_mod.status(
                                       s, _TC_CREDIT.get("last") if sub.get("ok") else None)})
            if p == "/api/settings":
                s = util.load_settings()
                # v2.3.55 — Typecast API 키에 한글·‘…’ 등 비ASCII 글자가 섞이면 저장하지 않고 이유를 알린다
                if "typecastKey" in b and str(b.get("typecastKey") or "").strip():
                    _kp = typecast_mod.key_problem(str(b.get("typecastKey") or "").strip())
                    if _kp:
                        return self._json({"ok": False, "error": _kp}, 400)
                if "mode" in b:
                    s["mode"] = story_mod.normalize_mode(b.get("mode"))
                if "storyPreset" in b:
                    s["storyPreset"] = story_mod.normalize_preset(b.get("storyPreset"), s.get("mode"))
                if "storySubs" in b:
                    s["storySubs"] = bool(b.get("storySubs"))
                if "infoLowCost" in b:
                    s["infoLowCost"] = bool(b.get("infoLowCost"))
                if "infoCards" in b:
                    # v2.3.28 — 인포그래픽 카드·노란 배지(선택) — 기본은 깔끔 모드(워터마크+자막만)
                    s["infoCards"] = bool(b.get("infoCards"))
                if "channelName" in b:
                    s["channelName"] = str(b.get("channelName") or "").strip()[:20]
                # v2.3.29 — 건강창고 실사 사진 스톡 API 키(선택) · 채널 이름
                if "healthChannelName" in b:
                    s["healthChannelName"] = str(b.get("healthChannelName") or "").strip()[:20]
                # v2.3.34 — 교양·철학 만화 서브 채널명 · 로컬 일러스트 폴더
                if "essayChannelName" in b:
                    s["essayChannelName"] = str(b.get("essayChannelName") or "").strip()[:20]
                if "essayIllustDir" in b:
                    s["essayIllustDir"] = str(b.get("essayIllustDir") or "").strip()[:300]
                for _pk in ("pexelsKey", "pixabayKey", "unsplashKey"):
                    if _pk in b:
                        s[_pk] = str(b.get(_pk) or "").strip()[:160]
                # v2.3.32 — Typecast 공식 API 키(쓰기 전용 · 상태에는 마스크만) · 보이스·모델
                if "typecastKey" in b:
                    v = str(b.get("typecastKey") or "").strip()[:200]
                    if v:
                        s["typecastKey"] = v
                if b.get("clearTypecastKey"):
                    s["typecastKey"] = ""
                    _TC_CREDIT["last"] = None
                if "typecastVoiceId" in b:
                    v = str(b.get("typecastVoiceId") or "").strip()
                    s["typecastVoiceId"] = v if (not v or typecast_mod.VOICE_ID_RE.match(v)) else ""
                if "typecastModel" in b:
                    v = str(b.get("typecastModel") or "").strip()
                    s["typecastModel"] = v if v in typecast_mod.MODELS else ""
                # v2.3.52 — 1편과 같은 tempo 0.9 · smart prompt 설정
                _apply_typecast_voice(s, b)
                # v2.3.32 — 건강창고 업로드 페이스(본편 2일 · 쇼츠 1일 · upload 기본 false)
                if "pace" in b and isinstance(b.get("pace"), dict):
                    s["pace"] = pace_mod.normalize({"pace": b.get("pace")})
                if "paceMainEveryDays" in b:
                    cur = dict(pace_mod.normalize(s))
                    cur["mainEveryDays"] = b.get("paceMainEveryDays")
                    s["pace"] = pace_mod.normalize({"pace": cur})
                if "paceShortsEveryDays" in b:
                    cur = dict(pace_mod.normalize(s))
                    cur["shortsEveryDays"] = b.get("paceShortsEveryDays")
                    s["pace"] = pace_mod.normalize({"pace": cur})
                if "paceAutoSchedule" in b:
                    cur = dict(pace_mod.normalize(s))
                    cur["enabled"] = bool(b.get("paceAutoSchedule"))
                    s["pace"] = pace_mod.normalize({"pace": cur})
                # v2.3.32 — 황금 3축 주제 로테이션 비율(기본 50/30/20)
                if "topicAxes" in b and isinstance(b.get("topicAxes"), dict):
                    cur = dict(axes_mod.normalize(s))
                    raw_ax = b.get("topicAxes") or {}
                    if raw_ax.get("enabled") is not None:
                        cur["enabled"] = bool(raw_ax.get("enabled"))
                    if isinstance(raw_ax.get("ratios"), dict):
                        rr = dict(cur.get("ratios") or {})
                        rr.update(raw_ax.get("ratios"))
                        cur["ratios"] = rr
                    if isinstance(raw_ax.get("howItWorks"), dict):
                        hw = dict(cur.get("howItWorks") or {})
                        hw.update(raw_ax.get("howItWorks"))
                        cur["howItWorks"] = hw
                    s["topicAxes"] = axes_mod.normalize({"topicAxes": cur})
                if "topicAxesEnabled" in b:
                    cur = dict(axes_mod.normalize(s))
                    cur["enabled"] = bool(b.get("topicAxesEnabled"))
                    s["topicAxes"] = axes_mod.normalize({"topicAxes": cur})
                # v2.3.36 — 원리·공학 쇼츠 템플릿 토글·생활상식 축 안 비율(0~100%)
                if "howItWorksEnabled" in b or "howItWorksShare" in b:
                    cur = dict(axes_mod.normalize(s))
                    hw = dict(cur.get("howItWorks") or {})
                    if "howItWorksEnabled" in b:
                        hw["enabled"] = bool(b.get("howItWorksEnabled"))
                    if "howItWorksShare" in b:
                        hw["share"] = b.get("howItWorksShare")
                    cur["howItWorks"] = hw
                    s["topicAxes"] = axes_mod.normalize({"topicAxes": cur})
                if "infoImageCap" in b:
                    try:
                        s["infoImageCap"] = max(0, min(100, int(b.get("infoImageCap") or 0)))
                    except Exception:
                        pass
                if "autoComment" in b:
                    s["autoComment"] = bool(b.get("autoComment"))
                # v2.3.57 — 수익화 완전체 13종 스위치·예산
                for _k in ("autoCommentReply", "goldenPublishAuto", "autoPlaylist", "benchmarkQueue",
                           "autoSelfQa"):
                    if _k in b:
                        s[_k] = bool(b.get(_k))
                if "commentReplyMaxPerRun" in b:
                    try:
                        s["commentReplyMaxPerRun"] = max(0, min(20, int(b.get("commentReplyMaxPerRun") or 0)))
                    except Exception:
                        pass
                if "paidExplainBudgetWon" in b:
                    try:
                        s["paidExplainBudgetWon"] = max(0, int(float(b.get("paidExplainBudgetWon") or 0)))
                    except Exception:
                        pass
                if "paidGeminiKey" in b:
                    s["paidGeminiKey"] = str(b.get("paidGeminiKey") or "").strip()
                if "imageEngine" in b and b["imageEngine"] in cost_mod.IMAGE_MODELS:
                    s["imageEngine"] = b["imageEngine"]
                if "hfToken" in b:
                    v = str(b.get("hfToken") or "").strip()
                    if v:
                        s["hfToken"] = v
                if b.get("clearHfToken"):
                    s["hfToken"] = ""
                if "hfPreferred" in b:
                    s["hfPreferred"] = bool(b.get("hfPreferred"))
                if "hfMotion" in b:
                    s["hfMotion"] = bool(b.get("hfMotion"))
                if "imageFallback" in b:
                    s["imageFallback"] = bool(b["imageFallback"])
                if "imageReview" in b:                 # v2.3.9 — 그림 자동 검수(0원 Gemini Vision)
                    s["imageReview"] = bool(b.get("imageReview"))
                if "veoOpening" in b:
                    s["veoOpening"] = bool(b["veoOpening"])
                # v2.3.14 — 유료 그림·오프닝을 화면에서 직접 켜면 '0원 고정'을 풀어 준다
                _clear_free_if_paid(s, b)
                if "openingClips" in b:                # v2.3.11 — 1컷(약 1,000원) / 3컷(약 3,100원)
                    s["openingClips"] = cost_mod.video_clips(b.get("openingClips"))
                if "voiceEngine" in b and b["voiceEngine"] in cost_mod.VOICE_MODELS:
                    s["voiceEngine"] = b["voiceEngine"]
                # v2.3.14 — 0원 자동 성우·Gemini 목소리·0원 고정
                if "voiceAuto" in b:
                    s["voiceAuto"] = bool(b.get("voiceAuto"))
                if "freeOnly" in b:
                    s["freeOnly"] = bool(b.get("freeOnly"))
                if "geminiVoice" in b:
                    v = str(b.get("geminiVoice") or "").strip()
                    s["geminiVoice"] = v if v in gemini_tts_mod.VOICE_NAMES else ""
                if "geminiUseKoVoice" in b:
                    s["geminiUseKoVoice"] = bool(b.get("geminiUseKoVoice"))
                if "geminiTtsModel" in b:
                    v = str(b.get("geminiTtsModel") or "").strip()
                    s["geminiTtsModel"] = v if v in gemini_tts_mod.MODELS else ""
                if "geminiStyle" in b:
                    s["geminiStyle"] = str(b.get("geminiStyle") or "").strip()[:400]
                # v2.3.4 — 다큐 목소리 프로파일(차분한 다큐 남성 기본) · 직접 설정
                if "voiceProfile" in b:
                    key = str(b.get("voiceProfile") or "").strip()
                    s["voiceProfile"] = key if key in speech_mod.VOICE_PROFILES else speech_mod.DEFAULT_VOICE_PROFILE
                    if s["voiceProfile"] != "custom":
                        p = speech_mod.VOICE_PROFILES[s["voiceProfile"]]
                        s["voice"], s["rate"], s["pitch"] = p["voice"], p["rate"], p["pitch"]
                        s["sentencePause"], s["gap"] = p["sentencePause"], p["gap"]
                if "rate" in b:
                    s["rate"] = str(b.get("rate") or "").strip() or s.get("rate", "-6%")
                if "pitch" in b:
                    s["pitch"] = str(b.get("pitch") or "").strip() or s.get("pitch", "-2Hz")
                if "sentencePause" in b:
                    try:
                        s["sentencePause"] = max(0.0, min(0.8, float(b["sentencePause"])))
                    except Exception:
                        pass
                if "gap" in b:
                    try:
                        s["gap"] = max(0.4, min(1.6, float(b["gap"])))
                    except Exception:
                        pass
                if "elevenKey" in b:
                    v = str(b.get("elevenKey") or "").strip()
                    if v:
                        s["elevenKey"] = v
                if b.get("clearElevenKey"):
                    s["elevenKey"] = ""
                if "elevenVoiceId" in b:
                    s["elevenVoiceId"] = str(b.get("elevenVoiceId") or "").strip()
                if "elevenModel" in b and b["elevenModel"]:
                    s["elevenModel"] = str(b.get("elevenModel")).strip()
                if "bgmVolume" in b:
                    try:
                        s["bgmVolume"] = max(0.02, min(0.4, float(b["bgmVolume"])))
                    except Exception:
                        pass
                # v2.3.28 — 일반 다큐 모드로 저장하면 수면 프로파일·감속값을 정리해 정속(+0% / +0Hz)으로
                if story_mod.normalize_mode(s.get("mode")) != "sleep":
                    if str(s.get("voiceProfile") or "") == "sleep_narration":
                        s["voiceProfile"] = speech_mod.DEFAULT_VOICE_PROFILE
                        p = speech_mod.VOICE_PROFILES[s["voiceProfile"]]
                        s["voice"] = p["voice"]
                    s["rate"], s["pitch"] = speech_mod.NORMAL_RATE, speech_mod.NORMAL_PITCH
                    try:
                        s["sentencePause"] = min(speech_mod.NORMAL_PAUSE_MAX,
                                                 float(s.get("sentencePause", speech_mod.NORMAL_PAUSE)))
                    except Exception:
                        s["sentencePause"] = speech_mod.NORMAL_PAUSE
                if "autoUpdate" in b:
                    s["autoUpdate"] = bool(b.get("autoUpdate"))
                if "sceneSec" in b:
                    try:
                        sc = int(b["sceneSec"])
                        if sc in util.PACES:
                            s["sceneSec"] = sc
                    except Exception:
                        pass
                # v2.3.2 — 완성 영상 검수 배달(원드라이브 폴더 · GitHub cmd 브랜치)
                for k in ("shareVideo", "shareOneDrive", "shareGithub", "shareDriveApi"):
                    if k in b:
                        s[k] = bool(b.get(k))
                if "shareKeep" in b:
                    try:
                        s["shareKeep"] = max(1, min(50, int(b["shareKeep"])))
                    except Exception:
                        pass
                if "githubRepo" in b:
                    v = str(b.get("githubRepo") or "").strip()
                    if v:
                        s["githubRepo"] = v
                if "githubBranch" in b:
                    v = str(b.get("githubBranch") or "").strip()
                    if v:
                        s["githubBranch"] = v
                if "githubToken" in b:
                    v = str(b.get("githubToken") or "").strip()
                    if v:
                        s["githubToken"] = v
                if b.get("clearGithubToken"):
                    s["githubToken"] = ""
                util.save_settings(s)
                chk = {"paid": {"ok": None}, "eleven": {"ok": None}, "hf": {"ok": None}}
                if s.get("paidGeminiKey") and b.get("validate", True):
                    chk["paid"] = _validate_paid(s["paidGeminiKey"])
                if s.get("elevenKey") and b.get("validate", True):
                    chk["eleven"] = _validate_eleven(s["elevenKey"])
                if s.get("hfToken") and b.get("validate", True):
                    chk["hf"] = _validate_hf(s["hfToken"])
                return self._json({"ok": True, "state": state_payload(), "check": chk})
            if p == "/api/voices":
                s = util.load_settings()
                key = str(b.get("elevenKey") or "").strip() or s.get("elevenKey") or ""
                return self._json({"ok": True, "voices": eleven_mod.list_voices(key)})
            if p == "/api/estimate":
                s = util.load_settings()
                eng = b.get("imageEngine") or s.get("imageEngine", "free")
                veo = b.get("veoOpening", s.get("veoOpening"))
                veo_clips = b.get("openingClips", s.get("openingClips"))
                vc = b.get("voiceEngine") or s.get("voiceEngine", "free")
                mode = story_mod.normalize_mode(b.get("mode") or s.get("mode"))
                _est_preset = b.get("preset") or b.get("storyPreset") or s.get("storyPreset") or ""
                minutes = _norm_minutes(b.get("minutes"), mode, _est_preset)
                try:
                    sc = int(b.get("sceneSec") or s.get("sceneSec", 12))
                except Exception:
                    sc = s.get("sceneSec", 12)
                if sc not in util.PACES:
                    sc = 12
                return self._json({"ok": True, "estimate": cost_mod.estimate(
                    minutes, eng, bool(veo), vc, sec_per_scene=sc, mode=mode,
                    veo_clips=veo_clips)})
            if p == "/api/topics":
                s = util.load_settings()
                ex = b.get("exclude") or []
                items = script_mod.suggest_topics(s.get("geminiKeys") or [], 5, exclude=ex,
                                                  log=lambda *_: None,
                                                  category=b.get("category") or None)
                return self._json({"ok": True, "topics": items})
            # ---------------------------------------------- v2.1 유튜브
            if p == "/api/update":
                s = util.load_settings()
                if "enabled" in b:
                    s["autoUpdate"] = bool(b.get("enabled"))
                    util.save_settings(s)
                out = {"ok": True}
                if b.get("check"):
                    out["result"] = updater_mod.check_and_update(
                        base=HERE, log=_upd_log, enabled=bool(s.get("autoUpdate", True)), apply=False)
                if b.get("now"):
                    if not _is_idle():
                        return self._json({"error": "영상을 만드는 중에는 업데이트할 수 없습니다. 끝난 뒤 자동으로 진행됩니다."}, 409)
                    out["result"] = updater_mod.check_and_update(
                        base=HERE, log=_upd_log, enabled=bool(s.get("autoUpdate", True)), apply=True)
                    if out["result"].get("status") == "updated":
                        out["restarting"] = True
                        _request_restart()
                out["update"] = updater_mod.status(enabled=bool(util.load_settings().get("autoUpdate", True)))
                return self._json(out)
            if p == "/api/youtube/client":
                _yc = _yt_channel_arg(str(b.get("channelId") or b.get("channel_id") or "").strip())
                if b.get("clear"):
                    yt_mod.clear_client(channel=_yc)
                    return self._json({"ok": True, "youtube": yt_mod.status(b.get("mode"), channel=_yc)})
                try:
                    c = yt_mod.save_client(b.get("json") or b.get("text") or "", channel=_yc)
                except yt_mod.YouTubeError as ex:
                    return self._json({"error": str(ex)}, 400)
                return self._json({"ok": True, "youtube": yt_mod.status(b.get("mode"), channel=_yc),
                                   "projectId": c.get("project_id", ""),
                                   "clientType": c.get("type")})
            if p == "/api/youtube/connect":
                mode = story_mod.normalize_mode(b.get("mode") or util.load_settings().get("mode"))
                _yc = str(b.get("channelId") or b.get("channel_id") or "").strip()
                _yc_arg = _yt_channel_arg(_yc)     # v2.3.43 — channelId·토큰 파일명 → 채널 프로필
                try:
                    flow = yt_mod.connect(
                        log=lambda m: print("[유튜브] " + str(m), flush=True),
                        open_browser=bool(b.get("open", True)), mode=mode, channel=_yc_arg)
                except yt_mod.YouTubeError as ex:
                    return self._json({"error": str(ex)}, 400)
                threading.Thread(target=_yt_wait, args=(flow["state"],), daemon=True).start()
                return self._json({"ok": True, "authUrl": flow["authUrl"],
                                   "redirectUri": flow["redirectUri"], "state": flow["state"],
                                   "youtube": yt_mod.status(mode, channel=_yc_arg)})
            if p == "/api/youtube/code":
                try:
                    yt_mod.complete_manual(
                        b.get("code") or "",
                        log=lambda m: print("[유튜브] " + str(m), flush=True),
                        state=b.get("state") or "")
                except yt_mod.YouTubeError as ex:
                    return self._json({"error": str(ex)}, 400)
                # v2.3.43 — 직접 붙여넣기 완료 뒤에도 지정 채널(channelId)의 상태를 돌려준다
                _yc = str(b.get("channelId") or b.get("channel_id") or "").strip()
                _yc_arg = _yt_channel_arg(_yc)
                return self._json({"ok": True,
                                   "youtube": yt_mod.status(b.get("mode"), verify_net=True,
                                                            channel=_yc_arg)})
            if p == "/api/youtube/disconnect":
                mode = story_mod.normalize_mode(b.get("mode") or util.load_settings().get("mode"))
                _yc = str(b.get("channelId") or b.get("channel_id") or "").strip()
                _yc_arg = _yt_channel_arg(_yc)
                yt_mod.disconnect(log=lambda m: print("[유튜브] " + str(m), flush=True), mode=mode,
                                  channel=_yc_arg)
                yt_mod._reset_status_for_tests()
                return self._json({"ok": True, "youtube": yt_mod.status(mode, channel=_yc_arg)})
            # ---------------------------------------------- v2.3.41 다채널 프로필
            if p == "/api/channels":
                s = util.load_settings()
                act = str(b.get("action") or "summary")
                if act == "add":
                    prof = channels_mod.add_channel(s, b.get("channel") if isinstance(b.get("channel"), dict) else b)
                    return self._json({"ok": True, "channel": prof, "channels": channels_mod.summary(s),
                                       "state": state_payload()})
                if act == "select":
                    prof = channels_mod.set_active(s, b.get("id") or b.get("channelId") or "")
                    if not prof:
                        return self._json({"error": "없는 채널입니다."}, 404)
                    return self._json({"ok": True, "channel": prof, "channels": channels_mod.summary(s),
                                       "state": state_payload()})
                if act == "monetization":
                    prof = channels_mod.set_monetization(
                        s, b.get("id") or b.get("channelId"),
                        subscribers=b.get("subscribers"), watch_hours=b.get("watchHours"),
                        source=str(b.get("source") or "manual"),
                        extra=({"youtube": bool(b.get("youtube"))} if b.get("youtube") is not None else None))
                    if not prof:
                        return self._json({"error": "없는 채널입니다."}, 404)
                    return self._json({"ok": True, "channel": prof, "channels": channels_mod.summary(s)})
                if act == "affiliate":
                    mon = s.get("monetization") if isinstance(s.get("monetization"), dict) else {}
                    aff = mon.get("affiliate") if isinstance(mon.get("affiliate"), dict) else {}
                    if "enabled" in b:
                        aff["enabled"] = bool(b.get("enabled"))
                    if "url" in b:
                        aff["url"] = str(b.get("url") or "").strip()[:300]
                    if "label" in b:
                        aff["label"] = str(b.get("label") or "").strip()[:60]
                    if "disclosure" in b and str(b.get("disclosure") or "").strip():
                        aff["disclosure"] = str(b.get("disclosure")).strip()[:300]
                    mon["affiliate"] = aff
                    s["monetization"] = mon
                    util.save_settings(s)
                    return self._json({"ok": True, "affiliate": mon_mod.affiliate_settings(s),
                                       "slot": mon_mod.affiliate_slot(s)})
                if act == "update":
                    patch = b.get("patch") if isinstance(b.get("patch"), dict) else {
                        k: b.get(k) for k in ("name", "handle", "youtube_channel_id", "client_secrets_path",
                                              "token_path", "axes", "axesNote", "theme", "disclaimer",
                                              "output_dir", "enabled", "daily_limit_guard", "upload_pace")
                        if k in b}
                    prof = channels_mod.update_channel(s, b.get("id") or b.get("channelId"), patch)
                    if not prof:
                        return self._json({"error": "없는 채널입니다."}, 404)
                    return self._json({"ok": True, "channel": prof, "channels": channels_mod.summary(s)})
                return self._json({"ok": True, "channels": channels_mod.summary(s),
                                   "state": state_payload()})
            # ---------------------------------------------- v2.1 완전 자동 모드
            if p == "/api/auto/start":
                code, out = start_auto_batch(b)
                return self._json(out, code)
            if p == "/api/auto/stop":
                batch = BATCHES.get(str(b.get("id") or ""))
                if not batch:
                    return self._json({"error": "없는 자동 작업입니다"}, 404)
                batch.stop()
                return self._json({"ok": True})
            if p == "/api/upload":
                job = JOBS.get(str(b.get("id") or ""))
                if not job or job.status != "done" or not job.result.get("video"):
                    return self._json({"error": "먼저 영상을 완성해 주세요."}, 400)
                mode = story_mod.normalize_mode(job.result.get("mode") or b.get("mode"))
                _chu = str(b.get("channelId") or job.result.get("channelId") or "").strip()
                _chu_arg = "" if _chu in ("", channels_mod.ALGOBOMYEON["id"]) else _chu
                if not _yt_connected(mode, _chu or None):
                    return self._json({"error": "%s 전용 유튜브 채널을 먼저 연결해 주세요. (⚙ 설정 → ④)"
                                                % _channel_log_label(mode, _chu)}, 400)
                action = auto_mod.clamp_action(b.get("action") or "unlisted")
                if action == "local":
                    action = "unlisted"
                publish_at = str(b.get("publishAt") or "").strip() or None
                if action == "scheduled" and not publish_at:
                    return self._json({"error": "예약 발행 시각을 정해 주세요."}, 400)
                if action == "golden" and not publish_at:
                    publish_at = auto_mod.golden_slots(1)[0]
                cur = job.result.get("upload") or {}
                if cur.get("status") in ("running", "done"):
                    return self._json({"error": "이미 업로드했거나 업로드 중입니다."}, 409)
                job.result["upload"] = {"status": "running"}
                if _chu:
                    job.base["channelId"] = _chu
                threading.Thread(target=_manual_upload, args=(job, action, publish_at, mode),
                                 daemon=True).start()
                return self._json({"ok": True, "started": True})
            if p == "/api/share/now":
                # 최근 완성본을 로이에게 다시 보내기 (화면 설정 ⑥ 버튼 · v2.3.2)
                try:
                    limit = max(1, min(5, int(b.get("limit") or 3)))
                except Exception:
                    limit = 3
                s = util.load_settings()
                if not s.get("shareVideo", True):
                    return self._json({"error": "검수 배달이 꺼져 있습니다."}, 400)

                def _go():
                    try:
                        share_mod.backfill(settings=util.load_settings(), limit=limit,
                                           force=True,
                                           log=lambda m: print("  * [검수] " + str(m), flush=True))
                    except Exception as ex:
                        print("  * [검수] 보내기 실패: %s" % str(ex)[:150], flush=True)
                threading.Thread(target=_go, name="hm-share-now", daemon=True).start()
                return self._json({"ok": True, "limit": limit,
                                   "message": "최근 %d편을 보냅니다 (1~2분 걸립니다)" % limit})
            if p == "/api/start":
                with LOCK:
                    if RUNNING.get("id"):
                        return self._json({"error": "이미 작업이 진행 중입니다. 끝나거나 중지된 뒤 다시 눌러 주세요."}, 409)
                text = str(b.get("input") or "").strip()
                _mode_in = story_mod.normalize_mode(b.get("mode") or b.get("style") or util.load_settings().get("mode"))
                minutes = _norm_minutes(b.get("minutes"), _mode_in)
                # v2.2.6 — e북 텍스트·캡처 참고 자료 (주제가 비어도 된다)
                try:
                    ref = _ref_material(b)
                except ValueError as ex:
                    return self._json({"error": str(ex)}, 400)
                if not text and not ref:
                    return self._json({"error": "주제를 입력하거나 참고 자료(e북 텍스트·캡처)를 올려 주세요."}, 400)
                s = util.load_settings()
                if not s.get("geminiKeys"):
                    return self._json({"error": "무료 Gemini API 키를 먼저 넣어 주세요."}, 400)
                if not _engine_ok(s, _mode_in):
                    return self._json({"error": _engine_error(s, _mode_in)}, 400)
                # v2.3.12 — 화면 체크박스를 켠 그대로 돌아가게 (보내지 않으면 저장된 설정)
                veo_on, veo_clips = _veo_override(s, b)
                # v2.3.14 — 0원 고정·성우 엔진
                free_only, paid_ok = _free_override(s, b)
                if story_mod.is_zero_cost(_mode_in):
                    s["imageEngine"] = "local_graphic" if story_mod.is_health(_mode_in) else "free"
                    s["freeOnly"] = True
                    veo_on = False
                if free_only or b.get("paidImage") is False:
                    veo_on = False
                _apply_typecast_voice(s, b)
                if b.get("voiceEngine") is not None or str(b.get("geminiVoice") or "").strip():
                    _apply_voice_choice(s, _voice_override(s, b), b.get("geminiVoice"))
                if b.get("veoOpening") is not None or b.get("openingClips") is not None:
                    s["veoOpening"], s["openingClips"] = veo_on, veo_clips
                if veo_on and not story_mod.is_zero_cost(_mode_in) and not s.get("paidGeminiKey"):
                    return self._json({"error": "오프닝 영상을 쓰려면 유료 Gemini 키가 필요합니다."}, 400)
                job = Job(text, minutes)
                try:
                    sc = int(b.get("sceneSec") or s.get("sceneSec", 12))
                except Exception:
                    sc = s.get("sceneSec", 12)
                if sc not in util.PACES:
                    sc = 12
                s["sceneSec"] = sc
                util.save_settings(s)
                # v2.3.57 — ① 수동 제작도 채널별 포맷 자동 고정(알고보면 TV=curiosity · 머니체크 TV=moneycheck)
                _m_ch_ref = str(b.get("channelId") or b.get("channel_id") or b.get("channel") or "").strip()
                _m_ch = channels_mod.resolve(s, _m_ch_ref) if _m_ch_ref else channels_mod.resolve(s, "")
                _m_preset = story_mod.normalize_preset(
                    b.get("preset") or b.get("storyPreset") or s.get("storyPreset"), _mode_in)
                try:
                    _m_lock = formats_mod.lock_for_channel(_m_ch, _mode_in)
                    if _m_lock.get("locked"):
                        _m_preset = story_mod.normalize_preset(_m_lock.get("preset"), _mode_in)
                except Exception:
                    pass
                # v2.3.60 — 수동 제작도 일상·도시 원리(curiosity)는 5~6분 프로필(300~360초 · 24~28장면)
                if curiosity_mod.is_curiosity_preset(_m_preset):
                    job.minutes = int(pace_mod.CURIOSITY_MINUTES)
                job.base = {"shorts": bool(b.get("shorts", True)), "sceneSec": sc,
                            "keywords": b.get("keywords") or [], "ref": ref,
                            "veoOpening": veo_on, "openingClips": veo_clips,
                            "mode": _mode_in,
                            "storyPreset": _m_preset,
                            "channelId": str((_m_ch or {}).get("id") or ""),
                            "subs": bool(b.get("subs", s.get("storySubs", True))),
                            "autoComment": bool(b.get("autoComment", s.get("autoComment", True)))}
                s["mode"], s["storyPreset"] = job.base["mode"], job.base["storyPreset"]
                util.save_settings(s)
                JOBS[job.id] = job
                with LOCK:
                    RUNNING["id"] = job.id
                threading.Thread(target=run_pipeline, args=(job,), daemon=True).start()
                return self._json({"ok": True, "id": job.id})
            if p == "/api/stop":
                job = JOBS.get(str(b.get("id") or ""))
                if not job:
                    return self._json({"error": "없는 작업입니다"}, 404)
                job.stop.set()
                return self._json({"ok": True})
            if p == "/api/rerender":
                job = JOBS.get(str(b.get("id") or ""))
                if not job:
                    return self._json({"error": "없는 작업입니다"}, 404)
                script_text = str(b.get("script") or "")
                with LOCK:
                    if RUNNING.get("id"):
                        return self._json({"error": "이미 작업이 진행 중입니다."}, 409)
                scenes = script_mod.parse_script(script_text)
                if len(scenes) < 3:
                    return self._json({"error": "대본 형식을 확인해 주세요. '[장면: 검색어 | keyword]' 줄이 필요합니다."}, 400)
                st = util.read_json(os.path.join(job.folder, "작업상태.json"), {})
                plan = {"title": job.result.get("title") or st.get("title") or "역사 다큐",
                        "hook": "", "scenes": []}
                old = (st.get("scenes") or [])
                for i, sc in enumerate(scenes):
                    h, ip, shot = "", "", ""
                    if i < len(old):
                        h = old[i].get("heading") or ""
                        ip = old[i].get("imagePromptEn") or ""
                        shot = old[i].get("shot") or ""
                    scenes[i]["imagePromptEn"] = ip
                    scenes[i]["shot"] = shot
                    plan["scenes"].append({"heading": h, "keyword_ko": sc.get("keyword_ko", ""),
                                           "keyword_en": sc.get("keyword_en", ""),
                                           "imagePromptEn": ip, "shot": shot})
                data = {"pages": st.get("sources") or [], "title": plan["title"],
                        "image_queries": [plan["title"]]}
                newjob = Job(job.input, job.minutes, folder=job.folder)
                newjob.base = {"plan": plan, "shorts": job.base.get("shorts", True)}
                JOBS[newjob.id] = newjob
                with LOCK:
                    RUNNING["id"] = newjob.id
                threading.Thread(target=run_pipeline, args=(newjob, plan, scenes), daemon=True).start()
                return self._json({"ok": True, "id": newjob.id})
            if p == "/api/shorts":
                job = JOBS.get(str(b.get("id") or ""))
                if not job or not job.result.get("video"):
                    return self._json({"error": "먼저 영상을 완성해 주세요."}, 400)
                ffmpeg, ffprobe = util.find_ffmpeg()
                src = os.path.join(job.result["folder"], job.result["video"])
                out = os.path.join(job.result["folder"], "쇼츠_예고편.mp4")
                # 다시 만들 때는 처음 고른 구간을 그대로 쓴다 (v2.2.5)
                start = float(job.result.get("shortsStart") or 0.0)
                total = float(job.result.get("shortsSec") or 0.0)
                sec = max(15.0, total - shorts_mod.CARD_SEC) if total else 51.0
                card = None
                try:
                    card = shorts_mod.make_card(
                        os.path.join(job.result["folder"], "쇼츠_카드.png"),
                        job.result.get("title") or "", line2="본편 전체 보기")
                except Exception:
                    card = None
                video_mod.make_shorts(src, out, ffmpeg, start, sec, card=card,
                                      card_sec=shorts_mod.CARD_SEC if card else 0.0)
                job.result["shorts"] = os.path.basename(out)
                job.result["shortsSec"] = round(sec + (shorts_mod.CARD_SEC if card else 0.0), 1)
                return self._json({"ok": True, "shorts": os.path.basename(out),
                                   "seconds": job.result["shortsSec"], "start": start})
            if p == "/api/open":
                job = JOBS.get(str(b.get("id") or ""))
                folder = (job.folder if job else "") or str(b.get("path") or "")
                try:
                    _root, folder = _safe_output_dir(folder)
                except ValueError as ex:
                    return self._json({"error": str(ex)}, 400)
                res = _open_folder(folder)
                if not res.get("ok"):
                    return self._json({"error": res.get("error") or "폴더를 열지 못했습니다."}, 500)
                return self._json({"ok": True, "folder": folder})
            if p == "/api/open-output":
                # 🗂 영상 폴더 열기 — 완성본이 저장된 폴더를 탐색기로 바로 열어 준다 (v2.2.5)
                code, out = open_output(b)
                return self._json(out, code)
        except script_mod.GeminiError as ex:
            return self._json({"error": str(ex)}, 400)
        except Exception as ex:
            traceback.print_exc()
            return self._json({"error": str(ex)[:300]}, 500)
        return self._json({"error": "없는 경로"}, 404)


def _validate_keys(keys):
    out = []
    for k in keys:
        try:
            g = script_mod.Gemini([k], log=lambda *_: None)
            models = g.discover_models()
            out.append({"key": util.mask_key(k), "ok": True, "models": len(models)})
        except Exception as ex:
            out.append({"key": util.mask_key(k), "ok": False, "error": str(ex)[:120]})
    return out


def _validate_paid(key):
    try:
        models = media_mod.list_models(key)
        return {"ok": True, "models": models[:8], "count": len(models)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:200]}


def _validate_hf(token):
    """Hugging Face 토큰이 살아 있는지 — whoami 로 확인(그림은 생성하지 않는다)."""
    try:
        return img_mod.hf_check(token)
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:200]}


def _validate_eleven(key):
    try:
        voices = eleven_mod.list_voices(key)
        return {"ok": True, "count": len(voices), "voices": voices[:12]}
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:200]}


# ---------------------------------------------------------------- 영상 폴더 열기 (v2.2.5)
# 성재님이 완성된 영상을 찾지 못해 헤맨 원인: cmd.exe(start)를 거치면 시작 폴더(cwd)가
# System32로 잡히면서 엉뚱한 창이 열렸다. 이제는 explorer.exe에 **절대 경로**를 그대로 넘긴다.
OPEN_RUNNER = None          # 테스트에서 갈아끼우는 실행기 (cmd, cwd) -> None


def _explorer_command(path, platform=None):
    """폴더를 여는 명령 — Windows는 explorer.exe 직접 호출(cmd.exe 경유 금지)."""
    plat = platform or sys.platform
    path = os.path.abspath(path)
    if os.name == "nt" and not platform:
        return ["explorer.exe", path]
    if plat.startswith("win"):
        return ["explorer.exe", path]
    if plat == "darwin":
        return ["open", path]
    return ["xdg-open", path]


def _run_detached(cmd, cwd=None):
    """창만 띄우고 기다리지 않는다. explorer.exe는 성공해도 종료코드가 1이라 결과를 보지 않는다."""
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000   # CREATE_NO_WINDOW — 검은 콘솔 창이 깜빡이지 않게
    subprocess.Popen(cmd, cwd=cwd or None, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True, shell=False, **kw)


def _open_folder(path, runner=None):
    """탐색기(또는 OS 기본 파일 관리자)로 폴더를 연다. 실패는 예외 대신 결과로 돌려준다."""
    path = os.path.abspath(path or "")
    if not path or not os.path.isdir(path):
        return {"ok": False, "folder": path, "error": "폴더를 찾지 못했습니다."}
    runner = runner or OPEN_RUNNER or _run_detached
    cmd = _explorer_command(path)
    try:
        runner(cmd, path)
        return {"ok": True, "folder": path, "command": cmd[0]}
    except Exception as ex:
        try:
            if os.name == "nt":
                os.startfile(path)  # noqa: S606 — explorer.exe가 없을 때 마지막 수단
                return {"ok": True, "folder": path, "command": "startfile"}
        except Exception:
            pass
        return {"ok": False, "folder": path, "error": str(ex)[:200]}


def _safe_output_dir(path="", root=None):
    """영상 폴더(OUTPUT_ROOT) 안의 실제 폴더인지 확인한다 — 밖을 열려는 요청은 거절.

    돌려주는 값: (root, folder). 모두 realpath 기준이라 `..`·심볼릭 링크로 빠져나갈 수 없다.
    path가 없으면 영상 폴더 자체를 연다.
    """
    root = os.path.realpath(os.path.abspath(root or util.OUTPUT_ROOT))
    if not path:
        p = root
    else:
        raw = str(path)
        p = raw if os.path.isabs(raw) else os.path.join(root, raw)
        p = os.path.realpath(os.path.abspath(p))
    if p != root and not p.startswith(root + os.sep):
        raise ValueError("영상 폴더 밖의 경로는 열 수 없습니다.")
    if not os.path.isdir(p):
        if p != root:
            raise ValueError("폴더를 찾지 못했습니다.")
        try:
            os.makedirs(root, exist_ok=True)
        except Exception:
            raise ValueError("영상 폴더를 만들지 못했습니다.")
    return root, p


def _latest_output_folder(root=None):
    """영상 폴더에서 가장 최근에 만든 작품 폴더 이름 (없으면 "")."""
    root = os.path.realpath(os.path.abspath(root or util.OUTPUT_ROOT))
    try:
        names = os.listdir(root)
    except Exception:
        return ""
    best, best_t = "", -1.0
    for name in names:
        full = os.path.join(root, name)
        if not os.path.isdir(full):
            continue
        try:
            t = os.path.getmtime(full)
        except OSError:
            continue
        if t > best_t:
            best, best_t = name, t
    return best


def open_output(payload=None, runner=None):
    """POST /api/open-output 본체 — 작업 id·경로·최근 작품 폴더 중 하나를 안전하게 연다."""
    b = payload or {}
    job = JOBS.get(str(b.get("id") or ""))
    wanted = str(b.get("path") or b.get("folder") or "")
    if not wanted and job is not None:
        wanted = job.folder or ""
    latest = ""
    if not wanted and b.get("latest"):
        latest = _latest_output_folder()
        if latest:
            wanted = os.path.join(util.OUTPUT_ROOT, latest)
    try:
        root, folder = _safe_output_dir(wanted)
    except ValueError as ex:
        return 400, {"ok": False, "error": str(ex)}
    res = _open_folder(folder, runner=runner)
    out = {"ok": bool(res.get("ok")), "folder": folder, "name": os.path.basename(folder),
           "root": root, "latest": latest or _latest_output_folder(root)}
    if not res.get("ok"):
        out["error"] = res.get("error") or "폴더를 열지 못했습니다."
        return 500, out
    out["command"] = res.get("command", "")
    return 200, out


# ------------------------------------------------------------------ 자동 업데이트
def _upd_log(msg):
    try:
        print("[업데이트] " + str(msg), flush=True)
    except Exception:
        pass        # 검은 창이 닫혀도 업데이트 감시는 계속 돈다


def _remote_log(msg):
    print("[원격] " + str(msg), flush=True)


def _is_idle():
    """영상 만들기·자동 제작이 돌고 있지 않은가 (자동 업데이트가 적용해도 되는 때인가).

    v2.3.16 — 예전에는 BatchJob.FINISHED(done/error/cancelled)에 없는 상태(partial 등)가 하나라도
    남으면 영원히 '바쁨'이 되어 자동 업데이트가 다시는 적용되지 않았다. 이제는 실제로 도는 작업만 본다.
    """
    if RUNNING.get("id"):
        return False
    for b in list(BATCHES.values()):
        if str(getattr(b, "status", "") or "") in ("running", "uploading"):
            return False
        cur = getattr(b, "current", None)
        if cur is not None and str(getattr(cur, "status", "") or "") == "running":
            return False
    for j in list(JOBS.values()):
        if str(getattr(j, "status", "") or "") == "running":
            return False
    return True


def _request_restart(_info=None):
    """업데이트 적용 후 서버를 스스로 다시 시작한다."""
    UPDATE_REQ["restart"] = True
    httpd = UPDATE_REQ.get("httpd")

    def _shut():
        time.sleep(0.7)
        try:
            if httpd is not None:
                httpd.shutdown()
        except Exception:
            pass

    threading.Thread(target=_shut, daemon=True).start()


def _open_server(first_port=None, tries=None):
    """소켓을 연다. 자동 업데이트로 다시 켜진 경우(v2.3.16)에는 옛 소켓이 잠깐 남아 있어도
    브라우저 탭이 보고 있던 **같은 포트**를 먼저 기다렸다가 잡는다 (탭이 죽은 주소에 남지 않게)."""
    restarted = str(os.environ.get("HM_RESTARTED") or "") == "1"
    first = int(first_port or PORT)
    tries = int(tries or (24 if restarted else 12))
    port = first
    for i in range(tries):
        try:
            return port, ThreadingHTTPServer(("127.0.0.1", port), Handler)
        except OSError:
            # 다시 켜진 직후에는 같은 포트가 풀릴 때까지 조금 기다린다 (0.5초 × 24 = 12초)
            if restarted and i < 12:
                time.sleep(0.5)
                continue
            port = max(first, port) + 1 if port >= first else first + 1
    return None, None


def main():
    util.ensure_dir(util.OUTPUT_ROOT)
    port, httpd = _open_server(PORT)
    if httpd is None:
        print("포트를 열 수 없습니다.")
        return
    UPDATE_REQ["httpd"] = httpd
    url = "http://127.0.0.1:%d" % port
    print("=" * 58)
    print("  영상공장 v%s — 완전 자동 · 유튜브 업로드" % version_mod.VERSION)
    print("  화면: " + url)
    print("  (이 창을 닫으면 프로그램이 종료됩니다)")
    print("=" * 58)
    restarted = str(os.environ.get("HM_RESTARTED") or "") == "1"
    refreshed = updater_mod.mark_started()
    if refreshed.get("applied"):
        print("  * 새 버전 %s 로 업데이트되었습니다." % refreshed["applied"])
        print("  * 열려 있던 화면은 저절로 새로 고쳐집니다 (F5 필요 없음)")
    print("  * 자동 업데이트: 10분마다 확인 (영상 제작 중이면 끝난 뒤 적용)")
    updater_mod.start_background(
        is_idle=_is_idle, log=_upd_log, on_updated=_request_restart,
        # v2.3.13 — 적용 직전에 '업데이트 중'을 상태 보고에 남긴다 (로이 화면에 보인다)
        before_apply=lambda _latest=None: heartbeat_mod.push_once(
            snapshot=_hb_snapshot, status="updating", reason="update"),
        enabled_fn=lambda: bool(util.load_settings().get("autoUpdate", True)))
    # v2.2.1 바탕화면 바로가기 — 없으면 한 번만 조용히 만든다 (C:\히스토리메이커 우선)
    shortcut_mod.ensure_shortcut_async(
        delay=3.0, log=lambda m: print("  * " + str(m), flush=True))
    # v2.2 원격 명령 — 로이가 cmd 브랜치에 올린 명령을 15초마다 확인해 같은 큐에 넣는다
    if util.load_settings().get("remoteCmd", True):
        print("  * 원격 명령: 15초마다 확인 (원격 실행도 이 PC에서 0원)")
        remote_mod.start_background(
            execute=_remote_execute, log=_remote_log,
            is_enabled=lambda: bool(util.load_settings().get("remoteCmd", True)))
    # v2.3.13 실시간 상태 보고 — 로이가 '지금 깔린 버전·작업 상태'를 파일로 바로 읽는다
    if util.load_settings().get("stateReport", True):
        print("  * 실시간 상태: 10분마다 cmd 브랜치 sync/history_state.json 갱신")
        heartbeat_mod.start_background(
            snapshot=_hb_snapshot, log=lambda m: print("  * [상태] " + str(m), flush=True),
            enabled_fn=lambda: bool(util.load_settings().get("stateReport", True)))
    # v2.3.81 — 🐕 이웃 깨우기: 로이창고(로컬 4311)가 멈추면 영상공장이 3분마다 살펴 깨운다 (0원)
    try:
        if roi_wake_mod.enabled(util.load_settings()):
            print("  * 이웃 깨우기: 3분마다 로이창고 상태 확인 — 10분 넘게 멈추면 깨웁니다 (0원)")
            roi_wake_mod.start_background(
                log=lambda m: print("  * [이웃] " + str(m), flush=True),
                settings_fn=util.load_settings)
    except Exception as ex:
        print("  * 이웃 깨우기 시작을 건너둡니다: %s" % str(ex)[:100], flush=True)
    # v2.3.2 완성 영상 검수 배달 — 첫 실행 때 이미 만들어 둔 최근 2~3편도 한 번 보낸다
    if util.load_settings().get("shareVideo", True):
        print("  * 검수 배달: 완성되면 프레임·대본·보고서를 로이에게 보냅니다 "
              "(원드라이브 폴더 → GitHub cmd 브랜치)")
        share_mod.start_backfill(
            log=lambda m: print("  * [검수] " + str(m), flush=True), limit=3)
    # v2.3.16 — 자동 업데이트로 다시 켜진 것이고 같은 주소(포트)면, 이미 열려 있는 탭이 스스로
    #   새로 고치므로 새 창을 또 띄우지 않는다 (창이 두 개로 늘어나 헷갈리는 일 방지).
    #   다만 그 사이 화면이 한 번도 물어보지 않았다면(탭을 닫아 둔 경우) 새로 열어 준다.
    boot_at = time.time()

    def _maybe_open():
        try:
            if restarted and port == PORT and STATE_HITS["at"] >= boot_at:
                return          # 살아 있는 화면이 스스로 새로 고친다
        except Exception:
            pass
        webbrowser.open(url)

    threading.Timer(10.0 if (restarted and port == PORT) else 1.0, _maybe_open).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    try:
        httpd.server_close()
    except Exception:
        pass
    if UPDATE_REQ["restart"]:
        print("\n[업데이트] 새 버전으로 다시 시작합니다…")
        if not updater_mod.restart(os.path.join(HERE, "서버.py")):
            print("[업데이트] 다시 시작하지 못했습니다. 히스토리메이커_실행.bat 으로 다시 켜 주세요.")
            sys.exit(updater_mod.RESTART_CODE)


if __name__ == "__main__":
    main()
