# -*- coding: utf-8 -*-
"""v2.3.28 — 📋 인포그래픽 다큐 (요약카드·핵심라벨) — 「방구석인류」 스타일을 0원 오버레이로.

성재님 2026-12-19 예시: 유튜브 「방구석인류」 (https://youtu.be/oopUzkfAkIQ)
  · 상단 중앙 노란 핵심 포인트 배지 — 굵은 검정 글씨 + 노란 형광 바 (예: "통로에선 서리가 안 녹는다")
  · 우상단 진행 챕터 배지 — "03/10 챕터명" 반투명 어두운 배지
  · 장면 내 요약 카드 — 어두운 반투명 카드 안 제목 + 1. 2. 3. 항목이 내레이션에 맞춰 하나씩 켜진다
  · 하단 큰 자막 — 굵은 흰 글씨 + 반투명 검정 박스, 긴 문장은 2줄 줄바꿈
  · 비싼 AI 동영상(Veo 등) 없이 일관된 웹툰/다큐 일러스트 정지 그림 위에 Pillow+FFmpeg 로 얹는다(오버레이 0원).

대본은 「질문 → 가설 → 반전 → 실제 기록/수치」 흐름에 일상 비유를 섞고,
장면마다 pointLabel(노란 배지) · chapter(챕터명) · 주요 정리 구간 summaryCard(제목 + 2~4개 항목)를 함께 만든다.
"""
import os
import re

from . import subtitle as sub_mod
from . import thumbnail as thumb_mod
from .util import ensure_dir, shorten_words

MODE = "infographic"
DEFAULT_PRESET = "science"
W, H = 1920, 1080
XFADE = 0.8

# 오버레이 위치·크기 (1920×1080 기준)
POINT_Y = 26
CHAPTER_Y = 30
CARD_W = 900
CARD_Y = 190
SUB_MARGIN_B = 36
SUB_LIMIT = 28          # 자막 한 조각 최대 글자 수 (2줄로 나뉜다)
CHANNEL_WATERMARK = "역사창고"     # 우상단 채널 워터마크 (신비한 지식도서관 기준)

# 상단 노란 배지 색 — 예시 화면의 형광 노랑 (선택 옵션 infoCards=true 일 때만 표시)
YELLOW_BG = (246, 217, 18, 246)
BLACK_TXT = (18, 18, 18, 255)
WHITE = (255, 255, 255, 255)
DIM = (126, 138, 158, 236)
SOFT = (222, 229, 240, 255)

# v2.3.28 — 성재님 "딱 이렇게 만들어봐" 확정 (신비한 지식도서관 19분 이글루 다큐):
#   따뜻한 수채화·펜화 역사 다큐 일러스트 — 장면마다 튀지 않게 모든 그림 프롬프트에 같은 문장을 박는다.
STYLE_FIXED = (
    "warm historical watercolor and ink storybook illustration, soft painterly washes, "
    "delicate ink linework, muted warm earthy palette, gentle candle-and-daylight glow, "
    "consistent painterly style, richly detailed period-accurate scene, "
    "horizontal 16:9 full-frame composition, no modern elements")
STYLE_FIXED_SHORT = (
    "warm historical watercolor and ink storybook illustration, soft painterly washes, "
    "delicate ink linework, muted warm earthy palette, consistent painterly style, "
    "richly detailed full-frame edge-to-edge composition, no modern elements")
NEGATIVE = ("no text, no lettering, no speech bubble, no caption, no watermark, no logo, "
            "no photograph, no 3D render, no cheap cartoon, no modern objects, no modern clothing")

# v2.3.28 — 구독 전환 3대 기준 중 '일관된 채널 톤 고정': 다큐/인포그래픽은 항상 같은 성우·화풍·브랜드 색
FIXED_VOICE_GEMINI = "Charon"
FIXED_VOICE_EDGE = "ko-KR-InJoonNeural"
BRAND_COLORS = {
    "point_label": YELLOW_BG,       # 노란 핵심 포인트 라벨 (선택 카드 옵션)
    "summary_card": (12, 20, 38, 228),  # 어두운 요약카드
    "chapter_badge": (10, 16, 32, 196),  # 챕터 배지
    "subtitle_box": (0, 0, 0, 150),     # 하단 자막 박스
    "watermark": (255, 255, 255, 225),  # 우상단 채널 워터마크
    "accent_text": (255, 214, 0, 255),  # 숫자 강조 노랑
}
# 기본 화면은 깔끔 모드 — 카드·노란 배지 없이 워터마크 + 큰 자막만 (infoCards=true 면 카드 켜짐)
DEFAULT_SHOW_CARDS = False


def brand_palette():
    """인포그래픽 브랜드 색 — 매 편 같은 노랑 포인트·어두운 카드·챕터 배지."""
    return dict(BRAND_COLORS)


def fixed_voice():
    """다큐/인포그래픽 고정 성우 — Gemini Charon · 0원 edge 남성 (정속 +0% · +0Hz)."""
    return {"gemini": FIXED_VOICE_GEMINI, "edge": FIXED_VOICE_EDGE,
            "rate": "+0%", "pitch": "+0Hz"}

PRESETS = {
    "science": {
        "label": "생활 과학·원리",
        "desc": "왜 겨울 현관문이 발목부터 시릴까 — 일상 질문을 가설·반전·수치로 풀어내는 인포그래픽 다큐",
        "topicHints": ["왜 겨울에 창문 성에가 안쪽에 끼나",
                       "산 없는 나라 vs 산 많은 나라 — 날씨와 사람이 왜 이렇게 다른가",
                       "한 번에 끝내는 수면의 과학: 잠드는 순간 몸에서 벌어지는 일"],
    },
    "history": {
        "label": "역사·상식의 반전",
        "desc": "교과서에서 배운 상식이 틀렸을 때 — 기록과 수치로 뒤집어 보여 주는 인포그래픽 역사 다큐",
        "topicHints": ["조선 임금은 왜 하루 세 끼를 먹지 못했을까?",
                       "쌀로 나라를 세운 나라 vs 소금으로 세운 나라",
                       "한 번에 끝내는 조선 궁궐의 하루"],
    },
    "money": {
        "label": "경제·돈의 원리",
        "desc": "금리·집값·물가 — 숫자와 구조로 돈의 흐름을 카드로 정리하는 인포그래픽 경제 다큐",
        "topicHints": ["금리가 오르면 왜 내 월급이 줄어들까?",
                       "월세 사는 사람 vs 집 사는 사람 10년 뒤",
                       "한 번에 끝내는 한국 집값의 구조"],
    },
    "body": {
        "label": "몸·건강 상식",
        "desc": "수면·혈당·피로 — 몸에서 실제로 일어나는 일을 비유와 수치로 정리하는 인포그래픽",
        "topicHints": ["왜 아침에 일어나기 이렇게 힘들까?",
                       "커피 마시는 사람 vs 안 마시는 사람 하루",
                       "한 번에 끝내는 수면 주기 90분의 비밀"],
    },
    "nature": {
        "label": "우주·자연 미스터리",
        "desc": "바다·우주·날씨 — 거대한 자연 현상을 질문·가설·반전으로 따라가는 인포그래픽 다큐",
        "topicHints": ["왜 바다 깊은 곳은 아직 80%도 못 밝혔을까?",
                       "사막 나라 vs 빙하 나라 — 같은 햇빛 다른 결과",
                       "한 번에 끝내는 우주의 크기"],
    },
}
PRESET_KEYS = tuple(PRESETS)

# v2.3.28 — 고수익 모범 채널(인류의서재 · 방구석인류 · 깊은 밤, 이야기) 성공 공식
TITLE_FORMULAS = (
    ("호기심 질문형", "'왜 ~했을까?' · '어떻게 ~됐을까?'처럼 누구나 궁금해할 질문으로 제목을 만든다."),
    ("A vs B 비교형", "'산 없는 나라 vs 산 많은 나라'처럼 둘을 맞세워 궁금증을 만든다."),
    ("한 편 몰아보기 통합형", "'한 번에 끝내는 ~'처럼 한 편으로 전체를 정리해 준다는 약속을 건다."),
)


def title_hint():
    return "\n".join("- %s: %s" % (k, v) for k, v in TITLE_FORMULAS)


def title_formula_examples():
    return ["%s — %s" % (k, v) for k, v in TITLE_FORMULAS]


def normalize_preset(preset=""):
    p = str(preset or "").strip().lower()
    for k in PRESETS:
        if p == k or p == PRESETS[k]["label"].lower():
            return k
    return DEFAULT_PRESET


def preset_label(preset=""):
    return PRESETS[normalize_preset(preset)]["label"]


def preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in PRESETS.items()]


def preset_topic_hints(preset=""):
    return list(PRESETS[normalize_preset(preset)]["topicHints"])


# ------------------------------------------------------------------ 대본 규칙
def script_rules(preset=""):
    """대본 프롬프트 — 「방구석인류」식 질문→가설→반전→기록/수치 + 일상 비유."""
    p = normalize_preset(preset)
    pdesc = PRESETS[p]["desc"]
    return f"""\
[인포그래픽 다큐 — 「방구석인류」 결 · 프리셋: {PRESETS[p]["label"]}]
이야기 흐름은 반드시 **질문 → 가설 → 반전 → 실제 기록/수치** 순서다.
- 1) 질문: 첫 장면에서 누구나 궁금해할 질문 하나를 던진다. (예: "왜 겨울 아침 현관문을 열면 발목부터 시릴까요?")
- 2) 가설: 흔히 믿는 설명을 하나 세운다. ("차가운 공기가 위에서 내려온다고 생각하기 쉽습니다.")
- 3) 반전: 그 가설이 어긋나는 지점을 보여 준다. ("그런데 실제로 재 보면, 발목 쪽이 더 차갑습니다.")
- 4) 기록/수치: 실제 기록·실험 결과·숫자로 답을 닫는다. (자료에 있는 수치만 쓴다. 없으면 구조를 설명한다.)
- 일상 비유를 2~3장면마다 하나씩 꼭 섞는다. (예: "겨울 아침 현관문을 열면 발목부터 시린 것처럼", "회사 냉난방이 꼭 윗사람 쪽에만 세게 나오는 것처럼")
- 프리셋 결: {pdesc}
- 짧은 구어체로 말하듯 쓰되, 과장·낚시·AI 상투어("충격적입니다", "놀랍게도", "결론적으로", "역사의 아이소리", "지금부터 알아보겠습니다")는 쓰지 않는다.
- 마지막 문장은 "구독과 좋아요", "다음 영상에서 만나요" 같은 인사말만으로 끝내지 않는다. 단, **하단에서 본편의 질문을 정리하는 여운 1문장 + 다음 편 예고(또는 이 시리즈의 다른 이야기) 1문장**으로 자연스럽게 닫는다. (예: "그래서 오늘 우리 ~도 그렇습니다.", "다음 편에서는 ~을 다룹니다.")
- 대본 처음과 마지막에서 오늘날 시청자의 삶·돈·습관과 연결되는 한 줄("그래서 오늘 우리도 ~")을 반드시 한 번씩 넣는다.
- 단발성 사건보다 시리즈로 묶기 좋은 주제('왜 ~했을까?', 'A vs B', '한 편에 끝내는 ~')를 우선한다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다.
- 숫자는 말하듯 읽는다. (예: 3,200만 원 → 삼천이백만 원)
- **[일상 체감 숫자 비유 — 필수]** 추상 수치만 말하지 않는다. 숫자·크기·온도·시간이 나올 때마다 시청자가 바로 체감할 일상 비교를 붙인다. (예: "지름 3.2m" → "2.4평 원룸보다 작은 공간", "영하 57도" → "우리 집 냉동실보다 39도 더 추운 밤", "난방을 올리듯" → "보일러 온도를 올리듯")
- **[실제 근거]** 문헌·사료·통계·연구는 [자료]에 있는 이름과 수치만 인용한다. 지어내지 않는다.
- 5분이면 한 가지 질문을 끝까지 파고들고, 15~30분이면 질문을 2~4개 단락(챕터)으로 나눠 한 단락마다 작은 질문과 반전을 하나씩 둔다. 길이가 늘어나도 같은 말을 반복해 채우지 않는다.
- **[1인 내레이터 설명체 — 필수]** 처음부터 끝까지 **한 명의 다큐 내레이터(설명자)**가 차분하고 논리적으로 쭉 설명해 내려간다. (「신비한 지식도서관」·「방구석인류」처럼)
- **대사 주고받기 금지**: 등장인물끼리 말을 주고받는 대사("이리 비키거라", "전하, …" 같은 큰따옴표 대화)를 넣지 않는다. 인물의 말은 필요하면 내레이터가 간접화법으로 전한다.
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.
"""


