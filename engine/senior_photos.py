# -*- coding: utf-8 -*-
"""v2.3.88 — 🖼 시니어 인생사연 고화질 실사 사진 매칭 (0원 · AI 그림 0장).

성재님 2026-12-31 — 15분편(`rB0ALoCK_dA`)을 보고
  「영상이 화질을최대 고화질로해,사람얼굴뭉개져있고. 질좋은 사진들을 대사와 그나마 일치하는걸로교체해」
  「사진들로할거면 분명하고 연관있는 사진으로 하라고. 공간만보여주지말고」

원인은 두 가지였다.
  ① Hugging Face 가 혼잡하면 폴백하던 무료 AI 그림(Pollinations)이 저해상도·뭉개진 얼굴을 만들었다.
  ② v2.3.78~81 프롬프트가 'empty room / sunlit window / distant silhouette'에 몰려
     장면 대부분이 빈 거실·빈 복도·빈 창가(공간 사진)로 나왔다.

이 모듈은 시니어 사연(story · senior)의 장면 그림을 **합법 무료 고화질 실사 사진**으로만 채운다.
  · 실사 사진 우선 — Pexels · Pixabay · Unsplash 키가 있으면 먼저, 없으면 Openverse → Wikimedia.
  · 최소 가로 1920px(1920×1080 이상)만 채택. 그런 사진이 없을 때만, 선명도 검사를 통과한
    가장 큰 해상도(1280×720 이상)를 쓰고 lowresFallback 으로 표시한다.
  · 대사(scene['text'])·제목·키워드에서 **구체적 사물·행동·상황**을 뽑아 영문 검색어로 쓴다
    (SUBJECT_QUERIES). 'empty room / blank wall / sunlit window' 같은 빈 공간 검색어는 쓰지 않는다.
  · 빈 공간 사진(제목·태그에 empty room·blank wall·sunlit window 등)은 감점/필터하고,
    전체의 15% 를 넘거나 연속으로 나오지 않게 가드를 건다(연속 0회 · 전체 ≤ 15%).
  · 같은 사진(URL·ID)은 한 편에서 두 번 쓰지 않는다. 한 편 중복 0.
  · AI 그림(Hugging Face · Pollinations) 폴백 경로는 없다.

모든 I/O(검색·다운로드·선명도)는 인자로 바꿔 끼울 수 있어 시험에서 네트워크 없이 검증한다.
"""
import os
import re
import time

from . import health as health_mod

# ---------------------------------------------------------------- 기준값
MIN_HIRES_W, MIN_HIRES_H = 1920, 1080      # 최소 가로 1920px (고화질 채택 기준)
MIN_ACCEPT_W, MIN_ACCEPT_H = 1280, 720     # 차선: 선명도 검사를 통과한 가장 큰 해상도
MIN_SHARP = 1.0                            # images.image_quality 와 같은 선명도 기준
MIN_SPREAD = 8.0
MIN_ASPECT = 1.15                          # 가로형만
EMPTY_SPACE_RATIO_MAX = 0.15               # 빈 공간 컷 허용 비율(전체 ≤ 15%)
MAX_QUERIES = 8
SEARCH_LIMIT = 15
MAX_DOWNLOAD_TRIES = 9                     # 장면 한 칸에서 내려받아 보는 최대 후보 수

# 빈 공간을 부르는 검색어 — 어떤 경로로도 검색어에 넣지 않는다(필터).
EMPTY_SPACE_QUERY_WORDS = (
    "empty room", "empty hallway", "empty corridor", "empty interior", "empty house",
    "empty apartment", "empty living room", "empty dining table", "empty table", "empty chair",
    "empty kitchen", "empty bedroom", "empty space", "empty wall", "blank wall", "bare wall",
    "white wall", "sunlit window", "window light", "empty window", "curtain", "curtains",
    "no people", "nobody", "vacant room", "unfurnished", "minimalist interior",
    "빈 방", "빈 거실", "빈 복도", "빈 창가", "빈 식탁",
)

# 사진 제목·태그·설명에서 빈 공간 사진을 잡는 정규식(감점/필터).
EMPTY_SPACE_RE = re.compile(
    r"\b(?:empty|blank|bare|vacant|unfurnished)\s+"
    r"(?:room|rooms|hall|halls|hallway|corridor|wall|walls|interior|house|apartment|"
    r"living\s+room|dining\s+table|table|chair|chairs|sofa|kitchen|bedroom|space|window|"
    r"office|waiting\s+room)\b"
    r"|\bsunlit\s+window\b|\bwindow\s+light\b|\blight\s+through\s+curtains?\b"
    r"|\bno\s+people\b|\bnobody\b|\bminimalist\s+interior\b",
    re.I,
)

