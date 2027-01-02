# -*- coding: utf-8 -*-
"""v2.3.90 — 🖼 실사 대폭 확대 · 단순 글자 카드 제한 · 문장 잘림 수리 · 시각 다양성 검수 (0원 · 유료 API 0회).

    python -m unittest tests.test_v2390 -v

2027-01-02 성재님 — 머니체크 TV 새벽 2편(`NbqvH2dMUbA`)을 보고 `"영상사진이 너무반복된다."`
  · 콘택트시트 12칸 중 9칸이 네이비/흰 바탕 + 큰 글씨 텍스트 카드(실사 0장)
  · `2027년 4월부터 월 35만 9`, `1년 / 자`, `1년이면 148만 8` 처럼 문장 중간 잘림
  · 검수보고는 `고유 그림 179/179 · 중복 0` 으로 통과(글자 한 자만 바뀌어도 다른 PNG)
  · 썸네일 왼쪽 위 초록 `머니체크 TV` 배지 뒤 노란 딱지가 겹침

수리 계약:
  ① 구체 시각 키워드 10~15개 → Pixabay + Wikimedia/Openverse 결합 → 한 편 실사 30~50장 이상(중복 0)
  ② 같은 편 중복 0(연속 같은 사진 금지) + 채널별 최근 사용 장부(used_media_ledger.json)
  ③ 머니체크: 실사 60% · 도표 30% · 단순 글자 카드 ≤10% · 글자 카드 연속 2장 금지
  ④ 문장 중간 잘림 0 (천 단위 쉼표·감탄사 첫 조각·어절 경계)
  ⑤ 검수보고 realPhotoCount·chartCount·textCardCount·textCardRatio·maxConsecutiveSameLayout
     + textCardRatio>0.25 또는 realPhotoCount<10(머니체크/오디오북) 이면 차단
  ⑥ 오디오북 2K: 액자 카드 24장 + 배경 4장(고유 실사 15~25장 이상, 연속 같은 사진 0)
  ⑦ 썸네일 배지 겹침 수리 + 썸네일 배경은 실사 사진(글자 카드 아님)
"""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import audiobook as ab_mod                 # noqa: E402
from engine import health as health_mod                # noqa: E402
from engine import media_ledger as ledger_mod          # noqa: E402
from engine import photo_pool as pool_mod              # noqa: E402
from engine import quality_guard as qg_mod             # noqa: E402
from engine import thumbnail as thumb_mod              # noqa: E402
from engine import visual_mix as vm_mod                # noqa: E402


def _read(name):
    with io.open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def _jpeg(path, size=(1280, 720), base=(170, 160, 150), seed=0):
    """seed 마다 다른 무늬의 가짜 사진 — 지각 해시(dHash)가 서로 다르게 나온다."""
    import random
    from PIL import Image, ImageDraw
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    rnd = random.Random(int(seed) * 7919 + 13)
    dark = (sum(base) < 90)
    im = Image.new("RGB", size, base)
    d = ImageDraw.Draw(im)
    for _ in range(14):
        x0 = rnd.randint(0, max(1, size[0] - 60))
        y0 = rnd.randint(0, max(1, size[1] - 60))
        w = rnd.randint(20, 320)
        h = rnd.randint(20, 240)
        if dark:
            col = (rnd.randint(0, 24), rnd.randint(0, 24), rnd.randint(0, 30))
        else:
            col = (rnd.randint(30, 250), rnd.randint(30, 250), rnd.randint(30, 250))
        d.rectangle([x0, y0, min(size[0], x0 + w), min(size[1], y0 + h)], fill=col)
    im.save(path, "JPEG", quality=88)
    return path


def _cand(sid, query="", w=1920, h=1080, source="wikimedia", title=None):
    return {"id": str(sid), "url": "https://img.example/%s.jpg" % sid,
            "title": title or ("%s photo %s" % (query, sid)), "tags": query,
            "description": "", "creator": "tester", "license": "CC BY 4.0",
            "source": source, "page": "https://example/x", "width": w, "height": h}


# ------------------------------------------------------------------ ① 키워드 확장
class KeywordExpansionTest(unittest.TestCase):
    def test_episode_keywords_10_to_15_concrete_visuals(self):
        kws = pool_mod.episode_keywords("2027년 기초연금 38만원 차등지급 부부감액 반전",
                                        ["통장에 찍히는 돈이 달라집니다. 부부 감액.", "약국 영수증"])
        self.assertGreaterEqual(len(kws), 10)
        self.assertLessEqual(len(kws), 15)
        self.assertEqual(len(kws), len(set(kws)))
        self.assertIn("pension paperwork", kws)      # 기초연금 → 연금 서류
        self.assertIn("bankbook", kws)               # 통장 → 통장
        self.assertIn("asian senior couple", kws)   # v2.3.92 — 부부 → korean/asian 이 붙은 시니어 부부
        self.assertIn("pharmacy", kws)               # 약국 → 약국
        for k in kws:
            self.assertIsInstance(k, str)
            self.assertLessEqual(len(k.split()), 3, k)

    def test_episode_keywords_default_pool_and_limit(self):
        kws = pool_mod.episode_keywords("", [], limit=15)
        self.assertEqual(len(kws), 15)
        self.assertIn("bankbook", kws)
        self.assertIn("calculator", kws)
        self.assertIn("calendar", kws)
        self.assertEqual(len(pool_mod.episode_keywords("기초연금", ["통장"], limit=5)), 5)
        # 생활경제와 무관한 낱말은 시각 키워드를 밀어내지 않는다
        self.assertEqual(pool_mod.MONEY_DEFAULT_KEYWORDS[:3], ("bankbook", "receipt", "calculator"))


