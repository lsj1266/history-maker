# -*- coding: utf-8 -*-
"""v2.3.23 — 「🌙 수면 낭독」 모드 (0원 · 잠잘 때 듣는 긴 이야기).

성재님 2026-12-18 — "방향을 바꾸자 — 무료(0원) 수면용 잔잔한 낭독(배경 1~3장 · 30분~1시간)
+ 기업·재벌·경제사 / 세계사"

· 대본: 30분(또는 minutes) 분량, 자극·과장·후킹 없이 잔잔하고 몰입되는 서사형 낭독.
· 목소리: 낮고 느린 수면 톤(0원 · edge-tts / Gemini 호환), 문장 사이 넉넉한 쉼.
· 그림: AI 그림을 장면마다 그리지 않고 **고화질 배경 1~3장만** 만든다(인물 클로즈업 없음,
  풍경·건축·분위기 전용 프롬프트). 실패해도 0원 절차적 배경으로 반드시 채운다.
· 소리: 잔잔한 빗소리·벽난로·밤 공기 앰비언트 BGM (engine/music.py 가 numpy 로 합성).
· 모드 전체가 0원이다(유료 그림·유료 키를 쓰지 않는다).

이 모듈은 순수 문자열·계산만 둔다(서버·UI·네트워크 없이 시험 가능).
"""
import hashlib
import math
import os
import random
import re

MODE = "sleep"

# ---------------------------------------------------------------- 프리셋
# 장르: 기업·재벌·경제사 / 세계사·문명 / 신화·전설 / 우주·심해·사라진 문명 / 명언·지혜
PRESETS = {
    "economy": {
        "label": "기업·재벌·경제사 흥망 (잠자리 경제사)",
        "desc": "기업·재벌·금융·경제사의 흥망을 잔잔하게 풀어내는 수면 낭독 · 광고 단가 높은 성인·직장인 타깃",
        "ambient": "fireplace",
        "topicHints": [
            "조선 후기 보부상 장터와 전국 발상(전국 8도 상권)의 흥망",
            "1930년대 경성의 백화점과 전차 회사 — 근대 소비의 탄생",
            "네덜란드 동인도회사(VOC)가 200년 번영한 까닭과 무너진 이유",
            "1980년대 한국 재벌 시대 — 고속 성장 문어발 확장의 빛과 그늘",
            "세계 금융의 3대 거품 — 튤립·남해회사·차관 사태를 조용히 따라가는 밤",
        ],
    },
    "world": {
        "label": "세계사·문명 수면 잔잔 낭독",
        "desc": "오래된 문명과 도시의 흥망을 밤에 옛날이야기처럼 듣는 세계사 (잘듣세 결)",
        "ambient": "rain",
        "topicHints": [
            "실크로드의 도시들 — 사막을 건넌 상인들의 밤 이야기",
            "비잔틴 제국 천 년의 마지막 밤 — 콘스탄티노플의 성벽과 등대",
            "고대 로마의 길과 수도교 — 돌로 지은 제국 이야기",
            "바다의 제국 베네치아 — 아드리아해의 상인 공화국",
            "조선 선비들의 한양 — 북촌 골목과 서재 불빛",
        ],
    },
    "myth": {
        "label": "신화·전설 잠자리 낭독",
        "desc": "그리스·북유럽·동아시아 신화를 폭력 묘사 없이 잔잔한 옛이야기로",
        "ambient": "fireplace",
        "topicHints": [
            "북유럽 신화의 세상 — 세계수 위그드라실과 아홉 세계",
            "그리스 별자리 이야기 — 별이 된 사냥꾼과 순례자들",
            "단군신화와 고조선 — 곰과 호랑이의 오래된 이야기",
            "일본 기키 신화의 시작 — 하늘과 바다가 갈리던 때",
            "켈트 전설의 섬 — 안개 속 왕과 기사의 옛이야기",
        ],
    },
    "mystery": {
        "label": "우주·심해·사라진 문명 미스터리 (수면 낭독)",
        "desc": "우주·심해·사라진 문명의 수수께끼를 차분히 · 자극 없이 · 노딱 피하는 미스터리 수면 낭독",
        "ambient": "night",
        "topicHints": [
            "보이저 1호 — 성간 우주로 떠난 금빛 레코드",
            "마리아나 해구의 심해 — 빛이 닿지 않는 바다의 생물들",
            "사라진 문명 앙코르 — 정글에 잠든 크메르의 수도",
            "마야의 도시들 — 산림에 묻힌 달력과 석조 유적",
            "오스트랄로피테쿠스에서 인류의 첫 불까지 — 깊은 시간의 밤",
        ],
    },
    "wisdom": {
        "label": "명언·철학·삶의 지혜 (수면 낭독)",
        "desc": "옛 현자들의 문장과 삶의 지혜를 잔잔하게 읽어 주는 수면 낭독",
        "ambient": "rain",
        "topicHints": [
            "논어의 밤 — 공자가 제자들에게 들려준 말들",
            "노자의 도덕경 — 물처럼 흐르는 지혜",
            "로마의 철학자 마르쿠스 아우렐리우스 — 명상록의 밤",
            "동양의 옛 선비들이 남긴 밤의 글 — 일기와 편지",
            "그리스 철학자들의 산책 — 아고라에서 이어지는 대화",
        ],
    },
}
PRESET_KEYS = tuple(PRESETS)
PRESET_LABEL = {k: v["label"] for k, v in PRESETS.items()}
DEFAULT_PRESET = "economy"