def image_prompt_rules():
    return ("- [인포그래픽 화풍 — 고정] imagePromptEn 은 아래 고정 화풍 문장을 전제로 장면 **한 장면**을 영어 18~32단어로 쓴다: "
            + STYLE_FIXED + ". "
            "장면마다 같은 따뜻한 수채화·펜화 다큐 일러스트 결(부드러운 수채 번짐·잔잔한 펜 선·따뜻한 흙빛 색·촛불/햇빛)이 유지되게 한다. "
            "사진·3D·일본 만화·중국 만화·현대 물건·현대 옷은 쓰지 않는다. 말풍선·글자·간판 글씨·차트 글씨는 넣지 않는다. "
            "(no text, no lettering, no speech bubble, no modern elements) 한국사·한국 배경이면 한복·한옥 등 고증에 맞게 그린다.")


def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    """장면 설계도 프롬프트 — pointLabel·chapter·summaryCard 메타데이터를 함께 받는다."""
    p = normalize_preset(preset)
    card_n = 5 if int(minutes or 5) >= 30 else (4 if int(minutes or 5) >= 15 else 3)
    if int(n_scenes or 0) < 8:
        card_n = max(2, card_n - 1)
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    return script_rules(p) + f"""
[임무] 아래 자료로 유튜브 '인포그래픽 다큐' 영상의 설계도를 만든다. 주제는 **{keyword}** 하나다.
[영상 길이] 약 {minutes}분, 총 {n_scenes}개 장면 (한 장면 약 18~20초 호흡)
[자료]
{facts}

[출력] JSON 하나만. 다른 말 금지.
{{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내. 아래 성공 공식 중 하나로 만든다)",
 "hook": "질문으로 시작하는 첫 문장 (예: '왜 겨울 아침 현관문을 열면 발목부터 시릴까요?')",
 "scenes": [
   {{"heading": "장면 제목 (한국어 14자 이내)",
     "pointLabel": "그 장면의 핵심 한 줄 — 노란 배지에 들어갈 14자 이내 명사형 (예: '통로에선 서리가 안 녹는다')",
     "chapter": "챕터명 (한국어 10자 이내 — 같은 챕터의 장면끼리 같은 이름을 쓴다)",
     "summaryCard": {{"title": "정리 제목 (16자 이내)", "items": ["핵심 항목 1 (22자 이내)", "핵심 항목 2", "핵심 항목 3"]}},
     "keyword_ko": "이미지 검색용 한국어 명사 2~3개",
     "keyword_en": "English image search terms 2-4 words",
     "photoQueryEn": "English stock-photo search terms 2-4 words for a real photo of this scene (concrete object/place, e.g. 'frost window glass')",
     "shot": "wide establishing / medium / close-up / overhead 중 하나",
     "imagePromptEn": "English visual prompt for this scene in warm historical watercolor and ink storybook illustration: who, doing what, where, light and mood. single scene."}}
 ]
}}
- scenes 는 정확히 {n_scenes}개. 흐름은 질문(앞 1~2장면) → 가설 → 반전 → 실제 기록/수치 → 정리 순서로 자연스럽게 잇는다.
- **[실사 사진 중심]** 화면은 0원 합법 무료 실사 사진이 중심이고, 설명이 필요한 장면만 깔끔한 도표 카드가 섞인다. 장면마다 photoQueryEn(실사 사진 검색어)을 구체적인 사물·장소로 쓴다. keyword_en 도 사진 검색에 그대로 쓰이니 장면마다 다른 사물·장소로 적는다.
- **[제목 성공 공식 — 모범 채널 벤치마킹]** title 은 단조로운 사건명 대신 아래 셋 중 하나로 만든다:
{title_hint()}
- **pointLabel 은 모든 장면에 반드시 하나씩** 쓴다. 14자 이내, 끝에 마침표·물음표를 붙이지 않는다. 그 장면을 한 줄로 요약하는 명사형·구어체로 쓴다.
- **chapter 는 3~8개**로 나눈다. 이웃한 장면끼리 같은 챕터면 같은 이름을 쓰고, 한 챕터는 2~4장면이 되게 한다.
- **summaryCard 는 주요 정리 구간 {card_n}곳에만** 넣는다. (영상 전체에서 {card_n}개, 장면 간격이 최소 3장면 떨어지게, 첫 정리는 최소 3번째 장면 이후)
  · title 은 그 정리의 제목(16자 이내), items 는 2~4개(각 22자 이내). 반드시 그 시점까지 나온 내용만 정리한다.
  · 정리 구간이 아닌 장면의 summaryCard 는 null 로 둔다.
- imagePromptEn 은 반드시 영어. 장면마다 다른 장소·사물·행동을 넣어 같은 그림이 반복되지 않게 한다.
{image_prompt_rules()}
- 자료에 없는 사실·수치를 지어내지 않는다. 자료가 얕으면 "공개된 자료로는 확인되지 않았다"로 쓰고 배경지식으로 구조를 설명한다.
- 피·시체·유혈·상해·총구를 사람에게 겨누는 장면은 넣지 않는다.{tail}
"""


def narration_hint(preset=""):
    return ("- 이 장면의 pointLabel(노란 배지)과 summaryCard(요약카드)가 화면에 떠 있을 수 있다는 것을 의식하며, "
            "그 핵심을 실제로 말로 풀어 준다. 배지 문구를 그대로 읽지 말고 문장으로 설명한다.\n"
            "- 질문→가설→반전→기록/수치 흐름과 일상 비유를 지킨다.\n"
            "- 숫자가 나오면 반드시 일상 체감 비교를 붙인다. (\"2.4평 원룸보다 작은 공간\", \"냉동실보다 39도 더 추운 밤\")")


# ------------------------------------------------------------------ 장면 메타데이터 정리
def _clean_short(text, limit):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = t.replace("**", "").replace("\"", "").replace("'", "").strip(" .·-:;")
    # v2.3.76 — 낱말 중간 잘림 대신 어절 경계에서 자른다
    if len(t) > limit:
        t = shorten_words(t, limit)
    return t


def _clean_items(items):
    out = []
    if isinstance(items, str):
        items = re.split(r"[\n;]+|(?:\s\d+[.)]\s*)", items)
    for it in (items or []):
        s = re.sub(r"^\s*(?:\d+|[①-⑩])[.)\s]\s*", "", str(it or "")).strip()
        s = re.sub(r"\s+", " ", s).replace("**", "").strip(" .·-")
        if s:
            out.append(s[:30])
    return out[:4]


def normalize_card(card):
    """summaryCard → {title, items[2~4]} 또는 None."""
    if not isinstance(card, dict):
        return None
    title = _clean_short(card.get("title") or "", 22)
    items = _clean_items(card.get("items"))
    if not title and not items:
        return None
    if len(items) < 2:
        return None
    return {"title": title or "정리", "items": items[:4]}


def plan_extra(s, i=0, n_scenes=0, keyword=""):
    """설계도 장면 s → pointLabel · chapter · summaryCard (없거나 깨지면 안전한 기본값)."""
    s = s if isinstance(s, dict) else {}
    heading = _clean_short(s.get("heading") or ("장면 %d" % (i + 1)), 18)
    label = _clean_short(s.get("pointLabel") or s.get("point_label") or s.get("label") or "", 20)
    if not label:
        label = heading or _clean_short(keyword or "핵심 포인트", 16)
    chapter = _clean_short(s.get("chapter") or s.get("chapterName") or heading or "", 16)
    card = normalize_card(s.get("summaryCard") or s.get("summary_card"))
    return {"pointLabel": label[:20], "chapter": chapter or ("이야기 %d" % (i + 1)),
            "summaryCard": card}


def attach_meta(scenes, plan_scenes=None):
    """장면(대본 결과)에 설계도의 pointLabel·chapter·summaryCard 를 그대로 붙인다."""
    ps = plan_scenes or []
    for i, s in enumerate(scenes or []):
        src = ps[i] if i < len(ps) and isinstance(ps[i], dict) else {}
        extra = plan_extra(src or s, i)
        s["pointLabel"] = extra["pointLabel"]
        s["chapter"] = extra["chapter"]
        s["summaryCard"] = extra["summaryCard"] if extra["summaryCard"] is not None else (s.get("summaryCard") if isinstance(s.get("summaryCard"), dict) else None)
    return scenes


# ------------------------------------------------------------------ 그림 프롬프트 (고정 화풍)
def fixed_style(scene_text=""):
    """장면 설명이 한국사·한국 배경이면 고증 문구를 덧붙인 고정 화풍 문장."""
    t = str(scene_text or "").lower()
    korea = any(w in t for w in ("joseon", "korea", "hanbok", "seoul", "korean", "조선", "한국", "한복", "한옥"))
    extra = ", authentic Korean historical setting, hanbok and hanok where period-accurate" if korea else ""
    return STYLE_FIXED + extra


