# -*- coding: utf-8 -*-
"""3단계 — 장면 그림: 무료(0원 AI 그림) 또는 유료 시네마틱 생성(Nano Banana).

· 무료 : Pollinations FLUX 로 장면마다 '실사 대하사극 영화/드라마 스틸컷'을 새로 그린다
         (0원·열쇠 없음). 옛 위키백과·커먼즈 '사진' 검색은 기본으로 쓰지 않는다.
· 유료 : gemini-nano-banana-3 / gemini-3.1-flash-image (engine/media.py)
무료 AI 그림이 안 되는 칸은 양피지 대체 카드로 채워 영상이 멈추지 않게 한다.

v2.2.9 — 유화풍을 버리고 실사 사극 화풍으로 바꿨다.
  · 인물이 나오는 장면은 원거리 전신 대신 '얼굴이 또렷한 클로즈업/3-4 각도 반신'을 먼저 박는다.
    (뒷모습·뭉개진 얼굴·서부 모자·현대 건물이 섞이던 문제)

v2.3.9 — 유튜브 가이드 · 얼굴 뭉개짐 · 고증 강화 (성재님 2026-12-15 검수)
  "왜 사람 얼굴이 뭉개져 있어. 네가 제대로 좀 해 보라고." · "유튜브 가이드 기준에 따라 만들어야 돼"
  · v2.3.9 까지는 '깔끔한 편집 다큐 일러스트'(글로비TV·그날의 사진첩 결)로 화풍을 고정했다.
  · v2.3.16 부터는 성재님 "영상질이 딱이렇게"에 따라 **실사 시네마틱(영화 스틸)**이 기본이다
    (imageLook="editorial" 로 두면 옛 일러스트 화풍 그대로).
    무료 확산 모델은 넓은 풍경 속 작은 실사 얼굴을 100% 뭉개므로, 얼굴을 그리는 대신
    원경 인물은 뒷모습·측면 실루엣으로, 사건·건축·유물·풍경이 그림을 채우게 한다.
  · 한국사 장면에는 일본 기모노·유카타·사무라이·다다미, 유럽 성·고딕 요새, 현대 아파트·창문을
    금지하는 문구(KOREA_NEGATIVE)를 강제로 붙이고, 모든 장면에 얼굴 뭉개짐 금지(FACE_NEGATIVE)를 붙인다.
  · 0원 자동 검수(engine/review.py): 무료 Gemini Vision 이 그림을 보고 얼굴 뭉개짐·기모노·유럽 성·
    현대 원룸·글자 워터마크를 찾으면 프롬프트를 보완해 최대 2번 다시 그린다(키 없으면 규칙 기반으로 통과).
  · 해상도·흐림·빈 화면도 로컬에서 먼저 거른다(image_quality) — 불량이면 다른 구도로 한 번 더.
"""
import hashlib
import io
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from . import archive_photos
from . import freeimg
from . import media
from . import restore as restore_mod
from . import story as story_mod
from . import topics as topics_mod
from .cost import IMAGE_MODELS
from .util import UA, ensure_dir

COMMONS = "https://commons.wikimedia.org/w/api.php"
BAD_WORDS = ("logo", "icon", "symbol", "coat of arms", "flag of", "disambig", "edit-",
             "question book", "ambox", "nuvola", "gnome", "crystal", "commons-",
             "wiki letter", "padlock", "emblem", "barnstar", "stub", "portal", "userbox",
             "signature", "speaker icon", "red pencil", "folder", "crystal clear")
OK_MIME = ("image/jpeg", "image/png", "image/webp")


# ================================================================== v2.3.15 — 장면마다 다른 그림
# 성재님: v2.3.14 무료 테스트에서 "같은 그림이 자꾸 반복" · "그림이 자꾸 흔들리고".
#   전에는 실패한 칸을 `good[i % len(good)]` 로 성공한 몇 장을 복제해 돌려막았다.
#   이제 한 제작 안에서 쓴 그림의 '바이트 해시 + 지각 해시(dHash)' 를 기억해
#   같은 그림이 두 장면에 다시 나오면 버리고, 다른 프롬프트 변형·시드로 다시 그린다.
DUP_DHASH_MAX = 2          # 64비트 지각 해시의 다른 비트가 이 이하이면 같은 그림
VARIANT_TAGS = (
    "",
    ", alternate composition, different camera angle, another moment of the same event",
    ", wide establishing view, different framing, different foreground and lighting",
    ", slightly different viewpoint, new arrangement of figures and background",
    ", reverse angle, different arrangement of the scene, fresh composition",
)


def variant_prompt(prompt, attempt=0):
    """같은 장면을 다시 그릴 때 구도를 바꿔 '다른 그림'이 나오게 한다."""
    n = int(attempt or 0)
    if n <= 0:
        return prompt
    tags = VARIANT_TAGS[1:]
    return str(prompt or "") + tags[(n - 1) % len(tags)]


def _discard_file(path):
    """중복으로 버린 그림 파일을 지운다(다음 후보가 같은 자리에 새로 그린다)."""
    try:
        if path and os.path.isfile(path):
            os.remove(path)
    except Exception:
        pass


def _file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def image_dhash(path, size=8):
    """지각 해시(차이 해시) — 다시 인코딩돼 바이트가 달라도 같은 그림을 찾는다."""
    from PIL import Image
    with Image.open(path) as im:
        g = im.convert("L").resize((size + 1, size), Image.LANCZOS)
        px = list(g.getdata())
    bits = 0
    for y in range(size):
        row = px[y * (size + 1):(y + 1) * (size + 1)]
        for x in range(size):
            bits = (bits << 1) | (1 if row[x] > row[x + 1] else 0)
    return "%016x" % bits


def image_fingerprint(path):
    """(바이트 sha256, 지각 dhash) — 읽지 못하면 ('', '')."""
    try:
        if not path or not os.path.isfile(path) or os.path.getsize(path) < 500:
            return "", ""
        return _file_sha256(path), image_dhash(path)
    except Exception:
        return "", ""


def _dhash_distance(a, b):
    try:
        return bin(int(str(a), 16) ^ int(str(b), 16)).count("1")
    except Exception:
        return 99


def _same_picture(sha1, dh1, sha2, dh2):
    if sha1 and sha2 and sha1 == sha2:
        return True
    if dh1 and dh2 and _dhash_distance(dh1, dh2) <= DUP_DHASH_MAX:
        return True
    return False


class ImageLedger(object):
    """한 제작 안에서 쓴 그림을 기억해 같은 그림이 두 장면에 다시 쓰이지 않게 한다."""

    def __init__(self):
        self.entries = []          # [(scene, sha, dhash, path)]

    def duplicate_of(self, path):
        """이미 다른 장면에서 쓴 그림이면 그 장면 번호, 아니면 None."""
        sha, dh = image_fingerprint(path)
        if not sha:
            return None
        for sc, s2, d2, _p in self.entries:
            if _same_picture(sha, dh, s2, d2):
                return sc
        return None

    def accept(self, scene, path):
        """새 그림이면 등록하고 True, 이미 쓴 그림이면 False."""
        sha, dh = image_fingerprint(path)
        if not sha:
            return False
        for sc, s2, d2, _p in self.entries:
            if _same_picture(sha, dh, s2, d2):
                return sc == scene
        self.entries.append((scene, sha, dh, path))
        return True

    def count_unique(self):
        return len({(s or "") + "|" + d for _sc, s, d, _p in self.entries})


_CTX = threading.local()


def _get_ledger(explicit=None):
    """함수 인자로 받은 ledger, 없으면 build_image_plan 이 걸어 둔 세션 ledger."""
    return explicit if explicit is not None else getattr(_CTX, "ledger", None)


def _set_ledger(ledger):
    _CTX.ledger = ledger


def uniqueness_stats(paths):
    """장면 그림 경로 목록 → {total, unique, duplicates, duplicateScenes}."""
    seen = []
    dups = []
    total = len(paths or [])
    for idx, p in enumerate(paths or []):
        sha, dh = image_fingerprint(p)
        if not sha:
            continue
        is_dup = any(_same_picture(sha, dh, s2, d2) for s2, d2 in seen)
        if is_dup:
            dups.append(idx + 1)
        else:
            seen.append((sha, dh))
    unique = total - len(dups)
    return {"total": total, "unique": max(0, unique), "duplicates": len(dups),
            "duplicateScenes": dups}


def uniqueness_stats_records(records):
    """scene_images(레코드 목록) → uniqueness_stats."""
    paths = []
    for r in records or []:
        if isinstance(r, dict):
            paths.append(r.get("path") or "")
        else:
            paths.append(str(r or ""))
    return uniqueness_stats(paths)


# ================================================================== v2.3.27 — '비슷한 그림' 반복 차단
# 성재님(2026-12-18 인경궁 유료 그림): "유료라 화질이다르네. 근데 같은화면반복되는게있어."
#   검수보고상 25장 모두 서로 다른 파일(해시 중복 0)이었고 영상 프레임 지각해시에도 같은 그림 재사용은
#   없었다. 그러나 붉은 곤룡포 왕·궁궐 전각·목재 공사 같은 비슷한 키워드가 여러 장면에 반복돼
#   유료 그림이 **구도가 매우 비슷한 그림**을 여러 장 만들어 '같은 화면이 반복'처럼 보였다.
#   ① 유료 그림은 장면마다 앵글·시점(전경·배경)을 돌려 프롬프트를 다르게 하고
#   ② 나온 그림들의 지각해시가 너무 가까우면(PAID_SIM_DHASH_MAX 이하) 뒤 장면을 다른 구도로 다시 그린다.
PAID_SIM_DHASH_MAX = 10     # 64비트 지각 해시 다른 비트 수 — 이 이하면 '비슷한 그림(같은 화면 반복)'

PAID_SHOTS = (
    "wide establishing shot",
    "medium side-view shot",
    "over-the-shoulder shot",
    "high wide shot",
    "low angle shot",
    "wide shot from behind the figures",
    "close detail shot on a period object",
)
PAID_STAGING = (
    "wide view of the whole site, small figures in the distance, one clear foreground landmark",
    "side view of the main action, figures in profile, a distinct foreground object",
    "view past a doorway or over a shoulder toward the key detail, layered depth",
    "high angle view over rooftops and terrain, showing the wider setting and sky",
    "low angle view with a strong foreground element and open sky, figures small",
    "figures seen from behind facing the landmark, wide open background",
    "close view of one period object or document, the place softly out of focus behind",
)


def similar_stats_records(records, max_dist=None):
    """v2.3.27 — 지각해시가 아주 가까운(같은 화면처럼 보이는) 그림 쌍을 찾는다.

    같은 파일/거의 같은 그림(거리 <= max_dist)을 찾아 {pairs: [(a, b, dist)], scenes: [b...], count}.
    인덱스는 0-based 장면 번호다.
    """
    md = PAID_SIM_DHASH_MAX if max_dist is None else int(max_dist)
    items = []
    for i, r in enumerate(records or []):
        p = (r or {}).get("path") if isinstance(r, dict) else str(r or "")
        if not p or not os.path.isfile(p):
            continue
        sha, dh = image_fingerprint(p)
        if sha:
            items.append((i, sha, dh))
    pairs = []
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            i, sa, da = items[a]
            j, sb, db = items[b]
            if not da or not db:
                continue
            dist = _dhash_distance(da, db)
            if sa == sb or dist <= md:
                pairs.append((i, j, dist))
    scenes = sorted({j for _i, j, _d in pairs})
    return {"pairs": pairs, "scenes": scenes, "count": len(pairs)}


# v2.3.6 — 화풍을 '밝고 선명한 현대 역사 다큐 일러스트'로 바꾼다.
#   성재님(2026-12-15 07:53): "히스토리 작업사진 봤는데 너무 어둡고 올드" · "예시준거대로안나"
#   레퍼런스 = 글로비TV 「서울 창경궁」(밝은 자연광 · 맑은 채광 · 선명한 색 · 깔끔한 구도).
#   ※ 예전 문구(chiaroscuro · muted filmic grade · film grain · golden rim haze)가
#     그림을 어둡고 칙칙하고 올드하게 만들었다 → 전부 뺀다. 밤·화재 같은 꼭 필요한 장면만 대비를 쓴다.
#   ※ 밤·화재·촛불 장면만 자연스러운 어둠을 허락하고, 나머지는 대낮 자연광으로 그린다(NIGHT_WORDS).
NIGHT_WORDS = ("night", "midnight", "darkness", "moonlight", "torch", "candle", "fire",
               "flames", "burning", "bonfire", "lantern", "밤", "달빛", "횃불", "촛불",
               "화재", "불길", "불타", "야경", "새벽", "일몰", "석양")
NIGHT_LOOK = ("natural light of that moment (torchlight, firelight or moonlight), "
              "clear readable detail, clean colors, no muddy brown haze")


def is_night_scene(*texts):
    """밤·화재 장면인가 — 이때만 어두운 조명을 그대로 둔다."""
    low = " ".join(str(t or "") for t in texts).lower()
    return any(w in low for w in NIGHT_WORDS)


BRIGHT = ("bright natural daylight, crisp clean lighting, vibrant balanced colors, "
          "clear focal subject, light airy atmosphere, clean detailed realism")
# v2.3.9 — 사진 같은 실사가 아니라 '깔끔한 편집 다큐 일러스트'(글로비TV·그날의 사진첩 결).
#   실사 얼굴은 무료 모델에서 뭉개지고, 유료 모델에서도 기괴한 얼굴이 나왔다.
EDITORIAL = ("clean editorial documentary illustration, digital painting look, "
             "natural human proportions, expressive warm lighting, coherent historical attire, "
             "not photorealistic")
STYLE = ("modern high-definition historical documentary illustration, " + BRIGHT + ", "
         + EDITORIAL + ", "
         "soft natural shadows, clean uncluttered composition, "
         "full-frame edge-to-edge composition, no text, no modern objects")
# v2.3.16 — 성재님 "영상질이 딱이렇게" (downloads/2026-12-17/D0UmItdTUec_hq.jpg)
#   카드형 역사 쇼츠의 가운데 그림이 '흐릿한 일러스트'가 아니라 **선명한 영화 스틸컷·실사 다큐**가 되도록
#   역사 모드의 기본 화풍을 실사 시네마틱으로 올린다. (옛 화풍으로 돌리려면 imageLook="editorial")
CINEMATIC = ("cinematic live-action still from a historical documentary, photorealistic, "
             "shot on 35mm film, natural skin texture, detailed period fabric and props, "
             "shallow depth of field, sharp focus on the subject, soft natural shadows, "
             "high dynamic range, clean uncluttered composition")
CINEMATIC_SHORT = ("cinematic photorealistic film still, sharp focus, natural skin texture, "
                   "detailed period costume")
STYLE_CINEMATIC = ("cinematic high-definition historical documentary still, " + BRIGHT + ", "
                   + CINEMATIC + ", full-frame edge-to-edge composition, no text, no modern objects")
FREE_CINEMATIC = ("cinematic photorealistic historical drama still, natural skin texture, "
                  "detailed period costume and props, sharp focus, soft natural shadows, "
                  "clean uncluttered composition")
FREE_CINEMATIC_WORLD = ("cinematic photorealistic historical drama still, natural skin texture, "
                        "coherent period costumes, sharp focus, clean uncluttered composition")
FREE_CINEMATIC_SHORT = ("cinematic photorealistic film still, sharp focus, natural skin texture")

_LOOK = {"mode": "cinematic"}          # cinematic(실사 기본) | editorial(옛 편집 일러스트)


def set_look(value=None):
    """이번 제작의 화풍을 정한다 — 'cinematic'(실사, 기본) | 'editorial'(옛 일러스트)."""
    m = str(value or "").strip().lower()
    if m in ("editorial", "illustration", "illust", "paint", "painting"):
        _LOOK["mode"] = "editorial"
    elif m in ("cinematic", "real", "realistic", "photo", "photoreal", "film"):
        _LOOK["mode"] = "cinematic"
    return _LOOK["mode"]


def look_mode():
    return _LOOK["mode"]


def is_cinematic():
    return _LOOK["mode"] == "cinematic"


SHOTS = ["wide establishing shot", "medium shot", "over-the-shoulder shot",
         "wide historical landscape shot", "low angle shot", "high wide shot"]
NEGATIVE = ("no lettering, no captions, no watermark, no logo, no signage, no subtitles, "
            "no passport photo, no headshot portrait, no close-up portrait, no posing at the camera, "
            "no deformed face, no distorted face, no uncanny valley, no melted features, "
            "no extra fingers, "
            "no modern clothing or objects, no modern buildings, no photorealistic modern scene, "
            "no cartoon, no anime, no plastic 3D look, no game render, no illustration outline, "
            "historically accurate period detail, "
            # v2.2.6 — 노란 딱지 회피: 유혈·시신만 빼고 긴장감·서스펜스는 살린다
            "no blood, no gore, no corpses, no mutilated bodies, no visible graphic injury, "
            "no weapon pointed at the viewer, no sensational gore")

# ------------------------------------------------------------------ v2.3.9 금지어(네거티브)
# 성재님 지시 그대로 — 한국사 장면에 섞이면 안 되는 것들(일본 기모노·유럽 성·현대 원룸).
KOREA_NEGATIVE_WORDS = ("kimono", "yukata", "samurai", "tatami",
                        "european medieval castle", "gothic fortress",
                        "modern apartment", "modern window",
                        # v2.3.9 — 백제 성벽이 유럽 돔·로마 기둥으로 나오던 것도 막는다
                        "european dome", "roman columns", "marble rotunda",
                        # v2.3.20 — 성재님 2026-12-18 "이상혜": 인경궁 편으로 쌍성총관부에서
                        #   현대풍·애니풍 소녀와 현대 한복 퓨전 얼굴이 섞여 나왔다.
                        #   애니·웹툰풍, 현대 의상·헤어, 아이돌, 기모노·한푸·서구 복식 혼합 금지.
                        "anime girl", "anime style",
                        "modern clothes", "modern hairstyle", "idol",
                        "western dress", "chinese hanfu")
# 모든 장면 — AI 얼굴 뭉개짐·기괴한 손가락·증명사진 구도·글자/워터마크
FACE_NEGATIVE_WORDS = ("distorted face", "ugly face", "deformed face", "uncanny valley",
                       "melted features", "extra fingers", "close-up portrait",
                       "watermark", "text")
NEGATIVE_WORDS = KOREA_NEGATIVE_WORDS + FACE_NEGATIVE_WORDS
# 한 번만 "no" 를 붙여 길이를 줄인다("no kimono, yukata, samurai, …") — 장면 설명이 잘리지 않게.
KOREA_NEGATIVE = "no " + ", ".join(KOREA_NEGATIVE_WORDS)
FACE_NEGATIVE = "no " + ", ".join(w for w in FACE_NEGATIVE_WORDS
                                  if w not in ("watermark", "text"))
# 프롬프트가 짧아야 하는 무료 인물 장면용(700~800자) — 꼭 필요한 것만
KOREA_NEGATIVE_SHORT = KOREA_NEGATIVE          # 같은 낱말을 쓴다(프롬프트마다 표현이 달라지지 않게)
FACE_NEGATIVE_SHORT = ("no distorted or melted faces, no extra fingers, "
                       "no close-up portraits")


# v2.3.9 — 'fortress'/'castle' 만 던지면 FLUX 가 유럽 성을 그린다(백제 성벽이 유럽 석조 성으로 나옴).
#   한국사 장면에서는 그 낱말을 '한국 산성(사성)의 돌성벽·기와 성문'으로 바꿔 쓴다.
KOREA_FORTRESS_WORDS = (
    ("castle walls", "mountain fortress ramparts"),
    ("fortress gate", "mountain fortress gate"),
    ("fortress walls", "mountain fortress ramparts"),
    ("fortress wall", "mountain fortress rampart"),
    ("fortress", "mountain fortress (sanseong)"),
    ("castle", "mountain fortress (sanseong) with a tiled gate tower"),
)


_KOREA_LANDMARK_RE = re.compile(
    r"\b(" + "|".join(re.escape(a) for a, _b in
                      sorted(KOREA_FORTRESS_WORDS, key=lambda x: -len(x[0]))) + r")\b", re.I)
