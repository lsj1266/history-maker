# -*- coding: utf-8 -*-
"""v2.3.44 — 편 간 실사 사진 중복 방지(cross-episode dedup) 기록.

성재님 2026-12-25 "사진도 다른실사도 써. 1편거 반복해서 쓰지말고"

· 이 PC의 `used_media.json` 에 **이미 쓴 무료 실사 사진·영상의 id·url** 을 채널별로 작게 기록한다.
· 다음 편 검색(`health.resolve_photos` · `health.expand_cuts`)은 이 기록의 id·url 을
  `skip_ids`·`skip_urls` 로 넘겨받아 자동으로 피한다 → 매 편 새 실사 사진이 뽑힌다.
· 같은 편 안에서도 `expand_cuts` 의 used_urls·used_ids 가 이미 쓴 자산을 막는다.
· 이 파일은 사용자 데이터 — updater(PROTECTED_FILES) · build_release(SKIP_FILES) · .gitignore
  에서 보호해 자동 업데이트·배포 ZIP 이 덮어쓰지 않는다.
"""
import os
import time

from . import util

FILENAME = "used_media.json"
MAX_ITEMS = 4000            # 파일이 커지지 않게 전체 기록 상한(오래된 것부터 버림)


def default_path():
    """이 PC 의 used_media.json 경로 (util.BASE 기준)."""
    return os.path.join(util.BASE, FILENAME)


def normalize_url(url):
    """쿼리·조각·대소문자 차이를 없앤 URL 키."""
    u = str(url or "").strip().split("?")[0].split("#")[0].strip().lower()
    return u


def item_keys(rec):
    """레코드(또는 id/url dict) → 기록 키 목록 ['id:123', 'url:https://…']."""
    if not isinstance(rec, dict):
        rec = {"url": str(rec or "")}
    out = []

    def add(k):
        if k not in out:
            out.append(k)

    for k in ("id", "photo_id", "asset_id", "video_asset_id"):
        v = rec.get(k)
        if v is not None and str(v).strip() != "":
            add("id:" + str(v).strip())
    for k in ("url", "photo_url", "asset_url", "video_url"):
        u = normalize_url(rec.get(k))
        if u:
            add("url:" + u)
    return out


def load(path=None):
    """기록 파일 읽기 → {'version':1, 'items':[…], 'updated':…} (없으면 빈 구조)."""
    p = path or default_path()
    try:
        d = util.read_json(p, {}) or {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("items"), list):
        d["items"] = []
    return d


def save(d, path=None):
    p = path or default_path()
    try:
        util.write_json(p, d)
    except Exception:
        pass
    return p


def used_keys(channel="", path=None):
    """이전 편에서 쓴 id/url 키 집합 — 같은 채널 + 전체 공용('*') 기록을 함께 본다."""
    d = load(path)
    ch = str(channel or "").strip()
    out = set()
    for it in d.get("items") or []:
        if not isinstance(it, dict):
            continue
        ic = str(it.get("channel") or "*")
        if ic in ("*", "", ch) or ch == "":
            for k in (it.get("keys") or []):
                out.add(str(k))
    return out


def used_sets(channel="", path=None):
    """(used_ids, used_urls) — health 검색기(used_ids·used_urls)에 그대로 넘기는 형태."""
    keys = used_keys(channel, path)
    ids, urls = set(), set()
    for k in keys:
        if k.startswith("id:"):
            ids.add(k[3:])
        elif k.startswith("url:"):
            urls.add(k[4:])
    return ids, urls


def remember(records, channel="", episode="", path=None, kind="photo"):
    """이번 편에서 실제로 쓴 실사 사진·영상 기록을 used_media.json 에 더한다 → 새로 더한 건수."""
    d = load(path)
    items = [it for it in (d.get("items") or []) if isinstance(it, dict)]
    have = set()
    for it in items:
        for k in (it.get("keys") or []):
            have.add(str(k))
    ch = str(channel or "").strip() or "*"
    ep = str(episode or "").strip()[:80]
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    added = 0
    for rec in (records or []):
        if not isinstance(rec, dict):
            continue
        keys = [k for k in item_keys(rec) if k not in have]
        if not keys:
            continue
        src = str(rec.get("source") or rec.get("photo_source") or "")[:24]
        items.append({"keys": keys, "channel": ch, "episode": ep,
                      "source": src, "kind": str(rec.get("kind") or kind)[:12], "at": now})
        have.update(keys)
        added += 1
    if len(items) > MAX_ITEMS:
        items = items[-MAX_ITEMS:]
    d["items"] = items
    d["updated"] = now
    d["version"] = 1
    save(d, path)
    return added


def clear(path=None):
    """시험·초기화용 — 기록 비우기."""
    return save({"version": 1, "items": [], "updated": ""}, path)
