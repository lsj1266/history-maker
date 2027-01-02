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

from .util import ensure_dir, whole_word_at, shorten_words
from . import pace as pace_mod
from . import curiosity as curiosity_mod   # v2.3.50 — 🏙️ 일상·도시 원리 전용 프리셋
from . import motion_gfx as motion_gfx_mod  # v2.3.66 — 🎞 0원 모션그래픽(머니체크 막대·콜아웃 등장)
from . import narration_motion as narration_motion_mod  # v2.3.72 — 대사 동기화 모션 오버레이·0원 도면 그래픽


def is_midroll_minutes(minutes):
    """v2.3.39 — 8~9분(중간광고) 본편 프로필인가 (health.script_rules·plan_prompt 공용)."""
    return pace_mod.is_midroll_minutes(minutes)


MODE = "health"
DEFAULT_PRESET = "squat"
# v2.3.29 — 건강 모드 채널 이름은 역사창고와 분리(우상단 워터마크·기본 채널명)
# v2.3.32 — 성재님 확정: 채널 이름 '건강창고' → '알고보면 TV' (@algobomyeon_tv)
#   기존 저장값 '건강창고'·'알고보면'(이전 개명)은 호환 유지 — 새 기본값으로 올린다.
DEFAULT_CHANNEL_NAME = "알고보면 TV"
CHANNEL_HANDLE = "@algobomyeon_tv"
LEGACY_CHANNEL_NAMES = ("건강창고", "알고보면")

# ------------------------------------------------------------------ v2.3.45 운동 주제 vs 비운동 주제
# 성재님 5편(「오메가3 vs 크릴오일」) 검수: 영양제·식습관 같은 비운동 주제에도
# 스틱맨 '바른 자세' 도표와 '10초 6세트' 루틴이 무조건 박혔다.
# → 운동·스트레칭·자세 주제일 때만 스틱맨 자세 도해·세트 루틴을 허용한다.
NON_EXERCISE_TOPIC_WORDS = (
    "식습관", "식단", "영양제", "영양", "오메가3", "오메가 3", "크릴오일", "크릴", "비타민",
    "칼슘", "마그네슘", "철분", "아연", "유산균", "프로바이오틱스", "콜라겐", "글루코사민",
    "신장", "혈관", "혈압", "혈당", "콜레스테롤", "중성지방", "고지혈", "당뇨", "간수치",
    "저혈압", "고혈압", "빈혈", "어지럼", "기립성", "디스크", "관절염", "협착증", "오십견",
    "통풍", "전립선", "탈모", "치매", "뇌졸중", "심근경색", "부정맥", "갑상선", "수족냉증",
    "음식", "나트륨", "소금", "국물", "찌개", "가공육", "햄", "소시지", "탄산", "커피",
    "단백질", "수면", "숙면", "불면", "불면증", "호르몬", "갱년기", "장", "변비",
    "연금", "세금", "절세", "연말정산", "건보료", "건강보험료", "보험료", "지원금", "생활비",
    "통장", "퇴직금", "국민연금", "기초연금", "수당", "환급", "공과금", "전기요금", "가스요금",
    "통신비", "수도요금", "복지", "장기요양", "피부양자", "건강보험", "의료비", "실비",
)
EXERCISE_TOPIC_WORDS = (
    "운동", "스트레칭", "스트레치", "자세", "거북목", "라운드숄더", "걷기", "걷", "산책", "걸음",
    "만보", "스쿼트", "플랭크", "런지", "근력", "유산소", "홈트", "요가", "필라테스",
    "팔굽혀펴기", "윗몸", "턱걸이", "하체", "복부", "코어", "무릎", "어깨", "허리", "근육",
    "허벅지", "종아리", "체조", "달리기", "조깅", "줄넘기", "데드리프트", "벤치프레스",
    "보행", "뒤꿈치", "뒷꿈치", "까치발", "발목", "체력", "다이어트", "몸짱",
)
# 운동/자세 상투어 — 비운동 주제 문구·프롬프트에 절대 남기지 않는다.
EXERCISE_JARGON = ("10초 6세트", "10초×6세트", "10초 × 6세트", "10초 x 6세트", "10초씩 6세트",
                   "10초×6세트", "6세트", "건강 루틴", "바른 자세 비교", "가슴 편 바른 자세",
                   "바른 자세", "가슴 편", "거북목", "라운드숄더", "자세 비교", "자세교정")
AB_THUMB_KEYWORDS = "흡수율·가격·부작용 비교"
# v2.3.89 — A vs B 라도 영양제·건강기능식품 비교가 아니면 '흡수율·가격·부작용' 같은 영양제 문구를 쓰지 않는다.
#   월급명세서·4대보험 같은 생활 금융 A vs B 주제에 영양제 비교 문구가 강제로 붙어 자체 검수가 업로드를 막았다(2027-01-01).
AB_SUPPLEMENT_WORDS = (
    "영양제", "영양 보충", "보충제", "건강기능식품", "오메가", "크릴", "비타민", "유산균",
    "프로바이오틱스", "콜라겐", "글루코사민", "칼슘", "마그네슘", "철분", "아연", "루테인",
    "밀크씨슬", "홍삼", "코엔자임", "식이섬유", "supplement",
)
AB_GENERIC_COMPARE_WORDS = ("비교", "차이", "변화", "인상", "인하", "늘", "줄", "달라", "원", "%")


def is_supplement_topic(text=""):
    """v2.3.89 — 영양제·건강기능식품 비교 주제인가? (흡수율·가격·부작용 비교 문구를 써도 되는 주제)"""
    blob = str(text or "").lower()
    return any(str(w).lower() in blob for w in AB_SUPPLEMENT_WORDS)


def _ab_compare_keywords(text=""):
    """v2.3.89 — A vs B 썸네일·도표의 비교 키워드.

    영양제 비교일 때만 '흡수율·가격·부작용 비교'. 연금·보험료·세금 같은 주제는 연도·일반 문구로.
    """
    t = str(text or "")
    if is_supplement_topic(t):
        return AB_THUMB_KEYWORDS
    ys = sorted(set(re.findall(r"(20\d{2})", t)))
    if len(ys) >= 2:
        return _s("%s vs %s 비교" % (ys[0], ys[-1]), 16)
    return "항목별 차이 비교"


def _ab_compare_words(text=""):
    """v2.3.89 — 썸네일 카피가 '비교'를 담았는지 볼 때 쓰는 낱말 목록(주제에 맞게)."""
    if is_supplement_topic(text):
        return ("흡수", "가격", "부작용", "비교", "차이", "효과", "함량", "순도")
    return AB_GENERIC_COMPARE_WORDS


def _ab_pair(text):
    """'오메가3 vs 크릴오일' 같은 A vs B 주제 → (A, B). 아니면 ('', '').

    v2.3.89 — '월급명세서 A vs B' 처럼 A·B 가 자리표시자이거나 한쪽이 문장 조각이면 비교 쌍으로 보지 않는다.
    """
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    m = re.search(r"(.{1,24}?)\s*(?:vs\.?|versus)\s*(.{1,32})", t, re.I)
    if not m:
        return ("", "")
    a = re.split(r"[,·?—\-\[\]()]", m.group(1))[-1].strip()
    b = re.split(r"[,·?—\-\[\]()]", m.group(2))[0].strip()
    # 'A vs B' 자리표시자 — 실제 비교 대상이 적힌 것이 아니다
    if re.search(r"(?:^|\s)[AB]$", a) and re.match(r"^[AB](?:\s|:|,|$)", b):
        return ("", "")
    for side in (a, b):
        if not side or len(side) > 16 or len(side.split()) > 3:
            return ("", "")
        if re.fullmatch(r"[A-Za-z0-9]{1,2}", side):
            return ("", "")
    return (a[:20], b[:20])


def is_exercise_topic(topic="", title="", preset="", text=""):
    """v2.3.45 — 운동·스트레칭·자세 주제인가? 비운동(식습관·영양제·혈관·신장·질환·연금·절세)이면 False.

    · 비운동 낱말(식습관·영양제·오메가3·신장·혈관·연금…)이 있으면 False (최우선).
    · 운동 낱말(운동·스트레칭·자세·걷기·스쿼트·플랭크…)이 있으면 True.
    · 주제가 완전히 비어 있으면(프리셋만 지정) 운동 프리셋(squat·core·walk·posture)일 때만 True.
    · 그 밖의 모르는 주제는 안전하게 False (스틱맨 자세 도표를 넣지 않는다).
    """
    blob = " ".join(str(x or "").strip() for x in (topic, title, text) if str(x or "").strip())
    if curiosity_mod.is_curiosity_preset(preset):
        return False      # v2.3.50 — 일상·도시 원리 프리셋은 운동 도표·세트 루틴을 쓰지 않는다
    if any(w in blob for w in NON_EXERCISE_TOPIC_WORDS):
        return False
    if any(w in blob for w in EXERCISE_TOPIC_WORDS):
        return True
    if not blob:
        try:
            p = normalize_preset(preset, default="")
        except Exception:
            p = ""
        return p in PRESETS
    return False


def is_info_topic(topic="", title="", preset="", text=""):
    """비운동 건강 정보 주제(식습관·영양제·혈관·신장·질환 등)."""
    return not is_exercise_topic(topic, title, preset, text)


def channel_badge(name="", default=DEFAULT_CHANNEL_NAME):
    """채널 표시명 → 짧은 배지용 이름 ('알고보면 TV' → '알고보면', '머니체크 TV' → '머니체크')."""
    n = _s(name or default, 20) or default
    short = re.sub(r"\s*TV$", "", n, flags=re.I).strip()
    return short or n


def scrub_exercise_jargon(text):
    """비운동 주제 문구에서 운동·자세 상투어를 지운다."""
    t = str(text or "")
    for w in EXERCISE_JARGON:
        t = t.replace(w, "")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"^[\s·,|/\-]+|[\s·,|/\-]+$", "", t)
    return t.strip()


W, H = 1920, 1080
XFADE = 0.8
# v2.3.44 — 성재님 4편 실물 검수: 크로스페이드 중 두 장면의 배지(05/224·06/224)·글자가
#   반투명하게 겹치고, 실사 사진 위 가운데 큰 노란 글자가 자막과 3중으로 겹쳤다.
#   → 건강창고는 장면/컷 전환을 크로스페이드 없는 하드 컷(0초)으로 잇고,
#   → 실사 컷의 가운데 큰 글자(키워드 오버레이)는 기본 OFF 로 둔다.
XFADE_CUT = 0.0              # health 컷·장면 전환 크로스페이드 길이(0 = 하드 컷)
PHOTO_TEXT_DEFAULT = False    # 실사 배경 위 가운데 큰 글씨(노란 키워드) 기본 OFF
PHOTO_SHARPEN = (1.4, 60, 3)  # 사진 리사이즈 후 약한 선명화 (radius, percent, threshold)
MIN_PHOTO_W, MIN_PHOTO_H = 1280, 720   # 검색 후보 최소 해상도(1920×1080 캔버스)
MIN_DL_W, MIN_DL_H = 1000, 562         # 다운로드 파일 최소 해상도(저해상도 썸네일 거부)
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

# v2.3.90 — 머니체크 TV 실사 우선 배분: 실사 60% · 도표 30% · 단순 글자 카드 10%
#   컷을 길게(12초) 잡아 11분을 실사 30~50장으로 덮고, 나머지는 막대·체크리스트 도표로 채운다.
MONEY_MAX_SEG = 14.0            # 머니체크 컷 최대 길이(초)
MONEY_MIN_SEG = 7.0             # 머니체크 컷 최소 길이(초)
MONEY_TEXT_CARD_MAX_RATIO = 0.10   # 단순 글자 카드 하드 가드(10%)
MONEY_CHAPTER = "moneycheck"

# v2.3.39 — 자막↔화면 일치 강화 · 동작 문장 영상 클립 우선 · 8~9분 미드롤 본편
GENERIC_MATCH_TAGS = frozenset((
    # 'senior·elderly·man·woman·home·room' 같은 광범위 일반 태그 1개만으로는 통과 금지
    "senior", "elderly", "old", "adult", "couple", "home", "room", "house", "indoor", "inside",
    "human", "lifestyle", "life", "living", "family", "friend", "smile", "happy", "portrait",
    "face", "hand", "morning", "day", "time", "care", "person", "people", "man", "woman",
    "men", "women", "healthy", "health",
))
SUBTITLE_CONCRETE_MIN = 1       # 구체 핵심어(예: bathroom·heater·cuff·water·pill·ankle·chair) 최소 1개 일치
LOW_MATCH_RETRY = 1             # 저일치 컷은 구체 동의어·보조 검색어로 1회 재검색
# v2.3.39 — 대사 문장의 한국어 개념 → 구체적 영어 핵심어 (일반 태그가 아닌 '그 장면의 사물·동작')
CONCRETE_KO_EN = (
    ("화장실", ("bathroom", "toilet", "sink")), ("난방", ("heater", "radiator", "heating")),
    ("온수", ("hot water", "faucet", "tap")), ("세수", ("washing", "sink", "face")),
    ("양치", ("toothbrush", "teeth", "brushing")), ("샤워", ("shower", "bathroom")),
    ("혈압", ("blood", "pressure", "cuff", "monitor")), ("맥박", ("pulse", "heart")),
    ("심장", ("heart", "pulse")), ("혈관", ("blood", "vessel", "circulation")),
    ("혈액", ("blood", "circulation")),
    ("물을", ("water", "glass", "cup")), ("물이", ("water", "glass")),
    ("물 한", ("water", "glass")), ("물도", ("water", "glass")),
    ("물잔", ("water", "glass")), ("수분", ("water", "hydration")),
    ("약을", ("pill", "medicine", "capsule", "medication")),
    ("약효", ("pill", "medicine", "medication")), ("혈압약", ("pill", "medicine", "blood")),
    ("약은", ("pill", "medicine")), ("약이", ("pill", "medicine")),
    ("약도", ("pill", "medicine")), ("복용", ("pill", "medicine", "medication")),
    ("발목", ("ankle", "foot", "feet")), ("발끝", ("toe", "foot")),
    ("뒤꿈치", ("heel", "calf")), ("뒷꿈치", ("heel", "calf")),
    ("까치발", ("heel", "calf", "raise")), ("종아리", ("calf", "leg")),
    ("무릎", ("knee", "leg")), ("허벅지", ("thigh", "leg")), ("엉덩이", ("glute", "hip")),
    ("어깨", ("shoulder",)), ("목을", ("neck",)), ("목이", ("neck",)),
    ("거북목", ("neck", "posture")), ("목덜미", ("neck",)), ("허리", ("back", "waist")),
    ("의자", ("chair", "seat")), ("스쿼트", ("squat",)), ("플랭크", ("plank",)),
    ("계단", ("stairs", "steps")), ("침대", ("bed", "bedroom")),
    ("단백질", ("protein",)), ("계란", ("egg",)), ("두부", ("tofu",)),
    ("물병", ("bottle", "water")), ("수건", ("towel",)), ("체중계", ("scale",)),
    ("혈당", ("glucose", "blood")), ("호흡", ("breathing", "breath")),
    ("손을", ("hand",)), ("손이", ("hand",)), ("손가락", ("finger",)), ("손목", ("wrist",)),
    ("손바닥", ("palm", "hand")), ("발을", ("foot", "feet")), ("발이", ("foot", "feet")),
    ("발가락", ("toe",)), ("발바닥", ("sole", "foot")), ("눈을", ("eye",)),
)
# v2.3.39 — 동작·움직임 문장 감지 → Pixabay videos 최우선 검색 (고정 주기 기다리지 않음)
MOTION_WORDS = ("운동", "스트레칭", "뒤꿈치", "뒷꿈치", "까치발", "의자", "스쿼트", "걷기", "걷습니다",
                "걸어", "산책", "호흡", "마시", "씻", "세수", "일어나", "일어서", "굽히", "돌리",
                "누르", "마사지", "플랭크", "런지", "계단", "기상", "벌떡", "제자리", "발목",
                "까딱", "걸터앉", "짚고", "잡고", "들어 올", "들어올", "뻗", "젖히", "구부")
MOTION_QUERIES = (
    (("뒤꿈치", "뒷꿈치", "까치발"), ("heel raise", "calf raise", "standing calf raise")),
    (("의자", "앉았다 일어", "일어서", "스쿼트"), ("chair exercise senior", "chair squat", "sit to stand")),
    (("발목", "까딱", "발끝"), ("ankle rotation", "ankle exercise", "foot exercise")),
    (("플랭크",), ("plank exercise", "core exercise")),
    (("런지",), ("lunge exercise",)),
    (("목 돌리", "목을 돌", "목을 젖히", "목을 좌우"), ("neck stretch", "neck rotation")),
    (("어깨", "돌리"), ("shoulder roll", "shoulder stretch")),
    (("허리", "굽히", "구부"), ("back stretch", "bending exercise")),
    (("스트레칭",), ("stretching exercise", "senior stretching")),
    (("걷기", "걸어", "산책"), ("walking outdoor", "senior walking")),
    (("계단",), ("stairs walking", "climbing stairs")),
    (("호흡", "숨"), ("deep breathing", "breathing exercise")),
    (("마시",), ("drinking water",)),
    (("씻", "세수"), ("washing face", "washing hands")),
    (("일어나", "기상", "벌떡", "일어서"), ("waking up morning", "getting out of bed")),
    (("누르", "마사지"), ("massage", "hand massage")),
    (("스쿼트",), ("squat exercise",)),
    (("팔", "들어 올", "들어올", "뻗"), ("arm raise exercise",)),
)
VIDEO_TARGET_RATIO = 0.30      # 8~9분 본편: 실사 컷의 약 30%를 움직이는 클립으로
VIDEO_MIN_RATIO = 0.25         # 최소 25% 이상
VIDEO_MAX_RATIO = 0.35         # 최대 35% — 동작 문장이 너무 많으면 고르게 솎아 낸다
VIDEO_SLOW_MAX = 1.45          # 짧은 클립은 최대 1.45배 천천히 (정지 화면 늘리지 않게)

# v2.3.39 — 8~9분 미드롤 본편: 알짜 챕터 · 심화 품질 기준 (성재님 "내용도 다아는수준보다는 좀깊어야돼")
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
    # v2.3.50 — 🏙️ 일상·도시 원리 (벤치마크: 신비한 건축사전 결) — 전 장면 실사 클립+켄번즈
    "curiosity": {
        "label": curiosity_mod.LABEL,
        "desc": curiosity_mod.FORMULA + " — 일상·도시 구조를 실사 클립·사진으로 추리하는 8~9분 본편",
        "topicHints": list(curiosity_mod.TOPIC_HINTS),
    },
}
PRESET_KEYS = tuple(PRESETS)

_PRESET_ALIAS = {"스쿼트": "squat", "하체": "squat", "엉덩이": "squat",
                 "플랭크": "core", "코어": "core", "복부": "core", "허리": "core",
                 "걷기": "walk", "유산소": "walk", "산책": "walk",
                 "자세": "posture", "스트레칭": "posture", "거북목": "posture",
                 "라운드숄더": "posture"}
for _ca in curiosity_mod.ALIASES:
    _PRESET_ALIAS[str(_ca).lower()] = "curiosity"
    _PRESET_ALIAS[str(_ca)] = "curiosity"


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
    # v2.3.92 — 신비한 건축사전 결: 연한 오프화이트/라이트 슬레이트(#EEF2F7~#F7F9FC) +
    #   모눈·치수선 텍스처 + 다크네이비(#1E2D45) 선 · 절제된 포인트(블루/에메랄드/앰버/레드)
    "slate": {
        "bg_top": (247, 249, 252), "bg_bot": (238, 242, 247),
        "card": (255, 255, 255), "card_line": (203, 213, 226),
        "text": (30, 45, 69), "sub": (66, 84, 110), "muted": (116, 133, 157),
        "accent": (37, 99, 196), "good": (13, 148, 118), "bad": (214, 58, 58),
        "blue": (37, 99, 196), "track": (224, 232, 242), "ink": (30, 45, 69),
        "floor": (154, 169, 190), "grid": (214, 224, 236), "chip": (240, 244, 249),
    },
}
THEME_KEYS = ("dark", "ivory", "slate")


def theme_of(name, default="dark"):
    n = str(name or "").strip().lower()
    if n in THEMES:
        return n
    if n in ("light", "cream", "white", "밝", "아이보리"):
        return "ivory"
    if n in ("slate", "light slate", "블루그레이", "슬레이트"):
        return "slate"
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
# v2.3.46 — 비운동 주제(영양제·식습관·금융·연금·절세…)의 일반 폴백 검색어 — 운동·헬스장 검색어 대신
GENERIC_INFO_PHOTO_QUERIES = ("fresh vegetables healthy food", "vitamin supplement pills",
                              "healthy meal plate vegetables", "pills medicine bottle",
                              "doctor consultation senior", "finance paperwork desk",
                              "kitchen cooking healthy", "water glass fresh")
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
    # v2.3.39 — '의자 짚고 뒤꿈치 운동' 같은 구체 동작 문장 (동작별 사진 검색어)
    (("의자 짚", "의자를 짚", "의자 잡", "의자를 잡", "의자에 손"), "chair exercise senior"),
    (("뒤꿈치", "뒷꿈치"), "heel raise exercise senior"),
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
# v2.3.44 — 건강·식습관·생활·금융 핵심 어휘 → 정확한 영문 검색어 매핑
#   (성재님 4편 검수: "찌개 국물·나트륨" 대사에 자전거 타는 사람·웃는 얼굴 사진이 나옴)
#   · 앞쪽(더 구체적인) 어휘부터 본다. 1글자 키(물·국…)는 _ko_has 로 복합어(국물·선물)를 거른다.
TOPIC_KO_EN = (
    # --- 나트륨·국물·찌개·가공식품
    ("찌개", ("korean stew soup", "stew bowl hot soup")),
    ("국물", ("soup broth bowl", "korean soup")),
    ("나트륨", ("salt sodium", "salt shaker")),
    ("소금", ("salt shaker", "salt bowl")),
    ("짠", ("salty food", "salt")),
    ("간장", ("soy sauce bottle",)),
    ("된장", ("soybean paste stew",)),
    ("고추장", ("red pepper paste",)),
    ("젓갈", ("salted seafood",)),
    ("반찬", ("korean side dishes", "side dish bowls")),
    ("절임", ("pickled vegetables", "pickles jar")),
    ("장아찌", ("pickled vegetables", "pickles")),
    ("피클", ("pickles jar",)),
    ("가공육", ("processed meat", "sausage ham")),
    ("햄", ("ham slices", "ham")),
    ("소시지", ("sausage",)),
    ("베이컨", ("bacon",)),
    ("라면", ("instant noodles ramen", "ramen bowl")),
    ("국수", ("noodles bowl",)),
    ("통조림", ("canned food tin",)),
    ("가공식품", ("packaged food", "processed food package")),
    ("인스턴트", ("instant food",)),
    ("밀키트", ("packaged meal",)),
    ("커피", ("coffee cup", "coffee mug")),
    ("탄산", ("sparkling soda glass", "soda drink")),
    ("사이다", ("soda glass",)),
    ("콜라", ("cola glass",)),
    ("음료", ("drink glass beverage",)),
    ("주스", ("juice glass",)),
    ("설탕", ("sugar sweet", "sugar cubes")),
    ("당분", ("sugar sweet",)),
    ("단 음식", ("sweet dessert",)),
    ("과자", ("snack chips",)),
    ("빵", ("bread loaf",)),
    ("물", ("water glass", "drinking water cup")),
    ("수분", ("water glass hydration",)),
    ("생수", ("bottled water",)),
    ("야채", ("fresh vegetables",)),
    ("채소", ("fresh vegetables",)),
    ("과일", ("fresh fruit",)),
    ("생선", ("fish dish",)),
    ("고기", ("meat dish",)),
    ("식사", ("meal table",)),
    ("식단", ("healthy meal plate",)),
    # --- 장기·혈관·영양
    ("신장", ("kidney", "kidney health")),
    ("혈관", ("blood vessel", "blood circulation")),
    ("혈압", ("blood pressure monitor",)),
    ("혈당", ("glucose blood test",)),
    ("콜레스테롤", ("cholesterol", "blood test")),
    ("혈액", ("blood test tube",)),
    ("단백질", ("protein food",)),
    ("오메가3", ("omega 3 fish oil", "fish oil capsule")),
    ("오메가 3", ("omega 3 fish oil",)),
    ("크릴오일", ("krill oil capsule", "fish oil capsule")),
    ("크릴 오일", ("krill oil capsule",)),
    ("영양제", ("vitamin supplement", "supplement pills")),
    ("식이섬유", ("fiber vegetables",)),
    ("비타민", ("vitamin pills",)),
    # --- 금융·생활비
    ("국민연금", ("pension retirement", "pension document")),
    ("연금", ("pension retirement", "retirement planning")),
    ("건보료", ("health insurance bill",)),
    ("건강보험", ("health insurance document",)),
    ("보험료", ("insurance bill",)),
    ("세금", ("tax document calculator",)),
    ("종합소득세", ("tax return form",)),
    ("재산세", ("property tax bill",)),
    ("통장", ("bankbook bank account",)),
    ("영수증", ("receipt paper",)),
    ("공과금", ("utility bill",)),
    ("전기요금", ("electricity bill",)),
    ("가스요금", ("gas bill",)),
    ("통신비", ("phone bill",)),
    ("지원금", ("government subsidy document",)),
    ("환급", ("tax refund",)),
    ("적금", ("savings bankbook",)),
    ("예금", ("bank account money",)),
    ("대출", ("loan document",)),
    ("카드", ("credit card",)),
    ("지갑", ("wallet money",)),
    ("절약", ("saving money jar",)),
    ("물가", ("grocery price receipt",)),
    ("전세", ("apartment contract",)),
    ("월세", ("apartment contract",)),
    # --- 집·생활
    ("곰팡이", ("mold wall",)),
    ("결로", ("condensation window",)),
    ("제습", ("dehumidifier",)),
    ("빨래", ("laundry washing",)),
    ("냉장고", ("refrigerator kitchen",)),
    ("청소", ("cleaning house",)),
    ("수도꼭지", ("faucet tap",)),
    ("보일러", ("boiler heater",)),
)
# v2.3.44 — 대사 주제와 무관한 스포츠·자전거·스킨케어·인물 클로즈업 태그는 감점/제외
SPORT_OFFTOPIC_WORDS = ("cycling", "bicycle", "bike", "biker", "cyclist", "road bike",
                        "athlete", "athletics", "race", "racing", "competition", "tournament",
                        "helmet", "soccer", "football", "basketball", "baseball", "tennis",
                        "golf", "ski", "snowboard", "surfing", "boxing", "wrestling",
                        "motocross", "skateboard", "skating", "stadium", "rugby", "volleyball",
                        "badminton", "hockey", "sport", "sports")
BEAUTY_OFFTOPIC_WORDS = ("skincare", "skin care", "cosmetic", "cosmetics", "makeup", "make-up",
                         "beauty", "facial", "lotion", "serum", "moisturizer", "lipstick",
                         "perfume", "manicure", "nail polish", "eyeshadow", "shampoo")
PORTRAIT_WORDS = ("portrait", "headshot", "face", "smile", "smiling", "closeup", "close-up")
# v2.3.46 — 비운동 주제(is_exercise_topic=False)에서 운동·헬스장·피트니스 사진 차단
#   v2.3.45 5편(오메가3 vs 크릴오일) 콘택트시트에 팔굽혀펴기·덤벨 등 운동 컷이 섞임
#   → 제목·태그·설명에 이 낱말이 있으면 후보를 제외한다(_topic_penalty +3).
#   운동 주제(is_exercise_topic=True)에서는 그대로 허용한다.
EXERCISE_OFFTOPIC_WORDS = (
    "pushup", "pushups", "push-up", "push up", "press-up", "dumbbell", "dumbbells", "gym",
    "gymnasium", "workout", "workouts", "work out", "fitness", "exercise", "exercises",
    "exercising", "barbell", "deadlift", "squat", "squats", "yoga", "running", "runner",
    "jogging", "jog", "athlete", "athletic", "bodybuilding", "bodybuilder", "weightlifting",
    "weight lifting", "weight training", "stretching", "stretch", "plank", "lunge", "lunges",
    "kettlebell", "treadmill", "aerobics", "aerobic", "cardio", "pilates", "crossfit",
    "sit-up", "sit up", "situps", "exercise mat", "weight bench", "gym equipment",
    "운동", "헬스", "헬스장", "덤벨", "요가", "피트니스", "워크아웃", "스쿼트", "플랭크",
    "런지", "데드리프트", "바벨", "근력", "유산소", "홈트", "스트레칭", "팔굽혀펴기",
    "윗몸일으키기", "턱걸이", "러닝", "조깅", "줄넘기", "웨이트", "트레이닝", "필라테스",
    "크로스핏", "체육관",
)


def _ko_has(text, key):
    """한국어 키가 문장에 있나 — 한 글자 키(물·국…)는 앞 글자에 붙은 복합어(국물·선물)를 거른다."""
    t = str(text or "")
    k = str(key or "")
    if not k:
        return False
    if len(k) == 1:
        return bool(re.search(r"(?<![가-힣])" + re.escape(k), t))
    return k in t


def topic_queries(text, limit=3):
    """v2.3.44 — 대사 문장의 건강·식습관·생활·금융 핵심 어휘 → 영문 실사 검색어 목록."""
    t = str(text or "")
    out = []
    for ko, ens in TOPIC_KO_EN:
        if not _ko_has(t, ko):
            continue
        added = False
        for e in ens:
            e = str(e or "").strip()
            if e and e not in out:
                out.append(e)
                added = True
        if added and len(out) >= int(limit):
            break
    return out[:max(1, int(limit))]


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
        if any(_ko_has(t, k) for k in keys) and q not in out:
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


def _tag_hay(rec):
    """제목·태그·설명을 합친 소문자 문자열과 낱말 집합(한글 낱말 포함 · v2.3.46)."""
    hay = " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()
    toks = set(re.findall(r"[a-z0-9가-힣]+", hay))
    return hay, toks


def has_exercise_keyword(rec):
    """v2.3.46 — 제목·태그·설명에 운동·헬스장·피트니스 낱말이 있나(후보 차단용)."""
    hay, toks = _tag_hay(rec)
    if not hay.strip():
        return False
    for w in EXERCISE_OFFTOPIC_WORDS:
        if (" " in w) or ("-" in w):
            if w in hay:
                return True
        elif w in toks:
            return True
    return False


def _query_looks_exercise(query):
    """v2.3.46 — 검색어 자체가 운동·헬스장 검색어인가(예: 'fitness exercise gym')."""
    q = str(query or "").lower()
    if not q.strip():
        return False
    toks = set(re.findall(r"[a-z0-9가-힣]+", q))
    for w in EXERCISE_OFFTOPIC_WORDS:
        if (" " in w) or ("-" in w):
            if w in q:
                return True
        elif w in toks:
            return True
    return False


def _topic_penalty(rec, query="", text=None, exercise_ok=None):
    """v2.3.44 — 대사 주제와 무관한 스포츠·자전거·스킨케어·인물 클로즈업 태그 감점(0·1·2·3).

    예: "찌개 국물·나트륨" 대사에 자전거 타는 사람(cycling·bicycle·helmet…),
        웃는 외국인 얼굴(portrait·face·smile) 사진이 끼어들지 않게 한다.
    운동 검색어(exercise·squat·walking…)에서는 스포츠·인물 태그를 허용한다.
    v2.3.46 — exercise_ok: 그 주제가 운동 주제인가(is_exercise_topic).
      False(비운동 주제: 영양제·식습관·금융·연금·절세…)면 운동·헬스장·피트니스 낱말이
      있는 후보에 +3(제외). True(운동 주제)면 허용. None 이면 검색어로 판단(옛 동작).
    3 이상이면 후보에서 제외한다.
    """
    hay, toks = _tag_hay(rec)
    if not hay.strip():
        return 0
    q = str(query or "").lower()
    if exercise_ok is None:
        ex_ok = _is_exercise_query(q) or any(w in q for w in ("cycl", "bike", "sport", "race"))
    else:
        ex_ok = bool(exercise_ok)
    pen = 0
    if any(w in hay for w in BEAUTY_OFFTOPIC_WORDS):
        pen += 3
    if not ex_ok:
        if any(w in toks for w in SPORT_OFFTOPIC_WORDS) or "road bike" in hay:
            pen += 3
        if exercise_ok is False and has_exercise_keyword(rec):
            pen += 3                     # v2.3.46 — 비운동 주제(exercise_ok=False)에 운동·헬스장 사진 금지
        if ({"face", "portrait", "headshot"} & toks) or "close-up" in hay or "closeup" in toks:
            pen += 2
        elif {"smile", "smiling"} & toks:
            pen += 1
    return pen


def _query_keywords(query):
    """검색어에서 밝은 톤 수식어·불용어를 뺀 주제 핵심 낱말 목록."""
    q = str(query or "").lower()
    toks = [w for w in re.split(r"[^a-z0-9가-힣]+", q) if len(w) >= 3]
    core = [w for w in toks if w not in _STOP_TOKENS and w not in _TONE_TOKENS]
    return core or toks


def _query_is_generic_only(query):
    """v2.3.39 — 'senior·person·home·room' 같은 광범위 일반 태그만 있는 검색어인가."""
    core = _query_keywords(query)
    return bool(core) and all(t in GENERIC_MATCH_TAGS for t in core)


def concrete_keywords(text):
    """v2.3.39 — 대사 문장에서 뽑은 구체적 핵심어(영어) — 일반 태그(senior·person·room…)는 뺀다.

    예: '화장실에서 난방을 켜세요' → bathroom·toilet·heater·radiator ·
        '혈압을 재어 보세요' → blood·pressure·cuff·monitor · '의자 짚고 뒤꿈치 운동' → chair·heel·calf·raise
    """
    t = str(text or "")
    out = []

    def add(w):
        w = str(w or "").lower().strip()
        if not w or w in out:
            return
        if w in GENERIC_MATCH_TAGS or w in _STOP_TOKENS or w in _TONE_TOKENS:
            return
        out.append(w)

    for ko, ens in CONCRETE_KO_EN:
        if _ko_has(t, ko):
            for e in ens:
                for w in str(e).lower().split():
                    if len(w) >= 3:
                        add(w)
    # v2.3.44 — 식습관·금융·생활 어휘(나트륨·찌개·소금·햄·연금·영수증…)도 구체 핵심어로 본다
    for ko, ens in TOPIC_KO_EN:
        if _ko_has(t, ko):
            for e in ens:
                for w in str(e).lower().split():
                    if len(w) >= 3:
                        add(w)
    for q in action_queries(t, limit=4):
        for w in re.split(r"[^a-z0-9]+", q.lower()):
            if len(w) >= 3:
                add(w)
    return out


