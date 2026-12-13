# -*- coding: utf-8 -*-
"""3단계 — 장면 그림: 무료(0원 AI 그림) 또는 유료 시네마틱 생성(Nano Banana).

· 무료 : Pollinations FLUX 로 장면마다 시네마틱 역사 그림을 새로 그린다 (0원·열쇠 없음)
         옛 위키백과·커먼즈 '사진' 검색은 기본으로 쓰지 않는다(현대 사진이 섞이는 문제).
· 유료 : gemini-nano-banana-3 / gemini-3.1-flash-image (engine/media.py)
무료 AI 그림이 안 되는 칸은 양피지 대체 카드로 채워 영상이 멈추지 않게 한다.
"""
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

from . import media
from . import topics as topics_mod
from .cost import IMAGE_MODELS
from .util import UA, ensure_dir

COMMONS = "https://commons.wikimedia.org/w/api.php"
BAD_WORDS = ("logo", "icon", "symbol", "coat of arms", "flag of", "disambig", "edit-",
             "question book", "ambox", "nuvola", "gnome", "crystal", "commons-",
             "wiki letter", "padlock", "emblem", "barnstar", "stub", "portal", "userbox",
             "signature", "speaker icon", "red pencil", "folder", "crystal clear")
OK_MIME = ("image/jpeg", "image/png", "image/webp")

# 시네마틱 역사 다큐 화풍 고정 문구
STYLE = ("realistic cinematic film still, museum-grade historical oil painting, "
         "golden rim light with soft volumetric haze, dramatic chiaroscuro, "
         "fine 35mm film grain, shallow depth of field, rich natural textures, "
         "muted filmic color grade, 16:9 widescreen cinematic composition, "
         "no text, no modern objects")
SHOTS = ["wide establishing shot", "medium shot", "over-the-shoulder shot",
         "intimate close-up", "low angle dramatic shot", "high wide shot"]
NEGATIVE = ("no lettering, no captions, no watermark, no logo, no signage, no subtitles, "
            "no modern clothing or objects, no modern buildings, no photorealistic modern scene, "
            "no cartoon, no anime, no plastic 3D look, no game render, no illustration outline, "
            "historically accurate period detail, "
            # v2.2.6 — 노란 딱지 회피: 유혈·시신만 빼고 긴장감·서스펜스는 살린다
            "no blood, no gore, no corpses, no mutilated bodies, no visible graphic injury, "
            "no weapon pointed at the viewer, no sensational gore")


def scene_prompt(scene, i=0, category=""):
    """장면 → 영문 시네마틱 프롬프트. 사건·재난 편은 절제된 다큐 재현 지침을 붙인다."""
    p = (scene.get("imagePromptEn") or "").strip()
    if not p:
        p = (scene.get("imagePromptEn") or scene.get("keyword_en") or scene.get("heading") or "").strip()
    shot = (scene.get("shot") or SHOTS[i % len(SHOTS)]).strip()
    cat = category or scene.get("category") or ""
    neg = NEGATIVE
    extra = topics_mod.image_guard(cat)
    if extra:
        neg = neg + ", " + extra
    if p.lower().startswith(STYLE[:20].lower()):
        return "%s. %s. %s" % (p, neg, shot)
    return "%s. %s. %s. %s" % (p, STYLE, shot, neg)


# ------------------------------------------------------------------ 무료: 0원 AI 그림 (Pollinations FLUX)
# 2026-12 확인: https://image.pollinations.ai/prompt/... 는 열쇠(API key) 없이 0원으로 동작한다.
#   · 비로그인 한도 = 같은 IP에서 45초에 1장 → 장당 약 45초 간격으로 천천히 그린다(30장 ≈ 25분).
#   · width=1280 을 보내도 1024x576 으로 돌아온다(무료 상한). 그래서 1024x576 으로 요청한다.
#   · 응답 오른쪽 아래에 pollinations.ai 워터마크가 찍혀 오므로 저장할 때 잘라 낸다.
#   · 402 FREE_LIMIT / 503 SERVICE_UNAVAILABLE 모두 본문에 "Retry after Ns" 를 준다 → 그만큼 쉰다.
FREE_AI_URL = "https://image.pollinations.ai/prompt/"
FREE_AI_MODEL = "flux"
FREE_AI_W, FREE_AI_H = 1024, 576
FREE_AI_GAP = 47.0            # 같은 IP 45초/1장 + 여유 2초
FREE_AI_TIMEOUT = 180
FREE_AI_MAX_WAIT = 6 * FREE_AI_GAP   # 한 장에 매달리는 최대 시간(약 5분)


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


FREE_COLOR = ("rich warm color palette, deep shadows with warm golden highlights, "
              "natural vivid color, crisp fine detail, epic scale, "
              "full-frame edge-to-edge composition, no frame, no border, no letterbox")
