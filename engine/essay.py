# -*- coding: utf-8 -*-
"""v2.3.34 — 📚 「교양·철학 만화 정리」 모드 (밝고 깔끔한 2D 웹툰·애니 선화 비교 정리).

성재님 2026-12-23 이클립스 영상(「신이 있다면 세상은 왜 이 모양일까 | 신관 12분 정리」)을 보내며
  "똑같이 만들수있어?" → "만화화면을 만들수있냐고" → "알고보면에 그런기능넣고"

 · 10~12분 비교 정리 대본: 강한 질문 후킹(예: 1755 리스본 대지진) → 7~9개 관점/챕터 차분한
   비교 → 여운 있는 마무리. 설명란 타임스탬프 챕터 목록은 장면에서 자동 생성한다.
 · 만화·일러스트 비주얼 프롬프트: 챕터 핵심 장면마다 영문
   `16:9 bright clean 2D webtoon anime style illustration ... no text, no speech bubbles, no watermark`.
 · 비용 0원/혼합 비주얼 파이프라인 (build_stills):
     1) 사용자가 지정한 로컬 일러스트 폴더 / 생성 이미지(핵심 챕터 컷) 1순위 자동 매핑
     2) Hugging Face 토큰이 있으면 선택형 무료 일러스트 생성 훅(실패하면 조용히 다음 단계)
     3) 나머지 보조 컷 — Wikimedia Commons 퍼블릭 도메인 명화·판화 + Pixabay 건축/자연 실사에
        통일된 밝고 따뜻한 웹툰·일러스트 톤 그레이딩(ESSAY_GRADE · apply_essay_grade)
 · 챕터 타이틀 카드 & 미니멀 하단 자막: 크림화이트 반투명 바 + 네이비 포인트 챕터 번호
   (예: `01 · 인격신`) — 본편 16:9 와 티저 쇼츠 9:16(v2.3.33 안전 구역) 모두 지원.
 · 성우는 기존 경로 그대로(Typecast 공식 API 용식/선택 보이스 · 20만 자 상한 가드 · Gemini/무료),
   BGM 은 무료 잔잔한 첼로/드론 경로(music.make_bgm style="doc" / "essay_calm")를 쓴다.

이 모듈은 순수 문자열·정규화·그리기만 둔다(서버·UI 없이 시험 가능).
"""
import html
import json
import os
import re
import urllib.parse
import urllib.request

from . import thumbnail as thumb_mod
from . import video as video_mod
from .util import ensure_dir, shorten_words

MODE = "essay"
DEFAULT_PRESET = "philosophy"
DEFAULT_CHANNEL_NAME = "알고보면 TV"
CHANNEL_HANDLE = "@algobomyeon_tv"
W, H = 1920, 1080
XFADE = 0.8
SUB_MARGIN_B = 24
SUB_LIMIT = 24
CHAPTER_CARD_SEC = 4.2
ESSAY_GRADE = video_mod.ESSAY_GRADE

# 2026-12-23 스타일 확정 — 밝고 깔끔한 2D 웹툰·애니 선화: 크림화이트 바 · 네이비 포인트 · 골드 액센트
SLATE = (24, 42, 78)          # 네이비 포인트(기존 이름 유지)
SLATE_LIGHT = (58, 78, 114)
CREAM = (255, 252, 244)        # 크림화이트 바
NAVY = (24, 42, 78)
NAVY_SOFT = (58, 78, 114)
GOLD = (232, 160, 56)
GOLD_BRIGHT = (245, 184, 80)
CHIP_BG = (255, 252, 244, 240)  # 크림화이트 반투명 칩
CHIP_LINE = (30, 52, 92, 240)   # 네이비 테두리
INK_TEXT = (22, 38, 68, 255)    # 네이비 글씨
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

# ------------------------------------------------------------------ 프리셋
PRESETS = {
    "philosophy": {
        "label": "신관·철학 비교 (이클립스식)",
        "desc": "강한 질문 하나를 7~9개 관점으로 차분히 비교 — 1755 리스본 대지진처럼 구체적 사건에서 시작",
        "topicHints": ["신이 있다면 세상은 왜 이 모양일까 — 신관 8가지 비교",
                       "1755 리스본 대지진 — 한 번의 재난이 만든 8개 관점",
                       "악은 왜 존재하는가 — 7개의 철학적 답 비교"],
    },
    "lisbon": {
        "label": "역사 사건 × 관점 비교",
        "desc": "한 사건을 둘러싼 서로 다른 해석을 만화 일러스트로 차분히 비교 정리",
        "topicHints": ["1755년 리스본 대지진 — 신은 어디 있었나",
                       "로마는 왜 멸망했을까 — 8명의 역사가가 남긴 답",
                       "흑사병이 유럽의 생각을 바꾼 방법"],
    },
    "freedom": {
        "label": "자유·행복 사상 비교",
        "desc": "자유·행복·공동체처럼 오래된 질문을 동서양 사상으로 나란히 비교",
        "topicHints": ["자유란 무엇인가 — 7명의 철학자가 말한 자유",
                       "행복은 쾌락인가 성취인가 — 고대부터 근대까지",
                       "왜 사람은 타인의 시선에 흔들리는가 — 8가지 관점"],
    },
    "science": {
        "label": "과학·우주 교양",
        "desc": "우주·생명·시간의 큰 질문을 차분한 비교 정리로 — 밝은 웹툰 일러스트가 잘 어울리는 주제",
        "topicHints": ["우주는 왜 이렇게 비어 있을까 — 7가지 우주론",
                       "시간은 실제로 흐르는가 — 8명의 물리학자",
                       "인간은 언제부터 '나'를 느꼈을까 — 의식의 7가지 설명"],
    },
}
PRESET_KEYS = tuple(PRESETS)
_PRESET_ALIAS = {"신관": "philosophy", "철학": "philosophy", "종교": "philosophy",
                 "리스본": "lisbon", "역사": "lisbon", "사건": "lisbon",
                 "자유": "freedom", "행복": "freedom", "사상": "freedom",
                 "과학": "science", "우주": "science", "교양": "science"}


def normalize_preset(preset, default=DEFAULT_PRESET):
    p = str(preset or "").strip().lower()
    if p in PRESETS:
        return p
    if p in _PRESET_ALIAS:
        return _PRESET_ALIAS[p]
    return default if default in PRESETS else DEFAULT_PRESET


def preset_label(preset):
    return PRESETS[normalize_preset(preset)]["label"]


def preset_topic_hints(preset):
    return list(PRESETS[normalize_preset(preset)]["topicHints"])


def preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in PRESETS.items()]


