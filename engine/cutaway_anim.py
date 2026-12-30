# -*- coding: utf-8 -*-
"""v2.3.71 — 🎬 0원 9:16 단면도·기계장치 애니메이션 엔진 (cutaway_shorts · 추가 비용 0원).

v2.3.71 — 성재님이 v2.3.70 6컷 시트를 보고 **"배경을밝게해"** · **"신비한건축같은 글씨체.영상수준으로"**:
  · **밝은 건축·공학 단면도 배경(`_elev_bg`)** — 어두운 밤/네이비 승강로를 밝은 라이트 콘크리트·블루그레이 단면도 톤으로 교체.
    승강로 내부 쿨화이트(#E5EAF2~#D5DDE9) · 콘크리트 벽·슬래브(#BCC6D6~#C9D2DF) · 건축선·볼트·층수 눈금(#24324A/#4A5A73)
    · 메탈릭 스틸 가이드 레일(#7A899E~#A0AEC0) · 노랑/차콜 경고 줄무늬 · 벽면 그라데이션 셰이딩 · 치수 눈금(dimension ticks) · 소프트 조명.
  · **카·부품 고대비** — 카 내부 크림 화이트(#FFF9EC) + 짙은 네이비/스틸 프레임(#2B3B55) · 불꽃/스파크 진한 아웃라인 + 글로우
    · 초록 안전등(#10B981) · 빨간 경광등(#EF4444) · 속도선·와이어·균형추를 밝은 배경용으로 재조정.
  · **타이포그래피 업그레이드(신비한 건축사전 결)** — OFL 번들 **Pretendard Bold / ExtraBold**(assets/fonts) 실제 굵은 웨이트 + 타이트 자간(tracking)
    · 상단 타이틀 2톤(짙은 네이비 + 오렌지 강조 키워드) · 자막 핵심어 골드 하이라이트 · 콜아웃·치수 눈금·꺾임 지시선 에디토리얼 마감.
  · **오버레이 대비** — 밝은 상단 쿨화이트 베일 + 다크네이비 타이틀 · 짙은 네이비 반투명 유리 HUD(262×116)·하단 캡슐 자막(38px · SUB_BOTTOM 1528) 유지.
  · **1컷 `8가닥 와이어` 콜아웃 완전 분리** — 오른쪽 HUD 배지 열과 가로 40px+ · 세로 80px+ 여백(겹침 0) · 꺾임 지시선 + 원형 점.
  · 품질 기준 유지 — 카메라 5샷(`camera_pose`) · PAD=M×SS · `draw_person` · 1440×2560(2K) · CRF 14 · `unsharp=3:3:0.55:3:3:0.0` · `-tune animation` · bt709 · AI 표시 문구 · 0원.

v2.3.70 — 성재님이 v2.3.69 6컷 시트를 보고 **"화면좀줄이자"** → **③ 둘 다 조금씩 줄여서 시원하게 맞추기**를 고르셔서,
카메라 줌을 한 단계씩 넓히고 HUD·자막·타이틀을 슬림하게 다듬은 **시원한 구도 리파인**:
  · **카메라 줌 완화(`camera_pose`)** — ① 15F 미디엄 z 1.05→1.16 · ② 절단 줌인 z≈1.48 · ③ 자유낙하 추적 z≈1.18 ·
    ④ 4F 쐐기 브레이크 z≈1.42 → 반동 후 1.35 · ⑤ 안전 정지 z≈1.45 → 풀백 z≈1.14.
    승강기 카·레일·균형추·층수 눈금이 넓게 보이고 풀블리드 9:16(베이지 여백 0)·월드 클램프·연속성은 그대로.
  · **상단 타이틀·유리 HUD 슬림화** — 타이틀 62→52px · 상단 여백 정리 · 유리 HUD 330×150 → 262×114(폰트 비례 축소).
  · **하단 자막 캡슐 슬림화** — 자막 46→38px · 패딩·캡슐 높이 축소 · `SUB_BOTTOM`(쇼츠 안전 영역 위) 유지 · 좌우 여백 넉넉(글자 잘림 0).
  · **콜아웃 겹침 해소** — `8가닥 와이어` · `쐐기 브레이크 작동` 태그가 HUD 하단에 바짝 붙지 않도록 위치·오프셋 조정(수직 간격 확보).
  · 품질 기준 유지 — `draw_person` 리뉴얼 · 고대비 · 1440×2560(2K) · CRF 14 · `unsharp=3:3:0.55:3:3:0.0` · `-tune animation` · bt709 · AI 표시 문구.

v2.3.69 — 성재님이 v2.3.68 6컷 시트를 보고 **"화면을 가득채울수없나?"** · **"누가찍은걸 다시 재생한느낌"** ·
**"사람이 이상해"** · **"더 분명하게"** 라고 짚으신 것을 반영한 **v2.3.69 풀블리드·추적카메라 업그레이드**:
  · **풀블리드 9:16** — 베이지 여백 0, 어두운 콘크리트·네이비 승강로 단면이 9:16 화면을 꽉 채운다
    (좌우 콘크리트 벽 · 양쪽 가이드 레일 · 층수 눈금 · 균형추 레일 · 기계실 · 피트 · 착륙 도어).
  · **동적 추적 카메라(`camera_pose`)** — 비트 타임라인(`tl`)에 맞춘 부드러운 팬·줌:
      ① 정상 운행 — 15F 카 + 상부 기계실/8가닥 와이어 미디엄 샷
      ② 경고/절단 — 기계실·와이어 절단 부위로 줌인 (스파크 강조)
      ③ 자유낙하 — 카메라가 엘리베이터 카를 실시간 추적 (배경 레일·층수가 위로 흐르며 속도감)
      ④ 비상 제동 — 4F 쐐기 브레이크 레일·불꽃 부위로 강렬한 줌인 + 충격 반동
      ⑤ 안전 정지 — 카 + 초록 안전등 화면 중앙에 꽉 차게 → 안정 풀백
  · **쇼츠 네이티브 오버레이** — 상단 심플·굵은 오버레이 타이틀, 좌/우 상단 반투명 다크네이비 유리 HUD 배지
    (속도 · 층 · 상태), 하단 안전 영역(쇼츠 UI에 안 가리는 높이) 굵고 선명한 반투명 캡슐 자막 · 글자 잘림 0.
  · **자연스러운 사람(`draw_person`)** — 종이인형 실루엣 대신 부드러운 둥근 어깨·자연 비율 머리와
    헤어 윤곽·얇아지는 팔/다리의 미니멀 플랫 일러스트(재킷+바지 2톤 · 피부·머리) — 편안히 서기 →
    양팔 균형(놀람, T-포즈 금지) → 무릎 굽힌 자유낙하 → 깊은 스쿼트 충격 흡수(손잡이·바닥 짚기) → 다시 일어서기.
  · **더 분명하게** — 어두운 승강로 vs 밝은 카 내부·불꽃·초록 안전등·노란 경고의 고대비 ·
    구조물(카·레일·도르래·쐐기·사람·균형추) 굵고 선명한 윤곽/하이라이트 ·
    **CRF 14 · unsharp=3:3:0.55:3:3:0.0 · 1440×2560(2K) · -tune animation · bt709** · 그레인 0.
  · 그림: 순수 Pillow 벡터 드로잉(SS=3 슈퍼샘플 → LANCZOS) · 소리: 0원 합성 SFX(85Hz 4차 하이패스 · DC 0)
    · 성우: 무료 Gemini TTS 풀(`free_only=True` · `Charon`) — Typecast 등 유료 API 호출 0회.
  · 싱크: 성우 음성(비트별) 실제 길이에 맞춰 비트 경계를 늘리고 줄입니다(`Timeline`).
    SFX 는 성우 아래에 조용히 깔립니다(더킹 · 피크 리미트 — 클리핑 0 · DC 0).

장면 등록부(SCENES)
  · `elevator_safety_drop` — 엘리베이터 추락 · 비상브레이크(첫 장면)
      탑승 미세 흔들림 → 장력 경고 + 조속기 붉은 점멸 → 와이어 절단 + 되감김 + 불꽃
      → 자유낙하(실제 물리) + 떠오르는 사람 + 반대로 올라가는 균형추
      → 쐐기 브레이크가 레일을 물고(마찰 불꽃 · 충격 링 2겹 · 반동) → 안전 정지 녹색등
      상단 타이틀 · 유리 HUD(속도/층/상태) · 하단 안전 캡슐 자막 · 진행바.
  · 새 장면은 `register_scene({...})` 로 추가합니다 — `make_bg(scene)`, `frame(bg, t, tl, scene)`,
    `sfx(sr)` 만 구현하면 타임라인·성우 합성·SFX 믹스·렌더·업로드·보고는 그대로 재사용됩니다.

원격 명령 (cmd 브랜치 `remote_cmd.json`)
    {"id": "2026-12-29-cutaway-elevator-shorts-v2370", "kind": "cutaway_shorts", "approved": true,
     "scene": "elevator_safety_drop", "channelId": "algobomyeon",
     "voiceEngine": "gemini", "geminiVoice": "Charon",
     "publishMode": "youtube_unlisted", "upload": true, "minVersion": "2.3.70"}
  → `컷어웨이/<id>/컷어웨이_쇼츠.mp4` (1440×2560 · 30fps · CRF 14 · AAC 192k) + `컷어웨이.json`/`.md` + `콘택트시트.jpg`
  → 유튜브 일부공개 업로드(기존 영상 무접촉 · `upload:true` 안전 가드)
  → `sync/history_previews/<id>_cutaway/` 로 보고서·콘택트시트 배달(0원)
"""
import json
import math
import os
import random
import re
import subprocess
import time
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from . import util
from . import shorts_hook as shorts_hook_mod
from . import shorts_safe as shorts_safe_mod

# ==================================================================== 상수
W, H = 1080, 1920                # 디자인 좌표계(기존 장면·시험 호환) — 최종 출력은 아래 2K
FPS = 30
DEFAULT_SR = 48000
# v2.3.68 — 2K 칼선명 업그레이드: 3배 슈퍼샘플(좌표 1080×1920 × SS=3) → LANCZOS 1440×2560
#   · CRF 21 → 15 · preset slow · tune animation · High@5.1 · bt709 · 약한 unsharp
#   · 유튜브는 1440×2560(2K) 세로 영상에 고선명 VP9 코덱을 할당
SS = 3
M = 120                          # v2.3.69 — 카메라가 화면 밖으로 블리드할 수 있는 월드 여백(논리 px)
PAD = M * SS                     # v2.3.70 — 월드 캔버스 가장자리 여백(px) — 월드 −120..2040 이 캔버스와 정확히 맞도록
CW, CH = W * SS + 2 * PAD, H * SS + 2 * PAD
CUTAWAY_OUT_W, CUTAWAY_OUT_H = 1440, 2560   # v2.3.68 — 최종 출력 2K (9:16)
OUT_W, OUT_H = CUTAWAY_OUT_W, CUTAWAY_OUT_H

CRF = "14"                       # v2.3.69 — 15→14 · 더 분명하게(선·글자에 비트레이트 집중)
PRESET = "slow"
TUNE = "animation"               # v2.3.68 — 애니메이션용 디블로킹·참조 프레임
X264_LEVEL = "5.1"               # 1440×2560@30 High 프로파일
COLOR_TAGS = ("-colorspace", "bt709", "-color_primaries", "bt709",
              "-color_trc", "bt709", "-color_range", "tv")
UNSHARP = "unsharp=3:3:0.55:3:3:0.0"   # v2.3.69 — 더 칼같이 또렷(과도한 링잉 없는 luma 샤프닝)
GRAIN = False                    # v2.3.68 — 필름 그레인 제거(노이즈가 비트레이트를 먹고 뿌옇게 만듦)
AUDIO_BITRATE = "192k"
AI_DISCLOSURE = "※ 본 영상은 자체 제작 2D 단면도 애니메이션과 AI 합성 음성으로 제작되었습니다."

KIND = "cutaway_shorts"
DEFAULT_SCENE = "elevator_safety_drop"
OUT_SUBDIR = "컷어웨이"
GH_PREFIX = "sync/history_previews"
LEDGER_FILE = ".remote_cutaway.json"
REPORT_JSON = "컷어웨이.json"
REPORT_MD = "컷어웨이.md"
MP4_NAME = "컷어웨이_쇼츠.mp4"
WAV_NAME = "컷어웨이_오디오.wav"
SHEET_NAME = "콘택트시트.jpg"
VOICE_SUBDIR = "음성"

# 성우 내레이션 배치(비트 시작 뒤 lead 초에 말이 시작되고, 말이 끝난 뒤 tail 초에 다음 비트)
NARR_LEAD = 0.22
NARR_TAIL = 0.28
NARR_FIRST_LEAD = 0.22
NARR_LAST_TAIL = 0.75
MIN_BEAT = 0.70

# 오디오 믹스 기본값
SFX_HP_HZ = 85.0                 # SFX 하이패스(≥85Hz)
SFX_UNDER_GAIN = 0.55            # 성우 아래에 깔리는 SFX 게인
VOICE_RMS_TARGET = 0.14          # 성우 활성 구간 RMS(≈ -17 dBFS)
VOICE_DUCK = 0.45                # 말하는 동안 SFX 를 최대 45% 더 낮춤
PEAK_TARGET = 0.62               # 최종 피크(≈ -4.1 dBFS · 클리핑 0)

SUB_SIZE = 38                    # v2.3.70 — 46→38 · 슬림한 캡슐 자막(화면 덜 가리게)
SUB_MIN_SIZE = 28
# v2.3.77 — 📱 유튜브 Shorts 하단 UI 안전 구역: 캡슐 아랫선 1528(79.6%) → 1190(62%)
#   성재님 12-30 10:37 폰 캡처에서 자막이 @채널명·제목·AI 배지·관련 동영상 버튼과 완전히 겹쳤다.
#   1920×0.62 = 1190 — 화면 아래 38% 는 비워 둔다(UI 는 위 65% ≈ 1248 에서 시작).
SUB_BOTTOM = float(shorts_safe_mod.safe_bottom(H))
SUB_SAFE_RATIO = 0.62
SUB_MAX_PANEL = 920.0            # 자막 캡슐 최대 폭(우측 쇼츠 버튼 열을 피해 좌우 80 여백)
SUB_PAD_X = 84.0                 # v2.3.70 — 캡슐 좌우 패딩(96→84 · 슬림)
SUB_PAD_Y = 26.0                 # v2.3.70 — 캡슐 위아래 패딩(42→26 · 슬림)
SUB_LINE_H = 1.26                # v2.3.70 — 줄 간격(1.30→1.26)
SUB_RADIUS = 22                  # v2.3.70 — 캡슐 모서리(28→22)
# 상단 타이틀·유리 HUD 크기 (v2.3.70 슬림)
TITLE_PX = 52                    # v2.3.70 — 62→52
OVER_PX = 20                     # v2.3.70 — 24→20 (오버라인)
# 콘택트시트에 뽑을 대표 시각(전체 길이에 대한 비율) — 6컷이 5가지 카메라 샷을 모두 보여 준다
SHEET_FRACTIONS = (0.06, 0.24, 0.40, 0.54, 0.68, 0.88)

# ---------------- palette ----------------
PAPER = (245, 237, 222)
PAPER_WARM = (251, 244, 231)
INK = (25, 37, 58)
INK_SOFT = (52, 68, 92)
STEEL = (70, 88, 112)
STEEL_L = (154, 169, 190)
CREAM = (255, 250, 238)
DEEP = (15, 24, 41)
ORANGE = (231, 108, 38)
AMBER = (243, 170, 62)
RED = (239, 68, 68)             # v2.3.71 — 빨간 경광등 #EF4444
GREEN = (16, 185, 129)          # v2.3.71 — 초록 안전등 #10B981
# v2.3.71 — 밝은 건축·공학 단면도 팔레트 (성재님 "배경을밝게해")
SHAFT_C = (229, 234, 242)       # #E5EAF2 승강로 내부(쿨화이트)
SHAFT_C2 = (213, 221, 233)      # #D5DDE9 승강로 아래쪽
WALL_C = (188, 198, 214)        # #BCC6D6 콘크리트 벽
WALL_HI = (201, 210, 223)       # #C9D2DF 슬래브 띠
WALL_DK = (163, 174, 192)       # 내벽 그늘
LINE_NAVY = (36, 50, 74)        # #24324A 건축선·볼트·층수 눈금
LINE_SOFT = (74, 90, 115)       # #4A5A73 보조선
RAIL_C = (122, 137, 158)        # #7A899E 가이드 레일
RAIL_MID = (160, 174, 192)      # #A0AEC0 레일 밝은 면
RAIL_HI = (248, 251, 255)
EDGE_DARK = LINE_NAVY           # 굵은 외곽선 — 밝은 배경 위 다크네이비
GLASS = (9, 17, 33)             # 유리 HUD(다크 네이비) 유지
CAB_IN = (255, 249, 236)        # #FFF9EC 카 내부 크림 화이트
CAB_HI = (255, 253, 244)
CAB_FRAME = (43, 59, 85)        # #2B3B55 짙은 네이비/스틸 프레임
CAB_OUT = (16, 25, 40)
HOT = (255, 150, 40)            # 불꽃
YELLOW = (250, 204, 64)
NIGHT = SHAFT_C                 # (호환 이름) 예전 승강로 색 → 밝은 쿨화이트
NIGHT_2 = SHAFT_C2

# ---------------- geometry (elevator_safety_drop · v2.3.69 풀블리드 1080×1920) ----------------
WORLD_Y0, WORLD_Y1 = -float(M), float(H + M)      # 카메라가 볼 수 있는 월드 세로 범위(-120 ~ 2040)
MRY1 = 340.0                   # 기계실 바닥 빔 아래끝
BEAM_Y0, BEAM_Y1 = 322.0, 356.0
SX0, SX1 = 0.0, 1080.0         # 건물 단면(화면 폭 전체)
IX0, IX1 = 72.0, 1008.0        # 승강로 안쪽(좌우 콘크리트 벽 두께 72)
SY0, SY1 = 356.0, 2040.0       # 승강로 위/아래(아래는 블리드)
CAB_X0, CAB_X1 = 297.0, 783.0
CAB_CX = (CAB_X0 + CAB_X1) / 2.0
CAB_W = CAB_X1 - CAB_X0
CAB_H = 280.0
Y15 = 700.0
FH = 76.0
RAIL_L = (229.0, 255.0)
RAIL_R = (825.0, 851.0)
CW_X0, CW_X1 = 905.0, 997.0
CW_H = 232.0
CW_TOP15 = 1330.0              # f=15 일 때 균형추 위끝 — 카가 내려가면 반대로 올라간다
FLOOR1 = Y15 + 14.0 * FH       # 1764
PIT_Y = 1908.0                 # 피트 바닥
SHEAVE_C = (540.0, 208.0, 86.0)     # 주 도르래 (cx, cy, r)
DEFL_C = (951.0, 168.0, 46.0)       # 균형추 쪽 디플렉터 도르래
GOV_C = (786.0, 250.0, 36.0)        # 조속기

# ---------------- timing / physics (nominal 12s timeline) ----------------
T_SNAP = 3.50
A_FALL = 2.70
T_FALL = 2.731
V_CLAMP = A_FALL * T_FALL
F_CLAMP = 15.0 - 0.03 - 0.5 * A_FALL * T_FALL ** 2
A_BRAKE = 30.0
T_CLAMP = T_SNAP + T_FALL
T_STOP = T_CLAMP + V_CLAMP / A_BRAKE
F_FLOOR = 3.3


def yfloor(f):
    return Y15 + (15.0 - f) * FH


# ==================================================================== 수학
def clamp(x, a=0.0, b=1.0):
    return a if x < a else (b if x > b else x)


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 0.0 if x < e0 else 1.0
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def ease_out(x, p=2.0):
    return 1 - (1 - clamp(x)) ** p


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t, a1=255, a2=255):
    t = clamp(t)
    return (int(lerp(c1[0], c2[0], t)), int(lerp(c1[1], c2[1], t)),
            int(lerp(c1[2], c2[2], t)), int(lerp(a1, a2, t)))


def with_alpha(c, a):
    return (c[0], c[1], c[2], int(max(0, min(255, a))))


# ==================================================================== 타임라인
class Timeline:
    """장면 기준(nominal) 시각 ↔ 실제 오디오 길이(actual) 시각을 잇는 구간별 선형 시간축.

    비트 경계(i번째 비트 시작/끝)는 actual 과 nominal 에서 1:1 로 맞물립니다.
    그 안쪽의 시각은 비율에 따라 늘거나 줄어듭니다 — 비트 안의 동작(절단·추락·제동·안정)이
    내레이션 길이와 상관없이 그 비트 안에서 정확히 끝납니다.
    """

    def __init__(self, nominal_edges, actual_edges):
        nom = [float(x) for x in nominal_edges]
        act = [float(x) for x in actual_edges]
        if len(nom) < 2 or len(nom) != len(act):
            raise ValueError("timeline edges must have the same length >= 2 (%d vs %d)"
                             % (len(nom), len(act)))
        for i in range(1, len(nom)):
            if nom[i] <= nom[i - 1]:
                raise ValueError("nominal edges must be increasing")
            if act[i] <= act[i - 1]:
                raise ValueError("actual edges must be increasing")
        if abs(nom[0]) > 1e-6 or abs(act[0]) > 1e-6:
            raise ValueError("timeline edges must start at 0")
        self.nominal_edges = nom
        self.actual_edges = act

    @property
    def beats(self):
        return len(self.nominal_edges) - 1

    @property
    def nominal_total(self):
        return self.nominal_edges[-1]

    @property
    def total(self):
        return self.actual_edges[-1]

    def beat_at(self, t):
        """actual t 가 속한 비트 번호(없으면 -1)."""
        t = float(t)
        if t < 0 or t > self.total:
            return -1
        for i in range(self.beats):
            if t < self.actual_edges[i + 1] or i == self.beats - 1:
                return i
        return -1

    def warp(self, t):
        """actual t → nominal t (비트 경계는 그대로 맞춘다)."""
        t = float(t)
        if t <= 0:
            return 0.0
        if t >= self.total:
            return self.nominal_total
        for i in range(self.beats):
            a0, a1 = self.actual_edges[i], self.actual_edges[i + 1]
            if t <= a1:
                k = (t - a0) / (a1 - a0) if a1 > a0 else 0.0
                return self.nominal_edges[i] + k * (self.nominal_edges[i + 1] - self.nominal_edges[i])
        return self.nominal_total

    def unwarp(self, tn):
        """nominal t → actual t (SFX·자막 시각을 실제 타임라인에 놓을 때)."""
        tn = float(tn)
        if tn <= 0:
            return 0.0
        if tn >= self.nominal_total:
            return self.total
        for i in range(self.beats):
            n0, n1 = self.nominal_edges[i], self.nominal_edges[i + 1]
            if tn <= n1:
                k = (tn - n0) / (n1 - n0) if n1 > n0 else 0.0
                return self.actual_edges[i] + k * (self.actual_edges[i + 1] - self.actual_edges[i])
        return self.total

    def scaled(self, k):
        """전체 길이만 k 배로 줄인 타임라인(미리보기 · 시험용)."""
        k = float(k)
        return Timeline(self.nominal_edges, [e * k for e in self.actual_edges])

    def span(self, i):
        return self.actual_edges[i], self.actual_edges[i + 1]


def nominal_edges(scene):
    beats = (scene or {}).get("beats") or []
    if not beats:
        return [0.0, float((scene or {}).get("nominal") or 12.0)]
    return [float(beats[0]["start"])] + [float(b["end"]) for b in beats]


def build_timeline(scene, voice_durs=None, lead=NARR_LEAD, tail=NARR_TAIL,
                   first_lead=NARR_FIRST_LEAD, last_tail=NARR_LAST_TAIL, min_beat=MIN_BEAT):
    """비트별 성우 음성 길이(초) → Timeline. 음성이 없으면 기준 타임라인 그대로."""
    edges_n = nominal_edges(scene)
    nb = len(edges_n) - 1
    if not voice_durs or len(voice_durs) != nb:
        return Timeline(edges_n, edges_n)
    try:
        durs = [max(0.0, float(d or 0.0)) for d in voice_durs]
    except Exception:
        return Timeline(edges_n, edges_n)
    if sum(durs) <= 0:
        return Timeline(edges_n, edges_n)
    act = [0.0]
    for i in range(nb):
        li = first_lead if i == 0 else lead
        ti = last_tail if i == nb - 1 else tail
        span = max(float(min_beat), li + durs[i] + ti)
        act.append(round(act[-1] + span, 4))
    return Timeline(edges_n, act)