# FLUX 는 부정어(no ...)를 거의 듣지 않고 프롬프트를 앞에서부터 512토큰쯤에서 잘라 낸다.
# 그래서 무료 모드 전용으로 "짧은 긍정 화풍"을 따로 둔다 — 장면 설명을 맨 앞에 두고 화풍을 뒤에 붙인다.
FREE_STYLE = ("cinematic historical oil painting, museum-grade realism, dramatic chiaroscuro, "
              "golden rim light, volumetric haze, 35mm film grain, wide cinematic framing")
FREE_GUARD = ("period-accurate ancient East Asian weapons: bows, spears, swords, halberds; "
              "no firearms, no rifles, no modern helmets, no modern uniforms, no modern objects, "
              "no text, no lettering, no watermark")
KOREA_HINTS = ("korea", "korean", "joseon", "goguryeo", "goryeo", "silla", "baekje",
               "balhae", "gaya", "hanseong", "hanyang", "seoul", "gyeongju", "pyongyang")
KOREA_LOOK = ("Korean historical drama film still, ancient pre-modern Korean setting "
              "(Goguryeo, Silla, Baekje, Joseon), East Asian faces, "
              "period-accurate Korean lamellar armor and robes, "
              "only traditional Korean architecture: tiled roofs, stone walls, dirt roads, "
              "open countryside without any modern city, highway, vehicle or power line")


def free_ai_prompt(scene, i=0, category=""):
    """장면 → 무료 AI 그림 프롬프트(한 줄 영문). 사진 검색이 아니라 '그림'을 그린다.

    FLUX 는 앞쪽 단어를 더 세게 듣기 때문에 ①시대·지역 ②장면 ③화풍 ④색·구도 순으로 쓴다.
    'no ...' 부정어는 거의 무시되므로 길게 늘어놓지 않고 꼭 필요한 것만 뒤에 붙인다.
    """
    base = re.sub(r"\s+", " ", (scene.get("imagePromptEn") or "").strip())
    if not base:
        base = str(scene.get("keyword_en") or scene.get("heading") or "historical scene").strip()
    # '16:9 widescreen cinematic composition' 은 그림 안에 액자를 그리게 만든다 → 전폭 구도로 바꾼다
    base = base.replace("16:9 widescreen cinematic composition", "full-frame edge-to-edge composition")
    low = (base + " " + str(scene.get("keyword_ko") or "")).lower()
    look = KOREA_LOOK if any(k in low for k in KOREA_HINTS) else "East Asian historical painting"
    shot = str(scene.get("shot") or SHOTS[i % len(SHOTS)]).strip()
    p = "%s. %s. %s. %s, %s. %s" % (look, base, FREE_STYLE, shot, FREE_COLOR, FREE_GUARD)
    p = re.sub(r"\s+", " ", p).strip()
    if len(p) > 1200:                     # URL 길이 보호(넘으면 뒤쪽 화풍 문구부터 잘린다)
        p = p[:1200].rsplit(",", 1)[0].rstrip(" .,")
    return p


def free_ai_url(prompt, seed=None, width=FREE_AI_W, height=FREE_AI_H, model=FREE_AI_MODEL):
    params = {"width": int(width), "height": int(height), "model": model,
              "nologo": "true", "enhance": "false", "referrer": "history-maker"}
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


def generate_free_ai_image(prompt, path, seed=None, log=None, should_stop=None,
                           gap=FREE_AI_GAP):
    """무료 AI 그림 1장. 한도·오류를 스스로 풀어 가며 끝까지 시도한다.

    · 45초에 1장 한도라 요청 사이를 gap초씩 벌린다(여러 장을 이어 그릴 때 필수)
    · 402/503 본문의 "Retry after Ns" 를 그대로 존중한다
    · 한 장에 FREE_AI_MAX_WAIT(약 5분) 넘게 매달리지 않는다 → 그 칸은 대체 카드로
    """
    deadline = time.time() + FREE_AI_MAX_WAIT
    hard = 0
    soft = 0
    base_seed = seed
    while hard < 3 and soft < 10 and time.time() < deadline:
        if should_stop and should_stop():
            return None
        if not _ai_gap_wait(gap, should_stop):
            return None
        use_seed = None if base_seed is None else (int(base_seed) + hard + soft * 7)
        url = free_ai_url(prompt, use_seed)
        _ai_mark()
        try:
            raw = _fetch_ai(url)
            _save_ai_image(raw, path)
            return path
        except _RateLimited as ex:
            soft += 1
            wait = max(5.0, min(ex.wait + 1.0, 180.0))
            if log:
                log("무료 AI 한도 — %.0f초 쉬고 다시 (그림 %s)" % (wait, os.path.basename(path)))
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


