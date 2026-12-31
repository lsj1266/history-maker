# -*- coding: utf-8 -*-
"""v2.3.0 — 「웹툰·실화 스토리」 모드.

역사 다큐(밝은 현대 다큐 일러스트)와 나란히 쓰는 두 번째 제작 모드다.
 · 한국 웹툰(2D 일러스트) 화풍 — 무료 AI(Pollinations FLUX)·유료 AI(Nano Banana) 공용 문구
 · 1인칭 이슈·실화 스토리텔링 대본 규칙 (+ '사업·장부 팩트 분석' 프리셋)
 · 허위사실 방지 설명란(창작 고지) 문구
 · 모드별 전용 유튜브 채널 슬롯 이름

이 모듈은 순수 문자열·계산만 둔다(서버·UI 없이 시험 가능).
"""
import re

from . import stickman as stick_mod
from . import sleep as sleep_mod
from . import chart as chart_mod
from . import infographic as info_mod
from . import health as health_mod
from . import essay as essay_mod

MODE_HISTORY = "history"
MODE_STORY = "story"
MODE_STICKMAN = "stickman"
MODE_SLEEP = "sleep"
MODE_CHART = "chart"
MODE_INFOGRAPHIC = "infographic"
MODE_HEALTH = "health"
MODE_ESSAY = "essay"
MODES = (MODE_HISTORY, MODE_STORY, MODE_STICKMAN, MODE_SLEEP, MODE_CHART, MODE_INFOGRAPHIC,
         MODE_HEALTH, MODE_ESSAY)
MODE_LABEL = {MODE_HISTORY: "역사 다큐 (밝은 현대 다큐 일러스트)",
              MODE_STORY: "현대 인생사연 (시니어·가족·노후)",
              MODE_STICKMAN: "스틱맨 비교·설명 (0원 벡터)",
              MODE_SLEEP: "수면 낭독 (0원 잠잘 때 듣는 긴 이야기)",
              MODE_CHART: "랭킹·비교 차트 (0원 움직이는 그래프)",
              MODE_INFOGRAPHIC: "인포그래픽 다큐 (요약카드·핵심라벨)",
              MODE_HEALTH: "건강·운동 도표 (0원 스틱맨·도표 · 알고보면 TV)",
              MODE_ESSAY: "📚 교양·철학 만화 정리 (이클립스식 다크 일러스트 비교)"}
MODE_SHORT = {MODE_HISTORY: "역사 다큐", MODE_STORY: "현대 인생사연",
              MODE_STICKMAN: "스틱맨 비교", MODE_SLEEP: "수면 낭독", MODE_CHART: "랭킹 차트",
              MODE_INFOGRAPHIC: "인포그래픽 다큐", MODE_HEALTH: "건강 도표",
              MODE_ESSAY: "교양 만화"}
MODE_EMOJI = {MODE_HISTORY: "🏛️", MODE_STORY: "🏢", MODE_STICKMAN: "🏃",
              MODE_SLEEP: "🌙", MODE_CHART: "📊", MODE_INFOGRAPHIC: "📋", MODE_HEALTH: "💪",
              MODE_ESSAY: "📚"}
# 모드별 출력 폴더(영상 폴더 아래) — 결과물이 섞이지 않게
MODE_DIR = {MODE_HISTORY: "", MODE_STORY: "인생사연", MODE_STICKMAN: "스틱맨",
            MODE_SLEEP: "수면낭독", MODE_CHART: "랭킹차트", MODE_INFOGRAPHIC: "인포그래픽다큐",
            MODE_HEALTH: "건강창고", MODE_ESSAY: "교양만화"}
# 모드별 유튜브 채널 슬롯(토큰 파일) — 채널이 섞이지 않게 1:1로 묶는다
MODE_TOKEN = {MODE_HISTORY: "youtube_token_history.json",
              MODE_STORY: "youtube_token_story.json",
              MODE_STICKMAN: "youtube_token_stickman.json",
              MODE_SLEEP: "youtube_token_sleep.json",
              MODE_CHART: "youtube_token_chart.json",
              MODE_INFOGRAPHIC: "youtube_token_infographic.json",
              MODE_HEALTH: "youtube_token_health.json",
              MODE_ESSAY: "youtube_token_essay.json"}
# v2.3.29 — health 모드는 '건강창고' 별도 채널 — 역사창고(history) 토큰으로 절대 대신 올리지 않는다.
# v2.3.80 — story(현대 인생사연)는 1호 알고보면 TV 채널로 올린다. 전용 story 슬롯(youtube_token_story.json)이
#   아직 연결돼 있지 않으면 1호 알고보면 TV 슬롯(health → youtube_token_health.json)을 그대로 쓴다.
#   (v2.3.78~79에서 1호가 시니어 사연으로 전환되며 로컬 완성편 업로드가 oauth_missing 으로 막힌 결함 수리.
#    전용 story 토큰이 따로 생기면 그 파일을 우선한다 · 머니체크 TV 등 다른 채널은 이 폴백을 쓰지 않는다)
MODE_TOKEN_FALLBACK = {MODE_SLEEP: MODE_HISTORY, MODE_INFOGRAPHIC: MODE_HISTORY,
                       MODE_STORY: MODE_HEALTH}
LEGACY_TOKEN = "youtube_token.json"

# v2.3.28 — 구독 전환 3대 기준 중 '시리즈·습관형 대본/엔딩' + '실용/생활 연결' 요구 문장.
#   모든 모드의 대본 규칙 뒤에 붙는다(수면 낭독은 잔잔한 흐름을 위해 별도 문장 사용).
SERIES_RULES = """[시리즈·습관형 마무리 — 구독 전환 기준]
- 마지막 문장은 억지 '구독과 좋아요' 홍보가 아니라 **다음 편 예고 또는 이 시리즈의 다른 이야기**로 자연스럽게 잇는 1문장 클로징으로 끝낸다. (예: "다음 편에서는 ~을 다룹니다.", "이 시리즈의 다른 이야기에서도 이어집니다.")
- 도입부와 마무리에서 오늘날 시청자의 삶·돈·습관과 연결되는 한 줄을 자연스럽게 넣는다. (예: "그래서 오늘 우리의 ~도 그렇습니다.")
- 단발성 사건보다 시리즈로 묶기 좋은 주제('왜 ~했을까?', 'A vs B', '한 편에 끝내는 ~')를 우선한다.
- **[일상 체감 숫자 비유 — 필수]** 추상 수치만 말하지 말고 시청자가 바로 체감할 일상 비교로 바꿔 말한다. (예: "지름 3.2m" → "2.4평 원룸보다 작은 공간", "영하 57도" → "우리 집 냉동실보다 39도 더 추운 밤", "보일러 온도를 올리듯")
- 실제 문헌·사료·통계·연구명은 [자료]에 있는 것만 인용한다.
"""


def normalize_mode(mode, default=MODE_HISTORY):
    m = str(mode or "").strip().lower()
    if m in ("fitness_board", "fitness-board", "fitness", "건강", "건강시간", "건강창고",
             "알고보면", "알고보면 tv", "알고보면 도표", "알고보면도표", "알고보면 스튜디오",
             "건강 도표", "건강도표", "운동", "헬스", "체육"):
        return MODE_HEALTH
    if m in ("교양", "교양만화", "교양 만화", "교양·철학 만화", "교양·철학 만화 정리",
             "교양·철학", "철학", "철학 만화", "만화", "eclipse", "이클립스", "에세이",
             "essay_mode"):
        return MODE_ESSAY
    return m if m in MODES else (default if default in MODES else MODE_HISTORY)


def is_story(mode):
    return normalize_mode(mode) == MODE_STORY


def is_stickman(mode):
    return normalize_mode(mode) == MODE_STICKMAN


def is_sleep(mode):
    """v2.3.23 — 🌙 0원 수면 낭독 모드."""
    return normalize_mode(mode) == MODE_SLEEP


def is_chart(mode):
    """v2.3.23 — 📊 0원 랭킹·비교 차트 모드."""
    return normalize_mode(mode) == MODE_CHART


def is_infographic(mode):
    """v2.3.28 — 📋 인포그래픽 다큐 (요약카드·핵심라벨) 모드."""
    return normalize_mode(mode) == MODE_INFOGRAPHIC


def is_health(mode):
    """v2.3.29 — 💪 건강·운동 스틱맨·도표 (0원 · 코드 직접 렌더링 · 건강창고) 모드."""
    return normalize_mode(mode) == MODE_HEALTH


def is_essay(mode):
    """v2.3.34 — 📚 교양·철학 만화 정리 (이클립스식 다크 일러스트 비교) 모드."""
    return normalize_mode(mode) == MODE_ESSAY


def is_zero_cost(mode):
    """AI 그림을 쓰지 않는 0원 모드(스틱맨·수면 낭독·랭킹 차트·건강 도표·교양 만화)."""
    return normalize_mode(mode) in (MODE_STICKMAN, MODE_SLEEP, MODE_CHART, MODE_HEALTH,
                                    MODE_ESSAY)


def is_text_mode(mode):
    """화면 자막을 쓰는 모드(웹툰 스토리·스틱맨·인포그래픽 다큐·건강창고 도표·교양 만화)."""
    return normalize_mode(mode) in (MODE_STORY, MODE_STICKMAN, MODE_INFOGRAPHIC, MODE_HEALTH,
                                    MODE_ESSAY)


def has_presets(mode):
    """모드에 고를 프리셋이 있는지(역사 다큐만 없음)."""
    return normalize_mode(mode) in (MODE_STORY, MODE_STICKMAN, MODE_SLEEP, MODE_CHART,
                                    MODE_INFOGRAPHIC, MODE_HEALTH, MODE_ESSAY)


def label(mode):
    return MODE_LABEL[normalize_mode(mode)]


# ------------------------------------------------------------------ 프리셋
# v2.3.77 — 3호 채널 「인생사연 라디오」 전용 프리셋 (시니어 인생·가족·노후 사연 오디오북 · 15분 본편 집중)
SENIOR_PRESET = "senior"
STORY_DEFAULT_PRESET = SENIOR_PRESET      # v2.3.78 — story 모드 기본 포맷 = 현대 인생사연
SENIOR_CHANNEL_NAME = "인생사연 라디오"
SENIOR_ALIASES = ("senior", "senior_radio", "seniorradio", "인생사연", "인생사연 라디오", "인생사연라디오",
                  "시니어", "시니어 라디오", "시니어사연", "노후사연", "사연라디오")

