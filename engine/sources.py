# -*- coding: utf-8 -*-
"""1단계 — 자료 수집: 나무위키(시도) + 위키백과 한국어/영어 API."""
import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .util import BROWSER_UA, UA

TIMEOUT = 25


def _get(url, timeout=TIMEOUT, raw=False, browser=False):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": BROWSER_UA if browser else UA,
                "Accept": "text/html,application/json;q=0.9,*/*;q=0.8",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
            return data if raw else data.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 503):
                time.sleep(2.5 * (attempt + 1))
                continue
            raise
        except Exception as e:
            last = e
            time.sleep(1.0 * (attempt + 1))
    raise last


def _api(lang, params):
    params = dict(params)
    params.setdefault("format", "json")
    params.setdefault("formatversion", "2")
    url = "https://%s.wikipedia.org/w/api.php?%s" % (lang, urllib.parse.urlencode(params))
    return json.loads(_get(url))


# ------------------------------------------------------------------ 나무위키
class _NamuParser(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "iframe"}
    KEEP = {"p", "li", "h2", "h3", "h4", "blockquote", "div", "span", "td", "th", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth_skip = 0
        self.in_article = 0
        self.parts = []
        self.depth = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.depth += 1
        if tag in self.SKIP:
            self.depth_skip += 1
        if tag == "article" or (tag in ("div",) and (a.get("class") or "") in ("wiki-content", "content")):
            self.in_article = self.depth
        if tag in ("p", "h2", "h3", "li", "br", "td"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth_skip:
            self.depth_skip -= 1
        if tag in ("p", "h2", "h3", "li", "td"):
            self.parts.append("\n")
        if self.in_article and self.depth <= self.in_article:
            self.in_article = 0
        self.depth = max(0, self.depth - 1)

    def handle_data(self, data):
        if self.depth_skip:
            return
        if self.in_article:
            t = data.strip()
            if t:
                self.parts.append(t + " ")

    def text(self):
        t = "".join(self.parts)
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r"\n\s*\n+", "\n\n", t)
        return t.strip()


def _clean_namu(t):
    """메뉴·각주·편집 안내 등 잡음을 걷어낸다."""
    drop = ["나무위키", "최근 변경", "최근 토론", "특수 기능", "편집", "토론", "역사",
            "이 문서의 내용 중 전체 또는 일부는", "분류:", "둘러보기", "로그인"]
    out = []
    for line in t.split("\n"):
        s = line.strip()
        if not s or len(s) < 2:
            continue
        if any(s.startswith(d) for d in drop):
            continue
        if re.fullmatch(r"[\[\]\d\s.,·:;()~-]{1,20}", s):
            continue
        out.append(s)
    return "\n".join(out)


def fetch_namu(title, log=None):
    url = "https://namu.wiki/w/" + urllib.parse.quote(title.replace(" ", "_"))
    try:
        html = _get(url, browser=True)
        p = _NamuParser()
        p.feed(html)
        body = _clean_namu(p.text())
        if len(body) < 400:
            # article 태그가 없으면 본문 전체에서 긴 문단만 골라낸다
            plain = re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)
            plain = re.sub(r"<[^>]+>", "\n", plain)
            body = _clean_namu(plain)
        if len(body) < 400:
            if log:
                log("나무위키 본문을 읽지 못했습니다 (%d자) — 위키백과로 넘어갑니다" % len(body))
            return None
        if log:
            log("나무위키 본문 %d자 확보" % len(body))
        return {"source": "namu.wiki", "url": url, "title": title, "text": body[:24000]}
    except Exception as ex:
        if log:
            log("나무위키 접속 실패(%s) — 위키백과로 자동 전환합니다" % str(ex)[:80])
        return None


# ------------------------------------------------------------------ 위키백과
def wiki_search(lang, query, limit=6):
    try:
        d = _api(lang, {"action": "query", "list": "search", "srsearch": query,
                        "srlimit": limit, "srprop": "snippet"})
        return [r["title"] for r in (d.get("query", {}).get("search") or [])]
    except Exception:
        return []


def wiki_extract(lang, title):
    try:
        d = _api(lang, {"action": "query", "prop": "extracts", "explaintext": 1,
                        "redirects": 1, "titles": title})
        pages = d.get("query", {}).get("pages") or []
        if not pages:
            return None
        p = pages[0]
        if p.get("missing"):
            return None
        return {"title": p.get("title") or title, "text": (p.get("extract") or "").strip()}
    except Exception:
        return None


def wiki_langlink(lang, title, target="en"):
    try:
        d = _api(lang, {"action": "query", "prop": "langlinks", "lllang": target,
                        "redirects": 1, "titles": title})
        pages = d.get("query", {}).get("pages") or []
        if pages and pages[0].get("langlinks"):
            return pages[0]["langlinks"][0]["title"]
    except Exception:
        pass
    return None


