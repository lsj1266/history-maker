# -*- coding: utf-8 -*-
"""v2.3.36 — 🛠 원리·공학 「시도 → 실패 → 다음 해법 → 완성」 쇼츠 템플릿.

성재님 2026-12-23 — `지식통` 쇼츠 「바다 한가운데 교각은 어떻게 세울까?」(1:09,
https://youtube.com/shorts/UXx64MLdweA)를 보내며 "이것도 좋네" → 선택 카드에서
「알고보면 TV의 '생활상식 20%' 축에 섞어 자동 생성 (채널 하나로 집중)」을 골랐다.

이 모듈은 그 쇼츠의 구조를 그대로 템플릿으로 만든다.
  ① hook            — 첫 문장 후킹 질문 ("~는 어떻게 만들었을까? / 왜 버틸까?")
  ② attempt1_fail   — 1차 시도 → 예상 못한 실패 (예: 통나무 → 배좀조개)
  ③ attempt2_fail   — 2차 시도 → 또 다른 한계 (예: 콘크리트 블록 → 진흙 침하)
  ④ breakthrough    — 핵심 원리 전환 → 돌파 해법 (예: 코퍼댐 → 수중 준설 → 트레미관)
  ⑤ complete        — 완성·반전 한 줄 정리

· 길이 목표: 60~72초 · 약 380~460자 (한국어 낭독 6.4자/초 기준 · CHARS_MIN=384)
· 장면 단계 5개는 모두 있어야 하고 순서(hook → attempt1_fail → attempt2_fail →
  breakthrough → complete)를 지켜야 하며, 단계마다 최소 글자 수를 넘어야 한다.
· 시각 매체: 밝은 실사(Pixabay 사진 + 영상 클립 · 자산 중복 0) 우선.
  v2.3.34 `essay.visual_prompt` 의 2D 웹툰/도식 프롬프트를 필요할 때 재사용할 수 있다.
· 배지·색감은 v2.3.33 `shorts.make_health_frame` 의 알고보면 TV 9:16 안전 구역 그대로
  (배지 y≥122 · 제목 179~307 · 자막 하단≤864 · 가로 58~605 @ 720×1280).
· `golden_axes` 의 생활상식(집관리) 20% 축 안에서 기존 생활 주제와 50:50 로테이션한다.

    from engine import how_it_works as hiw
    hiw.SEEDS                      → 예시 주제 시드 16개 (5단계 대본 + 단계별 검색어)
    hiw.build_prompt("...")        → 대본 프롬프트 (JSON 5단계 스키마 강제)
    hiw.parse_script(raw)          → {title, hook, stages:[{stage,text}], queries}
    hiw.validate(script)           → {ok, issues, chars, seconds, stages, missing}
    hiw.fallback_script(seed)      → 시드 그대로 만든 5단계 대본
    hiw.scene_plan(script)         → 단계별 컷(시작·끝·글자·초·검색어)
    hiw.style_spec()               → 9:16 안전 구역 · 배지 · 밝은 실사 규칙
"""
import json
import os
import re
import time

from . import shorts as shorts_mod

FORMAT = "how_it_works"
FORMAT_LABEL = "원리·공학 「시도→실패→해결」"
FORMAT_EMOJI = "🛠"
BADGE = "알고보면"
ASPECT = "9:16"
FRAME_W, FRAME_H = shorts_mod.VERT_W, shorts_mod.VERT_H

# 5단계 고정 순서 — 이 순서를 바꾸지 않고, 빠진 단계가 있으면 통과하지 못한다.
STAGES = ("hook", "attempt1_fail", "attempt2_fail", "breakthrough", "complete")
STAGE_LABELS = {
    "hook": "① 후킹 질문",
    "attempt1_fail": "② 1차 시도 → 예상 못한 실패",
    "attempt2_fail": "③ 2차 시도 → 또 다른 한계",
    "breakthrough": "④ 핵심 원리 전환 → 돌파 해법",
    "complete": "⑤ 완성 · 반전 한 줄 정리",
}
STAGE_MIN_CHARS = {
    "hook": 35,
    "attempt1_fail": 55,
    "attempt2_fail": 55,
    "breakthrough": 85,
    "complete": 35,
}
_STAGE_COMPACT = {
    "hook": "hook", "후킹": "hook", "훅": "hook", "질문": "hook", "intro": "hook",
    "attempt1fail": "attempt1_fail", "attempt1": "attempt1_fail", "try1": "attempt1_fail",
    "시도1": "attempt1_fail", "1차시도": "attempt1_fail", "첫시도": "attempt1_fail",
    "attempt2fail": "attempt2_fail", "attempt2": "attempt2_fail", "try2": "attempt2_fail",
    "시도2": "attempt2_fail", "2차시도": "attempt2_fail", "둘째시도": "attempt2_fail",
    "breakthrough": "breakthrough", "solution": "breakthrough", "해법": "breakthrough",
    "돌파": "breakthrough", "원리": "breakthrough", "핵심원리": "breakthrough",
    "complete": "complete", "end": "complete", "완성": "complete", "마무리": "complete",
    "결론": "complete",
}
_NUM_MARK = re.compile(r"^\s*(?:[-*#>\[\]\(\)\s]*)(?:([①-⑤])|([1-5])\s*[\.\)])\s*(.*)$")
_STAGE_ORDER_MARK = {"①": 1, "②": 2, "③": 3, "④": 4, "⑤": 5}
_HEAD_RE = re.compile(r"^([^:：]{1<X>40})[:：]\s*(.*)$".replace("<X>", ","))


# ---- 길이 목표: 60~72초 · 약 380~460자
SEC_MIN = 60
SEC_MAX = 72
CHARS_MIN = 384          # 60초 × 6.4자/초
CHARS_MAX = 460          # 71.9초 × 6.4자/초
CHARS_PER_SEC = 6.4
SHORTS_CARD_SEC = 0.0    # 이 템플릿은 끝에 '본편에서 이어집니다' 카드를 붙이지 않는다

# ---- 시각 매체: 밝은 실사(Pixabay 사진+영상, 중복 0) 우선 · 안전 구역은 v2.3.33 그대로
PHOTO_BRIGHT_MIN = 58.0
PHOTO_BRIGHT_GOOD = 105.0
PHOTO_EXCLUDE_WORDS = ("silhouette", "backlit", "backlight", "dark room", "night",
                       "dramatic", "moody")
PALETTE = {
    "chipFill": shorts_mod.VERT_CHIP_FILL,       # 화사한 크림 화이트 칩
    "chipLine": shorts_mod.VERT_CHIP_LINE,       # 따뜻한 골드 테두리
    "ink": shorts_mod.VERT_INK,                  # 짙은 그린 글씨
    "inkDark": shorts_mod.VERT_INK_DARK,         # 자막 글씨
    "dot": shorts_mod.VERT_DOT,                  # 골드 점
}
FRAME_FUNC = "shorts.make_health_frame"
ESSAY_FALLBACK_FUNC = "essay.visual_prompt"


def _chars(text):
    """pace.check_chars 와 같은 기준 — 공백을 한 칸으로 정리한 글자 수."""
    return len(re.sub(r"\s+", " ", str(text or "")).strip())


