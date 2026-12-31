# -*- coding: utf-8 -*-
"""v2.3.41 — 📺 확장 가능한 다채널 프로필 (두 채널 제작·업로드가 절대 섞이지 않게).

성재님 2026-12-24 — `"두채널제작하고 업로드하는데 문제 없도록. 추가채널도생길수있고"`

설정.json 의 `channels` 배열에 채널 프로필을 둔다.
  · 1호 `알고보면 TV` (@algobomyeon_tv · UCDzu0AlMNMF4VlOR70bCafA) — 기존 연결·토큰·키를
    그대로 승계한다(inherit_mode_tokens=True · client_secrets.json · youtube_token_health.json).
    그래서 v2.3.40 에서 쓰던 연결이 끊기지 않는다.
  · 2호 `지원금·절세·연금` — 플레이스홀더. 자기 토큰 파일(youtube_token_ch2.json)과
    자기 출력 폴더·자기 주제 기록을 따로 가진다.
  · 3·4호는 UI `[+ 채널 추가]` 또는 `add_channel()` 로 언제든 추가한다.

각 프로필 필드
  id · no · name · handle · youtube_channel_id · mode
  client_secrets_path · token_path (채널별 OAuth 완전 분리 → 잘못된 채널 업로드 원천 차단)
  axes · axesNote · theme · disclaimer
  output_dir (채널별 산출물 폴더) · state_file (주제 로테이션 상태)
  history_file (제작·업로드 이력) · used_topics · upload_history
  daily_limit_guard {enabled, maxPerDay} · upload_pace {enabled, mainEveryDays, shortsEveryDays}
  enabled
"""
import json
import os
import re
import time

from . import util

CHANNEL_KEY = "channels"
ACTIVE_KEY = "activeChannelId"

# 1호 — 기존 알고보면 TV (연결·토큰·키 승계 · 끊김 0)
ALGOBOMYEON = {
    "id": "algobomyeon", "no": 1, "name": "알고보면 TV", "handle": "@algobomyeon_tv",
    "youtube_channel_id": "UCDzu0AlMNMF4VlOR70bCafA", "mode": "health",
    "client_secrets_path": "", "token_path": "", "inherit_mode_tokens": True,
    "axes": ["health", "money", "home"], "goldenAxes": ["health", "money", "home"],
    "axesNote": "일상·도시 원리(숫자+질문 · 구조 추리)",
    # v2.3.50 — 1호 채널은 '일상·도시 원리'(curiosity)가 기본 프리셋 (신비한 건축사전 결 리브랜딩)
    "defaultPreset": "curiosity",
    # v2.3.57 — 채널별 포맷 자동 고정 (알고보면 TV=curiosity · 머니체크 TV=moneycheck)
    "defaultFormat": "curiosity",
    "theme": "bright_ivory",
    "disclaimer": "이 영상은 참고용 건강·생활 정보이며 의학적 진단·치료를 대신하지 않습니다.",
    "output_dir": "", "state_file": ".auto_state.json", "history_file": "",
    "used_topics": [], "upload_history": [],
    "daily_limit_guard": {"enabled": False, "maxPerDay": 1},
    "upload_pace": {"enabled": True, "mainEveryDays": 2, "shortsEveryDays": 1},
    "monetization": {"subscribers": 0, "watchHours": 0.0, "targetSubscribers": 1000,
                     "targetWatchHours": 4000, "source": "manual", "updatedAt": ""},
    "enabled": True,
}