def voice_offsets(tl, lead=NARR_LEAD, first_lead=NARR_FIRST_LEAD):
    """각 비트 성우 음성이 시작하는 actual 시각."""
    return [tl.actual_edges[i] + (first_lead if i == 0 else lead) for i in range(tl.beats)]


# ==================================================================== 글꼴
_FONT_PATHS = None
_FONT_BUNDLE = None


def _bundle_font(name):
    """v2.3.71 — 번들 Pretendard(OFL 1.1) 경로. assets/fonts/ 아래 실제 굵은 웨이트(Bold · ExtraBold)."""
    global _FONT_BUNDLE
    if _FONT_BUNDLE is None:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "assets", "fonts")
        _FONT_BUNDLE = {
            "regular": os.path.join(base, "Pretendard-Bold.otf"),
            "bold": os.path.join(base, "Pretendard-Bold.otf"),
            "extrabold": os.path.join(base, "Pretendard-ExtraBold.otf"),
            "black": os.path.join(base, "Pretendard-ExtraBold.otf"),
        }
    p = _FONT_BUNDLE.get(str(name or "").lower())
    return p if (p and os.path.isfile(p)) else ""


def font_display():
    """v2.3.71 — 제목·값 글씨: 번들 Pretendard ExtraBold(실제 굵은 웨이트) → 없으면 시스템 고딕."""
    return _bundle_font("extrabold") or font_regular()


def font_paths():
    """(한글 고딕, 숫자·영문 모노) — v2.3.71 번들 Pretendard 우선 · Windows/Linux/macOS 공용."""
    global _FONT_PATHS
    if _FONT_PATHS is None:
        reg = _bundle_font("bold")
        if not reg:
            try:
                from . import thumbnail as thumb_mod
                reg = thumb_mod.find_font(False) or thumb_mod.find_font(True) or ""
            except Exception:
                reg = ""
        mono = ""
        for p in (r"C:\Windows\Fonts\consola.ttf", r"C:\Windows\Fonts\consolab.ttf",
                  "/usr/share/fonts/pickle-hwp/NotoSansMonoCJKkr-Regular.ttf",
                  "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
                  "/System/Library/Fonts/Menlo.ttc"):
            if os.path.isfile(p):
                mono = p
                break
        if not mono:
            mono = reg
        _FONT_PATHS = (reg or mono, mono or reg)
    return _FONT_PATHS


def font_regular():
    return font_paths()[0]


def font_mono():
    return font_paths()[1]


# ==================================================================== 드로잉 래퍼
_tile_cache = {}


def reset_caches():
    _tile_cache.clear()


