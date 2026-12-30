# -*- coding: utf-8 -*-
"""v2.1 완전 자동 모드 — 주제 자동 선정 → 연속 제작 큐 → 유튜브 업로드/예약 발행.

여기에는 UI·서버와 분리해 시험할 수 있는 순수 로직만 둔다.
 · plan_batch / schedule_slots : 편수·예약 시각 계산
 · pick_topics                : 이미 만든 주제를 피해 새 주제 고르기
 · upload_payload             : 유튜브 제목·설명·태그·쇼츠 문구 만들기
 · upload_episode             : 본편 + 유입용 세로 쇼츠 업로드(모의 업로더 주입 가능)
"""
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone

from . import channels as channels_mod
from . import script as script_mod
from . import sources as sources_mod
from . import story as story_mod
from . import topics as topics_mod
from . import util

ACTIONS = ("local", "unlisted", "scheduled", "golden", "public")
INTERVALS = (1, 2, 3)
COUNTS = (1, 3, 5)
HISTORY_FILE = "제작이력.json"
KST = timezone(timedelta(hours=9))

ACTION_LABEL = {"local": "내 PC에만 저장", "unlisted": "유튜브 일부공개 업로드",
                "scheduled": "유튜브 예약 발행",
                "golden": "황금 시간대 자동 예약 (평일 7:30·18:30 / 주말 9:30)",
                "public": "유튜브 즉시 공개 업로드"}
INTERVAL_LABEL = {1: "매일", 2: "2일마다", 3: "3일마다"}

# 황금 시간대 (KST) — 시청자가 가장 많이 보는 시간
GOLDEN_WEEKDAY = ((7, 30), (18, 30))
GOLDEN_WEEKEND = ((9, 30),)
# v2.3.57 — ⑧ 황금 시간대 자동 예약 공개 옵션 (새벽 완성 → 18:30~20:00 저녁 공개)
GOLDEN_PUBLISH_SETTING = "goldenPublishAuto"
GOLDEN_EVENING = ((18, 30), (20, 0))
SHORTS_END_LINE = "뒷원리는 아래 관련 동영상"
# v2.3.74 — 쇼츠 마지막 2.5초 엔딩 훅 내레이션 1줄
SHORTS_HOOK_LINE = "진짜 이유는 아래 본편에서"

AI_NOTICE = ("[안내] 본 영상 속 장면은 AI로 재현한 이미지·영상이며, "
             "기록·줄거리를 바탕으로 재구성한 해설 영상입니다.")


# ------------------------------------------------------------------ 기본값
def clamp_count(n):
    try:
        n = int(n)
    except Exception:
        n = 1
    return n if n in COUNTS else 1


def clamp_action(a):
    a = str(a or "").strip().lower()
    return a if a in ACTIONS else "local"


def clamp_interval(n):
    try:
        n = int(n)
    except Exception:
        n = 1
    return n if n in INTERVALS else 1


def clamp_hour(h):
    try:
        h = int(h)
    except Exception:
        h = 10
    return h if 0 <= h <= 23 else 10


def parse_date(v, today=None):
    """'YYYY-MM-DD' / 'YYYY.MM.DD' / date / datetime → date. 실패하면 내일."""
    today = today or datetime.now(KST).date()
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v or "").strip()
    m = re.match(r"^(\d{4})[-./년\s]+(\d{1,2})[-./월\s]+(\d{1,2})", s)
    if m:
        try:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except Exception:
            pass
    return today + timedelta(days=1)


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def schedule_slots(count, start_date=None, interval_days=1, hour=10, minute=0,
                   tz=KST, now=None):
    """예약 발행 시각 목록(ISO-8601). 지난 시각이면 간격만큼 뒤로 밀어 미래로 만든다."""
    count = clamp_count(count)
    days = clamp_interval(interval_days)
    hour = clamp_hour(hour)
    minute = int(minute) if 0 <= int(minute or 0) <= 59 else 0
    now = now or datetime.now(tz)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    d0 = parse_date(start_date, today=now.date())
    d = d0
    first = datetime(d.year, d.month, d.day, hour, minute, 0, tzinfo=tz)
    guard = 0
    # 예약은 최소 15분 뒤여야 유튜브가 받아 준다
    while first <= now + timedelta(minutes=15) and guard < 4000:
        d = d + timedelta(days=days)
        first = datetime(d.year, d.month, d.day, hour, minute, 0, tzinfo=tz)
        guard += 1
    out = []
    for i in range(count):
        out.append(_iso(first + timedelta(days=days * i)))
    return out


