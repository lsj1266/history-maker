# -*- coding: utf-8 -*-
"""v2.3.41 — 🔥 헬마드 공식 + 참여형 대본 엔진 (알고보면 TV 자동 내장).

성재님 2026-12-24 — 헬마드 「소련&미군의 풀업 턱걸이 루틴」 구조 + `"그대로진행"` 지시:
  · 권위 후킹        — 공공기관·공식 통계·원리 근거로 첫 3초를 잡는다
  · 숫자 3~5단계     — 명확한 금액·기준·조건을 단계로 비교한다
  · 실제 금액/수치   — 연금·생활비: 월/연/10년 예시 계산 · 건강: 일/주/개월 변화 수치
                       (허위 실명·거짓 뉴스 금지 · '예를 들어/가정하면'으로 가정임을 밝힘)
  · 시청자 공감 한 마디 — 50~60대 현실 상황 톤 (딱딱한 교과서 낭독 제거)
  · 원리 한 줄       — 쉬운 비유로 왜 그런지 한 줄
  · 고정댓글 자동     — 저장용 5줄 체크표 + 댓글 유도 질문 1줄
                       (예: "몇 번이 제일 헷갈리셨나요?")

이 모듈은 ① 대본·설계도 프롬프트 블록 ② 고정댓글 생성/정리 ③ 공식 검증기
④ 사실 검증 주의 표시(수치 출처·연도 기준)를 한 곳에 둔다. 부르는 쪽은
engine/script.py · engine/health.py · 서버.py · engine/golden_axes.py.
"""
import re

# ---------------------------------------------------------------- 축
AXIS_KEYS = ("health", "money", "home")
AXIS_LABEL = {"health": "건강·운동", "money": "연금·생활비·지원금", "home": "생활상식·원리"}
AXIS_EMOJI = {"health": "🩺", "money": "💰", "home": "🏠"}
_AXIS_ALIASES = {
    "health": "health", "건강": "health", "운동": "health", "건강/운동": "health",
    "건강·운동": "health", "몸": "health", "도표": "health",
    "money": "money", "연금": "money", "생활비": "money", "지원금": "money",
    "연금/생활비/지원금": "money", "연금·생활비·지원금": "money", "연금/생활비": "money",
    "절약": "money",
    "home": "home", "생활상식": "home", "원리": "home", "생활상식/원리": "home",
    "생활상식/원리(지식통 5단계)": "home", "지식통": "home", "집": "home",
    "how_it_works": "home",
}

# 축 자동 판별용 낱말 (주제 제목 → 축)
_MONEY_WORDS = ("연금", "기초연금", "국민연금", "건강보험", "피부양자", "보험료", "지원금", "생활비",
                "전기요금", "가스요금", "통신비", "연말정산", "절약", "환급", "수당", "복지",
                "공과금", "관리비", "대출", "이자", "예금", "적금", "세금", "감면", "급여",
                "퇴직", "퇴직금", "실업급여", "국민연금공단", "복지부", "건보")
_HOME_WORDS = ("보일러", "에어컨", "세탁기", "냉장고", "곰팡이", "결로", "제습", "누수", "가전",
               "교각", "터널", "현수교", "다리", "지하철", "고층", "엘리베이터", "기계", "원리",
               "구조", "공학", "압력밥솥", "이중창", "냉각탑", "전구", "동파", "배수")

# ---------------------------------------------------------------- 공식
FORMULA_NAME = "헬마드 공식"
FORMULA = ("authority", "steps", "real_money", "empathy", "principle", "pinned")
FORMULA_LABEL = {
    "authority": "권위 후킹",
    "steps": "숫자 단계",
    "real_money": "실제 금액·수치 비교",
    "empathy": "시청자 공감 한 마디",
    "principle": "원리 한 줄",
    "pinned": "고정댓글 체크표+질문",
}
FORMULA_LINE = ("헬마드 공식 — 권위 후킹 → 숫자 3~5단계 → 실제 금액·수치 비교 → 시청자 공감 한 마디 "
                "→ 원리 한 줄 → 고정댓글 5줄 체크표+질문")

# ---------------------------------------------------------------- 사실 검증 · 안전 가드
FACTCHECK_YEAR = "2026"
FACTCHECK_SOURCES = ("국민연금공단", "보건복지부", "국민건강보험공단", "질병관리청", "통계청")
FACTCHECK_NOTE = {
    "money": ("※ 이 영상의 수치는 2026년 공개 기준(국민연금공단·보건복지부·국민건강보험공단 등)을 "
              "바탕으로 재구성한 예시이며, 실제 금액·자격·조건은 개인 상황과 해당 연도 기준에 따라 달라집니다."),
    "home": ("※ 이 영상의 수치는 공개 자료·표준 기준을 바탕으로 한 예시이며, 실제 사용 환경·기기에 따라 "
             "달라질 수 있습니다."),
    "health": ("※ 이 영상의 수치는 공개 자료·권장 기준을 바탕으로 한 예시이며, 개인 건강 상태에 따라 "
               "달라질 수 있습니다. 의학적 진단·치료를 대신하지 않습니다."),
}
FACTCHECK_SHORT = {
    "money": "※ 수치는 2026년 공개 기준 예시 — 실제 금액·자격은 개인 상황·해당 연도 기준에 따라 다릅니다.",
    "home": "※ 수치는 공개 기준·예시 가정 — 실제 사용 환경에 따라 다를 수 있습니다.",
    "health": "※ 수치는 공개 기준·예시 — 개인 건강 상태에 따라 다릅니다.",
}
MONEY_CAUTION = ("적용 전 확인: 공식 자료의 해당 연도·출처 기준 · 노란딱지/의료 진단 단정 금지 · "
                 "허위 실명·거짓 뉴스 금지 · 확정 수익·원금 보장 표현 금지")

# 금지 표현 — 자극(노란딱지) · 의료 진단 단정
SENSATIONAL_BAN = ("충격", "경악", "소름", "최악", "섬뜩", "공포")
MEDICAL_BAN = ("완치", "치료됩니다", "치료 효과", "예방 효능", "재발 방지", "병이 낫", "질환이 낫",
               "진단합니다", "처방합니다", "의학적으로 보장")

# 교과서·뉴스 낭독체 금지 (성재님 2026-12-24 "교과서읽기식말고.")
TEXTBOOK_BAN = ("에 따르면", "로 알려져 있다", "로 알려져 있습니다", "다음과 같습니다", "다음과 같다",
                "이상입니다", "요약하면", "결론적으로", "지금부터 알아보겠습니다", "살펴보겠습니다",
                "알아보겠습니다", "첫 번째로 살펴볼", "설명드리겠습니다", "말씀드리겠습니다",
                "입니다. 또한", "입니다. 따라서", "입니다. 즉", "것으로 나타났습니다", "시사하는 바")
# 짧은 호흡의 구어체 스토리텔링 표지 (교과서 낭독체 대신)
STORY_MARKERS = ("잠깐만요", "자, ", "자,", "해볼까요", "해 볼까요", "어떨까요", "를까요",
                 "그런데 말", "그런데 이", "여기서 잠깐", "이게 왜", "왜 그럴까", "맞죠", "이죠",
                 "거예요", "거죠", "는데요", "잖아요", "더라고요", "하시는 게", "들 많으시",
                 "생각해 보", "겨우", "딱 ", "정말", "바로 이")

# 공식 검증용 표지
AUTHORITY_MARKERS = ("국민연금공단", "보건복지부", "국민건강보험공단", "건강보험공단", "질병관리청",
                     "통계청", "복지부", "공단", "공식", "기준", "통계", "조사", "연구", "발표",
                     "학회", "권장", "원리", "자료", "규정", "법", "매뉴얼", "설명서")