# ------------------------------------------------------------------ 챕터 기본 골격
# 프리셋별 8챕터 기본 틀 — AI 응답이 없거나 모자랄 때도 파이프라인이 멈추지 않는다.
CHAPTER_TEMPLATES = {
    "philosophy": [
        {"title": "질문", "sub": "왜 세상은 이 모양인가", "question": "세상의 모순은 어디서 오는가",
         "promptEn": "a lone philosopher standing on a cliff in bright afternoon sunlight looking down at a vast historic city of stone and warm sunlit glow",
         "artQueries": ["classical painting philosopher historic buildings warm sunlit glow", "baroque engraving stormy landscape"],
         "photoQueries": ["gothic cathedral interior bright warm sunlit glow", "dramatic storm clouds over old city"]},
        {"title": "인격신", "sub": "신은 사람을 빚어 만들었는가", "question": "인격을 가진 신이라면 이 고통을 왜 두는가",
         "promptEn": "a colossal stone statue of a robed creator holding a tiny human figure, broken cathedral arches, warm bright sunlight",
         "artQueries": ["baroque painting creation of man religious", "classical engraving god creation cathedral"],
         "photoQueries": ["ancient stone statue cathedral interior", "gothic arch ruin dim light"]},
        {"title": "기계로서의 신", "sub": "세상은 정해진 시계처럼 돌아가는가", "question": "모든 것이 법칙대로라면 기적의 자리는 어디인가",
         "promptEn": "a giant brass clockwork mechanism floating inside a bright observatory, gears and pendulums, warm bright light",
         "artQueries": ["antique engraving astronomical clock observatory", "renaissance painting celestial sphere"],
         "photoQueries": ["antique clockwork mechanism bright", "old observatory dome night"]},
        {"title": "대지진 1755", "sub": "1755년 11월 1일, 리스본", "question": "성당이 무너지는 날 신은 어디 있었나",
         "promptEn": "the 1755 Lisbon earthquake shattering a cathedral nave, falling stone vaults, candle stands wobbling, clear morning air, tiny figures fleeing",
         "artQueries": ["Lisbon earthquake 1755 engraving", "baroque painting historic buildings cathedral fire"],
         "photoQueries": ["ruined gothic cathedral interior rubble", "warm sunlit glow church columns smoke"]},
        {"title": "악의 문제", "sub": "전능하다면 왜 막지 않는가", "question": "선한 신이 있어도 악은 왜 남는가",
         "promptEn": "a friendly allegorical figure of a thoughtful traveler seated on a grand marble throne of broken marble, single warm sunlight beam from above",
         "artQueries": ["classical painting allegory suffering bright", "engraving skeleton death and candle"],
         "photoQueries": ["white marble statue hall beam of light", "broken stone statue dusk"]},
        {"title": "자연의 신", "sub": "신은 법칙 너머에서만 작동하는가", "question": "세상의 질서 자체를 신이라 부를 수 있는가",
         "promptEn": "a vast storm over an ocean and mountain range, golden sunlight breaking through fluffy clouds, natural world as a living cathedral",
         "artQueries": ["romantic landscape painting storm ocean light", "engraving mountain range clouds dramatic"],
         "photoQueries": ["dramatic storm ocean cliffs golden light", "mountain valley sunbeams fluffy clouds"]},
        {"title": "인간의 신", "sub": "신을 만든 것은 인간인가", "question": "사람은 왜 빈 하늘에 신을 그려 넣는가",
         "promptEn": "a small crowd of villagers painting a huge mural of a divine figure on a cracked church wall by bright lantern light, bright 2D webtoon style",
         "artQueries": ["painting villagers church interior bright lantern light", "engraving people procession old town night"],
         "photoQueries": ["old church wall mural candle", "bright village street morning"]},
        {"title": "침묵과 여운", "sub": "답하지 않는 하늘 앞에서", "question": "그래도 우리는 왜 계속 묻는가",
         "promptEn": "a solitary figure standing in a vast empty stone cathedral looking up at a single narrow shaft of amber light, dust in the air",
         "artQueries": ["painting solitary figure cathedral light", "classical engraving lonely figure ruined nave"],
         "photoQueries": ["empty gothic cathedral single light beam", "misty mountain dawn silence"]},
    ],
    "lisbon": [
        {"title": "그날 아침", "sub": "1755년 11월 1일, 만성절", "question": "왜 모두가 성당에 모여 있던 날이었나",
         "promptEn": "a crowded 18th century Lisbon church on a holy morning, warm sunlit glow and gilded altars, earthquake tremor beginning",
         "artQueries": ["Lisbon 18th century painting church interior", "baroque church interior engraving"],
         "photoQueries": ["baroque church interior golden altar", "old european cathedral candles"]},
        {"title": "지진", "sub": "첫 번째 재앙", "question": "땅이 흔들리자 도시는 무엇을 먼저 잃었나",
         "promptEn": "surprised crowds fleeing through collapsing 18th century stone streets, masonry falling, dust clouds",
         "artQueries": ["Lisbon earthquake 1755 engraving", "painting city fire historic buildings 18th century"],
         "photoQueries": ["ancient stone historic buildings rubble", "old european town street storm bright"]},
        {"title": "불", "sub": "두 번째 재앙", "question": "성탄 촛불은 왜 도시를 태웠나",
         "promptEn": "a great fire consuming the roofs of Lisbon in the evening reflected on the Tagus river, ships and churches glowing orange",
         "artQueries": ["great fire of Lisbon painting", "engraving city fire river night"],
         "photoQueries": ["river city night lights fire orange", "old harbour dusk flames"]},
        {"title": "파도", "sub": "세 번째 재앙", "question": "바다는 왜 강처럼 도시로 들어왔나",
         "promptEn": "a giant bright tsunami wave crashing over a 18th century harbour, tall ships lifted, seagulls flying, bright blue sky and warm sunlight",
         "artQueries": ["great wave painting engraving harbour", "stormy sea painting shipwreck"],
         "photoQueries": ["huge ocean wave harbour storm", "crashing sea wall dusk"]},
        {"title": "원인", "sub": "사람들은 무엇을 탓했나", "question": "재난의 이유를 성자와 죄에서 찾으려 했다",
         "promptEn": "a robed preacher pointing at the historic city from a stone pulpit, worried townspeople listening, ash in the air",
         "artQueries": ["baroque painting preacher sermon crowd", "engraving preacher historic city"],
         "photoQueries": ["old stone pulpit church bright", "historic stone church columns"]},
        {"title": "볼테르", "sub": "신은 왜 침묵하는가", "question": "낙관적 세계관의 주춧돌이 흔들렸다",
         "promptEn": "an 18th century writer with a quill at a bright sunlit desk facing a window of storm and fire, bright 2D webtoon style",
         "artQueries": ["18th century writer portrait painting", "engraving scholar candle desk"],
         "photoQueries": ["old writing desk candle quill", "bright sunlit study window night"]},
        {"title": "루소", "sub": "신이 아닌 사람을 묻다", "question": "우리와 도시가 더 잘 대비했어야 했다",
         "promptEn": "a philosopher standing amid historic buildings watching survivors build wooden shelters, grey morning light and amber lanterns",
         "artQueries": ["painting historic buildings survivors rebuilding", "engraving people rebuilding town"],
         "photoQueries": ["stone ruin reconstruction dawn", "old tools timber scaffold dusk"]},
        {"title": "남은 질문", "sub": "이성과 신앙 사이에서", "question": "재난 이후 우리는 어떻게 세상을 이해했나",
         "promptEn": "a rebuilt stone plaza at dawn with a single gold sundial casting a long shadow, far city silhouette, clear blue sky",
         "artQueries": ["engraving 18th century city square sundial", "classical painting sunlit plaza"],
         "photoQueries": ["old european square dawn light", "sundial shadow cobblestone morning"]},
    ],
    "freedom": [
        {"title": "질문", "sub": "자유는 무엇인가", "question": "하고 싶은 대로 하는 것이 자유인가",
         "promptEn": "a lone figure standing at a fork of two torchlit stone roads under a clear blue sky, bright 2D webtoon style",
         "artQueries": ["classical painting traveler crossroads bright", "engraving allegory road torch"],
         "photoQueries": ["old stone road fork mist dusk", "stone archway torch light night"]},
        {"title": "욕망의 자유", "sub": "쾌락주의적 답", "question": "욕망을 따르는 삶은 어디까지 자유인가",
         "promptEn": "a lavish ancient feast hall with golden cups and candles, a masked figure walking away into the sunlight",
         "artQueries": ["baroque painting feast banquet warm sunlit glow", "engraving ancient banquet hall"],
         "photoQueries": ["ancient feast hall warm sunlit glow bright", "golden goblet candle still life"]},
        {"title": "법칙 아래의 자유", "sub": "스토아·법가적 답", "question": "법을 따르는 것이 오히려 자유일 수 있는가",
         "promptEn": "a stern philosopher measuring a stone column beside a glowing golden law scroll, bright colonnade",
         "artQueries": ["classical painting philosopher stoic columns", "engraving ancient law scroll"],
         "photoQueries": ["ancient stone columns bright light", "old library scrolls candle"]},
        {"title": "스스로 벌하는 자유", "sub": "도덕 법칙과 양심", "question": "아무도 안 볼 때 법이 되는 것은 무엇인가",
         "promptEn": "a person alone in a bright clean room facing a single mirror glowing amber, severe and quiet, bright 2D webtoon style",
         "artQueries": ["classical painting mirror reflection bright", "engraving philosopher mirror room"],
         "photoQueries": ["old mirror candle bright clean room", "empty chair desk single lamp"]},
        {"title": "공동체의 자유", "sub": "계약과 일반의지", "question": "자유는 혼자만의 것이 아니라고 할 때",
         "promptEn": "a circle of citizens signing a large parchment at a wooden table lit by golden lanterns, town hall interior",
         "artQueries": ["painting citizens oath ceremony", "engraving town hall assembly parchment"],
         "photoQueries": ["antique parchment table candle", "old stone hall lanterns"]},
        {"title": "노동과 소외", "sub": "자유로운 노동이란", "question": "일하는 사람은 언제 자기 일에서 멀어지는가",
         "promptEn": "a huge bright workshop with a single small worker holding a golden lantern among towering gears, late 19th century",
         "artQueries": ["19th century painting factory workers bright", "engraving industrial machine hall"],
         "photoQueries": ["old factory gears bright smoke", "industrial window light dust"]},
        {"title": "익명의 군중", "sub": "대중 속의 자유", "question": "사람은 언제 혼자이면서 군중이 되는가",
         "promptEn": "a vast crowd of faceless figures in colorful cloaks crossing a bridge toward a distant gold light, mist",
         "artQueries": ["painting crowd bridge bright mist", "engraving march crowd procession"],
         "photoQueries": ["bridge fog crowd bright silhouette", "old street crowd dusk lamps"]},
        {"title": "다시 묻다", "sub": "자유는 실행의 문제", "question": "그래서 오늘 우리는 어떻게 자유로워지는가",
         "promptEn": "an open stone doorway at dawn with warm golden light spilling onto a sunlit floor, a faint human silhouette beyond",
         "artQueries": ["classical painting open door light", "engraving doorway dawn light"],
         "photoQueries": ["old stone doorway dawn light", "open gate sunrise mist"]},
    ],
    "science": [
        {"title": "질문", "sub": "우주는 왜 이렇게 비어 있을까", "question": "빈 공간이 이토록 많은 이유는 무엇인가",
         "promptEn": "a tiny glowing human observatory dome on a vast sunny mountain under an exploding field of stars, warm window sunlight",
         "artQueries": ["antique engraving star chart observatory", "classical painting night sky stars"],
         "photoQueries": ["observatory dome night stars", "milky way mountain silhouette"]},
        {"title": "시계 태엽", "sub": "정밀한 우주", "question": "우주는 정해진 법칙대로만 움직이는가",
         "promptEn": "enormous brass gears and astrolabe rings turning inside a bright white marble observatory hall, golden light through slots",
         "artQueries": ["antique engraving astrolabe clockwork", "renaissance painting celestial mechanism"],
         "photoQueries": ["old brass astrolabe bright", "antique clock mechanism macro"]},
        {"title": "빅뱅", "sub": "하나의 시작", "question": "모든 것이 한 점에서 시작했다면 그 전은 무엇인가",
         "promptEn": "a blinding golden point of light expanding inside a bright starry sky, cracks of cosmic dust and ink lines",
         "artQueries": ["engraving cosmic creation light engraving", "baroque painting divine light bright"],
         "photoQueries": ["nebula space telescope stars", "clear blue sky explosion star cluster"]},
        {"title": "양자", "sub": "확률의 세계", "question": "관측하기 전에는 아무것도 정해지지 않는다면",
         "promptEn": "a scientist in an old stone laboratory watching a single glowing particle split like ink in clear water, amber glow",
         "artQueries": ["alchemist laboratory painting bright", "engraving scholar laboratory instruments"],
         "photoQueries": ["old laboratory glass flasks bright", "ink drop water amber light"]},
        {"title": "시간", "sub": "흐르는 것인가", "question": "시간은 실제로 흐르는가, 아니면 우리가 만든 순서인가",
         "promptEn": "a giant hourglass with golden sand falling through a bright gothic hall, broken clock faces floating in soft light",
         "artQueries": ["classical painting hourglass vanitas", "engraving time clock historic buildings"],
         "photoQueries": ["antique hourglass bright candle", "old clock tower night"]},
        {"title": "생명", "sub": "어디서 시작되었나", "question": "죽은 물질은 어떻게 스스로를 복제하게 되었나",
         "promptEn": "a primeval bright blue ocean with a glowing golden spark under the waves, microscopic chains of light forming, dramatic bright 2D webtoon line art",
         "artQueries": ["painting primeval ocean storm", "engraving sea creatures deep ocean"],
         "photoQueries": ["bright blue ocean waves", "underwater bubbles light blue"]},
        {"title": "의식", "sub": "나는 왜 나인가", "question": "뇌의 전기 신호가 어떻게 '나'를 느끼는가",
         "promptEn": "a human head silhouette in profile filled with a bright starry galaxy and tiny golden neural constellations, bright 2D webtoon style",
         "artQueries": ["anatomy engraving brain head profile", "renaissance drawing human head"],
         "photoQueries": ["colorful abstract neural network", "silhouette head stars night"]},
        {"title": "남은 질문", "sub": "우리는 왜 계속 묻는가", "question": "우주를 이해하는 존재가 우주 안에 있다는 것",
         "promptEn": "a lone figure on a bright shore watching a thin golden dawn over a mirror-calm sea and a single bright star",
         "artQueries": ["romantic painting lone figure sea dawn", "engraving shore starry night"],
         "photoQueries": ["lone figure shore dawn star", "calm bright sea first light"]},
    ],
}


def _preset_templates(preset):
    return CHAPTER_TEMPLATES.get(normalize_preset(preset)) or CHAPTER_TEMPLATES[DEFAULT_PRESET]


