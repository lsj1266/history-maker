# -*- coding: utf-8 -*-
"""v2.3.57 — 💬 AI 자동 댓글 답글 (무료 Gemini 풀 · 0원).

성재님 2026-12-27 — `"AI 자동 댓글 답글 (무료 Gemini 0원 · 짧은 사람 말투 1~2줄 · 랜덤 지연 ·
악플/광고 스킵 · 켜기/끄기 스위치)"` · `"전부 기능에넣어"`.

· 댓글을 읽어(commentThreads.list) → 악플·스팸·광고는 답글 없이 건너뛴다.
· 무료 Gemini 키 풀(`settings["geminiKeys"]`)로만 1~2줄 사람 말투 답글을 쓴다(유료 키 사용 0 · 0원).
  실패하면 결정적 폴백 문장.
· 답글 사이 짧은 랜덤 지연(기본 12~45초 — 시험에서는 sleep/rng 주입).
· YouTube `youtube.force-ssl` 권한이 없으면 친절한 안내만 남기고 안전하게 건너뛴다(네트워크 호출 0).
· 스위치: 설정 `autoCommentReply`(기본 True) / 1회 최대 답글 `commentReplyMaxPerRun`(기본 3).
· 이미 답글 단 댓글은 `.comment_reply_state.json` 에 기억해 두 번 답하지 않는다.

v2.3.65 — 🙅 자기 채널 댓글·고정 댓글에는 절대 답글을 달지 않는다.
  성재님 2026-12-28 `rKXzPlhUKFo` 댓글 캡처 — `@algobomyeon_tv` 가 단 고정 댓글
  (`📌 저장용 5줄 체크표…`)에 우리 봇이 자기 자신에게 `"알차게 정리해 주셨네요!"` 라고 답했다.
  → `is_own_comment()` / `self_comment_reason()` 이 아래를 하나라도 만족하면 답글을 건너뛴다.
    ① `authorChannelId` == 우리 채널 ID (`UCDzu0AlMNMF4VlOR70bCafA` · 설정 channels youtube_channel_id)
    ② `authorChannelUrl` 이 우리 핸들(`/@algobomyeon_tv` · `/@moneycheck_tv`) 또는 채널 주소
    ③ `authorDisplayName` 이 우리 채널 이름·핸들(`알고보면 TV` · `@algobomyeon_tv` …)
    ④ `isChannelOwner` / `authorIsOwner` / `isPinned` / `pinned` 가 참
    ⑤ 본문이 고정 댓글 표식(`📌` · `저장용 5줄 체크표` · `뒷원리는 아래 관련 동영상`)으로 시작/포함
"""
import json
import os
import random
import re
import time

from . import util

# v2.3.65 — 우리 채널(자기 자신) 판별 상수
DEFAULT_OWN_CHANNEL_IDS = ("UCDzu0AlMNMF4VlOR70bCafA",)          # 1호 알고보면 TV
DEFAULT_OWN_HANDLES = ("@algobomyeon_tv", "@moneycheck_tv", "@algobomyeon", "@moneycheck")
DEFAULT_OWN_NAMES = ("알고보면 TV", "알고보면TV", "머니체크 TV", "머니체크TV", "알고보면 tv", "머니체크 tv")
OWN_CHANNEL_IDS = DEFAULT_OWN_CHANNEL_IDS
OWN_HANDLES = DEFAULT_OWN_HANDLES
OWN_NAMES = DEFAULT_OWN_NAMES
# 우리 채널이 쓰는 고정 댓글 표식 (helmand.PINNED_HEADER · shorts_funnel 문구)
OWN_PINNED_MARKERS = ("📌", "저장용 5줄 체크표", "뒷원리는 아래 관련 동영상")

ENABLED_KEY = "autoCommentReply"
MAX_PER_RUN_KEY = "commentReplyMaxPerRun"
DEFAULT_MAX_PER_RUN = 3
STATE_FILE = ".comment_reply_state.json"
MAX_REPLY_CHARS = 80
DELAY_LO, DELAY_HI = 12.0, 45.0

NEED_SCOPE_MSG = ("댓글 자동 답글 권한(youtube.force-ssl)이 없어 건너뜁니다 — "
                  "설정 ④에서 유튜브를 다시 연결하면 켜집니다.")