EMPATHY_MARKERS = ("시죠", "으시죠", "많으시죠", "해 보셨", "해보셨", "겪어", "겪으", "주변에서",
                   "주변에", "혹시", "그쵸", "그렇죠", "여러분", "혹시나", "다들", "많이들",
                   "한번쯤", "한 번쯤", "고민", "걱정")
PRINCIPLE_MARKERS = ("원리", "때문입니다", "때문이죠", "때문에", "쉽게 말해", "쉽게 말하면",
                     "비유", "마치", "결국", "왜냐하면", "이유입니다", "이유는")

_NUM_UNIT = re.compile(r"\d[\d,\.]*\s*(?:만\s*)?원")
_HEALTH_NUM = re.compile(r"\d+(?:\.\d+)?\s*(?:시간|분|초|번|회|세트|일|주|개월|개월째|년|개|%|mmHg|mg|ml|mL|걸음|보)")
_DATE_NUM = re.compile(r"\d+(?:\.\d+)?\s*(?:일|주|개월|회|분|원|만\s*원|%|년)")


def normalize_axis(axis, default="health"):
    """축 이름 → health | money | home. 모르는 값이면 default."""
    raw = str(axis or "").strip()
    if not raw:
        return str(default or "")
    key = raw.lower()
    if key in AXIS_KEYS:
        return key
    hit = _AXIS_ALIASES.get(raw) or _AXIS_ALIASES.get(key)
    if hit:
        return hit
    for k, words in (("money", _MONEY_WORDS), ("home", _HOME_WORDS)):
        if any(w in raw for w in words):
            return k
    if any(w in raw for w in ("건강", "운동", "혈압", "혈당", "무릎", "어깨", "걷기", "스쿼트", "근육")):
        return "health"
    return str(default or "")


def axis_of(text, default="health"):
    """주제 제목/문장 → 축 자동 판별 (금액·지원금 낱말 → money, 설비·원리 낱말 → home, 나머지 health)."""
    t = str(text or "")
    if any(w in t for w in _MONEY_WORDS):
        return "money"
    if any(w in t for w in _HOME_WORDS):
        return "home"
    return normalize_axis(default, default="health") or "health"


def is_health_axis(axis):
    return normalize_axis(axis, default="health") in ("", "health")


def is_money(axis):
    return normalize_axis(axis, default="") == "money"


def axis_label(axis):
    return AXIS_LABEL.get(normalize_axis(axis, default="health"), AXIS_LABEL["health"])


def axis_emoji(axis):
    return AXIS_EMOJI.get(normalize_axis(axis, default="health"), AXIS_EMOJI["health"])


def factcheck_note(axis):
    return FACTCHECK_NOTE.get(normalize_axis(axis, default="health"), FACTCHECK_NOTE["health"])


def factcheck_short(axis):
    return FACTCHECK_SHORT.get(normalize_axis(axis, default="health"), FACTCHECK_SHORT["health"])


# ---------------------------------------------------------------- 프롬프트 블록
def _is_midroll(minutes):
    try:
        return 8.0 <= float(minutes or 0) < 10.0
    except Exception:
        return False


def story_tone_block():
    """v2.3.41 — 교과서·뉴스 낭독체 금지 + 짧은 호흡 구어체 스토리텔링 가드.

    성재님 2026-12-24 `"교과서읽기식말고."` — 딱딱한 보고서/설명문 대신 듣는 사람이
    끝까지 보게 되는 리듬·강조·반전 질문을 기본으로 넣는다.
    """
    return (
        "\n[말투 — 교과서·뉴스 낭독체 금지 (최우선)]\n"
        "- 딱딱한 보고서·설명문·뉴스 낭독체로 조목조목 읽지 않는다. "
        "\"~에 따르면 ~입니다\", \"다음과 같습니다\", \"살펴보겠습니다\", \"결론적으로\" 금지.\n"
        "- 짧은 호흡의 구어체 스토리텔링으로 말하듯 쓴다. 예: \"잠깐만요.\", \"자, 계산 딱 해볼까요?\", "
        "\"주변에서도 꽤 많이들 헷갈려 하시는 게…\", \"여기서 잠깐!\", \"그런데 말이죠.\", \"이게 왜 그러냐면요.\"\n"
        "- 문장은 짧게 끊고(25자 안팎), 중간중간 **반전 질문**과 **강조**를 배치한다. "
        "\"정말 그럴까요?\", \"근데 계산해 보면 이야기가 달라집니다\"처럼 듣는 사람의 궁금증을 다시 건드린다.\n"
        "- 사실·수치는 정확히 지킨다. 허위 실명·과장·거짓 뉴스는 금지 — 톤만 말하듯 풀고, 근거는 그대로 밝힌다.\n"
        "- 과한 감탄사·유행어·반말은 쓰지 않는다. 50~60대가 편하게 듣는 친근한 존댓말 구어체.\n"
    )


def formula_block(axis="health", minutes=None):
    """대본 프롬프트에 붙이는 헬마드 공식 지시문 (축별 실제 금액·수치 기준 포함)."""
    ax = normalize_axis(axis, default="health")
    if ax == "money":
        real = ("- [실제 금액 체감 비교 — 연금·생활비·지원금] 공식 기준을 바탕으로 \"예를 들어 월 100만 원 "
                "수령자라면 1년에 12만 원, 10년이면 120만 원 차이\"처럼 **월 / 1년(연) / 10년** 기준으로 "
                "금액 차이를 계산해 보여 준다. 계산은 반드시 \"예를 들어\", \"가정하면\", \"～라고 하면\"으로 "
                "가정임을 밝히고, 기준 연도(예: 2026년 기준)를 말한다.")
        auth = ("- [권위 후킹] 첫 3초 안에 국민연금공단·보건복지부·국민건강보험공단 등 공개 기준이나 "
                "통계·원리를 앞세워 \"무엇이 손해인지\"를 숫자로 던진다.")
    elif ax == "home":
        real = ("- [실제 금액·수치 체감 비교 — 생활상식·원리] \"월 전기요금 5만 원 → 1년 60만 원 → 10년 600만 원\"처럼 "
                "월 / 연 / 10년 또는 일 / 주 / 개월 기준으로 숫자 차이를 보여 준다. \"예를 들어\", \"가정하면\"으로 "
                "가정임을 밝힌다.")
        auth = ("- [권위 후킹] 첫 3초 안에 공식 설명서·표준 시험 기준·과학 원리나 통계를 앞세워 "
                "\"왜 그런지\"를 질문으로 던진다.")
    else:
        real = ("- [실제 수치 체감 비교 — 건강·운동] \"하루 10분 → 1주 뒤 → 4주(한 달) 뒤 → 3개월\"처럼 "
                "**일 / 주 / 개월** 단위 변화 수치를 예시로 보여 준다. \"예를 들어\", \"가정하면\"으로 "
                "가정임을 밝히고, 질병 치료·완치처럼 단정하지 않는다.")
        auth = ("- [권위 후킹] 첫 3초 안에 질병관리청·보건복지부 공개 권장 기준이나 연구·원리를 앞세워 "
                "\"왜 이런 일이 생기는지\"를 질문으로 던진다.")
    return (
        "\n[헬마드 공식 — 참여형 대본 필수 규칙]\n"
        "- [숫자 3~5단계] 핵심 내용은 **3~5단계**로 나눠 말한다. \"첫째/둘째/셋째…\" 또는 \"1번~5번\"으로 "
        "단계를 분명히 밝히고, 단계마다 금액·기준·조건을 하나씩 비교한다.\n"
        + auth + "\n" + real + "\n"
        "- [시청자 공감 한 마디] 50~60대가 실제로 겪는 상황을 부드럽게 한 문장 넣는다. "
        "(예: \"주변에서 이 말 듣고 미리 신청하셨다는 분들 많으시죠.\") 딱딱한 교과서·법령 낭독 톤을 피한다.\n"
        "- [원리 한 줄] 왜 그런지 쉬운 비유 한 줄로 정리한다. (예: \"작은 구멍으로 물이 새는 것과 같습니다.\")\n"
        "- [사실 검증 가드] 확인되지 않은 실명(특정 의사·원장·전문가 이름)이나 거짓 뉴스·사건을 지어내지 않는다. "
        "기관명은 실제 공개 기관만 쓰고, 출처를 확인하지 못한 수치는 연도 기준(\"2026년 기준\")을 밝히며 "
        "예시임을 드러낸다. 질병의 진단·치료·완치·예방 효능을 단정하지 않는다. "
        "\"충격\", \"경악\", \"소름\" 같은 자극 표현을 쓰지 않는다.\n"
        "- [첫 15초 — 이탈 방지] 인사말(\"안녕하세요\"·\"반갑습니다\")·로고·채널 소개·자기소개로 시작하지 않는다. "
        "0초부터 **손해 숫자·금액** 또는 **사실에 근거한 반전 사실**로 바로 후킹한다. "
        "(예: \"한 달에 12만 원, 이걸 모르면 그냥 버립니다.\")\n"
        "- [엔딩 — 연속 시청] 마지막 문장은 **다음 편 예고 한 줄 + 재생목록(연속 시청) 유도**로 닫는다. "
        "(예: \"다음 편은 ~, 이 재생목록에 이어서 담아 두었습니다.\") 억지 '구독과 좋아요'는 쓰지 않는다.\n"
        + story_tone_block()
    )