def plan_batch(count=1, action="local", start_date=None, interval_days=1, hour=10,
               minute=0, tz=KST, now=None, pace=False):
    """{count, action, intervalDays, slots[]} — 큐 설계.

    v2.3.32 — pace=True(건강창고 비축 기본값)이면 예약 발행 간격을 페이스 기본값으로:
      본편 2일 간격 · 쇼츠 1일 간격(하루 1편). upload 는 기본 False(안전).
    """
    count = clamp_count(count)
    action = clamp_action(action)
    days = clamp_interval(interval_days)
    now = now or datetime.now(tz)
    if action == "scheduled" and pace:
        from . import pace as pace_mod
        ps = pace_mod.plan_slots(count, count, start_date, hour, now=now, tz=tz)
        return {"count": count, "action": action, "intervalDays": ps["mainIntervalDays"],
                "slots": ps["mains"], "hour": clamp_hour(hour), "minute": minute,
                "label": ACTION_LABEL[action], "intervalLabel": ps["mainIntervalLabel"],
                "shortsSlots": ps["shorts"], "shortsIntervalDays": ps["shortsIntervalDays"],
                "shortsIntervalLabel": ps["shortsIntervalLabel"], "pace": True,
                "upload": bool(ps.get("upload", False)), "paceLabel": ps["label"]}
    if action == "scheduled":
        slots = schedule_slots(count, start_date, days, hour, minute, tz=tz, now=now)
    elif action == "golden":
        slots = golden_slots(count, now=now)
    else:
        slots = [""] * count
    return {"count": count, "action": action, "intervalDays": days,
            "slots": slots, "hour": clamp_hour(hour), "minute": minute,
            "label": ACTION_LABEL[action],
            "intervalLabel": INTERVAL_LABEL[days] if action in ("scheduled", "golden") else ""}


def golden_hours(day):
    """그날의 황금 시간대 [(시, 분)] — 평일 07:30·18:30, 주말 09:30."""
    return GOLDEN_WEEKEND if day.weekday() >= 5 else GOLDEN_WEEKDAY


def next_golden(now=None, tz=KST, lead_minutes=15):
    """가장 가까운 다음 황금 시간대(예약은 최소 15분 뒤여야 유튜브가 받는다)."""
    now = now or datetime.now(tz)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    base = now + timedelta(minutes=lead_minutes)
    for i in range(0, 30):
        d = (base + timedelta(days=i)).date()
        for hh, mm in golden_hours(d):
            cand = datetime(d.year, d.month, d.day, hh, mm, 0, tzinfo=tz)
            if cand > base:
                return cand
    return base + timedelta(days=1)


def golden_slots(count=1, now=None, tz=KST):
    """앞으로 이어지는 황금 시간대 count개 (ISO-8601)."""
    count = max(1, int(count or 1))
    out, cur = [], next_golden(now, tz)
    for _ in range(count):
        out.append(_iso(cur))
        nxt = next_golden(cur + timedelta(minutes=1), tz, lead_minutes=0)
        cur = nxt
    return out


def is_golden(dt):
    return (int(dt.hour), int(dt.minute)) in golden_hours(dt.date())


def golden_publish_enabled(settings=None):
    """v2.3.57 — 황금 시간대 자동 예약 공개 옵션 (기본 ON)."""
    s = settings if isinstance(settings, dict) else None
    if s is None:
        try:
            s = util.load_settings()
        except Exception:
            s = {}
    return bool((s or {}).get(GOLDEN_PUBLISH_SETTING, True))


