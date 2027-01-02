# -*- coding: utf-8 -*-
"""v2.3.88 — 🎧 인생사연 라디오 '오디오북' 레이아웃 (story · senior 정식 기본 포맷 · 0원).

성재님 확정 — 「대사는 문제없는데 사진·영상이 관건 · 최대한 무료로 조회수 터트릴 방법 → 오디오북 라디오형」
「근본적으로 포맷을 만들어야해」.

75장을 억지로 한 장씩 매칭하지 않는다.
  · **배경 1~2장**(따뜻하고 밝은 낮 톤 — 카페 창가·원목 식탁·산책길·햇살 드는 거실)을 2K(2560×1440)로 키워
    영상 내내 깔고, 그 위에 **큰 시니어 자막**(70px · 외곽선) + **실시간 오디오 파형**(ffmpeg showwaves)을 얹는다.
  · **챕터 전환·핵심 대목 8~10곳**에만 대사와 100% 직결되는 구체적 실사 사진(통장·현금·병원·약·스마트폰·
    잡은 손·식탁 등 · 최소 가로 1920px 우선 · 빈 방·빈 창가 금지)을 **액자 카드**로 선명하게 띄운다.
    (배경을 부드럽게 흐리고 그 위에 흰 액자 카드로 — 장면 전환은 기존 크로스디졸브)
  · 저해상도 무료 AI 그림 폴백은 없다(얼굴 뭉개짐 0%). 모든 사진은 engine/senior_photos 의 실사 검색을 그대로 쓴다.

이 모듈은 순수 계산(key_scene_indices·is_audiobook)과 Pillow 합성(compose_card·to_2k)을 둔다.
"""
import os

# 배경 검색어 — 따뜻하고 밝은 낮 톤(창가·카페·산책길·원목 식탁). 빈 방·빈 창가 단독 문구는 쓰지 않는다.
# v2.3.90 — 배경 1~2장으로 전체를 덮지 않는다 — 4장을 돌려 쓴다.
BACKGROUND_QUERY_SETS = (
    ("cafe table coffee", "wooden table morning", "korean cafe table"),
    ("park path autumn", "korean living room", "korean food table"),
    ("sunny kitchen table", "tea cup window", "warm living room"),
    ("walking path trees", "family table dinner", "morning sunlight desk"),
)

# v2.3.90 — 핵심 대목 액자 카드 9 → 24장 (고유 실사 15~25장 이상 · 연속 같은 사진 금지)
CARD_COUNT = 24                # 핵심 대목 액자 카드 수 (장면 45개 기준 24장)
CARD_MIN_COUNT = 15            # 짧은 편에서도 최소 이만큼은 고유 실사로
BACKGROUND_COUNT = len(BACKGROUND_QUERY_SETS)   # 배경 4장
OUT_W, OUT_H = 2560, 1440     # 2K QHD
# 액자 카드 영역 (2K 기준) — 아래 250px 는 자막·파형 자리로 비워 둔다
CARD_X, CARD_Y, CARD_W, CARD_H = 260, 64, 2040, 1148

OFF_LAYOUTS = ("photo", "photos", "scene", "scenes", "slideshow", "full", "off", "0", "false", "none")


def is_audiobook(mode, preset, settings=None):
    """오디오북 레이아웃인가 — modern 인생사연(story · senior)은 기본 켜짐.

    settings.layout = "photo"|"scenes"|"off" 이면 기존(장면마다 사진 1장) 레이아웃으로 돌린다.
    """
    s = settings or {}
    lay = str(s.get("layout") or s.get("videoLayout") or "").strip().lower()
    if lay in OFF_LAYOUTS:
        return False
    if lay in ("audiobook", "audio", "radio", "audiobook_radio", "story_radio"):
        return True
    try:
        from . import story as story_mod
        return story_mod.is_senior(mode, preset)
    except Exception:
        return False


def key_scene_indices(n, count=CARD_COUNT):
    """핵심 대목(액자 카드) 장면 번호 — 0부터 시작해 장면 전체에 고르게 count곳."""
    n = int(n or 0)
    if n <= 0:
        return []
    count = max(1, min(int(count or 1), n))
    if count == 1:
        return [0]
    out = []
    last = -1
    for i in range(count):
        idx = int(round(i * (n - 1) / float(count - 1)))
        if idx <= last:
            idx = min(n - 1, last + 1)
        if idx >= n:
            break
        out.append(idx)
        last = idx
    return out


