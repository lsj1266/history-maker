# -*- coding: utf-8 -*-
"""v2.3.7 — 실제 옛 사진 수집 (Wikimedia Commons) : '고사진 타임슬립' 화풍.

성재님이 2026-12-15 10:29 에 「그날의 사진첩」의 `100년 전 경주는 이랬습니다` 를 보내며
"이정도 수준만되면좋겠네" 라고 하셨다. 그 영상은 실제 옛 사진에 색을 입힌 것이다.
이 모듈은 그 '실제 옛 사진' 을 0원으로 찾아 온다.

원칙
 ① **실제 사진만** 쓴다 — 지도·도장·그림·우표·신문 지면은 뺀다(옛 사진이 필요한 자리다).
 ② **라이선스가 되는 것만** 쓴다 — 퍼블릭 도메인·CC0·CC BY·CC BY-SA·KOGl 제1유형.
    NC(비영리)·ND(변경금지)·저작권 표시는 수익화 영상에 쓸 수 없으므로 뺀다.
 ③ **옛 사진인지 확인한다** — 촬영·제작 연도가 1975년 이전이거나, 라이선스 자체가
    'PD-old/PD-Art/PD-1996/PD-South Korea' 처럼 오래된 자료임을 밝힌 것만.
    (2021년에 찍은 '불국사 다보탑' 사진이 섞이던 문제를 이 관문이 막는다)
 ④ **찾은 사진의 저작자·라이선스·연도**를 그대로 들고 다닌다 — 설명란 '■ 사진 출처' 와
    화면 우하단 크레딧(`사진 출처 · CC BY-SA`)에 쓰인다.
 ⑤ 못 찾은 장면은 비워 두지 않는다 — v2.3.6 의 밝은 다큐 일러스트로 채운다(images.py).

시험은 네트워크 없이 돈다 — 파싱·판정·배분 함수는 전부 순수 함수다.
"""
import html
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .util import UA, ensure_dir

COMMONS = "https://commons.wikimedia.org/w/api.php"
TIMEOUT = 30
GAP = 1.0                     # 커먼즈 API 예절 — 요청 사이 최소 간격(초). 429 를 막는다.
RETRIES = 3

PHOTO_MIN_YEAR = 1839        # 사진술이 생긴 해 — 이보다 이른 '연도' 는 사진 날짜가 아니다
OLD_MAX_YEAR = 1975           # 이 해 이전에 만들어진 사진만 '옛 사진' 으로 본다
MIN_W, MIN_H = 620, 340       # 1080p 에 2배 이내로 키울 수 있는 최소 크기
GOOD_W = 1200                 # 이보다 크면 우선 고른다
AR_MIN, AR_MAX = 0.6, 2.4     # 16:9 화면에 담을 수 있는 비율(세로 사진은 흐린 배경 위에 얹는다)

OK_MIME = ("image/jpeg", "image/png", "image/webp")

# 라이선스 — 쓸 수 있는 것 / 쓸 수 없는 것
GOOD_LIC = ("public domain", "cc0", "cc by", "cc-by", "kogl type 1", "no restrictions",
            "no known restrictions", "pd")
BAD_LIC = (r"\bnc\b", r"\bnd\b", "noncommercial", "non-commercial", "no derivative",
           "no derivatives", "fair use", "all rights reserved", "non-free",
           "not public domain", "copyrighted")
# 라이선스 자체가 '오래된 자료' 임을 밝히는 것 — 연도 표기가 없어도 옛 사진으로 인정
AGE_LIC = ("pd old", "pd-old", "pd art", "pd-art", "pd-1996", "pd-1923", "pd-1995",
           "pd-south korea", "pd korea", "pd-us", "pd us", "pd-old-")