def golden_publish_slot(now=None, tz=KST, start=GOLDEN_EVENING[0], end=GOLDEN_EVENING[1],
                        lead_minutes=30):
    """새벽에 완성돼도 저녁 18:30~20:00 사이에 공개되도록 예약 시각(ISO-8601)을 계산한다.

    · 지금+lead 보다 오늘 18:30 이 늦으면 오늘 18:30
    · 이미 18:30~20:00 안이면 10분 단위 다음 시각(20:00 를 넘지 않게)
    · 20:00 를 넘었으면 내일 18:30
    """
    now = now or datetime.now(tz)
    if now.tzinfo is None:
        now = now.replace(tzinfo=tz)
    base = now + timedelta(minutes=max(0, int(lead_minutes or 0)))
    for day_i in range(0, 8):
        d = base.date() + timedelta(days=day_i)
        sdt = datetime(d.year, d.month, d.day, int(start[0]), int(start[1]), 0, tzinfo=tz)
        edt = datetime(d.year, d.month, d.day, int(end[0]), int(end[1]), 0, tzinfo=tz)
        if base <= sdt:
            return _iso(sdt)
        if sdt < base < edt:
            cand = base.replace(second=0, microsecond=0)
            rem = cand.minute % 10
            if rem:
                cand = cand + timedelta(minutes=10 - rem)
            if cand <= edt:
                return _iso(cand)
    return _iso(base + timedelta(days=1))


# ------------------------------------------------------------------ 제작 이력
def history_path(channel=None):
    """v2.3.41 — 채널별 제작·업로드 이력 파일 (1호는 기존 제작이력.json 그대로)."""
    fn = HISTORY_FILE
    if channel:
        try:
            prof = channels_mod.resolve(util.load_settings(), channel)
            fn = channels_mod.history_file_name(prof, HISTORY_FILE) or HISTORY_FILE
        except Exception:
            fn = HISTORY_FILE
    return os.path.join(util.BASE, fn)


def load_history(channel=None):
    d = util.read_json(history_path(channel), [])
    return d if isinstance(d, list) else []


def add_history(entry, channel=None):
    rows = load_history(channel)
    entry = dict(entry or {})
    entry.setdefault("created", time.strftime("%Y-%m-%d %H:%M:%S"))
    if channel:
        entry.setdefault("channelId", channel)
    rows.append(entry)
    util.write_json(history_path(channel), rows[-500:])
    return entry


def history_titles(channel=None):
    return [str(r.get("title") or "") for r in load_history(channel) if str(r.get("title") or "").strip()]


def normalize_title(t):
    """중복 비교용 — 공백·문장부호·대소문자 제거."""
    return re.sub(r"[\s\W_]+", "", str(t or "")).lower()


def dedupe_titles(items, exclude=None):
    seen = {normalize_title(x) for x in (exclude or []) if normalize_title(x)}
    out = []
    for it in items or []:
        title = str((it.get("title") if isinstance(it, dict) else it) or "").strip()
        key = normalize_title(title)
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(it if isinstance(it, dict) else {"title": title, "hook": ""})
    return out


def pick_topics(count, exclude=None, keys=(), log=print, curated=None, category=None):
    """이미 만든 주제·이번 묶음에서 고른 주제를 뺀 새 주제 count개.

    category를 주면 그 분야에서만, 비우면 덜 다룬 분야부터 돌려 고른다.
    """
    count = max(1, int(count or 1))
    exclude = [str(x) for x in (exclude or []) if str(x or "").strip()]
    # 최근에 추천했거나 만들다 실패한 주제도 다시 고르지 않는다 (.history_topics)
    for t in topics_mod.topic_memory_titles(60):
        if t not in exclude:
            exclude.append(t)
    category = str(category or "").strip()
    if category and not topics_mod.is_category(category):
        category = ""
    got = []
    # 1) 무료 Gemini 추천 (실패하면 내장 목록으로 알아서 넘어간다)
    try:
        cand = script_mod.suggest_topics(list(keys or []), max(count * 2, count),
                                         exclude=exclude, log=log,
                                         category=category or None) or []
        cand = [dict(c, keys=(c.get("keys") or sources_mod.split_keywords(c.get("title", ""), 4)))
                for c in cand if isinstance(c, dict)]
        got = dedupe_titles(cand, exclude)[:count]
    except Exception as ex:
        if log:
            log("AI 주제 추천 실패 → 내장 주제에서 고릅니다 (%s)" % str(ex)[:90])
        got = []
    # 2) 내장 목록에서 보충
    if len(got) < count:
        if curated is not None:
            pool = curated
        elif category:
            pool = topics_mod.pool(category)
        else:
            pool = topics_mod.ordered_pool(exclude)
        used = exclude + [g["title"] for g in got]
        for it in dedupe_titles(pool, used):
            got.append({"title": it["title"], "hook": it.get("hook", ""),
                        "keys": sources_mod.split_keywords(it["title"], 4)})
            if len(got) >= count:
                break
    # 3) 그래도 모자라면 번호를 붙여 채운다
    base_pool = curated if curated is not None else (topics_mod.pool(category) or script_mod.CURATED_TOPICS)
    while len(got) < count:
        base = base_pool[(len(got) + len(exclude)) % len(base_pool)]
        got.append({"title": "%s 2부" % base["title"], "hook": base.get("hook", ""),
                    "keys": sources_mod.split_keywords(base["title"], 4)})
    return got[:count]