_KOREA_LANDMARK_MAP = {a.lower(): b for a, b in KOREA_FORTRESS_WORDS}


def korea_landmarks(text):
    """한국사 장면 설명의 'fortress/castle' → 한국 산성·기와 성문 (유럽 성 방지).

    한 번에(긴 낱말 먼저) 바꾼다 — 두 번 바뀌어 'Korean mountain Korean mountain…' 이 되지 않게.
    """
    return _KOREA_LANDMARK_RE.sub(lambda m: _KOREA_LANDMARK_MAP[m.group(0).lower()],
                                  str(text or ""))


def korea_negative(era="", region="", category=""):
    """한국사(고대·근현대·korea_* 주제) 장면이면 일본·유럽·현대 요소 금지 문구."""
    cat = str(category or "").strip().lower()
    if era in ("ancient", "modern") or cat.startswith("korea"):
        return KOREA_NEGATIVE
    return ""


def scene_prompt(scene, i=0, category="", mode="", preset="", engine="free", variant=0):
    """장면 → 영문 시네마틱 프롬프트. 사건·재난 편은 절제된 다큐 재현 지침을 붙인다.

    웹툰·실화 스토리 모드(v2.3.0)는 같은 자리에 한국 웹툰 화풍을 넣는다.
    v2.3.15 — variant>0 이면 같은 장면의 다른 구도 문구를 덧붙인다(중복 그림 재시도용).
    """
    p = _scene_prompt_core(scene, i, category, mode, preset, engine)
    return variant_prompt(p, variant) if variant else p


def _scene_prompt_core(scene, i=0, category="", mode="", preset="", engine="free"):
    p = (scene.get("imagePromptEn") or "").strip()
    if not p:
        p = (scene.get("imagePromptEn") or scene.get("keyword_en") or scene.get("heading") or "").strip()
    if story_mod.is_chart(mode):
        return ""
    if story_mod.is_health(mode):
        # v2.3.29 — 건강창고: AI 그림 0% — 서버가 코드 도표(스틱맨·차트)+합법 무료 실사로 그린다
        return ""
    if story_mod.is_sleep(mode):
        # v2.3.23 — 수면 낭독 배경은 인물 클로즈업 없이 풍경·건축·분위기 전용 프롬프트를 그대로 쓴다
        return p[:760]
    if story_mod.is_infographic(mode):
        # v2.3.28 — 인포그래픽 다큐는 장면마다 튀지 않도록 고정 웹툰/다큐 화풍 문장을 붙인다
        from . import infographic as info_mod
        return info_mod.paid_prompt(p, (scene.get("shot") or SHOTS[i % len(SHOTS)]),
                                    category or scene.get("category") or "")
    shot = (scene.get("shot") or SHOTS[i % len(SHOTS)]).strip()
    cat = category or scene.get("category") or ""
    if story_mod.is_story(mode):
        # v2.3.78 — story 기본(senior)은 현대 인생사연 프롬프트(sanitizer 통과)으로 단일 출구
        if story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET:
            return story_mod.senior_prompt(scene, i)
        style = (story_mod.webtoon_hf_style(preset) if str(engine) == "hf"
                 else story_mod.webtoon_scene_style(preset))
        neg = story_mod.WEBTOON_NEGATIVE
        return "%s. %s. %s. %s" % (p, style, shot, neg)
    neg = NEGATIVE
    # v2.3.9 — 한국사 장면에는 일본 기모노·유럽 성·현대 원룸 금지 문구를 강제로 붙인다
    era = _era(p, " ".join([str(scene.get("heading") or ""), str(scene.get("keyword_ko") or "")]), cat)
    kor = korea_negative(era, "", cat)
    if kor:
        neg = kor + ", " + neg
        # v2.3.20 — 유료 그림도 한국사 고대·중세 장면에는 한복·전통 복식·한옥을 명시한다
        if era == "ancient" and "hanbok" not in p.lower():
            p = (p.rstrip(" .,") + ", " + KOREA_LOOK_SHORT)
    extra = topics_mod.image_guard(cat)
    if extra:
        neg = neg + ", " + extra
    style = STYLE_CINEMATIC if is_cinematic() else STYLE
    if p.lower().startswith(style[:20].lower()):
        return "%s. %s. %s" % (p, neg, shot)
    return "%s. %s. %s. %s" % (p, style, shot, neg)


# ------------------------------------------------------------------ 무료: 0원 AI 그림 (Pollinations FLUX)
# 2026-12 확인: https://image.pollinations.ai/prompt/... 는 열쇠(API key) 없이 0원으로 동작한다.
#   · 비로그인 한도 = 같은 IP에서 45초에 1장 → 장당 약 45초 간격으로 천천히 그린다(30장 ≈ 25분).
#   · width=1280 을 보내도 1024x576 으로 돌아온다(무료 상한). 그래서 1024x576 으로 요청한다.
#   · 응답 오른쪽 아래에 pollinations.ai 워터마크가 찍혀 오므로 저장할 때 잘라 낸다.
#   · 402 FREE_LIMIT / 503 SERVICE_UNAVAILABLE 모두 본문에 "Retry after Ns" 를 준다 → 그만큼 쉰다.
FREE_AI_URL = "https://image.pollinations.ai/prompt/"
FREE_AI_MODEL = "flux"
# v2.3.6 — 한도(402/429)에 걸리면 다른 무료 모델로 번갈아 시도한다.
#   같은 모델만 재시도하면 "48초 쉬고 다시"를 반복하다 빈 칸(대체 카드)이 남았다.
FREE_AI_MODELS = ("flux", "turbo")
FREE_AI_W, FREE_AI_H = 1024, 576
FREE_AI_GAP = 47.0            # 같은 IP 45초/1장 + 여유 2초
FREE_AI_TIMEOUT = 180
FREE_AI_MAX_WAIT = 6 * FREE_AI_GAP   # 한 장에 매달리는 최대 시간(약 5분)

# ---------------------------------------------------------------- 무료 고화질: Hugging Face FLUX.1-schnell (v2.3.1)
# 성재님이 "연동" 지시(2026-12-14). 실측(2026-12-14) 결과:
#   · router.huggingface.co/hf-inference/... 는 무료 계정에서 410(deprecated)/402(선불 크레딧)로 막힌다.
#   · 무료로 선명한 웹툰이 나오는 검증된 길은 black-forest-labs 의 **Gradio Space API** 다.
#       1) POST {space}/gradio_api/call/infer  → event_id
#       2) GET  {space}/gradio_api/call/infer/{event_id} → SSE 'event: complete' + data[{url}]
#       3) GET  {url} (Authorization 헤더) → 그림 바이트 → 1920×1080
#   · 토큰이 없거나 실패하면 기존 무료(Pollinations)로 그대로 폴백한다.
HF_SPACE = "https://black-forest-labs-flux-1-schnell.hf.space"
HF_MODEL = "black-forest-labs/FLUX.1-schnell"
HF_CALL_URL = HF_SPACE + "/gradio_api/call/infer"
HF_W, HF_H = 1024, 576
HF_STEPS = 4
HF_TIMEOUT = 120
HF_TRY = 4
HF_MAX_WAIT = 60.0
HF_UA = "HistoryMaker/2.3.1"


def _retry_secs(text):
    m = re.search(r"retry after\s*(\d+)\s*s", str(text or ""), re.I)
    return float(m.group(1)) if m else 0.0


class _RateLimited(Exception):
    """무료 한도(1장/45초) — 본문이 알려 준 대기 시간만큼 쉬고 다시 시도한다."""

    def __init__(self, wait):
        Exception.__init__(self, "rate limited")
        self.wait = float(wait or FREE_AI_GAP)


_pace_lock = threading.Lock()
_pace_last = [0.0]


def _ai_gap_wait(gap=FREE_AI_GAP, should_stop=None):
    """직전 요청 시작으로부터 gap초가 지날 때까지 기다린다. 정지 요청되면 False."""
    while True:
        with _pace_lock:
            left = float(gap) - (time.time() - _pace_last[0])
        if left <= 0:
            return True
        if should_stop and should_stop():
            return False
        time.sleep(min(left, 1.0))


def _ai_mark():
    with _pace_lock:
        _pace_last[0] = time.time()


def _ai_sleep(secs, should_stop=None):
    end = time.time() + max(0.0, float(secs))
    while time.time() < end:
        if should_stop and should_stop():
            return False
        time.sleep(min(1.0, end - time.time()))
    return True


FREE_COLOR = ("vibrant balanced colors, crisp detail, natural skin tones, epic scale, "
              "full-frame edge-to-edge composition, no frame or border")
# FLUX 는 부정어(no ...)를 거의 듣지 않고, 프롬프트가 길수록 주인공·시대 고증을 흘린다.
# 그래서 무료 모드 전용으로 "짧고 초점 맞는" 화풍 문구를 따로 둔다(2026-12 실제 확인).
# v2.2.9 — 유화(oil painting)를 뺐고, v2.3.6에서 '밝은 현대 다큐 일러스트'로 갈았다.
#   ※ 'film still'(영화 스틸)은 FLUX 가 영화 필름 두 칸으로 그려 버려 쓰지 않는다 — 'photograph' 로 쓴다.
FREE_STYLE = ("modern Korean historical documentary illustration, clear detailed realism, "
              "clean editorial digital painting, natural human proportions, expressive warm lighting, "
              "not photorealistic, clean uncluttered composition")
FREE_STYLE_WORLD = ("modern historical documentary illustration, clear detailed realism, "
                    "clean editorial digital painting, natural human proportions, "
                    "coherent period costumes, not photorealistic, "
                    "clean uncluttered composition")
# v2.3.9 — 한국사 장면에는 일본·유럽·현대 요소 금지(KOREA_NEGATIVE), 모든 장면에 얼굴 뭉개짐 금지(FACE_NEGATIVE).
#   문구 순서는 그대로 두고 중간에 끼워 넣어 마지막 'no cartoon' 자리를 지킨다(화면·시험이 기대는 자리).
FREE_GUARD = ("authentic ancient Korean armor, traditional hanbok, "
              "period-accurate weapons: bows, swords, spears; "
              "no western hats, no eyeglasses, no modern objects or buildings, "
              + KOREA_NEGATIVE + ", " + FACE_NEGATIVE + ", "
              "no text, no watermark, no cartoon")
FREE_GUARD_WORLD = ("authentic ancient armor and period costumes, "
                    "period-accurate weapons: bows, spears, swords, halberds; "
                    "no western hats of later eras, no eyeglasses, no modern buildings, "
                    "no cars, no firearms, no modern objects, " + FACE_NEGATIVE + ", "
                    "no text, no watermark, no CGI, no cartoon")
KOREA_HINTS = ("korea", "korean", "joseon", "goguryeo", "goryeo", "silla", "baekje",
               "balhae", "gaya", "hanseong", "hanyang", "seoul", "gyeongju", "pyongyang",
               # v2.3.20 — 한국어 장면 설명·검색어도 한국사 신호로 본다
               #   (전에는 영문만 봤다 → 한글만 있는 장면이 세계사 취급을 받았다)
               "한국", "조선", "고구려", "백제", "신라", "가야", "고려", "발해", "한양", "한성",
               "경성", "궁궐", "사극", "한복", "임진", "병자", "세종", "이순신", "광개토",
               "을지문덕", "광해군", "인조", "인경궁", "경복궁", "창덕궁", "창경궁", "경희궁")
KOREA_LOOK = ("authentic pre-modern Korean historical drama setting "
              "(Goguryeo, Silla, Baekje, Goryeo, Joseon), East Asian Korean faces, "
              "Korean lamellar armor and hanbok robes, period Korean hairstyle, "
              "only traditional Korean hanok architecture: giwa tiled roofs, wooden columns, "
              "stone walls, dirt roads, open countryside, no modern city or power line")
WORLD_LOOK = ("authentic ancient historical setting, period-accurate costumes, "
              "architecture and objects of that exact era and region")
# v2.3.3 — 세계사 지역별 고증. 전에는 세계사에도 'East Asian historical drama'·'Korean'·
#   'East Asian facial features'를 씌워, 고대 이집트 파라오가 검은 갑옷 입은 동양 여자로 나왔다.
REGION_KOREA = "korea"
REGION_HINTS = {
    "korea": KOREA_HINTS + ("한국", "조선", "고구려", "백제", "신라", "가야", "고려", "한양",
                            "삼국", "경무대", "훈민정음", "임진", "병자", "세종", "이순신",
                            "을지문덕", "광개토", "정조", "영조", "태조"),
    "egypt": ("egypt", "egyptian", "pharaoh", "nile", "pyramid", "sphinx", "ramses", "ramesses",
              "hieroglyph", "cleopatra", "luxor", "thebes", "sarcophagus", "mummy", "nubian",
              "이집트", "파라오", "람세스", "피라미드", "나일", "클레오파트라", "투탕카멘",
              "스핑크스", "미라"),
    "china": ("china", "chinese", "han dynasty", "tang dynasty", "song dynasty", "ming dynasty",
              "qing dynasty", "silk road", "forbidden city", "terracotta", "confucius", "qin shi",
              "중국", "한나라", "당나라", "명나라", "청나라", "진시황", "장안", "공자", "만리장성"),
    "japan": ("japan", "japanese", "samurai", "edo", "tokugawa", "shogun", "kyoto", "meiji",
              "일본", "사무라이", "에도", "도쿠가와", "교토", "메이지"),
    "rome": ("rome", "roman", "caesar", "legion", "gladiator", "colosseum", "greek", "greece",
             "athens", "sparta", "byzantine", "trojan", "alexander", "로마", "그리스", "카이사르",
             "콜로세움", "비잔틴", "알렉산더", "아테네", "스파르타"),
    "islam": ("ottoman", "persian", "arab", "islamic", "mesopotamia", "babylon", "sumer",
              "assyria", "turkish", "mughal", "suleiman", "오스만", "페르시아", "아랍",
              "메소포타미아", "바빌론", "무굴"),
    "europe": ("medieval", "europe", "european", "england", "france", "spain", "german", "viking",
               "knight", "castle", "crusade", "renaissance", "britain", "napoleon", "중세", "유럽",
               "영국", "프랑스", "독일", "바이킹", "기사", "십자군", "나폴레옹", "로마제국"),
    "americas": ("aztec", "maya", "inca", "mexico", "peru", "아즈텍", "마야", "잉카"),
}
REGION_LOOK = {
    "egypt": ("authentic ancient Egyptian setting, Egyptian people with sun-bronzed skin and black "
              "kohl-lined eyes, white linen kilts and pleated dresses, broad beaded collars, nemes "
              "headdress for royalty, bronze and gold jewelry, hieroglyph-carved sandstone temples, "
              "painted tomb walls, date palms, Nile reeds, desert cliffs"),
    "china": ("authentic ancient Chinese imperial setting, Chinese Han faces, silk hanfu robes, "
              "lacquered lamellar armor, queue-free topknots, red timber columns, tiled palace roofs, "
              "papermaking and porcelain props, misty mountains and rice fields"),
    "japan": ("authentic feudal Japanese setting, Japanese faces, kimono and hakama, samurai lamellar "
              "armor with horned kabuto, tatami rooms, shoji screens, cypress and stone-lantern gardens"),
    "rome": ("authentic ancient Roman setting, Mediterranean and Italian faces, wool togas and tunics, "
              "bronze lorica segmentata armor, red-crested helmets, marble columns and forums, "
              "laurel wreaths, amphorae, dry cypress hills"),
    "islam": ("authentic medieval Middle Eastern and Persian setting, Middle Eastern faces, turbans and "
              "kaftans, curved swords, glazed mosaic tilework, domed bazaars, desert caravans"),
    "europe": ("authentic medieval European setting, European faces, wool tunics and chain-mail with "
               "great helms, stone castles with arrow slits, timber-framed towns, candlelit halls"),
    "americas": ("authentic pre-Columbian Mesoamerican setting, Indigenous American faces, cotton and "
                 "feather cloaks, jade and gold ornaments, stepped stone pyramids, jungle highlands"),
    "world": ("authentic historical setting of that exact era and region, period-accurate costumes, "
              "armor, architecture and everyday objects from that place and century"),
}
REGION_PEOPLE = {
    "korea": "Korean", "egypt": "Egyptian", "china": "Chinese", "japan": "Japanese",
    "rome": "Roman", "islam": "Middle Eastern", "europe": "European", "americas": "Indigenous",
    "world": "",
}
# 세계사 인물 장면용 짧은 고증 (프롬프트 길이 제한 700자를 넘지 않게)
REGION_LOOK_SHORT = {
    "egypt": "authentic ancient Egyptian linen kilt, broad collar, kohl-lined eyes, sandstone wall",
    "china": "authentic ancient Chinese silk robes, lacquered palace, Chinese faces",
    "japan": "authentic feudal Japanese kimono, tatami and shoji, Japanese faces",
    "rome": "authentic ancient Roman toga and bronze armor, marble columns",
    "islam": "authentic medieval Middle Eastern turban and kaftan, mosaic tile wall",
    "europe": "authentic medieval European wool tunic and chain mail, stone castle",
    "americas": "authentic pre-Columbian cotton and feather cloak, stepped stone pyramid",
    "world": "authentic period costume and setting of that era and region",
}
# 얼굴 생김새 — 'East Asian'을 모든 시대에 붙이지 않는다
REGION_FACES = {
    "korea": "detailed realistic Korean facial features",
    "egypt": "detailed realistic Egyptian facial features, brown skin",
    "china": "detailed realistic Chinese facial features",
    "japan": "detailed realistic Japanese facial features",
    "rome": "detailed realistic Mediterranean facial features",
    "islam": "detailed realistic Middle Eastern facial features",
    "europe": "detailed realistic European facial features",
    "americas": "detailed realistic Indigenous American facial features",
    "world": "detailed realistic facial features of that era and region",
}
# 세계사에서 절대 섞이면 안 되는 것 (지역을 바꿔 넣는다)
WRONG_REGION_GUARD = {
    "egypt": "no East Asian armor, no Chinese helmet, no Japanese kimono, no European plate armor",
    "china": "no Egyptian headdress, no Roman armor, no Japanese kimono",
    "japan": "no Chinese palace, no Egyptian headdress, no European plate armor",
    "rome": "no East Asian armor, no Egyptian headdress, no medieval plate armor",
    "islam": "no East Asian armor, no European plate armor",
    "europe": "no East Asian armor, no Egyptian headdress",
    "americas": "no European armor, no East Asian armor",
    "world": "",
}
# 근현대 편(개항기·일제강점기·6·25·1960~2000년대)에는 갑옷·한옥 가드를 걸으면 안 된다.
MODERN_LOOK = ("authentic 20th century Korean setting, period-accurate clothing "
               "and streets of that decade, East Asian Korean faces, real locations, "
               "bright overcast daylight, clean clear view")
# 인물 장면용 짧은 문구 (v2.3.9 — 900자 안에 금지 문구까지 들어가게)
MODERN_LOOK_SHORT = ("authentic 20th century Korean setting, period-accurate clothing, "
                     "East Asian Korean faces, real locations")
FREE_GUARD_MODERN = ("period-accurate 20th century detail, no fantasy armor, no anachronistic props, "
                     + KOREA_NEGATIVE + ", " + FACE_NEGATIVE + ", "
                     "no text, no lettering, no watermark, no CGI, no cartoon")
MODERN_HINTS = ("japanese occupation", "korean war", "colonial", "steam locomotive", "tram",
                "19th century", "20th century", "modern seoul", "modern city",
                "1900", "1910", "1920", "1930", "1940", "1950", "1960", "1970",
                "1980", "1990", "2000", "일제", "개항", "근대", "분단", "6·25", "전쟁기")
MODERN_CATEGORIES = ("korea_case", "korea_novel", "korea_city")

# v2.3.4 — 연도 고증. 장면 제목·설명에 연도가 있으면 프롬프트 맨 앞에 'the year 1418'을 박고,
#   그 시대에 없던 물건을 금지 문구로 막는다(현대물·시대 착오 방지).
_YEAR_RE = re.compile(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)\s*년?")
ANACHRONISM_ANCIENT = ("no wristwatch, no plastic, no electric light, no glass window pane, "
                       "no concrete building, no printed poster")
