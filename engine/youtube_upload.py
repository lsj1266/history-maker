# -*- coding: utf-8 -*-
"""유튜브 자동 업로드 (YouTube Data API v3) — v2.1

· 구글 OAuth2 '설치된 앱' 흐름을 표준 라이브러리(urllib)만으로 구현
  (google-auth / google-api-python-client 같은 무거운 패키지 설치 불필요)
· 로컬 콜백(127.0.0.1 임의 포트) + PKCE + state 검증
  → 브라우저가 자동으로 열리고, 구글 로그인 후 '연결 완료' 페이지만 보면 끝
· 본편 업로드(제목·설명·태그·커스텀 썸네일) + 예약 발행(publishAt) + 쇼츠 업로드

파일
  client_secrets.json   구글 클라우드 콘솔에서 받은 OAuth 클라이언트 JSON (사용자 등록)
  youtube_token.json    연결 토큰(refresh_token 포함) — 절대 남에게 주지 말 것
"""
import base64
import hashlib
import json
import os
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import channels as channels_mod
from . import story as story_mod
from . import util

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
# v2.3.0 — 댓글(commentThreads.insert)에는 youtube.force-ssl 이 필요하다.
SCOPES = ("https://www.googleapis.com/auth/youtube.upload "
          "https://www.googleapis.com/auth/youtube.readonly "
          "https://www.googleapis.com/auth/youtube.force-ssl")
COMMENT_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"

CLIENT_FILE = "client_secrets.json"
TOKEN_FILE = "youtube_token.json"
CHUNK = 8 * 1024 * 1024          # 리줌어블 업로드 청크(256KB 배수)
UA = "HistoryMaker/2.1 (personal offline history documentary tool; python-urllib)"

CATEGORY_EDUCATION = "27"
CATEGORY_ENTERTAINMENT = "24"

# ------------------------------------------------------------------ v2.3.9 유튜브 가이드
# 성재님 2026-12-15 — "유튜브 가이드 기준에 따라 만들어야 돼".
# ① AI 그림·합성 영상은 유튜브가 요구하는 '변형/합성 콘텐츠' 표시를 자동으로 켠다.
#    (YouTube Data API v3 videos.insert status.containsSyntheticMedia)
# ② 제목·설명·태그가 정책(노란딱지)·자극적 오인으로 이어지지 않는지 올리기 전에 검사한다.
SYNTHETIC_MEDIA_DEFAULT = True
AI_DISCLOSURE_WORDS = ("ai", "인공지능", "합성", "재현", "일러스트", "그림")
SENSATIONAL = ("충격", "경악", "소름", "섬뜩", "피바다", "잔혹", "참혹", "잔인", "엽기",
               "유혈", "시신", "사체", "살인마", "괴물", "악마", "미치광이", "처참", "끔찍",
               "피투성이", "100% 사실", "절대 사실", "유일한 진실")
# 단정·과장 문구는 중립 표현으로 (노란딱지·오인 방지)
OVERRIDE_REPLACE = {"100% 사실": "확인된 기록", "절대 사실": "확인된 기록",
                    "유일한 진실": "기록", "충격": "", "경악": ""}
TITLE_MAX = 100
DESC_MAX = 4900
TAGS_MAX = 40
TAG_TOTAL = 460


def validate_metadata(title, description, tags=None, thumbnail_lines=None):
    """올리기 전 메타데이터 검사 → {ok, warnings, title, description, tags}.

    · 제목 100자·설명 4900자·태그 40개(합 460자) — 유튜브 한도를 넘으면 잘라 낸다.
    · '충격·경악·피바다' 같은 자극 표현과 '100% 사실' 같은 단정은 중립 표현으로 바꾼다(노란딱지·오인 방지).
    · AI 그림·합성 사실을 설명란에 밝혔는지 확인한다(가이드: 변형/합성 콘텐츠 표시).
    · 경고는 지우지 않고 목록으로 돌려준다 — 화면·로그에 그대로 남긴다.
    """
    from . import topics as topics_mod
    warns = []
    t = " ".join(str(title or "").split()).strip()
    d = str(description or "")
    if isinstance(tags, str):
        tags = [x for x in tags.replace("\n", ",").replace(";", ",").split(",") if x.strip()]
    tag_list = [str(x or "").strip().lstrip("#") for x in (tags or []) if str(x or "").strip()]
    if not t:
        warns.append("제목이 비어 있습니다")
    if len(t) > TITLE_MAX:
        warns.append("제목이 %d자 — 유튜브 한도 100자로 줄였습니다" % len(t))
    low = (t + " " + d + " " + " ".join(str(x or "") for x in (thumbnail_lines or []))).lower()
    hits = [w for w in SENSATIONAL if w and w.lower() in low]
    if hits:
        warns.append("자극적·오인 표현(%s)을 중립 표현으로 바꿨습니다" % ", ".join(hits[:4]))
        for w in sorted(OVERRIDE_REPLACE, key=len, reverse=True):
            t = t.replace(w, OVERRIDE_REPLACE[w])
            d = d.replace(w, OVERRIDE_REPLACE[w])
        t = topics_mod.guard_title(t, TITLE_MAX, fallback="역사 다큐")
    if len(d) > DESC_MAX:
        warns.append("설명란이 %d자 — 4900자로 줄였습니다" % len(d))
    if not d.strip():
        warns.append("설명란이 비어 있습니다")
    if not any(w in low for w in AI_DISCLOSURE_WORDS):
        warns.append("설명란에 AI 그림·합성 사실 표시가 없습니다(유튜브 가이드)")
    if len(tag_list) > TAGS_MAX:
        warns.append("태그가 %d개 — 40개로 줄였습니다" % len(tag_list))
        tag_list = tag_list[:TAGS_MAX]
    if sum(len(x) + 1 for x in tag_list) > TAG_TOTAL:
        tag_list = _clip(tag_list, TAG_TOTAL)
        warns.append("태그 글자 수가 많아 줄였습니다")
    return {"ok": not warns, "warnings": warns, "title": t[:TITLE_MAX].strip(),
            "description": d[:DESC_MAX], "tags": tag_list}


def _clip(tags, limit):
    out, used = [], 0
    for x in tags:
        if used + len(x) + 1 > limit:
            break
        out.append(x)
        used += len(x) + 1
    return out

_FLOWS = {}                       # state → LoopbackFlow
LAST_ERROR = ""


class YouTubeError(RuntimeError):
    pass


# ------------------------------------------------------------------ 경로/파일
def client_path(channel=None):
    if channel:
        try:
            p = channels_mod.client_path(channel)
            if p:
                return p
        except Exception:
            pass
    return os.path.join(util.BASE, CLIENT_FILE)


def token_path(mode=None, channel=None):
    """모드별 전용 토큰 파일 — 역사 다큐 / 웹툰·실화 스토리 채널을 섞지 않는다.

    v2.2까지 쓰던 youtube_token.json 이 있으면 역사 다큐 슬롯으로 옮긴다(한 번만).
    v2.3.41 — channel(채널 프로필 id)을 주면 채널 전용 토큰 파일을 쓴다.
    (1호 알고보면 TV는 inherit_mode_tokens=True 로 기존 youtube_token_health.json 승계 그대로)
    """
    mode = story_mod.normalize_mode(mode)
    if channel:
        try:
            cp = channels_mod.token_path(channel, mode)
            if cp:
                return cp
        except Exception:
            pass
    p = os.path.join(util.BASE, story_mod.MODE_TOKEN[mode])
    legacy = os.path.join(util.BASE, story_mod.LEGACY_TOKEN)
    if mode == story_mod.MODE_HISTORY and not os.path.isfile(p) and os.path.isfile(legacy):
        try:
            os.replace(legacy, p)
        except Exception:
            try:
                import shutil
                shutil.copy2(legacy, p)
            except Exception:
                pass
    return p