def _free_ai_images(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                    indices=None, span=(0, 100), gap=None):
    """장면마다 0원 AI 시네마틱 그림을 그린다. {전체 인덱스: record} 반환."""
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    gap = FREE_AI_GAP if gap is None else float(gap)
    total = len(indices)
    if not total:
        return {}
    mins = int(round(total * gap / 60.0))
    log("무료 AI 그림 %d장을 그립니다 (0원 · 열쇠 없음 · 장당 약 %.0f초, 약 %d분)"
        % (total, gap, mins))
    if progress:
        progress(base, "무료 AI 그림 %d장 그리는 중… (약 %d분)" % (total, mins))

    result = {}
    t0 = time.time()
    for pos, gi in enumerate(indices):
        if should_stop and should_stop():
            log("정지 요청 — 무료 AI 그림 %d/%d장에서 멈춥니다" % (pos, total))
            break
        scene = scenes[pos]
        prompt = free_ai_prompt(scene, gi, data.get("category") or scene.get("category") or "")
        fname = "scene_%03d.jpg" % (gi + 1)
        path = os.path.join(img_dir, fname)
        seed = 1000 + (gi + 1) * 37
        if os.path.exists(path):                        # 이어 만들기(중단 후 재개)
            result[gi] = {"path": path, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                          "license": "AI generated", "title": "무료 AI 그림 %d" % (gi + 1),
                          "page": "", "source": "ai"}
        else:
            p = generate_free_ai_image(prompt, path, seed=seed, log=log,
                                       should_stop=should_stop, gap=gap)
            if p:
                result[gi] = {"path": p, "credit": "AI 생성 (Pollinations FLUX · 무료 0원)",
                              "license": "AI generated", "title": "무료 AI 그림 %d" % (gi + 1),
                              "page": "", "source": "ai"}
            else:
                log("무료 AI 그림 %d번 장면을 못 그렸습니다 — 대체 카드로 채웁니다" % (gi + 1))
        done = pos + 1
        if progress:
            left = max(0.0, (time.time() - t0) / done * (total - done)) if done else 0.0
            progress(base + width * 0.02 + width * 0.96 * done / total,
                     "무료 AI 그림 %d/%d장 · 남은 시간 약 %d분" % (done, total, int(left / 60 + 0.5)))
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
                 indices=None, span=(0, 100)):
    """위키백과·커먼즈 '사진'으로 장면을 채운다 — 유료 그림 실패 시 대체용(기본 아님).

    현대 사진이 섞이기 쉬워서 무료 모드에서는 부르지 않는다(설정 freeImageFallback="wiki" 때만).
    {전체 인덱스: record} 반환.
    """
    indices = list(indices if indices is not None else range(len(scenes)))
    base, width = span
    queries = []
    for s in scenes:
        for q in (s.get("keyword_en"), s.get("keyword_ko")):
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
        keys = [q for q in (s.get("keyword_en"), s.get("keyword_ko")) if q]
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
        else:
            plan[gi] = pool[pos % len(pool)]

    if progress:
        progress(base + width * 0.4, "고화질 사진 내려받는 중…")

    result = {}
    lock = threading.Lock()
    done_cache = {}

    def get_one(gi):
        it = plan.get(gi)
        if not it:
            return
        key = it.get("title")
        fname = "scene_%03d.jpg" % (gi + 1)
        with lock:
            if key in done_cache:
                src = done_cache[key]
                if src:
                    result[gi] = dict(src)
                return
        p = os.path.join(img_dir, fname)
        if not os.path.exists(p):
            p = download(it, img_dir, fname, log)
        if p:
            rec = {"path": p, "credit": it.get("credit", ""), "license": it.get("license", ""),
                   "title": it.get("title", ""), "page": it.get("page", ""), "source": "wikimedia"}
            with lock:
                done_cache[key] = rec
                result[gi] = dict(rec)
        else:
            with lock:
                done_cache.setdefault(key, None)

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(get_one, indices))

    spares = [c for c in pool if c["title"] not in used] or pool
    for rounds in range(2):
        miss = [gi for gi in indices if gi not in result]
        if not miss:
            break
        if should_stop and should_stop():
            break
        log("사진 %d칸 다시 시도합니다 (%d차)" % (len(miss), rounds + 1))
        time.sleep(2)

        def retry(gi):
            it = spares[(gi * 3 + rounds) % len(spares)]
            p = download(it, img_dir, "scene_%03d.jpg" % (gi + 1), log)
            if p:
                result[gi] = {"path": p, "credit": it.get("credit", ""), "license": it.get("license", ""),
                              "title": it.get("title", ""), "page": it.get("page", ""),
                              "source": "wikimedia"}

        with ThreadPoolExecutor(max_workers=2) as ex:
            list(ex.map(retry, miss))

    if progress:
        progress(base + width, "무료 사진 준비 완료")
    return result