class Dr:
    """Pillow ImageDraw 래퍼 — scale·origin 좌표 변환(기본 SS·M) · 반투명 글자 캐시.

    v2.3.69 — scale/origin 을 받을 수 있게 일반화했다: 월드 캔버스는 기본값(SS=3, M=120),
    화면 오버레이(타이틀·유리 HUD·캡슐 자막)는 출력 해상도(1440×2560 → scale=OUT_W/W)로 직접 그린다.
    """

    def __init__(self, im, scale=None, ox=None, oy=None):
        self.im = im
        self.scale = float(SS if scale is None else scale)
        self.ox = float(PAD if ox is None else ox)
        self.oy = float(PAD if oy is None else oy)
        self.d = ImageDraw.Draw(im, "RGBA")
        self.fonts = {}

    def P(self, x, y):
        return (x * self.scale + self.ox, y * self.scale + self.oy)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1, r=0):
        a = self.P(min(x0, x1), min(y0, y1))
        b = self.P(max(x0, x1), max(y0, y1))
        box = [a[0], a[1], b[0], b[1]]
        w = max(1, int(round(width * self.scale)))
        if r > 0:
            self.d.rounded_rectangle(box, radius=r * self.scale, fill=fill, outline=outline, width=w)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=w)

    def line(self, pts, fill, width=1.0, cap=False):
        p = [self.P(x, y) for (x, y) in pts]
        w = max(1, int(round(width * self.scale)))
        self.d.line(p, fill=fill, width=w, joint="curve")
        if cap:
            rr = width * self.scale / 2.0
            for q in (p[0], p[-1]):
                self.d.ellipse([q[0] - rr, q[1] - rr, q[0] + rr, q[1] + rr], fill=fill)

    def poly(self, pts, fill=None, outline=None, width=1.0):
        p = [self.P(x, y) for (x, y) in pts]
        self.d.polygon(p, fill=fill)
        if outline:
            self.d.line(p + [p[0]], fill=outline,
                        width=max(1, int(round(width * self.scale))), joint="curve")

    def ell(self, cx, cy, rx, ry, fill=None, outline=None, width=1.0):
        a = self.P(cx - rx, cy - ry)
        b = self.P(cx + rx, cy + ry)
        self.d.ellipse([a[0], a[1], b[0], b[1]], fill=fill, outline=outline,
                       width=max(1, int(round(width * self.scale))))

    def arc(self, cx, cy, rx, ry, a0, a1, fill, width=1.0):
        a = self.P(cx - rx, cy - ry)
        b = self.P(cx + rx, cy + ry)
        self.d.arc([a[0], a[1], b[0], b[1]], a0, a1, fill=fill,
                   width=max(1, int(round(width * self.scale))))

    def font(self, path, size):
        key = (path, round(size, 1), self.scale)
        if key not in self.fonts:
            fp = path or font_regular()
            try:
                if not fp:
                    raise OSError("no font")
                self.fonts[key] = ImageFont.truetype(fp, max(1, int(round(size * self.scale))))
            except Exception:
                self.fonts[key] = ImageFont.load_default()
        return self.fonts[key]

    def text(self, x, y, s, size, fill, anchor="la", bold=0.0, font=None, track=0.0):
        path = font or font_regular()
        if track and s:
            # v2.3.71 — 자간(track, px) 적용: 글자별로 그려 전체 폭을 맞춘다(앵커 유지 · 타이트 트래킹)
            ax = anchor[0]
            ay = anchor[1] if len(anchor) > 1 else "a"
            widths = [self.tlen(ch, size, font=path) for ch in s]
            total = sum(widths) + track * (len(s) - 1)
            cx = x
            if ax == "m":
                cx = x - total / 2.0
            elif ax == "r":
                cx = x - total
            for ch, w in zip(s, widths):
                self.text(cx, y, ch, size, fill, anchor="l" + ay, bold=bold, font=path)
                cx += w + track
            return
        a = fill[3] if len(fill) == 4 else 255
        f = self.font(path, size)
        sw = int(round(bold * self.scale))
        if a >= 248:
            self.d.text(self.P(x, y), s, font=f, fill=fill[:3] + (255,), anchor=anchor,
                        stroke_width=sw, stroke_fill=fill[:3] + (255,))
            return
        key = (s, size, fill[:3], bold, path, anchor, sw, self.scale)
        t = _tile_cache.get(key)
        if t is None:
            bbox = self.d.textbbox((0, 0), s, font=f, anchor=anchor, stroke_width=sw)
            pad = 2
            w = max(1, bbox[2] - bbox[0] + pad * 2)
            h = max(1, bbox[3] - bbox[1] + pad * 2)
            tile = Image.new("RGBA", (int(w), int(h)), (0, 0, 0, 0))
            td = ImageDraw.Draw(tile)
            td.text((pad - bbox[0], pad - bbox[1]), s, font=f, fill=fill[:3] + (255,),
                    anchor=anchor, stroke_width=sw, stroke_fill=fill[:3] + (255,))
            t = (tile, bbox[0] - pad, bbox[1] - pad)
            if len(_tile_cache) < 1400:
                _tile_cache[key] = t
        tile, ox, oy = t
        px = int(round(x * self.scale + self.ox + ox))
        py = int(round(y * self.scale + self.oy + oy))
        if a >= 250:
            mask = tile.getchannel("A")
        else:
            mask = tile.getchannel("A").point(lambda v: (v * a) // 255)
        self.im.paste(tile.convert("RGB"), (px, py), mask)

    def tlen(self, s, size, font=None, bold=0.0):
        f = self.font(font or font_regular(), size)
        return f.getlength(s) / self.scale

    def tlen_tracked(self, s, size, font=None, track=0.0):
        """v2.3.71 — 자간(track) 포함 글자 폭(px, 1080 기준) — Dr.text(track=…) 와 같은 계산."""
        f = font or font_regular()
        if not track:
            return self.tlen(s, size, font=f)
        return sum(self.tlen(ch, size, font=f) for ch in s) + track * max(0, len(s) - 1)

    def glow(self, cx, cy, r, color, alpha=120, steps=8):
        for i in range(steps, 0, -1):
            rr = r * i / steps
            a = alpha * (1 - i / (steps + 1.0)) ** 1.6
            self.ell(cx, cy, rr, rr, fill=with_alpha(color, a))


# ==================================================================== 엘리베이터 동작(기준 시각)
def tremor(t):
    ramp = smoothstep(2.2, 3.30, t)
    amp = 0.017 + 0.013 * ramp
    osc = (math.sin(2 * math.pi * 0.55 * t) * 0.55
           + math.sin(2 * math.pi * 2.3 * t + 0.9) * 0.25
           + math.sin(2 * math.pi * 9.0 * t) * 0.14
           + math.sin(2 * math.pi * 23.0 * t + 1.1) * 0.06)
    jit = 0.0
    if 3.26 <= t < 3.50:      # 스냅 직전 미세한 당김과 멈춤
        u = (t - 3.26) / 0.24
        jit = -0.010 * math.sin(math.pi * u) * (1 - 0.35 * u)
    return amp * osc * (0.34 + 0.66 * ramp) + jit


def cab_floor(t):
    if t <= T_SNAP:
        return 15.0 + tremor(t)
    tau = t - T_SNAP
    f = 15.0 - 0.03 * smoothstep(0.0, 0.08, tau) - 0.5 * A_FALL * tau * tau
    if f < F_CLAMP:
        f = F_CLAMP
    if t >= T_CLAMP:
        u = t - T_CLAMP
        if u < V_CLAMP / A_BRAKE:
            v = V_CLAMP - A_BRAKE * u
            f = F_CLAMP - (V_CLAMP ** 2 - v * v) / (2 * A_BRAKE)
        else:
            uu = u - V_CLAMP / A_BRAKE
            f = 4.0 + 0.055 * math.exp(-4.2 * uu) * math.sin(2 * math.pi * 1.9 * uu)
    return f


def cab_speed(t):
    if t <= T_SNAP:
        return 0.0
    if t < T_CLAMP:
        return A_FALL * (t - T_SNAP)
    u = t - T_CLAMP
    tt = V_CLAMP / A_BRAKE
    if u < tt:
        return V_CLAMP - A_BRAKE * u
    return 0.0


def cab_speed_ms(t):
    return cab_speed(t) * F_FLOOR


# ==================================================================== 추적 카메라 (v2.3.69)
CAM_SAFE_SY = 880.0   # 피사체를 놓는 화면 세로 위치 — 상단 HUD(≈446)와 하단 자막(≈1364) 사이 중앙


def _cam_clamp(cx, cy, z):
    """카메라 창이 월드(콘텐츠가 그려진 전체 캔버스) 안에 머물도록 범위 제한."""
    vw, vh = W / z, H / z
    cx = clamp(cx, vw / 2.0, W - vw / 2.0)
    cy = clamp(cy, WORLD_Y0 + vh / 2.0, WORLD_Y1 - vh / 2.0)
    return cx, cy, z


def _cam_frame(wy, z, sy=CAM_SAFE_SY, wx=540.0, sx=540.0):
    """월드 점 (wx, wy) 를 화면 (sx, sy) 에 놓이는 카메라 중심을 계산(범위 제한 포함)."""
    cx = wx - (sx - W / 2.0) / z
    cy = wy - (sy - H / 2.0) / z
    return _cam_clamp(cx, cy, z)


def camera_pose(tn):
    """기준(nominal) 시각 tn → (cx, cy, zoom) — 비트 타임라인을 따라 움직이는 9:16 풀블리드 추적 카메라.

    v2.3.70 — 성재님 "화면좀줄이자" → 줌을 한 단계씩 완화(승강기 카·레일·균형추·층수 눈금이 넓게 보임):
    ① 정상 운행(0~2.2)    15F 카 + 상부 기계실/8가닥 와이어 미디엄 샷 (z 1.05→1.16)
    ② 경고/절단(2.2~3.5)  기계실·와이어 절단 부위로 줌인 (z≈1.48)
    ③ 자유낙하(3.5~6.23)  절단 클로즈업 유지 → 빠른 줌아웃 → 카를 실시간 추적 (z≈1.18 — 층수·레일이 위로 흐름)
    ④ 비상 제동(6.23~8.2) 4F 쐐기 브레이크·불꽃으로 줌인(z≈1.42) + 충격 반동 → 반동 후 z≈1.35
    ⑤ 안전 정지(8.2~12)   카 + 초록 안전등 클로즈업(z≈1.45) → 안정 풀백(z≈1.14)
    """
    tn = float(tn)
    cab_y = yfloor(cab_floor(tn)) - CAB_H * 0.5
    if tn < 2.2:                                      # ① 정상 운행 — 미디엄 샷
        k = smoothstep(0.15, 2.05, tn)
        z = lerp(1.05, 1.16, k)
        ly = lerp(640.0, 600.0, k)
        sy = lerp(905.0, 880.0, k)
        return _cam_frame(ly, z, sy=sy)
    if tn < T_SNAP:                                   # ② 경고 → 절단 부위로 줌인
        k = smoothstep(2.2, 3.30, tn)
        z = lerp(1.16, 1.48, k)
        ly = lerp(600.0, 330.0, k)
        sy = lerp(880.0, 820.0, k)
        return _cam_frame(ly, z, sy=sy)
    if tn < T_CLAMP:                                  # ③ 자유낙하 — 카 실시간 추적
        k = smoothstep(T_SNAP + 0.16, T_SNAP + 0.62, tn)
        hold = 1.0 - k
        z = lerp(1.48, 1.18, k)
        cam_snap = _cam_frame(330.0, z, sy=820.0)     # 절단 부위 클로즈업
        cam_fall = _cam_frame(cab_y, z, sy=835.0)     # 카 중심 → 화면 835(자막 위)
        return _cam_clamp(540.0, lerp(cam_fall[1], cam_snap[1], hold), z)
    if tn < 8.2:                                      # ④ 비상 제동 — 쐐기 브레이크 줌인
        u = tn - T_CLAMP
        punch = smoothstep(0.0, 0.22, u)
        recoil = 0.045 * math.exp(-8.0 * u) * math.sin(2 * math.pi * 3.4 * u)
        z = 1.18 + 0.24 * punch - 0.07 * smoothstep(0.55, 1.90, u) + recoil
        ty = cab_y + 22.0 * punch
        sy = lerp(835.0, 880.0, punch)
        return _cam_frame(ty, z, sy=sy)
    # ⑤ 안전 정지 — 초록 안전등 클로즈업 → 안정 풀백
    k1 = smoothstep(8.2, 8.78, tn)
    k2 = smoothstep(8.78, 10.65, tn)
    z = lerp(1.35, 1.45, k1)
    z = lerp(z, 1.16, k2)
    z = lerp(z, 1.14, smoothstep(10.8, 11.9, tn))
    ty = cab_y + 22.0 * (1.0 - k1)
    sy = lerp(880.0, 862.0, k2)
    return _cam_frame(ty, z, sy=sy)


def camera_shake(tn):
    """카메라 손떨림·충격 반동(월드 px) — 비트 타임라인 기준 시각 tn."""
    tn = float(tn)
    dx = 1.25 * math.sin(2 * math.pi * 0.13 * tn)
    dy = 1.00 * math.sin(2 * math.pi * 0.17 * tn + 1.4)
    if tn > 2.2:                                      # 경고 텐션 미세 진동
        k = smoothstep(2.2, 3.42, tn) * (1.0 - smoothstep(3.50, 3.56, tn))
        dx += 1.8 * k * math.sin(2 * math.pi * 7.3 * tn)
        dy += 1.8 * k * math.sin(2 * math.pi * 9.1 * tn + 0.7)
    if tn >= T_SNAP:                                  # 와이어 절단 충격
        u = tn - T_SNAP
        jolt = 4.6 * math.exp(-9.0 * u)
        dx += jolt * math.sin(2 * math.pi * 16.0 * u)
        dy += jolt * math.cos(2 * math.pi * 13.0 * u)
    if T_SNAP < tn < T_CLAMP:                         # 자유낙하 럼블
        rum = 1.1 + 1.5 * smoothstep(T_SNAP, T_CLAMP, tn)
        dx += rum * math.sin(2 * math.pi * 17.0 * tn)
        dy += rum * math.sin(2 * math.pi * 21.0 * tn + 2.0)
    if tn >= T_CLAMP:                                 # 쐐기 브레이크 충격 반동
        u = tn - T_CLAMP
        hit = 9.5 * math.exp(-7.2 * u)
        dx += hit * math.sin(2 * math.pi * 11.0 * u + 0.3)
        dy += hit * math.cos(2 * math.pi * 8.5 * u)
        tail = 2.2 * math.exp(-2.6 * u)
        dx += tail * math.sin(2 * math.pi * 5.2 * u)
        dy += tail * math.sin(2 * math.pi * 4.1 * u + 1.2)
    return dx, dy


# ==================================================================== 배경
def make_grain():
    """v2.3.68 — 그레인 0(제거). 호환을 위해 함수는 남기지만 노이즈를 만들지 않는다."""
    if not GRAIN:
        return np.zeros((CH, CW), dtype=np.int16)
    rng = np.random.default_rng(7)
    g = rng.normal(0, 6.5, (CH, CW))
    return np.clip(g, -20, 20).astype(np.int16)


def _hazard_strip(img, x0, y0, x1, y1, step=56.0, slant=30.0, ca=YELLOW, cb=(14, 20, 34)):
    """노란/검정 대각선 경고 줄무늬 — 고대비 포인트(기계실 빔 · 피트)."""
    w = max(2, int(round((x1 - x0) * SS)))
    h = max(2, int(round((y1 - y0) * SS)))
    strip = Image.new("RGB", (w, h), cb)
    sd = ImageDraw.Draw(strip)
    sstep = max(4, int(round(step * SS)))
    sslant = max(2, int(round(slant * SS)))
    bw = max(2, int(round(step * 0.54 * SS)))
    for x in range(-h - sstep, w + h + sstep, sstep):
        sd.polygon([(x, h), (x + sslant, 0), (x + sslant + bw, 0), (x + bw, h)], fill=ca)
    img.paste(strip, (int(round(x0 * SS + PAD)), int(round(y0 * SS + PAD))))


def _elev_bg(scene=None):
    """v2.3.71 — 밝은 건축·공학 단면도 승강로 배경(한 번 만들어 모든 프레임에서 복사).

    성재님 "배경을밝게해" — 어두운 밤/네이비 승강로를 밝은 라이트 콘크리트·블루그레이 단면도 톤으로 교체:
    승강로 내부 쿨화이트(#E5EAF2~#D5DDE9) · 콘크리트 벽·슬래브(#BCC6D6~#C9D2DF) · 다크네이비 건축선(#24324A)
    · 메탈릭 스틸 가이드 레일(#7A899E~#A0AEC0) · 노랑/차콜 경고 줄무늬(기계실·피트) · 착륙 도어 · 층수 눈금
    · 치수 눈금(dimension ticks) · 벽면 그라데이션 셰이딩 · 부드러운 조명. 카메라가 움직여도 빈 곳이 없다.
    """
    scene = scene or {}
    # ---------- 0) 풀블리드 배경 그라데이션 (전체 캔버스) — 밝은 슬레이트/쿨화이트
    yv = (np.arange(CH, dtype=np.float32) / max(1, CH - 1))[:, None]
    c_top = np.array(SHAFT_C, np.float32)      # #E5EAF2
    c_mid = np.array((221, 228, 239), np.float32)
    c_bot = np.array(SHAFT_C2, np.float32)     # #D5DDE9
    g = np.empty((CH, CW, 3), dtype=np.uint8)
    for i in range(3):
        col = np.where(yv < 0.5, c_top[i] + (c_mid[i] - c_top[i]) * (yv / 0.5),
                       c_mid[i] + (c_bot[i] - c_mid[i]) * ((yv - 0.5) / 0.5))
        g[:, :, i] = np.broadcast_to(col.astype(np.uint8), (CH, CW))
    img = Image.fromarray(g, "RGB")
    d = Dr(img)

    # ---------- 1) 승강로 먼쪽 벽 — 패널 이음 · 착륙 도어 · 바닥 긋기 · 큰 배경 층수
    for i in range(1, 9):
        x = IX0 + i * (IX1 - IX0) / 9.0
        d.line([(x, BEAM_Y1), (x, SY1)], with_alpha(LINE_SOFT, 34), 1.8)
    for f in range(1, 16):
        y = yfloor(f)
        d.text(540, y - 46, "%dF" % f, 108, with_alpha(LINE_NAVY, 26), anchor="mm",
               font=font_display())
        x0d, x1d = 286.0, 794.0
        # 착륙 도어 (밝은 패널 + 네이비 외곽)
        d.rect(x0d, y - 64, x1d, y - 4, fill=(247, 250, 254, 205), r=3)
        d.rect(x0d, y - 64, x1d, y - 4, outline=with_alpha(LINE_SOFT, 125), width=1.8, r=3)
        d.line([(540, y - 62), (540, y - 6)], with_alpha(LINE_SOFT, 90), 1.5)
        d.rect(x0d + 8, y - 56, x0d + 12, y - 12, fill=with_alpha(LINE_SOFT, 55))
        d.rect(x1d - 12, y - 56, x1d - 8, y - 12, fill=with_alpha(LINE_SOFT, 55))
        # 미세 치수 눈금 (dimension ticks) — 도어 폭 · 층고 라인
        d.line([(x0d, y - 68), (x1d, y - 68)], with_alpha(LINE_SOFT, 70), 1.2)
        for xt in (x0d, 540.0, x1d):
            d.line([(xt, y - 74), (xt, y - 62)], with_alpha(LINE_SOFT, 105), 1.4)
        key = f in (1, 4, 5, 10, 15)
        d.line([(IX0, y), (IX1, y)], with_alpha(LINE_NAVY, 165 if key else 64), 2.6 if key else 1.6)

    # ---------- 2) 층수 눈금 (왼쪽 벽 안쪽 띠) — 키 층은 크고 굵게
    d.line([(214, yfloor(15) - 16), (214, yfloor(1) + 16)], with_alpha(LINE_NAVY, 150), 2.8)
    for f in range(1, 16):
        y = yfloor(f)
        key = f in (1, 4, 5, 10, 15)
        d.line([(198, y), (214, y)], with_alpha(LINE_NAVY, 235 if key else 135), 3.4 if key else 1.8)
        if key:
            d.text(198, y - 1, "%d" % f, 44, (252, 253, 255, 240), anchor="rs",
                   font=font_display())
            d.text(196, y - 2, "%d" % f, 44, with_alpha(LINE_NAVY, 255), anchor="rs",
                   font=font_display())
        else:
            d.text(196, y - 1, "%d" % f, 23, with_alpha(LINE_SOFT, 215), anchor="rs",
                   font=font_regular())

    # ---------- 3) 좌우 콘크리트 벽 (화면 밖으로 블리드 · 그라데이션 셰이딩 + 층별 슬래브 띠 + 볼트)
    for side in (-1, 1):
        wx0, wx1 = (-float(M), IX0) if side < 0 else (IX1, W + float(M))
        # 벽면 그라데이션 — 승강로 쪽은 밝게, 바깥은 살짝 어둡게 (부드러운 조명)
        for k in range(10):
            t0, t1 = k / 10.0, (k + 1) / 10.0
            col = mix((168, 180, 199), (201, 211, 226), t0)
            if side < 0:
                xa, xb = wx0 + (wx1 - wx0) * t0, wx0 + (wx1 - wx0) * t1
            else:
                xa, xb = wx1 - (wx1 - wx0) * t1, wx1 - (wx1 - wx0) * t0
            d.rect(xa, -M, xb, H + M, fill=col)
        if side < 0:
            d.rect(IX0 - 14, -M, IX0, H + M, fill=WALL_DK)
            xs = wx0 + 34
            edges = (wx0 + 20, wx0 + 54)
        else:
            d.rect(IX1, -M, IX1 + 14, H + M, fill=WALL_DK)
            xs = wx1 - 34
            edges = (wx1 - 20, wx1 - 54)
        d.line([(xs, -M), (xs, H + M)], with_alpha(LINE_SOFT, 110), 2.2)
        for f in range(1, 16):
            y = yfloor(f)
            d.rect(wx0, y - 14, wx1, y + 14, fill=WALL_HI)
            d.rect(wx0, y - 14, wx1, y - 9, fill=(232, 238, 247, 235))
            d.rect(wx0, y + 9, wx1, y + 14, fill=(146, 159, 180, 215))
            d.line([(wx0, y - 14), (wx1, y - 14)], with_alpha(LINE_NAVY, 95), 1.4)
            d.line([(wx0, y + 14), (wx1, y + 14)], with_alpha(LINE_NAVY, 115), 1.4)
            for bx in edges:
                d.ell(bx, y, 4.8, 4.8, fill=LINE_NAVY)
                d.ell(bx - 1.3, y - 1.3, 1.7, 1.7, fill=(236, 242, 250, 235))
        ex = IX0 if side < 0 else IX1
        d.line([(ex, -M), (ex, H + M)], with_alpha(LINE_NAVY, 235), 3.6)
        d.line([(ex + (-5 if side < 0 else 5), -M), (ex + (-5 if side < 0 else 5), H + M)],
               (245, 249, 255, 205), 2.0)

    # ---------- 4) 가이드 레일 (양쪽 · 메탈릭 스틸 + 밝은 엣지 하이라이트 + 층별 브래킷)
    for (rx0, rx1), bside in ((RAIL_L, -1), (RAIL_R, 1)):
        d.rect(rx0, BEAM_Y1, rx1, SY1 - 10, fill=RAIL_C, outline=EDGE_DARK, width=3.2)
        midx = (rx0 + rx1) / 2.0
        d.line([(rx0 + 5.0, BEAM_Y1 + 8), (rx0 + 5.0, SY1 - 16)], with_alpha(RAIL_MID, 235), 6.0)
        d.line([(midx, BEAM_Y1 + 8), (midx, SY1 - 16)], with_alpha(RAIL_HI, 240), 3.4)
        d.line([(rx0 + 1.5, BEAM_Y1 + 8), (rx0 + 1.5, SY1 - 16)], with_alpha(RAIL_HI, 190), 1.6)
        d.line([(rx1 - 2.5, BEAM_Y1 + 8), (rx1 - 2.5, SY1 - 16)], with_alpha(LINE_NAVY, 150), 1.8)
        for f in range(1, 16):
            y = yfloor(f) - 10
            if bside < 0:
                d.rect(rx0 - 14, y - 16, rx0, y + 16, fill=(84, 100, 124), outline=EDGE_DARK,
                       width=2.0, r=2)
                for bx in (rx0 - 9, rx0 - 4):
                    d.ell(bx, y, 2.6, 2.6, fill=(240, 246, 253))
            else:
                d.rect(rx1, y - 16, rx1 + 14, y + 16, fill=(84, 100, 124), outline=EDGE_DARK,
                       width=2.0, r=2)
                for bx in (rx1 + 4, rx1 + 9):
                    d.ell(bx, y, 2.6, 2.6, fill=(240, 246, 253))
            d.line([(rx0, y + 40), (rx1, y + 40)], with_alpha(LINE_NAVY, 120), 2.2)

    # ---------- 4b) 세로 치수선 (오른쪽 레일–균형추 사이) — 건축 단면도 느낌의 미세 눈금 · 화살표
    dimx = 876.0
    d.line([(dimx, yfloor(15)), (dimx, yfloor(1))], with_alpha(LINE_NAVY, 120), 1.6)
    for f in range(1, 16):
        y = yfloor(f)
        d.line([(dimx - 7, y), (dimx + 7, y)], with_alpha(LINE_NAVY, 150), 1.8)
    for yy, sgn in ((yfloor(15), 1), (yfloor(1), -1)):      # 양끝 화살표
        d.line([(dimx - 5, yy + sgn * 12), (dimx, yy), (dimx + 5, yy + sgn * 12)],
               with_alpha(LINE_NAVY, 170), 1.8)

    # ---------- 5) 균형추 채널 (오른쪽 안쪽) — 밝은 슬레이트 패널
    d.rect(CW_X0 - 18, BEAM_Y1, IX1, SY1 - 10, fill=(201, 211, 226, 235))
    d.line([(CW_X0 - 18, BEAM_Y1), (CW_X0 - 18, SY1 - 10)], with_alpha(LINE_NAVY, 115), 2.0)
    for rx in (CW_X0 - 16, CW_X1 + 2):
        d.rect(rx, BEAM_Y1 + 8, rx + 10, SY1 - 24, fill=RAIL_C, outline=EDGE_DARK, width=1.8)
        d.line([(rx + 4, BEAM_Y1 + 14), (rx + 4, SY1 - 30)], with_alpha(RAIL_HI, 225), 2.0)

    # ---------- 6) 기계실 (상단 풀블리드 — 라이트 플레이트)
    d.rect(-M, -M, W + M, MRY1, fill=(217, 225, 237))
    for i in range(1, 11):
        x = -M + i * (W + 2 * M) / 11.0
        d.line([(x, 30), (x, BEAM_Y0)], with_alpha(LINE_SOFT, 42), 1.8)
    # 천장 트러스
    d.rect(-M, -M, W + M, 26, fill=(198, 209, 224))
    d.line([(-M, 30), (W + M, 30)], with_alpha(LINE_NAVY, 135), 2.6)
    for bx in range(-80, 1180, 96):
        d.line([(bx, 30), (bx + 42, 2)], with_alpha(LINE_SOFT, 105), 2.4)
        d.line([(bx + 42, 2), (bx + 84, 30)], with_alpha(LINE_SOFT, 105), 2.4)
    # 바닥 빔 + 경고 줄무늬 + 굵은 윤곽
    d.rect(-M, BEAM_Y0, W + M, BEAM_Y1, fill=(154, 169, 189))
    d.line([(-M, BEAM_Y0), (W + M, BEAM_Y0)], (244, 248, 254, 235), 3.2)
    _hazard_strip(img, -M, BEAM_Y1 - 18, W + M, BEAM_Y1 - 2)
    d.line([(-M, BEAM_Y1), (W + M, BEAM_Y1)], EDGE_DARK, 4.0)
    # 제어반 (왼쪽 — 짙은 네이비 패널 + 밝은 LED)
    d.rect(30, 84, 176, 304, fill=(32, 47, 72), outline=EDGE_DARK, width=2.6, r=10)
    d.rect(36, 90, 170, 298, outline=(190, 208, 234, 120), width=1.4, r=8)
    for i, c in enumerate(((86, 232, 164), (255, 188, 74), (116, 174, 240))):
        d.ell(58 + i * 30, 114, 6.2, 6.2, fill=c)
        d.ell(58 + i * 30, 114, 9.0, 9.0, outline=with_alpha(c, 110), width=1.4)
        d.rect(48 + i * 30, 134, 68 + i * 30, 142, fill=(210, 224, 246, 90), r=2)
    d.rect(42, 160, 164, 230, fill=(16, 27, 46), outline=(170, 194, 226, 120), width=1.4, r=4)
    for i in range(4):
        d.line([(52, 174 + i * 13), (52 + (70 - i * 10), 174 + i * 13)],
               (120, 230, 180, 175), 2.2)
    for i in range(3):
        d.rect(46, 248 + i * 15, 160, 258 + i * 15, fill=(206, 222, 246, 52), r=2)
    # 모터 하우징 — 스틸 그레이
    d.rect(198, 112, 438, 288, fill=(150, 164, 185), outline=EDGE_DARK, width=3.0, r=12)
    d.rect(204, 118, 432, 282, outline=(236, 242, 250, 210), width=1.6, r=10)
    for i in range(9):
        x = 218 + i * 20
        d.line([(x, 132), (x, 268)], with_alpha(LINE_SOFT, 125), 3.0)
        d.line([(x + 3, 132), (x + 3, 268)], (240, 245, 252, 160), 1.6)
    d.rect(438, 178, 478, 222, fill=(120, 136, 160), outline=EDGE_DARK, width=2.2, r=4)
    d.line([(478, 200), (456, 200)], (244, 248, 254, 235), 4.0)
    for bx, by in ((212, 126), (424, 126), (212, 274), (424, 274)):
        d.ell(bx, by, 4.6, 4.6, fill=(240, 246, 254))
        d.ell(bx, by, 4.6, 4.6, outline=EDGE_DARK, width=1.2)
    # 도르래 받침 브래킷 (도르래 자체는 draw_machine_dyn 이 회전하며 그린다)
    d.rect(498, 60, 582, 88, fill=(110, 126, 150), outline=EDGE_DARK, width=2.2, r=3)
    d.line([(540, 60), (540, 30)], (110, 126, 150), 9.0)
    # 조속기 받침 + 라벨
    d.rect(GOV_C[0] - 20, GOV_C[1] - 52, GOV_C[0] + 20, GOV_C[1] - 34, fill=(110, 126, 150),
           outline=EDGE_DARK, width=2.0, r=2)
    d.text(GOV_C[0], BEAM_Y0 - 12, "조속기", 16, with_alpha(LINE_NAVY, 240), anchor="mm",
           font=font_regular())
    # 디플렉터 받침
    d.rect(DEFL_C[0] - 18, DEFL_C[1] - DEFL_C[2] - 26, DEFL_C[0] + 18,
           DEFL_C[1] - DEFL_C[2] - 4, fill=(110, 126, 150), outline=EDGE_DARK, width=2.0, r=2)

    # ---------- 7) 피트 (1F 아래 · 완충기 · 사다리) — 라이트 콘크리트
    d.rect(IX0, FLOOR1, IX1, H + M, fill=(205, 214, 227))
    d.rect(-M, FLOOR1 - 14, W + M, FLOOR1 + 14, fill=WALL_HI)
    d.rect(-M, FLOOR1 - 14, W + M, FLOOR1 - 9, fill=(232, 238, 247, 235))
    d.rect(-M, FLOOR1 + 9, W + M, FLOOR1 + 14, fill=(146, 159, 180, 215))
    for fx in (432.0, 648.0):                       # 오일 완충기 2기
        d.rect(fx - 20, PIT_Y - 18, fx + 20, PIT_Y, fill=(122, 137, 158), outline=EDGE_DARK,
               width=2.2, r=3)
        d.rect(fx - 15, PIT_Y - 62, fx + 15, PIT_Y - 20, fill=(94, 110, 134), outline=EDGE_DARK,
               width=2.0, r=3)
        for k in range(4):
            yy = PIT_Y - 58 + k * 10
            d.line([(fx - 17, yy), (fx + 17, yy + 4)], (238, 244, 252, 225), 2.6)
        d.rect(fx - 24, PIT_Y - 74, fx + 24, PIT_Y - 62, fill=(166, 179, 198), outline=EDGE_DARK,
               width=2.2, r=4)
    d.rect(IX0, PIT_Y, IX1, H + M, fill=(170, 183, 202))
    d.line([(IX0, PIT_Y), (IX1, PIT_Y)], with_alpha(LINE_NAVY, 220), 3.0)
    _hazard_strip(img, IX0 + 150, PIT_Y + 2, IX1 - 150, PIT_Y + 20)
    # 피트 사다리 (오른쪽 벽)
    for lx in (1026.0, 1062.0):
        d.line([(lx, FLOOR1 + 24), (lx, PIT_Y - 16)], with_alpha(LINE_SOFT, 235), 3.4)
    for k in range(6):
        yy = FLOOR1 + 46 + k * 22
        d.line([(1026, yy), (1062, yy)], with_alpha(LINE_SOFT, 215), 3.0)
    d.text(IX0 + 16, PIT_Y - 44, "피트", 18, with_alpha(LINE_NAVY, 235), anchor="lm",
           font=font_regular())

    # ---------- 8.5) 부드러운 조명 — 승강로 중앙 소프트 라이트 (밝은 배경 위 은은한 빛 번짐)
    d.glow(540, 170, 420, (255, 255, 255), 54, 12)
    d.glow(540, 980, 560, (255, 255, 255), 26, 12)

    # ---------- 8) 비네트 (가장자리 살짝 쿨그레이 — 중앙 집중)
    vg = Image.new("L", (CW, CH), 0)
    vd = ImageDraw.Draw(vg)
    vd.ellipse([-CW * 0.14, -CH * 0.09, CW * 1.14, CH * 1.09], fill=255)
    msk = Image.eval(vg.filter(ImageFilter.GaussianBlur(170)), lambda v: int((255 - v) * 0.13))
    img.paste(Image.new("RGB", (CW, CH), (84, 106, 138)), (0, 0), msk)
    return img


# ==================================================================== 사람 (v2.3.69 미니멀 플랫 일러스트)
RIM = (255, 249, 232)
SKIN = (240, 196, 158)
HAIR = (26, 24, 36)
HAIR_HI = (62, 58, 78)
JACKET = (46, 86, 140)
JACKET_D = (30, 58, 100)
JACKET_HI = (86, 132, 190)
PANTS = (22, 34, 58)
SHOE = (15, 21, 34)
P_OUT = (7, 12, 24)          # 사람 굵은 외곽선


def rot(p, ang):
    ca_, sa_ = math.cos(ang), math.sin(ang)
    return (p[0] * ca_ - p[1] * sa_, p[0] * sa_ + p[1] * ca_)


def _cap_line(sd, TP, p0, p1, w0, w1, color):
    """둥근 끝 테이퍼 캡슐 — 선 + 양끝 원(px 단위는 TP 가 처리)."""
    x0, y0 = TP(*p0)
    x1, y1 = TP(*p1)
    sd.line([(x0, y0), (x1, y1)], fill=color, width=max(1, int(round((w0 + w1) * 0.5))))
    for (px_, py_), w_ in (((x0, y0), w0), ((x1, y1), w1)):
        r_ = w_ / 2.0
        sd.ellipse([px_ - r_, py_ - r_, px_ + r_, py_ + r_], fill=color)


def _foot(sd, TP, cx, g, side, s):
    """둥근 앞코 신발 — 바깥쪽으로 살짝 벌린 발."""
    p0 = (cx + side * 1.0 * s, g - 3.4 * s)
    p1 = (cx + side * 7.6 * s, g - 3.0 * s)
    x0, y0 = TP(*p0)
    x1, y1 = TP(*p1)
    w = 7.6 * s * SS
    sd.line([(x0, y0), (x1, y1)], fill=SHOE, width=int(round(w)))
    r_ = w / 2.0
    for px_, py_ in ((x0, y0), (x1, y1)):
        sd.ellipse([px_ - r_, py_ - r_, px_ + r_, py_ + r_], fill=SHOE)


def draw_person(d, cx, ground, st, scale=1.0):
    """자연스러운 미니멀 플랫 일러스트 사람(재킷+바지 2톤 · 피부·머리 · 둥근 어깨 · 얇아지는 팔다리).

    st: person_state() 가 돌려주는 포즈 — hip_drop(무릎 굽힘) · float(뜬 높이) · lean · head ·
        arm_l/arm_r((위팔°, 팔꿈치 굽힘°)) · breath · sway · hair.
    """
    s = float(scale)
    lean = math.radians(float(st.get("lean", 0.0)))
    hip_drop = float(st.get("hip_drop", 0.0))
    flt = float(st.get("float", 0.0))
    sway = float(st.get("sway", 0.0))
    breath = float(st.get("breath", 0.0))
    headt = math.radians(float(st.get("head", 0.0)))
    hair_k = clamp(float(st.get("hair", 0.0)))

    g = ground - flt * s                          # 몸 전체가 뜬 높이(자유낙하)
    hipx = cx + sway * s
    hipy = g - (76.0 - hip_drop) * s
    torso = (46.0 - breath * 1.4) * s
    shx = hipx + math.sin(lean) * torso
    shy = hipy - math.cos(lean) * torso
    cs, sn = math.cos(lean), math.sin(lean)

    def TW(lx, ly):
        return (hipx + lx * cs - ly * sn, hipy + lx * sn + ly * cs)

    # ---------- 스프라이트 경계(월드 좌표) → 픽셀 변환
    half_w = 96.0 * s
    top_y = ground - 196.0 * s
    bot_y = ground + 14.0 * s
    bx0, by0 = cx - half_w, top_y
    sw = max(8, int(round(2.0 * half_w * SS)))
    sh = max(8, int(round((bot_y - by0) * SS)))
    sprite = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sprite)

    def TP(x, y):
        return ((x - bx0) * SS, (y - by0) * SS)

    def px(v):
        return v * SS

    # ---------- 바닥 그림자(접지) — 뜨면 옅어진다
    sh_a = int(76 * (1.0 - clamp(flt / 14.0)) + 16)
    shadow_rx = 26.0 * s * (1.0 - 0.25 * clamp(flt / 12.0))
    d.ell(cx + sway * s, ground + 2.0, shadow_rx, 5.2 * s, fill=(90, 62, 30, sh_a))

    # ---------- 머리(뒤통수 묶음) 먼저
    hx = shx + math.sin(lean + headt) * 15.5 * s
    hy = shy - math.cos(lean + headt) * 15.5 * s
    bunx = hx - (13.4 - 0.6 * hair_k) * s
    buny = hy - (0.5 - 0.5 * hair_k) * s
    bx_, by_ = TP(bunx, buny)
    rr = 5.6 * s * SS
    sd.ellipse([bx_ - rr, by_ - 1.08 * rr, bx_ + rr, by_ + 1.08 * rr], fill=HAIR)

    # ---------- 다리 (2관절 IK · 무릎 굽힘은 바깥쪽)
    l1, l2 = 36.5 * s, 35.5 * s
    for side in (-1, 1):
        hipj = (hipx + side * 9.6 * s, hipy + 2.0 * s)
        ankle = (hipx + side * 8.2 * s, g - 4.0 * s)
        dx, dy = ankle[0] - hipj[0], ankle[1] - hipj[1]
        dist = math.hypot(dx, dy)
        dist = max(1.0, min(dist, l1 + l2 - 0.6 * s))
        base_ang = math.atan2(dy, dx)
        cos_a = clamp((l1 * l1 + dist * dist - l2 * l2) / (2.0 * l1 * dist), -1.0, 1.0)
        bend = math.acos(cos_a)
        kang = base_ang + side * bend * -1.0 if side < 0 else base_ang - bend
        # side=-1(화면 왼쪽 다리) → 무릎이 왼쪽(바깥): base_ang + bend
        kang = base_ang + (bend if side < 0 else -bend)
        knee = (hipj[0] + math.cos(kang) * l1, hipj[1] + math.sin(kang) * l1)
        _cap_line(sd, TP, hipj, knee, px(11.6 * s), px(9.6 * s), PANTS)
        _cap_line(sd, TP, knee, ankle, px(9.6 * s), px(7.4 * s), PANTS)
        # 신발
        _foot(sd, TP, ankle[0], g, side, s)

    # ---------- 몸통(재킷) — 부드러운 둥근 어깨
    lpts = [(-15.2, 3.0), (-16.2, -19.0), (-20.2, -37.0), (-19.6, -43.6), (-13.4, -47.2),
            (13.4, -47.2), (19.6, -43.6), (20.2, -37.0), (16.2, -19.0), (15.2, 3.0)]
    poly = [TP(*TW(lx * s, ly * s)) for (lx, ly) in lpts]
    sd.polygon(poly, fill=JACKET)
    # 둥근 어깨 캡 + 허리 아래 둥글게
    for side in (-1, 1):
        cxx, cyy = TP(*TW(side * 16.6 * s, -41.8 * s))
        rr = 6.2 * s * SS
        sd.ellipse([cxx - rr, cyy - rr, cxx + rr, cyy + rr], fill=JACKET)
    cxx, cyy = TP(*TW(0.0, 1.0 * s))
    rrx, rry = 15.0 * s * SS, 7.0 * s * SS
    sd.ellipse([cxx - rrx, cyy - rry, cxx + rrx, cyy + rry], fill=JACKET)
    # 재킷 하이라이트(어깨선) + 중앙 여밈선
    _cap_line(sd, TP, TW(-17.0 * s, -42.0 * s), TW(-5.0 * s, -45.8 * s), px(2.2 * s), px(1.6 * s),
              JACKET_HI)
    _cap_line(sd, TP, TW(0.0 * s, -42.0 * s), TW(0.0 * s, -8.0 * s), px(1.8 * s), px(1.8 * s),
              JACKET_D)
    # 목선(피부 V)
    neck_poly = [TP(*TW(-4.6 * s, -45.6 * s)), TP(*TW(4.6 * s, -45.6 * s)), TP(*TW(0.0, -37.0 * s))]
    sd.polygon(neck_poly, fill=SKIN)
    # ---------- 목
    nx0, ny0 = TP(shx, shy + 2.0 * s)
    nx1, ny1 = TP(hx, hy + 10.0 * s)
    wneck = int(round(7.4 * s * SS))
    sd.line([(nx0, ny0), (nx1, ny1)], fill=SKIN, width=wneck)

    # ---------- 팔 (재킷 소매 · 피부 손 · 자연스러운 각도)
    def draw_arm(side, ang):
        a1, a2 = float(ang[0]), float(ang[1])
        sh = TW(side * 18.6 * s, -40.2 * s)
        th1 = math.radians(a1) * side
        up_len, fore_len = 27.0 * s, 25.0 * s
        el = (sh[0] + math.sin(th1) * up_len, sh[1] + math.cos(th1) * up_len)
        th2 = math.radians(a1 + a2) * side
        wr = (el[0] + math.sin(th2) * fore_len, el[1] + math.cos(th2) * fore_len)
        hand = (wr[0] + math.sin(th2) * 2.6 * s, wr[1] + math.cos(th2) * 2.6 * s)
        # 소매: 위팔 → 아래팔 (점점 얇게)
        _cap_line(sd, TP, sh, el, px(9.4 * s), px(7.8 * s), JACKET)
        _cap_line(sd, TP, el, wr, px(7.8 * s), px(6.0 * s), JACKET)
        # 소매 하이라이트
        _cap_line(sd, TP, sh, el, px(2.0 * s), px(1.6 * s), JACKET_HI)
        # 손(둥글게)
        hpx, hpy = TP(*hand)
        rr = 4.7 * s * SS
        sd.ellipse([hpx - rr, hpy - rr, hpx + rr, hpy + rr], fill=SKIN)

    draw_arm(-1, st.get("arm_l") or (12.0, 10.0))
    draw_arm(1, st.get("arm_r") or (12.0, 10.0))

    # ---------- 머리 (헤어 캡 → 얼굴 → 앞머리)
    hpx, hpy = TP(hx, hy)
    rx, ry = 12.6 * s * SS, 14.4 * s * SS
    sd.ellipse([hpx - rx, hpy - ry - 2.2 * s * SS, hpx + rx, hpy + ry - 2.2 * s * SS], fill=HAIR)
    fx, fy = TP(hx, hy + 3.6 * s)
    frx, fry = 11.0 * s * SS, 11.6 * s * SS
    sd.ellipse([fx - frx, fy - fry, fx + frx, fy + fry], fill=SKIN)
    # 앞머리(가르마 느낌의 둥근 머리카락)
    bx2, by2 = TP(hx - 1.0 * s, hy - 7.6 * s)
    brx, bry = 10.6 * s * SS, 5.2 * s * SS
    sd.ellipse([bx2 - brx, by2 - bry, bx2 + brx, by2 + bry], fill=HAIR)
    # 머리카락 하이라이트(작은 호)
    hlx, hly = TP(hx - 3.2 * s, hy - 4.6 * s)
    sd.ellipse([hlx - 5.4 * s * SS, hly - 2.0 * s * SS, hlx + 5.4 * s * SS, hly + 2.0 * s * SS],
               fill=HAIR_HI)

    # ---------- 합성: 굵은 외곽선(팽창 알파) → 스프라이트
    alpha = sprite.getchannel("A")
    outline = alpha.filter(ImageFilter.MaxFilter(size=int(round(3.2 * s * SS)) | 1))
    img = d.im
    X = int(round(bx0 * SS + PAD))
    Y = int(round(by0 * SS + PAD))
    img.paste(Image.new("RGB", sprite.size, P_OUT), (X, Y), outline)
    img.paste(sprite.convert("RGB"), (X, Y), alpha)


