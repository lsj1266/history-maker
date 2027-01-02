# -*- coding: utf-8 -*-
"""v2.3.90 — 🖼 다중 무료 고화질 실사 수집 + 장면별 키워드 확장 (0원 · 한 편 30~50장).

성재님 2027-01-02 — `"영상사진이 너무반복된다."` (머니체크 TV 새벽 2편 · 콘택트시트 12칸 중 9칸 글자 카드)
앞서 v2.3.58 의 '무료 스톡 0%' 모드에서는 실사 사진이 **0장**이었고, 대본 문장을 큰 글씨 카드로
바꿔 179컷을 채웠다. 이 모듈은 머니체크 TV(생활경제·도표)에 **실사 사진 30~50장**을 미리 모은다.

  · 주제당 좁은 검색어 1~2개 대신 **구체 시각 키워드 10~15개**
    (통장·영수증·계산기·달력·지갑·시니어 부부·약국·장바구니·은행 창구·정부 청사·서류…)
  · 키워드마다 3~5장씩 — `Pixabay`(키가 있으면) + `Wikimedia Commons`/`Openverse`(키 불필요) **결합**
  · 최소 해상도 1280×720 · 가로형(1.15+) · 어두운 사진(평균휘도 58 미만) 제외 · 워터마크·얼굴 클로즈업 제외
  · 같은 편 중복 0 (URL·id·파일 sha1·지각 dHash) · 이전 편 장부(used_media_ledger.json) 사진 회피
모든 I/O(검색·다운로드)는 인자로 바꿔 끼울 수 있어 시험에서 네트워크 없이 검증한다.
"""
import os
import re

from . import media_ledger as ledger_mod

# ---------------------------------------------------------------- 시각 키워드 (생활경제)
# (한국어 단서, [영문 검색어...]) — 영문은 1~2 낱말의 짧은 실사 키워드(키 없이도 잘 찾히게)
MONEY_VISUAL_KEYWORDS = (
    # v2.3.91 — 1글자 "약" 이 "만약"·"절약" 안에서도 맞아 약국·약 사진이 모든 편에 섞였다(노란 알약 통)
    # v2.3.92 — 약국·진료: 얼굴 없는 사물 컷(약국 선반·약 상자·처방전·진료비 영수증)을 맨 앞에 둔다
    (("약국", "복용", "처방", "투약"), ("pharmacy", "medicine", "pharmacy shelves", "medicine box")),
    # v2.3.92 — 의료·진료(병원비·외래진료·처방·검진): **얼굴 없는 사물·환경 컷 우선** (신비한 건축사전 톤)
    #   무료 스톡에 자연스러운 한국인 진료·상담 사진이 거의 없어, 서양인이 상담·대화하는 사진은
    #   _bad_scene 이 아예 풀에서 뺀다. 사람 검색어는 korean/asian 을 붙여 동아시아 사진만 남긴다.
    (("외래", "진료", "진찰", "수진", "병원비", "진료비", "의료비", "의원", "병원", "의료", "처방",
      "본인부담", "진료실", "대기실", "응급실", "입원", "보건소", "건강검진", "검진"),
     ("hospital corridor", "clinic waiting room", "medical bill receipt", "prescription paper",
      "stethoscope desk", "hospital building exterior", "blood pressure monitor",
      "medical thermometer", "clinic reception desk", "insurance card", "hospital sign",
      "medical chart", "pharmacy counter", "hospital bed", "medicine cabinet",
      "asian doctor patient", "asian nurse", "korean doctor")),
    (("통장", "계좌", "예금", "적금", "잔고", "입금"), ("bankbook", "savings account")),
    (("연금", "기초연금", "국민연금", "수령액", "지급일", "지급"), ("pension paperwork", "retirement")),
    (("영수증", "청구서", "고지서", "내역서"), ("receipt", "invoice bill")),
    (("계산기", "계산", "합산"), ("calculator",)),
    (("달력", "날짜", "분기", "월별", "개월"), ("calendar",)),
    (("지갑", "현금", "용돈", "만원", "원"), ("wallet money", "korean won")),
    # v2.3.92 — 부부·시니어: 서양인 부부 스톡 대신 korean/asian 이 붙은 동아시아 부부·손만
    (("부부", "가구", "어르신", "노인", "시니어", "65세", "노후"),
     ("asian senior couple", "asian elderly couple", "elderly hands")),
    (("장바구니", "마트", "장보기", "물가", "생활비"), ("grocery shopping", "market basket")),
    (("은행", "창구", "송금"), ("bank counter", "bankbook")),
    (("정부", "복지", "보건복지부", "주민센터", "신청", "지원금", "수당"), ("government office", "welfare office")),
    (("서류", "신청서", "계약서", "위임", "확인서"), ("documents desk", "paperwork")),
    (("세금", "절세", "소득세", "연말정산", "공제"), ("tax form", "tax documents")),
    (("보험", "건강보험", "보험료", "건보료", "피부양자"), ("insurance paperwork", "insurance document")),
    (("공과금", "전기요금", "가스요금", "통신비", "관리비"), ("utility bill", "electricity bill")),
    # v2.3.92 — 상담: 서양인 상담·대화 사진 대신 얼굴 없는 서류·체크리스트 사물 컷
    (("상담", "소득", "기준", "확인", "조건"), ("document checklist", "paperwork desk")),
    (("카드", "결제", "신용카드"), ("credit card", "card payment")),
)

