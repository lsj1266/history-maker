# -*- coding: utf-8 -*-
"""v2.3.5 — 유튜브 역사 낭독 영상을 '스토리 참고 자료'로 받아 새 다큐로 재창작.

성재님 지시
  "유튜브에 낭독되는 세계사 같은 거 기반으로 스토리를 만드는 건 어때? 자료로" · "나무위키보다 나을 듯"
  "낭독은 쭉 이어지지만 그걸 스토리별로 잘라와서 대사로 넣고 만들면 되잖아"

무엇을 하는가
  1) 주소만 보고 영상 번호를 뽑는다 (watch?v= · youtu.be/ · /shorts/ · /live/ · /embed/)
  2) 유료 API 키 없이 표준 라이브러리만으로 시청 페이지의 `ytInitialPlayerResponse`(제목·채널·설명·자막 목록)와
     `ytInitialData`(목차 `macroMarkersListRenderer`, 봇 확인으로 플레이어가 막혔을 때의 제목·설명)를 읽는다.
  3) 자막 트랙(`captionTracks`)을 한국어 수동(ko) → 한국어 자동(a.ko) → 영어 → 그 밖 순서로 timedtext
     (`fmt=json3` → XML → `srv1` → `vtt`)에서 내려받아 시간 정보가 붙은 문장 목록으로 만든다.
     timedtext가 막히면(요즘 유튜브가 자주 빈 응답을 준다) `youtubei/v1/get_transcript`를 한 번 더 시도한다.
  4) 30~90분짜리 긴 낭독을 **챕터(타임스탬프) 또는 자막 안의 사건·시대 전환 지점**에서
     '완결된 스토리 마디(에피소드)'로 자른다 (`segment_stories`).
  5) 1편이면 가장 핵심적인 마디 하나만, 여러 편이면 시간 순서대로 겹치지 않는 마디를 한 편씩 맡긴다
     (`plan_parts` — 1부·2부·3부 시리즈).
  6) 대본 프롬프트에는 `[참고 유튜브 스토리 자료 — 채널명 · 제목]`으로 넣고, 원문 문장 복제 금지 +
     사료·연도 고증(v2.3.4) 보강으로 **완전히 새로운 다큐 대본**을 쓰게 한다 (`facts_block` · `REWRITE`).
  7) 자막을 못 받아도 멈추지 않는다 — 제목·설명·목차만으로도 스토리 마디를 만들고 로그에 남긴다.

저작권 원칙 (engine/ebook.py 와 같다)
  참고 자료에서 가져오는 것은 사실과 사건의 흐름뿐이다. 문장·비유·문단 구성은 새로 만든다.
  출처는 설명란 '참고 자료'에 채널명·영상 제목·주소로 남긴다.

v2.3.8 — 🎙️ 잘듣세(`@잘듣세` · `UCgMppGtIOm5KrXqTHcWwjvA`, '잘듣세 - 잘 때 듣는 세계사') 연결
  성재님 2026-12-15 12:03 "이지선성우가읽어주는 거 기반으로 스토리를 가공해줬으면좋겠어" · "기능에 넣어".
  · 유료 API 없이 채널의 최신 영상 목록을 0원으로 읽는다(RSS → 채널 페이지 → 마지막 목록 캐시).
  · 이미 만든 영상은 `.yt_story/잘듣세_사용.json` 에 남겨 '만듦'으로 표시하고 자동 선정에서 뺀다.
  · 자막이 없어도 설명란 타임라인(목차)으로 마디를 만든다 — 잘듣세는 설명란에 15~20개 목차를 둔다.
"""
import gzip
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape as _unescape

from . import util

TIMEOUT = 25
CACHE_DIR = ".yt_story"          # util.BASE 아래 — 영상 1편당 1파일
CACHE_DAYS = 7

WATCH = "https://www.youtube.com/watch?v=%s&hl=ko&bpctr=9999999999&has_verified=1"
OEMBED = "https://www.youtube.com/oembed?format=json&url=%s"
TRANSCRIPT_API = "https://www.youtube.com/youtubei/v1/get_transcript?prettyPrint=false"
PLAYER_API = "https://www.youtube.com/youtubei/v1/player?prettyPrint=false"

# ---------------------------------------------------------------- 🎙️ 잘듣세 채널 (v2.3.8)
# 성재님이 보낸 주소는 `https://www.youtube.com/@jaldeutse` 였지만 실제 핸들은 한글 `@잘듣세` 다
# (@jaldeutse 는 404 — 2026-12-15 확인). 채널 이름으로 찾아 ID 를 확인했다.
JALDEUTSE_NAME = "잘듣세 - 잘 때 듣는 세계사"
JALDEUTSE_ID = "UCgMppGtIOm5KrXqTHcWwjvA"
JALDEUTSE_HANDLE = "@잘듣세"
JALDEUTSE_HANDLE_URL = "https://www.youtube.com/@" + urllib.parse.quote("잘듣세")
# 사람이 부르는 이름들 — 명령·입력칸에서 이 말이 보이면 채널 요청으로 본다
JALDEUTSE_ALIASES = ("잘듣세", "잘 듣세", "@잘듣세", "jaldeutse", "@jaldeutse", "jaldetse",
                     "잘때듣는세계사", "잘 때 듣는 세계사", "이지선")
RSS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=%s"
CHANNEL_VIDEOS_URL = "https://www.youtube.com/channel/%s/videos"
CHANNEL_SEARCH_URL = "https://www.youtube.com/results?search_query=%s&sp=EgIQAg%253D%253D"
LIST_CACHE = "잘듣세_목록.json"       # util.BASE/.yt_story 아래
USED_FILE = "잘듣세_사용.json"        # 이미 만든 영상 기록
LIST_CACHE_MIN = 30                   # 목록을 다시 읽는 간격(분)

# 스토리 마디 기본값 — 5분 다큐 한 편에 쓸 만한 원문 길이
TARGET_SEC = 300.0
MIN_SEC = 100.0
MIN_CHARS = 140
MAX_UNITS = 12
FACTS_BUDGET = 12000            # 대본 프롬프트에 넣는 낭독문 길이 (5분 대본 ≈1천자)

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
_HOST_RE = re.compile(r"(?:^|\.)(?:youtube\.com|youtube-nocookie\.com|youtu\.be)$", re.I)


# ------------------------------------------------------------------ 주소
def video_id(text):
    """주소에서 영상 번호(11자). 유튜브 주소가 아니면 빈 문자열."""
    t = str(text or "").strip()
    if not t:
        return ""
    if _ID_RE.match(t):
        return t
    u = t if re.match(r"https?://", t, re.I) else "https://" + t
    try:
        p = urllib.parse.urlparse(u)
    except Exception:
        return ""
    host = (p.hostname or "").lower()
    if not _HOST_RE.search(host):
        return ""
    if host.endswith("youtu.be"):
        cand = (p.path or "").strip("/").split("/")[0]
        return cand if _ID_RE.match(cand) else ""
    q = urllib.parse.parse_qs(p.query or "")
    for key in ("v", "video_id"):
        if q.get(key):
            cand = str(q[key][0])
            if _ID_RE.match(cand):
                return cand
    m = re.match(r"^/(?:shorts|live|embed|v|e)/([A-Za-z0-9_-]{11})", p.path or "")
    return m.group(1) if m else ""


def is_youtube_url(text):
    """`주제 한 줄 또는 기사·유튜브 URL` 칸에 유튜브 주소가 들어왔는가.

    영상 번호 11자만 적은 경우(내부 호출)와 헷갈리지 않게 주소 모양을 먼저 확인한다.
    """
    t = str(text or "").strip()
    if not re.match(r"^(?:https?://)?(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be|youtube-nocookie\.com)(?:/|$)",
                    t, re.I):
        return False
    return bool(video_id(t))


def canonical_url(text):
    vid = video_id(text)
    return ("https://www.youtube.com/watch?v=" + vid) if vid else str(text or "").strip()


