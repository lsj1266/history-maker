# -*- coding: utf-8 -*-
"""v2.2.6 — e북(밀리의서재 등) 참고 자료로 대본 재창작.

성재님이 e북을 보다가 마음에 든 부분을 붙여넣거나 책 페이지를 캡처해 올리면,
· 텍스트/캡처에서 '역사적 사실'(사건·연도·인물·인과관계·수치)만 뽑아 구조화하고
· 공공 사료(우리역사넷·위키백과)와 합친 뒤
· 원문의 문장·표현·비유·구성을 절대 베끼지 않고 『달빛 역사관』 스타일의
  완전히 새로운 이야기꾼 대본으로 다시 쓰게 한다.

이 모듈이 맡는 것
  normalize_images()  : 화면에서 올린 캡처(base64)를 검사·정리 (1~10장)
  extract_facts()     : Gemini Vision(멀티모달)으로 사실만 구조화 (원문 복사 금지 지시)
  facts_text()        : 대본 프롬프트에 넣을 사실 블록
  topic_of()          : 주제를 비워 두었을 때 자료에서 주제명을 잡는다
  has_material()      : 참고 자료가 있는지
  REWRITE             : 대본 프롬프트에 붙는 '재창작·저작권 안전' 규칙

저작권 원칙(중요)
  참고 자료에서 가져오는 것은 사실뿐이다. 문장·비유·문단 구성은 새로 만든다.
  저작권법상 '아이디어/사실'은 보호 대상이 아니지만 '표현'은 보호된다.
  그래서 프롬프트에서도, 후처리에서도 원문 표현을 쓰지 않는다.
"""
import base64
import binascii
import re

MAX_IMAGES = 10
MAX_IMAGE_BYTES = 8 * 1024 * 1024          # 캡처 1장 최대 8MB
MAX_TOTAL_BYTES = 12 * 1024 * 1024         # 전체 12MB (Gemini inline 요청 20MB 한도 안쪽)
MAX_TEXT_CHARS = 20000                     # 붙여넣은 텍스트 상한

# Gemini가 받는 이미지 형식
ALLOWED_MIME = ("image/jpeg", "image/png", "image/webp", "image/heic", "image/heif")


class EbookError(ValueError):
    """참고 자료 형식 오류 — 화면에 그대로 보여 줄 수 있는 한국어 메시지."""


# ------------------------------------------------------------------ 재창작 규칙
REWRITE = """
[참고 자료 재창작 규칙 — 저작권 안전, 반드시 지킨다]
- 이 대본은 e북(책) 발췌·캡처를 '참고'했지만, 원문을 각색한 2차 저작물이 아니라 사실만 가지고 새로 쓴 창작 대본이다.
- 원문의 문장·표현·비유·수사·문단 구성·소제목·전개 순서를 절대 따라 쓰지 않는다. 한 문장도 옮겨 적지 않는다.
- 원문에만 있는 저자의 해석·감정·평가·추측은 쓰지 않는다. 확인된 사실과 공공 사료(우리역사넷·백과·공식 기록)의 팩트만 쓴다.
- 같은 사건을 다루더라도 도입 장면, 비유, 인물의 시점, 장면 순서는 이번 대본에서 처음부터 새로 설계한다.
- 책 제목·작가·출판사는 필요하면 '~라는 책이 다룬 사건'처럼 사실 확인 차원에서만 언급하고, 내용을 인용하지 않는다.
""".strip()


# ------------------------------------------------------------------ 이미지
def _b64decode(data):
    s = str(data or "")
    if s.startswith("data:"):
        s = s.split(",", 1)[-1]
    s = re.sub(r"\s+", "", s)
    if not s:
        raise EbookError("빈 이미지입니다.")
    try:
        raw = base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        try:
            raw = base64.b64decode(s + "=" * (-len(s) % 4))
        except Exception:
            raise EbookError("이미지 데이터를 읽지 못했습니다. 다시 올려 주세요.")
    if not raw:
        raise EbookError("빈 이미지입니다.")
    return raw