# 대본에 단서가 적어도 늘 채우는 생활경제 기본 시각 키워드 15개
# v2.3.92 — 사람(서양인 부부)·고층 금융 빌딩(bank building → 프랑크푸르트 ECB 빌딩)을 기본에서 뺀다
MONEY_DEFAULT_KEYWORDS = (
    "bankbook", "receipt", "calculator", "calendar", "wallet money",
    "pension paperwork", "government office", "documents desk",
    "grocery shopping", "utility bill", "tax form",
    "bank counter", "insurance paperwork", "credit card", "coins",
)

KEYWORD_COUNT = 15            # 한 편에서 뽑는 시각 키워드 수 (10~15)
PER_KEYWORD = 4               # 키워드당 채우는 사진 수 (3~5)
POOL_TARGET = 50              # 한 편 목표 실사 사진 수 (30~50)
POOL_MAX = 72                 # v2.3.92 — 실사 60% 를 채우도록 상한을 조금 올림(60 → 72)
SEARCH_LIMIT = 10             # 키워드당 후보 상한

_BAD_FACE_WORDS = ("portrait", "headshot", "face close", "close-up", "closeup", "selfie")
_BAD_TITLE_WORDS = ("logo", "icon", "map", "diagram", "chart", "graph", "poster", "banner",
                    "screenshot", "clipart", "clip art", "symbol", "emblem", "coat of arms",
                    "flag", "safety sign", "warning sign", "cartoon", "comic", "manga")
# v2.3.91 — 서류 창고·물류 선반 사진은 생활경제 주제와 무관하다(2027-01-02 머니체크 썸네일 배경이 서류 창고 선반)
_BAD_SCENE_WORDS = ("warehouse", "warehous", "storage room", "shelves", "shelf", "archive",
                    "logistics", "cardboard", "cargo", "distribution center", "supply chain")

# v2.3.92 — 머니체크 실패 컷(2027-01-02 외래진료 v2.3.91) 완전 차단
# ① 공구·작업 도구(드릴·드라이버로 대표 장면이 오염됐다)
_BAD_TOOL_WORDS = ("drill", "screwdriver", "wrench", "hammer", "toolbox", "tool box", "workshop",
                   "power tool", "power tools", "powertool", "pliers", "hand saw", "jigsaw",
                   "nail gun", "hardware store", "carpentry", "carpenter", "impact driver",
                   "drill bit", "measuring tape", "crowbar", "chainsaw", "welding", "tool kit",
                   "toolkit", "spanner", "socket wrench")
_BAD_TOOL_TOKENS = frozenset(("tool", "tools", "workbench"))
# ② 고층 금융 빌딩(썸네일 배경이 프랑크푸르트 ECB 금융 건물이었다)
_BAD_BUILDING_WORDS = ("skyscraper", "skyscrapers", "high-rise", "highrise", "skyline", "financial district",
                       "stock exchange", "wall street", "ecb", "frankfurt", "office tower",
                       "glass facade", "glass building", "corporate building", "bank building",
                       "office building", "central bank", "european central bank", "headquarters",
                       "glass tower", "business tower", "landmark tower")