def _concrete_hits(query, rec, text=None):
    """v2.3.39 — 광범위 일반 태그를 뺀 '구체 핵심어' 일치 목록."""
    core = [t for t in _query_keywords(query) if t not in GENERIC_MATCH_TAGS]
    tags = str((rec or {}).get("tags") or "").strip().lower()
    if not tags:
        tags = " ".join(str((rec or {}).get(k) or "") for k in ("title", "description")).lower()
    if not tags.strip():
        return []
    hits = [t for t in core if t in tags]
    if not hits and text:
        hits = [k for k in concrete_keywords(text) if k in tags]
    return hits


def _subtitle_relevance(query, rec, text=None):
    """v2.3.39 — 자막 검색어 핵심 낱말 ∩ Pixabay 태그 겹침 비율(0~1) · 일반 태그 단독 통과 금지.

    'senior·elderly·man·woman·home·room' 같은 광범위 일반 태그 1개만으로는 통과하지 않는다.
    구체 핵심어(bathroom·heater·cuff·water glass·pill·ankle·chair squat …)가 최소 1개
    맞아야 점수를 주며, 없으면 0.0(저일치)이다. text 를 주면 대사 문장의 구체 핵심어도 본다.
    태그·제목·설명이 아예 없으면 None(판단 불가).
    """
    core = _query_keywords(query)
    if not core:
        return None
    tags = str((rec or {}).get("tags") or "").strip().lower()
    if not tags:
        tags = " ".join(str((rec or {}).get(k) or "") for k in ("title", "description")).lower()
    if not tags.strip():
        return None
    hits = [t for t in core if t in tags]
    concrete = [t for t in hits if t not in GENERIC_MATCH_TAGS]
    if not concrete and text:
        concrete = [k for k in concrete_keywords(text) if k in tags]
        if concrete:
            return round(min(1.0, max(0.5, len(hits) / float(len(core)))), 3)
    if not concrete:
        return 0.0
    return round(len(hits) / float(len(core)), 3)


def is_motion_text(text):
    """v2.3.39 — 대사에 운동·움직임 키워드가 있나(동작 문장) — 영상 클립 최우선 배치용."""
    t = str(text or "")
    return any(w in t for w in MOTION_WORDS)


def _motion_group_queries(text):
    """동작 문장에서 맞는 MOTION_QUERIES 그룹을 인터리브(각 그룹 첫 검색어를 먼저)해 돌려준다."""
    t = str(text or "")
    groups = [list(qs) for keys, qs in MOTION_QUERIES if any(k in t for k in keys)]
    out = []
    for g in groups:
        if g:
            out.append(g[0])
    for g in groups:
        for q in g[1:]:
            out.append(q)
    return out


def motion_video_queries(text, limit=6):
    """v2.3.39 — 동작 문장 → 구체 동작 클립 검색어 (예: '의자 짚고 뒤꿈치 운동' → heel raise·chair exercise senior·calf raise)."""
    t = str(text or "")
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip().lower()
        if q and q not in out:
            out.append(q)

    for q in _motion_group_queries(t):
        add(q)
    # 동작 전용 검색어를 먼저, 그 다음 자막 주제 검색어·보조 검색어
    for q in action_queries(t, limit=3):
        add(q)
    for q in aux_queries(t, limit=3):
        add(q)
    return out[:max(1, int(limit))] if out else []


def aux_queries(text, limit=3):
    """v2.3.39 — 저일치 컷 재검색용 구체 동의어·보조 검색어 (한국어 개념 → 다른 영어 표현)."""
    t = str(text or "")
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out:
            out.append(q)

    for q in _motion_group_queries(t):
        add(q)
    for tq in topic_queries(t, limit=3):
        add(tq)
    for ko, ens in CONCRETE_KO_EN:
        if _ko_has(t, ko):
            add(" ".join(ens[:2]))
    for q in sentence_terms(t, limit=3):
        add(q + " photo")
    return out[:max(1, int(limit))]


def clip_fit(cut_dur, clip_dur):
    """v2.3.39 — 대사 컷 길이에 맞추는 클립 보정 계획.

    · 클립이 길면 그대로 트림(trim=duration),
    · 짧으면 최대 1.45배 천천히 재생해 꼭 필요한 만큼만 늘리고(정지 화면 최소),
      그래도 모자라면 마지막 프레임을 이어 붙인다(tpad·정지그림 크로스페이드 · 검은 화면 없음).
    반환: {mode, speed, trim, holdSec}
    """
    try:
        D = max(0.2, float(cut_dur or 0.0))
    except Exception:
        D = 0.2
    try:
        C = max(0.0, float(clip_dur or 0.0))
    except Exception:
        C = 0.0
    if C <= 0.2:
        return {"mode": "unknown", "speed": 1.0, "trim": round(D, 2), "holdSec": 0.0}
    if C >= D:
        return {"mode": "trim", "speed": 1.0, "trim": round(D, 2), "holdSec": 0.0}
    speed = round(max(1.0 / VIDEO_SLOW_MAX, C / D), 3)      # 0.69~1.0
    eff = C / speed
    hold = max(0.0, round(D - eff, 2))
    return {"mode": "slow" if hold <= 0.05 else "slow+hold", "speed": speed,
            "trim": round(D, 2), "holdSec": hold}


def video_schedule(motion_flags, target_ratio=VIDEO_TARGET_RATIO, max_ratio=VIDEO_MAX_RATIO):
    """v2.3.39 — 영상 클립 배치 계획: 동작 문장은 전부 즉시, 나머지는 고르게 채워 약 30%(25~35%).

    motion_flags: 실사 컷 순서대로 [동작 문장인가] · 반환: (동작 인덱스 set, 정기 슬롯 set, 목표 수)
    동작 문장이 최대 비율(35%)을 넘으면 고르게 솎아 내되 첫 동작 문장은 반드시 남긴다.
    """
    flags = [bool(x) for x in (motion_flags or [])]
    total = len(flags)
    if not total:
        return set(), set(), 0
    max_n = max(1, int(total * float(max_ratio)))
    all_motion = [i for i, f in enumerate(flags) if f]
    if len(all_motion) > max_n:
        step = len(all_motion) / float(max_n)
        motion_idx = set(all_motion[int(k * step)] for k in range(max_n))
    else:
        motion_idx = set(all_motion)
    target = min(max_n, int(round(total * float(target_ratio))))
    need = max(0, target - len(motion_idx))
    periodic = set()
    if need > 0:
        cands = [i for i, f in enumerate(flags) if (not f) and i not in motion_idx]
        if cands:
            for t in range(min(need, len(cands))):
                k = int((t + 0.5) * len(cands) / float(need))
                periodic.add(cands[min(len(cands) - 1, k)])
    return motion_idx, periodic, target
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
    v2.3.39 — 구체 핵심어(bathroom·heater·cuff·water·pill·ankle·chair …)가 맞는 사진을 먼저,
              일반 태그(senior·person·room)만 맞는 사진은 뒤로 보낸다.
    """
    q = str(query or "").lower()
    toks = [w for w in re.split(r"[^a-z0-9가-힣]+", q) if len(w) >= 3]
    core = [w for w in toks if w not in _STOP_TOKENS] or toks
    want = min(2, len(core))
    recs = list(recs or [])
    recs = [r for r in recs if not _is_offtopic(r, q)]
    scored = []
    for i, r in enumerate(recs):
        pen = _topic_penalty(r, query)
        if pen >= 3:
            continue                     # v2.3.44 — 스포츠·자전거·스킨케어 등 엉뚱한 태그는 버린다
        scored.append((len(_concrete_hits(query, r)), _relevance(r, query), pen, i, r))
    ordered = sorted(scored, key=lambda x: (-x[0], -(x[1] - 1.5 * x[2]), x[3]))
    if want >= 2:
        strong = [r for c, rel, pen, i, r in ordered if rel >= want and pen == 0]
        if strong:
            return strong
    ranked = [r for c, rel, pen, i, r in ordered if rel > 0]
    if ranked:
        return ranked
    return [r for c, rel, pen, i, r in ordered]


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
        # v2.3.44 — 1920×1080 캔버스에 늘려 쓰므로 1280×720 이상만(저해상도·흔리짐 방지)
        if w < 1280 or h < 720:
            return False
        if (w / float(h)) < 1.15:
            return False
    # v2.3.44 — 저해상도 썸네일 URL 거부( Pixabay _640·_340·_150 · 960/320/640w 변형 )
    if re.search(r"_(?:150|180|340|640|960)\.(?:jpe?g|png|webp)", url):
        return False
    if "/960w/" in url or "/640w/" in url or "/320w/" in url or "_thumb." in url:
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
        rec = {"query": query, "url": str(urls.get("full") or urls.get("regular") or ""),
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


def search_photos_multi(query, settings=None, limit=10, log=None, page=1):
    """v2.3.90 — 무료 실사 제공자를 **합쳐서** 돌려준다 (Pixabay 우선 + Wikimedia Commons/Openverse).

    search_photos 는 첫 제공자 결과에서 멈춘다. 실사 풀(한 편 30~50장)은 한 검색어당 3~5장이
    필요해, Pixabay(키가 있으면) 결과에 키 없이 되는 Openverse · Wikimedia Commons 를 **결합**한다.
    같은 URL 은 한 번만. 반환은 관련도 순(제공자 순서 유지).
    """
    s = settings or {}
    lim = max(1, int(limit or 10))
    out = []
    got_by = {}
    from . import pixabay as _pb
    pb = _pb.key_from(s)
    pk = str(s.get("pexelsKey") or os.environ.get("PEXELS_API_KEY") or "").strip()
    uk = str(s.get("unsplashKey") or s.get("unsplashAccessKey")
             or os.environ.get("UNSPLASH_ACCESS_KEY") or "").strip()
    providers = []
    if pk:
        providers.append(("pexels", lambda: search_pexels(query, pk, lim, page=page)))
    if pb:
        providers.append(("pixabay", lambda: search_pixabay(query, pb, lim, page=page)))
    if uk:
        providers.append(("unsplash", lambda: search_unsplash(query, uk, lim, page=page)))
    providers.append(("openverse", lambda: search_openverse(query, lim, page=page)))
    providers.append(("wikimedia", lambda: search_wikimedia(query, lim, page=page)))
    errors = []
    for name, fn in providers:
        try:
            got = fn() or []
        except Exception as ex:
            errors.append("%s: %s" % (name, str(ex)[:40]))
            continue
        if got:
            before = len(out)
            out = _merge_photos(out, got)
            got_by[name] = len(out) - before
    out = out[: max(lim * 2, 16)]
    if not out and errors and log:
        try:
            log("실사 사진 합성 검색 실패(%s): %s" % (query, " · ".join(errors)[:100]))
        except Exception:
            pass
    return out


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
    # v2.3.44 — 1920×1080 캔버스에 쓰므로 저해상도 썸네일은 거부
    if im.width < MIN_DL_W or im.height < MIN_DL_H:
        raise RuntimeError("resolution too small")
    if im.mode != "RGB":
        im = im.convert("RGB")
    # v2.3.56 — 백지·단색 사진은 받지 않는다(자동 문지기): 후보를 버리고 다음 사진을 본다
    try:
        from . import quality_guard as _qg
        if _qg.is_blank_pil(im):
            raise RuntimeError("blank image")
    except RuntimeError:
        raise
    except Exception:
        pass
    ensure_dir(os.path.dirname(os.path.abspath(dest)))
    im.save(dest, "JPEG", quality=92)
    return dest


def resolve_photos(board, folder, settings=None, log=print, progress=None, searcher=None,
                   skip_ids=None, skip_urls=None, fmt=""):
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
    # v2.3.50 — 일상·도시 원리: 전용 검색어 풀·금지어 필터·밝기 기준
    curio = curiosity_mod if curiosity_mod.is_curiosity_preset(preset) else None
    # v2.3.56 — 포맷 격리(moneycheck 전용 풀)
    try:
        from . import formats as _fmts
        if not fmt and board.get("preset"):
            fmt = _fmts.detect("health", preset, "", "", "", str(board.get("title") or ""))
    except Exception:
        pass
    # v2.3.46 — 비운동 주제면 운동·헬스장·피트니스 사진·검색어를 차단한다
    exercise_ok = is_exercise_topic(str(board.get("title") or ""), preset=board.get("preset") or "")
    pdir = ensure_dir(os.path.join(folder, "photos"))
    searcher = searcher or (lambda q, s, limit=8: search_photos(q, s, limit=limit, log=log))
    cache = {}
    used = set(str(u).strip().lower() for u in (skip_urls or []) if str(u or "").strip())
    used_ids = set(str(i) for i in (skip_ids or []) if str(i or "").strip())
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
        ko_txt = " ".join(str(sl.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
        if curio is not None:
            # v2.3.50 — 일상·도시 원리 전용 검색어: 대사·슬라이드 핵심어 → 슬라이드 query → 전용 풀
            qs = curio.slide_queries(sl, limit=6)
            for q in curio.PHOTO_POOL:
                if q not in qs:
                    qs.append(q)
        else:
            # v2.3.33 — 슬라이드의 한국어 제목·라벨에 핵심 동작이 있으면 전용 검색어를 맨 앞에
            for aq in action_queries(ko_txt):
                if not exercise_ok and _query_looks_exercise(aq):
                    continue                 # v2.3.46 — 비운동 주제엔 운동 검색어 금지
                for bw in HEALTH_BRIGHT_WORDS:
                    q = (aq + " " + bw).strip()
                    if q not in qs:
                        qs.append(q)
                if aq not in qs:
                    qs.append(aq)
            # v2.3.32 — 건강영상은 밝게: 밝은 자연광·화이트·따뜻한 톤 검색어를 먼저 넣는다
            base_q = str(sl.get("query") or "").strip()
            if not base_q and exercise_ok:
                base_q = (PRESET_PHOTO_QUERIES.get(preset) or [""])[0]
            if base_q and (exercise_ok or not _query_looks_exercise(base_q)):
                for bw in HEALTH_BRIGHT_WORDS:
                    q = (base_q + " " + bw).strip()
                    if q not in qs:
                        qs.append(q)
            preset_pool, generic_pool = _fallback_photo_queries(preset, exercise_ok, fmt)
            for q in ([sl.get("query")] + preset_pool + generic_pool):
                q = str(q or "").strip()
                if not q or q in qs:
                    continue
                if not exercise_ok and _query_looks_exercise(q):
                    continue                 # v2.3.46 — 비운동 주제엔 운동·헬스장 검색어 금지
                qs.append(q)
        from . import pixabay as _pb
        rec, fallback = None, None
        fallback_dark = None
        tries = 0
        bmin = (curio.FIRST_MIN if first else curio.BRIGHT_MIN) if curio is not None else (
            FIRST_FRAME_MIN if first else HEALTH_BRIGHT_MIN)
        good = (curio.FIRST_GOOD if first else curio.BRIGHT_GOOD) if curio is not None else (
            200.0 if first else HEALTH_BRIGHT_GOOD)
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
                if not u or u in used or u.split("?")[0].split("#")[0].strip().lower() in used:
                    continue
                if str(cand.get("id") or "") in used_ids:
                    continue
                if curio is not None:
                    # v2.3.50 — 금지어(건강·운동·음식·영양제·캡슐·병원) 후보 차단
                    if curio.is_offtopic(cand, q) or curio.penalty(cand, q) >= 3:
                        continue
                    _rel0 = curio.subtitle_relevance(q, cand)
                else:
                    if _is_offtopic(cand, q):
                        continue
                    if _topic_penalty(cand, q, exercise_ok=exercise_ok) >= 3:
                        continue                     # v2.3.44 — 스포츠·자전거·스킨케어 등 엉뚱한 태그 제외 · v2.3.46 비운동 주제 운동컷 제외
                    _rel0 = _subtitle_relevance(q, cand)
                if _rel0 is not None and _rel0 < SUBTITLE_MATCH_MIN:
                    continue                     # v2.3.44 — 검색어와 태그가 안 맞는 후보는 버린다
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
                _bmin_all = curio.BRIGHT_MIN if curio is not None else HEALTH_BRIGHT_MIN
                if lv is not None and lv < _bmin_all:      # 저조도 사진 제외
                    try:
                        os.remove(dest)
                    except Exception:
                        pass
                    continue
                cand_rec = dict(cand, path=dest, brightness=lv, tone=_photo_tone_score(dest),
                                query=q, tags=_s(cand.get("tags") or "", 300))
                used.add(u)
                used.add(u.split("?")[0].split("#")[0].strip().lower())
                if str(cand.get("id") or ""):
                    used_ids.add(str(cand.get("id")))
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
            # v2.3.44 — 후보들이 같은 파일(photo_XX.jpg)을 덮어써 왔어도 마지막 선택 사진으로 되돌린다
            try:
                _final_dest = os.path.join(pdir, "photo_%02d.jpg" % (i + 1))
                if str(rec.get("url") or "") and os.path.abspath(str(rec.get("path") or "")) == os.path.abspath(_final_dest):
                    download_photo(str(rec.get("url")), _final_dest)
                    rec["path"] = _final_dest
            except Exception:
                pass
        if rec:
            q_used = str(rec.get("query") or "")
            _attach_photo(sl, rec, query=q_used, segment_idx=i)
            sl["asset_id"] = str(rec.get("id") or rec.get("url") or "")
            sl["asset_query"] = q_used
            sl["asset_tags"] = _s(rec.get("tags") or "", 300)
            rel = (curio.subtitle_relevance(q_used, rec) if curio is not None
                   else _subtitle_relevance(q_used, rec))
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
    if str(sl.get("photo_source")) == "ai_explain":
        return "AI 생성 설명 그림 (무료 AI · 0원)"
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
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    im = Image.open(path).convert("RGB")
    s = max(w / float(im.width), h / float(im.height))
    up = s > 1.02
    im = im.resize((max(w, int(im.width * s + 0.5)), max(h, int(im.height * s + 0.5))), Image.LANCZOS)
    x = (im.width - w) // 2
    y = (im.height - h) // 2
    im = im.crop((x, y, x + w, y + h))
    # v2.3.44 — 늘려 키운 사진은 약하게만 선명화(과한 샤픈·AI 티 방지)
    if up:
        try:
            rad, pct, thr = PHOTO_SHARPEN
            im = im.filter(ImageFilter.UnsharpMask(radius=rad, percent=pct, threshold=thr))
        except Exception:
            pass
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

# v2.3.45 — 비운동 건강 정보 주제(식습관·영양제·혈관·신장·질환·생활정보) 대본 규칙.
#   운동 동작·자세 도해·세트 루틴을 한 글자도 넣지 않는다.
HEALTH_INFO_RULES = """당신은 한국 유튜브 '건강 정보 도표' 채널의 작가입니다. 화면에는 코드로 그린 비교 막대/꺾은선 차트·체크리스트·단계 타임라인·큰 핵심 숫자·실사 사진이 나오고, 당신의 대본은 그 도표를 차분히 설명합니다. 시청자가 "나도 오늘 저 기준을 바로 확인해 봐야겠다" 하고 따라 하게 만드는 것이 목표입니다.

[구조 — 건강 정보 공식]
- 1) 후킹 질문: 첫 장면에서 누구나 궁금해할 질문 하나를 던진다. (예: "오메가3 vs 크릴오일, 50대 혈관엔 뭐가 더 좋을까요?")
- 2) 통념 반전: 흔히 믿는 상식을 하나 세우고, 그것이 어긋나는 지점을 보여 준다. (예: "비싼 영양제가 더 좋다고 생각하기 쉽습니다. 그런데 중요한 건 흡수율과 하루 기준 가격입니다.")
- 3) 핵심 항목: 음식·영양제·수치 기준을 항목별로 나눠 짚어 준다. 각 항목의 이유와 숫자를 말로 확인해 준다.
- 4) 정확한 기준: 하루 권장량·함량·가격 같은 숫자를 분명히 말한다. (예: "하루 나트륨 2,000mg, 국물 한 그릇에 절반이 들어갑니다.")
- 5) 비교 수치와 단계별 타임라인: 막대·꺾은선 도표의 숫자와 단계별 변화를 순서대로 설명한다.
- 6) 정리: 오늘 바로 확인할 것 3가지를 짧게 정리하고, 다음 편 예고로 자연스럽게 닫는다.

[안전 톤 — 의료 과장 금지]
- 질병의 치료·완치·재발 방지·예방 효능을 단정하지 않는다. ("당뇨가 완치됩니다" 같은 표현 금지)
- "도움이 될 수 있다", "연구에서 이런 차이를 봤다"처럼 영양·식습관·연구 수치 중심으로만 말한다.
- 복용 중인 약이나 질환이 있으면 전문가와 상담하라고 한 번은 부드럽게 안내한다.
- 수치는 [자료]에 있는 값만 인용한다. 자료에 없으면 "공개된 권장 기준으로는 대략"처럼 밝히고, 지어낸 정확한 숫자를 쓰지 않는다. 화면 도표가 예시 수치면 대본에서도 "예시로 보여 드리는 수치"라고 밝힌다.

[1인 내레이터 설명체 — 필수]
- 처음부터 끝까지 한 명의 내레이터가 차분하고 친근하게 쭉 설명한다. ("여러분", "한번 확인해 보세요" 구어체 가능)
- 등장인물끼리 말을 주고받는 대사(큰따옴표 대화)를 넣지 않는다.
- 한 문장은 25자 안팎, 길어도 45자. "~습니다/~해요"를 섞고, 세 문장에 한 번은 짧게 끊는다.
- 보고서체·AI 상투어 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "흥미롭게도", "결론적으로", "지금부터 알아보겠습니다", "살펴보겠습니다".
- 자극적 낚시("소름", "경악", "충격", "최악") 금지.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.

[화면과 말 맞추기]
- 장면마다 화면 도표(막대/꺾은선 숫자·체크리스트 항목·타임라인 단계·큰 숫자)가 함께 뜬다. 도표에 있는 숫자·항목 이름을 그대로 말로 풀어 준다.
- 도표를 읽지 말고("화면을 보시면"), 도표의 내용을 문장으로 설명한다.
"""


def script_rules(preset="", minutes=None, topic="", title=""):
    """대본 규칙 — 운동·자세 주제면 운동 도표 규칙, 비운동 주제면 건강 정보 규칙."""
    p = normalize_preset(preset)
    if curiosity_mod.is_curiosity_preset(p):
        return curiosity_mod.script_rules(minutes, topic=topic or title)   # v2.3.50 일상·도시 원리
    exercise = is_exercise_topic(topic, title, preset=p)
    if exercise:
        head = HEALTH_RULES + "\n" + (PRESET_RULES.get(p) or "")
        tail = ("마지막 1문장은 오늘 바로 해 볼 동작을 한 번 더 짚고, ")
    else:
        head = HEALTH_INFO_RULES
        tail = ("마지막 1문장은 오늘 바로 확인해 볼 기준을 한 번 더 짚고, ")
    out = (head +
           "\n[시리즈·습관형 마무리] " + tail +
           "다음 편 예고 + 재생목록 연속 시청 유도 한 줄로 자연스럽게 닫는다. 인사말·로고·자기소개로 시작하지 않고 0초부터 손해 숫자·사실 후킹으로 시작한다. 교과서·뉴스 낭독체 대신 짧은 호흡의 구어체로 말하듯 쓴다. 억지 '구독과 좋아요'는 쓰지 않는다.")
    if not exercise and fmt_of_topic(p, topic, title) == "moneycheck":
        out += "\n" + MONEYCHECK_RULES      # v2.3.74 — 머니체크 숫자·체크리스트 강화
    if is_midroll_minutes(minutes):
        out += "\n" + MIDROLL_RULES
    return out


# ================================================================== v2.3.74 머니체크 숫자/체크리스트 강화
MONEYCHECK_RULES = """[머니체크 TV — 내 돈·내 손해 직결 숫자 비교 + 체크리스트 요약 카드 (3D 대신 단정한 정보 가독성)]
- 모든 주장은 '내 통장에서 나가는 돈 / 돌려받을 돈 / 놓치면 손해 보는 돈'으로 환산한 숫자(원·만 원·%·개월·년)로 말한다.
  (예: "월 12만 원 → 10년이면 1,440만 원", "놓치면 매년 38만 원 손해")