# ------------------------------------------------------------------ 유튜브 메타
def _clip_tags(tags, limit=460):
    out, used = [], 0
    for t in tags:
        t = str(t or "").strip().lstrip("#").strip()
        if not t or t in out:
            continue
        if used + len(t) + 1 > limit:
            break
        out.append(t)
        used += len(t) + 1
    return out[:30]


def upload_payload(result, mode=None):
    """job.result → 유튜브 업로드에 쓸 제목·설명·태그·파일 경로."""
    result = result or {}
    mode = story_mod.normalize_mode(mode or result.get("mode"))
    folder = result.get("folder") or ""
    titles = [str(t).strip() for t in (result.get("titles") or []) if str(t or "").strip()]
    title = (titles[0] if titles else str(result.get("title") or "역사 다큐")).strip()
    title = topics_mod.guard_title(title, 100, fallback="역사 다큐")
    hashtags = [str(h).strip() for h in (result.get("hashtags") or []) if str(h or "").strip()][:5]
    desc = str(result.get("description") or "").strip()
    _chn = str(result.get("channelName") or "").strip() or None
    _preset = str(result.get("preset") or "")
    for notice in story_mod.notices(mode, channel=_chn, topic=str(result.get("title") or ""),
                                    preset=_preset):
        if notice not in desc:
            desc = (desc + "\n\n" + notice).strip()
    # v2.3.77 — 인생사연 라디오(senior)는 창작·각색 + AI 안내를 한 줄(SENIOR_NOTICE)로만 남긴다(중복 방지)
    if story_mod.is_story(mode) and story_mod.is_senior_preset(_preset):
        if story_mod.SENIOR_NOTICE not in desc:
            desc = (desc + "\n\n" + story_mod.SENIOR_NOTICE).strip()
    elif AI_NOTICE not in desc:
        desc = (desc + "\n\n" + AI_NOTICE).strip()
    if hashtags and not any(h in desc for h in hashtags):
        desc = (desc + "\n\n" + " ".join(hashtags)).strip()
    tags = _clip_tags(list(result.get("tags") or []) + [h.lstrip("#") for h in hashtags])
    video = result.get("video") or ""
    shorts = result.get("shorts") or ""
    if str(result.get("format") or "") == "how_it_works" and shorts and video == shorts:
        shorts = ""                     # v2.3.37 — 독립 원리·공학 쇼츠는 영상 하나만 한 번 올린다
    thumb = result.get("thumbnail") or ""
    return {
        "title": title,
        "description": desc[:4900],
        "tags": tags,
        "video_path": os.path.join(folder, video) if video else "",
        "shorts_path": os.path.join(folder, shorts) if shorts else "",
        "thumbnail_path": os.path.join(folder, thumb) if thumb else "",
        "shorts_title": (title + " #Shorts")[:100],
        "hashtags": hashtags,
        "mode": mode,
        "preset": result.get("preset", ""),
    }