def free_prompt(scene, i=0):
    """무료 AI 그림 프롬프트 — 고정 화풍을 맨 앞에 박는다 (FLUX 는 앞 단어를 더 세게 듣는다)."""
    p = re.sub(r"\s+", " ", str((scene or {}).get("imagePromptEn") or "").strip())
    if not p:
        p = re.sub(r"\s+", " ", str((scene or {}).get("keyword_en") or (scene or {}).get("heading") or "documentary scene")).strip()
    shot = str((scene or {}).get("shot") or "").strip()
    bits = [STYLE_FIXED_SHORT + (" " + shot if shot else ""), p, "warm color, clear focal subject", NEGATIVE]
    out = ". ".join(b.rstrip(" .") for b in bits if b)
    return out[:900]


def paid_prompt(prompt_text, shot="", category=""):
    """유료·고급 그림 프롬프트 — 같은 고정 화풍 문장을 뒤에 붙인다."""
    p = str(prompt_text or "").strip()
    sh = str(shot or "").strip()
    out = ". ".join(x for x in (p, fixed_style(p + " " + sh), sh, NEGATIVE) if x)
    return out[:1400]


# ------------------------------------------------------------------ 안내문 · 메타
INFOGRAPHIC_AI_NOTICE = ("[안내] 이 영상의 그림과 목소리는 AI로 만들었습니다. 화면의 수치는 공개된 자료와 "
                         "공식 기록을 바탕으로 정리했으며, 추정은 추정이라고 밝혔습니다.")


def notices():
    return [INFOGRAPHIC_AI_NOTICE]


def ai_notice():
    return INFOGRAPHIC_AI_NOTICE


def alt_title_hint():
    return ("titles 는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목 — 모범 채널의 세 공식으로 하나씩 만든다.\n"
            + title_hint() + "\n각 32자 이내, 낚시 금지.")


def thumbnail_hint():
    return ("thumbnail_lines 는 2~3어절의 굵은 카피 1~2줄(각 10자 이내). 질문이나 반전이 한눈에 보이게. "
            "thumbnail_alt_lines 에는 결이 다른 대체 카피 1~2줄. 노란 형광 배지처럼 한 줄로 꽂히게 쓴다.")


def first_comment(title="", url="", preset=""):
    body = ("영상에서 정리한 핵심, 어느 부분이 가장 놀라웠나요? "
            "궁금한 점은 댓글로 남겨 주시면 다음 편에서 이어서 풀어 보겠습니다. 끝까지 봐 주셔서 고맙습니다.")
    return body.strip()


def hashtags(preset=""):
    return ["#인포그래픽", "#지식", "#다큐", "#상식"]


def playlist(preset=""):
    return "인포그래픽 다큐"


def meta_prompt_extra():
    return ("- 제목·썸네일은 '질문' · 'A vs B' · '한 번에 끝내는 ~' 세 공식 중 하나가 한눈에 보이게 만든다.\n"
            "- 설명란 첫 두 줄에 이 영상의 질문과 핵심 정리 3가지를 적는다.")


# ------------------------------------------------------------------ 저비용 그림 재활용
# v2.3.28 — 비싼 AI 동영상(Veo) 0초는 기본. 그림도 긴 영상·유료 그림에서 수십 장을 뽑지 않도록
#   몇 장만 만들고 같은 그림을 줌/패닝(카메라 8종) + 오버레이 카드로 재활용한다.
CAMERAS = ("zoom_in", "pan_right", "zoom_out", "pan_left", "diagonal", "pan_down",
           "drift_left", "pan_up")


def camera_for(i=0):
    """재활용 그림이 같은 화면처럼 보이지 않게 장면마다 다른 줌/패닝."""
    try:
        return CAMERAS[int(i) % len(CAMERAS)]
    except Exception:
        return "zoom_in"


def low_cost_limit(n_scenes, minutes=0, cap=0, engine="free"):
    """저비용 옵션에서 실제로 그릴 그림 수.

    · infoImageCap(1~) 가 있으면 그 수
    · 유료 그림 엔진(nano3·flash)은 오프닝 핵심 3~5컷만 — 최대 5장
    · 무료·고급 무료 엔진은 20분 이상 8장 · 15분 이상 12장 · 그 아래는 전부
    """
    n = max(1, int(n_scenes or 1))
    try:
        ci = int(cap or 0)
    except Exception:
        ci = 0
    if ci > 0:
        return min(n, ci)
    eng = str(engine or "free").strip().lower()
    if eng not in ("free", "photo", "hf"):
        return min(n, 5)
    try:
        m = float(minutes or 0)
    except Exception:
        m = 0.0
    if m >= 20:
        return min(n, 8)
    if m >= 15:
        return min(n, 12)
    return n


def pick_image_indices(n, k):
    """n개 장면에서 그림을 그릴 k개 지점 — 첫·끝을 살리고 균등하게 고른다."""
    n, k = max(1, int(n)), max(1, int(k))
    if k >= n:
        return list(range(n))
    if k == 1:
        return [0]
    out = []
    for j in range(k):
        idx = int(round(j * (n - 1) / float(k - 1)))
        while idx in out and idx < n - 1:
            idx += 1
        while idx in out and idx > 0:
            idx -= 1
        out.append(idx)
    return sorted(out)


def expand_images(sub_images, picks, n_scenes):
    """고른 그림 k장 → n장면용 목록. 다음 고른 장면까지 앞 그림을 그대로 쓴다(재활용 표시)."""
    sub_images = list(sub_images or [])
    picks = list(picks or [])
    n = max(0, int(n_scenes or 0))
    if not sub_images:
        return []
    out = []
    for i in range(n):
        pos = 0
        for j, p in enumerate(picks):
            if p <= i:
                pos = j
            else:
                break
        src = sub_images[pos % len(sub_images)] if len(sub_images) == len(picks) else sub_images[i % len(sub_images)]
        rec = dict(src or {})
        at_generated = (len(sub_images) == len(picks) and bool(picks) and picks[pos] == i)
        rec["reused"] = not at_generated
        out.append(rec)
    return out


# ------------------------------------------------------------------ 글꼴 · 그리기 도우미
def _font_path(bold=True):
    try:
        fp = thumb_mod.find_font(bold=bold)
        if fp:
            return fp
    except Exception:
        pass
    for p in ("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
              "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.otf",
              r"C:\Windows\Fonts\malgunbd.ttf", r"C:\Windows\Fonts\malgun.ttf"):
        if os.path.isfile(p):
            return p
    return ""


def _load_font(fp, size):
    from PIL import ImageFont
    return ImageFont.truetype(fp, int(size))


def _is_bold_font(fp):
    name = os.path.basename(str(fp or "")).lower()
    return ("bold" in name) or name.startswith("malgunbd")


def _draw_text(d, xy, text, font, fill, bold_stroke=True):
    """굵은 글씨 — 굵은 폰트가 없으면 같은 색 테두리(stroke)로 두껍게 그린다."""
    sw = 0
    if bold_stroke:
        try:
            sw = 0 if _is_bold_font(getattr(font, "path", "")) else 1
        except Exception:
            sw = 1
    d.text(xy, text, font=font, fill=fill, stroke_width=sw, stroke_fill=fill)