- 숫자는 반드시 비교한다: 'A vs B' · '신청 전 vs 후' · '안 하면 vs 하면' — 큰 숫자 하나를 기준으로 차이를 보여 준다.
- 체크리스트 요약 카드 장면을 반드시 하나 이상 넣는다: "오늘 확인할 것 4가지" 같은 제목과 함께 1.~4. 로 또박또박 짚는다.
- 큰 핵심 숫자(big_number) 장면을 반드시 1~2개 넣는다: 금액·%·개월 수를 앞세우고 바로 손해/이득을 말한다.
- 3D 입체·단면 일러스트 설명은 쓰지 않는다. 단정한 표·막대 비교·체크리스트·큰 숫자·실사 사진으로 가독성으로 승부한다.
- "조건에 따라 다르다"는 말로 흐리지 않는다: 조건(소득·나이·기간)을 숫자로 나눠 말한다.
"""


def fmt_of_topic(preset="", topic="", title=""):
    """v2.3.74 — 이 주제의 포맷(curiosity | moneycheck | health) — 프롬프트·렌더 분기용."""
    try:
        from . import formats as _fmts
        return _fmts.detect("health", preset, "", "", "", str(title or topic or ""))
    except Exception:
        return ""


def fmt_of_channel(preset="", topic="", title="", channel=""):
    """v2.3.89 — 채널 이름까지 반영한 포맷 — 머니체크 TV(제목에 연금·보험 낱말이 없어도) → moneycheck."""
    try:
        from . import formats as _fmts
        return _fmts.detect("health", preset, "", "", str(channel or ""), str(title or topic or ""))
    except Exception:
        return fmt_of_topic(preset, topic, title)




def narration_hint(preset="", minutes=None, topic="", title=""):
    p = normalize_preset(preset)
    if curiosity_mod.is_curiosity_preset(p):
        return curiosity_mod.narration_hint(minutes, topic=topic or title)   # v2.3.50
    if is_exercise_topic(topic, title, preset=p):
        out = ("- 화면에는 스틱맨 자세 도해·비교 막대/꺾은선 차트·체크리스트·30일 타임라인·큰 숫자가 함께 뜬다. "
               "그 숫자와 자세 이름을 그대로 말로 확인해 준다.\n"
               "- 루틴은 정확히 말한다. (예: \"10초×6세트, 세트 사이 30초 휴식\")\n"
               "- 질병 치료·완치 효능은 말하지 않는다. 몸의 감각·자세·습관·연구 수치 중심으로만 말한다.\n"
               "- 통증이 있으면 전문가와 상담하라는 안내를 한 번은 넣는다.")
    else:
        out = ("- 화면에는 비교 막대/꺾은선 차트·체크리스트·단계 타임라인·큰 핵심 숫자·실사 사진이 함께 뜬다. "
               "그 숫자와 항목 이름을 그대로 말로 확인해 준다.\n"
               "- 기준은 정확히 말한다. (예: \"하루 나트륨 2,000mg\", \"하루 1,000mg\")\n"
               "- 질병 치료·완치 효능은 말하지 않는다. 영양·식습관·연구 수치 중심으로만 말한다.\n"
               "- 복용 중인 약이나 질환이 있으면 전문가와 상담하라는 안내를 한 번은 넣는다.")
        if fmt_of_topic(p, topic, title) == "moneycheck":
            out += ("\n- 머니체크 TV: 모든 숫자를 '내 돈·내 손해'로 환산해 비교하고(월 12만 원 → 10년 1,440만 원), "
                    "체크리스트 요약 카드('오늘 확인할 것 4가지')와 큰 핵심 숫자 카드를 반드시 짚어 준다.")
    if is_midroll_minutes(minutes):
        out += ("\n- [8~9분 얼짜 본편] 뻔한 상투어(\"물을 많이 마시세요\"·\"꾸준히 운동하세요\"·"
                "\"균형 잡힌 식단\"·\"스트레스를 줄이세요\")를 반복하지 않는다.\n"
                "- 작동 원리(왜 그렇게 되는지) · 구체 수치·시간 · 흔한 오해 반박 · 개인차·위험 신호를 "
                "장면마다 하나씩 닮아 넣는다.\n"
                "- '주의할 점 · 금기' · '하루 실천 체크리스트' · '자주 묻는 질문 Q&A' 장면은 화면의 "
                "항목을 그대로 짚으며 설명한다.")
    return out


# ------------------------------------------------------------------ v2.3.39 8~9분 미드롤 본편 · 심화 품질
MIDROLL_RULES = """[8~9분 미드롤 본편 — 깊이 있는 대본 필수 기준]
누구나 아는 수준의 말만 늘어놓지 않는다. 8분 30초(4,400~5,000자)를 아래 네 가지로 채운다.
1) 작동 원리(메커니즘): 몸이 '왜' 그렇게 되는지 단계별로 설명한다. (예: "아침에 천천히 일어나라"로 끝내지 않고, 누워 있다가 서면 중력으로 피가 다리로 쏠리고, 나이가 들면 혈관이 빨리 조여들지 못해 뇌에 피가 잠깐 부족해진다고 풀어 준다)
2) 구체적 수치·기준·타이밍: "조금·자주" 대신 몇 초·몇 분·몇 %·얼마나·언제부터 언제까지·기준 수치를 댄다. (예: "기상 직후 30초 앉기", "기상 후 1분 안", "수축기 혈압 20 mmHg", "아침 6시~10시", "물 200ml")
3) 흔한 오해 반박(반전): 대부분이 잘못 알거나 그냥 넘기는 상식을 1~2개 골라 근거와 함께 뒤집는다. ("~라고 생각하기 쉽지만 실은 ~입니다")
4) 개인별 차이·위험 신호·숨은 예외: 바로 병원·기관에 확인해야 하는 경고 증상, 사람마다 다른 기준, 놓치기 쉬운 예외 조건을 넣는다. 과장하거나 진단을 단정하지 않고 "전문의·병원 상담" 수준으로 말한다.
[금지 — 뻔한 상투어]
- "물을 많이 마시세요", "꾸준히 운동하세요", "균형 잡힌 식단을 드세요", "스트레스를 줄이세요", "잘 주무세요", "규칙적으로 운동하세요" 같은 표면 조언만 늘어놓지 않는다.
[얼짜 챕터 — 8~9분 본편에 반드시 포함]
- '주의할 점 · 금기' 체크리스트 (그 동작을 하면 안 되는 경우·즉시 멈춰야 할 신호)
- '하루 실천 체크리스트' (오늘부터 바로 해 볼 것을 시간·횟수와 함께)
- '자주 묻는 질문 Q&A' (시청자가 가장 많이 묻는 질문 3~4개와 답)
같은 말을 반복해 길이를 늘리지 않는다 — 새 정보(원리·수치·예외)로 채운다."""

# 뻔한 상투어 — 표면적 조언만 반복되는 구간을 읽은 대본으로 판정한다
SHALLOW_ADVICE_PHRASES = (
    ("물을 많이 마시", "물을 많이 마시세요"), ("물 많이 마시", "물을 많이 마시세요"),
    ("수분을 충분히", "수분을 충분히 드세요"), ("꾸준히 운동", "꾸준히 운동하세요"),
    ("운동을 꾸준히", "꾸준히 운동하세요"), ("규칙적으로 운동", "규칙적으로 운동하세요"),
    ("균형 잡힌 식단", "균형 잡힌 식단"), ("균형잡힌 식단", "균형 잡힌 식단"),
    ("스트레스를 줄", "스트레스를 줄이세요"), ("스트레스 받지 않", "스트레스 받지 마세요"),
    ("잘 주무", "잘 주무세요"), ("푹 주무", "푹 주무세요"),
    ("충분히 주무", "충분히 주무세요"), ("충분한 수면", "충분한 수면"),
    ("충분히 쉬", "충분히 쉬세요"), ("규칙적인 생활", "규칙적인 생활"),
    ("금연", "금연"), ("절주", "절주"), ("싱겁게 먹", "싱겁게 드세요"),
    ("담배를 끊", "금연"), ("술을 줄", "절주"), ("긍정적으로 생각", "긍정적으로 생각하세요"),
    ("마음을 편하", "마음을 편하게"), ("자주 움직", "자주 움직이세요"), ("오래 앉지", "오래 앉지 마세요"),
)
SHALLOW_MIN_HITS = 2               # 한 장면에 표면 조언이 2개 이상이면 '얕은 구간'
DEPTH_MIN_SCORE = 70               # 100점 만점 — 이 아래면 재작성이 필요
_MECHANISM_MARKERS = ("때문에", "탓에", "원리", "작동", "반사", "자율신경", "교감신경", "부교감",
                      "혈관", "혈액", "호르몬", "신경", "수축", "이완", "펌프", "압력", "산소",
                      "흡수", "분해", "대사", "체온", "혈당", "인슐린", "조절", "작용", "메커니즘",
                      "중력", "면역", "신호", "배출", "순환", "공급", "긴장", "자극")
_MYTH_MARKERS = ("오해", "속설", "착각", "정반대", "틀렸", "잘못 알", "사실은", "반전")
_WARNING_MARKERS = ("병원", "전문의", "전문가", "상담", "진료", "위험 신호", "위험", "즉시 멈",
                    "중단", "개인차", "사람마다", "체질", "질환", "복용", "임신", "예외", "해당")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:시간|분|초|번|회|세트|일|주|개월|년|개|%|퍼센트|mmHg|mg|ml|mL|리터|ℓ|cm|kg|도|℃|걸음|보)")


def shallow_advice_hits(text):
    """v2.3.39 — 뻔한 상투어(표면 조언)만 반복되는 표현을 찾는다."""
    t = str(text or "")
    out = []
    for key, label in SHALLOW_ADVICE_PHRASES:
        if key in t and label not in out:
            out.append(label)
    return out


def is_shallow_text(text, min_hits=SHALLOW_MIN_HITS):
    return len(shallow_advice_hits(text)) >= int(min_hits)


def depth_elements(text):
    """v2.3.39 — 필수 심화 요소 4가지 판정(불리언) + 근거 개수."""
    t = str(text or "")
    mech_marks = [m for m in _MECHANISM_MARKERS if m in t]
    nums = _NUM_RE.findall(t)
    myth = [m for m in _MYTH_MARKERS if m in t]
    warn = [m for m in _WARNING_MARKERS if m in t]
    mechanism = len(mech_marks) >= 2 or ("때문에" in t and len(mech_marks) >= 1)
    numbers = len(nums) >= 3
    myth_ok = bool(myth) or ("생각하기 쉽" in t and any(x in t for x in ("아닙니다", "아니다", "않습니다")))
    warning = bool(warn)
    return {"mechanism": bool(mechanism), "numbers": bool(numbers),
            "myth": bool(myth_ok), "warning": bool(warning),
            "counts": {"mechanism": len(mech_marks), "numbers": len(nums),
                       "myth": len(myth), "warning": len(warn)}}


def depth_report(scenes):
    """v2.3.39 — 대본 전체의 심화 품질 점수(100점) · 뻔한 상투어 구간 · 빠진 요소.

    반환: {ok, score, elements, missing, shallow[], shallowHits, shallowRate,
           chars, numbers, minScore}
    """
    rows = list(scenes or [])
    texts = [str((s or {}).get("text") or "") for s in rows] if rows else [str(scenes or "")]
    all_text = " ".join(texts)
    el = depth_elements(all_text)
    shallow = []
    total_hits = 0
    for i, t in enumerate(texts):
        hits = shallow_advice_hits(t)
        total_hits += len(hits)
        if len(hits) >= SHALLOW_MIN_HITS:
            no = (rows[i].get("no") if rows and isinstance(rows[i], dict) else None) or (i + 1)
            shallow.append({"scene": no, "text": t[:120], "hits": hits})
    missing = [k for k in ("mechanism", "numbers", "myth", "warning") if not el.get(k)]
    score = 25 * sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el.get(k))
    score = max(0, score - min(40, 10 * len(shallow)))
    return {"ok": bool(score >= DEPTH_MIN_SCORE and not missing),
            "score": score, "minScore": DEPTH_MIN_SCORE,
            "elements": {k: bool(el.get(k)) for k in ("mechanism", "numbers", "myth", "warning")},
            "counts": el.get("counts") or {}, "missing": missing,
            "shallow": shallow, "shallowHits": total_hits,
            "shallowRate": round(len(shallow) / float(max(1, len(texts))), 3),
            "chars": len(all_text), "numbers": int((el.get("counts") or {}).get("numbers") or 0)}


def depth_text(rep):
    """점검 결과 한 줄 — 로그·검수보고용."""
    r = rep or {}
    el = r.get("elements") or {}
    mark = lambda k: ("✓" if el.get(k) else "✗") + {"mechanism": "원리", "numbers": "수치",
                                                                      "myth": "반전", "warning": "경고"}[k]
    return ("심화 품질 %d/100점 (기준 %d점) · %s %s %s %s · 뻔한 상투어 구간 %d곳(%d회)"
            % (int(r.get("score") or 0), int(r.get("minScore") or DEPTH_MIN_SCORE),
               mark("mechanism"), mark("numbers"), mark("myth"), mark("warning"),
               len(r.get("shallow") or []), int(r.get("shallowHits") or 0)))


# ------------------------------------------------------------------ v2.3.39 얼짜 챕터 (8~9분 보강)
EXTRA_CHAPTERS = ("caution", "daily_checklist", "faq")
CHAPTER_TITLES = {"caution": "주의할 점 · 금기",
                   "daily_checklist": "하루 실천 체크리스트",
                   "faq": "자주 묻는 질문 Q&A"}
CHAPTER_MATCH = {"caution": ("주의", "금기"),
                 "daily_checklist": ("실천", "체크리스트"),
                 "faq": ("Q&A", "자주 묻는", "FAQ")}
_CHAPTER_ITEMS = {
    "caution": {
        "squat": ("무릎·허리 통증이 오면 즉시 멈추기", "식사 직후 1시간은 피하기",
                   "어지러우면 바로 의자에 앉기", "무릎 수술 이력은 전문의 상담"),
        "core": ("허리가 쏴하면 즉시 멈추기", "숨을 참지 않고 호흡 유지하기",
                  "식사 직후 1시간은 피하기", "디스크 진단은 전문의 상담"),
        "walk": ("가슴 통증이 오면 즉시 멈추기", "어지럼이 반복되면 병원 상담",
                  "한 번에 30분 넘기지 않기", "미끄러운 길·야간은 피하기"),
        "posture": ("목·어깨 통증이 심하면 중단", "어지러우면 바로 그만두기",
                     "식사 직후 1시간은 피하기", "디스크·협착증은 전문의 상담"),
    },
    "daily_checklist": {
        "squat": ("기상 후 30초 앉기", "의자 짚고 뒤꿈치 들기 10회",
                   "스쿼트 10초×5세트", "저녁 8시 물 한 잔 200ml"),
        "core": ("기상 후 30초 앉기", "플랭크 30초×3세트",
                  "서서 1분 제자리 걷기", "저녁 8시 물 한 잔 200ml"),
        "walk": ("기상 후 30초 앉기", "식후 10분 걷기 20분",
                  "하루 만보 30분 나누기", "저녁 8시 물 한 잔 200ml"),
        "posture": ("기상 후 30초 앉기", "목 돌리기 30초×3회",
                     "어깨 돌리기 30초×3회", "저녁 8시 물 한 잔 200ml"),
    },
    "faq": {
        "squat": ("매일 해도 되나요?", "무릎이 아프면 어떻게 하죠?",
                   "물은 얼마나 마셔야 하나요?", "약 먹는 날도 해도 되나요?"),
        "core": ("매일 해도 되나요?", "허리가 아프면 어떻게 하죠?",
                  "물은 얼마나 마셔야 하나요?", "약 먹는 날도 해도 되나요?"),
        "walk": ("매일 해도 되나요?", "무릎이 아프면 어떻게 하죠?",
                  "언제 걸어야 좋나요?", "약 먹는 날도 해도 되나요?"),
        "posture": ("매일 해도 되나요?", "어지러우면 어떻게 하죠?",
                     "한 번에 얼마나 하나요?", "약 먹는 날도 해도 되나요?"),
    },
}


# v2.3.45 — 비운동 주제(식습관·영양제·혈관·신장) 얼짜 챕터 항목
HEALTH_INFO_CHAPTER_ITEMS = {
    "caution": ("복용 중인 약이 있으면 전문의 상담", "임신·수유 중이면 먼저 확인",
                "증상이 2주 이상 이어지면 진료", "어지럽거나 두근거리면 중단"),
    "daily_checklist": ("오늘 먹은 것 한 줄 적기", "국물·가공육 줄이기",
                        "표시된 함량 확인하기", "하루 나트륨 2,000mg 기준 기억"),
    "faq": ("매일 먹어도 되나요?", "약과 같이 먹어도 되죠?",
            "공복에 먹어도 되나요?", "어느 정도 기간으로 보나요?"),
}


def chapter_title(kind):
    return CHAPTER_TITLES.get(str(kind), "")


def chapter_slide(kind, keyword="", preset="", idx=0):
    """v2.3.39 — 얼짜 챕터 1장면의 도표 슬라이드 (checklist 모양 · 화면에 그대로 그려진다).

    v2.3.45 — 비운동 주제면 운동 동작·세트가 들어간 프리셋 항목 대신 건강 정보 항목을 쓴다.
    v2.3.50 — 일상·도시 원리 프리셋이면 실사 컷(photo) 얼짜 장면으로.
    """
    k = str(kind or "")
    p = normalize_preset(preset)
    if curiosity_mod.is_curiosity_preset(p):
        return curiosity_mod.chapter_slide(k, keyword, idx)
    if str(keyword or "").strip() and not is_exercise_topic(keyword):
        items = list(HEALTH_INFO_CHAPTER_ITEMS.get(k) or ())
    else:
        items = list((_CHAPTER_ITEMS.get(k) or {}).get(p) or ())
    if not items:
        items = ("통증이 오면 즉시 멈추기", "전문의와 상담하기")
    raw = {"type": "checklist", "title": CHAPTER_TITLES.get(k, k), "items": items,
           "theme": _theme_for(int(idx or 0), "ivory")}
    sl = normalize_slide(raw, int(idx or 0), keyword, preset)
    if sl is None:
        sl = {"type": "checklist", "title": CHAPTER_TITLES.get(k, k), "items": items}
    sl["chapter"] = k
    sl["theme"] = _theme_for(int(idx or 0), "ivory")
    return sl


def chapter_narration(kind, keyword="", preset=""):
    """v2.3.39 — 얼짜 챕터 보강용 기본 내레이션 (AI가 못 쓸 때의 안전 대체 · 시범/시험용).

    v2.3.45 — 비운동 주제면 운동 동작을 안내하지 않고 식습관·영양제 점검으로 말한다.
    """
    k = str(kind or "")
    p = normalize_preset(preset)
    if curiosity_mod.is_curiosity_preset(p):
        return curiosity_mod.chapter_narration(k, keyword)
    if str(keyword or "").strip() and not is_exercise_topic(keyword):
        if k == "caution":
            return ("주의할 점부터 짚어 드리겠습니다. 가장 흔한 오해가 '몸에 좋은 건 많이 먹을수록 좋다'는 생각입니다. "
                    "그런데 같은 성분을 여러 제품으로 겹쳐 먹으면 하루 기준을 훌쩍 넘기기 쉽습니다. "
                    "또 먹는 약이 있거나 임신·수유 중이라면 성분이 서로 부딪힐 수 있어서 먼저 전문의와 상담하셔야 합니다. "
                    "같은 증상이 2주 이상 이어지거나 어지럼·두근거림이 생기면 먹던 것을 바로 멈추고 진료를 받아 보십시오. "
                    "제품 표시에 적힌 하루 섭취량을 넘기지 않는 것도 꼭 기억하시기 바랍니다.")
        if k == "daily_checklist":
            return ("오늘부터 바로 해 볼 점검표입니다. 첫째, 오늘 먹은 것을 한 줄로 적어 봅니다. "
                    "적어 보면 내가 몰랐던 가공식품과 간식이 얼마나 많은지 금방 보입니다. "
                    "둘째, 국물과 찌개 국물, 가공육처럼 나트륨이 많은 음식은 덜어 내 봅니다. "
                    "국물 한 그릇에 하루 기준 2,000mg의 절반이 들어 있기 때문입니다. "
                    "셋째, 제품 표시에 적힌 함량과 하루 기준을 견줘 봅니다. "
                    "넷째, 한 달 뒤 몸의 변화를 기록해 보시면 무엇을 바꿔야 하는지 분명해집니다.")
        if k == "faq":
            return ("마지막으로 자주 묻는 질문에 답해 드리겠습니다. 매일 먹어도 되느냐고 많이 물으시는데, "
                    "표시된 용량을 지키면 대부분 괜찮습니다. 다만 같은 성분을 여러 제품으로 겹쳐 먹으면 기준을 넘기기 쉽습니다. "
                    "약과 같이 먹어도 되냐는 질문에는, 복용 중인 약이 있으면 전문의나 약사에게 먼저 확인하시라고 권합니다. "
                    "공복에 먹어도 되느냐는 제품 표시에 따라 다르니 포장을 꼭 확인해 보시기 바랍니다. "
                    "어느 정도 기간으로 보느냐는 질문에는 2~3개월은 지켜보시고 증상이 이어지면 전문의 상담을 받으시라고 말씀드립니다.")
        return ("%s에 대해 꼭 기억하실 점을 정리합니다. 사람마다 체질과 복용 약이 달라서, "
                "2~3주는 지켜보시고 증상이 이어지면 전문의 상담을 받아 보시기를 권합니다." % _s(keyword or "이 주제", 30))
    lab = preset_label(p)
    topic = str(keyword or lab or "이 동작").strip()
    if k == "caution":
        return ("이제 주의할 점과 금기를 짚어 드리겠습니다. 가장 흔한 오해가 '조금만 아파도 참으면 된다'는 생각입니다. "
                "그런데 통증은 몸이 보내는 신호라서, 무릎이나 허리에서 날카로운 통증이 나면 3초 안에 멈추셔야 합니다. "
                "거기다 식사 바로 뒤 30분 안에는 혈액이 위장으로 몰려 있어 어지럽기 쉽습니다. "
                "어지럼이 1분 안에도 가라앉지 않으면 바로 의자에 앉으시고, 같은 증상이 2번 이상 반복되면 병원에서 전문의 상담을 받아 보십시오. "
                "수술 이력이나 디스크 진단이 있다면 무리하기 전에 꼭 진료를 먼저 받으시기 바랍니다.")
    if k == "daily_checklist":
        return ("오늘부터 바로 해 볼 하루 실천 체크리스트입니다. 첫째, 눈을 뜬 뒤 30초는 그대로 누워 발목을 10번 움직입니다. "
                "중력 때문에 피가 다리로 쏠려 있는 시간이라 천천히 일어나는 게 좋습니다. "
                "둘째, 의자나 벽을 짚고 뒤꿈치를 올렸다 내리기를 10회, 세트 사이 30초 쉬면서 3세트 합니다. "
                "종아리 근육이 펌프처럼 피를 위로 밀어 올려 주기 때문입니다. "
                "셋째, 자기 전 물 한 잔 200ml를 마시고, 일어나서 1분 안에 어지럽지 않은지 확인하시면 됩니다.")
    if k == "faq":
        return ("마지막으로 시청자들이 가장 많이 묻는 질문에 답해 드리겠습니다. 매일 해도 되느냐고 많이 물으시는데, "
                "네, 하루 10분·3세트면 충분합니다. 다만 같은 동작을 2시간 안에 몰아서 하면 관절에 부담이 됩니다. "
                "무릎이 아프면 어떻게 하냐는 질문도 많습니다. 통증이 3일 이상 계속되면 그 동작을 멈추고 병원에서 진료를 받으셔야 합니다. "
                "물은 얼마나 마시냐는 질문에는 기상 후 200ml, 하루 6~8잔 정도를 기준으로 맞추시면 됩니다. "
                "약을 먹는 날에도 운동은 가능하지만, 어지럽거나 가슴이 두근거리면 전문의와 상담하시기 바랍니다.")
    return ("%s에 대해 꼭 기억하실 점을 정리합니다. 몸의 반응은 사람마다 달라서, 같은 기준이라도 2~3일은 지켜보시고 "
            "증상이 이어지면 병원 상담을 받아 보시기 바랍니다." % topic)


def missing_chapters(slides):
    """v2.3.39 — 이미 있는 얼짜 챕터(주의·체크리스트·Q&A)를 빼고 모자란 것 목록."""
    titles = []
    for sl in (slides or []):
        if isinstance(sl, dict):
            titles.append(str(sl.get("title") or "") + " " + str(sl.get("chapter") or ""))
    blob = " ".join(titles)
    out = []
    for k in EXTRA_CHAPTERS:
        if not any(w.lower() in blob.lower() for w in CHAPTER_MATCH.get(k) or ()):
            out.append(k)
    return out


# ------------------------------------------------------------------ 설계도 프롬프트
def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    """건강 도표 설계도 — slides 배열(장면 1:1)을 JSON 으로 받는다.

    v2.3.45 — 운동·자세 주제일 때만 스틱맨 자세 도해(stick_compare)를 넣는다.
    비운동 주제(식습관·영양제·오메가3·혈관·신장·질환)는 _plan_prompt_info 로 간다.
    """
    p = normalize_preset(preset)
    n = max(4, int(n_scenes or 5))
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    if curiosity_mod.is_curiosity_preset(p):
        return curiosity_mod.plan_prompt(facts, keyword, minutes, n, extra_rules=tail)   # v2.3.50
    if not is_exercise_topic(keyword, preset=p):
        return _plan_prompt_info(facts, keyword, minutes, n, p, tail)
    poses = ", ".join(SUPPORTED_POSES)
    mid = midroll_plan_block(keyword) if is_midroll_minutes(minutes) else ""
    return script_rules(p, minutes, topic=keyword) + """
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
        keyword, minutes, n, facts, n, poses, mid + tail)


def _plan_prompt_info(facts, keyword, minutes, n, p, tail=""):
    """v2.3.45 — 비운동 주제(식습관·영양제·혈관·신장·질환) 설계도 프롬프트.

    스틱맨 자세 도해·세트 루틴·운동 상투어를 절대 넣지 않는다.
    대신 비교 막대/꺾은선·체크리스트·큰 핵심 숫자·실사 사진으로 설계한다.
    A vs B 주제는 실제 비교 항목(흡수율·가격·부작용 등)으로 비교한다.
    """
    mid = midroll_plan_block(keyword, exercise=False) if is_midroll_minutes(minutes) else ""
    a, b = _ab_pair(keyword)
    if a and b:
        if is_supplement_topic(keyword):
            ab = ("- 이 영상은 '%s vs %s' 비교 주제다. bar 슬라이드 1~2개로 실제 비교 항목(흡수율·함량·가격·부작용·순도 등)을 "
                  "나란히 놓고, checklist 제목에 '흡수율·가격·부작용 비교' 같은 비교 키워드를 넣는다.\n"
                  "- thumbnail·제목·도표에 '%s'와 '%s' 이름을 분명히 보여 준다.\n" % (a, b, a, b))
        else:
            # v2.3.89 — 영양제 비교가 아닌 A vs B(연금·보험료·세금 등)에는 영양제 문구를 넣지 않는다
            ab = ("- 이 영상은 '%s vs %s' 비교 주제다. bar 슬라이드 1~2개로 주제에 나온 실제 비교 항목(금액·비율·기간·대상 등)을 "
                  "나란히 놓고, checklist 제목에 '%s' 같은 비교 키워드를 넣는다. 영양제·건강식품 비교 문구는 쓰지 않는다.\n"
                  "- thumbnail·제목·도표에 '%s'와 '%s' 이름을 분명히 보여 준다.\n" % (a, b, _ab_compare_keywords(keyword), a, b))
    else:
        ab = ("- 이 영상은 식습관·영양제·혈관·신장·질환 같은 건강 정보 주제다. 핵심 항목을 bar·checklist·big_number로 "
              "정리해 보여 준다.\n")
    if fmt_of_topic(p, keyword, "") == "moneycheck":
        ab = ab + ("- [머니체크 TV — 숫자·체크리스트 강화] 내 돈·내 손해 직결 숫자 비교(원·만 원·%·개월)를 bar 와 big_number로 "
                   "반드시 보여 준다. checklist 장면을 1~2개 넣고 제목은 '오늘 확인할 것 4가지' 처럼, items 는 각 20자 이내의 "
                   "체크 항목 4개로 쓴다. big_number 는 금액·퍼센트를 큰 숫자로 앞세운다(예: '월 12만 원', '연 38만 원'). "
                   "3D 일러스트 대신 단정한 표·막대 비교·체크리스트로 정보 가독성으로 승부한다.\n")
    return script_rules(p, minutes, topic=keyword) + """
[임무] 아래 자료로 유튜브 '건강 정보 도표' 영상의 설계도를 만든다. 주제는 **%s** 하나다.
[영상 길이] 약 %d분 → slides 는 정확히 %d개, 각 slide 가 한 장면(약 18초 호흡)이다.
[자료]
%s

[출력] JSON 하나만. 다른 말 금지.
{
 "title": "클릭하고 싶은 한국어 제목 (30자 이내, 질문·숫자·반전이 보이게. 낚시 금지)",
 "hook": "질문으로 시작하는 첫 문장 (예: '오메가3 vs 크릴오일, 50대 혈관엔 뭐가 더 좋을까요?')",
 "theme": "ivory (기본 — 밝고 화사한 화이트·아이보리. 어두운 테마는 꼭 필요할 때만 dark)",
 "slides": [
   {"type": "hook", "big": "큰 후킹 숫자·말 (10자 이내, 예: '5가지')", "title": "후킹 한 줄 (36자 이내)", "sub": "보조 한 줄 (40자 이내)", "query": "English stock-photo search terms (2~5 words)"},
   {"type": "big_number", "number": "큰 핵심 숫자 (12자 이내, 예: '하루 2,000mg')", "label": "한 줄 설명 (24자 이내)", "sub": "보조 설명 (36자 이내)", "query": "English stock-photo search terms (2~5 words)"},
   {"type": "photo", "big": "큰 숫자·말 (10자 이내, 예: '1위')", "title": "한 줄 (36자 이내)", "sub": "보조 한 줄 (40자 이내)", "query": "English stock-photo search terms (2~5 words)"},
   {"type": "bar", "title": "막대그래프 제목 (26자 이내)", "unit": "단위 (8자 이내)", "items": [{"name": "항목 (12자 이내)", "value": 100}, {"name": "항목", "value": 52}, {"name": "항목", "value": 20}], "note": "출처·예시 한 줄 (36자 이내)"},
   {"type": "checklist", "title": "체크리스트 제목 (24자 이내)", "items": ["체크 항목 1 (26자 이내)", "체크 항목 2", "체크 항목 3", "체크 항목 4"]},
   {"type": "timeline", "title": "단계 타임라인 제목 (24자 이내)", "steps": [{"label": "1주", "text": "단계 설명 (14자 이내)"}, {"label": "2주", "text": "…"}, {"label": "3주", "text": "…"}, {"label": "4주", "text": "…"}]},
   {"type": "line", "title": "꺾은선 그래프 제목 (26자 이내)", "unit": "단위 (8자 이내)", "labels": ["1주", "2주", "3주", "4주"], "values": [10, 16, 22, 30], "note": "출처·예시 한 줄 (36자 이내)"},
   {"type": "summary", "title": "정리 제목 (20자 이내)", "items": ["오늘 기억할 것 1 (22자 이내)", "오늘 기억할 것 2", "오늘 기억할 것 3"]}
 ]
}
- slides 는 정확히 %d개. 장면 순서는 후킹 질문(hook 또는 big_number) → 통념 반전 → 핵심 항목(checklist·bar) → 비교 수치(bar·line) → 정리(summary) 흐름으로 잇는다.
- slide 종류를 골고루 섞는다(화면이 실사 사진 컷과 설명 도표 컷을 번갈아 오간다):
  · 실사 사진 배경 컷 = hook(1개) · big_number(1~2개) · photo(1~2개) → 각각 query 에 실사 사진 검색어(영어 2~5단어, 예: "omega 3 fish oil capsule", "korean stew soup", "blood pressure monitor")를 반드시 넣는다.
  · 설명 도표 컷 = bar 1~2개, line 1개, checklist 1~2개, timeline 1개, summary 1개.
%s  · 스틱맨 그림 도표는 넣지 않는다. 운동 동작·휴식 시간 같은 운동 안내도 쓰지 않는다.
  · 같은 종류가 3번 연속 나오지 않게 하고, 실사 컷과 도표 컷이 번갈아 나오게 배치한다.
  · query 는 반드시 영어(사진 검색 API 용)이고 주제의 음식·영양제·약·계산서처럼 분명히 보이는 사진이 나오게 쓴다.
- bar.items 는 2~5개, 값은 숫자만. line.labels 와 values 는 길이가 같게 3~6개. 0이나 음수는 쓰지 않는다.
- 수치는 [자료]에 있는 값만 쓴다. 자료에 없으면 공개된 권장 기준(예: WHO 주 150분, 하루 나트륨 2,000mg)을 쓰고 note 에 "공개 기준"이라고 밝힌다. 지어낸 정확한 숫자는 쓰지 않는다.
- 의료·질병 치료·완치·예방 효능 표현은 쓰지 않는다. 영양·식습관·연구 수치 중심의 안전한 톤.
- 모든 글자는 위 글자 수 안의 한국어. 영어·이모지·마크다운 금지.%s""" % (
        keyword, minutes, n, facts, n, ab, mid + tail)


def midroll_plan_block(keyword="", exercise=True):
    """v2.3.39 — 8~9분 미드롤 설계도에 반드시 넣을 얼짜 챕터·심화 요소 지시.

    v2.3.45 — 비운동 주제(exercise=False)에는 운동 예시를 쓰지 않는다.
    """
    if exercise:
        return ("\n- [8~9분 미드롤 본편 — 필수 얼짜 챕터 3장을 slides 안에 반드시 포함한다]\n"
                "  · {\"type\": \"checklist\", \"title\": \"주의할 점 · 금기\", \"items\": [\"... <- 금기·즉시 중단 신호 4개 (26자 이내)\"]}\n"
                "  · {\"type\": \"checklist\", \"title\": \"하루 실천 체크리스트\", \"items\": [\"... <- 오늘 할 일을 시간·횟수와 함께 4개\"]}\n"
                "  · {\"type\": \"checklist\", \"title\": \"자주 묻는 질문 Q&A\", \"items\": [\"... <- 시청자가 많이 묻는 질문 4개\"]}\n"
                "- 같은 말을 반복해 장면 수를 늘리지 않는다. 장면마다 새 정보(원리·수치·반전·예외)를 담는다.\n"
                "- 슬라이드 제목·sub·note·items 에 구체 동작과 사물 이름을 넣는다 (예: '의자 직고 뒤꿈치 운동', '혈압', '발목', '화장실 난방'). "
                "그래야 실사 사진·영상이 자막과 1:1로 맞춰진다.\n"
                "- query 는 그 장면의 구체 사물·동작을 그대로 영어로 쓴다 (예: \"chair squat senior\", \"calf raise exercise\", \"bathroom sink morning\", \"blood pressure cuff\"). "
                "'senior'·'person'·'home' 같은 범용 단어만 쓰지 않는다.\n")
    return ("\n- [8~9분 미드롤 본편 — 필수 얼짜 챕터 3장을 slides 안에 반드시 포함한다]\n"
            "  · {\"type\": \"checklist\", \"title\": \"주의할 점 · 금기\", \"items\": [\"... <- 주의·즉시 중단 신호 4개 (26자 이내)\"]}\n"
            "  · {\"type\": \"checklist\", \"title\": \"하루 실천 체크리스트\", \"items\": [\"... <- 오늘 바로 확인할 일 4개\"]}\n"
            "  · {\"type\": \"checklist\", \"title\": \"자주 묻는 질문 Q&A\", \"items\": [\"... <- 시청자가 많이 묻는 질문 4개\"]}\n"
            "- 같은 말을 반복해 장면 수를 늘리지 않는다. 장면마다 새 정보(원리·수치·반전·예외)를 담는다.\n"
            "- 슬라이드 제목·sub·note·items 에 구체 음식·영양제·수치 이름을 넣는다 (예: '국물·찌개 나트륨', '오메가3 함량', '가격 비교'). "
            "그래야 실사 사진·영상이 자막과 1:1로 맞춰진다.\n"
            "- query 는 그 장면의 구체 사물·음식을 그대로 영어로 쓴다 (예: \"korean stew soup bowl\", \"fish oil softgel capsule\", \"nutrition label\"). "
            "'senior'·'person'·'home' 같은 범용 단어만 쓰지 않는다.\n")
# ------------------------------------------------------------------ 정규화 도우미
def _s(value, limit=60):
    t = re.sub(r"\s+", " ", str(value or "")).strip()
    t = t.replace("**", "").replace('"', "").strip(" .·-:;")
    return t[:limit].rstrip() if len(t) > limit else t