# ------------------------------------------------------------------ 대본 규칙
ESSAY_SCRIPT_RULES = """당신은 한국 유튜브 '교양·철학 만화 정리' 채널의 메인 작가입니다. 이클립스(Eclipse)식 「질문 하나를 7~9개 관점으로 차분히 비교하는 10~12분 정리」 영상을 씁니다.
시청자가 첫 15초에 "어, 이 질문은 나도 해 봤는데" 하고 멈추고, 끝까지 듣고 나면 "관점이 이렇게 갈리는구나" 하고 정리되어 고개를 끄덕이게 만드는 것이 목표입니다.

[첫 30초 — 강한 질문 후킹]
- 첫 문장은 인사·정의·연도 나열이 아니라 구체적 장면 하나다. (예: "1755년 11월 1일 아침, 리스본의 성당들은 사람들로 가득했습니다.")
- 첫 3문장 안에 '누구나 한 번쯤 품었을 큰 질문'을 하나 던진다. (예: "신이 있다면, 세상은 왜 이 모양일까요?")
- 답은 주지 않는다. 영상은 이 질문을 7~9개의 서로 다른 관점으로 비춰 보는 여정이다.
- 예시는 형태만 참고하고 주제에 맞게 새로 쓴다. 예시 문장을 그대로 쓰지 않는다.

[7~9개 관점/챕터 — 차분한 비교]
- 영상은 7~9개의 챕터로 나뉜다. 각 챕터는 **하나의 관점**만 맡는다. 앞 챕터의 관점을 반박하는 관점을 자연스럽게 이어 배치한다.
- 각 챕터는 이 순서로 흐른다: ① 이 관점의 한 문장 주장 → ② 누가·언제·어떤 상황에서 나온 생각인지 → ③ 구체적 장면·비유·사례 → ④ 이 관점이 설명하는 것과 못 하는 것 한 줄 → ⑤ 다음 관점으로 넘기는 다리 문장.
- 관점의 이름은 짧게 부른다. (예: '인격신', '기계로서의 신', '자연의 신', '악의 문제')
- 감정적으로 몰아붙이지 않는다. "틀렸다·옳다"를 단정하지 않고 "이 관점은 이것을 이렇게 봅니다"로 차분히 비교한다.
- 어느 관점도 조롱·비하하지 않는다. 종교·철학·사상은 '관점'으로 소개하고, 신자를 공격하거나 특정 종교를 옹호·선동하지 않는다.
- 특정 인물의 말을 직접 인용할 때는 널리 알려진 것만 쓰고, 확실하지 않으면 "…라고 설명했습니다"로 요약한다. 없는 발언·저서·수치를 지어내지 않는다.

[말투 — 성우가 읽는 차분한 해설]
- 담담한 존댓말 설명체: "~입니다", "~라고 봅니다", "~일 것입니다". 딱딱한 보고서체는 금지.
- 한 문장은 25자 안팎, 길어도 45자를 넘기지 않는다. 세 문장에 한 번은 10자 안팎의 짧은 문장으로 호흡을 끊는다.
- 보고서체·번역투 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "이와 같이".
- AI 상투어 금지: "충격적입니다", "경악을 금치 못합니다", "놀랍게도", "지금부터 알아보겠습니다", "살펴보겠습니다", "여러분", "운명의 장난", "결론적으로".
- 추상 요약 금지. "상황은 심각했습니다" 대신 그 장소의 빛·온도·소리·사물을 하나 보여 준다. (예: "촛불이 하나씩 꺼졌습니다.")
- 장면마다 소리·빛·온도·질감 중 최소 하나를 넣는다.

[알고리즘 — 이탈 방지]
- 30%마다 새 질문을 하나 심고, 다음 챕터에서 회수한다.
- 40~60% 지점에서 한 번 크게 뒤집는다. 앞 관점이 놓친 것을 꺼내는 반전. (예: "그런데 문제는 그 다음이었습니다.")
- 같은 표현·같은 문장 구조를 반복하지 않는다. "그런데"도 세 번 넘게 쓰지 않는다.
- 마지막 챕터는 이 편의 질문을 정리하면서, 정답을 주지 않고 여운 있는 질문으로 닫는다. 오늘 시청자의 삶과 연결하는 한 줄을 자연스럽게 넣는다.
- 마지막 문장은 "시청해 주셔서 감사합니다", "구독과 좋아요 부탁드립니다", "다음 영상에서 만나요" 같은 마무리 인사 금지. 다음 편을 궁금하게 하는 여운·질문으로 끝낸다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다(마지막 문장도 마침표·물음표로 끝난다).

[분량]
- 10~12분 분량: 전체 3,400~3,800자 안팎. 장면 수는 설계도에 주어진다. 장면 사이가 매끄럽게 이어지게 쓴다.
- 장면 제목·번호("1장", "다음 장면에서는")를 읽지 않는다. 챕터 제목을 기계적으로 읽지 말고 이야기 속에서 자연스럽게 언급한다.

[출력]
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운(**, ##) 금지.
- 숫자는 말하듯 읽는다. (예: 1755년 → 천칠백오십오년)
"""

PRESET_RULES = {
    "philosophy": ("- 신관·철학 비교 프리셋: '신이 있다면 왜 세상은 이 모양인가' 같은 큰 질문을 "
                   "인격신·기계로서의 신·자연의 신·악의 문제 같은 관점들로 차분히 비춘다. "
                   "특정 종교를 옹호하거나 공격하지 않고, 관점의 강점과 한계를 함께 말한다."),
    "lisbon": ("- 역사 사건 × 관점 비교 프리셋: 1755 리스본 대지진처럼 구체적 사건 하나를 중심에 두고, "
               "그 사건을 둘러싼 서로 다른 해석(신학·철학·과학·사회)을 차분히 비교한다. "
               "연도·지명·숫자는 [자료]에 있는 것만 쓴다."),
    "freedom": ("- 자유·행복 사상 비교 프리셋: 하나의 개념(자유·행복·공동체)을 여러 사상가의 관점으로 나란히 놓는다. "
                "어느 사상도 조롱하지 않고, 오늘의 삶과 연결하는 한 줄을 넣는다."),
    "science": ("- 과학·우주 교양 프리셋: 우주·시간·의식의 질문을 과학적 관점과 비유로 차분히 비교한다. "
                "확인된 이론과 가설을 구분하고, 수치는 [자료]에 있는 것만 쓴다."),
}

ESSAY_SERIES_RULES = """[시리즈·습관형 마무리 — 구독 전환 기준]
- 마지막 문장은 억지 '구독과 좋아요' 홍보가 아니라 **다음 편 예고 또는 이 시리즈의 다른 질문**으로 자연스럽게 잇는 1문장 클로징으로 끝낸다.
- 도입부와 마무리에서 오늘날 시청자의 삶·생각·습관과 연결되는 한 줄을 자연스럽게 넣는다.
- **[일상 체감 숫자 비유 — 필수]** 추상 수치만 말하지 말고 시청자가 바로 체감할 일상 비교로 바꿔 말한다. (예: "지름 3.2m" → "2.4평 원룸보다 작은 공간")
- 실제 문헌·사료·통계·연구명은 [자료]에 있는 것만 인용한다.
"""


def script_rules(preset=""):
    p = normalize_preset(preset)
    return (ESSAY_SCRIPT_RULES + "\n" + PRESET_RULES.get(p, "") + "\n" + ESSAY_SERIES_RULES)


def narration_hint(preset=""):
    p = normalize_preset(preset)
    return ("- 이 장면이 속한 챕터의 관점을 한 가지만 밀고 나간다: 주장 → 근거·장면 → 한계 → 다음 관점으로 넘기는 다리.\n"
            "- 화면에는 밝고 깔끔한 2D 웹툰풍 일러스트와 챕터 카드(`01 · 인격신`)가 뜬다. 화면을 읽지 말고 내용을 문장으로 풀어 준다.\n"
            "- 차분한 비교 톤: 어느 관점도 조롱·비난하지 않고, 단정 대신 '~라고 봅니다'로 말한다.\n"
            "- %s" % (PRESET_RULES.get(p, "").lstrip("- ").strip()))


# ------------------------------------------------------------------ 비주얼 프롬프트
# 2026-12-23 스타일 확정: 16:9 깔끔한 2D 웹툰·애니 선화 — 잉크 외곽선 · 단순 친근한 캐릭터 · 밝은 셀 채색
ESSAY_LOOK = ("16:9 bright clean 2D webtoon anime style illustration, crisp ink outlines, "
              "simple friendly characters, flat cel shading, warm cheerful colors, "
              "clean simple backgrounds, clear daylight, explanatory video art, high detail")
ESSAY_NEGATIVE = ("no text, no speech bubbles, no captions, no lettering, no watermark, no logo, "
                  "no signature, no frame border, no photorealistic photo, no 3d render, "
                  "no dark horror mood, no gritty realism, no blood")
ESSAY_SHOTS = ("wide establishing shot of %s",
               "atmospheric medium shot of %s",
               "symbolic low-angle view of %s",
               "over-the-shoulder view of %s")


def _clip(text, n):
    text = re.sub(r"\s+", " ", str(text or "")).strip(" ,.;")
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0].rstrip(" ,.;")
    return cut or text[:n]


def visual_prompt(chapter, i=0):
    """챕터 핵심 장면 → 영문 16:9 밝은 2D 웹툰·애니 선화 프롬프트 (700자 이내)."""
    ch = chapter if isinstance(chapter, dict) else {}
    base = str(ch.get("promptEn") or ch.get("prompt_en") or ch.get("imagePromptEn") or "").strip()
    if not base or not re.search(r"[A-Za-z]", base):
        base = "a bright friendly 2D webtoon illustration of a sunny town square and happy villagers"
    shot = ESSAY_SHOTS[i % len(ESSAY_SHOTS)] % _clip(base, 260)
    p = "%s, %s, %s" % (ESSAY_LOOK, shot, ESSAY_NEGATIVE)
    return p[:700].rstrip(" ,")


# ------------------------------------------------------------------ 그레이딩 (PIL)
def apply_essay_grade(im):
    """보조 컷(명화·판화·실사)을 밝고 깔끔한 따뜻한 웹툰·일러스트 톤으로 통일한다 (PIL · 0원).

    채도↑(1.12) · 대비↑(1.03) · 밝기↑(1.05) 뒤, 그림자→부드러운 네이비 / 하이라이트→크림색으로
    colorize 한 레이어를 12% 섞는다. 영상 최종 필터 ESSAY_GRADE 와 같은 방향의 색이다.
    """
    from PIL import Image, ImageEnhance, ImageOps
    im = im.convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Contrast(im).enhance(1.03)
    im = ImageEnhance.Brightness(im).enhance(1.05)
    gray = ImageOps.grayscale(im)
    colorized = ImageOps.colorize(gray, black=(46, 60, 86), mid=(150, 146, 130), white=(255, 250, 236))
    return Image.blend(im, colorized, 0.12)


