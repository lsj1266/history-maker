# -*- coding: utf-8 -*-
"""1단계 — 자료 수집: 나무위키 + 우리역사넷(국사편찬위원회) + 위키백과 한국어/영어.

v2.2.6 — 우리역사넷(contents.history.go.kr)을 함께 찾는다.
  검색 결과의 '사료로 본 한국사·신편 한국사·한국 문화사·한국사 연대기' 같은
  공공 사료 본문을 우선 가져와 팩트를 깊게 한다. 사이트가 막히거나 형식이 바뀌면
  조용히 건너뛰고 기존 위키백과·나무위키 흐름으로 이어 간다 (예외를 올리지 않는다).
"""
import gzip
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from html import unescape as _unescape
from html.parser import HTMLParser

from .util import BROWSER_UA, UA

TIMEOUT = 25

# 검색어에서 떼어 낼 조사·수식어 — 긴 AI 제목을 핵심어로 쪼갤 때 쓴다
_PARTICLES = ("으로부터", "에게서", "에서는", "에서도", "으로는", "이라는", "라는",
              "에게", "께서", "에서", "으로", "부터", "까지", "이나", "의", "과", "와",
              "은", "는", "이", "가", "을", "를", "에", "로", "도", "만", "께", "나")
STOPWORDS = {
    "숨겨진", "비극", "결단", "진실", "비밀", "이야기", "사건", "미스터리", "그날",
    "최후", "탄생", "전말", "배경", "충격", "모든", "것", "수수께끼", "진짜", "왜",
    "어떻게", "핏빛", "피비린내", "대반전", "반전", "의혹", "진상", "기록", "그리고",
    "하지만", "그러나", "운명", "선택", "마지막", "처음", "세계", "한국", "대한민국",
}

# v2.3.76 — 주제와 무관한 낱말(“평범한” 등)이 우리역사넷 검색·발췌 일치로 둔갑해
#   자동차 영상에 고조선·원광·이색 사료가 붙던 사고를 막는다(평범한·낮고·넓게 …).
GENERIC_TOPIC_TERMS = {
    "평범한", "보통", "보통의", "진짜", "정말", "과연", "어떤", "이런", "그런", "저런",
    "가장", "매우", "아주", "다시", "함께", "모든", "다른", "같은", "새로운", "오래된",
    "작은", "큰", "높은", "낮은", "낮고", "넓게", "넓은", "빠른", "느린", "많은", "적은",
    "쉬운", "어려운", "중요한", "특별한", "단순한", "흔한", "신기한", "우리", "사람",
    "사람들", "이유", "비밀", "방법", "원리", "구조", "문제", "해결", "세상", "한국",
    "대한", "요즘", "옛날", "매일", "항상", "절대", "만들까", "스포츠카처럼", "만들었을까",
}


def _strip_particle(w):
    """'이순신의' → '이순신', '결단과' → '결단' (2자 이상일 때만)."""
    w = str(w or "").strip()
    for p in _PARTICLES:
        if len(w) - len(p) >= 2 and w.endswith(p):
            return w[:-len(p)]
    return w


def split_keywords(text, limit=6):
    """긴 문장 → 검색용 핵심어 2~6개. 예: '통영 이순신의 핏빛 결단과 박경리 토지의 숨겨진 비극'
    → ['통영', '이순신', '박경리', '토지']"""
    t = str(text or "")
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]|[\"'“”‘’]", " ", t)
    out = []
    for raw in re.split(r"[^\w가-힣]+", t):
        w = _strip_particle(raw.strip())
        if len(w) < 2 or w.lower() in STOPWORDS or w in GENERIC_TOPIC_TERMS:
            continue
        if re.fullmatch(r"[\d.]+|[a-zA-Z]", w):
            continue
        if w not in out:
            out.append(w)
    # '10·26 사건'처럼 숫자·보통명사만 남는 제목도 검색어가 비지 않게 한다 (v2.2.5)
    return out[:limit] or ([t.strip()] if t.strip() else [])


