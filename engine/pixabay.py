# -*- coding: utf-8 -*-
"""v2.3.31 — Pixabay 무료 API (사진·영상) 검색·다운로드 · 24시간 로컬 캐시.

성재님 2026-12-22 — 금고에 저장한 Pixabay API 키로 히스토리메이커가 **밝은 실사 사진·영상**을
자동으로 검색·다운로드해 쓰도록 연결한다.

· 이미지 API : https://pixabay.com/api/        (image_type=photo · orientation=horizontal
                                                · safesearch=true · min_width=1280 · per_page=10)
· 영상 API   : https://pixabay.com/api/videos/  (video_type=film · safesearch=true · per_page=10)
· 한국어 검색어는 lang=ko 로 보낸다(영문 검색어는 기본 언어 그대로).
· AI 생성물(isAiGenerated)은 거르고 **실사만** 고른다.
· 키는 런타임에만 읽는다 — `설정.json` 의 `pixabayKey` 또는 환경변수 `PIXABAY_API_KEY`.
  키 값은 코드·캐시 파일 이름·캐시 내용·로그·저장소 어디에도 남기지 않는다.
  (캐시 파일 이름은 키를 뺀 검색 조건의 sha1 이다.)
· 24시간 로컬 캐시 — `cache/pixabay/<kind>_<sha1>.json` 에 검색 결과를 24시간 보관해
  같은 검색어로 API 를 다시 부르지 않는다(시간당 한도 보호).
· 다운로드 — hotlink 금지(Pixabay 약관): 사진·영상은 반드시 내려받아 로컬 파일로 쓴다.
  Pixabay CDN 은 다운로드 요청에 `User-Agent: Mozilla/5.0` 과 `Referer: https://pixabay.com/`
  가 없으면 HTTP 403 Forbidden 을 돌려준다 — 모든 Pixabay 요청에 이 헤더를 붙인다.
"""
import hashlib
import json
import os
import re
import time
import urllib.parse

from . import util

API_PHOTO = "https://pixabay.com/api/"
API_VIDEO = "https://pixabay.com/api/videos/"
CACHE_TTL = 24 * 3600                     # 24시간
CACHE_DIR = os.path.join(util.BASE, "cache", "pixabay")
DL_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
         "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
DL_REFERER = "https://pixabay.com/"
PER_PAGE_DEFAULT = 10                     # 브리프 지정값
PER_PAGE_MIN = 3                          # Pixabay 는 per_page 3~200 만 받는다
PER_PAGE_MAX = 200


# ------------------------------------------------------------------ 키·헤더
def key_from(settings=None):
    """런타임 키 — 설정.json 의 pixabayKey → 환경변수 PIXABAY_API_KEY."""
    s = settings if isinstance(settings, dict) else {}
    return str(s.get("pixabayKey") or os.environ.get("PIXABAY_API_KEY") or "").strip()


def has_key(settings=None):
    return bool(key_from(settings))


def api_headers():
    """Pixabay API·CDN 요청 헤더 — UA Mozilla/5.0 + Referer https://pixabay.com/ (403 방지)."""
    return {"User-Agent": DL_UA, "Referer": DL_REFERER}


def download_headers(url):
    """Pixabay 호스트(cdn.pixabay.com · pixabay.com)면 다운로드 헤더를, 아니면 빈 dict."""
    try:
        host = (urllib.parse.urlparse(str(url or "")).hostname or "").lower()
    except Exception:
        host = ""
    if host == "pixabay.com" or host.endswith(".pixabay.com"):
        return api_headers()
    return {}


def is_pixabay_url(url):
    return bool(download_headers(url))


# ------------------------------------------------------------------ 캐시
def _cache_params(params):
    """캐시 키로 쓸 검색 조건 — key 는 절대 넣지 않는다."""
    return {str(k): str(v) for k, v in (params or {}).items() if str(k).lower() != "key"}


def cache_path(kind, params):
    safe = _cache_params(params)
    raw = json.dumps(safe, sort_keys=True, ensure_ascii=False).encode("utf-8")
    name = "%s_%s.json" % (str(kind), hashlib.sha1(raw).hexdigest()[:16])
    return os.path.join(CACHE_DIR, name)