# ==================================================================== 캡 · 표시창
def draw_cab(d, t, top, glow_on=1.0):
    """v2.3.71 — 밝은 배경 위 고대비 카: 짙은 네이비/스틸 프레임(#2B3B55) + 크림 화이트 내부(#FFF9EC)."""
    bottom = top + CAB_H
    x0, x1 = CAB_X0, CAB_X1
    # 바닥 그림자 — 밝은 배경 위에서도 카가 또렷이 서게
    d.rect(x0 + 6, bottom + 5, x1 + 6, bottom + 26, fill=(22, 36, 60, 78), r=10)
    # 굵은 짙은 네이비 외곽 → 스틸 프레임
    d.rect(x0 - 6, top - 6, x1 + 6, bottom + 6, fill=CAB_OUT, r=19)
    d.rect(x0, top, x1, bottom, fill=CAB_FRAME, r=14)
    d.rect(x0 + 3, top + 3, x1 - 3, bottom - 3, fill=(58, 78, 108), r=12)
    # 상단 하이라이트
    d.line([(x0 + 20, top + 5), (x1 - 20, top + 5)], (190, 208, 234, 235), 4.4, cap=True)
    # 내부 — 크림 화이트(#FFF9EC) · 밝은 배경에서도 프레임 대비 확실
    ix0, ix1, iy0, iy1 = x0 + 14, x1 - 14, top + 14, bottom - 12
    d.rect(ix0 - 2, iy0 - 2, ix1 + 2, iy1 + 2, fill=(22, 33, 52), r=10)
    d.rect(ix0, iy0, ix1, iy1, fill=CAB_IN, r=8)
    for i in range(7):                                 # 천장 빛 그라데이션
        d.rect(ix0 + 2, iy0 + 2 + i * 13, ix1 - 2, iy0 + 2 + (i + 1) * 13,
               fill=(255, 253, 244, int(140 * (1 - i / 7.0) ** 1.6)))
    # 좌우 벽면 패널
    d.rect(ix0 + 4, iy0 + 4, ix0 + 20, iy1 - 4, fill=(238, 216, 178, 165), r=4)
    d.rect(ix1 - 20, iy0 + 4, ix1 - 4, iy1 - 4, fill=(238, 216, 178, 165), r=4)
    # 천장 LED 스트립
    d.rect(ix0 + 70, iy0 + 8, ix1 - 70, iy0 + 18, r=5,
           fill=(255, 255, 250, int(255 * (0.72 + 0.28 * glow_on))))
    d.rect(ix0 + 70, iy0 + 18, ix1 - 70, iy0 + 50, r=6,
           fill=(255, 246, 216, int(74 * glow_on)))
    # 손잡이 (양쪽 기둥)
    for hx in (ix0 + 30, ix1 - 30):
        d.line([(hx, top + 120), (hx, bottom - 64)], (88, 68, 44), 9.0, cap=True)
        d.line([(hx - 1.6, top + 122), (hx - 1.6, bottom - 66)], (210, 186, 146, 235), 3.2, cap=True)
    # 바닥 · 문턱
    d.rect(ix0, iy1 - 15, ix1, iy1, fill=(196, 166, 120), r=3)
    d.rect(ix0, iy1 - 15, ix1, iy1 - 11, fill=(242, 222, 182), r=2)
    d.line([(ix0, iy1), (ix1, iy1)], (22, 33, 52), 4.0)
    # 뒷벽 수평 손잡이 (충격 때 사람이 잡는 곳)
    ry_ = top + CAB_H * 0.43
    d.rect(ix0 + 42, ry_ - 5, ix1 - 42, ry_ + 5, fill=(22, 33, 52), r=5)
    d.rect(ix0 + 44, ry_ - 3, ix1 - 44, ry_ + 3, fill=(118, 98, 68), r=3)
    d.line([(ix0 + 50, ry_ - 2.2), (ix1 - 50, ry_ - 2.2)], (234, 216, 180, 225), 2.2, cap=True)
    for bx_ in (ix0 + 54, ix1 - 54):
        d.rect(bx_ - 4, ry_ - 8, bx_ + 4, ry_ + 8, fill=(84, 70, 48), outline=(22, 33, 52), width=1.8, r=2)
    # 도어 이음새(얇게)
    d.line([(ix0 + 78, iy0 + 28), (ix0 + 78, iy1 - 18)], (196, 168, 126, 115), 2.0)
    d.line([(ix1 - 78, iy0 + 28), (ix1 - 78, iy1 - 18)], (196, 168, 126, 115), 2.0)
    # 지붕 히치 (와이어 연결)
    d.rect(CAB_CX - 52, top - 20, CAB_CX + 52, top + 4, fill=(78, 96, 124), outline=CAB_OUT,
           width=3.0, r=6)
    d.line([(CAB_CX - 40, top - 14), (CAB_CX + 40, top - 14)], (214, 226, 244, 220), 2.6, cap=True)
    # 밝은 하이라이트 테두리
    d.rect(x0, top, x1, bottom, outline=(150, 172, 204, 165), width=2.2, r=14)


def draw_led(d, cx, top, t, floor_txt, color, blink_on=True):
    w, h = 138, 44
    x0 = cx - w / 2
    y0 = top - 18 - h - 12
    d.rect(x0 - 4, y0 - 4, x0 + w + 4, y0 + h + 4, fill=CAB_OUT, r=11)
    d.rect(x0, y0, x0 + w, y0 + h, fill=(14, 24, 42), r=8)
    d.rect(x0, y0, x0 + w, y0 + h, outline=with_alpha(color, 245), width=2.8, r=8)
    if blink_on:
        d.text(cx, y0 + h / 2 + 2, floor_txt, 30, color, anchor="mm", font=font_display())
    d.line([(cx - 24, y0 + h), (cx - 24, top - 20)], with_alpha(EDGE_DARK, 220), 3.2)
    d.line([(cx + 24, y0 + h), (cx + 24, top - 20)], with_alpha(EDGE_DARK, 220), 3.2)


# ==================================================================== 기계 부품
def draw_sheave(d, cx, cy, r, ang, speed):
    d.ell(cx, cy, r + 5, r + 5, fill=EDGE_DARK)
    d.ell(cx, cy, r, r, fill=RAIL_C)
    d.ell(cx, cy, r - 6, r - 6, fill=(98, 114, 138))
    d.ell(cx, cy, r - 3, r - 3, outline=(240, 246, 255, 225), width=2.8)
    for i in range(18):                                # 와이어 홈
        a = ang + i * math.pi / 9
        d.line([(cx + math.cos(a) * (r - 9), cy + math.sin(a) * (r - 9)),
                (cx + math.cos(a) * (r - 2), cy + math.sin(a) * (r - 2))],
               (242, 247, 255, 150), 2.4)
    for i in range(5):                                 # 스포크
        a = ang + i * 2 * math.pi / 5
        d.line([(cx + math.cos(a) * r * 0.28, cy + math.sin(a) * r * 0.28),
                (cx + math.cos(a) * r * 0.86, cy + math.sin(a) * r * 0.86)],
               (74, 90, 115), 9.0, cap=True)
        d.line([(cx + math.cos(a) * r * 0.30, cy + math.sin(a) * r * 0.30),
                (cx + math.cos(a) * r * 0.84, cy + math.sin(a) * r * 0.84)],
               (236, 243, 253, 220), 2.6, cap=True)
    d.ell(cx, cy, r * 0.30, r * 0.30, fill=(166, 179, 198), outline=EDGE_DARK, width=3.2)
    d.ell(cx, cy, 8.5, 8.5, fill=(36, 50, 74), outline=(240, 246, 255, 210), width=2.0)
    if speed > 3:
        for i in range(3):
            a0 = math.degrees(ang) - 26 - i * 30
            d.arc(cx, cy, r + 9 + i * 5, r + 9 + i * 5, a0, a0 + 28,
                  with_alpha(ORANGE, int(190 - i * 46)), 3.0)


def draw_governor(d, cx, cy, r, ang, locked_amt, flash):
    d.ell(cx, cy, r + 5, r + 5, fill=EDGE_DARK)
    ring_c = mix((244, 249, 255), RED, flash, 235, 255)
    d.ell(cx, cy, r, r, fill=mix(STEEL_L, RED, flash * 0.55, 235, 255), outline=ring_c, width=4.0)
    d.ell(cx, cy, r - 8, r - 8, fill=(96, 112, 136), outline=with_alpha((244, 249, 255), 130), width=1.6)
    for i in range(6):
        a = ang + i * math.pi / 3
        d.line([(cx + math.cos(a) * 7, cy + math.sin(a) * 7),
                (cx + math.cos(a) * (r - 10), cy + math.sin(a) * (r - 10))],
               with_alpha((244, 249, 255), 155), 2.4)
    d.ell(cx, cy, 5.6, 5.6, fill=(30, 44, 68))
    for sgn in (-1, 1):
        a = ang + sgn * 0.9
        px = cx + math.cos(a) * (r - 6)
        py = cy + math.sin(a) * (r - 6)
        d.ell(px, py, 6.0, 6.0, fill=mix(STEEL_L, RED, flash, 240, 255), outline=EDGE_DARK, width=2.0)
    if flash > 0.02:
        d.glow(cx, cy, r * 2.4, RED, int(200 * flash), 9)


def draw_counterweight(d, t, top, speed):
    x0, x1 = CW_X0, CW_X1
    y0, y1 = top, top + CW_H
    d.rect(x0 - 4, y0 - 4, x1 + 4, y1 + 4, fill=EDGE_DARK, r=9)
    d.rect(x0, y0, x1, y1, fill=RAIL_C, r=5)
    d.rect(x0 + 3, y0 + 3, x1 - 3, y1 - 3, outline=(240, 246, 255, 150), width=2.0, r=4)
    for i in range(9):
        py = y0 + 14 + i * 23
        d.rect(x0 + 6, py, x1 - 6, py + 16, fill=(152, 166, 186), r=3)
        d.line([(x0 + 6, py + 1.5), (x1 - 6, py + 1.5)], (242, 248, 255, 225), 2.2)
        d.line([(x0 + 6, py + 16), (x1 - 6, py + 16)], with_alpha(LINE_NAVY, 150), 1.8)
    for yy in (y0 + 8, y1 - 44):
        d.rect(x0 - 9, yy, x0 + 3, yy + 34, fill=(166, 179, 198), outline=EDGE_DARK, width=2.2, r=3)
        d.rect(x1 - 3, yy, x1 + 9, yy + 34, fill=(166, 179, 198), outline=EDGE_DARK, width=2.2, r=3)
    d.ell((x0 + x1) / 2, y1 - 11, 6.6, 6.6, fill=(236, 243, 252), outline=EDGE_DARK, width=1.8)
    if speed > 4:
        for i in range(3):
            d.line([(x0 - 15 - i * 10, y1 + 18 + i * 28), (x0 - 15 - i * 10, y1 + 66 + i * 28)],
                   with_alpha(LINE_NAVY, 150 - i * 36), 3.2, cap=True)


def draw_machine_dyn(d, t, f, v):
    rot_a = (15.0 - f) * FH / 56.0
    scx, scy, sr = SHEAVE_C
    dx_, dy_, dr_ = DEFL_C
    # 1) 주 도르래
    draw_sheave(d, scx, scy, sr, rot_a, v)
    # 2) 로프 밴드 (도르래 위 → 디플렉터 → 균형추)
    band = []
    for k in range(11):
        a = math.radians(180 + k * 9)
        band.append((scx + math.cos(a) * (sr + 2), scy + math.sin(a) * (sr + 2)))
    for k in range(1, 10):
        band.append((scx + (dx_ - scx) * k / 10.0, (scy - sr - 2) + 2.0 * math.sin(math.pi * k / 10.0)))
    for k in range(11):
        a = math.radians(270 + k * 9)
        band.append((dx_ + math.cos(a) * (dr_ + 2), dy_ + math.sin(a) * (dr_ + 2)))
    band.append((dx_ + dr_ + 2, dy_ + dr_ + 60))
    d.line(band, EDGE_DARK, 13.0, cap=True)
    d.line(band, (96, 112, 138), 8.0, cap=True)
    d.line(band, (224, 234, 248), 2.8, cap=True)
    # 3) 디플렉터
    d.ell(dx_, dy_, dr_ + 4, dr_ + 4, fill=EDGE_DARK)
    d.ell(dx_, dy_, dr_, dr_, fill=RAIL_C, outline=(244, 248, 255, 215), width=2.6)
    d.ell(dx_, dy_, dr_ - 9, dr_ - 9, fill=(94, 110, 134))
    ang = -rot_a * 2.0
    for i in range(6):
        a = ang + i * math.pi / 3
        d.line([(dx_ + math.cos(a) * 6, dy_ + math.sin(a) * 6),
                (dx_ + math.cos(a) * (dr_ - 10), dy_ + math.sin(a) * (dr_ - 10))],
               (240, 246, 255, 195), 2.4)
    d.ell(dx_, dy_, 5.4, 5.4, fill=(36, 50, 74), outline=(240, 246, 255, 210), width=1.8)
    # 4) 균형추 로프 8가닥
    for i in range(8):
        xx = dx_ + (i - 3.5) * 5.0
        d.line([(xx, dy_ + dr_ + 2), (xx, SY1 - 6)], (52, 68, 92), 3.4)
        d.line([(xx - 0.9, dy_ + dr_ + 2), (xx - 0.9, SY1 - 6)], (226, 236, 250, 190), 1.2)
    # 5) 조속기 (붉은 경고 점멸)
    gx, gy, gr = GOV_C
    flash = 0.0
    if 2.25 < t < T_SNAP:
        flash = (0.35 + 0.65 * (0.5 + 0.5 * math.sin(2 * math.pi * 3.2 * (t - 2.25)))) \
                * smoothstep(2.25, 2.75, t)
    elif T_SNAP <= t < T_CLAMP + 1.0:
        flash = max(0.0, 1.0 - (t - T_SNAP) / 3.0) * (0.8 + 0.2 * math.sin(2 * math.pi * 6 * t))
    lock = smoothstep(T_CLAMP - 0.02, T_CLAMP + 0.10, t)
    draw_governor(d, gx, gy, gr, rot_a * 1.6, lock, flash)


# ==================================================================== 케이블 · 입자
def draw_cables(d, t, cab_top):
    xs = [CAB_CX + (i - 3.5) * 5.2 for i in range(8)]
    _, scy, sr = SHEAVE_C
    y_sh = scy + sr - 2.0                  # 도르래 아래 접선(294)
    y_hitch = cab_top - 16.0
    if t < T_SNAP:
        ten = smoothstep(2.2, 3.45, t)
        for i, x in enumerate(xs):
            pts = []
            for k in range(10):
                s_ = k / 9.0
                yy = y_sh + (y_hitch - y_sh) * s_
                wob = (0.4 + 3.8 * ten) * math.sin(
                    2 * math.pi * (2.6 + 0.35 * i) * t + i * 0.8 + s_ * 1.8) * (s_ ** 1.3)
                pts.append((x + wob, yy))
            d.line(pts, EDGE_DARK, 5.0)
            d.line(pts, (104, 122, 150), 2.6)
            d.line(pts, (232, 240, 252, 220), 1.2)
        d.rect(CAB_CX - 34, y_hitch - 8, CAB_CX + 34, y_hitch + 6, fill=(110, 128, 158),
               outline=EDGE_DARK, width=2.6, r=3)
        if ten > 0.55:
            sparks(d, t, T_SNAP - 0.45 + ((t * 3.0) % 1.0) * 0.45, CAB_CX - 24, y_sh + 30, 3, 41,
                   spread=0.5, life=0.20, size=2.4, grav=420)
    else:
        u = t - T_SNAP
        for i, x in enumerate(xs):
            y_end = y_sh + (y_hitch - y_sh) * math.exp(-u / 0.12) \
                    + 10 * math.exp(-2.4 * u) * math.sin(2 * math.pi * 3.4 * u - i * 0.42)
            amp = (10 + i * 1.2) * math.exp(-1.05 * u)
            pts = []
            m = 16
            for k in range(m + 1):
                s_ = k / m
                yy = y_sh + (y_end - y_sh) * s_
                lat = amp * math.sin(2 * math.pi * 1.8 * u - 1.5 + s_ * 3.4 + i * 0.3) * (s_ ** 2.1)
                pts.append((x + lat, yy))
            d.line(pts, EDGE_DARK, 4.6)
            d.line(pts, (110, 128, 156), 2.2)
        # 끊긴 위쪽 끝은 도르래 아래에서 타며 흔들린다
        if u < 1.2:
            for i, x in enumerate(xs):
                ln = 36 * math.exp(-u / 0.22)
                ex = x + 6 * math.sin(u * 22 + i)
                d.line([(x, y_sh), (ex, y_sh + ln)], EDGE_DARK, 4.4)
                d.line([(x, y_sh), (ex, y_sh + ln)],
                       (255, 156, 60, int(245 * max(0.0, 1 - u / 1.2))), 2.4)


def sparks(d, t, birth, x, y, n, seed, spread=1.0, life=0.5, size=3.0,
           dir_lo=0.0, dir_hi=6.283, speed=(120, 380), grav=1000.0,
           c0=(255, 230, 130), c1=(238, 88, 26)):
    """v2.3.71 — 밝은 배경에서도 뭉개지지 않게 진한 아웃라인 + 강한 글로우."""
    for i in range(n):
        rng = random.Random(seed * 977 + i * 31)
        ang = rng.uniform(dir_lo, dir_hi)
        sp = rng.uniform(*speed) * spread
        vx, vy = math.cos(ang) * sp, math.sin(ang) * sp
        lf = life * rng.uniform(0.55, 1.3)
        age = t - birth - rng.uniform(0.0, 0.05)
        if age < 0 or age > lf:
            continue
        px = x + vx * age
        py = y + vy * age + 0.5 * grav * age * age
        k = age / lf
        a = int(255 * (1 - k) ** 1.3)
        r = size * (0.35 + 0.85 * (1 - k)) * rng.uniform(0.7, 1.25)
        col = mix(c0, c1, k ** 0.7)
        tx = px - vx * 0.010
        ty = py - (vy + grav * age) * 0.010
        d.line([(tx, ty), (px, py)], with_alpha((74, 30, 8), int(a * 0.80)), max(2.4, r * 0.95 + 1.8))
        d.line([(tx, ty), (px, py)], with_alpha(col, int(a * 0.95)), max(1.2, r * 0.95))
        d.ell(px, py, r + 1.5, r + 1.5, fill=with_alpha((74, 30, 8), int(a * 0.72)))
        d.ell(px, py, r, r, fill=with_alpha(col, a))
        if r > 2.2:
            d.glow(px, py, r * 4.2, col, int(a * 0.46), 5)


def shock(d, t, birth, cx, cy, r0, r1, life=0.55, color=ORANGE, w=3.5):
    age = t - birth
    if age < 0 or age > life:
        return
    k = age / life
    r = r0 + (r1 - r0) * ease_out(k, 2.4)
    a = (1 - k) ** 1.7
    d.ell(cx, cy, r, r, outline=with_alpha((70, 32, 10), int(200 * a)), width=w * (1 - 0.55 * k) + 3.4)
    d.ell(cx, cy, r, r, outline=with_alpha(color, int(248 * a)), width=w * (1 - 0.55 * k))
    if k < 0.5:
        d.ell(cx, cy, r * 0.72, r * 0.72, outline=with_alpha((255, 244, 214), int(200 * (1 - k * 2))),
              width=2.6)


def speed_streaks(d, t, f, v):
    """v2.3.71 — 밝은 배경용 짙은 슬레이트 속도선."""
    if v < 0.4:
        return
    base = (15.0 - f) * FH
    span = (SY1 - BEAM_Y1 - 140.0)
    for i in range(30):
        rng = random.Random(3300 + i)
        xx = rng.uniform(IX0 + 10, IX1 - 10)
        if RAIL_L[0] - 8 < xx < RAIL_L[1] + 8 or RAIL_R[0] - 8 < xx < RAIL_R[1] + 8:
            continue
        y0 = rng.uniform(BEAM_Y1, SY1 - 60)
        y = BEAM_Y1 + ((y0 - BEAM_Y1 + base * 1.02 + t * 30) % span)
        ln = min(330.0, 18 + v * 17)
        a = int(min(165, 28 + v * 6.5))
        d.line([(xx, y), (xx, y + ln)], with_alpha(LINE_SOFT, a), 2.6, cap=True)


# ==================================================================== HUD · 배지 · 오버레이 (v2.3.70)
HUD_BADGE_W = 262.0              # v2.3.70 — 330→262 (가로 슬림)
HUD_BADGE_H = 116.0              # v2.3.70 — 150→116 (세로 슬림)
HUD_BADGE_Y = 262.0              # v2.3.70 — 296→262 (타이틀 슬림에 맞춰 위로)
HUD_LEFT_X = 34.0
HUD_RIGHT_X = W - 34.0 - HUD_BADGE_W       # 784
HUD_BOX = (34.0, HUD_BADGE_Y, 1046.0, HUD_BADGE_Y + HUD_BADGE_H)   # (34, 262, 1046, 376)
TOP_OVER_Y = 142.0               # v2.3.70 — 164→142 (상단 여백 정리)
TOP_TITLE_Y = 196.0              # v2.3.70 — 230→196 (52px 타이틀)
HUD_MIN_GAP = 28.0               # v2.3.70 — HUD 아래끝과 콜아웃 사이 최소 수직 간격(화면 px)
# v2.3.71 — 월드 콜아웃 태그 위치(월드 좌표) · 표시 구간(기준 시각) · 높이(부제 포함)
CALL_OUT_1 = (250.0, 320.0)      # "8가닥 와이어" — HUD 아래·카 지붕 위 띠 · LED(467..)·와이어(522..558) 왼쪽
CALL_OUT_1_RIGHT = 450.0         # 1컷 태그 오른쪽 끝(월드) — 카 LED 표시창(467~613)·와이어와도 겹치지 않게 비켜
CALL_OUT_2 = (552.0, 1108.0)     # "쐐기 브레이크 작동"
CALL_OUT_H = 74.0
CALL_OUT_WINDOWS = ((0.45, 2.32), (6.42, 8.30))
TITLE_NAVY = (14, 26, 45)        # v2.3.71 — 밝은 배경용 타이틀 짙은 네이비
TITLE_TRACK = -1.4               # v2.3.71 — 타이트 자간(px)
SUB_HL = (255, 198, 92)          # v2.3.71 — 자막 핵심어 골드 하이라이트


def status_info(t):
    """비트 타임라인 기준 상태 문구·색(유리 HUD · 옛 HUD 공용)."""
    if t < 2.2:
        return "정상 운행", (130, 200, 255)
    if t < T_SNAP:
        return "이상 진동 감지", (255, 204, 84)
    if t < T_CLAMP:
        return "와이어 절단", (255, 96, 80)
    if t < 8.2:
        return "비상 제동", (255, 156, 64)
    return "안전 정지", (104, 244, 174)


def _glass_panel(d, x0, y0, w, h, r=24, alpha=205, edge_alpha=105):
    d.rect(x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6, fill=(0, 0, 0, 100), r=r)
    d.rect(x0, y0, x0 + w, y0 + h, fill=with_alpha(GLASS, alpha), r=r)
    d.rect(x0 + 2, y0 + 2, x0 + w - 2, y0 + h * 0.44, fill=(255, 255, 255, 16), r=r - 2)
    d.rect(x0, y0, x0 + w, y0 + h, outline=(242, 248, 255, edge_alpha), width=2.6, r=r)


def draw_scrims(d):
    """v2.3.71 — 밝은 배경 위 가독성 띠: 상·하단에 부드러운 쿨화이트 베일(다크네이비 타이틀·다크 캡슐 자막 대비 확보)."""
    n_top, top_h = 20, 370.0
    for i in range(n_top):
        y0 = i * (top_h / n_top)
        a = int(158 * (1.0 - i / float(n_top)) ** 1.5)
        d.rect(0, y0, W, y0 + top_h / n_top + 0.5, fill=(241, 246, 253, a))
    for i in range(20):                                # 아래: y 1360 → 1920
        a = int(135 * ((i + 1) / 20.0) ** 1.35)
        d.rect(0, 1360.0 + i * 28.0, W, 1360.0 + (i + 1) * 28.5, fill=(238, 244, 252, a))