def normalize_preset(preset, default=DEFAULT_PRESET):
    p = str(preset or "").strip().lower()
    if p in PRESETS:
        return p
    # 한글·별칭
    alias = {
        "경제": "economy", "경제사": "economy", "기업": "economy", "재벌": "economy",
        "기업사": "economy", "경제사수면": "economy",
        "세계사": "world", "세계": "world", "문명": "world",
        "신화": "myth", "전설": "myth",
        "미스터리": "mystery", "우주": "mystery", "심해": "mystery", "문명미스터리": "mystery",
        "명언": "wisdom", "지혜": "wisdom", "철학": "wisdom",
    }
    if p in alias:
        return alias[p]
    return default if default in PRESETS else DEFAULT_PRESET


def preset_label(preset):
    return PRESET_LABEL[normalize_preset(preset)]


def preset_topic_hints(preset):
    return list(PRESETS[normalize_preset(preset)]["topicHints"])


def preset_list():
    return [{"key": k, "label": v["label"], "desc": v["desc"], "hints": v["topicHints"]}
            for k, v in PRESETS.items()]


def ambient_style(preset=""):
    """수면 모드 앰비언트 소리 종류 — rain | fireplace | night."""
    return PRESETS[normalize_preset(preset)].get("ambient") or "rain"