ANACHRONISM_MODERN = ("no smartphones, no flat-screen displays, no signage of later decades")


def era_year(*texts):
    """장면 문구에서 연도를 꺼낸다('1418'). 없으면 빈 문자열."""
    for t in texts or []:
        m = _YEAR_RE.search(str(t or ""))
        if m:
            return m.group(1)
    return ""

# 인물 장면은 원거리 전신 대신 얼굴이 또렷한 클로즈업·반신을 쓴다(뒷모습·뭉개진 얼굴 방지).
# 주인공 → 얼굴 → 시대·지역 → 화풍 → 금지 순서로 짧게 쓴다(길면 주인공을 잊고 '예쁜 얼굴'만 그린다).
# v2.3.6 — 인물 장면도 '정면 증명사진 클로즈업'이 아니라 사건·건축·풍경이 보이는 넓은 그림으로.
#   (콘택트시트 12칸 중 5칸이 맥락 없는 인물 정면 클로즈업이던 지적)
# v2.3.9 — 무료 확산 모델은 넓은 그림 속 작은 실사 얼굴을 100% 뭉개다(성재님 "왜 사람 얼굴이 뭉개져 있어").
#   그래서 원경 인물은 얼굴을 묘사하지 않고 뒷모습·측면 실루엣으로 두고, 사건·건축·유물·풍경이 그림을 채운다.
PERSON_FRAMING = ("full scene visible, the person small in the frame, architecture and landscape "
                  "fill the picture, figure seen from behind or in side profile, "
                  "no face detail, not staring at the viewer")
PERSON_FRAMING_WIDE = ("medium shot within the scene, waist-up figure, natural three-quarter view, "
                       "calm natural expression, looking toward the scene rather than at the viewer")
# 인물을 아예 빼는 대체 구도 — 얼굴이 두 번 뭉개지면 이쪽으로 넘어간다(유물·건축·풍경).
NO_PERSON_FRAMING = ("wide view of the place itself, architecture, landscape and period objects "
                     "fill the picture, distant anonymous figures at most, no faces, "
                     "no portraits, clean editorial documentary composition")
PERSON_LEAD = "wide documentary illustration of this historical scene: %s"
PERSON_LEAD_MEDIUM = "medium-shot documentary illustration of this historical scene: %s"
KOREA_LOOK_SHORT = ("authentic pre-modern Korean historical drama setting, traditional Korean hanbok "
                    "(jeogori and chima), period Korean hairstyle, hanok giwa tiled roof")
WORLD_LOOK_SHORT = "authentic ancient armor and period costumes"
FREE_STYLE_SHORT = ("clear detailed documentary illustration, soft natural shadows, "
                    "clean readable composition")
FREE_STYLE_SHORT_WORLD = FREE_STYLE_SHORT
# v2.3.9 — 인물 장면용 짧은 가드. 한국사면 기모노·유럽 성·현대 원룸, 모든 장면에 얼굴 뭉개짐 금지.
FREE_GUARD_SHORT = ("no western hats, no eyeglasses, no modern objects, "
                    + KOREA_NEGATIVE_SHORT + ", " + FACE_NEGATIVE_SHORT + ", "
                    "no text, no watermark, no cartoon")
# 세계사 인물 장면용 짧은 가드 (780자 안에 지역 고증이 살아남게)
FREE_GUARD_SHORT_WORLD = ("period-accurate costume, no modern objects, "
                          + FACE_NEGATIVE_SHORT + ", no text, no watermark, no cartoon")
FREE_GUARD_MODERN_SHORT = ("period-accurate 20th century detail, no fantasy armor, "
                           + KOREA_NEGATIVE_SHORT + ", " + FACE_NEGATIVE_SHORT + ", "
                           "no text, no watermark, no cartoon")
FREE_STYLE_SHORT_KOREA = ("clean editorial Korean documentary illustration, natural proportions")
FREE_STYLE_SHORT_EDITORIAL = ("clean editorial documentary illustration, natural proportions")
PERSON_PROMPT_LIMIT = 1250     # v2.3.20 — 한복·전통 복식·금지 문구 보강으로 900 → 1250(금지·복식 문구는 끝까지 보존)
# 인물 성별 — 주인공 이름만으로는 FLUX 가 여성 얼굴을 자주 그린다(장수·왕이 여성으로 나옴)
FEMALE_WORDS = ("queen", "princess", "empress", "woman", "women", "girl", "lady", "mother",
                "wife", "daughter", "sister")
FEMALE_WORDS_KO = ("여왕", "왕후", "부인", "여인", "소녀", "공주", "모친", "아낙")
MALE_WORDS = ("general", "king", "soldier", "warrior", "emperor", "commander", "admiral",
              "prince", "monk", "scholar", "peasant", "archer", "cavalry", "noble", "official",
              "captain", "warlord", "merchant", "blacksmith", "farmer", "father", "boy",
              "man", "men", "troops", "army")
MALE_WORDS_KO = ("장수", "장군", "병사", "군사", "왕", "임금", "대왕", "황제", "제독", "선비",
                 "승려", "신하", "소년", "사내", "아버지")
PERSON_WORDS = ("general", "king", "queen", "soldier", "warrior", "emperor", "commander",
                "admiral", "prince", "princess", "monk", "scholar", "peasant", "archer",
                "cavalry", "troops", "army", "noble", "official", "captain", "warlord",
                "merchant", "blacksmith", "farmer", "mother", "father", "child",
                "girl", "boy", "lady", "woman", "women", "man", "men", "people", "crowd",
                "portrait", "face")
PERSON_WORDS_KO = ("장수", "장군", "병사", "군사", "왕", "임금", "대왕", "황제", "제독",
                   "인물", "귀족", "선비", "승려", "백성", "농민", "여인", "소년", "소녀",
                   "노인", "신하", "초상", "얼굴", "사람")
# 유물·건축만 나오는 장면(검·갑옷·탑·지도)은 얼굴 클로즈업을 걸지 않는다
OBJECT_WORDS = ("artifact", "artefact", "relic", "sword", "armor", "helmet", "crown",
                "pottery", "vase", "statue", "temple", "pagoda", "map", "tomb", "coin",
                "seal", "scroll", "manuscript", "fortress wall", "well", "bridge", "gate")
OBJECT_WORDS_KO = ("유물", "검", "갑옷", "투구", "금관", "도자기", "항아리", "불상", "탑",
                   "비석", "지도", "고분", "무덤", "유적", "건축")
_PERSON_RE = re.compile(r"\b(" + "|".join(sorted(PERSON_WORDS, key=len, reverse=True)) +
                        r")(?:s|es)?\b", re.I)
_OBJECT_RE = re.compile(r"\b(" + "|".join(sorted(OBJECT_WORDS, key=len, reverse=True)) +
                        r")(?:s|es)?\b", re.I)
# 인물 장면에서 지우는 '멀리서 찍은' 구도 문구 — 클로즈업 지시와 싸우지 않게
_WIDE_SHOTS = ("wide establishing shot", "wide establishing", "wide shot", "long shot",
               "full-body shot", "full body shot", "full-body", "full body",
               "aerial view", "bird's-eye view", "seen from behind", "from behind",
               "back view", "rear view", "distant view")


def has_person(text):
    """장면 설명에 사람(장수·병사·왕·인물 등)이 나오는지. 나오면 얼굴 클로즈업을 먼저 박는다."""
    t = re.sub(r"\bno (?:people|persons?|humans?)\b", "", str(text or ""), flags=re.I)
    if _PERSON_RE.search(t):
        return True
    return any(k in t for k in PERSON_WORDS_KO)


def _era(base, ko_text, category=""):
    """고대·중세 한국사(ancient) / 근현대 한국(modern) / 그 밖 세계사(world)."""
    cat = str(category or "").strip().lower()
    low = (str(base or "") + " " + str(ko_text or "")).lower()
    if cat in MODERN_CATEGORIES or any(k in low for k in MODERN_HINTS):
        return "modern"
    if cat == "korea_history" or any(k in low for k in KOREA_HINTS):
        return "ancient"
    return "world"


def _region(base, ko_text, category="", era=""):
    """세계사 지역 — 이집트·중국·로마·유럽 등 (v2.3.3).

    전에는 세계사에도 'Korean'/'East Asian'을 붙여 고대 이집트 파라오가 중국 갑옷을 입었다.
    """
    if era in ("ancient", "modern"):
        return REGION_KOREA
    cat = str(category or "").strip().lower()
    if cat.startswith("korea"):
        return REGION_KOREA
    low = (str(base or "") + " " + str(ko_text or "")).lower()
    best, best_n = "world", 0
    for name, words in REGION_HINTS.items():
        n = sum(1 for w in words if w in low)
        if n > best_n:
            best, best_n = name, n
    return best


def _is_object_scene(base, ko_text):
    """유물·건축 그림(검·갑옷·탑·지도)인지 — 한국어 제목만으로 인물 클로즈업을 걸지 않게."""
    return bool(_OBJECT_RE.search(base)) or any(k in ko_text for k in OBJECT_WORDS_KO)


def _person_base(base):
    """인물 장면 설명에서 원거리 구도 문구를 지운다(클로즈업 지시가 이기게)."""
    b = base
    for w in _WIDE_SHOTS:
        b = re.sub(r"\b" + re.escape(w) + r"\b", "", b, flags=re.I)
    b = re.sub(r"\s*,\s*,", ",", b)
    b = re.sub(r"\s+", " ", b).strip(" ,.;")
    return b


PLURAL_WORDS = ("soldiers", "warriors", "troops", "men", "women", "people", "crowd",
                "generals", "refugees", "villagers", "children", "boys", "girls", "armies")
# FLUX 는 인물 이름(을지문덕·세종)을 모른다 — 'ancient Korean general' 같은 역할을 앞에 세워야
# 남자 장수로 그린다(이름만 주면 한국 사극의 예쁜 여성 얼굴을 그렸다, 2026-12 확인).
ROLE_MAP = (("general", "general"), ("king", "king"), ("soldier", "soldier"),
            ("warrior", "warrior"), ("emperor", "emperor"), ("commander", "commander"),
            ("admiral", "admiral"), ("prince", "prince"), ("queen", "queen"),
            ("princess", "princess"), ("monk", "Buddhist monk"), ("scholar", "scholar"),
            ("peasant", "peasant"), ("archer", "archer"), ("noble", "nobleman"),
            ("official", "official"), ("merchant", "merchant"),
            ("blacksmith", "blacksmith"), ("farmer", "farmer"),
            ("장군", "general"), ("장수", "general"), ("병사", "soldier"), ("왕", "king"),
            ("임금", "king"), ("대왕", "king"), ("황제", "emperor"), ("제독", "admiral"),
            ("선비", "scholar"), ("승려", "Buddhist monk"), ("농민", "farmer"))


def _role(text, era="ancient", region=""):
    """장면 설명→ 'ancient Egyptian general' 같은 역할 문구(FLUX 가 알아듣는 말).

    v2.3.3 — 지역을 붙인다. 전에는 세계사에도 'Korean'을 붙였다.
    """
    t = str(text or "")
    low = t.lower()
    who = REGION_PEOPLE.get(region or "", "")
    prefix = ("ancient " if era == "ancient" else "") + (who + " " if who else "")
    for key, role in ROLE_MAP:
        if key.isascii():
            if re.search(r"\b%s(?:s|es)?\b" % re.escape(key), low):
                return (prefix + role).strip()
        elif key in t:
            return (prefix + role).strip()
    return ""


def _gender_desc(text, region=""):
    """주인공이 남성·여성인지 — FLUX 가 장수·왕을 여성으로 그리는 일을 줄인다.

    여러 명이 주인공인 장면('Tang soldiers charging…')에는 성별을 붙이지 않는다.
    v2.3.3 — 'adult Korean man' 고정을 풀고 지역을 따른다.
    """
    t = str(text or "")
    low = t.lower()
    if any(re.search(r"\b%s\b" % re.escape(w), low) for w in PLURAL_WORDS):
        return ""
    who = REGION_PEOPLE.get(region or "", "")
    base = "adult %s" % (who + " " if who else "")
    if any(w in low for w in FEMALE_WORDS) or any(w in t for w in FEMALE_WORDS_KO):
        return base + "woman"
    if (any(re.search(r"\b%s(?:s)?\b" % re.escape(w), low) for w in MALE_WORDS)
            or any(w in t for w in MALE_WORDS_KO)):
        return base + "man"
    return ""


_YEAR_ANCHOR_RE = re.compile(r"^the year\s+(?:\d{3,4}|\d{1,2}(?:st|nd|rd|th) century)\b[^,]{0,60},\s*",
                            re.I)


def _strip_year_anchor(base):
    """맨 앞 'the year 1418 in Joseon Korea,' 를 장면 설명에서 떼어 낸다.

    v2.3.6 — v2.3.4가 연도를 맨 앞에 박으면서, 이 문구가 인물 주어로 잡혀
    'close-up portrait of the year 1418 in Joseon Korea' 같은 그림이 나왔다.
    """
    b = _YEAR_ANCHOR_RE.sub("", str(base or "")).strip()
    return b or str(base or "")


def _split_subject(base):
    """장면 설명 → (첫 절=인물·주제, 나머지). FLUX 는 맨 앞 단어를 가장 세게 듣는다.

    'General Eulji Mundeok on the fortress wall, Sui soldiers crossing below' →
    ('General Eulji Mundeok on the fortress wall', 'Sui soldiers crossing below')
    """
    parts = [p.strip() for p in str(base or "").split(",") if p.strip()]
    if not parts:
        return "a historical Korean figure", ""
    subject = parts[0]
    # 첫 토막이 '배경·시대'면 사람이 나오는 토막을 주어로 쓴다 (v2.3.6)
    if not has_person(subject):
        for q in parts[1:4]:
            if has_person(q):
                subject = q
                parts = [q] + [x for x in parts if x is not q]
                break
    if len(subject) > 150:                     # 너무 길면 주어만 남긴다
        subject = subject[:150].rsplit(" ", 1)[0]
    return subject, ", ".join(parts[1:])


def _fit_prompt(head, base, style, color, guard, limit=1400):
    """한 줄 프롬프트 조립 — 길면 장면 설명→색→화풍 순으로 줄이고 시대·얼굴 가드(마지막)는 남긴다.

    v2.3.9 — 전에는 길면 `p[:limit]` 로 잘라 **맨 뒤 금지 문구가 잘려 나갔다**.
      이제 금지 문구는 무조건 끝에 남기고, 모자라면 주어(head)와 배경 설명을 줄인다.
    """
    def build(b, c, s, h=None):
        return ". ".join(x for x in (head if h is None else h, b, s, c, guard) if x)

    parts = [x.strip() for x in str(base or "").split(",") if x.strip()]
    cparts = [x.strip() for x in str(color or "").split(",") if x.strip()]
    sparts = [x.strip() for x in str(style or "").split(",") if x.strip()]
    p = build(", ".join(parts), ", ".join(cparts), ", ".join(sparts))
    if len(p) <= limit:
        return p.rstrip(" .,")
    # v2.3.9 — 줄이는 순서: 색 → 화풍 → 배경 설명(뒤에서부터). **장면 설명 첫 토막은 마지막까지 지킨다.**
    #   (금지 문구가 길어지면서 정작 '무엇을 그릴지'가 통째로 잘리던 문제)
    while cparts and len(p) > limit:
        cparts.pop()
        p = build(", ".join(parts), ", ".join(cparts), ", ".join(sparts))
    while sparts and len(p) > limit:
        sparts.pop()
        p = build(", ".join(parts), ", ".join(cparts), ", ".join(sparts))
    while len(parts) > 1 and len(p) > limit:
        parts.pop()
        p = build(", ".join(parts), ", ".join(cparts), ", ".join(sparts))
    if len(p) > limit and guard:
        over = len(p) - limit + 2
        head2 = head[:max(0, len(head) - over)].rsplit(" ", 1)[0] if over < len(head) else ""
        p = build(", ".join(parts), ", ".join(cparts), ", ".join(sparts), h=head2)
    return p.rstrip(" .,")


def free_ai_prompt(scene, i=0, category="", mode="", preset="", strict=False, no_people=False,
                   variant=0):
    """장면 → 무료 AI 그림 프롬프트(한 줄 영문). 사진 검색이 아니라 '그림'을 그린다.

    FLUX 는 앞쪽 단어를 더 세게 듣기 때문에 ①화풍·구도 ②시대·지역 ③장면 ④색 순으로 쓴다.
    'no ...' 부정어는 약하게 듣지만, 한국사 장면에 일본 기모노·유럽 성·현대 원룸이 섞이는 것을
    막는 데는 효과가 있어 v2.3.9부터 한국사 장면에 강제로 붙인다.

    strict=True   — 자동 검수에서 불량 판정을 받았을 때: 더 단순한 구도 + 금지 문구 강화.
    no_people=True — 얼굴이 두 번 뭉개졌을 때: 사람을 빼고 건축·유물·풍경으로.
    variant>0      — v2.3.15: 같은 장면의 다른 구도를 덧붙여 중복 그림을 피한다.
    """
    p = _free_ai_prompt_core(scene, i, category, mode, preset, strict, no_people)
    return variant_prompt(p, variant) if variant else p