def _runs_width(d, runs, size, font, track=0.0):
    """v2.3.71 — 색 구간(runs=[(text, color), ...]) 한 줄의 전체 폭(px, 1080 기준)."""
    total = 0.0
    for txt, _col in runs:
        total += d.tlen_tracked(txt, size, font=font, track=track)
    if len(runs) > 1 and track:
        total += track * (len(runs) - 1)
    return total


def draw_text_runs(d, cx, y, runs, size, font, track=0.0, anchor="mm", halo=None,
                   halo_off=(1.5, 2.5)):
    """v2.3.71 — 여러 색 구간을 한 줄로 이어 그린다(2톤 타이틀 · 자막 핵심어 하이라이트)."""
    runs = [(str(t), c) for t, c in (runs or []) if str(t or "")]
    if not runs:
        return 0.0
    total = _runs_width(d, runs, size, font, track)
    ax = anchor[0]
    ay = anchor[1] if len(anchor) > 1 else "m"
    x = cx - total / 2.0 if ax == "m" else (cx if ax == "l" else cx - total)
    if halo is not None:
        hx, hy = x + halo_off[0], y + halo_off[1]
        for txt, _c in runs:
            d.text(hx, hy, txt, size, halo, anchor="l" + ay, font=font, track=track)
            hx += d.tlen_tracked(txt, size, font=font, track=track) + track
    for txt, col in runs:
        d.text(x, y, txt, size, col, anchor="l" + ay, font=font, track=track)
        x += d.tlen_tracked(txt, size, font=font, track=track) + track
    return total


def _headline_runs(scene, headline):
    """v2.3.71 — 타이틀 2톤: scene['headlineEmphasis'] 키워드만 오렌지 포인트, 나머지는 짙은 네이비."""
    em = str((scene or {}).get("headlineEmphasis") or "")
    navy = TITLE_NAVY + (255,)
    orange = ORANGE + (255,)
    if em and em in headline:
        i = headline.index(em)
        runs = []
        if headline[:i]:
            runs.append((headline[:i], navy))
        runs.append((em, orange))
        if headline[i + len(em):]:
            runs.append((headline[i + len(em):], navy))
        return runs
    return [(headline, navy)]


def draw_top_title(d, scene, tn=0.0):
    """v2.3.71 — 밝은 배경용 2톤 에디토리얼 타이틀(짙은 네이비 ExtraBold + 오렌지 키워드 · 타이트 자간 · 흰 헤일로)."""
    scene = scene or {}
    header = str(scene.get("header") or "승강기 안전 원리")
    episode = str(scene.get("episode") or "EP. 01")
    headline = str(scene.get("headline") or "케이블이 끊어진 순간")
    k = smoothstep(0.0, 0.5, tn)
    dy = (1.0 - k) * -14.0
    over = "%s  ·  %s" % (header, episode)
    tw = d.tlen_tracked(over, OVER_PX, font=font_regular(), track=1.2)
    bar_x = 540 - tw / 2.0 - 26
    d.rect(bar_x, TOP_OVER_Y + dy - 10, bar_x + 6, TOP_OVER_Y + dy + 10, fill=ORANGE, r=3)
    d.text(540, TOP_OVER_Y + dy, over, OVER_PX, (55, 74, 104, 250), anchor="mm",
           font=font_regular(), track=1.2)
    runs = _headline_runs(scene, headline)
    draw_text_runs(d, 540, TOP_TITLE_Y + dy, runs, TITLE_PX, font_display(), track=TITLE_TRACK,
                   anchor="mm", halo=(255, 255, 255, 215), halo_off=(1.5, 2.5))
    d.rect(540 - 32, TOP_TITLE_Y + dy + 27, 540 + 32, TOP_TITLE_Y + dy + 32, fill=ORANGE, r=3)


def draw_glass_hud(d, tn, f, v):
    """v2.3.71 — 좌/우 상단 반투명 다크네이비 유리 HUD 배지(속도 · 층 · 상태) — 슬림 262×116.

    밝은 배경 위에서 짙은 네이비 유리 + 밝은 글씨(Pretendard ExtraBold 값 · Bold 라벨)가 또렷하게 떠 보인다.
    """
    x0, y0 = HUD_LEFT_X, HUD_BADGE_Y
    bw, bh = HUD_BADGE_W, HUD_BADGE_H
    # ---- 왼쪽: 속도
    _glass_panel(d, x0, y0, bw, bh, r=20, alpha=205, edge_alpha=105)
    d.rect(x0 + 16, y0 + 13, x0 + 20, y0 + 31, fill=ORANGE, r=2)
    d.text(x0 + 27, y0 + 22, "속도", 19, (198, 214, 238, 245), anchor="lm", font=font_regular(), track=0.6)
    d.text(x0 + bw - 16, y0 + 22, "SPEED", 12, (164, 186, 218, 210), anchor="rm",
           font=font_mono(), track=0.8)
    col = (130, 226, 255) if v < 8 else ((255, 180, 74) if v <= 14 else (255, 98, 84))
    d.text(x0 + 15, y0 + 74, "%4.1f" % v, 46, (2, 5, 12, 210), anchor="ls",
           font=font_display())
    d.text(x0 + 13, y0 + 71, "%4.1f" % v, 46, col, anchor="ls", font=font_display())
    d.text(x0 + bw - 16, y0 + 71, "m/s", 18, (206, 222, 246, 235), anchor="rs", font=font_regular())
    gx0, gx1, gy = x0 + 14, x0 + bw - 14, y0 + 85
    d.rect(gx0, gy, gx1, gy + 9, fill=(42, 60, 92), r=4)
    frac = clamp(v / 26.0)
    if frac > 0.01:
        colf = mix((120, 224, 162), (255, 180, 74), clamp(frac * 2.2))
        colf = mix(colf, (255, 88, 72), clamp((frac - 0.45) * 2.0))
        d.rect(gx0, gy, gx0 + max(8, (gx1 - gx0) * frac), gy + 9, fill=with_alpha(colf, 250), r=4)
        d.rect(gx0 + 2, gy + 2, gx0 + max(8, (gx1 - gx0) * frac) - 2, gy + 4,
               fill=(255, 255, 255, 70), r=1)

    # ---- 오른쪽: 층 · 상태
    rx0 = HUD_RIGHT_X
    _glass_panel(d, rx0, y0, bw, bh, r=20, alpha=205, edge_alpha=105)
    st, sc = status_info(tn)
    d.rect(rx0 + 16, y0 + 13, rx0 + 20, y0 + 31, fill=sc, r=2)
    d.text(rx0 + 27, y0 + 22, "층 · 상태", 19, (198, 214, 238, 245), anchor="lm", font=font_regular(),
           track=0.6)
    d.text(rx0 + bw - 16, y0 + 22, "FLOOR", 12, (164, 186, 218, 210), anchor="rm",
           font=font_mono(), track=0.8)
    fl = int(round(clamp(f, 1, 15)))
    ftxt = "%dF" % fl
    d.text(rx0 + 15, y0 + 74, ftxt, 46, (2, 5, 12, 210), anchor="ls", font=font_display())
    d.text(rx0 + 13, y0 + 71, ftxt, 46, (255, 252, 244, 255), anchor="ls", font=font_display())
    pulse = 0.55 + 0.45 * math.sin(2 * math.pi * (2.4 if tn > 2.2 else 1.0) * tn)
    if tn > 8.2:
        pulse = 1.0
    d.ell(rx0 + 24, y0 + 97, 5.2, 5.2, fill=with_alpha(sc, int(255 * pulse)))
    d.ell(rx0 + 24, y0 + 97, 8.8, 8.8, outline=with_alpha(sc, int(140 * pulse)), width=1.6)
    d.text(rx0 + 38, y0 + 97, st, 20, with_alpha(sc, 255), anchor="lm", font=font_regular())
    if tn > 8.2:
        ck = rx0 + bw - 26
        d.line([(ck - 5, y0 + 97), (ck - 1, y0 + 102), (ck + 9, y0 + 90)],
               with_alpha(GREEN, 255), 3.2, cap=True)


def badge_width(d, main, sub="", size=26):
    tw = d.tlen(main, size)
    sw = d.tlen(sub, 13) if sub else 0
    return max(tw, sw) + 54


def draw_badge(d, x0, y0, main, sub, alpha, accent=ORANGE, leader=None, size=26,
               anchor_right=None):
    """옛 밝은 배지(호환 유지). v2.3.69 월드 기술 태그는 draw_world_tag(다크 유리)를 쓴다."""
    if alpha <= 0.01:
        return
    w = badge_width(d, main, sub, size)
    if anchor_right is not None:
        x0 = anchor_right - w
    h = 62 if sub else 50
    if leader:
        d.line(leader, with_alpha(INK, int(115 * alpha)), 1.3)
        d.ell(leader[-1][0], leader[-1][1], 3.6, 3.6, fill=with_alpha(accent, int(235 * alpha)))
        d.ell(leader[-1][0], leader[-1][1], 8.0, 8.0, outline=with_alpha(accent, int(90 * alpha)),
              width=1.4)
    d.rect(x0 + 2, y0 + 3, x0 + w + 2, y0 + h + 3, fill=(110, 88, 56, int(24 * alpha)), r=12)
    d.rect(x0, y0, x0 + w, y0 + h, fill=with_alpha((255, 250, 239), int(242 * alpha)), r=12)
    d.rect(x0, y0, x0 + w, y0 + h, outline=with_alpha(INK, int(52 * alpha)), width=1.2, r=12)
    d.rect(x0 + 11, y0 + 14, x0 + 16, y0 + h - 14, fill=with_alpha(accent, int(255 * alpha)), r=3)
    d.text(x0 + 29, y0 + (31 if sub else h / 2), main, size,
           with_alpha(INK, int(255 * alpha)), anchor="lm", bold=0.32)
    if sub:
        d.text(x0 + 29, y0 + 47, sub, 13, with_alpha(INK, int(118 * alpha)), anchor="lm", bold=0.1)


def draw_world_tag(d, x0, y0, main, sub, alpha, accent=ORANGE, leader=None, size=30,
                   anchor_right=None):
    """v2.3.71 — 밝은 배경 위 월드 기술 태그: 짙은 네이비 유리 패널 + Pretendard Bold 흰 글씨 + 주황 강조
    + 꺾임 지시선(흰 테두리) + 원형 점."""
    if alpha <= 0.01:
        return
    w = badge_width(d, main, sub, size)
    if anchor_right is not None:
        x0 = anchor_right - w
    h = 74 if sub else 60
    if leader:
        d.line(leader, with_alpha((255, 255, 255), int(210 * alpha)), 5.4, cap=True)
        d.line(leader, with_alpha(accent, int(245 * alpha)), 2.6, cap=True)
        ex, ey = leader[-1]
        d.ell(ex, ey, 9.0, 9.0, fill=with_alpha(accent, int(255 * alpha)))
        d.ell(ex, ey, 9.6, 9.6, outline=with_alpha((255, 255, 255), int(245 * alpha)), width=2.6)
        d.ell(ex, ey, 16.0, 16.0, outline=with_alpha(accent, int(120 * alpha)), width=1.6)
    d.rect(x0 - 3, y0 - 1, x0 + w + 3, y0 + h + 10, fill=(20, 36, 62, int(62 * alpha)), r=17)
    d.rect(x0 - 3, y0 - 3, x0 + w + 3, y0 + h + 3, fill=(2, 5, 12, int(215 * alpha)), r=17)
    d.rect(x0, y0, x0 + w, y0 + h, fill=with_alpha(GLASS, int(236 * alpha)), r=14)
    d.rect(x0 + 2, y0 + 2, x0 + w - 2, y0 + h * 0.42, fill=(255, 255, 255, int(18 * alpha)), r=12)
    d.rect(x0, y0, x0 + w, y0 + h, outline=(242, 248, 255, int(140 * alpha)), width=2.4, r=14)
    d.rect(x0 + 12, y0 + 15, x0 + 19, y0 + h - 15, fill=with_alpha(accent, int(255 * alpha)), r=3)
    d.text(x0 + 32, y0 + (37 if sub else h / 2), main, size,
           (255, 252, 244, int(255 * alpha)), anchor="lm", font=font_regular(), track=-0.4)
    if sub:
        d.text(x0 + 33, y0 + 57, sub, 14, (186, 204, 232, int(235 * alpha)), anchor="lm",
               font=font_regular(), track=0.6)


# ==================================================================== 자막 · 진행바 (actual 타임라인)
def _measure_lines(lines, size):
    """글자 크기(size)에서 각 줄의 폭(px, 1080 기준)."""
    fp = font_regular()
    try:
        f = ImageFont.truetype(fp, int(round(size * SS))) if fp else ImageFont.load_default()
        return [float(f.getlength(str(s))) / SS for s in lines]
    except Exception:
        return [0.0 for _ in lines]


def _truncate_to_fit(s, size, max_w):
    """max_w 안에 들어오게 줄 끝을 '…' 로 줄인다. (최소 크기에서도 넘칠 때만)"""
    s = str(s)
    if _measure_lines([s], size)[0] <= max_w:
        return s
    n = len(s)
    while n > 1:
        n -= 1
        cand = s[:n].rstrip() + "…"
        if _measure_lines([cand], size)[0] <= max_w:
            return cand
    return "…"


def fit_subtitle_lines(lines, size=SUB_SIZE, min_size=SUB_MIN_SIZE, max_panel=1000):
    """(자막 줄들, 글자 크기) — 너무 넓으면 글자를 줄이고, 최소 크기에서도 넘치면 '…' 로 자른다."""
    lines = [str(x) for x in (lines or []) if str(x or "").strip()]
    if not lines:
        return [], int(size)
    max_w = float(max_panel) - SUB_PAD_X      # v2.3.70 — 패널 좌우 여백(SUB_PAD_X=84)
    sz = int(size)
    widths = _measure_lines(lines, sz)
    while sz > int(min_size) and max(widths) > max_w:
        sz -= 2
        widths = _measure_lines(lines, sz)
    if max(widths) > max_w:
        lines = [_truncate_to_fit(s, sz, max_w) for s in lines]
    return lines, sz


def subtitle_fit_size(lines, size=SUB_SIZE, min_size=SUB_MIN_SIZE, max_panel=1000):
    """가장 긴 자막 줄 + 좌우 여백(90)이 화면(1080) 안쪽 max_panel 에 들어오는 글자 크기."""
    return fit_subtitle_lines(lines, size, min_size, max_panel)[1]


def subtitle_metrics(lines, size=None):
    """자막 패널의 실제 폭·좌우 경계(1080 안쪽인지) — 시험·검수용."""
    raw = [str(x) for x in (lines or []) if str(x or "").strip()]
    if not raw:
        return {"size": 0, "maxLineWidth": 0.0, "panelWidth": 0.0,
                "left": 540.0, "right": 540.0, "fits": True, "lines": [], "truncated": False}
    if size:
        fitted, sz = raw, int(size)
    else:
        fitted, sz = fit_subtitle_lines(raw)
    w = max(_measure_lines(fitted, sz)) if fitted else 0.0
    pw = w + SUB_PAD_X
    left = 540.0 - pw / 2.0
    right = 540.0 + pw / 2.0
    return {"size": sz, "maxLineWidth": round(w, 2), "panelWidth": round(pw, 2),
            "left": round(left, 2), "right": round(right, 2),
            "fits": bool(left >= 0.0 and right <= float(W)),
            "lines": fitted, "truncated": bool(fitted != raw)}


def beat_sub_window(tl, scene, i):
    """i번째 비트 자막이 보이는 actual 시각 구간 — 기준 비트 안쪽 여백을 비율대로 맞춘다."""
    beats = (scene or {}).get("beats") or []
    if i < 0 or i >= len(beats) or i >= tl.beats:
        return 0.0, 0.0
    a0, a1 = tl.actual_edges[i], tl.actual_edges[i + 1]
    n0, n1 = tl.nominal_edges[i], tl.nominal_edges[i + 1]
    ratio = (a1 - a0) / (n1 - n0) if n1 > n0 else 1.0
    pad = beats[i].get("sub_pad") or (0.04, 0.04)
    s = a0 + min(float(pad[0]) * ratio, 0.35 * (a1 - a0))
    e = a1 - min(float(pad[1]) * ratio, 0.25 * (a1 - a0))
    if e <= s:
        s, e = a0, a1
    return s, e


def _hl_runs(line, hl_words, base_col, hl_col):
    """v2.3.71 — 자막 한 줄을 핵심어(hl_words) 기준으로 (text, color) 구간으로 나눈다."""
    line = str(line)
    words = sorted([str(w) for w in (hl_words or []) if str(w or "").strip()], key=len, reverse=True)
    if not words:
        return [(line, base_col)]
    runs, i, n = [], 0, len(line)
    while i < n:
        hit = None
        for w in words:
            if line.startswith(w, i):
                hit = w
                break
        if hit:
            runs.append((hit, hl_col))
            i += len(hit)
        else:
            j = i + 1
            while j < n and not any(line.startswith(w, j) for w in words):
                j += 1
            runs.append((line[i:j], base_col))
            i = j
    return runs


def draw_subs(d, t, tl, scene):
    """v2.3.71 — 화면 하단 안전 영역(SUB_BOTTOM=1528) 슬림 유리 캡슐 자막(38px · Pretendard Bold · 핵심어 골드 하이라이트).

    유튜브 쇼츠 하단 UI(약 1580~1920)에 가리지 않는 높이 · 좌우 80 여백(우측 버튼 열 회피) · 글자 잘림 0.
    자연스러운 페이드 + 아래에서 살짝 올라오는 슬라이드.
    """
    beats = (scene or {}).get("beats") or []
    for i, b in enumerate(beats):
        if i >= tl.beats:
            break
        s, e = beat_sub_window(tl, scene, i)
        if not (s <= t <= e):
            continue
        lines = [str(x) for x in (b.get("sub") or []) if str(x or "").strip()]
        if not lines:
            continue
        ai = smoothstep(s, s + 0.18, t)
        ao = 1 - smoothstep(e - 0.14, e, t)
        al = ai * ao
        rise = (1 - ai) * 12.0
        lines, size = fit_subtitle_lines(lines, max_panel=SUB_MAX_PANEL - 6.0)
        lh = int(round(size * SUB_LINE_H))
        wmax = max(d.tlen(x, size) for x in lines)
        pw = wmax + SUB_PAD_X
        ph = lh * len(lines) + SUB_PAD_Y
        px = 540.0 - pw / 2.0
        py = SUB_BOTTOM - ph + rise
        d.rect(px + 3, py + 6, px + pw + 3, py + ph + 6, fill=(10, 22, 44, int(120 * al)), r=SUB_RADIUS)
        d.rect(px, py, px + pw, py + ph, fill=(8, 16, 32, int(228 * al)), r=SUB_RADIUS)
        d.rect(px + 2, py + 2, px + pw - 2, py + ph * 0.42, fill=(255, 255, 255, int(16 * al)), r=SUB_RADIUS - 2)
        d.rect(px, py, px + pw, py + ph, outline=(244, 249, 255, int(140 * al)), width=2.4, r=SUB_RADIUS)
        bar_h = min(34.0, ph * 0.56)
        d.rect(px + 15, py + ph / 2 - bar_h / 2, px + 20, py + ph / 2 + bar_h / 2,
               fill=with_alpha(ORANGE, int(255 * al)), r=2)
        hl = [str(x) for x in (b.get("hl") or []) if str(x or "").strip()]
        for i2, sline in enumerate(lines):
            cy = py + SUB_PAD_Y / 2.0 + lh * i2 + lh / 2.0
            runs = _hl_runs(sline, hl, (255, 252, 244, int(255 * al)), with_alpha(SUB_HL, int(255 * al)))
            runs_dark = [(txt, (2, 5, 12, int(215 * al))) for txt, _c in runs]
            draw_text_runs(d, 546 + 2, cy + 2, runs_dark, size, font_regular(), anchor="mm")
            draw_text_runs(d, 546, cy, runs, size, font_regular(), anchor="mm")


def draw_progress(d, t, tl):
    """자막 캡슐 아래(쇼츠 UI 위) 얇은 진행바 — 밝은 배경용 짙은 트랙."""
    y = 1566.0
    x0, x1 = 140.0, 940.0
    d.line([(x0, y), (x1, y)], with_alpha(LINE_NAVY, 120), 4.0, cap=True)
    frac = clamp(t / max(tl.total, 1e-6))
    xw = (x1 - x0) * frac
    d.line([(x0, y), (x0 + xw, y)], with_alpha(ORANGE, 250), 4.0, cap=True)
    for i in range(1, tl.beats):
        bt = tl.actual_edges[i]
        x = x0 + (x1 - x0) * clamp(bt / max(tl.total, 1e-6))
        d.line([(x, y - 7), (x, y + 7)], with_alpha(LINE_NAVY, 220 if t >= bt else 110), 2.4)
    d.ell(x0 + xw, y, 6.0, 6.0, fill=ORANGE)


# ==================================================================== 쐐기 브레이크
def draw_wedges(d, t, top):
    ext = smoothstep(6.11, 6.24, t)
    if ext <= 0:
        return
    cy = top + CAB_H * 0.60
    hot = clamp((t - 6.12) / 0.45) * (1 - smoothstep(7.2, 8.2, t))
    for side in (-1, 1):
        if side < 0:
            ox = lerp(CAB_X0 + 2, RAIL_L[0] - 3, ease_out(ext, 2.0))
            ix = CAB_X0 + 6
        else:
            ox = lerp(CAB_X1 - 2, RAIL_R[1] + 3, ease_out(ext, 2.0))
            ix = CAB_X1 - 6
        hw = 34.0
        pts = [(ox, cy - hw), (ox, cy + hw), (ix, cy + hw * 0.60), (ix, cy - hw * 0.60)]
        d.poly(pts, fill=(146, 160, 182))
        d.poly(pts, outline=EDGE_DARK, width=3.2)
        d.line([(ox + side * 2, cy - hw), (ix, cy - hw * 0.60)], (246, 250, 255, 235), 2.6)
        fc = mix((222, 230, 242), (255, 192, 84), hot)
        d.line([(ox, cy - hw), (ox, cy + hw)], EDGE_DARK, 11.0, cap=True)
        d.line([(ox, cy - hw), (ox, cy + hw)], with_alpha(fc, 255), 7.0, cap=True)
        if hot > 0.05:
            d.line([(ox, cy - hw * 0.9), (ox, cy + hw * 0.9)], (255, 244, 208, int(240 * hot)), 3.2,
                   cap=True)
            d.glow(ox, cy, 46, ORANGE, int(180 * hot), 7)
        for k in (-1, 1):
            d.ell((ox + ix) / 2, cy + k * 14, 3.8, 3.8, fill=(206, 220, 242), outline=EDGE_DARK,
                  width=1.2)


def draw_brake_fx(d, t):
    cy = yfloor(cab_floor(t)) - CAB_H + CAB_H * 0.60
    for sx in (RAIL_L[0] + 8, RAIL_R[1] - 8):
        sparks(d, t, 6.17, sx, cy - 8, 16, int(sx), spread=1.15, life=0.55, size=3.6,
               dir_lo=1.9, dir_hi=4.4, speed=(130, 380), grav=820)
        sparks(d, t, 6.27, sx, cy + 4, 22, int(sx) + 3, spread=1.40, life=0.55, size=4.2,
               dir_lo=1.7, dir_hi=4.6, speed=(160, 520), grav=960)
        sparks(d, t, 6.42, sx, cy + 12, 12, int(sx) + 7, spread=1.05, life=0.45, size=3.2,
               dir_lo=2.0, dir_hi=4.2, speed=(110, 300), grav=880)
        shock(d, t, 6.25, sx, cy, 10, 120, life=0.55, color=(255, 214, 140), w=4.0)
        shock(d, t, 6.30, sx, cy, 8, 190, life=0.85, color=HOT, w=3.0)