def cache_read(kind, params, now=None):
    """24시간 안에 저장한 검색 결과면 records 리스트, 아니면 None."""
    path = cache_path(kind, params)
    try:
        if not os.path.isfile(path):
            return None
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        saved = float(d.get("savedAt") or 0.0)
        t = time.time() if now is None else float(now)
        if t - saved < 0 or (t - saved) >= CACHE_TTL:
            return None
        recs = d.get("records")
        return list(recs) if isinstance(recs, list) else None
    except Exception:
        return None


def cache_write(kind, params, records):
    path = cache_path(kind, params)
    try:
        util.write_json(path, {"savedAt": time.time(), "params": _cache_params(params),
                               "records": list(records or [])})
    except Exception:
        pass
    return path


def cache_clear():
    """시험·강제 새로고침용 — cache/pixabay 안의 캐시 파일을 지운다."""
    n = 0
    try:
        for fn in os.listdir(CACHE_DIR):
            if fn.endswith(".json"):
                try:
                    os.remove(os.path.join(CACHE_DIR, fn))
                    n += 1
                except Exception:
                    pass
    except Exception:
        pass
    return n


# ------------------------------------------------------------------ 공통
def _is_korean(text):
    return any("\uac00" <= ch <= "\ud7a3" for ch in str(text or ""))


def _lang_for(query, lang=None):
    if lang:
        return str(lang).strip().lower() or None
    return "ko" if _is_korean(query) else None


def _per_page(limit):
    try:
        n = int(limit or PER_PAGE_DEFAULT)
    except Exception:
        n = PER_PAGE_DEFAULT
    return max(PER_PAGE_MIN, min(PER_PAGE_MAX, n))


def _get_json(url, timeout=18, getter=None):
    """Pixabay API GET → JSON. 429·오류는 그대로 올려 상위가 다음 제공자로 넘어가게 한다."""
    g = getter
    if g is None:
        from . import health
        g = health._http_get
    raw = g(url, headers=api_headers(), timeout=timeout)
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", "replace")
    return json.loads(raw or "{}")


def _error_text(ex):
    """오류 한 줄 — URL·키가 섞이지 않게 상태 코드와 짧은 메시지만."""
    code = getattr(ex, "code", None)
    msg = str(getattr(ex, "reason", "") or ex or "")[:80]
    return ("HTTP %s %s" % (code, msg)).strip() if code else msg


def _rank(recs, query):
    try:
        from . import health
        ok = [r for r in recs if health._photo_ok(r)]
        return list(health._rank_photos(ok, query) or [])
    except Exception:
        return list(recs or [])


# ------------------------------------------------------------------ 사진
def _photo_records(payload, query, real_only=True):
    out = []
    for x in ((payload or {}).get("hits") or []):
        if not isinstance(x, dict):
            continue
        if real_only and x.get("isAiGenerated"):
            continue                              # AI 생성물은 실사가 아니다
        tags = str(x.get("tags") or "").strip()
        # v2.3.44 — 고해상도 URL 우선(fullHD 1920 → 원본 → large 1280). webformat(640) 썸네일은 쓰지 않는다
        hd_url = (str(x.get("fullHDURL") or "").strip()
                  or str(x.get("largeImageURL") or "").strip()
                  or str(x.get("imageURL") or "").strip())
        if not hd_url:
            continue
        rec = {"query": str(query or ""),
               "url": hd_url,
               "title": (tags or str(query or ""))[:80],
               "tags": tags[:300],
               "description": str(x.get("description") or "")[:120],
               "creator": str(x.get("user") or "")[:40],
               "license": "Pixabay License",
               "source": "pixabay",
               "page": str(x.get("pageURL") or ""),
               "width": int(x.get("imageWidth") or 0),
               "height": int(x.get("imageHeight") or 0),
               "id": x.get("id")}
        out.append(rec)
    return out


def photo_params(query, limit=PER_PAGE_DEFAULT, page=1, lang=None):
    params = {"q": str(query or "").strip(), "image_type": "photo",
              "orientation": "horizontal", "safesearch": "true",
              "min_width": "1280", "per_page": str(_per_page(limit))}
    try:
        if int(page or 1) > 1:
            params["page"] = str(int(page))
    except Exception:
        pass
    lg = _lang_for(query, lang)
    if lg:
        params["lang"] = lg
    return params


