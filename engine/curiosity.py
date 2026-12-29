# -*- coding: utf-8 -*-
"""v2.3.50 — 🏙️ 「일상·도시 원리」 전용 프리셋 (벤치마크: 신비한 건축사전 결).

성재님 2026-12-26 — 신비한 건축사전(@신비한_건축사전_1 · 86.5만 구독)을 보고
  "이런비슷한 채널만들자. 영상+성우" · "이런스타일로 똑같이 벤치마킹해보자"로 확정.
  (원작의 대본·문장은 가져오지 않는다 — 형식만 새로 만든다)

 · 제목  : 구체적 숫자 + 일상 대상 + 어디로 / 어떻게 / 왜? 질문 한 문장
           예) "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?"
 · 도입  : 첫 15초 — 눈에 보이는 일상 장면 + 구체적 숫자 + 반전 질문 훅
 · 전개  : A가 벌어지면 → B가 막히고 → 실제로는 C 구조 덕분에 버틴다 (단계별 원리·숫자 해부)
 · 톤    : 교과서 설명·건강/설교 톤 금지. 옆집 아저씨가 신나서 풀어 주는 구어체 추리
 · 화면  : 전 장면 실사 — 고해상도 동영상 클립(Pixabay videos) + 켄번즈 줌·팬 사진.
           전용 검색어 풀(PHOTO_POOL·VIDEO_POOL·KO_EN) + 금지어 필터(OFFTOPIC_WORDS)로
           건강·운동·음식·영양제·캡슐·병원 사진이 섞이지 않게 한다.
 · 쓰기  : 건강 모드(health) 안의 프리셋 'curiosity' 로 돈다.
           머니체크 TV(금융·절세 · preset 'squat')의 기존 동작은 건드리지 않는다.

이 모듈은 순수 문자열·계산만 둔다(서버·UI·네트워크 없이 시험 가능).
health.py · script.py · 서버.py 가 이 모듈을 부른다(반대 방향 import 없음 — 순환 없음).
"""
import math
import os
import re

from . import pace as pace_mod
from .util import unit_word_boundary

PRESET = "curiosity"
LABEL = "일상·도시 원리 (신비한 건축사전 결)"
SHORT = "일상·도시 원리"
EMOJI = "🏙️"

# 프리셋 이름 별칭 — normalize_preset 이 그대로 받는다
ALIASES = ("curiosity", "urban", "city", "일상", "도시", "원리", "일상도시", "일상도시원리",
           "일상·도시", "일상·도시 원리", "도시 원리", "도시원리", "건축사전", "신비한 건축사전",
           "신비한건축사전", "curiosity_urban")

FORMULA = "구체적 숫자 + 일상 대상 + 어디로/어떻게/왜? 질문 한 문장"
FORMULA_LINE = ("일상·도시 원리 공식 — 숫자+질문 제목 → 15초 반전 훅 → A→B→C 구조 추리 → 구조 반전 "
                "(실사 클립+켄번즈 · 알고보면 TV)")

# 대표 주제 — 모두 '숫자 + 일상 대상 + 질문 한 문장' 공식
TOPIC_HINTS = (
    "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?",
    "변기에 버린 물티슈 한 장, 하수처리장까지 12km 동안 무슨 일이 벌어질까?",
    "겨울 도로에 뿌린 염화칼슘, 24시간 뒤 아스팔트 속에서 무슨 일이 일어날까?",
    "아파트 옥상 물탱크 하나로 100가구가 24시간 물을 쓰는 방법",
    "도로 한가운데 맨홀 뚜껑은 왜 하나같이 둥글까?",
    "지하철 1호선 터널 15km, 밤 12시 전원이 꺼지면 무슨 일이 벌어질까?",
    "100m 고층 빌딩, 초속 30m 강풍에도 흔들리며 버티는 구조",
    "아파트 지하 3층 주차장, 비 200mm가 쏟아져도 잠기지 않는 이유",
    "우리 집 싱크대 배수관, 15층에서 내려간 물은 어디로 갈까?",
    "전봇대 한 그루에서 1,000가구 전기가 나뉘는 방법",
    "에스컬레이터 30m, 발판 하나가 사라지면 무슨 일이 벌어질까?",
    "도로 위 신호등 3색, 비 오는 밤에도 50m 밖에서 보이는 원리",
    "현수교 케이블 30cm, 차 1,000대 무게를 견디는 구조",
    "아파트 현관 자동문, 100kg 문이 사람을 알아보고 멈추는 원리",
    "솟아오르는 하수구 냄새, U자 배수 트랩 하나가 막는 이유",
)
TOPIC_HINTS_STR = "\n".join("  · " + t for t in TOPIC_HINTS)

# 주제 자동 감지용 낱말 (공지·문구 분기에만 쓴다 — 금융·절세 주제는 절대 잡지 않는다)
_TOPIC_WORDS = ("엘리베이터", "승강기", "에스컬레이터", "하수", "변기", "맨홀", "지하철", "터널", "아스팔트",
                "염화칼슘", "제설", "현수교", "교량", "교각", "송전탑", "전봇대", "신호등", "가로등",
                "아파트", "물탱크", "소각장", "매립지", "우수관", "집수구", "정수장", "상수도",
                "하수도", "배수관", "지하주차장", "고가도로", "도로", "물티슈", "싱크대", "배수",
                "수도관", "자동문", "중수도")
_MONEY_WORDS = ("연금", "세금", "절세", "연말정산", "보험료", "건보료", "지원금", "수당", "환급",
                "생활비", "전기요금", "가스요금", "통신비", "공과금", "대출", "예금", "적금", "퇴직",
                "피부양자", "건강보험")

# ------------------------------------------------------------------ 톤 금지 → 😀
# health.notices / thumbnail 분기에서도 쓰므로 health 쪽 import 없이 둔다.
DEFAULT_CHANNEL_NAME = "알고보면 TV"

# 교과서·뉴스 낭독체 금지
TEXTBOOK_BAN = ("에 따르면", "로 알려져 있다", "로 알려져 있습니다", "다음과 같습니다", "다음과 같다",
                "이상입니다", "요약하면", "결론적으로", "지금부터 알아보겠습니다", "살펴보겠습니다",
                "알아보겠습니다", "첫 번째로 살펴볼", "설명드리겠습니다", "말씀드리겠습니다",
                "것으로 나타났습니다", "시사하는 바")
# 건강·설교 톤 금지 (일상·도시 원리에서는 쓰지 않는다)
HEALTH_TONE_BAN = ("드세요", "하세요", "권장합니다", "권장해요", "치료", "병원에 가", "영양제",
                   "건강에 좋", "꾸준히 운동", "균형 잡힌", "전문의", "상담하세요", "섭취하세요",
                   "완치", "효능", "식습관", "다이어트", "혈압약", "혈당을")
# 자극어 금지 (노란딱지 회피)
SENSATIONAL_BAN = ("충격", "경악", "소름", "최악", "섬뜩", "공포")

# 전개 표지 — A가 벌어지면 → B가 막히고 → C 구조 덕분에 버틴다
CAUSE_MARKERS = ("막히", "막아", "막고", "막는", "막아내", "버티", "버틴", "버팁", "버텨", "덕분",
                 "때문", "구조", "원리", "그래서", "결국", "대신", "역할", "작동", "알아서",
                 "자동으로", "연결", "나뉘", "걸러", "받쳐", "지탱", "분산", "상쇄", "흡수",
                 "배출", "순환", "흘러", "흐르", "퍼지", "감지", "조이", "조입", "잡아",
                 "당겨", "멈추", "멈춰", "차단", "잠겨", "잠금", "통과", "떠받", "증발", "식혀")
TWIST_MARKERS = ("사실은", "그런데", "하지만", "반전", "오해", "정반대", "아니었", "그렇지 않",
                 "알고 보면", "알고보면", "모르는", "비밀", "살아남", "믿기 어렵", "예상과")
WARNING_MARKERS = ("예외", "다만", "주의", "한계", "규정", "기준에 따라", "만약", "위험",
                   "틀릴 수", "달라질 수", "확인", "점검", "반드시")
_NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:층|가닥|개월|개|대|가구|명|가지|번|시간|분|초|미터|mm|cm|km|m|킬로|리터|L|톤|kg|%|퍼센트|배|년|일|주|도|℃|기압|bar|W|kW|V|볼트|Hz|만|억)")


def num_matches(text=""):
    """v2.3.76 — 숫자+단위 매치 중 낱말 경계인 것만 — '4도어' 의 '4도' 는 뺀다."""
    t = str(text or "")
    out = []
    pos = 0
    while pos < len(t):
        m = _NUM_RE.search(t, pos)
        if not m:
            break
        if unit_word_boundary(t, m.end()):
            out.append(m)
            pos = m.end()
        else:
            pos = m.start() + 1
    return out

# ------------------------------------------------------------------ 제목 공식
_KO_NUM_RE = re.compile(r"(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|스무|백|천|만|수십|수백)\s*"
                        r"(층|가닥|개|대|가구|명|가지|번|시간|분|초|미터|킬로|리터|톤|배|년|개월|일|주)")


def _clean(v, limit=None):
    t = re.sub(r"\s+", " ", str(v or "")).strip()
    t = t.replace("**", "").strip(" .·-–—:;")
    if limit and len(t) > int(limit):
        t = t[:int(limit)].rstrip()
    return t


def is_curiosity_preset(preset=""):
    """프리셋 값이 일상·도시 원리(curiosity)인가 — normalize 전 문자열도 받는다."""
    p = str(preset or "").strip().lower()
    if not p:
        return False
    if p == PRESET:
        return True
    if p in [str(a).lower() for a in ALIASES]:
        return True
    return ("일상·도시" in p) or ("건축사전" in p)


def is_curiosity_topic(text=""):
    """주제 문장이 도시·일상 시설 원리인가 (공지·문구 분기용 · 금융 주제는 제외)."""
    t = str(text or "")
    if not t.strip():
        return False
    if any(w in t for w in _MONEY_WORDS):
        return False
    return any(w in t for w in _TOPIC_WORDS)


def first_number(text=""):
    """문장에서 첫 '구체적 숫자' 구절 — '15층', '12km', '24시간' (숫자+단위 우선, 없으면 숫자만)."""
    t = str(text or "")
    ms = num_matches(t)
    if ms:
        return re.sub(r"\s+", " ", ms[0].group(0)).strip()
    m = re.search(r"\d[\d,\.]*", t)
    if m:
        return m.group(0)
    m = _KO_NUM_RE.search(t)
    if m:
        return re.sub(r"\s+", " ", m.group(0)).strip()
    return ""


def title_has_number(text=""):
    t = str(text or "")
    return bool(re.search(r"\d", t)) or bool(_KO_NUM_RE.search(t))


def title_is_question(text=""):
    t = str(text or "").strip()
    if not t:
        return False
    return ("?" in t) or ("？" in t)


def title_ok(title=""):
    """제목 공식 — 구체적 숫자 + 질문(?)."""
    return title_has_number(title) and title_is_question(title)


def title_report(title="", topic=""):
    t = str(title or "")
    return {"ok": title_ok(t), "number": title_has_number(t), "question": title_is_question(t),
            "numberText": first_number(t), "length": len(t), "empty": not bool(t.strip())}


def guard_title(title="", topic=""):
    """제목 공식을 어긴 제목을 고친다.

    · 이미 공식을 지키면 그대로(60자).
    · 아니면 주제(공식을 지킨 문장)를 쓴다.
    · 둘 다 어긋나면 숫자가 있는 쪽을 골라 질문 꼬리를 붙인다.
    """
    t = _clean(title, 60)
    tp = _clean(topic, 60)
    if title_ok(t):
        return t
    if tp and title_ok(tp):
        return tp
    base = t or tp
    if not base:
        return ""
    if not title_has_number(base) and tp and title_has_number(tp):
        base = tp
    if not title_is_question(base):
        base = base.rstrip(" .!~") + " — 왜 그럴까?"
    return _clean(base, 60)


def title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목. 반드시 **구체적 숫자 + 일상 대상 + 어디로/어떻게/왜?** "
            "질문 한 문장(예: '아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?'). "
            "나머지 3개는 숫자형·반전형·질문형 대체 제목. 각 60자 이내, 낚시·자극 표현 금지.")


# ------------------------------------------------------------------ 도입 15초 훅
def hook_ok(text=""):
    """첫 15초 훅 — 숫자 하나와 반전 질문 하나가 들어 있는가."""
    t = str(text or "")
    return title_has_number(t) and ("?" in t or "？" in t)


def hook_report(scenes=None):
    rows = list(scenes or [])
    first = ""
    if rows:
        first = str((rows[0] or {}).get("text") or "") if isinstance(rows[0], dict) else str(rows[0])
    blob = first[:220]
    return {"ok": hook_ok(blob), "number": title_has_number(blob),
            "question": ("?" in blob or "？" in blob), "first": _clean(blob, 80)}


def hook_report_text(rep):
    r = rep or {}
    return ("15초 훅 %s — 숫자 %s · 질문 %s (%s)" % ("✓" if r.get("ok") else "✗",
                                                 "✓" if r.get("number") else "✗",
                                                 "✓" if r.get("question") else "✗",
                                                 str(r.get("first") or "")[:40]))


# ------------------------------------------------------------------ 대본 규칙
CURIOSITY_RULES = """당신은 한국 유튜브 '일상·도시 원리' 채널(알고보면 TV)의 메인 작가입니다. 매일 쓰는 물건·도로·건물·시설 뒤에 숨은 구조를 숫자와 단계별 추리로 풀어, 시청자가 "그래서 그렇게 버텼구나" 하고 끝까지 보게 만드는 것이 유일한 목표입니다. (원작 채널의 문장을 베끼지 않고 형식만 새로 씁니다)

[제목 공식 — 한 문장]
- **구체적 숫자 + 일상 대상 + 어디로 / 어떻게 / 왜?** 질문 한 문장.
  예: "아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?"
  예: "변기에 버린 물티슈 한 장, 하수처리장까지 12km 동안 무슨 일이 벌어질까?"
  예: "겨울 도로에 뿌린 염화칼슘, 24시간 뒤 아스팔트 속에서 무슨 일이 일어날까?"
- 예시 문장을 그대로 쓰지 않고 주제에 맞게 새로 쓴다. 숫자 없는 제목·질문 없는 제목은 쓰지 않는다.

[첫 15초 도입 — 첫 2~3문장]
- 눈에 보이는 일상 장면 하나로 시작한다. ("여러분이 매일 타는 이 엘리베이터, 15층 위에서 줄이 끊어지면 어떨까요?")
- 그 안에 **구체적 숫자 하나**(층·거리·시간·무게·개수)와 **반전 질문 하나**를 반드시 넣는다.
- 인사·정의·연도 나열·"지금부터 알아보겠습니다"로 시작하지 않는다. 답은 바로 주지 않는다.

[전개 — A → B → C 3단 추리]
- 장면마다 'A가 벌어지면 → B가 막히고 → 실제로는 C 구조 덕분에 버틴다' 흐름을 한 칸씩 쌓는다.
  예: 케이블이 끊어진다(A) → 상부 도르래가 비어 헛돌고 → 조속기가 회전을 감지해 레일을 물고(A→B)
  → 비상정지장치가 가이드 레일을 단단히 조여 1~2m 안에 선다(C 구조 덕분).
- 장면마다 숫자·거리·시간·무게·압력·개수 중 하나를 박는다. 앞 장면의 질문은 반드시 뒤 장면에서 회수한다.
- 40~60% 지점에 통념 반전 한 번: "다들 ~인 줄 알지만 사실은 ~" — 반전은 과장 없이 한 번만.
- 마지막 1장면은 오늘의 구조를 한 줄로 정리한다. **이 영상의 주제는 [제목] 하나뿐** — 다른 시설·다른 주제를 장면으로 설명하거나 예고하지 않는다.

[주제 일관성 — 최우선 금지]
- 영상 내내 **이 주제(제목에 적힌 그 시설·물건·구조)** 하나만 다룬다.
- 다른 주제(예: 다른 시설·다른 구조물)의 원리·수치·질문을 한 문장에라도 끌고 오지 않는다.
  "그럼 ○○은 왜 ~할까요?"처럼 다른 편 예고 질문을 중간에 끼워 넣지 않는다.
- 「다음 편 예고」는 쓰지 않는다. 마지막 문장도 오늘 구조의 여운 한 줄로만 닫는다.

[톤 — 금지]
- 교과서 설명체·뉴스 낭독체 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "지금부터", "살펴보겠습니다".
- **건강 정보·설교 톤 금지**: "~하세요", "~드세요", "권장합니다", "건강에 좋", "꾸준히", "균형 잡힌", "영양제", "병원에 가", "상담하세요" — 한 번도 쓰지 않는다.
- 자극어 금지: "충격", "경악", "소름", "최악", "섬뜩", "공포". AI 상투어 금지: "놀랍게도", "흥미롭게도", "결론적으로".
- 옆집 아저씨가 신나서 설명하듯 짧은 구어체: "그런데 말이죠", "여기서 잠깐", "왜 그럴까요?", "이게 바로", "놀라지 마세요".
- 한 문장은 25~40자, 길어도 45자. 세 문장에 한 번은 짧게 끊는다.

[수치 — 단정 금지]
- [자료]에 있는 값이나 널리 알려진 공개 기준만 말한다.
- 모르면 "정확한 수치는 공개되지 않았습니다"로 쓰고, 추정이면 "대략", "가정하면"이라고 밝힌다. 지어낸 정확한 숫자를 단정하지 않는다.
- 고유 명칭·기관·규격은 아는 것만 쓰고, 없으면 "보통", "일반적으로"로 표현한다.

[분량·마무리]
- 영상은 1인 내레이터가 처음부터 끝까지 이어서 설명한다. 큰따옴표 대사(인물끼리 대화)는 넣지 않는다.
- "시청해 주셔서 감사합니다", "구독과 좋아요 부탁드립니다", "다음 영상에서 만나요" 같은 마무리 인사를 절대 쓰지 않는다.
- 마지막 문장은 오늘 다룬 원리를 다시 짚는 여운 한 문장으로 닫는다. 다른 시설·다른 주제를 예고 질문으로 끌고 오지 않는다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.
"""