# ==================================================================== 사람 상태
def person_state(t, f):
    """v2.3.69 — 자연스러운 포즈 파라미터(편안히 서기 → 양팔 균형 → 낙하 → 스쿼트 충격 → 일어서기)."""
    tens = smoothstep(2.20, 3.40, t)                       # 경고 — 긴장이 커진다
    air = smoothstep(T_SNAP, T_SNAP + 0.20, t) * (1.0 - smoothstep(T_CLAMP - 0.02, T_CLAMP + 0.10, t))
    landed = smoothstep(T_CLAMP - 0.02, T_CLAMP + 0.10, t)
    spike = landed * math.exp(-max(0.0, t - T_CLAMP) / 0.30)          # 충격 스쿼트
    settle = smoothstep(T_CLAMP + 0.35, T_CLAMP + 1.35, t)            # 스쿼트에서 일어남
    safe = smoothstep(8.30, 9.50, t)                                  # 안전 정지 — 숨 고르기
    calm = safe * (1.0 - 0.4 * smoothstep(11.2, 11.9, t))
    flutter = 0.5 + 0.5 * math.sin(2 * math.pi * 7.5 * t)

    if t < 8.4:
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * 0.42 * t - 0.4)
    else:
        breath = 0.5 - 0.5 * math.cos(2 * math.pi * 0.30 * (t - 8.4) - 0.2)
    sway = 2.2 * math.sin(2 * math.pi * 0.23 * t) * (1.0 - 0.5 * air)

    hip_drop = 1.6 * tens * (1.0 - air) + 7.0 * air + 4.0 * landed * (1.0 - settle) + 29.0 * spike
    flt = 9.0 * air
    lean = -1.5 * tens * (1.0 - air) - 3.0 * air + 8.0 * spike
    head = 2.0 * tens - 5.0 * air + 10.0 * spike - 2.0 * calm
    hair = clamp(air * (0.75 + 0.35 * flutter)
                 + 0.25 * tens * (0.5 + 0.5 * math.sin(2 * math.pi * 2.4 * t)))

    def mixp(a, b, k):
        k = clamp(k)
        return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)

    relax = (11.0, 9.0)
    balance_l = (33.0, 102.0 + 4.0 * math.sin(2 * math.pi * 1.7 * t))
    balance_r = (37.0, 108.0 + 4.0 * math.sin(2 * math.pi * 1.7 * t + 0.8))
    fall_l = (54.0, 74.0 + 5.0 * flutter)
    fall_r = (58.0, 78.0 + 5.0 * (1.0 - flutter))
    grip_l = (36.0, 94.0)      # 왼손(화면 왼쪽) — 뒷벽 손잡이를 꽉 잡는다
    brace_r = (28.0, 6.0)      # 오른손(화면 오른쪽) — 아래로 짚어 버틴다

    kw = clamp(tens * (1.0 - air))                    # 경고 균형
    kf = clamp(air)                                   # 낙하
    kc = clamp(max(spike, 0.9 * landed * (1.0 - settle)))   # 충격 흡수
    ks = clamp(safe)                                  # 안전 — 편안히

    arm_l = mixp(relax, balance_l, kw)
    arm_r = mixp(relax, balance_r, kw)
    arm_l = mixp(arm_l, fall_l, kf)
    arm_r = mixp(arm_r, fall_r, kf)
    arm_l = mixp(arm_l, grip_l, kc)
    arm_r = mixp(arm_r, brace_r, kc)
    arm_l = mixp(arm_l, relax, ks)
    arm_r = mixp(arm_r, relax, ks)
    if safe > 0:                                      # 숨 고르며 팔 살짝 흔들림
        arm_l = (arm_l[0] + 2.0 * safe * math.sin(2 * math.pi * 0.3 * t), arm_l[1])
        arm_r = (arm_r[0] + 2.0 * safe * math.sin(2 * math.pi * 0.3 * t + 0.7), arm_r[1])

    return {"breath": breath, "sway": sway, "hip_drop": hip_drop, "float": flt,
            "lean": lean, "head": head, "hair": hair,
            "arm_l": arm_l, "arm_r": arm_r,
            "squat": clamp(spike + 0.8 * landed * (1.0 - settle))}


# ==================================================================== 엘리베이터 프레임
def _elev_frame(bg, t, tl, scene=None):
    """v2.3.69 — 풀블리드 월드(향상된 배경+동적 부품) → 추적 카메라 크롭 → 화면 오버레이(타이틀·유리 HUD·캡슐 자막)."""
    tn = tl.warp(t)                       # 화면 동작은 기준(nominal) 시각으로
    world = bg.copy()
    d = Dr(world)
    f = cab_floor(tn)
    v = cab_speed_ms(tn)
    top = yfloor(f) - CAB_H
    cabbot = top + CAB_H
    cabcy = top + CAB_H * 0.5

    draw_machine_dyn(d, tn, f, v)

    # 안전 정지 — 카 뒤 초록 빛(강하게 · 밝은 배경 위 에메랄드 #10B981)
    safe = smoothstep(8.2, 9.2, tn)
    if safe > 0:
        d.glow(CAB_CX, cabcy, 340, GREEN, int(200 * safe), 12)
        d.glow(CAB_CX, cabcy, 205, (110, 231, 183), int(120 * safe), 8)
        d.rect(CAB_X0 - 18, top - 18, CAB_X1 + 18, cabbot + 18,
               outline=(16, 185, 129, int(225 * safe)), width=5.0, r=24)
        d.rect(CAB_X0 - 24, top - 24, CAB_X1 + 24, cabbot + 24,
               outline=(110, 231, 183, int(120 * safe)), width=2.4, r=28)

    cw_top = CW_TOP15 - (15.0 - f) * FH
    draw_counterweight(d, tn, cw_top, v)
    speed_streaks(d, tn, f, v)
    draw_cables(d, tn, top)

    # 낙하 잔상 — 카가 빠르게 내려갈 때 위로 남는 빛 꼬리
    if v > 3:
        for k in (2, 1):
            off = min(110.0, v * 3.4) * k * 0.46
            a = int(64 / (k + 1))
            d.rect(CAB_X0 + 8, top - off, CAB_X1 - 8, cabbot - off, fill=(255, 206, 140, a), r=14)

    flick = 1.0
    if T_SNAP - 0.7 < tn < T_SNAP + 0.25:
        flick = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(2 * math.pi * 17 * tn))
    draw_cab(d, tn, top, flick)
    st = person_state(tn, f)
    draw_person(d, CAB_CX, cabbot - 16.0, st, 1.50)

    if tn < 2.2:
        txt, col, blink = "15F", (255, 208, 96, 255), True
    elif tn < T_SNAP:
        txt, col = "!", (255, 96, 78, 255)
        blink = math.sin(2 * math.pi * 3.4 * (tn - 2.2)) > -0.25
    elif tn < T_CLAMP:
        txt, col, blink = "%dF" % int(round(clamp(f, 1, 15))), (255, 156, 88, 255), True
    elif tn < 8.2:
        txt, col, blink = "4F", (255, 178, 96, 255), math.sin(2 * math.pi * 5 * tn) > -0.5
    else:
        txt, col, blink = "4F", (120, 244, 184, 255), True
    draw_led(d, CAB_CX, top, tn, txt, col, blink)

    draw_wedges(d, tn, top)
    draw_brake_fx(d, tn)
    if tn >= T_SNAP:
        # 와이어 절단 — 도르래 아래 절단 부위 스파크(절단 클로즈업에서 크게 보인다)
        sparks(d, tn, T_SNAP, CAB_CX, 300.0, 46, 11, spread=1.10, life=0.72, size=4.0,
               dir_lo=0.1, dir_hi=3.0, speed=(220, 620), grav=1200)
        sparks(d, tn, T_SNAP, CAB_CX, 300.0, 20, 23, spread=0.70, life=0.50, size=3.2,
               dir_lo=3.2, dir_hi=6.1, speed=(140, 420), grav=1000)
    if T_CLAMP <= tn < T_CLAMP + 0.5:
        d.glow(CAB_CX, top + CAB_H * 0.60, 250, (255, 200, 120),
               int(80 * math.exp(-(tn - T_CLAMP) * 8.0)), 8)

    # ---------- 월드 기술 태그 (카메라와 함께 움직인다)
    # v2.3.71 — 1컷 '8가닥 와이어'는 오른쪽 HUD 배지(784..1046)와 가로로 완전히 분리:
    #   태그 오른쪽 끝을 CALL_OUT_1_RIGHT(714)에 고정 · 세로는 HUD 아래·카 지붕 위 빈 띠(CALL_OUT_1[1]=320).
    b1 = smoothstep(0.45, 0.95, tn) * (1 - smoothstep(2.05, 2.32, tn))
    w1 = badge_width(d, "8가닥 와이어", "SUSPENSION ROPES", 28)
    c1x, c1y = CALL_OUT_1_RIGHT - w1, CALL_OUT_1[1]
    lx1 = c1x + w1 - 40.0
    draw_world_tag(d, c1x, c1y, "8가닥 와이어", "SUSPENSION ROPES", b1,
                   leader=[(lx1, c1y), (lx1, 296.0), (CAB_CX + 24, 296.0)], size=28)
    b2 = smoothstep(6.42, 6.86, tn) * (1 - smoothstep(8.0, 8.3, tn))
    w2 = badge_width(d, "쐐기 브레이크 작동", "GOVERNOR TRIP · 레일 고정", 28)
    l2x = CALL_OUT_2[0] + w2
    draw_world_tag(d, CALL_OUT_2[0], CALL_OUT_2[1], "쐐기 브레이크 작동", "GOVERNOR TRIP · 레일 고정", b2,
                   leader=[(l2x, 1145.0), (l2x + 46.0, 1145.0), (l2x + 46.0, 1424.0),
                           (RAIL_R[1] - 2, 1424.0)],
                   size=28, accent=ORANGE)

    # ---------- 카메라 (풀블리드 추적)
    cx, cy, z = camera_pose(tn)
    shx, shy = camera_shake(tn)
    cx, cy, z = _cam_clamp(cx + shx, cy + shy, z)
    vw, vh = W / z, H / z
    px_w, px_h = int(round(vw * SS)), int(round(vh * SS))
    x0 = int(round((cx - vw / 2.0) * SS + PAD))
    y0 = int(round((cy - vh / 2.0) * SS + PAD))
    x0 = max(0, min(CW - px_w, x0))
    y0 = max(0, min(CH - px_h, y0))
    out = world.crop((x0, y0, x0 + px_w, y0 + px_h)).resize(
        (CUTAWAY_OUT_W, CUTAWAY_OUT_H), Image.LANCZOS)

    # ---------- 화면 오버레이 (출력 해상도에 직접 그려 또렷 — scale = 1440/1080)
    sd = Dr(out, scale=CUTAWAY_OUT_W / float(W), ox=0.0, oy=0.0)

    # 전체 화면 연출 플래시(카메라와 무관)
    if 2.25 < tn < T_SNAP:
        k = smoothstep(2.25, 2.70, tn) * (1 - smoothstep(3.35, T_SNAP, tn))
        pul = 0.55 + 0.45 * math.sin(2 * math.pi * 3.2 * (tn - 2.25))
        sd.rect(0, 0, W, H, fill=(220, 44, 36, int(28 * k * pul)))
    if T_SNAP <= tn < T_CLAMP:
        k = smoothstep(T_SNAP, T_SNAP + 0.35, tn)
        sd.rect(0, 0, W, H, fill=(8, 14, 30, int(26 * k)))
    fl = smoothstep(6.23, 6.252, tn) * (1 - smoothstep(6.265, 6.40, tn))
    if fl > 0:
        sd.rect(0, 0, W, H, fill=(255, 252, 240, int(90 * fl)))
    if tn > 8.4:
        k = smoothstep(8.4, 9.6, tn)
        sd.rect(0, 0, W, H, fill=(255, 214, 160, int(14 * k)))

    draw_scrims(sd)
    draw_top_title(sd, scene, tn)
    draw_glass_hud(sd, tn, f, v)
    draw_subs(sd, t, tl, scene)
    draw_progress(sd, t, tl)
    return out


# ==================================================================== 소리 (0원 합성 SFX · numpy 필터)
def _fft_filter(x, sr, kind="band", lo=100.0, hi=None, order=3, zero_phase=False):
    """numpy 만으로 만드는 버터워스 크기 응답 필터(FFT · scipy 불필요 · 위상 0)."""
    x = np.asarray(x, dtype=np.float64)
    n = len(x)
    if n < 4:
        return x.copy()
    f = np.fft.rfftfreq(n, 1.0 / float(sr))
    fs = np.maximum(f, 1e-6)
    if kind == "high":
        mag = 1.0 / np.sqrt(1.0 + (float(lo) / fs) ** (2.0 * order))
    elif kind == "low":
        mag = 1.0 / np.sqrt(1.0 + (fs / float(lo)) ** (2.0 * order))
    else:
        mag = 1.0 / np.sqrt((1.0 + (float(lo) / fs) ** (2.0 * order))
                            * (1.0 + (fs / float(hi)) ** (2.0 * order)))
    if zero_phase:
        mag = mag ** 2
    return np.fft.irfft(np.fft.rfft(x) * mag, n)


def _sweep_tone(t, sr, f0, f1, t0, t1, envelope, amp=1.0):
    """t0~t1 사이 주파수 스윕 (위상 누적)."""
    n = len(t)
    f = np.full(n, float(f0), dtype=float)
    m = (t >= t0) & (t <= t1)
    if t1 > t0:
        f[m] = f0 * (f1 / f0) ** ((t[m] - t0) / (t1 - t0))
    f[t > t1] = f1
    ph = 2 * np.pi * np.cumsum(f) / sr
    return amp * np.sin(ph) * envelope


def _elev_sfx(sr=DEFAULT_SR):
    """엘리베이터 12초 기준 타임라인 SFX(순수 합성 · 0원) → (N,2) float.

    승인된 데모(`elev_demo/audio.py`)의 소리를 그대로 옮기되, scipy 대신 numpy FFT 필터를 씁니다.
    DC 제거 → 85Hz 4차 하이패스 → 피크 0.62(-4.1 dBFS) → 소프트 리미트 → 스테레오.
    """
    dur = 12.0
    n = int(round(sr * dur))
    t = np.arange(n) / float(sr)
    rng = np.random.default_rng(20261228)

    def smooth_env(t0, atk, dec):
        e = np.zeros(n)
        i0 = int(max(0, t0 * sr))
        i1 = int(min(n, (t0 + atk + dec * 5) * sr))
        if i1 <= i0:
            return e
        tt = t[i0:i1] - t0
        a = np.clip(tt / max(atk, 1e-4), 0, 1) ** 0.6
        d = np.exp(-np.clip(tt - atk, 0, None) / max(dec, 1e-4))
        e[i0:i1] = a * d
        return e

    def band_noise(lo, hi, order=4, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "band", lo, hi, order, zero_phase=False)

    def lp_noise(hi, order=3, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "low", hi, None, order, zero_phase=False)

    def hp_noise(lo, order=3, white=None):
        w = rng.normal(0, 1, n) if white is None else white
        return _fft_filter(w, sr, "high", lo, None, order, zero_phase=False)

    def tone(f, envelope, amp=1.0, phase=0.0):
        return amp * np.sin(2 * np.pi * f * t + phase) * envelope

    mix = np.zeros(n)

    # ── 1. 실내 정숙음 (전 구간, 아주 작게)
    amb = (0.020 * np.sin(2 * np.pi * 100 * t)
           + 0.011 * np.sin(2 * np.pi * 150 * t + 1.1)
           + 0.007 * np.sin(2 * np.pi * 250 * t + 2.0))
    amb *= 0.85 + 0.15 * np.sin(2 * np.pi * 0.13 * t)
    amb *= np.clip((1 - smooth_env(4.2, 0.01, 0.35) * 0.55), 0, 1)   # 급강하 중 살짝 눌림
    amb *= np.clip(smooth_env(0.0, 0.4, 40.0), 0, 1)
    amb *= np.clip(1 - smooth_env(10.9, 0.02, 0.30), 0, 1)
    mix += amb * 2.4
    mix += 0.032 * band_noise(120, 620) * np.clip(smooth_env(0.0, 0.6, 30.0), 0, 1)

    # ── 2. 모터 험 (탑승~이상징후)
    hum_env = np.clip(smooth_env(0.0, 0.5, 12.0), 0, 1) * np.clip(1 - smooth_env(3.42, 0.02, 0.10), 0, 1)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 6.2 * t)
    for f, a in ((200, 0.082), (300, 0.050), (400, 0.030), (600, 0.014)):
        mix += tone(f * 1.0, hum_env * vib, a)

    # ── 3. 미세 크리크 (탑승 중)
    for t0, amp in ((1.15, 0.085), (1.92, 0.070)):
        e = smooth_env(t0, 0.02, 0.07)
        nz = band_noise(300, 900)
        mix += amp * nz * e * 0.55
        mix += 0.040 * tone(430, e) + 0.028 * tone(645, e)

    # ── 4. 장력 라이저 (2.25 ~ 3.50)
    rz = np.clip((t - 2.25) / (3.50 - 2.25), 0, 1)
    rz_env = (rz ** 1.7) * np.clip(1 - np.clip((t - 3.48) / 0.03, 0, 1), 0, 1)
    riser = band_noise(280, 1500, 3)
    mix += 0.155 * riser * rz_env
    mix += 0.058 * _sweep_tone(t, sr, 300, 900, 2.25, 3.5, rz_env)
    creak_w = np.sign(np.sin(2 * np.pi * 92 * t)) * 0.5 + rng.normal(0, 0.4, n)
    creak = band_noise(180, 900, 3, white=creak_w)
    mix += 0.048 * creak * rz_env * (0.6 + 0.4 * np.sin(2 * np.pi * 3.1 * t))

    # ── 5. 와이어 절단 (3.50)
    e = smooth_env(3.50, 0.0015, 0.11)
    mix += 0.55 * hp_noise(1100) * e * 0.7
    mix += 0.30 * band_noise(2200, 9000) * e * 0.5
    # 금속 트왕
    for f, a, d in ((640, 0.16, 0.24), (985, 0.12, 0.20), (1490, 0.09, 0.16),
                    (2230, 0.06, 0.12), (3120, 0.04, 0.09)):
        mix += tone(f, smooth_env(3.502, 0.002, d), a)
    # 몸통 타격
    mix += _sweep_tone(t, sr, 150, 82, 3.50, 3.57, smooth_env(3.505, 0.004, 0.09), 0.28)

    # ── 6. 케이블 채찍 (3.55~3.9)
    mix += _sweep_tone(t, sr, 1500, 260, 3.56, 3.86, smooth_env(3.56, 0.01, 0.09), 0.075)

    # ── 7. 추락 와우 (3.56 ~ 6.23)
    fw = np.clip((t - 3.56) / 1.2, 0, 1)
    fw_env = (np.clip((t - 3.56) / 0.25, 0, 1) ** 0.7
              * np.clip(1 - np.clip((t - 6.20) / 0.06, 0, 1), 0, 1))
    whoosh_n = band_noise(200, 2400, 2)
    mix += 0.36 * whoosh_n * fw_env * (0.45 + 0.55 * fw)
    mix += 0.070 * hp_noise(3000) * fw_env * (0.3 + 0.7 * fw)
    # 저역 럼블 (속도에 따라 커짐)
    rum = 0.048 * np.sin(2 * np.pi * 92 * t) + 0.034 * np.sin(2 * np.pi * 124 * t + 0.8)
    rum *= fw_env * (0.5 + 0.5 * fw) * (0.85 + 0.15 * np.sin(2 * np.pi * 9.0 * t))
    mix += rum
    # 하강 톤
    mix += 0.085 * _sweep_tone(t, sr, 560, 120, 3.6, 6.2, fw_env ** 0.8)

    # ── 8. 브레이크 스크리치 (6.13 ~ 6.26)
    sc = np.clip((t - 6.13) / 0.05, 0, 1) * np.clip(1 - np.clip((t - 6.245) / 0.02, 0, 1), 0, 1)
    flut = 0.55 + 0.45 * np.sin(2 * np.pi * 46 * (t - 6.13))
    mix += 0.095 * band_noise(1650, 2100, 4) * sc * flut
    mix += 0.070 * band_noise(2500, 3200, 4) * sc * flut

    # ── 9. 클램프 "콱" (6.24)
    mix += _sweep_tone(t, sr, 120, 70, 6.24, 6.44, smooth_env(6.242, 0.004, 0.13), 0.55)
    mix += 0.42 * hp_noise(1400) * smooth_env(6.242, 0.002, 0.05) * 0.6
    for f, a, d in ((415, 0.16, 0.35), (690, 0.13, 0.30), (1130, 0.10, 0.24),
                    (1770, 0.07, 0.18), (2640, 0.045, 0.12)):
        mix += tone(f, smooth_env(6.245, 0.003, d), a)
    # 금속 신음
    mix += 0.055 * tone(118, smooth_env(6.26, 0.02, 0.45)) * (0.9 + 0.1 * np.sin(2 * np.pi * 4 * t))
    # 서보 감속
    mix += 0.045 * _sweep_tone(t, sr, 640, 460, 6.30, 7.10, smooth_env(6.30, 0.04, 0.35))
    # 리바운드 두 번
    mix += _sweep_tone(t, sr, 110, 78, 6.73, 6.86, smooth_env(6.735, 0.004, 0.08), 0.22)
    mix += 0.09 * tone(880, smooth_env(6.74, 0.003, 0.10))
    mix += _sweep_tone(t, sr, 104, 76, 7.02, 7.14, smooth_env(7.025, 0.004, 0.07), 0.13)
    mix += 0.05 * tone(760, smooth_env(7.03, 0.003, 0.08))

    # ── 10. 안전 차임 (8.30)
    for f, a, d, t0 in ((659.3, 0.150, 0.95, 8.30), (987.8, 0.095, 0.80, 8.30),
                        (1318.5, 0.050, 0.55, 8.30), (659.3, 0.070, 0.70, 8.62)):
        mix += tone(f, smooth_env(t0, 0.012, d), a)

    # ── 11. 안도 한숨 (8.6 ~ 9.9)
    br = smooth_env(8.62, 0.28, 0.55)
    breath = band_noise(220, 1100, 3)
    mix += 0.080 * breath * br * (0.75 + 0.25 * np.sin(2 * np.pi * 2.2 * (t - 8.6)))

    # ── 마무리 페이드아웃
    fade = np.clip((dur - t) / 0.55, 0, 1) ** 1.4
    mix *= fade
    mix *= np.clip(t / 0.02, 0, 1)

    # ── 후처리: DC 제거 -> 85Hz 4차 하이패스(영위상) -> 피크 리미트
    mix -= mix.mean()
    mix = _fft_filter(mix, sr, "high", SFX_HP_HZ, None, 4, zero_phase=True)
    peak = float(np.max(np.abs(mix))) or 1.0
    mix = mix / peak * PEAK_TARGET
    # 부드러운 리미팅 (혹시 남은 피크)
    mix = np.tanh(mix * 1.02) / np.tanh(1.02)
    mix *= PEAK_TARGET / max(float(np.max(np.abs(mix))), 1e-9)

    # 스테레오: 본체는 모노, 아주 미세한 폭(0.4ms)
    dd = int(0.0004 * sr)
    R = mix.copy()
    if dd > 0:
        R[dd:] = 0.86 * mix[dd:] + 0.14 * mix[:-dd]
    return np.stack([mix, R], axis=1)


def synth_sfx(scene, sr=DEFAULT_SR):
    """장면의 기준 타임라인 SFX → (N,2) float. 장면에 'sfx' 가 없으면 빈 무음."""
    fn = (scene or {}).get("sfx")
    if callable(fn):
        out = np.asarray(fn(int(sr)), dtype=np.float64)
        if out.ndim == 1:
            out = np.stack([out, out], axis=1)
        return out
    n = int(round(float((scene or {}).get("nominal") or 12.0) * sr))
    return np.zeros((n, 2), dtype=np.float64)


def warp_audio(audio, tl, sr=DEFAULT_SR):
    """기준 타임라인 소리 → actual 타임라인 길이로 비트별 리샘플(장면과 소리 싱크 유지)."""
    a = np.asarray(audio, dtype=np.float64)
    if a.ndim == 1:
        a = np.stack([a, a], axis=1)
    n = int(round(tl.total * sr))
    ch = a.shape[1]
    out = np.zeros((n, ch), dtype=np.float64)
    for i in range(tl.beats):
        n0 = int(round(tl.nominal_edges[i] * sr))
        n1 = int(round(tl.nominal_edges[i + 1] * sr))
        a0 = int(round(tl.actual_edges[i] * sr))
        a1 = min(n, int(round(tl.actual_edges[i + 1] * sr)))
        seg = a[max(0, n0):min(len(a), n1)]
        if len(seg) < 2 or a1 <= a0:
            continue
        src = np.linspace(0.0, float(len(seg) - 1), max(1, a1 - a0))
        for c in range(ch):
            out[a0:a1, c] = np.interp(src, np.arange(len(seg)), seg[:, c])
    return out