def primary_subject(text):
    """주제 문자열에서 '주제어'만 — '인경궁 — 광해군이 세우고…' → '인경궁'.

    v2.3.20 — 성재님이 보낸 주제는 '주제 — 부제' 꼴이 많다(hm-01 인경궁).
    긴 문장을 그대로 검색하면 엉뚱한 사료가 걸려(2026-12-18 쌍성총관부 사고)
    대본 주제까지 바뀌었다. 검색·폴더 이름에는 대시(—, –, ―)와 ' - ' 앞의 주제어를 쓴다.
    """
    t = str(text or "").strip()
    if not t:
        return ""
    head = re.split(r"\s*(?:—|–|―)\s*|\s+-\s+", t, 1)[0].strip(" \t·:;,.\"'“”‘’")
    if len(head) >= 2:
        return head
    return t


def relevance_terms(text, limit=6):
    """검색 결과가 '이 주제와 관련 있는지' 가릴 말 — 주제어(부제 뺀 앞부분)에서 뽑는다."""
    head = primary_subject(text) or str(text or "")
    out = []
    for q in [head] + split_keywords(head, limit):
        q = str(q or "").strip()
        if len(q) >= 2 and q not in out:
            out.append(q)
    return out


def is_relevant_hit(item, terms):
    """검색 결과(제목·발췌)가 주제어 중 하나를 담고 있는가 (공백·‘궁’ 띄어쓰기 차이 무시).

    v2.3.76 — '평범한' 같은 수식어·일반 낱말은 발췌에 스쳐도 주제 일치로 치지 않는다.
    """
    blob = re.sub(r"\s+", "", str((item or {}).get("title") or "") + str((item or {}).get("snippet") or ""))
    for t in terms or []:
        tt = re.sub(r"\s+", "", str(t or ""))
        if not tt or tt in GENERIC_TOPIC_TERMS:
            continue
        if tt in blob:
            return True
    return False


def meaningful_query(text):
    """자료가 없어도 AI 지식으로 시도해 볼 만한 문자열인가 (명백한 기호·한 글자 제외)."""
    return bool(re.search(r"[가-힣]{2,}|[A-Za-z]{2,}", str(text or "")))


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


# ------------------------------------------------------------------ 우리역사넷 (국사편찬위원회)
HN_HOST = "https://contents.history.go.kr"
HN_SEARCH = HN_HOST + "/front/search/result.do?q="
HN_TIMEOUT = 20

# 검색 결과 구역 이름 → 우선순위 (사료·신편 한국사·문화사를 먼저)
HN_LABEL_SCORE = (("사료", 30), ("신편 한국사", 28), ("문화사", 26), ("연대기", 22),
                  ("주제로", 18), ("교과서", 12))
# 처음부터 쓸모없는 구역 (영상·이미지 목록)
HN_SKIP_LABELS = ("영상", "이미지", "오늘의 역사")
HN_DROP_LINES = ("사이트 소개", "이용안내", "로그인", "회원가입", "본문 바로가기", "이전", "다음",
                 "목록", "저작권", "개인정보처리방침", "데이터 개방", "오류신고", "글자크기",
                 "인쇄", "공유하기", "URL 복사", "북마크", "메뉴", "전체메뉴", "검색어 입력")


