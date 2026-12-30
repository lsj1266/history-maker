# -*- coding: utf-8 -*-
"""v2.3.1 — 「🏃 스틱맨 비교·설명」 모드.

@wisdom_utube 류 비교·설명 영상의 화면을 **AI 그림 0%** 로 만든다.
 · 외부 AI 이미지 서버(Pollinations·Gemini·Hugging Face)를 전혀 부르지 않는다.
 · Pillow 로 2배 슈퍼샘플링(2160×3840 / 3840×2160) 후 LANCZOS 로 줄여
   선과 글씨가 100% 선명한 1080×1920(쇼츠 9:16) · 1920×1080(롱폼 16:9) 프레임을 그린다.
 · 장면당 생성 1초 미만 · 비용 0원 · 인터넷 없이도 동작한다.

화면 구성(대본이 만든 비교 장면 JSON → 프레임):
 · 상단 제목 → 좌/우(쇼츠는 위/아래) 2분할 카드
 · 카드마다 대비 컬러 배너(왼쪽·위 #E53935 빨강 / 오른쪽·아래 #1E88E5 파랑)
 · 굵은 검은 선 스틱맨 + 표정 6종(화남·웃음·지침·놀람·집중·성공) + 소품(땀방울·느낌표·돈다발·그래프…)
 · 카드 하단 수치 게이지 바(예: 스트레스 90% vs 여유 85%)
 · 가운데 VS 배지
하단 핵심 단어 자막(어두운 박스·흰 글씨·숫자 노란색)은 영상 단계에서 engine/subtitle.py 가 얹는다.

이 모듈은 순수 그리기·문자열만 둔다(서버·UI·네트워크 없이 시험 가능).
"""
import hashlib
import math
import os
import re

from .util import ensure_dir

MODE = "stickman"

# ---------------------------------------------------------------- 색·모양
RED = (229, 57, 53)          # #E53935 — 왼쪽(위) 카드
BLUE = (30, 136, 229)        # #1E88E5 — 오른쪽(아래) 카드
INK = (17, 17, 17)           # 스틱맨 선
BG = (255, 252, 244)         # 따뜻한 흰 바탕
CARD = (255, 255, 255)
TRACK = (232, 228, 216)      # 게이지 바탕
MUTED = (108, 103, 92)
YELLOW = (255, 214, 0)       # #FFD600
GREEN = (46, 125, 50)

SS = 2                        # 슈퍼샘플링 배수(2배로 그린 뒤 줄인다)
SIDE_COLOR = {"left": RED, "right": BLUE}
# v2.3.28 — 구독 전환 기준: 스틱맨/경제 모드도 매 편 같은 마스터 캐릭터 톤·브랜드 색감을 고정
BRAND_COLORS = {"left": RED, "right": BLUE, "ink": INK, "background": BG,
                "card": CARD, "accent": YELLOW, "good": GREEN}
MASTER_STICKMAN = ("굵은 검정 선의 둥근 머리 스틱맨 · 표정 6종(화남·웃음·지침·놀람·집중·성공) · "
                   "빨강(왼쪽/위) vs 파랑(오른쪽/아래) 카드 · 노랑 포인트 · 따뜻한 흰 바탕")


def brand_palette():
    """스틱맨 브랜드 색 — 매 편 같은 빨강/파랑 대비와 노랑 포인트."""
    return dict(BRAND_COLORS)

# 표정 6종 (+ 기본) — brief: 화남·웃음·지침·놀람·집중·성공
FACES = ("angry", "smile", "tired", "surprised", "focus", "success")
FACE_KO = {"angry": "화남", "smile": "웃음", "tired": "지침", "surprised": "놀람",
           "focus": "집중", "success": "성공", "neutral": "무표정"}
_FACE_SYNONYM = {
    "angry": ("angry", "anger", "mad", "rage", "화남", "화", "분노", "짜증", "성남", "열받"),
    "smile": ("smile", "happy", "laugh", "joy", "웃음", "미소", "행복", "여유", "즐거"),
    "tired": ("tired", "exhausted", "sad", "weary", "지침", "피곤", "지친", "한숨", "우울", "탈진"),
    "surprised": ("surprised", "shock", "shocked", "놀람", "충격", "깜짝", "헉"),
    "focus": ("focus", "focused", "concentrate", "집중", "몰입", "진지", "노력", "공부"),
    "success": ("success", "proud", "win", "victory", "성공", "승리", "뿌듯", "만세", "돈"),
}
# 소품 — brief 최소: 땀방울·느낌표·돈다발·그래프 화살표 (+ 시계·하트·물음표·전구)
PROPS = ("sweat", "exclaim", "money", "chart", "clock", "heart", "question", "bulb")
PROP_KO = {"sweat": "땀방울", "exclaim": "느낌표", "money": "돈다발", "chart": "그래프",
           "clock": "시계", "heart": "하트", "question": "물음표", "bulb": "전구"}
_PROP_SYNONYM = {
    "sweat": ("sweat", "drop", "땀", "땀방울", "식은땀"),
    "exclaim": ("exclaim", "exclamation", "!", "느낌표", "놀람표"),
    "money": ("money", "cash", "bill", "won", "돈", "돈다발", "지폐", "월급", "수익"),
    "chart": ("chart", "graph", "arrow", "up", "그래프", "화살표", "상승", "차트"),
    "clock": ("clock", "time", "watch", "시계", "시간"),
    "heart": ("heart", "love", "하트", "사랑", "마음"),
    "question": ("question", "?", "물음표", "의문"),
    "bulb": ("bulb", "idea", "light", "전구", "아이디어"),
}


def _hit(value, table, default):
    """영문·한글 낱말을 표정/소품 이름으로 바꾼다(부분 일치)."""
    v = str(value or "").strip().lower()
    if not v:
        return default
    if v in table:
        return v
    for key, words in _FACE_SYNONYM.items() if table is _FACE_SYNONYM else _PROP_SYNONYM.items():
        if any(w in v for w in words):
            return key
    return default


def face_of(value, default="neutral"):
    return _hit(value, _FACE_SYNONYM, default)


def prop_of(value, default=""):
    v = str(value or "").strip().lower()
    if not v:
        return default
    for key, words in _PROP_SYNONYM.items():
        if any(w == v or (len(w) > 1 and w in v) for w in words):
            return key
    return default


