# -*- coding: utf-8 -*-
"""공통 도구: 경로, 설정, 로그, ffmpeg 탐색/설치, 실행."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(BASE, "tools")
OUTPUT_ROOT = os.path.join(BASE, "영상")
SETTINGS_PATH = os.path.join(BASE, "설정.json")

UA = "HistoryMaker/2.2 (personal offline history documentary tool; python-urllib) python-urllib/3.12"
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")


def ensure_dir(p):
    os.makedirs(p, exist_ok=True)
    return p


# ---------------------------------------------------------------- v2.3.76 숫자·단위 낱말 경계
# 성재님 2026-12-29 — 승용차 편 컷 14: 대사 '평범한 4도어 세단'의 숫자 '4' + 단위 '도' 로 잘라
#   콜아웃·치수선에 '4도' 가 떴다(원래 낱말은 '4도어'). '4도' 가 '4도어'의 앞부분이면 숫자로 보지 않는다.
UNIT_TAIL_PARTICLES = (
    "의", "은", "는", "이", "가", "을", "를", "에", "에게", "에서", "으로", "로", "와", "과",
    "도", "만", "까지", "부터", "씩", "쯤", "째", "간", "동안", "정도", "가량", "안팎",
    "이상", "이하", "아래", "넘게", "마다", "나", "마리", "당", "보다", "처럼",
    "입니다", "이에요", "예요", "이다", "인", "라", "다", "죠", "요", "네", "고", "면",
    "서", "밖에", "뿐", "이나", "하며", "하면서", "하고", "하면", "해서", "하게", "입",
    "짜리",
)


def unit_word_boundary(text, end):
    """숫자+단위 매치 끝이 낱말 경계인가 — '4도어'의 '4도'처럼 더 큰 낱말의 앞부분이면 False."""
    t = str(text or "")
    try:
        i = int(end)
    except Exception:
        return True
    if i >= len(t):
        return True
    ch = t[i]
    if not ("가" <= ch <= "힣"):
        return True                       # 공백·문장부호·숫자·영문 = 경계
    rest = t[i:i + 6]
    return any(rest.startswith(p) for p in UNIT_TAIL_PARTICLES)


_TRAILING_PARTICLES = ("의", "에", "에서", "으로", "로", "을", "를", "은", "는", "이", "가",
                       "와", "과", "도", "만", "까지", "부터", "하고", "이나", "보다", "처럼", "마다")


def shorten_words(text, limit=24):
    """v2.3.76 — 설명란 타임스탬프·라벨을 어절 경계에서 자른다.

    '4도어 세단 — 매일 보는 평범한 4도어 세' 처럼 글자 수로 낱말·조사를 중간에서
    끊던 것을 공백 경계로 자르고, 끝에 홀로 남은 조사는 걷어낸다.
    """
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    lim = max(4, int(limit or 24))
    if len(t) <= lim:
        return t.strip(" .·-—:;,")
    cut = t[:lim]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    cut = cut.rstrip(" ,·-—:;")
    parts = cut.rsplit(" ", 1)
    if len(parts) == 2 and parts[1] in _TRAILING_PARTICLES:
        cut = parts[0].rstrip(" ,·-—:;")
    if len(cut) > lim:
        cut = cut[:lim]
    return cut or t[:lim]


def whole_word_at(text, token, limit=14):
    """'4도' 가 대사 '4도어' 의 앞부분일 뿐이면 낱말 전체('4도어')로 — 너무 길면 ''(버림)."""
    t = str(text or "")
    b = str(token or "").strip()
    if not b or not t:
        return b
    i = t.find(b)
    if i < 0:
        return b
    j = i + len(b)
    if j >= len(t) or not ("가" <= t[j] <= "힣"):
        return b
    rest = t[j:j + 6]
    if any(rest.startswith(p) for p in UNIT_TAIL_PARTICLES):
        return b                          # 조사('6개의')는 낱말이 이어진 게 아니다
    k = j
    while k < len(t) and not t[k].isspace() and t[k] not in ",.!?·'\"()[]{}<>:;…—":
        k += 1
    word = t[i:k]
    return word if len(word) <= int(limit) else ""


def safe_name(s, limit=60):
    s = re.sub(r"[\\/:*?\"<>|\r\n\t]", " ", str(s))
    s = re.sub(r"\s+", " ", s).strip().strip(".")
    return (s or "영상")[:limit]


def sha1_text(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default if default is not None else {}


def write_json(path, data):
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)), prefix=".tmp_", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- 설정
DEFAULT_SETTINGS = {
    # 무료 키: 대본·주제 추천 (gemini-*-flash, generateContent)
    "geminiKeys": [],
    # v2.3.18 — 다른 무료 AI(OpenAI 호환) 열쇠가 있으면 Gemini가 응답하지 않을 때 대본을 이어 받는다.
    #   비워 두면 쓰지 않는다(대본은 짧게 나눠 다시 받는 쪽으로 넘어간다). engine/freellm.py
    "freeLlmUrl": "",             # 예: https://api.groq.com/openai/v1
    "freeLlmKey": "",
    "freeLlmModel": "",           # 예: llama-3.3-70b-versatile
    # 유료 키: 그림(Nano Banana)·오프닝 영상(Omni Flash) 전용. 무료 키와 절대 섞지 않는다.
    "paidGeminiKey": "",
    "imageEngine": "free",        # free(0원 AI 그림) | photo(옛 사진+컬러 복원) | hf | nano3 | flash | local_graphic(건강 도표 코드 렌더링)
    # v2.3.29 — 건강창고 실사 사진: 합법 무료 스톡 API 키(없어도 Openverse·Wikimedia Commons 로 동작)
    # v2.3.31 — Pixabay 무료 API 키(사진·영상). 비워 두면 환경변수 PIXABAY_API_KEY 를 읽는다.
    "pixabayKey": "",
    "pexelsKey": "",
    "unsplashKey": "",
    # v2.3.16 — 화풍: cinematic(실사 영화 스틸, 기본) | editorial(옛 편집 다큐 일러스트)
    "imageLook": "cinematic",
    "colorizeAI": True,           # 옛 사진 흑백 → 무료 AI 컬러화(DeOldify 공개 Space) 먼저 시도
    "imageFallback": True,        # 유료 그림 실패 → 위키백과 사진
    "freeImageFallback": "",      # ""=대체 카드(기본) | "wiki"=무료 AI 실패 시 위키백과 사진
    "veoOpening": False,          # 오프닝 움직이는 영상 (유료)
    # v2.3.14 — free=0원 자동(무료 Gemini 키가 있으면 Gemini 다큐 성우 · 없으면 edge-tts) | gemini | elevenlabs
    "voiceEngine": "free",        # free | gemini | elevenlabs
    # v2.3.31 — 🎙 내 녹음 음성 파일(.m4a/.mp3/.wav) 경로. 비어 있으면 AI 성우를 그대로 쓴다.
    "voiceFile": "",
    "voiceAuto": True,            # 'free' 일 때 Gemini 키가 있으면 Gemini(0원)를 먼저 쓴다
    "freeOnly": False,            # 원클릭 0원 고정 — 유료 키·유료 그림·오프닝 영상을 쓰지 않는다
    "geminiVoice": "",            # Gemini 성우 이름(비우면 프로파일 기본 Charon)
    "geminiTtsModel": "",         # 비우면 gemini-3.8-flash-tts → 3.8-flash-lite → 3.1 → 2.5 순
    "geminiStyle": "",            # 말투 지시(비우면 잘듣세 결의 잔잔한 다큐)
    "geminiUseKoVoice": True,     # 확장 보이스 라이브러리의 한국어 남성 낭독 voice 먼저
    "geminiKoVoice": "",
    "elevenKey": "",
    "elevenVoiceId": "",
    "elevenModel": "eleven_multilingual_v2",
    # v2.3.32 — Typecast 공식 성우 (용식 · ssfm-v30 · 200,000자 상한 가드 · -13 LUFS)
    "typecastKey": "",
    "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
    "typecastModel": "ssfm-v30",
    "typecastLufs": -13.0,
    # v2.3.32 — 건강창고 수익화 업로드 페이스 기본값
    #   본편 5~7분(2,000~2,400자) 이틀에 1편 · 쇼츠 28~35초(180~230자) 하루 1편 · upload:false 안전
    "pace": {"enabled": True, "mainEveryDays": 2, "shortsEveryDays": 1,
             "mainCharsMin": 2000, "mainCharsMax": 2400,
             "shortsCharsMin": 180, "shortsCharsMax": 230,
             "shortsSecMin": 28, "shortsSecMax": 35, "upload": False},
    # v2.3.32 — 🏆 황금 3축 주제 자동 로테이션 기본값 (비용 최저·고RPM)
    #   중장년 건강·몸 신호 50% · 연금·절약·생활비·지원금 팁 30% · 집 관리·가전·생활 반전 상식 20%
    # v2.3.36 — 생활상식 20% 축 안에서 기존 생활 주제 ↔ 원리·공학 「시도→실패→해결」 50:50 로테이션
    "topicAxes": {"enabled": True, "ratios": {"health": 50, "money": 30, "home": 20},
                  "howItWorks": {"enabled": True, "share": 50}},
    # v2.3.4 — 레퍼런스(글로비TV 창경궁) 목소리 기준: 차분한 다큐 남성 · 문장 사이 쉼
    # v2.3.28 — 일반 다큐는 정속(+0% · +0Hz) · 문장 사이 0.18초. 느린 프로파일은 수면 낭독(sleep)만.
    "voiceProfile": "doc_male_calm",   # engine/speech.VOICE_PROFILES
    "voice": "ko-KR-InJoonNeural",
    "rate": "+0%",
    "pitch": "+0Hz",
    "sentencePause": 0.18,        # 문장 사이 쉼(초) — 일반 다큐는 0.2초 이하
    "gap": 0.95,                  # 장면 사이 쉼(초)
    # v2.3.28 — 인포그래픽 저비용: 긴 영상·유료 그림에서 그림을 몇 장만 만들어 줌/패닝·오버레이로 재활용
    "infoLowCost": True,
    "infoImageCap": 0,            # 0=자동 (유료 5장 · 20분 이상 8장 · 15분 이상 12장)
    # v2.3.28 — 인포그래픽 화면: 기본은 깔끔 모드(워터마크+큰 자막만). 카드·노란 배지는 선택.
    "infoCards": False,
    "channelName": "역사창고",       # 우상단 채널 워터마크
    "bgmVolume": 0.11,
    "sceneSec": 12,
    # v2.3.0 — 제작 모드: history(역사 다큐·밝은 다큐 일러스트) | story(웹툰·실화 스토리 1인칭)
    "mode": "history",
    "storyPreset": "senior",    # senior(현대 인생사연 기본) | issue(1인칭 이슈·실화) | business(사업·장부 팩트 분석)
    "storySubs": True,          # 스토리 모드 하단 핵심 단어 강조 자막
    # v2.3.44 — 건강창고 실사 컷 가운데 큰 글씨(노란 키워드) 기본 OFF (자막 겹침 방지)
    "healthPhotoText": False,
    "autoComment": True,        # 업로드 뒤 긍정 첫 댓글 자동 게시(고정은 스튜디오에서 1클릭)
    # v2.3.57 — 수익화 완전체 13종 기본값
    "autoCommentReply": True,     # AI 자동 댓글 답글 (무료 Gemini 0원 · force-ssl 없으면 안전 skip)
    "commentReplyMaxPerRun": 3,   # 1회 최대 답글 수
    "goldenPublishAuto": True,    # 새벽 완성 → 저녁 18:30~20:00 황금 시간대 예약 공개
    "paidExplainBudgetWon": 2000, # 유료 그림 편당 예산 상한(원) — 넘으면 하드 차단
    "autoPlaylist": True,         # 채널별 재생목록 자동 분류 (일상·도시 원리 / 생활 금융)
    "benchmarkQueue": True,       # 주간 1~10등 벤치마킹 + 전개 구조 로테이션 큐
    "autoSelfQa": True,           # v2.3.57(14) 👁 0원 자체 AI 눈 검수 (무료 Gemini Vision · 썸네일+콘택트시트)
    # v2.1 완전 자동 모드 — 마지막으로 고른 값 기억
    "autoCount": 1,
    "autoAction": "local",
    "autoInterval": 1,
    "autoHour": 10,
    # 자동 업데이트 (원격 version.json 확인 → 새 버전이면 자동 적용·재기동)
    "autoUpdate": True,
    # v2.2 원격 명령 (로이가 cmd 브랜치에 올린 remote_cmd.json → 이 PC에서 실행, 0원)
    "remoteCmd": True,
    # v2.2.1 바탕화면 바로가기 생성 여부 (한 번만 만든다)
    "shortcutCreated": False,
    # v2.2.2 색깔 아이콘(.ico)을 바로가기에 적용한 버전 — 낡으면 한 번 갱신
    "shortcutIconVersion": "",
    # v2.3.2 완성 영상 검수 배달 — 로이가 직접 볼 수 있게
    "shareVideo": True,          # 완성되면 검수 패키지(프레임·대본·보고서)를 자동으로 보낸다
    "shareOneDrive": True,       # ㉠ 원드라이브·구글드라이브 동기화 폴더 (설정 0)
    "shareGithub": True,         # ㉡ GitHub cmd 브랜치 sync/history_previews (토큰 필요)
    "shareDriveApi": True,       # ㉢ drive_token.json 이 있을 때만
    "githubToken": "",           # GitHub 토큰 (이 PC 설정.json 에만 · 배포 ZIP 미포함)
    "githubRepo": "lsj1266/history-maker",
    "githubBranch": "cmd",
    "shareKeep": 10,             # 동기화 폴더에 남길 최근 편수
    # v2.3.13 실시간 상태 보고 — cmd 브랜치 sync/history_state.json (로이가 바로 읽는다)
    "stateReport": True,
}

ENGINES = ("free", "photo", "nano3", "flash", "local_graphic")
VOICES = ("free", "gemini", "elevenlabs", "typecast")
PACES = (18, 12, 8)


def load_settings():
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(SETTINGS_PATH, {}) or {})
    if isinstance(s.get("geminiKeys"), str):
        s["geminiKeys"] = [k.strip() for k in re.split(r"[\n,;]+", s["geminiKeys"]) if k.strip()]
    s["geminiKeys"] = [k.strip() for k in (s.get("geminiKeys") or []) if k and k.strip()]
    for k in ("paidGeminiKey", "elevenKey", "elevenVoiceId", "elevenModel", "voice"):
        if s.get(k) is None:
            s[k] = ""
    if s.get("imageEngine") not in ENGINES:
        s["imageEngine"] = "free"
    # v2.3.29 — 건강창고 모드의 기본 그림 엔진은 코드 직접 렌더링(local_graphic)
    try:
        from . import story as _story_mod
        if _story_mod.is_health(s.get("mode")) and str(s.get("imageEngine") or "") in ("", "free"):
            pass    # 실행(job) 단계에서 mode 기준으로 local_graphic 고정 (저장값은 건드리지 않는다)
    except Exception:
        pass
    # v2.3.16 — 화풍 정리 (모르는 값이면 실사 기본)
    look = str(s.get("imageLook") or "").strip().lower()
    s["imageLook"] = "editorial" if look in ("editorial", "illustration", "illust", "paint") else "cinematic"
    if s.get("voiceEngine") not in VOICES:
        s["voiceEngine"] = "free"
    # v2.3.14 — 0원 자동 성우(Gemini) 설정 정리
    s["voiceAuto"] = bool(s.get("voiceAuto", True))
    s["freeOnly"] = bool(s.get("freeOnly", False))
    s["geminiUseKoVoice"] = bool(s.get("geminiUseKoVoice", True))
    for k in ("geminiVoice", "geminiTtsModel", "geminiStyle", "geminiKoVoice"):
        if s.get(k) is None:
            s[k] = ""
        else:
            s[k] = str(s.get(k) or "").strip()
    if s.get("geminiVoice") and s["geminiVoice"] not in (
            "Charon", "Orus", "Alnilam", "Algenib", "Gacrux", "Iapetus",
            "Achird", "Sulafat", "Kore", "Aoede"):
        s["geminiVoice"] = ""
    try:
        sc = int(s.get("sceneSec", 12))
    except Exception:
        sc = 12
    s["sceneSec"] = sc if sc in PACES else 12
    s["veoOpening"] = bool(s.get("veoOpening"))
    s["autoComment"] = bool(s.get("autoComment", True))
    # v2.3.57 — 수익화 완전체 13종 기본값 정리
    s["autoCommentReply"] = bool(s.get("autoCommentReply", True))
    try:
        s["commentReplyMaxPerRun"] = max(0, min(20, int(s.get("commentReplyMaxPerRun", 3))))
    except Exception:
        s["commentReplyMaxPerRun"] = 3
    s["goldenPublishAuto"] = bool(s.get("goldenPublishAuto", True))
    try:
        s["paidExplainBudgetWon"] = max(0, int(float(s.get("paidExplainBudgetWon", 2000))))
    except Exception:
        s["paidExplainBudgetWon"] = 2000
    s["autoPlaylist"] = bool(s.get("autoPlaylist", True))
    s["benchmarkQueue"] = bool(s.get("benchmarkQueue", True))
    s["autoSelfQa"] = bool(s.get("autoSelfQa", True))
    try:
        from . import story as story_mod
        s["mode"] = story_mod.normalize_mode(s.get("mode"))
        s["storyPreset"] = story_mod.normalize_preset(s.get("storyPreset"), s["mode"])
    except Exception:
        s["mode"] = "history" if str(s.get("mode")) != "story" else "story"
    s["storySubs"] = bool(s.get("storySubs", True))
    s["healthPhotoText"] = bool(s.get("healthPhotoText", False))
    s["autoUpdate"] = bool(s.get("autoUpdate", True))
    # v2.3.4 — 목소리 프로파일 정규화 (차분한 다큐 남성이 기본)
    try:
        from . import speech as speech_mod
        vp = speech_mod.normalize_voice(s)
        s["voiceProfile"] = vp["profile"]
        s["voice"] = vp["voice"]
        s["rate"] = vp["rate"]
        s["pitch"] = vp["pitch"]
        s["sentencePause"] = vp["sentencePause"]
        s["gap"] = vp["gap"]
    except Exception:
        s["voiceProfile"] = s.get("voiceProfile") or "doc_male_calm"
    s["remoteCmd"] = bool(s.get("remoteCmd", True))
    s["shortcutCreated"] = bool(s.get("shortcutCreated", False))
    s["shortcutIconVersion"] = str(s.get("shortcutIconVersion") or "")
    # v2.3.2 검수 배달
    s["shareVideo"] = bool(s.get("shareVideo", True))
    s["shareOneDrive"] = bool(s.get("shareOneDrive", True))
    s["shareGithub"] = bool(s.get("shareGithub", True))
    s["shareDriveApi"] = bool(s.get("shareDriveApi", True))
    s["githubToken"] = str(s.get("githubToken") or "").strip()
    s["githubRepo"] = str(s.get("githubRepo") or "lsj1266/history-maker").strip()
    s["githubBranch"] = str(s.get("githubBranch") or "cmd").strip()
    try:
        s["shareKeep"] = max(1, min(50, int(s.get("shareKeep", 10))))
    except Exception:
        s["shareKeep"] = 10

    # v2.3.13 — 실시간 상태 보고 (기본 켜짐)
    s["stateReport"] = bool(s.get("stateReport", True))
    s["imageFallback"] = bool(s.get("imageFallback", True))
    try:
        s["bgmVolume"] = float(s.get("bgmVolume", 0.11))
    except Exception:
        s["bgmVolume"] = 0.11
    try:
        ac = int(s.get("autoCount", 1))
    except Exception:
        ac = 1
    s["autoCount"] = ac if ac in (1, 3, 5) else 1
    if s.get("autoAction") not in ("local", "unlisted", "scheduled"):
        s["autoAction"] = "local"
    try:
        ai = int(s.get("autoInterval", 1))
    except Exception:
        ai = 1
    s["autoInterval"] = ai if ai in (1, 2, 3) else 1
    try:
        ah = int(s.get("autoHour", 10))
    except Exception:
        ah = 10
    s["autoHour"] = ah if 0 <= ah <= 23 else 10
    return s


def save_settings(s):
    write_json(SETTINGS_PATH, s)


def mask_key(k):
    k = str(k)
    return (k[:6] + "…" + k[-4:]) if len(k) > 12 else "…"


# ---------------------------------------------------------------- 로그
class Logger:
    def __init__(self, sink=None):
        self.sink = sink
        self.lines = []

    def __call__(self, msg):
        line = time.strftime("%H:%M:%S ") + str(msg)
        self.lines.append(line)
        if len(self.lines) > 400:
            self.lines = self.lines[-400:]
        if self.sink:
            try:
                self.sink(line)
            except Exception:
                pass
        try:
            print(line, flush=True)
        except Exception:
            pass


# ---------------------------------------------------------------- 실행
def run(cmd, cwd=None, log=None, timeout=None, check=False, env=None, banner=None):
    if log:
        log("$ " + " ".join(str(c) for c in cmd[:8]) + (" …" if len(cmd) > 8 else ""))
    e = dict(os.environ)
    if env:
        e.update(env)
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                       encoding="utf-8", errors="replace", env=e)
    if p.returncode != 0:
        tail = (p.stderr or p.stdout or "")[-1200:]
        if log:
            log("! 종료코드 %s: %s" % (p.returncode, tail.replace("\n", " ")[-400:]))
        if check:
            msg = "명령 실패: %s" % tail[-600:]
            if banner is not None:
                msg += "\n영상 엔진: %s" % (banner or "(버전 확인 실패)")
            raise RuntimeError(msg)
    return p


def popen(cmd, cwd=None, env=None):
    e = dict(os.environ)
    if env:
        e.update(env)
    return subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=e,
                            bufsize=1)


def probe_duration(path, ffprobe="ffprobe"):
    try:
        p = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration",
                            "-of", "default=nw=1:nk=1", path],
                           capture_output=True, text=True, timeout=60)
        return float((p.stdout or "0").strip().splitlines()[0])
    except Exception:
        return 0.0


# ---------------------------------------------------------------- ffmpeg
def _ffmpeg_candidates():
    cands = []
    if os.environ.get("FFMPEG_BIN"):
        cands.append(os.environ["FFMPEG_BIN"])
    exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    for sub in ("ffmpeg/bin", "ffmpeg", "bin"):
        cands.append(os.path.join(TOOLS, sub, exe))
    w = shutil.which("ffmpeg")
    if w:
        cands.append(w)
    return cands


def find_ffmpeg(log=None):
    """(ffmpeg, ffprobe) 경로. 없으면 자동으로 0원 정적 빌드를 내려받는다."""
    for c in _ffmpeg_candidates():
        if c and os.path.isfile(c):
            d = os.path.dirname(c)
            fp = os.path.join(d, "ffprobe.exe" if os.name == "nt" else "ffprobe")
            return c, (fp if os.path.isfile(fp) else "ffprobe")
    ff = download_ffmpeg(log)
    if ff:
        return ff
    raise RuntimeError("ffmpeg를 찾지 못했습니다. 자동 설치도 실패했습니다. "
                       "https://www.gyan.dev/ffmpeg/builds/ 에서 받아 tools\\ffmpeg\\bin 에 넣어 주세요.")


def download_ffmpeg(log=None):
    if os.name != "nt":
        return None
    dest = os.path.join(TOOLS, "ffmpeg")
    ensure_dir(dest)
    urls = [
        "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
        "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/ffmpeg-master-latest-win64-gpl.zip",
    ]
    zpath = os.path.join(TOOLS, "ffmpeg_download.zip")
    for url in urls:
        try:
            if log:
                log("ffmpeg가 없어 자동으로 내려받습니다 (약 100MB, 1회만)…")
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=90) as r, open(zpath, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                last = 0
                while True:
                    chunk = r.read(1024 * 512)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if log and total and got - last > total / 10:
                        last = got
                        log("  … %d%%" % int(got * 100 / total))
            with zipfile.ZipFile(zpath) as z:
                for n in z.namelist():
                    base = os.path.basename(n)
                    if base in ("ffmpeg.exe", "ffprobe.exe"):
                        with z.open(n) as src, open(os.path.join(dest, base), "wb") as out:
                            shutil.copyfileobj(src, out)
            try:
                os.remove(zpath)
            except Exception:
                pass
            ff = os.path.join(dest, "ffmpeg.exe")
            fp = os.path.join(dest, "ffprobe.exe")
            if os.path.isfile(ff):
                if log:
                    log("ffmpeg 준비 완료: " + ff)
                return ff, (fp if os.path.isfile(fp) else "ffprobe")
        except Exception as ex:
            if log:
                log("ffmpeg 내려받기 실패(%s): %s" % (url.split("/")[2], ex))
    return None


_VER = {}
_BANNER = {}

# Windows 명령줄 길이 한계(cmd.exe 8191자 · CreateProcess 32767자)보다 넉넉히 아래로 잡은 안전선.
# 필터는 파일이 아니라 명령줄에 그대로 넣으므로, 이 값을 넘지 않게 묶음을 쪼갠다.
MAX_CMD = 6000


def ffmpeg_version(ffmpeg):
    """(major, minor). 'ffmpeg version n9.0.2-…' 같은 git 빌드 숫자도 읽는다."""
    if ffmpeg in _VER:
        return _VER[ffmpeg]
    v = (0, 0)
    for line in (ffmpeg_banner(ffmpeg) or "").splitlines():
        m = re.search(r"ffmpeg version\s+n?(\d+)\.(\d+)", line)
        if m:
            v = (int(m.group(1)), int(m.group(2)))
            break
    _VER[ffmpeg] = v
    return v


def ffmpeg_banner(ffmpeg):
    """`ffmpeg -version` 첫 줄 — 실패 로그에 함께 남겨 진단을 쉽게 한다."""
    if ffmpeg in _BANNER:
        return _BANNER[ffmpeg]
    line = ""
    try:
        p = subprocess.run([ffmpeg, "-version"], capture_output=True, text=True,
                           timeout=30, encoding="utf-8", errors="replace")
        out = (p.stdout or "") + "\n" + (p.stderr or "")
        first = [ln.strip() for ln in out.splitlines() if ln.strip()]
        line = first[0] if first else ""
        if line and "ffmpeg version" not in line.lower():
            # 첫 줄이 안내 문구인 빌드도 있어 'ffmpeg version' 줄을 우선한다
            for ln in first[:5]:
                if "ffmpeg version" in ln.lower():
                    line = ln
                    break
    except Exception:
        line = ""
    _BANNER[ffmpeg] = line
    return line


def filter_complex_args(ffmpeg, text):
    """필터 그래프를 명령줄에 직접 넘기는 인자.

    '파일에서 필터 읽기' 옵션(필터 스크립트 경로)은 ffmpeg 8에서 제거됐고, ffmpeg 7의
    대체 문법(-/filter_complex)도 빌드에 따라 없으며, 구버전·특수 빌드(imageio-ffmpeg 등)에는
    아예 없다. 인라인 -filter_complex 는 ffmpeg 2.x부터 모든 빌드에 있으므로 이것만 쓴다.
    긴 그래프는 호출부에서 묶음을 쪼개 MAX_CMD 아래로 유지한다.
    """
    return ["-filter_complex", text]


def cmd_length(cmd):
    """명령줄 길이(따옴표·공백 포함 추정). Windows 한계와 비교하는 데 쓴다."""
    return sum(len(str(c)) + 3 for c in cmd)