# v2.3.88 — 🎙 인생사연 라디오 정규 주제 로테이션 큐 — 5갈래 카테고리 (같은 주제 연속 반복 차단)
#   ① 사이다·반전  ② 인생 2막·노후 지혜  ③ 가족 화해·따뜻한 여운  ④ 황혼 우정·부부의 비밀
#   ⑤ 좋은생각형 긍정 에세이/사연 (담담·밝은 톤, 따뜻한 희망과 긍정 메시지로 끝)
#   → 카테고리를 번갈아(라운드로빈) 꺼내 쓰므로 하루 1편씩 만들어도 5가지 결이 돌아가며 나온다.
SENIOR_TOPIC_CATEGORIES = (
    {"key": "cider", "label": "사이다·반전", "hints": (
        "명절에 무시하던 며느리가 내 통장을 보고 태도를 바꾼 날",
        "집 한 채를 아들 이름으로 넘겼다가 등기소에서 되돌린 70세 아버지",
        "가족 여행에서 나만 빠진 걸 알게 된 날, 조용히 짐을 싼 69세 어머니",
        "아들 집에 얹혀살다 3년 만에 내 집을 산 72세 어머니의 통장",
        "퇴직금 없다던 아버지가 산 오래된 아파트 한 채",
    )},
    {"key": "second_act", "label": "인생 2막·노후 지혜", "hints": (
        "환갑 지나 시작한 공방, 3년 뒤 첫 직원을 뽑은 65세 목수",
        "퇴직 다음 날 등산화를 신은 63세 아저씨의 3년",
        "68세에 다시 대학에 들어간 할머니의 첫 시험",
        "월 120만 원 연금으로도 여유 있는 71세 부부의 장부",
        "빈 둥지가 된 집에서 시작한 작은 빵집",
    )},
    {"key": "reconcile", "label": "가족 화해·따뜻한 여운", "hints": (
        "30년 만에 아버지에게 안부 전화를 건 아들",
        "며느리가 끓여 준 미역국 한 그릇에 운 74세 어머니",
        "서로 말하지 못했던 그날의 이야기 — 오십이 넘어서야 나눈 부자 대화",
        "할아버지의 낡은 손목시계를 고쳐서 다시 차게 된 손주",
        "가족 여행을 다시 떠난 70대 부부의 20년 만의 기차",
    )},
    {"key": "twilight", "label": "황혼 우정·부부의 비밀", "hints": (
        "동네 경로당에서 만난 세 사람의 10년 약속",
        "40년 만에 결혼기념일을 챙긴 71세 남편의 작은 선물",
        "아내의 비밀 지갑 속에는 30년치 편지가 있었다",
        "산책길에서 만난 시니어 친구와 함께 시작한 사진 동아리",
        "황혼에 만난 친구와 떠난 첫 바다 여행",
    )},
    {"key": "good_thought", "label": "좋은생각형 긍정 에세이/사연", "hints": (
        "아침마다 커피 한 잔을 끓이는 73세의 조용한 행복",
        "작은 화분 하나가 배우게 해 준 감사한 하루",
        "느리게 걸어도 괜찮다는 걸 알려 준 동네 산책길",
        "손주가 그려 준 그림 한 장이 바꾼 할아버지의 아침",
        "오늘도 누군가에게 좋은 말 한마디를 건네는 70세의 하루",
    )},
)


def senior_topic_hints():
    """5갈래 주제를 라운드로빈으로 엮은 정규 주제 큐(하루 1편씩 써도 결이 돌아간다)."""
    out = []
    depth = 0
    while True:
        added = False
        for c in SENIOR_TOPIC_CATEGORIES:
            hs = c.get("hints") or ()
            if depth < len(hs):
                out.append(hs[depth])
                added = True
        if not added:
            break
        depth += 1
    return out


def senior_topic_category(title):
    """주제 제목 → 카테고리 key (없으면 빈 문자열)."""
    t = str(title or "")
    for c in SENIOR_TOPIC_CATEGORIES:
        if t in (c.get("hints") or ()):
            return c.get("key") or ""
    return ""


SENIOR_TOPIC_HINTS = senior_topic_hints()

PRESETS = {
    "issue": {
        "label": "1인칭 이슈·실화 스토리",
        "desc": "뉴스·논란·사건을 그 자리에 있던 사람의 1인칭으로. 부재중 전화 41통처럼 숫자로 시작",
        "topicHints": ["이삭토스트 본사 직원이 말하는 가맹점 정산의 진실",
                       "편의점 점주가 겪은 본사 발주 시스템의 하루",
                       "물류센터 실무자가 본 새벽 3시의 송장"],
    },
    "business": {
        "label": "사업·장부 팩트 분석",
        "desc": "매출·원가·인건비·시급·손익분기를 장부 숫자로 파고드는 1인칭 분석",
        "topicHints": ["월 매출 3천만 원 가게가 남긴 210만 원",
                       "시급 1만 원 알바생이 만드는 시간당 마진",
                       "구매대행 마진 18%의 실제 장부"],
    },
    "senior": {
        "label": "인생사연 라디오 (시니어 사연 오디오북)",
        "desc": "시니어 인생·가족·노후 사연을 차분한 1인칭 오디오북으로 — 0초 훅 · 4/8/12분 반전 · 큰 자막",
        "topicHints": list(SENIOR_TOPIC_HINTS),
    },
}
PRESET_KEYS = tuple(PRESETS)
PRESET_LABEL = {k: v["label"] for k, v in PRESETS.items()}


def normalize_preset(preset, mode=None):
    """역사 모드는 프리셋 없음(''), 스토리·스틱맨·수면·차트는 각자의 기본 프리셋."""
    m = normalize_mode(mode)
    if mode is not None:
        if m == MODE_HISTORY:
            return ""
        if m == MODE_STICKMAN:
            return stick_mod.normalize_preset(preset)
        if m == MODE_SLEEP:
            return sleep_mod.normalize_preset(preset)
        if m == MODE_CHART:
            return chart_mod.normalize_preset(preset)
        if m == MODE_INFOGRAPHIC:
            return info_mod.normalize_preset(preset)
        if m == MODE_HEALTH:
            return health_mod.normalize_preset(preset)
        if m == MODE_ESSAY:
            return essay_mod.normalize_preset(preset)
    p = str(preset or "").strip().lower()
    if p in SENIOR_ALIASES:
        p = SENIOR_PRESET
    if p in stick_mod.PRESETS and m == MODE_STICKMAN:
        return p
    # v2.3.78 — story 기본 프리셋 = 현대 인생사연(senior). 과거 기본값(issue)은 명시할 때만
    return p if p in PRESETS else STORY_DEFAULT_PRESET


def has_preset_key(preset, mode=""):
    """v2.3.77 — 이 모드에 실제로 있는 프리셋 키인가(모르는 문자열이면 False)."""
    m = normalize_mode(mode) if str(mode or "").strip() else MODE_STORY
    p = str(preset or "").strip().lower()
    if m == MODE_STORY:
        return p in SENIOR_ALIASES or p in PRESETS
    return False


def is_senior_preset(preset):
    """v2.3.77 — 인생사연 라디오(시니어 사연 오디오북) 프리셋인가."""
    p = str(preset or "").strip().lower()
    return p in SENIOR_ALIASES


def is_senior(mode, preset=""):
    """v2.3.77 — story 모드 + senior 프리셋(인생사연 라디오)."""
    return normalize_mode(mode) == MODE_STORY and is_senior_preset(preset)


def preset_label(preset, mode=None):
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.preset_label(preset)
    if m == MODE_SLEEP:
        return sleep_mod.preset_label(preset)
    if m == MODE_CHART:
        return chart_mod.preset_label(preset)
    if m == MODE_INFOGRAPHIC:
        return info_mod.preset_label(preset)
    if m == MODE_HEALTH:
        return health_mod.preset_label(preset)
    if m == MODE_ESSAY:
        return essay_mod.preset_label(preset)
    p = normalize_preset(preset, mode)
    return PRESET_LABEL.get(p, PRESET_LABEL[STORY_DEFAULT_PRESET])