# ---------------------------------------------------------------- 대본 규칙
SLEEP_RULES = """당신은 한국 유튜브 '수면 낭독' 채널의 작가입니다. 밤에 불을 끄고 누워 잠이 들 때까지 듣는 긴 낭독을 씁니다. 목표는 하나입니다 — **듣는 사람이 편안하게 잠드는 것**. 재촉하지 않고, 놀라게 하지 않고, 아주 천천히 이야기의 강을 흐르게 합니다.

[톤 — 잔잔 · 느림 · 몰입]
- 낮은 목소리로 옆자리에서 이야기를 들려주듯 담담하게 쓴다. "~했습니다"와 "~였죠"를 부드럽게 섞는다.
- 자극적 효과 금지: 강한 훅, 반전 유도, 호기심 낚시("충격적입니다", "놀랍게도", "경악을 금치 못합니다", "믿기 힘들겠지만", "여기서 잠깐!", "이제부터 진실을 밝힙니다")를 쓰지 않는다.
- 반드시 끝까지 듣게 만들려고 목소리를 높이지 않는다. 시청자를 재촉하지 않는다("지금 바로", "놓치지 마세요", "구독하세요" 금지).
- 감탄·의문형 호객 금지. 질문을 던져도 대답을 재촉하지 않고, 조용히 스스로에게 묻는 문장으로만 쓴다.

[문장 · 호흡 — 잠결에 편안하게]
- 한 문장은 30자 안팎. 길어도 50자를 넘기지 않는다. 쉼표는 숨 쉴 자리에만 한두 개.
- 소리 내어 읽었을 때 물 흐르듯 이어지게 쓴다. 짧은 문장과 조금 긴 문장을 잔물결처럼 번갈아 놓는다.
- 감각 묘사(밤공기, 불빛, 빗소리, 종이 냄새, 먼 지평선)를 장면마다 하나씩 넣어 잠자리의 공기를 만든다.
- 보고서체·번역투 금지: "~에 따르면", "~로 알려져 있다", "따라서", "즉", "또한", "이와 같이"를 쓰지 않는다.
- AI 상투어 금지: "흥미롭게도", "역사의 아이러니", "결론적으로", "오늘날 우리가 기억해야 할", "오늘날 우리에게 큰 울림을", "역사의 교훈은", "말하자면", "다들 아시다시피", "여기서 중요한 것은".
- 과장·선정 표현 금지: 피·시체·유혈·상해·공포·재난의 참혹한 묘사는 쓰지 않는다.

[이어짐 — 장면과 장면 사이]
- 장면 전환은 "1장", "다음 장면에서는", "첫 번째로"처럼 표제를 읽지 않고, 앞 장면의 마지막 상황을 받아 자연스럽게 다음 이야기로 미끄러진다. ("그해 겨울이 깊어질 무렵", "그로부터 몇 해가 흐른 뒤", "같은 시각, 다른 도시에서는")
- 시간 순서를 따라 천천히 걷는다. 장면은 하나의 긴 이야기로 이어져야 한다.
- 장면을 끝낼 때는 다음 장면의 공간·시간으로 조용히 넘어가는 한 문장으로 맺는다. 음악이 끊기듯 뚝 끊기지 않게.

[사실]
- [자료]에 있는 사실·연도·수치만 정확히 쓴다. 자료에 없는 사실은 단정하지 않고 "~라고 전해집니다", "~로 추정됩니다"로 표현한다.
- 인물·기업·국가를 비방하거나 과격하게 평가하지 않는다. 흥망의 이유는 구조와 사람의 선택으로 차분히 설명한다.

[마무리 — 조용히 잠들도록]
- 마지막 장면은 이야기를 조용히 내려놓으며 밤의 정적으로 맺는다. (예: "이야기는 여기서 조용히 잠깁니다. 오늘 밤도 편안한 꿈을 꾸시길 바랍니다." 처럼 — 매번 같은 문장을 반복하지는 않는다)
- "시청해 주셔서 감사합니다", "구독과 좋아요", "다음 영상에서 만나요" 같은 종료 인사·떡밥·예고는 쓰지 않는다.
- 모든 문장은 완결한다. 단어·문장 중간에서 자르지 않는다(마지막 문장도 마침표로 끝난다).

[출력]
- 내레이션만 쓴다. 지문·괄호·영어·이모지·마크다운 금지.
- 숫자는 말하듯 읽는다. (예: 1,500년 → 천오백 년)
"""