def search_photos(query, key=None, limit=PER_PAGE_DEFAULT, timeout=18, page=1, lang=None,
                  cache=True, getter=None, real_only=True):
    """Pixabay 이미지 API — 사진 후보 목록(health.search_photos 레코드 모양)."""
    query = str(query or "").strip()
    key = str(key or "").strip()
    if not query or not key:
        return []
    params = photo_params(query, limit=limit, page=page, lang=lang)
    if cache:
        got = cache_read("photo", params)
        if got is not None:
            return got
    call = dict(params, key=key)
    url = API_PHOTO + "?" + urllib.parse.urlencode(call)
    d = _get_json(url, timeout=timeout, getter=getter)
    recs = _rank(_photo_records(d, query, real_only=real_only), query)[: _per_page(limit)]
    if cache and recs:                 # 빈 결과(일시 장애·오타)는 캐시하지 않는다
        cache_write("photo", params, recs)
    return recs


def search_photos_for(query, settings=None, limit=PER_PAGE_DEFAULT, page=1, log=None, **kw):
    """설정/환경의 pixabayKey 로 사진 검색 — 키가 없으면 빈 목록."""
    key = key_from(settings)
    if not key:
        return []
    try:
        return search_photos(query, key, limit=limit, page=page, **kw)
    except Exception as ex:
        if log:
            log("Pixabay 사진 검색 실패(%s): %s" % (query, _error_text(ex)))
        return []


# ------------------------------------------------------------------ 영상
VIDEO_QUALITY_ORDER = ("small", "medium", "large", "tiny")   # 1080p → 1440p → 4K → 720p
_BAD_VIDEO_WORDS = ("logo", "icon", "map", "diagram", "chart", "poster", "screenshot", "clipart",
                    "bikini", "lingerie", "underwear", "topless", "nude", "naked")


def _video_variants(videos):
    out = []
    for q in VIDEO_QUALITY_ORDER:
        v = (videos or {}).get(q) or {}
        if not isinstance(v, dict) or not v.get("url"):
            continue
        out.append({"quality": q, "url": str(v.get("url") or ""),
                    "width": int(v.get("width") or 0), "height": int(v.get("height") or 0),
                    "size": int(v.get("size") or 0), "thumbnail": str(v.get("thumbnail") or "")})
    return out


def _video_ok(rec):
    """실사 영상 배경으로 쓸 수 있는가 — mp4 · 960×540 이상(medium/small) · 가로형 · 금지어 없음.

    v2.3.35 — Pixabay 영상 API 의 small(960×540)·medium(1280×720) 클립을 살린다.
    tiny(640×360) 이하는 계속 거른다.
    """
    url = str((rec or {}).get("url") or "").split("?")[0].lower()
    if not url.startswith("http"):
        return False
    if not url.endswith((".mp4", ".webm", ".mov")):
        return False
    title = (str(rec.get("title") or "") + " " + str(rec.get("tags") or "")).lower()
    if any(w in title for w in _BAD_VIDEO_WORDS):
        return False
    w, h = int(rec.get("width") or 0), int(rec.get("height") or 0)
    if w and h:
        if w < 960 or h < 540:
            return False
        if (w / float(h)) < 1.3:
            return False
    try:
        dur = float(rec.get("duration") or 0)
    except Exception:
        dur = 0.0
    if dur and (dur < 1.0 or dur > 180.0):
        return False
    return True


def _video_records(payload, query, real_only=True):
    out = []
    for x in ((payload or {}).get("hits") or []):
        if not isinstance(x, dict):
            continue
        if real_only and x.get("isAiGenerated"):
            continue
        variants = _video_variants(x.get("videos") or {})
        if not variants:
            continue
        best = variants[0]
        tags = str(x.get("tags") or "").strip()
        rec = {"query": str(query or ""),
               "url": best["url"],
               "title": (tags or str(query or ""))[:80],
               "tags": tags[:300],
               "description": str(x.get("description") or "")[:120],
               "creator": str(x.get("user") or "")[:40],
               "license": "Pixabay License",
               "source": "pixabay",
               "kind": "video",
               "page": str(x.get("pageURL") or ""),
               "width": best["width"], "height": best["height"],
               "quality": best["quality"], "size": best["size"],
               "thumbnail": best.get("thumbnail") or "",
               "variants": variants,
               "duration": float(x.get("duration") or 0.0),
               "id": x.get("id")}
        if _video_ok(rec):
            out.append(rec)
    return out