# ------------------------------------------------------------------ 유료: 시네마틱 생성
def _generate_paid(scenes, img_dir, model, key, indices, log, progress, stats, should_stop,
                   span=(0, 100), aspect="16:9"):
    base, width = span
    lock = threading.Lock()
    done = [0]
    out = {}

    def work(pos):
        gi = indices[pos]
        if should_stop and should_stop():
            return
        path = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
        prompt = scene_prompt(scenes[pos], gi)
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


def placeholder(path, seed=0):
    """사진을 못 구했을 때 쓸 양피지 느낌 카드."""
    from PIL import Image, ImageDraw, ImageFilter
    import random
    rnd = random.Random(seed)
    im = Image.new("RGB", (1920, 1080), (26, 22, 18))
    d = ImageDraw.Draw(im)
    for y in range(1080):
        t = y / 1080
        d.line([(0, y), (1920, y)], fill=(int(38 + 26 * t), int(31 + 20 * t), int(24 + 14 * t)))
    for _ in range(260):
        x, y = rnd.randrange(1920), rnd.randrange(1080)
        c = rnd.randint(20, 60)
        d.ellipse([x, y, x + rnd.randint(1, 3), y + rnd.randint(1, 3)], fill=(c + 10, c + 4, c))
    im = im.filter(ImageFilter.GaussianBlur(0.6))
    im.save(path, "JPEG", quality=90)
    return path


def build_image_plan(scenes, data, workdir, log=print, progress=None, should_stop=None,
                     settings=None, stats=None):
    """장면마다 쓸 그림/사진을 준비한다.

    settings["imageEngine"]: free | nano3 | flash
    settings["imageFallback"]: 유료 실패 시 위키백과 사진으로 대체
    settings["freeImageFallback"]: "wiki" 면 무료 AI 그림이 실패한 칸을 위키백과 사진으로
        (기본은 양피지 대체 카드 — 무료 모드에 엉뚱한 현대 사진이 섞이지 않게)
    """
    settings = settings or {}
    stats = stats if stats is not None else {}
    engine = settings.get("imageEngine") or "free"
    if engine not in IMAGE_MODELS:
        engine = "free"
    stats.setdefault("image_engine", engine)
    img_dir = ensure_dir(os.path.join(workdir, "images"))
    n = len(scenes)
    result = {}

    if engine == "free":
        result = _free_ai_images(scenes, data, img_dir, log, progress, should_stop,
                                 gap=settings.get("freeAiGap"))
        missing = [i for i in range(n) if i not in result]
        if missing and str(settings.get("freeImageFallback") or "").lower() == "wiki":
            log("무료 AI 그림 %d장을 위키백과 사진으로 보충합니다" % len(missing))
            result.update(_wiki_images([scenes[i] for i in missing], data, img_dir, log, progress,
                                       should_stop, indices=missing, span=(88, 12)))
        elif missing:
            log("무료 AI 그림 %d장이 비었습니다 — 대체 카드로 채웁니다" % len(missing))
    else:
        key = settings.get("paidGeminiKey") or ""
        if not key:
            raise RuntimeError("유료 Gemini API 키가 없습니다. 설정 → 유료 키 칸에 넣어 주세요. "
                               "(그림 엔진을 '무료'로 바꾸면 0원으로 만들 수 있습니다)")
        model = IMAGE_MODELS[engine]["model"]
        log("시네마틱 그림 엔진: %s · %d장" % (IMAGE_MODELS[engine]["label"], n))
        aspect = settings.get("imageAspect", "16:9")
        result = _generate_paid(scenes, img_dir, model, key, list(range(n)), log, progress, stats,
                                should_stop, span=(0, 100), aspect=aspect)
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

    # 남은 칸은 재사용/대체 카드로 채워 영상이 멈추지 않게 한다
    good = [result[i] for i in sorted(result)]
    for i in range(n):
        if i in result and result[i]:
            continue
        if good:
            result[i] = dict(good[i % len(good)])
        else:
            p = placeholder(os.path.join(img_dir, "scene_%03d.jpg" % (i + 1)), i)
            result[i] = {"path": p, "credit": "", "license": "", "title": "placeholder",
                         "page": "", "source": "placeholder"}

    out = [result[i] for i in range(n)]
    ai = sum(1 for r in out if r.get("source") == "ai")
    wo = sum(1 for r in out if r.get("source") == "wikimedia")
    if engine == "free":
        log("그림 준비 완료: 무료 AI 그림 %d장 · 위키백과 사진 %d장 (0원)" % (ai, wo))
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
                     "source": r.get("source", "")} for r in out])
    except Exception:
        pass
    return out