# 광고·스팸·홍보 낱말
AD_WORDS = ("카톡", "카카오톡", "텔레그램", "오픈채팅", "맞구독", "선팔", "맞팔", "홍보", "판매",
            "문의", "최저가", "무료체험", "선착순", "이벤트 참여", "대출상담", "카지노", "토토",
            "바카라", "성인", "구인", "알바 모집", "수익 보장", "리딩방", "부업")
# 악플·욕설
ABUSE_WORDS = ("시발", "씨발", "ㅅㅂ", "ㅆㅂ", "병신", "븅신", "개새끼", "꺼져", "닥쳐", "죽어라",
               "멍청이", "한심", "쓰레기", "혐오", "꼴보기", "좆", "지랄")
SPAM_PATTERNS = (
    re.compile(r"https?://", re.I),
    re.compile(r"www\.", re.I),
    re.compile(r"t\.me/", re.I),
    re.compile(r"\b0\d{1,2}[-)\s]?\d{3,4}[-)\s]?\d{4}\b"),
    re.compile(r"bit\.ly|youtu\.be/|\.kr/|\.com/", re.I),
)

_QUESTION_WORDS = ("?", "？", "까요", "나요", "인가요", "일까요", "을까요", "던가요", "는지", "인지")


def enabled(settings=None):
    """자동 댓글 답글 스위치 (기본 ON)."""
    s = settings if isinstance(settings, dict) else {}
    return bool(s.get(ENABLED_KEY, True))


def max_per_run(settings=None):
    s = settings if isinstance(settings, dict) else {}
    try:
        n = int(s.get(MAX_PER_RUN_KEY, DEFAULT_MAX_PER_RUN))
    except Exception:
        n = DEFAULT_MAX_PER_RUN
    return max(0, min(20, n))


def _norm_handle(v):
    s = str(v or "").strip().lower()
    s = re.sub(r"^https?://(?:www\.)?youtube\.com/?", "", s).strip("/")
    return s.lstrip("@")


def own_channel_ids(settings=None, channel=None):
    """우리 채널 ID 집합 — 기본값 + 설정 channels 프로필의 youtube_channel_id."""
    ids = set(str(x).strip() for x in DEFAULT_OWN_CHANNEL_IDS if str(x).strip())
    try:
        from . import channels as ch_mod
        s = settings if isinstance(settings, dict) else {}
        profs = list(s.get("channels") or []) if isinstance(s.get("channels"), list) else []
        for base in (ch_mod.ALGOBOMYEON, ch_mod.MONEY_TAX):
            profs.append(base)
        for p in profs:
            if isinstance(p, dict) and str(p.get("youtube_channel_id") or "").strip():
                ids.add(str(p.get("youtube_channel_id")).strip())
    except Exception:
        pass
    return ids


def own_handles(settings=None, channel=None):
    """우리 채널 핸들 집합 (소문자 · @ 없이)."""
    out = set(_norm_handle(x) for x in DEFAULT_OWN_HANDLES if _norm_handle(x))
    try:
        from . import channels as ch_mod
        s = settings if isinstance(settings, dict) else {}
        profs = list(s.get("channels") or []) if isinstance(s.get("channels"), list) else []
        for base in (ch_mod.ALGOBOMYEON, ch_mod.MONEY_TAX):
            profs.append(base)
        for p in profs:
            if isinstance(p, dict) and str(p.get("handle") or "").strip():
                h = _norm_handle(p.get("handle"))
                if h:
                    out.add(h)
    except Exception:
        pass
    return out


def own_names(settings=None, channel=None):
    """우리 채널 표시 이름 집합 (공백 제거 · 소문자)."""
    out = set(re.sub(r"\s+", "", x).lower() for x in DEFAULT_OWN_NAMES)
    try:
        from . import channels as ch_mod
        s = settings if isinstance(settings, dict) else {}
        profs = list(s.get("channels") or []) if isinstance(s.get("channels"), list) else []
        for base in (ch_mod.ALGOBOMYEON, ch_mod.MONEY_TAX):
            profs.append(base)
        for p in profs:
            if isinstance(p, dict) and str(p.get("name") or "").strip():
                out.add(re.sub(r"\s+", "", str(p.get("name"))).lower())
    except Exception:
        pass
    out.discard("")
    return out