def _strip_tags(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", str(s or ""), flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = _unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _hn_score(label):
    for k, v in HN_LABEL_SCORE:
        if k in str(label or ""):
            return v
    return 5


def parse_historynet_search(page):
    """검색 결과 HTML → [{label, path, title, snippet, score}] (점수 높은 순, 경로 중복 제거).

    화면과 똑같이 <section class="searchWrap"> 구역마다 <dl><dt>제목</dt><dd>발췌</dd></dl>이다.
    """
    out = []
    for sec in re.split(r'<section class="searchWrap">', str(page or ""))[1:]:
        m = re.search(r'<div class="ptit2">\s*([^<]+?)\s*</div>', sec)
        label = re.sub(r"\(\s*\d+\s*건\s*\)", "", m.group(1)).strip() if m else ""
        for it in re.finditer(r'<a[^>]+href="(/id/[^"?]+)[^"]*"[^>]*>\s*<dl>\s*<dt>(.*?)</dt>'
                              r'\s*<dd>(.*?)</dd>', sec, re.S):
            title = _strip_tags(it.group(2))
            if not title:
                continue
            out.append({"label": label, "path": it.group(1), "title": title[:120],
                        "snippet": _strip_tags(it.group(3))[:280],
                        "score": _hn_score(label)})
    seen, res = set(), []
    for it in sorted(out, key=lambda x: -x["score"]):
        if it["path"] in seen:
            continue
        seen.add(it["path"])
        res.append(it)
    return res


class _HnBody(HTMLParser):
    """우리역사넷 본문 상자(article·cont_view·content) 안의 글만 모은다."""
    BLOCK = {"p", "div", "li", "br", "h1", "h2", "h3", "h4", "h5", "td", "th",
             "dd", "dt", "blockquote", "section", "article"}
    SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "button",
            "form", "select", "option"}
    VOID = {"br", "img", "input", "meta", "link", "hr", "area", "base", "col", "embed",
            "param", "source", "track", "wbr"}
    KEYS = ("article", "cont_view", "view_detail", "content")

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.skip = 0
        self.caps = []          # [[깊이, [글조각]], ...] 지금 열려 있는 상자
        self.done = []          # 닫혀서 완성된 상자들의 글조각

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if tag in self.BLOCK:
                for c in self.caps:
                    c[1].append("\n")
            return
        a = dict(attrs)
        cls = ((a.get("class") or "") + " " + (a.get("id") or "")).lower()
        self.stack.append(tag)
        if tag in self.SKIP:
            self.skip += 1
        if tag in ("div", "section", "article") and any(k in cls for k in self.KEYS):
            self.caps.append([len(self.stack), []])
        if tag in self.BLOCK:
            for c in self.caps:
                c[1].append("\n")

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag in self.BLOCK:
            for c in self.caps:
                c[1].append("\n")
        if not self.stack:
            return
        # 짝이 맞지 않는 종료 태그는 무시하고, 맞는 것만 하나 벗긴다
        if tag in self.stack:
            while self.stack:
                top = self.stack.pop()
                depth = len(self.stack) + 1
                for c in list(self.caps):
                    if c[0] > depth:            # 감싸던 상자가 먼저 닫혔다 — 버린다
                        self.caps.remove(c)
                    elif c[0] == depth:         # 자기 상자가 닫혔다 — 완성해 따로 모은다
                        self.done.append(c[1])
                        self.caps.remove(c)
                if top == tag:
                    break

    def handle_data(self, data):
        if self.skip or not self.caps:
            return
        t = str(data or "").strip()
        if t:
            for c in self.caps:
                c[1].append(t + " ")

    def text(self):
        cands = list(self.done) + [c[1] for c in self.caps]
        cands = [c for c in cands if c]
        if not cands:
            return ""
        best = max(cands, key=lambda c: sum(len(x) for x in c))
        s = "".join(best).replace("\u3000", " ")
        s = re.sub(r"[ \t]+", " ", s)
        s = re.sub(r"\n\s*\n+", "\n", s)
        return s.strip()


def historynet_body(page):
    """본문 HTML → 읽을 만한 글. 본문 상자가 없으면 빈 문자열."""
    p = _HnBody()
    try:
        p.feed(str(page or ""))
        p.close()
    except Exception:
        return ""
    return _hn_clean(p.text())


def _hn_clean(t):
    out = []
    for line in str(t or "").split("\n"):
        s = line.strip()
        if len(s) < 2:
            continue
        # '세조' 관련자료 같은 화면 툴팁 글자를 뗀다
        s = re.sub(r"'\s*[^']{1,24}\s*'\s*관?련?자료", "", s).strip()
        if len(s) < 2:
            continue
        if any(s.startswith(d) for d in HN_DROP_LINES):
            continue
        if re.fullmatch(r"[\[\]\d\s.,·:;()~\-]{1,20}", s):
            continue
        # 한문 원문만 있는 줄은 대본 자료로 쓸모가 없다 (한글 줄만 남긴다)
        if len(s) > 20 and not re.search(r"[가-힣]", s):
            continue
        out.append(s)
    return "\n".join(out)


