# -*- coding: utf-8 -*-
"""v2.0 — 비용 계산: 1편 예상 비용(원)과 실제 사용량을 같은 표로 계산한다.

가격은 2026-12 Google Gemini API / ElevenLabs 공개 요금 기준 (USD).
환율은 고정 추정치(1,400원)이며, 화면에도 "환율 1,400원 기준"으로 표시한다.
"""

USD_KRW = 1400

# 그림 엔진: 16:9 · 2K 1장 기준 단가
IMAGE_MODELS = {
    "free": {"label": "무료 (0원 AI 다큐 일러스트 그림·FLUX)", "model": "", "per_image_usd": 0.0},
    # v2.3.7 — 실제 옛 사진(Wikimedia Commons) + 무료 AI 컬러 복원. 키·결제 없이 0원.
    "photo": {"label": "고사진 타임슬립 (실제 옛 사진 + 컬러 복원 · 0원)", "model": "",
              "per_image_usd": 0.0},
    "hf": {"label": "무료 고화질 (Hugging Face FLUX.1-schnell · 0원)",
           "model": "black-forest-labs/FLUX.1-schnell", "per_image_usd": 0.0},
    "nano3": {"label": "Nano Banana 3 (Imagen 후속)", "model": "gemini-nano-banana-3",
              "per_image_usd": 0.0504},
    "flash": {"label": "Nano Banana 2 (Flash Image)", "model": "gemini-3.1-flash-image",
              "per_image_usd": 0.101},
    # v2.3.29 — 건강창고 모드: AI 그림 0% · 코드로 직접 그리는 스틱맨·도표 + 합법 무료 실사 스톡(0원)
    "local_graphic": {"label": "건강 도표 코드 직접 렌더링 + 무료 실사(0원)", "model": "",
                      "per_image_usd": 0.0},
}

# 오프닝 움직이는 영상: Gemini Omni Flash (Veo 3.1 preview는 2026-10-22 서비스 종료)
VIDEO = {
    "model": "gemini-omni-1.2-flash",
    "label": "Gemini Omni Flash",
    "clips": 3,
    "seconds": 7,
    "per_sec_usd": 0.104,      # 1080p
    "resolution": "1080p",
}

VOICE_MODELS = {
    "free": {"label": "무료 (edge-tts 차분한 다큐 톤)", "per_1k_chars_usd": 0.0},
    # v2.3.14 — Gemini 다큐 성우. 무료 등급(무료 Gemini 키)은 텍스트·오디오 모두 0원,
    #   유료 키는 오디오 1초=25토큰 · $9/1M 토큰(2026-12-31까지) → 1,000자≈59원(환율 1,400원)
    "gemini": {"label": "Gemini 다큐 성우 (무료 키 0원 · 유료 키 1,000자 약 59원)",
               "per_1k_chars_usd": 0.0425},
    "elevenlabs": {"label": "ElevenLabs (다국어 다큐 성우)", "per_1k_chars_usd": 0.08},
    # v2.3.32 — Typecast 공식 API(용식 · ssfm-v30). 라이트 $15/월 = 200,000크레딧(1자=1크레딧)
    #   한도를 넘기면 $9(100,000크레딧)가 자동 추가 결제 → 20만 자 상한 가드로 미리 차단한다.
    "typecast": {"label": "Typecast (용식 · ssfm-v30 · 200,000자 안 · 초과 시 $9 자동결제 차단)",
                 "per_1k_chars_usd": 0.075},
}

# v2.3.14 — Gemini TTS 요금 근거(공식 가격표 2026-12): 오디오 1초 = 25토큰, $9.00/1M 토큰
GEMINI_TTS = {"tokens_per_sec": 25, "usd_per_1m_audio": 9.0,
              "usd_per_1m_text": 0.5, "chars_per_sec": 5.3}


def gemini_tts_won(chars, free_keys=True, paid_key=False):
    """Gemini 성우 예상 금액(원) — 무료 키만 쓰면 0원, 유료 키로 넘어가면 시간당 과금."""
    if free_keys and not paid_key:
        return 0
    try:
        c = float(chars or 0)
    except Exception:
        c = 0.0
    sec = c / GEMINI_TTS["chars_per_sec"]
    usd = sec * GEMINI_TTS["tokens_per_sec"] * GEMINI_TTS["usd_per_1m_audio"] / 1e6
    return won(usd)