def _wrap_lines(d, text, font, max_w, max_lines=2):
    """한국어 줄바꿈 — 단어 경계 우선, 길면 글자 단위. max_lines 를 넘으면 줄인다."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return []
    lines, cur = [], ""
    tokens = re.findall(r"\S+\s*", t)
    for tok in tokens:
        cand = cur + tok
        if d.textlength(cand.rstrip(), font=font) <= max_w or not cur:
            if not cur and d.textlength(cand.rstrip(), font=font) > max_w:
                # 한 단어가 너무 길면 글자 단위로 자른다
                piece = ""
                for ch in cand.rstrip():
                    if d.textlength(piece + ch, font=font) > max_w and piece:
                        lines.append(piece.strip())
                        piece = ch
                    else:
                        piece += ch
                cur = piece
            else:
                cur = cand
        else:
            lines.append(cur.strip())
            cur = tok
    if cur.strip():
        lines.append(cur.strip())
    if len(lines) > max_lines:
        # 마지막 허용 줄에 남은 것을 합치려 하지 않고 글자를 줄여 다시 맞춘다 (호출부에서 처리)
        return lines
    return lines


# ------------------------------------------------------------------ 1) 노란 핵심 포인트 배지
def render_point_badge(text, path, w=W, fp="", size=40, max_w=1180):
    """상단 중앙 노란 형광 배지 — 굵은 검정 글씨. → (경로, {x,y,w,h})."""
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = fp or _font_path(bold=True)
    label = re.sub(r"\s+", " ", str(text or "")).strip() or "핵심 포인트"
    im = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    if not fp:
        im.save(path)
        return path, {"x": 0, "y": POINT_Y, "w": 8, "h": 8}
    probe = ImageDraw.Draw(im)
    sz = int(size)
    f = _load_font(fp, sz)
    while sz > 22 and probe.textlength(label, font=f) > max_w - 56:
        sz -= 2
        f = _load_font(fp, sz)
    tw = int(probe.textlength(label, font=f))
    pad_x, pad_y = 28, 12
    cw, ch = tw + pad_x * 2, sz + pad_y * 2 + 4
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=6, fill=YELLOW_BG)
    _draw_text(d, (pad_x, pad_y - 2), label, f, BLACK_TXT)
    im.save(path, "PNG")
    return path, {"x": max(0, (w - cw) // 2), "y": POINT_Y, "w": cw, "h": ch}


# ------------------------------------------------------------------ 2) 우상단 챕터 배지
def render_chapter_badge(no, total, title, path, w=W, fp="", size=26, max_w=560):
    """우상단 진행 배지 — '03/10 챕터명' 반투명 어두운 배지. → (경로, {x,y,w,h})."""
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = fp or _font_path(bold=True)
    num = "%02d" % max(1, int(no or 1))
    tot = "/%02d" % max(int(total or 1), int(no or 1))
    tt = re.sub(r"\s+", " ", str(title or "")).strip()
    im = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    if not fp:
        im.save(path)
        return path, {"x": w - 8, "y": CHAPTER_Y, "w": 8, "h": 8}
    probe = ImageDraw.Draw(im)
    sz = int(size)
    f = _load_font(fp, sz)
    gap = 12
    pad_x, pad_y = 18, 9
    while sz > 18:
        f = _load_font(fp, sz)
        wn = probe.textlength(num, font=f)
        wt = probe.textlength(tot, font=f)
        wtitle = probe.textlength(tt, font=f) if tt else 0
        cw = int(pad_x * 2 + wn + wt + (gap + wtitle if tt else 0))
        if cw <= max_w:
            break
        # 제목을 먼저 줄인다
        if tt and len(tt) > 4:
            tt = tt[:-2].rstrip()
            continue
        sz -= 2
    f = _load_font(fp, sz)
    wn = probe.textlength(num, font=f)
    wt = probe.textlength(tot, font=f)
    wtitle = probe.textlength(tt, font=f) if tt else 0
    cw = int(pad_x * 2 + wn + wt + (gap + wtitle if tt else 0))
    ch = sz + pad_y * 2 + 2
    im = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=7, fill=(10, 16, 32, 196),
                        outline=(255, 255, 255, 30), width=1)
    x = pad_x
    _draw_text(d, (x, pad_y - 2), num, f, YELLOW_BG)
    x += wn + 2
    d.text((x, pad_y - 2), tot, font=f, fill=(186, 196, 214, 250))
    x += wt
    if tt:
        x += gap
        _draw_text(d, (x, pad_y - 2), tt, f, WHITE)
    im.save(path, "PNG")
    return path, {"x": max(0, w - cw - 26), "y": CHAPTER_Y, "w": cw, "h": ch}


# ------------------------------------------------------------------ 3) 요약 카드 (1. 2. 3. 하이라이트)
def render_summary_card(card, path, active=0, width=CARD_W, fp="", title_size=36, item_size=30):
    """어두운 반투명 요약 카드 — active 항목(1부터)까지 켜진다. active=0 이면 전부 어둡게. → (경로, {x,y,w,h})."""
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = fp or _font_path(bold=True)
    card = normalize_card(card) or {"title": "정리", "items": ["항목 1", "항목 2"]}
    title, items = card["title"], card["items"]
    im0 = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    if not fp:
        im0.save(path)
        return path, {"x": (W - width) // 2, "y": CARD_Y, "w": 8, "h": 8}
    probe = ImageDraw.Draw(im0)
    pad_x, pad_y = 34, 30
    inner_w = width - pad_x * 2
    ft = _load_font(fp, title_size)
    while title_size > 24 and probe.textlength(title, font=ft) > inner_w - 20:
        title_size -= 2
        ft = _load_font(fp, title_size)
    title_lines = _wrap_lines(probe, title, ft, inner_w - 20, max_lines=1) or [title]
    title_lines = title_lines[:1]
    fi = _load_font(fp, item_size)
    rows = []
    for k, it in enumerate(items, 1):
        txt = "%d. %s" % (k, it)
        sz = item_size
        fk = _load_font(fp, sz)
        lines = _wrap_lines(probe, txt, fk, inner_w - 34, max_lines=2)
        while len(lines) > 2 and sz > 20:
            sz -= 2
            fk = _load_font(fp, sz)
            lines = _wrap_lines(probe, txt, fk, inner_w - 34, max_lines=2)
        lines = lines[:2]
        rows.append((k, lines, fk))
    asc, desc = fi.getmetrics()
    row_gap = 12
    row_heights = []
    for _k, lines, fk in rows:
        a2, d2 = fk.getmetrics()
        row_heights.append(max(a2 + d2, len(lines) * (a2 + d2 + 4)) + 20)
    title_h = (ft.getmetrics()[0] + ft.getmetrics()[1]) + 22
    ch = pad_y + title_h + 10 + sum(row_heights) + row_gap * max(0, len(rows) - 1) + pad_y
    im = Image.new("RGBA", (width, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, width - 1, ch - 1], radius=12, fill=(12, 20, 38, 228),
                        outline=(84, 98, 124, 255), width=2)
    # 제목 위 작은 노란 표식 + 제목
    d.rectangle([pad_x, pad_y, pad_x + 44, pad_y + 6], fill=YELLOW_BG)
    ty = pad_y + 16
    _draw_text(d, (pad_x, ty), title_lines[0], ft, WHITE)
    y = pad_y + title_h + 10
    for (k, lines, fk), rh in zip(rows, row_heights):
        is_active = (k == active)
        is_done = (k < active)
        if is_active:
            d.rounded_rectangle([pad_x - 8, y, width - pad_x + 8, y + rh], radius=8,
                                fill=(28, 42, 68, 240), outline=YELLOW_BG, width=2)
        fill = WHITE if is_active else (SOFT if is_done else DIM)
        num_fill = YELLOW_BG if (is_active or is_done) else DIM
        a2, d2 = fk.getmetrics()
        line_h = a2 + d2 + 4
        yy = y + 8
        for li, ln in enumerate(lines):
            if li == 0 and re.match(r"^\d+\.\s", ln):
                numtxt, rest = ln.split(" ", 1)
                _draw_text(d, (pad_x + 6, yy), numtxt, fk, num_fill)
                dx = pad_x + 6 + probe.textlength(numtxt + " ", font=fk)
                _draw_text(d, (dx, yy), rest, fk, fill, bold_stroke=is_active)
            else:
                _draw_text(d, (pad_x + 6, yy), ln, fk, fill, bold_stroke=is_active)
            yy += line_h
        y += rh + row_gap
    im.save(path, "PNG")
    return path, {"x": (W - width) // 2, "y": CARD_Y, "w": width, "h": ch}


# ------------------------------------------------------------------ 4) 하단 큰 자막 (2줄 줄바꿈)
def render_subtitle_png(text, path, parent_w=W, parent_h=H, fp="", size=52, max_w=1520):
    """하단 큰 자막 — 굵은 흰 글씨 + 검정 외곽선 + 반투명 검정 박스, 긴 문장은 2줄.

    v2.3.28 확정 스타일(신비한 지식도서관): 카드 없이 하단에 크고 또렷한 흰 글씨만. → (경로, {x,y,w,h}).
    """
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = fp or _font_path(bold=True)
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    im0 = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    if not fp or not raw:
        im0.save(path)
        return path, {"x": 0, "y": parent_h - 8, "w": 8, "h": 8}
    probe = ImageDraw.Draw(im0)
    sz = int(size)
    f = _load_font(fp, sz)
    lines = _wrap_lines(probe, raw, f, max_w, max_lines=2)
    while (len(lines) > 2 or any(probe.textlength(ln, font=f) > max_w for ln in lines)) and sz > 30:
        sz -= 2
        f = _load_font(fp, sz)
        lines = _wrap_lines(probe, raw, f, max_w, max_lines=2)
    if len(lines) > 2:
        lines = lines[:2]
    asc, desc = f.getmetrics()
    line_h = asc + desc + 4
    pad_x, pad_y = 34, 16
    tw = int(max(probe.textlength(ln, font=f) for ln in lines)) if lines else 0
    bw, bh = tw + pad_x * 2, line_h * len(lines) + pad_y * 2
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=8, fill=(0, 0, 0, 148))
    y = pad_y - 2
    for ln in lines:
        tw_line = d.textlength(ln, font=f)
        x = (bw - tw_line) / 2.0
        # 검정 외곽선(stroke) + 굵은 흰 글씨 — 밝은 그림 위에서도 또렷하게
        sw = 2 if not _is_bold_font(fp) else 2
        d.text((x, y), ln, font=f, fill=WHITE, stroke_width=sw, stroke_fill=(0, 0, 0, 255))
        y += line_h
    im.save(path, "PNG")
    ox = max(0, (parent_w - bw) // 2)
    oy = max(0, parent_h - SUB_MARGIN_B - bh)
    return path, {"x": ox, "y": oy, "w": bw, "h": bh}


def render_watermark(path, name=CHANNEL_WATERMARK, w=W, fp="", size=46, margin=44):
    """우상단 채널 워터마크 — 두 줄로 얹은 잔잔한 흰 글씨(그림자 포함). 예: 역사 / 창고.

    신비한 지식도서관처럼 그림을 가리지 않고 오른쪽 위에 작게. → (경로, {x,y,w,h}).
    """
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    fp = fp or _font_path(bold=True)
    nm = re.sub(r"\s+", "", str(name or CHANNEL_WATERMARK)).strip() or CHANNEL_WATERMARK
    im0 = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    if not fp:
        im0.save(path)
        return path, {"x": w - 8, "y": 30, "w": 8, "h": 8}
    if len(nm) >= 4:
        mid = (len(nm) + 1) // 2
        lines = [nm[:mid], nm[mid:]]
    else:
        lines = [nm]
    probe = ImageDraw.Draw(im0)
    f = _load_font(fp, size)
    asc, desc = f.getmetrics()
    line_h = asc + desc + 2
    tw = int(max(probe.textlength(ln, font=f) for ln in lines))
    bw, bh = tw + 20, line_h * len(lines) + 14
    im = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    y = 4
    for ln in lines:
        lw = d.textlength(ln, font=f)
        x = bw - lw - 10
        # 부드러운 그림자 + 흰 글씨 (외곽선 없이 잔잔하게)
        d.text((x + 2, y + 2), ln, font=f, fill=(0, 0, 0, 120))
        d.text((x, y), ln, font=f, fill=(255, 255, 255, 228), stroke_width=1,
               stroke_fill=(0, 0, 0, 90))
        y += line_h
    im.save(path, "PNG")
    return path, {"x": max(0, w - bw - margin), "y": 26, "w": bw, "h": bh}


# ------------------------------------------------------------------ 챕터 배지 · 오버레이 조립
def chapter_markers(scene_plan, scenes):
    """인포그래픽 챕터 목차 — 설계도의 chapter 이름이 바뀌는 지점. 설명란 타임스탬프·우상단 배지 공용."""
    scenes = list(scenes or [])
    out = []
    acc = 0.0
    last = None
    for i, sc in enumerate(scene_plan or []):
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        name = _clean_short(meta.get("chapter") or meta.get("heading") or ("이야기 %d" % (i + 1)), 16)
        if last is None or name != last:
            out.append({"t": int(round(acc)), "label": name, "scene": i, "sub": ""})
            last = name
        acc += max(0.0, float((sc or {}).get("duration") or 0.0) - XFADE)
    if not out and scenes:
        out.append({"t": 0, "label": _clean_short(scenes[0].get("heading") or "인포그래픽", 16),
                    "scene": 0, "sub": ""})
    return out


def chapter_badges(scenes, chapters):
    """장면마다 우상단에 띄울 {no, total, title}."""
    chapters = sorted(chapters or [], key=lambda c: int(c.get("scene") or 0))
    total = max(1, len(chapters))
    out = []
    for i in range(len(scenes or [])):
        active = 0
        for k, c in enumerate(chapters):
            if int(c.get("scene") or 0) <= i:
                active = k
            else:
                break
        title = chapters[active]["label"] if chapters else _clean_short((scenes[i] or {}).get("chapter") or "", 16)
        out.append({"no": active + 1, "total": total, "title": title})
    return out


def default_point_label(scene, i=0):
    s = scene if isinstance(scene, dict) else {}
    lab = _clean_short(s.get("pointLabel") or s.get("chapter") or s.get("heading") or "", 20)
    return lab or "핵심 포인트"


def render_scene_overlays(scenes, narration_scenes, scene_plan, out_dir, chapters=None,
                          subs_on=True, tail=0.8, log=print, w=W, h=H,
                          show_cards=DEFAULT_SHOW_CARDS, watermark=CHANNEL_WATERMARK):
    """장면별 오버레이 PNG 묶음 → {장면 번호: [cue {png,start,end,fade,x,y}]} (장면 로컬 시간).

    v2.3.28 확정 기본(깔끔 모드, 신비한 지식도서관): ① 우상단 채널 워터마크('역사창고') ② 하단 큰 2줄 자막.
    선택 옵션 show_cards=True 일 때만: 상단 노란 pointLabel 배지 · 우상단 챕터 배지 · 요약카드 단계별 하이라이트.
    모두 작은 PNG + 좌표라 ffmpeg 메모리를 아끼고 0원이다.
    """
    ensure_dir(out_dir)
    fp = _font_path(bold=True)
    chapters = chapters or chapter_markers(scene_plan, scenes)
    badges = chapter_badges(scenes, chapters)
    sub_per_scene = []
    if subs_on:
        try:
            sub_per_scene = sub_mod.build_cues(narration_scenes, gap=0.0, limit=SUB_LIMIT,
                                               tail=float(tail or 0.0)).get("scenes") or []
        except Exception as ex:
            log("인포그래픽 자막 시간표를 만들지 못했습니다: %s" % str(ex)[:100])
            sub_per_scene = []
    # ⓪ 우상단 채널 워터마크 — 매 장면 잔잔하게
    wm_png, wm_pos = os.path.join(out_dir, "watermark.png"), {"x": max(0, w - 220), "y": 26}
    try:
        wm_png, wm_pos = render_watermark(wm_png, watermark, w=w, fp=fp)
    except Exception as ex:
        log("채널 워터마크를 만들지 못했습니다: %s" % str(ex)[:80])
    out = {}
    totals = {"badges": 0, "cards": 0, "subs": 0, "watermarks": 0}
    for i, scp in enumerate(scene_plan or []):
        dur = max(0.8, float((scp or {}).get("duration") or 0.0))
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        rows = []
        if os.path.isfile(wm_png):
            rows.append({"png": wm_png, "start": 0.05, "end": round(max(0.5, dur - 0.05), 3),
                         "fade": 0.25, "x": wm_pos["x"], "y": wm_pos["y"]})
            totals["watermarks"] += 1
        if show_cards:
            # ① 노란 핵심 포인트 배지 — 장면 내내 (선택 옵션)
            try:
                p = os.path.join(out_dir, "point_%03d.png" % (i + 1))
                _p, pos = render_point_badge(default_point_label(meta, i), p, w=w, fp=fp)
                rows.append({"png": p, "start": 0.2, "end": round(max(0.5, dur - 0.12), 3),
                             "fade": 0.2, "x": pos["x"], "y": pos["y"]})
                totals["badges"] += 1
            except Exception as ex:
                log("  장면 %d 노란 배지를 얹지 못했습니다: %s" % (i + 1, str(ex)[:80]))
            # ② 우상단 챕터 배지 (선택 옵션)
            try:
                b = badges[i] if i < len(badges) else {"no": 1, "total": 1, "title": ""}
                p = os.path.join(out_dir, "chapter_%03d.png" % (i + 1))
                _p, pos = render_chapter_badge(b["no"], b["total"], b["title"], p, w=w, fp=fp)
                rows.append({"png": p, "start": 0.05, "end": round(max(0.5, dur - 0.1), 3),
                             "fade": 0.2, "x": pos["x"], "y": pos["y"]})
                totals["badges"] += 1
            except Exception as ex:
                log("  장면 %d 챕터 배지를 얹지 못했습니다: %s" % (i + 1, str(ex)[:80]))
            # ③ 요약 카드 — 항목이 내레이션에 맞춰 하나씩 켜진다 (선택 옵션)
            card = normalize_card(meta.get("summaryCard"))
            if card:
                try:
                    n = len(card["items"])
                    t0 = 0.55
                    t_end = max(t0 + 0.8, dur - 0.25)
                    bounds = [t0]
                    for k in range(1, n + 1):
                        bounds.append(t0 + (t_end - t0) * (k / float(n + 1)))
                    bounds.append(t_end + 0.25)
                    for k in range(0, n + 1):
                        st, en = bounds[k], min(bounds[k + 1], dur - 0.1)
                        if en - st < 0.08:
                            continue
                        p = os.path.join(out_dir, "card_%03d_%d.png" % (i + 1, k))
                        _p, pos = render_summary_card(card, p, active=k, width=CARD_W, fp=fp)
                        rows.append({"png": p, "start": round(st, 3), "end": round(en, 3),
                                     "fade": 0.12, "x": pos["x"], "y": pos["y"]})
                    totals["cards"] += 1
                except Exception as ex:
                    log("  장면 %d 요약 카드를 얹지 못했습니다: %s" % (i + 1, str(ex)[:80]))
        # ④ 하단 큰 자막
        if subs_on and i < len(sub_per_scene):
            try:
                for j, c in enumerate(sub_per_scene[i] or []):
                    st = max(0.0, float(c.get("start") or 0.0))
                    en = min(dur - 0.05, float(c.get("end") or (st + 1.0)))
                    if en - st < 0.2:
                        continue
                    p = os.path.join(out_dir, "sub_%03d_%02d.png" % (i + 1, j + 1))
                    _p, pos = render_subtitle_png(c.get("text") or "", p, parent_w=w, parent_h=h, fp=fp)
                    rows.append({"png": p, "start": round(st, 3), "end": round(en, 3),
                                 "x": pos["x"], "y": pos["y"]})
                totals["subs"] += len(sub_per_scene[i] or [])
            except Exception as ex:
                log("  장면 %d 자막을 얹지 못했습니다: %s" % (i + 1, str(ex)[:80]))
        out[i] = rows
    if show_cards:
        log("인포그래픽 오버레이(카드 옵션): 노란 핵심라벨·챕터 배지 %d개 · 요약카드 %d장면 · 워터마크 %d · 큰 자막 %d줄 (0원 Pillow 합성)"
            % (totals["badges"], totals["cards"], totals["watermarks"], totals["subs"]))
    else:
        log("인포그래픽 오버레이(깔끔 모드): 우상단 워터마크 '%s' %d장면 · 하단 큰 자막 %d줄 (0원 Pillow 합성 · 카드·배지는 옵션)"
            % (watermark, totals["watermarks"], totals["subs"]))
    return out


# ================================================================== v2.3.30
# 인포그래픽 다중 컷 — 실사 사진 중심(0원 합법 무료 스톡) + 설명 도표 보조
# 성재님 2026-12-20: "한사진이 너무 계속돼 ~대본과함 께 계속 다른사진이 나와야지"
#                    "이런건 만화가아니라 실사 사진이 있어야하지않나"
#  · 인포그래픽 모드도 장면(약 20초)을 대본 문장 경계로 4~6초 서브컷으로 나눈다.
#  · 컷마다 다른 실사 사진(합법 무료 스톡: Pexels/Unsplash 키 → Openverse → Wikimedia Commons,
#    0원 · AI 그림 0회)을 배정하고, 설명이 필요한 컷에만 깔끔한 도표(정리 카드·핵심 숫자)를 섞는다.
import math

# 대본 문장의 한국어 키워드 → 무료 스톡 사진 검색어(영어)
KO_EN_TERMS = (
    ("겨울", "winter"), ("창문", "window"), ("성에", "frost"), ("서리", "frost"),
    ("얼음", "ice"), ("눈", "snow"), ("추위", "cold weather"), ("차가", "cold"),
    ("온도", "thermometer"), ("온도계", "thermometer"), ("현관", "front door"),
    ("문틈", "door gap"), ("유리", "glass"), ("김이", "condensation"),
    ("수증기", "steam"), ("습기", "humidity"), ("물방울", "water drops"),
    ("난방", "heating radiator"), ("보일러", "boiler"), ("단열", "insulation"),
    ("집", "house home"), ("부엌", "kitchen"), ("욕실", "bathroom"),
    ("냉장고", "refrigerator"), ("냉동실", "freezer"), ("커피", "coffee"), ("물", "water glass"),
    ("수면", "sleeping bed"), ("아침", "morning"), ("밤", "night"),
    ("햇빛", "sunlight"), ("태양", "sun"), ("비", "rain"), ("바람", "wind"),
    ("공기", "air"), ("숨", "breathing"), ("호흡", "breathing"), ("심장", "heart"),
    ("뇌", "brain"), ("혈당", "blood sugar"), ("혈액", "blood"), ("근육", "muscle"),
    ("뼈", "bone"), ("피부", "skin"), ("소화", "digestion"), ("음식", "food"),
    ("쌀", "rice"), ("소금", "salt"), ("김치", "kimchi"), ("고기", "meat"),
    ("돈", "money"), ("금리", "interest rate"), ("은행", "bank"), ("집값", "house price"),
    ("월세", "rent apartment"), ("월급", "salary"), ("물가", "shopping price"),
    ("시장", "market"), ("카드", "credit card"), ("저축", "savings"), ("세금", "tax"),
    ("버스", "bus"), ("지하철", "subway train"), ("기차", "train"), ("자동차", "car"),
    ("도시", "city street"), ("다리", "bridge"), ("산", "mountain"), ("바다", "sea ocean"),
    ("강", "river"), ("사막", "desert"), ("빙하", "glacier"), ("우주", "space stars"),
    ("달", "moon"), ("별", "stars"), ("태양계", "solar system"), ("지구", "earth"),
    ("배", "ship"), ("비행기", "airplane"), ("전기", "electricity"), ("전구", "light bulb"),
    ("거울", "mirror"), ("시계", "clock"), ("책", "old books"), ("종이", "paper"),
    ("역사", "history"), ("조선", "joseon korea"), ("궁궐", "korean palace"),
    ("왕", "king crown"), ("한옥", "hanok korea"), ("한복", "hanbok"),
    ("전쟁", "history war"), ("사원", "temple"), ("성", "castle"),
    ("로마", "rome"), ("그리스", "greece"), ("이집트", "egypt pyramid"),
    ("중세", "medieval"), ("기계", "machine"), ("증기", "steam engine"),
)
GENERIC_PHOTO_QUERIES_BY_PRESET = {
    "science": ["winter frost window", "glass condensation", "thermometer cold",
                "ice crystals", "snow window", "home interior window"],
    "history": ["korean palace", "old history books", "ancient map",
                "traditional hanok", "museum artifact", "old manuscript"],
    "money": ["bank money", "city apartment buildings", "shopping receipt",
              "coins wallet", "stock chart", "market stall"],
    "body": ["sleeping bed morning", "healthy food kitchen", "running outdoors",
             "doctor stethoscope", "water glass", "stretching morning"],
    "nature": ["ocean deep blue", "starry night sky", "mountain landscape",
               "glacier ice", "desert dunes", "forest sunlight"],
}
DIA_BG_TOP = (8, 14, 28)
DIA_BG_BOT = (22, 36, 62)
DIA_CARD = (14, 24, 44)
DIA_LINE = (58, 80, 118)
DIA_WHITE = (245, 248, 255)
DIA_SUB = (186, 198, 222)
DIA_MUTED = (124, 142, 174)
DIA_ACCENT = (246, 217, 18)

_PROBE = None


def _probe_draw():
    global _PROBE
    if _PROBE is None:
        from PIL import Image, ImageDraw
        _PROBE = ImageDraw.Draw(Image.new("RGB", (8, 8)))
    return _PROBE


def sentence_terms(text, limit=3):
    """대본 문장의 한국어 키워드 → 무료 스톡 검색어(영어)."""
    t = str(text or "")
    out = []
    for ko, en in KO_EN_TERMS:
        if ko in t and en not in out:
            out.append(en)
        if len(out) >= limit:
            break
    return out


_NUM_RE = re.compile(r"(?:영하\s*)?\d[\d,\.]*\s*(?:도|%|퍼센트|배|분|초|시간|년|개월|일|평|cm|mm|km|m|만\s*원|억\s*원|만|억|원|명|개|회|층|가지)")


def extract_number(text):
    """대본 문장에서 핵심 숫자 ('영하 57도', '39%', '3.2m' …)."""
    m = _NUM_RE.search(re.sub(r"\s+", " ", str(text or "")))
    if not m:
        return ""
    return _clean_short(re.sub(r"\s+", " ", m.group(0)).strip(), 14)


def key_phrase(text, limit=24):
    """문장 → 도표 카드에 얹을 짧은 핵심 구절."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t = re.sub(r"^(?:그런데|그래서|하지만|그러나|또|즉|다만|그리고)\s*", "", t)
    first = re.split(r"[.!?。]\s*", t)[0].strip() or t
    first = first.strip(" ,·-")
    if len(first) > limit:
        cut = first[:limit]
        sp = cut.rfind(" ")
        if sp > limit * 0.6:
            cut = cut[:sp]
        first = cut.rstrip(" ,·-") + "…"
    return _clean_short(first, limit + 2) or _clean_short(t, limit)