def fetch_historynet(query, log=None, limit=3, budget=12000):
    """우리역사넷 검색 → 본문 수집. 실패하면 빈 목록(예외 없음).

    본문을 스크립트로 그리는 페이지는 검색 발췌(snippet)만 남긴다.
    v2.3.20 — 검색 결과에서 **주제어와 관련된 것만** 남긴다. 전에는 점수만 보고 위 3건을
      가져와, '인경궁' 검색에 '쌍성총관부의 설치와 수복'이 1순위로 들어와 주제를 덮었다.
      검색어도 부제를 뺀 주제어로 먼저 찾는다.
    """
    q = str(query or "").strip()
    if not q:
        return []
    terms = relevance_terms(q)
    head = primary_subject(q)
    tries = []
    for cand in (head, q):
        cand = str(cand or "").strip()
        if cand and cand not in tries:
            tries.append(cand)
    if head and len(tries) < 3:
        for k in [x for x in split_keywords(head, 2) if len(x) >= 2 and x not in tries][:1]:
            tries.append(k)
    items = []
    err = ""
    for qi in tries:
        try:
            page = _get(HN_SEARCH + urllib.parse.quote(qi), timeout=HN_TIMEOUT, browser=True)
        except Exception as ex:
            err = str(ex)[:60]
            continue
        got = [it for it in parse_historynet_search(page)
               if not any(s in it["label"] for s in HN_SKIP_LABELS)]
        got = [it for it in got if is_relevant_hit(it, terms)]
        if got:
            items = got
            break
    if not items:
        if log:
            if err and not tries:
                log("우리역사넷 검색 실패(%s) — 위키백과·나무위키로 계속합니다" % err)
            else:
                log("우리역사넷에서 '%s' 자료를 찾지 못했습니다" % q[:24])
        return []
    if log:
        labels = []
        for it in items:
            if it["label"] and it["label"] not in labels:
                labels.append(it["label"])
        log("우리역사넷 검색 %d건: %s" % (len(items), " · ".join(labels[:5])))
    docs = []
    for it in items:
        if len(docs) >= limit:
            break
        url = HN_HOST + it["path"]
        try:
            body = historynet_body(_get(url, timeout=HN_TIMEOUT, browser=True))
        except Exception:
            body = ""
        if len(body) < 250:
            # 본문을 스크립트로 그리는 페이지(사료·연대기 일부) — 검색 발췌만 쓴다
            body = it.get("snippet") or ""
        if len(body) < 80:
            continue
        if not any(d["url"] == url for d in docs):
            docs.append({"site": "우리역사넷(국사편찬위원회)", "title": it["title"], "url": url,
                         "label": it["label"], "text": body[:budget]})
    if docs and log:
        log("우리역사넷 본문 %d건 확보 (%s)"
            % (len(docs), ", ".join((d["label"] or "우리역사넷") for d in docs)))
    elif log:
        log("우리역사넷 자료는 찾았지만 본문을 읽지 못했습니다 — 다른 사료로 계속합니다")
    return docs


def split_input(text):
    """입력이 URL인지 키워드인지 판별."""
    t = (text or "").strip()
    m = re.match(r"https?://([^/]+)(/.*)?$", t)
    if not m:
        return {"kind": "keyword", "value": t}
    host, path = m.group(1).lower(), (m.group(2) or "")
    title = urllib.parse.unquote(path.split("#")[0])
    if "youtube.com" in host or "youtu.be" in host or "youtube-nocookie.com" in host:
        # v2.3.5 — 유튜브 역사 낭독 영상은 자막·목차를 스토리 자료로 쓴다 (engine/ytstory.py)
        from . import ytstory as _yt
        if _yt.video_id(t):
            return {"kind": "youtube", "value": t, "url": t, "videoId": _yt.video_id(t)}
    if "namu.wiki" in host:
        title = re.sub(r"^/w/", "", title).replace("_", " ")
        return {"kind": "namu", "value": title, "url": t}
    if "wikipedia.org" in host:
        lang = host.split(".")[0]
        title = re.sub(r"^/wiki/", "", title).replace("_", " ")
        return {"kind": "wiki", "value": title, "lang": lang, "url": t}
    return {"kind": "keyword", "value": t}