# v2.3.11 — 성우 속도 실측값 정정.
#   전판은 '초당 3.4자'였는데, 그 값 때문에 5분 요청이 3분짜리로 나오거나(짧게)
#   반대로 대본이 길어지면 9분짜리로 나오는 원인이 됐다.
#   2026-12-15 실제 설정(ko-KR-InJoonNeural · -6% · -2Hz · 문장 사이 0.34초 쉼)으로 직접 합성해 잰 값:
#     · 백제 편 본편 대본 2,804자 → 544초  = 장면 여백을 뺀 초당 5.36자 (가장 대표값)
#     · 같은 대본 앞부분 685자 → 120.1초    = 초당 5.70자
#     · 5분 목표 분량 1,550자를 새로 합성 → 337초 = 초당 5.19자
#   글 내용(숫자·긴 낱말)에 따라 ±10% 흔들린다. 가운데값 5.3으로 잡는다
#   (장면 사이 0.9초 여백은 아래 scene_gap_sec 로 따로 뺀다).
# v2.3.17 — 다큐 톤을 -8% / -6Hz / 문장 사이 0.36초로 미세 조정하며 다시 쟀다:
#   같은 문장이 13.27초(-6%) → 13.56초(-8%) = +2.2% 느려졌다 → 초당 5.2자.
#   장면 사이 여백도 0.95초(gap 기본값)로 맞춘다.
CHARS_PER_SEC = 5.2          # 실측: 다큐 성우 초당 글자 수(문장 쉼 포함)
SCENE_GAP_SEC = 0.95         # 장면 사이 여백(성우 프로파일 gap 기본값)
SECONDS_PER_SCENE = 12.0


def won(usd):
    return int(round(float(usd) * USD_KRW))


def video_clips(n=None):
    """오프닝 움직이는 영상 컷 수 — 1~VIDEO['clips'] 사이. 잘못된 값은 1컷(가장 싼 쪽)."""
    try:
        v = int(n if n is not None else VIDEO["clips"])
    except Exception:
        v = 1
    return max(1, min(int(VIDEO["clips"]), v))


def video_won(clips=None):
    """오프닝 움직이는 영상 예상 금액(원)."""
    return won(VIDEO["per_sec_usd"] * VIDEO["seconds"] * video_clips(clips))


def scenes_for(minutes, sec_per_scene=SECONDS_PER_SCENE):
    sec = float(sec_per_scene or SECONDS_PER_SCENE)
    return max(8, int(round(minutes * 60 / sec)))


def scene_gap_sec(n_scenes):
    """장면 사이 여백 합계(초) — 내레이션 트랙에만 들어가고 대본 글자수에는 안 들어간다."""
    try:
        n = int(n_scenes or 0)
    except Exception:
        n = 0
    return SCENE_GAP_SEC * max(0, n - 1)


def chars_for(minutes, n_scenes=0):
    """목표 영상 길이에 맞는 대본 글자수.

    영상 길이 = 대본글자/CHARS_PER_SEC(문장 쉼 포함) + 장면 사이 여백.
    장면 수를 주면 그 여백을 빼고 글자수를 잡는다 (5분·25장면 → 약 1,560자).
    """
    sec = float(minutes or 5) * 60.0 - scene_gap_sec(n_scenes)
    return max(200, int(max(30.0, sec) * CHARS_PER_SEC))


def seconds_for(chars, n_scenes=0):
    """대본 글자수 → 예상 영상 길이(초). 화면·로그에 '예상 5분 04초'로 보여 준다."""
    try:
        c = float(chars or 0)
    except Exception:
        c = 0.0
    return round(c / CHARS_PER_SEC + scene_gap_sec(n_scenes), 1)