# 2호 — 머니체크 TV (@moneycheck_tv · 기존 꿀템창고 리브랜딩 · 지원금·절세·연금·건강보험료 전용)
MONEY_TAX = {
    "id": "moneycheck", "no": 2, "name": "머니체크 TV", "handle": "@moneycheck_tv",
    "youtube_channel_id": "", "mode": "health",
    "client_secrets_path": "client_secrets_moneycheck.json",
    "token_path": "youtube_token_moneycheck.json",
    "inherit_mode_tokens": False,
    "axes": ["지원금", "절세", "연금", "건강보험료"], "goldenAxes": ["money"],
    "axesNote": "지원금·절세·연금·건강보험료",
    # v2.3.50 — 2호(금융·절세)는 기존 건강 정보 프리셋(squat → 비운동 주제 = HEALTH_INFO_RULES) 유지.
    #           저장 설정의 storyPreset 이 'curiosity' 로 바뀌어도 2호에는 절대 넘어오지 않는다.
    "defaultPreset": "squat",
    # v2.3.57 — 머니체크 TV 는 moneycheck 포맷 자동 고정
    "defaultFormat": "moneycheck",
    "theme": "bright_ivory",
    "disclaimer": ("※ 본 채널의 콘텐츠는 일반 정보 제공 목적이며, 개인별 금융·세무·법률 자문을 "
                   "대체하지 않습니다."),
    "output_dir": "머니체크TV", "state_file": ".auto_state_moneycheck.json",
    "history_file": "제작이력_moneycheck.json",
    "used_topics": [], "upload_history": [],
    "daily_limit_guard": {"enabled": True, "maxPerDay": 1},
    "upload_pace": {"enabled": True, "mainEveryDays": 2, "shortsEveryDays": 1},
    "monetization": {"subscribers": 0, "watchHours": 0.0, "targetSubscribers": 1000,
                     "targetWatchHours": 4000, "source": "manual", "updatedAt": ""},
    "enabled": True,
}

# 3호 — 인생사연 라디오 (@· 2026-12-30 신설) 시니어 인생·가족·노후 사연 오디오북 · 15분 본편 집중
#   · mode=story · senior 프리셋 · shorts=False(본편 집중) · freeOnly=True(0원) · Gemini Charon 성우
#   · 기존 1호·2호의 설정·토큰 이름은 건드리지 않는다.
SENIOR_RADIO = {
    "id": "senior_radio", "no": 3, "name": "인생사연 라디오", "handle": "",
    "youtube_channel_id": "", "mode": "story",
    "client_secrets_path": "client_secrets_senior_radio.json",
    "token_path": "youtube_token_senior_radio.json",
    "inherit_mode_tokens": False,
    "axes": ["인생사연", "가족", "노후"], "goldenAxes": ["인생사연"],
    "axesNote": "시니어 인생·가족·노후 사연 오디오북 (15분 본편 집중)",
    "defaultPreset": "senior",
    "defaultFormat": "story",
    "theme": "bright_ivory",
    # v2.3.77 — 설명란 창작·각색 고지 1줄은 engine/story.py SENIOR_NOTICE 가 맡는다(중복 방지) → 면책 빈 값
    "disclaimer": "",
    "output_dir": "인생사연라디오", "state_file": ".auto_state_senior_radio.json",
    "history_file": "제작이력_senior_radio.json",
    "used_topics": [], "upload_history": [],
    "daily_limit_guard": {"enabled": True, "maxPerDay": 1},
    "upload_pace": {"enabled": True, "mainEveryDays": 2, "shortsEveryDays": 1},
    "shorts": False, "freeOnly": True,
    # v2.3.88 — 성재님 「목소리도 그대로유지해야하고 변형안오게」: Typecast Yongsik · ssfm-v30 · tempo 0.9 고정
    "voiceEngine": "typecast", "typecastVoiceId": "tc_5feb2085cca1a479e73bac37",
    "typecastModel": "ssfm-v30", "typecastTempo": 0.9, "typecastEmotion": "smart",
    "monetization": {"subscribers": 0, "watchHours": 0.0, "targetSubscribers": 1000,
                     "targetWatchHours": 4000, "source": "manual", "updatedAt": ""},
    "enabled": True,
}

DEFAULT_CHANNELS = (ALGOBOMYEON, MONEY_TAX, SENIOR_RADIO)

_EDITABLE = ("name", "handle", "youtube_channel_id", "client_secrets_path", "token_path",
             "axes", "goldenAxes", "axesNote", "theme", "disclaimer", "output_dir", "mode",
             "defaultPreset", "enabled", "daily_limit_guard", "upload_pace", "monetization",
             "shorts", "freeOnly", "voiceEngine", "geminiVoice",
             "typecastVoiceId", "typecastModel", "typecastTempo", "typecastEmotion", "layout")
_LIST_CAP = 500


def _copy_default(src, no=None):
    out = json.loads(json.dumps(src, ensure_ascii=False))
    if no is not None:
        out["no"] = int(no)
    for k in ("used_topics", "upload_history", "axes"):
        out[k] = list(out.get(k) or [])
    out["daily_limit_guard"] = dict(out.get("daily_limit_guard") or {"enabled": False, "maxPerDay": 1})
    out["upload_pace"] = dict(out.get("upload_pace") or
                              {"enabled": True, "mainEveryDays": 2, "shortsEveryDays": 1})
    out["monetization"] = dict(out.get("monetization") or
                               {"subscribers": 0, "watchHours": 0.0, "targetSubscribers": 1000,
                                "targetWatchHours": 4000, "source": "manual", "updatedAt": ""})
    return out