def _fallback_queries(kw, keywords=None, limit=6):
    """전체 문장 검색이 0건일 때 다시 시도할 핵심어 목록 (중복·전체 문장 제외)."""
    whole = re.sub(r"\s+", "", str(kw or ""))
    out = []
    for q in list(keywords or []) + split_keywords(kw):
        q = str(q or "").strip()
        if len(q) < 2 or q in out or re.sub(r"\s+", "", q) == whole:
            continue
        out.append(q)
    return out[:limit]


def _fallback_collect(kw, keywords, result, log, prog):
    """핵심어 1~2개씩으로 나누어 재검색하고 문서를 합친다."""
    queries = _fallback_queries(kw, keywords)
    if log:
        log("핵심어로 다시 찾습니다: " + ", ".join(queries[:6]))
    ko_parts, en_parts, pages = [], [], []
    en_title = ""
    used = []
    for i, q in enumerate(queries):
        prog(62 + min(30, i * 6), "핵심어 '%s'로 다시 찾는 중…" % q)
        try:
            namu = fetch_namu(q, None)
        except Exception:
            namu = None
        if namu:
            ko_parts.append("[나무위키 · %s]\n%s" % (q, namu["text"][:9000]))
            pages.append({"site": "나무위키", "title": namu["title"], "url": namu["url"]})
            used.append(q)
        try:
            ko_titles = wiki_search("ko", q, 3)
        except Exception:
            ko_titles = []
        for t in ko_titles[:2]:
            ex = wiki_extract("ko", t)
            if not ex or len(ex["text"]) < 120:
                continue
            ko_parts.append("[위키백과 · %s]\n%s" % (ex["title"], ex["text"][:9000]))
            pages.append({"site": "위키백과(한국어)", "title": ex["title"],
                          "url": "https://ko.wikipedia.org/wiki/"
                                 + urllib.parse.quote(ex["title"].replace(" ", "_"))})
            if not result.get("title") or result["title"] == kw:
                result["title"] = ex["title"]
            if not used or used[-1] != q:
                used.append(q)
            break
        if len(ko_parts) >= 2 and not en_parts:
            try:
                en_cands = wiki_search("en", q, 2)
            except Exception:
                en_cands = []
            if en_cands:
                ex = wiki_extract("en", en_cands[0])
                if ex and len(ex["text"]) > 120:
                    en_parts.append("[Wikipedia · %s]\n%s" % (ex["title"], ex["text"][:7000]))
                    en_title = ex["title"]
                    pages.append({"site": "Wikipedia (English)", "title": ex["title"],
                                  "url": "https://en.wikipedia.org/wiki/"
                                         + urllib.parse.quote(ex["title"].replace(" ", "_"))})
        if len(ko_parts) >= 3:
            break
    if ko_parts:
        result["ko"] = "\n\n".join(dict.fromkeys(ko_parts))[:14000]
        if log:
            log("핵심어 재검색으로 자료 %d건 확보" % len(ko_parts))
    if en_parts:
        result["en"] = "\n\n".join(dict.fromkeys(en_parts))[:10000]
        result["en_title"] = en_title
    result["pages"].extend(pages)
    if used:
        result["fallback_queries"] = used
    if (not result.get("title") or result["title"] == kw) and pages:
        result["title"] = pages[0].get("title") or kw


def knowledge_stub(text):
    """자료를 못 찾았을 때 — Gemini가 가진 역사 지식으로 1차 개요를 만들게 한다."""
    kw = str(text or "").strip()
    return {"input": kw, "keyword": kw, "pages": [], "namu": None, "ko": "", "en": "",
            "title": kw, "image_queries": [kw] + split_keywords(kw, 4),
            "en_title": "", "knowledge": True}


def is_article_url(text):
    """나무위키·위키백과·유튜브가 아닌 일반 기사·블로그 주소인가 (v2.3.0 · v2.3.5)."""
    t = str(text or "").strip()
    if not re.match(r"https?://", t):
        return False
    info = split_input(t)
    return info.get("kind") == "keyword"