def scene_photo_queries(scene, title="", preset="", extra_text=""):
    """장면 → 실사 사진 검색어 후보 (키워드·문장·프리셋 풀)."""
    sc = scene if isinstance(scene, dict) else {}
    out = []

    def add(q):
        q = re.sub(r"\s+", " ", str(q or "")).strip()
        if q and len(q) <= 60 and q.lower() not in [x.lower() for x in out]:
            out.append(q)

    for k in ("photoQueryEn", "keyword_en", "searchQuery"):
        add(sc.get(k))
    blob = " ".join([str(sc.get("keyword_ko") or ""), str(sc.get("heading") or ""),
                     str(sc.get("pointLabel") or ""), str(extra_text or sc.get("text") or ""),
                     str(title or "")[:60]])
    terms = sentence_terms(blob, limit=4)
    base = out[0] if out else ""
    if terms:
        if len(terms) >= 2:
            add(" ".join(terms[:2]))
        if len(terms) >= 3:
            add(" ".join(terms[:3]))
        if base:
            add(base + " " + terms[0])
    ke = str(sc.get("keyword_en") or "").strip()
    if ke:
        add(ke + " detail")
    for q in GENERIC_PHOTO_QUERIES_BY_PRESET.get(normalize_preset(preset), []):
        add(q)
    add("daily life scene")
    add("nature close up")
    return out