# 사진이 아닌 것 — 옛 사진 자리에 넣으면 어색하다
BAD_KIND = ("map", "diagram", "chart", "drawing", "engraving", "woodblock", "woodcut",
            "painting", "sketch", "illustration", "lithograph", "seal", "flag", "coat of arms",
            "emblem", "poster", "stamp", "banknote", "manuscript", "document", "newspaper",
            "letter", "book", "cover", "logo", "crest", "calligraphy", "periodical", "journal",
            "sunbo", "ticket", "postcard", "certificate", "banknote", "coin", "banknote",
            "지하철표", "기념표", "티켓", "상장", "훈장", "지폐", "동전", "탁본", "고문서",
            "간행물", "문서", "표창", "기념우표", "기념 패", "명함",
            "신문", "잡지", "순보", "승차권", "입장권", "우표", "엽서", "증서", "화폐",
            "replica", "reproduction", "reconstruction", "miniature", "model of",
            "지도", "고지도", "그림", "목판", "전도", "반도", "삽화", "복제", "모형")
# 화면을 채우기 어려운 것
BAD_WORDS = ("icon", "commons-", "wiki letter", "padlock", "barnstar", "stub", "portal",
             "userbox", "signature", "svg", "diagram", "logo")

BAD = re.compile("|".join(BAD_KIND), re.I)
BAD_LIC_RE = re.compile("|".join(BAD_LIC), re.I)
YEAR_RE = re.compile(r"(?<!\d)(1[5-9]\d\d|20[0-2]\d)(?!\d)")
BOLD_RE = re.compile(r"<[^>]+>")


# ------------------------------------------------------------------ 공통 유틸
_LOCK = threading.Lock()
_LAST = [0.0]


def _throttle(gap=GAP):
    with _LOCK:
        dt = time.time() - _LAST[0]
        if dt < gap:
            time.sleep(gap - dt)
        _LAST[0] = time.time()


def _get(url, timeout=TIMEOUT):
    """커먼즈 요청 — 429/503 은 기다렸다 다시(최대 3회)."""
    last = None
    for attempt in range(RETRIES):
        _throttle()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 503, 502):
                time.sleep(3.0 * (attempt + 1))
                continue
            raise
        except Exception as e:                    # 시간 초과·연결 끊김
            last = e
            time.sleep(1.5 * (attempt + 1))
    raise last if last else RuntimeError("커먼즈 요청 실패")


def _api(params, timeout=TIMEOUT):
    p = dict(params)
    p.setdefault("format", "json")
    p.setdefault("formatversion", 2)
    return json.loads(_get(COMMONS + "?" + urllib.parse.urlencode(p), timeout=timeout)
                      .decode("utf-8"))


def clean(s):
    s = BOLD_RE.sub("", str(s or ""))
    s = html.unescape(s)                 # '&lt;COLLIER'S WEEKLY&gt;' → '<COLLIER'S WEEKLY>'
    return re.sub(r"\s+", " ", s).strip()


def years_in(*texts):
    """문자열들에서 그럴듯한 연도(1500~2026)만 뽑는다."""
    out = []
    for t in texts:
        for y in YEAR_RE.findall(str(t or "")):
            try:
                v = int(y)
            except Exception:
                continue
            if 1500 <= v <= 2026:
                out.append(v)
    return out


def license_ok(lic):
    """수익화 영상에 쓸 수 있는 라이선스인가."""
    t = clean(lic).lower()
    if not t:
        return False
    if BAD_LIC_RE.search(t):
        return False
    return any(g in t for g in GOOD_LIC)


def age_license(lic):
    """라이선스가 '오래된 자료' 임을 밝히는가 (PD-old · PD-Art · PD-1996 …)."""
    t = clean(lic).lower()
    return any(a in t for a in AGE_LIC)


WEAK_YEAR = re.compile(r"(?:taken|photographed|photograph|photo|published|printed|issued|"
                      r"촬영|제작|발행|간행)\D{0,14}(1[5-9]\d\d|20[0-2]\d)", re.I)