def fetch_article(url, limit=12000):
    """기사·블로그 주소 → 제목·본문 텍스트. 실패하면 None(대본은 AI 지식으로 계속)."""
    u = str(url or "").strip()
    if not re.match(r"https?://", u):
        return None
    try:
        html = _get(u, browser=True)
    except Exception:
        return None
    title = ""
    m = re.search(r"<meta[^>]+property=[\"']og:title[\"'][^>]+content=[\"']([^\"']+)", html, re.I)
    if not m:
        m = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
    if m:
        title = _unescape(_strip_tags(m.group(1)))[:120]
    body = ""
    for tag in ("article", "main"):
        mm = re.search(r"<%s[^>]*>(.*?)</%s>" % (tag, tag), html, re.S | re.I)
        if mm and len(_strip_tags(mm.group(1))) > 400:
            body = _strip_tags(mm.group(1))
            break
    if not body:
        paras = re.findall(r"<p[^>]*>(.*?)</p>", html, re.S | re.I)
        body = " ".join(_strip_tags(p) for p in paras if len(_strip_tags(p)) > 40)
    body = re.sub(r"\s+", " ", body).strip()
    if len(body) < 120:
        return None
    site = urllib.parse.urlparse(u).netloc.replace("www.", "")
    return {"title": title or site, "url": u, "site": site, "text": body[:limit],
            "len": min(len(body), limit)}