def _trim(value, limit=40):
    """v2.3.90 — 어절(공백) 경계에서만 자른다 — 숫자·단위·낱말 중간에서 끊지 않는다.

    `_s` 는 글자 수로 딱 잘라 '2027년 4월부터 월 35만 9' 처럼 숫자 중간에서 끝났다
    (2027-01-02 머니체크 TV 콘택트시트 지적). 카드·제목 글에는 이 함수를 쓴다.
    """
    limit = max(4, int(limit or 40))
    t = _s(value, 9999)
    if len(t) <= limit:
        return t
    out = shorten_words(t, limit)
    return out or t[:limit].rstrip()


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
    # v2.3.45 — 비운동 주제에는 스틱맨 자세 도해(stick_compare)를 만들지 않는다
    if t == "stick_compare" and str(keyword or "").strip() and not is_exercise_topic(keyword):
        return None
    out = {"type": t, "theme": theme_of(raw.get("theme"), "") or ""}
    if raw.get("photo") and os.path.isfile(str(raw.get("photo"))):
        out["photo"] = str(raw.get("photo"))          # 시험·미리보기용 로컬 실사 파일
    if raw.get("query") or raw.get("photoQuery") or raw.get("photo_query"):
        out["query"] = _s(raw.get("query") or raw.get("photoQuery") or raw.get("photo_query"), 90)
    if t == "hook":
        out["big"] = _s(raw.get("big") or raw.get("number") or raw.get("keyword"), 12) or "?"
        out["title"] = _trim(raw.get("title") or raw.get("headline") or keyword, 40) or _trim(keyword, 40)
        out["sub"] = _trim(raw.get("sub") or raw.get("subtitle") or raw.get("desc"), 44)
    elif t == "big_number":
        out["number"] = _s(raw.get("number") or raw.get("big") or raw.get("value"), 14) or "?"
        out["label"] = _trim(raw.get("label") or raw.get("title"), 28)
        out["sub"] = _trim(raw.get("sub") or raw.get("note") or raw.get("desc"), 40)
    elif t == "photo":
        out["big"] = _s(raw.get("big") or raw.get("number") or raw.get("value"), 12) or "?"
        out["title"] = _trim(raw.get("title") or raw.get("headline") or keyword, 40) or _trim(keyword, 40)
        out["sub"] = _trim(raw.get("sub") or raw.get("subtitle") or raw.get("desc"), 44)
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
        out["title"] = _trim(raw.get("title") or raw.get("headline") or "", 30)
        out["unit"] = _s(raw.get("unit") or "", 8)
        out["items"] = items[:5]
        out["note"] = _trim(raw.get("note") or raw.get("source") or "", 40)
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
        out["title"] = _trim(raw.get("title") or raw.get("headline") or "", 30)
        out["unit"] = _s(raw.get("unit") or "", 8)
        out["labels"] = [p[0] for p in pairs][:6]
        out["values"] = [p[1] for p in pairs][:6]
        out["note"] = _trim(raw.get("note") or raw.get("source") or "", 40)
    elif t == "checklist":
        items = raw.get("items") or raw.get("steps") or []
        if isinstance(items, str):
            items = re.split(r"[\n;]+|(?:\s\d+[.)]\s*)", items)
        clean = [_trim(re.sub(r"^\s*(?:\d+|[①-⑩]|[□✓✔-])[.)\s]*\s*", "", str(it or "")), 30)
                 for it in (items or [])]
        clean = [c for c in clean if c][:5]
        if len(clean) < 2:
            return None
        out["title"] = _trim(raw.get("title") or raw.get("headline") or "", 30)
        out["items"] = clean
    elif t == "timeline":
        steps_raw = raw.get("steps") or raw.get("items") or raw.get("days") or []
        steps = []
        for it in (steps_raw or []):
            if isinstance(it, dict):
                lb = _s(it.get("label") or it.get("day") or it.get("period") or it.get("when"), 8)
                tx = _trim(it.get("text") or it.get("desc") or it.get("title") or it.get("what"), 18)
            else:
                s = _trim(it, 30)
                m = re.match(r"^(.{1,8}?)\s*[:—\-–]\s*(.+)$", s)
                lb, tx = (m.group(1), m.group(2)) if m else (s[:6], s)
            if lb or tx:
                steps.append({"label": lb or ("%d" % (len(steps) + 1)), "text": tx})
        if len(steps) < 2:
            return None
        out["title"] = _trim(raw.get("title") or raw.get("headline") or "", 30)
        out["steps"] = steps[:5]
    elif t == "summary":
        items = raw.get("items") or raw.get("points") or []
        if isinstance(items, str):
            items = re.split(r"[\n;]+|(?:\s\d+[.)]\s*)", items)
        clean = [_trim(re.sub(r"^\s*(?:\d+|[①-⑩]|[□✓✔-])[.)\s]*\s*", "", str(it or "")), 26)
                 for it in (items or [])]
        clean = [c for c in clean if c][:4]
        if not clean and raw.get("text"):
            clean = [_trim(raw.get("text"), 26)]
        if not clean:
            return None
        out["title"] = _trim(raw.get("title") or raw.get("headline") or "정리", 24)
        out["items"] = clean
    if t in PHOTO_TYPES:
        # v2.3.56 — 🚦 포맷 격리: health 전용 동작 검색어(ACTION_QUERIES: 침대·기상·운동…)는
        #   curiosity(일상·도시 원리) 슬라이드에 절대 덮어쓰지 않는다.
        #   (r2 사고: hook 문구의 "매일" → 'healthy morning routine senior' → 침대·기상 클립)
        _curio = curiosity_mod.is_curiosity_preset(preset)
        ko_txt = " ".join(str(out.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
        aq = [] if _curio else action_queries(ko_txt)
        if aq:
            orig = str(out.get("query") or "").strip()
            # 이미 구체적인 운동 검색어가 있으면 일반 동작 검색어(스쿼트·플랭크·스트레칭)는 덮지 않는다
            if not (aq[0] in GENERIC_ACTION_QUERIES and _is_exercise_query(orig)):
                out["query"] = aq[0]
                out["_queries"] = [q for q in (aq + ([orig] if orig else [])) if q]
        # v2.3.39 — 'senior·person·home·room' 같은 범용 검색어만 있으면 구체 핵심어로 바꾼다
        q_now = str(out.get("query") or "").strip()
        if q_now and _query_is_generic_only(q_now) and not aq:
            up = (curiosity_mod.concrete_keywords(ko_txt) if _curio
                  else concrete_keywords(ko_txt))
            if up:
                out["query"] = " ".join(up[:2])
                out["_queries"] = [out["query"]] + list(out.get("_queries") or [])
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


def _nonexercise_templates(keyword=""):
    """v2.3.45 — 비운동 주제(식습관·영양제·혈관·신장·질환) 기본 도표.

    스틱맨 자세 도해(stick_compare)와 운동 세트·루틴 문구를 하나도 넣지 않는다.
    A vs B 주제면 실제 비교 항목(흡수율·가격·부작용) 도표로 비교한다.
    """
    kw = _s(keyword or "건강 정보", 24)
    a, b = _ab_pair(keyword)
    if a and b and is_supplement_topic(keyword):      # v2.3.89 — 영양제 비교일 때만
        return [
            {"type": "hook", "big": "vs", "title": "%s vs %s — 뭐가 다를까?" % (a, b),
             "sub": "흡수율·가격·부작용을 비교해 봅니다",
             "query": "fish oil softgel capsules supplement"},
            {"type": "big_number", "number": "흡수율", "label": "비교가 핵심입니다",
             "sub": "제품마다 농도·순도가 다릅니다", "query": "fish oil capsule spoon close up"},
            {"type": "bar", "title": "%s vs %s — 가격 비교 (예시)" % (a, b), "unit": "원",
             "items": [{"name": a, "value": 100}, {"name": b, "value": 160}],
             "note": "예시 수치 — 제품·용량에 따라 다릅니다"},
            {"type": "checklist", "title": "흡수율·가격·부작용 비교",
             "items": ["흡수율은 어떤지", "하루 기준 가격 차이", "부작용·소화 차이", "함량·순도 표시 확인"]},
            {"type": "photo", "big": "가격", "title": "하루 섭취량 기준으로 가격 비교",
             "sub": "용량이 아니라 하루 기준으로 따져야 합니다",
             "query": "omega 3 capsules bottle kitchen"},
            {"type": "bar", "title": "비교 항목 한눈에 (예시)", "unit": "점",
             "items": [{"name": "흡수율", "value": 90}, {"name": "가격", "value": 70},
                       {"name": "부작용", "value": 80}],
             "note": "예시 수치"},
            {"type": "line", "title": "하루 비용 누적 비교 (예시)", "unit": "원",
             "labels": ["1개월", "3개월", "6개월", "12개월"], "values": [9000, 27000, 54000, 108000],
             "note": "예시 수치 — 가정"},
            {"type": "photo", "big": "비교", "title": "내 몸에 맞는 쪽을 고르는 기준",
             "sub": "복용 중인 약·알레르기 확인", "query": "pills glass water kitchen table"},
            {"type": "summary", "title": "오늘 기억할 3가지",
             "items": ["흡수율·가격·부작용 비교", "하루 기준으로 가격 계산", "약 복용 중이면 상담"]},
        ]
    return [
        {"type": "hook", "big": "5가지", "title": kw, "sub": "놓치기 쉬운 핵심 기준",
         "query": "korean food table meal"},
        {"type": "big_number", "number": "1위", "label": kw, "sub": "가장 먼저 바꿔야 할 습관",
         "query": "korean side dishes table"},
        {"type": "bar", "title": "%s — 항목별 비교 (예시)" % kw, "unit": "점",
         "items": [{"name": "항목 1", "value": 90}, {"name": "항목 2", "value": 70},
                   {"name": "항목 3", "value": 50}], "note": "예시 수치"},
        {"type": "checklist", "title": kw,
         "items": ["원인부터 확인하기", "매일 먹는 것 점검", "기준 수치 확인", "전문가 상담"]},
        {"type": "photo", "big": "기준", "title": "하루 기준을 숫자로 확인", "sub": "표시된 양을 꼭 확인합니다",
         "query": "nutrition label food package"},
        {"type": "line", "title": "기준 변화 추이 (예시)", "unit": "",
         "labels": ["1주", "2주", "3주", "4주"], "values": [10, 16, 22, 30], "note": "예시 수치"},
        {"type": "timeline", "title": "4주 실천 순서",
         "steps": [{"label": "1주", "text": "첫째 항목 줄이기"}, {"label": "2주", "text": "둘째 항목 점검"},
                   {"label": "3주", "text": "셋째 항목 바꾸기"}, {"label": "4주", "text": "기준 확인"}]},
        {"type": "photo", "big": "30일", "title": "한 달이면 달라지는 습관", "sub": "작은 것부터 바꿉니다",
         "query": "fresh vegetables kitchen counter"},
        {"type": "summary", "title": "오늘 기억할 3가지",
         "items": ["원인 확인하기", "매일 먹는 것 점검", "기준 수치 기억"]},
    ]


def _fill_slides(preset, need, start=0, topic=""):
    if curiosity_mod.is_curiosity_preset(preset):
        tpl = curiosity_mod.templates(topic)       # v2.3.50 — 전 장면 실사 컷 템플릿
    elif str(topic or "").strip() and not is_exercise_topic(topic):
        tpl = _nonexercise_templates(topic)
    else:
        tpl = _templates(normalize_preset(preset))
    out = []
    for k in range(max(0, int(need))):
        s = dict(tpl[(start + k) % len(tpl)])
        s["_filled"] = True
        out.append(s)
    return out


def _theme_for(i, base="dark"):
    b = theme_of(base, "dark")
    if b == "slate":
        seq = ("slate", "ivory")
        return seq[int(i or 0) % 2]
    seq = ("dark", "ivory")
    off = THEME_KEYS.index(b)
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
    title_txt = str(src.get("title") or raw.get("title") or "")
    exercise = is_exercise_topic(keyword, title_txt)
    slides = []
    for i, r in enumerate(slides_raw[:n]):
        sl = normalize_slide(r, i, keyword, preset)
        if sl is not None and not exercise and sl.get("type") == "stick_compare":
            sl = None                  # v2.3.45 — 비운동 주제: 스틱맨 자세 도표 금지
        if sl is None:
            sl = _fill_slides(preset, 1, i, topic=keyword or title_txt)[0]
        slides.append(sl)
    if not slides:
        return None
    # v2.3.32 — 건강창고 기본은 밝은 아이보리 (밝고 화사한 영상)
    base_theme = theme_of(src.get("theme") or raw.get("theme") or raw.get("palette"), "ivory")
    while len(slides) < n:
        slides.extend(_fill_slides(preset, n - len(slides), len(slides), topic=keyword or title_txt))
    slides = slides[:n]
    if curiosity_mod.is_curiosity_preset(preset):
        # v2.3.50 — 일상·도시 원리: 어떤 슬라이드든 실사 컷(photo)으로 바꾼다(전 장면 클립+켄번즈)
        slides = [curiosity_mod.as_photo_slide(sl, i, keyword or title_txt)
                  for i, sl in enumerate(slides)]
    for i, sl in enumerate(slides):
        sl["theme"] = theme_of(sl.get("theme"), "") or _theme_for(i, base_theme)
    return {"title": _s(src.get("title") or raw.get("title") or keyword, 60),
            "theme": base_theme, "slides": slides, "preset": normalize_preset(preset),
            "note": _s(src.get("note") or "", 120), "fallback": False}


def fallback_board(keyword="", preset="", n_scenes=6):
    """설계도를 끝내 못 받았을 때 — 프리셋 기본 '예시 수치' 도표. fallback=True 로 표시.

    v2.3.45 — 비운동 주제면 스틱맨 자세 도표가 없는 건강 정보 기본 도표로 채운다.
    """
    n = max(4, int(n_scenes or 6))
    slides = _fill_slides(preset, n, 0, topic=keyword)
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
        return _trim("%s — %s" % (sl.get("big") or "", sl.get("title") or ""), 28) or "후킹 질문"
    if t == "big_number":
        return _trim("%s %s" % (sl.get("number") or "", sl.get("label") or ""), 28) or "핵심 숫자"
    if t == "stick_compare":
        return _trim(sl.get("title") or "자세 비교", 28)
    if t == "checklist":
        return _trim(sl.get("title") or "체크리스트", 28)
    if t == "timeline":
        return _trim(sl.get("title") or "30일 루틴", 28)
    if t == "bar":
        return _trim(sl.get("title") or "막대그래프", 28)
    if t == "line":
        return _trim(sl.get("title") or "꺾은선 그래프", 28)
    if t == "summary":
        return _trim(sl.get("title") or "정리", 28)
    if t == "photo":
        return _trim(sl.get("title") or sl.get("big") or "실사 컷", 28)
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
    # v2.3.92 — 라이트 슬레이트(신비한 건축사전 결): 얇은 모눈 + 모서리 치수선 텍스처
    if theme == "slate":
        try:
            sx = w / 1920.0
            sy = h / 1080.0
            step_x = max(40, int(96 * sx))
            step_y = max(40, int(96 * sy))
            grid_c = th["grid"]
            for gx in range(step_x, w, step_x):
                d.line([(gx, 0), (gx, h)], fill=grid_c, width=1)
            for gy in range(step_y, h, step_y):
                d.line([(0, gy), (w, gy)], fill=grid_c, width=1)
            # 모서리 치수선(작은 눈금) — 종이 도면 느낌
            ink = th["card_line"]
            m = int(36 * sx)
            for k in range(6):
                x = m + k * int(20 * sx)
                d.line([(x, m), (x, m + int((14 if k % 2 == 0 else 8) * sy))], fill=ink, width=2)
                y = m + k * int(20 * sy)
                d.line([(m, y), (m + int((14 if k % 2 == 0 else 8) * sx), y)], fill=ink, width=2)
        except Exception:
            pass
    return im, d


def _card(d, box, th, radius=28, fill=None, outline=None, width=2):
    x0, y0, x1, y1 = [int(v) for v in box]
    # v2.3.92 — 밝은 테마 카드에 부드러운 그림자(3겹) → 계층감·입체감
    try:
        _bgc = th.get("bg_bot") or th.get("bg_top")
        if _bgc and sum(_bgc) > 520:
            for _k, _off in enumerate((10, 6, 3)):
                _t = 0.10 + 0.07 * (2 - _k)
                _col = tuple(int(_bgc[i] * (1.0 - _t) + 28 * _t) for i in range(3))
                d.rounded_rectangle([x0 - _off // 2, y0 + _off, x1 + _off // 2, y1 + _off],
                                    radius=radius, fill=_col)
    except Exception:
        pass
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
    if sl.get("_moneycheck"):
        # v2.3.74 — 머니체크: 내 돈·내 손해 숫자를 더 크게·더 높은 대비로 (금액 가독성)
        d.rounded_rectangle([x0 + 130, y0 + 52, x1 - 130, y0 + 322], radius=28,
                            fill=th["chip"], outline=th["accent"], width=5)
        f_n, _ = _fit(num, (x1 - x0) * 0.80, 232, True, 86)
        _draw(d, (cx, y0 + 190), num, f_n, th["accent"], bold=True, anchor="mm")
    else:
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
    # v2.3.66 — 0원 모션그래픽: 슬라이드에 _bar_progress(항목별 0~1)가 있으면 막대 길이·숫자를 함께 올린다.
    #   (키가 없으면 p=1.0 → 예전과 픽셀까지 같은 정적 도표)
    prog = sl.get("_bar_progress")
    for i, it in enumerate(items):
        p = 1.0
        if isinstance(prog, (list, tuple)):
            try:
                if i < len(prog) and prog[i] is not None:
                    p = max(0.0, min(1.0, float(prog[i])))
            except Exception:
                p = 1.0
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
        full_val = float(it["value"])
        cur_val = full_val if p >= 1.0 else (full_val * p)
        if p <= 0.0001:
            bw = 0.0
        else:
            bw = max(18.0, (cur_val / vmax) * max_bar_w)
            d.rounded_rectangle([x_bar, ry, x_bar + bw, ry + bar_h], radius=int(bar_h * 0.24),
                                fill=col)
        val_txt = "%s%s" % (fmt_num(full_val if p >= 1.0 else cur_val), (" " + unit) if unit else "")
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
    _money = bool(sl.get("_moneycheck"))   # v2.3.74 — 머니체크: 체크 표시·행 대비 강화
    row_h = min(132.0 if _money else 118.0, area_h / float(n))
    focus = sl.get("_focus_item")
    try:
        focus = int(focus) if focus is not None else None
    except Exception:
        focus = None
    for i, it in enumerate(items):
        ry = y + i * row_h
        hi = (focus is not None and i == focus)
        dim = (focus is not None and i != focus)
        # 행 배경 — 머니체크는 모든 행에 테두리(체크 항목 구분)
        d.rounded_rectangle([cx0 - 20, ry, cx1 + 20, ry + row_h - 14], radius=18,
                            fill=th["card"] if hi else th["chip"],
                            outline=th["accent"] if (hi or _money) else None,
                            width=5 if hi else (2 if _money else 0))
        cx = cx0 + 38
        cy = ry + (row_h - 14) / 2.0
        if numbered:
            d.ellipse([cx - 28, cy - 28, cx + 28, cy + 28],
                      fill=th["muted"] if dim else th["accent"])
            f_num = _font(34, True)
            _draw(d, (cx, cy - 2), str(i + 1), f_num, th["bg_top"], bold=True, anchor="mm")
        else:
            # 체크 박스 — 머니체크는 더 크게·체크 선 두껍게
            _hr = 34 if _money else 28
            d.rounded_rectangle([cx - _hr, cy - _hr, cx + _hr, cy + _hr], radius=14 if _money else 12,
                                fill=th["track"] if dim else th["good"])
            _q = _hr * 0.52
            d.line([(cx - _q, cy + 1), (cx - _q * 0.30, cy + _q * 0.82), (cx + _q * 1.10, cy - _q * 0.82)],
                   fill=(255, 255, 255), width=8 if _money else 6, joint="curve")
        _sz = 44 if _money else 40
        f_it, lines = _fit_lines(d, it, cx1 - (cx0 + 96), _sz, max_lines=1, min_size=24)
        txt = (lines or [it])[0]
        f_it2, _ = _fit(txt, cx1 - (cx0 + 96), _sz, True, 20)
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
    """실사 배경 위 큰 핵심 숫자/라벨 3단 — 왼쪽 정렬 + 노란 포인트 바.

    v2.3.44 — 성재님 4편 검수: 화면 한가운데 큰 노란 글자("신장 부담")가 하단 자막·
    말풍선과 3중으로 겹쳤다. 실사 사진 위 가운데 글씨는 기본 OFF(PHOTO_TEXT_DEFAULT=False).
    """
    if not bool(sl.get("_photo_text", PHOTO_TEXT_DEFAULT)):
        return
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
    """실사 배경 컷 — 사진이 있으면 사진 위 3단 글씨, 없으면 글자 카드.

    v2.3.56 — 사진이 없는 photo 슬라이드가 **빈 카드(흰 백지)**로만 남지 않게
      대사에서 뽑은 큰 숫자·제목을 카드 안에 그린다(백지 사고 2차 방어).
    """
    if sl.get("_photo"):
        _draw_photo_text(d, sl, box, th, photo=True)
        return
    _card(d, (box[0] + 40, box[1], box[2] - 40, box[3]), th, radius=30)
    big = str(sl.get("big") or sl.get("number") or "").strip()
    title = str(sl.get("title") or sl.get("label") or "").strip()
    if big or title:
        cx = (box[0] + box[2]) // 2
        if big:
            f_b, _ = _fit(big, (box[2] - box[0]) * 0.7, 150, True, 56)
            _draw(d, (cx, box[1] + 180), big, f_b, th["accent"], bold=True, anchor="mm")
        if title:
            f_t, lines = _fit_lines(d, title, (box[2] - box[0]) * 0.8, 52, max_lines=2, min_size=30)
            yy = box[1] + 340
            for ln in lines:
                _draw(d, (cx, yy), ln, f_t, th["text"], bold=True, anchor="mm")
                yy += 66
    _draw_photo_text(d, sl, box, th, photo=False)


def draw_slide(slide, idx=0, total=1, w=W, h=H, board_note="", fallback=False,
               watermark=DEFAULT_CHANNEL_NAME, overlay_only=False, photo_text=None, fmt=""):
    """슬라이드 하나 = 1920×1080 컷(PIL Image) — 실사 배경 컷 또는 다크/아이보리 도표 컷.

    v2.3.45 — 성재님 1·2편 실물 기준(이전올린것처럼): 실사 컷은 밝은 전체 실사 사진 +
    작은 좌상단 채널명 배지 + (작은 우상단 번호 칩) + 하단 자막 박스만. 가운데 노란 글씨·
    큰 워터마크 문구는 찍지 않는다. 도표 컷도 좌상단 배지에 채널 이름이 들어간다.
    v2.3.31 — overlay_only=True: 배경 사진 없이 글자·배지·워터마크만 투명 PNG 로 그린다
    (실사 동영상 클립 위에 겹쳐 쓸 때 쓴다).
    v2.3.44 — photo_text: 실사 배경 위 가운데 큰 글씨(노란 키워드) 표시. 기본 OFF.
    """
    from PIL import Image, ImageDraw
    sl = slide if isinstance(slide, dict) else {}
    theme = theme_of(sl.get("theme"), "dark" if idx % 2 == 0 else "ivory")
    # v2.3.92 — 머니체크 TV: 밝은 오프화이트/라이트 슬레이트 고정 (어두운 네이비 글자 카드 도배 금지)
    try:
        from . import formats as _fmts_t
        if _fmts_t.is_moneycheck(fmt):
            theme = "slate" if int(idx or 0) % 2 == 0 else "ivory"
    except Exception:
        pass
    th = THEMES[theme]
    photo_ok = False
    show_pt = PHOTO_TEXT_DEFAULT if photo_text is None else bool(photo_text)
    if sl.get("photo_text") is not None:
        show_pt = bool(sl.get("photo_text"))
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
    sl_draw = dict(sl, _photo=photo_ok, _photo_text=show_pt) if photo_ok else sl
    # v2.3.74 — 머니체크(내 돈·손해 직결) 슬라이드는 큰 숫자·체크리스트를 더 크게·높은 대비로 그린다
    try:
        from . import formats as _fmts
        if _fmts.is_moneycheck(fmt):
            sl_draw = dict(sl_draw, _moneycheck=True)
    except Exception:
        pass
    # 머리글 — v2.3.45: 좌상단 채널명 배지(알고보면 TV / 머니체크 TV) + 작은 우상단 번호 칩
    wm = _s(watermark or DEFAULT_CHANNEL_NAME, 12) or DEFAULT_CHANNEL_NAME
    if photo_ok:
        # 실사 컷: 작은 좌상단 채널명 배지(크림 칩) + 작은 우상단 번호 칩. 워터마크 문구·큰 숫자 없음
        f_tag = _font(int(22 * sy), True)
        tag_txt = wm
        if f_tag is not None and _text_w(d, wm, f_tag) > int(420 * sx):
            while len(tag_txt) > 2 and _text_w(d, tag_txt, f_tag) > int(420 * sx):
                tag_txt = tag_txt[:-1]
        tw = _text_w(d, tag_txt, f_tag) if f_tag is not None else 0
        bx0, by0 = mx, int(30 * sy)
        bh = int(42 * sy)
        d.rounded_rectangle([bx0, by0, bx0 + tw + int(30 * sx), by0 + bh],
                            radius=int(12 * sy), fill=(255, 252, 244),
                            outline=(255, 190, 70), width=max(2, int(2 * sy)))
        d.rounded_rectangle([bx0 + int(9 * sx), by0 + int(11 * sy),
                             bx0 + int(15 * sx), by0 + bh - int(11 * sy)],
                            radius=int(3 * sy), fill=(255, 176, 32))
        _draw(d, (bx0 + int(21 * sx), by0 + int(5 * sy)), tag_txt, f_tag, (24, 30, 40), bold=True)
        if total:
            f_ix = _font(int(21 * sy), True)
            txt_ix = "%02d / %02d" % (min(total, idx + 1), total)
            tw_ix = _text_w(d, txt_ix, f_ix) if f_ix is not None else 0
            p_right = w - mx
            d.rounded_rectangle([p_right - tw_ix - int(24 * sx), int(30 * sy),
                                 p_right, int(30 * sy) + int(36 * sy)],
                                radius=int(10 * sy), fill=(10, 16, 26))
            _draw_crisp(d, (p_right - int(10 * sx), int(36 * sy)), txt_ix, f_ix, (255, 255, 255),
                        stroke=(0, 0, 0), sw=2, anchor="ra")
    else:
        _chip(d, (mx, int(42 * sy)), wm, th, size=int(24 * sy),
              fg=th["bg_top"], bg=th["accent"], border=th["accent"], pad=(int(14 * sx), int(6 * sy)))
        if total:
            _chip(d, (w - mx, int(42 * sy)), "%02d / %02d" % (min(total, idx + 1), total), th,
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
    # 꼬리 안내문 + (실사면) 사진 출처 — v2.3.44: 하단 자막 박스(1~2줄)와 겹치므로 기본 생략
    #   (면책·사진 출처는 설명란·메타에 그대로 들어간다). photo_text=True 인 예전 모드에서만 그린다.
    if show_pt:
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
def render_still(slide, idx, total, path, w=W, h=H, fallback=False, watermark=DEFAULT_CHANNEL_NAME,
                 photo_text=None, fmt=""):
    im = draw_slide(slide, idx=idx, total=total, w=w, h=h, fallback=fallback, watermark=watermark,
                    photo_text=photo_text, fmt=fmt)
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    im.save(path, "PNG")
    return path


def render_overlay_still(slide, idx, total, path, w=W, h=H, fallback=False,
                         watermark=DEFAULT_CHANNEL_NAME, photo_text=None, fmt=""):
    """v2.3.31 — 실사 동영상 컷 위에 겹쳐 쓸 투명 PNG(글자·뱃지·워터마크만)."""
    im = draw_slide(slide, idx=idx, total=total, w=w, h=h, fallback=fallback,
                    watermark=watermark, overlay_only=True, photo_text=photo_text, fmt=fmt)
    ensure_dir(os.path.join(os.path.dirname(os.path.abspath(path))))
    im.save(path, "PNG")
    return path


def build_stills(board, n_scenes, folder, log=print, progress=None, watermark=DEFAULT_CHANNEL_NAME,
                 settings=None, searcher=None, photos=True, skip_ids=None, skip_urls=None,
                 photo_text=None, fmt=""):
    """장면 수만큼 건강 도표/실사 컷(1920×1080)을 만든다 → image plan 과 같은 모양의 기록 목록.

    photos=True 면 실사 배경 컷(hook·big_number·photo)에 합법 무료 스톡 사진을 먼저 매칭한다.
    (Pexels·Unsplash 키 → Openverse → Wikimedia Commons · AI 그림 서버 0회)
    """
    if not isinstance(board, dict):
        board = {}
    if photos:
        try:
            res = resolve_photos(board, folder, settings=settings, log=log, searcher=searcher,
                                 skip_ids=skip_ids, skip_urls=skip_urls, fmt=fmt)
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
            render_still(sl, i, n, path, fallback=fallback, watermark=watermark, photo_text=photo_text,
                         fmt=fmt)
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
        if _ko_has(t, ko) and en not in out:
            out.append(en)
        if len(out) >= limit:
            break
    return out


def _fallback_photo_queries(preset, exercise_ok, fmt=""):
    """v2.3.46 — 폴백 검색어 풀: 비운동 주제면 운동·헬스장 검색어를 빼고 정보성 검색어를 쓴다.

    v2.3.56 — 🚦 포맷 격리: moneycheck(머니체크 TV)는 자기 전용 풀만 쓰고,
      health 의 GENERIC_INFO_PHOTO_QUERIES(야채·영양제·약·병원·의사)를 절대 쓰지 않는다.
    """
    if curiosity_mod.is_curiosity_preset(preset):
        return list(curiosity_mod.PHOTO_POOL[:4]), list(curiosity_mod.PHOTO_POOL[4:])  # v2.3.50
    try:
        from . import formats as _fmts
        if _fmts.is_moneycheck(fmt):
            return (list(_fmts.MONEY_PHOTO_POOL[:4]),
                    list(_fmts.MONEY_PHOTO_POOL[4:]))       # v2.3.56 머니체크 전용 풀
    except Exception:
        pass
    preset_pool = list(PRESET_PHOTO_QUERIES.get(normalize_preset(preset)) or [])
    if exercise_ok is False:
        preset_pool = [q for q in preset_pool if not _query_looks_exercise(q)]
        return preset_pool, list(GENERIC_INFO_PHOTO_QUERIES)
    return preset_pool, list(GENERIC_PHOTO_QUERIES)


def queries_for_cut(text, base=None, preset="", strict_action=False, exercise_ok=None, fmt=""):
    """컷 하나에 쓸 검색어 후보 — 핵심 동작 전용 검색어 → 대사 핵심 어휘 → 문장 키워드 → 프리셋 → 일반 풀.

    v2.3.33 — '의자 스쿼트'·'허벅지'·'물 마시기'·'산책' 같은 핵심 동작·소재가 있으면
    일반 건강·아침식사 사진보다 그 동작 전용 검색어를 가장 먼저 쓴다.
    v2.3.35 — 자막 문장의 실제 동작·사물을 ACTION_QUERIES 전체에서 최대 3개까지 찾아 앞에 둔다.
    strict_action=True 면 동작 전용 검색어만 돌려준다(항목별 다른 사진 강제).
    v2.3.44 — '찌개 국물·나트륨' 같은 식습관·금융·생활 문장에 'exercise·workout·fitness'를 붙여
    자전거·운동 사진이 끼어들던 문제 수정: 대사 핵심 어휘(TOPIC_KO_EN)를 먼저 쓰고,
    운동 문장(동작 검색어·운동 용어·움직임 단어)에만 exercise 문구를 붙인다.
    v2.3.46 — exercise_ok=False(비운동 주제)면 exercise·workout·fitness 접미사와 운동 폴백
      검색어(프리셋 squat/gym·GENERIC fitness)를 붙이지 않는다(운동·헬스장 사진 차단).
    v2.3.56 — moneycheck(머니체크 TV)는 전용 금융 검색어·풀만 쓴다(health 운동·침대 검색어 0건).
    """
    out = []
    ex_topic_ok = True if exercise_ok is None else bool(exercise_ok)
    if curiosity_mod.is_curiosity_preset(preset):
        # v2.3.50 — 일상·도시 원리: 전용 검색어 풀 + 금지어 필터 (건강·운동·음식 검색어를 붙이지 않는다)
        return curiosity_mod.queries_for_cut(text, base=base, strict_action=strict_action)
    try:
        from . import formats as _fmts
        if _fmts.is_moneycheck(fmt):
            _mb = [q for q in (base or []) if not _fmts.is_health_only_query(q)]
            return _fmts.money_queries_for_cut(text, _mb)       # v2.3.56 머니체크 전용
    except Exception:
        pass

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out:
            out.append(q)

    acts = action_queries(text, limit=3)
    if acts:
        for bw in HEALTH_BRIGHT_WORDS:
            add(acts[0] + " " + bw)
        add(acts[0])
        if ex_topic_ok and "exercise" not in acts[0].lower():
            add(acts[0] + " exercise")
        for a in acts[1:]:
            add(a)
            add(a + " " + HEALTH_BRIGHT_WORDS[0])
    if strict_action and acts:
        return out
    exercise_text = bool(acts) or is_motion_text(text)
    # v2.3.44 — 대사 핵심 어휘(나트륨·찌개·소금·햄·연금·영수증…)를 문장 키워드보다 먼저
    for i, tq in enumerate(topic_queries(text, limit=3)):
        add(tq)
        if i == 0:
            for bw in HEALTH_BRIGHT_WORDS[:2]:
                add(tq + " " + bw)
    terms = sentence_terms(text)
    if terms:
        base_q = " ".join(terms[:2]) if len(terms) >= 2 else terms[0]
        ex_term = ex_topic_ok and (exercise_text or _is_exercise_query(base_q))
        # v2.3.32 — 건강영상은 밝게: 밝은 자연광·화이트·따뜻한 톤 검색어를 먼저 넣는다
        for bw in HEALTH_BRIGHT_WORDS:
            add(base_q + " " + bw)
        if len(terms) >= 2:
            add(" ".join(terms[:2]))
            if ex_term:
                add(" ".join(terms[:2]) + " exercise")
        elif ex_term:
            add(terms[0] + " exercise")
            add(terms[0] + " workout")
        add(terms[0] + (" fitness" if ex_term else " photo"))
    for q in (base or []):
        add(q)
    preset_pool, generic_pool = _fallback_photo_queries(preset, exercise_ok, fmt)
    for q in preset_pool:
        add(q)
    for q in generic_pool:
        add(q)
    if exercise_ok is False:
        out = [q for q in out if not _query_looks_exercise(q)]
    return out


def video_queries_for_cut(text, base=None, preset="", exercise_ok=None, fmt=""):
    """v2.3.35 — 자막 구간과 같은 주제의 Pixabay 영상 클립 검색어(밝은 톤 수식어 제외).

    자막의 핵심 동작·사물(예: 의자 스쿼트·물 마시기·혈압·산책)을 그대로 쿼리로 쓴다.
    'senior'가 붙은 쿼리는 뺀 형태도 함께 넣어 짧은 클립 풀을 넓힌다.
    v2.3.46 — exercise_ok=False(비운동 주제)면 운동 검색어를 뺀다.
    v2.3.50 — 일상·도시 원리 프리셋이면 전용 클립 검색어 풀(curiosity.video_queries_for_cut)로 간다.
    v2.3.56 — moneycheck 는 전용 금융 클립 검색어만 쓴다.
    """
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.video_queries_for_cut(text, base=base)
    try:
        from . import formats as _fmts
        if _fmts.is_moneycheck(fmt):
            _mb = [q for q in (base or []) if not _fmts.is_health_only_query(q)]
            return _fmts.money_video_queries_for_cut(text, _mb)
    except Exception:
        pass
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if not q or q in out:
            return
        low = q.lower()
        if "bright natural light" in low or "sunny white" in low or "warm daylight" in low:
            return
        out.append(q)

    for a in motion_video_queries(text, limit=3):
        add(a)
    for a in action_queries(text, limit=3):
        add(a)
        if "senior" in a.lower():
            add(re.sub(r"\bsenior\b", " ", a, flags=re.I))
    for tq in topic_queries(text, limit=2):
        add(tq)
    terms = sentence_terms(text)
    if terms:
        add(" ".join(terms[:2]) if len(terms) >= 2 else terms[0])
    if out:
        if exercise_ok is False:
            out = [q for q in out if not _query_looks_exercise(q)]
        if out:
            return out      # 자막 주제 전용 검색어가 있으면 일반 풀은 쓰지 않는다(엉뚱한 클립 방지)
    for q in (base or []):
        add(q)
    preset_pool, generic_pool = _fallback_photo_queries(preset, exercise_ok, fmt)
    for q in preset_pool:
        add(q)
    for q in generic_pool:
        add(q)
    if exercise_ok is False:
        out = [q for q in out if not _query_looks_exercise(q)]
    return out


# v2.3.90 — 제목 첫 조각이 이 말뿐이면 제목으로 쓰지 않고 다음 조각을 본다 ('1년 / 자' 방지)
_TITLE_SKIP_WORDS = frozenset((
    "자", "그럼", "그러면", "이제", "그래서", "그런데", "근데", "여기서", "잠깐", "다시",
    "먼저", "우선", "특히", "사실", "결국", "물론", "즉", "그러니까", "따라서", "하지만",
    "그렇다면", "그리고", "예를 들어", "보세요", "자 그럼", "여기서 잠깐",
))
# v2.3.90 — '첫째·둘째…' 같은 순서 표시는 감탄사와 달리 제목으로 그대로 살린다 (v2.3.33 계약)
_TITLE_ENUM_WORDS = frozenset((
    "첫째", "둘째", "셋째", "넷째", "다섯째", "여섯째", "일곱째",
    "첫 번째", "두 번째", "세 번째", "네 번째", "다섯 번째", "마지막", "마지막으로",
))


def _sentence_big(text, fallback=""):
    """문장에서 큰 핵심 숫자 — '10초', '6세트', '30일', '3배' 같은 값 우선."""
    m = re.search(r"\d[\d,\.]*\s*(?:시간|분|초|세트|회|일|주|개월|년|배|%|퍼센트|kg|cm)", str(text or ""))
    if m:
        return _s(re.sub(r"\s+", " ", m.group(0)), 12)
    return _s(fallback, 12) or "?"


def _sentence_title(text, fallback=""):
    """v2.3.90 — 문장 → 카드 제목. 천 단위 쉼표·어절 중간에서 끊지 않는다.

    예전: '2027년 4월부터 월 35만 9,000원을 받습니다' → 쉼표에서 잘려 '2027년 4월부터 월 35만 9'.
    또 '자, 1년과 10년으로…' → 첫 조각이 '자' 뿐이라 제목이 '자'가 됐다(콘택트시트 지적).
    """
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return _trim(fallback, 40) or ""
    protected = re.sub(r"(?<=\d),(?=\d{3})", "\u2024", t)
    raw_parts = re.split(r"[,;]|그리고|하지만|그런데|그래서", protected)
    parts = [p.replace("\u2024", ",").strip(" .!?~") for p in raw_parts]
    parts = [p for p in parts if p]
    pick = ""
    for p in parts:
        core = p.strip(" .!?~·")
        if core in _TITLE_SKIP_WORDS:
            continue
        if core in _TITLE_ENUM_WORDS:
            pick = p                       # 첫째·둘째·마지막으로 — 순서 표시는 그대로
            break
        if len(core) < 6 and not re.search(r"\d", core):
            continue
        pick = p
        break
    if not pick:
        pick = parts[0] if parts else t
    return _trim(pick, 40) or _trim(t, 40) or _trim(fallback, 40)


def _sentence_photo_slide(sl, text, preset="", exercise_ok=None):
    """도표 장면의 중간 컷 — 대본 문장에서 뽑은 큰 숫자·한 줄을 실사 사진 위에 얹는다."""
    sl = sl if isinstance(sl, dict) else {}
    qs = queries_for_cut(text, [sl.get("query") or ""] if sl.get("type") in PHOTO_TYPES else [],
                         preset, exercise_ok=exercise_ok)
    return {"type": "photo",
            "big": _sentence_big(text, sl.get("number") or sl.get("big") or sl.get("title") or "?"),
            "title": _sentence_title(text, sl.get("title") or sl.get("label") or ""),
            "sub": _trim(sl.get("title") or sl.get("label") or "", 40),
            "query": qs[0] if qs else "", "_queries": qs,
            "theme": sl.get("theme") or "dark", "_variant": 1}


def _blank_break_slide(text, theme="", big=""):
    """v2.3.56 — 사진을 못 구한 photo 컷이 빈 카드(백지)가 되지 않게 글자 카드로 바꾼다."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return {"type": "hook", "big": _sentence_big(t, big or "?"),
            "title": _sentence_title(t, ""), "sub": "",
            "theme": theme or "ivory"}


# v2.3.58 — 무료 스톡 0% 모드: 사진 없이 대본 문장만으로 만드는 '핵심 문구 카드'
_KEY_CARD_NUM_RE = re.compile(
    r"\d[\d,\.]*\s*(?:시간|분|초|세트|회|일|주|개월|년|배|%|퍼센트|kg|cm|mm|m|미터|가닥|층|명|개|대|번|쪽|kN|톤|bar)")


def key_card_slide(text="", theme="", big=""):
    """v2.3.58 — 무료 스톡 0% 모드의 핵심 문구 카드 (사진 없음 · 0원 · Pillow).

    대본 컷 문장에 숫자(예: '8가닥' · '45m' · '3초')가 있으면 그 숫자를 큰 강조 숫자로,
    없으면 문장의 첫 구절을 제목으로 뽑아 깔끔한 카드로 만든다.
    type="photo" + photo 없음 → draw_slide 가 그라데이션 배경 카드(_draw_photo)로 그린다.
    """
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    m = _KEY_CARD_NUM_RE.search(t)
    num = _s(m.group(0), 12) if m else _s(big, 12)
    if num in ("?", "·"):
        num = ""
    title = _sentence_title(t, "") or _trim(t, 40) or "핵심"
    return {"type": "photo", "big": num, "title": title, "sub": "",
            "theme": theme or "dark", "photo": "", "_key_card": True}


_BOARD_PHOTO_KEYS = ("photo", "photo_url", "photo_id", "photo_title", "photo_creator",
                     "photo_license", "photo_source", "photo_page", "photo_tags", "photo_query")


def strip_board_photos(board):
    """v2.3.58 — 보드(도표.json) 슬라이드에 붙어 있던 무료 스톡 사진 지정을 모두 지운다.

    원본은 건드리지 않고 복사본을 돌려준다 (무료 스톡 0% 재조립에서 이전 편 스톡 사진이
    다시 섞이지 않게).
    """
    if not isinstance(board, dict):
        return {}
    out = dict(board)
    slides = []
    for sl in (board.get("slides") or []):
        if not isinstance(sl, dict):
            slides.append(sl)
            continue
        d = dict(sl)
        for k in _BOARD_PHOTO_KEYS:
            d.pop(k, None)
        slides.append(d)
    out["slides"] = slides
    out.pop("photoStats", None)
    return out


def variant_slide(sl, part, total=1, text="", preset="", exercise_ok=None):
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
        qs = queries_for_cut(text, [sl.get("query") or ""], preset, exercise_ok=exercise_ok)
        return {"type": "photo",
                "big": _sentence_big(text, sl.get("number") or sl.get("big") or ""),
                "title": _sentence_title(text, sl.get("title") or sl.get("label") or ""),
                "sub": _trim(sl.get("sub") or sl.get("label") or "", 40),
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
                    max_pages=2, used_records=None, allow_reuse=False, strict=True,
                    aux_queries=None, match_text=None, exercise_ok=None, curio=None):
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
    v2.3.39 — 자막↔화면 일치 강화:
      · 일반 태그(senior·person·home·room)만 맞는 후보는 통과하지 않는다(구체 핵심어 1개 이상).
      · 임계치 미달 시 aux_queries(구체 동의어·보조 검색어)로 1회 재검색 (rescued=True 로 표시).
      · match_text(대사 문장)를 주면 그 문장의 구체 핵심어도 함께 본다.
    """
    from . import pixabay as _pb
    dl = downloader or download_photo
    used_ids = used_ids if used_ids is not None else set()
    used_records = used_records if used_records is not None else {}
    per_page = max(3, int(per_page or 12))
    pages = max(1, int(max_pages or 2))
    match_q = str(match_query or (queries[0] if queries else ""))
    aux = [str(a).strip() for a in (aux_queries or []) if str(a or "").strip()]
    aux_set = set(aux)
    qlist = [str(q) for q in (queries or [])]
    for a in aux[:int(LOW_MATCH_RETRY)] if LOW_MATCH_RETRY else []:
        if a not in qlist:
            qlist.append(a)
    if exercise_ok is False:
        # v2.3.46 — 비운동 주제: 운동·헬스장 검색어로는 아예 찾지 않는다
        qlist = [q for q in qlist if not _query_looks_exercise(q)]
        if not qlist:
            return None
        if match_q not in qlist:
            match_q = qlist[0]
    # v2.3.50 — 일상·도시 원리: 금지어(영양제·캡슐·병원·운동·음식…)가 든 검색어는 쓰지 않는다
    _rel_fn = _subtitle_relevance
    _min_luma = HEALTH_BRIGHT_MIN
    _good_luma = HEALTH_BRIGHT_GOOD
    _first_min = FIRST_FRAME_MIN
    _first_good = 200.0
    _first_pen = 0.5
    if curio is not None:
        qlist = [q for q in qlist if not curio.is_blocked_query(q)]
        if not qlist:
            return None
        if match_q not in qlist:
            match_q = qlist[0]
        _rel_fn = curio.subtitle_relevance
        _min_luma = curio.BRIGHT_MIN
        _good_luma = curio.BRIGHT_GOOD
        _first_min = curio.FIRST_MIN
        _first_good = curio.FIRST_GOOD
        _first_pen = 0.4

    def _rel(cand, q=""):
        r1 = _rel_fn(match_q, cand, match_text)
        if q and q != match_q:
            r2 = _rel_fn(q, cand, match_text)
            if r1 is None:
                r1 = r2
            elif r2 is not None and r2 > r1:
                r1 = r2
        return r1

    def _used_flag(cand):
        u = str(cand.get("url") or "")
        cid = str(cand.get("id") or "")
        if not u:
            return True, u, cid
        nu = u.split("?")[0].split("#")[0].strip().lower()
        return bool(u in used_urls or nu in used_urls or (cid and cid in used_ids)), u, cid

    def _mark_used(rec):
        u = str(rec.get("url") or "")
        used_urls.add(u)
        if u:
            used_urls.add(u.split("?")[0].split("#")[0].strip().lower())
        if rec.get("id") is not None and str(rec.get("id")) != "":
            used_ids.add(str(rec.get("id")))

    def _pen(cand, q):
        p = _topic_penalty(cand, q, match_text, exercise_ok=exercise_ok)
        if curio is not None:
            p = max(p, curio.penalty(cand, q, match_text))
        return p

    def _offtopic(cand, q):
        if curio is not None:
            return curio.is_offtopic(cand, q)
        return _is_offtopic(cand, q)

    if best_bright:
        # v2.3.44 — 첫 컷(첫 프레임): 전에는 '밝기'만 보고 골라 엉뚱한 사진(자전거·웃는 얼굴)이 나왔다.
        #   이제 '진짜 대사와 맞는 사진(SUBTITLE_MATCH_MIN 이상)' 중에서 가장 밝고 화사한 것을 고른다.
        best = None          # (score, rec)
        trial = 0
        for strict_pass in ((True, False) if strict else (False,)):
            for q in qlist:
                for page in range(1, pages + 1):
                    key = (str(q), page, per_page)
                    if key not in cache:
                        cache[key] = _search_page(searcher, q, s, per_page, page)
                    for cand in cache[key]:
                        if not isinstance(cand, dict) or trial >= 6:
                            continue
                        is_used, u, cid = _used_flag(cand)
                        if is_used:
                            continue
                        if _offtopic(cand, q) or _is_dark_first_frame(cand):
                            continue
                        if _pen(cand, q) >= 3:
                            continue
                        rel = _rel(cand, q)
                        if strict_pass and rel is not None and rel < SUBTITLE_MATCH_MIN:
                            continue
                        if (not strict_pass) and rel is not None and rel <= 0.0:
                            continue
                        dest = os.path.join(pdir, "first_%s_%d.jpg" % (tag, trial))
                        try:
                            dl(u, dest)
                        except Exception:
                            continue
                        trial += 1
                        lv = _pb.image_luma(dest)
                        if lv is not None and lv < _first_min:
                            try:
                                os.remove(dest)
                            except Exception:
                                pass
                            continue
                        rec = dict(cand, path=dest, brightness=lv, tone=_photo_tone_score(dest),
                                   query=q, tags=_s(cand.get("tags") or "", 300),
                                   relevance=rel, match_ok=(rel is None or rel >= SUBTITLE_MATCH_MIN),
                                   reused=False, rescued=bool(q in aux_set))
                        score = float(rel if rel is not None else _first_pen) * 2.0 \
                            + min(255.0, float(lv or 0)) / 255.0
                        if best is None or score > best[0]:
                            if best is not None:
                                try:
                                    os.remove(best[1].get("path"))
                                except Exception:
                                    pass
                            best = (score, rec)
                        else:
                            try:
                                os.remove(dest)
                            except Exception:
                                pass
                        if (best is not None and (best[1].get("relevance") or 0) >= 0.5
                                and (best[1].get("brightness") or 0) >= _first_good):
                            break
                    if trial >= 6 or (best is not None and (best[1].get("relevance") or 0) >= 0.5
                                      and (best[1].get("brightness") or 0) >= _first_good):
                        break
                if trial >= 6 or (best is not None and (best[1].get("relevance") or 0) >= 0.5
                                  and (best[1].get("brightness") or 0) >= _first_good):
                    break
            if best is not None:
                break
        if best is not None:
            _mark_used(best[1])
            return best[1]
        return None

    # v2.3.44 — 3단계: ① 대사 일치(임계치 이상) → ② 태그가 조금이라도 겹침 → ③ 최후엔 일반 태그 사진
    passes = [(True, False), (False, False), (False, True)] if strict else [(False, False), (False, True)]
    best_used = None
    for strict_pass, last_resort in passes:
        fallback = None
        tries = 0
        for q in qlist:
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
                    if _offtopic(cand, q):
                        continue
                    if _pen(cand, q) >= 3:
                        continue                  # v2.3.44 — 스포츠·자전거·스킨케어 등 엉뚱한 태그 제외
                    rel = _rel(cand, q)
                    matched = (rel is None) or (rel >= SUBTITLE_MATCH_MIN)
                    if strict_pass and not matched:
                        continue
                    if (not strict_pass) and (not last_resort) and rel is not None and rel <= 0.0:
                        continue                  # v2.3.44 — 완화 패스에서도 태그 겹침 0 은 먼저 피한다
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
                    if lv is not None and lv < _min_luma:
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
                        continue
                    rec = dict(cand, path=dest, brightness=lv,
                               tone=_photo_tone_score(dest), query=q,
                               tags=_s(cand.get("tags") or "", 300),
                               relevance=rel, match_ok=matched, reused=False,
                               rescued=bool(q in aux_set))
                    if lv is None or lv >= _good_luma:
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
                    match_ok=(rel is None or rel >= SUBTITLE_MATCH_MIN), reused=True,
                    rescued=bool(q in aux_set))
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


# ================================================================== v2.3.65 — 장면 그림 우선(image-led) + 콜아웃
# 성재님 2026-12-28 — 엘리베이터 5:11(v2.3.61) 콘택트시트 12칸 중 11칸이 똑같은 남색/크림 글자 카드.
#   `"같은사진이 너무반복돼"` · `"신비한건축처럼 만들어봐"`
#   → no_stock curiosity 에서 AI 3D 단면 그림이 있을 때의 기본 화면을 **그림 1장 = 1컷**으로 바꾼다.
CALLOUT_X = 110
CALLOUT_Y = 100


def render_callout_png(big="", title="", path="", w=W, h=H, accent=(255, 204, 64)):
    """v2.3.65 — AI 3D 그림 위 '짧은 콜아웃 배지' (1920×1080 투명 PNG · 0원 Pillow).

    상단 왼쪽(채널 배지 아래 · 하단 자막과 안 겹침)에 큰 강조 숫자/키워드와 짧은 한 줄을
    남색 반투명 둥근 판 위에 굵게 얹는다 — 전체 화면 글자 카드를 대신하는 캡션.
    반환: (path, {x, y, w, h})
    """
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    big = re.sub(r"\s+", " ", str(big or "")).strip()[:14]
    if big in ("?", "·", "-"):
        big = ""
    title = re.sub(r"\s+", " ", str(title or "")).strip()[:26]
    if not big and not title:
        Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(path, "PNG")
        return path, {"x": 0, "y": 0, "w": 8, "h": 8}
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    probe = _probe()
    max_w = int(w * 0.72)

    def _fit_size(text, size, min_size=24):
        f = _font(size, True)
        while f is not None and probe is not None and probe.textlength(text, font=f) > max_w \
                and size > min_size:
            size -= 4
            f = _font(size, True)
        return f, size

    f_big, _sb = _fit_size(big, 92) if big else (None, 0)
    f_title, _st = _fit_size(title, 54) if title else (None, 0)
    tb = int(probe.textlength(big, font=f_big)) if (probe is not None and big and f_big) else 0
    tt = int(probe.textlength(title, font=f_title)) if (probe is not None and title and f_title) else 0
    asc_b = sum(f_big.getmetrics()) if f_big else 0
    asc_t = sum(f_title.getmetrics()) if f_title else 0
    pad_x, pad_y, gap = 40, 24, 10
    bw = int(max(tb, tt) + pad_x * 2 + 20)
    bh = int(pad_y * 2 + (asc_b if big else 0) + (gap if (big and title) else 0) + (asc_t if title else 0))
    x0, y0 = int(CALLOUT_X), int(CALLOUT_Y)
    acc = tuple(int(c) for c in (accent or (255, 204, 64))[:3])
    d.rounded_rectangle([x0 + 3, y0 + 5, x0 + bw + 3, y0 + bh + 5], radius=26, fill=(0, 0, 0, 70))
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=26, fill=(12, 20, 34, 210),
                        outline=(255, 196, 64, 235), width=4)
    d.rounded_rectangle([x0 + 14, y0 + 16, x0 + 24, y0 + bh - 16], radius=5, fill=acc + (255,))
    tx = x0 + pad_x + 14
    y = y0 + pad_y
    if big and f_big is not None:
        d.text((tx, y), big, font=f_big, fill=acc + (255,), stroke_width=5,
               stroke_fill=(8, 12, 20, 255))
        y += asc_b + gap
    if title and f_title is not None:
        d.text((tx, y), title, font=f_title, fill=(255, 255, 255, 255), stroke_width=3,
               stroke_fill=(8, 12, 20, 255))
    im.save(path, "PNG")
    return path, {"x": x0, "y": y0, "w": bw, "h": bh}


def _is_ai_cut_spec(spec):
    """v2.3.65 — 이 컷의 슬라이드가 AI 설명 그림(파일 있음)인가."""
    slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
    return bool(spec.get("kind") == "photo" and slv.get("ai_explain") and slv.get("photo")
                and os.path.isfile(str(slv.get("photo"))))


def _curiosity_image_led(plan_specs):
    """v2.3.65 — no_stock curiosity: AI 그림 1장 = 1컷(장면 그림 우선)으로 묶는다.

    · AI 설명 그림이 있는 장면: 그림마다 컷 1개 — 그 그림이 덮는 문장 구간 전체를 덮고,
      그 구간의 문장들은 그림 위 '콜아웃 배지'(`_callouts`)로 얹는다. 글자 카드 컷 0.
    · AI 그림이 없는 장면: 장면 전체를 1장짜리 챕터/하이라이트 카드 1컷으로 묶는다(≤15%).
    반환: (new_plan_specs, report)
    """
    out = []
    report = {"enabled": True, "imageCuts": 0, "cardCuts": 0, "callouts": 0,
              "mergedCuts": 0, "scenes": len(plan_specs or []), "cardRatio": 0.0, "cuts": 0}
    for specs in plan_specs or []:
        specs = list(specs or [])
        if not specs:
            out.append([])
            continue
        scene_out = []                      # 장면 하나 → 접은 컷 목록(1~k개 · scene_plan 과 1:1)
        anchors = [j for j, sp in enumerate(specs) if _is_ai_cut_spec(sp)]
        if not anchors:
            grp = specs
            base = dict(grp[0])
            s0 = grp[0].get("seg") or {}
            s1 = grp[-1].get("seg") or {}
            total = round(sum(float((g.get("seg") or {}).get("seg") or 0.0) for g in grp), 3)
            txt = " ".join(str(g.get("text") or "") for g in grp).strip()
            base["seg"] = {"index": 0, "start": s0.get("start", 0.0), "end": s1.get("end", total),
                           "seg": total, "text": txt}
            base["text"] = txt
            base["slide"] = dict(base.get("slide") or {})
            base["_callouts"] = []
            base["_image_led"] = True
            base["_ai_orig_idx"] = None
            scene_out.append(base)
            report["cardCuts"] += 1
            report["mergedCuts"] += max(0, len(grp) - 1)
            out.append(scene_out)
            continue
        starts = [0] + list(anchors[1:])       # 첫 그림이 0번이 아니면 장면 앞머리도 첫 그림이 덮는다
        for k, a in enumerate(anchors):
            g0 = starts[k]
            g1 = anchors[k + 1] if k + 1 < len(anchors) else len(specs)
            grp = specs[g0:g1]
            if not grp:
                continue
            aidx = max(0, min(len(grp) - 1, a - g0))
            base = dict(grp[aidx])
            base["slide"] = dict(base.get("slide") or {})
            seg_start = float((grp[0].get("seg") or {}).get("start") or 0.0)
            seg_end = float((grp[-1].get("seg") or {}).get("end") or 0.0)
            total = round(sum(float((g.get("seg") or {}).get("seg") or 0.0) for g in grp), 3)
            callouts = []
            for g in grp:
                gs = g.get("seg") or {}
                st = max(0.0, round(float(gs.get("start") or 0.0) - seg_start, 3))
                en = max(st + 0.05, round(float(gs.get("end") or st + 1.0) - seg_start, 3))
                gsl = g.get("slide") if isinstance(g.get("slide"), dict) else {}
                txt = str(g.get("text") or "")
                # v2.3.66 — 콜아웃 문구는 반드시 이 문장의 실제 대사에서 온 것만(대사에 없는 숫자·단어 금지)
                ntx = motion_gfx_mod.norm_text(txt)
                big = str(gsl.get("big") or gsl.get("number") or "").strip()
                if big in ("?", "·", "-"):
                    big = ""
                if big and ntx and motion_gfx_mod.norm_text(big) not in ntx:
                    big = ""
                if not big:
                    m = _KEY_CARD_NUM_RE.search(txt)
                    big = m.group(0) if m else ""
                # v2.3.76 — '4도' 가 대사 '4도어' 의 앞부분일 뿐이면 낱말 전체로 / 길면 버린다
                big = whole_word_at(txt, big, 14)
                title = str(gsl.get("title") or gsl.get("label") or "").strip()
                if title and ntx and motion_gfx_mod.norm_text(title) not in ntx:
                    title = _sentence_title(txt, "")
                title = title or _sentence_title(txt, "")
                if not (big or title):
                    continue
                callouts.append({"start": st, "end": en, "big": _s(big, 14),
                                 "title": _s(title, 26), "text": txt[:80]})
            txt = " ".join(str(g.get("text") or "") for g in grp).strip()
            base["seg"] = {"index": 0, "start": seg_start, "end": seg_end, "seg": total, "text": txt}
            base["text"] = txt
            base["_callouts"] = callouts
            base["_image_led"] = True
            try:
                base["_ai_orig_idx"] = int(base.get("_seg_idx"))
            except Exception:
                base["_ai_orig_idx"] = None
            scene_out.append(base)
            report["imageCuts"] += 1
            report["callouts"] += len(callouts)
            report["mergedCuts"] += max(0, len(grp) - 1)
        out.append(scene_out)
    total_cuts = max(1, sum(len(x) for x in out))
    report["cuts"] = int(sum(len(x) for x in out))
    report["cardRatio"] = round(report["cardCuts"] / float(total_cuts), 3)
    return out, report



# ================================================================== v2.3.73 — 연속 유사 구도 자동 수리 (0원)
# 성재님 2026-12-29 — v2.3.72 승용차 편(25장면 · AI 그림 18컷 + 0원 도면 7컷 · 381초)이 엄격 품질 게이트
#   "연속 유사 구도(같은 앵글) 2컷 — 컷 4, 7, 10, 13, 16, 18, 21, 24" 로 업로드 차단(37분 소모).
#   · AI 그림 18컷은 8앵글 로테이션을 그대로 탔고 이웃한 컷의 앵글 id 도 서로 달랐지만,
#     0원 도면 7컷을 건너뛴 자리(컷 2↔4 · 5↔7 · 8↔10 …)에서 이웃한 AI 그림 끼리 지각 해시
#     (dHash ≤ 8 · aHash ≤ 2)가 같다고 판정됐다 — 앵글 순서쌍 (low_front→joint_closeup),
#     (ground_section→top_down), (force_view→human_scale), (contrast→street_wide) 가 규칙적으로 반복.
#   → 문지기 기준은 느슨하게 풀지 않는다. 대신 렌더 조립 전(plan_specs 확정 직후)에 게이트와 **같은**
#     strict_visual_report 를 먼저 돌려, 걸리는 컷을 0원으로 바꿔 다시 검사하는 루프를 둔다:
#       ① 0원 재구도 — 배율·초점을 바꾼 크롭으로 다른 화면 구성의 새 그림 파일을 만든다
#          (가로 뒤집기는 aHash 가 그대로라 소용없다 — 평균 해시는 좌우 대칭에 둔감)
#       ② 그래도 이웃과 같으면 0원 도면·시각화 그래픽(narration_motion.graphic_slide)으로 교체
SIMILAR_REPAIR_ROUNDS = 6
_REFRAME_PLAN = ((1.26, 0.5, 0.5), (1.34, 0.38, 0.42), (1.42, 0.62, 0.58),
                 (1.32, 0.3, 0.62), (1.48, 0.68, 0.34), (1.56, 0.5, 0.5))


def _plan_visual_records(plan_specs):
    """plan_specs → strict_visual_report 가 읽는 것과 같은 모양의 컷 기록(렌더 전 점검용)."""
    rows = []
    cno = 0
    for i, specs in enumerate(plan_specs or []):
        for spec in specs:
            cno += 1
            slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
            p = str(slv.get("photo") or "")
            is_photo = bool(spec.get("kind") == "photo" and p and os.path.isfile(p))
            is_ai = bool(is_photo and slv.get("ai_explain"))
            is_graph = bool(not is_ai and (spec.get("_narration_graphic") or slv.get("narration_graphic")))
            seg = spec.get("seg") if isinstance(spec.get("seg"), dict) else {}
            try:
                dur = float(seg.get("seg") or 1.0)
            except Exception:
                dur = 1.0
            rec = {"cut_no": cno, "scene": i, "text": str(spec.get("text") or ""), "seg": dur,
                   "kind": "photo" if is_photo else "diagram", "photo": is_photo,
                   "ai_explain": is_ai, "asset_kind": "ai_explain" if is_ai else "",
                   "photo_path": p if is_photo else "",
                   "ai_shot": str(slv.get("ai_shot") or "") if is_ai else ""}
            if is_graph:
                rec.update({"narration_graphic": True, "graphic_path": p,
                            "graphic_kind": str(slv.get("graphic_kind") or "")})
            rows.append(rec)
    return rows


def reframe_picture(src, dst, variant=0):
    """v2.3.73 — 0원 재구도: 배율·초점을 바꾼 크롭으로 '다른 화면 구성'의 그림을 새로 저장.

    원본은 그대로 두고 새 파일(dst)을 만든다. 가로 뒤집기는 aHash 가 그대로라 쓰지 않는다.
    반환: {"ok", "path", "zoom", "focus", "box"} | {"ok": False, "error"}
    """
    try:
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert("RGB")
            w, h = im.size
            if w < 16 or h < 16:
                return {"ok": False, "error": "small"}
            z, fx, fy = _REFRAME_PLAN[int(variant or 0) % len(_REFRAME_PLAN)]
            cw, ch = max(8, int(w / z)), max(8, int(h / z))
            x0 = int(round(max(0, min(w - cw, (w - cw) * fx))))
            y0 = int(round(max(0, min(h - ch, (h - ch) * fy))))
            out = im.crop((x0, y0, x0 + cw, y0 + ch)).resize((w, h), Image.LANCZOS)
            ensure_dir(os.path.dirname(os.path.abspath(dst)))
            out.save(dst, "JPEG", quality=92)
        return {"ok": True, "path": dst, "zoom": z, "focus": [fx, fy],
                "box": [x0, y0, x0 + cw, y0 + ch]}
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:120]}