def _slug(v, default="ch"):
    s = re.sub(r"[^a-z0-9_]+", "_", str(v or "").strip().lower()).strip("_")
    return s[:24] or default


def _merge(base, raw):
    out = dict(base)
    if not isinstance(raw, dict):
        return out
    for k, v in raw.items():
        if k in ("id",):
            continue
        if k in ("used_topics", "upload_history", "axes") and isinstance(v, list):
            out[k] = list(v)
        elif k in ("daily_limit_guard", "upload_pace", "monetization") and isinstance(v, dict):
            d = dict(out.get(k) or {})
            d.update(v)
            out[k] = d
        else:
            out[k] = v
    return out


def normalize(settings=None):
    """설정 → 채널 프로필 리스트 (없으면 기본 2개 시드 · 기존 settings 의 channels 와 병합)."""
    s = settings if isinstance(settings, dict) else {}
    raw = s.get(CHANNEL_KEY)
    if isinstance(raw, dict):
        raw = [dict(v, id=k) for k, v in raw.items() if isinstance(v, dict)]
    if not isinstance(raw, list) or not raw:
        return [_copy_default(c) for c in DEFAULT_CHANNELS]
    by_id = {}
    order = []
    for c in raw:
        if not isinstance(c, dict):
            continue
        cid = str(c.get("id") or "").strip() or _slug(c.get("name"), "ch%d" % (len(order) + 1))
        tpl = None
        for d in DEFAULT_CHANNELS:
            if d["id"] == cid:
                tpl = d
                break
        base = _copy_default(tpl) if tpl else _copy_default(ALGOBOMYEON, no=len(order) + 1)
        base["id"] = cid
        if not tpl:
            base.update({"name": str(c.get("name") or ("채널 %d" % (len(order) + 1))),
                         "handle": "", "youtube_channel_id": "",
                         "client_secrets_path": "client_secrets_%s.json" % cid,
                         "token_path": "youtube_token_%s.json" % cid,
                         "inherit_mode_tokens": False, "output_dir": cid,
                         "state_file": ".auto_state_%s.json" % cid,
                         "history_file": "제작이력_%s.json" % cid,
                         "axes": list(c.get("axes") or ["health"]),
                         "goldenAxes": list(c.get("goldenAxes") or ["health", "money", "home"]),
                         "disclaimer": str(c.get("disclaimer") or "")})
        prof = _merge(base, c)
        prof["id"] = cid
        prof["no"] = int(prof.get("no") or (len(order) + 1))
        # v2.3.57 — 채널 포맷 자동 고정 (저장값이 지워졌어도 채널 이름·핸들로 다시 못 박는다)
        try:
            from . import formats as _fm
            _cf = _fm.channel_format(cid, prof.get("name"), prof.get("handle"),
                                     prof.get("youtube_channel_id"))
            if _cf:
                prof["defaultFormat"] = _cf
                prof["defaultPreset"] = _fm.FORMAT_PRESET.get(_cf, prof.get("defaultPreset") or "")
        except Exception:
            pass
        by_id[cid] = prof
        order.append(cid)
    # 기본 시드(1호·2호)가 빠졌으면 앞에 채워 둔다 — 기존 연결 승계를 위해
    seeds = []
    for d in DEFAULT_CHANNELS:
        if d["id"] not in by_id:
            seeds.append(d["id"])
            by_id[d["id"]] = _copy_default(d)
    ids = seeds + order
    _ord = {k: i for i, k in enumerate(ids)}
    ids.sort(key=lambda k: (int(by_id[k].get("no") or 99), _ord[k]))
    return [by_id[k] for k in ids]


def active_id(settings=None, profiles=None):
    s = settings if isinstance(settings, dict) else {}
    ps = profiles if profiles is not None else normalize(s)
    want = str(s.get(ACTIVE_KEY) or "").strip()
    if want and any(p["id"] == want for p in ps):
        return want
    for p in ps:
        if p.get("enabled", True):
            return p["id"]
    return ps[0]["id"] if ps else ""