# ------------------------------------------------------------------ ① 다중 무료 소스 결합
class MultiSourceSearchTest(unittest.TestCase):
    def test_search_photos_multi_merges_pixabay_and_wikimedia(self):
        a = [_cand("p1", "bankbook", source="pixabay"), _cand("shared", "bankbook")]
        b = [_cand("shared", "bankbook"), _cand("w1", "bankbook")]
        calls = {"pb": 0, "ov": 0, "wm": 0}

        def fake_pb(q, key, limit=10, page=1, **kw):
            calls["pb"] += 1
            return list(a)

        def fake_ov(q, limit=10, page=1):
            calls["ov"] += 1
            return []

        def fake_wm(q, limit=10, page=1):
            calls["wm"] += 1
            return list(b)

        with mock.patch.object(health_mod, "search_pixabay", side_effect=fake_pb), \
                mock.patch.object(health_mod, "search_openverse", side_effect=fake_ov), \
                mock.patch.object(health_mod, "search_wikimedia", side_effect=fake_wm), \
                mock.patch("engine.pixabay.key_from", return_value="KEY"):
            out = health_mod.search_photos_multi("bankbook", {"pixabayKey": "KEY"}, limit=10)
        ids = [x["id"] for x in out]
        self.assertEqual(calls["pb"], 1)
        self.assertEqual(calls["wm"], 1)               # Wikimedia Commons 결과를 결합한다
        self.assertEqual(ids[0], "p1")                 # Pixabay 우선
        self.assertIn("w1", ids)
        self.assertEqual(ids.count("shared"), 1)       # 같은 URL 은 한 번만

    def test_search_photos_multi_skips_pixabay_without_key(self):
        calls = {"pb": 0}

        def fake_pb(*a, **k):
            calls["pb"] += 1
            return []

        with mock.patch.object(health_mod, "search_pixabay", side_effect=fake_pb), \
                mock.patch.object(health_mod, "search_openverse", return_value=[_cand("o1")]), \
                mock.patch.object(health_mod, "search_wikimedia", return_value=[_cand("w1")]), \
                mock.patch("engine.pixabay.key_from", return_value=""):
            out = health_mod.search_photos_multi("bankbook", {}, limit=8)
        self.assertEqual(calls["pb"], 0)                       # 키 없으면 자동 건너뛰고 실패 없음
        self.assertEqual({x["id"] for x in out}, {"o1", "w1"})