# ③ 낚시(생활경제와 무관한 취미 사진)
_BAD_FISHING_WORDS = ("fishing", "fisherman", "angler", "angling", "fish hook", "fishing rod",
                      "fishing boat", "fishing net", "fly fishing", "fish market")
# ④ 영어 인포그래픽 글자 카드(Why? Who What When)
_BAD_INFO_CARD_WORDS = ("infographic", "info graphic", "why?", "why who", "who what", "what when",
                        "question mark", "faq", "quiz", "flowchart")

# v2.3.92 — 사람·상담·대화 장면(무료 스톡은 서양인 상담·대화뿐) → korean/asian 표시가 있을 때만 허용
_ASIAN_TOKENS = frozenset(("korean", "korea", "asia", "asian", "seoul"))
_PEOPLE_TOKENS = frozenset((
    "doctor", "doctors", "patient", "patients", "nurse", "nurses", "physician", "therapist",
    "surgeon", "dentist", "pediatrician", "consultation", "consulting", "consultant", "counsel",
    "counseling", "counselling", "counselor", "meeting", "handshake", "interview", "businessman",
    "businesswoman", "businesspeople", "colleague", "colleagues", "coworker", "customer",
    "customers", "receptionist", "couple", "family", "friends", "conversation", "talking",
    "discussion", "argument", "woman", "women", "man", "men", "person", "people", "senior",
    "seniors", "elderly", "grandmother", "grandfather", "grandparents", "smile", "smiling",
    "portrait", "face", "faces", "agent", "accountant", "advisor", "adviser", "manager", "staff",
    "worker", "workers", "professional", "professionals", "psychologist", "psychiatrist",
    "treatment", "diagnosis"))


def asian_query(q):
    """v2.3.92 — 사람 검색어에는 korean/asian 을 기본으로 붙인다 (서양인 상담·대화 스톡 차단).

    예: 'senior couple' → 'asian senior couple' · 'doctor patient' → 'asian doctor patient'
    이미 asian/korean 이 있으면 그대로 둔다.
    """
    q = re.sub(r"\s+", " ", str(q or "")).strip().lower()
    toks = set(re.findall(r"[a-z]+", q))
    if (toks & _PEOPLE_TOKENS) and not (toks & _ASIAN_TOKENS):
        return ("asian " + q).strip()
    return q


def episode_keywords(topic="", texts=(), limit=KEYWORD_COUNT):
    """주제·대본 → 구체 시각 키워드 10~15개 (단서가 맞는 것 먼저, 나머지는 기본 풀로 채움)."""
    blob = " ".join([str(topic or "")] + [str(t or "") for t in (texts or [])])
    out = []

    def add(q):
        q = asian_query(re.sub(r"\s+", " ", str(q or "")).strip().lower())
        if q and q not in out:
            out.append(q)

    for keys, queries in MONEY_VISUAL_KEYWORDS:
        if any(k and k in blob for k in keys):
            for q in queries:
                add(q)
    for q in MONEY_DEFAULT_KEYWORDS:
        add(q)
    for _keys, queries in MONEY_VISUAL_KEYWORDS:
        for q in queries:
            add(q)
    lim = max(1, int(limit or KEYWORD_COUNT))
    return out[:lim]


def _hay(rec):
    return " ".join(str((rec or {}).get(k) or "") for k in ("title", "tags", "description")).lower()


def _bad_scene(rec):
    """v2.3.91 — 서류 창고·물류 선반 같은 오매칭 사진(생활경제와 무관)인가.

    v2.3.92 — 실패 컷 완전 차단으로 넓힘: 공구(드릴·드라이버…) · 고층 금융 빌딩(ECB·스카이라인…) ·
    낚시 · 영어 인포그래픽 글자 카드(Why/Who/What/When) · korean/asian 표시가 없는 사람·상담·대화 장면.
    """
    hay = _hay(rec)
    if not hay.strip():
        return False
    for w in _BAD_SCENE_WORDS + _BAD_TOOL_WORDS + _BAD_BUILDING_WORDS + _BAD_FISHING_WORDS \
            + _BAD_INFO_CARD_WORDS:
        if w in hay:
            return True
    toks = set(re.findall(r"[a-z]+", hay))
    if toks & _BAD_TOOL_TOKENS:
        return True
    if {"why", "who", "what", "when"} <= toks:
        return True
    if _people_scene(rec) and not _asian_tagged(rec):
        return True
    return False