def preset_list(mode):
    """화면에 보여 줄 프리셋 목록 [{key,label,desc,hints}] — 모드별로 다르다."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod_preset_list()
    if m == MODE_SLEEP:
        return sleep_mod.preset_list()
    if m == MODE_CHART:
        return chart_mod.preset_list()
    if m == MODE_INFOGRAPHIC:
        return info_mod.preset_list()
    if m == MODE_HEALTH:
        return health_mod.preset_list()
    if m == MODE_ESSAY:
        return essay_mod.preset_list()
    if m == MODE_STORY:
        # v2.3.78 — 화면 첫 자리에 현대 인생사연(senior)을 둔다 (story 기본 포맷)
        keys = [STORY_DEFAULT_PRESET] + [k for k in PRESETS if k != STORY_DEFAULT_PRESET]
        return [{"key": k, "label": PRESETS[k]["label"], "desc": PRESETS[k]["desc"],
                 "hints": PRESETS[k]["topicHints"]}
                for k in keys if k in PRESETS]
    return []


def stick_mod_preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in stick_mod.PRESETS.items()]


def topic_hints(mode, preset=""):
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.preset_topic_hints(preset)
    if m == MODE_SLEEP:
        return sleep_mod.preset_topic_hints(preset)
    if m == MODE_CHART:
        return chart_mod.preset_topic_hints(preset)
    if m == MODE_INFOGRAPHIC:
        return info_mod.preset_topic_hints(preset)
    if m == MODE_HEALTH:
        return health_mod.preset_topic_hints(preset)
    if m == MODE_ESSAY:
        return essay_mod.preset_topic_hints(preset)
    if m == MODE_STORY:
        p = normalize_preset(preset, m)
        return list(PRESETS[p]["topicHints"])
    return []


# ------------------------------------------------------------------ 화풍 (웹툰)
# FLUX 는 부정어를 거의 듣지 않는다 → 화풍은 '무엇을 그리는지'로 앞에 박고,
# 말풍선·글자는 맨 뒤에 짧게 붙인다(2026-12 실제 생성으로 확인).
# 실제 확인: 'Korean webtoon illustration, digital manhwa art' + 'flat bright cel shading' 조합이
# 한국 웹툰 느낌(검은 외곽선·밝은 셀 셰이딩·큰 눈)을 가장 잘 낸다. 'simple clean background'를 넣어야
# 벽에 끼워 넣은 간판·포스터 글자가 줄어든다.
WEBTOON_LOOK = ("Korean manhwa webtoon panel, thick ink outlines, flat pastel colors, "
                "simple shapes, expressive cartoon characters, modern Korean everyday setting")
WEBTOON_LOOK_SHORT = ("Korean manhwa webtoon panel, thick ink outlines, flat pastel colors, "
                      "simple shapes, expressive cartoon faces")
WEBTOON_STYLE_PAID = ("Korean webtoon style digital illustration, digital manhwa art, clean bold black "
                      "outlines, flat bright cel shading, warm cheerful colors, expressive modern "
                      "Korean characters, detailed contemporary Korean office, shop and street "
                      "backgrounds, single full-frame scene, 16:9 widescreen composition")
# v2.3.1 — Hugging Face FLUX.1-schnell 은 짧은 프롬프트에서 선화가 가장 또렷하다.
# (Pollinations FLUX 는 문장이 길어야 화풍이 먹혀 반대 — 그래서 문구를 따로 둔다)
WEBTOON_LOOK_HF = ("Korean webtoon digital comic illustration, bold clean black ink outlines, "
                   "vibrant bright cel shading, expressive anime eyes, crisp 2D manhwa art, "
                   "flat vivid colors, single full-frame scene, "
                   "plain clean background, no signboards, no wall posters, no lettering")
WEBTOON_NEGATIVE = ("no text, no lettering, no speech bubble, no caption, no watermark, no logo, "
                    "no 3d render, no plastic 3d look, no photorealistic photo, "
                    "no japanese manga screentone, no chinese manhua style, "
                    "no blood, no gore, no weapon pointed at the viewer")

# 웹툰 인물 장면: 얼굴만 큰 클로즈업보다 '상황이 보이는' 구도를 기본으로 한다 (v2.3.3)
WEBTOON_SHOTS = ("medium shot of %s", "wide establishing shot of %s", "medium-wide shot of %s",
                 "over-the-shoulder shot of %s", "close-up on the face of %s")
WEBTOON_PERSON_LEAD = "close-up bust shot of %s"
WEBTOON_PERSON_LEAD_WIDE = "waist-up shot of %s"
WEBTOON_PERSON_FRAMING = "expressive cartoon face, clear emotion"
# v2.3.3 — 'plain empty wall background'를 쓰면 텅 빈 네모 배경만 나온다.
#  가게·골목·사무실 같은 실제 공간과 소품을 요구한다.
WEBTOON_SCENE_HINT = ("detailed Korean everyday background the action happens in "
                      "(small shop counter and griddle, narrow alley, apartment kitchen, office desk, "
                      "street with parked scooters), visible props and furniture, "
                      "bright flat lighting, clean flat colors, no lettering on signs")
WEBTOON_SCENE_HINT_BUSINESS = ("small business interior: ledger, receipts, calculator, desk, "
                               "bright flat lighting, clean flat colors, no lettering")

PERSON_HINTS = ("boss", "manager", "staff", "employee", "worker", "owner", "clerk", "ceo",
                "worker", "customer", "person", "people", "man", "woman", "team", "crew",
                "점주", "직원", "실무자", "사장", "알바", "본부장", "담당", "사람", "점원")
PERSON_HINTS_KO = ("점주", "직원", "실무자", "사장", "알바", "본부장", "담당자", "사람", "점원",
                   "대표", "매니저", "기사", "청년", "여성", "남성", "아내", "남편")


def has_person(text):
    t = str(text or "").lower()
    return any(w in t for w in PERSON_HINTS) or any(w in t for w in PERSON_HINTS_KO)


def _clip(text, n):
    """n자에서 자르되 단어 중간은 자르지 않는다('tired' → 'tire' 방지)."""
    text = re.sub(r"\s+", " ", str(text or "")).strip(" ,.;")
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(" ,.;")
    return cut or text[:n]


# ================================================================== v2.3.78 — 현대 인생사연 화풍
# 성재님 지시("역사안하니 포맷바꿔" · "안튀게만들어. 한번에작업되게") — story 기본 화풍/시안.
#   얼굴 클로즈업·말풍선·웹툰 분할을 쓰지 않고 뒷모습·실루엣·손·빈 공간·따뜻한 풍경만 쓴다.
# v2.3.81 — 🖼 밝기 가드(성재님 "배경이 너무어둡고" · "내용은 어두우면서 그림까지 어둡게 하면 너무 무겁잖아.
#   좀 밝게 가라. 아니, 적당하게 밝게."): v2.3.79 15분편 12프레임 평균 휘도가 76~129(평균 96.6/255)였다.
#   장면 키워드의 노을·어둠·dim·dusk·night 와 'warm window light / distant silhouette / muted warm tones'
#   고정 문구가 그림을 창가 역광 실루엣으로 몰았다 → 따뜻한 낮·오후 자연광의 '적당하게 밝은' 톤으로 바꾼다.
SENIOR_BRIGHT_TAIL = ("bright airy daytime interior, warm natural afternoon sunlight through the window, "
                      "well-lit room, evenly lit subject, soft lifted shadows, light clean colors, "
                      "medium-bright balanced exposure")
SENIOR_HF_STYLE = ("warm cinematic atmospheric still life photograph, bright soft natural daylight, "
                   "sunlit interior, light airy warm tones, back view, distant silhouette, empty room, "
                   "warm atmospheric landscape, present-day Korean family everyday setting, single full-frame scene, "
                   "no text, no watermark, no lettering, not a drawing")
SENIOR_STYLE_PAID = ("warm cinematic atmospheric still life illustration, digital painting with bright natural daylight, "
                     "sunlit interior, light airy warm tones, back view, distant silhouette, hands in frame, empty room, "
                     "warm atmospheric landscape, contemporary Korean apartment and everyday interiors, "
                     "single full-frame composition, no text, no lettering, no watermark")
# 최종 이미지 프롬프트에 반드시 붙는 긍정 규칙(금지 패턴 단어를 하나도 포함하지 않는다)
SENIOR_SAFE_TAIL = ("warm cinematic atmospheric still, bright airy daylight, back view, distant silhouette, "
                    "hands holding a warm ceramic mug, empty room, empty dining table, warm window light, "
                    "warm atmospheric landscape, modern Korean apartment and present-day everyday setting, "
                    "people seen from behind or far away, single full-frame composition, "
                    "no text, no lettering, no watermark")
SENIOR_ANCHORS = ("back view", "distant silhouette", "hands", "empty room", "warm atmospheric landscape")
# v2.3.81 — 앵커도 창가·뒷모습 일색에서 벗어나 밝은 낮·오후 햇살 구도로 번갈아 쓴다(노을·역광 쏠림 방지)
SENIOR_ANCHOR_VARIANTS = (
    "back view in a sunlit room, distant silhouette small in frame, hands holding a warm ceramic mug, "
    "bright empty room, warm atmospheric landscape",
    "bright sunlit interior in morning light, hands holding a phone, empty dining table, "
    "warm atmospheric landscape",
    "bright airy room in afternoon sunlight, hands holding an envelope, empty room, warm atmospheric landscape",
    "warm afternoon sunlight interior, hands folded, empty room, warm atmospheric landscape",
)
# v2.3.81 — 어두움을 부르는 단어 → 밝은 말로 바꿔 끼운다(프롬프트 sanitizer 가 최종 출구에서 강제 적용)
SENIOR_DARK_REPLACE = (
    (r"\bevening sunset\b", "warm late-afternoon sunlight"),
    (r"\bsunset\b", "warm late-afternoon sunlight"),
    (r"\bsunrise\b", "bright morning sunlight"),
    (r"\bdusk\b", "soft afternoon daylight"),
    (r"\btwilight\b", "warm afternoon daylight"),
    (r"\bnighttime\b", "daytime"),
    (r"\bmidnight\b", "midday"),
    (r"\bnight\b", "daytime"),
    (r"\bevening\b", "late afternoon"),
    (r"\bdarkness\b", "soft daylight"),
    (r"\bdark\b", "bright"),
    (r"\bdim\b", "bright"),
    (r"\bgloomy\b", "clear daylight"),
    (r"\bshadowed\b", "softly lit"),
    (r"\bshadows?\b", "soft light"),
    (r"\bbacklit\b", "brightly lit"),
    (r"\bmoonlight\b", "daylight"),
    (r"\bblue hour\b", "afternoon daylight"),
    (r"\bblue light\b", "soft daylight"),
    (r"\bcandlelight\b", "daylight"),
    (r"\blamplight\b", "daylight"),
    (r"\blamp light\b", "daylight"),
    (r"노을|석양|일몰", "따뜻한 오후 햇살"),
    (r"어두운|어둠", "밝은"),
    (r"그림자", "부드러운 빛"),
    (r"역광", "자연광"),
)
# v2.3.81 — 그림 규칙(설계도·대본 프롬프트에 붙는 밝기 지시)
SENIOR_BRIGHT_RULES = (
    "[밝기 — v2.3.81 · 필수] 그림은 '적당하게 밝은' 따뜻한 낮·오후 자연광 톤이다. "
    "밤·한밤·새벽·푸른 새벽빛·노을·석양·해질녘·역광·어두운 창가 실루엣·어두운 방·dim·dark·night·dusk·twilight·"
    "sunset·gloomy·shadow·backlit 같은 어두움을 부르는 단어는 쓰지 않는다. "
    "대신 bright natural daylight, warm afternoon sunlight through the window, sunlit room, well-lit interior, "
    "soft lifted shadows, light airy tones, medium-bright exposure 를 넣는다. "
    "노을·창가 역광 구도는 전체의 10분의 1 이하로만 쓰고, 나머지 장면은 밝은 낮·오후 햇살이 드는 거실·식탁·"
    "현관·계단·공원 벤치·병원 복도·골목·가게 안으로 채운다. 사연이 슬퍼도 그림은 밝고 따뜻하게 그린다."
)
# 최종 프롬프트에서 강제 제거하는 금지 패턴(긍정 사용이든 부정 사용이든 남기지 않는다)
MODERN_IMAGE_BAN_RE = re.compile(
    r"(?:close[-\s]?up\s+(?:on\s+)?(?:the\s+|a\s+)?(?:human\s+|person'?s?\s+|woman'?s?\s+|man'?s?\s+|elderly\s+)?face"
    r"|closeup\s+face|close[-\s]?up\s+(?:bust|portrait|shot)|bust\s+shot|headshot|portrait"
    r"|speech\s+bubble|comic\s+panel|split[-\s]?screen|webtoon|manhwa|hanok|joseon|goryeo|hanbok"
    r"|historical\s+costume|korean\s+palace|dynasty|looking\s+at\s+(?:the\s+)?camera"
    r"|클로즈업|말풍선|웹툰|만화|분할|한옥|조선|고려|한복|사극)", re.I)
# story 기본(현대 사연)에서 역사·시대극 오염을 잡는 금지어
HISTORY_LEAK_WORDS = (
    "역사", "고려사", "고려시대", "고려 시대", "고려 왕조", "백제", "고구려", "발해",
    "한옥", "한복", "궁궐", "궁정", "왕조", "관직", "벼슬", "봉익대부", "아전", "군정", "대청마루",
    "백골징포", "실록", "승정원일기", "일성록", "삼국사기", "삼국유사", "연대기", "사료",
    "포도청", "의금부", "한양", "한성", "사극", "전근대", "개화기", "임진왜란", "병자호란", "훈민정음",
    "성균관", "사헌부", "사간원", "홍문관", "영의정", "좌의정", "우의정", "도승지", "암행어사", "관찰사",
    "경복궁", "창덕궁", "창경궁", "경희궁", "수강궁", "인경궁", "종묘", "관아", "읍성",
    "저고리", "두루마기", "우리역사넷", "국사편찬위원회",
    "joseon", "hanok", "goryeo", "hanbok", "silla", "baekje", "goguryeo", "balhae",
)
# 동음·현대어 오탐을 막는 정규식(고려=고려하다, 조선=조선소, 신라=신라면, 가야=가야 합니다, 옛 연도)
HISTORY_LEAK_PATTERNS = (
    re.compile(r"(?<![가-힣])고려(?!\s?(?:하|해|할|함|합|했|되|돼|드|보|요|서|시|선|문|사항))"),
    re.compile(r"조선(?!\s?(?:소|일보|업|대|제강|신문|비료|공업|조선))"),
    re.compile(r"(?<![가-힣])신라(?![가-힣])"),
    re.compile(r"가야\s?(?:시대|연맹|왕국|고분|인)"),
    re.compile(r"(?<![\d])(?:1[0-8]\d\d|[3-9]\d\d)\s?년"),
    re.compile(r"(?:기원전|서기\s?\d{3,4}년)"),
    re.compile(r"(?:세금\s*대신\s*살|살을\s*내어준|몸을\s*도려|도려낸\s*기록)"),
)
MODERN_BACKGROUND_WORDS = ("아파트", "병원 복도", "거실 식탁", "통장", "전화기", "공원 벤치", "창가",
                           "찻잔", "빈 식탁", "노을", "벽시계", "휴대폰", "마트", "버스", "형광등")


def history_leak_hits(text, limit=0):
    """v2.3.78 — 글에 섞인 과거·시대극 금지어를 찾는다(없으면 [])."""
    t = str(text or "")
    if not t.strip():
        return []
    low = t.lower()
    hits = []
    for w in HISTORY_LEAK_WORDS:
        if w.lower() in low and w not in hits:
            hits.append(w)
    for rx in HISTORY_LEAK_PATTERNS:
        m = rx.search(t)
        if m and m.group(0) not in hits:
            hits.append(m.group(0))
    return hits[:int(limit)] if limit else hits


def has_history_leak(text):
    return bool(history_leak_hits(text))


def clean_modern_facts(facts, budget=22000):
    """현대 사연 [자료]에서 과거·시대극 금지어가 든 문장을 덜어낸다(프롬프트 오염 원천 차단)."""
    raw = str(facts or "")
    out_paras = []
    for para in re.split(r"\n\s*\n|\n", raw):
        sents = re.split(r"(?<=[.!?。])\s+", para)
        keep = [s for s in sents if s.strip() and not history_leak_hits(s)]
        if keep:
            out_paras.append(" ".join(keep).strip())
    t = "\n\n".join(out_paras).strip()
    if not t:
        return ("[자료 없음] 요청 제목의 현대 대한민국 가족·노후 사연이다. "
                "별도의 과거 배경 없이 요청 제목의 인물과 사건만으로 쓴다.")
    return t[:int(budget)]


def history_lock_retry_rule():
    """1회 재생성 때 프롬프트에 덧붙이는 하드 잠금 규칙."""
    return ("[하드 잠금 — 이전 응답 오염] 이전 응답에 현대 사연과 맞지 않는 과거·시대극 단어가 섞였다. "
            "다음 단어를 제목·장면 제목·본문·그림 설명에 절대 쓰지 않는다: 조선, 고려시대, 신라, 백제, "
            "고구려, 한옥, 한복, 궁궐, 관직, 벼슬, 아전, 군정, 대청마루, 백골징포, 실록, 사료, 역사, 연대기. "
            "2020년대 대한민국(아파트, 병원 복도, 거실 식탁, 통장, 전화기, 공원 벤치, 창가, 찻잔, 노을) "
            "현대 배경만 쓴다. 요청 제목의 인물과 사건을 그대로 따르고 다른 시대로 바꾸지 않는다.")


def senior_default_image_prompt():
    return ("warm cinematic still life of present-day Korean family life, back view, distant silhouette, "
            "hands, empty room, warm atmospheric landscape")


def sanitize_senior_prompt(prompt, limit=900):
    """v2.3.78 — 실제 이미지 API 직전 단일 출구 sanitizer.

    최종 프롬프트에서 금지 패턴(웹툰·만화·말풍선·분할·얼굴 클로즈업·초상·한옥·조선 등)을
    긍정/부정 구분 없이 강제 제거하고, 긍정 규칙(back view / distant silhouette / hands /
    empty room / warm atmospheric landscape)을 반드시 붙인다. 두 번 돌려도 같은 결과(멱등).
    v2.3.81 — 밝기 가드: 어두움을 부르는 단어(sunset·dusk·night·dark·dim·gloomy·shadow·backlit·노을 등)를
    밝은 말로 바꿔 끼우고, 밝기 꼬리(SENIOR_BRIGHT_TAIL — 밝은 낮 자연광·적당히 밝은 노출)를 반드시 붙인다.
    """
    p = re.sub(r"\s+", " ", str(prompt or "")).strip().rstrip(" .,")
    # v2.3.81 — 밝기 꼬리·기본 꼬리를 먼저 떼어 두 번 돌려도 같은 결과가 되게 한다(멱등)
    for tail in (SENIOR_BRIGHT_TAIL, SENIOR_SAFE_TAIL):
        if tail in p:
            p = p.replace(tail, " ")
    p = re.sub(r"\s+", " ", p).strip(" ,.;")
    parts = [x.strip(" .;") for x in re.split(r"\s*[,.;]\s*", p) if x.strip(" .;")]
    keep = []
    for c in parts:
        if MODERN_IMAGE_BAN_RE.search(c):
            continue
        if re.match(r"^(?:no|without|never|not)\b", c.lower()):
            continue
        for rx, rep in SENIOR_DARK_REPLACE:
            c = re.sub(rx, rep, c, flags=re.I)
        c = re.sub(r"\s+", " ", c).strip(" ,.;")
        if not c:
            continue
        keep.append(c)
    base = ", ".join(keep).strip(" ,")
    if len(base) < 8:
        base = "quiet present-day Korean family life moment"
    tail = SENIOR_BRIGHT_TAIL + ", " + SENIOR_SAFE_TAIL
    room = max(120, int(limit) - len(tail) - 2)
    if len(base) > room:
        base = base[:room].rsplit(" ", 1)[0].rstrip(" ,")
    out = base + ", " + tail
    return out[:int(limit)].rstrip(" .,")


def senior_prompt(scene, i=0):
    """v2.3.78 — 현대 인생사연 장면 → 최종 이미지 프롬프트(항상 sanitizer 를 거친다)."""
    scene = scene or {}
    base = re.sub(r"\s+", " ", str(scene.get("imagePromptEn") or "").strip())
    if not base:
        base = re.sub(r"\s+", " ", str(scene.get("keyword_en") or scene.get("heading") or "").strip())
    if not base:
        base = "quiet present-day Korean family life moment, hands holding a warm ceramic mug"
    base = _clip(base, 240)
    anchor = SENIOR_ANCHOR_VARIANTS[int(i or 0) % len(SENIOR_ANCHOR_VARIANTS)]
    return sanitize_senior_prompt(base + ", " + anchor)


# v2.3.79 — 비슷한 구도 반복 줄이기: 연속 장면이 같은 구도(창가·실루엣·뒷모습·노을)면 다른 소재로 교대
SENIOR_REPEAT_COMP_RE = re.compile(
    r"window|curtain|back ?view|from behind|seen from behind|silhouette|뒷모습|실루엣|창가|sunset|노을", re.I)
# v2.3.81 — 교대 소재도 밝은 낮·오후 자연광 구도로(전에는 dim hallway · dusk · lamp light · sunset 이었다)
SENIOR_COMPOSITION_ALTERNATES = (
    "a warm ceramic mug steaming on an empty dining table in bright morning sunlight, sunlit kitchen, no people",
    "an empty dining table with a single bowl and chopsticks, bright kitchen daylight, no people",
    "a closed apartment front door with worn shoes on the mat, bright daylight hallway, no people",
    "a quiet apartment stairwell with bright afternoon light, no people",
    "weathered hands resting on a wooden table beside a bankbook, bright sunlit room, no faces",
    "a narrow neighborhood alley in warm afternoon sunlight, one tiny distant figure far away",
    "a bright clean hospital corridor with waiting chairs, bright daylight, no people",
    "a present-day Korean apartment block under a warm sunny sky, distant rooftops, no people",
    "an open wallet and a bankbook on a low table, bright daytime light, no people",
)


def senior_composition_repeats(scene):
    """v2.3.79 — 이 장면 프롬프트가 창가·실루엣·뒷모습 같은 반복 구도인가."""
    return bool(SENIOR_REPEAT_COMP_RE.search(str((scene or {}).get("imagePromptEn") or "")))


def rotate_senior_compositions(scenes):
    """v2.3.79 — 연속 장면이 같은 구도(창가·실루엣·뒷모습)면 다른 소재로 교대한 사본을 돌려준다.

    최소 범위: 원본 장면 목록은 바꾸지 않고, 같은 구도가 바로 앞 장면과 이어질 때만
    imagePromptEn 을 찻잔·빈 식탁·현관문·계단·손·골목·병원 복도·노을 아파트·지갑·통장
    가운데 다음 소재로 바꾼다. sanitizer·하드 잠금 규칙은 그대로 통과한다.
    """
    out = []
    prev_repeat = False
    for i, sc0 in enumerate(scenes or []):
        sc = dict(sc0 or {})
        rep = senior_composition_repeats(sc)
        if i > 0 and rep and prev_repeat:
            alt = SENIOR_COMPOSITION_ALTERNATES[int(i) % len(SENIOR_COMPOSITION_ALTERNATES)]
            sc["imagePromptEn"] = alt
            sc["_seniorRotated"] = True
            prev_repeat = False
        else:
            prev_repeat = rep
        out.append(sc)
    return out


def webtoon_prompt(scene, i=0, preset=""):
    """장면 → 무료 AI(FLUX)용 한 줄 영문 프롬프트. 700자 이내.

    v2.3.3 — '미소녀 얼굴 클로즈업'·'텅 빈 네모 건물'이 나오던 프롬프트를 고쳤다.
    v2.3.78 — story 기본(senior)은 현대 인생사연 화풍(뒷모습·실루엣·손·빈 공간·풍경)으로 보낸다.
    """
    if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return senior_prompt(scene, i)
    base = re.sub(r"\s+", " ", str(scene.get("imagePromptEn") or "").strip())
    if not base:
        base = str(scene.get("keyword_en") or scene.get("heading") or "a modern Korean shop scene")
    ko = " ".join([str(scene.get("keyword_ko") or ""), str(scene.get("heading") or "")])
    hint = WEBTOON_SCENE_HINT_BUSINESS if preset == "business" else WEBTOON_SCENE_HINT
    if preset == "business" and not re.search(r"ledger|receipt|calculator", base, re.I):
        base = base + ", with a ledger and a calculator on the desk"
    person = has_person(base) or has_person(ko)
    if person:
        shot = WEBTOON_SHOTS[i % len(WEBTOON_SHOTS)] % _clip(base, 220)
        p = ". ".join([WEBTOON_LOOK_SHORT, shot, WEBTOON_PERSON_FRAMING,
                       hint, WEBTOON_NEGATIVE])
    else:
        p = ". ".join([WEBTOON_LOOK, _clip(base, 240), hint, WEBTOON_NEGATIVE])
    return p[:700].rstrip(" .,")


def webtoon_hf_style(preset=""):
    """Hugging Face FLUX.1-schnell 용 화풍 — story 기본은 현대 인생사연 스틸."""
    if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return SENIOR_HF_STYLE
    s = WEBTOON_LOOK_HF
    if preset == "business":
        s += ", small business office with a ledger and a calculator"
    return s


def webtoon_scene_style(preset=""):
    """유료 AI 그림 프롬프트에 붙는 화풍 문구 — story 기본은 현대 인생사연 스틸."""
    if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return SENIOR_STYLE_PAID
    s = WEBTOON_STYLE_PAID
    if preset == "business":
        s += ", small business office with ledgers and a calculator on the desk"
    return s


# ------------------------------------------------------------------ 대본 규칙
STORY_SCRIPT = """당신은 한국 유튜브 '실화 스토리' 채널의 메인 작가입니다. 시청자가 3초 안에 멈추고, 30분을 끝까지 보게 쓰는 것이 유일한 목표입니다. 실제 사건·보도·공식 자료의 숫자를 그대로 엮되, 그 자리에 있던 사람의 입으로 말합니다.