PRESET_RULES = {
    "economy": """[기업·재벌·경제사 흥망 프리셋]
- 기업·재벌·은행·시장의 흥망을 시간 순서로 따라간다. 창업 → 성장 → 확장 → 위기 → 변화의 리듬을 잔잔하게.
- 연도·금액·규모는 [자료]에 있는 값만. 없으면 "당시 기록으로는 정확한 액수를 알기 어렵습니다"처럼 쓴다.
- 특정 기업·가문을 일방적으로 미화하거나 저격하지 않는다. 성공의 이유와 몰락의 이유를 같은 온도로 이야기한다.
- 잠자리 경제사: 거시 통계 나열보다 그 시절 사람들의 일상과 시장 풍경을 섞어 들려준다.
""",
    "world": """[세계사·문명 수면 프리셋]
- 문명·도시·제국의 오랜 시간을 옛이야기처럼 따라간다. 지금도 그 자리에 남은 돌과 강과 길을 조용히 짚는다.
- 연도·지명·인물은 [자료]를 따른다. 확인되지 않은 일화는 "~라는 이야기가 전해집니다"로만.
- 전쟁·재난은 참혹한 묘사 없이, 그때 사람들이 무엇을 지키려 했는지로 담담하게 쓴다.
""",
    "myth": """[신화·전설 잠자리 프리셋]
- 신화·전설을 폭력·공포 묘사 없이 잔잔한 상징과 자연의 이미지로 풀어낸다.
- 신의 이름과 사건은 전승된 형태를 따르되, "어떤 이야기에는 ~라고도 합니다"처럼 전설임을 드러낸다.
- 별·바다·숲·바람 같은 자연의 이미지를 넉넉히 넣어 잠자리의 풍경처럼 만든다.
""",
    "mystery": """[우주·심해·사라진 문명 미스터리 수면 프리셋]
- 우주·심해·고대 문명의 수수께끼를 자극적 제목·낚시 없이 차분히 풀어낸다(노란딱지·수익 제한 회피: '충격', '경악', '소름', '공포' 금지).
- 확정된 과학 사실과 학계의 추정을 구분한다. 추정은 "학자들은 ~로 추정합니다", "아직 밝혀지지 않았습니다"로 표현하고 사실처럼 단정하지 않는다.
- 외계인·음모론 같은 미검증 주장은 소개하더라도 "이런 주장도 있습니다"로만 다루고 사실로 말하지 않는다.
- 우주의 고요함, 심해의 어둠과 압력, 묻힌 도시의 돌을 감각적으로 묘사해 잠자리 상상으로 이끈다.
""",
    "wisdom": """[명언·철학·삶의 지혜 수면 프리셋]
- 옛 현자·사상가의 문장과 생애를 잔잔하게 읽어 준다. 문장을 그대로 길게 인용하기보다 자기 말로 풀어 조용히 들려준다.
- 특정 종교·철학을 권하지 않는다. 오래 사랑받아 온 생각의 결을 소개하는 태도로 쓴다.
""",
}

NARRATION_HINTS = {
    "economy": "- 화면은 잔잔한 배경 1~3장이다. 매 장면에 사물·사람 설명을 길게 덧붙이지 말고 이야기의 흐름에 집중한다.\n- 연도·금액은 천천히 말하듯 읽는다. 한 문장에 숫자를 두 개 넘게 몰아넣지 않는다.",
    "world": "- 화면은 잔잔한 배경 1~3장이다. 장소의 빛·바람·소리를 한 조각씩 섞어 밤 풍경처럼 이어 간다.",
    "myth": "- 화면은 잔잔한 배경 1~3장이다. 상징과 자연의 이미지로 장면을 이어 간다.",
    "mystery": "- 화면은 잔잔한 배경 1~3장이다. 확정 사실과 추정을 구분하는 말투를 지키고, 자극·공포 표현은 쓰지 않는다.",
    "wisdom": "- 화면은 잔잔한 배경 1~3장이다. 문장을 읽고 잠시 여백을 두는 호흡으로 이어 간다.",
}


def script_rules(preset=""):
    p = normalize_preset(preset)
    extra = PRESET_RULES.get(p) or ""
    return SLEEP_RULES + ("\n" + extra if extra else "")


def narration_hint(preset=""):
    return NARRATION_HINTS.get(normalize_preset(preset), NARRATION_HINTS["economy"])