# ---------------------------------------------------------------- 대사 → 구체 피사체 검색어
# (한국어 키들, [영문 실사 검색어...]) — 앞쪽 항목이 더 구체적이다.
#   대사(scene["text"])·장면 제목·키워드에 한국어 키가 있으면 해당 영문 검색어를 순서대로 넣는다.
SUBJECT_QUERIES = (
    (("퇴직금", "정년퇴직", "퇴직"), ("retirement money", "savings money", "pension")),
    (("통장", "잔고", "계좌", "예금", "적금", "목돈"), ("korean won", "savings account", "bank account")),
    (("3억", "삼억", "이억", "2억", "1억", "일억", "만원", "현금", "월급", "돈"),
     ("korean won", "cash money", "won banknote", "wallet money")),
    (("영수증", "청구서", "고지서", "내역서"), ("receipt", "medical bill", "invoice")),
    (("병원비", "수술비", "입원비", "치료비"), ("hospital bill", "medical bill", "paying bill")),
    (("서류", "계약서", "계약", "도장", "사인", "위임장", "등기"), ("contract signing", "documents pen",
                                                                   "stamp paper")),
    (("지갑",), ("wallet money",)),
    (("봉투", "용돈", "세뱃돈"), ("cash envelope", "money envelope", "gift envelope money")),
    (("아내", "부인", "남편", "와이프", "여보"), ("elderly couple", "senior couple", "woman back view")),
    (("어머니", "아버지", "노부부", "부모", "어르신", "할머니", "할아버지", "노인", "장인", "장모"),
     ("elderly couple", "elderly hands", "senior man", "korean elderly")),
    (("쓰러", "기절", "구급", "119", "응급"), ("ambulance", "paramedic", "emergency room")),
    (("병원", "입원", "진료", "수술", "간호사", "의사", "응급실", "중환자"), ("hospital corridor",
                                                                             "hospital waiting",
                                                                             "doctor patient",
                                                                             "hospital room")),
    (("약", "투약", "주사", "링거", "수액", "처방"), ("medicine pills", "iv drip", "pharmacy")),
    (("전화", "전화기", "통화", "부재중", "문자", "연락", "벨"), ("smartphone hand", "phone call", "smartphone")),
    (("자식", "아들", "딸", "며느리", "사위", "손주", "손자", "손녀", "가족"), ("family dinner",
                                                                               "family together",
                                                                               "mother daughter")),
    (("식탁", "식사", "밥", "반찬", "국", "찬", "저녁"), ("korean food table", "dinner table", "banchan")),
    (("냉장고",), ("refrigerator food",)),
    (("현관", "신발", "신발장", "초인종", "문"), ("front door shoes", "apartment door")),
    (("계단", "엘리베이터"), ("stairwell", "elevator")),
    (("아파트", "단지", "빌라", "집값"), ("korean apartment", "apartment building", "apartment complex")),
    (("공원", "벤치", "산책"), ("park bench", "elderly walking")),
    (("시장", "마트", "가게", "슈퍼", "편의점"), ("korean market", "grocery store", "small shop")),
    (("버스", "택시", "지하철", "기차", "승강장"), ("bus stop", "taxi street", "subway platform")),
    (("장례", "장례식", "조문", "상가", "제사", "영정"), ("funeral flowers", "white chrysanthemum")),
    (("카페", "커피", "찻집", "약속"), ("coffee cup", "cafe table")),
    (("편지", "일기", "앨범", "사진", "추억"), ("photo album", "handwritten letter")),
    (("시골", "마당", "텃밭", "농사", "논", "밭"), ("countryside house", "vegetable garden")),
    (("빚", "대출", "이자", "연체", "독촉"), ("loan documents", "debt bills")),
    (("보험", "연금", "국민연금", "수령"), ("pension document", "insurance papers")),
    (("소파", "거실"), ("korean living room", "living room sofa", "living room")),
    (("침대", "안방"), ("korean bedroom", "bedroom bed")),
    (("매트", "바닥"), ("floor rug",)),
)