def grade_file(src, dst):
    """이미지 파일에 ESSAY_GRADE 색을 입혀 저장."""
    from PIL import Image
    im = Image.open(src)
    im.load()
    out = apply_essay_grade(im)
    ensure_dir(os.path.dirname(os.path.abspath(dst)))
    if str(dst).lower().endswith((".jpg", ".jpeg")):
        out.save(dst, "JPEG", quality=92)
    else:
        out.save(dst, "PNG")
    return dst


# ------------------------------------------------------------------ 로컬 일러스트 우선 매핑
_NUM_PREFIX_RE = re.compile(r"^(?:ch|chapter|chap|scene|cut|일러스트|컷)?[\s_\-.·]*0*(\d{1,2})(?:[\s_\-.·]|$)", re.I)
_STOP_TOKENS = ("그리고", "이야기", "관점", "비교", "무엇", "왜", "어떻게", "우리", "그것", "다시", "질문")


def list_local_illustrations(folder):
    """로컬 일러스트 폴더의 이미지 파일 목록(정렬)."""
    if not folder or not os.path.isdir(folder):
        return []
    out = []
    for fn in sorted(os.listdir(folder)):
        full = os.path.join(folder, fn)
        if fn.startswith(".") or not os.path.isfile(full):
            continue
        if fn.lower().endswith(IMAGE_EXT):
            out.append(full)
    return out


def _chapter_tokens(ch):
    raw = " ".join([str(ch.get("title") or ""), str(ch.get("sub") or "")] +
                   [str(x) for x in (ch.get("keywords") or ch.get("localKeys") or [])])
    toks = [t for t in re.split(r"[^0-9A-Za-z가-힣]+", raw) if len(t) >= 2 and t not in _STOP_TOKENS]
    return toks


def map_local_illustrations(chapters, folder):
    """로컬 일러스트 폴더 → {챕터 번호: 파일 경로} 자동 매핑 (1순위).

    우선순위: ① 파일 이름 앞 번호(`01_…`, `ch01_…`, `1-…`)와 챕터 번호 → ② 파일 이름에
    챕터 제목/소제목 낱말 포함 → ③ 남은 파일을 남은 챕터 순서대로.
    """
    chapters = list(chapters or [])
    files = list_local_illustrations(folder)
    out = {}
    if not chapters or not files:
        return out
    used = set()
    ch_nos = []
    for i, ch in enumerate(chapters):
        try:
            no = int((ch or {}).get("no") or (i + 1))
        except Exception:
            no = i + 1
        ch_nos.append(no)
    # ① 번호 접두어
    for path in files:
        stem = os.path.splitext(os.path.basename(path))[0]
        m = _NUM_PREFIX_RE.match(stem.strip())
        if not m:
            continue
        try:
            num = int(m.group(1))
        except Exception:
            continue
        if num in ch_nos and num not in out:
            out[num] = path
            used.add(path)
    # ② 제목 낱말 매칭
    for ch, no in zip(chapters, ch_nos):
        if no in out:
            continue
        toks = [t.lower() for t in _chapter_tokens(ch)]
        if not toks:
            continue
        for path in files:
            if path in used:
                continue
            stem = os.path.splitext(os.path.basename(path))[0].lower()
            if any(t in stem or (len(t) >= 3 and t[:2] in stem) for t in toks):
                out[no] = path
                used.add(path)
                break
    # ③ 남은 파일을 순서대로
    rest_files = [p for p in files if p not in used]
    for no in ch_nos:
        if no in out or not rest_files:
            continue
        out[no] = rest_files.pop(0)
    return out


# ------------------------------------------------------------------ Hugging Face 선택 훅
HF_IMAGE_URL = "https://api-inference.huggingface.co/models/black-forest-labs/FLUX.1-schnell"


def hf_token(settings=None):
    return str((settings or {}).get("hfToken") or "").strip()


def hf_generate(prompt, out_path, settings=None, log=None, timeout=90):
    """Hugging Face 토큰이 있으면 무료 일러스트 1장 생성 (선택 · 실패하면 None → 안전 폴백)."""
    token = hf_token(settings)
    if not token:
        return None
    try:
        body = json.dumps({"inputs": str(prompt or "")[:700],
                           "parameters": {"width": 1280, "height": 720}}).encode("utf-8")
        req = urllib.request.Request(HF_IMAGE_URL, data=body, headers={
            "Authorization": "Bearer " + token, "Content-Type": "application/json",
            "User-Agent": "HistoryMaker/2.3.34 (essay; python-urllib)"})
        with urllib.request.urlopen(req, timeout=timeout) as res:
            raw = res.read()
        if len(raw) < 2000 or raw[:2] in (b"{", b"[", b"<"):
            raise RuntimeError("not an image response")
        from PIL import Image
        import io
        im = Image.open(io.BytesIO(raw))
        im.load()
        ensure_dir(os.path.dirname(os.path.abspath(out_path)))
        im.convert("RGB").save(out_path, "PNG")
        return out_path
    except Exception as ex:
        try:
            if log:
                log("Hugging Face 일러스트 생성을 건너뜁니다(%s) — 다음 무료 소스로" % str(ex)[:80])
        except Exception:
            pass
        return None


# ------------------------------------------------------------------ 무료 명화·판화 + 실사 검색
UA = "HistoryMakerEssay/2.3.34 (https://github.com/lsj1266/history-maker; python-urllib)"


def _http_get(url, timeout=18):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def _relevance(rec, query):
    toks = [w for w in re.split(r"[^a-z0-9가-힣]+", str(query or "").lower()) if len(w) >= 3]
    hay = " ".join(str(rec.get(k) or "") for k in ("title", "tags", "description")).lower()
    return sum(1 for t in toks if t in hay)


def search_commons_art(query, limit=8, timeout=18, page=1):
    """Wikimedia Commons 퍼블릭 도메인 명화·고전 판화 검색 (키 불필요 · 그림 제목도 허용)."""
    out = []
    offset = max(0, (int(page or 1) - 1) * int(limit))
    params = {"action": "query", "generator": "search",
              "gsrsearch": str(query) + " filetype:bitmap", "gsrnamespace": "6",
              "gsrlimit": str(max(1, min(20, int(limit)))), "prop": "imageinfo",
              "iiprop": "url|size|extmetadata|mime", "iiurlwidth": "1920", "format": "json"}
    if offset > 0:
        params["gsroffset"] = str(offset)
    d = json.loads(_http_get("https://commons.wikimedia.org/w/api.php?" +
                             urllib.parse.urlencode(params), timeout=timeout).decode("utf-8"))
    pages = (d.get("query") or {}).get("pages") or {}
    for pg in sorted(pages.values(), key=lambda x: x.get("index", 99)):
        ii = (pg.get("imageinfo") or [{}])[0]
        em = ii.get("extmetadata") or {}
        desc = html.unescape(re.sub(r"<[^>]+>", " ", str((em.get("ImageDescription") or {}).get("value") or "")))
        url = str(ii.get("thumburl") or ii.get("url") or "")
        mime = str(ii.get("mime") or "")
        if not url.lower().split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp")) or not mime.startswith("image/"):
            continue
        try:
            w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
        except Exception:
            w, h = 0, 0
        if w and h and (w < 800 or h < 450 or (w / float(h)) < 1.1):
            continue
        rec = {"query": query, "url": url,
               "title": str(pg.get("title") or "").replace("File:", "")[:80],
               "description": desc[:120],
               "tags": str((em.get("Categories") or {}).get("value") or "")[:160],
               "creator": html.unescape(re.sub(r"<[^>]+>", " ", str((em.get("Artist") or {}).get("value") or "")))[:40],
               "license": str((em.get("LicenseShortName") or {}).get("value") or "")[:30],
               "source": "wikimedia", "page": str(ii.get("descriptionurl") or ""),
               "width": w, "height": h}
        out.append(rec)
    out.sort(key=lambda r: -_relevance(r, query))
    return out[:limit]


def search_stock_photo(query, settings=None, limit=8, log=None, page=1):
    """Pixabay·Pexels 등 합법 무료 실사 (키 없으면 Openverse·Wikimedia 폴백)."""
    try:
        from . import health as health_mod
        return health_mod.search_photos(query, settings=settings, limit=limit, log=log, page=page)
    except Exception as ex:
        try:
            if log:
                log("실사 사진 검색을 건너뜁니다: %s" % str(ex)[:100])
        except Exception:
            pass
        return []


def _download(url, dest, timeout=25):
    from . import health as health_mod
    return health_mod.download_photo(url, dest, timeout=timeout)


def _call_search(fn, query, settings):
    try:
        return fn(query, settings) or []
    except TypeError:
        try:
            return fn(query) or []
        except Exception:
            return []
    except Exception:
        return []


# ------------------------------------------------------------------ 보드 정규화
def _s(value, limit=60):
    try:
        t = re.sub(r"\s+", " ", str(value or "")).strip()
    except Exception:
        t = ""
    return t[:limit]


def _norm_prompt_en(value, template=None, preset=""):
    v = re.sub(r"\s+", " ", str(value or "")).strip()
    if v and re.search(r"[A-Za-z]", v) and len(v.split()) >= 4:
        return _clip(v, 320)
    if template and template.get("promptEn"):
        return template["promptEn"]
    return "a bright friendly 2D webtoon illustration of a sunlit town square"


def _norm_queries(raw_art, raw_q, template=None):
    art = [str(x).strip() for x in (raw_art or []) if str(x or "").strip()]
    qs = [str(x).strip() for x in (raw_q or []) if str(x or "").strip()]
    if not art and template:
        art = list(template.get("artQueries") or [])
    if not qs and template:
        qs = list(template.get("photoQueries") or [])
    if not art:
        art = ["baroque painting warm sunlit glow cathedral", "classical engraving storm ocean"]
    if not qs:
        qs = ["gothic cathedral interior bright warm sunlit glow", "bright mountain landscape clear day"]
    return art[:3], qs[:3]


def normalize_chapter(raw, i=0, keyword="", preset=""):
    raw = raw if isinstance(raw, dict) else {}
    tpl = _preset_templates(preset)
    t = tpl[i % len(tpl)]
    no = i + 1
    title = _s(raw.get("title") or raw.get("name") or raw.get("chapter") or t["title"], 22)
    sub = _s(raw.get("sub") or raw.get("subtitle") or raw.get("desc") or t.get("sub") or "", 44)
    question = _s(raw.get("question") or raw.get("q") or t.get("question") or "", 80)
    prompt_en = _norm_prompt_en(raw.get("promptEn") or raw.get("prompt_en")
                                or raw.get("imagePromptEn"), t, preset)
    art_q, photo_q = _norm_queries(raw.get("artQueries"), None, t)
    qs = raw.get("queries") or raw.get("searchQueries") or []
    if isinstance(qs, str):
        qs = [qs]
    qs = [str(x).strip() for x in (qs or []) if str(x or "").strip()]
    if qs:
        # AI가 준 검색어가 있으면 첫 2개는 명화·판화, 나머지는 실사로 나눠 쓴다
        art_q = (qs[:2] + art_q)[:3]
        photo_q = (qs[2:] + photo_q)[:3]
    keywords = [str(x).strip() for x in (raw.get("keywords") or []) if str(x or "").strip()][:6]
    beats = raw.get("beats") if isinstance(raw.get("beats"), list) else []
    return {"no": no, "title": title, "sub": sub, "question": question,
            "label": chapter_label(no, title),
            "promptEn": prompt_en, "artQueries": art_q, "photoQueries": photo_q,
            "queries": (art_q[:1] + photo_q[:1]),
            "keywords": keywords, "beats": [str(b) for b in beats if str(b or "").strip()][:8]}