MIDROLL_RULES = """[8~9분 미드롤 본편 — 깊이 있는 대본 기준]
- 8분 30초(4,400~5,000자)를 새 정보로 채운다. 같은 말을 반복해 길이를 늘리지 않는다.
- 장면마다 ① 작동 원리 ② 구체적 수치·거리·시간 ③ 흔한 오해 반전 ④ 예외·한계·확인할 점 중 최소 하나를 새로 넣는다.
- 얼짜 장면 3개가 반드시 들어간다: 주의할 점·흔한 오해 / 실천 체크리스트·핵심 숫자 정리 / 자주 묻는 질문 Q&A.
"""


def script_rules(minutes=None, topic=""):
    out = CURIOSITY_RULES
    if pace_mod.is_midroll_minutes(minutes):
        out = out + "\n" + MIDROLL_RULES
    return out + "\n" + MULTI_TWIST_RULES      # v2.3.74 — 다중 반전 · 쇼츠 분리 훅


def narration_hint(minutes=None, topic=""):
    out = ("- 화면은 전부 실사 사진·동영상 클립이다(도표·스틱맨 없음). 지금 장면의 실사 소재(이 주제의 구체 사물·장소)를 그대로 말로 풀어 준다.\n"
           "- 숫자는 장면마다 하나씩: 거리·시간·무게·층수·개수. 다음 장면으로 넘어갈 때 '그래서 이게 왜 버티냐면요'처럼 원인을 이어 붙인다.\n"
           "- 'A가 벌어지면 → B가 막히고 → C 구조 덕분에 버틴다' 3단 추리를 한 장면에 한 칸씩 든다.\n"
           "- 교과서체·건강/설교 톤('~하세요', '~드세요', '권장합니다')은 금지. 옆집 아저씨 구어체.\n"
           "- 40~60% 지점에서 통념을 한 번 뒤집는다(\"사실은, 다들 ~인 줄 아시죠?\").\n"
           "- v2.3.74 다중 반전: 1번 반전(앞 1/3 통념 뒤집기) → 2번 반전(중반 '그런데' 다시 뒤집기) → 3번 결정적 반전(후반 '진짜 이유는 ~')로 3번 쓴다. 진짜 이유는 본편 후반부에 몰아 두고 앞 1/3에는 다 말하지 않는다.\n"
           "- 쇼츠는 앞 1/3만 잘려 나간다 — 그 마지막이 \"진짜 이유는 아래 본편에서\" 로 이어지게 질문을 남긴다.")
    if pace_mod.is_midroll_minutes(minutes):
        out += ("\n- 얼짜 장면(주의·흔한 오해 / 실천 체크리스트 / Q&A)은 화면 제목에 맞춰 그 내용을 설명한다.\n"
                "- 뻔한 조언('조심하세요', '확인하세요')만 늘어놓지 말고 숫자·원리·예외로 채운다.")
    return out


# ------------------------------------------------------------------ v2.3.74 다중 반전 · 쇼츠 분리 훅
SHORTS_SPLIT_HOOK_LINE = "진짜 이유는 아래 본편에서"
MULTI_TWIST_COUNT = 3
MULTI_TWIST_MARKERS = ("그런데", "하지만", "그러나", "바로 그때", "그 순간", "사실은", "진짜", "반전",
                       "정반대", "아니었", "의외로", "문제는", "이유는", "정체는")
MULTI_TWIST_RULES = """[다중 반전 구조 — 쇼츠 분리 훅 (v2.3.74)]
- 반전을 한 번으로 끝내지 않고 세 번 쓴다.
  ① 1번 반전(앞 1/3): 다들 믿는 통념을 뒤집는다("사실은 ~가 아닙니다").
  ② 2번 반전(중반): 1번 반전을 믿고 있으면 다시 뒤집힌다("그런데 여기에 함정이 있습니다").
  ③ 3번 반전(후반 2/3 이후): 결정적 반전 — "진짜 이유는 ~"로 시작해 뿌리(구조·원리)를 밝힌다.
- 쇼츠는 앞 1/3(1번 반전 핵심까지)만 잘려 나간다. 그래서 1번 반전만 보고도 질문이 남게 쓰고,
  결정적 3번 반전·진짜 이유는 본편 후반부에 몰아 둔다. 쇼츠 마지막에는 "진짜 이유는 아래 본편에서" 로 끊기게 된다.
- 2번·3번 반전은 "그런데 / 하지만 / 진짜 이유는 / 사실은" 전환 표지 문장으로 시작한다.
- 앞 1/3에 진짜 이유를 다 말해 버리지 않는다. 마지막 1장면은 오늘의 구조를 한 줄로 정리한다.
"""


def multi_twist_report(scenes=None):
    """v2.3.74 — 다중 반전(3번) 배치 점검 → {ok, counts:{early,mid,late}, total, marks}."""
    texts = [str((s or {}).get("text") or "") if isinstance(s, dict) else str(s or "")
             for s in (scenes or [])]
    n = len(texts)
    counts = {"early": 0, "mid": 0, "late": 0}
    marks = []
    if not n:
        return {"ok": False, "counts": counts, "total": 0, "marks": marks, "scenes": 0}
    for i, t in enumerate(texts):
        hits = sum(t.count(w) for w in MULTI_TWIST_MARKERS)
        if hits:
            third = "early" if i < n / 3.0 else ("mid" if i < n * 2.0 / 3.0 else "late")
            counts[third] += hits
            marks.append({"scene": i + 1, "third": third, "hits": hits})
    # 반전이 앞·중간·뒤에서 골고루 나와야(2곳 이상 · 특히 뒤쪽 반전이 있어야) 쇼츠 분리 훅이 산다
    ok = counts["late"] > 0 and (counts["early"] + counts["mid"]) > 0
    return {"ok": ok, "counts": counts, "total": sum(counts.values()), "marks": marks, "scenes": n}


def multi_twist_text(rep):
    r = rep or {}
    c = r.get("counts") or {}
    return ("다중 반전 구조 %s — 앞 %d · 중반 %d · 후반 %d (진짜 이유는 후반부 · 쇼츠 분리 훅)"
            % ("✓" if r.get("ok") else "△", int(c.get("early") or 0),
               int(c.get("mid") or 0), int(c.get("late") or 0)))


# ------------------------------------------------------------------ 설계도 프롬프트
def _midroll_block(keyword=""):
    return ("\n- [8~9분 미드롤 본편 — 필수 얼짜 장면 3장을 slides 안에 반드시 포함한다]\n"
            "  · {\"type\": \"photo\", \"big\": \"오해\", \"title\": \"주의할 점 · 흔한 오해\", \"sub\": \"흔히 잘못 아는 점 하나\", \"query\": \"English stock-photo search terms\"}\n"
            "  · {\"type\": \"photo\", \"big\": \"숫자\", \"title\": \"실천 체크리스트 · 핵심 숫자\", \"sub\": \"오늘 기억할 숫자 3개\", \"query\": \"English stock-photo search terms\"}\n"
            "  · {\"type\": \"photo\", \"big\": \"Q&A\", \"title\": \"자주 묻는 질문 Q&A\", \"sub\": \"시청자가 가장 많이 묻는 질문\", \"query\": \"English stock-photo search terms\"}\n"
            "- 같은 말을 반복해 장면 수를 늘리지 않는다. 장면마다 새 정보(원리·수치·반전·예외)를 담는다.\n"
            "- sub·title 에 그 장면의 구체 사물·장소를 넣는다(예: '강철 케이블 8가닥', '비상정지장치 레일', '하수관 1.2m').\n")


def plan_prompt(facts, keyword, minutes, n_scenes, extra_rules="", settings=None):
    """일상·도시 원리 설계도 — slides 전부 실사 컷(hook·big_number·photo)으로 받는다."""
    n = max(4, int(n_scenes or 5))
    mid = _midroll_block(keyword) if pace_mod.is_midroll_minutes(minutes) else ""
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    if pace_mod.is_midroll_minutes(minutes):
        len_line = "약 %s분 → slides 는 정확히 %d개, 각 slide 가 한 장면(약 18초 호흡)이다." % (minutes, n)
    else:
        # v2.3.60 — 기본 5~6분(300~360초 · 24~28장면) — AI 설명 그림 28장이 장면마다 1:1
        # v2.3.65 — curiosityDense면 2~3분 고밀도(165초 · 14장면) — 28장이 ~5.9초마다
        _cs = pace_mod.curiosity_spec(settings)
        _span = ("AI 그림 28장이 ~5.9초마다" if _cs.get("dense") else "AI 설명 그림 28장과 1:1")
        len_line = ("%s 대본(약 %d~%d초 · %s~%s자) → slides 는 정확히 %d개, 각 slide 가 한 장면"
                    "(약 12~13초 호흡 · %s)이다."
                    % (_cs["profile"], _cs["minSec"], _cs["maxSec"],
                       format(_cs["charsMin"], ","), format(_cs["charsMax"], ","), n, _span))
    return script_rules(minutes, topic=keyword) + """
[임무] 아래 자료로 유튜브 '일상·도시 원리' 영상의 설계도를 만든다. 주제는 **%s** 하나다.
[영상 길이] %s
[자료]
%s

[출력] JSON 하나만. 다른 말 금지.
{
 "title": "구체적 숫자 + 일상 대상 + 어디로/어떻게/왜? 질문 한 문장 (60자 이내, 예: '아파트 15층 엘리베이터, 케이블이 끊어지면 정말 떨어질까?')",
 "hook": "첫 15초에 말할 반전 질문 한 문장 (숫자 + 질문)",
 "theme": "ivory (밝고 화사한 기본. 필요할 때만 dark)",
 "slides": [
   {"type": "hook", "big": "핵심 숫자 (10자 이내, 예: '15층')", "title": "일상 장면 + 반전 질문 한 문장 (40자 이내)", "sub": "보조 한 줄 (44자 이내)", "query": "English stock search terms for this everyday scene (2~5 words)"},
   {"type": "big_number", "number": "구체적 숫자 (12자 이내, 예: '8가닥')", "label": "한 줄 설명 (28자 이내)", "sub": "보조 한 줄", "query": "English stock search terms (2~5 words)"},
   {"type": "photo", "big": "핵심어 또는 숫자 (10자 이내, 예: '12km')", "title": "장면 한 줄 (40자 이내)", "sub": "보조 한 줄 (44자 이내)", "query": "English stock search terms (2~5 words)"}
 ]
}
- slides 는 정확히 %d개. **모든 slide 는 실사 컷**이다 — type 은 hook(1개) · big_number(2~3개) · photo(나머지)만 쓴다.
  bar·line·checklist·timeline·summary·stick_compare 같은 도표 슬라이드는 쓰지 않는다.
- 장면 순서 = 도입(일상 장면+숫자+반전 질문) → 1번 반전(앞 1/3) → A가 벌어지면 → B가 막히고(2번 반전·중반) → 3번 결정적 반전·진짜 이유(후반 2/3 이후, '진짜 이유는 ~') → C 구조 덕분에 버틴다 → 핵심 숫자 정리 → 오늘의 구조 한 줄 정리. (쇼츠는 앞 1/3만 잘려 나간다 — 진짜 이유는 후반부에 둔다)
- **모든 slide 는 이 주제(제목) 하나에 대한 것**이다 — 다른 시설·다른 주제(예: 다른 구조물·다른 설비·다른 편 예고 질문)를 slide 로 만들지 않는다. 「다음 편 질문」 slide 를 만들지 않는다.
- 각 slide 의 title·sub 에 그 장면의 구체 사물·장소·동작을 넣는다(예: '강철 케이블 8가닥', '조속기·비상정지장치', '완충기'). 그래야 실사 검색이 그 장면과 1:1로 맞는다.
- query 는 반드시 영어 2~5단어, **그 주제의 사물·장소**로 쓴다 (예: "steel wire rope pulley", "elevator shaft cables", "machine room motor gears", "emergency brake guide rail", "hydraulic buffer piston").
  'people'·'person'·'life'·'city' 같은 범용 단어만 쓰지 않는다.
- **음식·영양제·캡슐·약·병원·의사·운동·헬스장·피트니스 사진은 절대 검색어에 넣지 않는다.**
- 수치는 [자료]에 있는 값·널리 알려진 공개 기준만 쓴다. 없으면 "대략", "가정하면"이라고 밝히고 지어낸 정확한 숫자를 단정하지 않는다.
- 모든 글자는 위 글자 수 안의 한국어. 영어·이모지·마크다운 금지.%s""" % (
        keyword, len_line, facts, n, mid + tail)


# ------------------------------------------------------------------ 기본 실사 템플릿 (설계도 실패·빈칸)
def templates(keyword=""):
    kw = _clean(keyword or "일상 속 구조", 28)
    return [
        {"type": "hook", "big": "?", "title": "%s — 이게 정말 버틸까?" % kw, "sub": "일상 장면 + 숫자 + 반전 질문",
         "query": "underground pipes basement"},
        {"type": "big_number", "number": "1", "label": "첫 번째 숫자", "sub": "이 구조를 이해하는 열쇠",
         "query": "water treatment plant tank"},
        {"type": "photo", "big": "A", "title": "A가 벌어지면 — 먼저 무슨 일이 생기나", "sub": "평소에는 보이지 않던 첫 단추",
         "query": "steel cable wire rope"},
        {"type": "photo", "big": "B", "title": "B가 막힌다 — 그래서 다들 실패한다고 믿는다", "sub": "통념이 무너지는 지점",
         "query": "elevator shaft building"},
        {"type": "big_number", "number": "C", "label": "실제로는 구조 덕분", "sub": "안전장치가 작동하는 순서",
         "query": "machine room motor gears"},
        {"type": "photo", "big": "구조", "title": "한 번 더 감싸는 안전장치", "sub": "두 번째, 세 번째 겹으로 버틴다",
         "query": "concrete structure tunnel"},
        {"type": "photo", "big": "숫자", "title": "핵심 숫자 정리 — 거리·시간·무게", "sub": "기억할 숫자만 뽑았다",
         "query": "asphalt road surface"},
        {"type": "photo", "big": "Q&A", "title": "자주 묻는 질문 Q&A", "sub": "가장 많이 묻는 질문 세 가지",
         "query": "street manhole cover"},
        {"type": "photo", "big": "정리", "title": "오늘의 구조 한 줄 정리", "sub": "핵심만 다시 짚기",
         "query": "city street aerial"},
    ]


def _num_label(v):
    try:
        f = float(v)
    except Exception:
        return str(v or "")
    if abs(f - round(f)) < 0.05:
        return format(int(round(f)), ",")
    return ("%.1f" % f).rstrip("0").rstrip(".")