def photo_year(title="", description="", date_original="", date=""):
    """사진의 촬영·제작 연도 — **믿을 수 있는 신호만** 본다.

    v2.3.7 — 처음에는 제목·분류·설명의 연도를 모두 훑었는데, 분류의 '1910 monuments and
    memorials' 같은 연도를 집어 2021년에 찍은 부에노스아이레스 다보탑 '복제품' 사진이
    '1910년 불국사' 로 둔갑했다. 그래서 순서를 고정한다.
      ① 제목의 연도('1900s gyeongju', '1930 Cheomseongdae') — 가장 확실
      ② 메타데이터의 원본 날짜(DateTimeOriginal/DateTime)
      ③ 설명글에서 'taken in 1904' 처럼 명시된 연도(약한 신호)
    · 분류의 연도는 쓰지 않는다(건물 준공연도·업로드연도가 섞여 있다).
    """
    def pick(*texts):
        ys = [y for y in years_in(*texts) if PHOTO_MIN_YEAR <= y <= 2026]
        return min(ys) if ys else None

    y = pick(title)
    if y:
        return y
    for d in (date_original, date):
        y = pick(d)
        if y:
            return y
    desc = str(description or "")
    m = WEAK_YEAR.search(desc[:300])
    if m and PHOTO_MIN_YEAR <= int(m.group(1)) <= 2026:
        return int(m.group(1))
    if re.match(r"^[\[(]?\s*(18[3-9]\d|19\d\d|20[0-2]\d)", desc.strip()):
        return pick(desc.strip()[:12])
    return None


def is_photo(title="", categories=""):
    """지도·도장·그림·우표·신문 같은 '사진 아닌 것' 을 뺀다."""
    blob = (str(title or "") + " " + str(categories or "")).lower()
    if any(b in blob for b in BAD_WORDS):
        return False
    return not BAD.search(blob)


def usable(title, ii):
    """화면에 쓸 만한 크기·형식인가."""
    if not ii or str(ii.get("mime") or "") not in OK_MIME:
        return False
    try:
        w = int(ii.get("width") or 0)
        h = int(ii.get("height") or 0)
    except Exception:
        return False
    if w < MIN_W or h < MIN_H:
        return False
    ar = w / float(max(1, h))
    return AR_MIN <= ar <= AR_MAX


def item_record(page, query=""):
    """커먼즈 페이지 하나 → 사진 기록. 쓸 수 없으면 None."""
    ii = (page.get("imageinfo") or [{}])[0]
    title = str(page.get("title") or "")
    if not usable(title, ii):
        return None
    meta = ii.get("extmetadata") or {}

    def val(k):
        return clean((meta.get(k) or {}).get("value", ""))

    lic = val("LicenseShortName") or val("License")
    cats = val("Categories")
    desc = val("ImageDescription")[:600]
    if not license_ok(lic):
        return None
    if not is_photo(title, cats + " " + desc):
        return None
    year = photo_year(title=title, description=desc,
                      date_original=val("DateTimeOriginal"), date=val("DateTime"))
    artist = val("Artist")[:100] or val("Credit")[:100]
    return {
        "title": title,
        "url": ii.get("thumburl") or ii.get("url") or "",
        "width": int(ii.get("width") or 0),
        "height": int(ii.get("height") or 0),
        "credit": artist,
        "license": lic[:60],
        "year": year if (year and year <= OLD_MAX_YEAR) else None,
        "old": bool((year and year <= OLD_MAX_YEAR) or age_license(lic)),
        "page": ii.get("descriptionurl") or "",
        "source": "commons",
        "query": query,
    }


def parse_search(data, query=""):
    """커먼즈 검색 응답 → 사진 기록 리스트 (순수 함수)."""
    out = []
    for p in ((data or {}).get("query", {}) or {}).get("pages") or []:
        rec = item_record(p, query)
        if rec and rec.get("old"):          # 이 모듈은 '옛 사진' 만 다룬다
            out.append(rec)
    return out