def _b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _pkce_pair():
    verifier = _b64url(secrets.token_bytes(64))
    challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
    return verifier, challenge


# ------------------------------------------------------------------ HTTP
def _http(method, url, data=None, headers=None, timeout=120):
    """(status, headers(dict 소문자), body(bytes)) — HTTP 오류도 예외 없이 돌려준다."""
    req = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, {str(k).lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:
            body = b""
        return e.code, {str(k).lower(): v for k, v in (e.headers or {}).items()}, body
    except urllib.error.URLError as e:
        raise YouTubeError("인터넷에 연결하지 못했습니다. (%s)" % getattr(e, "reason", e))
    except Exception as e:                                    # noqa: BLE001
        raise YouTubeError("유튜브 서버와 통신하지 못했습니다. (%s)" % str(e)[:120])


def _json_body(body):
    try:
        return json.loads((body or b"").decode("utf-8", "replace") or "{}")
    except Exception:
        return {}


def _api_error(status, body):
    d = _json_body(body)
    err = d.get("error") or {}
    if isinstance(err, str):
        msg = err
        reason = ""
    else:
        msg = str(err.get("message") or "")
        reasons = [x.get("reason") for x in (err.get("errors") or []) if isinstance(x, dict)]
        reason = reasons[0] if reasons else ""
    low = (msg + " " + str(reason)).lower()
    if status == 401:
        return "유튜브 로그인이 만료되었습니다. 설정에서 계정을 다시 연결해 주세요."
    if status == 403 and ("quota" in low or "limit" in low):
        return "유튜브 업로드 한도를 넘었습니다. 내일 다시 시도해 주세요. (%s)" % (msg[:120] or reason)
    if status == 403 and ("thumbnail" in low or "verified" in low):
        return "커스텀 썸네일은 채널 전화번호 인증 후 사용할 수 있습니다. (영상은 정상 업로드됩니다)"
    if status == 403:
        return "유튜브가 이 작업을 거부했습니다. (%s)" % (msg[:160] or reason or "권한 없음")
    if status == 400 and ("publishat" in low or "invalid" in low):
        return "예약 시각이 올바르지 않습니다. 미래 시각인지 확인해 주세요. (%s)" % msg[:160]
    if status == 404:
        return "유튜브 주소를 찾지 못했습니다. (%s)" % msg[:160]
    if status >= 500:
        return "유튜브 서버가 잠시 응답하지 않습니다. 잠시 뒤 다시 시도해 주세요. (%s)" % status
    return "유튜브 오류 %s: %s" % (status, (msg or reason or "알 수 없음")[:180])


# ------------------------------------------------------------------ 클라이언트 키
def normalize_client(raw):
    """client_secrets.json(또는 붙여넣은 JSON)을 {client_id, client_secret, type}으로."""
    if raw is None:
        raise YouTubeError("클라이언트 JSON이 비어 있습니다.")
    if isinstance(raw, str):
        txt = raw.strip()
        if not txt:
            raise YouTubeError("클라이언트 JSON이 비어 있습니다.")
        try:
            raw = json.loads(txt)
        except Exception:
            raise YouTubeError("JSON 형식이 아닙니다. 구글 클라우드 콘솔에서 받은 "
                               "client_secrets.json 파일 내용을 그대로 붙여넣어 주세요.")
    if not isinstance(raw, dict):
        raise YouTubeError("client_secrets.json 형식이 아닙니다.")
    kind = "installed" if "installed" in raw else ("web" if "web" in raw else "")
    node = raw.get(kind) if kind else raw
    if not isinstance(node, dict):
        raise YouTubeError("client_secrets.json 형식이 아닙니다. ('installed' 항목이 없습니다)")
    cid = str(node.get("client_id") or "").strip()
    sec = str(node.get("client_secret") or "").strip()
    if not cid or not sec:
        raise YouTubeError("client_id / client_secret 이 없습니다. "
                           "구글 클라우드 콘솔 → 사용자 인증 정보 → OAuth 클라이언트 ID(데스크톱 앱) JSON을 사용하세요.")
    if not cid.endswith(".apps.googleusercontent.com"):
        raise YouTubeError("client_id 형식이 올바르지 않습니다. (…apps.googleusercontent.com 으로 끝나야 합니다)")
    return {"client_id": cid, "client_secret": sec, "type": kind or "installed",
            "project_id": str(node.get("project_id") or "")}


def save_client(raw, channel=None):
    c = normalize_client(raw)
    p = client_path(channel)
    with open(p, "w", encoding="utf-8") as f:
        json.dump({"installed": {"client_id": c["client_id"], "client_secret": c["client_secret"],
                                 "project_id": c["project_id"],
                                 "auth_uri": AUTH_ENDPOINT, "token_uri": TOKEN_ENDPOINT}},
                  f, ensure_ascii=False, indent=2)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
    return c


def load_client(channel=None):
    p = client_path(channel)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return normalize_client(json.load(f))
    except YouTubeError:
        raise
    except Exception:
        return None


def clear_client(channel=None):
    for p in (client_path(channel),):
        if os.path.isfile(p):
            try:
                os.remove(p)
            except Exception:
                pass
    clear_token(channel=channel)


def _inherit_channel(channel):
    """v2.3.80 — channel 인자가 '승계 채널'(inherit_mode_tokens · 1호 알고보면 TV)인가.

    승계 채널은 자기 토큰 파일이 없고(기존 모드 슬롯을 그대로 씀) 채널 인자로는 "" 가 넘어온다.
    그래서 콘텐츠 mode 의 슬롯(예: story → youtube_token_story.json)을 찾다가, 1호가 시니어 사연으로
    전환된 뒤 슬롯이 비어 업로드가 oauth_missing 으로 막혔다 → 채널이 지정되지 않았을 때와 같은
    슬롯 규칙(모드 슬롯 + MODE_TOKEN_FALLBACK 폴백)을 쓰게 한다.
    전용 토큰 파일을 가진 채널(머니체크 TV·3호 등)은 여기서 False — 그 파일만 보고 폴백하지 않는다.
    """
    ref = str(channel or "").strip()
    if not ref:
        return False
    try:
        s = util.load_settings()
    except Exception:
        s = None
    try:
        prof = channels_mod.resolve(s if isinstance(s, dict) else None, ref)
    except Exception:
        prof = None
    return bool(isinstance(prof, dict) and prof.get("inherit_mode_tokens"))


def _token_read_path(mode=None, channel=None):
    """읽을 토큰 파일 — 수면 낭독은 전용 토큰이 없으면 역사 다큐(역사창고) 토큰을 쓴다 (v2.3.25).

    성재님 2026-12-18 — "역사창고 채널에는 역사 이야기(0원 수면용 역사 낭독이나 역사 다큐)만 쭉 올리도록"
    → 수면 낭독(youtube_token_sleep.json)이 아직 연결돼 있지 않으면 역사 다큐 슬롯의
    역사창고 채널 토큰을 그대로 쓴다. 나중에 수면 전용 채널을 따로 연결하면 그 파일을 우선한다.
    v2.3.41 — channel 을 주면 채널 전용 토큰만 본다(잘못된 채널로 업로드 금지 · 폴백 없음).
    v2.3.80 — 단, 승계 채널(1호 알고보면 TV)은 채널 지정이 없을 때와 같은 슬롯 규칙을 쓴다.
      story(현대 인생사연) 슬롯 youtube_token_story.json 이 없으면 1호 슬롯 health(youtube_token_health.json)로
      폴백(MODE_TOKEN_FALLBACK)해 upload_task · auto_batch · 수동 업로드가 모두 같은 토큰을 찾는다.
    """
    mode = story_mod.normalize_mode(mode)
    if channel and not _inherit_channel(channel):
        return token_path(mode, channel=channel)
    p = token_path(mode)
    if os.path.isfile(p):
        return p
    fb = (getattr(story_mod, "MODE_TOKEN_FALLBACK", {}) or {}).get(mode)
    if fb:
        fp = token_path(fb)
        if os.path.isfile(fp):
            return fp
    return p


def load_token(mode=None, channel=None):
    p = _token_read_path(mode, channel=channel)
    if not os.path.isfile(p):
        return {}
    return util.read_json(p, {}) or {}


def save_token(tok, mode=None, keep_path=False, channel=None):
    """토큰 저장. keep_path=True 면 지금 읽고 있는 파일(폴백 포함)에 그대로 쓴다 — 갱신용 (v2.3.25)."""
    p = _token_read_path(mode, channel=channel) if keep_path else token_path(mode, channel=channel)
    util.write_json(p, tok)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass
    # v2.3.8 — 새 토큰을 저장했으면 지난번 판정(만료/정상)은 버린다. 다음 화면 확인 때 다시 본다.
    try:
        _VERIFY.pop(_vkey(story_mod.normalize_mode(mode or active_mode()), channel), None)
    except Exception:
        pass


def clear_token(mode=None, channel=None):
    p = token_path(mode, channel=channel)
    if os.path.isfile(p):
        try:
            os.remove(p)
        except Exception:
            pass
    try:
        _VERIFY.pop(_vkey(story_mod.normalize_mode(mode or active_mode()), channel), None)
    except Exception:
        pass


def _vkey(mode, channel=None):
    m = story_mod.normalize_mode(mode)
    return ("%s@%s" % (str(channel), m)) if channel else m


# ------------------------------------------------------------------ OAuth
def auth_url(client, redirect_uri, state, challenge, login_hint=""):
    q = {"client_id": client["client_id"], "redirect_uri": redirect_uri,
         "response_type": "code", "scope": SCOPES, "access_type": "offline",
         "include_granted_scopes": "true", "prompt": "consent",
         "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
    if login_hint:
        q["login_hint"] = login_hint
    return AUTH_ENDPOINT + "?" + urllib.parse.urlencode(q)


def _token_request(payload, timeout=120):
    data = urllib.parse.urlencode(payload).encode("utf-8")
    status, _h, body = _http("POST", TOKEN_ENDPOINT, data=data,
                             headers={"Content-Type": "application/x-www-form-urlencoded",
                                      "User-Agent": UA}, timeout=timeout)
    d = _json_body(body)
    if status != 200 or not d.get("access_token"):
        msg = str(d.get("error_description") or d.get("error") or "")
        low = (str(d.get("error") or "") + " " + msg).lower()
        # v2.3.8 — 구글은 error=invalid_grant + error_description="Token has been expired or revoked." 로 준다.
        #   전에는 설명문만 보고 있어 '만료'를 알아보지 못하고 일반 오류로 흘렸다.
        if "invalid_grant" in low or "expired or revoked" in low or "token has been expired" in low:
            raise YouTubeError("유튜브 연결이 만료되었습니다. 설정에서 계정을 다시 연결해 주세요.")
        if "invalid_client" in low:
            raise YouTubeError("클라이언트 ID/보안 비밀이 올바르지 않습니다. "
                               "client_secrets.json을 다시 등록해 주세요.")
        raise YouTubeError("구글 로그인 토큰을 받지 못했습니다. (%s)" % (msg[:160] or status))
    exp = int(d.get("expires_in") or 3500)
    d["expires_at"] = time.time() + exp - 60
    return d


def exchange_code(client, code, redirect_uri, verifier):
    tok = _token_request({"code": code, "client_id": client["client_id"],
                          "client_secret": client["client_secret"],
                          "redirect_uri": redirect_uri, "grant_type": "authorization_code",
                          "code_verifier": verifier})
    return tok


def refresh(client, refresh_token, timeout=120):
    return _token_request({"refresh_token": refresh_token, "client_id": client["client_id"],
                           "client_secret": client["client_secret"], "grant_type": "refresh_token"},
                          timeout=timeout)


def active_mode():
    """지금 화면에서 고른 제작 모드 — 채널 슬롯의 기본값."""
    try:
        return story_mod.normalize_mode(util.load_settings().get("mode"))
    except Exception:
        return story_mod.MODE_HISTORY


def access_token(force=False, mode=None, timeout=120, channel=None):
    mode = story_mod.normalize_mode(mode or active_mode())
    client = load_client(channel)
    if not client:
        raise YouTubeError("유튜브 클라이언트 키(client_secrets.json)가 없습니다. 설정에서 먼저 등록해 주세요.")
    tok = load_token(mode, channel=channel)
    if not tok.get("refresh_token") and not tok.get("access_token"):
        raise YouTubeError("%s 채널이 연결되어 있지 않습니다. 설정 ④에서 '유튜브 계정 연결'을 눌러 주세요."
                           % story_mod.MODE_SHORT[mode])
    if not force and tok.get("access_token") and float(tok.get("expires_at") or 0) > time.time() + 30:
        return tok["access_token"]
    if not tok.get("refresh_token"):
        if tok.get("access_token"):
            return tok["access_token"]
        raise YouTubeError("유튜브 연결 정보가 비어 있습니다. 설정에서 다시 연결해 주세요.")
    try:
        fresh = refresh(client, tok["refresh_token"], timeout=timeout)
    except YouTubeError as ex:
        # v2.3.8 — 갱신이 거부되면(만료·취소) 그 사실을 상태에 남긴다 → 배지가 빨간색 '재연결 필요'로 바뀐다
        if looks_expired(str(ex)):
            note_status(mode, False, str(ex), ch=channel)
        raise
    tok.update({"access_token": fresh["access_token"], "expires_at": fresh["expires_at"],
                "scope": fresh.get("scope") or tok.get("scope", "")})
    save_token(tok, mode, keep_path=True, channel=channel)
    note_status(mode, True, "", ch=channel)
    return tok["access_token"]


def _auth_headers(token=None, ctype="application/json; charset=UTF-8"):
    return {"Authorization": "Bearer " + (token or access_token()),
            "Content-Type": ctype, "User-Agent": UA}


def channel_info(token=None, timeout=120):
    tok = token or access_token()
    status, _h, body = _http("GET", API + "/channels?part=snippet,statistics&mine=true",
                             headers=_auth_headers(tok, "application/json"), timeout=timeout)
    if status != 200:
        raise YouTubeError(_api_error(status, body))
    items = _json_body(body).get("items") or []
    if not items:
        raise YouTubeError("이 구글 계정에 유튜브 채널이 없습니다. "
                           "youtube.com에서 채널을 먼저 만들어 주세요.")
    it = items[0]
    sn = it.get("snippet") or {}
    st = it.get("statistics") or {}
    thumbs = sn.get("thumbnails") or {}
    return {"id": it.get("id", ""), "title": sn.get("title", ""),
            "url": "https://www.youtube.com/channel/" + str(it.get("id", "")),
            "subscribers": st.get("subscriberCount", ""), "videos": st.get("videoCount", ""),
            "thumbnail": (thumbs.get("default") or {}).get("url", "")}


# ------------------------------------------------------------------ 로컬 콜백
_HELLO = """<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8">
<title>영상공장 · 유튜브 연결</title>
<style>body{background:#0a0c11;color:#e9edf6;font-family:"Malgun Gothic",sans-serif;
display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
.box{text-align:center;border:1px solid #242b3a;background:#141822;border-radius:18px;padding:36px 44px}
h1{font-size:19px;margin:0 0 10px}p{color:#95a0b5;font-size:13.5px;line-height:1.7;margin:0}
b{color:#ffd24a}</style></head><body><div class="box">
<h1>%s</h1><p>%s</p></div></body></html>"""


class LoopbackFlow:
    """127.0.0.1 임의 포트로 구글 리다이렉트를 받는 1회용 OAuth 흐름."""

    def __init__(self, client, log=print, mode=None, channel=None):
        self.client = client
        self.log = log
        self.mode = story_mod.normalize_mode(mode or active_mode())
        self.channel = channel or ""
        self.verifier, self.challenge = _pkce_pair()
        self.state = secrets.token_urlsafe(18)
        self.code = None
        self.error = ""
        self.tokens = None
        self.done = threading.Event()
        outer = self

        class H(BaseHTTPRequestHandler):
            server_version = "HistoryMakerOAuth/2.1"

            def log_message(self, *a):
                pass

            def do_GET(self):                                  # noqa: N802
                u = urllib.parse.urlparse(self.path)
                if u.path not in ("/oauth2callback", "/"):
                    self._page(404, "잘못된 주소", "이 창을 닫고 프로그램에서 다시 시도해 주세요.")
                    return
                q = urllib.parse.parse_qs(u.query)
                err = (q.get("error") or [""])[0]
                code = (q.get("code") or [""])[0]
                st = (q.get("state") or [""])[0]
                if err:
                    outer.error = err
                    self._page(400, "연결이 취소되었습니다",
                               "구글 로그인을 마치지 않았습니다. 프로그램으로 돌아가 다시 시도해 주세요.")
                    outer.done.set()
                    return
                if st != outer.state:
                    outer.error = "state 불일치"
                    self._page(400, "보안 확인 실패",
                               "다시 시도해 주세요. (state 값이 맞지 않습니다)")
                    outer.done.set()
                    return
                if not code:
                    self._page(400, "코드가 없습니다", "다시 시도해 주세요.")
                    return
                outer.code = code
                self._page(200, "✅ 유튜브 연결 준비 완료",
                           "이 창을 닫고 <b>영상공장</b> 화면으로 돌아가세요. "
                           "잠시 뒤 채널 이름이 표시됩니다.")
                outer.done.set()

            def _page(self, status, title, msg):
                body = (_HELLO % (title, msg)).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:
                    pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.redirect_uri = "http://127.0.0.1:%d/oauth2callback" % self.port

    # -- url
    def url(self, login_hint=""):
        return auth_url(self.client, self.redirect_uri, self.state, self.challenge,
                        login_hint=login_hint)

    def serve(self):
        t = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        t.start()
        return t

    def close(self):
        try:
            self.httpd.shutdown()
        except Exception:
            pass
        try:
            self.httpd.server_close()
        except Exception:
            pass

    # -- 결과
    def wait(self, timeout=300):
        ok = self.done.wait(timeout)
        if not ok:
            self.close()
            raise YouTubeError("유튜브 로그인 대기 시간이 지났습니다. 설정에서 다시 연결해 주세요.")
        return self.complete(self.code)

    def complete(self, code):
        if not code:
            raise YouTubeError("구글 로그인 결과 코드가 없습니다. 다시 시도해 주세요.")
        tok = exchange_code(self.client, code, self.redirect_uri, self.verifier)
        self.tokens = tok
        self.close()
        return finish_tokens(tok, mode=self.mode, channel=self.channel)


def finish_tokens(tok, log=None, mode=None, channel=None):
    """토큰을 저장하고 채널 정보를 붙여 돌려준다(모드·채널 슬롯별로 저장)."""
    mode = story_mod.normalize_mode(mode or active_mode())
    cur = load_token(mode, channel=channel)
    if not tok.get("refresh_token") and cur.get("refresh_token"):
        tok["refresh_token"] = cur["refresh_token"]
    data = {"access_token": tok.get("access_token", ""),
            "refresh_token": tok.get("refresh_token", ""),
            "expires_at": tok.get("expires_at", time.time() + 3000),
            "scope": tok.get("scope", SCOPES), "token_type": tok.get("token_type", "Bearer"),
            "mode": mode,
            "connected_at": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        info = channel_info(data["access_token"])
        data["channel"] = info
    except YouTubeError as ex:
        data["channel"] = {}
        if log:
            log("채널 정보를 읽지 못했습니다: %s" % str(ex)[:120])
    save_token(data, mode, channel=channel)
    return data


def connect(log=print, open_browser=True, login_hint="", mode=None, channel=None):
    """연결 시작 — {authUrl, redirectUri, state}. 실제 완료는 watcher 스레드가 처리."""
    client = load_client(channel)
    if not client:
        raise YouTubeError("먼저 구글 클라우드 콘솔에서 받은 client_secrets.json을 등록해 주세요.")
    if client.get("type") == "web":
        raise YouTubeError("지금 등록된 키는 '웹 애플리케이션'용입니다. 구글 클라우드 콘솔에서 "
                           "애플리케이션 유형을 '데스크톱 앱'으로 만든 OAuth 클라이언트 JSON을 등록해 주세요.")
    for old in list(_FLOWS.values()):          # 이전에 누른 연결은 정리
        try:
            old.close()
        except Exception:
            pass
    _FLOWS.clear()
    flow = LoopbackFlow(client, log=log, mode=mode, channel=channel)
    flow.serve()
    _FLOWS[flow.state] = flow
    url = flow.url(login_hint=login_hint)
    if open_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    return {"authUrl": url, "redirectUri": flow.redirect_uri, "state": flow.state,
            "port": flow.port}


def wait_connect(state, log=print, timeout=300):
    flow = _FLOWS.get(state)
    if not flow:
        raise YouTubeError("진행 중인 유튜브 연결이 없습니다. 다시 연결해 주세요.")
    try:
        data = flow.wait(timeout=timeout)
        log("유튜브 연결 완료: %s" % ((data.get("channel") or {}).get("title") or "채널"))
        return data
    finally:
        _FLOWS.pop(state, None)


def complete_manual(code_or_url, log=print, state=None):
    """로컬 콜백이 막힌 환경용 — 브라우저 주소창의 URL(또는 code)을 붙여넣어 완료."""
    txt = str(code_or_url or "").strip()
    flow = _FLOWS.get(state) if state else None
    if flow is None and _FLOWS:
        flow = list(_FLOWS.values())[-1]
    if flow is None:
        raise YouTubeError("먼저 '유튜브 계정 연결'을 눌러 주세요.")
    code = txt
    if "code=" in txt:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(txt).query or txt.split("?", 1)[-1])
        code = (q.get("code") or [""])[0]
    if not code:
        raise YouTubeError("주소에 code 값이 없습니다.")
    try:
        data = flow.complete(code)
        log("유튜브 연결 완료(직접 입력): %s"
            % ((data.get("channel") or {}).get("title") or "채널"))
        return data
    finally:
        _FLOWS.pop(flow.state, None)


def disconnect(log=print, mode=None, channel=None):
    mode = story_mod.normalize_mode(mode or active_mode())
    tok = load_token(mode, channel=channel)
    if tok.get("refresh_token"):
        try:
            _http("POST", REVOKE_ENDPOINT,
                  data=urllib.parse.urlencode({"token": tok["refresh_token"]}).encode(),
                  headers={"Content-Type": "application/x-www-form-urlencoded"})
        except Exception:
            pass
    clear_token(mode, channel=channel)
    log("유튜브 연결을 해제했습니다.")


# ---------------------------------------------------------------- 상태 한 곳에서 판정 (v2.3.8)
# 성재님 2026-12-15: "유튜브 연결이 왜 둘 다 틀려?"
#   화면 위 알약은 '🟢 역사 · 유튜브 연결됨', 그 아래 줄은 '댓글 권한 없음',
#   실제 작업은 '업로드 실패 · 유튜브 로그인이 만료되었습니다' — 세 곳이 서로 달랐다.
#   → 토큰 파일이 '있다'는 것만으로 연결됨이라 하지 않는다.
#     실제로 갱신(refresh)과 채널 조회를 해 보고, 만료됐거나 댓글 권한(force-ssl)이 없으면
#     한 가지 상태('재연결 필요')로 묶어 화면 전체가 같은 말을 하게 한다.
VERIFY_TTL = 300            # 확인 결과를 기억하는 시간(초) — 화면이 자주 물어도 구글을 때리지 않는다
VERIFY_TIMEOUT = 15         # 상태 확인은 짧게 (인터넷이 죽어도 화면이 멈추지 않게)
_VERIFY = {}                # mode -> {"at": 시각, "ok": bool, "error": str, "channel": {...}}


def looks_expired(message):
    """'만료·재연결 필요'로 봐야 하는 오류인가 — 인터넷 오류와 구분한다."""
    low = str(message or "").lower()
    return any(w in low for w in ("만료", "재연결", "다시 연결", "invalid_grant",
                                  "invalid token", "unauthorized", "401",
                                  "expired or revoked", "token has been expired"))


def note_status(mode=None, ok=None, error="", channel=None, ch=None):
    """토큰이 살아 있는지 확인한 결과를 기억한다(ok=None 이면 읽기만).

    v2.3.41 — ch: 채널 프로필 id (채널별 확인 결과 분리 · channel 인자는 표시용 정보 dict 그대로)
    """
    m = story_mod.normalize_mode(mode or active_mode())
    cur = dict(_VALID_OR_EMPTY(m, ch=ch))
    if ok is None:
        return cur
    cur.update({"at": time.time(), "ok": bool(ok), "error": str(error or "")[:240]})
    if channel:
        cur["channel"] = channel
    _VERIFY[_vkey(m, ch)] = cur
    return cur


def _VALID_OR_EMPTY(mode, ch=None):
    v = _VERIFY.get(_vkey(mode, ch))
    return v if isinstance(v, dict) else {}


def verified(mode=None, ttl=VERIFY_TTL, channel=None):
    """최근에 확인한 결과(ttl 안) — 없으면 None."""
    m = story_mod.normalize_mode(mode or active_mode())
    v = _VALID_OR_EMPTY(m, ch=channel)
    if not v:
        return None
    try:
        if time.time() - float(v.get("at") or 0) > float(ttl or VERIFY_TTL):
            return None
    except Exception:
        return None
    return v


def verify(mode=None, ttl=VERIFY_TTL, timeout=VERIFY_TIMEOUT, log=None, channel=None):
    """저장된 토큰으로 구글에 한 번 물어 실제 유효성·채널을 확인한다.

    · 성공하면 채널 이름까지 새로 받아 토큰 파일에 남긴다.
    · 갱신 거부(invalid_grant)·401 은 '만료'로 확정한다.
    · 인터넷·서버 오류는 만료로 단정하지 않는다(마지막 확인 결과를 그대로 둔다).
    """
    m = story_mod.normalize_mode(mode or active_mode())
    tok = load_token(m, channel=channel)
    if not (tok.get("refresh_token") or tok.get("access_token")):
        return None                      # 토큰이 없는 것은 '만료'가 아니다 — 판정하지 않는다
    cached = verified(m, ttl=ttl, channel=channel)
    if cached:
        return cached
    try:
        token = access_token(force=bool(tok.get("refresh_token")), mode=m, timeout=timeout,
                             channel=channel)
        info = channel_info(token, timeout=timeout)
    except YouTubeError as ex:
        msg = str(ex)
        if looks_expired(msg):
            note_status(m, False, msg, ch=channel)
            return verified(m, ttl=ttl, channel=channel)
        if log:
            log("유튜브 상태 확인을 보류합니다(인터넷·서버 문제): %s" % msg[:120])
        return verified(m, ttl=ttl, channel=channel)
    except Exception as ex:
        if log:
            log("유튜브 상태 확인을 보류합니다: %s" % str(ex)[:120])
        return verified(m, ttl=ttl, channel=channel)
    ch = (info or {}).get("channel") or {}
    if ch:
        cur = load_token(m, channel=channel)
        cur["channel"] = ch
        try:
            # v2.3.80 — 읽고 있던 슬롯 파일(폴백 포함)에 그대로 쓴다 (전용 슬롯 파일을 새로 만들지 않음)
            save_token(cur, m, keep_path=True, channel=channel)
        except Exception:
            pass
    return note_status(m, True, "", channel=ch, ch=channel)


def _reset_status_for_tests():
    _VERIFY.clear()


def status(mode=None, verify_net=False, channel=None):
    """화면·서버가 함께 쓰는 유튜브 상태 — 한 곳에서만 판정한다.

    state: none(연결 없음) · expired(토큰 만료) · comment(댓글 권한 없음) · ok(정상)
    needsReconnect: 만료됐거나 댓글 권한이 없어 설정 ④에서 다시 연결해야 하는 상태
    """
    mode = story_mod.normalize_mode(mode or active_mode())
    client = None
    client_err = ""
    try:
        client = load_client(channel)
    except YouTubeError as ex:
        client_err = str(ex)
    tok = load_token(mode, channel=channel)
    ch = tok.get("channel") or {}
    token_present = bool(tok.get("refresh_token") or tok.get("access_token"))
    v = None
    if token_present:
        v = verify(mode, log=None, channel=channel) if verify_net else verified(mode, channel=channel)
    token_valid = None if v is None else bool(v.get("ok"))
    expired = bool(token_present and token_valid is False)
    can_cmt = can_comment(mode, channel=channel)
    connected = bool(token_present and not expired)
    if not token_present:
        state = "none"
    elif expired:
        state = "expired"
    elif not can_cmt:
        state = "comment"
    else:
        state = "ok"
    reason = ""
    if state == "expired":
        reason = ((v or {}).get("error")
                  or "유튜브 로그인이 만료되었습니다. 설정 ④에서 다시 연결해 주세요.")
    elif state == "comment":
        reason = ("댓글 자동 작성 권한(youtube.force-ssl)이 없습니다. "
                  "설정 ④에서 다시 연결하면 첫 댓글까지 자동으로 답니다.")
    return {"clientReady": bool(client), "clientType": (client or {}).get("type", ""),
            "clientIdMasked": util.mask_key((client or {}).get("client_id", "")) if client else "",
            "clientError": client_err,
            "mode": mode,
            "channelId": str(channel or ""),
            "tokenFile": os.path.basename(_token_read_path(mode, channel=channel)),
            "connected": connected,
            "tokenPresent": token_present,
            "tokenValid": token_valid,
            "needsReconnect": bool(token_present and (expired or not can_cmt)),
            "state": state,
            "reason": reason,
            "canComment": can_cmt,
            "channel": {"title": ch.get("title", ""), "id": ch.get("id", ""),
                        "url": ch.get("url", ""), "subscribers": ch.get("subscribers", "")} if ch else {},
            "connectedAt": tok.get("connected_at", ""),
            "tokenExpiresAt": int(tok.get("expires_at") or 0),
            "checkedAt": (v or {}).get("at", 0)}


def is_connected(mode=None, channel=None):
    """업로드해도 되는 상태인가 — 토큰이 있고, 만료로 확인되지 않았을 때."""
    return bool(status(mode, channel=channel).get("connected"))


def scopes_of(tok=None, mode=None, channel=None):
    t = tok if isinstance(tok, dict) else load_token(mode, channel=channel)
    return [s for s in str(t.get("scope") or "").split() if s]


def can_comment(mode=None, channel=None):
    """댓글 자동 작성 권한(youtube.force-ssl)이 있는지 — 기존 연결은 다시 연결해야 한다."""
    return COMMENT_SCOPE in scopes_of(mode=mode, channel=channel)


def _bearer(mode=None, channel=None):
    """저장된 액세스 토큰이 아직 살아 있으면 그대로, 아니면 새로 받는다."""
    tok = load_token(mode, channel=channel)
    at = str(tok.get("access_token") or "")
    if at and float(tok.get("expires_at") or 0) > time.time() + 30:
        return at
    return access_token(mode=mode, channel=channel)


def post_comment(video_id, text, token=None, log=print, mode=None, channel=None):
    """채널 본인 계정으로 영상에 첫 댓글을 단다(commentThreads.insert).

    · 상단 '고정'은 유튜브 API에 없어 스튜디오에서 한 번 눌러야 한다(engine/story.PIN_HINT).
    · youtube.force-ssl 권한이 없는 예전 연결이면 이유를 분명히 알린다.
    """
    mode = story_mod.normalize_mode(mode or active_mode())
    vid = str(video_id or "").strip()
    body_text = str(text or "").strip()
    if not vid:
        raise YouTubeError("댓글을 달 영상 ID가 없습니다.")
    if not body_text:
        raise YouTubeError("댓글 내용이 비어 있습니다.")
    if token is None and not can_comment(mode, channel=channel):
        raise YouTubeError("댓글 자동 작성 권한(youtube.force-ssl)이 없습니다. "
                           "설정 ④에서 유튜브를 다시 연결하면 켜집니다.")
    payload = {"snippet": {"videoId": vid,
                           "topLevelComment": {"snippet": {"textOriginal": body_text[:9000]}}}}
    status, _h, body = _http(
        "POST", API + "/commentThreads?part=snippet",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + (token or _bearer(mode, channel=channel)),
                 "Content-Type": "application/json; charset=UTF-8",
                 "User-Agent": UA}, timeout=120)
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, body))
    d = _json_body(body)
    cid = str(d.get("id") or ((d.get("snippet") or {}).get("topLevelComment") or {}).get("id") or "")
    if log:
        log("첫 댓글을 올렸습니다 (고정은 유튜브 스튜디오에서 한 번 눌러 주세요)")
    return {"commentId": cid, "posted": True, "pinned": False,
            "url": ("https://www.youtube.com/watch?v=%s&lc=%s" % (vid, cid)) if cid else "",
            "pinHint": story_mod.PIN_HINT}