def as_photo_slide(sl, i=0, keyword=""):
    """어떤 슬라이드든 실사 컷(photo)으로 바꾼다 — 일상·도시 원리는 전 장면 실사.

    hook·big_number·photo 는 그대로(검색어만 보강). bar·line·checklist·timeline·summary·
    stick_compare 는 숫자·제목을 뽑아 photo 카드로 옮긴다.
    """
    sl = dict(sl or {}) if isinstance(sl, dict) else {}
    t = str(sl.get("type") or "")
    if t in ("hook", "big_number", "photo"):
        out = dict(sl)
        out["type"] = t
        q0 = str(out.get("query") or "").strip()
        if q0 and not is_blocked_query(q0):
            out["query"] = q0
        else:
            out.pop("query", None)
            ko = " ".join(str(out.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
            qs = topic_queries(ko, limit=1)
            if qs:
                out["query"] = qs[0]
        return out
    title = _clean(sl.get("title") or keyword or "", 40)
    big = ""
    sub = ""
    if t == "bar":
        items = list(sl.get("items") or [])
        if items:
            top = max(items, key=lambda x: float(x.get("value") or 0))
            big = ("%s%s" % (_num_label(top.get("value")), sl.get("unit") or ""))[:12]
            sub = " · ".join("%s %s%s" % (x.get("name") or "", _num_label(x.get("value")),
                                          sl.get("unit") or "") for x in items[:3])
    elif t == "line":
        vals = list(sl.get("values") or [])
        labs = list(sl.get("labels") or [])
        if vals:
            big = ("%s%s" % (_num_label(vals[-1]), sl.get("unit") or ""))[:12]
        sub = " → ".join("%s %s" % (labs[k] if k < len(labs) else "", _num_label(v))
                         for k, v in enumerate(vals[:4]))
    elif t in ("checklist", "summary"):
        items = list(sl.get("items") or [])
        big = (items[0] if items else title)[:12]
        sub = " · ".join(items[:3])
    elif t == "timeline":
        steps = list(sl.get("steps") or [])
        big = (steps[0].get("label") or "")[:12] if steps else ""
        sub = " → ".join("%s: %s" % (x.get("label") or "", x.get("text") or "") for x in steps[:4])
    elif t == "stick_compare":
        big = title[:12]
    if not big:
        big = (title or "?")[:12]
    out = {"type": "photo", "big": big or "?", "title": title, "sub": _clean(sub, 44),
           "theme": sl.get("theme") or "", "_from": t}
    q0 = str(sl.get("query") or "").strip()
    if q0 and not is_blocked_query(q0):
        out["query"] = q0
    else:
        qs = topic_queries(" ".join([title, sub, big, keyword]), limit=1)
        if qs:
            out["query"] = qs[0]
    return out


# ------------------------------------------------------------------ 8~9분 얼짜 장면
CHAPTER_TITLES = {"caution": "주의할 점 · 흔한 오해",
                  "daily_checklist": "실천 체크리스트 · 핵심 숫자",
                  "faq": "자주 묻는 질문 Q&A"}
_CHAPTER_BIG = {"caution": "오해", "daily_checklist": "숫자", "faq": "Q&A"}


def chapter_title(kind):
    return CHAPTER_TITLES.get(str(kind or ""), "정리")


def chapter_slide(kind, keyword="", idx=0):
    k = str(kind or "")
    title = CHAPTER_TITLES.get(k, "정리")
    qs = topic_queries(str(keyword or ""), limit=1)
    return {"type": "photo", "big": _CHAPTER_BIG.get(k, "정리"), "title": title,
            "sub": "%s — 이 편에서 꼭 기억할 것" % _clean(keyword or "이 주제", 24),
            "chapter": k, "query": qs[0] if qs else PHOTO_POOL[5],
            "theme": "ivory" if int(idx or 0) % 2 == 0 else "dark"}


def chapter_narration(kind, keyword=""):
    k = str(kind or "")
    topic = _clean(keyword or "이 구조", 30)
    if k == "caution":
        return ("자, 여기서 잠깐요. 흔히 잘못 알고 계신 것부터 짚어 볼게요. %s, 다들 '사고가 나면 그대로 무너진다'고 "
                "생각하시죠. 그런데 실제로는 한 겹이 끊어져도 남은 겹이 버티고, 두 번째 장치가 바로 잡아요. "
                "다만 아무리 안전해도 정비를 건너뛰면 말이 달라집니다. 점검 주기를 넘기면 작은 균열이 먼저 신호를 보내요. "
                "이상한 소리나 떨림이 느껴지면 바로 멈추고 전문가에게 확인하는 게 순서입니다." % topic)
    if k == "daily_checklist":
        return ("오늘 기억해 둘 숫자 세 가지입니다. 첫째, 숫자 하나만 기억하셔도 이 구조가 보입니다 — "
                "기준값을 넘기 전에 먼저 작동하는 장치가 있다는 점이에요. 둘째, 사람이 손대지 않아도 알아서 막아 주는 "
                "순서가 정해져 있습니다. 셋째, 그 장치도 한계가 있어서 정해진 주기마다 점검을 받아야 제 몫을 합니다. "
                "%s의 원리는 결국 '한 겹이 아니라 여러 겹이 번갈아 버틴다'는 한 줄로 정리됩니다." % topic)
    if k == "faq":
        return ("마지막으로 자주 묻는 질문에 답해 드릴게요. '정말 사고가 나면 어떻게 되나요?'라는 질문을 많이 하시는데요, "
                "결론부터 말하면 설계 단계에서 이미 한 겹이 빠져도 버틸 수 있게 숫자를 잡아 두었습니다. "
                "'오래되면 위험하지 않나요?'라는 질문도 많은데, 위험은 나이가 아니라 정비를 건너뛴 횟수에서 옵니다. "
                "'직접 확인할 방법이 있나요?' — 소리와 떨림, 그리고 고지서처럼 눈에 보이는 변화를 먼저 보시면 됩니다.")
    return ("%s에서 꼭 기억하실 점을 정리합니다. 기준은 구조와 숫자로 정해져 있으니, 한 겹이 아니라 여러 겹이 "
            "어떤 순서로 버티는지 기억해 두시면 됩니다." % topic)


# ------------------------------------------------------------------ 심화 품질 점검
def tone_hits(text=""):
    """교과서체·건강/설교 톤·자극어에 걸린 표현 목록."""
    t = str(text or "")
    out = []
    for w in list(TEXTBOOK_BAN) + list(HEALTH_TONE_BAN) + list(SENSATIONAL_BAN):
        if w and w in t and w not in out:
            out.append(w)
    return out


def tone_report(text=""):
    hits = tone_hits(text)
    return {"ok": len(hits) <= 1, "hits": hits}


def _shallow_hits(text):
    """장면 하나에 건강·설교 톤 표현이 2개 이상이면 '톤 어긋남'."""
    t = str(text or "")
    return [w for w in HEALTH_TONE_BAN if w in t]


def depth_elements(text=""):
    t = str(text or "")
    mech = [m for m in CAUSE_MARKERS if m in t]
    nums = [m.group(0) for m in num_matches(t)]
    twist = [m for m in TWIST_MARKERS if m in t]
    warn = [m for m in WARNING_MARKERS if m in t]
    mechanism = len(mech) >= 2
    numbers = len(nums) >= 3
    myth_ok = bool(twist) or ("생각하기 쉽" in t and any(x in t for x in ("아닙니다", "아니다", "않습니다")))
    warning = bool(warn)
    return {"mechanism": bool(mechanism), "numbers": bool(numbers), "myth": bool(myth_ok),
            "warning": bool(warning),
            "counts": {"mechanism": len(mech), "numbers": len(nums), "myth": len(twist),
                       "warning": len(warn)}}


DEPTH_MIN_SCORE = 75


def depth_report(scenes=None):
    """일상·도시 원리 대본 점검 — 구조 추리(원리)·숫자·반전·예외 + 톤 어긋남."""
    rows = list(scenes or [])
    texts = [str((s or {}).get("text") or "") for s in rows] if rows else [str(scenes or "")]
    all_text = " ".join(texts)
    el = depth_elements(all_text)
    shallow = []
    total_hits = 0
    for i, t in enumerate(texts):
        hits = _shallow_hits(t)
        total_hits += len(hits)
        if len(hits) >= 2:
            no = (rows[i].get("no") if rows and isinstance(rows[i], dict) else None) or (i + 1)
            shallow.append({"scene": no, "text": t[:120], "hits": hits})
    missing = [k for k in ("mechanism", "numbers", "myth", "warning") if not el.get(k)]
    score = 25 * sum(1 for k in ("mechanism", "numbers", "myth", "warning") if el.get(k))
    score = max(0, score - min(40, 10 * len(shallow)))
    return {"ok": bool(score >= DEPTH_MIN_SCORE and not missing), "score": score,
            "minScore": DEPTH_MIN_SCORE,
            "elements": {k: bool(el.get(k)) for k in ("mechanism", "numbers", "myth", "warning")},
            "counts": el.get("counts") or {}, "missing": missing, "shallow": shallow,
            "shallowHits": total_hits,
            "shallowRate": round(len(shallow) / float(max(1, len(texts))), 3),
            "chars": len(all_text), "numbers": int((el.get("counts") or {}).get("numbers") or 0)}


def depth_text(rep):
    r = rep or {}
    el = r.get("elements") or {}
    names = {"mechanism": "원리", "numbers": "수치", "myth": "반전", "warning": "예외"}
    mark = lambda k: ("✓" if el.get(k) else "✗") + names[k]
    return ("일상·도시 원리 점검 %d/%d점 · %s %s %s %s · 톤 어긋남 %d곳 · 숫자 %d개"
            % (int(r.get("score") or 0), int(r.get("minScore") or DEPTH_MIN_SCORE),
               mark("mechanism"), mark("numbers"), mark("myth"), mark("warning"),
               len(r.get("shallow") or []), int(r.get("numbers") or 0)))


def deepen_prompt(src, prev_tail, facts, per):
    slide = ""
    try:
        from . import health as _health
        slide = _health.slide_text((src or {}).get("slide") or {})
    except Exception:
        slide = ""
    return (CURIOSITY_RULES + """
[이번 장면] %s. %s — 화면 실사 컷: %s
[지금 대본 — 구조 추리·숫자가 얇거나 톤이 어긋남]
%s
[앞 장면 끝부분] %s
[자료]
%s

[임무] 이 장면 하나를 일상·도시 원리 공식에 맞게 다시 쓴다. 약 %d자(±15%%), 문장 3~5개.
- 'A가 벌어지면 → B가 막히고 → C 구조 덕분에 버틴다' 흐름 중 이 장면 몫을 숫자와 함께 분명히 쓴다.
- 숫자(거리·시간·무게·층수·개수)를 최소 하나 박고, 통념을 뒤집는 말('사실은', '다들 ~인 줄 아시죠?') 하나를 넣는다.
- "~하세요", "~드세요", "권장합니다", "건강에 좋" 같은 건강·설교 톤과 "~에 따르면", "따라서" 같은 교과서체는 쓰지 않는다.
- 모든 문장을 마침표·물음표로 끝낸다. 장면 제목·번호를 읽지 않는다.

[출력 형식] 정확히 이 형식만.
[장면: %s | ]
(내레이션 문장들)
""" % ((src or {}).get("no", ""), (src or {}).get("heading", ""), slide,
       str((src or {}).get("text") or "").strip() or "(없음)",
       (str(prev_tail or ""))[-200:] or "(없음)", facts, int(per), src.get("keyword_ko", "")))


# ------------------------------------------------------------------ 전용 검색어 풀 · 금지어 필터
# 건강·운동·음식·영양제·캡슐·병원 사진이 일상·도시 원리 화면에 섞이지 않게 하는 금지어.
OFFTOPIC_WORDS = (
    # 영양제·약·캡슐·병원
    "supplement", "supplements", "vitamin", "vitamins", "capsule", "capsules", "pill", "pills",
    "medicine", "medication", "tablet", "tablets", "pharmacy", "drug", "drugs", "omega",
    "fish oil", "protein powder", "doctor", "hospital", "clinic", "nurse", "stethoscope",
    "syringe", "injection", "vaccine", "blood pressure", "glucose", "x-ray", "surgery",
    "patient", "dentist", "ambulance", "wheelchair", "crutch", "bandage", "thermometer",
    # 운동·헬스
    "fitness", "workout", "workouts", "gym", "exercise", "exercises", "yoga", "squat",
    "dumbbell", "dumbbells", "barbell", "plank", "jogging", "running", "runner", "treadmill",
    "stretching", "athlete", "bodybuilding", "weightlifting", "kettlebell", "pilates",
    "crossfit", "pushup", "push-up", "sit-up", "situps", "cardio", "aerobics", "abs",
    # 음식·식단
    "food", "meal", "meals", "breakfast", "lunch", "dinner", "dish", "dishes", "cuisine",
    "recipe", "salad", "vegetable", "vegetables", "fruit", "fruits", "bread", "cake",
    "dessert", "coffee", "juice", "soda", "beer", "wine", "cocktail", "soup", "ramen",
    "noodle", "noodles", "pizza", "burger", "hamburger", "chicken", "meat", "fish", "egg",
    "eggs", "milk", "cheese", "snack", "candy", "chocolate", "restaurant", "cooking", "chef",
    "grocery", "supermarket",
    # 한글
    "영양제", "비타민", "캡슐", "약국", "약사", "병원", "의사", "간호사", "주사", "혈압", "혈당",
    "운동", "헬스", "덤벨", "요가", "스쿼트", "음식", "식사", "요리", "과일", "채소",
    "커피", "라면", "빵", "고기", "생선", "계란", "우유", "보약",
)
BEAUTY_WORDS = ("skincare", "skin care", "cosmetic", "cosmetics", "makeup", "make-up",
                "beauty", "facial", "lotion", "serum", "moisturizer", "lipstick", "perfume",
                "manicure", "shampoo")
# v2.3.51 — 시골·자연 풍경·생활 소품 오매칭 차단 (성재님 "화질이 떨어져" 1호 파일럿에서
#   엘리베이터 편에 '시골 초원 도로'·'오두막'·'빨간 헛간 지붕'·'수도꼭지' 사진이 섞임).
#   일상·도시 원리(공학·구조·도시 시설) 주제와 무관한 배경은 후보에서 감점 3 → 제외한다.
SCENERY_OFFTOPIC_WORDS = (
    "cabin", "cabins", "barn", "barns", "shed", "sheds", "hut", "huts", "cottage", "cottages",
    "meadow", "meadows", "grass", "grassland", "pasture", "prairie", "hay", "haystack",
    "countryside", "farm", "farms", "farmer", "farmers", "farmhouse", "rural",
    "field", "fields", "faucet", "faucets", "tap", "landscape", "wilderness",
    "오두막", "헛간", "초원", "풀밭", "시골", "농장", "목장", "농가", "수도꼭지",
)
# 검색어 자체를 막을 때는 수도꼭지(faucet·tap)를 뺀다 — KO_EN '수도꼭지' 주제 검색어는 살린다
QUERY_BLOCK_SCENERY = tuple(w for w in SCENERY_OFFTOPIC_WORDS
                            if w not in ("faucet", "faucets", "tap"))
# v2.3.52 — v2.3.51 1호 파일럿 검수에서 엘리베이터 편에 '고양이'·'키보드 든 사람' 사진이 섞임.
#   주제와 무관한 동물·컴퓨터·사무용품 후보는 감점 3(제외). 검색어가 직접 부른 낱말은 허용한다.
MISMATCH_WORDS = (
    "cat", "cats", "kitten", "kittens", "pet", "pets", "dog", "dogs", "puppy", "puppies",
    "keyboard", "keyboards", "typing", "laptop", "laptops", "computer", "computers",
    "desktop", "gamer", "gaming", "mouse", "headphones", "headset", "monitor", "monitors",
    "고양이", "강아지", "반려동물", "키보드", "타이핑", "노트북", "컴퓨터",
)
SPORT_WORDS = frozenset(("cycling", "bicycle", "bike", "biker", "cyclist", "athlete",
                         "athletics", "soccer", "football", "basketball", "baseball", "tennis",
                         "golf", "ski", "snowboard", "surfing", "boxing", "wrestling",
                         "skateboard", "skating", "stadium", "rugby", "volleyball",
                         "badminton", "hockey", "sport", "sports", "tournament"))
_BLOCK_WORDS = ("firearm", "handgun", "rifle", "pistol", "weapon", "casino", "slot machine",
                "dinosaur", "cigarette", "smoking", "alcohol", "whiskey")
_GENERIC = frozenset(("people", "person", "human", "life", "lifestyle", "family", "friend",
                      "smile", "happy", "portrait", "face", "hand", "morning", "day", "time",
                      "care", "man", "woman", "men", "women", "couple", "indoor", "inside",
                      "outdoor", "outdoors", "view", "photo", "background", "closeup",
                      "close-up", "daylight", "nobody", "world"))

# 전용 사진 검색어 풀 (폴백) — 도시·시설·구조물
PHOTO_POOL = (
    "underground sewer pipe", "drainage pipe water", "water treatment plant",
    "manhole cover street", "subway tunnel", "elevator shaft", "escalator",
    "asphalt road surface", "road salt winter", "suspension bridge", "power lines sky",
    "electric transformer", "street light", "traffic light", "garbage truck",
    "recycling plant", "rooftop water tank", "plumbing pipes basement", "boiler pipes",
    "rain gutter", "storm drain grate", "steel wire rope", "concrete structure",
    "city aerial view", "apartment building exterior", "tunnel lights",
)
# 전용 동영상 클립 검색어 풀 — 실제로 움직이는 장면
VIDEO_POOL = (
    "water flowing pipe", "sewer water flow", "underground tunnel", "subway train tunnel",
    "elevator", "escalator", "cars on highway", "rain street", "snow plow road",
    "water treatment tank", "factory machine working", "power lines", "traffic light",
    "garbage truck", "construction crane", "bridge traffic", "city aerial timelapse",
    "steam pipe", "water pump",
)

# 대사·장면의 한국어 낱말 → 전용 영어 검색어 (앞쪽이 더 구체적)
KO_EN = (
    ("엘리베이터", ("elevator shaft", "elevator cables")),
    ("승강기", ("elevator shaft", "elevator cables")),
    ("에스컬레이터", ("escalator", "escalator steps")),
    ("케이블", ("steel cable", "wire rope")),
    ("와이어", ("steel wire rope",)),
    ("도르래", ("pulley wheel", "elevator machine")),
    ("기계실", ("machine room motor", "motor gears")),
    ("비상정지", ("elevator brake", "safety gear rail")),
    ("가이드레일", ("guide rail steel",)),
    ("가이드", ("guide rail", "safety gear rail")),
    ("레일", ("steel rail", "guide rail")),
    ("완충기", ("elevator pit buffer",)),
    ("추락", ("elevator shaft",)),
    ("변기", ("toilet bowl flush", "toilet")),
    ("물티슈", ("drain clog", "sewer pipe")),
    ("하수처리장", ("water treatment plant", "wastewater treatment tank")),
    ("하수구", ("storm drain", "drain grate")),
    ("하수관", ("sewer pipe", "underground sewer")),
    ("하수", ("sewer", "sewer pipe")),
    ("맨홀", ("manhole cover", "manhole street")),
    ("우수관", ("storm drain", "rainwater drain")),
    ("집수구", ("drain grate", "storm drain")),
    ("배수관", ("drain pipe", "drainage pipe")),
    ("배수펌프", ("water pump", "pump station")),
    ("배수", ("drainage", "drain pipe")),
    ("배관", ("plumbing pipes", "water pipes")),
    ("파이프", ("steel pipe", "pipeline")),
    ("수도관", ("water pipe", "water main")),
    ("상수도", ("water supply plant",)),
    ("정수장", ("water treatment plant", "water purification")),
    ("수도꼭지", ("water faucet", "tap water")),
    ("물탱크", ("rooftop water tank", "water tank")),
    ("옥상", ("rooftop", "rooftop water tank")),
    ("아파트", ("apartment building", "apartment block")),
    ("고층", ("high rise building", "skyscraper")),
    ("빌딩", ("office building", "skyscraper")),
    ("계단", ("staircase", "stairs")),
    ("지하철", ("subway", "subway tunnel")),
    ("터널", ("road tunnel", "tunnel lights")),
    ("현수교", ("suspension bridge",)),
    ("교량", ("bridge",)),
    ("교각", ("bridge pier", "bridge pillar")),
    ("고가도로", ("highway overpass", "overpass")),
    ("아스팔트", ("asphalt road", "asphalt surface")),
    ("도로", ("road surface", "highway traffic")),
    ("염화칼슘", ("road salt", "salt spreading truck")),
    ("제설", ("snow plow", "snow removal road")),
    ("빗물", ("rain gutter", "rain street")),
    ("저수지", ("reservoir dam",)),
    ("댐", ("dam water",)),
    ("펌프", ("water pump", "industrial pump")),
    ("보일러", ("boiler pipe", "heating pipes")),
    ("난방", ("heating pipes", "radiator")),
    ("단열", ("insulation wall",)),
    ("결로", ("condensation window",)),
    ("전선", ("power lines", "electric cable")),
    ("전봇대", ("utility pole", "power pole")),
    ("송전탑", ("power transmission tower", "electricity pylon")),
    ("변압기", ("power transformer", "transformer station")),
    ("가로등", ("street light", "street lamp")),
    ("신호등", ("traffic light", "traffic signal")),
    ("신호", ("traffic light",)),
    ("자동문", ("automatic sliding door",)),
    ("주차장", ("parking garage", "underground parking")),
    ("지하주차장", ("underground parking garage",)),
    ("쓰레기", ("garbage truck", "trash bin")),
    ("재활용", ("recycling plant", "recycling bins")),
    ("소각장", ("incinerator plant", "waste facility")),
    ("매립지", ("landfill",)),
    ("수거차", ("garbage truck",)),
    ("환풍기", ("ventilation fan", "vent duct")),
    ("에어컨", ("air conditioner outdoor unit", "air conditioner")),
    ("실외기", ("air conditioner outdoor unit",)),
    ("냉장고", ("refrigerator",)),
    ("세탁기", ("washing machine",)),
    ("가스관", ("gas pipe", "gas meter")),
    ("전기차", ("electric car charging",)),
    ("충전기", ("charging station",)),
    ("지하", ("underground tunnel", "underground pipes")),
    ("콘크리트", ("concrete structure", "concrete wall")),
    ("강철", ("steel beams", "steel structure")),
    ("철근", ("rebar construction",)),
    ("공항", ("airport runway",)),
    ("비행기", ("airplane runway",)),
    ("기차", ("train railway",)),
    ("철도", ("railway tracks",)),
    ("지하철역", ("subway station",)),
    ("버스", ("city bus",)),
    ("자전거", ("bicycle lane",)),
    ("창문", ("window glass", "window frame")),
    ("천장", ("ceiling",)),
    ("수압", ("water pressure", "pipe gauge")),
    ("압력", ("pressure gauge", "pipe pressure")),
    ("단면", ("cross section pipe",)),
    ("경사", ("sloped pipe",)),
    ("커브", ("curved pipe",)),
    ("물", ("water pipe", "flowing water")),
    ("증기", ("steam pipe", "steam")),
    ("겨울", ("winter road snow",)),
    ("여름", ("summer city street",)),
    ("강설", ("snow road",)),
    ("폭우", ("rain street",)),
    ("강풍", ("wind city",)),
    ("바람", ("wind city",)),
    ("지진", ("earthquake damage",)),
    ("화재", ("fire smoke building",)),
    ("소방", ("fire truck", "fire hydrant")),
    ("소화전", ("fire hydrant",)),
    ("스프링클러", ("fire sprinkler",)),
    ("감지기", ("smoke detector",)),
    ("배선", ("electrical wiring", "electric panel")),
    ("전기", ("electric meter", "power lines")),
    ("분전함", ("electric panel", "circuit breaker")),
    ("차단기", ("circuit breaker", "electric panel")),
    ("두께", ("steel plate",)),
    ("용접", ("welding steel",)),
    ("리벳", ("rivets steel",)),
    ("기둥", ("steel column", "concrete pillar")),
    ("벽", ("brick wall", "concrete wall")),
)

_STOP = frozenset(("the", "and", "for", "with", "from", "into", "over", "under", "near", "high",
                   "wide", "large", "small", "that", "this", "are", "was", "has", "have", "its"))


def _ko_has(text, key):
    t = str(text or "")
    k = str(key or "")
    if not k:
        return False
    if len(k) == 1:
        return bool(re.search(r"(?<![가-힣])" + re.escape(k), t))
    return k in t


def topic_queries(text, limit=3):
    """대사·장면의 한국어 핵심 낱말 → 전용 영어 실사 검색어 목록."""
    t = str(text or "")
    out = []
    for ko, ens in KO_EN:
        if not _ko_has(t, ko):
            continue
        added = False
        for e in ens:
            e = str(e or "").strip()
            if e and e not in out and not is_blocked_query(e):
                out.append(e)
                added = True
        if added and len(out) >= int(limit):
            break
    return out[:max(1, int(limit))]


def concrete_keywords(text):
    out = []
    for q in topic_queries(text, limit=6):
        for w in re.split(r"[^a-z0-9]+", q.lower()):
            if len(w) >= 3 and w not in _STOP and w not in out:
                out.append(w)
    return out


def is_blocked_query(query):
    """검색어 자체에 금지어(영양제·캡슐·병원·운동·음식…)·시골/자연 낱말이 들어 있나."""
    q = str(query or "").lower().strip()
    if not q:
        return True
    qtoks = set(re.findall(r"[a-z0-9가-힣]+", q))
    for w in OFFTOPIC_WORDS + QUERY_BLOCK_SCENERY:
        if (" " in w) or ("-" in w):
            if w in q:
                return True
        elif w in qtoks:
            return True
    return False


def _tag_hay(rec):
    hay = " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()
    toks = set(re.findall(r"[a-z0-9가-힣]+", hay))
    return hay, toks


def penalty(rec, query="", text=None):
    """후보 사진·영상 감점 — 금지어(건강·운동·음식·영양제·캡슐·병원) + 스포츠·뷰티·얼굴. 3 이상이면 제외."""
    hay, toks = _tag_hay(rec)
    if not hay.strip():
        return 0
    q = str(query or "").lower()
    qtoks = set(re.findall(r"[a-z0-9가-힣]+", q))
    # 수도꼭지 낱말은 동의어(water faucet ↔ tap water)라 검색어에 한쪽이 있으면 나머지도 허용한다
    _faucet_family = ("faucet", "faucets", "tap")
    q_faucet = any(w in qtoks or w in q for w in _faucet_family)
    pen = 0
    for w in OFFTOPIC_WORDS + SCENERY_OFFTOPIC_WORDS + MISMATCH_WORDS:
        if w in _faucet_family and q_faucet:
            continue
        if (" " in w) or ("-" in w):
            hit = w in hay
            inq = w in q
        elif w in SCENERY_OFFTOPIC_WORDS and not w.isascii():
            hit = w in hay                 # 한글은 합성어·조사가 붙어도 잡는다
            inq = w in q
        else:
            hit = w in toks
            inq = w in qtoks
        if hit and not inq:
            pen += 3
            break
    if pen < 3:
        if any(w in hay for w in BEAUTY_WORDS):
            pen += 3
        elif toks & SPORT_WORDS:
            pen += 3
        elif ({"face", "portrait", "headshot"} & toks) or "close-up" in hay or "closeup" in toks:
            pen += 2
    return min(pen, 3)


def has_offtopic(rec):
    return penalty(rec) >= 3


def is_offtopic(rec, query=""):
    """후보 자체를 버릴 무기·카지노·담배 같은 낱말만 막는다 (자동차·기차·배는 도시 원리 소재라 허용)."""
    hay, _toks = _tag_hay(rec)
    return any(w in hay for w in _BLOCK_WORDS)


def subtitle_relevance(query, rec, text=None):
    """검색어 핵심 낱말 ∩ 후보 태그 겹침 비율(0~1) — 일반 태그 단독 통과 금지."""
    core = [w for w in re.split(r"[^a-z0-9가-힣]+", str(query or "").lower()) if len(w) >= 3]
    core = [w for w in core if w not in _STOP]
    if not core:
        return None
    tags = str((rec or {}).get("tags") or "").strip().lower()
    if not tags:
        tags = " ".join(str((rec or {}).get(k) or "") for k in ("title", "description")).lower()
    if not tags.strip():
        return None
    hits = [t for t in core if t in tags]
    concrete = [t for t in hits if t not in _GENERIC]
    if not concrete and text:
        concrete = [k for k in concrete_keywords(text) if k in tags]
        if concrete:
            return round(min(1.0, max(0.5, len(hits) / float(len(core)))), 3)
    if not concrete:
        return 0.0
    return round(len(hits) / float(len(core)), 3)


def queries_for_cut(text, base=None, strict_action=False):
    """컷 하나의 검색어 후보 — 대사 핵심 어휘 → 슬라이드 검색어 → 전용 풀."""
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out and not is_blocked_query(q):
            out.append(q)

    tqs = topic_queries(text, limit=3)
    if strict_action and tqs:
        return tqs
    for q in tqs:
        add(q)
    for q in (base or []):
        add(q)
    for q in topic_queries(text, limit=6):
        add(q)
    for q in PHOTO_POOL:
        add(q)
    return out


def slide_queries(sl, limit=6):
    """설계도 슬라이드 하나 → 실사 사진 검색어 목록."""
    sl = sl if isinstance(sl, dict) else {}
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out and not is_blocked_query(q):
            out.append(q)

    ko = " ".join(str(sl.get(k) or "") for k in ("big", "number", "title", "label", "sub"))
    for q in topic_queries(ko, limit=3):
        add(q)
    for q in (sl.get("_queries") or []):
        add(q)
    add(sl.get("query") or "")
    for q in topic_queries(ko, limit=6):
        add(q)
    return out[:max(1, int(limit))]


def aux_queries(text, limit=3):
    out = []
    for q in topic_queries(text, limit=5):
        if q not in out:
            out.append(q)
    for q in concrete_keywords(text):
        if q not in out and not is_blocked_query(q):
            out.append(q)
    return out[:max(1, int(limit))]


def video_queries_for_cut(text, base=None, motion=False):
    """컷 대사에 맞는 실사 동영상 클립 검색어 (밝은 톤 수식어 없음)."""
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and q not in out and not is_blocked_query(q):
            out.append(q)

    for q in topic_queries(text, limit=3):
        add(q)
    for q in (base or []):
        add(q)
    for q in topic_queries(text, limit=5):
        add(q)
    for q in VIDEO_POOL:
        add(q)
    return out


# 움직임·동작 문장 → 영상 클립 우선 (일상·도시 원리용 낱말)
_MOTION_WORDS = ("내려가", "흘러", "흐르", "돌아", "지나", "지나가", "쏟아", "뿌리", "쓸", "가동",
                 "작동", "움직", "돌고", "열리", "닫히", "올라", "떨어", "쏟", "내리", "튀",
                 "식힌", "녹", "얼", "말라", "틀어", "돌려", "밀", "당기", "잠그", "가열",
                 "냉각", "감지", "잡아", "조여", "버티", "흔들", "굴러", "통과", "분사")


def is_motion_text(text):
    t = str(text or "")
    return any(w in t for w in _MOTION_WORDS)


# 밝기 기준 — 지하·터널 사진도 후보에 들도록 건강 모드(58/105)보다 조금 낮춘다
BRIGHT_MIN = 45.0
BRIGHT_GOOD = 85.0
FIRST_MIN = 110.0
FIRST_GOOD = 170.0

# 컷 호흡 — 빠른 장면 전환 (기본 5.2초 → 4.6초)
MAX_SEG = 4.6
# 실사 동영상 클립 비율 — 기본 30%(25~35%)보다 적극적으로 섞는다
VIDEO_TARGET_RATIO = 0.42
VIDEO_MAX_RATIO = 0.52


# ------------------------------------------------------------------ 썸네일 · 문구
def _short_line(text, limit=14):
    t = re.sub(r"\s+", " ", str(text or "")).strip(" ·,.-—")
    if len(t) <= limit:
        return t
    cut = t[:limit]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,·-") or t[:limit]


def thumbnail_lines_from_title(title="", topic=""):
    """제목 → '큰 숫자 + 핵심어' 2줄 카피 (예: ['15층 엘리베이터', '정말 떨어질까?'])."""
    t = _clean(title or topic, 70)
    if not t:
        return ["일상·도시 원리", "숫자로 풀기"]
    num = first_number(t)
    m = re.search(r"([^.?!,]*\?)\s*$", t)
    q = m.group(1).strip() if m else ""
    head = t[:m.start()].strip(" ,—") if m else t
    # 질문 줄 — 질문 표지(정말·무슨 일·어떻게·어디로·왜)부터 짧게
    q2 = ""
    if q:
        qm = re.search(r"(정말|과연|무슨 일이|무슨 일|어떻게|어디로|왜)[^?]*\?", q)
        q2 = (qm.group(0) if qm and len(qm.group(0)) <= 16 else _short_line(q, 14))
    # 첫 줄 — 숫자가 든 어절부터 '핵심어'까지
    l1 = ""
    if num and num in head:
        idx = head.find(num)
        if idx > 0 and len(head[idx:]) <= 16:
            l1 = head[idx:]
        else:
            l1 = head
    elif num and num in q:
        l1 = _short_line(q, 14)
    else:
        l1 = head or t
    l1 = _short_line(l1, 16)
    q2 = _short_line(q2, 16)
    lines = [x for x in (l1, q2) if x]
    if not lines:
        lines = [_short_line(t, 16)]
    return lines[:2]


def clean_thumbnail_copy(lines, alt, tag, subject, topic="", title="", channel_name=""):
    """일상·도시 원리 썸네일 카피 — '큰 숫자 + 핵심어' 2줄 보장 + 채널명·금지어 정리."""
    topic_txt = str(topic or title or "")

    def _strip(x):
        t = str(x or "")
        for w in (channel_name, DEFAULT_CHANNEL_NAME, "머니체크 TV", "알고보면", "건강창고"):
            if w:
                t = t.replace(w, "")
        return re.sub(r"\s+", " ", t).strip(" ·|,-—")

    src = [_strip(x) for x in (lines or []) if _strip(x)][:2]
    has_num = any(title_has_number(x) for x in src)
    if len(src) < 2 or not has_num:
        src = thumbnail_lines_from_title(title, topic_txt)
    src = [_clean(x, 16) for x in src if _clean(x)][:2]
    alt2 = [_clean(_strip(x), 16) for x in (alt or []) if _strip(x)][:2]
    if not alt2 or alt2 == src:
        alt2 = list(reversed(src))
    tag2 = _strip(tag)
    if len(re.sub(r"[^가-힣A-Za-z]", "", tag2)) < 2:
        tag2 = SHORT
    subject2 = _strip(subject)
    if len(re.sub(r"[^가-힣A-Za-z]", "", subject2)) < 2:
        subject2 = src[0] if src else SHORT
    return src, alt2, _clean(tag2, 24), _clean(subject2, 24)


# ------------------------------------------------------------------ v2.3.51 썸네일 배경 주제 일치
# 1호 파일럿(엘리베이터)에서 엘리베이터가 아니라 '시골 초원 도로'가 썸네일 배경으로 뽑혔다
# (thumbnail.pick_background 의 WIDE_WORDS 가 countryside·field·village 에 +0.35 점을 주고,
#  장면 앞뒤 순서는 -0.05 뿐이라 뒤쪽 풍경 컷이 1번 엘리베이터 컷을 이겼다).
# 이제 제목·주제 핵심어(엘리베이터 → elevator)가 검색어·태그에 직접 들어간 컷을 최우선으로
# 고르고, 시골·자연 풍경 태그가 있는 배경은 제외한다. 앞쪽(오프닝·1번) 컷과 1280×720 이상을 우대한다.
_FACE_HINTS = ("close-up", "closeup", "portrait", "headshot", "face", "얼굴", "초상", "클로즈업")


def subject_words(title="", topic=""):
    """제목·주제 → 영어 핵심어 (앞쪽 = 주제 중심 낱말 — 예: elevator)."""
    text = (str(title or "") + " " + str(topic or "")).strip()
    out = []
    for q in topic_queries(text, limit=6):
        for w in re.split(r"[^a-z0-9]+", str(q).lower()):
            if len(w) >= 3 and w not in _STOP and w not in _GENERIC and w not in out:
                out.append(w)
    return out


def _record_text(rec):
    """후보 기록의 검색어·태그·설명을 한 덩어리로 (query·text 도 포함)."""
    rec = rec if isinstance(rec, dict) else {}
    hay = " ".join(str(rec.get(k) or "") for k in
                   ("title", "tags", "description", "query", "photo_query", "text")).lower()
    toks = set(re.findall(r"[a-z0-9가-힣]+", hay))
    return hay, toks


def scenery_hits(rec):
    """시골·자연 풍경·생활 소품 낱말(오두막·헛간·초원·농장·수도꼭지…) — 썸네일 배경 제외."""
    hay, toks = _record_text(rec)
    hits = []
    for w in SCENERY_OFFTOPIC_WORDS:
        if w in toks or (not w.isascii() and w in hay):
            hits.append(w)
    return hits


def _thumb_info(path):
    """(가로, 세로, 평균 밝기) — 썸네일 후보 크기·밝기. 읽지 못하면 (0, 0, 0)."""
    try:
        from PIL import Image, ImageStat
        with Image.open(path) as im:
            w, h = im.size
            g = im.convert("L").resize((32, 18))
            luma = float(ImageStat.Stat(g).mean[0])
        return w, h, luma
    except Exception:
        return 0, 0, 0.0


def thumbnail_photo_score(rec, subject=None, index=0):
    """썸네일 배경 후보 점수 → (점수, 이유). 시골·자연 태그는 -1(제외)."""
    rec = rec if isinstance(rec, dict) else {}
    if scenery_hits(rec):
        return -1.0, "시골/자연 태그"
    hay, toks = _record_text(rec)
    q = str(rec.get("query") or rec.get("title") or "").lower()
    subj = list(subject or [])
    hits = [w for w in subj if (w in toks) or (w in q)]
    score = 2.0 * min(4, len(hits))
    if subj and subj[0] in hits:
        score += 3.0                       # 제목 1순위 핵심어(예: elevator) 직접 일치
    if not hits:
        score -= 1.0                       # 핵심어가 하나도 없는 후보는 뒤로
    if any(w in hay for w in _FACE_HINTS):
        score -= 1.5
    try:
        idx = int(rec.get("scene"))
    except Exception:
        idx = int(index or 0)
    score -= min(2.5, 0.15 * max(0, idx))  # 앞쪽(오프닝·1번) 컷 우선
    try:
        if int(rec.get("cut_no") or 0) == 1:
            score += 0.6
    except Exception:
        pass
    w, h, luma = _thumb_info(str(rec.get("path") or ""))
    if w:
        score *= 1.5 if w > h else 0.6
        if w >= 1280 and h >= 720:
            score += 0.5
        elif w < 1000:
            score = score * 0.75 - 1.0   # 작은 사진은 썸네일로 키우면 뭉개진다
        if luma and luma < 55:
            score -= 1.5                  # 너무 어두운 배경은 클릭이 안 된다
        elif luma >= 110:
            score += 0.3
    return score, ("핵심어 %s" % ",".join(hits[:3]) if hits else "핵심어 없음")


def pick_thumbnail_photo(records, title="", topic="", log=None):
    """제목·주제 핵심어와 직접 맞는 앞쪽 고해상도 실사 컷 1장 → 경로 (없으면 "")."""
    subj = subject_words(title, topic)
    best = None
    for i, rec in enumerate(list(records or [])):
        rec = rec if isinstance(rec, dict) else {}
        path = str(rec.get("path") or "")
        if not path or not os.path.isfile(path):
            continue
        score, why = thumbnail_photo_score(rec, subj, i)
        if score < 0:
            continue
        if best is None or score > best[0]:
            best = (score, path, rec, why)
    if best is None:
        return ""
    if log:
        log("일상·도시 원리 썸네일 배경: 주제 핵심어 [%s] %s · 장면 %d → %s"
            % (", ".join(subj[:4]) or "-", best[3],
               int(best[2].get("scene") or 0) + 1, os.path.basename(best[1])))
    return best[1]


def thumbnail_hint(channel=DEFAULT_CHANNEL_NAME):
    ch = _clean(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    return ("thumbnail_lines는 정확히 2줄 — 1줄은 **큰 숫자 + 핵심어**(예: '15층 엘리베이터', '12km 하수관', '24시간 염화칼슘'), "
            "2줄은 **반전 질문**(예: '정말 떨어질까?', '어디로 갈까?'). 각 14자 이내, 숫자는 반드시 1줄에 들어간다. "
            "thumbnail_alt_lines에는 결이 다른 2줄(질문 먼저 또는 다른 숫자). 자극어·질병 표현 금지. "
            "썸네일 왼쪽 위 배지에는 채널 이름 '%s'를 쓴다." % ch)


def meta_prompt_extra(channel=DEFAULT_CHANNEL_NAME):
    ch = _clean(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    return ("- 채널 이름은 '%s'다. 설명란 첫 줄에 %s 채널임이 드러나게 쓴다.\n"
            "- 이 영상은 '일상·도시 원리' 영상이다. 제목(titles[0])은 반드시 '구체적 숫자 + 일상 대상 + 어디로/어떻게/왜? 질문 한 문장' 공식으로 쓴다.\n"
            "- 제목·설명·태그에 '원리', '구조', '도시', 주제 핵심어(엘리베이터·하수관·아스팔트 등)를 자연스럽게 넣는다. "
            "운동·건강·식단·영양제·병원 같은 단어는 넣지 않는다.\n"
            "- thumbnail_tag: 분량·범위의 약속 한 줄(예: '8분이면 아는 도시의 원리'). thumbnail_subject: 주제 이름(예: '아파트 엘리베이터').\n"
            "- 설명란에 '수치는 공개 자료·표준 기준을 바탕으로 한 예시 가정일 수 있다'는 안내를 한 줄 밝힌다.\n"
            "- 자극적 단어(충격·경악·소름·최악)는 쓰지 않는다.\n"
            "- pinned_comment(고정댓글)는 저장용 5줄 체크표(1.~5. 각 34자 이내) + 줄바꿈 + 댓글 유도 질문 1줄로 쓴다."
            % (ch, ch))


def notices(channel=DEFAULT_CHANNEL_NAME):
    ch = _clean(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    return [
        ("※ '%s'의 일상·도시 원리 영상은 공개 자료·표준 기준을 바탕으로 재구성한 참고·교양 콘텐츠이며, "
         "수치는 예시 가정일 수 있습니다. 실제 시설·장비의 동작과 안전 기준은 공식 설명서·기관 안내를 따르세요." % ch),
        ("[안내] '%s'의 실사 사진·영상은 무료 스톡(Pixabay 등)이며, 핵심 원리 설명용 단면·작동 그림 일부와 "
         "내레이션 목소리는 무료 AI로 만들었습니다." % ch),
    ]


def ai_notice(channel=DEFAULT_CHANNEL_NAME):
    ch = _clean(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    return ("[안내] '%s'의 실사 사진·영상은 무료 스톡(Pixabay 등)이며, 목소리는 AI로 만들었습니다." % ch)


def factcheck_note():
    """설명란 '기준 안내' — 의학 고지 대신 공개 자료·예시 수치 고지."""
    return ("※ 이 영상의 수치는 공개 자료·표준 기준을 바탕으로 한 예시 가정이며, "
            "실제 시설·장비·현장 조건에 따라 달라질 수 있습니다.")


def first_comment(title="", url="", preset=""):
    return ("오늘 영상의 구조, 어느 대목이 제일 의외였나요? "
            "궁금한 점은 댓글로 남겨 주시면 다음 편에서 이어서 다뤄 보겠습니다. 끝까지 봐 주셔서 고맙습니다.")


def hashtags(channel=DEFAULT_CHANNEL_NAME):
    ch = _clean(channel or DEFAULT_CHANNEL_NAME, 20) or DEFAULT_CHANNEL_NAME
    ch_tag = "#" + re.sub(r"\s+", "", ch)
    tags = ["#일상원리", "#도시의원리", "#구조", "#알고보면"]
    if ch_tag not in tags:
        tags = ["#일상원리", "#도시의원리", "#구조", ch_tag]
    return tags[:5]


def playlist():
    return SHORT


# ================================================================== v2.3.52 — 핵심 원리 AI 설명 그림
# 성재님 2026-12-27 — 「신비한 건축사전」처럼 설명이 꼭 필요한 장면만 깔끔한 단면·작동 그림으로.
# 선택 카드 확정: "핵심 원리 10~15컷만 AI 그림(단면도·작동) 생성 + 나머지 실사 (추천 · 가성비)"
# · curiosity 프리셋에서만 기본 ON · 최대 12~15컷 · 이미지 안 글자/숫자/라벨 금지(자막은 영상공장이 담당)
# · 이 모듈은 순수 선별·프롬프트 문자열만 둔다(네트워크 호출은 engine/images.py).
AI_EXPLAIN_SETTING = "curiosityAiExplain"
AI_EXPLAIN_DEFAULT = True
AI_EXPLAIN_MIN = 10
AI_EXPLAIN_TARGET = 12
AI_EXPLAIN_MAX = 15
AI_EXPLAIN_CAMERAS = ("zoom_in", "pan_right", "zoom_out", "pan_left")

# 같은 영상 안에서 스타일을 한 몸처럼 유지하는 공통 접두어/꼬리 (신비한 건축사전 결)
# v2.3.72 — 접두어에서 'isometric' 고정을 뺐다. 이제 컷마다 카메라 앵글을
#   AI_SHOT_ANGLES 풀에서 강제로 돌리므로, 모든 컷이 같은 아이소메트릭 단면도로 나오던
#   문제(성재님 2026-12-29 ytsFIvWMPmk "같은 그림이 번갈아 나온다")를 근본 수리.
# v2.3.75 — 건축 고정 프롬프트 제거 (성재님 2026-12-29 승용차 편 202612291737_1b0376)
#   승용차 주제인데 AI 설명 그림 18컷 + 썸네일이 전부 흰 건물로 나와 자체 검수가 업로드를 차단했다.
#   원인: 아래 접두어·꼬리에 'architectural' · 'architecture explainer video' · 'architectural and
#   engineering cutaway' 가 모든 주제에 박혀 있었고, 앵글 문구도 'structure' · 'ground and the
#   interior' · 'site plan' 이었다 + 승용차·차체·스포츠카 같은 핵심 피사체 낱말이 사전에 없어
#   VIDEO SUBJECT 앵커가 'a road' 하나뿐이었다.
#   → 기본(비건축)은 건축 낱말이 없는 engineering explainer 로 두고, 주제가 실제 건축·건물·
#     아파트·다리·엘리베이터(건물 내부)일 때만 건축 문구(_ARCH)를 쓴다.
AI_EXPLAIN_STYLE_PREFIX = (
    "Clean bright 3D engineering explainer illustration for a premium "
)
AI_EXPLAIN_STYLE_PREFIX_PLAIN = AI_EXPLAIN_STYLE_PREFIX + "explainer video: "
AI_EXPLAIN_STYLE_PREFIX_ARCH = AI_EXPLAIN_STYLE_PREFIX + "architecture explainer video: "
AI_EXPLAIN_STYLE_TAIL = (
    "crisp sharp detail, soft studio lighting, "
    "vivid natural colors, light cream-white background, clear separation of parts, "
    "balanced composition, 16:9 widescreen, ultra sharp, high detail, "
    "text-free image, no letters, no words, no numbers, no labels, no captions, "
    "no watermark, no logo, no people, no faces"
)
AI_EXPLAIN_STYLE_TAIL_PLAIN = "clean engineering cutaway, " + AI_EXPLAIN_STYLE_TAIL
AI_EXPLAIN_STYLE_TAIL_ARCH = "clean architectural and engineering cutaway, " + AI_EXPLAIN_STYLE_TAIL
AI_EXPLAIN_NEGATIVE = (
    "text, letters, words, numbers, labels, captions, subtitles, watermark, logo, "
    "signature, blurry, low quality, dark, people, faces, hands, photorealistic human"
)
# v2.3.75 — 비건축 주제 네거티브. Pollinations·HF FLUX 는 negative 인자가 없어 프롬프트 안에도
#   같은 금지 문구(NO BUILDING …)를 넣는다(ai_prompt_for_cut).
AI_BUILDING_NEGATIVE = (
    "building, buildings, apartment, apartment building, house, houses, architectural model, "
    "architecture, skyscraper, office building, tower, glass facade, city skyline, "
    "construction site building"
)
# 주제가 건축·건물·아파트·다리·엘리베이터(건물 내부)일 때만 True — 건축 문구·건축 네거티브 분기
ARCH_TOPIC_WORDS = (
    "건축", "건물", "빌딩", "아파트", "마천루", "초고층", "고층", "주상복합", "오피스텔", "상가",
    "주택", "한옥", "양옥", "교량", "현수교", "사장교", "교각", "고가도로",
    "엘리베이터", "승강기", "에스컬레이터", "옥상", "계단", "주차장", "터널", "지하철",
    "공항", "타워", "성당", "궁궐", "돔", "경기장", "아치", "돌담", "담장",
)
_ARCH_HOME_CTX = ("무너", "버티", "짓", "지어", "구조", "기초", "골조", "층", "서 있", "세우")
# 영문 묘사에 건축물 낱말이 들어 있나 — 비건축 주제 프롬프트에서 걸러 낸다.
_ARCH_TERM_WORDS = ("building", "apartment", "architect", "skyscraper", "house", "facade",
                    "window frame", "wall insulation", "concrete wall", "brick wall",
                    "steel column", "concrete column", "rooftop", "site plan")


def is_architecture_topic(topic=""):
    """v2.3.75 — 주제가 실제 건축·건물·아파트·다리·엘리베이터(건물 내부)인가.

    '평범한 승용차는 왜 …' · '세탁기 탈수 시 …' · '공사장 철판 가림막 …' 은 False(비건축).
    """
    t = str(topic or "")
    if not t.strip():
        return False
    for w in ARCH_TOPIC_WORDS:
        if w and w in t:
            return True
    if re.search(r"(?<![가-힣])다리", t):
        return True
    if re.search(r"집(?:이|은|는|을|를|의|에서|에)", t) and any(k in t for k in _ARCH_HOME_CTX):
        return True
    return False


def arch_terms_in(phrase=""):
    """v2.3.75 — 영문 묘사 안에 건축물 낱말이 있나(없으면 [])."""
    low = str(phrase or "").lower()
    return [w for w in _ARCH_TERM_WORDS if w in low]


# v2.3.75 — 비건축 주제에서 앵글 문구의 structure · ground and the interior · site plan 을
#   주제 피사체(subject) 말로 바꾼다(앞 30글자는 그대로 — 기존 계약 유지).
_ARCH_SHOT_SWAPS = (
    ("looking up at the structure from ground level, tall vertical perspective, open sky behind",
     "looking up at the subject from ground level, low camera angle, open sky behind"),
    ("slicing through the ground and the interior, showing the buried and hidden parts below the surface layer",
     "slicing through the subject and the ground beneath it, showing the hidden internal parts below the surface layer"),
    ("spread flat like a site plan", "spread flat like a technical diagram"),
    ("sweeping against the structure", "sweeping against the subject"),
    ("standing beside the structure", "standing beside the subject"),
    ("the whole structure in frame with its surroundings", "the whole subject in frame with its surroundings"),
)


def ai_shot_en_for(shot, topic=""):
    """v2.3.75 — 주제에 맞는 앵글 문구. 건축 주제는 원문 그대로, 비건축은 structure 를 subject 로."""
    if isinstance(shot, str):
        shot = ai_shot_by_id(shot) or {}
    en = str((shot or {}).get("en") or "")
    if not en or is_architecture_topic(topic):
        return en
    out = en
    for a, b in _ARCH_SHOT_SWAPS:
        out = out.replace(a, b)
    return out
AI_ANGLE_VARIANTS = (
    "",
    ", alternate three-quarter viewpoint, slightly closer cutaway focus, same clean explainer style",
    ", different camera angle, the key mechanism larger in frame, same clean explainer style",
    ", alternate composition, wider isometric overview of the whole mechanism, same clean explainer style",
)

# ================================================================== v2.3.72 — 카메라 앵글·스케일 강제 분산 로테이션
# 성재님 2026-12-29 — ytsFIvWMPmk(`3m 공사장 철판 가림막`)를 보고 "같은 그림이 번갈아 나온다".
#   원인: AI 설명 그림 프롬프트가 전부 'Clean bright 3D isometric cutaway' 하나의 각도였고
#   variant 도 4개(그나마 거의 같은 isometric)라 컷 5/8/11/13/20/26/28 이 같은 구도로 보였다.
# → 연속한 AI 컷에 같은 앵글·스케일이 절대 나오지 않도록 아래 8가지 앵글을 순서대로 강제 주입한다.
#   (거리 전경 와이드 → 정면 저각도 로우앵글 → 부품 접합부 초근접 클로즈업 → 땅속/내부 단면도 →
#    수직 조감도 → 힘·바람 벡터 시뮬레이션 뷰 → 사람 스케일 비교 컷 → 실패·비교 대조 컷)
AI_SHOT_ANGLES = (
    {"id": "street_wide", "label": "거리 전경 와이드",
     "en": "wide establishing shot from street level, the whole structure in frame with its "
           "surroundings, normal eye-level camera, deep perspective"},
    {"id": "low_front", "label": "정면 저각도 로우앵글",
     "en": "dramatic low-angle frontal shot looking up at the structure from ground level, "
           "tall vertical perspective, open sky behind"},
    {"id": "joint_closeup", "label": "부품 접합부 초근접 클로즈업",
     "en": "extreme macro close-up of a single joint, clamp or bolt connection, very shallow "
           "depth of field, the rest softly blurred"},
    {"id": "ground_section", "label": "땅속·내부 단면도",
     "en": "flat side-on cross-section cutaway slicing through the ground and the interior, "
           "showing the buried and hidden parts below the surface layer"},
    {"id": "top_down", "label": "수직 조감도",
     "en": "vertical bird's-eye top-down orthographic view from directly above, the whole "
           "layout spread flat like a site plan"},
    {"id": "force_view", "label": "힘·바람 벡터 시뮬레이션 뷰",
     "en": "exploded force simulation view with colored wind and load vector arrows sweeping "
           "against the structure, motion streaks, technical analysis overlay"},
    {"id": "human_scale", "label": "사람 스케일 비교 컷",
     "en": "side-view scale comparison with a small simple human silhouette standing beside "
           "the structure to show its real size, neutral plain backdrop"},
    {"id": "contrast", "label": "실패·비교 대조 컷",
     "en": "split-screen comparison diptych contrasting the stable state on the left and the "
           "failed or stressed state on the right, clear visual contrast"},
)
AI_SHOT_COUNT = len(AI_SHOT_ANGLES)


def ai_shot_for_order(order=0, prev_id=""):
    """v2.3.72 — 연속 AI 컷에 같은 앵글이 나오지 않게 돌리는 앵글 1개.

    order(0,1,2…)를 8개 앵글 풀에 순환 배정한다. prev_id(바로 앞 컷의 앵글 id)와
    같으면 다음 앵글로 넘겨 연속 2컷 같은 구도를 구조적으로 막는다.
    반환: {"id", "label", "en"}
    """
    n = len(AI_SHOT_ANGLES)
    if n <= 0:
        return {"id": "", "label": "", "en": ""}
    try:
        i = int(order or 0) % n
    except Exception:
        i = 0
    if prev_id and str(AI_SHOT_ANGLES[i].get("id") or "") == str(prev_id):
        i = (i + 1) % n
    return dict(AI_SHOT_ANGLES[i])


def ai_shot_by_id(shot_id=""):
    """앵글 id → {"id","label","en"} (없으면 None)."""
    sid = str(shot_id or "").strip().lower()
    for s in AI_SHOT_ANGLES:
        if str(s.get("id") or "").lower() == sid:
            return dict(s)
    return None


def ai_shot_sequence(count=0, start=0, prev_id=""):
    """v2.3.72 — count개 AI 컷의 앵글 목록(연속 중복 0 보장). 시험·검수용."""
    out, prev = [], str(prev_id or "")
    for k in range(max(0, int(count or 0))):
        s = ai_shot_for_order(int(start or 0) + k, prev_id=prev)
        out.append(s)
        prev = str(s.get("id") or "")
    return out

# 설명력이 가장 중요한 대본 문장을 고르는 표지
AI_STRONG_HINTS = (
    "평형추", "조속기", "비상정지", "가이드 레일", "가이드레일", "레일",
    "단면", "안쪽", "내부", "속", "통로", "구조", "원리", "작동", "흐름", "방향",
    "힘", "하중", "무게", "분산", "상쇄", "균형", "지탱", "버티", "버팁", "받쳐",
    "붙잡", "잡아", "조이", "조입", "클램프", "도르래", "케이블", "로프", "와이어",
    "기어", "모터", "회전", "감지", "정지", "멈추", "브레이크", "완충", "스프링",
    "밸브", "펌프", "배관", "사이펀", "트랩", "압력", "공기", "전기", "전압", "전류",
    "열", "증기", "냉각", "가열", "차단", "통과", "배출", "흡수", "순환", "이동",
    "분리", "걸러", "잠금", "고정", "당기", "밀어", "배수", "집수", "낙하", "충돌",
    "위로", "아래로", "옆으로", "가로", "세로", "두께", "층마다", "겹", "막",
    "트인", "뚫", "갈라", "부딪", "튕", "굴러", "돌아", "끌어", "올라", "내려",
)
AI_COMPARE_HINTS = (
    "전에는", "후에는", "전/후", "반대로", "대신", "하지만", "그런데", "그래도",
    "덕분", "때문", "사실은", "알고 보면", "알고보면", "비교", "차이",
)
AI_WEAK_HINTS = (
    "Q&A", "자주 묻는", "체크리스트", "주의할 점", "마무리", "다음 편", "예고", "정리합니다",
)

# 대본 한국어 낱말 → 그림 속 사물·동작 (영문, 글자 없는 시각 묘사만)
AI_VISUAL_TERMS = (
    # v2.3.75 — 자동차·생활 기계 핵심 피사체 (비건축 주제에서 주인공이 되게 — 승용차 편 건물 오매칭 수리)
    ("승용차", "a modern passenger sedan car with four doors and a roof"),
    ("세단", "a four-door sedan car"),
    ("스포츠카", "a low wide sleek sports car with a long hood"),
    ("차체", "a car body shell cutaway showing the roof, floor pan and chassis"),
    ("자동차", "a car"),
    ("과속방지턱", "a speed bump across the road with a car passing over it"),
    ("방지턱", "a speed bump across the road with a car passing over it"),
    ("서스펜션", "a car suspension with coil springs, shock absorbers and control arms"),
    ("엔진", "a car engine cutaway with pistons and crankshaft"),
    ("오일팬", "an engine oil pan bolted under the engine block"),
    ("배기", "a car exhaust pipe and muffler under the floor"),
    ("범퍼", "a car front bumper"),
    ("바퀴", "a car wheel and tire"),
    ("타이어", "a car tire"),
    ("공기저항", "airflow streamlines flowing over a car body"),
    ("와류", "swirling air vortices behind a car"),
    ("세탁기", "a washing machine cutaway showing the outer tub and spin drum"),
    ("탈수", "a washing machine spinning at high speed with a shaking drum"),
    ("드럼", "a washing machine spin drum"),
    ("평형추", "a heavy steel counterweight riding on vertical guide rails beside the elevator car"),
    ("조속기", "a speed governor pulley with a thin tensioned steel rope and rotating flyweights"),
    ("비상정지", "a spring-loaded safety gear clamp biting onto the steel guide rail"),
    ("안전장치", "a spring-loaded safety clamp gripping a rail, shown in a cutaway"),
    ("가이드 레일", "two vertical steel guide rails running the full height of the shaft"),
    ("가이드레일", "two vertical steel guide rails running the full height of the shaft"),
    ("레일", "a vertical steel guide rail with a small clamp gripping it"),
    ("케이블", "several braided steel hoist ropes under tension"),
    ("로프", "several braided steel hoist ropes under tension"),
    ("와이어", "braided steel wire ropes under tension"),
    ("도르래", "a grooved traction sheave pulley high above the shaft"),
    ("쉬브", "a grooved traction sheave pulley high above the shaft"),
    ("기계실", "an elevator machine room with a traction motor, brake drum and sheave"),
    ("모터", "an electric traction motor and gear mechanism in cutaway"),
    ("완충기", "a hydraulic buffer cylinder standing at the bottom of the elevator pit"),
    ("스프링", "a compressed steel spring inside a cutaway housing"),
    ("브레이크", "a spring-loaded brake caliper clamping a drum"),
    ("제어", "a clean control cabinet with colored wiring paths"),
    ("객실", "the elevator car cabin cut open to show its frame"),
    ("엘리베이터", "a cutaway elevator car inside a tall apartment building shaft"),
    ("승강기", "a cutaway elevator car inside a tall apartment building shaft"),
    ("하중", "colored force arrows showing the load spread across several ropes"),
    ("무게", "colored force arrows showing weight and balance"),
    ("분산", "the load spread evenly across multiple steel ropes with colored force arrows"),
    ("상쇄", "two opposing forces balancing each other with colored arrows"),
    ("균형", "two balanced weights on opposite sides of a pulley with colored arrows"),
    ("당김", "clean opposing tension arrows along the ropes"),
    ("위로", "simple upward motion arrows"),
    ("아래로", "simple downward motion arrows"),
    ("변기", "a toilet bowl cutaway showing the water channel and siphon"),
    ("물티슈", "a single wet wipe caught at a pipe bend"),
    ("사이펀", "a siphon tube with water flowing over the bend, colored flow arrows"),
    ("트랩", "a U-shaped drain trap holding water, cutaway view"),
    ("하수처리장", "a wastewater treatment plant tank with circular clarifiers"),
    ("하수관", "a large underground sewer pipe cutaway with flowing water"),
    ("하수구", "a street storm drain cutaway with a grate and water"),
    ("맨홀", "a round manhole cover above an underground chamber cutaway"),
    ("배수관", "a drainage pipe cutaway with flowing water arrows"),
    ("수도관", "a buried water main pipe cutaway with flowing water"),
    ("물탱크", "a rooftop water tank and vertical riser pipes cutaway"),
    ("옥상", "an apartment rooftop with a water tank and pipes"),
    ("아파트", "a tall modern apartment building cutaway"),
    ("에스컬레이터", "an escalator step, chain and drive mechanism cutaway"),
    ("지하철", "a subway tunnel cross-section with tracks and ventilation"),
    ("터널", "a tunnel cross-section with ducts and lights"),
    ("현수교", "a suspension bridge tower, main cable and vertical hangers"),
    ("교각", "a bridge pier standing in water, cutaway view"),
    ("아스팔트", "layered road surface cutaway with aggregate and asphalt"),
    ("염화칼슘", "road salt crystals melting ice on a layered asphalt road, magnified detail"),
    ("제설", "a snow plow clearing a winter road"),
    ("전봇대", "a utility pole with power lines and a transformer cutaway"),
    ("송전탑", "a steel power transmission tower with cables"),
    ("변압기", "a transformer cutaway with copper coils"),
    ("신호등", "a traffic light lens and reflector cross-section"),
    ("가로등", "a street lamp with reflector cutaway"),
    ("자동문", "an automatic sliding door with a top sensor and track"),
    ("주차장", "an underground parking garage with a drainage channel"),
    ("보일러", "a boiler and heating pipes cutaway with warm water flow"),
    ("단열", "a wall insulation layer cutaway"),
    ("결로", "window glass layers with condensation droplets"),
    ("냉각", "cooling coils with colored airflow arrows"),
    ("가열", "a heating element with colored heat-flow arrows"),
    ("펌프", "a cutaway water pump impeller"),
    ("밸브", "a valve cutaway with a turning handle"),
    ("배관", "a plumbing pipe cutaway with flowing water"),
    ("배수", "a drain pipe with colored water-flow arrows"),
    ("전선", "electrical wiring inside a wall conduit"),
    ("전기", "colored electricity-flow arrows through wiring"),
    ("소화전", "a fire hydrant cutaway"),
    ("스프링클러", "a fire sprinkler head cutaway with water spray"),
    ("콘크리트", "a concrete wall cutaway with layered reinforcement"),
    ("철근", "steel rebar embedded in concrete, cutaway view"),
    ("기둥", "a steel and concrete column cutaway"),
    ("창문", "a window frame and glass layers cutaway"),
    # v2.3.60 — 공사장 철판 가림막(rKXzPlhUKFo) 같은 바람·버팀 주제: 딴 시설로 새지 않게 주제 낱말을 직접 묘사
    ("가림막", "a temporary steel construction hoarding fence made of flat metal panels standing on vertical posts"),
    ("철판", "a flat steel hoarding panel sheet with folded edges"),
    ("강판", "a thin flat steel panel sheet"),
    ("판넬", "interlocking flat steel fence panels"),
    ("버팀대", "a diagonal steel brace propping the back of the fence"),
    ("버팀 파이프", "a diagonal steel brace pipe propped against the back of the hoarding fence"),
    ("버팀", "a diagonal steel brace propping the back of the fence"),
    ("대각선", "a diagonal steel angle brace"),
    ("앵커", "ground anchor bolts fixing the fence post base to the pavement"),
    ("지지대", "vertical steel support posts behind the hoarding fence panels"),
    ("삼각", "a triangular brace frame behind the fence"),
    ("방진망", "a fine dust screen mesh attached to the construction fence"),
    ("살수", "a water spray nozzle spraying mist along the construction fence"),
    ("태풍", "strong storm wind streaks pushing against the tall hoarding fence"),
    ("강풍", "strong wind lines hitting the tall fence"),
    ("바람", "wind-flow arrows pressing against the fence surface"),
)
# v2.3.75 — 가림막 편 전용 낱말·바람 묘사가 다른 주제(승용차 공기저항 등)에 새지 않게 분리한다.
_AI_FENCE_TOPIC_WORDS = ("가림막", "철판", "판넬", "울타리", "방음벽", "공사장", "펜스")
_AI_FENCE_ONLY_WORDS = ("가림막", "강판", "판넬", "버팀대", "버팀 파이프", "버팀", "대각선",
                        "앵커", "지지대", "삼각", "방진망", "살수", "철판")
_AI_FENCE_WIND_GENERIC = {
    "태풍": "strong storm wind streaks blowing across the scene",
    "강풍": "strong wind streaks sweeping past the subject",
    "바람": "wind-flow arrows flowing around the subject",
}
_AI_FLOW_WORDS = ("힘", "하중", "무게", "분산", "당김", "밀", "흐름", "방향", "압력",
                  "전기", "열", "공기", "위로", "아래로", "순환", "이동", "배출", "물")


def ai_explain_enabled(settings=None):
    """curiosity 프리셋의 핵심 원리 AI 설명 그림 설정 — 설정 dict 가 있으면 기본 ON.

    settings=None 은 서버 밖의 순수 단위 시험·미리보기라서 네트워크를 부르지 않도록 OFF 로 본다.
    실제 제작(run_pipeline)은 항상 설정 dict 를 넘기므로 curiosityAiExplain 이 없어도 ON 이다.
    """
    if not isinstance(settings, dict):
        return False
    if "curiosityAiExplain" in settings:
        v = settings.get("curiosityAiExplain")
    elif "aiExplainCuts" in settings:
        v = settings.get("aiExplainCuts")
    else:
        v = AI_EXPLAIN_DEFAULT
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "off", "no", "n")
    return bool(v)


def ai_cut_score(text=""):
    """대본 문장 하나가 단면·작동 설명 그림에 얼마나 좋은지 점수."""
    t = str(text or "")
    if len(t.strip()) < 16:
        return 0
    score = 0
    strong = [w for w in AI_STRONG_HINTS if w and w in t]
    score += 3 * min(5, len(strong))
    score += 2 * min(2, sum(1 for w in AI_COMPARE_HINTS if w in t))
    if num_matches(t):
        score += 2
    if len(t) >= 38:
        score += 1
    if "?" in t or "？" in t:
        score -= 1
    score -= 2 * sum(1 for w in AI_WEAK_HINTS if w in t)
    return max(0, score)


def select_ai_cuts(cuts, max_n=None, min_n=None):
    """컷 목록에서 핵심 원리 AI 설명 그림으로 바꿀 10~15컷을 고른다.

    cuts: [{"index": 0, "text": "...", "scene": 0}, ...] 또는 문장 문자열 목록.
    반환: [{"index": i, "score": s, "text": "..."}] — index 순.
    설명 표지가 강한 컷을 우선하되 앞뒤 컷이 붙지 않게 간격을 두고, 장면마다 최대 2컷.
    """
    mx = min(AI_EXPLAIN_MAX, max(1, int(max_n or AI_EXPLAIN_TARGET)))
    mn = min(mx, max(1, int(min_n or min(AI_EXPLAIN_MIN, mx))))
    rows = []
    for pos, c in enumerate(list(cuts or [])):
        if isinstance(c, dict):
            text = str(c.get("text") or "")
            raw_idx = c.get("index", c.get("cut_no", c.get("seg", pos)))
            scene = c.get("scene", pos)
        else:
            text = str(c or "")
            raw_idx = pos
            scene = pos
        try:
            idx = int(raw_idx)
        except Exception:
            idx = pos
        sc = ai_cut_score(text)
        if sc <= 0:
            continue
        rows.append({"index": idx, "pos": pos, "score": sc, "text": text,
                     "scene": str(scene), "_clean": _clean(text, 140)})
    if not rows:
        return []
    rows_sorted = sorted(rows, key=lambda r: (-r["score"], r["index"]))
    span = max(1, rows[-1]["index"] - rows[0]["index"])
    gap = max(1, min(4, span // max(1, mx * 2))) if len(rows) >= mn * 2 else 1
    chosen = []
    per_scene = {}
    for r in rows_sorted:
        if len(chosen) >= mx:
            break
        if int(per_scene.get(r["scene"], 0)) >= 2:
            continue
        if any(abs(r["index"] - c["index"]) < gap for c in chosen):
            continue
        chosen.append(r)
        per_scene[r["scene"]] = int(per_scene.get(r["scene"], 0)) + 1
    # 간격 제한 때문에 10컷이 안 되면 점수 순으로 채운다(같은 장면은 최대 3컷).
    if len(chosen) < mn:
        have = {c["pos"] for c in chosen}
        for r in rows_sorted:
            if len(chosen) >= mn:
                break
            if r["pos"] in have:
                continue
            if int(per_scene.get(r["scene"], 0)) >= 3:
                continue
            chosen.append(r)
            have.add(r["pos"])
            per_scene[r["scene"]] = int(per_scene.get(r["scene"], 0)) + 1
    chosen.sort(key=lambda r: r["index"])
    return [{"index": r["index"], "score": r["score"], "text": r["_clean"]} for r in chosen[:mx]]


def is_fence_topic(topic=""):
    """v2.3.75 — 공사장 철판 가림막 결 주제인가(바람·태풍 묘사를 가림막 말로 쓸 때만)."""
    t = str(topic or "")
    return any(w in t for w in _AI_FENCE_TOPIC_WORDS)


def ai_visual_terms(text="", limit=4, topic=None):
    """한국어 장면 설명 → 영문 시각 묘사 조각(사물·메커니즘).

    v2.3.75 — topic 을 주면 가림막 전용 낱말(fence surface 등)을 다른 주제에서는 쓰지 않고,
    바람·태풍·강풍은 주제 피사체 기준의 일반 바람 묘사로 바꾼다.
    """
    t = str(text or "")
    out = []
    _fence = None if topic is None else is_fence_topic(topic)
    for ko, en in AI_VISUAL_TERMS:
        if ko == "레일" and "가이드 레일" in t:
            continue
        if ko == "가이드레일" and "가이드 레일" in t:
            continue
        if ko and ko in t:
            if _fence is False and ko in _AI_FENCE_ONLY_WORDS:
                continue
            _en = en
            if _fence is False and ko in _AI_FENCE_WIND_GENERIC:
                _en = _AI_FENCE_WIND_GENERIC[ko]
            if _en not in out:
                out.append(_en)
                if len(out) >= int(limit):
                    break
    return out


# ================================================================== v2.3.60 — 주제 앵커·딴주제 차단
# 성재님 2026-12-28 — rKXzPlhUKFo(높이 3m 공사장 철판 가림막) AI 설명 그림 28장 중 일부가
#   '지하 매설물·지하철·철골 건물 구조' 로 딴 주제 그림을 그렸다(selfQaPass=false).
#   원인: ai_prompt_for_cut 이 대사에서 낱말(지하·강철·파이프·아파트·바람)을 주워
#   "underground tunnel" · "steel beams" · "wind city" · "apartment building" 을 시켰고,
#   16장은 주제 없이 "the everyday urban mechanism described in the scene" 만 남겨 AI 가 아무 시설이나 그렸다.
# → 모든 AI 설명 그림 프롬프트 맨 앞에 **그 영상의 정확한 주제(제목 앞머리)** 를 못 박고,
#   주제에 없는 다른 시설(지하철·지하 배관·철골 건물·파이프라인·고층 빌딩)은 금지한다.
SUBJECT_KO_EN = (
    # v2.3.75 — 자동차 핵심 피사체 (승용차 편 앵커가 'a road' 하나뿐이던 문제 수리)
    ("승용차", "a modern passenger sedan car with four doors and a roof"),
    ("세단", "a four-door sedan car"),
    ("스포츠카", "a low wide sleek sports car with a long hood"),
    ("자동차", "a car"),
    ("차체", "a car body shell cutaway showing the roof, floor pan and chassis"),
    ("가림막", "a temporary steel construction hoarding fence made of flat metal panels on posts"),
    ("공사장", "a construction site"),
    ("철판", "a flat steel plate panel"),
    ("판넬", "flat metal fence panels"),
    ("울타리", "a fence"),
    ("엘리베이터", "an elevator car in a building shaft"),
    ("승강기", "an elevator car in a building shaft"),
    ("에스컬레이터", "an escalator mechanism"),
    ("변기", "a toilet bowl"),
    ("수도꼭지", "a water tap"),
    ("배수구", "a floor drain"),
    ("하수구", "a street drain grate"),
    ("맨홀", "a manhole cover"),
    ("현수교", "a suspension bridge"),
    ("교량", "a bridge"),
    ("터널", "a road tunnel"),
    ("지하철", "a subway train"),
    ("아파트", "an apartment building"),
    # v2.3.75 — 건축 주제 앵커 (초고층 빌딩 편이 가림막 바람 묘사로 앵커되던 문제 수리)
    ("초고층", "a very tall supertall skyscraper tower"),
    ("고층", "a tall high-rise building"),
    ("빌딩", "a modern high-rise office building"),
    ("마천루", "a supertall skyscraper tower"),
    ("건물", "a building"),
    ("건축", "a building structure"),
    ("주택", "a house"),
    ("한옥", "a traditional Korean hanok house"),
    ("아스팔트", "an asphalt road surface"),
    ("도로", "a road"),
    ("신호등", "a traffic light"),
    ("가로등", "a street lamp"),
    ("전봇대", "a utility pole"),
    ("송전탑", "a power transmission tower"),
    ("우산", "an umbrella"),
    ("자전거", "a bicycle"),
    ("주차장", "a parking garage"),
    ("자동문", "an automatic sliding door"),
    ("계단", "a staircase"),
    ("냉장고", "a refrigerator"),
    ("에어컨", "an air conditioner"),
    ("보일러", "a boiler"),
    ("정수기", "a water purifier"),
    ("세탁기", "a washing machine cutaway showing the outer tub and spin drum"),
    ("탈수", "a washing machine spinning at high speed with a shaking drum"),
    ("비계", "construction scaffolding"),
    ("크레인", "a construction crane"),
    ("방음벽", "a roadside noise barrier wall"),
    ("가드레일", "a road guardrail"),
    ("중앙분리대", "a road median barrier"),
    ("소화전", "a fire hydrant"),
    ("스프링클러", "a fire sprinkler head"),
    ("쓰레기통", "a trash bin"),
    ("횡단보도", "a pedestrian crossing"),
    ("등대", "a lighthouse"),
    ("댐", "a dam"),
    ("공항", "an airport runway"),
    ("기차", "a train"),
    ("철도", "railway tracks"),
)
# 딴 주제 그림으로 새는 영문 묘사 → 이 주제(제목)에 그 낱말이 있을 때만 허용한다.
# (대사에 스쳐 나온 '아파트 10층' · '강철' · '파이프' 같은 말로 지하철·철골·파이프라인을 그리지 않게)
_DRIFT_EN_KO = (
    ("subway", ("지하철",)),
    ("tunnel", ("터널", "지하")),
    ("underground", ("지하",)),
    ("pipeline", ("배관", "상수도", "하수", "수도", "파이프")),
    ("steel pipe", ("배관", "상수도", "하수", "수도", "파이프")),
    ("steel beam", ("철골", "강철", "기둥")),
    ("steel structure", ("철골", "강철", "기둥")),
    ("column", ("철골", "강철", "기둥")),
    ("high rise", ("고층", "빌딩", "마천루")),
    ("skyscraper", ("고층", "빌딩", "마천루")),
    ("apartment building", ("아파트",)),
    ("wind city", ()),                      # 뜻 없는 낱말조합 — 언제나 금지
    ("sewer", ("하수",)),
    ("water treatment", ("정수장", "하수처리")),
    ("reservoir", ("저수지", "댐")),
    ("underground parking", ("지하주차장",)),
)


def subject_phrase(topic=""):
    """v2.3.60 — 영상 제목·주제 → 정확한 주제 한 덩이 (제목 앞머리 · 쉼표/의문문 앞).

    예: '높이 3m 공사장 철판 가림막, 태풍이 불면 왜 종이처럼 안 쓰러질까?' → '높이 3m 공사장 철판 가림막'
    """
    t = re.sub(r"\s+", " ", str(topic or "")).strip()
    if not t:
        return ""
    head = re.split(r"[,，?？]|\s(?:왜|어떻게|정말|과연|무슨|얼마나)\s", t)[0].strip()
    if len(head) < 2:
        head = t
    return head[:48].strip(" ,.:;·-")


def subject_anchor_en(subject=""):
    """v2.3.60 — 주제 한 덩이 → 영문 묘사 (아는 낱말만 · 없으면 '').

    v2.3.75 — 이미 맞은 한국어 낱말은 다시 붙이지 않고, 가림막 전용 낱말·비건축 주제의
    건축물 낱말은 앵커에서도 뺀다(초고층 빌딩이 '가림막 바람'으로 앵커되던 문제).
    """
    s = str(subject or "")
    arch = is_architecture_topic(s)
    fence = is_fence_topic(s)
    out, seen = [], set()
    for ko, en in SUBJECT_KO_EN:
        if ko and ko in s and en not in out:
            out.append(en)
            seen.add(ko)
            if len(out) >= 3:
                break
    for ko, en in AI_VISUAL_TERMS:
        if len(out) >= 3:
            break
        if not ko or ko in seen or ko not in s:
            continue
        if not fence and ko in _AI_FENCE_ONLY_WORDS:
            continue
        _en = en
        if not fence and ko in _AI_FENCE_WIND_GENERIC:
            _en = _AI_FENCE_WIND_GENERIC[ko]
        if not arch and arch_terms_in(_en):
            continue
        if _en not in out:
            out.append(_en)
    return ", ".join(out)


def drift_terms_allowed(phrase="", subject=""):
    """v2.3.60 — 이 영문 묘사가 주제(제목)에 맞나. 딴 시설(지하철·배관·철골…)은 주제에 있을 때만.

    v2.3.75 — 비건축 주제면 건물·아파트·창틀·담장 같은 건축물 낱말도 버린다.
    """
    low = str(phrase or "").lower()
    subj = str(subject or "")
    for key, kos in _DRIFT_EN_KO:
        if key in low:
            if not kos:
                return False
            if not any(k in subj for k in kos):
                return False
    if not is_architecture_topic(subj) and arch_terms_in(low):
        return False
    return True


def ai_negative_for(topic=""):
    """v2.3.60 — 주제에 없는 딴 시설(지하철·지하 배관·고층 철골 건물)을 네거티브로 막는다.

    v2.3.75 — 주제가 건축이 아니면 건물·아파트·건축 모형·마천루도 네거티브에 넣는다.
    """
    subj = subject_phrase(topic)
    extra = []
    for kos, en in ((("지하철", "지하", "터널"),
                     "subway, subway tunnel, underground tunnel, underground utility pipes"),
                    (("배관", "상수도", "하수", "수도", "파이프"), "pipeline, plumbing pipes, sewer"),
                    (("고층", "빌딩", "마천루", "철골", "아파트"),
                     "high-rise steel building frame, skyscraper")):
        if not any(k in subj for k in kos):
            extra.append(en)
    if not is_architecture_topic(topic):
        extra.append(AI_BUILDING_NEGATIVE)
    if not extra:
        return AI_EXPLAIN_NEGATIVE
    return AI_EXPLAIN_NEGATIVE + ", " + ", ".join(extra) + ", unrelated facility, off-topic objects"


def ai_prompt_for_cut(text="", topic="", index=0, variant=0, shot=None):
    """v2.3.72 — 핵심 원리 컷 1개의 AI 그림 프롬프트 — 깔끔한 단면·작동, 글자 없는 16:9.

    맨 앞에 **영상 주제(Video subject)** 를 못 박고, 주제에 없는 딴 시설 묘사는 버린다.
    v2.3.72 — shot(앵글 dict·id·번호)을 주면 카메라 앵글·스케일을 그 컷 전용으로 강제한다
    (연속 컷 같은 구도 방지). shot 이 없으면 variant+index 로 앵글 풀을 돌려 정한다.
    """
    t = str(text or "")
    tp = str(topic or "")
    subj = subject_phrase(tp)
    arch = is_architecture_topic(tp) or is_architecture_topic(subj)
    anchor = subject_anchor_en(subj)

    def _ok(b):
        if not b or not drift_terms_allowed(b, subj):
            return False
        if not arch and arch_terms_in(b):
            return False
        return True

    bits = [b for b in ai_visual_terms(t, limit=4, topic=tp) if _ok(b)]
    if not bits:
        bits = [b for b in ai_visual_terms(tp, limit=3, topic=tp) if _ok(b)]
    if not bits:
        qs = topic_queries(t + " " + tp, limit=3)
        bits = ["a cutaway view of " + q for q in qs if q and _ok(q)]
    if not bits:
        if anchor:
            bits = ["a clear cutaway of " + anchor.split(",")[0].strip()]
        elif subj:
            bits = ["a clear cutaway view of the video subject"]
        else:
            bits = ["a clear cutaway view of the everyday urban mechanism described in the scene"]
    # 장면이 주제와 어떻게 이어지는지 한 조각 더 — 같은 편 안 스타일·맥락 유지
    t_bits = [b for b in ai_visual_terms(tp, limit=1, topic=tp) if _ok(b)]
    if t_bits and t_bits[0] not in bits:
        bits = bits[:3] + t_bits
    scene = "; ".join(bits)
    flow = ""
    if any(w in t for w in _AI_FLOW_WORDS):
        flow = ", simple colored directional arrows showing the force or flow, no labels"
    v = int(variant or 0) % len(AI_ANGLE_VARIANTS)
    # v2.3.72 — 앵글 결정: 인자로 받은 shot 우선, 없으면 variant+index 로 풀을 돌린다
    _shot = None
    if isinstance(shot, dict) and shot.get("en"):
        _shot = shot
    elif isinstance(shot, str) and shot.strip():
        _shot = ai_shot_by_id(shot)
    if _shot is None and shot is not None and not isinstance(shot, (dict, str)):
        try:
            _shot = ai_shot_for_order(int(shot))
        except Exception:
            _shot = None
    if _shot is None:
        _shot = AI_SHOT_ANGLES[(int(variant or 0) + int(index or 0)) % len(AI_SHOT_ANGLES)]
    # v2.3.75 — 건축 주제만 건축 문구, 비건축 주제는 건축 낱말 없는 문구 + '건물 금지' 명시
    if arch:
        style_prefix = AI_EXPLAIN_STYLE_PREFIX_ARCH
        style_tail = AI_EXPLAIN_STYLE_TAIL_ARCH
        shot_en = str(_shot.get("en") or "")
        rule = (" Stay strictly on this video subject; show only this subject and the scene's own mechanism — "
                "no other facility, no other structure, no other place.")
    else:
        style_prefix = AI_EXPLAIN_STYLE_PREFIX_PLAIN
        style_tail = AI_EXPLAIN_STYLE_TAIL_PLAIN
        shot_en = ai_shot_en_for(_shot, tp)
        rule = (" Stay strictly on this video subject; show only its own mechanism. "
                "NO BUILDING: no building, no apartment, no house, no architectural model, no skyscraper, "
                "no city skyline — no other facility, no other place.")
    shot_block = ("CAMERA SHOT (use exactly this angle and scale): %s — %s. "
                  % (str(_shot.get("id") or "").replace("_", " "), shot_en))
    subject_block = ""
    if subj:
        subject_block = "VIDEO SUBJECT (must be the main object in this image): '%s'" % subj
        if anchor:
            subject_block += " — " + anchor
        subject_block += ". "
    prompt = (style_prefix + subject_block + shot_block + "Scene: " + scene + flow + ", "
              + style_tail + AI_ANGLE_VARIANTS[v] + rule)
    prompt = re.sub(r"\s+", " ", prompt).strip()
    # v2.3.75 — 1400자 상한에 걸려 금지 문구(rule)·꼬리(no letters …)가 잘리지 않게 scene 을 먼저 줄인다
    if len(prompt) > 1400:
        over = len(prompt) - 1400
        short_scene = scene[:max(12, len(scene) - over - 1)].rstrip(" ,;")
        prompt = (style_prefix + subject_block + shot_block + "Scene: " + short_scene + flow + ", "
                  + style_tail + AI_ANGLE_VARIANTS[v] + rule)
        prompt = re.sub(r"\s+", " ", prompt).strip()
    return prompt[:1400]


# ================================================================== v2.3.54 — 유료 Nano Banana 3 핵심 설명 그림
# 성재님 2026-12-27 — 선택 카드 확정: "핵심 25~30장 AI 그림 · 편당 약 1,800~2,100원 (추천 · 가성비 최고)"
# · mode=health · preset=curiosity (알고보면 TV 일상·도시 원리) 에서만 · 기본은 꺼짐(0장)
# · explainImageEngine="nano3" 이면 paidExplainCount(기본 28 · 25~30) 만큼 대본 핵심 원리·단면·훅·장면 전환 컷을
#   gemini-nano-banana-3 (장당 $0.0504 ≈ 71원 · 집 PC의 유료 Gemini 키) 로 직접 그린다.
# · 한 편 최대 30장 하드 캡 (30 × $0.0504 ≈ $1.51 ≈ 2,117원) — 비용 폭주 방지.
PAID_EXPLAIN_SETTING = "explainImageEngine"
PAID_EXPLAIN_COUNT_SETTING = "paidExplainCount"
PAID_EXPLAIN_ENGINE = "nano3"
PAID_EXPLAIN_MODEL = "gemini-nano-banana-3"
PAID_EXPLAIN_MODEL_LABEL = "Nano Banana 3"
PAID_EXPLAIN_MIN = 25
PAID_EXPLAIN_TARGET = 28
PAID_EXPLAIN_MAX = 30           # 하드 캡 — 한 편 최대 30장
PAID_EXPLAIN_PER_USD = 0.0504   # 장당 (IMAGE_MODELS["nano3"]["per_image_usd"])
_PAID_EXPLAIN_ALIASES = ("nano3", "nano", "nano-banana-3", "nano_banana_3", "nanobanana3",
                         "nanobanana", "banana3", "gemini-nano-banana-3", "paid", "paid_nano3")


def paid_explain_engine(settings=None):
    """v2.3.54 — explainImageEngine 이 nano3 면 "nano3", 아니면 "" (기본 꺼짐 · 0원)."""
    if not isinstance(settings, dict):
        return ""
    v = str(settings.get(PAID_EXPLAIN_SETTING) or "").strip().lower()
    if not v:
        return ""
    if v in _PAID_EXPLAIN_ALIASES:
        return PAID_EXPLAIN_ENGINE
    return ""


def paid_explain_count(settings=None):
    """v2.3.54 — 유료 AI 설명 그림 장수 (기본 28 · 1~30 하드 캡). nano3 가 아니면 0."""
    if paid_explain_engine(settings) != PAID_EXPLAIN_ENGINE:
        return 0
    s = settings if isinstance(settings, dict) else {}
    raw = s.get(PAID_EXPLAIN_COUNT_SETTING)
    if raw is None or str(raw).strip() == "":
        return PAID_EXPLAIN_TARGET
    try:
        n = int(float(str(raw).strip()))
    except Exception:
        n = PAID_EXPLAIN_TARGET
    return max(1, min(PAID_EXPLAIN_MAX, n))


def paid_explain_won(count=None):
    """v2.3.54 — 유료 설명 그림 예상 금액(원) — 장당 $0.0504 · 환율 1,400원."""
    try:
        n = int(count if count is not None else PAID_EXPLAIN_TARGET)
    except Exception:
        n = PAID_EXPLAIN_TARGET
    usd = PAID_EXPLAIN_PER_USD * max(0, n)
    try:
        from . import cost as _cost
        return int(_cost.won(usd))
    except Exception:
        return int(round(usd * 1400))


# ================================================================== v2.3.57 — ⑥ 유료 그림 편당 예산 상한 가드
# 성재님 2026-12-27 — `"유료 그림 비용 상한 가드: 편당 예산(예: 2,000원) 넘으면 자동 차단"`
PAID_EXPLAIN_BUDGET_SETTING = "paidExplainBudgetWon"
PAID_EXPLAIN_BUDGET_DEFAULT = 2000


def paid_explain_budget(settings=None):
    """편당 유료 그림 예산(원) — 기본 2,000원."""
    s = settings if isinstance(settings, dict) else {}
    raw = s.get(PAID_EXPLAIN_BUDGET_SETTING)
    if raw is None or str(raw).strip() == "":
        return PAID_EXPLAIN_BUDGET_DEFAULT
    try:
        n = int(float(str(raw).strip()))
    except Exception:
        n = PAID_EXPLAIN_BUDGET_DEFAULT
    return max(0, n)


def paid_explain_plan(settings=None):
    """요청 장수 vs 편당 예산 상한(기본 2,000원) → 실제 허용 장수·차단 여부.

    반환: {requested, allowed, budgetWon, perWon, perUsd, estimatedWon, capped, blocked, line}
    """
    budget = paid_explain_budget(settings)
    per_usd = float(PAID_EXPLAIN_PER_USD)
    per_won = max(1, int(round(per_usd * 1400)))
    out = {"requested": 0, "allowed": 0, "budgetWon": int(budget), "perWon": per_won,
           "perUsd": per_usd, "estimatedWon": 0, "capped": False, "blocked": False,
           "line": ""}
    if paid_explain_engine(settings) != PAID_EXPLAIN_ENGINE:
        out["line"] = "유료 그림 꺼짐 (예산 0원 사용)"
        return out
    req = paid_explain_count(settings)
    allowed = 0
    if budget > 0:
        allowed = int(budget / (per_usd * 1400.0))
    allowed = max(0, min(req, allowed))
    est = int(round(allowed * per_usd * 1400.0))
    out.update({"requested": int(req), "allowed": int(allowed), "estimatedWon": est,
                "capped": allowed < req, "blocked": allowed <= 0})
    if out["blocked"]:
        out["line"] = "[유료 그림 예산 상한] 예산 %s원으로는 %s 1장(%s원)도 못 그려 차단합니다" \
                      % (format(int(budget), ","), PAID_EXPLAIN_MODEL_LABEL, format(per_won, ","))
    elif out["capped"]:
        out["line"] = "[유료 그림 예산 상한] 요청 %d장 → 예산 %s원 안 %d장만 허용 (예상 %s원)" \
                      % (req, format(int(budget), ","), allowed, format(est, ","))
    else:
        out["line"] = "유료 그림 예산 확인: %d장 × %s원 = 예상 %s원 / 예산 %s원" \
                      % (allowed, format(per_won, ","), format(est, ","), format(int(budget), ","))
    return out


def select_paid_explain_cuts(cuts, count=None):
    """v2.3.72 — 유료 Nano Banana 3 설명 그림 25~30컷 선별 (하드 캡 30) · 전 타임라인 균등 배분.

    성재님 2026-12-29 — ytsFIvWMPmk(`3m 공사장 철판 가림막`) 검수: 30장면 중 그림 18컷이
    앞→중반에 몰리고 뒤쪽 장면들이 통째로 빈 글자 카드가 됐다("뒤에는 글자만 나오면 어떡해?").
    → ① 첫 컷(훅) ② **장면 전 타임라인에 균등 배분**(그림 수 < 장면 수면 초반~중반~후반을
      고르게 고르고, **마지막 30% 구간은 최소 75% 장면**에 그림을 보장 · 마지막 장면 포함)
      ③ 장면 수 <= 그림 수면 장면마다 1장(1:1) ④ 남는 자리는 핵심 원리 점수 순(한 장면 최대 4컷).
    반환: [{"index": i, "score": s, "text": "..."}] — index 순.
    """
    try:
        want = int(count) if count is not None else PAID_EXPLAIN_TARGET
    except Exception:
        want = PAID_EXPLAIN_TARGET
    want = max(1, min(PAID_EXPLAIN_MAX, want))
    rows = []
    for pos, c in enumerate(list(cuts or [])):
        if isinstance(c, dict):
            text = str(c.get("text") or "")
            raw_idx = c.get("index", c.get("cut_no", c.get("seg", pos)))
            scene = c.get("scene", pos)
            part = c.get("part", 1)
        else:
            text = str(c or "")
            raw_idx = pos
            scene = pos
            part = 1
        try:
            idx = int(raw_idx)
        except Exception:
            idx = pos
        try:
            scn = int(scene)
        except Exception:
            scn = pos
        try:
            prt = int(part)
        except Exception:
            prt = 1
        rows.append({"index": idx, "pos": pos, "score": ai_cut_score(text), "text": text,
                     "scene": scn, "part": prt, "_clean": _clean(text, 140)})
    if not rows:
        return []
    rows.sort(key=lambda r: (r["index"], r["pos"]))
    by_scene = {}
    scene_order = []
    for r in rows:
        if r["scene"] not in by_scene:
            by_scene[r["scene"]] = []
            scene_order.append(r["scene"])
        by_scene[r["scene"]].append(r)
    n_sc = len(scene_order)

    def _best_in_scene(scn, force_first=False):
        cand = by_scene.get(scn) or []
        if not cand:
            return None
        if force_first or scn == scene_order[0]:
            # 훅(첫 컷)은 대본 첫 컷 그대로
            return cand[0]
        return sorted(cand, key=lambda r: (-r["score"], r["index"]))[0]

    chosen, have = [], set()

    def _take(r):
        if r is None or r["pos"] in have or len(chosen) >= want:
            return False
        chosen.append(r)
        have.add(r["pos"])
        return True

    def _spread(scn_list, n):
        """scn_list 에서 시간축을 고르게 n개 고른다(첫·마지막 포함)."""
        m = len(scn_list)
        if n <= 0 or m <= 0:
            return []
        if n >= m:
            return list(scn_list)
        if n == 1:
            return [scn_list[-1]]
        out = []
        for k in range(n):
            j = int(round(k * (m - 1) / float(n - 1)))
            j = max(0, min(m - 1, j))
            if j not in out:
                out.append(j)
        # 반올림 중복이 생기면 간격이 남는 자리로 채운다
        k = 0
        while len(out) < n and k < m:
            if k not in out:
                out.append(k)
            k += 1
        return [scn_list[j] for j in sorted(out[:n])]

    if want >= n_sc:
        # ② 장면 수 <= 그림 수: 모든 장면에 최소 1장 — 장면의 최고점 컷(첫 장면은 훅=첫 컷)
        for k, scn in enumerate(scene_order):
            _take(_best_in_scene(scn, force_first=(k == 0)))
        # ③ 남는 자리: 핵심 원리 점수 순 (한 장면 최대 4컷, 전환컷 우선 가점)
        firsts = {scn: by_scene[scn][0]["pos"] for scn in scene_order}
        rest = [r for r in rows if r["pos"] not in have]
        rest.sort(key=lambda r: (-r["score"], 0 if r["pos"] == firsts.get(r["scene"]) else 1,
                                 r["index"]))
        for r in rest:
            if len(chosen) >= want:
                break
            if sum(1 for c in chosen if c["scene"] == r["scene"]) >= 4:
                continue
            _take(r)
    else:
        # ② 그림 수 < 장면 수: 전 타임라인 균등 + 마지막 30% 구간 75% 이상 보장
        tail_start = int(math.floor(n_sc * 0.7))
        tail_scenes = scene_order[tail_start:] if tail_start < n_sc else []
        head_scenes = scene_order[:tail_start]
        n_tail_need = int(math.ceil(len(tail_scenes) * 0.75)) if tail_scenes else 0
        n_tail = min(want, max(1, n_tail_need)) if tail_scenes else 0
        if n_tail > len(tail_scenes):
            n_tail = len(tail_scenes)
        n_head = want - n_tail
        # 머리(앞 70%)에서 고를 수 있는 만큼만
        n_head = min(n_head, len(head_scenes))
        n_tail = min(want - n_head, len(tail_scenes))
        picks_scn = []
        for scn in _spread(tail_scenes, n_tail):
            picks_scn.append((scn, scn == scene_order[-1]))
        for scn in _spread(head_scenes, n_head):
            picks_scn.append((scn, scn == scene_order[0]))
        for scn, is_first_scene in picks_scn:
            _take(_best_in_scene(scn, force_first=is_first_scene))
        # ③ 아직 자리가 남으면(점수 0 인 장면 등) 점수 순으로 더 채운다
        if len(chosen) < want:
            rest = [r for r in rows if r["pos"] not in have]
            rest.sort(key=lambda r: (-r["score"], r["index"]))
            for r in rest:
                if len(chosen) >= want:
                    break
                if sum(1 for c in chosen if c["scene"] == r["scene"]) >= 4:
                    continue
                _take(r)
    chosen.sort(key=lambda r: r["index"])
    return [{"index": r["index"], "score": r["score"], "text": r["_clean"]} for r in chosen[:want]]


def pick_ai_explain_thumbnail(records, title="", topic="", log=None):
    """v2.3.54 — 유료 AI 설명 그림(25~30컷) 중 썸네일 배경 1장 — 훅(첫 컷)·단면 우선.

    후보는 rec["ai_explain"] == True 이고 파일이 있는 기록. 제목·주제 낱말이 들어간 컷,
    첫 컷(훅 · cut_no 1 / scene 0), 핵심 원리 점수가 높은 컷, 유료(nano3) 컷, 밝고 가로로 큰 그림 순.
    없으면 "" — 부르는 쪽이 기존 실사 썸네일 경로로 내려간다.
    """
    t_all = (str(title or "") + " " + str(topic or "")).strip()
    kws = []
    for ko, _en in AI_VISUAL_TERMS:
        if ko and ko in t_all and ko not in kws:
            kws.append(ko)
    for w in re.findall(r"[가-힣]{2,}", t_all):
        if w not in kws and len(w) <= 8:
            kws.append(w)
    kws = kws[:8]
    best = None
    for i, rec in enumerate(list(records or [])):
        rec = rec if isinstance(rec, dict) else {}
        if not rec.get("ai_explain"):
            continue
        path = str(rec.get("path") or rec.get("photo_path") or "")
        if not path or not os.path.isfile(path):
            continue
        text = str(rec.get("text") or "")
        hay = " ".join(str(rec.get(k) or "") for k in ("title", "query", "tags", "ai_prompt")).lower()
        hits = [k for k in kws if (k in text) or (k.lower() in hay)]
        score = 2.0 * min(4, len(hits))
        score += min(3.0, ai_cut_score(text) * 0.35)
        try:
            cut_no = int(rec.get("cut_no") or 0)
        except Exception:
            cut_no = 0
        try:
            scene = int(rec.get("scene") or 0)
        except Exception:
            scene = 0
        if cut_no == 1 or (scene == 0 and i == 0):
            score += 1.5                      # 훅 컷 우선
        score -= min(1.5, 0.08 * max(0, cut_no - 1))
        if rec.get("ai_paid") or str(rec.get("ai_engine") or "").lower().startswith("nano"):
            score += 0.8                      # 유료 Nano Banana 3 설명 그림 우선
        w, h, luma = _thumb_info(path)
        if w:
            score *= 1.4 if w > h else 0.6
            if luma and luma < 55:
                score -= 1.2
            elif luma >= 110:
                score += 0.3
        if best is None or score > best[0]:
            best = (score, path, rec, hits)
    if best is None:
        return ""
    if log:
        log("썸네일 배경: 핵심 원리 AI 설명 그림 중 주제 맞는 대표 1장(훅/단면) — %s (컷 %s · 핵심어 %s)"
            % (os.path.basename(best[1]), best[2].get("cut_no") or "?",
               ", ".join(best[3][:3]) or "-"))
    return best[1]


def ai_camera_for(index=0):
    """AI 설명 그림 컷의 부드러운 켄번즈 카메라 — 정지 화면처럼 보이지 않게 돌아가며 준다."""
    try:
        i = int(index or 0)
    except Exception:
        i = 0
    return AI_EXPLAIN_CAMERAS[i % len(AI_EXPLAIN_CAMERAS)]


# ================================================================== v2.3.56 — 주제 일관성 가드
# 성재님 2026-12-27 — r2 대본에 「지하철 터널·폭우·배수 펌프·상수도관 수압」 이 끼어들었다.
#   프롬프트의 '다음 편 예고' 예시를 AI 가 그대로 따라 장면을 만들었고, 글자수 보강도
#   원 주제와 무관한 주제를 붙이면 안 된다 → 대본·설계도에 **딴 주제 문장/장면**을 자동으로 걷어낸다.
FOREIGN_TOPIC_WORDS = (
    "지하철", "터널", "폭우", "배수관", "배수펌프", "배수 펌프", "배수", "상수도", "수도관", "수압",
    "물탱크", "하수구", "하수도", "하수처리", "하수", "맨홀", "변기", "물티슈", "염화칼슘", "제설",
    "현수교", "교각", "전봇대", "송전탑", "신호등", "가로등", "에스컬레이터", "지하주차장", "주차장",
    "쓰레기", "소각장", "매립지", "정수장", "우수관", "집수구", "중수도", "방음벽", "풍력", "발전소",
    "냉각탑", "에어컨", "보일러", "단열", "결로", "제습", "승강기", "엘리베이터",
)
_SENT_SPLIT = re.compile(r"(?<=[.!?。…])\s+")


def topic_sentences(text=""):
    """대본 덩어리 → 문장 목록."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return []
    return [s.strip() for s in _SENT_SPLIT.split(t) if s.strip()]


def foreign_topic_words(topic=""):
    """지금 주제(제목)에 없는 다른 주제 낱말 목록."""
    t = str(topic or "")
    out = []
    for w in FOREIGN_TOPIC_WORDS:
        if w in t:
            continue
        # 같은 것을 부르는 다른 말(엘리베이터=승강기)은 이 주제의 말로 본다
        if w in ("엘리베이터", "승강기") and ("엘리베이터" in t or "승강기" in t):
            continue
        out.append(w)
    return out


def foreign_topic_hits(text="", topic=""):
    """문장이 지금 주제와 무관한 다른 주제 낱말을 품었나 → 걸린 낱말 목록."""
    t = str(text or "")
    if not t:
        return []
    return [w for w in foreign_topic_words(topic) if w in t]


def foreign_sentences(scenes=None, topic=""):
    """scenes([{"text": ...}]) → 딴 주제 문장 목록 [{scene, sentence, word, text}]."""
    out = []
    for i, sc in enumerate(scenes or []):
        tx = str((sc or {}).get("text") if isinstance(sc, dict) else sc or "")
        for k, s in enumerate(topic_sentences(tx)):
            hits = foreign_topic_hits(s, topic)
            if hits:
                out.append({"scene": i + 1, "sentence": k + 1, "word": hits[0], "text": s[:120]})
    return out


def foreign_slides(slides=None, topic=""):
    """설계도 슬라이드 중 제목·검색어가 다른 주제인 것 → [{index, word, text}]."""
    out = []
    for i, sl in enumerate(slides or []):
        sl = sl if isinstance(sl, dict) else {}
        blob = " ".join(str(sl.get(k) or "") for k in ("title", "sub", "label", "big", "number", "query"))
        hits = foreign_topic_hits(blob, topic)
        if hits:
            out.append({"index": i, "word": hits[0], "text": blob[:120]})
    return out


def guard_topic_scenes(scenes=None, topic="", plan=None, min_chars=40, log=None):
    """대본에서 딴 주제 문장을 지운다 — 통째로 딴 주제인 장면은 장면째 빼낸다.

    · scenes(list, in-place 수정) 와 plan(scenes·board.slides) 의 같은 번호를 함께 뺀다.
    · 원 주제 문장이 남은 장면은 그 문장만으로 다시 쓴다(글자수가 min_chars 미만이면 장면째 뺀다).
    반환: {"removedSentences": n, "droppedScenes": [1-based...], "kept": n, "before": n, "after": n}
    """
    rows = scenes if isinstance(scenes, list) else []
    before = len(rows)
    removed_s = 0
    keep_idx, dropped = [], []
    for i, sc in enumerate(rows):
        tx = str((sc or {}).get("text") if isinstance(sc, dict) else sc or "")
        sents = topic_sentences(tx)
        kept = [s for s in sents if not foreign_topic_hits(s, topic)]
        removed_s += max(0, len(sents) - len(kept))
        new = " ".join(kept).strip()
        if kept and len(new) >= int(min_chars or 0):
            if isinstance(sc, dict):
                sc["text"] = new
            keep_idx.append(i)
        else:
            dropped.append(i + 1)
    if dropped:
        rows[:] = [rows[i] for i in keep_idx]
        if isinstance(plan, dict):
            psc = plan.get("scenes")
            if isinstance(psc, list) and len(psc) == before:
                psc[:] = [psc[i] for i in keep_idx]
            board = plan.get("board") if isinstance(plan.get("board"), dict) else None
            if board is not None:
                sls = board.get("slides")
                if isinstance(sls, list) and len(sls) == before:
                    sls[:] = [sls[i] for i in keep_idx]
    rep = {"removedSentences": int(removed_s), "droppedScenes": dropped,
           "kept": len(rows), "before": before, "after": len(rows)}
    if log and (removed_s or dropped):
        log("주제 일관성 가드: 딴 주제 문장 %d개 제거 · 장면 %d개 제외 (%s) → %d장면"
            % (removed_s, len(dropped), ", ".join(str(x) for x in dropped) or "-", len(rows)))
    return rep