def video_params(query, limit=PER_PAGE_DEFAULT, page=1, lang=None):
    params = {"q": str(query or "").strip(), "video_type": "film",
              "safesearch": "true", "per_page": str(_per_page(limit))}
    try:
        if int(page or 1) > 1:
            params["page"] = str(int(page))
    except Exception:
        pass
    lg = _lang_for(query, lang)
    if lg:
        params["lang"] = lg
    return params


def search_videos(query, key=None, limit=PER_PAGE_DEFAULT, timeout=20, page=1, lang=None,
                  cache=True, getter=None, real_only=True):
    """Pixabay 영상 API — 실사 영상 후보 목록(mp4 URL·길이·해상도·썸네일 포함)."""
    query = str(query or "").strip()
    key = str(key or "").strip()
    if not query or not key:
        return []
    params = video_params(query, limit=limit, page=page, lang=lang)
    if cache:
        got = cache_read("video", params)
        if got is not None:
            return got
    call = dict(params, key=key)
    url = API_VIDEO + "?" + urllib.parse.urlencode(call)
    d = _get_json(url, timeout=timeout, getter=getter)
    recs = _video_records(d, query, real_only=real_only)
    try:
        from . import health
        recs = list(health._rank_photos(recs, query) or [])
    except Exception:
        pass
    recs = recs[: _per_page(limit)]
    if cache and recs:                 # 빈 결과는 캐시하지 않는다
        cache_write("video", params, recs)
    return recs


def search_videos_for(query, settings=None, limit=PER_PAGE_DEFAULT, page=1, log=None, **kw):
    """설정/환경의 pixabayKey 로 영상 검색 — 키가 없으면 빈 목록."""
    key = key_from(settings)
    if not key:
        return []
    try:
        return search_videos(query, key, limit=limit, page=page, **kw)
    except Exception as ex:
        if log:
            log("Pixabay 영상 검색 실패(%s): %s" % (query, _error_text(ex)))
        return []


# ------------------------------------------------------------------ 밝은 톤 우선
BRIGHT_MIN = 22.0      # 이보다 어두운 사진·영상은 배경으로 쓰지 않는다(밝은 톤 우선)
BRIGHT_GOOD = 70.0     # 이 이상이면 '밝은 컷'으로 먼저 쓴다


def image_luma(path):
    """사진 평균 밝기(0~255) — 작게 줄여 계산."""
    try:
        from PIL import Image, ImageStat
        with Image.open(path) as im:
            g = im.convert("L").resize((32, 18))
            return round(float(ImageStat.Stat(g).mean[0]), 1)
    except Exception:
        return None


def video_luma(path, ffmpeg=None, timeout=20):
    """영상 첫 프레임(0.5초 지점) 평균 밝기(0~255). ffmpeg 가 없거나 실패하면 None."""
    try:
        if not ffmpeg:
            ffmpeg, _fp = util.find_ffmpeg(lambda *_: None)
        if not ffmpeg:
            return None
        import subprocess
        tmp = str(path) + ".luma.jpg"
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", "0.5", "-i", str(path),
                        "-frames:v", "1", "-vf", "scale=32:18", tmp],
                       capture_output=True, timeout=timeout)
        val = image_luma(tmp)
        try:
            os.remove(tmp)
        except Exception:
            pass
        return val
    except Exception:
        return None