def load_voice_wav(path, sr=DEFAULT_SR):
    """WAV(16bit 권장) → 모노 float 배열(sr 로 리샘플)."""
    with wave.open(path, "rb") as w:
        ch = w.getnchannels()
        sw = w.getsampwidth()
        fr = w.getframerate()
        nf = w.getnframes()
        raw = w.readframes(nf)
    if sw == 2:
        a = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    elif sw == 1:
        a = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
    elif sw == 4:
        a = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError("unsupported wav sample width %s" % sw)
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    if fr != sr and len(a) > 1:
        idx = np.linspace(0.0, float(len(a) - 1), int(round(len(a) * float(sr) / fr)))
        a = np.interp(idx, np.arange(len(a)), a)
    return a


def place_voice(tl, voices, sr=DEFAULT_SR, lead=NARR_LEAD, first_lead=NARR_FIRST_LEAD):
    """비트별 성우 음성 → actual 타임라인 전체 길이의 모노 배열(비트 시작 + lead 초에 배치)."""
    n = int(round(tl.total * sr))
    out = np.zeros(n, dtype=np.float64)
    offs = voice_offsets(tl, lead=lead, first_lead=first_lead)
    for i, v in enumerate(voices or []):
        if v is None or i >= len(offs):
            continue
        a = int(round(offs[i] * sr))
        if a >= n:
            continue
        vv = np.asarray(v, dtype=np.float64)
        b = min(n, a + len(vv))
        out[a:b] += vv[:b - a]
    return out


def _db(x):
    return 20.0 * math.log10(max(float(x), 1e-12))


def audio_stats(stereo, sr=DEFAULT_SR):
    """피크 · RMS · DC · 80Hz 아래 에너지 비율 · 클리핑 개수."""
    x = np.asarray(stereo, dtype=np.float64)
    if x.ndim == 1:
        x = x[:, None]
    mono = x.mean(axis=1)
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    rms = float(np.sqrt(np.mean(mono ** 2))) if len(mono) else 0.0
    dc = float(mono.mean()) if len(mono) else 0.0
    lf = 0.0
    if len(mono) > 16:
        P = np.abs(np.fft.rfft(mono)) ** 2
        f = np.fft.rfftfreq(len(mono), 1.0 / float(sr))
        tot = float(P.sum()) or 1e-12
        lf = float(P[f < 80.0].sum() / tot)
    clipped = int(np.sum(np.abs(x) >= 0.999))
    return {"peak": round(peak, 5), "peakDbfs": round(_db(peak), 2),
            "rmsDbfs": round(_db(rms), 2), "dc": round(dc, 8),
            "lf80Ratio": round(lf, 6), "clipped": clipped,
            "seconds": round(len(mono) / float(sr), 3), "sr": int(sr)}


def mix_voice_sfx(sfx, voice, sr=DEFAULT_SR, sfx_gain=SFX_UNDER_GAIN, voice_rms=VOICE_RMS_TARGET,
                  duck=VOICE_DUCK, peak_target=PEAK_TARGET, hp_sfx=SFX_HP_HZ):
    """성우 + 85Hz 하이패스 SFX → 클리핑 0 · DC 0 믹스. 반환 (mix(N,2), stats)."""
    sfx = np.asarray(sfx, dtype=np.float64)
    if sfx.ndim == 1:
        sfx = np.stack([sfx, sfx], axis=1)
    n = sfx.shape[0]
    v = np.asarray(voice, dtype=np.float64)
    if v.ndim > 1:
        v = v.mean(axis=1)
    if len(v) < n:
        v = np.pad(v, (0, n - len(v)))
    elif len(v) > n:
        v = v[:n]
    # 음성: 활성 구간 RMS 정규화
    vmax = float(np.max(np.abs(v))) if len(v) else 0.0
    if vmax > 1e-9:
        act = v[np.abs(v) > 0.05 * vmax]
        cur = float(np.sqrt(np.mean(act ** 2))) if len(act) else 0.0
        if cur > 1e-9:
            v = v * (float(voice_rms) / cur)
    # 말하는 동안의 음성 활동 엔벨로프(40ms 이동평균) → SFX 더킹
    w = max(1, int(sr * 0.04))
    env = np.convolve(np.abs(v), np.ones(w) / w, mode="same") if len(v) else np.zeros(n)
    top = float(env.max()) if len(env) else 0.0
    if top > 1e-9:
        env = np.clip(env / top, 0.0, 1.0)
    # SFX 다시 85Hz 하이패스(>=85Hz) + 더킹 + 낮은 게인
    sfx2 = np.empty_like(sfx)
    for c in range(sfx.shape[1]):
        sfx2[:, c] = _fft_filter(sfx[:, c], sr, "high", float(hp_sfx), None, 4, zero_phase=True)
    sfx2 *= float(sfx_gain) * (1.0 - float(duck) * env)[:, None]
    mix = sfx2 + v[:, None]
    mix -= mix.mean(axis=0, keepdims=True)                 # DC 제거
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 1e-9:
        mix *= float(peak_target) / peak                  # 최종 피크 0.62(-4.1 dBFS) 로 맞춤 — 클리핑 0
    stats = audio_stats(mix, sr)
    stats["voiceRmsDbfs"] = round(_db(float(np.sqrt(np.mean(v ** 2)))) if len(v) else -120.0, 2)
    stats["sfxBedRmsDbfs"] = audio_stats(sfx2, sr)["rmsDbfs"]
    stats["sfxGain"] = float(sfx_gain)
    stats["duck"] = float(duck)
    stats["highpassHz"] = float(hp_sfx)
    return mix, stats


def write_wav(path, stereo, sr=DEFAULT_SR):
    """(N,2) float → 16bit PCM WAV (48kHz · 클리핑 0)."""
    x = np.asarray(stereo, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    pcm = (np.clip(x, -0.999, 0.999) * 32767.0).astype(np.int16)
    util.ensure_dir(os.path.dirname(os.path.abspath(path)))
    with wave.open(path, "wb") as w:
        w.setnchannels(pcm.shape[1])
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes(pcm.tobytes())
    return path


# ==================================================================== 장면 등록부
SCENES = {}


def register_scene(spec):
    """장면 등록 — spec: {id, label, header, episode, headline, nominal, beats, make_bg, frame, sfx, ...}."""
    if not isinstance(spec, dict):
        raise ValueError("scene spec must be a dict")
    sid = str(spec.get("id") or "").strip().lower()
    if not sid:
        raise ValueError("scene spec.id is required")
    if not callable(spec.get("make_bg")) or not callable(spec.get("frame")):
        raise ValueError("scene spec needs make_bg(scene) and frame(bg, t, tl, scene)")
    spec = dict(spec)
    spec["id"] = sid
    SCENES[sid] = spec
    return spec


def get_scene(scene_id=None):
    """장면 id → spec. 비면 기본 장면, 모르는 id 면 None."""
    sid = str(scene_id or "").strip().lower()
    if not sid:
        return SCENES.get(DEFAULT_SCENE)
    return SCENES.get(sid)


def list_scenes():
    return sorted(SCENES.keys())


def build_bg(scene):
    """장면 배경 그림(한 번 만들어 모든 프레임에서 복사)."""
    return scene["make_bg"](scene)


def render_frame(scene, bg, t, tl=None):
    """actual t 초의 1440×2560 프레임(PIL RGB · v2.3.68 2K). tl 이 없으면 기준 타임라인 그대로."""
    # 장면 frame() 은 SS=3 슈퍼샘플 캔버스에서 1080×1920 좌표로 그린 뒤 1440×2560 으로 내려 준다.
    if tl is None:
        e = nominal_edges(scene)
        tl = Timeline(e, e)
    return scene["frame"](bg, float(t), tl, scene)


# ---------------- 장면 1: 엘리베이터 추락 · 비상브레이크 ----------------
_ELEV_BEATS = [
    {"id": "board", "start": 0.0, "end": 2.2,
     "sub": ["15층, 8가닥 와이어에", "매달린 엘리베이터"],
     "hl": ["8가닥 와이어"],
     "say": "15층, 여덟 가닥 와이어에 매달린 엘리베이터.",
     "sub_pad": (0.20, 0.04)},
    {"id": "warn", "start": 2.2, "end": 3.5,
     "sub": ["갑자기 케이블이 흔들리고,", "경고등이 켜집니다"],
     "hl": ["케이블", "경고등"],
     "say": "갑자기 케이블이 흔들리고, 경고등이 켜집니다.",
     "sub_pad": (0.04, 0.04)},
    {"id": "snap", "start": 3.5, "end": 6.2,
     "sub": ["와이어가 끊어지며,", "순식간에 추락합니다!"],
     "hl": ["끊어지며", "추락"],
     "say": "와이어가 끊어지며, 순식간에 추락합니다!",
     "sub_pad": (0.04, 0.04)},
    {"id": "catch", "start": 6.2, "end": 8.2,
     "sub": ["바로 그때, 조속기와", "쐐기 브레이크가 레일을 콱 잡습니다!"],
     "hl": ["조속기", "쐐기 브레이크"],
     "say": "바로 그때, 조속기와 쐐기 브레이크가 레일을 콱 잡습니다!",
     "sub_pad": (0.04, 0.04)},
    {"id": "safe", "start": 8.2, "end": 12.0,
     "sub": ["8가닥이 다 끊겨도,", "이렇게 안전하게 멈춥니다."],
     "hl": ["8가닥", "안전하게"],
     "say": "여덟 가닥이 다 끊겨도, 이렇게 안전하게 멈춥니다.",
     "sub_pad": (0.04, 0.16)},
]

ELEVATOR_SCENE = register_scene({
    "id": "elevator_safety_drop",
    "label": "엘리베이터 추락 · 비상브레이크",
    "header": "승강기 안전 원리",
    "episode": "EP. 01",
    "headline": "케이블이 끊어진 순간",
    "headlineEmphasis": "끊어진 순간",
    "nominal": 12.0,
    "beats": _ELEV_BEATS,
    "make_bg": _elev_bg,
    "frame": _elev_frame,
    "sfx": _elev_sfx,
    "default_title": "8가닥 와이어가 다 끊겨도 엘리베이터는 왜 멈출까? #Shorts",
    "default_description": (
        "진짜 이유는 아래 본편에서 — 승강기 안전장치의 전체 원리는 채널 본편 영상에서 이어서 확인하실 수 있습니다.\n"
        "15층 엘리베이터가 추락하는 순간, 8가닥 와이어가 모두 끊겨도 승객을 살리는 장치는 따로 있습니다.\n"
        "조속기가 과속을 감지해 레일을 움켜쥐는 '쐐기 브레이크'의 원리를 9:16 단면도 애니메이션으로 그렸습니다.\n\n"
        "구독과 좋아요는 더 좋은 원리 영상을 만드는 데 큰 힘이 됩니다.\n"
        "#Shorts #엘리베이터 #승강기 #안전장치 #원리\n\n" + AI_DISCLOSURE
    ),
    "tags": ["엘리베이터", "승강기", "비상브레이크", "조속기", "쐐기 브레이크", "안전장치",
             "원리", "알고보면", "Shorts"],
})


# ==================================================================== 영상 렌더
def with_ai_disclosure(desc):
    """v2.3.68 — 설명란 끝에 AI 합성 표시 문구를 기본으로 붙인다(이미 있으면 그대로).

    유튜브 가이드(변형/합성 콘텐츠 표시) + youtube_upload.validate_metadata 의
    '설명란에 AI 그림·합성 사실 표시가 없습니다' 경고를 없앤다.
    """
    d = str(desc or "").strip()
    if AI_DISCLOSURE in d or "AI 합성 음성" in d:
        return d
    if not d:
        return AI_DISCLOSURE
    return d + "\n\n" + AI_DISCLOSURE


def _no_window_kwargs():
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000      # CREATE_NO_WINDOW
    return kw


def render_video(scene, bg, tl, mp4_path, wav_path, ffmpeg, fps=FPS, crf=CRF, preset=PRESET,
                 total_seconds=None, log=None, tune=TUNE, sharpen=UNSHARP, hook=None):
    """프레임을 ffmpeg 파이프로 흘려 1440×2560(2K) @ fps · AAC wav 포함 mp4 로 굽는다.

    v2.3.69 — CRF 14 · preset slow · tune animation · High@5.1 · bt709 · unsharp 3:3:0.55 · yuv420p.
    v2.3.74 — hook(dict) 이 있으면 마지막 hook['sec'] 초에 엔딩 훅 오버레이(0원 · 길이 증가 0)를 합성한다.
              1080×1920 좌표계로 그린 8단계 레이어를 2K 로 키워 프레임마다 alpha_composite.
    """
    log = log or (lambda *_: None)
    total = float(total_seconds if total_seconds is not None else tl.total)
    nframes = max(1, int(round(total * fps)))
    # v2.3.74 — 엔딩 훅 단계 레이어(프레임당 합성용)
    _hk_layers, _hk_start, _hk_fps = [], total, int(shorts_hook_mod.SEQ_FPS)
    if isinstance(hook, dict) and hook.get("enabled", True):
        try:
            _hsec = float(hook.get("sec") or shorts_hook_mod.HOOK_SEC)
            _hsec = max(shorts_hook_mod.HOOK_SEC_MIN, min(shorts_hook_mod.HOOK_SEC_MAX, _hsec))
            _hsec = min(_hsec, total)
            _hk_start = max(0.0, total - _hsec)
            _hk_fps = int(hook.get("fps") or shorts_hook_mod.SEQ_FPS)
            for k in range(int(shorts_hook_mod.PHASES)):
                layer, _inf = shorts_hook_mod.make_layer(
                    "cutaway", phase=k, line=hook.get("line"), cta=hook.get("ctaText"))
                if layer.size != (CUTAWAY_OUT_W, CUTAWAY_OUT_H):
                    layer = layer.resize((CUTAWAY_OUT_W, CUTAWAY_OUT_H), Image.LANCZOS)
                _hk_layers.append(layer)
        except Exception as ex:
            log("엔딩 훅 레이어를 만들지 못해 건너뜁니다: %s" % str(ex)[:100])
            _hk_layers = []
    util.ensure_dir(os.path.dirname(os.path.abspath(mp4_path)))
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (CUTAWAY_OUT_W, CUTAWAY_OUT_H),
        "-r", str(fps),
        "-i", "-",
        "-i", wav_path,
        "-vf", str(sharpen),
        "-c:v", "libx264", "-preset", str(preset), "-tune", str(tune), "-crf", str(crf),
        "-pix_fmt", "yuv420p", "-profile:v", "high", "-level", str(X264_LEVEL),
        "-g", str(int(fps) * 2), "-bf", "2",
    ] + list(COLOR_TAGS) + [
        "-c:a", "aac", "-b:a", AUDIO_BITRATE, "-ar", str(DEFAULT_SR),
        "-shortest", "-movflags", "+faststart", mp4_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, **_no_window_kwargs())
    last_pct = -1
    try:
        for i in range(nframes):
            t = i / float(fps)
            im = render_frame(scene, bg, t, tl)
            if im.size != (CUTAWAY_OUT_W, CUTAWAY_OUT_H):
                im = im.resize((CUTAWAY_OUT_W, CUTAWAY_OUT_H), Image.LANCZOS)
            if _hk_layers and t >= _hk_start - 1e-6:
                im = shorts_hook_mod.composite(im, _hk_layers, t - _hk_start, fps=_hk_fps)
            if im.mode != "RGB":
                im = im.convert("RGB")
            proc.stdin.write(im.tobytes())
            pct = int(100 * (i + 1) / nframes)
            if pct >= last_pct + 20 or i == nframes - 1:
                last_pct = pct
                log("그리는 중 %d%% (%d/%d 프레임)" % (pct, i + 1, nframes))
        proc.stdin.close()
    except Exception:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.kill()
        except Exception:
            pass
        raise
    err = ""
    if proc.stderr:
        try:
            err = proc.stderr.read().decode("utf-8", "replace")
        finally:
            try:
                proc.stderr.close()
            except Exception:
                pass
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg 실패(rc=%s): %s" % (rc, err.strip()[:300]))
    size = os.path.getsize(mp4_path) if os.path.isfile(mp4_path) else 0
    secs = round(nframes / float(fps), 3)
    kbps = round((size * 8.0 / 1000.0 / secs), 1) if secs > 0 else 0.0
    return {"frames": nframes, "seconds": secs, "bytes": size,
            "bitrateKbps": kbps,
            "width": CUTAWAY_OUT_W, "height": CUTAWAY_OUT_H, "fps": fps, "crf": str(crf),
            "preset": str(preset), "tune": str(tune), "level": str(X264_LEVEL),
            "pixFmt": "yuv420p", "sharpen": str(sharpen), "grain": bool(GRAIN),
            "supersample": int(SS), "colorspace": "bt709"}