def _people_scene(rec):
    """v2.3.92 — 사람(의사·환자·상담·부부·회의…)이 나오는 사진인가(제목·태그 기준)."""
    toks = set(re.findall(r"[a-z]+", _hay(rec)))
    return bool(toks & _PEOPLE_TOKENS)


def _asian_tagged(rec):
    """v2.3.92 — 제목·태그에 korean/asian 표시가 있는 사진인가."""
    toks = set(re.findall(r"[a-z]+", _hay(rec)))
    return bool(toks & _ASIAN_TOKENS)


def _cand_bad(rec, keyword=""):
    """풀에 넣으면 안 되는 후보인가 — 얼굴 클로즈업·로고/도해·워터마크성 제목·서류 창고."""
    hay = _hay(rec)
    if not hay.strip():
        return False
    if any(w in hay for w in _BAD_FACE_WORDS):
        return True
    if any(w in hay for w in _BAD_TITLE_WORDS):
        return True
    if _bad_scene(rec):
        return True
    return False


def _dhash(path):
    return ledger_mod.file_dhash(path)


def collect_pool(keywords, settings=None, out_dir="", searcher=None, downloader=None,
                 skip_ids=None, skip_urls=None, ledger=None, per_keyword=PER_KEYWORD,
                 target=POOL_TARGET, max_photos=POOL_MAX, log=None, should_stop=None,
                 min_luma=58.0, exercise_ok=False, pages=1, name_prefix="pool"):
    """키워드 10~15개 → 실사 사진 30~50장을 내려받아 목록으로 돌려준다.

    반환: {"photos": [rec...], "keywords": [...], "stats": {...}}
      rec: path, url, id, title, creator, license, source, page, query, tags, width, height, brightness

    v2.3.92 — pages(검색 페이지 수 · 기본 1) · name_prefix(파일 이름 앞글자).
      같은 폴더로 2차·3차 수집을 이어 붙일 때 파일 이름이 겹쳐 앞 사진을 덮어쓰던 결함
      (2027-01-02 외래진료 편: 같은 사진 2컷 중복)을 막는다.
    """
    try:
        pages = max(1, int(pages or 1))
    except Exception:
        pages = 1
    prefix = re.sub(r"[^a-zA-Z0-9_]+", "", str(name_prefix or "pool")) or "pool"

    def _search(q, st, limit, pg):
        if pg <= 1:
            try:
                return list(searcher(q, st, limit) or [])
            except TypeError:
                return list(searcher(q, st) or [])
        try:
            return list(searcher(q, st, limit, page=pg) or [])
        except TypeError:
            return []
        except Exception:
            return []
    from . import health as health_mod

    def _log(msg):
        if log:
            try:
                log(msg)
            except Exception:
                pass

    s = settings or {}
    out_dir = out_dir or ""
    if out_dir:
        try:
            os.makedirs(out_dir, exist_ok=True)
        except Exception:
            pass
    else:
        import tempfile
        out_dir = tempfile.mkdtemp(prefix="hm_pool_")
    searcher = searcher or (lambda q, st, limit=SEARCH_LIMIT: health_mod.search_photos_multi(
        q, st, limit=limit))
    downloader = downloader or (lambda url, dest: health_mod.download_photo(url, dest))
    led = ledger if isinstance(ledger, dict) else {"ids": set(), "urls": set(), "sha1s": set(), "dhashes": set()}
    used_ids = set(str(x) for x in (skip_ids or []) if str(x or "").strip()) | set(led.get("ids") or ())
    used_urls = set(ledger_mod.norm_url(u) for u in (skip_urls or []) if str(u or "").strip())
    used_urls |= set(ledger_mod.norm_url(u) for u in (led.get("urls") or ()))
    used_sha = set(str(x) for x in (led.get("sha1s") or ()))
    used_dh = list(led.get("dhashes") or ())
    photos = []
    stats = {"keywords": 0, "searched": 0, "candidates": 0, "downloaded": 0, "accepted": 0,
             "rejected": {"offtopic": 0, "used": 0, "bad": 0, "download": 0, "dark": 0,
                          "duplicate": 0, "similar": 0}, "perKeyword": {}}
    kws = [str(k or "").strip() for k in (keywords or []) if str(k or "").strip()]
    per_kw = max(1, int(per_keyword or PER_KEYWORD))
    tgt = max(1, int(target or POOL_TARGET))
    cap = max(tgt, int(max_photos or POOL_MAX))
    for q in kws:
        if len(photos) >= min(cap, tgt):
            break
        if should_stop and should_stop():
            break
        stats["keywords"] += 1
        got_kw = 0
        all_cands = []
        for _pg in range(1, pages + 1):
            try:
                _cc = _search(q, s, SEARCH_LIMIT, _pg)
            except Exception as ex:
                _log("시각 키워드 검색 실패(%s): %s" % (q, str(ex)[:80]))
                _cc = []
            stats["searched"] += 1
            if not _cc:
                break
            all_cands.extend(_cc)
        for cand in all_cands:
            if got_kw >= per_kw or len(photos) >= min(cap, tgt):
                break
            if not isinstance(cand, dict):
                continue
            stats["candidates"] += 1
            u = str(cand.get("url") or "")
            nu = ledger_mod.norm_url(u)
            cid = str(cand.get("id") or "").strip()
            if not u or nu in used_urls or (cid and cid in used_ids):
                stats["rejected"]["used"] += 1
                continue
            if not health_mod._photo_ok(cand, q):
                stats["rejected"]["bad"] += 1
                continue
            if health_mod._is_offtopic(cand, q):
                stats["rejected"]["offtopic"] += 1
                continue
            if health_mod._topic_penalty(cand, q, exercise_ok=bool(exercise_ok)) >= 3:
                stats["rejected"]["offtopic"] += 1
                continue
            if _cand_bad(cand, q):
                stats["rejected"]["bad"] += 1
                continue
            dest = os.path.join(out_dir, "%s_%02d_%02d.jpg" % (prefix, stats["keywords"], got_kw + 1))
            try:
                downloader(u, dest)
            except Exception:
                stats["rejected"]["download"] += 1
                continue
            stats["downloaded"] += 1
            try:
                from . import pixabay as _pb
                lv = _pb.image_luma(dest)
            except Exception:
                lv = None
            if lv is not None and float(lv) < float(min_luma):
                stats["rejected"]["dark"] += 1
                try:
                    os.remove(dest)
                except Exception:
                    pass
                continue
            sha = ledger_mod.file_sha1(dest)
            dh = _dhash(dest)
            if sha and sha in used_sha:
                stats["rejected"]["duplicate"] += 1
                try:
                    os.remove(dest)
                except Exception:
                    pass
                continue
            if dh and ledger_mod.is_similar_key(dh, {"dhashes": used_dh}):
                stats["rejected"]["similar"] += 1
                try:
                    os.remove(dest)
                except Exception:
                    pass
                continue
            rec = {"path": dest, "url": u, "id": cid, "title": str(cand.get("title") or ""),
                   "creator": str(cand.get("creator") or ""), "license": str(cand.get("license") or ""),
                   "source": str(cand.get("source") or ""), "page": str(cand.get("page") or ""),
                   "tags": str(cand.get("tags") or ""), "description": str(cand.get("description") or ""),
                   "query": q, "keyword": q, "width": int(cand.get("width") or 0),
                   "height": int(cand.get("height") or 0),
                   "brightness": lv, "sha1": sha, "dhash": dh}
            photos.append(rec)
            got_kw += 1
            stats["accepted"] += 1
            used_urls.add(nu)
            if cid:
                used_ids.add(cid)
            if sha:
                used_sha.add(sha)
            if dh:
                used_dh.append(dh)
        stats["perKeyword"][q] = got_kw
    stats["total"] = len(photos)
    stats["keywords"] = len(kws)
    return {"photos": photos, "keywords": kws, "stats": stats}