# ---------------------------------------------------------------- 프리셋
PRESETS = {
    "habit": {
        "label": "습관 비교 — 매일 화내는 사람 vs 웃어넘기는 사람, 10년 뒤",
        "desc": "같은 하루를 사는 두 사람을 나란히. 감정·시간·관계가 10년 뒤 어떻게 갈리는지",
        "leftLabel": "매일 화내는 사람", "rightLabel": "웃어넘기는 사람",
        "leftGaugeLabel": "스트레스", "rightGaugeLabel": "여유",
        "topicHints": ["매일 화내는 사람 vs 웃어넘기는 사람, 10년 뒤 차이",
                       "아침마다 10분 더 자는 사람 vs 10분 먼저 일어나는 사람",
                       "불평하는 사람 vs 해보는 사람, 1년 뒤"],
    },
    "money": {
        "label": "돈 관리 비교 — 월 300 벌어 다 쓰는 사람 vs 50만 원 모으는 사람",
        "desc": "같은 월급, 다른 통장. 1년·10년 뒤 남는 돈의 차이를 숫자로",
        "leftLabel": "다 쓰는 사람", "rightLabel": "모으는 사람",
        "leftGaugeLabel": "통장 잔고", "rightGaugeLabel": "모은 돈",
        "topicHints": ["월 300 벌어 다 쓰는 사람 vs 50만 원 모으는 사람",
                       "월급날 바로 지르는 사람 vs 하루 참는 사람, 1년 뒤",
                       "카드값 200만 원 vs 저축 100만 원, 10년 뒤"],
    },
    "boss": {
        "label": "사장 비교 — 무작정 일하는 사장 vs 시스템 굴리는 사장",
        "desc": "혼자 다 하는 사장과 구조를 만드는 사장. 매출은 같은데 남는 게 다른 이유",
        "leftLabel": "혼자 다 하는 사장", "rightLabel": "시스템 굴리는 사장",
        "leftGaugeLabel": "내 일하는 시간", "rightGaugeLabel": "가게가 벌어주는 돈",
        "topicHints": ["무작정 일하는 사장 vs 시스템 굴리는 사장",
                       "직원 뽑는 사장 vs 혼자 다 하는 사장, 3년 뒤",
                       "단골 장사 vs 광고 장사, 매출이 갈리는 이유"],
    },
    "asset": {
        "label": "주거 비교 — 월세 사는 사람 vs 집 사는 사람",
        "desc": "매달 나가는 돈과 쌓이는 자산. 10년 뒤 통장으로 비교",
        "leftLabel": "월세 사는 사람", "rightLabel": "집 사는 사람",
        "leftGaugeLabel": "나가는 돈", "rightGaugeLabel": "쌓인 자산",
        "topicHints": ["월세 vs 자가, 10년 뒤 통장 차이",
                       "전세 vs 매매, 지금 어느 쪽이 유리한가",
                       "월 80만 원 월세 vs 월 100만 원 대출 이자"],
    },
    # v2.3.23 — 경제·심리·생활 잡학 썰 확장 (역사 밖 주제도 같은 2분할 카드로)
    "economy": {
        "label": "경제 썰 — 월급 300 버는 사람 vs 버는족족 쓰는 사람, 10년 뒤",
        "desc": "물가·월급·부채·소비 습관처럼 누구나 겪는 경제 이야기를 숫자로 비교",
        "leftLabel": "버는족족 쓰는 사람", "rightLabel": "먼저 떼어 두는 사람",
        "leftGaugeLabel": "남은 돈", "rightGaugeLabel": "불어난 돈",
        "topicHints": ["월급 300 받아도 0원 남는 이유 — 고정비가 다 먹는다",
                       "금리 오르면 왜 다 같이 힘들까 — 대출 많은 사람 vs 예금 많은 사람",
                       "치킨값 2만 원의 진실 — 배달비·수수료·치킨값의 구조"],
    },
    "psychology": {
        "label": "심리 썰 — 돈을 못 모으는 뇌 vs 부자들의 소비 습관",
        "desc": "돈·소비·습관에 숨은 심리(현재편향·앵커링·매몰비용)를 두 사람 비교로",
        "leftLabel": "지금이 좋은 사람", "rightLabel": "미래를 보는 사람",
        "leftGaugeLabel": "만족도", "rightGaugeLabel": "미래 자산",
        "topicHints": ["월급쟁이가 돈 못 모으는 심리 — 지금이 더 좋은 뇌의 함정",
                       "부자들의 소비 습관 vs 가난한 사람의 소비 습관, 10년 뒤",
                       "세일을 보면 못 참는 이유 — 앵커링·희소성 심리 한 편"],
    },
    "life": {
        "label": "생활 잡학 썰 — 습관·시간·건강의 10년 뒤",
        "desc": "수면·아침·식사·여가 같은 생활 잡학을 두 사람의 하루로 비교",
        "leftLabel": "밤을 새는 사람", "rightLabel": "일찍 자는 사람",
        "leftGaugeLabel": "컨디션", "rightGaugeLabel": "컨디션",
        "topicHints": ["밤 12시 넘어 자는 사람 vs 11시에 자는 사람, 1년 뒤",
                       "커피때문에 하루가 시작되는 사람 vs 아침 식사로 시작하는 사람",
                       "미루는 사람 vs 5분 먼저 하는 사람 — 뇌가 편한 쪽은?"],
    },
}
PRESET_KEYS = tuple(PRESETS)
PRESET_LABEL = {k: v["label"] for k, v in PRESETS.items()}
DEFAULT_PRESET = "habit"


def normalize_preset(preset, default=DEFAULT_PRESET):
    p = str(preset or "").strip().lower()
    return p if p in PRESETS else (default if default in PRESETS else DEFAULT_PRESET)


def preset_label(preset):
    return PRESET_LABEL[normalize_preset(preset)]


def preset_topic_hints(preset):
    return list(PRESETS[normalize_preset(preset)]["topicHints"])


def compare_labels(plan=None, preset=""):
    """설계도에 적힌 두 사람 이름. 없으면 프리셋 기본값."""
    p = PRESETS[normalize_preset(preset)]
    plan = plan or {}
    left = str(plan.get("leftLabel") or plan.get("left_label") or "").strip()
    right = str(plan.get("rightLabel") or plan.get("right_label") or "").strip()
    return (left or p["leftLabel"], right or p["rightLabel"])


def gauge_labels(preset=""):
    p = PRESETS[normalize_preset(preset)]
    return p["leftGaugeLabel"], p["rightGaugeLabel"]


# ---------------------------------------------------------------- 장면 → 비교 카드
def _clip(text, n):
    t = re.sub(r"\s+", " ", str(text or "")).strip(" ,.;:·")
    if len(t) <= n:
        return t
    cut = t[:n]
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:·") or t[:n]


def _int_or(value, default):
    m = re.search(r"-?\d+(?:\.\d+)?", str(value if value is not None else ""))
    if not m:
        return default
    try:
        return int(round(float(m.group(0))))
    except Exception:
        return default


def clamp_value(value, default=70):
    """게이지 값 0~100. '90%'·'90'·'90점' 모두 받는다."""
    v = _int_or(value, default)
    return max(0, min(100, v))


def _side_of(scene, side, preset, defaults):
    """장면 dict 에서 한쪽 카드 정보를 최대한 관대하게 뽑는다.

    AI가 JSON을 조금 다르게 줘도(중첩 dict·다른 키·문자열) 화면이 비지 않게 한다.
    """
    raw = scene.get(side) if isinstance(scene.get(side), dict) else {}
    alt = scene.get("left" if side == "left" else "right") or {}
    if not isinstance(alt, dict):
        alt = {}
    merge = dict(alt)
    merge.update(raw)
    prefix = "left" if side == "left" else "right"
    cap = (merge.get("caption") or merge.get("desc") or merge.get("text")
           or scene.get(prefix + "Caption") or scene.get(prefix + "_caption")
           or scene.get(prefix + "Text") or "")
    face = (merge.get("face") or merge.get("expression") or merge.get("mood")
            or scene.get(prefix + "Face") or scene.get(prefix + "_face")
            or scene.get(prefix + "Expression") or "")
    prop = (merge.get("prop") or merge.get("icon") or merge.get("badge")
            or scene.get(prefix + "Prop") or scene.get(prefix + "_prop") or "")
    gauge = merge.get("gauge") if isinstance(merge.get("gauge"), dict) else {}
    glabel = (gauge.get("label") or merge.get("gaugeLabel") or merge.get("gauge_label")
              or scene.get(prefix + "GaugeLabel") or scene.get(prefix + "_gauge_label")
              or defaults[1])
    gvalue = (gauge.get("value") if gauge.get("value") is not None
              else (merge.get("gaugeValue") if merge.get("gaugeValue") is not None
                    else (scene.get(prefix + "GaugeValue") if scene.get(prefix + "GaugeValue") is not None
                          else scene.get(prefix + "_gauge_value"))))
    return {"label": defaults[0], "caption": _clip(cap, 40),
            "face": face_of(face, defaults[2]), "prop": prop_of(prop, ""),
            "gaugeLabel": _clip(glabel or defaults[1], 12),
            "gaugeValue": (-1 if gvalue in (None, "") else clamp_value(gvalue))}


def _hash_value(text, lo=55, hi=90):
    """게이지 값이 없을 때 쓰는 결정적 기본값(같은 장면이면 항상 같다)."""
    h = int(hashlib.sha1(str(text or "").encode("utf-8")).hexdigest()[:6], 16)
    return lo + h % max(1, (hi - lo + 1))


def scene_spec(scene, i=0, preset="", plan=None):
    """대본 장면 1개 → 화면 카드 1장(양쪽 카드 + 제목).

    AI가 left/right 를 비우면 장면 제목·검색어로 최소한의 카드를 채운다.
    """
    scene = scene if isinstance(scene, dict) else {}
    p = PRESETS[normalize_preset(preset)]
    left_label, right_label = compare_labels(plan, preset)
    gl, gr = gauge_labels(preset)
    head = _clip(scene.get("heading") or scene.get("title") or "장면 %d" % (i + 1), 24)
    left_defaults = (left_label, gl, "angry", "", 82)
    right_defaults = (right_label, gr, "smile", "", 74)
    left = _side_of(scene, "left", preset, left_defaults)
    right = _side_of(scene, "right", preset, right_defaults)
    if not left["caption"] and not right["caption"]:
        # 비교 정보가 아예 없으면 장면 제목을 양쪽에 나눠 넣는다 — 빈 카드 방지
        left["caption"] = _clip(scene.get("keyword_ko") or head, 24)
        right["caption"] = _clip(scene.get("keyword_en") or head, 24)
    if left["gaugeValue"] < 0 or right["gaugeValue"] < 0:
        # AI가 값을 안 줬다 → 장면 글에서 숫자를 찾고, 없으면 결정적 기본값
        nums = re.findall(r"(\d+)\s*%", str(scene))
        if left["gaugeValue"] < 0:
            left["gaugeValue"] = (clamp_value(nums[0]) if len(nums) >= 2
                                  else _hash_value(head + "L"))
        if right["gaugeValue"] < 0:
            right["gaugeValue"] = (clamp_value(nums[1]) if len(nums) >= 2
                                   else _hash_value(head + "R"))
    return {"no": i + 1, "heading": head, "leftLabel": left["label"],
            "rightLabel": right["label"], "left": left, "right": right,
            "banner": _clip(scene.get("banner") or head, 26)}