def photo_credit(rec):
    """설명란·로그에 남길 사진 출처 한 줄."""
    rec = rec if isinstance(rec, dict) else {}
    src = {"wikimedia": "Wikimedia Commons", "pexels": "Pexels", "unsplash": "Unsplash",
           "pixabay": "Pixabay"}.get(
        str(rec.get("source") or "").lower(), str(rec.get("source") or "Openverse").title() or "Openverse")
    bits = [b for b in (str(rec.get("title") or "").strip(), str(rec.get("creator") or "").strip(),
                        str(rec.get("license") or "").strip(), src) if b]
    return " · ".join(bits)


def _search_once(searcher, q, s, limit=12, page=1):
    try:
        return list(searcher(q, s, limit, page=page) or [])
    except TypeError:
        try:
            return list(searcher(q, s, limit) or [])
        except Exception:
            return []
    except Exception:
        return []


def prepare_photo_pool(scenes, folder, settings=None, log=print, progress=None, searcher=None,
                       preset="", title="", per_scene=None, max_cuts=4, downloader=None,
                       should_stop=None):
    """v2.3.30 — 인포그래픽: 장면 키워드로 0원 합법 무료 실사 사진 풀을 미리 받아 둔다.

    반환: 장면 수만큼의 목록 [[{path,url,query,title,creator,license,source,page,credit}, ...], ...]
    실패해도 예외 없이 빈 목록을 남긴다(그 장면은 도표 카드로 대체).
    """
    from . import health as photo_mod
    s = settings or {}
    pdir = ensure_dir(os.path.join(folder, "photos"))
    if searcher is None:
        searcher = lambda q, st, limit=12, page=1: photo_mod.search_photos(
            q, st, limit=limit, log=log, page=page)
    dl = downloader or photo_mod.download_photo
    cache = {}
    used_urls = set()
    pool = []
    n_query = 0
    total_scenes = max(1, len(scenes or []))
    for i, sc in enumerate(scenes or []):
        if should_stop and should_stop():
            break
        sc = sc if isinstance(sc, dict) else {}
        text = str(sc.get("text") or "")
        est_dur = max(4.0, len(text) / 5.6 + 1.0)
        est_cuts = max(1, min(int(max_cuts or 4), int(math.ceil(est_dur / 5.5))))
        if per_scene is not None:
            need = max(1, min(int(max_cuts or 4), int(per_scene)))
        else:
            need = est_cuts
        if sc.get("summaryCard"):
            need = max(1, need - 1)          # 정리 도표 컷 몫
        qs = scene_photo_queries(sc, title=title, preset=preset)
        got = []
        for q in qs:
            if len(got) >= need:
                break
            for page in (1, 2):
                if len(got) >= need:
                    break
                key = (str(q), page)
                if key not in cache:
                    cache[key] = _search_once(searcher, q, s, 12, page)
                    n_query += 1
                for cand in cache[key]:
                    if len(got) >= need:
                        break
                    u = str((cand or {}).get("url") or "")
                    if not u or u in used_urls:
                        continue
                    dest = os.path.join(pdir, "scene_%03d_%02d.jpg" % (i + 1, len(got) + 1))
                    try:
                        dl(u, dest)
                    except Exception:
                        continue
                    if not os.path.isfile(dest):
                        continue
                    # v2.3.31 — 밝은 톤 우선: 너무 어두운 사진은 빼고 밝기를 기록한다
                    from . import pixabay as _pb
                    lv = _pb.image_luma(dest)
                    if lv is not None and lv < _pb.BRIGHT_MIN:
                        try:
                            os.remove(dest)
                        except Exception:
                            pass
                        continue
                    used_urls.add(u)
                    rec = {"query": q, "url": u, "path": dest,
                           "title": _clean_short(cand.get("title") or "", 80),
                           "creator": _clean_short(cand.get("creator") or "", 40),
                           "license": _clean_short(cand.get("license") or "", 30),
                           "source": _clean_short(cand.get("source") or "", 20),
                           "page": str(cand.get("page") or ""),
                           "brightness": lv}
                    rec["credit"] = photo_credit(rec)
                    got.append(rec)
        pool.append(got)
        if progress:
            progress((i + 1) * 100.0 / total_scenes,
                     "실사 사진 %d/%d장면 (%d장)" % (i + 1, total_scenes, sum(len(x) for x in pool)))
    n_photos = sum(len(x) for x in pool)
    empty = sum(1 for x in pool if not x)
    log("인포그래픽 실사 사진 풀: %d장 (장면 %d곳 · 빈 장면 %d · 검색어 %d · 합법 무료 스톡 · AI 그림 0회)"
        % (n_photos, len(pool), empty, n_query))
    return pool


def pool_summary(pool):
    pool = list(pool or [])
    n = sum(len(x or []) for x in pool)
    return "장면 %d곳 · 실사 사진 %d장 (합법 무료 스톡 · AI 그림 0회)" % (len(pool), n)


def placeholder_images(scenes, pool):
    """3단계 자리 채움 — 5단계에서 expand_cuts 로 실제 컷 이미지로 바뀐다."""
    out = []
    pool = list(pool or [])
    for i, sc in enumerate(scenes or []):
        row = pool[i] if i < len(pool) and isinstance(pool[i], list) else []
        first = row[0] if row else {}
        out.append({"path": str(first.get("path") or ""), "source": "infographic",
                    "credit": str(first.get("credit") or ""),
                    "title": _clean_short((sc or {}).get("heading") or "", 40),
                    "license": str(first.get("license") or ""), "page": str(first.get("page") or "")})
    return out


# ------------------------------------------------------------------ 도표 카드 (Pillow · 0원)
def _fit_wrapped(text, max_w, size, min_size=24, not_bold=False, max_lines=1):
    fp = _font_path(bold=not not_bold)
    probe = _probe_draw()
    s = int(size)
    while s > min_size:
        f = _load_font(fp, s)
        lines = _wrap_lines(probe, text, f, max_w, max_lines=max_lines)
        if len(lines) <= max_lines and all(probe.textlength(ln, font=f) <= max_w for ln in lines):
            return f, lines[:max_lines]
        s -= 2
    f = _load_font(fp, min_size)
    return f, _wrap_lines(probe, text, f, max_w, max_lines=max_lines)[:max_lines]


def _txt(d, xy, text, font, fill, anchor=None, stroke=0):
    kw = {"font": font, "fill": fill}
    if anchor:
        kw["anchor"] = anchor
    if stroke:
        kw["stroke_width"] = int(stroke)
        kw["stroke_fill"] = (0, 0, 0)
    d.text(xy, str(text or ""), **kw)


def _diag_bg(w, h):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (w, h), DIA_BG_TOP)
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / float(max(1, h - 1))
        c = tuple(int(DIA_BG_TOP[k] + (DIA_BG_BOT[k] - DIA_BG_TOP[k]) * t) for k in range(3))
        d.line([(0, y), (w, y)], fill=c)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse([w - 520, -260, w + 260, 520], fill=(246, 217, 18, 20))
    od.ellipse([-300, h - 420, 380, h + 260], fill=(60, 109, 250, 22))
    im = Image.alpha_composite(im.convert("RGBA"), ov).convert("RGB")
    return im, ImageDraw.Draw(im)