def pool_line(res):
    st = (res or {}).get("stats") or {}
    photos = (res or {}).get("photos") or []
    kw = int(st.get("keywords") or len((res or {}).get("keywords") or []))
    src = {}
    for p in photos:
        k = str(p.get("source") or "?")
        src[k] = int(src.get(k) or 0) + 1
    src_s = " · ".join("%s %d" % (k, v) for k, v in sorted(src.items(), key=lambda x: -x[1]))
    return ("실사 풀 %d장 (키워드 %d개 · 검색 %d회 · 후보 %d · 다운로드 %d%s · 거절: 사용 %d · 어둡 %d · 중복 %d · 유사 %d · 무관 %d · 불량 %d)"
            % (len(photos), kw, int(st.get("searched") or 0), int(st.get("candidates") or 0),
               int(st.get("downloaded") or 0), (" · " + src_s) if src_s else "",
               int((st.get("rejected") or {}).get("used") or 0),
               int((st.get("rejected") or {}).get("dark") or 0),
               int((st.get("rejected") or {}).get("duplicate") or 0),
               int((st.get("rejected") or {}).get("similar") or 0),
               int((st.get("rejected") or {}).get("offtopic") or 0),
               int((st.get("rejected") or {}).get("bad") or 0)))


# ------------------------------------------------------------------ v2.3.91 썸네일 배경 (주제 일치)
def strong_keywords(topic="", texts=()):
    """주제·대본에 실제로 걸린 시각 키워드만(기본 15개 채움 키워드 제외)."""
    blob = " ".join([str(topic or "")] + [str(t or "") for t in (texts or ())])
    out = []
    for keys, queries in MONEY_VISUAL_KEYWORDS:
        if any(k and k in blob for k in keys):
            for q in queries:
                q = asian_query(re.sub(r"\s+", " ", str(q or "")).strip().lower())
                if q and q not in out:
                    out.append(q)
    return out