def scene_specs(scenes, preset="", plan=None):
    return [scene_spec(s, i, preset, plan) for i, s in enumerate(scenes or [])]


_COMPARE_KEYS = ("leftCaption", "rightCaption", "leftFace", "rightFace",
                 "leftProp", "rightProp", "leftGaugeLabel", "rightGaugeLabel",
                 "leftGaugeValue", "rightGaugeValue", "left", "right", "banner")


def plan_extra(scene):
    """AI 설계도 장면에서 비교 카드 정보만 그대로 넘긴다(대본·화면을 잇는 고리)."""
    scene = scene if isinstance(scene, dict) else {}
    return {k: scene[k] for k in _COMPARE_KEYS if k in scene}


def plan_labels(plan):
    left, right = compare_labels(plan, (plan or {}).get("preset") or "")
    return {"leftLabel": left, "rightLabel": right}


# 프리셋별 기본 비교 장면 — AI 설계도 JSON을 세 번 받지 못했을 때 쓰는 마지막 수단
FALLBACK_SCENES = {
    "habit": [
        ("아침 7시", "알람 다섯 번", "angry", "sweat", "스트레스", 92, "한 번에 일어남", "smile", "clock", "여유", 85),
        ("출근길", "앞차에 짜증", "angry", "exclaim", "스트레스", 90, "음악 틀고 출발", "smile", "heart", "기분", 78),
        ("회의 시간", "말투에 감정", "focus", "exclaim", "관계 점수", 35, "한 박자 쉬고 말함", "focus", "bulb", "관계 점수", 82),
        ("퇴근 뒤", "소파에 쓰러짐", "tired", "clock", "남은 기운", 20, "30분 산책", "smile", "chart", "남은 기운", 70),
        ("1년 뒤", "또 같은 하루", "tired", "question", "달라진 것", 15, "새 습관 하나", "success", "chart", "달라진 것", 75),
        ("10년 뒤", "관계도 지침", "tired", "heart", "남은 사람", 30, "웃으며 다음", "success", "money", "남은 사람", 88),
    ],
    "money": [
        ("월급날", "카드부터 긁음", "smile", "money", "통장 잔고", 20, "50만 원 먼저 이체", "focus", "money", "통장 잔고", 80),
        ("점심", "배달 2만 원", "smile", "money", "하루 지출", 85, "도시락 5천 원", "focus", "clock", "하루 지출", 30),
        ("충동구매", "장바구니 결제", "surprised", "money", "이번 달 지출", 90, "하루 뒤 다시 봄", "focus", "bulb", "이번 달 지출", 45),
        ("1년 뒤", "남은 돈 없음", "tired", "question", "모은 돈", 10, "600만 원", "success", "chart", "모은 돈", 72),
        ("10년 뒤", "월급만 늘었을 뿐", "tired", "sweat", "자산", 15, "종잣돈 생김", "success", "money", "자산", 85),
    ],
    "boss": [
        ("오전 9시", "혼자 주문 처리", "tired", "clock", "대표가 일한 시간", 90, "직원에게 배분", "focus", "chart", "대표가 일한 시간", 35),
        ("점심", "밥 먹으며 계산", "tired", "exclaim", "쉬는 시간", 10, "매뉴얼 점검", "focus", "bulb", "쉬는 시간", 70),
        ("매출", "손님 많아도 남는 돈 없음", "surprised", "money", "남는 돈", 25, "구조 바꿔 이익", "success", "chart", "남는 돈", 75),
        ("3년 뒤", "가게가 나를 부름", "tired", "question", "혼자 일한 날", 85, "가게가 돌아감", "success", "clock", "혼자 일한 날", 25),
    ],
    "asset": [
        ("매달 1일", "월세 80만 원", "tired", "money", "나가는 돈", 90, "대출 이자 60만 원", "focus", "money", "나가는 돈", 70),
        ("10년 뒤", "통장에 남는 것 없음", "tired", "question", "쌓인 자산", 10, "집값만큼 자산", "success", "chart", "쌓인 자산", 80),
        ("이사", "또 이사 준비", "tired", "exclaim", "안정감", 35, "그 집에 계속", "smile", "heart", "안정감", 75),
    ],
    # v2.3.23 — 경제·심리·생활 잡학 썰 폴백 장면
    "economy": [
        ("월급날", "통장에 들어오자마자 결제", "smile", "money", "남은 돈", 10, "월급의 20% 먼저 이체", "focus", "money", "남은 돈", 80),
        ("고정비", "구독·핸드폰·교통비", "surprised", "exclaim", "고정지출", 75, "고정비부터 다 점검", "focus", "chart", "고정지출", 45),
        ("충동소비", "오늘만 세일이라며 질러", "smile", "money", "이번 달 지출", 90, "72시간 규칙", "focus", "clock", "이번 달 지출", 30),
        ("금리", "대출 이자 오른다", "tired", "sweat", "이자 부담", 82, "비상금 6개월치", "focus", "money", "이자 부담", 25),
        ("1년 뒤", "남은 돈 0원", "tired", "question", "모은 돈", 15, "600만 원", "success", "chart", "모은 돈", 76),
    ],
    "psychology": [
        ("세일 화면", "장바구니 클릭", "smile", "money", "만족도", 85, "하루 뒤 다시 봄", "focus", "clock", "만족도", 60),
        ("월급날", "당장 좋은 것부터", "smile", "money", "모은 돈", 20, "자동이체 먼저", "focus", "chart", "모은 돈", 75),
        ("비교", "남이 산 것만 보임", "tired", "question", "행복감", 35, "내 지갑을 먼저 봄", "smile", "heart", "행복감", 78),
        ("매몰비용", "이미 쓴 돈에 얽매임", "focus", "clock", "낭비 시간", 65, "여기서 그만두기", "success", "bulb", "낭비 시간", 25),
        ("10년 뒤", "나이만 먹음", "tired", "question", "자산", 15, "습관이 남음", "success", "money", "자산", 85),
    ],
    "life": [
        ("밤 12시", "핸드폰 보다 잠", "tired", "clock", "컨디션", 35, "11시에 불 끔", "smile", "clock", "컨디션", 82),
        ("아침", "커피로 겨우 출발", "tired", "exclaim", "기운", 30, "물 한 잔·아침 식사", "focus", "bulb", "기운", 78),
        ("할 일", "5분만 미루고", "tired", "question", "한 일", 25, "먼저 5분만 함", "focus", "chart", "한 일", 80),
        ("1년 뒤", "수면 부족 누적", "tired", "sweat", "건강 점수", 40, "리듬이 잡힘", "success", "heart", "건강 점수", 84),
    ],
}


def fallback_plan(keyword, n_scenes, preset=""):
    """설계도가 계속 깨질 때: 프리셋 기본 비교 장면으로 영상이 빈 채 시작하지 않게 한다."""
    p = normalize_preset(preset)
    rows = FALLBACK_SCENES.get(p) or FALLBACK_SCENES[DEFAULT_PRESET]
    scenes = []
    for i in range(max(2, int(n_scenes or 2))):
        head, lc, lf, lp, lg, lv, rc, rf, rp, rg, rv = rows[i % len(rows)]
        scenes.append({"heading": head, "keyword_ko": head, "keyword_en": "",
                       "leftCaption": lc, "leftFace": lf, "leftProp": lp,
                       "leftGaugeLabel": lg, "leftGaugeValue": lv,
                       "rightCaption": rc, "rightFace": rf, "rightProp": rp,
                       "rightGaugeLabel": rg, "rightGaugeValue": rv})
    return {"title": str(keyword or "")[:40], "hook": "같은 조건인데 결과가 갈렸습니다. 무엇이 달랐을까요?",
            "scenes": scenes}