def chapter_label(no, title):
    try:
        n = int(no or 1)
    except Exception:
        n = 1
    n = max(1, min(99, n))
    return "%02d · %s" % (n, _s(title, 22) or ("챕터 %d" % n))


def _distribute(total, parts):
    total = max(int(total or 0), int(parts or 1))
    base, rem = divmod(total, parts)
    return [base + (1 if i < rem else 0) for i in range(parts)]


def normalize_board(raw, keyword="", n_scenes=0, preset=""):
    """AI 설계도 → {'title','hook','chapters':[...]} (챕터 7~9개)."""
    if not isinstance(raw, dict):
        return None
    if isinstance(raw.get("board"), dict):
        raw = raw["board"]
    chs = raw.get("chapters") or raw.get("essay") or raw.get("sections")
    if isinstance(chs, dict):
        chs = list(chs.values())
    if not isinstance(chs, list) or not chs:
        return None
    chapters = []
    for i, ch in enumerate(chs[:9]):
        chapters.append(normalize_chapter(ch, i, keyword, preset))
    if len(chapters) < 5:
        return None
    for i, ch in enumerate(chapters):
        ch["no"] = i + 1
        ch["label"] = chapter_label(ch["no"], ch["title"])
    board = {"title": _s(raw.get("title") or keyword or preset_label(preset), 60),
             "hook": _s(raw.get("hook") or raw.get("question") or "", 160),
             "chapters": chapters, "preset": normalize_preset(preset),
             "nScenes": int(n_scenes or 0), "fallback": False}
    if n_scenes:
        counts = _distribute(max(int(n_scenes), len(chapters)), len(chapters))
        board["beatCounts"] = counts
        for ch, c in zip(chapters, counts):
            ch["beatCount"] = c
    return board


def fallback_board(keyword="", preset="", n_scenes=0):
    p = normalize_preset(preset)
    tpl = _preset_templates(p)
    chapters = []
    for i, t in enumerate(tpl[:8]):
        chapters.append(normalize_chapter(t, i, keyword, p))
    board = {"title": keyword or PRESETS[p]["topicHints"][0],
             "hook": "", "chapters": chapters, "preset": p,
             "nScenes": int(n_scenes or 0), "fallback": True}
    if n_scenes:
        counts = _distribute(max(int(n_scenes), len(chapters)), len(chapters))
        board["beatCounts"] = counts
        for ch, c in zip(chapters, counts):
            ch["beatCount"] = c
    return board


def board_summary(board):
    chs = list((board or {}).get("chapters") or [])
    names = " · ".join(str(c.get("label") or c.get("title") or "") for c in chs[:4])
    return "챕터 %d개%s%s" % (len(chs), (" — " + names) if names else "",
                            " · 예시 기본 골격" if (board or {}).get("fallback") else "")


def board_to_scenes(board, keyword="", n_scenes=0):
    """챕터 보드 → 장면 목록(장면 수 = n_scenes 또는 챕터 수)."""
    chapters = list((board or {}).get("chapters") or [])
    if not chapters:
        return []
    n = int(n_scenes or 0)
    counts = list((board or {}).get("beatCounts") or [])
    if not counts or sum(counts) != (n or sum(counts)):
        total = max(n or len(chapters), len(chapters))
        counts = _distribute(total, len(chapters))
    out = []
    for ch, cnt in zip(chapters, counts):
        for b in range(max(1, int(cnt))):
            k = len(out)
            prompt = visual_prompt(ch, k)
            out.append({
                "no": k + 1,
                "heading": ch.get("title") or ("챕터 %d" % ch.get("no", 1)),
                "keyword_ko": ch.get("title") or keyword or "",
                "keyword_en": " ".join(ch.get("queries") or [])[:80],
                "imagePromptEn": prompt,
                "shot": "",
                "chapter_no": int(ch.get("no") or 1),
                "chapter_title": ch.get("title") or "",
                "chapter_sub": ch.get("sub") or "",
                "chapter_label": ch.get("label") or chapter_label(ch.get("no") or 1, ch.get("title") or ""),
                "essay_prompt": ch.get("promptEn") or "",
                "essay_queries": list(ch.get("queries") or []),
                "beat": b + 1,
                "beats": max(1, int(cnt)),
            })
    return out


# ------------------------------------------------------------------ 대본 프롬프트
def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules=""):
    p = normalize_preset(preset)
    extra = str(extra_rules or "").strip()
    hints = " / ".join(PRESETS[p]["topicHints"][:2])
    return f"""당신은 한국 유튜브 '교양·철학 만화 정리'(이클립스 스타일) 채널의 작가입니다. 아래 자료로 10~12분 비교 정리 영상의 설계도를 만든다.

[영상 길이] 약 {minutes}분(실제 10~12분 호흡), 장면 {n_scenes}개
[주제] {keyword}
[프리셋] {PRESETS[p]['label']} — {PRESETS[p]['desc']} (예: {hints})
[자료]
{facts}

[설계도 원칙]
- 강한 질문 후킹: 첫 문장(후킹)에 시청자가 "나도 해 봤는데" 하고 멈출 큰 질문이나 구체적 사건을 던진다. (예: "1755년 11월 1일, 리스본의 성당이 무너지던 아침이었습니다.")
- 챕터는 **7~9개**. 각 챕터는 하나의 관점만 맡고, 서로 다른 관점을 차분히 비교한다. 앞 관점을 뒤집는 관점을 자연스럽게 배치한다.
- 각 챕터에는 `title`(2~10자, 예: "인격신", "기계로서의 신", "대지진 1755", "악의 문제"), `sub`(소제목 12~30자), `question`(그 관점이 던지는 질문 한 문장)이 들어간다.
- 각 챕터에는 영문 `promptEn`(16:9 밝고 깔끔한 2D 웹툰·애니 설명 일러스트 묘사 20~35단어 — 사람·행동·장소·빛을 구체적으로. **글자·말풍선·간판 금지, 사진·3D 금지, 어둡고 잔혹한 분위기 금지**)을 쓴다. 예: "children and villagers running out of a sunlit Lisbon cathedral square, falling stone, clear morning light, friendly webtoon characters"
- 각 챕터에는 영문 검색어 `queries` 2~4개: 첫 1~2개는 Wikimedia 명화·고전 판화 검색어(예: "Lisbon earthquake 1755 engraving", "baroque painting historic cathedral"), 나머지는 Pixabay 건축/자연 실사 검색어(예: "gothic cathedral interior warm sunlit glow", "stormy ocean cliffs dusk").
- 수치·연도·인명·문헌은 [자료]에 있는 것만 쓴다. 없으면 지어내지 않고 관점의 구조로 설명한다.
- 특정 종교·사상을 조롱·선동하지 않는다.

[출력] JSON 하나만. 다른 말 금지.
{{
 "title": "클릭하고 싶은 한국어 제목 (28자 이내, 질문형·숫자형)",
 "hook": "첫 15초 후킹 문장 1~2개 (구체적 장면 + 큰 질문)",
 "chapters": [
   {{"title": "인격신", "sub": "신은 사람을 빚어 만들었는가",
     "question": "인격을 가진 신이라면 이 고통을 왜 두는가",
     "promptEn": "a friendly giant stone statue of a robed creator holding a tiny smiling human figure, clean bright cathedral arches, warm sunlight",
     "queries": ["baroque painting creation of man religious", "gothic cathedral interior warm sunlit glow"]}}
 ]
}}
{extra}
"""


# ------------------------------------------------------------------ 글꼴 · 그리기 도우미
def _font(size, bold=True):
    from PIL import ImageFont
    fp = thumb_mod.find_font(bold=bool(bold)) or thumb_mod.find_font(bold=False)
    if not fp:
        return None
    try:
        return ImageFont.truetype(fp, int(size))
    except Exception:
        return None


class _Probe:
    def textlength(self, text, font=None):
        try:
            return font.getlength(str(text))
        except Exception:
            b = font.getbbox(str(text))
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


def _fit_lines(d, text, max_w, size, max_lines=2, min_size=18, bold=True, max_h=None,
               pad_t=0.26, pad_b=0.30, gap=6):
    """max_w·max_lines·max_h 에 드는 가장 큰 글꼴과 줄 목록.

    v2.3.47 — 최소 글씨에서도 안 들어가면 더 줄이고(16→12), 그래도 안 되면 줄을 통째로
    버리지 않고 어절 경계까지만 보여 주며 마지막 줄에 … 를 붙인다.
    """
    s = int(size)
    while s >= int(min_size):
        f = _font(s, bold)
        if f is None:
            return None, []
        lines = _wrap(d, text, f, max_w, max_lines=max_lines + 2)
        if lines and len(lines) <= max_lines and all(d.textlength(ln, font=f) <= max_w + 0.5 for ln in lines):
            ths = []
            for ln in lines:
                bb = d.textbbox((0, 0), ln, font=f)
                ths.append((max(1, bb[3] - bb[1]), bb[1]))
            pt, pb = int(round(s * pad_t)), int(round(s * pad_b))
            total = sum(t + pt + pb for t, _ in ths) + gap * max(0, len(lines) - 1)
            if max_h is None or total <= max_h:
                return f, lines
        s -= 2
    for s2 in range(int(min_size) - 2, 11, -2):
        f = _font(s2, bold)
        if f is None:
            break
        lines = _wrap(d, text, f, max_w, max_lines=max_lines + 2)
        if lines and len(lines) <= max_lines and all(d.textlength(ln, font=f) <= max_w + 0.5 for ln in lines):
            ths = []
            for ln in lines:
                bb = d.textbbox((0, 0), ln, font=f)
                ths.append((max(1, bb[3] - bb[1]), bb[1]))
            pt, pb = int(round(s2 * pad_t)), int(round(s2 * pad_b))
            total = sum(t + pt + pb for t, _ in ths) + gap * max(0, len(lines) - 1)
            if max_h is None or total <= max_h:
                return f, lines
    f = _font(min_size, bold)
    if f is None:
        return None, []
    lines = _wrap(d, text, f, max_w, max_lines=None)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and d.textlength(last + "…", font=f) > max_w:
            sp = last.rfind(" ")
            last = last[:sp] if sp > 0 else last[:-1]
        lines[-1] = (last.rstrip() + "…") if last else "…"
    return f, lines