def plan_block(axis="health", minutes=None):
    """설계도(슬라이드) 프롬프트에 붙이는 헬마드 공식 + 미드롤 챕터 지시."""
    ax = normalize_axis(axis, default="health")
    out = formula_block(ax, minutes)
    if ax == "money":
        out += ("- [슬라이드 구성] 5가지 실수(또는 기준)를 숫자 1번~5번으로 나눠 big_number·checklist 슬라이드에 "
                "담고, 실제 금액 비교는 bar(월/연/10년) · line(기간 변화) 슬라이드로 보여 준다. "
                "단계마다 title 에 번호를 붙인다. (예: \"1번 · 국민연금 조기수령\")\n"
                "- [수치 출처] note 에 \"2026년 공개 기준 예시\"처럼 기준 연도를 적는다.\n")
    elif ax == "home":
        out += ("- [슬라이드 구성] 핵심 단계 3~5개를 숫자로 나누고, 실제 숫자 비교는 bar·line 슬라이드로 보여 준다. "
                "note 에 \"예시 가정 · 기준\"을 적는다.\n")
    else:
        out += ("- [슬라이드 구성] 핵심 단계 3~5개를 숫자로 나누고, 일/주/개월 변화 수치는 line·timeline으로 보여 준다.\n")
    if _is_midroll(minutes):
        out += (
            "- [8~9분 미드롤 본편 — 필수 추가 챕터 3장을 slides 안에 반드시 포함한다]\n"
            "  · {\"type\": \"checklist\", \"title\": \"주의할 점 · 금기\", \"items\": [\"... <- 주의·즉시 중단 신호 4개\"]}\n"
            "  · {\"type\": \"checklist\", \"title\": \"하루 실천 체크리스트\", \"items\": [\"... <- 오늘 바로 확인할 일 4개\"]}\n"
            "  · {\"type\": \"checklist\", \"title\": \"자주 묻는 질문 Q&A\", \"items\": [\"... <- 시청자가 많이 묻는 질문 4개\"]}\n"
        )
    return out


def narration_hint(axis="health", minutes=None):
    """대본 장면 프롬프트에 넣는 축별 안내 (건강 축은 health.narration_hint 를 그대로 쓴다)."""
    ax = normalize_axis(axis, default="health")
    if ax == "money":
        out = ("- 화면에는 금액·기준을 정리한 큰 숫자·막대/꺾은선 도표·체크리스트·체크표가 함께 뜬다. "
               "그 숫자와 기준을 그대로 말로 확인해 준다.\n"
               "- 금액은 \"예를 들어 월 100만 원 수령자라면 1년 12만 원, 10년 120만 원\"처럼 월/연/10년으로 계산해 보여 주고, "
               "\"예를 들어 / 가정하면\"으로 가정임을 밝힌다.\n"
               "- 기준 연도(예: 2026년 기준)를 말하고, 확인하지 못한 실명·뉴스·수치를 지어내지 않는다.\n"
               "- 질병의 진단·치료·완치를 단정하지 않는다. 노란딱지를 부르는 자극 표현을 쓰지 않는다.")
    elif ax == "home":
        out = ("- 화면에는 큰 숫자·막대/꺾은선 도표·체크리스트가 함께 뜬다. 그 숫자와 기준을 그대로 말로 확인해 준다.\n"
               "- 월/연/10년 또는 일/주/개월 기준으로 숫자 차이를 예시로 보여 주고, 가정임을 밝힌다.\n"
               "- 확인되지 않은 실명·뉴스·수치를 지어내지 않는다.")
    else:
        out = ("- 화면에는 스틱맨 자세 도해·비교 막대/꺾은선 차트·체크리스트·30일 타임라인·큰 숫자가 함께 뜬다. "
               "그 숫자와 자세 이름을 그대로 말로 확인해 준다.\n"
               "- 루틴은 정확히 말한다. (예: \"10초×6세트, 세트 사이 30초 휴식\")\n"
               "- 질병 치료·완치 효능은 말하지 않는다. 몸의 감각·자세·습관·연구 수치 중심으로만 말한다.\n"
               "- 통증이 있으면 전문가와 상담하라는 안내를 한 번은 넣는다.")
    out += story_tone_block()
    if _is_midroll(minutes):
        out += ("\n- [8~9분 미드롤 본편] 뻔한 상투어(\"물을 많이 마시세요\"·\"꾸준히 운동하세요\"·\"균형 잡힌 식단\"·"
                "\"스트레스를 줄이세요\")를 반복하지 않는다.\n"
                "- 작동 원리 · 구체 수치·기준 · 흔한 오해 반박 · 개인차·주의 신호를 장면마다 하나씩 녹여 넣는다.\n"
                "- '주의할 점 · 금기' · '하루 실천 체크리스트' · '자주 묻는 질문 Q&A' 장면은 화면의 항목을 "
                "그대로 짚으며 설명한다.")
    return out