def repair_similar_shots(plan_specs, folder, topic="", log=print, graphic_report=None):
    """v2.3.73 — 렌더 조립 전 연속 유사 구도 자동 수리 루프(0원 · 문지기 기준 그대로).

    strict_visual_report 로 지금 plan_specs 를 먼저 검사해 '연속 유사 구도'에 걸린 뒤 컷을
    ① 0원 재구도 크롭 → ② 0원 도면·시각화 그래픽 순으로 바꿔 교체하고 다시 검사한다.
    다른 컷(도면 그래픽 제외)과 지각 해시가 겹치지 않는 후보만 채택한다.
    반환: {"enabled", "rounds", "reframed": [...], "toGraphic": [...], "unresolved": [...],
           "before": {...}, "after": {...}, "line"}
    """
    rep = {"enabled": False, "rounds": 0, "reframed": [], "toGraphic": [],
           "unresolved": [], "before": None, "after": None, "line": ""}
    try:
        from . import quality_guard as qg
    except Exception:
        return rep
    specs_by_cut = {}
    cno = 0
    for i, specs in enumerate(plan_specs or []):
        for spec in specs:
            cno += 1
            specs_by_cut[cno] = spec
    n_scenes = len([s for s in (plan_specs or []) if s])
    reframe_dir = ensure_dir(os.path.join(folder, "ai_explain", "reframe"))
    gdir = ensure_dir(os.path.join(folder, "graphics"))

    def _report():
        return qg.strict_visual_report(_plan_visual_records(plan_specs), scene_count=n_scenes)

    def _distinct(path, skip_cut):
        """새 그림이 다른 그림(도면 제외)과 지각적으로 다르고 빈 그림이 아닌가."""
        info = qg.perceptual_info(path)
        if not info or info.get("flat"):
            return False
        for r in _plan_visual_records(plan_specs):
            if int(r.get("cut_no") or 0) == int(skip_cut):
                continue
            if r.get("narration_graphic") or not r.get("photo_path"):
                continue
            oi = qg.perceptual_info(str(r.get("photo_path")))
            if oi and not oi.get("flat") and qg.perceptual_same(info, oi):
                return False
        return True

    before = _report()
    rep["before"] = before
    rep["enabled"] = True
    if not (before.get("similarPairs") or []):
        rep["after"] = before
        rep["line"] = "연속 유사 구도 자동 수리: 걸린 컷 0 (그대로 진행)"
        return rep
    for rnd in range(int(SIMILAR_REPAIR_ROUNDS)):
        cur = _report()
        pairs = list(cur.get("similarPairs") or [])
        if not pairs:
            break
        rep["rounds"] = rnd + 1
        did = False
        for pair in pairs[:12]:
            cut = int(pair.get("cut") or 0)
            spec = specs_by_cut.get(cut)
            if not isinstance(spec, dict):
                continue
            slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
            p = str(slv.get("photo") or "")
            if not p or not os.path.isfile(p):
                continue
            how = str(pair.get("how") or "")
            done_this = False
            for k in range(len(_REFRAME_PLAN)):
                dst = os.path.join(reframe_dir, "cut_%03d_r%d.jpg" % (cut, k + 1))
                res = reframe_picture(p, dst, variant=k)
                if not res.get("ok"):
                    continue
                if not _distinct(dst, cut):
                    continue
                base_shot = str(slv.get("ai_shot") or "")
                slv["ai_shot_base"] = base_shot
                slv["ai_shot"] = ((base_shot + "_r%d" % (k + 1)) if base_shot
                                  else ("reframe_r%d" % (k + 1)))
                slv["ai_reframe"] = {"from": os.path.basename(p), "to": os.path.basename(dst),
                                     "zoom": res.get("zoom"), "focus": res.get("focus"),
                                     "round": rnd + 1}
                slv["photo"] = dst
                rep["reframed"].append({"cut": cut, "from": os.path.basename(p),
                                        "to": os.path.basename(dst), "shot": slv["ai_shot"],
                                        "zoom": res.get("zoom"), "how": how})
                try:
                    log("유사 구도 자동 수리 %d회차: 컷 %d (%s) → 0원 재구도 크롭 %.2f× · 앵글 %s"
                        % (rnd + 1, cut, how or "?", float(res.get("zoom") or 0.0),
                           slv["ai_shot"]))
                except Exception:
                    pass
                done_this, did = True, True
                break
            if done_this:
                continue
            gp = os.path.join(gdir, "repair_%03d.png" % cut)
            try:
                gsl = narration_motion_mod.graphic_slide(spec.get("text") or "", gp,
                                                         topic=str(topic or ""), variant=cut + rnd)
                spec["slide"] = gsl
                spec["_narration_graphic"] = True
                spec["kind"] = "diagram"
                rep["toGraphic"].append({"cut": cut, "graphic": os.path.basename(gp), "how": how})
                if isinstance(graphic_report, dict):
                    graphic_report["enabled"] = True
                    graphic_report["rendered"] = int(graphic_report.get("rendered") or 0) + 1
                    gk = str(gsl.get("graphic_kind") or "")
                    if gk:
                        kinds = graphic_report.get("kinds")
                        if not isinstance(kinds, dict):
                            kinds = {}
                            graphic_report["kinds"] = kinds
                        kinds[gk] = int(kinds.get(gk) or 0) + 1
                try:
                    log("유사 구도 자동 수리 %d회차: 컷 %d (%s) → 0원 도면 그래픽으로 교체 (%s)"
                        % (rnd + 1, cut, how or "?", str(gsl.get("graphic_kind") or "")))
                except Exception:
                    pass
                did = True
            except Exception as ex:
                try:
                    log("유사 구도 수리: 컷 %d 를 도면 그래픽으로 바꾸지 못했습니다: %s" % (cut, str(ex)[:80]))
                except Exception:
                    pass
        if not did:
            break
    after = _report()
    rep["after"] = after
    rep["unresolved"] = list(after.get("similarPairs") or [])
    rep["line"] = ("연속 유사 구도 자동 수리: %d회차 · 재구도 %d컷 · 도면 교체 %d컷 · 남은 유사 %d쌍"
                   % (int(rep.get("rounds") or 0), len(rep["reframed"]), len(rep["toGraphic"]),
                      len(rep["unresolved"])))
    return rep