def _save_comment_draft(folder, name, text):
    """v2.3.74 — 댓글 자동 등록 실패 시 초안을 폴더에 보존한다 → 경로(실패면 "")."""
    try:
        if not folder or not str(text or "").strip():
            return ""
        os.makedirs(folder, exist_ok=True)
        p = os.path.join(folder, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(str(text).strip() + "\n")
        return p
    except Exception:
        return ""


def shorts_description(payload, main_url, main_title=""):
    """유입용 쇼츠 설명 — 본편으로 사람을 보내는 안내를 맨 앞에 둔다 (v2.2.5).

    v2.3.57 — 쇼츠 마지막 멘트 고정("뒷원리는 아래 관련 동영상") + 본편 링크.
    v2.3.74 — 엔딩 훅 내레이션 1줄("진짜 이유는 아래 본편에서")을 앞쪽에 붙인다.
      첫 줄("본편에서 이어집니다")는 그대로 유지한다.
    """
    lines = ["본편에서 이어집니다"]
    if main_title:
        lines.append("▶ " + str(main_title).strip())
    lines.append(SHORTS_HOOK_LINE)
    lines.append(SHORTS_END_LINE)
    if main_url:
        lines.append("▶ 본편 전체 보기 " + main_url)
    if payload.get("hashtags"):
        lines.append("")
        lines.append(" ".join(payload["hashtags"][:4]))
    lines += ["", "#Shorts", "", AI_NOTICE]
    return "\n".join(lines).strip()[:4900]


def upload_episode(result, action="unlisted", publish_at=None, log=print, uploader=None,
                   token=None, commenter=None, comment=True, mode=None, shorts_publish_at=None,
                   settings=None):
    """본편 + 유입용 세로 쇼츠 업로드 (+ 긍정 첫 댓글 자동 게시, v2.3.0).

    uploader/commenter 주입으로 시험 가능. 댓글 권한이 없어도 업로드는 성공으로 남긴다.
    v2.3.57 — golden 액션이면 저녁 18:30~20:00 황금 시간대 예약 시각(기본 ON · goldenPublishAuto).
    """
    if uploader is None:
        from . import youtube_upload
        uploader = youtube_upload.upload_video
    mode = story_mod.normalize_mode(mode or result.get("mode"))
    action = clamp_action(action)
    if action == "local":
        return {"status": "skipped", "reason": "로컬 저장만 선택됨"}
    p = upload_payload(result, mode=mode)
    if not p["video_path"] or not os.path.isfile(p["video_path"]):
        raise RuntimeError("업로드할 본편 파일을 찾지 못했습니다: %s" % p["video_path"])
    privacy = "private" if action in ("scheduled", "golden") else (
        "public" if action == "public" else "unlisted")
    at = publish_at if action in ("scheduled", "golden") else None
    if action == "golden" and not at:
        # v2.3.57 — ⑧ 기본 ON: 새벽 완성 → 저녁 18:30~20:00 공개 예약
        try:
            _g_auto = golden_publish_enabled(settings)
        except Exception:
            _g_auto = True
        at = golden_publish_slot() if _g_auto else golden_slots(1)[0]
        if log:
            log("황금 시간대 자동 예약 공개: %s (%s)" % (at, "기본 ON" if _g_auto else "기존") )
    try:
        main = uploader(p["video_path"], p["title"], p["description"], tags=p["tags"],
                        privacy=privacy, publish_at=at, thumbnail_path=p["thumbnail_path"],
                        log=log, token=token)
    except Exception as ex:
        # v2.3.8 — 업로드가 '로그인 만료'로 실패하면 그 사실을 상태에 남긴다.
        #  그러면 화면 배지도 바로 빨간색 '유튜브 재연결 필요'로 바뀌어 세 곳이 같은 말을 한다.
        try:
            from . import youtube_upload as _yt
            if _yt.looks_expired(str(ex)):
                _yt.note_status(mode, False, str(ex))
        except Exception:
            pass
        raise
    out = {"status": "done", "action": action, "videoId": main.get("videoId", ""),
           "url": main.get("url", ""), "privacy": main.get("privacy", privacy),
           "publishAt": main.get("publishAt") or (at or ""),
           "thumbnail": bool(main.get("thumbnail")), "title": main.get("title") or p["title"],
           "comment": {}, "shorts": {}, "mode": mode}
    if p["shorts_path"] and os.path.isfile(p["shorts_path"]):
        try:
            # v2.3.32 — 쇼츠는 하루 1편 별도 예약 시각을 받을 수 있다(본편 링크 자동 포함)
            at_s = (shorts_publish_at if (action in ("scheduled", "golden") and shorts_publish_at)
                    else at)
            sh = uploader(p["shorts_path"], p["shorts_title"],
                          shorts_description(p, out["url"], p["title"]), tags=p["tags"],
                          privacy=privacy, publish_at=at_s, thumbnail_path="",
                          log=log, token=token)
            out["shorts"] = {"videoId": sh.get("videoId", ""), "url": sh.get("url", ""),
                             "publishAt": sh.get("publishAt") or (at_s or "")}
        except Exception as ex:
            out["shorts"] = {"error": str(ex)[:200]}
            if log:
                log("예고편 업로드는 건너뜁니다: %s" % str(ex)[:140])
    if comment and out["videoId"]:
        if commenter is None:
            from . import youtube_upload
            commenter = youtube_upload.post_comment
        text = ""
        try:
            text = story_mod.first_comment(mode, out["title"], out["url"], p.get("preset"),
                                           question=str(result.get("viewerQuestion") or ""))
            if story_mod.is_health(mode):
                # v2.3.41 — 헬마드 고정댓글(저장용 5줄 체크표 + 질문 1줄)을 그대로 첫 댓글로 단다
                _pc = str(result.get("pinnedComment") or result.get("pinned_comment") or "").strip()
                if _pc:
                    text = _pc
            got = commenter(out["videoId"], text, token=token, log=log)
            out["comment"] = dict(got or {}, text=text)
        except Exception as ex:
            # v2.3.74 — 댓글 자동 등록 실패(권한 스코프 부족 등)는 업로드를 죽이지 않는다:
            #   경고 로그 + 초안 파일 보존으로 안전하게 되돌린다.
            out["comment"] = {"error": str(ex)[:240], "hint": story_mod.PIN_HINT}
            _draft = _save_comment_draft(result.get("folder"), "본편_고정댓글_초안.txt", text)
            if _draft:
                out["comment"]["draftFile"] = _draft
            if log:
                log("⚠ 첫 댓글 자동 등록 실패(업로드는 정상) — 초안 파일 보존: %s (%s)"
                    % (_draft or "초안 없음", str(ex)[:120]))
    if comment and (out.get("shorts") or {}).get("videoId"):
        text = ""
        try:
            text = story_mod.shorts_comment(out["url"], out["title"])
            if story_mod.is_health(mode):
                # v2.3.57 — ③ 쇼츠 고정 멘트 "뒷원리는 아래 관련 동영상" + 본편 링크
                # v2.3.74 — 엔딩 훅 내레이션 1줄("진짜 이유는 아래 본편에서") 포함
                try:
                    from . import monetization as _mon_mod
                    text = _mon_mod.shorts_pinned_comment(out["url"], out["title"])
                except Exception:
                    pass
            got = commenter(out["shorts"]["videoId"], text, token=token, log=log)
            out["shorts"]["comment"] = dict(got or {}, text=text)
            _d = _save_comment_draft(result.get("folder"), "쇼츠_고정댓글_초안.txt", text)
            if _d:
                out["shorts"]["comment"]["draftFile"] = _d
        except Exception as ex:
            # v2.3.74 — 쇼츠 첫 댓글 자동 등록 실패 → 업로드 전체는 유지 · 경고 로그 + 초안 보존
            out["shorts"]["comment"] = {"error": str(ex)[:200], "hint": story_mod.PIN_HINT}
            if not text:
                try:
                    from . import monetization as _mon_mod
                    text = _mon_mod.shorts_pinned_comment(out["url"], out["title"])
                except Exception:
                    text = story_mod.shorts_comment(out["url"], out["title"])
            _d = _save_comment_draft(result.get("folder"), "쇼츠_고정댓글_초안.txt", text)
            if _d:
                out["shorts"]["comment"]["draftFile"] = _d
            if log:
                log("⚠ 쇼츠 첫 댓글 자동 등록 실패(업로드는 정상) — 초안 파일 보존: %s (%s)"
                    % (_d or "초안 없음", str(ex)[:120]))
    return out