# ---------------------------------------------------------------- 레이아웃
WIDE = {"name": "wide", "size": (1920, 1080), "margin": 40, "gap": 40, "title_top": 30,
        "title_size": 58, "title_h": 150, "bottom_pad": 160, "banner_h": 96, "banner_size": 50,
        "banner_radius": 22, "cap_h": 128, "cap_size": 45, "cap_lines": 2,
        "gauge_h": 104, "gauge_size": 33, "bar_h": 40, "head_r": 70, "vs_r": 46,
        "card_radius": 30, "pad": 16}
SHORT = {"name": "short", "size": (1080, 1920), "margin": 26, "gap": 34, "title_top": 40,
         "title_size": 62, "title_h": 220, "bottom_pad": 230, "banner_h": 84, "banner_size": 44,
         "banner_radius": 20, "cap_h": 118, "cap_size": 44, "cap_lines": 2,
         "gauge_h": 96, "gauge_size": 31, "bar_h": 38, "head_r": 64, "vs_r": 42,
         "card_radius": 28, "pad": 12}


def layout_of(name):
    return SHORT if str(name).lower() in ("short", "vertical", "9:16", "shorts") else WIDE


def panel_boxes(L):
    """카드 두 장의 사각형 — 롱폼은 좌/우, 쇼츠는 위/아래."""
    w, h = L["size"]
    m, gap = L["margin"], L["gap"]
    top = L["title_h"]
    bottom = h - L["bottom_pad"]
    if L["name"] == "wide":
        pw = (w - m * 2 - gap) // 2
        return [(m, top, m + pw, bottom), (m + pw + gap, top, w - m, bottom)]
    ph = (bottom - top - gap) // 2
    return [(m, top, w - m, top + ph), (m, top + ph + gap, w - m, bottom)]


# ---------------------------------------------------------------- 글꼴
_FONT_CACHE = {}


def font_path():
    from . import thumbnail as thumb_mod
    return thumb_mod.find_font()


def _font(size, bold=False):
    """픽셀 크기(size) 글꼴. 굵은 글꼴이 없으면 획을 겹쳐 그려 굵게 만든다."""
    key = (int(size), bool(bold))
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    from PIL import ImageFont
    fp = font_path()
    if not fp:
        _FONT_CACHE[key] = None
        return None
    try:
        f = ImageFont.truetype(fp, int(size))
    except Exception:
        f = None
    _FONT_CACHE[key] = f
    return f


def _bold_stroke(bold):
    return 2 if bold else 0


def _text_w(d, text, font, bold=False):
    if font is None:
        return 0
    b = d.textbbox((0, 0), text, font=font, stroke_width=_bold_stroke(bold))
    return b[2] - b[0]


def _fit_font(d, text, max_w, max_size, min_size=18, bold=True):
    size = int(max_size)
    while size > min_size:
        f = _font(size, bold)
        if f is None:
            return None, 0
        if _text_w(d, text, f, bold) <= max_w:
            return f, size
        size -= 2
    f = _font(min_size, bold)
    return f, min_size


def _wrap(d, text, font, max_w, bold=True):
    """띄어쓰기 기준 줄바꿈. 한 단어가 너무 길면 글자로 자른다."""
    words = str(text or "").split()
    if not words:
        return []
    lines, cur = [], words[0]
    for wd in words[1:]:
        trial = cur + " " + wd
        if _text_w(d, trial, font, bold) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    lines.append(cur)
    return lines


def _draw_text_block(d, box, text, size, fill, bold=True, max_lines=2, align="center",
                     line_gap=1.14, min_size=16):
    """상자 안에 들어가는 만큼 글씨를 줄여 여러 줄로 그린다."""
    x0, y0, x1, y1 = box
    max_w = max(10, x1 - x0)
    max_h = max(10, y1 - y0)
    text = str(text or "").strip()
    if not text:
        return 0
    for s in range(int(size), int(min_size) - 1, -2):
        f = _font(s, bold)
        if f is None:
            return 0
        lines = _wrap(d, text, f, max_w, bold)
        if len(lines) > max_lines:
            continue
        asc, desc = f.getmetrics()
        lh = int((asc + desc) * line_gap)
        if lh * len(lines) <= max_h:
            break
    else:
        f = _font(max(int(min_size), 14), bold)
        lines = _wrap(d, text, f, max_w, bold)[:max_lines]
        if lines and _text_w(d, lines[-1], f, bold) > max_w:
            lines[-1] = lines[-1][:max(1, len(lines[-1]) - 1)] + "…"
        asc, desc = f.getmetrics()
        lh = int((asc + desc) * line_gap)
    total_h = lh * len(lines)
    y = y0 + max(0, (max_h - total_h) // 2)
    for ln in lines:
        tw = _text_w(d, ln, f, bold)
        if align == "center":
            x = x0 + (max_w - tw) // 2
        else:
            x = x0
        d.text((x, y), ln, font=f, fill=fill, stroke_width=_bold_stroke(bold),
               stroke_fill=fill)
        y += lh
    return total_h


# ---------------------------------------------------------------- 스틱맨
# 각도: 0=아래, 90=오른쪽, 180=위 (화면 좌표)
_POSES = {
    "angry": {"arms": [(-58, -152), (58, 152)], "legs": [(-14, -8), (14, 8)], "slump": 0},
    "smile": {"arms": [(-16, -8), (52, 148)], "legs": [(-13, -6), (13, 6)], "slump": 0},
    "tired": {"arms": [(-32, -10), (32, 10)], "legs": [(-17, -3), (17, 3)], "slump": 12},
    "surprised": {"arms": [(-118, -158), (118, 158)], "legs": [(-16, -10), (16, 10)], "slump": -4},
    "focus": {"arms": [(-10, -6), (86, 96)], "legs": [(-15, -9), (15, 9)], "slump": 2},
    "success": {"arms": [(-124, -160), (124, 160)], "legs": [(-15, -9), (15, 9)], "slump": -6},
    "neutral": {"arms": [(-13, -7), (13, 7)], "legs": [(-12, -6), (12, 6)], "slump": 0},
}


# 팔을 머리 위로 드는 표정은 머리 위 공간을 더 써야 배너에 손이 묻히지 않는다(단위: r)
LIFT = {"surprised": 1.65, "success": 1.65}


def _pt(x, y, ang, ln):
    a = math.radians(ang)
    return (x + math.sin(a) * ln, y + math.cos(a) * ln)


def _line(d, p0, p1, width, fill=INK):
    d.line([p0, p1], fill=fill, width=int(width))
    r = width / 2.0
    for p in (p0, p1):
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=fill)


def draw_stickman(d, cx, head_cy, r, face="neutral", prop="", ink=INK):
    """스틱맨 한 명 — 머리·몸통·두 팔·두 다리 + 표정 + 소품.

    r: 머리 반지름. 모든 굵기는 r 에 비례해 쇼츠·롱폼 어디서나 같은 비율로 보인다.
    """
    face = face if face in _POSES else "neutral"
    pose = _POSES[face]
    lw = max(4, int(r * 0.19))
    cx = float(cx)
    head_cy = float(head_cy) + pose["slump"] * 0.4
    # 몸통
    neck = (cx, head_cy + r)
    hip = (cx, neck[1] + r * 2.35)
    # 머리
    d.ellipse([cx - r, head_cy - r, cx + r, head_cy + r], fill=CARD, outline=ink, width=lw)
    # 다리
    for ang1, ang2 in pose["legs"]:
        knee = _pt(hip[0], hip[1], ang1, r * 1.28)
        foot = _pt(knee[0], knee[1], ang2, r * 1.28)
        _line(d, hip, knee, lw, ink)
        _line(d, knee, foot, lw, ink)
    # 몸통
    _line(d, neck, hip, lw, ink)
    # 팔
    shoulder = (neck[0], neck[1] + r * 0.28)
    for ang1, ang2 in pose["arms"]:
        elbow = _pt(shoulder[0], shoulder[1], ang1, r * 1.15)
        hand = _pt(elbow[0], elbow[1], ang2, r * 1.08)
        _line(d, shoulder, elbow, lw, ink)
        _line(d, elbow, hand, lw, ink)
        hr = r * 0.20
        d.ellipse([hand[0] - hr, hand[1] - hr, hand[0] + hr, hand[1] + hr], fill=ink)
    draw_face(d, cx, head_cy, r, face)
    if prop:
        draw_prop(d, cx + r * 2.15, head_cy - r * 0.08, r * 0.82, prop)