def resolve(settings=None, ref=None, profiles=None):
    """채널 참조(id · 이름 · 핸들 · 번호 · YouTube 채널 ID) → 프로필. 비면 활성 채널."""
    ps = profiles if profiles is not None else normalize(settings)
    r = str(ref or "").strip()
    if not r:
        aid = active_id(settings, ps)
        return next((p for p in ps if p["id"] == aid), ps[0] if ps else None)
    low = r.lower()
    for p in ps:
        if low == str(p.get("id") or "").lower():
            return p
    for p in ps:
        if low in (str(p.get("name") or "").lower(), str(p.get("handle") or "").lower(),
                   str(p.get("youtube_channel_id") or "").lower()):
            return p
    # v2.3.43 — 토큰/클라이언트 파일명으로도 채널을 찾는다 (예: youtube_token_moneycheck.json · client_secrets_moneycheck.json)
    for p in ps:
        tp = str(p.get("token_path") or "").strip().lower()
        cp = str(p.get("client_secrets_path") or "").strip().lower()
        if (tp and low in (tp, os.path.splitext(tp)[0])) or (cp and low in (cp, os.path.splitext(cp)[0])):
            return p
    if low in ("1", "ch1", "1호", "1번"):
        return ps[0] if ps else None
    if low in ("2", "ch2", "2호", "2번") and len(ps) > 1:
        return ps[1]
    return None


def resolve_id(settings=None, ref=None, fallback_active=True):
    p = resolve(settings, ref)
    if p:
        return p["id"]
    if not str(ref or "").strip() and fallback_active:
        return active_id(settings)
    # 모르는 채널 이름이면 새 채널을 만들지 않고 활성 채널을 쓰되,
    # 호출 쪽이 알 수 있게 ref 를 그대로 돌려줄 필요는 없다 (안전: 활성 채널)
    return active_id(settings) if fallback_active else ""


def id_for_ref(settings=None, ref=None):
    """원격 명령 channel_id → 실제 프로필 id (없으면 활성 채널 id)."""
    return resolve_id(settings, ref, fallback_active=True)


# ------------------------------------------------------------------ 파일 경로 (완전 분리)
def token_file_name(profile, mode="health", base_fallback=""):
    """채널 프로필의 토큰 파일 이름. 1호(inherit)는 기존 모드별 토큰을 그대로 쓴다."""
    if not isinstance(profile, dict):
        return base_fallback
    if profile.get("inherit_mode_tokens"):
        return base_fallback
    return str(profile.get("token_path") or "").strip() or base_fallback


def client_file_name(profile, base_fallback="client_secrets.json"):
    if not isinstance(profile, dict):
        return base_fallback
    fn = str(profile.get("client_secrets_path") or "").strip()
    if fn:
        return fn
    return base_fallback


def state_file_name(profile, base_fallback=".auto_state.json"):
    if not isinstance(profile, dict):
        return base_fallback
    fn = str(profile.get("state_file") or "").strip()
    if fn:
        return fn
    if str(profile.get("id") or "") == ALGOBOMYEON["id"]:
        return base_fallback
    return ".auto_state_%s.json" % _slug(profile.get("id"), "ch")


def history_file_name(profile, base_fallback=""):
    """제작·업로드 이력 파일 (채널별 분리 · 1호는 기존 제작이력.json 그대로)."""
    if not isinstance(profile, dict):
        return base_fallback
    fn = str(profile.get("history_file") or "").strip()
    if fn:
        return fn
    if str(profile.get("id") or "") == ALGOBOMYEON["id"]:
        return base_fallback
    return "제작이력_%s.json" % _slug(profile.get("id"), "ch")


def output_dir_name(profile, base_fallback=""):
    if not isinstance(profile, dict):
        return base_fallback
    return str(profile.get("output_dir") or "").strip() or base_fallback


def token_path(channel=None, mode="health", base=None, settings=None):
    """채널별 토큰 절대경로. 승계 채널이나 채널 미지정이면 '' → 부르는 쪽이 기존 경로를 쓴다."""
    if not str(channel or "").strip():
        return ""
    s = settings if isinstance(settings, dict) else util.load_settings()
    prof = resolve(s, channel)
    if not prof or prof.get("inherit_mode_tokens"):
        return ""
    fn = str(prof.get("token_path") or "").strip()
    if not fn:
        return ""
    return os.path.join(base or util.BASE, fn)