def plan_prompt(facts, keyword, minutes, n_scenes, preset="", extra_rules="", part=None):
    """수면 낭독 설계도 프롬프트 — 장면마다 제목과 배경 힌트(풍경·건축·분위기, 인물 클로즈업 금지).

    v2.3.24 — 60분(장면 80개)처럼 긴 설계도는 part={"start":1,"count":10,"total":80,"prev":[...]}
    로 10장면씩 나눠 받는다. 장면마다 쓰지 않는 영문 그림 프롬프트(imagePromptEn)도 빼서
    응답이 길이 한도에 끊기거나 무료 한도를 빨리 쓰지 않게 했다(배경은 1~3장만 따로 만든다).
    """
    p = normalize_preset(preset)
    tail = ("\n\n" + str(extra_rules).strip()) if extra_rules else ""
    part = part or None
    total = int(part.get("total") or n_scenes or 1) if part else int(n_scenes or 1)
    count = int(part.get("count") or n_scenes or 1) if part else int(n_scenes or 1)
    start = int(part.get("start") or 1) if part else 1
    prev = [str(x).strip() for x in ((part or {}).get("prev") or []) if str(x).strip()]
    head = script_rules(p) + "\n"
    head += "[임무] 아래 자료로 유튜브 '수면 낭독' 영상의 설계도를 만든다. 약 %d분짜리 긴 잔잔한 낭독이다.\n" % minutes
    head += "[주제 — 반드시 이 주제로 만든다] %s\n" % keyword
    head += "[영상 길이] 약 %d분, 총 %d개 장면 (장면마다 깊이가 있는 한 토막, 자극적 훅 없음)\n" % (minutes, total)
    if part:
        head += ("[이번에 만들 장면] 전체 %d개 중 %d번째부터 %d개 장면만 만든다. "
                 "장면 번호 %d~%d가 시간 순서대로 이어지게 한다.\n"
                 % (total, start, count, start, start + count - 1))
        if prev:
            head += ("[앞에서 이미 정한 장면 제목] " + " / ".join(prev[-10:])
                     + "\n- 그 뒤를 자연스럽게 잇는 장면 제목을 만든다.\n")
    head += "[자료]\n%s\n\n" % facts
    head += "[출력] JSON 하나만. 다른 말 금지.\n"
    if part and start > 1:
        head += ('{\n "scenes": [\n   {"heading": "장면 제목 (한국어 14자 이내)", '
                 '"keyword_ko": "핵심 명사 2~3개"}\n ]\n}\n')
        head += "- 이번 응답에는 title·hook 없이 scenes 배열만 넣는다.\n"
    else:
        head += ('{\n "title": "잠자리에서 고르고 싶은 차분한 제목 (30자 이내, 자극·낚시 금지. '
                 '예: \'밤에 듣는 실크로드 이야기\')",\n '
                 '"hook": "잔잔한 첫 문장 (질문 호객·감탄 금지. 밤 풍경처럼 조용히 시작)",\n '
                 '"scenes": [\n   {"heading": "장면 제목 (한국어 14자 이내)", '
                 '"keyword_ko": "핵심 명사 2~3개"}\n ]\n}\n')
    head += "- scenes는 정확히 %d개. 시간 순서나 주제의 흐름을 따라 자연스럽게 이어지게 구성한다.\n" % count
    head += "- 각 장면은 길게 이어지는 한 호흡이다. 장면 사이가 이야기 한 편으로 자연스럽게 연결되게 한다.\n"
    head += ("- 배경 그림은 풍경·건축·우주·바다·서재·불빛 같은 분위기 1~3장만 따로 만들므로 "
             "장면마다 영문 그림 프롬프트는 쓰지 않는다. **인물 클로즈업·얼굴·군중은 절대 넣지 않는다** "
             "(no people, no faces, no text).\n")
    head += "- 장면 제목에는 사람 얼굴이 아니라 밤 풍경·빛·소리를 담는다.\n"
    head += "- 자료에 없는 사실·수치를 지어내지 않는다." + tail
    return head


# ---------------------------------------------------------------- 배경 그림 (1~3장)
_NEG = ("no people, no faces, no person, no portrait, no close-up figures, no text, no lettering, "
        "no watermark, no logo, no modern cars, no modern city")