def render_diagram_card(kind, data, path, w=W, h=H):
    """깔끔한 다크 인포그래픽 도표 카드 — 정리(summary) · 핵심 숫자(number) · 핵심 문장(point)."""
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    data = data if isinstance(data, dict) else {}
    im, d = _diag_bg(w, h)
    sx = w / float(W)
    sy = h / float(H)
    mx = int(110 * sx)
    fp_b = _font_path(bold=True)
    probe = _probe_draw()
    # 좌상단 노란 핵심 라벨 (방구석인류식)
    label = _clean_short(data.get("label") or "", 22) or "핵심 포인트"
    f_lab = _load_font(fp_b, int(30 * sy))
    tw = probe.textlength(label, font=f_lab)
    bx, by = mx, int(42 * sy)
    d.rounded_rectangle([bx, by, int(bx + tw + 40 * sx), int(by + 56 * sy)], radius=int(10 * sy),
                        fill=DIA_ACCENT)
    _draw_text(d, (bx + int(20 * sx), by + int(11 * sy)), label, f_lab, (16, 22, 32))
    # 메인 카드
    cx0, cy0, cx1, cy1 = mx, int(168 * sy), w - mx, int(862 * sy)
    d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=int(34 * sy), fill=DIA_CARD,
                        outline=DIA_LINE, width=3)
    d.rounded_rectangle([cx0 + int(70 * sx), cy0 + int(44 * sy),
                         cx0 + int(70 * sx) + int(120 * sx), cy0 + int(56 * sy)],
                        radius=6, fill=DIA_ACCENT)
    if kind == "summary":
        title = str(data.get("title") or "핵심 정리")
        f_t, tlines = _fit_wrapped(title, (cx1 - cx0) - int(160 * sx), int(68 * sy), 34,
                                   max_lines=1)
        _draw_text(d, (cx0 + int(70 * sx), cy0 + int(72 * sy)), (tlines or [title])[0], f_t, DIA_WHITE)
        items = list(data.get("items") or [])
        active = int(data.get("active") or 0)
        n = max(1, len(items))
        top = cy0 + int(230 * sy)
        row_h = min(int(122 * sy), int((cy1 - int(50 * sy) - top) / float(n)))
        for i, it in enumerate(items):
            ry = top + i * row_h
            hi = (i + 1 == active)
            done = (i + 1 < active)
            if hi:
                d.rounded_rectangle([cx0 + int(50 * sx), ry - int(8 * sy),
                                     cx1 - int(50 * sx), ry + row_h - int(18 * sy)],
                                    radius=int(18 * sy), fill=(26, 40, 68),
                                    outline=DIA_ACCENT, width=3)
            cx = cx0 + int(126 * sx)
            cy = ry + (row_h - int(26 * sy)) / 2.0
            rr = int(30 * sy)
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                      fill=(DIA_ACCENT if (hi or done) else (60, 80, 114)))
            f_num = _load_font(fp_b, int(32 * sy))
            d.text((cx, cy - 2), str(i + 1), font=f_num,
                   fill=(16, 22, 32) if (hi or done) else DIA_MUTED, anchor="mm")
            fg = DIA_WHITE if hi else (DIA_SUB if done else DIA_MUTED)
            f_it, lines = _fit_wrapped(str(it), cx1 - cx - int(120 * sx), int(46 * sy), 28,
                                       max_lines=1)
            _draw_text(d, (cx + int(56 * sx), cy - int(30 * sy)),
                       (lines or [str(it)])[0], f_it, fg)
    elif kind == "number":
        num = str(data.get("number") or "")
        f_n, nlines = _fit_wrapped(num, (cx1 - cx0) - int(240 * sx), int(300 * sy), 80,
                                   max_lines=1)
        _txt(d, ((cx0 + cx1) // 2, cy0 + int(270 * sy)), (nlines or [num])[0], f_n,
             DIA_ACCENT, anchor="mm")
        d.rounded_rectangle([(cx0 + cx1) // 2 - int(90 * sx), cy0 + int(430 * sy),
                             (cx0 + cx1) // 2 + int(90 * sx), cy0 + int(442 * sy)],
                            radius=6, fill=DIA_ACCENT)
        text = str(data.get("text") or "")
        f_tx, txlines = _fit_wrapped(text, (cx1 - cx0) - int(200 * sx), int(62 * sy), 34,
                                     max_lines=2)
        yy = cy0 + int(478 * sy)
        for ln in txlines:
            _txt(d, ((cx0 + cx1) // 2, yy), ln, f_tx, DIA_WHITE, anchor="ma")
            yy += int(76 * sy)
        hd = _clean_short(data.get("heading") or "", 24)
        if hd:
            f_h = _load_font(fp_b, int(34 * sy))
            _txt(d, ((cx0 + cx1) // 2, cy1 - int(62 * sy)), hd, f_h, DIA_SUB, anchor="mm")
    else:  # point
        text = str(data.get("text") or data.get("title") or "")
        f_t, tlines = _fit_wrapped(text, (cx1 - cx0) - int(240 * sx), int(110 * sy), 44,
                                   max_lines=2)
        total_h = len(tlines) * int(128 * sy)
        yy = cy0 + int((cy1 - cy0 - total_h) / 2.0) - int(20 * sy)
        for ln in tlines:
            _txt(d, ((cx0 + cx1) // 2, yy), ln, f_t, DIA_WHITE, anchor="ma")
            yy += int(128 * sy)
        sub = _clean_short(data.get("sub") or data.get("heading") or "", 28)
        if sub:
            f_s = _load_font(fp_b, int(36 * sy))
            _txt(d, ((cx0 + cx1) // 2, cy1 - int(66 * sy)), sub, f_s, DIA_SUB, anchor="mm")
    f_foot = _load_font(_font_path(bold=False), int(22 * sy))
    d.text((mx, int(882 * sy)), "인포그래픽 도표 · 참고용 설명", font=f_foot, fill=DIA_MUTED)
    im.save(path, "PNG")
    return path


def render_photo_still(photo_path, out_path, scene=None, text="", point_label="", heading="",
                       number="", w=W, h=H):
    """실사 사진 한 컷 — 16:9 크롭 + 어두운 스크림 + 노란 핵심 라벨(+문장 속 큰 숫자)."""
    from PIL import ImageDraw
    from . import health as photo_mod
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    im = photo_mod.photo_canvas(photo_path, w, h)
    d = ImageDraw.Draw(im)
    fp_b = _font_path(bold=True)
    sx, sy = w / float(W), h / float(H)
    probe = _probe_draw()
    label = _clean_short(point_label, 20) or heading or "핵심 포인트"
    f_lab = _load_font(fp_b, int(34 * sy))
    tw = probe.textlength(label, font=f_lab)
    pad_x, pad_y = int(20 * sx), int(10 * sy)
    x0, y0 = int(92 * sx), int(42 * sy)
    bw, bh = int(tw + pad_x * 2), int(34 * sy + pad_y * 2 + 4)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=8, fill=YELLOW_BG)
    _draw_text(d, (x0 + pad_x, y0 + pad_y - 2), label, f_lab, BLACK_TXT)
    hd = _clean_short(heading, 22)
    if hd:
        f_h = _load_font(fp_b, int(30 * sy))
        hx, hy = x0 + bw + int(22 * sx), y0 + int(8 * sy)
        d.text((hx + 2, hy + 2), hd, font=f_h, fill=(0, 0, 0))
        d.text((hx, hy), hd, font=f_h, fill=WHITE, stroke_width=2, stroke_fill=(0, 0, 0))
    if number:
        f_n, nlines = _fit_wrapped(number, int(w * 0.66), int(160 * sy), 70, max_lines=1)
        nx, ny = int(100 * sx), int(640 * sy)
        d.text((nx + 4, ny + 4), (nlines or [number])[0], font=f_n, fill=(0, 0, 0))
        d.text((nx, ny), (nlines or [number])[0], font=f_n, fill=(255, 214, 0),
               stroke_width=4, stroke_fill=(0, 0, 0))
    im.save(out_path, "PNG")
    return out_path


def render_photo_overlay(out_path, scene=None, text="", point_label="", heading="",
                         number="", w=W, h=H):
    """v2.3.31 — 실사 동영상 컷 위에 겹쳐 쓸 투명 PNG(노란 핵심 라벨 + 제목 + 큰 숫자만).

    render_photo_still 의 글자 부분을 배경 사진 없이 투명 바탕에 그대로 그린다.
    """
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(out_path)))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fp_b = _font_path(bold=True)
    sx, sy = w / float(W), h / float(H)
    probe = _probe_draw()
    label = _clean_short(point_label, 20) or heading or "핵심 포인트"
    f_lab = _load_font(fp_b, int(34 * sy))
    tw = probe.textlength(label, font=f_lab)
    pad_x, pad_y = int(20 * sx), int(10 * sy)
    x0, y0 = int(92 * sx), int(42 * sy)
    bw, bh = int(tw + pad_x * 2), int(34 * sy + pad_y * 2 + 4)
    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=8, fill=YELLOW_BG)
    _draw_text(d, (x0 + pad_x, y0 + pad_y - 2), label, f_lab, BLACK_TXT)
    hd = _clean_short(heading, 22)
    if hd:
        f_h = _load_font(fp_b, int(30 * sy))
        hx, hy = x0 + bw + int(22 * sx), y0 + int(8 * sy)
        d.text((hx + 2, hy + 2), hd, font=f_h, fill=(0, 0, 0))
        d.text((hx, hy), hd, font=f_h, fill=WHITE, stroke_width=2, stroke_fill=(0, 0, 0))
    if number:
        f_n, nlines = _fit_wrapped(number, int(w * 0.66), int(160 * sy), 70, max_lines=1)
        nx, ny = int(100 * sx), int(640 * sy)
        d.text((nx + 4, ny + 4), (nlines or [number])[0], font=f_n, fill=(0, 0, 0))
        d.text((nx, ny), (nlines or [number])[0], font=f_n, fill=(255, 214, 0),
               stroke_width=4, stroke_fill=(0, 0, 0))
    im.save(out_path, "PNG")
    return out_path


def _pick_photo(remaining, text):
    """남은 사진 중 이 문장 키워드와 가장 잘 맞는 것 하나를 꺼낸다.

    v2.3.31 — 키워드가 맞는 사진들 중에서 밝은 톤(brightness)을 먼저 고른다.
    """
    if not remaining:
        return None
    terms = [t.lower() for t in sentence_terms(text, limit=4)]

    def _luma(r):
        try:
            return float((r or {}).get("brightness") or 0.0)
        except Exception:
            return 0.0

    if terms:
        matches = [i for i, r in enumerate(remaining)
                   if any(t in str((r or {}).get("query") or "").lower() for t in terms)]
        if matches:
            idx = max(matches, key=lambda i: _luma(remaining[i]))
            return remaining.pop(idx)
    idx = max(range(len(remaining)), key=lambda i: _luma(remaining[i]))
    return remaining.pop(idx)


def expand_cuts(scenes, narration_scenes, scene_plan, scene_photos, folder, gap=0.8,
                settings=None, log=print, progress=None, watermark=CHANNEL_WATERMARK,
                preset="", max_seg=None, min_seg=None, fallback_images=None, should_stop=None,
                videos=True, video_searcher=None, video_downloader=None):
    """v2.3.30 — 인포그래픽: 긴 장면을 대본 문장 경계로 3~5초 컷으로 나누고

    컷마다 다른 실사 사진(합법 무료 스톡)을 배정한다. 설명이 필요한 컷에만 도표 카드.
    v2.3.31 — Pixabay 실사 사진 + 실사 동영상 클립 혼합: 장면마다 두 번째 실사 컷 하나를
    실사 동영상 클립으로 바꾼다(동영상은 16:9 크롭 · 라벨은 투명 오버레이로 위에 얹는다).
    반환: (cut_images, cut_plan, info)
    """
    from . import multicut
    from . import pixabay as _pb
    max_seg = float(max_seg or multicut.MAX_SEG)
    min_seg = float(min_seg or multicut.MIN_SEG)
    scenes = list(scenes or [])
    nar_all = list(narration_scenes or [])
    scene_plan = list(scene_plan or [])
    out_dir = ensure_dir(os.path.join(folder, "인포그래픽_컷"))
    pool_all = list(scene_photos or [])
    cut_images, cut_plan, credits = [], [], []
    prev_path = ""
    n_photo = n_diag = n_video = 0
    stock_video_on = bool(videos and isinstance(settings, dict) and _pb.key_from(settings))
    vid_dir = ensure_dir(os.path.join(folder, "videos")) if stock_video_on else ""
    used_videos = set()
    cut_no = 0
    for i, scp in enumerate(scene_plan):
        if should_stop and should_stop():
            break
        sc = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        nar = nar_all[i] if i < len(nar_all) else {}
        pic = float(scp.get("duration") or 0.0)
        d = max(0.5, pic - gap - multicut.XFADE) if pic > 0 else float(nar.get("duration") or 4.0)
        segs = multicut.scene_cuts(nar, d, gap=gap, max_seg=max_seg, min_seg=min_seg)
        k = len(segs)
        photos = [dict(x) for x in (pool_all[i] if i < len(pool_all) and isinstance(pool_all[i], list) else [])
                  if isinstance(x, dict) and x.get("path") and os.path.isfile(str(x.get("path")))]
        summary = normalize_card(sc.get("summaryCard"))
        label = default_point_label(sc, i)
        heading = _clean_short(sc.get("heading") or "", 20) or "장면 %d" % (i + 1)
        subtitle = _clean_short(sc.get("chapter") or "", 16)
        if not photos and fallback_images and i < len(fallback_images) \
                and isinstance(fallback_images[i], dict):
            fb = str(fallback_images[i].get("path") or "")
            if fb and os.path.isfile(fb):
                # 실사 풀이 비었을 때만 옛 일러스트 한 컷을 살린다 (기본은 실사 우선)
                photos = [{"path": fb, "credit": "AI 일러스트", "license": "AI", "page": "",
                           "query": "", "title": heading}]
        # 컷 종류 배치: 실사 우선 + 설명이 필요한 1컷만 도표(정리 카드/핵심 숫자)
        kinds = ["photo"] * k
        if summary and k >= 2:
            kinds[k - 1] = "summary"
        elif k >= 3:
            for j, seg in enumerate(segs):
                if extract_number(seg.get("text") or ""):
                    kinds[j] = "number"
                    break
        if not photos:
            for j in range(k):
                if kinds[j] == "photo":
                    kinds[j] = "number" if extract_number(segs[j].get("text") or "") else "point"
        need_photos = sum(1 for x in kinds if x == "photo")
        extra_diag = max(0, need_photos - len(photos))
        if extra_diag:
            for j in range(k - 1, -1, -1):
                if extra_diag <= 0:
                    break
                if kinds[j] == "photo":
                    kinds[j] = "number" if extract_number(segs[j].get("text") or "") else "point"
                    extra_diag -= 1
        items = multicut.items_for_scene(scp, segs)
        photo_js = [jj for jj in range(k) if kinds[jj] == "photo"]
        vid_j = photo_js[1] if len(photo_js) >= 2 else None      # 장면당 두 번째 실사 컷 하나만 동영상
        for j in range(k):
            cut_no += 1
            seg = segs[j]
            text = seg.get("text") or ""
            kind = kinds[j]
            out_path = os.path.join(out_dir, "cut_%03d_%02d.png" % (i + 1, j + 1))
            rec_photo = None
            if kind == "photo":
                rec_photo = _pick_photo(photos, text)
                if rec_photo is None:
                    kind = "number" if extract_number(text) else "point"
                else:
                    try:
                        render_photo_still(rec_photo["path"], out_path, scene=sc, text=text,
                                           point_label=label, heading=heading,
                                           number=extract_number(text))
                    except Exception as ex:
                        log("인포그래픽 실사 컷을 그리지 못했습니다: %s" % str(ex)[:100])
                        rec_photo = None
                        kind = "number" if extract_number(text) else "point"
            # v2.3.31 — 실사 동영상 클립 한 컷(라벨·숫자는 투명 오버레이로 위에 얹는다)
            video_rec = None
            ov_path = ""
            if stock_video_on and kind == "photo" and rec_photo is not None and vid_j is not None and j == vid_j:
                try:
                    vq = scene_photo_queries(sc, preset=preset, extra_text=text)[:3]
                    video_rec = _pb.pick_video(vq, settings, vid_dir, "%03d_%02d" % (i + 1, j + 1),
                                               log=log, used=used_videos, searcher=video_searcher,
                                               downloader=video_downloader)
                except Exception as ex:
                    video_rec = None
                    log("인포그래픽 실사 동영상 검색을 건너뜁니다: %s" % str(ex)[:100])
                if video_rec:
                    ov_path = os.path.join(out_dir, "ov_%03d_%02d.png" % (i + 1, j + 1))
                    try:
                        render_photo_overlay(ov_path, scene=sc, text=text, point_label=label,
                                             heading=heading, number=extract_number(text))
                    except Exception as ex:
                        log("실사 동영상 위 라벨을 만들지 못해 사진 컷으로 남깁니다: %s" % str(ex)[:80])
                        video_rec = None
                        ov_path = ""
            if kind == "summary" and summary:
                nitems = max(1, len(summary.get("items") or []))
                active = nitems if k <= 2 else min(nitems, max(1, int(round((j + 1) * nitems / float(max(1, k - 1))))))
                try:
                    render_diagram_card("summary", {"title": summary.get("title") or "정리",
                                                    "items": summary.get("items") or [],
                                                    "active": active, "label": label,
                                                    "heading": heading}, out_path)
                except Exception as ex:
                    log("인포그래픽 정리 카드를 그리지 못했습니다: %s" % str(ex)[:100])
                    kind = "point"
            if kind == "number":
                render_diagram_card("number", {
                    "number": extract_number(text) or (label or "핵심"),
                    "text": key_phrase(text, 30) or heading,
                    "label": label, "heading": heading}, out_path)
            elif kind == "point":
                render_diagram_card("point", {
                    "label": label, "heading": heading, "sub": subtitle,
                    "text": key_phrase(text, 24) or heading}, out_path)
            # 연속 같은 그림 금지
            if out_path == prev_path:
                alt = os.path.join(out_dir, "cut_%03d_%02d_b.png" % (i + 1, j + 1))
                render_diagram_card("point", {"label": label, "heading": heading,
                                              "sub": subtitle,
                                              "text": key_phrase(text, 24) or heading}, alt)
                out_path = alt
            prev_path = out_path
            is_photo = bool(kind == "photo" and rec_photo)
            credit = (rec_photo or {}).get("credit") or ""
            rec_item = {"path": out_path, "source": "infographic",
                        "credit": credit or "인포그래픽 도표 (Pillow · 0원)",
                        "license": (rec_photo or {}).get("license") or "자체 제작",
                        "title": heading, "page": str((rec_photo or {}).get("page") or ""),
                        "scene": i, "part": j, "seg": seg["seg"],
                        "kind": "photo" if is_photo else kind, "text": text,
                        "photo": is_photo}
            if video_rec:
                n_video += 1
                rec_item["video"] = video_rec["path"]
                rec_item["video_url"] = str(video_rec.get("url") or "")
                rec_item["video_credit"] = str(video_rec.get("credit") or "")
                vcredit = "동영상: " + str(video_rec.get("credit") or "")
                if vcredit.strip() != "동영상:" and vcredit not in credits:
                    credits.append(vcredit)
            cut_images.append(rec_item)
            if is_photo:
                n_photo += 1
                if credit and credit not in credits:
                    credits.append(credit)
            else:
                n_diag += 1
            item = dict(items[j])
            item["image"] = out_path
            item["camera"] = camera_for(cut_no - 1)
            item.pop("video", None)
            if video_rec:
                item["video"] = video_rec["path"]
                dur_item = float(item.get("duration") or 0.0)
                if dur_item <= 0:
                    dur_item = float(seg["seg"]) + float(multicut.XFADE)
                item["cues"] = list(item.get("cues") or []) + [
                    {"png": ov_path, "start": 0.0, "end": round(max(0.2, dur_item - 0.05), 3),
                     "x": 0, "y": 0}]
            cut_plan.append(item)
        if progress:
            progress((i + 1) * 100.0 / max(1, len(scene_plan)),
                     "인포그래픽 다중 컷 %d/%d" % (i + 1, len(scene_plan)))
    rep = multicut.report(cut_plan)
    info = {"scenes": len(scene_plan), "cuts": rep["cuts"], "maxSeg": rep["maxSeg"],
            "avgSeg": rep["avgSeg"], "maxShot": rep["maxShot"], "dupes": rep["dupes"],
            "photos": n_photo, "diagrams": n_diag, "videos": n_video,
            "credits": credits, "aiImages": 0}
    return cut_images, cut_plan, info


def cut_summary(info):
    info = info or {}
    base = ("%d장면 → %d컷 (평균 %.1f초 · 최대 %.1f초 · 실사 %d컷 · 도표 %d컷 · 연속 중복 %d건 · AI 그림 %d장)"
            % (int(info.get("scenes") or 0), int(info.get("cuts") or 0),
               float(info.get("avgSeg") or 0.0), float(info.get("maxSeg") or 0.0),
               int(info.get("photos") or 0), int(info.get("diagrams") or 0),
               int(info.get("dupes") or 0), int(info.get("aiImages") or 0)))
    if int(info.get("videos") or 0) > 0:
        base += " · 실사 동영상 %d컷" % int(info.get("videos") or 0)
    return base
