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
    "elevenlabs": {"label": "ElevenLabs (다국어 다큐 성우)", "per_1k_chars_usd": 0.08},
}

CHARS_PER_SEC = 3.4          # 실측: 다큐 성우 초당 글자 수
SECONDS_PER_SCENE = 12.0


def won(usd):
    return int(round(float(usd) * USD_KRW))


def scenes_for(minutes, sec_per_scene=SECONDS_PER_SCENE):
    sec = float(sec_per_scene or SECONDS_PER_SCENE)
    return max(8, int(round(minutes * 60 / sec)))


def chars_for(minutes):
    return max(200, int(minutes * 60 * CHARS_PER_SEC))


def estimate(minutes=5, image_engine="free", veo_opening=False, voice_engine="free",
             image_count=None, chars=None, sec_per_scene=SECONDS_PER_SCENE, mode=""):
    """1편 예상 비용. 항목별 내역과 합계(원)를 돌려준다."""
    n = int(image_count if image_count is not None else scenes_for(minutes, sec_per_scene))
    ch = int(chars if chars is not None else chars_for(minutes))
    parts = []

    img = IMAGE_MODELS.get(image_engine) or IMAGE_MODELS["free"]
    img_usd = img["per_image_usd"] * n
    label = img["label"].split(" (")[0]
    kind = "시네마틱 그림"
    if str(mode) == "stickman":
        # 스틱맨은 AI 그림을 쓰지 않는다 — Pillow 로 직접 그리므로 언제나 0원
        img_usd, kind, label = 0.0, "스틱맨 그림 (직접 렌더링)", "0원 · AI 그림 0%"
    elif str(mode) == "story":
        kind = "웹툰 그림"
        label = label.replace("다큐 일러스트", "웹툰").replace("실사 사극", "웹툰")
    elif image_engine == "photo":
        kind = "옛 사진(실제 사진 + 컬러 복원)"
        label = "0원 · Wikimedia Commons · DeOldify"
    parts.append({"key": "image", "label": "%s %d장 (%s)" % (kind, n, label),
                  "won": won(img_usd), "usd": round(img_usd, 4)})

    if veo_opening:
        secs = VIDEO["clips"] * VIDEO["seconds"]
        v_usd = VIDEO["per_sec_usd"] * secs
        parts.append({"key": "video", "label": "오프닝 움직이는 영상 %d컷 · %d초 (%s)"
                      % (VIDEO["clips"], secs, VIDEO["label"]),
                      "won": won(v_usd), "usd": round(v_usd, 4)})

    vc = VOICE_MODELS.get(voice_engine) or VOICE_MODELS["free"]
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