# ------------------------------------------------------------------ 공개 상태 변경 (v2.3.87)
def set_video_privacy(video_id, privacy="unlisted", token=None, log=None, mode=None, channel=None):
    """v2.3.87 — 이미 올린 영상의 공개 상태만 바꾼다 (videos.list part=status → videos.update part=status).

    · 퀄리티(제목·설명·태그)는 건드리지 않고 status.privacyStatus 만 바꿔 PUT 한다.
    · 그 사이 새 공지·댓글을 잃지 않게 현재 status 를 읽어 합쳐 PUT 한다.
    · 돌려주는 dict: {id, privacy, previous, ok}
    """
    vid = str(video_id or "").strip()
    pv = str(privacy or "").strip().lower()
    if not vid:
        raise YouTubeError("공개 상태를 바꿀 영상 ID가 없습니다.")
    if pv not in ("public", "unlisted", "private"):
        raise YouTubeError("공개 상태는 public · unlisted · private 중 하나여야 합니다: %s" % pv[:20])
    mode = story_mod.normalize_mode(mode or active_mode())
    tok = token or _bearer(mode, channel=channel)
    hdr = {"Authorization": "Bearer " + tok, "User-Agent": UA}
    status, _h, body = _http("GET", API + "/videos?part=status&id=" + urllib.parse.quote(vid),
                             headers=hdr, timeout=60)
    if status != 200:
        raise YouTubeError(_api_error(status, body))
    d = _json_body(body)
    items = d.get("items") or []
    if not items:
        raise YouTubeError("영상 %s 를 찾지 못했습니다 (이 채널의 영상이 아니거나 ID 오류입니다)." % vid)
    cur = dict(items[0].get("status") or {})
    prev = str(cur.get("privacyStatus") or "")
    new = {k: cur.get(k) for k in ("privacyStatus", "embeddable", "license", "publicStatsViewable",
                                    "selfDeclaredMadeForKids", "containsSyntheticMedia", "uploadStatus",
                                    "madeForKids")
           if k in cur}
    new["privacyStatus"] = pv
    out = _yt_api("PUT", API + "/videos?part=status", tok, {"id": vid, "status": new}, timeout=60)
    got = str(((out.get("status") or {}).get("privacyStatus")) or pv)
    if log:
        log("영상 %s 공개 상태 %s → %s 로 바꿨습니다" % (vid, prev or "?", got))
    return {"ok": True, "id": vid, "privacy": got, "previous": prev}