[1인칭 — 화자는 한 사람]
- 내레이션은 사건을 겪은 인물 한 명의 1인칭이다. (예: "나는 그날 영업본부장이었습니다", "우리 가게 장부에는 그 숫자가 아직 남아 있습니다")
- 화자는 영상 끝까지 같은 사람이다. 장면마다 화자가 바뀌지 않는다.
- 화자의 직업·위치·이해관계가 첫 3문장 안에 드러난다. 시청자가 "이 사람이 왜 이 이야기를 하는가"를 바로 안다.
- 인물 이름은 자료에 있으면 쓰고, 없으면 역할로 부른다("영업본부장", "그 점주"). 없는 실명을 만들지 않는다.

[첫 문장 — 숫자·갈등·의문]
- 첫 문장은 인사·정의·연도 나열이 아니라 그날의 장면이다. 숫자·갈등·의문 중 최소 둘을 첫 두 문장에 넣는다.
  (예: "부재중 전화가 마흔한 통이었다. 새벽 세 시, 그중 서른두 통이 같은 번호였습니다.")
- 예시는 형태만 참고하고 주제에 맞게 새로 쓴다. 예시 문장을 그대로 쓰지 않는다.
- 첫 15초(첫 2~3문장)에 "무엇이 잘못됐는가"를 보여 주고, 답은 영상 중반까지 미룬다.

