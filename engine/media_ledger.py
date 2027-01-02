# -*- coding: utf-8 -*-
"""v2.3.90 — 🗂 채널별 최근 사용 실사 장부 (used_media_ledger.json · 편 간 중복 금지).

성재님 2027-01-02 — `"영상사진이 너무반복된다."`
한 편 안에서 같은 사진을 안 쓰는 것(used_media.json)만으로는 부족했다:
다음 편에서 **같은 사진이 또** 썸네일·배경으로 나왔다(오디오북 1·2편 배경이 같은 사진).

이 장부는 채널마다 최근에 쓴 실사 사진의 **id · url · 파일해시 · 지각해시(dHash)** 를
남기고, 다음 편 수집(머니체크 실사 풀 · 오디오북 액자/배경)에서 그 사진을 건너뛰게 한다.
  · 이 PC 전용 사용자 데이터 — updater(PROTECTED_FILES) · build_release(SKIP_FILES) · .gitignore 보호.
  · 파일은 `used_media_ledger.json` 하나. 채널별 최근 MAX_PER_CHANNEL 장만 남긴다(오래된 것부터 버림).
"""
import hashlib
import os
import time

from . import util

FILENAME = "used_media_ledger.json"
MAX_PER_CHANNEL = 160          # 채널당 최근 ~4편 분량(편당 30~50장)만 남긴다
HAMMING_SAME = 8               # dHash 64비트가 이 이하로 다르면 '같은 사진처럼 보임'


def default_path():
    return os.path.join(util.BASE, FILENAME)


def norm_url(url):
    return str(url or "").strip().split("?")[0].split("#")[0].strip().lower()


def file_sha1(path):
    try:
        h = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 16), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def file_dhash(path):
    """8×8 차이 해시(64비트 hex). 실패하면 ''."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            g = im.convert("L").resize((9, 8), Image.LANCZOS)
            px = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
        if len(px) != 72:
            return ""
        bits = 0
        for y in range(8):
            row = px[y * 9:(y + 1) * 9]
            for x in range(8):
                bits = (bits << 1) | (1 if row[x] > row[x + 1] else 0)
        return "%016x" % bits
    except Exception:
        return ""


def load(path=None):
    p = path or default_path()
    try:
        d = util.read_json(p, {}) or {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        d = {}
    if not isinstance(d.get("channels"), dict):
        d["channels"] = {}
    return d


def save(d, path=None):
    p = path or default_path()
    try:
        util.write_json(p, d)
    except Exception:
        pass
    return p


def _item_of(rec):
    """레코드 → 장부 항목 {id, url, sha1, dhash} (없는 값은 빈 문자열)."""
    if not isinstance(rec, dict):
        rec = {"url": str(rec or "")}
    rid = ""
    for k in ("id", "photo_id", "asset_id", "photo_asset_id"):
        v = rec.get(k)
        if v is not None and str(v).strip() not in ("", "None"):
            rid = str(v).strip()
            break
    url = ""
    for k in ("url", "photo_url", "asset_url"):
        u = norm_url(rec.get(k))
        if u:
            url = u
            break
    p = ""
    for k in ("photo_path", "keyPhotoPath", "path"):
        v = str(rec.get(k) or "").strip()
        if v and os.path.isfile(v):
            p = v
            break
    sha1 = str(rec.get("sha1") or rec.get("hash") or "").strip()
    if not sha1 and p:
        sha1 = file_sha1(p)
    dh = str(rec.get("dhash") or "").strip()
    if not dh and p:
        dh = file_dhash(p)
    return {"id": rid, "url": url, "sha1": sha1, "dhash": dh}


def remember(channel="", records=None, episode="", role="", path=None, limit=MAX_PER_CHANNEL):
    """이번 편에서 쓴 실사 사진을 채널 장부에 더한다 → 새로 더한 장수."""
    d = load(path)
    ch = str(channel or "").strip() or "*"
    chs = d.setdefault("channels", {})
    box = chs.get(ch)
    if not isinstance(box, dict):
        box = {"items": []}
    items = [it for it in (box.get("items") or []) if isinstance(it, dict)]
    have = set()
    for it in items:
        for key in ("id", "url", "sha1", "dhash"):
            if it.get(key):
                have.add("%s:%s" % (key, it[key]))
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    added = 0
    for rec in (records or []):
        if not isinstance(rec, dict):
            continue
        it = _item_of(rec)
        if not (it["id"] or it["url"] or it["sha1"] or it["dhash"]):
            continue
        if any(it[k] and ("%s:%s" % (k, it[k])) in have for k in ("id", "url", "sha1", "dhash")):
            continue
        it.update({"episode": str(episode or "")[:80], "role": str(role or "")[:16], "at": now})
        items.append(it)
        for key in ("id", "url", "sha1", "dhash"):
            if it.get(key):
                have.add("%s:%s" % (key, it[key]))
        added += 1
    if len(items) > int(limit or MAX_PER_CHANNEL):
        items = items[-int(limit or MAX_PER_CHANNEL):]
    box["items"] = items
    box["updated"] = now
    chs[ch] = box
    d["version"] = 1
    d["updated"] = now
    save(d, path)
    return added


def channel_keys(channel="", path=None, limit=MAX_PER_CHANNEL):
    """채널 장부 → {'ids': set, 'urls': set, 'sha1s': set, 'dhashes': set} (최근 limit 장)."""
    out = {"ids": set(), "urls": set(), "sha1s": set(), "dhashes": set()}
    d = load(path)
    ch = str(channel or "").strip()
    chs = d.get("channels") or {}
    boxes = []
    if ch and isinstance(chs.get(ch), dict):
        boxes.append(chs[ch])
    if isinstance(chs.get("*"), dict):
        boxes.append(chs["*"])
    if not ch:
        boxes = [v for v in chs.values() if isinstance(v, dict)]
    for box in boxes:
        items = [it for it in (box.get("items") or []) if isinstance(it, dict)]
        for it in items[-int(limit or MAX_PER_CHANNEL):]:
            if it.get("id"):
                out["ids"].add(str(it["id"]))
            if it.get("url"):
                out["urls"].add(norm_url(it["url"]))
            if it.get("sha1"):
                out["sha1s"].add(str(it["sha1"]))
            if it.get("dhash"):
                out["dhashes"].add(str(it["dhash"]))
    return out


def skip_sets(channel="", path=None, limit=MAX_PER_CHANNEL):
    """검색기(used_ids·used_urls)에 그대로 넘기는 (ids, urls)."""
    k = channel_keys(channel, path=path, limit=limit)
    return set(k["ids"]), set(k["urls"])


def _ham(a, b):
    try:
        return bin(int(str(a), 16) ^ int(str(b), 16)).count("1")
    except Exception:
        return 99


def is_similar_key(dhash, keys):
    """dHash 가 장부의 어느 사진과 같은 그림처럼 보이나(해밍 ≤ 8)."""
    if not dhash:
        return False
    for h in (keys or {}).get("dhashes") or ():
        if _ham(dhash, h) <= HAMMING_SAME:
            return True
    return False


def clear(path=None):
    return save({"version": 1, "channels": {}, "updated": ""}, path)