# ------------------------------------------------------------------ 업로드
def build_video_body(title, description, tags=None, privacy="private", publish_at=None,
                     category_id=CATEGORY_EDUCATION, made_for_kids=False, language="ko",
                     synthetic_media=SYNTHETIC_MEDIA_DEFAULT):
    """videos.insert 요청 본문.

    v2.3.9 — status.containsSyntheticMedia: AI 그림·합성 영상을 유튜브 가이드대로 표시한다.
      (사용자가 유튜브 스튜디오에서 '변형/합성 콘텐츠'를 다시 끄더라도, 올릴 때마다 켜진다.)
    """
    status = {"privacyStatus": privacy if privacy in ("public", "unlisted", "private") else "private",
              "selfDeclaredMadeForKids": bool(made_for_kids),
              "containsSyntheticMedia": bool(synthetic_media),
              "embeddable": True, "license": "youtube"}
    if publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = publish_at
    return {"snippet": {"title": str(title)[:100],
                        "description": str(description or "")[:4900],
                        "tags": [str(t)[:60] for t in (tags or [])][:40],
                        "categoryId": str(category_id),
                        "defaultLanguage": language,
                        "defaultAudioLanguage": language},
            "status": status}


def upload_video(file_path, title, description, tags=None, privacy="unlisted",
                 publish_at=None, thumbnail_path=None, category_id=CATEGORY_EDUCATION,
                 made_for_kids=False, log=print, token=None, mode=None,
                 synthetic_media=SYNTHETIC_MEDIA_DEFAULT):
    """리줌어블 업로드 → (선택) 썸네일 등록. {videoId, url, privacy, publishAt, thumbnail}

    v2.3.9 — 올리기 전에 제목·설명·태그를 검사하고(validate_metadata),
      AI 그림·합성 영상 표시(containsSyntheticMedia)를 켠다.
    """
    if not os.path.isfile(file_path):
        raise YouTubeError("업로드할 영상 파일이 없습니다: %s" % file_path)
    size = os.path.getsize(file_path)
    if size <= 0:
        raise YouTubeError("영상 파일이 비어 있습니다: %s" % file_path)
    tok = token or _bearer(mode)
    meta = validate_metadata(title, description, tags)
    for w in meta["warnings"]:
        if log:
            log("메타데이터 확인: " + w)
    title, description, tags = meta["title"], meta["description"], meta["tags"]
    body = build_video_body(title, description, tags, privacy, publish_at,
                            category_id=category_id, made_for_kids=made_for_kids,
                            synthetic_media=synthetic_media)
    init_url = (UPLOAD + "/videos?uploadType=resumable&part=snippet,status"
                "&notifySubscribers=true")
    status, headers, resp = _http(
        "POST", init_url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + tok,
                 "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size),
                 "X-Upload-Content-Type": "video/mp4",
                 "User-Agent": UA}, timeout=120)
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, resp))
    location = headers.get("location") or headers.get("Location")
    if not location:
        raise YouTubeError("업로드 주소를 받지 못했습니다. 잠시 뒤 다시 시도해 주세요.")
    if log:
        log("업로드 시작: %s (%.1fMB)" % (str(title)[:60], size / 1048576.0))

    video = _put_chunks(location, file_path, size, tok, log=log)
    vid = str(video.get("id") or "")
    if not vid:
        raise YouTubeError("업로드 응답에 영상 ID가 없습니다.")
    out = {"videoId": vid, "url": "https://youtu.be/" + vid,
           "privacy": (video.get("status") or {}).get("privacyStatus") or body["status"]["privacyStatus"],
           "syntheticMedia": bool(body["status"].get("containsSyntheticMedia")),
           "publishAt": (video.get("status") or {}).get("publishAt") or (publish_at or ""),
           "thumbnail": False, "title": (video.get("snippet") or {}).get("title") or title}
    if thumbnail_path and os.path.isfile(thumbnail_path):
        try:
            set_thumbnail(vid, thumbnail_path, token=tok, log=log)
            out["thumbnail"] = True
        except YouTubeError as ex:
            if log:
                log("썸네일 등록은 건너뜁니다: %s" % str(ex)[:140])
    if log:
        when = ("예약 " + out["publishAt"]) if out.get("publishAt") else out["privacy"]
        log("업로드 완료: %s (%s)" % (out["url"], when))
    return out