# ================================================================== v2.3.90 — 머니체크 TV 실사 우선 배분
#   성재님 2027-01-02 `"영상사진이 너무반복된다."` — 무료 스톡 0% 로 179컷을 큰 글씨 카드로 채웠다.
#   → 키워드 10~15개로 실사 30~50장을 모아 한 장씩 배정(한 편 중복 0 · 연속 같은 사진 0),
#     나머지 컷은 막대·꺾은선·체크리스트 도표로 채운다(실사 60% · 도표 30% · 글자 카드 10% ).
def _sentence_chart_slide(text, theme="ivory", fallback_title="", layout="checklist"):
    """v2.3.90 — 머니체크 컷 하나를 문장 구절로 만든 체크리스트 도표로 (단순 글자 카드 대체).

    v2.3.92 — layout="summary"(번호 목록) · "timeline"(단계 흐름도) 로 같은 문장을 다른 구도의
    도표로 그릴 수 있다(연속 같은 레이아웃 편중 방지 · 신비한 건축사전 톤의 다양한 도해).
    """
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return None
    title = _sentence_title(t, fallback_title) or "확인할 것"
    prot = re.sub(r"(?<=\d),(?=\d{3})", "\u2024", t).replace("\u2024", ",")
    parts = re.split(r"[,.;]|그리고|하지만|그런데|그래서|및", prot)
    items = []
    for p in parts:
        c = _trim(p, 26)
        if c and len(c) >= 4 and c not in items:
            items.append(c)
        if len(items) >= 4:
            break
    if len(items) < 2:
        words = [w for w in t.split() if w]
        half = max(1, len(words) // 2)
        items = [_trim(" ".join(words[:half]), 26), _trim(" ".join(words[half:]), 26)]
    items = [x for x in items if x][:4]
    if len(items) < 2:
        return None
    lay = str(layout or "checklist").strip().lower()
    if lay == "summary":
        return {"type": "summary", "title": _trim(title, 24), "items": items,
                "theme": theme or "ivory", "_sentence_chart": True}
    if lay == "timeline":
        steps = [{"label": _trim(it, 12), "text": _trim(it, 40)} for it in items[:3]]
        return {"type": "timeline", "title": _trim(title, 24), "steps": steps,
                "theme": theme or "ivory", "_sentence_chart": True}
    return {"type": "checklist", "title": _trim(title, 24), "items": items,
            "theme": theme or "ivory", "_sentence_chart": True}


def _money_keyword_score(keyword, text):
    """풀 사진의 키워드가 이 컷 대사의 금융 낱말과 겹치는가(같은 말 1개당 1점)."""
    try:
        from . import formats as _fmts
        qs = _fmts.money_topic_queries(str(text or ""), limit=3)
    except Exception:
        qs = []
    if not qs:
        return 0
    toks = set()
    for q in qs:
        toks |= set(re.findall(r"[a-z]{3,}", str(q or "").lower()))
    kt = set(re.findall(r"[a-z]{3,}", str(keyword or "").lower()))
    return len(toks & kt)


def _money_pick_index(pool, used, prev, text=""):
    """실사 풀에서 아직 안 쓴 사진 하나 — 대사 단서가 맞는 키워드 우선 · 연속 같은 사진 금지.

    v2.3.91 — 한 번 쓴 사진은 다시 쓰지 않는다. 풀이 바닥이면 -1 을 돌려주고 부르는 쪽이
    그 컷을 문장 체크리스트 도표로 바꾼다(2027-01-02 기초연금 편: 풀 32장으로 49컷을 채우느라
    핑크 돼지저금통이 1번·9번 컷에 두 번 나왔다).
    v2.3.93 — 쇼핑카트·트롤리·슈퍼마켓 사진은 감점(SHOPPING_PENALTY) → 병원비 주제에서
    유로화 동전 쇼핑카트가 1번 컷·썸네일이 되던 일을 막는다(다른 사진을 다 쓴 뒤에만 쓰인다).
    """
    n = len(pool or [])
    if not n:
        return -1
    try:
        from . import photo_pool as _pool_mod2
        _shop_fn = _pool_mod2._shopping_scene
        _shop_pen = float(_pool_mod2.SHOPPING_PENALTY)
    except Exception:
        _shop_fn = None
        _shop_pen = 0.0
    best_i, best_s = -1, -1e9
    for i, ph in enumerate(pool):
        if used.get(i) or i == prev:
            continue
        sc = float(_money_keyword_score(ph.get("keyword") or ph.get("query") or "", text))
        if _shop_fn is not None and _shop_fn(ph):
            sc -= _shop_pen
        if sc > best_s:
            best_i, best_s = i, sc
    return best_i


def _money_merge_pool(res, res2):
    """v2.3.91 — 2차 수집 결과를 1차 풀에 합친다(사진·키워드·통계)."""
    photos = list((res or {}).get("photos") or [])
    more = list((res2 or {}).get("photos") or [])
    photos.extend(more)
    st = dict((res or {}).get("stats") or {})
    st2 = dict((res2 or {}).get("stats") or {})
    rej = dict(st.get("rejected") or {})
    for k, v in (st2.get("rejected") or {}).items():
        rej[k] = int(rej.get(k) or 0) + int(v or 0)
    for k in ("searched", "candidates", "downloaded", "accepted"):
        st[k] = int(st.get(k) or 0) + int(st2.get(k) or 0)
    pk = dict(st.get("perKeyword") or {})
    pk.update(st2.get("perKeyword") or {})
    st.update({"rejected": rej, "perKeyword": pk, "keywords": len(set(
        list((res or {}).get("keywords") or []) + list((res2 or {}).get("keywords") or []))),
        "total": len(photos)})
    kws = list((res or {}).get("keywords") or [])
    kws.extend(k for k in ((res2 or {}).get("keywords") or []) if k not in kws)
    out = dict(res or {})
    out.update({"photos": photos, "keywords": kws, "stats": st})
    return out


def _money_build_pool(board, scenes, folder, s, need, log=print, should_stop=None,
                      searcher=None, downloader=None, skip_ids=None, skip_urls=None):
    """v2.3.90 — 키워드 10~15개로 무료 실사 풀(30~60장)을 모은다 (Pixabay + Wikimedia/Openverse).

    v2.3.91 — 1차 풀(15개 키워드)이 필요한 컷 수(need)보다 적으면 남은 시각 키워드로 2차 수집을
    이어 붙여 풀을 need 이상으로 채운다.
    v2.3.92 — 실사 60% 를 채우려면 풀이 need 만큼 필요하다:
      · 1차 15개 키워드 → 남은 시각 키워드를 15개씩 여러 차례(3차까지) → 그래도 모자라면 핵심 키워드
        2쪽(page=2) 검색까지 이어 붙인다.
      · 차수마다 파일 이름 앞글자를 바꾼다(pool · pool2 · pool3 · poolp2) — 같은 폴더에 덮어쓰기를 해
        앞 차수 사진이 같은 파일을 가리켜 '같은 사진 2컷'이 되던 결함(2027-01-02 외래진료 편)을 막는다.
    v2.3.93 — `collect_pool` 에 밝기 하한을 운다: 평균 휘도 MONEY_MIN_LUMA(105) 미만 또는 어두운 픽셀
      (lum<45) 비율 MONEY_MAX_DARK_RATIO(45%) 초과 사진은 풀에서 버린다(폐가·폐병원·공포 톤).
    """
    from . import photo_pool as pool_mod
    from . import media_ledger as ledger_mod
    topic = str((board or {}).get("title") or "")
    texts = [str((sc or {}).get("text") or "") for sc in (scenes or [])]
    ch = str(s.get("channelId") or s.get("channel_id") or "moneycheck")
    led = ledger_mod.channel_keys(ch)
    try:
        need_n = int(need or 0)
    except Exception:
        need_n = 0
    target = max(30, min(max(need_n, pool_mod.POOL_TARGET) + 2, pool_mod.POOL_MAX))
    per_kw = 5 if target > 60 else pool_mod.PER_KEYWORD
    out_dir = os.path.join(folder, "photos", "pool")
    all_kws = pool_mod.episode_keywords(topic, texts, limit=pool_mod.KEYWORD_COUNT * 4)
    first = all_kws[:pool_mod.KEYWORD_COUNT]
    rest = [q for q in all_kws[pool_mod.KEYWORD_COUNT:] if q not in first]
    res = {"photos": [], "keywords": [], "target": target, "channel": ch,
           "stats": {"keywords": 0, "searched": 0, "candidates": 0, "downloaded": 0,
                     "accepted": 0, "rejected": {}, "perKeyword": {}}}

    def _ledger_with(res_obj):
        led2 = {k: (set(v) if isinstance(v, (set, list, tuple)) else v)
                for k, v in (led or {}).items()}
        led2.setdefault("dhashes", set())
        for ph in (res_obj.get("photos") or []):
            if ph.get("id"):
                led2.setdefault("ids", set()).add(str(ph["id"]))
            if ph.get("url"):
                led2.setdefault("urls", set()).add(ledger_mod.norm_url(ph["url"]))
            if ph.get("sha1"):
                led2.setdefault("sha1s", set()).add(str(ph["sha1"]))
            if ph.get("dhash"):
                led2["dhashes"].add(str(ph["dhash"]))
        return led2

    passes = []
    if first:
        passes.append((first, 1, "pool"))
    for _i in range(0, len(rest), pool_mod.KEYWORD_COUNT):
        _chunk = rest[_i:_i + pool_mod.KEYWORD_COUNT]
        if _chunk:
            passes.append((_chunk, 1, "pool%d" % (len(passes) + 1)))
    if all_kws:
        passes.append((all_kws[:pool_mod.KEYWORD_COUNT * 2], 2, "poolp2"))
    for kws, pages, prefix in passes:
        if should_stop and should_stop():
            break
        if res.get("photos") and need_n and len(res["photos"]) >= need_n:
            break
        if not kws:
            continue
        try:
            r2 = pool_mod.collect_pool(kws, settings=s, out_dir=out_dir, searcher=searcher,
                                       downloader=downloader, skip_ids=skip_ids,
                                       skip_urls=skip_urls, ledger=_ledger_with(res),
                                       per_keyword=per_kw, target=target,
                                       max_photos=pool_mod.POOL_MAX, log=log,
                                       should_stop=should_stop, exercise_ok=False,
                                       pages=pages, name_prefix=prefix,
                                       min_luma=pool_mod.MONEY_MIN_LUMA,
                                       max_dark_ratio=pool_mod.MONEY_MAX_DARK_RATIO)
            res = _money_merge_pool(res, r2) if res.get("stats") else r2
            if len(res.get("photos") or []) > pool_mod.POOL_MAX:
                res["photos"] = res["photos"][:pool_mod.POOL_MAX]
                (res.get("stats") or {})["total"] = len(res["photos"])
        except Exception as ex:
            try:
                log("머니체크 실사 풀 수집(%s)을 건너뜁니다: %s" % (prefix, str(ex)[:100]))
            except Exception:
                pass
    res["target"] = target
    res["channel"] = ch
    return res


def _money_guard_text_cards(plan_specs, max_ratio=MONEY_TEXT_CARD_MAX_RATIO, max_run=1):
    """v2.3.90 — 머니체크: 단순 글자 카드는 10% 이하 · 연속 2장 금지. 넘치면 체크리스트 도표로."""
    flat = [sp for specs in (plan_specs or []) for sp in (specs or [])]
    n = len(flat)
    if not n:
        return {"changed": 0, "textCards": 0, "total": 0, "ratio": 0.0, "line": ""}

    def _is_card(sp):
        sl = sp.get("slide") if isinstance(sp.get("slide"), dict) else {}
        if sp.get("kind") == "photo" and sl.get("photo"):
            return False
        return str(sl.get("type") or "") in ("hook", "big_number", "photo", "")

    def _to_chart(sp):
        sl = sp.get("slide") if isinstance(sp.get("slide"), dict) else {}
        cs = _sentence_chart_slide(sp.get("text") or "", sl.get("theme") or "ivory",
                                   sl.get("title") or sl.get("label") or "")
        if cs is None:
            return False
        sp["slide"] = cs
        sp["kind"] = "diagram"
        return True

    changed = 0
    run = 0
    for sp in flat:
        if _is_card(sp):
            run += 1
            if run > max_run and _to_chart(sp):
                changed += 1
                run = 0
        else:
            run = 0
    limit = int(n * float(max_ratio))
    for sp in reversed(list(flat)):
        left = sum(1 for x in flat if _is_card(x))
        if left <= limit:
            break
        if _is_card(sp) and _to_chart(sp):
            changed += 1
    left = sum(1 for x in flat if _is_card(x))
    ratio = round(left / float(n), 3) if n else 0.0
    return {"changed": changed, "textCards": left, "total": n, "ratio": ratio,
            "line": "글자 카드 하드 가드: %d컷을 도표로 바꿈 · 남은 단순 글자 카드 %d/%d(%.0f%%)"
                    % (changed, left, n, ratio * 100.0)}


MONEY_SAME_LAYOUT_MAX_RUN = 3      # v2.3.92 — 같은 도표 레이아웃 최대 연속(4컷부터 다른 구도로)
MONEY_CHART_ROTATION = ("checklist", "summary", "timeline")


def _money_char_slide(text, theme="ivory", fallback_title="", layout="checklist"):
    """v2.3.92 — 문장 하나를 지정한 구도의 도표로 (checklist | summary | timeline)."""
    for lay in (layout, "checklist", "summary"):
        sl = _sentence_chart_slide(text, theme, fallback_title, layout=lay)
        if sl is not None:
            return sl
    return None


def _money_limit_same_layout(plan_specs, max_run=MONEY_SAME_LAYOUT_MAX_RUN):
    """v2.3.92 — 머니체크: 같은 도표 레이아웃이 max_run 컷 넘게 이어지지 않게 구도를 바꾼다.

    2027-01-02 외래진료 v2.3.91 편: 도표 47컷이 모두 같은 체크리스트여서 '같은 레이아웃
    연속 9컷'. 사진이 모자라 이어지는 도표는 체크리스트 → 번호 목록 → 단계 흐름도로 번갈아 그린다.
    """
    flat = [sp for specs in (plan_specs or []) for sp in (specs or [])]
    changed = 0
    run, prev = 0, ""
    for k, sp in enumerate(flat):
        sl = sp.get("slide") if isinstance(sp.get("slide"), dict) else {}
        if sp.get("kind") != "diagram":
            run, prev = 0, ""
            continue
        lay = str(sl.get("type") or "")
        if lay in ("hook", "big_number", "photo", ""):
            run, prev = 0, ""
            continue
        if lay == prev:
            run += 1
        else:
            run, prev = 1, lay
        if run <= max_run:
            continue
        # 같은 구도가 너무 길게 이어짐 — 다음 구도로 교체
        nxt = MONEY_CHART_ROTATION[(MONEY_CHART_ROTATION.index(lay) + 1) % len(MONEY_CHART_ROTATION)] \
            if lay in MONEY_CHART_ROTATION else "summary"
        ns = _money_char_slide(sp.get("text") or "", sl.get("theme") or "ivory",
                               sl.get("title") or sl.get("label") or "", layout=nxt)
        if ns is not None:
            sp["slide"] = ns
            changed += 1
            run, prev = 1, str(ns.get("type") or "")
    return {"changed": changed, "maxRun": int(max_run)}



def expand_cuts(board, scenes, narration_scenes, scene_plan, scene_images, folder, gap=0.8,
                settings=None, log=print, progress=None, watermark=DEFAULT_CHANNEL_NAME,
                searcher=None, max_seg=None, min_seg=None, videos=True,
                video_searcher=None, video_downloader=None, skip_ids=None, skip_urls=None,
                xfade=None, photo_text=None, should_stop=None, ai_generator=None,
                paid_ai_generator=None, fmt="", no_stock=False, reuse_ai_dir="",
                downloader=None):
    """v2.3.30 — 건강창고: 긴 장면을 대본 문장 경계로 3~5초 컷으로 나누고
    컷마다 다른 실사 사진/스틱맨·도표 변형을 배정한다.

    v2.3.31 — Pixabay 실사 사진 + 실사 동영상 클립 혼합: 장면마다 두 번째 실사 컷 하나를
    실사 동영상 클립으로 바꾼다(동영상은 16:9 크롭 · 글자는 투명 오버레이로 위에 얹는다).
    v2.3.56 — 백지·단색 컷 자동 문지기(렌더 전 AI·실사 검증 + 렌더 후 컷 검증/교체) · 포맷 격리(fmt).
    v2.3.58 — no_stock=True: 무료 스톡 0% 모드 — Pixabay 실사 사진·동영상 검색을 완전히 건너뛰고
    AI 설명 그림 + 깔끔한 핵심 문구 카드만으로 구성한다. reuse_ai_dir 를 주면 그 폴더의
    기존 ai_cut_NNN.jpg(컷 번호 그대로)를 새로 그리지 않고 그대로 재사용한다(유료 AI 호출 0회).

    반환: (cut_images, cut_plan, info) — scene_images/scene_plan 과 같은 모양의 새 목록.
    """
    from . import multicut
    from . import pixabay as _pb
    _seg_given = (max_seg is not None, min_seg is not None)   # v2.3.90 — 호출자가 직접 준 값인지
    max_seg = float(max_seg or multicut.MAX_SEG)
    min_seg = float(min_seg or multicut.MIN_SEG)
    # v2.3.44 — 컷 전환 크로스페이드 길이(기본은 기존 multicut.XFADE 유지 · 서버는 건강창고에 0을 넘긴다)
    xf = float(multicut.XFADE if xfade is None else xfade)
    board = board if isinstance(board, dict) else {}
    slides = list(board.get("slides") or [])
    scenes = list(scenes or [])
    scene_plan = list(scene_plan or [])
    scene_images = list(scene_images or [])
    nar_all = list(narration_scenes or [])
    preset = normalize_preset(board.get("preset") or "")
    # v2.3.56 — 포맷 격리: curiosity / moneycheck / health (보드만으로도 판별)
    try:
        from . import formats as _fmts
        if not fmt:
            fmt = _fmts.detect("health", preset, "", "", "", str(board.get("title") or ""))
    except Exception:
        fmt = ""
    # v2.3.90 — 머니체크 TV 는 실사 우선 (무료 스톡 0% 해제 · 실사 60% · 도표 30% · 글자 카드 10%)
    money_mode = False
    try:
        from . import formats as _fmts_m
        money_mode = bool(_fmts_m.is_moneycheck(fmt))
    except Exception:
        money_mode = False
    if money_mode:
        if no_stock:
            log("머니체크 TV: 실사 우선 모드 — 무료 스톡 0%% 해제 (실사 60%% · 도표 30%% · 글자 카드 10%%)")
        else:
            log("머니체크 TV: 실사 우선 모드 — 실사 60%% · 도표 30%% · 글자 카드 10%%")
        no_stock = False
    # v2.3.50 — 일상·도시 원리: 전용 검색어 풀·금지어·동영상 비율·빠른 컷 호흡
    curio = curiosity_mod if curiosity_mod.is_curiosity_preset(preset) else None
    if curio is not None and max_seg > curio.MAX_SEG:
        max_seg = float(curio.MAX_SEG)
    # v2.3.46 — 비운동 주제(영양제·식습관·금융·연금·절세…)면 운동·헬스장·피트니스 컷 차단
    exercise_ok = is_exercise_topic(str(board.get("title") or ""), preset=board.get("preset") or "")
    s = settings or {}
    pdir = ensure_dir(os.path.join(folder, "photos"))
    img_dir = ensure_dir(os.path.join(folder, "images"))
    # v2.3.58 — 무료 스톡 0%: Pixabay 실사 동영상 클립도 쓰지 않는다
    stock_video_on = bool(videos and isinstance(settings, dict) and _pb.key_from(settings)) and not no_stock
    vid_dir = ensure_dir(os.path.join(folder, "videos")) if stock_video_on else ""
    used_videos = set()
    used_video_ids = set()
    # v2.3.91 — 이전 편에서 이미 쓴 실사 동영상 클립(skip_urls)은 이번 편에서 다시 쓰지 않는다
    for _pu in (skip_urls or []):
        _su = str(_pu or "").strip().lower()
        if _su and ("/video/" in _su or _su.endswith(".mp4")):
            used_videos.add(_su)
    n_video = 0
    if searcher is None:
        searcher = lambda q, st, limit=12, page=1: search_photos(q, st, limit=limit, log=log, page=page)
    orig_photos = {}
    for i, sl in enumerate(slides):
        orig_photos[i] = sl.get("photo") if isinstance(sl, dict) else None
    used_urls = set(str(sl.get("photo_url") or "") for sl in slides
                    if isinstance(sl, dict) and sl.get("photo_url"))
    # v2.3.44 — 이전 편에서 쓴 실사 사진(skip_urls·skip_ids)은 이번 편에서 자동 제외
    for _u in (skip_urls or []):
        _u = str(_u or "").strip()
        if _u:
            used_urls.add(_u)
            used_urls.add(_u.split("?")[0].split("#")[0].lower())
    cache = {}
    # 1) 장면별 컷 설계 (문장 경계 분할 + 컷 종류/검색어)
    plan_specs = []
    _money_cut_seq = 0
    _money_chart_seq = 0
    for i, scp in enumerate(scene_plan):
        nar = nar_all[i] if i < len(nar_all) else {}
        pic = float(scp.get("duration") or 0.0)
        d = max(0.5, pic - gap - xf) if pic > 0 else float(nar.get("duration") or 4.0)
        # v2.3.90 — 머니체크 TV 컷은 14초까지 길게 — 11분을 실사 30~50장으로 덮는다
        #   (호출자가 더 짧은 max_seg/min_seg 를 지정하면 그 값을 따른다)
        if money_mode:
            _mx = min(float(max_seg), MONEY_MAX_SEG) if _seg_given[0] else MONEY_MAX_SEG
            _mn = min(float(min_seg), MONEY_MIN_SEG) if _seg_given[1] else MONEY_MIN_SEG
        else:
            _mx, _mn = max_seg, min_seg
        segs = multicut.scene_cuts(nar, d, gap=gap, max_seg=_mx, min_seg=_mn)
        sl = slides[i] if i < len(slides) and isinstance(slides[i], dict) else None
        if sl is None:
            raw = (scenes[i] if i < len(scenes) else {}).get("slide")
            sl = normalize_slide(raw, i, "", preset) if raw else None
            sl = sl or dict(_fill_slides(preset, 1, i, topic=str(board.get("title") or ""))[0])
            sl["theme"] = _theme_for(i, "dark")
        k = len(segs)
        enum_items = multicut.split_enumeration(nar.get("text") or "")
        enum_labels = [it["label"] for it in enum_items] if len(enum_items) >= 2 else []
        specs = []
        for j, seg in enumerate(segs):
            text = seg.get("text") or ""
            if money_mode:
                # v2.3.92 — 머니체크: 실사 60%↑ · 도표 30%대 · 글자 카드 0%
                #   · 도표 장면(막대·꺾은선·체크리스트·타임라인·요약)은 첫 컷을 그 도표로(구도 보존),
                #     나머지 컷은 실사 사진
                #   · 사진 장면(hook·big_number·photo)은 전역 순서 '사진·사진·도표' 순환
                #   v2.3.90 은 장면마다 첫 컷이 도표여서 도표가 71%까지 불어나 실사가 26% 로 떨어졌다.
                _mth = sl.get("theme") or "ivory"
                _mtype = str(sl.get("type") or "")
                _chart_scene = _mtype in ("bar", "line", "checklist", "timeline", "summary", "stick_compare")
                if _chart_scene and j == 0:
                    _sp = dict(sl) if k == 1 else variant_slide(sl, j, k, text, preset, exercise_ok=exercise_ok)
                    specs.append({"slide": _sp, "kind": "diagram", "seg": seg, "text": text})
                    continue
                _ph = True
                if not _chart_scene:
                    _ph = (_money_cut_seq % 4) != 3     # 사진 3 : 도표 1
                    _money_cut_seq += 1
                if _ph:
                    if _mtype in PHOTO_TYPES:
                        _sp = variant_slide(sl, j, k, text, preset, exercise_ok=exercise_ok)
                    else:
                        _sp = _sentence_photo_slide(sl, text, preset, exercise_ok=exercise_ok)
                    specs.append({"slide": _sp, "kind": "photo", "seg": seg, "text": text})
                else:
                    _lay = MONEY_CHART_ROTATION[_money_chart_seq % len(MONEY_CHART_ROTATION)]
                    _money_chart_seq += 1
                    _sp = _money_char_slide(text, _mth, sl.get("title") or sl.get("label") or "", layout=_lay)
                    if _sp is None:
                        _sp = _blank_break_slide(text, _mth, sl.get("big") or "")
                    specs.append({"slide": _sp, "kind": "diagram", "seg": seg, "text": text})
                continue
            elabel = multicut.enum_label(text) if enum_labels else ""
            if elabel and elabel in enum_labels:
                # v2.3.33 — 첫째·둘째·셋째 항목마다 별도 장면(컷) + 항목 전용 사진
                qe = queries_for_cut(text, [], preset, strict_action=True, exercise_ok=exercise_ok,
                                     fmt=fmt)
                sp_slide = {"type": "photo", "big": elabel,
                            "title": _sentence_title(text, ""), "sub": "",
                            "query": qe[0] if qe else "", "_queries": qe,
                            "_enum": elabel, "_variant": j,
                            "theme": sl.get("theme") or "dark"}
                specs.append({"slide": sp_slide, "kind": "photo", "seg": seg, "text": text,
                              "enum": elabel})
                continue
            if sl.get("type") in PHOTO_TYPES:
                specs.append({"slide": variant_slide(sl, j, k, text, preset, exercise_ok=exercise_ok),
                              "kind": "photo", "seg": seg, "text": text})
            elif j == 0:
                specs.append({"slide": dict(sl), "kind": "diagram", "seg": seg, "text": text})
            elif j % 2 == 1:
                specs.append({"slide": _sentence_photo_slide(sl, text, preset, exercise_ok=exercise_ok),
                              "kind": "photo", "seg": seg, "text": text})
            else:
                specs.append({"slide": variant_slide(sl, j, k, text, preset, exercise_ok=exercise_ok),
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
    n_rescued = 0
    # 2) 사진 없는 실사 컷에 합법 무료 실사 사진 배정 (중복 금지 · 자막 1:1 바인딩)
    first_cut_done = False
    used_ids = set(str(sl.get("photo_id") or "") for sl in slides
                   if isinstance(sl, dict) and sl.get("photo_id"))
    # v2.3.44 — 이전 편에서 쓴 사진 id 도 자동 제외
    for _i in (skip_ids or []):
        _i = str(_i or "").strip()
        if _i:
            used_ids.add(_i)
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
    # v2.3.90 — 머니체크 TV: 실사 풀(키워드 10~15개 → 30~60장)을 미리 모은다
    money_pool = {"photos": [], "stats": {}, "keywords": [], "target": 0}
    money_used = {}
    money_prev = -1
    money_used_recs = []
    money_guard = {"changed": 0, "textCards": 0, "total": 0, "ratio": 0.0, "line": ""}
    if money_mode:
        _need = sum(1 for _sp_list in plan_specs for _sp in _sp_list if _sp.get("kind") == "photo")
        try:
            money_pool = _money_build_pool(board, scenes, folder, s, _need, log=log,
                                           should_stop=should_stop, searcher=searcher,
                                           downloader=downloader, skip_ids=used_ids,
                                           skip_urls=used_urls)
            from . import photo_pool as _pool_mod
            log("머니체크 실사 풀: " + _pool_mod.pool_line(money_pool) + " · 필요 %d컷" % _need)
        except Exception as ex:
            log("머니체크 실사 풀을 만들지 못했습니다: %s" % str(ex)[:120])
            money_pool = {"photos": [], "stats": {}, "keywords": [], "target": 0}
    for i, specs in enumerate(plan_specs):
        for j, spec in enumerate(specs):
            if spec["kind"] != "photo":
                first_cut_done = first_cut_done or (i == 0 and j == 0)
                continue
            if no_stock:
                # v2.3.58 — 무료 스톡 0%: Pixabay 실사 사진 검색·다운로드 0회
                first_cut_done = first_cut_done or (i == 0 and j == 0)
                continue
            slv = spec["slide"]
            had_photo = bool(slv.get("photo") and os.path.isfile(str(slv.get("photo"))))
            if had_photo:
                q0 = str(slv.get("asset_query") or slv.get("photo_query") or slv.get("query") or "")
                rel0 = slv.get("asset_relevance")
                if rel0 is None:
                    _r0_fn = curio.subtitle_relevance if curio is not None else _subtitle_relevance
                    rel0 = _r0_fn(q0, {"tags": slv.get("photo_tags") or "",
                                      "title": slv.get("photo_title") or ""})
                # v2.3.44 — 기존 사진이 이 컷 대사와 정말 맞나? 안 맞으면 대사 문장으로 다시 찾는다
                _qcut = queries_for_cut(spec["text"],
                                        list(slv.get("_queries") or []) + [slv.get("query") or ""],
                                        preset, exercise_ok=exercise_ok, fmt=fmt)
                _mq0 = _qcut[0] if _qcut else ""
                _rc_fn = curio.subtitle_relevance if curio is not None else _subtitle_relevance
                _rel_cut = (_rc_fn(_mq0, {"tags": slv.get("photo_tags") or "",
                                          "title": slv.get("photo_title") or ""},
                                   spec["text"]) if _mq0 else None)
                if _rel_cut is None or _rel_cut >= SUBTITLE_MATCH_MIN:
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
            is_first = (not first_cut_done) and i == 0 and j == 0
            match_q = ""
            rec = None
            if money_mode:
                # v2.3.90 — 머니체크 TV: 미리 모은 실사 풀에서 한 장씩 (한 편 중복 0 · 연속 같은 사진 금지)
                _pool_photos = money_pool.get("photos") or []
                _idx = _money_pick_index(_pool_photos, money_used, money_prev, spec["text"])
                if _idx < 0:
                    # 실사 풀이 바닥 — 단순 글자 카드 대신 문장 체크리스트 도표로
                    _cs = _sentence_chart_slide(spec["text"], slv.get("theme") or "ivory")
                    if _cs is not None:
                        spec["slide"] = _cs
                    else:
                        spec["slide"] = _blank_break_slide(
                            spec["text"], slv.get("theme") or "ivory",
                            slv.get("big") or slv.get("number") or "")
                    spec["kind"] = "diagram"
                    first_cut_done = first_cut_done or (i == 0 and j == 0)
                    continue
                _mr = dict(_pool_photos[_idx])
                match_q = str(_mr.get("keyword") or _mr.get("query") or "")
                rec = dict(_mr, relevance=1.0, match_ok=True,
                           reused=bool(money_used.get(_idx)), query=match_q)
                money_used[_idx] = int(money_used.get(_idx) or 0) + 1
                money_prev = _idx
                money_used_recs.append(_mr)
            else:
                if spec.get("enum") and list(slv.get("_queries") or []):
                    qs = list(slv.get("_queries") or [])
                else:
                    qs = queries_for_cut(spec["text"],
                                         list(slv.get("_queries") or []) + [slv.get("query") or ""],
                                         preset, exercise_ok=exercise_ok, fmt=fmt)
                    if not exercise_ok and curio is None:
                        qs = [q for q in qs if not _query_looks_exercise(q)]
                match_q = qs[0] if qs else ""
                if curio is not None:
                    _aux = curio.aux_queries(spec["text"], limit=3)
                elif str(fmt or "") == "moneycheck":
                    try:
                        from . import formats as _fmts2
                        _aux = _fmts2.money_topic_queries(spec["text"], limit=3)
                    except Exception:
                        _aux = []
                else:
                    _aux = aux_queries(spec["text"], limit=3)
                if not exercise_ok:
                    _aux = [q for q in _aux if not _query_looks_exercise(q)]
                rec = _find_cut_photo(qs, cache, used_urls, pdir, "%03d_%02d" % (i + 1, j + 1), s, searcher,
                                      best_bright=is_first, used_ids=used_ids, match_query=match_q,
                                      per_page=per_page, max_pages=max_pages,
                                      used_records=used_records,
                                      allow_reuse=(reuse_used < reuse_max),
                                      aux_queries=_aux, match_text=spec["text"],
                                      exercise_ok=exercise_ok, curio=curio)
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
                slv["_rescued"] = bool(rec.get("rescued"))
                if rec.get("rescued"):
                    n_rescued += 1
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
                if had_photo:
                    pass                       # v2.3.44 — 다시 찾지 못하면 기존 사진을 그대로 쓴다
                elif base.get("type") in PHOTO_TYPES:
                    # v2.3.56 — 🚨 백지 사고 원인: 사진 없이 photo 타입을 그대로 두면
                    #   `draw_slide` → `_draw_photo` 가 **빈 카드(흰 백지)**만 그렸다.
                    #   → 대사 숫자·제목을 넣은 글자 카드로 바꿔 백지가 나올 수 없게 한다.
                    spec["slide"] = _blank_break_slide(
                        spec["text"], slv.get("theme") or base.get("theme"),
                        slv.get("big") or base.get("big") or base.get("number") or "")
                    spec["kind"] = "diagram"
                else:
                    spec["slide"] = variant_slide(base or slv, max(2, j), len(specs), spec["text"], preset)
                    spec["kind"] = "diagram"
            first_cut_done = first_cut_done or (i == 0 and j == 0)
    # v2.3.90 — 머니체크 TV: 단순 글자 카드 하드 가드(≤10% · 연속 2장 금지) + 실사 장부 기록
    if money_mode:
        try:
            money_guard = _money_guard_text_cards(plan_specs)
            log(money_guard.get("line") or "")
        except Exception as ex:
            log("머니체크 글자 카드 가드를 건너뜁니다: %s" % str(ex)[:100])
        try:
            # v2.3.92 — 같은 도표 레이아웃 최대 연속 제한(3컷) — 체크리스트만 9컷 이어지던 것 방지
            _lay_rep = _money_limit_same_layout(plan_specs)
            if _lay_rep.get("changed"):
                log("머니체크 도표 구도 교대: 같은 레이아웃이 %d컷 넘게 이어져 %d컷을 다른 도표로 바꿈"
                    % (int(_lay_rep.get("maxRun") or MONEY_SAME_LAYOUT_MAX_RUN),
                       int(_lay_rep.get("changed") or 0)))
        except Exception as ex:
            log("머니체크 도표 구도 가드를 건너뜁니다: %s" % str(ex)[:100])
        try:
            from . import media_ledger as _ledger_mod
            _added = _ledger_mod.remember(
                money_pool.get("channel") or str(s.get("channelId") or "moneycheck"),
                money_used_recs, episode=os.path.basename(str(folder or "").rstrip("\\/")),
                role="moneycheck")
            if _added:
                log("실사 장부 기록: 새 사진 %d장 → %s" % (_added, _ledger_mod.FILENAME))
        except Exception as ex:
            log("실사 장부에 기록하지 못했습니다: %s" % str(ex)[:80])
    # v2.3.52 — 일상·도시 원리(curiosity)만: 핵심 원리 10~15컷을 무료 AI 단면·작동 그림으로 바꾼다.
    #   v2.3.54 — explainImageEngine="nano3" 이면 25~30컷(하드 캡 30)을 Nano Banana 3(유료 Gemini 키)로 그린다.
    #   실패한 컷은 방금 고른 주제 맞는 실사를 그대로 유지한다(영상이 절대 멈추지 않음).
    ai_report = {"enabled": False, "selected": 0, "generated": 0, "failed": 0, "cuts": [],
                 "paid": False, "engineKey": "", "engine": "", "model": "", "requested": 0,
                 "paidGenerated": 0, "paidFailed": 0, "paidUsd": 0.0, "paidWon": 0,
                 # v2.3.57 — 편당 예산 상한 가드(기본 2,000원)
                 "budgetWon": 0, "budgetCapped": False, "budgetBlocked": 0, "budgetLine": "",
                 # v2.3.58 — 무료 스톡 0% 재조립: 기존 ai_explain/ai_cut_*.jpg 재사용(새 호출 0회)
                 "reused": 0, "reusedWon": 0, "reuseOnly": False,
                 # v2.3.72 — 앵글 강제 분산 로테이션 · 실패 시 0원 재시도
                 # v2.3.75 — 유료 실패 사유 기록(paidErrors · cut·error)
                 "shotIds": [], "retriedFree": 0, "paidErrors": []}
    paid_plan = {"requested": 0, "allowed": 0, "budgetWon": 0, "perWon": 0,
                 "estimatedWon": 0, "capped": False, "blocked": False, "line": ""}
    # v2.3.54 — 유료 설명 그림은 health 모드(알고보면 TV curiosity · 머니체크 TV squat)에서 명시 시 동작.
    #   무료 핵심 AI 그림(10~15컷)은 기존대로 curiosity 프리셋에서만.
    _cu = curio if curio is not None else curiosity_mod
    paid_engine = curiosity_mod.paid_explain_engine(settings)
    free_ai_on = bool(curio is not None and curio.ai_explain_enabled(settings))
    ai_rows = {}
    for _i, _specs in enumerate(plan_specs):
        for _j, _spec in enumerate(_specs):
            _ix = int(_spec.get("_seg_idx", len(ai_rows)))
            ai_rows[_ix] = {"index": _ix, "scene": _i, "text": _spec.get("text") or "",
                            "spec": _spec, "scene_no": _i + 1, "part": _j + 1}

    def _ai_cut_row(idx, row, eng, seconds=None):
        return {"cut": idx + 1, "scene": row["scene_no"], "engine": eng,
                "seconds": seconds, "text": str(row["spec"].get("text") or "")[:70]}

    def _attach_ai_image(spec, idx, dest, eng, paid, usd=0.0, won=0, prompt="", seconds=None):
        """v2.3.58 — 컷 슬라이드에 AI 설명 그림을 붙인다 (생성·재사용 공용)."""
        slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
        if str(slv.get("type") or "") not in PHOTO_TYPES:
            slv = key_card_slide(spec.get("text") or "", slv.get("theme") or "",
                                 slv.get("big") or slv.get("number") or "")
            spec["slide"] = slv
        spec["kind"] = "photo"
        slv["photo"] = dest
        slv["photo_url"] = ""
        slv["photo_title"] = "핵심 원리 AI 설명 그림"
        slv["photo_creator"] = "무료 AI 생성"
        slv["photo_license"] = "AI generated"
        slv["photo_source"] = "ai_explain"
        slv["photo_page"] = ""
        slv["photo_id"] = "ai_%03d" % (idx + 1)
        slv["photo_tags"] = "ai cutaway illustration"
        slv["photo_query"] = "ai explain cut"
        slv["asset_id"] = "ai_%03d" % (idx + 1)
        slv["asset_query"] = "ai explain cut"
        slv["asset_tags"] = "ai cutaway illustration"
        slv["asset_relevance"] = 1.0
        slv["match_ok"] = True
        slv["ai_explain"] = True
        slv["ai_engine"] = eng
        slv["ai_prompt"] = prompt
        slv["ai_seconds"] = seconds
        slv["ai_cost"] = int(won or 0)
        slv["ai_usd"] = float(usd or 0.0)
        slv["ai_paid"] = bool(paid)
        slv["_ai_camera"] = _cu.ai_camera_for(idx)
        return slv

    _reuse_ai_files = {}
    if reuse_ai_dir and os.path.isdir(str(reuse_ai_dir)):
        try:
            for _fn in sorted(os.listdir(str(reuse_ai_dir))):
                _m = re.match(r"^ai_cut_(\d+)\.(?:jpg|jpeg|png)$", _fn, re.I)
                _p = os.path.join(str(reuse_ai_dir), _fn)
                if _m and os.path.isfile(_p) and os.path.getsize(_p) > 1000:
                    _reuse_ai_files[int(_m.group(1)) - 1] = _p
        except Exception:
            _reuse_ai_files = {}
    if reuse_ai_dir:
        # v2.3.58 — 재조립: 이미 뽑아 둔 AI 설명 그림만 그대로 쓴다 (유료·무료 AI 새 호출 0회 · 추가 0원)
        _ai_eng_lbl = "%s (%s)" % (curiosity_mod.PAID_EXPLAIN_MODEL_LABEL,
                                    curiosity_mod.PAID_EXPLAIN_MODEL)
        _ai_usd_one = float(curiosity_mod.PAID_EXPLAIN_PER_USD)
        _ai_won_one = int(round(_ai_usd_one * 1400))
        ai_report.update({"enabled": True, "reuseOnly": True, "paid": True,
                          "engineKey": curiosity_mod.PAID_EXPLAIN_ENGINE,
                          "engine": curiosity_mod.PAID_EXPLAIN_MODEL_LABEL,
                          "model": curiosity_mod.PAID_EXPLAIN_MODEL,
                          "requested": len(_reuse_ai_files)})
        # v2.3.60 — 같은 원본 AI 그림 파일을 두 컷·여러 장면에 재사용하지 않는다 (해시·경로 기준)
        _seen_ai_src = set()
        for _idx in sorted(_reuse_ai_files.keys()):
            _row = ai_rows.get(int(_idx))
            if not _row:
                continue
            _src_p = os.path.abspath(str(_reuse_ai_files[_idx] or ""))
            _src_key = ""
            try:
                from . import quality_guard as _qg_src
                _src_key = _qg_src._source_image_key({"photo": True, "ai_explain": True,
                                                      "photo_path": _src_p, "kind": "photo"})
            except Exception:
                _src_key = _src_p
            if _src_key and _src_key in _seen_ai_src:
                ai_report["skippedRepeat"] = int(ai_report.get("skippedRepeat") or 0) + 1
                continue
            if _src_key:
                _seen_ai_src.add(_src_key)
            _attach_ai_image(_row["spec"], int(_idx), _reuse_ai_files[_idx], _ai_eng_lbl,
                             True, _ai_usd_one, _ai_won_one, prompt="", seconds=None)
            ai_report["generated"] += 1
            ai_report["reused"] += 1
            ai_report["selected"] += 1
            ai_report["reusedWon"] += _ai_won_one
            ai_report["cuts"].append(_ai_cut_row(int(_idx), _row, _ai_eng_lbl))
        try:
            log("핵심 원리 AI 설명 그림: 기존 %d장 그대로 재사용 — 새로 그린 컷 0장 · 유료 AI 호출 0회 · 추가 0원"
                % int(ai_report.get("reused") or 0))
        except Exception:
            pass
    elif paid_engine or free_ai_on:
        ai_report["enabled"] = True
        ai_cands, ai_by_idx = [], {}
        _all_cands = bool(no_stock and curio is not None)   # v2.3.72 — no_stock curiosity: 모든 서브컷이 AI 후보
        for i, specs in enumerate(plan_specs):
            for j, spec in enumerate(specs):
                slv = spec.get("slide") or {}
                if spec.get("kind") != "photo" and not _all_cands:
                    continue
                if not no_stock and not (slv.get("photo") and os.path.isfile(str(slv.get("photo")))):
                    continue
                idx = int(spec.get("_seg_idx", len(ai_cands)))
                row = {"index": idx, "scene": i, "text": spec.get("text") or "",
                       "spec": spec, "scene_no": i + 1, "part": j + 1}
                ai_cands.append(row)
                ai_by_idx[idx] = row
        if paid_engine:
            # v2.3.54 — 유료 Nano Banana 3: 대본 핵심 원리·단면·훅·장면 전환 25~30컷 (하드 캡 30)
            # v2.3.57 — ⑥ 편당 예산 상한(기본 2,000원) 안에서만 장수를 허용한다
            paid_plan = _cu.paid_explain_plan(settings)
            paid_n = int(paid_plan.get("allowed") or 0)
            ai_report.update({"paid": True, "engineKey": paid_engine,
                              "engine": _cu.PAID_EXPLAIN_MODEL_LABEL,
                              "model": _cu.PAID_EXPLAIN_MODEL, "requested": paid_n,
                              "budgetWon": int(paid_plan.get("budgetWon") or 0),
                              "budgetCapped": bool(paid_plan.get("capped")),
                              "budgetLine": paid_plan.get("line") or ""})
            try:
                if paid_plan.get("line"):
                    log(paid_plan["line"])
            except Exception:
                pass
            picks = _cu.select_paid_explain_cuts(ai_cands, paid_n) if paid_n > 0 else []
        else:
            picks = curio.select_ai_cuts(ai_cands)
        ai_report["selected"] = len(picks)
        if picks:
            try:
                from . import images as _img_mod
            except Exception:
                _img_mod = None
            if paid_engine:
                gen = paid_ai_generator or (getattr(_img_mod, "generate_paid_explain_image", None)
                                            if _img_mod else None)
            else:
                gen = ai_generator or (getattr(_img_mod, "generate_explain_image", None) if _img_mod else None)
            _free_gen = ai_generator or (getattr(_img_mod, "generate_explain_image", None) if _img_mod else None)
            if gen is not None:
                ai_dir = ensure_dir(os.path.join(folder, "ai_explain"))
                topic_txt = str(board.get("title") or "")
                _budget_won = int(paid_plan.get("budgetWon") or 0) if paid_engine else 0
                _per_cut_won = int(paid_plan.get("perWon") or 0) if paid_engine else 0
                _prev_shot = ""

                def _new_prompt(_text, _idx, _shot):
                    _pr = _cu.ai_prompt_for_cut(_text or "", topic=topic_txt, index=_idx,
                                                variant=0, shot=_shot)
                    try:
                        if _img_mod is not None and hasattr(_img_mod, "anchor_subject_prompt"):
                            _pr = _img_mod.anchor_subject_prompt(_pr, topic_txt)
                    except Exception:
                        pass
                    return _pr

                for p_rank, pick in enumerate(picks):
                    if should_stop and should_stop():
                        break
                    # v2.3.57 — ⑥ 하드 차단: 이번 컷까지 더하면 편당 예산을 넘으면 그 자리에서 멈춘다
                    if paid_engine and _budget_won >= 0 and _per_cut_won > 0:
                        if int(ai_report.get("paidWon") or 0) + _per_cut_won > _budget_won:
                            ai_report["budgetBlocked"] = int(ai_report.get("budgetBlocked") or 0) + 1
                            try:
                                log("[유료 그림 예산 상한] 예산 %s원 초과 차단 — 지금까지 %s원 · 남은 컷 %d개 건너뜁니다"
                                    % (format(_budget_won, ","),
                                       format(int(ai_report.get("paidWon") or 0), ","),
                                       len(picks) - p_rank))
                            except Exception:
                                pass
                            break
                    row = ai_by_idx.get(int(pick.get("index")))
                    if not row:
                        continue
                    spec = row["spec"]
                    slv = spec["slide"]
                    idx = int(pick.get("index"))
                    # v2.3.60 — 프롬프트 맨 앞에 영상 주제(VIDEO SUBJECT)를 못 박는다 (딴 주제 그림 차단)
                    # v2.3.72 — 컷마다 다른 카메라 앵글·스케일을 강제한다(연속 같은 구도 0)
                    shot = _cu.ai_shot_for_order(p_rank, prev_id=_prev_shot)
                    prompt = _new_prompt(spec.get("text") or "", idx, shot)
                    dest = os.path.join(ai_dir, "ai_cut_%03d.jpg" % (idx + 1))
                    try:
                        res = gen(prompt, dest, settings=settings or {}, log=log,
                                  should_stop=should_stop, seed=101 + idx * 29,
                                  negative=_cu.ai_negative_for(topic_txt))
                    except Exception as ex:
                        res = {"ok": False, "error": str(ex)[:160]}
                    ok_ai = bool((res or {}).get("ok", bool((res or {}).get("path")))) \
                        and os.path.isfile(dest)
                    if ok_ai:
                        # v2.3.56 — AI 그림 픽셀 검증: 백지·단색이면 불량 처리(주제 맞는 실사 유지)
                        try:
                            from . import quality_guard as _qg
                            if _qg.is_blank_image(dest):
                                ok_ai = False
                                if isinstance(res, dict):
                                    res = dict(res, error="blank image") if isinstance(res.get("error"), str) \
                                        else dict(res or {}, error="blank image")
                                else:
                                    res = {"ok": False, "error": "blank image"}
                        except Exception:
                            pass
                    _paid_this = bool(paid_engine)
                    # v2.3.75 — 유료 실패 사유를 기록한다 (전에는 로그에 '유료 실패'만 찍혀
                    #   왜 18장 모두 실패했는지 알 수 없었다 — 202612291737_1b0376)
                    _paid_err = str((res or {}).get("error") or "")[:120] if (not ok_ai and paid_engine) else ""
                    if _paid_err:
                        try:
                            ai_report.setdefault("paidErrors", []).append(
                                {"cut": idx + 1, "error": _paid_err})
                        except Exception:
                            pass
                    if not ok_ai and paid_engine and no_stock and _free_gen is not None \
                            and _free_gen is not gen:
                        # v2.3.72 — 유료 실패 컷: 텍스트 카드로 두지 않고 0원 재시도(다른 앵글)
                        # v2.3.75 — 무료 재시도도 같은 _new_prompt(주제 맞춤 프롬프트)를 쓴다
                        try:
                            shot_r = _cu.ai_shot_for_order(p_rank + 1, prev_id=str(shot.get("id") or ""))
                            prompt_r = _new_prompt(spec.get("text") or "", idx, shot_r)
                            res_r = _free_gen(prompt_r, dest, settings=settings or {}, log=log,
                                              should_stop=should_stop, seed=101 + idx * 29 + 7,
                                              negative=_cu.ai_negative_for(topic_txt))
                            ok_r = bool((res_r or {}).get("ok", bool((res_r or {}).get("path")))) \
                                and os.path.isfile(dest)
                            if ok_r:
                                from . import quality_guard as _qg2
                                if _qg2.is_blank_image(dest):
                                    ok_r = False
                            if ok_r:
                                res, ok_ai, shot, prompt = res_r, True, shot_r, prompt_r
                                _paid_this = False
                                ai_report["retriedFree"] = int(ai_report.get("retriedFree") or 0) + 1
                                try:
                                    _tag = (" (%s)" % _paid_err[:80]) if _paid_err else ""
                                    log("핵심 원리 AI 설명 그림 컷 %d 유료 실패%s → 0원 무료 재시도 성공 (다른 앵글 %s)"
                                        % (idx + 1, _tag, str(shot.get("id") or "")))
                                except Exception:
                                    pass
                        except InterruptedError:
                            raise
                        except Exception:
                            pass
                    if not ok_ai:
                        ai_report["failed"] += 1
                        if paid_engine:
                            ai_report["paidFailed"] += 1
                        try:
                            log(("핵심 원리 AI 설명 그림 컷 %d 실패 — 0원 도면·시각화 그래픽으로 대체합니다 (%s)" if no_stock
                                 else "핵심 원리 AI 설명 그림 컷 %d 실패 — 주제 맞는 실사를 유지합니다 (%s)")
                                % (idx + 1, str((res or {}).get("error") or "")[:70]))
                        except Exception:
                            pass
                        continue
                    eng = str((res or {}).get("engine") or ("Nano Banana 3 (gemini-nano-banana-3)" if paid_engine else "무료 AI"))
                    _ai_usd = float((res or {}).get("usd") or 0.0)
                    _ai_won = int((res or {}).get("cost") or 0)
                    if _paid_this:
                        if _ai_usd <= 0:
                            _ai_usd = float(_cu.PAID_EXPLAIN_PER_USD)
                        if _ai_won <= 0:
                            _ai_won = int(round(_ai_usd * 1400))
                    else:
                        _ai_usd, _ai_won = 0.0, 0
                    _attach_ai_image(spec, idx, dest, eng, bool(_paid_this), _ai_usd, _ai_won,
                                     prompt=prompt, seconds=(res or {}).get("seconds"))
                    # v2.3.72 — 앵글 id 를 슬라이드·기록에 남긴다(연속 유사 구도 검수용)
                    try:
                        spec["slide"]["ai_shot"] = str(shot.get("id") or "")
                        spec["slide"]["ai_shot_label"] = str(shot.get("label") or "")
                        _prev_shot = str(shot.get("id") or "")
                        if _prev_shot:
                            ai_report["shotIds"].append(_prev_shot)
                    except Exception:
                        pass
                    ai_report["generated"] += 1
                    _cut_row = _ai_cut_row(idx, row, eng, (res or {}).get("seconds"))
                    _cut_row["shot"] = str(shot.get("id") or "")
                    if _paid_this:
                        ai_report["paidGenerated"] += 1
                        ai_report["paidUsd"] = round(float(ai_report.get("paidUsd") or 0.0) + _ai_usd, 4)
                        ai_report["paidWon"] = int(ai_report.get("paidWon") or 0) + _ai_won
                        _cut_row.update({"paidUsd": _ai_usd, "paidWon": _ai_won})
                    ai_report["cuts"].append(_cut_row)
                    try:
                        if _paid_this:
                            log("핵심 원리 AI 설명 그림 %d/%d — 컷 %d · %s · 앵글 %s · %.1fs · $%.4f (약 %s원)"
                                % (p_rank + 1, len(picks), idx + 1, eng,
                                   str(shot.get("id") or ""),
                                   float((res or {}).get("seconds") or 0.0), _ai_usd,
                                   format(_ai_won, ",")))
                        else:
                            log("핵심 원리 AI 설명 그림 %d/%d — 컷 %d · %s · 앵글 %s · %.1fs · 0원"
                                % (p_rank + 1, len(picks), idx + 1, eng,
                                   str(shot.get("id") or ""),
                                   float((res or {}).get("seconds") or 0.0)))
                    except Exception:
                        pass
        try:
            if paid_engine:
                log("핵심 원리 AI 설명 그림: %d컷 선별 · %d컷 생성 · 실패 %d컷 · 유료 %s %d장 ($%.4f ≈ %s원 · 최대 30장 하드 캡 · 예산 %s원%s)"
                    % (ai_report["selected"], ai_report["generated"], ai_report["failed"],
                       curiosity_mod.PAID_EXPLAIN_MODEL_LABEL, ai_report["paidGenerated"],
                       float(ai_report["paidUsd"]), format(int(ai_report["paidWon"]), ","),
                       format(int(ai_report.get("budgetWon") or 0), ","),
                       (" · 예산 차단 %d" % int(ai_report.get("budgetBlocked") or 0))
                       if int(ai_report.get("budgetBlocked") or 0) else ""))
            else:
                log("핵심 원리 AI 설명 그림: %d컷 선별 · %d컷 생성 · 실패 %d컷 (나머지 실사 · 무료 0원)"
                    % (ai_report["selected"], ai_report["generated"], ai_report["failed"]))
        except Exception:
            pass
    # v2.3.58 — 무료 스톡 0%: AI 설명 그림이 없는 컷은 '핵심 문구 카드'로 바꾼다 (실사 스톡 0컷)
    # v2.3.72 — curiosity(일상·도시 원리)는 단색 글자 카드 대신 **0원 도면·시각화 그래픽**으로
    #   바꾼다(성재님 "뒤에는 글자만 나오면 어떡해?" — 빈 카드 비율 ≤10% · 그림 있는 장면 ≥80%)
    graphic_report = {"enabled": False, "rendered": 0, "cards": 0, "kinds": {}}
    if no_stock:
        n_cards = 0
        _gdir = ensure_dir(os.path.join(folder, "graphics")) if curio is not None else ""
        for i, specs in enumerate(plan_specs):
            for j, spec in enumerate(specs):
                slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
                if spec.get("kind") == "photo" and slv.get("ai_explain") and slv.get("photo") \
                        and os.path.isfile(str(slv.get("photo"))):
                    continue
                if curio is not None:
                    # v2.3.72 — 0원 도면·데이터 시각화 그래픽 (kind 는 diagram 로 두어 'AI 그림 아님' 유지)
                    _gp = os.path.join(_gdir, "graphic_%03d_%02d.png" % (i + 1, j + 1))
                    try:
                        gsl = narration_motion_mod.graphic_slide(
                            spec.get("text") or "", _gp,
                            topic=str(board.get("title") or ""), variant=(i * 2 + j))
                        spec["slide"] = gsl
                        spec["_narration_graphic"] = True
                        graphic_report["enabled"] = True
                        graphic_report["rendered"] += 1
                        _gk = str(gsl.get("graphic_kind") or "")
                        graphic_report["kinds"][_gk] = int(graphic_report["kinds"].get(_gk) or 0) + 1
                    except Exception as ex:
                        theme = "dark" if (int(spec.get("_seg_idx", 0)) % 2 == 0) else "ivory"
                        spec["slide"] = key_card_slide(spec.get("text") or "", theme,
                                                       slv.get("big") or slv.get("number") or "")
                        try:
                            log("0원 도면 그래픽을 그리지 못해 핵심 문구 카드로 대체합니다: %s" % str(ex)[:100])
                        except Exception:
                            pass
                    spec["kind"] = "diagram"
                    n_cards += 1
                elif spec.get("kind") == "photo":
                    theme = "dark" if (int(spec.get("_seg_idx", 0)) % 2 == 0) else "ivory"
                    spec["slide"] = key_card_slide(spec.get("text") or "", theme,
                                                   slv.get("big") or slv.get("number") or "")
                    spec["kind"] = "diagram"
                    n_cards += 1
        graphic_report["cards"] = n_cards
        try:
            log("무료 스톡 0%% 모드: AI 설명 그림 %d컷 + %s %d컷 — 실사 스톡 0컷 · Pixabay 검색 0회"
                % (int(ai_report.get("generated") or 0),
                   ("0원 도면·시각화 그래픽" if curio is not None else "핵심 문구 카드"), n_cards))
        except Exception:
            pass
    # ============================================================== v2.3.65 — 장면 그림 우선(image-led) 고밀도
    #   성재님 2026-12-28 — 엘리베이터 5:11 검수 콘택트시트 12칸 중 11칸이 똑같은 남색/크림 글자 카드.
    #   no_stock curiosity 에서 AI 3D 단면 그림이 있을 때: 그림 1장 = 1컷(그림이 화면 기본) + 문장은 그림 위 콜아웃,
    #   글자 카드는 그림 없는 장면의 챕터/하이라이트 카드뿐(≤15%).
    image_led = {"enabled": False, "cuts": int(len(plan_specs)), "imageCuts": 0, "cardCuts": 0,
                 "callouts": 0, "mergedCuts": 0, "cardRatio": 0.0, "scenes": len(plan_specs)}
    if no_stock and curio is not None and int(ai_report.get("generated") or 0) > 0:
        plan_specs, image_led = _curiosity_image_led(plan_specs)
        seg_counter = 0
        for _specs in plan_specs:
            for _sp in _specs:
                _sp["_seg_idx"] = seg_counter
                seg_counter += 1
        total_cuts = seg_counter
        # AI 컷 카메라 방향을 컷 순서로 돌린다 — 이어지는 컷끼리 절대 같은 방향이 아니다(켄번즈 방향 변주)
        for _specs in plan_specs:
            for _sp in _specs:
                _sl = _sp.get("slide") if isinstance(_sp.get("slide"), dict) else None
                if _sl is not None:
                    _sl["_ai_camera"] = curio.ai_camera_for(int(_sp.get("_seg_idx") or 0))
        # aiExplain.cuts 컷 번호를 새 컷 번호로 맞춘다
        _old2new = {}
        for _specs in plan_specs:
            for _sp in _specs:
                if _sp.get("_ai_orig_idx") is not None:
                    _old2new[int(_sp["_ai_orig_idx"]) + 1] = int(_sp.get("_seg_idx") or 0) + 1
        for _row in (ai_report.get("cuts") or []):
            try:
                _oc = int(_row.get("cut") or 0)
                if _oc in _old2new:
                    _row["cut"] = _old2new[_oc]
            except Exception:
                pass
        ai_report["cuts"].sort(key=lambda r: int(r.get("cut") or 0))
        try:
            log("장면 그림 우선(고밀도): %d장면 → %d컷 (AI 그림 %d컷 · 챕터 카드 %d컷(%.0f%%) · 그림 위 콜아웃 %d개 · 문장 %d컷을 그림에 합침)"
                % (image_led.get("scenes", 0), total_cuts, image_led.get("imageCuts", 0),
                   image_led.get("cardCuts", 0), float(image_led.get("cardRatio") or 0.0) * 100.0,
                   image_led.get("callouts", 0), image_led.get("mergedCuts", 0)))
        except Exception:
            pass
    # ============================================================== v2.3.73 — 연속 유사 구도 자동 수리 (렌더 조립 전 · 0원)
    #   문지기 기준은 그대로 두고, 렌더 전에 같은 검사(strict_visual_report)를 먼저 돌려 걸리는 컷을
    #   다른 구도(0원 재구도 크롭) · 0원 도면 그래픽으로 바꿔 다시 검사한다.
    similar_repair_rep = {"enabled": False, "rounds": 0, "reframed": [], "toGraphic": [],
                          "unresolved": [], "line": ""}
    if no_stock and curio is not None:
        try:
            similar_repair_rep = repair_similar_shots(
                plan_specs, folder, topic=str(board.get("title") or ""), log=log,
                graphic_report=graphic_report)
            if similar_repair_rep.get("enabled"):
                log(str(similar_repair_rep.get("line") or ""))
        except InterruptedError:
            raise
        except Exception as ex:
            try:
                log("연속 유사 구도 자동 수리를 건너뜁니다: %s" % str(ex)[:100])
            except Exception:
                pass
    # v2.3.39 — 동작 문장은 즉시 영상 클립 · 나머지 정기 혼합으로 전체 약 30%(25~35%)까지
    photo_flags = []
    for specs in plan_specs:
        for spec in specs:
            if spec["kind"] == "photo" and (spec["slide"].get("photo")
                                             and os.path.isfile(str(spec["slide"].get("photo")))):
                if spec["slide"].get("ai_explain"):
                    continue                    # v2.3.52 — AI 설명 그림은 동영상 클립·켄번즈 슬롯에서 뺀다
                photo_flags.append(curio.is_motion_text(spec["text"]) if curio is not None
                                   else is_motion_text(spec["text"]))
    if curio is not None:
        # v2.3.50 — 일상·도시 원리는 동영상 클립을 더 적극적으로(목표 42% · 최대 52%)
        motion_video_idx, periodic_video_idx, video_target = video_schedule(
            photo_flags, curio.VIDEO_TARGET_RATIO, curio.VIDEO_MAX_RATIO)
    else:
        motion_video_idx, periodic_video_idx, video_target = video_schedule(photo_flags, VIDEO_TARGET_RATIO)
    # 3) 렌더링 + scene_plan 항목 만들기
    cut_images, cut_plan, credits = [], [], []
    n_photo = n_diagram = 0
    cut_no = 0
    photo_seq = -1
    # v2.3.56 — 렌더 후 컷 백지·단색 검증(문지기)
    try:
        from . import quality_guard as _qg
    except Exception:
        _qg = None
    blank_fixed = 0
    blank_unfixed = []
    # v2.3.66 — 0원 모션그래픽 보고(머니체크 막대 상승·알고보면 콜아웃 등장)
    motion_gfx_rep = {"moneycheckBar": 0, "moneycheckBarSkipped": 0, "moneycheckBarCuts": [],
                      "calloutsAnimated": 0, "reasons": {}}
    for i, specs in enumerate(plan_specs):
        segs = [sp["seg"] for sp in specs]
        items = multicut.items_for_scene(scene_plan[i], segs, xfade=xf)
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
                                 watermark=watermark, photo_text=photo_text)
                except Exception as ex:
                    log("건강 도표 컷 %d를 그리지 못해 기본 카드로 대체합니다: %s" % (cut_no, str(ex)[:100]))
                    try:
                        safe = {"type": "big_number", "number": _sentence_big(spec["text"], "·") or "·",
                                "label": _s(slide_heading(slv, i), 28), "sub": "", "theme": "dark"}
                        render_still(safe, cut_no, total_cuts, out_path, fallback=True, watermark=watermark)
                    except Exception:
                        continue
                # v2.3.56 — 렌더된 컷 픽셀 검증: 백지·단색이면 글자 카드로 다시 그려 백지를 없앤다
                if _qg is not None and os.path.isfile(out_path):
                    try:
                        if _qg.is_blank_image(out_path):
                            _safe2 = _blank_break_slide(spec["text"], slv.get("theme") or "ivory",
                                                        slv.get("big") or slv.get("number") or "")
                            render_still(_safe2, cut_no, total_cuts, out_path, fallback=True,
                                         watermark=watermark)
                            if _qg.is_blank_image(out_path):
                                blank_unfixed.append({"cut": cut_no, "scene": i + 1,
                                                      "text": str(spec["text"] or "")[:60]})
                            else:
                                blank_fixed += 1
                                log("백지·단색 컷 %d 감지 → 글자 카드로 교체(업로드 차단 방지)" % cut_no)
                    except Exception:
                        pass
            is_photo = bool(spec["kind"] == "photo" and slv.get("photo") and os.path.isfile(str(slv.get("photo"))))
            is_ai = bool(is_photo and slv.get("ai_explain"))
            if is_photo and not is_ai:
                photo_seq += 1
            credit = photo_credit_line(slv) if is_photo else ""
            # v2.3.35 — 장편 실사 컷에 자막-맞춤 Pixabay 영상 클립을 섞는다(실패하면 그대로 고유 사진)
            video_rec = None
            ov_path = ""
            video_query = video_tags = video_asset_id = ""
            video_rel = None
            video_match_ok = False
            # v2.3.39 — 동작 문장(motion)은 즉시, 나머지는 고른 정기 슬롯에서 영상 클립 우선
            _is_motion_cut = bool(is_photo and not is_ai and photo_seq in motion_video_idx)
            _slot_ok = bool(is_photo and not is_ai and not reuse
                            and (_is_motion_cut or photo_seq in periodic_video_idx))
            video_slot = bool(stock_video_on and _slot_ok)
            vq = []
            if video_slot:
                try:
                    if curio is not None:
                        # v2.3.50 — 일상·도시 원리 전용 클립 검색어 (동작 문장 우선)
                        vq = curio.video_queries_for_cut(
                            spec["text"], list(slv.get("_queries") or []) + [slv.get("query") or ""],
                            motion=bool(_is_motion_cut))
                    else:
                        if _is_motion_cut:
                            vq = motion_video_queries(spec["text"], limit=4)
                        if not vq:
                            vq = video_queries_for_cut(spec["text"],
                                                       list(slv.get("_queries") or []) + [slv.get("query") or ""],
                                                       preset, exercise_ok=exercise_ok, fmt=fmt)
                        if not exercise_ok:
                            vq = [q for q in vq if not _query_looks_exercise(q)]
                    before_urls = set(used_videos)
                    before_ids = set(used_video_ids)
                    vsearch = video_searcher
                    if curio is not None:
                        # v2.3.50 — 금지어(건강·운동·음식·영양제·캡슐·병원) 클립 제외
                        _base_vsearch = video_searcher or (
                            lambda qq, ss, limit=4: _pb.search_videos_for(qq, ss, limit=limit, log=log))

                        def vsearch(qq, ss, limit=4, _b=_base_vsearch):
                            try:
                                _cands = list(_b(qq, ss, limit) or [])
                            except TypeError:
                                try:
                                    _cands = list(_b(qq, ss) or [])
                                except Exception:
                                    return []
                            except Exception:
                                return []
                            return [c for c in _cands if isinstance(c, dict)
                                    and not curio.is_offtopic(c, qq) and curio.penalty(c, qq) < 3]
                    elif not exercise_ok:
                        # v2.3.46 — 비운동 주제: 운동·헬스장·피트니스 동영상 클립 제외
                        _base_vsearch = video_searcher or (
                            lambda qq, ss, limit=4: _pb.search_videos_for(qq, ss, limit=limit, log=log))

                        def vsearch(qq, ss, limit=4, _b=_base_vsearch):
                            try:
                                _cands = list(_b(qq, ss, limit) or [])
                            except TypeError:
                                try:
                                    _cands = list(_b(qq, ss) or [])
                                except Exception:
                                    return []
                            except Exception:
                                return []
                            return [c for c in _cands if isinstance(c, dict)
                                    and _topic_penalty(c, qq, exercise_ok=False) < 3]
                    cand_v = _pb.pick_video(vq[:4], settings, vid_dir, "%03d_%02d" % (i + 1, j + 1),
                                            log=log, used=used_videos, used_ids=used_video_ids,
                                            searcher=vsearch, downloader=video_downloader,
                                            min_luma=(curio.BRIGHT_MIN if curio is not None else HEALTH_BRIGHT_MIN),
                                            good_luma=(curio.BRIGHT_GOOD if curio is not None else HEALTH_BRIGHT_GOOD))
                    if cand_v:
                        v_url = str(cand_v.get("url") or "")
                        v_id = str(cand_v.get("id") or cand_v.get("url") or "")
                        # 시험용 video_searcher 가 used 를 무시하고 같은 클립을 돌려줘도 재사용 금지
                        if (v_url and (v_url in before_urls or v_url.strip().lower() in before_urls)) \
                                or (v_id and v_id in before_ids):
                            cand_v = None
                        elif curio is not None and (curio.has_offtopic(cand_v)
                                                    or curio.is_offtopic(cand_v, vq[0] if vq else "")):
                            cand_v = None      # v2.3.50 — 금지어 클립 최종 차단
                        elif curio is None and not exercise_ok and has_exercise_keyword(cand_v):
                            cand_v = None      # v2.3.46 — 비운동 주제 운동 클립 최종 차단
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
                    _vrel_fn = curio.subtitle_relevance if curio is not None else _subtitle_relevance
                    video_rel = (_vrel_fn(mq, {"tags": video_tags}, spec["text"])
                                 if video_tags.strip() else None)
                    if video_rel is not None and video_rel < SUBTITLE_MATCH_MIN:
                        # 검색어(q) 자체와 맞는 클립이면 그것도 인정 (동작 전용 쿼리)
                        vr2 = _vrel_fn(video_query, {"tags": video_tags}, spec["text"])
                        if vr2 is not None and vr2 > video_rel:
                            video_rel = vr2
                    video_match_ok = (video_rel is None or video_rel >= SUBTITLE_MATCH_MIN)
                    if not video_match_ok:
                        video_rec = None
                if video_rec:
                    ov_path = os.path.join(img_dir, "ov_%03d_%02d.png" % (i + 1, j + 1))
                    try:
                        render_overlay_still(slv, cut_no, total_cuts, ov_path,
                                             fallback=bool(board.get("fallback")), watermark=watermark,
                                             photo_text=photo_text)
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
                   "layout": str(slv.get("type") or ("photo" if is_photo else "")),
                   "cut_no": cut_no, "segment_idx": seg_idx}
            if is_photo:
                rec.update({"asset_id": photo_asset_id, "asset_kind": "photo",
                            "asset_url": str(slv.get("photo_url") or ""),
                            "query": str(slv.get("asset_query") or ""),
                            "tags": str(slv.get("asset_tags") or ""),
                            "relevance": slv.get("asset_relevance"),
                            "match_ok": bool(slv.get("match_ok")),
                            "reused": bool(slv.get("_reused")),
                            "rescued": bool(slv.get("_rescued")),
                            "photo_asset_id": photo_asset_id,
                            "photo_query": str(slv.get("asset_query") or ""),
                            "photo_tags": str(slv.get("asset_tags") or ""),
                            "photo_relevance": slv.get("asset_relevance"),
                            # v2.3.44 — 편 간 중복 방지 기록(used_media)용 사진 id·url·출처
                            "photo_url": str(slv.get("photo_url") or ""),
                            "photo_id": str(slv.get("photo_id") or photo_asset_id or ""),
                            "photo_source": str(slv.get("photo_source") or ""),
                            "photo_path": str(slv.get("photo") or "")})
                if is_ai:
                    rec.update({"asset_kind": "ai_explain", "photo_asset_id": "",
                                "ai_explain": True, "ai_engine": str(slv.get("ai_engine") or ""),
                                "ai_seconds": slv.get("ai_seconds"),
                                "ai_cost": int(slv.get("ai_cost") or 0),
                                "ai_paid": bool(slv.get("ai_paid")),
                                "ai_usd": float(slv.get("ai_usd") or 0.0),
                                "ai_prompt": str(slv.get("ai_prompt") or ""),
                                "ai_shot": str(slv.get("ai_shot") or ""),
                                # v2.3.73 — 연속 유사 구도 자동 수리로 0원 재구도 크롭한 컷이면 그 내역을 남긴다
                                "ai_shot_base": str(slv.get("ai_shot_base") or ""),
                                "ai_reframe": (dict(slv.get("ai_reframe")) if isinstance(slv.get("ai_reframe"), dict) else None),
                                "match_ok": True, "relevance": 1.0})
            else:
                rec.update({"asset_id": "", "asset_kind": "", "asset_url": "",
                            "query": "", "tags": "", "relevance": None,
                            "match_ok": False, "reused": False})
            # v2.3.72 — AI 그림이 아니라 0원 도면·시각화 그래픽으로 채운 컷(빼곡한 글자 카드 아님)
            if not is_ai and (spec.get("_narration_graphic") or slv.get("narration_graphic")):
                rec["narration_graphic"] = True
                rec["graphic_kind"] = str(slv.get("graphic_kind") or "")
                rec["graphic_path"] = str(slv.get("photo") or "")
                rec["ai_shot"] = str(slv.get("ai_shot") or "")
            if video_rec:
                n_video += 1
                rec["video"] = video_rec["path"]
                rec["video_url"] = str(video_rec.get("url") or "")
                rec["video_credit"] = str(video_rec.get("credit") or "")
                _cut_dur = float(spec["seg"].get("seg") or 0.0)
                _clip_dur = float(video_rec.get("duration") or 0.0)
                _fit = clip_fit(_cut_dur, _clip_dur)
                rec["video_motion"] = bool(_is_motion_cut)
                rec["video_fit"] = _fit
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
            item["camera"] = (str(slv.get("_ai_camera") or "") if (is_ai or spec.get("_image_led")) else "")
            # v2.3.65 — 머니체크 TV(지원금·절세·연금)도 정지 화면 금지: 도표·글자 컷마다 줌/패닝 방향을 돌린다
            #   (이어지는 컷끼리 같은 방향이 겹치지 않게 AI_EXPLAIN_CAMERAS 4방향 순환)
            if not item.get("camera") and curio is None and str(fmt or "") == "moneycheck":
                item["camera"] = curiosity_mod.ai_camera_for(cut_no - 1)
            item.pop("video", None)
            # v2.3.65 — 그림 우선 모드: 그 컷이 덮는 문장들을 그림 위 '짧은 콜아웃 배지'로 얹는다
            _callouts = spec.get("_callouts") or []
            if _callouts:
                _cdir = ensure_dir(os.path.join(folder, "callouts"))
                _cl_cues = []
                _item_dur = float(item.get("duration") or 0.0)
                for _ci, _co in enumerate(_callouts):
                    _cpath = os.path.join(_cdir, "callout_%03d_%02d.png" % (cut_no, _ci + 1))
                    try:
                        _cp, _pos = render_callout_png(_co.get("big") or "", _co.get("title") or "",
                                                       _cpath)
                    except Exception:
                        continue
                    _st = max(0.0, float(_co.get("start") or 0.0))
                    _en = min(max(0.1, _item_dur - 0.05), float(_co.get("end") or (_st + 1.0)))
                    if _en - _st < 0.25 or _item_dur <= 0.0:
                        continue
                    # v2.3.66 — 문장이 시작되는 그 순간 ease-out 슬라이드+페이드 인 · 끝날 때 페이드 아웃
                    _cue = motion_gfx_mod.cue_with_motion(
                        {"png": _cpath, "start": round(_st, 3), "end": round(_en, 3),
                         "x": _pos["x"], "y": _pos["y"]}, motion_gfx_mod.callout_motion())
                    _cl_cues.append(_cue)
                if _cl_cues:
                    item["cues"] = list(item.get("cues") or []) + _cl_cues
                    rec["calloutCount"] = len(_cl_cues)
                    motion_gfx_rep["calloutsAnimated"] += len(_cl_cues)
            if video_rec:
                item["video"] = video_rec["path"]
                try:
                    _sp = float((rec.get("video_fit") or {}).get("speed") or 1.0)
                except Exception:
                    _sp = 1.0
                if 0.5 < _sp < 0.999:
                    item["video_speed"] = _sp      # v2.3.39 — 짧은 클립을 천천히 재생해 컷 길이에 맞춤
                dur_item = float(item.get("duration") or 0.0)
                if dur_item <= 0:
                    dur_item = float(spec["seg"]["seg"]) + xf
                item["cues"] = list(item.get("cues") or []) + [
                    {"png": ov_path, "start": 0.0, "end": round(max(0.2, dur_item - 0.05), 3),
                     "x": 0, "y": 0}]
            # ============================================== v2.3.66 — 🎞 0원 모션그래픽 (머니체크 TV 막대그래프)
            #   도표.json 슬라이드 items 의 실제 값·항목명만 · 컷 대사가 말하는 문장 시각에 맞춰
            #   0 → 목표값 ease-out 상승 + 숫자 카운트업. 불확실·실패는 정지 도표+켄번즈 폴백(중단 0).
            if str(fmt or "") == "moneycheck" and not item.get("video"):
                try:
                    _seg = spec.get("seg") or {}
                    _nar_i = nar_all[i] if i < len(nar_all) else {}
                    _sents = motion_gfx_mod.cut_sentences(
                        _nar_i, _seg.get("start"), _seg.get("end"),
                        fallback_text=spec.get("text") or "",
                        cut_dur=float(item.get("duration") or 0.0))
                    _mg = motion_gfx_mod.build_moneycheck_motion(
                        item, slv, _sents, float(item.get("duration") or 0.0), folder, cut_no,
                        total_cuts, fallback=bool(board.get("fallback")), watermark=watermark,
                        photo_text=photo_text, log=log, should_stop=should_stop)
                    if _mg.get("applied"):
                        motion_gfx_rep["moneycheckBar"] += 1
                        motion_gfx_rep["moneycheckBarCuts"].append(
                            {"cut": cut_no, "scene": i + 1, "clipDur": _mg.get("clipDur"),
                             "matched": _mg.get("matched"), "total": _mg.get("total"),
                             "starts": _mg.get("starts")})
                        rec["motionGfx"] = "bar"
                        try:
                            log("머니체크 모션그래픽 컷 %d: 막대 %d/%d항목 대사 타이밍 상승+카운트업 (%.1f초 클립)"
                                % (cut_no, int(_mg.get("matched") or 0),
                                   int(_mg.get("total") or 0), float(_mg.get("clipDur") or 0.0)))
                        except Exception:
                            pass
                    else:
                        motion_gfx_rep["moneycheckBarSkipped"] += 1
                        _rs = str(_mg.get("reason") or "")
                        motion_gfx_rep["reasons"][_rs] = int(motion_gfx_rep["reasons"].get(_rs) or 0) + 1
                except InterruptedError:
                    raise
                except Exception as ex:
                    motion_gfx_rep["moneycheckBarSkipped"] += 1
                    motion_gfx_rep["reasons"]["error"] = int(motion_gfx_rep["reasons"].get("error") or 0) + 1
                    try:
                        log("머니체크 모션그래픽을 건너뜁니다(정지 도표+켄번즈 폴백): %s" % str(ex)[:120])
                    except Exception:
                        pass
            spec["_item"] = item
            spec["_cut_no"] = int(cut_no)
            cut_plan.append(item)
        if progress:
            progress((i + 1) * 100.0 / max(1, len(plan_specs)), "건강창고 다중 컷 %d/%d" % (i + 1, len(plan_specs)))
    # ============================================================== v2.3.72 — 대사 동기화 모션 오버레이 (0원)
    #   성재님 "그림이 움직임 같은 게, 아니면 화살표나 대사에 맞는 그림들이 더 들어가야 하거든" ·
    #   "대사에 맞는 그림 움직임이 나와야 된다고" — 무료 HF GPU가 실패해도 정지 켄번즈로 두지 않고,
    #   각 컷 문장의 start 타임스탬프에 맞춰 화살표·치수선·삼각 하이라이트·막대가 움직이는
    #   클립(item["video"])을 AI 그림·0원 도면 컷에 붙인다(12fps · 매우 빠름 · 추가 0원).
    motion_overlay_rep = {"enabled": False, "cuts": 0, "beats": 0, "types": [], "skipped": 0,
                          "reasons": {}}
    if no_stock and curio is not None and cut_plan:
        try:
            for i, specs in enumerate(plan_specs):
                nar_i = nar_all[i] if i < len(nar_all) else {}
                for spec in specs:
                    item = spec.get("_item")
                    if not isinstance(item, dict) or item.get("video"):
                        continue
                    slv = spec.get("slide") if isinstance(spec.get("slide"), dict) else {}
                    _ai_pic = bool(slv.get("ai_explain") and slv.get("photo")
                                   and os.path.isfile(str(slv.get("photo"))))
                    _gr_pic = bool(spec.get("_narration_graphic") or slv.get("narration_graphic"))
                    if not (_ai_pic or _gr_pic):
                        continue
                    seg = spec.get("seg") or {}
                    cut_dur = float(item.get("duration") or seg.get("seg") or 0.0)
                    if cut_dur <= 0.2:
                        continue
                    sents = motion_gfx_mod.cut_sentences(
                        nar_i, float(seg.get("start") or 0.0), float(seg.get("end") or (seg.get("start") or 0.0) + cut_dur),
                        fallback_text=spec.get("text") or "", cut_dur=cut_dur)
                    rep_m = narration_motion_mod.build_cut_motion(
                        str(item.get("image") or ""), sents, cut_dur, folder,
                        int(spec.get("_cut_no") or 0), log=log, should_stop=should_stop)
                    if rep_m.get("applied"):
                        item["video"] = rep_m["clip"]
                        item["motion_overlay"] = {"beats": int(rep_m.get("beats") or 0),
                                                   "types": list(rep_m.get("types") or []),
                                                   "seconds": float(rep_m.get("seconds") or 0.0)}
                        motion_overlay_rep["enabled"] = True
                        motion_overlay_rep["cuts"] += 1
                        motion_overlay_rep["beats"] += int(rep_m.get("beats") or 0)
                        for _t in (rep_m.get("types") or []):
                            if _t and _t not in motion_overlay_rep["types"]:
                                motion_overlay_rep["types"].append(_t)
                    else:
                        motion_overlay_rep["skipped"] += 1
                        _rs = str(rep_m.get("reason") or "x")[:40]
                        motion_overlay_rep["reasons"][_rs] = int(motion_overlay_rep["reasons"].get(_rs) or 0) + 1
            if motion_overlay_rep["cuts"]:
                try:
                    log(narration_motion_mod.motion_line(motion_overlay_rep))
                except Exception:
                    pass
        except InterruptedError:
            raise
        except Exception as ex:
            try:
                log("대사 동기화 모션 오버레이를 건너뜁니다: %s" % str(ex)[:100])
            except Exception:
                pass
    rep = multicut.report(cut_plan)
    # v2.3.90 — 🧮 시각 다양성 회계 (실사·도표·단순 글자 카드) — 글자 한 자만 다른 카드를 '고유 그림'으로 세지 않는다
    vis_div = {}
    try:
        from . import visual_mix as _vm
        vis_div = _vm.diversity_report(cut_images, fmt=fmt, audiobook=False, moneycheck=money_mode)
        log("시각 다양성: " + str(vis_div.get("line") or ""))
        for _w in (vis_div.get("warnings") or []):
            log("⚠ [시각 다양성] " + str(_w))
        if vis_div.get("blocked"):
            log("⚠ [시각 다양성 차단] " + " · ".join(vis_div.get("reasons") or []))
    except Exception as ex:
        try:
            log("시각 다양성 점검을 건너뜁니다: %s" % str(ex)[:100])
        except Exception:
            pass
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
    if no_stock:
        # v2.3.58 — 무료 스톡 0% 모드: 실사 자산 대신 AI 설명 그림 + 카드 기준으로 요약
        asset_line = ("무료 스톡 0%% 모드 자산: AI 설명 그림 %d컷(고유 %d · 재사용 %d) · 핵심 문구 카드·도표 %d컷 · "
                      "실사 스톡 0컷 (Pixabay 검색 0회)"
                      % (len(asset_cuts), unique_assets, reused_assets, max(0, len(cut_plan) - len(asset_cuts))))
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
    # v2.3.39 — 저일치도 목록(lowMatchScenes) · 동작 문장 영상 클립 비율
    low_match = []
    for c in asset_cuts:
        if c.get("match_ok"):
            continue
        low_match.append({"scene": int(c.get("scene") or 0) + 1,
                          "cut": int(c.get("cut_no") or 0),
                          "text": str(c.get("text") or "")[:120],
                          "query": str(c.get("query") or ""),
                          "tags": str(c.get("tags") or "")[:120],
                          "relevance": c.get("relevance")})
    video_ratio = round(n_video / float(max(1, len(asset_cuts))), 3)
    motion_video_cuts = sum(1 for c in asset_cuts if c.get("asset_kind") == "video" and c.get("video_motion"))
    try:
        log("건강창고 영상 클립: %d컷 (실사 컷의 %.1f%% · 동작 문장 우선 %d컷 · 목표 %d컷) · 저일치 %d컷 · 보조 검색어로 살림 %d컷"
            % (n_video, video_ratio * 100.0, motion_video_cuts, int(video_target),
               len(low_match), int(n_rescued)))
        if stock_video_on and asset_cuts and video_ratio < VIDEO_MIN_RATIO:
            log("⚠ [경고] 영상 클립 비율이 %.0f%% 아래입니다: %.1f%% (목표 25~35%%)"
                % (VIDEO_MIN_RATIO * 100.0, video_ratio * 100.0))
        for row in low_match[:6]:
            log("  저일치 장면 %d컷: %s → 선택 태그 [%s] (일치 %.2f)"
                % (row["scene"], row["text"][:40], row["tags"][:60],
                   float(row["relevance"] or 0.0)))
    except Exception:
        pass
    if blank_fixed or blank_unfixed:
        try:
            log("백지·단색 컷 문지기: 글자 카드로 교체 %d컷 · 남은 백지 %d컷"
                % (blank_fixed, len(blank_unfixed)))
        except Exception:
            pass
    # v2.3.60 — 렌더된 컷 PNG·카드가 아니라 '밑에 깔린 실제 원본 그림(해시/파일명)' 기준 반복 가드
    src_image = {"uniqueSourceImageCount": 0, "repeatedSourceImageCount": 0,
                 "maxConsecutiveSameSource": 0, "sourceImageCutCount": 0,
                 "sourceImageSceneCount": 0, "sceneCount": len(scene_plan),
                 "sourceSceneCoverage": 0.0, "sourceImageRatio": 0.0,
                 "noStock": bool(no_stock), "blocked": False, "reasons": [], "repeats": [],
                 "line": ""}
    try:
        if _qg is not None and hasattr(_qg, "source_image_report"):
            src_image = _qg.source_image_report(cut_images, scene_count=len(scene_plan),
                                                no_stock=bool(no_stock),
                                                curiosity=(curio is not None))
            log("원본 그림 반복 가드: " + str(src_image.get("line") or ""))
            if src_image.get("blocked"):
                log("⚠ [원본 그림 반복] " + " · ".join(src_image.get("reasons") or [])
                    + " — 검수보고에 경고·업로드 차단으로 남김")
    except Exception as ex:
        try:
            log("원본 그림 반복 점검을 건너뜁니다: %s" % str(ex)[:100])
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
            "assetLine": asset_line,
            "lowMatchScenes": low_match, "lowMatchCount": len(low_match),
            "rescuedCuts": int(n_rescued), "videoRatio": video_ratio,
            "videoTarget": int(video_target), "motionVideoCuts": motion_video_cuts,
            "paidAiCount": int(ai_report.get("paidGenerated") or 0),
            "paidAiUsd": round(float(ai_report.get("paidUsd") or 0.0), 4),
            "paidAiWon": int(ai_report.get("paidWon") or 0),
            "blankFixed": int(blank_fixed), "blankUnfixed": blank_unfixed,
            "blankFrameCount": len(blank_unfixed),
            "noStock": bool(no_stock), "aiReused": int(ai_report.get("reused") or 0),
            "uniqueSourceImageCount": int(src_image.get("uniqueSourceImageCount") or 0),
            "repeatedSourceImageCount": int(src_image.get("repeatedSourceImageCount") or 0),
            "maxConsecutiveSameSource": int(src_image.get("maxConsecutiveSameSource") or 0),
            "sourceImageBlocked": bool(src_image.get("blocked")),
            "perceptualDuplicateCount": int(src_image.get("perceptualDuplicateCount") or 0),
            "perceptualPairs": list(src_image.get("perceptualPairs") or []),
            "imageLed": image_led,
            "sourceImage": src_image,
            "motionGfx": motion_gfx_rep,
            "motionOverlay": motion_overlay_rep,
            "narrationGraphics": graphic_report,
            "similarRepair": similar_repair_rep,
            "visualDiversity": vis_div,
            "moneyGuard": money_guard,
            "moneyPool": {"target": int(money_pool.get("target") or 0),
                          "photos": len(money_pool.get("photos") or []),
                          "keywords": len(money_pool.get("keywords") or []),
                          "stats": (money_pool.get("stats") or {})},
            "aiExplain": ai_report}
    board["cuts"] = {"count": len(cut_plan), "maxSeg": rep["maxSeg"], "avgSeg": rep["avgSeg"],
                     "photos": n_photo, "diagrams": n_diagram, "videos": n_video,
                     "uniqueAssets": unique_assets, "totalCuts": len(cut_plan),
                     "reusedAssets": reused_assets, "subtitleMatchRate": subtitle_match_rate,
                     "videoRatio": video_ratio, "lowMatchScenes": low_match,
                     "noStock": bool(no_stock), "aiExplain": ai_report,
                     "motionGfx": motion_gfx_rep,
                     "motionOverlay": motion_overlay_rep,
                     "narrationGraphics": graphic_report,
                     "similarRepair": similar_repair_rep,
                     "uniqueSourceImageCount": int(src_image.get("uniqueSourceImageCount") or 0),
                     "repeatedSourceImageCount": int(src_image.get("repeatedSourceImageCount") or 0),
                     "maxConsecutiveSameSource": int(src_image.get("maxConsecutiveSameSource") or 0),
                     "visualDiversity": vis_div}
    try:
        from .util import write_json
        write_json(os.path.join(folder, "도표.json"), board)
    except Exception:
        pass
    return cut_images, cut_plan, info