BG_TEMPLATES = {
    "economy": (
        "serene old scholar's study at night, tall wooden bookshelves full of leather-bound ledgers, "
        "warm fireplace glow, rain on latticed windows, deep amber and navy palette, soft mist, "
        "cinematic matte painting, ultra detailed, 16:9 widescreen",
        "quiet old merchant street at dusk, hanok tiled roofs and wooden shop signs, warm oil-lamp "
        "window light, soft rain haze, distant mountains in blue twilight, calm painterly atmosphere, "
        "cinematic matte painting, ultra detailed, 16:9 widescreen",
        "empty historic counting house interior at midnight, brass scales and stacked ledgers on oak "
        "tables, single candle glow, long soft shadows, deep blue night through tall windows, "
        "painterly cinematic scene, ultra detailed, 16:9 widescreen",
    ),
    "world": (
        "ancient silk road desert at deep blue night, soft dunes under a bright sea of stars, "
        "distant warm lantern glow of a caravanserai, gentle mist, calm painterly cinematic landscape, "
        "ultra detailed, 16:9 widescreen",
        "old stone aqueduct and olive hills under a calm pale moon, soft silver-blue light, "
        "quiet evening haze, starry sky, peaceful cinematic matte painting, ultra detailed, "
        "16:9 widescreen",
        "quiet canal city at night, historic stone bridges and warm window lights reflected on still "
        "water, light fog, gentle rain, deep navy and gold tones, painterly cinematic landscape, "
        "ultra detailed, 16:9 widescreen",
    ),
    "myth": (
        "vast world tree under a starry northern sky, glowing soft aurora, misty ancient forest and "
        "quiet lake, soft blue and warm gold light, epic yet calm painterly landscape, ultra detailed, "
        "16:9 widescreen",
        "moonlit mountain peak touching a river of stars, drifting silver clouds, ancient stone arch "
        "overgrown with moss, dreamlike serene painting, ultra detailed, 16:9 widescreen",
        "warm ancient fireplace inside a timber hall at night, soft embers glowing, fur rugs and carved "
        "pillars, quiet winter snow falling beyond an open window, cozy painterly cinematic scene, "
        "ultra detailed, 16:9 widescreen",
    ),
    "mystery": (
        "deep starry cosmos with colorful nebula clouds and a small golden spacecraft drifting into "
        "the distance, profound dark blue and violet tones, calm awe-inspiring space vista, cinematic "
        "matte painting, ultra detailed, 16:9 widescreen",
        "deep ocean abyss with soft bioluminescent glow, gentle drifting particles, dark indigo water "
        "and faint light rays from far above, serene mysterious underwater landscape, ultra detailed, "
        "16:9 widescreen",
        "ancient overgrown stone temple in a misty jungle at dawn, carved towers rising above soft fog, "
        "moss and vines, warm first light, quiet atmospheric cinematic painting, ultra detailed, "
        "16:9 widescreen",
    ),
    "wisdom": (
        "quiet bamboo forest at night, soft moonlight through tall stalks, drifting mist, small rustic "
        "teahouse with warm paper lantern glow, gentle rain, tranquil ink-wash inspired painting, "
        "ultra detailed, 16:9 widescreen",
        "serene mountain pavilion above a sea of clouds at dusk, warm lantern light, ancient pine trees, "
        "soft indigo sky with early stars, peaceful painterly landscape, ultra detailed, 16:9 widescreen",
        "cozy attic library at midnight, open old book on a wooden desk, warm candle and fireplace glow, "
        "rain streaks on the roof window, deep amber and blue tones, calm cinematic painting, "
        "ultra detailed, 16:9 widescreen",
    ),
}