def _put_chunks(location, path, size, token, log=print, tries=3):
    pos = 0
    last = {}
    with open(path, "rb") as f:
        while pos < size:
            f.seek(pos)
            chunk = f.read(CHUNK)
            end = pos + len(chunk) - 1
            headers = {"Authorization": "Bearer " + token,
                       "Content-Type": "video/mp4",
                       "Content-Length": str(len(chunk)),
                       "Content-Range": "bytes %d-%d/%d" % (pos, end, size),
                       "User-Agent": UA}
            for attempt in range(tries):
                status, _h, body = _http("PUT", location, data=chunk, headers=headers,
                                         timeout=600)
                if status in (200, 201):
                    if log:
                        log("업로드 100% 완료")
                    return _json_body(body)
                if status == 308:                      # 아직 더 보내야 함
                    rng = _h.get("range") or ""
                    if log:
                        log("업로드 %d%% (%d/%dMB)" % (int(100.0 * (end + 1) / size),
                                                      (end + 1) // 1048576, size // 1048576))
                    break
                if status in (429, 500, 502, 503, 504) and attempt < tries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise YouTubeError(_api_error(status, body))
            else:
                raise YouTubeError("업로드가 계속 실패합니다. 인터넷 연결을 확인해 주세요.")
            pos = end + 1
    # 마지막 청크에서 308만 받은 경우(서버가 마무리 중) → 빈 PUT으로 결과 확인
    for _ in range(5):
        status, _h, body = _http("PUT", location, data=b"",
                                 headers={"Authorization": "Bearer " + token,
                                          "Content-Length": "0",
                                          "Content-Range": "bytes */%d" % size,
                                          "User-Agent": UA}, timeout=300)
        if status in (200, 201):
            return _json_body(body)
        time.sleep(2)
    return last


def set_thumbnail(video_id, image_path, token=None, log=print):
    ctype = "image/png" if str(image_path).lower().endswith(".png") else "image/jpeg"
    with open(image_path, "rb") as f:
        data = f.read()
    status, _h, body = _http("POST", UPLOAD + "/thumbnails/set?videoId=" + urllib.parse.quote(video_id),
                             data=data,
                             headers={"Authorization": "Bearer " + (token or access_token()),
                                      "Content-Type": ctype, "Content-Length": str(len(data)),
                                      "User-Agent": UA}, timeout=180)
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, body))
    return True


