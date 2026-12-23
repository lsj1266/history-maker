# -*- coding: utf-8 -*-
"""v2.3.29 — 💪 「건강·운동 스틱맨·도표」 모드 (0원 · 코드 직접 렌더링 · AI 그림 0%).

성재님 2026-12-19 "히스토리 에넣어봐" — 유튜브 「건강시간」(@건강시간) 스타일의
0원 건강·생활운동 인포그래픽 모드.

 · 외부 AI 그림 서버 0% 의존 — 어떤 장면도 AI 그림을 부르지 않는다(404 폴백으로
   서양 집·현대 주방이 섞이는 일 자체가 없다). imageEngine 은 local_graphic 고정.
 · 모든 장면을 Pillow 로 직접 그리는 1920×1080 다크/아이보리 인포그래픽 컷으로 만든다.
   - 동작/자세 스틱맨 도해 (올바른 자세 vs 틀린 자세 · 운동 전/후)
   - 비교 막대그래프 · 꺾은선 그래프
   - 단계별 체크리스트 · 30일 루틴 타임라인 카드
   - 큰 핵심 숫자 강조
   - 하단 선명한 큰 자막(오버레이 PNG · 0원)
 · 대본은 건강시간 공식: 후킹 질문 → 통념 반전 → 정확한 루틴(예: 10초×6세트) →
   비교 수치 → 1인 내레이터 설명체. 질병 치료·완치 효능 과장은 넣지 않는다.
 · 유튜브 설명란 타임스탬프는 설계도 장면 제목에서 자동으로 만든다.

이 모듈은 순수 그리기·문자열·정규화만 둔다(서버·UI·네트워크 없이 시험 가능).
"""
import hashlib
import html
import json
import math
import os
import re
import urllib.parse
import urllib.request

from .util import ensure_dir

MODE = "health"
DEFAULT_PRESET = "squat"
# v2.3.29 — 건강 모드 채널 이름은 역사창고와 분리(우상단 워터마크·기본 채널명)
# v2.3.32 — 성재님 확정: 채널 이름 '건강창고' → '알고보면 TV' (@algobomyeon_tv)
#   기존 저장값 '건강창고'·'알고보면'(이전 개명)은 호환 유지 — 새 기본값으로 올린다.
DEFAULT_CHANNEL_NAME = "알고보면 TV"
CHANNEL_HANDLE = "@algobomyeon_tv"
LEGACY_CHANNEL_NAMES = ("건강창고", "알고보면")
W, H = 1920, 1080
XFADE = 0.8
SUB_MARGIN_B = 24
SUB_LIMIT = 24               # 자막 한 조각 최대 글자 수 (2줄로 나뉜다)
FOOTER_NOTE = "참고용 건강 정보 · 질병의 진단·치료를 대신하지 않습니다"
# v2.3.32 — 성재님 "건강영상이니까 영상을밝게만들어"
#   건강창고 실사 사진은 밝은 자연광·화이트·따뜻한 톤만 고른다(저조도·어두운 사진 제외).
HEALTH_BRIGHT_MIN = 58.0       # 이보다 어둡면 저조도 사진 — 쓰지 않는다 (v2.3.31 22 → 58)
HEALTH_BRIGHT_GOOD = 105.0     # 이 이상이면 밝은 자연광 사진 — 바로 고른다 (70 → 105)
HEALTH_BRIGHT_WORDS = ("bright natural light", "sunny white", "warm daylight")
HEALTH_BRIGHT_WARM_WORDS = ("bright", "natural light", "sunny", "daylight", "white", "warm")
# v2.3.35 — 장편 화면 반복 제거 · 자막↔화면 1:1 매칭
LONGFORM_MIN_CUTS = 30          # 이 컷 수 이상이면 장편 — 전체 영상 자산 중복 금지 + 동적 검색 풀
SEARCH_PER_PAGE_MIN = 20        # 장편 동적 per_page 하한
SEARCH_PER_PAGE_MAX = 50        # 장편 동적 per_page 상한
MAX_SEARCH_PAGES_SHORT = 2      # 짧은 영상: 검색어당 페이지 상한
MAX_SEARCH_PAGES_LONG = 4       # 장편: 검색어당 페이지 상한 (후보 고갈 시 더 깊게)
SUBTITLE_MATCH_MIN = 0.34       # 자막 검색어 핵심 낱말 ∩ Pixabay 태그 최소 겹침 비율
SUBTITLE_MATCH_WARN = 0.80      # 자막-화면 일치율이 이 아래면 경고 로그
ASSET_REUSE_MAX_RATIO = 0.05    # 진짜 고갈 시 허용하는 자산 재사용 상한(전체 컷 대비)
VIDEO_EVERY = 4                 # 장편 실사 컷 중 몇 번째마다 Pixabay 영상 클립을 섞을지(기본 ON·실패 시 사진)
# v2.3.33 — 첫 화면(0.0초·썸네일 프레임) 밝기 보장 · 성재님 "첫화면이 어두워"
FIRST_FRAME_MIN = 120.0       # 첫 장면 사진 최소 평균 휘도 (저조도·역광·실내 어두운 사진 제외)
FIRST_FRAME_GOOD = 150.0      # 이 이상이면 화사한 자연광 — 더 찾지 않는다
FIRST_FRAME_EXCLUDE_WORDS = ("silhouette", "backlit", "backlight", "back light", "dark room",
                             "dim", "night", "midnight", "sunset", "dusk", "dawn",
                             "candle", "moody", "low key", "low-key", "black background")
FIRST_FRAME_BRIGHT = 1.16     # 첫 장면 사진 밝기 ×1.16 (+0.08 보정 상당)
FIRST_FRAME_SATURATION = 1.13 # 첫 장면 채도 ×1.13 (×1.10 보정 이상)

# ------------------------------------------------------------------ 프리셋
PRESETS = {
    "squat": {
        "label": "스쿼트 10주 — 하체·엉덩이 변화",
        "desc": "스쿼트 10주, 왜 엉덩이가 3배 차이 날까? — 자세와 세트 수를 숫자로 비교하는 건강 도표",
        "topicHints": ["스쿼트 10주, 왜 엉덩이가 3배 차이 날까?",
                       "매일 스쿼트 10초×6세트 — 30일 루틴",
                       "스쿼트 자세: 무릎만 쓰는 사람 vs 엉덩이를 쓰는 사람"],
    },
    "core": {
        "label": "플랭크·코어 — 허리·복부 30일",
        "desc": "플랭크 30초, 허리가 아픈 사람과 배가 아픈 사람 — 같은 자세 다른 결과를 도표로",
        "topicHints": ["플랭크 30초, 왜 허리가 아픈 사람이 있을까?",
                       "매일 플랭크 30초×3세트 — 30일 루틴",
                       "코어 운동: 플랭크 vs 윗몸일으키기"],
    },
    "walk": {
        "label": "걷기·유산소 — 10주 체력 변화",
        "desc": "걷기 30분, 같은 시간인데 몸이 바뀌는 이유 — 걷기 자세와 주간 루틴을 도표로",
        "topicHints": ["걷기 30분, 똑바로 걷는 사람 vs 고개 숙인 사람",
                       "하루 30분 걷기 — 10주 변화 루틴",
                       "주 150분 걷기, 어떻게 채울까?"],
    },
    "posture": {
        "label": "자세 교정·스트레칭 — 거북목·라운드숄더",
        "desc": "하루 15분 스트레칭, 굳은 목과 어깨가 풀리는 이유 — 자세 도해와 체크리스트",
        "topicHints": ["거북목 자세 vs 바른 자세 — 하루 15분 스트레칭",
                       "하루 15분 목·어깨 스트레칭 루틴",
                       "라운드숄더, 어깨를 뒤로 펴는 3가지 동작"],
    },
}
PRESET_KEYS = tuple(PRESETS)

_PRESET_ALIAS = {"스쿼트": "squat", "하체": "squat", "엉덩이": "squat",
                 "플랭크": "core", "코어": "core", "복부": "core", "허리": "core",
                 "걷기": "walk", "유산소": "walk", "산책": "walk",
                 "자세": "posture", "스트레칭": "posture", "거북목": "posture",
                 "라운드숄더": "posture"}


def normalize_preset(preset, default=DEFAULT_PRESET):
    p = str(preset or "").strip().lower()
    if p in PRESETS:
        return p
    if p in _PRESET_ALIAS:
        return _PRESET_ALIAS[p]
    for k, v in PRESETS.items():
        if p and (p == v["label"].lower() or p in v["label"].lower()):
            return k
    return default if default in PRESETS else DEFAULT_PRESET


def preset_label(preset):
    return PRESETS[normalize_preset(preset)]["label"]


def preset_topic_hints(preset):
    return list(PRESETS[normalize_preset(preset)]["topicHints"])


def preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in PRESETS.items()]


# ------------------------------------------------------------------ 색 (다크 / 아이보리)
THEMES = {
    "dark": {
        "bg_top": (9, 17, 30), "bg_bot": (18, 33, 56),
        "card": (21, 36, 58), "card_line": (52, 78, 116),
        "text": (244, 248, 255), "sub": (170, 188, 216), "muted": (126, 146, 178),
        "accent": (255, 200, 61), "good": (52, 211, 153), "bad": (248, 113, 113),
        "blue": (96, 165, 250), "track": (36, 56, 88), "ink": (246, 250, 255),
        "floor": (104, 128, 166), "grid": (40, 62, 96), "chip": (28, 46, 74),
    },
    "ivory": {
        "bg_top": (251, 247, 237), "bg_bot": (240, 231, 212),
        "card": (255, 255, 255), "card_line": (212, 202, 180),
        "text": (22, 32, 46), "sub": (74, 88, 106), "muted": (122, 132, 146),
        "accent": (216, 84, 18), "good": (14, 148, 108), "bad": (206, 62, 62),
        "blue": (37, 99, 196), "track": (232, 224, 204), "ink": (22, 32, 46),
        "floor": (172, 160, 136), "grid": (224, 214, 192), "chip": (244, 237, 222),
    },
}
THEME_KEYS = ("dark", "ivory")


def theme_of(name, default="dark"):
    n = str(name or "").strip().lower()
    if n in THEMES:
        return n
    if n in ("light", "cream", "white", "밝", "아이보리"):
        return "ivory"
    if n in ("night", "navy", "black", "어두", "다크"):
        return "dark"
    return default


# ------------------------------------------------------------------ 실사 사진 (합법·무료 스톡 · 0원)
# v2.3.29 — 성재님 "실사가 들어가야지": AI 그림 서버는 절대 부르지 않고,
#   합법·무료 실사 사진(Pexels·Unsplash 키가 있으면 최우선 → Openverse(CC 라이선스 집계)
#   → Wikimedia Commons 공개 사진)을 자동 매칭해 배경으로 깐다. 다운로드 실패·검색 0건이면
#   조용히 코드 도표(다크/아이보리)로 대체 — 제작은 절대 멈추지 않는다.
PHOTO_UA = ("history-maker-health/2.3.29 (https://github.com/lsj1266/history-maker; "
            "contact: lsj1266@users.noreply.github.com)")
_LAST_NET = {"t": 0.0}
_NET_MIN_GAP = 0.7          #Wikimedia/Openverse 예의 — 요청 사이 최소 간격(초)
_STOP_TOKENS = ("exercise", "exercises", "fitness", "workout", "workouts", "gym", "home",
                "woman", "women", "man", "men", "person", "people", "the", "and", "for",
                "with", "outdoor", "outdoors", "park", "mat", "training", "healthy", "health",
                # v2.3.35 — 밝은 톤 수식어는 자막-화면 관련도 계산에서 빼고 실제 주제 낱말만 본다
                "bright", "natural", "light", "sunny", "white", "warm", "daylight")
_TONE_TOKENS = ("bright", "natural", "light", "sunny", "white", "warm", "daylight")
PRESET_PHOTO_QUERIES = {
    "squat": ["squat exercise gym", "barbell squat fitness", "bodyweight squat home workout",
              "leg workout gym", "glute bridge exercise", "kettlebell squat training",
              "fitness workout dumbbell", "home workout exercise mat"],
    "core": ["plank exercise fitness", "core workout mat", "abs exercise gym",
             "sit up exercise mat", "stretching mat workout", "yoga mat fitness",
             "personal trainer core", "home workout abs"],
    "walk": ["running outdoors park", "walking path morning", "jogging trail woman",
             "hiking trail walking", "sneakers walking outdoors", "park bench walking",
             "stretching outdoors park", "morning walk city"],
    "posture": ["stretching exercise woman", "yoga stretch mat", "neck shoulder stretch",
                "office desk posture", "back pain stretching", "physiotherapy shoulder",
                "desk laptop posture", "yoga class stretching"],
}
# v2.3.30 — 실사 사진 풀 확대: 어느 프리셋에도 쓸 수 있는 0원 무료 스톡 검색어
GENERIC_PHOTO_QUERIES = ("fitness exercise gym", "workout training", "healthy lifestyle",
                         "stretching fitness", "home workout", "running track")
# v2.3.30 — 대본 문장의 한국어 키워드 → 무료 스톡 검색어(영어). 문장마다 다른 사진을 찾는다.
KO_EN_TERMS = (
    ("스쿼트", "squat"), ("플랭크", "plank"), ("런지", "lunge"), ("푸시업", "push up"),
    ("브리지", "glute bridge"), ("윗몸", "sit up"), ("크런치", "crunch"),
    ("무릎", "knee"), ("엉덩이", "glute hip"), ("허벅지", "thigh"), ("종아리", "calf"),
    ("어깨", "shoulder"), ("목", "neck stretch"), ("허리", "back"), ("복부", "abs core"),
    ("코어", "core"), ("근육", "muscle training"), ("하체", "leg workout"),
    ("자세", "posture"), ("호흡", "breathing"), ("루틴", "workout routine"),
    ("세트", "gym set"), ("휴식", "rest stretching"), ("스트레칭", "stretching"),
    ("걷기", "walking"), ("산책", "walking outdoors"), ("달리기", "running"),
    ("조깅", "jogging"), ("유산소", "cardio"), ("체력", "fitness stamina"),
    ("운동화", "sneakers"), ("아침", "morning"), ("집에서", "home workout"),
    ("매일", "daily exercise"), ("30일", "30 day challenge"), ("10주", "10 week"),
    ("1분", "one minute exercise"), ("체중", "body weight scale"), ("물", "water bottle"),
    ("단백질", "protein food"), ("식단", "healthy meal"), ("수면", "sleep"),
)
# v2.3.33 — 대본의 핵심 동작·소재 → 전용 실사 검색어 (일반 건강·빵·식탁 사진보다 우선)
#   성재님 "그리고 의자 스쿼드 와 해당사진이 들어가면좋을듯" · "첫째.둘째. ..해당사진"
ACTION_QUERIES = (
    (("의자 스쿼트", "의자스쿼트", "체어 스쿼트", "의자에서 일어", "앉았다 일어",
      "의자에 앉아", "의자 운동", "의자에서 앉"), "senior chair squat exercise"),
    (("허벅지", "다리 근육", "다리 운동", "하체 운동", "하체 근육", "다리 힘"),
     "senior leg exercise"),
    (("벌떡", "기상", "침대에서", "아침에 일어", "잠에서 깨", "아침에 눈을",
      "일으켜 앉", "상체를 일으", "침대에서 일어"),
     "morning wake up bed senior"),
    (("물 마시", "물을 마시", "물 한 잔", "물을 한 잔", "물 한잔", "물을 한잔", "물마시",
      "수분 보충"), "drinking water glass morning"),
    (("산책", "걷기", "걸어", "걷는", "만보", "만 보"), "senior walking park"),
    (("계단",), "stairs walking senior"),
    (("까치발", "발뒤꿈치 들", "종아리 들", "종아리 운동"), "calf raise exercise senior"),
    (("플랭크",), "plank exercise senior"),
    (("스트레칭", "목 돌리", "어깨 돌리"), "senior stretching exercise"),
    (("스쿼트",), "squat exercise senior"),
    (("혈압",), "blood pressure check senior"),
    (("재활", "물리치료"), "senior physical therapy exercise"),
    (("단백질", "달걀", "계란", "두부"), "protein food healthy"),
    (("숙면", "수면", "잠들"), "senior sleeping bed night"),
    (("아침 식사", "아침밥", "아침 식탁"), "healthy breakfast senior"),
    # v2.3.35 — 자막 문장의 실제 동작·사물·상황 개념을 넓게 매칭 (자막↔화면 1:1)
    (("발목", "발끝", "까딱", "종아리 근육", "종아리 펌프"), "senior ankle foot exercise"),
    (("누워", "누운", "침대에", "침대 위"), "senior lying in bed morning"),
    (("걸터앉", "침대 끝", "침대 가장자리", "앉아서 30초", "앉은 자리"),
     "senior sitting on bed edge"),
    (("일어서", "서서", "서 있", "제자리 걷", "바닥에 두 발"), "senior standing balance"),
    (("어지럽", "어지럼", "캄캄", "까매", "기립성"), "senior dizzy vertigo"),
    (("넘어지", "넘어질", "골절", "낙상"), "senior balance walking cane"),
    (("혈관", "혈액", "피가", "피를", "순환"), "blood circulation heart"),
    (("혈압",), "doctor blood pressure monitor"),
    (("약을", "약효", "혈압약", "이뇨제", "복용", "약은"), "senior medicine pills water"),
    (("병원", "진료", "의사", "상담", "진단"), "doctor consultation senior"),
    (("수분", "탈수", "갈증", "물을 아끼", "물을 끊"), "drinking water glass morning"),
    (("물병", "침대 옆", "물 한 병"), "water bottle bedside"),
    (("화장실",), "senior bathroom morning"),
    (("세수",), "washing face bathroom sink"),
    (("겨울", "찬 공기", "추운", "기온", "추위"), "winter morning sunlight"),
    (("해 뜨", "해가 뜨", "햇살", "창문", "아침 햇"), "morning sunlight window"),
    (("숨을", "호흡", "숨이", "깊게 숨"), "senior deep breathing"),
    (("루틴", "습관", "매일"), "healthy morning routine senior"),
    (("거북목", "라운드숄더", "바른 자세"), "posture correction stretching"),
    (("심장", "맥박"), "heart health pulse senior"),
    (("구독", "좋아요"), "senior couple smiling"),
    # 기상·침대 문장은 '침대방/아침 기상' 보조 검색어도 함께 (스티어링 예: 침대에서 상체를 일으키기)
    (("침대에서", "상체를 일으", "일어나 앉", "기상 직후"), "bedroom morning wake up"),
    # 황금 3축(연금·절약·생활비·지원금·생활 반전) 공통 개념
    (("연금", "국민연금", "연금저축", "노후 자금", "퇴직금", "퇴직"),
     "senior pension retirement planning"),
    (("지원금", "보조금", "수당", "환급", "지원 제도"), "government subsidy paperwork"),
    (("전기요금", "가스요금", "공과금", "통신비", "절약", "절전"), "utility bill savings home"),
    (("건강보험", "병원비", "실비", "의료비"), "health insurance documents"),
)
# 운동·동작 설명 구간에 들어오면 안 되는 무관한 음식 사진 (빵·버터·아침상 등)
FOOD_OFFTOPIC_WORDS = ("bread", "butter", "toast", "bakery", "pastry", "croissant", "bagel",
                       "pancake", "cereal", "jam", "cheese board", "breakfast table",
                       "breakfast in bed", "dining table", "table setting", "dessert", "cake",
                       "donut", "doughnut", "sandwich", "burger", "pizza", "pasta", "noodle",
                       "coffee break", "brunch")
EXERCISE_QUERY_WORDS = ("exercise", "workout", "squat", "walking", "walk", "stretch",
                        "leg", "thigh", "calf", "plank", "stairs", "training", "gym",
                        "physical therapy", "posture", "muscle", "cardio", "yoga", "core",
                        "sit to stand", "chair")
# 이미 운동 검색어가 있으면 덮지 않는 범용 동작 검색어
GENERIC_ACTION_QUERIES = ("squat exercise senior", "plank exercise senior",
                          "senior stretching exercise")


def action_queries(text, limit=2):
    """대본 문장의 핵심 동작·소재 → 전용 실사 검색어 목록 (앞쪽이 가장 구체적)."""
    t = str(text or "")
    out = []
    for keys, q in ACTION_QUERIES:
        if any(k in t for k in keys) and q not in out:
            out.append(q)
            if len(out) >= limit:
                break
    return out


def _is_exercise_query(query):
    q = str(query or "").lower()
    return any(w in q for w in EXERCISE_QUERY_WORDS)


def _is_food_offtopic(rec):
    hay = " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()
    return any(w in hay for w in FOOD_OFFTOPIC_WORDS)


def _is_dark_first_frame(rec):
    hay = " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()
    return any(w in hay for w in FIRST_FRAME_EXCLUDE_WORDS)


# v2.3.35 — 자막과 무관한 음식·사물이 화면에 끼어들지 않게 하는 부정 태그 필터
_EXTRA_FOOD_WORDS = ("fast food", "fried chicken", "hamburger", "hot dog", "sushi", "ramen",
                     "cookie", "chocolate", "candy", "ice cream", "popcorn", "snack",
                     "alcohol", "beer glass", "wine glass", "cocktail", "whiskey",
                     "cigarette", "smoking", "cigar", "soda can", "soft drink")
JUNK_FOOD_WORDS = ("burger", "pizza", "cake", "donut", "doughnut", "candy", "chocolate",
                   "cookie", "ice cream", "alcohol", "beer", "wine", "cocktail",
                   "whiskey", "cigarette", "smoking", "soda", "fried chicken")
OBJECT_OFFTOPIC_WORDS = ("automobile", "motorcycle", "airplane", "aircraft", "locomotive",
                         "cargo ship", "cruise ship", "firearm", "handgun", "rifle",
                         "pistol", "weapon", "casino", "slot machine", "dinosaur")
FOOD_QUERY_WORDS = ("protein", "breakfast", "food", "meal", "egg", "tofu", "eat", "dish")


def _query_allows_food(query):
    """단백질·아침식사처럼 음식 자체가 주제인 검색어에서만 음식 사진을 허용한다."""
    q = str(query or "").lower()
    return any(w in q for w in FOOD_QUERY_WORDS)


def _is_offtopic(rec, query=""):
    """v2.3.35 — 자막 주제와 무관한 음식·사물 태그 차단.

    운동·동작·의료·수분 같은 구간에서는 빵·버터·피자·술·담배·자동차 같은 태그를 버린다.
    음식 검색어(단백질·아침식사)에서는 음식은 허용하되 정크푸드·술·담배는 계속 막는다.
    """
    hay = " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()
    if not hay.strip():
        return False
    if any(w in hay for w in OBJECT_OFFTOPIC_WORDS):
        return True
    if _query_allows_food(query):
        return any(w in hay for w in JUNK_FOOD_WORDS)
    return any(w in hay for w in FOOD_OFFTOPIC_WORDS) or any(w in hay for w in _EXTRA_FOOD_WORDS)


def _query_keywords(query):
    """검색어에서 밝은 톤 수식어·불용어를 뺀 주제 핵심 낱말 목록."""
    q = str(query or "").lower()
    toks = [w for w in re.split(r"[^a-z0-9가-힣]+", q) if len(w) >= 3]
    core = [w for w in toks if w not in _STOP_TOKENS and w not in _TONE_TOKENS]
    return core or toks


def _subtitle_relevance(query, rec):
    """v2.3.35 — 자막 검색어 핵심 낱말 ∩ Pixabay 태그 겹침 비율(0~1).

    태그가 없으면 제목·설명으로 대신하고, 메타데이터가 아예 없으면 None(판단 불가).
    """
    core = _query_keywords(query)
    if not core:
        return None
    tags = str((rec or {}).get("tags") or "").strip().lower()
    if not tags:
        tags = " ".join(str((rec or {}).get(k) or "") for k in ("title", "description")).lower()
    if not tags.strip():
        return None
    hits = sum(1 for t in core if t in tags)
    return round(hits / float(len(core)), 3)