def background_prompts(title="", preset="", count=3):
    """주제 맞춤 고화질 배경 1~3장의 영문 프롬프트 — 인물 얼굴이 나오지 않는 풍경·건축·분위기 전용."""
    p = normalize_preset(preset)
    rows = list(BG_TEMPLATES.get(p) or BG_TEMPLATES["world"])
    # 제목 해시로 시작 위치를 돌려 같은 장르라도 편마다 배경이 조금씩 달라지게 한다
    h = int(hashlib.sha1(str(title or p).encode("utf-8")).hexdigest()[:6], 16)
    n = max(1, min(3, int(count or 3)))
    out = []
    for i in range(n):
        tpl = rows[(h + i) % len(rows)]
        out.append(("%s, %s" % (tpl, _NEG))[:760])
    return out


def background_scenes(title="", preset="", count=3):
    """images.py 가 기존 무료 그림 함수에 그대로 넘길 수 있는 scene 모양 목록."""
    prompts = background_prompts(title, preset, count)
    return [{"heading": "수면 배경 %d" % (i + 1), "keyword_ko": "수면 배경", "keyword_en": "",
             "imagePromptEn": pr, "shot": "wide landscape"} for i, pr in enumerate(prompts)]


def bg_count(minutes=30, n_scenes=0):
    """배경 장 수 — 15분 미만은 2장, 그 이상은 3장(항상 1~3장 범위)."""
    try:
        m = float(minutes or 30)
    except Exception:
        m = 30.0
    return 2 if m < 15 else 3