def upload_shorts(file_path, title, description, tags=None, privacy="unlisted",
                  publish_at=None, log=print, token=None):
    return upload_video(file_path, title, description, tags=tags, privacy=privacy,
                        publish_at=publish_at, thumbnail_path=None, log=log, token=token)


# ------------------------------------------------------------------ v2.3.57 — ② AI 자동 댓글 답글용
#  commentThreads.list (읽기) · comments.insert (답글) — 부모 댓글은 commentThreads.insert 로,
#  답글(자식 댓글)은 comments.insert(parentId) 로 단다.
def list_comments(video_id, max_results=20, token=None, log=None, mode=None, channel=None):
    """영상의 최신 댓글 목록 → [{id, text, authorChannelId, likeCount, publishedAt}]."""
    vid = str(video_id or "").strip()
    if not vid:
        return []
    tok = token or _bearer(mode, channel=channel)
    url = (API + "/commentThreads?part=snippet&videoId=" + urllib.parse.quote(vid)
           + "&maxResults=%d&order=time&textFormat=plainText" % max(1, min(100, int(max_results or 20))))
    status, _h, body = _http("GET", url, headers={"Authorization": "Bearer " + tok,
                                                  "User-Agent": UA}, timeout=60)
    if status == 403:
        raise YouTubeError("댓글 자동 답글 권한(youtube.force-ssl)이 없습니다. "
                           "설정 ④에서 유튜브를 다시 연결하면 켜집니다.")
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, body))
    d = _json_body(body)
    out = []
    for it in (d.get("items") or []):
        sn = ((it.get("snippet") or {}).get("topLevelComment") or {}).get("snippet") or {}
        cid = (it.get("snippet") or {}).get("topLevelComment", {}).get("id") or it.get("id") or ""
        # v2.3.65 — 자기 채널·고정 댓글 판별용 작성자 정보 (authorDisplayName · authorChannelUrl) 도 싣는다
        out.append({"id": str(cid), "text": str(sn.get("textDisplay") or sn.get("textOriginal") or ""),
                    "authorChannelId": str((sn.get("authorChannelId") or {}).get("value") or ""),
                    "authorDisplayName": str(sn.get("authorDisplayName") or ""),
                    "authorChannelUrl": str(sn.get("authorChannelUrl") or ""),
                    "likeCount": int(sn.get("likeCount") or 0),
                    "publishedAt": str(sn.get("publishedAt") or "")})
    return out