# 장면에서 한국어 히트가 없거나 검색어가 모자랄 때 돌려 쓰는 구체적 실사 검색어(빈 공간 아님)
GENERIC_QUERIES = (
    "family dinner table",
    "hospital waiting room",
    "bankbook money",
    "elderly hands",
    "front door shoes",
    "korean market food",
    "smartphone hand",
    "park bench",
    "apartment building",
    "photo album",
    "coffee cup table",
    "hospital corridor",
    "korean won cash",
    "grocery store",
    "subway platform",
    "medicine pills",
    "letter paper",
    "bus interior",
    "refrigerator food",
    "shop counter",
    "receipt calculator",
    "wedding ring hands",
)


# 사진 제목·태그에 있으면 시니어 사연에 쓰지 않는 어둡거나 끔쩍한 사진(전쟁·사고·폐허 등)
UNSETTLING_WORDS = (
    "destroyed", "destroy", "war", "gaza", "ukraine", "prison", "abandoned", "ruin", "ruins",
    "blood", "bloody", "injured", "injury", "wounded", "corpse", "dead body", "massacre",
    "explosion", "bomb", "riot", "protest", "military", "soldier", "weapon", "gun", "crime",
    "police", "homeless", "refugee", "flood", "disaster", "earthquake", "pandemic", "corona",
    "virus", "wound", "cemetery", "coffin", "skull", "zombie", "halloween", "nude", "naked",
    "bikini", "lingerie", "surgery", "autopsy", "morgue",
)


# 그림·일러스트·아이콘·AI 생성 같은 '사진이 아닌' 결과(감정/필터) — 실사 사진만 쓴다
ILLUSTRATION_WORDS = (
    "illustration", "vector", "clipart", "clip art", "cartoon", "drawing", "watercolor",
    "sketch", "painting", "3d render", "3d-render", "render", "digital art", "ai generated",
    "ai-generated", "infographic", "icon", "logo", "emoji", "sticker", "doodle", "anime",
)


def is_illustration_record(rec):
    """사진이 아니라 그림·일러스트·아이콘인가 — 실사 사진이 아니면 쓰지 않는다."""
    rec = rec or {}
    if str(rec.get("type") or "").lower() in ("illustration", "vector"):
        return True
    hay = " ".join(_norm(rec.get(k) or "") for k in ("title", "tags", "description")).lower()
    return any(w in hay for w in ILLUSTRATION_WORDS)


def is_unsettling_record(rec, query=""):
    """시니어 사연에 어울리지 않는 어둡거나 끔쩍한 사진인가(전쟁·사고·폐허·시체 등) — 건너뛴다."""
    rec = rec or {}
    hay = " ".join(_norm(rec.get(k) or "") for k in ("title", "tags", "description"))
    hay = (hay + " " + _norm(query)).lower()
    return any(w in hay for w in UNSETTLING_WORDS)