def pick_thumbnail_photo(raw, title="", topic="", log=None):
    """v2.3.91 — 머니체크 TV 썸네일 배경 1장: 주제와 맞는 실사 사진을 고르고 서류 창고·물류 선반은 뺀다.

    2027-01-02 — v2.3.90 은 썸네일 배경을 화면 점수(선명도·가로형)만으로 골라, 실사 풀에 섞인
    '서류 창고/물류 선반' 사진이 배경이 됐고 자체 검수가 주제 오매칭으로 업로드를 막았다.
    · 서류 창고·보관 선반(_BAD_SCENE_WORDS) 사진은 후보에서 뺀다
    · 이 편 주제에 걸린 시각 키워드(strong_keywords)의 사진을 우선(기본 키워드 사진 다음)
    · 해상도 800 미만·세로 사진은 뒤로, 앞 장면 사진을 살짝 더 선호한다
    v2.3.92 — **주제 일치 잠금**: 공구·고층 금융 빌딩·낚시·영어 인포그래픽·서양인 상담/부부 사진은
    후보에서 아예 빼고(_bad_scene), 이 편 주제 핵심 키워드(strong) 사진에 큰 점수를 준다.
    고르지 못하면 "" — 부르는 쪽이 기존 pick_background 로 넘어간다.
    """
    from . import thumbnail as thumb_mod
    raw = [r for r in (raw or []) if isinstance(r, dict)]
    if not raw:
        return ""
    blob = " ".join([str(title or ""), str(topic or "")])
    strong = strong_keywords(topic=blob)
    kws = episode_keywords(blob, [], limit=KEYWORD_COUNT * 3)
    best, best_s = "", -1.0
    for i, rec in enumerate(raw[:120]):
        path = str(rec.get("path") or "")
        if not path or not os.path.isfile(path):
            continue
        hay = {"title": rec.get("title") or "", "tags": rec.get("tags") or "",
               "description": rec.get("description") or ""}
        if _bad_scene(hay):
            continue
        q = asian_query(str(rec.get("query") or rec.get("keyword") or "").strip().lower())
        if not q:
            q = asian_query(str(rec.get("title") or "").strip().lower())
        s = 1.0
        if q in strong:
            s += 4.0                    # v2.3.92 — 이 편 주제 핵심 키워드 사진을 확실히 우선
        elif q in MONEY_DEFAULT_KEYWORDS:
            s += 0.8
        elif q in kws:
            s += 0.3
        else:
            s -= 2.0                    # 주제와 무관한 키워드 사진은 썸네일 배경으로 쓰지 않는다
        w, h, sharp = thumb_mod.image_stats(path)
        if w and w < 800:
            continue
        if w and h:
            s *= 1.6 if w > h else 0.7
            s *= 1.0 + min(0.45, sharp / 60.0)
        s -= i * 0.01
        if s > best_s:
            best, best_s = path, s
    if log:
        try:
            log("머니체크 썸네일 배경: 주제 일치 실사 사진으로 골랐습니다 (%s)" % (best or "없음"))
        except Exception:
            pass
    return best if best_s >= 1.0 else ""