def reply_comment(video_id, comment_id, text, token=None, log=None, mode=None, channel=None):
    """부모 댓글(comment_id)에 답글을 단다 (comments.insert · youtube.force-ssl 필요)."""
    vid = str(video_id or "").strip()
    pid = str(comment_id or "").strip()
    body_text = str(text or "").strip()
    if not vid or not pid:
        raise YouTubeError("답글을 달 댓글 ID가 없습니다.")
    if not body_text:
        raise YouTubeError("답글 내용이 비어 있습니다.")
    tok = token or _bearer(mode, channel=channel)
    payload = {"snippet": {"parentId": pid, "textOriginal": body_text[:9000]}}
    status, _h, body = _http(
        "POST", API + "/comments?part=snippet",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": "Bearer " + tok,
                 "Content-Type": "application/json; charset=UTF-8", "User-Agent": UA}, timeout=60)
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, body))
    d = _json_body(body)
    if log:
        log("AI 자동 댓글 답글 등록: %s" % (d.get("id") or pid))
    return {"ok": True, "commentId": str(d.get("id") or ""), "parentId": pid}


# ------------------------------------------------------------------ v2.3.57 — ⑪ 채널별 재생목록 자동 분류
#  알고보면 TV → '일상·도시 원리' · 머니체크 TV → '생활 금융'
#  권한(force-ssl/youtube)이 없으면 안전하게 skip + 로그 (업로드를 막지 않는다).
PLAYLIST_BY_FORMAT = {"curiosity": "일상·도시 원리", "moneycheck": "생활 금융"}
PLAYLIST_SCOPES = ("https://www.googleapis.com/auth/youtube.force-ssl",
                   "https://www.googleapis.com/auth/youtube")