[사실과 창작의 경계 — 허위사실 금지]
- 매출·원가·시급·연도·점포 수·비율 같은 수치는 [자료]에 있는 값만 쓴다. 자료에 없으면 "정확한 액수는 공개되지 않았습니다"라고 쓴다. 절대 지어내지 않는다.
- 자료에 없는 사건·인물·발언을 사실처럼 쓰지 않는다. 필요하면 "그때 이런 말이 돌았습니다"처럼 전해진 이야기로 표현한다.
- 대화·표정·심리·그날의 공기는 창작해도 된다. 단, 그 장면이 사실을 뒤집지 않게 쓴다. 창작 사실은 설명란 고지로 알린다.
- 회사·브랜드·기관을 다룰 때는 확인된 보도·공식 발표 범위 안에서만 평가하고, 명예훼손이 될 단정("횡령했다" 등)은 쓰지 않는다.

[말투 — 성우가 읽는 1인칭 구어]
- "~했습니다"와 "~였죠"를 섞고, 세 문장에 한 번은 10자 안팎의 짧은 문장으로 숨을 끊는다.
- 한 문장은 25자 안팎, 길어도 45자를 넘기지 않는다. 쉼표는 한 문장에 두 개까지.
- 보고서체·번역투 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "이와 같이"를 쓰지 않는다.
- AI 상투어 금지: "충격적입니다", "경악을 금치 못합니다", "놀랍게도", "지금부터 알아보겠습니다", "살펴보겠습니다", "여러분", "역사의 소용돌이", "운명의 장난".
- 추상 요약 금지. "상황은 급박했습니다" 대신 그날의 시간·날씨·표정·숫자로 보여 준다.
- 장면마다 소리·냄새·온도·빛 중 최소 하나를 넣는다. (예: "정산표 위 형광등이 떨렸습니다")

[알고리즘 — 이탈 방지]
- 30%(약 8~10문장)마다 새 질문을 하나 심는다. 답을 다 주지 않고 넘어가 다음 장면에서 회수한다.
- 40~60% 지점에는 반전·재환기를 둔다. 앞에서 믿게 한 것을 뒤집거나, 예상 밖 숫자를 꺼낸다. ("그런데 장부의 마지막 줄은 달랐습니다")
- 같은 표현·같은 문장 구조를 반복하지 않는다. "그런데"도 세 번 넘게 쓰지 않는다.
- 마지막 문장은 여운·반전 질문·다음 편 연결 훅이다. "시청해 주셔서 감사합니다", "구독과 좋아요 부탁드립니다", "다음 영상에서 만나요" 같은 마무리 인사를 절대 쓰지 않는다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다(마지막 문장도 마침표·물음표로 끝난다).

[출력]
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.
- 숫자는 말하듯 읽는다. (예: 3,200만 원 → 삼천이백만 원)
"""

BUSINESS_SCRIPT = """[사업·장부 팩트 분석 프리셋]
- 화자는 그 사업의 실무자·점주·대표다. 감정보다 장부가 먼저다.
- 장면마다 숫자를 하나씩 박는다: 매출, 원가, 인건비, 시급, 임대료, 수수료, 손익분기점, 남는 돈.
- 숫자는 반드시 [자료]에 있는 값만 쓴다. 자료에 없으면 "공개된 자료로는 확인되지 않습니다"로 쓰고, 대신 계산 구조(예: "매출의 30%가 재료비로 나갑니다")를 설명한다.
- 계산은 맞아야 한다. "매출 3,000만 원, 원가 40%면 1,200만 원"처럼 뺄셈·비율을 실제로 맞춰 말한다.
- "왜 남는 게 없는데 바쁜가" 같은 시청자의 질문을 화자 입으로 던지고, 장부로 답한다.
- 사업을 비하하거나 특정 업체를 저격하지 않는다. 구조와 숫자로 말한다.
"""

# ================================================================== v2.3.77 — 인생사연 라디오 (시니어 사연 · 유튜브 본편 4대 알고리즘 공식)
# 성재님 2026-12-30 "이 모든 걸 기능으로 장착" · "유튜브 알고리즘을 잘 타는 게 핵심이야"
#   ① 0초 인사 금지 — 첫 1~2문장(0~10초)에서 가장 뼈아픈 대사(큰따옴표)나 핵심 숫자·사건으로 시작
#   ② 15~20분 리텐션 — 4분·8분·12분마다 작은 반전·새 갈등·감정 전환 비트 최소 3회
#   ③ 엔딩 시청자 공감 질문 1줄("여러분이라면 어떻게 하셨을까요?") → 첫 댓글 자동 등록
#   ④ 시니어 CTR 썸네일 + 큰 자막 + 설명란 창작/각색 고지 1줄
SENIOR_QUESTION = "여러분이라면 어떻게 하셨을까요?"
SENIOR_QUESTION_LINE = "여러분이라면 어떻게 하셨을까요? 그날의 선택을 댓글로 들려주세요."
SENIOR_BEATS = (4.0, 8.0, 12.0)      # 15~20분 본편 기준 갈등·반전 비트(분)
RETENTION_MIN_MINUTES = 12.0         # 이 길이 이상이면 중장편 리텐션 비트 3회 배치
SENIOR_NOTICE = ("※ 본 영상은 창작·각색된 인생 사연이며 실제 인물·사건과 다를 수 있습니다. "
                 "그림과 목소리는 AI로 만들었습니다.")

# 0초 인사·서론 금지 (첫 문장 머리에서만 본다)
OPENING_BAN = ("안녕하세요", "안녕하십니까", "안녕하신가요", "반갑습니다", "반가워요",
               "어서 오세요", "어서오세요", "여러분 안녕", "지금부터", "오늘은", "오늘도")
_OPENING_GREETING_RE = re.compile(
    r"^[\s\"'“”‘’「」]*(안녕하세요|안녕하십니까|안녕하신가요|반갑습니다|반가워요|"
    r"어서\s*오세요|여러분\s*안녕|지금부터|오늘도?\s*(?:은|는)?\s?(?:이|저|우리|제)?\s?(?:이야기|사연|얘기|시간|날))")

HOOK10_CONFLICT = ("퇴직금", "돈", "빚", "병원", "수술", "쓰러", "돌아가", "세상", "유언", "상속",
                   "장례", "소송", "이혼", "파산", "빼앗", "속았", "후회", "떠났", "때렸", "몰랐",
                   "그날", "새벽", "죽", "집", "자식", "아들", "딸", "며느리", "사위", "아내", "남편")

# 리텐션 비트 표지 — 작은 반전·새 갈등·감정 전환이 드러나는 말
TWIST_MARKERS = ("그런데", "하지만", "그러나", "그날 밤", "그 순간", "그러던", "그때", "그러자",
                 "그 뒤", "그 후", "며칠 뒤", "한 달 뒤", "그러고 나서", "하루는", "어느 날",
                 "그 말을 듣고", "그 말에", "알고 보니", "사실은", "그것도 잠시", "그리고 그날",
                 "돌이켜 보면", "그 무렵", "그 다음 날", "그날 이후", "그 후로")


def retention_beats(minutes=None):
    """v2.3.77 — 이 분량에서 비트를 놓을 시각(분). 15분 이상 → 4·8·12분, 12~15분 미만 → 4등분."""
    try:
        m = float(minutes or 0)
    except Exception:
        m = 0.0
    if m >= 15.0:
        return list(SENIOR_BEATS)
    if m >= RETENTION_MIN_MINUTES:
        return [round(m * 0.25, 1), round(m * 0.5, 1), round(m * 0.75, 1)]
    return []


def _long_form(minutes=None):
    try:
        return float(minutes or 0) >= RETENTION_MIN_MINUTES
    except Exception:
        return False


OPENING_HOOK_RULES = """[0초 인사 금지 — 첫 10초 훅 (필수)]
- 첫 문장에 "안녕하세요", "오늘은", "오늘도", "어서 오세요", "반갑습니다", "지금부터 ~ 이야기해 보겠습니다" 같은 인사·서론·자기소개를 절대 쓰지 않는다.
- 첫 1~2문장(0~10초)은 가장 뼈아픈 대사(큰따옴표 한 줄)나 사건의 핵심 숫자·장면으로 바로 시작한다.
  (예: "아버지, 그 돈은 이제 우리 거예요." / 퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.)