def pick_video(queries, settings, dest_dir, tag, limit=4, log=None, used=None,
               searcher=None, downloader=None, min_luma=BRIGHT_MIN, good_luma=BRIGHT_GOOD,
               luma_fn=None, max_tries=3, used_ids=None):
    """쿼리로 Pixabay 실사 영상 하나를 골라 내려받는다 — 밝은 톤 우선 · 없으면 None.

    · AI 생성물·세로 영상·해상도 미달은 search_videos 단계에서 이미 걸러진다.
    · min_luma 보다 어두운 영상은 버리고 다음 후보를 본다. good_luma 이상이면 바로 쓰고,
      그 사이 밝기면 가장 밝은 것을 남겨 둔다.
    · 같은 영상(URL)은 used 로 막아 컷마다 다른 영상을 쓴다.
    """
    key = key_from(settings or {})
    if not key or not queries:
        return None
    used = used if used is not None else set()
    used_ids = used_ids if used_ids is not None else set()
    qs = []
    for q in queries:
        q = str(q or "").strip()
        if q and q not in qs:
            qs.append(q)
    if not qs:
        return None
    searcher = searcher or (lambda q, st, limit=4: search_videos_for(q, st, limit=limit, log=log))
    downloader = downloader or (lambda u, d: download_video(u, d))
    luma_fn = luma_fn or video_luma
    util.ensure_dir(dest_dir)
    safe_tag = re.sub(r"[^A-Za-z0-9_-]", "_", str(tag or "v"))[:40] or "v"
    best = None
    tried = 0
    for q in qs[:3]:
        try:
            cands = list(searcher(q, settings or {}, limit) or [])
        except Exception as ex:
            if log:
                log("Pixabay 영상 검색 실패(%s): %s" % (q, _error_text(ex)))
            continue
        for cand in cands:
            if not isinstance(cand, dict) or tried >= int(max_tries):
                continue
            url = str(cand.get("url") or "")
            cid = str(cand.get("id") or "")
            if not url or url in used or (cid and cid in used_ids):
                continue
            tried += 1
            dest = os.path.join(dest_dir, "vid_%s_%d.mp4" % (safe_tag, tried))
            try:
                downloader(url, dest)
            except Exception:
                continue
            if not os.path.isfile(dest) or os.path.getsize(dest) < 20000:
                continue
            try:
                lv = luma_fn(dest)
            except Exception:
                lv = None
            if lv is not None and float(lv) < float(min_luma):
                try:
                    os.remove(dest)
                except Exception:
                    pass
                continue
            rec = dict(cand)
            rec["path"] = dest
            rec["brightness"] = lv
            rec["credit"] = " · ".join([b for b in (str(cand.get("title") or "")[:60],
                                                    str(cand.get("creator") or ""),
                                                    "Pixabay License", "Pixabay") if b])
            used.add(url)
            if cid:
                used_ids.add(cid)
            if lv is None or float(lv) >= float(good_luma):
                if best is not None and best[1].get("path") != dest:
                    try:
                        os.remove(best[1].get("path"))
                    except Exception:
                        pass
                return rec
            if best is None or (lv or 0) > (best[1].get("brightness") or 0):
                if best is not None:
                    try:
                        os.remove(best[1].get("path"))
                    except Exception:
                        pass
                best = (lv, rec)
            else:
                try:
                    os.remove(dest)
                except Exception:
                    pass
        if tried >= int(max_tries):
            break
    return best[1] if best else None


# ------------------------------------------------------------------ 다운로드 (hotlink 금지)
def download_video(url, dest, timeout=120, max_bytes=120 * 1024 * 1024, getter=None):
    """Pixabay 영상 내려받기 → 로컬 mp4 저장. 실패하면 예외."""
    url = str(url or "").strip()
    if not url.startswith("http"):
        raise RuntimeError("bad video url")
    g = getter
    if g is None:
        from . import health
        g = health._http_get
    raw = g(url, headers=download_headers(url) or None, timeout=timeout)
    if not raw or len(raw) < 20000:
        raise RuntimeError("video too small")
    if len(raw) > int(max_bytes):
        raise RuntimeError("video too large")
    util.ensure_dir(os.path.dirname(os.path.abspath(dest)))
    tmp = str(dest) + ".part"
    with open(tmp, "wb") as f:
        f.write(raw)
    os.replace(tmp, dest)
    return dest


def download_photo(url, dest, timeout=25, getter=None):
    """Pixabay 사진 내려받기 → RGB JPEG 저장(health.download_photo 와 같은 형식)."""
    from PIL import Image
    import io
    url = str(url or "").strip()
    if not url.startswith("http"):
        raise RuntimeError("bad photo url")
    g = getter
    if g is None:
        from . import health
        g = health._http_get
    raw = g(url, headers=download_headers(url) or None, timeout=timeout)
    if not raw or len(raw) < 8000:
        raise RuntimeError("too small")
    im = Image.open(io.BytesIO(raw))
    im.load()
    # v2.3.44 — 저해상도 썸네일 거부(1선 1000×562 미만은 받지 않는다 · 1920×1080 캔버스)
    if im.width < 1000 or im.height < 562:
        raise RuntimeError("resolution too small")
    if im.mode != "RGB":
        im = im.convert("RGB")
    util.ensure_dir(os.path.dirname(os.path.abspath(dest)))
    im.save(dest, "JPEG", quality=92)
    return dest


def sanitize(text):
    """로그·파일에 남길 짧은 문구에서 키처럼 보이는 긴 토큰을 지운다."""
    return re.sub(r"[A-Za-z0-9_-]{28,}", "…", str(text or ""))
