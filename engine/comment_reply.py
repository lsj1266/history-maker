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
"""
import json
import os
import random
import re
import time

from . import util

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


def skip_reason(text):
    """악플·스팸·광고면 이유 문자열, 아니면 ''."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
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
                  log=None, max_replies=None):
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