_SEARCH_MEMO = {}
_PROVIDER_COOL = {}          # v2.3.30 — 429(한도) 제공자는 잠시 건너뛰고 다음 무료 소스로
_BAD_PHOTO_WORDS = ("logo", "icon", "map", "diagram", "chart", "graph", "poster", "banner",
                    "screenshot", "drawing", "illustration", "painting", "sketch", "cartoon",
                    "clipart", "clip art", "sign", "infographic", "cover", "symbol", "emblem",
                    "starfish", "comic", "manga", "anime", "flag", "coat of arms", "seal of",
                    # 건강 채널에 부적절한 사진 거르기
                    "bikini", "lingerie", "underwear", "topless", "nude", "naked", "booty",
                    "butt", "back view", "shattered", "broken glass", "cracked screen",
                    "car crash", "accident", "gymnasium", "gymnastiekzaal", "floor plan",
                    "architectural", "blueprint", "site plan", "title- ")
# 워터마크가 찍힌 미리보기만 주는 제공자(원픽셀) — 실사 배경으로 쓰지 않는다
_BAD_PHOTO_SOURCES = ("rawpixel",)


def _http_get(url, headers=None, timeout=18):
    """GET — 요청 간 최소 간격 + 429(무료 한도)면 잠시 쉬었다 한 번 더."""
    import time
    last = None
    for attempt in range(3):
        gap = _NET_MIN_GAP - (time.time() - _LAST_NET["t"])
        if gap > 0:
            time.sleep(min(2.0, gap))
        _LAST_NET["t"] = time.time()
        req = urllib.request.Request(url, headers=dict({"User-Agent": PHOTO_UA}, **(headers or {})))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as ex:
            last = ex
            code = getattr(ex, "code", None)
            if code == 429 and attempt < 2:
                wait = 4.0 + 4.0 * attempt
                try:
                    wait = float(ex.headers.get("Retry-After") or wait)
                except Exception:
                    pass
                # v2.3.30 — 오래 기다려야 하는 429 면 오래 붙잡지 않고 바로 다음 무료 제공자로 넘긴다
                if wait > 6.0:
                    raise
                time.sleep(min(20.0, wait))
                continue
            raise
    raise last


def _relevance(rec, query):
    """검색어 핵심 낱말이 제목·태그·설명에 있는지 점수(오매칭 방지 — '지중해' 같은 사진 거르기)."""
    q = str(query or "").lower()
    all_toks = [w for w in re.split(r"[^a-z0-9가-힣]+", q) if len(w) >= 3]
    core = [w for w in all_toks if w not in _STOP_TOKENS]
    toks = core or all_toks
    hay = " ".join(str(rec.get(k) or "") for k in ("title", "tags", "description")).lower()
    return sum(1 for t in toks if t in hay)


def _rank_photos(recs, query):
    """관련도 높은 순으로 정렬, 관련 낱말이 하나도 없는 사진은 버린다(검색어가 단순할 때만 완화).

    v2.3.30 — 검색어가 2개 이상 낱말이면 가능한 한 2개 이상 맞는 사진을 우선한다
    ('ice crystals window' 검색에 'Crystals 1.jpg' 같은 엉뚱한 사진이 오지 않게).
    v2.3.33 — 운동·동작 검색어면 빵·버터 같은 무관한 음식 사진은 버린다.
    v2.3.35 — 모든 검색어에서 자막 주제와 무관한 음식·사물 태그를 차단한다.
    """
    q = str(query or "").lower()
    toks = [w for w in re.split(r"[^a-z0-9가-힣]+", q) if len(w) >= 3]
    core = [w for w in toks if w not in _STOP_TOKENS] or toks
    want = min(2, len(core))
    recs = list(recs or [])
    recs = [r for r in recs if not _is_offtopic(r, q)]
    scored = [(_relevance(r, query), i, r) for i, r in enumerate(recs)]
    ranked = [r for sc, _i, r in sorted(scored, key=lambda x: (-x[0], x[1])) if sc > 0]
    if want >= 2:
        strong = [r for sc, _i, r in sorted(scored, key=lambda x: (-x[0], x[1])) if sc >= want]
        if strong:
            return strong
    if ranked:
        return ranked
    return recs


def _photo_ok(rec, query=""):
    """실사 배경으로 쓸 수 있는 사진인가 — 가로형·큰 해상도·사진 확장자·금지어 없음."""
    if query and _is_offtopic(rec, query):
        return False
    url = str(rec.get("url") or "").split("?")[0].lower()
    if not url.startswith("http"):
        return False
    if not url.endswith((".jpg", ".jpeg", ".png", ".webp")) or url.endswith(".svg") or url.endswith(".gif"):
        return False
    title = str(rec.get("title") or "").lower()
    if any(w in title for w in _BAD_PHOTO_WORDS):
        return False
    try:
        w, h = int(rec.get("width") or 0), int(rec.get("height") or 0)
    except Exception:
        w, h = 0, 0
    if w and h:
        if w < 900 or h < 500:
            return False
        if (w / float(h)) < 1.15:
            return False
    if "/960w/" in url or "/320w/" in url or "_thumb." in url:
        return False
    return True


def search_openverse(query, limit=8, timeout=18, page=1):
    """Openverse(CC·퍼블릭도메인 집계) 무료 이미지 검색 — 키 없이 동작."""
    params = {"q": query, "page_size": str(max(1, min(20, int(limit)))),
              "license_type": "commercial,modification",
              "aspect_ratio": "wide", "size": "large"}
    try:
        if int(page or 1) > 1:
            params["page"] = str(int(page))
    except Exception:
        pass
    url = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode(params)
    d = json.loads(_http_get(url, timeout=timeout).decode("utf-8"))
    out = []
    for x in (d.get("results") or []):
        tags = " ".join(str((t or {}).get("name") or "") for t in (x.get("tags") or [])[:12])
        if str(x.get("source") or "").strip().lower() in _BAD_PHOTO_SOURCES:
            continue
        rec = {"query": query, "url": str(x.get("url") or ""),
               "title": _s(x.get("title") or "", 80), "creator": _s(x.get("creator") or "", 40),
               "tags": tags, "description": _s(x.get("description") or "", 80),
               "license": "%s %s" % ((x.get("license") or "").upper(), x.get("license_version") or ""),
               "source": str(x.get("source") or "openverse"), "page": str(x.get("foreign_landing_url") or ""),
               "width": x.get("width") or 0, "height": x.get("height") or 0}
        if _photo_ok(rec):
            out.append(rec)
    return _rank_photos(out, query)