def draw_face(d, cx, cy, r, face):
    """눈·눈썹·입으로 표정 6종을 그린다."""
    lw = max(3, int(r * 0.10))
    ex = r * 0.40
    ey = cy - r * 0.12
    dot = max(2.5, r * 0.085)
    mouth_y = cy + r * 0.46

    def eyes_dots():
        for sx in (-1, 1):
            d.ellipse([cx + sx * ex - dot, ey - dot, cx + sx * ex + dot, ey + dot], fill=INK)

    def brow(slope, lift=0.0):
        for sx in (-1, 1):
            x0 = cx + sx * (ex + r * 0.20)
            x1 = cx + sx * (ex - r * 0.16)
            y0 = ey - r * 0.34 - lift
            y1 = ey - r * 0.34 + slope
            d.line([(x0, y0), (x1, y1)], fill=INK, width=lw)

    def arc_mouth(up=True, w=0.46, h=0.30):
        box = [cx - r * w, mouth_y - r * h, cx + r * w, mouth_y + r * h]
        if up:
            d.arc(box, 20, 160, fill=INK, width=lw)
        else:
            d.arc(box, 200, 340, fill=INK, width=lw)

    if face == "smile":
        eyes_dots()
        arc_mouth(up=True)
    elif face == "angry":
        brow(-r * 0.16)                    # 안쪽이 내려간 눈썹
        eyes_dots()
        arc_mouth(up=False, w=0.34, h=0.18)
        # 성난 표시(이마 오른쪽의 짧은 핏대) — 배너 위로 나가면 빨강에 묻혀 안 보인다
        bx, by = cx + r * 0.52, cy - r * 0.52
        for a, b in (((-1, -0.16), (0.16, 1)), ((-0.16, -1), (1, 0.16))):
            d.line([(bx + a[0] * r * 0.16, by + a[1] * r * 0.16),
                    (bx + b[0] * r * 0.16, by + b[1] * r * 0.16)], fill=RED, width=lw)
    elif face == "tired":
        brow(-r * 0.04)
        for sx in (-1, 1):                 # 반쯤 감긴 눈
            d.line([(cx + sx * ex - dot * 1.3, ey), (cx + sx * ex + dot * 1.3, ey + r * 0.04)],
                   fill=INK, width=lw)
        d.line([(cx - r * 0.22, mouth_y), (cx + r * 0.22, mouth_y)], fill=INK, width=lw)
    elif face == "surprised":
        brow(-r * 0.02, lift=r * 0.16)
        for sx in (-1, 1):
            d.ellipse([cx + sx * ex - dot * 1.5, ey - dot * 1.5,
                       cx + sx * ex + dot * 1.5, ey + dot * 1.5], outline=INK, width=lw)
        d.ellipse([cx - r * 0.12, mouth_y - r * 0.14, cx + r * 0.12, mouth_y + r * 0.20],
                  outline=INK, width=lw)
    elif face == "focus":
        brow(r * 0.10)
        eyes_dots()
        d.line([(cx - r * 0.24, mouth_y), (cx + r * 0.24, mouth_y)], fill=INK, width=lw)
        d.line([(cx - r * 0.06, mouth_y), (cx - r * 0.06, mouth_y + r * 0.14)], fill=INK, width=lw)
    elif face == "success":
        # 감은 눈(웃는 눈) + 크게 웃는 입
        for sx in (-1, 1):
            d.arc([cx + sx * ex - r * 0.16, ey - r * 0.12, cx + sx * ex + r * 0.16, ey + r * 0.14],
                  200, 340, fill=INK, width=lw)
        arc_mouth(up=True, w=0.40, h=0.26)
    else:
        eyes_dots()
        d.line([(cx - r * 0.20, mouth_y), (cx + r * 0.20, mouth_y)], fill=INK, width=lw)