def script_rules(axis="health", minutes=None, channel=""):
    """연금·생활비·생활상식 축 대본 규칙 (건강 축은 health.script_rules 를 그대로 쓴다).

    v2.3.45 — channel: 채널 표시명(알고보면 TV · 머니체크 TV …). 비면 기본 '알고보면 TV'.
    """
    ax = normalize_axis(axis, default="health")
    ch = str(channel or "").strip() or "알고보면 TV"
    if ax == "money":
        who = ("당신은 한국 유튜브 '%s'의 **연금·생활비·지원금** 생활 정보 작가입니다. " % ch +
               "40~70대가 매달 손해 보지 않게, 국민연금·건강보험·기초연금·공과금·지원금의 공개 기준을 "
               "숫자와 금액으로 차분히 풀어 줍니다.")
    elif ax == "home":
        who = ("당신은 한국 유튜브 '%s'의 **생활상식·원리** 작가입니다. " % ch +
               "40~70대가 살면서 \"다 아는 줄 알았는데 반대\"인 집 관리·가전·생활 원리를 "
               "숫자와 기준, 쉬운 비유로 차분히 풀어 줍니다.")
    else:
        who = ("당신은 한국 유튜브 '%s'의 **건강·운동** 도표 작가입니다. " % ch +
               "화면에는 코드로 그린 스틱맨 자세 도해·비교 도표가 나오고, 대본은 그 도표를 차분히 설명합니다.")
    out = (who + "\n\n"
           "[구조 — 헬마드 공식 내장]\n"
           "- 1) 권위 후킹(첫 3초): 공공기관·공식 기준·통계·원리 근거로 질문을 던진다.\n"
           "- 2) 숫자 3~5단계: 핵심을 \"첫째/둘째/셋째…\" 또는 \"1번~5번\"으로 나눠 금액·기준·조건을 비교한다.\n"
           "- 3) 실제 금액·수치 체감 비교: 예시 계산으로 차이를 보여 주고 가정임을 밝힌다.\n"
           "- 4) 시청자 공감 한 마디: 50~60대의 현실 상황을 부드럽게 한 문장.\n"
           "- 5) 원리 한 줄: 쉬운 비유로 왜 그런지 한 줄.\n"
           "- 6) 정리: 오늘 바로 확인할 것을 짧게 정리하고 다음 편 예고 + 재생목록 연속 시청 유도로 닫는다.\n"
           "- [첫 15초] 인사말·로고·자기소개를 넣지 않는다. 0초부터 손해 숫자·금액 또는 사실 기반 반전 사실로 후킹한다.\n\n"
           "[안전 톤 — 노란딱지·의료 진단 단정 금지]\n"
           "- 질병의 치료·완치·재발 방지·예방 효능을 단정하지 않는다.\n"
           "- \"충격\", \"경악\", \"소름\", \"최악\" 같은 자극 표현을 쓰지 않는다.\n"
           "- 확인되지 않은 실명·뉴스·수치를 지어내지 않는다. 기관명은 실제 공개 기관만 쓰고, "
           "수치는 기준 연도(예: 2026년 기준)와 \"예시\"임을 밝힌다.\n"
           "- [자료]에 있는 값만 단정해서 인용한다. 자료에 없으면 \"공개 기준으로는 대략\"처럼 밝힌다.\n\n"
           "[1인 내레이터 설명체 — 필수]\n"
           "- 처음부터 끝까지 한 명의 내레이터가 차분하고 친근하게 쭉 설명한다.\n"
           "- 등장인물끼리 말을 주고받는 대사(큰따옴표 대화)를 넣지 않는다.\n"
           "- 한 문장은 25자 안팎, 길어도 45자. \"~습니다/~해요\"를 섞고, 세 문장에 한 번은 짧게 끊는다.\n"
           "- 보고서체·AI 상투어 금지: \"~에 따르면\", \"~로 알려져 있다\", \"따라서\", \"즉\", \"또한\", "
           "\"흥미롭게도\", \"결론적으로\", \"지금부터 알아보겠습니다\", \"살펴보겠습니다\".\n"
           "- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.\n"
           "- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.\n\n"
           "[화면과 말 맞추기]\n"
           "- 장면마다 화면 도표(큰 숫자·금액·막대/꺾은선·체크리스트·체크표)가 함께 뜬다. "
           "도표에 있는 숫자·금액·기준 이름을 그대로 말로 풀어 준다.\n"
           "- 도표를 읽지 말고(\"화면을 보시면\"), 도표의 내용을 문장으로 설명한다.\n"
           + story_tone_block())
    if _is_midroll(minutes):
        out += (
            "\n[8~9분 미드롤 본편 — 깊이 있는 대본 필수 기준]\n"
            "8분 30초(4,400~5,000자)를 아래 네 가지로 채운다.\n"
            "1) 작동 원리(왜 그렇게 되는지)를 단계별로 설명한다.\n"
            "2) 구체적 수치·기준·시점: \"조금·자주\" 대신 몇 원·몇 %·몇 개월·어느 시점부터를 댄다.\n"
            "3) 흔한 오해 반박(반전): \"~라고 생각하기 쉽지만 실은 ~입니다\"로 1~2개 뒤집는다.\n"
            "4) 개인별 차이·주의 신호·숨은 예외: 사람마다 다른 기준·놓치기 쉬운 조건을 넣는다.\n"
            "[금지 — 뻔한 상투어] \"물을 많이 마시세요\"·\"꾸준히 운동하세요\"·\"균형 잡힌 식단\"·"
            "\"스트레스를 줄이세요\" 같은 표면 조언만 늘어놓지 않는다.\n"
            "[꼭 넣을 챕터] '주의할 점 · 금기' / '하루 실천 체크리스트' / '자주 묻는 질문 Q&A' 장면은 "
            "화면의 항목을 그대로 짚으며 설명한다.\n"
            "같은 말을 반복해 길이를 늘리지 않는다 — 새 정보(원리·수치·예외)로 채운다.\n")
    return out


def midroll_block(axis="health", keyword=""):
    """헬마드 축별 8~9분 미드롤 설계도 필수 챕터 블록 (health.plan_prompt 와 같은 문구 모양)."""
    ax = normalize_axis(axis, default="health")
    if ax == "money":
        extra = ("- 슬라이드 제목·sub·note·items 에 구체 제도·금액 이름을 넣는다 (예: '국민연금 조기수령', "
                 "'건강보험 피부양자', '기초연금 소득인정액', '월 12만 원'). 그래야 실사 사진·영상이 자막과 1:1로 맞춰진다.\n"
                 "- query 는 그 장면의 구체 사물·상황을 그대로 영어로 쓴다 (예: \"senior pension paperwork desk\", "
                 "\"hospital insurance card\", \"electricity bill home\"). 'senior'·'home' 같은 범용 단어만 쓰지 않는다.\n")
    elif ax == "home":
        extra = ("- 슬라이드 제목·sub·note·items 에 구체 사물·장치 이름을 넣는다 (예: '보일러 외출 모드', "
                 "'제습기 필터', '세탁기 고무패킹', '창문 결로'). 그래야 실사 사진·영상이 자막과 1:1로 맞춰진다.\n"
                 "- query 는 그 장면의 구체 사물·상황을 그대로 영어로 쓴다 (예: \"boiler thermostat wall\", "
                 "\"washing machine rubber seal\", \"window condensation morning\").\n")
    else:
        extra = ("- 슬라이드 제목·sub·note·items 에 구체 동작과 사물 이름을 넣는다 (예: '의자 짚고 뒤꿈치 운동', "
                 "'혈압', '발목', '화장실 난방'). 그래야 실사 사진·영상이 자막과 1:1로 맞춰진다.\n"
                 "- query 는 그 장면의 구체 사물·동작을 그대로 영어로 쓴다 (예: \"chair squat senior\", "
                 "\"calf raise exercise\", \"blood pressure cuff\").\n")
    return (
        "\n- [8~9분 미드롤 본편 — 필수 얼짜 챕터 3장을 slides 안에 반드시 포함한다]\n"
        "  · {\"type\": \"checklist\", \"title\": \"주의할 점 · 금기\", \"items\": [\"... <- 주의·즉시 중단 신호 4개 (26자 이내)\"]}\n"
        "  · {\"type\": \"checklist\", \"title\": \"하루 실천 체크리스트\", \"items\": [\"... <- 오늘 할 일을 기준·시간과 함께 4개\"]}\n"
        "  · {\"type\": \"checklist\", \"title\": \"자주 묻는 질문 Q&A\", \"items\": [\"... <- 시청자가 많이 묻는 질문 4개\"]}\n"
        "- 같은 말을 반복해 장면 수를 늘리지 않는다. 장면마다 새 정보(원리·수치·반전·예외)를 담는다.\n"
        + extra
    )