def search_wikimedia(query, limit=8, timeout=18, page=1):
    """위키미디어 공용 공개 사진 검색 — 키 없이 동작하는 최후 안전 폴백."""
    out = []
    offset = max(0, (int(page or 1) - 1) * int(limit))
    for gsr in (query + " filetype:bitmap", query):
        params = {"action": "query", "generator": "search", "gsrsearch": gsr,
                  "gsrnamespace": "6", "gsrlimit": str(max(1, min(20, int(limit)))),
                  "prop": "imageinfo", "iiprop": "url|size|extmetadata|mime",
                  "iiurlwidth": "1920", "format": "json"}
        if offset > 0:
            params["gsroffset"] = str(offset)
        url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(params)
        d = json.loads(_http_get(url, timeout=timeout).decode("utf-8"))
        pages = (d.get("query") or {}).get("pages") or {}
        for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
            ii = (pg.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata") or {}
            desc = html.unescape(re.sub(r"<[^>]+>", " ", str((em.get("ImageDescription") or {}).get("value") or "")))
            rec = {"query": query, "url": str(ii.get("thumburl") or ii.get("url") or ""),
                   "title": _s(re.sub(r"^File:", "", str(pg.get("title") or "")), 80),
                   "description": _s(desc, 120),
                   "tags": _s(str((em.get("Categories") or {}).get("value") or ""), 160),
                   "creator": _s(html.unescape(re.sub(r"<[^>]+>", " ", str((em.get("Artist") or {}).get("value") or ""))), 40),
                   "license": _s((em.get("LicenseShortName") or {}).get("value") or "", 30),
                   "source": "wikimedia", "page": str(ii.get("descriptionurl") or ""),
                   "width": ii.get("width") or 0, "height": ii.get("height") or 0}
            if str(ii.get("mime") or "").startswith("image/") and _photo_ok(rec):
                out.append(rec)
        out = _rank_photos(out, query)
        if out:
            break
    return out


def search_pexels(query, key, limit=8, timeout=18, page=1):
    """Pexels 무료 API — 설정에 pexelsKey 가 있을 때만."""
    params = {"query": query, "per_page": str(max(1, min(15, int(limit)))), "orientation": "landscape"}
    try:
        if int(page or 1) > 1:
            params["page"] = str(int(page))
    except Exception:
        pass
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode(params)
    d = json.loads(_http_get(url, headers={"Authorization": str(key).strip()}, timeout=timeout).decode("utf-8"))
    out = []
    for x in (d.get("photos") or []):
        src = x.get("src") or {}
        rec = {"query": query, "url": str(src.get("large2x") or src.get("original") or ""),
               "title": _s(x.get("alt") or query, 80), "creator": _s(x.get("photographer") or "", 40),
               "license": "Pexels License", "source": "pexels", "page": str(x.get("url") or ""),
               "width": x.get("width") or 0, "height": x.get("height") or 0}
        if _photo_ok(rec):
            out.append(rec)
    return _rank_photos(out, query)


def search_unsplash(query, key, limit=8, timeout=18, page=1):
    """Unsplash 무료 API — 설정에 unsplashKey 가 있을 때만."""
    params = {"query": query, "per_page": str(max(1, min(15, int(limit)))), "orientation": "landscape"}
    try:
        if int(page or 1) > 1:
            params["page"] = str(int(page))
    except Exception:
        pass
    url = "https://api.unsplash.com/search/photos?" + urllib.parse.urlencode(params)
    d = json.loads(_http_get(url, headers={"Authorization": "Client-ID " + str(key).strip()},
                             timeout=timeout).decode("utf-8"))
    out = []
    for x in (d.get("results") or []):
        urls = x.get("urls") or {}
        rec = {"query": query, "url": str(urls.get("regular") or urls.get("full") or ""),
               "title": _s(x.get("alt_description") or x.get("description") or query, 80),
               "creator": _s(((x.get("user") or {}).get("name")) or "", 40),
               "license": "Unsplash License", "source": "unsplash",
               "page": str((x.get("links") or {}).get("html") or ""),
               "width": x.get("width") or 0, "height": x.get("height") or 0}
        if _photo_ok(rec):
            out.append(rec)
    return _rank_photos(out, query)


def search_pixabay(query, key, limit=10, timeout=18, page=1):
    """Pixabay 무료 이미지 API — 설정에 pixabayKey(또는 환경변수 PIXABAY_API_KEY)가 있을 때만.

    v2.3.31 — 24시간 로컬 캐시 · UA Mozilla/5.0 + Referer 헤더 · AI 생성물 제외(실사만).
    """
    from . import pixabay as _pb
    return _pb.search_photos(query, key, limit=limit, timeout=timeout, page=page)


def search_videos(query, settings=None, limit=8, log=None, page=1, timeout=20):
    """Pixabay 무료 영상 API — 설정에 pixabayKey 가 있을 때 실사 영상 후보를 돌려준다."""
    from . import pixabay as _pb
    key = _pb.key_from(settings or {})
    if not key:
        return []
    try:
        return _pb.search_videos(query, key, limit=limit, timeout=timeout, page=page)
    except Exception as ex:
        if log:
            log("Pixabay 영상 검색 실패(%s): %s" % (query, _pb._error_text(ex)))
        return []


def _merge_photos(a, b):
    """두 제공자 결과 합치기 — 같은 URL 은 한 번만."""
    out = list(a or [])
    seen = set(str(r.get("url") or "") for r in out if isinstance(r, dict))
    for r in (b or []):
        u = str((r or {}).get("url") or "")
        if u and u not in seen:
            out.append(r)
            seen.add(u)
    return out


def search_photos(query, settings=None, limit=8, log=None, page=1):
    """합법 무료 실사 사진 후보 — Pexels 키 → Pixabay 키 → Unsplash 키 → Openverse → Wikimedia.

    v2.3.31 — Pixabay(pixabayKey / 환경변수 PIXABAY_API_KEY) 추가. Pexels 키가 없으면 Pixabay 가
    가장 먼저 쓰이고, 둘 다 있으면 Pexels 결과가 모자랄 때 Pixabay 결과를 함께 합친다(폴백).
    """
    s = settings or {}
    pk = str(s.get("pexelsKey") or os.environ.get("PEXELS_API_KEY") or "").strip()
    from . import pixabay as _pb
    pb = _pb.key_from(s)
    uk = str(s.get("unsplashKey") or s.get("unsplashAccessKey")
             or os.environ.get("UNSPLASH_ACCESS_KEY") or "").strip()
    try:
        page = max(1, int(page or 1))
    except Exception:
        page = 1
    memo_key = (str(query), bool(pk), bool(pb), bool(uk), int(limit), page)
    if memo_key in _SEARCH_MEMO:
        return list(_SEARCH_MEMO[memo_key])
    errors = []
    import time as _time
    providers = [("pexels", lambda: search_pexels(query, pk, limit, page=page) if pk else []),
                 ("pixabay", lambda: search_pixabay(query, pb, limit, page=page) if pb else []),
                 ("unsplash", lambda: search_unsplash(query, uk, limit, page=page) if uk else []),
                 ("openverse", lambda: search_openverse(query, limit, page=page)),
                 ("wikimedia", lambda: search_wikimedia(query, limit, page=page))]
    for name, fn in providers:
        if _PROVIDER_COOL.get(name, 0.0) > _time.time():
            continue
        try:
            got = fn()
        except Exception as ex:
            errors.append("%s: %s" % (name, _pb._error_text(ex)[:50] if name == "pixabay" else str(ex)[:50]))
            if getattr(ex, "code", None) == 429:
                _PROVIDER_COOL[name] = _time.time() + 900.0   # 15분 쉬고 다음 검색어는 바로 다음 제공자로
            continue
        if got:
            # 둘 다 키가 있으면 Pexels 가 모자랄 때 Pixabay 를 함께 합친다(병행·폴백)
            if name == "pexels" and pb and len(got) < int(limit) and _PROVIDER_COOL.get("pixabay", 0.0) <= _time.time():
                try:
                    got = _merge_photos(got, search_pixabay(query, pb, limit, page=page))
                except Exception as ex:
                    errors.append("pixabay: %s" % _pb._error_text(ex)[:50])
                    if getattr(ex, "code", None) == 429:
                        _PROVIDER_COOL["pixabay"] = _time.time() + 900.0
            _SEARCH_MEMO[memo_key] = list(got)
            return got
    _SEARCH_MEMO[memo_key] = []
    if errors and log:
        log("실사 사진 검색 실패(%s): %s" % (query, " · ".join(errors)[:120]))
    return []


def download_photo(url, dest, timeout=25):
    """사진 내려받기 → PIL 로 열어 RGB JPEG 로 저장. 실패하면 예외.

    v2.3.31 — Pixabay CDN 은 User-Agent: Mozilla/5.0 + Referer: https://pixabay.com/ 가 없으면
    403 Forbidden 을 돌려주므로, Pixabay 주소일 때는 그 헤더를 붙인다(hotlink 대신 로컬 저장).
    """
    from PIL import Image
    import io
    from . import pixabay as _pb
    raw = _http_get(url, headers=_pb.download_headers(url) or None, timeout=timeout)
    if not raw or len(raw) < 8000:
        raise RuntimeError("too small")
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.width < 640 or im.height < 360:
        raise RuntimeError("resolution too small")
    if im.mode != "RGB":
        im = im.convert("RGB")
    ensure_dir(os.path.dirname(os.path.abspath(dest)))
    im.save(dest, "JPEG", quality=90)
    return dest


def resolve_photos(board, folder, settings=None, log=print, progress=None, searcher=None):
    """실사 배경 컷(hook·big_number·photo)에 합법 무료 사진을 자동 매칭한다.

    · 이미 photo 로컬 파일이 있으면 그대로 둔다(시험·미리보기).
    · 검색은 slide.query → 프리셋 기본 검색어 → 일반 검색어 순.
    · 못 구하면 photo 를 비워 두고 코드 도표로 대체(실패해도 제작 계속).
    반환: {"resolved": n, "total": m, "credits": [...]}
    """
    if not isinstance(board, dict):
        return {"resolved": 0, "total": 0, "credits": []}
    slides = board.get("slides") or []
    preset = normalize_preset(board.get("preset") or "")
    pdir = ensure_dir(os.path.join(folder, "photos"))
    searcher = searcher or (lambda q, s, limit=8: search_photos(q, s, limit=limit, log=log))
    cache = {}
    used = set()
    resolved, total = 0, 0
    credits = []
    for i, sl in enumerate(slides):
        if not isinstance(sl, dict):
            continue
        if sl.get("type") not in PHOTO_TYPES and not sl.get("query"):
            continue
        total += 1
        if sl.get("photo") and os.path.isfile(str(sl.get("photo"))):
            resolved += 1
            continue
        qs = []
        first = (i == 0)          # v2.3.33 — 첫 장면은 가장 밝은 자연광 사진으로 강제
        # v2.3.33 — 슬라이드의 한국어 제목·라벨에 핵심 동작이 있으면 전용 검색어를 맨 앞에
        ko_txt = " ".join(str(sl.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
        for aq in action_queries(ko_txt):
            for bw in HEALTH_BRIGHT_WORDS:
                q = (aq + " " + bw).strip()
                if q not in qs:
                    qs.append(q)
            if aq not in qs:
                qs.append(aq)
        # v2.3.32 — 건강영상은 밝게: 밝은 자연광·화이트·따뜻한 톤 검색어를 먼저 넣는다
        base_q = str(sl.get("query") or "").strip() or (
            (PRESET_PHOTO_QUERIES.get(preset) or [""])[0])
        for bw in HEALTH_BRIGHT_WORDS:
            q = (base_q + " " + bw).strip()
            if q not in qs:
                qs.append(q)
        for q in ([sl.get("query")] + list(PRESET_PHOTO_QUERIES.get(preset) or []) +
                  list(GENERIC_PHOTO_QUERIES)):
            q = str(q or "").strip()
            if q and q not in qs:
                qs.append(q)
        from . import pixabay as _pb
        rec, fallback = None, None
        fallback_dark = None
        tries = 0
        bmin = FIRST_FRAME_MIN if first else HEALTH_BRIGHT_MIN
        good = 200.0 if first else HEALTH_BRIGHT_GOOD
        try_limit = 4 if first else 8
        for q in qs:
            if q not in cache:
                try:
                    cache[q] = list(searcher(q, settings or {}, 12) or [])
                except Exception as ex:
                    log("실사 사진 검색 실패(%s): %s" % (q, str(ex)[:80]))
                    cache[q] = []
            for cand in cache[q]:
                u = str(cand.get("url") or "")
                if not u or u in used:
                    continue
                if _is_offtopic(cand, q):
                    continue
                if first and _is_dark_first_frame(cand):
                    continue
                if tries >= try_limit and fallback is not None:
                    rec = fallback
                    break
                dest = os.path.join(pdir, "photo_%02d.jpg" % (i + 1))
                try:
                    download_photo(u, dest)
                except Exception:
                    continue
                tries += 1
                lv = _pb.image_luma(dest)
                if lv is not None and lv < HEALTH_BRIGHT_MIN:      # 저조도 사진 제외
                    try:
                        os.remove(dest)
                    except Exception:
                        pass
                    continue
                cand_rec = dict(cand, path=dest, brightness=lv, tone=_photo_tone_score(dest),
                                query=q, tags=_s(cand.get("tags") or "", 300))
                used.add(u)
                if first and lv is not None and lv < bmin:
                    # 첫 장면은 더 밝은 사진이 있는지 끝까지 찾아본다
                    if fallback_dark is None or lv > (fallback_dark.get("brightness") or 0):
                        if fallback_dark is not None and \
                                os.path.abspath(fallback_dark.get("path")) != os.path.abspath(dest):
                            try:
                                os.remove(fallback_dark.get("path"))
                            except Exception:
                                pass
                        fallback_dark = cand_rec
                    else:
                        if os.path.abspath(fallback_dark.get("path")) != os.path.abspath(dest):
                            try:
                                os.remove(dest)
                            except Exception:
                                pass
                    continue
                if lv is None or lv >= good:
                    rec = cand_rec
                    break
                if fallback is None or ((cand_rec.get("brightness") or 0) > (fallback.get("brightness") or 0)
                                        if first else
                                        (cand_rec.get("tone") or 0) > (fallback.get("tone") or 0)):
                    if fallback is not None and \
                            os.path.abspath(fallback.get("path")) != os.path.abspath(dest):
                        try:
                            os.remove(fallback.get("path"))
                        except Exception:
                            pass
                    fallback = cand_rec
                else:
                    if fallback is None or os.path.abspath(fallback.get("path")) != os.path.abspath(dest):
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
            if rec:
                break
        if rec is None and fallback is not None:
            rec = fallback
        if rec is None and fallback_dark is not None:
            rec = fallback_dark
        if rec:
            q_used = str(rec.get("query") or "")
            _attach_photo(sl, rec, query=q_used, segment_idx=i)
            sl["asset_id"] = str(rec.get("id") or rec.get("url") or "")
            sl["asset_query"] = q_used
            sl["asset_tags"] = _s(rec.get("tags") or "", 300)
            rel = _subtitle_relevance(q_used, rec)
            sl["asset_relevance"] = rel
            sl["match_ok"] = (rel is None or rel >= SUBTITLE_MATCH_MIN)
            resolved += 1
            credits.append(photo_credit_line(sl))
        else:
            log("장면 %d: 합법 무료 실사 사진을 찾지 못해 도표로 대체합니다" % (i + 1))
        if progress:
            progress((i + 1) * 100.0 / max(1, len(slides)), "실사 사진 %d/%d" % (i + 1, len(slides)))
    board["photoStats"] = {"resolved": resolved, "total": total}
    if total:
        log("실사 사진 %d/%d컷 매칭 (합법 무료 스톡 — AI 그림 서버 0회)" % (resolved, total))
    return {"resolved": resolved, "total": total, "credits": [c for c in credits if c]}


def photo_credit_line(sl):
    """설명란·꼬리글에 남길 사진 출처 한 줄."""
    if not isinstance(sl, dict) or not sl.get("photo"):
        return ""
    src = "Wikimedia Commons" if str(sl.get("photo_source")) == "wikimedia" else (
        "Pexels" if sl.get("photo_source") == "pexels" else (
            "Unsplash" if sl.get("photo_source") == "unsplash" else
            str(sl.get("photo_source") or "Openverse").title()))
    who = str(sl.get("photo_creator") or "").strip()
    lic = str(sl.get("photo_license") or "").strip()
    ttl = str(sl.get("photo_title") or "").strip()
    bits = [b for b in (ttl, who, lic, src) if b]
    return " · ".join(bits)


def photo_credits(board):
    out = []
    for sl in ((board or {}).get("slides") or []):
        line = photo_credit_line(sl)
        if line and line not in out:
            out.append(line)
    return out


def photo_canvas(path, w=W, h=H, first=False):
    """실사 사진을 16:9로 꽉 채워 자르고 밝은 톤으로 깐 배경(PIL Image).

    v2.3.32 — 성재님 "건강영상이니까 영상을밝게만들어": 사진 자체를 밝고 생기 있게
    올리고(Brightness 1.08 · Color 1.10 · Contrast 1.03), 스크림은 글씨가 읽힐 만큼만 옅게 깐다.
    v2.3.33 — first=True(첫 화면 0.0초): 더 밝게(×1.16 · 채도 ×1.13) 올리고 어두운 그라데이션을
    대폭 약하게 해 모바일 피드 첫 프레임이 화사하게 보이게 한다.
    """
    from PIL import Image, ImageDraw, ImageEnhance
    im = Image.open(path).convert("RGB")
    s = max(w / float(im.width), h / float(im.height))
    im = im.resize((max(w, int(im.width * s + 0.5)), max(h, int(im.height * s + 0.5))), Image.LANCZOS)
    x = (im.width - w) // 2
    y = (im.height - h) // 2
    im = im.crop((x, y, x + w, y + h))
    # 밝고 화사하게
    im = ImageEnhance.Brightness(im).enhance(FIRST_FRAME_BRIGHT if first else 1.10)
    im = ImageEnhance.Color(im).enhance(FIRST_FRAME_SATURATION if first else 1.10)
    im = ImageEnhance.Contrast(im).enhance(1.02)
    # 아주 옅은 스크림 — 글씨가 읽힐 만큼만 (전판 48~198 · 120 → 14~84 · 32)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    top_a, grad_a, cap_a = (5, 34, 40) if first else (14, 70, 90)
    for yy in range(h):
        t = yy / float(max(1, h - 1))
        a = int(top_a + grad_a * max(0.0, (t - 0.45) / 0.55) ** 1.5)
        od.line([(0, yy), (w, yy)], fill=(4, 10, 20, min(cap_a, a)))
    left = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(left)
    panel_w = int(w * 0.72)
    left_a = 12 if first else 32
    for xx in range(panel_w):
        t = xx / float(max(1, panel_w - 1))
        a = int(left_a * (1.0 - t) ** 1.4)
        ld.line([(xx, 0), (xx, h)], fill=(4, 10, 20, a))
    ov = Image.alpha_composite(ov, left)
    out = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    return out


# ------------------------------------------------------------------ 스틱맨 자세 (100×140 상자, y 아래로)
#   segs: (x1, y1, x2, y2, kind) — kind "body"(굵게) | "limb"(보통) | "ghost"(보조 다리)
#   floor: 바닥 선 y. head: (cx, cy, r).
def _std_legs(hipx, hipy, kx1, ky1, ax1, ay1, fx1, kx2=None, ky2=None, ax2=None, ay2=None, fx2=None):
    kx2 = kx1 if kx2 is None else kx2
    ky2 = ky1 if ky2 is None else ky2
    ax2 = ax1 if ax2 is None else ax2
    ay2 = ay1 if ay2 is None else ay2
    fx2 = fx1 if fx2 is None else fx2
    return [
        (hipx, hipy, kx1, ky1, "limb"), (kx1, ky1, ax1, ay1, "limb"), (ax1, ay1, fx1, ay1, "limb"),
        (hipx, hipy, kx2, ky2, "ghost"), (kx2, ky2, ax2, ay2, "ghost"), (ax2, ay2, fx2, ay2, "ghost"),
    ]


POSES = {
    # ---- 스쿼트
    "squat_good": {
        "head": (42, 50, 10), "floor": 132,
        "segs": [(44, 60, 34, 92, "body"),
                 (44, 62, 56, 76, "limb"), (56, 76, 64, 74, "limb")]
        + _std_legs(34, 92, 62, 92, 64, 128, 96, 66, 94, 66, 128, 96),
    },
    "squat_wrong": {
        "head": (60, 50, 10), "floor": 132,
        "segs": [(60, 60, 40, 88, "body"),
                 (60, 62, 70, 78, "limb"), (70, 78, 84, 78, "limb")]
        + _std_legs(40, 88, 76, 96, 70, 124, 96, 79, 97, 73, 124, 98),
    },
    # ---- 플랭크
    "plank_good": {
        "head": (18, 78, 9), "floor": 112,
        "segs": [(27, 84, 56, 96, "body"), (56, 96, 70, 102, "limb"), (70, 102, 82, 108, "limb"),
                 (82, 108, 88, 110, "limb"),
                 (27, 84, 28, 108, "limb"), (28, 108, 42, 110, "limb")],
    },
    "plank_wrong": {
        "head": (18, 90, 9), "floor": 112,
        "segs": [(27, 96, 56, 108, "body"), (56, 108, 70, 108, "limb"), (70, 108, 82, 110, "limb"),
                 (82, 110, 88, 110, "limb"),
                 (27, 96, 28, 108, "limb"), (28, 108, 42, 110, "limb")],
    },
    # ---- 런지
    "lunge_good": {
        "head": (46, 22, 10), "floor": 132,
        "segs": [(46, 34, 46, 72, "body"),
                 (46, 36, 38, 54, "limb"), (38, 54, 36, 70, "limb"),
                 (46, 36, 54, 54, "limb"), (54, 54, 56, 70, "limb"),
                 (46, 72, 70, 74, "limb"), (70, 74, 72, 128, "limb"), (72, 128, 82, 130, "limb"),
                 (46, 72, 34, 112, "ghost"), (34, 112, 20, 126, "ghost"), (20, 126, 12, 130, "ghost")],
    },
    "lunge_wrong": {
        "head": (60, 24, 10), "floor": 132,
        "segs": [(58, 36, 44, 72, "body"),
                 (58, 38, 64, 56, "limb"), (64, 56, 74, 68, "limb"),
                 (44, 72, 76, 86, "limb"), (76, 86, 70, 128, "limb"), (70, 128, 80, 130, "limb"),
                 (44, 72, 34, 112, "ghost"), (34, 112, 20, 126, "ghost"), (20, 126, 12, 130, "ghost")],
    },
    # ---- 푸시업
    "pushup_good": {
        "head": (20, 72, 9), "floor": 112,
        "segs": [(29, 78, 58, 92, "body"), (58, 92, 72, 100, "limb"), (72, 100, 84, 106, "limb"),
                 (84, 106, 90, 110, "limb"),
                 (29, 78, 35, 95, "limb"), (35, 95, 39, 110, "limb")],
    },
    "pushup_wrong": {
        "head": (20, 82, 9), "floor": 112,
        "segs": [(29, 88, 58, 106, "body"), (58, 106, 72, 108, "limb"), (72, 108, 84, 110, "limb"),
                 (84, 110, 90, 110, "limb"),
                 (29, 88, 35, 100, "limb"), (35, 100, 39, 110, "limb")],
    },
    # ---- 글루트 브리지
    "bridge_good": {
        "head": (16, 94, 9), "floor": 112,
        "segs": [(26, 100, 54, 84, "body"), (54, 84, 70, 78, "limb"), (70, 78, 74, 108, "limb"),
                 (74, 110, 84, 110, "limb"),
                 (26, 100, 30, 110, "limb"), (30, 110, 44, 110, "limb")],
    },
    "bridge_wrong": {
        "head": (16, 100, 9), "floor": 112,
        "segs": [(26, 104, 54, 104, "body"), (54, 104, 70, 84, "limb"), (70, 84, 74, 108, "limb"),
                 (74, 110, 84, 110, "limb"),
                 (26, 104, 30, 110, "limb"), (30, 110, 44, 110, "limb")],
    },
    # ---- 윗몸일으키기(크런치)
    "situp_good": {
        "head": (50, 62, 9), "floor": 112,
        "segs": [(44, 72, 26, 104, "body"), (26, 104, 58, 86, "limb"), (58, 86, 66, 108, "limb"),
                 (66, 108, 76, 108, "limb"),
                 (44, 74, 52, 84, "limb"), (52, 84, 60, 76, "limb"),
                 (26, 104, 34, 110, "ghost"), (34, 110, 44, 110, "ghost")],
    },
    "situp_wrong": {
        "head": (72, 76, 9), "floor": 112,
        "segs": [(62, 82, 26, 104, "body"), (26, 104, 58, 92, "limb"), (58, 92, 66, 108, "limb"),
                 (66, 108, 76, 108, "limb"),
                 (62, 84, 70, 78, "limb"), (70, 78, 78, 66, "limb")],
    },
    # ---- 자세 (서 있기)
    "posture_good": {
        "head": (50, 18, 10), "floor": 132,
        "segs": [(50, 30, 50, 74, "body"),
                 (50, 36, 48, 58, "limb"), (48, 58, 48, 82, "limb"),
                 (50, 36, 54, 58, "limb"), (54, 58, 54, 82, "limb")]
        + _std_legs(50, 74, 50, 102, 50, 128, 60, 52, 102, 52, 128, 62),
    },
    "posture_wrong": {
        "head": (66, 20, 10), "floor": 132,
        "segs": [(54, 30, 48, 76, "body"),
                 (52, 36, 58, 58, "limb"), (58, 58, 64, 78, "limb")]
        + _std_legs(48, 76, 48, 102, 48, 128, 58, 50, 102, 50, 128, 60),
    },
    # ---- 스트레칭
    "hamstring_stretch": {
        "head": (74, 92, 9), "floor": 132,
        "segs": [(64, 86, 44, 72, "body"),
                 (64, 88, 66, 108, "limb"), (66, 108, 62, 124, "limb"),
                 (44, 72, 42, 102, "limb"), (42, 102, 40, 128, "limb"), (40, 128, 50, 130, "limb"),
                 (44, 72, 46, 102, "ghost"), (46, 102, 44, 128, "ghost"), (44, 128, 54, 130, "ghost")],
    },
    "neck_stretch": {
        "head": (44, 20, 10), "floor": 132,
        "segs": [(50, 34, 50, 74, "body"),
                 (50, 36, 62, 26, "limb"), (62, 26, 44, 14, "limb"),
                 (50, 36, 44, 58, "limb"), (44, 58, 44, 82, "limb")]
        + _std_legs(50, 74, 50, 102, 50, 128, 60, 52, 102, 52, 128, 62),
    },
    "calf_raise": {
        "head": (50, 18, 10), "floor": 132,
        "segs": [(50, 30, 50, 74, "body"),
                 (50, 36, 48, 58, "limb"), (48, 58, 48, 82, "limb"),
                 (50, 36, 54, 58, "limb"), (54, 58, 54, 82, "limb"),
                 (50, 74, 50, 102, "limb"), (50, 102, 50, 122, "limb"), (50, 122, 62, 132, "limb"),
                 (50, 74, 52, 102, "ghost"), (52, 102, 52, 122, "ghost"), (52, 122, 64, 132, "ghost")],
    },
    "jumping_jack": {
        "head": (50, 16, 10), "floor": 132,
        "segs": [(50, 28, 50, 72, "body"),
                 (50, 34, 28, 22, "limb"), (28, 22, 16, 8, "limb"),
                 (50, 34, 72, 22, "limb"), (72, 22, 84, 8, "limb"),
                 (50, 72, 34, 100, "limb"), (34, 100, 20, 126, "limb"), (20, 126, 12, 130, "limb"),
                 (50, 72, 66, 100, "ghost"), (66, 100, 80, 126, "ghost"), (80, 126, 88, 130, "ghost")],
    },
    "arm_circle": {
        "head": (50, 18, 10), "floor": 132,
        "segs": [(50, 30, 50, 74, "body"),
                 (50, 36, 28, 38, "limb"), (28, 38, 10, 40, "limb"),
                 (50, 36, 72, 38, "limb"), (72, 38, 90, 40, "limb")]
        + _std_legs(50, 74, 50, 102, 50, 128, 60, 52, 102, 52, 128, 62),
    },
}
# 자주 쓰는 별칭 — 대본 AI 가 쓴 이름을 지원 자세로 바꾼다
POSE_ALIASES = {
    "walk_good": "posture_good", "walk_wrong": "posture_wrong",
    "stretch_neck": "neck_stretch", "neck": "neck_stretch",
    "stretch_hamstring": "hamstring_stretch", "toe_raise": "calf_raise",
    "star_jump": "jumping_jack", "t_pose": "arm_circle",
    "glute_bridge_good": "bridge_good", "glute_bridge_wrong": "bridge_wrong",
    "crunch_good": "situp_good", "crunch_wrong": "situp_wrong",
}
_POSE_FAMILY = (
    ("squat", "스쿼트"), ("plank", "플랭크"), ("lunge", "런지"), ("push", "푸시업"),
    ("bridge", "브리지"), ("posture", "자세"), ("situp", "윗몸"), ("crunch", "윗몸"),
    ("hamstring", "스트레칭"), ("neck", "목"), ("calf", "종아리"), ("jumping", "점핑"),
    ("arm_circle", "팔"),
)
_BAD_WORDS = ("wrong", "bad", "incorrect", "틀린", "틀림", "잘못", "나쁜", "bad_form", "거북목")
_GOOD_WORDS = ("good", "right", "correct", "올바른", "올바른", "바른", "정확", "괜찮")


def resolve_pose(value, default="squat_good"):
    """AI 가 쓴 자세 이름 → POSES 키. 모르면 default."""
    v = str(value or "").strip().lower()
    if not v:
        return default
    if v in POSES:
        return v
    if v in POSE_ALIASES:
        return POSE_ALIASES[v]
    fam = None
    for key, ko in _POSE_FAMILY:
        if key in v or ko in v:
            fam = key
            break
    if fam is None:
        return default
    bad = any(w in v for w in _BAD_WORDS)
    good = ("good" in v) or any(w in v for w in _GOOD_WORDS)
    if fam == "neck":
        return "neck_stretch"
    if fam == "hamstring":
        return "hamstring_stretch"
    if fam == "calf":
        return "calf_raise"
    if fam == "jumping":
        return "jumping_jack"
    if fam == "arm_circle":
        return "arm_circle"
    key = "%s_%s" % ("situp" if fam == "crunch" else fam, "wrong" if (bad and not good) else "good")
    return key if key in POSES else default


SUPPORTED_POSES = tuple(POSES)


# ------------------------------------------------------------------ 대본 규칙 (건강시간 공식)
HEALTH_RULES = """당신은 한국 유튜브 '건강·운동 도표' 채널(건강시간 결)의 작가입니다. 화면에는 코드로 그린 스틱맨 자세 도해·비교 막대/꺾은선 차트·체크리스트·30일 루틴 타임라인·큰 핵심 숫자가 나오고, 당신의 대본은 그 도표를 차분히 설명합니다. 시청자가 "나도 오늘 저 자세로 10초×6세트 해 볼까" 하고 바로 따라 하게 만드는 것이 목표입니다.

[구조 — 건강시간 공식]
- 1) 후킹 질문: 첫 장면에서 누구나 궁금해할 질문 하나를 던진다. (예: "스쿼트 10주, 왜 어떤 사람은 엉덩이가 3배 달라 보일까요?")
- 2) 통념 반전: 흔히 믿는 상식을 하나 세우고, 그것이 어긋나는 지점을 보여 준다. (예: "개수만 많이 하면 된다고 생각하기 쉽습니다. 그런데 자세가 무너지면 무릎이 먼저 지칩니다.")
- 3) 자세 도해: 올바른 자세 vs 틀린 자세를 하나씩 짚어 준다. 틀린 자세의 결과와 올바른 자세의 기준을 말로 확인해 준다.
- 4) 정확한 루틴: 세트·횟수·시간·쉴 새 없이 지켜야 할 숫자를 분명히 말한다. (예: "10초 내려가 1초 멈춥니다. 10초×6세트, 세트 사이 30초 휴식입니다.")
- 5) 비교 수치와 단계별 타임라인: 막대·꺾은선 도표의 숫자와 30일 루틴 단계(1주→4주)를 순서대로 설명한다.
- 6) 정리: 오늘 바로 해 볼 3가지를 짧게 정리하고, 다음 편 예고로 자연스럽게 닫는다.

[안전 톤 — 의료 과장 금지]
- 질병의 치료·완치·재발 방지·예방 효능을 단정하지 않는다. ("당뇨가 완치됩니다", "허리 디스크가 낫습니다" 같은 표현 금지)
- "몸이 가볍게 느껴질 수 있다", "근육을 쓰는 감각을 익힌다"처럼 운동·생활습관·연구 수치 중심으로만 말한다.
- 통증이 있거나 질환이 있으면 전문가와 상담하라고 한 번은 부드럽게 안내한다.
- 수치는 [자료]에 있는 값만 인용한다. 자료에 없으면 "공개된 권장 기준으로는 대략"처럼 밝히고, 지어낸 정확한 숫자를 쓰지 않는다. 화면 도표가 예시 수치면 대본에서도 "예시로 보여 드리는 수치"라고 밝힌다.
- 운동 효과를 "3배 좋아진다"처럼 단정하기보다 "약 3배 차이를 보인 예시"처럼 도표와 같은 말투로 읽는다.

[1인 내레이터 설명체 — 필수]
- 처음부터 끝까지 한 명의 내레이터가 차분하고 친근하게 쭉 설명한다. (건강시간처럼 "여러분", "한번 해 보세요" 구어체 가능)
- 등장인물끼리 말을 주고받는 대사(큰따옴표 대화)를 넣지 않는다.
- 한 문장은 25자 안팎, 길어도 45자. "~습니다/~해요"를 섞고, 세 문장에 한 번은 짧게 끊는다.
- 보고서체·AI 상투어 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "흥미롭게도", "결론적으로", "충격적입니다", "놀랍게도", "지금부터 알아보겠습니다", "살펴보겠습니다".
- 자극적 낚시("소름", "경악", "충격", "최악") 금지.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.

[화면과 말 맞추기]
- 장면마다 화면 도표(스틱맨 자세·막대/꺾은선 숫자·체크리스트 항목·타임라인 단계·큰 숫자)가 함께 뜬다. 도표에 있는 숫자·자세 이름·단계 이름을 그대로 말로 풀어 준다.
- 도표를 읽지 말고("화면을 보시면"), 도표의 내용을 문장으로 설명한다.
"""

PRESET_RULES = {
    "squat": "[프리셋 — 스쿼트·하체] 스쿼트 자세(무릎 vs 엉덩이), 10초×6세트 루틴, 10주 변화 비교 수치 중심.\n",
    "core": "[프리셋 — 플랭크·코어] 플랭크 자세(몸통 일직선 vs 허리 꺼짐), 30초×3세트 루틴, 30일 단계 중심.\n",
    "walk": "[프리셋 — 걷기·유산소] 걷기 자세(시선·보폭), 하루 30분·주 150분 같은 공개 권장량, 주간 루틴 중심.\n",
    "posture": "[프리셋 — 자세 교정·스트레칭] 거북목·라운드숄더 자세 비교, 한 동작 30초×3회, 하루 15분 루틴 중심.\n",
}


def script_rules(preset=""):
    p = normalize_preset(preset)
    return (HEALTH_RULES + "\n" + (PRESET_RULES.get(p) or "") +
            "\n[시리즈·습관형 마무리] 마지막 1문장은 오늘 바로 해 볼 동작을 한 번 더 짚고, "
            "다음 편 예고(또는 이 시리즈의 다음 루틴)로 자연스럽게 닫는다. 억지 '구독과 좋아요'는 쓰지 않는다.")


def narration_hint(preset=""):
    return ("- 화면에는 스틱맨 자세 도해·비교 막대/꺾은선 차트·체크리스트·30일 타임라인·큰 숫자가 함께 뜬다. "
            "그 숫자와 자세 이름을 그대로 말로 확인해 준다.\n"
            "- 루틴은 정확히 말한다. (예: \"10초×6세트, 세트 사이 30초 휴식\")\n"
            "- 질병 치료·완치 효능은 말하지 않는다. 몸의 감각·자세·습관·연구 수치 중심으로만 말한다.\n"
            "- 통증이 있으면 전문가와 상담하라는 안내를 한 번은 넣는다.")


# ------------------------------------------------------------------ 설계도 프롬프트
def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    """건강 도표 설계도 — slides 배열(장면 1:1)을 JSON 으로 받는다."""
    p = normalize_preset(preset)
    n = max(4, int(n_scenes or 5))
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    poses = ", ".join(SUPPORTED_POSES)
    return script_rules(p) + """
[임무] 아래 자료로 유튜브 '건강·운동 도표'(건강시간 결) 영상의 설계도를 만든다. 주제는 **%s** 하나다.
[영상 길이] 약 %d분 → slides 는 정확히 %d개, 각 slide 가 한 장면(약 18초 호흡)이다.
[자료]
%s

[출력] JSON 하나만. 다른 말 금지.
{
 "title": "클릭하고 싶은 한국어 제목 (30자 이내, 질문·숫자·반전이 보이게. 낚시 금지)",
 "hook": "질문으로 시작하는 첫 문장 (예: '스쿼트 10주, 왜 엉덩이가 3배 차이 날까?')",
 "theme": "ivory (기본 — 밝고 화사한 화이트·아이보리. 어두운 테마는 꼭 필요할 때만 dark)",
 "slides": [
   {"type": "hook", "big": "큰 후킹 숫자·말 (10자 이내, 예: '3배')", "title": "후킹 한 줄 (36자 이내)", "sub": "보조 한 줄 (40자 이내)", "query": "English stock-photo search terms for a real fitness photo (2~5 words)"},
   {"type": "stick_compare", "title": "자세 비교 제목 (24자 이내)",
     "left": {"label": "틀린 자세·운동 전 (16자 이내)", "pose": "squat_wrong", "note": "한 줄 설명 (24자 이내)"},
     "right": {"label": "올바른 자세·운동 후 (16자 이내)", "pose": "squat_good", "note": "한 줄 설명 (24자 이내)"}},
   {"type": "big_number", "number": "큰 핵심 숫자 (12자 이내, 예: '10초×6세트')", "label": "한 줄 설명 (24자 이내)", "sub": "보조 설명 (36자 이내)", "query": "English stock-photo search terms (2~5 words)"},
   {"type": "photo", "big": "큰 숫자·말 (10자 이내, 예: '30일')", "title": "한 줄 (36자 이내)", "sub": "보조 한 줄 (40자 이내)", "query": "English stock-photo search terms for a real exercise photo (2~5 words)"},
   {"type": "bar", "title": "막대그래프 제목 (26자 이내)", "unit": "단위 (8자 이내)", "items": [{"name": "항목 (10자 이내)", "value": 100}, {"name": "항목", "value": 52}, {"name": "항목", "value": 20}], "note": "출처·예시 한 줄 (36자 이내)"},
   {"type": "checklist", "title": "체크리스트 제목 (24자 이내)", "items": ["체크 항목 1 (26자 이내)", "체크 항목 2", "체크 항목 3", "체크 항목 4"]},
   {"type": "timeline", "title": "30일 루틴 타임라인 제목 (24자 이내)", "steps": [{"label": "1주", "text": "단계 설명 (14자 이내)"}, {"label": "2주", "text": "…"}, {"label": "3주", "text": "…"}, {"label": "4주", "text": "…"}]},
   {"type": "line", "title": "꺾은선 그래프 제목 (26자 이내)", "unit": "단위 (8자 이내)", "labels": ["1주", "3주", "6주", "10주"], "values": [10, 16, 22, 30], "note": "출처·예시 한 줄 (36자 이내)"},
   {"type": "summary", "title": "정리 제목 (20자 이내)", "items": ["오늘 해 볼 것 1 (22자 이내)", "오늘 해 볼 것 2", "오늘 해 볼 것 3"]}
 ]
}
- slides 는 정확히 %d개. 장면 순서는 후킹 질문(hook 또는 big_number) → 통념 반전 → 자세 도해(stick_compare) → 정확한 루틴(checklist·timeline) → 비교 수치(bar·line) → 정리(summary) 흐름으로 잇는다.
- slide 종류를 골고루 섞는다(화면이 실사 사진 컷과 설명 도표 컷을 번갈아 오간다):
  · 실사 사진 배경 컷 = hook(1개) · big_number(1~2개) · photo(1~2개) → 각각 query 에 실사 사진 검색어(영어 2~5단어, 예: "squat exercise gym", "plank exercise mat", "running park")를 반드시 넣는다. 이 컷들은 합법 무료 실사 사진 위에 큰 숫자·라벨이 얹힌다.
  · 설명 도표 컷 = stick_compare 최소 1개(가능하면 2개 — 틀린 자세 vs 올바른 자세, 운동 전 vs 후), bar 1~2개, line 1개, checklist 1~2개, timeline 1개(30일 루틴), summary 1개.
  · 같은 종류가 3번 연속 나오지 않게 하고, 실사 컷과 도표 컷이 번갈아 나오게 배치한다.
  · query 는 반드시 영어(사진 검색 API 용)이고 운동 동작·사람·장소가 분명히 보이는 사진이 나오게 쓴다("healthy" 같은 추상어만 쓰지 않는다).
- pose 는 지원 자세 중 하나만 쓴다: %s
- 수치는 [자료]에 있는 값만 쓴다. 자료에 없으면 공개된 권장 기준(예: WHO 주 150분)을 쓰고 note 에 "공개 기준"이라고 밝힌다. 지어낸 정확한 숫자는 쓰지 않는다.
- bar.items 는 2~5개, 값은 숫자만. line.labels 와 values 는 길이가 같게 3~6개. 0이나 음수는 쓰지 않는다.
- 의료·질병 치료·완치·예방 효능 표현은 쓰지 않는다. 운동·자세·생활습관·연구 수치 중심의 안전한 톤.
- 모든 글자는 위 글자 수 안의 한국어. 영어·이모지·마크다운 금지.%s""" % (
        keyword, minutes, n, facts, n, poses, tail)


# ------------------------------------------------------------------ 정규화 도우미
def _s(value, limit=60):
    t = re.sub(r"\s+", " ", str(value or "")).strip()
    t = t.replace("**", "").replace('"', "").strip(" .·-:;")
    return t[:limit].rstrip() if len(t) > limit else t


def _num(v):
    if isinstance(v, (int, float)):
        try:
            return max(0.0, float(v))
        except Exception:
            return 0.0
    s = str(v or "").replace(",", "").strip()
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return 0.0
    try:
        return max(0.0, float(m.group(0)))
    except Exception:
        return 0.0


def _to_int(v, default=0):
    try:
        return int(round(_num(v)))
    except Exception:
        return default


def fmt_num(v):
    """도표에 찍는 숫자 — 100 이하는 소수 1자리까지, 큰 수는 천 단위 쉼표."""
    try:
        f = float(v)
    except Exception:
        f = 0.0
    if abs(f - round(f)) < 0.05:
        return format(int(round(f)), ",")
    return ("%.1f" % f).rstrip("0").rstrip(".")


SLIDE_TYPES = ("hook", "big_number", "stick_compare", "bar", "line",
               "checklist", "timeline", "summary", "photo")
# 실사 배경 컷 — 합법 무료 스톡 사진(실사)을 깔고 큰 핵심 숫자/라벨을 얹는 컷
PHOTO_TYPES = ("hook", "big_number", "photo")
_TYPE_ALIASES = {
    "hook": "hook", "intro": "hook", "title": "hook", "question": "hook", "후킹": "hook",
    "big_number": "big_number", "bignumber": "big_number", "number": "big_number",
    "stat": "big_number", "big": "big_number", "big_num": "big_number", "숫자": "big_number",
    "stick_compare": "stick_compare", "compare": "stick_compare", "pose": "stick_compare",
    "posture": "stick_compare", "stick": "stick_compare", "stickman": "stick_compare",
    "자세": "stick_compare", "자세비교": "stick_compare", "비교": "stick_compare",
    "bar": "bar", "barchart": "bar", "bar_chart": "bar", "bars": "bar", "막대": "bar",
    "막대그래프": "bar", "chart": "bar",
    "line": "line", "linechart": "line", "line_chart": "line", "trend": "line",
    "graph": "line", "꺾은선": "line", "라인": "line",
    "checklist": "checklist", "check": "checklist", "routine": "checklist",
    "list": "checklist", "steps": "checklist", "체크리스트": "checklist", "루틴": "checklist",
    "timeline": "timeline", "roadmap": "timeline", "plan": "timeline", "days": "timeline",
    "타임라인": "timeline", "30일": "timeline",
    "summary": "summary", "recap": "summary", "outro": "summary", "정리": "summary",
    "photo": "photo", "photo_card": "photo", "real": "photo", "photo_quote": "photo",
    "stock": "photo", "실사": "photo", "사진": "photo", "실사컷": "photo",
}


def _type_of(raw):
    t = str(raw or "").strip().lower().replace(" ", "_").replace("-", "_")
    return _TYPE_ALIASES.get(t, "")


def normalize_slide(raw, i=0, keyword="", preset=""):
    """AI 가 준 slide 하나 → 표준 모양. 도표로 쓸 수 없으면 None."""
    if not isinstance(raw, dict):
        return None
    t = _type_of(raw.get("type") or raw.get("kind") or raw.get("layout") or raw.get("slideType"))
    if not t:
        # type 이 없으면 들어 있는 키로 추정한다
        if raw.get("steps"):
            t = "timeline"
        elif raw.get("items") and raw.get("unit") is not None:
            t = "bar"
        elif raw.get("items") and (raw.get("left") or raw.get("right")):
            t = "stick_compare"
        elif raw.get("items"):
            t = "checklist"
        elif raw.get("labels") and raw.get("values"):
            t = "line"
        elif raw.get("left") or raw.get("right") or raw.get("wrong") or raw.get("good"):
            t = "stick_compare"
        elif raw.get("number") or raw.get("big"):
            t = "big_number"
        elif raw.get("title"):
            t = "hook"
        else:
            return None
    out = {"type": t, "theme": theme_of(raw.get("theme"), "") or ""}
    if raw.get("photo") and os.path.isfile(str(raw.get("photo"))):
        out["photo"] = str(raw.get("photo"))          # 시험·미리보기용 로컬 실사 파일
    if raw.get("query") or raw.get("photoQuery") or raw.get("photo_query"):
        out["query"] = _s(raw.get("query") or raw.get("photoQuery") or raw.get("photo_query"), 90)
    if t == "hook":
        out["big"] = _s(raw.get("big") or raw.get("number") or raw.get("keyword"), 12) or "?"
        out["title"] = _s(raw.get("title") or raw.get("headline") or keyword, 40) or _s(keyword, 40)
        out["sub"] = _s(raw.get("sub") or raw.get("subtitle") or raw.get("desc"), 44)
    elif t == "big_number":
        out["number"] = _s(raw.get("number") or raw.get("big") or raw.get("value"), 14) or "?"
        out["label"] = _s(raw.get("label") or raw.get("title"), 28)
        out["sub"] = _s(raw.get("sub") or raw.get("note") or raw.get("desc"), 40)
    elif t == "photo":
        out["big"] = _s(raw.get("big") or raw.get("number") or raw.get("value"), 12) or "?"
        out["title"] = _s(raw.get("title") or raw.get("headline") or keyword, 40) or _s(keyword, 40)
        out["sub"] = _s(raw.get("sub") or raw.get("subtitle") or raw.get("desc"), 44)
        out["query"] = out.get("query") or _s(raw.get("title") or keyword, 60)
    elif t == "stick_compare":
        left = raw.get("left") if isinstance(raw.get("left"), dict) else (
            raw.get("before") if isinstance(raw.get("before"), dict) else
            raw.get("wrong") if isinstance(raw.get("wrong"), dict) else {})
        right = raw.get("right") if isinstance(raw.get("right"), dict) else (
            raw.get("after") if isinstance(raw.get("after"), dict) else
            raw.get("good") if isinstance(raw.get("good"), dict) else {})
        tpl = _templates(normalize_preset(preset))[1]["left"], _templates(normalize_preset(preset))[1]["right"]
        lp, rp = resolve_pose(left.get("pose") or left.get("type"), tpl[0]["pose"]), \
            resolve_pose(right.get("pose") or right.get("type"), tpl[1]["pose"])
        out["title"] = _s(raw.get("title") or raw.get("headline") or "자세 비교", 30)
        out["left"] = {"label": _s(left.get("label") or left.get("name") or "틀린 자세", 18),
                       "pose": lp, "note": _s(left.get("note") or left.get("desc") or "", 26)}
        out["right"] = {"label": _s(right.get("label") or right.get("name") or "올바른 자세", 18),
                        "pose": rp, "note": _s(right.get("note") or right.get("desc") or "", 26)}
    elif t == "bar":
        items_raw = raw.get("items")
        if isinstance(items_raw, dict):
            items_raw = [{"name": k, "value": v} for k, v in items_raw.items()]
        items = []
        for it in (items_raw or []):
            if isinstance(it, dict):
                nm = _s(it.get("name") or it.get("label") or it.get("item"), 12)
                val = _num(it.get("value") if it.get("value") is not None else it.get("val"))
            else:
                nm = _s(it, 12)
                val = 0.0
            if nm and val > 0:
                items.append({"name": nm, "value": val})
        if len(items) < 2:
            return None
        out["title"] = _s(raw.get("title") or raw.get("headline") or "", 30)
        out["unit"] = _s(raw.get("unit") or "", 8)
        out["items"] = items[:5]
        out["note"] = _s(raw.get("note") or raw.get("source") or "", 40)
    elif t == "line":
        labels = raw.get("labels") or raw.get("periods") or []
        values = raw.get("values") if raw.get("values") is not None else raw.get("points")
        if isinstance(labels, str):
            labels = re.split(r"\s*[,·/]\s*", labels)
        if isinstance(values, str):
            values = re.split(r"\s*[,·/]\s*", values)
        vals = [_num(v) for v in (values or []) if str(v).strip() != ""]
        labs = [_s(x, 8) for x in (labels or [])]
        n = min(len(vals), max(len(labs), len(vals)))
        vals = vals[:n]
        if len(labs) < len(vals):
            labs += ["%d" % (k + 1) for k in range(len(labs), len(vals))]
        labs = labs[:len(vals)]
        pairs = [(l, v) for l, v in zip(labs, vals) if v > 0]
        if len(pairs) < 2:
            return None
        out["title"] = _s(raw.get("title") or raw.get("headline") or "", 30)
        out["unit"] = _s(raw.get("unit") or "", 8)
        out["labels"] = [p[0] for p in pairs][:6]
        out["values"] = [p[1] for p in pairs][:6]
        out["note"] = _s(raw.get("note") or raw.get("source") or "", 40)
    elif t == "checklist":
        items = raw.get("items") or raw.get("steps") or []
        if isinstance(items, str):
            items = re.split(r"[\n;]+|(?:\s\d+[.)]\s*)", items)
        clean = [_s(re.sub(r"^\s*(?:\d+|[①-⑩]|[□✓✔-])[.)\s]*\s*", "", str(it or "")), 30)
                 for it in (items or [])]
        clean = [c for c in clean if c][:5]
        if len(clean) < 2:
            return None
        out["title"] = _s(raw.get("title") or raw.get("headline") or "", 30)
        out["items"] = clean
    elif t == "timeline":
        steps_raw = raw.get("steps") or raw.get("items") or raw.get("days") or []
        steps = []
        for it in (steps_raw or []):
            if isinstance(it, dict):
                lb = _s(it.get("label") or it.get("day") or it.get("period") or it.get("when"), 8)
                tx = _s(it.get("text") or it.get("desc") or it.get("title") or it.get("what"), 18)
            else:
                s = _s(it, 30)
                m = re.match(r"^(.{1,8}?)\s*[:—\-–]\s*(.+)$", s)
                lb, tx = (m.group(1), m.group(2)) if m else (s[:6], s)
            if lb or tx:
                steps.append({"label": lb or ("%d" % (len(steps) + 1)), "text": tx})
        if len(steps) < 2:
            return None
        out["title"] = _s(raw.get("title") or raw.get("headline") or "", 30)
        out["steps"] = steps[:5]
    elif t == "summary":
        items = raw.get("items") or raw.get("points") or []
        if isinstance(items, str):
            items = re.split(r"[\n;]+|(?:\s\d+[.)]\s*)", items)
        clean = [_s(re.sub(r"^\s*(?:\d+|[①-⑩]|[□✓✔-])[.)\s]*\s*", "", str(it or "")), 26)
                 for it in (items or [])]
        clean = [c for c in clean if c][:4]
        if not clean and raw.get("text"):
            clean = [_s(raw.get("text"), 26)]
        if not clean:
            return None
        out["title"] = _s(raw.get("title") or raw.get("headline") or "정리", 24)
        out["items"] = clean
    if t in PHOTO_TYPES:
        # v2.3.33 — 화면 문구에 '의자 스쿼트'·'물 마시기' 같은 핵심 동작이 있으면
        #   AI 가 준 일반 검색어 대신 그 동작 전용 검색어를 쓴다.
        ko_txt = " ".join(str(out.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
        aq = action_queries(ko_txt)
        if aq:
            orig = str(out.get("query") or "").strip()
            # 이미 구체적인 운동 검색어가 있으면 일반 동작 검색어(스쿼트·플랭크·스트레칭)는 덮지 않는다
            if not (aq[0] in GENERIC_ACTION_QUERIES and _is_exercise_query(orig)):
                out["query"] = aq[0]
                out["_queries"] = [q for q in (aq + ([orig] if orig else [])) if q]
    return out


# ------------------------------------------------------------------ 프리셋별 기본 도표(예시) — 설계도 실패·빈칸 채움용
def _templates(preset):
    p = normalize_preset(preset)
    if p == "core":
        return [
            {"type": "hook", "big": "30초", "title": "플랭크 30초, 왜 허리가 아픈 사람이 있을까?",
             "sub": "같은 자세처럼 보여도 힘이 걸리는 곳은 정반대",
             "query": "plank exercise fitness woman"},
            {"type": "stick_compare", "title": "플랭크 — 엉덩이 높이",
             "left": {"label": "틀린 자세 · 허리 꺼짐", "pose": "plank_wrong", "note": "엉덩이가 아래로 처져 허리에 부담"},
             "right": {"label": "올바른 자세 · 몸통 일직선", "pose": "plank_good", "note": "머리·어깨·엉덩이·발끝이 한 선"}},
            {"type": "big_number", "number": "30초 × 3세트", "label": "하루 90초면 충분",
             "sub": "숨을 참지 말고 편하게 내쉽니다", "query": "core workout exercise mat"},
            {"type": "bar", "title": "30초 버티면 힘 들어오는 부위 (예시)", "unit": "%",
             "items": [{"name": "복부 코어", "value": 100}, {"name": "어깨", "value": 70},
                       {"name": "엉덩이", "value": 55}],
             "note": "예시 수치 — 개인차가 있습니다"},
            {"type": "photo", "big": "30일", "title": "매주 조금씩 길어지는 30초",
             "sub": "1주 20초에서 4주 45초까지", "query": "fitness training gym exercise"},
            {"type": "checklist", "title": "플랭크 자세 체크리스트",
             "items": ["팔꿈치가 어깨 바로 아래", "배에 힘을 주고 허리를 평평하게",
                       "엉덩이를 너무 높이지 않는다", "30초 × 3세트, 숨은 참지 않는다"]},
            {"type": "timeline", "title": "30일 플랭크 루틴",
             "steps": [{"label": "1주", "text": "20초 × 2세트"}, {"label": "2주", "text": "30초 × 2세트"},
                       {"label": "3주", "text": "30초 × 3세트"}, {"label": "4주", "text": "45초 × 3세트"}]},
            {"type": "line", "title": "주별 버티는 시간 (예시)", "unit": "초",
             "labels": ["1주", "2주", "3주", "4주"], "values": [40, 60, 90, 135],
             "note": "예시 수치 — 한 세트 기준 합계"},
            {"type": "photo", "big": "90초", "title": "하루 90초, 세 세트면 끝",
             "sub": "30초 × 3세트 · 세트 사이 30초 휴식", "query": "home workout exercise floor"},
            {"type": "summary", "title": "오늘 바로 해 볼 3가지",
             "items": ["팔꿈치를 어깨 아래에", "배에 힘 주고 일직선", "30초 × 3세트 매일"]},
        ]
    if p == "walk":
        return [
            {"type": "hook", "big": "30분", "title": "걷기 30분, 같은 시간인데 몸이 바뀌는 이유",
             "sub": "자세가 무너지면 걸어도 걸은 게 아닙니다",
             "query": "walking outdoors park woman"},
            {"type": "stick_compare", "title": "걷기 자세 — 시선과 어깨",
             "left": {"label": "틀린 자세 · 고개 숙임", "pose": "posture_wrong", "note": "고개가 앞으로, 어깨가 말림"},
             "right": {"label": "올바른 자세 · 시선 정면", "pose": "posture_good", "note": "시선은 정면, 팔은 자연스럽게 앞뒤로"}},
            {"type": "big_number", "number": "주 150분", "label": "성인 권장 유산소 기준",
             "sub": "주 5일 × 하루 30분이면 채워집니다", "query": "jogging running park outdoors"},
            {"type": "bar", "title": "걷기 강도별 1분당 심박수 (예시)", "unit": "회/분",
             "items": [{"name": "느린 산책", "value": 95}, {"name": "빠른 걷기", "value": 125},
                       {"name": "가벼운 조깅", "value": 145}],
             "note": "예시 수치 — 나이·체력에 따라 다릅니다"},
            {"type": "photo", "big": "4주", "title": "15분에서 30분까지, 4주면 됩니다",
             "sub": "매주 5분씩 늘려 하루 30분", "query": "walking sneakers path exercise"},
            {"type": "checklist", "title": "바르게 걷기 체크리스트",
             "items": ["시선은 정면, 턱은 살짝 당기기", "어깨는 힘 빼고 펴기",
                       "발뒤꿈치 → 발바닥 → 발끝 순서", "하루 30분, 주 5일"]},
            {"type": "timeline", "title": "4주 걷기 루틴",
             "steps": [{"label": "1주", "text": "하루 15분"}, {"label": "2주", "text": "하루 20분"},
                       {"label": "3주", "text": "하루 25분"}, {"label": "4주", "text": "하루 30분"}]},
            {"type": "line", "title": "주별 걸은 시간 (예시)", "unit": "분",
             "labels": ["1주", "2주", "3주", "4주"], "values": [75, 100, 125, 150],
             "note": "예시 수치 — 주간 합계"},
            {"type": "photo", "big": "150분", "title": "한 번에 30분이 어려우면 10분씩",
             "sub": "하루 3번으로 나눠 걸어도 같은 30분", "query": "morning walk park trail"},
            {"type": "summary", "title": "오늘 바로 해 볼 3가지",
             "items": ["시선은 정면, 턱 당기기", "30분을 한 번에 못 가면 10분씩", "주 5일 목표"]},
        ]
    if p == "posture":
        return [
            {"type": "hook", "big": "15분", "title": "하루 15분 스트레칭, 굳은 목과 어깨가 풀리는 이유",
             "sub": "거북목과 라운드숄더 — 원인은 같은 자세입니다",
             "query": "neck stretching exercise woman"},
            {"type": "stick_compare", "title": "목·어깨 자세 — 거북목 vs 바른 자세",
             "left": {"label": "틀린 자세 · 거북목", "pose": "posture_wrong", "note": "머리가 어깨보다 앞으로 나옴"},
             "right": {"label": "올바른 자세 · 귀-어깨 일직선", "pose": "posture_good", "note": "귀·어깨·골반이 한 줄"}},
            {"type": "big_number", "number": "30초 × 3회", "label": "한 동작 기준",
             "sub": "하루 15분이면 4~5가지 동작을 할 수 있습니다", "query": "yoga stretching exercise mat"},
            {"type": "bar", "title": "하루 화면 보는 시간 (예시)", "unit": "시간",
             "items": [{"name": "컴퓨터", "value": 7}, {"name": "스마트폰", "value": 4},
                       {"name": "TV", "value": 2}],
             "note": "예시 수치 — 생활 습관을 보여 주는 참고값"},
            {"type": "photo", "big": "15분", "title": "한 동작 30초, 하루 한 번",
             "sub": "목·어깨·가슴 순서로 풀어 줍니다", "query": "stretching back exercise outdoors"},
            {"type": "checklist", "title": "거북목 스트레칭 체크리스트",
             "items": ["턱을 뒤로 살짝 당겨 10초", "어깨를 뒤로 돌려 펴기 30초",
                       "가슴 앞쪽 스트레칭 30초", "한 동작 30초 × 3회, 하루 한 번"]},
            {"type": "timeline", "title": "4주 자세 루틴",
             "steps": [{"label": "1주", "text": "목·어깨 풀기"}, {"label": "2주", "text": "가슴 열기 추가"},
                       {"label": "3주", "text": "등 근육 쓰기"}, {"label": "4주", "text": "15분 전체"}]},
            {"type": "line", "title": "주별 스트레칭 시간 (예시)", "unit": "분",
             "labels": ["1주", "2주", "3주", "4주"], "values": [35, 50, 70, 105],
             "note": "예시 수치 — 하루 기준"},
            {"type": "photo", "big": "30초", "title": "턱을 뒤로 살짝 당겨 10초",
             "sub": "화면 볼 때도 1시간마다 한 번", "query": "office desk posture laptop"},
            {"type": "summary", "title": "오늘 바로 해 볼 3가지",
             "items": ["턱 뒤로 10초 당기기", "어깨 뒤로 돌려 펴기", "30초 × 3회, 하루 한 번"]},
        ]
    # squat (기본)
    return [
        {"type": "hook", "big": "3배", "title": "스쿼트 10주, 엉덩이는 정말 3배 커질까?",
         "sub": "같은 동작, 다른 결과 — 차이는 자세와 세트 수",
         "query": "squat exercise gym woman"},
        {"type": "stick_compare", "title": "스쿼트 자세 — 무릎 vs 엉덩이",
         "left": {"label": "틀린 자세 · 무릎만 쓰기", "pose": "squat_wrong", "note": "무릎이 발끝보다 앞으로, 허리가 굽음"},
         "right": {"label": "올바른 자세 · 엉덩이 뒤로", "pose": "squat_good", "note": "무릎과 발끝 같은 방향, 허리 곧게"}},
        {"type": "big_number", "number": "10초 × 6세트", "label": "하루 1분이면 끝납니다",
         "sub": "한 번에 10초, 세트 사이 30초 휴식", "query": "squat workout home exercise"},
        {"type": "bar", "title": "10주 후 한 세트 반복 횟수 (예시)", "unit": "회",
         "items": [{"name": "매일 6세트", "value": 24}, {"name": "주 3회", "value": 16},
                   {"name": "안 한 사람", "value": 8}],
         "note": "예시 수치 — 같은 자세로 진행했을 때"},
        {"type": "photo", "big": "30일", "title": "1주 3세트에서 4주 6세트까지",
         "sub": "매주 한 세트씩, 같은 자세로", "query": "fitness gym training barbell"},
        {"type": "checklist", "title": "매일 1분 스쿼트 체크리스트",
         "items": ["발을 어깨너비로 벌립니다", "무릎은 발끝과 같은 방향",
                   "엉덩이를 뒤로 빼며 10초 내려간다", "10초 × 6세트 — 세트 사이 30초 휴식"]},
        {"type": "timeline", "title": "30일 스쿼트 루틴",
         "steps": [{"label": "1주", "text": "10초 × 3세트"}, {"label": "2주", "text": "10초 × 4세트"},
                   {"label": "3주", "text": "10초 × 5세트"}, {"label": "4주", "text": "10초 × 6세트"}]},
        {"type": "line", "title": "주별 총 운동 시간 (예시)", "unit": "분",
         "labels": ["1주", "2주", "4주", "6주", "10주"], "values": [1.5, 2, 3, 4, 6],
         "note": "예시 수치 — 하루 목표 기준"},
        {"type": "photo", "big": "1분", "title": "하루 1분, 10초씩 6세트",
         "sub": "세트 사이 30초만 쉬면 됩니다", "query": "woman exercising home living room"},
        {"type": "summary", "title": "오늘 바로 해 볼 3가지",
         "items": ["무릎과 발끝 방향 맞추기", "10초 내려가 1초 멈춤", "매일 같은 시간 6세트"]},
    ]


def _fill_slides(preset, need, start=0):
    tpl = _templates(normalize_preset(preset))
    out = []
    for k in range(max(0, int(need))):
        s = dict(tpl[(start + k) % len(tpl)])
        s["_filled"] = True
        out.append(s)
    return out


def _theme_for(i, base="dark"):
    seq = ("dark", "ivory")
    off = THEME_KEYS.index(theme_of(base, "dark"))
    return seq[(i + off) % 2]


def normalize_board(raw, keyword="", n_scenes=0, preset=""):
    """AI 가 준 설계도(JSON) → {theme, slides[], fallback}. slides 가 없으면 None."""
    if not isinstance(raw, dict):
        return None
    src = raw.get("board") if isinstance(raw.get("board"), dict) else raw
    slides_raw = src.get("slides") if isinstance(src.get("slides"), list) else None
    if slides_raw is None and isinstance(raw.get("slides"), list):
        slides_raw = raw.get("slides")
    if not slides_raw:
        return None
    n = max(1, int(n_scenes or len(slides_raw)))
    slides = []
    for i, r in enumerate(slides_raw[:n]):
        sl = normalize_slide(r, i, keyword, preset)
        if sl is None:
            sl = _fill_slides(preset, 1, i)[0]
        slides.append(sl)
    if not slides:
        return None
    # v2.3.32 — 건강창고 기본은 밝은 아이보리 (밝고 화사한 영상)
    base_theme = theme_of(src.get("theme") or raw.get("theme") or raw.get("palette"), "ivory")
    while len(slides) < n:
        slides.extend(_fill_slides(preset, n - len(slides), len(slides)))
    slides = slides[:n]
    for i, sl in enumerate(slides):
        sl["theme"] = theme_of(sl.get("theme"), "") or _theme_for(i, base_theme)
    return {"title": _s(src.get("title") or raw.get("title") or keyword, 60),
            "theme": base_theme, "slides": slides, "preset": normalize_preset(preset),
            "note": _s(src.get("note") or "", 120), "fallback": False}


def fallback_board(keyword="", preset="", n_scenes=6):
    """설계도를 끝내 못 받았을 때 — 프리셋 기본 '예시 수치' 도표. fallback=True 로 표시."""
    n = max(4, int(n_scenes or 6))
    slides = _fill_slides(preset, n, 0)
    for i, sl in enumerate(slides):
        sl["theme"] = _theme_for(i, "ivory")
    return {"title": _s(keyword or preset_label(preset), 60), "theme": "ivory",
            "slides": slides, "preset": normalize_preset(preset),
            "note": "예시 수치", "fallback": True}


# ------------------------------------------------------------------ 화면에 뜬 도표 설명 (대본 프롬프트·장면 제목)
def slide_heading(slide, i=0):
    """장면 제목(챕터·타임스탬프 라벨) — 도표를 한눈에 알아볼 짧은 이름."""
    sl = slide if isinstance(slide, dict) else {}
    t = sl.get("type")
    if t == "hook":
        return _s("%s — %s" % (sl.get("big") or "", sl.get("title") or ""), 28) or "후킹 질문"
    if t == "big_number":
        return _s("%s %s" % (sl.get("number") or "", sl.get("label") or ""), 28) or "핵심 숫자"
    if t == "stick_compare":
        return _s(sl.get("title") or "자세 비교", 28)
    if t == "checklist":
        return _s(sl.get("title") or "체크리스트", 28)
    if t == "timeline":
        return _s(sl.get("title") or "30일 루틴", 28)
    if t == "bar":
        return _s(sl.get("title") or "막대그래프", 28)
    if t == "line":
        return _s(sl.get("title") or "꺾은선 그래프", 28)
    if t == "summary":
        return _s(sl.get("title") or "정리", 28)
    if t == "photo":
        return _s(sl.get("title") or sl.get("big") or "실사 컷", 28)
    return "장면 %d" % (i + 1)


def slide_text(slide):
    """도표 내용 한 줄 요약 — 대본이 화면 숫자·자세와 말을 맞추게."""
    sl = slide if isinstance(slide, dict) else {}
    t = sl.get("type")
    if t == "hook":
        return "후킹 큰 글씨 '%s' · %s / %s" % (sl.get("big", ""), sl.get("title", ""), sl.get("sub", ""))
    if t == "big_number":
        return "큰 숫자 '%s' — %s · %s" % (sl.get("number", ""), sl.get("label", ""), sl.get("sub", ""))
    if t == "stick_compare":
        L, R = sl.get("left") or {}, sl.get("right") or {}
        return ("스틱맨 자세 비교 '%s' — 왼쪽 [%s | %s] vs 오른쪽 [%s | %s]"
                % (sl.get("title", ""), L.get("label", ""), L.get("note", ""),
                   R.get("label", ""), R.get("note", "")))
    if t == "bar":
        items = " · ".join("%s %s%s" % (x["name"], fmt_num(x["value"]), sl.get("unit", ""))
                           for x in (sl.get("items") or []))
        return "막대그래프 '%s' — %s%s" % (sl.get("title", ""), items,
                                          (" (" + sl.get("note") + ")") if sl.get("note") else "")
    if t == "line":
        pts = " → ".join("%s %s%s" % (l, fmt_num(v), sl.get("unit", ""))
                         for l, v in zip(sl.get("labels") or [], sl.get("values") or []))
        return "꺾은선 그래프 '%s' — %s%s" % (sl.get("title", ""), pts,
                                            (" (" + sl.get("note") + ")") if sl.get("note") else "")
    if t == "checklist":
        return "체크리스트 '%s' — %s" % (sl.get("title", ""), " / ".join(sl.get("items") or []))
    if t == "timeline":
        return "루틴 타임라인 '%s' — %s" % (
            sl.get("title", ""), " / ".join("%s: %s" % (x["label"], x["text"])
                                             for x in (sl.get("steps") or [])))
    if t == "summary":
        return "정리 카드 '%s' — %s" % (sl.get("title", ""), " / ".join(sl.get("items") or []))
    if t == "photo":
        return "실사 사진 컷 — 큰 글씨 '%s' · %s / %s" % (sl.get("big", ""), sl.get("title", ""), sl.get("sub", ""))
    return ""


def plan_extra(s, i=0, n_scenes=0, keyword=""):
    """설계도 장면 dict → slide·chapter·pointLabel (info_mod.plan_extra 와 같은 자리)."""
    s = s if isinstance(s, dict) else {}
    sl = s.get("slide") if isinstance(s.get("slide"), dict) else None
    if sl is None and s.get("type") in SLIDE_TYPES:
        sl = normalize_slide(s, i, keyword, "")
    heading = slide_heading(sl or {"title": s.get("heading")}, i)
    return {"slide": sl, "pointLabel": heading[:20], "chapter": heading[:20]}


# ------------------------------------------------------------------ 글꼴 · 그리기 도우미
def _font(size, bold=True):
    from . import stickman as stick_mod
    return stick_mod._font(int(size), bool(bold))


def _text_w(d, text, font):
    if font is None:
        return 0
    try:
        return int(d.textlength(str(text), font=font))
    except Exception:
        b = d.textbbox((0, 0), str(text), font=font)
        return b[2] - b[0]


def _stroke(font):
    try:
        sz = int(getattr(font, "size", 24) or 24)
    except Exception:
        sz = 24
    return max(1, int(round(sz * 0.032)))


def _draw(d, xy, text, font, fill, bold=True, anchor=None):
    if font is None or not str(text or ""):
        return
    sw = _stroke(font) if bold else 0
    kw = {"font": font, "fill": fill, "stroke_width": sw, "stroke_fill": fill}
    if anchor:
        kw["anchor"] = anchor
    d.text(xy, str(text), **kw)


def _fit(text, max_w, size, bold=True, min_size=18):
    """max_w 안에 들어가는 가장 큰 글꼴."""
    s = int(size)
    while s > min_size:
        f = _font(s, bold)
        if f is None:
            return None, s
        if _text_w(None if False else _probe(), text, f) <= max_w:
            return f, s
        s -= 2
    return _font(min_size, bold), min_size


class _Probe:
    def textlength(self, text, font=None):
        b = font.getbbox(str(text)) if hasattr(font, "getbbox") else (0, 0, 0, 0)
        return b[2] - b[0]


_PROBE = None


def _probe():
    global _PROBE
    if _PROBE is None:
        try:
            from PIL import Image, ImageDraw
            _PROBE = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        except Exception:
            _PROBE = _Probe()
    return _PROBE


def _wrap(d, text, font, max_w, max_lines=2):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return []
    lines, cur = [], ""
    for tok in re.findall(r"\S+\s*", t):
        cand = cur + tok
        if d.textlength(cand.rstrip(), font=font) <= max_w or not cur:
            if not cur and d.textlength(cand.rstrip(), font=font) > max_w:
                piece = ""
                for ch in cand.rstrip():
                    if d.textlength(piece + ch, font=font) > max_w and piece:
                        lines.append(piece.strip())
                        piece = ch
                    else:
                        piece += ch
                cur = piece + " "
            else:
                cur = cand
        else:
            lines.append(cur.strip())
            cur = tok
    if cur.strip():
        lines.append(cur.strip())
    return lines[:max_lines] if max_lines else lines


def _fit_lines(d, text, max_w, size, max_lines=2, bold=True, min_size=22):
    """줄바꿈하면서 max_lines 안에 들어가는 글꼴·줄 목록."""
    s = int(size)
    while s > min_size:
        f = _font(s, bold)
        if f is None:
            return None, []
        lines = _wrap(d, text, f, max_w, max_lines=max_lines + 2)
        if len(lines) <= max_lines and all(d.textlength(ln, font=f) <= max_w for ln in lines):
            return f, lines
        s -= 2
    f = _font(min_size, bold)
    return f, _wrap(d, text, f, max_w, max_lines=max_lines)


def _bg(w, h, theme):
    from PIL import Image, ImageDraw
    th = THEMES[theme]
    im = Image.new("RGB", (w, h), th["bg_top"])
    d = ImageDraw.Draw(im)
    top, bot = th["bg_top"], th["bg_bot"]
    for y in range(h):
        t = y / float(max(1, h - 1))
        c = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    return im, d


def _card(d, box, th, radius=28, fill=None, outline=None, width=2):
    x0, y0, x1, y1 = [int(v) for v in box]
    d.rounded_rectangle([x0, y0, x1, y1], radius=radius,
                        fill=fill or th["card"], outline=outline or th["card_line"], width=width)


def _chip(d, xy, text, th, size=26, fg=None, bg=None, border=None, pad=(16, 8), bold=True, anchor_right=False):
    """작은 라운드 태그 — 글씨 길이에 맞춘 폭. xy=(x, y) 또는 anchor_right 면 오른쪽 끝이 x."""
    f = _font(size, bold)
    if f is None:
        return 0
    tw = _text_w(d, text, f)
    w = tw + pad[0] * 2
    h = int(size * 1.25) + pad[1] * 2
    x, y = xy
    if anchor_right:
        x = x - w
    d.rounded_rectangle([int(x), int(y), int(x + w), int(y + h)], radius=int(h * 0.32),
                        fill=bg or th["chip"], outline=border or th["card_line"], width=1)
    _draw(d, (int(x + pad[0]), int(y + pad[1] - 2)), text, f, fg or th["text"], bold=bold)
    return w


# ------------------------------------------------------------------ 스틱맨 그리기
def draw_pose(d, pose_key, box, th, flip=False):
    """box=(x0,y0,x1,y1) 안에 스틱맨 자세를 그린다. 100×140 상자 비율 유지."""
    pose = POSES.get(pose_key) or POSES["squat_good"]
    x0, y0, x1, y1 = [float(v) for v in box]
    bw, bh = x1 - x0, y1 - y0
    scale = min(bw / 100.0, bh / 140.0)
    ox = x0 + (bw - 100.0 * scale) / 2.0
    oy = y0 + (bh - 140.0 * scale) / 2.0

    def P(x, y):
        px = ox + (100.0 - x if flip else x) * scale
        return (px, oy + y * scale)

    # 바닥 선
    fy = oy + float(pose.get("floor", 132)) * scale
    d.line([(x0 + bw * 0.06, fy), (x1 - bw * 0.06, fy)], fill=th["floor"], width=max(2, int(scale * 0.9)))
    lw_body = max(4, int(round(scale * 3.6)))
    lw_limb = max(3, int(round(scale * 2.8)))
    lw_ghost = max(2, int(round(scale * 2.2)))
    ghost_col = tuple(int(th["ink"][i] * 0.55 + th["card"][i] * 0.45) for i in range(3))
    # 보조 다리 먼저(뒤에)
    for (sx1, sy1, sx2, sy2, kind) in pose["segs"]:
        if kind != "ghost":
            continue
        a, b = P(sx1, sy1), P(sx2, sy2)
        d.line([a, b], fill=ghost_col, width=lw_ghost)
        rr = lw_ghost * 0.5
        for px, py in (a, b):
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=ghost_col)
    for (sx1, sy1, sx2, sy2, kind) in pose["segs"]:
        if kind == "ghost":
            continue
        a, b = P(sx1, sy1), P(sx2, sy2)
        w = lw_body if kind == "body" else lw_limb
        d.line([a, b], fill=th["ink"], width=w)
        rr = w * 0.5
        for px, py in (a, b):
            d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=th["ink"])
    hx, hy, hr = pose.get("head", (50, 18, 10))
    cx, cy = P(hx, hy)
    r = hr * scale
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=th["ink"])
    # 머리 안쪽 작은 카드색 점(눈 같은 포인트) — 살짝 입체감
    er = max(2.0, r * 0.16)
    d.ellipse([cx + r * 0.32 - er, cy - r * 0.12 - er, cx + r * 0.32 + er, cy - r * 0.12 + er],
              fill=th["card"])


def _mark_badge(d, cx, cy, r, ok, th):
    """✓ / ✗ 표시 — 동그라미 안에 선으로 그린다."""
    col = th["good"] if ok else th["bad"]
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
    w = max(3, int(r * 0.28))
    if ok:
        d.line([(cx - r * 0.42, cy + r * 0.02), (cx - r * 0.1, cy + r * 0.36),
                (cx + r * 0.46, cy - r * 0.34)], fill=(255, 255, 255), width=w, joint="curve")
    else:
        q = r * 0.36
        d.line([(cx - q, cy - q), (cx + q, cy + q)], fill=(255, 255, 255), width=w)
        d.line([(cx + q, cy - q), (cx - q, cy + q)], fill=(255, 255, 255), width=w)


# ------------------------------------------------------------------ 도표별 그리기
def _draw_hook(im, d, sl, box, th):
    if sl.get("_photo"):
        _draw_photo_text(d, sl, box, th, photo=True)
        return
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2
    big = str(sl.get("big") or "?")
    f_big, _ = _fit(big, (x1 - x0) * 0.9, 280, True, 90)
    _draw(d, (cx, y0 + 150), big, f_big, th["accent"], bold=True, anchor="mm")
    # 밑줄 포인트 바
    bw = 220
    d.rounded_rectangle([cx - bw // 2, y0 + 270, cx + bw // 2, y0 + 284], radius=7, fill=th["accent"])
    f_t, lines = _fit_lines(d, sl.get("title") or "", (x1 - x0) * 0.86, 62, max_lines=2, min_size=34)
    yy = y0 + 330
    for ln in lines:
        _draw(d, (cx, yy), ln, f_t, th["text"], bold=True, anchor="mm")
        yy += 76
    if sl.get("sub"):
        f_s, lines = _fit_lines(d, sl["sub"], (x1 - x0) * 0.8, 38, max_lines=2, bold=False, min_size=26)
        yy += 10
        for ln in lines:
            _draw(d, (cx, yy), ln, f_s, th["sub"], bold=False, anchor="mm")
            yy += 50


def _draw_big_number(im, d, sl, box, th):
    if sl.get("_photo"):
        _draw_photo_text(d, sl, box, th, photo=True)
        return
    x0, y0, x1, y1 = box
    cx = (x0 + x1) // 2
    _card(d, (x0 + 60, y0 + 10, x1 - 60, y1 - 10), th, radius=36)
    num = str(sl.get("number") or "?")
    f_n, _ = _fit(num, (x1 - x0) * 0.8, 210, True, 70)
    _draw(d, (cx, y0 + 190), num, f_n, th["accent"], bold=True, anchor="mm")
    if sl.get("label"):
        f_l, _ = _fit(sl["label"], (x1 - x0) * 0.78, 58, True, 34)
        _draw(d, (cx, y0 + 340), sl["label"], f_l, th["text"], bold=True, anchor="mm")
    if sl.get("sub"):
        f_s, lines = _fit_lines(d, sl["sub"], (x1 - x0) * 0.78, 40, max_lines=2, bold=False, min_size=26)
        yy = y0 + 430
        for ln in lines:
            _draw(d, (cx, yy), ln, f_s, th["sub"], bold=False, anchor="mm")
            yy += 52


def _draw_stick_compare(im, d, sl, box, th):
    x0, y0, x1, y1 = box
    gap = 70
    half = (x1 - x0 - gap) // 2
    focus = str(sl.get("_focus_side") or "")
    if focus in ("left", "right"):
        # v2.3.30 — 다중 컷: 한쪽 자세만 큰 화면으로 (틀린 자세 컷 / 올바른 자세 컷이 서로 다른 그림)
        ok = focus == "right"
        cx0, cy0, cx1, cy1 = x0, y0, x1, y1
        side = sl.get(focus) or {}
        col = th["good"] if ok else th["bad"]
        _card(d, (cx0, cy0, cx1, cy1), th, radius=30)
        d.rounded_rectangle([cx0, cy0, cx1, cy0 + 14], radius=7, fill=col)
        lab = side.get("label") or ("올바른 자세" if ok else "틀린 자세")
        f_l, lab_lines = _fit_lines(d, lab, (cx1 - cx0) - 260, 46, max_lines=1, min_size=28)
        _mark_badge(d, cx0 + 70, cy0 + 84, 32, ok, th)
        _draw(d, (cx0 + 124, cy0 + 56), (lab_lines or [lab])[0], f_l, col, bold=True)
        px0, py0, px1, py1 = cx0 + 420, cy0 + 110, cx1 - 420, cy1 - 150
        draw_pose(d, side.get("pose") or ("squat_good" if ok else "squat_wrong"),
                  (px0, py0, px1, py1), th)
        note = side.get("note") or ""
        if note:
            f_n, lines = _fit_lines(d, note, (cx1 - cx0) - 240, 40, max_lines=2, bold=False, min_size=26)
            yy = cy1 - (72 if len(lines) == 1 else 124)
            for ln in lines:
                _draw(d, ((cx0 + cx1) // 2, yy), ln, f_n, th["sub"], bold=False, anchor="mm")
                yy += 50
        return
    sides = [("left", (x0, y0, x0 + half, y1), False),
             ("right", (x0 + half + gap, y0, x1, y1), True)]
    for key, (cx0, cy0, cx1, cy1), ok in sides:
        side = sl.get(key) or {}
        col = th["good"] if ok else th["bad"]
        _card(d, (cx0, cy0, cx1, cy1), th, radius=30)
        # 상단 컬러 띠
        d.rounded_rectangle([cx0, cy0, cx1, cy0 + 14], radius=7, fill=col)
        # 라벨 칩
        lab = side.get("label") or ("올바른 자세" if ok else "틀린 자세")
        f_l, lab_lines = _fit_lines(d, lab, (cx1 - cx0) - 150, 36, max_lines=1, min_size=24)
        _mark_badge(d, cx0 + 54, cy0 + 72, 26, ok, th)
        _draw(d, (cx0 + 96, cy0 + 50), (lab_lines or [lab])[0], f_l, col, bold=True)
        # 자세 그림 영역
        px0, py0, px1, py1 = cx0 + 60, cy0 + 112, cx1 - 60, cy0 + 540
        draw_pose(d, side.get("pose") or ("squat_good" if ok else "squat_wrong"),
                  (px0, py0, px1, py1), th)
        # 설명 한 줄
        note = side.get("note") or ""
        if note:
            f_n, lines = _fit_lines(d, note, (cx1 - cx0) - 80, 32, max_lines=2, bold=False, min_size=22)
            yy = cy1 - (58 if len(lines) == 1 else 104)
            for ln in lines:
                _draw(d, ((cx0 + cx1) // 2, yy), ln, f_n, th["sub"], bold=False, anchor="mm")
                yy += 42
    # 가운데 VS 배지
    mx, my = (x0 + x1) // 2, (y0 + y1) // 2
    rr = 46
    d.ellipse([mx - rr, my - rr, mx + rr, my + rr], fill=th["accent"])
    f_v = _font(42, True)
    _draw(d, (mx, my - 2), "VS", f_v, th["bg_top"], bold=True, anchor="mm")


def _bar_colors(th):
    return [th["accent"], th["blue"], th["good"], th["bad"], th["sub"]]


def _draw_bar(im, d, sl, box, th):
    x0, y0, x1, y1 = box
    _card(d, (x0 + 30, y0, x1 - 30, y1), th, radius=30)
    cx0, cx1 = x0 + 90, x1 - 90
    items = sl.get("items") or []
    unit = sl.get("unit") or ""
    y = y0 + 44
    if unit:
        _chip(d, (cx1, y0 + 42), "단위: " + unit, th, size=26, anchor_right=True)
    if not items:
        return
    vmax = max([float(it.get("value") or 0) for it in items] + [1e-9])
    n = len(items)
    area_top = y + 24
    area_bot = y1 - (56 if sl.get("note") else 36)
    row_h = (area_bot - area_top) / float(n)
    bar_h = min(86.0, row_h * 0.56)
    cols = _bar_colors(th)
    focus = sl.get("_focus_item")
    try:
        focus = int(focus) if focus is not None else None
    except Exception:
        focus = None
    name_w = int((cx1 - cx0) * 0.26)
    x_bar = cx0 + name_w + 24
    val_w = int((cx1 - cx0) * 0.16)
    max_bar_w = (cx1 - x_bar) - val_w - 16
    for i, it in enumerate(items):
        ry = area_top + i * row_h + (row_h - bar_h) / 2.0
        col = cols[i % len(cols)]
        fg = th["text"]
        if focus is not None and i != focus:
            col = tuple(int(th["track"][k] * 0.62 + col[k] * 0.38) for k in range(3))
            fg = th["muted"]
        if focus is not None and i == focus:
            d.rounded_rectangle([cx0 - 14, int(ry - 8), cx1 + 14, int(ry + bar_h + 8)],
                                radius=18, outline=th["accent"], width=5)
        f_n, _ = _fit(it["name"], name_w, 38, True, 24)
        _draw(d, (cx0, ry + (bar_h - 46) / 2.0), it["name"], f_n, fg, bold=True)
        # 트랙
        d.rounded_rectangle([x_bar, ry, x_bar + max_bar_w, ry + bar_h], radius=int(bar_h * 0.24),
                            fill=th["track"])
        bw = max(18.0, (float(it["value"]) / vmax) * max_bar_w)
        d.rounded_rectangle([x_bar, ry, x_bar + bw, ry + bar_h], radius=int(bar_h * 0.24), fill=col)
        val_txt = "%s%s" % (fmt_num(it["value"]), (" " + unit) if unit else "")
        f_v, _ = _fit(val_txt, val_w, 44, True, 24)
        _draw(d, (x_bar + bw + 18, ry + (bar_h - 52) / 2.0), val_txt, f_v, fg, bold=True)
    if sl.get("note"):
        f_note, _ = _fit(sl["note"], cx1 - cx0, 26, False, 18)
        _draw(d, (cx0, y1 - 46), sl["note"], f_note, th["muted"], bold=False)


def _draw_line(im, d, sl, box, th):
    x0, y0, x1, y1 = box
    _card(d, (x0 + 30, y0, x1 - 30, y1), th, radius=30)
    cx0, cx1 = x0 + 110, x1 - 110
    labels = sl.get("labels") or []
    values = [float(v) for v in (sl.get("values") or [])]
    unit = sl.get("unit") or ""
    if unit:
        _chip(d, (cx1, y0 + 42), "단위: " + unit, th, size=26, anchor_right=True)
    if len(values) < 2:
        return
    note = sl.get("note") or ""
    gx0, gx1 = cx0 + 70, cx1 - 40
    gy0 = y0 + 170
    gy1 = y1 - (130 if note else 96)
    vmax = max(values)
    vmin = min(values)
    span = max(1e-9, vmax - vmin)
    # 바닥은 0부터 — 눈금이 깔끔하고 '작은 차이를 과장'하지 않는다
    lo = 0.0
    rng = max(1e-9, vmax)
    # 가로 그리드 + y 눈금
    for g in range(4):
        gy = gy0 + (gy1 - gy0) * g / 3.0
        d.line([(gx0, gy), (gx1, gy)], fill=th["grid"], width=2)
        val = vmax * (3 - g) / 3.0
        f_g = _font(24, False)
        _draw(d, (gx0 - 16, gy - 16), fmt_num(val), f_g,
              th["muted"], bold=False, anchor="ra")
    pts = []
    n = len(values)
    for i, v in enumerate(values):
        px = gx0 + (gx1 - gx0) * (i / float(max(1, n - 1)))
        py = gy1 - (gy1 - gy0) * ((v - lo) / rng)
        pts.append((px, py))
    # 선 아래 옅은 채움
    poly = pts + [(pts[-1][0], gy1), (pts[0][0], gy1)]
    fillc = tuple(int(th["bg_top"][k] * 0.72 + th["accent"][k] * 0.28) for k in range(3))
    d.polygon(poly, fill=fillc)
    d.line(pts, fill=th["accent"], width=9, joint="curve")
    focus = sl.get("_focus_point")
    try:
        focus = int(focus) if focus is not None else None
    except Exception:
        focus = None
    for i, ((px, py), v) in enumerate(zip(pts, values)):
        rr = 24 if (focus is not None and i == focus) else (10 if focus is not None else 15)
        fill = th["accent"] if (focus is None or i == focus) else th["muted"]
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=fill, outline=th["card"], width=5)
        f_v, _ = _fit("%s%s" % (fmt_num(v), (" " + unit) if unit else ""), 220, 32, True, 20)
        _draw(d, (px, py - 48), "%s%s" % (fmt_num(v), (" " + unit) if unit else ""), f_v,
              th["text"] if (focus is None or i == focus) else th["muted"], bold=True, anchor="mm")
        lb = labels[i] if i < len(labels) else str(i + 1)
        f_l, _ = _fit(lb, 140, 30, True, 20)
        _draw(d, (px, gy1 + 36), lb, f_l,
              th["sub"] if (focus is None or i == focus) else th["muted"], bold=True, anchor="mm")
    if note:
        f_note, _ = _fit(note, cx1 - cx0, 26, False, 18)
        _draw(d, (cx0, y1 - 46), note, f_note, th["muted"], bold=False)


def _draw_checklist(im, d, sl, box, th):
    _draw_list_card(im, d, sl, box, th, numbered=False)


def _draw_summary(im, d, sl, box, th):
    _draw_list_card(im, d, sl, box, th, numbered=True)


def _draw_list_card(im, d, sl, box, th, numbered=False):
    x0, y0, x1, y1 = box
    _card(d, (x0 + 40, y0, x1 - 40, y1), th, radius=30)
    cx0, cx1 = x0 + 96, x1 - 96
    y = y0 + 44
    items = sl.get("items") or []
    n = max(1, len(items))
    area_h = (y1 - 36) - y
    row_h = min(118.0, area_h / float(n))
    focus = sl.get("_focus_item")
    try:
        focus = int(focus) if focus is not None else None
    except Exception:
        focus = None
    for i, it in enumerate(items):
        ry = y + i * row_h
        hi = (focus is not None and i == focus)
        dim = (focus is not None and i != focus)
        # 행 배경
        d.rounded_rectangle([cx0 - 20, ry, cx1 + 20, ry + row_h - 14], radius=18,
                            fill=th["card"] if hi else th["chip"],
                            outline=th["accent"] if hi else None, width=5 if hi else 0)
        cx = cx0 + 38
        cy = ry + (row_h - 14) / 2.0
        if numbered:
            d.ellipse([cx - 28, cy - 28, cx + 28, cy + 28],
                      fill=th["muted"] if dim else th["accent"])
            f_num = _font(34, True)
            _draw(d, (cx, cy - 2), str(i + 1), f_num, th["bg_top"], bold=True, anchor="mm")
        else:
            # 체크 박스
            d.rounded_rectangle([cx - 28, cy - 28, cx + 28, cy + 28], radius=12,
                                fill=th["track"] if dim else th["good"])
            d.line([(cx - 14, cy + 1), (cx - 4, cy + 12), (cx + 15, cy - 11)],
                   fill=(255, 255, 255), width=6, joint="curve")
        f_it, lines = _fit_lines(d, it, cx1 - (cx0 + 96), 40, max_lines=1, min_size=24)
        txt = (lines or [it])[0]
        f_it2, _ = _fit(txt, cx1 - (cx0 + 96), 40, True, 20)
        _draw(d, (cx0 + 92, cy - 30), txt, f_it2, th["muted"] if dim else th["text"], bold=True)


def _draw_timeline(im, d, sl, box, th):
    x0, y0, x1, y1 = box
    _card(d, (x0 + 30, y0, x1 - 30, y1), th, radius=30)
    cx0, cx1 = x0 + 90, x1 - 90
    steps = sl.get("steps") or []
    n = max(1, len(steps))
    line_y = y0 + 236
    d.line([(cx0 + 40, line_y), (cx1 - 40, line_y)], fill=th["card_line"], width=10)
    col = (cx1 - cx0) / float(n)
    focus = sl.get("_focus_step")
    try:
        focus = int(focus) if focus is not None else None
    except Exception:
        focus = None
    for i, st in enumerate(steps):
        mx = cx0 + col * (i + 0.5)
        hi = (focus is not None and i == focus)
        dim = (focus is not None and i != focus)
        # 노드
        rr = 38 if hi else 30
        d.ellipse([mx - rr, line_y - rr, mx + rr, line_y + rr],
                  fill=th["muted"] if dim else th["accent"])
        f_no = _font(30, True)
        _draw(d, (mx, line_y - 1), str(i + 1), f_no, th["bg_top"], bold=True, anchor="mm")
        # 단계 라벨
        f_lb, _ = _fit(st.get("label") or "", col - 30, 44, True, 24)
        _draw(d, (mx, line_y - 92), st.get("label") or "", f_lb,
              th["muted"] if dim else th["accent"], bold=True, anchor="mm")
        # 카드
        cw = min(col - 36, 330)
        bx0, bx1 = mx - cw / 2.0, mx + cw / 2.0
        by0 = line_y + 66
        by1 = min(y1 - 40, by0 + 230)
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=20,
                            fill=th["card"] if hi else th["chip"],
                            outline=th["accent"] if hi else th["card_line"],
                            width=5 if hi else 2)
        f_tx, lines = _fit_lines(d, st.get("text") or "", cw - 40, 34, max_lines=3, bold=True, min_size=22)
        ty = by0 + (by1 - by0 - len(lines) * 44) / 2.0 + 4
        for ln in lines:
            _draw(d, (mx, ty), ln, f_tx, th["muted"] if dim else th["text"], bold=True, anchor="ma")
            ty += 44
        # 연결선
        d.line([(mx, line_y + 30), (mx, by0)], fill=th["card_line"], width=4)


def _draw_crisp(d, xy, text, font, fill, stroke=(0, 0, 0), sw=None, anchor=None, bold=True):
    """실사 사진 위 글씨 — 검정 외곽선을 따로 줘서 어떤 사진 위에서도 또렷하게."""
    if font is None or not str(text or ""):
        return
    if sw is None:
        sw = _stroke(font) if bold else 0
    kw = {"font": font, "fill": fill, "stroke_width": max(0, int(sw)), "stroke_fill": stroke}
    if anchor:
        kw["anchor"] = anchor
    d.text(xy, str(text), **kw)


def _draw_photo_text(d, sl, box, th, photo=True):
    """실사 배경 위 큰 핵심 숫자/라벨 3단 — 왼쪽 정렬 + 노란 포인트 바."""
    x0, y0, x1, y1 = box
    x = x0 + 24
    t = sl.get("type")
    if t == "big_number":
        big, title, sub = sl.get("number") or "?", sl.get("label") or "", sl.get("sub") or ""
    else:
        big, title, sub = sl.get("big") or "?", sl.get("title") or "", sl.get("sub") or ""
    accent = (255, 204, 64)
    # 왼쪽 포인트 바
    d.rounded_rectangle([x, y0 + 190, x + 14, y0 + 470], radius=7, fill=accent)
    tx = x + 44
    f_big, _ = _fit(big, (x1 - tx) * 0.9, 250, True, 80)
    _draw_crisp(d, (tx, y0 + 196), big, f_big, accent, stroke=(0, 0, 0),
                sw=max(3, int(round((getattr(f_big, "size", 100)) * 0.045))), anchor="la")
    f_t, tlines = _fit_lines(d, title, (x1 - tx) * 0.92, 64, max_lines=2, min_size=36)
    yy = y0 + 480
    for ln in tlines:
        _draw_crisp(d, (tx, yy), ln, f_t, (255, 255, 255), stroke=(0, 0, 0), sw=4, anchor="la")
        yy += 78
    if sub:
        f_s, slines = _fit_lines(d, sub, (x1 - tx) * 0.86, 40, max_lines=2, bold=False, min_size=26)
        yy += 6
        for ln in slines:
            _draw_crisp(d, (tx, yy), ln, f_s, (236, 242, 252), stroke=(0, 0, 0), sw=3, bold=False, anchor="la")
            yy += 52


def _draw_photo(im, d, sl, box, th):
    """실사 배경 컷 — 사진이 있으면 사진 위 3단 글씨, 없으면 어두운 그라데이션 보드."""
    if sl.get("_photo"):
        _draw_photo_text(d, sl, box, th, photo=True)
        return
    _card(d, (box[0] + 40, box[1], box[2] - 40, box[3]), th, radius=30)
    _draw_photo_text(d, sl, box, th, photo=False)


def draw_slide(slide, idx=0, total=1, w=W, h=H, board_note="", fallback=False,
               watermark=DEFAULT_CHANNEL_NAME, overlay_only=False):
    """슬라이드 하나 = 1920×1080 컷(PIL Image) — 실사 배경 컷 또는 다크/아이보리 도표 컷.

    우상단에 '알고보면 TV' 워터마크가 항상 찍힌다.
    v2.3.31 — overlay_only=True: 배경 사진 없이 글자·뱃지·워터마크만 투명 PNG 로 그린다
    (실사 동영상 클립 위에 겹쳐 쓸 때 쓴다).
    """
    from PIL import Image, ImageDraw
    sl = slide if isinstance(slide, dict) else {}
    theme = theme_of(sl.get("theme"), "dark" if idx % 2 == 0 else "ivory")
    th = THEMES[theme]
    photo_ok = False
    ph = str(sl.get("photo") or "")
    if overlay_only:
        im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        if sl.get("type") in PHOTO_TYPES and ph:
            th = THEMES["dark"]
            photo_ok = True
    else:
        im, d = _bg(w, h, theme)
        if sl.get("type") in PHOTO_TYPES and ph and os.path.isfile(ph):
            try:
                first_frame = bool(sl.get("_first")) or int(idx or 0) == 0
                im = photo_canvas(ph, w, h, first=first_frame)
                d = ImageDraw.Draw(im)
                th = THEMES["dark"]          # 실사 위 글씨는 밝은 색(흰색·노랑) + 검정 외곽선
                photo_ok = True
            except Exception:
                photo_ok = False
                im, d = _bg(w, h, theme)
                th = THEMES[theme]
    sx = w / float(W)
    sy = h / float(H)
    mx = int(110 * sx)
    sl_draw = dict(sl, _photo=photo_ok) if photo_ok else sl
    # 머리글 — 왼쪽 태그('건강·운동 도표') · 우상단 워터마크('건강창고') · 장면 번호
    if photo_ok:
        # v2.3.32 — 화사하고 깔끔한 배지: 크림 화이트 칩 + 골드 테두리 + 짙은 글씨
        f_tag = _font(int(24 * sy), True)
        tw = _text_w(d, "건강·운동 도표", f_tag) if f_tag is not None else 0
        d.rounded_rectangle([mx, int(42 * sy), mx + tw + int(34 * sx), int(42 * sy) + int(48 * sy)],
                            radius=int(14 * sy), fill=(255, 252, 244),
                            outline=(255, 190, 70), width=max(2, int(3 * sy)))
        d.rounded_rectangle([mx + int(11 * sx), int(55 * sy),
                             mx + int(17 * sx), int(77 * sy)],
                            radius=int(3 * sy), fill=(255, 176, 32))
        _draw(d, (mx + int(24 * sx), int(48 * sy)), "건강·운동 도표", f_tag, (24, 30, 40), bold=True)
    else:
        _chip(d, (mx, int(42 * sy)), "건강·운동 도표", th, size=int(24 * sy),
              fg=th["bg_top"], bg=th["accent"], border=th["accent"], pad=(int(14 * sx), int(6 * sy)))
    wm = _s(watermark or DEFAULT_CHANNEL_NAME, 12) or DEFAULT_CHANNEL_NAME
    f_wm = _font(int(42 * sy), True)
    wm_w = _text_w(d, wm, f_wm) if f_wm is not None else 0
    if f_wm is not None:
        if photo_ok:
            # 사진 위 워터마크 — 부드러운 그림자 + 흰 글씨 (둘 다 오른쪽 정렬)
            d.text((w - mx + 3, int(36 * sy) + 3), wm, font=f_wm, fill=(0, 0, 0), anchor="ra")
            _draw_crisp(d, (w - mx, int(36 * sy)), wm, f_wm, (255, 255, 255),
                        stroke=(0, 0, 0), sw=3, anchor="ra")
        else:
            _draw(d, (w - mx, int(36 * sy)), wm, f_wm, th["sub"], bold=True, anchor="ra")
    if total:
        ix = w - mx - wm_w - int(26 * sx)
        if photo_ok:
            f_ix = _font(int(24 * sy), True)
            _draw_crisp(d, (ix, int(44 * sy)), "%02d / %02d" % (min(total, idx + 1), total),
                        f_ix, (255, 255, 255), stroke=(0, 0, 0), sw=2, anchor="ra")
        else:
            _chip(d, (ix, int(42 * sy)), "%02d / %02d" % (min(total, idx + 1), total), th,
                  size=int(24 * sy), fg=th["sub"], bg=th["chip"], anchor_right=True,
                  pad=(int(14 * sx), int(6 * sy)))
    # 제목 — hook·big_number·photo 는 도표 안에 큰 글씨를 직접 그리므로 상단 제목을 비운다
    t = "" if sl.get("type") in PHOTO_TYPES else str(sl.get("title") or "")
    if t:
        f_t, _ = _fit(t, w - mx * 2 - 120, int(54 * sy), True, 30)
        _draw(d, (mx, int(100 * sy)), t, f_t, th["text"], bold=True)
    # 내용 상자 — 하단 자막(약 150px)과 안내문 자리를 비워 둔다
    box = (mx, int(196 * sy), w - mx, int(852 * sy))
    drawer = _DRAWERS.get(sl.get("type") or "", _draw_hook)
    try:
        drawer(im, d, sl_draw, box, th)
    except Exception:
        pass
    # 꼬리 안내문 + (실사면) 사진 출처
    f_foot = _font(int(23 * sy), False)
    if photo_ok:
        _draw_crisp(d, (mx, int(876 * sy)), FOOTER_NOTE, f_foot, (240, 244, 250),
                    stroke=(0, 0, 0), sw=2, bold=False)
        credit = photo_credit_line(sl)
        if credit:
            # 왼쪽 안내문과 겹치지 않게 남는 폭에 맞춰 줄인다(길면 …로 자름)
            foot_w = _text_w(d, FOOTER_NOTE, f_foot)
            room = (w - mx) - (mx + foot_w + int(36 * sx))
            txt = "사진: " + credit
            f_cr = _font(int(20 * sy), False)
            while f_cr is not None and _text_w(d, txt, f_cr) > room and int(getattr(f_cr, "size", 20)) > int(14 * sy):
                f_cr = _font(int(getattr(f_cr, "size", 20)) - 1, False)
            if f_cr is not None and _text_w(d, txt, f_cr) > room:
                while len(txt) > 8 and _text_w(d, txt + "…", f_cr) > room:
                    txt = txt[:-1]
                txt = txt.rstrip(" ·") + "…"
            if f_cr is not None and room > 60:
                _draw_crisp(d, (w - mx, int(878 * sy)), txt, f_cr, (232, 238, 248),
                            stroke=(0, 0, 0), sw=2, bold=False, anchor="ra")
    else:
        _draw(d, (mx, int(876 * sy)), FOOTER_NOTE, f_foot, th["muted"], bold=False)
    tag = "예시 수치" if (fallback or "예시" in str(sl.get("note") or "")) else ""
    if tag and not photo_ok:
        _chip(d, (w - mx, int(870 * sy)), tag, th, size=int(22 * sy), fg=th["muted"],
              bg=th["chip"], anchor_right=True, pad=(int(12 * sx), int(5 * sy)))
    return im


_DRAWERS = {
    "hook": _draw_hook, "big_number": _draw_big_number, "stick_compare": _draw_stick_compare,
    "bar": _draw_bar, "line": _draw_line, "checklist": _draw_checklist,
    "timeline": _draw_timeline, "summary": _draw_summary, "photo": _draw_photo,
}


# ------------------------------------------------------------------ 정지 그림 목록 (서버 그림 단계)
def render_still(slide, idx, total, path, w=W, h=H, fallback=False, watermark=DEFAULT_CHANNEL_NAME):
    im = draw_slide(slide, idx=idx, total=total, w=w, h=h, fallback=fallback, watermark=watermark)
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    im.save(path, "PNG")
    return path


def render_overlay_still(slide, idx, total, path, w=W, h=H, fallback=False,
                         watermark=DEFAULT_CHANNEL_NAME):
    """v2.3.31 — 실사 동영상 컷 위에 겹쳐 쓸 투명 PNG(글자·뱃지·워터마크만)."""
    im = draw_slide(slide, idx=idx, total=total, w=w, h=h, fallback=fallback,
                    watermark=watermark, overlay_only=True)
    ensure_dir(os.path.join(os.path.dirname(os.path.abspath(path))))
    im.save(path, "PNG")
    return path


def build_stills(board, n_scenes, folder, log=print, progress=None, watermark=DEFAULT_CHANNEL_NAME,
                 settings=None, searcher=None, photos=True):
    """장면 수만큼 건강 도표/실사 컷(1920×1080)을 만든다 → image plan 과 같은 모양의 기록 목록.

    photos=True 면 실사 배경 컷(hook·big_number·photo)에 합법 무료 스톡 사진을 먼저 매칭한다.
    (Pexels·Unsplash 키 → Openverse → Wikimedia Commons · AI 그림 서버 0회)
    """
    if not isinstance(board, dict):
        board = {}
    if photos:
        try:
            res = resolve_photos(board, folder, settings=settings, log=log, searcher=searcher)
            board["photoStats"] = {k: res.get(k) for k in ("resolved", "total")}
        except Exception as ex:
            log("실사 사진 매칭을 건너뜁니다 — 코드 도표로 계속: %s" % str(ex)[:120])
    img_dir = ensure_dir(os.path.join(folder, "images"))
    slides = list((board or {}).get("slides") or [])
    fallback = bool((board or {}).get("fallback"))
    n = max(1, int(n_scenes or 1))
    out = []
    for i in range(n):
        sl = slides[i % len(slides)] if slides else {"type": "hook", "big": "?", "title": "건강 도표"}
        path = os.path.join(img_dir, "scene_%03d.png" % (i + 1))
        try:
            render_still(sl, i, n, path, fallback=fallback, watermark=watermark)
        except Exception as ex:
            log("건강 도표 %d를 그리지 못했습니다: %s" % (i + 1, str(ex)[:120]))
            continue
        out.append({"path": path, "source": "health",
                    "credit": "건강 도표 직접 렌더링 (Pillow · 0원)", "license": "자체 제작",
                    "title": slide_heading(sl, i), "page": ""})
        if progress:
            progress((i + 1) * 100.0 / n, "건강 도표 준비 %d/%d" % (i + 1, n))
    if out:
        n_photo = sum(1 for x in out if any(bool(s.get("photo")) for s in slides
                                            if slide_heading(s, 0) == x.get("title")))
        log("건강창고 컷 %d장 완성 (실사 배경 + 스틱맨·도표 · 0원 · AI 그림 0%%%s)"
            % (len(out), " · 예시 수치" if fallback else ""))
    try:
        from .util import write_json
        write_json(os.path.join(folder, "도표.json"), board)
    except Exception:
        pass
    return out


# ------------------------------------------------------------------ v2.3.30 다중 컷 (대본 맞춤 사진 전환)
def sentence_terms(text, limit=3):
    """대본 문장의 한국어 키워드 → 영어 무료 스톡 검색어 (문장마다 다른 사진을 찾기 위한 것)."""
    t = str(text or "")
    out = []
    for ko, en in KO_EN_TERMS:
        if ko in t and en not in out:
            out.append(en)
        if len(out) >= limit:
            break
    return out


def queries_for_cut(text, base=None, preset="", strict_action=False):
    """컷 하나에 쓸 검색어 후보 — 핵심 동작 전용 검색어 → 문장 키워드 → 프리셋 → 일반 풀.

    v2.3.33 — '의자 스쿼트'·'허벅지'·'물 마시기'·'산책' 같은 핵심 동작·소재가 있으면
    일반 건강·아침식사 사진보다 그 동작 전용 검색어를 가장 먼저 쓴다.
    v2.3.35 — 자막 문장의 실제 동작·사물을 ACTION_QUERIES 전체에서 최대 3개까지 찾아 앞에 둔다.
    strict_action=True 면 동작 전용 검색어만 돌려준다(항목별 다른 사진 강제).
    """
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out:
            out.append(q)

    acts = action_queries(text, limit=3)
    if acts:
        for bw in HEALTH_BRIGHT_WORDS:
            add(acts[0] + " " + bw)
        add(acts[0])
        if "exercise" not in acts[0].lower():
            add(acts[0] + " exercise")
        for a in acts[1:]:
            add(a)
            add(a + " " + HEALTH_BRIGHT_WORDS[0])
    if strict_action and acts:
        return out
    terms = sentence_terms(text)
    if terms:
        base_q = " ".join(terms[:2]) if len(terms) >= 2 else terms[0]
        # v2.3.32 — 건강영상은 밝게: 밝은 자연광·화이트·따뜻한 톤 검색어를 먼저 넣는다
        for bw in HEALTH_BRIGHT_WORDS:
            add(base_q + " " + bw)
        if len(terms) >= 2:
            add(" ".join(terms[:2]))
            add(" ".join(terms[:2]) + " exercise")
        else:
            add(terms[0] + " exercise")
            add(terms[0] + " workout")
        add(terms[0] + " fitness")
    for q in (base or []):
        add(q)
    for q in (PRESET_PHOTO_QUERIES.get(normalize_preset(preset)) or []):
        add(q)
    for q in GENERIC_PHOTO_QUERIES:
        add(q)
    return out


def video_queries_for_cut(text, base=None, preset=""):
    """v2.3.35 — 자막 구간과 같은 주제의 Pixabay 영상 클립 검색어(밝은 톤 수식어 제외).

    자막의 핵심 동작·사물(예: 의자 스쿼트·물 마시기·혈압·산책)을 그대로 쿼리로 쓴다.
    'senior'가 붙은 쿼리는 뺀 형태도 함께 넣어 짧은 클립 풀을 넓힌다.
    """
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if not q or q in out:
            return
        low = q.lower()
        if "bright natural light" in low or "sunny white" in low or "warm daylight" in low:
            return
        out.append(q)

    for a in action_queries(text, limit=3):
        add(a)
        if "senior" in a.lower():
            add(re.sub(r"\bsenior\b", " ", a, flags=re.I))
    terms = sentence_terms(text)
    if terms:
        add(" ".join(terms[:2]) if len(terms) >= 2 else terms[0])
    if out:
        return out          # 자막 주제 전용 검색어가 있으면 일반 풀은 쓰지 않는다(엉뚱한 클립 방지)
    for q in (base or []):
        add(q)
    for q in (PRESET_PHOTO_QUERIES.get(normalize_preset(preset)) or []):
        add(q)
    for q in GENERIC_PHOTO_QUERIES:
        add(q)
    return out


def _sentence_big(text, fallback=""):
    """문장에서 큰 핵심 숫자 — '10초', '6세트', '30일', '3배' 같은 값 우선."""
    m = re.search(r"\d[\d,\.]*\s*(?:시간|분|초|세트|회|일|주|개월|년|배|%|퍼센트|kg|cm)", str(text or ""))
    if m:
        return _s(re.sub(r"\s+", " ", m.group(0)), 12)
    return _s(fallback, 12) or "?"


def _sentence_title(text, fallback=""):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    first = re.split(r"[,;]|그리고|하지만|그런데|그래서", t)[0].strip(" .!?~")
    first = first or t or str(fallback or "")
    return _s(first, 40) or _s(fallback, 40)


def _sentence_photo_slide(sl, text, preset=""):
    """도표 장면의 중간 컷 — 대본 문장에서 뽀은 큰 숫자·한 줄을 실사 사진 위에 얹는다."""
    sl = sl if isinstance(sl, dict) else {}
    qs = queries_for_cut(text, [sl.get("query") or ""] if sl.get("type") in PHOTO_TYPES else [], preset)
    return {"type": "photo",
            "big": _sentence_big(text, sl.get("number") or sl.get("big") or sl.get("title") or "?"),
            "title": _sentence_title(text, sl.get("title") or sl.get("label") or ""),
            "sub": _s(sl.get("title") or sl.get("label") or "", 40),
            "query": qs[0] if qs else "", "_queries": qs,
            "theme": sl.get("theme") or "dark", "_variant": 1}


def variant_slide(sl, part, total=1, text="", preset=""):
    """v2.3.30 — 한 장면을 여러 컷으로 나눌 때 컷마다 다른 시각 자료.

    · part 0 = 원래 슬라이드
    · 실사 슬라이드의 추가 컷 = 대본 문장의 숫자·한 줄을 제목으로 한 다른 실사 카드
    · 도표 슬라이드의 추가 컷 = 강조 항목/자세를 바꾼 도표 변형 + 배경 테마 교차
    """
    sl = dict(sl or {})
    try:
        part = int(part or 0)
    except Exception:
        part = 0
    if part <= 0:
        return sl
    t = sl.get("type")
    if t in PHOTO_TYPES:
        qs = queries_for_cut(text, [sl.get("query") or ""], preset)
        return {"type": "photo",
                "big": _sentence_big(text, sl.get("number") or sl.get("big") or ""),
                "title": _sentence_title(text, sl.get("title") or sl.get("label") or ""),
                "sub": _s(sl.get("sub") or sl.get("label") or "", 40),
                "query": qs[0] if qs else (sl.get("query") or ""), "_queries": qs,
                "theme": sl.get("theme") or "dark", "_variant": part}
    v = dict(sl)
    if t == "stick_compare":
        v["_focus_side"] = "left" if (part % 2 == 1) else "right"
    elif t == "bar" and sl.get("items"):
        v["_focus_item"] = (part - 1) % len(sl["items"])
    elif t in ("checklist", "summary") and sl.get("items"):
        v["_focus_item"] = (part - 1) % len(sl["items"])
    elif t == "timeline" and sl.get("steps"):
        v["_focus_step"] = (part - 1) % len(sl["steps"])
    elif t == "line" and sl.get("values"):
        v["_focus_point"] = (part - 1) % len(sl["values"])
    if part % 2 == 1:
        v["theme"] = "ivory" if theme_of(sl.get("theme"), "dark") == "dark" else "dark"
    v["_variant"] = part
    return v


def _search_page(searcher, q, s, limit=12, page=1):
    """검색기 호출 — 테스트의 단순 검색기(limit 인자만)도 그대로 받아 준다."""
    try:
        return list(searcher(q, s, limit, page=page) or [])
    except TypeError:
        try:
            return list(searcher(q, s, limit) or [])
        except Exception:
            return []
    except Exception:
        return []


def _find_cut_photo(queries, cache, used_urls, pdir, tag, s, searcher, downloader=None,
                    best_bright=False, used_ids=None, match_query=None, per_page=12,
                    max_pages=2, used_records=None, allow_reuse=False, strict=True):
    """검색어 후보를 돌며 아직 안 쓴 자막-맞춤 사진을 하나 내려받는다.

    v2.3.31 — 밝은 톤 우선: 너무 어두운 사진(BRIGHT_MIN 미만)은 버리고, 밝은 사진(BRIGHT_GOOD 이상)을
    먼저 쓴다. 후보를 몇 장 시도했는데도 그 사이 밝기뿐이면 가장 밝은 것을 되살려 쓴다.
    v2.3.33 — best_bright=True(첫 장면·첫 컷): 후보 중 가장 밝은 자연광 사진을 고른다
    (저조도·역광·실내 어두운 사진 제외 · FIRST_FRAME_MIN/GOOD).
    v2.3.35 — 장편 화면 반복 제거 · 자막↔화면 1:1:
      · used_urls 와 used_ids 를 영상 전체에서 공유해 같은 Pixabay 자산을 금지한다.
      · match_query(자막 핵심 검색어)와 Pixabay 태그의 겹침(SUBTITLE_MATCH_MIN)을 먼저 보고,
        안 맞으면 오프토픽을 거른 두 번째 완화 패스에서만 받는다.
      · 후보가 진짜 바닥나 allow_reuse=True 일 때만 used_records 의 기존 자산을 재사용한다.
    """
    from . import pixabay as _pb
    dl = downloader or download_photo
    used_ids = used_ids if used_ids is not None else set()
    used_records = used_records if used_records is not None else {}
    per_page = max(3, int(per_page or 12))
    pages = max(1, int(max_pages or 2))
    match_q = str(match_query or (queries[0] if queries else ""))

    def _used_flag(cand):
        u = str(cand.get("url") or "")
        cid = str(cand.get("id") or "")
        if not u:
            return True, u, cid
        return bool(u in used_urls or (cid and cid in used_ids)), u, cid

    def _mark_used(rec):
        used_urls.add(str(rec.get("url") or ""))
        if rec.get("id") is not None and str(rec.get("id")) != "":
            used_ids.add(str(rec.get("id")))

    if best_bright:
        bright_best = None
        trial = 0
        for q in queries:
            for page in range(1, pages + 1):
                key = (str(q), page, per_page)
                if key not in cache:
                    cache[key] = _search_page(searcher, q, s, per_page, page)
                for cand in cache[key]:
                    if not isinstance(cand, dict):
                        continue
                    is_used, u, cid = _used_flag(cand)
                    if is_used:
                        continue
                    if _is_offtopic(cand, q):
                        continue
                    if _is_dark_first_frame(cand):
                        continue
                    dest = os.path.join(pdir, "first_%s_%d.jpg" % (tag, trial))
                    try:
                        dl(u, dest)
                    except Exception:
                        continue
                    trial += 1
                    lv = _pb.image_luma(dest)
                    if lv is not None and lv < FIRST_FRAME_MIN:
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
                        if trial >= 4:
                            break
                        continue
                    rel = _subtitle_relevance(match_q, cand)
                    rec = dict(cand, path=dest, brightness=lv, tone=_photo_tone_score(dest),
                               query=q, tags=_s(cand.get("tags") or "", 300),
                               relevance=rel, match_ok=(rel is None or rel >= SUBTITLE_MATCH_MIN),
                               reused=False)
                    if bright_best is None or (lv or 0) > (bright_best.get("brightness") or 0):
                        if bright_best is not None:
                            try:
                                os.remove(bright_best.get("path"))
                            except Exception:
                                pass
                        bright_best = rec
                    else:
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
                    if (bright_best is not None
                            and (bright_best.get("brightness") or 0) >= 200.0) or trial >= 4:
                        break
                if trial >= 4 or (bright_best is not None
                                  and (bright_best.get("brightness") or 0) >= 200.0):
                    break
            if trial >= 4 or (bright_best is not None
                              and (bright_best.get("brightness") or 0) >= 200.0):
                break
        if bright_best is not None:
            _mark_used(bright_best)
        return bright_best

    passes = (True, False) if strict else (False,)
    best_used = None
    for strict_pass in passes:
        fallback = None
        tries = 0
        for q in queries:
            for page in range(1, pages + 1):
                key = (str(q), page, per_page)
                if key not in cache:
                    cache[key] = _search_page(searcher, q, s, per_page, page)
                for cand in cache[key]:
                    if not isinstance(cand, dict):
                        continue
                    is_used, u, cid = _used_flag(cand)
                    if not u:
                        continue
                    if _is_offtopic(cand, q):
                        continue
                    rel = _subtitle_relevance(match_q, cand)
                    matched = (rel is None) or (rel >= SUBTITLE_MATCH_MIN)
                    if strict_pass and not matched:
                        continue
                    if is_used:
                        if allow_reuse and (not strict_pass or matched):
                            rec0 = used_records.get(u)
                            if rec0 and str(rec0.get("path") or "") and os.path.isfile(str(rec0.get("path"))):
                                score = float(rel if rel is not None else 0.5)
                                if best_used is None or score > best_used[0]:
                                    best_used = (score, rec0, rel, q)
                        continue
                    if tries >= 8 and fallback is not None:
                        _mark_used(fallback)
                        return fallback
                    dest = os.path.join(pdir, "cut_%s.jpg" % tag)
                    try:
                        dl(u, dest)
                    except Exception:
                        continue
                    tries += 1
                    lv = _pb.image_luma(dest)
                    # v2.3.32 — 건강영상은 밝게: 저조도 사진은 바로 버린다(기준 58)
                    if lv is not None and lv < HEALTH_BRIGHT_MIN:
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
                        continue
                    rec = dict(cand, path=dest, brightness=lv,
                               tone=_photo_tone_score(dest), query=q,
                               tags=_s(cand.get("tags") or "", 300),
                               relevance=rel, match_ok=matched, reused=False)
                    if lv is None or lv >= HEALTH_BRIGHT_GOOD:
                        _mark_used(rec)
                        return rec
                    if fallback is None or (rec.get("tone") or lv or 0) > (fallback.get("tone") or fallback.get("brightness") or 0):
                        if fallback is not None and \
                                os.path.abspath(fallback.get("path")) != os.path.abspath(dest):
                            try:
                                os.remove(fallback.get("path"))
                            except Exception:
                                pass
                        fallback = rec
                    else:
                        if fallback is None or os.path.abspath(fallback.get("path")) != os.path.abspath(dest):
                            try:
                                os.remove(dest)
                            except Exception:
                                pass
        if fallback is not None:
            _mark_used(fallback)
            return fallback
    if allow_reuse and best_used is not None:
        rec0, rel, q = best_used[1], best_used[2], best_used[3]
        return dict(rec0, query=q, relevance=rel,
                    match_ok=(rel is None or rel >= SUBTITLE_MATCH_MIN), reused=True)
    return None


def _photo_tone_score(path):
    """밝기 + 따뜻한 톤(R-B) 점수 — 밝은 자연광·화이트·따뜻한 사진을 더 높게."""
    try:
        from PIL import Image, ImageStat
        with Image.open(path) as im:
            rgb = im.convert("RGB").resize((32, 18))
            mean = ImageStat.Stat(rgb).mean
        luma = 0.299 * mean[0] + 0.587 * mean[1] + 0.114 * mean[2]
        warmth = max(-25.0, min(35.0, mean[0] - mean[2]))
        return round(luma + warmth * 0.30, 1)
    except Exception:
        return 0.0


def _attach_photo(sl, rec, query="", segment_idx=None):
    sl["photo"] = rec["path"]
    sl["photo_url"] = str(rec.get("url") or "")
    sl["photo_title"] = _s(rec.get("title") or "", 80)
    sl["photo_creator"] = _s(rec.get("creator") or "", 40)
    sl["photo_license"] = _s(rec.get("license") or "", 30)
    sl["photo_source"] = _s(rec.get("source") or "", 20)
    sl["photo_page"] = str(rec.get("page") or "")
    # v2.3.35 — 자막 구간 ↔ 자산 1:1 바인딩 정보
    sl["photo_id"] = str(rec.get("id") or "")
    sl["photo_tags"] = _s(rec.get("tags") or "", 300)
    sl["photo_query"] = str(query or rec.get("query") or "")
    sl["asset_id"] = str(rec.get("id") or rec.get("url") or "")
    sl["asset_query"] = str(query or rec.get("query") or "")
    sl["asset_tags"] = _s(rec.get("tags") or "", 300)
    if segment_idx is not None:
        sl["segment_idx"] = int(segment_idx)


def expand_cuts(board, scenes, narration_scenes, scene_plan, scene_images, folder, gap=0.8,
                settings=None, log=print, progress=None, watermark=DEFAULT_CHANNEL_NAME,
                searcher=None, max_seg=None, min_seg=None, videos=True,
                video_searcher=None, video_downloader=None):
    """v2.3.30 — 건강창고: 긴 장면을 대본 문장 경계로 3~5초 컷으로 나누고
    컷마다 다른 실사 사진/스틱맨·도표 변형을 배정한다.

    v2.3.31 — Pixabay 실사 사진 + 실사 동영상 클립 혼합: 장면마다 두 번째 실사 컷 하나를
    실사 동영상 클립으로 바꾼다(동영상은 16:9 크롭 · 글자는 투명 오버레이로 위에 얹는다).

    반환: (cut_images, cut_plan, info) — scene_images/scene_plan 과 같은 모양의 새 목록.
    """
    from . import multicut
    from . import pixabay as _pb
    max_seg = float(max_seg or multicut.MAX_SEG)
    min_seg = float(min_seg or multicut.MIN_SEG)
    board = board if isinstance(board, dict) else {}
    slides = list(board.get("slides") or [])
    scenes = list(scenes or [])
    scene_plan = list(scene_plan or [])
    scene_images = list(scene_images or [])
    nar_all = list(narration_scenes or [])
    preset = normalize_preset(board.get("preset") or "")
    s = settings or {}
    pdir = ensure_dir(os.path.join(folder, "photos"))
    img_dir = ensure_dir(os.path.join(folder, "images"))
    stock_video_on = bool(videos and isinstance(settings, dict) and _pb.key_from(settings))
    vid_dir = ensure_dir(os.path.join(folder, "videos")) if stock_video_on else ""
    used_videos = set()
    used_video_ids = set()
    n_video = 0
    if searcher is None:
        searcher = lambda q, st, limit=12, page=1: search_photos(q, st, limit=limit, log=log, page=page)
    orig_photos = {}
    for i, sl in enumerate(slides):
        orig_photos[i] = sl.get("photo") if isinstance(sl, dict) else None
    used_urls = set(str(sl.get("photo_url") or "") for sl in slides
                    if isinstance(sl, dict) and sl.get("photo_url"))
    cache = {}
    # 1) 장면별 컷 설계 (문장 경계 분할 + 컷 종류/검색어)
    plan_specs = []
    for i, scp in enumerate(scene_plan):
        nar = nar_all[i] if i < len(nar_all) else {}
        pic = float(scp.get("duration") or 0.0)
        d = max(0.5, pic - gap - multicut.XFADE) if pic > 0 else float(nar.get("duration") or 4.0)
        segs = multicut.scene_cuts(nar, d, gap=gap, max_seg=max_seg, min_seg=min_seg)
        sl = slides[i] if i < len(slides) and isinstance(slides[i], dict) else None
        if sl is None:
            raw = (scenes[i] if i < len(scenes) else {}).get("slide")
            sl = normalize_slide(raw, i, "", preset) if raw else None
            sl = sl or dict(_fill_slides(preset, 1, i)[0])
            sl["theme"] = _theme_for(i, "dark")
        k = len(segs)
        enum_items = multicut.split_enumeration(nar.get("text") or "")
        enum_labels = [it["label"] for it in enum_items] if len(enum_items) >= 2 else []
        specs = []
        for j, seg in enumerate(segs):
            text = seg.get("text") or ""
            elabel = multicut.enum_label(text) if enum_labels else ""
            if elabel and elabel in enum_labels:
                # v2.3.33 — 첫째·둘째·셋째 항목마다 별도 장면(컷) + 항목 전용 사진
                qe = queries_for_cut(text, [], preset, strict_action=True)
                sp_slide = {"type": "photo", "big": elabel,
                            "title": _sentence_title(text, ""), "sub": "",
                            "query": qe[0] if qe else "", "_queries": qe,
                            "_enum": elabel, "_variant": j,
                            "theme": sl.get("theme") or "dark"}
                specs.append({"slide": sp_slide, "kind": "photo", "seg": seg, "text": text,
                              "enum": elabel})
                continue
            if sl.get("type") in PHOTO_TYPES:
                specs.append({"slide": variant_slide(sl, j, k, text, preset),
                              "kind": "photo", "seg": seg, "text": text})
            elif j == 0:
                specs.append({"slide": dict(sl), "kind": "diagram", "seg": seg, "text": text})
            elif j % 2 == 1:
                specs.append({"slide": _sentence_photo_slide(sl, text, preset),
                              "kind": "photo", "seg": seg, "text": text})
            else:
                specs.append({"slide": variant_slide(sl, j, k, text, preset),
                              "kind": "diagram", "seg": seg, "text": text})
        plan_specs.append(specs)
    # v2.3.35 — 전역 자막 구간 번호 + 장편 동적 검색 풀 크기
    seg_counter = 0
    for specs in plan_specs:
        for spec in specs:
            spec["_seg_idx"] = seg_counter
            seg_counter += 1
    total_cuts = seg_counter
    long_form = total_cuts >= LONGFORM_MIN_CUTS
    if long_form:
        per_page = max(SEARCH_PER_PAGE_MIN, min(SEARCH_PER_PAGE_MAX,
                                              int(math.ceil(total_cuts * 0.45))))
        max_pages = MAX_SEARCH_PAGES_LONG
    else:
        per_page = max(12, min(SEARCH_PER_PAGE_MIN, total_cuts + 4))
        max_pages = MAX_SEARCH_PAGES_SHORT
    # 2) 사진 없는 실사 컷에 합법 무료 실사 사진 배정 (중복 금지 · 자막 1:1 바인딩)
    first_cut_done = False
    used_ids = set(str(sl.get("photo_id") or "") for sl in slides
                   if isinstance(sl, dict) and sl.get("photo_id"))
    used_records = {}
    for sl in slides:
        if isinstance(sl, dict) and sl.get("photo_url") and sl.get("photo"):
            used_records[str(sl.get("photo_url"))] = {
                "path": sl.get("photo"), "url": sl.get("photo_url"),
                "id": sl.get("photo_id"), "tags": sl.get("photo_tags"),
                "title": sl.get("photo_title"), "creator": sl.get("photo_creator"),
                "license": sl.get("photo_license"), "source": sl.get("photo_source"),
                "page": sl.get("photo_page"), "query": sl.get("photo_query")}
    reuse_max = max(0, int(total_cuts * ASSET_REUSE_MAX_RATIO))
    reuse_used = 0
    log_lines = []
    for i, specs in enumerate(plan_specs):
        for j, spec in enumerate(specs):
            if spec["kind"] != "photo":
                first_cut_done = first_cut_done or (i == 0 and j == 0)
                continue
            slv = spec["slide"]
            if slv.get("photo") and os.path.isfile(str(slv.get("photo"))):
                q0 = str(slv.get("asset_query") or slv.get("photo_query") or slv.get("query") or "")
                rel0 = slv.get("asset_relevance")
                if rel0 is None:
                    rel0 = _subtitle_relevance(q0, {"tags": slv.get("photo_tags") or "",
                                                    "title": slv.get("photo_title") or ""})
                slv["segment_idx"] = spec["_seg_idx"]
                slv["asset_id"] = str(slv.get("asset_id") or slv.get("photo_id")
                                       or slv.get("photo_url") or "")
                slv["asset_query"] = q0
                slv["asset_tags"] = str(slv.get("photo_tags") or slv.get("asset_tags") or "")
                slv["asset_relevance"] = rel0
                slv["match_ok"] = (rel0 is None or rel0 >= SUBTITLE_MATCH_MIN)
                slv["_match_query"] = q0
                if i == 0 and j == 0:
                    slv["_first"] = True
                first_cut_done = first_cut_done or (i == 0 and j == 0)
                continue
            if spec.get("enum") and list(slv.get("_queries") or []):
                qs = list(slv.get("_queries") or [])
            else:
                qs = queries_for_cut(spec["text"],
                                     list(slv.get("_queries") or []) + [slv.get("query") or ""], preset)
            match_q = qs[0] if qs else ""
            is_first = (not first_cut_done) and i == 0 and j == 0
            rec = _find_cut_photo(qs, cache, used_urls, pdir, "%03d_%02d" % (i + 1, j + 1), s, searcher,
                                  best_bright=is_first, used_ids=used_ids, match_query=match_q,
                                  per_page=per_page, max_pages=max_pages,
                                  used_records=used_records,
                                  allow_reuse=(reuse_used < reuse_max))
            if rec:
                _attach_photo(slv, rec, query=str(rec.get("query") or match_q),
                              segment_idx=spec["_seg_idx"])
                slv["asset_id"] = str(rec.get("id") or rec.get("url") or "")
                slv["asset_query"] = str(rec.get("query") or match_q)
                slv["asset_tags"] = _s(rec.get("tags") or "", 300)
                slv["asset_relevance"] = rec.get("relevance")
                slv["match_ok"] = bool(rec.get("match_ok"))
                slv["_match_query"] = match_q
                slv["_reused"] = bool(rec.get("reused"))
                if rec.get("reused"):
                    reuse_used += 1
                if rec.get("id") is not None and str(rec.get("id")) != "":
                    used_ids.add(str(rec.get("id")))
                used_urls.add(str(rec.get("url") or ""))
                used_records[str(rec.get("url") or "")] = dict(rec)
                if is_first:
                    slv["_first"] = True
                if j == 0 and i < len(slides) and isinstance(slides[i], dict):
                    _attach_photo(slides[i], rec, query=str(rec.get("query") or match_q),
                                  segment_idx=spec["_seg_idx"])
            else:
                # 사진을 못 구하면 도표 변형으로 (제작은 절대 멈추지 않는다)
                base = slides[i] if i < len(slides) and isinstance(slides[i], dict) else {}
                if base.get("type") in PHOTO_TYPES:
                    spec["kind"] = "diagram"
                else:
                    spec["slide"] = variant_slide(base or slv, max(2, j), len(specs), spec["text"], preset)
                    spec["kind"] = "diagram"
            first_cut_done = first_cut_done or (i == 0 and j == 0)
    # 3) 렌더링 + scene_plan 항목 만들기
    cut_images, cut_plan, credits = [], [], []
    n_photo = n_diagram = 0
    cut_no = 0
    photo_seq = -1
    for i, specs in enumerate(plan_specs):
        segs = [sp["seg"] for sp in specs]
        items = multicut.items_for_scene(scene_plan[i], segs)
        base_img = scene_images[i].get("path") if i < len(scene_images) and isinstance(scene_images[i], dict) else ""
        for j, spec in enumerate(specs):
            cut_no += 1
            slv = spec["slide"]
            seg_idx = int(spec.get("_seg_idx", cut_no - 1))
            reuse = (j == 0 and base_img and os.path.isfile(base_img)
                     and slv.get("photo") == orig_photos.get(i))
            if i == 0 and j == 0 and not reuse:
                slv["_first"] = True
            out_path = base_img if reuse else os.path.join(img_dir, "cut_%03d_%02d.png" % (i + 1, j + 1))
            if not reuse:
                try:
                    render_still(slv, cut_no, total_cuts, out_path, fallback=bool(board.get("fallback")),
                                 watermark=watermark)
                except Exception as ex:
                    log("건강 도표 컷 %d를 그리지 못해 기본 카드로 대체합니다: %s" % (cut_no, str(ex)[:100]))
                    try:
                        safe = {"type": "big_number", "number": _sentence_big(spec["text"], "·") or "·",
                                "label": _s(slide_heading(slv, i), 28), "sub": "", "theme": "dark"}
                        render_still(safe, cut_no, total_cuts, out_path, fallback=True, watermark=watermark)
                    except Exception:
                        continue
            is_photo = bool(spec["kind"] == "photo" and slv.get("photo") and os.path.isfile(str(slv.get("photo"))))
            if is_photo:
                photo_seq += 1
            credit = photo_credit_line(slv) if is_photo else ""
            # v2.3.35 — 장편 실사 컷에 자막-맞춤 Pixabay 영상 클립을 섞는다(실패하면 그대로 고유 사진)
            video_rec = None
            ov_path = ""
            video_query = video_tags = video_asset_id = ""
            video_rel = None
            video_match_ok = False
            video_slot = bool(stock_video_on and is_photo and not reuse and photo_seq > 0
                              and (photo_seq % VIDEO_EVERY == 1))
            vq = []
            if video_slot:
                try:
                    vq = video_queries_for_cut(spec["text"],
                                               list(slv.get("_queries") or []) + [slv.get("query") or ""],
                                               preset)
                    before_urls = set(used_videos)
                    before_ids = set(used_video_ids)
                    cand_v = _pb.pick_video(vq[:4], settings, vid_dir, "%03d_%02d" % (i + 1, j + 1),
                                            log=log, used=used_videos, used_ids=used_video_ids,
                                            searcher=video_searcher, downloader=video_downloader,
                                            min_luma=HEALTH_BRIGHT_MIN,
                                            good_luma=HEALTH_BRIGHT_GOOD)
                    if cand_v:
                        v_url = str(cand_v.get("url") or "")
                        v_id = str(cand_v.get("id") or cand_v.get("url") or "")
                        # 시험용 video_searcher 가 used 를 무시하고 같은 클립을 돌려줘도 재사용 금지
                        if (v_url and v_url in before_urls) or (v_id and v_id in before_ids):
                            cand_v = None
                    video_rec = cand_v
                except Exception as ex:
                    video_rec = None
                    log("건강창고 실사 동영상 검색을 건너뜁니다: %s" % str(ex)[:100])
                if video_rec:
                    # v2.3.35 — 클립도 자막 주제와 맞아야 쓴다. 엉뚱한 클립이면 조용히 고유 사진으로 폴백
                    video_asset_id = str(video_rec.get("id") or video_rec.get("url") or "")
                    video_query = str(video_rec.get("query") or (vq[0] if vq else ""))
                    video_tags = str(video_rec.get("tags") or "")
                    mq = str(slv.get("_match_query") or "")
                    video_rel = (_subtitle_relevance(mq, {"tags": video_tags})
                                 if video_tags.strip() else None)
                    video_match_ok = (video_rel is None or video_rel >= SUBTITLE_MATCH_MIN)
                    if not video_match_ok:
                        video_rec = None
                if video_rec:
                    ov_path = os.path.join(img_dir, "ov_%03d_%02d.png" % (i + 1, j + 1))
                    try:
                        render_overlay_still(slv, cut_no, total_cuts, ov_path,
                                             fallback=bool(board.get("fallback")), watermark=watermark)
                    except Exception as ex:
                        log("실사 동영상 위 글자를 만들지 못해 사진 컷으로 남깁니다: %s" % str(ex)[:80])
                        video_rec = None
                        ov_path = ""
                if video_rec:
                    used_videos.add(str(video_rec.get("url") or ""))
                    if video_rec.get("id") is not None and str(video_rec.get("id")) != "":
                        used_video_ids.add(str(video_rec.get("id")))
            photo_asset_id = str(slv.get("asset_id") or "") if is_photo else ""
            rec = {"path": out_path, "source": "health",
                   "credit": credit or "건강 도표 직접 렌더링 (Pillow · 0원)",
                   "license": str(slv.get("photo_license") or "자체 제작"),
                   "title": slide_heading(slv, i), "page": str(slv.get("photo_page") or ""),
                   "scene": i, "part": j, "seg": spec["seg"]["seg"], "kind": "photo" if is_photo else "diagram",
                   "text": spec["text"], "photo": is_photo,
                   "cut_no": cut_no, "segment_idx": seg_idx}
            if is_photo:
                rec.update({"asset_id": photo_asset_id, "asset_kind": "photo",
                            "asset_url": str(slv.get("photo_url") or ""),
                            "query": str(slv.get("asset_query") or ""),
                            "tags": str(slv.get("asset_tags") or ""),
                            "relevance": slv.get("asset_relevance"),
                            "match_ok": bool(slv.get("match_ok")),
                            "reused": bool(slv.get("_reused")),
                            "photo_asset_id": photo_asset_id,
                            "photo_query": str(slv.get("asset_query") or ""),
                            "photo_tags": str(slv.get("asset_tags") or ""),
                            "photo_relevance": slv.get("asset_relevance")})
            else:
                rec.update({"asset_id": "", "asset_kind": "", "asset_url": "",
                            "query": "", "tags": "", "relevance": None,
                            "match_ok": False, "reused": False})
            if video_rec:
                n_video += 1
                rec["video"] = video_rec["path"]
                rec["video_url"] = str(video_rec.get("url") or "")
                rec["video_credit"] = str(video_rec.get("credit") or "")
                rec.update({"asset_id": video_asset_id, "asset_kind": "video",
                            "asset_url": str(video_rec.get("url") or ""),
                            "query": video_query, "tags": video_tags,
                            "relevance": video_rel, "match_ok": video_match_ok, "reused": False,
                            "video_asset_id": video_asset_id,
                            "video_query": video_query,
                            "video_tags": video_tags,
                            "video_relevance": video_rel})
                vcredit = "동영상: " + str(video_rec.get("credit") or "")
                if vcredit.strip() != "동영상:" and vcredit not in credits:
                    credits.append(vcredit)
            cut_images.append(rec)
            if is_photo:
                n_photo += 1
                if credit and credit not in credits:
                    credits.append(credit)
            else:
                n_diagram += 1
            item = dict(items[j]) if j < len(items) else {}
            if not item:
                continue
            item["image"] = out_path
            item["camera"] = ""
            item.pop("video", None)
            if video_rec:
                item["video"] = video_rec["path"]
                dur_item = float(item.get("duration") or 0.0)
                if dur_item <= 0:
                    dur_item = float(spec["seg"]["seg"]) + float(multicut.XFADE)
                item["cues"] = list(item.get("cues") or []) + [
                    {"png": ov_path, "start": 0.0, "end": round(max(0.2, dur_item - 0.05), 3),
                     "x": 0, "y": 0}]
            cut_plan.append(item)
        if progress:
            progress((i + 1) * 100.0 / max(1, len(plan_specs)), "건강창고 다중 컷 %d/%d" % (i + 1, len(plan_specs)))
    rep = multicut.report(cut_plan)
    # v2.3.35 — 화면 반복 제거 가드: 고유 자산 / 전체 컷 · 자막-화면 일치율 로그
    asset_cuts = [c for c in cut_images if c.get("asset_id")]
    asset_ids = [str(c.get("asset_id")) for c in asset_cuts]
    unique_assets = len(set(asset_ids))
    reused_assets = max(0, len(asset_ids) - unique_assets)
    unique_ratio = round(unique_assets / float(max(1, len(cut_plan))), 3)
    asset_reuse_rate = round(reused_assets / float(max(1, len(asset_ids))), 3)
    matched_cuts = sum(1 for c in asset_cuts if c.get("match_ok"))
    subtitle_match_rate = round(matched_cuts / float(max(1, len(asset_cuts))), 3)
    asset_line = ("건강창고 자산 고유성: 고유 자산 %d / 전체 컷 %d (%.1f%%) · 재사용 %d컷 · "
                  "자막-화면 일치 %.1f%% (%d/%d)"
                  % (unique_assets, len(cut_plan), unique_ratio * 100.0, reused_assets,
                     subtitle_match_rate * 100.0, matched_cuts, len(asset_cuts)))
    try:
        log(asset_line)
    except Exception:
        pass
    if reused_assets > 0 and asset_reuse_rate > ASSET_REUSE_MAX_RATIO:
        try:
            log("⚠ [경고] 동일 자산 재사용이 허용치(%.0f%%)를 넘었습니다: %d컷 재사용 (고유 자산 %d/%d)"
                % (ASSET_REUSE_MAX_RATIO * 100.0, reused_assets, unique_assets, len(cut_plan)))
        except Exception:
            pass
    if asset_cuts and subtitle_match_rate < SUBTITLE_MATCH_WARN:
        try:
            log("⚠ [경고] 자막-화면 일치율이 %.0f%% 아래입니다: %.1f%% (%d/%d)"
                % (SUBTITLE_MATCH_WARN * 100.0, subtitle_match_rate * 100.0,
                   matched_cuts, len(asset_cuts)))
        except Exception:
            pass
    info = {"scenes": len(scene_plan), "cuts": rep["cuts"], "maxSeg": rep["maxSeg"],
            "avgSeg": rep["avgSeg"], "maxShot": rep["maxShot"], "dupes": rep["dupes"],
            "photos": n_photo, "diagrams": n_diagram, "videos": n_video, "credits": credits,
            "totalCuts": len(cut_plan), "uniqueAssets": unique_assets,
            "uniqueRatio": unique_ratio, "reusedAssets": reused_assets,
            "assetReuseRate": asset_reuse_rate, "assetCuts": len(asset_cuts),
            "matchedCuts": matched_cuts, "subtitleMatchRate": subtitle_match_rate,
            "longForm": bool(long_form), "perPage": int(per_page), "maxPages": int(max_pages),
            "assetLine": asset_line}
    board["cuts"] = {"count": len(cut_plan), "maxSeg": rep["maxSeg"], "avgSeg": rep["avgSeg"],
                     "photos": n_photo, "diagrams": n_diagram, "videos": n_video,
                     "uniqueAssets": unique_assets, "totalCuts": len(cut_plan),
                     "reusedAssets": reused_assets, "subtitleMatchRate": subtitle_match_rate}
    try:
        from .util import write_json
        write_json(os.path.join(folder, "도표.json"), board)
    except Exception:
        pass
    return cut_images, cut_plan, info


def cut_summary(info):
    info = info or {}
    base = ("%d장면 → %d컷 (평균 %.1f초 · 최대 %.1f초 · 실사 %d컷 · 도표 %d컷 · 연속 중복 %d건)"
            % (int(info.get("scenes") or 0), int(info.get("cuts") or 0),
               float(info.get("avgSeg") or 0.0), float(info.get("maxSeg") or 0.0),
               int(info.get("photos") or 0), int(info.get("diagrams") or 0),
               int(info.get("dupes") or 0)))
    if int(info.get("videos") or 0) > 0:
        base += " · 실사 동영상 %d컷" % int(info.get("videos") or 0)
    if info.get("totalCuts") is not None:
        base += (" · 고유 자산 %d/%d · 자막 일치 %.0f%%"
                 % (int(info.get("uniqueAssets") or 0), int(info.get("totalCuts") or 0),
                    float(info.get("subtitleMatchRate") or 0.0) * 100.0))
    return base


# ------------------------------------------------------------------ 하단 큰 자막 오버레이
def render_subtitle_png(text, path, parent_w=W, parent_h=H, size=56, max_w=1600):
    """하단 선명한 큰 자막 — 굵은 흰 글씨 + 검정 외곽선 + 반투명 검정 박스(2줄). → (경로, {x,y,w,h})."""
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    probe = _probe()
    fp = None
    for sz in (size, 52, 48, 44, 40, 36):
        f = _font(sz, True)
        if f is None:
            break
        lines = _wrap(probe, raw, f, max_w, max_lines=2)
        if len(lines) <= 2 and all(probe.textlength(ln, font=f) <= max_w for ln in lines):
            fp, size = f, sz
            break
    if fp is None:
        fp = _font(size, True)
        lines = _wrap(probe, raw, fp, max_w, max_lines=2) if fp else [raw]
    if fp is None or not raw:
        Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(path, "PNG")
        return path, {"x": 0, "y": parent_h - 8, "w": 8, "h": 8}
    asc, desc = fp.getmetrics()
    line_h = asc + desc + 2
    pad_x, pad_y = 44, 18
    tw = int(max(probe.textlength(ln, font=fp) for ln in lines)) if lines else 0
    bw, bh = tw + pad_x * 2, line_h * len(lines) + pad_y * 2
    # v2.3.32 — 화사하고 깔끔한 자막: 크림 화이트 둥근 박스 + 따뜻한 골드 테두리 + 짙은 글씨
    pad = 8
    im = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 부드러운 그림자
    d.rounded_rectangle([pad + 2, pad + 4, pad + bw - 1 + 2, pad + bh - 1 + 4], radius=20,
                        fill=(40, 30, 10, 46))
    d.rounded_rectangle([pad, pad, pad + bw - 1, pad + bh - 1], radius=20,
                        fill=(255, 252, 244, 240), outline=(255, 190, 70, 255), width=4)
    # 왼쪽 따뜻한 골드 포인트 바
    d.rounded_rectangle([pad + 12, pad + 14, pad + 22, pad + bh - 15], radius=5,
                        fill=(255, 176, 32, 255))
    y = pad + pad_y - 2
    for ln in lines:
        tw_line = d.textlength(ln, font=fp)
        x = pad + (bw - tw_line) / 2.0
        d.text((x, y), ln, font=fp, fill=(22, 28, 38, 255))
        y += line_h
    im.save(path, "PNG")
    ox = max(0, (parent_w - bw) // 2 - pad)
    oy = max(0, parent_h - SUB_MARGIN_B - bh - pad)
    return path, {"x": ox, "y": oy, "w": bw, "h": bh}


def render_scene_overlays(scenes, narration_scenes, scene_plan, out_dir, subs_on=True,
                          tail=0.8, log=print, w=W, h=H):
    """장면별 하단 큰 자막 PNG → {장면 번호: [cue {png,start,end,x,y}]} (장면 로컬 시간 · 0원)."""
    ensure_dir(out_dir)
    per_scene = []
    if subs_on:
        try:
            per_scene = sub_mod_build_cues(narration_scenes, gap=0.0, limit=SUB_LIMIT,
                                           tail=float(tail or 0.0)).get("scenes") or []
        except Exception as ex:
            log("건강 도표 자막 시간표를 만들지 못했습니다: %s" % str(ex)[:100])
            per_scene = []
    out = {}
    total = 0
    for i, scp in enumerate(scene_plan or []):
        dur = max(0.8, float((scp or {}).get("duration") or 0.0))
        rows = []
        if subs_on and i < len(per_scene):
            for j, c in enumerate(per_scene[i] or []):
                st = max(0.0, float(c.get("start") or 0.0))
                en = min(dur - 0.05, float(c.get("end") or (st + 1.0)))
                if en - st < 0.2:
                    continue
                p = os.path.join(out_dir, "sub_%03d_%02d.png" % (i + 1, j + 1))
                _p, pos = render_subtitle_png(c.get("text") or "", p, parent_w=w, parent_h=h)
                rows.append({"png": p, "start": round(st, 3), "end": round(en, 3),
                             "x": pos["x"], "y": pos["y"]})
                total += 1
        out[i] = rows
    log("건강 도표 오버레이: 하단 큰 자막 %d줄 (0원 Pillow 합성)" % total)
    return out


def sub_mod_build_cues(narration_scenes, **kw):
    from . import subtitle as sub_mod
    return sub_mod.build_cues(narration_scenes, **kw)


def chapter_markers(scene_plan, scenes):
    """설명란 타임스탬프 — 장면(도표) 제목이 바뀌는 지점."""
    scenes = list(scenes or [])
    out = []
    acc = 0.0
    last = None
    for i, sc in enumerate(scene_plan or []):
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        name = _s(meta.get("heading") or slide_heading(meta.get("slide"), i) or ("장면 %d" % (i + 1)), 24)
        if last is None or name != last:
            out.append({"t": int(round(acc)), "label": name, "scene": i, "sub": ""})
            last = name
        acc += max(0.0, float((sc or {}).get("duration") or 0.0) - XFADE)
    if not out and scenes:
        out.append({"t": 0, "label": _s(scenes[0].get("heading") or "건강 도표", 24),
                    "scene": 0, "sub": ""})
    return out


# ------------------------------------------------------------------ 안내문 · 메타
HEALTH_DISCLAIMER = ("※ '알고보면 TV'의 영상은 건강·운동 정보를 소개하는 참고 자료이며, 의학적 진단이나 치료를 대신하지 않습니다. "
                     "통증이 있거나 질환이 있다면 운동 전에 의사·전문가와 상담하세요.")
HEALTH_AI_NOTICE = ("[안내] '알고보면 TV'의 도표·스틱맨 그림은 프로그램이 코드로 직접 그렸고(0원), 목소리는 AI로 만들었습니다. "
                    "화면의 수치는 공개 자료·권장 기준을 바탕으로 재구성했으며, 일부는 예시 수치로 표시했습니다.")


def notices():
    return [HEALTH_DISCLAIMER, HEALTH_AI_NOTICE]


def ai_notice():
    return HEALTH_AI_NOTICE


def alt_title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목. '숫자 + 질문'형"
            "(예: '스쿼트 10주, 왜 3배 차이 날까?'), 'A vs B'형, '한 번에 끝내는 ~ 루틴'형 중 하나로 만든다. "
            "각 32자 이내, 낚시·자극 표현·질병 완치 표현 금지.")


def thumbnail_hint():
    return ("thumbnail_lines는 핵심 자세·숫자·루틴을 담은 굵은 카피 1~2줄(각 10자 이내). "
            "예: '10초 × 6세트', '무릎? 엉덩이?'. thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄. "
            "질병 치료·완치 표현은 쓰지 않는다. 썸네일 왼쪽 위 태그에는 채널 이름 '알고보면 TV'를 쓴다.")


def meta_prompt_extra():
    return ("- 채널 이름은 '알고보면 TV'(@algobomyeon_tv)다. 설명란 첫 줄에 알고보면 TV 채널임이 드러나게 쓴다.\n"
            "- 이 영상은 스틱맨 자세 도해와 비교 도표로 설명하는 건강·운동 영상이다. 제목·설명·태그에 "
            "'스쿼트', '플랭크', '루틴', '자세', '홈트', '30일 루틴', '건강운동' 같은 검색어를 자연스럽게 넣는다.\n"
            "- 설명란에 '이 영상은 참고용 건강 정보이며 의학적 진단·치료를 대신하지 않는다'는 안내를 한 줄 밝힌다.\n"
            "- 질병의 치료·완치·예방 효능을 단정하는 표현과 자극적 단어(충격·경악·소름)는 쓰지 않는다.")


def first_comment(title="", url="", preset=""):
    return ("오늘 영상의 루틴, 몇 세트까지 해 보셨나요? "
            "어려운 동작이나 궁금한 점은 댓글로 남겨 주시면 다음 편에서 이어서 다뤄 보겠습니다. "
            "끝까지 봐 주셔서 고맙습니다.")


def hashtags(preset=""):
    return ["#건강", "#운동", "#홈트", "#자세교정", "#루틴", "#알고보면TV"]


def playlist(preset=""):
    return "건강·운동 도표"


def brand_palette():
    return {"themes": list(THEME_KEYS), "dark": dict(THEMES["dark"]), "ivory": dict(THEMES["ivory"]),
            "accent": THEMES["dark"]["accent"]}


# ------------------------------------------------------------------ 대표 샘플 · 콘택트시트
def sample_slides(keyword="스쿼트 10주, 왜 엉덩이가 3배 차이 날까?", preset="squat"):
    """샘플 6컷 — 실사(hook) · 스틱맨 자세 비교 · 비교 막대 · 실사(큰 숫자) · 체크리스트 · 타임라인."""
    tpl = _templates(normalize_preset(preset))
    by = {}
    for s in tpl:
        by.setdefault(s["type"], s)
    picks = [by.get("hook"), by.get("stick_compare"), by.get("bar"),
             by.get("big_number"), by.get("checklist"), by.get("timeline")]
    out = []
    for i, sl in enumerate(picks):
        if not sl:
            continue
        s = dict(sl)
        s["theme"] = _theme_for(i, "dark")
        out.append(s)
    return out


def make_contact_sheet(images, out_path, cols=2, cell=(1280, 720), pad=24, bg=(8, 12, 20)):
    """여러 PNG → 표지 붙은 콘택트시트 PNG. images: [(path, caption), ...]"""
    from PIL import Image, ImageDraw
    cols = max(1, int(cols))
    rows = int(math.ceil(len(images) / float(cols)))
    cw, ch = int(cell[0]), int(cell[1])
    cap_h = 52
    w = cols * cw + (cols + 1) * pad
    h = rows * (ch + cap_h) + (rows + 1) * pad
    sheet = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(sheet)
    f = _font(30, True)
    for i, (path, caption) in enumerate(images):
        r, c = divmod(i, cols)
        x = pad + c * (cw + pad)
        y = pad + r * (ch + cap_h + pad)
        try:
            im = Image.open(path).convert("RGB").resize((cw, ch), Image.LANCZOS)
            sheet.paste(im, (x, y))
        except Exception:
            pass
        d.rectangle([x, y, x + cw - 1, y + ch - 1], outline=(60, 80, 110), width=2)
        if caption and f is not None:
            _draw(d, (x + 10, y + ch + 8), caption, f, (236, 242, 252), bold=True)
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    sheet.save(out_path, "PNG")
    return out_path


def board_summary(board):
    """로그·시험용 한 줄 요약."""
    slides = (board or {}).get("slides") or []
    kinds = {}
    for s in slides:
        k = (s or {}).get("type") or "?"
        kinds[k] = kinds.get(k, 0) + 1
    return "도표 %d장 (%s)%s" % (len(slides), " · ".join("%s %d" % (k, v) for k, v in kinds.items()),
                               " · 예시 수치" if (board or {}).get("fallback") else "")