def _free_ai_prompt_core(scene, i=0, category="", mode="", preset="", strict=False, no_people=False):
    if story_mod.is_story(mode):
        return story_mod.webtoon_prompt(scene, i, preset)
    if story_mod.is_chart(mode):
        return ""
    if story_mod.is_health(mode):
        return ""
    if story_mod.is_sleep(mode):
        # v2.3.23 — 수면 배경 전용: 역사·인물 고증 문구를 붙이지 않고 완성된 프롬프트를 그대로 쓴다
        base = re.sub(r"\s+", " ", (scene.get("imagePromptEn") or "").strip())
        if not base:
            base = "calm night landscape, soft moonlight, mist, no people, no faces, no text"
        return base[:760]
    if story_mod.is_infographic(mode):
        # v2.3.28 — 인포그래픽 다큐: 고정 웹툰/다큐 일러스트 화풍을 맨 앞에 박은 프롬프트
        from . import infographic as info_mod
        return info_mod.free_prompt(scene, i)
    base = re.sub(r"\s+", " ", (scene.get("imagePromptEn") or "").strip())
    if not base:
        base = re.sub(r"\s+", " ", str(scene.get("keyword_en") or scene.get("heading") or "historical scene")).strip()
    # '16:9 widescreen cinematic composition' 은 그림 안에 액자를 그리게 만든다 → 전폭 구도로 바꾼다
    base = base.replace("16:9 widescreen cinematic composition", "full-frame edge-to-edge composition")
    ko_text = " ".join([str(scene.get("keyword_ko") or ""), str(scene.get("heading") or "")]).lower()
    cat = category or scene.get("category") or ""
    era = _era(base, ko_text, cat)
    region = _region(base, ko_text, cat, era)
    # v2.3.6 — 대낮 자연광을 프롬프트 맨 앞에 박는다. 밤·화재 장면만 그 순간의 빛을 쓴다.
    night = is_night_scene(ko_text, base, scene.get("heading") or "", scene.get("keyword_en") or "")
    light = NIGHT_LOOK if night else BRIGHT
    if era == "modern":
        look, style, guard = MODERN_LOOK, FREE_STYLE, FREE_GUARD_MODERN
        look_short, style_short = MODERN_LOOK_SHORT, FREE_STYLE_SHORT_KOREA
        guard_short = FREE_GUARD_MODERN_SHORT
        faces = REGION_FACES[REGION_KOREA]
    elif era == "ancient":
        look, style, guard = KOREA_LOOK, FREE_STYLE, FREE_GUARD
        look_short, style_short = KOREA_LOOK_SHORT, FREE_STYLE_SHORT_KOREA
        guard_short = FREE_GUARD_SHORT
        faces = REGION_FACES[REGION_KOREA]
    else:
        # v2.3.3 — 세계사는 지역 고증을 따른다(이집트·로마·중국·유럽…)
        look = REGION_LOOK.get(region) or REGION_LOOK["world"]
        look_short = REGION_LOOK_SHORT.get(region) or REGION_LOOK["world"]
        style, style_short = FREE_STYLE_WORLD, FREE_STYLE_SHORT_EDITORIAL
        wrong = WRONG_REGION_GUARD.get(region) or ""
        guard = FREE_GUARD_WORLD + (", " + wrong if wrong else "")
        guard_short = FREE_GUARD_SHORT_WORLD + (", " + wrong if wrong else "")
        faces = REGION_FACES.get(region) or REGION_FACES["world"]
    # v2.3.16 — 실사 시네마틱(기본)이면 무료 모델에도 '영화 스틸' 화풍을 준다
    if is_cinematic():
        style = FREE_CINEMATIC if era in ("modern", "ancient") else FREE_CINEMATIC_WORLD
        style_short = FREE_CINEMATIC_SHORT
    if strict:
        # 검수 불량 → 단순한 구도로 다시, 금지 문구는 더 세게
        style_short = (FREE_CINEMATIC_SHORT if is_cinematic() else
                       "clean simple editorial illustration, one clear subject, "
                       "natural proportions, not photorealistic")
        guard = guard + ", " + FACE_NEGATIVE
        guard_short = guard_short + ", " + FACE_NEGATIVE_SHORT
    # v2.3.4 — 연도가 있으면 맨 앞에 못 박고, 그 시대에 없던 물건을 금지한다
    year = era_year(ko_text, base, scene.get("heading") or "")
    if year:
        anchor = "the year %s, " % year
        look = anchor + look
        look_short = anchor + look_short
        anti = ", " + (ANACHRONISM_MODERN if era == "modern" else ANACHRONISM_ANCIENT)
        guard = guard + anti
        guard_short = guard_short + anti
    # v2.3.9 — 한국사 장면의 '성/성벽'은 한국 산성으로 바꿔 쓴다(FLUX 가 유럽 성을 그리는 문제)
    if region == REGION_KOREA and era != "world":
        fixed_base = korea_landmarks(base)
        if fixed_base != base:
            base = fixed_base
    # 인물 판정: 영문 장면 설명을 우선하고, 한국어 제목만 걸린 경우엔 유물·건축 장면을 뺀다
    person = (has_person(base) or (has_person(ko_text) and not _is_object_scene(base, ko_text)))
    if person and no_people:
        person = False

    if person:
        subject, rest = _split_subject(_person_base(_strip_year_anchor(base)))
        desc = _gender_desc(subject + " " + ko_text, region)
        role = _role(subject + " " + ko_text, era, region)
        who = subject
        if desc:
            who = "%s, %s" % (who, desc)
        if role and role.lower() not in who.lower():
            who = "%s %s, %s" % ("an" if role[:1].lower() in "aeiou" else "a", role, who)
        # 5장면에 1번만 조금 가까이 — 나머지는 사건·건축·풍경이 보이는 넓은 그림
        close = (i % 5 == 4) and not no_people
        head = (PERSON_LEAD_MEDIUM if close else PERSON_LEAD) % who
        light_p = "warm firelight and moonlight" if night else "bright natural daylight"
        # v2.3.9 — 원경 인물은 얼굴을 묘사하지 않는다(무료 모델이 뭉갠다).
        #   얼굴은 뒤·4분의3 각도로 두고, 얼굴 묘사 문구는 가까운 컷에만 넣는다.
        framing = PERSON_FRAMING_WIDE if close else PERSON_FRAMING
        # v2.3.20 — 시대·복식(look_short)을 주인공 바로 뒤에 둔다(줄일 때 마지막까지 남게)
        bits = [look_short, framing, light_p]
        if close:
            bits.append(faces)
        face = ". ".join(x for x in bits if x)
        rest = rest[:80].rstrip(" ,.;")        # 배경 설명은 한 토막만(구도가 넓어지지 않게)
        body = "%s. %s" % (face, rest) if rest else face
        return _fit_prompt(head, body, style_short, "", guard_short,
                           limit=PERSON_PROMPT_LIMIT)

    shot = str(scene.get("shot") or SHOTS[i % len(SHOTS)]).strip()
    if no_people:
        # 얼굴이 두 번 뭉개졌을 때: 사람 빼고 건축·유물·풍경으로
        return _fit_prompt(light + ", " + look, NO_PERSON_FRAMING + ". " + base,
                           "%s, %s" % (style_short, shot),
                           "no people, no faces, no portraits",
                           guard_short + ", no people, no faces, no portraits",
                           limit=PERSON_PROMPT_LIMIT)
    return _fit_prompt(light + ", " + look, base, "%s, %s" % (style, shot), FREE_COLOR, guard)


def free_ai_url(prompt, seed=None, width=FREE_AI_W, height=FREE_AI_H, model=FREE_AI_MODEL):
    # ※ referrer 파라미터는 넣지 않는다 — 넣으면 응답 CDN 캐시가 프롬프트를 무시하고
    #   엉뚱한 사진(다른 화면)을 'HIT'로 돌려줬다(2026-12 실제 확인). 빼면 매번 새로 그린다.
    params = {"width": int(width), "height": int(height), "model": model,
              "nologo": "true", "enhance": "false"}
    if seed is not None:
        params["seed"] = int(seed) % 2147483647
    return FREE_AI_URL + urllib.parse.quote(prompt, safe="") + "?" + urllib.parse.urlencode(params)


def _fetch_ai(url, timeout=FREE_AI_TIMEOUT):
    """무료 AI 그림 1장 요청 → 원본 바이트. 한도·일시 장애는 _RateLimited 로 알린다."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "image/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            raw = r.read()
    except urllib.error.HTTPError as ex:
        text = ""
        try:
            text = ex.read()[:400].decode("utf-8", "replace")
        except Exception:
            pass
        if ex.code in (402, 429):
            raise _RateLimited(_retry_secs(text) or FREE_AI_GAP)
        if ex.code in (500, 502, 503, 504):
            raise _RateLimited(_retry_secs(text) or 12.0)
        raise RuntimeError("HTTP %d %s" % (ex.code, re.sub(r"\s+", " ", text)[:80]))
    if not ctype.startswith("image/"):
        raise RuntimeError("그림이 아닌 응답(%s)" % (ctype or "?"))
    return raw


def _trim_frame(im, max_frac=0.10):
    """AI 그림에 그려진 액자 테두리(검은 레터박스·밝은 띠)를 잘라 낸다.

    FLUX 는 '16:9 cinematic' 문구를 넣으면 그림 안에 액자를 그려 넣을 때가 있다.
    작은 썸네일에서 가장자리 띠(색이 균일하고 안쪽과 밝기가 다름)를 찾아 잘라 낸다.
    """
    from PIL import Image
    g = im.convert("L").resize((96, 54), Image.BILINEAR)
    tw, th = g.size
    px = g.load()

    def line_mean_std(vals):
        m = sum(vals) / float(len(vals))
        var = sum((v - m) ** 2 for v in vals) / float(len(vals))
        return m, var ** 0.5

    def row(y):
        return line_mean_std([px[x, y] for x in range(tw)])

    def col(x):
        return line_mean_std([px[x, y] for y in range(th)])

    mid = row(th // 2)[0]
    night = mid < 45                       # 밤 장면은 '어두운 액자' 규칙을 끈다

    def at(get, dim, n, from_end=False):
        return get(dim - 1 - n if from_end else n)

    def dark_band(get, dim, from_end=False):
        """위·아래 가장자리의 새까만 레터박스 띠."""
        limit = max(1, int(dim * max_frac))
        n = 0
        while not night and n < limit:
            if at(get, dim, n, from_end)[0] < 26:
                n += 1
            else:
                break
        return n

    def sharp_band(get, dim, from_end=False):
        """액자 경계: 바깥쪽 몇 줄이 거의 같은 밝기(평평)인데 그 다음 줄에서 확 바뀐다."""
        limit = max(1, int(dim * max_frac))
        means = [at(get, dim, n, from_end)[0] for n in range(min(limit + 2, dim))]
        for i in range(min(len(means) - 1, limit)):
            band = means[:i + 1]
            if (max(band) - min(band)) <= 9 and abs(means[i + 1] - means[i]) >= 25:
                return i + 1
        return 0

    # 액자는 위·아래에만 그려지는 경우가 거의 전부다 — 좌우는 건드리지 않는다(구도 손실 방지)
    top = max(dark_band(row, th, False), sharp_band(row, th, False))
    bot = max(dark_band(row, th, True), sharp_band(row, th, True))
    left = right = 0
    if top + bot + left + right == 0:
        return im
    w, h = im.size
    sx = w / float(tw)
    sy = h / float(th)
    box = (int(left * sx), int(top * sy), int(w - right * sx), int(h - bot * sy))
    if box[2] - box[0] < int(w * 0.7) or box[3] - box[1] < int(h * 0.7):
        return im
    return im.crop(box)


def _has_watermark(im):
    """오른쪽 아래 흰 글씨(pollinations.ai)가 찍혀 있는지."""
    w, h = im.size
    box = im.crop((int(w * 0.70), int(h * 0.88), w, h)).convert("L")
    hist = box.histogram()
    bright = sum(hist[201:256])          # 워터마크 글씨는 거의 흰색
    return bright > 40


def _crop_16x9(im):
    w, h = im.size
    if abs(w / float(h) - 16 / 9.0) < 0.02:
        return im
    if w / float(h) > 16 / 9.0:
        nw = int(h * 16 / 9.0)
        x = (w - nw) // 2
        return im.crop((x, 0, x + nw, h))
    nh = int(w * 9 / 16.0)
    y = (h - nh) // 2
    return im.crop((0, y, w, y + nh))


def _save_ai_image(raw, path):
    """받은 바이트가 진짜 그림인지 확인하고, 워터마크·액자를 잘라 1920x1080 JPEG로 저장."""
    from PIL import Image, ImageFilter, ImageStat
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.width < 800 or im.height < 400:
        raise ValueError("해상도 부족 %dx%d" % (im.width, im.height))
    if im.mode != "RGB":
        im = im.convert("RGB")
    if ImageStat.Stat(im.convert("L")).stddev[0] < 8:
        raise ValueError("그림이 아니라 단색 화면")
    im = _trim_frame(im)
    w, h = im.size
    m = int(min(w, h) * 0.015)                 # 남은 액자 자국·가장자리 흠
    if m:
        im = im.crop((m, m, w - m, h - m))
    if _has_watermark(im):
        w, h = im.size
        im = im.crop((0, 0, w, int(h * 0.94)))
    im = _crop_16x9(im)
    im = im.resize((1920, 1080), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=65, threshold=3))
    # 영상 단계에서 채도를 0.86으로 낮추므로, 무료 AI 그림은 조금 진하게 굽는다
    from PIL import ImageEnhance
    im = ImageEnhance.Color(im).enhance(1.22)
    im = ImageEnhance.Contrast(im).enhance(1.04)
    im.save(path, "JPEG", quality=92)
    return path


class HFError(RuntimeError):
    """Hugging Face 호출 실패 — fatal 이면 재시도해도 소용없다(토큰·한도)."""

    def __init__(self, message, fatal=False, status=0):
        RuntimeError.__init__(self, message)
        self.fatal = bool(fatal)
        self.status = int(status or 0)


def _hf_headers(token):
    return {"Authorization": "Bearer " + str(token or "").strip(), "User-Agent": HF_UA}


def hf_payload(prompt, seed=0, width=HF_W, height=HF_H, steps=HF_STEPS):
    """Gradio Space infer() 인자 — [prompt, seed, randomize_seed, width, height, steps]."""
    seed = int(seed or 0)
    return {"data": [str(prompt or "")[:1500], seed, seed == 0,
                     int(width), int(height), int(steps)]}


def _hf_json(req, timeout=HF_TIMEOUT):
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
    except urllib.error.HTTPError as ex:
        body = ""
        try:
            body = ex.read()[:400].decode("utf-8", "replace")
        except Exception:
            pass
        msg = re.sub(r"\s+", " ", body)[:180]
        if ex.code in (401, 403):
            raise HFError("Hugging Face 토큰이 올바르지 않거나 권한이 없습니다 (%d). "
                          "설정에서 토큰(hf_...)을 다시 확인해 주세요. %s" % (ex.code, msg),
                          fatal=True, status=ex.code)
        if ex.code in (402, 429, 503):
            raise HFError("Hugging Face Space가 붐빕니다 (%d)" % ex.code, status=ex.code)
        if ex.code in (404, 410):
            raise HFError("Hugging Face Space 주소가 바뀌었습니다 (%d) %s" % (ex.code, msg),
                          status=ex.code)
        raise HFError("Hugging Face 오류 (%d) %s" % (ex.code, msg),
                      fatal=ex.code in (400, 422), status=ex.code)
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        raise HFError("Hugging Face 응답을 읽지 못했습니다: %s" % raw[:160].decode("utf-8", "replace"))


def hf_submit(prompt, token, seed=0, width=HF_W, height=HF_H, steps=HF_STEPS):
    """1단계 — event_id 를 받는다."""
    data = json.dumps(hf_payload(prompt, seed, width, height, steps)).encode("utf-8")
    headers = _hf_headers(token)
    headers["Content-Type"] = "application/json"
    req = urllib.request.Request(HF_CALL_URL, data=data, headers=headers, method="POST")
    d = _hf_json(req)
    event_id = str((d or {}).get("event_id") or "").strip()
    if not event_id:
        raise HFError("Hugging Face가 event_id 를 주지 않았습니다: %s" % str(d)[:160])
    return event_id


def _hf_file_url(arr):
    """SSE 완료 데이터 → 그림 파일 주소."""
    for item in arr or []:
        if isinstance(item, dict):
            url = item.get("url") or ""
            if url:
                return url
            path = item.get("path") or ""
            if path:
                return HF_SPACE + "/gradio_api/file=" + str(path).lstrip("/")
        elif isinstance(item, str) and item.startswith("http"):
            return item
    return ""


def hf_poll(event_id, token, timeout=HF_TIMEOUT):
    """2단계 — SSE 스트림에서 'event: complete' 의 첫 그림 주소를 꺼낸다."""
    req = urllib.request.Request(HF_CALL_URL + "/" + str(event_id), headers=_hf_headers(token))
    try:
        resp = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            raise HFError("Hugging Face 토큰 권한이 없습니다 (%d)" % ex.code, fatal=True,
                          status=ex.code)
        raise HFError("Hugging Face 진행 상태를 읽지 못했습니다 (%d)" % ex.code, status=ex.code)
    event = ""
    with resp:
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
            if not line:
                continue
            if line.startswith("event:"):
                event = line.split(":", 1)[1].strip()
                continue
            if not line.startswith("data:"):
                continue
            payload = line.split(":", 1)[1].strip()
            if event == "error" or payload.startswith("You have exceeded") or "GPU quota" in payload:
                msg = re.sub(r"\s+", " ", payload)[:180]
                fatal = ("quota" in msg.lower() or "exceeded" in msg.lower()
                         or "ZeroGPU" in msg)
                raise HFError("Hugging Face Space 오류: " + msg, fatal=fatal, status=503)
            if event not in ("complete", "generating", ""):
                continue
            try:
                arr = json.loads(payload)
            except Exception:
                continue
            url = _hf_file_url(arr if isinstance(arr, list) else [arr])
            if url:
                return url
    raise HFError("Hugging Face가 그림 주소를 주지 않았습니다 (event=%s)" % (event or "없음"))


def hf_download(url, token, timeout=HF_TIMEOUT):
    """3단계 — 파일 주소에서 그림 바이트."""
    req = urllib.request.Request(url, headers=_hf_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            ctype = (r.headers.get("Content-Type") or "").lower()
            raw = r.read()
    except urllib.error.HTTPError as ex:
        raise HFError("Hugging Face 그림 내려받기 실패 (%d)" % ex.code, status=ex.code)
    if not raw:
        raise HFError("Hugging Face 그림이 비어 있습니다")
    if ctype and not (ctype.startswith("image/") or ctype == "application/octet-stream"):
        raise HFError("그림이 아닌 응답(%s)" % ctype)
    return raw


def _save_hf_image(raw, path):
    """HF 원본 바이트 → 1920×1080 JPEG(워터마크 없음 · 프레임 자르기 없음)."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageStat
    im = Image.open(io.BytesIO(raw))
    im.load()
    if im.width < 256 or im.height < 256:
        raise ValueError("해상도 부족 %dx%d" % (im.width, im.height))
    if im.mode != "RGB":
        im = im.convert("RGB")
    if ImageStat.Stat(im.convert("L")).stddev[0] < 8:
        raise ValueError("그림이 아니라 단색 화면")
    im = _crop_16x9(im)
    im = im.resize((1920, 1080), Image.LANCZOS)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.4, percent=55, threshold=3))
    im = ImageEnhance.Color(im).enhance(1.10)
    im.save(path, "JPEG", quality=93)
    return path


def generate_hf_image(prompt, path, token, seed=None, log=None, should_stop=None,
                      width=HF_W, height=HF_H, steps=HF_STEPS, sanitizer=None):
    """Hugging Face FLUX.1-schnell 그림 1장 (0원) — Space 대기·혼잡을 스스로 풀어 간다.

    v2.3.78 — sanitizer 가 있으면 실제 요청 직전 최종 프롬프트를 한 번 더 정화한다.
    """
    if callable(sanitizer):
        prompt = sanitizer(prompt)
    if not str(token or "").strip():
        raise HFError("Hugging Face 토큰이 없습니다", fatal=True)
    last = None
    for attempt in range(HF_TRY):
        if should_stop and should_stop():
            return None
        try:
            event_id = hf_submit(prompt, token, seed or 0, width, height, steps)
            url = hf_poll(event_id, token)
            raw = hf_download(url, token)
            return _save_hf_image(raw, path)
        except HFError as ex:
            last = ex
            if ex.fatal:
                raise
            wait = min(HF_MAX_WAIT, max(4.0, 4.0 * (attempt + 1)))
            if log:
                log("Hugging Face 혼잡 (%s) — %.0f초 뒤 다시 시도" % (str(ex)[:70], wait))
            if not _ai_sleep(wait, should_stop):
                return None
        except Exception as ex:
            last = HFError(str(ex)[:160])
            if log:
                log("Hugging Face 그림 실패 (%s)" % str(ex)[:90])
            if not _ai_sleep(2.0 * (attempt + 1), should_stop):
                return None
    if last:
        raise last
    return None


# ================================================================== v2.3.60 — AI 설명 그림 주제 앵커
# 성재님 2026-12-28 — 공사장 철판 가림막(rKXzPlhUKFo) AI 설명 그림이 지하철·지하 매설물·철골 건물로 샜다.
# 모든 AI 설명 그림 프롬프트 맨 앞에 'VIDEO SUBJECT' 를 못 박고, 주제와 무관한 시설을 네거티브로 막는다.

def anchor_subject_prompt(prompt="", topic=""):
    """v2.3.60 — AI 설명 그림 프롬프트에 영상 주제 앵커가 없으면 맨 앞에 못 박는다 (이미 있으면 그대로)."""
    p = str(prompt or "")
    tp = str(topic or "").strip()
    if not tp or "VIDEO SUBJECT" in p:
        return p
    try:
        from . import curiosity as cu_mod
        subj = cu_mod.subject_phrase(tp)
        anchor = cu_mod.subject_anchor_en(subj)
    except Exception:
        return p
    if not subj:
        return p
    head = "VIDEO SUBJECT (must be the main object in this image): '%s'" % subj
    if anchor:
        head += " — " + anchor
    return (head + ". " + p)[:1400]


def drift_negative(topic="", base=None):
    """v2.3.60 — 주제에 없는 지하철·지하 배관·고층 철골 건물을 네거티브로 막는다."""
    b = str(base or "")
    try:
        from . import curiosity as cu_mod
        return cu_mod.ai_negative_for(topic)
    except Exception:
        return b