def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules="", axis="money", channel=""):
    """연금·생활비·생활상식 축 설계도 프롬프트 — health.normalize_board 가 읽는 slides JSON 모양 그대로."""
    ax = normalize_axis(axis, default="money")
    ch = str(channel or "").strip() or "알고보면 TV"
    n = max(4, int(n_scenes or 5))
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    mid = midroll_block(ax, keyword) if _is_midroll(minutes) else ""
    if ax == "money":
        order = ("- slides 는 정확히 %d개. 장면 순서: 권위 후킹(hook) → 5가지 실수·기준(big_number로 \"1번~5번\" · "
                 "'5가지 한눈에' checklist) → 실제 금액 비교(bar: 월/연/10년 · line: 기간 변화 · note에 \"2026년 공개 기준 예시\") "
                 "→ 원리 한 줄(photo 또는 big_number) → 정리(summary) 흐름.\n"
                 "- 5가지 실수는 서로 겹치지 않게 고르고, 각 실수마다 금액·기준·조건을 하나씩 명확히 적는다.\n")
        ex_q = "senior pension paperwork desk"
    elif ax == "home":
        order = ("- slides 는 정확히 %d개. 장면 순서: 권위 후킹(hook) → 핵심 단계 3~5개(big_number·checklist로 숫자 단계) "
                 "→ 실제 숫자 비교(bar·line: 월/연/10년 또는 일/주/개월) → 원리 한 줄 → 정리(summary) 흐름.\n")
        ex_q = "boiler thermostat wall"
    else:
        order = ("- slides 는 정확히 %d개. 장면 순서: 권위 후킹(hook) → 숫자 단계 3~5개 → 일/주/개월 변화 수치(line·timeline) "
                 "→ 원리 한 줄 → 정리(summary) 흐름.\n")
        ex_q = "chair exercise senior"
    return script_rules(ax, minutes, channel=ch) + (
        "\n[임무] 아래 자료로 유튜브 '%s'(40~70대 생활 정보) 영상의 설계도를 만든다. 주제는 **%s** 하나다.\n"
        "[영상 길이] 약 %s분 → slides 는 정확히 %d개, 각 slide 가 한 장면(약 18초 호흡)이다.\n"
        "[자료]\n%s\n\n"
        "[출력] JSON 하나만. 다른 말 금지.\n"
        "{\n"
        " \"title\": \"클릭하고 싶은 한국어 제목 (30자 이내, 숫자·질문·반전이 보이게. 낚시 금지)\",\n"
        " \"hook\": \"공공기관·공식 기준·원리 근거로 시작하는 첫 문장 (예: '국민연금공단 공개 기준, 조기수령은 한 달에 얼마가 깎일까요?')\",\n"
        " \"theme\": \"ivory (기본 — 밝고 화사한 화이트·아이보리. 어두운 테마는 꼭 필요할 때만 dark)\",\n"
        " \"slides\": [\n"
        "   {\"type\": \"hook\", \"big\": \"큰 후킹 숫자·말 (10자 이내, 예: '10년 120만 원')\", \"title\": \"후킹 한 줄 (36자 이내)\", \"sub\": \"보조 한 줄 (40자 이내)\", \"query\": \"English stock-photo search terms (2~5 words)\"},\n"
        "   {\"type\": \"big_number\", \"number\": \"큰 핵심 숫자·금액 (14자 이내, 예: '월 12만 원')\", \"label\": \"한 줄 설명 (28자 이내)\", \"sub\": \"보조 설명 (40자 이내)\", \"query\": \"English stock-photo search terms (2~5 words)\"},\n"
        "   {\"type\": \"photo\", \"big\": \"큰 숫자·말 (10자 이내)\", \"title\": \"한 줄 (36자 이내)\", \"sub\": \"보조 한 줄 (40자 이내)\", \"query\": \"English stock-photo search terms (2~5 words)\"},\n"
        "   {\"type\": \"bar\", \"title\": \"막대그래프 제목 (26자 이내)\", \"unit\": \"단위 (8자 이내, 예: '만 원')\", \"items\": [{\"name\": \"월\", \"value\": 12}, {\"name\": \"1년\", \"value\": 144}, {\"name\": \"10년\", \"value\": 1440}], \"note\": \"출처·예시 한 줄 (36자 이내 — 예: '2026년 공개 기준 예시 · 가정')\"},\n"
        "   {\"type\": \"checklist\", \"title\": \"5가지 한눈에 (또는 핵심 단계)\", \"items\": [\"1. ... (26자 이내)\", \"2. ...\", \"3. ...\", \"4. ...\", \"5. ...\"]},\n"
        "   {\"type\": \"timeline\", \"title\": \"단계 타임라인 제목 (24자 이내)\", \"steps\": [{\"label\": \"월\", \"text\": \"단계 설명 (14자 이내)\"}, {\"label\": \"1년\", \"text\": \"…\"}, {\"label\": \"10년\", \"text\": \"…\"}, {\"label\": \"기준\", \"text\": \"…\"}]},\n"
        "   {\"type\": \"line\", \"title\": \"꺾은선 그래프 제목 (26자 이내)\", \"unit\": \"단위 (8자 이내)\", \"labels\": [\"1년\", \"3년\", \"5년\", \"10년\"], \"values\": [10, 30, 50, 100], \"note\": \"출처·예시 한 줄 (36자 이내)\"},\n"
        "   {\"type\": \"summary\", \"title\": \"정리 제목 (20자 이내)\", \"items\": [\"오늘 확인할 것 1 (22자 이내)\", \"오늘 확인할 것 2\", \"오늘 확인할 것 3\"]}\n"
        " ]\n"
        "}\n"
        "%s"
        "- 실사 사진 배경 컷 = hook(1개) · big_number(1~2개) · photo(1~2개) → 각각 query 에 실사 사진 검색어"
        "(영어 2~5단어, 예: \"%s\", \"krw korea money calculator\", \"korean bank passbook\")를 반드시 넣는다.\n"
        "- 설명 도표 컷 = big_number·bar 1~2개·line 1개·checklist 1~2개·timeline 1개·summary 1개. "
        "스틱맨 자세 비교(stick_compare)는 넣지 않는다.\n"
        "- 같은 종류가 3번 연속 나오지 않게 하고, 실사 컷과 도표 컷이 번갈아 나오게 배치한다.\n"
        "- 자료에 없는 사실·수치를 지어내지 않는다. 수치는 [자료]에 있거나 공개 기준으로 확인된 것만 쓰고, "
        "예시 계산은 note·sub 에 \"예시 가정\"을 밝힌다.\n"
        "%s%s"
    ) % (ch, keyword, minutes, n, facts, order % n, ex_q, mid, tail)