# ------------------------------------------------------------------ ① 실사 풀 30~50장
class PhotoPoolTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2390pool_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_collect_pool_fills_30_plus_unique_photos(self):
        seq = {"n": 0}

        def searcher(q, s, limit=10, page=1):
            seq["n"] += 1
            out = []
            for k in range(6):
                sid = "s%d_%d" % (seq["n"], k)
                out.append(_cand(sid, q, title="%s photo %d" % (q, k)))  # 6장/키워드
            return out

        def dl(u, dest):
            sid = re.search(r"/(s\d+_\d+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 97)

        res = pool_mod.collect_pool(pool_mod.episode_keywords("기초연금", ["통장"]),
                                    settings={}, out_dir=self.td, searcher=searcher,
                                    downloader=dl, target=45, per_keyword=4, max_photos=60)
        photos = res["photos"]
        self.assertGreaterEqual(len(photos), 30)
        self.assertLessEqual(len(photos), 60)
        self.assertEqual(len({p["url"] for p in photos}), len(photos))    # 중복 0
        self.assertEqual(len({p["id"] for p in photos}), len(photos))
        self.assertTrue(all(os.path.isfile(p["path"]) for p in photos))
        self.assertTrue(all(p["width"] >= 1280 and p["height"] >= 720 for p in photos))
        for p in photos:
            self.assertGreaterEqual(float(p["brightness"] or 0), 58.0)
        # 키워드당 4장 상한
        for q, n in (res["stats"]["perKeyword"] or {}).items():
            self.assertLessEqual(n, 4, q)
        self.assertGreaterEqual(res["stats"]["keywords"], 10)

    def test_collect_pool_filters_bad_dark_duplicate_and_used(self):
        dark = _cand("dark1", "bankbook")

        def searcher(q, s, limit=10, page=1):
            return [_cand("logo1", q, title="bank logo clipart"),       # 로고·도판 → 거절
                    _cand("face1", q, title="bankbook portrait closeup"),  # 얼굴 클로즈업 → 거절
                    _cand("used1", q),                                  # 이미 쓴 사진 → 거절
                    _cand("dark1", q),                                  # 어두운 사진 → 거절
                    _cand("ok1", q), _cand("ok2", q), _cand("ok3", q)]

        def dl(u, dest):
            if "/dark1." in u:
                return _jpeg(dest, base=(10, 10, 12), seed=3)
            sid = re.search(r"/(\w+)\.jpg", u).group(1)
            return _jpeg(dest, seed=abs(hash(sid)) % 97)

        res = pool_mod.collect_pool(["bankbook"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=10,
                                    per_keyword=5, max_photos=10,
                                    skip_ids={"used1"}, skip_urls=set())
        ids = [p["id"] for p in res["photos"]]
        self.assertEqual(sorted(ids), ["ok1", "ok2", "ok3"])
        rj = res["stats"]["rejected"]
        self.assertGreaterEqual(rj["bad"], 2)
        self.assertGreaterEqual(rj["used"], 1)
        self.assertGreaterEqual(rj["dark"], 1)

    def test_collect_pool_skips_ledger_photos(self):
        led = {"ids": {"old1"}, "urls": set(), "sha1s": set(), "dhashes": set()}

        def searcher(q, s, limit=10, page=1):
            return [_cand("old1", q), _cand("new1", q)]

        def dl(u, dest):
            return _jpeg(dest, seed=5 if "new1" in u else 9)

        res = pool_mod.collect_pool(["bankbook"], settings={}, out_dir=self.td,
                                    searcher=searcher, downloader=dl, target=5,
                                    per_keyword=3, max_photos=5, ledger=led)
        self.assertEqual([p["id"] for p in res["photos"]], ["new1"])


# ------------------------------------------------------------------ ② 채널별 실사 장부
class MediaLedgerTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2390led_")
        self.led = os.path.join(self.td, "used_media_ledger.json")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_remember_and_channel_keys(self):
        img = _jpeg(os.path.join(self.td, "a.jpg"), seed=1)
        rec = {"id": "101", "url": "https://cdn/x.jpg?q=1", "path": img}
        added = ledger_mod.remember("moneycheck", [rec, dict(rec)], episode="ep1", role="moneycheck",
                                    path=self.led)
        self.assertEqual(added, 1)                        # 같은 사진 두 번 기록하지 않는다
        k = ledger_mod.channel_keys("moneycheck", path=self.led)
        self.assertIn("101", k["ids"])
        self.assertIn("https://cdn/x.jpg", k["urls"])
        self.assertTrue(k["sha1s"])
        self.assertTrue(k["dhashes"])
        ids, urls = ledger_mod.skip_sets("moneycheck", path=self.led)
        self.assertIn("101", ids)
        self.assertIn("https://cdn/x.jpg", urls)
        # 다른 채널은 따로 (공용 '*' 제외)
        self.assertEqual(ledger_mod.channel_keys("algobomyeon", path=self.led)["ids"], set())
        # 파일이 저장된다
        with io.open(self.led, encoding="utf-8") as f:
            d = json.loads(f.read())
        self.assertEqual(d["version"], 1)
        self.assertIn("moneycheck", d["channels"])

    def test_dhash_similarity_blocks_same_looking_photo(self):
        img = _jpeg(os.path.join(self.td, "b.jpg"), seed=2)
        dh = ledger_mod.file_dhash(img)
        self.assertTrue(dh)
        ledger_mod.remember("moneycheck", [{"id": "b", "url": "https://cdn/b.jpg", "path": img}],
                            path=self.led)
        k = ledger_mod.channel_keys("moneycheck", path=self.led)
        self.assertTrue(ledger_mod.is_similar_key(dh, k))
        self.assertFalse(ledger_mod.is_similar_key("0" * 16, k))

    def test_ledger_file_is_protected_from_update_and_release(self):
        self.assertIn("used_media_ledger.json", _read(os.path.join("engine", "updater.py")))
        self.assertIn("used_media_ledger.json", _read("build_release.py"))
        self.assertIn("used_media_ledger.json", _read(".gitignore"))


# ------------------------------------------------------------------ ④ 문장 중간 잘림
class SentenceTruncationTest(unittest.TestCase):
    def test_sentence_title_never_cuts_number_at_thousands_comma(self):
        for s in ("2027년 4월부터 월 35만 9,000원을 받습니다.",
                  "1년이면 148만 8,000원을 더 받게 되시고요.",
                  "월 34만 9,700원에서 38만 원으로 올라가는데요."):
            t = health_mod._sentence_title(s)
            self.assertFalse(re.search(r"\d만\s*\d$", t), t)      # '35만 9' 처럼 끊기지 않는다
            self.assertNotIn("35만 9 ", t + " ")
            self.assertGreater(len(t), 8)
        self.assertIn("9,000원", health_mod._sentence_title(
            "2027년 4월부터 월 35만 9,000원을 받습니다."))
        self.assertIn("8,000원", health_mod._sentence_title("1년이면 148만 8,000원을 더 받습니다."))

    def test_sentence_title_skips_interjection_first_clause(self):
        t = health_mod._sentence_title("자, 1년과 10년으로 연간 계산을 딱 해볼까요?")
        self.assertNotEqual(t, "자")
        self.assertTrue(t.startswith("1년"), t)
        t2 = health_mod._sentence_title("그럼, 계산해 볼까요? 하위 30퍼센트는 월 38만 원입니다.")
        self.assertNotEqual(t2.strip(" ,"), "그럼")
        # 순서 표시(첫째·둘째·셋째)는 감탄사와 달리 제목으로 살린다 (v2.3.33 열거 장면 계약)
        for w in ("첫째", "둘째", "셋째"):
            self.assertEqual(health_mod._sentence_title("%s, 물을 한 잔 천천히 마십니다." % w), w)

    def test_trim_breaks_on_word_boundary_not_mid_word(self):
        out = health_mod._trim("하위 45퍼센트 이하에 속한 부부라면 수령액이 크게 늘어납니다", 20)
        self.assertLessEqual(len(out), 20)
        self.assertFalse(out.endswith(("속", "부", "수", "크")), out)      # 낱말 중간 금지
        self.assertTrue(out.startswith("하위 45퍼센트"), out)
        # 진행 상황을 보여 주는 '...' 없이도 동기 코드는 어절 경계에서만 자른다
        for n in (8, 12, 16, 24):
            t = health_mod._trim("2027년 4월부터 기초연금 수령액이 확 바뀝니다", n)
            self.assertLessEqual(len(t), n)

    def test_key_card_and_photo_slide_titles_are_not_cut(self):
        sl = health_mod.key_card_slide("자, 1년과 10년으로 연간 계산을 딱 해볼까요?", "dark")
        self.assertNotEqual(sl["title"], "자")
        sl2 = health_mod.key_card_slide("2027년 4월부터 월 35만 9,000원을 받습니다.", "ivory")
        self.assertNotIn("35만 9 ", sl2["title"] + " ")
        self.assertFalse(sl2["title"].endswith("35만 9"))
        # 정규화 단계의 글자 수 자르기도 어절 경계
        out = health_mod.normalize_slide({"type": "big_number", "number": "38만 원",
                                          "label": "하위 45퍼센트 이하에 속한 부부라면 수령액이 크게 늘어납니다",
                                          "sub": "2027년 4월부터 월 35만 9,000원을 받습니다"})
        self.assertFalse(out["label"].endswith(("속", "부", "수")))
        self.assertLessEqual(len(out["label"]), 28)


# ------------------------------------------------------------------ ③ 단순 글자 카드 하드 가드
class MoneyGuardTest(unittest.TestCase):
    def test_two_consecutive_text_cards_are_converted_to_chart(self):
        specs = [
            [{"kind": "diagram", "text": "2027년 4월부터 월 38만 원을 받습니다. 소득 하위 30퍼센트 기준입니다.",
              "slide": {"type": "big_number", "number": "38만 원", "label": "하위 30%", "sub": "", "theme": "dark"}}],
            [{"kind": "diagram", "text": "부부 감액은 20퍼센트에서 10퍼센트로 줄어듭니다. 수령액이 늘어납니다.",
              "slide": {"type": "big_number", "number": "10%", "label": "부부 감액", "sub": "", "theme": "ivory"}}],
        ]
        for k in range(8):
            specs.append([{"kind": "photo", "text": "통장에 찍히는 돈이 달라집니다.",
                           "slide": {"type": "photo", "photo": "/x%d.jpg" % k, "big": "38만 원",
                                     "title": "통장", "sub": "", "theme": "dark"}}])
        rep = health_mod._money_guard_text_cards(specs)
        self.assertGreaterEqual(rep["changed"], 1)
        self.assertEqual(rep["textCards"], 1)                  # 10컷 중 1컷(10%) 만 남는다
        self.assertLessEqual(rep["ratio"], 0.10 + 1e-9)
        # 첫 컷은 살아 있고 두 번째가 체크리스트 도표로 바뀜
        self.assertEqual(specs[0][0]["slide"]["type"], "big_number")
        self.assertIn(specs[1][0]["slide"]["type"], ("checklist", "bar", "line", "timeline", "summary"))
        self.assertEqual(specs[1][0]["kind"], "diagram")
        # 바뀐 도표의 항목이 문장 중간에서 끊기지 않는다
        for it in specs[1][0]["slide"].get("items") or []:
            self.assertFalse(it.endswith(("만 9", "만 8")), it)

    def test_text_card_ratio_cap_ten_percent(self):
        specs = []
        for i in range(20):
            specs.append([{"kind": "diagram", "text": "기초연금 수령액이 달라집니다. 소득 기준을 확인합니다.",
                           "slide": {"type": "big_number", "number": "%d만 원" % (i + 1),
                                     "label": "핵심", "sub": "", "theme": "dark"}}])
        rep = health_mod._money_guard_text_cards(specs)
        self.assertLessEqual(rep["ratio"], 0.10 + 1e-9)
        self.assertLessEqual(rep["textCards"], 2)
        self.assertGreaterEqual(rep["changed"], 18)

    def test_money_pick_index_no_repeat_until_exhausted(self):
        pool = [{"keyword": "bankbook", "id": "a"}, {"keyword": "receipt", "id": "b"},
                {"keyword": "calculator", "id": "c"}]
        used, prev = {}, -1
        picks = []
        for _ in range(3):
            i = health_mod._money_pick_index(pool, used, prev, "통장 잔고가 달라집니다")
            self.assertNotEqual(i, prev)
            used[i] = 1
            prev = i
            picks.append(i)
        self.assertEqual(sorted(picks), [0, 1, 2])         # 한 편 중복 0 (3장 → 3컷)
        # 통장 대사에는 bankbook 사진이 먼저
        self.assertEqual(picks[0], 0)
        # v2.3.91 — 바닥난 뒤에는 재사용하지 않는다(-1 → 그 컷은 문장 체크리스트 도표)
        nxt = health_mod._money_pick_index(pool, used, prev, "")
        self.assertEqual(nxt, -1)

    def test_expand_cuts_moneycheck_real_photo_ratio_and_no_text_card_run(self):
        td = tempfile.mkdtemp(prefix="hm2390mc_")
        led = os.path.join(td, "ledger.json")
        try:
            n = 8
            texts = ["2027년 4월부터 기초연금은 소득 하위 30퍼센트가 월 38만 원을 받습니다. "
                     "지급 기준이 세 구간으로 나뉩니다.",
                     "부부 감액은 20퍼센트에서 10퍼센트로 줄어듭니다. 하위 30퍼센트 부부가 대상입니다. "
                     "통장에 찍히는 돈이 달라집니다."]
            narr, plan, scenes = [], [], []
            for i in range(n):
                d = 26.0
                sens = [{"text": texts[0], "start": 0.0, "end": 13.0},
                        {"text": texts[1], "start": 13.0, "end": 26.0}]
                narr.append({"text": " ".join(texts), "duration": d, "sentences": sens})
                plan.append({"image": "", "duration": round(d + 1.6, 3), "cues": []})
                scenes.append({"text": " ".join(texts)})
            board = {"title": "2027년 기초연금 38만원 차등지급 부부감액 반전", "preset": "squat",
                     "theme": "ivory", "slides": [], "fallback": False}
            kinds = ["hook", "big_number", "bar", "big_number", "checklist", "big_number", "photo",
                     "checklist"]
            for k in kinds:
                if k == "hook":
                    sl = {"type": "hook", "big": "38만 원", "title": "기초연금", "sub": "", "theme": "dark"}
                elif k == "big_number":
                    sl = {"type": "big_number", "number": "38만 원", "label": "하위 30%", "sub": "",
                          "theme": "ivory"}
                elif k == "photo":
                    sl = {"type": "photo", "big": "38만 원", "title": "통장", "sub": "", "theme": "dark"}
                elif k == "bar":
                    sl = {"type": "bar", "title": "구간 비교", "unit": "만 원",
                          "items": [{"name": "하위 30%", "value": 38}, {"name": "30~45%", "value": 35.9}]}
                else:
                    sl = {"type": "checklist", "title": "확인할 것",
                          "items": ["소득 인정액 확인", "4월 지급분 확인", "부부 감액 확인"]}
                board["slides"].append(sl)
            stills = health_mod.build_stills(board, n, td, log=lambda *_: None, photos=False,
                                             watermark="머니체크 TV", fmt="moneycheck")
            for i, scp in enumerate(plan):
                scp["image"] = stills[i]["path"]
            seq = {"n": 0}

            def fake_search(q, s, limit=10, page=1):
                seq["n"] += 1
                return [_cand("k%d_%d" % (seq["n"], k), q) for k in range(6)]

            def fake_dl(u, dest, timeout=25):
                sid = re.search(r"/(k\d+_\d+)\.jpg", u).group(1)
                return _jpeg(dest, seed=abs(hash(sid)) % 97)

            logs = []
            with mock.patch.object(ledger_mod, "default_path", return_value=led), \
                    mock.patch.object(health_mod, "download_photo", side_effect=fake_dl):
                cuts, cplan, info = health_mod.expand_cuts(
                    board, scenes, narr, plan, stills, td, gap=0.8,
                    log=logs.append, searcher=fake_search, downloader=fake_dl,
                    fmt="moneycheck", no_stock=True, watermark="머니체크 TV", videos=False,
                    settings={"channelId": "moneycheck"})
            vd = info.get("visualDiversity") or {}
            self.assertEqual(len(cuts), len(cplan))
            self.assertTrue(vd.get("totalCuts"))
            self.assertGreaterEqual(vd.get("realPhotoCount", 0), 10)
            self.assertLessEqual(vd.get("textCardRatio", 1.0), 0.10 + 1e-9)
            self.assertLessEqual(vd.get("maxConsecutiveTextCard", 9), 1)
            self.assertFalse(vd.get("blocked"), vd.get("reasons"))
            self.assertGreaterEqual(vd.get("chartCount", 0), 1)
            # 실사 컷은 모두 서로 다른 사진(한 편 중복 0 · 연속 같은 사진 0)
            photo_ids = [c.get("photo_id") for c in cuts if c.get("kind") == "photo"]
            self.assertEqual(len(photo_ids), len(set(photo_ids)))
            paths = [c.get("photo_path") for c in cuts if c.get("kind") == "photo"]
            for a, b in zip(paths, paths[1:]):
                self.assertNotEqual(a, b)
            # 채널 실사 장부에 기록됐다
            d = ledger_mod.load(led)
            self.assertIn("moneycheck", d.get("channels") or {})
            self.assertGreaterEqual(len((d["channels"]["moneycheck"].get("items") or [])), len(photo_ids))
            # 무료 스톡 0% 해제 로그 + 실사 풀 로그
            joined = "\n".join(logs)
            self.assertIn("머니체크 TV: 실사 우선 모드", joined)
            self.assertIn("머니체크 실사 풀", joined)
        finally:
            shutil.rmtree(td, ignore_errors=True)


# ------------------------------------------------------------------ ⑤ 시각 다양성 검수
class VisualDiversityReportTest(unittest.TestCase):
    def _photo(self, i):
        return {"cut_no": i, "kind": "photo", "photo": True, "layout": "photo",
                "photo_path": "/p/%d.jpg" % i, "photo_id": "p%d" % i,
                "photo_url": "https://img/%d.jpg" % i}

    def _chart(self, i, layout="bar"):
        return {"cut_no": i, "kind": "diagram", "photo": False, "layout": layout}

    def _card(self, i, layout="big_number"):
        return {"cut_no": i, "kind": "diagram", "photo": False, "layout": layout}

    def test_text_variant_cards_are_not_counted_as_real_photos(self):
        recs = [self._card(i) for i in range(1, 10)] + [self._chart(i) for i in range(10, 13)]
        rep = vm_mod.diversity_report(recs, fmt="moneycheck")
        self.assertEqual(rep["realPhotoCount"], 0)
        self.assertEqual(rep["textCardCount"], 9)
        self.assertEqual(rep["chartCount"], 3)
        self.assertAlmostEqual(rep["textCardRatio"], 0.75, places=3)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("글자 카드" in r for r in rep["reasons"]))

    def test_moneycheck_ratio_pass_and_block_thresholds(self):
        recs = [self._photo(i) for i in range(1, 31)] + [self._chart(i, "checklist") for i in range(31, 46)]
        rep = vm_mod.diversity_report(recs, fmt="moneycheck")
        self.assertEqual(rep["realPhotoCount"], 30)
        self.assertEqual(rep["realPhotoUniqueCount"], 30)
        self.assertEqual(rep["chartCount"], 15)
        self.assertEqual(rep["textCardCount"], 0)
        self.assertFalse(rep["blocked"], rep["reasons"])
        # 실사 9컷이면 머니체크 차단
        recs2 = [self._photo(i) for i in range(1, 10)] + [self._chart(i, "bar") for i in range(10, 20)]
        rep2 = vm_mod.diversity_report(recs2, fmt="moneycheck")
        self.assertTrue(rep2["blocked"])
        self.assertTrue(any("실사" in r for r in rep2["reasons"]))

    def test_consecutive_text_cards_and_same_layout(self):
        recs = [self._photo(1), self._chart(2, "bar"), self._card(3), self._card(4),
                self._chart(5, "bar"), self._chart(6, "bar"), self._chart(7, "bar")]
        rep = vm_mod.diversity_report(recs, fmt="moneycheck")
        self.assertEqual(rep["maxConsecutiveTextCard"], 2)
        self.assertGreaterEqual(rep["maxConsecutiveSameLayout"], 3)   # bar 3연속
        self.assertTrue(any("연속" in r for r in rep["reasons"]))

    def test_audiobook_unique_photo_minimum(self):
        recs = [{"path": "/a/%d.jpg" % (i % 5), "url": "https://img/%d.jpg" % (i % 5),
                 "audiobookRole": "background", "stock": True} for i in range(12)]
        rep = vm_mod.diversity_report(recs, audiobook=True, fmt="")
        self.assertEqual(rep["realPhotoCount"], 12)
        self.assertEqual(rep["realPhotoUniqueCount"], 5)
        self.assertTrue(rep["blocked"])
        self.assertTrue(any("오디오북" in r for r in rep["reasons"]))
        recs2 = [{"path": "/a/%d.jpg" % (i % 20), "url": "https://img/%d.jpg" % (i % 20),
                  "audiobookRole": "key" if i % 2 else "background", "stock": True} for i in range(24)]
        rep2 = vm_mod.diversity_report(recs2, audiobook=True, fmt="")
        self.assertEqual(rep2["realPhotoUniqueCount"], 20)
        self.assertFalse(rep2["blocked"], rep2["reasons"])

    def test_quality_guard_wrapper_and_share_report_fields(self):
        recs = [self._photo(i) for i in range(1, 21)] + [self._chart(i) for i in range(21, 31)]
        rep = qg_mod.visual_diversity_report(recs, fmt="moneycheck")
        self.assertEqual(rep["realPhotoCount"], 20)
        src = _read(os.path.join("engine", "share.py"))
        for tok in ("realPhotoCount", "chartCount", "textCardCount", "textCardRatio",
                    "maxConsecutiveSameLayout", "visualDiversityBlocked"):
            self.assertIn(tok, src, tok)
        srv = _read("서버.py")
        for tok in ("visual_diversity_report", "textCardRatio", "maxConsecutiveSameLayout",
                    "[시각 다양성 차단]"):
            self.assertIn(tok, srv, tok)


# ------------------------------------------------------------------ ⑥ 오디오북 2K 확대
class AudiobookPhotosTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2390ab_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def test_45_scenes_get_15_plus_unique_photos_and_no_repeats(self):
        self.assertEqual(ab_mod.CARD_COUNT, 24)
        self.assertEqual(len(ab_mod.BACKGROUND_QUERY_SETS), 4)

        def searcher(q, settings, limit=15):
            slug = re.sub(r"\W+", "_", q)[:24]
            return [{"url": "https://img/%s_%d.jpg" % (slug, k), "width": 1920, "height": 1080,
                     "title": "%s %d" % (q, k), "tags": q, "id": "%s-%d" % (slug, k),
                     "source": "pixabay", "license": "Pixabay License", "creator": "t",
                     "page": "https://pixabay.com/x"} for k in range(6)]

        def dl(url, dest):
            _jpeg(dest, size=(1280, 720), base=(165, 155, 145), seed=abs(hash(url)) % 97)
            with open(dest, "ab") as f:
                f.write(str(url).encode("utf-8"))
            return dest

        def qfake(path):
            from PIL import Image
            with Image.open(path) as im:
                w, h = im.size
            return {"ok": True, "reason": "", "width": w, "height": h, "sharp": 5.0,
                    "spread": 40.0, "luma": 150.0}

        scenes = [{"heading": "장면 %d" % i, "text": "통장 병원 약 전화기 식탁"} for i in range(45)]
        led = os.path.join(self.td, "ledger.json")
        stats = {}
        with mock.patch.object(ledger_mod, "default_path", return_value=led):
            out = ab_mod.build_audiobook_images(
                scenes, {}, os.path.join(self.td, "img"), {"channelId": "algobomyeon"},
                log=lambda *_: None, stats=stats, plan={"title": "t"}, searcher=searcher,
                downloader=dl, quality_fn=qfake)
        self.assertEqual(len(out), 45)
        st = stats["audiobook"]
        self.assertEqual(st["cards"], 24)
        self.assertEqual(st["backgrounds"], 4)
        self.assertGreaterEqual(st["uniquePhotos"], 15)
        self.assertEqual(st["consecutiveSamePhoto"], 0)
        paths = [r["path"] for r in out]
        self.assertEqual(sum(1 for a, b in zip(paths, paths[1:]) if a == b), 0)
        vd = vm_mod.diversity_report(out, audiobook=True, fmt="")
        self.assertEqual(vd["realPhotoUniqueCount"], st["uniquePhotos"])
        self.assertFalse(vd["blocked"], vd["reasons"])
        d = ledger_mod.load(led)
        self.assertIn("algobomyeon", d["channels"])
        self.assertGreaterEqual(len(d["channels"]["algobomyeon"]["items"]), 20)

    def test_next_episode_skips_ledger_photos(self):
        led = os.path.join(self.td, "ledger.json")
        img = _jpeg(os.path.join(self.td, "old.jpg"), seed=1)
        ledger_mod.remember("algobomyeon", [{"id": "cafe table coffee-0",
                                              "url": "https://img/cafe_table_coffee_0.jpg",
                                              "path": img}], path=led)

        def searcher(q, settings, limit=15):
            slug = re.sub(r"\W+", "_", q)[:24]
            return [{"url": "https://img/%s_%d.jpg" % (slug, k), "width": 1920, "height": 1080,
                     "title": "%s %d" % (q, k), "tags": q, "id": "%s-%d" % (slug, k),
                     "source": "pixabay", "license": "Pixabay License", "creator": "t",
                     "page": "https://pixabay.com/x"} for k in range(3)]

        def dl(url, dest):
            _jpeg(dest, size=(640, 360), base=(160, 150, 140), seed=abs(hash(url)) % 97)
            with open(dest, "ab") as f:
                f.write(str(url).encode("utf-8"))
            return dest

        def qfake(path):
            return {"ok": True, "reason": "", "width": 1280, "height": 720, "sharp": 5.0,
                    "spread": 40.0, "luma": 150.0}

        stats = {}
        with mock.patch.object(ledger_mod, "default_path", return_value=led):
            out = ab_mod.build_audiobook_images(
                [{"heading": "h", "text": "통장"} for _ in range(20)], {},
                os.path.join(self.td, "img2"), {"channelId": "algobomyeon"},
                log=lambda *_: None, stats=stats, plan={"title": "t"}, searcher=searcher,
                downloader=dl, quality_fn=qfake)
        self.assertEqual(len(out), 20)
        # 장부에 있던 사진(cafe_table_coffee_0)은 다시 쓰지 않는다
        used_ids = {str(r.get("id") or "") for r in out}
        self.assertNotIn("cafe_table_coffee_0", used_ids)


# ------------------------------------------------------------------ ⑦ 썸네일 배지 겹침
class ThumbnailBadgeTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp(prefix="hm2390th_")

    def tearDown(self):
        shutil.rmtree(self.td, ignore_errors=True)

    def _green(self, path):
        from PIL import Image
        with Image.open(path) as im:
            im = im.convert("RGB").crop((0, 0, 420, 140))
            px = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
        return sum(1 for (r, g, b) in px if abs(r - 38) < 24 and abs(g - 132) < 30 and abs(b - 74) < 24)

    def test_no_green_badge_overlap_when_badge_empty(self):
        bg = _jpeg(os.path.join(self.td, "bg.jpg"), size=(1280, 720), base=(40, 46, 66), seed=1)
        a = os.path.join(self.td, "a.png")
        thumb_mod.make_photo_thumbnail(bg, a, lines=["2027 기초연금", "월 38만 원"], badge="",
                                       w=1280, h=720)
        self.assertEqual(self._green(a), 0)                # 배지가 굽힌 컷 배경이면 초록 배지를 또 그리지 않는다
        b = os.path.join(self.td, "b.png")
        thumb_mod.make_photo_thumbnail(bg, b, lines=["2027 기초연금", "월 38만 원"], badge="머니체크 TV",
                                       w=1280, h=720)
        self.assertGreater(self._green(b), 500)            # 원본 사진 배경에는 초록 배지를 한 번만

    def test_server_only_draws_badge_on_original_photo_background(self):
        src = _read("서버.py")
        self.assertIn("_thumb_raw = True", src)
        self.assertIn("_tb_use = (health_wm if health_on else _thumb_badge)", src)
        self.assertIn("badge=_tb_use", src)
        self.assertIn("썸네일 배지: 배경 컷에 채널 배지가 이미 있어", src)

    def test_thumbnail_background_prefers_real_photo_over_text_card(self):
        cards, photos = [], []
        for i in range(6):
            p = _jpeg(os.path.join(self.td, "c%d.png" % i), base=(245, 244, 236), seed=i)
            cards.append({"path": p, "kind": "diagram", "title": "2027년 기초연금"})
            q = _jpeg(os.path.join(self.td, "p%d.jpg" % i), base=(150 + i * 5, 160, 170), seed=i + 10)
            photos.append({"path": q, "kind": "photo", "photo": True, "title": "bankbook photo"})
        picked = thumb_mod.pick_background(cards + photos, None)
        self.assertIn(os.path.basename(picked), [os.path.basename(x["path"]) for x in photos])
        self.assertLess(thumb_mod.scene_thumb_score({"kind": "diagram"}, {}, 0),
                        thumb_mod.scene_thumb_score({"kind": "photo", "photo": True}, {}, 0))


class VersionContractTest(unittest.TestCase):
    def test_version_is_2390_everywhere(self):
        from engine import version as version_mod
        cur = version_mod.VERSION
        self.assertGreaterEqual(tuple(int(x) for x in cur.split(".")), (2, 3, 90))
        v = json.loads(_read("version.json"))
        self.assertEqual(v["version"], cur)
        self.assertIn("history-maker-%s.zip" % cur, v["zip"])
        self.assertTrue(os.path.isfile(os.path.join(ROOT, "history-maker-%s.zip" % cur)))
        self.assertIn("v" + cur, _read("README_사용법.md").splitlines()[0])
        self.assertIn("## v2.3.90 자세히", _read("README_사용법.md"))
        import hashlib
        zp = os.path.join(ROOT, "history-maker-%s.zip" % cur)
        with open(zp, "rb") as f:
            self.assertEqual(v["sha256"], hashlib.sha256(f.read()).hexdigest())
        self.assertEqual(int(v["size"]), os.path.getsize(zp))


if __name__ == "__main__":
    unittest.main()