def generate_explain_image(prompt, path, settings=None, log=None, should_stop=None,
                           seed=0, negative=""):
    """v2.3.52 — 핵심 원리 AI 설명 그림 1장 (0원 전용 · 실패하면 조용히 넘김).

    우선순위: ① HF Z-Image-Turbo → Qwen-Image (freeimg · 토큰 있으면 토큰, 없으면 공개 Space 익명)
              ② HF 토큰이 있으면 FLUX.1-schnell Space ③ 키 없는 Pollinations
              ④ 모두 실패 → {"ok": False} (부르는 쪽이 주제 맞는 실사 유지).
    유료 API(Imagen·Nano Banana 등)는 절대 부르지 않는다.
    반환: {ok, path, engine, engineKey, seconds, cost:0, tried, error}
    """
    started = time.time()
    s = settings if isinstance(settings, dict) else {}
    token = str(s.get("hfToken") or "").strip()
    log = log or (lambda *_: None)
    tried = []

    def _out(ok, engine="", key="", error=""):
        return {"ok": bool(ok), "path": path if ok else "", "engine": engine,
                "engineKey": key, "seconds": round(time.time() - started, 1),
                "cost": 0, "tried": list(tried), "error": error}

    # ① 0원 고화질 Space (Z-Image-Turbo → Qwen-Image) — 토큰이 없으면 공개 Space 익명으로 한 번 시도
    try:
        raw = freeimg.generate_raw(prompt, token, seed=seed, log=log, should_stop=should_stop,
                                   negative=negative, allow_anonymous=(not bool(token)))
        if raw:
            _save_hf_image(raw, path)
            eng = ("Z-Image-Turbo / Qwen-Image (Hugging Face 무료 Space)" if token else
                   "Z-Image-Turbo / Qwen-Image (Hugging Face 공개 Space · 익명 무료)")
            return _out(True, eng, "freehd")
        tried.append("freehd: 빈 응답")
    except Exception as ex:
        tried.append("freehd:" + str(ex)[:100])
        log("AI 설명 그림: 무료 고화질 Space 실패 (%s) — 다음 무료 엔진으로" % str(ex)[:100])
    if should_stop and should_stop():
        return _out(False, error="stopped")
    if token:
        # ② HF FLUX.1-schnell Space
        try:
            p = generate_hf_image(prompt, path, token, seed=seed or None, log=log,
                                  should_stop=should_stop)
            if p and os.path.isfile(p):
                return _out(True, "Hugging Face FLUX.1-schnell (무료 Space)", "hf")
            tried.append("hf: 빈 응답")
        except Exception as ex:
            tried.append("hf:" + str(ex)[:100])
            log("AI 설명 그림: HF FLUX 실패 (%s) — 무료 Pollinations로" % str(ex)[:100])
    else:
        tried.append("hf:토큰 없음")
        log("AI 설명 그림: HF 토큰 없음 — 키 없는 무료 Pollinations로 그립니다 (0원)")
    if should_stop and should_stop():
        return _out(False, error="stopped")
    # ③ 키 없는 무료 Pollinations (flux → turbo 자동 재시도)
    try:
        p = generate_free_ai_image(prompt, path, seed=(int(seed or 0) + 7001), log=log,
                                   should_stop=should_stop)
        if p and os.path.isfile(p):
            return _out(True, "Pollinations FLUX (키 없이 무료 0원)", "pollinations")
        tried.append("pollinations: 빈 응답")
    except Exception as ex:
        tried.append("pollinations:" + str(ex)[:100])
        log("AI 설명 그림: Pollinations 실패 (%s) — 실사 컷을 그대로 씁니다" % str(ex)[:100])
    return _out(False, error="; ".join(tried[-2:])[:240])


def generate_paid_explain_image(prompt, path, settings=None, log=None, should_stop=None,
                                seed=0, negative=""):
    """v2.3.54 — 핵심 원리 AI 설명 그림 1장을 **Nano Banana 3(유료)** 로 그린다.

    · model = gemini-nano-banana-3 (IMAGE_MODELS["nano3"] · 장당 $0.0504 ≈ 71원)
    · 집 PC에 이미 저장된 유료 Gemini 키(paidGeminiKey)만 쓴다 — 새 키 없음.
    · 실패하면 {"ok": False} → 부르는 쪽이 주제 맞는 실사 컷을 그대로 유지(제작은 멈추지 않음).
    반환: {ok, path, engine, engineKey:"nano3", seconds, cost(원), usd, error}
    """
    started = time.time()
    s = settings if isinstance(settings, dict) else {}
    log = log or (lambda *_: None)
    per = IMAGE_MODELS.get("nano3", {}).get("per_image_usd", 0.0504)
    out = {"ok": False, "path": "", "engine": "", "engineKey": "nano3",
           "seconds": 0.0, "cost": 0, "usd": 0.0, "error": ""}
    if should_stop and should_stop():
        out["error"] = "stopped"
        return out
    key = str(s.get("paidGeminiKey") or "").strip()
    if not key:
        out["error"] = "유료 Gemini API 키가 없습니다"
        return out
    model = IMAGE_MODELS.get("nano3", {}).get("model") or "gemini-nano-banana-3"
    try:
        media.generate_image(str(prompt or ""), path, key, model=model, aspect="16:9", log=log)
    except Exception as ex:
        out["error"] = str(ex)[:200]
        out["seconds"] = round(time.time() - started, 1)
        return out
    if not os.path.isfile(path) or os.path.getsize(path) < 1000:
        out["error"] = "그림 파일이 비어 있습니다"
        out["seconds"] = round(time.time() - started, 1)
        return out
    try:
        from . import cost as _cost
        won_val = int(_cost.won(per))
    except Exception:
        won_val = int(round(per * 1400))
    out.update({"ok": True, "path": path,
                "engine": "Nano Banana 3 (gemini-nano-banana-3)",
                "engineKey": "nano3", "seconds": round(time.time() - started, 1),
                "cost": won_val, "usd": float(per), "error": ""})
    return out


def _hf_images(scenes, img_dir, token, log=print, progress=None, should_stop=None,
               indices=None, span=(0, 100), mode="", preset="", ledger=None):
    """장면마다 Hugging Face 무료 고화질 웹툰 그림 → {전체 인덱스: record}.

    v2.3.15 — ledger 가 있으면 이미 다른 장면에 쓴 그림(같은 해시)은 버리고 다른 구도로 다시 그린다.
    """
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    total = len(indices)
    if not total:
        return {}
    ledger = _get_ledger(ledger)
    _san = prompt_sanitizer_for(mode, preset)
    log("Hugging Face FLUX.1-schnell 그림 %d장 (무료 토큰 · 장당 5~15초)" % total)
    result = {}
    fatal = None
    for pos, gi in enumerate(indices):
        if should_stop and should_stop():
            break
        scene = scenes[pos]
        path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
        if os.path.exists(path) and os.path.getsize(path) > 30000:
            if ledger is None or ledger.accept(gi, path):
                result[gi] = {"path": path, "credit": "AI 생성 (Hugging Face FLUX.1-schnell · 무료)",
                              "license": "AI generated", "title": "HF 웹툰 그림 %d" % (gi + 1),
                              "page": "", "source": "ai", "engine": "hf"}
            else:
                log("그림 %d 이 다른 장면과 같은 그림이라 버립니다 — 새로 그립니다" % (gi + 1))
                _discard_file(path)
        if gi not in result:
            try:
                for attempt in range(3):
                    prompt = scene_prompt(scene, gi, scene.get("category") or "", mode=mode,
                                          preset=preset, engine="hf", variant=attempt)
                    p = generate_hf_image(prompt, path, token, log=log, should_stop=should_stop,
                                          **_san_kw(_san))
                    if not p:
                        break
                    if ledger is None or ledger.accept(gi, p):
                        result[gi] = {"path": p, "credit": "AI 생성 (Hugging Face FLUX.1-schnell · 무료)",
                                      "license": "AI generated", "title": "HF 웹툰 그림 %d" % (gi + 1),
                                      "page": "", "source": "ai", "engine": "hf"}
                        break
                    log("그림 %d 이 다른 장면과 같은 그림이라 다시 그립니다 (FLUX 재시도 %d)"
                        % (gi + 1, attempt + 1))
                    _discard_file(p)
                    if not _ai_sleep(1.5, should_stop):
                        break
            except HFError as ex:
                fatal = ex
                log("Hugging Face 그림을 그리지 못했습니다: %s" % str(ex)[:140])
                break
        done = pos + 1
        if progress:
            progress(base + width * 0.98 * done / total,
                     "Hugging Face 그림 %d/%d장" % (done, total))
    if fatal is not None:
        # 남은 칸은 호출한 쪽이 Pollinations·대체 카드로 채운다
        raise HFError(str(fatal), fatal=fatal.fatal, status=fatal.status)
    if progress:
        progress(base + width, "Hugging Face 그림 완료")
    return result


def hd_prompt_suffix():
    """v2.3.14 — Z-Image·Qwen 은 'no ~' 부정어를 잘 안 듣는다 → 시대를 긍정문으로 박는다.

    성재님이 백제 편에서 지적했던 '현대 돌다리·도시'가 무료 고화질에서도 나오지 않게 하는 장치다.
    """
    return (", ancient period setting only, traditional wooden and thatched buildings, "
            "empty historic landscape, no modern city, no skyscrapers, no cars, "
            "no modern glass windows, no streetlights, no text, no watermark")


def _hd_images(scenes, img_dir, token, log=print, progress=None, should_stop=None,
               indices=None, span=(0, 100), mode="", preset="", ledger=None):
    """v2.3.14 — 0원 고화질(Z-Image-Turbo → Qwen-Image) 로 장면 그림 → {인덱스: record}.

    실패한 칸은 돌려주지 않는다 — 부르는 쪽이 FLUX.1-schnell → Pollinations 로 채운다.
    v2.3.15 — ledger 로 같은 그림 중복을 막고, 중복이면 프롬프트 변형·다른 시드로 다시 그린다.
    """
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    total = len(indices)
    if not total:
        return {}
    ledger = _get_ledger(ledger)
    log("0원 고화질 그림: %s (%d장 · 토큰 무료 · 장당 5~20초)"
        % (freeimg.status(token)["primary"] or "Z-Image-Turbo", total))
    result = {}
    fatal = None
    for pos, gi in enumerate(indices):
        if should_stop and should_stop():
            break
        scene = scenes[pos]
        path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
        if os.path.exists(path) and os.path.getsize(path) > 30000:
            if ledger is None or ledger.accept(gi, path):
                result[gi] = {"path": path, "credit": "AI 생성 (무료 고화질 Z-Image-Turbo · 0원)",
                              "license": "AI generated", "title": "고화질 AI 그림 %d" % (gi + 1),
                              "page": "", "source": "ai", "engine": "hd"}
            else:
                log("그림 %d 이 다른 장면과 같은 그림이라 버립니다 — 새로 그립니다" % (gi + 1))
                _discard_file(path)
        if gi not in result:
            try:
                for attempt in range(3):
                    prompt = (scene_prompt(scene, gi, scene.get("category") or "", mode=mode,
                                           preset=preset, engine="hf", variant=attempt)
                              + hd_prompt_suffix())
                    raw = freeimg.generate_raw(prompt, token, seed=gi * 17 + 3 + attempt * 101,
                                               log=log, should_stop=should_stop)
                    if not raw:
                        break
                    _save_hf_image(raw, path)
                    if ledger is None or ledger.accept(gi, path):
                        result[gi] = {"path": path,
                                      "credit": "AI 생성 (무료 고화질 Z-Image-Turbo · 0원)",
                                      "license": "AI generated", "title": "고화질 AI 그림 %d" % (gi + 1),
                                      "page": "", "source": "ai", "engine": "hd"}
                        break
                    log("그림 %d 이 다른 장면과 같은 그림이라 다시 그립니다 (고화질 재시도 %d)"
                        % (gi + 1, attempt + 1))
                    _discard_file(path)
                    if not _ai_sleep(1.5, should_stop):
                        break
            except freeimg.FreeHDError as ex:
                fatal = ex
                log("무료 고화질 그림을 이어가지 못했습니다: %s" % str(ex)[:140])
                break
            except Exception as ex:
                log("무료 고화질 그림 실패: %s" % str(ex)[:120])
        done = pos + 1
        if progress:
            progress(base + width * 0.98 * done / total,
                     "0원 고화질 그림 %d/%d장" % (done, total))
    if fatal is not None:
        raise freeimg.FreeHDError(str(fatal), fatal=fatal.fatal, status=fatal.status)
    if progress:
        progress(base + width, "0원 고화질 그림 완료")
    return result


def hf_check(token):
    """토큰 확인(whoami) — 그림을 만들지 않아 크레딧·시간을 쓰지 않는다."""
    req = urllib.request.Request("https://huggingface.co/api/whoami-v2",
                                 headers=_hf_headers(token))
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as ex:
        if ex.code in (401, 403):
            return {"ok": False, "error": "토큰이 올바르지 않습니다 (401). hf_... 값을 다시 확인해 주세요."}
        return {"ok": False, "error": "Hugging Face 확인 실패 (%d)" % ex.code}
    except Exception as ex:
        return {"ok": False, "error": str(ex)[:160]}
    name = d.get("name") or (d.get("user") or {}).get("name") or ""
    return {"ok": True, "name": name, "type": d.get("type") or "user"}


def prompt_sanitizer_for(mode="", preset=""):
    """v2.3.78 — 이미지 생성 API 직전에 부를 단일 출구 sanitizer (현대 인생사연일 때만)."""
    if story_mod.is_story(mode) and \
            story_mod.normalize_preset(preset, story_mod.MODE_STORY) == story_mod.SENIOR_PRESET:
        return story_mod.sanitize_senior_prompt
    return None


def _san_kw(san):
    """sanitizer 가 있을 때만 넘긴다(기존 monkeypatch 대역과 호환)."""
    return {"sanitizer": san} if callable(san) else {}


def generate_free_ai_image(prompt, path, seed=None, log=None, should_stop=None,
                           gap=FREE_AI_GAP, sanitizer=None):
    """무료 AI 그림 1장. 한도·오류를 스스로 풀어 가며 끝까지 시도한다.

    · 45초에 1장 한도라 요청 사이를 gap초씩 벌린다(여러 장을 이어 그릴 때 필수)
    · 402/503 본문의 "Retry after Ns" 를 그대로 존중한다
    · 한 장에 FREE_AI_MAX_WAIT(약 5분) 넘게 매달리지 않는다 → 그 칸은 대체 카드로
    · v2.3.78 — sanitizer 가 있으면 실제 요청 직전 최종 프롬프트를 한 번 더 정화한다.
    """
    if callable(sanitizer):
        prompt = sanitizer(prompt)
    deadline = time.time() + FREE_AI_MAX_WAIT
    hard = 0
    soft = 0
    base_seed = seed
    while hard < 4 and soft < 14 and time.time() < deadline:
        if should_stop and should_stop():
            return None
        if not _ai_gap_wait(gap, should_stop):
            return None
        use_seed = None if base_seed is None else (int(base_seed) + hard + soft * 7)
        # 서버 캐시는 seed 를 무시할 때가 있어, 다시 시도할 때는 프롬프트에 표시를 붙여 새로 그린다
        use_prompt = prompt if (hard + soft) == 0 else (prompt + ", variation %d" % (hard + soft + 1))
        # 한도에 걸렸으면 다음 시도는 다른 무료 모델로 (모델마다 대기 줄이 다르다)
        model = FREE_AI_MODELS[(hard + soft) % len(FREE_AI_MODELS)]
        url = free_ai_url(use_prompt, use_seed, model=model)
        _ai_mark()
        try:
            raw = _fetch_ai(url)
            _save_ai_image(raw, path)
            return path
        except _RateLimited as ex:
            soft += 1
            wait = max(5.0, min(ex.wait + 1.0, 180.0))
            if soft >= 3:
                wait = min(wait, 65.0)          # 길게 매달리지 말고 다른 모델로 빨리 넘어간다
            if log:
                log("무료 AI 한도 — %.0f초 쉬고 %s 모델로 다시 (그림 %s)"
                    % (wait, FREE_AI_MODELS[soft % len(FREE_AI_MODELS)],
                       os.path.basename(path)))
            if not _ai_sleep(wait, should_stop):
                return None
            # 서버가 알려 준 대기 시간을 이미 지켰으니, 다음 요청에 간격을 또 더하지 않는다
            with _pace_lock:
                _pace_last[0] = min(_pace_last[0], time.time() - gap)
        except Exception as ex:
            hard += 1
            if log:
                log("무료 AI 그림 다시 시도 (%s)" % str(ex)[:70])
            if not _ai_sleep(2.0 * hard, should_stop):
                return None
    return None


def image_quality(path, min_w=900, min_h=500, min_sharp=1.0):
    """로컬 불량 검사 — 너무 작음 · 흐림 · 빈 화면. {ok, reason, width, height, sharp}

    v2.3.9 — 무료 모델이 가끔 1024px 아래의 흐린 그림이나 거의 단색인 그림을 준다.
      Gemini 검수를 부르기 전에 여기서 먼저 거른다(0원·즉시).
    """
    try:
        from PIL import Image, ImageFilter, ImageChops, ImageStat
        with Image.open(path) as im:
            w, h = im.size
            gray = im.convert("L")
            small = gray.resize((480, max(60, int(480.0 * h / max(1, w)))))
        # '얼마나 선명한가' = 스스로를 살짝 흐리게 한 것과의 차이(라플라시안 근사).
        #   흐린 그림은 이 값이 거의 0 이 된다(FIND_EDGES 는 흐린 그림에도 큰 값이 나와 못 걸렀다).
        diff = ImageChops.difference(small, small.filter(ImageFilter.GaussianBlur(2.0)))
        sharp = float(ImageStat.Stat(diff).mean[0])
        spread = float(ImageStat.Stat(small).stddev[0])
        out = {"ok": True, "reason": "", "width": w, "height": h, "sharp": round(sharp, 2)}
        if w < int(min_w) or h < int(min_h):
            out.update(ok=False, reason="lowres")
        elif spread < 8.0:
            out.update(ok=False, reason="lowres")       # 거의 단색
        elif sharp < float(min_sharp):
            out.update(ok=False, reason="lowres")       # 초점이 안 맞은 흐린 그림
        return out
    except Exception as ex:
        return {"ok": True, "reason": "", "error": str(ex)[:80], "sharp": 0.0}


def _image_problems(path, scene=None, reviewer=None):
    """로컬 품질 + 무료 Gemini 검수 → 문제 이름 목록(없으면 빈 목록)."""
    probs = []
    q = image_quality(path)
    if not q.get("ok"):
        probs.append(q.get("reason") or "lowres")
    if reviewer is not None:
        try:
            j = reviewer.judge(path, scene)
        except Exception:
            j = {}
        for name in (j.get("problems") or []):
            if name not in probs:
                probs.append(name)
    return probs


def _problem_names(probs):
    try:
        from . import review as review_mod
        return " · ".join(review_mod.PROBLEM_KO.get(p, p) for p in (probs or []))
    except Exception:
        return " · ".join(str(p) for p in (probs or []))


def _review_scene_image(scene, gi, path, log, should_stop, gap, mode, preset, reviewer):
    """그린 그림 1장을 검수하고, 불량이면 최대 2번 다시 그린다 → (경로, 남은 문제들).

    · 1차 다시 그리기 : 같은 장면을 더 단순한 구도 + 강한 금지 문구로
    · 2차 다시 그리기 : 사람을 빼고 건축·유물·풍경으로 (얼굴이 두 번 뭉개졌을 때)
    """
    probs = _image_problems(path, scene, reviewer)
    if not probs:
        return path, []
    cat = str((scene or {}).get("category") or "")
    log("그림 %d 검수 불량(%s) — 보완해 다시 그립니다" % (gi + 1, _problem_names(probs)))
    for attempt, (strict, no_people) in enumerate(((True, False), (False, True)), start=1):
        if should_stop and should_stop():
            break
        prompt = free_ai_prompt(scene, gi, cat, mode=mode, preset=preset,
                                strict=strict, no_people=no_people)
        got = generate_free_ai_image(prompt, path, seed=5000 + gi * 71 + attempt * 13,
                                     log=log, should_stop=should_stop, gap=gap,
                                     **_san_kw(prompt_sanitizer_for(mode, preset)))
        if not got:
            continue
        again = _image_problems(path, scene, reviewer)
        if not again:
            log("그림 %d 다시 그려 통과했습니다" % (gi + 1))
            return path, probs
        probs = again
    log("그림 %d 은 다시 그려도 %s 이 남습니다 — 이 그림으로 진행합니다"
        % (gi + 1, _problem_names(probs)))
    return path, probs