def self_comment_reason(comment, settings=None, channel=None, own_ids=None, own_handles_=None,
                        own_names_=None):
    """우리 채널(자기 자신)이 쓴 댓글·고정 댓글이면 이유 문자열, 아니면 ''.

    comment: dict(list_comments 항목) 또는 댓글 본문 문자열.
    반환: 'own-channel' | 'own-pinned' | ''
    """
    txt = ""
    c = {}
    if isinstance(comment, dict):
        c = comment
        txt = str(c.get("text") or c.get("textOriginal") or c.get("textDisplay") or "").strip()
    else:
        txt = str(comment or "").strip()
    ids = set(str(x).strip() for x in (own_ids if own_ids is not None else own_channel_ids(settings, channel))
              if str(x).strip())
    hs = set(_norm_handle(x) for x in (own_handles_ if own_handles_ is not None else own_handles(settings, channel))
             if _norm_handle(x))
    ns = set(re.sub(r"\s+", "", str(x)).lower() for x in
             (own_names_ if own_names_ is not None else own_names(settings, channel)) if str(x).strip())
    # ① 채널 ID
    aid = c.get("authorChannelId")
    if isinstance(aid, dict):
        aid = aid.get("value") or ""
    if str(aid or "").strip() and str(aid).strip() in ids:
        return "own-channel"
    # ② 채널 주소(핸들/채널 ID)
    aurl = str(c.get("authorChannelUrl") or "").strip()
    if aurl:
        low = aurl.lower()
        for h in hs:
            if h and (("/@" + h) in low or low.endswith("/" + h)):
                return "own-channel"
        for i in ids:
            if i and (("/channel/" + i.lower()) in low):
                return "own-channel"
    # ③ 표시 이름
    aname = str(c.get("authorDisplayName") or c.get("authorName") or "").strip()
    if aname:
        key = re.sub(r"\s+", "", aname).lower()
        if key in ns or _norm_handle(aname) in hs:
            return "own-channel"
    # ④ 소유자·고정 표식
    for k in ("isChannelOwner", "authorIsOwner", "isOwner", "isPinned", "pinned", "ownerPinned"):
        if c.get(k) is True:
            return "own-pinned"
    # ⑤ 고정 댓글 본문 표식 (우리 채널이 쓰는 📌 저장용 체크표·쇼츠 유입 문구)
    t = re.sub(r"\s+", " ", txt)
    if t.startswith("📌") or any(m and m in t for m in OWN_PINNED_MARKERS):
        return "own-pinned"
    return ""


def is_own_comment(comment, settings=None, channel=None, own_ids=None, own_handles_=None,
                   own_names_=None):
    """우리 채널이 쓴 댓글·고정 댓글인가 (절대 답글 금지)."""
    return bool(self_comment_reason(comment, settings=settings, channel=channel, own_ids=own_ids,
                                    own_handles_=own_handles_, own_names_=own_names_))