def make_fallback_background(path, variant=0, seed=0):
    """0원 절차적 배경 — 무료 AI 그림이 모두 막혔을 때도 빈 화면이 없도록 조용한 밤 풍경을 그린다."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = 1920, 1080
    rnd = random.Random(int(seed or 0) * 131 + int(variant or 0) * 17 + 7)
    palettes = [
        ((8, 14, 30), (24, 38, 74), (70, 86, 140), (255, 214, 150)),
        ((10, 18, 28), (28, 52, 66), (86, 120, 140), (255, 226, 170)),
        ((16, 12, 30), (44, 30, 72), (110, 86, 150), (255, 196, 140)),
    ]
    top, mid, low, glow = palettes[int(variant or 0) % len(palettes)]
    im = Image.new("RGB", (w, h), top)
    d = ImageDraw.Draw(im)
    # 하늘 그라디언트
    for y in range(h):
        t = y / float(h - 1)
        if t < 0.6:
            k = t / 0.6
            c = tuple(int(top[i] + (mid[i] - top[i]) * k) for i in range(3))
        else:
            k = (t - 0.6) / 0.4
            c = tuple(int(mid[i] + (low[i] - mid[i]) * k) for i in range(3))
        d.line([(0, y), (w, y)], fill=c)
    # 별
    for _ in range(260):
        x = rnd.randint(0, w - 1)
        y = rnd.randint(0, int(h * 0.62))
        r = rnd.choice([1, 1, 1, 2])
        b = rnd.randint(150, 255)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(b, b, min(255, b + 20)))
    # 달 / 은은한 빛무리
    mx, my, mr = rnd.randint(int(w * 0.62), int(w * 0.86)), rnd.randint(int(h * 0.16), int(h * 0.30)), rnd.randint(90, 150)
    halo = Image.new("RGB", (w, h), (0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse([mx - mr * 2, my - mr * 2, mx + mr * 2, my + mr * 2], fill=tuple(int(c * 0.22) for c in glow))
    hd.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=glow)
    im = Image.blend(im, Image.composite(halo, im, halo.convert("L")), 0.55)
    d = ImageDraw.Draw(im)
    # 산 능선 3겹
    for layer in range(3):
        base_y = int(h * (0.58 + layer * 0.11))
        amp = int(h * (0.10 - layer * 0.018))
        freq = 0.0035 + layer * 0.0015
        phase = rnd.uniform(0, 6.28)
        pts = [(0, h)]
        for x in range(0, w + 8, 8):
            y = base_y + int(math.sin(x * freq + phase) * amp * 0.45 + math.sin(x * freq * 2.3 + phase) * amp * 0.2)
            pts.append((x, y))
        pts.append((w, h))
        shade = (int(low[0] * (0.75 - layer * 0.14)), int(low[1] * (0.75 - layer * 0.14)),
                 int(low[2] * (0.75 - layer * 0.14)))
        d.polygon(pts, fill=shade)
    # 수면 반사 / 안개
    fog = Image.new("RGB", (w, h), low)
    fd = ImageDraw.Draw(fog)
    fd.rectangle([0, int(h * 0.72), w, h], fill=low)
    im = Image.blend(im, fog.filter(ImageFilter.GaussianBlur(18)), 0.16)
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    # 은은한 어두운 비네트
    vig = Image.new("L", (w, h), 0)
    vd = ImageDraw.Draw(vig)
    vd.ellipse([-int(w * 0.25), -int(h * 0.3), int(w * 1.25), int(h * 1.3)], fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(160))
    dark = Image.new("RGB", (w, h), (2, 4, 10))
    im = Image.composite(im, dark, vig)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path, "JPEG", quality=92)
    return path


# ---------------------------------------------------------------- 설명란·제목·댓글
SLEEP_NOTICE = ("※ 본 영상은 잠자리에서 편안히 들을 수 있도록 공개 자료를 바탕으로 재구성한 "
                "수면 낭독입니다. 수면 효과를 보장하지 않으며, 의학적 조언이 아닙니다.")
SLEEP_AI_NOTICE = ("[안내] 본 영상은 수면 낭독입니다. 배경 그림과 목소리는 AI로 만들었습니다. "
                   "빗소리·벽난로 소리 등 배경음은 프로그램이 직접 합성했습니다.")


def notices():
    return [SLEEP_NOTICE, SLEEP_AI_NOTICE]


def alt_title_hint():
    return ("titles는 4개: 첫 번째가 메인 제목, 나머지 3개는 대체 제목. 수면 낭독·오디오북·잠잘 때 "
            "듣는 이야기·경제사·세계사 같은 검색 키워드를 자연스럽게 넣는다. 자극·낚시·대문자 호객 금지, "
            "각 32자 이내. 예: '잠 잘 때 듣는 조선 보부상 이야기 | 수면 낭독'")


def thumbnail_hint():
    return ("thumbnail_lines는 어두운 수면용 무드에 어울리는 잔잔한 카피 1~2줄(각 10자 이내). "
            "예: '잠 잘 때 듣는', '경제사 한 편'. 자극적·선정적 카피 금지, 인물 얼굴 클로즈업 없음. "
            "thumbnail_alt_lines에는 결이 다른 대체 카피.")


def meta_prompt_extra():
    return ("- 이 영상은 수면 낭독·오디오북 계열이다. 제목·설명·태그·해시태그에 "
            "'수면 낭독', '오디오북', '잠잘 때 듣는', '경제사', '세계사', '기업사' 같은 검색어를 "
            "자연스럽게 넣는다. 자극적 단어(충격·경악·소름)는 쓰지 않는다.\n"
            "- description 은 잠자리에서 읽기 편하게 차분한 3~4문장으로 쓴다.")


def first_comment(title="", url="", preset=""):
    p = normalize_preset(preset)
    if p == "economy":
        body = ("오늘 밤은 기업과 경제의 옛이야기 한 편이었습니다. "
                "편안히 들으셨길 바랍니다. 다음 밤에도 잔잔한 이야기로 찾아오겠습니다.")
    elif p == "mystery":
        body = ("오늘 밤은 우주와 바다, 그리고 사라진 문명 이야기였습니다. "
                "편안히 들으셨길 바랍니다. 내일 밤에도 조용한 이야기를 준비해 두겠습니다.")
    else:
        body = ("오늘 밤 이야기, 편안하게 들으셨길 바랍니다. "
                "잠이 잘 오셨으면 좋겠습니다. 다음 밤에도 잔잔한 이야기로 찾아오겠습니다.")
    return body


def hashtags(preset=""):
    return ["#수면낭독", "#오디오북", "#잠잘때듣는이야기", "#경제사", "#세계사"]


def playlist(preset=""):
    return "수면 낭독 · 잠잘 때 듣는 이야기"