def sniff_mime(raw):
    """파일 앞머리로 실제 이미지 형식을 알아낸다 (확장자·라벨을 믿지 않는다)."""
    b = bytes(raw or b"")
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if len(b) > 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    if len(b) > 12 and b[4:8] in (b"ftyp",):
        brand = b[8:12].lower()
        if brand in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1"):
            return "image/heic"
    if b[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return ""


def normalize_images(items, log=None):
    """화면에서 온 캡처 목록을 [{name, mime, b64, bytes}]로 정리한다.

    items: ["data:image/png;base64,...", ...] 또는 [{"name":..,"data":..}, ...]
    형식이 아니면 EbookError (화면에 그대로 보여 줄 한국어 메시지).
    """
    if items is None:
        return []
    if isinstance(items, (str, dict)):
        items = [items]
    items = list(items)
    if len(items) > MAX_IMAGES:
        raise EbookError("캡처는 한 번에 %d장까지 올릴 수 있습니다. (지금 %d장)" % (MAX_IMAGES, len(items)))
    out = []
    total = 0
    for i, it in enumerate(items):
        if isinstance(it, dict):
            data = it.get("data") or it.get("dataUrl") or it.get("b64") or it.get("url") or ""
            name = str(it.get("name") or "캡처%d" % (i + 1))[:80]
            hint = str(it.get("mime") or it.get("type") or "")
        else:
            data = it
            name = "캡처%d" % (i + 1)
            hint = ""
        raw = _b64decode(data)
        if len(raw) > MAX_IMAGE_BYTES:
            raise EbookError("%s 이(가) 너무 큽니다. 캡처 1장은 %dMB까지입니다."
                             % (name, MAX_IMAGE_BYTES // (1024 * 1024)))
        mime = sniff_mime(raw)
        if not mime and hint in ALLOWED_MIME:
            mime = hint
        if mime == "image/gif":
            raise EbookError("%s 은(는) GIF라서 읽을 수 없습니다. 캡처(PNG·JPG)로 올려 주세요." % name)
        if mime not in ALLOWED_MIME:
            raise EbookError("%s 은(는) 이미지가 아닙니다. 책 페이지 캡처(PNG·JPG)만 올려 주세요." % name)
        total += len(raw)
        if total > MAX_TOTAL_BYTES:
            raise EbookError("캡처 전체 용량이 너무 큽니다. %d장 이하로 나눠서 올려 주세요." % MAX_IMAGES)
        out.append({"name": name, "mime": mime,
                    "b64": base64.b64encode(raw).decode("ascii"), "bytes": len(raw)})
    return out


def has_material(ref):
    """참고 자료가 한 개라도 있는가."""
    ref = ref or {}
    return bool(str(ref.get("text") or "").strip()) or bool(ref.get("images"))


# ------------------------------------------------------------------ 사실 추출
EXTRACT_PROMPT = """당신은 한국사 다큐멘터리 제작팀의 자료 정리 담당입니다.
아래 참고 자료(e북 발췌 텍스트와 책 페이지 캡처)에서 이번 영상에 쓸 **역사적 사실만** 뽑아 정리합니다.

[반드시 지킬 것 — 저작권]
- 원문 문장을 그대로 옮겨 적지 않는다. 인용하지 않는다. 한 문장도 베끼지 않는다.
- 원문의 독특한 비유·수사·문단 구성·소제목을 따라 하지 않는다.
- 사건·연도·인물·장소·원인과 결과·숫자 같은 '사실'만 짧은 메모로 적는다.
- 저자의 해석·감정·평가·추측은 버린다. 확인되지 않은 내용은 사실로 적지 않는다.
- 캡처 이미지에서도 글자를 그대로 옮기지 말고, 무엇이 일어났는지만 정리한다.
- 자료에 없는 내용을 지어내지 않는다. 비어 있으면 빈 배열로 둔다.

[참고 자료]
%s
%s
[출력] 설명·인사·코드블록 없이 JSON 하나만.
{"topic": "자료가 다루는 사건·인물을 담은 한국어 제목 (20자 이내)",
 "era": "시대 (예: 조선 전기 · 일제강점기 · 1990년대)",
 "facts": ["연도·인물·사건·수치가 들어간 사실 메모 (각 45자 이내, 6~14개)"],
 "timeline": [{"when": "연도 또는 시기", "what": "그때 일어난 일 (25자 이내)"}],
 "people": ["인물 이름과 역할 (40자 이내, 2~6명)"],
 "conflict": "누가 무엇을 두고 부딪혔는지 한 줄",
 "turning_point": "상황이 뒤집힌 지점 한 줄",
 "search_keys": ["우리역사넷·백과에서 다시 찾을 검색어 2~4개"]}
"""


def _clean_list(v, limit=20, each=90):
    out = []
    for x in (v if isinstance(v, (list, tuple)) else []):
        s = re.sub(r"\s+", " ", str(x or "")).strip()
        if s and s not in out:
            out.append(s[:each])
        if len(out) >= limit:
            break
    return out


def normalize_struct(d):
    """Gemini가 돌려준 JSON을 화면·프롬프트가 견디는 모양으로 정리한다."""
    d = d if isinstance(d, dict) else {}
    timeline = []
    for it in (d.get("timeline") or [])[:20]:
        if isinstance(it, dict):
            when = re.sub(r"\s+", " ", str(it.get("when") or it.get("year") or "")).strip()[:40]
            what = re.sub(r"\s+", " ", str(it.get("what") or it.get("event") or "")).strip()[:90]
        else:
            when, what = "", str(it or "").strip()[:90]
        if when or what:
            timeline.append({"when": when, "what": what})
    return {
        "topic": re.sub(r"\s+", " ", str(d.get("topic") or d.get("title") or "")).strip()[:60],
        "era": re.sub(r"\s+", " ", str(d.get("era") or d.get("period") or "")).strip()[:60],
        "facts": _clean_list(d.get("facts")),
        "timeline": timeline,
        "people": _clean_list(d.get("people"), 8, 60),
        "conflict": re.sub(r"\s+", " ", str(d.get("conflict") or "")).strip()[:160],
        "turning_point": re.sub(r"\s+", " ", str(d.get("turning_point") or "")).strip()[:160],
        "search_keys": _clean_list(d.get("search_keys") or d.get("keys"), 4, 30),
    }


def _ask(g, prompt, images=None, max_tokens=2000, temperature=0.2, json_mode=True):
    """텍스트만/이미지 함께 Gemini에 묻는다. 이미지를 못 보내는 객체면 텍스트로 대신한다."""
    if images:
        fn = getattr(g, "generate_with_images", None)
        if callable(fn):
            return fn(prompt, images, max_tokens=max_tokens, temperature=temperature,
                      json_mode=json_mode)
    return g.generate(prompt, max_tokens=max_tokens, temperature=temperature, json_mode=json_mode)


def extract_facts(g, text="", images=None, keyword="", log=print):
    """참고 자료 → 사실 구조체. 실패해도 예외를 올리지 않고 빈 구조체를 돌려준다."""
    from . import jsonfix

    text = str(text or "").strip()[:MAX_TEXT_CHARS]
    images = list(images or [])
    if not text and not images:
        return normalize_struct({})
    text_block = "[붙여넣은 텍스트]\n" + text if text else "[붙여넣은 텍스트] (없음)"
    img_block = ("[책 페이지 캡처] 이미지 %d장이 함께 첨부되어 있다. 글자를 그대로 옮기지 말고 "
                 "사건·인물·연도·인과만 정리한다." % len(images)) if images else "[책 페이지 캡처] (없음)"
    if keyword:
        text_block += "\n[사용자가 적은 주제] " + str(keyword)[:80]
    prompt = EXTRACT_PROMPT % (text_block, img_block + "\n")
    try:
        raw = _ask(g, prompt, images=images or None)
        d = jsonfix.loads_loose(raw)
    except Exception as ex:
        if log:
            log("참고 자료에서 사실을 뽑지 못했습니다: %s" % str(ex)[:90])
        return normalize_struct({"topic": keyword})
    st = normalize_struct(d)
    if log:
        log("참고 자료 분석: 사실 %d개 · 인물 %d명 · 연표 %d줄"
            % (len(st["facts"]), len(st["people"]), len(st["timeline"])))
        if not st["facts"] and not st["timeline"]:
            log("참고 자료에서 뽑을 사실이 적습니다 — 공공 사료 위주로 새로 씁니다")
    return st


def facts_text(st, budget=9000):
    """사실 구조체 → 대본 프롬프트에 넣을 블록. 원문 표현은 들어가지 않는다."""
    st = st or {}
    lines = ["[참고 자료에서 뽑아낸 역사적 사실 — 아래 사실만 가지고 새로 쓴다]",
             "- 원문의 문장·표현·비유는 쓰지 않는다. 사실만 쓴다."]
    if st.get("topic"):
        lines.append("주제: " + str(st["topic"]))
    if st.get("era"):
        lines.append("시대: " + str(st["era"]))
    if st.get("facts"):
        lines.append("사실:")
        lines += ["- " + f for f in st["facts"]]
    if st.get("timeline"):
        lines.append("연표:")
        for it in st["timeline"]:
            lines.append("- %s — %s" % (it.get("when") or "?", it.get("what") or ""))
    if st.get("people"):
        lines.append("인물: " + ", ".join(st["people"]))
    if st.get("conflict"):
        lines.append("갈등: " + str(st["conflict"]))
    if st.get("turning_point"):
        lines.append("전환점: " + str(st["turning_point"]))
    return "\n".join(lines)[:budget]


def topic_of(st, fallback=""):
    """자료에서 주제명을 잡는다 (사용자가 주제를 비웠을 때)."""
    st = st or {}
    for v in (st.get("topic"), (st.get("search_keys") or [""])[0], st.get("era")):
        s = str(v or "").strip()
        if s:
            return s[:60]
    return str(fallback or "").strip()[:60]