def _free_ai_images(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                    indices=None, span=(0, 100), gap=None, mode="", preset="",
                    reviewer=None, ledger=None):
    """장면마다 0원 AI 시네마틱 그림을 그린다. {전체 인덱스: record} 반환.

    v2.3.15 — ledger 로 같은 그림 중복을 막는다. 중복이면 버리고 프롬프트 변형·다른 시드로
    다시 그린다(최대 3번). 그래도 안 되면 돌려막지 않고 비워 둔다 — 다음 단계가 새로 채운다.
    """
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    gap = FREE_AI_GAP if gap is None else float(gap)
    total = len(indices)
    if not total:
        return {}
    ledger = _get_ledger(ledger)
    _san = prompt_sanitizer_for(mode, preset)
    mins = int(round(total * gap / 60.0))
    log("무료 AI 그림 %d장을 그립니다 (0원 · 열쇠 없음 · 장당 약 %.0f초, 약 %d분)"
        % (total, gap, mins))
    if progress:
        progress(base, "무료 AI 그림 %d장 그리는 중… (약 %d분)" % (total, mins))

    result = {}
    failed = []
    t0 = time.time()
    for pos, gi in enumerate(indices):
        if should_stop and should_stop():
            log("정지 요청 — 무료 AI 그림 %d/%d장에서 멈춥니다" % (pos, total))
            break
        scene = scenes[pos]
        fname = "scene_%03d.jpg" % (gi + 1)
        path = os.path.join(img_dir, fname)
        seed = 1000 + (gi + 1) * 37
        if os.path.exists(path):                        # 이어 만들기(중단 후 재개)
            if ledger is None or ledger.accept(gi, path):
                result[gi] = {"path": path, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                              "license": "AI generated", "title": "무료 AI 그림 %d" % (gi + 1),
                              "page": "", "source": "ai"}
            else:
                log("그림 %d 이 다른 장면과 같은 그림이라 버립니다 — 새로 그립니다" % (gi + 1))
                _discard_file(path)
        if gi not in result:
            got = None
            for attempt in range(3):
                if should_stop and should_stop():
                    break
                prompt = free_ai_prompt(scene, gi, data.get("category") or scene.get("category") or "",
                                        mode=mode, preset=preset, variant=attempt)
                p = generate_free_ai_image(prompt, path, seed=seed + attempt * 173, log=log,
                                           should_stop=should_stop, gap=gap, **_san_kw(_san))
                if not p:
                    break
                # v2.3.9 — 0원 자동 검수(얼굴 뭉개짐·기모노·유럽 성·현대 원룸·글자)
                p, probs = _review_scene_image(scene, gi, p, log, should_stop, gap,
                                               mode, preset, reviewer)
                if ledger is None or ledger.accept(gi, p):
                    got = p
                    result[gi] = {"path": p, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                                  "license": "AI generated", "title": "무료 AI 그림 %d" % (gi + 1),
                                  "page": "", "source": "ai"}
                    if probs:
                        result[gi]["review"] = probs
                    break
                log("그림 %d 이 다른 장면과 같은 그림이라 다시 그립니다 (Pollinations 재시도 %d)"
                    % (gi + 1, attempt + 1))
                _discard_file(p)
                if not _ai_sleep(1.5, should_stop):
                    break
            if got is None:
                failed.append(gi)
                log("무료 AI 그림 %d번 장면이 지금은 안 되어 다음에 다시 시도합니다" % (gi + 1))
        done = pos + 1
        if progress:
            left = max(0.0, (time.time() - t0) / done * (total - done)) if done else 0.0
            progress(base + width * 0.02 + width * 0.96 * done / total,
                     "무료 AI 그림 %d/%d장 · 남은 시간 약 %d분" % (done, total, int(left / 60 + 0.5)))
    # v2.3.6 — 못 그린 칸은 한 번 더: 다른 장면을 그리는 동안 한도가 풀려 있기 쉽다.
    #   (전에는 바로 대체 카드로 채워 '빈 그림'이 남았다)
    if failed and not (should_stop and should_stop()):
        log("무료 AI 그림 %d장이 남아 한 번 더 시도합니다 (총 6분까지)" % len(failed))
        retry_end = time.time() + 360
        for gi in list(failed):
            if should_stop and should_stop():
                break
            if time.time() > retry_end:
                log("다시 시도 시간(6분)을 넘겨 남은 %d장은 다음 단계에서 새 그림으로 채웁니다"
                    % len(failed))
                break
            pos2 = indices.index(gi) if gi in indices else 0
            scene = scenes[pos2] if pos2 < len(scenes) else {}
            path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
            seed = 2000 + (gi + 1) * 53
            for attempt in range(2):
                prompt = free_ai_prompt(scene, gi, data.get("category") or scene.get("category") or "",
                                        mode=mode, preset=preset, variant=attempt + 1)
                p2 = generate_free_ai_image(prompt, path, seed=seed + attempt * 97, log=log,
                                            should_stop=should_stop, gap=min(gap, 20.0),
                                            **_san_kw(_san))
                if not p2:
                    continue
                if ledger is None or ledger.accept(gi, p2):
                    result[gi] = {"path": p2, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                                  "license": "AI generated", "title": "무료 AI 그림 %d" % (gi + 1),
                                  "page": "", "source": "ai"}
                    failed.remove(gi)
                    log("무료 AI 그림 %d번 장면 완성 (다시 시도)" % (gi + 1))
                    break
                log("그림 %d 이 다른 장면과 같은 그림이라 다시 그립니다 (Pollinations 재시도)"
                    % (gi + 1))
                _discard_file(p2)
        if failed:
            log("무료 AI 그림 %d장을 끝내 못 그렸습니다 — 다음 단계에서 새 그림으로 채웁니다"
                % len(failed))
    if progress:
        progress(base + width, "무료 AI 그림 완료")
    return result


# ------------------------------------------------------------------ 무료(보조): 위키미디어
def _get(url, timeout=40):
    last = None
    for attempt in range(5):
        _throttle()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 503):
                time.sleep(3.0 * (attempt + 1))
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(2.0 * (attempt + 1))
    raise last


_THROTTLE_LOCK = threading.Lock()
_LAST_REQ = [0.0]


def _throttle(min_gap=0.35):
    with _THROTTLE_LOCK:
        dt = time.time() - _LAST_REQ[0]
        if dt < min_gap:
            time.sleep(min_gap - dt)
        _LAST_REQ[0] = time.time()


def _api(params):
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", 2)
    url = COMMONS + "?" + urllib.parse.urlencode(params)
    return json.loads(_get(url, timeout=30).decode("utf-8"))