def collect(user_input, log=print, progress=None, keywords=None, historynet=True):
    """자료 수집 결과 dict.

    긴 AI 제목을 통째로 검색해 0건이 나오면, 조사·수식어를 떼어 낸 핵심어로 다시 찾아
    문서를 합친다. 그래도 없으면 run_pipeline이 AI 지식 개요로 넘어간다.
    v2.3.76 — historynet=False 면 우리역사넷(국사편찬위원회) 수집을 건너뛴다
      (일상·도시 원리·건강·인포그래픽 등 역사 주제가 아닌 편에 옛 역사 사료가 섞이지 않게).
    """
    info = split_input(user_input)
    kw = info["value"]
    if info.get("kind") == "youtube":
        # v2.3.5 — 서버는 영상 제목·스토리 마디로 바꿔 넘긴다. 여기까지 왔으면 제목만 읽어
        # 그 이름으로 공공 사료(위키·나무위키·우리역사넷)를 찾는다.
        from . import ytstory as _yt
        try:
            kw = _yt.read_title(user_input) or ""
        except Exception:
            kw = ""
        if log:
            log("영상 제목으로 공공 사료를 찾습니다: " + (kw or "(제목을 읽지 못함)"))
        if not kw:
            raise RuntimeError("자료를 찾지 못했습니다. 유튜브 영상 정보를 읽지 못했습니다.")
        info = {"kind": "keyword", "value": kw, "url": info.get("url") or ""}
    if not kw:
        raise ValueError("주제나 위키 주소를 입력해 주세요.")

    def prog(p, msg=""):
        if progress:
            progress(p, msg)

    # v2.3.20 — '주제 — 부제' 꼴이면 검색·제목에는 부제를 뺀 주제어를 먼저 쓴다
    subject = primary_subject(kw) or kw
    search = subject if info["kind"] == "keyword" else kw
    if search != kw and log:
        log("주제어 '%s' 로 자료를 찾습니다 (뒤의 설명은 빼고)" % search)

    result = {"input": user_input, "keyword": kw, "pages": [], "namu": None,
              "ko": "", "en": "", "title": search, "image_queries": [],
              "historynet": [],
              "keywords": list(keywords or []) or split_keywords(kw)}

    # 1) 나무위키
    namu = None
    if info["kind"] in ("namu", "keyword"):
        prog(10, "나무위키 확인 중…")
        namu = fetch_namu(search, log)
        if namu:
            result["namu"] = {"title": namu["title"], "url": namu["url"], "len": len(namu["text"])}
            result["pages"].append({"site": "나무위키", "title": namu["title"], "url": namu["url"]})
    if info["kind"] == "namu" and not namu:
        log("나무위키가 막혀 있어 위키백과 자료로 대본을 만듭니다.")

    # 1-b) 우리역사넷(국사편찬위원회) — 사료·신편 한국사 본문을 함께 가져온다 (v2.2.6)
    #   v2.3.76 — 역사 주제(historynet=True)일 때만 — 비역사 주제에 딴 역사 사료가 붙지 않게
    if historynet and info["kind"] in ("namu", "wiki", "keyword"):
        prog(25, "우리역사넷(국사편찬위원회) 찾는 중…")
        try:
            hn = fetch_historynet(search, log)
        except Exception as ex:            # 사이트 구조·시간초과 — 조용히 건너뛴다
            hn = []
            if log:
                log("우리역사넷을 건너뜁니다 (%s)" % str(ex)[:60])
        if hn:
            result["historynet"] = hn
            for d in hn:
                result["pages"].append({"site": d["site"], "title": d["title"], "url": d["url"]})
            # v2.3.20 — 우리역사넷은 '자료'일 뿐이다. 검색 1순위 문서 제목으로 주제를 바꾸지 않는다
            #   (전에는 '인경궁' 검색 1순위 '쌍성총관부의 설치와 수복'이 제목을 덮었다)

    # 2) 위키백과 한국어
    prog(35, "위키백과 한국어 자료 찾는 중…")
    ko_titles = []
    if info["kind"] == "wiki" and info.get("lang") == "ko":
        ko_titles = [info["value"]]
    elif info["kind"] == "wiki" and info.get("lang") == "en":
        ko_titles = wiki_search("ko", info["value"], 3)
    else:
        ko_titles = wiki_search("ko", search, 4)
        if not ko_titles and search != kw:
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
        cands = wiki_search("en", search, 3)
        if not cands and search != kw:
            cands = wiki_search("en", kw, 3)
        en_title = cands[0] if cands else None
    if en_title:
        ex = wiki_extract("en", en_title)
        if ex and len(ex["text"]) > 120:
            result["en"] = ex["text"][:10000]
            result["pages"].append({"site": "Wikipedia (English)", "title": ex["title"],
                                    "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(ex["title"].replace(" ", "_"))})
            log("Wikipedia '%s' %d자" % (ex["title"], len(ex["text"])))

    if not result["ko"] and not result["en"] and not namu and not result.get("historynet"):
        prog(60, "전체 문장으로 찾지 못했습니다 — 핵심어로 다시 찾는 중…")
        _fallback_collect(search, keywords, result, log, prog)
    if not result["ko"] and not result["en"] and not namu and not result.get("historynet"):
        raise RuntimeError("자료를 찾지 못했습니다. 주제를 더 구체적으로 적거나 위키백과 주소를 넣어 주세요.")

    # 4) 이미지 검색어 후보
    q = [result["title"]]
    if en_title:
        q.append(en_title)
    q.append(kw)
    q.extend(result.get("keywords") or [])
    q.extend(split_keywords(kw, 4))
    result["image_queries"] = [x for x in dict.fromkeys([s for s in q if s])]
    result["en_title"] = en_title or ""
    prog(100, "자료 수집 완료")
    return result


def facts_text(data, budget=22000):
    """Gemini 프롬프트에 넣을 자료 본문."""
    data = data or {}
    if data.get("knowledge"):
        return ("[자료 없음] 온라인 사전·백과에서 자료를 찾지 못했다. "
                "아래 주제에 대해 확인된 역사적 사실만으로 개요를 구성하라. "
                "연도·인물·수치가 불확실하면 단정하지 말고 '~로 전해진다'로 쓴다. "
                "주제: " + str(data.get("title") or data.get("keyword") or ""))
    parts = []
    if data.get("historynet"):
        parts.append("[우리역사넷 · 국사편찬위원회 — 공공 사료]")
        hn_left = 14000                      # 우리역사넷 몫 (나무위키·백과도 들어가게)
        for d in data["historynet"]:
            if hn_left <= 400:
                break
            body = (d.get("text") or "")[:hn_left]
            hn_left -= len(body)
            parts.append("[%s] %s\n%s\n%s" % (d.get("label") or "우리역사넷", d.get("title") or "",
                                              d.get("url") or "", body))
    if data.get("namu"):
        parts.append("[나무위키] " + data["namu"]["title"])
    if data.get("ko"):
        parts.append("[위키백과 한국어 요약]\n" + data["ko"])
    if data.get("en"):
        parts.append("[Wikipedia English extract]\n" + data["en"])
    t = "\n\n".join(parts)
    return t[:budget]