def estimate(minutes=5, image_engine="free", veo_opening=False, voice_engine="free",
             image_count=None, chars=None, sec_per_scene=SECONDS_PER_SCENE, mode="",
             veo_clips=None, free_keys=True, paid_key=False):
    """1편 예상 비용. 항목별 내역과 합계(원)를 돌려준다."""
    n = int(image_count if image_count is not None else scenes_for(minutes, sec_per_scene))
    ch = int(chars if chars is not None else chars_for(minutes, n))
    parts = []

    img = IMAGE_MODELS.get(image_engine) or IMAGE_MODELS["free"]
    img_usd = img["per_image_usd"] * n
    label = img["label"].split(" (")[0]
    kind = "시네마틱 그림"
    if str(mode) == "stickman":
        # 스틱맨은 AI 그림을 쓰지 않는다 — Pillow 로 직접 그리므로 언제나 0원
        img_usd, kind, label = 0.0, "스틱맨 그림 (직접 렌더링)", "0원 · AI 그림 0%"
    elif str(mode) == "chart":
        # v2.3.23 — 랭킹·비교 차트: Pillow+FFmpeg 로 직접 그리는 움직이는 그래프(0원)
        img_usd, kind, label = 0.0, "랭킹 차트 (직접 렌더링)", "0원 · AI 그림 0%"
    elif str(mode) == "health":
        # v2.3.29 — 건강창고: 스틱맨·도표 코드 렌더링 + 합법 무료 실사 스톡(0원)
        img_usd, kind, label = 0.0, "건강 도표·실사 스톡 (0원)", "0원 · AI 그림 0%"
    elif str(mode) == "sleep":
        # v2.3.23 — 수면 낭독: 고화질 배경 1~3장만 만들어 장면에 순환(0원)
        img_usd, kind, label = 0.0, "수면 배경 (1~3장 순환)", "0원 · AI 그림 최소"
    elif str(mode) == "story":
        kind = "웹툰 그림"
        label = label.replace("다큐 일러스트", "웹툰").replace("실사 사극", "웹툰")
    elif image_engine == "photo":
        kind = "옛 사진(실제 사진 + 컬러 복원)"
        label = "0원 · Wikimedia Commons · DeOldify"
    parts.append({"key": "image", "label": "%s %d장 (%s)" % (kind, n, label),
                  "won": won(img_usd), "usd": round(img_usd, 4)})

    if veo_opening:
        # v2.3.11 — 컷 수를 고를 수 있다(1컷 = 약 7초 · 약 1,000원 / 3컷 = 약 20초 · 약 3,100원)
        n_clips = video_clips(veo_clips)
        secs = n_clips * VIDEO["seconds"]
        v_usd = VIDEO["per_sec_usd"] * secs
        parts.append({"key": "video", "label": "오프닝 움직이는 영상 %d컷 · %d초 (%s)"
                      % (n_clips, secs, VIDEO["label"]),
                      "won": won(v_usd), "usd": round(v_usd, 4)})

    vc = VOICE_MODELS.get(voice_engine) or VOICE_MODELS["free"]
    if voice_engine == "gemini":
        # 무료 Gemini 키만 쓰면 0원 — 그 사실을 숫자로 보여 준다
        v_won = gemini_tts_won(ch, free_keys=free_keys, paid_key=paid_key)
        v_usd = v_won / float(USD_KRW)
        label = ("Gemini 다큐 성우 %d자 (무료 키 0원)" % ch) if v_won == 0 else \
            ("Gemini 다큐 성우 %d자 (유료 키)" % ch)
        parts.append({"key": "voice", "label": label, "won": v_won, "usd": round(v_usd, 4)})
    else:
        v_usd = vc["per_1k_chars_usd"] * ch / 1000.0
        parts.append({"key": "voice", "label": "성우 %d자 (%s)" % (ch, vc["label"].split(" (")[0]),
                      "won": won(v_usd), "usd": round(v_usd, 4)})

    total = sum(p["won"] for p in parts)
    return {"minutes": minutes, "scenes": n, "chars": ch, "parts": parts,
            "total": total, "usdKrw": USD_KRW}


def describe(res):
    return "약 %s원 (%s)" % (format(res["total"], ","),
                             " + ".join("%s %s원" % (p["label"].split(" (")[0], format(p["won"], ","))
                                        for p in res["parts"] if p["won"]))