def _clean_html(s):
    s = re.sub(r"<[^>]+>", "", str(s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _usable(title, ii):
    if not ii or ii.get("mime") not in OK_MIME:
        return False
    w, h = int(ii.get("width") or 0), int(ii.get("height") or 0)
    if w < 900 or h < 500:
        return False
    ar = w / max(1, h)
    if ar < 0.5 or ar > 2.6:
        return False
    low = title.lower()
    if any(b in low for b in BAD_WORDS):
        return False
    if low.endswith(".svg") or low.endswith(".gif"):
        return False
    return True


def _item(page):
    ii = (page.get("imageinfo") or [{}])[0]
    if not _usable(page.get("title", ""), ii):
        return None
    meta = ii.get("extmetadata") or {}
    artist = _clean_html((meta.get("Artist") or {}).get("value", ""))[:80]
    lic = _clean_html((meta.get("LicenseShortName") or {}).get("value", ""))[:40]
    return {
        "title": page.get("title", ""),
        "url": ii.get("thumburl") or ii.get("url"),
        "width": int(ii.get("width") or 0),
        "height": int(ii.get("height") or 0),
        "credit": artist,
        "license": lic,
        "page": ii.get("descriptionurl") or "",
    }


def commons_search(query, limit=12):
    """커먼즈 파일 검색 → 후보 리스트."""
    if not query or not query.strip():
        return []
    try:
        d = _api({"action": "query", "generator": "search", "gsrsearch": query.strip(),
                  "gsrnamespace": 6, "gsrlimit": limit, "prop": "imageinfo",
                  "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600})
    except Exception:
        return []
    out = []
    for p in (d.get("query", {}).get("pages") or []):
        it = _item(p)
        if it:
            it["query"] = query
            out.append(it)
    return out


def wiki_page_images(lang, title, limit=40):
    """위키백과 문서에 실린 이미지(주제 핵심 사진)."""
    try:
        d = _api({"action": "query", "prop": "images", "imlimit": limit,
                  "titles": title, "format": "json", "formatversion": 2})
        pages = d.get("query", {}).get("pages") or []
        files = [i["title"] for i in (pages[0].get("images") or []) if i.get("title")]
    except Exception:
        return []
    out = []
    for i in range(0, len(files), 20):
        batch = files[i:i + 20]
        try:
            d = _api({"action": "query", "titles": "|".join(batch), "prop": "imageinfo",
                      "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1600})
        except Exception:
            continue
        for p in (d.get("query", {}).get("pages") or []):
            it = _item(p)
            if it:
                it["query"] = "article:" + title
                out.append(it)
    return out


def download(item, dest_dir, name, log=None):
    """이미지 내려받아 900px 이상 RGB JPEG로 저장."""
    try:
        raw = _get(item["url"], timeout=60)
    except Exception as ex:
        if log:
            log("사진 실패 %s (%s)" % (item.get("title", "")[:50], str(ex)[:60]))
        return None
    try:
        from PIL import Image
        im = Image.open(io.BytesIO(raw))
        im.load()
        if im.width < 900:
            return None
        if im.mode != "RGB":
            im = im.convert("RGB")
        # 너무 큰 원본은 3000px로 제한 (렌더 속도)
        if im.width > 3000:
            im = im.resize((3000, int(im.height * 3000 / im.width)), Image.LANCZOS)
        path = os.path.join(dest_dir, name)
        im.save(path, "JPEG", quality=92)
        return path
    except Exception as ex:
        if log:
            log("사진 열기 실패 %s (%s)" % (item.get("title", "")[:40], str(ex)[:60]))
        return None


GENERIC_QUERIES = [
    "ancient manuscript", "historical painting", "museum artifact", "antique map",
    "old book pages", "ancient ruins", "stone statue history", "royal crown museum",
    "historical portrait painting", "excavation archaeology",
]


def _wiki_images(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                 indices=None, span=(0, 100), ledger=None):
    """위키백과·커먼즈 '사진'으로 장면을 채운다 — 유료 그림 실패 시 대체용(기본 아님).

    현대 사진이 섞이기 쉬워서 무료 모드에서는 부르지 않는다(설정 freeImageFallback="wiki" 때만).
    v2.3.15 — 같은 사진을 여러 장면에 돌려막지 않는다: 후보 제목/그림 해시가 겹치면 버린다.
    {전체 인덱스: record} 반환.
    """
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    ledger = _get_ledger(ledger)
    queries = []
    for s in scenes:
        # v2.3.8 — scenemap 이 대사에 맞춰 만든 검색어(searchQuery)를 먼저 쓴다
        for q in (s.get("searchQuery"), s.get("keyword_en"), s.get("keyword_ko")):
            q = (q or "").strip()
            if q and q not in queries:
                queries.append(q)
    for q in data.get("image_queries", []):
        if q and q not in queries:
            queries.append(q)

    if progress:
        progress(base + width * 0.02, "무료 사진 후보 검색 중… (%d개 검색어)" % len(queries))

    cache = {}

    def run(q):
        cache[q] = commons_search(q, 10)

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(run, queries[:200]))

    core = []
    try:
        if data.get("en_title"):
            core += wiki_page_images("en", data["en_title"], 30)
        if data.get("title"):
            core += wiki_page_images("ko", data["title"], 30)
    except Exception:
        pass

    pool = []
    seen = set()

    def push(items):
        for it in items:
            k = it["title"]
            if k in seen:
                continue
            seen.add(k)
            pool.append(it)

    push(core)
    for q in queries[:200]:
        push(cache.get(q) or [])

    log("무료 사진 후보 %d장 (중복 제거)" % len(pool))
    if len(pool) < len(scenes):
        with ThreadPoolExecutor(max_workers=4) as ex:
            extra = list(ex.map(lambda q: commons_search(q, 10), GENERIC_QUERIES))
        for e in extra:
            push(e)
        log("일반 역사 사진 보강 → 후보 %d장" % len(pool))
    if not pool:
        return {}

    used = set()
    plan = {}
    for pos, gi in enumerate(indices):
        s = scenes[pos]
        keys = [q for q in (s.get("searchQuery"), s.get("keyword_en"), s.get("keyword_ko")) if q]
        best = None
        for cand in pool:
            if cand["title"] in used:
                continue
            if any(k.lower() in (cand.get("query", "") or "").lower() for k in keys):
                best = cand
                break
        if not best:
            for cand in pool:
                if cand["title"] not in used:
                    best = cand
                    break
        if best:
            used.add(best["title"])
            plan[gi] = best
        # v2.3.15 — 후보가 모자라면 같은 사진을 돌려막지 않고 비워 둔다(다음 단계가 채운다)

    if progress:
        progress(base + width * 0.4, "고화질 사진 내려받는 중…")

    result = {}
    lock = threading.Lock()

    def _keep(gi, it, p):
        if not p:
            return False
        rec = {"path": p, "credit": it.get("credit", ""), "license": it.get("license", ""),
               "title": it.get("title", ""), "page": it.get("page", ""), "source": "wikimedia"}
        with lock:
            ok = True if ledger is None else ledger.accept(gi, p)
            if ok:
                result[gi] = dict(rec)
            return ok

    def get_one(gi):
        it = plan.get(gi)
        if not it:
            return
        fname = "scene_%03d.jpg" % (gi + 1)
        p = os.path.join(img_dir, fname)
        if not os.path.exists(p):
            p = download(it, img_dir, fname, log)
        if p and not _keep(gi, it, p):
            log("사진 %d 이 다른 장면과 같은 사진이라 버립니다 (%s)"
                % (gi + 1, str(it.get("title", ""))[:40]))
            _discard_file(p)

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(get_one, indices))

    for rounds in range(2):
        miss = [gi for gi in indices if gi not in result]
        if not miss:
            break
        if should_stop and should_stop():
            break
        log("사진 %d칸 다시 시도합니다 (%d차)" % (len(miss), rounds + 1))
        time.sleep(2)
        picks = {}
        with lock:
            for gi in miss:
                for it in pool:
                    if it["title"] in used:
                        continue
                    used.add(it["title"])
                    picks[gi] = it
                    break

        def retry(gi):
            it = picks.get(gi)
            if not it:
                return
            p = download(it, img_dir, "scene_%03d.jpg" % (gi + 1), log)
            if p and not _keep(gi, it, p):
                _discard_file(p)

        with ThreadPoolExecutor(max_workers=2) as ex:
            list(ex.map(retry, miss))

    if progress:
        progress(base + width, "무료 사진 준비 완료")
    return result


# ------------------------------------------------------------------ 유료: 시네마틱 생성
def _archive_images(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                    settings=None, stats=None, mode="", preset=""):
    """v2.3.7 — 실제 옛 사진(+"컬러 복원")으로 장면을 채운다.

    ① 커먼즈에서 장면·시대에 맞는 옛 사진을 찾는다(engine/archive_photos.py)
    ② 내려받아 흑백·세피아면 컬러 복원, 1920×1080 액자, 업스케일·샤픈(engine/restore.py)
    ③ 사진이 없는 장면만 v2.3.6 의 밝은 다큐 일러스트로 채운다(빈 칸 0)
    돌려주는 기록에는 저작자·라이선스·연도·'컬러 복원' 표시가 들어간다.
    """
    settings = settings or {}
    stats = stats if stats is not None else {}
    n = len(scenes)
    SWEEP = 1.8                     # 흑백 → 컬러 디졸브 시간(초)
    picked = {}
    try:
        picked = archive_photos.collect(
            scenes, data, log=log,
            progress=(lambda p, m: progress(p * 0.6, m)) if progress else None,
            should_stop=should_stop)
    except Exception as ex:
        log("옛 사진 검색을 건너뜁니다: %s" % str(ex)[:120])
        picked = {}
    result = {}
    if picked:
        if progress:
            progress(62, "옛 사진 %d장을 복원하는 중…" % len(picked))
        raw_dir = ensure_dir(os.path.join(img_dir, "원본사진"))
        ai_flag = bool(settings.get("colorizeAI", True))
        restore_mod.ai_enabled(ai_flag)
        done = 0
        for gi in sorted(picked):
            if should_stop and should_stop():
                break
            rec = picked[gi]
            raw = archive_photos.download(rec, os.path.join(raw_dir, "old_%03d.jpg" % (gi + 1)),
                                          log=log)
            if not raw:
                continue
            dest = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
            info = restore_mod.restore_photo(raw, dest, log=log, ai=ai_flag)
            if not os.path.isfile(dest):
                continue
            done += 1
            colorized = bool(info.get("colorized"))
            result[gi] = {
                "path": dest, "credit": rec.get("credit", ""), "license": rec.get("license", ""),
                "title": rec.get("title", ""), "page": rec.get("page", ""),
                "source": "archive", "year": rec.get("year") or 0,
                "colorized": colorized, "method": info.get("method", ""),
                "period": bool(rec.get("period")),
                "sweep": SWEEP if colorized else 0.0,
            }
            if progress:
                progress(62 + 26.0 * done / max(1, len(picked)),
                         "옛 사진 복원 중… (%d/%d)" % (done, len(picked)))
    stats["old_photos"] = len(result)
    stats["colorized_photos"] = sum(1 for r in result.values() if r.get("colorized"))
    log("옛 사진 %d장 준비 (컬러 복원 %d장 · 0원)"
        % (stats["old_photos"], stats["colorized_photos"]))

    missing = [i for i in range(n) if i not in result]
    if missing:
        log("옛 사진이 없는 %d장면은 밝은 다큐 AI 일러스트로 채웁니다" % len(missing))
        if progress:
            progress(90, "남은 장면을 무료 AI 일러스트로 채우는 중…")
        try:
            got = _free_ai_images([scenes[i] for i in missing], data, img_dir, log,
                                  None, should_stop, indices=missing, span=(88, 12),
                                  gap=settings.get("freeAiGap"), mode=mode, preset=preset)
            for k, v in got.items():
                v["sweep"] = 0.0
                result[k] = v
        except Exception as ex:
            log("무료 AI 보충 실패: %s" % str(ex)[:120])
    return result


def _generate_paid(scenes, img_dir, model, key, indices, log, progress, stats, should_stop,
                   span=(0, 100), aspect="16:9", mode="", preset=""):
    base, width = span
    lock = threading.Lock()
    done = [0]
    out = {}

    # v2.3.27 — 같은 왕·궁궐이 여러 장면에 나와도 구도가 반복되지 않게 앵글을 장면마다 돌린다.
    #   계획의 shot 이 바로 앞 장면과 같으면 다음 앵글로 바꿔 준다.
    shots = []
    for pos in range(len(indices)):
        gi = indices[pos]
        sc = scenes[pos] if pos < len(scenes) else {}
        s0 = str((sc or {}).get("shot") or "").strip()
        if not s0 or (shots and s0.lower() == shots[-1].lower()):
            s0 = PAID_SHOTS[int(gi) % len(PAID_SHOTS)]
            if shots and s0.lower() == shots[-1].lower():
                s0 = PAID_SHOTS[(int(gi) + 1) % len(PAID_SHOTS)]
        shots.append(s0)

    def work(pos):
        gi = indices[pos]
        if should_stop and should_stop():
            return
        path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
        sc = dict(scenes[pos] or {})
        sc["shot"] = shots[pos]
        prompt = scene_prompt(sc, gi, mode=mode, preset=preset)
        prompt = (prompt.rstrip(" .,") + ", " + PAID_STAGING[int(gi) % len(PAID_STAGING)]
                  + ", unique framing for scene %d only — never repeat the framing or background of another scene"
                  % (int(gi) + 1))
        try:
            media.generate_image(prompt, path, key, model=model, aspect=aspect, log=log)
            with lock:
                out[gi] = {"path": path, "credit": "AI 생성 (Google Gemini)", "license": "AI generated",
                           "title": "Nano Banana %d" % (gi + 1), "page": "", "source": "ai"}
                stats["ai_images"] = stats.get("ai_images", 0) + 1
                stats["image_usd"] = stats.get("image_usd", 0.0) + IMAGE_MODELS.get(
                    stats.get("image_engine", "nano3"), {}).get("per_image_usd", 0.0)
        except Exception as ex:
            with lock:
                log("그림 %d 실패: %s" % (gi + 1, str(ex)[:160]))
        finally:
            with lock:
                done[0] += 1
                if progress and (done[0] % 2 == 0 or done[0] == len(indices)):
                    progress(base + width * 0.05 + width * 0.9 * done[0] / max(1, len(indices)),
                             "시네마틱 그림 %d/%d" % (done[0], len(indices)))

    workers = max(1, min(3, len(indices)))
    with ThreadPoolExecutor(max_workers=workers) as ex:
        list(ex.map(work, range(len(indices))))
    return out


def _regenerate_paid_similar(scenes, img_dir, model, key, out, log=print, should_stop=None,
                             max_dist=None, max_tries=2, aspect="16:9", mode="", preset="",
                             stats=None):
    """v2.3.27 — 유료 그림 중 지각해시가 너무 가까운(같은 화면처럼 보이는) 장면을 다른 구도로 다시 그린다.

    쌍마다 뒤(나중) 장면을 variant_prompt(다른 카메라·구도) 로 최대 max_tries 번 다시 그린다.
    새 그림이 다른 장면들과 충분히 다르면 바꿔 끼우고, 아니면 원래 그림을 그대로 둔다.
    """
    out = out if out is not None else {}
    stats = stats if stats is not None else {}
    md = PAID_SIM_DHASH_MAX if max_dist is None else int(max_dist)
    fixed = 0
    for attempt in range(max(1, int(max_tries or 0))):
        pairs = []
        items = []
        for gi in sorted(out):
            p = (out[gi] or {}).get("path")
            if not p or not os.path.isfile(p):
                continue
            sha, dh = image_fingerprint(p)
            if sha:
                items.append((gi, sha, dh))
        for a in range(len(items)):
            for b in range(a + 1, len(items)):
                i, sa, da = items[a]
                j, sb, db = items[b]
                if not da or not db:
                    continue
                dist = _dhash_distance(da, db)
                if sa == sb or dist <= md:
                    pairs.append((i, j))
        if not pairs:
            break
        targets = sorted({b for _a, b in pairs})
        log("비슷한 구도의 그림 %d장면(장면 %s) — 다른 구도로 다시 그립니다"
            % (len(targets), ", ".join(str(t + 1) for t in targets[:8])))
        for gi in targets:
            if should_stop and should_stop():
                break
            rec = out.get(gi) or {}
            target = rec.get("path") or os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
            tmp = os.path.join(img_dir, "_fix_%03d.jpg" % (gi + 1))
            sc = dict(scenes[gi] if gi < len(scenes) else {})
            sc["shot"] = PAID_SHOTS[(int(gi) + attempt + 2) % len(PAID_SHOTS)]
            base = scene_prompt(sc, gi, mode=mode, preset=preset)
            prompt = variant_prompt(base, attempt + 1)
            prompt = (prompt.rstrip(" .,") + ", " + PAID_STAGING[(int(gi) + attempt + 2) % len(PAID_STAGING)]
                      + ", different composition from the other scenes — new camera angle, foreground and background")
            try:
                media.generate_image(prompt, tmp, key, model=model, aspect=aspect, log=log)
            except Exception as ex:
                log("그림 %d 비슷한 구도 다시 그리기 실패: %s" % (gi + 1, str(ex)[:120]))
                try:
                    if os.path.isfile(tmp):
                        os.remove(tmp)
                except Exception:
                    pass
                continue
            sha, dh = image_fingerprint(tmp)
            clash = False
            if sha and dh:
                for oj in sorted(out):
                    if oj == gi:
                        continue
                    p2 = (out.get(oj) or {}).get("path")
                    if not p2 or not os.path.isfile(p2):
                        continue
                    sha2, dh2 = image_fingerprint(p2)
                    if sha2 == sha or (dh2 and _dhash_distance(dh, dh2) <= md):
                        clash = True
                        break
            if not sha or clash:
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                continue
            try:
                os.replace(tmp, target)
            except Exception:
                import shutil
                shutil.copyfile(tmp, target)
                try:
                    os.remove(tmp)
                except Exception:
                    pass
            rec["path"] = target
            out[gi] = rec
            fixed += 1
            stats["paid_similar_fixed"] = fixed
            log("그림 %d 을 다른 구도로 다시 그려 비슷한 반복을 없앴습니다" % (gi + 1))
    return fixed


def placeholder(path, seed=0):
    """사진을 못 구했을 때 쓸 양피지 느낌 카드.

    v2.3.15 — 장면 번호를 크게 찍고 색조·그라디언트 방향을 장면마다 다르게 해
    대체 카드끼리도 '같은 그림'으로 잡히지 않게 한다.
    """
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    import random
    rnd = random.Random(int(seed or 0) + 17)
    im = Image.new("RGB", (1920, 1080), (26, 22, 18))
    d = ImageDraw.Draw(im)
    # 장면마다 다른 색조 (어둡게 유지하되 서로 확실히 구분)
    hue = (int(seed or 0) * 67) % 360
    import colorsys
    r, g, b = colorsys.hsv_to_rgb(hue / 360.0, 0.55, 0.26)
    c0 = (int(r * 255), int(g * 255), int(b * 255))
    c1 = (int(26 + 18 * rnd.random()), int(24 + 16 * rnd.random()), int(22 + 14 * rnd.random()))
    for y in range(1080):
        t = y / 1080.0
        if int(seed or 0) % 2:
            col = tuple(int(c0[j] + (c1[j] - c0[j]) * t * 2.2) for j in range(3))
        else:
            col = tuple(min(255, int(c1[j] + (c0[j] - c1[j]) * t)) for j in range(3))
        d.line([(0, y), (1920, y)], fill=col)
    for _ in range(260):
        x, y = rnd.randrange(1920), rnd.randrange(1080)
        c = rnd.randint(20, 60)
        d.ellipse([x, y, x + rnd.randint(1, 3), y + rnd.randint(1, 3)], fill=(c + 10, c + 4, c))
    try:
        font = ImageFont.load_default(size=260)
    except Exception:
        font = ImageFont.load_default()
    label = str(int(seed or 0) + 1)
    try:
        box = d.textbbox((0, 0), label, font=font)
        tw, th = box[2] - box[0], box[3] - box[1]
        d.text(((1920 - tw) / 2 - box[0], (1080 - th) / 2 - box[1]), label,
               fill=(235, 225, 205), font=font)
    except Exception:
        pass
    # v2.3.15 — 장면마다 다른 밝기 띠(지각 해시가 겹치지 않게) — 어두운 양피지 위 은은한 세로 띠
    s = int(seed or 0)
    for col in range(8):
        if (s >> col) & 1:
            x0 = int(col * 1920 / 8)
            d.rectangle([x0, 0, x0 + int(1920 / 8) - 1, 1080],
                        fill=tuple(min(255, c + 22) for c in c0))
    if s % 3 == 0:
        d.rectangle([0, 0, 1920, 60], fill=tuple(min(255, c + 40) for c in c0))
    elif s % 3 == 1:
        d.rectangle([0, 1020, 1920, 1080], fill=tuple(min(255, c + 40) for c in c0))
    else:
        d.rectangle([0, 0, 60, 1080], fill=tuple(min(255, c + 40) for c in c0))
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    im.save(path, "JPEG", quality=90)
    return path


def _record_ai(gi, path, label, credit, engine_name=None):
    rec = {"path": path, "credit": credit, "license": "AI generated",
           "title": "%s %d" % (label, gi + 1), "page": "", "source": "ai"}
    if engine_name:
        rec["engine"] = engine_name
    return rec


def _unique_fill_one(gi, scene, category, data, img_dir, ledger, log, should_stop,
                     hf_token, settings, mode, preset):
    """한 장면의 '다른 그림'을 무료 체인(고화질 → FLUX → Pollinations → 위키 사진)으로 다시 만든다.

    v2.3.15 — 실패한 칸을 옆 장면 그림으로 복제하지 않고, 중복해시를 피해 다시 그린다.
    v2.3.88 — 시니어 인생사연은 고화질 실사 사진으로만 다시 찾는다(AI 그림 폴백 금지).
    """
    if story_mod.is_senior(mode, preset):
        try:
            from . import senior_photos as senior_photos_mod
            rec = senior_photos_mod.fill_one(scene or {}, gi, img_dir, settings or {}, log=log)
        except Exception as ex:
            log("실사 사진 재채우기 실패: %s" % str(ex)[:100])
            rec = None
        if rec and rec.get("path"):
            if ledger is None or ledger.accept(gi, rec["path"]):
                return rec
            _discard_file(rec["path"])
        return None
    path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
    is_story = story_mod.is_story(mode)
    _san = prompt_sanitizer_for(mode, preset)
    gap = (settings or {}).get("freeAiGap")
    # 1) 0원 고화질 (Z-Image-Turbo → Qwen-Image)
    if hf_token and not is_story:
        try:
            for attempt in range(3):
                if should_stop and should_stop():
                    return None
                prompt = (scene_prompt(scene, gi, category, mode=mode, preset=preset,
                                       engine="hf", variant=attempt) + hd_prompt_suffix())
                try:
                    raw = freeimg.generate_raw(prompt, hf_token,
                                               seed=9000 + gi * 31 + attempt * 137,
                                               log=log, should_stop=should_stop)
                except freeimg.FreeHDError as ex:
                    log("고화질 재시도가 막혔습니다: %s" % str(ex)[:100])
                    break
                if not raw:
                    break
                _save_hf_image(raw, path)
                if ledger.accept(gi, path):
                    return _record_ai(gi, path, "고화질 AI 그림",
                                      "AI 생성 (무료 고화질 Z-Image-Turbo · 0원)", "hd")
                _discard_file(path)
                log("그림 %d 이 다시 그린 고화질 그림도 중복이라 버립니다 (재시도 %d)"
                    % (gi + 1, attempt + 1))
                _ai_sleep(1.5, should_stop)
        except Exception as ex:
            log("고화질 재시도 실패: %s" % str(ex)[:100])
    # 2) FLUX.1-schnell (Hugging Face)
    if hf_token:
        try:
            for attempt in range(2):
                if should_stop and should_stop():
                    return None
                prompt = scene_prompt(scene, gi, category, mode=mode, preset=preset,
                                      engine="hf", variant=attempt + 1)
                p = generate_hf_image(prompt, path, hf_token,
                                      seed=7000 + gi * 41 + attempt * 113,
                                      log=log, should_stop=should_stop, **_san_kw(_san))
                if not p:
                    break
                if ledger.accept(gi, p):
                    return _record_ai(gi, p, "HF 웹툰 그림",
                                      "AI 생성 (Hugging Face FLUX.1-schnell · 무료)", "hf")
                _discard_file(p)
                log("그림 %d 이 다시 그린 FLUX 그림도 중복이라 버립니다 (재시도 %d)"
                    % (gi + 1, attempt + 1))
                _ai_sleep(1.5, should_stop)
        except Exception as ex:
            log("FLUX 재시도 실패: %s" % str(ex)[:100])
    # 3) Pollinations FLUX
    for attempt in range(2):
        if should_stop and should_stop():
            return None
        prompt = free_ai_prompt(scene, gi, category, mode=mode, preset=preset,
                                variant=attempt + 1)
        try:
            p = generate_free_ai_image(prompt, path, seed=5000 + gi * 59 + attempt * 211,
                                       log=log, should_stop=should_stop, gap=gap, **_san_kw(_san))
        except Exception as ex:
            log("Pollinations 재시도 실패: %s" % str(ex)[:100])
            p = None
        if not p:
            break
        if ledger.accept(gi, p):
            return _record_ai(gi, p, "무료 AI 그림", "AI 생성 (Pollinations FLUX · 무료 0원)")
        _discard_file(p)
        log("그림 %d 이 다시 그린 Pollinations 그림도 중복이라 버립니다 (재시도 %d)"
            % (gi + 1, attempt + 1))
        _ai_sleep(1.5, should_stop)
    # 4) Wikimedia Commons 역사 자료(사진)
    try:
        got = _wiki_images([scene], data or {}, img_dir, log=log, progress=None,
                           should_stop=should_stop, indices=[gi], span=(0, 100), ledger=ledger)
        if got.get(gi):
            return got[gi]
    except Exception as ex:
        log("위키백과 사진 재시도 실패: %s" % str(ex)[:100])
    return None


def _dedupe_and_fill(scenes, data, img_dir, n, result, log, progress, should_stop,
                     settings, hf_token, engine, mode, preset, stats):
    """v2.3.15 — 결과 목록에서 중복 그림을 버리고, 빈 칸을 장면마다 '다른 그림'으로 다시 채운다.

    돌려막기(good[i % len(good)])는 절대 하지 않는다 — 마지막까지 안 되면
    장면 번호가 크게 찍힌 다른 대체 카드로 남기고 명확한 경고를 로그에 적는다.
    """
    ledger = ImageLedger()
    final = {}
    dups = []
    for i in range(n):
        rec = result.get(i)
        if rec and rec.get("path"):
            if not os.path.isfile(rec["path"]):
                # 파일 확인 불가(시험·가상 경로) — 목록은 그대로 두고 중복 비교에서만 뺀다
                final[i] = rec
                continue
            if ledger.accept(i, rec["path"]):
                final[i] = rec
            else:
                dups.append(i)
                log("그림 %d 이 다른 장면과 같은 그림(중복)이라 버렸습니다 — 새 그림으로 다시 채웁니다"
                    % (i + 1))
                _discard_file(rec["path"])
    if dups:
        stats["duplicate_images_dropped"] = len(dups)
    missing = [i for i in range(n) if i not in final]
    if missing:
        log("그림 %d장면이 비었거나 중복입니다 — 장면마다 다른 그림으로 새로 채웁니다" % len(missing))
        category = (data or {}).get("category") or ""
        try:
            budget = float(os.environ.get("HM_UNIQUE_FILL_SEC") or 240)
        except Exception:
            budget = 240.0
        fill_deadline = time.time() + budget
        for gi in missing:
            if should_stop and should_stop():
                break
            scene = scenes[gi] if gi < len(scenes) else {}
            cat = category or scene.get("category") or ""
            rec = None
            if time.time() < fill_deadline:
                rec = _unique_fill_one(gi, scene, cat, data or {}, img_dir, ledger, log,
                                       should_stop, hf_token, settings or {}, mode, preset)
            if rec:
                final[gi] = rec
                stats["unique_refilled"] = stats.get("unique_refilled", 0) + 1
                continue
            p = placeholder(os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1)), gi)
            ledger.accept(gi, p)
            final[gi] = {"path": p, "credit": "", "license": "", "title": "placeholder",
                         "page": "", "source": "placeholder"}
            log("[품질 경고] 장면 %d 그림을 끝내 새로 만들지 못해 대체 카드로 남깁니다"
                " — 0원 그림 서비스가 모두 막혔을 때 생깁니다" % (gi + 1))
    out = [final[i] for i in range(n)]
    st = uniqueness_stats_records(out)
    stats["images_total"] = st["total"]
    stats["images_unique"] = st["unique"]
    stats["images_duplicate"] = st["duplicates"]
    if st["duplicates"]:
        log("[품질 경고] 같은 그림이 %d장면에 중복 사용되었습니다: %s"
            % (st["duplicates"], ", ".join(str(x) for x in st["duplicateScenes"][:10])))
    else:
        log("그림 고유성 확인: %d장면 모두 서로 다른 그림입니다 (%d/%d)"
            % (st["total"], st["unique"], st["total"]))
    return out, ledger, st


def repair_unique_records(records, scenes, img_dir, data=None, log=print, should_stop=None,
                          settings=None):
    """v2.3.15 — 이미 만들어진 장면 그림 목록을 품질 게이트가 다시 확인할 때 쓰는 안전망.

    중복이 있으면 그 장면만 다른 그림으로 다시 만들고, 결과 목록 전체를 돌려준다.
    """
    settings = settings or {}
    n = len(scenes or records or [])
    result = {}
    for i, r in enumerate(records or []):
        if isinstance(r, dict) and r.get("path"):
            result[i] = r
    stats = {}
    try:
        hf_token = str(settings.get("hfToken") or "").strip()
        mode = story_mod.normalize_mode(settings.get("mode"))
        preset = story_mod.normalize_preset(settings.get("storyPreset"), mode)
        out, _ledger, uni = _dedupe_and_fill(
            scenes or [{} for _ in range(n)], data or {}, img_dir, n, result, log=log,
            progress=None, should_stop=should_stop, settings=settings, hf_token=hf_token,
            engine="free", mode=mode, preset=preset, stats=stats)
        return out, uni
    except Exception as ex:
        _log_line = getattr(log, "__call__", None)
        if _log_line:
            try:
                log("그림 중복 재생성 실패: %s" % str(ex)[:100])
            except Exception:
                pass
        return [result.get(i) or {} for i in range(n)], {"total": n, "unique": n, "duplicates": 0}


def _sleep_images(scenes, workdir, settings, stats, log, progress, should_stop, plan):
    """v2.3.23 — 🌙 수면 낭독: 고화질 배경 1~3장만 0원으로 만들고 장면에 순환 적용한다.

    ① Hugging Face 무료 고화질(토큰 있으면) → ② 무료 AI(Pollinations) → ③ 실패한 배경은
    0원 절차적 밤 풍경(engine/sleep.py make_fallback_background)으로 반드시 채운다.
    인물 클로즈업 없음 — 얼굴이 망가질 일이 없다. 유료 그림 엔진은 쓰지 않는다(0원).
    """
    from . import sleep as sleep_mod
    settings = settings or {}
    stats = stats if stats is not None else {}
    img_dir = ensure_dir(os.path.join(workdir, "images"))
    preset = settings.get("storyPreset") or plan.get("preset") or ""
    title = str(plan.get("title") or "").strip()
    n_scenes = max(1, len(scenes or []))
    n_bg = sleep_mod.bg_count(plan.get("minutes") or settings.get("minutes") or 30, n_scenes)
    prompts = sleep_mod.background_scenes(title, preset, n_bg)
    hf_token = str(settings.get("hfToken") or "").strip()
    got = {}
    if hf_token and settings.get("hfPreferred", True):
        try:
            got = _hf_images(prompts, img_dir, hf_token, log, progress, should_stop,
                             mode="sleep", preset=preset) or {}
        except Exception as ex:
            log("수면 배경 고화질 생성을 건너뜁니다: %s" % str(ex)[:110])
            got = {}
    missing = [i for i in range(len(prompts)) if i not in got]
    if missing:
        try:
            more = _free_ai_images([prompts[i] for i in missing], {}, img_dir, log, progress,
                                   should_stop, indices=missing, span=(30, 50), mode="sleep",
                                   preset=preset) or {}
            got.update(more)
        except Exception as ex:
            log("수면 배경 무료 AI 생성을 건너뜁니다: %s" % str(ex)[:110])
    paths = []
    for i in range(len(prompts)):
        rec = got.get(i)
        p = (rec or {}).get("path") or ""
        if not p or not os.path.isfile(p):
            p = os.path.join(img_dir, "sleep_bg_%02d.jpg" % (i + 1))
            try:
                sleep_mod.make_fallback_background(p, variant=i, seed=sum(ord(c) for c in title) or 3)
                log("수면 배경 %d — 0원 절차적 밤 풍경으로 채웠습니다" % (i + 1))
            except Exception as ex:
                log("수면 배경 %d 절차적 생성 실패: %s" % (i + 1, str(ex)[:100]))
                continue
        paths.append(p)
    if not paths:
        p = os.path.join(img_dir, "sleep_bg_01.jpg")
        sleep_mod.make_fallback_background(p, variant=0, seed=3)
        paths = [p]
    stats["sleep_backgrounds"] = len(paths)
    stats["image_engine"] = "free"
    stats["mode"] = "sleep"
    out = []
    for i in range(n_scenes):
        p = paths[i % len(paths)]
        out.append({"path": p, "source": "sleep_bg",
                    "credit": "수면 배경 AI 일러스트 (0원)", "license": "AI generated",
                    "title": "수면 배경 %d" % ((i % len(paths)) + 1), "page": "",
                    "bgIndex": i % len(paths)})
    log("수면 배경 %d장 완성 — %d장면에 잔잔하게 순환 적용 (0원 · 인물 클로즈업 없음)"
        % (len(paths), n_scenes))
    if progress:
        progress(100, "수면 배경 준비 완료")
    return out


def build_image_plan(scenes, data, workdir, log=print, progress=None, should_stop=None,
                     settings=None, stats=None, plan=None):
    """장면마다 쓸 그림/사진을 준비한다.

    settings["imageEngine"]: free | photo | hf | nano3 | flash
    settings["imageFallback"]: 유료 실패 시 위키백과 사진으로 대체
    settings["freeImageFallback"]: "wiki" 면 무료 AI 그림이 실패한 칸을 위키백과 사진으로
        (기본은 양피지 대체 카드 — 무료 모드에 엉뚱한 현실 사진이 섞이지 않게)
    v2.3.23 — sleep 모드는 고화질 배경 1~3장만(0원), chart 모드는 서버가 chart.build_stills 로
        직접 그린다(여기서는 빈 목록).
    """
    settings = settings or {}
    stats = stats if stats is not None else {}
    mode = story_mod.normalize_mode(settings.get("mode"))
    preset = story_mod.normalize_preset(settings.get("storyPreset"), mode)
    if story_mod.is_story(mode) and preset == story_mod.SENIOR_PRESET:
        # v2.3.79 — 연속 장면이 같은 구도(창가·실루엣·뒷모습)면 다른 소재로 교대한 사본으로 그린다
        try:
            scenes = story_mod.rotate_senior_compositions(scenes)
        except Exception:
            pass
    if story_mod.is_chart(mode):
        return []
    if story_mod.is_health(mode):
        return []          # v2.3.29 — 건강창고: 서버가 health.build_stills 로 직접 그린다
    if story_mod.is_sleep(mode):
        return _sleep_images(scenes, workdir, settings, stats, log, progress, should_stop, plan or {})
    engine = settings.get("imageEngine") or "free"
    if engine not in IMAGE_MODELS:
        engine = "free"
    # v2.3.1 — 웹툰·실화 스토리 모드에서 무료 그림을 고르면, HF 토큰이 있을 때
    # Hugging Face FLUX.1-schnell 을 먼저 쓴다(선이 훨씬 또렷). 없으면 Pollinations 로 그대로.
    hf_token = str(settings.get("hfToken") or "").strip()
    # v2.3.88 — 시니어 인생사연(story · senior)은 고화질 실사 사진으로만 채운다(AI 그림 폴백 금지)
    senior_photo_mode = bool(story_mod.is_senior(mode, preset) and engine in ("free", "hf", "photo"))
    if engine == "hf" and not hf_token:
        log("Hugging Face 토큰이 없어 무료 AI 그림(Pollinations)으로 그립니다")
        engine = "free"
    if (engine == "free" and hf_token and settings.get("hfPreferred", True)
            and story_mod.is_story(mode) and not senior_photo_mode):
        log("웹툰 화풍은 무료 고화질(Hugging Face FLUX.1-schnell)로 그립니다")
        engine = "hf"
    stats.setdefault("image_engine", "photo" if senior_photo_mode else engine)
    stats.setdefault("mode", mode)
    img_dir = ensure_dir(os.path.join(workdir, "images"))
    n = len(scenes)
    # v2.3.88 — 🎧 인생사연 라디오 오디오북 레이아웃(기본): 배경 1~2장(2K) + 핵심 액자 카드 8~10장
    if senior_photo_mode:
        try:
            from . import audiobook as audiobook_mod
            if audiobook_mod.is_audiobook(mode, preset, settings):
                try:
                    out_ab = audiobook_mod.build_audiobook_images(
                        scenes, data or {}, img_dir, settings, log=log, progress=progress,
                        should_stop=should_stop, stats=stats, plan=plan or {})
                    if out_ab and len(out_ab) == n and all(r and r.get("path") for r in out_ab):
                        # 밝기 가드(감마 보정만 — 배경·카드 합성이라 재생성 없음)
                        try:
                            from . import brightness as bright_mod
                            out_ab, _brep = bright_mod.guard_scene_images(
                                out_ab, log=log, should_stop=should_stop)
                            stats["brightness"] = _brep
                            log("[밝기 가드] " + str(_brep.get("line") or ""))
                        except Exception as ex:
                            log("그림 밝기 가드를 건너뜁니다: %s" % str(ex)[:100])
                        stats["ai_images"] = 0
                        stats["free_images"] = 0
                        try:
                            from .util import write_json
                            write_json(os.path.join(img_dir, "출처.json"),
                                       [{"file": r.get("title", ""), "credit": r.get("credit", ""),
                                         "license": r.get("license", ""), "page": r.get("page", ""),
                                         "source": r.get("source", ""), "role": r.get("audiobookRole", "")}
                                        for r in out_ab])
                        except Exception:
                            pass
                        if progress:
                            progress(100, "그림 준비 완료")
                        return out_ab
                    log("오디오북 그림이 비어 일반 실사 사진 흐름으로 계속합니다")
                except Exception as ex:
                    log("오디오북 레이아웃을 만들지 못해 일반 실사 사진 흐름으로 계속합니다: %s" % str(ex)[:120])
        except Exception:
            pass
    result = {}
    ledger = ImageLedger()
    # v2.3.9 — 0원 자동 검수(무료 Gemini Vision). 키가 없으면 None → 규칙 기반만 돈다.
    reviewer = None
    judged = fixed = 0
    if engine in ("free", "hf") and not story_mod.is_story(mode):
        try:
            from . import review as review_mod
            reviewer = review_mod.make_reviewer(settings, log=log)
            if reviewer:
                log("그림 자동 검수 켜짐 — 무료 Gemini Vision 이 얼굴·기모노·유럽 성·현대 원룸을 확인합니다 (0원)")
            else:
                log("그림 자동 검수는 무료 Gemini 키가 없어 건너뜁니다 (규칙 기반 필터는 그대로 켜져 있습니다)")
        except Exception as ex:
            log("그림 자동 검수를 켜지 못했습니다(그림은 그대로 그립니다): %s" % str(ex)[:100])
            reviewer = None

    if senior_photo_mode:
        # v2.3.88 — 🖼 고화질 실사 사진 우선(0원) · 최소 가로 1920px · 대사 연관 구체 피사체 ·
        #   빈 공간(빈 방·빈 창가) ≤ 15% · 연속 0회 · 같은 사진 중복 0 · AI 그림(HF/Pollinations) 폴백 없음
        try:
            from . import senior_photos as senior_photos_mod
            raw = senior_photos_mod.build_senior_photos(
                scenes, data or {}, img_dir, settings, log=log, progress=progress,
                should_stop=should_stop, stats=stats, plan=plan or {})
            result = {i: r for i, r in enumerate(raw or []) if r and r.get("path")}
        except Exception as ex:
            log("실사 사진 매칭을 이어가지 못했습니다: %s" % str(ex)[:120])
            result = {}
    elif engine == "hf":
        _set_ledger(ledger)
        try:
            result = _hf_images(scenes, img_dir, hf_token, log, progress, should_stop,
                                mode=mode, preset=preset)
        except HFError as ex:
            log("Hugging Face 그림을 이어가지 못했습니다 (%s) — 무료 AI 그림으로 채웁니다"
                % str(ex)[:100])
            result = {}
        missing = [i for i in range(n) if i not in result]
        if missing:
            log("Hugging Face 로 못 그린 %d장을 무료 AI 그림(Pollinations)으로 채웁니다" % len(missing))
            if progress:
                progress(60, "남은 장면을 무료 AI 그림으로 채우는 중…")
            try:
                result.update(_free_ai_images([scenes[i] for i in missing], data, img_dir, log,
                                              progress, should_stop, indices=missing,
                                              span=(60, 40), gap=settings.get("freeAiGap"),
                                              mode=mode, preset=preset,
                                              **({"reviewer": reviewer} if reviewer else {})))
            except Exception as ex2:
                log("무료 AI 보충 실패: %s" % str(ex2)[:100])
    elif engine == "photo":
        # v2.3.7 — 실제 옛 사진 + 컬러 복원 (0원). 사진이 없는 장면만 무료 AI 일러스트로 채운다.
        result = _archive_images(scenes, data, img_dir, log, progress, should_stop,
                                 settings=settings, stats=stats, mode=mode, preset=preset)
    elif engine == "free":
        # v2.3.14 — 무료 그림도 '고화질 우선': Z-Image-Turbo → Qwen-Image → FLUX.1-schnell → Pollinations
        #   (역사 다큐만 · 토큰이 있을 때. 스토리·웹툰 모드는 기존 FLUX 흐름 그대로)
        hd_first = bool(hf_token) and bool(settings.get("hfPreferred", True)) \
            and not story_mod.is_story(mode)
        if hd_first:
            _set_ledger(ledger)
            try:
                result = _hd_images(scenes, img_dir, hf_token, log, progress, should_stop,
                                    mode=mode, preset=preset, span=(0, 60))
            except freeimg.FreeHDError as ex:
                log("0원 고화질 그림이 막혔다 (%s) — FLUX.1-schnell → 무료 AI 그림으로 넘어갑니다"
                    % str(ex)[:100])
                result = {}
            except Exception as ex:
                log("0원 고화질 그림을 건너뜁니다: %s" % str(ex)[:100])
                result = {}
            missing = [i for i in range(n) if i not in result]
            if missing:
                log("고화질로 못 그린 %d장을 FLUX.1-schnell 로 채웁니다" % len(missing))
                try:
                    result.update(_hf_images([scenes[i] for i in missing], img_dir, hf_token, log,
                                             progress, should_stop, indices=missing,
                                             span=(60, 25), mode=mode, preset=preset))
                except Exception as ex:
                    log("FLUX.1-schnell 보충 실패: %s" % str(ex)[:100])
            missing = [i for i in range(n) if i not in result]
            if missing:
                log("남은 %d장을 무료 AI 그림(Pollinations)으로 채웁니다" % len(missing))
                try:
                    result.update(_free_ai_images([scenes[i] for i in missing], data, img_dir, log,
                                                  progress, should_stop, indices=missing,
                                                  span=(85, 15), gap=settings.get("freeAiGap"),
                                                  mode=mode, preset=preset,
                                                  **({"reviewer": reviewer} if reviewer else {})))
                except Exception as ex:
                    log("무료 AI 보충 실패: %s" % str(ex)[:100])
            stats["hd_images"] = sum(1 for r in result.values() if r.get("engine") == "hd")
        else:
            _set_ledger(ledger)
            result = _free_ai_images(scenes, data, img_dir, log, progress, should_stop,
                                     gap=settings.get("freeAiGap"), mode=mode, preset=preset,
                                     **({"reviewer": reviewer} if reviewer else {}))
        missing = [i for i in range(n) if i not in result]
        if missing and str(settings.get("freeImageFallback") or "").lower() == "wiki":
            log("무료 AI 그림 %d장을 위키백과 사진으로 보충합니다" % len(missing))
            result.update(_wiki_images([scenes[i] for i in missing], data, img_dir, log, progress,
                                       should_stop, indices=missing, span=(88, 12)))
        elif missing:
            log("무료 AI 그림 %d장이 비었습니다 — 장면마다 다른 그림으로 다시 채웁니다" % len(missing))
    else:
        key = settings.get("paidGeminiKey") or ""
        if not key:
            raise RuntimeError("유료 Gemini API 키가 없습니다. 설정 → 유료 키 칸에 넣어 주세요. "
                               "(그림 엔진을 '무료'로 바꾸면 0원으로 만들 수 있습니다)")
        model = IMAGE_MODELS[engine]["model"]
        log("시네마틱 그림 엔진: %s · %d장" % (IMAGE_MODELS[engine]["label"], n))
        aspect = settings.get("imageAspect", "16:9")
        result = _generate_paid(scenes, img_dir, model, key, list(range(n)), log, progress, stats,
                                should_stop, span=(0, 100), aspect=aspect,
                                mode=mode, preset=preset)
        # v2.3.27 — 구도가 너무 비슷한 그림(같은 화면 반복)은 다른 앵글로 다시 그린다
        try:
            _regenerate_paid_similar(scenes, img_dir, model, key, result, log=log,
                                     should_stop=should_stop, aspect=aspect, mode=mode,
                                     preset=preset, stats=stats)
        except Exception as ex:
            log("비슷한 구도 그림 다시 그리기를 건너뜁니다: %s" % str(ex)[:100])
        missing = [i for i in range(n) if i not in result]
        if missing:
            if settings.get("imageFallback", True):
                log("그림 %d장을 못 만들어 위키백과 사진으로 대체합니다" % len(missing))
                if progress:
                    progress(80, "대체 사진을 찾는 중…")
                free = _wiki_images([scenes[i] for i in missing], data, img_dir, log, progress,
                                    should_stop, indices=missing, span=(80, 20))
                for gi, rec in free.items():
                    rec["source"] = "wikimedia"
                    result[gi] = rec
                stats["fallback_images"] = len(free)
            else:
                log("그림 %d장이 비었습니다 (대체 사진 꺼짐)" % len(missing))

    # v2.3.15 — 같은 그림 반복 제거: 중복 그림은 버리고, 빈 칸은 장면마다 다른 그림으로 새로 만든다.
    #   (전에는 성공한 몇 장을 돌려막았다 — 이제 절대 금지)
    _set_ledger(None)
    out, ledger, uni = _dedupe_and_fill(
        scenes, data, img_dir, n, result, log=log, progress=progress, should_stop=should_stop,
        settings=settings, hf_token=hf_token, engine=engine, mode=mode, preset=preset, stats=stats)
    # v2.3.15 — Real-ESRGAN 자동 고화질 업스케일(미설치면 백그라운드 자동 설치, 실패 시 기존 업스케일 유지)
    try:
        from . import upscale as upscale_mod
        upscale_mod.enhance_images(
            [r.get("path") for r in out if r.get("source") != "placeholder"],
            log=log, should_stop=should_stop, stats=stats)
    except Exception as ex:
        log("고화질 업스케일 건너뜀(기존 업스케일 유지): %s" % str(ex)[:100])
    # v2.3.81 — 🖼 밝기 가드(현대 인생사연): 생성 직후 모든 장면 그림의 평균 휘도를 재서,
    #   기준(110/255) 보다 어두우면 감마 보정으로 적당히 밝게(목표 140) 올리고,
    #   보정으로도 안 되면 밝은 낮 프롬프트로 한 번 더 그린다. 상한(205)을 넘으면 살짝 낮춘다.
    if story_mod.is_senior(mode, preset):
        try:
            from . import brightness as bright_mod
            _san_b = prompt_sanitizer_for(mode, preset)
            try:
                _base_gap = float(settings.get("freeAiGap") or 6.0)
            except Exception:
                _base_gap = 6.0

            def _bright_regen(gi, path, old_mean):
                if not (0 <= gi < len(scenes)):
                    return False
                sc = scenes[gi] or {}
                if senior_photo_mode:
                    # v2.3.88 — 시니어 사연은 AI 그림 대신 더 밝은 실사 사진으로 바꾼다
                    try:
                        from . import senior_photos as senior_photos_mod
                        log("그림 %d 이 너무 어두워(평균 %.0f) 밝은 실사 사진으로 다시 찾습니다"
                            % (gi + 1, float(old_mean or 0)))
                        return bool(senior_photos_mod.regen_bright(
                            sc, gi, path, settings, log=log, should_stop=should_stop))
                    except Exception as ex:
                        log("밝은 실사 사진 재탐색 실패: %s" % str(ex)[:100])
                        return False
                prompt = free_ai_prompt(sc, gi, data.get("category") or sc.get("category") or "",
                                        mode=mode, preset=preset, variant=3)
                log("그림 %d 이 너무 어두워(평균 %.0f) 밝은 낮 구도로 다시 그립니다" % (gi + 1, float(old_mean or 0)))
                got = generate_free_ai_image(prompt, path, seed=9000 + gi * 41 + 5, log=log,
                                             should_stop=should_stop, gap=min(_base_gap, 25.0),
                                             **_san_kw(_san_b))
                return bool(got)

            out, _brep = bright_mod.guard_scene_images(out, log=log, should_stop=should_stop,
                                                        regen=_bright_regen)
            stats["brightness"] = _brep
            log("[밝기 가드] " + str(_brep.get("line") or ""))
            if int(_brep.get("darkSceneCount") or 0) > 0:
                log("[밝기 가드 경고] 보정·재생성 뒤에도 기준(%.0f) 미달 %d장: 장면 %s"
                    % (float(_brep.get("floor") or 0), int(_brep.get("darkSceneCount") or 0),
                       ", ".join(str(x) for x in (_brep.get("darkScenes") or [])[:12])))
        except Exception as ex:
            log("그림 밝기 가드를 건너뜁니다: %s" % str(ex)[:100])
    ai = sum(1 for r in out if r.get("source") == "ai")
    # v2.3.9 — 검수 결과 요약(로그·검수보고·화면)
    fixed = sum(1 for r in out if r.get("review"))
    if reviewer is not None:
        try:
            from . import review as review_mod
            judged = int(getattr(reviewer, "calls", 0) or 0)
            stats["image_review"] = review_mod.review_stats(judged, fixed, reviewer)
            line = review_mod.summary_text(stats["image_review"])
            if line:
                log(line)
        except Exception:
            pass
    wo = sum(1 for r in out if r.get("source") == "wikimedia")
    if senior_photo_mode:
        sp = stats.get("senior_photos") or {}
        log("그림 준비 완료: 실사 스톡 사진 %d장 (고화질 가로 %dpx+ %d장 · 선명 차선 %d장 · 빈 공간 %d장 · 0원 · AI 그림 0장)"
            % (n - sum(1 for r in out if r.get("source") == "placeholder"), 1920,
               int(sp.get("hires") or 0), int(sp.get("fallback") or 0),
               int(sp.get("emptySpaceCount") or 0)))
    elif engine == "photo":
        arch = sum(1 for r in out if r.get("source") == "archive")
        col = sum(1 for r in out if r.get("source") == "archive" and r.get("colorized"))
        log("그림 준비 완료: 실제 옛 사진 %d장(컬러 복원 %d장) · 무료 AI 일러스트 %d장 (0원)"
            % (arch, col, ai))
    elif engine == "hf":
        log("그림 준비 완료: Hugging Face 무료 고화질 %d장 · 위키백과 사진 %d장 (0원)" % (ai, wo))
    elif engine == "free":
        log("그림 준비 완료: 무료 AI 그림 %d장%s · 위키백과 사진 %d장 (0원)"
            % (ai, (" (그중 0원 고화질 %d장)" % stats["hd_images"]) if stats.get("hd_images") else "", wo))
    else:
        log("그림 준비 완료: AI 생성 %d장 · 위키백과 사진 %d장" % (ai, wo))
    stats["ai_images"] = ai
    stats["free_images"] = wo
    if progress:
        progress(100, "그림 준비 완료")
    try:
        from .util import write_json
        write_json(os.path.join(img_dir, "출처.json"),
                   [{"file": r.get("title", ""), "credit": r.get("credit", ""),
                     "license": r.get("license", ""), "page": r.get("page", ""),
                     "source": r.get("source", ""), "year": r.get("year") or 0,
                     "colorized": bool(r.get("colorized")),
                     "method": r.get("method", ""), "period": bool(r.get("period")),
                     "sweep": float(r.get("sweep") or 0)} for r in out])
    except Exception:
        pass
    return out