def skip_reason(text):
    """악플·스팸·광고면 이유 문자열, 아니면 ''."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    # v2.3.65 — 고정 댓글 표식(📌 · 저장용 5줄 체크표 …)은 절대 답글하지 않는다
    if t.startswith("📌") or any(m and m in t for m in OWN_PINNED_MARKERS):
        return "own-pinned"
    if len(t) < 2:
        return "too-short"
    low = t.lower()
    for w in ABUSE_WORDS:
        if w in t or w in low:
            return "abuse"
    for w in AD_WORDS:
        if w in t or w in low:
            return "ad"
    for rx in SPAM_PATTERNS:
        if rx.search(t):
            return "ad"
    # 같은 글자 반복 도배 (ㅋㅋㅋㅋ 제외 — 길이만 보고 판단)
    if len(t) >= 30 and len(set(t)) <= 4:
        return "spam"
    return ""


def is_spam_or_abuse(text):
    return bool(skip_reason(text))


def is_question(text):
    t = str(text or "")
    return any(w in t for w in _QUESTION_WORDS)


def clean_reply(text, max_chars=MAX_REPLY_CHARS):
    """답글 다듬기 — 1~2줄 · 사람 말투 · 길이 제한."""
    t = str(text or "").strip()
    t = t.replace("**", "").strip('"\'“”‘’')
    t = re.sub(r"^(답글|댓글|응답|RE|Re)\s*[:：]\s*", "", t)
    t = re.sub(r"^\s*(AI|ai|인공지능)\s*[:：]\s*", "", t)
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in t.splitlines() if ln.strip()]
    out = "\n".join(lines[:2])
    if len(out) > int(max_chars):
        cut = out[:int(max_chars)]
        sp = cut.rfind(" ")
        if sp > int(max_chars) * 0.5:
            cut = cut[:sp]
        out = cut.rstrip(" ,.;:") + "…"
    return out


def fallback_reply(comment="", title=""):
    """무료 AI 실패 시 결정적 0원 답글."""
    if is_question(comment):
        return "좋은 질문이에요! 영상에서 다룬 부분을 한 번 더 보시면 답이 보일 거예요."
    return "댓글 고마워요! 다음 영상에도 도움 되는 내용으로 찾아올게요."


def build_prompt(comment, title=""):
    return (
        "너는 유튜브 채널 주인이 시청자 댓글에 짧게 답한다. 아래 댓글에 1~2줄, 40자 이내의 "
        "다정하고 자연스러운 사람 말투로만 답한다.\n"
        "- 인사·기호·이모지 남발 금지. 'AI'·'인공지능'·'챗봇' 언급 금지\n"
        "- 댓글 내용과 영상 주제에만 답한다. 모르는 것은 모른다고 한다\n"
        "- 광고·외부 링크·금전 요구 금지. 답글 본문만 출력한다\n"
        "[영상 제목] %s\n[시청자 댓글] %s\n[답글]"
        % (str(title or "")[:80], str(comment or "")[:300])
    )


def _free_gemini(settings, log=None):
    """무료 Gemini 키 풀만 사용 (유료 키 절대 안 씀 · 0원)."""
    keys = [k.strip() for k in ((settings or {}).get("geminiKeys") or []) if k and k.strip()]
    if not keys:
        return None
    from . import script as script_mod
    return script_mod.Gemini(keys, log=log or (lambda *_: None))


def random_delay(rng=None, lo=DELAY_LO, hi=DELAY_HI):
    r = rng or random
    return round(float(r.uniform(float(lo), float(hi))), 1)


def draft_reply(comment, title="", settings=None, generator=None, log=None):
    """댓글 하나 → 답글 초안. 악플·광고는 skipped=True."""
    out = {"ok": False, "skipped": False, "reason": "", "text": "", "source": ""}
    if not enabled(settings):
        out.update(skipped=True, reason="자동 답글 OFF")
        return out
    why = skip_reason(comment)
    if why:
        out.update(skipped=True, reason=why)
        return out
    text = ""
    if generator is not None:
        try:
            text = str(generator(build_prompt(comment, title)) or "")
            out["source"] = "gemini"
        except Exception as ex:
            out["error"] = str(ex)[:120]
            text = ""
    else:
        try:
            g = _free_gemini(settings, log=log)
            if g is not None:
                r = g.generate(build_prompt(comment, title), max_tokens=160, temperature=0.9)
                text = str(r or "")
                out["source"] = "gemini"
        except Exception as ex:
            out["error"] = str(ex)[:120]
            text = ""
    text = clean_reply(text)
    if not text:
        text = fallback_reply(comment, title)
        out["source"] = "fallback"
    out.update(ok=True, text=text)
    return out


# ------------------------------------------------------------------ 상태 파일
def state_path(base=None):
    return os.path.join(base or util.BASE, STATE_FILE)


def load_state(path=None):
    d = util.read_json(path or state_path(), {})
    if not isinstance(d, dict):
        d = {}
    d.setdefault("replied", [])
    d.setdefault("seen", [])
    return d


def save_state(state, path=None):
    try:
        util.write_json(path or state_path(), state)
    except Exception:
        pass
    return state


# ------------------------------------------------------------------ 기본 YouTube 호출
def _default_fetcher(video_id, mode=None, channel=None, max_results=20):
    from . import youtube_upload as yt
    return yt.list_comments(video_id, max_results=max_results, mode=mode, channel=channel)


def _default_replier(video_id, comment_id, text, mode=None, channel=None):
    from . import youtube_upload as yt
    return yt.reply_comment(video_id, comment_id, text, mode=mode, channel=channel)


def process_video(video_id, title="", settings=None, mode=None, channel=None, fetcher=None,
                  replier=None, generator=None, rng=None, sleep=None, state_path_arg=None,
                  log=None, max_replies=None, own_ids=None, own_handles_=None):
    """한 영상의 새 댓글에 AI 자동 답글 → 요약 dict.

    fetcher(video_id) · replier(video_id, comment_id, text) · generator(prompt) · sleep(sec) ·
    rng 을 주입하면 네트워크·대기 없이 시험할 수 있다.
    """
    settings = settings if isinstance(settings, dict) else {}
    log = log or (lambda *_: None)
    out = {"ok": True, "videoId": str(video_id or ""), "skipped": False, "reason": "",
           "fetched": 0, "replied": 0, "skippedComments": 0, "errors": [],
           "replies": [], "delays": []}
    if not enabled(settings):
        out.update(skipped=True, reason="자동 답글 OFF")
        log("AI 자동 댓글 답글: 꺼져 있음 (%s=false)" % ENABLED_KEY)
        return out
    if not str(video_id or "").strip():
        out.update(ok=False, skipped=True, reason="영상 ID 없음")
        return out
    default_api = fetcher is None or replier is None
    if default_api:
        try:
            from . import youtube_upload as yt
            if not yt.can_comment(mode, channel=channel):
                out.update(skipped=True, reason=NEED_SCOPE_MSG)
                log("AI 자동 댓글 답글: " + NEED_SCOPE_MSG)
                return out
        except Exception:
            pass
    if fetcher is None:
        fetcher = lambda vid: _default_fetcher(vid, mode=mode, channel=channel)
    if replier is None:
        replier = lambda vid, cid, text: _default_replier(vid, cid, text, mode=mode, channel=channel)
    spath = state_path_arg or state_path()
    st = load_state(spath)
    seen = set(str(x) for x in (st.get("seen") or []))
    replied = set(str(x) for x in (st.get("replied") or []))
    try:
        comments = list(fetcher(video_id) or [])
    except Exception as ex:
        out.update(ok=False, errors=[str(ex)[:200]])
        log("AI 자동 댓글 답글: 댓글을 읽지 못했습니다 — %s" % str(ex)[:120])
        return out
    out["fetched"] = len(comments)
    cap = max_per_run(settings) if max_replies is None else max(0, int(max_replies))
    sl = sleep if sleep is not None else (lambda sec: time.sleep(sec))
    for c in comments:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or c.get("commentId") or "").strip()
        text = str(c.get("text") or c.get("textOriginal") or "").strip()
        if not cid or cid in replied:
            continue
        key = "%s:%s" % (video_id, cid)
        if key in seen:
            continue
        # v2.3.65 — 🙅 자기 채널(우리 채널 ID·핸들·이름) 댓글과 고정 댓글(📌 저장용…)에는 절대 답글 금지
        _self_why = self_comment_reason(c, settings=settings, channel=channel,
                                        own_ids=own_ids, own_handles_=own_handles_)
        if _self_why:
            out["skippedComments"] += 1
            out["skippedSelf"] = int(out.get("skippedSelf") or 0) + 1
            out.setdefault("selfSkipped", []).append({"commentId": cid, "reason": _self_why})
            seen.add(key)
            log("AI 자동 댓글 답글: 자기 채널·고정 댓글이라 건너뜀 (%s · %s)"
                % (cid, _self_why))
            continue
        d = draft_reply(text, title=title, settings=settings, generator=generator, log=log)
        if d.get("skipped"):
            out["skippedComments"] += 1
            seen.add(key)
            continue
        if not d.get("ok") or not d.get("text"):
            out["skippedComments"] += 1
            continue
        if out["replied"] >= cap:
            break
        delay = random_delay(rng)
        out["delays"].append(delay)
        try:
            sl(delay)
            rep = replier(video_id, cid, d["text"])
            out["replies"].append({"commentId": cid, "text": d["text"], "source": d.get("source"),
                                   "result": rep if isinstance(rep, dict) else {"ok": True}})
            out["replied"] += 1
            replied.add(cid)
            seen.add(key)
        except Exception as ex:
            out["errors"].append(str(ex)[:160])
            log("AI 자동 댓글 답글 실패 (%s): %s" % (cid, str(ex)[:100]))
    st["seen"] = list(seen)[-500:]
    st["replied"] = list(replied)[-500:]
    st["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    save_state(st, spath)
    if out["replied"]:
        log("AI 자동 댓글 답글: %d개 답글 (건너뜀 %d · 읽음 %d · 0원 무료 Gemini)"
            % (out["replied"], out["skippedComments"], out["fetched"]))
    elif out["fetched"]:
        log("AI 자동 댓글 답글: 새로 답할 댓글 0개 (읽음 %d · 건너뜀 %d)"
            % (out["fetched"], out["skippedComments"]))
    return out


def responded_seen(state, seen, video_id, comment_id):
    """이미 본 댓글 키 집합 (영상별 키 포함)."""
    key = "%s:%s" % (video_id, comment_id)
    if key in seen:
        return {key}
    return set()