def playlist_title_for(fmt=""):
    """포맷 → 재생목록 이름 (모르면 '')."""
    f = str(fmt or "").strip().lower()
    return PLAYLIST_BY_FORMAT.get(f, "")


def can_playlist(tok=None, mode=None, channel=None):
    """재생목록 추가 권한(youtube / force-ssl)이 있는가."""
    try:
        sc = scopes_of(tok=tok, mode=mode, channel=channel)
    except Exception:
        sc = []
    return any(s in sc for s in PLAYLIST_SCOPES)


def _yt_api(method, url, tok, body=None, timeout=60):
    status, _h, resp = _http(method, url,
                             data=(json.dumps(body, ensure_ascii=False).encode("utf-8")
                                   if body is not None else None),
                             headers={"Authorization": "Bearer " + tok,
                                      "Content-Type": "application/json; charset=UTF-8",
                                      "User-Agent": UA}, timeout=timeout)
    if status not in (200, 201):
        raise YouTubeError(_api_error(status, resp))
    return _json_body(resp)


class _PlaylistApi(object):
    """기본 YouTube Data API 재생목록 호출 (테스트에서는 같은 메서드를 가진 대역을 주입)."""

    def __init__(self, tok):
        self.tok = tok

    def find(self, title):
        d = _yt_api("GET", API + "/playlists?part=snippet&mine=true&maxResults=50", self.tok)
        for it in (d.get("items") or []):
            if str(((it.get("snippet") or {}).get("title") or "")).strip() == str(title).strip():
                return str(it.get("id") or "")
        return ""

    def create(self, title):
        d = _yt_api("POST", API + "/playlists?part=snippet,status", self.tok,
                    {"snippet": {"title": str(title)[:100], "description": ""},
                     "status": {"privacyStatus": "public"}})
        return str(d.get("id") or "")

    def add(self, video_id, playlist_id):
        d = _yt_api("POST", API + "/playlistItems?part=snippet", self.tok,
                    {"snippet": {"playlistId": playlist_id,
                                 "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
        return str(d.get("id") or "")


def auto_playlist_video(video_id, fmt="", mode=None, preset="", channel=None, channel_name="",
                        token=None, api=None, log=None, scopes=None):
    """채널 포맷에 맞는 재생목록에 방금 올린 영상을 자동 추가 → 결과 dict.

    권한이 없으면 {"ok": True, "skipped": True, "reason": ...} 로 안전하게 건너뛴다.
    api 는 find(title)/create(title)/add(video_id, playlist_id) 를 가진 대신 객체(테스트용).
    """
    log = log or (lambda *_: None)
    out = {"ok": True, "skipped": False, "added": False, "playlist": "", "playlistId": "",
           "videoId": str(video_id or ""), "reason": ""}
    vid = str(video_id or "").strip()
    if not vid:
        out.update(skipped=True, reason="영상 ID 없음")
        return out
    f = str(fmt or "").strip().lower()
    if not f:
        try:
            from . import formats as _fm
            f = _fm.detect(mode or "health", preset, "", channel or "", channel_name, "")
        except Exception:
            f = ""
    title = playlist_title_for(f)
    if not title:
        out.update(skipped=True, reason="이 포맷은 자동 재생목록 대상이 아닙니다 (%s)" % (f or "?"))
        return out
    out["playlist"] = title
    tok = token
    if api is None:
        if scopes is None:
            try:
                scopes = scopes_of(mode=mode, channel=channel)
            except Exception:
                scopes = []
        if not any(s in (scopes or []) for s in PLAYLIST_SCOPES):
            out.update(skipped=True, reason="재생목록 권한(youtube.force-ssl)이 없어 건너뜁니다")
            log("재생목록 자동 분류: 권한 없음 — 안전하게 건너뜁니다 (%s)" % title)
            return out
        try:
            tok = tok or _bearer(mode, channel=channel)
            api = _PlaylistApi(tok)
        except Exception as ex:
            out.update(skipped=True, reason=str(ex)[:160])
            log("재생목록 자동 분류 건너됨: %s" % str(ex)[:120])
            return out
    try:
        pid = str(api.find(title) or "")
        if not pid:
            pid = str(api.create(title) or "")
        if not pid:
            out.update(ok=False, reason="재생목록을 찾거나 만들지 못했습니다")
            return out
        api.add(vid, pid)
        out.update(added=True, playlistId=pid)
        log("재생목록 자동 분류: '%s' 에 영상 추가 (%s)" % (title, vid))
    except YouTubeError as ex:
        msg = str(ex)
        low = msg.lower()
        if "403" in msg or "scope" in low or "permission" in low or "forbidden" in low:
            out.update(skipped=True, reason="재생목록 권한이 없어 건너뜁니다: %s" % msg[:120])
            log("재생목록 자동 분류: 권한 없음 — 안전하게 건너뜁니다 (%s)" % title)
        else:
            out.update(ok=False, reason=msg[:200])
            log("재생목록 자동 분류 실패: %s" % msg[:120])
    except Exception as ex:
        out.update(ok=False, reason=str(ex)[:200])
        log("재생목록 자동 분류 실패: %s" % str(ex)[:120])
    return out