def client_path(channel=None, base=None, settings=None):
    """채널별 client_secrets 절대경로. 비어 있으면 '' → 기존 client_secrets.json."""
    if not str(channel or "").strip():
        return ""
    s = settings if isinstance(settings, dict) else util.load_settings()
    prof = resolve(s, channel)
    if not prof:
        return ""
    fn = str(prof.get("client_secrets_path") or "").strip()
    if not fn:
        return ""
    return os.path.join(base or util.BASE, fn)


# ------------------------------------------------------------------ 저장 · 추가 · 편집
def _save_settings(s):
    try:
        util.save_settings(s)
    except Exception:
        pass
    return s


def save(settings, profiles):
    s = settings if isinstance(settings, dict) else util.load_settings()
    s[CHANNEL_KEY] = profiles
    _save_settings(s)
    return profiles


def seeded(settings=None):
    """설정에 channels 를 채워 저장 (없을 때만 · 기존 설정은 건드리지 않는다)."""
    s = settings if isinstance(settings, dict) else util.load_settings()
    if not isinstance(s.get(CHANNEL_KEY), list) or not s.get(CHANNEL_KEY):
        s[CHANNEL_KEY] = normalize(s)
        s.setdefault(ACTIVE_KEY, active_id(s))
        _save_settings(s)
    return s


def set_active(settings, channel_id):
    ps = normalize(settings)
    prof = resolve(settings, channel_id, profiles=ps)
    if not prof:
        return None
    settings[ACTIVE_KEY] = prof["id"]
    _save_settings(settings)
    return prof


def add_channel(settings, data=None):
    """[+ 채널 추가] — 3·4호 채널 프로필을 만든다. 번호·id·토큰·폴더·기록 파일 자동 분리."""
    data = dict(data or {})
    ps = normalize(settings)
    used_ids = {p["id"] for p in ps}
    n = max([int(p.get("no") or 0) for p in ps] + [0]) + 1
    name = str(data.get("name") or ("채널 %d" % n)).strip()[:40]
    cid = _slug(data.get("id") or data.get("channelId") or "", "")
    if not cid or cid in used_ids:
        cid = "ch%d" % n
        while cid in used_ids:
            n += 1
            cid = "ch%d" % n
    prof = _copy_default(ALGOBOMYEON, no=int(data.get("no") or n))
    prof.update({
        "id": cid, "name": name, "handle": str(data.get("handle") or "").strip()[:40],
        "youtube_channel_id": str(data.get("youtube_channel_id") or "").strip()[:60],
        "inherit_mode_tokens": False,
        "client_secrets_path": str(data.get("client_secrets_path") or ("client_secrets_%s.json" % cid)),
        "token_path": str(data.get("token_path") or ("youtube_token_%s.json" % cid)),
        "output_dir": str(data.get("output_dir") or name.replace(" ", "_") or cid),
        "state_file": ".auto_state_%s.json" % cid,
        "history_file": "제작이력_%s.json" % cid,
        "axes": list(data.get("axes") or ["health", "money", "home"]),
        "goldenAxes": list(data.get("goldenAxes") or ["health", "money", "home"]),
        "axesNote": str(data.get("axesNote") or "건강·생활운동·생활원리"),
        "disclaimer": str(data.get("disclaimer") or ALGOBOMYEON["disclaimer"]),
        "used_topics": [], "upload_history": [],
        "daily_limit_guard": dict(data.get("daily_limit_guard") or {"enabled": True, "maxPerDay": 1}),
        "upload_pace": dict(data.get("upload_pace") or {"enabled": True, "mainEveryDays": 2,
                                                         "shortsEveryDays": 1}),
        "monetization": dict(data.get("monetization") or
                             {"subscribers": 0, "watchHours": 0.0, "targetSubscribers": 1000,
                              "targetWatchHours": 4000, "source": "manual", "updatedAt": ""}),
        "enabled": True,
    })
    ps.append(prof)
    save(settings, ps)
    return prof


def update_channel(settings, channel_id, patch=None):
    ps = normalize(settings)
    prof = resolve(settings, channel_id, profiles=ps)
    if not prof:
        return None
    for k, v in (patch or {}).items():
        if k in _EDITABLE:
            if k in ("daily_limit_guard", "upload_pace", "monetization") and isinstance(v, dict):
                d = dict(prof.get(k) or {})
                d.update(v)
                prof[k] = d
            elif k in ("axes", "goldenAxes") and isinstance(v, list):
                prof[k] = [str(x).strip() for x in v if str(x).strip()]
            else:
                prof[k] = v
    save(settings, ps)
    return prof