# ------------------------------------------------------------------ HTTP
def _http(url, data=None, headers=None, timeout=TIMEOUT, opener=None):
    """표준 라이브러리 GET/POST. opener를 주면 그 함수로 대신 받는다(시험용 대역)."""
    h = {"User-Agent": util.BROWSER_UA,
         "Accept-Language": "ko-KR,ko;q=0.9,en;q=0.6",
         "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"}
    if headers:
        h.update(headers)
    if opener is not None:
        return opener(url, data, h)
    req = urllib.request.Request(url, data=data, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.decompress(raw)
    return raw


# ------------------------------------------------------------------ 페이지 읽기
def _json_after(html, marker):
    """`ytInitialPlayerResponse` / `ytInitialData` 뒤에 오는 JSON 객체를 통째로 읽는다."""
    i = str(html or "").find(marker)
    while i >= 0:
        j = html.find("{", i)
        if j < 0:
            return None
        try:
            return json.JSONDecoder().raw_decode(html[j:])[0]
        except ValueError:
            i = html.find(marker, i + 1)
    return None


def find_key(obj, key, limit=20):
    """JSON 트리 어디에 있든 key 를 찾아 (경로, 값) 목록으로."""
    out = []
    stack = [("", obj)]
    while stack and len(out) < limit:
        path, node = stack.pop()
        if isinstance(node, dict):
            for k, v in node.items():
                if k == key:
                    out.append((path + "/" + k, v))
                if isinstance(v, (dict, list)):
                    stack.append((path + "/" + k, v))
        elif isinstance(node, list):
            for n, v in enumerate(node):
                if isinstance(v, (dict, list)):
                    stack.append((path + "/%d" % n, v))
    return out


def _first_key(obj, key):
    got = find_key(obj, key, limit=1)
    return got[0][1] if got else None


def _runs_text(node):
    """{runs:[{text}]} · {simpleText} · {content} → 글자."""
    if node is None or isinstance(node, str):
        return node or ""
    if not isinstance(node, dict):
        return ""
    if isinstance(node.get("runs"), list):
        return "".join(str(r.get("text") or "") for r in node["runs"])
    for key in ("simpleText", "content", "text"):
        if isinstance(node.get(key), str):
            return node[key]
    return ""


def ts_seconds(text):
    """'1:04' · '01:04:05' → 초. 숫자가 아니면 -1."""
    parts = re.split(r"[:.]", str(text or "").strip())
    if not parts or any(not re.match(r"^\d{1,3}$", p) for p in parts):
        return -1
    sec = 0
    for p in parts:
        sec = sec * 60 + int(p)
    return sec


def ts_label(sec):
    sec = max(0, int(sec or 0))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%d:%02d" % (m, s))


def chapters_from_description(desc):
    """설명란의 타임스탬프 목차 → [{'t':초,'label':제목}] (시간 순, 2개 이상일 때만)."""
    out = []
    for raw in str(desc or "").splitlines():
        line = re.sub(r"^[\s•·▪◾]+", "", raw).strip()
        m = re.match(r"^[(]?(\d{1,3}:\d{1,2}(?::\d{1,2})?)[)]?\s*[-–—:|·]?\s*(.*)$", line)
        if not m:
            continue
        sec = ts_seconds(m.group(1))
        if sec < 0:
            continue
        label = re.sub(r"\s+", " ", m.group(2) or "").strip(" -–—:|·")
        out.append({"t": sec, "label": label[:60] or ts_label(sec)})
    clean, last = [], -1
    for c in out:
        if c["t"] <= last:               # 시간이 뒤로 가는 줄(다른 영상 링크 등)은 버린다
            continue
        clean.append(c)
        last = c["t"]
    return clean if len(clean) >= 2 else []


def chapters_from_markers(data):
    """페이지의 목차 막대(macroMarkersListRenderer) → [{'t','label'}]."""
    node = _first_key(data, "macroMarkersListRenderer")
    if not isinstance(node, dict):
        return []
    out = []
    for it in node.get("contents") or []:
        r = (it or {}).get("macroMarkersListItemRenderer") if isinstance(it, dict) else None
        if not isinstance(r, dict):
            continue
        title = _runs_text(r.get("title")) or _runs_text(r.get("headline"))
        sec = ts_seconds(_runs_text(r.get("timeDescription")))
        if sec < 0:
            continue
        out.append({"t": int(sec), "label": re.sub(r"\s+", " ", title).strip()[:60] or ts_label(sec)})
    out.sort(key=lambda c: c["t"])
    return out if len(out) >= 2 else []


def _norm_chapters(chapters, total=0):
    out, seen, last = [], set(), -1
    for c in sorted([c for c in (chapters or []) if isinstance(c, dict)],
                    key=lambda x: int(x.get("t") or 0)):
        try:
            t = int(c.get("t", -1))
        except Exception:
            continue
        if t < 0 or t in seen or (total and t >= total) or t < last:
            continue
        label = re.sub(r"\s+", " ", str(c.get("label") or "")).strip()[:60] or ts_label(t)
        out.append({"t": t, "label": label})
        seen.add(t)
        last = t
    return out


def info_from_html(html, vid=""):
    """시청 페이지 HTML → 제목·채널·설명·길이·목차·자막 트랙."""
    out = {"videoId": vid, "title": "", "channel": "", "channelId": "", "description": "",
           "lengthSec": 0, "chapters": [], "tracks": [], "playable": False}
    html = str(html or "")
    pr = _json_after(html, "ytInitialPlayerResponse") or {}
    data = _json_after(html, "ytInitialData") or {}

    vd = pr.get("videoDetails") or {}
    if vd.get("title"):
        out["title"] = _unescape(str(vd.get("title"))).strip()
        out["channel"] = _unescape(str(vd.get("author") or "")).strip()
        out["channelId"] = str(vd.get("channelId") or "").strip()
        out["description"] = _unescape(str(vd.get("shortDescription") or ""))
        try:
            out["lengthSec"] = int(vd.get("lengthSeconds") or 0)
        except Exception:
            out["lengthSec"] = 0
    track_list = (((pr.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {})
                  .get("captionTracks") or [])
    for t in track_list:
        url = str((t or {}).get("baseUrl") or "")
        if not url:
            continue
        out["tracks"].append({"lang": str(t.get("languageCode") or ""),
                              "kind": str(t.get("kind") or ""),
                              "name": _runs_text(t.get("name")),
                              "url": _unescape(url)})
    status = str((pr.get("playabilityStatus") or {}).get("status") or "")
    out["playable"] = (status == "OK") or bool(out["tracks"])

    # 플레이어가 봇 확인(LOGIN_REQUIRED)에 막혀도 페이지 데이터에는 제목·설명·목차가 있다
    if data:
        if not out["title"]:
            out["title"] = _runs_text((_first_key(data, "videoPrimaryInfoRenderer") or {}).get("title")).strip()
        if not out["channel"]:
            out["channel"] = _runs_text((_first_key(data, "videoOwnerRenderer") or {}).get("title")).strip()
        if not out["description"]:
            out["description"] = str((_first_key(data, "attributedDescription") or {}).get("content") or "")
        ch = chapters_from_markers(data) or chapters_from_description(out["description"])
    else:
        ch = chapters_from_description(out["description"])
    out["chapters"] = ch
    return out


# ------------------------------------------------------------------ 🎙️ 잘듣세 (v2.3.8)
def _alias_norm(text):
    """이름 비교용 — 공백·@·-·_ 를 지우고 소문자로."""
    return (str(text or "").strip().lower().replace("@", "").replace(" ", "")
            .replace("-", "").replace("_", ""))


JALDEUTSE_ALIAS_NORM = tuple(a for a in (_alias_norm(x) for x in JALDEUTSE_ALIASES) if a)


def channel_request(text, source=""):
    """이 입력·명령이 '잘듣세 채널' 요청인가 → {'channel': bool, 'keyword': str}.

    "잘듣세" · "@잘듣세" · "jaldeutse" · "이지선" 처럼 채널을 부르는 말이면 채널 요청이고,
    뒤에 붙은 말("잘듣세 로마")은 그 영상을 고르는 검색어(keyword)로 쓴다.
    유튜브 영상 주소가 들어오면 채널 요청이 아니다(그 영상을 그대로 쓴다).
    """
    out = {"channel": False, "keyword": ""}
    t = str(text or "").strip()
    if t and video_id(t):        # 영상 주소면 채널 요청이 아니다
        return out
    src = _alias_norm(source)
    if src and any(src == a or src.startswith(a) for a in JALDEUTSE_ALIAS_NORM):
        out["channel"] = True
    if not t:
        return out
    low = t.lower()
    for raw in JALDEUTSE_ALIASES:
        if low.startswith(raw.lower()):
            out["channel"] = True
            rest = re.sub(r"^[\s\-·:：,]+|\s+$", "", t[len(raw):])
            out["keyword"] = rest[:40]
            break
    if not out["channel"] and _alias_norm(t) in JALDEUTSE_ALIAS_NORM:
        out["channel"] = True
    if out["keyword"] in ("최신", "새", "새로", "아무거나", "아무", "랜덤", "추천"):
        out["keyword"] = ""
    return out


def resolve_channel_id(handle="", opener=None):
    """핸들·이름 → 채널 ID. 잘듣세면 바로 알려진 ID, 다른 이름이면 페이지·검색에서 찾는다."""
    h = str(handle or "").strip().lstrip("@")
    if not h or _alias_norm(h) in JALDEUTSE_ALIAS_NORM:
        return JALDEUTSE_ID
    for url in ("https://www.youtube.com/@" + urllib.parse.quote(h),
                CHANNEL_SEARCH_URL % urllib.parse.quote(h)):
        try:
            raw = _http(url, opener=opener)
            html = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        except Exception:
            continue
        m = (re.search(r'"channelId":"(UC[\w-]{22})"', html)
             or re.search(r'"externalId":"(UC[\w-]{22})"', html)
             or re.search(r'"browseId":"(UC[\w-]{22})"', html))
        if m:
            return m.group(1)
    return ""


def _rss_ns():
    return {"a": "http://www.w3.org/2005/Atom",
            "yt": "http://www.youtube.com/xml/schemas/2015",
            "media": "http://search.yahoo.com/mrss/"}


def parse_feed(text, limit=15):
    """채널 RSS → {'name','channelId','videos':[{'videoId','url','title','published','summary','views'}]}.

    RSS 는 채널의 최근 15편을 내려 준다(키·로그인·크레딧 없음). 설명(media:description)에
    잘듣세의 '🎬 타임라인' 목차가 들어 있어 자막 없이도 스토리 마디를 만들 수 있다.
    """
    out = {"name": "", "channelId": "", "videos": []}
    s = str(text or "").strip()
    if not s.startswith("<"):
        return out
    try:
        root = ET.fromstring(s)
    except Exception:
        return out
    ns = _rss_ns()
    out["name"] = re.sub(r"\s+", " ", root.findtext("a:title", default="", namespaces=ns) or "").strip()
    cid = root.findtext("yt:channelId", default="", namespaces=ns) or ""
    if cid and not cid.startswith("UC"):
        cid = "UC" + cid            # RSS 는 앞의 'UC' 를 떼고 준다
    out["channelId"] = cid
    for e in root.findall("a:entry", ns):
        vid = (e.findtext("yt:videoId", default="", namespaces=ns) or "").strip()
        if not vid:
            continue
        title = (e.findtext("media:title", default="", namespaces=ns)
                 or e.findtext("a:title", default="", namespaces=ns) or "").strip()
        summary = (e.findtext("media:group/media:description", default="", namespaces=ns) or "").strip()
        published = (e.findtext("a:published", default="", namespaces=ns) or "")[:10]
        views = 0
        grp = e.find("media:group", ns)
        if grp is not None:
            st = grp.find("media:community/media:statistics", ns)
            if st is not None:
                try:
                    views = int(st.get("views") or 0)
                except Exception:
                    views = 0
        out["videos"].append({"videoId": vid, "url": canonical_url(vid),
                              "title": _unescape(title), "published": published,
                              "summary": summary[:1200], "views": views,
                              "lengthText": "", "lengthSec": 0})
        if len(out["videos"]) >= max(1, int(limit or 15)):
            break
    return out


def parse_channel_page(text, limit=15):
    """채널 /videos 페이지 → 목록(차선책). RSS 가 막혔을 때만 쓴다.

    요즘 채널 페이지는 `lockupViewModel` 로 그린다 — 영상 번호·제목·길이(배지)·게시글이
    한 덩어리씩 들어 있어, 덩어리 단위로 잘라 읽는다.
    """
    html = str(text or "")
    out = []
    if '"lockupViewModel"' not in html:
        return out
    chunks = html.split('"lockupViewModel":{"contentImage"')[1:]
    seen = set()
    for ch in chunks:
        meta = ch[:16000]
        m = re.search(r'"contentId":"([\w-]{11})"', meta)
        if not m:
            continue
        vid = m.group(1)
        if vid in seen:
            continue
        title = ""
        mt = re.search(r'"lockupMetadataViewModel".*?"title":\{"content":"((?:[^"\\]|\\.)*)"',
                       meta, re.S)
        if mt:
            try:
                title = json.loads('"%s"' % mt.group(1))
            except Exception:
                title = mt.group(1)
        length = ""
        mb = re.search(r'"thumbnailBadgeViewModel":\{"text":"([\d:]{3,8})"', meta)
        if mb:
            length = mb.group(1)
        pub = ""
        mp = re.search(r'"accessibilityLabel":"((?:\d+|\d+\s*\w+)\s*(?:초|분|시간|일|주|개월|년)\s*전)"', meta)
        if mp:
            pub = mp.group(1)
        seen.add(vid)
        out.append({"videoId": vid, "url": canonical_url(vid),
                    "title": _unescape(title).strip(), "published": pub, "publishedText": pub,
                    "summary": "", "views": 0, "lengthText": length,
                    "lengthSec": ts_seconds(length) if length else 0})
        if len(out) >= max(1, int(limit or 15)):
            break
    return out


def list_cache_path():
    return os.path.join(util.BASE, CACHE_DIR, LIST_CACHE)


def load_list_cache(max_minutes=0):
    """마지막으로 읽어 둔 채널 목록 — max_minutes=0 이면 나이를 따지지 않는다."""
    p = list_cache_path()
    d = util.read_json(p, None)
    if not isinstance(d, dict) or not isinstance(d.get("videos"), list):
        return None
    try:
        age = (time.time() - float(d.get("at") or 0)) / 60.0
    except Exception:
        age = 1e9
    if max_minutes and age > max_minutes:
        return None
    return d


def save_list_cache(data):
    try:
        util.write_json(list_cache_path(), data)
    except Exception:
        pass


def channel_videos(handle="", limit=15, opener=None, want_duration=True,
                   use_cache=True, cache_minutes=LIST_CACHE_MIN, log=None):
    """잘듣세(또는 지정 핸들) 최신 영상 목록 — 0원.

    순서: ① 최근에 읽어 둔 목록(30분) ② 채널 RSS ③ 채널 /videos 페이지 ④ 오래된 목록.
    실패해도 예외를 올리지 않고 '왜 안 되는지'를 error 에 담아 돌려준다.
    """
    limit = max(1, int(limit or 15))
    if use_cache:
        cached = load_list_cache(cache_minutes)
        if cached and len(cached.get("videos") or []) >= limit:
            out = dict(cached)
            out.update({"ok": True, "source": "cache", "error": ""})
            out["videos"] = out["videos"][:limit]
            return out
    cid = resolve_channel_id(handle, opener=opener) or JALDEUTSE_ID
    errors = []
    feed = {}
    try:
        raw = _http(RSS_URL % cid, opener=opener)
        text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        feed = parse_feed(text, limit=limit)
    except Exception as ex:
        errors.append("RSS %s" % str(ex)[:60])
    videos = list(feed.get("videos") or [])
    source = "rss" if videos else ""
    if not videos:
        try:
            raw = _http(CHANNEL_VIDEOS_URL % cid, opener=opener)
            text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            videos = parse_channel_page(text, limit=limit)
            source = "page" if videos else ""
        except Exception as ex:
            errors.append("채널 페이지 %s" % str(ex)[:60])
    if videos and want_duration and any(not v.get("lengthSec") for v in videos):
        # RSS 에는 길이가 없다 — 채널 페이지에서 같은 영상 번호의 길이만 받아 붙인다(실패해도 그만)
        try:
            raw = _http(CHANNEL_VIDEOS_URL % cid, opener=opener)
            text = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            have = {v["videoId"]: v for v in videos}
            for p in parse_channel_page(text, limit=max(limit, 30) * 2):
                v = have.get(p.get("videoId"))
                if v and p.get("lengthText") and not v.get("lengthSec"):
                    v["lengthText"] = p["lengthText"]
                    v["lengthSec"] = p.get("lengthSec") or 0
        except Exception:
            pass
    name = feed.get("name") or JALDEUTSE_NAME
    if not videos:
        cached = load_list_cache(0)
        if cached:
            out = dict(cached)
            out.update({"ok": True, "source": "cache", "error": "; ".join(errors)[:200],
                        "stale": True})
            out["videos"] = (out.get("videos") or [])[:limit]
            return out
        return {"ok": False, "name": name, "channelId": cid, "videos": [],
                "source": "none", "error": "; ".join(errors)[:200] or "영상 목록을 읽지 못했습니다"}
    data = {"at": time.time(), "name": name, "channelId": cid, "videos": videos}
    save_list_cache(data)
    if log:
        log("잘듣세 최신 영상 %d편을 읽었습니다 (%s)" % (len(videos), source))
    return {"ok": True, "name": name, "channelId": cid, "handle": JALDEUTSE_HANDLE,
            "videos": videos, "source": source, "error": "; ".join(errors)[:200]}


# ---- 이미 만든 영상 기록 -------------------------------------------------
def used_path(path=None):
    return path or os.path.join(util.BASE, CACHE_DIR, USED_FILE)


def load_used(path=None):
    d = util.read_json(used_path(path), {})
    used = d.get("used") if isinstance(d, dict) else None
    return used if isinstance(used, dict) else {}


def mark_used(video_id_, title="", part="", path=None):
    """이미 만든 영상으로 기록한다 — 목록에서 '만듦'으로 보이고 자동 선정에서 빠진다."""
    vid = str(video_id_ or "").strip()
    if not _ID_RE.match(vid):
        return load_used(path)
    used = load_used(path)
    used[vid] = {"at": time.strftime("%Y-%m-%d %H:%M:%S"),
                 "title": str(title or "")[:120], "part": str(part or "")[:80]}
    try:
        util.write_json(used_path(path), {"used": used,
                                         "updated": time.strftime("%Y-%m-%d %H:%M:%S")})
    except Exception:
        pass
    return used


def is_used(video_id_, path=None):
    return str(video_id_ or "") in load_used(path)


def videos_with_state(limit=15, opener=None, use_cache=True, refresh=False, path=None):
    """목록 + '만듦' 표시 → 화면·자동 선정이 함께 쓴다."""
    res = channel_videos(limit=limit, opener=opener,
                         use_cache=(not refresh), cache_minutes=(0 if refresh else LIST_CACHE_MIN))
    used = load_used(path)
    out = dict(res)
    out["videos"] = [dict(v, made=(v["videoId"] in used),
                          madeAt=(used.get(v["videoId"]) or {}).get("at", ""),
                          madePart=(used.get(v["videoId"]) or {}).get("part", ""))
                     for v in (res.get("videos") or [])]
    out["usedCount"] = len(used)
    return out


# ---------------------------------------------------------------- 역사 필터 (v2.3.20)
# 성재님 2026-12-18 — 잘듣세(source=jaldeutse)를 category="세계사" 로 돌렸는데
#   《엉화 듄: 파트 1》 같은 영화·SF 세계관 얘기가 골라졌다. 잘듣세 채널에는
#   역사 외에 영화·소설·SF·철학·우주 얘기도 섞여 있다 → 역사 다큐에 맞는 것만 고른다.
KOREA_HISTORY_WORDS = (
    "고구려", "백제", "신라", "가야", "발해", "고려", "조선", "조선왕조실록", "한국사",
    "삼국", "한성", "한양", "경성", "독립운동", "개항", "왕조실록", "임진왜란", "병자호란",
    "영조", "정조", "세종", "태조", "태종", "광해군", "선조", "중종", "숙종", "경종",
    "을지문덕", "광개토", "주몽", "연개소문", "왕건", "공민왕", "원효", "의상",
    "세종대왕", "이순신", "정약용", "김정호", "동학", "갑오", "3·1운동", "훈민정음",
    "신라 ", "고구려 ", "조선 ", "한국 고대", "한국 근대", "한국 전갱",
)
WORLD_HISTORY_WORDS = (
    "세계사", "로마", "그리스", "아테네", "스파르타", "이집트", "파라오", "메소포타미아",
    "페르시아", "오스만", "비잔틴", "중세", "유럽", "프랑스", "영국", "독일", "미국",
    "러시아", "중국", "일본", "몽골", "이슬람", "십자군", "르네상스", "산업혁명",
    "프랑스혁명", "미국독립", "냉전", "세계대전", "백년전쟁", "십년전쟁", "장미전쟁",
    "트로이", "오디세이", "알렉산더", "나폴레옹", "카이사르", "콜로세움", "히틀러",
    "스탈린", "처칠", "링컨", "워싱턴", "실크로드", "비단길", "대항해", "신대륙",
    "아즈텍", "마야", "잉카", "바이킹", "노르만", "무굴", "인도", "베트남", "동남아",
    "투탕카멘", "클레오파트라", "독일", "이탈리아", "스페인", "포르투갈", "네덜란드",
)
NON_HISTORY_WORDS = (
    "듄", "세계관", "메시아", "해리포터", "반지의 제왕", "스타워즈", "마블", "아바타",
    "sf", "판타지", "웹툰", "애니", "만화", "게임", "소설", "영화 《", "영화 <",
    "영화 원작", "드라마 원작", "필수 시청", "보기 전",
    "니체", "칸트", "헤겔", "플라톤", "소크라테스", "동양 철학", "서양 철학", "철학자",
    "양자역학", "블랙홀", "우주", "천문", "은하", "상대성이론", "뇌과학",
)


def _category_key(category):
    """분야 표기 — 키(world·korea_history)와 한글 이름(세계사·한국사) 둘 다 받는다."""
    c = str(category or "").strip().lower()
    if c in ("world", "세계사", "세계", "world_history"):
        return "world"
    if c in ("korea_history", "한국사", "국내사"):
        return "korea_history"
    return c


def classify_title(title, summary=""):
    """제목 → {korea, world, non_history} 신호.

    제목을 먼저 본다. 잘듣세 설명란에는 한국사·우주·듄 영상에도 `#세계사` 해시태그가
    늘 붙어 있어(#역사다큐·#잘듣세까지) 설명으로 분야를 가리면 오판한다.
    제목에 신호가 하나도 없을 때만 설명을 보조로 본다.
    """
    def sig(text):
        low = str(text or "").lower()
        return {
            "korea": any(w.lower() in low for w in KOREA_HISTORY_WORDS),
            "world": any(w.lower() in low for w in WORLD_HISTORY_WORDS),
            "non_history": any(w.lower() in low for w in NON_HISTORY_WORDS),
        }
    c = sig(title)
    if not (c["korea"] or c["world"] or c["non_history"]):
        s = sig(summary)
        # 설명의 '#세계사' 해시태그는 늘 붙이므로 설명에서는 '비역사' 신호만 보조로 인정한다
        c["non_history"] = s["non_history"]
    return c


def is_history_title(title, summary="", category=""):
    """역사 다큐로 쓸 수 있는 잘듣세 영상인가 — 분야(세계사·한국사)까지 본다.

    · 영화·소설·SF·철학·우주 같은 비역사 주제는 언제나 뺀다.
    · category 가 '세계사'(world) 면 세계사 신호가 있고 한국사가 아닌 것만.
    · category 가 '한국사'(korea_history) 면 한국사 신호가 있는 것만.
    """
    c = classify_title(title, summary)
    if c["non_history"]:
        return False
    cat = _category_key(category)
    if cat == "world":
        return bool(c["world"]) and not c["korea"]
    if cat == "korea_history":
        return bool(c["korea"]) and not c["world"]
    return True


def _pick_keyword_match(videos, keyword):
    kws = [k for k in re.split(r"[\s,·/]+", str(keyword or "")) if len(k) >= 2]
    if not kws:
        return list(videos)
    hit = []
    for v in videos:
        blob = (str(v.get("title") or "") + " " + str(v.get("summary") or "")).lower()
        if any(k.lower() in blob for k in kws):
            hit.append(v)
    return hit


def pick_unused(keyword="", limit=1, handle="", opener=None, path=None, videos=None,
                log=None, category=""):
    """아직 안 만든 잘듣세 영상 고르기 — 최신 것부터. 없으면 빈 목록.

    v2.3.20 — category(세계사·한국사)에 맞는 역사 영상만 고른다(비역사·영화·SF 제외).
    """
    if videos is None:
        videos = channel_videos(limit=25, handle=handle, opener=opener, log=log).get("videos") or []
    used = load_used(path)
    pool = [v for v in videos if v.get("videoId") and v["videoId"] not in used]
    pool = [v for v in pool
            if is_history_title(v.get("title"), v.get("summary"), category)]
    pool = _pick_keyword_match(pool, keyword)
    if not pool:
        return []
    return pool[:max(1, int(limit or 1))]


def request_url(text="", source="", opener=None, path=None, log=None, videos=None,
                category=""):
    """채널 요청("잘듣세" · source=jaldeutse) → 그 영상 주소. 채널 요청이 아니면 url 없음.

    v2.3.20 — category(세계사·한국사)를 받아 그 분야의 역사 영상만 고른다.
    """
    req = channel_request(text, source)
    if not req.get("channel"):
        return {"ok": False, "channel": False, "url": "", "error": ""}
    picked = pick_unused(req.get("keyword") or "", limit=1, opener=opener, path=path,
                         log=log, videos=videos, category=category)
    if not picked:
        cat = _category_key(category)
        cat_label = {"world": "세계사", "korea_history": "한국사"}.get(cat, "")
        if not (req.get("keyword")):
            err = ("%s 잘듣세 영상을 모두 만들어 두었거나 남아 있지 않습니다 — 새 영상이 올라오면 다시 시도해 주세요."
                   % (cat_label + " " if cat_label else ""))
        else:
            err = "'%s' 가 들어간 %s잘듣세 영상이 남아 있지 않습니다." % (
                req.get("keyword"), (cat_label + " ") if cat_label else "")
        return {"ok": False, "channel": True, "url": "", "error": err}
    v = picked[0]
    if log:
        log("잘듣세에서 아직 안 만든 영상을 골랐습니다: %s" % str(v.get("title") or "")[:70])
    return {"ok": True, "channel": True, "url": v.get("url") or canonical_url(v["videoId"]),
            "videoId": v["videoId"], "title": v.get("title") or "",
            "keyword": req.get("keyword") or "", "category": _category_key(category),
            "error": ""}


def mark_if_channel(prep, part=None, path=None, log=None):
    """이번 제작이 잘듣세 영상을 썼으면 '만듦'으로 남긴다(설명란 출처와 별개)."""
    prep = prep or {}
    vid = str(prep.get("videoId") or "")
    if not vid or not _ID_RE.match(vid):
        return None
    ch = str(prep.get("channel") or "")
    if JALDEUTSE_ID not in str(prep.get("channelId") or "") and "잘듣세" not in ch and "잘 때 듣는" not in ch:
        return None
    used = mark_used(vid, prep.get("title") or "", (part or {}).get("title") or "", path=path)
    if log:
        log("잘듣세 영상 %s 을(를) '만든 영상'으로 기록했습니다 — 다음 자동 선정에서는 빠집니다" % vid)
    return used


def read_title(text, opener=None):
    """영상 제목만 빠르게(oEmbed) — 자료 수집 단계에서 주소만 남았을 때 쓴다."""
    vid = video_id(text)
    if not vid:
        return ""
    try:
        raw = _http(OEMBED % urllib.parse.quote(canonical_url(vid), safe=""), opener=opener)
        txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        return str(json.loads(txt).get("title") or "").strip()
    except Exception:
        return ""


# ------------------------------------------------------------------ 자막 파싱
def parse_json3(text):
    """timedtext `fmt=json3` → [{'start','dur','text'}]."""
    try:
        d = json.loads(str(text or ""))
    except Exception:
        return []
    out = []
    for ev in (d.get("events") or []) if isinstance(d, dict) else []:
        if not isinstance(ev, dict):
            continue
        body = "".join(str((s or {}).get("utf8") or "") for s in (ev.get("segs") or []))
        body = re.sub(r"\s+", " ", body.replace("\n", " ")).strip()
        if not body:
            continue
        out.append({"start": float(ev.get("tStartMs") or 0) / 1000.0,
                    "dur": float(ev.get("dDurationMs") or 0) / 1000.0, "text": body})
    return out


def parse_timedtext_xml(text):
    """timedtext XML(`srv1`/기본) · `srv3`(<p t= d=>) → [{'start','dur','text'}]."""
    s = str(text or "").strip()
    if not s.startswith("<"):
        return []
    try:
        root = ET.fromstring(s)
    except Exception:
        return []
    out = []
    for el in root.iter():
        tag = str(el.tag or "").split("}")[-1].lower()
        if tag not in ("text", "p"):
            continue
        body = re.sub(r"\s+", " ", "".join(el.itertext()).replace("\n", " ")).strip()
        if not body:
            continue
        if tag == "p":                      # srv3 — t·d 는 밀리초
            start = float(el.get("t") or 0) / 1000.0
            dur = float(el.get("d") or 0) / 1000.0
        else:
            start = float(el.get("start") or 0)
            dur = float(el.get("dur") or 0)
        out.append({"start": start, "dur": dur, "text": _unescape(body)})
    return out


def parse_vtt(text):
    """WebVTT → [{'start','dur','text'}] (마지막 수단)."""
    s = str(text or "")
    if "-->" not in s:
        return []
    out, cur = [], None

    def stamp(v):
        m = re.match(r"(\d{1,3}):(\d{2}):(\d{2})[.,](\d{1,3})", v.strip())
        if not m:
            return -1.0
        return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000.0

    for raw in s.splitlines():
        line = raw.strip("\ufeff").strip()
        if "-->" in line:
            if cur and cur["text"]:
                out.append(cur)
            a, b = [x.strip() for x in line.split("-->")[:2]]
            cur = {"start": stamp(a), "dur": max(0.0, stamp(b) - stamp(a)), "text": ""}
        elif line and cur is not None:
            if line.isdigit() and not cur["text"]:
                continue
            cur["text"] = (cur["text"] + " " + line).strip()
    if cur and cur["text"]:
        out.append(cur)
    seen, res = set(), []
    for c in out:
        key = (round(c["start"], 1), c["text"])
        if key in seen or c["start"] < 0:
            continue
        seen.add(key)
        res.append(c)
    return res


def segments_from_transcript_json(d):
    """`youtubei/v1/get_transcript` 응답 → [{'start','dur','text'}]."""
    out = []
    for _path, node in find_key(d if isinstance(d, dict) else {}, "transcriptSegmentRenderer", limit=4000):
        if not isinstance(node, dict):
            continue
        text = _runs_text(node.get("snippet")).strip()
        if not text:
            continue
        try:
            a = float(node.get("startMs") or 0) / 1000.0
            b = float(node.get("endMs") or 0) / 1000.0
        except Exception:
            a, b = 0.0, 0.0
        out.append({"start": a, "dur": max(0.0, b - a), "text": re.sub(r"\s+", " ", text)})
    out.sort(key=lambda s: s["start"])
    return out


def _clean_segments(segments):
    """빈 줄·겹쳐 나오는 자동 자막 중복을 걷어낸다."""
    out = []
    for s in segments or []:
        t = re.sub(r"\s+", " ", str((s or {}).get("text") or "")).strip()
        if not t:
            continue
        if out and (t == out[-1]["text"] or t.startswith(out[-1]["text"])):
            out[-1]["text"] = t
            out[-1]["dur"] = max(out[-1]["dur"], float(s.get("dur") or 0))
            continue
        out.append({"start": max(0.0, float(s.get("start") or 0)),
                    "dur": max(0.0, float(s.get("dur") or 0)), "text": t})
    return out


def join_segments(segments):
    return re.sub(r"\s+", " ", " ".join(str(s.get("text") or "") for s in (segments or []))).strip()


def _track_rank(track):
    lang = str((track or {}).get("lang") or "").lower()
    kind = str((track or {}).get("kind") or "").lower()
    if lang.startswith("ko"):
        return 0 if kind != "asr" else 1          # 한국어 수동 → 한국어 자동(a.ko)
    if lang.startswith("en"):
        return 2
    return 3


def order_tracks(tracks):
    return sorted([t for t in (tracks or []) if t.get("url")],
                  key=lambda t: (_track_rank(t), str(t.get("lang") or "")))


def fetch_track(track, log=print, opener=None):
    """자막 트랙 하나 → 문장 목록. json3 → XML → srv1 → vtt 차례로 시도."""
    base = str((track or {}).get("url") or "")
    if not base:
        return []
    for suffix in ("&fmt=json3", "", "&fmt=srv1", "&fmt=vtt"):
        try:
            raw = _http(base + suffix, opener=opener)
        except Exception as ex:
            if log:
                log("자막 내려받기 실패(%s) — 다음 형식으로 넘어갑니다" % str(ex)[:60])
            continue
        if not raw:
            continue
        txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        segs = _clean_segments(parse_json3(txt) or parse_timedtext_xml(txt) or parse_vtt(txt))
        if segs:
            if log:
                log("자막 %s %d문장 확보 (%s)" % (track.get("lang") or "?", len(segs),
                                                 "자동 생성" if track.get("kind") == "asr" else "직접 입력"))
            return segs
    return []


def fetch_via_innertube(vid, log=print, opener=None):
    """v2.3.8 — 앱(ANDROID/iOS) 접속으로 자막을 받아 온다.

    웹 시청 페이지는 데이터센터 IP를 봇으로 보고 플레이어를 막을 때가 있는데,
    앱 클라이언트는 그 관문을 덜 탄다(집 PC의 국내 회선에서는 웹 경로도 대개 통한다).
    어느 쪽도 안 되면 빈 목록 — 실패해도 예외를 올리지 않는다.
    """
    vid = str(vid or "").strip()
    if not _ID_RE.match(vid):
        return []
    clients = (("ANDROID", "19.09.37", {"androidSdkVersion": 30}),
               ("IOS", "19.09.3", {"deviceModel": "iPhone14,3"}))
    for name, ver, extra in clients:
        ctx = {"clientName": name, "clientVersion": ver, "hl": "ko", "gl": "KR"}
        ctx.update(extra)
        body = json.dumps({"context": {"client": ctx}, "videoId": vid,
                           "contentCheckOk": True, "racyCheckOk": True}).encode("utf-8")
        try:
            raw = _http(PLAYER_API, data=body,
                        headers={"Content-Type": "application/json",
                                 "User-Agent": "com.google.android.youtube/19.09.37 (Linux; U; Android 11) gzip"},
                        opener=opener)
            txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
            d = json.loads(txt)
        except Exception as ex:
            if log:
                log("앱 접속 자막 호출 실패(%s): %s" % (name, str(ex)[:50]))
            continue
        tracks = (((d.get("captions") or {}).get("playerCaptionsTracklistRenderer") or {})
                  .get("captionTracks") or [])
        for t in order_tracks([{"lang": str((x or {}).get("languageCode") or ""),
                                "kind": str((x or {}).get("kind") or ""),
                                "name": _runs_text((x or {}).get("name")),
                                "url": _unescape(str((x or {}).get("baseUrl") or ""))}
                               for x in tracks]):
            segs = fetch_track(t, log=None, opener=opener)
            if segs:
                if log:
                    log("앱(%s) 접속으로 자막 %d문장 확보" % (name, len(segs)))
                return segs
    return []


def fetch_via_transcript_api(html, log=print, opener=None):
    """timedtext가 비어 있을 때 `youtubei/v1/get_transcript` 한 번 더 시도."""
    html = str(html or "")
    key = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
    ver = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
    vis = re.search(r'"VISITOR_DATA":"([^"]+)"', html)
    par = re.search(r'"getTranscriptEndpoint":\{"params":"([^"]+)"', html)
    if not (key and par):
        return []
    cver = ver.group(1) if ver else "2.20240101.00.00"
    ctx = {"client": {"hl": "ko", "gl": "KR", "clientName": "WEB", "clientVersion": cver,
                      "platform": "DESKTOP",
                      "visitorData": (vis.group(1) if vis else "")}}
    body = json.dumps({"context": ctx, "params": par.group(1)}).encode("utf-8")
    try:
        raw = _http(TRANSCRIPT_API, data=body,
                    headers={"Content-Type": "application/json",
                             "Origin": "https://www.youtube.com",
                             "X-Youtube-Client-Name": "1",
                             "X-Youtube-Client-Version": cver},
                    opener=opener)
        txt = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
        segs = _clean_segments(segments_from_transcript_json(json.loads(txt)))
    except Exception as ex:
        if log:
            log("자막 대체 경로도 실패했습니다(%s)" % str(ex)[:70])
        return []
    if segs and log:
        log("자막 대체 경로(get_transcript)로 %d문장 확보" % len(segs))
    return segs


# ------------------------------------------------------------------ 스토리 마디
def _unit_title(text, fallback=""):
    """마디 제목 — 첫 문장(또는 첫 절) 26자."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    for raw in re.split(r"(?<=[.!?。])\s+", t):
        s = raw.strip(" \"'“”‘’·-—")
        if len(s) < 6:
            continue
        if s.startswith(("안녕하세요", "여러분", "오늘은", "그럼", "자,", "네,")):
            continue
        s = re.split(r"[.?!。]", s)[0].strip()
        return (s[:26] + "…") if len(s) > 26 else (s or fallback)
    head = re.split(r"[.?!。]", t)[0].strip()
    return (head[:26] + "…") if len(head) > 26 else (head or fallback)


def story_score(text, sec=0):
    """'핵심 마디' 점수 — 연도·사건어·분량이 많을수록 높다."""
    t = str(text or "")
    years = len(re.findall(r"(?<!\d)(1[0-9]{3}|20[0-9]{2})(?!\d)", t))
    numbers = min(200, len(re.findall(r"\d", t)))
    events = sum(t.count(w) for w in ("전쟁", "사건", "반란", "혁명", "조약", "침공", "전투",
                                      "제국", "왕조", "죽", "처형", "즉위", "건국", "멸망",
                                      "배신", "재난", "학살", "독립", "개혁"))
    return len(t) * 0.01 + years * 6.0 + numbers * 0.15 + events * 2.0 + min(int(sec or 0), 600) * 0.02


TRANSITIONS = ("그런데", "한편", "이제", "다음", "그로부터", "여기서", "그날", "그러나",
               "자,", "그때", "그 순간", "시간은", "세월이", "두 번째", "세 번째", "첫 번째",
               "이야기는", "문제는", "그 후", "그 뒤")


def _is_transition(text):
    t = str(text or "").strip()
    return any(t.startswith(w) for w in TRANSITIONS)


def _cuts_from_transcript(segments, total):
    """자막 안의 자연스러운 경계 후보 — 긴 쉼(2초 이상) 또는 이야기 전환 문장."""
    cands = []
    for i in range(1, len(segments)):
        prev, cur = segments[i - 1], segments[i]
        t = float(cur.get("start") or 0)
        if not (20 < t < total - 20):
            continue
        gap = t - (float(prev.get("start") or 0) + float(prev.get("dur") or 0))
        if gap >= 2.0 or _is_transition(cur.get("text")):
            cands.append(t)
    return sorted(set(cands))


def _nearest(cands, target, lo, hi):
    best = None
    for c in cands:
        if lo < c < hi and (best is None or abs(c - target) < abs(best - target)):
            best = c
    return best


def _span_pieces(a, b, cands, max_len, depth=0):
    """한 구간이 목표 길이보다 길면 자막 경계(없으면 시간 중간)에서 계속 나눈다."""
    if b - a <= max_len or depth >= 4:
        return [(a, b)]
    mid = _nearest(cands, (a + b) / 2.0, a + MIN_SEC * 0.6, b - MIN_SEC * 0.6)
    if mid is None:
        mid = (a + b) / 2.0
    if not (a + 1 < mid < b - 1):
        return [(a, b)]
    return (_span_pieces(a, mid, cands, max_len, depth + 1) +
            _span_pieces(mid, b, cands, max_len, depth + 1))


def _fill_long_gaps(cuts, cands, total, max_len):
    """챕터 사이가 너무 길면 자막 경계를 넣어 5분 안팎으로 다시 나눈다."""
    spans = []
    pts = [0.0] + sorted(float(c) for c in cuts) + [float(total)]
    for a, b in zip(pts, pts[1:]):
        spans.extend(_span_pieces(a, b, cands, max_len))
    return spans


def _spread_cuts(cands, total, target, min_sec=MIN_SEC):
    """챕터가 없을 때 — 목표 길이마다 가장 가까운 경계 후보를 고른다."""
    if total <= target * 1.3:
        return []
    cuts, k = [], 1
    while k * target < total - min_sec / 2.0:
        want = k * target
        chosen = _nearest(cands, want, want - target * 0.45, want + target * 0.45)
        if chosen is None:
            chosen = want
        if all(abs(chosen - c) >= min_sec for c in cuts) and 0 < chosen < total - 10:
            cuts.append(chosen)
        k += 1
    return sorted(cuts)


def _merge2(u1, u2):
    main = u1 if u1.get("chars", 0) >= u2.get("chars", 0) else u2
    merged = {"no": 0, "start": min(u1["start"], u2["start"]), "end": max(u1["end"], u2["end"]),
              "sec": max(u1["end"], u2["end"]) - min(u1["start"], u2["start"]),
              "title": main["title"], "chaptered": bool(u1.get("chaptered") or u2.get("chaptered")),
              "text": (u1["text"] + " " + u2["text"]).strip()}
    merged["chars"] = len(merged["text"])
    merged["score"] = story_score(merged["text"], merged["sec"])
    return merged


def _slice_units(segments, spans, chapters):
    out = []
    for a, b in spans:
        body = [s for s in segments if a - 0.01 <= float(s.get("start") or 0) < b - 0.01]
        if not body:
            body = [s for s in segments if b - 0.01 <= float(s.get("start") or 0) < b + 2]
        text = join_segments(body)
        if not text:
            continue
        label = ""
        for c in chapters:
            if a - 15 <= c["t"] <= a + 15:
                label = c["label"]
                break
        out.append({"no": len(out) + 1, "start": int(round(a)), "end": int(round(b)),
                    "sec": max(0, int(round(b - a))), "title": label or _unit_title(text),
                    "chaptered": bool(label), "text": text, "chars": len(text),
                    "score": story_score(text, b - a)})
    return out


def _merge_small(units, min_sec=MIN_SEC, min_chars=MIN_CHARS):
    """너무 짧은 마디(프롤로그·에필로그 조각)는 옆 마디에 붙인다."""
    units = list(units or [])
    for _ in range(40):
        if len(units) <= 1:
            break
        bad = [i for i, u in enumerate(units)
               if u.get("sec", 0) < min_sec or u.get("chars", 0) < min_chars]
        if not bad:
            break
        i = min(bad, key=lambda k: units[k].get("chars", 0))
        j = i + 1 if i + 1 < len(units) else i - 1
        a, b = sorted((i, j))
        units[a:b + 1] = [_merge2(units[a], units[b])]
        for n, u in enumerate(units, 1):
            u["no"] = n
    return units


def _limit_count(units, max_units=MAX_UNITS):
    """마디가 너무 많으면 가장 짧은 것부터 옆과 합친다."""
    units = list(units or [])
    while len(units) > max(1, int(max_units)) and len(units) > 1:
        i = min(range(len(units)), key=lambda k: units[k].get("chars", 0))
        j = i + 1 if i + 1 < len(units) else i - 1
        a, b = sorted((i, j))
        units[a:b + 1] = [_merge2(units[a], units[b])]
    for n, u in enumerate(units, 1):
        u["no"] = n
    return units


def segment_stories(segments, chapters=None, target_sec=TARGET_SEC, min_sec=MIN_SEC,
                    max_units=MAX_UNITS):
    """긴 낭독 → 완결된 스토리 마디 목록.

    경계는 ① 설명란·목차 막대의 타임스탬프 ② 자막의 긴 쉼·이야기 전환 문장 순으로 잡는다.
    챕터 사이가 목표(5분)보다 훨씬 길면 자막 경계로 다시 나누고,
    너무 짧은 마디(프롤로그 조각)는 옆 마디에 붙인다.
    반환: [{'no','start','end','sec','title','text','chars','score'}]
    """
    segs = _clean_segments(segments)
    if not segs:
        return []
    total = max(float(s["start"]) + float(s["dur"] or 0) for s in segs) or 1.0
    chs = _norm_chapters(chapters, total)
    cands = _cuts_from_transcript(segs, total)
    chapter_cuts = [c["t"] for c in chs if 20 < c["t"] < total - 20]
    if chapter_cuts:
        spans = _fill_long_gaps(chapter_cuts, cands, total, target_sec * 1.8)
    else:
        pts = [0.0] + _spread_cuts(cands, total, target_sec) + [total]
        spans = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    units = _slice_units(segs, spans, chs)
    units = _merge_small(units, min_sec=min_sec)
    return _limit_count(units, max_units)


def _split_text_by_count(text, count):
    """글을 문장 경계에서 count 덩어리로 나눈다(마디 수가 편수보다 적을 때)."""
    t = str(text or "").strip()
    if not t:
        return []
    count = max(1, int(count or 1))
    if count == 1:
        return [t]
    sents = [s for s in re.split(r"(?<=[.!?。])\s+", t) if s.strip()]
    if len(sents) < count:
        # 문장 경계가 모자라면(자동 자막은 마침표가 드물다) 글자 수로 나눈다
        step = max(1, len(t) // count)
        out, pos = [], 0
        while len(out) < count - 1 and pos < len(t):
            end = min(len(t), pos + step)
            cut = t.rfind(" ", pos + step // 2, min(len(t), end + 40))
            cut = cut if cut > pos else end
            out.append(t[pos:cut].strip())
            pos = cut
        out.append(t[pos:].strip())
        return [x for x in out if x]
    total = sum(len(s) for s in sents)
    want = total / float(count)
    out, cur, acc = [], [], 0
    for s in sents:
        cur.append(s)
        acc += len(s) + 1
        if acc >= want * (len(out) + 1) and len(out) < count - 1:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def _pack(group):
    text = " ".join(u["text"] for u in group).strip()
    main = max(group, key=lambda u: u.get("chars", 0))
    return {"title": main["title"], "chaptered": bool(main.get("chaptered")),
            "start": group[0]["start"], "end": group[-1]["end"],
            "sec": max(0, group[-1]["end"] - group[0]["start"]), "text": text,
            "chars": len(text), "units": [u["no"] for u in group]}


def _group_units(units, n):
    """연속한 마디를 편수만큼 덩어리로 — 글자 수를 고르게, 시간 순서 그대로.

    누적 글자 수가 k/n 지점과 가장 가까운 마디 경계에서 나눈다.
    마디가 편수보다 많으면 정확히 n덩어리, 적으면 있는 만큼.
    """
    units = list(units or [])
    if not units:
        return []
    n = max(1, min(int(n or 1), len(units)))
    if n == 1:
        return [_pack(units)]
    cum = [0]
    for u in units:
        cum.append(cum[-1] + u.get("chars", 0))
    total = cum[-1] or 1
    splits = []
    for k in range(1, n):
        target = total * k / float(n)
        lo = (splits[-1] + 1) if splits else 1
        hi = len(units) - (n - k)
        if hi < lo:
            break
        splits.append(min(range(lo, hi + 1), key=lambda i: abs(cum[i] - target)))
    groups, start = [], 0
    for s in splits + [len(units)]:
        if s > start:
            groups.append(units[start:s])
            start = s
    return [_pack(g) for g in groups]


def _split_units(units, n):
    """마디 수가 편수보다 적다 — 가장 긴 마디부터 문장 경계에서 나눈다."""
    work = [dict(u) for u in units]
    guard = 0
    while len(work) < n and guard < 40:
        guard += 1
        i = max(range(len(work)), key=lambda k: work[k].get("chars", 0))
        halves = _split_text_by_count(work[i]["text"], 2)
        if len(halves) < 2 or not halves[1].strip():
            break
        a, b = halves
        sec = int(work[i].get("sec", 0) or 0)
        mid = int(work[i]["start"]) + max(1, sec // 2)
        left = {"no": 0, "start": work[i]["start"], "end": mid, "sec": mid - work[i]["start"],
                "title": work[i]["title"], "text": a, "chars": len(a)}
        right = {"no": 0, "start": mid, "end": work[i]["end"], "sec": max(0, work[i]["end"] - mid),
                 "title": _unit_title(b, work[i]["title"]), "text": b, "chars": len(b)}
        for u in (left, right):
            u["score"] = story_score(u["text"], u["sec"])
        work[i:i + 1] = [left, right]
    for k, u in enumerate(work, 1):
        u["no"] = k
        u.setdefault("score", story_score(u.get("text", ""), u.get("sec", 0)))
    return _group_units(work, n)


def plan_parts(units, count=1):
    """편수에 맞춰 스토리 마디를 배분한다.

    count == 1 : 가장 핵심적인 마디(연도·사건어·분량 점수 1위) 하나만.
    count > 1  : 시간 순서대로 겹치지 않게 count 덩어리로 나눠 1부·2부·3부 시리즈로.
                 마디 수가 편수보다 적으면 마디를 문장 경계에서 더 나눈다.
    반환: [{'index','no','count','title','partTitle','start','end','sec','text','chars','units'}]
    """
    all_units = list(units or [])
    units = [u for u in all_units if u.get("chars", 0) >= 40] or all_units
    if not units:
        return []
    n = max(1, int(count or 1))
    if n == 1:
        best = max(units, key=lambda u: u.get("score", 0.0))
        return [{"index": 0, "no": 1, "count": 1, "title": best["title"],
                 "partTitle": best["title"], "chaptered": bool(best.get("chaptered")),
                 "start": best["start"], "end": best["end"], "sec": best["sec"],
                 "text": best["text"], "chars": best["chars"], "units": [best["no"]]}]
    groups = _group_units(units, n) if len(units) >= n else _split_units(units, n)
    out = []
    for i, g in enumerate(groups):
        out.append({"index": i, "no": i + 1, "count": len(groups),
                    "title": ("%d부 · %s" % (i + 1, g["title"]))[:60], "partTitle": g["title"],
                    "chaptered": bool(g.get("chaptered")),
                    "start": g["start"], "end": g["end"], "sec": g["sec"],
                    "text": g["text"], "chars": g["chars"], "units": g["units"]})
    return out


# ------------------------------------------------------------------ 주제 이름
GENERIC_LABELS = ("프롤로그", "에필로그", "오프닝", "인트로", "도입", "서론", "결론",
                  "마무리", "오늘의 이야기", "목차")
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


def clean_label(text):
    """'1장 늑대의 젖' → '늑대의 젖' (장·부·회·EP 번호를 뗀다)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    t2 = re.sub(r"^(?:제\s*)?\d{1,3}\s*(?:장|부|편|화|회|막|절|챕터)\s*[.:)\-–—]?\s*", "", t)
    t2 = re.sub(r"^(?:EP|Part|Chapter)\.?\s*\d{1,3}\s*[.:)\-–—]?\s*", "", t2, flags=re.I)
    return (t2 or t).strip(" -–—.:·,")


def video_topic(title):
    """영상 제목 → 검색에 쓰는 주제 이름 (이모지·해시태그·길이표시·부제 껍데기를 뗀다)."""
    t = _EMOJI.sub(" ", str(title or ""))
    t = re.sub(r"#[^\s]+", " ", t)
    t = re.sub(r"\(\s*\d{1,3}\s*분\s*\)|\d{1,3}\s*분", " ", t)
    t = re.sub(r"\[[^\]]*\]", " ", t)
    pieces = [p.strip(" -–—·,./") for p in re.split(r"[|ㅣ｜]", t)]
    pieces = [p for p in pieces if len(re.findall(r"[가-힣]", p)) >= 4]
    best = max(pieces, key=lambda p: len(re.findall(r"[가-힣]", p))) if pieces else ""
    best = best or t
    best = re.sub(r"\s+", " ", best).strip(" -–—·,./")
    return best[:48]


def _weak_label(label):
    """마디 제목으로 쓰기 어려운 조각인가 — 잘린 문장('…')·문장 껍데기('~습니다')·너무 짧은 말."""
    t = str(label or "").strip()
    if len(t) < 5 or t.endswith("…"):
        return True
    if t.startswith(("그런데", "그러나", "그때", "한편", "이제", "그 순간", "자,")):
        return True
    return bool(re.search(r"(니다|였다|했다|이었다|였습니다|하습니다|됩니다|습니다)[.!?。]?$", t))


def part_topic(prep, part=None):
    """그 편의 주제 이름 — 챕터 이름을 우선, 모자라면 영상 주제로."""
    prep = prep or {}
    part = part or {}
    label = clean_label(part.get("partTitle") or part.get("title") or "")
    vid = video_topic(prep.get("title") or "")
    usable = (label and len(label) >= 3 and not _weak_label(label)
              and not any(g in label for g in GENERIC_LABELS))
    if usable and part.get("chaptered", True):
        return label[:60]
    if vid and usable:
        return ("%s — %s" % (vid, label))[:60]
    return (vid or (label if not _weak_label(label) else "") or str(prep.get("title") or "")[:60]).strip()


# ------------------------------------------------------------------ 프롬프트
REWRITE = """
[유튜브 스토리 자료 재창작 규칙 — 저작권 안전, 반드시 지킨다]
- 이 대본은 유튜브 역사 낭독 영상의 낭독문(자막)을 '참고 자료'로만 쓴 창작 대본이다. 원문을 각색한 2차 저작물이 아니다.
- 자막의 문장·표현·비유·수사·문단 구성·전개 순서를 절대 따라 쓰지 않는다. 한 문장도 옮겨 적지 않는다.
- 자막은 자동 인식이라 고유명사·연도·지명에 오류가 섞여 있다. 자막의 숫자를 그대로 믿지 말고 [공공 사료]와 연도 고증 규칙으로 확인된 사실만 쓴다.
- 영상의 여러 스토리 마디 중 이번 편이 맡은 마디 하나만 다룬다. 다른 마디의 사건을 섞거나 시간 순서를 뒤섞지 않는다.
- 같은 사건이라도 도입 장면·비유·인물의 시점·장면 순서는 이번 대본에서 처음부터 새로 설계한다.
- 낭독자의 말버릇·상투적 도입·감정적 평가는 따라하지 않는다. 사건과 기록으로만 끌고 간다.
- 확인되지 않은 이야기는 '~라는 이야기가 전합니다'로 구분하고 단정하지 않는다.
- 채널명·영상 제목은 필요하면 '~라는 영상이 다룬 사건'처럼 사실 확인 차원에서만 언급하고, 낭독문을 인용하지 않는다.
""".strip()


def _length_text(sec):
    sec = int(sec or 0)
    if sec <= 0:
        return ""
    return "%d분 %02d초" % (sec // 60, sec % 60)


def condense(text, budget=FACTS_BUDGET):
    """긴 글을 앞 40% · 중간 30% · 끝 30%로 균형 있게 잘라 낸다(사건의 기승전결 보존)."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    budget = max(400, int(budget or FACTS_BUDGET))
    if len(t) <= budget:
        return t
    sents = [s for s in re.split(r"(?<=[.!?。])\s+", t) if s.strip()]
    if len(sents) < 4:
        return t[:int(budget * 0.55)] + " … " + t[-int(budget * 0.30):]

    def take(seq, want):
        out, acc = [], 0
        for s in seq:
            if acc + len(s) > want and out:
                break
            out.append(s)
            acc += len(s) + 1
        return out

    head = take(sents, budget * 0.40)
    mid_at = max(0, len(sents) // 2 - max(1, len(sents) // 10))
    mid = take(sents[mid_at:], budget * 0.30)
    tail = take(list(reversed(sents)), budget * 0.30)
    tail.reverse()
    chunks = [("", head), (" … ", mid), (" … ", tail)]
    return "".join(mark + " ".join(block) for mark, block in chunks if block).strip()


def _part_name(part):
    """프롬프트에 쓸 마디 이름 — 잘린 문장 조각이면 비운다."""
    label = str((part or {}).get("partTitle") or (part or {}).get("title") or "").strip()
    return "" if _weak_label(label) else label


def facts_block(info, part=None, budget=FACTS_BUDGET):
    """대본 프롬프트에 넣을 `[참고 유튜브 스토리 자료 — 채널명 · 제목]` 블록."""
    info = info or {}
    ch = str(info.get("channel") or "").strip() or "유튜브"
    title = str(info.get("title") or "").strip() or "제목 없음"
    lines = ["[참고 유튜브 스토리 자료 — %s · %s]" % (ch, title)]
    url = str(info.get("url") or "").strip()
    if url:
        lines.append("- 영상: %s%s" % (url, (" (%s)" % _length_text(info.get("lengthSec") or 0))
                                       if info.get("lengthSec") else ""))
    part = part or {}
    if part:
        name = _part_name(part)
        lines.append("- 이번 편이 다룰 스토리 마디: %d/%d%s (%s~%s)"
                     % (part.get("no", 1), part.get("count") or 1,
                        (" — '%s'" % name) if name else "",
                        ts_label(part.get("start", 0)), ts_label(part.get("end", 0))))
        if info.get("lengthSec"):
            lines.append("- 원문 낭독은 %s짜리 한 편이다. 이번 편은 그중 이 마디만 5분 다큐로 다시 쓴다."
                         % _length_text(info.get("lengthSec")))
    lines.append("- 아래 낭독문은 참고용이다. 문장을 그대로 쓰지 말고 사건·인물·원인과 결과만 가져간다.")
    body = str(part.get("text") or "")
    if not body:
        body = join_segments(info.get("segments") or [])
    if body:
        lines += ["", "[이번 마디 낭독문 — 자동 자막]", condense(body, budget)]
    desc = str(info.get("description") or "").strip()
    if desc:
        lines += ["", "[영상 설명·목차]", condense(desc, 1200)]
    chs = info.get("chapters") or []
    if chs:
        lines += ["", "[영상 전체 목차]"]
        lines += ["%s %s" % (ts_label(c["t"]), c["label"]) for c in chs[:40]]
    if info.get("source") not in ("transcript", "none"):
        lines += ["", "[알림] 이 영상은 자막을 받지 못해 제목·설명·목차만 참고했다. "
                      "낭독문이 없으므로 공공 사료와 배경지식으로 사건을 복원하라."]
    return "\n".join(lines).strip()


def rewrite_rules(info=None, part=None):
    """재창작 규칙 + 이번 편 전용 한 줄."""
    info = info or {}
    part = part or {}
    head = "[유튜브 스토리 자료 재창작 — %s · %s]" % (
        str(info.get("channel") or "유튜브"), str(info.get("title") or "")[:60])
    tail = ""
    if part:
        name = _part_name(part)
        tail = ("\n- 이번 편은 위 영상의 스토리 마디 %d/%d%s(%s~%s) 하나만 다룬다."
                % (part.get("no", 1), part.get("count") or 1,
                   (" '%s'" % name) if name else " ",
                   ts_label(part.get("start", 0)), ts_label(part.get("end", 0))))
    return head + REWRITE + tail


def description_only_units(info, max_units=MAX_UNITS):
    """자막이 없을 때 — 설명·목차만으로 스토리 마디를 만든다."""
    info = info or {}
    desc = str(info.get("description") or "")
    chapters = _norm_chapters(info.get("chapters") or [])
    if not chapters:
        # 설명란 타임라인만 있는 정보(캐시·외부 호출)도 목차로 살린다 (v2.3.8)
        chapters = _norm_chapters(chapters_from_description(desc))
    body = " ".join(l.strip() for l in desc.splitlines()
                    if l.strip() and not re.match(r"^\d{1,3}:\d{1,2}", l.strip())
                    and not l.strip().startswith(("http", "#", "☑", "👇", "🚀", "🙇")))
    units = []
    if chapters:
        n_ch = max(1, len(chapters))
        # v2.3.8 — 잘듣세처럼 설명란이 '요약 몇 줄 + 목차 20개'인 영상: 목차마다 글을 나누면
        #   마디마다 20~40자밖에 안 남아 AI가 무슨 사건인지 몰랐다. 이때는 그 마디 이름과
        #   앞뒤 마디, 영상 요약을 함께 넣어 마디의 맥락을 보존한다(자막 없이도 스토리가 서게).
        thin = len(body) < max(400, n_ch * 120)
        share = max(160, len(body) // n_ch) if body else 0
        for i, c in enumerate(chapters):
            nxt = chapters[i + 1]["t"] if i + 1 < len(chapters) else None
            piece = body[i * share:(i + 1) * share] if share else ""
            if thin:
                brief = [c["label"]]
                topic = video_topic(info.get("title") or "")
                if topic and topic not in c["label"]:
                    brief.append(topic)
                if body:
                    brief.append("요약: " + re.sub(r"\s+", " ", body)[:300])
                if i + 1 < len(chapters):
                    brief.append("다음 마디: " + chapters[i + 1]["label"])
                text = " · ".join(x for x in brief if x)
            else:
                text = piece or c["label"]
            units.append({"no": i + 1, "start": int(c["t"]),
                          "end": int(nxt if nxt is not None else c["t"] + 300),
                          "sec": int((nxt if nxt is not None else c["t"] + 300) - c["t"]),
                          "title": c["label"], "chaptered": True, "text": text,
                          "chars": len(text), "score": story_score(text, 300)})
        return _limit_count(units, max_units)
    if body:
        return [{"no": 1, "start": 0, "end": int(info.get("lengthSec") or 0),
                 "sec": int(info.get("lengthSec") or 0),
                 "title": _unit_title(body, info.get("title") or "영상"),
                 "text": body, "chars": len(body), "score": story_score(body, 300)}]
    return []


def build_units(info, target_sec=TARGET_SEC, max_units=MAX_UNITS):
    """fetch 결과 → 스토리 마디 목록 (자막이 없으면 목차 기준으로)."""
    info = info or {}
    segs = info.get("segments") or []
    chapters = info.get("chapters") or []
    if segs:
        units = segment_stories(segs, chapters, target_sec=target_sec, max_units=max_units)
        if units:
            return units
    return description_only_units(info, max_units=max_units)


# ------------------------------------------------------------------ 캐시
def cache_path(vid):
    return os.path.join(util.BASE, CACHE_DIR, "%s.json" % str(vid or "none"))


def load_cache(vid, max_days=CACHE_DAYS):
    p = cache_path(vid)
    try:
        if time.time() - os.path.getmtime(p) > max_days * 86400:
            return None
    except Exception:
        return None
    d = util.read_json(p, None)
    return d if isinstance(d, dict) and d.get("videoId") else None


def save_cache(data):
    vid = str((data or {}).get("videoId") or "")
    if not vid:
        return None
    try:
        util.write_json(cache_path(vid), data)
        return cache_path(vid)
    except Exception:
        return None


# ------------------------------------------------------------------ 한 영상 준비
def fetch(text, log=print, opener=None, want_transcript=True):
    """주소 → {'videoId','url','title','channel','description','lengthSec','chapters',
              'segments','text','source','error'} (실패해도 예외 없음)."""
    vid = video_id(text)
    if not vid:
        return {"videoId": "", "url": "", "title": "", "channel": "", "description": "",
                "lengthSec": 0, "chapters": [], "segments": [], "text": "",
                "source": "none", "error": "유튜브 주소가 아닙니다"}
    out = {"videoId": vid, "url": canonical_url(vid), "title": "", "channel": "",
           "channelId": "", "description": "", "lengthSec": 0, "chapters": [], "tracks": [],
           "segments": [], "text": "", "source": "none", "error": ""}
    html = ""
    try:
        raw = _http(WATCH % vid, headers={"Cookie": "SOCS=CAI;"}, opener=opener)
        html = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    except Exception as ex:
        out["error"] = "시청 페이지를 읽지 못했습니다(%s)" % str(ex)[:80]
    info = info_from_html(html, vid) if html else {}
    for k in ("title", "channel", "channelId", "description", "lengthSec", "chapters", "tracks"):
        if info.get(k):
            out[k] = info[k]
    if not out["title"]:
        out["title"] = read_title(vid, opener=opener) or ""
    if not out["title"] and not out["description"]:
        out["error"] = out["error"] or "영상 정보를 읽지 못했습니다"
        return out
    if log:
        log("유튜브 영상: %s · %s%s" % (out["channel"] or "채널 미상", out["title"][:60],
                                      (" (" + _length_text(out["lengthSec"]) + ")")
                                      if out["lengthSec"] else ""))
        if info.get("playable") is False:
            log("유튜브가 이 접속을 봇으로 보고 플레이어를 막았습니다 — 제목·설명·목차로 계속합니다")
    segs = []
    if want_transcript and info.get("tracks"):
        for track in order_tracks(info["tracks"]):
            segs = fetch_track(track, log=log, opener=opener)
            if segs:
                out["lang"] = track.get("lang")
                break
    if not segs and want_transcript and html:
        segs = fetch_via_transcript_api(html, log=log, opener=opener)
    if not segs and want_transcript:
        segs = fetch_via_innertube(vid, log=log, opener=opener)
    if segs:
        out["segments"] = segs
        out["text"] = join_segments(segs)
        out["source"] = "transcript"
        if log:
            log("낭독문 %d자 확보 — 스토리 마디로 자릅니다" % len(out["text"]))
    else:
        out["source"] = "description"
        if log:
            log("자막을 받지 못했습니다 — 제목·설명·목차만 참고 자료로 씁니다")
    return out


def prepare(text, count=1, log=print, opener=None, use_cache=True):
    """주소 + 편수 → {'ok','parts',...} (편수만큼 겹치지 않는 스토리 마디 배분)."""
    vid = video_id(text)
    if not vid:
        return {"ok": False, "error": "유튜브 주소가 아닙니다", "parts": [], "units": []}
    info = load_cache(vid) if use_cache else None
    if info and info.get("segments"):
        if log:
            log("최근에 읽어 둔 유튜브 자료를 다시 씁니다 (%.0f분 전)"
                % max(0.0, (time.time() - os.path.getmtime(cache_path(vid))) / 60.0))
    else:
        info = fetch(vid, log=log, opener=opener)
        if info.get("title") or info.get("description"):
            save_cache(info)
    units = info.get("units") or build_units(info)
    info["units"] = units
    if units:
        save_cache(info)
    parts = plan_parts(units, count)
    return {"ok": bool(parts) or bool(info.get("title")), "videoId": vid,
            "url": info.get("url") or canonical_url(vid), "title": info.get("title") or "",
            "channel": info.get("channel") or "",
            "channelId": info.get("channelId") or "", "description": info.get("description") or "",
            "lengthSec": info.get("lengthSec") or 0, "chapters": info.get("chapters") or [],
            "segments": info.get("segments") or [], "units": units, "parts": parts,
            "source": info.get("source") or "none", "error": info.get("error") or ""}


def part_for(prep, index=0):
    """prepare 결과에서 편 번호(0부터)의 스토리 마디."""
    parts = list((prep or {}).get("parts") or [])
    if not parts:
        return {}
    try:
        i = int(index or 0)
    except Exception:
        i = 0
    return parts[i] if 0 <= i < len(parts) else parts[0]


def source_page(prep, part=None):
    """설명란 '참고 자료'에 넣을 출처 한 줄."""
    prep = prep or {}
    site = "유튜브" + ((" · " + prep["channel"]) if prep.get("channel") else "")
    title = str(prep.get("title") or "").strip()
    part = part or {}
    label = str(part.get("partTitle") or "").strip()
    if label and not _weak_label(label) and not any(g in label for g in GENERIC_LABELS):
        title = "%s — %s" % (title, label)
    return {"site": site, "title": title[:90], "url": prep.get("url") or ""}