def _norm(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def _has_key(text, key):
    k = str(key or "")
    if not k:
        return False
    if len(k) == 1:
        return bool(re.search(r"(?<![가-힣])" + re.escape(k), text))
    return k in text


def is_empty_space_query(query):
    """빈 공간을 부르는 검색어인가(쓰지 않는다)."""
    ql = _norm(query).lower()
    if not ql:
        return False
    return any(w in ql for w in EMPTY_SPACE_QUERY_WORDS)


def is_empty_space_record(rec, query=""):
    """사진 제목·태그·설명(과 검색어)에 빈 공간 신호가 있는가 — 감점/필터 대상."""
    rec = rec or {}
    if is_empty_space_query(query):
        return True
    hay = " ".join(_norm(rec.get(k) or "") for k in ("title", "tags", "description", "query"))
    if query:
        hay = hay + " " + _norm(query)
    return bool(EMPTY_SPACE_RE.search(hay))


def scene_text(scene, title=""):
    """장면에서 검색어를 뽑을 한국어 글 — 대사(text) 우선, 제목·키워드·주제 보조."""
    scene = scene or {}
    parts = [str(scene.get("text") or ""), str(scene.get("heading") or ""),
             str(scene.get("keyword_ko") or ""), str(scene.get("keyword_en") or ""),
             str(title or "")]
    return " ".join(parts)


def _clean_query_en(q):
    """영문 검색어 정리 — 영문·숫자·공백·하이픈만 남긴다."""
    s = _norm(q).lower()
    s = re.sub(r"[^a-z0-9\s\-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def queries_for_scene(scene, i=0, title="", extra=None):
    """장면 하나 → 구체 피사체 영문 실사 검색어 목록(빈 공간 검색어 0).

    ① 대사·제목·키워드의 한국어 개념 → SUBJECT_QUERIES 의 구체 사물·행동·상황 검색어
    ② 장면 photoQueryEn(빈 공간 단어가 없을 때만)
    ③ 장면 keyword_en(빈 공간 단어가 없을 때만)
    ④ 돌려 쓰는 구체 실사 검색어(GENERIC_QUERIES — 장면 번호에 따라 시작점을 돌린다)
    """
    scene = scene or {}
    qs = []

    def add(q):
        q = _clean_query_en(q)
        if not q or is_empty_space_query(q):
            return
        if len(q) < 4:
            return
        if q not in qs:
            qs.append(q)

    text = scene_text(scene, title)
    groups = []
    for keys, enqs in SUBJECT_QUERIES:
        if any(_has_key(text, k) for k in keys):
            groups.append(list(enqs))
    # 여러 주제가 한 장면에 섞여도 한 쪽에 쏠리지 않게 라운드로빈으로 뽑는다.
    #   장면 번호에 따라 그룹의 시작점을 돌려, 같은 키워드가 겹치는 장면들이 같은 검색어로 쏠리지 않게 한다.
    if groups:
        off_g = int(i or 0) % len(groups)
        groups = groups[off_g:] + groups[:off_g]
    depth = 0
    while groups and depth < 6:
        added_this = 0
        for g in groups:
            if depth < len(g):
                add(g[depth])
                added_this += 1
        if not added_this:
            break
        depth += 1
    for e in (extra or []):
        e2 = _clean_query_en(e)
        if not e2:
            continue
        # 밝기 재검색처럼 덧붙이는 말은 가장 구체적인 검색어 뒤에 붙여 쓴다
        add((qs[0] + " " + e2) if qs else e2)
        add(e2)
    for field in ("photoQueryEn", "keyword_en"):
        raw = _clean_query_en(scene.get(field))
        # 'no faces', 'distant silhouette' 같은 금지 표현은 빼고 쓸 만한 구체 검색어만
        if raw and not is_empty_space_query(raw):
            words = [w for w in raw.split() if w not in ("no", "faces", "face", "people", "silhouette",
                                                         "distant", "back", "view", "empty")]
            raw2 = " ".join(words).strip()
            if len(raw2) >= 6:
                add(raw2)
    n = len(GENERIC_QUERIES)
    off = int(i or 0) % max(1, n)
    for k in range(n):
        add(GENERIC_QUERIES[(off + k) % n])
    return qs[:MAX_QUERIES]


def photo_quality(path, min_w=MIN_ACCEPT_W, min_h=MIN_ACCEPT_H, min_sharp=MIN_SHARP):
    """로컬 사진 품질 — 해상도 · 선명도(라플라시안 근사) · 단색 여부 · 평균 휘도.

    images.image_quality 와 같은 계산이다(모듈 순환 import 를 피하려고 여기에 둔다).
    """
    try:
        from PIL import Image, ImageFilter, ImageChops, ImageStat
        with Image.open(path) as im:
            w, h = im.size
            gray = im.convert("L")
            small = gray.resize((480, max(60, int(480.0 * h / max(1, w)))))
            luma = float(ImageStat.Stat(small).mean[0])
        diff = ImageChops.difference(small, small.filter(ImageFilter.GaussianBlur(2.0)))
        sharp = float(ImageStat.Stat(diff).mean[0])
        spread = float(ImageStat.Stat(small).stddev[0])
        ok = True
        reason = ""
        if w < int(min_w) or h < int(min_h):
            ok, reason = False, "lowres"
        elif spread < MIN_SPREAD:
            ok, reason = False, "flat"
        elif sharp < float(min_sharp):
            ok, reason = False, "blurry"
        return {"ok": ok, "reason": reason, "width": int(w), "height": int(h),
                "sharp": round(sharp, 2), "spread": round(spread, 2), "luma": round(luma, 1)}
    except Exception as ex:
        return {"ok": False, "reason": "unreadable", "error": str(ex)[:80],
                "width": 0, "height": 0, "sharp": 0.0, "spread": 0.0, "luma": 0.0}


def effective_dims(rec):
    """후보가 실제로 내려받아질 크기(가로, 세로).

    · Pixabay API 는 원본 크기(imageWidth)만 주고 내려받는 URL 은 largeImageURL _1280 일 때가 있다
      → URL 끝의 `_1280.jpg` 같은 숫자를 실제 가로 크기로 본다.
    · Wikimedia 썸네일 주소 `/thumb/.../1920px-File.jpg` 는 1920px 썸네일이 내려온다.
    """
    rec = rec or {}
    try:
        w, h = int(rec.get("width") or 0), int(rec.get("height") or 0)
    except Exception:
        w, h = 0, 0
    url = str(rec.get("url") or "").split("?")[0]
    lim = 0
    m = re.search(r"_(\d{3,4})\.(?:jpe?g|png|webp)$", url, re.I)
    if m:
        lim = int(m.group(1))
    m2 = re.search(r"/(\d{3,4})px-", url)
    if m2:
        lim = max(lim, int(m2.group(1)))
    if lim and w and lim < w:
        try:
            h = int(round(h * (float(lim) / float(w))))
        except Exception:
            pass
        w = lim
    elif lim and not w:
        w = lim
    return int(w), int(h)


def _cand_dims_ok(rec):
    """후보 메타의 해상도·가로형 사전 거르기(다운로드 전)."""
    w, h = effective_dims(rec)
    if w and h:
        if w < MIN_ACCEPT_W or h < MIN_ACCEPT_H:
            return False
        if (float(w) / float(h)) < MIN_ASPECT:
            return False
    url = str((rec or {}).get("url") or "").split("?")[0].lower()
    if not url.startswith("http"):
        return False
    if not url.endswith((".jpg", ".jpeg", ".png", ".webp")):
        return False
    return True


def _has_hires(recs):
    for r in recs or []:
        w, h = effective_dims(r)
        if w >= MIN_HIRES_W and h >= MIN_HIRES_H:
            return True
    return False


def empty_space_report(records, max_ratio=EMPTY_SPACE_RATIO_MAX):
    """선택된 사진 목록의 빈 공간 컷 비율·연속 위반 점검(순수 함수)."""
    recs = list(records or [])
    flags = [bool((r or {}).get("emptySpace")) for r in recs]
    n = len(flags)
    count = sum(1 for f in flags if f)
    ratio = (float(count) / float(n)) if n else 0.0
    consec = []
    for i in range(1, n):
        if flags[i] and flags[i - 1]:
            consec.append(i + 1)
    over = bool(n and count > int(n * float(max_ratio)))
    rep = {"count": count, "total": n, "ratio": round(ratio, 3), "maxRatio": float(max_ratio),
           "consecutiveScenes": consec[:30], "consecutiveCount": len(consec),
           "over": over, "ok": not (over or consec)}
    rep["line"] = ("빈 공간 컷 %d/%d(%.1f%%) · 허용 %.0f%% 이하 · 연속 %d회"
                   % (count, n, ratio * 100.0, float(max_ratio) * 100.0, len(consec)))
    return rep


def empty_allowed(empty_count, n, i, prev_empty, max_ratio=EMPTY_SPACE_RATIO_MAX):
    """지금 장면에 빈 공간 사진을 허용해도 되나 — 연속 0회 · 전체 ≤ 15%."""
    if prev_empty:
        return False
    limit = int(int(n) * float(max_ratio))
    return int(empty_count) < limit


_SEARCH_MEMO_LOCAL = {}


def _merge_candidates(a, b):
    out = list(a or [])
    seen = {str((r or {}).get("url") or "") for r in out}
    for r in (b or []):
        u = str((r or {}).get("url") or "")
        if u and u not in seen:
            out.append(r)
            seen.add(u)
    return out


def _default_search(query, settings, limit=SEARCH_LIMIT):
    """실사 사진 후보 — 기본 제공자(Pexels·Pixabay 등 search_photos) 우선.

    · Pixabay API 는 2026-12 현재 largeImageURL(_1280.jpg) 만 주므로, 관련성 높은 이 사진들을 먼저 쓴다.
      (가로 1920px 이상은 Pexels·Unsplash 키가 있을 때 그 결과로 채택된다)
    · 기본 제공자가 **아무 결과도 못 줬을 때만** 키 없이 되는 Openverse · Wikimedia 로 넓힌다.
      (Openverse 는 익명 한도(429)가 낮고 Wikimedia 는 관련도가 낮아 보조로만 쓴다)
    · 검색어별 결과는 이 실행 동안 기억한다.
    """
    key = (str(query), int(limit))
    if key in _SEARCH_MEMO_LOCAL:
        return list(_SEARCH_MEMO_LOCAL[key])
    recs = []
    try:
        recs = list(health_mod.search_photos(query, settings or {}, limit=limit) or [])
    except Exception:
        recs = []
    if not recs:
        for fn in (lambda q: health_mod.search_openverse(q, limit=limit),
                   lambda q: health_mod.search_wikimedia(q, limit=limit)):
            try:
                recs = list(fn(query) or [])
            except Exception:
                recs = []
            if recs:
                break
    _SEARCH_MEMO_LOCAL[key] = list(recs)
    return recs


def _default_download(url, dest):
    return health_mod.download_photo(url, dest)


def _shrink_photo(path, max_w=2560):
    """너무 큰 원본(예: 7360×4912)은 2K 출력에 맞춰 가로 2560px 로 줄여 저장한다(LANCZOS).

    화질은 2K 에 충분하고 렌더·해시·저장 공간이 가벼워진다. 실패하면 그대로 둔다.
    """
    try:
        from PIL import Image
        with Image.open(path) as im:
            w, h = im.size
            if w <= int(max_w):
                return None
            nh = max(1, int(round(h * (float(max_w) / float(w)))))
            out = im.convert("RGB").resize((int(max_w), nh), Image.LANCZOS)
        out.save(path, "JPEG", quality=93, subsampling=1)
        return int(max_w), nh
    except Exception:
        return None


def _make_record(cand, query, path, qinfo, tier, empty):
    src = str((cand or {}).get("source") or "stock")
    return {
        "path": path,
        "source": src,
        "engine": "photo",
        "stock": True,
        "credit": str((cand or {}).get("creator") or "").strip(),
        "license": str((cand or {}).get("license") or "").strip(),
        "title": str((cand or {}).get("title") or "").strip(),
        "page": str((cand or {}).get("page") or "").strip(),
        "query": str(query or ""),
        "id": (cand or {}).get("id"),
        "url": str((cand or {}).get("url") or ""),
        "width": int(qinfo.get("width") or 0), "height": int(qinfo.get("height") or 0),
        "sharp": float(qinfo.get("sharp") or 0.0), "luma": float(qinfo.get("luma") or 0.0),
        "quality": tier, "emptySpace": bool(empty),
    }


def _fetch_scene(scene, i, title, img_dir, settings, used_urls, used_ids, used_hashes, allow_empty,
                 log, searcher, downloader, quality_fn, progress=None, base=0.0, span=100.0,
                 n_total=1, extra=None, queries=None):
    """장면 하나에 실사 사진 1장 — 고화질(가로 1920px 이상) 우선, 없으면 선명한 최대 해상도.

    queries 를 직접 주면 그 검색어만 쓴다(오디오북 배경·카드용).
    반환: record 또는 None. 실패는 예외를 삼키고 None.
    """
    qs = list(queries) if queries is not None else queries_for_scene(scene, i, title=title, extra=extra)
    n_q = max(1, len(qs))
    best_fallback = None
    tries = 0
    seen_q = set()
    saw_hires_possible = False

    for qi, q in enumerate(qs):
        if tries >= MAX_DOWNLOAD_TRIES:
            break
        try:
            cands = list(searcher(q, settings, SEARCH_LIMIT) or [])
        except Exception as ex:
            if log:
                log("실사 사진 검색 실패(%s): %s" % (q, str(ex)[:80]))
            continue
        # 빈 공간 아닌 후보 먼저(감점/필터) · 그 다음 실제 내려받을 해상도가 큰 후보 먼저
        ranked = sorted(cands, key=lambda r: (1 if is_empty_space_record(r, q) else 0,
                                               -int(effective_dims(r)[0]) * int(effective_dims(r)[1])))
        if _has_hires(ranked):
            saw_hires_possible = True
        for cand in ranked:
            if tries >= MAX_DOWNLOAD_TRIES:
                break
            c = cand or {}
            if is_unsettling_record(c, q):
                continue
            if is_illustration_record(c):
                continue
            if not _cand_dims_ok(c):
                continue
            url = str(c.get("url") or "").strip()
            if not url or url in used_urls:
                continue
            cid = str(c.get("id") or "")
            if cid and cid in used_ids:
                continue
            empty = is_empty_space_record(c, q)
            if empty and not allow_empty:
                continue
            tmp = os.path.join(img_dir, "cand_%03d_%02d.jpg" % (i + 1, tries + 1))
            try:
                downloader(url, tmp)
            except Exception:
                if os.path.isfile(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
                continue
            tries += 1
            qinfo = quality_fn(tmp)
            if not qinfo.get("ok"):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                continue
            # 원본이 2K 보다 훨씬 크면 가로 2560px 로 줄여 저장(화질 유지 · 렌더 가볍게)
            _new = _shrink_photo(tmp)
            if _new:
                qinfo = dict(qinfo, width=_new[0], height=_new[1])
            # 편 내 중복 사진 방지(파일 지문)
            try:
                from .images import _file_sha256
                h = _file_sha256(tmp)
            except Exception:
                h = ""
            if h and h in used_hashes:
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                continue
            tier = "hires" if (int(qinfo.get("width") or 0) >= MIN_HIRES_W
                               and int(qinfo.get("height") or 0) >= MIN_HIRES_H) else "fallback"
            if tier == "hires":
                return {"cand": c, "query": q, "tmp": tmp, "qinfo": qinfo, "tier": tier,
                        "empty": empty, "sha": h}
            if not saw_hires_possible:
                # 이 실행의 제공자가 가로 1920px 이상을 주지 못한다(예: Pixabay 1280) → 선명한 최대 해상도를 바로 채택
                return {"cand": c, "query": q, "tmp": tmp, "qinfo": qinfo, "tier": tier,
                        "empty": empty, "sha": h}
            # 차선(1280×720 이상 · 선명도 통과) — 가장 큰 해상도를 기억해 두고 계속 찾는다
            area = int(qinfo.get("width") or 0) * int(qinfo.get("height") or 0)
            if (best_fallback is None or area > best_fallback["area"]
                    or (area == best_fallback["area"] and not empty and best_fallback["empty"])):
                if best_fallback is not None and os.path.isfile(best_fallback["got"]["tmp"]):
                    try:
                        os.remove(best_fallback["got"]["tmp"])
                    except Exception:
                        pass
                best_fallback = {"area": area, "empty": empty,
                                 "got": {"cand": c, "query": q, "tmp": tmp, "qinfo": qinfo,
                                         "tier": tier, "empty": empty, "sha": h}}
            else:
                try:
                    os.remove(tmp)
                except Exception:
                    pass
    if best_fallback is not None:
        return best_fallback["got"]
    return None


def build_senior_photos(scenes, data, img_dir, settings, log=print, progress=None, should_stop=None,
                        stats=None, plan=None, searcher=None, downloader=None, quality_fn=None):
    """시니어 인생사연 장면 전부 → 고화질 실사 사진 레코드 목록(장면 수만큼).

    실패한 장면은 빈 dict 대신 None 자리를 남긴다 — 호출한 쪽(images.build_image_plan)이
    _dedupe_and_fill 에서 같은 실사 검색으로 한 번 더 채운다(AI 그림 폴백 없음).
    """
    scenes = list(scenes or [])
    n = len(scenes)
    settings = settings or {}
    stats = stats if stats is not None else {}
    plan = plan or {}
    title = str(plan.get("title") or "")
    searcher = searcher or _default_search
    downloader = downloader or _default_download
    quality_fn = quality_fn or photo_quality
    log = log or (lambda *_: None)

    used_urls, used_ids, used_hashes = set(), set(), set()
    out = [None] * n
    empty_count = 0
    prev_empty = False
    last_search = [0.0]
    missed = []

    log("실사 사진 매칭 %d장 (0원 · AI 그림 0장 · 최소 가로 %dpx · 빈 공간 ≤ %.0f%% · 연속 0회)"
        % (n, MIN_HIRES_W, EMPTY_SPACE_RATIO_MAX * 100.0))
    for i in range(n):
        if should_stop and should_stop():
            break
        sc = scenes[i] or {}
        allow_empty = empty_allowed(empty_count, n, i, prev_empty)
        got = None
        try:
            got = _fetch_scene(sc, i, title, img_dir, settings, used_urls, used_ids, used_hashes,
                               allow_empty, log, searcher, downloader, quality_fn)
            if got is None and not allow_empty and not prev_empty:
                # 빈 공간이 아닌 사진을 끝내 못 찾았으면, 가드가 허락할 때만 빈 공간까지 넓힌다
                if empty_allowed(empty_count, n, i, prev_empty):
                    got = _fetch_scene(sc, i, title, img_dir, settings, used_urls, used_ids,
                                       used_hashes, True, log, searcher, downloader, quality_fn)
        except Exception as ex:
            log("장면 %d 실사 사진 매칭 오류: %s" % (i + 1, str(ex)[:100]))
            got = None
        if got is None:
            missed.append(i + 1)
            prev_empty = False
            if progress:
                progress(100.0 * (i + 1) / max(1, n), "실사 사진 %d/%d" % (i + 1, n))
            continue
        dest = os.path.join(img_dir, "scene_%03d.jpg" % (i + 1))
        try:
            os.replace(got["tmp"], dest)
        except Exception:
            try:
                import shutil
                shutil.move(got["tmp"], dest)
            except Exception:
                continue
        rec = _make_record(got["cand"], got["query"], dest, got["qinfo"], got["tier"], got["empty"])
        out[i] = rec
        used_urls.add(str(rec.get("url") or ""))
        if str(rec.get("id") or ""):
            used_ids.add(str(rec.get("id")))
        if got.get("sha"):
            used_hashes.add(got["sha"])
        if rec["emptySpace"]:
            empty_count += 1
            prev_empty = True
        else:
            prev_empty = False
        if progress:
            progress(100.0 * (i + 1) / max(1, n),
                     "실사 사진 %d/%d · 고화질 %d" % (i + 1, n, sum(1 for r in out if r and r.get("quality") == "hires")))

    filled = [r for r in out if r]
    rep = empty_space_report(filled)
    stats["senior_photos"] = {
        "total": n, "resolved": len(filled), "missed": missed,
        "hires": sum(1 for r in filled if r.get("quality") == "hires"),
        "fallback": sum(1 for r in filled if r.get("quality") == "fallback"),
        "emptySpaceCount": rep["count"], "emptySpaceRatio": rep["ratio"],
        "emptyConsecutive": rep["consecutiveCount"],
        "queries": sorted({r.get("query") for r in filled if r.get("query")})[:40],
    }
    log("실사 사진 매칭 완료: %d/%d장 · 고화질(가로 %dpx+) %d장 · 차선(선명) %d장 · 빈 공간 %s"
        % (len(filled), n, MIN_HIRES_W, stats["senior_photos"]["hires"],
           stats["senior_photos"]["fallback"], rep["line"]))
    if missed:
        log("실사 사진을 찾지 못한 장면 %d칸: %s — 다음 채우기에서 다시 찾습니다"
            % (len(missed), ", ".join(str(x) for x in missed[:12])))
    return out


def fill_one(scene, gi, img_dir, settings, used_urls=None, used_ids=None, log=print,
             searcher=None, downloader=None, quality_fn=None, allow_empty=True):
    """빈 칸(중복으로 버려진 장면 포함) 하나를 실사 사진으로 한 번 더 채운다 — AI 그림 없음."""
    img_dir = img_dir or os.path.join(os.path.dirname(str((scene or {}).get("path") or ".")), "images")
    try:
        os.makedirs(img_dir, exist_ok=True)
    except Exception:
        pass
    got = _fetch_scene(scene or {}, gi, "", img_dir, settings or {}, set(used_urls or []),
                       set(used_ids or []), set(), allow_empty, log or (lambda *_: None),
                       searcher or _default_search, downloader or _default_download,
                       quality_fn or photo_quality)
    if not got:
        return None
    dest = os.path.join(img_dir, "scene_%03d.jpg" % (int(gi) + 1))
    try:
        os.replace(got["tmp"], dest)
    except Exception:
        return None
    return _make_record(got["cand"], got["query"], dest, got["qinfo"], got["tier"], got["empty"])


def regen_bright(scene, gi, path, settings, log=print, should_stop=None, searcher=None,
                 downloader=None, quality_fn=None, min_luma=115.0):
    """밝기 가드용 — 성재님 '적당하게 밝게': 더 밝은 실사 사진으로 한 번 바꿔 본다."""
    img_dir = os.path.dirname(path) or "."
    for q_extra in (["bright daylight"], ["sunny daytime"]):
        try:
            got = _fetch_scene(scene or {}, gi, "", img_dir, settings or {}, set(), set(), set(),
                               True, log or (lambda *_: None), searcher or _default_search,
                               downloader or _default_download, quality_fn or photo_quality,
                               extra=[q_extra])
        except Exception:
            got = None
        if not got:
            continue
        if float(got["qinfo"].get("luma") or 0.0) >= float(min_luma):
            try:
                os.replace(got["tmp"], path)
                return True
            except Exception:
                pass
        try:
            os.remove(got["tmp"])
        except Exception:
            pass
    return False