def parse_categories(data):
    """커먼즈 분류(namespace 14) 검색 응답 → 분류 이름 리스트 (순수 함수)."""
    out = []
    for p in ((data or {}).get("query", {}) or {}).get("pages") or []:
        t = str(p.get("title") or "")
        if t.lower().startswith("category:"):
            out.append(t)
    return out


def old_only(records):
    return [r for r in records if r.get("old")]


# ------------------------------------------------------------------ 검색
def search_photos(query, limit=25):
    """커먼즈 파일 검색 → 옛 사진 후보."""
    q = clean(query)
    if not q:
        return []
    try:
        d = _api({"action": "query", "generator": "search", "gsrsearch": q,
                  "gsrnamespace": 6, "gsrlimit": int(limit), "prop": "imageinfo",
                  "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 2000})
    except Exception:
        return []
    return old_only(parse_search(d, q))


def search_categories(query, limit=6):
    """주제에 맞는 커먼즈 분류 이름 찾기 ('Gyeongju' → Category:History of Gyeongju)."""
    q = clean(query)
    if not q:
        return []
    try:
        d = _api({"action": "query", "list": "search", "srsearch": q, "srnamespace": 14,
                  "srlimit": int(limit)})
    except Exception:
        return []
    hits = ((d.get("query") or {}).get("search") or [])
    return [clean(h.get("title")) for h in hits if str(h.get("title") or "").lower()
            .startswith("category:")]


def category_files(cat, limit=100):
    """분류 안의 파일 → 옛 사진 후보."""
    if not clean(cat):
        return []
    try:
        d = _api({"action": "query", "generator": "categorymembers", "gcmtitle": cat,
                  "gcmtype": "file", "gcmlimit": int(limit), "prop": "imageinfo",
                  "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 2000})
    except Exception:
        return []
    return old_only(parse_search(d, "cat:" + cat))


def page_images(lang, title, limit=40):
    """위키백과 문서에 실린 사진 중 옛 사진 (주제 핵심 자료)."""
    if not clean(title):
        return []
    try:
        d = _api({"action": "query", "prop": "images", "imlimit": int(limit),
                  "titles": title, "format": "json", "formatversion": 2})
        pages = (d.get("query") or {}).get("pages") or []
        files = [i["title"] for i in (pages[0].get("images") or []) if i.get("title")]
    except Exception:
        return []
    out = []
    for i in range(0, len(files), 20):
        try:
            d = _api({"action": "query", "titles": "|".join(files[i:i + 20]),
                      "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
                      "iiurlwidth": 2000})
        except Exception:
            continue
        out += old_only(parse_search(d, "article:" + str(title)))
    return out


# ------------------------------------------------------------------ 장면별 검색어·배분
def scene_queries(scene, data=None):
    """장면 → 옛 사진 검색어 (영문 우선 — 커먼즈는 한국어 색인이 약하다)."""
    data = data or {}
    qs = []
    # v2.3.8 — scenemap 이 대사·시대·지역으로 만든 검색어를 먼저 쓴다
    for k in ("searchQuery", "keyword_en", "keyword_ko"):
        v = clean((scene or {}).get(k))
        if v and v not in qs:
            qs.append(v)
    head = clean((scene or {}).get("heading"))
    if head and head not in qs:
        qs.append(head)
    place = clean(data.get("en_title"))
    if place and place not in qs:
        qs.append(place)
    return qs[:3]


def _score(rec, scene):
    """장면과 사진의 관련도 — 키워드가 제목·분류·검색어에 있으면 높다."""
    keys = [clean(scene.get(k)).lower() for k in ("keyword_en", "keyword_ko")]
    keys = [k for k in keys if k and len(k) > 2]
    blob = (str(rec.get("title") or "") + " " + str(rec.get("query") or "")).lower()
    score = sum(3 for k in keys if k in blob)
    if rec.get("year"):
        score += 1
    if (rec.get("width") or 0) >= GOOD_W:
        score += 1
    return score


def pick_per_scene(scenes, pools):
    """{장면번호: [후보…]} → {장면번호: 사진}. 같은 사진을 두 번 쓰지 않는다.

    후보가 여럿이면 키워드 일치 → 해상도 → 연도 순으로 고른다.
    """
    used = set()
    out = {}
    order = []
    for i, cands in (pools or {}).items():
        for r in cands or []:
            if r.get("url"):
                order.append((i, r))
    # 점수가 높은 (장면, 사진) 짝부터 채운다
    order.sort(key=lambda x: (-_score(x[1], scenes[x[0]] if x[0] < len(scenes) else {}),
                              x[1].get("year") or 9999, -(x[1].get("width") or 0)))
    for i, r in order:
        if i in out:
            continue
        key = r.get("url") or r.get("title")
        if key in used:
            continue
        used.add(key)
        out[i] = dict(r)
    return out


# ------------------------------------------------------------------ 시대 배경 사진 풀
# v2.3.7 — '100년 전 경주는 이랬습니다' 같은 근대·현대 편은 장소마다 옛 사진이 있는 게 아니다.
#   그래서 그 시대(대한제국 · 일제강점기 · 1900년대 서울/경성)의 실제 사진을 한 풀 모아 두고,
#   장소 사진이 없는 장면에 시대 배경 컷으로 깔아 준다(다큐멘터리의 b-roll 과 같다).
#   ※ 고대·중세 편(삼국·고려·조선 전기)에는 쓰지 않는다 — 1900년대 사진이 섞이면 연도 고증이 깨진다.
PERIOD_CATEGORIES = ("Category:Korean Empire", "Category:People of Korea",
                     "Category:Korea under Japanese rule", "Category:History of Seoul")
PERIOD_MIN_YEAR = 1876          # 이 해 이후를 다루는 편에만 시대 배경 사진을 쓴다(개항기~)
MODERN_WORDS = ("개항", "근대", "현대", "일제", "대한제국", "경성", "한말", "구한말",
                "1900", "1910", "1920", "1930", "1940", "조선 말", "고종", "순종")


def episode_years(scenes, text=""):
    """이번 편이 다루는 연도 범위 — (가장 이른 해, 가장 늦은 해)."""
    blob = str(text or "") + " " + " ".join(
        "%s %s" % ((s or {}).get("heading") or "", (s or {}).get("text") or "")
        for s in (scenes or []))
    ys = years_in(blob)
    if not ys:
        return (None, None)
    return (min(ys), max(ys))


def period_ok(scenes, text=""):
    """시대 배경 사진을 써도 되는 편인가 (근대·현대)."""
    lo, hi = episode_years(scenes, text)
    if hi and hi >= PERIOD_MIN_YEAR:
        return True
    blob = str(text or "") + " " + " ".join((s or {}).get("text") or "" for s in (scenes or []))
    return any(w in blob for w in MODERN_WORDS)


def period_pool(log=print, should_stop=None, extra_categories=None):
    """시대 배경 사진(대한제국·일제강점기·서울) — 중복 없이 모은다."""
    out, seen, seen_cat = [], set(), set()
    cats = list(PERIOD_CATEGORIES) + list(extra_categories or [])
    for cat in cats:
        if should_stop and should_stop():
            break
        low = str(cat).lower()
        if low in seen_cat:
            continue
        seen_cat.add(low)
        for r in category_files(cat, 200):
            key = r.get("url") or r.get("title")
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(r, query=cat, period=True))
    if out:
        log("시대 배경 사진 %d장을 모았습니다 (%s)" % (len(out), " · ".join(c.split(":", 1)[-1]
                                                                 for c in cats[:4])))
    return out


def fill_period(picked, scenes, pool, topic_keys=(), limit=None):
    """장소 사진이 없는 장면을 시대 배경 사진으로 채운다 — 제목·분류가 주제와 가까운 것 먼저."""
    have = set((r.get("url") or r.get("title")) for r in (picked or {}).values())
    rest = [r for r in (pool or []) if (r.get("url") or r.get("title")) not in have]
    if not rest:
        return picked
    keys = [str(k).lower() for k in (topic_keys or []) if k and len(str(k)) > 2]

    def rel(r):
        blob = (str(r.get("title")) + " " + str(r.get("query"))).lower()
        return sum(2 for k in keys if k in blob)

    rest.sort(key=lambda r: (-rel(r), -(1 if (r.get("width") or 0) >= (r.get("height") or 0) else 0),
                             -(r.get("width") or 0), r.get("year") or 9999))
    out = dict(picked or {})
    n = 0
    for i in range(len(scenes or [])):
        if i in out:
            continue
        if limit is not None and n >= limit:
            break
        out[i] = dict(rest.pop(0))
        n += 1
    return out


# ------------------------------------------------------------------ 내려받기
def download(rec, dest_path, log=None, timeout=90):
    """사진 내려받기 — 받은 그대로 저장한다(키우기·복원은 restore.py 담당)."""
    url = str((rec or {}).get("url") or "")
    if not url:
        return None
    try:
        raw = _get(url, timeout=timeout)
    except Exception as ex:
        if log:
            log("옛 사진 내려받기 실패 %s (%s)" % (str(rec.get("title") or "")[:50], str(ex)[:60]))
        return None
    try:
        ensure_dir(os.path.dirname(os.path.abspath(dest_path)))
        with open(dest_path, "wb") as f:
            f.write(raw)
        return dest_path
    except Exception as ex:
        if log:
            log("옛 사진 저장 실패: %s" % str(ex)[:60])
        return None


def collect(scenes, data=None, log=print, progress=None, should_stop=None,
            max_categories=8, query_limit=25, use_period=None):
    """장면들 → {장면번호: 사진 기록} · 후보 수집(검색)만 한다(내려받기·복원은 images.py).

    · 장면 검색어 + 주제 분류(예: 'History of Gyeongju')에서 옛 사진을 모은다.
    · 근대·현대 편이면 시대 배경 사진(대한제국·일제강점기)으로 빈 장면을 채운다.
    · 커먼즈 API 예절상 요청 사이 1초를 쉰다 → 25장면이면 2~4분.
    """
    scenes = list(scenes or [])
    data = data or {}
    if not scenes:
        return {}

    def stop():
        return bool(should_stop and should_stop())

    cache = {}

    def find(q):
        if q in cache:
            return cache[q]
        cache[q] = search_photos(q, query_limit)
        return cache[q]

    pools = {}
    # ① 장면별 검색
    for i, sc in enumerate(scenes):
        if stop():
            break
        cands = []
        for q in scene_queries(sc, data):
            cands += find(q)
            if len(cands) >= 8:
                break
        pools[i] = cands
        if progress:
            progress(min(70.0, 5 + 65.0 * (i + 1) / max(1, len(scenes))),
                     "옛 사진을 찾는 중… (%d/%d 장면 · 후보 %d장)"
                     % (i + 1, len(scenes), sum(len(v) for v in pools.values())))

    # ② 주제 분류 수확 — 'History of Gyeongju' 같은 분류에 옛 사진이 모여 있다
    got = sum(1 for v in pools.values() if v)
    if not stop() and got < len(scenes):
        keys = []
        for sc in scenes:
            for k in ("keyword_en", "keyword_ko"):
                v = clean(sc.get(k))
                if v and v not in keys and len(v) > 2:
                    keys.append(v)
        for t in (data.get("en_title"), data.get("title")):
            t = clean(t)
            if t and t not in keys and len(t) > 2:
                keys.append(t)
        seen_cat = set()
        tried = 0
        for k in keys:
            if stop() or tried >= max_categories:
                break
            for cat in search_categories(k, 4):
                low = cat.lower()
                if low in seen_cat:
                    continue
                seen_cat.add(low)
                tried += 1
                files = category_files(cat, 100)
                for i, sc in enumerate(scenes):
                    keys_i = [clean(sc.get(x)).lower() for x in ("keyword_en", "keyword_ko")]
                    keys_i = [x for x in keys_i if x and len(x) > 2]
                    for r in files:
                        blob = (str(r.get("title")) + " " + str(r.get("query"))).lower()
                        if any(x in blob for x in keys_i):
                            pools.setdefault(i, []).append(dict(r, query=cat))
                if tried >= max_categories:
                    break
        if progress:
            progress(75, "주제 분류에서 옛 사진을 모았습니다 (분류 %d곳)" % tried)

    # ③ 주제 위키백과 문서의 옛 사진 (마지막 보강)
    if not stop() and sum(1 for v in pools.values() if v) < max(3, len(scenes) // 3):
        for lang, title in (("ko", data.get("title")), ("en", data.get("en_title"))):
            if stop() or not clean(title):
                continue
            files = page_images(lang, title, 40)
            for i, sc in enumerate(scenes):
                keys_i = [clean(sc.get(x)).lower() for x in ("keyword_en", "keyword_ko")]
                keys_i = [x for x in keys_i if x and len(x) > 2]
                for r in files:
                    blob = (str(r.get("title")) + " " + str(r.get("query"))).lower()
                    if any(x in blob for x in keys_i):
                        pools.setdefault(i, []).append(dict(r, query="article:" + str(title)))

    picked = pick_per_scene(scenes, pools)
    cand_n = sum(len(v) for v in pools.values())
    log("옛 사진 후보 %d장 중 %d장면에 배정 (라이선스·연도·크기 관문 통과분)"
        % (cand_n, len(picked)))

    # ④ 시대 배경 사진 — 장소 사진이 없는 장면을 그 시대 실제 사진으로 채운다
    if use_period is None:
        use_period = period_ok(scenes, " ".join(str(data.get(k) or "")
                                               for k in ("title", "en_title")))
    if use_period and not stop() and len(picked) < len(scenes):
        pool = period_pool(log=log, should_stop=should_stop)
        if pool:
            keys = []
            for v in (data.get("title"), data.get("en_title"), data.get("en_title")):
                if clean(v) and clean(v) not in keys:
                    keys.append(clean(v))
            for sc in scenes:
                for k in ("keyword_en", "keyword_ko"):
                    if clean(sc.get(k)) and clean(sc.get(k)) not in keys:
                        keys.append(clean(sc.get(k)))
            before = len(picked)
            picked = fill_period(picked, scenes, pool, topic_keys=keys[:12])
            log("시대 배경 사진 %d장을 빈 장면에 깔았습니다 — 이제 %d/%d장면이 실제 옛 사진입니다"
                % (len(picked) - before, len(picked), len(scenes)))
    return picked


def credit_line(rec):
    """화면 우하단 한 줄 — '사진 출처 · CC BY-SA 4.0' / 연도가 있으면 연도를 앞에."""
    lic = clean((rec or {}).get("license"))
    short = lic
    for pre in ("CC BY-SA", "CC BY", "CC0", "Public domain", "KOGl Type 1", "No restrictions"):
        if lic.lower().startswith(pre.lower().replace(" ", "")) or \
                lic.lower().startswith(pre.lower()):
            short = pre
            break
    if short.lower().startswith("public domain"):
        short = "퍼블릭 도메인"
    elif short.upper().startswith("CC0"):
        short = "CC0"
    y = (rec or {}).get("year")
    head = "사진 출처"
    if y:
        head = "%s년 사진 · %s" % (y, head)
    return "%s · %s" % (head, short) if short else "%s" % head