def cut_summary(info):
    info = info or {}
    if info.get("noStock"):
        # v2.3.58 — 무료 스톡 0% 모드: AI 설명 그림 + 핵심 문구 카드 기준 요약
        _ai = info.get("aiExplain") or {}
        _n_ai = int(_ai.get("generated") or 0)
        _n_cards = max(0, int(info.get("cuts") or 0) - _n_ai)
        base = ("%d장면 → %d컷 (평균 %.1f초 · 최대 %.1f초 · AI 설명 그림 %d컷(재사용 %d) · 핵심 문구 카드·도표 %d컷 · 실사 스톡 0컷 · 연속 중복 %d건)"
                % (int(info.get("scenes") or 0), int(info.get("cuts") or 0),
                   float(info.get("avgSeg") or 0.0), float(info.get("maxSeg") or 0.0),
                   _n_ai, int(_ai.get("reused") or 0), _n_cards, int(info.get("dupes") or 0)))
        _led = info.get("imageLed") or {}
        if _led.get("enabled"):
            base += (" · 장면 그림 우선: AI 그림 %d컷 · 챕터 카드 %d컷(%.0f%%) · 그림 위 콜아웃 %d개"
                     % (int(_led.get("imageCuts") or 0), int(_led.get("cardCuts") or 0),
                        float(_led.get("cardRatio") or 0.0) * 100.0, int(_led.get("callouts") or 0)))
        return base
    base = ("%d장면 → %d컷 (평균 %.1f초 · 최대 %.1f초 · 실사 %d컷 · 도표 %d컷 · 연속 중복 %d건)"
            % (int(info.get("scenes") or 0), int(info.get("cuts") or 0),
               float(info.get("avgSeg") or 0.0), float(info.get("maxSeg") or 0.0),
               int(info.get("photos") or 0), int(info.get("diagrams") or 0),
               int(info.get("dupes") or 0)))
    if int(info.get("videos") or 0) > 0:
        base += " · 실사 동영상 %d컷" % int(info.get("videos") or 0)
    if info.get("videoRatio") is not None:
        base += " (%d%% · 동작 문장 우선 %d컷)" % (int(round(float(info.get("videoRatio") or 0.0) * 100)),
                                               int(info.get("motionVideoCuts") or 0))
    if int(info.get("lowMatchCount") or 0) > 0:
        base += " · 저일치 %d컷" % int(info.get("lowMatchCount") or 0)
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