def draw_prop(d, x, y, r, prop):
    """소품 아이콘 — 땀방울·느낌표·돈다발·그래프 화살표·시계·하트·물음표·전구."""
    lw = max(3, int(r * 0.16))
    if prop == "sweat":
        d.ellipse([x - r * 0.42, y - r * 0.18, x + r * 0.42, y + r * 0.72], fill=(79, 163, 224))
        d.polygon([(x, y - r * 0.85), (x + r * 0.34, y + r * 0.10), (x - r * 0.34, y + r * 0.10)],
                  fill=(79, 163, 224))
    elif prop == "exclaim":
        d.rounded_rectangle([x - r * 0.16, y - r * 0.90, x + r * 0.16, y + r * 0.28],
                            radius=int(r * 0.14), fill=RED)
        d.ellipse([x - r * 0.17, y + r * 0.46, x + r * 0.17, y + r * 0.80], fill=RED)
    elif prop == "money":
        for k in range(3):
            oy = y + r * (0.20 * k) - r * 0.35
            d.rounded_rectangle([x - r * 0.85, oy - r * 0.34, x + r * 0.85, oy + r * 0.34],
                                radius=int(r * 0.10), fill=(233, 245, 233), outline=GREEN, width=lw)
        d.text((x - r * 0.30, y - r * 0.30), "₩", fill=GREEN, font=_font(int(r * 0.85), True))
    elif prop == "chart":
        pts = [(x - r * 0.85, y + r * 0.70), (x - r * 0.28, y + r * 0.12),
               (x + r * 0.10, y + r * 0.36), (x + r * 0.80, y - r * 0.55)]
        d.line(pts, fill=GREEN, width=lw, joint="curve")
        d.polygon([(x + r * 0.86, y - r * 0.86), (x + r * 0.30, y - r * 0.62),
                   (x + r * 0.72, y - r * 0.22)], fill=GREEN)
    elif prop == "clock":
        d.ellipse([x - r * 0.75, y - r * 0.75, x + r * 0.75, y + r * 0.75], outline=INK, width=lw)
        d.line([(x, y), (x, y - r * 0.48)], fill=INK, width=lw)
        d.line([(x, y), (x + r * 0.36, y + r * 0.18)], fill=INK, width=lw)
    elif prop == "heart":
        d.ellipse([x - r * 0.72, y - r * 0.62, x - r * 0.02, y + r * 0.18], fill=RED)
        d.ellipse([x + r * 0.02, y - r * 0.62, x + r * 0.72, y + r * 0.18], fill=RED)
        d.polygon([(x - r * 0.70, y - r * 0.02), (x + r * 0.70, y - r * 0.02), (x, y + r * 0.78)],
                  fill=RED)
    elif prop == "question":
        f = _font(int(r * 1.25), True)
        if f is not None:
            d.text((x - r * 0.36, y - r * 0.95), "?", fill=(245, 145, 20), font=f,
                   stroke_width=2, stroke_fill=(245, 145, 20))
    elif prop == "bulb":
        d.ellipse([x - r * 0.55, y - r * 0.78, x + r * 0.55, y + r * 0.34], fill=YELLOW,
                  outline=(214, 168, 0), width=max(2, lw // 2))
        d.rectangle([x - r * 0.22, y + r * 0.30, x + r * 0.22, y + r * 0.60], fill=(150, 140, 120))
        for ang in (-40, -20, 0, 20, 40):
            a = math.radians(ang - 90)
            d.line([(x + math.cos(a) * r * 0.75, y + math.sin(a) * r * 0.75),
                    (x + math.cos(a) * r * 1.02, y + math.sin(a) * r * 1.02)],
                   fill=(214, 168, 0), width=max(2, lw // 2))


# ---------------------------------------------------------------- 카드·프레임
def draw_gauge(d, box, color, label, value):
    """카드 하단 수치 게이지 — 이름·퍼센트·막대."""
    x0, y0, x1, y1 = box
    pct = clamp_value(value)
    w = x1 - x0
    size = max(18, int((y1 - y0) * 0.30))
    lf, _ = _fit_font(d, label, w * 0.62, size, 14, True)
    if lf is not None:
        d.text((x0, y0), label, font=lf, fill=INK, stroke_width=_bold_stroke(True),
               stroke_fill=INK)
    vf, _ = _fit_font(d, "%d%%" % pct, w * 0.34, size + 4, 14, True)
    if vf is not None:
        tw = _text_w(d, "%d%%" % pct, vf, True)
        d.text((x1 - tw, y0), "%d%%" % pct, font=vf, fill=color,
               stroke_width=_bold_stroke(True), stroke_fill=color)
    bar_y0 = y0 + int(size * 1.55)
    bar_h = max(12, y1 - bar_y0)
    r = bar_h // 2
    d.rounded_rectangle([x0, bar_y0, x1, bar_y0 + bar_h], radius=r, fill=TRACK)
    fw = int((x1 - x0) * pct / 100.0)
    if fw > bar_h:
        d.rounded_rectangle([x0, bar_y0, x0 + fw, bar_y0 + bar_h], radius=r, fill=color)
    elif fw > 0:
        d.rounded_rectangle([x0, bar_y0, x0 + max(bar_h, fw), bar_y0 + bar_h], radius=r, fill=color)


def draw_card(d, box, side, spec, L):
    """2분할 카드 한 장 — 배너·스틱맨·설명·게이지."""
    x0, y0, x1, y1 = box
    color = SIDE_COLOR[side]
    pad = L["pad"]
    # 카드 바탕 + 얇은 테두리
    d.rounded_rectangle([x0, y0, x1, y1], radius=L["card_radius"], fill=CARD,
                        outline=(232, 226, 212), width=3)
    # 컬러 배너
    bh = L["banner_h"]
    d.rounded_rectangle([x0 + pad, y0 + pad, x1 - pad, y0 + pad + bh],
                        radius=L["banner_radius"], fill=color)
    _draw_text_block(d, (x0 + pad + 12, y0 + pad + 4, x1 - pad - 12, y0 + pad + bh - 4),
                     spec["label"], L["banner_size"], (255, 255, 255), True, 1, "center", 1.0, 20)
    # 게이지 (맨 아래)
    gh = L["gauge_h"]
    gy1 = y1 - pad - 6
    gy0 = gy1 - gh
    draw_gauge(d, (x0 + pad + 14, gy0, x1 - pad - 14, gy1), color,
               spec["gaugeLabel"], spec["gaugeValue"])
    # 설명 (게이지 위)
    ch = L["cap_h"]
    cy1 = gy0 - 6
    cy0 = cy1 - ch
    _draw_text_block(d, (x0 + pad + 16, cy0, x1 - pad - 16, cy1), spec["caption"], L["cap_size"],
                     INK, True, L["cap_lines"], "center", 1.16, 18)
    # 스틱맨 (배너와 설명 사이) — 머리 2r + 몸통 2.35r + 다리 2.56r ≈ 6.9r 이 상자 안에 들어가게
    fy0 = y0 + pad + bh + 10
    fy1 = max(fy0 + 40, cy0 - 6)
    lift = LIFT.get(spec.get("face") or "", 0.0)
    r = min(L["head_r"], (fy1 - fy0) / (6.95 + lift))
    r = max(20, r)
    head_cy = fy0 + lift * r + r + max(0.0, (fy1 - fy0) - r * (6.9 + lift)) * 0.35
    draw_stickman(d, (x0 + x1) / 2.0, head_cy, r, spec["face"], spec["prop"])


def draw_vs(d, cx, cy, r):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=CARD, outline=INK, width=max(4, int(r * 0.12)))
    f = _font(int(r * 0.92), True)
    if f is not None:
        tw = _text_w(d, "VS", f, True)
        d.text((cx - tw / 2.0, cy - r * 0.62), "VS", font=f, fill=INK,
               stroke_width=2, stroke_fill=INK)


def draw_title(d, L, text):
    """프레임 위 제목 + 노란 밑줄."""
    w = L["size"][0]
    m = L["margin"]
    box = (m, L["title_top"], w - m, L["title_h"] - 14)
    used = _draw_text_block(d, box, text, L["title_size"], INK, True,
                            2 if L["name"] == "short" else 1, "center", 1.12, 26)
    if used:
        f = _font(max(20, int(L["title_size"] * 0.5)), True)
        line_w = min(int((w - m * 2) * 0.72), max(220, int(w * 0.22)))
        ly = L["title_h"] - 22
        d.rounded_rectangle([(w - line_w) // 2, ly, (w + line_w) // 2, ly + 9],
                            radius=4, fill=YELLOW)


def render_frame(spec, path, layout="wide", title=""):
    """비교 장면 1개 → PNG 프레임(2배로 그린 뒤 줄여 100% 선명하게)."""
    from PIL import Image, ImageDraw
    L = layout_of(layout)
    w, h = L["size"]
    im = Image.new("RGB", (w * SS, h * SS), BG)
    d = ImageDraw.Draw(im)
    big = dict(L)
    big["size"] = (w * SS, h * SS)
    for key in ("margin", "gap", "title_top", "title_h", "bottom_pad", "banner_h", "banner_size",
                "banner_radius", "cap_h", "cap_size", "gauge_h", "gauge_size", "bar_h", "head_r",
                "vs_r", "card_radius", "pad", "title_size"):
        big[key] = int(L[key] * SS)
    boxes = panel_boxes(big)
    if title:
        draw_title(d, big, title)
    draw_card(d, boxes[0], "left", spec["left"] if "left" in spec else spec, big)
    draw_card(d, boxes[1], "right", spec["right"], big)
    # 가운데 VS 배지
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = boxes
    if L["name"] == "wide":
        cx, cy = (ax1 + bx0) // 2, (ay0 + ay1) // 2
    else:
        cx, cy = (ax0 + ax1) // 2, (ay1 + by0) // 2
    draw_vs(d, cx, cy, big["vs_r"])
    im = im.resize((w, h), Image.LANCZOS)
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    im.save(path, "PNG")
    return path


def render_pair(spec, wide_path, short_path, title=""):
    """롱폼(좌우) + 쇼츠(상하) 프레임 한 쌍."""
    render_frame(spec, wide_path, "wide", title)
    render_frame(spec, short_path, "short", title)
    return wide_path, short_path


# ---------------------------------------------------------------- 파이프라인용
def build_image_plan(scenes, workdir, log=print, progress=None, should_stop=None,
                     plan=None, preset=""):
    """장면 목록 → 스틱맨 프레임(롱폼·쇼츠) 목록.

    돌려주는 모양은 engine/images.build_image_plan 과 같다:
      [{"path": 롱폼 PNG, "vertical": 쇼츠 PNG, "source": "stickman", ...}]
    """
    img_dir = ensure_dir(os.path.join(workdir, "images"))
    v_dir = ensure_dir(os.path.join(workdir, "images_세로"))
    plan = plan if isinstance(plan, dict) else {}
    preset = preset or plan.get("preset") or DEFAULT_PRESET
    title = _clip(plan.get("title") or "", 34)
    specs = scene_specs(scenes, preset, plan)
    out = []
    total = max(1, len(specs))
    for i, spec in enumerate(specs):
        if should_stop and should_stop():
            log("정지 요청 — 스틱맨 장면 %d/%d에서 멈춥니다" % (i, total))
            break
        wide = os.path.join(img_dir, "scene_%03d.png" % (i + 1))
        short = os.path.join(v_dir, "scene_%03d.png" % (i + 1))
        try:
            render_pair(spec, wide, short, title)
        except Exception as ex:
            log("스틱맨 장면 %d 그리기 실패: %s" % (i + 1, str(ex)[:120]))
            continue
        out.append({"path": wide, "vertical": short, "source": "stickman",
                    "credit": "스틱맨 직접 렌더링 (Pillow · 0원)", "license": "자체 제작",
                    "title": "스틱맨 비교 %d" % (i + 1), "page": ""})
        if progress:
            progress((i + 1) * 100.0 / total, "스틱맨 장면 %d/%d" % (i + 1, total))
    if out:
        log("스틱맨 비교 장면 %d장 완성 (0원 · AI 그림 0%%)" % len(out))
    return out


def vertical_plan(scene_images, durations, max_sec=34.0):
    """앞에서부터 max_sec 안에 들어가는 장면들로 세로 쇼츠 계획을 만든다.

    쇼츠는 비교의 '훅'을 그대로 쓰는 게 이 장르의 정석이라 첫 장면부터 자른다.
    """
    plan, total = [], 0.0
    for im, dur in zip(scene_images or [], durations or []):
        d = max(0.5, float(dur or 0.0))
        if plan and total + d > max_sec:
            break
        plan.append({"image": im.get("vertical") or im.get("path"), "duration": round(d, 3)})
        total += d
        if total >= max_sec:
            break
    return plan


def shorts_seconds(scene_plan):
    return round(sum(max(0.0, float(s.get("duration") or 0.0)) - 0.8 * (len(scene_plan) - 1)
                     for s in scene_plan), 2) if scene_plan else 0.0


# ================================================================== v2.3.77 — 쇼츠 기본 비주얼: 2D 졸라맨(0원 벡터 · 9:16)
# 성재님 11:08 "앞으로 쇼츠는 그 2D 졸라맨 나오는 거 있지, 그걸로 기본으로 갈 거야."
SHORTS_VISUAL_DEFAULT = "stickman"
SHORTS_BGM_BPM = 96
SHORTS_VISUAL_CHOICES = ("stickman", "card", "crop", "health")


def shorts_visual_default(settings=None):
    """쇼츠 비주얼 기본값 — 'stickman'(2D 졸라맨 · 0원 벡터).

    settings.shortsVisual 로 바꿀 수 있다(기존 옵션 card · crop · health 등 그대로 유지).
    """
    s = settings if isinstance(settings, dict) else {}
    v = str(s.get("shortsVisual") or "").strip().lower()
    return v or SHORTS_VISUAL_DEFAULT


def render_shorts_frame(text, path, title="", index=0, w=1080, h=1920):
    """v2.3.77 — 본편 대사 1문장 → 9:16 2D 졸라맨 프레임 1장(0원 벡터 · 기존 stickman 그리기 재사용).

    · 위: 후킹 제목(draw_title)  · 가운데 흰 카드: 칼라 배너(대사 핵심 구절) + 졸라맨 1명
    · 카드·졸라맨은 화면 위 54.5% 안에서 끝난다 → 그 아래는 큰 자막(≤62%)·유튜브 쇼츠 UI(65%+).
    """
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w * SS, h * SS), BG)
    d = ImageDraw.Draw(im)
    big = dict(SHORT)
    big["size"] = (w * SS, h * SS)
    for key in ("margin", "gap", "title_top", "title_h", "bottom_pad", "banner_h", "banner_size",
                "banner_radius", "cap_h", "cap_size", "gauge_h", "gauge_size", "bar_h", "head_r",
                "vs_r", "card_radius", "pad", "title_size"):
        big[key] = int(SHORT[key] * SS)
    ttl = _clip(title or "", 34)
    if ttl:
        draw_title(d, big, ttl)
    y0 = big["title_h"] + 16
    y1 = int(h * SS * 0.545)                      # 1080×1920 → 1046 · 자막(≈1068~1188) 위 · 겹침 0
    x0, x1 = big["margin"], w * SS - big["margin"]
    color = [RED, BLUE, GREEN, (230, 120, 20)][int(index) % 4]
    d.rounded_rectangle([x0, y0, x1, y1], radius=big["card_radius"], fill=CARD,
                        outline=(232, 226, 212), width=max(3, int(2 * SS)))
    phrase = _clip(re.sub(r"\s+", " ", str(text or "")).strip(), 26)
    bh = big["banner_h"]
    d.rounded_rectangle([x0 + big["pad"], y0 + big["pad"], x1 - big["pad"], y0 + big["pad"] + bh],
                        radius=big["banner_radius"], fill=color)
    _draw_text_block(d, (x0 + big["pad"] + 12, y0 + big["pad"] + 4, x1 - big["pad"] - 12,
                         y0 + big["pad"] + bh - 4), phrase, big["banner_size"],
                     (255, 255, 255), True, 1, "center", 1.0, 20)
    faces = ("surprised", "angry", "smile", "focus", "tired")
    face = face_of(text, faces[int(index) % len(faces)])
    prop = prop_of(text, "")
    fy0 = y0 + big["pad"] + bh + 10
    fy1 = y1 - big["pad"]
    lift = LIFT.get(face, 0.0)
    r = max(24, min(int(big["head_r"] * 1.45), (fy1 - fy0) / (6.95 + lift)))
    head_cy = fy0 + lift * r + r + max(0.0, (fy1 - fy0) - r * (6.9 + lift)) * 0.40
    draw_stickman(d, (x0 + x1) / 2.0, head_cy, r, face, prop)
    im = im.resize((w, h), Image.LANCZOS)
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    im.save(path, "PNG")
    return path


# ---------------------------------------------------------------- 대본 규칙
STICKMAN_SCRIPT = """당신은 한국 유튜브 '스틱맨 비교·설명' 채널의 작가입니다. 화면은 두 사람(왼쪽·오른쪽)의 같은 상황을 나란히 보여 줍니다. 시청자가 3초에 멈추고 끝까지 보면서 "나는 어느 쪽이지?"를 생각하게 만드는 것이 목표입니다. 역사·경제·심리·생활 잡학처럼 누구나 겪는 주제를 모두 다룹니다.

[구조 — 비교·대조]
- 영상 전체가 하나의 비교다. 두 사람은 같은 조건(같은 하루·같은 월급·같은 가게)에서 서로 다른 선택을 한다.
- 장면마다 '왼쪽 사람'과 '오른쪽 사람'을 번갈아, 또는 나란히 말한다. ("왼쪽 사람은 알람을 다섯 번 끄고 일어납니다. 오른쪽 사람은 한 번에 일어납니다.")
- 2~3장면마다 한 번은 짧게 대조를 요약한다. ("같은 아침인데, 하루가 벌써 갈렸습니다.")
- 중반(40~60%)에 통념을 한 번 뒤집는다. ("그런데 10년 뒤 갈린 건 능력이 아니었습니다.")
- 마지막 장면은 답을 주지 않는 질문으로 끝낸다. ("오늘 아침, 당신은 어느 쪽이었습니까?") '감사합니다·구독 좋아요·다음 영상에서 만나요' 같은 종료 인사는 절대 쓰지 않는다.

[말투]
- 성우가 읽는 짧은 구어체. 한 문장 25자 안팎, 길어도 40자.
- "~습니다"와 "~죠"를 섞고, 세 문장에 한 번은 10자 안팎의 짧은 문장으로 끊는다.
- 보고서체 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "살펴보겠습니다", "여러분".
- AI 상투어 금지: "충격적입니다", "놀랍게도", "경악을 금치 못합니다".
- 추상어 대신 화면에 보이는 행동·숫자로 말한다. ("노력합니다" 대신 "퇴근 뒤 30분을 씁니다")

[숫자 — 사실과 예시 구분]
- 통계·연구·실제 사례의 수치는 [자료]에 있는 값만 쓴다. 없으면 지어내지 않고 "정확한 통계는 없습니다"라고 말한다.
- 계산 예시는 "예를 들어"를 붙여 계산 과정을 맞춰 말한다. ("한 달 50만 원이면 1년에 600만 원입니다")
- 특정 직업·성별·지역을 비하하지 않는다. 두 사람 모두 존중하되 선택의 결과만 보여 준다.
"""

HABIT_HINT = """[습관 비교 프리셋]
- 왼쪽은 감정에 끌려가는 사람, 오른쪽은 한 박자 쉬는 사람으로 그린다.
- 표정·행동을 구체적으로: 알람 끄기, 한숨, 말투, 10분의 사용처.
- 1년 뒤·10년 뒤 장면에서 관계·건강·돈이 어떻게 달라졌는지 숫자 예시로 보여 준다.
"""

MONEY_HINT = """[돈 관리 비교 프리셋]
- 왼쪽은 벌어서 다 쓰는 사람, 오른쪽은 먼저 떼어 두는 사람.
- 금액은 "예를 들어"로 시작하는 계산 예시만. 실제 통계처럼 말하지 않는다.
- 1년·10년 뒤 통장 숫자를 같은 계산식으로 양쪽에 적용해 차이를 보여 준다.
"""

BOSS_HINT = """[사장 비교 프리셋]
- 왼쪽은 혼자 다 하는 사장, 오른쪽은 일이 굴러가게 만드는 사장.
- 매출·원가·인건비·시간을 장부처럼 비교한다. 계산은 실제로 맞춘다.
- 특정 업체를 저격하지 않고 구조로 말한다.
"""

PRESET_RULE = {
    "habit": HABIT_HINT, "money": MONEY_HINT, "boss": BOSS_HINT, "asset": "",
    # v2.3.23 — 경제·심리·생활 잡학 썰 확장
    "economy": ("[경제 썰 프리셋]\n- 물가·월급·고정비·부채·금리·소비 습관처럼 누구나 겪는 경제 이야기를 화면 속 두 사람의 선택으로 비교한다.\n"
                "- 실제 통계·기사 수치는 [자료]에 있는 값만. 없으면 '예를 들어'로 시작하는 계산 예시로 설명한다.\n"
                "- 구조를 차분히 풀어 준다: 왜 그렇게 되는지(수수료·이자·물가·기회비용)를 숫자로 보여 준다.\n"),
    "psychology": ("[심리 썰 프리셋]\n- 돈·소비·습관에 숨은 심리(현재편향, 앵커링, 희소성, 매몰비용, 사회적 비교)를 두 사람의 행동으로 보여 준다.\n"
                   "- 심리학 실험·연구는 [자료]에 있는 것만 인용한다. 없으면 '사람들은 흔히'처럼 일반적으로 말한다.\n"
                   "- 사람을 진단하거나 낙인잉지 않고, '누구나 그럴 수 있다'는 온도로 쓴다.\n"),
    "life": ("[생활 잡학 썰 프리셋]\n- 수면·식사·운동·시간 관리·습관처럼 매일의 작은 선택이 1년·10년 뒤 어떻게 쌓이는지 비교한다.\n"
             "- 의학적 효과를 과장하지 않는다. '~라고 알려져 있다', '~라고 합니다'로 부드럽게 말하고, 치료·진단처럼 단정하지 않는다.\n"),
}


# v2.3.23 — 경제·심리·생활 썰에서도 비교 주제를 고를 수 있게 (역사 밖 주제 확장)
PRESET_LIST_ORDER = ("habit", "money", "boss", "asset", "economy", "psychology", "life")


def script_rules(preset=""):
    p = normalize_preset(preset)
    extra = PRESET_RULE.get(p) or ""
    return (STICKMAN_SCRIPT + ("\n" + extra if extra else "") +
            "\n[브랜드 톤 고정 — v2.3.28] 한 편 내내 같은 마스터 스틱맨 캐릭터와 같은 브랜드 색(" + MASTER_STICKMAN + ")으로 간다.\n"
            "[시리즈·습관형 마무리 — 구독 전환 기준] 마지막 1문장은 억지 '구독과 좋아요'가 아니라 "
            "**다음 편 예고 또는 이 시리즈의 다른 이야기**로 자연스럽게 잇는다. (예: '다음 편에서는 ~을 다룹니다.')\n"
            "- 도입부와 마무리에서 오늘날 시청자의 삶·돈·습관과 연결되는 한 줄('그래서 오늘 우리도 ~')을 자연스럽게 넣는다.")


def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    """설계도 프롬프트 — 장면마다 두 사람의 카드(표정+소품+게이지)를 JSON으로 받는다."""
    p = normalize_preset(preset)
    left_label, right_label = compare_labels(None, p)
    gl, gr = gauge_labels(p)
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    return script_rules(p) + """
[임무] 아래 자료로 스틱맨 비교·설명 영상의 설계도를 만든다. 화면은 두 사람 카드로 나뉜다.
[영상 길이] 약 %d분, 총 %d개 장면
[자료]
%s

[출력] JSON 하나만. 다른 말 금지.
{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내, 'A vs B' 또는 '~의 차이' 형태)",
 "hook": "첫 문장 (같은 조건인데 결과가 갈린다는 대비 + 질문)",
 "leftLabel": "왼쪽 사람을 부르는 짧은 이름 (10자 이내, 예: %s)",
 "rightLabel": "오른쪽 사람을 부르는 짧은 이름 (10자 이내, 예: %s)",
 "scenes": [
   {"heading": "장면 제목 (한국어 14자 이내, 예: 아침 7시)",
    "leftCaption": "왼쪽 사람의 행동·표정을 12자 이내로 (예: 알람을 다섯 번 끈다)",
    "leftFace": "angry | smile | tired | surprised | focus | success 중 하나",
    "leftProp": "sweat | exclaim | money | chart | clock | heart | question | bulb 중 하나 또는 빈 문자열",
    "leftGaugeLabel": "왼쪽 수치 이름 (8자 이내, 예: %s)",
    "leftGaugeValue": 0부터 100 사이 정수,
    "rightCaption": "오른쪽 사람의 같은 순간 행동 (12자 이내)",
    "rightFace": "angry | smile | tired | surprised | focus | success 중 하나",
    "rightProp": "sweat | exclaim | money | chart | clock | heart | question | bulb 중 하나 또는 빈 문자열",
    "rightGaugeLabel": "오른쪽 수치 이름 (8자 이내, 예: %s)",
    "rightGaugeValue": 0부터 100 사이 정수}
 ]
}
- scenes는 정확히 %d개. 두 사람의 같은 순간(아침·점심·저녁·1년 뒤·10년 뒤)을 시간 순서로 따라간다.
- caption은 화면 글씨다. 12자 이내 짧은 구. 존댓말·마침표 없이 명사형으로. (예: '알람 다섯 번', '한 번에 기상')
- 두 사람의 표정은 장면마다 달라져야 한다(같은 표정만 반복하지 않는다). 표정 6종을 골고루.
- gaugeValue는 두 사람의 차이가 보이게 준다(한쪽이 높으면 다른 쪽은 낮게). 실제 통계가 아니라 화면 설명용 체감 수치다.
- 자료에 없는 사실·수치를 지어내지 않는다. 예시 계산은 '예를 들어'로 말한다.%s""" % (
        minutes, n_scenes, facts, left_label, right_label, gl, gr, n_scenes, tail)


def narration_hint(mode_preset=""):
    return ("- 화면은 두 사람 카드로 나뉜다. 장면마다 '왼쪽'과 '오른쪽'을 번갈아 말해 화면과 목소리를 맞춘다.\n"
            "- 두 사람을 비교하는 말투를 쓴다: '왼쪽 사람은 ~합니다. 오른쪽 사람은 ~합니다.'\n"
            "- 숫자는 화면 게이지와 어긋나지 않게 말한다(화면에 90%%가 보이면 '거의 끝까지 몰린' 처럼).")


# ---------------------------------------------------------------- 설명란·제목·댓글
STICKMAN_NOTICE = ("※ 화면의 스틱맨 그림과 게이지 수치는 이해를 돕기 위한 설명용 예시이며, "
                   "통계·연구 결과가 아닙니다. 인물은 특정 개인이 아닙니다.")
STICKMAN_AI_NOTICE = "[안내] 본 영상의 목소리는 AI로 만들었습니다. 그림은 프로그램이 직접 그린 일러스트입니다."


def notices():
    return [STICKMAN_NOTICE, STICKMAN_AI_NOTICE]


def alt_title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목(호기심형·숫자형·반전형). "
            "비교 모드이므로 'A vs B', '~한 사람과 ~한 사람', '10년 뒤 차이' 형태를 섞는다. "
            "숫자형은 실제 수치나 기간을 앞에. 각 32자 이내, 낚시 금지.")


def thumbnail_hint():
    return ("thumbnail_lines는 두 사람을 가르는 2~4어절 카피 1~2줄(각 10자 이내). "
            "예: '같은 월급', '10년 뒤 통장'. thumbnail_alt_lines에는 결이 다른 대체 카피.")


def first_comment(title="", url="", preset=""):
    p = normalize_preset(preset)
    if p == "money":
        body = ("여러분은 월급날, 먼저 떼어 두는 쪽인가요? 아니면 일단 쓰는 쪽인가요? "
                "댓글로 알려 주시면 다음 편에서 함께 계산해 보겠습니다. 끝까지 봐 주셔서 고맙습니다.")
    elif p == "boss":
        body = ("사장님이라면, 지금 혼자 다 하고 계신가요? "
                "어떤 일을 가장 먼저 맡기고 싶은지 댓글로 알려 주세요. 다음 편에서 이어가겠습니다.")
    elif p == "economy":
        body = ("여러분은 돈이 들어오면 먼저 남겨 두는 쪽인가요, 먼저 쓰는 쪽인가요? "
                "어떤 고정비가 가장 많이 나가는지 댓글로 알려 주세요. 다음 편에서 또 다른 경제 이야기로 찾아오겠습니다.")
    elif p == "psychology":
        body = ("세일이나 광고 앞에서 여러분은 어느 쪽인가요? "
                "나만의 소비 습관이 있다면 댓글로 들려주세요. 다음 편에서 또 다른 심리 이야기로 찾아오겠습니다.")
    elif p == "life":
        body = ("여러분의 하루는 왼쪽에 가깝나요, 오른쪽에 가깝나요? "
                "오늘부터 바꿔 보고 싶은 습관이 있다면 댓글로 알려 주세요. 다음 편에서 이어가겠습니다.")
    else:
        body = ("오늘 아침, 여러분은 왼쪽이었나요 오른쪽이었나요? "
                "댓글로 알려 주시면 다음 편에서 또 다른 비교로 찾아오겠습니다. 끝까지 봐 주셔서 고맙습니다.")
    return body.strip()


def hashtags():
    return ["#스틱맨", "#비교", "#자기계발"]


def playlist():
    return "스틱맨 비교"