def card_count_for(n, target=CARD_COUNT, min_cards=CARD_MIN_COUNT):
    """v2.3.90 — 이 편의 액자 카드 수 (장면 45개 → 24장 · 짧은 편은 55%·최소 15장)."""
    n = int(n or 0)
    if n <= 0:
        return 0
    want = int(target) if n >= 40 else max(int(min_cards), int(round(n * 0.55)))
    return max(1, min(n, want, int(target)))


def background_index_for(i, n, count=None):
    """장면 i 의 배경 번호 — count(기본 4)장을 장면 전체에 고르게 나누어 쓴다.

    v2.3.90 — 전에는 배경 2장을 딱 한 번 바꿔 45장면을 덮어 '같은 배경 반복'이었다.
    """
    c = int(count or BACKGROUND_COUNT or 2)
    n = max(1, int(n or 1))
    if c <= 1:
        return 0
    c = min(c, max(1, n))
    return min(c - 1, int(int(i) * c / float(n)))


def fit_cover(im, w, h, resample=None):
    """가로세로 비율을 지키며 (w,h)를 꽉 채우고 가운데를 남긴다(Pillow)."""
    from PIL import Image
    rs = resample or Image.LANCZOS
    w, h = int(w), int(h)
    if im.width <= 0 or im.height <= 0:
        return Image.new("RGB", (w, h), (240, 235, 225))
    scale = max(float(w) / im.width, float(h) / im.height)
    nw, nh = max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale)))
    out = im.resize((nw, nh), rs)
    x = max(0, (nw - w) // 2)
    y = max(0, (nh - h) // 2)
    return out.crop((x, y, x + w, y + h))


def to_2k(src, dest, w=OUT_W, h=OUT_H):
    """배경 사진 → 2560×1440 밝은 낮 톤 JPEG (LANCZOS · 약한 선명도)."""
    from PIL import Image, ImageEnhance, ImageFilter
    with Image.open(src) as im:
        im = im.convert("RGB")
    im = fit_cover(im, w, h)
    im = ImageEnhance.Brightness(im).enhance(1.04)
    im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=45, threshold=3))
    im.save(dest, "JPEG", quality=93, subsampling=1)
    return dest