def chapter_markers(scene_plan, scenes, xfade=None):
    """설명란 타임스탬프 — 장면(도표) 제목이 바뀌는 지점."""
    xf = float(XFADE_CUT if xfade is None else xfade)
    scenes = list(scenes or [])
    out = []
    acc = 0.0
    last = None
    for i, sc in enumerate(scene_plan or []):
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        # v2.3.76 — 글자 수 컷으로 낱말 중간을 자르지 않는다('…평범한 4도어 세' → 어절 경계)
        name = shorten_words(meta.get("heading") or slide_heading(meta.get("slide"), i)
                             or ("장면 %d" % (i + 1)), 24)
        if last is None or name != last:
            out.append({"t": int(round(acc)), "label": name, "scene": i, "sub": ""})
            last = name
        acc += max(0.0, float((sc or {}).get("duration") or 0.0) - xf)
    if not out and scenes:
        out.append({"t": 0, "label": shorten_words(scenes[0].get("heading") or "건강 도표", 24),
                    "scene": 0, "sub": ""})
    return out


# ------------------------------------------------------------------ 안내문 · 메타
HEALTH_DISCLAIMER = ("※ '알고보면 TV'의 영상은 건강·운동 정보를 소개하는 참고 자료이며, 의학적 진단이나 치료를 대신하지 않습니다. "
                     "통증이 있거나 질환이 있다면 운동 전에 의사·전문가와 상담하세요.")
HEALTH_AI_NOTICE = ("[안내] '알고보면 TV'의 도표·스틱맨 그림은 프로그램이 코드로 직접 그렸고(0원), 목소리는 AI로 만들었습니다. "
                    "화면의 수치는 공개 자료·권장 기준을 바탕으로 재구성했으며, 일부는 예시 수치로 표시했습니다.")
# v2.3.92 — 머니체크 TV 전용 고지 (건강 모드 잔재 문구 제거)
MONEYCHECK_DISCLAIMER = ("※ '%s'는 생활 경제 정보를 알기 쉽게 정리해 드리는 채널입니다. 화면의 금액·비율·기준은 공개 자료를 "
                         "바탕으로 한 예시이며, 실제 금액·자격·조건은 개인 상황과 해당 연도 기준에 따라 달라질 수 있습니다.")
MONEYCHECK_AI_NOTICE = ("[안내] '%s'의 도표·도식은 프로그램이 코드로 직접 그렸고(0원), 목소리는 AI로 만들었습니다. "
                        "화면의 수치는 공개 자료를 바탕으로 재구성했으며, 일부는 예시 수치입니다.")


def moneycheck_notices(channel="머니체크 TV"):
    ch = _s(channel or "머니체크 TV", 20) or "머니체크 TV"
    return [MONEYCHECK_DISCLAIMER % ch, MONEYCHECK_AI_NOTICE % ch]


def moneycheck_ai_notice(channel="머니체크 TV"):
    ch = _s(channel or "머니체크 TV", 20) or "머니체크 TV"
    return MONEYCHECK_AI_NOTICE % ch


def health_disclaimer(channel=DEFAULT_CHANNEL_NAME, topic=""):
    """v2.3.45 — 채널별 면책 문구 (회사 이름 하드코딩 제거)."""
    ch = _s(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    ex = is_exercise_topic(topic, "")
    tail = ("통증이 있거나 질환이 있다면 운동 전에 의사·전문가와 상담하세요." if ex else
            "증상이 있거나 복용 중인 약이 있다면 의사·전문가와 상담하세요.")
    return ("※ '%s'의 영상은 건강·생활 정보를 소개하는 참고 자료이며, 의학적 진단이나 치료를 대신하지 않습니다. " % ch) + tail


def health_ai_notice(channel=DEFAULT_CHANNEL_NAME):
    ch = _s(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    return ("[안내] '%s'의 도표·그림은 프로그램이 코드로 직접 그렸고(0원), 목소리는 AI로 만들었습니다. " % ch +
            "화면의 수치는 공개 자료·권장 기준을 바탕으로 재구성했으며, 일부는 예시 수치로 표시했습니다.")


def notices(channel=DEFAULT_CHANNEL_NAME, topic="", preset=""):
    # v2.3.50 — 일상·도시 원리 프리셋(또는 도시·시설 주제)은 전용 고지(실사 스토어·수치 예시)
    if curiosity_mod.is_curiosity_preset(preset) or curiosity_mod.is_curiosity_topic(topic):
        return curiosity_mod.notices(channel)
    # v2.3.92 — 머니체크 TV: 건강 모드 면제 문구('건강·생활 정보 … 의학적 진단·치료를 대신하지 않습니다')를
    #   빼고 생활경제 채널 고지로 바꾼다 (2027-01-02 외래진료 편 설명란에 건강 문구가 남았다).
    if fmt_of_channel(preset, topic, "", channel) == "moneycheck":
        return moneycheck_notices(channel)
    return [health_disclaimer(channel, topic), health_ai_notice(channel)]


def ai_notice(channel=DEFAULT_CHANNEL_NAME, preset=""):
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.ai_notice(channel)
    if fmt_of_channel(preset, "", "", channel) == "moneycheck":
        return moneycheck_ai_notice(channel)
    return health_ai_notice(channel)


def alt_title_hint(preset=""):
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.title_hint()
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목. '숫자 + 질문'형"
            "(예: '스쿼트 10주, 왜 3배 차이 날까?'), 'A vs B'형, '한 번에 끝내는 ~ 루틴'형 중 하나로 만든다. "
            "각 32자 이내, 낚시·자극 표현·질병 완치 표현 금지.")


def thumbnail_hint(topic="", title="", channel=DEFAULT_CHANNEL_NAME, handle=CHANNEL_HANDLE, preset=""):
    """썸네일 문구 지시 — v2.3.45: 비운동 주제엔 운동 상투어·자세·세트 예시를 넣지 않는다."""
    ch = _s(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.thumbnail_hint(ch)     # v2.3.50 — 큰 숫자+핵심어 2줄
    ex = is_exercise_topic(topic, title)
    base = ("thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄. "
            "질병 치료·완치 표현은 쓰지 않는다. 썸네일 왼쪽 위 태그에는 채널 이름 '%s'를 쓴다." % ch)
    if ex:
        return ("thumbnail_lines는 핵심 자세·숫자·루틴을 담은 굵은 카피 1~2줄(각 10자 이내). "
                "예: '10초 × 6세트', '무릎? 엉덩이?'. " + base)
    a, b = _ab_pair(topic or title)
    if a and b:
        if is_supplement_topic(topic or title):
            body = ("thumbnail_lines는 '%s vs %s'처럼 두 제품·방법의 이름과 실제 비교 키워드 1~2줄(각 10자 이내). "
                    "예: '%s vs %s', '%s'. 운동·자세·세트·루틴 같은 운동 상투어는 절대 쓰지 않는다. "
                    % (a, b, a, b, AB_THUMB_KEYWORDS))
        else:
            # v2.3.89 — 영양제 비교가 아니면 흡수율·가격·부작용 예시를 넣지 않는다
            body = ("thumbnail_lines는 '%s vs %s' 또는 주제의 핵심 숫자·변화를 담은 굵은 카피 1~2줄(각 10자 이내). "
                    "예: '%s vs %s', '%s'. 영양제·건강식품 비교 문구는 절대 쓰지 않는다. "
                    % (a, b, a, b, _ab_compare_keywords(topic or title)))
    elif fmt_of_channel(preset, topic, title, channel) == "moneycheck":
        # v2.3.89 — 머니체크 TV: 금액·퍼센트·변화 중심 카피, 영양제·식품·운동 문구 금지
        body = ("thumbnail_lines는 주제의 핵심 숫자·금액·변화(예: '월 5만 원 더', '3.5%→4.0%')를 담은 굵은 카피 1~2줄(각 10자 이내). "
                "영양제·식품·운동·질환 문구는 절대 쓰지 않는다. ")
    else:
        body = ("thumbnail_lines는 주제의 핵심 숫자·음식·영양제·기준을 담은 굵은 카피 1~2줄(각 10자 이내). "
                "운동·자세·세트·루틴 같은 운동 상투어는 절대 쓰지 않는다. ")
    return body + base


def meta_prompt_extra(topic="", title="", channel=DEFAULT_CHANNEL_NAME, handle=CHANNEL_HANDLE, preset=""):
    """메타 프롬프트 보강 — v2.3.45: 채널 이름·주제 유형(운동/비운동)을 동적으로."""
    ch = _s(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    hd = str(handle or "").strip() or (CHANNEL_HANDLE if ch == DEFAULT_CHANNEL_NAME else "")
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.meta_prompt_extra(ch)     # v2.3.50 — 일상·도시 원리
    ex = is_exercise_topic(topic, title)
    if ex:
        kw = ("- 이 영상은 스틱맨 자세 도해와 비교 도표로 설명하는 건강·운동 영상이다. 제목·설명·태그에 "
              "'스쿼트', '플랭크', '루틴', '자세', '홈트', '30일 루틴', '건강운동' 같은 검색어를 자연스럽게 넣는다.\n")
    else:
        a, b = _ab_pair(topic or title)
        if a and b:
            if is_supplement_topic(topic or title):
                kw = ("- 이 영상은 '%s vs %s' 비교 영상이다. 제목·설명·태그에 '%s', '%s', '흡수율', '가격', '부작용', "
                      "'비교' 같은 검색어를 자연스럽게 넣는다. 운동·자세·루틴·세트 같은 단어는 넣지 않는다.\n" % (a, b, a, b))
            else:
                kw = ("- 이 영상은 '%s vs %s' 비교 영상이다. 제목·설명·태그에 '%s', '%s', '%s' 같은 검색어를 "
                      "자연스럽게 넣는다. 영양제·식품 비교 단어는 넣지 않는다. 운동·자세·루틴·세트 같은 단어도 넣지 않는다.\n"
                      % (a, b, a, b, _ab_compare_keywords(topic or title)))
        elif fmt_of_channel(preset, topic, title, channel) == "moneycheck":
            kw = ("- 이 영상은 연금·보험료·세금·지원금 같은 생활 금융 정보 영상이다. 제목·설명·태그에 주제 핵심어와 "
                  "금액·퍼센트를 자연스럽게 넣는다. 영양제·식품·운동·질환 단어는 넣지 않는다.\n")
        else:
            kw = ("- 이 영상은 식습관·영양제·혈관·신장 같은 건강 정보 영상이다. 제목·설명·태그에 주제 핵심어를 "
                  "자연스럽게 넣는다. 운동·자세·루틴·세트 같은 단어는 넣지 않는다.\n")
    who = ("- 채널 이름은 '%s'(%s)다. 설명란 첫 줄에 %s 채널임이 드러나게 쓴다.\n" % (ch, hd, ch)) if hd else \
        ("- 채널 이름은 '%s'다. 설명란 첫 줄에 %s 채널임이 드러나게 쓴다.\n" % (ch, ch))
    if fmt_of_channel(preset, topic, title, channel) == "moneycheck":
        # v2.3.92 — 머니체크 TV 설명란에 건강 모드 문구가 새지 않게 (외래진료 편: '참고용 건강 정보·의학적 진단·치료')
        dis = ("- 설명란에 '이 영상은 생활 경제 정보를 정리한 것이며, 실제 금액·자격·조건은 개인 상황과 "
               "해당 연도 기준에 따라 달라질 수 있다'는 안내를 한 줄 밝힌다. 건강·의학 면제 문구는 쓰지 않는다.\n")
    else:
        dis = "- 설명란에 '이 영상은 참고용 건강 정보이며 의학적 진단·치료를 대신하지 않는다'는 안내를 한 줄 밝힌다.\n"
    return (who + kw +
            dis +
            "- 질병의 치료·완치·예방 효능을 단정하는 표현과 자극적 단어(충격·경악·소름)는 쓰지 않는다.\n"
            "- pinned_comment(고정댓글)는 저장용 5줄 체크표(1.~5. 각 34자 이내) + 줄바꿈 + "
            "댓글 유도 질문 1줄(예: 몇 번이 제일 헷갈리셨나요?) 형식으로 쓴다.")


def first_comment(title="", url="", preset=""):
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.first_comment(title, url, preset)
    if str(title or "").strip() and not is_exercise_topic(title, ""):
        return ("오늘 영상의 기준, 몇 번이 제일 헷갈리셨나요? "
                "궁금한 점은 댓글로 남겨 주시면 다음 편에서 이어서 다뤄 보겠습니다. "
                "끝까지 봐 주셔서 고맙습니다.")
    return ("오늘 영상의 루틴, 몇 세트까지 해 보셨나요? "
            "어려운 동작이나 궁금한 점은 댓글로 남겨 주시면 다음 편에서 이어서 다뤄 보겠습니다. "
            "끝까지 봐 주셔서 고맙습니다.")


def hashtags(preset="", topic="", title="", channel=DEFAULT_CHANNEL_NAME):
    ch = channel or DEFAULT_CHANNEL_NAME
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.hashtags(ch)     # v2.3.50 — 일상·도시 원리 해시태그
    ex = is_exercise_topic(topic, title, preset=normalize_preset(preset))
    if ex:
        base = ["#건강", "#운동", "#홈트", "#자세교정", "#루틴"]
    else:
        a, b = _ab_pair(topic or title)
        _mc = fmt_of_channel(normalize_preset(preset), topic, title, channel) == "moneycheck"
        if a and b:
            base = ["#머니체크TV" if _mc else "#건강정보", "#" + re.sub(r"\W+", "", a), "#" + re.sub(r"\W+", "", b),
                    "#흡수율비교" if is_supplement_topic(topic or title) else "#비교"]
        elif _mc:
            base = ["#머니체크TV", "#생활경제", "#월급", "#보험료", "#절세"]
        else:
            base = ["#건강정보", "#식습관", "#혈관건강", "#신장건강"]
    tags = [t for t in base if t and t != "#"]
    ch_tag = "#" + re.sub(r"\s+", "", ch)
    if ch_tag not in tags:
        tags = tags[:4] + [ch_tag] if ex else [ch_tag] + tags
    return tags[:5] if not ex else tags


def playlist(preset="", topic="", channel=""):
    ch = str(channel or "").strip()
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.playlist()     # v2.3.50 — 일상·도시 원리
    if ch and ch != DEFAULT_CHANNEL_NAME:
        return ch
    ex = is_exercise_topic(topic, "", preset=normalize_preset(preset))
    return "건강·운동 도표" if ex else "건강 정보"


def clean_thumbnail_copy(lines, alt, tag, subject, topic="", title="", channel_name="", preset=""):
    """v2.3.45 — 비운동 주제 썸네일 문구 정화.

    · 운동·자세 상투어('10초 6세트', '바른 자세', '건강 루틴') 제거
    · 태그·주제 문구에 섞인 채널 이름(예: '알고보면 TV') 제거 — 채널 이름은 배지로 따로 찍힌다.
    · A vs B 주제면 ['A vs B', '흡수율·가격·부작용 비교']로 정리
    v2.3.50 — 일상·도시 원리 프리셋이면 '큰 숫자 + 핵심어' 2줄 + 질문 2줄로 정리한다.
    """
    topic_txt = str(topic or title or "")
    if curiosity_mod.is_curiosity_preset(preset):
        return curiosity_mod.clean_thumbnail_copy(lines, alt, tag, subject, topic=topic_txt,
                                                 title=title, channel_name=channel_name)
    if is_exercise_topic(topic_txt):
        return list(lines or []), list(alt or []), str(tag or ""), str(subject or "")
    ch_full = str(channel_name or "").strip()
    ch_short = channel_badge(ch_full) if ch_full else ""

    def _strip_channel(s):
        t = str(s or "")
        for w in (ch_full, DEFAULT_CHANNEL_NAME, ch_short, "알고보면", "건강창고"):
            if w:
                t = t.replace(w, "")
        return t

    a, b = _ab_pair(topic_txt)
    supp = is_supplement_topic(topic_txt)

    def _clean_lines(arr):
        out = []
        for x in (arr or []):
            v = scrub_exercise_jargon(_strip_channel(x))
            if not supp and any(w in v for w in ("흡수율", "부작용", "함량", "순도", "복용법", "영양제", "섭취")):
                # v2.3.89 — 영양제 주제가 아니면 영양제 문구가 든 썸네일 줄은 버린다
                continue
            v = re.sub(r"\s+", " ", v).strip(" ·|,-—")
            if v:
                out.append(_s(v, 16))
                if len(out) >= 2:
                    break
        if a and b:
            joined = " ".join(out)
            has_ab = (a in joined and b in joined)
            has_cmp = any(k in joined for k in _ab_compare_words(topic_txt))
            if not (has_ab and has_cmp):
                out = ["%s vs %s" % (a, b), _ab_compare_keywords(topic_txt)]
        if not out:
            out = _default_thumb_lines(topic_txt)
        return out[:2]

    lines2 = _clean_lines(lines)
    alt2 = _clean_lines(alt)
    if alt2 == lines2 and lines2:
        alt2 = list(reversed(lines2))
    tag2 = scrub_exercise_jargon(_strip_channel(tag))
    if len(re.sub(r"[^가-힣A-Za-z]", "", tag2)) < 2:
        tag2 = _topic_short(topic_txt, 26)
    subject2 = scrub_exercise_jargon(_strip_channel(subject))
    if len(re.sub(r"[^가-힣A-Za-z]", "", subject2)) < 2:
        subject2 = _topic_short(topic_txt, 26)
    return lines2, alt2, tag2, subject2


def _topic_short(topic="", limit=26):
    """주제 제목 → 태그·주제명용 짧은 말 (쉼표·물음표 앞까지 \"A vs B\" 유지)."""
    t = re.sub(r"\s+", " ", str(topic or "")).strip()
    low = t.lower()
    if " vs " in low:
        i = low.index(" vs ")
        left = t[:i].strip()
        right = re.split(r"[,?—\-]", t[i + 4:])[0].strip()
        s = ("%s vs %s" % (left, right)).strip()
    else:
        s = re.split(r"[,?—\-\[\(]", t)[0].strip()
    if len(s) > limit:
        s = s[:limit].rstrip(" ,·-")
    return s or _s(t, limit)


def _default_thumb_lines(topic=""):
    """비운동 주제 기본 썸네일 2줄 — 제목을 10자 안팎 두 줄로 깔끔하게 쪼갠다."""
    t = _s(topic, 30).replace("?", "").replace("!", "").strip()
    if not t:
        return ["오늘의 건강 정보"]
    a, b = _ab_pair(t)
    if a and b:
        return ["%s vs %s" % (a, b), _ab_compare_keywords(t)]
    if len(t) <= 10:
        return [t]
    words = t.split(" ")
    best = None
    for k in range(1, len(words)):
        left = " ".join(words[:k])
        right = " ".join(words[k:])
        score = max(len(left), len(right))
        if best is None or score < best[0]:
            best = (score, left, right)
    if best and best[0] <= 14:
        return [_s(best[1], 14), _s(best[2], 14)]
    mid = (len(t) + 1) // 2
    return [_s(t[:mid], 12), _s(t[mid:], 12)]


def brand_palette():
    # v2.3.92 — 공개 팔레트 계약(themes=[dark, ivory])은 그대로, 머니체크 라이트 슬레이트는 따로 노출
    return {"themes": ["dark", "ivory"], "dark": dict(THEMES["dark"]), "ivory": dict(THEMES["ivory"]),
            "slate": dict(THEMES["slate"]), "moneycheckTheme": "slate",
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