# ------------------------------------------------------------------ 챕터 타이틀 카드 (16:9)
def _slate_background(w, h):
    """밝고 깔끔한 크림·하늘 계단식 그라데이션 배경(PIL)."""
    from PIL import Image
    im = Image.new("RGB", (int(w), int(h)), CREAM)
    px = im.load()
    top = (236, 245, 255)
    bot = (255, 251, 242)
    for y in range(int(h)):
        t = y / float(max(1, int(h) - 1))
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        for x in range(0, int(w), 4):
            for k in range(4):
                if x + k < int(w):
                    px[x + k, y] = (r, g, b)
    return im


def _cover_rgb(im, w, h, darken=0.0):
    """배경 이미지를 16:9 로 채우고 밝고 따뜻하게 보정."""
    from PIL import Image, ImageEnhance, ImageOps
    base = ImageOps.fit(im.convert("RGB"), (int(w), int(h)), method=Image.LANCZOS)
    base = ImageEnhance.Brightness(base).enhance(1.04)
    base = ImageEnhance.Color(base).enhance(1.06)
    return base


def _chapter_bar_geometry(w, h):
    bar_w = int(w * 0.64)
    bar_h = int(min(280, max(190, h * 0.24)))
    x0 = (w - bar_w) // 2
    y0 = (h - bar_h) // 2
    return bar_w, bar_h, x0, y0


def _draw_chapter_bar(d, x0, y0, bar_w, bar_h, no, title, sub=""):
    """크림화이트 반투명 바 + 네이비 테두리·포인트 + `01 · 인격신` (그리기 공용)."""
    x1, y1 = x0 + bar_w, y0 + bar_h
    d.rounded_rectangle([x0, y0, x1, y1], radius=26, fill=CHIP_BG, outline=CHIP_LINE, width=4)
    d.rounded_rectangle([x0 + 26, y0 + 34, x0 + 38, y1 - 34], radius=5, fill=NAVY + (255,))
    kf = _font(int(max(18, bar_h * 0.15)), True)
    if kf:
        d.text((x0 + 68, y0 + 24), "CHAPTER", font=kf, fill=NAVY_SOFT + (235,))
    num_txt = "%02d" % max(1, int(no or 1))
    dot_txt = "  ·  "
    title_txt = _s(title, 22)
    size = int(max(30, bar_h * 0.34))
    f = None
    for sz in range(size, 22, -2):
        f = _font(sz, True)
        if f is None:
            break
        if d.textlength(num_txt + dot_txt + title_txt, font=f) <= bar_w - 150:
            size = sz
            break
    if f is None:
        f = _font(min(44, max(26, int(bar_h * 0.30))), True)
    ty = y0 + int(bar_h * 0.36)
    cx = x0 + 68
    w_num = d.textlength(num_txt, font=f) if f else 0
    w_dot = d.textlength(dot_txt, font=f) if f else 0
    w_title = d.textlength(title_txt, font=f) if f else 0
    if f:
        d.text((cx, ty), num_txt, font=f, fill=GOLD + (255,))
        d.text((cx + w_num, ty), dot_txt, font=f, fill=NAVY_SOFT + (255,))
        d.text((cx + w_num + w_dot, ty), title_txt, font=f, fill=INK_TEXT)
    if sub:
        sf = _font(int(max(20, bar_h * 0.135)), False) or _font(24, False)
        if sf:
            s_lines = _wrap(d, sub, sf, bar_w - 150, max_lines=1)
            sy = ty + int(size * 1.18)
            if s_lines:
                d.text((cx, sy), s_lines[0], font=sf, fill=NAVY_SOFT + (245,))
    return (cx, ty, cx + int(w_num + w_dot + w_title), ty + size)


