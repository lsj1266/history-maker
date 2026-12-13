# -*- coding: utf-8 -*-
"""3단계 — 장면 그림: 무료(위키백과·커먼즈) 또는 유료 시네마틱 생성(Nano Banana).

· 무료 : 위키미디어 커먼즈 + 위키백과 문서 이미지
· 유료 : gemini-nano-banana-3 / gemini-3.1-flash-image (engine/media.py)
실패하면 설정에 따라 위키백과 사진으로 자동 대체한다.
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


# ------------------------------------------------------------------ 무료: 위키미디어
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


def _free_images(scenes, data, img_dir, log=print, progress=None, should_stop=None,
                 indices=None, span=(0, 100)):
    """위키백과·커먼즈로 장면 사진을 채운다. {전체 인덱스: record} 반환."""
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
        result = _free_images(scenes, data, img_dir, log, progress, should_stop)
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
                free = _free_images([scenes[i] for i in missing], data, img_dir, log, progress,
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
    log("그림 준비 완료: AI 생성 %d장 · 무료 사진 %d장" % (ai, wo))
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