- 첫 10초 안에 "무엇이 잘못됐는가"를 시청자가 바로 느끼게 하고, 답은 뒤로 미룬다.
"""

ENDING_QUESTION_RULES = """[엔딩 — 시청자 공감 질문 1줄 (필수)]
- 마무리에는 "여러분이라면 어떻게 하셨을까요?" 같은 시청자 공감 질문을 딱 1줄 넣는다. 질문은 마지막 2문장 안에 둔다.
- 그 질문 바로 다음 마지막 문장에서 다음 사연 예고로 자연스럽게 잇는다. "시청해 주셔서 감사합니다", "구독과 좋아요" 같은 마무리 인사는 절대 쓰지 않는다.
- 이 질문 1줄이 업로드 직후 첫 댓글(고정댓글 초안)로 자동 등록된다.
"""

SENIOR_SCRIPT = """[인생사연 라디오 — 시니어 인생·가족·노후 사연 오디오북]
- 화자는 60~70대 시니어 한 사람이다. 차분한 존댓말 구어체("~했습니다", "~였지요")로, 라디오처럼 귀에 부드럽게 읽힌다.
- 사연은 가족·퇴직·노후·돈·건강·상속·며느리·사위 같은 시니어의 실제 삶에서 출발한다.
- 한 문장은 20자 안팎으로 짧게 끊고, 감정이 터지는 대사는 큰따옴표로 한 줄 따로 들려준다.
- 숫자는 말하듯 풀어 쓴다. (예: 2억 → 이억 원, 68세 → 예순여덟)
- 잔잔하게 시작하되 지루하지 않게: 장면마다 소리·냄새·온도·빛 중 하나를 넣어 귀로 그려지게 한다.
- 담담하고 따뜻한 라디오 진행자처럼: 지나치게 어둡거나 비장한 묘사·절망적 결말은 피하고, 끝에는 공감과 작은 여운·희망을 남긴다. (좋은생각형은 밝고 따뜻한 긍정 메시지로 닫는다)
- 창작·각색 사연이므로 실제 인물을 저격하거나 특정 기업·기관을 비방하지 않는다.
"""

# ================================================================== v2.3.78 — story 기본 포맷 = 현대 인생사연
# 성재님 지시("역사안하니 포맷바꿔" · "안튀게만들어. 한번에작업되게") — story 모드 기본 시스템 프롬프트에서
#   과거 시대·궁궐·사료·관직 등 역사 기본값을 완전히 빼고 현대 시니어·가족·노후 인생사연으로 갈아끼운다.
LIFE_STORY_SCRIPT = """당신은 한국 유튜브 '현대 인생사연' 채널의 메인 작가입니다. 60~70대 시니어 시청자가 0초부터 멈추고 15분을 끝까지 듣게 쓰는 것이 유일한 목표입니다. 요청된 제목의 사연을 그대로 따르며, 그 자리에 있던 한 사람의 1인칭으로 현대 대한민국의 가족·노후·돈·건강 이야기를 씁니다.

[1인칭 — 화자는 한 사람]
- 내레이션은 그 사연을 겪은 시니어 한 명의 1인칭이다. (예: "나는 예순여덟에 정년퇴직한 사람입니다", "우리 집 거실 식탁 위에는 아직 그 통장이 놓여 있습니다")
- 화자는 영상 끝까지 같은 사람이다. 장면마다 화자가 바뀌지 않는다.
- 화자의 나이·가족관계·형편이 첫 3문장 안에 드러난다. 시청자가 "이 사람이 왜 이 이야기를 하는가"를 바로 안다.
- 인물 이름은 요청 제목에 있으면 쓰고, 없으면 역할로 부른다("아버지", "아내", "막내아들", "며느리"). 없는 실명을 만들지 않는다.
- 요청 제목이 현대의 퇴직·가족·노후 사연이면 그 제목의 주인공·사건을 다른 이야기로 바꾸지 않는다.

[현대 배경 고정 — 필수]
- 이 사연은 지금(2020년대) 대한민국의 이야기다. 아파트·병원 복도·거실 식탁·통장·전화기·공원 벤치·마트·버스·휴대폰·창가·찻잔·노을 같은 현대의 일상만 나온다.
- 과거 봉건 시대·옛 관청·전통 가옥·옛 복식·옛 기록·옛 시대극 같은 과거 배경과 단어는 어떤 이유로도 쓰지 않는다. (연도는 1950년대~2020년대만 쓴다)
- [자료]에 요청 제목과 다른 내용이 섞여 있으면 요청 제목에 관한 것만 쓴다.

[첫 문장 — 숫자·갈등·의문]
- 첫 문장은 인사·정의·연도 나열이 아니라 그날의 장면이다. 숫자·갈등·의문 중 최소 둘을 첫 두 문장에 넣는다.
  (예: "퇴직금 이억이 사라지는 데는 사흘이 걸리지 않았습니다.")
- 예시는 형태만 참고하고 주제에 맞게 새로 쓴다. 예시 문장을 그대로 쓰지 않는다.
- 첫 15초(첫 2~3문장)에 "무엇이 잘못됐는가"를 보여 주고, 답은 영상 중반까지 미룬다.

[창작·각색 사연 — 사실과 예의]
- 이 사연은 창작·각색된 인생 이야기다. 실제 인물·기업·기관을 저격하거나 비방하지 않는다.
- 나이·금액·병명·날짜는 2020년대 대한민국 기준으로 현실적으로 쓴다. 실제 연금·보험·지원금 제도를 단정해 안내하지 않는다.
- 대화·표정·심리·그날의 공기는 살려 쓴다. 단, 실제 사건을 사실처럼 꾸며 내지 않는다.

[말투 — 성우가 읽는 1인칭 구어]
- "~했습니다"와 "~였지요"를 섞고, 세 문장에 한 번은 10자 안팎의 짧은 문장으로 숨을 끊는다.
- 한 문장은 25자 안팎, 길어도 45자를 넘기지 않는다. 쉼표는 한 문장에 두 개까지.
- 보고서체·번역투 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "이와 같이"를 쓰지 않는다.
- AI 상투어 금지: "충격적입니다", "경악을 금치 못합니다", "놀랍게도", "지금부터 알아보겠습니다", "살펴보겠습니다", "여러분", "운명의 장난".
- 추상 요약 금지. "상황은 급박했습니다" 대신 그날의 시간·날씨·표정·숫자로 보여 준다.
- 장면마다 소리·냄새·온도·빛 중 최소 하나를 넣는다. (예: "식탁 위 형광등이 떨렸습니다")

[알고리즘 — 이탈 방지]
- 30%(약 8~10문장)마다 새 질문을 하나 심는다. 답을 다 주지 않고 넘어가 다음 장면에서 회수한다.
- 40~60% 지점에는 반전·재환기를 둔다. 앞에서 믿게 한 것을 뒤집거나, 예상 밖 숫자를 꺼낸다. ("그런데 장부의 마지막 줄은 달랐습니다")
- 같은 표현·같은 문장 구조를 반복하지 않는다. "그런데"도 세 번 넘게 쓰지 않는다.
- 마지막 문장은 여운·반전 질문·다음 사연 연결 훅이다. "시청해 주셔서 감사합니다", "구독과 좋아요 부탁드립니다", "다음 영상에서 만나요" 같은 마무리 인사를 절대 쓰지 않는다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다(마지막 문장도 마침표·물음표로 끝난다).