def compose_card(bg_path, photo_path, out_path, w=OUT_W, h=OUT_H,
                 card=(CARD_X, CARD_Y, CARD_W, CARD_H)):
    """배경(흐림·밝은 따뜻한 톤) 위에 핵심 사진을 흰 액자 카드로 얹어 저장 → out_path.

    2K(2560×1440). 아래쪽은 자막·파형 자리라 비워 둔다.
    """
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter
    cx, cy, cw, ch = [int(v) for v in card]
    with Image.open(bg_path) as bg:
        bg = fit_cover(bg.convert("RGB"), w, h)
    bg = bg.filter(ImageFilter.GaussianBlur(26))
    bg = ImageEnhance.Brightness(bg).enhance(0.94)
    warm = Image.new("RGB", (w, h), (255, 241, 218))
    base = Image.blend(bg, warm, 0.10).convert("RGBA")
    # 그림자
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([cx - 8, cy - 4, cx + cw + 8, cy + ch + 20], radius=46, fill=(40, 30, 20, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(20))
    base.alpha_composite(shadow)
    # 흰 액자 테두리
    frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle([cx - 14, cy - 14, cx + cw + 14, cy + ch + 14], radius=38,
                         fill=(252, 249, 242, 255))
    base.alpha_composite(frame)
    # 사진 (둥근 모서리)
    with Image.open(photo_path) as ph:
        ph = fit_cover(ph.convert("RGB"), cw, ch)
    mask = Image.new("L", (cw, ch), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=26, fill=255)
    base.paste(ph, (cx, cy), mask)
    base.convert("RGB").save(out_path, "JPEG", quality=93, subsampling=1)
    return out_path


def build_audiobook_images(scenes, data, img_dir, settings, log=print, progress=None,
                           should_stop=None, stats=None, plan=None, searcher=None,
                           downloader=None, quality_fn=None):
    """오디오북 레이아웃 장면 그림 목록(장면 수만큼) — 배경 4장 + 핵심 액자 카드 24장.

    모든 사진은 senior_photos 의 실사 검색으로만 구한다(AI 그림 0장).
    v2.3.90 — 배경 4장 · 액자 카드 24장(45장면) = 고유 실사 28장, 연속 같은 사진 0.
      이전 편 장부(used_media_ledger.json)의 사진은 건너뛰고, 이번 편 사진을 장부에 남긴다.
    """
    from . import senior_photos as sp
    scenes = list(scenes or [])
    n = len(scenes)
    settings = settings or {}
    stats = stats if stats is not None else {}
    plan = plan or {}
    title = str(plan.get("title") or "")
    log = log or (lambda *_: None)
    searcher = searcher or sp._default_search
    downloader = downloader or sp._default_download
    quality_fn = quality_fn or sp.photo_quality
    try:
        os.makedirs(img_dir, exist_ok=True)
    except Exception:
        pass
    if not n:
        return []

    used_urls, used_ids, used_hashes = set(), set(), set()
    # v2.3.90 — 채널 실사 장부(최근 사용 사진) 회피
    _led_keys = {}
    try:
        from . import media_ledger as _ledger_mod
        _ch = str(settings.get("channelId") or settings.get("channel_id") or "")
        _led_keys = _ledger_mod.channel_keys(_ch)
        used_urls |= set(_led_keys.get("urls") or ())
        used_ids |= set(_led_keys.get("ids") or ())
        used_hashes |= set(_led_keys.get("sha1s") or ())
        if used_urls or used_ids:
            log("실사 장부 회피: 최근 사용한 사진 %d장(이전 편 액자·배경 포함)"
                % (len(used_urls) or len(used_ids)))
    except Exception as ex:
        log("실사 장부를 읽지 못했습니다: %s" % str(ex)[:80])
    _cards_n = card_count_for(n, CARD_COUNT)
    log("오디오북 레이아웃: 따뜻한 배경 %d장(2K) + 핵심 대목 액자 카드 %d곳 (0원 · 실사 사진만 · AI 그림 0장)"
        % (min(len(BACKGROUND_QUERY_SETS), n), _cards_n))

    # 1) 배경 4장 — 따뜻하고 밝은 낮 톤 (v2.3.90)
    bgs = []
    for bi, qs in enumerate(BACKGROUND_QUERY_SETS):
        got = None
        try:
            got = sp._fetch_scene({}, 900 + bi, "", img_dir, settings, used_urls, used_ids,
                                  used_hashes, False, log, searcher, downloader, quality_fn,
                                  queries=list(qs))
        except Exception as ex:
            log("배경 사진 %d 검색 오류: %s" % (bi + 1, str(ex)[:90]))
            got = None
        if got is None:
            continue
        raw = os.path.join(img_dir, "bg_%d_raw.jpg" % (bi + 1))
        try:
            os.replace(got["tmp"], raw)
        except Exception:
            continue
        dest = os.path.join(img_dir, "bg_%d_2k.jpg" % (bi + 1))
        try:
            to_2k(raw, dest)
        except Exception as ex:
            log("배경 2K 변환 실패(원본 사용): %s" % str(ex)[:90])
            dest = raw
        rec = sp._make_record(got["cand"], got["query"], dest, got["qinfo"], got["tier"], False)
        rec["audiobookRole"] = "background"
        rec["bgIndex"] = len(bgs)
        bgs.append(rec)
        used_urls.add(str(rec.get("url") or ""))
        if str(rec.get("id") or ""):
            used_ids.add(str(rec.get("id")))
        if got.get("sha"):
            used_hashes.add(got["sha"])
        if progress:
            progress(8.0 * (bi + 1), "배경 사진 %d/%d 준비" % (bi + 1, len(BACKGROUND_QUERY_SETS)))
    if not bgs:
        log("[품질 경고] 오디오북 배경 사진을 찾지 못했습니다")

    # 2) 핵심 대목 액자 카드 — 장면 대사에서 뽑은 구체 피사체 실사 사진
    keys = key_scene_indices(n, _cards_n)
    key_set = set(keys)
    cards = {}
    for ki, gi in enumerate(keys):
        if should_stop and should_stop():
            break
        sc = scenes[gi] or {}
        got = None
        try:
            got = sp._fetch_scene(sc, gi, title, img_dir, settings, used_urls, used_ids,
                                  used_hashes, False, log, searcher, downloader, quality_fn)
        except Exception as ex:
            log("핵심 사진 %d(장면 %d) 검색 오류: %s" % (ki + 1, gi + 1, str(ex)[:90]))
            got = None
        if got is None:
            log("핵심 대목 장면 %d — 대사에 맞는 실사 사진을 찾지 못해 배경만 보여 줍니다" % (gi + 1))
            continue
        raw = os.path.join(img_dir, "key_%03d_raw.jpg" % (gi + 1))
        try:
            os.replace(got["tmp"], raw)
        except Exception:
            continue
        rec = sp._make_record(got["cand"], got["query"], raw, got["qinfo"], got["tier"], False)
        rec["audiobookRole"] = "key"
        rec["keyPhotoPath"] = raw
        # 액자 카드 합성 (배경은 첫 배경을 쓴다)
        out = os.path.join(img_dir, "scene_%03d.jpg" % (gi + 1))
        try:
            compose_card(bgs[0]["path"] if bgs else raw, raw, out)
            rec["path"] = out
        except Exception as ex:
            log("액자 카드 합성 실패(원본 사진 사용): %s" % str(ex)[:90])
            rec["path"] = raw
        cards[gi] = rec
        used_urls.add(str(rec.get("url") or ""))
        if str(rec.get("id") or ""):
            used_ids.add(str(rec.get("id")))
        if got.get("sha"):
            used_hashes.add(got["sha"])
        if progress:
            progress(8.0 + 90.0 * (ki + 1) / max(1, len(keys)),
                     "핵심 사진 %d/%d" % (ki + 1, len(keys)))

    # 3) 장면별 배정 — v2.3.90: 배경을 돌려 쓰고 '바로 앞 장면과 같은 사진' 금지
    out = []
    prev_path = ""
    unique_paths = []
    for i in range(n):
        if i in key_set and i in cards:
            rec = cards[i]
            out.append(rec)
            prev_path = str(rec.get("path") or "")
            if prev_path and prev_path not in unique_paths:
                unique_paths.append(prev_path)
            continue
        if bgs:
            pick, _start = None, background_index_for(i, n, len(bgs))
            for _k in range(len(bgs)):
                _bi = (_start + _k) % len(bgs)
                if str(bgs[_bi].get("path") or "") != prev_path:
                    pick = bgs[_bi]
                    break
            if pick is None:
                pick = bgs[_start % len(bgs)]
            bg = dict(pick)
            bg["audiobookRole"] = "background"
            out.append(bg)
            prev_path = str(bg.get("path") or "")
            if prev_path and prev_path not in unique_paths:
                unique_paths.append(prev_path)
        else:
            # 배경조차 없으면 그 장면만 카드/실사로라도 채운다
            out.append(cards.get(i) or {})
    ncard = len(cards)
    # v2.3.90 — 이번 편에 쓴 사진(액자·배경)을 채널 장부에 남긴다 → 다음 편은 같은 사진을 피한다
    _ledger_added = 0
    try:
        from . import media_ledger as _ledger_mod
        _recs = []
        for _r in list(cards.values()) + list(bgs):
            if isinstance(_r, dict):
                _recs.append({"id": _r.get("id"), "url": _r.get("url"),
                              "path": _r.get("keyPhotoPath") or _r.get("path")})
        _ledger_added = _ledger_mod.remember(
            str(settings.get("channelId") or settings.get("channel_id") or "algobomyeon"),
            _recs, episode=os.path.basename(os.path.dirname(os.path.abspath(img_dir))),
            role="audiobook")
    except Exception as ex:
        log("실사 장부에 기록하지 못했습니다: %s" % str(ex)[:80])
    # 연속 같은 사진 0 확인
    _same_run, _prev_rp = 0, ""
    for _r in out:
        _rp = str((_r or {}).get("path") or "")
        if _rp and _rp == _prev_rp:
            _same_run += 1
        _prev_rp = _rp
    reb = {"total": n, "backgrounds": len(bgs), "cards": ncard,
           "keyScenes": [i + 1 for i in sorted(cards.keys())],
           "cardIndices": list(keys),
           "uniquePhotos": len(unique_paths), "consecutiveSamePhoto": _same_run,
           "ledgerAdded": int(_ledger_added)}
    stats["audiobook"] = reb
    log("오디오북 그림 준비: 배경 %d장(2K) · 핵심 액자 카드 %d장 (장면 %s) · 나머지 %d장면은 배경 · 고유 사진 %d장 · 연속 같은 사진 %d"
        % (len(bgs), ncard, ", ".join(str(i + 1) for i in sorted(cards.keys())) or "없음",
           n - ncard, len(unique_paths), _same_run))
    if progress:
        progress(100, "오디오북 그림 준비 완료")
    return out