# ---------------------------------------------------------------- 고정댓글 (저장용 5줄 체크표 + 질문)
PINNED_HEADER = "📌 저장용 5줄 체크표"
_PINNED_FALLBACK = ("영상에서 다룬 핵심 기준 다시 확인하기",
                    "내 상황에 맞는지 조건 확인하기",
                    "공식 자료의 해당 연도 기준 확인하기",
                    "오늘 확인한 금액·기준 메모해 두기",
                    "다음 편 예고 주제 기억해 두기")


def pinned_question(axis="health"):
    ax = normalize_axis(axis, default="health")
    if ax == "money":
        return "몇 번이 제일 헷갈리셨나요? 댓글로 알려 주시면 다음 편에서 이어서 다뤄 드릴게요."
    if ax == "home":
        return "몇 번이 제일 의외였나요? 댓글로 알려 주시면 다음 편에서 이어서 다뤄 드릴게요."
    return "몇 번부터 오늘 해 보실 건가요? 댓글로 알려 주시면 다음 편에서 이어서 다뤄 드릴게요."


def _clip(s, limit=40):
    t = re.sub(r"\s+", " ", str(s or "")).strip()
    t = t.replace("**", "").strip(" .·-–—:;")
    if len(t) > limit:
        t = t[:limit].rstrip()
    return t


def _pkey(s):
    return re.sub(r"[\s\W_]+", "", str(s or "")).lower()


def extract_numbered(text):
    """AI 고정댓글/메모에서 '1. … ~ 5. …' 번호 항목을 최대 5개 뽑는다."""
    t = str(text or "")
    if not t.strip():
        return []
    out = []
    for line in t.splitlines():
        m = re.match(r"^\s*(?:[-·•]\s*)?(?:[①②③④⑤]|[1-5]\s*[.)\]:]|[1-5]\s*-)\s*(.+)$", line.strip())
        if m:
            v = _clip(m.group(1))
            if v and _pkey(v) not in {_pkey(x) for x in out}:
                out.append(v)
    if len(out) < 3:
        # 한 줄로 이어 쓴 경우: "1. ... 2. ... 3. ..." (끝에 붙은 질문 문장은 떼어 낸다)
        flat = re.sub(r"\s+", " ", t)
        found = re.findall(r"(?:^|\s)([1-5])\s*[.)]\s*(.+?)(?=(?:\s[1-5]\s*[.)])|$)", flat)
        out = []
        for _n, body in found:
            mm = re.search(r"(?:^|\s)((?:몇|왜|어떤|어디|언제|누가|무엇|어느|어떻게|혹시)\s[^?]{1,60}\?)\s*$",
                           body)
            if mm and mm.start() > 0:
                body = body[:mm.start()].strip()
            v = _clip(body)
            if v and _pkey(v) not in {_pkey(x) for x in out}:
                out.append(v)
    return out[:5]


def extract_question(text):
    """AI 고정댓글에서 질문 1줄(물음표로 끝나는 문장)을 뽑는다. 없으면 ''."""
    t = str(text or "")
    for line in t.splitlines():
        s = re.sub(r"^\s*(?:[-·•📌]\s*)?(?:\d+\s*[.)]\s*)?", "", line).strip()
        if "?" in s and not re.match(r"^\s*[1-5]\s*[.)]", line.strip()):
            q = s.split("?", 1)[0].strip() + "?"
            if len(q) >= 6:
                return q[:80]
    # 한 줄로 뭉쳐진 경우: 번호 항목 뒤에 붙은 질문 문장
    mm = re.search(r"(?:^|\s)((?:몇|왜|어떤|어디|언제|누가|무엇|어느|어떻게|혹시)\s[^?]{1,60}\?)\s*$",
                   re.sub(r"\s+", " ", t))
    if mm and len(mm.group(1).strip()) >= 6:
        return mm.group(1).strip()[:80]
    return ""


def steps_from_slides(slides, limit=5):
    """설계도 슬라이드 → 저장용 체크표 5줄 재료 (단계·체크리스트 → 큰 숫자 → 금액 도표 순)."""
    groups = [[], [], [], []]
    for sl in (slides or []):
        if not isinstance(sl, dict):
            continue
        t = sl.get("type")
        if t in ("checklist", "summary"):
            for it in (sl.get("items") or []):
                groups[0].append(_clip(it, 38))
        elif t == "big_number":
            groups[1].append(_clip("%s — %s" % (sl.get("number") or "", sl.get("label") or ""), 38))
        elif t == "bar":
            unit = sl.get("unit") or ""
            for it in (sl.get("items") or [])[:3]:
                v = it.get("value")
                try:
                    v = ("%d" % int(round(float(v)))) if float(v) == round(float(v)) else ("%.1f" % float(v))
                except Exception:
                    v = str(v or "")
                groups[2].append(_clip("%s %s%s" % (it.get("name") or "", v, unit), 38))
        elif t == "timeline":
            for st in (sl.get("steps") or [])[:3]:
                groups[2].append(_clip("%s: %s" % (st.get("label") or "", st.get("text") or ""), 38))
        elif t == "line":
            groups[2].append(_clip(sl.get("title") or "", 38))
        elif t == "hook":
            groups[3].append(_clip(sl.get("title") or "", 38))
        elif t == "photo":
            groups[3].append(_clip(sl.get("title") or "", 38))
    out, seen = [], set()
    for g in groups:
        for x in g:
            k = _pkey(x)
            if not k or k in seen:
                continue
            seen.add(k)
            out.append(x)
            if len(out) >= limit:
                return out
    return out


def steps_from_scenes(scenes, limit=5):
    """장면 제목 → 체크표 재료 (슬라이드에서 못 채웠을 때)."""
    out, seen = [], set()
    for sc in (scenes or []):
        h = str((sc or {}).get("heading") or "").strip() if isinstance(sc, dict) else ""
        h = re.sub(r"^\s*\d+\s*[.)]\s*", "", h)
        h = _clip(h, 38)
        k = _pkey(h)
        if not k or k in seen:
            continue
        seen.add(k)
        out.append(h)
        if len(out) >= limit:
            break
    return out


def build_pinned(steps=None, axis="health", question="", note=""):
    """저장용 5줄 체크표 + 댓글 유도 질문 1줄 고정댓글을 만든다 (항상 5줄·질문 1줄)."""
    items, seen = [], set()
    for x in (steps or []):
        v = _clip(x, 40)
        k = _pkey(v)
        if not k or k in seen:
            continue
        seen.add(k)
        items.append(v)
        if len(items) >= 5:
            break
    for fb in _PINNED_FALLBACK:
        if len(items) >= 5:
            break
        if _pkey(fb) not in seen:
            seen.add(_pkey(fb))
            items.append(fb)
    q = _clip(question, 90) if question else ""
    if not q:
        q = pinned_question(axis)
    elif "?" not in q:
        q = q.rstrip(".") + "?"
    lines = [PINNED_HEADER]
    for i, it in enumerate(items[:5], 1):
        lines.append("%d. %s" % (i, it))
    lines.append("")
    lines.append(q)
    if note:
        lines.append(note)
    return "\n".join(lines)


def finalize_pinned(ai_text, steps=None, axis="health", title="", note=""):
    """AI 고정댓글 초안 → 헬마드 형식(5줄 체크표 + 질문 1줄)으로 정리.

    AI 가 1.~5. 번호 항목을 5개 주면 그 내용을 쓰고, 모자라면 설계도 슬라이드에서 뽑은 단계로 채운다.
    """
    ax = normalize_axis(axis, default="health")
    num = extract_numbered(ai_text)
    merged, seen = [], set()
    for x in list(num) + list(steps or []):
        k = _pkey(x)
        if not k or k in seen:
            continue
        seen.add(k)
        merged.append(x)
        if len(merged) >= 5:
            break
    q = extract_question(ai_text) or ""
    if not q:
        # AI 가 짧은 질문 문장을 줬는데 물음표가 없을 수도 있다
        q = ""
    use_note = note if note else (factcheck_short(ax) if ax == "money" else "")
    return build_pinned(merged, axis=ax, question=q, note=use_note)