def make_contact_sheet(scene, bg, tl, out_jpg, times=None, tile=(360, 640), cols=3, quality=85):
    """대표 6컷 콘택트시트(3×2) — 검수·미리보기용."""
    total = tl.total
    if times is None:
        times = [total * f for f in SHEET_FRACTIONS]
    ims = [render_frame(scene, bg, min(max(0.0, float(t)), max(0.0, total - 1e-3)), tl)
           for t in times]
    rows = int(math.ceil(len(ims) / float(cols)))
    sheet = Image.new("RGB", (tile[0] * cols, tile[1] * rows), (20, 24, 32))
    for i, im in enumerate(ims):
        th = im.resize(tile, Image.LANCZOS)
        sheet.paste(th, ((i % cols) * tile[0], (i // cols) * tile[1]))
    util.ensure_dir(os.path.dirname(os.path.abspath(out_jpg)))
    sheet.save(out_jpg, quality=int(quality))
    return {"path": out_jpg, "times": [round(float(t), 3) for t in times],
            "width": sheet.width, "height": sheet.height, "bytes": os.path.getsize(out_jpg)}


# ==================================================================== 원격 명령 (cutaway_shorts)
def _version():
    try:
        from . import version as v
        return str(getattr(v, "VERSION", "") or "")
    except Exception:
        return ""


def now_text():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _safe_name(s):
    return re.sub(r"[^0-9A-Za-z가-힣_.-]+", "_", str(s or "").strip())[:90] or "cutaway"


def _fail(code, message, key=""):
    msg = str(message or code)
    return {"ok": False, "code": code, "error": msg, "message": msg, "batchId": key, "topics": []}


def validate(cmd):
    """cutaway_shorts 명령 검증 → {ok, code, error, scene, action, publishMode, publishAt}."""
    cmd = cmd if isinstance(cmd, dict) else {}
    if str(cmd.get("kind") or "").strip().lower() != KIND:
        return {"ok": False, "code": "wrong_kind", "error": "wrong_kind — cutaway_shorts 명령이 아닙니다"}
    sid = str(cmd.get("scene") or DEFAULT_SCENE).strip().lower()
    if not get_scene(sid):
        return {"ok": False, "code": "unknown_scene",
                "error": "unknown_scene — '%s' 장면이 없습니다 (가능: %s)"
                         % (sid[:40], ", ".join(list_scenes()))}
    pm = str(cmd.get("publishMode") or "").strip().lower() or "youtube_unlisted"
    if pm in ("local", "none", "로컬", "저장만"):
        action = "local"
    else:
        try:
            from . import remote_upload as ru
            action = ru.publish_action(pm)
        except Exception:
            action = {"youtube_unlisted": "unlisted", "unlisted": "unlisted", "public": "public",
                      "youtube_public": "public", "youtube_schedule": "scheduled",
                      "scheduled": "scheduled"}.get(pm, "")
    if not action:
        return {"ok": False, "code": "unsupported_publish_mode",
                "error": "unsupported_publish_mode — publishMode 는 youtube_unlisted · "
                         "youtube_schedule · public · local 중 하나여야 합니다 (받은 값: %s)" % (pm or "없음")}
    if action != "local" and cmd.get("upload") is not True:
        return {"ok": False, "code": "upload_not_allowed",
                "error": "upload_not_allowed — 업로드는 upload:true 를 명시해야 실행합니다 (안전 가드). "
                         "로컬 파일만 만들려면 publishMode: local"}
    publish_at = str(cmd.get("publishAt") or "").strip()[:40]
    if action == "scheduled" and not publish_at:
        return {"ok": False, "code": "publish_at_missing",
                "error": "publish_at_missing — youtube_schedule 은 publishAt(예약 시각)이 필요합니다"}
    return {"ok": True, "code": "", "error": "", "scene": sid, "action": action,
            "publishMode": pm, "publishAt": publish_at}


def ledger_path(base=None):
    return os.path.join(base or getattr(util, "BASE", os.getcwd()), LEDGER_FILE)


def load_ledger(path=None):
    d = util.read_json(path or ledger_path(), {})
    return d if isinstance(d, dict) else {}


def record_ledger(key, entry, path=None):
    p = path or ledger_path()
    d = load_ledger(p)
    d[str(key)] = entry
    try:
        util.write_json(p, d)
    except Exception:
        pass
    return d


def report_markdown(rep):
    r = rep if isinstance(rep, dict) else {}
    tl = r.get("timeline") or {}
    au = r.get("audio") or {}
    up = r.get("upload") or {}
    L = ["# 🎬 컷어웨이 쇼츠 — %s" % str(r.get("title") or r.get("id") or ""), "",
         "- 만든 때: %s · 버전 v%s · **추가 유료 비용 0원**" % (r.get("created") or "", r.get("version") or ""),
         "- 장면: `%s` (%s)" % (r.get("scene") or "", r.get("sceneLabel") or ""),
         "- 화면: %d×%d @ %sfps · %.2f초 (2K 9:16 · 3배 슈퍼샘플 → LANCZOS · 가로 자르기 0)" % (
             int(r.get("width") or CUTAWAY_OUT_W), int(r.get("height") or CUTAWAY_OUT_H),
             r.get("fps") or FPS, float(r.get("duration") or 0)),
         "- 화질: CRF %s · preset %s · tune %s · High@%s · %s · 비트레이트 %s kbps · %s bytes" % (
             (r.get("video") or {}).get("crf") or CRF,
             (r.get("video") or {}).get("preset") or PRESET,
             (r.get("video") or {}).get("tune") or TUNE,
             (r.get("video") or {}).get("level") or X264_LEVEL,
             (r.get("video") or {}).get("sharpen") or UNSHARP,
             (r.get("video") or {}).get("bitrateKbps") or "-",
             (r.get("video") or {}).get("bytes") or 0),
         "- 구도: 풀블리드 9:16(여백 0 · 승강로 단면 90~100%%) · 비트 타임라인 추적 카메라(팬·줌 5샷 · v2.3.70 슬림 줌) · "
         "상단 타이틀 %dpx(2톤 · Pretendard ExtraBold) · 유리 HUD %d×%d(속도·층·상태) · 하단 안전 캡슐 자막 %dpx(아래끝 %s · 핵심어 골드 강조) · 진행바" % (
             int(TITLE_PX), int(HUD_BADGE_W), int(HUD_BADGE_H), int(SUB_SIZE),
             int((r.get("layout") or {}).get("subtitleSafeBottom") or SUB_BOTTOM)),
         "- 배경: 밝은 건축·공학 단면도 팔레트(승강로 #E5EAF2~#D5DDE9 · 콘크리트 벽 #BCC6D6~#C9D2DF · 건축선 #24324A · 스틸 레일 #7A899E~#A0AEC0 · 카 크림 #FFF9EC / 프레임 #2B3B55) · "
         "치수 눈금 · 그라데이션 셰이딩 · 글씨체 Pretendard Bold/ExtraBold(OFL 1.1 번들)",
         "- 성우: %s (%s) · 무료 Gemini TTS 풀(free_only) · 유료 API 0회" % (
             r.get("voiceEngine") or "none", r.get("voice") or "-"),
         "- 업로드: %s %s" % (up.get("url") or "(로컬만)", ("(%s)" % up.get("privacy")) if up.get("privacy") else ""),
         "", "## 타임라인 (성우 길이에 맞춘 비트)",
         "- 기준: %s → 실제: %s (%.2f초)" % (
             [round(x, 2) for x in (tl.get("nominalEdges") or [])],
             [round(x, 2) for x in (tl.get("actualEdges") or [])], float(tl.get("total") or 0)), ""]
    for b in (r.get("beats") or []):
        L.append("- **%s** %.2f–%.2f초 · 음성 %s초 · %s" % (
            b.get("id"), float(b.get("start") or 0), float(b.get("end") or 0),
            b.get("voiceSeconds"), str(b.get("say") or "")))
    L += ["", "## 소리 (실측)",
          "- 피크 %.2f dBFS · RMS %.2f dBFS · DC %s · 80Hz 아래 %.3f%% · 클리핑 %s개" % (
              float(au.get("peakDbfs") or 0), float(au.get("rmsDbfs") or 0), au.get("dc"),
              100.0 * float(au.get("lf80Ratio") or 0), au.get("clipped")),
          "- SFX: 85Hz 4차 하이패스 · 성우 아래 %.2f 게인 · 더킹 %.2f" % (
              float(au.get("sfxGain") or 0), float(au.get("duck") or 0)),
          "", "## 로그"] + ["- %s" % x for x in (r.get("logs") or [])[-30:]]
    return "\n".join(L) + "\n"


def _json_bytes(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def push_preview(rep, files, settings=None, log=None):
    """보고서·콘택트시트 → cmd 브랜치 sync/history_previews/<id>_cutaway/ 로 올린다."""
    out = {"ok": False, "folder": "", "commit": "", "error": "", "files": []}
    try:
        from . import share as share_mod
        folder = "%s/%s_cutaway" % (GH_PREFIX, share_mod.slug(str(rep.get("id") or ""),
                                                              str(rep.get("id") or "cutaway")))
    except Exception:
        folder = "%s/%s_cutaway" % (GH_PREFIX, _safe_name(rep.get("id") or "cutaway"))
    out["folder"] = folder
    items = []
    for name, data in (files or {}).items():
        if data is None or len(data) > 3 * 1024 * 1024:
            continue
        items.append(("%s/%s" % (folder, name), data))
        out["files"].append(name)
    try:
        from . import share as share_mod
        cfg = share_mod.github_cfg(settings if isinstance(settings, dict) else util.load_settings(),
                                   force=True)
        if not cfg.get("enabled"):
            out["error"] = "깃허브 토큰이 없어 보고를 올리지 못했습니다"
            return out
        res = share_mod.push_github(items, cfg,
                                    message="컷어웨이 쇼츠: %s" % str(rep.get("title") or rep.get("id") or "")[:40],
                                    log=log) or {}
        out["ok"] = bool(res.get("ok"))
        out["commit"] = str(res.get("commit") or "")
        if not out["ok"]:
            out["error"] = str(res.get("error") or "")[:160]
    except Exception as ex:
        out["error"] = str(ex)[:160]
    return out


def _default_synth(text, out_path, voice, settings, ffmpeg, log):
    """무료 Gemini TTS 풀(free_only=True · 0원) — 유료 키·Typecast 호출 0회."""
    from . import gemini_tts
    return gemini_tts.synthesize(text, out_path, settings=settings, ffmpeg=ffmpeg,
                                 log=log, free_only=True, voice=voice)


def run(cmd, settings=None, base=None, ledger_path_=None, synth_fn=None,
        status_fn=None, token_fn=None, token_reader=None, upload_fn=None,
        on_progress=None, log=None, ffmpeg=None, ffprobe=None,
        publish_preview=True, timeline=None, sfx_override=None, render=True,
        render_opts=None, out_dir=None, comment_fn=None):
    """cutaway_shorts 명령 1건 → {ok, code, videoId, shortsId, url, message, batchId, topics, ...}.

    v2.3.74 — comment_fn(video_id, text, token) → dict 을 주면 업로드 직후 첫 댓글을 자동 등록한다
      (commentThreads.insert · 핀 고정은 유튜브 API 미지원 → 실패해도 업로드는 유지하고 초안 파일 보존).
    """
    cmd = cmd if isinstance(cmd, dict) else {}
    logs = []
    log = log or (lambda *_: None)

    def _log(msg):
        s = "%s  %s" % (time.strftime("%H:%M:%S"), msg)
        logs.append(s)
        try:
            log(str(msg))
        except Exception:
            pass

    def _prog(msg):
        try:
            if on_progress:
                on_progress(str(msg))
        except Exception:
            pass
        _log(str(msg))

    v = validate(cmd)
    if not v.get("ok"):
        return _fail(v.get("code") or "invalid", v.get("error") or "잘못된 cutaway_shorts 명령입니다")

    s = settings if isinstance(settings, dict) else (util.load_settings() or {})
    base = base or getattr(util, "BASE", os.getcwd())
    scene = get_scene(v["scene"])
    key = _safe_name(cmd.get("id") or ("%s_%s" % (scene["id"], time.strftime("%Y%m%d_%H%M%S"))))
    dest = out_dir or os.path.join(base, OUT_SUBDIR, key)
    util.ensure_dir(dest)
    action = v["action"]
    force = cmd.get("force") is True
    lp = ledger_path_ or ledger_path(base)

    # 원장 — 같은 명령 id 는 두 번 올리지 않는다 (force 예외)
    if action != "local" and not force:
        old = load_ledger(lp).get(key) or {}
        if old.get("url"):
            msg = "already_done — 이미 컷어웨이 쇼츠를 올렸습니다 (%s). force:true 이면 다시 합니다." % old.get("url")
            _log(msg)
            return {"ok": True, "skipped": True, "code": "already_done", "message": msg,
                    "url": old.get("url") or "", "videoId": old.get("videoId") or "",
                    "batchId": key, "topics": [old.get("url") or msg]}

    if ffmpeg is None or ffprobe is None:
        ffmpeg, ffprobe = util.find_ffmpeg(_log)
    if not ffmpeg:
        return _fail("no_ffmpeg", "no_ffmpeg — ffmpeg 를 찾지 못했습니다", key)

    # ---------------- 채널·OAuth (업로드할 때만)
    channel_ref = str(cmd.get("channelId") or cmd.get("channel_id") or "algobomyeon").strip()
    prof = None
    ch_name = ""
    mode = "health"
    token = ""
    prof_mod = chan_mod = story_mod = None
    if action != "local":
        try:
            from . import channels as chan_mod
            from . import story as story_mod
            prof = chan_mod.resolve(s, channel_ref, profiles=chan_mod.normalize(s))
        except Exception:
            prof = None
        if not prof:
            return _fail("channel_not_found",
                         "channel_not_found — channelId '%s' 에 해당하는 채널 프로필이 없습니다"
                         % channel_ref[:40], key)
        ch_name = str(prof.get("name") or channel_ref or "")
        mode = story_mod.normalize_mode(prof.get("mode") or s.get("mode") or "health")
        ch_arg = "" if prof.get("inherit_mode_tokens") else str(prof.get("id") or "")
        try:
            st = (status_fn(mode, ch_arg) if status_fn else {}) or {}
        except Exception as ex:
            st = {"connected": False, "state": "error", "reason": str(ex)[:120]}
        if not st.get("connected"):
            reason = str(st.get("reason") or "유튜브 연결이 없습니다")[:100]
            code = "oauth_expired" if str(st.get("state") or "") == "expired" else "oauth_missing"
            return _fail(code, "%s — '%s' 유튜브 OAuth 연결을 확인해 주세요 (%s)"
                         % (code, ch_name, reason), key)
        try:
            tok_info = (token_reader(mode, ch_arg) if token_reader else {}) or {}
        except Exception:
            tok_info = {}
        tok_ch = tok_info.get("channel") if isinstance(tok_info, dict) else None
        want_id = str(prof.get("youtube_channel_id") or "").strip()
        got_id = str((tok_ch or {}).get("id") or "").strip() if isinstance(tok_ch, dict) else ""
        if want_id and got_id and want_id != got_id:
            return _fail("oauth_channel_mismatch",
                         "oauth_channel_mismatch — '%s' 토큰이 다른 채널(%s)에 연결돼 있습니다"
                         % (ch_name, str((tok_ch or {}).get("title") or got_id)[:40]), key)
        try:
            token = token_fn(mode, ch_arg) if token_fn else ""
        except Exception as ex:
            return _fail("oauth_token_failed", "oauth_token_failed — '%s' 토큰 갱신 실패: %s"
                         % (ch_name, str(ex)[:110]), key)
        if not token:
            return _fail("oauth_token_failed", "oauth_token_failed — '%s' 액세스 토큰을 받지 못했습니다"
                         % ch_name, key)

    # ---------------- ① 성우 (무료 Gemini TTS · 0원) + 타임라인
    beats = scene.get("beats") or []
    want_voice = (cmd.get("voice") is not False) and (cmd.get("voiceEngine") in (None, "", "gemini", "free", "auto"))
    voice_name = str(cmd.get("geminiVoice") or s.get("geminiVoice") or "Charon").strip() or "Charon"
    try:
        from . import gemini_tts
        if not gemini_tts.is_prebuilt_voice(voice_name):
            _log("Gemini TTS 가 받지 않는 성우 '%s' — 기본 'Charon' 으로" % voice_name)
            voice_name = "Charon"
    except Exception:
        pass
    voices = []
    voice_durs = []
    if timeline is None:
        if want_voice and beats:
            synth = synth_fn or (lambda text, out, voice: _default_synth(text, out, voice, s, ffmpeg, _log))
            vdir = os.path.join(dest, VOICE_SUBDIR)
            util.ensure_dir(vdir)
            for i, b in enumerate(beats):
                text = str(b.get("say") or " ".join(b.get("sub") or [])).strip()
                out_wav = os.path.join(vdir, "컷_%02d.wav" % (i + 1))
                _prog("성우 합성 %d/%d (Gemini %s · 무료 0원)" % (i + 1, len(beats), voice_name))
                try:
                    res = synth(text, out_wav, voice_name)
                    if res is False:
                        raise RuntimeError("synth returned False")
                except Exception as ex:
                    return _fail("tts_failed", "tts_failed — 성우 합성 %d/%d 실패: %s"
                                 % (i + 1, len(beats), str(ex)[:140]), key)
                if not os.path.isfile(out_wav) or os.path.getsize(out_wav) < 500:
                    return _fail("tts_failed", "tts_failed — 성우 파일이 비었습니다: %s"
                                 % os.path.basename(out_wav), key)
                arr = load_voice_wav(out_wav, DEFAULT_SR)
                voices.append(arr)
                voice_durs.append(round(len(arr) / float(DEFAULT_SR), 4))
                _log("비트 %d(%s) 성우 %.2f초 · %s" % (i + 1, b.get("id") or "", voice_durs[-1], text[:34]))
            tl = build_timeline(scene, voice_durs)
        else:
            tl = build_timeline(scene)
            if cmd.get("durationScale") is not None:
                try:
                    tl = tl.scaled(max(0.05, min(2.0, float(cmd.get("durationScale")))))
                except Exception:
                    pass
    else:
        tl = timeline

    # ---------------- ② SFX (0원 합성) → actual 타임라인으로 → ③ 성우 아래 깔아 믹스
    _prog("소리 합성·믹스 중 (85Hz 하이패스 · 0원)")
    sfx_nom = sfx_override if sfx_override is not None else synth_sfx(scene, DEFAULT_SR)
    sfx_act = warp_audio(sfx_nom, tl, DEFAULT_SR)
    sfx_nom_stats = audio_stats(sfx_nom, DEFAULT_SR)
    if voices:
        voice_track = place_voice(tl, voices, DEFAULT_SR)
        mix, a_stats = mix_voice_sfx(sfx_act, voice_track, DEFAULT_SR)
        used_voice = True
    else:
        mix = sfx_act
        a_stats = audio_stats(mix, DEFAULT_SR)
        used_voice = False
    wav_path = os.path.join(dest, WAV_NAME)
    write_wav(wav_path, mix, DEFAULT_SR)
    mp4_path = os.path.join(dest, MP4_NAME)
    video_info = {"frames": 0, "seconds": round(tl.total, 3), "bytes": 0}

    bg = None
    # v2.3.74 — 쇼츠 마지막 2.5초 본편 유입 엔딩 훅 (0원 · 길이 증가 0 · 자막/HUD 겹칚 0)
    hk_cfg = {"enabled": bool(shorts_hook_mod.enabled(s, cmd)),
              "sec": shorts_hook_mod.hook_sec(s, cmd),
              "line": shorts_hook_mod.hook_line(s), "ctaText": shorts_hook_mod.cta_text(s),
              "fps": int(shorts_hook_mod.SEQ_FPS), "phases": int(shorts_hook_mod.PHASES)}
    if render:
        _prog("배경 그리는 중")
        bg = build_bg(scene)
        opts = render_opts if isinstance(render_opts, dict) else {}
        _prog("영상 렌더 중 (%dx%d · %dfps · %.2f초)" % (CUTAWAY_OUT_W, CUTAWAY_OUT_H, FPS, tl.total))
        try:
            video_info = render_video(scene, bg, tl, mp4_path, wav_path, ffmpeg,
                                      fps=int(opts.get("fps") or FPS),
                                      crf=str(opts.get("crf") or CRF),
                                      preset=str(opts.get("preset") or PRESET),
                                      total_seconds=tl.total, log=_prog,
                                      hook=hk_cfg if hk_cfg["enabled"] else None)
        except Exception as ex:
            return _fail("render_failed", "render_failed — %s" % str(ex)[:200], key)
        _log("영상 완성: %s · %d프레임 %.2f초 · %.2f MB" % (
            os.path.basename(mp4_path), video_info.get("frames") or 0,
            float(video_info.get("seconds") or 0),
            float(video_info.get("bytes") or 0) / 1048576.0))

    # ---------------- ④ 콘택트시트 (검수·미리보기)
    sheet = {}
    if render and bg is not None:
        try:
            sheet = make_contact_sheet(scene, bg, tl, os.path.join(dest, SHEET_NAME))
            _log("콘택트시트: %s" % os.path.basename(sheet.get("path") or ""))
        except Exception as ex:
            _log("콘택트시트 실패: %s" % str(ex)[:120])

    # ---------------- ⑤ 업로드
    up_title = str(cmd.get("title") or scene.get("default_title") or "").strip()[:100]
    _main_url = str(cmd.get("mainUrl") or cmd.get("main_url") or "").strip()
    # v2.3.68 — 설명란 끝에 AI 합성 표시 문구를 기본으로 포함(유튜브 가이드 경고 해소)
    # v2.3.74 — 설명란에 엔딩 훅 유도 한 줄 추가(이미 있으면 그대로 · AI 표시는 끝에 유지)
    up_desc = shorts_hook_mod.with_hook_guide(
        with_ai_disclosure(cmd.get("description") or scene.get("default_description") or ""),
        main_url=_main_url, main_title=up_title[:50], ai_disclosure=AI_DISCLOSURE)[:4800]
    _comment_draft = shorts_hook_mod.first_comment(_main_url, up_title)
    up_tags = cmd.get("tags") if isinstance(cmd.get("tags"), list) and cmd.get("tags") else list(scene.get("tags") or [])
    privacy = "private" if action == "scheduled" else ("public" if action == "public" else "unlisted")
    upload_info = {"status": "local", "action": action, "videoId": "", "url": "",
                   "privacy": "", "publishAt": "", "title": up_title}
    if action != "local":
        if upload_fn is None:
            return _fail("no_uploader", "no_uploader — 업로더가 연결되지 않았습니다", key)
        if not os.path.isfile(mp4_path):
            return _fail("no_video", "no_video — 올릴 영상 파일이 없습니다: %s" % MP4_NAME, key)
        _prog("유튜브 업로드 중 (%s · %s)" % (privacy, up_title[:40]))
        try:
            up = upload_fn(mp4_path, up_title, up_desc, up_tags, privacy,
                           v["publishAt"] if action == "scheduled" else None, token, _log) or {}
        except Exception as ex:
            return _fail("upload_failed", "upload_failed — %s" % str(ex)[:170], key)
        vid = str(up.get("videoId") or "")
        if not vid:
            why = str(up.get("error") or up.get("reason") or up.get("status") or "응답 없음")[:140]
            return _fail("upload_failed", "upload_failed — 새 영상이 올라가지 않았습니다 (%s)" % why, key)
        url = str(up.get("url") or ("https://youtu.be/%s" % vid))
        upload_info = {"status": "done", "action": action, "videoId": vid, "url": url,
                       "privacy": str(up.get("privacy") or privacy),
                       "publishAt": str(up.get("publishAt") or v["publishAt"] or ""),
                       "title": up_title}
        _log("올림: %s (%s)" % (url, upload_info["privacy"]))
        # v2.3.74 — 업로드 직후 본편 유도 첫 댓글 자동 등록(commentThreads.insert)
        #   · 유튜브 Data API 는 댓글 '고정(pin)'을 지원하지 않는다 → 등록만 하고 고정은 스튜디오에서 1번.
        #   · 실패해도 업로드는 유지: 경고 로그 + 초안 파일 보존.
        if comment_fn is not None:
            try:
                _got = comment_fn(vid, _comment_draft, token) or {}
                upload_info["comment"] = dict(_got, text=_comment_draft)
                _log("첫 댓글 자동 등록: %s (고정은 유튜브 스튜디오에서 1번)"
                     % (str(_got.get("commentId") or _got.get("url") or "ok")[:60]))
            except Exception as ex:
                _draft_p = os.path.join(dest, "유튜브_첫댓글_초안.txt")
                try:
                    with open(_draft_p, "w", encoding="utf-8") as _f:
                        _f.write(_comment_draft.strip() + "\n")
                except Exception:
                    _draft_p = ""
                upload_info["comment"] = {"error": str(ex)[:200], "draftFile": _draft_p,
                                           "text": _comment_draft}
                _log("⚠ 첫 댓글 자동 등록 실패(업로드는 정상) — 초안 파일 보존: %s (%s)"
                     % (os.path.basename(_draft_p) if _draft_p else "초안 없음", str(ex)[:110]))

    # ---------------- ⑥ 보고서
    created = now_text()
    beat_rows = []
    for i, b in enumerate(beats):
        beat_rows.append({
            "id": b.get("id") or "beat_%d" % (i + 1),
            "start": round(tl.actual_edges[i], 3) if i < tl.beats else None,
            "end": round(tl.actual_edges[i + 1], 3) if i < tl.beats else None,
            "nominalStart": round(tl.nominal_edges[i], 3) if i < tl.beats else None,
            "nominalEnd": round(tl.nominal_edges[i + 1], 3) if i < tl.beats else None,
            "say": b.get("say") or "",
            "sub": list(b.get("sub") or []),
            "voiceSeconds": voice_durs[i] if i < len(voice_durs) else None,
        })
    rep = {
        "kind": "히스토리메이커 컷어웨이 쇼츠",
        "version": _version(),
        "id": key,
        "created": created,
        "title": up_title,
        "scene": scene["id"],
        "sceneLabel": scene.get("label") or "",
        "channelId": str((prof or {}).get("id") or (channel_ref if action != "local" else "")),
        "channelName": ch_name,
        "voiceEngine": "gemini" if used_voice else "none",
        "voice": voice_name if used_voice else "",
        "voicePool": "free_only" if used_voice else "",
        "paidApiCalls": 0, "paidWon": 0,
        "width": CUTAWAY_OUT_W, "height": CUTAWAY_OUT_H, "fps": FPS,
        "aiDisclosure": AI_DISCLOSURE,
        "layout": {"style": "v2.3.71-bright-blueprint",
                   "theme": "bright_architectural_cutaway", "palette": "light_concrete_bluegrey",
                   "fullBleed": True, "camera": "dynamic_tracking_5shot",
                   "zoom": "slim_v2370", "titlePx": TITLE_PX,
                   "titleStyle": "two_tone_navy_orange", "titleTracking": TITLE_TRACK,
                   "hud": "glass_top_left_right",
                   "hudSize": [HUD_BADGE_W, HUD_BADGE_H], "hudBox": list(HUD_BOX),
                   "subtitleCapsule": True, "subtitlePx": SUB_SIZE,
                   "subtitleHighlight": True,
                   "subtitleSafeBottom": SUB_BOTTOM, "subtitleBottomPx": round(SUB_BOTTOM * CUTAWAY_OUT_H / float(H), 1),
                   "calloutMinGap": HUD_MIN_GAP,
                   "callout1Right": CALL_OUT_1_RIGHT, "callout1Y": CALL_OUT_1[1],
                   "fonts": "Pretendard Bold/ExtraBold (OFL 1.1 bundled)",
                   "crf": str(video_info.get("crf") or CRF),
                   "sharpen": str(video_info.get("sharpen") or UNSHARP),
                   "person": "flat_illustration_v2369"},
        "description": up_desc,
        "duration": round(tl.total, 3),
        "timeline": {"nominalEdges": [round(x, 4) for x in tl.nominal_edges],
                     "actualEdges": [round(x, 4) for x in tl.actual_edges],
                     "total": round(tl.total, 4)},
        "beats": beat_rows,
        "sfxNominal": sfx_nom_stats,
        "audio": a_stats,
        "video": dict(video_info, file=MP4_NAME),
        "sheet": sheet,
        "upload": upload_info,
        "endingHook": hk_cfg,
        "pinnedCommentDraft": _comment_draft,
        "logTail": [str(x)[:300] for x in logs[-60:]],
    }

    if publish_preview:
        _prog("보고서·콘택트시트 배달 중")
        files = {REPORT_JSON: _json_bytes(rep), REPORT_MD: report_markdown(rep).encode("utf-8")}
        if sheet.get("path") and os.path.isfile(sheet["path"]):
            try:
                with open(sheet["path"], "rb") as fh:
                    files[SHEET_NAME] = fh.read()
            except Exception:
                pass
        try:
            prev = push_preview(rep, files, settings=s, log=_log) or {}
        except Exception as ex:
            prev = {"ok": False, "error": str(ex)[:160]}
        rep["delivery"] = {"ok": bool(prev.get("ok")), "folder": str(prev.get("folder") or ""),
                           "commit": str(prev.get("commit") or ""),
                           "error": str(prev.get("error") or ""),
                           "files": list(prev.get("files") or [])}
        try:
            util.write_json(os.path.join(dest, REPORT_JSON), rep)
            with open(os.path.join(dest, REPORT_MD), "w", encoding="utf-8") as f:
                f.write(report_markdown(rep))
        except Exception:
            pass
    else:
        rep["delivery"] = {"ok": False, "folder": "", "commit": "", "error": "skipped", "files": []}
        try:
            util.write_json(os.path.join(dest, REPORT_JSON), rep)
            with open(os.path.join(dest, REPORT_MD), "w", encoding="utf-8") as f:
                f.write(report_markdown(rep))
        except Exception:
            pass

    if action != "local":
        try:
            record_ledger(key, {"scene": scene["id"], "videoId": upload_info.get("videoId") or "",
                                "url": upload_info.get("url") or "",
                                "privacy": upload_info.get("privacy") or "",
                                "title": up_title, "at": created}, lp)
        except Exception as ex:
            _log("원장 기록 실패: %s" % str(ex)[:120])
        msg = "컷어웨이 쇼츠 완료 · %s · %s · %.1f초 · %s · 추가 0원" % (
            upload_info.get("url"), upload_info.get("privacy"), float(tl.total),
            ("Gemini " + voice_name) if used_voice else "자막만")
        return {"ok": True, "code": "published", "videoId": upload_info.get("videoId") or "",
                "shortsId": upload_info.get("videoId") or "", "url": upload_info.get("url") or "",
                "shortsUrl": upload_info.get("url") or "", "message": msg[:200], "batchId": key,
                "topics": [upload_info.get("url") or "", msg[:120]], "detail": rep,
                "report": rep, "preview": rep.get("delivery") or {}, "logs": logs}

    msg = "컷어웨이 쇼츠 로컬 완성 · %s · %.1f초 · %s · 추가 0원" % (
        os.path.join(dest, MP4_NAME), float(tl.total),
        ("Gemini " + voice_name) if used_voice else "자막만")
    return {"ok": True, "code": "rendered", "message": msg[:200], "batchId": key,
            "topics": [key, msg[:120]], "videoPath": mp4_path, "detail": rep,
            "report": rep, "preview": rep.get("delivery") or {}, "logs": logs}