def set_monetization(settings, channel_id=None, subscribers=None, watch_hours=None,
                     source="manual", extra=None):
    """채널별 수익화 게이지 입력·저장 (구독자 · 시청시간 · YouTube API 값)."""
    ps = normalize(settings)
    prof = resolve(settings, channel_id, profiles=ps)
    if not prof:
        return None
    m = dict(prof.get("monetization") or {})
    if subscribers is not None:
        try:
            m["subscribers"] = max(0, int(subscribers))
        except Exception:
            pass
    if watch_hours is not None:
        try:
            m["watchHours"] = max(0.0, float(watch_hours))
        except Exception:
            pass
    if extra and isinstance(extra, dict):
        m.update(extra)
    m["source"] = str(source or m.get("source") or "manual")
    m["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    prof["monetization"] = m
    save(settings, ps)
    return prof


# ------------------------------------------------------------------ 채널별 기록
def used_topics(settings, channel_id=None):
    p = resolve(settings, channel_id)
    return list((p or {}).get("used_topics") or [])


def add_used_topics(settings, channel_id, titles):
    """채널별 중복 방지 기록 (used_topics) — 다른 채널과 섞이지 않는다."""
    ps = normalize(settings)
    prof = resolve(settings, channel_id, profiles=ps)
    if not prof:
        return []
    cur = list(prof.get("used_topics") or [])
    have = {str(x).strip().lower() for x in cur}
    for t in (titles or []):
        s = str(t or "").strip()
        if s and s.lower() not in have:
            have.add(s.lower())
            cur.append(s)
    prof["used_topics"] = cur[-_LIST_CAP:]
    save(settings, ps)
    return prof["used_topics"]


def add_upload_history(settings, channel_id, entry=None):
    """채널별 업로드 이력 (upload_history) — 하루 한도 가드·중복 업로드 확인용."""
    ps = normalize(settings)
    prof = resolve(settings, channel_id, profiles=ps)
    if not prof:
        return []
    rows = list(prof.get("upload_history") or [])
    e = dict(entry or {})
    e.setdefault("at", time.strftime("%Y-%m-%d %H:%M:%S"))
    rows.append(e)
    prof["upload_history"] = rows[-_LIST_CAP:]
    save(settings, ps)
    return prof["upload_history"]


def today_count(profile, date_text=None):
    """채널의 오늘 업로드 수 (upload_history 기준)."""
    day = str(date_text or time.strftime("%Y-%m-%d"))
    n = 0
    for r in ((profile or {}).get("upload_history") or []):
        if str((r or {}).get("at") or "")[:10] == day:
            n += 1
    return n


def daily_guard(profile, date_text=None):
    """daily_limit_guard 판정 → {allowed, count, max, enabled}."""
    g = (profile or {}).get("daily_limit_guard") or {}
    enabled = bool(g.get("enabled"))
    try:
        mx = max(1, int(g.get("maxPerDay") or 1))
    except Exception:
        mx = 1
    n = today_count(profile, date_text)
    return {"enabled": enabled, "allowed": (not enabled) or n < mx, "count": n, "max": mx}


def token_present(profile, base=None):
    """채널 토큰 파일이 있는가 (내용은 읽지 않는다)."""
    if not isinstance(profile, dict):
        return False
    fn = str(profile.get("token_path") or "").strip()
    if not fn:
        return False
    return os.path.isfile(os.path.join(base or util.BASE, fn))


def client_present(profile, base=None):
    fn = str((profile or {}).get("client_secrets_path") or "").strip() or "client_secrets.json"
    return os.path.isfile(os.path.join(base or util.BASE, fn))


# ------------------------------------------------------------------ 화면용 요약
def summary(settings=None):
    s = settings if isinstance(settings, dict) else {}
    ps = normalize(s)
    act = active_id(s, ps)
    out = []
    for p in ps:
        try:
            from . import monetization as mon_mod
            gz = mon_mod.gauge(p)
        except Exception:
            gz = {}
        out.append({
            "id": p["id"], "no": int(p.get("no") or 0), "name": p.get("name") or "",
            "handle": p.get("handle") or "", "youtubeChannelId": p.get("youtube_channel_id") or "",
            "mode": p.get("mode") or "",   # v2.3.43 — 이 채널이 쓰는 제작 모드(토큰 슬롯)
            "axes": list(p.get("axes") or []), "goldenAxes": list(p.get("goldenAxes") or []),
            "axesNote": p.get("axesNote") or "",
            "defaultFormat": format_of(p), "defaultPreset": p.get("defaultPreset") or "",
            "theme": p.get("theme") or "", "disclaimer": p.get("disclaimer") or "",
            "outputDir": p.get("output_dir") or "", "tokenPath": p.get("token_path") or "",
            "clientSecrets": p.get("client_secrets_path") or "",
            "inheritModeTokens": bool(p.get("inherit_mode_tokens")),
            "tokenPresent": token_present(p), "clientPresent": client_present(p),
            "hasToken": token_present(p), "hasClient": client_present(p),
            "usedTopicsCount": len(p.get("used_topics") or []),
            "uploadCount": len(p.get("upload_history") or []),
            "dailyLimitGuard": dict(p.get("daily_limit_guard") or {}),
            "uploadPace": dict(p.get("upload_pace") or {}),
            "shorts": (bool(p.get("shorts")) if p.get("shorts") is not None else True),
            "freeOnly": (bool(p.get("freeOnly")) if p.get("freeOnly") is not None else False),
            "voiceEngine": str(p.get("voiceEngine") or ""),
            "geminiVoice": str(p.get("geminiVoice") or ""),
            "typecastVoiceId": str(p.get("typecastVoiceId") or ""),
            "typecastModel": str(p.get("typecastModel") or ""),
            "typecastTempo": p.get("typecastTempo"),
            "typecastEmotion": str(p.get("typecastEmotion") or ""),
            "layout": str(p.get("layout") or ""),
            "monetization": gz,
            "enabled": bool(p.get("enabled", True)),
            "active": p["id"] == act,
        })
    return {"activeId": act, "channels": out, "count": len(out),
            "line": " · ".join("%s%d호 %s%s" % ("● " if c["active"] else "", c["no"], c["name"],
                                                " (연결됨)" if (c["hasToken"] or c["inheritModeTokens"]) else " (미연결)")
                               for c in out)}


def format_of(profile=None):
    """v2.3.57 — 채널 고정 포맷 (curiosity | moneycheck | "")."""
    if not isinstance(profile, dict):
        return ""
    try:
        from . import formats as _fm
        f = _fm.channel_format(profile.get("id"), profile.get("name"),
                               profile.get("handle"), profile.get("youtube_channel_id"))
        return f or str(profile.get("defaultFormat") or "")
    except Exception:
        return str(profile.get("defaultFormat") or "")


def channel_line(profile):
    if not isinstance(profile, dict):
        return ""
    return "%d호 %s%s" % (int(profile.get("no") or 0), profile.get("name") or "",
                          (" " + str(profile.get("handle"))) if profile.get("handle") else "")


def production_defaults(profile):
    """v2.3.77 — 채널 프로필의 제작 기본값(모드 · 프리셋 · 쇼츠 · 0원 · 성우). 없으면 빈 값.

    예) 3호 인생사연 라디오 → {"mode": "story", "preset": "senior", "shorts": False,
                               "freeOnly": True, "voiceEngine": "gemini", "geminiVoice": "Charon"}
    기존 1호·2호(건강)는 mode/preset 만 돌려주므로 동작이 그대로다.
    """
    p = profile if isinstance(profile, dict) else {}
    out = {}
    if str(p.get("mode") or "").strip():
        out["mode"] = str(p.get("mode")).strip()
    if str(p.get("defaultPreset") or "").strip():
        out["preset"] = str(p.get("defaultPreset")).strip()
    for k in ("shorts", "freeOnly"):
        if p.get(k) is not None:
            out[k] = bool(p.get(k))
    if str(p.get("voiceEngine") or "").strip():
        out["voiceEngine"] = str(p.get("voiceEngine")).strip()
    if str(p.get("geminiVoice") or "").strip():
        out["geminiVoice"] = str(p.get("geminiVoice")).strip()
    for k in ("typecastVoiceId", "typecastModel", "typecastTempo", "typecastEmotion", "layout"):
        if p.get(k) not in (None, ""):
            out[k] = p.get(k)
    return out