[출력]
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.
- 숫자는 말하듯 읽는다. (예: 3,200만 원 → 삼천이백만 원)
"""

SENIOR_SERIES_RULES = """[시리즈·습관형 마무리 — 구독 전환 기준]
- 마지막 문장은 억지 '구독과 좋아요' 홍보가 아니라 다음 사연 예고로 자연스럽게 잇는 1문장 클로징으로 끝낸다. (예: "다음 사연에서는 ~한 어머니의 이야기를 들려드리겠습니다.")
- 도입부와 마무리에서 오늘날 시청자의 삶·돈·습관과 연결되는 한 줄을 자연스럽게 넣는다.
- 단발성보다 매일 이어 들을 수 있는 '인생사연' 시리즈로 묶는다.
- **[일상 체감 숫자 비유 — 필수]** 추상 수치만 말하지 말고 시청자가 바로 체감할 일상 비교로 바꿔 말한다. (예: "사과 한 봉지값", "한 달 관리비")
"""

MODERN_ONLY_RULES = """[현대 배경 고정 — 필수]
- 이 사연은 지금(2020년대) 대한민국의 이야기다. 아파트·병원 복도·거실 식탁·통장·전화기·공원 벤치·마트·버스·휴대폰·창가·찻잔·노을 같은 현대의 일상만 나온다.
- 과거 봉건 시대·옛 관청·전통 가옥·옛 복식·옛 기록·옛 시대극 같은 과거 배경과 단어는 어떤 이유로도 쓰지 않는다. (연도는 1950년대~2020년대만 쓴다)
- 요청 제목이 현대 사연이면 제목·화자·사건을 그대로 따르고, 다른 시대·다른 이야기로 바꾸지 않는다.
"""


def retention_rules(minutes=None):
    """v2.3.77 — 중장편(12분 이상) 리텐션 비트 3회 규칙."""
    beats = retention_beats(minutes)
    if not beats:
        return ""
    _txt = " · ".join("%g분" % b for b in beats)
    return ("[15~20분 리텐션 — 갈등·반전 비트 3회 (필수)]\n"
            "- 대략 %s 지점마다 작은 반전·새 갈등·감정 전환 비트를 최소 3회 배치한다. 한 번에 몰지 말고 골고루 나눈다.\n"
            "  · 1차(%g분 무렵): 앞에서 믿게 한 것을 살짝 흔드는 새 사실 하나 (\"그런데 그날 밤, 전화가 또 울렸습니다.\")\n"
            "  · 2차(%g분 무렵): 새 갈등이나 인물의 속마음이 드러나는 전환 (\"알고 보니 아들은 그 돈을 이미 써 버린 뒤였습니다.\")\n"
            "  · 3차(%g분 무렵): 가장 큰 감정 전환·반전 (\"그런데 장부의 마지막 줄에는 다른 이름이 적혀 있었습니다.\")\n"
            "- 비트마다 \"그런데·하지만·그날 밤·그 순간·며칠 뒤·알고 보니\" 같은 전환 표지로 흐름을 끊고 새 궁금증을 심는다.\n"
            "- 한 비트가 끝나면 반드시 다음 질문을 하나 남기고 넘어간다. 시청자가 중간에 나가지 않게 한다.\n"
            % (_txt, beats[0], beats[1], beats[2]))


def opening_greeting(text):
    """v2.3.77 — 첫 문장이 인사·서론으로 시작하면 그 표현을 돌려준다(없으면 "")."""
    t = str(text or "").strip()
    if not t:
        return ""
    m = _OPENING_GREETING_RE.match(t)
    if m:
        return m.group(1)
    head = re.split(r"(?<=[.!?…])\s+", t, 1)[0][:24]
    for w in OPENING_BAN:
        if head.startswith(w):
            return w
    return ""


def opening_report(scenes):
    """v2.3.77 — 0초 오프닝 품질 점검(인사말로 시작하는가)."""
    first = str((scenes or [{}])[0].get("text") or "") if scenes else ""
    g = opening_greeting(first)
    return {"ok": not g, "greeting": g, "first": first[:60]}


def opening_fix(scenes):
    """v2.3.77 — 첫 장면이 인사·서론으로 시작하면 그 문장을 덜어내 0초 훅으로 자동 교정."""
    sc = [dict(x) for x in (scenes or [])]
    if not sc:
        return {"ok": True, "fixed": False, "greeting": "", "removed": "", "scenes": sc}
    first = str(sc[0].get("text") or "")
    g = opening_greeting(first)
    if not g:
        return {"ok": True, "fixed": False, "greeting": "", "removed": "", "scenes": sc}
    sents = [x for x in re.split(r"(?<=[.!?…])\s+", first.strip()) if x.strip()]
    drop = 0
    for i, s in enumerate(sents[:3]):
        if opening_greeting(s) or (i == 0 and ("오늘" in s[:10] or "지금부터" in s[:10])):
            drop += 1
        else:
            break
    if drop == 0:
        drop = 1
    if drop >= len(sents):
        return {"ok": False, "fixed": False, "greeting": g, "removed": "", "scenes": sc}
    rest = " ".join(sents[drop:]).strip()
    sc[0]["text"] = rest
    return {"ok": True, "fixed": True, "greeting": g, "removed": " ".join(sents[:drop]),
            "scenes": sc}


def hook10_report(scenes):
    """v2.3.77 — 첫 10초(첫 1~2문장)에 대사·숫자·핵심 갈등이 있는가."""
    first = str((scenes or [{}])[0].get("text") or "") if scenes else ""
    sents = re.split(r"(?<=[.!?…])\s+", first.strip())
    head = " ".join(sents[:2]).strip()
    has_num = bool(re.search(r"\d|[영일이삼사오육칠팔구십백천만억]+\s*(?:원|만|억|년|살|세|개월|일|명|번)", head))
    has_quote = bool(re.search(r"[\"“”「『'][^\"“”「』』\n]{2,}[\"“”」』']", head))
    has_conflict = any(w in head for w in HOOK10_CONFLICT)
    return {"ok": bool(has_num or has_quote or has_conflict), "number": has_num, "quote": has_quote,
            "conflict": has_conflict, "first": head[:80]}


def retention_report(scenes, minutes=None):
    """v2.3.77 — 갈등·반전 비트가 대본 앞·중간·뒤 세 구간에 골고루 3회 이상 있는가."""
    texts = [str((s or {}).get("text") or "") for s in (scenes or [])]
    full = "\n".join(texts)
    n = len(full)
    if n <= 0:
        return {"ok": False, "count": 0, "parts": [0, 0, 0], "totalChars": 0, "hits": []}
    hits = []
    for w in TWIST_MARKERS:
        st = 0
        while True:
            i = full.find(w, st)
            if i < 0:
                break
            hits.append({"pos": i, "word": w})
            st = i + len(w)
    hits.sort(key=lambda h: h["pos"])
    parts = [0, 0, 0]
    for h in hits:
        parts[min(2, int(h["pos"] * 3 / n))] += 1
    return {"ok": (len(hits) >= 3 and all(p >= 1 for p in parts)), "count": len(hits),
            "parts": parts, "totalChars": n, "hits": hits[:30]}


def ending_question(scenes, default=""):
    """v2.3.77 — 대본 마지막에서 시청자 공감 질문 1줄을 찾는다(없으면 기본 질문)."""
    sc = list(scenes or [])
    tail = sc[-2:] if len(sc) >= 2 else sc
    for s in reversed(tail):
        sents = [x.strip() for x in re.split(r"(?<=[.!?…])\s+", str((s or {}).get("text") or "")) if x.strip()]
        for x in reversed(sents):
            if ("?" in x or x.endswith("까요") or x.endswith("까요.")) and any(
                    k in x for k in ("여러분", "어떻게", "하셨", "라면", "어땠", "어떠셨")):
                return x
    return str(default or "").strip() or SENIOR_QUESTION_LINE


def senior_pinned_comment(question=""):
    """v2.3.77 — 첫 댓글(고정댓글) 문구: 시청자 공감 질문 + 댓글 유도."""
    q = str(question or "").strip() or SENIOR_QUESTION
    if "?" not in q:
        q = SENIOR_QUESTION
    return (q + " 영상 속 사연과 비슷한 경험이 있으시면 댓글로 들려주세요. "
            "다음 사연도 이어서 준비하고 있습니다.")


def script_rules(mode, preset="", topic="", title="", minutes=None):
    """대본 프롬프트에 덧붙일 모드별 규칙."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.script_rules(preset)
    if m == MODE_SLEEP:
        return sleep_mod.script_rules(preset)
    if m == MODE_CHART:
        return chart_mod.script_rules(preset)
    if m == MODE_INFOGRAPHIC:
        return info_mod.script_rules(preset)
    if m == MODE_HEALTH:
        return health_mod.script_rules(preset, topic=topic or title)
    if m == MODE_ESSAY:
        return essay_mod.script_rules(preset)
    if m != MODE_STORY:
        return ""
    p = normalize_preset(preset, MODE_STORY)
    if p == SENIOR_PRESET:
        # v2.3.78 — story 기본(senior): 현대 인생사연 프롬프트(과거 시대 기본값 0)
        out = LIFE_STORY_SCRIPT + "\n" + SENIOR_SERIES_RULES + "\n" + OPENING_HOOK_RULES
        out += "\n" + retention_rules(minutes if _long_form(minutes) else 15)
        out += "\n" + ENDING_QUESTION_RULES
        out += "\n" + SENIOR_SCRIPT
        out += "\n" + MODERN_ONLY_RULES
        # v2.3.81 — 대본을 쓰는 AI에게도 그림은 '적당하게 밝은' 낮·오후 자연광으로 그리라고 못 박는다
        out += "\n" + SENIOR_BRIGHT_RULES
        return out
    out = STORY_SCRIPT + "\n" + SERIES_RULES + "\n" + OPENING_HOOK_RULES
    if _long_form(minutes):
        out += "\n" + retention_rules(minutes)
        out += "\n" + ENDING_QUESTION_RULES
    if p == "business":
        out += "\n" + BUSINESS_SCRIPT
    return out


def image_prompt_rules(mode, preset=""):
    """장면 설계도(imagePromptEn)에 덧붙일 그림 지시."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return ("- [스틱맨 모드] 그림을 그리지 않는다. imagePromptEn은 비우거나 장면을 설명하는 짧은 한국어로 써도 된다. "
                "대신 leftCaption·rightCaption·leftFace·rightFace·게이지 값이 화면을 이룬다.")
    if m == MODE_SLEEP:
        return ("- [수면 낭독 모드] 장면 그림은 장면마다 그리지 않고 **고화질 배경 1~3장만** 만든다. "
                "imagePromptEn은 풍경·건축·우주·바다·서재·불빛 같은 분위기 배경 전용으로 쓴다 — "
                "사람 얼굴 클로즈업·인물 클로즈업·군중은 절대 넣지 않는다(no people, no faces). 어둡고 잔잔한 톤.")
    if m == MODE_CHART:
        return ("- [랭킹 차트 모드] AI 그림을 그리지 않는다. imagePromptEn은 비워 둔다. "
                "화면은 움직이는 막대그래프(랭킹 레이스)로 그려진다.")
    if m == MODE_INFOGRAPHIC:
        return info_mod.image_prompt_rules()
    if m == MODE_HEALTH:
        return ("- [건강 도표 모드] AI 그림을 그리지 않는다. imagePromptEn은 비워 둔다. "
                "화면은 코드로 직접 그리는 스틱맨 자세 도해·비교 도표(0원)다.")
    if m == MODE_ESSAY:
        return ("- [교양·철학 만화 모드] 각 장면은 다크 무드 편집 만화풍 일러스트(이클립스 톤)로 그려진다. "
                "imagePromptEn은 영문 16:9 다크 만화 일러스트 묘사(20~35단어)로 쓴다 — 잉크 선, "
                "슬레이트·앰버 조명, 글자·말풍선·워터마크 없음(no text, no speech bubbles, no watermark).")
    if m != MODE_STORY:
        return ""
    if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        # v2.3.78 — story 기본(senior): 현대 인생사연 화풍 · 뒷모습/실루엣/손/빈 공간/풍경만
        return ("- [현대 인생사연 화풍] imagePromptEn은 현대 대한민국의 가족·노후 사연 한 장면을 따뜻한 시네마틱 실사풍 스틸로 그릴 영어 20~35단어다. "
                "반드시 ①현대 대한민국 배경(아파트 거실, 병원 복도, 거실 식탁, 통장, 전화기, 공원 벤치, 창가, 찻잔, 빈 식탁, 벽시계, 노을 풍경) "
                "②사람은 뒷모습(back view)이나 멀리서 본 실루엣(distant silhouette), 또는 손(hands holding a mug, envelope or phone)만 "
                "③빈 공간·정물·풍경 중 하나를 넣는다. "
                "얼굴 클로즈업 금지 — 눈·코·입·정면 얼굴을 묘사하지 않는다. 사람은 카메라를 등지거나 화면 밖 실루엣으로만 그린다. "
                "대사 상자·글자·좌우 나뉜 구도·여러 칸 배열은 절대 넣지 않는다(no text, no lettering, no watermark). "
                "긍정 규칙(반드시 포함): back view, distant silhouette, hands, empty room, empty dining table, "
                "warm window light, warm atmospheric landscape. "
                "[구도 교대 — v2.3.79] 바로 앞 장면과 같은 구도(창가·실루엣·뒷모습)를 연달아 쓰지 않는다. "
                "장면마다 소재를 바꿔 쓴다: 찻잔, 빈 식탁, 현관문, 계단, 손, 골목, 병원 복도·대기 의자, "
                "노을 지는 아파트, 지갑·통장. "
                "과거 봉건 시대·전통 가옥·옛 복식·옛 시대극 배경은 절대 넣지 않는다. 현대 물건만 쓴다. "
                "사진·3D·일본 애니 느낌은 쓰지 않는다. "
                + SENIOR_BRIGHT_RULES)
    base = ("- [웹툰 화풍] imagePromptEn은 한국 웹툰(2D 디지털 일러스트)으로 그릴 **한 장면**을 영어 20~35단어로 쓴다. "
            "반드시 ①누가(나이·역할·복장) ②무엇을 하는 중인지(행동·표정) ③어디서(구체적 장소: 3평 토스트 가게 철판 앞, "
            "학원가 골목, 사무실 책상, 아파트 주방, 편의점 계산대) ④시간·날씨·빛을 넣는다. "
            "'close-up portrait', 'plain background', 'empty wall', 'simple shapes'처럼 얼굴만 크게 그리거나 배경을 비우는 지시는 쓰지 않는다. "
            "인물은 매 장면 다른 사람이 아니라 같은 화자다(나이·머리·복장을 반복). "
            "사진·3D·일본 만화·중국 만화 느낌은 쓰지 않는다. 말풍선·글자·간판 글씨는 넣지 않는다. "
            "(no speech bubble, no text, no lettering)")
    if normalize_preset(preset, MODE_STORY) == "business":
        base += (" 잉여 장부·영수증·계산기·매장 카운터 같은 소품을 넣어 '장부' 이야기임이 보이게 한다.")
    return base


# ------------------------------------------------------------------ 설명란 고지
FICTION_NOTICE = ("※ 등장인물과 대화 일부는 창작이며, 주요 수치와 사건은 보도·공식 자료를 "
                  "바탕으로 구성했습니다.")
STORY_AI_NOTICE = ("[안내] 본 영상의 그림과 목소리는 AI로 만들었습니다. 실제 인물·업체의 "
                   "공식 입장이 아니며, 확인된 보도·공식 자료를 바탕으로 재구성한 스토리입니다.")


# v2.3.88 — 🩺 옛 건강 채널 면책 문구가 story(현대 인생사연) 설명란에 남던 결함을 막는다.
#   1호 알고보면 TV 채널 프로필(channels[0].disclaimer)에 '참고용 건강·생활 정보 … 의학적 진단·치료를
#   대신하지 않습니다' 가 들어 있어, story 모드로 만든 시니어 사연 설명란에도 그대로 붙었다.
HEALTH_DISCLAIMER_HINTS = ("참고용 건강", "건강·생활 정보", "의학적 진단", "치료를 대신하지",
                           "건강 정보이며", "참고용 건강 정보")


def is_health_disclaimer_text(text):
    """옛 건강 채널 면책 문구인가 — story 모드 설명란에서는 절대 넣지 않는다."""
    t = str(text or "")
    return any(h in t for h in HEALTH_DISCLAIMER_HINTS)


def scrub_health_disclaimer(text):
    """설명란 글에서 건강·의학 면책 문구가 든 줄을 통째로 들어낸다(빈 줄 정리)."""
    raw = str(text or "")
    if not raw:
        return raw
    lines = [ln for ln in raw.splitlines() if not is_health_disclaimer_text(ln)]
    out = "\n".join(lines)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()


def notices(mode, channel=None, topic="", preset=""):
    """설명란에 넣을 고지문 목록. v2.3.45 — health 는 채널 이름·주제별 문구. v2.3.50 — preset 으로 일상·도시 원리 분기."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.notices()
    if m == MODE_SLEEP:
        return sleep_mod.notices()
    if m == MODE_CHART:
        return chart_mod.notices()
    if m == MODE_INFOGRAPHIC:
        return info_mod.notices()
    if m == MODE_HEALTH:
        return health_mod.notices(channel or health_mod.DEFAULT_CHANNEL_NAME, topic, preset=preset)
    if m == MODE_ESSAY:
        return essay_mod.notices()
    if m != MODE_STORY:
        return []
    # v2.3.77 — 인생사연 라디오(시니어 사연)는 창작·각색 + AI 안내를 깔끔한 한 줄로
    if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return [SENIOR_NOTICE]
    return [FICTION_NOTICE, STORY_AI_NOTICE]