def split_input(text):
    """입력이 URL인지 키워드인지 판별."""
    t = (text or "").strip()
    m = re.match(r"https?://([^/]+)(/.*)?$", t)
    if not m:
        return {"kind": "keyword", "value": t}
    host, path = m.group(1).lower(), (m.group(2) or "")
    title = urllib.parse.unquote(path.split("#")[0])
    if "namu.wiki" in host:
        title = re.sub(r"^/w/", "", title).replace("_", " ")
        return {"kind": "namu", "value": title, "url": t}
    if "wikipedia.org" in host:
        lang = host.split(".")[0]
        title = re.sub(r"^/wiki/", "", title).replace("_", " ")
        return {"kind": "wiki", "value": title, "lang": lang, "url": t}
    return {"kind": "keyword", "value": t}


def collect(user_input, log=print, progress=None):
    """자료 수집 결과 dict."""
    info = split_input(user_input)
    kw = info["value"]
    if not kw:
        raise ValueError("주제나 위키 주소를 입력해 주세요.")

    def prog(p, msg=""):
        if progress:
            progress(p, msg)

    result = {"input": user_input, "keyword": kw, "pages": [], "namu": None,
              "ko": "", "en": "", "title": kw, "image_queries": []}

    # 1) 나무위키
    namu = None
    if info["kind"] in ("namu", "keyword"):
        prog(10, "나무위키 확인 중…")
        namu = fetch_namu(kw, log)
        if namu:
            result["namu"] = {"title": namu["title"], "url": namu["url"], "len": len(namu["text"])}
            result["pages"].append({"site": "나무위키", "title": namu["title"], "url": namu["url"]})
    if info["kind"] == "namu" and not namu:
        log("나무위키가 막혀 있어 위키백과 자료로 대본을 만듭니다.")

    # 2) 위키백과 한국어
    prog(35, "위키백과 한국어 자료 찾는 중…")
    ko_titles = []
    if info["kind"] == "wiki" and info.get("lang") == "ko":
        ko_titles = [info["value"]]
    elif info["kind"] == "wiki" and info.get("lang") == "en":
        ko_titles = wiki_search("ko", info["value"], 3)
    else:
        ko_titles = wiki_search("ko", kw, 4)
    ko_best = None
    for t in ko_titles[:3]:
        ex = wiki_extract("ko", t)
        if ex and len(ex["text"]) > 120:
            if not ko_best or len(ex["text"]) > len(ko_best["text"]):
                ko_best = ex
            if len(ko_best["text"]) > 9000:
                break
    if ko_best:
        result["ko"] = ko_best["text"][:14000]
        result["title"] = ko_best["title"]
        result["pages"].append({"site": "위키백과(한국어)", "title": ko_best["title"],
                                "url": "https://ko.wikipedia.org/wiki/" + urllib.parse.quote(ko_best["title"].replace(" ", "_"))})
        log("위키백과 한국어 '%s' %d자" % (ko_best["title"], len(ko_best["text"])))

    # 3) 위키백과 영어
    prog(55, "위키백과 영어 자료 찾는 중…")
    en_title = None
    if ko_best:
        en_title = wiki_langlink("ko", ko_best["title"], "en")
    if not en_title and info["kind"] == "wiki" and info.get("lang") == "en":
        en_title = info["value"]
    if not en_title:
        cands = wiki_search("en", kw, 3)
        en_title = cands[0] if cands else None
    if en_title:
        ex = wiki_extract("en", en_title)
        if ex and len(ex["text"]) > 120:
            result["en"] = ex["text"][:10000]
            result["pages"].append({"site": "Wikipedia (English)", "title": ex["title"],
                                    "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(ex["title"].replace(" ", "_"))})
            log("Wikipedia '%s' %d자" % (ex["title"], len(ex["text"])))

    if not result["ko"] and not result["en"] and not namu:
        raise RuntimeError("자료를 찾지 못했습니다. 주제를 더 구체적으로 적거나 위키백과 주소를 넣어 주세요.")

    # 4) 이미지 검색어 후보
    q = [result["title"]]
    if en_title:
        q.append(en_title)
    q.append(kw)
    result["image_queries"] = [x for x in dict.fromkeys([s for s in q if s])]
    result["en_title"] = en_title or ""
    prog(100, "자료 수집 완료")
    return result


def facts_text(data, budget=22000):
    """Gemini 프롬프트에 넣을 자료 본문."""
    parts = []
    if data.get("namu"):
        parts.append("[나무위키] " + data["namu"]["title"])
    if data.get("ko"):
        parts.append("[위키백과 한국어 요약]\n" + data["ko"])
    if data.get("en"):
        parts.append("[Wikipedia English extract]\n" + data["en"])
    t = "\n\n".join(parts)
    return t[:budget]