def split_pinned(text):
    """고정댓글 → {items[5], question, hasNote}. 검증·시험용."""
    rows = [ln.strip() for ln in str(text or "").splitlines()]
    items = []
    for ln in rows:
        m = re.match(r"^([1-5])\s*[.)]\s*(.+)$", ln)
        if m:
            items.append(m.group(2).strip())
    qs = [ln for ln in rows if "?" in ln and not re.match(r"^[1-5]\s*[.)]", ln)]
    return {"items": items[:5], "question": qs[-1] if qs else "",
            "hasNote": str(text or "").count("※") > 0}


def validate_pinned(text):
    p = split_pinned(text)
    ok = len(p["items"]) == 5 and bool(p["question"]) and "체크표" in str(text or "")
    return {"ok": ok, "count": len(p["items"]), "question": p["question"],
            "hasQuestion": bool(p["question"])}


# ---------------------------------------------------------------- 공식 검증기
def count_steps(text):
    """대본에서 숫자 단계(1~5번 / 첫째~다섯째 / 1번째~5번째)로 쓴 개수를 센다."""
    t = str(text or "")
    idx = set()
    for m in re.finditer(r"(?:^|[\s\n\"'“(])([1-5])\s*[.)]\s", t):
        idx.add(int(m.group(1)))
    for m in re.finditer(r"(?<![0-9])([1-5])\s*번(?!거리|[씩째])", t):
        idx.add(int(m.group(1)))
    for m in re.finditer(r"(첫|두|세|네|다섯)\s*번째", t):
        idx.add(("첫", "두", "세", "네", "다섯").index(m.group(1)) + 1)
    for w, n in (("첫째", 1), ("둘째", 2), ("셋째", 3), ("넷째", 4), ("다섯째", 5)):
        if w in t:
            idx.add(n)
    return len(idx)


def validate(scenes, axis="health", hook=""):
    """헬마드 공식 검증기 → {ok, score, elements{...}, missing[], banned[], detail}."""
    ax = normalize_axis(axis, default="health")
    rows = list(scenes or [])
    texts = [str((s or {}).get("text") or "") if isinstance(s, dict) else str(s or "") for s in rows]
    if not texts:
        texts = [str(scenes or "")]
    full = " ".join(texts)
    first = ((str(hook or "") + " " + texts[0]).strip() if texts else str(hook or ""))
    authority = any(m in first for m in AUTHORITY_MARKERS)
    step_n = count_steps(full)
    steps_ok = 3 <= step_n <= 5
    amounts = _NUM_UNIT.findall(full)
    if ax == "money":
        units = sum(1 for k in ("월", "한 달", "1년", "연 ", "10년", "십 년") if k in full)
        real_ok = len(amounts) >= 2 and units >= 2
    elif ax == "health":
        real_ok = len(_HEALTH_NUM.findall(full)) >= 3
    else:
        real_ok = (len(amounts) >= 1 and sum(1 for k in ("월", "연", "10년", "일", "주", "개월") if k in full) >= 1) \
            or len(_DATE_NUM.findall(full)) >= 3
    assumption = any(k in full for k in ("예를 들어", "예를 들면", "가정하면", "가정해", "예시로",
                                         "이라고 하면", "이라면", "기준으로", "예시"))
    empathy = any(m in full for m in EMPATHY_MARKERS)
    principle = any(m in full for m in PRINCIPLE_MARKERS)
    banned = []
    for w in SENSATIONAL_BAN + MEDICAL_BAN:
        if w in full and w not in banned:
            banned.append(w)
    # 교과서·뉴스 낭독체 금지 가드 (성재님 2026-12-24 "교과서읽기식말고.")
    textbook = [w for w in TEXTBOOK_BAN if w in full]
    story_tone = any(m in full for m in STORY_MARKERS)
    el = {"authority": bool(authority), "steps": bool(steps_ok), "realMoney": bool(real_ok),
          "empathy": bool(empathy), "principle": bool(principle), "assumption": bool(assumption),
          "storyTone": bool(story_tone and not textbook), "bannedFree": not banned}
    weights = {"authority": 15, "steps": 20, "realMoney": 20, "empathy": 15,
               "principle": 10, "assumption": 10, "storyTone": 10}
    score = sum(w for k, w in weights.items() if el.get(k))
    if banned:
        score = max(0, score - 30)
    if textbook:
        score = max(0, score - 20)
    missing = [k for k in ("authority", "steps", "realMoney", "empathy", "principle", "storyTone")
               if not el.get(k)]
    ok = (not missing) and (not banned)
    return {"ok": ok, "score": score, "axis": ax, "elements": el, "missing": missing,
            "banned": banned, "textbookHits": textbook, "steps": step_n, "amounts": len(amounts),
            "chars": len(full), "maxScore": 100}


def report_text(rep):
    """검증 결과 한 줄 — 로그·검수보고용."""
    r = rep or {}
    el = r.get("elements") or {}
    mark = lambda k: ("✓" if el.get(k) else "✗") + {
        "authority": "권위후킹", "steps": "숫자단계", "realMoney": "금액·수치비교",
        "empathy": "공감한마디", "principle": "원리한줄", "storyTone": "구어체"}.get(k, k)
    tail = " · 예시가정 명시" if el.get("assumption") else " · 예시가정 표시 없음"
    if r.get("banned"):
        tail += " · 금지표현 " + ", ".join(r["banned"][:4])
    if r.get("textbookHits"):
        tail += " · 교과서체 " + ", ".join(r["textbookHits"][:3])
    return ("헬마드 공식 %d/%d점 (%s) · %s %s %s %s %s %s · 단계 %d개 · 금액 %d개%s"
            % (int(r.get("score") or 0), int(r.get("maxScore") or 100),
               "통과" if r.get("ok") else "보완 필요",
               mark("authority"), mark("steps"), mark("realMoney"), mark("empathy"),
               mark("principle"), mark("storyTone"), int(r.get("steps") or 0),
               int(r.get("amounts") or 0), tail))


def formula_line(axis="health"):
    """로그 한 줄 — 축 + 공식 요약."""
    ax = normalize_axis(axis, default="health")
    return "[%s %s] %s" % (axis_emoji(ax), axis_label(ax), FORMULA_LINE)


# ---------------------------------------------------------------- 메타 마무리
def finalize_meta(meta, plan, scenes=None, axis="health"):
    """health 모드 메타에 헬마드 고정댓글(5줄 체크표+질문)과 사실 검증 기준 안내를 채운다."""
    meta = dict(meta or {})
    ax = normalize_axis(axis, default="health")
    title = str(meta.get("titles", [plan.get("title") if isinstance(plan, dict) else ""])[0]
                if (meta.get("titles") or []) else (plan.get("title") if isinstance(plan, dict) else "")) or ""
    slides = ((plan or {}).get("board") or {}).get("slides") if isinstance(plan, dict) else []
    steps = steps_from_slides(slides)
    if len(steps) < 5:
        for x in steps_from_scenes(scenes or []):
            if _pkey(x) not in {_pkey(y) for y in steps}:
                steps.append(x)
            if len(steps) >= 5:
                break
    ai = str(meta.get("pinned_comment") or "")
    meta["pinned_comment"] = finalize_pinned(ai, steps=steps, axis=ax, title=title)
    meta["factCheckNote"] = factcheck_note(ax)
    meta["helmandAxis"] = ax
    return meta