def render_chapter_card_overlay(no, title, sub="", path=None, w=W, h=H):
    """오버레이용 챕터 타이틀 카드 — 카드 크기만의 투명 PNG (x,y 배치용)."""
    from PIL import Image, ImageDraw
    bar_w, bar_h, x0, y0 = _chapter_bar_geometry(w, h)
    im = Image.new("RGBA", (bar_w, bar_h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _draw_chapter_bar(d, 0, 0, bar_w, bar_h, no, title, sub)
    if path:
        ensure_dir(os.path.dirname(os.path.abspath(path)))
        im.save(path, "PNG")
    return {"path": path or "", "label": chapter_label(no, title),
            "x": int(x0), "y": int(y0), "w": int(bar_w), "h": int(bar_h),
            "box": (x0, y0, x0 + bar_w, y0 + bar_h)}


def render_chapter_card(no, title, sub="", path=None, w=W, h=H, bg=None, watermark=""):
    """챕터 타이틀 카드 — 크림화이트 반투명 바 + 네이비 포인트 `01 · 인격신`.

    bg: 배경 이미지 경로 또는 PIL Image(없으면 밝은 크림·하늘 그라데이션).
    반환: {path, label, box:(x0,y0,x1,y1), labelBox:(x0,y0,x1,y1), w, h}
    """
    from PIL import Image, ImageDraw
    w, h = int(w), int(h)
    label = chapter_label(no, title)
    if bg is not None:
        if isinstance(bg, str) and os.path.isfile(bg):
            bg = Image.open(bg)
        if hasattr(bg, "convert"):
            base = _cover_rgb(bg, w, h)
        else:
            base = _slate_background(w, h)
    else:
        base = _slate_background(w, h)
    im = base.convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    bar_w, bar_h, x0, y0 = _chapter_bar_geometry(w, h)
    label_box = _draw_chapter_bar(d, x0, y0, bar_w, bar_h, no, title, sub)
    if watermark:
        wf = _font(26, False)
        if wf:
            tw = d.textlength(watermark, font=wf)
            d.text((w - 60 - tw, h - 54), watermark, font=wf, fill=(24, 42, 78, 170))
    im = Image.alpha_composite(im, ov).convert("RGB")
    if path:
        ensure_dir(os.path.dirname(os.path.abspath(path)))
        im.save(path, "PNG")
    return {"path": path or "", "label": label, "box": (x0, y0, x0 + bar_w, y0 + bar_h),
            "labelBox": label_box, "w": w, "h": h}


# ------------------------------------------------------------------ 미니멀 하단 자막 (16:9)
def render_subtitle_png(text, path, parent_w=W, parent_h=H, size=46, max_w=None):
    """크림화이트 반투명 바 + 네이비 글씨 미니멀 자막 (2줄). → (경로, {x,y,w,h})."""
    from PIL import Image, ImageDraw
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    if max_w is None:
        max_w = int(parent_w * 0.76)
    probe = _probe()
    fp = None
    for sz in range(int(size), 29, -2):
        f = _font(sz, True)
        if f is None:
            break
        lines = _wrap(probe, raw, f, max_w, max_lines=2)
        if lines and len(lines) <= 2 and all(probe.textlength(ln, font=f) <= max_w for ln in lines):
            fp, size, fit_lines = f, sz, lines
            break
    if fp is None:
        fp = _font(32, True)
        fit_lines = _wrap(probe, raw, fp, max_w, max_lines=2) if fp else [raw]
    if fp is None or not raw:
        Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(path, "PNG")
        return path, {"x": 0, "y": parent_h - 8, "w": 8, "h": 8}
    asc, desc = fp.getmetrics()
    line_h = asc + desc + 2
    pad_x, pad_y = 40, 16
    tw = int(max(probe.textlength(ln, font=fp) for ln in fit_lines)) if fit_lines else 0
    bw, bh = tw + pad_x * 2 + 14, line_h * len(fit_lines) + pad_y * 2
    pad = 8
    im = Image.new("RGBA", (bw + pad * 2, bh + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([pad + 2, pad + 4, pad + bw + 1, pad + bh + 3], radius=18,
                        fill=(24, 42, 78, 46))
    d.rounded_rectangle([pad, pad, pad + bw - 1, pad + bh - 1], radius=18,
                        fill=CHIP_BG, outline=CHIP_LINE, width=3)
    d.rounded_rectangle([pad + 12, pad + 14, pad + 18, pad + bh - 15], radius=3,
                        fill=NAVY + (255,))
    y = pad + pad_y - 2
    for ln in fit_lines:
        tw_line = d.textlength(ln, font=fp)
        x = pad + 22 + (bw - 22 - tw_line) / 2.0
        d.text((x, y), ln, font=fp, fill=INK_TEXT)
        y += line_h
    im.save(path, "PNG")
    ox = max(0, (parent_w - bw) // 2 - pad)
    oy = max(0, parent_h - SUB_MARGIN_B - bh - pad)
    return path, {"x": ox, "y": oy, "w": bw, "h": bh}


# ------------------------------------------------------------------ 9:16 쇼츠 프레임 (v2.3.33 안전 구역)
def make_essay_frame(path, title="", subtitle="", badge="알고보면 교양",
                     w=720, h=1280, title_lines=2, subtitle_lines=2):
    """교양 만화 9:16 쇼츠 안전 구역 프레임 (투명 PNG · 720×1280) — v2.3.33 좌표 그대로.

    ① 배지 y >= 0.095H(122) · ② 제목 y = 0.14H~0.24H(179~307) · ③ 자막 박스 하단 <= 0.675H(864)
    · 가로 0.08W~0.84W(58~605). 크림화이트 반투명 칩 + 네이비 테두리·글씨 + 골드 액센트.
    """
    from PIL import Image, ImageDraw
    from . import shorts as shorts_mod
    w, h = int(w), int(h)
    zone = shorts_mod.vertical_safe_zone(w, h)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    info = {"path": path, "size": (w, h), "full": True, "media": (0, 0, w, h),
            "safe": zone, "badge": (0, 0, 0, 0), "title": (0, 0, 0, 0),
            "titleBoxes": [], "subtitle": (0, 0, 0, 0),
            "badgeText": str(badge or ""), "subtitleText": str(subtitle or ""),
            "titleText": str(title or "")}
    max_w = max(40, zone["right"] - zone["left"])
    ink = INK_TEXT
    ink_dim = NAVY_SOFT + (250,)
    chip = CHIP_BG
    line = CHIP_LINE

    # ① 배지 — ← 화살표 아래 (y >= badgeMinY)
    btxt = str(badge or "").strip()
    if btxt:
        bf = _font(24, True)
        if bf is not None:
            tw = draw.textlength(btxt, font=bf)
            bh = 46
            bx0, by0 = zone["left"], zone["badgeMinY"]
            bx1 = min(zone["right"], int(round(bx0 + tw + 54)))
            box = [bx0, by0, bx1, by0 + bh]
            draw.rounded_rectangle(box, radius=14, fill=chip, outline=line, width=2)
            draw.ellipse([bx0 + 12, by0 + bh // 2 - 6, bx0 + 24, by0 + bh // 2 + 6], fill=GOLD + (255,))
            draw.text((bx0 + 34, by0 + 9), btxt, font=bf, fill=ink)
            info["badge"] = tuple(box)

    # ② 상단 후킹 제목 — y = 0.14H ~ 0.24H, 가운데 정렬
    t_title = str(title or "").strip()
    if t_title:
        t_top = max(zone["titleTop"], int(info["badge"][3]) + 8 if info["badge"][3] else zone["titleTop"])
        t_max_h = max(24, zone["titleBottom"] - t_top)
        tf, tlines = _fit_lines(draw, t_title, max_w - 24, 34, max_lines=int(title_lines),
                                min_size=20, max_h=t_max_h, pad_t=0.24, pad_b=0.28, gap=6)
        boxes, ty = [], t_top
        if tf is not None and tlines:
            for ln in tlines:
                bb = draw.textbbox((0, 0), ln, font=tf)
                th, top = max(1, bb[3] - bb[1]), bb[1]
                tw = draw.textlength(ln, font=tf)
                pt, pb = int(round(tf.size * 0.24)), int(round(tf.size * 0.28))
                bw = min(max_w, int(round(tw + tf.size * 0.8)))
                cx = w / 2.0
                x0 = max(zone["left"], int(round(cx - bw / 2.0)))
                x1 = min(zone["right"], x0 + bw)
                box = [x0, ty, x1, min(zone["titleBottom"], ty + th + pt + pb)]
                draw.rounded_rectangle(box, radius=14, fill=chip, outline=line, width=2)
                draw.text(((x0 + x1 - tw) / 2.0, box[1] + pt - top), ln, font=tf, fill=ink)
                boxes.append(tuple(box))
                ty = box[3] + 6
            if boxes:
                info["titleBoxes"] = boxes
                info["title"] = (min(b[0] for b in boxes), boxes[0][1],
                                 max(b[2] for b in boxes), boxes[-1][3])

    # ③ 하단 자막 — 가로 0.08W~0.84W · 박스 하단 <= 0.675H
    t_sub = str(subtitle or "").strip()
    if t_sub:
        pad_x, pad_y, gap, bar_w, bar_gap = 18, 10, 4, 7, 9
        inner_w = max(60, max_w - 2 * pad_x - bar_w - bar_gap)
        max_h = max(20, zone["subBottom"] - zone["subTop"])
        sf, slines = _fit_lines(draw, t_sub, inner_w, 34, max_lines=int(subtitle_lines),
                                min_size=18, max_h=max_h, pad_t=0.26, pad_b=0.28, gap=gap)
        if sf is not None and slines:
            ths = []
            for ln in slines:
                bb = draw.textbbox((0, 0), ln, font=sf)
                ths.append((max(1, bb[3] - bb[1]), bb[1]))
            pt, pb = int(round(sf.size * 0.26)), int(round(sf.size * 0.28))
            bh = sum(th[0] + pt + pb for th in ths) + gap * max(0, len(slines) - 1)
            tw = max(draw.textlength(ln, font=sf) for ln in slines)
            bw = min(max_w, int(round(tw + 2 * pad_x + bar_w + bar_gap)))
            bx0 = int(round((w - bw) / 2.0))
            bx0 = max(zone["left"], min(bx0, zone["right"] - bw))
            bx1 = bx0 + bw
            by1 = zone["subBottom"]
            by0 = max(zone["subTop"], by1 - bh)
            box = (bx0, by0, bx1, by1)
            draw.rounded_rectangle(box, radius=18, fill=chip, outline=line, width=2)
            draw.rounded_rectangle([bx0 + 12, by0 + 12, bx0 + 12 + bar_w, by1 - 12],
                                   radius=3, fill=GOLD + (255,))
            cy = by0
            for ln, (th, top) in zip(slines, ths):
                lw = draw.textlength(ln, font=sf)
                lx = bx0 + bar_w + bar_gap + pad_x + (inner_w - lw) / 2.0
                draw.text((lx, cy + pt - top), ln, font=sf, fill=ink_dim)
                cy += th + pt + pb + gap
            info["subtitle"] = box
    ensure_dir(os.path.dirname(os.path.abspath(path)))
    img.save(path, "PNG")
    return info


# ------------------------------------------------------------------ 비주얼 파이프라인
def _fit_canvas_rgb(im, w=W, h=H):
    from PIL import Image, ImageOps
    return ImageOps.fit(im.convert("RGB"), (int(w), int(h)), method=Image.LANCZOS)


def _record(path, source, credit="", license_="", title="", page=""):
    return {"path": path, "source": source, "credit": credit, "license": license_,
            "title": title, "page": page}


def _credit_line(rec):
    src = {"wikimedia": "Wikimedia Commons", "pixabay": "Pixabay", "pexels": "Pexels",
           "unsplash": "Unsplash"}.get(str(rec.get("source") or ""), str(rec.get("source") or "무료 소재").title())
    bits = [b for b in (rec.get("title"), rec.get("creator"), rec.get("license"), src) if str(b or "").strip()]
    return " · ".join(str(b).strip() for b in bits)


def build_stills(board, scenes, folder, log=print, progress=None, watermark=DEFAULT_CHANNEL_NAME,
                 settings=None, art_searcher=None, stock_searcher=None, downloader=None,
                 generator=None, local_dir=None):
    """교양 만화 컷 목록을 만든다(장면 수만큼 · 1920×1080).

    우선순위: ① 로컬 일러스트 폴더의 핵심 챕터 컷 → ② Hugging Face 선택 훅(토큰 있을 때)
    → ③ Wikimedia 명화·판화 + Pixabay 건축/자연 실사(ESSAY_GRADE 그레이딩) → ④ 카드 폴백.
    반환: image plan 과 같은 모양의 기록 목록 [{path, source, credit, license, title, page}]
    """
    from PIL import Image, ImageDraw
    settings = settings or {}
    board = board if isinstance(board, dict) else {}
    chapters = list(board.get("chapters") or [])
    scenes = list(scenes or [])
    img_dir = ensure_dir(os.path.join(folder, "images"))
    art_search = art_searcher or (lambda q, s: search_commons_art(q, limit=8))
    stock_search = stock_searcher or (lambda q, s: search_stock_photo(q, s, limit=8, log=log))
    dl = downloader or _download

    ch_by_no = {}
    for i, ch in enumerate(chapters):
        try:
            ch_by_no[int(ch.get("no") or (i + 1))] = ch
        except Exception:
            ch_by_no[i + 1] = ch

    # ① 로컬 일러스트 폴더 (설정 → 영상 폴더의 일러스트/essay_local 순)
    cand_dirs = []
    if local_dir:
        cand_dirs.append(local_dir)
    if settings.get("essayIllustDir"):
        cand_dirs.append(str(settings.get("essayIllustDir")))
    cand_dirs += [os.path.join(folder, "일러스트"), os.path.join(folder, "essay_local")]
    ldir = ""
    for d in cand_dirs:
        if d and os.path.isdir(d):
            ldir = d
            break
    local_map = map_local_illustrations(chapters, ldir) if ldir else {}
    if ldir:
        log("로컬 일러스트 폴더: %s — %d/%d 챕터 매핑" % (ldir, len(local_map), len(chapters)))

    # 핵심 챕터 컷(1순위 로컬 / 2순위 HF 생성)
    key_img = {}
    hf_ok = bool(hf_token(settings)) and bool(settings.get("essayHfGen", True))
    gen = generator if generator is not None else (
        (lambda p, o: hf_generate(p, o, settings=settings, log=log)) if hf_ok else None)
    for no in sorted(ch_by_no):
        ch = ch_by_no[no]
        rec = None
        src_path = local_map.get(no)
        if src_path:
            rec = _record(src_path, "essay_local", "로컬 일러스트: " + os.path.basename(src_path),
                          "사용자 제공", os.path.basename(src_path), "")
        elif gen is not None:
            gp = os.path.join(img_dir, "essay_hf_%02d.png" % no)
            try:
                got = gen(visual_prompt(ch, 0), gp)
            except Exception as ex:
                log("무료 일러스트 생성 실패(챕터 %d): %s — 다음 소스로" % (no, str(ex)[:80]))
                got = None
            if got and os.path.isfile(str(got)):
                rec = _record(str(got), "essay_hf", "AI 일러스트 생성", "AI 생성", "챕터 %02d" % no, "")
        if rec:
            key_img[no] = rec

    # ② ③ 보조 컷 풀 — 명화·판화(art) + 실사(stock), 내려받은 즉시 ESSAY_GRADE
    pools = {}          # chapter_no -> [ {rec..., _file} ]
    used_urls = set()
    credits = []

    def _ensure_pool(no, want):
        pool = pools.setdefault(no, [])
        if len(pool) >= want:
            return pool
        ch = ch_by_no.get(no) or {}
        art_qs = list(ch.get("artQueries") or [])[:2]
        photo_qs = list(ch.get("photoQueries") or [])[:2]
        plan_qs = [(art_search, q) for q in art_qs] + [(stock_search, q) for q in photo_qs]
        for search_fn, q in plan_qs:
            if len(pool) >= want:
                break
            recs = _call_search(search_fn, q, settings)
            for rec in recs:
                if len(pool) >= want:
                    break
                url = str((rec or {}).get("url") or "").strip()
                if not url or url in used_urls:
                    continue
                used_urls.add(url)
                tag = "art" if search_fn is art_search else "stock"
                dest = os.path.join(img_dir, "essay_%s_%02d_%02d.jpg" % (tag, no, len(pool) + 1))
                try:
                    got = dl(url, dest)
                    if got and os.path.isfile(str(got)):
                        dest = str(got)
                except Exception:
                    continue
                if not os.path.isfile(dest):
                    continue
                try:
                    im = Image.open(dest)
                    im.load()
                    graded = apply_essay_grade(im)
                    _fit_canvas_rgb(graded).save(dest, "JPEG", quality=92)
                except Exception:
                    continue
                item = dict(rec)
                item.update({"_file": dest, "_kind": tag,
                             "_source": "essay_art" if tag == "art" else "essay_stock"})
                pool.append(item)
                line = _credit_line(rec)
                if line and line not in credits:
                    credits.append(line)
        return pool

    out = []
    n = len(scenes)
    used_idx = {}
    for i, sc in enumerate(scenes):
        try:
            no = int((sc or {}).get("chapter_no") or 1)
        except Exception:
            no = 1
        try:
            beat = int((sc or {}).get("beat") or 1)
        except Exception:
            beat = 1
        ch = ch_by_no.get(no) or {}
        dest = os.path.join(img_dir, "scene_%03d.jpg" % (i + 1))
        rec_out = None
        # 챕터 첫 컷 = 핵심 챕터 컷(로컬/HF) 1순위
        if beat == 1 and no in key_img:
            src = key_img[no]
            try:
                im = Image.open(src["path"])
                im.load()
                _fit_canvas_rgb(im).save(dest, "JPEG", quality=92)
                rec_out = _record(dest, src["source"], src.get("credit", ""), src.get("license", ""),
                                  src.get("title", ""), src.get("page", ""))
                rec_out["chapter"] = no
                rec_out["label"] = ch.get("label") or ("%02d" % no)
            except Exception as ex:
                log("핵심 챕터 컷을 읽지 못했습니다(%s) — 다음 소스로" % str(ex)[:80])
        # 보조 컷 — 무료 명화·판화 + 실사(그레이딩)
        if rec_out is None:
            idx = used_idx.get(no, 0)
            pool = _ensure_pool(no, idx + 1)
            if idx < len(pool):
                item = pool[idx]
                used_idx[no] = idx + 1
                rec_out = _record(item["_file"], item["_source"], item.get("creator") or "",
                                  item.get("license") or "", item.get("title") or "",
                                  item.get("page") or "")
                rec_out["chapter"] = no
                rec_out["label"] = ch.get("label") or ("%02d" % no)
        # 핵심 컷 재사용(보조 컷을 못 구했을 때) 또는 카드 폴백
        if rec_out is None and no in key_img:
            src = key_img[no]
            try:
                im = Image.open(src["path"])
                im.load()
                _fit_canvas_rgb(im).save(dest, "JPEG", quality=92)
                rec_out = _record(dest, src["source"], src.get("credit", ""), src.get("license", ""),
                                  src.get("title", ""), src.get("page", ""))
                rec_out["chapter"] = no
                rec_out["label"] = ch.get("label") or ("%02d" % no)
            except Exception:
                rec_out = None
        if rec_out is None:
            # 마지막 안전 폴백 — 크림화이트 챕터 카드 (절대 실패하지 않는다)
            card_path = os.path.join(img_dir, "essay_card_%03d.png" % (i + 1))
            try:
                render_chapter_card(no, ch.get("title") or (sc.get("heading") or "교양"),
                                    ch.get("sub") or "", path=card_path, w=W, h=H,
                                    watermark=watermark)
                rec_out = _record(card_path, "essay_card",
                                  "교양 만화 카드 직접 렌더링 (Pillow · 0원)", "자체 제작",
                                  ch.get("label") or "", "")
            except Exception:
                Image.new("RGB", (W, H), SLATE).save(dest, "JPEG", quality=92)
                rec_out = _record(dest, "essay_card", "교양 만화 기본 배경", "자체 제작", "", "")
            rec_out["chapter"] = no
        out.append(rec_out)
        if progress:
            progress((i + 1) * 100.0 / max(1, n), "교양 만화 컷 준비 %d/%d" % (i + 1, n))

    board["credits"] = credits[:20]
    n_local = sum(1 for r in out if r.get("source") == "essay_local")
    n_hf = sum(1 for r in out if r.get("source") == "essay_hf")
    n_art = sum(1 for r in out if r.get("source") == "essay_art")
    n_stock = sum(1 for r in out if r.get("source") == "essay_stock")
    n_card = sum(1 for r in out if r.get("source") == "essay_card")
    log("교양 만화 컷 %d장 완성 (로컬 %d · HF %d · 명화·판화 %d · 실사 %d · 카드 %d · 밝은 웹툰 톤 그레이딩)"
        % (len(out), n_local, n_hf, n_art, n_stock, n_card))
    try:
        from .util import write_json
        write_json(os.path.join(folder, "교양만화_설계.json"), board)
    except Exception:
        pass
    return out


def photo_credits(board):
    return [str(x) for x in ((board or {}).get("credits") or []) if str(x or "").strip()]


# ------------------------------------------------------------------ 오버레이 (챕터 카드 + 자막)
def sub_mod_build_cues(narration_scenes, **kw):
    from . import subtitle as sub_mod
    return sub_mod.build_cues(narration_scenes, **kw)


def chapter_markers(scene_plan, scenes):
    """설명란 타임스탬프 — 챕터가 바뀌는 지점마다 `01 · 인격신`."""
    scenes = list(scenes or [])
    out = []
    acc = 0.0
    last = None
    for i, scp in enumerate(scene_plan or []):
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        no = int(meta.get("chapter_no") or 1)
        title = meta.get("chapter_title") or meta.get("heading") or ("챕터 %d" % no)
        label = meta.get("chapter_label") or chapter_label(no, title)
        key = (no, title)
        if last is None or key != last:
            out.append({"t": int(round(acc)), "label": shorten_words(label, 30), "scene": i,
                        "sub": _s(meta.get("chapter_sub") or "", 40)})
            last = key
        acc += max(0.0, float((scp or {}).get("duration") or 0.0) - XFADE)
    if not out and scenes:
        m0 = scenes[0] if isinstance(scenes[0], dict) else {}
        out.append({"t": 0, "label": chapter_label(m0.get("chapter_no") or 1,
                                                    m0.get("chapter_title") or m0.get("heading") or "교양 만화"),
                    "scene": 0, "sub": ""})
    return out


def render_scene_overlays(scenes, narration_scenes, scene_plan, out_dir, chapters=None,
                          subs_on=True, tail=0.8, log=print, w=W, h=H, watermark=""):
    """장면별 오버레이: 챕터 타이틀 카드(챕터 시작 4.2초) + 미니멀 하단 자막 → {장면: [cue]}."""
    ensure_dir(out_dir)
    scenes = list(scenes or [])
    card_dir = ensure_dir(os.path.join(out_dir, "챕터"))
    sub_dir = ensure_dir(os.path.join(out_dir, "자막"))
    per_scene = []
    if subs_on:
        try:
            per_scene = sub_mod_build_cues(narration_scenes, gap=0.0, limit=SUB_LIMIT,
                                           tail=float(tail or 0.0)).get("scenes") or []
        except Exception as ex:
            log("교양 만화 자막 시간표를 만들지 못했습니다: %s" % str(ex)[:100])
            per_scene = []
    # 챕터 카드 PNG 는 챕터마다 1장
    card_cache = {}
    out = {}
    total_sub, total_card = 0, 0
    for i, scp in enumerate(scene_plan or []):
        dur = max(0.8, float((scp or {}).get("duration") or 0.0))
        meta = scenes[i] if i < len(scenes) and isinstance(scenes[i], dict) else {}
        no = int(meta.get("chapter_no") or 1)
        beat = int(meta.get("beat") or 1)
        rows = []
        if beat == 1:
            if no not in card_cache:
                cpath = os.path.join(card_dir, "chapter_%02d.png" % no)
                card_cache[no] = render_chapter_card_overlay(
                    no, meta.get("chapter_title") or meta.get("heading") or "교양",
                    meta.get("chapter_sub") or "", path=cpath, w=w, h=h)
            cd = card_cache[no]
            rows.append({"png": cd["path"], "start": 0.0,
                         "end": round(min(CHAPTER_CARD_SEC, max(0.6, dur - 0.15)), 3),
                         "x": int(cd["x"]), "y": int(cd["y"]), "fade": 0.45})
            total_card += 1
        if subs_on and i < len(per_scene):
            for j, c in enumerate(per_scene[i] or []):
                st = max(0.0, float(c.get("start") or 0.0))
                en = min(dur - 0.05, float(c.get("end") or (st + 1.0)))
                if en - st < 0.2:
                    continue
                p = os.path.join(sub_dir, "sub_%03d_%02d.png" % (i + 1, j + 1))
                _p, pos = render_subtitle_png(c.get("text") or "", p, parent_w=w, parent_h=h)
                rows.append({"png": p, "start": round(st, 3), "end": round(en, 3),
                             "x": int(pos["x"]), "y": int(pos["y"])})
                total_sub += 1
        out[i] = rows
    log("교양 만화 오버레이: 챕터 카드 %d장 · 하단 자막 %d줄 (크림화이트·네이비 바 · 0원 Pillow 합성)"
        % (total_card, total_sub))
    return out


# ------------------------------------------------------------------ 안내문 · 메타
ESSAY_AI_NOTICE = ("[안내] 본 영상의 만화풍 일러스트는 로컬 일러스트·무료 명화·판화·실사 소재를 "
                   "밝고 깔끔한 2D 웹툰·애니 선화 톤으로 통일해 구성했고, 목소리는 AI로 만들었습니다. 각 관점은 소개와 비교를 위한 "
                   "해설이며 특정 종교·사상을 옹호하거나 비판하지 않습니다.")
ESSAY_DISCLAIMER = ("※ 이 영상은 교양·철학·역사 이야기를 소개하는 참고 자료이며, 학술적·종교적 결론을 "
                    "대신하지 않습니다. 인용한 관점은 널리 알려진 해설을 바탕으로 재구성했습니다.")


def notices():
    return [ESSAY_DISCLAIMER, ESSAY_AI_NOTICE]


def ai_notice():
    return ESSAY_AI_NOTICE


def alt_title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목. '강한 질문형'"
            "(예: '신이 있다면 세상은 왜 이 모양일까'), '숫자 + 사건형'(예: '1755 리스본 대지진 — 8개의 관점'), "
            "'A vs B 비교형' 중 하나로 만든다. 각 32자 이내, 낚시·자극 표현 금지.")


def thumbnail_hint():
    return ("thumbnail_lines는 질문·핵심 관점을 담은 굵은 카피 1~2줄(각 10자 이내). "
            "예: '신은 어디 있나', '8개의 관점'. thumbnail_alt_lines에는 결이 다른 대체 카피 1~2줄. "
            "자극적 표현(충격·경악·소름)은 쓰지 않는다.")


def meta_prompt_extra():
    return ("- 이 영상은 밝고 깔끔한 2D 웹툰·애니풍 설명 일러스트로 큰 질문을 7~9개 관점으로 차분히 비교하는 교양·철학 정리 영상이다. "
            "제목·설명·태그에 '철학', '교양', '인문학', '신관', '만화', '비교' 같은 검색어를 자연스럽게 넣는다.\n"
            "- 특정 종교·사상을 비하하거나 선동하는 표현, 자극적 단어(충격·경악·소름)는 쓰지 않는다.\n"
            "- 설명란에 '각 관점은 소개와 비교를 위한 해설'이라는 안내를 한 줄 밝힌다.")


def first_comment(title="", url="", preset=""):
    return ("오늘 영상의 질문, 여러분은 어느 관점에 마음이 가셨나요? "
            "다음 편에서 다뤄 주었으면 하는 질문이 있으면 댓글로 남겨 주세요. "
            "끝까지 봐 주셔서 고맙습니다.")


def hashtags(preset=""):
    return ["#교양", "#철학", "#인문학", "#만화", "#다큐"]


def playlist(preset=""):
    return "교양·철학 만화 정리"


def sample_chapters(keyword="신이 있다면 세상은 왜 이 모양일까", preset="philosophy"):
    b = fallback_board(keyword, preset, 0)
    return b["chapters"]