def _clean(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _norm_key(text):
    return re.sub(r"[^0-9a-z가-힣]+", "", str(text or "").lower())


# ---------------------------------------------------------------- 예시 주제 시드 16개
# 각 시드: key · title · stages(5단계 대본) · queries(단계별 밝은 실사 검색어 — 서로 겹치지 않게)
SEEDS = (
    {
        "key": "sea_bridge",
        "title": "바다 한가운데 교각은 어떻게 세울까?",
        "stages": {
            "hook": "바다 한가운데 저 거대한 교각은 대체 어떻게 세울까요? 깊은 물속에 발을 딛고 50년, 100년을 버텨야 합니다.",
            "attempt1_fail": "처음엔 바닥까지 통나무 말뚝을 박아 보았습니다. 그런데 바닷물 속에는 나무를 갉아먹는 배좀조개가 있었습니다. 몇 년 만에 말뚝이 비어 버렸습니다.",
            "attempt2_fail": "그래서 거대한 콘크리트 블록을 바닥에 내려놓았습니다. 하지만 바다 밑은 단단한 바위가 아니라 두꺼운 진흙입니다. 무거운 블록은 그대로 가라앉았습니다.",
            "breakthrough": "해법은 물을 빼지 않는 것이었습니다. 강철판을 박아 사각형 울타리 코퍼댐을 만들고, 안을 준설해 바위를 깔았습니다. 그다음 물속에 긴 관을 넣어 콘크리트를 쏟아 넣었습니다. 그 관이 트레미관입니다.",
            "complete": "물을 이기지 않고 물과 함께 일한 겁니다. 바다 위의 다리는 그렇게 땅속에 비밀을 숨기고 서 있습니다.",
        },
        "queries": {
            "hook": "ocean bridge pillar construction",
            "attempt1_fail": "wooden pier pilings sea",
            "attempt2_fail": "concrete blocks seabed",
            "breakthrough": "steel cofferdam water construction",
            "complete": "long sea bridge daylight",
        },
    },
    {
        "key": "plane_window",
        "title": "비행기 창문은 왜 둥글까?",
        "stages": {
            "hook": "비행기 창문은 왜 전부 모서리가 둥글까요? 사실 사각형으로 만들면 큰일이 납니다.",
            "attempt1_fail": "초기 제트 여객기 코멧은 창문을 네모반듯한 사각형으로 만들었습니다. 그런데 높은 하늘을 날다가 창문 모서리에서 금이 번졌습니다. 1954년, 코멧 두 대가 공중에서 부서졌습니다.",
            "attempt2_fail": "엔지니어들은 창문 틀의 금속을 더 두껍게 보강했습니다. 그러나 모서리라는 뾰족한 꼭짓점은 그대로였습니다. 압력이 몰리고 금속이 피로해지는 속도만 늦췄습니다.",
            "breakthrough": "원리는 응력 집중이었습니다. 뾰족한 모서리에 힘이 쏠립니다. 그래서 창문을 둥근 타원형으로 바꿨습니다. 힘이 한 점이 아니라 둥근 면 전체로 고르게 퍼지자 균열이 사라졌습니다.",
            "complete": "같은 알루미늄, 같은 압력인데 모양 하나로 비행기가 살아남은 겁니다. 지금의 둥근 창문은 수만 명의 생명을 지켜 온 설계입니다.",
        },
        "queries": {
            "hook": "airplane cabin window sunlight",
            "attempt1_fail": "vintage jet airliner",
            "attempt2_fail": "aircraft metal frame rivets",
            "breakthrough": "airplane window oval closeup",
            "complete": "airplane flying blue sky",
        },
    },
    {
        "key": "subway_tunnel",
        "title": "지하철 터널은 어떻게 뚫을까?",
        "stages": {
            "hook": "땅속 수십 미터, 건물 바로 아래를 어떻게 무너뜨리지 않고 뚫을까요? 지하철 터널입니다.",
            "attempt1_fail": "처음엔 도로를 갈라 파고 덮는 방식을 썼습니다. 그런데 도심 한가운데는 도로를 끊을 수도, 건물을 헐 수도 없었습니다. 땅이 꺼져 건물이 기울기도 했습니다.",
            "attempt2_fail": "그래서 묻지 않고 양쪽에서 파 내려갔습니다. 손으로 파다 보니 물이 새고 모래가 무너져 내렸습니다. 작업이 멈추고 사람이 다치는 일이 잦았습니다.",
            "breakthrough": "해법은 물을 막는 실드 머신이었습니다. 앞면을 밀폐한 거대한 원통이 굴착을 막아 주고, 지나간 자리에는 콘크리트 세그먼트를 끼워 원형 벽을 완성했습니다. 물길은 차수재로 막았습니다.",
            "complete": "원형이 가장 튼튼한 모양입니다. 흙의 압력을 원 전체로 나누어 받아내기 때문입니다. 도시 밑 지하철은 그렇게 땅을 누르지 않고 지나갑니다.",
        },
        "queries": {
            "hook": "subway tunnel underground station",
            "attempt1_fail": "open cut road construction",
            "attempt2_fail": "old tunnel digging workers",
            "breakthrough": "tunnel boring machine shield",
            "complete": "modern subway train tunnel",
        },
    },
    {
        "key": "suspension_bridge",
        "title": "현수교는 왜 바람을 이겼을까?",
        "stages": {
            "hook": "다리는 왜 아주 길게 만들면 가운데가 축 늘어질까요? 현수교는 이 문제를 어떻게 이겼을까요? 강 위에 기둥을 세울 수 없는 긴 다리 이야기입니다.",
            "attempt1_fail": "처음엔 돌로 아치를 만들었습니다. 다리 가운데로 갈수록 아치가 무거워지고, 받쳐 줄 기둥이 없는 강에서는 금세 한계가 왔습니다.",
            "attempt2_fail": "그래서 가느다란 철 케이블로 바닥을 매다는 현수교를 만들었습니다. 그런데 1940년 타코마 다리는 가벼운 바닥이 바람에 맞춰 흔들리다가 무너졌습니다.",
            "breakthrough": "해법은 바람의 길을 바꾼 것이었습니다. 바닥 아래 트러스를 보강하고, 바람이 지나갈 틈을 만든 날개 모양 단면을 넣었습니다. 케이블 힘은 주탑과 큰 닻으로 땅에 보냈습니다.",
            "complete": "다리를 버티게 한 것은 거대한 힘만이 아니라, 흔들림을 다스리는 설계였습니다. 긴 다리는 바람과 협상해서 서 있습니다.",
        },
        "queries": {
            "hook": "suspension bridge cable towers",
            "attempt1_fail": "stone arch bridge river",
            "attempt2_fail": "windy bridge storm",
            "breakthrough": "steel bridge truss structure",
            "complete": "long bridge bright sky",
        },
    },
    {
        "key": "tetrapod",
        "title": "방파제 테트라포드는 왜 저 모양일까?",
        "stages": {
            "hook": "방파제 앞에 쌓인 뾰족한 콘크리트 덩어리, 왜 저런 모양일까요? 바다가 집어삼키지 못하게 만든 비밀입니다.",
            "attempt1_fail": "처음엔 바위나 사각 콘크리트 블록을 방파제 앞에 쌓았습니다. 파도가 한 번 크게 칠 때마다 하나둘 쓸려 내려갔습니다. 그 자리를 다시 메워도 끝이 없었습니다.",
            "attempt2_fail": "그래서 블록을 더 크고 무겁게 만들었습니다. 하지만 파도의 힘을 그대로 받으면 무게가 늘어도 밀려나는 것은 마찬가지였습니다. 비용만 치솟았습니다.",
            "breakthrough": "해법은 모양을 바꾼 것입니다. 다리가 네 개 달린 테트라포드를 서로 물리게 쌓았습니다. 파도가 밀어도 다리가 걸려 빠지지 않고, 물길을 여러 갈래로 흩뜨려 파도 힘을 스스로 깎아냈습니다.",
            "complete": "무게로 버티는 대신 구조로 이기는 겁니다. 파도를 부수는 대신 힘을 나눠 버리는 블록, 그것이 테트라포드입니다.",
        },
        "queries": {
            "hook": "tetrapod breakwater sea",
            "attempt1_fail": "rock barrier wave",
            "attempt2_fail": "concrete blocks shore",
            "breakthrough": "tetrapod blocks stacked",
            "complete": "harbor breakwater sunny",
        },
    },
    {
        "key": "building_damper",
        "title": "초고층 빌딩은 왜 쓰러지지 않을까?",
        "stages": {
            "hook": "초고층 빌딩은 바람이 세차게 불어도 왜 쓰러지지 않을까요? 500미터가 넘는 건물도 끄떡없습니다.",
            "attempt1_fail": "먼저 벽을 두껍게 하고 철골을 더 단단하게 박았습니다. 그런데 건물이 바람 박자와 맞으면 오히려 더 크게 흔들렸습니다. 무게만 늘고 비용이 폭발했습니다.",
            "attempt2_fail": "그래서 대각선 브레이스를 곳곳에 넣어 흔들림을 막았습니다. 하지만 바람과 공명하는 순간에는 강성만으로 버티기에 한계가 있었습니다.",
            "breakthrough": "해법은 반대로 흔들려 주는 것이었습니다. 빌딩 꼭대기에 수백 톤의 거대한 추를 매달아, 건물이 흔들릴 때 반대 방향으로 움직이게 했습니다. 이 질량 댐퍼가 진동 에너지를 흡수했습니다.",
            "complete": "타이베이 101의 660톤 구상체가 그 주인공입니다. 바람이 불면 건물은 덜 흔들리고, 추만 조용히 흔들립니다. 진동을 막는 대신 다른 진동으로 상쇄한 것입니다.",
        },
        "queries": {
            "hook": "skyscraper tall city sunlight",
            "attempt1_fail": "steel frame skyscraper construction",
            "attempt2_fail": "diagonal brace building steel",
            "breakthrough": "spherical tuned mass damper tower",
            "complete": "skyline glass towers day",
        },
    },
    {
        "key": "escalator_handrail",
        "title": "에스컬레이터 손잡이는 왜 조금 빠를까?",
        "stages": {
            "hook": "에스컬레이터 손잡이는 계단보다 조금 빠르게 움직입니다. 왜 그럴까요?",
            "attempt1_fail": "초기 에스컬레이터는 손잡이와 계단을 같은 속도로 맞추려 했습니다. 그런데 손잡이 장력이 약해지면 손잡이가 느려지고, 사람이 뒤로 끌리는 느낌을 받았습니다. 손잡이 체인이 늘어지면 급정지도 잦았습니다.",
            "attempt2_fail": "그래서 손잡이 장력을 더 세게 조였습니다. 하지만 무리한 힘은 마찰과 발열을 키웠고, 승객이 손잡이에 몸을 맡길 때 미묘한 불안은 남았습니다.",
            "breakthrough": "해법은 손잡이를 계단보다 약간 빠르게 돌리는 것이었습니다. 1~2% 정도 빠르면 승객의 손이 자연스럽게 앞으로 가고 몸이 뒤로 쏠리지 않습니다. 손잡이도 늘 팽팽하게 당겨집니다. 승객은 손잡이를 놓쳐도 앞으로 넘어지지 않습니다.",
            "complete": "우리가 같은 속도라고 믿는 그 손잡이 안에, 넘어짐을 막는 작은 앞서감이 숨어 있습니다.",
        },
        "queries": {
            "hook": "escalator handrail closeup",
            "attempt1_fail": "escalator steps moving",
            "attempt2_fail": "escalator mechanism wheel",
            "breakthrough": "person holding escalator handrail",
            "complete": "escalator shopping mall bright",
        },
    },
    {
        "key": "pressure_cooker",
        "title": "압력밥솥은 왜 터지지 않을까?",
        "stages": {
            "hook": "압력밥솥은 왜 터지지 않을까요? 안에는 대기압의 두 배에 가까운 증기 압력이 들어 있습니다.",
            "attempt1_fail": "처음엔 뚜껑을 무겁게 눌러 닫았습니다. 그러다 증기가 새지 않으니 압력이 계속 쌓였고, 밸브가 막히면 뚜껑이 통째로 튀어 올랐습니다.",
            "attempt2_fail": "그래서 위에 무거운 추를 올려 압력을 조절했습니다. 추는 정해진 압력에서 흔들리며 증기를 뺐지만, 추가 막히면 압력은 갈 곳을 잃었습니다.",
            "breakthrough": "해법은 두 겹 안전장치였습니다. 평소에는 압력조절기와 무게추가 증기를 내보내고, 압력이 위험 수준을 넘으면 가장 약한 고무패킹이 먼저 터지거나 밸브가 열려 증기를 밖으로 쏟아냅니다.",
            "complete": "그래서 압력밥솥은 일부러 약한 부분을 남겨 두었습니다. 가장 약한 곳이 먼저 무너지게 만들어 더 큰 사고를 막는 설계입니다. 밥솥 안의 압력은 늘 안전선 안에 머뭅니다.",
        },
        "queries": {
            "hook": "pressure cooker kitchen steam",
            "attempt1_fail": "old pot lid kitchen",
            "attempt2_fail": "pressure cooker weight valve",
            "breakthrough": "pressure cooker rubber gasket lid",
            "complete": "warm kitchen rice cooker bright",
        },
    },
    {
        "key": "earthquake_building",
        "title": "지진이 나도 아파트는 왜 버틸까?",
        "stages": {
            "hook": "지진이 나도 아파트는 왜 버틸까요? 벽을 더 두껍게 만들었을까요?",
            "attempt1_fail": "처음엔 기둥과 벽을 두껍고 단단하게 만들었습니다. 하지만 땅이 흔들리면 단단한 건물은 힘을 못 이겨 균열이 가거나 아래층이 무너져 내렸습니다.",
            "attempt2_fail": "그래서 철근을 더 많이 넣고 접합부를 보강했습니다. 강도는 올라갔지만 지진 에너지를 흡수하지 못하면 큰 흔들림에서 결국 부서졌습니다.",
            "breakthrough": "해법은 건물이 조금 흔들리게 두는 것이었습니다. 철골을 유연하게 설계하고, 바닥과 기둥 사이에 댐퍼를 넣어 흔들림을 열로 바꿨습니다. 지반과 건물 사이에 고무 받침을 넣어 땅의 진동이 올라오는 것도 줄입니다.",
            "complete": "지진을 막아서 이기는 것이 아니라 흔들림을 받아내고 흘려보내는 겁니다. 좋은 내진 설계는 가끔 일부러 약해집니다. 흔들려도 무너지지 않는 것이 핵심입니다.",
        },
        "queries": {
            "hook": "apartment buildings city sunny",
            "attempt1_fail": "concrete wall crack closeup",
            "attempt2_fail": "steel rebar column construction",
            "breakthrough": "base isolation rubber bearing building",
            "complete": "modern apartment complex daylight",
        },
    },
    {
        "key": "bridge_expansion_joint",
        "title": "여름철 다리에는 왜 틈이 있을까?",
        "stages": {
            "hook": "여름철 긴 다리는 왜 이음매가 꼭 필요할까요? 그 틈이 없다면 다리가 휘어 버립니다.",
            "attempt1_fail": "처음엔 다리를 이음매 없이 한 덩어리로 이었습니다. 그런데 무더위에 철과 콘크리트가 늘어나면서 다리 끝이 밀려 올라갔고, 곳곳에 균열이 생겼습니다.",
            "attempt2_fail": "그래서 이음매를 아주 좁게 만들었습니다. 겨울에 수축할 때 틈이 벌어지고, 여름에 팽창하면 다시 막혀 버렸습니다. 차량은 그 위를 지날 때마다 크게 튀었습니다.",
            "breakthrough": "해법은 늘어난 길이를 계산해 미리 비워 두는 것이었습니다. 강판과 고무, 톱니 모양 맞물림으로 된 신축이음을 넣어 여름에는 닫히고 겨울에는 벌어지며 차량 소음까지 줄였습니다. 도로와 다리 사이 틈도 같은 원리입니다.",
            "complete": "우리가 지날 때 덜컹거리는 그 이음매는 다리가 숨을 쉬는 틈입니다. 여름에는 닫히고 겨울에는 벌어지며, 다리가 부서지지 않게 지켜 냅니다.",
        },
        "queries": {
            "hook": "long road bridge summer",
            "attempt1_fail": "concrete bridge crack",
            "attempt2_fail": "bridge seam steel gap",
            "breakthrough": "bridge expansion joint closeup",
            "complete": "car crossing bridge sunny",
        },
    },
    {
        "key": "welded_rail",
        "title": "기차 레일은 여름에 어떻게 늘어날까?",
        "stages": {
            "hook": "기차 레일은 여름에 어떻게 늘어난 길이를 견딜까요? 레일은 온도에 따라 눈에 보이게 늘어납니다.",
            "attempt1_fail": "옛날 레일은 20미터씩 이어 붙이고 사이에 틈을 두었습니다. 여름 팽창은 견뎠지만, 기차는 그 틈마다 덜컹거렸고 소음과 균열이 잦았습니다.",
            "attempt2_fail": "그래서 틈을 아주 좁게 줄였습니다. 하지만 겨울에 수축하며 레일이 끊어지고, 여름철에는 좌굴하는 사고가 생겼습니다.",
            "breakthrough": "해법은 레일을 수 킬로미터씩 이어 용접한 뒤 미리 당겨 두는 것이었습니다. 레일이 늘어나지 않도록 인장력을 걸어 두니 틈 없이도 여름과 겨울을 견뎠습니다. 양 끝 신축이음이 팽창을 흡수합니다.",
            "complete": "그 덕분에 고속열차는 시속 300킬로미터에서도 덜컹이지 않고 달립니다. 이어 붙이지 않은 긴 레일이 오히려 더 안전했습니다. 레일은 계절마다 스스로 힘을 조절합니다.",
        },
        "queries": {
            "hook": "railway track long straight",
            "attempt1_fail": "old train rail joint",
            "attempt2_fail": "railway track sunny",
            "breakthrough": "welded steel rail closeup",
            "complete": "high speed train bright day",
        },
    },
    {
        "key": "double_glazing",
        "title": "겨울 창문에 물방울이 맺히는 이유는?",
        "stages": {
            "hook": "겨울에 창문에 물방울이 맺히는 이유, 그냥 닦으면 될까요? 닦아도 다음 날 또 생깁니다.",
            "attempt1_fail": "처음엔 유리를 두껍게 한 장 썼습니다. 그런데 밖은 차갑고 방 안은 따뜻하니 실내 공기가 유리에서 식으며 물방울이 생겼습니다. 두꺼운 유리는 무겁고 깨지기도 쉬웠습니다.",
            "attempt2_fail": "그래서 창틀을 꽉 막아 바깥 공기를 막았습니다. 그러나 결로는 사라지지 않았고, 환기가 안 되니 곰팡이가 늘었습니다.",
            "breakthrough": "해법은 유리 사이에 공기층을 두는 것이었습니다. 두 장의 유리 사이에 공기를 가두거나 아르곤 가스를 채우면 열이 빠져나가는 속도가 크게 줄고, 안쪽 유리 표면이 차가워지지 않아 결로도 줄어듭니다. 여름에는 바깥 열도 막아 줍니다.",
            "complete": "창문을 막는 것이 아니라 열이 빠져나갈 길을 끊은 것입니다. 이중창은 그렇게 겨울을 버팁니다. 유리 한 장이 더 늘었을 뿐인데 난방비가 달라집니다.",
        },
        "queries": {
            "hook": "window condensation winter morning",
            "attempt1_fail": "single glass window room",
            "attempt2_fail": "mold window frame corner",
            "breakthrough": "double glazing window glass layers",
            "complete": "bright cozy room window winter",
        },
    },
    {
        "key": "cooling_tower",
        "title": "냉각탑은 왜 쌍곡선 모양일까?",
        "stages": {
            "hook": "발전소의 거대한 냉각탑은 왜 위가 좁고 아래가 넓은 쌍곡선 모양일까요? 정답은 모양 그 자체에 있습니다.",
            "attempt1_fail": "처음엔 원통형이나 직선 탑을 만들었습니다. 그런데 높이 올라갈수록 바람을 견디는 힘이 약해져 무너지거나, 냉각 효율이 떨어졌습니다.",
            "attempt2_fail": "그래서 벽을 더 두껍게 쌓았습니다. 무게는 버텼지만 비용과 기초 공사가 너무 커졌고, 탑을 더 높이 세우기는 어려웠습니다.",
            "breakthrough": "해법은 모양 그 자체였습니다. 쌍곡선은 같은 재료로도 가장 단단한 구조이고, 아래로 들어온 바람이 위로 빠져나가며 자연 통풍을 만듭니다. 물은 그 공기와 만나 조금씩 증기가 됩니다. 모터 없이도 물을 식힐 수 있었습니다.",
            "complete": "덩치는 거대하지만 원리는 단순합니다. 힘은 가장 좁은 목에서 넓게 퍼지고, 공기는 스스로 위로 오릅니다. 그 안에는 바람과 구조의 오랜 계산이 숨어 있습니다.",
        },
        "queries": {
            "hook": "cooling tower power plant",
            "attempt1_fail": "industrial chimney tower",
            "attempt2_fail": "concrete tower construction",
            "breakthrough": "hyperbolic cooling tower steam",
            "complete": "power plant sunny sky",
        },
    },
    {
        "key": "light_bulb",
        "title": "전구는 왜 점점 덜 뜨거워졌을까?",
        "stages": {
            "hook": "백열전구는 왜 뜨거울까요? 우리는 전구 하면 빛을 먼저 떠올리지만, 사실 전기의 대부분은 열로 사라집니다. 그건 효율이 아주 나쁜 방식입니다.",
            "attempt1_fail": "에디슨의 첫 전구는 탄소 필라멘트였습니다. 하지만 금세 타 버려서 오래 켜 둘 수 없었고, 연구자들은 며칠을 밤새며 필라멘트 재료를 바꿔 실험했습니다.",
            "attempt2_fail": "그래서 텅스텐을 썼습니다. 녹는점이 높아 오래 버텼지만, 전기의 90% 이상을 빛이 아니라 열로 바꿨습니다. 방이 뜨거워지고 전기요금은 올라갔습니다.",
            "breakthrough": "해법은 빛을 내는 방식을 바꾼 반도체 LED였습니다. 작은 반도체 칩 하나에서 빛이 나오게 만들었고, 같은 밝기에 전력을 10분의 1 수준으로 줄였습니다.",
            "complete": "빛을 더 세게 만드는 대신 열을 덜 내게 바꾼 것입니다. 전구의 역사는 밝기보다 효율의 역사였습니다. 오래 쓰고 덜 쓰는 쪽으로 진화한 것입니다.",
        },
        "queries": {
            "hook": "light bulb glowing warm",
            "attempt1_fail": "old carbon filament bulb",
            "attempt2_fail": "incandescent bulb closeup",
            "breakthrough": "led bulb bright white",
            "complete": "bright lamp room daylight",
        },
    },
    {
        "key": "frozen_pipe",
        "title": "영하의 밤 수도관은 왜 터질까?",
        "stages": {
            "hook": "영하로 떨어진 밤, 수도관은 왜 터질까요? 다음 날 아침 물이 한 방울도 나오지 않는 이유입니다.",
            "attempt1_fail": "물이 얼면 얼음이 관을 밀어낸다고 생각했습니다. 하지만 물은 얼 때 부피가 약 9% 커집니다. 닫힌 관 안에서 얼음이 팽창하자 관이 버티지 못했습니다.",
            "attempt2_fail": "그래서 관을 더 두껍게 깔았습니다. 그러나 추운 밤이 몇 시간만 이어져도 관 속 물이 그대로 얼어 버리면 두께 문제가 아니었습니다. 문제는 관이 아니라 그 안에 갇힌 물이었습니다.",
            "breakthrough": "해법은 관 속에 물을 붙잡아 두지 않는 것이었습니다. 수도꼭지를 아주 조금 틀어 물을 계속 흐르게 하거나, 쓰지 않는 관의 물을 빼 두고, 관은 보온재와 열선으로 감쌌습니다.",
            "complete": "물이 얼지 않게 막는 대신 얼어도 터질 틈을 만들지 않은 것입니다. 작은 물방울 하나면 수도관을 지킬 수 있습니다. 겨울밤에 수도꼭지를 살짝 틀어 두라는 말, 오늘부터는 이유를 아시겠죠.",
        },
        "queries": {
            "hook": "frozen pipe winter house",
            "attempt1_fail": "ice block frozen water",
            "attempt2_fail": "snowy house winter night",
            "breakthrough": "pipe insulation heating cable",
            "complete": "water tap running clear",
        },
    },
    {
        "key": "ship_bulkhead",
        "title": "타이타닉은 왜 침몰했을까?",
        "stages": {
            "hook": "타이타닉호는 왜 침몰했을까요? 배에는 방수 칸이 여럿 있었는데 말입니다.",
            "attempt1_fail": "초기 배는 배 밑에 구멍이 나면 물이 배 전체로 퍼졌습니다. 그래서 배 안을 여러 칸으로 나누는 방수 격벽을 만들었습니다.",
            "attempt2_fail": "하지만 타이타닉의 격벽은 위쪽이 막혀 있지 않았습니다. 물이 차오르면 격벽을 넘어 옆 칸으로 흘러들었고, 여섯 칸이 잠기자 배는 기울었습니다.",
            "breakthrough": "해법은 격벽을 위까지 닫고 배를 벽 두 겹으로 감싸는 것이었습니다. 이중선체는 바깥이 뚫려도 안쪽 벽이 버텼고, 칸마다 물을 고립시켜 배 전체로 번지지 않게 했습니다.",
            "complete": "물을 막는 것보다 물이 옮는 길을 끊는 것이 중요했습니다. 큰 배일수록 칸막이는 더 작아야 한다는 교훈을 남기고 타이타닉은 가라앉았습니다. 지금의 모든 큰 배에는 그날의 칸막이가 남아 있습니다.",
        },
        "queries": {
            "hook": "large ship ocean daylight",
            "attempt1_fail": "old ship hull damage",
            "attempt2_fail": "ship interior watertight door",
            "breakthrough": "double hull ship cross section",
            "complete": "modern cruise ship sea",
        },
    },
)

SEED_KEYS = tuple(s["key"] for s in SEEDS)
SEED_BY_KEY = {s["key"]: s for s in SEEDS}


def seed_list():
    """예시 주제 시드 목록 — 겹치지 않는 제목 16개."""
    return [{"key": s["key"], "title": s["title"], "hook": s["stages"]["hook"]} for s in SEEDS]


def seed_for(index):
    return SEEDS[int(index or 0) % len(SEEDS)]


def next_seed(used_titles=None):
    """아직 쓰지 않은 첫 시드 → dict | None (모두 썼으면 None)."""
    used = {_norm_key(t) for t in (used_titles or []) if _norm_key(t)}
    for s in SEEDS:
        if _norm_key(s["title"]) not in used:
            return s
    return None


# ---------------------------------------------------------------- 구조 · 길이
def stage_name(raw):
    """단계 이름 정규화 ('① hook' · 'attempt1_fail' · '1차 시도' → 정식 이름)."""
    t = str(raw or "").strip().lower()
    t = _NUM_MARK.sub(lambda m: m.group(3) or "", t).strip()
    t = re.sub(r"^[\s\.\)\]:：\-\*#>\[\]\(]+", "", t)
    compact = re.sub(r"[^0-9a-z가-힣]+", "", t)
    if not compact:
        return ""
    if compact in _STAGE_COMPACT:
        return _STAGE_COMPACT[compact]
    for k in sorted(_STAGE_COMPACT, key=len, reverse=True):
        if k and k in compact:
            return _STAGE_COMPACT[k]
    return ""


def script_text(script):
    """단계 텍스트를 이어 한 덩어리 대본으로 — 글자 수·TTS 입력용."""
    parts = []
    for st in (script or {}).get("stages") or []:
        txt = _clean(st.get("text") if isinstance(st, dict) else st)
        if txt:
            parts.append(txt)
    if not parts and isinstance(script, str):
        return _clean(script)
    return " ".join(parts)


def estimate_seconds(value):
    """글자 수(또는 대본 문자열) → 예상 길이(초). 이 템플릿은 6.4자/초."""
    if isinstance(value, str):
        n = _chars(value)
    else:
        try:
            n = float(value or 0)
        except Exception:
            n = 0.0
    return round(n / CHARS_PER_SEC, 1)


def target():
    return {"secMin": SEC_MIN, "secMax": SEC_MAX, "charsMin": CHARS_MIN,
            "charsMax": CHARS_MAX, "charsPerSec": CHARS_PER_SEC,
            "stages": list(STAGES), "stageMinChars": dict(STAGE_MIN_CHARS)}


def _stage_items(script):
    """[{stage,text}] 를 정규화해 돌려준다 (dict/문자열/시드 모두 허용)."""
    out = []
    if isinstance(script, str):
        parsed = parse_script(script)
        return parsed.get("stages") or []
    if not isinstance(script, dict):
        return out
    raw = script.get("stages")
    if isinstance(raw, dict):
        for k in STAGES:
            if k in raw:
                out.append({"stage": k, "text": _clean(raw.get(k))})
        for k, v in raw.items():
            nk = stage_name(k)
            if nk and nk not in [x["stage"] for x in out]:
                out.append({"stage": nk, "text": _clean(v)})
        return out
    if isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                nm = stage_name(it.get("stage") or it.get("name") or it.get("label"))
                txt = _clean(it.get("text") or it.get("line") or it.get("content"))
            else:
                nm, txt = stage_name(it), _clean(it)
            if nm or txt:
                out.append({"stage": nm, "text": txt})
    return out


def parse_script(raw):
    """LLM 응답(JSON 문자열 · dict · 줄글) → 정규화된 5단계 대본.

    반환: {title, hook, stages:[{stage,text}], queries, unlabeled}
    · JSON 이 아니면 'hook:' · '① 후킹' · 'attempt1_fail:' 같은 단계 머리표를 찾아 나눈다.
    """
    data = raw
    if isinstance(raw, str):
        s = raw.strip()
        data = None
        m = re.search(r"\{[\s\S]*\}", s)
        if m:
            try:
                data = json.loads(m.group(0))
            except Exception:
                data = None
        if data is None:
            stages, cur, buf = [], "", []

            def _flush():
                if cur and buf:
                    stages.append({"stage": cur, "text": _clean(" ".join(buf))})

            for line in s.splitlines():
                ln = line.strip()
                if not ln:
                    continue
                mm = _HEAD_RE.match(ln)
                if mm:
                    head, rest = mm.group(1), mm.group(2)
                    nm = stage_name(head)
                    if not nm:
                        hy = _NUM_MARK.match(head)
                        if hy:
                            idx = _STAGE_ORDER_MARK.get(hy.group(1) or "") or int(hy.group(2) or 0)
                            nm2 = stage_name(hy.group(3))
                            nm = nm2 or (STAGES[idx - 1] if 1 <= idx <= len(STAGES) else "")
                    if nm:
                        _flush()
                        cur, buf = nm, ([rest] if rest else [])
                        continue
                # 콜론 없이 '① 후킹 질문 ...' 처럼 번호·라벨로 시작하는 줄
                hy2 = _NUM_MARK.match(ln)
                if hy2:
                    idx = _STAGE_ORDER_MARK.get(hy2.group(1) or "") or int(hy2.group(2) or 0)
                    rest = hy2.group(3) or ""
                    nm3 = stage_name(rest.split(" ")[0]) or (STAGES[idx - 1] if 1 <= idx <= len(STAGES) else "")
                    if nm3:
                        _flush()
                        cur, buf = nm3, [rest]
                        continue
                if cur:
                    buf.append(ln)
            _flush()
            data = {"stages": stages, "title": ""}
    if not isinstance(data, dict):
        return {"title": "", "hook": "", "stages": [], "queries": {}, "unlabeled": str(raw or "")}
    items = _stage_items(data)
    # 번호만 붙은 5줄(라벨 없음)이면 순서대로 5단계로 본다
    if items and not any(x.get("stage") for x in items) and len(items) == len(STAGES):
        items = [{"stage": k, "text": x["text"]} for k, x in zip(STAGES, items)]
    unlabeled = " ".join(x["text"] for x in items if not x.get("stage")) if items else ""
    items = [x for x in items if x.get("stage")]
    qs = data.get("queries") if isinstance(data.get("queries"), dict) else {}
    if not qs and isinstance(data.get("visualQueries"), dict):
        qs = data.get("visualQueries")
    hook = _clean(data.get("hook") or "")
    if not hook:
        for x in items:
            if x["stage"] == "hook":
                hook = x["text"]
                break
    return {"title": _clean(data.get("title") or data.get("keyword") or ""), "hook": hook,
            "stages": items, "queries": {stage_name(k) or k: _clean(v) for k, v in qs.items()},
            "unlabeled": unlabeled}


def validate(script):
    """5단계 구조·순서·최소 글자·전체 글자 수(60~72초)를 검사한다.

    반환: {ok, issues[], chars, seconds, lengthOk, secOk, orderOk, missing[],
           shortStages[], stages:{name:{chars,min,ok}}, stageOrder[]}
    """
    items = _stage_items(script)
    by_stage = {}
    order = []
    for it in items:
        nm = it.get("stage") or ""
        if nm and nm not in by_stage:
            by_stage[nm] = it.get("text") or ""
            order.append(nm)
    missing = [k for k in STAGES if not _clean(by_stage.get(k))]
    seen = [k for k in order if k in STAGES and _clean(by_stage.get(k))]
    order_ok = (seen == [k for k in STAGES if k in seen])
    stage_info = {}
    short_stages = []
    for k in STAGES:
        txt = _clean(by_stage.get(k))
        n = _chars(txt)
        ok = n >= int(STAGE_MIN_CHARS.get(k, 0))
        stage_info[k] = {"chars": n, "min": int(STAGE_MIN_CHARS.get(k, 0)), "ok": ok}
        if txt and not ok:
            short_stages.append(k)
    total = _chars(script_text({"stages": [{"stage": k, "text": by_stage.get(k) or ""} for k in STAGES]}))
    secs = estimate_seconds(total)
    length_ok = CHARS_MIN <= total <= CHARS_MAX
    sec_ok = SEC_MIN <= secs <= SEC_MAX
    issues = []
    if missing:
        issues.append("빠진 단계: " + ", ".join(missing))
    if not order_ok:
        issues.append("단계 순서가 어긋남: " + " → ".join(seen))
    for k in short_stages:
        issues.append("%s 단계가 짧음(%d자 < 최소 %d자)"
                      % (STAGE_LABELS.get(k, k), stage_info[k]["chars"], stage_info[k]["min"]))
    if not length_ok:
        issues.append("글자 수 %d자 — %d~%d자(약 60~72초) 밖" % (total, CHARS_MIN, CHARS_MAX))
    if not sec_ok:
        issues.append("예상 길이 %.1f초 — %d~%d초 밖" % (secs, SEC_MIN, SEC_MAX))
    extra = [k for k in order if k not in STAGES]
    ok = not (missing or not order_ok or short_stages or not length_ok or not sec_ok)
    return {"ok": ok, "issues": issues, "chars": total, "seconds": secs,
            "lengthOk": length_ok, "secOk": sec_ok, "orderOk": order_ok,
            "missing": missing, "shortStages": short_stages, "stages": stage_info,
            "stageOrder": seen, "extraStages": extra}


def fallback_script(seed_or_key):
    """시드에서 그대로 만든 5단계 대본 (AI 실패 시에도 구조를 지킨다)."""
    seed = seed_or_key
    if isinstance(seed_or_key, str):
        seed = SEED_BY_KEY.get(seed_or_key) or next(
            (s for s in SEEDS if _norm_key(s["title"]) == _norm_key(seed_or_key)), None)
    if not isinstance(seed, dict):
        seed = SEEDS[0]
    stages = seed.get("stages")
    if isinstance(stages, dict):
        items = [{"stage": k, "text": _clean(stages.get(k))} for k in STAGES]
    else:
        items = _stage_items(seed)
    return {"title": _clean(seed.get("title")) or "원리·공학",
            "hook": _clean((stages or {}).get("hook")) if isinstance(stages, dict) else "",
            "stages": items,
            "queries": dict(seed.get("queries") or {}),
            "seedKey": seed.get("key") or ""}


# ---------------------------------------------------------------- 대본 프롬프트
PROMPT_RULES = """당신은 한국 유튜브 '알고보면 TV'의 쇼츠 작가입니다. 40~70대 중장년과 온 가족이 멈춰 보는
「시도 → 실패 → 다음 해법 → 완성」 원리·공학 쇼츠 대본 하나를 씁니다.

[고정 구조 — 5단계를 모두, 이 순서로 써야 합니다]
1. hook — 첫 문장부터 후킹 질문 ("~은 어떻게 만들었을까?", "~는 왜 버틸까?")
2. attempt1_fail — 1차 시도 → 예상 못한 실패 (구체적 사례·재료·연도)
3. attempt2_fail — 2차 시도 → 또 다른 한계 (왜 그것만으로는 부족했는지)
4. breakthrough — 핵심 원리 전환 → 돌파 해법 (장치 이름·작동 원리를 구체적으로)
5. complete — 완성·반전 한 줄 정리 (짧고 기억에 남는 결론)

[분량 — 반드시 지킬 것]
- 전체 384~460자 (한국어 낭독 6.4자/초로 60~72초)
- 단계 최소 글자: hook 35자 · attempt1_fail 55자 · attempt2_fail 55자 · breakthrough 85자 · complete 35자
- 낮고 차분한 1인 낭독 톤, "~습니다" 문장으로. 문장은 한 번에 24자 안팎으로 끊어 자막이 쉽게 읽히게.

[사실·태도]
- 확인된 공학·역사 사실만 씁니다. 숫자·연도·이름을 지어내지 말고, 모르면 넣지 마세요.
- "무조건", "100%", 공포 과장·미신·정치·종교 표현은 쓰지 않습니다.
- 어려운 용어는 나오자마자 쉬운 말로 한 번 더 풀어 줍니다.

[시각 자료 — 단계마다 다른 밝은 실사]
- 각 단계에 밝은 자연광 실사(Pixabay 사진·영상 클립)용 검색어를 영문 2~4단어로 하나씩 답니다.
- 같은 검색어·같은 사진을 두 번 쓰지 않습니다(전체 자산 중복 0).
- 어둡거나 흐린 사진, 글자·로고가 있는 사진, 단계 내용과 무관한 음식·사물은 쓰지 않습니다.

[출력 — JSON 하나만, 다른 말 없이]
{"title": "쇼츠 제목(질문형 한 줄)",
 "hook": "hook 문장 그대로",
 "stages": [
   {"stage": "hook", "text": "..."},
   {"stage": "attempt1_fail", "text": "..."},
   {"stage": "attempt2_fail", "text": "..."},
   {"stage": "breakthrough", "text": "..."},
   {"stage": "complete", "text": "..."}
 ],
 "queries": {"hook": "english photo query", "attempt1_fail": "...", "attempt2_fail": "...",
             "breakthrough": "...", "complete": "..."}}
"""


def build_prompt(topic, seed=None, extra_rules=""):
    """원리·공학 쇼츠 대본 프롬프트 — 주제 한 줄 + 선택 시드(사실 근거)."""
    title = _clean(topic.get("title") if isinstance(topic, dict) else topic) or "원리·공학"
    hint = _clean(topic.get("hook") if isinstance(topic, dict) else "") or ""
    lines = [PROMPT_RULES.strip(), "", "[이번 주제]", "- 제목: " + title]
    if hint:
        lines.append("- 후킹 힌트: " + hint)
    if seed is None and isinstance(topic, dict):
        key = topic.get("seedKey") or ""
        seed = SEED_BY_KEY.get(key) if key else None
        if seed is None and _norm_key(title) in {_norm_key(s["title"]) for s in SEEDS}:
            seed = next(s for s in SEEDS if _norm_key(s["title"]) == _norm_key(title))
    if isinstance(seed, dict) and isinstance(seed.get("stages"), dict):
        lines.append("")
        lines.append("[사실 근거 — 이 시드의 흐름을 참고해 문장은 새로 다듬어도 됩니다]")
        for k in STAGES:
            lines.append("- %s(%s): %s" % (STAGE_LABELS.get(k, k), k, _clean(seed["stages"].get(k))))
    lines.append("")
    lines.append("지금 이 주제로 위 JSON 스키마 하나만 출력하세요. 전체 %d~%d자(%d~%d초), 5단계 순서 고정."
                 % (CHARS_MIN, CHARS_MAX, SEC_MIN, SEC_MAX))
    if extra_rules:
        lines.extend(["", _clean(extra_rules)])
    return "\n".join(lines)


# ---------------------------------------------------------------- 장면 계획 · 시각 규칙
def scene_plan(script):
    """5단계 대본 → 쇼츠 컷 목록 [{index, stage, label, text, chars, seconds, start, end, query}].

    · 초는 6.4자/초로 배분, 합은 대본 추정 길이(validate 의 seconds)와 맞춘다.
    · 검색어가 없으면 단계 라벨로 기본 영문 검색어를 만든다.
    """
    items = _stage_items(script)
    by_stage = {}
    for it in items:
        if it.get("stage") and it["stage"] not in by_stage:
            by_stage[it["stage"]] = it["text"]
    qs = {}
    if isinstance(script, dict):
        qs = script.get("queries") or {}
    out = []
    clock = 0.0
    default_q = {"hook": "engineering explanation daylight", "attempt1_fail": "old construction method",
                 "attempt2_fail": "construction problem detail",
                 "breakthrough": "engineering solution structure",
                 "complete": "completed structure sunny sky"}
    for i, k in enumerate(STAGES):
        txt = _clean(by_stage.get(k))
        if not txt:
            continue
        n = _chars(txt)
        sec = round(n / CHARS_PER_SEC, 2)
        q = _clean(qs.get(k)) or _clean(qs.get(k.replace("_fail", ""))) or default_q.get(k, "")
        out.append({"index": i, "stage": k, "label": STAGE_LABELS.get(k, k), "text": txt,
                    "chars": n, "seconds": sec, "start": round(clock, 2),
                    "end": round(clock + sec, 2), "query": q})
        clock += sec
    return out


def queries_for(script):
    """단계별 검색어 목록 — 빈 값은 빼고 순서대로(중복은 처음 것만)."""
    seen, out = set(), []
    for sc in scene_plan(script):
        q = _clean(sc.get("query"))
        key = q.lower()
        if q and key not in seen:
            seen.add(key)
            out.append(q)
    return out


def style_spec():
    """9:16 안전 구역 · 배지 · 색감 · 밝은 실사 규칙 — 알고보면 TV 통일성 유지."""
    zone = shorts_mod.vertical_safe_zone(FRAME_W, FRAME_H)
    return {"format": FORMAT, "formatLabel": FORMAT_LABEL, "badge": BADGE, "aspect": ASPECT,
            "width": FRAME_W, "height": FRAME_H, "frame": FRAME_FUNC,
            "essayFallback": ESSAY_FALLBACK_FUNC, "safeZone": zone,
            "palette": dict(PALETTE), "photoBrightMin": PHOTO_BRIGHT_MIN,
            "photoBrightGood": PHOTO_BRIGHT_GOOD, "photoExcludeWords": list(PHOTO_EXCLUDE_WORDS),
            "videoClips": True, "uniqueAssets": True, "cardSec": SHORTS_CARD_SEC}


def summary_line():
    return ("%s · %d~%d초(%d~%d자) · 5단계 %s · 시드 %d개 · 9:16 배지 '%s'"
            % (FORMAT_LABEL, SEC_MIN, SEC_MAX, CHARS_MIN, CHARS_MAX,
               " → ".join(STAGES), len(SEEDS), BADGE))


def topic_payload(seed):
    """golden_axes 주제 항목에 붙일 필드 — 형식 표시 + 5단계 대본·검색어."""
    sc = fallback_script(seed)
    v = validate(sc)
    return {"format": FORMAT, "formatLabel": FORMAT_LABEL, "formatEmoji": FORMAT_EMOJI,
            "stageOrder": list(STAGES), "seedKey": seed.get("key") or "",
            "howItWorks": {"seedKey": seed.get("key") or "", "stages": sc["stages"],
                           "queries": sc.get("queries") or {},
                           "chars": v["chars"], "seconds": v["seconds"], "ok": v["ok"]}}


# ================================================================ v2.3.37
# 독립 60~72초 세로 쇼츠(720×1280) — 본편(5~7분) 없이 5단계 풀프레임으로 바로 굽는다.
#  · 시각: queries_for() 기반 밝은 Pixabay 실사 사진 + 영상 클립 · used_urls/used_ids 중복 0
#  · 레이아웃: v2.3.33 9:16 안전 구역(배지 y≥122 · 제목 179~298 · 자막 하단≤864 · 가로 58~605)
#  · 전환: 5단계(hook → attempt1_fail → attempt2_fail → breakthrough → complete) 풀프레임
#          · 기존 4초 유입 카드 없음(끝 카드 0초)
#  · 첫 프레임: 가장 밝은 자연광 사진 + first_boost(eq=brightness=0.08:saturation=1.10)
#          · 0초 검은 페이드인 없음
SHORTS_FILE = "shorts.mp4"
SHORTS_W, SHORTS_H = FRAME_W, FRAME_H              # 720×1280 (9:16)
TITLE_BOTTOM_MAX = 298                              # 제목 박스 아랫선(px) — 안전 구역 179~298
SUB_MAX_CHARS = 26                                  # 자막 한 조각 최대 글자 수 (2줄 · 34px)
SUB_TAIL_SEC = 0.6                                  # 마지막 자막 뒤 여운
SHORTS_PHOTO_PER_PAGE = 12
SHORTS_PHOTO_MAX_PAGES = 2
SHORTS_PHOTO_MAX_TRIES = 8
SHORTS_VIDEO_EVERY = 2                              # 5단계 중 2·4단계(1·3번째 인덱스)에 영상 클립 혼합
SHORTS_BGM_VOLUME = 0.11
FIRST_FRAME_MIN_LUMA = 120.0                        # 첫 장면 사진 최소 평균 휘도 (video.FIRST_FRAME_MIN_LUMA)
FIRST_FRAME_GOOD_LUMA = 150.0                       # 이 이상이면 화사한 자연광 — 더 찾지 않는다
DEFAULT_HASHTAGS = ("#알고보면", "#원리공학", "#알고보면TV", "#지식쇼츠")
DEFAULT_PLAYLIST = "원리·공학 「시도→실패→해결」"
DEFAULT_PINNED = ("여기서 처음 시도했던 방법은 무엇이었나요? 댓글로 함께 이야기해 주세요. "
                  "구독하시면 매일 60초 원리·공학 쇼츠가 올라옵니다.")
SHORTS_AI_NOTICE = ("[안내] 이 영상의 목소리·자막·편집은 AI 프로그램이 만들었고, "
                    "실사 사진·영상은 무료 스톡 라이선스 자료입니다.")


def is_how_it_works_job(base):
    """job.base 가 how_it_works 에피소드인가 — format 또는 howItWorks 페이로드가 있으면 참."""
    if not isinstance(base, dict):
        return False
    if str(base.get("format") or "").strip().lower() == FORMAT:
        return True
    for key in ("howItWorks", "how_it_works"):
        p = base.get(key)
        if isinstance(p, dict) and (p.get("stages") or p.get("queries") or p.get("seedKey")):
            return True
        if isinstance(p, list) and p:
            return True
    if base.get("stages") and (base.get("queries") or base.get("hook")):
        return True
    return False


# ---------------------------------------------------------------- 대본 확정
def _finalize_script(sc, sd=None, title_hint="", seed_key=""):
    """파싱한 대본을 검증 — 구조·길이가 어긋나면 시드 폴백 대본으로 안전하게 내려간다."""
    sc = dict(sc or {})
    sc["title"] = _clean(sc.get("title") or title_hint)
    sc.setdefault("queries", {})
    if not sc["queries"] and isinstance(sd, dict) and isinstance(sd.get("queries"), dict):
        sc["queries"] = dict(sd["queries"])
    if not sc.get("seedKey"):
        if isinstance(sd, dict) and sd.get("key"):
            sc["seedKey"] = sd.get("key")
        elif seed_key in SEED_BY_KEY:
            sc["seedKey"] = seed_key
    v = validate(sc)
    if v["ok"]:
        if not sc["title"]:
            sc["title"] = _clean((SEED_BY_KEY.get(sc.get("seedKey") or "") or {}).get("title")) or "원리·공학"
        return sc
    fb_sd = sd
    if fb_sd is None and sc.get("seedKey") in SEED_BY_KEY:
        fb_sd = SEED_BY_KEY.get(sc["seedKey"])
    fb = fallback_script(fb_sd or SEEDS[0])
    fb["fallbackReason"] = list(v.get("issues") or [])
    return fb


def resolve_script(payload=None, seed=None, seed_key=""):
    """how_it_works 주제/에피소드 페이로드 → 검증된 5단계 대본.

    허용 입력:
      · {"title", "howItWorks": {"seedKey", "stages", "queries"}}  (golden_axes 주제 항목 · job.base)
      · {"title", "stages": [...] / {...}, "queries": {...}}       (5단계 JSON 대본)
      · JSON 문자열 또는 5단계 라벨 줄글 ("① 후킹 질문: ...")
      · {"title", "seedKey": "sea_bridge"} · 시드 제목만 · 시드 dict · None
    구조·길이가 맞지 않으면 시드 폴백 대본(fallback_script)으로 안전하게 내려간다.
    """
    title_hint = ""
    p = payload
    sd = None
    if isinstance(seed, dict):
        sd = seed
    elif isinstance(seed, str) and seed:
        sd = SEED_BY_KEY.get(seed) or next(
            (s for s in SEEDS if _norm_key(s["title"]) == _norm_key(seed)), None)
    if isinstance(p, str):
        txt = p.strip()
        if txt.startswith("{") or ("stages" in txt) or re.search(r"(hook|attempt1_fail|후킹)", txt):
            parsed = parse_script(txt)
            if parsed.get("stages"):
                return _finalize_script(parsed, sd, title_hint="", seed_key=seed_key)
        title_hint = txt
        p = {"title": txt}
    if isinstance(p, dict):
        title_hint = _clean(p.get("title") or p.get("topic") or "") or title_hint
        qs = p.get("queries") if isinstance(p.get("queries"), dict) else {}
        raw_stages = p.get("stages")
        if raw_stages:
            sc = parse_script({"title": title_hint, "stages": raw_stages, "queries": qs})
            if sc.get("stages"):
                return _finalize_script(sc, sd, title_hint,
                                        seed_key=str(seed_key or p.get("seedKey") or ""))
        hiw = p.get("howItWorks") if isinstance(p.get("howItWorks"), dict) else (
            p.get("how_it_works") if isinstance(p.get("how_it_works"), dict) else None)
        if hiw:
            raw_stages = hiw.get("stages")
            if raw_stages:
                sc = parse_script({"title": title_hint or hiw.get("title") or "",
                                   "stages": raw_stages,
                                   "queries": hiw.get("queries") or qs})
                if sc.get("stages"):
                    return _finalize_script(
                        sc, sd, title_hint,
                        seed_key=str(seed_key or hiw.get("seedKey") or p.get("seedKey") or ""))
        key = str(seed_key or p.get("seedKey") or (hiw or {}).get("seedKey") or "").strip()
        if key in SEED_BY_KEY:
            sd = SEED_BY_KEY[key]
        if sd is None and title_hint:
            sd = next((s for s in SEEDS if _norm_key(s["title"]) == _norm_key(title_hint)), None)
        if sd is not None:
            return fallback_script(sd)
        if title_hint:
            fb = fallback_script(SEEDS[0])
            fb["requestedTitle"] = title_hint
            return fb
    if sd is None and isinstance(payload, dict):
        key = str(payload.get("seedKey") or "").strip()
        if key in SEED_BY_KEY:
            sd = SEED_BY_KEY[key]
    return fallback_script(sd or SEEDS[0])


def stage_beats(script):
    """5단계 비트 목록 — scene_plan 에서 한 단계씩(라벨·글자·예상 초·검색어)."""
    out = []
    for i, sp in enumerate(scene_plan(script)):
        out.append({"index": i, "stage": sp["stage"], "label": sp["label"],
                    "text": sp["text"], "chars": sp["chars"],
                    "seconds": sp["seconds"], "query": sp["query"]})
    return out


# ---------------------------------------------------------------- 밝은 실사 소재 (사진 + 영상 클립)
def _rm(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def _photo_hay(rec):
    return " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()


def _photo_ok_for_short(rec):
    """밝은 실사 후보 필터 — 역광·어두운 태그, 도표·로고 같은 금지어, 확장자 확인."""
    hay = _photo_hay(rec)
    if any(w in hay for w in PHOTO_EXCLUDE_WORDS):
        return False
    from . import health as _health
    if any(w in hay for w in _health._BAD_PHOTO_WORDS):
        return False
    url = str(rec.get("url") or "").split("?")[0].lower()
    if not url.startswith("http"):
        return False
    if not url.endswith((".jpg", ".jpeg", ".png", ".webp")):
        return False
    return True


def photo_credit_line(rec):
    """사진·영상 출처 한 줄 — 제목 · 만든이 · 라이선스 · 제공처."""
    src = str(rec.get("source") or "").strip().lower()
    src_name = {"pixabay": "Pixabay", "openverse": "Openverse",
                "wikimedia": "Wikimedia Commons", "pexels": "Pexels",
                "unsplash": "Unsplash"}.get(src, str(rec.get("source") or "").strip())
    bits = [str(rec.get("title") or "").strip()[:60], str(rec.get("creator") or "").strip(),
            str(rec.get("license") or "").strip() or ("Pixabay License" if src == "pixabay" else ""),
            src_name]
    out = []
    for b in bits:
        if b and b not in out:
            out.append(b)
    return " · ".join(out)


def _photo_search_call(searcher, q, settings, limit, page, log=None):
    if searcher is None:
        from . import pixabay as _pb
        if _pb.key_from(settings):
            return _pb.search_photos_for(q, settings, limit=limit, page=page, log=log) or []
        from . import health as _health
        return _health.search_photos(q, settings, limit=limit, log=log, page=page) or []
    try:
        return list(searcher(q, settings, limit, page=page) or [])
    except TypeError:
        try:
            return list(searcher(q, settings, limit) or [])
        except TypeError:
            return list(searcher(q) or [])


def _default_photo_download(url, dest):
    from . import pixabay as _pb
    if _pb.is_pixabay_url(url):
        return _pb.download_photo(url, dest)
    from . import health as _health
    return _health.download_photo(url, dest)


def _mark_used(rec, used_urls, used_ids):
    u = str((rec or {}).get("url") or "")
    if u:
        used_urls.add(u)
    cid = str((rec or {}).get("id") or "")
    if cid:
        used_ids.add(cid)


def pick_photo(queries, settings, dest_dir, tag, log=None, used_urls=None, used_ids=None,
               searcher=None, downloader=None, luma_fn=None, best_bright=False,
               max_tries=SHORTS_PHOTO_MAX_TRIES, per_page=SHORTS_PHOTO_PER_PAGE,
               max_pages=SHORTS_PHOTO_MAX_PAGES,
               min_luma=PHOTO_BRIGHT_MIN, good_luma=PHOTO_BRIGHT_GOOD):
    """queries_for() 검색어로 밝은 Pixabay 실사 사진 하나 — 중복 금지 · 첫 컷은 가장 밝게.

    · used_urls · used_ids 를 영상 전체에서 공유해 같은 자산을 두 번 쓰지 않는다(v2.3.35 동일).
    · best_bright=True(첫 프레임): 평균 휘도 120(FIRST_FRAME_MIN_LUMA) 이상 중 가장 밝은 후보를 고른다.
    · 후보가 어둡거나(PHOTO_BRIGHT_MIN 58 미만) 역광·어두운 태그면 버리고 다음 후보를 본다.
    """
    from . import pixabay as _pb
    used_urls = used_urls if used_urls is not None else set()
    used_ids = used_ids if used_ids is not None else set()
    dl = downloader or _default_photo_download
    lv_fn = luma_fn or _pb.image_luma
    try:
        os.makedirs(dest_dir, exist_ok=True)
    except Exception:
        pass
    qs = []
    for q in (queries or []):
        q = _clean(q)
        if q and q not in qs:
            qs.append(q)
    if not qs:
        return None
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", str(tag or "p"))[:24] or "p"
    tried_urls, tries = set(), 0
    best_bright_rec = None
    best_soft_rec = None
    n_file = 0
    for q in qs[:3]:
        stop_all = False
        for page in range(1, max(1, int(max_pages)) + 1):
            if tries >= int(max_tries):
                break
            cands = _photo_search_call(searcher, q, settings or {}, per_page, page, log=log)
            for cand in (cands or []):
                if not isinstance(cand, dict) or tries >= int(max_tries):
                    continue
                url = str(cand.get("url") or "").strip()
                cid = str(cand.get("id") or "").strip()
                if not url or url in tried_urls:
                    continue
                if url in used_urls or (cid and cid in used_ids):
                    continue
                if not _photo_ok_for_short(cand):
                    continue
                tried_urls.add(url)
                n_file += 1
                dest = os.path.join(dest_dir, "photo_%s_%d.jpg" % (safe_tag, n_file))
                try:
                    dl(url, dest)
                except Exception:
                    continue
                tries += 1
                if not os.path.isfile(dest):
                    continue
                try:
                    lv = lv_fn(dest)
                except Exception:
                    lv = None
                if lv is not None and float(lv) < float(min_luma):
                    _rm(dest)
                    continue
                rec = dict(cand, path=dest, brightness=lv, query=q,
                           credit=photo_credit_line(cand))
                if best_bright:
                    if lv is None or float(lv) >= FIRST_FRAME_MIN_LUMA:
                        if best_bright_rec is None or float(lv or 0) > float(best_bright_rec.get("brightness") or 0):
                            if best_bright_rec is not None:
                                _rm(best_bright_rec.get("path"))
                            best_bright_rec = rec
                        else:
                            _rm(dest)
                        if best_bright_rec is not None and float(best_bright_rec.get("brightness") or 0) >= 180.0:
                            _mark_used(best_bright_rec, used_urls, used_ids)
                            return best_bright_rec
                    else:
                        _rm(dest)
                    continue
                if lv is None or float(lv) >= float(good_luma):
                    _mark_used(rec, used_urls, used_ids)
                    return rec
                if best_soft_rec is None or float(lv or 0) > float(best_soft_rec.get("brightness") or 0):
                    if best_soft_rec is not None:
                        _rm(best_soft_rec.get("path"))
                    best_soft_rec = rec
                else:
                    _rm(dest)
            if best_bright and best_bright_rec is not None \
                    and float(best_bright_rec.get("brightness") or 0) >= FIRST_FRAME_GOOD_LUMA:
                stop_all = True
                break
        if stop_all:
            break
    chosen = best_bright_rec if best_bright else None
    if chosen is None:
        chosen = best_soft_rec
    if chosen is not None:
        _mark_used(chosen, used_urls, used_ids)
    return chosen


def pick_clip(queries, settings, dest_dir, tag, log=None, used_urls=None, used_ids=None,
              searcher=None, downloader=None, luma_fn=None):
    """queries_for() 단계 검색어로 Pixabay 실사 영상 클립 하나 — 없으면 None(사진 폴백)."""
    from . import pixabay as _pb
    used_urls = used_urls if used_urls is not None else set()
    used_ids = used_ids if used_ids is not None else set()
    qs = [q for q in (_clean(x) for x in (queries or [])) if q]
    if not qs:
        return None
    try:
        rec = _pb.pick_video(qs[:3], settings or {}, dest_dir, tag, log=log,
                             used=used_urls, used_ids=used_ids,
                             searcher=searcher, downloader=downloader,
                             min_luma=PHOTO_BRIGHT_MIN, good_luma=PHOTO_BRIGHT_GOOD,
                             luma_fn=luma_fn or _pb.video_luma, max_tries=3)
    except Exception as ex:
        if log:
            log("  Pixabay 영상 클립을 건너뜁니다: %s" % str(ex)[:100])
        return None
    if rec and not rec.get("credit"):
        rec["credit"] = photo_credit_line(rec)
    return rec


def make_fallback_background(path, index=0, w=SHORTS_W, h=SHORTS_H):
    """실사 소재를 하나도 못 구했을 때의 밝은 코드 배경(0원 · 하늘/햇살 그라데이션)."""
    from PIL import Image, ImageDraw
    palettes = (((214, 236, 255), (255, 250, 238)),
                ((255, 243, 214), (232, 246, 255)),
                ((225, 245, 235), (255, 252, 244)),
                ((255, 238, 228), (236, 246, 255)),
                ((234, 244, 255), (255, 247, 230)))
    top, bot = palettes[int(index or 0) % len(palettes)]
    img = Image.new("RGB", (int(w), int(h)), top)
    d = ImageDraw.Draw(img)
    for y in range(int(h)):
        r = y / float(max(1, int(h) - 1))
        col = tuple(int(top[i] + (bot[i] - top[i]) * r) for i in range(3))
        d.line([(0, y), (int(w), y)], fill=col)
    for cx, cy, rad in ((0.78, 0.22, 0.30), (0.18, 0.62, 0.26), (0.55, 0.86, 0.20)):
        rr = int(rad * int(w))
        x, y = int(cx * w), int(cy * h)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=(255, 255, 255), width=6)
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    img.save(path, "PNG")
    return path


def collect_assets(beats, folder, settings=None, log=print, searcher=None, downloader=None,
                   video_searcher=None, video_downloader=None, luma_fn=None, video_luma_fn=None,
                   make_clips=True, video_every=SHORTS_VIDEO_EVERY):
    """5단계 검색어로 밝은 실사 사진(전 단계) + 영상 클립(선별 단계)을 모은다 → (assets, info).

    used_urls·used_ids 를 5단계 전체에서 공유해 사진·영상 자산 중복 0 (v2.3.35 와 동일).
    """
    pdir = os.path.join(folder, "assets", "photos")
    vdir = os.path.join(folder, "assets", "videos")
    os.makedirs(pdir, exist_ok=True)
    os.makedirs(vdir, exist_ok=True)
    used_urls, used_ids = set(), set()
    assets, credits, ids = [], [], []
    n_photo = n_video = n_fallback = 0
    for i, beat in enumerate(beats):
        q = _clean(beat.get("query"))
        qs = [q] if q else []
        is_first = (i == 0)
        photo = pick_photo(qs, settings or {}, pdir, "%02d" % (i + 1), log=log,
                           used_urls=used_urls, used_ids=used_ids, searcher=searcher,
                           downloader=downloader, luma_fn=luma_fn, best_bright=is_first)
        if photo is None:
            fb = os.path.join(pdir, "fallback_%02d.png" % (i + 1))
            make_fallback_background(fb, i)
            photo = {"path": fb, "url": "", "id": "", "title": "코드 배경 %d" % (i + 1),
                     "creator": "", "license": "자체 제작", "source": "own", "page": "",
                     "tags": "", "query": q, "brightness": None,
                     "credit": "코드 생성 배경 (0원)", "fallback": True}
            n_fallback += 1
        else:
            n_photo += 1
        clip = None
        want_clip = bool(make_clips) and int(video_every or 0) > 0 \
            and (i % int(video_every)) == 1 and q and not photo.get("fallback")
        if want_clip:
            clip = pick_clip(qs, settings or {}, vdir, "%02d" % (i + 1), log=log,
                             used_urls=used_urls, used_ids=used_ids,
                             searcher=video_searcher, downloader=video_downloader,
                             luma_fn=video_luma_fn)
        if clip:
            n_video += 1
            ids.append(str(clip.get("id") or clip.get("url") or ""))
            cred = "동영상: " + str(clip.get("credit") or "")
            if cred.strip() != "동영상:" and cred not in credits:
                credits.append(cred)
        if not photo.get("fallback"):
            ids.append(str(photo.get("id") or photo.get("url") or ""))
        pc = str(photo.get("credit") or "")
        if pc and pc not in credits:
            credits.append(pc)
        assets.append({"index": i, "stage": beat.get("stage"), "label": beat.get("label"),
                       "query": q, "photo": photo, "video": clip,
                       "asset_id": str((clip or photo).get("id") or (clip or photo).get("url") or "")})
    uniq = [x for x in ids if x]
    unique_n = len(set(uniq))
    dup = max(0, len(uniq) - unique_n)
    line = ("원리·공학 실사 소재: 사진 %d · 영상 클립 %d · 코드 배경 %d · "
            "고유 자산 %d / %d (중복 %d)" % (n_photo, n_video, n_fallback, unique_n, len(uniq), dup))
    if log:
        log(line)
    info = {"photos": n_photo, "videos": n_video, "fallbackBackgrounds": n_fallback,
            "ids": ids, "uniqueAssets": unique_n, "duplicates": dup, "credits": credits,
            "uniqueOk": dup == 0, "line": line}
    return assets, info


# ---------------------------------------------------------------- 자막 조각 · 장면 타임라인
def _pack_words(text, limit):
    out, cur = [], ""
    for w in str(text or "").split():
        trial = (cur + " " + w).strip() if cur else w
        if len(trial) <= limit:
            cur = trial
            continue
        if cur:
            out.append(cur)
            cur = ""
        while len(w) > limit:
            out.append(w[:limit])
            w = w[limit:]
        cur = w
    if cur:
        out.append(cur)
    return out


def split_subtitles(text, max_chars=SUB_MAX_CHARS):
    """한 단계 대본을 자막 한 조각(≤max_chars)으로 나눈다 — 문장 → 쉼표 구절 → 낱말 단위."""
    limit = max(8, int(max_chars or SUB_MAX_CHARS))
    t = _clean(text)
    if not t:
        return []
    out = []
    for sent in [x for x in re.split(r"(?<=[.!?。？！])\s+", t) if x]:
        phrases = [p.strip() for p in re.split(r"(?<=[,，·])\s+", sent) if p.strip()] or [sent]
        cur = ""
        for ph in phrases:
            if len(ph) > limit:
                if cur:
                    out.append(cur)
                    cur = ""
                out.extend(_pack_words(ph, limit))
                continue
            trial = (cur + " " + ph).strip() if cur else ph
            if len(trial) <= limit:
                cur = trial
            else:
                if cur:
                    out.append(cur)
                cur = ph
        if cur:
            out.append(cur)
    return [x for x in out if x]


def beat_cues(beat, nscene=None, max_chars=SUB_MAX_CHARS):
    """한 단계(비트)의 자막 조각 목록 [{text,start,end}] — 성우 실측 문장 시각에 맞춘다."""
    dur = float((nscene or {}).get("duration") or beat.get("seconds") or 1.0)
    dur = max(0.3, dur)
    text = _clean((beat or {}).get("text") or "")
    sents = []
    for s in ((nscene or {}).get("sentences") or []):
        st = _clean((s or {}).get("text"))
        if st:
            sents.append({"text": st, "start": s.get("start"), "end": s.get("end")})
    if sents:
        joined = _clean(" ".join(s["text"] for s in sents))
        if _norm_key(joined) != _norm_key(text):
            sents = []                     # 성우 문장이 이 단계 대본과 다르면 글자 비례로 대체
    if not sents:
        sents = [{"text": text, "start": 0.0, "end": dur}]
    out = []
    for s in sents:
        try:
            st = max(0.0, float(s.get("start") or 0.0))
            en = min(dur, float(s.get("end") or dur))
        except Exception:
            st, en = 0.0, dur
        if en <= st + 0.02:
            en = min(dur, st + 0.3)
        chunks = split_subtitles(s["text"], max_chars)
        tot = float(sum(len(c) for c in chunks) or 1)
        t = st
        for c in chunks:
            d = max(0.05, (en - st) * len(c) / tot)
            out.append({"text": c, "start": round(max(0.0, t), 3),
                        "end": round(min(dur, t + d), 3)})
            t += d
    if out:
        out[0]["start"] = 0.0
        for a, b in zip(out, out[1:]):
            a["end"] = max(a["start"] + 0.05, b["start"])
        out[-1]["end"] = max(out[-1]["start"] + 0.05, round(dur, 3))
    return out


def scene_timeline(beats, narration_scenes=None, gap=0.8, xfade=None, tail=SUB_TAIL_SEC):
    """5단계 비트 → 장면별 그림 길이(초)와 시작 시각 — xfade 0.8초 겹침을 보정한다."""
    from . import video as _video
    xf = float(_video.XFADE if xfade is None else xfade)
    n = len(beats or [])
    durs = []
    for i, b in enumerate(beats or []):
        ns = narration_scenes[i] if (narration_scenes and i < len(narration_scenes)) else None
        d = float((ns or {}).get("duration") or (b or {}).get("seconds") or 1.0)
        durs.append(max(0.3, round(d, 3)))
    out = []
    acc = 0.0
    for i, d in enumerate(durs):
        if i < n - 1:
            pd = round(d + float(gap) + xf, 3)
        else:
            pd = round(d + xf + float(tail or 0.0), 3)
        out.append({"index": i, "stage": (beats[i] or {}).get("stage") if i < n else "",
                    "voiceStart": round(acc, 3), "audio": d, "duration": pd})
        acc = round(acc + pd - xf, 3)
    return out


# ---------------------------------------------------------------- 9:16 프레임 (배지 · 제목 · 하단 자막)
def make_beat_frame(path, title, subtitle, badge=BADGE, w=SHORTS_W, h=SHORTS_H,
                    title_bottom_max=TITLE_BOTTOM_MAX):
    """v2.3.37 — 5단계 풀프레임 위에 얹는 9:16 안전 구역 프레임(배지·제목·하단 자막).

    배지 y≥122 · 제목 179~298 · 자막 하단≤864 · 가로 58~605 — shorts.make_health_frame 그대로.
    """
    return shorts_mod.make_health_frame(path, title=title, subtitle=subtitle, badge=badge,
                                        w=w, h=h, title_lines=2, subtitle_lines=2,
                                        title_bottom_max=title_bottom_max)


def make_stage_frames(cues_by_beat, title, out_dir, badge=BADGE, max_chars=SUB_MAX_CHARS):
    """단계별 자막 조각마다 투명 프레임 PNG 를 만든다 → cues_by_beat 에 png·box 를 채운다."""
    fdir = os.path.join(out_dir, "프레임")
    os.makedirs(fdir, exist_ok=True)
    frames = []
    for i, cues in enumerate(cues_by_beat):
        for j, cue in enumerate(cues):
            png = os.path.join(fdir, "frame_%02d_%02d.png" % (i + 1, j + 1))
            info = make_beat_frame(png, title, cue["text"], badge=badge)
            cue["png"] = png
            cue["box"] = {"badge": list(info.get("badge") or ()),
                          "titleBoxes": [list(b) for b in (info.get("titleBoxes") or [])],
                          "subtitle": list(info.get("subtitle") or ()),
                          "titleText": str(info.get("titleText") or ""),
                          "subtitleText": str(info.get("subtitleText") or ""),
                          "size": list(info.get("size") or (SHORTS_W, SHORTS_H))}
            frames.append(png)
    return frames


# ---------------------------------------------------------------- 메타 · 대본 파일
def script_markdown(script):
    """5단계 대본 → 대본.md 문자열."""
    v = validate(script)
    lines = ["# " + (_clean((script or {}).get("title")) or "원리·공학"), "",
             "- 형식: %s · %s" % (FORMAT_LABEL, ASPECT),
             "- 길이: 약 %.1f초 · %d자 (%d~%d자 기준)" % (v["seconds"], v["chars"],
                                                    CHARS_MIN, CHARS_MAX), ""]
    by = {}
    for it in _stage_items(script):
        if it.get("stage") and it["stage"] not in by:
            by[it["stage"]] = it.get("text") or ""
    qs = (script or {}).get("queries") or {}
    for k in STAGES:
        lines += ["## " + STAGE_LABELS[k], "", _clean(by.get(k)) or "(없음)", ""]
        if _clean(qs.get(k)):
            lines += ["- 검색어: " + _clean(qs.get(k)), ""]
    return "\n".join(lines).rstrip() + "\n"


def build_meta(script, credits=None):
    """메타(제목·해시태그·태그·재생목록·고정 댓글) — AI 호출 0원 결정적 생성."""
    sc = script if isinstance(script, dict) else resolve_script(script)
    title = _clean(sc.get("title")) or "원리·공학"
    v = validate(sc)
    words = [w for w in re.findall(r"[가-힣]{2,}|[A-Za-z]{2,}", title)
             if w not in ("어떻게", "무엇", "왜")]
    tags = []
    for t in ["알고보면 TV", FORMAT_LABEL, "원리", "공학", "원리공학", "과학상식",
              "지식쇼츠", "60초"] + words:
        if t and t not in tags:
            tags.append(t)
    return {"title": title, "titles": [title], "altTitles": [], "description": "",
            "hashtags": list(DEFAULT_HASHTAGS), "tags": tags[:12],
            "playlist": DEFAULT_PLAYLIST, "pinned_comment": DEFAULT_PINNED,
            "credits": list(credits or []), "format": FORMAT, "formatLabel": FORMAT_LABEL,
            "chars": v["chars"], "seconds": v["seconds"], "upload": False}


def build_description(script, meta=None, credits=None):
    """유튜브 설명란 — 5단계 한 줄 요약 · 실사 출처 · 해시태그 · AI 안내."""
    sc = script if isinstance(script, dict) else resolve_script(script)
    meta = meta or build_meta(sc, credits=credits)
    title = meta.get("title") or "원리·공학"
    by = {}
    for it in _stage_items(sc):
        if it.get("stage") and it["stage"] not in by:
            by[it["stage"]] = it.get("text") or ""
    lines = [title, "", "5단계로 보는 원리"]
    for k in STAGES:
        txt = _clean(by.get(k))
        if txt:
            lines.append("· %s — %s" % (STAGE_LABELS[k], txt))
    lines += ["", SHORTS_AI_NOTICE]
    creds = [str(c).strip() for c in (credits if credits is not None
                                      else (meta.get("credits") or [])) if str(c or "").strip()]
    if creds:
        lines += ["", "🖼 실사 사진·영상 출처 (무료 스톡)"]
        lines += ["· " + c for c in creds[:20]]
    if meta.get("hashtags"):
        lines += ["", " ".join(meta["hashtags"][:5])]
    return "\n".join(lines).strip()


def save_meta_files(folder, meta, script, info=None):
    """메타.json · 유튜브_제목설명.txt 저장 → 경로 dict."""
    from . import util
    util.ensure_dir(folder)
    info = info or {}
    sc = script if isinstance(script, dict) else resolve_script(script)
    v = validate(sc)
    desc = meta.get("description") or build_description(sc, meta, credits=meta.get("credits"))
    meta = dict(meta, description=desc)
    by = {}
    for it in _stage_items(sc):
        if it.get("stage") and it["stage"] not in by:
            by[it["stage"]] = it.get("text") or ""
    sec_by = {p["stage"]: p["seconds"] for p in scene_plan(sc)}
    stages = [{"stage": k, "label": STAGE_LABELS[k], "text": _clean(by.get(k)),
               "seconds": sec_by.get(k, 0.0)} for k in STAGES]
    payload = {"title": meta.get("title"), "titles": meta.get("titles") or [meta.get("title")],
               "altTitles": meta.get("altTitles") or [], "format": FORMAT,
               "formatLabel": FORMAT_LABEL, "description": desc,
               "hashtags": meta.get("hashtags") or [], "tags": meta.get("tags") or [],
               "playlist": meta.get("playlist") or "", "pinned_comment": meta.get("pinned_comment") or "",
               "credits": meta.get("credits") or [], "stages": stages,
               "chars": int(info.get("chars") or v["chars"]),
               "seconds": float(info.get("seconds") or v["seconds"]),
               "width": int(info.get("width") or SHORTS_W),
               "height": int(info.get("height") or SHORTS_H),
               "voiceEngine": info.get("voiceEngine") or "",
               "upload": False, "created": time.strftime("%Y-%m-%d %H:%M")}
    util.write_json(os.path.join(folder, "메타.json"), payload)
    text = ["■ 제목", str(meta.get("title") or ""), "", "■ 설명란", desc, "",
            "■ 해시태그", " ".join(meta.get("hashtags") or []), "",
            "■ 검색 태그", ", ".join(meta.get("tags") or []), "",
            "■ 재생목록 추천", meta.get("playlist") or "", "",
            "■ 고정 댓글 초안", meta.get("pinned_comment") or ""]
    with open(os.path.join(folder, "유튜브_제목설명.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    return {"meta": os.path.join(folder, "메타.json"),
            "text": os.path.join(folder, "유튜브_제목설명.txt"), "data": payload}


# ---------------------------------------------------------------- 독립 세로 쇼츠 렌더
def render_how_it_works_shorts(payload=None, out_dir=None, settings=None, log=print,
                               progress=None, should_stop=None, narrator=None, searcher=None,
                               downloader=None, video_searcher=None, video_downloader=None,
                               luma_fn=None, video_luma_fn=None, bgm=True, motion=True,
                               make_clips=True, video_every=SHORTS_VIDEO_EVERY,
                               max_chars=SUB_MAX_CHARS, seed=None, seed_key="",
                               tail=SUB_TAIL_SEC):
    """v2.3.37 — how_it_works 5단계를 독립 60~72초 세로 쇼츠 MP4(720×1280)로 굽는다.

    · 입력: how_it_works 주제/대본(5단계 JSON · howItWorks 페이로드 · fallback_script(seed)).
    · 음성: speech.build_narration 경유 — Typecast 키가 있으면 Typecast(20만 자 상한 가드 그대로),
            미설정이면 기존 TTS 폴백. narrator 로 갈아 끼울 수 있다(시험용).
    · 시각: queries_for() 기반 밝은 Pixabay 실사 사진 + 영상 클립(중복 0) · 첫 프레임 밝기 보정.
    · 화면: 5단계(hook → attempt1_fail → attempt2_fail → breakthrough → complete) 풀프레임 전환,
            9:16 안전 구역 프레임(shorts.make_health_frame), 4초 유입 카드 없음.
    반환: {ok, shorts, shortsPath, title, script, beats, chars, seconds, width, height, ...}
    """
    from . import util
    from . import video as video_mod
    from . import speech as speech_mod
    from . import music as music_mod

    def _p(pct, msg=""):
        if progress:
            try:
                progress(float(pct), str(msg or ""))
            except Exception:
                pass

    out_dir = out_dir or os.path.join(os.getcwd(), "원리공학_쇼츠")
    util.ensure_dir(out_dir)
    script = resolve_script(payload, seed=seed, seed_key=seed_key)
    title = _clean(script.get("title")) or "원리·공학"
    beats = stage_beats(script)
    v = validate(script)
    log("원리·공학 독립 쇼츠: " + title)
    log("  5단계 %s · %d자 · 약 %.1f초 (%d~%d초 목표) · 720×1280 9:16"
        % (" → ".join(STAGES), v["chars"], v["seconds"], SEC_MIN, SEC_MAX))
    _p(2, "5단계 대본 확인 완료")

    # 1) 성우 — speech.build_narration 경유 (Typecast 키 있으면 Typecast · 20만 자 상한 가드 포함)
    st = dict(settings or {})
    if not st.get("mode"):
        st["mode"] = "health"
    narr_scenes_in = [{"heading": STAGE_LABELS.get(b["stage"], b["stage"]),
                       "text": b["text"]} for b in beats]
    narrator_fn = narrator or speech_mod.build_narration
    narr = narrator_fn(narr_scenes_in, out_dir, st, log=log,
                       progress=lambda p, m="": _p(2 + 28.0 * float(p or 0) / 100.0,
                                                   m or "성우 녹음 중…"),
                       should_stop=should_stop)
    if not isinstance(narr, dict) or not narr.get("wav"):
        raise RuntimeError("원리·공학 쇼츠 성우 음성을 만들지 못했습니다")
    narr_scenes = list(narr.get("scenes") or [])
    if len(narr_scenes) != len(beats):
        raise RuntimeError("원리·공학 쇼츠 성우 장면 수가 5단계와 다릅니다 (%d≠%d)"
                           % (len(narr_scenes), len(beats)))
    if should_stop and should_stop():
        raise InterruptedError("사용자가 중지했습니다")
    try:
        ffmpeg, ffprobe = util.find_ffmpeg(log)
    except Exception:
        ffmpeg, ffprobe = None, None
    ffmpeg = narr.get("ffmpeg") or ffmpeg or "ffmpeg"
    ffprobe = narr.get("ffprobe") or ffprobe or "ffprobe"
    try:
        gap = float(narr.get("gap") or 0.8)
    except Exception:
        gap = 0.8
    _p(32, "성우 녹음 완료 · 밝은 실사 사진·영상 소재를 모으는 중…")

    # 2) 시각 소재 — queries_for() 기반 밝은 Pixabay 실사 사진 + 영상 클립, 중복 0
    assets, ainfo = collect_assets(beats, out_dir, settings=st, log=log, searcher=searcher,
                                   downloader=downloader, video_searcher=video_searcher,
                                   video_downloader=video_downloader, luma_fn=luma_fn,
                                   video_luma_fn=video_luma_fn, make_clips=make_clips,
                                   video_every=video_every)
    if should_stop and should_stop():
        raise InterruptedError("사용자가 중지했습니다")
    _p(62, "실사 소재 준비 완료 · 5단계 자막 프레임을 그리는 중…")

    # 3) 5단계 자막 조각 + 9:16 안전 구역 프레임(배지·제목·하단 자막)
    cues_by_beat = [beat_cues(b, narr_scenes[i] if i < len(narr_scenes) else None, max_chars)
                    for i, b in enumerate(beats)]
    frames = make_stage_frames(cues_by_beat, title, out_dir)
    _p(75, "프레임 %d장 완료 · 영상 조립 중…" % len(frames))

    # 4) 장면 계획 — 5단계 풀프레임 전환 · 끝 카드 없음
    timeline = scene_timeline(beats, narr_scenes, gap=gap, tail=tail)
    scene_plan = []
    for i, tl in enumerate(timeline):
        a = assets[i]
        cues = [{"png": c["png"], "start": float(c["start"]), "end": float(c["end"])}
                for c in cues_by_beat[i] if c.get("png")]
        item = {"duration": float(tl["duration"]), "cues": cues, "image": a["photo"]["path"]}
        if a.get("video") and a["video"].get("path"):
            item["video"] = a["video"]["path"]
        scene_plan.append(item)

    # 5) BGM(0원 합성) + 최종 렌더 — first_boost(첫 프레임 밝기 보정) · 0초 검은 페이드인 없음
    audio_for_render = narr.get("wav")
    bgm_vol = SHORTS_BGM_VOLUME
    try:
        audio_total = float(narr.get("duration") or 0.0)
    except Exception:
        audio_total = 0.0
    if audio_total <= 0:
        audio_total = sum(t["audio"] for t in timeline) + gap * max(0, len(timeline) - 1)
    if bgm:
        adir = os.path.join(out_dir, "audio")
        util.ensure_dir(adir)
        bgm_path = os.path.join(adir, "bgm.wav")
        mixed = os.path.join(adir, "mix.wav")
        music_mod.make_bgm(bgm_path, audio_total + 6, volume=bgm_vol, style="doc")
        music_mod.mix_audio(narr["wav"], bgm_path, mixed, ffmpeg, volume=bgm_vol, total=audio_total)
        audio_for_render = mixed
        log("내레이션 + 잔잔한 첼로 BGM 믹싱 완료 (%.0f초 · 0원 자체 합성)" % audio_total)
    final = video_mod.render(
        scene_plan, out_dir, audio_for_render, log=log,
        progress=lambda p, m="": _p(75 + 23.0 * float(p or 0) / 100.0, m or "영상 조립 중…"),
        should_stop=should_stop, bgm_volume=bgm_vol, size=(SHORTS_W, SHORTS_H),
        grade=video_mod.HEALTH_GRADE, motion=bool(motion), first_boost=True)
    shorts_path = os.path.join(out_dir, SHORTS_FILE)
    if os.path.abspath(final) != os.path.abspath(shorts_path):
        if os.path.isfile(shorts_path):
            os.remove(shorts_path)
        os.replace(final, shorts_path)
    vok, vinfo = video_mod.check_video(shorts_path, ffprobe)
    if not vok:
        raise RuntimeError("원리·공학 쇼츠 mp4 를 완성하지 못했습니다 — %s (%s)"
                           % (vinfo.get("reason"), shorts_path))
    _p(100, "원리·공학 쇼츠 완성")

    clips = [a for a in assets if a.get("video")]
    seconds = round(float(vinfo.get("duration") or 0.0), 1)
    log("원리·공학 쇼츠 완성: %d초 · %d×%d · 5단계 풀프레임 · 끝 카드 없음 · 사진 %d + 영상 클립 %d · 자막 %d조각"
        % (round(seconds), int(vinfo.get("width") or 0), int(vinfo.get("height") or 0),
           ainfo["photos"], ainfo["videos"], len(frames)))
    asset_rows = []
    for a in assets:
        ph, vd = a.get("photo") or {}, a.get("video")
        asset_rows.append({
            "index": a["index"], "stage": a["stage"], "query": a["query"],
            "photo": {k: ph.get(k) for k in ("path", "url", "id", "title", "creator", "license",
                                             "source", "page", "query", "brightness", "credit", "fallback")},
            "video": ({k: vd.get(k) for k in ("path", "url", "id", "title", "creator", "license",
                                              "source", "page", "query", "credit")} if vd else None)})
    cue_rows = []
    for i, cues in enumerate(cues_by_beat):
        for c in cues:
            cue_rows.append({"stage": beats[i]["stage"], "text": c["text"],
                             "start": c["start"], "end": c["end"], "png": c.get("png"),
                             "box": c.get("box")})
    info = {"ok": True, "shorts": SHORTS_FILE, "shortsPath": shorts_path, "folder": out_dir,
            "title": title, "script": script, "scriptText": script_text(script),
            "stages": [b["stage"] for b in beats], "beats": len(beats),
            "stageOrder": list(STAGES), "chars": v["chars"], "estimateSeconds": v["seconds"],
            "seconds": seconds, "width": int(vinfo.get("width") or SHORTS_W),
            "height": int(vinfo.get("height") or SHORTS_H),
            "voiceEngine": str(narr.get("engine") or ""),
            "audioDuration": round(audio_total, 1),
            "photos": ainfo["photos"], "videos": ainfo["videos"],
            "fallbackBackgrounds": ainfo["fallbackBackgrounds"],
            "assets": asset_rows, "assetIds": ainfo["ids"],
            "uniqueAssets": ainfo["uniqueAssets"], "duplicates": ainfo["duplicates"],
            "credits": ainfo["credits"], "assetLine": ainfo["line"],
            "card": False, "endCard": "", "cardSec": 0.0,
            "fullFrameStages": True, "firstBoost": True,
            "firstFrameBoost": video_mod.FIRST_FRAME_BOOST,
            "cueCount": len(cue_rows), "cues": cue_rows, "frames": frames,
            "timeline": timeline,
            "safeZone": shorts_mod.vertical_safe_zone(SHORTS_W, SHORTS_H),
            "targetSec": [SEC_MIN, SEC_MAX], "targetChars": [CHARS_MIN, CHARS_MAX],
            "upload": False}
    return info