# ---------------------------------------------------------------- 8~9분 미드롤 추가 챕터 (축별)
CHAPTER_TITLES = {"caution": "주의할 점 · 금기",
                  "daily_checklist": "하루 실천 체크리스트",
                  "faq": "자주 묻는 질문 Q&A"}
_CHAPTER_ITEMS = {
    "money": {
        "caution": ("자격·소득 기준은 매년 바뀝니다", "신청 기간을 놓치면 소급이 안 됩니다",
                    "공식 기관 확인 없이 단정하지 않기", "대리 신청·수수료 사기에 주의"),
        "daily_checklist": ("내 연금 예상액 공단에서 확인하기", "건강보험 피부양자 자격 점검",
                            "공과금 고지서 지난달과 비교", "통신비 약정·결합 할인 확인"),
        "faq": ("언제 신청해야 하나요?", "소득이 있으면 못 받나요?", "부부가 함께 받으면 얼마인가요?",
                "작년 기준과 올해 기준이 다른가요?"),
    },
    "home": {
        "caution": ("전원·가스 밸브 잠금 먼저", "사용 설명서의 금지 항목 확인",
                    "분해 전 전원 차단", "이상음·탄 냄새가 나면 즉시 중단"),
        "daily_checklist": ("필터·패킹 상태 1분 점검", "창문 환기 하루 2번",
                            "대기전력 멀티탭 끄기", "고지서 지난달과 비교"),
        "faq": ("얼마나 자주 청소하나요?", "전기요금이 왜 올랐나요?", "겨울에 더 신경 쓸 것은?",
                "기기마다 다른가요?"),
    },
    "health": {
        "caution": ("무릎·허리 통증이 오면 즉시 멈추기", "식사 직후 1시간은 피하기",
                    "어지러우면 바로 의자에 앉기", "무릎 수술 이력은 전문의 상담"),
        "daily_checklist": ("기상 후 30초 앉기", "의자 짚고 뒤꿈치 들기 10회",
                            "10분 걷기", "저녁 물 한 잔 200ml"),
        "faq": ("매일 해도 되나요?", "아프면 어떻게 하죠?", "한 번에 얼마나 하나요?",
                "약 먹는 날도 해도 되나요?"),
    },
}


def chapter_slide(kind, keyword="", axis="money", idx=0):
    """축별 얼짜 챕터 checklist 슬라이드 (health.chapter_slide 와 같은 모양)."""
    ax = normalize_axis(axis, default="money")
    k = str(kind or "")
    items = list((_CHAPTER_ITEMS.get(ax) or _CHAPTER_ITEMS["money"]).get(k) or
                 ("주의할 점을 확인하기", "공식 기준 다시 확인하기"))
    return {"type": "checklist", "title": CHAPTER_TITLES.get(k, k), "items": items,
            "chapter": k, "theme": "ivory" if int(idx or 0) % 2 == 0 else "dark"}


def chapter_narration(kind, keyword="", axis="money"):
    """축별 얼짜 챕터 AI 실패 시 안전 대체 내레이션 (구어체 · 교과서체 아님)."""
    ax = normalize_axis(axis, default="money")
    k = str(kind or "")
    topic = str(keyword or "이 주제").strip()
    if ax == "money":
        if k == "caution":
            return ("자, 여기서 잠깐만요. 주의할 점부터 짚어 볼까요. 가장 많이들 헷갈려 하시는 게 "
                    "자격 기준인데요, 이건 매년 바뀝니다. 그리고 신청 기간을 놓치면 소급이 안 되는 경우가 많아요. "
                    "그래서 꼭 국민연금공단이나 보건복지부 같은 공식 기관에서 그해 기준으로 확인하시고요. "
                    "대리 신청비를 요구하는 곳도 있으니 조심하셔야 합니다. 조금만 확인하면 새는 돈을 막을 수 있습니다.")
        if k == "daily_checklist":
            return ("이제 오늘 바로 해 볼 체크리스트입니다. 첫째, 국민연금공단에서 내 예상 연금액부터 확인해 보세요. "
                    "둘째, 건강보험 피부양자 자격이 그대로인지 점검합니다. 셋째, 공과금 고지서를 지난달과 나란히 놓고 비교해 보세요. "
                    "넷째, 통신비 약정이나 결합 할인이 제대로 붙어 있는지 확인합니다. "
                    "하나씩만 해도 한 달에 몇만 원이 어디로 새는지 금방 보입니다.")
        if k == "faq":
            return ("마지막으로 자주 묻는 질문에 답해 드릴게요. 언제 신청하느냐고 많이 물으시는데요, "
                    "공단은 수령 시기 전에 미리 확인하시라고 권합니다. 소득이 있으면 못 받느냐는 질문도 많은데, "
                    "기준이 있으니 공식 소득인정액을 따져 보셔야 합니다. 부부가 함께 받으면 감액되는 경우가 있고요. "
                    "작년 기준과 올해 기준이 다를 수 있으니 꼭 해당 연도 기준으로 확인하시기 바랍니다.")
        return ("%s에서 꼭 기억하실 점을 정리합니다. 기준은 사람마다 달라서 공식 자료의 해당 연도 기준을 확인하시고, "
                "애매하면 공단이나 복지부에 직접 문의해 보시는 게 가장 정확합니다." % topic)
    if ax == "home":
        if k == "caution":
            return ("자, 잠깐만요. 주의할 점부터 짚어 드릴게요. 뭐든 전원과 가스 밸브를 먼저 잠그는 게 기본입니다. "
                    "설명서에 적힌 금지 항목은 그냥 넘기지 마시고요. 분해 전에는 꼭 전원을 차단하셔야 합니다. "
                    "이상한 소리나 탄 냄새가 나면 바로 멈추고 전문가에게 맡기시는 게 안전합니다.")
        if k == "daily_checklist":
            return ("오늘 바로 해 볼 체크리스트입니다. 첫째, 필터나 패킹 상태를 1분만 들여다보세요. "
                    "둘째, 하루 두 번은 창문을 열어 환기합니다. 셋째, 안 쓰는 멀티탭은 꺼 두고요. "
                    "넷째, 고지서를 지난달과 비교해 보세요. 이 네 가지만 해도 낭비가 눈에 보입니다.")
        if k == "faq":
            return ("자주 묻는 질문에 답해 드릴게요. 얼마나 자주 청소하냐고 많이 물으시는데요, "
                    "집마다 다르지만 한 달에 한 번은 들여다보시는 게 좋습니다. 전기요금이 오르는 이유는 사용량과 요금제를 함께 봐야 하고요. "
                    "겨울에는 결로와 습기를 같이 잡아 주셔야 곰팡이를 막을 수 있습니다.")
        return ("%s에서 꼭 기억하실 점을 정리합니다. 기기마다 다르니 설명서와 해당 기준을 한 번 더 확인해 보세요." % topic)
    return health_chapter_fallback(k, keyword)


def health_chapter_fallback(kind, keyword=""):
    """건강 축은 health.chapter_narration 이 있으면 그대로 쓴다."""
    try:
        from . import health as _health
        return _health.chapter_narration(kind, keyword, "")
    except Exception:
        return ("%s에서 꼭 기억하실 점을 정리합니다. 몸의 반응은 사람마다 달라서 2~3일은 지켜보시고 "
                "증상이 이어지면 병원 상담을 받아 보시기 바랍니다." % (keyword or "이 주제"))