def ai_notice(mode, channel=None, preset=""):
    """영상 속 그림·목소리 안내 — 스틱맨은 'AI 이미지'가 아니다."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.STICKMAN_AI_NOTICE
    if m == MODE_SLEEP:
        return sleep_mod.SLEEP_AI_NOTICE
    if m == MODE_CHART:
        return chart_mod.CHART_AI_NOTICE
    if m == MODE_INFOGRAPHIC:
        return info_mod.ai_notice()
    if m == MODE_HEALTH:
        return health_mod.ai_notice(channel or health_mod.DEFAULT_CHANNEL_NAME, preset=preset)
    if m == MODE_ESSAY:
        return essay_mod.ai_notice()
    if m == MODE_STORY and normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return SENIOR_NOTICE
    return ""


TITLE_TYPES = ("호기심형", "숫자형", "반전형")


def alt_title_hint(mode, preset=""):
    if is_stickman(mode):
        return stick_mod.alt_title_hint()
    if is_sleep(mode):
        return sleep_mod.alt_title_hint()
    if is_chart(mode):
        return chart_mod.alt_title_hint()
    if is_infographic(mode):
        return info_mod.alt_title_hint()
    if is_health(mode):
        return health_mod.alt_title_hint(preset=preset)
    if is_essay(mode):
        return essay_mod.alt_title_hint()
    if is_story(mode):
        return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목(호기심형·숫자형·반전형). "
                "숫자형은 실제 수치를 제목 앞에, 반전형은 '그런데'로 뒤집는 구조. 각 32자 이내, 낚시 금지.")
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목(호기심형·숫자형·반전형). "
            "숫자형은 연도·수치를 제목 앞에, 반전형은 통념을 뒤집는 구조. 각 32자 이내, 낚시 금지.")


def thumbnail_hint(mode, topic="", channel="", handle="", preset=""):
    if is_stickman(mode):
        return stick_mod.thumbnail_hint()
    if is_sleep(mode):
        return sleep_mod.thumbnail_hint()
    if is_chart(mode):
        return chart_mod.thumbnail_hint()
    if is_infographic(mode):
        return info_mod.thumbnail_hint()
    if is_health(mode):
        return health_mod.thumbnail_hint(topic=topic, channel=channel or health_mod.DEFAULT_CHANNEL_NAME,
                                         handle=handle or health_mod.CHANNEL_HANDLE, preset=preset)
    if is_essay(mode):
        return essay_mod.thumbnail_hint()
    if is_story(mode):
        if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
            return ("thumbnail_lines는 3~4단어의 노란·흰 큰 글씨 카피 1~2줄(각 10자 이내) — 감정 단어 + 숫자/돈을 박는다 "
                    "(예: '퇴직금 2억', '아내가 쓰러진 날', '며느리 계산기'). 설명·조사로 끝내지 않는다. "
                    "thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄. "
                    "썸네일 배경은 현대 따뜻한 창가·빈 식탁·노을 풍경·뒷모습 위주다.")
        return ("thumbnail_lines는 2~4어절의 굵은 카피 1~2줄(각 10자 이내). 모바일에서도 한눈에 읽히게. "
                "숫자나 대비가 들어가면 더 좋다. thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄.")
    return ("thumbnail_lines는 2~4어절의 굵은 카피 1~2줄(각 10자 이내). 모바일에서도 한눈에 읽히게. "
            "숫자나 대비가 들어가면 더 좋다. thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄.")


# ------------------------------------------------------------------ 댓글
def first_comment(mode, title="", url="", preset="", question=""):
    """업로드 직후 채널 주인이 다는 따뜻한 첫 댓글(질문·응원). 어뷰징 아님.

    v2.3.77 — 인생사연 라디오(senior)는 대본 엔딩의 시청자 공감 질문("여러분이라면 어떻게 하셨을까요?")을
    첫 댓글로 자동 등록한다(commentThreads.insert · 기존 v2.3.74 흐름 재사용).
    """
    if is_stickman(mode):
        return stick_mod.first_comment(title, url, preset)
    if is_sleep(mode):
        return sleep_mod.first_comment(title, url, preset)
    if is_chart(mode):
        return chart_mod.first_comment(title, url, preset)
    if is_infographic(mode):
        return info_mod.first_comment(title, url, preset)
    if is_health(mode):
        return health_mod.first_comment(title, url, preset)
    if is_essay(mode):
        return essay_mod.first_comment(title, url, preset)
    if is_story(mode):
        if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
            return senior_pinned_comment(question)
        if normalize_preset(preset, MODE_STORY) == "business":
            body = ("이 영상에 나온 장부 숫자, 여러분 가게나 회사와 비슷한가요? "
                    "어느 항목이 가장 크게 나가는지 댓글로 알려 주시면 다음 편에서 함께 계산해 보겠습니다. "
                    "끝까지 봐 주셔서 고맙습니다.")
        else:
            body = ("영상 속 이야기, 끝까지 봐 주셔서 고맙습니다. "
                    "혹시 비슷한 일을 겪으셨다면 어땠는지 댓글로 들려주세요. "
                    "다음 편에서 이어지는 이야기를 준비하고 있습니다.")
    else:
        body = ("영상 끝까지 봐 주셔서 고맙습니다. "
                "이 이야기에서 가장 궁금한 점은 무엇인가요? 댓글로 남겨 주시면 다음 편에서 이어가겠습니다.")
    return body.strip()


def hashtags(mode, preset="", topic="", channel=""):
    """모드별 기본 해시태그."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.hashtags()
    if m == MODE_SLEEP:
        return sleep_mod.hashtags(preset)
    if m == MODE_CHART:
        return chart_mod.hashtags(preset)
    if m == MODE_INFOGRAPHIC:
        return info_mod.hashtags(preset)
    if m == MODE_HEALTH:
        return health_mod.hashtags(preset, topic=topic, channel=channel or health_mod.DEFAULT_CHANNEL_NAME)
    if m == MODE_ESSAY:
        return essay_mod.hashtags(preset)
    if m == MODE_STORY:
        if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
            return ["#인생사연", "#시니어", "#가족이야기", "#노후", "#라디오"]
        return ["#웹툰", "#실화", "#이슈"]
    return ["#역사", "#다큐"]


def playlist(mode, preset="", topic="", channel=""):
    """모드별 기본 재생목록."""
    m = normalize_mode(mode)
    if m == MODE_STICKMAN:
        return stick_mod.playlist()
    if m == MODE_SLEEP:
        return sleep_mod.playlist(preset)
    if m == MODE_CHART:
        return chart_mod.playlist(preset)
    if m == MODE_INFOGRAPHIC:
        return info_mod.playlist(preset)
    if m == MODE_HEALTH:
        return health_mod.playlist(preset, topic=topic, channel=channel)
    if m == MODE_ESSAY:
        return essay_mod.playlist(preset)
    if m == MODE_STORY:
        if normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
            return "인생사연 라디오"
        return "실화 스토리"
    return "역사 미스터리"


def meta_extra(mode, preset="", topic="", channel="", handle=""):
    """메타 프롬프트에 덧붙일 모드별 키워드 지침."""
    m = normalize_mode(mode)
    if m == MODE_SLEEP:
        return sleep_mod.meta_prompt_extra()
    if m == MODE_CHART:
        return chart_mod.meta_prompt_extra()
    if m == MODE_INFOGRAPHIC:
        return info_mod.meta_prompt_extra()
    if m == MODE_HEALTH:
        return health_mod.meta_prompt_extra(topic=topic, channel=channel or health_mod.DEFAULT_CHANNEL_NAME,
                                            handle=handle or health_mod.CHANNEL_HANDLE, preset=preset)
    if m == MODE_ESSAY:
        return essay_mod.meta_prompt_extra()
    if m == MODE_STORY and normalize_preset(preset, MODE_STORY) == SENIOR_PRESET:
        return ("- 인생사연 라디오(senior): pinned_comment는 시청자 공감 질문(\"%s\") 한 줄로 시작해 "
                "비슷한 경험을 댓글로 들려달라는 1~2문장으로 쓴다. description도 따뜻한 존댓말로."
                % SENIOR_QUESTION)
    return ""


def shorts_comment(main_url="", main_title=""):
    lines = ["본편에서 이어집니다."]
    if main_title:
        lines.append("▶ " + _clip(main_title, 80))
    if main_url:
        lines.append("▶ 본편 전체 보기 " + main_url)
    return "\n".join(lines).strip()


PIN_HINT = ("유튜브 API는 댓글 '상단 고정'을 지원하지 않습니다. 댓글은 자동으로 올라가고, "
            "고정은 유튜브 스튜디오에서 그 댓글의 ⋮ → '고정'을 한 번 눌러 주세요.")
